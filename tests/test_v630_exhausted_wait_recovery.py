#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_v630_exhausted_wait_recovery.py
v6.3.0 regression and contract tests for exhausted-wait parked session recovery.

Covers:
1. Parking to exhausted_wait_sessions.json (0o600), merge dedup, preserving parked_at/bucket/wake_attempts.
2. Long-cooldown recovery (>180s error grace, e.g. 2h) after empty pre_switch_snapshot, waiting for LS models ready first.
3. Strict validation & LS online/offline ordering: RUNNING with stale USER_CANCELED, IDLE USER_CANCELED/NO_TOOL_CALL,
   missing trajectory, cleanly_finished, missing transcript, >24h TTL, LS offline skip, auto-unlink when all expired.
4. Dedup across snapshot+parked, separate snapshot vs parked cleanup on partial failure, conditional removal on concurrent
   updated_at change, tail [Quota Ready] dedup, and wake_attempts >= 3 loop guard.
5. switcher.switch_account integration: empty snapshot + parked async relay, non-default data_dir isolation, FREE target
   available_buckets={"gemini"} preserving claude parked entries.
6. rotator.check_and_rotate_once integration: no_standby immediate park + 30s throttle, same-account bucket-aware
   self-recovery (FREE with default claude.quota_weekly=1.0 never wakes claude), <30s same-account guard.
