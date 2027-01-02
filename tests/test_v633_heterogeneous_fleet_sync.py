#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6.3.3 heterogeneous fleet sync (v6.3.3 modern + v6.3.0 legacy) regression tests."""

import copy
import datetime
import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import pytest

from core.fleet_sync import (
    FleetSyncGuard,
    email_fingerprint,
    encrypt_account_sync_record,
    encrypt_account_sync_record_v2,
    merge_synced_account_state,
)
from core.quota_merge import PEER_REFILL_SKEW_SEC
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


def _make_guard(
    tmp_path: Path,
    node_uid: str,
    pool_emails: list[str],
    export_fn: Callable[[], Dict[str, Dict[str, Any]]],
    apply_fn: Callable[[Dict[str, Dict[str, Any]]], int],
) -> FleetSyncGuard:
    base_dir = tmp_path / f"hub_{node_uid}"
    (base_dir / "data").mkdir(parents=True, exist_ok=True)
    guard = FleetSyncGuard(
        node_uid=node_uid,
        port=0,
        base_dir=str(base_dir),
        state_file_path="",
        enable_udp_broadcast=False,
    )
    guard._enabled = True
    guard._state_sync_enabled = True
    guard._pool_emails_fn = lambda: list(pool_emails)
    guard._export_account_states_fn = export_fn
    guard._apply_account_states_fn = apply_fn
    return guard


def _make_base_account(
    email: str,
    *,
    quota_weekly: Optional[float],
    rst_5h: str,
    rst_w: str,
    refill_ts: int,
    last_refreshed_ts: int,
    source: str,
) -> Dict[str, Any]:
    g_bkt: Dict[str, Any] = {
        "quota_5h": 0.90,
        "quota_weekly": quota_weekly,
        "reset_time_5h": rst_5h,
        "reset_time_weekly": rst_w,
    }
    if refill_ts > 0:
        g_bkt["weekly_refill_ts"] = refill_ts
    return {
        "email": email,
        "id": f"id_{email.split('@', 1)[0]}",
        "access_token": "mock_at_local",
        "refresh_token": "mock_rt_local",
        "expires_at": int(time.time()) + 3600,
        "expiry_timestamp": int(time.time()) + 3600,
        "oauth_channel": "local_chan",
        "aicode_scope_missing": False,
        "validation_blocked": False,
        "validation_url": None,
        "validation_blocked_reason": None,
        "validation_cooldown_until": 0,
        "validation_updated_ts": last_refreshed_ts,
        "credentials_updated_ts": last_refreshed_ts,
        "last_refreshed_ts": last_refreshed_ts,
        "last_quota_source": source,
        "pro": True,
        "has_5h": True,
        "has_neon": True,
        "claude_models": ["claude-opus-5-5"],
        "claude_version": "5.5",
        "_region_checked_ts": int(time.time()),
        "_paid_tier_checked_ts": int(time.time()),
        "gemini": g_bkt,
        "claude": {
            "quota_5h": 0.90,
            "quota_weekly": 0.90,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
        },
    }


def _legacy_v630_merge_bucket_echo(local_bkt: Dict[str, Any], remote_bkt: Dict[str, Any]) -> Dict[str, Any]:
    """Simulate legacy v6.3.0 peer that stays at 0.0138 while echoing peer weekly_refill_ts."""
    merged = copy.deepcopy(local_bkt)
    if int(remote_bkt.get("weekly_refill_ts") or 0) > int(merged.get("weekly_refill_ts") or 0):
        merged["weekly_refill_ts"] = int(remote_bkt["weekly_refill_ts"])
    return merged


