# Calibration

What has to be measured on this particular rig before its numbers mean
anything, in the order to do it, and when each step must be repeated.
`../CLAUDE.md` describes the code; this file is the procedure.

There is no reference instrument behind any of this. The steps below remove
what can be removed without one (gain errors, the diffuser, drift) and leave
the sensor's own unit-to-unit offset, which every result reports as its
`uncertainty` range.

## Before any step

1. **Node healthy.** `scripts/cc info` shows both sensors `ok` and
   `leds_off: true`.
2. **Room dark apart from the lights under test.** Blinds closed or evening.
   With every bulb off, `scripts/cc light` should read well under 0.1 lux
   (0.03 lux in the reference build).
3. **Bulbs warmed up for ten minutes** at the setting used. They lose 2 to
   3 % of their output in the first minutes after being switched on, which is
   larger than anything these steps try to measure.
4. **Nothing moves.** Board, diffuser and chart stay where they are for the
   whole step. Nobody walks between the lights and the sensors.
5. **Lights are only switched with the agreement of whoever uses the
   room,** and put back afterwards.

## The steps

| # | Step | Tool | Needs the user's hands | Result |
|---|---|---|---|---|
| 1 | Gain ratios of the TCS3530 | `tools/calibrate_tcs3530_gain.py` | no | `data/tcs3530_gain.json` |
| 2 | Diffuser transmission | `tools/diffuser_cal.py` | yes: lift and replace the diffuser | `data/tcs3530_diffuser.json` |
| 3 | Check against the bulbs | `tools/bulb_check.py` | no, but it switches the lights | table on screen, `runs/bulb_check_*.json` |
| 4 | Band scales of the TCS3448 | not written yet | daylight on the sensors | – |
| 5 | Bulb table for scene setting | not written yet | no, but it switches the lights | – |

Steps 1 and 2 feed `cc/color.py`. Step 3 changes nothing; it shows whether
the result is believable. Steps 4 and 5 are planned and listed so their
place in the order is clear.

### 1. Gain ratios of the TCS3530

The sensor's gain steps are nominally powers of two. The real ones are 3 to
12 % lower at the top and differ per channel, so readings taken at different
gains only agree after this correction. It is a property of the chip's
electronics: the diffuser, the position and the lights do not affect it.

```sh
python3 tools/calibrate_tcs3530_gain.py --rounds 3     # about 2 minutes
```

- Needs steady light of roughly 20 lux or more at the sensors, so the lowest
  gains still collect a few hundred counts. It does not switch any lights.
- Accept if the printed spread is under about 0.3 % for gain codes 2 to 12
  (codes 0 and 1 are noisier because the counts are tiny).
- Typical result relative to code 8: code 9 = 1.91 to 1.94, code 12 = 14.1
  to 14.5.

### 2. Diffuser transmission

The PTFE sheet over the sensors passes under half the light and less blue
than red. This step measures that per TCS3530 channel, so lux and colour
describe the light arriving at the sheet rather than the light behind it.

The diffuser should be a cap (sheet plus opaque collar) that is held firmly
but lifts off as one piece and seats the same way every time. Then this step
can be repeated later. If it is ever glued down for good, run this step
immediately before gluing, with the cap seated exactly as it will stay.

The step needs a person to take the cap off and put it back. Each time, stop
and ask explicitly, then wait for the answer: do not take a reading on the
assumption that it has been done.

```sh
python3 tools/diffuser_cal.py with       # cap on
#   ask the user to lift the cap straight off without touching the board; wait
python3 tools/diffuser_cal.py without    # cap off
#   ask the user to seat the cap again; wait
python3 tools/diffuser_cal.py with       # cap on again
python3 tools/diffuser_cal.py finish
```

- Light: white, steady, the same throughout. All bulbs on at one setting is
  fine. Each stage takes about 4 s.
- "Cap off" means the whole cap, collar included. The reference is the bare
  sensor, which is what the datasheet model in `cc/color.py` describes.
- The two "cap on" stages bracket the bare one. If they differ by more than
  4 % the tool refuses: the light or the board changed, start again. A
  smaller difference is treated as slow drift and interpolated in time.
- Accept if the printed drift is under 1 % (it was 2.5 % on 2026-11-24
  because the bulbs were still warming up; see "Before any step").
- Expect 40 to 50 % for X and Y with Z a few points lower for 0.5 mm PTFE.
  A very different result means the cap was not seated or something shaded
  the sensors.
- One factor per channel is exact only for light like the calibration light.
  Because the sheet passes less blue, strongly coloured light is corrected
  slightly wrong.

After `finish`, check that it took effect: `scripts/cc light` must show
`"diffuser_corrected": true`, and lux must be about 1 / transmission times
what it was before.

### 3. Check against the bulbs

Not a calibration: the bulbs' kelvin values are nominal, and nothing here may
be tuned to make them come out right. It answers two questions.

