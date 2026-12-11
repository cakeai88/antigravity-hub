"""v5.8.5 regression tests for Claude (opus_55) auto-rotation reliability.

Covers:
1. Generic 429 log lines without explicit bucket keywords emit bucket_explicit=False
   and route to the active rotation primary bucket (claude in opus_55 mode) instead
   of being falsely blocked by healthy Gemini quota.
2. Real Claude 5H exhaustion accompanied by a simultaneous weekly quota drop
   (e.g. 5h 100% -> 0% with weekly 100% -> 50%) bypasses cliff-zero debounce and
   rotates immediately, while a true weekly-unchanged 5H zero glitch is still debounced.
"""

import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch

from core.rotator import AntigravityQuotaRotator, PassiveLog429Watcher
import hub.server as server


class TestV585ClaudeRotation(unittest.TestCase):
    def _setup_opus55_env(self, tmpdir: str, active_c5: float, active_cw: float):
        os.makedirs(os.path.join(tmpdir, "data"), exist_ok=True)
        with open(os.path.join(tmpdir, "auto_rotation_config.json"), "w", encoding="utf-8") as f:
            json.dump({"mode": "opus_55", "enabled": True, "policy": "opus_55"}, f)
        with open(os.path.join(tmpdir, "data", "hub_settings.json"), "w", encoding="utf-8") as f:
            json.dump(
                {
                    "rotation_strategy": "drain-first",
                    "gemini_threshold": 0.0,
                    "claude_threshold": 0.0,
                    "background_usage_polling": False,
                },
                f,
            )
        self._write_accounts(tmpdir, active_c5, active_cw)

    def _write_accounts(self, tmpdir: str, active_c5: float, active_cw: float):
        now_ts = int(time.time())
        doc = {
            "active_email": "pro_alpha@example.com",
            "accounts_order": ["pro_alpha@example.com", "pro_beta@example.com"],
            "accounts": {
                "pro_alpha@example.com": {
                    "email": "pro_alpha@example.com",
                    "tier": "PAID_PRO",
                    "is_pro": True,
                    "paid_tier_id": "g1-pro-tier",
                    "has_5h": True,
                    "claude_version": "5.5",
                    "claude_models": ["claude-opus-5-5-high"],
                    "access_token": "at_alpha",
                    "refresh_token": "rt_alpha",
                    "last_refreshed_ts": now_ts,
                    "last_quota_source": "local_ls",
                    "gemini": {"quota_5h": 0.85, "quota_weekly": 0.75},
                    "claude": {"quota_5h": active_c5, "quota_weekly": active_cw},
                },
                "pro_beta@example.com": {
                    "email": "pro_beta@example.com",
                    "tier": "PAID_PRO",
                    "is_pro": True,
                    "paid_tier_id": "g1-pro-tier",
                    "has_5h": True,
                    "claude_version": "5.5",
                    "claude_models": ["claude-opus-5-5-high"],
                    "access_token": "at_beta",
                    "refresh_token": "rt_beta",
                    "last_refreshed_ts": now_ts,
                    "last_quota_source": "local_ls",
                    "gemini": {"quota_5h": 0.90, "quota_weekly": 0.90},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 0.80},
                },
            },
        }
        for path in (
            os.path.join(tmpdir, "accounts_hub.json"),
            os.path.join(tmpdir, "data", "accounts_hub.json"),
        ):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(doc, f)

    def test_passive_log_watcher_marks_generic_429_as_non_explicit_bucket(self):
        with tempfile.TemporaryDirectory() as td:
            log_path = os.path.join(td, "language_server.log")
            with open(log_path, "w", encoding="utf-8") as f:
                f.write("init\n")
            watcher = PassiveLog429Watcher(log_path=log_path, debounce_sec=0.0)
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(
                    "E1211 14:18:17.238414 1202 errorreport.go:282] generating and executing: "
                    "transport error (ResourceExhausted, HTTP 429) quotaResetDelay: 6599s\n"
                )
            ev = watcher.poll(now_ts=1000.0)
            self.assertIsNotNone(ev)
            self.assertFalse(ev["bucket_explicit"])
            self.assertTrue(ev["quota_confirmed"])
            self.assertEqual(ev["reset_sec"], 6599)

            with open(log_path, "a", encoding="utf-8") as f:
                f.write(
                    "E1211 14:19:17.238414 1202 errorreport.go:282] claude opus "
                    "transport error (ResourceExhausted, HTTP 429) quotaResetDelay: 3600s\n"
                )
            ev2 = watcher.poll(now_ts=1010.0)
            self.assertIsNotNone(ev2)
            self.assertEqual(ev2["bucket"], "claude")
            self.assertTrue(ev2["bucket_explicit"])

    def test_ambiguous_429_in_opus55_mode_routes_to_claude_and_rotates(self):
        with tempfile.TemporaryDirectory() as td:
            self._setup_opus55_env(td, active_c5=0.0, active_cw=0.50)
            eng = server.HubEngine()
            acc_path = os.path.join(td, "data", "accounts_hub.json")
            loader = lambda: json.load(open(acc_path, encoding="utf-8"))
            saved = []
            saver = lambda d: (saved.append(d), json.dump(d, open(acc_path, "w", encoding="utf-8")))

            with patch.object(server, "BASE_DATA_DIR", td), \
                 patch.object(eng, "load_accounts", side_effect=loader), \
                 patch.object(eng, "save_accounts", side_effect=saver), \
                 patch.object(eng, "sync_from_local_language_server", return_value=True), \
                 patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "switched")) as mock_sw:
                res = eng.rotate_on_429(
                    exhausted_email="pro_alpha@example.com",
                    bucket="gemini",
                    reset_sec=6599,
                    quota_confirmed=True,
                    raw_line="errorreport.go:282] generating and executing: transport",
                    bucket_explicit=False,
                )
            self.assertTrue(res.get("ok"), f"Expected rotation in opus_55 mode, got: {res}")
            self.assertTrue(res.get("rotated"))
            self.assertEqual(res.get("to"), "pro_beta@example.com")
            mock_sw.assert_called_once()

    def test_opus55_cliff_drop_with_weekly_consumption_rotates_immediately(self):
        with tempfile.TemporaryDirectory() as td:
            self._setup_opus55_env(td, active_c5=1.0, active_cw=1.0)
            rot = AntigravityQuotaRotator(data_dir=td)
            rot.log_watcher.poll = lambda now_ts=None: None
            acc_path = os.path.join(td, "accounts_hub.json")
            loader = lambda: json.load(open(acc_path, encoding="utf-8"))
            with patch.object(server.ENGINE, "sync_from_local_language_server", return_value=False), \
                 patch.object(server.ENGINE, "ensure_fresh_token", return_value=("at_alpha", False)), \
                 patch.object(rot.switcher, "ensure_fresh_token", return_value=("at_alpha", False)), \
                 patch.object(rot.switcher, "load_hub_accounts", side_effect=loader), \
                 patch.object(server.ENGINE, "load_accounts", side_effect=loader), \
                 patch.object(rot.switcher, "switch_account", return_value=(True, "ok")) as mock_sw:
                # Baseline observation: 5h=100%, weekly=100%
                self.assertFalse(rot.check_and_rotate_once())
                # Real Claude 5H exhaustion with weekly consumption: 5h=0%, weekly=50%
                self._write_accounts(td, active_c5=0.0, active_cw=0.50)
                self.assertTrue(rot.check_and_rotate_once())
                mock_sw.assert_called_once_with(
                    "pro_beta@example.com", force_hot_switch=True, inject_recovery=True
                )

    def test_5h_cliff_zero_without_weekly_change_still_debounces_once(self):
        with tempfile.TemporaryDirectory() as td:
            self._setup_opus55_env(td, active_c5=1.0, active_cw=1.0)
            rot = AntigravityQuotaRotator(data_dir=td)
            rot.log_watcher.poll = lambda now_ts=None: None
            acc_path = os.path.join(td, "accounts_hub.json")
            loader = lambda: json.load(open(acc_path, encoding="utf-8"))
            with patch.object(server.ENGINE, "sync_from_local_language_server", return_value=False), \
                 patch.object(server.ENGINE, "ensure_fresh_token", return_value=("at_alpha", False)), \
                 patch.object(rot.switcher, "ensure_fresh_token", return_value=("at_alpha", False)), \
                 patch.object(rot.switcher, "load_hub_accounts", side_effect=loader), \
                 patch.object(server.ENGINE, "load_accounts", side_effect=loader), \
                 patch.object(rot.switcher, "switch_account", return_value=(True, "ok")) as mock_sw:
                self.assertFalse(rot.check_and_rotate_once())
                # Suspicious 5h=0% while weekly stays flat at 100%: debounce 1 tick, then switch on tick 2
                self._write_accounts(td, active_c5=0.0, active_cw=1.0)
                self.assertFalse(rot.check_and_rotate_once())
                mock_sw.assert_not_called()
                self.assertTrue(rot.check_and_rotate_once())
                mock_sw.assert_called_once_with(
                    "pro_beta@example.com", force_hot_switch=True, inject_recovery=True
                )

    def test_deleted_account_tombstone_blocks_stale_snapshot_resurrection(self):
        with tempfile.TemporaryDirectory() as td:
            self._setup_opus55_env(td, active_c5=1.0, active_cw=1.0)
            eng = server.HubEngine()
            hub_file = os.path.join(td, "data", "accounts_hub.json")
            stale_snapshot = json.load(open(hub_file, encoding="utf-8"))
            self.assertIn("pro_beta@example.com", stale_snapshot["accounts"])

            with patch.object(server, "BASE_DATA_DIR", td), \
                 patch.object(server, "ACCOUNTS_HUB_FILE", hub_file), \
                 patch.object(eng, "sync_external_pools"):
                eng.mark_accounts_deleted(["pro_beta@example.com"])
                # Stale background thread attempts to save snapshot still containing deleted account
                eng.save_accounts(stale_snapshot)
                saved_doc = json.load(open(hub_file, encoding="utf-8"))
                self.assertNotIn("pro_beta@example.com", saved_doc["accounts"])
                self.assertNotIn("pro_beta@example.com", saved_doc.get("accounts_order", []))

                # Re-importing explicitly clears tombstone and allows saving again
                eng.clear_deleted_tombstones(["pro_beta@example.com"])
                stale_snapshot["accounts"]["pro_beta@example.com"] = {
                    "email": "pro_beta@example.com",
                    "tier": "PAID_PRO",
                    "is_pro": True,
                }
                eng.save_accounts(stale_snapshot)
                reimported = json.load(open(hub_file, encoding="utf-8"))
                self.assertIn("pro_beta@example.com", reimported["accounts"])


if __name__ == "__main__":
    unittest.main()
