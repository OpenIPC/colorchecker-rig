#include <string.h>
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_ota_ops.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "http_api.h"
#include "i2c_bus.h"
#include "nvs_flash.h"
#include "sdkconfig.h"
#include "serial_cmd.h"
#include "tcs3448.h"
#include "tcs3530.h"

static const char *TAG = "main";

static void on_wifi_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        ESP_LOGW(TAG, "Wi-Fi disconnected, retrying");
        vTaskDelay(pdMS_TO_TICKS(1000));
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *ev = data;
        ESP_LOGI(TAG, "IP " IPSTR, IP2STR(&ev->ip_info.ip));
        /* Reaching the network is the health check for a freshly flashed
         * image: only now is it kept. Otherwise the bootloader rolls back. */
        esp_ota_mark_app_valid_cancel_rollback();
    }
}

static void wifi_start(void)
{
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_t *netif = esp_netif_create_default_wifi_sta();
    esp_netif_set_hostname(netif, CONFIG_CC_HOSTNAME);

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_wifi_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_wifi_event, NULL));

    wifi_config_t wc = {0};
    strlcpy((char *)wc.sta.ssid, CONFIG_CC_WIFI_SSID, sizeof wc.sta.ssid);
    strlcpy((char *)wc.sta.password, CONFIG_CC_WIFI_PASSWORD, sizeof wc.sta.password);
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE)); /* mains powered; keep latency low */
    ESP_ERROR_CHECK(esp_wifi_start());
}

/* Bring-up report on the serial console, useful before Wi-Fi is configured. */
static void log_bus_report(void)
{
    int found = 0;
    for (int a = 0x08; a <= 0x77; a++) {
        if (bus_probe(a)) {
            ESP_LOGI(TAG, "I2C device at 0x%02x", a);
            found++;
        }
    }
    if (!found) ESP_LOGW(TAG, "no I2C devices found (SDA=%d SCL=%d)", CONFIG_CC_I2C_SDA, CONFIG_CC_I2C_SCL);

    tcs3448_ident_t id;
    esp_err_t err = tcs3448_init(&id);
    if (err == ESP_OK)
        ESP_LOGI(TAG, "TCS3448 ok: id=0x%02x rev=%d aux=%d", id.id, id.revid, id.auxid);
    else
        ESP_LOGW(TAG, "TCS3448 init failed: %s", esp_err_to_name(err));

    tcs3530_ident_t id30 = {0};
    err = tcs3530_init(&id30);
    if (err == ESP_OK)
        ESP_LOGI(TAG, "TCS3530 ok: id=0x%02x rev=0x%02x, LEDs off", id30.id, id30.revid);
    else
        ESP_LOGW(TAG, "TCS3530 init failed: %s (id=0x%02x)", esp_err_to_name(err), id30.id);
}

void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    /* TCS3530 NAKs for ~200 us and TCS3448 for ~600 us after power-on. */
    vTaskDelay(pdMS_TO_TICKS(10));
    ESP_ERROR_CHECK(bus_init());
    log_bus_report();
    ESP_ERROR_CHECK(serial_cmd_start());

    if (strlen(CONFIG_CC_WIFI_SSID) == 0) {
        ESP_LOGW(TAG, "no Wi-Fi SSID configured: serial bring-up only");
        /* Without a network there is no health check to wait for. */
        esp_ota_mark_app_valid_cancel_rollback();
        return;
    }
    wifi_start();
    ESP_ERROR_CHECK(http_api_start());
}
