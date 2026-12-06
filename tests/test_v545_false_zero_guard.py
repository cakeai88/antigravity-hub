import json
import os
import tempfile
import unittest
from unittest.mock import patch

from core.rotator import AntigravityQuotaRotator
import hub.server as server


class TestV545FalseZeroGuard(unittest.TestCase):
    def _make_rotator_env(self, tmpdir: str, g5: float, gw: float):
        os.makedirs(os.path.join(tmpdir, "data"), exist_ok=True)
        with open(os.path.join(tmpdir, "auto_rotation_config.json"), "w", encoding="utf-8") as f:
            json.dump({"mode": "ultra_only", "enabled": True, "policy": "ultra_only"}, f)
        with open(os.path.join(tmpdir, "data", "hub_settings.json"), "w", encoding="utf-8") as f:
            json.dump({"rotation_strategy": "highest-quota", "gemini_threshold": 0.0, "background_usage_polling": False}, f)
        self._write_accounts(tmpdir, g5, gw)

    def _write_accounts(self, tmpdir: str, g5: float, gw: float):
        doc = {
            "active_email": "demo_ultra_b@gmail.com",
            "accounts_order": ["demo_ultra_b@gmail.com", "demo_ultra_d@gmail.com"],
            "accounts": {
                "demo_ultra_b@gmail.com": {
                    "email": "demo_ultra_b@gmail.com",
                    "tier": "PAID_PRO",
                    "is_ultra": True,
                    "paid_tier_id": "g1-ultra-tier",
                    "has_5h": True,
                    "access_token": "at_q",
                    "refresh_token": "rt_q",
                    "gemini": {"quota_5h": g5, "quota_weekly": gw},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 0.0},
                },
                "demo_ultra_d@gmail.com": {
                    "email": "demo_ultra_d@gmail.com",
                    "tier": "PAID_PRO",
                    "is_ultra": True,
                    "paid_tier_id": "g1-ultra-tier",
                    "has_5h": True,
                    "access_token": "at_n",
                    "refresh_token": "rt_n",
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 0.9},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 0.5},
                },
            },
        }
        with open(os.path.join(tmpdir, "accounts_hub.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)

    def test_single_frame_cliff_zero_is_debounced_and_recovers(self):
        with tempfile.TemporaryDirectory() as td:
            self._make_rotator_env(td, 0.95, 0.26)
            rot = AntigravityQuotaRotator(data_dir=td)
            rot.log_watcher.poll = lambda now_ts=None: None
            loader = lambda: json.load(open(os.path.join(td, "accounts_hub.json"), encoding="utf-8"))
            with patch.object(server.ENGINE, "sync_from_local_language_server", return_value=False), \
                 patch.object(server.ENGINE, "ensure_fresh_token", return_value=("at_q", False)), \
                 patch.object(rot.switcher, "ensure_fresh_token", return_value=("at_q", False)), \
                 patch.object(rot.switcher, "load_hub_accounts", side_effect=loader), \
                 patch.object(server.ENGINE, "load_accounts", side_effect=loader), \
                 patch.object(rot.switcher, "switch_account", return_value=(True, "ok")) as mock_sw:
                self.assertFalse(rot.check_and_rotate_once())
                self._write_accounts(td, 0.0, 0.0)
                self.assertFalse(rot.check_and_rotate_once())
                mock_sw.assert_not_called()
                self._write_accounts(td, 0.95, 0.26)
                self.assertFalse(rot.check_and_rotate_once())
                self._write_accounts(td, 0.0, 0.0)
                self.assertFalse(rot.check_and_rotate_once())
                mock_sw.assert_not_called()
                self.assertTrue(rot.check_and_rotate_once())
                mock_sw.assert_called_once_with("demo_ultra_d@gmail.com", force_hot_switch=True, inject_recovery=True)

    def test_gradual_burn_to_zero_switches_immediately(self):
        with tempfile.TemporaryDirectory() as td:
            self._make_rotator_env(td, 0.03, 0.02)
            rot = AntigravityQuotaRotator(data_dir=td)
            rot.log_watcher.poll = lambda now_ts=None: None
            loader = lambda: json.load(open(os.path.join(td, "accounts_hub.json"), encoding="utf-8"))
            with patch.object(server.ENGINE, "sync_from_local_language_server", return_value=False), \
                 patch.object(server.ENGINE, "ensure_fresh_token", return_value=("at_q", False)), \
                 patch.object(rot.switcher, "ensure_fresh_token", return_value=("at_q", False)), \
                 patch.object(rot.switcher, "load_hub_accounts", side_effect=loader), \
                 patch.object(server.ENGINE, "load_accounts", side_effect=loader), \
                 patch.object(rot.switcher, "switch_account", return_value=(True, "ok")) as mock_sw:
                self.assertFalse(rot.check_and_rotate_once())
                self._write_accounts(td, 0.0, 0.0)
                self.assertTrue(rot.check_and_rotate_once())
                mock_sw.assert_called_once_with("demo_ultra_d@gmail.com", force_hot_switch=True, inject_recovery=True)

    def test_ls_sync_uses_cached_refresh_and_security_timeout_10s(self):
        srv = open("hub/server.py", encoding="utf-8").read()
        self.assertIn('{"forceRefresh": false}', srv)
        self.assertNotIn('{"forceRefresh": true}', srv)
        self.assertIn("[LS 假零防抖拦截]", srv)
        sw = open("core/switcher.py", encoding="utf-8").read()
        self.assertIn("timeout=10", sw)

    def test_mac_settings_threshold_integer_percent_conversion(self):
        js = open("hub/dashboard.js", encoding="utf-8").read()
        self.assertIn("Math.round(rawVal * 100)", js)
        self.assertIn("Math.min(50, gRaw) / 100", js)


if __name__ == "__main__":
    unittest.main()
