#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v5.5.5 / v5.5.6 回归门禁测试：
1. 权威配额刷新 / 本地 LS 同步 / 真实预热成功后自愈清除僵尸与过期 cooldown_until（绝不误清真正耗尽桶）；
2. 5H <= 0.5% (H5_PREEMPTIVE_CUT_THRESH) 预切防 429，Hub 界面显示 0%；周额度烧穿至真 0% (<= 0.01%) 再切；
3. 撞 429 立即切离止血杜绝连续 429，同时冷却精准对齐 Google 真实重置倒计时或已知 reset_time_5h（绝不无脑罚 30 分钟）；
4. 5H 跌入 < 5% 危险区自动记录 _last_active_5h 触发 3s 本地高敏巡检；
5. auto_rotation_config.json 与 hub_settings.json 唯一真源防漂移。
"""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import hub.server as hub_server
from core.rotator import (
    AntigravityQuotaRotator,
    H5_PREEMPTIVE_CUT_THRESH,
    LOW_5H_FAST_POLL_THRESH,
    PassiveLog429Watcher,
)
from core.switcher import AntigravityPhysicalManager


def _iso_after(sec: int, base: float = None) -> str:
    ts = int((time.time() if base is None else base) + sec)
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _write_json(path: str, payload: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


class TestV555CooldownAnd429Guard(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = self._tmp.name
        os.makedirs(os.path.join(self.data_dir, "data"), exist_ok=True)
        _write_json(
            os.path.join(self.data_dir, "auto_rotation_config.json"),
            {"mode": "ultra_only", "enabled": True, "policy": "ultra_only"},
        )
        _write_json(
            os.path.join(self.data_dir, "data", "hub_settings.json"),
            {
                "rotation_strategy": "highest-quota",
                "gemini_threshold": 0.0,
                "claude_threshold": 0.0,
                "background_usage_polling": False,
            },
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_zombie_cooldown_self_heals_on_live_refresh_and_preserves_exhausted_bucket(self):
        """全局重置或自然恢复后，live_api 刷新必须自动清除满额桶的僵尸 cooldown_until，同时保留真正耗尽桶冷却"""
        now_ep = int(time.time())
        eng = hub_server.HubEngine()
        acc = {
            "email": "ultra_a@example.com",
            "id": "acc-ultra-a",
            "is_ultra": True,
            "tier": "PRO",
            "has_5h": True,
            "claude_models": ["claude-opus-5-5-high"],
            "claude_version": "5.5",
            "access_token": "tok_a",
            "refresh_token": "rt_a",
            "expiry_timestamp": now_ep + 3600,
            "_paid_tier_checked_ts": now_ep,
            "_region_checked_ts": now_ep,
            "gemini": {
                "quota_5h": 0.0,
                "quota_weekly": 0.0,
                "cooldown_until": now_ep + 5 * 86400,  # 5 天历史僵尸冷却（无 cooldown_set_ts）
                "reset_time_5h": "",
                "reset_time_weekly": "",
            },
            "claude": {
                "quota_5h": 1.0,
                "quota_weekly": 0.0,
                "cooldown_until": now_ep + 5 * 86400,  # 周额度确实为 0%，不得误清
                "reset_time_5h": "",
                "reset_time_weekly": _iso_after(5 * 86400, now_ep),
            },
        }
        quotas = {
            "gemini-5h": 1.0,
            "gemini-weekly": 1.0,
            "3p-5h": 1.0,
            "3p-weekly": 0.0,
        }
        resets = {
            "gemini-5h": _iso_after(4 * 3600, now_ep),
            "gemini-weekly": _iso_after(6 * 86400, now_ep),
            "3p-weekly": _iso_after(5 * 86400, now_ep),
        }
        with patch.object(eng, "ensure_fresh_token", return_value=("tok_a", False)), \
             patch.object(eng, "fetch_live_quota", return_value=(quotas, resets, None)), \
             patch.object(eng, "fetch_available_models", return_value=("5.5", ["claude-opus-5-5-high"])), \
             patch.object(eng, "_sync_antigravity_tools_cache"):
            ok = eng.refresh_single_account_quota("ultra_a@example.com", acc)

        self.assertTrue(ok)
        self.assertEqual(acc["gemini"]["cooldown_until"], 0)
        self.assertGreater(acc["claude"]["cooldown_until"], now_ep)

        # 冷却清除后，ultra_a 立即重回选号池首位
        accounts = {
            "cur@example.com": {
                "email": "cur@example.com",
                "is_ultra": True,
                "tier": "PRO",
                "has_5h": True,
                "refresh_token": "rt_cur",
                "gemini": {"quota_5h": 0.0, "quota_weekly": 0.5},
            },
            "ultra_a@example.com": acc,
        }
        rot = AntigravityQuotaRotator(data_dir=self.data_dir)
        picked = rot.pick_best_standby_account(accounts, "cur@example.com", rot_mode="ultra_only")
        self.assertEqual(picked, "ultra_a@example.com")

    def test_fresh_cooldown_respects_anti_stale_cache_grace_window(self):
        """刚写入 10s 的新 429 冷却在非强制 local_ls 缓存回读下不被误清；满 30s 后 live_api 或强制 LS 可自愈清除"""
        now_ep = int(time.time())
        acc = {
            "email": "ultra_b@example.com",
            "has_5h": True,
            "gemini": {
                "quota_5h": 0.99,
                "quota_weekly": 0.60,
                "cooldown_until": now_ep + 1800,
                "cooldown_set_ts": now_ep - 10,
            },
        }
        # 10s 内缓存读不误清
        healed_early_ls = hub_server.HubEngine._heal_bucket_cooldown_if_healthy(
            "ultra_b@example.com", acc, "gemini", now_ts=now_ep, source="local_ls", force_fresh=False
        )
        self.assertFalse(healed_early_ls)
        self.assertGreater(acc["gemini"]["cooldown_until"], now_ep)

        healed_early_api = hub_server.HubEngine._heal_bucket_cooldown_if_healthy(
            "ultra_b@example.com", acc, "gemini", now_ts=now_ep, source="live_api", force_fresh=False
        )
        self.assertFalse(healed_early_api)
        self.assertGreater(acc["gemini"]["cooldown_until"], now_ep)

        # 40s 后 live_api 确认已回血 99% -> 立即自愈清除
        healed_after_api = hub_server.HubEngine._heal_bucket_cooldown_if_healthy(
            "ultra_b@example.com", acc, "gemini", now_ts=now_ep + 35, source="live_api", force_fresh=False
        )
        self.assertTrue(healed_after_api)
        self.assertEqual(acc["gemini"]["cooldown_until"], 0)
        self.assertNotIn("cooldown_set_ts", acc["gemini"])

    def test_rotate_on_429_switches_immediately_and_aligns_short_cooldown(self):
        """撞 429 立即切离止血避免连续 429 风控，同时按真实重置时间精准冷却（61s -> ~76s、900s -> ~915s，绝不硬罚 1800s）"""
        now_ep = int(time.time())
        accounts = {
            "ultra_cur@example.com": {
                "email": "ultra_cur@example.com",
                "is_ultra": True,
                "tier": "PRO",
                "has_5h": True,
                "refresh_token": "rt_cur",
                "gemini": {
                    "quota_5h": 0.02,
                    "quota_weekly": 0.54,
                    "reset_time_5h": _iso_after(61, now_ep),
                    "reset_time_weekly": _iso_after(6 * 86400, now_ep),
                },
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.8},
            },
            "ultra_standby@example.com": {
                "email": "ultra_standby@example.com",
                "is_ultra": True,
                "tier": "PRO",
                "has_5h": True,
                "refresh_token": "rt_sb",
                "gemini": {
                    "quota_5h": 1.0,
                    "quota_weekly": 0.98,
                    "reset_time_5h": _iso_after(4 * 3600, now_ep),
                    "reset_time_weekly": _iso_after(6 * 86400, now_ep),
                },
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.9},
            },
        }
        loaded_state = {"active_email": "ultra_cur@example.com", "accounts": accounts}
        eng = hub_server.HubEngine()
        with patch.object(eng, "load_accounts", return_value=loaded_state), \
             patch.object(eng, "save_accounts") as mock_save, \
             patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")) as mock_sw, \
             patch("core.rotator.BASE_DATA_DIR", self.data_dir), \
             patch("core.switcher.BASE_DATA_DIR", self.data_dir), \
             patch("hub.server.BASE_DATA_DIR", self.data_dir):
            # Case 1: Google 返回 Resets in 61s -> 立即切离止血避免连续 429，且冷却精准落在 ~76s 而非 1800s
            res_short = eng.rotate_on_429(exhausted_email="ultra_cur@example.com", bucket="gemini", reset_sec=61)
            self.assertTrue(res_short["ok"])
            self.assertTrue(res_short["rotated"])
            self.assertEqual(res_short["to"], "ultra_standby@example.com")
            mock_sw.assert_called_once()
            mock_save.assert_called()
            cd_short = accounts["ultra_cur@example.com"]["gemini"]["cooldown_until"]
            self.assertGreaterEqual(cd_short, now_ep + 60)
            self.assertLessEqual(cd_short, now_ep + 100)
            self.assertGreater(accounts["ultra_cur@example.com"]["gemini"]["cooldown_set_ts"], 0)

            # Case 2: 还有 15 分钟 (900s) 重置 -> 立即切号，且冷却精准落在 ~915s 而非 1800s
            loaded_state["active_email"] = "ultra_cur@example.com"
            accounts["ultra_cur@example.com"]["gemini"]["quota_5h"] = 0.02
            eng._last_429_rotate_ts = 0.0
            mock_sw.reset_mock()
            res_rot = eng.rotate_on_429(exhausted_email="ultra_cur@example.com", bucket="gemini", reset_sec=900)
            self.assertTrue(res_rot["rotated"])
            self.assertEqual(res_rot["to"], "ultra_standby@example.com")
            mock_sw.assert_called_once()
            cd_val = accounts["ultra_cur@example.com"]["gemini"]["cooldown_until"]
            self.assertGreaterEqual(cd_val, now_ep + 900)
            self.assertLessEqual(cd_val, now_ep + 940)

            # Case 3: 日志缺省 reset_sec=0 但账号有 reset_time_5h 剩 61s -> 冷却同样精准回退对齐 ~76s
            loaded_state["active_email"] = "ultra_cur@example.com"
            accounts["ultra_cur@example.com"]["gemini"]["quota_5h"] = 0.02
            eng._last_429_rotate_ts = 0.0
            mock_sw.reset_mock()
            res_fb = eng.rotate_on_429(exhausted_email="ultra_cur@example.com", bucket="gemini", reset_sec=0)
            self.assertTrue(res_fb["rotated"])
            mock_sw.assert_called_once()
            cd_fb = accounts["ultra_cur@example.com"]["gemini"]["cooldown_until"]
            self.assertGreaterEqual(cd_fb, now_ep + 60)
            self.assertLessEqual(cd_fb, now_ep + 100)

    def test_5h_half_percent_preemptive_cut_while_weekly_burns_to_true_zero(self):
        """5H <= 0.5% (Hub 显示 0%) 提前预切防 429 并按 5H 剩余时间精准冷却；周额度 0.4% 不提前切，烧穿至 <= 0.01% 才切"""
        now_ep = int(time.time())
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        # 校验 Hub 显示层：0.5% 在 Web 格式化中严格显示为 0%
        self.assertEqual(hub_server.format_quota_int_pct(H5_PREEMPTIVE_CUT_THRESH), 0)
        self.assertEqual(hub_server.format_quota_int_pct(0.004), 0)

        accounts = {
            "ultra_cur@example.com": {
                "email": "ultra_cur@example.com",
                "is_ultra": True,
                "tier": "PRO",
                "has_5h": True,
                "refresh_token": "rt_cur",
                "gemini": {
                    "quota_5h": 0.02,  # 2% -> 低于 5% 危险区，应进入 3s 快检但尚未触发 0.5% 预切
                    "quota_weekly": 0.55,
                    "reset_time_5h": _iso_after(300, now_ep),
                    "reset_time_weekly": _iso_after(6 * 86400, now_ep),
                },
            },
            "ultra_low5h@example.com": {
                "email": "ultra_low5h@example.com",
                "is_ultra": True,
                "tier": "PRO",
                "has_5h": True,
                "refresh_token": "rt_low",
                "gemini": {
                    "quota_5h": 0.005,  # 0.5% 候选不得被选作目标
                    "quota_weekly": 0.99,
                    "reset_time_5h": _iso_after(3000, now_ep),
                    "reset_time_weekly": _iso_after(5 * 86400, now_ep),
                },
            },
            "ultra_next@example.com": {
                "email": "ultra_next@example.com",
                "is_ultra": True,
                "tier": "PRO",
                "has_5h": True,
                "refresh_token": "rt_next",
                "gemini": {
                    "quota_5h": 1.0,
                    "quota_weekly": 0.99,
                    "reset_time_5h": _iso_after(4 * 3600, now_ep),
                    "reset_time_weekly": _iso_after(6 * 86400, now_ep),
                },
            },
        }
        _write_json(accounts_path, {"active_email": "ultra_cur@example.com", "accounts": accounts})
        rot = AntigravityQuotaRotator(data_dir=self.data_dir)
        rot.log_watcher = None
        rot.last_full_refresh_ts = time.time()

        with patch.object(rot.switcher, "switch_account", return_value=(True, "ok")) as mock_sw:
            # 1) 5H=2% -> 不切号，但 _last_active_5h 落入 < 5% 危险区触发 3s 高敏巡检
            self.assertFalse(rot.check_and_rotate_once())
            mock_sw.assert_not_called()
            self.assertLess(rot._last_active_5h, LOW_5H_FAST_POLL_THRESH)

            # 2) 周额度=0.4% (0.004)，但 5H=100% -> 周额度烧穿至真 0% 前绝不提前切号
            accounts["ultra_cur@example.com"]["gemini"]["quota_5h"] = 1.0
            accounts["ultra_cur@example.com"]["gemini"]["quota_weekly"] = 0.004
            _write_json(accounts_path, {"active_email": "ultra_cur@example.com", "accounts": accounts})
            self.assertFalse(rot.check_and_rotate_once())
            mock_sw.assert_not_called()

            # 3) 5H=0.5% (0.005)，周=55% -> 立刻预切至 ultra_next（跳过 0.5% 的 ultra_low5h），且原号冷却精准对齐 ~315s 而非 1800s
            accounts["ultra_cur@example.com"]["gemini"]["quota_5h"] = 0.005
            accounts["ultra_cur@example.com"]["gemini"]["quota_weekly"] = 0.55
            _write_json(accounts_path, {"active_email": "ultra_cur@example.com", "accounts": accounts})
            self.assertTrue(rot.check_and_rotate_once())
            mock_sw.assert_called_once_with("ultra_next@example.com", force_hot_switch=True, inject_recovery=True)
            cd_rem = rot.exhausted_cooldown_map["ultra_cur@example.com"] - now_ep
            self.assertGreaterEqual(cd_rem, 290)
            self.assertLessEqual(cd_rem, 340)

            # 4) 周额度彻底归零 (0.0001) 且 5H=100% -> 立即切号
            mock_sw.reset_mock()
            rot.exhausted_cooldown_map.clear()
            accounts["ultra_cur@example.com"]["gemini"]["quota_5h"] = 1.0
            accounts["ultra_cur@example.com"]["gemini"]["quota_weekly"] = 0.0001
            _write_json(accounts_path, {"active_email": "ultra_cur@example.com", "accounts": accounts})
            self.assertTrue(rot.check_and_rotate_once())
            mock_sw.assert_called_once_with("ultra_next@example.com", force_hot_switch=True, inject_recovery=True)

    def test_passive_watcher_multiline_reset_and_warmup_success_heals_cooldown(self):
        """日志续行 Resets in 解析 + 真实预热成功自动清除账户桶残留 cooldown_until"""
        log_path = os.path.join(self.data_dir, "ls_multiline.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("I1206 15:00:00.000 1 boot.go:1] ready\n")
        watcher = PassiveLog429Watcher(log_path=log_path, debounce_sec=10.0)
        self.assertIsNone(watcher.poll(now_ts=1000.0))

        with open(log_path, "a", encoding="utf-8") as f:
            f.write("E1206 15:50:19.000 2 client.go:88] transport error (ResourceExhausted, HTTP 429): Individual quota reached.\n")
            f.write("Please upgrade your subscription to increase your limits. Resets in 1m1s.\n")
        ev = watcher.poll(now_ts=1010.0)
        self.assertIsNotNone(ev)
        self.assertEqual(ev["bucket"], "gemini")
        self.assertEqual(ev["reset_sec"], 61)

        # 真实预热成功必须清除账号 gemini.cooldown_until
        now_ep = int(time.time())
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        _write_json(
            accounts_path,
            {
                "active_email": "warm_u@example.com",
                "accounts": {
                    "warm_u@example.com": {
                        "email": "warm_u@example.com",
                        "is_ultra": True,
                        "tier": "PRO",
                        "has_5h": True,
                        "gemini": {
                            "quota_5h": 1.0,
                            "quota_weekly": 1.0,
                            "cooldown_until": now_ep + 5 * 86400,
                            "cooldown_set_ts": now_ep - 3600,
                        },
                        "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
                    }
                },
            },
        )
        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        mgr._write_warmed_account_state(
            email="warm_u@example.com",
            warmed_buckets=["gemini"],
            warmed_models={"gemini": "gemini-4-hydrogen-sonar"},
            now_sec=now_ep,
            live_quotas={},
            live_resets={},
        )
        saved = json.load(open(accounts_path, "r", encoding="utf-8"))
        self.assertEqual(saved["accounts"]["warm_u@example.com"]["gemini"]["cooldown_until"], 0)
        self.assertNotIn("cooldown_set_ts", saved["accounts"]["warm_u@example.com"]["gemini"])

    def test_rotation_mode_single_source_of_truth_no_settings_drift(self):
        """set_auto_rotation_config 与 save_hub_settings 彻底消除 hub_settings.json 残留 mode / rotation_mode 漂移"""
        rot_path = os.path.join(self.data_dir, "auto_rotation_config.json")
        settings_path = os.path.join(self.data_dir, "data", "hub_settings.json")
        _write_json(settings_path, {"gemini_threshold": 0.0, "mode": "gemini", "rotation_mode": "gemini"})

        with patch.object(hub_server, "AUTO_ROTATION_CONFIG_PATH", rot_path), \
             patch.object(hub_server, "HUB_SETTINGS_PATH", settings_path):
            hub_server.set_auto_rotation_config(mode="ultra_only")
            s_after_toggle = json.load(open(settings_path, "r", encoding="utf-8"))
            self.assertNotIn("mode", s_after_toggle)
            self.assertNotIn("rotation_mode", s_after_toggle)

            hub_server.save_hub_settings({"gemini_threshold": 0.0, "mode": "gemini", "rotation_mode": "gemini"})
            s_after_save = json.load(open(settings_path, "r", encoding="utf-8"))
            self.assertNotIn("mode", s_after_save)
            self.assertNotIn("rotation_mode", s_after_save)
            r_cfg = json.load(open(rot_path, "r", encoding="utf-8"))
            self.assertEqual(r_cfg["mode"], "ultra_only")

    def test_local_ls_sync_heals_zombie_cooldown_end_to_end(self):
        """sync_from_local_language_server 读取到 RetrieveUserQuotaSummary 健康配额后自动清除僵尸 cooldown_until"""
        now_ep = int(time.time())
        daemon_dir = os.path.join(self.data_dir, "daemon")
        os.makedirs(daemon_dir, exist_ok=True)
        _write_json(
            os.path.join(daemon_dir, "ls_mock.json"),
            {"pid": os.getpid(), "httpPort": 19999, "csrfToken": "tok_csrf"},
        )
        data = {
            "active_email": "ls_ultra@example.com",
            "accounts": {
                "ls_ultra@example.com": {
                    "email": "ls_ultra@example.com",
                    "is_ultra": True,
                    "tier": "PRO",
                    "has_5h": True,
                    "gemini": {
                        "quota_5h": 0.99,
                        "quota_weekly": 0.85,
                        "cooldown_until": now_ep + 3 * 86400,
                        "reset_time_5h": _iso_after(4 * 3600, now_ep),
                        "reset_time_weekly": _iso_after(6 * 86400, now_ep),
                    },
                    "claude": {
                        "quota_5h": 1.0,
                        "quota_weekly": 0.0,
                        "cooldown_until": now_ep + 3 * 86400,
                        "reset_time_weekly": _iso_after(3 * 86400, now_ep),
                    },
                }
            },
        }
        status_payload = {
            "userStatus": {
                "email": "ls_ultra@example.com",
                "cascadeModelConfigData": {"clientModelConfigs": []},
            }
        }
        summary_payload = {
            "response": {
                "groups": [
                    {
                        "displayName": "Gemini Models",
                        "buckets": [
                            {"bucketId": "gemini-5h", "remainingFraction": 0.99, "resetTime": _iso_after(4 * 3600, now_ep)},
                            {"bucketId": "gemini-weekly", "remainingFraction": 0.85, "resetTime": _iso_after(6 * 86400, now_ep)},
                        ],
                    },
                    {
                        "displayName": "Third-party Models",
                        "buckets": [
                            {"bucketId": "3p-5h", "remainingFraction": 1.0, "resetTime": _iso_after(4 * 3600, now_ep)},
                            {"bucketId": "3p-weekly", "remainingFraction": 0.0, "resetTime": _iso_after(3 * 86400, now_ep)},
                        ],
                    },
                ]
            }
        }

        class _Resp:
            def __init__(self, body: dict):
                self._b = json.dumps(body).encode("utf-8")

            def read(self):
                return self._b

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def _fake_urlopen(req, timeout=2):
            url = getattr(req, "full_url", str(req))
            if "GetUserStatus" in url:
                return _Resp(status_payload)
            return _Resp(summary_payload)

        eng = hub_server.HubEngine()
        orig_expanduser = os.path.expanduser

        def _fake_expanduser(p: str) -> str:
            if p == "~/.gemini/antigravity/daemon":
                return daemon_dir
            return orig_expanduser(p)

        with patch("os.path.expanduser", side_effect=_fake_expanduser), \
             patch("urllib.request.urlopen", side_effect=_fake_urlopen):
            updated = eng.sync_from_local_language_server(data=data)

        self.assertTrue(updated)
        self.assertEqual(data["accounts"]["ls_ultra@example.com"]["gemini"]["cooldown_until"], 0)
        self.assertGreater(data["accounts"]["ls_ultra@example.com"]["claude"]["cooldown_until"], now_ep)

    def test_warmup_429_triage_aligns_rotation_cooldown_and_keeps_schedule_backoff(self):
        """预热命中短 429 (reset_sec=600) 时，账号轮换冷却精准对齐 ~615s，同时保留 warmup_schedule >= 3600s 退避"""
        now_ep = int(time.time())
        accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")
        em = "warm429@example.com"
        _write_json(
            accounts_path,
            {
                "active_email": "other@example.com",
                "accounts": {
                    em: {
                        "email": em,
                        "is_ultra": True,
                        "tier": "PRO",
                        "has_5h": True,
                        "access_token": "tok_w",
                        "refresh_token": "rt_w",
                        "expiry_timestamp": now_ep + 3600,
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 0.9, "reset_time_5h": ""},
                        "claude": {"quota_5h": 1.0, "quota_weekly": 0.9, "reset_time_5h": ""},
                    }
                },
            },
        )
        mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        acc = json.load(open(accounts_path, "r", encoding="utf-8"))["accounts"][em]
        fake_res = {
            "ok": False,
            "status": "rate_limited",
            "reset_sec": 600,
            "error": "RESOURCE_EXHAUSTED: Individual quota reached. Resets in 10m0s.",
        }
        with patch.object(mgr, "ensure_fresh_token", return_value=("tok_w", False)), \
             patch.object(mgr, "send_real_warmup_ping", return_value=fake_res):
            out = mgr.warmup_single_account(acc, warmup_mode="gemini", probe_quota_after=False)

        self.assertEqual(out["status"], "rate_limited")
        saved_acc = json.load(open(accounts_path, "r", encoding="utf-8"))["accounts"][em]
        self.assertGreaterEqual(saved_acc["gemini"]["cooldown_until"], now_ep + 600)
        self.assertLessEqual(saved_acc["gemini"]["cooldown_until"], now_ep + 640)
        self.assertGreaterEqual(saved_acc["gemini"]["cooldown_set_ts"], now_ep - 5)
        sched = mgr.load_warmup_schedule()
        self.assertGreaterEqual(sched[em]["gemini_cooldown_until"], now_ep + 3590)

    def test_v558_multiline_json_claude_429_and_transient_capacity_filter(self):
        """v5.5.8 多行 JSON 429 上下文解析：不将多行 Claude 429 误判为 Gemini，且直接过滤服务端瞬时算力过载 429"""
        log_path = os.path.join(self.data_dir, "ls_v558.log")
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("I1207 00:00:00.000 1 server.go:1] boot\n")
        watcher = PassiveLog429Watcher(log_path=log_path, debounce_sec=10.0)
        self.assertIsNone(watcher.poll(now_ts=1000.0))

        # 1. 服务端瞬时算力过载 MODEL_CAPACITY_EXHAUSTED（无配额耗尽倒计时）-> 必须忽略不触发切号
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(
                'E1207 00:37:30.100 10 stream.go:99] transport error (ResourceExhausted, HTTP 429): {\n'
                '  "error": {\n'
                '    "code": 429,\n'
                '    "message": "No capacity available for model gemini-4-neon-high on the server",\n'
                '    "status": "RESOURCE_EXHAUSTED",\n'
                '    "details": [{"reason": "MODEL_CAPACITY_EXHAUSTED"}]\n'
                '  }\n'
                '}\n'
            )
        self.assertIsNone(watcher.poll(now_ts=1020.0))

        # 2. 多行 JSON Claude 429（"status": "RESOURCE_EXHAUSTED" 单独成行）-> 必须从上下文准确识别 claude 桶与 quotaResetDelay
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(
                'E1207 00:38:00.100 10 stream.go:99] HTTP 429 error body:\n'
                '{\n'
                '  "error": {\n'
                '    "code": 429,\n'
                '    "message": "You have exhausted your capacity on this model (claude-opus-5-5-high).",\n'
                '    "status": "RESOURCE_EXHAUSTED",\n'
                '    "details": [{"reason": "QUOTA_EXHAUSTED", "metadata": {"quotaResetDelay": "2h30m0s"}}]\n'
                '  }\n'
                '}\n'
            )
        ev = watcher.poll(now_ts=1040.0)
        self.assertIsNotNone(ev)
        self.assertEqual(ev["bucket"], "claude")
        self.assertEqual(ev["reset_sec"], 2 * 3600 + 30 * 60)
        self.assertTrue(ev["quota_confirmed"])

        # 3. anchor_eof 后旧 429 残留不再触发
        with open(log_path, "a", encoding="utf-8") as f:
            f.write('E1207 00:38:02.100 10 stream.go:99] transport error (ResourceExhausted, HTTP 429): dying old ls\n')
        watcher.anchor_eof()
        self.assertIsNone(watcher.poll(now_ts=1100.0))

    def test_v558_rotate_on_429_blocks_false_switch_when_live_ls_healthy(self):
        """v5.5.8 复现 03 事故：16-Agent Swarm 瞬时并发 429，但本地 LS 实证 5H=65.6%/周=46.6% -> 必须拦截误切且保留原额度与零冷却"""
        now_ep = int(time.time())
        accounts = {
            "ultra_healthy@example.com": {
                "email": "ultra_healthy@example.com",
                "is_ultra": True,
                "tier": "PRO",
                "has_5h": True,
                "refresh_token": "rt_h",
                "last_refreshed_ts": now_ep - 5,
                "last_quota_source": "local_ls",
                "gemini": {
                    "quota_5h": 0.656,
                    "quota_weekly": 0.466,
                    "reset_time_5h": _iso_after(4200, now_ep),
                    "cooldown_until": 0,
                },
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.04, "cooldown_until": 0},
            },
            "ultra_standby@example.com": {
                "email": "ultra_standby@example.com",
                "is_ultra": True,
                "tier": "PRO",
                "has_5h": True,
                "refresh_token": "rt_s",
                "gemini": {"quota_5h": 0.99, "quota_weekly": 0.99, "reset_time_5h": _iso_after(5000, now_ep)},
                "claude": {"quota_5h": 1.0, "quota_weekly": 0.9},
            },
        }
        loaded_state = {"active_email": "ultra_healthy@example.com", "accounts": accounts}
        eng = hub_server.HubEngine()

        def _fake_ls_sync(d):
            d["accounts"]["ultra_healthy@example.com"]["last_refreshed_ts"] = int(time.time())
            d["accounts"]["ultra_healthy@example.com"]["last_quota_source"] = "local_ls"
            return True

        with patch.object(eng, "load_accounts", return_value=loaded_state), \
             patch.object(eng, "save_accounts") as mock_save, \
             patch.object(eng, "sync_from_local_language_server", side_effect=_fake_ls_sync), \
             patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")) as mock_sw, \
             patch("core.rotator.BASE_DATA_DIR", self.data_dir), \
             patch("core.switcher.BASE_DATA_DIR", self.data_dir), \
             patch("hub.server.BASE_DATA_DIR", self.data_dir):
            # Case A: 本地 LS 实证 5H=65.6%, W=46.6% -> 无论是否带 reset_sec，均拒绝误切且绝不归零/不写冷却
            res = eng.rotate_on_429(
                exhausted_email="ultra_healthy@example.com",
                bucket="gemini",
                reset_sec=0,
                quota_confirmed=False,
                raw_line="Resource has been exhausted (e.g. check quota).",
            )
            self.assertFalse(res["rotated"])
            self.assertEqual(res["reason"], "transient_429_quota_healthy")
            mock_sw.assert_not_called()
            mock_save.assert_not_called()
            self.assertAlmostEqual(accounts["ultra_healthy@example.com"]["gemini"]["quota_5h"], 0.656, places=3)
            self.assertEqual(accounts["ultra_healthy@example.com"]["gemini"]["cooldown_until"], 0)

        # Case B: 本地 LS 不可达但近 30s 刚实测 5H=96.2%/W=99.3% 且无明确配额耗尽倒计时（复现 02 事故）-> 同样拒绝误切
        accounts["ultra_healthy@example.com"]["gemini"]["quota_5h"] = 0.962
        accounts["ultra_healthy@example.com"]["gemini"]["quota_weekly"] = 0.993
        accounts["ultra_healthy@example.com"]["last_refreshed_ts"] = int(time.time()) - 30
        accounts["ultra_healthy@example.com"]["last_quota_source"] = "live_api"
        with patch.object(eng, "load_accounts", return_value=loaded_state), \
             patch.object(eng, "save_accounts") as mock_save_b, \
             patch.object(eng, "sync_from_local_language_server", return_value=False), \
             patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")) as mock_sw_b, \
             patch("core.rotator.BASE_DATA_DIR", self.data_dir), \
             patch("core.switcher.BASE_DATA_DIR", self.data_dir), \
             patch("hub.server.BASE_DATA_DIR", self.data_dir):
            res_b = eng.rotate_on_429(
                exhausted_email="ultra_healthy@example.com",
                bucket="gemini",
                reset_sec=0,
                quota_confirmed=False,
            )
            self.assertFalse(res_b["rotated"])
            self.assertEqual(res_b["reason"], "transient_429_unconfirmed_healthy")
            mock_sw_b.assert_not_called()
            mock_save_b.assert_not_called()

        # Case C: 本地 LS 实证 5H 已跌至 1.2% (< 5%) 后真撞 429 -> 立刻放行切离止血！
        accounts["ultra_healthy@example.com"]["gemini"]["quota_5h"] = 0.012
        with patch.object(eng, "load_accounts", return_value=loaded_state), \
             patch.object(eng, "save_accounts"), \
             patch.object(eng, "sync_from_local_language_server", side_effect=_fake_ls_sync), \
             patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")) as mock_sw_c, \
             patch("core.rotator.BASE_DATA_DIR", self.data_dir), \
             patch("core.switcher.BASE_DATA_DIR", self.data_dir), \
             patch("hub.server.BASE_DATA_DIR", self.data_dir):
            res_c = eng.rotate_on_429(
                exhausted_email="ultra_healthy@example.com",
                bucket="gemini",
                reset_sec=0,
                quota_confirmed=False,
            )
            self.assertTrue(res_c["rotated"])
            self.assertEqual(res_c["to"], "ultra_standby@example.com")
            mock_sw_c.assert_called_once()


if __name__ == "__main__":
    unittest.main()
