#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for v6.3.4 5h-soonest rotation strategy."""

import datetime
import json
import os
import pathlib
import time

from core.rotator import AntigravityQuotaRotator


def _iso_after(now_ts: float, seconds: float) -> str:
    return datetime.datetime.fromtimestamp(now_ts + seconds, tz=datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def _acc(
    email: str,
    *,
    now_ts: float,
    g_5h: float = 1.0,
    g_5h_in: float = 3600.0,
    g_wk: float = 0.8,
    g_wk_in: float = 20 * 3600.0,
    c_5h: float = 1.0,
    c_5h_in: float = 3600.0,
    c_wk: float = 0.8,
    c_wk_in: float = 20 * 3600.0,
    has_5h: bool = True,
    tier: str = "PRO",
    g_5h_rst: str = "",
    c_5h_rst: str = "",
) -> dict:
    return {
        "email": email,
        "tier": tier,
        "pro": tier == "PRO",
        "has_5h": has_5h,
        "refresh_token": f"mock_rt_{email.split('@')[0]}",
        "gemini": {
            "quota_5h": None if not has_5h else g_5h,
            "quota_weekly": g_wk,
            "reset_time_5h": "" if not has_5h else (g_5h_rst if g_5h_rst != "" else _iso_after(now_ts, g_5h_in)),
            "reset_time_weekly": _iso_after(now_ts, g_wk_in),
        },
        "claude": {
            "quota_5h": None if not has_5h else c_5h,
            "quota_weekly": c_wk,
            "reset_time_5h": "" if not has_5h else (c_5h_rst if c_5h_rst != "" else _iso_after(now_ts, c_5h_in)),
            "reset_time_weekly": _iso_after(now_ts, c_wk_in),
        },
    }


def _make_rotator(tmp_path) -> AntigravityQuotaRotator:
    return AntigravityQuotaRotator(data_dir=str(tmp_path))


def test_01_pure_5h_edf_prefers_sooner_partial_over_later_full(tmp_path):
    now = time.time()
    rot = _make_rotator(tmp_path)
    accounts = {
        "active@example.com": _acc("active@example.com", now_ts=now, g_5h=0.0, g_wk=0.5),
        "full_later@example.com": _acc("full_later@example.com", now_ts=now, g_5h=1.0, g_5h_in=4 * 3600, g_wk=0.75),
        "partial_mid@example.com": _acc("partial_mid@example.com", now_ts=now, g_5h=0.47, g_5h_in=2 * 3600 + 420, g_wk=0.85),
        "low_soonest@example.com": _acc("low_soonest@example.com", now_ts=now, g_5h=0.11, g_5h_in=90 * 60, g_wk=0.90),
    }
    picked = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="pro_only", strategy="5h-soonest")
    assert picked == "low_soonest@example.com"

    accounts.pop("low_soonest@example.com")
    picked2 = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="pro_only", strategy="5h-soonest")
    assert picked2 == "partial_mid@example.com"


def test_02_strict_gt_5pct_boundary(tmp_path):
    now = time.time()
    rot = _make_rotator(tmp_path)
    accounts = {
        "active@example.com": _acc("active@example.com", now_ts=now, g_5h=0.0, g_wk=0.5),
        "exact_5@example.com": _acc("exact_5@example.com", now_ts=now, g_5h=0.05, g_5h_in=600, g_wk=0.8),
        "below_5@example.com": _acc("below_5@example.com", now_ts=now, g_5h=0.03, g_5h_in=300, g_wk=0.8),
        "above_5@example.com": _acc("above_5@example.com", now_ts=now, g_5h=0.10, g_5h_in=4.5 * 3600, g_wk=0.9),
    }
    picked = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="pro_only", strategy="5h-soonest")
    assert picked == "above_5@example.com"

    # When all candidates are <= 5%, still pick soonest 5H reset cleanly
    accounts.pop("above_5@example.com")
    picked_fallback = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="pro_only", strategy="5h-soonest")
    assert picked_fallback == "below_5@example.com"


def test_03_weekly_rescue_within_6h_takes_precedence_unless_5h_le_5pct(tmp_path):
    now = time.time()
    rot = _make_rotator(tmp_path)
    accounts = {
        "active@example.com": _acc("active@example.com", now_ts=now, g_5h=0.0, g_wk=0.5),
        "healthy_1h@example.com": _acc("healthy_1h@example.com", now_ts=now, g_5h=1.0, g_5h_in=3600, g_wk=0.9, g_wk_in=20 * 3600),
        "rescue_later@example.com": _acc("rescue_later@example.com", now_ts=now, g_5h=0.20, g_5h_in=4 * 3600, g_wk=0.6, g_wk_in=3 * 3600),
        "rescue_sooner@example.com": _acc("rescue_sooner@example.com", now_ts=now, g_5h=0.35, g_5h_in=2 * 3600, g_wk=0.7, g_wk_in=5 * 3600),
        "rescue_tiny@example.com": _acc("rescue_tiny@example.com", now_ts=now, g_5h=0.03, g_5h_in=300, g_wk=0.6, g_wk_in=1 * 3600),
    }
    # Within <= 6h weekly rescue, soonest weekly reset wins first (3h beats 5h)
    picked = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="pro_only", strategy="5h-soonest")
    assert picked == "rescue_later@example.com"

    accounts.pop("rescue_later@example.com")
    picked2 = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="pro_only", strategy="5h-soonest")
    assert picked2 == "rescue_sooner@example.com"


