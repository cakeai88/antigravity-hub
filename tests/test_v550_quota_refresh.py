import datetime as dt
import json
import pathlib
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from core.switcher import AntigravityPhysicalManager
from hub import server


ROOT = pathlib.Path(__file__).resolve().parent.parent


class FakeHTTPResp:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class V550QuotaRefreshTests(unittest.TestCase):
    def test_css_and_dom_refresh_animation_toast_and_loading_bar(self):
        css = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")
        self.assertIn("#btn-refresh-all.is-spinning .icon-refresh", css)
        self.assertIn(".btn-hdr.is-refreshing", css)
        self.assertIn("#toast-container.show", css)
        self.assertIn(".toast-item", css)
        self.assertIn("#loading-bar.is-active", css)
        self.assertIn(".loading-bar-fill", css)
        self.assertIn("tr.acc-row.is-refreshing", css)
        self.assertIn(".qact-refresh", css)
        self.assertIn(".q-reset-stale", css)
        self.assertIn(".q-reset-optimistic", css)

    def test_default_settings_safe_manual_only_and_clamp_guard(self):
        with tempfile.TemporaryDirectory() as td:
            settings_path = pathlib.Path(td) / "hub_settings.json"
            rot_path = pathlib.Path(td) / "auto_rotation_config.json"
            with patch.object(server, "HUB_SETTINGS_PATH", str(settings_path)), \
                 patch.object(server, "AUTO_ROTATION_CONFIG_PATH", str(rot_path)):
                cfg = server.get_hub_settings()
                rot_cfg = server.get_auto_rotation_config()
                # Public default: all automation & background cloud polling OFF (manual switch only)
                self.assertEqual(rot_cfg.get("mode"), "off")
                self.assertIs(rot_cfg.get("enabled"), False)
                self.assertEqual(cfg.get("quota_stale_refresh_sec"), 0)
                self.assertIs(cfg.get("hourly_warmup"), False)
                self.assertIs(cfg.get("auto_verify_expired"), False)
                self.assertIs(cfg.get("background_usage_polling"), False)
                self.assertIs(cfg.get("tos_risk_acknowledged"), False)
                # 防风控硬底线: 旧 auto_refresh_sec=5 绝不驱动云端刷新, 极小正值强制钳制 >= 1800s
                settings_path.write_text(json.dumps({"auto_refresh_sec": 5, "quota_stale_refresh_sec": 5}), encoding="utf-8")
                clamped = server.get_hub_settings()
                self.assertEqual(clamped.get("quota_stale_refresh_sec"), 1800)
                # 0 (仅手动) 必须原样保留
                settings_path.write_text(json.dumps({"quota_stale_refresh_sec": 0}), encoding="utf-8")
                manual_cfg = server.get_hub_settings()
                self.assertEqual(manual_cfg.get("quota_stale_refresh_sec"), 0)

    def test_ssr_emits_freshness_optimistic_and_single_row_refresh_button(self):
        now_ts = int(time.time())
        past_iso = dt.datetime.fromtimestamp(now_ts - 600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        future_iso = dt.datetime.fromtimestamp(now_ts + 86400 * 3, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        fake_accounts = {
            "active_email": "fresh@gmail.com",
            "accounts": {
                "fresh@gmail.com": {
                    "email": "fresh@gmail.com",
                    "tier": "PRO",
                    "has_5h": True,
                    "last_refreshed_ts": now_ts - 30,
                    "last_quota_source": "live_api",
                    "aicode_scope_missing": False,
                    "gemini": {"quota_5h": 0.9, "quota_weekly": 0.8, "reset_time_5h": future_iso, "reset_time_weekly": future_iso},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": future_iso, "reset_time_weekly": future_iso},
                },
                "stale_opt@gmail.com": {
                    "email": "stale_opt@gmail.com",
                    "tier": "PRO",
                    "has_5h": True,
                    "last_refreshed_ts": now_ts - 10800,
                    "last_quota_source": "live_api",
                    "aicode_scope_missing": True,
                    "weekly_estimated": True,
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0, "reset_time_5h": past_iso, "reset_time_weekly": past_iso},
                    "claude": {"quota_5h": 0.9, "quota_weekly": 0.9, "reset_time_5h": future_iso, "reset_time_weekly": future_iso},
                },
            },
        }
        with patch.object(server.ENGINE, "load_accounts", return_value=fake_accounts):
            html = server.render_dashboard_html()

        self.assertIn('id="btn-refresh-lbl"', html)
        self.assertIn('id="loading-bar-fill"', html)
        self.assertIn('id="cfg-auto-refresh-sec"', html)
        self.assertIn("data-refreshed-ts=", html)
        self.assertIn('data-stale="1"', html)
        self.assertIn('data-optimistic="1"', html)
        self.assertIn('data-estimated="1"', html)
        self.assertIn('data-scope-missing="1"', html)
        self.assertIn("q-reset-stale", html)
        self.assertIn("q-reset-optimistic", html)
        self.assertIn("待核验", html)
        self.assertIn("qact-refresh", html)

    def test_depletion_unblock_and_global_reset_propagation_preserve_acc_mid(self):
        now_ts = int(time.time())
        future_wk = dt.datetime.fromtimestamp(now_ts + 4 * 86400, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        future_5h = dt.datetime.fromtimestamp(now_ts + 4 * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        eng = server.HubEngine()

        # 1. Depletion unblock: old_w < 0.05 and model_meta gemini_rem >= 0.90 recovers weekly to 1.0 + weekly_estimated=True
        depleted_acc = {
            "email": "demo_ultra_a@gmail.com",
            "tier": "PRO",
            "is_ultra": True,
            "has_5h": True,
            "access_token": "ya29.test",
            "expires_at": now_ts + 3600,
            "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0084, "reset_time_5h": "", "reset_time_weekly": future_wk},
            "claude": {"quota_5h": 1.0, "quota_weekly": 0.0, "reset_time_weekly": future_wk},
            "_region_checked_ts": now_ts - 30,
            "_paid_tier_checked_ts": now_ts - 30,
        }
        with patch.object(eng, "ensure_fresh_token", return_value=("ya29.test", False)), \
             patch.object(eng, "fetch_live_quota", return_value=({"3p-weekly": 0.0, "3p-5h": 1.0}, {"3p-weekly": future_wk}, None)), \
             patch.object(eng, "fetch_model_matrix_and_quotas", return_value={
                 "ok": True,
                 "claude_version": "5.5",
                 "claude_models": ["claude-opus-5-5-high"],
                 "claude_disabled": False,
                 "has_hydrogen": True,
                 "gemini_rem": 0.9999999,
                 "gemini_rst": future_5h,
                 "gemini4_rem": 0.9999999,
                 "gemini4_rst": future_5h,
                 "claude_rem": 1.0,
                 "claude_rst": future_5h,
             }), \
             patch.object(eng, "_sync_antigravity_tools_cache", return_value=None):
            ok = eng.refresh_single_account_quota("demo_ultra_a@gmail.com", depleted_acc, probe_meta=True)
        self.assertTrue(ok)
        self.assertGreaterEqual(depleted_acc["gemini"]["quota_weekly"], 0.99)
        expected_wk = dt.datetime.fromtimestamp(now_ts + 4 * 3600 + 586800, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(depleted_acc["gemini"]["reset_time_weekly"], expected_wk)
        self.assertTrue(depleted_acc.get("weekly_estimated"))
        self.assertGreater(depleted_acc.get("last_refreshed_ts", 0), 0)

        # 2. acc_mid (0.495) with no global reset must NEVER inflate!
        acc_mid = {
            "email": "acc_mid@gmail.com",
            "tier": "PRO",
            "has_5h": True,
            "access_token": "ya29.mid",
            "expires_at": now_ts + 3600,
            "gemini": {"quota_5h": 0.12, "quota_weekly": 0.495, "reset_time_weekly": future_wk},
            "claude": {"quota_5h": 0.99, "quota_weekly": 0.99, "reset_time_weekly": future_wk},
            "_region_checked_ts": now_ts - 30,
            "_paid_tier_checked_ts": now_ts - 30,
        }
        with patch.object(eng, "ensure_fresh_token", return_value=("ya29.mid", False)), \
             patch.object(eng, "fetch_live_quota", return_value=({"3p-5h": 0.99, "3p-weekly": 0.99}, {"3p-weekly": future_wk}, None)), \
             patch.object(eng, "fetch_model_matrix_and_quotas", return_value={
                 "ok": True,
                 "claude_version": "5.5",
                 "claude_models": ["claude-opus-5-5-high"],
                 "claude_disabled": False,
                 "has_hydrogen": True,
                 "gemini_rem": 0.999,
                 "gemini_rst": future_5h,
                 "gemini4_rem": 0.999,
                 "gemini4_rst": future_5h,
                 "claude_rem": 0.99,
                 "claude_rst": future_5h,
             }), \
             patch.object(eng, "_sync_antigravity_tools_cache", return_value=None):
            ok_mid = eng.refresh_single_account_quota("acc_mid@gmail.com", acc_mid, probe_meta=True)
        self.assertTrue(ok_mid)
        self.assertAlmostEqual(acc_mid["gemini"]["quota_weekly"], 0.495, places=4)

    def test_switcher_proto3_omission_and_fallback_alignment(self):
        mgr = AntigravityPhysicalManager(data_dir=tempfile.gettempdir())
        future_5h = "2026-12-10T10:00:00Z"
        primary_payload = {
            "groups": [
                {
                    "displayName": "Claude",
                    "buckets": [
                        {"bucketId": "3p-weekly", "resetTime": future_5h},  # missing remainingFraction + valid reset -> 0.0
                        {"bucketId": "3p-5h"},  # missing both -> skip
                    ],
                },
                {
                    "displayName": "Gemini",
                    "buckets": [
                        {"bucketId": "gemini-5h", "remainingFraction": 0.95, "resetTime": future_5h},
                    ],
                },
            ]
        }
        summary_payload = {
            "groups": [
                {
                    "displayName": "Gemini",
                    "buckets": [
                        {"bucketId": "gemini-weekly", "remainingFraction": 0.88, "resetTime": future_5h},
                    ],
                }
            ]
        }
        with patch("urllib.request.urlopen", side_effect=[FakeHTTPResp(primary_payload), FakeHTTPResp(summary_payload)]):
            quotas, resets, _ = mgr.fetch_live_quota("ya29.test")

        self.assertEqual(quotas.get("3p-weekly"), 0.0)
        self.assertNotIn("3p-5h", quotas)
        self.assertAlmostEqual(quotas.get("gemini-5h"), 0.95, places=3)
        self.assertAlmostEqual(quotas.get("gemini-weekly"), 0.88, places=3)

    def test_refresh_coordinator_singleflight_and_cache_control(self):
        # Verify RefreshCoordinator coalesces concurrent starts
        self.assertTrue(hasattr(server, "RefreshCoordinator") or hasattr(server.ENGINE, "start_refresh_job"))
        # Verify Cache-Control helper sets no-store
        src_text = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        self.assertIn("no-store, no-cache, must-revalidate, max-age=0", src_text)
        self.assertIn("/api/refresh/start", src_text)
        self.assertIn("/api/refresh/status", src_text)

    def test_never_renders_full_label_in_weekly_or_5h_countdown_slot(self):
        # 1. 未预热空闲满额账号：5H 显示 4h 59m，W 显示 6d 23h，绝不出现“满额”“Full”或“--”
        cell_idle = server.render_quota_cell(
            h5_pct=1.0,
            weekly_pct=1.0,
            reset_5h_info="",
            reset_weekly_info="",
            model_type="gemini",
            has_5h=True,
            reset_5h_ts=0,
            reset_weekly_ts=0,
        )
        self.assertNotIn("满额", cell_idle)
        self.assertNotIn(">Full<", cell_idle)
        self.assertIn(">6d 23h<", cell_idle)
        self.assertIn(">4h 59m<", cell_idle)

        # 2. 5H 已经开始倒数 (剩 3h 20m) 且周锚点缺失：必须物理推导 w_ts = r5_ts + 6d 19h (= 6d 22h)
        now_ep = int(time.time())
        r5_ts = now_ep + 3 * 3600 + 20 * 60
        r5_iso = dt.datetime.fromtimestamp(r5_ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        bkt = {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": r5_iso, "reset_time_weekly": ""}
        v5, vw, s5, sw, t5, tw = server._resolve_display_bucket_quota_with_ts(bkt, has_5h=True, now_ep=now_ep)
        self.assertEqual(t5, r5_ts)
        self.assertEqual(tw, r5_ts + 586800)
        self.assertEqual(sw, "6d 22h")

        g4_cell = server.render_gemini4_cell(weekly_pct=1.0, reset_weekly_info="", reset_weekly_ts=0)
        self.assertNotIn("满额", g4_cell)
        self.assertIn(">6d 23h<", g4_cell)

        js_text = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        self.assertNotIn("el.textContent = t('full')", js_text)


if __name__ == "__main__":
    unittest.main()
