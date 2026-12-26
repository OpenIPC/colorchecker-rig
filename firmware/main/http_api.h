#pragma once
#include <stdbool.h>
#include "cJSON.h"
#include "esp_err.h"

/*
 * HTTP JSON API (port 80). Errors are {"error": "..."} with a 4xx/5xx status.
 *
 *   GET  /info                         firmware, uptime, reset reason, sensor IDs
 *   GET  /scan                         I2C addresses that ACK
 *   GET  /measure[?gain=&atime=&astep=&xgain=&xsamples=&auto=]
 *                                      raw counts from both sensors
 *   GET  /flicker[?samples=&sample_time=&gain=&auto=]
 *                                      TCS3530 flicker samples; rate = 720 kHz / (sample_time+1)
 *   GET  /reg?addr=&reg=&len=          raw register read (len <= 1024), hex
 *   POST /reg?addr=&reg=&data=<hex>    raw register write (<= 64 bytes)
 *   POST /ota                          body = firmware .bin; reboots into it
 *   POST /reboot
 *   POST /sleep[?ms=]                  deep sleep for 1..60 s (default 10), then boots afresh
 *
 * The four POST requests change the node. They are refused when they carry
 * an Origin header (a web page in a browser made them), and, if
 * CONFIG_CC_API_TOKEN is set, unless an X-CC-Token header matches it. With no
 * token set, anything that can reach the node can reflash it: keep it on a
 * network you trust. GET requests are never authenticated.
 */
esp_err_t http_api_start(void);

typedef struct {
    long gain, atime, astep;   /* TCS3448: gain code 0..12, tint = (atime+1)(astep+1) 2.78 us */
    long xgain, xsamples;      /* TCS3530: gain code 0..12, tint = xsamples * 250 us */
    bool auto_gain;            /* both sensors */
} api_measure_args_t;

/* 50 ms per SMUX cycle at 256x for the TCS3448; 100 ms at 128x for the TCS3530. */
#define API_MEASURE_DEFAULTS { 9, 29, 599, 8, 400, true }

/* JSON builders shared by the HTTP handlers and the serial console.
 * The caller owns the returned object. */
cJSON *api_info_json(void);
cJSON *api_scan_json(void);
/* *ok is false on bad arguments (root has "error") or if either sensor failed. */
cJSON *api_measure_json(const api_measure_args_t *args, bool *ok);
