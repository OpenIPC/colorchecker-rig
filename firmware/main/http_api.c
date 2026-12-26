#include "http_api.h"

#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "esp_app_desc.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "i2c_bus.h"
#include "tcs3448.h"
#include "tcs3530.h"

static const char *TAG = "http";

#define REG_READ_MAX 1024
#define REG_WRITE_MAX 64

static uint32_t s_seq;

/* ---------- helpers ---------- */

static esp_err_t send_json(httpd_req_t *req, cJSON *root)
{
    char *s = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    if (!s) return httpd_resp_send_500(req);
    httpd_resp_set_type(req, "application/json");
    esp_err_t err = httpd_resp_sendstr(req, s);
    cJSON_free(s);
    return err;
}

static esp_err_t send_error(httpd_req_t *req, const char *status, const char *msg)
{
    cJSON *root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "error", msg);
    httpd_resp_set_status(req, status);
    return send_json(req, root);
}

/* Gate for every request that changes the node: OTA, register writes, reboot
 * and sleep. Returns true when the request may proceed; otherwise the error
 * response has been sent.
 *
 * A browser attaches an Origin header to any POST that a web page makes to
 * another site, also when the page cannot read the answer. Our own clients
 * (the host library, curl) never send one, so such requests are refused:
 * a page open in a browser on the same network cannot drive the node.
 *
 * If a token is configured, the X-CC-Token header must match it. */
static bool may_change(httpd_req_t *req)
{
    if (httpd_req_get_hdr_value_len(req, "Origin") > 0) {
        send_error(req, "403 Forbidden", "requests from web pages are not accepted");
        return false;
    }
    const char *want = CONFIG_CC_API_TOKEN;
    size_t want_len = strlen(want);
    if (want_len == 0) return true;

    char got[128] = { 0 };
    size_t got_len = httpd_req_get_hdr_value_len(req, "X-CC-Token");
    bool ok = got_len == want_len && got_len < sizeof got &&
              httpd_req_get_hdr_value_str(req, "X-CC-Token", got, sizeof got) == ESP_OK;
    /* Compare every byte whatever the outcome, so timing tells nothing. */
    unsigned char diff = 0;
    for (size_t i = 0; i < want_len; i++)
        diff |= (unsigned char)want[i] ^ (unsigned char)got[i < sizeof got ? i : 0];
    if (!ok || diff) {
        send_error(req, "401 Unauthorized", "missing or wrong X-CC-Token header");
        return false;
    }
    return true;
}

static bool query_str(httpd_req_t *req, const char *key, char *out, size_t outlen)
{
    size_t qlen = httpd_req_get_url_query_len(req);
    if (qlen == 0) return false;
    char *q = malloc(qlen + 1);
    if (!q) return false;
    bool ok = httpd_req_get_url_query_str(req, q, qlen + 1) == ESP_OK &&
              httpd_query_key_value(q, key, out, outlen) == ESP_OK;
    free(q);
    return ok;
}

/* Accepts decimal or 0x-prefixed hex. */
static bool query_long(httpd_req_t *req, const char *key, long *out)
{
    char v[24];
    if (!query_str(req, key, v, sizeof v)) return false;
    char *end;
    long n = strtol(v, &end, 0);
    if (end == v || *end) return false;
    *out = n;
    return true;
}

static void add_hex(cJSON *obj, const char *key, const uint8_t *buf, size_t len)
{
    char *s = malloc(2 * len + 1);
    if (!s) return;
    for (size_t i = 0; i < len; i++) sprintf(s + 2 * i, "%02x", buf[i]);
    s[2 * len] = 0;
    cJSON_AddStringToObject(obj, key, s);
    free(s);
}

static int hex_nibble(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static const char *reset_reason(void)
{
    switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "poweron";
    case ESP_RST_SW: return "software";
    case ESP_RST_PANIC: return "panic";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "watchdog";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_EXT: return "external";
    case ESP_RST_USB: return "usb";
    case ESP_RST_DEEPSLEEP: return "deepsleep";
    default: return "other";
    }
}

/* ---------- handlers ---------- */

