#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v5.9.5 GD-9: 通道解包、884 保护与 HTTP 401 unauthorized_client 止损自愈测试。"""

import io
import json
import os
import time
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core import credential_contract
from core.credential_contract import (
    ActiveSystemCredential,
    OAUTH_CHANNEL_LEGACY_10710,
    OAUTH_CHANNEL_UNIFIED_884,
    OAUTH_CHANNEL_UNKNOWN,
    VALID_OAUTH_CHANNELS,
    detect_oauth_channel,
    normalize_oauth_channel,
)
from core.switcher import AntigravityPhysicalManager
from hub import importer as hub_importer
from hub import server as hub_server


def _make_isolated_engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, accounts_map=None, active_email: str = ""):
    base_dir = tmp_path / ".antigravity_hub"
    data_dir = base_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    acc_file = data_dir / "accounts_hub.json"
    payload = {
        "active_email": active_email,
        "accounts": accounts_map if accounts_map is not None else {},
        "last_updated": int(time.time()),
    }
    acc_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    monkeypatch.setattr(hub_server, "BASE_DATA_DIR", str(base_dir))
    monkeypatch.setattr(hub_server, "HUB_DIR", str(data_dir))
    monkeypatch.setattr(hub_server, "ACCOUNTS_HUB_FILE", str(acc_file))
    monkeypatch.setattr(hub_server, "CLI_OAUTH_TOKEN_PATH", str(tmp_path / "no_cli_token.json"))
    monkeypatch.setattr(hub_server, "GOOGLE_ACCOUNTS_PATH", str(tmp_path / "no_google_accounts.json"))
    engine = hub_server.HubEngine()
    engine._cached_accounts_data = payload
    return engine, acc_file


def _make_http_401_unauthorized_client() -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://oauth2.googleapis.com/token",
        code=401,
        msg="Unauthorized",
        hdrs={},
        fp=io.BytesIO(b'{"error":"unauthorized_client","error_description":"Unauthorized"}'),
    )


def test_active_system_credential_field_order_and_unpack():
    sample_payload = {"access_token": "ya29.test", "refresh_token": "1//rt_test"}
    cred = ActiveSystemCredential(sample_payload, OAUTH_CHANNEL_LEGACY_10710, "OK")
    assert ActiveSystemCredential._fields == ("payload", "channel", "status")
    assert cred.payload == sample_payload
    assert cred.channel == OAUTH_CHANNEL_LEGACY_10710
    assert cred.status == "OK"

    unpacked_payload, unpacked_channel, unpacked_status = cred
    assert unpacked_payload is sample_payload
    assert unpacked_channel == OAUTH_CHANNEL_LEGACY_10710
    assert unpacked_status == "OK"


def test_valid_oauth_channels_normalize_and_reject_length_heuristic():
    assert VALID_OAUTH_CHANNELS == frozenset({OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884})
    assert normalize_oauth_channel("OK") == OAUTH_CHANNEL_UNKNOWN
    assert normalize_oauth_channel("ERROR") == OAUTH_CHANNEL_UNKNOWN
    assert normalize_oauth_channel("  LEGACY_10710 ") == OAUTH_CHANNEL_LEGACY_10710
    assert normalize_oauth_channel("unified_884") == OAUTH_CHANNEL_UNIFIED_884

    token_274 = "ya29." + ("a" * 269)
    token_291 = "ya29." + ("b" * 286)
    assert len(token_274) == 274
    assert len(token_291) == 291
    assert detect_oauth_channel({"access_token": token_274, "refresh_token": "1//rt_legacy_274"}) == OAUTH_CHANNEL_LEGACY_10710
    assert detect_oauth_channel({"access_token": token_291, "refresh_token": "1//rt_legacy_291"}) == OAUTH_CHANNEL_LEGACY_10710

    assert (
        detect_oauth_channel({"access_token": "ya29.short", "refresh_token": "1//rt_u1"}, from_unified_slot=True)
        == OAUTH_CHANNEL_UNIFIED_884
    )
    assert (
        detect_oauth_channel({"access_token": "ya29.short", "refresh_token": "1//rt_u2", "unified": True})
        == OAUTH_CHANNEL_UNIFIED_884
    )
    assert (
        detect_oauth_channel({"access_token": "ya29.short", "refresh_token": "1//rt_u3", "oauth_channel": "unified_884"})
        == OAUTH_CHANNEL_UNIFIED_884
    )
    assert (
        detect_oauth_channel({"access_token": "ya29.short", "refresh_token": "1//rt_u4", "writer_id": "w" * 43})
        == OAUTH_CHANNEL_UNIFIED_884
    )


