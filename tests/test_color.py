import unittest

import numpy as np

from cc import color


def reading_for(spectrum, lux, gain_code=8, tint_us=100000):
    """A /measure "tcs3530" block as the model sensor would produce it."""
    spectrum = np.asarray(spectrum, dtype=float)
    spectrum = spectrum * lux / color.spectrum_to_xyz(spectrum)[1]
    counts = color.tcs3530_predict(spectrum) * tint_us / color.REFERENCE_TINT_US
    ratio = color.tcs3530_gain()["ratio"]
    passed = color.tcs3530_diffuser() or {}
    counts = counts * [passed.get(c, 1.0) for c in color.CHANNELS]  # behind the sheet
    return {
        "ok": True, "gain_code": gain_code, "tint_us": tint_us, "saturated": False,
        "counts": {c: float(counts[i] * ratio[c][gain_code])
                   for i, c in enumerate(color.CHANNELS)},
    }


class CctTest(unittest.TestCase):
    def test_blackbody_is_on_the_locus(self):
        for kelvin in (2000, 2856, 4000, 6500, 10000):
            cct, duv = color.cct_duv(color.blackbody(kelvin) @ color.cmfs())
            self.assertAlmostEqual(cct, kelvin, delta=kelvin * 0.002)
            self.assertAlmostEqual(duv, 0, delta=1e-4)

    def test_standard_illuminants(self):
        # Published values: D65 6504 K, Duv +0.0032; A 2856 K on the locus.
        cct, duv = color.cct_duv(color.illuminants()["D65"] @ color.cmfs())
        self.assertAlmostEqual(cct, 6504, delta=15)
        self.assertAlmostEqual(duv, 0.0032, delta=0.0004)
        cct, duv = color.cct_duv(color.illuminants()["A"] @ color.cmfs())
        self.assertAlmostEqual(cct, 2856, delta=5)
        self.assertAlmostEqual(duv, 0, delta=2e-4)

    def test_duv_sign(self):
        base = color.blackbody(4000) @ color.cmfs()
        greener = base * [1, 1.05, 1]
        pinker = base * [1, 0.95, 1]
        self.assertGreater(color.cct_duv(greener)[1], 0.003)
        self.assertLess(color.cct_duv(pinker)[1], -0.003)

    def test_out_of_range(self):
        self.assertEqual(color.cct_duv(np.array([1.0, 0.2, 0.0])), (None, None))


class ModelTest(unittest.TestCase):
    def test_lux_scale_matches_datasheet_statement(self):
        # Datasheet: 150 uW/cm2 of the 2700 K LED is "approx. 450 lux".
        led = color.illuminants()[color.REFERENCE_LED]
        lux = color.spectrum_to_xyz(led * 150 / led.sum())[1]
        self.assertAlmostEqual(lux, 450, delta=25)

    def test_matrix_reproduces_reference_sources(self):
        worst_uv, worst_lux = 0, 0
        for name, spectrum in color.training_spectra().items():
            truth = color.spectrum_to_xyz(spectrum)
            got = color.tcs3530_matrix() @ color.tcs3530_predict(spectrum)[:3]
            duv = np.hypot(*(color._uv1960(got) - color._uv1960(truth)))
            worst_uv = max(worst_uv, duv)
            worst_lux = max(worst_lux, abs(got[1] / truth[1] - 1))
        self.assertLess(worst_uv, 0.004)
        self.assertLess(worst_lux, 0.015)

    def test_end_to_end_d65(self):
        r = color.tcs3530_light(reading_for(color.illuminants()["D65"], lux=500))
        self.assertTrue(r["valid"])
        self.assertAlmostEqual(r["lux"], 500, delta=8)
        self.assertAlmostEqual(r["cct_k"], 6504, delta=120)
        self.assertAlmostEqual(r["x"], 0.3127, delta=0.003)
        self.assertAlmostEqual(r["y"], 0.3290, delta=0.003)

    def test_gain_and_time_do_not_change_the_answer(self):
        spectrum = color.illuminants()["LED-B3"]
        a = color.tcs3530_light(reading_for(spectrum, 300, gain_code=5, tint_us=512000))
        b = color.tcs3530_light(reading_for(spectrum, 300, gain_code=12, tint_us=25000))
        self.assertAlmostEqual(a["lux"], b["lux"], delta=1e-6 * a["lux"])
        self.assertAlmostEqual(a["cct_k"], b["cct_k"], delta=0.01)

    def test_uncertainty_brackets_the_value(self):
        r = color.tcs3530_light(reading_for(color.illuminants()["A"], lux=100))
        for key in ("lux", "x", "y", "cct_k"):
            lo, hi = r["uncertainty"][key]
            self.assertLess(lo, r[key])
            self.assertGreater(hi, r[key])
        lo, hi = r["uncertainty"]["lux"]
        self.assertGreater((hi - lo) / r["lux"], 0.15)  # about +-10 %

    def test_diffuser_correction_is_applied(self):
        passed = color.tcs3530_diffuser()
        if passed is None:
            self.skipTest("no diffuser calibration in data/")
        reading = reading_for(color.illuminants()["LED-B3"], lux=100)
        norm = color.tcs3530_normalize(reading)
        bare = reading["counts"]["Y"] / passed["Y"] * color.REFERENCE_TINT_US / reading["tint_us"]
        self.assertAlmostEqual(norm["Y"], bare, delta=1e-6 * bare)
        self.assertTrue(color.tcs3530_light(reading)["diffuser_corrected"])

    def test_saturated_reading_is_rejected(self):
        reading = reading_for(color.illuminants()["A"], lux=100)
        reading["saturated"] = True
        r = color.tcs3530_light(reading)
        self.assertFalse(r["valid"])
        self.assertNotIn("lux", r)

    def test_low_signal_warns(self):
        r = color.tcs3530_light(reading_for(color.illuminants()["A"], lux=0.05, gain_code=4))
        self.assertTrue(any("low signal" in w for w in r["warnings"]))


if __name__ == "__main__":
    unittest.main()
