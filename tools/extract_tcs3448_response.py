#!/usr/bin/env python3
"""Digitises the TCS3448's normalised spectral response curves from the plot
in its datasheet (DS001121 v1-01, Figure 3, page 13) and writes
data/tcs3448_response.csv.

    python3 tools/extract_tcs3448_response.py     # needs pdfimages (poppler)

Unlike the TCS3530 plot this one is a 1390x870 bitmap, so the curves are
recovered by colour: each of the eleven visible bands has its own line colour,
and NIR is the solid black line. Where a curve is hidden behind another one
the gap is bridged linearly. Below about 4 % the lines merge into a tangle
near the axis and cannot be told apart, so the far skirts are set to zero:
the table says nothing about out-of-band leakage. The dashed FD and VIS
curves are not extracted.

Resolution is about 0.5 nm and 0.002 per pixel; expect errors of a few
thousandths on the flanks and 1 nm in wavelength.
"""
import csv
import os
import subprocess
import tempfile

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PDF = os.path.join(ROOT, "docs", "datasheets", "TCS3448_DS001121_v1-01.pdf")
OUT = os.path.join(ROOT, "data", "tcs3448_response.csv")
PAGE = 13

# Axis calibration from the grid lines: columns 183 and 1161 are 400 and
# 900 nm; rows 182 and 549 are 1.0 and 0.4.
X_400, X_900 = 183.0, 1161.0
Y_1, Y_04 = 182.0, 549.0
NM_PER_PX = 500.0 / (X_900 - X_400)
Y0 = Y_04 + (Y_04 - Y_1) * 0.4 / 0.6  # row of zero response

# Line colours, read from the legend.
COLOURS = {
    "F1": (112, 48, 160), "F2": (31, 78, 121), "FZ": (0, 112, 192), "F3": (0, 176, 240),
    "F4": (157, 195, 230), "F5": (146, 208, 80), "FY": (0, 176, 80), "FXL": (255, 0, 0),
    "F6": (244, 177, 131), "F7": (197, 90, 17), "F8": (132, 60, 12), "NIR": (0, 0, 0),
}
# Rough peak position of each band in the figure, to pick the right lobe.
FIGURE_PEAK = {"F1": 405, "F2": 420, "FZ": 450, "F3": 470, "F4": 513, "F5": 540, "FY": 555,
               "FXL": 595, "F6": 630, "F7": 678, "F8": 735, "NIR": 850}
FLOOR = 0.04      # below this the curves cannot be separated
WL = np.arange(350, 1001)


def load_image():
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdfimages", "-png", "-f", str(PAGE), "-l", str(PAGE), PDF,
                        os.path.join(tmp, "img")], check=True)
        best = max((os.path.join(tmp, f) for f in os.listdir(tmp)), key=os.path.getsize)
        raw = subprocess.run(["magick", best, "-depth", "8", "rgb:-"], check=True,
                             capture_output=True).stdout
    image = np.frombuffer(raw, dtype=np.uint8)
    if image.size != 870 * 1390 * 3:
        raise SystemExit("the plot image is not the expected 1390x870")
    return image.reshape(870, 1390, 3).astype(float)


def runs_in_column(match, col):
    """Centres (as response values) of the vertical runs of line pixels."""
    rows = np.flatnonzero(match[60:int(Y0) + 2, col]) + 60
    if rows.size == 0:
        return []
    groups = np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1)
    return [(Y0 - g.mean()) / (Y0 - Y_1) for g in groups]


def trace(image, name):
    """Response of one band on WL, peak-normalised, zero outside its lobe."""
    colour = np.array(COLOURS[name], dtype=float)
    # Only pixels of exactly the line colour: anti-aliased edge pixels of a
    # darker line can look like a paler one.
    match = np.abs(image - colour).max(axis=2) < 8

    def nm(col):
        return 400 + (col - X_400) * NM_PER_PX

    # Follow the line outwards from its peak, column by column, always taking
    # the run of pixels closest to where the line was last seen. That keeps
    # it apart from other lines of the same colour (NIR against the dashed
    # FD and VIS) and from specks elsewhere in the column.
    start = int(round(X_400 + (FIGURE_PEAK[name] - 400) / NM_PER_PX))
    seed = None
    for col in range(start - 12, start + 13):
        for y in runs_in_column(match, col):
            if seed is None or y > seed[1]:
                seed = (col, y)
    if seed is None:
        raise SystemExit(f"{name}: no line found near {FIGURE_PEAK[name]} nm")

    points = {seed[0]: seed[1]}
    for step in (-1, 1):
        col, last, missing = seed[0], seed[1], 0
        while 86 <= col + step < 1357:
            col += step
            runs = runs_in_column(match, col)
            near = [y for y in runs if abs(y - last) < 0.12]
            if not near:
                missing += 1
                if missing * NM_PER_PX > 12:  # hidden for too long: lost it
                    break
                continue
            last, missing = min(near, key=lambda y: abs(y - last)), 0
            if last < FLOOR:
                break
            points[col] = last
    cols = np.array(sorted(points))
    xs, ys = nm(cols), np.array([points[c] for c in cols])

    # Extend each flank straight down to zero with its last slope.
    def foot(i0, i1):
        slope = (ys[i1] - ys[i0]) / (xs[i1] - xs[i0])
        return xs[i0] - ys[i0] / slope if slope else xs[i0]
    left, right = foot(0, min(6, len(xs) - 1)), foot(len(xs) - 1, max(len(xs) - 7, 0))
    xs = np.concatenate([[min(left, xs[0] - 0.5)], xs, [max(right, xs[-1] + 0.5)]])
    ys = np.concatenate([[0.0], ys, [0.0]])
    curve = np.interp(WL, xs, ys, left=0.0, right=0.0)
    # Light smoothing: the pixel grid leaves steps of 0.002 and 0.5 nm.
    curve = np.convolve(curve, np.ones(3) / 3, mode="same")
    return np.clip(curve / curve.max(), 0, 1)


def describe(curve):
    half = WL[curve >= 0.5]
    top = WL[curve >= 0.95]
    return float(top.mean()), float(half.max() - half.min())


def main():
    image = load_image()
    curves = {name: trace(image, name) for name in COLOURS}
    print(f"{'band':4s} {'centre nm':>9s} {'FWHM nm':>8s}")
    for name, curve in curves.items():
        centre, fwhm = describe(curve)
        print(f"{name:4s} {centre:9.1f} {fwhm:8.1f}")
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["wavelength_nm"] + list(curves))
        for i, wl in enumerate(WL):
            w.writerow([wl] + [f"{c[i]:.4f}" for c in curves.values()])
    print("wrote", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
