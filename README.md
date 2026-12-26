# colorchecker-rig

A small light-measuring node that stands next to an X-Rite ColorChecker
Classic and tells software what light is actually falling on the chart: lux,
chromaticity, colour temperature and flicker. It exists so that a script or a
coding agent can tune an IP camera's ISP (auto exposure, white balance,
colour) against known conditions without a person reading a light meter.

![The sensor node in its printed housing, clamped to a ColorChecker Classic](docs/assembly.jpg)

It is an ESP32-S3 with two ams OSRAM sensors behind one PTFE diffuser, in a
3D-printed box that clamps to the edge of the chart:

| Part | Role |
|---|---|
| TCS3530 (XYZ + IR + flicker) | lux, CIE xy, CCT and Duv; flicker frequency and depth up to a few kHz |
| TCS3448 (11 visible bands + NIR) | coarse spectrum of the light (raw counts today; see Status) |
| ESP32-S3 | reads both over I2C, serves raw counts as JSON over Wi-Fi |
| Host library, CLI and MCP server | turn counts into colour numbers; all the maths is on the host |

## Status

Working: lux, chromaticity, CCT and Duv from the TCS3530, each with an
uncertainty range; flicker analysis with alias rejection; firmware with OTA
update and rollback; the printed housing and chart stand.

Not done yet: a usable spectrum from the TCS3448 (its bands still need to be
scaled against a known light), setting a scene to a target lux and CCT,
scoring a camera frame of the chart, and camera capture.

**How far to trust the numbers.** There is no reference instrument behind
this. Repeatability is very good (about 0.1 %), so differences between two
readings can be trusted. Absolute values rest on datasheet typical values and
are reported with the range allowed by the datasheet's unit-to-unit limits.

## Build one

1. **Electronics:** parts list and wiring are in [`hardware/`](hardware/README.md).
   Four wires per sensor board, no level shifters.
2. **Firmware:** needs [ESP-IDF](https://docs.espressif.com/projects/esp-idf/) v5.5.

   ```sh
   cd firmware
   cp sdkconfig.defaults.local.example sdkconfig.defaults.local   # Wi-Fi name and password
   idf.py build
   idf.py -p /dev/ttyACM0 flash        # native USB port of the dev board
   ```

   Later updates go over Wi-Fi:
   `curl -X POST --data-binary @build/cc-sensor.bin http://<node>/ota`
   (add `-H "X-CC-Token: <token>"` if you set one, see below).
3. **Housing:** print the six parts in [`hardware/housing/`](hardware/housing/README.md),
   cut a 42 x 26 mm piece of 0.5 mm PTFE sheet for the diffuser, close with
   six M3 x 12 screws.
4. **Calibrate:** follow [`docs/CALIBRATION.md`](docs/CALIBRATION.md). The
   gain and diffuser files in `data/` belong to the reference unit.

## Use it

The host code needs Python 3 with `numpy` and `scipy`. Point it at the node
with `CC_SENSOR_HOST` (an IP address, or a name your network resolves; the
firmware asks DHCP for the hostname `sensor-01`).

```sh
export CC_SENSOR_HOST=192.168.1.50
scripts/cc info       # node health, both sensors
scripts/cc light      # lux, x, y, CCT, Duv with uncertainty range
scripts/cc flicker    # flicker peaks, each marked confirmed or not
scripts/cc measure    # raw counts from both sensors
python3 -m unittest discover -s tests -t .    # host tests, no hardware needed
```

For agents there is an MCP server over stdio (`.mcp.json` starts it with
`uv`), with the tools `sensor_info`, `scene_measure`, `scene_flicker` and
`sensor_raw`.

### HTTP API of the node

| Request | Returns |
|---|---|
| `GET /info` | firmware, uptime, reset reason, sensor IDs |
| `GET /scan` | I2C addresses that answer |
| `GET /measure` | raw counts from both sensors (`gain`, `atime`, `astep`, `xgain`, `xsamples`, `auto`) |
| `GET /flicker` | TCS3530 flicker samples (`samples`, `sample_time`, `gain`, `auto`) |
| `GET /reg`, `POST /reg` | raw I2C register read and write, for driver work |
| `POST /ota` | flash the firmware image in the request body, reboot into it |
| `POST /reboot`, `POST /sleep` | restart; deep sleep for 1 to 60 s |

Reading is open to anyone who can reach the node. The four `POST` requests
change it, so they are refused when a web page in a browser sends them (any
request with an `Origin` header), and you can require a token for them: set
`CONFIG_CC_API_TOKEN` in `firmware/sdkconfig.defaults.local`, then send it as
an `X-CC-Token` header (`tools/reg.py` takes it from `CC_SENSOR_TOKEN`).
Without a token, anything on the network can reflash the node: keep it on a
network you trust either way, since the token travels in clear text.

## Things worth knowing before you start

- **The diffuser is not optional.** Without it the TCS3448's bands respond
  differently to light from different directions: two identical lamps
  differed by up to a factor of 3.4 in some bands. Under a PTFE sheet they
  agree within about 3 %.
- **A chart standing upright under ceiling lights is dimly lit.** The
  reference room gave 8.5 lux on the upright chart against 76 lux on a
  surface facing the ceiling. Aim a lamp at the chart.
- **Lights are not part of this repository.** `tools/bulb_check.py` can drive
  dimmable lamps through a small `switches` module you provide; its top
  comment lists the three calls it needs. Everything else only measures.
- `CLAUDE.md` holds the detailed notes for anyone, human or agent, changing
  the code: architecture, how the colour numbers are derived and the chip
  quirks found along the way.

## Licence

MIT, see [`LICENSE`](LICENSE). Sources of the data tables are listed in
[`NOTICE.md`](NOTICE.md).
