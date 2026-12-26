"""Flicker analysis of a capture from the sensor node.

Input is a run of evenly spaced light-level samples. Output describes how
much the light varies and at which frequencies.

Limits worth knowing:
  * Frequencies above half the sample rate fold back (alias) and appear at a
    wrong, lower frequency. Capture at two different rates to tell: a real
    component keeps its frequency, an alias moves.
  * Frequency resolution is rate / len(samples); two components closer than
    about three times that merge into one peak.
  * The TCS3530 puts a spurious component exactly at half the sample rate, so
    the top of the spectrum is ignored.
"""
import numpy as np

# Bins next to DC hold the window's leakage of the mean, and the top bins the
# chip's odd/even artefact.
_SKIP_LOW = 3
_SKIP_HIGH = 3
_LOBE = 2          # a Hann-windowed tone spreads over the peak bin +- 2
# Noise power per bin is exponentially distributed, so among a thousand bins
# the largest is routinely ten times the median. Thirty times keeps pure noise
# from ever being reported as flicker.
_PEAK_OVER_FLOOR = 30.0
# Leakage of a strong tone into distant bins under a Hann window: at most
# -31.5 dB at 2.5 bins, falling with the sixth power of distance. Four times
# that bound is treated as "could be leakage".
_LEAK_AT_2P5 = 4 * 7.1e-4


def analyze(samples, rate_hz, fullscale=None, max_peaks=5, integrating=False):
    """Returns a JSON-ready dict. Percentages are relative to the mean level.

    integrating=True says each sample is the light summed over its whole
    sample period, as the TCS3530 delivers them. That averaging weakens a
    component at frequency f by sinc(f / rate), down to 0.64 at half the
    sample rate; peak amplitudes are corrected for it. The time-domain
    figures (modulation, rms, flicker index) are not, so for flicker near
    the top of the range they read low.
    """
    x = np.asarray(samples, dtype=float)
    n = len(x)
    if n < 64:
        raise ValueError("need at least 64 samples")
    mean = float(x.mean())
    if mean <= 0:
        raise ValueError("mean light level is zero: nothing to analyse")

    lo, hi = np.percentile(x, [1, 99])
    out = {
        "samples": n,
        "rate_hz": rate_hz,
        "duration_ms": 1000.0 * n / rate_hz,
        "resolution_hz": rate_hz / n,
        "max_frequency_hz": rate_hz / 2,
        "mean": mean,
        "min": float(x.min()),
        "max": float(x.max()),
        # Peak-to-peak modulation, (max - min) / (max + min). Uses the 1st and
        # 99th percentiles so a single noisy sample does not set the result.
        "modulation_pct": float(100 * (hi - lo) / (hi + lo)) if hi + lo > 0 else 0.0,
        "rms_pct": float(100 * x.std() / mean),
        # IES flicker index: share of the light that lies above the mean.
        "flicker_index": float(np.clip(x - mean, 0, None).sum() / x.sum()),
    }
    if fullscale:
        out["headroom_pct"] = float(100 * (1 - x.max() / fullscale))
        out["clipped"] = bool(x.max() >= 0.95 * fullscale)

    window = np.hanning(n)
    power = np.abs(np.fft.rfft((x - mean) * window)) ** 2
    freqs = np.fft.rfftfreq(n, 1.0 / rate_hz)
    # A sine of amplitude A leaves (A^2 / 4) * n * sum(w^2) of power in its
    # main lobe, wherever between two bins it falls. Summing the lobe instead
    # of reading the top bin makes the amplitude independent of that position.
    lobe_scale = 4.0 / (n * float((window ** 2).sum()))

    usable = slice(_SKIP_LOW, len(power) - _SKIP_HIGH)
    floor = float(np.median(power[usable]))
    out["noise_floor_pct"] = float(100 * np.sqrt(floor * lobe_scale) / mean)

    peaks = []
    taken = np.zeros(len(power), dtype=bool)
    order = np.argsort(power[usable])[::-1] + _SKIP_LOW
    # (bin, lobe power) of everything that can leak into other bins: peaks
    # found so far, plus the ignored component at half the sample rate, whose
    # lobe is folded onto itself.
    top = len(power) - 1
    accepted = [(top, float(power[top] + 2 * power[top - _LOBE:top].sum()))]
    for k in order:
        if len(peaks) >= max_peaks or power[k] < _PEAK_OVER_FLOOR * floor:
            break
        if taken[k]:
            continue
        # A weaker "peak" may only be the skirt of a stronger one.
        leak = sum(p * _LEAK_AT_2P5 * (2.5 / max(abs(k - kb), 2.5)) ** 6 for kb, p in accepted)
        if power[k] <= leak:
            continue
        a, b = max(k - _LOBE, _SKIP_LOW), min(k + _LOBE, len(power) - _SKIP_HIGH - 1)
        lobe = power[a:b + 1]
        taken[max(a - 1, 0):b + 2] = True
        accepted.append((k, float(lobe.sum())))
        freq = float((freqs[a:b + 1] * lobe).sum() / lobe.sum())
        amplitude = np.sqrt(lobe.sum() * lobe_scale)
        if integrating:
            amplitude /= np.sinc(freq / rate_hz)
        peaks.append({
            "frequency_hz": freq,
            "amplitude_pct": float(100 * amplitude / mean),
        })
    out["peaks"] = peaks
    out["flicker_detected"] = bool(peaks)
    out["dominant_hz"] = peaks[0]["frequency_hz"] if peaks else None
    return out


