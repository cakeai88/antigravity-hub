#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v5.9.7 GD-9 回归单测：aicode scope 硬跳过、notFullyIdle 活跃传播、热切二次稳定驻留校验。"""

import datetime
import io
import json
import os
import time
from unittest.mock import patch

import pytest

from core.recovery import AntigravitySessionRecoveryManager
from core.rotator import AntigravityQuotaRotator
from core.switcher import AntigravityPhysicalManager


def _make_account(
    email: str,
    *,
    q_5h: float = 1.0,
    q_wk: float = 0.8,
    aicode_scope_missing: bool = False,
    reset_hours: int = 24,
) -> dict:
    reset_iso = (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=reset_hours)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "email": email,
        "refresh_token": f"rt_stub_{email}",
        "tier": "PRO",
        "has_5h": True,
        "aicode_scope_missing": aicode_scope_missing,
        "gemini": {
            "quota_5h": q_5h,
            "quota_weekly": q_wk,
            "reset_time_weekly": reset_iso,
            "reset_time": reset_iso,
        },
        "claude": {
            "quota_5h": q_5h,
            "quota_weekly": q_wk,
            "reset_time_weekly": reset_iso,
            "reset_time": reset_iso,
        },
    }


def _write_clean_transcript(brain_dir: str, session_id: str) -> str:
    logs_dir = os.path.join(brain_dir, session_id, ".system_generated", "logs")
    os.makedirs(logs_dir, exist_ok=True)
    tpath = os.path.join(logs_dir, "transcript.jsonl")
    records = [
        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "Run background audit"},
        {"type": "PLANNER_RESPONSE", "status": "DONE", "content": "Started background task.", "tool_calls": [{"name": "invoke_subagent", "args": {"Role": "Auditor"}}]},
        {"type": "PLANNER_RESPONSE", "status": "DONE", "content": "Waiting for background results.", "tool_calls": []},
    ]
    with open(tpath, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")
    return tpath


class _FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestRotatorAicodeScopeGuard:
    @pytest.mark.parametrize("strategy", ["drain-first", "highest-quota"])
    def test_skips_aicode_scope_missing_and_picks_healthy(self, tmp_path, strategy):
        rotator = AntigravityQuotaRotator(data_dir=str(tmp_path))
        accounts = {
            "active@example.com": _make_account("active@example.com", q_5h=0.0, q_wk=0.5),
            "missing_scope@example.com": _make_account(
                "missing_scope@example.com",
                q_5h=1.0,
                q_wk=0.3 if strategy == "drain-first" else 0.99,
                aicode_scope_missing=True,
                reset_hours=12,
            ),
            "healthy@example.com": _make_account(
                "healthy@example.com",
                q_5h=1.0,
                q_wk=0.75,
                aicode_scope_missing=False,
                reset_hours=48,
            ),
        }

        picked = rotator.pick_best_standby_account(
            accounts,
            current_email="active@example.com",
            rot_mode="gemini",
            strategy=strategy,
        )
        assert picked == "healthy@example.com"

    @pytest.mark.parametrize("strategy", ["drain-first", "highest-quota"])
    def test_returns_none_when_all_standby_missing_aicode_scope(self, tmp_path, strategy):
        rotator = AntigravityQuotaRotator(data_dir=str(tmp_path))
        accounts = {
            "active@example.com": _make_account("active@example.com", q_5h=0.0, q_wk=0.2),
            "missing_a@example.com": _make_account(
                "missing_a@example.com", q_5h=1.0, q_wk=0.9, aicode_scope_missing=True
            ),
            "missing_b@example.com": _make_account(
                "missing_b@example.com", q_5h=1.0, q_wk=0.6, aicode_scope_missing=True
            ),
        }

        picked = rotator.pick_best_standby_account(
            accounts,
            current_email="active@example.com",
            rot_mode="gemini",
            strategy=strategy,
        )
        assert picked is None


class TestRecoveryNotFullyIdle:
    def test_captures_idle_root_with_not_fully_idle_and_skips_done_roots(self, tmp_path):
        brain_dir = str(tmp_path / "brain")
        snap_path = str(tmp_path / "snapshot.json")
        mgr = AntigravitySessionRecoveryManager(brain_dir=brain_dir, snapshot_path=snap_path)

        _write_clean_transcript(brain_dir, "root-not-fully-idle")
        _write_clean_transcript(brain_dir, "root-done-false")
        _write_clean_transcript(brain_dir, "root-done-missing")

        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        live_trajectories = {
            "root-not-fully-idle": {
                "status": "CASCADE_RUN_STATUS_IDLE",
                "notFullyIdle": True,
                "latestExecutorTerminationReason": "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
                "lastModifiedTime": now_iso,
                "trajectoryMetadata": {"nestingDepth": 0},
            },
            "root-done-false": {
                "status": "CASCADE_RUN_STATUS_IDLE",
                "notFullyIdle": False,
                "latestExecutorTerminationReason": "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
                "lastModifiedTime": now_iso,
                "trajectoryMetadata": {"nestingDepth": 0},
            },
            "root-done-missing": {
                "status": "CASCADE_RUN_STATUS_IDLE",
                "latestExecutorTerminationReason": "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
                "lastModifiedTime": now_iso,
                "trajectoryMetadata": {"nestingDepth": 0},
            },
        }

        active = mgr.scan_active_sessions(live_trajectories=live_trajectories)
        active_ids = [s["session_id"] for s in active]
        assert active_ids == ["root-not-fully-idle"]

    def test_propagates_subagent_not_fully_idle_to_root(self, tmp_path):
        brain_dir = str(tmp_path / "brain")
        snap_path = str(tmp_path / "snapshot.json")
        mgr = AntigravitySessionRecoveryManager(brain_dir=brain_dir, snapshot_path=snap_path)

        _write_clean_transcript(brain_dir, "root-parent-001")
        _write_clean_transcript(brain_dir, "sub-child-001")

        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        live_trajectories = {
            "root-parent-001": {
                "status": "CASCADE_RUN_STATUS_IDLE",
                "notFullyIdle": False,
                "latestExecutorTerminationReason": "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
                "lastModifiedTime": now_iso,
                "trajectoryMetadata": {"nestingDepth": 0},
            },
            "sub-child-001": {
                "status": "CASCADE_RUN_STATUS_IDLE",
                "notFullyIdle": True,
                "latestExecutorTerminationReason": "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
                "lastModifiedTime": now_iso,
                "trajectoryMetadata": {
                    "nestingDepth": 1,
                    "parentConversationId": "root-parent-001",
                    "rootConversationId": "root-parent-001",
                },
            },
        }

        assert mgr.check_subagent_is_active("sub-child-001", live_trajectories=live_trajectories) is True
        active = mgr.scan_active_sessions(live_trajectories=live_trajectories)
        active_ids = [s["session_id"] for s in active]
        assert active_ids == ["root-parent-001"]


class TestSwitcherStabilityDwellAndScope:
    def test_requires_two_consecutive_stable_probes_across_transient_logout(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ANTIGRAVITY_FAST_TEST", "1")
        daemon_dir = tmp_path / ".gemini" / "antigravity" / "daemon"
        daemon_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("HOME", str(tmp_path))

        mgr = AntigravityPhysicalManager(data_dir=str(tmp_path / "hub"))
        healthy_payload = {
            "userStatus": {
                "email": "target@example.com",
                "cascadeModelConfigData": {"clientModelConfigs": [{"label": "model-a"}]},
            }
        }
        dropped_payload = {
            "userStatus": {
                "email": "",
                "cascadeModelConfigData": {"clientModelConfigs": []},
            }
        }
        responses = [healthy_payload, dropped_payload, healthy_payload, healthy_payload]
        call_count = {"n": 0}

        def fake_urlopen(req, timeout=1.5):
            idx = min(call_count["n"], len(responses) - 1)
            call_count["n"] += 1
            return _FakeHTTPResponse(responses[idx])

        daemon_entries = [{"pid": 4242, "httpPort": 19999, "csrfToken": "csrf-test"}]
        with patch("core.ls_discovery.find_live_daemon_entries", return_value=daemon_entries), \
             patch("core.ls_discovery.is_ssh_orphan_ls_pid", return_value=False), \
             patch("core.switcher.direct_urlopen", side_effect=fake_urlopen):
            ok = mgr._wait_for_language_server_ready(
                "4242",
                target_email="target@example.com",
                max_wait_sec=2.0,
            )

        assert ok is True
        assert call_count["n"] == 4

    def test_returns_false_when_logout_persists_until_timeout(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ANTIGRAVITY_FAST_TEST", "1")
        daemon_dir = tmp_path / ".gemini" / "antigravity" / "daemon"
        daemon_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("HOME", str(tmp_path))

        mgr = AntigravityPhysicalManager(data_dir=str(tmp_path / "hub"))
        healthy_payload = {
            "userStatus": {
                "email": "target@example.com",
                "cascadeModelConfigData": {"clientModelConfigs": [{"label": "model-a"}]},
            }
        }
        dropped_payload = {
            "userStatus": {
                "email": "",
                "cascadeModelConfigData": {"clientModelConfigs": []},
            }
        }
        call_count = {"n": 0}

        def fake_urlopen(req, timeout=1.5):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return _FakeHTTPResponse(healthy_payload)
            return _FakeHTTPResponse(dropped_payload)

        daemon_entries = [{"pid": 4242, "httpPort": 19999, "csrfToken": "csrf-test"}]
        with patch("core.ls_discovery.find_live_daemon_entries", return_value=daemon_entries), \
             patch("core.ls_discovery.is_ssh_orphan_ls_pid", return_value=False), \
             patch("core.switcher.direct_urlopen", side_effect=fake_urlopen):
            ok = mgr._wait_for_language_server_ready(
                "4242",
                target_email="target@example.com",
                max_wait_sec=0.35,
            )

        assert ok is False
        assert call_count["n"] >= 2

    def test_sync_local_credentials_omits_aicode_scope_when_missing(self, tmp_path, monkeypatch):
        oauth_path = tmp_path / "oauth_creds.json"
        gacc_path = tmp_path / "google_accounts.json"
        monkeypatch.setenv("HOME", str(tmp_path))
        mgr = AntigravityPhysicalManager(data_dir=str(tmp_path / "hub"))

        with patch("core.switcher.OAUTH_CREDS_PATH", str(oauth_path)), \
             patch("core.switcher.GOOGLE_ACCOUNTS_PATH", str(gacc_path)), \
             patch("core.switcher.sync_state_vscdb_onboarding", return_value=True):
            mgr.sync_local_credentials(
                "user@example.com",
                "at_1",
                "rt_1",
                time.time() + 3600,
                aicode_scope_missing=True,
            )
            data_missing = json.loads(oauth_path.read_text(encoding="utf-8"))
            assert "https://www.googleapis.com/auth/aicode" not in data_missing["scope"]

            mgr.sync_local_credentials(
                "user@example.com",
                "at_2",
                "rt_2",
                time.time() + 3600,
                aicode_scope_missing=False,
            )
            data_full = json.loads(oauth_path.read_text(encoding="utf-8"))
            assert "https://www.googleapis.com/auth/aicode" in data_full["scope"]
