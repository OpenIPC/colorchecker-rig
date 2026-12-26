#!/usr/bin/env python3
"""Writes the colorimetric reference tables in data/ from the colour-science
package, so the rest of the code needs only numpy.

    uv run --with colour-science python tools/build_reference_data.py

Outputs, all on a 1 nm grid from 360 to 830 nm:
  data/cie1931_2deg.csv            x_bar, y_bar, z_bar
  data/illuminants.csv             relative spectra of reference light sources
  data/colorchecker_reflectance.csv  the 24 ColorChecker Classic patches
"""
import csv
import os

import colour
import numpy as np

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
SHAPE = colour.SpectralShape(360, 830, 1)
WL = SHAPE.wavelengths

ILLUMINANTS = ["A", "D50", "D55", "D65", "D75", "FL2", "FL7", "FL11",
               "LED-B1", "LED-B2", "LED-B3", "LED-B4", "LED-B5",
               "LED-BH1", "LED-RGB1", "LED-V1", "LED-V2"]


def resample(sd):
    # Outside a table's own range the spectrum is taken as zero, not extrapolated.
    sd = sd.copy().interpolate(colour.SpectralShape(sd.shape.start, sd.shape.end, 1))
    return np.interp(WL, sd.wavelengths, sd.values, left=0.0, right=0.0)


def write(name, header, columns):
    with open(os.path.join(OUT, name), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["wavelength_nm"] + header)
        for i, wl in enumerate(WL):
            w.writerow([int(wl)] + [f"{c[i]:.6g}" for c in columns])
    print(name, len(header), "columns")


cmfs = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"].copy().align(SHAPE)
write("cie1931_2deg.csv", ["x_bar", "y_bar", "z_bar"], list(cmfs.values.T))

write("illuminants.csv", ILLUMINANTS,
      [resample(colour.SDS_ILLUMINANTS[n]) for n in ILLUMINANTS])

# Patch order is the chart's own: row by row from "dark skin" to "black 2".
checker = colour.SDS_COLOURCHECKERS["ColorChecker N Ohta"]
write("colorchecker_reflectance.csv", [n.replace(" ", "_") for n in checker],
      [resample(sd) for sd in checker.values()])
