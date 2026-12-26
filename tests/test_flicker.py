import math
import unittest

import numpy as np

from cc.flicker import alias_collision, analyze, confirm, settle

RATE = 4000.0
N = 2048


def tone(freq, depth, rate=RATE, n=N, mean=1700.0):
    t = np.arange(n) / rate
    return mean * (1 + depth * np.sin(2 * math.pi * freq * t + 0.7))


class FlickerTest(unittest.TestCase):
    def test_sine_amplitude_and_frequency(self):
        # 101.3 Hz falls between two bins: the worst case for a naive reading.
        r = analyze(tone(101.3, 0.10), RATE)
        self.assertTrue(r["flicker_detected"])
        self.assertAlmostEqual(r["dominant_hz"], 101.3, delta=0.5)
        self.assertAlmostEqual(r["peaks"][0]["amplitude_pct"], 10.0, delta=0.2)
        self.assertAlmostEqual(r["modulation_pct"], 10.0, delta=0.3)
        self.assertAlmostEqual(r["rms_pct"], 10.0 / math.sqrt(2), delta=0.1)
        # Flicker index of a sine with depth m is m / pi.
        self.assertAlmostEqual(r["flicker_index"], 0.10 / math.pi, delta=0.002)

    def test_bin_centred_tone(self):
        f = 100 * RATE / N  # exactly on a bin
        r = analyze(tone(f, 0.05), RATE)
        self.assertAlmostEqual(r["peaks"][0]["amplitude_pct"], 5.0, delta=0.1)

    def test_steady_light_with_noise_has_no_peaks(self):
        rng = np.random.default_rng(1)
        r = analyze(1700 + rng.normal(0, 8, N), RATE)
        self.assertFalse(r["flicker_detected"])
        self.assertIsNone(r["dominant_hz"])
        self.assertLess(r["modulation_pct"], 2.0)

    def test_two_tones_are_separated_and_ranked(self):
        x = tone(100, 0.08) + tone(977, 0.02) - 1700
        r = analyze(x, RATE)
        got = [(round(p["frequency_hz"]), round(p["amplitude_pct"], 1)) for p in r["peaks"][:2]]
        self.assertEqual(got, [(100, 8.0), (977, 2.0)])

    def test_square_wave_modulation_depth(self):
        # PWM-like: 30 % duty between two levels, 20 % peak-to-peak modulation.
        t = np.arange(N) / RATE
        x = np.where((t * 250) % 1 < 0.3, 1200.0, 800.0)
        r = analyze(x, RATE)
        self.assertAlmostEqual(r["modulation_pct"], 20.0, delta=0.1)
        self.assertAlmostEqual(r["dominant_hz"], 250.0, delta=0.5)

    def test_nyquist_artifact_is_ignored(self):
        x = tone(100, 0.05) + 60 * np.where(np.arange(N) % 2, 1.0, -1.0)
        r = analyze(x, RATE)
        self.assertEqual(len(r["peaks"]), 1)
        self.assertAlmostEqual(r["dominant_hz"], 100.0, delta=0.5)

    def test_clipping_is_reported(self):
        r = analyze(np.minimum(tone(100, 0.5), 2000), RATE, fullscale=2000)
        self.assertTrue(r["clipped"])

    def test_integrating_samples_are_corrected(self):
        # Each sample is the average over its period, as the sensor delivers.
        over = 32
        fine = tone(1500, 0.10, rate=RATE * over, n=N * over)
        r = analyze(fine.reshape(N, over).mean(axis=1), RATE, integrating=True)
        self.assertAlmostEqual(r["dominant_hz"], 1500, delta=1)
        self.assertAlmostEqual(r["peaks"][0]["amplitude_pct"], 10.0, delta=0.2)

    def test_confirm_separates_real_from_alias(self):
        # 300 Hz is real at both rates. 3100 Hz folds to 900 Hz at 4 kHz and
        # to 100 Hz at 3.2 kHz, so the two captures disagree about it.
        def capture(rate):
            t = np.arange(N) / rate
            x = 1700 * (1 + 0.05 * np.sin(2 * math.pi * 300 * t)
                        + 0.03 * np.sin(2 * math.pi * 3100 * t))
            return analyze(x, rate)

        r = confirm(capture(4000.0), capture(3200.0))
        marks = {round(p["frequency_hz"]): p["confirmed"] for p in r["peaks"]}
        self.assertEqual(marks, {300: True, 900: False})
        self.assertAlmostEqual(r["confirmed_hz"], 300, delta=1)

    def test_confirm_cannot_check_above_second_range(self):
        a = analyze(tone(1900, 0.05), RATE)
        b = analyze(tone(1900, 0.05, rate=3200.0), 3200.0)
        self.assertIsNone(confirm(a, b)["peaks"][0]["confirmed"])

    def test_alias_landing_on_the_same_frequency_at_both_rates(self):
        # 3629 Hz is 371 Hz below 4000 and 371 Hz above 3258: both captures
        # show a 371 Hz peak although nothing flickers at 371 Hz.
        def capture(rate, freq):
            return analyze(tone(freq, 0.05, rate=rate), rate)

        a, b = capture(4000.0, 3629.0), capture(3258.0, 3629.0)
        r = confirm(a, b)
        peak = r["peaks"][0]
        self.assertAlmostEqual(peak["frequency_hz"], 371, delta=1)
        self.assertIsNone(peak["confirmed"])
        self.assertAlmostEqual(peak["possible_alias_of_hz"], 3629, delta=5)
        self.assertIsNone(r["confirmed_hz"])
        # A third rate puts the alias somewhere else, which settles it.
        r = settle(r, capture(2837.0, 3629.0))
        self.assertIs(r["peaks"][0]["confirmed"], False)
        self.assertNotIn("possible_alias_of_hz", r["peaks"][0])

    def test_real_flicker_at_a_collision_frequency_is_settled_as_real(self):
        def capture(rate):
            return analyze(tone(371.0, 0.05, rate=rate), rate)

        r = confirm(capture(4000.0), capture(3258.0))
        self.assertIsNone(r["peaks"][0]["confirmed"])
        r = settle(r, capture(2837.0))
        self.assertIs(r["peaks"][0]["confirmed"], True)
        self.assertAlmostEqual(r["confirmed_hz"], 371, delta=1)

    def test_alias_collision_only_at_special_frequencies(self):
        self.assertIsNone(alias_collision(100.0, 4000.0, 3258.0, 7.0))
        self.assertAlmostEqual(alias_collision(371.0, 4000.0, 3258.0, 7.0), 3629.0, delta=7)

    def test_rejects_useless_input(self):
        with self.assertRaises(ValueError):
            analyze([1, 2, 3], RATE)
        with self.assertRaises(ValueError):
            analyze([0] * 128, RATE)


if __name__ == "__main__":
    unittest.main()
