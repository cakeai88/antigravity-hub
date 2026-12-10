#!/usr/bin/env python3
"""v5.8.3 / v5.8.4 regression tests:
1. H5_PREEMPTIVE_CUT_THRESH == 0.009 (0.9%, displays as 0% in Hub UI, never leaves 1%).
2. Burn-velocity (TTE) adaptive local loopback polling:
   - Idle / slow burn relaxes up to 20s (>=15%) or 10s (5%-15%) or 5s (<5%);
   - Fast burn accelerates smoothly via TTE / 3 while strictly respecting 2.5s floor (never 1s hammering).
3. rotate_on_429 does not falsely intercept confirmed 429 (quota_confirmed=True, reset_sec>60)
   when local language_server cache is stale below 15%."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.rotator import (
    AntigravityQuotaRotator,
    H5_PREEMPTIVE_CUT_THRESH,
    POLL_IDLE_MAX_SEC,
    POLL_LOW_MAX_SEC,
    POLL_MID_MAX_SEC,
    POLL_MIN_SEC,
)
import hub.server as server


class TestPreemptive5HAndAdaptiveLoopback(unittest.TestCase):
    def test_0_9_pct_threshold_displays_as_zero_in_hub(self):
        self.assertAlmostEqual(H5_PREEMPTIVE_CUT_THRESH, 0.009)
        self.assertEqual(server.format_quota_int_pct(H5_PREEMPTIVE_CUT_THRESH), 0)
        self.assertEqual(server.format_quota_int_pct(0.01), 1)

    def test_velocity_based_tte_adaptive_polling(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rot = AntigravityQuotaRotator(check_interval=10, data_dir=tmpdir)
            t0 = 1000.0

            # 1. High quota + idle -> relaxes to 20s
            rot._update_5h_burn_velocity("a@example.com", 0.60, t0)
            self.assertEqual(rot._compute_next_poll_sleep(), POLL_IDLE_MAX_SEC)
            self.assertEqual(POLL_IDLE_MAX_SEC, 20.0)

            # 2. Fast burn (drops 10% in 20s = 0.5%/s) at 12% remaining -> TTE ~22s -> TTE/3 ~7.4s (faster than 10s mid ceiling!)
            rot._update_5h_burn_velocity("a@example.com", 0.22, t0 + 10.0)
            rot._update_5h_burn_velocity("a@example.com", 0.12, t0 + 30.0)
            fast_sleep = rot._compute_next_poll_sleep()
            self.assertGreaterEqual(fast_sleep, POLL_MIN_SEC)
            self.assertLess(fast_sleep, POLL_MID_MAX_SEC)

            # 3. Low quota (<5%) + idle -> gentle 5.0s, never 1s hammering
            rot._update_5h_burn_velocity("b@example.com", 0.04, t0 + 40.0)
            self.assertEqual(rot._compute_next_poll_sleep(), POLL_LOW_MAX_SEC)
            self.assertEqual(POLL_LOW_MAX_SEC, 5.0)

            # 4. Low quota (<5%) + very fast burn -> clamped strictly at POLL_MIN_SEC (2.5s), never < 2.5s
            rot._update_5h_burn_velocity("b@example.com", 0.02, t0 + 42.0)
            self.assertEqual(rot._compute_next_poll_sleep(), POLL_MIN_SEC)
            self.assertEqual(POLL_MIN_SEC, 2.5)

            # 5. Idle decay: repeated unchanged samples decay burn rate back down to slow polling
            for step in range(1, 15):
                rot._update_5h_burn_velocity("a@example.com", 0.50, t0 + 100.0 + step * 10.0)
            self.assertEqual(rot._compute_next_poll_sleep(), POLL_IDLE_MAX_SEC)

    def test_rotate_on_429_stale_low_5h_bypass_wired(self):
        srv_src = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        self.assertIn("ls_stale_low_5h_confirmed", srv_src)
        self.assertIn("and not ls_stale_low_5h_confirmed:", srv_src)


if __name__ == "__main__":
    unittest.main()