cJSON *api_info_json(void)
{
    const esp_app_desc_t *app = esp_app_get_description();
    cJSON *root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "firmware", app->version);
    cJSON_AddStringToObject(root, "built", app->date);
    cJSON_AddStringToObject(root, "idf", app->idf_ver);
    cJSON_AddNumberToObject(root, "uptime_ms", (double)(esp_timer_get_time() / 1000));
    cJSON_AddStringToObject(root, "reset_reason", reset_reason());
    cJSON_AddNumberToObject(root, "free_heap", esp_get_free_heap_size());
    cJSON_AddStringToObject(root, "partition", esp_ota_get_running_partition()->label);

    cJSON *s48 = cJSON_AddObjectToObject(root, "tcs3448");
    tcs3448_ident_t id48 = {0};
    esp_err_t err = tcs3448_init(&id48);
    cJSON_AddBoolToObject(s48, "ok", err == ESP_OK);
    if (err == ESP_OK || err == ESP_ERR_INVALID_VERSION) {
        cJSON_AddNumberToObject(s48, "id", id48.id);
        cJSON_AddNumberToObject(s48, "revid", id48.revid);
        cJSON_AddNumberToObject(s48, "auxid", id48.auxid);
    }
    if (err != ESP_OK) cJSON_AddStringToObject(s48, "error", esp_err_to_name(err));

    cJSON *s30 = cJSON_AddObjectToObject(root, "tcs3530");
    tcs3530_ident_t id30 = {0};
    err = tcs3530_init(&id30); /* also re-asserts "LEDs off" */
    cJSON_AddBoolToObject(s30, "ok", err == ESP_OK);
    if (err == ESP_OK || err == ESP_ERR_INVALID_VERSION || err == ESP_ERR_INVALID_RESPONSE ||
        err == ESP_ERR_TIMEOUT) {
        cJSON_AddNumberToObject(s30, "id", id30.id);
        cJSON_AddNumberToObject(s30, "revid", id30.revid);
        cJSON_AddNumberToObject(s30, "auxid", id30.auxid);
    }
    if (err != ESP_OK) cJSON_AddStringToObject(s30, "error", esp_err_to_name(err));
    cJSON_AddBoolToObject(s30, "leds_off", err == ESP_OK);
    return root;
}

static esp_err_t info_get(httpd_req_t *req)
{
    return send_json(req, api_info_json());
}

cJSON *api_scan_json(void)
{
    cJSON *root = cJSON_CreateObject();
    cJSON *arr = cJSON_AddArrayToObject(root, "addresses");
    for (int a = 0x08; a <= 0x77; a++)
        if (bus_probe(a)) cJSON_AddItemToArray(arr, cJSON_CreateNumber(a));
    return root;
}

static esp_err_t scan_get(httpd_req_t *req)
{
    return send_json(req, api_scan_json());
}

