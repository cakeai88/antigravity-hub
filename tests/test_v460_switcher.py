#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Antigravity v4.6.0 切号加固与设备隔离单元测试"""

import base64
import json
import os
import shutil
import sqlite3
import tempfile
import time
import unittest
import urllib.parse
from unittest.mock import MagicMock, patch

from core.switch_hardening import (
    build_macos_keychain_stdin_command,
    cleanup_stale_session_scope_caches,
    ensure_account_device_profile,
    sync_device_profile_to_storage,
    sync_state_vscdb_onboarding,
    wait_for_new_language_server_pid,
)
from core.switcher import AntigravityPhysicalManager


class TestV460SwitchHardening(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="agy_v460_sw_")

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _create_vscdb(self, path: str, initial_items=None):
        conn = sqlite3.connect(path)
        cur = conn.cursor()
        cur.execute("CREATE TABLE ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB)")
        for k, v in (initial_items or {}).items():
            cur.execute("INSERT INTO ItemTable (key, value) VALUES (?, ?)", (k, v))
        conn.commit()
        conn.close()

    def _read_vscdb(self, path: str):
        conn = sqlite3.connect(path)
        cur = conn.cursor()
        rows = dict(cur.execute("SELECT key, value FROM ItemTable").fetchall())
        conn.close()
        return rows

    def test_vscdb_onboarding_and_stale_key_removal(self):
        vscdb_path = os.path.join(self.tmp_dir, "state.vscdb")
        self._create_vscdb(
            vscdb_path,
            {
                "jetskiStateSync.agentManagerInitState": "stale_init_blob",
                "unrelated.key": "keep_me",
            },
        )

        ok = sync_state_vscdb_onboarding(
            "pro@example.com",
            vscdb_path=vscdb_path,
            service_machine_id="dev-uuid-001",
        )
        self.assertTrue(ok)

        rows = self._read_vscdb(vscdb_path)
        self.assertEqual(rows["agy.onboarding.lastLoginUsername"], "pro@example.com")
        self.assertEqual(rows["agy.onboarding.lastLoginIsGcpTos"], "false")
        self.assertEqual(rows["jetski.onboarding.lastLoginUsername"], "pro@example.com")
        self.assertEqual(rows["jetski.onboarding.lastLoginIsGcpTos"], "false")
        self.assertEqual(rows["antigravityOnboarding"], "true")
        self.assertEqual(rows["antigravityChangelog/lastVersion"], "9.9.9")
        self.assertEqual(rows["storage.serviceMachineId"], "dev-uuid-001")
        self.assertEqual(rows["unrelated.key"], "keep_me")
        self.assertNotIn("jetskiStateSync.agentManagerInitState", rows)

        missing_ok = sync_state_vscdb_onboarding(
            "pro@example.com",
            vscdb_path=os.path.join(self.tmp_dir, "nonexistent", "state.vscdb"),
        )
        self.assertFalse(missing_ok)

    def test_device_profile_generation_preserves_installation_id(self):
        acc = {"email": "a@example.com", "installation_id": "keep-existing-inst-id-1234567890"}
        prof1 = ensure_account_device_profile(acc)
        self.assertEqual(acc["installation_id"], "keep-existing-inst-id-1234567890")
        self.assertEqual(len(prof1["machineId"]), 64)
        self.assertEqual(len(prof1["macMachineId"]), 64)
        self.assertEqual(len(prof1["devDeviceId"]), 36)
        self.assertTrue(prof1["sqmId"].startswith("{") and prof1["sqmId"].endswith("}"))

        prof2 = ensure_account_device_profile(acc)
        self.assertEqual(prof1, prof2)

    def test_sync_device_profile_to_storage_backup_and_missing_dir(self):
        missing_storage = os.path.join(self.tmp_dir, "missing_dir", "storage.json")
        prof = ensure_account_device_profile({"email": "b@example.com"})
        self.assertFalse(sync_device_profile_to_storage(prof, storage_path=missing_storage))
        self.assertFalse(os.path.exists(os.path.dirname(missing_storage)))

        gs_dir = os.path.join(self.tmp_dir, "globalStorage")
        os.makedirs(gs_dir, exist_ok=True)
        storage_path = os.path.join(gs_dir, "storage.json")
        vscdb_path = os.path.join(gs_dir, "state.vscdb")

        with open(storage_path, "w", encoding="utf-8") as f:
            json.dump({"theme": "dark", "telemetry.machineId": "old-mid"}, f)
        self._create_vscdb(vscdb_path, {"storage.serviceMachineId": "old-smid"})

        self.assertTrue(sync_device_profile_to_storage(prof, storage_path=storage_path))
        bak_path = f"{storage_path}.bak"
        self.assertTrue(os.path.isfile(bak_path))
        with open(bak_path, "r", encoding="utf-8") as f:
            bak_data = json.load(f)
        self.assertEqual(bak_data["telemetry.machineId"], "old-mid")

        with open(storage_path, "r", encoding="utf-8") as f:
            new_data = json.load(f)
        self.assertEqual(new_data["theme"], "dark")
        self.assertEqual(new_data["telemetry.machineId"], prof["machineId"])
        self.assertEqual(new_data["telemetry.macMachineId"], prof["macMachineId"])
        self.assertEqual(new_data["telemetry.devDeviceId"], prof["devDeviceId"])
        self.assertEqual(new_data["telemetry.sqmId"], prof["sqmId"])
        self.assertEqual(new_data["storage.serviceMachineId"], prof["devDeviceId"])
        self.assertEqual(new_data["telemetry"]["machineId"], prof["machineId"])
        self.assertEqual(new_data["telemetry"]["macMachineId"], prof["macMachineId"])
        self.assertEqual(new_data["telemetry"]["devDeviceId"], prof["devDeviceId"])
        self.assertEqual(new_data["telemetry"]["sqmId"], prof["sqmId"])

        rows = self._read_vscdb(vscdb_path)
        self.assertEqual(rows["storage.serviceMachineId"], prof["devDeviceId"])

        prof2 = ensure_account_device_profile({"email": "c@example.com"})
        self.assertTrue(sync_device_profile_to_storage(prof2, storage_path=storage_path))
        with open(bak_path, "r", encoding="utf-8") as f:
            bak_after = json.load(f)
        self.assertEqual(bak_after["telemetry.machineId"], "old-mid")

    def test_stale_scope_cache_cleanup_and_pid_polling(self):
        c1 = os.path.join(self.tmp_dir, "oauth_scope_cache.json")
        c2 = os.path.join(self.tmp_dir, "missing_scope_cache.json")
        with open(c1, "w", encoding="utf-8") as f:
            f.write("{}")

        removed = cleanup_stale_session_scope_caches([c1, c2])
        self.assertEqual(removed, [c1])
        self.assertFalse(os.path.exists(c1))

        probes = iter([{"101", "102"}, {"101", "205"}])
        new_pid = wait_for_new_language_server_pid(
            {"101", "102"},
            timeout_sec=1.0,
            poll_interval_sec=0.05,
            pid_probe=lambda: next(probes),
        )
        self.assertEqual(new_pid, "205")

        timed_out = wait_for_new_language_server_pid(
            {"101"},
            timeout_sec=0.05,
            poll_interval_sec=0.05,
            pid_probe=lambda: {"101"},
        )
        self.assertIsNone(timed_out)

    def test_execute_hot_switch_100ms_delay_and_bounded_poll(self):
        mgr = AntigravityPhysicalManager(data_dir=self.tmp_dir)
        sleep_calls = []
        sub_calls = []

        def fake_sub_run(cmd, **kwargs):
            sub_calls.append(cmd)
            m = MagicMock()
            m.returncode = 0
            m.stdout = ""
            m.stderr = ""
            return m

        with patch("core.switcher.cleanup_stale_session_scope_caches") as mock_clean, \
             patch("core.switcher.probe_language_server_pids", return_value={"301"}), \
             patch("core.switcher.wait_for_new_language_server_pid", return_value="402") as mock_wait, \
             patch("core.switcher.subprocess.run", side_effect=fake_sub_run), \
             patch("core.switcher.time.sleep", side_effect=lambda s: sleep_calls.append(s)), \
             patch.object(mgr, "write_to_linux_secret", return_value=True), \
             patch.object(mgr, "write_to_macos_keychain", return_value=True), \
             patch.object(mgr, "sync_local_credentials") as mock_sync, \
             patch.object(mgr, "_wait_for_language_server_ready", return_value=True) as mock_ready:
            ok = mgr.execute_hot_switch(
                timeout_sec=3.0,
                force=True,
                target_account={
                    "email": "hot@example.com",
                    "access_token": "at_hot",
                    "refresh_token": "rt_hot",
                    "expiry_timestamp": 1999999999,
                    "installation_id": "inst-1234",
                    "device_profile": {"machineId": "m1", "macMachineId": "m2", "devDeviceId": "d1", "sqmId": "{S1}"},
                },
            )

        self.assertTrue(ok)
        mock_clean.assert_called_once()
        self.assertIn(["kill", "-TERM", "301"], sub_calls)
        self.assertIn(0.1, sleep_calls)
        self.assertNotIn(2.0, sleep_calls)
        mock_wait.assert_called_once()
        self.assertEqual(mock_wait.call_args[0][0], {"301"})
        mock_sync.assert_called_once()
        self.assertEqual(mock_sync.call_args.kwargs["device_profile"]["devDeviceId"], "d1")
        mock_ready.assert_called_once_with("402", target_email="hot@example.com")

    def test_macos_keychain_uses_stdin_pipe_no_secret_in_argv(self):
        mgr = AntigravityPhysicalManager(data_dir=self.tmp_dir)
        captured = {}

        def fake_run(cmd, **kwargs):
            captured["cmd"] = cmd
            captured["input"] = kwargs.get("input", "")
            m = MagicMock()
            m.returncode = 0
            m.stderr = ""
            return m

        with patch("core.switcher.KeychainFileLock"), \
             patch.object(mgr, "read_system_credential", return_value={"writer_id": "wid-keep-99"}), \
             patch("core.switcher.subprocess.run", side_effect=fake_run):
            ok = mgr.write_to_macos_keychain(
                "secret_at_token_xyz",
                "secret_rt_token_abc",
                expiry_str="2026-12-03T00:00:00+08:00",
                email="cakeid66@gmail.com",
            )

        self.assertTrue(ok)
        self.assertEqual(captured["cmd"], ["security", "-i"])
        argv_joined = " ".join(captured["cmd"])
        self.assertNotIn("secret_at_token_xyz", argv_joined)
        self.assertNotIn("secret_rt_token_abc", argv_joined)
        self.assertNotIn("go-keyring-base64:", argv_joined)
        self.assertIn("add-generic-password -U -s \"gemini\" -a \"antigravity\" -w \"go-keyring-base64:", captured["input"])

        b64_part = captured["input"].split("go-keyring-base64:", 1)[1].rstrip('"\n')
        decoded = json.loads(base64.b64decode(b64_part).decode("utf-8"))
        self.assertEqual(decoded["token"]["access_token"], "secret_at_token_xyz")
        self.assertEqual(decoded["token"]["refresh_token"], "secret_rt_token_abc")
        self.assertEqual(decoded["token"]["expires_in"], 3599)
        self.assertEqual(decoded["auth_method"], "consumer")
        self.assertEqual(decoded["id_token_email"], "cakeid66@gmail.com")
        self.assertEqual(decoded["id_token"], "")
        self.assertEqual(decoded["writer_id"], "wid-keep-99")

        with self.assertRaises(ValueError):
            build_macos_keychain_stdin_command("bad\nline")