```sh
python3 tools/bulb_check.py              # about 3 minutes; switches bulb-01..03
```

It turns the bulbs off, measures the leftover light, lights each bulb alone
at 3000, 4000 and 6000 K, sweeps the dimmer on the last one, and restores the
states the bulbs reported.

- **Is the measurement consistent?** bulb-01 and bulb-03 are the same model
  and must read the same colour temperature at each setting, within about
  1 %. Lux must not depend on the colour setting. The sum of the bulbs
  measured alone plus the leftover light must match all of them together.
- **Do the TCS3448 bands behave?** For two bulbs, the ratio of net counts
  must be nearly the same in every band and match the TCS3530's lux ratio.
  Under the diffuser the bands agree within about 3 %; without it they
  differed by up to a factor of three. A wide spread means the diffuser has
  moved off that sensor.
- Known and not a fault: readings sit 8 to 17 % below the bulbs' nominal
  kelvin; the 50 % dimmer step reads several hundred kelvin cooler than its
  neighbours; dimming is far from linear.

### 4. Band scales of the TCS3448 (planned)

The eleven visible bands have different, unknown sensitivities, so their
counts are not a spectrum. They will be scaled against a light whose spectrum
is known: daylight on the sensors with the bulbs off, taking the daylight
spectrum from the colour temperature the TCS3530 reports. To be done with the
cap in place, which folds the diffuser into the scales.

### 5. Bulb table (planned)

Lux and colour of each bulb across its dimmer and colour range, at the final
position of the chart and sensor head. Needed for setting a scene to a target
without long trial and error.

## When to repeat

| What changed | Repeat |
|---|---|
| Diffuser cap replaced, re-sanded, re-seated differently, or its height changed | 2, 3, 4 |
| Sensor head or chart moved, bulbs moved or swapped | 3, 5 |
| A sensor board replaced | 1 (TCS3530), 2, 3, 4 |
| A bulb replaced or its colour range changed | 3, 5 |
| Firmware or host code changed | nothing, unless the change touches gain, timing or the conversion itself; then 3 |
| Six months have passed | 3, as a drift check; the others only if 3 looks different from the log below |

The reference tables in `data/` that come from datasheets and CIE data
(response curves, observer, illuminants, ColorChecker reflectances) do not
depend on this rig and are regenerated only when their sources change; see
`CLAUDE.md`.

## Example results from the reference build

Keep a log like this for your own unit: add a line whenever a step is run for
real. Raw data from steps 2 and 3 is kept in `runs/`, which is not tracked.
The lights were three ceiling bulbs, two of them (bulb-01, bulb-03) the same
model.

| Date | Step | Conditions | Result |
|---|---|---|---|
| 2026-11-19 | 1 | bare sensors facing up, three bulbs on, about 60 lux | codes 9 to 12: 1.91-1.94, 3.76-3.82, 7.33-7.49, 14.08-14.50; spread under 0.3 % above code 1 |
| 2026-11-19 | 3 | bare sensors facing up | bulb-01/03: 2653/2642, 3687/3688, 5444/5428 K, 14.8 and 16.5 lux; TCS3448 bands differ 1.0x to 3.4x between the two bulbs (no diffuser) |
| 2026-11-24 | 3 | loose PTFE sheet over both sensors | TCS3448 bands agree within 3 % (1.11-1.19 against a lux ratio of 1.17); uncorrected readings low and warm, as expected |
| 2026-11-24 | 2 | loose PTFE sheet, three bulbs at 4000 K, still warming up | X 0.446, Y 0.442, Z 0.387, IR 0.480; drift 2.5 %, interpolated; afterwards 56 lux at about 3780 K |
| 2026-12-25 | 3 | sensors in the printed housing, standing upright beside the chart on a desk under ceiling lights | all three on: 8.5 lux at about 2980 K. The two identical bulbs differ 7 to 10 % in colour and the TCS3448 bands run 1.08 to 1.53 against a lux ratio of 1.28: an upright surface under ceiling lights is lit mostly by wall bounce, which differs per bulb |
| 2026-12-25 | 3 | same housing, laid on its back, window facing the ceiling | bulb-01/03: 2667/2645, 3744/3743, 5582/5566 K, 21.9 and 23.1 lux; TCS3448 bands 0.92-0.96 against a lux ratio of 0.95; all three on at 4000 K: 75.7 lux, 4026 K. Matches the loose-sheet behaviour, so the housing window does not distort the reading |

`data/tcs3530_diffuser.json` and `data/tcs3530_gain.json` in this repository
are the reference unit's values. The gain file belongs to one chip and the
diffuser file to one sheet: run steps 1 and 2 on your own build. In the
reference build step 2 was measured with the sheet lying loose on the board
and has not been repeated inside the housing; the face-up check above shows
the housing behaves like the loose sheet but does not measure the
transmission itself.
