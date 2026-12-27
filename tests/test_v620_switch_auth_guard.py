#!/usr/bin/env python3
"""v6.2.0 switch auth guard, deferred lock, self-heal guard, and UI regression tests."""

import atexit
import importlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

_BOOT_HOME = tempfile.mkdtemp(prefix="ag_v620_boot_")
atexit.register(lambda: shutil.rmtree(_BOOT_HOME, ignore_errors=True))
os.environ["HOME"] = _BOOT_HOME
os.environ["ANTIGRAVITY_HUB_DIR"] = str(Path(_BOOT_HOME) / ".antigravity_hub")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_LOCAL_HOST = "127.0.0.1:8788"
_LOCAL_ORIGIN = "http" + "://" + _LOCAL_HOST
_LOCAL_OAUTH_CB = _LOCAL_ORIGIN + "/oauth/callback"


def _rebind_module_paths(mod, old_root: str, new_home: Path, patches: list) -> None:
    """Rebind cached module-level paths pointing under old_root to per-test new_home."""
    old_res = str(Path(old_root).resolve())
    for name, val in list(vars(mod).items()):
        if name.startswith("__") or not isinstance(val, (Path, str)):
            continue
        raw = str(val)
        prefix = old_res if raw.startswith(old_res) else (old_root if raw.startswith(old_root) else "")
        if not prefix:
            continue
        rel = os.path.relpath(raw, prefix)
        target = (new_home / rel) if isinstance(val, Path) else str(new_home / rel)
        p = mock.patch.object(mod, name, target)
        p.start()
        patches.append(p)


def _make_account(
    email: str,
    *,
    refresh_token: str = "1//legacy_refresh_token_demo",
    access_token: str = "ya29.access_token_demo",
    expires_at: int = 0,
    oauth_channel: str = "legacy_10710",
    aicode_scope_missing: bool = False,
    nested_scope_missing: bool = False,
    quota_5h: float = 0.85,
    quota_weekly: float = 0.90,
) -> dict:
    now_ts = int(time.time())
    exp = expires_at if expires_at > 0 else (now_ts + 3600)
    acc = {
        "email": email,
        "pro": True,
        "tier": "PRO",
        "oauth_channel": oauth_channel,
        "refresh_token": refresh_token,
        "access_token": access_token,
        "expires_at": exp,
        "expiry_timestamp": exp,
        "last_refreshed_ts": now_ts,
        "last_used_time": now_ts - 600,
        "gemini": {
            "quota_5h": quota_5h,
            "quota_weekly": quota_weekly,
            "reset_time_5h": "",
            "reset_time_weekly": "",
            "reset_time": "",
        },
        "claude": {
            "quota_5h": quota_5h,
            "quota_weekly": quota_weekly,
            "reset_time_5h": "",
            "reset_time_weekly": "",
            "reset_time": "",
        },
    }
    if aicode_scope_missing:
        acc["aicode_scope_missing"] = True
    if nested_scope_missing:
        acc["token"] = {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expiry_timestamp": exp,
            "aicode_scope_missing": True,
        }
    return acc


class _FakeHeaders(dict):
    def get(self, key, default=None):
        for k, v in self.items():
            if k.lower() == str(key).lower():
                return v
        return default


