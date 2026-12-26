"""Spectrum reconstruction from the TCS3448's eleven visible bands.

Status: the mathematics is tested on simulated readings only.

Bench history. Without a diffuser the bands responded very differently to
light from different directions (two identical bulbs differed by a factor of
1.0 to 3.4 depending on the band, 2026-11-19). Under a PTFE sheet they agree
within about 3 % (2026-11-24), so real readings are now meaningful.

What is still missing is the relative sensitivity of the bands. The
datasheet's table lists two test wavelengths per band without saying which
applies. It has to be measured, with the sheet in place, under a light of
known spectrum (for example daylight, whose spectrum follows from its colour
temperature).

`reconstruct` therefore takes band values that are already divided by each
band's sensitivity: value_j = sum(spectrum * response_j).
"""
import functools
import os

import numpy as np
from scipy.optimize import nnls

from cc.color import DATA, WL

BANDS = ["F1", "F2", "FZ", "F3", "F4", "F5", "FY", "FXL", "F6", "F7", "F8"]
GRID = np.arange(380, 781, 5)  # nm; eleven bands cannot support a finer answer


@functools.lru_cache(maxsize=None)
def tcs3448_response():
    """Peak-normalised response of the eleven visible bands on WL: (11, 471)."""
    path = os.path.join(DATA, "tcs3448_response.csv")
    with open(path) as f:
        names = f.readline().strip().split(",")[1:]
    body = np.genfromtxt(path, delimiter=",", skip_header=1)
    return np.array([np.interp(WL, body[:, 0], body[:, 1 + names.index(b)]) for b in BANDS])


def band_values(spectrum):
    """What an ideal sensor reports for a spectrum on WL."""
    return tcs3448_response() @ np.asarray(spectrum, dtype=float)


def reconstruct(values, smooth=0.01):
    """Smoothest non-negative spectrum on WL that reproduces the band values.

    Fine structure narrower than a band (the lines of fluorescent lamps, the
    exact shape of an LED's blue peak) is not recovered; the colour of
    surfaces lit by such light is still predicted to within a few dE.
    """
    values = np.asarray(values, dtype=float)
    step = GRID[1] - GRID[0]
    a = np.array([np.interp(GRID, WL, r) for r in tcs3448_response()]) * step
    second = np.diff(np.eye(len(GRID)), 2, axis=0)
    # Scale the smoothness term to the data so `smooth` means the same thing
    # for dim and bright light.
    weight = smooth * np.abs(a).sum() / len(BANDS)
    scale = values.max() if values.max() > 0 else 1.0
    solution, _ = nnls(np.vstack([a, weight * second]),
                       np.concatenate([values / scale, np.zeros(len(second))]))
    return np.interp(WL, GRID, solution * scale, left=0.0, right=0.0)
