import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from cuboid_methods import pre_asinh_threshold_normalize, depth_compensated_normalize

class MethodDTests(unittest.TestCase):
    def test_zero_threshold_reproduces_c_normalization(self):
        volume = np.arange(48, dtype=float).reshape(3, 4, 4)
        display = dict(background_percentile=0, signal_percentile=100,
                       max_gain_ratio=8, smooth_planes=1, asinh_strength=2.5)
        expected, _ = depth_compensated_normalize(volume, **display)
        actual, meta = pre_asinh_threshold_normalize(volume, post_asinh_threshold=0, **display)
        np.testing.assert_allclose(actual, expected, atol=1e-7)
        self.assertEqual(meta['pre_asinh_threshold'], 0)

    def test_matched_cutoff_and_monotonicity(self):
        volume = np.linspace(0, 1, 1001).reshape(1, 1, -1)
        actual, meta = pre_asinh_threshold_normalize(volume,
            post_asinh_threshold=0.2, background_percentile=0,
            signal_percentile=100, max_gain_ratio=8, smooth_planes=1, asinh_strength=2.5)
        cutoff = meta['pre_asinh_threshold']
        self.assertAlmostEqual(np.arcsinh(2.5 * cutoff) / np.arcsinh(2.5), .2)
        self.assertTrue(np.all(actual[volume <= cutoff] == 0))
        self.assertTrue(np.all(np.diff(actual.ravel()) >= 0))
        self.assertAlmostEqual(float(actual.max()), 1)

if __name__ == '__main__':
    unittest.main()
