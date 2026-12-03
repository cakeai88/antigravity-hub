#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_v460_antiban.py - v4.6.0 反风控指纹对齐、错峰抖动、403 分诊、快照防覆盖与精准刷新单测
"""

import io
import json
import os
import plistlib
import random
import shutil
import struct
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest.mock import patch

from core import antiban, platform_utils
import hub.server as hub_server


def _build_synthetic_asar(files: dict) -> bytes:
    """构造最小化合法 Electron app.asar 二进制归档用于单测。"""
    header_files = {}
    chunks = []
    offset = 0
    for name, content in files.items():
        header_files[name] = {"offset": str(offset), "size": len(content)}
        chunks.append(content)
        offset += len(content)

    header_json = json.dumps({"files": header_files}).encode("utf-8")
    pad_len = (4 - (len(header_json) % 4)) % 4
    header_padded = header_json + (b"\x00" * pad_len)
    header_pickle_size = 8 + len(header_padded)
    prefix = struct.pack("<IIII", 4, header_pickle_size, header_pickle_size - 4, len(header_json))
    return prefix + header_padded + b"".join(chunks)


class TestV460Antiban(unittest.TestCase):
    def setUp(self):
        antiban.clear_fingerprint_cache()
        self.tmp_dir = tempfile.mkdtemp(prefix="v460_antiban_test_")
        os.environ["ANTIGRAVITY_FAST_TEST"] = "1"

    def tearDown(self):
        antiban.clear_fingerprint_cache()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    # 1. 本机官方客户端 (version, cl) 动态 User-Agent 指纹对齐
    def test_detect_fingerprint_from_unpacked_product_json(self):
        app_dir = os.path.join(self.tmp_dir, "Antigravity")
        res_app = os.path.join(app_dir, "resources", "app")
        os.makedirs(res_app, exist_ok=True)
        with open(os.path.join(res_app, "product.json"), "w", encoding="utf-8") as f:
            json.dump({"version": "2.38.1", "cl": "987654321"}, f)

        with patch.object(sys, "platform", "linux"):
            ver, cl = antiban.detect_official_client_fingerprint(
                linux_app_dir=app_dir, mac_app_dir=os.path.join(self.tmp_dir, "missing.app"), force_refresh=True
            )
        self.assertEqual((ver, cl), ("2.38.1", "987654321"))
        ua = antiban.format_client_user_agent(ver, cl)
        self.assertTrue(ua.startswith("antigravity/2.38.1 "))

    def test_detect_fingerprint_from_asar_and_fallback(self):
        app_dir = os.path.join(self.tmp_dir, "AntigravityAsar")
        res_dir = os.path.join(app_dir, "resources")
        os.makedirs(res_dir, exist_ok=True)
        pkg_bytes = json.dumps({"name": "antigravity", "version": "2.37.2", "cl": "555111"}).encode("utf-8")
        with open(os.path.join(res_dir, "app.asar"), "wb") as f:
            f.write(_build_synthetic_asar({"package.json": pkg_bytes}))

        with patch.object(sys, "platform", "linux"):
            ver, cl = antiban.detect_official_client_fingerprint(
                linux_app_dir=app_dir, mac_app_dir=os.path.join(self.tmp_dir, "missing.app"), force_refresh=True
            )
        self.assertEqual((ver, cl), ("2.37.2", "555111"))

        # 缺失安装目录时优雅回退至官方稳态基准 2.36.0
        fb_ver, fb_cl = antiban.detect_official_client_fingerprint(
            linux_app_dir=os.path.join(self.tmp_dir, "nope"),
            mac_app_dir=os.path.join(self.tmp_dir, "nope.app"),
            force_refresh=True,
        )
        self.assertEqual((fb_ver, fb_cl), ("2.36.0", ""))

    def test_detect_fingerprint_macos_plist_and_singleton_cache(self):
        mac_app = os.path.join(self.tmp_dir, "Antigravity.app")
        contents_dir = os.path.join(mac_app, "Contents")
        os.makedirs(contents_dir, exist_ok=True)
        with open(os.path.join(contents_dir, "Info.plist"), "wb") as f:
            plistlib.dump({"CFBundleShortVersionString": "2.39.0", "AntigravityCL": "777888"}, f)

        with patch.object(sys, "platform", "darwin"):
            ver, cl = antiban.detect_official_client_fingerprint(
                linux_app_dir=os.path.join(self.tmp_dir, "nope"),
                mac_app_dir=mac_app,
                force_refresh=True,
            )
            self.assertEqual((ver, cl), ("2.39.0", "777888"))

        # 单例缓存校验
        with patch.object(antiban, "_probe_app_resources_dir", return_value=("2.99.9", "111")) as mock_probe:
            first = platform_utils.get_official_client_fingerprint()
            second = platform_utils.get_official_client_fingerprint()
            self.assertEqual(first, second)
            self.assertEqual(mock_probe.call_count, 1)

        ua = platform_utils.get_client_platform_user_agent()
        self.assertIn("antigravity/", ua)
        self.assertNotIn("2.34.0", ua)
        self.assertNotIn("AntigravityHub/2.1", hub_server.NATIVE_OAUTH_USER_AGENT)

    # 2. 多账号批量刷新与 Token 续签随机错峰抖动
    def test_compute_refresh_slot_delays_ms(self):
        self.assertEqual(antiban.compute_refresh_slot_delays_ms(0, 2), [])
        self.assertEqual(antiban.compute_refresh_slot_delays_ms(1, 2), [0])

        rng = random.Random(42)
        delays = antiban.compute_refresh_slot_delays_ms(4, max_concurrency=2, rng=rng)
        self.assertEqual(len(delays), 4)
        for idx, d in enumerate(delays):
            slot = idx % 2
            self.assertGreaterEqual(d, 250 * slot)
            self.assertLessEqual(d, 250 * slot + 250 + 350)

        self.assertEqual(antiban.compute_token_refresh_jitter_sec(1), 0.0)
        j = antiban.compute_token_refresh_jitter_sec(3, rng=random.Random(7))
        self.assertGreaterEqual(j, 0.05)
        self.assertLessEqual(j, 0.35)

    # 3. 403 精细分诊与 10 分钟临时验证冷却
    def test_classify_403_body_priority(self):
        # 1) location_unsupported 优先且不标永久封禁
        res_loc = antiban.classify_403_body(
            json.dumps({"error": {"details": [{"reason": "UNSUPPORTED_LOCATION"}], "message": "not available in your country"}})
        )
        self.assertEqual(res_loc["kind"], "location_unsupported")
        self.assertFalse(res_loc["permanent_ban"])

        # 2) tos_banned 高置信封禁
        res_tos = antiban.classify_403_body('{"error": {"status": "PERMISSION_DENIED", "details": [{"reason": "TOS_VIOLATION"}]}}')
        self.assertEqual(res_tos["kind"], "tos_banned")
        self.assertTrue(res_tos["permanent_ban"])

        # 3) validation_required 提取 validation_url 并返回 600s 冷却
        res_val = antiban.classify_403_body(
            json.dumps({
                "error": {
                    "details": [
                        {"reason": "VALIDATION_REQUIRED", "metadata": {"validation_url": "https://accounts.google.com/v?t=abc"}}
                    ]
                }
            })
        )
        self.assertEqual(res_val["kind"], "validation_required")
        self.assertEqual(res_val["validation_url"], "https://accounts.google.com/v?t=abc")
        self.assertEqual(res_val["cooldown_sec"], 600)
        self.assertFalse(res_val["permanent_ban"])

        # 4) ineligible
        res_inelig = antiban.classify_403_body('{"error": {"message": "SUBSCRIPTION_REQUIRED"}}')
        self.assertEqual(res_inelig["kind"], "ineligible")
        self.assertFalse(res_inelig["permanent_ban"])

        # 5) generic_403
        res_gen = antiban.classify_403_body('{"error": {"message": "Forbidden"}}')
        self.assertEqual(res_gen["kind"], "generic_403")
        self.assertFalse(res_gen["permanent_ban"])

    def test_hub_engine_403_triage_and_validation_cooldown(self):
        hub_file = os.path.join(self.tmp_dir, "accounts_hub.json")
        with patch.object(hub_server, "HUB_DIR", self.tmp_dir), \
             patch.object(hub_server, "ACCOUNTS_HUB_FILE", hub_file):
            eng = hub_server.HubEngine()
            acc = {
                "id": "acc_val_1",
                "email": "val@example.com",
                "access_token": "at_1",
                "refresh_token": "rt_1",
                "expires_at": int(time.time()) + 3600,
            }

            err_payload = json.dumps({
                "error": {
                    "details": [
                        {"reason": "VALIDATION_REQUIRED", "metadata": {"validation_url": "https://accounts.google.com/verify"}}
                    ]
                }
            }).encode("utf-8")

            def _raise_403(*args, **kwargs):
                raise urllib.error.HTTPError(
                    hub_server.QUOTA_ENDPOINT, 403, "Forbidden", {}, io.BytesIO(err_payload)
                )

            with patch.object(hub_server.urllib.request, "urlopen", side_effect=_raise_403), \
                 patch.object(eng, "_sync_antigravity_tools_cache"):
                ok1 = eng.refresh_single_account_quota("val@example.com", acc)
                self.assertFalse(ok1)
                self.assertTrue(acc["validation_blocked"])
                self.assertEqual(acc["validation_url"], "https://accounts.google.com/verify")
                self.assertGreater(acc["validation_cooldown_until"], int(time.time()) + 500)

            # 冷却期内再次调用不得反复请求 Google
            with patch.object(eng, "fetch_live_quota") as mock_fetch:
                ok2 = eng.refresh_single_account_quota("val@example.com", acc)
                self.assertFalse(ok2)
                mock_fetch.assert_not_called()

            # UNSUPPORTED_LOCATION 不标永久封禁
            acc_loc = {
                "id": "acc_loc_1",
                "email": "loc@example.com",
                "access_token": "at_loc",
                "refresh_token": "rt_loc",
                "expires_at": int(time.time()) + 3600,
            }
            loc_payload = json.dumps({"error": {"details": [{"reason": "UNSUPPORTED_LOCATION"}]}}).encode("utf-8")

            def _raise_loc(*args, **kwargs):
                raise urllib.error.HTTPError(
                    hub_server.QUOTA_ENDPOINT, 403, "Forbidden", {}, io.BytesIO(loc_payload)
                )

            with patch.object(hub_server.urllib.request, "urlopen", side_effect=_raise_loc):
                ok_loc = eng.refresh_single_account_quota("loc@example.com", acc_loc)
                self.assertFalse(ok_loc)
                self.assertTrue(acc_loc.get("region_restricted"))
                self.assertFalse(bool(acc_loc.get("banned")))

    # 4. 防旧/已过期配额快照覆盖新桶
    def test_should_accept_quota_snapshot_and_engine_guard(self):
        now_ts = 1_800_000_000.0
        future_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 7200))
        newer_future_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts + 14400))
        expired_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts - 600))

        # 较旧且已过期的快照不得覆盖有效未来桶
        self.assertFalse(
            antiban.should_accept_quota_snapshot(future_iso, expired_iso, now_ts - 5, now_ts - 20, now_ts)
        )
        self.assertFalse(
            antiban.should_accept_quota_snapshot(future_iso, expired_iso, 0, 0, now_ts)
        )
        # 更新的有效未来桶必须放行
        self.assertTrue(
            antiban.should_accept_quota_snapshot(future_iso, newer_future_iso, now_ts - 10, now_ts, now_ts)
        )
        # 原桶已过期时接受新有效桶
        self.assertTrue(
            antiban.should_accept_quota_snapshot(expired_iso, future_iso, now_ts - 100, now_ts, now_ts)
        )

        # HubEngine 集成防覆盖核验
        hub_file = os.path.join(self.tmp_dir, "accounts_hub.json")
        with patch.object(hub_server, "HUB_DIR", self.tmp_dir), \
             patch.object(hub_server, "ACCOUNTS_HUB_FILE", hub_file):
            eng = hub_server.HubEngine()
            now_ep = int(time.time())
            valid_5h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ep + 10800))
            stale_5h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ep - 1800))
            acc = {
                "id": "snap_1",
                "email": "snap@example.com",
                "access_token": "at_snap",
                "refresh_token": "rt_snap",
                "expires_at": now_ep + 3600,
                "last_refreshed_ts": now_ep - 5,
                "gemini": {"quota_5h": 0.9, "quota_weekly": 0.8, "reset_time_5h": valid_5h},
                "claude": {"quota_5h": 0.9, "quota_weekly": 0.8, "reset_time_5h": valid_5h},
                "_region_checked_ts": now_ep,
            }
            with patch.object(
                eng,
                "fetch_live_quota",
                return_value=(
                    {"gemini-5h": 0.1, "gemini-weekly": 0.8, "3p-5h": 0.9, "3p-weekly": 0.8},
                    {"gemini-5h": stale_5h},
                    None,
                ),
            ), patch.object(
                eng,
                "fetch_model_matrix_and_quotas",
                return_value={"ok": True, "claude_version": "4.6", "claude_models": ["claude-sonnet-4-6"], "claude_disabled": False, "has_hydrogen": False},
            ), patch.object(eng, "_sync_antigravity_tools_cache"):
                ok = eng.refresh_single_account_quota("snap@example.com", acc)
                self.assertTrue(ok)
                # 过期 gemini-5h 快照被拦截，保留原有效桶
                self.assertEqual(acc["gemini"]["quota_5h"], 0.9)
                self.assertEqual(acc["gemini"]["reset_time_5h"], valid_5h)

    # 5. 预热后精准按邮箱子集刷新
    def test_refresh_accounts_by_emails_subset_only(self):
        hub_file = os.path.join(self.tmp_dir, "accounts_hub.json")
        seed = {
            "active_email": "a@example.com",
            "accounts": {
                "a@example.com": {"id": "1", "email": "a@example.com", "refresh_token": "rt1"},
                "b@example.com": {"id": "2", "email": "b@example.com", "refresh_token": "rt2"},
                "c@example.com": {"id": "3", "email": "c@example.com", "refresh_token": "rt3"},
            },
        }
        with open(hub_file, "w", encoding="utf-8") as f:
            json.dump(seed, f)

        with patch.object(hub_server, "HUB_DIR", self.tmp_dir), \
             patch.object(hub_server, "ACCOUNTS_HUB_FILE", hub_file):
            eng = hub_server.HubEngine()
            refreshed_calls = []

            def _fake_refresh(em, acc, probe_meta=False):
                refreshed_calls.append(em)
                return True

            with patch.object(eng, "refresh_single_account_quota", side_effect=_fake_refresh):
                cnt = eng.refresh_accounts_by_emails(["a@example.com", "B@EXAMPLE.COM", "a@example.com"])
                self.assertEqual(cnt, 2)
                self.assertEqual(set(refreshed_calls), {"a@example.com", "b@example.com"})
                self.assertNotIn("c@example.com", refreshed_calls)


if __name__ == "__main__":
    unittest.main()
