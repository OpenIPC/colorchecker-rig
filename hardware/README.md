# Hardware

## Parts

| Part | Notes |
|---|---|
| ESP32-S3-DevKitC-1 style board, N16R8 | 16 MB flash is used for two OTA slots. Two USB-C ports; the firmware console is on the native USB one. |
| TCS3530 breakout (RTrobot) | Header: INT, SDA, SCL, VCC, GND. Has its own 1.8 V regulator and I2C level shifter; four white LEDs around the sensor. |
| TCS3448 breakout (RTrobot) | Header: GND, VCC, SCL, SDA plus two unlabelled holes. Sold as a 3.3 to 5 V module; two white LEDs beside the sensor, off unless firmware drives them. |
| Perfboard, 50 x 100 mm, 1.7 mm thick, 2.54 mm grid | Carries everything; the housing is sized for it. |
| PTFE (Teflon) sheet, 0.5 mm, matte | Diffuser, cut to 42 x 26 mm. |
| 6 x M3 x 12 socket cap screws | Four close the box, two hold the clamp. They form their own thread in the plastic. |
| X-Rite / Calibrite ColorChecker Classic | The card version: 290 x 204 mm, 1.5 mm thick. |
| USB-C cable and supply | Power only; data goes over Wi-Fi. |

Other breakouts of the same chips should work if they also regulate and
level-shift on board. Both chips are 1.8 V parts: their SDA and SCL pins must
not see 3.3 V directly.

## Wiring

Both sensor boards share one I2C bus. Four wires each, soldered point to
point on the perfboard:

| Sensor board pin | ESP32-S3 pin |
|---|---|
| VCC (both boards) | 3V3 |
| GND (both boards) | GND |
| SDA (both boards) | GPIO8 |
| SCL (both boards) | GPIO9 |

```
            ESP32-S3-DevKitC
      3V3 ──┬──────────────┐
      GND ──┼─┬────────────┼─┐
    GPIO8 ──┼─┼─┬──────────┼─┼─┐        SDA
    GPIO9 ──┼─┼─┼─┬────────┼─┼─┼─┐      SCL
            │ │ │ │        │ │ │ │
           VCC GND SDA SCL VCC GND SDA SCL
            TCS3530 board    TCS3448 board
              (0x39)           (0x59)
```

- **Power from 3V3, not 5 V,** so the boards' pull-ups hold the bus at 3.3 V.
- **No extra pull-ups or level shifters.** The boards carry them. A bus scan
  (`GET /scan`) that shows exactly `0x39` and `0x59` proves the wiring.
- **INT pins and the TCS3448's two unlabelled holes stay unconnected.** The
  firmware polls the status registers.
- **The TCS3530 board's four white LEDs light up at power-on.** They are
  switched by the sensor's VSYNC/GPIO pin, which the firmware drives low at
  start-up; `GET /info` reports `leds_off: true` once that has worked.
- The pins can be changed in `idf.py menuconfig` under "Colour-checker sensor
  node" (`CC_I2C_SDA`, `CC_I2C_SCL`).

## Layout on the perfboard

The housing expects this layout. Looking at the sensor side with the sensor
end down, x runs to the right and y upwards from the lower left corner:

| What | Where |
|---|---|
| Sensor boards | on one face, at one short end; the TCS3448 chip at about x 9, y 25 mm and the TCS3530 chip at about x 33, y 19 mm |
| ESP32 board | on the other face, lying flat across the board, covering y 33 to 61 mm; USB-C ports sticking out 6 mm past one long edge, antenna 8 mm past the other |
| Corner holes | the perfboard's own mounting holes, about 2.7 mm and 3.0 mm in from the edges; the housing's pegs go through them |
| Heights | parts rise about 5 mm above the board on the sensor side and 8 mm on the ESP32 side |

If your layout differs, change the parameters at the top of
`housing/housing.scad` (`chip48`, `chip30`, `esp_y0`, `esp_w`, `usb_out`,
`ant_out`, `above`, `below`, `win`) and print `housing/coupon.scad` first: it
is an 18-minute fit gauge for the board outline, the connectors and the
corner holes.

## First power-up

1. Hold BOOT while plugging in the native USB port, flash, then run
   `esptool.py --after watchdog_reset chip_id` once. A board that still runs
   a factory demo cannot enter the bootloader on its own.
2. `scripts/cc info`: both sensors `ok`, `leds_off: true`.
3. Cover the sensors: counts fall. Uncover: they rise.

The dev board's red power LED cannot be switched off by firmware. Inside the
closed housing it does not reach the sensors (0.006 lux with the window
covered), but keep it out of the camera's view.
