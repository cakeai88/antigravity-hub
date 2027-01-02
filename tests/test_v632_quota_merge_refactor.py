#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6.3.2 配额合并 SSOT (core.quota_merge) 重构与端到端防回弹回归测试。"""

import copy
import datetime
import json
import time
from pathlib import Path
from typing import Any, Dict, Optional
from unittest.mock import patch

import pytest

from core import credential_contract
from core.fleet_sync import merge_synced_account_state, sanitize_v1_inbound_state
from core.quota_merge import (
    PEER_REFILL_SKEW_SEC,
    REFILL_STAMP_COOLDOWN_SEC,
    SOURCE_LIVE_API,
    SOURCE_LS_CACHED,
    SOURCE_LS_FORCE,
    SOURCE_LS_REALTIME,
    SOURCE_PEER_SYNC,
    clamp_refill_ts,
    clamp_refill_timestamps_recursive,
    merge_account_quotas,
    merge_quota_bucket,
    reconcile_metric,
)
from hub import server as hub_server


def _iso_from_epoch(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _make_isolated_engine(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    accounts_map: Optional[Dict[str, Any]] = None,
    active_email: str = "",
):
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
    monkeypatch.setattr(hub_server, "WARMUP_SCHEDULE_PATH", str(tmp_path / "no_warmup_schedule.json"))
    engine = hub_server.HubEngine()
    engine._cached_accounts_data = payload
    return engine, acc_file


class _FakeJsonResp:
    def __init__(self, obj: Any):
        self._raw = json.dumps(obj).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_01_reconcile_metric_live_api_midwindow_and_cooldown():
    now = 1_800_000_000.0
    rst_w = _iso_from_epoch(now + 5 * 86400)

    # Same future window 0.0138 -> 0.8899 (mid-window refill scenario) allowed even when recent_local_ls=True
    accepted, stamp = reconcile_metric(
        0.0138,
        rst_w,
        0.8899,
        rst_w,
        source=SOURCE_LIVE_API,
        now_ts=now,
        old_refill_ts=0,
        prev_obs_ts=now - 10,
        recent_local_ls=True,
        is_weekly=True,
    )
    assert accepted is True
    assert stamp == int(now)

    # Inside 300s cooldown window, another significant jump is allowed without bumping the stamp
    later_in_cd = now + REFILL_STAMP_COOLDOWN_SEC - 10
    accepted_cd, stamp_cd = reconcile_metric(
        0.20,
        rst_w,
        0.90,
        rst_w,
        source=SOURCE_LIVE_API,
        now_ts=later_in_cd,
        old_refill_ts=stamp,
        prev_obs_ts=now,
        recent_local_ls=True,
        is_weekly=True,
    )
    assert accepted_cd is True
    assert stamp_cd == stamp

    # Once cooldown expires (>= 300s), the refill stamp advances to current epoch
    after_cd = now + REFILL_STAMP_COOLDOWN_SEC
    accepted_after, stamp_after = reconcile_metric(
        0.20,
        rst_w,
        0.90,
        rst_w,
        source=SOURCE_LIVE_API,
        now_ts=after_cd,
        old_refill_ts=stamp,
        prev_obs_ts=later_in_cd,
        recent_local_ls=True,
        is_weekly=True,
    )
    assert accepted_after is True
    assert stamp_after == int(after_cd)


def test_02_reconcile_metric_ls_force_threshold():
    now = 1_800_000_000.0
    rst_w = _iso_from_epoch(now + 5 * 86400)
    old_stamp = int(now - 600)

    # Marginal stale cache bounce (+0.02) rejected
    accepted_small, stamp_small = reconcile_metric(
        0.70,
        rst_w,
        0.72,
        rst_w,
        source=SOURCE_LS_FORCE,
        now_ts=now,
        old_refill_ts=old_stamp,
        is_weekly=True,
    )
    assert accepted_small is False
    assert stamp_small == old_stamp

    # Significant refill (0.0138 -> 0.8899) accepted and stamped
    accepted_big, stamp_big = reconcile_metric(
        0.0138,
        rst_w,
        0.8899,
        rst_w,
        source=SOURCE_LS_FORCE,
        now_ts=now,
        old_refill_ts=old_stamp,
        is_weekly=True,
    )
    assert accepted_big is True
    assert stamp_big == int(now)


def test_03_reconcile_metric_ls_cached_and_realtime_reject_upward_bounce():
    now = 1_800_000_000.0
    rst_w = _iso_from_epoch(now + 5 * 86400)
    old_stamp = int(now - 500)

    for src in (SOURCE_LS_CACHED, SOURCE_LS_REALTIME):
        for old_v, new_v in ((0.70, 0.85), (0.0138, 0.8899), (0.0, 1.0)):
            accepted, stamp = reconcile_metric(
                old_v,
                rst_w,
                new_v,
                rst_w,
                source=src,
                now_ts=now,
                old_refill_ts=old_stamp,
                is_weekly=True,
            )
            assert accepted is False
            assert stamp == old_stamp

        # Downward consumption in same active window remains allowed
        accepted_down, stamp_down = reconcile_metric(
            0.70,
            rst_w,
            0.55,
            rst_w,
            source=src,
            now_ts=now,
            old_refill_ts=old_stamp,
            is_weekly=True,
        )
        assert accepted_down is True
        assert stamp_down == old_stamp


def test_04_reconcile_metric_peer_sync_skew_and_anti_forge():
    now = 1_800_000_000.0
    rst_w = _iso_from_epoch(now + 5 * 86400)
    old_stamp = int(now - 200)

    # Reject new_refill_ts <= old_refill_ts + PEER_REFILL_SKEW_SEC
    for bad_stamp in (0, old_stamp, old_stamp + 15, old_stamp + PEER_REFILL_SKEW_SEC):
        accepted, stamp = reconcile_metric(
            0.20,
            rst_w,
            0.90,
            rst_w,
            source=SOURCE_PEER_SYNC,
            now_ts=now,
            old_refill_ts=old_stamp,
            new_refill_ts=bad_stamp,
            is_weekly=True,
        )
        assert accepted is False
        assert stamp == old_stamp

    # Clamp forged future timestamps to now + PEER_REFILL_SKEW_SEC (and negative to 0)
    assert clamp_refill_ts(int(now) + 99999, now) == int(now) + PEER_REFILL_SKEW_SEC
    assert clamp_refill_ts(-10, now) == 0

    # Forged future stamp cannot bypass anti-bounce when old_stamp is near now
    near_now_old = int(now + 5)
    accepted_forged, stamp_forged = reconcile_metric(
        0.20,
        rst_w,
        0.90,
        rst_w,
        source=SOURCE_PEER_SYNC,
        now_ts=now,
        old_refill_ts=near_now_old,
        new_refill_ts=int(now) + 99999,
        is_weekly=True,
    )
    assert accepted_forged is False
    assert stamp_forged == near_now_old

    # Valid stamp strictly greater than old + 30 (and within now + 30) is accepted
    valid_stamp = old_stamp + PEER_REFILL_SKEW_SEC + 1
    accepted_ok, stamp_ok = reconcile_metric(
        0.20,
        rst_w,
        0.90,
        rst_w,
        source=SOURCE_PEER_SYNC,
        now_ts=now,
        old_refill_ts=old_stamp,
        new_refill_ts=valid_stamp,
        is_weekly=True,
    )
    assert accepted_ok is True
    assert stamp_ok == valid_stamp


def test_05_sanitize_v1_inbound_state_strips_refill_stamps():
    raw_v1 = {
        "email": "peer@example.com",
        "weekly_refill_ts": 1_800_000_500,
        "h5_refill_ts": 1_800_000_500,
        "gemini": {
            "quota_weekly": 0.92,
            "quota_5h": 0.88,
            "weekly_refill_ts": 1_800_000_500,
            "h5_refill_ts": 1_800_000_500,
        },
        "claude": {
            "quota_weekly": 0.80,
            "quota_5h": 0.75,
            "weekly_refill_ts": 1_800_000_500,
            "h5_refill_ts": 1_800_000_500,
        },
        "gemini4": {
            "quota_weekly": 0.70,
            "weekly_refill_ts": 1_800_000_500,
        },
    }
    cleaned = sanitize_v1_inbound_state(raw_v1)

    assert "weekly_refill_ts" not in cleaned
    assert "h5_refill_ts" not in cleaned
    for bkt in ("gemini", "claude", "gemini4"):
        assert "weekly_refill_ts" not in cleaned[bkt]
        assert "h5_refill_ts" not in cleaned[bkt]
    assert cleaned["gemini"]["quota_weekly"] == pytest.approx(0.92)
    assert cleaned["claude"]["quota_5h"] == pytest.approx(0.75)
    assert cleaned["gemini4"]["quota_weekly"] == pytest.approx(0.70)


def test_06_e2e_midwindow_refresh_and_job_persists_refill(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    email = "demo_pro@example.com"

    accounts_map = {
        email: {
            "email": email,
            "id": "acc_demo_pro",
            "refresh_token": "mock_rt_demo_pro",
            "pro": True,
            "has_5h": True,
            "claude_models": ["claude-opus-4-6"],
            "claude_version": "4.6",
            "_region_checked_ts": int(now),
            "_paid_tier_checked_ts": int(now),
            "last_quota_source": "local_ls",
            "last_refreshed_ts": int(now - 10),
            "gemini": {
                "quota_5h": 0.50,
                "quota_weekly": 0.0138,
                "reset_time_5h": rst_5h,
                "reset_time_weekly": rst_w,
                "reset_time": rst_w,
            },
            "claude": {
                "quota_5h": 0.90,
                "quota_weekly": 0.90,
                "reset_time_5h": rst_5h,
                "reset_time_weekly": rst_w,
                "reset_time": rst_w,
            },
        }
    }
    engine, acc_file = _make_isolated_engine(tmp_path, monkeypatch, accounts_map=accounts_map, active_email=email)
    monkeypatch.setattr(engine, "ensure_fresh_token", lambda acc, force=False: ("mock_at_demo", False))
    monkeypatch.setattr(engine, "_sync_antigravity_tools_cache", lambda *a, **kw: None)
    monkeypatch.setattr(
        engine,
        "fetch_live_quota",
        lambda at, proxy_url="": (
            {"gemini-weekly": 0.8899, "gemini-5h": 0.50, "3p-weekly": 0.90, "3p-5h": 0.90},
            {"gemini-weekly": rst_w, "gemini-5h": rst_5h, "3p-weekly": rst_w, "3p-5h": rst_5h},
            None,
        ),
    )

    target_copy = copy.deepcopy(accounts_map[email])
    engine._run_refresh_job(
        "job_demo_pro",
        [(email, target_copy)],
        mode="all",
        ignore_validation_cooldown=False,
        probe_meta=False,
    )

    reloaded = json.loads(acc_file.read_text(encoding="utf-8"))["accounts"][email]
    assert reloaded["gemini"]["quota_weekly"] == pytest.approx(0.8899)
    assert int(reloaded["gemini"].get("weekly_refill_ts") or 0) > 0


def test_07_run_refresh_job_disk_advanced_and_ok_false_anti_bounce(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    email = "alice@example.com"

    # Case A: disk_advanced=True blocks stale 1.0 over concurrent disk 0.40
    accounts_a = {
        email: {
            "email": email,
            "pro": True,
            "last_refreshed_ts": int(now - 60),
            "gemini": {"quota_5h": 0.60, "quota_weekly": 0.80, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        }
    }
    engine_a, acc_file_a = _make_isolated_engine(tmp_path / "case_a", monkeypatch, accounts_a, active_email=email)

    def _fake_refresh_disk_adv(em, acc, probe_meta=False, ignore_validation_cooldown=False):
        disk_payload = json.loads(acc_file_a.read_text(encoding="utf-8"))
        disk_payload["accounts"][em]["gemini"]["quota_5h"] = 0.40
        disk_payload["accounts"][em]["last_refreshed_ts"] = int(now + 10)
        acc_file_a.write_text(json.dumps(disk_payload), encoding="utf-8")
        engine_a._cached_accounts_data = None
        acc["gemini"]["quota_5h"] = 1.0
        acc["gemini"]["reset_time_5h"] = rst_5h
        acc["last_refreshed_ts"] = int(now)
        acc["last_quota_source"] = "live_api"
        return True

    monkeypatch.setattr(engine_a, "refresh_single_account_quota", _fake_refresh_disk_adv)
    engine_a._run_refresh_job(
        "job_adv",
        [(email, copy.deepcopy(accounts_a[email]))],
        mode="all",
        ignore_validation_cooldown=False,
        probe_meta=False,
    )
    saved_a = json.loads(acc_file_a.read_text(encoding="utf-8"))["accounts"][email]
    assert saved_a["gemini"]["quota_5h"] == pytest.approx(0.40)

    # Case B: ok=False with disk_advanced=False still routes through anti-bounce merge (SOURCE_LS_CACHED)
    accounts_b = {
        email: {
            "email": email,
            "pro": True,
            "last_refreshed_ts": int(now - 60),
            "gemini": {"quota_5h": 0.40, "quota_weekly": 0.50, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        }
    }
    engine_b, acc_file_b = _make_isolated_engine(tmp_path / "case_b", monkeypatch, accounts_b, active_email=email)

    def _fake_refresh_fail(em, acc, probe_meta=False, ignore_validation_cooldown=False):
        acc["gemini"]["quota_5h"] = 1.0
        acc["gemini"]["quota_weekly"] = 0.95
        acc["gemini"]["reset_time_5h"] = rst_5h
        acc["gemini"]["reset_time_weekly"] = rst_w
        return False

    monkeypatch.setattr(engine_b, "refresh_single_account_quota", _fake_refresh_fail)
    engine_b._run_refresh_job(
        "job_fail",
        [(email, copy.deepcopy(accounts_b[email]))],
        mode="all",
        ignore_validation_cooldown=False,
        probe_meta=False,
    )
    saved_b = json.loads(acc_file_b.read_text(encoding="utf-8"))["accounts"][email]
    assert saved_b["gemini"]["quota_5h"] == pytest.approx(0.40)
    assert saved_b["gemini"]["quota_weekly"] == pytest.approx(0.50)


def test_08_sync_from_ls_force_vs_cached_and_preserves_refill_stamp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    email = "alice@example.com"

    # Subcase A: forceRefresh=True allows 0.0138 -> 0.8899 and stamps weekly_refill_ts
    accounts_force = {
        email: {
            "email": email,
            "pro": True,
            "has_5h": True,
            "last_refreshed_ts": int(now - 60),
            "gemini": {"quota_5h": 0.50, "quota_weekly": 0.0138, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 0.90, "quota_weekly": 0.90, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        }
    }
    engine_f, acc_file_f = _make_isolated_engine(tmp_path / "ls_force", monkeypatch, accounts_force, active_email=email)
    engine_f._last_ls_force_ts = 0.0

    def _fake_urlopen_force(req, timeout=3):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "GetUserStatus" in url:
            return _FakeJsonResp({
                "userStatus": {
                    "email": email,
                    "cascadeModelConfigData": {
                        "clientModelConfigs": [
                            {"label": "Gemini 3.1 Pro (High)", "quotaInfo": {"remainingFraction": 0.50, "resetTime": rst_5h}}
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
                                {"bucketId": "gemini-5h", "remainingFraction": 0.50, "resetTime": rst_5h},
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.8899, "resetTime": rst_w},
                            ],
                        }
                    ]
                }
            })
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen_force)
    with patch("core.ls_discovery.find_live_daemon_entries", return_value=[{"pid": 1234, "httpPort": 45678, "csrfToken": "tok"}]):
        engine_f.sync_from_local_language_server()

    saved_f = json.loads(acc_file_f.read_text(encoding="utf-8"))["accounts"][email]
    assert saved_f["gemini"]["quota_weekly"] == pytest.approx(0.8899)
    assert int(saved_f["gemini"].get("weekly_refill_ts") or 0) > 0

    # Subcase B: forceRefresh=False blocks 0.70 -> 0.90 and preserves existing weekly_refill_ts
    existing_stamp = int(now - 120)
    accounts_cached = {
        email: {
            "email": email,
            "pro": True,
            "has_5h": True,
            "last_refreshed_ts": int(now - 10),
            "gemini": {
                "quota_5h": 0.60,
                "quota_weekly": 0.70,
                "reset_time_5h": rst_5h,
                "reset_time_weekly": rst_w,
                "weekly_refill_ts": existing_stamp,
            },
            "claude": {"quota_5h": 0.90, "quota_weekly": 0.90, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        }
    }
    engine_c, acc_file_c = _make_isolated_engine(tmp_path / "ls_cached", monkeypatch, accounts_cached, active_email=email)
    engine_c._last_ls_force_ts = now

    def _fake_urlopen_cached(req, timeout=3):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "GetUserStatus" in url:
            return _FakeJsonResp({
                "userStatus": {
                    "email": email,
                    "cascadeModelConfigData": {
                        "clientModelConfigs": [
                            {"label": "Gemini 3.1 Pro (High)", "quotaInfo": {"remainingFraction": 0.60, "resetTime": rst_5h}}
                        ]
                    },
                }
            })
        if "RetrieveUserQuotaSummary" in url:
            body = json.loads((req.data or b"{}").decode("utf-8"))
            assert body.get("forceRefresh") is False
            return _FakeJsonResp({
                "response": {
                    "groups": [
                        {
                            "displayName": "Gemini Models",
                            "buckets": [
                                {"bucketId": "gemini-5h", "remainingFraction": 0.60, "resetTime": rst_5h},
                                {"bucketId": "gemini-weekly", "remainingFraction": 0.90, "resetTime": rst_w},
                            ],
                        }
                    ]
                }
            })
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(credential_contract, "direct_urlopen", _fake_urlopen_cached)
    with patch("core.ls_discovery.find_live_daemon_entries", return_value=[{"pid": 1234, "httpPort": 45678, "csrfToken": "tok"}]):
        engine_c.sync_from_local_language_server()

    saved_c = json.loads(acc_file_c.read_text(encoding="utf-8"))["accounts"][email]
    assert saved_c["gemini"]["quota_weekly"] == pytest.approx(0.70)
    assert int(saved_c["gemini"].get("weekly_refill_ts") or 0) == existing_stamp


def test_09_global_reset_candidates_dedup_by_email(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    now = time.time()
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)

    def _make_acc(em: str) -> Dict[str, Any]:
        return {
            "email": em,
            "id": f"id_{em}",
            "refresh_token": f"1//rt_{em}",
            "pro": True,
            "has_5h": True,
            "claude_models": ["claude-opus-4-6"],
            "claude_version": "4.6",
            "_region_checked_ts": int(now),
            "_paid_tier_checked_ts": int(now),
            "last_quota_source": "live_api",
            "last_refreshed_ts": int(now - 60),
            "gemini": {"quota_5h": 0.50, "quota_weekly": 0.50, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
            "claude": {"quota_5h": 0.90, "quota_weekly": 0.90, "reset_time_5h": rst_5h, "reset_time_weekly": rst_w},
        }

    accounts_map = {
        "alpha@example.com": _make_acc("alpha@example.com"),
        "beta@example.com": _make_acc("beta@example.com"),
    }
    engine, _ = _make_isolated_engine(tmp_path, monkeypatch, accounts_map=accounts_map, active_email="alpha@example.com")
    assert isinstance(engine._global_reset_candidates, dict)

    monkeypatch.setattr(engine, "ensure_fresh_token", lambda acc, force=False: ("mock_at_demo", False))
    monkeypatch.setattr(engine, "_sync_antigravity_tools_cache", lambda *a, **kw: None)
    monkeypatch.setattr(
        engine,
        "fetch_live_quota",
        lambda at, proxy_url="": (
            {"gemini-weekly": 1.0, "gemini-5h": 1.0, "3p-weekly": 1.0, "3p-5h": 1.0},
            {"gemini-weekly": rst_w, "gemini-5h": rst_5h, "3p-weekly": rst_w, "3p-5h": rst_5h},
            None,
        ),
    )

    # First jump on alpha@example.com
    acc_alpha = copy.deepcopy(accounts_map["alpha@example.com"])
    assert engine.refresh_single_account_quota("alpha@example.com", acc_alpha) is True
    assert len(engine._global_reset_candidates) == 1
    assert not engine._refresh_state.get("global_reset_detected")

    # Second jump on the SAME email must deduplicate and NOT trigger global_reset_detected
    acc_alpha_again = copy.deepcopy(accounts_map["alpha@example.com"])
    assert engine.refresh_single_account_quota("alpha@example.com", acc_alpha_again) is True
    assert len(engine._global_reset_candidates) == 1
    assert "alpha@example.com" in engine._global_reset_candidates
    assert not engine._refresh_state.get("global_reset_detected")

    # Second DISTINCT email triggers global_reset_detected and clears candidates to avoid repeat storms
    acc_beta = copy.deepcopy(accounts_map["beta@example.com"])
    assert engine.refresh_single_account_quota("beta@example.com", acc_beta) is True
    assert engine._global_reset_candidates == {}
    assert engine._global_reset_ts > 0
    assert engine._refresh_state.get("global_reset_detected") is True


def test_10_fleet_sync_v2_anti_ping_pong():
    now = time.time()
    rst_w = _iso_from_epoch(now + 5 * 86400)
    rst_5h = _iso_from_epoch(now + 3 * 3600)

    refill_stamp = int(now)
    stale_stamp = int(now - 600)

    # Host 01 has authoritative refill 0.0138 -> 0.8899 with fresh weekly_refill_ts
    host01_refill = {
        "last_refreshed_ts": int(now),
        "last_quota_source": "live_api",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.8899,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": refill_stamp,
        },
    }
    # Host 02 still holds pre-refill 0.0138 with older stamp
    host02_state = {
        "last_refreshed_ts": int(now - 60),
        "last_quota_source": "local_ls",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.0138,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": stale_stamp,
        },
    }

    # 01 -> 02 sync succeeds because refill_stamp > stale_stamp + 30
    changed_fwd, tags_fwd = merge_synced_account_state(host02_state, host01_refill)
    assert changed_fwd is True
    assert "quota" in tags_fwd
    assert host02_state["gemini"]["quota_weekly"] == pytest.approx(0.8899)
    assert int(host02_state["gemini"].get("weekly_refill_ts") or 0) == refill_stamp

    # Stale peer upward reading without a newer stamp must NOT overwrite host 02
    stale_peer = {
        "last_refreshed_ts": int(now + 20),
        "last_quota_source": "lan_sync",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.96,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": stale_stamp,
        },
    }
    changed_back, _ = merge_synced_account_state(host02_state, stale_peer)
    assert host02_state["gemini"]["quota_weekly"] == pytest.approx(0.8899)
    assert int(host02_state["gemini"].get("weekly_refill_ts") or 0) == refill_stamp
    assert changed_back is False


def test_11_disk_advanced_blocks_stale_low_and_invalid_and_preserves_cooldown():
    now = 1_800_000_000.0
    rst_w = _iso_from_epoch(now + 5 * 86400)
    expired_rst_w = _iso_from_epoch(now - 3600)
    refill_stamp = int(now)

    # Stale low value (0.0138, new_r=0) arriving after disk refilled to 0.89 (old_r=now) MUST be reverted
    local_bkt = {
        "quota_weekly": 0.89,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": refill_stamp,
        "cooldown_until": now + 600,
    }
    stale_low = {
        "quota_weekly": 0.0138,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": 0,
    }
    merged_low, blocked_low = merge_quota_bucket(
        local_bkt,
        stale_low,
        source=SOURCE_LIVE_API,
        now_ts=now,
        include_5h=False,
        disk_advanced=True,
        cur_disk_ref_ts=refill_stamp,
    )
    assert blocked_low is True
    assert merged_low["quota_weekly"] == pytest.approx(0.89)
    assert merged_low["weekly_refill_ts"] == refill_stamp
    assert merged_low["cooldown_until"] == pytest.approx(now + 600)

    # Post-refill burn (0.75, new_r=refill_stamp) is accepted and keeps old_r
    burn_bkt = {
        "quota_weekly": 0.75,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": refill_stamp,
    }
    merged_burn, blocked_burn = merge_quota_bucket(
        local_bkt,
        burn_bkt,
        source=SOURCE_LIVE_API,
        now_ts=now,
        include_5h=False,
        disk_advanced=True,
        cur_disk_ref_ts=refill_stamp,
    )
    assert blocked_burn is False
    assert merged_burn["quota_weekly"] == pytest.approx(0.75)
    assert merged_burn["weekly_refill_ts"] == refill_stamp

    # None / NaN / expired reset_time over valid old_v MUST be reverted
    for bad_in in (
        {"quota_weekly": None, "reset_time_weekly": rst_w, "weekly_refill_ts": int(now + 20)},
        {"quota_weekly": float("nan"), "reset_time_weekly": rst_w, "weekly_refill_ts": int(now + 20)},
        {"quota_weekly": 0.50, "reset_time_weekly": expired_rst_w, "weekly_refill_ts": int(now + 20)},
    ):
        merged_bad, blocked_bad = merge_quota_bucket(
            local_bkt,
            bad_in,
            source=SOURCE_LIVE_API,
            now_ts=now,
            include_5h=False,
            disk_advanced=True,
            cur_disk_ref_ts=refill_stamp,
        )
        assert blocked_bad is True
        assert merged_bad["quota_weekly"] == pytest.approx(0.89)
        assert merged_bad["reset_time_weekly"] == rst_w
        assert merged_bad["weekly_refill_ts"] == refill_stamp
        assert merged_bad["cooldown_until"] == pytest.approx(now + 600)


def test_12_skewed_peer_cannot_poison_refill_ts_or_wipe_refill():
    now = 1_800_000_000.0
    rst_w = _iso_from_epoch(now + 5 * 86400)
    old_stamp = int(now - 100)
    skewed_stamp = int(now + PEER_REFILL_SKEW_SEC)

    local_bkt = {
        "quota_weekly": 0.89,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": old_stamp,
    }

    # Skewed peer sending equal, lower, or None quota MUST NOT advance old_r
    for incoming in (
        {"quota_weekly": 0.89, "reset_time_weekly": rst_w, "weekly_refill_ts": skewed_stamp},
        {"quota_weekly": 0.70, "reset_time_weekly": rst_w, "weekly_refill_ts": skewed_stamp},
        {"quota_weekly": None, "reset_time_weekly": rst_w, "weekly_refill_ts": skewed_stamp},
    ):
        merged, blocked = merge_quota_bucket(
            local_bkt,
            incoming,
            source=SOURCE_PEER_SYNC,
            now_ts=now,
            include_5h=False,
        )
        assert merged["weekly_refill_ts"] == old_stamp
        if incoming["quota_weekly"] is None:
            assert blocked is True
            assert merged["quota_weekly"] == pytest.approx(0.89)

    # Peer holding pre-refill low (0.0138, new_r=0) CANNOT wipe 0.89 with old_r=now
    now_stamp = int(now)
    local_refilled = {
        "quota_weekly": 0.89,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": now_stamp,
    }
    pre_refill_peer = {
        "quota_weekly": 0.0138,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": 0,
    }
    merged_wipe, blocked_wipe = merge_quota_bucket(
        local_refilled,
        pre_refill_peer,
        source=SOURCE_PEER_SYNC,
        now_ts=now,
        include_5h=False,
    )
    assert blocked_wipe is True
    assert merged_wipe["quota_weekly"] == pytest.approx(0.89)
    assert merged_wipe["weekly_refill_ts"] == now_stamp

    # Peer sending post-refill burn (0.75, new_r=old_r) IS accepted
    post_burn_peer = {
        "quota_weekly": 0.75,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": now_stamp,
    }
    merged_burn, blocked_burn = merge_quota_bucket(
        local_refilled,
        post_burn_peer,
        source=SOURCE_PEER_SYNC,
        now_ts=now,
        include_5h=False,
    )
    assert blocked_burn is False
    assert merged_burn["quota_weekly"] == pytest.approx(0.75)
    assert merged_burn["weekly_refill_ts"] == now_stamp


def test_13_same_second_live_api_precedence_and_window_change_resets_stamp():
    now = 1_800_000_000.0
    rst_w = _iso_from_epoch(now + 5 * 86400)
    next_rst_w = _iso_from_epoch(now + 12 * 86400)
    disk_ref_i = int(now)
    old_stamp = int(now - 300)

    local_bkt = {
        "quota_weekly": 0.20,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": old_stamp,
    }
    incoming_same_sec = {
        "quota_weekly": 0.95,
        "reset_time_weekly": rst_w,
        "reset_time": rst_w,
        "weekly_refill_ts": disk_ref_i,
    }

    # SOURCE_LIVE_API wins when new_r == disk_ref_i and new_r > old_r
    merged_live, blocked_live = merge_quota_bucket(
        local_bkt,
        incoming_same_sec,
        source=SOURCE_LIVE_API,
        now_ts=now,
        include_5h=False,
        disk_advanced=True,
        cur_disk_ref_ts=disk_ref_i,
    )
    assert blocked_live is False
    assert merged_live["quota_weekly"] == pytest.approx(0.95)
    assert merged_live["weekly_refill_ts"] == disk_ref_i

    # SOURCE_LS_FORCE is blocked on tie (requires new_r > max(old_r, disk_ref_i))
    merged_ls, blocked_ls = merge_quota_bucket(
        local_bkt,
        incoming_same_sec,
        source=SOURCE_LS_FORCE,
        now_ts=now,
        include_5h=False,
        disk_advanced=True,
        cur_disk_ref_ts=disk_ref_i,
    )
    assert blocked_ls is True
    assert merged_ls["quota_weekly"] == pytest.approx(0.20)
    assert merged_ls["weekly_refill_ts"] == old_stamp

    # Window change resets weekly_refill_ts instead of carrying stale stamp forward
    new_window_in = {
        "quota_weekly": 1.0,
        "reset_time_weekly": next_rst_w,
        "reset_time": next_rst_w,
        "weekly_refill_ts": old_stamp,
    }
    for src, disk_adv in (
        (SOURCE_LIVE_API, False),
        (SOURCE_LIVE_API, True),
        (SOURCE_PEER_SYNC, False),
    ):
        merged_win, blocked_win = merge_quota_bucket(
            local_bkt,
            new_window_in,
            source=src,
            now_ts=now,
            include_5h=False,
            disk_advanced=disk_adv,
            cur_disk_ref_ts=disk_ref_i,
        )
        assert blocked_win is False
        assert merged_win["quota_weekly"] == pytest.approx(1.0)
        assert "weekly_refill_ts" not in merged_win


def test_14_merge_account_quotas_preserves_dropped_bucket_and_depth_cap():
    now = 1_800_000_000.0
    rst_w = _iso_from_epoch(now + 5 * 86400)
    cur_acc = {
        "gemini": {"quota_5h": 0.6, "quota_weekly": 0.8, "reset_time_weekly": rst_w},
        "claude": {"quota_5h": 0.7, "quota_weekly": 0.9, "reset_time_weekly": rst_w},
        "gemini4": {"quota_weekly": 0.5, "reset_time_weekly": rst_w},
    }
    new_acc = {
        "gemini": {"quota_5h": 0.6, "quota_weekly": 0.8, "reset_time_weekly": rst_w},
        "claude": None,
    }
    blocked = merge_account_quotas(cur_acc, new_acc, source=SOURCE_PEER_SYNC, now_ts=now)
    assert blocked is True
    assert new_acc["claude"]["quota_weekly"] == pytest.approx(0.9)
    assert new_acc["gemini4"]["quota_weekly"] == pytest.approx(0.5)

    # Also protect on disk_advanced even for SOURCE_LIVE_API
    new_acc_live = {"gemini": {"quota_5h": 0.6, "quota_weekly": 0.8, "reset_time_weekly": rst_w}}
    blocked_live = merge_account_quotas(
        cur_acc,
        new_acc_live,
        source=SOURCE_LIVE_API,
        now_ts=now,
        disk_advanced=True,
    )
    assert blocked_live is True
    assert new_acc_live["claude"]["quota_weekly"] == pytest.approx(0.9)
    assert new_acc_live["gemini4"]["quota_weekly"] == pytest.approx(0.5)

    # Live API non-disk_advanced also reverts invalid None/older reset values
    local_live = {"quota_weekly": 0.8, "reset_time_weekly": rst_w, "weekly_refill_ts": int(now - 50)}
    merged_inv, blocked_inv = merge_quota_bucket(
        local_live,
        {"quota_weekly": None, "reset_time_weekly": rst_w, "weekly_refill_ts": int(now)},
        source=SOURCE_LIVE_API,
        now_ts=now,
        include_5h=False,
        disk_advanced=False,
    )
    assert blocked_inv is True
    assert merged_inv["quota_weekly"] == pytest.approx(0.8)
    assert merged_inv["weekly_refill_ts"] == int(now - 50)

    # clamp_refill_timestamps_recursive respects max_depth cap
    deep: Dict[str, Any] = {"weekly_refill_ts": int(now + 99999)}
    for _ in range(40):
        deep = {"nested": deep}
    clamped = clamp_refill_timestamps_recursive(deep, now_ts=now, max_depth=32)
    leaf = clamped
    for _ in range(40):
        leaf = leaf["nested"]
    assert leaf["weekly_refill_ts"] == int(now + 99999)
