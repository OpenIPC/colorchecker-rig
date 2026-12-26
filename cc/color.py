"""Turns raw TCS3530 counts into photometric and colorimetric values:
illuminance (lux), CIE 1931 XYZ and xy, CCT and Duv.

How the conversion is built, with no reference instrument:

  1. The sensor's eight spectral response curves come from the datasheet's
     vector plot (data/tcs3530_response.csv). They are normalised shapes.
  2. Each channel's absolute sensitivity comes from the datasheet's
     responsivity table: counts per uW/cm2 under a 2700 K white LED at 20 ms
     and 128x gain. The CIE reference LED-B1 (2733 K) stands in for that LED.
  3. With (1) and (2) the counts for any spectrum can be predicted. A 3x3
     matrix from the X, Y, Z channels to CIE XYZ is fitted over a set of
     reference light sources. The fit itself is good: about 0.001 in u'v'
     and 1 % in lux across incandescent, daylight, fluorescent and LED
     sources (see tests/test_color.py).
  4. Readings are first brought to 20 ms and 128x with the measured gain
     ratios of this unit (data/tcs3530_gain.json), and divided by the
     measured transmission of the diffuser sheet over the sensors
     (data/tcs3530_diffuser.json), so results describe the light arriving at
     the sheet.

What limits accuracy is step 2: the table gives typical values, and a unit
may differ by about +-10 % in Y, +-12 % in X and +-20 % in Z. That shifts
lux and chromaticity by a fixed amount for this unit. Results therefore carry
an "uncertainty" range computed from those limits. Repeatability is far
better than that (well under 1 %), so comparisons between readings are
trustworthy even where absolute values are not.
"""
import functools
import json
import os

import numpy as np

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
WL = np.arange(360, 831)  # nm; every table is brought to this grid

CHANNELS = ["X", "Y", "Z", "IR", "HgL", "HgH", "Clear", "Flicker"]
# Datasheet DS001080 v3-00, "Channel Irradiance Responsivity": counts per
# uW/cm2, 20 ms, 128x gain, residual counts on, 2700 K white LED.
RESPONSIVITY_TYP = [205, 190, 30, 11, 17, 23, 144, 532]
RESPONSIVITY_MIN = [174, 170, 23, 7, 12, 18, 123, 450]
RESPONSIVITY_MAX = [230, 210, 36, 16, 21, 28, 163, 607]
REFERENCE_TINT_US = 20000
REFERENCE_LED = "LED-B1"
LM_PER_W = 683.0
# 1 uW/cm2 = 0.01 W/m2, so lux = 6.83 * sum(E[uW/cm2/nm] * y_bar).
LUX_PER_UW_CM2 = LM_PER_W * 0.01

MODEL_VERSION = "tcs3530-datasheet-typical-1"


def _table(name):
    path = os.path.join(DATA, name)
    with open(path) as f:
        header = f.readline().strip().split(",")[1:]
    body = np.genfromtxt(path, delimiter=",", skip_header=1)
    return body[:, 0], body[:, 1:], header


@functools.lru_cache(maxsize=None)
def cmfs():
    """CIE 1931 2-degree observer on WL: array (471, 3)."""
    return _table("cie1931_2deg.csv")[1]


@functools.lru_cache(maxsize=None)
def illuminants():
    """Reference spectra on WL, relative units: {name: array}."""
    _, body, names = _table("illuminants.csv")
    return {n: body[:, i] for i, n in enumerate(names)}


def blackbody(kelvin):
    lam = WL * 1e-9
    return 1.0 / (lam ** 5 * np.expm1(1.4388e-2 / (lam * kelvin)))


@functools.lru_cache(maxsize=None)
def tcs3530_response():
    """Normalised response of the eight channels on WL: array (8, 471)."""
    wl, body, names = _table("tcs3530_response.csv")
    assert names == CHANNELS
    return np.array([np.interp(WL, wl, body[:, i]) for i in range(len(CHANNELS))])