def test_01_modern_v1_sync_propagates_refill_ts_and_clamps_and_strips_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.delenv("ANTIGRAVITY_FLEET_SECRET", raising=False)
    email = "modern-v1@example.com"
    now = time.time()
    now_i = int(now)
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    refill_t = now_i - 5
    future_t = now_i + 99999

    captured: list[Dict[str, Dict[str, Any]]] = []
    sender_acc = _make_base_account(
        email,
        quota_weekly=0.7378,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=refill_t,
        last_refreshed_ts=now_i,
        source="live_api",
    )
    sender = _make_guard(
        tmp_path,
        "node_sender_v1",
        [email],
        export_fn=lambda: {email: sender_acc},
        apply_fn=lambda recs: 0,
    )
    receiver = _make_guard(
        tmp_path,
        "node_receiver_v1",
        [email],
        export_fn=lambda: {},
        apply_fn=lambda recs: (captured.append(copy.deepcopy(recs)), len(recs))[1],
    )

    built = sender.build_account_sync_bundle()
    assert built.get("v") == 1
    assert built.get("quota_merge_v") == 2

    # Craft modern v1 payload carrying secrets, validation flags, and a future weekly_refill_ts
    poisoned_state = {
        "access_token": "mock_at_secret",
        "refresh_token": "mock_rt_secret",
        "id_token": "mock_id_secret",
        "expires_at": now_i + 7200,
        "expiry_timestamp": now_i + 7200,
        "oauth_channel": "mock_injected_chan",
        "aicode_scope_missing": True,
        "credentials_updated_ts": now_i + 120,
        "validation_blocked": True,
        "validation_url": "https://example.com/verify",
        "validation_blocked_reason": "MOCK_BLOCK",
        "validation_cooldown_until": now_i + 900,
        "validation_updated_ts": now_i + 120,
        "last_refreshed_ts": now_i,
        "last_quota_source": "live_api",
        "gemini": {
            "quota_5h": 0.85,
            "quota_weekly": 0.7378,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": future_t,
        },
    }
    fp = email_fingerprint(email)
    blob_clamped = "v1:" + encrypt_account_sync_record(email, poisoned_state)
    bundle_clamped = {
        "v": 1,
        "quota_merge_v": 2,
        "node_uid": "peer_modern_v1_a",
        "state_epoch": 1,
        "digest": "mock_dig_a",
        "items": [{"fp": fp, "blob": blob_clamped}],
        "ts": now_i,
    }
    assert receiver.ingest_account_sync_bundle(bundle_clamped, sender_ip="192.168.1.10") == 1
    assert len(captured) == 1
    rec_clamped = captured[0][email]

    for forbidden in (
        "access_token",
        "refresh_token",
        "id_token",
        "expires_at",
        "expiry_timestamp",
        "oauth_channel",
        "aicode_scope_missing",
        "credentials_updated_ts",
        "validation_blocked",
        "validation_url",
        "validation_blocked_reason",
        "validation_cooldown_until",
        "validation_updated_ts",
    ):
        assert forbidden not in rec_clamped
    assert not rec_clamped.get("_peer_legacy")
    clamped_r = int(rec_clamped["gemini"].get("weekly_refill_ts") or 0)
    assert 0 < clamped_r <= int(time.time()) + PEER_REFILL_SKEW_SEC

    # Now verify normal mid-window refill (0.0138 -> 0.7378, weekly_refill_ts=refill_t) propagates
    captured.clear()
    normal_state = {
        "last_refreshed_ts": now_i,
        "last_quota_source": "live_api",
        "gemini": {
            "quota_5h": 0.85,
            "quota_weekly": 0.7378,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": refill_t,
        },
    }
    bundle_normal = {
        "v": 1,
        "quota_merge_v": 2,
        "node_uid": "peer_modern_v1_b",
        "state_epoch": 1,
        "digest": "mock_dig_b",
        "items": [{"fp": fp, "blob": "v1:" + encrypt_account_sync_record(email, normal_state)}],
        "ts": now_i,
    }
    assert receiver.ingest_account_sync_bundle(bundle_normal, sender_ip="192.168.1.11") == 1
    rec_normal = captured[0][email]
    assert int(rec_normal["gemini"].get("weekly_refill_ts") or 0) == refill_t

    local_acc = _make_base_account(
        email,
        quota_weekly=0.0138,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=0,
        last_refreshed_ts=now_i - 60,
        source="local_ls",
    )
    changed, tags = merge_synced_account_state(local_acc, rec_normal)
    assert changed is True
    assert "quota" in tags
    assert local_acc["gemini"]["quota_weekly"] == pytest.approx(0.7378)
    assert int(local_acc["gemini"].get("weekly_refill_ts") or 0) == refill_t
    assert local_acc["access_token"] == "mock_at_local"
    assert local_acc["refresh_token"] == "mock_rt_local"
    assert local_acc["validation_blocked"] is False


