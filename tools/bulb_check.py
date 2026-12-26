#!/usr/bin/env python3
"""Checks the TCS3530 colour model against the bulbs' nominal settings.

    python3 tools/bulb_check.py [bulb-01 bulb-02 ...]

Turns every listed bulb off, measures what is left (daylight, monitors), then
lights one bulb at a time at 3000, 4000 and 6000 K and measures again. The
leftover light is subtracted in XYZ, interpolated in time between the "all
off" readings taken before and after each bulb, since daylight drifts. Ends
with a brightness sweep on the last bulb and puts every bulb back as it was.

Prints a table and writes all raw readings to runs/bulb_check_<time>.json.
The bulbs' kelvin values are only nominal, so agreement here is a sanity
check, not a calibration.
"""
import datetime
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
# The lights are driven by a separate library that is not part of this repo.
# Point SWITCHES_DIR at a directory containing a `switches` module (or put one
# on PYTHONPATH) that provides:
#   light_status(name) -> {"power": "ON"|"OFF", "mode", "brightness", "kelvin", ...}
#   light_set(name, brightness=..., kelvin=..., color=...) -> the new state
#   set_power(name, "on"|"off")
#   SwitchError, raised with "unreachable" in the message when a bulb
#   does not answer (the call is then retried)
if os.environ.get("SWITCHES_DIR"):
    sys.path.insert(0, os.environ["SWITCHES_DIR"])
    sys.path.insert(0, os.path.join(os.environ["SWITCHES_DIR"], "sw"))
try:
    import switches  # noqa: E402
except ImportError:
    sys.exit("bulb_check needs a `switches` module to drive the lights: "
             "set SWITCHES_DIR, see the comment at the top of this file")

from cc import color  # noqa: E402
from cc.sensor import Sensor  # noqa: E402

KELVINS = (3000, 4000, 6000)
DIMMER = (100, 50, 25, 10)
SETTLE_S = 4.0
CHANGE_GAP_S = 2.3  # the switches library allows one change per bulb every 2 s

sensor = Sensor()
log = []
last_change = {}


def change(name, fn, *args, **kw):
    wait = CHANGE_GAP_S - (time.time() - last_change.get(name, 0))
    if wait > 0:
        time.sleep(wait)
    # The bulbs sit on weak Wi-Fi and now and then miss a request.
    for attempt in range(4):
        try:
            result = fn(name, *args, **kw)
            break
        except switches.SwitchError as e:
            if "unreachable" not in str(e) or attempt == 3:
                raise
            print(f"{name}: {e}; retrying", file=sys.stderr)
            time.sleep(4)
    last_change[name] = time.time()
    return result


def read(label, n=3):
    """Mean XYZ of n readings, the time they were taken, and their lux spread."""
    xyz, raws = [], []
    for _ in range(n):
        # 200 ms per pass for the TCS3448: behind the diffuser a single bulb
        # gives it only tens of counts at the default 50 ms.
        raw = sensor.measure(atime=119, astep=599)
        light = color.tcs3530_light(raw["tcs3530"])
        if not light["valid"]:
            raise SystemExit(f"{label}: invalid reading {light['warnings']}")
        xyz.append(light["xyz"])
        raws.append(raw)
    xyz = np.array(xyz)
    entry = {"label": label, "time": time.time(), "xyz": xyz.mean(axis=0).tolist(),
             "lux_spread_pct": float(100 * np.ptp(xyz[:, 1]) / xyz[:, 1].mean()), "raw": raws}
    log.append(entry)
    return entry


def ambient_at(t, before, after):
    f = (t - before["time"]) / (after["time"] - before["time"])
    return (1 - f) * np.array(before["xyz"]) + f * np.array(after["xyz"])


def main():
    bulbs = sys.argv[1:] or ["bulb-01", "bulb-02", "bulb-03"]
    # Before any light is switched: the results must have somewhere to go.
    os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
    initial = {b: switches.light_status(b) for b in bulbs}
    rows = []
    try:
        for b in bulbs:
            if initial[b]["power"] == "ON":
                change(b, switches.set_power, "off")
        time.sleep(SETTLE_S)
        before = read("all off")
        print(f"all off: {color.describe_xyz(np.array(before['xyz']))}", file=sys.stderr)

        for i, b in enumerate(bulbs):
            lit = []
            for kelvin in KELVINS:
                got = change(b, switches.light_set, brightness=100, kelvin=kelvin)
                time.sleep(SETTLE_S)
                lit.append((got.get("kelvin", kelvin), 100, read(f"{b} {kelvin} K")))
            if i == len(bulbs) - 1:
                for pct in DIMMER[1:]:
                    change(b, switches.light_set, brightness=pct, kelvin=4000)
                    time.sleep(SETTLE_S)
                    lit.append((4000, pct, read(f"{b} 4000 K {pct} %")))
            change(b, switches.set_power, "off")
            time.sleep(SETTLE_S)
            after = read("all off")
            for nominal, pct, entry in lit:
                amb = ambient_at(entry["time"], before, after)
                net = np.array(entry["xyz"]) - amb
                d = color.describe_xyz(net)
                rows.append({"bulb": b, "nominal_k": nominal, "dimmer_pct": pct, **d,
                             "ambient_lux": float(amb[1]),
                             "lux_spread_pct": entry["lux_spread_pct"]})
            before = after
    finally:
        for b in bulbs:
            st = initial[b]
            try:
                if st["power"] == "ON":
                    if st.get("mode") == "white":
                        change(b, switches.light_set, brightness=st["brightness"],
                               kelvin=st["kelvin"])
                    else:
                        change(b, switches.light_set, brightness=st["brightness"],
                               color=st["color"])
                else:
                    change(b, switches.set_power, "off")
            except Exception as e:  # keep restoring the others
                print(f"could not restore {b}: {e}", file=sys.stderr)

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(ROOT, "runs", f"bulb_check_{stamp}.json")
    with open(path, "w") as f:
        json.dump({"model": color.MODEL_VERSION, "initial": initial, "rows": rows,
                   "readings": log}, f)
    print(f"{'bulb':8s} {'set K':>6s} {'dim%':>4s} {'lux':>7s} {'CCT':>6s} {'err%':>6s} "
          f"{'Duv':>8s} {'x':>7s} {'y':>7s} {'amb lux':>7s} {'spread%':>7s}")
    for r in rows:
        # A dim step against strong leftover light can land outside the range
        # where a colour temperature exists.
        if r["cct_k"] is None:
            cct, err, duv = f"{'-':>6s}", f"{'-':>6s}", f"{'-':>8s}"
        else:
            cct, duv = f"{r['cct_k']:6.0f}", f"{r['duv']:+8.4f}"
            err = f"{100 * (r['cct_k'] / r['nominal_k'] - 1):+6.1f}"
        print(f"{r['bulb']:8s} {r['nominal_k']:6d} {r['dimmer_pct']:4d} {r['lux']:7.2f} "
              f"{cct} {err} {duv} {r['x']:7.4f} {r['y']:7.4f} "
              f"{r['ambient_lux']:7.2f} {r['lux_spread_pct']:7.2f}")
    print("raw readings:", os.path.relpath(path, ROOT))


if __name__ == "__main__":
    main()
