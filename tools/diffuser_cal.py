#!/usr/bin/env python3
"""Measures how much light the diffuser sheet passes to the TCS3530, per
channel, and writes data/tcs3530_diffuser.json.

    python3 tools/diffuser_cal.py with       # sheet on
    python3 tools/diffuser_cal.py without    # sheet lifted, board not moved
    python3 tools/diffuser_cal.py with       # sheet back on
    python3 tools/diffuser_cal.py finish

The light must stay the same throughout and the board must not move. The two
"with" stages bracket the "without" one. A small difference between them is
taken as slow drift of the light and interpolated in time; a large one means
the light or the board changed, and the result is refused. Let the bulbs warm
up for ten minutes first: they lose 2 to 3 % in the first minutes after
being switched on. Gain and integration time are fixed
so no gain correction enters the ratio.

Only the TCS3530 is calibrated this way. Without the sheet the TCS3448 depends
on the direction of the light, so its bare readings mean nothing; its band
scales are measured with the sheet in place instead.
"""
import datetime
import json
import os
import sys

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from cc.color import CHANNELS  # noqa: E402
from cc.sensor import Sensor  # noqa: E402

STATE = os.path.join(ROOT, "runs", "diffuser_cal.json")
OUT = os.path.join(ROOT, "data", "tcs3530_diffuser.json")
READINGS = 10
XGAIN, XSAMPLES = 12, 400       # 2048x, 100 ms
MAX_DRIFT = 0.04                # the two "with" stages must agree this well


def load():
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return {"stages": []}


def stage(name):
    sensor = Sensor()
    rows = []
    for _ in range(READINGS):
        r = sensor.measure(xgain=XGAIN, xsamples=XSAMPLES, auto=False)["tcs3530"]
        if not r["ok"] or r["saturated"]:
            raise SystemExit(f"bad reading (saturated={r.get('saturated')}): "
                             "the light is too bright for the fixed settings")
        rows.append([r["counts"][c] for c in CHANNELS])
    rows = np.array(rows, dtype=float)
    state = load()
    state["stages"].append({"name": name, "time": datetime.datetime.now().isoformat(),
                            "mean": rows.mean(axis=0).tolist(),
                            "spread": (np.ptp(rows, axis=0) / rows.mean(axis=0)).tolist()})
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w") as f:
        json.dump(state, f, indent=1)
    print(f"{name}: " + " ".join(f"{c}={v:.0f}" for c, v in zip(CHANNELS, rows.mean(axis=0))))
    print(f"  spread over {READINGS} readings: "
          f"{100 * max(state['stages'][-1]['spread'][:3]):.2f} % (X, Y, Z)")


def finish():
    stages = load()["stages"]
    bare_at = max((i for i, s in enumerate(stages) if s["name"] == "without"), default=None)
    if bare_at in (None, 0) or bare_at == len(stages) - 1 or \
            stages[bare_at - 1]["name"] != "with" or stages[bare_at + 1]["name"] != "with":
        raise SystemExit("need the stages with, without, with in that order; have "
                         f"{[s['name'] for s in stages]}")
    before, bare, after = stages[bare_at - 1], stages[bare_at], stages[bare_at + 1]

    def when(stage):
        return datetime.datetime.fromisoformat(stage["time"]).timestamp()

    drift = np.abs(np.array(after["mean"]) / np.array(before["mean"]) - 1)[:3].max()
    if drift > MAX_DRIFT:
        raise SystemExit(f"the two 'with' stages differ by {100 * drift:.1f} %: "
                         "the light or the board changed; start again")
    # The light may drift slowly (bulbs warming up). Take the sheet-on level
    # at the moment of the bare reading, on a straight line between the two.
    f = (when(bare) - when(before)) / (when(after) - when(before))
    covered = (1 - f) * np.array(before["mean"]) + f * np.array(after["mean"])
    transmission = covered / np.array(bare["mean"])
    out = {
        "what": "fraction of light the diffuser passes to each TCS3530 channel",
        "measured": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "transmission": dict(zip(CHANNELS, transmission.tolist())),
        "drift_between_with_stages": float(drift),
    }
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print("transmission: " + " ".join(f"{c}={t:.4f}" for c, t in zip(CHANNELS, transmission)))
    print(f"drift between the two 'with' stages: {100 * drift:.2f} % "
          "(interpolated in time; the error left is a fraction of this)")
    print("wrote", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("with", "without", "finish"):
        raise SystemExit(__doc__)
    finish() if sys.argv[1] == "finish" else stage(sys.argv[1])