def test_04_unwarmed_and_free_sort_after_ticking_and_tiebreak_by_lowest_weekly(tmp_path):
    now = time.time()
    rot = _make_rotator(tmp_path)
    accounts = {
        "active@example.com": _acc("active@example.com", now_ts=now, g_5h=0.0, g_wk=0.5),
        "unwarmed_low@example.com": _acc("unwarmed_low@example.com", now_ts=now, g_5h=1.0, g_5h_rst=None, g_wk=0.5),
        "unwarmed_high@example.com": _acc("unwarmed_high@example.com", now_ts=now, g_5h=1.0, g_5h_rst=None, g_wk=0.9),
        "free_no_5h@example.com": _acc("free_no_5h@example.com", now_ts=now, has_5h=False, tier="FREE", g_wk=0.4),
        "ticking@example.com": _acc("ticking@example.com", now_ts=now, g_5h=0.6, g_5h_in=4.5 * 3600, g_wk=0.95),
    }
    picked = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="gemini", strategy="5h-soonest")
    assert picked == "ticking@example.com"

    accounts.pop("ticking@example.com")
    picked2 = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="gemini", strategy="5h-soonest")
    assert picked2 == "free_no_5h@example.com"

    # Tie on 5H reset timestamp breaks by lowest weekly
    tie_ts = _iso_after(now, 3 * 3600)
    tie_accounts = {
        "active@example.com": _acc("active@example.com", now_ts=now, g_5h=0.0, g_wk=0.5),
        "tie_high_w@example.com": _acc("tie_high_w@example.com", now_ts=now, g_5h=1.0, g_5h_rst=tie_ts, g_wk=0.99),
        "tie_low_w@example.com": _acc("tie_low_w@example.com", now_ts=now, g_5h=0.8, g_5h_rst=tie_ts, g_wk=0.60),
    }
    assert (
        rot.pick_best_standby_account(tie_accounts, "active@example.com", rot_mode="pro_only", strategy="5h-soonest")
        == "tie_low_w@example.com"
    )


def test_05_opus_55_uses_claude_5h_bucket(tmp_path):
    now = time.time()
    rot = _make_rotator(tmp_path)
    accounts = {
        "active@example.com": _acc("active@example.com", now_ts=now, c_5h=0.0, c_wk=0.5),
        "gemini_soon@example.com": _acc(
            "gemini_soon@example.com",
            now_ts=now,
            g_5h=0.9,
            g_5h_in=600,
            c_5h=0.9,
            c_5h_in=4.5 * 3600,
        ),
        "claude_soon@example.com": _acc(
            "claude_soon@example.com",
            now_ts=now,
            g_5h=0.9,
            g_5h_in=4.5 * 3600,
            c_5h=0.3,
            c_5h_in=1200,
        ),
    }
    picked = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="opus_55", strategy="5h-soonest")
    assert picked == "claude_soon@example.com"


def test_06_ui_and_i18n_symmetry_and_legacy_non_regression(tmp_path):
    now = time.time()
    rot = _make_rotator(tmp_path)
    accounts = {
        "active@example.com": _acc("active@example.com", now_ts=now, g_5h=0.0, g_wk=0.5),
        "drain_target@example.com": _acc("drain_target@example.com", now_ts=now, g_5h=1.0, g_5h_in=4 * 3600, g_wk=0.5),
        "edf_target@example.com": _acc("edf_target@example.com", now_ts=now, g_5h=0.4, g_5h_in=1.5 * 3600, g_wk=0.9),
    }
    assert rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="pro_only", strategy="drain-first") == "drain_target@example.com"
    assert rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="pro_only", strategy="5h-soonest") == "edf_target@example.com"

    root = pathlib.Path(__file__).resolve().parents[1]
    assert 'value="5h-soonest"' in (root / "hub" / "server.py").read_text(encoding="utf-8")
    assert "'5h-soonest'" in (root / "hub" / "dashboard.js").read_text(encoding="utf-8")
    assert 'value: "5h-soonest"' in (root / "src" / "SettingsDialog.qml").read_text(encoding="utf-8")

    en = json.loads((root / "src" / "i18n" / "en.json").read_text(encoding="utf-8"))
    zh = json.loads((root / "src" / "i18n" / "zh-CN.json").read_text(encoding="utf-8"))
    key = "5H Soonest Reset (W Rescue + 5H>5%)"
    assert key in en and key in zh
    assert set(en.keys()) == set(zh.keys())
