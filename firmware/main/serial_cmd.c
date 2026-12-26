#include "serial_cmd.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "driver/usb_serial_jtag.h"
#include "driver/usb_serial_jtag_vfs.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "http_api.h"

/*
 * Line commands on the USB serial console, for use without Wi-Fi:
 *
 *   info
 *   scan
 *   measure [gain] [atime] [astep] [xgain] [xsamples] [auto]
 *                                             same meaning as GET /measure
 *   reboot
 *
 * Each reply is one line starting with "@ " followed by JSON, so a host
 * script can pick replies out from between log lines.
 */

#define USAGE_MEASURE "measure [gain] [atime] [astep] [xgain] [xsamples] [auto]"

static void reply(cJSON *root)
{
    char *s = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    if (s) {
        printf("@ %s\n", s);
        cJSON_free(s);
    }
}

static void reply_error(const char *msg)
{
    cJSON *root = cJSON_CreateObject();
    cJSON_AddStringToObject(root, "error", msg);
    reply(root);
}

static void run(char *line)
{
    char *save;
    char *cmd = strtok_r(line, " \t", &save);
    if (!cmd) return;

    if (!strcmp(cmd, "info")) {
        reply(api_info_json());
    } else if (!strcmp(cmd, "scan")) {
        reply(api_scan_json());
    } else if (!strcmp(cmd, "measure")) {
        api_measure_args_t args = API_MEASURE_DEFAULTS;
        long autog = 1;
        long *slots[] = { &args.gain, &args.atime, &args.astep, &args.xgain, &args.xsamples,
                          &autog };
        for (size_t i = 0; i < sizeof slots / sizeof slots[0]; i++) {
            char *tok = strtok_r(NULL, " \t", &save);
            if (!tok) break;
            char *end;
            *slots[i] = strtol(tok, &end, 0);
            if (end == tok || *end) {
                reply_error(USAGE_MEASURE);
                return;
            }
        }
        args.auto_gain = autog != 0;
        bool ok;
        reply(api_measure_json(&args, &ok));
    } else if (!strcmp(cmd, "reboot")) {
        cJSON *root = cJSON_CreateObject();
        cJSON_AddBoolToObject(root, "rebooting", true);
        reply(root);
        vTaskDelay(pdMS_TO_TICKS(200));
        esp_restart();
    } else {
        reply_error("commands: info, scan, " USAGE_MEASURE ", reboot");
    }
}

static void serial_task(void *arg)
{
    char line[96];
    size_t n = 0;
    bool overflow = false;

    for (;;) {
        uint8_t c;
        if (usb_serial_jtag_read_bytes(&c, 1, portMAX_DELAY) != 1) continue;
        if (c == '\r' || c == '\n') {
            if (overflow) {
                reply_error("line too long");
            } else if (n) {
                line[n] = 0;
                run(line);
            }
            n = 0;
            overflow = false;
        } else if (n < sizeof line - 1) {
            line[n++] = c;
        } else {
            overflow = true;
        }
    }
}

esp_err_t serial_cmd_start(void)
{
    usb_serial_jtag_driver_config_t cfg = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    esp_err_t err = usb_serial_jtag_driver_install(&cfg);
    if (err != ESP_OK) return err;
    usb_serial_jtag_vfs_use_driver(); /* route printf/logs through the driver too */

    return xTaskCreate(serial_task, "serial_cmd", 6144, NULL, 5, NULL) == pdPASS ? ESP_OK
                                                                              : ESP_ERR_NO_MEM;
}