def test_02_legacy_peer_echo_stripped_and_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    email = "legacy-echo@example.com"
    now = time.time()
    now_i = int(now)
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    refill_t = now_i - 30
    shared_secret = b"mock_shared_fleet_secret_v633"

    secret_file = tmp_path / "hub_legacy_recv" / "data" / "fleet_secret.key"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    secret_file.write_text(shared_secret.decode("utf-8"), encoding="utf-8")
    monkeypatch.delenv("ANTIGRAVITY_FLEET_SECRET", raising=False)

    legacy_echo_state = {
        "last_refreshed_ts": now_i + 10,
        "last_quota_source": "lan_sync",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.0138,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": refill_t,
            "h5_refill_ts": refill_t,
        },
    }
    fp = email_fingerprint(email)

    cases = [
        ("v1", None, "peer_leg_v1_absent"),
        ("v1", 1, "peer_leg_v1_one"),
        ("v2", None, "peer_leg_v2_absent"),
        ("v2", 1, "peer_leg_v2_one"),
    ]
    for proto, qm_ver, puid in cases:
        captured: list[Dict[str, Dict[str, Any]]] = []
        base_dir = tmp_path / f"recv_{puid}"
        data_dir = base_dir / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        if proto == "v2":
            (data_dir / "fleet_secret.key").write_text(shared_secret.decode("utf-8"), encoding="utf-8")

        receiver = FleetSyncGuard(
            node_uid=f"recv_{puid}",
            port=0,
            base_dir=str(base_dir),
            state_file_path="",
            enable_udp_broadcast=False,
        )
        receiver._enabled = True
        receiver._state_sync_enabled = True
        receiver._pool_emails_fn = lambda: [email]
        receiver._apply_account_states_fn = lambda recs, _c=captured: (_c.append(copy.deepcopy(recs)), len(recs))[1]

        epoch = 1
        if proto == "v1":
            blob = "v1:" + encrypt_account_sync_record(email, legacy_echo_state)
            b_ver = 1
        else:
            blob = encrypt_account_sync_record_v2(email, legacy_echo_state, shared_secret, puid, epoch)
            b_ver = 2

        bundle: Dict[str, Any] = {
            "v": b_ver,
            "node_uid": puid,
            "state_epoch": epoch,
            "digest": f"mock_d_{puid}",
            "items": [{"fp": fp, "blob": blob}],
            "ts": now_i,
        }
        if qm_ver is not None:
            bundle["quota_merge_v"] = qm_ver

        assert receiver.ingest_account_sync_bundle(bundle, sender_ip="192.168.1.20") == 1
        assert len(captured) == 1
        inbound = captured[0][email]

        assert inbound.get("_peer_legacy") is True
        assert "weekly_refill_ts" not in inbound["gemini"]
        assert "h5_refill_ts" not in inbound["gemini"]

        # Blocked when local has authoritative refill_t
        local_with_stamp = _make_base_account(
            email,
            quota_weekly=0.7378,
            rst_5h=rst_5h,
            rst_w=rst_w,
            refill_ts=refill_t,
            last_refreshed_ts=now_i - 15,
            source="live_api",
        )
        changed_a, _ = merge_synced_account_state(local_with_stamp, copy.deepcopy(inbound))
        assert changed_a is False
        assert local_with_stamp["gemini"]["quota_weekly"] == pytest.approx(0.7378)
        assert int(local_with_stamp["gemini"].get("weekly_refill_ts") or 0) == refill_t

        # Even blocked when local has old_r == 0
        local_zero_stamp = _make_base_account(
            email,
            quota_weekly=0.7378,
            rst_5h=rst_5h,
            rst_w=rst_w,
            refill_ts=0,
            last_refreshed_ts=now_i - 15,
            source="live_api",
        )
        changed_b, _ = merge_synced_account_state(local_zero_stamp, copy.deepcopy(inbound))
        assert changed_b is False
        assert local_zero_stamp["gemini"]["quota_weekly"] == pytest.approx(0.7378)

        # Verify apply_fleet_account_states never persists _peer_legacy to disk
        engine, acc_file = _make_isolated_engine(
            tmp_path / f"eng_{puid}",
            monkeypatch,
            accounts_map={email: copy.deepcopy(local_with_stamp)},
            active_email=email,
        )
        engine.apply_fleet_account_states({email: copy.deepcopy(inbound)})
        disk_acc = json.loads(acc_file.read_text(encoding="utf-8"))["accounts"][email]
        assert "_peer_legacy" not in disk_acc


