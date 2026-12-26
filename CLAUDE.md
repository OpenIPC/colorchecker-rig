# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A measuring rig for tuning IP camera ISP settings (AE, AWB, colour) without a human in the loop. A sensor node (ESP32-S3 with two ams OSRAM light sensors) sits next to an X-Rite ColorChecker Classic and reports what light is actually falling on the chart. The lights are not part of this repo: `tools/bulb_check.py` drives dimmable lamps through a `switches` module the user supplies (its top comment lists the calls it needs); everything else only measures.

The lights are usually room lights. Changing one changes the room for whoever is in it, so only switch lights when the user asked for it, and put them back afterwards.

`docs/CALIBRATION.md` is the procedure for calibrating this rig and the log of when each step was last done; follow it, and keep a log like its example table, whenever a calibration tool is run for real.

Status: lux, chromaticity, CCT and flicker from the TCS3530 work. The TCS3448 now behaves under the diffuser, but its spectrum is not usable yet: the relative sensitivity of its bands still has to be measured under a known light. Scene setting, chart scoring and camera capture are not written yet.

## Commands

```sh
scripts/cc info                       # node health, both sensors
scripts/cc light                      # lux, x, y, CCT, Duv with uncertainty range
scripts/cc flicker [--rate HZ]        # flicker peaks, each marked confirmed or not
scripts/cc measure                    # raw counts from both sensors
python3 -m unittest discover -s tests -t .      # host tests; no hardware needed
cc -std=c11 -Wall -Wextra -Werror -I firmware/main firmware/main/access.c \
   firmware/test/test_access.c -o /tmp/test_access && /tmp/test_access   # firmware logic that runs on the host
uv run --quiet --with mcp --with numpy python -m cc.mcp_server   # MCP server (stdio), as in .mcp.json

# firmware (ESP-IDF v5.5; source its export.sh first, from bash)
cd firmware && idf.py build
curl --noproxy '*' -X POST --data-binary @build/cc-sensor.bin http://$CC_SENSOR_HOST/ota   # update over Wi-Fi
idf.py -p /dev/ttyACM0 flash                    # update over USB
python tools/serial_cmd.py info                 # serial console (needs pyserial, which ESP-IDF's Python has)
```

The host code needs `numpy` and `scipy` (install them with pip or your package manager). `CC_SENSOR_HOST` selects the node (IP address or a resolvable name); the default is `sensor-01`, the hostname the firmware gives to DHCP. A static DHCP lease for the node saves trouble. `SWITCHES_DIR` points `tools/bulb_check.py` at the directory holding the user's `switches` module.

Tables in `data/` are generated; regenerate rather than edit:

```sh
uv run --with colour-science python tools/build_reference_data.py   # CIE observer, illuminants, ColorChecker
python3 tools/extract_tcs3530_response.py     # from the datasheet's vector plot
python3 tools/extract_tcs3448_response.py     # from the datasheet's bitmap plot
python3 tools/calibrate_tcs3530_gain.py       # measures this unit; needs steady light
```

The extractors read `docs/datasheets/*.pdf`, which is not tracked. Sources: TCS3530 DS001080 v3-00 and TCS3448 DS001121 v1-01 from ams OSRAM or its distributors; see `NOTICE.md`.

## Architecture

- **Firmware (`firmware/main/`) owns timing and returns raw counts only.** All colour maths is on the host, so most changes need no reflash. `i2c_bus.c` is one shared bus under a recursive mutex; `tcs3448.c` and `tcs3530.c` are the drivers; `http_api.c` is the JSON API (documented in `http_api.h`) and `serial_cmd.c` mirrors part of it on the USB console as lines starting with `@ `.
- **`GET /reg` and `POST /reg` expose raw I2C registers.** New driver features are worked out against the real chip with `tools/reg.py` first, then moved into firmware. Both drivers were built this way; the datasheets alone were not enough.
- **Host library (`cc/`):** `sensor.py` is the HTTP client (stdlib only, bypasses the proxy). `color.py` turns TCS3530 counts into lux/xy/CCT. `flicker.py` analyses flicker captures. `spectrum.py` reconstructs a spectrum from TCS3448 bands (simulated data only so far). `rig.py` holds the user-level operations.
- **Front-ends are thin.** `scripts/cc` and `cc/mcp_server.py` both call `cc/rig.py`, so they behave the same. The MCP docstrings are what agents read: when a tool's meaning, ranges or caveats change, update them.
- **State-changing requests are gated** by `may_change()` in `http_api.c`: refused with an `Origin` header (a web page made them), and checked against `CONFIG_CC_API_TOKEN` when that is set. Any new POST handler must call it first. The decision lives in `access.c`, which uses only the C library and is tested on the host by `firmware/test/test_access.c`; CI cannot see whether a handler forgets to call `may_change()`, or what the device answers.
- **OTA has rollback.** A new image is only kept once it gets an IP address; otherwise the bootloader returns to the previous one. Changing `partitions.csv` needs a USB flash.

