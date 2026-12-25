#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v5.9.4 网络直连、守护进程发现、配额轮换冷却与预热选型回归测试。

纯标准库与 unittest 实现，零真实网络请求、零系统 Keychain 调用、零触碰真实 HOME 目录。
"""

import builtins
import errno
import inspect
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.credential_contract import build_direct_opener, direct_urlopen
from core.ls_discovery import find_live_daemon_entries
import core.rotator as rotator_mod
from core.rotator import AntigravityQuotaRotator, _parse_reset_ts
from core.warmup_guard import select_gemini_warmup_model

class TestDirectOpenerAndUrlopen(unittest.TestCase):
    """用例 1：验证 build_direct_opener 强制直连以及 direct_urlopen 的 mock 回退行为。"""

    def test_build_direct_opener_contains_empty_proxy_handler(self) -> None:
        env_with_proxies = {
            "HTTP_PROXY": "http://127.0.0.1:7890",
            "HTTPS_PROXY": "http://127.0.0.1:7890",
            "ALL_PROXY": "socks5://127.0.0.1:7891",
            "http_proxy": "http://127.0.0.1:7890",
            "https_proxy": "http://127.0.0.1:7890",
        }
        captured_proxies = []
        real_proxy_handler = urllib.request.ProxyHandler

        class SpyProxyHandler(real_proxy_handler):
            def __init__(self, proxies=None):
                super().__init__(proxies)
                captured_proxies.append(dict(self.proxies))

        with mock.patch.dict(os.environ, env_with_proxies, clear=False):
            default_opener = urllib.request.build_opener()
            default_proxy_handlers = [
                h for h in default_opener.handlers if isinstance(h, real_proxy_handler)
            ]
            self.assertTrue(default_proxy_handlers and any(h.proxies for h in default_proxy_handlers))
            with mock.patch.object(urllib.request, "ProxyHandler", SpyProxyHandler):
                opener = build_direct_opener()

        self.assertIsInstance(opener, urllib.request.OpenerDirector)
        self.assertEqual(captured_proxies, [{}], "build_direct_opener 必须显式构造空 ProxyHandler({})")
        for handler in opener.handlers:
            if isinstance(handler, real_proxy_handler):
                self.assertEqual(handler.proxies, {})

    def test_direct_urlopen_falls_back_to_mocked_urlopen(self) -> None:
        fake_resp = mock.MagicMock()
        fake_resp.status = 200
        fake_resp.read.return_value = b'{"status":"ok"}'
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.__exit__.return_value = False

        req = urllib.request.Request("https://example.invalid/oauth2/token", method="POST")

        with mock.patch("urllib.request.urlopen", return_value=fake_resp) as mock_urlopen, mock.patch.object(
            urllib.request.OpenerDirector,
            "open",
            side_effect=AssertionError("urllib.request.urlopen 被 mock 时不应继续走 OpenerDirector.open"),
        ):
            result = direct_urlopen(req, timeout=7)

        self.assertIs(result, fake_resp)
        mock_urlopen.assert_called_once()
        call_args, call_kwargs = mock_urlopen.call_args
        self.assertIs(call_args[0], req)
        self.assertEqual(call_kwargs.get("timeout"), 7)

    def test_direct_urlopen_passes_data_when_mocked(self) -> None:
        fake_resp = mock.MagicMock()
        payload = b"grant_type=refresh_token"
        req = urllib.request.Request("https://example.invalid/token", data=payload, method="POST")

        with mock.patch("urllib.request.urlopen", return_value=fake_resp) as mock_urlopen:
            result = direct_urlopen(req, timeout=5)

        self.assertIs(result, fake_resp)
        mock_urlopen.assert_called_once()
        call_args, call_kwargs = mock_urlopen.call_args
        self.assertIs(call_args[0], req)
        self.assertEqual(call_args[0].data, payload)
        self.assertEqual(call_kwargs.get("timeout"), 5)

class TestFindLiveDaemonEntries(unittest.TestCase):
    """用例 2：验证残留 hub 文件过滤、僵尸态排除、主实例选主与陈旧 ESRCH 惰性清理。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_home = self._tmp.name
        self.daemon_dir = os.path.join(self.tmp_home, "daemon")
        os.makedirs(self.daemon_dir, exist_ok=True)
        self._env_patch = mock.patch.dict(os.environ, {"HOME": self.tmp_home}, clear=False)
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()
        self._tmp.cleanup()

    def _write_daemon_json(self, filename: str, payload: dict, mtime: float) -> str:
        path = os.path.join(self.daemon_dir, filename)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        os.utime(path, (mtime, mtime))
        return path

    def test_filters_dead_and_zombie_sorts_primary_and_cleans_stale_esrch(self) -> None:
        now = time.time()

        dead_stale_pid = 999999
        dead_fresh_pid = 999998
        zombie_pid = 555551
        ls_live_pid = 555552
        hub_live_older_pid = 555553
        hub_live_newer_pid = 555554

        dead_stale_path = self._write_daemon_json(
            "hub_dead_stale.json",
            {"pid": dead_stale_pid, "httpPort": 41001, "csrfToken": "tok_dead_stale"},
            mtime=now - 600.0,
        )
        dead_fresh_path = self._write_daemon_json(
            "hub_dead_fresh.json",
            {"pid": dead_fresh_pid, "httpPort": 41002, "csrfToken": "tok_dead_fresh"},
            mtime=now - 30.0,
        )
        zombie_path = self._write_daemon_json(
            "hub_zombie.json",
            {"pid": zombie_pid, "httpPort": 41003, "csrfToken": "tok_zombie"},
            mtime=now - 5.0,
        )
        ls_live_path = self._write_daemon_json(
            "ls_live_newest.json",
            {"pid": ls_live_pid, "httpPort": 41004, "csrfToken": "tok_ls_live"},
            mtime=now - 1.0,
        )
        hub_older_path = self._write_daemon_json(
            "hub_live_older.json",
            {"pid": hub_live_older_pid, "httpPort": 41005, "csrfToken": "tok_hub_older"},
            mtime=now - 120.0,
        )
        hub_newer_path = self._write_daemon_json(
            "hub_live_newer.json",
            {"pid": hub_live_newer_pid, "httpPort": 41006, "csrfToken": "tok_hub_newer"},
            mtime=now - 10.0,
        )

        alive_pids = {zombie_pid, ls_live_pid, hub_live_older_pid, hub_live_newer_pid}

        def fake_kill(pid: int, sig: int) -> None:
            if pid in alive_pids:
                return None
            raise ProcessLookupError(errno.ESRCH, "No such process")

        def fake_subprocess_run(cmd, *args, **kwargs):
            parts = [str(item) for item in cmd]
            joined = " ".join(parts).lower()
            target_pid = None
            for cand in (zombie_pid, ls_live_pid, hub_live_older_pid, hub_live_newer_pid):
                if str(cand) in parts:
                    target_pid = cand
                    break

            if target_pid is None:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

            is_state_query = ("stat=" in joined) or ("state=" in joined) or ("stat" in joined and "command" not in joined)
            if target_pid == zombie_pid:
                if is_state_query:
                    return subprocess.CompletedProcess(cmd, 0, stdout="Z+\n", stderr="")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            if is_state_query:
                return subprocess.CompletedProcess(cmd, 0, stdout="S\n", stderr="")
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="/Applications/Antigravity.app/Contents/MacOS/language_server\n",
                stderr="",
            )

        real_open = builtins.open

        def fake_open(file, mode="r", *args, **kwargs):
            if isinstance(file, str) and file.startswith("/proc/"):
                is_binary = "b" in mode
                if file == f"/proc/{zombie_pid}/stat":
                    text = f"{zombie_pid} (language_server) Z 1 1 1 0 -1\n"
                    return io.BytesIO(text.encode("utf-8")) if is_binary else io.StringIO(text)
                if file == f"/proc/{zombie_pid}/status":
                    text = "Name:\tlanguage_server\nState:\tZ (zombie)\n"
                    return io.BytesIO(text.encode("utf-8")) if is_binary else io.StringIO(text)
                if file == f"/proc/{zombie_pid}/cmdline":
                    return io.BytesIO(b"") if is_binary else io.StringIO("")
                for live_pid in (ls_live_pid, hub_live_older_pid, hub_live_newer_pid):
                    if file == f"/proc/{live_pid}/stat":
                        text = f"{live_pid} (language_server) S 1 1 1 0 -1\n"
                        return io.BytesIO(text.encode("utf-8")) if is_binary else io.StringIO(text)
                    if file == f"/proc/{live_pid}/status":
                        text = "Name:\tlanguage_server\nState:\tS (sleeping)\n"
                        return io.BytesIO(text.encode("utf-8")) if is_binary else io.StringIO(text)
                    if file == f"/proc/{live_pid}/cmdline":
                        raw = b"/opt/antigravity/language_server\x00"
                        return io.BytesIO(raw) if is_binary else io.StringIO("/opt/antigravity/language_server")
                raise FileNotFoundError(errno.ENOENT, "No such file or directory", file)
            return real_open(file, mode, *args, **kwargs)

        with mock.patch("os.kill", side_effect=fake_kill), mock.patch(
            "subprocess.run", side_effect=fake_subprocess_run
        ), mock.patch("builtins.open", side_effect=fake_open):
            entries = find_live_daemon_entries(daemon_dir=self.daemon_dir)

        returned_pids = [entry["pid"] for entry in entries]
        returned_names = [entry["_filename"] for entry in entries]

        self.assertEqual(
            returned_pids,
            [hub_live_newer_pid, hub_live_older_pid, ls_live_pid],
        )
        self.assertEqual(
            returned_names,
            ["hub_live_newer.json", "hub_live_older.json", "ls_live_newest.json"],
        )
        self.assertNotIn(dead_stale_pid, returned_pids)
        self.assertNotIn(dead_fresh_pid, returned_pids)
        self.assertNotIn(zombie_pid, returned_pids)

        self.assertFalse(
            os.path.exists(dead_stale_path),
            "确认 ESRCH 且超过 300s 的陈旧 hub 文件应被安全惰性清理",
        )
        self.assertTrue(
            os.path.exists(dead_fresh_path),
            "未超过 300s 的死 PID hub 文件不应被提前删除",
        )
        self.assertTrue(os.path.exists(zombie_path))
        self.assertTrue(os.path.exists(hub_newer_path))
        self.assertTrue(os.path.exists(hub_older_path))
        self.assertTrue(os.path.exists(ls_live_path))

