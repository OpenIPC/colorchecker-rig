#include "i2c_bus.h"

#include <string.h>
#include "driver/i2c_master.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "sdkconfig.h"

#define XFER_TIMEOUT_MS 100
#define MAX_WRITE 64

static i2c_master_bus_handle_t s_bus;
static i2c_master_dev_handle_t s_dev[128]; /* created on first use */
static SemaphoreHandle_t s_lock;           /* recursive */

void bus_lock(void) { xSemaphoreTakeRecursive(s_lock, portMAX_DELAY); }
void bus_unlock(void) { xSemaphoreGiveRecursive(s_lock); }

esp_err_t bus_init(void)
{
    s_lock = xSemaphoreCreateRecursiveMutex();
    if (!s_lock) return ESP_ERR_NO_MEM;

    i2c_master_bus_config_t cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = CONFIG_CC_I2C_SDA,
        .scl_io_num = CONFIG_CC_I2C_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        /* The sensor boards carry their own 10k pull-ups; the weak internal
         * ones only keep the lines defined when nothing is plugged in. */
        .flags.enable_internal_pullup = true,
    };
    return i2c_new_master_bus(&cfg, &s_bus);
}

static esp_err_t dev_for(uint8_t addr, i2c_master_dev_handle_t *out)
{
    if (addr > 0x7F) return ESP_ERR_INVALID_ARG;
    if (!s_dev[addr]) {
        i2c_device_config_t dc = {
            .dev_addr_length = I2C_ADDR_BIT_LEN_7,
            .device_address = addr,
            .scl_speed_hz = CONFIG_CC_I2C_HZ,
        };
        esp_err_t err = i2c_master_bus_add_device(s_bus, &dc, &s_dev[addr]);
        if (err != ESP_OK) return err;
    }
    *out = s_dev[addr];
    return ESP_OK;
}

bool bus_probe(uint8_t addr)
{
    bus_lock();
    esp_err_t err = i2c_master_probe(s_bus, addr, 50);
    bus_unlock();
    return err == ESP_OK;
}

esp_err_t bus_read(uint8_t addr, uint8_t reg, uint8_t *buf, size_t len)
{
    i2c_master_dev_handle_t dev;
    bus_lock();
    esp_err_t err = dev_for(addr, &dev);
    if (err == ESP_OK)
        err = i2c_master_transmit_receive(dev, &reg, 1, buf, len, XFER_TIMEOUT_MS);
    bus_unlock();
    return err;
}

esp_err_t bus_write(uint8_t addr, uint8_t reg, const uint8_t *buf, size_t len)
{
    if (len > MAX_WRITE) return ESP_ERR_INVALID_SIZE;
    uint8_t tmp[MAX_WRITE + 1];
    tmp[0] = reg;
    memcpy(tmp + 1, buf, len);

    i2c_master_dev_handle_t dev;
    bus_lock();
    esp_err_t err = dev_for(addr, &dev);
    if (err == ESP_OK)
        err = i2c_master_transmit(dev, tmp, len + 1, XFER_TIMEOUT_MS);
    bus_unlock();
    return err;
}

esp_err_t bus_read8(uint8_t addr, uint8_t reg, uint8_t *val)
{
    return bus_read(addr, reg, val, 1);
}

esp_err_t bus_write8(uint8_t addr, uint8_t reg, uint8_t val)
{
    return bus_write(addr, reg, &val, 1);
}
