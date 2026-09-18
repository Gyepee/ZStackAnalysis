"""Regression checks for the all-frame median analysis contract."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import tifffile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from stack_baseline import median_stack_with_qc


class MedianBaselineTests(unittest.TestCase):
    def test_outlier_is_retained_and_volume_is_median(self):
        rng = np.random.default_rng(14)
        base = rng.integers(10, 100, size=(16, 16)).astype(np.float32)
        frames = np.stack([base, base + 1, base + 2, base + 3, 1000 - base])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.tif'
            tifffile.imwrite(path, frames, photometric='minisblack')
            metadata = SimpleNamespace(
                source_path=path, frames_per_slice=5, expected_pages=5,
                n_slices=1, height_px=16, width_px=16, animal_id='synthetic',
                date='test', scan_id='test', session_id='test', z_positions_um=[12.5],
            )
            with patch('stack_baseline.estimate_rigid_shift', return_value=(0, 0, 0)):
                volume, rows, pages = median_stack_with_qc(metadata, 0, 1)
            np.testing.assert_array_equal(volume[0], np.median(frames, axis=0))
            self.assertFalse(np.allclose(volume[0], np.mean(frames, axis=0)))
            self.assertEqual(pages, 5)
            self.assertEqual(rows[0]['frames_kept'], 5)
            self.assertEqual(rows[0]['frames_dropped'], 0)
            self.assertLess(rows[0]['kept_frame_corr_min'], 0)
            self.assertEqual(rows[0]['z_um'], 12.5)

    def test_both_entrypoints_use_baseline(self):
        import build_volumes
        import build_multichannel_volume
        for module in (build_volumes, build_multichannel_volume):
            self.assertIs(module.median_stack_with_qc, median_stack_with_qc)
            self.assertEqual(module.CONFIG['aggregation'], 'median')
            self.assertFalse(module.CONFIG['frame_stability_filter']['enabled'])
            self.assertEqual(module.CONFIG['discard_initial_frames_per_slice'], 0)


if __name__ == '__main__':
    unittest.main()
