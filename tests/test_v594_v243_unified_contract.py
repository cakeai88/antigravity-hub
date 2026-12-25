import inspect
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import credential_contract as cc

def _call_compat(fn, **kwargs):
    params = inspect.signature(fn).parameters
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return fn(**kwargs)
    return fn(**{k: v for k, v in kwargs.items() if k in params})

def _status_token(result):
    if isinstance(result, tuple) and result:
        return str(result[-1]).upper()
    if hasattr(result, "status"):
        return str(result.status).upper()
    return str(result).upper()

def _find_flag_path(home_dir):
    for name in ("get_unified_session_flag_path", "get_unified_flag_path", "unified_flag_path", "v243_flag_path"):
        fn = getattr(cc, name, None)
        if callable(fn):
            return Path(fn(home_dir))
    for name in ("UNIFIED_FLAG_RELPATH", "V243_UNIFIED_FLAG_RELPATH", "UNIFIED_CREDENTIAL_FLAG"):
        val = getattr(cc, name, None)
        if isinstance(val, (str, os.PathLike)):
            p = Path(val)
            return p if p.is_absolute() else Path(home_dir) / p
    return Path(home_dir) / ".gemini" / "antigravity" / "unified_credential_flag"

class TestV594V243UnifiedContract(unittest.TestCase):
    def test_go_keyring_roundtrip_and_corruption(self):
        sample = {"access_token": "at_123", "refresh_token": "rt_456", "unified": True}
        encoded = cc.encode_go_keyring(sample)
        self.assertTrue(encoded.startswith("go-keyring-base64:"))
        self.assertEqual(cc.decode_go_keyring(encoded), sample)
        self.assertEqual(cc.decode_go_keyring(json.dumps(sample)), sample)
        for bad in ("", "go-keyring-base64:!!!invalid!!!", "go-keyring-base64:bm90LWpzb24=", "{broken"):
            self.assertIsNone(cc.decode_go_keyring(bad))

    def test_legacy_and_unified_payload_builders(self):
        wid_22 = "L" * 22
        wid_43 = "U" * 43
        legacy = cc.build_legacy_keyring_payload(
            {"access_token": "at_old", "refresh_token": "rt_old", "expires_in": 3600},
            "legacy@example.com",
            writer_id=wid_22,
            existing_payload={"writer_id": wid_22, "expires_in": 3600},
        )
        self.assertEqual(legacy.get("writer_id"), wid_22)
        self.assertEqual((legacy.get("token") or {}).get("expires_in"), 3600)
        self.assertNotIn("unified", legacy)

        unified = cc.build_unified_keyring_payload(
            {"access_token": "at_new", "refresh_token": "rt_new", "expires_in": 3600, "id_token": ""},
            "unified@example.com",
            writer_id=wid_43,
            existing_payload={"writer_id": wid_43, "expires_in": 3600, "id_token": ""},
            user_tier="pro",
        )
        self.assertEqual(unified.get("writer_id"), wid_43)
        self.assertIs(unified.get("unified"), True)
        self.assertEqual(unified.get("user_tier"), "pro")
        self.assertNotIn("id_token", unified)
        self.assertNotIn("expires_in", unified)
        self.assertNotIn("expires_in", unified.get("token") or {})

        fresh = cc.build_unified_keyring_payload(
            {"access_token": "at_fresh", "refresh_token": "rt_fresh", "id_token": ""},
            "fresh@example.com",
            user_tier="free",
        )
        self.assertGreaterEqual(len(str(fresh.get("writer_id", ""))), 36)
        self.assertNotIn("id_token", fresh)
        self.assertNotIn("expires_in", fresh)
        self.assertNotIn("expires_in", fresh.get("token") or {})

    def test_v243_unified_sync_toggle_file_and_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            flag = Path(tmp) / "DISABLE_V243_UNIFIED_SYNC"
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("ANTIGRAVITY_V243_UNIFIED_SYNC", None)
                self.assertTrue(cc.is_v243_unified_sync_enabled(tmp))
                flag.write_text("1", encoding="utf-8")
                self.assertFalse(cc.is_v243_unified_sync_enabled(tmp))
                flag.unlink()
                self.assertTrue(cc.is_v243_unified_sync_enabled(tmp))
                os.environ["ANTIGRAVITY_V243_UNIFIED_SYNC"] = "0"
                self.assertFalse(cc.is_v243_unified_sync_enabled(tmp))

    def test_read_active_system_credential_switches_on_flag(self):
        legacy_blob = cc.encode_go_keyring({"access_token": "legacy_at", "expires_in": 3600})
        unified_blob = cc.encode_go_keyring({"access_token": "unified_at", "unified": True})

        def fake_run(cmd, *args, **kwargs):
            joined = " ".join(str(x) for x in cmd).lower()
            out = unified_blob if "unified" in joined else legacy_blob
            return subprocess.CompletedProcess(cmd, 0, stdout=out + "\n", stderr="")

        with tempfile.TemporaryDirectory() as fake_home:
            flag_path = _find_flag_path(fake_home)
            with mock.patch.dict(os.environ, {"HOME": fake_home}, clear=False), \
                 mock.patch.object(sys, "platform", "darwin"), \
                 mock.patch("subprocess.run", side_effect=fake_run):
                res_legacy = cc.read_active_system_credential(home_dir=fake_home)
                self.assertIn("legacy_at", json.dumps(res_legacy, default=str))
                flag_path.parent.mkdir(parents=True, exist_ok=True)
                flag_path.write_text("1", encoding="utf-8")
                res_unified = cc.read_active_system_credential(home_dir=fake_home)
                self.assertIn("unified_at", json.dumps(res_unified, default=str))

    def test_platform_keyring_status_codes(self):
        del_fn = next(
            getattr(cc, n) for n in ("clear_unified_slot", "delete_keyring_secret", "delete_system_credential", "delete_keyring_entry", "delete_macos_keyring")
            if hasattr(cc, n)
        )
        read_fn = next(
            getattr(cc, n) for n in ("read_keychain_slot_raw", "read_keyring_secret", "read_system_credential", "read_keyring_entry", "read_keyring")
            if hasattr(cc, n)
        )
        with mock.patch.object(sys, "platform", "darwin"):
            rc44 = subprocess.CompletedProcess(["security"], 44, stdout="", stderr="item not found")
            with mock.patch("subprocess.run", return_value=rc44):
                ok, status = _call_compat(del_fn, service="svc", account="acct")
                self.assertTrue(ok)
                self.assertEqual(status, "NOT_FOUND")
            for rc, err in ((36, "keychain locked"), (1, "err -25308 interaction not allowed")):
                proc = subprocess.CompletedProcess(["security"], rc, stdout="", stderr=err)
                with mock.patch("subprocess.run", return_value=proc):
                    self.assertIn("LOCKED", _status_token(_call_compat(read_fn, service="svc", account="acct")))
        with mock.patch.object(sys, "platform", "linux"):
            rc1 = subprocess.CompletedProcess(["secret-tool"], 1, stdout="", stderr="")
            with mock.patch("subprocess.run", return_value=rc1):
                self.assertIn("NOT_FOUND", _status_token(_call_compat(read_fn, service="svc", account="acct")))

    def test_gemini_model_id_and_light_picker(self):
        self.assertTrue(cc.is_gemini_model_id("gemini-helium-high"))
        self.assertFalse(cc.is_gemini_model_id("claude-sonnet-4-5"))
        picked = cc.pick_active_light_gemini_model(["gemini-4-hydrogen-sonar", "gemini-helium-low", "gemini-3-flash"])
        self.assertIsNotNone(picked)
        self.assertNotEqual(picked, "gemini-4-hydrogen-sonar")
        self.assertNotEqual(cc.pick_active_light_gemini_model(["gemini-4-hydrogen-sonar"]), "gemini-4-hydrogen-sonar")

if __name__ == "__main__":
    unittest.main()
