#!/usr/bin/env python3
"""v5.7.10 regression tests: PRO accounts missing aicode scope must use the
authoritative PRO cohort median weekly reset anchor instead of fabricating
r5 + 6d 19h (6d 23h)."""

import datetime
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import hub.server as server


class TestProCohortWeeklyAnchor(unittest.TestCase):
    def test_cohort_median_computed_from_authoritative_pro_peers(self):
        now_ep = int(time.time())
        t1 = datetime.datetime.fromtimestamp(now_ep + 2 * 86400 + 12 * 3600, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        t2 = datetime.datetime.fromtimestamp(now_ep + 2 * 86400 + 13 * 3600, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        t3 = datetime.datetime.fromtimestamp(now_ep + 2 * 86400 + 14 * 3600, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        fake_bad = datetime.datetime.fromtimestamp(now_ep + 6 * 86400 + 23 * 3600, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        accounts = {
            "pro1@example.com": {"tier": "PRO", "has_5h": True, "aicode_scope_missing": False, "weekly_estimated": False, "gemini": {"reset_time_weekly": t1}},
            "pro2@example.com": {"tier": "PRO", "has_5h": True, "aicode_scope_missing": False, "weekly_estimated": False, "gemini": {"reset_time_weekly": t2}},
            "pro3@example.com": {"tier": "PRO", "has_5h": True, "aicode_scope_missing": False, "weekly_estimated": False, "gemini": {"reset_time_weekly": t3}},
            "missing@example.com": {"tier": "PRO", "has_5h": True, "aicode_scope_missing": True, "weekly_estimated": True, "gemini": {"reset_time_weekly": fake_bad}},
            "free@example.com": {"tier": "FREE", "has_5h": False, "aicode_scope_missing": False, "weekly_estimated": False, "gemini": {"reset_time_weekly": fake_bad}},
        }
        cohort = server._compute_pro_cohort_weekly_reset_iso(accounts, now_ep)
        self.assertEqual(cohort, t2)

    def test_calibrate_pro_cohort_fixes_drifted_6d_23h_account(self):
        now_ep = int(time.time())
        cohort_iso = datetime.datetime.fromtimestamp(now_ep + 2 * 86400 + 13 * 3600, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        drifted_iso = datetime.datetime.fromtimestamp(now_ep + 6 * 86400 + 23 * 3600, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        accounts = {
            "pro1@example.com": {"tier": "PRO", "has_5h": True, "aicode_scope_missing": False, "weekly_estimated": False, "gemini": {"reset_time_weekly": cohort_iso}},
            "pro2@example.com": {"tier": "PRO", "has_5h": True, "aicode_scope_missing": False, "weekly_estimated": False, "gemini": {"reset_time_weekly": cohort_iso}},
            "pro_drifted@example.com": {"tier": "PRO", "has_5h": True, "aicode_scope_missing": True, "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_weekly": drifted_iso}},
            "free@example.com": {"tier": "FREE", "has_5h": False, "aicode_scope_missing": True, "gemini": {"quota_weekly": 0.5, "reset_time_weekly": drifted_iso}},
        }
        calibrated = server.calibrate_pro_cohort_weekly_resets(accounts, now_ep)
        self.assertEqual(calibrated, 1)
        self.assertEqual(accounts["pro_drifted@example.com"]["gemini"]["reset_time_weekly"], cohort_iso)
        self.assertTrue(accounts["pro_drifted@example.com"].get("weekly_estimated"))
        # FREE account must NOT be altered by PRO cohort calibration
        self.assertEqual(accounts["free@example.com"]["gemini"]["reset_time_weekly"], drifted_iso)


if __name__ == "__main__":
    unittest.main()
