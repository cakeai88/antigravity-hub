#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/conftest.py: pytest 顶层沙箱隔离配置

在任何 hub 或 core 模块被导入之前，强制将 HOME、ANTIGRAVITY_HUB_DIR、
XDG_CONFIG_HOME 与 XDG_DATA_HOME 重定向至独立临时目录，避免测试污染真实用户目录。
"""

import atexit
import os
import pwd
import shutil
import tempfile

import pytest

_REAL_USER_HOME = pwd.getpwuid(os.getuid()).pw_dir
_TEST_SANDBOX_ROOT = tempfile.mkdtemp(prefix="aghub_pytest_")
atexit.register(shutil.rmtree, _TEST_SANDBOX_ROOT, True)

os.environ["HOME"] = _TEST_SANDBOX_ROOT
os.environ["ANTIGRAVITY_HUB_DIR"] = os.path.join(_TEST_SANDBOX_ROOT, ".antigravity_hub")
os.environ["XDG_CONFIG_HOME"] = os.path.join(_TEST_SANDBOX_ROOT, ".config")
os.environ["XDG_DATA_HOME"] = os.path.join(_TEST_SANDBOX_ROOT, ".local", "share")

for _subdir in (
    os.path.join(_TEST_SANDBOX_ROOT, ".antigravity_hub", "data"),
    os.path.join(_TEST_SANDBOX_ROOT, ".antigravity_tools", "accounts"),
    os.path.join(_TEST_SANDBOX_ROOT, ".gemini"),
):
    os.makedirs(_subdir, exist_ok=True)


@pytest.fixture(autouse=True)
def _isolate_v243_unified_sync_flags():
    """确保测试用例之间不互相泄露 v243 同步开关文件与环境变量。"""
    def _cleanup() -> None:
        os.environ.pop("ANTIGRAVITY_V243_UNIFIED_SYNC", None)
        hub_dir = os.environ.get("ANTIGRAVITY_HUB_DIR") or os.path.join(
            _TEST_SANDBOX_ROOT, ".antigravity_hub"
        )
        flag_path = os.path.join(hub_dir, "DISABLE_V243_UNIFIED_SYNC")
        try:
            if os.path.exists(flag_path):
                os.remove(flag_path)
        except OSError:
            pass

    _cleanup()
    yield
    _cleanup()
