#include "tcs3448.h"

#include <string.h>
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "i2c_bus.h"

/* Registers (datasheet section 10). 0x20..0x7F need CFG0.REG_BANK = 1. */
#define REG_AUXID 0x58   /* bank 1 */
#define REG_ENABLE 0x80
#define REG_ATIME 0x81
#define REG_STATUS2 0x90
#define REG_ASTATUS 0x94 /* reading it latches the 36 data bytes that follow */
#define REG_CFG0 0xBF
#define REG_CFG1 0xC6
#define REG_LED 0xCD
#define REG_ASTEP_L 0xD4
#define REG_CFG20 0xD6

#define ENABLE_PON 0x01
#define ENABLE_ALS_EN 0x02
#define CFG0_REG_BANK 0x10
#define CFG20_AUTO_SMUX_18CH 0x60
#define STATUS2_AVALID 0x40
#define STATUS2_ASAT_DIGITAL 0x10
#define STATUS2_ASAT_ANALOG 0x08
#define MAX_ATTEMPTS 6

#define A TCS3448_ADDR
#define TRY(x) do { esp_err_t e_ = (x); if (e_ != ESP_OK) return e_; } while (0)

const char *const tcs3448_channel_names[TCS3448_NCH] = {
    "FZ", "FY", "FXL", "NIR", "VIS1", "FD1",
    "F2", "F3", "F4",  "F6",  "VIS2", "FD2",
    "F1", "F7", "F8",  "F5",  "VIS3", "FD3",
};

/* The FD slots carry the flicker photodiode, not a spectral band. */
static bool is_fd(int ch) { return ch % 6 == 5; }

esp_err_t tcs3448_init(tcs3448_ident_t *ident)
{
    uint8_t id[3];
    esp_err_t err;

    bus_lock();
    err = bus_write8(A, REG_CFG0, CFG0_REG_BANK);
    if (err == ESP_OK) err = bus_read(A, REG_AUXID, id, 3);
    /* Always try to switch the bank back, even if the read failed. */
    esp_err_t err2 = bus_write8(A, REG_CFG0, 0);
    bus_unlock();
    if (err != ESP_OK) return err;
    if (err2 != ESP_OK) return err2;

    if (ident) {
        ident->auxid = id[0] & 0x0F;
        ident->revid = id[1] & 0x07;
        ident->id = id[2];
    }
    if (id[2] != TCS3448_ID) return ESP_ERR_INVALID_VERSION;

    TRY(bus_write8(A, REG_LED, 0)); /* onboard LEDs must stay dark */
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON));
    return ESP_OK;
}

static esp_err_t measure_once(tcs3448_result_t *r)
{
    uint8_t astep[2] = { r->astep & 0xFF, r->astep >> 8 };

    /* Stop any running measurement before touching the configuration. */
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON));
    TRY(bus_write8(A, REG_ATIME, r->atime));
    TRY(bus_write(A, REG_ASTEP_L, astep, 2));
    TRY(bus_write8(A, REG_CFG1, r->gain));
    TRY(bus_write8(A, REG_CFG20, CFG20_AUTO_SMUX_18CH));
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON | ENABLE_ALS_EN));

    /* Three SMUX cycles plus margin for SMUX switching and autozero. */
    int64_t deadline = esp_timer_get_time() + 3LL * r->tint_us + 300000;
    uint8_t st = 0;
    for (;;) {
        TRY(bus_read8(A, REG_STATUS2, &st));
        if (st & STATUS2_AVALID) break;
        if (esp_timer_get_time() > deadline) {
            bus_write8(A, REG_ENABLE, ENABLE_PON);
            return ESP_ERR_TIMEOUT;
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }

    uint8_t raw[1 + 2 * TCS3448_NCH];
    TRY(bus_read(A, REG_ASTATUS, raw, sizeof raw));
    TRY(bus_write8(A, REG_ENABLE, ENABLE_PON));

    r->status2 = st;
    r->astatus = raw[0];
    for (int i = 0; i < TCS3448_NCH; i++)
        r->counts[i] = raw[1 + 2 * i] | (raw[2 + 2 * i] << 8);
    return ESP_OK;
}

esp_err_t tcs3448_measure(const tcs3448_cfg_t *cfg, tcs3448_result_t *out)
{
    if (cfg->gain > TCS3448_GAIN_MAX || cfg->astep == 0xFFFF ||
        (cfg->atime == 0 && cfg->astep == 0))
        return ESP_ERR_INVALID_ARG;

    memset(out, 0, sizeof *out);
    out->gain = cfg->gain;
    out->atime = cfg->atime;
    out->astep = cfg->astep;

    uint32_t steps = (uint32_t)(cfg->atime + 1) * (cfg->astep + 1);
    out->tint_us = (uint32_t)((uint64_t)steps * 278 / 100);
    out->fullscale = steps > 65535 ? 65535 : steps;

    esp_err_t err = ESP_OK;
    uint8_t gain = cfg->gain;
    bus_lock();
    for (int attempt = 0; attempt < MAX_ATTEMPTS; attempt++) {
        out->gain = gain;
        err = measure_once(out);
        out->attempts = attempt + 1;
        if (err != ESP_OK) break;

        uint32_t peak = 0, fd_peak = 0;
        for (int i = 0; i < TCS3448_NCH; i++) {
            uint32_t *p = is_fd(i) ? &fd_peak : &peak;
            if (out->counts[i] > *p) *p = out->counts[i];
        }
        uint32_t near_full = out->fullscale - out->fullscale / 20;

        /* STATUS2 saturation bits also cover the flicker ADC, which runs at
         * the same gain and is far more sensitive than the spectral bands
         * (observed: it sits at full scale while they are at 20 %). So the
         * bits only prove spectral saturation when the flicker slot itself
         * is not pinned. ASTATUS is not used: on this chip it reports the
         * state of the previous measurement, not the one just latched. */
        bool flagged = out->status2 & (STATUS2_ASAT_DIGITAL | STATUS2_ASAT_ANALOG);
        out->fd_saturated = fd_peak >= near_full;
        out->saturated = peak >= near_full || (flagged && !out->fd_saturated);

        if (!cfg->auto_gain || attempt == MAX_ATTEMPTS - 1) break;

        uint8_t next = gain;
        if (out->saturated) {
            next = gain >= 2 ? gain - 2 : 0; /* 4x down */
        } else {
            /* Aim the brightest spectral band at roughly half of full scale. */
            for (uint32_t p = peak ? peak : 1;
                 p * 2 <= out->fullscale / 2 && next < TCS3448_GAIN_MAX; p *= 2)
                next++;
        }
        if (next == gain) break;
        gain = next;
    }
    bus_unlock();
    return err;
}
