#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v6.0.0 Wave 5b full regression tests for stability and deglue contracts.

Covers 7 core contract groups with isolated temp directories and zero network calls:
1. core/fs_atomic.py
2. core/time_utils.py
3. core/antiban.py + core/warmup_guard.py
4. core/switch_hardening.py + core/switcher.py
5. core/rotator.py
6. core/recovery.py + core/ls_discovery.py
7. core/http_utils.py
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import stat
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

import pytest

from core import antiban
from core import fs_atomic
from core import http_utils
from core import ls_discovery
from core import recovery
from core import rotator as rotator_mod
from core import switch_hardening
from core import switcher as switcher_mod
from core import time_utils
from core import warmup_guard


# ============================================================================
# Group 1: core/fs_atomic.py
# ============================================================================


def test_atomic_write_json_mode_0600_and_cleanup_tmp_on_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "ledger.json"
    wrote = fs_atomic.atomic_write_json(str(target), {"alpha": 1, "beta": "ok"})
    assert wrote is True
    assert target.is_file()
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o600
    assert json.loads(target.read_text(encoding="utf-8")) == {"alpha": 1, "beta": "ok"}

    def _boom_replace(src: str, dst: str) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr(fs_atomic.os, "replace", _boom_replace)
    with pytest.raises(OSError, match="simulated replace failure"):
        fs_atomic.atomic_write_json(str(target), {"alpha": 2})

    # Original file remains intact and no .tmp residue is left behind.
    assert json.loads(target.read_text(encoding="utf-8")) == {"alpha": 1, "beta": "ok"}
    tmp_leftovers = [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert tmp_leftovers == []


def test_read_json_strict_missing_vs_corrupt(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.json"
    assert fs_atomic.read_json_strict(str(missing)) == {}
    with pytest.raises(FileNotFoundError):
        fs_atomic.read_json_strict(str(missing), missing_ok=False)

    corrupt_syntax = tmp_path / "broken.json"
    corrupt_syntax.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(fs_atomic.StorageCorruptError):
        fs_atomic.read_json_strict(str(corrupt_syntax))

    corrupt_utf8 = tmp_path / "bad_utf8.json"
    corrupt_utf8.write_bytes(b"\xff\xfe\x00\x01")
    with pytest.raises(fs_atomic.StorageCorruptError):
        fs_atomic.read_json_strict(str(corrupt_utf8))

    wrong_root = tmp_path / "list_root.json"
    wrong_root.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(fs_atomic.StorageCorruptError):
        fs_atomic.read_json_strict(str(wrong_root), expect_type=dict)


def test_read_json_quarantine_isolates_corrupt_file(tmp_path: Path) -> None:
    cache_path = tmp_path / "cache.json"
    cache_path.write_text("{truncated", encoding="utf-8")

    result = fs_atomic.read_json_quarantine(str(cache_path))
    assert result == {}
    assert not cache_path.exists()

    quarantined = list(tmp_path.glob("cache.json.corrupt.*"))
    assert len(quarantined) == 1
    assert quarantined[0].read_text(encoding="utf-8") == "{truncated"


def test_reentrant_file_lock_same_thread_no_deadlock(tmp_path: Path) -> None:
    lock_file = tmp_path / "locks" / "shared.lock"
    lock_a = fs_atomic.ReentrantFileLock(str(lock_file), timeout_sec=2.0)
    lock_b = fs_atomic.ReentrantFileLock(str(lock_file), timeout_sec=2.0)

    with lock_a:
        with lock_b:
            with lock_a:
                assert lock_file.exists()

    # After full unwind, another thread can acquire cleanly.
    acquired_by_worker = threading.Event()

    def _worker() -> None:
        with fs_atomic.ReentrantFileLock(str(lock_file), timeout_sec=2.0):
            acquired_by_worker.set()

    t = threading.Thread(target=_worker)
    t.start()
    t.join(timeout=3.0)
    assert acquired_by_worker.is_set()


def test_ensure_one_time_backup_writes_once_with_0600(tmp_path: Path) -> None:
    missing = tmp_path / "absent.json"
    assert fs_atomic.ensure_one_time_backup(str(missing)) is None

    src = tmp_path / "accounts_hub.json"
    src.write_text('{"v": 1}', encoding="utf-8")

    bak1 = fs_atomic.ensure_one_time_backup(str(src))
    assert bak1 is not None
    assert os.path.isfile(bak1)
    assert stat.S_IMODE(os.stat(bak1).st_mode) == 0o600
    assert Path(bak1).read_text(encoding="utf-8") == '{"v": 1}'

    # Mutate source and call again: backup must not be overwritten.
    src.write_text('{"v": 2}', encoding="utf-8")
    bak2 = fs_atomic.ensure_one_time_backup(str(src))
    assert bak2 is None
    assert Path(bak1).read_text(encoding="utf-8") == '{"v": 1}'


# ============================================================================
# Group 2: core/time_utils.py
# ============================================================================


def test_parse_iso_ts_z_offsets_fractional_and_invalid_inputs() -> None:
    ts_z = time_utils.parse_iso_ts("2026-12-26T12:00:00Z")
    ts_z_low = time_utils.parse_iso_ts("2026-12-26T12:00:00z")
    ts_plus8 = time_utils.parse_iso_ts("2026-12-26T20:00:00+08:00")
    ts_plus8_nocolon = time_utils.parse_iso_ts("2026-12-26T20:00:00+0800")
    ts_minus5 = time_utils.parse_iso_ts("2026-12-26T07:00:00-05:00")

    assert ts_z is not None
    assert ts_z == pytest.approx(ts_z_low)
    assert ts_z == pytest.approx(ts_plus8)
    assert ts_z == pytest.approx(ts_plus8_nocolon)
    assert ts_z == pytest.approx(ts_minus5)

    # Fractional seconds > 6 digits are truncated to microseconds cleanly.
    ts_nano = time_utils.parse_iso_ts("2026-12-26T12:00:00.123456789Z")
    ts_micro = time_utils.parse_iso_ts("2026-12-26T12:00:00.123456Z")
    assert ts_nano is not None and ts_micro is not None
    assert ts_nano == pytest.approx(ts_micro)

    # Numeric epoch inputs.
    assert time_utils.parse_iso_ts(1700000000) == 1700000000.0
    assert time_utils.parse_iso_ts(1700000000.5) == 1700000000.5

    # Invalid / non-finite / boolean values must return None.
    for bad in (
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
        None,
        "",
        "   ",
        "not-a-timestamp",
    ):
        assert time_utils.parse_iso_ts(bad) is None


def test_safe_float_rejects_nan_inf_bool() -> None:
    assert time_utils.safe_float(3.25) == 3.25
    assert time_utils.safe_float("42.5") == 42.5
    assert time_utils.safe_float(0) == 0.0

    for bad in (
        float("nan"),
        float("inf"),
        float("-inf"),
        "nan",
        "inf",
        "-inf",
        True,
        False,
        None,
        "invalid",
    ):
        assert time_utils.safe_float(bad, default=-1.5) == -1.5


# ============================================================================
# Group 3: core/antiban.py + core/warmup_guard.py
# ============================================================================


def test_classify_http_403_strict_priority_over_tos_wording() -> None:
    tos_tail = "Note: account may be subject to TOS_VIOLATION or terms of service violation."

    # 1. AICODE_SCOPE_MISSING beats TOS wording.
    body_scope = json.dumps(
        {
            "error": {
                "code": 403,
                "message": f"Request had insufficient authentication scopes. {tos_tail}",
                "details": [{"reason": "AICODE_SCOPE_MISSING"}],
            }
        }
    )
    res_scope = antiban.classify_http_403(403, body_scope)
    assert res_scope["reason"] == "AICODE_SCOPE_MISSING"
    assert res_scope["permanent_ban"] is False
    w_scope = warmup_guard.classify_warmup_http_error(403, body_scope)
    assert w_scope["status"] == "aicode_scope_missing"

    # 2. VALIDATION_REQUIRED beats TOS wording and extracts validation_url.
    val_url = urllib.parse.urlunsplit(("https", "example.com", "/verify", "token=demo123", ""))
    body_val = json.dumps(
        {
            "error": {
                "code": 403,
                "message": f"Verification required. {tos_tail}",
                "details": [
                    {
                        "reason": "VALIDATION_REQUIRED",
                        "metadata": {"validation_url": val_url},
                    }
                ],
            }
        }
    )
    res_val = antiban.classify_http_403(403, body_val)
    assert res_val["reason"] == "VALIDATION_REQUIRED"
    assert res_val["permanent_ban"] is False
    assert res_val["validation_url"] == val_url
    assert res_val["cooldown_sec"] == antiban.VALIDATION_COOLDOWN_SECONDS
    w_val = warmup_guard.classify_warmup_http_error(403, body_val)
    assert w_val["status"] == "validation_blocked"
    assert w_val["validation_url"] == val_url

    # 3. UNSUPPORTED_LOCATION beats TOS wording.
    body_loc = json.dumps(
        {
            "error": {
                "code": 403,
                "message": f"Service is not available in your country. {tos_tail}",
                "details": [{"reason": "UNSUPPORTED_LOCATION"}],
            }
        }
    )
    res_loc = antiban.classify_http_403(403, body_loc)
    assert res_loc["reason"] == "UNSUPPORTED_LOCATION"
    assert res_loc["permanent_ban"] is False
    w_loc = warmup_guard.classify_warmup_http_error(403, body_loc)
    assert w_loc["status"] == "region_restricted"

    # 4. Pure TOS_VIOLATION classifies as permanent ban.
    body_tos = json.dumps(
        {
            "error": {
                "code": 403,
                "message": "Your account has been suspended due to terms of service violation.",
                "details": [{"reason": "TOS_VIOLATION"}],
            }
        }
    )
    res_tos = antiban.classify_http_403(403, body_tos)
    assert res_tos["reason"] == "TOS_VIOLATION"
    assert res_tos["permanent_ban"] is True
    w_tos = warmup_guard.classify_warmup_http_error(403, body_tos)
    assert w_tos["status"] == "banned"


def test_warmup_dedup_guard_ttl_pruning() -> None:
    guard = warmup_guard.WarmupDedupGuard(window_sec=120)
    t0 = 1_700_000_000

    guard.record_sent("alice@example.com", "gemini", now_ts=t0, reset_ts=t0 + 300)
    guard.record_sent("bob@example.com", "claude", now_ts=t0, reset_ts=t0 + 60)

    assert guard.is_duplicate("alice@example.com", "gemini", now_ts=t0 + 30, reset_ts=t0 + 300) is True
    assert guard.is_duplicate("alice@example.com", "gemini", now_ts=t0 + 30, reset_ts=t0 + 300, ignore_dedup=True) is False
    assert guard.is_duplicate("bob@example.com", "claude", now_ts=t0 + 30, reset_ts=t0 + 60) is True

    # At t0 + 65, bob's reset_ts has passed and must be pruned while alice remains.
    assert guard.is_duplicate("bob@example.com", "claude", now_ts=t0 + 65, reset_ts=t0 + 600) is False
    assert ("bob@example.com", "claude") not in guard._sent
    assert ("alice@example.com", "gemini") in guard._sent

    # At t0 + 125, alice's window_sec (120s) has elapsed and must be pruned.
    assert guard.is_duplicate("alice@example.com", "gemini", now_ts=t0 + 125, reset_ts=t0 + 300) is False
    assert ("alice@example.com", "gemini") not in guard._sent


# ============================================================================
# Group 4: core/switch_hardening.py + core/switcher.py
# ============================================================================


def test_hub_accounts_file_lock_is_reentrant_and_same_origin(tmp_path: Path) -> None:
    assert issubclass(switch_hardening.HubAccountsFileLock, fs_atomic.ReentrantFileLock)

    hub_dir = tmp_path / "hub"
    lock1 = switch_hardening.HubAccountsFileLock(base_dir=str(hub_dir), timeout=2.0)
    lock2 = switch_hardening.HubAccountsFileLock(base_dir=str(hub_dir), timeout=2.0)

    assert isinstance(lock1, fs_atomic.ReentrantFileLock)
    assert lock1.lock_path == lock2.lock_path

    with lock1:
        with lock2:
            assert os.path.exists(lock1.lock_path)


def test_backup_and_restore_sqlite_db_safe_cleans_wal_shm(tmp_path: Path) -> None:
    src_db = tmp_path / "state.vscdb"
    bak_db = tmp_path / "backups" / "state.vscdb.bak"

    conn = sqlite3.connect(str(src_db))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE ItemTable (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("INSERT INTO ItemTable (key, value) VALUES (?, ?)", ("user", "alice@example.com"))
    conn.commit()
    conn.close()

    assert switch_hardening.backup_sqlite_db(str(src_db), str(bak_db)) is True
    assert bak_db.is_file()
    assert stat.S_IMODE(os.stat(bak_db).st_mode) == 0o600

    # Mutate live DB and plant stale -wal / -shm sidecars.
    conn = sqlite3.connect(str(src_db))
    conn.execute("UPDATE ItemTable SET value = ? WHERE key = ?", ("corrupted@example.com", "user"))
    conn.commit()
    conn.close()

    wal_file = tmp_path / "state.vscdb-wal"
    shm_file = tmp_path / "state.vscdb-shm"
    wal_file.write_bytes(b"stale-wal-bytes")
    shm_file.write_bytes(b"stale-shm-bytes")

    # Refuse restore when IDE is active.
    assert (
        switch_hardening.restore_sqlite_db_safe(
            str(bak_db),
            str(src_db),
            is_ide_running=lambda: True,
        )
        is False
    )

    # Restore succeeds when IDE is not active and cleans up -wal / -shm.
    assert (
        switch_hardening.restore_sqlite_db_safe(
            str(bak_db),
            str(src_db),
            is_ide_running=lambda: False,
        )
        is True
    )
    assert not wal_file.exists()
    assert not shm_file.exists()

    verify_conn = sqlite3.connect(str(src_db))
    row = verify_conn.execute("SELECT value FROM ItemTable WHERE key = ?", ("user",)).fetchone()
    verify_conn.close()
    assert row == ("alice@example.com",)


def test_begin_switch_rejects_concurrent_reentry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = switch_hardening.SwitchStateStore(base_dir=str(tmp_path / "hub"))

    rec1 = store.begin_switch("alice@example.com", "bob@example.com", ttl_sec=30.0, allow_override=False)
    assert rec1["state"] == store.STATE_SWITCHING
    assert rec1["switch_epoch"] == 1

    # Same PID with allow_override=False must raise RuntimeError.
    with pytest.raises(RuntimeError, match="Switch already in progress"):
        store.begin_switch("alice@example.com", "charlie@example.com", ttl_sec=30.0, allow_override=False)

    # Different alive PID must raise RuntimeError even if allow_override=True.
    other_pid = os.getpid() + 99999
    state = store.read_state()
    state["pid"] = other_pid
    fs_atomic.atomic_write_json(store.state_file, state, mode=0o600)
    monkeypatch.setattr(switch_hardening, "_pid_is_alive", lambda p: True)

    with pytest.raises(RuntimeError, match="Switch already in progress"):
        store.begin_switch("alice@example.com", "charlie@example.com", ttl_sec=30.0, allow_override=True)

    # After commit, a new switch can proceed cleanly.
    assert store.commit_switch(rec1["switch_epoch"], switch_id=rec1["switch_id"]) is True
    rec2 = store.begin_switch("bob@example.com", "charlie@example.com", ttl_sec=30.0, allow_override=False)
    assert rec2["switch_epoch"] == 2


def test_safe_expires_in_boundaries() -> None:
    assert switcher_mod._safe_expires_in(1800) == 1800
    assert switcher_mod._safe_expires_in("3600") == 3600
    assert switcher_mod._safe_expires_in(10) == 60
    assert switcher_mod._safe_expires_in(86400 * 90) == 86400 * 30

    for bad in (0, -5, float("nan"), float("inf"), float("-inf"), None, "bad"):
        assert switcher_mod._safe_expires_in(bad, default=3600) == 3600


def test_replay_incomplete_switch_journal_clean_returns_immediately(tmp_path: Path) -> None:
    hub_dir = tmp_path / "clean_hub"
    hub_dir.mkdir(parents=True, exist_ok=True)
    res = switcher_mod.replay_incomplete_switch_journal(str(hub_dir))
    assert res == {"replayed": False, "status": "clean"}


# ============================================================================
# Group 5: core/rotator.py
# ============================================================================


def test_rotator_bucket_cooldown_dual_write_and_isolation(tmp_path: Path) -> None:
    hub_dir = tmp_path / "rot_hub"
    (hub_dir / "data").mkdir(parents=True, exist_ok=True)
    rot = rotator_mod.AntigravityQuotaRotator(data_dir=str(hub_dir))

    now_ts = time.time()
    until_ts = now_ts + 1800.0
    assert rot._set_bucket_cooldown("alice@example.com", "claude", until_ts) is True

    bucket_path = hub_dir / "bucket_cooldowns.json"
    flat_path = hub_dir / "rotator_cooldowns.json"
    assert bucket_path.is_file()
    assert flat_path.is_file()

    bucket_raw = json.loads(bucket_path.read_text(encoding="utf-8"))
    flat_raw = json.loads(flat_path.read_text(encoding="utf-8"))

    # String key "email|bucket" with no tuple keys; flat file preserves {email: float}.
    assert "alice@example.com|claude" in bucket_raw
    assert all(isinstance(k, str) and "|" in k for k in bucket_raw.keys())
    assert flat_raw == {"alice@example.com": pytest.approx(until_ts)}

    # Reload from disk into a fresh rotator instance to verify persistence compatibility.
    rot2 = rotator_mod.AntigravityQuotaRotator(data_dir=str(hub_dir))
    assert rot2._is_in_bucket_cooldown("alice@example.com", "claude", now_ts) is True
    assert rot2._is_in_bucket_cooldown("alice@example.com", "gemini", now_ts) is False

    # Claude cooldown must NOT pollute Gemini standby selection.
    accounts = {
        "active@example.com": {
            "email": "active@example.com",
            "tier": "PAID_PRO",
            "has_5h": True,
            "refresh_token": "rt-active",
            "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0},
            "claude": {"quota_5h": 0.0, "quota_weekly": 0.0},
        },
        "alice@example.com": {
            "email": "alice@example.com",
            "tier": "PAID_PRO",
            "has_5h": True,
            "claude_version": "5.5",
            "refresh_token": "rt-alice",
            "gemini": {"quota_5h": 0.95, "quota_weekly": 0.90},
            "claude": {"quota_5h": 0.95, "quota_weekly": 0.90},
        },
    }
    picked_gemini = rot2.pick_best_standby_account(accounts, "active@example.com", rot_mode="gemini")
    picked_claude = rot2.pick_best_standby_account(accounts, "active@example.com", rot_mode="opus_55")
    assert picked_gemini == "alice@example.com"
    assert picked_claude is None


def test_rotator_free_account_429_does_not_write_quota_5h_zero(tmp_path: Path) -> None:
    hub_dir = tmp_path / "free_hub"
    (hub_dir / "data").mkdir(parents=True, exist_ok=True)
    fs_atomic.atomic_write_json(
        str(hub_dir / "auto_rotation_config.json"),
        {"mode": "free_only", "enabled": True},
    )
    fs_atomic.atomic_write_json(
        str(hub_dir / "data" / "accounts_hub.json"),
        {
            "active_email": "free@example.com",
            "accounts": {
                "free@example.com": {
                    "email": "free@example.com",
                    "tier": "FREE",
                    "has_5h": False,
                    "refresh_token": "rt-free",
                    "gemini": {"quota_weekly": 0.60},
                },
            },
            "last_updated": int(time.time()),
        },
    )

    rot = rotator_mod.AntigravityQuotaRotator(data_dir=str(hub_dir))
    rot.last_full_refresh_ts = time.time()

    class _FakeWatcher:
        def poll(self, now_ts: float = 0.0) -> Dict[str, Any]:
            return {
                "bucket": "gemini",
                "bucket_explicit": True,
                "reset_sec": 300,
                "quota_confirmed": True,
                "line": "HTTP 429 RESOURCE_EXHAUSTED Resets in 5m",
            }

        def anchor_eof(self) -> None:
            return None

    rot.log_watcher = _FakeWatcher()
    rot.check_and_rotate_once()

    saved = rot.switcher.load_hub_accounts()
    free_gemini = saved["accounts"]["free@example.com"]["gemini"]
    assert "quota_5h" not in free_gemini
    assert free_gemini.get("cooldown_until", 0) > time.time()


def test_rotator_post_switch_lock_cleanup_preserves_next_email_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub_dir = tmp_path / "lock_hub"
    (hub_dir / "data").mkdir(parents=True, exist_ok=True)
    fs_atomic.atomic_write_json(
        str(hub_dir / "auto_rotation_config.json"),
        {"mode": "gemini", "enabled": True},
    )

    def _seed_accounts() -> None:
        fs_atomic.atomic_write_json(
            str(hub_dir / "data" / "accounts_hub.json"),
            {
                "active_email": "alice@example.com",
                "accounts": {
                    "alice@example.com": {
                        "email": "alice@example.com",
                        "tier": "PAID_PRO",
                        "has_5h": True,
                        "refresh_token": "rt-alice",
                        "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0},
                    },
                    "bob@example.com": {
                        "email": "bob@example.com",
                        "tier": "PAID_PRO",
                        "has_5h": True,
                        "refresh_token": "rt-bob",
                        "gemini": {"quota_5h": 0.90, "quota_weekly": 0.90},
                    },
                },
                "last_updated": int(time.time()),
            },
        )

    lock_path = hub_dir / "manual_override_lock.json"

    # Case 1: manual lock points to next_email (bob@example.com) -> must NOT be deleted.
    _seed_accounts()
    fs_atomic.atomic_write_json(
        str(lock_path),
        {"locked_email": "bob@example.com", "locked_until": time.time() + 600},
    )
    rot1 = rotator_mod.AntigravityQuotaRotator(data_dir=str(hub_dir))
    rot1.last_full_refresh_ts = time.time()
    rot1.log_watcher = None
    monkeypatch.setattr(rot1.switcher, "switch_account", lambda target, **kw: (True, f"switched to {target}"))

    assert rot1.check_and_rotate_once() is True
    assert lock_path.is_file()
    assert json.loads(lock_path.read_text(encoding="utf-8"))["locked_email"] == "bob@example.com"

    # Case 2: manual lock points to old active_email (alice@example.com) -> SHOULD be cleared.
    _seed_accounts()
    fs_atomic.atomic_write_json(
        str(lock_path),
        {"locked_email": "alice@example.com", "locked_until": time.time() + 600},
    )
    rot2 = rotator_mod.AntigravityQuotaRotator(data_dir=str(hub_dir))
    rot2.last_full_refresh_ts = time.time()
    rot2.log_watcher = None
    monkeypatch.setattr(rot2.switcher, "switch_account", lambda target, **kw: (True, f"switched to {target}"))

    assert rot2.check_and_rotate_once() is True
    assert not lock_path.exists()


# ============================================================================
# Group 6: core/recovery.py + core/ls_discovery.py
# ============================================================================


def test_is_root_user_session_fail_closed_on_timeout_or_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mgr = recovery.AntigravitySessionRecoveryManager(
        brain_dir=str(tmp_path / "brain"),
        snapshot_path=str(tmp_path / "pre_switch_snapshot.json"),
    )
    monkeypatch.setattr(recovery, "LANGUAGE_SERVER_BIN", "/usr/bin/fake_language_server")
    monkeypatch.setattr(mgr, "get_execution_env", lambda: {})

    # TimeoutExpired -> fail-closed False.
    def _raise_timeout(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(cmd="fake", timeout=3)

    monkeypatch.setattr(recovery.subprocess, "run", _raise_timeout)
    assert mgr.is_root_user_session("sess-timeout") is False

    # Generic OSError -> fail-closed False.
    def _raise_oserror(*args: Any, **kwargs: Any) -> Any:
        raise OSError("exec failure")

    monkeypatch.setattr(recovery.subprocess, "run", _raise_oserror)
    assert mgr.is_root_user_session("sess-oserr") is False

    # Non-zero return code -> fail-closed False.
    monkeypatch.setattr(
        recovery.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="err"),
    )
    assert mgr.is_root_user_session("sess-rc1") is False

    # Valid root metadata -> True.
    root_payload = json.dumps(
        {
            "response": {
                "conversationMetadata": {
                    "metadata": {
                        "parentConversationId": "",
                        "nestingDepth": 0,
                        "subagentSpec": None,
                    }
                }
            }
        }
    )
    monkeypatch.setattr(
        recovery.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(args=[], returncode=0, stdout=root_payload, stderr=""),
    )
    assert mgr.is_root_user_session("sess-root") is True


def test_parse_http_port_validation() -> None:
    assert ls_discovery._parse_http_port(1) == 1
    assert ls_discovery._parse_http_port(8080) == 8080
    assert ls_discovery._parse_http_port(65535) == 65535
    assert ls_discovery._parse_http_port(" 42000 ") == 42000

    for bad in (
        None,
        True,
        False,
        0,
        -1,
        65536,
        99999,
        3.14,
        "",
        "   ",
        "abc",
        "8080abc",
        "-80",
        [],
        {},
    ):
        assert ls_discovery._parse_http_port(bad) is None


def test_pre_switch_snapshot_kept_until_delivery_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snap_path = tmp_path / "pre_switch_snapshot.json"
    fs_atomic.atomic_write_json(
        str(snap_path),
        {
            "schema": 2,
            "captured_at": time.time(),
            "sessions": [
                {"session_id": "sess-1", "last_user_prompt": "continue task 1", "subagents": []},
                {"session_id": "sess-2", "last_user_prompt": "continue task 2", "subagents": []},
            ],
        },
    )

    mgr = recovery.AntigravitySessionRecoveryManager(
        brain_dir=str(tmp_path / "brain"),
        snapshot_path=str(snap_path),
    )

    observed_during_delivery: List[bool] = []

    def _fake_deliver(session_id: str, prompt: str, title: str = "") -> bool:
        # Snapshot file MUST still exist on disk while delivery is in progress.
        observed_during_delivery.append(snap_path.is_file())
        return True

    monkeypatch.setattr(mgr, "deliver_resume_message_to_session", _fake_deliver)

    count = mgr.batch_recover_all_working_sessions()
    assert count == 2
    assert observed_during_delivery == [True, True]
    # Only deleted after delivery completes.
    assert not snap_path.exists()


# ============================================================================
# Group 7: core/http_utils.py
# ============================================================================


def test_safe_decode_resp_bounded_read() -> None:
    class _TrackingStream:
        def __init__(self, payload: bytes) -> None:
            self._buf = io.BytesIO(payload)
            self.read_sizes: List[int] = []

        def read(self, n: int = -1) -> bytes:
            self.read_sizes.append(n)
            return self._buf.read(n)

    stream = _TrackingStream(b"A" * 1024)
    decoded = http_utils.safe_decode_resp(stream, max_bytes=32)
    assert decoded == "A" * 32
    assert stream.read_sizes == [33]

    # Direct bytes, str, None, and invalid UTF-8 bytes.
    assert http_utils.safe_decode_resp(b"hello world", max_bytes=5) == "hello"
    assert http_utils.safe_decode_resp("abcdef", max_bytes=3) == "abc"
    assert http_utils.safe_decode_resp(None, max_bytes=10) == ""
    assert "\ufffd" in http_utils.safe_decode_resp(b"\xff\xfevalid", max_bytes=10)


def test_build_account_opener_empty_proxy_forces_direct(monkeypatch: pytest.MonkeyPatch) -> None:
    proxy_env_val = urllib.parse.urlunsplit(("http", "127.0.0.1:9999", "", "", ""))
    proxy_explicit = urllib.parse.urlunsplit(("http", "127.0.0.1:7890", "", "", ""))
    proxy_bad = urllib.parse.urlunsplit(("ftp", "127.0.0.1:2121", "", "", ""))

    monkeypatch.setenv("HTTP_PROXY", proxy_env_val)
    monkeypatch.setenv("HTTPS_PROXY", proxy_env_val)

    # Empty proxy_url passes ProxyHandler({}) so env proxies are bypassed (direct connection).
    direct_opener = http_utils.build_account_opener("")
    proxy_handlers = [h for h in direct_opener.handlers if isinstance(h, urllib.request.ProxyHandler)]
    assert proxy_handlers == []
    assert not any(isinstance(h, urllib.request.ProxyHandler) for h in direct_opener.handle_open.get("http", []))
    assert not any(isinstance(h, urllib.request.ProxyHandler) for h in direct_opener.handle_open.get("https", []))

    # Valid proxy URL configures explicit proxy handler.
    proxied_opener = http_utils.build_account_opener(proxy_explicit)
    proxied_handlers = [h for h in proxied_opener.handlers if isinstance(h, urllib.request.ProxyHandler)]
    assert len(proxied_handlers) == 1
    assert proxied_handlers[0].proxies == {
        "http": proxy_explicit,
        "https": proxy_explicit,
    }

    # Disallowed schemes fail closed with ValueError to prevent IP leaks.
    with pytest.raises(ValueError):
        http_utils.build_account_opener(proxy_bad)
    with pytest.raises(ValueError):
        http_utils.build_account_opener("socks5://127.0.0.1:1080")


# ============================================================================
# Group 8: v6.0.1 Linux Headless Secret Service & macOS Keychain Fail-Closed
# ============================================================================


def test_linux_headless_secret_service_unavailable_does_not_abort_2pc_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core import credential_contract

    hub_dir = tmp_path / "linux_headless_hub"
    (hub_dir / "data").mkdir(parents=True, exist_ok=True)
    mgr = switcher_mod.AntigravityPhysicalManager(data_dir=str(hub_dir))

    monkeypatch.setattr(credential_contract.sys, "platform", "linux")
    monkeypatch.setattr(switcher_mod.sys, "platform", "linux")

    # Case 1: secret-tool binary missing (FileNotFoundError) -> UNAVAILABLE, snapshot proceeds
    def _raise_fnf(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError("secret-tool")

    monkeypatch.setattr(credential_contract.subprocess, "run", _raise_fnf)
    raw, status = credential_contract.read_keychain_slot_raw(credential_contract.LEGACY_ACCOUNT)
    assert raw is None
    assert status == "UNAVAILABLE"

    snap, err = mgr._capture_in_memory_2pc_snapshot(unified_sync_enabled=True)
    assert isinstance(snap, dict)
    assert err == ""
    assert snap["legacy_kc_raw"] is None
    assert snap["legacy_kc_status"] == "UNAVAILABLE"
    assert snap["unified_kc_raw"] is None
    assert snap["unified_kc_status"] == "UNAVAILABLE"

    # Case 2: headless D-Bus error stderr -> UNAVAILABLE, snapshot proceeds
    monkeypatch.setattr(
        credential_contract.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="",
            stderr="Cannot autolaunch D-Bus without X11 $DISPLAY",
        ),
    )
    raw_dbus, status_dbus = credential_contract.read_keychain_slot_raw(credential_contract.LEGACY_ACCOUNT)
    assert raw_dbus is None
    assert status_dbus == "UNAVAILABLE"

    snap_dbus, err_dbus = mgr._capture_in_memory_2pc_snapshot(unified_sync_enabled=True)
    assert isinstance(snap_dbus, dict)
    assert err_dbus == ""
    assert snap_dbus["legacy_kc_raw"] is None
    assert snap_dbus["legacy_kc_status"] == "UNAVAILABLE"

    # Case 3: locked Secret Service collection -> LOCKED, snapshot still aborts fail-closed
    monkeypatch.setattr(
        credential_contract.subprocess,
        "run",
        lambda *a, **kw: subprocess.CompletedProcess(
            args=[],
            returncode=1,
            stdout="",
            stderr="secret-tool: Collection is locked",
        ),
    )
    raw_locked, status_locked = credential_contract.read_keychain_slot_raw(credential_contract.LEGACY_ACCOUNT)
    assert raw_locked is None
    assert status_locked == "LOCKED"

    snap_locked, err_locked = mgr._capture_in_memory_2pc_snapshot(unified_sync_enabled=True)
    assert snap_locked is None
    assert "已锁定" in err_locked


def test_darwin_locked_keychain_still_fails_closed_in_2pc_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub_dir = tmp_path / "darwin_locked_hub"
    (hub_dir / "data").mkdir(parents=True, exist_ok=True)
    mgr = switcher_mod.AntigravityPhysicalManager(data_dir=str(hub_dir))

    monkeypatch.setattr(switcher_mod.sys, "platform", "darwin")
    monkeypatch.setattr(switcher_mod, "read_keychain_slot_raw", lambda *a, **kw: (None, "LOCKED"))

    snap, err = mgr._capture_in_memory_2pc_snapshot(unified_sync_enabled=True)
    assert snap is None
    assert "已锁定" in err