cJSON *api_measure_json(const api_measure_args_t *a, bool *ok)
{
    cJSON *root = cJSON_CreateObject();
    *ok = false;
    if (a->gain < 0 || a->gain > TCS3448_GAIN_MAX || a->atime < 0 || a->atime > 255 ||
        a->astep < 0 || a->astep > 65534 || (a->atime == 0 && a->astep == 0) ||
        a->xgain < 0 || a->xgain > TCS3530_GAIN_MAX ||
        a->xsamples < 1 || a->xsamples > TCS3530_SAMPLES_MAX) {
        cJSON_AddStringToObject(root, "error",
            "gain 0..12, atime 0..255, astep 0..65534 (not both zero), "
            "xgain 0..12, xsamples 1..2048");
        return root;
    }

    int64_t t0 = esp_timer_get_time();
    tcs3448_cfg_t c48 = { .gain = a->gain, .atime = a->atime, .astep = a->astep,
                          .auto_gain = a->auto_gain };
    tcs3448_result_t r48;
    esp_err_t e48 = tcs3448_measure(&c48, &r48);

    tcs3530_cfg_t c30 = { .gain = a->xgain, .samples = a->xsamples, .auto_gain = a->auto_gain };
    tcs3530_result_t r30;
    esp_err_t e30 = tcs3530_measure(&c30, &r30);

    cJSON_AddNumberToObject(root, "seq", ++s_seq);
    cJSON_AddNumberToObject(root, "uptime_ms", (double)(t0 / 1000));
    cJSON_AddNumberToObject(root, "duration_ms", (double)((esp_timer_get_time() - t0) / 1000));

    cJSON *s = cJSON_AddObjectToObject(root, "tcs3448");
    cJSON_AddBoolToObject(s, "ok", e48 == ESP_OK);
    if (e48 != ESP_OK) {
        cJSON_AddStringToObject(s, "error", esp_err_to_name(e48));
    } else {
        cJSON_AddNumberToObject(s, "gain_code", r48.gain);
        cJSON_AddNumberToObject(s, "gain", 0.5 * (double)(1u << r48.gain));
        cJSON_AddNumberToObject(s, "atime", r48.atime);
        cJSON_AddNumberToObject(s, "astep", r48.astep);
        cJSON_AddNumberToObject(s, "tint_us", r48.tint_us);
        cJSON_AddNumberToObject(s, "fullscale", r48.fullscale);
        cJSON_AddBoolToObject(s, "saturated", r48.saturated);
        cJSON_AddBoolToObject(s, "fd_saturated", r48.fd_saturated);
        cJSON_AddNumberToObject(s, "astatus", r48.astatus);
        cJSON_AddNumberToObject(s, "status2", r48.status2);
        cJSON_AddNumberToObject(s, "attempts", r48.attempts);
        cJSON *c = cJSON_AddObjectToObject(s, "counts");
        for (int i = 0; i < TCS3448_NCH; i++)
            cJSON_AddNumberToObject(c, tcs3448_channel_names[i], r48.counts[i]);
    }

    s = cJSON_AddObjectToObject(root, "tcs3530");
    cJSON_AddBoolToObject(s, "ok", e30 == ESP_OK);
    if (e30 != ESP_OK) {
        cJSON_AddStringToObject(s, "error", esp_err_to_name(e30));
    } else {
        cJSON_AddNumberToObject(s, "gain_code", r30.gain);
        cJSON_AddNumberToObject(s, "gain", 0.5 * (double)(1u << r30.gain));
        cJSON_AddNumberToObject(s, "samples", r30.samples);
        cJSON_AddNumberToObject(s, "tint_us", r30.tint_us);
        cJSON_AddNumberToObject(s, "fullscale", r30.fullscale);
        cJSON_AddBoolToObject(s, "saturated", r30.saturated);
        cJSON_AddBoolToObject(s, "flicker_saturated", r30.flicker_saturated);
        cJSON_AddNumberToObject(s, "status2", r30.status2);
        cJSON_AddNumberToObject(s, "status6", r30.status6);
        cJSON_AddNumberToObject(s, "attempts", r30.attempts);
        cJSON *c = cJSON_AddObjectToObject(s, "counts");
        for (int i = 0; i < TCS3530_NCH; i++) {
            /* A saturated channel has no number to give. */
            if (r30.counts[i] == TCS3530_SATURATED)
                cJSON_AddNullToObject(c, tcs3530_channel_names[i]);
            else
                cJSON_AddNumberToObject(c, tcs3530_channel_names[i], r30.counts[i]);
        }
    }
    *ok = e48 == ESP_OK && e30 == ESP_OK;
    return root;
}

static esp_err_t measure_get(httpd_req_t *req)
{
    api_measure_args_t a = API_MEASURE_DEFAULTS;
    long autog = 1;
    query_long(req, "gain", &a.gain);
    query_long(req, "atime", &a.atime);
    query_long(req, "astep", &a.astep);
    query_long(req, "xgain", &a.xgain);
    query_long(req, "xsamples", &a.xsamples);
    query_long(req, "auto", &autog);
    a.auto_gain = autog != 0;

    bool ok;
    cJSON *root = api_measure_json(&a, &ok);
    if (!ok)
        httpd_resp_set_status(req, cJSON_HasObjectItem(root, "error") ? "400 Bad Request"
                                                                      : "502 Bad Gateway");
    return send_json(req, root);
}

static esp_err_t flicker_get(httpd_req_t *req)
{
    /* Defaults: 2048 samples at 4 kHz = 0.512 s, 1.95 Hz resolution.
     * A capture is one contiguous chip sequence, hence the 2048 limit. */
    long samples = 2048, sample_time = 179, gain = 10, autog = 1;
    query_long(req, "samples", &samples);
    query_long(req, "sample_time", &sample_time);
    query_long(req, "gain", &gain);
    query_long(req, "auto", &autog);
    if (samples < 1 || samples > TCS3530_FLICKER_SAMPLES_MAX ||
        sample_time < TCS3530_SAMPLE_TIME_MIN || sample_time > TCS3530_SAMPLE_TIME_MAX ||
        gain < 0 || gain > TCS3530_GAIN_MAX)
        return send_error(req, "400 Bad Request",
                          "samples 1..2048, sample_time 52..2047, gain 0..12");

    uint16_t *buf = malloc(samples * sizeof *buf);
    /* Samples are written as plain decimal text: at most 5 digits and a comma. */
    char *text = malloc(samples * 6 + 400);
    if (!buf || !text) {
        free(buf);
        free(text);
        return httpd_resp_send_500(req);
    }

    tcs3530_flicker_cfg_t cfg = { .gain = gain, .sample_time = sample_time, .samples = samples,
                                  .auto_gain = autog != 0 };
    tcs3530_flicker_result_t r;
    int64_t t0 = esp_timer_get_time();
    esp_err_t err = tcs3530_flicker(&cfg, buf, &r);
    if (err != ESP_OK) {
        free(buf);
        free(text);
        return send_error(req, "502 Bad Gateway", esp_err_to_name(err));
    }

    int n = sprintf(text,
        "{\"seq\":%lu,\"uptime_ms\":%lld,\"duration_ms\":%lld,\"sensor\":\"tcs3530\","
        "\"rate_hz\":%lu.%03lu,\"sample_time\":%u,\"gain_code\":%u,\"gain\":%g,"
        "\"fullscale\":%lu,\"overflow\":%s,\"clipped\":%s,\"samples\":[",
        (unsigned long)++s_seq, t0 / 1000, (esp_timer_get_time() - t0) / 1000,
        (unsigned long)(r.rate_mhz / 1000), (unsigned long)(r.rate_mhz % 1000),
        r.sample_time, r.gain, 0.5 * (double)(1u << r.gain), (unsigned long)r.fullscale,
        r.overflow ? "true" : "false", r.clipped ? "true" : "false");
    for (int i = 0; i < r.samples; i++)
        n += sprintf(text + n, i ? ",%u" : "%u", buf[i]);
    n += sprintf(text + n, "]}");
    free(buf);

    httpd_resp_set_type(req, "application/json");
    err = httpd_resp_send(req, text, n);
    free(text);
    return err;
}