@functools.lru_cache(maxsize=None)
def tcs3530_channel_scale():
    """Counts (20 ms, 128x) per unit of sum(E * response), E in uW/cm2/nm."""
    led = illuminants()[REFERENCE_LED]
    return np.array(RESPONSIVITY_TYP) * led.sum() / (tcs3530_response() @ led)


def spectrum_to_xyz(spectrum):
    """CIE XYZ with Y in lux, for a spectrum in uW/cm2/nm on WL."""
    return LUX_PER_UW_CM2 * (np.asarray(spectrum) @ cmfs())


def tcs3530_predict(spectrum):
    """Counts the sensor would give at 20 ms and 128x for a spectrum in
    uW/cm2/nm on WL, according to the datasheet-typical model."""
    return (tcs3530_response() @ np.asarray(spectrum)) * tcs3530_channel_scale()


def training_spectra():
    out = dict(illuminants())
    for kelvin in (2000, 2300, 2700, 3000, 3500, 4000, 5000, 6500, 8000):
        out[f"blackbody {kelvin} K"] = blackbody(kelvin)
    return out


@functools.lru_cache(maxsize=None)
def tcs3530_matrix():
    """3x3 matrix M with XYZ = M @ [X, Y, Z counts at 20 ms, 128x]."""
    spectra = np.array(list(training_spectra().values()))
    xyz = spectrum_to_xyz(spectra)
    # Every source at 1 lux, so bright spectra do not dominate the fit.
    spectra, xyz = spectra / xyz[:, 1:2], xyz / xyz[:, 1:2]
    counts = np.array([tcs3530_predict(s)[:3] for s in spectra])
    solution, *_ = np.linalg.lstsq(counts, xyz, rcond=None)
    return solution.T


@functools.lru_cache(maxsize=None)
def tcs3530_gain():
    with open(os.path.join(DATA, "tcs3530_gain.json")) as f:
        return json.load(f)


