#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_switch_performance.py
Regression & latency-budget tests for the 100x account-switch optimization:
1. O(active) pruning in recovery.scan_active_sessions (no 650MB full brain scan);
2. Sub-50ms non-blocking split-phase POST /api/switch (JSON fast-path + HTML compat);
3. Latest-wins coalescing queue under rapid clicks (prevents Electron MAX_RESTARTS);
4. Zero-network JWT sub extraction & cached keychain writer_id;
5. Zero-subprocess os.kill(pid, 0) PID exit polling;
6. Non-blocking fleet_sync.finish_claim peer broadcast.
"""

import base64
import json
import os
import socket
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import hub.server as hub_server
from core.fleet_sync import FleetSyncGuard
from core.recovery import AntigravitySessionRecoveryManager
from core.switch_hardening import wait_for_pids_exit
from core.switcher import AntigravityPhysicalManager, _extract_sub_from_id_token


def _make_jwt(payload: dict) -> str:
    hdr = base64.urlsafe_b64encode(b'{"alg":"RS256"}').decode("ascii").rstrip("=")
    body = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii").rstrip("=")
    return f"{hdr}.{body}.sig"


class TestSwitchPerformanceOptimizations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.data_dir = os.path.join(self.root, "data")
        self.tools_dir = os.path.join(self.root, "tools_accounts")
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.tools_dir, exist_ok=True)
        self._orig_hub_dir = os.environ.get("ANTIGRAVITY_HUB_DIR")
        os.environ["ANTIGRAVITY_HUB_DIR"] = self.root

    def tearDown(self):
        if self._orig_hub_dir is None:
            os.environ.pop("ANTIGRAVITY_HUB_DIR", None)
        else:
            os.environ["ANTIGRAVITY_HUB_DIR"] = self._orig_hub_dir
        self.tmp.cleanup()

    @staticmethod
    def _wait_physical_switch_workers(eng, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        while getattr(eng, "_switch_worker_running", False) and time.monotonic() < deadline:
            time.sleep(0.01)
        for th in list(threading.enumerate()):
            if th.name == "hub-physical-switch" and th.is_alive():
                remaining = max(0.0, deadline - time.monotonic())
                th.join(timeout=remaining)

    def test_scan_active_sessions_prunes_hundreds_of_idle_dirs_in_milliseconds(self):
        brain_dir = os.path.join(self.root, "brain")
        snap_path = os.path.join(self.data_dir, "snap.json")
        os.makedirs(brain_dir, exist_ok=True)

        # Create 300 heavy idle directories + 1 genuinely running session
        pad = "x" * 4096
        for i in range(300):
            sid = f"idle-{i:04d}-aaaa-bbbb-ccccddddeeee"
            tpath = os.path.join(brain_dir, sid, ".system_generated", "logs", "transcript.jsonl")
            os.makedirs(os.path.dirname(tpath), exist_ok=True)
            with open(tpath, "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": pad}) + "\n")
                f.write(json.dumps({"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": [], "content": "done"}) + "\n")

        run_sid = "run-0001-aaaa-bbbb-ccccddddeeee"
        run_tpath = os.path.join(brain_dir, run_sid, ".system_generated", "logs", "transcript.jsonl")
        os.makedirs(os.path.dirname(run_tpath), exist_ok=True)
        with open(run_tpath, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "optimize speed"}) + "\n")
            f.write(json.dumps({"type": "GENERIC", "content": "working"}) + "\n")
            f.write(json.dumps({"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": [{"name": "run_command", "args": {}}]}) + "\n")

        live_trajs = {
            f"idle-{i:04d}-aaaa-bbbb-ccccddddeeee": {
                "status": "CASCADE_RUN_STATUS_IDLE",
                "latestExecutorTerminationReason": "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
                "trajectoryMetadata": {"nestingDepth": 0},
            }
            for i in range(300)
        }
        live_trajs[run_sid] = {
            "status": "CASCADE_RUN_STATUS_RUNNING",
            "latestExecutorTerminationReason": "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
            "trajectoryMetadata": {"nestingDepth": 0, "rootConversationId": run_sid},
        }

        mgr = AntigravitySessionRecoveryManager(brain_dir=brain_dir, snapshot_path=snap_path)
        t0 = time.perf_counter()
        sessions = mgr.scan_active_sessions(live_trajectories=live_trajs)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertEqual([s["session_id"] for s in sessions], [run_sid])
        self.assertLess(elapsed_ms, 80.0, f"scan_active_sessions took too long: {elapsed_ms:.1f}ms")

    def test_async_switch_fast_commit_and_rapid_click_coalescing(self):
        acc_file = os.path.join(self.data_dir, "accounts_hub.json")
        lock_file = os.path.join(self.root, "manual_override_lock.json")
        now = int(time.time())
        init_data = {
            "active_email": "a@example.com",
            "accounts": {
                em: {
                    "id": f"id-{idx}",
                    "email": em,
                    "tier": "PAID_PRO",
                    "has_5h": True,
                    "refresh_token": f"rt_{idx}",
                    "access_token": f"at_{idx}",
                    "expiry_timestamp": now + 3600,
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
                }
                for idx, em in enumerate(("a@example.com", "b@example.com", "c@example.com", "d@example.com"), start=1)
            },
        }
        with open(acc_file, "w", encoding="utf-8") as f:
            json.dump(init_data, f)

        executed = []
        first_started = threading.Event()
        release_first = threading.Event()
        all_done = threading.Event()

        def fake_perform_real_switch(self_mgr, target_email, **kwargs):
            cancel_check = kwargs.get("cancel_check")
            executed.append(target_email)
            if target_email == "b@example.com":
                first_started.set()
                release_first.wait(timeout=2.0)
                if cancel_check and cancel_check():
                    return False
            if target_email == "d@example.com":
                all_done.set()
            return True

        with patch.object(hub_server, "BASE_DATA_DIR", self.root), \
             patch.object(hub_server, "HUB_DIR", self.data_dir), \
             patch.object(hub_server, "ACCOUNTS_HUB_FILE", acc_file), \
             patch.object(hub_server, "ANTIGRAVITY_TOOLS_DIR", self.root), \
             patch.object(hub_server, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_dir), \
             patch.object(hub_server, "MANUAL_OVERRIDE_LOCK_PATH", lock_file), \
             patch("core.switcher.AntigravityPhysicalManager.perform_real_switch", new=fake_perform_real_switch):
            eng = hub_server.HubEngine()
            t0 = time.perf_counter()
            ok1, _ = eng.switch_account("b@example.com", async_physical=True)
            t1 = time.perf_counter()
            self.assertTrue(ok1)
            self.assertLess((t1 - t0) * 1000.0, 200.0)

            self.assertTrue(first_started.wait(timeout=1.0))
            # Rapid clicks c -> d while b is still in flight; c must be coalesced away
            ok2, _ = eng.switch_account("c@example.com", async_physical=True)
            ok3, _ = eng.switch_account("d@example.com", async_physical=True)
            self.assertTrue(ok2 and ok3)
            release_first.set()

            self.assertTrue(all_done.wait(timeout=2.0))
            self._wait_physical_switch_workers(eng)
            saved = eng.load_accounts()
            self.assertEqual(saved["active_email"], "d@example.com")
            self.assertEqual(saved["last_switch_to"], "d@example.com")
            self.assertNotIn("c@example.com", executed, "Superseded middle click should be coalesced away")
            self.assertEqual(executed[-1], "d@example.com")

    def test_api_switch_json_fast_path_and_html_compat(self):
        acc_file = os.path.join(self.data_dir, "accounts_hub.json")
        lock_file = os.path.join(self.root, "manual_override_lock.json")
        now = int(time.time())
        with open(acc_file, "w", encoding="utf-8") as f:
            json.dump({
                "active_email": "one@example.com",
                "accounts": {
                    "one@example.com": {"id": "1", "email": "one@example.com", "tier": "PAID_PRO", "has_5h": True, "refresh_token": "rt1", "access_token": "at1", "expiry_timestamp": now + 3600, "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0}},
                    "two@example.com": {"id": "2", "email": "two@example.com", "tier": "PAID_PRO", "has_5h": True, "refresh_token": "rt2", "access_token": "at2", "expiry_timestamp": now + 3600, "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0}},
                },
            }, f)

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        with patch.object(hub_server, "BASE_DATA_DIR", self.root), \
             patch.object(hub_server, "HUB_DIR", self.data_dir), \
             patch.object(hub_server, "ACCOUNTS_HUB_FILE", acc_file), \
             patch.object(hub_server, "ANTIGRAVITY_TOOLS_DIR", self.root), \
             patch.object(hub_server, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_dir), \
             patch.object(hub_server, "MANUAL_OVERRIDE_LOCK_PATH", lock_file), \
             patch("core.switcher.AntigravityPhysicalManager.perform_real_switch", return_value=True):
            eng = hub_server.HubEngine()
            with patch.object(hub_server, "ENGINE", eng):
                srv = ThreadingHTTPServer(("127.0.0.1", port), hub_server.HubHTTPRequestHandler)
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    # 1. JSON fast path (Qt6 + modern Web UI)
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/switch",
                        data=b"email=two%40example.com",
                        headers={
                            "Content-Type": "application/x-www-form-urlencoded",
                            "Accept": "application/json",
                            "Origin": f"http://127.0.0.1:{port}",
                        },
                        method="POST",
                    )
                    t0 = time.perf_counter()
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                        ctype = resp.headers.get("Content-Type", "")
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    self.assertIn("application/json", ctype)
                    self.assertTrue(body["ok"])
                    self.assertEqual(body["active_email"], "two@example.com")
                    self.assertLess(elapsed_ms, 200.0)

                    # 2. Legacy HTML path (HTMX compat)
                    req_html = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/switch",
                        data=b"email=one%40example.com",
                        headers={
                            "Content-Type": "application/x-www-form-urlencoded",
                            "Origin": f"http://127.0.0.1:{port}",
                        },
                        method="POST",
                    )
                    with urllib.request.urlopen(req_html, timeout=3) as resp2:
                        html = resp2.read().decode("utf-8")
                    self.assertIn("btn-in-use", html)
                    self.assertIn('data-email="one@example.com"', html)
                finally:
                    srv.shutdown()
                    srv.server_close()
                    self._wait_physical_switch_workers(eng)

    def test_jwt_sub_extraction_and_cached_writer_id(self):
        jwt_tok = _make_jwt({"sub": "109876543210987654321", "email": "x@example.com"})
        self.assertEqual(_extract_sub_from_id_token(jwt_tok), "109876543210987654321")
        self.assertEqual(_extract_sub_from_id_token("not-a-jwt"), "")

        mgr = AntigravityPhysicalManager(data_dir=self.root)
        with patch.object(mgr, "read_system_credential", return_value={"writer_id": "cached-wid-77"}) as mock_read:
            p1 = mgr._build_keyring_payload("at1", "rt1", email="a@example.com")
            p2 = mgr._build_keyring_payload("at2", "rt2", email="b@example.com")
        self.assertEqual(p1["writer_id"], "cached-wid-77")
        self.assertEqual(p2["writer_id"], "cached-wid-77")
        self.assertEqual(mock_read.call_count, 1, "writer_id should be cached after first read")

    def test_wait_for_pids_exit_uses_os_kill_without_pgrep(self):
        with patch("core.switch_hardening.subprocess.run", side_effect=AssertionError("must not fork pgrep")), \
             patch("core.switch_hardening._pid_is_alive", side_effect=[True, False]):
            ok = wait_for_pids_exit({"999999"}, timeout_sec=0.5, poll_interval_sec=0.01, max_checks=5)
        self.assertTrue(ok)

    def test_fleet_finish_claim_async_does_not_block_on_slow_peers(self):
        guard = FleetSyncGuard(base_dir=self.root)
        guard._enabled = True
        with patch.object(guard, "persist_fleet_state"), \
             patch.object(guard, "push_heartbeat_to_peers", side_effect=lambda **kw: time.sleep(0.8)), \
             patch.object(guard, "_send_udp_announce"):
            t0 = time.perf_counter()
            guard.finish_claim("fast@example.com", async_broadcast=True)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertLess(elapsed_ms, 100.0)


if __name__ == "__main__":
    unittest.main()