static bool reg_target(httpd_req_t *req, long *addr, long *reg)
{
    return query_long(req, "addr", addr) && query_long(req, "reg", reg) &&
           *addr >= 0x08 && *addr <= 0x77 && *reg >= 0 && *reg <= 0xFF;
}

static esp_err_t reg_get(httpd_req_t *req)
{
    long addr, reg, len = 1;
    if (!reg_target(req, &addr, &reg))
        return send_error(req, "400 Bad Request", "need addr=0x08..0x77 and reg=0..0xff");
    query_long(req, "len", &len);
    if (len < 1 || len > REG_READ_MAX)
        return send_error(req, "400 Bad Request", "len 1..1024");

    uint8_t *buf = malloc(len);
    if (!buf) return httpd_resp_send_500(req);
    esp_err_t err = bus_read(addr, reg, buf, len);
    if (err != ESP_OK) {
        free(buf);
        return send_error(req, "502 Bad Gateway", esp_err_to_name(err));
    }
    cJSON *root = cJSON_CreateObject();
    cJSON_AddNumberToObject(root, "addr", addr);
    cJSON_AddNumberToObject(root, "reg", reg);
    add_hex(root, "data", buf, len);
    free(buf);
    return send_json(req, root);
}

static esp_err_t reg_post(httpd_req_t *req)
{
    if (!may_change(req)) return ESP_OK;
    long addr, reg;
    char hex[2 * REG_WRITE_MAX + 1];
    if (!reg_target(req, &addr, &reg))
        return send_error(req, "400 Bad Request", "need addr=0x08..0x77 and reg=0..0xff");
    if (!query_str(req, "data", hex, sizeof hex))
        return send_error(req, "400 Bad Request", "need data=<hex>, at most 64 bytes");

    size_t n = strlen(hex);
    uint8_t buf[REG_WRITE_MAX];
    if (n == 0 || n % 2) return send_error(req, "400 Bad Request", "data must be whole hex bytes");
    for (size_t i = 0; i < n / 2; i++) {
        int hi = hex_nibble(hex[2 * i]), lo = hex_nibble(hex[2 * i + 1]);
        if (hi < 0 || lo < 0) return send_error(req, "400 Bad Request", "data is not hex");
        buf[i] = hi << 4 | lo;
    }
    esp_err_t err = bus_write(addr, reg, buf, n / 2);
    if (err != ESP_OK) return send_error(req, "502 Bad Gateway", esp_err_to_name(err));

    cJSON *root = cJSON_CreateObject();
    cJSON_AddNumberToObject(root, "addr", addr);
    cJSON_AddNumberToObject(root, "reg", reg);
    cJSON_AddNumberToObject(root, "written", n / 2);
    return send_json(req, root);
}

static void reboot_task(void *arg)
{
    vTaskDelay(pdMS_TO_TICKS(500)); /* let the HTTP response leave first */
    esp_restart();
}

static esp_err_t reboot_post(httpd_req_t *req)
{
    if (!may_change(req)) return ESP_OK;
    cJSON *root = cJSON_CreateObject();
    cJSON_AddBoolToObject(root, "rebooting", true);
    esp_err_t err = send_json(req, root);
    xTaskCreate(reboot_task, "reboot", 2048, NULL, 5, NULL);
    return err;
}

