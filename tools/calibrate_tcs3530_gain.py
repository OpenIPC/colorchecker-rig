#!/usr/bin/env python3
"""Measures the TCS3530's real gain of every gain code relative to code 8
(128x), per channel, and writes data/tcs3530_gain.json.

    python3 tools/calibrate_tcs3530_gain.py [--rounds 3]

The nominal gains are powers of two, but the real ones differ by several
percent at the top and differ between channels, so readings taken at
different gains only agree after this correction. Needs steady light bright
enough for the low gains to give usable counts; each reading is bracketed by
reference readings at code 8 so slow drift of the light cancels.
"""
import argparse
import datetime
import json
import os
import statistics
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from cc.sensor import Sensor  # noqa: E402

REF = 8
CHANNELS = ["X", "Y", "Z", "IR", "HgL", "HgH", "Clear", "Flicker"]
LONG, SHORT = 2048, 400  # samples of 250 us: 512 ms and 100 ms


def read(sensor, code, samples):
    r = sensor.measure(xgain=code, xsamples=samples, auto=False)["tcs3530"]
    if not r["ok"] or r["saturated"] or r["flicker_saturated"]:
        raise SystemExit(f"gain code {code}: bad reading {r}")
    # Counts per sample, so readings of different lengths compare directly.
    return {c: r["counts"][c] / samples for c in CHANNELS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    args = ap.parse_args()
    sensor = Sensor()

    ratios = {c: {code: [] for code in range(13)} for c in CHANNELS}
    for rnd in range(args.rounds):
        for code in range(13):
            if code == REF:
                continue
            # Long integration where the counts would otherwise be tiny.
            samples = LONG if code < REF else SHORT
            before = read(sensor, REF, LONG)
            got = read(sensor, code, samples)
            after = read(sensor, REF, LONG)
            for c in CHANNELS:
                ratios[c][code].append(got[c] / ((before[c] + after[c]) / 2))
        print(f"round {rnd + 1}/{args.rounds} done", file=sys.stderr)

    table, spread = {}, {}
    for c in CHANNELS:
        table[c] = [1.0 if code == REF else statistics.median(ratios[c][code])
                    for code in range(13)]
        spread[c] = [0.0 if code == REF else
                     (max(ratios[c][code]) - min(ratios[c][code])) / table[c][code]
                     for code in range(13)]
    out = {
        "what": "TCS3530 gain of each gain code relative to code 8 (128x), per channel",
        "measured": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "rounds": args.rounds,
        "reference_code": REF,
        "nominal": [2.0 ** (code - REF) for code in range(13)],
        "ratio": table,
        "relative_spread": spread,
    }
    with open(os.path.join(ROOT, "data", "tcs3530_gain.json"), "w") as f:
        json.dump(out, f, indent=1)
    for code in range(13):
        print(f"code {code:2d} nominal {out['nominal'][code]:9.5f}  " +
              " ".join(f"{c}={table[c][code]:.4f}" for c in ("X", "Y", "Z", "Clear")) +
              f"   spread<= {max(spread[c][code] for c in ('X','Y','Z')) * 100:.2f}%")


if __name__ == "__main__":
    main()
