#pragma once
#include "esp_err.h"

/* Starts the line-command reader on the USB serial console. See serial_cmd.c. */
esp_err_t serial_cmd_start(void);
