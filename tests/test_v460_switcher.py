#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Antigravity v4.6.0 切号加固与设备隔离单元测试"""

import base64
import json
import os
import shutil
import sqlite3
import sys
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
        mock_ready.assert_called_once_with("402", target_email="hot@example.com", killed_pids={"301"})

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
                email="demo_pro_c@gmail.com",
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
        self.assertEqual(decoded["id_token_email"], "demo_pro_c@gmail.com")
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
                "active_email": "demo_user_c@gmail.com",
                "accounts": {
                    "demo_user_d@gmail.com": {
                        "id": acc_id,
                        "email": "demo_user_d@gmail.com",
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
            json.dump({"id": acc_id, "email": "demo_user_d@gmail.com", "validation_blocked": False}, f)
        os.utime(tools_file, (time.time() - 600, time.time() - 600))

        with patch.object(hs, "ACCOUNTS_HUB_FILE", hub_file), \
             patch.object(hs, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_acc_dir), \
             patch.object(hs, "HUB_DIR", self.hub_dir):
            eng = hs.HubEngine()
            # 1. load_accounts must NOT let older tools file clear validation_blocked
            loaded = eng.load_accounts()
            self.assertTrue(loaded["accounts"]["demo_user_d@gmail.com"]["validation_blocked"])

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
                prep = eng.probe_and_prepare_unblock("demo_user_d@gmail.com")

            self.assertTrue(prep["found"])
            self.assertFalse(prep["unblocked"])
            self.assertEqual(seen_tokens, ["fresh_at"])
            self.assertIn("FRESH_PLT", urllib.parse.unquote(prep["smart_url"]))
            self.assertIn("authuser=demo_user_d%40gmail.com", urllib.parse.unquote(prep["smart_url"]))

            # 3. watch_unblock_recovery must refresh/use non-expired token and clear validation_blocked on recovery
            watch_tokens = []
            def fake_quota_recover(token, **kwargs):
                watch_tokens.append(token)
                return {"gemini-5h": 1.0}, {}, None

            with patch.object(eng, "ensure_fresh_token", side_effect=fake_refresh), \
                 patch.object(eng, "fetch_live_quota", side_effect=fake_quota_recover):
                eng.watch_unblock_recovery("demo_user_d@gmail.com", acc_id, max_attempts=2, poll_interval=0.0)

            self.assertEqual(watch_tokens, ["fresh_at"])
            after = eng.load_accounts()["accounts"]["demo_user_d@gmail.com"]
            self.assertFalse(after["validation_blocked"])
            self.assertIsNone(after["validation_url"])
            self.assertEqual(after.get("gemini", {}).get("quota_5h"), 1.0)

    def test_v530_keychain_25308_fails_fast_and_throttles_warnings(self):
        mgr = AntigravityPhysicalManager(data_dir=self.tmp_dir)
        call_count = {"n": 0}

        def fake_locked_run(cmd, **kwargs):
            call_count["n"] += 1
            m = MagicMock()
            m.returncode = 36
            m.stderr = "security: SecKeychainItemModifyContent: User interaction is not allowed.\nadd-generic-password: returned -25308\n"
            return m

        with patch("core.switcher.KeychainFileLock"), \
             patch.object(mgr, "read_system_credential", return_value=None), \
             patch("core.switcher.subprocess.run", side_effect=fake_locked_run), \
             patch("core.switcher.logger.warning") as mock_warn:
            ok1 = mgr.write_to_macos_keychain("at1", "rt1", email="a@example.com")
            ok2 = mgr.write_to_macos_keychain("at2", "rt2", email="a@example.com")

        self.assertFalse(ok1)
        self.assertFalse(ok2)
        # Must NOT retry 3x per call on deterministic -25308 lockout
        self.assertEqual(call_count["n"], 2)
        # Second call within 600s must suppress repeated warning spam
        self.assertEqual(mock_warn.call_count, 1)

        # After a successful write, throttle state resets
        def fake_ok_run(cmd, **kwargs):
            m = MagicMock()
            m.returncode = 0
            m.stderr = ""
            return m

        with patch("core.switcher.KeychainFileLock"), \
             patch.object(mgr, "read_system_credential", return_value=None), \
             patch("core.switcher.subprocess.run", side_effect=fake_ok_run):
            self.assertTrue(mgr.write_to_macos_keychain("at3", "rt3", email="a@example.com"))
        self.assertEqual(mgr._last_keychain_lock_warn_ts, 0.0)

    def test_v530_manual_refresh_bypasses_validation_cooldown_and_reprobes_fresh_token(self):
        import hub.server as hs

        now_ts = int(time.time())
        eng = hs.HubEngine()
        acc = {
            "id": "acc-cd-1",
            "email": "demo_blk_a@gmail.com",
            "access_token": "stale_at",
            "refresh_token": "1//valid_rt",
            "expires_at": now_ts + 2000,
            "validation_blocked": True,
            "validation_blocked_reason": "VALIDATION_REQUIRED",
            "validation_cooldown_until": now_ts + 500,
        }

        # 1. Automated refresh (default ignore_validation_cooldown=False) still honors 10-min cooldown
        with patch.object(eng, "fetch_live_quota") as mock_fetch:
            ok_auto = eng.refresh_single_account_quota("demo_blk_a@gmail.com", acc, probe_meta=False)
        self.assertFalse(ok_auto)
        mock_fetch.assert_not_called()

        # 2. Manual refresh (ignore_validation_cooldown=True) bypasses cooldown AND forces fresh token if cached token gets 403
        def fake_ensure(a_obj, force=False):
            if force:
                a_obj["access_token"] = "brand_new_at"
                return "brand_new_at", True
            return "stale_at", False

        def fake_quota(tok, **kwargs):
            if tok == "stale_at":
                return {}, {}, "https://accounts.google.com/v3/signin/continue?plt=OLD"
            return {"gemini-5h": 0.92, "gemini-weekly": 0.41}, {}, None

        with patch.object(eng, "ensure_fresh_token", side_effect=fake_ensure), \
             patch.object(eng, "fetch_live_quota", side_effect=fake_quota), \
             patch.object(eng, "fetch_model_matrix_and_quotas", return_value={"ok": False}), \
             patch.object(eng, "fetch_code_assist_profile", return_value={"ok": False}), \
             patch.object(eng, "_sync_antigravity_tools_cache", return_value=None):
            ok_manual = eng.refresh_single_account_quota(
                "demo_blk_a@gmail.com", acc, probe_meta=False, ignore_validation_cooldown=True
            )

        self.assertTrue(ok_manual)
        self.assertFalse(acc["validation_blocked"])
        self.assertEqual(acc["validation_cooldown_until"], 0)
        self.assertEqual(acc["access_token"], "brand_new_at")

    def test_v530_unblock_adaptive_schedule_and_force_token_check(self):
        import hub.server as hs

        self.assertEqual(hs.HubEngine._compute_unblock_poll_interval(0), 3.0)
        self.assertEqual(hs.HubEngine._compute_unblock_poll_interval(119.9), 3.0)
        self.assertEqual(hs.HubEngine._compute_unblock_poll_interval(120.0), 5.0)
        self.assertEqual(hs.HubEngine._compute_unblock_poll_interval(299.9), 5.0)
        self.assertEqual(hs.HubEngine._compute_unblock_poll_interval(300.0), 10.0)

        hub_file = os.path.join(self.hub_dir, "accounts_hub.json")
        now_ts = int(time.time())
        with open(hub_file, "w", encoding="utf-8") as f:
            json.dump({
                "active_email": "active@gmail.com",
                "accounts": {
                    "demo_blk_a@gmail.com": {
                        "id": "id-99",
                        "email": "demo_blk_a@gmail.com",
                        "access_token": "cached_at",
                        "refresh_token": "1//rt99",
                        "expires_at": now_ts + 2400,
                        "validation_blocked": True,
                        "validation_cooldown_until": now_ts + 550,
                    }
                },
            }, f)

        with patch.object(hs, "ACCOUNTS_HUB_FILE", hub_file), \
             patch.object(hs, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_acc_dir), \
             patch.object(hs, "HUB_DIR", self.hub_dir):
            eng = hs.HubEngine()

            def fake_ensure(a_obj, force=False):
                if force:
                    a_obj["access_token"] = "minted_at"
                    return "minted_at", True
                return "cached_at", False

            def fake_quota(tok, **kwargs):
                if tok == "cached_at":
                    return {}, {}, "https://accounts.google.com/v3/signin/continue?plt=STILL_OLD"
                return {"gemini-5h": 0.88, "3p-5h": 0.77}, {"gemini-5h": "2026-12-06T00:00:00Z"}, None

            with patch.object(eng, "ensure_fresh_token", side_effect=fake_ensure), \
                 patch.object(eng, "fetch_live_quota", side_effect=fake_quota), \
                 patch.object(eng, "_sync_antigravity_tools_cache", return_value=None):
                res = eng.probe_and_prepare_unblock("demo_blk_a@gmail.com", force_token=True)

            self.assertTrue(res["found"])
            self.assertTrue(res["unblocked"])
            self.assertEqual(res["status"], "unblocked")
            saved = eng.load_accounts()["accounts"]["demo_blk_a@gmail.com"]
            self.assertFalse(saved["validation_blocked"])
            self.assertEqual(saved["gemini"]["quota_5h"], 0.88)
            self.assertEqual(saved["claude"]["quota_5h"], 0.77)
            st = eng.get_unblock_status("demo_blk_a@gmail.com")
            self.assertEqual(st["items"]["demo_blk_a@gmail.com"]["status"], "unblocked")


class TestV462SwitchHardeningAndAntiBounce(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="agy_v462_")
        self.hub_dir = os.path.join(self.tmp_dir, "data")
        os.makedirs(self.hub_dir, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_perform_real_switch_propagates_force_and_syncs_user_scope(self):
        from core.switch_hardening import compute_credential_user_scope, sync_credential_user_scope

        self.assertEqual(compute_credential_user_scope("100000000000000000001"), "u12e62a311ecc54b8")
        self.assertEqual(compute_credential_user_scope("100000000000000000002"), "ub3945db7aa23d3f9")
        self.assertEqual(compute_credential_user_scope(""), "")

        scope_file = os.path.join(self.tmp_dir, "credential-user-scope")
        self.assertTrue(sync_credential_user_scope("100000000000000000002", scope_path=scope_file))
        with open(scope_file, "r", encoding="utf-8") as f:
            self.assertEqual(f.read(), "ub3945db7aa23d3f9")
        self.assertTrue(sync_credential_user_scope("", scope_path=scope_file, remove_if_unknown=True))
        self.assertFalse(os.path.exists(scope_file))

        mgr = AntigravityPhysicalManager(data_dir=self.tmp_dir)
        hub_path = os.path.join(self.hub_dir, "accounts_hub.json")
        with open(hub_path, "w", encoding="utf-8") as f:
            json.dump({
                "active_email": "old@example.com",
                "accounts": {
                    "old@example.com": {"email": "old@example.com", "refresh_token": "rt_old", "access_token": "at_old", "expiry_timestamp": int(time.time()) + 3600},
                    "new@example.com": {"email": "new@example.com", "refresh_token": "rt_new", "access_token": "at_new", "expiry_timestamp": int(time.time()) + 3600},
                },
            }, f)

        hot_calls = []
        with patch.object(mgr, "fetch_google_sub", return_value="100000000000000000002"), \
             patch.object(mgr, "write_to_macos_keychain", return_value=True), \
             patch.object(mgr, "write_to_linux_secret", return_value=True), \
             patch.object(mgr, "sync_local_credentials") as mock_sync, \
             patch.object(mgr, "execute_hot_switch", side_effect=lambda **kw: hot_calls.append(kw) or True):
            ok = mgr.perform_real_switch("new@example.com", restart_app=True, force=True, inject_recovery=False)

        self.assertTrue(ok)
        self.assertEqual(len(hot_calls), 1)
        self.assertTrue(hot_calls[0]["force"])
        self.assertEqual(hot_calls[0]["target_account"]["google_sub"], "100000000000000000002")
        self.assertEqual(mock_sync.call_args.kwargs["google_sub"], "100000000000000000002")
        self.assertTrue(mock_sync.call_args.kwargs["clear_stale_user_scope"])

        saved = mgr.load_hub_accounts()
        self.assertEqual(saved["active_email"], "new@example.com")
        self.assertEqual(saved["last_switch_from"], "old@example.com")
        self.assertEqual(saved["last_switch_to"], "new@example.com")
        self.assertEqual(saved["accounts"]["new@example.com"]["google_sub"], "100000000000000000002")

    def test_wait_for_pids_exit_and_auto_ingest_anti_bounce(self):
        import hub.server as hs
        from core.switch_hardening import wait_for_pids_exit

        probes = iter([{"901"}, {"901"}, set()])
        with patch("core.switch_hardening.time.sleep"):
            self.assertTrue(wait_for_pids_exit({"901"}, timeout_sec=1.0, pid_probe=lambda: next(probes)))
        with patch("core.switch_hardening.time.sleep"):
            self.assertFalse(wait_for_pids_exit({"901"}, timeout_sec=0.5, pid_probe=lambda: {"901"}, max_checks=3))

        now_ts = int(time.time())
        data = {
            "active_email": "demo_pro_c@gmail.com",
            "last_switch_ts": now_ts - 45,
            "last_switch_from": "demo_user_c@gmail.com",
            "last_switch_to": "demo_pro_c@gmail.com",
            "accounts": {
                "demo_pro_c@gmail.com": {
                    "email": "demo_pro_c@gmail.com",
                    "access_token": "at_cake",
                    "refresh_token": "rt_cake",
                    "expires_at": now_ts + 3600,
                },
                "demo_user_c@gmail.com": {
                    "email": "demo_user_c@gmail.com",
                    "access_token": "at_888",
                    "refresh_token": "rt_888_same",
                    "expires_at": now_ts + 3600,
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0},
                },
            },
        }
        # 1. Same refresh_token bouncing back within 120s must be rejected
        rej, reason = hs.HubEngine.should_reject_system_account_bounce(
            data, "demo_user_c@gmail.com", incoming_refresh_token="rt_888_same", now_ts=now_ts, active_ls_email="demo_pro_c@gmail.com"
        )
        self.assertTrue(rej)
        self.assertEqual(reason, "recent_switch_grace")

        # 2. Brand-new refresh_token (genuine user IDE sign-in) must NOT be blocked
        rej2, _ = hs.HubEngine.should_reject_system_account_bounce(
            data, "demo_user_c@gmail.com", incoming_refresh_token="rt_888_brand_new", now_ts=now_ts, active_ls_email="demo_pro_c@gmail.com"
        )
        self.assertFalse(rej2)

        # 3. End-to-end auto_ingest_system_account re-anchors back to demo_pro_c when Keychain bounces to demo_user_c
        eng = hs.HubEngine()
        bounced_kd = json.dumps({
            "token": {"access_token": "bounced_at", "refresh_token": "rt_888_same", "expiry": "2030-01-01T00:00:00Z"},
            "id_token_email": "demo_user_c@gmail.com",
        })
        if sys.platform == "darwin":
            cmd_out = "go-keyring-base64:" + base64.b64encode(bounced_kd.encode()).decode()
        else:
            cmd_out = bounced_kd
        mock_proc = MagicMock(returncode=0, stdout=cmd_out)

        with patch("subprocess.run", return_value=mock_proc), \
             patch.object(hs, "CLI_OAUTH_TOKEN_PATH", ""), \
             patch.object(hs, "get_manual_override_lock", return_value=None), \
             patch.object(eng, "load_accounts", return_value=data), \
             patch.object(eng, "save_accounts") as mock_save, \
             patch.object(eng, "_probe_active_language_server_email", return_value="demo_pro_c@gmail.com"), \
             patch.object(eng, "sync_active_credentials_to_system") as mock_reassert:
            res = eng.auto_ingest_system_account()

        self.assertEqual(res, ("demo_pro_c@gmail.com", False))
        self.assertEqual(data["active_email"], "demo_pro_c@gmail.com")
        mock_reassert.assert_called_once()
        self.assertEqual(mock_reassert.call_args[0][0], "demo_pro_c@gmail.com")
        mock_save.assert_not_called()

    def test_rotator_clears_stale_manual_lock_on_auto_switch(self):
        from core.rotator import AntigravityQuotaRotator

        rot_cfg_path = os.path.join(self.tmp_dir, "auto_rotation_config.json")
        hub_cfg_path = os.path.join(self.hub_dir, "hub_settings.json")
        acc_path = os.path.join(self.hub_dir, "accounts_hub.json")
        lock_path = os.path.join(self.tmp_dir, "manual_override_lock.json")

        for p, obj in (
            (rot_cfg_path, {"mode": "gemini", "enabled": True, "policy": "gemini_first"}),
            (hub_cfg_path, {"rotation_strategy": "highest-quota", "gemini_threshold": 0.0, "claude_threshold": 0.0}),
            (lock_path, {"manual_account": "a@test.com", "locked_until": int(time.time()) + 600}),
            (acc_path, {
                "active_email": "a@test.com",
                "accounts": {
                    "a@test.com": {"email": "a@test.com", "refresh_token": "rt1", "tier": "PAID_PRO", "has_5h": True, "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0}, "claude": {"quota_5h": 1.0, "quota_weekly": 1.0}},
                    "b@test.com": {"email": "b@test.com", "refresh_token": "rt2", "tier": "PAID_PRO", "has_5h": True, "gemini": {"quota_5h": 1.0, "quota_weekly": 0.9}, "claude": {"quota_5h": 1.0, "quota_weekly": 1.0}},
                },
            }),
        ):
            with open(p, "w", encoding="utf-8") as f:
                json.dump(obj, f)

        rot = AntigravityQuotaRotator(data_dir=self.tmp_dir)
        rot.switcher.ensure_fresh_token = MagicMock(return_value=(None, False))
        rot.switcher.switch_account = MagicMock(return_value=(True, "ok"))

        self.assertTrue(rot.check_and_rotate_once())
        self.assertFalse(os.path.exists(lock_path))


if __name__ == "__main__":
    unittest.main()