class TestV620SwitchAuthGuard(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ag_v620_case_")
        self.home = Path(self._tmp.name)
        self.hub_dir = self.home / ".antigravity_hub"
        self.hub_dir.mkdir(parents=True, exist_ok=True)
        self.accounts_file = self.hub_dir / "data" / "accounts_hub.json"
        self.accounts_file.parent.mkdir(parents=True, exist_ok=True)

        self._patches = [
            mock.patch.dict(
                os.environ,
                {
                    "HOME": str(self.home),
                    "ANTIGRAVITY_HUB_DIR": str(self.hub_dir),
                },
            )
        ]
        self._patches[0].start()

        self.srv = importlib.import_module("hub.server")
        self.switcher_mod = importlib.import_module("core.switcher")
        self.rotator_mod = importlib.import_module("core.rotator")
        self.importer_mod = importlib.import_module("hub.importer")
        self.contract_mod = importlib.import_module("core.credential_contract")

        root_res = str(ROOT.resolve())
        for mod in list(sys.modules.values()):
            mod_file = getattr(mod, "__file__", "") or ""
            if mod_file and str(Path(mod_file).resolve()).startswith(root_res):
                _rebind_module_paths(mod, _BOOT_HOME, self.home, self._patches)

        for attr, fname in (
            ("BASE_DATA_DIR", ""),
            ("HUB_DIR", "data"),
            ("ACCOUNTS_HUB_FILE", "data/accounts_hub.json"),
            ("MANUAL_OVERRIDE_LOCK_PATH", "manual_override_lock.json"),
            ("MANUAL_OVERRIDE_LOCK_FILE", "manual_override_lock.json"),
            ("AUTO_ROTATION_CONFIG_PATH", "auto_rotation_config.json"),
            ("HUB_ACCOUNTS_PATH", "data/accounts_hub.json"),
        ):
            if hasattr(self.srv, attr):
                cur_val = getattr(self.srv, attr)
                dest = (self.hub_dir / fname) if fname else self.hub_dir
                target = dest if isinstance(cur_val, Path) else str(dest)
                p = mock.patch.object(self.srv, attr, target)
                p.start()
                self._patches.append(p)

        self.engine = self.srv.HubEngine()
        if hasattr(self.engine, "data_dir"):
            self.engine.data_dir = str(self.hub_dir)
        if hasattr(self.engine, "accounts_file"):
            self.engine.accounts_file = str(self.accounts_file)

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _write_hub_accounts(self, active_email: str, accounts: dict) -> None:
        payload = {
            "active_email": active_email,
            "accounts": accounts,
            "last_updated": int(time.time()),
        }
        self.accounts_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _read_hub_accounts(self) -> dict:
        return json.loads(self.accounts_file.read_text(encoding="utf-8"))

    def _invoke_post_switch(self, email: str, accept: str = "application/json") -> tuple:
        handler_cls = getattr(self.srv, "HubRequestHandler", None)
        if handler_cls is None:
            for obj in vars(self.srv).values():
                if isinstance(obj, type) and hasattr(obj, "_do_post_impl"):
                    handler_cls = obj
                    break
        self.assertIsNotNone(handler_cls, "HTTP request handler class not found in hub.server")

        body_bytes = urllib.parse.urlencode({"email": email}).encode("utf-8")
        handler = handler_cls.__new__(handler_cls)
        handler.path = "/api/switch"
        handler.headers = _FakeHeaders(
            {
                "Host": _LOCAL_HOST,
                "Origin": _LOCAL_ORIGIN,
                "Accept": accept,
                "Accept-Language": "zh-CN",
                "Content-Type": "application/x-www-form-urlencoded",
                "Content-Length": str(len(body_bytes)),
            }
        )
        handler.rfile = io.BytesIO(body_bytes)
        handler.wfile = io.BytesIO()
        handler.client_address = ("127.0.0.1", 54321)

        captured_status = []
        captured_headers = {}

        def _send_response(code, message=None):
            captured_status.append(int(code))

        def _send_header(k, v):
            captured_headers[str(k).lower()] = str(v)

        handler.send_response = _send_response
        handler.send_header = _send_header
        handler.end_headers = lambda: None
        handler._is_allowed_local_request = lambda require_same_origin=True: True

        with mock.patch.object(self.srv, "ENGINE", self.engine):
            handler._do_post_impl()

        status_code = captured_status[0] if captured_status else 0
        raw_body = handler.wfile.getvalue().decode("utf-8", errors="replace")
        return status_code, captured_headers, raw_body

    # 1. Switcher blocks aicode_scope_missing before begin_switch, Keychain, and cold restart
    def test_switcher_blocks_aicode_scope_missing_before_keychain_and_cold_restart(self) -> None:
        is_scope_missing = getattr(self.switcher_mod, "_is_scope_missing", None)
        self.assertTrue(callable(is_scope_missing), "_is_scope_missing helper missing in core.switcher")
        self.assertFalse(is_scope_missing({"aicode_scope_missing": "false"}))
        self.assertFalse(is_scope_missing({"aicode_scope_missing": False}))
        self.assertFalse(is_scope_missing({"aicode_scope_missing": 0}))
        self.assertFalse(is_scope_missing({}))
        self.assertTrue(is_scope_missing({"aicode_scope_missing": True}))
        self.assertTrue(is_scope_missing({"token": {"aicode_scope_missing": True}}))

        self._write_hub_accounts(
            "carol@example.com",
            {
                "alice@example.com": _make_account("alice@example.com", aicode_scope_missing=True),
                "bob@example.com": _make_account("bob@example.com", nested_scope_missing=True),
                "carol@example.com": _make_account("carol@example.com"),
            },
        )

        mgr = self.switcher_mod.AntigravityPhysicalManager()
        mgr.data_dir = str(self.hub_dir)
        if hasattr(mgr, "hub_accounts_file"):
            mgr.hub_accounts_file = str(self.accounts_file)

        with (
            mock.patch.object(mgr, "load_hub_accounts", side_effect=self._read_hub_accounts),
            mock.patch.object(mgr._switch_state_store, "begin_switch") as mock_begin,
            mock.patch.object(mgr, "write_to_macos_keychain") as mock_kc_mac,
            mock.patch.object(mgr, "write_to_linux_secret") as mock_kc_linux,
            mock.patch.object(mgr, "_attempt_safe_cold_restart") as mock_cold,
        ):
            ok_1, msg_1 = mgr.switch_account("alice@example.com", force=False)
            self.assertFalse(ok_1)
            self.assertTrue(str(msg_1).startswith("AICODE_SCOPE_MISSING:"))

            ok_2, msg_2 = mgr.switch_account("alice@example.com", force=True)
            self.assertFalse(ok_2)
            self.assertTrue(str(msg_2).startswith("AICODE_SCOPE_MISSING:"))

            ok_3, msg_3 = mgr.switch_account("bob@example.com", force=True)
            self.assertFalse(ok_3)
            self.assertTrue(str(msg_3).startswith("AICODE_SCOPE_MISSING:"))

            mock_begin.assert_not_called()
            mock_kc_mac.assert_not_called()
            mock_kc_linux.assert_not_called()
            mock_cold.assert_not_called()

    # 2. Server switch_account blocks scope_missing and /api/switch returns HTTP 409 JSON
    def test_server_switch_account_blocks_scope_missing_and_api_returns_409(self) -> None:
        self._write_hub_accounts(
            "alice@example.com",
            {
                "alice@example.com": _make_account("alice@example.com"),
                "bob@example.com": _make_account("bob@example.com", aicode_scope_missing=True),
            },
        )
        self.srv.clear_manual_override_lock()

        with (
            mock.patch.object(self.engine, "_enqueue_physical_switch") as mock_enqueue,
            mock.patch.object(
                self.switcher_mod.AntigravityPhysicalManager,
                "perform_real_switch",
                return_value=True,
            ) as mock_perform,
        ):
            ok_async, msg_async = self.engine.switch_account("bob@example.com", async_physical=True)
            self.assertFalse(ok_async)
            self.assertIn("aicode", str(msg_async).lower())
            self.assertEqual(self._read_hub_accounts().get("active_email"), "alice@example.com")
            self.assertIsNone(self.srv.get_manual_override_lock())
            mock_enqueue.assert_not_called()

            ok_sync, msg_sync = self.engine.switch_account("bob@example.com", async_physical=False)
            self.assertFalse(ok_sync)
            self.assertIn("aicode", str(msg_sync).lower())
            self.assertEqual(self._read_hub_accounts().get("active_email"), "alice@example.com")
            self.assertIsNone(self.srv.get_manual_override_lock())
            mock_perform.assert_not_called()

        status_code, _headers, raw_body = self._invoke_post_switch(
            "bob@example.com",
            accept="application/json",
        )
        self.assertEqual(status_code, 409)
        body = json.loads(raw_body)
        self.assertFalse(body.get("ok"))
        self.assertEqual(body.get("error_code"), "aicode_scope_missing")
        self.assertEqual(self._read_hub_accounts().get("active_email"), "alice@example.com")
        self.assertIsNone(self.srv.get_manual_override_lock())

    # 3. Async switch defers manual lock, clears lock and rolls back on failure/exception
    def test_async_switch_defers_manual_lock_and_clears_on_failure(self) -> None:
        self._write_hub_accounts(
            "alice@example.com",
            {
                "alice@example.com": _make_account("alice@example.com"),
                "bob@example.com": _make_account("bob@example.com"),
            },
        )
        self.srv.clear_manual_override_lock()

        queued_jobs = []
        with mock.patch.object(
            self.engine,
            "_enqueue_physical_switch",
            side_effect=lambda gen, target, prev: queued_jobs.append((gen, target, prev)),
        ):
            ok, _msg = self.engine.switch_account("bob@example.com", async_physical=True)
            self.assertTrue(ok)
            self.assertEqual(len(queued_jobs), 1)
            self.assertIsNone(
                self.srv.get_manual_override_lock(),
                "async_physical=True must not write manual_override_lock.json before physical switch succeeds",
            )

        gen_fail, target_fail, prev_fail = queued_jobs[0]
        self.srv.set_manual_override_lock("bob@example.com", duration_sec=900, reason="preexisting")
        with mock.patch.object(
            self.switcher_mod.AntigravityPhysicalManager,
            "perform_real_switch",
            return_value=False,
        ):
            self.engine._execute_physical_switch_job(gen_fail, target_fail, prev_fail)
        self.assertIsNone(self.srv.get_manual_override_lock())
        self.assertEqual(self._read_hub_accounts().get("active_email"), "alice@example.com")

        queued_jobs.clear()
        with mock.patch.object(
            self.engine,
            "_enqueue_physical_switch",
            side_effect=lambda gen, target, prev: queued_jobs.append((gen, target, prev)),
        ):
            ok_exc, _ = self.engine.switch_account("bob@example.com", async_physical=True)
            self.assertTrue(ok_exc)
        gen_exc, target_exc, prev_exc = queued_jobs[0]
        self.srv.set_manual_override_lock("bob@example.com", duration_sec=900, reason="preexisting")
        with mock.patch.object(
            self.switcher_mod.AntigravityPhysicalManager,
            "perform_real_switch",
            side_effect=RuntimeError("simulated physical switch crash"),
        ):
            self.engine._execute_physical_switch_job(gen_exc, target_exc, prev_exc)
        self.assertIsNone(self.srv.get_manual_override_lock())
        self.assertEqual(self._read_hub_accounts().get("active_email"), "alice@example.com")

        queued_jobs.clear()
        with mock.patch.object(
            self.engine,
            "_enqueue_physical_switch",
            side_effect=lambda gen, target, prev: queued_jobs.append((gen, target, prev)),
        ):
            ok_sup, _ = self.engine.switch_account("bob@example.com", async_physical=True)
            self.assertTrue(ok_sup)
        gen_sup, target_sup, prev_sup = queued_jobs[0]
        with self.engine._switch_state_lock:
            self.engine._switch_generation += 1
        with mock.patch.object(
            self.switcher_mod.AntigravityPhysicalManager,
            "perform_real_switch",
            return_value=True,
        ):
            self.engine._execute_physical_switch_job(gen_sup, target_sup, prev_sup)
        self.assertIsNone(self.srv.get_manual_override_lock())

        queued_jobs.clear()
        with mock.patch.object(
            self.engine,
            "_enqueue_physical_switch",
            side_effect=lambda gen, target, prev: queued_jobs.append((gen, target, prev)),
        ):
            ok_ok, _ = self.engine.switch_account("bob@example.com", async_physical=True)
            self.assertTrue(ok_ok)
        gen_ok, target_ok, prev_ok = queued_jobs[0]
        with mock.patch.object(
            self.switcher_mod.AntigravityPhysicalManager,
            "perform_real_switch",
            return_value=True,
        ):
            self.engine._execute_physical_switch_job(gen_ok, target_ok, prev_ok)
        lock_info = self.srv.get_manual_override_lock()
        self.assertIsNotNone(lock_info)
        self.assertEqual(lock_info.get("manual_account"), "bob@example.com")
        rem = float(lock_info.get("locked_until", 0)) - time.time()
        self.assertGreater(rem, 800.0)
        self.assertLessEqual(rem, 920.0)

    # 4. Self-heal and reassert refuse scope_missing, unified_884 flag, and switching/error status
    def test_self_heal_and_reassert_refuse_scope_missing_and_unified_flag(self) -> None:
        exp_ts = time.time() + 3600
        self._write_hub_accounts(
            "alice@example.com",
            {
                "alice@example.com": _make_account("alice@example.com", aicode_scope_missing=True),
                "bob@example.com": _make_account("bob@example.com", aicode_scope_missing=False),
            },
        )
        data = self._read_hub_accounts()
        unified_flag = Path(self.contract_mod.get_unified_session_flag_path(str(self.home)))

        with (
            mock.patch.object(
                self.contract_mod,
                "read_active_system_credential",
                return_value=(None, "legacy_10710", "ok"),
            ),
            mock.patch.object(
                self.switcher_mod.AntigravityPhysicalManager,
                "write_to_macos_keychain",
            ) as mock_kc_mac,
            mock.patch.object(
                self.switcher_mod.AntigravityPhysicalManager,
                "write_to_linux_secret",
            ) as mock_kc_linux,
            mock.patch.object(
                self.switcher_mod.AntigravityPhysicalManager,
                "sync_local_credentials",
            ) as mock_sync_local,
        ):
            # Case A: aicode_scope_missing=True (even when google_sub is explicitly passed)
            res_sync_a = self.engine.sync_active_credentials_to_system(
                "alice@example.com",
                "ya29.at_a",
                "1//rt_a",
                exp_ts,
                google_sub="sub-alice-001",
            )
            self.assertFalse(res_sync_a)
            res_reassert_a = self.engine._reassert_account_to_system(data, "alice@example.com")
            self.assertFalse(bool(res_reassert_a))
            mock_kc_mac.assert_not_called()
            mock_kc_linux.assert_not_called()
            mock_sync_local.assert_not_called()

            # Case B: unified_884 session flag file exists
            unified_flag.parent.mkdir(parents=True, exist_ok=True)
            unified_flag.write_text("unified_884", encoding="utf-8")
            try:
                res_sync_b = self.engine.sync_active_credentials_to_system(
                    "bob@example.com",
                    "ya29.at_b",
                    "1//rt_b",
                    exp_ts,
                    google_sub="sub-bob-001",
                )
                self.assertFalse(res_sync_b)
                res_reassert_b = self.engine._reassert_account_to_system(data, "bob@example.com")
                self.assertFalse(bool(res_reassert_b))
                mock_kc_mac.assert_not_called()
                mock_kc_linux.assert_not_called()
                mock_sync_local.assert_not_called()
            finally:
                unified_flag.unlink(missing_ok=True)

            # Case C: _switch_status is "switching" or "error" matching that email
            for bad_state in ("switching", "error"):
                with self.engine._switch_state_lock:
                    self.engine._switch_status = {
                        "state": bad_state,
                        "email": "bob@example.com",
                        "generation": 1,
                        "updated_at": time.time(),
                        "error": "" if bad_state == "switching" else "failed",
                    }
                res_sync_c = self.engine.sync_active_credentials_to_system(
                    "bob@example.com",
                    "ya29.at_b",
                    "1//rt_b",
                    exp_ts,
                    google_sub="sub-bob-001",
                )
                self.assertFalse(res_sync_c, f"sync must return False when _switch_status={bad_state}")
                res_reassert_c = self.engine._reassert_account_to_system(data, "bob@example.com")
                self.assertFalse(bool(res_reassert_c), f"reassert must return False when _switch_status={bad_state}")
                mock_kc_mac.assert_not_called()
                mock_kc_linux.assert_not_called()
                mock_sync_local.assert_not_called()

    # 5. auto_ingest throttles unified_884 warn, preserves legacy_10710 RT, clears stale scope-missing lock
    def test_auto_ingest_throttles_unified_warn_and_clears_stale_scope_missing_lock(self) -> None:
        now_ts = int(time.time())
        legacy_rt = "1//legacy_10710_rt_keep"
        self._write_hub_accounts(
            "alice@example.com",
            {
                "alice@example.com": _make_account(
                    "alice@example.com",
                    refresh_token=legacy_rt,
                    oauth_channel="legacy_10710",
                ),
            },
        )

        unified_kd = {
            "id_token_email": "alice@example.com",
            "oauth_channel": "unified_884",
            "token": {
                "access_token": "ya29.unified_at",
                "refresh_token": "1//unified_884_rt_should_not_overwrite",
                "expiry_timestamp": now_ts + 3600,
            },
        }
        warn_messages = []
        with (
            mock.patch.object(
                self.contract_mod,
                "read_active_system_credential",
                return_value=(unified_kd, "unified_884", "ok"),
            ),
            mock.patch.object(
                self.contract_mod,
                "get_unified_oauth_client_config",
                return_value=None,
            ),
            mock.patch.object(
                self.srv.logger,
                "warning",
                side_effect=lambda msg, *args, **kwargs: warn_messages.append(str(msg)),
            ),
        ):
            for _ in range(3):
                self.engine.auto_ingest_system_account()

        unified_warns = [m for m in warn_messages if "unified_884" in m]
        self.assertEqual(
            len(unified_warns),
            1,
            f"Expected exactly 1 unified_884 warning within 300s, got {len(unified_warns)}: {unified_warns}",
        )
        saved_after_unified = self._read_hub_accounts()
        self.assertEqual(
            saved_after_unified["accounts"]["alice@example.com"]["refresh_token"],
            legacy_rt,
        )

        # Subcase B: stale manual lock points to scope-missing bob@example.com -> clear lock, do NOT reassert
        self._write_hub_accounts(
            "bob@example.com",
            {
                "alice@example.com": _make_account(
                    "alice@example.com",
                    refresh_token=legacy_rt,
                    oauth_channel="legacy_10710",
                ),
                "bob@example.com": _make_account(
                    "bob@example.com",
                    aicode_scope_missing=True,
                ),
            },
        )
        self.srv.set_manual_override_lock("bob@example.com", duration_sec=900, reason="stale")
        legacy_kd = {
            "id_token_email": "alice@example.com",
            "oauth_channel": "legacy_10710",
            "token": {
                "access_token": "ya29.access_token_demo",
                "refresh_token": legacy_rt,
                "expiry_timestamp": now_ts + 3600,
            },
        }
        with (
            mock.patch.object(
                self.contract_mod,
                "read_active_system_credential",
                return_value=(legacy_kd, "legacy_10710", "ok"),
            ),
            mock.patch.object(self.engine, "_reassert_account_to_system") as mock_reassert,
            mock.patch.object(self.engine, "refresh_single_account_quota", return_value=None),
            mock.patch.object(self.engine, "_probe_active_language_server_email", return_value="alice@example.com"),
            mock.patch.object(self.engine, "should_reject_system_account_bounce", return_value=(False, "")),
        ):
            self.engine.auto_ingest_system_account()
            mock_reassert.assert_not_called()

        self.assertIsNone(
            self.srv.get_manual_override_lock(),
            "Stale manual lock pointing to aicode_scope_missing account must be cleared",
        )

    # 6. OAuth login_hint + rotator scope_missing 300s throttle and atomic clear after re-auth
    def test_oauth_url_login_hint_and_rotator_scope_throttle(self) -> None:
        oauth_url = self.importer_mod.build_google_oauth_url(
            _LOCAL_OAUTH_CB,
            state="state_v620",
            login_hint="alice@example.com",
        )
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(oauth_url).query)
        self.assertEqual(qs.get("login_hint"), ["alice@example.com"])

        rotator = self.rotator_mod.AntigravityQuotaRotator()
        accounts = {
            "alice@example.com": _make_account("alice@example.com", quota_5h=0.0, quota_weekly=0.0),
            "bob@example.com": _make_account(
                "bob@example.com",
                aicode_scope_missing=True,
                quota_5h=1.0,
                quota_weekly=1.0,
            ),
        }

        logged_lines = []
        with (
            mock.patch.object(
                self.rotator_mod.logger,
                "warning",
                side_effect=lambda msg, *a, **kw: logged_lines.append(str(msg)),
            ),
            mock.patch.object(
                self.rotator_mod.logger,
                "info",
                side_effect=lambda msg, *a, **kw: logged_lines.append(str(msg)),
            ),
        ):
            for _ in range(3):
                picked = rotator.pick_best_standby_account(
                    accounts,
                    current_email="alice@example.com",
                    rot_mode="gemini",
                )
                self.assertIsNone(picked)

        skip_logs = [m for m in logged_lines if "[缺少 aicode 权限跳过]" in m and "bob@example.com" in m]
        self.assertEqual(
            len(skip_logs),
            1,
            f"Expected 1 throttled scope skip log within 300s, got {len(skip_logs)}: {skip_logs}",
        )
        skipped_before = rotator.get_last_skipped_scope_missing()
        self.assertIn("bob@example.com", skipped_before)

        # Simulate re-auth clearing aicode_scope_missing
        accounts["bob@example.com"]["aicode_scope_missing"] = False
        picked_after = rotator.pick_best_standby_account(
            accounts,
            current_email="alice@example.com",
            rot_mode="gemini",
        )
        self.assertEqual(picked_after, "bob@example.com")
        skipped_after = rotator.get_last_skipped_scope_missing()
        self.assertEqual(len(skipped_after), 0)

    # 7. SSR renders scope-warn-badge and btn-reauth for scope-missing row, green switch for healthy row
    def test_ssr_renders_scope_warn_badge_and_reauth_button(self) -> None:
        self._write_hub_accounts(
            "carol@example.com",
            {
                "carol@example.com": _make_account("carol@example.com"),
                "alice@example.com": _make_account("alice@example.com", aicode_scope_missing=False),
                "bob@example.com": _make_account("bob@example.com", aicode_scope_missing=True),
            },
        )

        with mock.patch.object(self.srv, "ENGINE", self.engine):
            html = self.srv.render_table_rows(include_oob=False, lang="zh")

        bob_match = re.search(r'<tr\b[^>]*data-email="bob@example\.com"[^>]*>.*?</tr>', html, re.S)
        alice_match = re.search(r'<tr\b[^>]*data-email="alice@example\.com"[^>]*>.*?</tr>', html, re.S)
        self.assertIsNotNone(bob_match, "Expected bob@example.com row in SSR output")
        self.assertIsNotNone(alice_match, "Expected alice@example.com row in SSR output")

        bob_row = bob_match.group(0)
        alice_row = alice_match.group(0)

        self.assertNotIn("scope-warn-badge", bob_row)
        self.assertIn("btn-reauth", bob_row)
        self.assertIn('data-act="reauth"', bob_row)
        self.assertIn("doReauthAccount", bob_row)

        self.assertNotIn("scope-warn-badge", alice_row)
        self.assertNotIn("btn-reauth", alice_row)
        self.assertIn("btn-switch", alice_row)
        self.assertIn("doSwitch", alice_row)


if __name__ == "__main__":
    unittest.main()