7. ENGINE.rotate_on_429 pool_exhausted branch triggers rotator.recovery.park_exhausted_sessions.
8. Zero regression: without exhausted_wait_sessions.json, empty snapshot [] does 0 scan, 0 LS query, 0 delivery.
"""

import datetime
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.recovery import AntigravitySessionRecoveryManager
from core.rotator import AntigravityQuotaRotator
from core.switcher import AntigravityPhysicalManager
import hub.server as server


def _iso_ago(seconds_ago: float) -> str:
    dt = datetime.datetime.fromtimestamp(time.time() - seconds_ago, tz=datetime.timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def _write_transcript(brain_dir: str, sid: str, entries: list, mtime_offset: float = 0.0) -> str:
    tpath = os.path.join(brain_dir, sid, ".system_generated", "logs", "transcript.jsonl")
    os.makedirs(os.path.dirname(tpath), exist_ok=True)
    with open(tpath, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    ts = time.time() - mtime_offset
    os.utime(tpath, (ts, ts))
    return tpath


BASE_USER = {"source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE", "content": "Fix unit tests"}
STEP_GEN = {"type": "GENERIC", "content": "working"}
DONE_PLANNER = {
    "source": "MODEL",
    "type": "PLANNER_RESPONSE",
    "status": "DONE",
    "tool_calls": [],
    "content": "All done.",
}
TOOL_PLANNER = {
    "source": "MODEL",
    "type": "PLANNER_RESPONSE",
    "status": "DONE",
    "tool_calls": [{"name": "run_command", "args": {}}],
    "content": "",
}


def _make_root_traj(sid: str, status: str, term_reason: str, ago_sec: float = 10.0) -> dict:
    return {
        "status": status,
        "latestExecutorTerminationReason": term_reason,
        "lastModifiedTime": _iso_ago(ago_sec),
        "trajectoryMetadata": {
            "nestingDepth": 0,
            "parentConversationId": "",
            "rootConversationId": sid,
        },
    }


def _make_sub_traj(sid: str, parent_sid: str, status: str = "CASCADE_RUN_STATUS_RUNNING") -> dict:
    return {
        "status": status,
        "latestExecutorTerminationReason": "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
        "lastModifiedTime": _iso_ago(5.0),
        "trajectoryMetadata": {
            "nestingDepth": 1,
            "parentConversationId": parent_sid,
            "rootConversationId": parent_sid,
            "subagentSpec": {"name": "worker"},
        },
    }


class TestV630ExhaustedWaitRecovery(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.brain_dir = os.path.join(self.tmpdir.name, "brain")
        self.data_dir = os.path.join(self.tmpdir.name, "hub")
        os.makedirs(self.brain_dir, exist_ok=True)
        os.makedirs(os.path.join(self.data_dir, "data"), exist_ok=True)
        self.snap_path = os.path.join(self.data_dir, "data", "pre_switch_snapshot.json")
        self.mgr = AntigravitySessionRecoveryManager(
            brain_dir=self.brain_dir,
            snapshot_path=self.snap_path,
        )

    def tearDown(self):
        self.tmpdir.cleanup()

    # 1. Park persistence, 0o600 mode, merge dedup, preserving parked_at/bucket/wake_attempts
    def test_01_park_persistence_mode_and_merge_dedup(self):
        sid_run = "1111aaaa2222bbbb3333cccc44440001"
        sid_err = "1111aaaa2222bbbb3333cccc44440002"
        sid_sub = "1111aaaa2222bbbb3333cccc44440003"
        sid_done = "1111aaaa2222bbbb3333cccc44440004"

        _write_transcript(self.brain_dir, sid_run, [BASE_USER, STEP_GEN, TOOL_PLANNER], mtime_offset=5)
        _write_transcript(self.brain_dir, sid_err, [BASE_USER, STEP_GEN, TOOL_PLANNER], mtime_offset=20)
        _write_transcript(self.brain_dir, sid_sub, [BASE_USER, STEP_GEN, TOOL_PLANNER], mtime_offset=3)
        _write_transcript(self.brain_dir, sid_done, [BASE_USER, STEP_GEN, DONE_PLANNER], mtime_offset=10)

        live_trajs = {
            sid_run: _make_root_traj(sid_run, "CASCADE_RUN_STATUS_RUNNING", "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL", 5),
            sid_err: _make_root_traj(sid_err, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 20),
            sid_sub: _make_sub_traj(sid_sub, sid_run),
            sid_done: _make_root_traj(sid_done, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL", 10),
        }

        added = self.mgr.park_exhausted_sessions(
            exhausted_email="alpha@example.com",
            bucket="gemini",
            reason="pool_exhausted",
            live_trajectories=live_trajs,
        )
        self.assertEqual(added, 2)
        self.assertTrue(os.path.isfile(self.mgr.exhausted_wait_path))
        file_mode = stat.S_IMODE(os.stat(self.mgr.exhausted_wait_path).st_mode)
        self.assertEqual(file_mode, 0o600)

        parked = self.mgr.load_parked_exhausted_sessions()
        self.assertEqual(set(parked.keys()), {sid_run, sid_err})
        self.assertNotIn(sid_sub, parked)
        self.assertNotIn(sid_done, parked)

        orig_parked_at = parked[sid_run]["parked_at"]
        # Seed wake_attempts = 1 on disk to verify re-parking preserves it
        with open(self.mgr.exhausted_wait_path, "r", encoding="utf-8") as f:
            raw_doc = json.load(f)
        raw_doc["sessions"][sid_run]["wake_attempts"] = 1
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(raw_doc, f)

        time.sleep(0.02)
        added_again = self.mgr.park_exhausted_sessions(
            exhausted_email="beta@example.com",
            bucket="claude",
            reason="no_dual_healthy_standby",
            live_trajectories=live_trajs,
        )
        self.assertEqual(added_again, 0)

        parked_after = self.mgr.load_parked_exhausted_sessions()
        self.assertEqual(set(parked_after.keys()), {sid_run, sid_err})
        self.assertEqual(parked_after[sid_run]["parked_at"], orig_parked_at)
        self.assertEqual(parked_after[sid_run]["bucket"], "gemini")
        self.assertEqual(parked_after[sid_run].get("wake_attempts", 0), 1)
        self.assertEqual(parked_after[sid_run].get("reason"), "no_dual_healthy_standby")
        self.assertEqual(parked_after[sid_run].get("exhausted_email"), "beta@example.com")

    # 2. Long cooldown recovery (2 hours > 180s window) with _wait_until_ls_models_ready before LS query
    def test_02_long_cooldown_2h_recovery_waits_ls_ready_then_cleans_up(self):
        sid_2h = "2222aaaa3333bbbb4444cccc55550001"
        tpath = _write_transcript(self.brain_dir, sid_2h, [BASE_USER, STEP_GEN, TOOL_PLANNER], mtime_offset=7200)

        now_ts = time.time()
        parked_payload = {
            "schema": 1,
            "updated_at": now_ts - 7200,
            "sessions": {
                sid_2h: {
                    "session_id": sid_2h,
                    "session_dir": os.path.join(self.brain_dir, sid_2h),
                    "transcript_path": tpath,
                    "last_modified": now_ts - 7200,
                    "last_user_prompt": "Fix unit tests",
                    "subagents": [],
                    "active_subagents": [],
                    "has_active_subagents": False,
                    "parked_at": now_ts - 7200,
                    "updated_at": now_ts - 7200,
                    "exhausted_email": "alpha@example.com",
                    "bucket": "gemini",
                    "reason": "pool_exhausted",
                    "wake_attempts": 0,
                }
            },
        }
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(parked_payload, f)

        live_trajs = {
            sid_2h: _make_root_traj(sid_2h, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 7200),
        }

        with patch.object(self.mgr, "query_live_cascade_trajectories", return_value=live_trajs):
            snapped = self.mgr.pre_switch_snapshot()
        self.assertEqual(snapped, [])

        call_order = []

        def _fake_wait_ready(*args, **kwargs):
            call_order.append("wait_ready")
            return True

        def _fake_query_ls(*args, **kwargs):
            call_order.append("query_ls")
            return live_trajs

        delivered = []

        def _fake_deliver(sid, prompt, **kwargs):
            call_order.append("deliver")
            delivered.append((sid, prompt))
            return True

        with patch.object(self.mgr, "_wait_until_ls_models_ready", side_effect=_fake_wait_ready), \
             patch.object(self.mgr, "query_live_cascade_trajectories", side_effect=_fake_query_ls), \
             patch.object(self.mgr, "deliver_resume_message_to_session", side_effect=_fake_deliver):
            count = self.mgr.batch_recover_all_working_sessions(preloaded_sessions=[])

        self.assertEqual(count, 1)
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0][0], sid_2h)
        self.assertIn("[Quota Ready]", delivered[0][1])
        self.assertIn("wait_ready", call_order)
        self.assertIn("query_ls", call_order)
        self.assertLess(call_order.index("wait_ready"), call_order.index("query_ls"))
        self.assertFalse(os.path.exists(self.mgr.exhausted_wait_path))

    # 3. Strict filtering, LS online order, LS offline skip, auto-delete all-expired
    def test_03_strict_filtering_ls_online_order_offline_skip_and_ttl_cleanup(self):
        now_ts = time.time()
        sid_run_stale_cancel = "3333aaaa4444bbbb5555cccc66660001"
        sid_idle_cancel = "3333aaaa4444bbbb5555cccc66660002"
        sid_idle_notool = "3333aaaa4444bbbb5555cccc66660003"
        sid_missing_traj = "3333aaaa4444bbbb5555cccc66660004"
        sid_clean_done = "3333aaaa4444bbbb5555cccc66660005"
        sid_no_transcript = "3333aaaa4444bbbb5555cccc66660006"
        sid_expired = "3333aaaa4444bbbb5555cccc66660007"

        tp_run = _write_transcript(self.brain_dir, sid_run_stale_cancel, [BASE_USER, STEP_GEN, TOOL_PLANNER], 10)
        tp_cancel = _write_transcript(self.brain_dir, sid_idle_cancel, [BASE_USER, STEP_GEN, TOOL_PLANNER], 10)
        tp_notool = _write_transcript(self.brain_dir, sid_idle_notool, [BASE_USER, STEP_GEN, TOOL_PLANNER], 10)
        tp_missing_traj = _write_transcript(self.brain_dir, sid_missing_traj, [BASE_USER, STEP_GEN, TOOL_PLANNER], 10)
        tp_clean = _write_transcript(self.brain_dir, sid_clean_done, [BASE_USER, STEP_GEN, DONE_PLANNER], 10)
        tp_expired = _write_transcript(self.brain_dir, sid_expired, [BASE_USER, STEP_GEN, TOOL_PLANNER], 90000)

        def _entry(sid, tp, parked_at=None):
            pat = (now_ts - 120) if parked_at is None else parked_at
            return {
                "session_id": sid,
                "session_dir": os.path.join(self.brain_dir, sid),
                "transcript_path": tp,
                "last_modified": pat,
                "last_user_prompt": "Fix unit tests",
                "subagents": [],
                "active_subagents": [],
                "has_active_subagents": False,
                "parked_at": pat,
                "updated_at": pat,
                "exhausted_email": "alpha@example.com",
                "bucket": "gemini",
                "reason": "pool_exhausted",
                "wake_attempts": 0,
            }

        sessions_map = {
            sid_run_stale_cancel: _entry(sid_run_stale_cancel, tp_run),
            sid_idle_cancel: _entry(sid_idle_cancel, tp_cancel),
            sid_idle_notool: _entry(sid_idle_notool, tp_notool),
            sid_missing_traj: _entry(sid_missing_traj, tp_missing_traj),
            sid_clean_done: _entry(sid_clean_done, tp_clean),
            sid_no_transcript: _entry(sid_no_transcript, os.path.join(self.brain_dir, sid_no_transcript, "transcript.jsonl")),
            sid_expired: _entry(sid_expired, tp_expired, parked_at=now_ts - 90000),
        }
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "updated_at": now_ts, "sessions": sessions_map}, f)

        live_trajs = {
            sid_run_stale_cancel: _make_root_traj(
                sid_run_stale_cancel,
                "CASCADE_RUN_STATUS_RUNNING",
                "EXECUTOR_TERMINATION_REASON_USER_CANCELED",
                5,
            ),
            sid_idle_cancel: _make_root_traj(
                sid_idle_cancel,
                "CASCADE_RUN_STATUS_IDLE",
                "EXECUTOR_TERMINATION_REASON_USER_CANCELED",
                10,
            ),
            sid_idle_notool: _make_root_traj(
                sid_idle_notool,
                "CASCADE_RUN_STATUS_IDLE",
                "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL",
                10,
            ),
            sid_clean_done: _make_root_traj(
                sid_clean_done,
                "CASCADE_RUN_STATUS_IDLE",
                "EXECUTOR_TERMINATION_REASON_ERROR",
                10,
            ),
            sid_no_transcript: _make_root_traj(
                sid_no_transcript,
                "CASCADE_RUN_STATUS_IDLE",
                "EXECUTOR_TERMINATION_REASON_ERROR",
                10,
            ),
            sid_expired: _make_root_traj(
                sid_expired,
                "CASCADE_RUN_STATUS_IDLE",
                "EXECUTOR_TERMINATION_REASON_ERROR",
                90000,
            ),
        }

        # 3a: batch_recover wakes ONLY sid_run_stale_cancel; drops all invalid entries
        delivered_ids = []
        with patch.object(self.mgr, "_wait_until_ls_models_ready", return_value=True), \
             patch.object(self.mgr, "query_live_cascade_trajectories", return_value=live_trajs), \
             patch.object(
                 self.mgr,
                 "deliver_resume_message_to_session",
                 side_effect=lambda sid, prompt, **kw: (delivered_ids.append(sid), True)[1],
             ):
            cnt = self.mgr.batch_recover_all_working_sessions(preloaded_sessions=[])

        self.assertEqual(cnt, 1)
        self.assertEqual(delivered_ids, [sid_run_stale_cancel])
        self.assertFalse(os.path.exists(self.mgr.exhausted_wait_path))

        # 3b: recover_parked with skip_if_running=True skips RUNNING+stale USER_CANCELED and removes it
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(
                {"schema": 1, "updated_at": now_ts, "sessions": {sid_run_stale_cancel: _entry(sid_run_stale_cancel, tp_run)}},
                f,
            )
        with patch.object(self.mgr, "query_live_cascade_trajectories", return_value=live_trajs), \
             patch.object(self.mgr, "deliver_resume_message_to_session") as mock_del:
            cnt_rp = self.mgr.recover_parked_exhausted_sessions(
                active_email="beta@example.com",
                active_bucket_healthy_map={"gemini": True, "claude": False},
            )
        self.assertEqual(cnt_rp, 0)
        mock_del.assert_not_called()
        self.assertFalse(os.path.exists(self.mgr.exhausted_wait_path))

        # 3c: LS offline ({}) with unfinished transcript -> action == "skip", neither woken nor deleted
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(
                {"schema": 1, "updated_at": now_ts, "sessions": {sid_idle_cancel: _entry(sid_idle_cancel, tp_cancel)}},
                f,
            )
        action, _payload = self.mgr._validate_parked_session(
            sid_idle_cancel, _entry(sid_idle_cancel, tp_cancel), now_ts, live_trajectories={}
        )
        self.assertEqual(action, "skip")

        with patch.object(self.mgr, "_wait_until_ls_models_ready", return_value=True), \
             patch.object(self.mgr, "query_live_cascade_trajectories", return_value={}), \
             patch.object(self.mgr, "deliver_resume_message_to_session") as mock_del_off:
            cnt_off = self.mgr.batch_recover_all_working_sessions(preloaded_sessions=[])
        self.assertEqual(cnt_off, 0)
        mock_del_off.assert_not_called()
        self.assertIn(sid_idle_cancel, self.mgr.load_parked_exhausted_sessions())

        # 3d: All-expired file is auto-deleted when load_parked_exhausted_sessions() is called
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "schema": 1,
                    "updated_at": now_ts - 90000,
                    "sessions": {sid_expired: _entry(sid_expired, tp_expired, parked_at=now_ts - 90000)},
                },
                f,
            )
        loaded_exp = self.mgr.load_parked_exhausted_sessions()
        self.assertEqual(loaded_exp, {})
        self.assertFalse(os.path.exists(self.mgr.exhausted_wait_path))

    # 4. Dedup, separate snapshot/parked cleanup, conditional delete, tail marker, wake_attempts >= 3
    def test_04_dedup_partial_failure_conditional_delete_marker_and_max_attempts(self):
        now_ts = time.time()
        sid_both = "4444aaaa5555bbbb6666cccc77770001"
        sid_snap = "4444aaaa5555bbbb6666cccc77770002"
        sid_park_fail = "4444aaaa5555bbbb6666cccc77770003"
        sid_race = "4444aaaa5555bbbb6666cccc77770004"
        sid_marked = "4444aaaa5555bbbb6666cccc77770005"
        sid_max_att = "4444aaaa5555bbbb6666cccc77770006"

        tp_both = _write_transcript(self.brain_dir, sid_both, [BASE_USER, STEP_GEN, TOOL_PLANNER], 30)
        tp_snap = _write_transcript(self.brain_dir, sid_snap, [BASE_USER, STEP_GEN, TOOL_PLANNER], 10)
        tp_pfail = _write_transcript(self.brain_dir, sid_park_fail, [BASE_USER, STEP_GEN, TOOL_PLANNER], 600)
        tp_race = _write_transcript(self.brain_dir, sid_race, [BASE_USER, STEP_GEN, TOOL_PLANNER], 600)
        tp_marked = _write_transcript(
            self.brain_dir,
            sid_marked,
            [BASE_USER, TOOL_PLANNER, {"type": "USER_INPUT", "content": "[Quota Ready] Resume interrupted tasks."}],
            30,
        )
        tp_max = _write_transcript(self.brain_dir, sid_max_att, [BASE_USER, STEP_GEN, TOOL_PLANNER], 600)

        def _entry(sid, tp, wake_attempts=0, updated_at=None):
            uat = (now_ts - 120) if updated_at is None else updated_at
            return {
                "session_id": sid,
                "session_dir": os.path.join(self.brain_dir, sid),
                "transcript_path": tp,
                "last_modified": uat,
                "last_user_prompt": "Fix unit tests",
                "subagents": [],
                "active_subagents": [],
                "has_active_subagents": False,
                "parked_at": uat,
                "updated_at": uat,
                "exhausted_email": "alpha@example.com",
                "bucket": "gemini",
                "reason": "pool_exhausted",
                "wake_attempts": wake_attempts,
            }

        # 4a: sid_both in both snapshot and parked -> delivered once and removed from parked
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "updated_at": now_ts, "sessions": {sid_both: _entry(sid_both, tp_both)}}, f)
        live_4a = {sid_both: _make_root_traj(sid_both, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 30)}
        delivered_4a = []
        with patch.object(self.mgr, "_wait_until_ls_models_ready", return_value=True), \
             patch.object(self.mgr, "query_live_cascade_trajectories", return_value=live_4a), \
             patch.object(
                 self.mgr,
                 "deliver_resume_message_to_session",
                 side_effect=lambda sid, prompt, **kw: (delivered_4a.append(sid), True)[1],
             ):
            cnt_4a = self.mgr.batch_recover_all_working_sessions(
                preloaded_sessions=[{"session_id": sid_both, "last_user_prompt": "Fix unit tests", "subagents": []}]
            )
        self.assertEqual(cnt_4a, 1)
        self.assertEqual(delivered_4a, [sid_both])
        self.assertFalse(os.path.exists(self.mgr.exhausted_wait_path))

        # 4b: Snapshot succeeds, parked fails -> snapshot file removed, failed parked entry retained
        with open(self.snap_path, "w", encoding="utf-8") as f:
            json.dump({"schema": 2, "captured_at": now_ts, "sessions": [{"session_id": sid_snap}]}, f)
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(
                {"schema": 1, "updated_at": now_ts, "sessions": {sid_park_fail: _entry(sid_park_fail, tp_pfail)}},
                f,
            )
        live_4b = {
            sid_snap: _make_root_traj(sid_snap, "CASCADE_RUN_STATUS_RUNNING", "EXECUTOR_TERMINATION_REASON_NO_TOOL_CALL", 5),
            sid_park_fail: _make_root_traj(sid_park_fail, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 600),
        }
        with patch.object(self.mgr, "_wait_until_ls_models_ready", return_value=True), \
             patch.object(self.mgr, "query_live_cascade_trajectories", return_value=live_4b), \
             patch.object(
                 self.mgr,
                 "deliver_resume_message_to_session",
                 side_effect=lambda sid, prompt, **kw: sid == sid_snap,
             ):
            cnt_4b = self.mgr.batch_recover_all_working_sessions(
                preloaded_sessions=[{"session_id": sid_snap, "last_user_prompt": "Fix unit tests", "subagents": []}]
            )
        self.assertEqual(cnt_4b, 1)
        self.assertFalse(os.path.exists(self.snap_path))
        self.assertIn(sid_park_fail, self.mgr.load_parked_exhausted_sessions())

        # 4c: Conditional delete preserves entry whose updated_at changed concurrently during delivery
        orig_uat = now_ts - 200
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(
                {"schema": 1, "updated_at": orig_uat, "sessions": {sid_race: _entry(sid_race, tp_race, updated_at=orig_uat)}},
                f,
            )
        live_4c = {sid_race: _make_root_traj(sid_race, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 200)}

        def _deliver_with_concurrent_repark(sid, prompt, **kw):
            with open(self.mgr.exhausted_wait_path, "r", encoding="utf-8") as rf:
                doc = json.load(rf)
            doc["sessions"][sid]["updated_at"] = now_ts + 50.0
            doc["sessions"][sid]["reason"] = "new_429_repark"
            with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as wf:
                json.dump(doc, wf)
            return True

        with patch.object(self.mgr, "_wait_until_ls_models_ready", return_value=True), \
             patch.object(self.mgr, "query_live_cascade_trajectories", return_value=live_4c), \
             patch.object(self.mgr, "deliver_resume_message_to_session", side_effect=_deliver_with_concurrent_repark):
            cnt_4c = self.mgr.batch_recover_all_working_sessions(preloaded_sessions=[])
        self.assertEqual(cnt_4c, 1)
        after_race = self.mgr.load_parked_exhausted_sessions()
        self.assertIn(sid_race, after_race)
        self.assertEqual(after_race[sid_race].get("reason"), "new_429_repark")

        # 4d & 4e: Tail [Quota Ready] marker and wake_attempts >= 3 are skipped and dropped
        with open(self.mgr.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "schema": 1,
                    "updated_at": now_ts,
                    "sessions": {
                        sid_marked: _entry(sid_marked, tp_marked, wake_attempts=0),
                        sid_max_att: _entry(sid_max_att, tp_max, wake_attempts=3),
                    },
                },
                f,
            )
        live_4de = {
            sid_marked: _make_root_traj(sid_marked, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 30),
            sid_max_att: _make_root_traj(sid_max_att, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 600),
        }
        with patch.object(self.mgr, "_wait_until_ls_models_ready", return_value=True), \
             patch.object(self.mgr, "query_live_cascade_trajectories", return_value=live_4de), \
             patch.object(self.mgr, "deliver_resume_message_to_session") as mock_del_4de:
            cnt_4de = self.mgr.batch_recover_all_working_sessions(preloaded_sessions=[])
        self.assertEqual(cnt_4de, 0)
        mock_del_4de.assert_not_called()
        self.assertFalse(os.path.exists(self.mgr.exhausted_wait_path))

    # 5. switcher.switch_account integration: async recovery, non-default data_dir isolation, FREE available_buckets
    def test_05_switcher_integration_async_isolation_and_free_bucket_filter(self):
        sw = AntigravityPhysicalManager(data_dir=self.data_dir)
        rec = sw._make_recovery_manager()
        expected_wait = os.path.join(os.path.abspath(self.data_dir), "data", "exhausted_wait_sessions.json")
        self.assertEqual(os.path.abspath(rec.exhausted_wait_path), expected_wait)

        now_ts = time.time()
        sid_gem = "5555aaaa6666bbbb7777cccc88880001"
        sid_cla = "5555aaaa6666bbbb7777cccc88880002"
        tp_gem = _write_transcript(self.brain_dir, sid_gem, [BASE_USER, STEP_GEN, TOOL_PLANNER], 600)
        tp_cla = _write_transcript(self.brain_dir, sid_cla, [BASE_USER, STEP_GEN, TOOL_PLANNER], 600)

        def _entry(sid, tp, bkt):
            return {
                "session_id": sid,
                "session_dir": os.path.join(self.brain_dir, sid),
                "transcript_path": tp,
                "last_modified": now_ts - 600,
                "last_user_prompt": "Fix unit tests",
                "subagents": [],
                "active_subagents": [],
                "has_active_subagents": False,
                "parked_at": now_ts - 600,
                "updated_at": now_ts - 600,
                "exhausted_email": "pro_old@example.com",
                "bucket": bkt,
                "reason": "pool_exhausted",
                "wake_attempts": 0,
            }

        with open(rec.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "schema": 1,
                    "updated_at": now_ts,
                    "sessions": {
                        sid_gem: _entry(sid_gem, tp_gem, "gemini"),
                        sid_cla: _entry(sid_cla, tp_cla, "claude"),
                    },
                },
                f,
            )

        free_email = "free_target@example.com"
        hub_doc = {
            "active_email": "pro_old@example.com",
            "accounts": {
                free_email: {
                    "email": free_email,
                    "tier": "FREE",
                    "pro": False,
                    "has_5h": False,
                    "claude_disabled": True,
                    "access_token": "at_free_valid",
                    "refresh_token": "rt_free_valid",
                    "expiry_timestamp": int(now_ts) + 3600,
                    "gemini": {"quota_5h": None, "quota_weekly": 1.0},
                    "claude": {"quota_5h": None, "quota_weekly": 1.0},
                }
            },
        }
        sw.save_hub_accounts(hub_doc)

        done_evt = threading.Event()
        delivered = []
        captured_buckets = []
        orig_batch = AntigravitySessionRecoveryManager.batch_recover_all_working_sessions

        def _spy_batch(mgr_self, *args, **kwargs):
            captured_buckets.append(kwargs.get("available_buckets"))
            try:
                return orig_batch(mgr_self, *args, **kwargs)
            finally:
                done_evt.set()

        live_5 = {
            sid_gem: _make_root_traj(sid_gem, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 600),
            sid_cla: _make_root_traj(sid_cla, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 600),
        }

        with patch.object(AntigravitySessionRecoveryManager, "pre_switch_snapshot", return_value=[]), \
             patch.object(AntigravitySessionRecoveryManager, "batch_recover_all_working_sessions", autospec=True, side_effect=_spy_batch), \
             patch.object(AntigravitySessionRecoveryManager, "_wait_until_ls_models_ready", return_value=True), \
             patch.object(AntigravitySessionRecoveryManager, "query_live_cascade_trajectories", return_value=live_5), \
             patch.object(
                 AntigravitySessionRecoveryManager,
                 "deliver_resume_message_to_session",
                 side_effect=lambda sid, prompt, **kw: (delivered.append((sid, prompt)), True)[1],
             ), \
             patch.object(sw, "write_to_macos_keychain", return_value=True), \
             patch.object(sw, "write_to_linux_secret", return_value=True), \
             patch.object(sw, "sync_local_credentials"), \
             patch.object(sw, "_capture_in_memory_2pc_snapshot", return_value=({}, "")), \
             patch.object(sw, "fetch_google_sub", return_value="sub_free_1"):
            ok, _msg = sw.switch_account(free_email, force_hot_switch=False, inject_recovery=True)
            self.assertTrue(ok)
            self.assertTrue(done_evt.wait(timeout=5.0), "Async recovery thread did not complete in time")
        self.assertEqual(len(captured_buckets), 1)
        self.assertEqual(set(captured_buckets[0] or set()), {"gemini"})
        self.assertEqual([sid for sid, _p in delivered], [sid_gem])
        self.assertIn("[Quota Ready]", delivered[0][1])

        # Claude parked entry must remain intact
        remaining = rec.load_parked_exhausted_sessions()
        self.assertEqual(set(remaining.keys()), {sid_cla})

    # 6. rotator.check_and_rotate_once: no_standby park + 30s throttle, bucket-aware self-recovery, <30s guard
    def test_06_rotator_park_throttle_and_bucket_aware_self_recovery(self):
        with open(os.path.join(self.data_dir, "auto_rotation_config.json"), "w", encoding="utf-8") as f:
            json.dump({"mode": "gemini", "enabled": True, "policy": "gemini_first"}, f)
        with open(os.path.join(self.data_dir, "data", "hub_settings.json"), "w", encoding="utf-8") as f:
            json.dump({"rotation_strategy": "highest-quota", "background_usage_polling": False}, f)

        now_ts = time.time()
        free_email = "free_self@example.com"

        def _write_hub(g_wk: float):
            doc = {
                "active_email": free_email,
                "accounts": {
                    free_email: {
                        "email": free_email,
                        "tier": "FREE",
                        "pro": False,
                        "has_5h": False,
                        "claude_disabled": True,
                        "access_token": "at_free",
                        "refresh_token": "rt_free",
                        "expiry_timestamp": int(now_ts) + 3600,
                        "gemini": {"quota_5h": None, "quota_weekly": g_wk},
                        "claude": {"quota_5h": None, "quota_weekly": 1.0},
                    }
                },
            }
            with open(os.path.join(self.data_dir, "data", "accounts_hub.json"), "w", encoding="utf-8") as f:
                json.dump(doc, f)

        _write_hub(g_wk=0.0)
        rot = AntigravityQuotaRotator(data_dir=self.data_dir)
        rot.log_watcher.poll = lambda now_ts=None: None
        rot.recovery.brain_dir = self.brain_dir

        # 6a: no_standby parks immediately, and 30s throttle blocks immediate second park
        with patch.object(rot.switcher, "ensure_fresh_token", return_value=("at_free", False)), \
             patch.object(rot.recovery, "park_exhausted_sessions", return_value=1) as mock_park:
            self.assertFalse(rot.check_and_rotate_once())
            self.assertFalse(rot.check_and_rotate_once())
        self.assertEqual(mock_park.call_count, 1)

        # 6b & 6c: Same-account self-recovery:
        # - sid_gem_fresh parked 5s ago -> skipped by <30s same-account guard
        # - sid_gem_old parked 120s ago -> woken when gemini recovers
        # - sid_cla_old parked 120s ago on claude bucket -> NOT woken on FREE account despite claude.quota_weekly=1.0
        sid_gem_fresh = "6666aaaa7777bbbb8888cccc99990001"
        sid_gem_old = "6666aaaa7777bbbb8888cccc99990002"
        sid_cla_old = "6666aaaa7777bbbb8888cccc99990003"
        tp_gf = _write_transcript(self.brain_dir, sid_gem_fresh, [BASE_USER, STEP_GEN, TOOL_PLANNER], 5)
        tp_go = _write_transcript(self.brain_dir, sid_gem_old, [BASE_USER, STEP_GEN, TOOL_PLANNER], 120)
        tp_co = _write_transcript(self.brain_dir, sid_cla_old, [BASE_USER, STEP_GEN, TOOL_PLANNER], 120)

        def _entry(sid, tp, bkt, age_sec):
            pat = time.time() - age_sec
            return {
                "session_id": sid,
                "session_dir": os.path.join(self.brain_dir, sid),
                "transcript_path": tp,
                "last_modified": pat,
                "last_user_prompt": "Fix unit tests",
                "subagents": [],
                "active_subagents": [],
                "has_active_subagents": False,
                "parked_at": pat,
                "updated_at": pat,
                "exhausted_email": free_email,
                "bucket": bkt,
                "reason": "pool_exhausted",
                "wake_attempts": 0,
            }

        with open(rot.recovery.exhausted_wait_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "schema": 1,
                    "updated_at": time.time(),
                    "sessions": {
                        sid_gem_fresh: _entry(sid_gem_fresh, tp_gf, "gemini", 5),
                        sid_gem_old: _entry(sid_gem_old, tp_go, "gemini", 120),
                        sid_cla_old: _entry(sid_cla_old, tp_co, "claude", 120),
                    },
                },
                f,
            )

        _write_hub(g_wk=1.0)
        live_6 = {
            sid_gem_fresh: _make_root_traj(sid_gem_fresh, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 5),
            sid_gem_old: _make_root_traj(sid_gem_old, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 120),
            sid_cla_old: _make_root_traj(sid_cla_old, "CASCADE_RUN_STATUS_IDLE", "EXECUTOR_TERMINATION_REASON_ERROR", 120),
        }

        delivered_6 = []
        with patch.object(rot.switcher, "ensure_fresh_token", return_value=("at_free", False)), \
             patch.object(rot.recovery, "query_live_cascade_trajectories", return_value=live_6), \
             patch.object(
                 rot.recovery,
                 "deliver_resume_message_to_session",
                 side_effect=lambda sid, prompt, **kw: (delivered_6.append(sid), True)[1],
             ):
            self.assertFalse(rot.check_and_rotate_once())

        self.assertEqual(delivered_6, [sid_gem_old])
        left = rot.recovery.load_parked_exhausted_sessions()
        self.assertEqual(set(left.keys()), {sid_gem_fresh, sid_cla_old})

    # 7. ENGINE.rotate_on_429 pool_exhausted branch triggers park_exhausted_sessions
    def test_07_rotate_on_429_pool_exhausted_parks_sessions(self):
        with open(os.path.join(self.data_dir, "auto_rotation_config.json"), "w", encoding="utf-8") as f:
            json.dump({"mode": "gemini", "enabled": True, "policy": "gemini_first"}, f)
        with open(os.path.join(self.data_dir, "data", "hub_settings.json"), "w", encoding="utf-8") as f:
            json.dump({"rotation_strategy": "highest-quota", "background_usage_polling": False}, f)

        now_ts = int(time.time())
        acc_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        doc = {
            "active_email": "only_one@example.com",
            "accounts": {
                "only_one@example.com": {
                    "email": "only_one@example.com",
                    "tier": "PRO",
                    "pro": True,
                    "has_5h": True,
                    "access_token": "at_only",
                    "refresh_token": "rt_only",
                    "last_refreshed_ts": now_ts,
                    "last_quota_source": "local_ls",
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.5},
                    "claude": {"quota_5h": 0.5, "quota_weekly": 0.5},
                }
            },
        }
        with open(acc_path, "w", encoding="utf-8") as f:
            json.dump(doc, f)

        eng = server.HubEngine()

        def loader():
            with open(acc_path, "r", encoding="utf-8") as rf:
                return json.load(rf)

        def saver(d):
            with open(acc_path, "w", encoding="utf-8") as wf:
                json.dump(d, wf)

        with patch.object(server, "BASE_DATA_DIR", self.data_dir), \
             patch.object(server, "get_shared_rotator", return_value=None), \
             patch.object(eng, "load_accounts", side_effect=loader), \
             patch.object(eng, "save_accounts", side_effect=saver), \
             patch.object(eng, "sync_from_local_language_server", return_value=False), \
             patch.object(AntigravitySessionRecoveryManager, "park_exhausted_sessions", return_value=1) as mock_park:
            res = eng.rotate_on_429(
                exhausted_email="only_one@example.com",
                bucket="gemini",
                reset_sec=3600,
                quota_confirmed=True,
            )

        self.assertFalse(res.get("rotated"))
        self.assertEqual(res.get("reason"), "pool_exhausted")
        mock_park.assert_called_once()
        call_kw = mock_park.call_args.kwargs
        self.assertEqual(call_kw.get("exhausted_email"), "only_one@example.com")
        self.assertEqual(call_kw.get("bucket"), "gemini")
        self.assertEqual(call_kw.get("reason"), "pool_exhausted")

    # 8. Zero regression: without exhausted_wait_sessions.json, empty snapshot [] does 0 scan, 0 LS query, 0 delivery
    def test_08_zero_regression_empty_snapshot_without_parked_file(self):
        self.assertFalse(os.path.exists(self.mgr.exhausted_wait_path))
        with open(self.snap_path, "w", encoding="utf-8") as f:
            json.dump({"schema": 2, "captured_at": time.time(), "sessions": []}, f)

        with patch.object(self.mgr, "scan_active_sessions", side_effect=AssertionError("must not rescan")) as mock_scan, \
             patch.object(
                 self.mgr,
                 "query_live_cascade_trajectories",
                 side_effect=AssertionError("must not query LS when no parked file"),
             ) as mock_ls, \
             patch.object(self.mgr, "deliver_resume_message_to_session") as mock_del:
            recovered = self.mgr.batch_recover_all_working_sessions()

        self.assertEqual(recovered, 0)
        mock_scan.assert_not_called()
        mock_ls.assert_not_called()
        mock_del.assert_not_called()
        self.assertFalse(os.path.exists(self.snap_path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