class TestParseResetTs(unittest.TestCase):
    """用例 3：验证 _parse_reset_ts 在 now_ts=0.0 时正确返回已过期 ISO 的真实时间戳。"""

    def test_expired_iso_utc_returns_timestamp_less_than_now(self) -> None:
        raw_iso = "2025-01-15T08:30:00Z"
        expected_ts = datetime(2025, 1, 15, 8, 30, 0, tzinfo=timezone.utc).timestamp()

        parsed = _parse_reset_ts(raw_iso, now_ts=0.0)

        self.assertTrue(math.isfinite(parsed))
        self.assertLess(parsed, time.time())
        self.assertAlmostEqual(parsed, expected_ts, places=3)

    def test_expired_iso_with_offset_returns_exact_utc_epoch(self) -> None:
        raw_iso = "2025-06-01T12:00:00+08:00"
        expected_ts = datetime(2025, 6, 1, 4, 0, 0, tzinfo=timezone.utc).timestamp()

        parsed = _parse_reset_ts(raw_iso, now_ts=0.0)

        self.assertTrue(math.isfinite(parsed))
        self.assertLess(parsed, time.time())
        self.assertAlmostEqual(parsed, expected_ts, places=3)

    def test_invalid_or_missing_iso_still_returns_inf(self) -> None:
        self.assertTrue(math.isinf(_parse_reset_ts("", now_ts=0.0)))
        self.assertTrue(math.isinf(_parse_reset_ts(None, now_ts=0.0)))
        self.assertTrue(math.isinf(_parse_reset_ts("invalid-iso-text", now_ts=0.0)))

