import os
import unittest

import numpy as np

from cc import color, spectrum


def lab(xyz, white):
    t = xyz / white
    f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def patches():
    path = os.path.join(color.DATA, "colorchecker_reflectance.csv")
    return np.genfromtxt(path, delimiter=",", skip_header=1)[:, 1:].T


def worst_patch_error(source):
    """Largest CIELAB error over the 24 ColorChecker patches when the light
    is replaced by its reconstruction from ideal band readings."""
    rebuilt = spectrum.reconstruct(spectrum.band_values(source))
    white = source @ color.cmfs()
    rebuilt = rebuilt * white[1] / (rebuilt @ color.cmfs())[1]
    return max(np.linalg.norm(lab((source * p) @ color.cmfs(), white) -
                              lab((rebuilt * p) @ color.cmfs(), white)) for p in patches())


class ReconstructTest(unittest.TestCase):
    def test_band_values_are_reproduced(self):
        source = color.illuminants()["LED-B3"]
        values = spectrum.band_values(source)
        again = spectrum.band_values(spectrum.reconstruct(values))
        np.testing.assert_allclose(again, values, rtol=0.03)

    def test_smooth_sources_predict_patches_closely(self):
        for name in ("A", "D65", "LED-B1", "LED-B5"):
            self.assertLess(worst_patch_error(color.illuminants()[name]), 0.6, name)
        self.assertLess(worst_patch_error(color.blackbody(3000)), 0.1)

    def test_spiky_sources_are_within_stated_limits(self):
        self.assertLess(worst_patch_error(color.illuminants()["LED-RGB1"]), 3.0)
        self.assertLess(worst_patch_error(color.illuminants()["FL11"]), 7.0)

    def test_scale_invariance(self):
        source = color.illuminants()["D50"]
        a = spectrum.reconstruct(spectrum.band_values(source))
        b = spectrum.reconstruct(spectrum.band_values(source * 1e4))
        np.testing.assert_allclose(b, a * 1e4, rtol=1e-6, atol=1e-6 * a.max() * 1e4)

    def test_darkness_gives_zero(self):
        self.assertEqual(spectrum.reconstruct(np.zeros(len(spectrum.BANDS))).max(), 0)

    def test_never_negative(self):
        rng = np.random.default_rng(3)
        for _ in range(5):
            self.assertGreaterEqual(spectrum.reconstruct(rng.uniform(0, 1, 11)).min(), 0)


if __name__ == "__main__":
    unittest.main()