def test_03_blocked_peer_merge_does_not_bump_last_refreshed_ts():
    email = "no-bump@example.com"
    now = time.time()
    now_i = int(now)
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    loc_ref_ts = now_i - 40
    rem_ref_ts = now_i + 120
    refill_t = now_i - 20

    # Modern peer with older/zero refill stamp rejected on downward bounce
    local_modern = _make_base_account(
        email,
        quota_weekly=0.7378,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=refill_t,
        last_refreshed_ts=loc_ref_ts,
        source="live_api",
    )
    stale_modern_remote = {
        "last_refreshed_ts": rem_ref_ts,
        "last_quota_source": "live_api",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.0138,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": refill_t - 600,
        },
    }
    changed_m, tags_m = merge_synced_account_state(local_modern, stale_modern_remote)
    assert changed_m is False
    assert tags_m == []
    assert local_modern["gemini"]["quota_weekly"] == pytest.approx(0.7378)
    assert local_modern["last_refreshed_ts"] == loc_ref_ts
    assert local_modern["last_quota_source"] == "live_api"

    # Legacy peer rejected even when local has old_r == 0
    local_leg = _make_base_account(
        email,
        quota_weekly=0.7378,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=0,
        last_refreshed_ts=loc_ref_ts,
        source="live_api",
    )
    stale_legacy_remote = {
        "_peer_legacy": True,
        "last_refreshed_ts": rem_ref_ts,
        "last_quota_source": "lan_sync",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.0138,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
        },
    }
    changed_l, tags_l = merge_synced_account_state(local_leg, stale_legacy_remote)
    assert changed_l is False
    assert tags_l == []
    assert local_leg["gemini"]["quota_weekly"] == pytest.approx(0.7378)
    assert local_leg["last_refreshed_ts"] == loc_ref_ts
    assert local_leg["last_quota_source"] == "live_api"
    assert "_peer_legacy" not in local_leg

    # Equal quota (not quota_changed) must NOT overwrite last_quota_source to "lan_sync"
    local_same = _make_base_account(
        email,
        quota_weekly=0.7378,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=refill_t,
        last_refreshed_ts=loc_ref_ts,
        source="live_api",
    )
    same_remote = {
        "last_refreshed_ts": rem_ref_ts,
        "last_quota_source": "live_api",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.7378,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": refill_t,
        },
    }
    changed_s, _ = merge_synced_account_state(local_same, same_remote)
    assert changed_s is False
    assert local_same["last_quota_source"] == "live_api"