@functools.lru_cache(maxsize=None)
def tcs3530_diffuser():
    """Fraction of light the diffuser sheet passes to each channel, measured
    by tools/diffuser_cal.py; None if no sheet has been calibrated.

    One number per channel is exact only for the light it was measured under
    (white LED, about 3500 K). The sheet passes less blue than red, so for a
    very different spectrum the correction is slightly off.
    """
    path = os.path.join(DATA, "tcs3530_diffuser.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)["transmission"]


def tcs3530_normalize(reading):
    """Counts of a /measure "tcs3530" block as the bare sensor would give
    them at 20 ms and 128x: corrected for gain, time and the diffuser.

    Returns {channel: counts or None}; None where the channel saturated.
    """
    ratio = tcs3530_gain()["ratio"]
    passed = tcs3530_diffuser() or {}
    code = reading["gain_code"]
    time_scale = REFERENCE_TINT_US / reading["tint_us"]
    out = {}
    for ch in CHANNELS:
        raw = reading["counts"][ch]
        out[ch] = None if raw is None else (raw * time_scale / ratio[ch][code]
                                            / passed.get(ch, 1.0))
    return out


# ---- chromaticity ----

def xyz_to_xy(xyz):
    return float(xyz[0] / sum(xyz)), float(xyz[1] / sum(xyz))


def _uv1960(xyz):
    d = xyz[..., 0] + 15 * xyz[..., 1] + 3 * xyz[..., 2]
    return np.stack([4 * xyz[..., 0] / d, 6 * xyz[..., 1] / d], axis=-1)


@functools.lru_cache(maxsize=None)
def _locus():
    kelvin = np.geomspace(1000, 30000, 2000)
    xyz = np.array([blackbody(t) @ cmfs() for t in kelvin])
    return kelvin, _uv1960(xyz)


def cct_duv(xyz):
    """Correlated colour temperature (K) and Duv: the signed distance from the
    blackbody curve in CIE 1960 uv, positive above it (greenish), negative
    below (pinkish). Beyond |Duv| of about 0.05 a CCT has little meaning; the
    result is still returned and the caller should look at Duv.
    Returns (None, None) outside 1000..30000 K.
    """
    kelvin, locus = _locus()
    uv = _uv1960(np.asarray(xyz, dtype=float))
    dist = np.hypot(*(locus - uv).T)
    i = int(dist.argmin())
    if i == 0 or i == len(kelvin) - 1:
        return None, None
    # Foot of the perpendicular on the two segments around the nearest point.
    best = None
    for a, b in ((i - 1, i), (i, i + 1)):
        seg = locus[b] - locus[a]
        t = float(np.clip(np.dot(uv - locus[a], seg) / np.dot(seg, seg), 0, 1))
        foot = locus[a] + t * seg
        d = float(np.hypot(*(uv - foot)))
        if best is None or d < best[0]:
            # The locus runs towards lower u with rising temperature; "above"
            # is the side of larger v.
            side = np.sign(seg[0] * (uv[1] - foot[1]) - seg[1] * (uv[0] - foot[0]))
            cct = float(np.exp(np.log(kelvin[a]) + t * (np.log(kelvin[b]) - np.log(kelvin[a]))))
            best = (d, cct, -side * d)
    return best[1], float(best[2])


def describe_xyz(xyz):
    x, y = xyz_to_xy(xyz)
    cct, duv = cct_duv(xyz)
    return {"lux": float(xyz[1]), "x": x, "y": y, "cct_k": cct, "duv": duv}


# ---- the full conversion ----

LOW_SIGNAL_COUNTS = 200  # raw counts in the weakest of X, Y, Z


def tcs3530_light(reading):
    """Lux, chromaticity and CCT from a /measure "tcs3530" block.

    "uncertainty" gives the range each value could take for a unit anywhere
    within the datasheet's sensitivity limits; it is a bound on a fixed offset
    of this unit, not noise. "valid" is False when the reading cannot be
    trusted at all (saturation), and "warnings" lists softer problems.
    """
    out = {"model": MODEL_VERSION, "diffuser_corrected": tcs3530_diffuser() is not None,
           "valid": True, "warnings": []}
    if not reading.get("ok", False):
        return {**out, "valid": False, "warnings": ["sensor read failed"]}
    if reading["saturated"]:
        return {**out, "valid": False, "warnings": ["saturated: lower the gain or integration time"]}

    norm = tcs3530_normalize(reading)
    counts = np.array([norm[c] for c in ("X", "Y", "Z")])
    if min(reading["counts"][c] for c in ("X", "Y", "Z")) < LOW_SIGNAL_COUNTS:
        out["warnings"].append("low signal: raise the gain or integration time")

    xyz = tcs3530_matrix() @ counts
    out.update(describe_xyz(xyz))
    out["xyz"] = [float(v) for v in xyz]
    if out["duv"] is not None and abs(out["duv"]) > 0.02:
        out["warnings"].append("far from the blackbody curve: CCT is only a rough label")

    # A unit more sensitive than typical in a channel reads high there, so the
    # true value is the reading scaled by typ/actual. Try all eight corners.
    spans = {k: [out[k], out[k]] for k in ("lux", "x", "y", "cct_k", "duv")}
    lo = np.array(RESPONSIVITY_TYP[:3]) / np.array(RESPONSIVITY_MAX[:3])
    hi = np.array(RESPONSIVITY_TYP[:3]) / np.array(RESPONSIVITY_MIN[:3])
    for corner in range(8):
        scale = np.array([hi[i] if corner >> i & 1 else lo[i] for i in range(3)])
        alt = describe_xyz(tcs3530_matrix() @ (counts * scale))
        for k, span in spans.items():
            if alt[k] is None or span[0] is None:
                spans[k] = [None, None]
            else:
                span[0], span[1] = min(span[0], alt[k]), max(span[1], alt[k])
    out["uncertainty"] = {**spans, "basis": "datasheet unit-to-unit sensitivity limits"}

    # Extra channels, as fractions of the Y channel: handy for telling light
    # sources apart (infrared content, mercury lines) without a spectrum.
    y = norm["Y"]
    out["relative"] = {c: (None if norm[c] is None else norm[c] / y)
                       for c in ("IR", "HgL", "HgH", "Clear")}
    return out
