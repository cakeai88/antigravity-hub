import io
import json
import time
import unittest
from unittest.mock import patch

from hub import server


class FakeHTTPResponse:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class UltraAndDropdownsTests(unittest.TestCase):
    def test_fetch_code_assist_profile_detects_ultra_and_region(self):
        eng = server.HubEngine()
        payload = {
            "currentTier": {"id": "standard-tier", "name": "Gemini Code Assist"},
            "paidTier": {
                "id": "g1-ultra-tier",
                "name": "Google AI Ultra",
                "description": "Google AI Ultra",
            },
            "ineligibleTiers": [],
        }
        with patch("urllib.request.urlopen", return_value=FakeHTTPResponse(payload)):
            prof = eng.fetch_code_assist_profile("ya29.test-ultra")
        self.assertTrue(prof["ok"])
        self.assertTrue(prof["is_ultra"])
        self.assertEqual(prof["paid_tier_id"], "g1-ultra-tier")
        self.assertEqual(prof["paid_tier_name"], "Google AI Ultra")
        self.assertFalse(prof["is_restricted"])

        with patch("urllib.request.urlopen", return_value=FakeHTTPResponse(payload)):
            restricted, code, reason = eng.check_account_region_eligibility("ya29.test-ultra")
        self.assertFalse(restricted)
        self.assertEqual(code, "")
        self.assertEqual(reason, "")

    def test_classify_and_badge_render_ultra(self):
        acc = {
            "has_5h": True,
            "is_ultra": True,
            "paid_tier_id": "g1-ultra-tier",
            "paid_tier_name": "Google AI Ultra",
            "claude_version": "5.5",
            "claude_models": ["claude-opus-5-5-high"],
            "has_neon": True,
        }
        self.assertTrue(server.detect_account_is_ultra(acc))
        tier, disp, is_pro, has_5h = server.classify_account_tier(acc)
        self.assertEqual((tier, disp, is_pro, has_5h), ("PRO", "20x ULTRA", True, True))
        badge = server.render_tier_badge_html(tier, disp, has_neon=True, email="u@gmail.com", is_ultra=True)
        self.assertIn("badge-ultra", badge)
        self.assertIn("20x ULTRA", badge)

    def test_refresh_single_account_clears_hdy_and_sets_ultra_and_claude_5h_reset(self):
        eng = server.HubEngine()
        now_ts = int(time.time())
        future_5h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 4 * 3600))
        acc = {
            "id": "acc-ultra-1",
            "email": "ultra@gmail.com",
            "access_token": "ya29.live",
            "expires_at": now_ts + 3600,
            "claude_disabled": True,
            "hdy_only": True,
            "claude_models": [],
            "claude_version": "hdy",
            "tier": "FREE_PRO",
            "tier_display": "仅 HDY",
            "has_5h": True,
            "has_neon": False,
            "claude": {
                "quota_5h": 1.0,
                "quota_weekly": 1.0,
                "reset_time": "2026-01-01T00:00:00Z",
                "reset_time_5h": "",
                "reset_time_weekly": "2026-01-01T00:00:00Z",
                "warmup_active": False,
            },
            "gemini": {
                "quota_5h": 0.99,
                "quota_weekly": 0.99,
                "reset_time_5h": future_5h,
                "reset_time_weekly": "2026-12-10T17:30:34Z",
            },
            "_region_checked_ts": now_ts - 60,
        }

        with patch.object(eng, "ensure_fresh_token", return_value=("ya29.live", False)), \
             patch.object(eng, "fetch_live_quota", return_value=({"3p-weekly": 1.0, "3p-5h": 1.0}, {}, None)), \
             patch.object(eng, "fetch_model_matrix_and_quotas", return_value={
                 "ok": True,
                 "claude_version": "5.5",
                 "claude_models": ["claude-opus-5-5-low", "claude-opus-5-5-medium", "claude-opus-5-5-high"],
                 "claude_disabled": False,
                 "has_hydrogen": True,
                 "gemini_rem": 0.99,
                 "gemini_rst": future_5h,
                 "gemini4_rem": 0.99,
                 "gemini4_rst": future_5h,
                 "claude_rem": 1.0,
                 "claude_rst": future_5h,
             }), \
             patch.object(eng, "fetch_code_assist_profile", return_value={
                 "ok": True,
                 "is_restricted": False,
                 "region_code": "",
                 "region_reason": "",
                 "paid_tier_id": "g1-ultra-tier",
                 "paid_tier_name": "Google AI Ultra",
                 "is_ultra": True,
                 "current_tier_id": "standard-tier",
             }), \
             patch.object(eng, "_sync_antigravity_tools_cache", return_value=None):
            ok = eng.refresh_single_account_quota("ultra@gmail.com", acc, probe_meta=False)

        self.assertTrue(ok)
        self.assertTrue(acc["is_ultra"])
        self.assertEqual(acc["paid_tier_id"], "g1-ultra-tier")
        self.assertEqual(acc["tier"], "PRO")
        self.assertEqual(acc["tier_display"], "20x ULTRA")
        self.assertFalse(acc["claude_disabled"])
        self.assertFalse(acc["hdy_only"])
        self.assertTrue(acc["has_neon"])
        self.assertEqual(acc["claude_version"], "5.5")
        self.assertEqual(acc["claude"]["reset_time_weekly"], "")
        self.assertEqual(acc["claude"]["reset_time_5h"], future_5h)

    def test_web_ui_renders_dropdowns_and_ultra_gold_row(self):
        fake_accounts = {
            "active_email": "pro@gmail.com",
            "accounts": {
                "ultra@gmail.com": {
                    "email": "ultra@gmail.com",
                    "has_5h": True,
                    "has_neon": True,
                    "is_ultra": True,
                    "paid_tier_id": "g1-ultra-tier",
                    "tier": "PAID_PRO",
                    "tier_display": "20x ULTRA",
                    "claude_version": "5.5",
                    "claude_models": ["claude-opus-5-5-high"],
                    "gemini": {"quota_5h": 0.99, "quota_weekly": 0.99},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
                },
                "pro@gmail.com": {
                    "email": "pro@gmail.com",
                    "has_5h": True,
                    "has_neon": True,
                    "tier": "PAID_PRO",
                    "tier_display": "付费 PRO",
                    "claude_version": "5.5",
                    "claude_models": ["claude-opus-5-5-high"],
                    "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9},
                    "claude": {"quota_5h": 0.9, "quota_weekly": 0.9},
                },
            },
        }
        with patch.object(server.ENGINE, "load_accounts", return_value=fake_accounts), \
             patch.object(server, "get_hub_settings", return_value={"language": "zh-CN"}), \
             patch.object(server, "get_auto_rotation_config", return_value={"mode": "paid_pro", "enabled": True, "policy": "paid_pro_only"}):
            html = server.render_dashboard_html(accept_language="zh-CN")
        self.assertIn('<select id="btn-rotation-toggle"', html)
        self.assertIn('<select id="status-filter-select"', html)
        self.assertIn('<select id="tier-filter-select"', html)
        self.assertIn('id="btn-add-account"', html)
        top_bar_chunk = html.split('<div class="top-right">', 1)[1].split('</div>', 1)[0]
        self.assertIn('openImportModal()', top_bar_chunk)
        self.assertIn('添加', top_bar_chunk)
        self.assertNotIn('添加账号', top_bar_chunk)
        self.assertNotIn('添加账户', top_bar_chunk)
        self.assertNotIn('value="ULTRA"', html)
        self.assertIn('value="20x_ultra"', html)
        self.assertIn("is-ultra-row", html)
        self.assertIn("background-color: #FEF3C7;", html)
        self.assertIn("20x ULTRA", html)
        self.assertIn('value="ultra_only"', html)

    def test_ultra_only_rotation_selects_and_evicts_non_ultra(self):
        """ultra_only 模式严格仅在 AI Ultra 账号间轮转，且当前活跃非 Ultra 时主动切走。"""
        from core.rotator import AntigravityQuotaRotator, _is_ultra_account

        ultra_1 = {
            "email": "u1@gmail.com",
            "refresh_token": "1//rt-u1",
            "has_5h": True,
            "has_neon": True,
            "is_ultra": True,
            "paid_tier_id": "g1-ultra-tier",
            "tier": "PAID_PRO",
            "claude_version": "5.5",
            "claude_models": ["claude-opus-5-5-high"],
            "gemini": {"quota_5h": 0.95, "quota_weekly": 0.95},
            "claude": {"quota_5h": 0.95, "quota_weekly": 0.95},
        }
        ultra_2 = {
            "email": "u2@gmail.com",
            "refresh_token": "1//rt-u2",
            "has_5h": True,
            "has_neon": True,
            "is_ultra": True,
            "paid_tier_id": "g1-ultra-tier",
            "tier": "PAID_PRO",
            "claude_version": "5.5",
            "claude_models": ["claude-opus-5-5-high"],
            "gemini": {"quota_5h": 0.85, "quota_weekly": 0.90},
            "claude": {"quota_5h": 0.90, "quota_weekly": 0.90},
        }
        pro_student = {
            "email": "stu@gmail.com",
            "refresh_token": "1//rt-stu",
            "has_5h": True,
            "has_neon": True,
            "is_ultra": False,
            "paid_tier_id": "g1-pro-tier",
            "tier": "PAID_PRO",
            "claude_version": "5.5",
            "claude_models": ["claude-opus-5-5-high"],
            "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
        }
        self.assertTrue(_is_ultra_account(ultra_1))
        self.assertFalse(_is_ultra_account(pro_student))

        rotator = AntigravityQuotaRotator(data_dir="/tmp/nonexistent-hub-dir")
        # 1. Non-Ultra active account -> must pick Ultra even if non-Ultra has 100% quota
        pool = {"u1@gmail.com": ultra_1, "u2@gmail.com": ultra_2, "stu@gmail.com": pro_student}
        self.assertEqual(
            rotator.pick_best_standby_account(pool, "stu@gmail.com", rot_mode="ultra_only"),
            "u1@gmail.com",
        )
        # 2. Only non-Ultra available -> returns None (never falls back to Student PRO / FREE)
        only_pro = {"u1@gmail.com": ultra_1, "stu@gmail.com": pro_student}
        self.assertIsNone(
            rotator.pick_best_standby_account(only_pro, "u1@gmail.com", rot_mode="ultra_only")
        )

        # 3. Config persistence round-trip & 429 guard stay on ultra_only
        cfg = server.normalize_rotation_mode("ultra_only") if hasattr(server, "normalize_rotation_mode") else None
        from core.rotator import normalize_rotation_mode
        self.assertEqual(normalize_rotation_mode("ultra_only"), ("ultra_only", "ultra_only"))
        self.assertEqual(normalize_rotation_mode("", enabled=True, policy="ultra_only"), ("ultra_only", "ultra_only"))

    def test_claude_first_tier_rule_ignores_paid_tier_and_clears_stale_overrides(self):
        from core.rotator import is_pro_account, is_ultra_account

        # 1. 没有 Claude 且无 5H：即使带 paid_tier_id=g1-pro-tier 与过期 tier_override=PAID_PRO，仍为 FREE
        downgraded = {
            "email": "demo_ultra_d@gmail.com",
            "paid_tier_id": "g1-pro-tier",
            "is_ultra": True,
            "tier_override": "PAID_PRO",
            "tier": "PAID_PRO",
            "claude_disabled": True,
            "claude_models": [],
            "claude_version": "hdy",
            "has_5h": False,
        }
        self.assertEqual(server.classify_account_tier(downgraded), ("FREE", "FREE", False, False))
        self.assertFalse(is_ultra_account(downgraded))
        self.assertFalse(is_pro_account(downgraded))

        # 2. 没有 Claude 但有 5H：即使带 paid_tier_id=g1-pro-tier，也是 FREE (保留 has_5h=True)
        hdy_5h = {
            "email": "demo_pro_d@gmail.com",
            "paid_tier_id": "g1-pro-tier",
            "claude_disabled": True,
            "hdy_only": True,
            "claude_models": [],
            "claude_version": "hdy",
            "has_5h": True,
        }
        self.assertEqual(server.classify_account_tier(hdy_5h), ("FREE", "FREE", False, True))
        self.assertFalse(is_pro_account(hdy_5h))

        # 3. 有 Claude：哪怕 paid_tier_id=free-tier 且无 neon，也是 PRO
        has_claude_acct = {
            "email": "claude46@gmail.com",
            "paid_tier_id": "free-tier",
            "claude_disabled": False,
            "claude_models": ["claude-sonnet-4-6"],
            "claude_version": "4.6",
            "has_5h": True,
        }
        self.assertEqual(server.classify_account_tier(has_claude_acct), ("PRO", "PRO", True, True))

        # 4. 实时刷新降级路径：demo_ultra_d 返回 gemini-weekly（无 gemini-5h）且 claude_disabled=True 时自动清掉过期 tier_override 与 has_5h
        eng = server.HubEngine()
        now_ts = int(time.time())
        weekly_rst = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 5 * 86400))
        acc = {
            "id": "acc-demo_ultra_d",
            "email": "demo_ultra_d@gmail.com",
            "access_token": "ya29.n8",
            "expires_at": now_ts + 3600,
            "tier": "PAID_PRO",
            "tier_override": "PAID_PRO",
            "has_5h": True,
            "is_ultra": True,
            "gemini": {"quota_5h": 0.9, "quota_weekly": 1.0, "reset_time_5h": "2026-12-04T10:00:00Z"},
            "claude": {"quota_5h": 0.9, "quota_weekly": 1.0},
            "_region_checked_ts": now_ts - 60,
            "_paid_tier_checked_ts": now_ts - 60,
        }
        with patch.object(eng, "ensure_fresh_token", return_value=("ya29.n8", False)), \
             patch.object(eng, "fetch_live_quota", return_value=({"gemini-weekly": 0.999, "3p-weekly": 1.0, "3p-5h": 1.0}, {"gemini-weekly": weekly_rst}, None)), \
             patch.object(eng, "fetch_model_matrix_and_quotas", return_value={
                 "ok": True,
                 "claude_version": "hdy",
                 "claude_models": [],
                 "claude_disabled": True,
                 "has_hydrogen": True,
                 "gemini_rem": 0.999,
                 "gemini_rst": weekly_rst,
                 "gemini4_rem": 0.999,
                 "gemini4_rst": weekly_rst,
                 "claude_rem": None,
                 "claude_rst": "",
             }), \
             patch.object(eng, "_sync_antigravity_tools_cache", return_value=None):
            ok = eng.refresh_single_account_quota("demo_ultra_d@gmail.com", acc, probe_meta=False)

        self.assertTrue(ok)
        self.assertNotIn("tier_override", acc)
        self.assertFalse(acc["has_5h"])
        self.assertFalse(acc["is_ultra"])
        self.assertEqual(acc["tier"], "FREE")
        self.assertEqual(acc["tier_display"], "FREE")

    def test_sync_from_local_language_server_merges_without_clobbering_other_accounts(self):
        import inspect
        import pathlib
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            hub_dir = pathlib.Path(td)
            data_dir = hub_dir / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            initial = {
                "active_email": "active@gmail.com",
                "accounts_order": ["active@gmail.com", "demo_ultra_d@gmail.com"],
                "accounts": {
                    "active@gmail.com": {"email": "active@gmail.com", "tier": "PAID_PRO", "has_5h": True},
                    "demo_ultra_d@gmail.com": {"email": "demo_ultra_d@gmail.com", "tier": "FREE", "has_5h": False, "is_ultra": False},
                },
            }
            (hub_dir / "accounts_hub.json").write_text(json.dumps(initial))
            (data_dir / "accounts_hub.json").write_text(json.dumps(initial))

            eng = server.HubEngine()
            with patch.object(eng, "load_accounts", return_value=json.loads(json.dumps(initial))):
                src_enroll = inspect.getsource(server.HubEngine.auto_ingest_system_account)
                self.assertNotIn("self.sync_from_local_language_server(data)", src_enroll)
                self.assertIn("with self.lock:", src_enroll)
                self.assertIn("latest_data = self.load_accounts()", src_enroll)
            src_sync = inspect.getsource(server.HubEngine.sync_from_local_language_server)
            self.assertIn("with self.lock:", src_sync)
            self.assertIn("latest_data = self.load_accounts()", src_sync)

    def test_hyd_quota_persistence_proto3_zero_and_expired_reset_recovery(self):
        import datetime as _dt
        import os
        import pathlib
        import tempfile
        from core.rotator import AntigravityQuotaRotator

        now_utc = _dt.datetime.now(_dt.timezone.utc)
        fut_5h = (now_utc + _dt.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        fut_wk = (now_utc + _dt.timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        past_iso = (now_utc - _dt.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

        # 1. proto3 0.0 省略 remainingFraction 识别 vs 空桶跳过
        self.assertEqual(server._extract_quota_fraction(None, fut_5h), 0.0)
        self.assertIsNone(server._extract_quota_fraction(None, ""))

        # 2. sync_from_local_language_server(data=None) 持久化 Hyd 配额与 active_email
        with tempfile.TemporaryDirectory() as td:
            hub_dir = pathlib.Path(td)
            data_dir = hub_dir / "data"
            daemon_dir = hub_dir / "daemon"
            data_dir.mkdir(parents=True, exist_ok=True)
            daemon_dir.mkdir(parents=True, exist_ok=True)
            (daemon_dir / "hub_1.json").write_text(json.dumps({"pid": os.getpid(), "httpPort": 19999, "csrfToken": "tok"}))
            seed = {
                "active_email": "other@gmail.com",
                "accounts_order": ["demo_ultra_b@gmail.com", "other@gmail.com"],
                "accounts": {
                    "demo_ultra_b@gmail.com": {
                        "email": "demo_ultra_b@gmail.com",
                        "tier": "PAID_PRO",
                        "paid_tier_id": "g1-ultra-tier",
                        "has_5h": True,
                        "claude_version": "5.5",
                        "gemini": {"quota_5h": 0.0, "quota_weekly": 0.9},
                        "claude": {"quota_5h": 0.8, "quota_weekly": 0.9},
                    },
                    "other@gmail.com": {"email": "other@gmail.com", "tier": "FREE", "has_5h": False},
                },
            }
            (hub_dir / "accounts_hub.json").write_text(json.dumps(seed))
            (data_dir / "accounts_hub.json").write_text(json.dumps(seed))

            class _MockHTTPResp:
                def __init__(self, obj):
                    self._b = json.dumps(obj).encode("utf-8")
                def __enter__(self): return self
                def __exit__(self, *a): return False
                def read(self): return self._b

            def _fake_urlopen(req, *a, **kw):
                u = req.full_url if hasattr(req, "full_url") else str(req)
                if "GetUserStatus" in u:
                    return _MockHTTPResp({
                        "userStatus": {
                            "email": "demo_ultra_b@gmail.com",
                            "cascadeModelConfigData": {
                                "clientModelConfigs": [
                                    {"modelId": "gemini-3-flash", "label": "Flash", "quotaInfo": {"remainingFraction": 0.0, "resetTime": fut_wk}},
                                    {"modelId": "gemini-4-hydrogen-sonar", "label": "Hydrogen", "quotaInfo": {"remainingFraction": 0.96, "resetTime": fut_5h}},
                                    {"modelId": "claude-opus-5-5-high", "label": "Opus", "quotaInfo": {"remainingFraction": 0.82, "resetTime": fut_5h}},
                                ]
                            },
                        }
                    })
                return _MockHTTPResp({"response": {"groups": []}})

            with patch.object(server, "BASE_DATA_DIR", str(hub_dir)), \
                 patch.object(server, "HUB_DIR", str(data_dir)), \
                 patch.object(server, "ACCOUNTS_HUB_FILE", str(data_dir / "accounts_hub.json")), \
                 patch("os.path.expanduser", side_effect=lambda p: str(daemon_dir) if "daemon" in p else (str(hub_dir / "accounts_hub.json") if str(p).startswith("~") else p)), \
                 patch("urllib.request.urlopen", side_effect=_fake_urlopen):
                eng = server.HubEngine()
                changed = eng.sync_from_local_language_server()
                self.assertTrue(changed)
                reloaded = eng.load_accounts()
                self.assertEqual(reloaded["active_email"], "demo_ultra_b@gmail.com")
                q_g = reloaded["accounts"]["demo_ultra_b@gmail.com"]["gemini"]
                self.assertAlmostEqual(q_g["quota_5h"], 0.96, places=3)
                self.assertAlmostEqual(q_g["quota_weekly"], 0.9, places=3)

        # 3. 过期 5h/周窗口本地展示自愈 + rotator 不误切号
        expired_data = {
            "active_email": "demo_ultra_b@gmail.com",
            "accounts": {
                "demo_ultra_b@gmail.com": {
                    "email": "demo_ultra_b@gmail.com",
                    "tier": "PAID_PRO",
                    "paid_tier_id": "g1-ultra-tier",
                    "has_5h": True,
                    "has_neon": True,
                    "claude_version": "5.5",
                    "refresh_token": "rt-q",
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0, "reset_time_5h": past_iso, "reset_time_weekly": past_iso},
                    "claude": {"quota_5h": 0.9, "quota_weekly": 0.9, "reset_time_5h": fut_5h, "reset_time_weekly": fut_wk},
                }
            },
        }
        with patch.object(server.ENGINE, "load_accounts", return_value=expired_data):
            html = server.render_table_rows(include_oob=False)
        self.assertIn('data-gemini-5h="1.0"', html)
        self.assertIn('data-gemini-w="1.0"', html)
        self.assertNotIn("用尽", html)

        with tempfile.TemporaryDirectory() as rtd:
            rot = AntigravityQuotaRotator(data_dir=rtd)
            rot.log_watcher = None
            rot_dir = pathlib.Path(rtd) / "data"
            rot_dir.mkdir(parents=True, exist_ok=True)
            (rot_dir / "accounts_hub.json").write_text(json.dumps(expired_data))
            (pathlib.Path(rtd) / "auto_rotation_config.json").write_text(json.dumps({"mode": "ultra_only", "enabled": True}))
            (rot_dir / "hub_settings.json").write_text(json.dumps({"background_usage_polling": False, "gemini_threshold": 0}))
            with patch.object(rot.switcher, "ensure_fresh_token", return_value=("at", False)):
                rotated = rot.check_and_rotate_once()
            self.assertFalse(rotated)

    def test_v500_countdown_formatting_and_tier_summary_invariants(self):
        import datetime as _dt

        now_ts = int(time.time())
        iso_after = lambda sec: _dt.datetime.fromtimestamp(now_ts + sec, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # 1. <24h and >=24h countdown formatting invariants (never 23h 59m 59s)
        with patch("hub.server.time.time", return_value=float(now_ts)):
            self.assertEqual(server.format_reset_time(iso_after(25)), "0h 00m")
            self.assertEqual(server.format_reset_time(iso_after(5 * 60 + 3)), "0h 05m")
            self.assertEqual(server.format_reset_time(iso_after(59 * 60 + 59)), "0h 59m")
            self.assertEqual(server.format_reset_time(iso_after(10 * 3600)), "10h 00m")
            self.assertEqual(server.format_reset_time(iso_after(12 * 3600 + 34 * 60)), "12h 34m")
            self.assertEqual(server.format_reset_time(iso_after(23 * 3600 + 59 * 60)), "23h 59m")
            self.assertEqual(server.format_reset_time(iso_after(24 * 3600)), "1d 00h")
            self.assertEqual(server.format_reset_time(iso_after(6 * 86400 + 23 * 3600)), "6d 23h")

        # 2. Tier summary invariant (pro_total + free_count == total) & zero legacy tier leakage
        mixed_accounts = {
            "active_email": "u1@gmail.com",
            "accounts": {
                "u1@gmail.com": {
                    "email": "u1@gmail.com",
                    "has_5h": True,
                    "is_ultra": True,
                    "paid_tier_id": "g1-ultra-tier",
                    "claude_version": "5.5",
                    "claude_models": ["claude-opus-5-5-high"],
                    "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9, "reset_time_5h": iso_after(45240)},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": iso_after(3599)},
                },
                "stu_legacy@gmail.com": {
                    "email": "stu_legacy@gmail.com",
                    "tier_override": "STUDENT_PRO",
                    "has_5h": True,
                    "claude_version": "5.5",
                    "claude_models": ["claude-opus-5-5-high"],
                    "gemini": {"quota_5h": 0.8, "quota_weekly": 0.8},
                    "claude": {"quota_5h": 0.8, "quota_weekly": 0.8},
                },
                "free_hdy@gmail.com": {
                    "email": "free_hdy@gmail.com",
                    "tier": "FREE_PRO",
                    "claude_disabled": True,
                    "hdy_only": True,
                    "has_5h": True,
                    "gemini": {"quota_5h": 0.7, "quota_weekly": 0.7},
                    "claude": {"quota_5h": 0.0, "quota_weekly": 0.0},
                },
            },
        }
        pro_total, ultra_count, free_count, active_tier, active_disp = server._summarize_account_tiers(
            mixed_accounts["accounts"], mixed_accounts["active_email"]
        )
        self.assertEqual(pro_total, 2)
        self.assertEqual(ultra_count, 1)
        self.assertEqual(free_count, 1)
        self.assertEqual(pro_total + free_count, 3)
        self.assertEqual(active_tier, "PRO")
        self.assertEqual(active_disp, "20x ULTRA")

        with patch.object(server.ENGINE, "load_accounts", return_value=mixed_accounts):
            html = server.render_dashboard_html()
        for legacy in ("仅 HDY", "仅 HYD", "学生 PRO", "付费 PRO", "免费 PRO", "active-account-pill", "G:2 C:"):
            self.assertNotIn(legacy, html)
        self.assertIn("无 Claude", html)
        self.assertIn(">5H<", html)
        self.assertIn(">W<", html)
        self.assertIn('data-full="1"', html)
        self.assertIn("min-width: 544px", html)

        # 3. <600s imminent reset class & wall-clock title tooltip
        with patch("hub.server.time.time", return_value=float(now_ts)):
            cell_imminent = server.render_quota_cell(
                0.95, 0.85, "0h 05m", "3d 00h", model_type="gemini", has_5h=True,
                reset_5h_ts=now_ts + 300, reset_weekly_ts=now_ts + 86400 * 3,
            )
        self.assertIn("q-reset-imminent", cell_imminent)
        self.assertIn("重置于 ", cell_imminent)


if __name__ == "__main__":
    unittest.main()
