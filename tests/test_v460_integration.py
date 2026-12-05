#!/usr/bin/env python3
"""
tests/test_v460_integration.py
v4.6.0 跨模块端到端防回归测试（锁定红队审计检出的 5 项 P1 与 2 项 P2 修复路径）
"""

import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import hub.server as hub_server
from core.antiban import classify_403_body
from core.rotator import AntigravityQuotaRotator
from core.switch_hardening import build_macos_keychain_stdin_command, sync_device_profile_to_storage


class TestV460IntegrationAuditFixes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = self.tmp.name
        self.acc_file = os.path.join(self.data_dir, "accounts_hub.json")
        self.tools_dir = os.path.join(self.data_dir, "tools_accounts")
        os.makedirs(self.tools_dir, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_p1_1_and_p1_2_trigger_warmup_preserves_403_triage_across_save_and_load(self):
        """P1-1 & P1-2: 手动预热 403 VALIDATION_REQUIRED 不被 save_accounts 或 load_accounts 清空"""
        email = "val_test@gmail.com"
        acc_id = "id_val_1"
        init_data = {
            "active_email": "",
            "accounts": {
                email: {
                    "id": acc_id,
                    "email": email,
                    "tier": "PAID_PRO",
                    "has_5h": True,
                    "refresh_token": "rt_val_1",
                    "access_token": "at_val_1",
                    "expiry_timestamp": int(time.time()) + 3600,
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0, "reset_time_5h": ""},
                }
            },
        }
        with open(self.acc_file, "w", encoding="utf-8") as f:
            json.dump(init_data, f)
        with open(os.path.join(self.tools_dir, f"{acc_id}.json"), "w", encoding="utf-8") as f:
            json.dump({"validation_blocked": False, "validation_url": None}, f)

        with (
            patch.object(hub_server, "BASE_DATA_DIR", self.data_dir),
            patch.object(hub_server, "ACCOUNTS_HUB_FILE", self.acc_file),
            patch.object(hub_server, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_dir),
        ):
            eng = hub_server.HubEngine()
            data = eng.load_accounts()
            acc = data["accounts"][email]

            fake_ping = {
                "status": "validation_blocked",
                "reason": "VALIDATION_REQUIRED",
                "validation_url": "https://accounts.google.com/verify/p1check",
                "cooldown_sec": 600,
                "error": "VALIDATION_REQUIRED",
            }
            with patch("core.switcher.AntigravityPhysicalManager.send_real_warmup_ping", return_value=fake_ping):
                ok = eng.trigger_warmup(email, acc)
                self.assertFalse(ok)
                eng.save_accounts(data)

            reloaded = eng.load_accounts()["accounts"][email]
            self.assertTrue(reloaded.get("validation_blocked"))
            self.assertEqual(reloaded.get("validation_url"), "https://accounts.google.com/verify/p1check")
            self.assertGreater(int(reloaded.get("validation_cooldown_until") or 0), int(time.time()))

    def test_p1_3_rotator_and_refresh_skip_banned_forbidden_and_validation_cooldown(self):
        """P1-3: 轮换器与单号刷新均过滤 banned、is_forbidden 与活跃 validation_cooldown_until"""
        now_ts = int(time.time())
        accounts = {
            "active@gmail.com": {"email": "active@gmail.com", "refresh_token": "rt0", "tier": "PAID_PRO", "has_5h": True},
            "banned@gmail.com": {
                "email": "banned@gmail.com",
                "refresh_token": "rt1",
                "tier": "PAID_PRO",
                "has_5h": True,
                "banned": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
            "forbid@gmail.com": {
                "email": "forbid@gmail.com",
                "refresh_token": "rt2",
                "tier": "PAID_PRO",
                "has_5h": True,
                "is_forbidden": True,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
            "cool@gmail.com": {
                "email": "cool@gmail.com",
                "refresh_token": "rt3",
                "tier": "PAID_PRO",
                "has_5h": True,
                "validation_cooldown_until": now_ts + 500,
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
            "healthy@gmail.com": {
                "email": "healthy@gmail.com",
                "refresh_token": "rt4",
                "tier": "PAID_PRO",
                "has_5h": True,
                "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9},
            },
        }
        rot = AntigravityQuotaRotator(data_dir=self.data_dir)
        picked = rot.pick_best_standby_account(accounts, "active@gmail.com", rot_mode="paid_pro")
        self.assertEqual(picked, "healthy@gmail.com")

        eng = hub_server.HubEngine()
        self.assertFalse(eng.refresh_single_account_quota("banned@gmail.com", accounts["banned@gmail.com"]))

    def test_p1_4_classify_403_validation_with_tos_link_not_permanently_banned(self):
        """P1-4: 携带 terms_of_service 链接的 VALIDATION_REQUIRED 绝不误判为永久封禁"""
        body = json.dumps({
            "error": {
                "code": 403,
                "message": "Please review terms_of_service and verify your account",
                "details": [{
                    "reason": "VALIDATION_REQUIRED",
                    "metadata": {"validation_url": "https://accounts.google.com/verify/abc"},
                }],
            }
        })
        res = classify_403_body(body)
        self.assertEqual(res["kind"], "validation_required")
        self.assertFalse(res["permanent_ban"])
        self.assertEqual(res["validation_url"], "https://accounts.google.com/verify/abc")

        not_accepted = json.dumps({
            "error": {"code": 403, "message": "TERMS_OF_SERVICE_NOT_ACCEPTED"}
        })
        res2 = classify_403_body(not_accepted)
        self.assertNotEqual(res2["kind"], "tos_banned")

    def test_p1_5_refresh_accounts_by_emails_preserves_concurrent_active_email_update(self):
        """P1-5: refresh_accounts_by_emails 仅合并目标邮箱，不覆盖期间并发写入的 active_email 与其他账号"""
        init_data = {
            "active_email": "old_active@gmail.com",
            "accounts": {
                "target@gmail.com": {"email": "target@gmail.com", "gemini": {"quota_5h": 0.5}},
                "other@gmail.com": {"email": "other@gmail.com", "gemini": {"quota_5h": 0.5}},
            },
        }
        with open(self.acc_file, "w", encoding="utf-8") as f:
            json.dump(init_data, f)

        with (
            patch.object(hub_server, "BASE_DATA_DIR", self.data_dir),
            patch.object(hub_server, "ACCOUNTS_HUB_FILE", self.acc_file),
            patch.object(hub_server, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_dir),
        ):
            eng = hub_server.HubEngine()

            def fake_refresh(em, acc, probe_meta=False):
                # 模拟刷新期间并发切号写入磁盘
                cur = json.load(open(self.acc_file, "r", encoding="utf-8"))
                cur["active_email"] = "other@gmail.com"
                cur["accounts"]["other@gmail.com"]["gemini"]["quota_5h"] = 0.99
                with open(self.acc_file, "w", encoding="utf-8") as wf:
                    json.dump(cur, wf)
                acc["gemini"]["quota_5h"] = 1.0
                return True

            with patch.object(eng, "refresh_single_account_quota", side_effect=fake_refresh):
                cnt = eng.refresh_accounts_by_emails(["target@gmail.com"])
            self.assertEqual(cnt, 1)

            final_data = json.load(open(self.acc_file, "r", encoding="utf-8"))
            self.assertEqual(final_data["active_email"], "other@gmail.com")
            self.assertEqual(final_data["accounts"]["other@gmail.com"]["gemini"]["quota_5h"], 0.99)
            self.assertEqual(final_data["accounts"]["target@gmail.com"]["gemini"]["quota_5h"], 1.0)

    def test_p2_2_corrupted_storage_json_not_overwritten_and_keychain_rejects_backslash(self):
        """P2-2: 损坏的 storage.json 绝不用空对象覆盖；keychain stdin 拦截反斜杠与空字节"""
        bad_storage = os.path.join(self.data_dir, "storage.json")
        with open(bad_storage, "w", encoding="utf-8") as f:
            f.write("{corrupted_json")
        ok = sync_device_profile_to_storage(
            {"machineId": "m", "macMachineId": "mm", "devDeviceId": "d", "sqmId": "s"},
            storage_path=bad_storage,
        )
        self.assertFalse(ok)
        self.assertEqual(open(bad_storage, "r", encoding="utf-8").read(), "{corrupted_json")

        with self.assertRaises(ValueError):
            build_macos_keychain_stdin_command("abc\\def")
        with self.assertRaises(ValueError):
            build_macos_keychain_stdin_command("abc\x00def")
        with self.assertRaises(ValueError):
            build_macos_keychain_stdin_command("abc", service='bad"svc')

    def test_passive_429_watcher_ignores_monitor_info_lines(self):
        """防误切回归：绝不将 language_server.log 中安全监控 INFO 日志误判为真实 HTTP 429"""
        from core.rotator import PassiveLog429Watcher
        log_f = os.path.join(self.data_dir, "ls.log")
        with open(log_f, "w", encoding="utf-8") as f:
            f.write("init\n")
        watcher = PassiveLog429Watcher(log_path=log_f, debounce_sec=0.0)
        with open(log_f, "a", encoding="utf-8") as f:
            f.write(
                'ERROR: logging before google.Init: I1202 18:44:25.123 8212 runner.go:961] '
                'Monitor sir_flash_lite FINISHED: triggered=false, reason="Step executes grep for '
                'RESOURCE_EXHAUSTED third-party quota"\n'
            )
        self.assertIsNone(watcher.poll())

        # 真实 E 级传输层 429 仍必须精准命中
        with open(log_f, "a", encoding="utf-8") as f:
            f.write(
                "E1202 18:44:30.456 1024 client.go:88] transport error (ResourceExhausted, HTTP 429): "
                "exhausted your capacity\n"
            )
        ev = watcher.poll()
        self.assertIsNotNone(ev)
        self.assertEqual(ev["bucket"], "gemini")

    def test_claude_429_never_picks_claude_empty_account_in_paid_pro_mode(self):
        """防乒乓切空号回归：opus_55 模式遇 Claude 429 跳过 Claude=0% 账号；Gemini 监控模式主桶耗尽后跨桶 429 只切双健康号"""
        init_data = {
            "active_email": "cur@gmail.com",
            "accounts": {
                "cur@gmail.com": {
                    "email": "cur@gmail.com",
                    "tier": "PAID_PRO",
                    "has_5h": True,
                    "has_neon": True,
                    "claude_version": "5.5",
                    "refresh_token": "rt0",
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.9},
                    "claude": {"quota_5h": 0.0, "quota_weekly": 0.5},
                },
                "claude_empty@gmail.com": {
                    "email": "claude_empty@gmail.com",
                    "tier": "PAID_PRO",
                    "has_5h": True,
                    "has_neon": True,
                    "claude_version": "5.5",
                    "refresh_token": "rt1",
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
                    "claude": {"quota_5h": 0.0, "quota_weekly": 0.0},
                },
                "gemini_empty@gmail.com": {
                    "email": "gemini_empty@gmail.com",
                    "tier": "PAID_PRO",
                    "has_5h": True,
                    "has_neon": True,
                    "claude_version": "5.5",
                    "refresh_token": "rt3",
                    "gemini": {"quota_5h": 0.0, "quota_weekly": 0.5},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
                },
                "claude_ok@gmail.com": {
                    "email": "claude_ok@gmail.com",
                    "tier": "PAID_PRO",
                    "has_5h": True,
                    "has_neon": True,
                    "claude_version": "5.5",
                    "refresh_token": "rt2",
                    "gemini": {"quota_5h": 0.5, "quota_weekly": 0.5},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 0.9},
                },
            },
        }
        with open(self.acc_file, "w", encoding="utf-8") as f:
            json.dump(init_data, f)
        with open(os.path.join(self.data_dir, "auto_rotation_config.json"), "w", encoding="utf-8") as f:
            json.dump({"mode": "paid_pro", "enabled": True}, f)

        with (
            patch.object(hub_server, "BASE_DATA_DIR", self.data_dir),
            patch.object(hub_server, "ACCOUNTS_HUB_FILE", self.acc_file),
            patch.object(hub_server, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_dir),
            patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")) as mock_sw,
        ):
            eng = hub_server.HubEngine()
            # 主桶 Gemini 已耗尽 (0%) 时，Claude 429 允许切号且必须命中双健康号 claude_ok
            res = eng.rotate_on_429(exhausted_email="cur@gmail.com", bucket="claude", reset_sec=3600)
            self.assertTrue(res.get("rotated"))
            self.assertEqual(res.get("to"), "claude_ok@gmail.com")
            mock_sw.assert_called_once()
            self.assertEqual(mock_sw.call_args[0][0], "claude_ok@gmail.com")

            # 60 秒内再次触发 429 必须被防疯切门禁拦截
            res_thrash = eng.rotate_on_429(exhausted_email="claude_ok@gmail.com", bucket="claude", reset_sec=3600)
            self.assertFalse(res_thrash.get("rotated"))
            self.assertEqual(res_thrash.get("reason"), "anti_thrash_cooldown")

    def test_cross_bucket_429_blocked_strict_primary_bucket_isolation(self):
        """严格主桶隔离回归：所有 Gemini 监控模式遇 Claude 429 (无论 Claude 为 0% 还是缓存陈旧值) 绝不切走健康账号；opus_55 同理隔离 Gemini 429"""
        from core.rotator import PassiveLog429Watcher
        now_ts = int(time.time())
        base_accounts = {
            "cur@gmail.com": {
                "email": "cur@gmail.com",
                "tier": "PAID_PRO",
                "is_ultra": True,
                "has_5h": True,
                "has_neon": True,
                "claude_version": "5.5",
                "refresh_token": "rt0",
                "gemini": {"quota_5h": 0.96, "quota_weekly": 0.11},
                "claude": {"quota_5h": 0.0, "quota_weekly": 0.0},
            },
            "standby@gmail.com": {
                "email": "standby@gmail.com",
                "tier": "PAID_PRO",
                "is_ultra": True,
                "has_5h": True,
                "has_neon": True,
                "claude_version": "5.5",
                "refresh_token": "rt1",
                "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
                "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
            },
        }
        with (
            patch.object(hub_server, "BASE_DATA_DIR", self.data_dir),
            patch.object(hub_server, "ACCOUNTS_HUB_FILE", self.acc_file),
            patch.object(hub_server, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", self.tools_dir),
            patch("core.switcher.AntigravityPhysicalManager.switch_account", return_value=(True, "ok")) as mock_sw,
        ):
            eng = hub_server.HubEngine()
            # 1) 所有 Gemini 监控模式 (含 ultra_only / paid_pro / gemini / all_pro) 即使本地 Claude 缓存仍为 0.5/1.0，遇 Claude 429 均绝不切走健康 Gemini 账号
            for mode in ("ultra_only", "paid_pro", "gemini", "all_pro"):
                for claude_state in (
                    {"quota_5h": 0.0, "quota_weekly": 0.0},
                    {"quota_5h": 1.0, "quota_weekly": 0.0},
                    {"quota_5h": 0.0, "quota_weekly": 0.5},
                    {"quota_5h": 1.0, "quota_weekly": 1.0},
                ):
                    snap = json.loads(json.dumps(base_accounts))
                    snap["cur@gmail.com"]["claude"] = dict(claude_state)
                    with open(self.acc_file, "w", encoding="utf-8") as f:
                        json.dump({"active_email": "cur@gmail.com", "accounts": snap}, f)
                    with open(os.path.join(self.data_dir, "auto_rotation_config.json"), "w", encoding="utf-8") as f:
                        json.dump({"mode": mode, "enabled": True}, f)
                    res = eng.rotate_on_429(exhausted_email="cur@gmail.com", bucket="claude", reset_sec=450000)
                    self.assertFalse(res.get("rotated"), f"mode={mode} state={claude_state} should not rotate")
                    self.assertEqual(res.get("reason"), "cross_bucket_primary_healthy")
            mock_sw.assert_not_called()

            # 校验虽然未切号，但 Claude 耗尽事实已如实持久化到账本
            persisted = json.load(open(self.acc_file, "r", encoding="utf-8"))
            self.assertEqual(persisted["accounts"]["cur@gmail.com"]["claude"]["quota_5h"], 0.0)
            self.assertEqual(persisted["accounts"]["cur@gmail.com"]["claude"]["quota_weekly"], 0.0)
            self.assertGreater(persisted["accounts"]["cur@gmail.com"]["claude"]["cooldown_until"], now_ts)

            # 2) free_only 遇 Claude 429 直接忽略，绝不越池切入付费号
            with open(os.path.join(self.data_dir, "auto_rotation_config.json"), "w", encoding="utf-8") as f:
                json.dump({"mode": "free_only", "enabled": True}, f)
            res_free = eng.rotate_on_429(exhausted_email="cur@gmail.com", bucket="claude", reset_sec=3600)
            self.assertFalse(res_free.get("rotated"))
            self.assertEqual(res_free.get("reason"), "free_only_ignore_claude_429")
            mock_sw.assert_not_called()

            # 3) opus_55 模式主监控 Claude：Claude 健康时遇 Gemini 429 不切号；Claude 遇 429 正常切往 standby
            snap_opus = json.loads(json.dumps(base_accounts))
            snap_opus["cur@gmail.com"]["claude"] = {"quota_5h": 0.8, "quota_weekly": 0.8}
            with open(self.acc_file, "w", encoding="utf-8") as f:
                json.dump({"active_email": "cur@gmail.com", "accounts": snap_opus}, f)
            with open(os.path.join(self.data_dir, "auto_rotation_config.json"), "w", encoding="utf-8") as f:
                json.dump({"mode": "opus_55", "enabled": True}, f)
            res_gem = eng.rotate_on_429(exhausted_email="cur@gmail.com", bucket="gemini", reset_sec=3600)
            self.assertFalse(res_gem.get("rotated"))
            self.assertEqual(res_gem.get("reason"), "cross_bucket_primary_healthy")
            mock_sw.assert_not_called()

            res_cla = eng.rotate_on_429(exhausted_email="cur@gmail.com", bucket="claude", reset_sec=3600)
            self.assertTrue(res_cla.get("rotated"))
            self.assertEqual(res_cla.get("to"), "standby@gmail.com")
            mock_sw.assert_called_once()

            # 4) PassiveLog429Watcher 准确识别不含 "third-party quota" 的 Claude/Opus/Sonnet 429 日志，不误判为 gemini
            log_f = os.path.join(self.data_dir, "ls_claude.log")
            with open(log_f, "w", encoding="utf-8") as f:
                f.write("init\n")
            w = PassiveLog429Watcher(log_path=log_f, debounce_sec=0.0)
            with open(log_f, "a", encoding="utf-8") as f:
                f.write("E1205 20:16:29.100 99 client.go:42] RESOURCE_EXHAUSTED: exhausted your capacity for claude-opus-5-5-high\n")
            ev = w.poll()
            self.assertIsNotNone(ev)
            self.assertEqual(ev["bucket"], "claude")


if __name__ == "__main__":
    unittest.main()
