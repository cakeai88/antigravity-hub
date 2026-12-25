#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v5.9.5 GD-9: 配额同窗口防回弹、本地 LS 交叉核验、并发合并隔离与 AGX-3 防串号测试。"""

import datetime
import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from core import credential_contract
from core.antiban import is_stale_same_window_regression
from core.credential_contract import (
    ActiveSystemCredential,
    OAUTH_CHANNEL_LEGACY_10710,
)
from core.fleet_sync import merge_synced_account_state
from hub import server as hub_server


def _iso_from_epoch(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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


class _FakeJsonResp:
    def __init__(self, obj):
        self._raw = json.dumps(obj).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_is_stale_same_window_regression_cases():
    now = 1_800_000_000.0
    active_rst = _iso_from_epoch(now + 3600)
    next_window_rst = _iso_from_epoch(now + 6 * 3600)
    expired_rst = _iso_from_epoch(now - 60)

    # Same active future window upward bounce -> True
    assert is_stale_same_window_regression(0.61, active_rst, 0.85, active_rst, now_ts=now) is True
    # Same active future window downward consumption -> False
    assert is_stale_same_window_regression(0.61, active_rst, 0.55, active_rst, now_ts=now) is False
    # Window switch (beyond tolerance or old expired) -> False
    assert is_stale_same_window_regression(0.61, active_rst, 0.85, next_window_rst, now_ts=now) is False
    assert is_stale_same_window_regression(0.61, expired_rst, 0.85, active_rst, now_ts=now) is False
    # Global or full reset (>= 0.98) gated by allow_zero_recovery
    assert is_stale_same_window_regression(0.61, active_rst, 0.99, active_rst, now_ts=now, allow_zero_recovery=True) is False
    assert is_stale_same_window_regression(0.61, active_rst, 0.999998, active_rst, now_ts=now, allow_zero_recovery=False) is True
    assert is_stale_same_window_regression(0.0, active_rst, 1.0, active_rst, now_ts=now, allow_zero_recovery=False) is True
    assert is_stale_same_window_regression(0.0, active_rst, 1.0, active_rst, now_ts=now, allow_zero_recovery=True) is False
    # Zero recovery control
    assert is_stale_same_window_regression(0.0, active_rst, 0.85, active_rst, now_ts=now, allow_zero_recovery=False) is True
    assert is_stale_same_window_regression(0.0, active_rst, 0.85, active_rst, now_ts=now, allow_zero_recovery=True) is False


def test_sync_from_ls_blocks_stale_summary_bounce(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)

    accounts_map = {
        "alice@example.com": {
            "email": "alice@example.com",
            "refresh_token": "1//rt_alice",
            "has_5h": True,
            "last_quota_source": "live_api",
            "last_refreshed_ts": int(now),
            "gemini": {
                "quota_5h": 0.61,
                "quota_weekly": 0.70,
                "reset_time_5h": rst_5h,
                "reset_time_weekly": rst_w,
                "reset_time": rst_w,
            },
            "claude": {
                "quota_5h": 0.60,
                "quota_weekly": 0.80,
                "reset_time_5h": rst_5h,
                "reset_time_weekly": rst_w,
                "reset_time": rst_w,
            },
        }
    }
    engine, _ = _make_isolated_engine(tmp_path, monkeypatch, accounts_map=accounts_map, active_email="alice@example.com")
    # Ensure initial RetrieveUserQuotaSummary uses forceRefresh=false
    engine._last_ls_force_ts = now

    def _fake_urlopen(req, timeout=3):
        url = req.full_url
        if "GetUserStatus" in url:
            return _FakeJsonResp({
                "userStatus": {
                    "email": "alice@example.com",
                    "cascadeModelConfigData": {
                        "clientModelConfigs": [
                            {
                                "modelId": "gemini-4-hydrogen",
                                "label": "Gemini 4 Hydrogen",
                                "quotaInfo": {"remainingFraction": 0.61, "resetTime": rst_5h},
                            }
                        ]
                    },
                }
            })
        if "RetrieveUserQuotaSummary" in url:
            return _FakeJsonResp({
                "response": {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {"bucketId": "gemini-5h", "remainingFraction": 0.85, "resetTime": rst_5h},
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.90, "resetTime": rst_w},
                            ],
                        }
                    ]
                }
            })
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen)
    with patch("core.ls_discovery.find_live_daemon_entries", return_value=[{"pid": 1234, "httpPort": 45678, "csrfToken": "tok"}]):
        engine.sync_from_local_language_server()

    saved = engine.load_accounts()["accounts"]["alice@example.com"]
    assert saved["gemini"]["quota_5h"] == pytest.approx(0.61)
    assert saved["gemini"]["quota_weekly"] == pytest.approx(0.70)


