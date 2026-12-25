import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cctv_storage import CameraGroup, estimate, load_groups, usable_fraction


def write_csv(text: str) -> str:
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".csv", delete=False, encoding="utf-8"
    )
    handle.write(text)
    handle.close()
    return handle.name


class TestCameraGroup(unittest.TestCase):
    def test_daily_bytes_full_day(self):
        # 1 camera at 8 Mbps for 24 h = 8e6/8 * 86400 = 86.4 GB
        group = CameraGroup("gate", 1, 8.0)
        self.assertAlmostEqual(group.daily_bytes / 1e9, 86.4, places=6)

    def test_motion_and_hours_scale_linearly(self):
        full = CameraGroup("a", 2, 4.0)
        half = CameraGroup("b", 2, 4.0, hours_per_day=12, motion_percent=50)
        self.assertAlmostEqual(half.daily_bytes, full.daily_bytes / 4)

    def test_peak_bandwidth(self):
        self.assertEqual(CameraGroup("yard", 10, 6.0).peak_mbps, 60.0)

    def test_invalid_values_rejected(self):
        for kwargs in (
            {"count": 0, "bitrate_mbps": 4},
            {"count": 1, "bitrate_mbps": 0},
            {"count": 1, "bitrate_mbps": 4, "hours_per_day": 25},
            {"count": 1, "bitrate_mbps": 4, "motion_percent": 101},
        ):
            with self.assertRaises(ValueError):
                CameraGroup("x", **kwargs).validate()


class TestEstimate(unittest.TestCase):
    def test_retention_and_margin(self):
        groups = [CameraGroup("gate", 1, 8.0)]  # 0.0864 TB/day
        est = estimate(groups, retention_days=10, margin_percent=0)
        self.assertAlmostEqual(est.daily_tb, 0.0864, places=6)
        self.assertAlmostEqual(est.usable_tb, 0.864, places=6)
        est_margin = estimate(groups, retention_days=10, margin_percent=10)
        self.assertAlmostEqual(est_margin.usable_tb, 0.9504, places=6)

    def test_raid5_raw_capacity(self):
        self.assertAlmostEqual(usable_fraction(5, 4), 0.75)
        groups = [CameraGroup("gate", 1, 8.0)]
        est = estimate(groups, 10, raid=5, disks=4, margin_percent=0)
        self.assertAlmostEqual(est.raw_tb, est.usable_tb / 0.75, places=6)

    def test_raid_validation(self):
        with self.assertRaises(ValueError):
            usable_fraction(5, 1)
        with self.assertRaises(ValueError):
            usable_fraction(6, 2)
        with self.assertRaises(ValueError):
            usable_fraction(10, 3)
        with self.assertRaises(ValueError):
            usable_fraction(3, 4)

    def test_disks_needed_rounds_up(self):
        groups = [CameraGroup("gate", 10, 8.0)]  # 0.864 TB/day
        est = estimate(groups, 30, disk_tb=8, margin_percent=0)
        # 25.92 TB usable -> ceil(25.92/8) = 4 disks
        self.assertEqual(est.disks_needed, 4)


class TestLoadGroups(unittest.TestCase):
    def test_loads_csv_with_defaults(self):
        path = write_csv("name,count,bitrate_mbps\nمدخل,4,6\n")
        groups = load_groups(path)
        self.assertEqual(groups[0].count, 4)
        self.assertEqual(groups[0].hours_per_day, 24)
        self.assertEqual(groups[0].motion_percent, 100)

    def test_bad_csv_rejected(self):
        with self.assertRaises(ValueError):
            load_groups(write_csv("name,count\nx,1\n"))
        with self.assertRaises(ValueError):
            load_groups(write_csv("name,count,bitrate_mbps\nx,0,4\n"))


if __name__ == "__main__":
    unittest.main()
