#include "tcs3530.h"

#include <string.h>
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "i2c_bus.h"

#define REG_OSCEN 0x7F
#define REG_AUX_ID 0x90 /* AUX_ID, REV_ID, ID */
#define REG_ENABLE 0x80
#define REG_SAMPLE_TIME0 0x83
#define REG_ALS_NR_SAMPLES0 0x87
#define REG_FD_NR_SAMPLES0 0x8B
#define REG_MEAS_SEQR_STEP0_FD 0xD0
#define REG_MEAS_SEQR_STEP0_ALS 0xD8
#define REG_STATUS 0x9B
#define REG_STATUS2 0x9C      /* STATUS2..STATUS6 = 0x9C..0xA0 */
#define REG_CFG4 0xA5
#define REG_VSYNC_GPIO_INT 0xB0
#define REG_CONTROL 0xBC
#define REG_MOD_GAIN 0xC0     /* sequencer step 0: four bytes, two modulators each */
#define REG_MEAS_SEQR_AGC 0xDD
#define REG_FIFO_STATUS0 0xFC
#define REG_FIFO_DATA 0xFF

#define ENABLE_PON 0x01
#define ENABLE_AEN 0x02
#define ENABLE_FDEN 0x40
#define FIFO_OVERFLOW 0x80
#define DEFAULT_SAMPLE_TIME 179
#define FLICKER_SKIP 0       /* samples dropped at the start of a capture */
#define FLICKER_PROBE 64     /* samples used to pick a gain */
#define CFG4_FIFO_32BIT 0x03
#define CONTROL_FIFO_CLR 0x02
#define STATUS2_ALS_DIGITAL_SAT 0x10
#define STATUS2_ANALOG_SAT_ANY 0x01
#define FLICKER_CH 7
#define FRAME_BYTES (4 * TCS3530_NCH)
#define MAX_ATTEMPTS 6

#define OSCEN_OSCEN 0x01
#define OSCEN_STATUS 0x02

#define A TCS3530_ADDR
#define TRY(x) do { esp_err_t e_ = (x); if (e_ != ESP_OK) return e_; } while (0)

const char *const tcs3530_channel_names[TCS3530_NCH] = {
    "X", "Y", "Z", "IR", "HgL", "HgH", "Clear", "Flicker",
};

static esp_err_t init_locked(tcs3530_ident_t *ident)
{
    /* The ID registers answer even with the oscillator off, so a matching ID
     * proves the chip is there, not that it is running. */
    uint8_t id[3];
    TRY(bus_read(A, REG_AUX_ID, id, 3));
    if (ident) {
        ident->auxid = id[0];
        ident->revid = id[1];
        ident->id = id[2];
    }
    if (id[2] != TCS3530_ID) return ESP_ERR_INVALID_VERSION;

    /* Most registers read 0xFF and ignore writes until the oscillator runs. */
    TRY(bus_write8(A, REG_OSCEN, OSCEN_OSCEN));
    uint8_t osc = 0;
    for (int i = 0; i < 10 && !(osc & OSCEN_STATUS); i++) {
        vTaskDelay(pdMS_TO_TICKS(2));
        TRY(bus_read8(A, REG_OSCEN, &osc));
    }
    if (!(osc & OSCEN_STATUS)) return ESP_ERR_TIMEOUT;

    /* On the RTrobot board the open-drain VSYNC/GPIO pin switches the four
     * white LEDs: released (the power-on default) = lit, driven low = dark.
     * Found by experiment on 2026-11-19; the board has no schematic. */
    TRY(bus_write8(A, REG_VSYNC_GPIO_INT, 0x00));
    uint8_t back;
    TRY(bus_read8(A, REG_VSYNC_GPIO_INT, &back));
    if (back != 0x00) return ESP_ERR_INVALID_RESPONSE;

    /* Fixed measurement setup. The chip's own gain control is switched off
     * so every frame is taken at the gain we asked for, and the FIFO carries
     * plain 32-bit little-endian counts. Sequencer step 0 already measures
     * all eight modulators by default. */
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON));
    TRY(bus_write8(A, REG_MEAS_SEQR_AGC, 0x00));
    TRY(bus_write8(A, REG_CFG4, CFG4_FIFO_32BIT));
    return ESP_OK;
}

esp_err_t tcs3530_init(tcs3530_ident_t *ident)
{
    bus_lock();
    esp_err_t err = init_locked(ident);
    bus_unlock();
    return err;
}

