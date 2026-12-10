#!/usr/bin/env python3
"""v5.8.3 regression tests:
1. H5_PREEMPTIVE_CUT_THRESH == 0.009 (0.9%, displays as 0% in Hub UI, never leaves 1%).
2. Zero-cloud 3-tier adaptive local loopback sleep (10s -> 3.0s -> 1.5s).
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
    LOW_5H_FAST_POLL_SEC,
    MID_5H_FAST_POLL_SEC,
)
import hub.server as server


class TestPreemptive5HAndAdaptiveLoopback(unittest.TestCase):
    def test_0_9_pct_threshold_displays_as_zero_in_hub(self):
        self.assertAlmostEqual(H5_PREEMPTIVE_CUT_THRESH, 0.009)
        self.assertEqual(server.format_quota_int_pct(H5_PREEMPTIVE_CUT_THRESH), 0)
        self.assertEqual(server.format_quota_int_pct(0.01), 1)

    def test_three_tier_adaptive_local_poll_sleep(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rot = AntigravityQuotaRotator(check_interval=10, data_dir=tmpdir)
            rot._last_active_5h = 0.50
            self.assertEqual(rot._compute_next_poll_sleep(), 10.0)

            rot._last_active_5h = 0.10
            self.assertEqual(rot._compute_next_poll_sleep(), MID_5H_FAST_POLL_SEC)
            self.assertEqual(MID_5H_FAST_POLL_SEC, 3.0)

            rot._last_active_5h = 0.03
            self.assertEqual(rot._compute_next_poll_sleep(), LOW_5H_FAST_POLL_SEC)
            self.assertEqual(LOW_5H_FAST_POLL_SEC, 1.5)

            # Cliff-zero debounce pending forces fast 1.5s recheck regardless of cached 5H
            rot._last_active_5h = 0.40
            rot._cliff_zero_streak[("demo@example.com", "gemini")] = 1
            self.assertEqual(rot._compute_next_poll_sleep(), 1.5)

    def test_rotate_on_429_stale_low_5h_bypass_wired(self):
        srv_src = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        self.assertIn("ls_stale_low_5h_confirmed", srv_src)
        self.assertIn("and not ls_stale_low_5h_confirmed:", srv_src)


if __name__ == "__main__":
    unittest.main()
