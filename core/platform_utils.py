#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/platform_utils.py - 宿主机官方客户端指纹与跨平台 User-Agent 适配层
=========================================================================
封装 core/antiban.py 的动态客户端 (version, cl) 提取能力，向 Hub 与外部模块
提供统一的 get_client_platform_user_agent() 入口。
"""

from typing import Tuple

from core.antiban import (
    DEFAULT_OFFICIAL_VERSION,
    clear_fingerprint_cache,
    detect_official_client_fingerprint,
    format_client_user_agent,
)


def get_official_client_fingerprint(
    linux_app_dir: str = "/opt/Antigravity",
    mac_app_dir: str = "/Applications/Antigravity.app",
    force_refresh: bool = False,
) -> Tuple[str, str]:
    """返回本机官方 Antigravity 客户端的 (version, cl) 二元组。"""
    return detect_official_client_fingerprint(
        linux_app_dir=linux_app_dir,
        mac_app_dir=mac_app_dir,
        force_refresh=force_refresh,
    )


def get_client_platform_user_agent() -> str:
    """生成与本机官方客户端版本及系统架构对齐的统一 User-Agent。"""
    version, cl = detect_official_client_fingerprint()
    return format_client_user_agent(version or DEFAULT_OFFICIAL_VERSION, cl)


__all__ = [
    "clear_fingerprint_cache",
    "get_client_platform_user_agent",
    "get_official_client_fingerprint",
]