static esp_err_t measure_once(tcs3530_result_t *r)
{
    uint8_t g = r->gain << 4 | r->gain;
    uint8_t gains[4] = { g, g, g, g };
    uint16_t n = r->samples - 1;
    uint8_t nr[2] = { n & 0xFF, n >> 8 };

    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON)); /* stop before reconfiguring */
    TRY(bus_write(A, REG_MOD_GAIN, gains, 4));
    TRY(bus_write(A, REG_ALS_NR_SAMPLES0, nr, 2));
    TRY(bus_write8(A, REG_CONTROL, CONTROL_FIFO_CLR));
    TRY(bus_write8(A, REG_STATUS, 0xFF)); /* clear sticky flags */
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON | ENABLE_AEN));

    /* The first frame after enabling is already clean (checked on hardware),
     * so one frame is enough. */
    int64_t deadline = esp_timer_get_time() + 2LL * r->tint_us + 300000;
    for (;;) {
        uint8_t st[2];
        TRY(bus_read(A, REG_FIFO_STATUS0, st, 2));
        if ((st[0] << 3 | (st[1] & 7)) >= FRAME_BYTES) break;
        if (esp_timer_get_time() > deadline) {
            bus_write8(A, REG_ENABLE, ENABLE_PON);
            return ESP_ERR_TIMEOUT;
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON));

    uint8_t raw[FRAME_BYTES], st[5];
    TRY(bus_read(A, REG_FIFO_DATA, raw, sizeof raw));
    TRY(bus_read(A, REG_STATUS2, st, sizeof st));
    r->status2 = st[0];
    r->status6 = st[4];
    for (int i = 0; i < TCS3530_NCH; i++)
        r->counts[i] = raw[4 * i] | raw[4 * i + 1] << 8 | raw[4 * i + 2] << 16 |
                       (uint32_t)raw[4 * i + 3] << 24;
    return ESP_OK;
}

esp_err_t tcs3530_measure(const tcs3530_cfg_t *cfg, tcs3530_result_t *out)
{
    if (cfg->gain > TCS3530_GAIN_MAX || cfg->samples < 1 || cfg->samples > TCS3530_SAMPLES_MAX)
        return ESP_ERR_INVALID_ARG;

    memset(out, 0, sizeof *out);
    out->samples = cfg->samples;
    out->tint_us = (uint32_t)cfg->samples * TCS3530_SAMPLE_US;
    /* Per sample the modulator counts up to SAMPLE_TIME+1 = 180 clocks, and
     * the result carries four extra residual bits (datasheet MEAS_MODE0). */
    out->fullscale = (uint32_t)cfg->samples * 180 * 16;

    esp_err_t err = ESP_OK;
    uint8_t gain = cfg->gain;
    bus_lock();
    for (int attempt = 0; attempt < MAX_ATTEMPTS; attempt++) {
        out->gain = gain;
        err = measure_once(out);
        out->attempts = attempt + 1;
        if (err != ESP_OK) break;

        /* Saturation reporting follows the datasheet and has not been seen
         * on hardware yet: no light source bright enough was available. */
        uint32_t peak = 0;
        bool sat = out->status2 & STATUS2_ALS_DIGITAL_SAT;
        for (int i = 0; i < TCS3530_NCH; i++) {
            bool ch_sat = out->counts[i] == TCS3530_SATURATED || (out->status6 & (1 << i));
            if (i == FLICKER_CH) {
                out->flicker_saturated = ch_sat;
                continue;
            }
            sat |= ch_sat;
            if (!ch_sat && out->counts[i] > peak) peak = out->counts[i];
        }
        out->saturated = sat || peak >= out->fullscale - out->fullscale / 20;

        if (!cfg->auto_gain || attempt == MAX_ATTEMPTS - 1) break;

        uint8_t next = gain;
        if (out->saturated) {
            next = gain >= 2 ? gain - 2 : 0;
        } else {
            /* Aim the brightest of X..Clear at roughly half of full scale. */
            for (uint64_t p = peak ? peak : 1;
                 p * 2 <= out->fullscale / 2 && next < TCS3530_GAIN_MAX; p *= 2)
                next++;
        }
        if (next == gain) break;
        gain = next;
    }
    bus_unlock();
    return err;
}

/* ---- flicker capture ---- */

static esp_err_t write_sample_time(uint16_t st)
{
    /* Bits 7:5 of the first byte hold the low three bits; its low nibble is
     * a sequencer pattern that stays 0. */
    uint8_t b[2] = { (st & 7) << 5, st >> 3 };
    return bus_write(A, REG_SAMPLE_TIME0, b, 2);
}