def test_sync_from_ls_cross_checks_get_user_status_and_clamps_5h(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)

    accounts_map = {
        "alice@example.com": {
            "email": "alice@example.com",
            "refresh_token": "1//rt_alice",
            "has_5h": True,
            "last_quota_source": "local_ls",
            "last_refreshed_ts": int(now - 30),
            "gemini": {
                "quota_5h": 0.85,
                "quota_weekly": 0.90,
                "reset_time_5h": rst_5h,
                "reset_time_weekly": rst_w,
                "reset_time": rst_w,
            },
            "claude": {
                "quota_5h": 0.85,
                "quota_weekly": 0.90,
                "reset_time_5h": rst_5h,
                "reset_time_weekly": rst_w,
                "reset_time": rst_w,
            },
        }
    }
    engine, _ = _make_isolated_engine(tmp_path, monkeypatch, accounts_map=accounts_map, active_email="alice@example.com")
    # 120s ago: initial poll uses forceRefresh=false (< 300s), while on-demand retry (>= 60s) is eligible
    engine._last_ls_force_ts = now - 120.0
    force_calls = {"n": 0}

    def _fake_urlopen(req, timeout=3):
        url = req.full_url
        body = req.data.decode("utf-8") if isinstance(req.data, (bytes, bytearray)) else ""
        if "GetUserStatus" in url:
            return _FakeJsonResp({
                "userStatus": {
                    "email": "alice@example.com",
                    "cascadeModelConfigData": {
                        "clientModelConfigs": [
                            {
                                "modelId": "gemini-4-hydrogen",
                                "label": "Gemini 4 Hydrogen",
                                "quotaInfo": {"remainingFraction": 0.62, "resetTime": rst_5h},
                            }
                        ]
                    },
                }
            })
        if "RetrieveUserQuotaSummary" in url:
            if '"forcerefresh": true' in body.lower():
                force_calls["n"] += 1
                return _FakeJsonResp({
                    "response": {
                        "groups": [
                            {
                                "displayName": "Gemini Models",
                                "buckets": [
                                    {"bucketId": "gemini-5h", "remainingFraction": 0.62, "resetTime": rst_5h},
                                    {"bucketId": "gemini-weekly", "remainingFraction": 0.88, "resetTime": rst_w},
                                ],
                            }
                        ]
                    }
                })
            return _FakeJsonResp({
                "response": {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {"bucketId": "gemini-5h", "remainingFraction": 0.85, "resetTime": rst_5h},
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.90, "resetTime": rst_w},
                            ],
                        }
                    ]
                }
            })
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen)
    with patch("core.ls_discovery.find_live_daemon_entries", return_value=[{"pid": 1234, "httpPort": 45678, "csrfToken": "tok"}]):
        engine.sync_from_local_language_server()

    assert force_calls["n"] == 1
    saved = engine.load_accounts()["accounts"]["alice@example.com"]
    assert saved["gemini"]["quota_5h"] <= 0.62


def test_sync_from_ls_only_merges_touched_emails_preserving_concurrent_updates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)

    accounts_map = {
        "alice@example.com": {
            "email": "alice@example.com",
            "refresh_token": "1//rt_alice",
            "has_5h": True,
            "gemini": {"quota_5h": 0.80, "quota_weekly": 0.90, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 0.80, "quota_weekly": 0.90, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        },
        "bob@example.com": {
            "email": "bob@example.com",
            "refresh_token": "1//rt_bob",
            "has_5h": True,
            "gemini": {"quota_5h": 0.90, "quota_weekly": 0.95, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 0.90, "quota_weekly": 0.95, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        },
    }
    engine, acc_file = _make_isolated_engine(
        tmp_path, monkeypatch, accounts_map=accounts_map, active_email="alice@example.com"
    )
    engine._last_ls_force_ts = now
    concurrent_done = {"flag": False}

    def _fake_urlopen(req, timeout=3):
        url = req.full_url
        if "GetUserStatus" in url:
            # Simulate concurrent refresh updating bob@example.com on disk while LS sync is in flight
            if not concurrent_done["flag"]:
                concurrent_done["flag"] = True
                disk_data = json.loads(acc_file.read_text(encoding="utf-8"))
                disk_data["accounts"]["bob@example.com"]["gemini"]["quota_5h"] = 0.40
                disk_data["accounts"]["bob@example.com"]["last_refreshed_ts"] = int(now + 5)
                acc_file.write_text(json.dumps(disk_data, ensure_ascii=False, indent=2), encoding="utf-8")
                engine._cached_accounts_data = None
            return _FakeJsonResp({
                "userStatus": {
                    "email": "alice@example.com",
                    "cascadeModelConfigData": {
                        "clientModelConfigs": [
                            {
                                "modelId": "gemini-4-hydrogen",
                                "label": "Gemini 4 Hydrogen",
                                "quotaInfo": {"remainingFraction": 0.72, "resetTime": rst_5h},
                            }
                        ]
                    },
                }
            })
        if "RetrieveUserQuotaSummary" in url:
            return _FakeJsonResp({
                "response": {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {"bucketId": "gemini-5h", "remainingFraction": 0.72, "resetTime": rst_5h},
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.88, "resetTime": rst_w},
                            ],
                        }
                    ]
                }
            })
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen)
    with patch("core.ls_discovery.find_live_daemon_entries", return_value=[{"pid": 1234, "httpPort": 45678, "csrfToken": "tok"}]):
        engine.sync_from_local_language_server()

    reloaded = json.loads(acc_file.read_text(encoding="utf-8"))["accounts"]
    assert reloaded["alice@example.com"]["gemini"]["quota_5h"] == pytest.approx(0.72)
    assert reloaded["bob@example.com"]["gemini"]["quota_5h"] == pytest.approx(0.40)


