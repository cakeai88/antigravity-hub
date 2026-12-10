#!/usr/bin/env python3
"""v5.7.9 regression tests:
1. Immediate post-unblock quota & metadata refresh triggered on recovery.
2. Account reorder persists accounts_order AND resets default_sort='default' so
   custom ordering is never overwritten on restart."""

import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import hub.server as server


class TestPostUnblockQuotaRefresh(unittest.TestCase):
    def test_trigger_post_unblock_quota_refresh_calls_single_refresh(self):
        called = threading.Event()
        seen_kwargs = {}

        def fake_refresh(email, acc, probe_meta=False, ignore_validation_cooldown=False):
            seen_kwargs["email"] = email
            seen_kwargs["probe_meta"] = probe_meta
            seen_kwargs["ignore_validation_cooldown"] = ignore_validation_cooldown
            acc["gemini"] = {"quota_5h": 0.99, "quota_weekly": 0.99}
            called.set()
            return True

        sample = {
            "active_email": "active@example.com",
            "accounts": {
                "unblocked@example.com": {"email": "unblocked@example.com", "tier": "PRO", "gemini": {}},
            },
        }
        with patch.object(server.ENGINE, "load_accounts", return_value=sample), \
             patch.object(server.ENGINE, "refresh_single_account_quota", side_effect=fake_refresh), \
             patch.object(server.ENGINE, "save_accounts", return_value=True) as mock_save:
            server.ENGINE._trigger_post_unblock_quota_refresh("unblocked@example.com")
            self.assertTrue(called.wait(timeout=3.0), "Post-unblock refresh thread did not run")
            # Give save_accounts a brief moment to execute after called.set()
            import time
            time.sleep(0.05)
            self.assertEqual(seen_kwargs["email"], "unblocked@example.com")
            self.assertTrue(seen_kwargs["probe_meta"])
            self.assertTrue(seen_kwargs["ignore_validation_cooldown"])
            mock_save.assert_called()


class TestAccountReorderPersistence(unittest.TestCase):
    def test_render_table_rows_respects_saved_accounts_order(self):
        sample = {
            "active_email": "b@example.com",
            "accounts_order": ["c@example.com", "a@example.com", "b@example.com"],
            "accounts": {
                "a@example.com": {"email": "a@example.com", "tier": "PRO", "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9}},
                "b@example.com": {"email": "b@example.com", "tier": "PRO", "gemini": {"quota_5h": 0.8, "quota_weekly": 0.8}},
                "c@example.com": {"email": "c@example.com", "tier": "PRO", "gemini": {"quota_5h": 0.7, "quota_weekly": 0.7}},
            },
        }
        with patch.object(server.ENGINE, "load_accounts", return_value=sample):
            html = server.render_table_rows(include_oob=False, lang="en")
        idx_c = html.find('data-email="c@example.com"')
        idx_a = html.find('data-email="a@example.com"')
        idx_b = html.find('data-email="b@example.com"')
        self.assertGreater(idx_c, -1)
        self.assertLess(idx_c, idx_a)
        self.assertLess(idx_a, idx_b)

    def test_reorder_resets_default_sort_in_server_and_dashboard_js(self):
        srv_src = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        js_src = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn('save_hub_settings({"default_sort": "default"})', srv_src)
        self.assertIn("lsSet('hub_default_sort', 'default')", js_src)


if __name__ == "__main__":
    unittest.main()
