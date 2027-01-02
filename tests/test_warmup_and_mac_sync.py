#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_warmup_and_mac_sync.py
防回归单元测试：覆盖 Git Mac 版全功能同步、真实 1-token 随机错峰预热与倒计时防遮蔽契约
"""

import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from io import BytesIO
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import hub.server as hub_server
from core.switcher import AntigravityPhysicalManager
from hub.importer import normalize_account_record
from hub.server import HubEngine, render_dashboard_html, render_quota_cell


def _write_json(path: str, payload: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


class _FakeHTTPResp:
    def __init__(self, status: int, body: dict):
        self.status = status
        self._raw = json.dumps(body).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class TestWarmupAndMacSync(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_dir = self.tmpdir.name
        os.makedirs(os.path.join(self.data_dir, "data"), exist_ok=True)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_sync_external_pools_handles_free_none_quota_5h(self):
        """sync_external_pools 处理 FREE 账号 quota_5h=None 时不得抛出 TypeError"""
        hub_data = {
            "active_email": "paid_demo@example.com",
            "accounts": {
                "paid_demo@example.com": {
                    "email": "paid_demo@example.com",
                    "has_5h": True,
                    "tier": "PAID_PRO",
                    "gemini": {"quota_5h": 0.88, "quota_weekly": 0.90},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 0.95},
                },
                "free_demo@example.com": {
                    "email": "free_demo@example.com",
                    "has_5h": False,
                    "tier": "FREE",
                    "gemini": {"quota_5h": None, "quota_weekly": 0.72},
                    "claude": {"quota_5h": None, "quota_weekly": 1.0},
                },
            },
        }
        tools_dir = os.path.join(self.data_dir, "tools")
        tools_acc_dir = os.path.join(tools_dir, "accounts")
        hub_dir = os.path.join(self.data_dir, "data")

        with patch.object(hub_server, "ANTIGRAVITY_TOOLS_DIR", tools_dir), \
             patch.object(hub_server, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", tools_acc_dir), \
             patch.object(hub_server, "HUB_DIR", hub_dir):
            eng = HubEngine()
            eng.sync_external_pools(hub_data)

        pool_file = os.path.join(self.data_dir, "antigravity_account_pool.json")
        self.assertTrue(os.path.isfile(pool_file))
        with open(pool_file, "r", encoding="utf-8") as f:
            pool = json.load(f)
        self.assertEqual(len(pool), 2)
        free_entry = next(x for x in pool if x["email"] == "free_demo@example.com")
        self.assertEqual(free_entry["last_5h_fraction"], 1.0)

    def test_phantom_3p_5h_without_gemini_5h_classified_as_free(self):
        """当官网仅返回 gemini-weekly + 无 resetTime 的 3p-5h 而无 gemini-5h 时，必须严谨判为 FREE"""
        email = "free_edge_demo@example.com"
        acc = {
            "id": "acc_edge_1",
            "email": email,
            "access_token": "at_edge",
            "refresh_token": "rt_edge",
            "expires_at": int(time.time()) + 3600,
            "gemini": {},
            "claude": {},
        }
        eng = HubEngine()
        quotas = {"gemini-weekly": 1.0, "3p-weekly": 1.0, "3p-5h": 1.0}
        resets = {"gemini-weekly": "2026-11-28T03:00:00Z"}
        with patch.object(eng, "fetch_live_quota", return_value=(quotas, resets, None)), \
             patch.object(eng, "fetch_available_models", return_value=("4.6", ["claude-sonnet-4-6"])), \
             patch.object(eng, "_sync_antigravity_tools_cache"):
            ok = eng.refresh_single_account_quota(email, acc)

        self.assertTrue(ok)
        self.assertFalse(acc["has_5h"])
        self.assertIsNone(acc["gemini"]["quota_5h"])
        self.assertIsNone(acc["claude"]["quota_5h"])
        self.assertEqual(acc["gemini"]["reset_time_5h"], "")
        self.assertEqual(acc["claude"]["reset_time_5h"], "")

    def test_warmup_ping_payload_and_failure_never_forges_countdown(self):
        """send_real_warmup_ping 必须携带 project 字段与准确模型；HTTP 500 失败绝不伪造倒计时"""
        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        captured_bodies = []

        def fake_urlopen(req, timeout=12, context=None):
            captured_bodies.append(json.loads(req.data.decode("utf-8")))
            return _FakeHTTPResp(200, {"response": {"usageMetadata": {"totalTokenCount": 5}}})

        email_paid = "paid_demo@example.com"
        email_free_pro = "freepro_demo@example.com"
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(
            accounts_path,
            {
                "active_email": email_paid,
                "accounts": {
                    email_paid: {
                        "email": email_paid,
                        "tier": "PAID_PRO",
                        "has_5h": True,
                        "claude_version": "5.5",
                        "claude_models": ["claude-sonnet-5-5-low"],
                        "access_token": "at_paid",
                        "refresh_token": "rt_paid",
                        "expiry_timestamp": int(time.time()) + 3600,
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 0.8},
                        "claude": {"quota_5h": 1.0, "quota_weekly": 0.8},
                    },
                    email_free_pro: {
                        "email": email_free_pro,
                        "tier": "FREE_PRO",
                        "has_5h": True,
                        "claude_version": "4.6",
                        "claude_models": ["claude-sonnet-4-6"],
                        "access_token": "at_fp",
                        "refresh_token": "rt_fp",
                        "expiry_timestamp": int(time.time()) + 3600,
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 0.9},
                        "claude": {"quota_5h": 1.0, "quota_weekly": 0.9},
                    },
                },
            },
        )

        future_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(time.time()) + 17998))
        live_ret = ({"gemini-5h": 1.0, "gemini-weekly": 0.8, "3p-5h": 0.9999, "3p-weekly": 0.8},
                    {"gemini-5h": future_iso, "3p-5h": future_iso}, None)

        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch("time.sleep"), \
             patch.object(mgr, "fetch_live_quota", return_value=live_ret):
            hd = mgr.load_hub_accounts()
            res_paid = mgr.warmup_single_account(dict(hd["accounts"][email_paid], email=email_paid), warmup_mode="dual")
            res_fp = mgr.warmup_single_account(dict(hd["accounts"][email_free_pro], email=email_free_pro), warmup_mode="dual")

        self.assertEqual(res_paid["status"], "success")
        self.assertEqual(res_fp["status"], "success")
        self.assertTrue(all(b.get("project") == "aicode-consumers" for b in captured_bodies))
        sent_models = [b.get("model") for b in captured_bodies]
        self.assertIn("gemini-4-hydrogen-sonar", sent_models)
        self.assertIn("claude-sonnet-5-5-low", sent_models)
        self.assertIn("claude-sonnet-4-6", sent_models)

        # HTTP 500 失败场景：严禁伪造 reset_time_5h 或返回 success
        fail_email = "fail_demo@example.com"
        _write_json(
            accounts_path,
            {
                "active_email": fail_email,
                "accounts": {
                    fail_email: {
                        "email": fail_email,
                        "tier": "FREE_PRO",
                        "has_5h": True,
                        "claude_version": "4.6",
                        "access_token": "at_fail",
                        "refresh_token": "rt_fail",
                        "expiry_timestamp": int(time.time()) + 3600,
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 0.9, "reset_time_5h": ""},
                        "claude": {"quota_5h": 1.0, "quota_weekly": 0.9, "reset_time_5h": ""},
                    }
                },
            },
        )
        http_500 = urllib.error.HTTPError("https://example.com", 500, "err", {}, BytesIO(b"upstream err"))
        with patch("urllib.request.urlopen", side_effect=http_500):
            res_fail = mgr.warmup_single_account(dict(mgr.load_hub_accounts()["accounts"][fail_email], email=fail_email))

        self.assertEqual(res_fail["status"], "failed")
        hd_after = mgr.load_hub_accounts()
        self.assertEqual(hd_after["accounts"][fail_email]["gemini"]["reset_time_5h"], "")
        self.assertEqual(hd_after["accounts"][fail_email]["claude"]["reset_time_5h"], "")

    def test_staggered_warmup_skips_free_and_active_accounts(self):
        """错峰调度跳过 FREE 与已在走倒计时的 PRO 账号，到期仅触发待预热 PRO 账号"""
        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        now_ts = int(time.time())
        active_reset_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 12000))
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")

        accounts = {
            "active_cd@example.com": {
                "email": "active_cd@example.com",
                "tier": "PAID_PRO",
                "has_5h": True,
                "refresh_token": "rt1",
                "gemini": {"quota_5h": 0.70, "quota_weekly": 0.80, "reset_time_5h": active_reset_iso},
                "claude": {"quota_5h": 0.90, "quota_weekly": 0.80, "reset_time_5h": active_reset_iso},
            },
            "idle_pro@example.com": {
                "email": "idle_pro@example.com",
                "tier": "FREE_PRO",
                "has_5h": True,
                "refresh_token": "rt2",
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.95, "reset_time_5h": ""},
                "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": ""},
            },
            "free_user@example.com": {
                "email": "free_user@example.com",
                "tier": "FREE",
                "has_5h": False,
                "refresh_token": "rt3",
                "gemini": {"quota_5h": None, "quota_weekly": 1.0, "reset_time_5h": ""},
                "claude": {"quota_5h": None, "quota_weekly": 1.0, "reset_time_5h": ""},
            },
        }
        _write_json(accounts_path, {"active_email": "active_cd@example.com", "accounts": accounts})

        acc_list = [dict(v, email=k) for k, v in accounts.items()]
        mgr.rebalance_and_align_staggered_ladder(acc_list, force=False, stagger_sec=60, warmup_mode="dual")

        sched = mgr.load_warmup_schedule()
        self.assertNotIn("free_user@example.com", sched)
        self.assertIn("idle_pro@example.com", sched)
        # 绝不伪造 accounts_hub.json 的 reset_time_5h
        hd_disk = mgr.load_hub_accounts()
        self.assertEqual(hd_disk["accounts"]["idle_pro@example.com"]["gemini"]["reset_time_5h"], "")

        # 到期后自动触发仅点名 idle_pro
        sched["idle_pro@example.com"]["next_warmup_ts"] = now_ts - 5
        mgr.save_warmup_schedule(sched)
        with patch.object(mgr, "warmup_single_account", return_value={"email": "idle_pro@example.com", "status": "success"}) as mock_wu:
            triggered = mgr.check_and_trigger_due_staggered_warmup(stagger_sec=60, warmup_mode="dual")

        self.assertEqual(triggered, 1)
        mock_wu.assert_called_once()
        self.assertEqual(mock_wu.call_args[0][0]["email"], "idle_pro@example.com")

    def test_render_quota_cell_displays_countdown_at_100pct(self):
        """即使 5h 额度为 100% (1.0)，存在有效倒计时显示真实倒计时，未激活满窗显示系统 4h 59m，小于 1 分钟诚实按秒显示"""
        html_active = render_quota_cell(1.0, 0.90, "4h 58m", "6d 10h", model_type="gemini", has_5h=True)
        self.assertIn("4h 58m", html_active)
        self.assertNotIn("满额", html_active)

        html_unwarmed = render_quota_cell(1.0, 0.90, "", "6d 10h", model_type="gemini", has_5h=True)
        self.assertIn("4h 59m", html_unwarmed)
        self.assertNotIn("待预热", html_unwarmed)
        self.assertNotIn("满额", html_unwarmed)

        # 统一按 Xh XXm 显示（1 小时内显示 0h XXm，到期及不足 1 分钟显示 0h 00m），不显示秒
        now_ts = int(time.time())
        iso_30s = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 30))
        iso_exp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts - 5))
        self.assertEqual(hub_server._format_live_5h_reset_str(iso_30s, now_ts), "0h 00m")
        self.assertEqual(hub_server._format_live_5h_reset_str(iso_exp, now_ts), "0h 00m")
        self.assertEqual(hub_server._format_live_5h_reset_str("", now_ts), "4h 59m")

    def test_sub_half_percent_weekly_shorts_5h_and_skips_warmup(self):
        """周额度 <0.5% (显示 0%) 时，5H 短路显示 0% Capped 且不显示倒计时，并跳过该桶预热而保留另一健康桶"""
        html_dep = render_quota_cell(1.0, 0.0045, "4h 39m", "5d 12h", model_type="gemini", has_5h=True)
        self.assertIn(">Capped<", html_dep)
        self.assertNotIn(">用尽<", html_dep)
        self.assertNotIn(">Depleted<", html_dep)
        self.assertIn(">0%<", html_dep)
        self.assertNotIn("100%", html_dep)
        self.assertNotIn("4h 39m", html_dep)

        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        acc = {
            "email": "partial_demo@example.com",
            "tier": "PAID_PRO",
            "has_5h": True,
            "refresh_token": "rt_part",
            "gemini": {"quota_5h": 1.0, "quota_weekly": 0.0045, "reset_time_5h": ""},
            "claude": {"quota_5h": 1.0, "quota_weekly": 0.50, "reset_time_5h": ""},
        }
        pending = mgr._account_pending_warmup_buckets(acc, {}, int(time.time()), warmup_mode="dual")
        self.assertEqual(pending, ["claude"])

    def test_mac_web_dashboard_parity_and_zero_lan_leak(self):
        """验证 Git Mac Web 看板具备活跃类别徽标与三档快筛，且无任何内网 IP 硬编码泄漏"""
        sample_accounts = {
            "active_email": "alpha@example.com",
            "accounts": {
                "alpha@example.com": {
                    "email": "alpha@example.com",
                    "tier": "PAID_PRO",
                    "has_5h": True,
                    "claude_version": "5.5",
                    "claude_models": ["claude-sonnet-5-5-low"],
                    "gemini": {"quota_5h": 0.99, "quota_weekly": 0.70, "reset_time_5h": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 14000))},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 0.90, "reset_time_5h": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 15000))},
                    "refresh_token": "rt_a",
                },
                "beta@example.com": {
                    "email": "beta@example.com",
                    "tier": "FREE",
                    "has_5h": False,
                    "claude_version": "4.6",
                    "gemini": {"quota_5h": None, "quota_weekly": 0.85, "reset_time_5h": ""},
                    "claude": {"quota_5h": None, "quota_weekly": 1.0, "reset_time_5h": ""},
                    "refresh_token": "rt_b",
                },
            },
        }
        with patch.object(hub_server.ENGINE, "load_accounts", return_value=sample_accounts):
            html = render_dashboard_html()

        self.assertNotIn("active-account-pill", html)
        self.assertNotIn("active-tier-paid", html)
        self.assertIn('id="tier-filter-select"', html)
        self.assertIn('value="20x_ultra"', html)
        self.assertIn('value="PRO"', html)
        self.assertIn('value="FREE"', html)
        self.assertIn('id="pool-count-pill"', html)
        self.assertIn('>2 / 2<', html)
        self.assertNotIn("G:2 C:", html)
        self.assertNotIn("10.0.0." + "200", html)
        self.assertNotIn("01 M4", html)
        # v4.2.0 紧凑化与功能收口门禁：删除状态列、TopG 与预热按钮，保留勾选、序号与设置内预热开关
        self.assertIn("th-check", html)
        self.assertIn("th-num", html)
        self.assertNotIn("col-center th-status", html)
        self.assertNotIn(">状态</th>", html)
        self.assertNotIn('class="col-status"', html)
        self.assertNotIn("btn-top-gemini", html)
        self.assertNotIn("doSwitchTopGemini", html)
        self.assertNotIn("btn-warmup-all", html)
        self.assertNotIn("doWarmupAccount", html)
        self.assertIn("cfg-hourly-warmup", html)
        self.assertIn("min-width: 544px", html)
        self.assertIn("20 / 页", html)
        self.assertIn("const PAGE_SIZE = 20;", html)

    def test_region_restriction_detection_isolation_and_unlock_rendering(self):
        """验证 loadCodeAssist 地区受限检测、自动解除、轮转/预热隔离及 Web 端红旗+解锁按钮渲染"""
        from core.rotator import AntigravityQuotaRotator

        eng = HubEngine()
        # 1. UNSUPPORTED_LOCATION -> (True, "CN", "UNSUPPORTED_LOCATION")
        inelig_resp = _FakeHTTPResp(200, {
            "ineligibleTiers": [{
                "reasonCode": "UNSUPPORTED_LOCATION",
                "reasonMessage": "not available in your location",
                "tierId": "free-tier",
            }]
        })
        with patch("urllib.request.urlopen", return_value=inelig_resp):
            restricted, code, reason = eng.check_account_region_eligibility("at_cn")
        self.assertTrue(restricted)
        self.assertEqual(code, "CN")
        self.assertEqual(reason, "UNSUPPORTED_LOCATION")

        # 2. Eligible currentTier -> (False, "", "") 自动解除受限
        ok_resp = _FakeHTTPResp(200, {"currentTier": {"id": "free-tier"}, "ineligibleTiers": []})
        with patch("urllib.request.urlopen", return_value=ok_resp):
            restricted2, code2, reason2 = eng.check_account_region_eligibility("at_ok")
        self.assertIs(restricted2, False)
        self.assertEqual(code2, "")
        self.assertEqual(reason2, "")

        # 3. 轮转器与预热引擎均严格跳过 region_restricted=True 账号
        accounts = {
            "active@example.com": {
                "email": "active@example.com",
                "refresh_token": "rt0",
                "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0},
            },
            "cn_blocked@example.com": {
                "email": "cn_blocked@example.com",
                "refresh_token": "rt_cn",
                "tier": "FREE_PRO",
                "has_5h": True,
                "region_restricted": True,
                "region_code": "CN",
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": ""},
                "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": ""},
            },
            "healthy_us@example.com": {
                "email": "healthy_us@example.com",
                "refresh_token": "rt_us",
                "tier": "FREE",
                "has_5h": False,
                "region_restricted": False,
                "gemini": {"quota_5h": None, "quota_weekly": 0.60},
                "claude": {"quota_5h": None, "quota_weekly": 1.0},
            },
        }
        rot = AntigravityQuotaRotator(data_dir=self.data_dir)
        picked = rot.pick_best_standby_account(accounts, "active@example.com", rot_mode="gemini")
        self.assertEqual(picked, "healthy_us@example.com")

        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        wu_res = mgr.warmup_single_account(accounts["cn_blocked@example.com"])
        self.assertEqual(wu_res["status"], "region_restricted")

        # 4. Web 端渲染红色中国国旗 SVG + 「解锁」按钮直达 Google 地区修改表单
        with patch.object(hub_server.ENGINE, "load_accounts", return_value={"active_email": "active@example.com", "accounts": accounts}):
            html = render_dashboard_html()
        self.assertIn("region-flag-cn", html)
        self.assertIn("btn-region-unlock", html)
        self.assertIn("country-association-form", html)
        self.assertIn(">解锁</a>", html)

    def test_importer_handles_free_none_quota_5h(self):
        """importer.normalize_account_record 安全接纳 FREE 账号 quota_5h=None 并保留三档元数据"""
        rec = normalize_account_record({
            "email": "free_imp@example.com",
            "tier": "FREE",
            "has_5h": False,
            "refresh_token": "rt_free",
            "gemini": {"quota_5h": None, "quota_weekly": 0.65},
            "claude": {"quota_5h": None, "quota_weekly": 1.0},
        })
        self.assertIsNotNone(rec)
        self.assertEqual(rec["tier"], "FREE")
        self.assertFalse(rec["has_5h"])
        self.assertFalse(rec["pro"])
        self.assertIsNone(rec["gemini"]["quota_5h"])
        self.assertIsNone(rec["claude"]["quota_5h"])

    def test_v440_four_tier_and_gold_neon_badge(self):
        """v5.0.0 统一 PRO/FREE/20x ULTRA 分类与 badge-ultra/badge-pro/badge-free 徽标渲染"""
        from hub.server import classify_account_tier, detect_account_has_neon, render_tier_badge_html
        from core.rotator import is_pro_account, is_ultra_account

        ultra_acc = {"email": "ultra@example.com", "tier": "PRO", "is_ultra": True, "paid_tier_id": "g1-ultra-tier", "has_5h": True, "claude_version": "5.5"}
        pro_acc = {"email": "pro@example.com", "tier_override": "STUDENT_PRO", "has_5h": True, "claude_version": "5.5"}
        legacy_freepro_acc = {"email": "normfree@example.com", "tier": "FREE_PRO", "has_5h": True, "claude_version": "4.6"}
        pure_free_acc = {"email": "free@example.com", "tier": "FREE", "has_5h": False, "claude_disabled": True}

        self.assertEqual(classify_account_tier(ultra_acc)[:2], ("PRO", "20x ULTRA"))
        self.assertTrue(is_ultra_account(ultra_acc))
        self.assertTrue(is_pro_account(ultra_acc))

        self.assertEqual(classify_account_tier(pro_acc)[:2], ("PRO", "PRO"))
        self.assertTrue(detect_account_has_neon(pro_acc))
        self.assertTrue(is_pro_account(pro_acc))

        self.assertEqual(classify_account_tier(legacy_freepro_acc)[:2], ("PRO", "PRO"))
        self.assertTrue(is_pro_account(legacy_freepro_acc))

        self.assertEqual(classify_account_tier(pure_free_acc)[:2], ("FREE", "FREE"))
        self.assertFalse(is_pro_account(pure_free_acc))

        html_ultra = render_tier_badge_html("PRO", "20x ULTRA", has_neon=True, email="ultra@example.com", is_ultra=True)
        html_pro = render_tier_badge_html("PRO", "PRO", has_neon=True, email="pro@example.com")
        html_free = render_tier_badge_html("FREE", "FREE", has_neon=False, email="free@example.com")
        self.assertIn("badge-ultra", html_ultra)
        self.assertIn("20x ULTRA", html_ultra)
        self.assertIn("badge-pro", html_pro)
        self.assertIn("PRO", html_pro)
        self.assertIn("badge-free", html_free)
        self.assertIn("FREE", html_free)

    def test_v440_scheme_a_isolation_invariants(self):
        """v4.4.0 方案 A 强隔离：独立浏览器容器、永久独立 installation_id、低并发错峰与独立代理"""
        import inspect
        from core.switcher import ensure_account_installation_id, build_account_opener
        from hub.server import get_account_browser_profile, launch_browser_for_auth

        # 1. 每个账号永久分配独立的 UUID installation_id
        acc_a = {"email": "alpha@example.com"}
        acc_b = {"email": "beta@example.com"}
        id_a1 = ensure_account_installation_id(acc_a)
        id_a2 = ensure_account_installation_id(acc_a)
        id_b1 = ensure_account_installation_id(acc_b)
        self.assertEqual(id_a1, id_a2)
        self.assertNotEqual(id_a1, id_b1)
        self.assertEqual(len(id_a1), 36)

        # 2. 独立浏览器容器名稳定、唯一且脱敏
        p_a = get_account_browser_profile("alpha@example.com")
        p_b = get_account_browser_profile("beta@example.com")
        self.assertNotEqual(p_a, p_b)
        self.assertTrue(p_a.startswith("acc_"))
        self.assertNotIn("alpha", p_a)

        # 3. launch_browser_for_auth 默认 isolated=True
        sig = inspect.signature(launch_browser_for_auth)
        self.assertTrue(sig.parameters["isolated"].default)

        # 4. 单账号代理 opener 可安全构造
        opener = build_account_opener("http://127.0.0.1:17890")
        self.assertIsNotNone(opener)

        # 5. server.py 源码中禁止 6 线程瞬间齐射与解封 isolated=False
        with open(os.path.join(os.path.dirname(__file__), "..", "hub", "server.py"), encoding="utf-8") as sf:
            server_src = sf.read()
        self.assertNotIn("max_workers=6", server_src)
        self.assertIn("max_workers=2", server_src)
        self.assertNotIn("launch_browser_for_auth(smart_url, isolated=False", server_src)
        self.assertIn('elif parsed.path == "/api/region_unlock":', server_src)
        self.assertIn('elif parsed.path == "/api/set_tier":', server_src)

    def test_boot_network_readiness_guard_behavior_and_wiring(self):
        """开机冷启动网络就绪守卫：验证在线秒过、冷启动 DNS 失败重试自愈、超时安全降级及守护线程接线"""
        import socket as _socket

        # 1. 网络已在线时首轮立即返回 True 且零休眠
        sleeps = []
        closed = []

        class _DummyConn:
            def close(self):
                closed.append(True)

        ok_fast = hub_server.wait_for_upstream_network_ready(
            hosts=("oauth2.googleapis.com",),
            timeout_sec=5.0,
            poll_interval=0.2,
            resolver=lambda h, p: [(0, 0, 0, "", ("142.250.0.1", p))],
            connector=lambda h, p, t: _DummyConn(),
            sleeper=lambda s: sleeps.append(s),
        )
        self.assertTrue(ok_fast)
        self.assertEqual(len(sleeps), 0)
        self.assertEqual(len(closed), 1)

        # 2. 模拟冷启动前 3 轮抛出 [Errno -3] Temporary failure in name resolution，第 4 轮网络恢复
        attempts = {"n": 0}
        retry_sleeps = []

        def _flaky_resolver(h, p):
            attempts["n"] += 1
            if attempts["n"] <= 3:
                raise _socket.gaierror(-3, "Temporary failure in name resolution")
            return [(0, 0, 0, "", ("142.250.0.1", p))]

        ok_retry = hub_server.wait_for_upstream_network_ready(
            hosts=("oauth2.googleapis.com",),
            timeout_sec=5.0,
            poll_interval=0.05,
            resolver=_flaky_resolver,
            connector=lambda h, p, t: _DummyConn(),
            sleeper=lambda s: retry_sleeps.append(s),
        )
        self.assertTrue(ok_retry)
        self.assertEqual(attempts["n"], 4)
        self.assertEqual(len(retry_sleeps), 3)

        # 3. 持续断网超过 timeout_sec 后安全返回 False 且不抛异常
        ok_timeout = hub_server.wait_for_upstream_network_ready(
            hosts=("oauth2.googleapis.com",),
            timeout_sec=0.08,
            poll_interval=0.05,
            resolver=lambda h, p: (_ for _ in ()).throw(_socket.gaierror(-3, "Temporary failure in name resolution")),
            connector=lambda h, p, t: _DummyConn(),
        )
        self.assertFalse(ok_timeout)

        # 4. 源码防回归断言：quota_worker 与 rotator.run_daemon 均接入就绪守卫，warmup_worker 同步放宽至 45s
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        with open(os.path.join(repo_root, "hub", "server.py"), encoding="utf-8") as sf:
            server_src = sf.read()
        with open(os.path.join(repo_root, "core", "rotator.py"), encoding="utf-8") as rf:
            rotator_src = rf.read()
        self.assertIn("def wait_for_upstream_network_ready(", server_src)
        self.assertIn("net_ready = wait_for_upstream_network_ready(timeout_sec=30.0, poll_interval=1.0)", server_src)
        self.assertIn("ENGINE._initial_quota_sync_done.wait(timeout=45)", server_src)
        self.assertIn("wait_for_upstream_network_ready(timeout_sec=30.0, poll_interval=1.0)", rotator_src)
        self.assertIn("def refresh_expired_reset_accounts(", server_src)
        self.assertIn("CLI_OAUTH_TOKEN_PATH", server_src)

    def test_agy_cli_token_sync_and_expired_reset_fast_refresh(self):
        """验证 sync_local_credentials 同步 agy CLI 凭据与独立指纹，及到期窗口单点快刷机制"""
        fake_home = os.path.join(self.data_dir, "fake_home")
        cli_dir = os.path.join(fake_home, ".gemini", "antigravity-cli")
        os.makedirs(cli_dir, exist_ok=True)
        os.makedirs(os.path.join(fake_home, ".gemini", "antigravity"), exist_ok=True)

        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        orig_expanduser = os.path.expanduser

        def _fake_expand(p):
            if p.startswith("~/"):
                return os.path.join(fake_home, p[2:])
            return orig_expanduser(p)

        with patch("os.path.expanduser", side_effect=_fake_expand), \
             patch("core.switcher.OAUTH_CREDS_PATH", os.path.join(fake_home, ".gemini", "oauth_creds.json")), \
             patch("core.switcher.GOOGLE_ACCOUNTS_PATH", os.path.join(fake_home, ".gemini", "google_accounts.json")), \
             patch("core.switcher.INSTALLATION_ID_PATH", os.path.join(fake_home, ".gemini", "antigravity", "installation_id")):
            mgr.sync_local_credentials(
                "cli_user@example.com",
                "at_cli_demo",
                "rt_cli_demo",
                time.time() + 3600,
                installation_id="11111111-2222-3333-4444-555555555555",
            )

        cli_tok_file = os.path.join(cli_dir, "antigravity-oauth-token")
        cli_inst_file = os.path.join(cli_dir, "installation_id")
        self.assertTrue(os.path.isfile(cli_tok_file))
        with open(cli_tok_file, encoding="utf-8") as cf:
            cli_j = json.load(cf)
        self.assertEqual(cli_j["token"]["access_token"], "at_cli_demo")
        self.assertEqual(cli_j["token"]["refresh_token"], "rt_cli_demo")
        self.assertEqual(cli_j["id_token_email"], "cli_user@example.com")
        with open(cli_inst_file, encoding="utf-8") as inf:
            self.assertEqual(inf.read().strip(), "11111111-2222-3333-4444-555555555555")

        # 验证到期窗口单点快刷仅刷刚跨过重置点的账号
        now_ts = int(time.time())
        expired_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts - 20))
        future_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 7200))
        eng = hub_server.HubEngine()
        fake_data = {
            "active_email": "expired@example.com",
            "accounts": {
                "expired@example.com": {
                    "email": "expired@example.com",
                    "last_refreshed_ts": now_ts - 90,
                    "gemini": {"quota_5h": 0.0, "reset_time_5h": expired_iso},
                },
                "healthy@example.com": {
                    "email": "healthy@example.com",
                    "last_refreshed_ts": now_ts - 90,
                    "gemini": {"quota_5h": 0.8, "reset_time_5h": future_iso},
                },
            },
        }
        refreshed_emails = []
        with patch.object(eng, "load_accounts", return_value=fake_data), \
             patch.object(eng, "save_accounts") as mock_save, \
             patch.object(eng, "refresh_single_account_quota", side_effect=lambda em, acc: (refreshed_emails.append(em), True)[1]):
            cnt = eng.refresh_expired_reset_accounts()
        self.assertEqual(cnt, 1)
        self.assertEqual(refreshed_emails, ["expired@example.com"])
        mock_save.assert_called_once()

    def test_strict_idle_5h_only_warmup_and_zero_bg_polling_defaults(self):
        """验证预热仅触发停留在 5h 闲置满额态（5h 内已预热或已有消耗坚决跳过），且默认关闭后台定时用量探测并统一系统 UA"""
        import core.switcher as sw_mod
        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        now_ts = int(time.time())

        # 1. 过去 2 小时已预热过，哪怕 reset_time_5h 字段遗失或仍在 5h 窗口内，也绝不重复预热
        warmed_2h_ago = {"quota_5h": 1.0, "quota_weekly": 0.9, "warmup_ts": now_ts - 7200, "reset_time_5h": ""}
        self.assertTrue(mgr.is_bucket_counting_down(warmed_2h_ago, now_ts))

        # 2. 已有配额消耗 (85%) 且未过重置点，绝对无需预热
        partially_used = {
            "quota_5h": 0.85,
            "quota_weekly": 0.9,
            "reset_time_5h": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 12000)),
        }
        self.assertTrue(mgr.is_bucket_counting_down(partially_used, now_ts))

        # 3. 无消耗历史、停留在 5h 满额态（已过旧窗口且距上次预热超过 5h），才允许触发随机预热
        idle_at_5h = {
            "quota_5h": 1.0,
            "quota_weekly": 0.9,
            "warmup_ts": now_ts - 20000,
            "reset_time_5h": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts - 600)),
        }
        self.assertFalse(mgr.is_bucket_counting_down(idle_at_5h, now_ts))

        # 4. 默认关闭 background_usage_polling，且 User-Agent 动态对齐本机官方客户端 2.x 版本及宿主系统
        with patch.object(hub_server, "HUB_SETTINGS_PATH", os.path.join(self.data_dir, "missing_settings.json")):
            cfg = hub_server.get_hub_settings()
        self.assertFalse(cfg["background_usage_polling"])
        ua = sw_mod.get_client_platform_user_agent()
        expected_os = "darwin" if sys.platform == "darwin" else "linux"
        self.assertRegex(ua, r"^antigravity/2\.\d+\.\d+ ")
        self.assertIn(expected_os, ua)
        self.assertNotIn("vscode/1.X.X", ua)

        # 5. 若上游局部未返回 gemini-5h（缺省 Gemini 分组），refresh_single_account_quota 不得误清 5h 或降级 FREE_PRO
        fp_email = "freepro_partial@example.com"
        future_5h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 12000))
        fp_acc = {
            "id": "fp_partial_1",
            "email": fp_email,
            "tier": "FREE_PRO",
            "has_5h": True,
            "claude_version": "4.6",
            "claude_models": ["claude-opus-4-6-thinking", "claude-sonnet-4-6"],
            "access_token": "at_fp_p",
            "refresh_token": "rt_fp_p",
            "expiry_timestamp": int(time.time()) + 3600,
            "gemini": {"quota_5h": 0.85, "quota_weekly": 0.5, "reset_time_5h": future_5h},
            "claude": {"quota_5h": 0.9, "quota_weekly": 0.4, "reset_time_5h": future_5h},
            "_region_checked_ts": int(time.time()),
        }
        eng = hub_server.HubEngine()
        with patch.object(eng, "ensure_fresh_token", return_value=("at_fp_p", False)), \
             patch.object(eng, "fetch_live_quota", return_value=({"3p-5h": 0.99, "3p-weekly": 0.4}, {"3p-5h": future_5h}, None)):
            self.assertTrue(eng.refresh_single_account_quota(fp_email, fp_acc))
        self.assertTrue(fp_acc["has_5h"])
        self.assertEqual(fp_acc["tier"], "PRO")
        self.assertAlmostEqual(fp_acc["gemini"]["quota_5h"], 0.85)
        self.assertAlmostEqual(fp_acc["claude"]["quota_5h"], 0.99)

    def test_warmup_429_long_cooldown_no_180s_loop_and_skip_zero_5h(self):
        """遇 429 解析 Resets in 实施 >=3600s 长退避绝不 180s 死循环，且跳过 5h<=1% 已耗尽桶"""
        from core.switcher import parse_reset_duration_sec

        self.assertEqual(parse_reset_duration_sec("Resets in 72h41m2s."), 72 * 3600 + 41 * 60 + 2)
        self.assertEqual(parse_reset_duration_sec("Resets in 20h21m38s."), 20 * 3600 + 21 * 60 + 38)
        self.assertEqual(parse_reset_duration_sec("Resets in 45m10s."), 45 * 60 + 10)
        self.assertEqual(parse_reset_duration_sec("no reset info"), 0)

        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        em = "rate429@example.com"
        _write_json(
            accounts_path,
            {
                "active_email": em,
                "accounts": {
                    em: {
                        "email": em,
                        "tier": "PAID_PRO",
                        "has_5h": True,
                        "claude_version": "5.5",
                        "access_token": "at_429",
                        "refresh_token": "rt_429",
                        "expiry_timestamp": int(time.time()) + 3600,
                        "gemini": {"quota_5h": 0.0, "quota_weekly": 0.8, "reset_time_5h": ""},
                        "claude": {"quota_5h": 1.0, "quota_weekly": 0.8, "reset_time_5h": ""},
                    }
                },
            },
        )
        # 1. gemini 5h=0.0 必须物理跳过预热，仅待预热 claude
        hd = mgr.load_hub_accounts()
        pending = mgr._account_pending_warmup_buckets(dict(hd["accounts"][em], email=em), {}, int(time.time()), warmup_mode="dual")
        self.assertEqual(pending, ["claude"])

        # 2. 触发 claude 收到 429 (Resets in 20h0m0s) -> 必须写入 >= 72000s 长冷却，绝不回落 180s
        sched_path = mgr.warmup_schedule_file
        _write_json(sched_path, {em: {"email": em, "next_warmup_ts": int(time.time()) - 5, "status": "scheduled"}})
        err_429 = urllib.error.HTTPError(
            "https://daily-cloudcode-pa.googleapis.com/v1internal:generateContent",
            429,
            "Too Many Requests",
            {},
            BytesIO(b'{"error":{"code":429,"message":"Third-party quota reached. Resets in 20h0m0s."}}'),
        )
        now_before = int(time.time())
        with patch("urllib.request.urlopen", side_effect=err_429):
            trig = mgr.check_and_trigger_due_staggered_warmup(stagger_sec=60, warmup_mode="dual")
        self.assertEqual(trig, 0)
        sched_after = mgr.load_warmup_schedule()
        self.assertGreaterEqual(sched_after[em]["claude_cooldown_until"], now_before + 72000)
        self.assertGreaterEqual(sched_after[em]["next_warmup_ts"], now_before + 72000)
        self.assertEqual(sched_after[em]["status"], "rate_limited_cooldown")

    def test_v444_hdy_only_claude_disabled_sky_blue_tier(self):
        """v5.0.0 禁用 Claude 账号统一归类为 FREE + badge-free，不得标黄且禁 Claude 预热"""
        from hub.server import classify_account_tier, detect_account_has_neon, render_tier_badge_html
        from core.rotator import is_pro_account
        from core.switcher import AntigravityPhysicalManager

        hdy_acc = {
            "email": "hdyonly@example.com",
            "tier": "FREE_PRO",
            "has_5h": True,
            "claude_models": ["claude-opus-5-5-disabled", "claude-sonnet-5-5-disabled"],
            "claude_disabled": True,
            "hdy_only": True,
            "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            "claude": {"quota_5h": 0.99, "quota_weekly": 0.99},
        }
        self.assertEqual(classify_account_tier(hdy_acc)[:2], ("FREE", "FREE"))
        self.assertFalse(detect_account_has_neon(hdy_acc))
        self.assertFalse(is_pro_account(hdy_acc))

        badge_html = render_tier_badge_html("FREE", "FREE", has_neon=False, email="hdyonly@example.com")
        self.assertIn("badge-free", badge_html)
        self.assertNotIn("badge-ultra", badge_html)
        self.assertIn("FREE", badge_html)

        with tempfile.TemporaryDirectory() as td:
            mgr = AntigravityPhysicalManager(data_dir=td)
            pending = mgr._account_pending_warmup_buckets(hdy_acc, {}, int(time.time()), warmup_mode="dual")
            self.assertNotIn("claude", pending)

    def test_v444_fetch_available_models_quota_fallback(self):
        """v4.4.4 当 retrieveUserQuotaSummary 省略 Gemini 分组时，通过 fetchAvailableModels 回退更新恢复后真实额度"""
        from hub.server import HubEngine

        class _FakeResp:
            def __init__(self, payload: dict):
                self._raw = json.dumps(payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self._raw

        with tempfile.TemporaryDirectory() as td:
            with patch.object(HubEngine, "_ensure_storage", lambda self: None):
                eng = HubEngine()
            em = "restored@example.com"
            acc = {
                "id": "acc-restored",
                "email": em,
                "tier": "FREE_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "refresh_token": "rt-dummy",
                "gemini": {"quota_5h": 0.02, "quota_weekly": 0.03},
                "claude": {"quota_5h": 0.50, "quota_weekly": 0.50},
            }
            fake_models = {
                "models": {
                    "gemini-4-hydrogen-sonar": {
                        "quotaInfo": {"remainingFraction": 1.0, "resetTime": "2026-12-03T00:00:00Z"}
                    },
                    "gemini-2.5-pro": {
                        "quotaInfo": {"remainingFraction": 1.0, "resetTime": "2026-12-03T00:00:00Z"}
                    },
                    "claude-opus-5-5": {
                        "quotaInfo": {"remainingFraction": 0.99, "resetTime": "2026-12-03T00:00:00Z"}
                    },
                }
            }
            with patch("hub.server.HUB_DIR", td), \
                 patch.object(eng, "ensure_fresh_token", return_value=("at-valid", False)), \
                 patch.object(eng, "fetch_live_quota", return_value=({"3p-5h": 0.99, "3p-weekly": 0.99}, {"3p-5h": "2026-12-03T00:00:00Z"}, None)), \
                 patch.object(eng, "_sync_antigravity_tools_cache", lambda *a, **kw: None), \
                 patch("urllib.request.urlopen", return_value=_FakeResp(fake_models)):
                ok = eng.refresh_single_account_quota(em, acc, probe_meta=True)
            self.assertTrue(ok)
            self.assertAlmostEqual(acc["gemini"]["quota_5h"], 1.0)
            self.assertAlmostEqual(acc["gemini"]["quota_weekly"], 1.0)
            self.assertAlmostEqual(acc["claude"]["quota_5h"], 0.99)
            self.assertEqual(acc["claude_version"], "5.5")

    def test_v445_5h_fallback_never_clobbers_weekly_quota_or_reset(self):
        """v4.4.5 fetchAvailableModels 返回 5H 窗口 (<=6h) 时仅更新 quota_5h，严禁压低覆写 quota_weekly 或清空 reset_time_weekly"""
        from datetime import datetime, timedelta, timezone
        from hub.server import HubEngine

        class _FakeResp:
            def __init__(self, payload: dict):
                self._raw = json.dumps(payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self._raw

        now = datetime.now(timezone.utc)
        rst_5h = (now + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rst_wk = (now + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

        with tempfile.TemporaryDirectory() as td:
            with patch.object(HubEngine, "_ensure_storage", lambda self: None):
                eng = HubEngine()
            em = "demo_user_c@example.com"
            acc = {
                "id": "acc-d888",
                "email": em,
                "tier": "STUDENT_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "refresh_token": "rt-dummy",
                "gemini": {
                    "quota_5h": 0.12,
                    "quota_weekly": 0.495,
                    "reset_time_weekly": rst_wk,
                    "reset_time": rst_wk,
                },
                "gemini4": {
                    "quota_weekly": 0.495,
                    "reset_time_weekly": rst_wk,
                },
                "claude": {"quota_5h": 0.99, "quota_weekly": 0.99, "reset_time_weekly": rst_wk},
            }
            fake_models = {
                "models": {
                    "gemini-3-flash": {
                        "quotaInfo": {"remainingFraction": 0.017279267, "resetTime": rst_5h}
                    },
                    "gemini-4-hydrogen-sonar": {
                        "quotaInfo": {"remainingFraction": 0.017279267, "resetTime": rst_5h}
                    },
                    "claude-opus-5-5-high": {
                        "quotaInfo": {"remainingFraction": 1.0, "resetTime": rst_5h}
                    },
                }
            }
            with patch("hub.server.HUB_DIR", td), \
                 patch.object(eng, "ensure_fresh_token", return_value=("at-valid", False)), \
                 patch.object(eng, "fetch_live_quota", return_value=({"3p-5h": 0.999, "3p-weekly": 0.999}, {"3p-5h": rst_5h, "3p-weekly": rst_wk}, None)), \
                 patch.object(eng, "_sync_antigravity_tools_cache", lambda *a, **kw: None), \
                 patch("urllib.request.urlopen", return_value=_FakeResp(fake_models)):
                ok = eng.refresh_single_account_quota(em, acc, probe_meta=True)
            self.assertTrue(ok)
            self.assertAlmostEqual(acc["gemini"]["quota_5h"], 0.017279267, places=6)
            self.assertEqual(acc["gemini"]["reset_time_5h"], rst_5h)
            self.assertAlmostEqual(acc["gemini"]["quota_weekly"], 0.495, places=4)
            self.assertEqual(acc["gemini"]["reset_time_weekly"], rst_wk)
            self.assertEqual(acc["gemini"]["reset_time"], rst_wk)
            self.assertAlmostEqual(acc["gemini4"]["quota_weekly"], 0.495, places=4)
            self.assertEqual(acc["gemini4"]["reset_time_weekly"], rst_wk)

    def test_v445_ls_sync_omitted_gemini_group_and_disabled_claude_filter(self):
        """v4.4.5 LS 同步：省略 Gemini 分组时从 GetUserStatus 更新 5H 且不擦除 has_5h，并过滤 *-disabled 且识别 hydrogen"""
        from datetime import datetime, timedelta, timezone
        from hub.server import HubEngine

        class _FakeResp:
            def __init__(self, payload: dict):
                self._raw = json.dumps(payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self._raw

        now = datetime.now(timezone.utc)
        rst_5h = (now + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rst_wk = (now + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

        with patch.object(HubEngine, "_ensure_storage", lambda self: None):
            eng = HubEngine()

        # Case A: PRO 账号被官方省略 Gemini Models 分组
        em_pro = "pro7@example.com"
        hub_pro = {
            "active_email": em_pro,
            "accounts": {
                em_pro: {
                    "email": em_pro,
                    "tier": "STUDENT_PRO",
                    "has_5h": True,
                    "gemini": {"quota_5h": 0.60, "quota_weekly": 0.495, "reset_time_weekly": rst_wk, "reset_time": rst_wk},
                    "gemini4": {"quota_weekly": 0.495, "reset_time_weekly": rst_wk},
                    "claude": {"quota_5h": 0.99, "quota_weekly": 0.99, "reset_time_weekly": rst_wk},
                }
            },
        }
        us_pro = {
            "userStatus": {
                "email": em_pro,
                "cascadeModelConfigData": {
                    "clientModelConfigs": [
                        {"modelId": "gemini-3-flash", "label": "Gemini 3 Flash", "quotaInfo": {"remainingFraction": 0.017, "resetTime": rst_5h}},
                        {"modelId": "gemini-4-hydrogen-sonar", "label": "Gemini 4 Hydrogen", "quotaInfo": {"remainingFraction": 0.017, "resetTime": rst_5h}},
                        {"modelId": "claude-opus-5-5-high", "label": "Claude Opus 5.5", "quotaInfo": {"remainingFraction": 0.99, "resetTime": rst_5h}},
                    ]
                },
            }
        }
        qs_pro = {
            "response": {
                "groups": [
                    {
                        "displayName": "Claude and GPT models",
                        "buckets": [
                            {"bucketId": "3p-weekly", "remainingFraction": 0.99, "resetTime": rst_wk},
                            {"bucketId": "3p-5h", "remainingFraction": 0.99, "resetTime": rst_5h},
                        ],
                    }
                ]
            }
        }
        with patch("glob.glob", return_value=["/fake/daemon/hub.json"]), \
             patch("builtins.open", unittest.mock.mock_open(read_data=json.dumps({"pid": 123, "httpPort": 33563, "csrfToken": "tok"}))), \
             patch("os.kill"), \
             patch("urllib.request.urlopen", side_effect=[_FakeResp(us_pro), _FakeResp(qs_pro), _FakeResp(us_pro)]):
            updated = eng.sync_from_local_language_server(hub_pro)
        self.assertTrue(updated)
        acc_p = hub_pro["accounts"][em_pro]
        self.assertTrue(acc_p["has_5h"])
        self.assertAlmostEqual(acc_p["gemini"]["quota_5h"], 0.017, places=4)
        self.assertAlmostEqual(acc_p["gemini"]["quota_weekly"], 0.495, places=4)
        self.assertEqual(acc_p["gemini"]["reset_time_weekly"], rst_wk)
        self.assertAlmostEqual(acc_p["gemini4"]["quota_weekly"], 0.495, places=4)
        self.assertEqual(acc_p["gemini4"]["reset_time_weekly"], rst_wk)

        # Case B: 仅 HDY 账号 (claude-*-5-5-disabled) 不得把 disabled 模型放进 claude_models
        em_hdy = "demo_pro_a@example.com"
        hub_hdy = {
            "active_email": em_hdy,
            "accounts": {
                em_hdy: {
                    "email": em_hdy,
                    "tier": "FREE_PRO",
                    "has_5h": True,
                    "gemini": {"quota_5h": 0.80, "quota_weekly": 0.90, "reset_time_weekly": rst_wk},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
                }
            },
        }
        us_hdy = {
            "userStatus": {
                "email": em_hdy,
                "cascadeModelConfigData": {
                    "clientModelConfigs": [
                        {"modelId": "gemini-4-hydrogen-high", "label": "Gemini 4 Hydrogen (High)", "quotaInfo": {"remainingFraction": 0.45, "resetTime": rst_5h}},
                        {"modelId": "claude-opus-5-5-disabled", "label": "Claude Opus 5.5", "quotaInfo": {}},
                        {"modelId": "claude-sonnet-5-5-disabled", "label": "Claude Sonnet 5.5", "quotaInfo": {}},
                    ]
                },
            }
        }
        qs_hdy = {
            "response": {
                "groups": [
                    {
                        "displayName": "Gemini Models",
                        "buckets": [
                            {"bucketId": "gemini-weekly", "remainingFraction": 0.83, "resetTime": rst_wk},
                            {"bucketId": "gemini-5h", "remainingFraction": 0.50, "resetTime": rst_5h},
                        ],
                    }
                ]
            }
        }
        with patch("glob.glob", return_value=["/fake/daemon/hub.json"]), \
             patch("builtins.open", unittest.mock.mock_open(read_data=json.dumps({"pid": 123, "httpPort": 33563, "csrfToken": "tok"}))), \
             patch("os.kill"), \
             patch("urllib.request.urlopen", side_effect=[_FakeResp(us_hdy), _FakeResp(qs_hdy), _FakeResp(us_hdy)]):
            updated_hdy = eng.sync_from_local_language_server(hub_hdy)
        self.assertTrue(updated_hdy)
        acc_h = hub_hdy["accounts"][em_hdy]
        self.assertEqual(acc_h["claude_models"], [])
        self.assertEqual(acc_h["claude_version"], "hdy")
        self.assertTrue(acc_h["claude_disabled"])
        self.assertTrue(acc_h["hdy_only"])
        self.assertFalse(acc_h["has_neon"])
        self.assertEqual(acc_h["tier"], "FREE")
        self.assertEqual(acc_h["tier_display"], "FREE")

    def test_v445_fetch_live_quota_403_subscription_required_fallback(self):
        """v4.4.5 当空/自定义 project 返回 403 SUBSCRIPTION_REQUIRED 时，自动回退携带 aicode-consumers 并成功解析"""
        import urllib.error
        from io import BytesIO
        from hub.server import HubEngine

        class _OkResp:
            def __init__(self, payload: dict):
                self._raw = json.dumps(payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return self._raw

        with patch.object(HubEngine, "_ensure_storage", lambda self: None):
            eng = HubEngine()

        seen_bodies = []

        def fake_urlopen(req, timeout=10, context=None):
            body = json.loads(req.data.decode("utf-8"))
            seen_bodies.append(body)
            if not body.get("project"):
                err_payload = b'{"error":{"code":403,"message":"SUBSCRIPTION_REQUIRED","details":[{"reason":"SUBSCRIPTION_REQUIRED"}]}}'
                raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, BytesIO(err_payload))
            return _OkResp({
                "groups": [
                    {
                        "displayName": "Gemini Models",
                        "buckets": [{"bucketId": "gemini-weekly", "remainingFraction": 0.99}],
                    }
                ]
            })

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            quotas, resets, val_url = eng.fetch_live_quota("at_free", project="")
        self.assertIsNone(val_url)
        self.assertAlmostEqual(quotas["gemini-weekly"], 0.99)
        self.assertEqual(len(seen_bodies), 2)
        self.assertEqual(seen_bodies[0], {})
        self.assertEqual(seen_bodies[1], {"project": "aicode-consumers"})

    def test_v450_minimal_fallback_invariants(self):
        """v4.5.0 极简诚实回退：5H 只写 5H（绝不压低或虚抬周额度、绝不伪造周重置时间），FREE 不写 5H，仅周过期才归 1.0"""
        from datetime import datetime, timedelta, timezone
        from core.switcher import AntigravityPhysicalManager
        from hub.server import HubEngine

        mgr = AntigravityPhysicalManager()
        self.assertEqual(mgr._pick_bucket_warmup_models({"tier": "PAID_PRO"}, "gemini"), ["gemini-4-hydrogen-sonar"])

        now_ts = int(time.time())
        unverified_bkt = {"quota_5h": 1.0, "reset_time_5h": "", "warmup_active": False, "warmup_ts": now_ts - 300}
        self.assertFalse(mgr.is_bucket_counting_down(unverified_bkt, now_ts, last_warmup_ts=now_ts - 300))

        with patch.object(HubEngine, "_ensure_storage", lambda self: None):
            eng = HubEngine()

        now = datetime.now(timezone.utc)
        rst_5h = (now + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rst_5h_locked = (now + timedelta(seconds=17990)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rst_5h_just_past = (now - timedelta(seconds=60)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rst_wk_future = (now + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rst_wk_past = (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")

        # 1. FREE 账号周重置仅剩 2 小时时绝不写 quota_5h
        acc_free = {"has_5h": False, "gemini": {"quota_5h": None, "quota_weekly": 0.80, "reset_time_weekly": rst_5h}}
        eng._apply_gemini_model_fallback("free@example.com", acc_free, 0.75, rst_5h, has_5h_bucket=False)
        self.assertIsNone(acc_free["gemini"]["quota_5h"])
        self.assertAlmostEqual(acc_free["gemini"]["quota_weekly"], 0.75)

        # 2. PRO 账号 5H 刚过期 60s 不误压低周额度
        acc_skew = {"has_5h": True, "gemini": {"quota_5h": 0.02, "quota_weekly": 0.65, "reset_time_weekly": rst_wk_future, "reset_time": rst_wk_future}}
        eng._apply_gemini_model_fallback("pro@example.com", acc_skew, 0.02, rst_5h_just_past, has_5h_bucket=True)
        self.assertAlmostEqual(acc_skew["gemini"]["quota_weekly"], 0.65)
        self.assertEqual(acc_skew["gemini"]["reset_time_weekly"], rst_wk_future)

        # 3. 1-token 扣减到 0.99993336 立即锁定 5H，且无周锚点时按物理规律同步推导周重置 (r5 + 6d 19h)
        acc_warm = {"has_5h": True, "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": "", "reset_time_weekly": ""}}
        eng._apply_gemini_model_fallback("warm@example.com", acc_warm, 0.99993336, rst_5h_locked, has_5h_bucket=True)
        self.assertEqual(acc_warm["gemini"]["reset_time_5h"], rst_5h_locked)
        self.assertTrue(acc_warm["gemini"]["warmup_active"])
        expected_wk_from_warm = (
            datetime.fromisoformat(rst_5h_locked.replace("Z", "+00:00")) + timedelta(seconds=586800)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(acc_warm["gemini"]["reset_time_weekly"], expected_wk_from_warm)

        # 4. 周中 49.5% 在 5H 回满 1.0 时绝不被虚抬回 100%，且保留已有未来周锚点；周重置真实过期后才归 1.0 并按活跃 5H 重锚
        acc_mid = {"has_5h": True, "gemini": {"quota_5h": 0.02, "quota_weekly": 0.495, "reset_time_weekly": rst_wk_future, "reset_time": rst_wk_future}}
        eng._apply_gemini_model_fallback("mid@example.com", acc_mid, 1.0, rst_5h, has_5h_bucket=True)
        self.assertAlmostEqual(acc_mid["gemini"]["quota_5h"], 1.0)
        self.assertAlmostEqual(acc_mid["gemini"]["quota_weekly"], 0.495, places=4)
        self.assertEqual(acc_mid["gemini"]["reset_time_weekly"], rst_wk_future)

        acc_exp = {"has_5h": True, "gemini": {"quota_5h": 0.02, "quota_weekly": 0.495, "reset_time_weekly": rst_wk_past, "reset_time": rst_wk_past}}
        eng._apply_gemini_model_fallback("exp@example.com", acc_exp, 1.0, rst_5h, has_5h_bucket=True)
        self.assertAlmostEqual(acc_exp["gemini"]["quota_weekly"], 1.0)
        expected_wk_from_exp = (
            datetime.fromisoformat(rst_5h.replace("Z", "+00:00")) + timedelta(seconds=586800)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(acc_exp["gemini"]["reset_time_weekly"], expected_wk_from_exp)

        # 5. 5H=0% 但 reset_time_5h 已过期 -> 必须放行预热；未过期 -> 继续跳过
        acc_5h_expired = {"tier": "PAID_PRO", "has_5h": True, "gemini": {"quota_5h": 0.0, "quota_weekly": 0.75, "reset_time_5h": rst_5h_just_past}}
        acc_5h_future = {"tier": "PAID_PRO", "has_5h": True, "gemini": {"quota_5h": 0.0, "quota_weekly": 0.75, "reset_time_5h": rst_5h}}
        self.assertEqual(mgr._account_pending_warmup_buckets(acc_5h_expired, {}, now_ts, warmup_mode="gemini_only"), ["gemini"])
        self.assertEqual(mgr._account_pending_warmup_buckets(acc_5h_future, {}, now_ts, warmup_mode="gemini_only"), [])

    def test_fetch_live_quota_aicode_fallback_when_gemini_group_omitted(self):
        """验证 daily-cloudcode-pa 省略 Gemini 分组时自动回退 aicode remote:getUserQuotaSummary 补全真实周/5H 桶"""
        eng = HubEngine()
        calls = []

        def fake_urlopen(req, timeout=10, context=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            calls.append(url)
            if "retrieveUserQuotaSummary" in url:
                return _FakeHTTPResp(200, {
                    "groups": [{
                        "displayName": "Claude and GPT models",
                        "buckets": [
                            {"bucketId": "3p-weekly", "remainingFraction": 0.99, "resetTime": "2026-12-08T11:05:30Z"},
                            {"bucketId": "3p-5h", "remainingFraction": 0.99, "resetTime": "2026-12-02T13:03:37Z"},
                        ],
                    }]
                })
            if "remote:getUserQuotaSummary" in url:
                return _FakeHTTPResp(200, {
                    "summary": {
                        "response": {
                            "groups": [{
                                "displayName": "Gemini Models",
                                "buckets": [
                                    {"bucketId": "gemini-weekly", "remainingFraction": 0.5079, "resetTime": "2026-12-08T10:10:24Z"},
                                    {"bucketId": "gemini-5h", "remainingFraction": 0.9999, "resetTime": "2026-12-02T14:42:26Z"},
                                ],
                            }]
                        }
                    }
                })
            raise AssertionError(f"Unexpected URL: {url}")

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            quotas, resets, val_url = eng.fetch_live_quota("at_test")

        self.assertIsNone(val_url)
        self.assertEqual(len(calls), 2)
        self.assertAlmostEqual(quotas["gemini-weekly"], 0.5079, places=4)
        self.assertEqual(resets["gemini-weekly"], "2026-12-08T10:10:24Z")
        self.assertAlmostEqual(quotas["gemini-5h"], 0.9999, places=4)
        self.assertEqual(resets["gemini-5h"], "2026-12-02T14:42:26Z")
        self.assertAlmostEqual(quotas["3p-weekly"], 0.99, places=4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
