#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

/* One shared I2C master bus. All calls are serialised by an internal mutex. */

esp_err_t bus_init(void);

/* True if a device ACKs its address. */
bool bus_probe(uint8_t addr);

/* Read `len` bytes starting at register `reg` (register pointer auto-increments). */
esp_err_t bus_read(uint8_t addr, uint8_t reg, uint8_t *buf, size_t len);

/* Write `len` bytes starting at register `reg`. len <= 64. */
esp_err_t bus_write(uint8_t addr, uint8_t reg, const uint8_t *buf, size_t len);

esp_err_t bus_read8(uint8_t addr, uint8_t reg, uint8_t *val);
esp_err_t bus_write8(uint8_t addr, uint8_t reg, uint8_t val);

/* Hold the bus across a multi-step sequence so HTTP /reg calls cannot interleave. */
void bus_lock(void);
void bus_unlock(void);