/* Streams `want` samples out of the FIFO, after dropping `skip`. */
static esp_err_t flicker_run(uint8_t gain, uint16_t sample_time, uint16_t *buf, int want,
                             int skip, bool *overflow)
{
    uint8_t g = gain << 4 | gain;
    uint8_t gains[4] = { g, g, g, g };
    /* One finite sequence covering the whole capture. The "infinite" bit is
     * not usable: with it the chip restarts the sequence for every sample
     * and adds ~0.5 ms each time (measured: 1.3 kHz instead of 4 kHz). */
    uint16_t seq = want + skip - 1;
    uint8_t nr[2] = { seq & 0xFF, seq >> 8 };

    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON));
    TRY(bus_write(A, REG_MOD_GAIN, gains, 4));
    TRY(write_sample_time(sample_time));
    TRY(bus_write(A, REG_FD_NR_SAMPLES0, nr, 2));
    TRY(bus_write8(A, REG_MEAS_SEQR_STEP0_ALS, 0x00));
    TRY(bus_write8(A, REG_MEAS_SEQR_STEP0_FD, 1 << FLICKER_CH));
    TRY(bus_write8(A, REG_CONTROL, CONTROL_FIFO_CLR));
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON | ENABLE_FDEN));

    uint32_t us_per_sample = (uint32_t)(sample_time + 1) * 1389 / 1000 + 1;
    int64_t deadline = esp_timer_get_time() +
                       (int64_t)(want + skip) * us_per_sample * 2 + 500000;
    int got = -skip;
    uint8_t chunk[256];
    *overflow = false;
    while (got < want) {
        uint8_t st[2];
        TRY(bus_read(A, REG_FIFO_STATUS0, st, 2));
        if (st[1] & FIFO_OVERFLOW) *overflow = true;
        int avail = (st[0] << 3 | (st[1] & 7)) / 2; /* whole samples */
        if (avail == 0) {
            if (esp_timer_get_time() > deadline) return ESP_ERR_TIMEOUT;
            vTaskDelay(1);
            continue;
        }
        int n = avail;
        if (n > (int)sizeof chunk / 2) n = sizeof chunk / 2;
        if (n > want - got) n = want - got;
        TRY(bus_read(A, REG_FIFO_DATA, chunk, 2 * n));
        for (int i = 0; i < n; i++, got++)
            if (got >= 0) buf[got] = chunk[2 * i] | chunk[2 * i + 1] << 8;
    }
    return ESP_OK;
}

/* Puts back what tcs3530_measure() relies on. */
static esp_err_t flicker_restore(void)
{
    uint8_t zero[2] = { 0, 0 };
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON));
    TRY(write_sample_time(DEFAULT_SAMPLE_TIME));
    TRY(bus_write(A, REG_FD_NR_SAMPLES0, zero, 2));
    TRY(bus_write8(A, REG_MEAS_SEQR_STEP0_FD, 0x01));
    TRY(bus_write8(A, REG_MEAS_SEQR_STEP0_ALS, 0xFF));
    TRY(bus_write8(A, REG_CONTROL, CONTROL_FIFO_CLR));
    return ESP_OK;
}

esp_err_t tcs3530_flicker(const tcs3530_flicker_cfg_t *cfg, uint16_t *buf,
                          tcs3530_flicker_result_t *out)
{
    if (cfg->gain > TCS3530_GAIN_MAX || cfg->samples < 1 ||
        cfg->samples > TCS3530_FLICKER_SAMPLES_MAX ||
        cfg->sample_time < TCS3530_SAMPLE_TIME_MIN || cfg->sample_time > TCS3530_SAMPLE_TIME_MAX)
        return ESP_ERR_INVALID_ARG;

    memset(out, 0, sizeof *out);
    out->sample_time = cfg->sample_time;
    /* Modulator clock is 1 / 1.388889 us = 720 kHz. */
    out->rate_mhz = 720000000u / (cfg->sample_time + 1);
    out->fullscale = (uint32_t)(cfg->sample_time + 1) * 16;
    if (out->fullscale > 65535) out->fullscale = 65535;
    uint32_t near_full = out->fullscale - out->fullscale / 20;

    uint8_t gain = cfg->gain;
    esp_err_t err = ESP_OK;
    bool overflow;
    bus_lock();
    if (cfg->auto_gain) {
        /* Short probes: put the largest sample between 35 % and 70 % of full
         * scale so a flickering source has headroom on both sides. */
        uint16_t probe[FLICKER_PROBE];
        for (int attempt = 0; attempt < 5 && err == ESP_OK; attempt++) {
            err = flicker_run(gain, cfg->sample_time, probe, FLICKER_PROBE, FLICKER_SKIP,
                              &overflow);
            if (err != ESP_OK) break;
            uint32_t peak = 1;
            for (int i = 0; i < FLICKER_PROBE; i++)
                if (probe[i] > peak) peak = probe[i];
            uint8_t next = gain;
            if (peak >= near_full) {
                next = gain >= 2 ? gain - 2 : 0;
            } else if (peak * 10 > out->fullscale * 7) {
                next = gain ? gain - 1 : 0;
            } else {
                for (uint32_t p = peak; p * 20 <= out->fullscale * 7 && next < TCS3530_GAIN_MAX;
                     p *= 2)
                    next++;
            }
            if (next == gain) break;
            gain = next;
        }
    }
    if (err == ESP_OK)
        err = flicker_run(gain, cfg->sample_time, buf, cfg->samples, FLICKER_SKIP, &overflow);
    esp_err_t err2 = flicker_restore();
    bus_unlock();
    if (err != ESP_OK) return err;
    if (err2 != ESP_OK) return err2;

    out->gain = gain;
    out->samples = cfg->samples;
    out->overflow = overflow;
    for (int i = 0; i < cfg->samples; i++)
        if (buf[i] >= near_full) out->clipped = true;
    return ESP_OK;
}
