#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"

/* ams OSRAM TCS3530 XYZ colour sensor. Datasheet DS001080 v3-00. */

#define TCS3530_ADDR 0x39
#define TCS3530_ID 0x68
#define TCS3530_NCH 8
#define TCS3530_GAIN_MAX 12     /* 2048x; code 13 is capped to this by the chip's default */
#define TCS3530_SAMPLES_MAX 2048
#define TCS3530_SAMPLE_US 250   /* one ALS sample at the default SAMPLE_TIME */
#define TCS3530_SATURATED 0xFFFFFFFFu

/* Modulator order: X, Y, Z, IR, HgL, HgH, Clear, Flicker. */
extern const char *const tcs3530_channel_names[TCS3530_NCH];

typedef struct {
    uint8_t auxid, revid, id;
} tcs3530_ident_t;

typedef struct {
    uint8_t gain;        /* code 0..12; nominal gain = 0.5 * 2^code */
    uint16_t samples;    /* 1..2048; integration time = samples * 250 us */
    bool auto_gain;
} tcs3530_cfg_t;

typedef struct {
    uint8_t gain;                  /* gain code used for these counts */
    uint16_t samples;
    uint32_t tint_us;
    uint32_t fullscale;            /* largest count this integration time can give */
    uint8_t status2;               /* raw STATUS2 (0x9C) */
    uint8_t status6;               /* raw STATUS6 (0xA0): analog saturation per modulator */
    bool saturated;                /* any of X..Clear saturated */
    bool flicker_saturated;
    uint8_t attempts;
    uint32_t counts[TCS3530_NCH];  /* TCS3530_SATURATED marks analog saturation */
} tcs3530_result_t;

/* Reads the ID registers, starts the oscillator, switches the board's four
 * white LEDs off and sets the fixed measurement configuration. Safe to call
 * repeatedly. */
esp_err_t tcs3530_init(tcs3530_ident_t *ident);

esp_err_t tcs3530_measure(const tcs3530_cfg_t *cfg, tcs3530_result_t *out);

/* ---- flicker capture ---- */

#define TCS3530_FLICKER_SAMPLES_MAX 2048   /* one chip sequence */
#define TCS3530_SAMPLE_TIME_MIN 52    /* 53 clocks = 13.6 kHz; the chip produces nothing at 51 or below */
#define TCS3530_SAMPLE_TIME_MAX 2047  /* 2048 clocks = 352 Hz */

typedef struct {
    uint8_t gain;          /* code 0..12 for the flicker modulator */
    uint16_t sample_time;  /* clocks per sample - 1; rate = 720 kHz / (sample_time + 1) */
    uint16_t samples;      /* 1..2048 */
    bool auto_gain;
} tcs3530_flicker_cfg_t;

typedef struct {
    uint8_t gain;          /* gain code used */
    uint16_t sample_time;
    uint32_t rate_mhz;     /* sample rate in millihertz */
    uint32_t fullscale;    /* largest value one sample can take */
    uint16_t samples;      /* number of samples stored */
    bool overflow;         /* the chip's FIFO overflowed: samples were lost */
    bool clipped;          /* some sample is at or near full scale */
} tcs3530_flicker_result_t;

/* Captures a continuous run of flicker-photodiode samples into buf, which
 * must hold cfg->samples entries. */
esp_err_t tcs3530_flicker(const tcs3530_flicker_cfg_t *cfg, uint16_t *buf,
                          tcs3530_flicker_result_t *out);
