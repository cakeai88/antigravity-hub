#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6.3.2 account-switch reliability regression tests.

Covers the 4 account-switch bug fixes:
1. Transient language_server respawn tracking in _wait_for_language_server_ready
   while skipping killed PIDs and SSH orphan PIDs.
2. Fresh pre_switch_snapshot preservation across failed switches without
   extending captured_at TTL, while expired snapshots are cleared.
3. Mid-execution switch abort in auto_ingest_system_account before persisting
   or syncing credentials.
4. Mid-summary switch abort and cross-account email-swap discard in
   sync_from_local_language_server within the post-switch grace window.
"""

import datetime
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import patch

import pytest

from core import credential_contract
from core import ls_discovery
from core import switch_hardening
from core import switcher as switcher_mod
from core.recovery import AntigravitySessionRecoveryManager
from core.switcher import AntigravityPhysicalManager
from hub import server as hub_server


def _iso_from_epoch(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


class _FakeHTTPResponse:
    def __init__(self, payload: Dict[str, Any]) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return False


def _make_account(
    email: str,
    *,
    quota_5h: float = 0.80,
    quota_weekly: float = 0.90,
    claude_5h: float = 0.70,
    claude_weekly: float = 0.85,
    refresh_token: str = "1//rt_demo",
    access_token: str = "mock_at_demo",
    expires_at: Optional[int] = None,
    oauth_channel: str = "legacy_10710",
) -> Dict[str, Any]:
    now_ts = int(time.time())
    exp = int(expires_at) if expires_at is not None else (now_ts + 3600)
    future_5h = _iso_from_epoch(now_ts + 4 * 3600)
    future_wk = _iso_from_epoch(now_ts + 5 * 86400)
    return {
        "email": email,
        "pro": True,
        "tier": "PRO",
        "has_5h": True,
        "oauth_channel": oauth_channel,
        "refresh_token": refresh_token,
        "access_token": access_token,
        "expires_at": exp,
        "expiry_timestamp": exp,
        "last_refreshed_ts": now_ts,
        "last_used_time": now_ts - 600,
        "claude_models": ["claude-sonnet-5-5"],
        "claude_version": "5.5",
        "gemini": {
            "quota_5h": quota_5h,
            "quota_weekly": quota_weekly,
            "reset_time_5h": future_5h,
            "reset_time_weekly": future_wk,
            "reset_time": future_wk,
        },
        "claude": {
            "quota_5h": claude_5h,
            "quota_weekly": claude_weekly,
            "reset_time_5h": future_5h,
            "reset_time_weekly": future_wk,
            "reset_time": future_wk,
        },
    }


def _make_isolated_engine(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    accounts_map: Dict[str, Any],
    *,
    active_email: str,
    last_switch_ts: float = 0.0,
    last_switch_to: str = "",
):
    base_dir = tmp_path / ".antigravity_hub"
    data_dir = base_dir / "data"
    daemon_dir = tmp_path / ".gemini" / "antigravity" / "daemon"
    data_dir.mkdir(parents=True, exist_ok=True)
    daemon_dir.mkdir(parents=True, exist_ok=True)
    acc_file = data_dir / "accounts_hub.json"
    payload: Dict[str, Any] = {
        "active_email": active_email,
        "accounts": accounts_map,
        "last_updated": int(time.time()),
    }
    if last_switch_ts > 0.0:
        payload["last_switch_ts"] = last_switch_ts
    if last_switch_to:
        payload["last_switch_to"] = last_switch_to
    acc_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("ANTIGRAVITY_HUB_DIR", str(base_dir))
    monkeypatch.setattr(hub_server, "BASE_DATA_DIR", str(base_dir))
    monkeypatch.setattr(hub_server, "HUB_DIR", str(data_dir))
    monkeypatch.setattr(hub_server, "ACCOUNTS_HUB_FILE", str(acc_file))
    monkeypatch.setattr(hub_server, "OAUTH_CREDS_PATH", str(tmp_path / "oauth_creds.json"))
    monkeypatch.setattr(hub_server, "CLI_OAUTH_TOKEN_PATH", str(tmp_path / "no_cli_token.json"))
    monkeypatch.setattr(hub_server, "GOOGLE_ACCOUNTS_PATH", str(tmp_path / "google_accounts.json"))
    monkeypatch.setattr(hub_server, "WARMUP_SCHEDULE_PATH", str(tmp_path / "no_warmup_schedule.json"))

    engine = hub_server.HubEngine()
    engine._cached_accounts_data = json.loads(json.dumps(payload))
    engine._last_ls_save_ts = time.time()
    return engine, acc_file


def _patch_pid_alive(monkeypatch: pytest.MonkeyPatch, alive_fn: Any) -> None:
    monkeypatch.setattr(switch_hardening, "_pid_is_alive", alive_fn)
    if hasattr(switcher_mod, "_pid_is_alive"):
        monkeypatch.setattr(switcher_mod, "_pid_is_alive", alive_fn)


def test_wait_for_ls_ready_follows_transient_respawn(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTIGRAVITY_FAST_TEST", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    daemon_dir = tmp_path / ".gemini" / "antigravity" / "daemon"
    daemon_dir.mkdir(parents=True, exist_ok=True)

    mgr = AntigravityPhysicalManager(data_dir=str(tmp_path / "hub"))
    healthy_payload: Dict[str, Any] = {
        "userStatus": {
            "email": "target@example.com",
            "cascadeModelConfigData": {
                "clientModelConfigs": [{"modelId": "gemini-4-hydrogen", "label": "model-a"}]
            },
        }
    }
    daemon_entries: List[Dict[str, Any]] = [
        {"pid": 93115, "httpPort": 19315, "csrfToken": "csrf-93115"}
    ]
    probed_urls: List[str] = []

    def _fake_urlopen(req: Any, timeout: float = 1.5) -> _FakeHTTPResponse:
        probed_urls.append(str(req.full_url))
        return _FakeHTTPResponse(healthy_payload)

    _patch_pid_alive(monkeypatch, lambda pid: str(pid).strip() != "93099")
    with patch.object(ls_discovery, "find_live_daemon_entries", return_value=daemon_entries), \
         patch.object(ls_discovery, "is_ssh_orphan_ls_pid", return_value=False), \
         patch.object(switcher_mod, "direct_urlopen", side_effect=_fake_urlopen):
        ok = mgr._wait_for_language_server_ready(
            "93099",
            "target@example.com",
            max_wait_sec=2.0,
            killed_pids={"38939"},
        )

    assert ok is True
    assert mgr._last_ready_ls_pid == "93115"
    assert probed_urls
    assert all("127.0.0.1:19315" in url for url in probed_urls)


def test_wait_for_ls_ready_respawn_skips_killed_and_ssh_orphan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTIGRAVITY_FAST_TEST", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    daemon_dir = tmp_path / ".gemini" / "antigravity" / "daemon"
    daemon_dir.mkdir(parents=True, exist_ok=True)

    mgr = AntigravityPhysicalManager(data_dir=str(tmp_path / "hub"))
    healthy_payload: Dict[str, Any] = {
        "userStatus": {
            "email": "target@example.com",
            "cascadeModelConfigData": {
                "clientModelConfigs": [{"modelId": "gemini-4-hydrogen", "label": "model-a"}]
            },
        }
    }
    bad_entries: List[Dict[str, Any]] = [
        {"pid": 38939, "httpPort": 13839, "csrfToken": "csrf-killed"},
        {"pid": 93200, "httpPort": 19320, "csrfToken": "csrf-ssh"},
    ]
    probed_urls: List[str] = []

    def _fake_urlopen(req: Any, timeout: float = 1.5) -> _FakeHTTPResponse:
        probed_urls.append(str(req.full_url))
        return _FakeHTTPResponse(healthy_payload)

    def _fake_is_ssh_orphan(pid: Any) -> bool:
        return int(str(pid).strip()) == 93200

    _patch_pid_alive(monkeypatch, lambda pid: str(pid).strip() != "93099")
    with patch.object(ls_discovery, "find_live_daemon_entries", return_value=bad_entries), \
         patch.object(ls_discovery, "is_ssh_orphan_ls_pid", side_effect=_fake_is_ssh_orphan), \
         patch.object(switcher_mod, "direct_urlopen", side_effect=_fake_urlopen):
        ok_bad = mgr._wait_for_language_server_ready(
            "93099",
            "target@example.com",
            max_wait_sec=0.35,
            killed_pids={"38939"},
        )

    assert ok_bad is False
    assert not any("13839" in url for url in probed_urls)
    assert not any("19320" in url for url in probed_urls)
    assert getattr(mgr, "_last_ready_ls_pid", "") not in ("38939", "93200")

    mixed_entries: List[Dict[str, Any]] = bad_entries + [
        {"pid": 93115, "httpPort": 19315, "csrfToken": "csrf-clean"}
    ]
    probed_urls.clear()
    with patch.object(ls_discovery, "find_live_daemon_entries", return_value=mixed_entries), \
         patch.object(ls_discovery, "is_ssh_orphan_ls_pid", side_effect=_fake_is_ssh_orphan), \
         patch.object(switcher_mod, "direct_urlopen", side_effect=_fake_urlopen):
        ok_clean = mgr._wait_for_language_server_ready(
            "93099",
            "target@example.com",
            max_wait_sec=1.5,
            killed_pids={"38939"},
        )

    assert ok_clean is True
    assert mgr._last_ready_ls_pid == "93115"
    assert probed_urls
    assert not any("13839" in url for url in probed_urls)
    assert not any("19320" in url for url in probed_urls)
    assert all("127.0.0.1:19315" in url for url in probed_urls)


def test_pre_switch_snapshot_preserves_fresh_sessions_across_failed_switch(
    tmp_path: Path,
) -> None:
    snap_path = tmp_path / "data" / "pre_switch_snapshot.json"
    snap_path.parent.mkdir(parents=True, exist_ok=True)
    brain_dir = tmp_path / "brain"
    brain_dir.mkdir(parents=True, exist_ok=True)

    mgr = AntigravitySessionRecoveryManager(
        brain_dir=str(brain_dir),
        snapshot_path=str(snap_path),
    )

    now = time.time()
    fresh_ts = now - 10.0
    fresh_doc: Dict[str, Any] = {
        "schema": 2,
        "captured_at": fresh_ts,
        "sessions": [
            {
                "session_id": "sess-1",
                "last_modified": fresh_ts,
                "last_user_prompt": "resume test",
            }
        ],
    }
    snap_path.write_text(json.dumps(fresh_doc, indent=2), encoding="utf-8")

    with patch.object(mgr, "scan_active_sessions", return_value=[]):
        preserved = mgr.pre_switch_snapshot()

    assert [s["session_id"] for s in preserved] == ["sess-1"]
    saved_fresh = json.loads(snap_path.read_text(encoding="utf-8"))
    assert [s["session_id"] for s in saved_fresh["sessions"]] == ["sess-1"]
    assert saved_fresh["captured_at"] == pytest.approx(fresh_ts, abs=0.01)

    expired_ts = now - 200.0
    expired_doc: Dict[str, Any] = {
        "schema": 2,
        "captured_at": expired_ts,
        "sessions": [
            {
                "session_id": "sess-1",
                "last_modified": expired_ts,
                "last_user_prompt": "expired test",
            }
        ],
    }
    snap_path.write_text(json.dumps(expired_doc, indent=2), encoding="utf-8")

    with patch.object(mgr, "scan_active_sessions", return_value=[]):
        cleared = mgr.pre_switch_snapshot()

    assert cleared == []
    saved_expired = json.loads(snap_path.read_text(encoding="utf-8"))
    assert saved_expired["sessions"] == []
    assert saved_expired["captured_at"] >= now - 1.0


def test_auto_ingest_aborts_when_switch_starts_mid_execution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now_ts = int(time.time())
    engine, acc_file = _make_isolated_engine(
        tmp_path,
        monkeypatch,
        {
            "alice@example.com": _make_account(
                "alice@example.com",
                refresh_token="1//rt_old",
                access_token="mock_at_old",
                expires_at=now_ts + 3600,
            )
        },
        active_email="alice@example.com",
    )

    incoming_kd: Dict[str, Any] = {
        "id_token_email": "alice@example.com",
        "oauth_channel": "legacy_10710",
        "token": {
            "access_token": "mock_at_new",
            "refresh_token": "1//rt_new",
            "expiry": _iso_from_epoch(now_ts + 3600),
            "expiry_timestamp": now_ts + 3600,
        },
    }
    switch_checks = {"count": 0}

    def _switch_starts_after_top() -> bool:
        switch_checks["count"] += 1
        return switch_checks["count"] > 1

    with patch.object(engine, "_is_any_switch_in_progress", side_effect=_switch_starts_after_top), \
         patch.object(
             credential_contract,
             "read_active_system_credential",
             return_value=(incoming_kd, "legacy_10710", "ok"),
         ), \
         patch.object(engine, "save_accounts") as mock_save, \
         patch.object(AntigravityPhysicalManager, "sync_local_credentials") as mock_sync_local, \
         patch.object(engine, "sync_from_local_language_server") as mock_sync_ls:
        res = engine.auto_ingest_system_account()

    assert res is None
    assert switch_checks["count"] >= 2
    mock_save.assert_not_called()
    mock_sync_local.assert_not_called()
    mock_sync_ls.assert_not_called()
    on_disk = json.loads(acc_file.read_text(encoding="utf-8"))
    assert on_disk["accounts"]["alice@example.com"]["refresh_token"] == "1//rt_old"


def test_sync_from_ls_aborts_on_switch_or_email_swap_mid_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now_ts = int(time.time())
    engine_a, acc_file_a = _make_isolated_engine(
        tmp_path / "case_switch_mid_summary",
        monkeypatch,
        {
            "alice@example.com": _make_account(
                "alice@example.com",
                quota_5h=0.80,
                quota_weekly=0.90,
                claude_5h=0.70,
                claude_weekly=0.85,
                expires_at=now_ts + 3600,
            )
        },
        active_email="alice@example.com",
    )

    switch_state: Dict[str, bool] = {"in_progress": False}
    future_5h = _iso_from_epoch(now_ts + 4 * 3600)
    future_wk = _iso_from_epoch(now_ts + 5 * 86400)

    def _fake_urlopen_switch(req: Any, timeout: float = 2.0) -> _FakeHTTPResponse:
        url = str(req.full_url)
        if url.endswith("/GetUserStatus"):
            return _FakeHTTPResponse(
                {
                    "userStatus": {
                        "email": "alice@example.com",
                        "cascadeModelConfigData": {
                            "clientModelConfigs": [
                                {
                                    "modelId": "gemini-4-hydrogen",
                                    "label": "Hydrogen",
                                    "quotaInfo": {"remainingFraction": 0.10, "resetTime": future_5h},
                                },
                                {
                                    "modelId": "claude-sonnet-5-5",
                                    "label": "Claude 5.5",
                                    "quotaInfo": {"remainingFraction": 0.12, "resetTime": future_5h},
                                },
                            ]
                        },
                    }
                }
            )
        switch_state["in_progress"] = True
        return _FakeHTTPResponse(
            {
                "response": {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.12, "resetTime": future_wk},
                                {"bucketId": "gemini-5h", "remainingFraction": 0.10, "resetTime": future_5h},
                            ],
                        },
                        {
                            "displayName": "Claude Models",
                            "buckets": [
                                {"bucketId": "3p-weekly", "remainingFraction": 0.15, "resetTime": future_wk},
                                {"bucketId": "3p-5h", "remainingFraction": 0.10, "resetTime": future_5h},
                            ],
                        },
                    ]
                }
            }
        )

    daemon_a: List[Dict[str, Any]] = [
        {"pid": 94001, "httpPort": 19401, "csrfToken": "csrf-a"}
    ]
    monkeypatch.setattr(
        hub_server.SwitchStateStore,
        "is_switching",
        lambda self, now_ts=None: switch_state["in_progress"],
    )
    with patch.object(engine_a, "_is_any_switch_in_progress", side_effect=lambda: switch_state["in_progress"]), \
         patch.object(ls_discovery, "find_live_daemon_entries", return_value=daemon_a), \
         patch.object(credential_contract, "direct_urlopen", side_effect=_fake_urlopen_switch), \
         patch.object(engine_a, "save_accounts") as mock_save_a:
        res_a = engine_a.sync_from_local_language_server()

    assert switch_state["in_progress"] is True
    assert res_a is False
    mock_save_a.assert_not_called()
    disk_a = json.loads(acc_file_a.read_text(encoding="utf-8"))
    assert disk_a["accounts"]["alice@example.com"]["gemini"]["quota_5h"] == pytest.approx(0.80)
    assert disk_a["accounts"]["alice@example.com"]["gemini"]["quota_weekly"] == pytest.approx(0.90)
    assert disk_a["accounts"]["alice@example.com"]["claude"]["quota_5h"] == pytest.approx(0.70)
    assert disk_a["accounts"]["alice@example.com"]["claude"]["quota_weekly"] == pytest.approx(0.85)

    # Second scenario: within 25s of last_switch_ts, second GetUserStatus swaps email
    switch_state["in_progress"] = False
    engine_b, acc_file_b = _make_isolated_engine(
        tmp_path / "case_email_swap",
        monkeypatch,
        {
            "alice@example.com": _make_account(
                "alice@example.com",
                quota_5h=0.80,
                quota_weekly=0.90,
                expires_at=now_ts + 3600,
            ),
            "bob@example.com": _make_account(
                "bob@example.com",
                quota_5h=0.50,
                quota_weekly=0.60,
                expires_at=now_ts + 3600,
            ),
        },
        active_email="bob@example.com",
        last_switch_ts=time.time() - 5.0,
        last_switch_to="bob@example.com",
    )
    status_calls = {"count": 0}

    def _fake_urlopen_swap(req: Any, timeout: float = 2.0) -> _FakeHTTPResponse:
        url = str(req.full_url)
        if url.endswith("/GetUserStatus"):
            status_calls["count"] += 1
            email_out = "bob@example.com" if status_calls["count"] == 1 else "alice@example.com"
            return _FakeHTTPResponse(
                {
                    "userStatus": {
                        "email": email_out,
                        "cascadeModelConfigData": {
                            "clientModelConfigs": [
                                {
                                    "modelId": "gemini-4-hydrogen",
                                    "label": "Hydrogen",
                                    "quotaInfo": {"remainingFraction": 0.09, "resetTime": future_5h},
                                },
                                {
                                    "modelId": "claude-sonnet-5-5",
                                    "label": "Claude 5.5",
                                    "quotaInfo": {"remainingFraction": 0.08, "resetTime": future_5h},
                                },
                            ]
                        },
                    }
                }
            )
        return _FakeHTTPResponse(
            {
                "response": {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.11, "resetTime": future_wk},
                                {"bucketId": "gemini-5h", "remainingFraction": 0.09, "resetTime": future_5h},
                            ],
                        },
                        {
                            "displayName": "Claude Models",
                            "buckets": [
                                {"bucketId": "3p-weekly", "remainingFraction": 0.12, "resetTime": future_wk},
                                {"bucketId": "3p-5h", "remainingFraction": 0.08, "resetTime": future_5h},
                            ],
                        },
                    ]
                }
            }
        )

    daemon_b: List[Dict[str, Any]] = [
        {"pid": 94002, "httpPort": 19402, "csrfToken": "csrf-b"}
    ]
    with patch.object(engine_b, "_is_any_switch_in_progress", return_value=False), \
         patch.object(ls_discovery, "find_live_daemon_entries", return_value=daemon_b), \
         patch.object(credential_contract, "direct_urlopen", side_effect=_fake_urlopen_swap), \
         patch.object(engine_b, "save_accounts") as mock_save_b:
        res_b = engine_b.sync_from_local_language_server()

    assert status_calls["count"] >= 2
    assert res_b is False
    mock_save_b.assert_not_called()
    disk_b = json.loads(acc_file_b.read_text(encoding="utf-8"))
    assert disk_b["active_email"] == "bob@example.com"
    assert disk_b["accounts"]["bob@example.com"]["gemini"]["quota_5h"] == pytest.approx(0.50)
    assert disk_b["accounts"]["bob@example.com"]["gemini"]["quota_weekly"] == pytest.approx(0.60)
    assert disk_b["accounts"]["alice@example.com"]["gemini"]["quota_5h"] == pytest.approx(0.80)
    assert disk_b["accounts"]["alice@example.com"]["gemini"]["quota_weekly"] == pytest.approx(0.90)


def test_sync_from_ls_aborts_on_aba_switch_epoch_fence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now_ts = int(time.time())
    engine, acc_file = _make_isolated_engine(
        tmp_path / "case_aba_fence",
        monkeypatch,
        {
            "a@example.com": _make_account(
                "a@example.com",
                quota_5h=0.80,
                quota_weekly=0.90,
                expires_at=now_ts + 3600,
            ),
            "b@example.com": _make_account(
                "b@example.com",
                quota_5h=0.60,
                quota_weekly=0.70,
                expires_at=now_ts + 3600,
            ),
        },
        active_email="a@example.com",
    )

    future_5h = _iso_from_epoch(now_ts + 4 * 3600)
    future_wk = _iso_from_epoch(now_ts + 5 * 86400)
    switch_completed = {"done": False}

    def _fake_urlopen_aba(req: Any, timeout: float = 2.0) -> _FakeHTTPResponse:
        url = str(req.full_url)
        if url.endswith("/GetUserStatus"):
            return _FakeHTTPResponse(
                {
                    "userStatus": {
                        "email": "a@example.com",
                        "cascadeModelConfigData": {
                            "clientModelConfigs": [
                                {
                                    "modelId": "gemini-4-hydrogen",
                                    "label": "Hydrogen",
                                    "quotaInfo": {"remainingFraction": 0.15, "resetTime": future_5h},
                                },
                            ]
                        },
                    }
                }
            )
        # Switch starts and finishes completely during the HTTP call (ABA: state is no longer "switching")
        with engine._switch_state_lock:
            engine._switch_generation += 1
        disk_now = json.loads(acc_file.read_text(encoding="utf-8"))
        disk_now["active_email"] = "b@example.com"
        disk_now["last_switch_ts"] = time.time()
        disk_now["last_switch_to"] = "b@example.com"
        acc_file.write_text(json.dumps(disk_now, ensure_ascii=False, indent=2), encoding="utf-8")
        switch_completed["done"] = True
        return _FakeHTTPResponse(
            {
                "response": {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.15, "resetTime": future_wk},
                                {"bucketId": "gemini-5h", "remainingFraction": 0.15, "resetTime": future_5h},
                            ],
                        }
                    ]
                }
            }
        )

    daemon_entries: List[Dict[str, Any]] = [
        {"pid": 94100, "httpPort": 19410, "csrfToken": "csrf-aba"}
    ]
    with patch.object(engine, "_is_any_switch_in_progress", return_value=False), \
         patch.object(ls_discovery, "find_live_daemon_entries", return_value=daemon_entries), \
         patch.object(credential_contract, "direct_urlopen", side_effect=_fake_urlopen_aba), \
         patch.object(engine, "save_accounts") as mock_save:
        res = engine.sync_from_local_language_server()

    assert switch_completed["done"] is True
    assert res is False
    mock_save.assert_not_called()
    on_disk = json.loads(acc_file.read_text(encoding="utf-8"))
    assert on_disk["active_email"] == "b@example.com"
    assert on_disk["accounts"]["a@example.com"]["gemini"]["quota_5h"] == pytest.approx(0.80)
    assert on_disk["accounts"]["a@example.com"]["gemini"]["quota_weekly"] == pytest.approx(0.90)


def test_wait_for_ls_ready_pid_wraparound_and_incomplete_entry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTIGRAVITY_FAST_TEST", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    daemon_dir = tmp_path / ".gemini" / "antigravity" / "daemon"
    daemon_dir.mkdir(parents=True, exist_ok=True)

    mgr = AntigravityPhysicalManager(data_dir=str(tmp_path / "hub"))
    healthy_payload: Dict[str, Any] = {
        "userStatus": {
            "email": "target@example.com",
            "cascadeModelConfigData": {
                "clientModelConfigs": [{"modelId": "gemini-4-hydrogen", "label": "model-a"}]
            },
        }
    }
    probed_urls: List[str] = []

    def _fake_urlopen(req: Any, timeout: float = 1.5) -> _FakeHTTPResponse:
        probed_urls.append(str(req.full_url))
        return _FakeHTTPResponse(healthy_payload)

    _patch_pid_alive(monkeypatch, lambda pid: str(pid).strip() != "99990")

    # Incomplete candidate missing httpPort/csrfToken must be skipped without mutating state
    incomplete_entries: List[Dict[str, Any]] = [
        {"pid": 100},
    ]
    with patch.object(ls_discovery, "find_live_daemon_entries", return_value=incomplete_entries), \
         patch.object(ls_discovery, "is_ssh_orphan_ls_pid", return_value=False), \
         patch.object(switcher_mod, "direct_urlopen", side_effect=_fake_urlopen):
        ok_inc = mgr._wait_for_language_server_ready(
            "99990",
            "target@example.com",
            max_wait_sec=0.35,
            killed_pids={"38939"},
        )

    assert ok_inc is False
    assert getattr(mgr, "_last_ready_ls_pid", "") == "99990"
    assert probed_urls == []

    # PID wraparound: daemon entries newest-first [120 (newest, valid), 99985 (older, valid)]
    wrap_entries: List[Dict[str, Any]] = [
        {"pid": 100, "httpPort": 0, "csrfToken": ""},
        {"pid": 120, "httpPort": 10120, "csrfToken": "csrf-120"},
        {"pid": 99985, "httpPort": 19985, "csrfToken": "csrf-99985"},
    ]
    probed_urls.clear()
    with patch.object(ls_discovery, "find_live_daemon_entries", return_value=wrap_entries), \
         patch.object(ls_discovery, "is_ssh_orphan_ls_pid", return_value=False), \
         patch.object(switcher_mod, "direct_urlopen", side_effect=_fake_urlopen):
        ok_wrap = mgr._wait_for_language_server_ready(
            "99990",
            "target@example.com",
            max_wait_sec=2.0,
            killed_pids={"38939"},
        )

    assert ok_wrap is True
    assert mgr._last_ready_ls_pid == "120"
    assert probed_urls
    assert all("127.0.0.1:10120" in url for url in probed_urls)
    assert not any("19985" in url for url in probed_urls)


def test_pre_switch_snapshot_merge_hardening(tmp_path: Path) -> None:
    snap_path = tmp_path / "data" / "pre_switch_snapshot.json"
    snap_path.parent.mkdir(parents=True, exist_ok=True)
    brain_dir = tmp_path / "brain"
    brain_dir.mkdir(parents=True, exist_ok=True)

    mgr = AntigravitySessionRecoveryManager(
        brain_dir=str(brain_dir),
        snapshot_path=str(snap_path),
    )

    # 1. Future old_ts must be ignored
    now = time.time()
    future_doc: Dict[str, Any] = {
        "schema": 2,
        "captured_at": now + 3600.0,
        "sessions": [
            {
                "session_id": "sess-future",
                "last_modified": now + 3600.0,
                "last_user_prompt": "future test",
            }
        ],
    }
    snap_path.write_text(json.dumps(future_doc, indent=2), encoding="utf-8")
    with patch.object(mgr, "scan_active_sessions", return_value=[]):
        res_future = mgr.pre_switch_snapshot()
    assert res_future == []
    saved_future = json.loads(snap_path.read_text(encoding="utf-8"))
    assert saved_future["sessions"] == []
    assert saved_future["captured_at"] <= time.time() + 5.0

    # 2. NaN / bool last_modified must not crash sorting
    old_ts = now - 10.0
    weird_doc: Dict[str, Any] = {
        "schema": 2,
        "captured_at": old_ts,
        "sessions": [
            {"session_id": "sess-nan", "last_modified": float("nan"), "last_user_prompt": "nan"},
            {"session_id": "sess-bool", "last_modified": True, "last_user_prompt": "bool"},
            {"session_id": "sess-ok", "last_modified": old_ts, "last_user_prompt": "ok"},
        ],
    }
    snap_path.write_text(json.dumps(weird_doc, indent=2, allow_nan=True), encoding="utf-8")
    with patch.object(mgr, "scan_active_sessions", return_value=[]):
        res_weird = mgr.pre_switch_snapshot()
    assert {s["session_id"] for s in res_weird} == {"sess-nan", "sess-bool", "sess-ok"}

    # 3. Switch #2 with non-empty live sessions keeps captured_at at now_ts (not aged to old_ts)
    prev_ts = time.time() - 30.0
    prev_doc: Dict[str, Any] = {
        "schema": 2,
        "captured_at": prev_ts,
        "sessions": [
            {"session_id": "sess-old", "last_modified": prev_ts, "last_user_prompt": "old"},
        ],
    }
    snap_path.write_text(json.dumps(prev_doc, indent=2), encoding="utf-8")
    before_sw2 = time.time()
    live_sw2 = [
        {"session_id": "sess-new", "last_modified": before_sw2, "last_user_prompt": "new"},
    ]
    with patch.object(mgr, "scan_active_sessions", return_value=live_sw2):
        res_sw2 = mgr.pre_switch_snapshot()
    assert {s["session_id"] for s in res_sw2} == {"sess-new", "sess-old"}
    saved_sw2 = json.loads(snap_path.read_text(encoding="utf-8"))
    assert saved_sw2["captured_at"] >= before_sw2 - 0.5
    assert saved_sw2["captured_at"] > prev_ts + 10.0
