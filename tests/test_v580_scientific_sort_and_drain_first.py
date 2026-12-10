#!/usr/bin/env python3
"""v5.8.0 regression tests:
1. Drain-First rotation strategy (soonest weekly reset bucket -> full 5H >= 95% -> lowest weekly quota).
2. Option B 4-layer strict tier-first sorting (ULTRA > PRO > FREE, usable > cooling > exhausted > blocked)
   in both Web/macOS dashboard.js and Linux Qt6 models.cpp."""

import datetime
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.rotator import AntigravityQuotaRotator


class TestDrainFirstRotationStrategy(unittest.TestCase):
    def _iso(self, offset_sec: int) -> str:
        return datetime.datetime.fromtimestamp(
            int(time.time()) + offset_sec, tz=datetime.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

    def test_drain_first_prefers_lowest_weekly_with_full_5h_in_same_reset_bucket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rot = AntigravityQuotaRotator(data_dir=tmpdir)
            rst_soon_a = self._iso(2 * 86400 + 3600)
            rst_soon_b = self._iso(2 * 86400 + 4800)
            rst_soon_c = self._iso(2 * 86400 + 5400)
            accounts = {
                "active@test.com": {
                    "tier": "PRO", "has_5h": True, "refresh_token": "rt0",
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.5, "reset_time_weekly": rst_soon_a},
                },
                "pro_high@test.com": {
                    "tier": "PRO", "has_5h": True, "refresh_token": "rt1",
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 0.985, "reset_time_weekly": rst_soon_c},
                },
                "pro_mid@test.com": {
                    "tier": "PRO", "has_5h": True, "refresh_token": "rt2",
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 0.663, "reset_time_weekly": rst_soon_b},
                },
                "pro_low@test.com": {
                    "tier": "PRO", "has_5h": True, "refresh_token": "rt3",
                    "gemini": {"quota_5h": 0.9999, "quota_weekly": 0.600, "reset_time_weekly": rst_soon_a},
                },
                "half5h@test.com": {
                    "tier": "PRO", "has_5h": True, "refresh_token": "rt4",
                    "gemini": {"quota_5h": 0.55, "quota_weekly": 0.30, "reset_time_weekly": rst_soon_a},
                },
            }
            pick = rot.pick_best_standby_account(
                accounts,
                "active@test.com",
                rot_mode="pro_only",
                strategy="drain-first",
            )
            self.assertEqual(pick, "pro_low@test.com")

    def test_drain_first_prefers_soonest_weekly_reset_bucket(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rot = AntigravityQuotaRotator(data_dir=tmpdir)
            rst_2d = self._iso(2 * 86400)
            rst_6d = self._iso(6 * 86400)
            accounts = {
                "active@test.com": {
                    "tier": "PRO", "has_5h": True, "refresh_token": "rt0",
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.5, "reset_time_weekly": rst_2d},
                },
                "far_low@test.com": {
                    "tier": "PRO", "has_5h": True, "refresh_token": "rt1",
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 0.25, "reset_time_weekly": rst_6d},
                },
                "soon_mid@test.com": {
                    "tier": "PRO", "has_5h": True, "refresh_token": "rt2",
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 0.65, "reset_time_weekly": rst_2d},
                },
            }
            pick = rot.pick_best_standby_account(
                accounts,
                "active@test.com",
                rot_mode="pro_only",
                strategy="drain-first",
            )
            self.assertEqual(pick, "soon_mid@test.com")


class TestOptionBSortContracts(unittest.TestCase):
    def test_dashboard_js_and_qt_models_implement_four_layer_strict_tier_sort(self):
        js_src = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        cpp_src = (ROOT / "src" / "models.cpp").read_text(encoding="utf-8")
        srv_src = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        qml_src = (ROOT / "src" / "SettingsDialog.qml").read_text(encoding="utf-8")

        self.assertIn("function computeQuotaSortTuple", js_src)
        self.assertIn("function compareRowsForSort", js_src)
        self.assertIn("'drain-first'", js_src)
        self.assertIn("std::make_tuple(-tierRank, -band, primary, secondary)", cpp_src)
        self.assertIn('value="drain-first"', srv_src)
        self.assertIn('value: "drain-first"', qml_src)
        # Ensure tierRank precedes band in JS compareRowsForSort so FREE never interleaves between PROs
        idx_tier = js_src.find("if (ka.tierRank !== kb.tierRank)")
        idx_band = js_src.find("if (ka.band !== kb.band)")
        self.assertGreater(idx_tier, -1)
        self.assertLess(idx_tier, idx_band)
        # Ensure saveSettings immediately re-filters table when toggling hide_exhausted
        save_fn = js_src[js_src.find("async function saveSettings()"):js_src.find("function openImportModal()")]
        self.assertIn("filterTable();", save_fn)
        self.assertIn("applyMask();", save_fn)


if __name__ == "__main__":
    unittest.main()