def test_auto_ingest_protects_legacy_and_rejects_new_unified_without_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    legacy_acc = {
        "email": "alice@example.com",
        "refresh_token": "1//rt_legacy_keep",
        "access_token": "ya29.legacy_old",
        "oauth_channel": OAUTH_CHANNEL_LEGACY_10710,
        "expires_at": int(time.time()) + 1800,
    }
    engine, _ = _make_isolated_engine(
        tmp_path,
        monkeypatch,
        accounts_map={"alice@example.com": dict(legacy_acc)},
        active_email="alice@example.com",
    )

    monkeypatch.setattr(credential_contract, "get_unified_oauth_client_config", lambda: None)

    token_274 = "ya29." + ("u" * 269)
    unified_cred_existing = ActiveSystemCredential(
        {
            "access_token": token_274,
            "refresh_token": "1//rt_unified_overwrite",
            "id_token_email": "alice@example.com",
        },
        OAUTH_CHANNEL_UNIFIED_884,
        "OK",
    )
    monkeypatch.setattr(credential_contract, "read_active_system_credential", lambda *a, **kw: unified_cred_existing)

    res_existing = engine.auto_ingest_system_account()
    assert res_existing is None
    after_existing = engine.load_accounts()["accounts"]["alice@example.com"]
    assert after_existing["refresh_token"] == "1//rt_legacy_keep"
    assert after_existing["oauth_channel"] == OAUTH_CHANNEL_LEGACY_10710

    unified_cred_new = ActiveSystemCredential(
        {
            "access_token": token_274,
            "refresh_token": "1//rt_unified_new_user",
            "id_token_email": "bob_new@example.com",
        },
        OAUTH_CHANNEL_UNIFIED_884,
        "OK",
    )
    monkeypatch.setattr(credential_contract, "read_active_system_credential", lambda *a, **kw: unified_cred_new)

    res_new = engine.auto_ingest_system_account()
    assert res_new is None
    assert "bob_new@example.com" not in engine.load_accounts()["accounts"]