def test_04_modern_peer_bootstrap_and_rollover_preserve_refill_ts():
    email = "boot-roll@example.com"
    now = time.time()
    now_i = int(now)
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    next_rst_w = _iso_from_epoch(now + 12 * 86400)
    refill_t = now_i - 10
    future_t = now_i + 99999

    # Subcase A: bootstrap when old_f is None (clamps future refill_ts)
    local_boot = _make_base_account(
        email,
        quota_weekly=None,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=0,
        last_refreshed_ts=now_i - 60,
        source="local_ls",
    )
    modern_boot = {
        "_peer_legacy": False,
        "last_refreshed_ts": now_i,
        "last_quota_source": "live_api",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.7378,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
            "weekly_refill_ts": future_t,
        },
    }
    changed_boot, tags_boot = merge_synced_account_state(local_boot, modern_boot)
    assert changed_boot is True
    assert "quota" in tags_boot
    assert local_boot["gemini"]["quota_weekly"] == pytest.approx(0.7378)
    boot_r = int(local_boot["gemini"].get("weekly_refill_ts") or 0)
    assert 0 < boot_r <= int(time.time()) + PEER_REFILL_SKEW_SEC

    legacy_after_boot = {
        "_peer_legacy": True,
        "last_refreshed_ts": now_i + 100,
        "last_quota_source": "lan_sync",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.0138,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": rst_w,
        },
    }
    changed_after_boot, _ = merge_synced_account_state(local_boot, legacy_after_boot)
    assert changed_after_boot is False
    assert local_boot["gemini"]["quota_weekly"] == pytest.approx(0.7378)
    assert int(local_boot["gemini"].get("weekly_refill_ts") or 0) == boot_r

    # Subcase B: window rollover preserves clamped new_r for the new active future window
    local_roll = _make_base_account(
        email,
        quota_weekly=0.05,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=now_i - 3600,
        last_refreshed_ts=now_i - 60,
        source="live_api",
    )
    modern_roll = {
        "_peer_legacy": False,
        "last_refreshed_ts": now_i,
        "last_quota_source": "live_api",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.95,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": next_rst_w,
            "weekly_refill_ts": refill_t,
        },
    }
    changed_roll, tags_roll = merge_synced_account_state(local_roll, modern_roll)
    assert changed_roll is True
    assert "quota" in tags_roll
    assert local_roll["gemini"]["quota_weekly"] == pytest.approx(0.95)
    assert local_roll["gemini"]["reset_time_weekly"] == next_rst_w
    assert int(local_roll["gemini"].get("weekly_refill_ts") or 0) == refill_t

    legacy_after_roll = {
        "_peer_legacy": True,
        "last_refreshed_ts": now_i + 100,
        "last_quota_source": "lan_sync",
        "gemini": {
            "quota_5h": 0.90,
            "quota_weekly": 0.05,
            "reset_time_5h": rst_5h,
            "reset_time_weekly": next_rst_w,
        },
    }
    changed_after_roll, _ = merge_synced_account_state(local_roll, legacy_after_roll)
    assert changed_after_roll is False
    assert local_roll["gemini"]["quota_weekly"] == pytest.approx(0.95)
    assert int(local_roll["gemini"].get("weekly_refill_ts") or 0) == refill_t