ALIAS_ORDERS = 4  # how many multiples of the sample rate to consider


def alias_collision(freq, rate_a, rate_b, tol, orders=ALIAS_ORDERS):
    """A frequency above both captures' ranges that would show up at `freq`
    in a capture at `rate_a` and also in one at `rate_b`, or None.

    A tone at F appears at |F - k * rate| for the nearest multiple k. Two
    rates usually put it at two different places, which is how the second
    capture exposes an alias. They agree when F is as far above a multiple of
    one rate as it is below a multiple of the other: with 4000 and 3258 Hz, a
    3629 Hz tone lands on 371 Hz in both.
    """
    top = max(rate_a, rate_b) / 2
    best = None
    for ka in range(orders + 1):
        for kb in range(orders + 1):
            for sa in (1, -1):
                for sb in (1, -1):
                    fa, fb = ka * rate_a + sa * freq, kb * rate_b + sb * freq
                    if fa > top and abs(fa - fb) <= tol and (best is None or fa < best):
                        best = fa
    return best


def confirm(primary, second):
    """Marks each peak of `primary` by whether `second`, a capture of the same
    light at a different sample rate, shows it at the same frequency.

    Adds "confirmed" to every peak:
      True   seen at the same frequency in both, and no faster tone could
             alias onto that frequency at both rates: real
      False  missing from the second capture: an alias of something faster,
             an artefact of the sensor, or too weak to rise above the second
             capture's noise
      None   could not be decided: either above the second capture's range,
             or seen in both but at a frequency where one faster tone would
             alias to the same place at both rates. The second case also
             sets "possible_alias_of_hz" to that faster frequency; a capture
             at a third rate settles it (see `settle`).
    Returns `primary`, with "confirmed_hz" set to the strongest confirmed
    frequency (or None).
    """
    tol = 2 * (primary["resolution_hz"] + second["resolution_hz"])
    limit = second["max_frequency_hz"] - 3 * second["resolution_hz"]
    for peak in primary["peaks"]:
        f = peak["frequency_hz"]
        peak.pop("possible_alias_of_hz", None)
        if f > limit:
            peak["confirmed"] = None
        elif not any(abs(f - q["frequency_hz"]) <= tol for q in second["peaks"]):
            peak["confirmed"] = False
        else:
            clash = alias_collision(f, primary["rate_hz"], second["rate_hz"], tol)
            peak["confirmed"] = None if clash else True
            if clash:
                peak["possible_alias_of_hz"] = clash
    return _set_confirmed_hz(primary)


def settle(primary, third):
    """Decides the peaks `confirm` left open as possible aliases, using
    `third`: another capture of the same light at a third sample rate.

    Such a peak becomes confirmed when the third capture shows it at the same
    frequency and no faster tone could alias there at the first and third
    rates too; it becomes False when the third capture does not show it.
    """
    tol = 2 * (primary["resolution_hz"] + third["resolution_hz"])
    limit = third["max_frequency_hz"] - 3 * third["resolution_hz"]
    for peak in primary["peaks"]:
        if "possible_alias_of_hz" not in peak:
            continue
        f = peak["frequency_hz"]
        if f > limit:
            continue
        if not any(abs(f - q["frequency_hz"]) <= tol for q in third["peaks"]):
            peak["confirmed"] = False
            del peak["possible_alias_of_hz"]
        elif not alias_collision(f, primary["rate_hz"], third["rate_hz"], tol):
            peak["confirmed"] = True
            del peak["possible_alias_of_hz"]
    return _set_confirmed_hz(primary)


def _set_confirmed_hz(primary):
    real = [p for p in primary["peaks"] if p["confirmed"]]
    primary["confirmed_hz"] = real[0]["frequency_hz"] if real else None
    return primary
