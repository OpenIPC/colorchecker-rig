#!/usr/bin/env python3
"""Reads the TCS3530's normalised spectral response curves out of the vector
plot in its datasheet (DS001080 v3-00, Figure 16, page 15) and writes
data/tcs3530_response.csv.

    python3 tools/extract_tcs3530_response.py        # needs pdftocairo (poppler)

The plot holds eight curves of 451 points each. Matching the curve peaks to
the printed axis shows they are sampled every 2 nm from 200 to 1100 nm; the
figure only displays 300..1000. Each curve is normalised to its own peak, as
in the datasheet, so the table says nothing about one channel's sensitivity
relative to another: that comes from the responsivity table (see cc/color.py).
"""
import csv
import os
import re
import subprocess
import tempfile

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PDF = os.path.join(ROOT, "docs", "datasheets", "TCS3530_DS001080_v3-00.pdf")
OUT = os.path.join(ROOT, "data", "tcs3530_response.csv")
PAGE = 15
# Order the curves are drawn in, which is the modulator order.
CHANNELS = ["X", "Y", "Z", "IR", "HgL", "HgH", "Clear", "Flicker"]
# Peak wavelengths read off the printed figure, to catch a wrong axis mapping.
EXPECTED_PEAK = {"X": 601, "Y": 558, "Z": 452, "IR": 726, "HgL": 522, "HgH": 549}


def main():
    with tempfile.TemporaryDirectory() as tmp:
        svg = os.path.join(tmp, "page.svg")
        subprocess.run(["pdftocairo", "-svg", "-f", str(PAGE), "-l", str(PAGE), PDF, svg],
                       check=True)
        text = open(svg).read()

    curves = []
    for d in re.findall(r'<path[^>]*?\sd="([^"]+)"', text):
        if len(d) < 20000:  # the curves are by far the longest paths on the page
            continue
        nums = [float(v) for v in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", d)]
        points = np.array(nums).reshape(-1, 2)
        # "M p0 C c1 c2 p1 C c1 c2 p2 ...": every third point is on the curve.
        y = points[0::3, 1]
        y = y - y[0]  # one curve is in page coordinates; all start at zero response
        curves.append(np.abs(y) / np.abs(y).max())
    if len(curves) != len(CHANNELS) or any(len(c) != 451 for c in curves):
        raise SystemExit(f"unexpected plot structure: {[len(c) for c in curves]}")

    wavelengths = 200 + 2 * np.arange(451)
    for name, curve in zip(CHANNELS, curves):
        peak = wavelengths[curve.argmax()]
        want = EXPECTED_PEAK.get(name)
        if want and abs(peak - want) > 6:
            raise SystemExit(f"{name} peaks at {peak} nm, expected about {want}")
        print(f"{name:8s} peak {peak} nm")

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["wavelength_nm"] + CHANNELS)
        for i, wl in enumerate(wavelengths):
            w.writerow([wl] + [f"{max(c[i], 0):.5f}" for c in curves])
    print("wrote", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