class TestV461UnblockAndStaleCacheGuard(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="agy_v461_unblock_")
        self.hub_dir = os.path.join(self.tmp_dir, "data")
        self.tools_acc_dir = os.path.join(self.tmp_dir, "tools_accounts")
        os.makedirs(self.hub_dir, exist_ok=True)
        os.makedirs(self.tools_acc_dir, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_probe_and_watch_unblock_refreshes_expired_token_and_recovers(self):
        import hub.server as hs

        acc_id = "01fe17be-8835-4726-b55d-24520cc25649"
        hub_file = os.path.join(self.hub_dir, "accounts_hub.json")
        old_url = "https://accounts.google.com/v3/signin/continue?plt=OLD_PLT&authuser"
        new_url = "https://accounts.google.com/v3/signin/continue?plt=FRESH_PLT&authuser"
        with open(hub_file, "w", encoding="utf-8") as f:
            json.dump({
                "active_email": "dunova888@gmail.com",
                "accounts": {
                    "dunova8888@gmail.com": {
                        "id": acc_id,
                        "email": "dunova8888@gmail.com",
                        "access_token": "expired_at",
                        "refresh_token": "1//valid_rt",
                        "expiry_timestamp": 1000,
                        "validation_blocked": True,
                        "validation_blocked_reason": "VALIDATION_REQUIRED",
                        "validation_url": old_url,
                        "validation_cooldown_until": 0,
                    }
                },
            }, f)

        tools_file = os.path.join(self.tools_acc_dir, f"{acc_id}.json")
        with open(tools_file, "w", encoding="utf-8") as f:
            json.dump({"id": acc_id, "email": "dunova8888@gmail.com", "validation_blocked": False}, f)
        os.utime(tools_file, (time.time() - 600, time.time() - 600))

        with patch.object(hs, "ACCOUNTS_HUB_FILE", hub_file), \
             patch.object(hs, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_acc_dir), \
             patch.object(hs, "HUB_DIR", self.hub_dir):
            eng = hs.HubEngine()
            # 1. load_accounts must NOT let older tools file clear validation_blocked
            loaded = eng.load_accounts()
            self.assertTrue(loaded["accounts"]["dunova8888@gmail.com"]["validation_blocked"])

            # 2. probe_and_prepare_unblock must refresh token BEFORE fetch_live_quota and update fresh validation_url
            seen_tokens = []
            def fake_refresh(acc_obj, force=False):
                acc_obj["access_token"] = "fresh_at"
                acc_obj["expires_at"] = int(time.time()) + 3600
                acc_obj["expiry_timestamp"] = int(time.time()) + 3600
                return "fresh_at", True

            def fake_quota_blocked(token, **kwargs):
                seen_tokens.append(token)
                return {}, {}, new_url

            with patch.object(eng, "ensure_fresh_token", side_effect=fake_refresh), \
                 patch.object(eng, "fetch_live_quota", side_effect=fake_quota_blocked):
                prep = eng.probe_and_prepare_unblock("dunova8888@gmail.com")

            self.assertTrue(prep["found"])
            self.assertFalse(prep["unblocked"])
            self.assertEqual(seen_tokens, ["fresh_at"])
            self.assertIn("FRESH_PLT", urllib.parse.unquote(prep["smart_url"]))
            self.assertIn("authuser=dunova8888%40gmail.com", urllib.parse.unquote(prep["smart_url"]))

            # 3. watch_unblock_recovery must refresh/use non-expired token and clear validation_blocked on recovery
            watch_tokens = []
            def fake_quota_recover(token, **kwargs):
                watch_tokens.append(token)
                return {"gemini-5h": 1.0}, {}, None

            with patch.object(eng, "ensure_fresh_token", side_effect=fake_refresh), \
                 patch.object(eng, "fetch_live_quota", side_effect=fake_quota_recover):
                eng.watch_unblock_recovery("dunova8888@gmail.com", acc_id, max_attempts=2, poll_interval=0.0)

            self.assertEqual(watch_tokens, ["fresh_at"])
            after = eng.load_accounts()["accounts"]["dunova8888@gmail.com"]
            self.assertFalse(after["validation_blocked"])
            self.assertIsNone(after["validation_url"])


if __name__ == "__main__":
    unittest.main()
