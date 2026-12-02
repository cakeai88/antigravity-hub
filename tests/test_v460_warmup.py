#!/usr/bin/env python3
"""Antigravity Hub v4.6.0 智能预热安全加固与模型去重单元测试"""

import json
import os
import tempfile
import time
import unittest
import urllib.error
from io import BytesIO
from unittest.mock import patch

from core.switcher import AntigravityPhysicalManager
from core.warmup_guard import (
    PREFERRED_GEMINI_WARMUP_MODEL,
    WarmupDedupGuard,
    build_warmup_payload,
    classify_warmup_http_error,
    is_account_eligible_for_warmup,
    is_retired_or_disabled_model,
    pick_bucket_warmup_models,
    verify_warmup_response,
)


class _FakeHTTPResp:
    def __init__(self, status: int, body_obj: dict):
        self.status = status
        self._raw = json.dumps(body_obj).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False


def _write_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


class TestV460WarmupGuard(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = self._tmp.name
        self.mgr = AntigravityPhysicalManager(data_dir=self.data_dir)
        self.accounts_path = os.path.join(self.data_dir, "data", "accounts_hub.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_eligibility_hard_gate_filters_all_blocked_states(self):
        """1. 统一预热资格硬门控过滤 disabled/banned/region_restricted/is_forbidden/validation/无refresh_token"""
        now_ts = 1700000000
        base_acc = {
            "email": "pro@example.com",
            "tier": "PAID_PRO",
            "has_5h": True,
            "refresh_token": "rt_ok",
            "access_token": "at_ok",
            "expiry_timestamp": now_ts + 3600,
            "gemini": {"quota_5h": 1.0, "quota_weekly": 0.9},
        }
        self.assertTrue(is_account_eligible_for_warmup(base_acc, now_ts))

        for flag in ("disabled", "banned", "region_restricted", "is_forbidden", "validation_blocked"):
            bad = dict(base_acc, **{flag: True})
            self.assertFalse(is_account_eligible_for_warmup(bad, now_ts), f"should reject {flag}")

        in_cd = dict(base_acc, validation_cooldown_until=now_ts + 300)
        self.assertFalse(is_account_eligible_for_warmup(in_cd, now_ts))

        expired_cd = dict(base_acc, validation_cooldown_until=now_ts - 1)
        self.assertTrue(is_account_eligible_for_warmup(expired_cd, now_ts))

        no_rt = dict(base_acc)
        no_rt.pop("refresh_token")
        self.assertFalse(is_account_eligible_for_warmup(no_rt, now_ts))

        nested_rt = dict(no_rt, token={"refresh_token": "rt_nested"})
        self.assertTrue(is_account_eligible_for_warmup(nested_rt, now_ts))

        # 手动预热链路同步拦截 banned / is_forbidden / validation_cooldown
        for field, val, expected_status in (
            ("banned", True, "banned"),
            ("is_forbidden", True, "is_forbidden"),
            ("validation_cooldown_until", int(time.time()) + 300, "validation_cooldown"),
        ):
            res = self.mgr.warmup_single_account(dict(base_acc, **{field: val}), warmup_mode="gemini_only")
            self.assertEqual(res["status"], expected_status)

    def test_active_model_validation_and_never_fallback_to_retired_models(self):
        """2a. 保持 gemini-4-hydrogen-sonar 首选, 严禁回退 gemini-3.8-* 或 gemini-2.5-flash-lite"""
        self.assertEqual(
            pick_bucket_warmup_models({"tier": "PAID_PRO"}, "gemini"),
            [PREFERRED_GEMINI_WARMUP_MODEL],
        )
        self.assertTrue(is_retired_or_disabled_model("gemini-3.8-flash-tiered"))
        self.assertTrue(is_retired_or_disabled_model("gemini-2.5-flash-lite"))
        self.assertTrue(is_retired_or_disabled_model("gemini-4-hydrogen-sonar-disabled"))

        # 显式传入已下线或不扣配额模型时必须拒绝
        self.assertEqual(pick_bucket_warmup_models({}, "gemini", model_override="gemini-3.8-flash"), [])
        self.assertEqual(pick_bucket_warmup_models({}, "gemini", model_override="gemini-2.5-flash-lite"), [])

        # 若账号缓存标记目标模型为禁用或未在活跃列表, 返回空列表且不回退旧模
        acc_disabled_model = {"disabled_models": ["gemini-4-hydrogen-sonar"]}
        self.assertEqual(pick_bucket_warmup_models(acc_disabled_model, "gemini"), [])

        acc_models_map = {"models": {"gemini-4-hydrogen-sonar": {"disabled": True}}}
        self.assertEqual(pick_bucket_warmup_models(acc_models_map, "gemini"), [])

        acc_active_without_sonar = {"active_models": ["claude-sonnet-4-6"]}
        self.assertEqual(pick_bucket_warmup_models(acc_active_without_sonar, "gemini"), [])

    def test_bucket_dedup_and_v451_expired_5h_zero_bypass(self):
        """2b. 按 (email, bucket) 去重防重复包, 同时 100% 保留 v4.5.1 过期 5H=0% 放行防线"""
        now_ts = int(time.time())
        guard = WarmupDedupGuard()
        guard.record_sent("dup@example.com", "gemini", now_ts - 60, reset_ts=now_ts + 17940)
        self.assertTrue(guard.is_duplicate("dup@example.com", "gemini", now_ts, reset_ts=now_ts + 17940))
        self.assertFalse(guard.is_duplicate("dup@example.com", "claude", now_ts, reset_ts=now_ts + 17940))
        # 当前 5H 窗口过期后必须放行新一轮预热
        self.assertFalse(guard.is_duplicate("dup@example.com", "gemini", now_ts, reset_ts=now_ts - 10))

        # 端到端: 同一 5H 周期内第二次调用 warmup_single_account 不再发送冗余请求
        email = "dedup_e2e@example.com"
        _write_json(
            self.accounts_path,
            {
                "active_email": email,
                "accounts": {
                    email: {
                        "email": email,
                        "tier": "PAID_PRO",
                        "has_5h": True,
                        "access_token": "at_1",
                        "refresh_token": "rt_1",
                        "expiry_timestamp": now_ts + 3600,
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 0.9, "reset_time_5h": ""},
                    }
                },
            },
        )
        call_count = 0

        def fake_urlopen(req, timeout=12, context=None):
            nonlocal call_count
            call_count += 1
            return _FakeHTTPResp(200, {"response": {"candidates": [{"content": {"parts": [{"text": "hi"}]}}], "usageMetadata": {"totalTokenCount": 3}}})

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            acc_obj = dict(self.mgr.load_hub_accounts()["accounts"][email], email=email)
            r1 = self.mgr.warmup_single_account(acc_obj, force=True, warmup_mode="gemini_only")
            # 模拟内存 dict 尚未同步 warmup_ts 时再次调用, 仍被 (email, bucket) 去重拦截
            stale_acc = dict(self.mgr.load_hub_accounts()["accounts"][email], email=email)
            stale_acc["gemini"].pop("warmup_ts", None)
            stale_acc["gemini"]["reset_time_5h"] = ""
            r2 = self.mgr.warmup_single_account(stale_acc, force=True, warmup_mode="gemini_only")

        self.assertEqual(r1["status"], "success")
        self.assertEqual(r2["status"], "already_active")
        self.assertEqual(call_count, 1)

        # v4.5.1 防线: quota_5h=0.0 且 reset_time_5h 已过期时必须放行预热, 绝不写周重置时间
        past_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts - 60))
        acc_expired_zero = {
            "email": "exp0@example.com",
            "tier": "PAID_PRO",
            "has_5h": True,
            "refresh_token": "rt_exp",
            "gemini": {"quota_5h": 0.0, "quota_weekly": 0.75, "reset_time_5h": past_iso, "reset_time_weekly": ""},
        }
        self.assertEqual(
            self.mgr._account_pending_warmup_buckets(acc_expired_zero, {}, now_ts, warmup_mode="gemini_only"),
            ["gemini"],
        )

    def test_structured_payload_and_strict_200_response_validation(self):
        """3. 官方完整客户端结构化报文与 HTTP 200 真实响应内容严格核验"""
        payload = build_warmup_payload("gemini-4-hydrogen-sonar", project="aicode-consumers")
        self.assertEqual(payload["project"], "aicode-consumers")
        self.assertEqual(payload["model"], "gemini-4-hydrogen-sonar")
        req = payload["request"]
        self.assertTrue(req["sessionId"])
        self.assertNotIn("session_id", req)
        self.assertEqual(req["contents"], [{"role": "user", "parts": [{"text": "Say hi"}]}])
        self.assertEqual(req["generationConfig"], {"temperature": 0, "maxOutputTokens": 1})

        # 空壳或带 error 的 200 JSON 必须判失败
        for bad_body in (
            {},
            {"response": {}},
            {"error": {"message": "bad"}},
            {"response": {"error": "fail"}},
            {"response": {"candidates": [], "usageMetadata": {}}},
        ):
            ok, _, _ = verify_warmup_response(bad_body)
            self.assertFalse(ok)

        ok_c, _, _ = verify_warmup_response({"response": {"candidates": [{"index": 0}]}})
        self.assertTrue(ok_c)

        with patch("urllib.request.urlopen", return_value=_FakeHTTPResp(200, {"response": {}})):
            res = self.mgr.send_real_warmup_ping("at_x", model="gemini-4-hydrogen-sonar")
        self.assertEqual(res["status"], "failed")

    def test_403_and_429_fine_grained_triage(self):
        """4. 预热 403/429 精细分诊: VALIDATION_REQUIRED / UNSUPPORTED_LOCATION / TOS_VIOLATION / 429 不污染周配额"""
        now_ts = int(time.time())
        val_body = json.dumps({
            "error": {
                "code": 403,
                "details": [{
                    "reason": "VALIDATION_REQUIRED",
                    "metadata": {"validation_url": "https://accounts.google.com/verify/123"},
                }],
            }
        })
        c_val = classify_warmup_http_error(403, val_body)
        self.assertEqual(c_val["status"], "validation_blocked")
        self.assertEqual(c_val["validation_url"], "https://accounts.google.com/verify/123")
        self.assertEqual(c_val["cooldown_sec"], 600)

        c_loc = classify_warmup_http_error(403, '{"error":{"details":[{"reason":"UNSUPPORTED_LOCATION"}]}}')
        self.assertEqual(c_loc["status"], "region_restricted")

        c_tos = classify_warmup_http_error(403, '{"error":{"details":[{"reason":"TOS_VIOLATION"}]}}')
        self.assertEqual(c_tos["status"], "banned")

        # 端到端验证 VALIDATION_REQUIRED 写入 10 分钟冷却与 url 且不标永久封禁
        em_val = "val403@example.com"
        em_loc = "loc403@example.com"
        em_tos = "tos403@example.com"
        em_429 = "rl429@example.com"
        _write_json(
            self.accounts_path,
            {
                "active_email": em_val,
                "accounts": {
                    em: {
                        "email": em,
                        "tier": "PAID_PRO",
                        "has_5h": True,
                        "access_token": "at_x",
                        "refresh_token": "rt_x",
                        "expiry_timestamp": now_ts + 3600,
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 0.65, "reset_time_5h": ""},
                    }
                    for em in (em_val, em_loc, em_tos, em_429)
                },
            },
        )

        err_val = urllib.error.HTTPError("https://example.com", 403, "Forbidden", {}, BytesIO(val_body.encode("utf-8")))
        with patch("urllib.request.urlopen", side_effect=err_val):
            res_val = self.mgr.warmup_single_account(dict(self.mgr.load_hub_accounts()["accounts"][em_val], email=em_val), warmup_mode="gemini_only")
        self.assertEqual(res_val["status"], "validation_blocked")
        acc_val_after = self.mgr.load_hub_accounts()["accounts"][em_val]
        self.assertGreaterEqual(acc_val_after["validation_cooldown_until"], now_ts + 590)
        self.assertEqual(acc_val_after["validation_url"], "https://accounts.google.com/verify/123")
        self.assertFalse(acc_val_after.get("banned", False))

        err_loc = urllib.error.HTTPError("https://example.com", 403, "Forbidden", {}, BytesIO(b'{"error":{"details":[{"reason":"UNSUPPORTED_LOCATION"}]}}'))
        with patch("urllib.request.urlopen", side_effect=err_loc):
            res_loc = self.mgr.warmup_single_account(dict(self.mgr.load_hub_accounts()["accounts"][em_loc], email=em_loc), warmup_mode="gemini_only")
        self.assertEqual(res_loc["status"], "region_restricted")
        acc_loc_after = self.mgr.load_hub_accounts()["accounts"][em_loc]
        self.assertTrue(acc_loc_after.get("region_restricted"))
        self.assertFalse(acc_loc_after.get("banned", False))

        err_tos = urllib.error.HTTPError("https://example.com", 403, "Forbidden", {}, BytesIO(b'{"error":{"details":[{"reason":"TOS_VIOLATION"}]}}'))
        with patch("urllib.request.urlopen", side_effect=err_tos):
            res_tos = self.mgr.warmup_single_account(dict(self.mgr.load_hub_accounts()["accounts"][em_tos], email=em_tos), warmup_mode="gemini_only")
        self.assertEqual(res_tos["status"], "banned")
        self.assertTrue(self.mgr.load_hub_accounts()["accounts"][em_tos].get("banned"))

        # 429 即使 Resets in 超过 5h (如 20h0m0s) 也绝不污染 quota_weekly
        err_429 = urllib.error.HTTPError(
            "https://example.com",
            429,
            "Too Many Requests",
            {},
            BytesIO(b'{"error":{"code":429,"message":"Quota reached. Resets in 20h0m0s."}}'),
        )
        with patch("urllib.request.urlopen", side_effect=err_429):
            res_429 = self.mgr.warmup_single_account(dict(self.mgr.load_hub_accounts()["accounts"][em_429], email=em_429), warmup_mode="gemini_only")
        self.assertEqual(res_429["status"], "rate_limited")
        acc_429_after = self.mgr.load_hub_accounts()["accounts"][em_429]
        self.assertAlmostEqual(acc_429_after["gemini"]["quota_weekly"], 0.65)
        self.assertGreaterEqual(self.mgr.load_warmup_schedule()[em_429]["next_warmup_ts"], now_ts + 72000)


if __name__ == "__main__":
    unittest.main()
