idf_component_register(
    SRCS "main.c" "i2c_bus.c" "tcs3448.c" "tcs3530.c" "http_api.c" "serial_cmd.c" "access.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES esp_wifi esp_netif esp_event nvs_flash esp_http_server
                  esp_driver_i2c app_update json esp_timer
                  esp_driver_usb_serial_jtag)