## How the colour numbers are derived

`cc/color.py` has no reference instrument behind it. The TCS3530's response curves come from the datasheet plot, channel sensitivities from the datasheet's typical values, and a 3x3 matrix to CIE XYZ is fitted over 26 reference spectra (model error about 1 % in lux, 0.001 to 0.004 in u'v'). Readings are normalised with this unit's measured gain ratios (`data/tcs3530_gain.json`).

So repeatability is very good (about 0.1 %) and absolute accuracy is unverified: every result carries an `uncertainty` range from the datasheet's unit-to-unit limits. Report differences between readings with confidence and absolute values with that caveat. Do not tune the model to make the bulbs' nominal kelvin values come out right; those are not a reference.

## Things that will bite you

- **Both sensors sit under one PTFE diffuser sheet and the TCS3448 is useless without it.** Bare, its bands respond differently to light from different directions: two identical bulbs differed by 1.0x to 3.4x depending on the band. Under the sheet the bands agree within about 3 % and track the TCS3530. Readings taken with the sheet off must not be compared between lights. If the sheet is changed or moved, `data/tcs3530_diffuser.json` and any bulb table or band scales must be re-measured.
- **The node lives in a printed housing clamped to the chart's left edge** (`hardware/housing/`), sheet held in the lid behind a 36 x 20 mm window. A bulb check with the housing facing the lights showed it behaves like a loose sheet lying on the sensors, and it blocks the ESP32's red LED from the sensors (window covered: 0.006 lux).
- **A chart standing upright under ceiling lights gets little light:** the reference room gave 8.5 lux at about 2980 K on the upright chart against 76 lux at 4026 K facing the ceiling. Most of it is wall bounce, so it is warmer and two identical lamps differed by 7 to 10 % in colour there. That is the room, not a sensor fault.
- **The sheet dims and tints the light:** it passes 44 % in X and Y and 39 % in Z. `cc/color.py` divides that out using `data/tcs3530_diffuser.json`, measured by `tools/diffuser_cal.py` with the sheet lifted and replaced. `tools/calibrate_tcs3530_gain.py` and anything else that reads raw counts sees the dimmed light.
- **The TCS3448 is short of light** behind the sheet: use about 200 ms per pass (`atime=119, astep=599`) in ordinary room light, not the 50 ms default.
- **The TCS3530 board's four white LEDs are lit at power-on.** They are switched by the sensor's VSYNC/GPIO pin; `tcs3530_init` drives it low. Don't repurpose that pin.
- **TCS3530 registers read 0xFF until the oscillator is on** (`OSCEN`, 0x7F), yet the ID register answers regardless, so an ID match does not prove the chip is running.
- **TCS3530 flicker:** never set the "infinite samples" bit (it adds 0.5 ms per sample); sample time below 52 gives no data; a capture is one sequence of at most 2048 samples; ignore the spurious line at half the sample rate. Samples integrate over their period, so `flicker.analyze(..., integrating=True)` for real captures.
- **TCS3448 `ASTATUS` describes the previous measurement,** and its flicker slots saturate long before the spectral bands and set the chip's saturation flags. The driver accounts for both.
- **Opening `/dev/ttyACM0` can reset the node:** RTS high with DTR low is reset. `tools/serial_cmd.py` lowers RTS before opening and DTR after; copy that order.
- **A fresh or bricked board** needs BOOT held while plugging in the native USB port, then `esptool.py --after watchdog_reset chip_id` once after flashing. The connector labelled UART does not work on this board.
- **Smart bulbs:** their reported kelvin is nominal and can be wrong outright. Dimming is far from linear (50 % gave about 16 % of the light on the reference bulbs). After changing a bulb wait about 4 s before measuring, and leave about 2 s between changes to one bulb.
- **The ESP32 board's red LED is its power indicator and is hard-wired:** it stayed lit through a 20 s deep sleep (`POST /sleep`), so no firmware can switch it off. Cover it or keep it out of the sensors' and the camera's view.

## Private data

`firmware/sdkconfig.defaults.local` holds the Wi-Fi password and is gitignored, as are `firmware/sdkconfig`, `runs/` (raw measurement logs) and `docs/datasheets/*.pdf`. Don't commit them or copy the password into tracked files. Keep addresses, hostnames and other details of a particular lab out of tracked files too.