def test_sync_active_credentials_blocks_keychain_write_on_unified_884(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    engine, _ = _make_isolated_engine(tmp_path, monkeypatch, accounts_map={}, active_email="")
    monkeypatch.setattr(credential_contract, "get_unified_oauth_client_config", lambda: None)
    monkeypatch.setattr(
        credential_contract,
        "read_active_system_credential",
        lambda *a, **kw: ActiveSystemCredential({"access_token": "ya29.u"}, OAUTH_CHANNEL_UNIFIED_884, "OK"),
    )

    with (
        patch.object(AntigravityPhysicalManager, "write_to_macos_keychain") as mock_mac,
        patch.object(AntigravityPhysicalManager, "write_to_linux_secret") as mock_linux,
        patch.object(AntigravityPhysicalManager, "sync_local_credentials") as mock_local,
    ):
        ok = engine.sync_active_credentials_to_system(
            "alice@example.com",
            "ya29.new",
            "1//rt_new",
            time.time() + 3600,
        )
        assert ok is False
        mock_mac.assert_not_called()
        mock_linux.assert_not_called()
        mock_local.assert_not_called()


def test_hub_engine_refresh_google_token_401_unauthorized_client_stops_immediately(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    engine, _ = _make_isolated_engine(tmp_path, monkeypatch)
    call_count = {"n": 0}

    def _fake_urlopen(req, timeout=10, context=None):
        call_count["n"] += 1
        raise _make_http_401_unauthorized_client()

    monkeypatch.setattr(hub_server.urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen)

    rt = "1//rt_hub_401_single_shot"
    first = engine.refresh_google_token(rt)
    assert first is None
    assert call_count["n"] == 1

    # Second immediate call must hit cooldown without issuing another network request
    second = engine.refresh_google_token(rt)
    assert second is None
    assert call_count["n"] == 1


def test_hub_engine_ensure_fresh_token_401_backup_self_heal_and_error_recording(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    acc_heal = {
        "email": "heal@example.com",
        "refresh_token": "1//rt_bad_884",
        "legacy_refresh_token_backup": "1//rt_good_legacy_backup",
        "access_token": "ya29.expired",
        "expires_at": int(time.time()) - 100,
        "oauth_channel": OAUTH_CHANNEL_LEGACY_10710,
        "token_refresh_error": "unauthorized_client",
    }
    acc_no_backup = {
        "email": "nobackup@example.com",
        "refresh_token": "1//rt_bad_no_backup",
        "access_token": "ya29.expired2",
        "expires_at": int(time.time()) - 100,
        "oauth_channel": OAUTH_CHANNEL_LEGACY_10710,
    }
    engine, _ = _make_isolated_engine(
        tmp_path,
        monkeypatch,
        accounts_map={
            "heal@example.com": acc_heal,
            "nobackup@example.com": acc_no_backup,
        },
        active_email="",
    )

    class _FakeResp:
        def __init__(self, payload_bytes: bytes):
            self._payload = payload_bytes

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    def _fake_urlopen(req, timeout=10, context=None):
        body = req.data.decode("utf-8") if isinstance(req.data, (bytes, bytearray)) else ""
        if "rt_good_legacy_backup" in body:
            return _FakeResp(json.dumps({"access_token": "ya29.healed_at", "expires_in": 3600}).encode("utf-8"))
        raise _make_http_401_unauthorized_client()

    monkeypatch.setattr(hub_server.urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen)

    at_healed, refreshed = engine.ensure_fresh_token(acc_heal, force=True)
    assert at_healed == "ya29.healed_at"
    assert refreshed is True
    assert acc_heal["refresh_token"] == "1//rt_good_legacy_backup"
    assert acc_heal["oauth_channel"] == OAUTH_CHANNEL_LEGACY_10710
    assert "token_refresh_error" not in acc_heal

    at_fail, refreshed_fail = engine.ensure_fresh_token(acc_no_backup, force=True)
    assert at_fail is None
    assert refreshed_fail is False
    assert acc_no_backup.get("token_refresh_error") == "unauthorized_client"
    assert int(acc_no_backup.get("token_refresh_error_ts") or 0) > 0


def test_switcher_refresh_google_token_401_unauthorized_client_stops_immediately(monkeypatch: pytest.MonkeyPatch):
    import core.switcher as switcher_mod

    mgr = AntigravityPhysicalManager()
    call_count = {"n": 0}

    def _fake_urlopen(req, timeout=10, context=None):
        call_count["n"] += 1
        raise _make_http_401_unauthorized_client()

    monkeypatch.setattr(switcher_mod, "direct_urlopen", _fake_urlopen)
    monkeypatch.setattr(switcher_mod.urllib.request, "urlopen", _fake_urlopen)

    res = mgr.refresh_google_token("1//rt_switcher_401")
    assert res is None
    assert call_count["n"] == 1


def test_ensure_fresh_token_refreshes_291b_legacy_and_stamps_channel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    token_291 = "ya29." + ("c" * 286)
    assert len(token_291) == 291
    acc = {
        "email": "legacy291@example.com",
        "refresh_token": "1//rt_legacy_291_ok",
        "access_token": token_291,
        "expires_at": int(time.time()) - 120,
    }
    engine, _ = _make_isolated_engine(
        tmp_path,
        monkeypatch,
        accounts_map={"legacy291@example.com": dict(acc)},
        active_email="",
    )
    monkeypatch.setattr(credential_contract, "get_unified_oauth_client_config", lambda: None)

    class _FakeResp:
        def __init__(self, payload_bytes: bytes):
            self._payload = payload_bytes

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    def _fake_urlopen(req, timeout=10, context=None):
        return _FakeResp(json.dumps({"access_token": "ya29.new", "expires_in": 3600}).encode("utf-8"))

    monkeypatch.setattr(hub_server.urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen)

    cached_acc = engine._cached_accounts_data["accounts"]["legacy291@example.com"]
    at, refreshed = engine.ensure_fresh_token(acc, force=True)
    assert at == "ya29.new"
    assert refreshed is True
    assert getattr(hub_server._LAST_TOKEN_REFRESH_ERROR, "error", "") != "CHANNEL_CLIENT_UNAVAILABLE"
    assert acc.get("oauth_channel") == OAUTH_CHANNEL_LEGACY_10710
    assert cached_acc.get("oauth_channel") == OAUTH_CHANNEL_LEGACY_10710


def test_importer_does_not_block_291b_legacy_update_but_blocks_unified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    accounts_file = tmp_path / "accounts_hub.json"
    initial_data = {
        "active_email": "imp_test@example.com",
        "accounts": {
            "imp_test@example.com": {
                "email": "imp_test@example.com",
                "refresh_token": "1//rt_legacy_orig",
                "access_token": "ya29.legacy_orig",
                "oauth_channel": OAUTH_CHANNEL_LEGACY_10710,
                "expires_at": int(time.time()) + 1800,
            }
        },
        "last_updated": int(time.time()),
    }
    accounts_file.write_text(json.dumps(initial_data, ensure_ascii=False, indent=2), encoding="utf-8")

    class _NoOpLock:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    monkeypatch.setattr(hub_importer, "HubAccountsFileLock", _NoOpLock)
    monkeypatch.setattr(hub_importer, "get_unified_oauth_client_config", lambda: None)
    monkeypatch.setattr(credential_contract, "get_unified_oauth_client_config", lambda: None)

    token_291 = "ya29." + ("d" * 286)
    assert len(token_291) == 291
    res_legacy = hub_importer.import_accounts_payload_detailed(
        payload=[
            {
                "email": "imp_test@example.com",
                "refresh_token": "1//rt_legacy_updated_291",
                "access_token": token_291,
            }
        ],
        accounts_file=str(accounts_file),
    )
    assert res_legacy["ok"] is True
    after_legacy = json.loads(accounts_file.read_text(encoding="utf-8"))["accounts"]["imp_test@example.com"]
    assert after_legacy["access_token"] == token_291
    assert after_legacy["refresh_token"] == "1//rt_legacy_updated_291"

    res_unified = hub_importer.import_accounts_payload_detailed(
        payload=[
            {
                "email": "imp_test@example.com",
                "refresh_token": "1//rt_unified_blocked",
                "access_token": "ya29.unified_blocked",
                "unified": True,
            }
        ],
        accounts_file=str(accounts_file),
    )
    assert res_unified["ok"] is True
    after_unified = json.loads(accounts_file.read_text(encoding="utf-8"))["accounts"]["imp_test@example.com"]
    assert after_unified["access_token"] == token_291
    assert after_unified["refresh_token"] == "1//rt_legacy_updated_291"
