#!/usr/bin/env python3
"""v5.7.5 regression tests: fleet_sync re-entry deadlock, socket/FD resilience,
rotator exhausted-pool log folding, and macOS unresponsive-hub recovery."""

import logging
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.fleet_sync import FleetSyncGuard
from core.rotator import AntigravityQuotaRotator
from hub.server import HubHTTPRequestHandler, ThreadingHTTPServer
import start_hub


class TestFleetSyncDeadlockFix(unittest.TestCase):
    def test_repeated_start_background_beacon_does_not_deadlock(self):
        """Calling start_background_beacon() while already started (e.g. saving Settings)
        must never self-deadlock on self._lock -> persist_fleet_state()."""
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = os.path.join(tmpdir, "fleet_state.json")
            guard = FleetSyncGuard(
                node_uid="test-node-deadlock",
                preferred_slot="1",
                port=0,
                enable_udp_broadcast=False,
                state_file_path=state_path,
            )
            try:
                ok1 = guard.start_background_beacon(
                    active_email_fn=lambda: "alice@example.com",
                    pool_emails_fn=lambda: ["alice@example.com", "bob@example.com"],
                    bind_host="127.0.0.1",
                )
                self.assertTrue(ok1)

                done = threading.Event()
                errors = []

                def _reenter():
                    try:
                        for _ in range(5):
                            res = guard.start_background_beacon(
                                active_email_fn=lambda: "alice@example.com",
                                pool_emails_fn=lambda: ["alice@example.com", "bob@example.com"],
                                bind_host="127.0.0.1",
                            )
                            assert res is True
                        done.set()
                    except Exception as exc:
                        errors.append(exc)
                        done.set()

                t = threading.Thread(target=_reenter, daemon=True)
                t.start()
                finished = done.wait(timeout=3.0)
                self.assertTrue(finished, "Deadlock detected in FleetSyncGuard.start_background_beacon()")
                self.assertEqual(errors, [])

                # Subsequent lock-acquiring calls must also stay non-blocking
                self.assertTrue(guard.is_running)
                payload = guard.get_self_payload()
                self.assertEqual(payload["node_uid"], "test-node-deadlock")
            finally:
                guard.stop()


class TestServerAndFDResilience(unittest.TestCase):
    def test_http_server_daemon_threads_and_handler_timeout(self):
        self.assertTrue(getattr(ThreadingHTTPServer, "allow_reuse_address", False))
        self.assertTrue(getattr(ThreadingHTTPServer, "daemon_threads", False))
        self.assertGreater(float(getattr(HubHTTPRequestHandler, "timeout", 0) or 0), 0.0)

    def test_raise_nofile_limit_is_safe(self):
        # Must never raise even when called repeatedly
        start_hub._raise_nofile_limit(4096)


class TestRotatorNoStandbyLogFolding(unittest.TestCase):
    def test_no_standby_error_is_rate_limited(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rotator = AntigravityQuotaRotator(check_interval=10, data_dir=tmpdir)
            accounts = {
                "active@example.com": {
                    "tier": "PRO",
                    "has_5h": True,
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0},
                }
            }
            hub_data = {"active_email": "active@example.com", "accounts": accounts}

            with patch.object(rotator, "_load_runtime_settings", return_value=("pro_only", 0.0, "highest-quota")), \
                 patch.object(rotator, "_is_background_usage_polling_enabled", return_value=False), \
                 patch.object(rotator.switcher, "load_hub_accounts", return_value=hub_data), \
                 patch.object(rotator.switcher, "ensure_fresh_token", return_value=("", False)), \
                 patch.object(rotator, "get_manual_lock", return_value=None), \
                 patch.object(rotator.log_watcher, "poll", return_value=None), \
                 self.assertLogs("QuotaRotator", level="WARNING") as cm:
                rotator.last_full_refresh_ts = time.time()
                self.assertFalse(rotator.check_and_rotate_once())
                self.assertFalse(rotator.check_and_rotate_once())
                self.assertFalse(rotator.check_and_rotate_once())

            exhausted_logs = [m for m in cm.output if "全池备用账号均已耗尽" in m]
            self.assertEqual(len(exhausted_logs), 1, f"Expected folded single log, got: {exhausted_logs}")


class TestMacOSSwiftLauncherResilience(unittest.TestCase):
    def test_swift_launcher_has_nofile_and_unresponsive_hub_recovery(self):
        swift_src = (ROOT / "deploy" / "macos" / "AntigravityHub.swift").read_text(encoding="utf-8")
        self.assertIn("SoftResourceLimits", swift_src)
        self.assertIn("NumberOfFiles", swift_src)
        self.assertIn("case unresponsiveHub(pid: Int32)", swift_src)
        self.assertIn("detectPort18088HubPid", swift_src)
        self.assertIn("terminateVerifiedHubPid", swift_src)
        self.assertIn("restartHub", swift_src)


if __name__ == "__main__":
    unittest.main()
