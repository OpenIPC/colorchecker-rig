#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"

/* ams OSRAM TCS3448 14-channel spectral sensor. Datasheet DS001121 v1-01. */

#define TCS3448_ADDR 0x59
#define TCS3448_ID 0x81
#define TCS3448_NCH 18
#define TCS3448_GAIN_MAX 12 /* 2048x */

/* Order of the 18 data words with auto_smux = 3 (datasheet CFG20, 0xD6). */
extern const char *const tcs3448_channel_names[TCS3448_NCH];

typedef struct {
    uint8_t auxid, revid, id;
} tcs3448_ident_t;

typedef struct {
    uint8_t gain;    /* AGAIN code 0..12, gain = 0.5 * 2^code */
    uint8_t atime;   /* integration steps - 1 */
    uint16_t astep;  /* step length - 1, in 2.78 us units; 65535 is reserved */
    bool auto_gain;  /* re-measure with adjusted gain until in range */
} tcs3448_cfg_t;

typedef struct {
    uint8_t gain;                 /* gain code used for these counts */
    uint8_t atime;
    uint16_t astep;
    uint32_t tint_us;             /* integration time of one SMUX cycle */
    uint32_t fullscale;           /* max count for this integration time */
    uint8_t astatus;              /* raw ASTATUS (0x94); lags one measurement */
    uint8_t status2;              /* raw STATUS2 (0x90) */
    bool saturated;               /* a spectral, VIS or NIR slot is saturated */
    bool fd_saturated;            /* the flicker slots are at full scale */
    uint8_t attempts;             /* measurements taken (auto gain) */
    uint16_t counts[TCS3448_NCH];
} tcs3448_result_t;

/* Reads the ID registers, powers the chip on and makes sure the LED driver is off. */
esp_err_t tcs3448_init(tcs3448_ident_t *ident);

esp_err_t tcs3448_measure(const tcs3448_cfg_t *cfg, tcs3448_result_t *out);