def test_05_gemini4_fallback_inherits_weekly_refill_ts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    email = "g4fallback@example.com"
    now = time.time()
    now_i = int(now)
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    refill_t = now_i - 120

    # Subcase A: gemini has positive weekly_refill_ts, summary omits gemini4-weekly
    acc_a = _make_base_account(
        email,
        quota_weekly=0.7378,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=refill_t,
        last_refreshed_ts=now_i - 60,
        source="live_api",
    )
    acc_a["gemini4"] = {"quota_weekly": 0.0138, "reset_time_weekly": rst_w}

    engine_a, _ = _make_isolated_engine(
        tmp_path / "g4_a", monkeypatch, accounts_map={email: copy.deepcopy(acc_a)}, active_email=email
    )
    monkeypatch.setattr(engine_a, "ensure_fresh_token", lambda acc, force=False: ("mock_at_g4", False))
    monkeypatch.setattr(engine_a, "_sync_antigravity_tools_cache", lambda *a, **kw: None)
    monkeypatch.setattr(engine_a, "fetch_model_matrix_and_quotas", lambda at, proxy_url="": {"ok": False})
    monkeypatch.setattr(engine_a, "fetch_code_assist_profile", lambda at, proxy_url="": {"ok": False})
    monkeypatch.setattr(
        engine_a,
        "fetch_live_quota",
        lambda at, proxy_url="": (
            {"gemini-weekly": 0.7378, "gemini-5h": 0.90, "3p-weekly": 0.90, "3p-5h": 0.90},
            {"gemini-weekly": rst_w, "gemini-5h": rst_5h, "3p-weekly": rst_w, "3p-5h": rst_5h},
            None,
        ),
    )

    assert engine_a.refresh_single_account_quota(email, acc_a) is True
    assert isinstance(acc_a.get("gemini4"), dict)
    assert acc_a["gemini4"]["quota_weekly"] == pytest.approx(0.7378)
    assert acc_a["gemini4"]["reset_time_weekly"] == rst_w
    assert int(acc_a["gemini4"].get("weekly_refill_ts") or 0) == refill_t

    # Subcase B: gemini has no weekly_refill_ts (0), stale gemini4.weekly_refill_ts must be popped
    acc_b = _make_base_account(
        email,
        quota_weekly=0.50,
        rst_5h=rst_5h,
        rst_w=rst_w,
        refill_ts=0,
        last_refreshed_ts=now_i - 60,
        source="live_api",
    )
    acc_b["gemini4"] = {
        "quota_weekly": 0.50,
        "reset_time_weekly": rst_w,
        "weekly_refill_ts": now_i - 500,
    }
    engine_b, _ = _make_isolated_engine(
        tmp_path / "g4_b", monkeypatch, accounts_map={email: copy.deepcopy(acc_b)}, active_email=email
    )
    monkeypatch.setattr(engine_b, "ensure_fresh_token", lambda acc, force=False: ("mock_at_g4", False))
    monkeypatch.setattr(engine_b, "_sync_antigravity_tools_cache", lambda *a, **kw: None)
    monkeypatch.setattr(engine_b, "fetch_model_matrix_and_quotas", lambda at, proxy_url="": {"ok": False})
    monkeypatch.setattr(engine_b, "fetch_code_assist_profile", lambda at, proxy_url="": {"ok": False})
    monkeypatch.setattr(
        engine_b,
        "fetch_live_quota",
        lambda at, proxy_url="": (
            {"gemini-weekly": 0.50, "gemini-5h": 0.90, "3p-weekly": 0.90, "3p-5h": 0.90},
            {"gemini-weekly": rst_w, "gemini-5h": rst_5h, "3p-weekly": rst_w, "3p-5h": rst_5h},
            None,
        ),
    )

    assert engine_b.refresh_single_account_quota(email, acc_b) is True
    assert isinstance(acc_b.get("gemini4"), dict)
    assert "weekly_refill_ts" not in acc_b["gemini4"]


