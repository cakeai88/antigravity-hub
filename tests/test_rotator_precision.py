#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_rotator_precision.py — v3.0.7 零阈值用尽切换与 1% 低周额度隔离回归测试
========================================================================
覆盖核心契约：
1. 保底告急阈值下限为 0%：设为 0.0 时，0.4% / 0.7% (1%) 绝不提前切走，仅在 <= 0.0001 时切换；
2. 人工保护锁仅在真正耗尽 (<= 0.0001) 或 validation_blocked 时破锁，不在 1%~2% 提前踢号，同时覆盖 check_wk 归零；
3. 1% 周额度账号 (0.005 <= quota_weekly < 0.015) 在 highest-quota / round-robin / least-used / sticky 四种策略
   与 TopG (switch_top_gemini_account) 下均被严格隔离，绝不因 5h=100% 或轮排相邻位抢占自动选择；
4. 0% (<0.005) 残余账号永不被 pick_best_standby_account 自动选中；
5. 全池无 >=2% 健康账号时，仅 1% 残丝池进入最终兜底；
6. 兼容 priority=null / token=null 等真实生产 JSON 字段，不触发 TypeError / AttributeError；
7. rot_mode='off' 冻结轮换；rot_mode='claude' 按 Claude 桶与 claude_threshold 判定。
"""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import hub.server as hub_server
from core.rotator import AntigravityQuotaRotator
from hub.server import HubEngine, get_hub_settings


def _write_json(path: str, payload: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


class TestRotatorPrecision(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_dir = self.tmpdir.name
        os.makedirs(os.path.join(self.data_dir, "data"), exist_ok=True)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_zero_threshold_keeps_residual_until_exhausted(self):
        """周额度必须彻底用尽 (<= 0.0001) 才允许因周耗尽切号或破锁；0% 阈值下 0.9%/1.2% 绝不提前切走"""
        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "gemini", "enabled": True, "policy": "gemini_first"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {
                "rotation_strategy": "highest-quota",
                "gemini_threshold": 0.0,
                "claude_threshold": 0.0,
            },
        )
        accounts = {
            "active@test.com": {
                "email": "active@test.com",
                "refresh_token": "rt_active",
                "gemini": {"quota_5h": 0.012, "quota_weekly": 0.012},
                "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
                "priority": None,
                "token": None,
            },
            "standby@test.com": {
                "email": "standby@test.com",
                "refresh_token": "rt_standby",
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.50},
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.50},
                "priority": None,
                "token": None,
            },
        }
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(accounts_path, {"active_email": "active@test.com", "accounts": accounts})

        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        rotator.switcher.ensure_fresh_token = MagicMock(return_value=(None, False))
        rotator.switcher.switch_account = MagicMock(return_value=(True, "ok"))

        # Case 1: 5H=1.2% 且周=1.2% (0% 阈值) -> 不提前切走，继续烧穿
        self.assertFalse(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_not_called()

        # Case 2: 周=0.9% (5H=100%) + 有未过期人工锁 -> 周额度尚未归零，绝不提前切走
        _write_json(
            os.path.join(self.data_dir, "manual_override_lock.json"),
            {"manual_account": "active@test.com", "locked_until": int(time.time()) + 600},
        )
        accounts["active@test.com"]["gemini"] = {"quota_5h": 1.0, "quota_weekly": 0.009}
        _write_json(accounts_path, {"active_email": "active@test.com", "accounts": accounts})
        self.assertFalse(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_not_called()

        # Case 3: 周额度真正归零 (<= 0.0001) -> 立刻破锁切换至 standby
        accounts["active@test.com"]["gemini"] = {"quota_5h": 1.0, "quota_weekly": 0.0001}
        _write_json(accounts_path, {"active_email": "active@test.com", "accounts": accounts})
        self.assertTrue(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_called_once_with(
            "standby@test.com", force_hot_switch=True, inject_recovery=True
        )

        # Case 4: 5H 真正归零 (0.0) 且周仍有额度 -> 正常切换避免卡死 5 小时
        rotator.switcher.switch_account.reset_mock()
        rotator.exhausted_cooldown_map.clear()
        accounts["active@test.com"]["gemini"] = {"quota_5h": 0.0, "quota_weekly": 0.30}
        _write_json(accounts_path, {"active_email": "active@test.com", "accounts": accounts})
        self.assertTrue(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_called_once_with(
            "standby@test.com", force_hot_switch=True, inject_recovery=True
        )

    def test_manual_lock_blocks_soft_threshold_but_yields_on_weekly_exhaustion(self):
        """人工锁对同一活跃账号有效：软阈值 (5% 下剩 2.5%) 暂缓切号；周额度真归零 (Gemini 5h=1.0, w=0.0) 立即破锁"""
        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "gemini", "enabled": True, "policy": "gemini_first"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {
                "rotation_strategy": "highest-quota",
                "gemini_threshold": 0.05,
                "claude_threshold": 0.0,
            },
        )
        _write_json(
            os.path.join(self.data_dir, "manual_override_lock.json"),
            {"manual_account": "g1@test.com", "locked_until": int(time.time()) + 600},
        )
        accounts = {
            "g1@test.com": {
                "email": "g1@test.com",
                "refresh_token": "rt1",
                "tier": "PAID_PRO",
                "has_5h": True,
                "gemini": {"quota_5h": 0.025, "quota_weekly": 0.20},
                "claude": {"quota_5h": 0.0, "quota_weekly": 0.0},
            },
            "g2@test.com": {
                "email": "g2@test.com",
                "refresh_token": "rt2",
                "tier": "PAID_PRO",
                "has_5h": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.80},
                "claude": {"quota_5h": 0.0, "quota_weekly": 0.0},
            },
        }
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(accounts_path, {"active_email": "g1@test.com", "accounts": accounts})

        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        rotator.switcher.ensure_fresh_token = MagicMock(return_value=(None, False))
        rotator.switcher.switch_account = MagicMock(return_value=(True, "ok"))

        # Gemini 5h=2.5% < 5% 阈值，但尚未彻底耗尽且处于人工锁保护期内 -> 暂缓切号 (Claude 0% 不影响 Gemini 轮转)
        self.assertFalse(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_not_called()

        # Gemini 原始 JSON 5h=1.0 但周额度=0.0 -> 周耗尽短路强制破锁切换
        accounts["g1@test.com"]["gemini"] = {"quota_5h": 1.0, "quota_weekly": 0.0}
        _write_json(accounts_path, {"active_email": "g1@test.com", "accounts": accounts})
        self.assertTrue(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_called_once_with(
            "g2@test.com", force_hot_switch=True, inject_recovery=True
        )

    def test_paid_pro_only_mode_and_legacy_claude_fallback_and_free_null_5h(self):
        """paid_pro 模式严格只选 PAID_PRO 账号；历史 claude 模式回退至 gemini；FREE (quota_5h=None) 在全局模式正常参与轮转与 TopG"""
        accounts = {
            "paid_active@test.com": {
                "email": "paid_active@test.com",
                "refresh_token": "rt0",
                "tier": "PAID_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "gemini": {"quota_5h": 0.0, "quota_weekly": 0.20},
            },
            "free_pro_full@test.com": {
                "email": "free_pro_full@test.com",
                "refresh_token": "rt1",
                "tier": "FREE_PRO",
                "has_5h": True,
                "claude_version": "4.6",
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
            "free_full@test.com": {
                "email": "free_full@test.com",
                "refresh_token": "rt2",
                "tier": "FREE",
                "has_5h": False,
                "claude_version": "4.6",
                "gemini": {"quota_5h": None, "quota_weekly": 1.0},
            },
            "paid_standby@test.com": {
                "email": "paid_standby@test.com",
                "refresh_token": "rt3",
                "tier": "PAID_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "gemini": {"quota_5h": 0.60, "quota_weekly": 0.50},
            },
        }
        rotator = AntigravityQuotaRotator(depletion_threshold=0.0, data_dir=self.data_dir)

        # 1. paid_pro 模式：尽管 free_pro_full 和 free_full 都是 100%，仍严格只切往 paid_standby
        self.assertEqual(
            rotator.pick_best_standby_account(accounts, "paid_active@test.com", rot_mode="paid_pro"),
            "paid_standby@test.com",
        )

        # 2. paid_pro 模式下若无其他可用 PAID_PRO 账号，返回 None，绝不降级切到免费 PRO / FREE
        no_other_paid = {k: v for k, v in accounts.items() if k != "paid_standby@test.com"}
        self.assertIsNone(
            rotator.pick_best_standby_account(no_other_paid, "paid_active@test.com", rot_mode="paid_pro")
        )

        # 3. 全局 gemini 模式：FREE (quota_5h=None, weekly=1.0) 正常参与选号
        free_only_standby = {
            "paid_active@test.com": accounts["paid_active@test.com"],
            "free_full@test.com": accounts["free_full@test.com"],
        }
        self.assertEqual(
            rotator.pick_best_standby_account(free_only_standby, "paid_active@test.com", rot_mode="gemini"),
            "free_full@test.com",
        )

        # 4. 历史残留 mode="claude" 自动降级为 "gemini"
        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "claude", "enabled": True, "policy": "claude_first"},
        )
        rot_mode, _, _ = rotator._load_runtime_settings()
        self.assertEqual(rot_mode, "gemini")

        # 5. v4.2.0 起已彻底移除 TopG 功能
        self.assertFalse(hasattr(HubEngine, "switch_top_gemini_account"))

    def test_paid_pro_without_opus55_excluded_and_rendered_blue(self):
        """明确仅 Claude 4.6（无 Opus 5.5）的 PAID_PRO 账号必须排除出 paid_pro 轮转池并渲染为青蓝 PRO 徽标"""
        from hub.server import detect_account_has_neon, render_tier_badge_html

        accounts = {
            "paid_46_only@test.com": {
                "email": "paid_46_only@test.com",
                "refresh_token": "rt0",
                "tier": "PAID_PRO",
                "has_5h": True,
                "has_neon": True,  # 即使旧缓存残留 has_neon=True，实测 4.6 也必须强制判定无 Opus 5.5
                "claude_version": "4.6",
                "claude_models": ["claude-sonnet-4-6", "claude-opus-4-6-thinking"],
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
            "paid_55_gold@test.com": {
                "email": "paid_55_gold@test.com",
                "refresh_token": "rt1",
                "tier": "PAID_PRO",
                "has_5h": True,
                "has_neon": True,
                "claude_version": "5.5",
                "claude_models": ["claude-opus-5-5-high", "claude-sonnet-5-5-high"],
                "gemini": {"quota_5h": 0.80, "quota_weekly": 0.90},
            },
            "paid_55_depleted@test.com": {
                "email": "paid_55_depleted@test.com",
                "refresh_token": "rt2",
                "tier": "PAID_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "claude_models": ["claude-opus-5-5-high"],
                "gemini": {"quota_5h": 0.0, "quota_weekly": 0.50},
            },
        }
        rotator = AntigravityQuotaRotator(depletion_threshold=0.0, data_dir=self.data_dir)
        # 1. paid_pro 选号绝不选仅 4.6 的 paid_46_only，即便它 100% 满额
        self.assertEqual(
            rotator.pick_best_standby_account(accounts, "paid_55_depleted@test.com", rot_mode="paid_pro"),
            "paid_55_gold@test.com",
        )
        # 2. detect_account_has_neon 与蓝色徽标渲染校验
        self.assertFalse(detect_account_has_neon(accounts["paid_46_only@test.com"]))
        badge_46 = render_tier_badge_html("PAID_PRO", "付费 PRO", has_neon=False, email="paid_46_only@test.com")
        self.assertIn("#E0F2FE", badge_46)
        self.assertNotIn("#FEF3C7", badge_46)
        self.assertTrue(detect_account_has_neon(accounts["paid_55_gold@test.com"]))
        badge_55 = render_tier_badge_html("PAID_PRO", "付费 PRO", has_neon=True, email="paid_55_gold@test.com")
        self.assertIn("#FEF3C7", badge_55)

    def test_one_percent_weekly_accounts_swept_cleanly_and_zero_skipped(self):
        """1% 至 2% 残余周额度且 5H>=15% 优先清零收口（不堆积 1% 或 2% 残号）；低 5H 残丝不抢占，0% 账号永久屏蔽"""
        accounts = {
            "active@test.com": {
                "email": "active@test.com",
                "refresh_token": "rt0",
                "priority": None,
                "gemini": {"quota_5h": 0.0, "quota_weekly": 0.0},
            },
            # 1% 至 2% 残余且 5H 充沛，应优先被选中并烧至 0%
            "scrap_1_2@test.com": {
                "email": "scrap_1_2@test.com",
                "refresh_token": "rt1",
                "priority": None,
                "last_used_time": 100,
                "gemini": {"quota_5h": 0.88, "quota_weekly": 0.012},
            },
            "scrap_1_8@test.com": {
                "email": "scrap_1_8@test.com",
                "refresh_token": "rt1b",
                "priority": None,
                "last_used_time": 200,
                "gemini": {"quota_5h": 0.87, "quota_weekly": 0.018},
            },
            # 1.2% 周额度但 5H 也只剩 2% (<15%)：避免切换即卡 5H，排在健康池后面
            "low_5h_scrap@test.com": {
                "email": "low_5h_scrap@test.com",
                "refresh_token": "rt1c",
                "priority": None,
                "last_used_time": 40,
                "gemini": {"quota_5h": 0.02, "quota_weekly": 0.012},
            },
            # 周额度 0.9% (<1%，agy 显示 0%，用尽状态) 不应被选作新目标
            "zeropct@test.com": {
                "email": "zeropct@test.com",
                "refresh_token": "rt2",
                "priority": None,
                "last_used_time": 50,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.009},
            },
            # 健康主力账号
            "healthy_a@test.com": {
                "email": "healthy_a@test.com",
                "refresh_token": "rt3",
                "priority": None,
                "last_used_time": 500,
                "gemini": {"quota_5h": 0.87, "quota_weekly": 0.45},
            },
            "healthy_top@test.com": {
                "email": "healthy_top@test.com",
                "refresh_token": "rt4",
                "priority": None,
                "last_used_time": 900,
                "gemini": {"quota_5h": 0.98, "quota_weekly": 0.90},
            },
            "blocked_fake@test.com": {
                "email": "blocked_fake@test.com",
                "refresh_token": "rt5",
                "validation_blocked": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
            "notoken_fake@test.com": {
                "email": "notoken_fake@test.com",
                "refresh_token": "",
                "token": None,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
        }
        order = [
            "healthy_top@test.com",
            "active@test.com",
            "scrap_1_2@test.com",
            "zeropct@test.com",
            "blocked_fake@test.com",
            "notoken_fake@test.com",
            "healthy_a@test.com",
        ]

        rotator = AntigravityQuotaRotator(depletion_threshold=0.0, data_dir=self.data_dir)

        # 1. 有 >=15% 5H 的 1% 至 2% 残余号时，优先清掉最小的 1.2% 残余号
        self.assertEqual(
            rotator.pick_best_standby_account(accounts, "active@test.com", strategy="highest-quota", accounts_order=order),
            "scrap_1_2@test.com",
        )

        # 2. 残余号清零并排除低 5H 残余后，四大策略严格在健康主力池内按策略选号（绝不被 low_5h_scrap/zeropct 抢占）
        no_healthy_scraps = {
            k: v for k, v in accounts.items()
            if k not in ("scrap_1_2@test.com", "scrap_1_8@test.com")
        }
        self.assertEqual(
            rotator.pick_best_standby_account(no_healthy_scraps, "active@test.com", strategy="highest-quota", accounts_order=order),
            "healthy_top@test.com",
        )
        self.assertEqual(
            rotator.pick_best_standby_account(no_healthy_scraps, "active@test.com", strategy="round-robin", accounts_order=order),
            "healthy_a@test.com",
        )
        self.assertEqual(
            rotator.pick_best_standby_account(no_healthy_scraps, "active@test.com", strategy="least-used", accounts_order=order),
            "healthy_a@test.com",
        )
        self.assertEqual(
            rotator.pick_best_standby_account(no_healthy_scraps, "active@test.com", strategy="sticky", accounts_order=order),
            "healthy_top@test.com",
        )

        # 3. 仅剩低 5H 1% 账号与 0% 账号时：兜底选中 low_5h_scrap，绝不选 zeropct
        residual_only = {k: v for k, v in accounts.items() if k in ("active@test.com", "low_5h_scrap@test.com", "zeropct@test.com")}
        self.assertEqual(
            rotator.pick_best_standby_account(residual_only, "active@test.com", strategy="highest-quota"),
            "low_5h_scrap@test.com",
        )
        zero_only = {k: v for k, v in accounts.items() if k in ("active@test.com", "zeropct@test.com")}
        self.assertIsNone(
            rotator.pick_best_standby_account(zero_only, "active@test.com", strategy="highest-quota")
        )

    def test_off_mode_freezes_watchdog_and_hub_settings_defaults_zero(self):
        """off 模式彻底冻结自动轮换；get_hub_settings 缺失文件时默认双阈值均为 0.0"""
        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "off", "enabled": False},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "accounts_hub.json"),
            {
                "active_email": "dead@test.com",
                "accounts": {
                    "dead@test.com": {"gemini": {"quota_5h": 0.0, "quota_weekly": 0.0}},
                    "ok@test.com": {"gemini": {"quota_5h": 1.0, "quota_weekly": 1.0}},
                },
            },
        )
        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        rotator.switcher.switch_account = MagicMock(return_value=(True, "ok"))
        self.assertFalse(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_not_called()

        missing_cfg_path = os.path.join(self.data_dir, "nonexistent_hub_settings.json")
        with patch.object(hub_server, "HUB_SETTINGS_PATH", missing_cfg_path):
            defaults = get_hub_settings()
        self.assertEqual(defaults["gemini_threshold"], 0.0)
        self.assertEqual(defaults["claude_threshold"], 0.0)
        self.assertEqual(defaults["rotation_strategy"], "highest-quota")

    def test_free_only_mode_excludes_gold_pro_and_evicts_gold_active(self):
        """free_only 模式严格仅在非黄金免费/普通免费 PRO 账号间轮转，且当活跃账号为黄金 PRO 时主动切回免费池"""
        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "free_only", "enabled": True, "policy": "free_only"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {"rotation_strategy": "highest-quota", "gemini_threshold": 0.0, "claude_threshold": 0.0},
        )
        accounts = {
            "gold_paid@test.com": {
                "email": "gold_paid@test.com",
                "refresh_token": "rt_g1",
                "tier": "PAID_PRO",
                "has_neon": True,
                "has_5h": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
            "gold_free_18m@test.com": {
                "email": "gold_free_18m@test.com",
                "refresh_token": "rt_g2",
                "tier": "FREE_PRO",
                "has_neon": True,
                "has_5h": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
            "blue_free_pro@test.com": {
                "email": "blue_free_pro@test.com",
                "refresh_token": "rt_f1",
                "tier": "FREE_PRO",
                "has_neon": False,
                "has_5h": True,
                "claude_version": "4.6",
                "gemini": {"quota_5h": 0.80, "quota_weekly": 0.90},
            },
            "plain_free@test.com": {
                "email": "plain_free@test.com",
                "refresh_token": "rt_f2",
                "tier": "FREE",
                "has_neon": False,
                "has_5h": False,
                "gemini": {"quota_5h": None, "quota_weekly": 1.0},
            },
        }
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(accounts_path, {"active_email": "gold_paid@test.com", "accounts": accounts})

        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        rot_mode, _, _ = rotator._load_runtime_settings()
        self.assertEqual(rot_mode, "free_only")

        # 1. 选号绝不选任何 has_neon=True 的黄金 PRO（包括 18 个月免费黄金 PRO）
        picked = rotator.pick_best_standby_account(accounts, "blue_free_pro@test.com", rot_mode="free_only")
        self.assertEqual(picked, "plain_free@test.com")
        only_gold = {
            "blue_free_pro@test.com": accounts["blue_free_pro@test.com"],
            "gold_paid@test.com": accounts["gold_paid@test.com"],
            "gold_free_18m@test.com": accounts["gold_free_18m@test.com"],
        }
        self.assertIsNone(rotator.pick_best_standby_account(only_gold, "blue_free_pro@test.com", rot_mode="free_only"))

        # 2. 当处于 free_only 模式且当前活跃账号是黄金 PRO 时，即使未耗尽也自动切走至免费池保护付费额度（优先选免费 PRO）
        rotator.switcher.ensure_fresh_token = MagicMock(return_value=(None, False))
        rotator.switcher.switch_account = MagicMock(return_value=(True, "ok"))
        self.assertTrue(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_called_once_with(
            "blue_free_pro@test.com", force_hot_switch=True, inject_recovery=True
        )

    def test_two_percent_threshold_rotates_before_429_exhaustion(self):
        """2% 阈值门禁（Mac/CLI 防 429）：2.5% 继续使用，跌破 2% (如 1.9%) 立刻提前切号避免撞 429"""
        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "free_only", "enabled": True, "policy": "free_only"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {"rotation_strategy": "highest-quota", "gemini_threshold": 0.02, "claude_threshold": 0.0},
        )
        accounts = {
            "free_active@test.com": {
                "email": "free_active@test.com",
                "refresh_token": "rt_a",
                "tier": "FREE_PRO",
                "has_neon": False,
                "has_5h": True,
                "gemini": {"quota_5h": 0.025, "quota_weekly": 0.65},
            },
            "free_next@test.com": {
                "email": "free_next@test.com",
                "refresh_token": "rt_b",
                "tier": "FREE_PRO",
                "has_neon": False,
                "has_5h": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
        }
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(accounts_path, {"active_email": "free_active@test.com", "accounts": accounts})

        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        rotator.switcher.ensure_fresh_token = MagicMock(return_value=(None, False))
        rotator.switcher.switch_account = MagicMock(return_value=(True, "ok"))

        # 5H=2.5% >= 2% 阈值，且周额度即使=1.5% (< 2%) 也绝不提前弃号 -> 继续使用
        accounts["free_active@test.com"]["gemini"] = {"quota_5h": 0.025, "quota_weekly": 0.015}
        _write_json(accounts_path, {"active_email": "free_active@test.com", "accounts": accounts})
        self.assertFalse(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_not_called()

        # 5H 跌至 1.9% (< 2%) -> 仅在 5H 触及防 429 阈值时切换；周额度绝不会在 1% 至 2% 提前触发切换
        accounts["free_active@test.com"]["gemini"] = {"quota_5h": 0.019, "quota_weekly": 0.65}
        _write_json(accounts_path, {"active_email": "free_active@test.com", "accounts": accounts})
        self.assertTrue(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_called_once_with(
            "free_next@test.com", force_hot_switch=True, inject_recovery=True
        )

    def test_all_pro_mode_includes_all_pro_excludes_free_and_evicts_free_active(self):
        """all_pro 模式包含全部黄金 PRO 与普通免费 PRO，严格排除纯 FREE，且活跃账号为 FREE 时立即切回 PRO 池"""
        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "all_pro", "enabled": True, "policy": "all_pro_only"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {"rotation_strategy": "highest-quota", "gemini_threshold": 0.02, "claude_threshold": 0.0},
        )
        accounts = {
            "pure_free@test.com": {
                "email": "pure_free@test.com",
                "refresh_token": "rt_free",
                "tier": "FREE",
                "has_neon": False,
                "has_5h": False,
                "gemini": {"quota_5h": None, "quota_weekly": 1.0},
            },
            "blue_free_pro@test.com": {
                "email": "blue_free_pro@test.com",
                "refresh_token": "rt_bp",
                "tier": "FREE_PRO",
                "has_neon": False,
                "has_5h": True,
                "claude_version": "4.6",
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.85},
            },
            "gold_student_pro@test.com": {
                "email": "gold_student_pro@test.com",
                "refresh_token": "rt_gp",
                "tier": "STUDENT_PRO",
                "has_neon": True,
                "has_5h": True,
                "claude_version": "5.5",
                "gemini": {"quota_5h": 0.60, "quota_weekly": 0.70},
            },
        }
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(accounts_path, {"active_email": "pure_free@test.com", "accounts": accounts})

        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        rot_mode, _, _ = rotator._load_runtime_settings()
        self.assertEqual(rot_mode, "all_pro")

        # 1. 选号允许选普通免费 PRO 与黄金 PRO，但绝不选纯 FREE
        self.assertEqual(
            rotator.pick_best_standby_account(accounts, "gold_student_pro@test.com", rot_mode="all_pro"),
            "blue_free_pro@test.com",
        )
        only_free = {
            "gold_student_pro@test.com": accounts["gold_student_pro@test.com"],
            "pure_free@test.com": accounts["pure_free@test.com"],
        }
        self.assertIsNone(
            rotator.pick_best_standby_account(only_free, "gold_student_pro@test.com", rot_mode="all_pro")
        )

        # 2. 当处于 all_pro 模式且当前活跃账号为纯 FREE 时，立即主动切离 FREE 回到 PRO 池
        rotator.switcher.ensure_fresh_token = MagicMock(return_value=(None, False))
        rotator.switcher.switch_account = MagicMock(return_value=(True, "ok"))
        self.assertTrue(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_called_once_with(
            "blue_free_pro@test.com", force_hot_switch=True, inject_recovery=True
        )

    def test_opus_55_mode_tracks_claude_bucket_and_prioritizes_weekly_reset_and_quota(self):
        """opus_55 模式专盯 Claude 5.5 桶：Opus 耗尽不受 Gemini 干扰立即切号，不受 Gemini=0% 误杀，按周恢复时间升序+同档剩余额度降序选号"""
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        iso_in = lambda hours: (now + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")

        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "opus_55", "enabled": True, "policy": "opus_55_only"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {"rotation_strategy": "highest-quota", "gemini_threshold": 0.02, "claude_threshold": 0.02},
        )

        accounts = {
            # 当前活跃：Gemini 充裕 (27%/38%)，但 Opus 5H 已归 0% -> 必须立刻切走
            "active_opus_empty@test.com": {
                "email": "active_opus_empty@test.com",
                "refresh_token": "rt0",
                "tier": "PAID_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "claude_models": ["claude-opus-5-5-high"],
                "gemini": {"quota_5h": 0.27, "quota_weekly": 0.38},
                "claude": {"quota_5h": 0.0, "quota_weekly": 0.07, "reset_time_weekly": iso_in(160)},
            },
            # 1d21h 后周重置 + 48% 剩余 -> 第 1 顺位
            "soon_reset_48@test.com": {
                "email": "soon_reset_48@test.com",
                "refresh_token": "rt1",
                "tier": "STUDENT_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "claude_models": ["claude-opus-5-5-high"],
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.10},
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.48, "reset_time_weekly": iso_in(45)},
            },
            # 同 6h 窗口内比 soon_reset_48 略早 1h，但剩余额度低 (20%) -> 同档被 48% 击败
            "soon_reset_20@test.com": {
                "email": "soon_reset_20@test.com",
                "refresh_token": "rt2",
                "tier": "PAID_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "claude_models": ["claude-opus-5-5-high"],
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.50},
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.20, "reset_time_weekly": iso_in(44)},
            },
            # Gemini 周为 0% 但 Opus 满血 (100%/100%)，6d17h 后重置 -> 绝不被 Gemini=0% 误杀，排在快过期之后
            "gemini_zero_opus_full@test.com": {
                "email": "gemini_zero_opus_full@test.com",
                "refresh_token": "rt3",
                "tier": "FREE_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "claude_models": ["claude-opus-5-5-high"],
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.0},
                "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_weekly": iso_in(161)},
            },
            # 仅 4.6 的 PAID_PRO：哪怕 10h 后重置且 100% 满额，也必须严格排除
            "paid_46_only@test.com": {
                "email": "paid_46_only@test.com",
                "refresh_token": "rt4",
                "tier": "PAID_PRO",
                "has_5h": True,
                "claude_version": "4.6",
                "claude_models": ["claude-sonnet-4-6", "claude-opus-4-6-thinking"],
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
                "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_weekly": iso_in(10)},
            },
            # Opus 周额度 0%：哪怕 12h 后重置且 5H=100%，也必须淘汰
            "opus_wk_zero@test.com": {
                "email": "opus_wk_zero@test.com",
                "refresh_token": "rt5",
                "tier": "PAID_PRO",
                "has_5h": True,
                "claude_version": "5.5",
                "claude_models": ["claude-opus-5-5-high"],
                "gemini": {"quota_5h": 0.0, "quota_weekly": 0.25},
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.0, "reset_time_weekly": iso_in(12)},
            },
        }
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(accounts_path, {"active_email": "active_opus_empty@test.com", "accounts": accounts})

        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        rot_mode, thresh, _ = rotator._load_runtime_settings()
        self.assertEqual(rot_mode, "opus_55")
        self.assertAlmostEqual(thresh, 0.02)

        # 1. check_and_rotate_once 发现 Opus 5H=0%（尽管 Gemini=27%）立即切往最快重置且同档额度更高的 soon_reset_48
        rotator.switcher.ensure_fresh_token = MagicMock(return_value=(None, False))
        rotator.switcher.switch_account = MagicMock(return_value=(True, "ok"))
        self.assertTrue(rotator.check_and_rotate_once())
        rotator.switcher.switch_account.assert_called_once_with(
            "soon_reset_48@test.com", force_hot_switch=True, inject_recovery=True
        )

        # 2. 去掉两个快重置账号后，Gemini 周=0% 但 Opus 100%/100% 的 gemini_zero_opus_full 照样入选，绝不被误杀
        only_gemini_zero = {
            k: v for k, v in accounts.items()
            if k not in ("soon_reset_48@test.com", "soon_reset_20@test.com")
        }
        self.assertEqual(
            rotator.pick_best_standby_account(only_gemini_zero, "active_opus_empty@test.com", rot_mode="opus_55", depletion_thresh=0.02),
            "gemini_zero_opus_full@test.com",
        )

    def test_silent_mode_zero_background_polling_and_rotate_on_429(self):
        """静默防封默认态：看门狗不发起 Google usage checking；429 事件被动切号按最快到期+最高额度选择下一账号"""
        from datetime import datetime, timedelta, timezone
        from hub.server import HubEngine

        now = datetime.now(timezone.utc)
        iso_in = lambda hours: (now + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")

        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "gemini", "enabled": True, "policy": "gemini_first"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {"rotation_strategy": "highest-quota", "gemini_threshold": 0.02},
        )
        accounts = {
            "cur@test.com": {
                "email": "cur@test.com",
                "refresh_token": "rt0",
                "tier": "PAID_PRO",
                "has_5h": True,
                "gemini": {"quota_5h": 0.60, "quota_weekly": 0.80, "reset_time_weekly": iso_in(100)},
            },
            "exp_soon_80@test.com": {
                "email": "exp_soon_80@test.com",
                "refresh_token": "rt1",
                "tier": "PAID_PRO",
                "has_5h": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 0.80, "reset_time_weekly": iso_in(20)},
            },
            "exp_later_100@test.com": {
                "email": "exp_later_100@test.com",
                "refresh_token": "rt2",
                "tier": "PAID_PRO",
                "has_5h": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_weekly": iso_in(150)},
            },
        }
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(accounts_path, {"active_email": "cur@test.com", "accounts": accounts})

        # 1. background_usage_polling 默认 False，独立无头巡检绝不调用 fetch_live_quota，但仍保持活跃账号 OAuth Token 临期保活
        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        self.assertFalse(rotator._is_background_usage_polling_enabled())
        with patch.object(rotator.switcher, "fetch_live_quota") as mock_fetch, \
             patch.object(rotator.switcher, "ensure_fresh_token", return_value=("at_0", False)) as mock_fresh:
            self.assertFalse(rotator.check_and_rotate_once())
            mock_fetch.assert_not_called()
            mock_fresh.assert_called_once()

        # 2. switch_account 遇到过期子 token.expiry_timestamp 时刷新新令牌并同步回写 accounts_hub.json 账本
        import time as _t
        sw_acc = {
            "email": "exp_soon_80@test.com",
            "refresh_token": "rt1",
            "access_token": "old_at",
            "expiry_timestamp": int(_t.time()) - 100,
            "token": {"access_token": "very_old_at", "refresh_token": "rt1", "expiry_timestamp": 1000},
            "gemini": {"quota_5h": 1.0, "quota_weekly": 0.8},
        }
        _write_json(accounts_path, {"active_email": "cur@test.com", "accounts": {"exp_soon_80@test.com": sw_acc}})
        from core.switcher import AntigravityPhysicalManager
        sw_mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        new_exp = int(_t.time()) + 3600
        with patch.object(sw_mgr, "refresh_google_token", return_value={"access_token": "brand_new_at", "expires_in": 3600}), \
             patch.object(sw_mgr, "write_to_linux_secret", return_value=True), \
             patch.object(sw_mgr, "write_to_macos_keychain", return_value=True), \
             patch.object(sw_mgr, "sync_local_credentials"), \
             patch.object(sw_mgr, "execute_hot_switch", return_value=True):
            ok, _ = sw_mgr.switch_account("exp_soon_80@test.com", force_hot_switch=True, inject_recovery=False)
        self.assertTrue(ok)
        saved_hd = json.load(open(accounts_path, "r", encoding="utf-8"))
        saved_entry = saved_hd["accounts"]["exp_soon_80@test.com"]
        self.assertEqual(saved_entry["access_token"], "brand_new_at")
        self.assertGreaterEqual(saved_entry["expiry_timestamp"], new_exp - 5)
        self.assertEqual(saved_entry["token"]["access_token"], "brand_new_at")
        self.assertGreaterEqual(saved_entry["token"]["expiry_timestamp"], new_exp - 5)

        # 3. 429 被动切号：不发送任何 usage checking，按马上到期优先选中 exp_soon_80
        _write_json(accounts_path, {"active_email": "cur@test.com", "accounts": accounts})
        eng = HubEngine()
        with patch.object(eng, "load_accounts", return_value={"active_email": "cur@test.com", "accounts": accounts}), \
             patch.object(eng, "save_accounts") as mock_save, \
             patch.object(eng, "fetch_live_quota") as mock_eng_fetch, \
             patch("hub.server.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")) if hasattr(__import__("hub.server"), "AntigravityPhysicalManager") else patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")), \
             patch("core.rotator.BASE_DATA_DIR", self.data_dir), \
             patch("core.switcher.BASE_DATA_DIR", self.data_dir), \
             patch("hub.server.BASE_DATA_DIR", self.data_dir):
            res = eng.rotate_on_429(exhausted_email="cur@test.com", bucket="gemini")
        self.assertTrue(res["ok"])
        self.assertEqual(res["to"], "exp_soon_80@test.com")
        mock_eng_fetch.assert_not_called()
        self.assertEqual(accounts["cur@test.com"]["gemini"]["quota_5h"], 0.0)
        mock_save.assert_called()

    def test_passive_log_429_watcher_and_persistent_cooldown(self):
        """IDE 日志增量监听忽略历史 429、识别新事件并防抖；rotate_on_429 冷却持久防乒乓"""
        from core.rotator import PassiveLog429Watcher, AntigravityQuotaRotator
        from hub.server import HubEngine

        log_path = os.path.join(self.data_dir, "language_server.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("E1130 10:00:00.000 1 errorreport.go:282] transport error (ResourceExhausted, HTTP 429): old\n")

        # 启动锚定 EOF，绝不误报历史 429
        watcher = PassiveLog429Watcher(log_path=log_path, debounce_sec=45.0)
        self.assertIsNone(watcher.poll(now_ts=1000.0))

        # 写入无关端口日志 42901，绝不误触发
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("I1202 11:00:00.000 1 server.go:1346] Language server listening on random port at 42901\n")
        self.assertIsNone(watcher.poll(now_ts=1005.0))

        # 写入真实 Third-party quota 429
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("E1202 11:01:00.000 2 errorreport.go:282] agent executor error: transport error (ResourceExhausted, HTTP 429): Third-party quota reached. Resets in 20h10m0s.\n")
        ev = watcher.poll(now_ts=1010.0)
        self.assertIsNotNone(ev)
        self.assertEqual(ev["bucket"], "claude")
        self.assertEqual(ev["reset_sec"], 20 * 3600 + 10 * 60)

        # 45s 内防抖不重复触发
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("E1202 11:01:01.000 2 errorreport.go:282] transport error (ResourceExhausted, HTTP 429): Individual quota reached.\n")
        self.assertIsNone(watcher.poll(now_ts=1020.0))

        # 持久化冷却验证：cur@test.com 触发 429 后即使新建 Rotator 实例也不得回选 cur@test.com
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        accounts = {
            "cur@test.com": {
                "email": "cur@test.com",
                "tier": "PAID_PRO",
                "has_5h": True,
                "refresh_token": "rt_cur",
                "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9, "reset_time_5h": ""},
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.9, "reset_time_5h": ""},
            },
            "standby@test.com": {
                "email": "standby@test.com",
                "tier": "PAID_PRO",
                "has_5h": True,
                "refresh_token": "rt_sb",
                "gemini": {"quota_5h": 0.8, "quota_weekly": 0.8, "reset_time_5h": ""},
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.8, "reset_time_5h": ""},
            },
        }
        _write_json(accounts_path, {"active_email": "cur@test.com", "accounts": accounts})
        eng = HubEngine()
        with patch.object(eng, "load_accounts", return_value={"active_email": "cur@test.com", "accounts": accounts}), \
             patch.object(eng, "save_accounts"), \
             patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")), \
             patch("core.rotator.BASE_DATA_DIR", self.data_dir), \
             patch("core.switcher.BASE_DATA_DIR", self.data_dir), \
             patch("hub.server.BASE_DATA_DIR", self.data_dir):
            res = eng.rotate_on_429(exhausted_email="cur@test.com", bucket="gemini", reset_sec=3600)
        self.assertTrue(res["rotated"])
        self.assertEqual(res["to"], "standby@test.com")
        self.assertGreater(accounts["cur@test.com"]["gemini"]["cooldown_until"], time.time() + 3000)

        # 模拟即使 quota_5h 被重置，只要还在 cooldown_until 内，新 Rotator 实例仍屏蔽 cur@test.com
        accounts["cur@test.com"]["gemini"]["quota_5h"] = 1.0
        fresh_rot = AntigravityQuotaRotator(data_dir=self.data_dir)
        self.assertIsNone(fresh_rot.pick_best_standby_account(accounts, "standby@test.com", rot_mode="gemini"))

    def test_passive_log_429_watcher_go_resource_exhausted_and_uuid_rejection(self):
        """v4.4.5 Go language_server RESOURCE_EXHAUSTED / exhausted your capacity 触发切号，且严格排除 UUID -a429- 误报"""
        from core.rotator import PassiveLog429Watcher

        log_path = os.path.join(self.data_dir, "language_server_v445.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("I1202 10:00:00.000 1 start.go:1] boot\n")

        watcher = PassiveLog429Watcher(log_path=log_path, debounce_sec=10.0)
        self.assertIsNone(watcher.poll(now_ts=1000.0))

        # 含 -a429- 的 UUID 与 42901 端口绝不能误触发
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("I1202 11:00:00.000 1 trace.go:42] conversationId=5d9fcafa-c826-4c8a-a429-d234a942971b port=42901\n")
        self.assertIsNone(watcher.poll(now_ts=1005.0))

        # Go language_server 标准 RESOURCE_EXHAUSTED (无 code 429 字样) 必须命中
        with open(log_path, "a", encoding="utf-8") as f:
            f.write('E1202 11:01:00.000 2 client.go:88] stream error: status = "RESOURCE_EXHAUSTED"\n')
        ev1 = watcher.poll(now_ts=1010.0)
        self.assertIsNotNone(ev1)
        self.assertEqual(ev1["bucket"], "gemini")

        # 防抖期过后，exhausted your capacity 必须命中并解析倒计时
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("E1202 11:02:00.000 2 client.go:95] You have exhausted your capacity on this model. Resets in 2h5m0s.\n")
        ev2 = watcher.poll(now_ts=1025.0)
        self.assertIsNotNone(ev2)
        self.assertEqual(ev2["reset_sec"], 2 * 3600 + 5 * 60)

    def test_silent_mode_ls_sync_triggers_5h_rotation_when_gemini_group_omitted(self):
        """v4.4.5 静默模式下 RetrieveUserQuotaSummary 省略 Gemini 分组时，通过 LS GetUserStatus 实时感知 5H 跌破阈值自动切号并保留周额度"""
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

        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "gemini", "enabled": True, "policy": "gemini_first"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {"rotation_strategy": "highest-quota", "gemini_threshold": 0.02, "background_usage_polling": False},
        )
        accounts = {
            "dunova888@test.com": {
                "email": "dunova888@test.com",
                "tier": "STUDENT_PRO",
                "has_5h": True,
                "refresh_token": "rt_d888",
                "gemini": {"quota_5h": 0.50, "quota_weekly": 0.495, "reset_time_weekly": rst_wk, "reset_time": rst_wk},
                "claude": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_weekly": rst_wk},
            },
            "cakeai88@test.com": {
                "email": "cakeai88@test.com",
                "tier": "PAID_PRO",
                "has_5h": True,
                "refresh_token": "rt_cake",
                "gemini": {"quota_5h": 0.90, "quota_weekly": 0.80, "reset_time_weekly": rst_wk},
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.90, "reset_time_weekly": rst_wk},
            },
        }
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(accounts_path, {"active_email": "dunova888@test.com", "accounts": accounts})

        us_resp = {
            "userStatus": {
                "email": "dunova888@test.com",
                "cascadeModelConfigData": {
                    "clientModelConfigs": [
                        {"modelId": "gemini-3-flash", "label": "Gemini 3 Flash", "quotaInfo": {"remainingFraction": 0.017, "resetTime": rst_5h}},
                        {"modelId": "claude-opus-5-5-high", "label": "Claude Opus 5.5", "quotaInfo": {"remainingFraction": 1.0, "resetTime": rst_5h}},
                    ]
                },
            }
        }
        qs_resp = {
            "response": {
                "groups": [
                    {
                        "displayName": "Claude and GPT models",
                        "buckets": [
                            {"bucketId": "3p-weekly", "remainingFraction": 1.0, "resetTime": rst_wk},
                            {"bucketId": "3p-5h", "remainingFraction": 1.0, "resetTime": rst_5h},
                        ],
                    }
                ]
            }
        }

        daemon_json = os.path.join(self.data_dir, "hub.json")
        _write_json(daemon_json, {"pid": 123, "httpPort": 33563, "csrfToken": "tok"})

        eng = HubEngine()
        rotator = AntigravityQuotaRotator(data_dir=self.data_dir)
        rotator.log_watcher = None
        with patch("core.rotator.BASE_DATA_DIR", self.data_dir), \
             patch("hub.server.ENGINE", eng), \
             patch.object(eng, "load_accounts", return_value={"active_email": "dunova888@test.com", "accounts": accounts}), \
             patch.object(eng, "save_accounts") as mock_save, \
             patch.object(eng, "ensure_fresh_token", return_value=("at_d888", False)), \
             patch("glob.glob", return_value=[daemon_json]), \
             patch("os.kill"), \
             patch("urllib.request.urlopen", side_effect=[_FakeResp(us_resp), _FakeResp(qs_resp)]), \
             patch.object(rotator.switcher, "switch_account", return_value=(True, "switched")) as mock_sw:
            rotated = rotator.check_and_rotate_once()

        self.assertTrue(rotated)
        mock_sw.assert_called_once_with("cakeai88@test.com", force_hot_switch=True, inject_recovery=True)
        self.assertAlmostEqual(accounts["dunova888@test.com"]["gemini"]["quota_5h"], 0.017, places=4)
        self.assertAlmostEqual(accounts["dunova888@test.com"]["gemini"]["quota_weekly"], 0.495, places=4)
        mock_save.assert_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