static void sleep_task(void *arg)
{
    vTaskDelay(pdMS_TO_TICKS(500)); /* let the HTTP response leave first */
    esp_deep_sleep((uint64_t)(uintptr_t)arg * 1000ULL);
}

/* Deep sleep: the processor and radio are off and no firmware runs until the
 * timer wakes the chip, which then boots afresh. A diagnostic for telling
 * hard-wired board LEDs from firmware-driven ones, and for seeing what the
 * node itself adds to a dark reading. The sensors stay powered and keep
 * their state, so the TCS3530 board's LEDs stay off. */
static esp_err_t sleep_post(httpd_req_t *req)
{
    if (!may_change(req)) return ESP_OK;
    long ms = 10000;
    query_long(req, "ms", &ms);
    if (ms < 1000 || ms > 60000)
        return send_error(req, "400 Bad Request", "ms 1000..60000");
    cJSON *root = cJSON_CreateObject();
    cJSON_AddNumberToObject(root, "sleeping_ms", ms);
    esp_err_t err = send_json(req, root);
    xTaskCreate(sleep_task, "sleep", 2048, (void *)(uintptr_t)ms, 5, NULL);
    return err;
}

static esp_err_t ota_post(httpd_req_t *req)
{
    if (!may_change(req)) return ESP_OK;
    const esp_partition_t *part = esp_ota_get_next_update_partition(NULL);
    if (!part) return send_error(req, "500 Internal Server Error", "no OTA partition");
    if (req->content_len == 0 || req->content_len > part->size)
        return send_error(req, "400 Bad Request", "body must be a firmware image that fits the slot");

    esp_ota_handle_t ota;
    esp_err_t err = esp_ota_begin(part, OTA_WITH_SEQUENTIAL_WRITES, &ota);
    if (err != ESP_OK) return send_error(req, "500 Internal Server Error", esp_err_to_name(err));

    char *buf = malloc(4096);
    if (!buf) {
        esp_ota_abort(ota);
        return httpd_resp_send_500(req);
    }
    size_t remaining = req->content_len;
    while (remaining && err == ESP_OK) {
        int n = httpd_req_recv(req, buf, remaining < 4096 ? remaining : 4096);
        if (n == HTTPD_SOCK_ERR_TIMEOUT) continue;
        if (n <= 0) { err = ESP_FAIL; break; }
        err = esp_ota_write(ota, buf, n);
        remaining -= n;
    }
    free(buf);
    if (err != ESP_OK) {
        esp_ota_abort(ota);
        return send_error(req, "500 Internal Server Error", "upload failed");
    }
    /* esp_ota_end validates the image; a bad file is rejected here. */
    err = esp_ota_end(ota);
    if (err == ESP_OK) err = esp_ota_set_boot_partition(part);
    if (err != ESP_OK) return send_error(req, "400 Bad Request", esp_err_to_name(err));

    ESP_LOGI(TAG, "OTA written to %s, rebooting", part->label);
    cJSON *root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "written_to", part->label);
    cJSON_AddBoolToObject(root, "rebooting", true);
    err = send_json(req, root);
    xTaskCreate(reboot_task, "reboot", 2048, NULL, 5, NULL);
    return err;
}

/* ---------- setup ---------- */

esp_err_t http_api_start(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.stack_size = 8192;
    cfg.recv_wait_timeout = 30; /* OTA uploads over slow Wi-Fi */
    cfg.lru_purge_enable = true;
    cfg.max_uri_handlers = 16;

    httpd_handle_t server;
    esp_err_t err = httpd_start(&server, &cfg);
    if (err != ESP_OK) return err;

    static const httpd_uri_t routes[] = {
        { .uri = "/info", .method = HTTP_GET, .handler = info_get },
        { .uri = "/scan", .method = HTTP_GET, .handler = scan_get },
        { .uri = "/measure", .method = HTTP_GET, .handler = measure_get },
        { .uri = "/flicker", .method = HTTP_GET, .handler = flicker_get },
        { .uri = "/reg", .method = HTTP_GET, .handler = reg_get },
        { .uri = "/reg", .method = HTTP_POST, .handler = reg_post },
        { .uri = "/ota", .method = HTTP_POST, .handler = ota_post },
        { .uri = "/reboot", .method = HTTP_POST, .handler = reboot_post },
        { .uri = "/sleep", .method = HTTP_POST, .handler = sleep_post },
    };
    for (size_t i = 0; i < sizeof routes / sizeof routes[0]; i++) {
        err = httpd_register_uri_handler(server, &routes[i]);
        if (err != ESP_OK) return err;
    }
    return ESP_OK;
}