class TestRotatorCooldownPersistence(unittest.TestCase):
    """用例 4：验证 AntigravityQuotaRotator 冷却映射持久化与重启过滤逻辑。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_home = self._tmp.name
        self.data_dir = os.path.join(self.tmp_home, "hub_data")
        os.makedirs(self.data_dir, exist_ok=True)
        self._env_patch = mock.patch.dict(os.environ, {"HOME": self.tmp_home}, clear=False)
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()
        self._tmp.cleanup()

    def _build_rotator(self) -> AntigravityQuotaRotator:
        sig = inspect.signature(AntigravityQuotaRotator.__init__)
        kwargs = {}
        for name, param in list(sig.parameters.items())[1:]:
            if name == "data_dir":
                kwargs[name] = self.data_dir
            elif name in ("cooldown_path", "cooldowns_path"):
                kwargs[name] = os.path.join(self.data_dir, "rotator_cooldowns.json")
            elif param.default is inspect.Parameter.empty and param.kind in (
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            ):
                kwargs[name] = mock.MagicMock()
        return AntigravityQuotaRotator(**kwargs)

    @staticmethod
    def _extract_expire_ts(value) -> float:
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, dict):
            for key in ("until", "expires_at", "expire_ts", "cooldown_until", "ts"):
                if key in value:
                    return float(value[key])
        raise AssertionError(f"无法识别的冷却时间戳结构: {value!r}")

    def test_exhausted_cooldown_map_persists_and_filters_on_restart(self) -> None:
        cooldown_file = os.path.join(self.data_dir, "rotator_cooldowns.json")
        now = time.time()
        active_key = "active_acct@example.com"
        expired_key = "expired_acct@example.com"
        future_ts = now + 1800.0
        past_ts = now - 120.0

        patch_targets = {}
        for attr in ("DATA_DIR", "HUB_DATA_DIR"):
            if hasattr(rotator_mod, attr):
                patch_targets[attr] = self.data_dir
        for attr in ("ROTATOR_COOLDOWNS_PATH", "COOLDOWN_STATE_PATH"):
            if hasattr(rotator_mod, attr):
                patch_targets[attr] = cooldown_file

        with mock.patch.multiple(rotator_mod, **patch_targets):
            rotator_first = self._build_rotator()
            rotator_first.exhausted_cooldown_map[active_key] = future_ts
            rotator_first.exhausted_cooldown_map[expired_key] = past_ts

            save_fn = None
            for method_name in (
                "_save_cooldowns",
                "save_cooldowns",
                "_persist_cooldowns",
                "_save_exhausted_cooldowns",
                "_save_cooldown_map",
            ):
                candidate = getattr(rotator_first, method_name, None)
                if callable(candidate):
                    save_fn = candidate
                    break

            self.assertIsNotNone(
                save_fn,
                "AntigravityQuotaRotator 必须提供冷却映射持久化方法",
            )
            save_fn()

            self.assertTrue(
                os.path.isfile(cooldown_file),
                f"持久化文件应生成于 {cooldown_file}",
            )
            with open(cooldown_file, "r", encoding="utf-8") as fh:
                persisted = json.load(fh)
            self.assertIsInstance(persisted, dict)

            with open(cooldown_file, "w", encoding="utf-8") as fh:
                json.dump({active_key: future_ts, expired_key: past_ts}, fh)

            rotator_restarted = self._build_rotator()

        self.assertIn(active_key, rotator_restarted.exhausted_cooldown_map)
        self.assertAlmostEqual(
            self._extract_expire_ts(rotator_restarted.exhausted_cooldown_map[active_key]),
            future_ts,
            delta=1.0,
        )
        self.assertNotIn(expired_key, rotator_restarted.exhausted_cooldown_map)

class TestSelectGeminiWarmupModel(unittest.TestCase):
    """用例 5：验证 select_gemini_warmup_model 挑选现役轻量模型且不返回已下线模型。"""

    RETIRED_MODEL = "gemini-4-hydrogen-sonar"

    def test_selects_lightweight_model_from_active_catalog(self) -> None:
        active_models = [
            "claude-opus-4-6",
            "claude-sonnet-4-6",
            "gemini-2.5-pro",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
        ]

        selected = select_gemini_warmup_model(active_models)

        self.assertIn(selected, active_models)
        self.assertNotEqual(selected, self.RETIRED_MODEL)
        self.assertIn("gemini", selected.lower())
        self.assertTrue(
            ("flash" in selected.lower()) or ("lite" in selected.lower()),
            f"期望优先选择轻量 Gemini 模型，实际返回: {selected}",
        )

    def test_never_returns_retired_model_when_absent_from_catalog(self) -> None:
        pro_only_catalog = ["claude-sonnet-4-6", "gemini-2.5-pro"]
        selected_pro = select_gemini_warmup_model(pro_only_catalog)
        self.assertNotEqual(selected_pro, self.RETIRED_MODEL)
        self.assertIn(selected_pro, pro_only_catalog)

        non_gemini_catalog = ["claude-sonnet-4-6", "claude-opus-4-6"]
        selected_non_gemini = select_gemini_warmup_model(non_gemini_catalog)
        self.assertNotEqual(selected_non_gemini, self.RETIRED_MODEL)

        selected_empty = select_gemini_warmup_model([])
        self.assertNotEqual(selected_empty, self.RETIRED_MODEL)

if __name__ == "__main__":
    unittest.main()