def test_fleet_sync_merge_blocks_stale_same_window_regression_and_accepts_lower_or_new_window():
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_next = _iso_from_epoch(now + 9 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)

    # 1. Stale remote 0.85 in same window must not overwrite local 0.61
    local_acc = {
        "last_refreshed_ts": int(now - 10),
        "gemini": {"quota_5h": 0.61, "quota_weekly": 0.70, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        "claude": {"quota_5h": 0.61, "quota_weekly": 0.70, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
    }
    remote_stale = {
        "last_refreshed_ts": int(now),
        "gemini": {"quota_5h": 0.85, "quota_weekly": 0.85, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        "claude": {"quota_5h": 0.85, "quota_weekly": 0.85, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
    }
    merge_synced_account_state(local_acc, remote_stale)
    assert local_acc["gemini"]["quota_5h"] == pytest.approx(0.61)
    assert local_acc["gemini"]["quota_weekly"] == pytest.approx(0.70)

    # 2. Stale remote 0.85 in same window must not resurrect exhausted 0.0
    local_zero = {
        "last_refreshed_ts": int(now - 10),
        "gemini": {"quota_5h": 0.0, "quota_weekly": 0.70, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
    }
    merge_synced_account_state(local_zero, remote_stale)
    assert local_zero["gemini"]["quota_5h"] == pytest.approx(0.0)

    # 3. Lower value in same window is accepted
    remote_lower = {
        "last_refreshed_ts": int(now + 5),
        "gemini": {"quota_5h": 0.50, "quota_weekly": 0.65, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
    }
    merge_synced_account_state(local_acc, remote_lower)
    assert local_acc["gemini"]["quota_5h"] == pytest.approx(0.50)
    assert local_acc["gemini"]["quota_weekly"] == pytest.approx(0.65)

    # 4. New reset window is accepted even if higher
    remote_new_win = {
        "last_refreshed_ts": int(now + 10),
        "gemini": {"quota_5h": 0.95, "quota_weekly": 0.65, "reset_time_5h": rst_next, "reset_time_weekly": rst_w},
    }
    merge_synced_account_state(local_acc, remote_new_win)
    assert local_acc["gemini"]["quota_5h"] == pytest.approx(0.95)
    assert local_acc["gemini"]["reset_time_5h"] == rst_next


def test_auto_ingest_never_falls_back_to_google_accounts_json_active(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    engine, _ = _make_isolated_engine(tmp_path, monkeypatch, accounts_map={}, active_email="")
    google_acc_file = tmp_path / "google_accounts.json"
    google_acc_file.write_text(json.dumps({"active": "victim@example.com"}), encoding="utf-8")
    monkeypatch.setattr(hub_server, "GOOGLE_ACCOUNTS_PATH", str(google_acc_file))

    # System credential has no id_token_email
    cred_no_email = ActiveSystemCredential(
        {"access_token": "ya29.unverified", "refresh_token": "1//rt_unverified"},
        OAUTH_CHANNEL_LEGACY_10710,
        "OK",
    )
    monkeypatch.setattr(credential_contract, "read_active_system_credential", lambda *a, **kw: cred_no_email)

    def _fail_tokeninfo(*args, **kwargs):
        raise OSError("tokeninfo unavailable")

    monkeypatch.setattr(hub_server.urllib.request, "urlopen", _fail_tokeninfo)

    res = engine.auto_ingest_system_account()
    assert res is None
    assert "victim@example.com" not in engine.load_accounts()["accounts"]


def test_ls_sync_force_refresh_persists_recovery_over_disk_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)

    accounts_map = {
        "alice@example.com": {
            "email": "alice@example.com",
            "pro": True,
            "last_refreshed_ts": int(now - 60),
            "gemini": {"quota_5h": 0.0, "quota_weekly": 0.80, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        }
    }
    engine, acc_file = _make_isolated_engine(tmp_path, monkeypatch, accounts_map, active_email="alice@example.com")
    engine._last_ls_force_ts = 0.0

    def _fake_urlopen(req, timeout=3):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "GetUserStatus" in url:
            return _FakeJsonResp({
                "userStatus": {
                    "email": "alice@example.com",
                    "cascadeModelConfigData": {
                        "clientModelConfigs": [
                            {
                                "label": "Gemini 3.1 Pro (High)",
                                "quotaInfo": {"remainingFraction": 1.0, "resetTime": rst_5h},
                            }
                        ]
                    },
                }
            })
        if "RetrieveUserQuotaSummary" in url:
            body = json.loads((req.data or b"{}").decode("utf-8"))
            assert body.get("forceRefresh") is True
            return _FakeJsonResp({
                "response": {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {"bucketId": "gemini-5h", "remainingFraction": 1.0, "resetTime": rst_5h},
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.80, "resetTime": rst_w},
                            ],
                        }
                    ]
                }
            })
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen)
    with patch("core.ls_discovery.find_live_daemon_entries", return_value=[{"pid": 1234, "httpPort": 45678, "csrfToken": "tok"}]):
        engine.sync_from_local_language_server()

    reloaded = json.loads(acc_file.read_text(encoding="utf-8"))["accounts"]
    assert reloaded["alice@example.com"]["gemini"]["quota_5h"] == pytest.approx(1.0)


def test_refresh_worker_persists_recovery_unless_disk_advanced(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)

    # Case 1: No concurrent disk write (disk_advanced=False) -> authoritative 1.0 recovery persists
    accounts_map_1 = {
        "alice@example.com": {
            "email": "alice@example.com",
            "pro": True,
            "last_refreshed_ts": int(now - 60),
            "gemini": {"quota_5h": 0.0, "quota_weekly": 0.80, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        }
    }
    engine1, acc_file1 = _make_isolated_engine(tmp_path / "case1", monkeypatch, accounts_map_1, active_email="alice@example.com")

    def _fake_refresh_ok(email, acc, probe_meta=False, ignore_validation_cooldown=False):
        acc["gemini"]["quota_5h"] = 1.0
        acc["gemini"]["reset_time_5h"] = rst_5h
        acc["last_refreshed_ts"] = int(now)
        acc["last_quota_source"] = "live_api"
        return True

    monkeypatch.setattr(engine1, "refresh_single_account_quota", _fake_refresh_ok)
    engine1._run_refresh_job(
        "job1",
        [("alice@example.com", json.loads(json.dumps(accounts_map_1["alice@example.com"])))],
        mode="all",
        ignore_validation_cooldown=False,
        probe_meta=False,
    )
    reloaded1 = json.loads(acc_file1.read_text(encoding="utf-8"))["accounts"]
    assert reloaded1["alice@example.com"]["gemini"]["quota_5h"] == pytest.approx(1.0)

    # Case 2: Concurrent disk write advanced last_refreshed_ts with lower 0.40 -> must preserve 0.40
    accounts_map_2 = {
        "alice@example.com": {
            "email": "alice@example.com",
            "pro": True,
            "last_refreshed_ts": int(now - 60),
            "gemini": {"quota_5h": 0.60, "quota_weekly": 0.80, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        }
    }
    engine2, acc_file2 = _make_isolated_engine(tmp_path / "case2", monkeypatch, accounts_map_2, active_email="alice@example.com")

    def _fake_refresh_with_concurrent_disk_drop(email, acc, probe_meta=False, ignore_validation_cooldown=False):
        # Simulate another writer persisting newer lower 0.40 to disk while refresh is in flight
        disk_payload = json.loads(acc_file2.read_text(encoding="utf-8"))
        disk_payload["accounts"]["alice@example.com"]["gemini"]["quota_5h"] = 0.40
        disk_payload["accounts"]["alice@example.com"]["last_refreshed_ts"] = int(now + 10)
        acc_file2.write_text(json.dumps(disk_payload), encoding="utf-8")
        acc["gemini"]["quota_5h"] = 1.0
        acc["gemini"]["reset_time_5h"] = rst_5h
        acc["last_refreshed_ts"] = int(now)
        acc["last_quota_source"] = "live_api"
        return True

    monkeypatch.setattr(engine2, "refresh_single_account_quota", _fake_refresh_with_concurrent_disk_drop)
    engine2._run_refresh_job(
        "job2",
        [("alice@example.com", json.loads(json.dumps(accounts_map_2["alice@example.com"])))],
        mode="all",
        ignore_validation_cooldown=False,
        probe_meta=False,
    )
    reloaded2 = json.loads(acc_file2.read_text(encoding="utf-8"))["accounts"]
    assert reloaded2["alice@example.com"]["gemini"]["quota_5h"] == pytest.approx(0.40)