def test_06_three_node_heterogeneous_soak_converges(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("ANTIGRAVITY_FLEET_SECRET", raising=False)
    email = "soak-fleet@example.com"
    now = time.time()
    now_i = int(now)
    rst_5h = _iso_from_epoch(now + 3 * 3600)
    rst_w = _iso_from_epoch(now + 5 * 86400)
    refill_t = now_i - 10

    node01_state: Dict[str, Dict[str, Any]] = {
        email: _make_base_account(
            email,
            quota_weekly=0.7378,
            rst_5h=rst_5h,
            rst_w=rst_w,
            refill_ts=refill_t,
            last_refreshed_ts=now_i - 20,
            source="live_api",
        )
    }
    node04_state: Dict[str, Dict[str, Any]] = {
        email: _make_base_account(
            email,
            quota_weekly=0.0138,
            rst_5h=rst_5h,
            rst_w=rst_w,
            refill_ts=0,
            last_refreshed_ts=now_i - 60,
            source="local_ls",
        )
    }
    node02_legacy_state: Dict[str, Dict[str, Any]] = {
        email: _make_base_account(
            email,
            quota_weekly=0.0138,
            rst_5h=rst_5h,
            rst_w=rst_w,
            refill_ts=0,
            last_refreshed_ts=now_i - 50,
            source="local_ls",
        )
    }

    def _apply_modern(store: Dict[str, Dict[str, Any]], recs: Dict[str, Dict[str, Any]]) -> int:
        cnt = 0
        for em, rem in recs.items():
            if em not in store:
                continue
            changed, _ = merge_synced_account_state(store[em], rem)
            store[em].pop("_peer_legacy", None)
            if changed:
                cnt += 1
        return cnt

    node01 = _make_guard(
        tmp_path,
        "node01_v633",
        [email],
        export_fn=lambda: {email: copy.deepcopy(node01_state[email])},
        apply_fn=lambda recs: _apply_modern(node01_state, recs),
    )
    node04 = _make_guard(
        tmp_path,
        "node04_v633",
        [email],
        export_fn=lambda: {email: copy.deepcopy(node04_state[email])},
        apply_fn=lambda recs: _apply_modern(node04_state, recs),
    )

    def _legacy_build_bundle(epoch: int) -> Dict[str, Any]:
        # Legacy v6.3.0 wire format: v=1, NO quota_merge_v field
        leg_acc = copy.deepcopy(node02_legacy_state[email])
        leg_payload = {
            "last_refreshed_ts": int(leg_acc.get("last_refreshed_ts") or now_i),
            "last_quota_source": "lan_sync",
            "gemini": copy.deepcopy(leg_acc["gemini"]),
        }
        return {
            "v": 1,
            "node_uid": "node02_v630_legacy",
            "state_epoch": epoch,
            "digest": f"mock_leg_{epoch}",
            "items": [{"fp": email_fingerprint(email), "blob": "v1:" + encrypt_account_sync_record(email, leg_payload)}],
            "ts": int(time.time()),
        }

    def _legacy_ingest_from_modern(modern_acc: Dict[str, Any]) -> None:
        # Buggy v6.3.0 peer keeps 0.0138, echoes weekly_refill_ts=T, bumps last_refreshed_ts
        cur = node02_legacy_state[email]
        cur["gemini"] = _legacy_v630_merge_bucket_echo(cur["gemini"], modern_acc["gemini"])
        cur["last_refreshed_ts"] = max(int(cur["last_refreshed_ts"]), int(modern_acc["last_refreshed_ts"])) + 5
        cur["last_quota_source"] = "lan_sync"

    for rnd in range(1, 6):
        # 1. Modern Node 01 pushes to stale Node 04
        b01 = node01.build_account_sync_bundle()
        node04.ingest_account_sync_bundle(b01, sender_ip="192.168.1.1")

        # 2. Legacy Node 02 absorbs Node 01's refill_ts=T while staying stuck at 0.0138 and bumping ts
        _legacy_ingest_from_modern(node01_state[email])

        # 3. Legacy Node 02 echoes poisoned bundle to both Node 01 and Node 04
        b02 = _legacy_build_bundle(rnd)
        node01.ingest_account_sync_bundle(b02, sender_ip="192.168.1.2")
        node04.ingest_account_sync_bundle(b02, sender_ip="192.168.1.2")

        # 4. Node 04 syncs back to Node 01
        b04 = node04.build_account_sync_bundle()
        node01.ingest_account_sync_bundle(b04, sender_ip="192.168.1.4")

        # Invariant: both modern nodes converge to and stay at 0.7378 with refill_t
        assert node01_state[email]["gemini"]["quota_weekly"] == pytest.approx(0.7378), f"round {rnd}"
        assert node04_state[email]["gemini"]["quota_weekly"] == pytest.approx(0.7378), f"round {rnd}"
        assert int(node01_state[email]["gemini"].get("weekly_refill_ts") or 0) == refill_t, f"round {rnd}"
        assert int(node04_state[email]["gemini"].get("weekly_refill_ts") or 0) == refill_t, f"round {rnd}"
        assert "_peer_legacy" not in node01_state[email]
        assert "_peer_legacy" not in node04_state[email]
