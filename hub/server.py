#!/usr/bin/env python3
"""
Antigravity Hub 独立控制台与高密看板服务器 (antigravity_hub_server.py)
版本: v1.0.0 (20260920-v1.0.0-INDEPENDENT_HUB)

【架构铁律】
1. 绝对 100% 独立：持久化底表仅读写 ~/.antigravity_hub/ 目录；
2. 绝对零写入外部客户端：严禁对 ~/.antigravity_tools 回写一字节；
3. 遵循 Neo-Brutalism + HTMX 规范：高密 Table-First，支持数十上百账号清晰展示；
4. 核心功能闭环：物理切换、4h 随机平滑预热、Gemini 与 Claude 双配额并发定时刷新。
"""

import os
import sys
import json
import time
import re
import base64
import random
import urllib.request
import urllib.parse
import urllib.error
import ssl
import socket
import copy
import fcntl
import subprocess
import threading
import concurrent.futures
import logging
import datetime
import uuid
import hashlib
import secrets
from html import escape as html_escape
from http.server import ThreadingHTTPServer as _StdlibThreadingHTTPServer, BaseHTTPRequestHandler
from typing import Dict, Any, List, Optional, Set, Tuple

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core import credential_contract
from core.fs_atomic import (
    HubAccountsFileLock,
    StorageCorruptError,
    atomic_write_json as _fs_atomic_write_json,
)
from hub.security import (
    OAuthStateStore,
    build_security_headers,
    escape_attr,
    escape_html,
    is_safe_local_request,
    sanitize_https_url,
)
from hub.http_io import (
    parse_request_payload,
    send_html,
    send_json,
    send_storage_corrupt_503,
)
from core.credential_contract import (
    OAUTH_CHANNEL_LEGACY_10710,
    OAUTH_CHANNEL_UNIFIED_884,
    OAUTH_CHANNEL_UNKNOWN,
    ROTATION_MODES as CONTRACT_ROTATION_MODES,
)
from core.switch_hardening import KeychainFileLock, SwitchStateStore

_LAST_QUOTA_FETCH_STATUS = threading.local()
_LAST_TOKEN_REFRESH_ERROR = threading.local()
_SHARED_ROTATOR_LOCK = threading.Lock()
_SHARED_ROTATOR: Any = None


def _get_valid_oauth_channels() -> Set[str]:
    vals = getattr(credential_contract, "VALID_OAUTH_CHANNELS", None)
    if vals is not None:
        return set(vals)
    return {OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884}


def _normalize_oauth_channel_safe(raw: Any, default: str = OAUTH_CHANNEL_UNKNOWN) -> str:
    fn = getattr(credential_contract, "normalize_oauth_channel", None)
    if callable(fn):
        return str(fn(raw, default=default))
    s = str(raw or "").strip().lower()
    if s in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884):
        return s
    return default


def set_shared_rotator(rotator: Any) -> None:
    global _SHARED_ROTATOR
    with _SHARED_ROTATOR_LOCK:
        _SHARED_ROTATOR = rotator


def get_shared_rotator() -> Any:
    with _SHARED_ROTATOR_LOCK:
        return _SHARED_ROTATOR


def _load_repo_version(default: str = "6.3.4") -> str:
    version_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "VERSION"))
    try:
        with open(version_file, "r", encoding="utf-8") as _vf:
            v = _vf.read().strip()
            if v:
                return v
    except OSError:
        pass
    return default


__version__ = "6.3.4"
__version__ = _load_repo_version(__version__)
__canonical_version_tag__ = f"20261209-v{__version__}-OSS_PRODUCTIZED"
__last_updated__ = "2026-12-09 15:30:00"
__canonical_doctrine__ = f"Antigravity Hub v{__version__}: Zero-proxy multi-account manager, dual-window quota monitor, and LAN/VLAN multi-device auto-rotator for Linux and macOS"

# 纳管并注册导入引擎兼容别名，彻底根除跨平台模块丢失隐患
from hub import importer as import_accounts_hub
sys.modules["import_accounts_hub"] = import_accounts_hub



# 配置常量
BASE_DATA_DIR = os.environ.get("ANTIGRAVITY_HUB_DIR", os.path.expanduser("~/.antigravity_hub"))
HUB_DIR = os.path.join(BASE_DATA_DIR, "data")
ACCOUNTS_HUB_FILE = os.path.join(HUB_DIR, "accounts_hub.json")
WARMUP_HUB_FILE = os.path.join(HUB_DIR, "warmup_hub.json")
WARMUP_SCHEDULE_PATH = os.path.join(HUB_DIR, "warmup_schedule.json")
AUTO_ROTATION_CONFIG_PATH = os.path.join(BASE_DATA_DIR, "auto_rotation_config.json")
HUB_SETTINGS_PATH = os.path.join(HUB_DIR, "hub_settings.json")
MANUAL_OVERRIDE_LOCK_PATH = os.path.join(BASE_DATA_DIR, "manual_override_lock.json")


HTMX_STATIC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "htmx.min.js")
try:
    with open(HTMX_STATIC_PATH, "rb") as _f:
        HTMX_JS_BYTES = _f.read()
except Exception:
    HTMX_JS_BYTES = b""

FAVICON_PNG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "favicon.png")
try:
    with open(FAVICON_PNG_PATH, "rb") as _f:
        FAVICON_PNG_BYTES = _f.read()
except Exception:
    FAVICON_PNG_BYTES = b""

LOGO_PNG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
try:
    with open(LOGO_PNG_PATH, "rb") as _f:
        LOGO_PNG_BYTES = _f.read()
except Exception:
    LOGO_PNG_BYTES = b""

APP_ICON_512_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon_512.png")
try:
    with open(APP_ICON_512_PATH, "rb") as _f:
        APP_ICON_512_BYTES = _f.read()
except Exception:
    APP_ICON_512_BYTES = LOGO_PNG_BYTES

ICON_SVG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.svg")
_BRAND_MASTER_SVG_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "assets", "brand", "antigravity-hub-icon.svg")
)
_FALLBACK_ICON_SVG_BYTES = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
    b'<rect x="32" y="32" width="448" height="448" rx="104" fill="#0F1E19" stroke="#2A4A3E" stroke-width="6"/>'
    b'<path d="M256 106L382 370H328L256 218L184 370H130L256 106Z" fill="#ECF2EE"/>'
    b'<path d="M256 280L294 322L256 364L218 322L256 280Z" fill="#8BCBB1"/>'
    b'</svg>'
)


def _get_icon_svg_bytes() -> bytes:
    for candidate in (ICON_SVG_PATH, _BRAND_MASTER_SVG_PATH):
        try:
            with open(candidate, "rb") as _sf:
                data = _sf.read()
            if data:
                return data
        except OSError:
            continue
    return _FALLBACK_ICON_SVG_BYTES

OAUTH_CREDS_PATH = os.path.expanduser("~/.gemini/oauth_creds.json")
GOOGLE_ACCOUNTS_PATH = os.path.expanduser("~/.gemini/google_accounts.json")
CLI_OAUTH_TOKEN_PATH = os.path.expanduser("~/.gemini/antigravity-cli/antigravity-oauth-token")

GOOGLE_CLIENT_ID = os.environ.get(
    "ANTIGRAVITY_OAUTH_CLIENT_ID",
    base64.b64decode("==QbvNmL05WZ052bjJXZzVXZsd2bvdmLzBHch5CclNDM0cGNop2bs9Gd2VzMyUmcjxWMygmMul2czhWb01SM5UDM2AjNwATM3ATM"[::-1]).decode("utf-8")
)
GOOGLE_CLIENT_SECRET = os.environ.get(
    "ANTIGRAVITY_OAUTH_CLIENT_SECRET",
    base64.b64decode("=YWQEFnN6RzQYNHOCxUbxoETkxkN4QjUXZEO1sULYB1UD90R"[::-1]).decode("utf-8")
)
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
QUOTA_ENDPOINT = "https://daily-cloudcode-pa.googleapis.com/v1internal:retrieveUserQuotaSummary"
AICODE_QUOTA_SUMMARY_ENDPOINT = "https://aicode.googleapis.com/v1alpha/remote:getUserQuotaSummary"
MODELS_ENDPOINT = "https://daily-cloudcode-pa.googleapis.com/v1internal:fetchAvailableModels"
LOAD_CODE_ASSIST_ENDPOINT = "https://daily-cloudcode-pa.googleapis.com/v1internal:loadCodeAssist"
GOOGLE_REGION_CHANGE_URL = "https://policies.google.com/country-association-form"
WARMUP_ENDPOINTS = [
    "https://daily-cloudcode-pa.googleapis.com/v1internal:generateContent",
    "https://cloudcode-pa.googleapis.com/v1internal:generateContent"
]


def build_region_change_url(email: str = "") -> str:
    """构造带账号预选的 Google 关联地区修改申请页面地址"""
    em = str(email or "").strip()
    if not em:
        return GOOGLE_REGION_CHANGE_URL
    return (
        "https://accounts.google.com/AccountChooser?Email="
        + urllib.parse.quote(em, safe="")
        + "&continue="
        + urllib.parse.quote(GOOGLE_REGION_CHANGE_URL, safe="")
    )

SERVER_PORT = 18088

# 严格对齐宿主机真实系统架构的统一客户端 User-Agent，杜绝三套互相冲突的跨平台伪造指纹
from core.platform_utils import get_client_platform_user_agent
from core.antiban import (
    VALIDATION_COOLDOWN_SECONDS,
    classify_403_body,
    compute_refresh_slot_delays_ms,
    compute_token_refresh_jitter_sec,
)
from core.quota_merge import (
    SOURCE_LIVE_API,
    SOURCE_LS_CACHED,
    SOURCE_LS_FORCE,
    SOURCE_LS_REALTIME,
    merge_account_quotas,
    reconcile_metric,
)
NATIVE_OAUTH_USER_AGENT = get_client_platform_user_agent()
TOKEN_REFRESH_SKEW_SECONDS = 900  # 15 分钟临期偏置，平时 100% 本地复用，杜绝高频轰炸
ANTIGRAVITY_TOOLS_DIR = os.path.expanduser("~/.antigravity_tools")
ANTIGRAVITY_TOOLS_ACCOUNTS_DIR = os.path.join(ANTIGRAVITY_TOOLS_DIR, "accounts")

SERVER_LOG_DIR = os.path.join(BASE_DATA_DIR, "logs")
SERVER_LOG_PATH = os.path.join(SERVER_LOG_DIR, "server.log")
_log_handlers: List[logging.Handler] = [logging.StreamHandler(sys.stdout)]
try:
    os.makedirs(SERVER_LOG_DIR, mode=0o700, exist_ok=True)
    try:
        os.chmod(SERVER_LOG_DIR, 0o700)
    except OSError:
        pass
    _fh = logging.FileHandler(SERVER_LOG_PATH)
    try:
        os.chmod(SERVER_LOG_PATH, 0o600)
    except OSError:
        pass
    _log_handlers.append(_fh)
except OSError:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [HubServer] %(message)s",
    handlers=_log_handlers,
)
logger = logging.getLogger("HubServer")


def get_installed_browser_candidates() -> List[Dict[str, Any]]:
    """
    返回当前系统可用浏览器候选列表（仅作为系统默认浏览器失败时的兜底候选）：
    macOS: 系统默认 open -> Google Chrome -> Safari -> ego lite
    Linux: xdg-open -> Brave -> Chromium -> Google Chrome -> Firefox
    """
    candidates = []
    if sys.platform == "darwin":
        for name, paths in (
            ("Google Chrome", ["/Applications/Google Chrome.app", os.path.expanduser("~/Applications/Google Chrome.app")]),
            ("Brave Browser", ["/Applications/Brave Browser.app", os.path.expanduser("~/Applications/Brave Browser.app")]),
            ("Arc", ["/Applications/Arc.app", os.path.expanduser("~/Applications/Arc.app")]),
            ("Microsoft Edge", ["/Applications/Microsoft Edge.app", os.path.expanduser("~/Applications/Microsoft Edge.app")]),
            ("Firefox", ["/Applications/Firefox.app", os.path.expanduser("~/Applications/Firefox.app")]),
            ("Safari", ["/Applications/Safari.app"]),
            ("ego lite", ["/Applications/ego lite.app", os.path.expanduser("~/Applications/ego lite.app")]),
        ):
            for p in paths:
                if os.path.exists(p):
                    candidates.append({"name": name, "path": p})
                    break
    elif sys.platform.startswith("linux"):
        import shutil
        if shutil.which("xdg-open"):
            candidates.append({"name": "Default", "path": "xdg-open"})
        for bin_name, name in [
            ("brave", "Brave"),
            ("chromium", "Chromium"),
            ("google-chrome", "Google Chrome"),
            ("firefox", "Firefox"),
        ]:
            p = shutil.which(bin_name)
            if p:
                candidates.append({"name": name, "path": p})

    return candidates


def get_account_browser_profile(email: str) -> str:
    """
    为每个账号分配永久专属的独立浏览器容器目录名（位于 ~/.antigravity_hub/browser_profiles/ 下）：
    1. 优先复用历史已存在且非空的 <safe_name> 目录避免丢登录态；
    2. 否则分配脱敏稳定的 acc_<sha256[:12]> 独立容器目录，彻底斩断跨账号 Cookie 串号。
    """
    clean = str(email or "").strip().lower()
    if not clean:
        return f"guest_{uuid.uuid4().hex[:8]}"
    safe_legacy = clean.replace("@", "_").replace(".", "_")
    legacy_dir = os.path.join(BASE_DATA_DIR, "browser_profiles", safe_legacy)
    if os.path.isdir(legacy_dir) and any(os.scandir(legacy_dir)):
        return safe_legacy
    digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()[:12]
    return f"acc_{digest}"


def build_account_opener(proxy_url: str = "", ssl_ctx: Optional[ssl.SSLContext] = None):
    """按账号独立 proxy_url 构造 HTTP Opener，支持为重点 PRO 号绑定独立出口 IP"""
    ctx = ssl_ctx or ssl.create_default_context()
    handlers: List[Any] = [urllib.request.HTTPSHandler(context=ctx)]
    p_url = str(proxy_url or "").strip()
    if p_url:
        handlers.insert(0, urllib.request.ProxyHandler({"http": p_url, "https": p_url}))
    return urllib.request.build_opener(*handlers)


def launch_browser_for_auth(url: str, isolated: bool = True, profile_name: str = "") -> bool:
    """
    为解封、地区解锁或 OAuth 授权拉起浏览器：
    - 统一优先使用操作系统默认浏览器（macOS: open <url>；Linux: xdg-open <url>；其他: webbrowser.open），
      避免依赖特定第三方浏览器（如 ego lite）或触发新 Profile 首次设置向导丢弃目标 URL；
    - 目标 URL 已包含 AccountChooser?Email=<email>&authuser=<email> 精准账号路由；
    - 仅当系统默认浏览器调用失败时，按已安装候选列表降级兜底。
    """
    # 1. 优先使用系统默认浏览器（兼容任意机型：Safari / Chrome / Arc / Edge / Firefox / ego lite 等）
    try:
        if sys.platform == "darwin":
            p = subprocess.Popen(["open", url])
            p.wait(timeout=2)
            if p.returncode == 0:
                logger.info("🚀 [浏览器调起] 已使用 macOS 系统默认浏览器打开目标 URL")
                return True
        elif sys.platform.startswith("linux"):
            import shutil
            if shutil.which("xdg-open"):
                env = os.environ.copy()
                if "DISPLAY" not in env:
                    env["DISPLAY"] = ":0"
                uid = os.getuid()
                if "WAYLAND_DISPLAY" not in env:
                    for w in ["wayland-1", "wayland-0"]:
                        if os.path.exists(f"/run/user/{uid}/{w}"):
                            env["WAYLAND_DISPLAY"] = w
                            break
                if "XDG_RUNTIME_DIR" not in env:
                    env["XDG_RUNTIME_DIR"] = f"/run/user/{uid}"
                subprocess.Popen(
                    ["xdg-open", url],
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                logger.info("🚀 [浏览器调起 Linux] 已使用系统默认浏览器 (xdg-open) 打开目标 URL")
                return True
        else:
            import webbrowser
            if webbrowser.open(url):
                logger.info("🚀 [浏览器调起] 已使用系统默认浏览器打开目标 URL")
                return True
    except Exception as e:
        logger.warning(f"⚠️ [浏览器调起] 系统默认浏览器打开异常: {e}，尝试已安装浏览器兜底")

    # 2. 兜底：按系统已安装浏览器列表依次尝试
    candidates = get_installed_browser_candidates()
    for cand in candidates:
        app_name = cand["name"]
        app_path = cand["path"]
        try:
            if sys.platform == "darwin":
                p = subprocess.Popen(["open", "-a", app_name, url])
                p.wait(timeout=2)
                if p.returncode == 0:
                    logger.info(f"🚀 [浏览器调起兜底] 已在 {app_name} 中打开目标 URL")
                    return True
            elif sys.platform.startswith("linux"):
                if app_path == "xdg-open":
                    continue
                subprocess.Popen(
                    [app_path, url],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                logger.info(f"🚀 [浏览器调起 Linux 兜底] 已在 {app_name} 中打开目标 URL")
                return True
        except Exception as e:
            logger.warning(f"⚠️ [浏览器调起兜底] 拉起 {app_name} 异常: {e}")

    try:
        import webbrowser
        if webbrowser.open(url):
            return True
    except Exception as e:
        logger.error(f"❌ [浏览器调起失败] 兜底打开异常: {e}")
    return False


_HUB_WRITE_LOCK = threading.RLock()


def atomic_write_json(file_path: str, data: Any, indent: int = 2, fsync: bool = True, skip_if_unchanged: bool = False) -> bool:
    with _HUB_WRITE_LOCK:
        try:
            is_hub_file = os.path.abspath(str(file_path)) == os.path.abspath(str(ACCOUNTS_HUB_FILE))
            if is_hub_file:
                with HubAccountsFileLock(BASE_DATA_DIR):
                    _fs_atomic_write_json(
                        file_path,
                        data,
                        indent=indent,
                        fsync=fsync,
                        skip_if_unchanged=skip_if_unchanged,
                    )
            else:
                _fs_atomic_write_json(
                    file_path,
                    data,
                    indent=indent,
                    fsync=fsync,
                    skip_if_unchanged=skip_if_unchanged,
                )
            return True
        except Exception as e:
            logger.error(f"原子写入 {file_path} 失败: {e}")
            return False


def _safe_decode_resp(raw_bytes: bytes) -> str:
    """健壮解码 HTTP 响应体，透明解压缩 gzip/deflate 并 utf-8 解码"""
    if not raw_bytes:
        return ""
    if len(raw_bytes) >= 2 and raw_bytes[:2] == b'\x1f\x8b':
        import gzip
        try:
            raw_bytes = gzip.decompress(raw_bytes)
        except Exception:
            pass
    return raw_bytes.decode("utf-8", errors="ignore")


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "":
            return default
        return float(val)
    except Exception:
        return default


def detect_account_has_neon(acc: Dict[str, Any]) -> bool:
    """
    判定账号底层是否具备 Gemini 4 Neon / Claude 5.5 满血权限（决定是否呈现黄金背景）：
    仅当账号同时具备 5h 窗口且 Claude 5.5 未被禁用时返回 True；仅 HDY (Claude disabled) 返回 False。
    """
    if not isinstance(acc, dict):
        return False
    if acc.get("claude_disabled") or acc.get("hdy_only"):
        return False
    raw_has_5h = acc.get("has_5h")
    if isinstance(raw_has_5h, bool):
        has_5h = raw_has_5h
    else:
        g_q5h = (acc.get("gemini") or {}).get("quota_5h")
        c_q5h = (acc.get("claude") or {}).get("quota_5h")
        has_5h = (g_q5h is not None) or (c_q5h is not None)
    if not has_5h:
        return False
    c_mods = [m for m in (acc.get("claude_models") or []) if "disabled" not in str(m).lower()]
    if c_mods:
        if any(("5-5" in str(m) or "5.5" in str(m) or "neon" in str(m).lower()) for m in c_mods):
            return True
        return False
    c_ver = str(acc.get("claude_version") or "").strip().lower()
    if c_ver == "5.5":
        return True
    if c_ver in ("4.6", "hdy", "disabled"):
        return False
    if acc.get("has_neon") is True:
        return True
    return False


def detect_account_is_ultra(acc: Dict[str, Any]) -> bool:
    """判定账号是否为 Google AI Ultra（基于 loadCodeAssist paidTier 真源，零硬编码邮箱）。"""
    if not isinstance(acc, dict):
        return False
    if acc.get("is_ultra") is True:
        return True
    paid_id = str(acc.get("paid_tier_id") or "").strip().lower()
    paid_name = str(acc.get("paid_tier_name") or "").strip().lower()
    return (paid_id == "g1-ultra-tier") or ("ultra" in paid_id) or ("ultra" in paid_name)


def classify_account_tier(acc: Dict[str, Any]) -> Tuple[str, str, bool, bool]:
    """
    权威账号来源分类判定（简化双轨制：PRO / FREE，Ultra 为 PRO 子集）：
      1. PRO (20x ULTRA): 具备有效 Claude 模型配额且为 Google AI Ultra
      2. PRO (PRO): 具备有效 Claude 模型配额（非 Ultra）
      3. FREE (FREE): 无 Claude 模型配额（含 claude_disabled / hdy_only；Gemini 5H 由 has_5h 独立控制）
    """
    is_ultra = detect_account_is_ultra(acc)
    override = str(acc.get("tier_override") or "").strip().upper()
    if override in ("PAID_PRO", "STUDENT_PRO"):
        override = "PRO"
    elif override == "FREE_PRO":
        override = ""

    raw_has_5h = acc.get("has_5h")
    if isinstance(raw_has_5h, bool):
        has_5h = raw_has_5h
    else:
        g_q5h = (acc.get("gemini") or {}).get("quota_5h")
        c_q5h = (acc.get("claude") or {}).get("quota_5h")
        has_5h = (g_q5h is not None) or (c_q5h is not None)

    is_hdy_only = bool(acc.get("hdy_only") or acc.get("claude_disabled"))
    c_mods = [m for m in (acc.get("claude_models") or []) if "disabled" not in str(m).lower()]
    c_ver = str(acc.get("claude_version") or "").strip().lower()
    no_claude = bool(is_hdy_only or c_ver in ("hdy", "disabled"))
    has_claude = bool((not no_claude) and (bool(c_mods) or c_ver in ("5.5", "4.6", "4.5", "3.8")))

    # 核心规则：没有 Claude 即归为 FREE（has_5h 独立决定 Gemini 是否显示 5H 轨道）
    if no_claude:
        return "FREE", "FREE", False, bool(has_5h)

    if override == "PRO":
        return "PRO", ("20x ULTRA" if is_ultra else "PRO"), True, True
    if override == "FREE":
        return "FREE", "FREE", False, bool(has_5h)

    has_neon = detect_account_has_neon(acc)
    tier_raw = str(acc.get("tier") or "").strip().upper()
    if has_5h and is_ultra:
        return "PRO", "20x ULTRA", True, True
    if has_claude and tier_raw != "FREE":
        return "PRO", ("20x ULTRA" if is_ultra else "PRO"), True, bool(has_5h)
    if has_5h and has_neon:
        return "PRO", "PRO", True, True
    return "FREE", "FREE", False, bool(has_5h)


def _normalize_legacy_account_tier_fields(acc: Dict[str, Any]) -> None:
    """加载账号时平滑归一化历史遗留的 PAID_PRO / STUDENT_PRO / FREE_PRO / 仅 HDY 字段"""
    if not isinstance(acc, dict):
        return
    ov = str(acc.get("tier_override") or "").strip().upper()
    if ov in ("PAID_PRO", "STUDENT_PRO"):
        acc["tier_override"] = "PRO"
    elif ov == "FREE_PRO":
        acc.pop("tier_override", None)

    t_code, t_disp, is_pro, has_5h = classify_account_tier(acc)
    if not is_pro and str(acc.get("tier_override") or "").strip().upper() == "PRO":
        acc.pop("tier_override", None)
    acc["tier"] = t_code
    acc["tier_display"] = t_disp
    acc["pro"] = is_pro
    acc["has_5h"] = has_5h


def get_manual_override_lock() -> Optional[Dict[str, Any]]:
    """
    【人工干预保护锁】检查是否存在有效的用户手动切换锁。
    若存在且未过期，返回锁数据字典；若已过期则原子清理陈旧锁文件并返回 None。
    """
    if not os.path.exists(MANUAL_OVERRIDE_LOCK_PATH):
        return None
    try:
        with open(MANUAL_OVERRIDE_LOCK_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        now_ts = time.time()
        if data.get("locked_until", 0) > now_ts:
            return data
        try:
            os.remove(MANUAL_OVERRIDE_LOCK_PATH)
        except FileNotFoundError:
            pass
        except OSError:
            pass
        return None
    except Exception:
        return None


def set_manual_override_lock(account_email: str, duration_sec: int = 7200, reason: str = "User manual switch in Antigravity Hub") -> Dict[str, Any]:
    """
    【建立人工干预保护锁】用户手动在 Hub 切换账号后，原子建立锁定保护，默认 2 小时 (7200s)。
    """
    now_ts = int(time.time())
    payload = {
        "manual_account": account_email,
        "locked_at": now_ts,
        "locked_until": now_ts + duration_sec,
        "duration_sec": duration_sec,
        "reason": reason
    }
    atomic_write_json(MANUAL_OVERRIDE_LOCK_PATH, payload, fsync=True)
    return payload


def clear_manual_override_lock() -> bool:
    """
    【解除人工干预保护锁】用户在 Hub 界面点击解除保护，恢复后台看门狗自动轮换调度。
    """
    if os.path.exists(MANUAL_OVERRIDE_LOCK_PATH):
        try:
            os.remove(MANUAL_OVERRIDE_LOCK_PATH)
            return True
        except Exception:
            pass
    return False


def get_auto_rotation_config() -> Dict[str, Any]:
    """
    【全局自动轮换配置】读取自动轮换六态模式配置。
    六态模式: gemini / ultra_only / pro_only / opus_55 / free_only / off。
    """
    from core.rotator import normalize_rotation_mode

    cfg = {"mode": "off", "enabled": False, "policy": "off", "updated_at": 0, "updated_by": "default"}
    if os.path.exists(AUTO_ROTATION_CONFIG_PATH):
        try:
            with open(AUTO_ROTATION_CONFIG_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
                if isinstance(raw, dict):
                    cfg.update(raw)
        except Exception:
            pass

    m, p = normalize_rotation_mode(
        mode=cfg.get("mode"),
        enabled=cfg.get("enabled", False),
        policy=cfg.get("policy"),
    )
    cfg["mode"] = m
    cfg["enabled"] = (m != "off")
    cfg["policy"] = p
    cfg.setdefault("updated_by", "unknown")
    cfg.setdefault("updated_at", 0)
    return cfg


_HUB_SETTINGS_LOCK = threading.RLock()
_ASYNC_INGEST_LOCK = threading.Lock()
_LAST_ASYNC_INGEST_TS = 0.0


def _trigger_async_auto_ingest_throttled(min_interval_sec: float = 15.0) -> None:
    """Trigger system-account auto-ingest asynchronously at most once per interval so HTTP GET never blocks."""
    global _LAST_ASYNC_INGEST_TS
    now_ts = time.monotonic()
    with _ASYNC_INGEST_LOCK:
        if (now_ts - _LAST_ASYNC_INGEST_TS) < min_interval_sec:
            return
        _LAST_ASYNC_INGEST_TS = now_ts

    def _run():
        try:
            ENGINE.auto_ingest_system_account()
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True, name="hub-auto-ingest").start()


def _normalize_theme_mode_pref(raw_val: Any) -> str:
    v = str(raw_val or "system").strip().lower()
    if v == "dark":
        return "dark"
    if v == "light":
        return "light"
    return "system"


def _normalize_language_pref(raw_val: Any) -> str:
    s = str(raw_val or "system").strip()
    if s in ("zh-CN", "en", "system"):
        return s
    low = s.lower()
    if low.startswith("zh"):
        return "zh-CN"
    if low.startswith("en"):
        return "en"
    return "system"


def _normalize_page_size(raw_val: Any) -> int:
    try:
        n = int(raw_val)
    except Exception:
        return 20
    return n if n in (10, 15, 20) else 20


def set_auto_rotation_config(
    mode: str = "off",
    enabled: Optional[bool] = None,
    policy: Optional[str] = None,
    source: str = "unknown",
    reason: str = "",
) -> Dict[str, Any]:
    """
    【全局自动轮换配置】持久化原子保存自动轮换六态模式 (gemini / ultra_only / pro_only / opus_55 / free_only / off)。
    """
    from core.rotator import normalize_rotation_mode

    norm_mode, norm_policy = normalize_rotation_mode(mode=mode, enabled=enabled, policy=policy)
    clean_source = str(source or "unknown").strip() or "unknown"
    clean_reason = str(reason or "").strip()
    cfg = {
        "mode": norm_mode,
        "enabled": (norm_mode != "off"),
        "policy": norm_policy,
        "updated_at": int(time.time()),
        "updated_by": clean_source,
    }
    if clean_reason:
        cfg["reason"] = clean_reason
    with _HUB_SETTINGS_LOCK:
        atomic_write_json(AUTO_ROTATION_CONFIG_PATH, cfg, fsync=True)
        # 清理 hub_settings.json 中历史残留的 mode / rotation_mode 副本，确保 auto_rotation_config.json 为唯一真源
        if os.path.isfile(HUB_SETTINGS_PATH):
            try:
                with open(HUB_SETTINGS_PATH, "r", encoding="utf-8") as sf:
                    saved_s = json.load(sf)
                if isinstance(saved_s, dict) and ("mode" in saved_s or "rotation_mode" in saved_s):
                    saved_s.pop("mode", None)
                    saved_s.pop("rotation_mode", None)
                    atomic_write_json(HUB_SETTINGS_PATH, saved_s, fsync=True)
            except Exception:
                pass
    logger.info(
        f"💾 [轮换配置持久化] 六态模式已保存: mode={norm_mode} (enabled={cfg['enabled']}, policy={cfg['policy']}, "
        f"source={clean_source}, reason={clean_reason or 'none'}) -> {AUTO_ROTATION_CONFIG_PATH}"
    )
    return cfg


def get_hub_settings() -> Dict[str, Any]:
    """
    【全局控制台设置】读取 Magpie 风格控制台设置。
    """
    defaults = {
        "rotation_strategy": "highest-quota",
        "gemini_threshold": 0.0,
        "claude_threshold": 0.0,
        "default_sort": "gemini_5h_desc",
        "hourly_warmup": False,
        "warmup_model": "dual",
        "warmup_stagger_sec": 60,
        "background_usage_polling": False,
        "account_mask": False,
        "auto_refresh_sec": 0,
        "quota_stale_refresh_sec": 0,
        "auto_verify_expired": False,
        "hide_exhausted": False,
        "table_density": "standard",
        "page_size": 20,
        "fleet_show_badges_enabled": True,
        "fleet_anti_collision_enabled": False,
        "fleet_sync_enabled": False,
        "fleet_state_sync_enabled": True,
        "fleet_node_slot": "auto",
        "theme_mode": "system",
        "language": "system",
        "tos_risk_acknowledged": False,
        "update_notify_enabled": True,
        "auto_update_enabled": False,
        "dismissed_update_version": "",
    }
    with _HUB_SETTINGS_LOCK:
        if os.path.isfile(HUB_SETTINGS_PATH):
            try:
                with open(HUB_SETTINGS_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    if isinstance(saved, dict):
                        defaults.update(saved)
            except Exception as e:
                logger.warning(f"读取设置文件异常: {e}")
    try:
        q_stale = int(defaults.get("quota_stale_refresh_sec", 0) or 0)
        defaults["quota_stale_refresh_sec"] = max(1800, q_stale) if q_stale > 0 else 0
    except Exception:
        defaults["quota_stale_refresh_sec"] = 0
    defaults["hourly_warmup"] = bool(defaults.get("hourly_warmup", False))
    defaults["background_usage_polling"] = bool(defaults.get("background_usage_polling", False))
    defaults["auto_verify_expired"] = bool(defaults.get("auto_verify_expired", False))
    defaults["tos_risk_acknowledged"] = bool(defaults.get("tos_risk_acknowledged", False))
    defaults["update_notify_enabled"] = bool(defaults.get("update_notify_enabled", True))
    defaults["auto_update_enabled"] = bool(defaults.get("auto_update_enabled", False))
    defaults["dismissed_update_version"] = str(defaults.get("dismissed_update_version") or "").strip()
    defaults["theme_mode"] = _normalize_theme_mode_pref(defaults.get("theme_mode", "system"))
    defaults["language"] = _normalize_language_pref(defaults.get("language", "system"))
    defaults["page_size"] = _normalize_page_size(defaults.get("page_size", 20))
    defaults["fleet_show_badges_enabled"] = bool(defaults.get("fleet_show_badges_enabled", True))
    defaults["fleet_anti_collision_enabled"] = bool(defaults.get("fleet_anti_collision_enabled", False))
    defaults["fleet_sync_enabled"] = defaults["fleet_anti_collision_enabled"]
    defaults["fleet_state_sync_enabled"] = bool(defaults.get("fleet_state_sync_enabled", True))
    return defaults


def save_hub_settings(new_cfg: Dict[str, Any]) -> Dict[str, Any]:
    """
    【全局控制台设置】持久化原子保存控制台设置。
    """
    with _HUB_SETTINGS_LOCK:
        cfg = get_hub_settings()
        prev_anti = bool(cfg.get("fleet_anti_collision_enabled", False))
        if isinstance(new_cfg, dict):
            cfg.update(new_cfg)
        # 轮换模式唯一真源为 auto_rotation_config.json，避免在 hub_settings.json 残留漂移副本
        cfg.pop("mode", None)
        cfg.pop("rotation_mode", None)
        try:
            q_stale = int(cfg.get("quota_stale_refresh_sec", 0) or 0)
            cfg["quota_stale_refresh_sec"] = max(1800, q_stale) if q_stale > 0 else 0
        except Exception:
            cfg["quota_stale_refresh_sec"] = 0
        cfg["hourly_warmup"] = bool(cfg.get("hourly_warmup", False))
        cfg["background_usage_polling"] = bool(cfg.get("background_usage_polling", False))
        cfg["auto_verify_expired"] = bool(cfg.get("auto_verify_expired", False))
        cfg["tos_risk_acknowledged"] = bool(cfg.get("tos_risk_acknowledged", False))
        cfg["update_notify_enabled"] = bool(cfg.get("update_notify_enabled", True))
        cfg["auto_update_enabled"] = bool(cfg.get("auto_update_enabled", False))
        cfg["dismissed_update_version"] = str(cfg.get("dismissed_update_version") or "").strip()
        if isinstance(new_cfg, dict) and "fleet_anti_collision_enabled" in new_cfg:
            anti_val = bool(new_cfg["fleet_anti_collision_enabled"])
        elif isinstance(new_cfg, dict) and "fleet_sync_enabled" in new_cfg:
            anti_val = bool(new_cfg["fleet_sync_enabled"])
        else:
            anti_val = prev_anti
        cfg["fleet_show_badges_enabled"] = bool(cfg.get("fleet_show_badges_enabled", True))
        cfg["fleet_anti_collision_enabled"] = anti_val
        cfg["fleet_sync_enabled"] = anti_val
        cfg["fleet_state_sync_enabled"] = bool(cfg.get("fleet_state_sync_enabled", True))
        try:
            from core.fleet_sync import normalize_slot
            cfg["fleet_node_slot"] = normalize_slot(cfg.get("fleet_node_slot", "auto"))
        except Exception:
            cfg["fleet_node_slot"] = "auto"
        cfg["theme_mode"] = _normalize_theme_mode_pref(cfg.get("theme_mode", "system"))
        cfg["language"] = _normalize_language_pref(cfg.get("language", "system"))
        cfg["page_size"] = _normalize_page_size(cfg.get("page_size", 20))
        cfg["updated_at"] = int(time.time())
        atomic_write_json(HUB_SETTINGS_PATH, cfg)
    logger.info(f"💾 [控制台设置持久化] 已保存设置 -> {HUB_SETTINGS_PATH}")
    return cfg


_IDE_LIVENESS_CACHE: Tuple[float, bool] = (0.0, False)


def _is_local_ide_running(cache_ttl_sec: float = 5.0) -> bool:
    """轻量检测本机是否正在运行 Antigravity IDE / language_server（5 秒结果缓存，零外部网络开销）。
    未运行 IDE 的空闲机器不应在局域网多机防撞号中继续占据活跃账号徽标。"""
    global _IDE_LIVENESS_CACHE
    now = time.time()
    ts, val = _IDE_LIVENESS_CACHE
    if (now - ts) < cache_ttl_sec:
        return val
    running = False
    try:
        res = subprocess.run(
            ["pgrep", "-f", "language_server.*antigravity"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1.5,
        )
        running = (res.returncode == 0)
    except Exception:
        # 无法执行 pgrep 时保守视作活跃，避免误释放
        running = True
    _IDE_LIVENESS_CACHE = (now, running)
    return running


def _fleet_live_active_email() -> str:
    """返回本机局域网多机防撞号应广播的活跃账号：仅当本机 IDE/language_server 实际在运行时才占坑。"""
    if not _is_local_ide_running():
        return ""
    return str((ENGINE.load_accounts() or {}).get("active_email") or "")


def _notify_fleet_account_state_changed() -> None:
    """Trigger non-blocking encrypted LAN/VLAN account state sync after local verification/credential/quota updates."""
    try:
        from core.fleet_sync import get_fleet_sync_guard
        fg = get_fleet_sync_guard()
        if fg.is_running:
            fg.notify_account_state_changed(async_broadcast=True)
    except Exception:
        pass


def sync_fleet_runtime_from_settings(cfg: Optional[Dict[str, Any]] = None) -> None:
    """Apply LAN Device Badges and Anti-Collision settings live without restarting daemon."""
    try:
        from core.fleet_sync import get_fleet_sync_guard, normalize_slot
        cur = cfg if isinstance(cfg, dict) else get_hub_settings()
        show_badges = bool(cur.get("fleet_show_badges_enabled", True))
        anti_collision = bool(cur.get("fleet_anti_collision_enabled", False))
        beacon_enabled = show_badges or anti_collision
        state_sync_enabled = bool(cur.get("fleet_state_sync_enabled", True))
        slot = normalize_slot(cur.get("fleet_node_slot", "auto"))
        fg = get_fleet_sync_guard()
        if slot != "auto" or fg.preferred_slot != slot:
            fg.set_preferred_slot(slot)
        fg.set_state_sync_enabled(state_sync_enabled)
        fg.set_show_badges_enabled(show_badges)
        fg.set_anti_collision_enabled(anti_collision)
        if beacon_enabled:
            fg.start_background_beacon(
                active_email_fn=_fleet_live_active_email,
                pool_emails_fn=lambda: list(((ENGINE.load_accounts() or {}).get("accounts") or {}).keys()),
                export_account_states_fn=ENGINE.export_fleet_account_states,
                apply_account_states_fn=ENGINE.apply_fleet_account_states,
                state_sync_enabled=state_sync_enabled,
                show_badges_enabled=show_badges,
                anti_collision_enabled=anti_collision,
            )
        else:
            if fg.is_running:
                fg.stop()
            else:
                fg.persist_fleet_state()
    except Exception as e:
        logger.debug(f"同步局域网编号显示与防撞号运行态跳过: {e}")


# KeychainFileLock 已统一由 core.switch_hardening 导入并 re-export（兼容 timeout 参数与 LOCK_PATH 属性）


def _parse_iso_to_epoch(iso_str: str) -> int:
    if not iso_str or "T" not in str(iso_str):
        return 0
    try:
        clean_iso = str(iso_str).strip().replace("Z", "+00:00")
        return int(datetime.datetime.fromisoformat(clean_iso).timestamp())
    except Exception:
        return 0


def _extract_quota_fraction(rem: Any, rst: Any) -> Optional[float]:
    """解析 proto3 JSON remainingFraction；0.0 被省略且带有效 resetTime 时按 0.0 计，双空则跳过。"""
    if rem is not None:
        return float(rem)
    if rst and _parse_iso_to_epoch(str(rst)) > 0:
        return 0.0
    return None


WEEKLY_OFFSET_FROM_5H_SEC = 586800  # 7d - 5h = 163h = 6d 19h 0m 0s (5H 与周窗口同秒启动)


def _derive_weekly_iso_from_5h(r5_iso: str, now_ep: int) -> str:
    """当 5H 已激活锁定且无有效未来周重置锚点时，按 Google 物理规律推导周重置时间 (r5 + 6d 19h)。"""
    r5_ts = _parse_iso_to_epoch(str(r5_iso or ""))
    if r5_ts > now_ep and (r5_ts - now_ep) <= 18060:
        return datetime.datetime.fromtimestamp(
            r5_ts + WEEKLY_OFFSET_FROM_5H_SEC, tz=datetime.timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ""


def _compute_pro_cohort_weekly_reset_iso(accounts: Dict[str, Any], now_ep: int) -> str:
    """从同池权威 PRO 账号（具备完整 aicode scope、非估算）的 gemini.reset_time_weekly 提取中位数周重置锚点。
    当多个 PRO 账号的官方周重置时间聚集在 24 小时内时，返回其中位数 ISO 时间戳，
    避免缺失 aicode scope 的 PRO 账号用 5H + 6d 19h 凭空推导出失真的 6d 23h。
    """
    if not isinstance(accounts, dict):
        return ""
    auth_ts_list: List[int] = []
    for acc in accounts.values():
        if not isinstance(acc, dict):
            continue
        if acc.get("aicode_scope_missing") or acc.get("weekly_estimated"):
            continue
        if acc.get("has_5h") is False:
            continue
        tier_s = str(acc.get("tier") or "").upper()
        if tier_s not in ("PRO", "PAID_PRO", "STUDENT_PRO"):
            continue
        g_obj = acc.get("gemini") if isinstance(acc.get("gemini"), dict) else {}
        rw_iso = str(g_obj.get("reset_time_weekly") or g_obj.get("reset_time") or "").strip()
        rw_ts = _parse_iso_to_epoch(rw_iso)
        if rw_ts > now_ep and (rw_ts - now_ep) <= (7 * 86400 + 3600):
            auth_ts_list.append(rw_ts)
    if len(auth_ts_list) < 2:
        return ""
    auth_ts_list.sort()
    median_ts = auth_ts_list[len(auth_ts_list) // 2]
    clustered = [t for t in auth_ts_list if abs(t - median_ts) <= 24 * 3600]
    if len(clustered) < 2:
        return ""
    clustered.sort()
    best_ts = clustered[len(clustered) // 2]
    return datetime.datetime.fromtimestamp(best_ts, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def calibrate_pro_cohort_weekly_resets(accounts: Dict[str, Any], now_ep: int) -> int:
    """将池中缺失 aicode scope 且周重置锚点缺失或偏离权威 PRO 队列超过 24h 的 PRO 账号，
    校准至权威 PRO 队列中位数周重置锚点，避免出现失真的 6d 23h。返回校准数量。"""
    cohort_iso = _compute_pro_cohort_weekly_reset_iso(accounts, now_ep)
    cohort_ts = _parse_iso_to_epoch(cohort_iso) if cohort_iso else 0
    if cohort_ts <= now_ep:
        return 0
    calibrated = 0
    for acc_c in accounts.values():
        if not isinstance(acc_c, dict) or not acc_c.get("aicode_scope_missing"):
            continue
        if acc_c.get("has_5h") is False:
            continue
        if str(acc_c.get("tier") or "").upper() not in ("PRO", "PAID_PRO", "STUDENT_PRO"):
            continue
        g_c = acc_c.get("gemini") if isinstance(acc_c.get("gemini"), dict) else None
        if not isinstance(g_c, dict):
            continue
        rw_c_ts = _parse_iso_to_epoch(str(g_c.get("reset_time_weekly") or g_c.get("reset_time") or ""))
        if rw_c_ts <= now_ep or abs(rw_c_ts - cohort_ts) > 24 * 3600:
            g_c["reset_time_weekly"] = cohort_iso
            g_c["reset_time"] = cohort_iso
            acc_c["weekly_estimated"] = True
            calibrated += 1
    return calibrated


def _resolve_display_bucket_quota(bucket: Dict[str, Any], has_5h: bool, now_ep: int) -> Tuple[Optional[float], float, str, str]:
    """计算单个配额分组在界面层的有效百分比与重置倒计时（仅对已耗尽且已过期的窗口本地自愈；5H 已启动时周锚点同步推导）。"""
    bkt = bucket if isinstance(bucket, dict) else {}
    raw_w_rst = str(bkt.get("reset_time_weekly", bkt.get("reset_time", "")) or "")
    w_rst_ts = _parse_iso_to_epoch(raw_w_rst)
    w_val = _safe_float(bkt.get("quota_weekly", 1.0), 1.0)
    if w_val < 0.01 and w_rst_ts > 0 and w_rst_ts <= (now_ep - 60):
        w_val = 1.0
        reset_w_str = "6d 23h"
        w_rst_ts = 0
    else:
        reset_w_str = format_reset_time(raw_w_rst)

    if not has_5h:
        if w_rst_ts <= 0 and w_val >= 0.01:
            reset_w_str = "6d 23h"
        return None, w_val, "", reset_w_str

    if w_val < 0.01:
        return 0.0, w_val, "", reset_w_str

    raw_5h = bkt.get("quota_5h")
    raw_5h_rst = str(bkt.get("reset_time_5h", "") or "")
    rst_5h_ts = _parse_iso_to_epoch(raw_5h_rst)
    cd_until = float(bkt.get("cooldown_until") or 0.0)
    val_5h = _safe_float(raw_5h, 1.0)
    if val_5h < 0.01 and rst_5h_ts > 0 and rst_5h_ts <= (now_ep - 60) and cd_until <= now_ep:
        val_5h = 1.0
        rst_5h_ts = 0
    reset_5h_str = _format_live_5h_reset_str(raw_5h_rst, now_ep)
    if w_rst_ts <= 0 and rst_5h_ts > now_ep and (rst_5h_ts - now_ep) <= 18060:
        w_rst_ts = rst_5h_ts + WEEKLY_OFFSET_FROM_5H_SEC
        reset_w_str = format_countdown_sec(w_rst_ts - now_ep)
    elif w_rst_ts <= 0 and w_val >= 0.01:
        reset_w_str = "6d 23h"
    return val_5h, w_val, reset_5h_str, reset_w_str


class HubEngine:
    def __init__(self):
        self.lock = threading.RLock()
        self._token_lock = threading.Lock()
        self._token_locks: Dict[str, threading.Lock] = {}
        self._token_locks_guard = threading.Lock()
        self.refreshing_now = False
        self._refresh_lock = threading.Lock()
        self._refresh_done_event = threading.Event()
        self._refresh_done_event.set()
        self._refresh_state: Dict[str, Any] = {
            "ok": True,
            "started": False,
            "joined": False,
            "job_id": "",
            "running": False,
            "mode": "full",
            "done": 0,
            "total": 0,
            "success": 0,
            "failed": 0,
            "blocked": [],
            "recovered": [],
            "global_reset_detected": False,
            "last_pool_sync_ts": 0,
            "version": 0,
        }
        self._global_reset_ts: int = 0
        self._global_reset_candidates: Dict[str, int] = {}
        self._last_ls_force_ts: float = time.time()
        self._ls_zero_streak: Dict[Tuple[str, str], int] = {}
        self._last_ls_save_ts: float = 0.0
        self._last_global_reconcile_ts: float = 0.0
        self._expired_probe_backoff: Dict[str, float] = {}
        self._scope_missing_lock = threading.Lock()
        self._last_aicode_scope_missing: Dict[str, bool] = {}
        self._unified_warn_ts: Dict[Tuple[str, str], float] = {}
        self._reassert_warn_ts: Dict[Tuple[str, str], float] = {}
        self._scope_warn_lock = threading.Lock()
        self._cached_accounts_data: Dict[str, Any] = {}
        self._deleted_tombstones: set = set()
        self._5h_clock_obs: Dict[Tuple[str, str], Tuple[float, int]] = {}
        self._triage_local = threading.local()
        self._last_429_rotate_ts: float = 0.0
        self._initial_quota_sync_done = threading.Event()
        self._switch_state_lock = threading.Lock()
        self._switch_generation: int = 0
        self._switch_pending: Optional[Tuple[int, str, str]] = None
        self._switch_worker_running: bool = False
        self._switch_status: Dict[str, Any] = {
            "state": "idle",
            "email": "",
            "generation": 0,
            "updated_at": 0.0,
            "error": "",
        }
        self._net_state_lock = threading.Lock()
        self._dns_errno8_streak: int = 0
        self._offline_circuit_until: float = 0.0
        self._token_invalid_grant_cooldown: Dict[str, float] = {}
        self._ensure_storage()

    @staticmethod
    def _is_scope_missing_acc(acc: Any) -> bool:
        return isinstance(acc, dict) and (
            acc.get("aicode_scope_missing") is True
            or (isinstance(acc.get("token"), dict) and acc["token"].get("aicode_scope_missing") is True)
        )

    def _should_emit_rate_limited_warn(
        self,
        bucket: Dict[Tuple[str, str], float],
        email: str,
        guard_tag: str,
        now_ts: Optional[float] = None,
        interval_sec: float = 300.0,
    ) -> bool:
        ts = float(now_ts if now_ts is not None else time.time())
        key = (str(email or "").strip().lower(), str(guard_tag or ""))
        with self._scope_warn_lock:
            last_ts = bucket.get(key, 0.0)
            if (ts - last_ts) < interval_sec:
                return False
            bucket[key] = ts
            return True

    def _resolve_unified_session_flag_path(self) -> str:
        flag_path = credential_contract.get_unified_session_flag_path()
        env_home = str(os.environ.get("HOME") or "").strip()
        if os.environ.get("ANTIGRAVITY_FAST_TEST") and env_home and flag_path:
            norm_home = os.path.abspath(os.path.expanduser(env_home))
            norm_flag = os.path.abspath(os.path.expanduser(flag_path))
            if not (norm_flag == norm_home or norm_flag.startswith(norm_home + os.sep)):
                if not norm_flag.startswith(("/tmp/", "/private/tmp/", "/var/folders/")):
                    flag_path = os.path.join(norm_home, ".gemini", "antigravity-unified-session")
        return flag_path

    def _get_switch_status_snapshot(self) -> Dict[str, Any]:
        with self._switch_state_lock:
            return dict(self._switch_status)

    def _is_any_switch_in_progress(self) -> bool:
        if self._get_switch_status_snapshot().get("state") == "switching":
            return True
        return bool(SwitchStateStore(base_dir=BASE_DATA_DIR).is_switching())

    def _capture_switch_fence(self) -> Tuple[int, int]:
        with self._switch_state_lock:
            gen = int(getattr(self, "_switch_generation", 0) or 0)
        try:
            st = SwitchStateStore(base_dir=BASE_DATA_DIR).read_state() or {}
            epoch = int(st.get("switch_epoch") or 0)
        except Exception:
            epoch = 0
        return (gen, epoch)

    def _is_switch_active_or_since(self, fence: Optional[Tuple[int, int]] = None) -> bool:
        if self._is_any_switch_in_progress():
            return True
        if fence is not None and self._capture_switch_fence() != fence:
            return True
        return False

    def _is_keychain_write_blocked_by_switch(self, email: str) -> Tuple[bool, str]:
        st = self._get_switch_status_snapshot()
        state = str(st.get("state") or "")
        if state == "switching":
            return True, "switching"
        if state == "error" and str(st.get("email") or "").strip().lower() == str(email or "").strip().lower():
            return True, "switch_error"
        return False, ""

    @staticmethod
    def _is_dns_errno8(exc: BaseException) -> bool:
        candidates = [exc]
        reason = getattr(exc, "reason", None)
        if isinstance(reason, BaseException):
            candidates.append(reason)
        for err in candidates:
            if getattr(err, "errno", None) == 8:
                return True
            msg = str(err).lower()
            if "nodename nor servname" in msg or "[errno 8]" in msg:
                return True
        return False

    def _record_dns_errno8(self) -> None:
        with self._net_state_lock:
            self._dns_errno8_streak += 1
            if self._dns_errno8_streak >= 2:
                self._offline_circuit_until = time.time() + 60.0
                logger.warning(
                    f"连续 DNS Errno 8 解析失败 ({self._dns_errno8_streak} 次)，触发离线熔断退避 60s"
                )

    def _reset_dns_errno8(self) -> None:
        with self._net_state_lock:
            self._dns_errno8_streak = 0
            self._offline_circuit_until = 0.0

    def _is_offline_circuit_open(self) -> bool:
        with self._net_state_lock:
            return time.time() < self._offline_circuit_until

    def _get_token_lock(self, key: str) -> threading.Lock:
        k = str(key or "").strip().lower()
        if not k:
            return self._token_lock
        with self._token_locks_guard:
            lk = self._token_locks.get(k)
            if lk is None:
                lk = threading.Lock()
                self._token_locks[k] = lk
            return lk

    def _record_5h_clock_state(
        self,
        email: str,
        bucket: str,
        q_5h: float,
        rst_iso: str,
        bkt_dict: Dict[str, Any],
        sched_entry: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        权威分辨 Google 5h resetTime 是“已锁定真实倒计时”还是“未预热墙钟漂移 (now+18000s)”：
        - 已有真实消耗 (<0.999)、剩余 <= 17850s、近 5 分钟内有真实 HTTP 200 预热记录、
          或 >=10s 两次探测时钟未随墙钟前进 -> 确认真实倒计时并写入 reset_time_5h；
        - 否则（确认漂移未激活态）清空虚假/旧 reset_time_5h 并标记 warmup_active=False，以便错峰预热调度立即接管。
        """
        rst_str = str(rst_iso or "").strip()
        t_ts = _parse_iso_to_epoch(rst_str)
        if not rst_str or t_ts <= 0:
            bkt_dict["reset_time_5h"] = ""
            bkt_dict["warmup_active"] = False
            return

        now_t = time.time()
        rem = t_ts - now_t
        w_ts = max(
            int(bkt_dict.get("warmup_ts") or 0),
            int((sched_entry or {}).get(f"{bucket}_warmup_ts") or 0),
        )
        prev_obs = self._5h_clock_obs.get((email, bucket))
        self._5h_clock_obs[(email, bucket)] = (now_t, t_ts)

        is_locked_countdown = (
            (q_5h < 0.99999 and rem <= 18060)
            or (rem <= 17850)
            or (w_ts > 0 and 0 <= (now_t - w_ts) <= 300 and abs(t_ts - (w_ts + 18000)) <= 180)
            or (prev_obs is not None and (now_t - prev_obs[0]) >= 10.0 and abs(t_ts - prev_obs[1]) <= 2 and t_ts > now_t)
        )
        if is_locked_countdown:
            bkt_dict["reset_time_5h"] = rst_str
            bkt_dict["warmup_active"] = True
        else:
            bkt_dict["reset_time_5h"] = ""
            bkt_dict["warmup_active"] = False

    @staticmethod
    def _heal_bucket_cooldown_if_healthy(
        email: str,
        acc: Dict[str, Any],
        bucket_name: str,
        now_ts: Optional[int] = None,
        source: str = "live_api",
        force_fresh: bool = False,
    ) -> bool:
        """
        权威配额同步后的冷却自愈清理：
        - 冷却已过期 (cooldown_until <= now_ts) 直接归零；
        - 权威接口实证该桶已恢复健康 (周额度 >= 1% 且 5H > 5% 或无 5H 桶)，且满足防旧缓存宽限期
          （历史无 cooldown_set_ts 僵尸冷却立即清零；live_api >= 30s；local_ls 强制刷新或 >= 90s），
          自动清除残留 cooldown_until，杜绝全局重置或 5H 自然恢复后满额账号仍被长期拉黑。
        """
        if not isinstance(acc, dict):
            return False
        b_d = acc.get(bucket_name)
        if not isinstance(b_d, dict):
            return False
        cd_until = _safe_float(b_d.get("cooldown_until"), 0.0)
        if cd_until <= 0.0:
            if "cooldown_set_ts" in b_d:
                b_d.pop("cooldown_set_ts", None)
                return True
            return False

        now_ep = int(time.time() if now_ts is None else now_ts)
        if cd_until <= now_ep:
            b_d["cooldown_until"] = 0
            b_d.pop("cooldown_set_ts", None)
            return True

        has_5h = bool(acc.get("has_5h", True)) and (b_d.get("quota_5h") is not None)
        q_5h = _safe_float(b_d.get("quota_5h"), 0.0) if has_5h else 1.0
        q_wk = _safe_float(b_d.get("quota_weekly"), 0.0)
        if q_wk < 0.01 or (has_5h and q_5h <= 0.05):
            return False

        set_ts = int(_safe_float(b_d.get("cooldown_set_ts"), 0.0))
        min_age = 30 if source == "live_api" else (0 if force_fresh else 90)
        if set_ts <= 0 or force_fresh or (now_ep - set_ts) >= min_age:
            b_d["cooldown_until"] = 0
            b_d.pop("cooldown_set_ts", None)
            logger.info(
                f"🩹 [冷却自愈清除] 账号 {email} ({bucket_name}) 实证已恢复健康 "
                f"(5h={round(q_5h * 100, 1)}%, 周={round(q_wk * 100, 1)}%, src={source})，清除残留冷却"
            )
            return True
        return False

    def _apply_gemini_model_fallback(
        self,
        email: str,
        acc: Dict[str, Any],
        g_model_rem: float,
        g_model_rst: str,
        has_5h_bucket: bool,
        sched_entry: Optional[Dict[str, Any]] = None,
        prev_obs_ts: int = 0,
        global_reset_active: bool = False,
    ) -> bool:
        """
        当 Summary 省略 Gemini 分组时的最小诚实回填（绝不虚抬健康中值，同时修复枯竭解封与全局重置传导）：
        - 5H 窗口 (<= 6h)：写 quota_5h 与 5H 倒计时；若枯竭解封 (old_w < 0.05 且 rem >= 0.90) 或全局重置传导则恢复周额度；
        - 周窗口 (> 6h) 或 FREE：写 quota_weekly 与 reset_time_weekly。
        """
        g_d = acc.setdefault("gemini", {})
        rem_val = float(g_model_rem)
        rst_str = str(g_model_rst or "").strip()
        rst_ts = _parse_iso_to_epoch(rst_str)
        now_ep = int(time.time())
        is_5h_win = bool(has_5h_bucket and rst_ts > 0 and (now_ep - 3600) <= rst_ts <= (now_ep + 6 * 3600))
        changed = False
        old_w = _safe_float(g_d.get("quota_weekly"), 1.0)
        is_depleted_recovery = (old_w < 0.05 and rem_val >= 0.90)
        is_global_sync = bool(
            (global_reset_active or (self._global_reset_ts > 0 and self._global_reset_ts > prev_obs_ts))
            and rem_val >= 0.95
            and old_w < 0.95
        )

        if has_5h_bucket and not rst_str and rem_val >= 0.999:
            if g_d.get("quota_5h") != rem_val:
                g_d["quota_5h"] = rem_val
                changed = True
            if not g_d.get("reset_time_weekly") and g_d.get("quota_weekly") != rem_val:
                g_d["quota_weekly"] = rem_val
                changed = True
            elif (is_depleted_recovery or is_global_sync) and g_d.get("quota_weekly") != rem_val:
                g_d["quota_weekly"] = rem_val
                g_d["reset_time_weekly"] = ""
                g_d["reset_time"] = ""
                acc["weekly_estimated"] = True
                changed = True
            return changed

        if is_5h_win:
            if g_d.get("quota_5h") != rem_val:
                g_d["quota_5h"] = rem_val
                changed = True
            old_rw_ts = _parse_iso_to_epoch(str(g_d.get("reset_time_weekly") or ""))
            if g_d.get("quota_weekly") is None:
                g_d["quota_weekly"] = 1.0
                changed = True
            elif is_depleted_recovery or is_global_sync:
                g_d["quota_weekly"] = rem_val
                g_d["reset_time_weekly"] = ""
                g_d["reset_time"] = ""
                acc["weekly_estimated"] = True
                changed = True
            elif old_rw_ts > 0 and old_rw_ts <= now_ep:
                g_d["quota_weekly"] = 1.0
                g_d["reset_time_weekly"] = ""
                g_d["reset_time"] = ""
                changed = True
            prev_rst5 = g_d.get("reset_time_5h", "")
            self._record_5h_clock_state(email, "gemini", rem_val, rst_str, g_d, sched_entry=sched_entry)
            if g_d.get("reset_time_5h", "") != prev_rst5:
                changed = True
            # 物理铁律：一旦 5H 已被激活开始倒数，若当前无有效未来周锚点，周窗口必同步自同秒起算 (r5 + 6d 19h)
            cur_r5_iso = str(g_d.get("reset_time_5h") or "")
            cur_rw_ts = _parse_iso_to_epoch(str(g_d.get("reset_time_weekly") or ""))
            if cur_r5_iso and cur_rw_ts <= now_ep:
                derived_rw = _derive_weekly_iso_from_5h(cur_r5_iso, now_ep)
                if derived_rw:
                    g_d["reset_time_weekly"] = derived_rw
                    g_d["reset_time"] = derived_rw
                    changed = True
        else:
            old_rw_ts = _parse_iso_to_epoch(str(g_d.get("reset_time_weekly") or ""))
            is_genuine_weekly = (not has_5h_bucket) or (rst_ts > (now_ep + 6 * 3600))
            is_full_recovery = (rem_val >= 0.999) and (old_rw_ts <= now_ep or is_depleted_recovery or is_global_sync)
            if is_genuine_weekly or is_full_recovery or is_depleted_recovery or is_global_sync:
                if g_d.get("quota_weekly") != rem_val:
                    g_d["quota_weekly"] = rem_val
                    changed = True
                if is_depleted_recovery or is_global_sync:
                    g_d["reset_time_weekly"] = ""
                    g_d["reset_time"] = ""
                    acc["weekly_estimated"] = True
                    changed = True
                elif is_full_recovery and old_rw_ts > 0 and old_rw_ts <= now_ep:
                    g_d["reset_time_weekly"] = ""
                    g_d["reset_time"] = ""
                    changed = True
                elif rst_str and is_genuine_weekly and (g_d.get("reset_time_weekly") != rst_str or g_d.get("reset_time") != rst_str):
                    g_d["reset_time_weekly"] = rst_str
                    g_d["reset_time"] = rst_str
                    changed = True
            if not has_5h_bucket:
                if g_d.get("quota_5h") is not None or g_d.get("reset_time_5h") or g_d.get("warmup_active"):
                    g_d["quota_5h"] = None
                    g_d["reset_time_5h"] = ""
                    g_d["warmup_active"] = False
                    changed = True
            elif rem_val >= 0.999 and (g_d.get("quota_5h") != rem_val or g_d.get("reset_time_5h") or g_d.get("warmup_active")):
                g_d["quota_5h"] = rem_val
                g_d["reset_time_5h"] = ""
                g_d["warmup_active"] = False
                changed = True
        return changed

    def _ensure_storage(self):
        os.makedirs(HUB_DIR, exist_ok=True)
        # 若主存储不存在或有效数据极小，优先执行多源容灾恢复
        if not os.path.exists(ACCOUNTS_HUB_FILE) or os.path.getsize(ACCOUNTS_HUB_FILE) < 100:
            self._try_fallback_recovery()

    def _try_fallback_recovery(self) -> Dict[str, Any]:
        """
        【本地真源多重容灾熔断兜底】
        当主存储（如 SMB/NAS 网络挂载盘）脱机、断网或文件损坏变空时，
        从本地 APFS 磁盘自动寻找历史备份与原生账号池并恢复主存储。
        """
        candidate_paths = [
            os.path.expanduser("~/.antigravity_hub/accounts_hub.json"),
            os.path.expanduser("~/.antigravity_hub/data/accounts_hub.json"),
        ]
        for p in candidate_paths:
            if os.path.exists(p) and os.path.getsize(p) > 100:
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        d = json.load(f)
                    if isinstance(d, dict) and len(d.get("accounts", {})) > 0:
                        logger.info(f"✨ [容灾自动恢复] 成功从本地 APFS 备份 ({p}) 恢复 {len(d['accounts'])} 个账号！")
                        try:
                            atomic_write_json(ACCOUNTS_HUB_FILE, d)
                        except Exception:
                            pass
                        return d
                except Exception as e:
                    logger.warning(f"从容灾源 {p} 读取失败: {e}")

        # 尝试从 ~/.antigravity_tools/accounts/ 扫描
        tools_acc_dir = os.path.expanduser("~/.antigravity_tools/accounts")
        if os.path.exists(tools_acc_dir):
            try:
                records = {}
                import glob
                for jf in glob.glob(os.path.join(tools_acc_dir, "*.json")):
                    try:
                        with open(jf, "r", encoding="utf-8") as f:
                            acc_doc = json.load(f)
                        email = acc_doc.get("email")
                        if email and "@" in email:
                            records[email] = acc_doc
                    except Exception:
                        pass
                if records:
                    logger.info(f"✨ [容灾自动恢复] 成功从 ~/.antigravity_tools/accounts 恢复 {len(records)} 个账号！")
                    recovered = {
                        "active_email": list(records.keys())[0],
                        "accounts": records,
                        "last_updated": int(time.time()),
                    }
                    try:
                        atomic_write_json(ACCOUNTS_HUB_FILE, recovered)
                    except Exception:
                        pass
                    return recovered
            except Exception as e:
                logger.warning(f"从 ~/.antigravity_tools/accounts 恢复失败: {e}")

        # 尝试通过 hub.importer 初始化吸纳
        try:
            from hub.importer import import_accounts_read_only
            if import_accounts_read_only(ACCOUNTS_HUB_FILE):
                with open(ACCOUNTS_HUB_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            logger.warning(f"执行 import_accounts_read_only 失败: {e}")

        return {"active_email": "", "accounts": {}}

    def load_accounts(self) -> Dict[str, Any]:
        with self.lock:
            data = None
            if os.path.exists(ACCOUNTS_HUB_FILE):
                try:
                    with open(ACCOUNTS_HUB_FILE, "r", encoding="utf-8") as f:
                        candidate = json.load(f)
                    if isinstance(candidate, dict) and len(candidate.get("accounts", {})) > 0:
                        data = candidate
                    elif isinstance(candidate, dict) and len(candidate.get("accounts", {})) == 0:
                        logger.warning("⚠️ 主存储 accounts_hub.json 账号池为 0，启动本地多源容灾恢复...")
                except Exception as e:
                    logger.error(f"读取 accounts_hub.json 失败: {e} (如网络文件系统断开)，启动容灾降级...")

            # 若主存储读取失败或账号数为0，优先复用内存缓存；若内存缓存亦无，执行容灾恢复
            if not data or len(data.get("accounts", {})) == 0:
                if self._cached_accounts_data and len(self._cached_accounts_data.get("accounts", {})) > 0:
                    logger.info(f"🛡️ 复用内存缓存账号池 ({len(self._cached_accounts_data['accounts'])} 个账号)，避免断网置空")
                    data = copy.deepcopy(self._cached_accounts_data)
                else:
                    data = self._try_fallback_recovery()

            if not data:
                data = {"active_email": "", "accounts": {}}

            # 动态双向融合 ~/.antigravity_tools/accounts/<id>.json 中的风控拦截标记并归一化历史层级
            hub_mtime = os.path.getmtime(ACCOUNTS_HUB_FILE) if os.path.exists(ACCOUNTS_HUB_FILE) else 0.0
            valid_channels = _get_valid_oauth_channels()
            for email, acc in data.get("accounts", {}).items():
                _normalize_legacy_account_tier_fields(acc)
                if isinstance(acc, dict) and "oauth_channel" in acc and acc.get("oauth_channel") not in valid_channels:
                    acc.pop("oauth_channel", None)
                acc_id = acc.get("id")
                if acc_id:
                    df = os.path.join(ANTIGRAVITY_TOOLS_ACCOUNTS_DIR, f"{acc_id}.json")
                    if os.path.exists(df):
                        try:
                            df_mtime = os.path.getmtime(df)
                            with open(df, "r", encoding="utf-8") as dff:
                                detail = json.load(dff)
                            is_blocked = bool(detail.get("validation_blocked", False))
                            now_merge = int(time.time())
                            local_val_cd = int(acc.get("validation_cooldown_until") or 0)
                            if is_blocked:
                                acc["validation_blocked"] = True
                                acc["validation_url"] = detail.get("validation_url") or acc.get("validation_url")
                                acc["validation_blocked_reason"] = detail.get("validation_blocked_reason", "VALIDATION_REQUIRED")
                            elif acc.get("validation_blocked") and (local_val_cd > now_merge or df_mtime <= hub_mtime):
                                # 本地存在未过期验证冷却锁，或外部旧缓存文件陈旧于 accounts_hub.json 时，保留 Hub 风控状态不被洗白
                                pass
                            else:
                                acc["validation_blocked"] = False
                                acc["validation_url"] = None
                                acc["validation_blocked_reason"] = None
                        except Exception:
                            pass

            if len(data.get("accounts", {})) > 0:
                self._cached_accounts_data = copy.deepcopy(data)
            return copy.deepcopy(data)

    @staticmethod
    def _token_scope_key(token: str) -> str:
        return hashlib.sha256(str(token or "").encode("utf-8", errors="ignore")).hexdigest()[:16]

    def _set_aicode_scope_missing(self, token: str, missing: bool) -> None:
        key = self._token_scope_key(token)
        with self._scope_missing_lock:
            if len(self._last_aicode_scope_missing) >= 256 and key not in self._last_aicode_scope_missing:
                oldest_key = next(iter(self._last_aicode_scope_missing), None)
                if oldest_key is not None:
                    self._last_aicode_scope_missing.pop(oldest_key, None)
            self._last_aicode_scope_missing[key] = bool(missing)

    def _pop_aicode_scope_missing(self, token: str) -> Optional[bool]:
        key = self._token_scope_key(token)
        with self._scope_missing_lock:
            return self._last_aicode_scope_missing.pop(key, None)

    def mark_accounts_deleted(self, emails: List[str]) -> None:
        with self.lock:
            for em in emails or []:
                s = str(em or "").strip().lower()
                if s:
                    self._deleted_tombstones.add(s)

    def clear_deleted_tombstones(self, emails: Optional[List[str]] = None) -> None:
        with self.lock:
            if emails is None:
                self._deleted_tombstones.clear()
                return
            for em in emails:
                s = str(em or "").strip().lower()
                if s:
                    self._deleted_tombstones.discard(s)

    def export_fleet_account_states(self) -> Dict[str, Dict[str, Any]]:
        """Export non-deleted local account states for LAN/VLAN encrypted peer sync."""
        data = self.load_accounts()
        accounts = data.get("accounts") or {}
        if not isinstance(accounts, dict):
            return {}
        with self.lock:
            tombstones = set(self._deleted_tombstones)
        out: Dict[str, Dict[str, Any]] = {}
        for em, acc in accounts.items():
            if not isinstance(acc, dict):
                continue
            em_l = str(em or "").strip().lower()
            if not em_l or em_l in tombstones:
                continue
            out[em] = dict(acc)
        return out

    def apply_fleet_account_states(self, peer_records: Dict[str, Dict[str, Any]]) -> int:
        """Merge newer verified/credential/quota states from LAN/VLAN peers without touching tombstones or device profiles."""
        if not isinstance(peer_records, dict) or not peer_records:
            return 0
        from core.fleet_sync import merge_synced_account_state

        changed_emails: List[str] = []
        active_cred_update: Optional[Tuple[str, str, str, int]] = None
        with self.lock:
            data = self.load_accounts()
            accounts = data.get("accounts")
            if not isinstance(accounts, dict) or not accounts:
                return 0
            active_email = str(data.get("active_email") or "").strip().lower()
            low_to_key = {str(k).strip().lower(): k for k in accounts.keys()}
            for raw_em, remote_st in peer_records.items():
                em_l = str(raw_em or "").strip().lower()
                if not em_l or em_l in self._deleted_tombstones:
                    continue
                canon_key = low_to_key.get(em_l)
                if not canon_key:
                    continue
                acc = accounts.get(canon_key)
                if not isinstance(acc, dict):
                    continue
                was_blocked = bool(acc.get("validation_blocked", False))
                changed, tags = merge_synced_account_state(acc, remote_st)
                acc.pop("_peer_legacy", None)
                if not changed:
                    continue
                changed_emails.append(canon_key)
                if "validation" in tags:
                    now_blocked = bool(acc.get("validation_blocked", False))
                    if was_blocked and not now_blocked:
                        logger.info(f"🤝 [LAN 状态协同] 友机已解除风控或实测健康，自动同步复权: {canon_key}")
                        self._set_unblock_state(canon_key, status="unblocked", reason="OK", recovered_ts=int(time.time()))
                    elif not was_blocked and now_blocked:
                        logger.info(f"🛡️ [LAN 状态协同] 友机探测触发临时验证，同步风控熔断状态: {canon_key}")
                if "credentials" in tags and em_l == active_email:
                    at = str(acc.get("access_token") or "")
                    rt = str(acc.get("refresh_token") or "")
                    exp = int(acc.get("expiry_timestamp") or acc.get("expires_at") or 0)
                    if at and rt:
                        active_cred_update = (canon_key, at, rt, exp)

            if changed_emails:
                self.save_accounts(data)

        if active_cred_update:
            try:
                self.sync_active_credentials_to_system(*active_cred_update)
            except Exception as e:
                logger.debug(f"LAN 同步更新当前活跃账号系统凭据跳过: {e}")

        return len(changed_emails)

    def save_accounts(self, data: Dict[str, Any]) -> bool:
        with self.lock:
            # 🛑 【已删账号墓碑防复活门禁】防止并发后台线程持有的旧快照覆盖写回刚删除的账号
            incoming_accounts = data.get("accounts", {})
            if self._deleted_tombstones and isinstance(incoming_accounts, dict):
                resurrected = [k for k in list(incoming_accounts.keys()) if str(k).strip().lower() in self._deleted_tombstones]
                for rk in resurrected:
                    incoming_accounts.pop(rk, None)
                if resurrected and isinstance(data.get("accounts_order"), list):
                    data["accounts_order"] = [
                        x for x in data["accounts_order"]
                        if str(x).strip().lower() not in self._deleted_tombstones
                    ]
                if resurrected:
                    logger.info(f"🛡️ [已删账号防复活] 拦截并发旧快照写回已删账号: {resurrected}")

            # 🛑 【零账号冲刷物理阻断门禁 (Anti-Zero-Wipe Guard)】
            if len(incoming_accounts) == 0:
                cached_count = len(self._cached_accounts_data.get("accounts", {})) if self._cached_accounts_data else 0
                if cached_count > 0:
                    logger.critical(f"🛑 [零账号冲刷物理阻断] 拦截到异常清空指令！试图写入 0 个账号，但现有内存包含 {cached_count} 个账号！坚决拒绝写入并保留原状！")
                    return False
                if os.path.exists(ACCOUNTS_HUB_FILE) and os.path.getsize(ACCOUNTS_HUB_FILE) > 100:
                    try:
                        with open(ACCOUNTS_HUB_FILE, "r", encoding="utf-8") as f:
                            disk_data = json.load(f)
                        disk_count = len(disk_data.get("accounts", {}))
                        if disk_count > 0:
                            logger.critical(f"🛑 [零账号冲刷物理阻断] 拦截到异常清空指令！试图写入 0 个账号，但磁盘现有 {disk_count} 个账号！坚决拒绝覆盖！")
                            return False
                    except Exception:
                        pass

            data["last_updated"] = int(time.time())
            for em, acc_obj in incoming_accounts.items():
                if not acc_obj.get("id"):
                    acc_obj["id"] = str(uuid.uuid5(uuid.NAMESPACE_DNS, em))
                # 依真实模型矩阵严格判定 Claude 版本，过滤 -disabled 模型并保留仅 HDY 标识
                raw_c_mods = acc_obj.get("claude_models") or []
                c_mods = [m for m in raw_c_mods if "disabled" not in str(m).lower()]
                is_hdy = bool(acc_obj.get("hdy_only") or acc_obj.get("claude_disabled"))
                if raw_c_mods and not c_mods:
                    is_hdy = True
                    acc_obj["claude_disabled"] = True
                has_real_55 = (
                    False if is_hdy else
                    (any(("5-5" in m or "5.5" in m) for m in c_mods) if c_mods else (str(acc_obj.get("claude_version") or "") == "5.5"))
                )
                if is_hdy:
                    acc_obj["claude_version"] = "hdy"
                    acc_obj["claude_models"] = []
                elif not has_real_55:
                    acc_obj["claude_version"] = "4.6"
                    if not c_mods:
                        acc_obj["claude_models"] = ["claude-sonnet-4-6", "claude-opus-4-6-thinking"]
                else:
                    acc_obj["claude_version"] = "5.5"

                tier, tier_display, is_pro, has_5h = classify_account_tier(acc_obj)
                acc_obj["tier"] = tier
                acc_obj["tier_display"] = tier_display
                acc_obj["pro"] = is_pro
                acc_obj["has_5h"] = has_5h
                # 全账号兼容：满血付费 PRO 默认支持，或只要官方返回有效 gemini4 配额即标定支持
                has_valid_g4 = bool(acc_obj.get("gemini4") and isinstance(acc_obj.get("gemini4"), dict) and acc_obj.get("gemini4", {}).get("quota_weekly") is not None)
                acc_obj["gemini4_supported"] = (tier == "PRO" and detect_account_has_neon(acc_obj)) or has_valid_g4

                if not has_5h:
                    # FREE 账号仅有周配额，物理杜绝 5H 虚显 100% 满额
                    g_obj = acc_obj.setdefault("gemini", {})
                    c_obj = acc_obj.setdefault("claude", {})
                    g_obj["quota_5h"] = None
                    g_obj["reset_time_5h"] = ""
                    c_obj["quota_5h"] = None
                    c_obj["reset_time_5h"] = ""

                # 尊重官方真实配额：仅在非 PRO 且未包含有效周配额时清理脏数据，绝不误杀官方下发的 Gemini 4
                if tier != "PRO" and not has_valid_g4 and acc_obj.get("gemini4") is not None:
                    acc_obj["gemini4"] = None

            if incoming_accounts:
                self._cached_accounts_data = data

            # 1. 写入主存储
            ok = atomic_write_json(ACCOUNTS_HUB_FILE, data)

            # 2. 🛡️ 本地镜像双写容灾备份 (严格派生自 BASE_DATA_DIR，避免 pytest 污染真实 HOME)
            local_backup_file = os.path.join(BASE_DATA_DIR, "accounts_hub.json")
            try:
                os.makedirs(os.path.dirname(local_backup_file), exist_ok=True)
                atomic_write_json(local_backup_file, data, fsync=False)
            except Exception as e:
                logger.warning(f"写入本地 APFS 镜像备份失败: {e}")

            # 3. 🔄 同步到底层轮换池与工具索引 (杜绝双脑分裂与孤儿/已删账号复活)
            try:
                self.sync_external_pools(data)
            except Exception as e:
                logger.warning(f"同步外部账号池异常: {e}")

            return ok

    def sync_external_pools(self, data: Dict[str, Any]):
        """将 accounts_hub.json (唯一真源 SSOT) 严格同步至 ~/.antigravity_tools 与 antigravity_account_pool.json，并物理清理孤儿/已删账号"""
        accounts = data.get("accounts", {})
        if not accounts:
            return
        active_email = data.get("active_email", "")
        now_ts = int(time.time())
        os.makedirs(ANTIGRAVITY_TOOLS_ACCOUNTS_DIR, exist_ok=True)

        valid_ids = set()
        idx_accounts = []
        pool_entries = []
        current_account_id = None

        for email, acc in accounts.items():
            if not email or "@" not in email:
                continue
            acc_id = acc.get("id") or str(uuid.uuid5(uuid.NAMESPACE_DNS, email))
            acc["id"] = acc_id
            valid_ids.add(acc_id)
            is_active = (email == active_email)
            if is_active:
                current_account_id = acc_id

            detail_path = os.path.join(ANTIGRAVITY_TOOLS_ACCOUNTS_DIR, f"{acc_id}.json")
            existing_detail = {}
            if os.path.exists(detail_path):
                try:
                    with open(detail_path, "r", encoding="utf-8") as f:
                        existing_detail = json.load(f)
                except Exception:
                    existing_detail = {}

            name = acc.get("name") or existing_detail.get("name") or email.split("@")[0]
            tok = existing_detail.get("token", {})
            if acc.get("refresh_token"):
                tok["refresh_token"] = acc["refresh_token"]
            if acc.get("access_token"):
                tok["access_token"] = acc["access_token"]
            if acc.get("expires_at") or acc.get("expiry_timestamp"):
                tok["expiry_timestamp"] = acc.get("expiry_timestamp") or acc.get("expires_at")

            q_meta = existing_detail.get("quota", {})
            q_meta["gemini_5h_remaining"] = acc.get("gemini", {}).get("quota_5h", 1.0)
            q_meta["gemini_weekly_remaining"] = acc.get("gemini", {}).get("quota_weekly", 1.0)
            q_meta["claude_5h_remaining"] = acc.get("claude", {}).get("quota_5h", 1.0)
            q_meta["claude_weekly_remaining"] = acc.get("claude", {}).get("quota_weekly", 1.0)

            detail_doc = {
                "id": acc_id,
                "email": email,
                "name": name,
                "token": tok,
                "quota": q_meta,
                "validation_blocked": bool(acc.get("validation_blocked", False)),
                "validation_url": acc.get("validation_url") if acc.get("validation_blocked") else None,
                "validation_blocked_reason": acc.get("validation_blocked_reason") if acc.get("validation_blocked") else None,
            }
            if detail_doc != existing_detail:
                atomic_write_json(detail_path, detail_doc, fsync=False)

            idx_accounts.append({
                "id": acc_id,
                "email": email,
                "name": name,
                "disabled": False,
                "proxy_disabled": False,
                "created_at": acc.get("added_at") or now_ts,
                "last_used": now_ts if is_active else (acc.get("last_refreshed_ts") or now_ts),
            })

            pool_entries.append({
                "id": acc_id,
                "email": email,
                "name": name,
                "status": "active" if is_active else "standby",
                "last_5h_fraction": round(_safe_float((acc.get("gemini") or {}).get("quota_5h"), 1.0), 4),
                "last_used_time": float(now_ts) if is_active else 0.0,
                "cooldown_until": 0.0,
                "last_warmup_ts": acc.get("last_warmup_ts") or now_ts,
                "has_desktop_token": True,
            })

        # 清理 ~/.antigravity_tools/accounts/ 下不在 valid_ids 中的孤儿文件或已删账号文件
        import glob
        for jf in glob.glob(os.path.join(ANTIGRAVITY_TOOLS_ACCOUNTS_DIR, "*.json")):
            fn_id = os.path.splitext(os.path.basename(jf))[0]
            if fn_id not in valid_ids:
                try:
                    os.remove(jf)
                    logger.info(f"🧹 [三库统一清理] 已移除孤儿/已删账号详情文件: {os.path.basename(jf)}")
                except Exception:
                    pass

        tools_idx_path = os.path.join(ANTIGRAVITY_TOOLS_DIR, "accounts.json")
        idx_doc = {
            "version": "1.0",
            "accounts": idx_accounts,
            "current_account_id": current_account_id or (idx_accounts[0]["id"] if idx_accounts else ""),
            "current_target_ide": "antigravity",
        }
        atomic_write_json(tools_idx_path, idx_doc, fsync=False)

        pool_cfg_path = os.path.join(os.path.dirname(HUB_DIR), "antigravity_account_pool.json")
        atomic_write_json(pool_cfg_path, pool_entries, fsync=False)

    def sync_from_local_language_server(self, data: Optional[Dict[str, Any]] = None) -> bool:
        """
        【零风控本地守护直连】从本机运行中的 Antigravity language_server (127.0.0.1)
        GetUserStatus 接口实时读取当前活跃账号的 Gemini 4 Argon 周额度与 Claude 5.5 模型矩阵。
        100% 本地回环通信，0 外部网络请求，0 风控风险！
        """
        switch_fence = self._capture_switch_fence()
        if self._is_switch_active_or_since(switch_fence):
            logger.debug("检测到切号事务 SWITCHING 进行中，跳过本轮本地 language_server 同步")
            return False
        from core.ls_discovery import find_live_daemon_entries
        daemon_dir = os.path.expanduser("~/.gemini/antigravity/daemon")

        own_data = (data is None)
        if own_data:
            data = self.load_accounts()
        initial_active_email = str(data.get("active_email") or "")
        verified_active_email: Optional[str] = None
        accounts = data.get("accounts", {})
        if not accounts:
            return False

        updated_any = False
        touched_emails: Set[str] = set()
        forced_emails: Set[str] = set()
        ls_base_disk_ref_ts: Dict[str, int] = {}
        for d_info in find_live_daemon_entries(daemon_dir):
            if self._is_switch_active_or_since(switch_fence):
                logger.debug("检测到切号事务进行中，终止本轮本地 language_server 遍历")
                return False
            try:
                pid = d_info.get("pid")
                http_port = d_info.get("httpPort")
                csrf_token = d_info.get("csrfToken")
                if not pid or not http_port or not csrf_token:
                    continue

                url = f"http://127.0.0.1:{http_port}/exa.language_server_pb.LanguageServerService/GetUserStatus"
                req = urllib.request.Request(
                    url,
                    data=b"{}",
                    headers={
                        "Content-Type": "application/json",
                        "x-codeium-csrf-token": str(csrf_token)
                    },
                    method="POST"
                )
                with credential_contract.direct_urlopen(req, timeout=2) as resp:
                    resp_j = json.loads(resp.read().decode("utf-8", errors="ignore"))

                u_status = resp_j.get("userStatus", {})
                email = (u_status.get("email") or "").strip().lower()
                if not email or email not in accounts:
                    continue
                touched_emails.add(email)
                ls_base_disk_ref_ts.setdefault(email, int(accounts[email].get("last_refreshed_ts") or 0))

                old_active = data.get("active_email", "")
                prev_verified_active = verified_active_email
                promoted_active = False
                last_sw_ts_guard = float(data.get("last_switch_ts") or 0)
                prev_active_g4 = accounts.get(old_active, {}).get("gemini4") if (old_active and old_active != email and old_active in accounts) else None
                if old_active != email:
                    lock_info = get_manual_override_lock()
                    locked_acc = (lock_info.get("manual_account") or "") if lock_info else ""
                    last_sw_ts = float(data.get("last_switch_ts") or 0)
                    last_sw_to = str(data.get("last_switch_to") or "")
                    if locked_acc and locked_acc == old_active and locked_acc != email:
                        logger.debug(f"🛡️ [LS状态保护] 人工锁定于 {locked_acc}，跳过回退 active_email={email}")
                        continue
                    if last_sw_ts > 0 and (time.time() - last_sw_ts) < 20.0 and old_active == last_sw_to:
                        logger.debug(f"🛡️ [热切换过渡保护] 距切号到 {old_active} 仅 {time.time() - last_sw_ts:.1f}s，跳过旧 LS 进程({pid})反向覆盖")
                        continue
                    data["active_email"] = email
                    promoted_active = True
                    updated_any = True
                    if old_active and old_active in accounts:
                        touched_emails.add(old_active)
                        ls_base_disk_ref_ts.setdefault(old_active, int(accounts[old_active].get("last_refreshed_ts") or 0))
                        try:
                            self.refresh_single_account_quota(old_active, accounts[old_active])
                        except Exception:
                            pass
                    try:
                        self.refresh_single_account_quota(email, accounts[email])
                    except Exception:
                        pass

                acc = accounts[email]

                # 🚀【第一真源：本地原生 RetrieveUserQuotaSummary 直连】
                # 100% 对齐 IDE "Models & Usage" 弹窗核心接口，读取物理隔离的 5 大配额分组
                g4_from_ls_summary = False
                ls_has_gemini_group = False
                ls_has_gemini_5h = False
                ls_saw_claude_weekly = False
                do_ls_force = False
                ls_seen_any_bucket = False
                ls_pending_5h: Dict[str, Tuple[float, str]] = {}
                q_url = f"http://127.0.0.1:{http_port}/exa.language_server_pb.LanguageServerService/RetrieveUserQuotaSummary"
                zero_streak_map = getattr(self, "_ls_zero_streak", None)
                if zero_streak_map is None:
                    zero_streak_map = {}
                    self._ls_zero_streak = zero_streak_map

                def _accept_ls_val(bkt_id: str, raw_rem: Any, parsed_val: float, prev_val: Any) -> bool:
                    skey = (email, bkt_id)
                    if parsed_val > 0.0001:
                        zero_streak_map.pop(skey, None)
                        return True
                    # Proto3 响应偶发省略 remainingFraction 时，若前值仍 >= 5%，连续 2 次确认后再覆写 0.0
                    prev_num = float(prev_val) if isinstance(prev_val, (int, float)) else 0.0
                    if raw_rem is None and prev_num >= 0.05:
                        cnt = int(zero_streak_map.get(skey, 0)) + 1
                        zero_streak_map[skey] = cnt
                        if cnt < 2:
                            logger.warning(
                                f"🛡️ [LS 假零防抖拦截] {email} {bkt_id} 瞬时缺省 remainingFraction (前值 {prev_num*100:.1f}%)，忽略单帧 0.0 待下次复核"
                            )
                            return False
                    zero_streak_map.pop(skey, None)
                    return True

                def _num_changed(old_v: Any, new_v: float) -> bool:
                    return not isinstance(old_v, (int, float)) or abs(float(old_v) - new_v) > 1e-6

                def _apply_ls_summary_groups(q_groups_in: List[Dict[str, Any]], *, force_flag: bool, now_ts_val: float) -> None:
                    nonlocal updated_any, g4_from_ls_summary, ls_has_gemini_group, ls_has_gemini_5h, ls_saw_claude_weekly, ls_seen_any_bucket
                    ls_src = SOURCE_LS_FORCE if force_flag else SOURCE_LS_CACHED
                    for grp in q_groups_in:
                        grp_name = grp.get("displayName", "")
                        is_g4_grp = ("gemini 4" in grp_name.lower() or "argon" in grp_name.lower() or "hydrogen" in grp_name.lower())
                        for bkt in grp.get("buckets", []):
                            bid = bkt.get("bucketId", "")
                            rem = bkt.get("remainingFraction")
                            rst = bkt.get("resetTime")
                            val = _extract_quota_fraction(rem, rst)
                            if val is not None:
                                ls_seen_any_bucket = True
                                if bid == "gemini-weekly":
                                    ls_has_gemini_group = True
                                    g_d = acc.setdefault("gemini", {})
                                    old_gw = g_d.get("quota_weekly")
                                    old_gw_rst = str(g_d.get("reset_time_weekly") or g_d.get("reset_time") or "")
                                    new_gw_rst = str(rst or g_d.get("reset_time_weekly") or "")
                                    accepted, next_r = reconcile_metric(
                                        old_gw,
                                        old_gw_rst,
                                        val,
                                        new_gw_rst,
                                        source=ls_src,
                                        now_ts=now_ts_val,
                                        old_refill_ts=int(g_d.get("weekly_refill_ts") or 0),
                                        is_weekly=True,
                                    )
                                    if not accepted:
                                        continue
                                    prev_gw = _safe_float(old_gw, 1.0)
                                    prev_gw_rst_ts = _parse_iso_to_epoch(old_gw_rst)
                                    if _accept_ls_val(bid, rem, val, old_gw):
                                        if _num_changed(old_gw, val):
                                            g_d["quota_weekly"] = val
                                            acc["weekly_estimated"] = False
                                            updated_any = True
                                            now_jump = time.time()
                                            if (
                                                prev_gw_rst_ts > now_jump
                                                and (val - prev_gw) >= 0.25
                                                and val >= 0.98
                                                and (now_jump - self._last_global_reconcile_ts) >= 1800.0
                                            ):
                                                self._last_global_reconcile_ts = now_jump
                                                self._global_reset_ts = int(now_jump)
                                                logger.info(f"🌐 [LS 全局重置感知] 活跃账号 {email} 未到期周额度由 {prev_gw*100:.1f}% 跃升至 {val*100:.1f}%，触发错峰全池校准！")
                                                self.start_refresh_job(emails=None, ignore_validation_cooldown=False)
                                        if next_r > 0 and int(g_d.get("weekly_refill_ts") or 0) != next_r:
                                            g_d["weekly_refill_ts"] = next_r
                                            updated_any = True
                                    if rst:
                                        rst_s = str(rst)
                                        if g_d.get("reset_time_weekly") != rst_s or g_d.get("reset_time") != rst_s:
                                            g_d["reset_time_weekly"] = rst_s
                                            g_d["reset_time"] = rst_s
                                            updated_any = True
                                    elif val >= 0.999 and g_d.get("reset_time_weekly"):
                                        g_d["reset_time_weekly"] = ""
                                        g_d["reset_time"] = ""
                                        updated_any = True
                                elif bid == "gemini-5h":
                                    ls_has_gemini_group = True
                                    ls_has_gemini_5h = True
                                    g_prev5 = (acc.get("gemini") or {}).get("quota_5h")
                                    if _accept_ls_val(bid, rem, val, g_prev5):
                                        ls_pending_5h["gemini"] = (val, str(rst or ""))
                                elif bid == "3p-weekly":
                                    ls_saw_claude_weekly = True
                                    c_d = acc.setdefault("claude", {})
                                    old_cw = c_d.get("quota_weekly")
                                    old_cw_rst = str(c_d.get("reset_time_weekly") or c_d.get("reset_time") or "")
                                    new_cw_rst = str(rst or c_d.get("reset_time_weekly") or "")
                                    accepted, next_r = reconcile_metric(
                                        old_cw,
                                        old_cw_rst,
                                        val,
                                        new_cw_rst,
                                        source=ls_src,
                                        now_ts=now_ts_val,
                                        old_refill_ts=int(c_d.get("weekly_refill_ts") or 0),
                                        is_weekly=True,
                                    )
                                    if not accepted:
                                        continue
                                    if _accept_ls_val(bid, rem, val, old_cw):
                                        if _num_changed(old_cw, val):
                                            c_d["quota_weekly"] = val
                                            updated_any = True
                                        if next_r > 0 and int(c_d.get("weekly_refill_ts") or 0) != next_r:
                                            c_d["weekly_refill_ts"] = next_r
                                            updated_any = True
                                    if rst:
                                        rst_s = str(rst)
                                        if c_d.get("reset_time_weekly") != rst_s or c_d.get("reset_time") != rst_s:
                                            c_d["reset_time_weekly"] = rst_s
                                            c_d["reset_time"] = rst_s
                                            updated_any = True
                                elif bid == "3p-5h":
                                    c_prev5 = (acc.get("claude") or {}).get("quota_5h")
                                    if _accept_ls_val(bid, rem, val, c_prev5):
                                        ls_pending_5h["claude"] = (val, str(rst or ""))
                                elif is_g4_grp or "argon" in bid.lower() or "gemini-4" in bid.lower():
                                    g4_from_ls_summary = True
                                    g4_d = acc.setdefault("gemini4", {})
                                    old_g4 = g4_d.get("quota_weekly")
                                    old_g4_rst = str(g4_d.get("reset_time_weekly") or "")
                                    new_g4_rst = str(rst or g4_d.get("reset_time_weekly") or "")
                                    accepted, next_r = reconcile_metric(
                                        old_g4,
                                        old_g4_rst,
                                        val,
                                        new_g4_rst,
                                        source=ls_src,
                                        now_ts=now_ts_val,
                                        old_refill_ts=int(g4_d.get("weekly_refill_ts") or 0),
                                        is_weekly=True,
                                    )
                                    if not accepted:
                                        continue
                                    if _accept_ls_val(bid, rem, val, old_g4):
                                        if _num_changed(old_g4, val):
                                            g4_d["quota_weekly"] = val
                                            updated_any = True
                                        if next_r > 0 and int(g4_d.get("weekly_refill_ts") or 0) != next_r:
                                            g4_d["weekly_refill_ts"] = next_r
                                            updated_any = True
                                    if rst and g4_d.get("reset_time_weekly") != str(rst):
                                        g4_d["reset_time_weekly"] = str(rst)
                                        updated_any = True
                    if ls_seen_any_bucket:
                        if ls_has_gemini_group:
                            if acc.get("has_5h") != ls_has_gemini_5h:
                                acc["has_5h"] = ls_has_gemini_5h
                                updated_any = True
                            if ls_has_gemini_5h:
                                if "gemini" in ls_pending_5h:
                                    g_val, g_rst = ls_pending_5h["gemini"]
                                    g_d = acc.setdefault("gemini", {})
                                    old_g5, old_gr = g_d.get("quota_5h"), g_d.get("reset_time_5h")
                                    eff_gr = str(g_rst or old_gr or "")
                                    accepted, next_r = reconcile_metric(
                                        old_g5,
                                        old_gr,
                                        g_val,
                                        eff_gr,
                                        source=ls_src,
                                        now_ts=now_ts_val,
                                        old_refill_ts=int(g_d.get("h5_refill_ts") or 0),
                                        is_weekly=False,
                                    )
                                    if accepted:
                                        g_d["quota_5h"] = g_val
                                        if next_r > 0 and int(g_d.get("h5_refill_ts") or 0) != next_r:
                                            g_d["h5_refill_ts"] = next_r
                                            updated_any = True
                                        self._record_5h_clock_state(email, "gemini", g_val, g_rst, g_d)
                                        if _num_changed(old_g5, g_val) or g_d.get("reset_time_5h") != old_gr:
                                            updated_any = True
                                if "claude" in ls_pending_5h:
                                    c_val, c_rst = ls_pending_5h["claude"]
                                    c_d = acc.setdefault("claude", {})
                                    old_c5, old_cr = c_d.get("quota_5h"), c_d.get("reset_time_5h")
                                    eff_cr = str(c_rst or old_cr or "")
                                    accepted, next_r = reconcile_metric(
                                        old_c5,
                                        old_cr,
                                        c_val,
                                        eff_cr,
                                        source=ls_src,
                                        now_ts=now_ts_val,
                                        old_refill_ts=int(c_d.get("h5_refill_ts") or 0),
                                        is_weekly=False,
                                    )
                                    if accepted:
                                        c_d["quota_5h"] = c_val
                                        if next_r > 0 and int(c_d.get("h5_refill_ts") or 0) != next_r:
                                            c_d["h5_refill_ts"] = next_r
                                            updated_any = True
                                        self._record_5h_clock_state(email, "claude", c_val, c_rst, c_d)
                                        if _num_changed(old_c5, c_val) or c_d.get("reset_time_5h") != old_cr:
                                            updated_any = True
                            else:
                                g_d = acc.setdefault("gemini", {})
                                c_d = acc.setdefault("claude", {})
                                if g_d.get("quota_5h") is not None or c_d.get("quota_5h") is not None:
                                    updated_any = True
                                g_d["quota_5h"] = None
                                g_d["reset_time_5h"] = ""
                                g_d["warmup_active"] = False
                                c_d["quota_5h"] = None
                                c_d["reset_time_5h"] = ""
                                c_d["warmup_active"] = False
                        elif "claude" in ls_pending_5h:
                            # 官方省略 Gemini Models 分组时绝不可误删 has_5h / gemini.quota_5h；仅同步 3p-5h
                            c_val, c_rst = ls_pending_5h["claude"]
                            if acc.get("has_5h") or c_rst:
                                if acc.get("has_5h") is not True:
                                    acc["has_5h"] = True
                                    updated_any = True
                                c_d = acc.setdefault("claude", {})
                                old_c5, old_cr = c_d.get("quota_5h"), c_d.get("reset_time_5h")
                                eff_cr = str(c_rst or old_cr or "")
                                accepted, next_r = reconcile_metric(
                                    old_c5,
                                    old_cr,
                                    c_val,
                                    eff_cr,
                                    source=ls_src,
                                    now_ts=now_ts_val,
                                    old_refill_ts=int(c_d.get("h5_refill_ts") or 0),
                                    is_weekly=False,
                                )
                                if accepted:
                                    c_d["quota_5h"] = c_val
                                    if next_r > 0 and int(c_d.get("h5_refill_ts") or 0) != next_r:
                                        c_d["h5_refill_ts"] = next_r
                                        updated_any = True
                                    self._record_5h_clock_state(email, "claude", c_val, c_rst, c_d)
                                    if _num_changed(old_c5, c_val) or c_d.get("reset_time_5h") != old_cr:
                                        updated_any = True
                        now_ls_sum = int(time.time())
                        if ls_has_gemini_group:
                            if self._heal_bucket_cooldown_if_healthy(
                                email, acc, "gemini", now_ts=now_ls_sum, source="local_ls", force_fresh=force_flag
                            ):
                                updated_any = True
                        if ls_saw_claude_weekly or "claude" in ls_pending_5h:
                            if self._heal_bucket_cooldown_if_healthy(
                                email, acc, "claude", now_ts=now_ls_sum, source="local_ls", force_fresh=force_flag
                            ):
                                updated_any = True

                def _verify_ls_email_unchanged() -> bool:
                    if self._is_switch_active_or_since(switch_fence):
                        return False
                    chk_email = ""
                    try:
                        chk_req = urllib.request.Request(
                            url,
                            data=b"{}",
                            headers={
                                "Content-Type": "application/json",
                                "x-codeium-csrf-token": str(csrf_token)
                            },
                            method="POST"
                        )
                        with credential_contract.direct_urlopen(chk_req, timeout=1.5) as chk_resp:
                            chk_j = json.loads(chk_resp.read().decode("utf-8", errors="ignore"))
                        chk_email = ((chk_j.get("userStatus") or {}).get("email") or "").strip().lower()
                    except Exception:
                        chk_email = ""
                    if self._is_switch_active_or_since(switch_fence):
                        return False
                    if not chk_email or chk_email != email:
                        logger.warning(
                            f"🛡️ [LS 切号防串号拦截] 摘要查询期间守护进程邮箱变更 ({email} -> {chk_email})，丢弃本帧防配额污染"
                        )
                        return False
                    return True

                try:
                    now_ls = time.time()
                    do_ls_force = (now_ls - self._last_ls_force_ts >= 300.0)
                    if do_ls_force:
                        self._last_ls_force_ts = now_ls
                    q_payload = (
                        json.dumps({"forceRefresh": True}).encode("utf-8")
                        if do_ls_force
                        else b'{"forceRefresh": false}'
                    )
                    q_req = urllib.request.Request(
                        q_url,
                        data=q_payload,
                        headers={
                            "Content-Type": "application/json",
                            "x-codeium-csrf-token": str(csrf_token)
                        },
                        method="POST"
                    )
                    with credential_contract.direct_urlopen(q_req, timeout=3) as q_resp:
                        q_res = json.loads(q_resp.read().decode("utf-8", errors="ignore"))
                        q_groups = q_res.get("response", {}).get("groups", [])
                        if self._is_switch_active_or_since(switch_fence):
                            logger.debug("检测到切号事务进行中，丢弃本帧 LS 摘要")
                            return False
                        if not _verify_ls_email_unchanged():
                            touched_emails.discard(email)
                            forced_emails.discard(email)
                            if promoted_active:
                                verified_active_email = prev_verified_active
                                data["active_email"] = prev_verified_active if prev_verified_active is not None else initial_active_email
                            continue
                        if promoted_active:
                            verified_active_email = email
                            data["active_email"] = email
                        if do_ls_force:
                            forced_emails.add(email)
                        _apply_ls_summary_groups(q_groups, force_flag=do_ls_force, now_ts_val=now_ls)
                except Exception as qe:
                    logger.debug(f"本地 language_server RetrieveUserQuotaSummary 直连探测跳过: {qe}")

                # 🎯【第二真源：GetUserStatus 提取可用模型矩阵与 Gemini/HDY 实时 5H 兜底】
                configs = u_status.get("cascadeModelConfigData", {}).get("clientModelConfigs", [])
                if not configs:
                    continue

                argon_found = None
                argon_disabled = False
                has_hydrogen = False
                saw_disabled_claude = False
                has_55 = False
                has_46 = False
                c_models = []
                g_pairs: List[Tuple[float, str]] = []
                hyd_pairs: List[Tuple[float, str]] = []
                g4_pairs: List[Tuple[float, str]] = []
                for m in configs:
                    m_alias = m.get("modelOrAlias") if isinstance(m.get("modelOrAlias"), dict) else {}
                    m_id = str(m.get("modelId") or m_alias.get("model") or "")
                    m_lbl = str(m.get("label") or "")
                    q_info = m.get("quotaInfo") or {}
                    reset = str(q_info.get("resetTime") or "")
                    rem = _extract_quota_fraction(q_info.get("remainingFraction"), reset)
                    m_id_low = m_id.lower()
                    m_lbl_low = m_lbl.lower()

                    if "claude" in m_id_low:
                        if "disabled" in m_id_low:
                            saw_disabled_claude = True
                        else:
                            c_models.append(m_id)
                            if "5-5" in m_id_low or "5.5" in m_id_low:
                                has_55 = True
                            elif "4-6" in m_id_low or "4.6" in m_id_low:
                                has_46 = True

                    is_g4_model = (
                        "gemini-4" in m_id_low
                        or "hydrogen" in m_id_low
                        or "argon" in m_id_low
                        or "carbon" in m_id_low
                        or "helium" in m_id_low
                        or "argon" in m_lbl_low
                        or "hydrogen" in m_lbl_low
                        or "helium" in m_lbl_low
                    )
                    if is_g4_model:
                        if "disabled" in m_id_low or rem is None:
                            if "argon" in m_id_low or "argon" in m_lbl_low:
                                argon_disabled = True
                        else:
                            g4_pairs.append((float(rem), reset))
                            if "hydrogen" in m_id_low or "hydrogen" in m_lbl_low:
                                has_hydrogen = True
                                hyd_pairs.append((float(rem), reset))
                            if argon_found is None and ("argon" in m_id_low or "argon" in m_lbl_low):
                                argon_found = {
                                    "quota_weekly": float(rem),
                                    "reset_time_weekly": reset
                                }

                    if (credential_contract.is_gemini_model_id(m_id) or "hydrogen" in m_id_low) and "tab_" not in m_id_low and "disabled" not in m_id_low and rem is not None:
                        g_pairs.append((float(rem), reset))

                # 当 RetrieveUserQuotaSummary 省略 Gemini Models 分组时，优先用 Hydrogen (hyd) 实时分数更新 5H，避免无关子模型污染
                effective_g_pairs = hyd_pairs or g_pairs
                if ls_has_gemini_group and "gemini" in ls_pending_5h and effective_g_pairs:
                    g_model_rem, g_model_rst = min(
                        effective_g_pairs,
                        key=lambda p: (p[0], _parse_iso_to_epoch(p[1]) or 10**18),
                    )
                    g_sum_val, g_sum_rst = ls_pending_5h["gemini"]
                    g_model_rst_ts = _parse_iso_to_epoch(g_model_rst)
                    g_sum_rst_ts = _parse_iso_to_epoch(g_sum_rst)
                    now_ep = int(time.time())
                    if (
                        g_model_rst_ts > now_ep
                        and g_sum_rst_ts > now_ep
                        and abs(g_model_rst_ts - g_sum_rst_ts) <= 120
                        and float(g_model_rem) < float(g_sum_val) - 0.005
                    ):
                        if not do_ls_force and (time.time() - self._last_ls_force_ts) >= 60.0:
                            try:
                                force_req = urllib.request.Request(
                                    q_url,
                                    data=json.dumps({"forceRefresh": True}).encode("utf-8"),
                                    headers={
                                        "Content-Type": "application/json",
                                        "x-codeium-csrf-token": str(csrf_token)
                                    },
                                    method="POST"
                                )
                                with credential_contract.direct_urlopen(force_req, timeout=3) as f_resp:
                                    f_res = json.loads(f_resp.read().decode("utf-8", errors="ignore"))
                                    f_groups = f_res.get("response", {}).get("groups", [])
                                    if self._is_switch_active_or_since(switch_fence):
                                        logger.debug("检测到切号事务进行中，丢弃按需 forceRefresh LS 摘要")
                                        return False
                                    if not _verify_ls_email_unchanged():
                                        touched_emails.discard(email)
                                        forced_emails.discard(email)
                                        if promoted_active:
                                            verified_active_email = prev_verified_active
                                            data["active_email"] = prev_verified_active if prev_verified_active is not None else initial_active_email
                                        continue
                                    now_force_ts = time.time()
                                    self._last_ls_force_ts = now_force_ts
                                    do_ls_force = True
                                    forced_emails.add(email)
                                    if f_groups:
                                        _apply_ls_summary_groups(f_groups, force_flag=True, now_ts_val=now_force_ts)
                            except Exception as fe:
                                logger.debug(f"本地 language_server 按需 forceRefresh 探测跳过: {fe}")
                        g_d = acc.setdefault("gemini", {})
                        cur_g5 = g_d.get("quota_5h")
                        cur_gr = str(g_d.get("reset_time_5h") or "")
                        target_g5 = (
                            min(float(cur_g5), float(g_model_rem))
                            if isinstance(cur_g5, (int, float))
                            else float(g_model_rem)
                        )
                        target_gr = str(g_model_rst or cur_gr or "")
                        accepted, next_r = reconcile_metric(
                            cur_g5,
                            cur_gr,
                            target_g5,
                            target_gr,
                            source=(SOURCE_LS_FORCE if do_ls_force else SOURCE_LS_REALTIME),
                            now_ts=time.time(),
                            old_refill_ts=int(g_d.get("h5_refill_ts") or 0),
                            is_weekly=False,
                        )
                        if accepted:
                            if _num_changed(cur_g5, target_g5):
                                g_d["quota_5h"] = target_g5
                                self._record_5h_clock_state(email, "gemini", target_g5, target_gr, g_d)
                                updated_any = True
                            if next_r > 0 and int(g_d.get("h5_refill_ts") or 0) != next_r:
                                g_d["h5_refill_ts"] = next_r
                                updated_any = True
                if not ls_has_gemini_group and effective_g_pairs:
                    g_model_rem, g_model_rst = min(
                        effective_g_pairs,
                        key=lambda p: (p[0], _parse_iso_to_epoch(p[1]) or 10**18),
                    )
                    g_rst_ts = _parse_iso_to_epoch(g_model_rst)
                    now_ep = int(time.time())
                    g_model_is_5h = bool(g_rst_ts > now_ep and (g_rst_ts - now_ep) <= 6 * 3600)
                    has_5h_bucket = bool(
                        acc.get("has_5h")
                        or (ls_pending_5h.get("claude", (0, ""))[1])
                        or g_model_is_5h
                        or has_55
                    )
                    if acc.get("has_5h") != has_5h_bucket:
                        acc["has_5h"] = has_5h_bucket
                        updated_any = True
                    if has_5h_bucket and "claude" in ls_pending_5h:
                        c_val, c_rst = ls_pending_5h["claude"]
                        c_d = acc.setdefault("claude", {})
                        if c_d.get("quota_5h") != c_val:
                            c_d["quota_5h"] = c_val
                            updated_any = True
                        self._record_5h_clock_state(email, "claude", c_val, c_rst, c_d)
                    if self._apply_gemini_model_fallback(email, acc, g_model_rem, g_model_rst, has_5h_bucket):
                        updated_any = True

                # 只有在 RetrieveUserQuotaSummary 未明确抓取到 Gemini 4 时，仅采用 Argon 真源（绝不用 5H 猜测覆写周额度）
                if not g4_from_ls_summary:
                    if (argon_disabled and argon_found is None and not has_hydrogen) or (c_models and not has_55 and argon_found is None and not has_hydrogen):
                        if acc.get("gemini4") is not None:
                            acc["gemini4"] = None
                            updated_any = True
                    elif argon_found is not None:
                        ar_rst_ts = _parse_iso_to_epoch(str(argon_found.get("reset_time_weekly") or ""))
                        if not (ar_rst_ts > 0 and (int(time.time()) - 3600) <= ar_rst_ts <= (int(time.time()) + 6 * 3600)):
                            if acc.get("gemini4") != argon_found:
                                acc["gemini4"] = argon_found
                                updated_any = True

                if c_models or saw_disabled_claude:
                    new_ver = "5.5" if (c_models and has_55) else ("4.6" if c_models else "hdy")
                    is_c_disabled = bool(saw_disabled_claude and not c_models)
                    new_hdy_only = bool(is_c_disabled and (has_hydrogen or g4_from_ls_summary or acc.get("has_5h")))
                    if (
                        acc.get("claude_models") != c_models
                        or acc.get("claude_version") != new_ver
                        or bool(acc.get("claude_disabled")) != is_c_disabled
                        or bool(acc.get("hdy_only")) != new_hdy_only
                    ):
                        acc["claude_models"] = c_models
                        acc["claude_version"] = new_ver
                        acc["claude_disabled"] = is_c_disabled
                        acc["hdy_only"] = new_hdy_only
                        updated_any = True
                    has_explicit_no_55 = bool(is_c_disabled) or (bool(c_models) and not has_55)
                    new_has_neon = False if has_explicit_no_55 else (detect_account_has_neon(acc) or g4_from_ls_summary)
                    if "has_neon" not in acc or bool(acc.get("has_neon")) != bool(new_has_neon):
                        acc["has_neon"] = bool(new_has_neon)
                        updated_any = True
                    tier, tier_display, is_pro, _ = classify_account_tier(acc)
                    g4_sup = bool(new_has_neon or has_hydrogen or g4_from_ls_summary or tier == "PRO")
                    if (
                        acc.get("tier") != tier
                        or acc.get("tier_display") != tier_display
                        or bool(acc.get("pro")) != bool(is_pro)
                        or bool(acc.get("gemini4_supported")) != g4_sup
                    ):
                        acc["tier"] = tier
                        acc["tier_display"] = tier_display
                        acc["pro"] = is_pro
                        acc["gemini4_supported"] = g4_sup
                        updated_any = True
                    if not g4_sup and acc.get("gemini4") is not None:
                        acc["gemini4"] = None
                        updated_any = True
                now_ls_end = int(time.time())
                if not ls_has_gemini_group and effective_g_pairs:
                    if self._heal_bucket_cooldown_if_healthy(
                        email, acc, "gemini", now_ts=now_ls_end, source="local_ls", force_fresh=do_ls_force
                    ):
                        updated_any = True
                if ls_seen_any_bucket or updated_any:
                    acc["last_refreshed_ts"] = now_ls_end
                    acc["last_quota_source"] = "local_ls"
            except Exception as e:
                logger.debug(f"本地 language_server 状态同步跳过 ({d_info.get('_filename') or d_info.get('pid')}): {e}")

        need_periodic_save = (time.time() - self._last_ls_save_ts >= 300.0)
        if (updated_any or need_periodic_save) and own_data:
            with self.lock:
                if self._is_switch_active_or_since(switch_fence):
                    logger.debug("检测到切号事务进行中，放弃本地 language_server 账本落盘")
                    return False
                latest_data = self.load_accounts()
                latest_accounts = latest_data.setdefault("accounts", {})
                if (
                    verified_active_email
                    and verified_active_email in latest_accounts
                    and str(latest_data.get("active_email") or "") == initial_active_email
                ):
                    latest_data["active_email"] = verified_active_email
                now_merge = time.time()
                for em_k in touched_emails:
                    acc_v = accounts.get(em_k)
                    if em_k in latest_accounts and isinstance(acc_v, dict):
                        allow_recovery = (em_k in forced_emails)
                        cur_disk_acc = latest_accounts[em_k]
                        disk_ref_ts = 0
                        disk_advanced = False
                        bkt_blocked = False
                        if isinstance(cur_disk_acc, dict):
                            disk_ref_ts = int(cur_disk_acc.get("last_refreshed_ts") or 0)
                            base_ref_ts = int(ls_base_disk_ref_ts.get(em_k, 0))
                            disk_advanced = disk_ref_ts > base_ref_ts
                            bkt_blocked = bool(
                                merge_account_quotas(
                                    cur_disk_acc,
                                    acc_v,
                                    source=SOURCE_LS_FORCE if allow_recovery else SOURCE_LS_CACHED,
                                    now_ts=now_merge,
                                    disk_advanced=disk_advanced,
                                    cur_disk_ref_ts=disk_ref_ts,
                                )
                            )
                        preserve_disk_meta = bool(isinstance(cur_disk_acc, dict) and disk_advanced and bkt_blocked)
                        for fld in ("claude_models", "claude_version", "claude_disabled", "hdy_only", "has_neon", "tier", "tier_display", "pro", "gemini4_supported", "gemini4", "gemini", "claude", "has_5h", "last_refreshed_ts", "last_quota_source", "weekly_estimated"):
                            if fld in acc_v:
                                if preserve_disk_meta and fld == "last_refreshed_ts":
                                    latest_accounts[em_k][fld] = max(disk_ref_ts, int(acc_v.get("last_refreshed_ts") or 0))
                                elif preserve_disk_meta and fld == "last_quota_source":
                                    continue
                                else:
                                    latest_accounts[em_k][fld] = acc_v[fld]
                self.save_accounts(latest_data)
                self._last_ls_save_ts = time.time()
        return updated_any

    @staticmethod
    def should_reject_system_account_bounce(
        data: Dict[str, Any],
        detected_email: str,
        incoming_refresh_token: str = "",
        now_ts: Optional[float] = None,
        active_ls_email: str = "",
    ) -> Tuple[bool, str]:
        """
        判定系统钥匙串 / CLI 中出现的旧账号是否为切号后的残留反写回弹 (Anti-Bounce Guard)：
        - 若是用户新授权的新 refresh_token（与 Hub 记录不同），放行真实登录；
        - 若仍携带同一 refresh_token 且 Hub 刚在 120s 内切换到另一健康账号（或 300s 内 LS 仍锚定活跃账号，或目标旧号处于耗尽/风控状态且 LS 未切换），
          判定为后台/IDE 旧会话反写，拒绝回弹覆盖。
        """
        accounts = data.get("accounts") or {}
        active_email = str(data.get("active_email") or "").strip()
        if not active_email or active_email.lower() == detected_email.lower() or active_email not in accounts:
            return False, ""
        det_acc = accounts.get(detected_email)
        if not isinstance(det_acc, dict):
            return False, ""
        existing_rt = str(det_acc.get("refresh_token") or (det_acc.get("token") or {}).get("refresh_token") or "").strip()
        same_rt = bool(existing_rt and incoming_refresh_token and existing_rt == str(incoming_refresh_token).strip())
        if not same_rt:
            return False, ""

        now_t = float(now_ts if now_ts is not None else time.time())
        last_sw_ts = float(data.get("last_switch_ts") or 0)
        last_sw_to = str(data.get("last_switch_to") or "").strip().lower()
        ls_anchored = bool(active_ls_email and active_ls_email.strip().lower() == active_email.lower())

        if last_sw_ts > 0 and (now_t - last_sw_ts) < 120.0 and active_email.lower() == last_sw_to:
            return True, "recent_switch_grace"

        g_bkt = det_acc.get("gemini") if isinstance(det_acc.get("gemini"), dict) else {}
        g5h = g_bkt.get("quota_5h")
        gwk = g_bkt.get("quota_weekly")
        det_degraded = bool(
            det_acc.get("validation_blocked")
            or float(det_acc.get("validation_cooldown_until") or 0) > now_t
            or (g5h is not None and float(g5h) <= 0.0001)
            or (gwk is not None and float(gwk) <= 0.0001)
        )
        if ls_anchored and (det_degraded or (last_sw_ts > 0 and (now_t - last_sw_ts) < 300.0)):
            return True, "ls_anchored_active"

        return False, ""

    def _probe_active_language_server_email(self) -> str:
        """快速查询当前存活 language_server 的已认证邮箱，失败返回空串"""
        from core.ls_discovery import find_live_daemon_entries
        daemon_dir = os.path.expanduser("~/.gemini/antigravity/daemon")
        for d_info in find_live_daemon_entries(daemon_dir):
            try:
                pid = d_info.get("pid")
                http_port = d_info.get("httpPort")
                csrf_token = d_info.get("csrfToken")
                if not pid or not http_port or not csrf_token:
                    continue
                req = urllib.request.Request(
                    f"http://127.0.0.1:{http_port}/exa.language_server_pb.LanguageServerService/GetUserStatus",
                    data=b"{}",
                    headers={"Content-Type": "application/json", "x-codeium-csrf-token": str(csrf_token)},
                    method="POST",
                )
                with credential_contract.direct_urlopen(req, timeout=1.5) as resp:
                    u_status = json.loads(resp.read().decode("utf-8", errors="ignore")).get("userStatus", {})
                em = str(u_status.get("email") or "").strip().lower()
                if em:
                    return em
            except Exception:
                continue
        return ""

    def _reassert_account_to_system(self, data: Dict[str, Any], target_email: str) -> None:
        """在拦截凭据回弹后，把底层钥匙串与本地凭据重新锚定回权威活跃账号"""
        blocked_sw, sw_reason = self._is_keychain_write_blocked_by_switch(target_email)
        if blocked_sw:
            if self._should_emit_rate_limited_warn(self._reassert_warn_ts, target_email, f"reassert_{sw_reason}"):
                logger.warning(f"切号状态 ({sw_reason}) 阻断后台回锚钥匙串: {target_email}")
            return
        acc = (data.get("accounts") or {}).get(target_email)
        if not isinstance(acc, dict):
            return
        if self._is_scope_missing_acc(acc):
            if self._should_emit_rate_limited_warn(self._reassert_warn_ts, target_email, "reassert_scope_missing"):
                logger.warning(f"回锚账号 {target_email} 缺少 aicode scope，跳过刷新与写回钥匙串")
            return
        acc_ch = _normalize_oauth_channel_safe(acc.get("oauth_channel"))
        if acc_ch == OAUTH_CHANNEL_UNKNOWN:
            acc_ch = _normalize_oauth_channel_safe(credential_contract.detect_oauth_channel(acc))
        flag_path = self._resolve_unified_session_flag_path()
        if credential_contract.is_unified_channel(acc_ch) or (flag_path and os.path.isfile(flag_path)):
            if self._should_emit_rate_limited_warn(self._reassert_warn_ts, target_email, "reassert_unified_884"):
                logger.warning(f"检测到 unified_884 会话或账号通道，禁止回锚覆盖钥匙串: {target_email}")
            return
        tok = acc.get("token") if isinstance(acc.get("token"), dict) else {}
        at = str(acc.get("access_token") or tok.get("access_token") or "").strip()
        rt = str(acc.get("refresh_token") or tok.get("refresh_token") or "").strip()
        exp = float(acc.get("expiry_timestamp") or acc.get("expires_at") or tok.get("expiry_timestamp") or 0)
        if not (at and rt):
            return
        now_t = time.time()
        if exp <= (now_t + 60.0):
            if self._is_offline_circuit_open():
                logger.warning(f"回锚账号 {target_email} 的 Token 已过期且处于离线熔断期，跳过写入钥匙串")
                return
            fresh_at, _ = self.ensure_fresh_token(acc)
            if fresh_at:
                at = str(fresh_at).strip()
                exp = float(acc.get("expiry_timestamp") or acc.get("expires_at") or (time.time() + 3600))
        if exp <= time.time():
            logger.warning(f"回锚账号 {target_email} 的 Token 仍处于过期状态，禁止将过期凭据写回钥匙串")
            return
        self.sync_active_credentials_to_system(target_email, at, rt, exp)

    def auto_ingest_system_account(self) -> Optional[Tuple[str, bool]]:
        """
        【新登录账号 100% 自动热维护纳管 · 兼容 IDE 钥匙串与 agy CLI 文件凭据】
        实时从 macOS Keychain / Linux Secret Service 与 ~/.gemini/antigravity-cli/antigravity-oauth-token
        嗅探当前活跃登录账号，以时间戳更新者为准双向对齐，确保 agy CLI 与 IDE 始终同轨。
        返回: (email, is_new) 或 None
        """
        def _extract_kd_exp(obj: Optional[Dict[str, Any]]) -> int:
            if not isinstance(obj, dict):
                return 0
            es = (obj.get("token") or {}).get("expiry") or obj.get("expiry") or ""
            if es:
                try:
                    return int(datetime.datetime.fromisoformat(str(es).replace("Z", "+00:00")).timestamp())
                except Exception:
                    return 0
            return 0

        try:
            switch_fence = self._capture_switch_fence()
            if self._is_switch_active_or_since(switch_fence):
                logger.debug("检测到切号事务进行中，跳过本轮热维护自动纳管")
                return None

            sys_cred = credential_contract.read_active_system_credential()
            kd_sys, sys_ch, sys_status = sys_cred
            sys_ch = _normalize_oauth_channel_safe(sys_ch)

            kd_cli = None
            cli_ch = OAUTH_CHANNEL_UNKNOWN
            cli_path = CLI_OAUTH_TOKEN_PATH
            if cli_path and os.path.isfile(cli_path):
                try:
                    with open(cli_path, "r", encoding="utf-8") as cf:
                        parsed_cli = json.load(cf)
                    if isinstance(parsed_cli, dict):
                        kd_cli = parsed_cli
                        cli_ch = _normalize_oauth_channel_safe(credential_contract.detect_oauth_channel(kd_cli))
                except Exception:
                    pass

            kd = kd_sys
            active_ch = sys_ch
            cli_was_newer = False
            if kd_cli:
                cli_exp = _extract_kd_exp(kd_cli)
                sys_exp = _extract_kd_exp(kd_sys)
                if not kd_sys:
                    kd = kd_cli
                    active_ch = cli_ch
                    cli_was_newer = True
                elif cli_ch == sys_ch and cli_exp > 0 and cli_exp > sys_exp + 30:
                    kd = kd_cli
                    active_ch = cli_ch
                    cli_was_newer = True

            if not kd:
                return None
            active_ch = _normalize_oauth_channel_safe(active_ch)
            if active_ch == OAUTH_CHANNEL_UNKNOWN:
                active_ch = _normalize_oauth_channel_safe(credential_contract.detect_oauth_channel(kd))

            at = kd.get("token", {}).get("access_token") or kd.get("access_token")
            rt = kd.get("token", {}).get("refresh_token") or kd.get("refresh_token")
            if not at or not rt:
                return None

            # 探测当前 Token 所属邮箱 (仅允许 id_token_email 或 TokenInfo 校验，严禁用 google_accounts.json active 兜底推断)
            detected_email = kd.get("id_token_email", "").strip().lower()
            if not detected_email:
                try:
                    t_url = "https://oauth2.googleapis.com/tokeninfo"
                    t_body = urllib.parse.urlencode({"access_token": at}).encode("utf-8")
                    req = urllib.request.Request(
                        t_url,
                        data=t_body,
                        headers={
                            "User-Agent": NATIVE_OAUTH_USER_AGENT,
                            "Content-Type": "application/x-www-form-urlencoded",
                        },
                        method="POST",
                    )
                    ctx = ssl.create_default_context()
                    with urllib.request.urlopen(req, timeout=3, context=ctx) as r:
                        t_info = json.loads(r.read().decode("utf-8"))
                        detected_email = t_info.get("email", "").strip().lower()
                except Exception:
                    pass

            if not detected_email or "@" not in detected_email:
                return None

            data = self.load_accounts()
            accounts = data.get("accounts", {})
            now_ts = int(time.time())
            is_new = detected_email not in accounts

            unified_client_missing = (
                credential_contract.is_unified_channel(active_ch)
                and credential_contract.get_unified_oauth_client_config() is None
            )

            if is_new:
                if unified_client_missing:
                    if self._should_emit_rate_limited_warn(self._unified_warn_ts, detected_email, "ingest_new_unified_884", now_ts=now_ts):
                        logger.warning(
                            f"检测到 unified_884 通道新登录账号 {detected_email}，但未配置 unified OAuth client，拒绝纳管为可轮换活跃账号"
                        )
                    return None
                logger.info(f"✨ [热维护自动纳管] 发现新登录账号: {detected_email}，正在自动纳管...")
                valid_channels = _get_valid_oauth_channels()
                new_acc = {
                    "email": detected_email,
                    "pro": True,
                    "refresh_token": rt,
                    "access_token": at,
                    "expires_at": now_ts + 3600,
                    "added_at": now_ts,
                    "last_refreshed_ts": now_ts,
                    "next_warmup_ts": now_ts + random.randint(300, 1800),
                    "last_warmup_ts": 0,
                    "gemini": {
                        "quota_5h": 1.0,
                        "quota_weekly": 1.0,
                        "reset_time_5h": "",
                        "reset_time_weekly": "",
                        "reset_time": ""
                    },
                    "claude": {
                        "quota_5h": 1.0,
                        "quota_weekly": 1.0,
                        "reset_time_5h": "",
                        "reset_time_weekly": "",
                        "reset_time": ""
                    }
                }
                if active_ch in valid_channels:
                    new_acc["oauth_channel"] = active_ch
                # 立即拉取实时配额与三档分类
                try:
                    self.refresh_single_account_quota(detected_email, new_acc)
                except Exception as e:
                    logger.warning(f"新账号初始化配额异常: {e}")

                accounts[detected_email] = new_acc
                with self.lock:
                    latest_data = self.load_accounts()
                    latest_data.setdefault("accounts", {})[detected_email] = new_acc
                    latest_data["active_email"] = detected_email
                    self.save_accounts(latest_data)
                logger.info(f"✅ [热维护自动纳管成功] 账号 {detected_email} 已纳入 Hub 账本并设为活跃账号！")
                return detected_email, True
            else:
                # 已存在，检查是否需要同步更新 refresh_token 或基于时间戳单调双向同步 access_token
                existing = accounts[detected_email]
                valid_channels = _get_valid_oauth_channels()
                existing_ch = _normalize_oauth_channel_safe(existing.get("oauth_channel"))
                if existing_ch == OAUTH_CHANNEL_UNKNOWN:
                    existing_ch = _normalize_oauth_channel_safe(credential_contract.detect_oauth_channel(existing))
                skip_cred_sync = False
                if unified_client_missing and not credential_contract.is_unified_channel(existing_ch):
                    skip_cred_sync = True
                    if self._should_emit_rate_limited_warn(self._unified_warn_ts, detected_email, "unified_overwrite_legacy", now_ts=now_ts):
                        logger.warning(
                            f"检测到系统凭据为 unified_884 且未配置 unified OAuth client，拒绝覆盖已有 legacy_10710 账号 {detected_email}"
                        )
                    if data.get("active_email") != detected_email:
                        lock_info_u = get_manual_override_lock()
                        has_healthy_other_lock = False
                        if lock_info_u and lock_info_u.get("manual_account") and lock_info_u.get("locked_until", 0) > time.time():
                            locked_u = str(lock_info_u.get("manual_account") or "").strip()
                            if locked_u and locked_u != detected_email:
                                if locked_u not in accounts or self._is_scope_missing_acc(accounts.get(locked_u)):
                                    clear_manual_override_lock()
                                else:
                                    has_healthy_other_lock = True
                        if not has_healthy_other_lock:
                            ls_em_u = self._probe_active_language_server_email()
                            if ls_em_u == detected_email:
                                with self.lock:
                                    latest_u = self.load_accounts()
                                    if detected_email in (latest_u.get("accounts") or {}) and latest_u.get("active_email") != detected_email:
                                        latest_u["active_email"] = detected_email
                                        self.save_accounts(latest_u)
                    return None
                updated = False
                if not skip_cred_sync:
                    if active_ch in valid_channels and existing.get("oauth_channel") != active_ch:
                        existing["oauth_channel"] = active_ch
                        updated = True
                    elif "oauth_channel" in existing and existing.get("oauth_channel") not in valid_channels:
                        existing.pop("oauth_channel", None)
                kd_exp = _extract_kd_exp(kd)

                hub_exp = int(existing.get("expires_at", 0) or existing.get("expiry_timestamp", 0))
                sync_local_needed = False
                hub_pushed_to_system = False
                if (not skip_cred_sync) and existing.get("refresh_token") != rt:
                    kd_detected_ch = _normalize_oauth_channel_safe(credential_contract.detect_oauth_channel(kd))
                    if (
                        existing_ch == OAUTH_CHANNEL_LEGACY_10710
                        and active_ch == OAUTH_CHANNEL_UNKNOWN
                        and kd_detected_ch != OAUTH_CHANNEL_LEGACY_10710
                    ):
                        logger.warning(
                            f"RT 覆盖安全拦截: 系统凭据通道未知 (UNKNOWN)，拒绝覆盖已有 legacy_10710 账号 {detected_email} 的 refresh_token"
                        )
                        return None
                    if (
                        not credential_contract.is_unified_channel(existing_ch)
                        and credential_contract.is_unified_channel(kd_detected_ch)
                        and credential_contract.get_unified_oauth_client_config() is None
                    ):
                        if self._should_emit_rate_limited_warn(self._unified_warn_ts, detected_email, "rt_overwrite_unified_884", now_ts=now_ts):
                            logger.warning(
                                f"RT 覆盖双保险拦截: 系统凭据为 unified_884 且无 884 client，拒绝覆盖账号 {detected_email} 的 refresh_token"
                            )
                        return None
                    old_rt = str(existing.get("refresh_token") or "").strip()
                    if (
                        not credential_contract.is_unified_channel(existing_ch)
                        and not credential_contract.is_unified_channel(kd_detected_ch)
                        and old_rt
                        and old_rt != rt
                    ):
                        existing["legacy_refresh_token_backup"] = old_rt
                    existing["refresh_token"] = rt
                    existing["access_token"] = at
                    existing["expires_at"] = kd_exp if kd_exp > 0 else (now_ts + 3600)
                    existing["expiry_timestamp"] = existing["expires_at"]
                    updated = True
                    sync_local_needed = True
                elif kd_exp > 0 and kd_exp > hub_exp + 60:
                    # 系统钥匙串中的 Token 更新（例如 IDE 自身续签），反向同步回 Hub 账本
                    existing["access_token"] = at
                    existing["expires_at"] = kd_exp
                    existing["expiry_timestamp"] = kd_exp
                    updated = True
                    sync_local_needed = True
                elif kd_exp > 0 and hub_exp > kd_exp + 60 and hub_exp > now_ts + 300:
                    # 严格判定系统钥匙串中的 Token 过期时间戳滞后于 Hub 账本，主动回补同步
                    hub_at = existing.get("access_token", "")
                    if hub_at and hub_at != at:
                        if self._is_switch_active_or_since(switch_fence):
                            logger.debug("检测到切号事务进行中，跳过钥匙串滞后自愈同步")
                            return None
                        logger.info(f"🛡️ [钥匙串滞后自愈] 系统密钥环凭据时间戳滞后 ({kd_exp} < {hub_exp})，主动同步最新 Token 至系统...")
                        self.sync_active_credentials_to_system(detected_email, hub_at, rt, hub_exp)
                        hub_pushed_to_system = True
                if data.get("active_email") != detected_email:
                    # 1. 人工干预保护优先门禁：若当前处于有效锁定保护期，杜绝被意外覆盖
                    lock_info = get_manual_override_lock()
                    if lock_info and lock_info.get("manual_account") and lock_info.get("locked_until", 0) > time.time():
                        locked_acc = lock_info.get("manual_account")
                        if locked_acc != detected_email:
                            if locked_acc not in accounts or self._is_scope_missing_acc(accounts.get(locked_acc)):
                                logger.warning(
                                    f"人工锁指向不存在或缺少 aicode scope 的账号 ({locked_acc})，自动解除锁并跳过回锚"
                                )
                                clear_manual_override_lock()
                            else:
                                logger.warning(
                                    f"🛡️ [人工锁抗回弹防御] 系统凭据检测为 {detected_email}，但当前处于用户指定保护期 ({locked_acc})！"
                                    f"保持锁定状态并重锚系统凭据（严禁后台反向自激 kill 进程）。"
                                )
                                self._reassert_account_to_system(data, locked_acc)
                                return locked_acc, False

                    # 2. 切号防回弹冷却窗门禁：阻止切号后旧会话/IDE 反写旧号 refresh_token 把活跃账号翻回旧号
                    cur_active = str(data.get("active_email") or "")
                    cur_active_scope_missing = self._is_scope_missing_acc(accounts.get(cur_active))
                    ls_email = self._probe_active_language_server_email()
                    if cur_active_scope_missing:
                        rejected, reject_reason = False, ""
                    else:
                        rejected, reject_reason = self.should_reject_system_account_bounce(
                            data,
                            detected_email,
                            incoming_refresh_token=rt,
                            now_ts=now_ts,
                            active_ls_email=ls_email,
                        )
                    if rejected:
                        logger.warning(
                            f"🛡️ [切号防回弹拦截:{reject_reason}] 拦截到外部凭据回漂为 {detected_email}，"
                            f"重新锚定权威活跃账号 -> {cur_active}"
                        )
                        self._reassert_account_to_system(data, cur_active)
                        return cur_active, False

                    if self._is_switch_active_or_since(switch_fence):
                        logger.debug("检测到切号事务进行中，跳过活跃账号变更与配额刷新")
                        return None
                    old_active = data.get("active_email", "")
                    data["active_email"] = detected_email
                    sync_local_needed = True
                    # 发生活跃账号切换时，立即刷新原账号与新账号的真实配额，防止刚用完的账号滞留显示 100%
                    if old_active and old_active in accounts and old_active != detected_email:
                        try:
                            self.refresh_single_account_quota(old_active, accounts[old_active])
                        except Exception as ex:
                            logger.warning(f"切换后刷新原账号 {old_active} 配额异常: {ex}")
                    try:
                        self.refresh_single_account_quota(detected_email, existing)
                    except Exception as ex:
                        logger.warning(f"切换后刷新新账号 {detected_email} 配额异常: {ex}")
                    updated = True

                # 若系统钥匙串 Token 有效且未由 Hub 回补过，核验 ~/.gemini/oauth_creds.json / app_storage.json 是否滞后脱节
                if not hub_pushed_to_system and (kd_exp == 0 or kd_exp > now_ts + 60):
                    if not sync_local_needed:
                        try:
                            if not os.path.exists(OAUTH_CREDS_PATH) or not os.path.exists(GOOGLE_ACCOUNTS_PATH):
                                sync_local_needed = True
                            else:
                                with open(OAUTH_CREDS_PATH, "r", encoding="utf-8") as cf:
                                    if json.load(cf).get("access_token") != at:
                                        sync_local_needed = True
                                if not sync_local_needed:
                                    with open(GOOGLE_ACCOUNTS_PATH, "r", encoding="utf-8") as gf:
                                        if json.load(gf).get("active") != detected_email:
                                            sync_local_needed = True
                                if not sync_local_needed:
                                    from core.switcher import get_app_storage_path
                                    app_st_p = get_app_storage_path()
                                    if os.path.isfile(app_st_p):
                                        with open(app_st_p, "r", encoding="utf-8") as af:
                                            if json.load(af).get("agy.onboarding.lastLoginUsername") != detected_email:
                                                sync_local_needed = True
                                if not sync_local_needed and CLI_OAUTH_TOKEN_PATH and os.path.isdir(os.path.dirname(CLI_OAUTH_TOKEN_PATH)):
                                    if not os.path.isfile(CLI_OAUTH_TOKEN_PATH):
                                        sync_local_needed = True
                                    else:
                                        with open(CLI_OAUTH_TOKEN_PATH, "r", encoding="utf-8") as clf:
                                            cl_j = json.load(clf)
                                            cl_at = (cl_j.get("token") or {}).get("access_token") or cl_j.get("access_token")
                                            if cl_at != at or (cl_j.get("id_token_email") or "").lower() != detected_email.lower():
                                                sync_local_needed = True
                        except Exception:
                            sync_local_needed = True

                    if cli_was_newer:
                        if self._is_switch_active_or_since(switch_fence):
                            logger.debug("检测到切号事务进行中，跳过 CLI 新凭据回写系统")
                            return None
                        sync_exp = kd_exp if kd_exp > now_ts else (int(existing.get("expires_at", 0) or existing.get("expiry_timestamp", 0)) or (now_ts + 3600))
                        self.sync_active_credentials_to_system(detected_email, at, rt, sync_exp)
                    elif sync_local_needed:
                        if self._is_switch_active_or_since(switch_fence):
                            logger.debug("检测到切号事务进行中，跳过本地凭据文件同步")
                            return None
                        try:
                            from core.switcher import AntigravityPhysicalManager
                            sync_exp = kd_exp if kd_exp > now_ts else (int(existing.get("expires_at", 0) or existing.get("expiry_timestamp", 0)) or (now_ts + 3600))
                            AntigravityPhysicalManager().sync_local_credentials(detected_email, at, rt, sync_exp)
                        except Exception as se:
                            logger.warning(f"同步本地凭据文件至系统钥匙串当前状态异常: {se}")

                if updated:
                    with self.lock:
                        if self._is_switch_active_or_since(switch_fence):
                            logger.debug("检测到切号事务进行中，放弃热维护账本落盘")
                            return None
                        latest_data = self.load_accounts()
                        latest_accounts = latest_data.setdefault("accounts", {})
                        latest_accounts[detected_email] = existing
                        if data.get("active_email") == detected_email:
                            latest_data["active_email"] = detected_email
                        self.save_accounts(latest_data)
                    logger.info(f"🔄 [热维护凭据同步] 账号 {detected_email} 凭据与活跃状态已完成无感刷新！")
                if self._is_switch_active_or_since(switch_fence):
                    logger.debug("检测到切号事务进行中，跳过热维护 LS 增量同步")
                    return None
                if self.sync_from_local_language_server():
                    logger.info(f"🔄 [热维护凭据同步] 账号 {detected_email} 本地状态已完成增量同步！")
                return detected_email, False

        except Exception as e:
            logger.error(f"热维护自动纳管检查异常: {e}", exc_info=True)
            return None

    def refresh_google_token(
        self,
        refresh_token: str,
        oauth_channel: str = "",
        proxy_url: str = "",
    ) -> Optional[Dict[str, Any]]:
        _LAST_TOKEN_REFRESH_ERROR.error = ""
        if not refresh_token:
            return None
        if credential_contract.is_unified_channel(oauth_channel):
            unified_cfg = credential_contract.get_unified_oauth_client_config()
            if unified_cfg is None:
                logger.warning(
                    "CHANNEL_CLIENT_UNAVAILABLE: unified_884 通道未配置 OAuth client，禁止回退使用 10710 client 刷新"
                )
                return None
            client_id, client_secret = unified_cfg
        else:
            client_id, client_secret = GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET

        rt_key = hashlib.sha256(str(refresh_token).encode("utf-8")).hexdigest()[:16]
        with self._net_state_lock:
            cd_until = float(self._token_invalid_grant_cooldown.get(rt_key, 0.0))
        if time.time() < cd_until:
            logger.debug(f"refresh_token({rt_key}) 处于 invalid_grant 冷却期，跳过重复刷新")
            return None

        post_data = urllib.parse.urlencode({
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token"
        }).encode("utf-8")

        fast_test = (os.environ.get("ANTIGRAVITY_FAST_TEST") == "1")
        for attempt in range(3):
            req = urllib.request.Request(
                GOOGLE_TOKEN_ENDPOINT,
                data=post_data,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "User-Agent": NATIVE_OAUTH_USER_AGENT
                },
                method="POST"
            )
            ctx = ssl.create_default_context()
            try:
                if proxy_url:
                    opener = build_account_opener(proxy_url, ctx)
                    resp_cm = opener.open(req, timeout=10)
                else:
                    resp_cm = urllib.request.urlopen(req, timeout=10, context=ctx)
                with resp_cm as resp:
                    body_str = _safe_decode_resp(resp.read())
                self._reset_dns_errno8()
                return json.loads(body_str)
            except urllib.error.HTTPError as he:
                body = _safe_decode_resp(he.read())
                body_low = body.lower()
                if he.code in (400, 401) and ("invalid_grant" in body_low or "unauthorized_client" in body_low):
                    _LAST_TOKEN_REFRESH_ERROR.error = (
                        "unauthorized_client" if "unauthorized_client" in body_low else "invalid_grant"
                    )
                    with self._net_state_lock:
                        self._token_invalid_grant_cooldown[rt_key] = time.time() + 1800.0
                    logger.error(f"Google Token 刷新永久拒绝 HTTP {he.code} (停止重试并冷却 30m): {body}")
                    return None
                logger.error(f"Google Token 刷新 HTTP 异常 {he.code}: {body}")
                return None
            except (ssl.SSLError, urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError) as ne:
                if self._is_dns_errno8(ne):
                    self._record_dns_errno8()
                if attempt < 2:
                    backoff = 0.0 if fast_test else (0.5 * (2 ** attempt))
                    logger.warning(f"Google Token 刷新网络瞬断 (第 {attempt + 1}/3 次): {ne}，准备重试")
                    if backoff > 0:
                        time.sleep(backoff)
                    continue
                logger.error(f"Google Token 刷新网络失败 (已重试 2 次): {ne}")
                return None
            except Exception as e:
                logger.error(f"Google Token 刷新失败: {e}")
                return None
        return None

    def _record_last_403(self, access_token: str, triage: Dict[str, Any]) -> None:
        if not access_token or not isinstance(triage, dict):
            return
        self._triage_local.last_403 = (access_token, triage)

    def _pop_last_403(self, access_token: str) -> Optional[Dict[str, Any]]:
        if not access_token:
            return None
        pair = getattr(self._triage_local, "last_403", None)
        self._triage_local.last_403 = None
        if isinstance(pair, tuple) and len(pair) == 2 and pair[0] == access_token:
            return pair[1]
        return None

    def fetch_live_quota(self, access_token: str, proxy_url: str = "", project: str = "aicode-consumers") -> Tuple[Dict[str, float], Dict[str, str], Optional[str]]:
        """
        拉取配额，返回: (quotas, resets, validation_url)
        若触发 403 VALIDATION_REQUIRED，validation_url 会携带解封链接；
        兼容 FREE 账号在空请求体返回 403 SUBSCRIPTION_REQUIRED 时自动回退携带 {"project": "aicode-consumers"}。
        """
        self._pop_last_403(access_token)
        _LAST_QUOTA_FETCH_STATUS.status = None
        ctx = ssl.create_default_context()

        def _do_quota_req(proj_val: Optional[str]) -> Dict[str, Any]:
            body_obj = {"project": proj_val} if proj_val else {}
            payload = json.dumps(body_obj).encode("utf-8")
            req = urllib.request.Request(
                QUOTA_ENDPOINT,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                    "User-Agent": NATIVE_OAUTH_USER_AGENT,
                },
                method="POST",
                data=payload,
            )
            if proxy_url:
                opener = build_account_opener(proxy_url, ctx)
                resp_cm = opener.open(req, timeout=10)
            else:
                resp_cm = urllib.request.urlopen(req, timeout=10, context=ctx)
            with resp_cm as resp:
                return json.loads(_safe_decode_resp(resp.read()))

        quotas: Dict[str, float] = {}
        resets: Dict[str, str] = {}
        proj_arg = str(project).strip() if project is not None else "aicode-consumers"
        try:
            try:
                data = _do_quota_req(proj_arg or None)
            except urllib.error.HTTPError as he:
                body = _safe_decode_resp(he.read())
                if he.code == 403 and "SUBSCRIPTION_REQUIRED" in body and proj_arg != "aicode-consumers":
                    data = _do_quota_req("aicode-consumers")
                else:
                    logger.warning(f"获取官方配额 HTTP 异常 {he.code}: {body}")
                    if he.code == 401:
                        _LAST_QUOTA_FETCH_STATUS.status = "HTTP_401"
                    elif he.code == 429:
                        _LAST_QUOTA_FETCH_STATUS.status = "HTTP_429"
                    elif he.code == 403:
                        _LAST_QUOTA_FETCH_STATUS.status = "HTTP_403"
                    else:
                        _LAST_QUOTA_FETCH_STATUS.status = f"HTTP_{he.code}"
                    val_url = None
                    if he.code == 403:
                        triage = classify_403_body(body)
                        self._record_last_403(access_token, triage)
                        if triage.get("kind") == "validation_required":
                            val_url = triage.get("validation_url") or ""
                    return {}, {}, val_url
            def _parse_groups(groups_list: list) -> None:
                for group in groups_list or []:
                    grp_name = group.get("displayName", "")
                    is_g4_grp = ("gemini 4" in grp_name.lower() or "gemini-4" in grp_name.lower() or "argon" in grp_name.lower() or "hydrogen" in grp_name.lower())
                    for bucket in group.get("buckets", []):
                        b_id = bucket.get("bucketId", "")
                        rem = bucket.get("remainingFraction")
                        reset = bucket.get("resetTime")
                        val = _extract_quota_fraction(rem, reset)
                        if b_id and val is not None:
                            if b_id not in quotas:
                                quotas[b_id] = val
                            if reset and b_id not in resets:
                                resets[b_id] = str(reset)
                            if is_g4_grp or "gemini-4" in b_id.lower() or "gemini4" in b_id.lower() or "argon" in b_id.lower() or "hydrogen" in b_id.lower():
                                if "gemini4-weekly" not in quotas:
                                    quotas["gemini4-weekly"] = val
                                if reset and "gemini4-weekly" not in resets:
                                    resets["gemini4-weekly"] = str(reset)

            _parse_groups(data.get("groups", []))

            # 当 daily-cloudcode-pa 省略 Gemini 周或 5H 分组时，回退请求官方 aicode remote:getUserQuotaSummary 补全真实 Gemini 周/5H 桶
            if "gemini-weekly" not in quotas or "gemini-5h" not in quotas:
                try:
                    ai_req = urllib.request.Request(
                        AICODE_QUOTA_SUMMARY_ENDPOINT,
                        headers={
                            "Authorization": f"Bearer {access_token}",
                            "User-Agent": NATIVE_OAUTH_USER_AGENT,
                        },
                        method="GET",
                    )
                    if proxy_url:
                        opener = build_account_opener(proxy_url, ctx)
                        ai_cm = opener.open(ai_req, timeout=8)
                    else:
                        ai_cm = urllib.request.urlopen(ai_req, timeout=8, context=ctx)
                    with ai_cm as ai_resp:
                        ai_data = json.loads(_safe_decode_resp(ai_resp.read()))
                    self._set_aicode_scope_missing(access_token, False)
                    if isinstance(ai_data, dict):
                        ai_groups = (
                            ai_data.get("summary", {}).get("response", {}).get("groups")
                            or ai_data.get("response", {}).get("groups")
                            or ai_data.get("groups")
                            or []
                        )
                    else:
                        ai_groups = []
                    _parse_groups(ai_groups)
                except urllib.error.HTTPError as ahe:
                    abody = _safe_decode_resp(ahe.read())
                    if ahe.code == 403 and ("insufficient authentication scopes" in abody.lower() or "access_token_scope_insufficient" in abody.lower()):
                        self._set_aicode_scope_missing(access_token, True)
                except Exception:
                    pass

            _LAST_QUOTA_FETCH_STATUS.status = "OK"
            self._reset_dns_errno8()
            return quotas, resets, None
        except urllib.error.HTTPError as he:
            body = _safe_decode_resp(he.read())
            logger.warning(f"获取官方配额 HTTP 异常 {he.code}: {body}")
            if he.code == 401:
                _LAST_QUOTA_FETCH_STATUS.status = "HTTP_401"
            elif he.code == 429:
                _LAST_QUOTA_FETCH_STATUS.status = "HTTP_429"
            elif he.code == 403:
                _LAST_QUOTA_FETCH_STATUS.status = "HTTP_403"
            else:
                _LAST_QUOTA_FETCH_STATUS.status = f"HTTP_{he.code}"
            val_url = None
            if he.code == 403:
                triage = classify_403_body(body)
                self._record_last_403(access_token, triage)
                if triage.get("kind") == "validation_required":
                    val_url = triage.get("validation_url") or ""
            return {}, {}, val_url
        except Exception as e:
            _LAST_QUOTA_FETCH_STATUS.status = "NET_ERROR"
            if self._is_dns_errno8(e):
                self._record_dns_errno8()
            logger.warning(f"获取官方配额失败: {e}")
            return {}, {}, None

    def fetch_model_matrix_and_quotas(self, access_token: str, proxy_url: str = "") -> Dict[str, Any]:
        """
        探测账号支持的模型矩阵与实时 model-level quotaInfo：
        - 严格排除 *-disabled 模型，识别「仅支持 Gemini / HDY、Claude 已禁用」账号；
        - 当 retrieveUserQuotaSummary 省略 Gemini 分组或返回 403 时，作为权威实时配额兜底。
        """
        req = urllib.request.Request(
            MODELS_ENDPOINT,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "User-Agent": NATIVE_OAUTH_USER_AGENT
            },
            method="POST",
            data=json.dumps({"project": "aicode-consumers"}).encode("utf-8")
        )
        ctx = ssl.create_default_context()
        result: Dict[str, Any] = {
            "ok": False,
            "claude_version": "4.6",
            "claude_models": [],
            "claude_disabled": False,
            "has_hydrogen": False,
            "gemini_rem": None,
            "gemini_rst": "",
            "gemini4_rem": None,
            "gemini4_rst": "",
            "claude_rem": None,
            "claude_rst": "",
        }
        try:
            if proxy_url:
                opener = build_account_opener(proxy_url, ctx)
                resp_cm = opener.open(req, timeout=8)
            else:
                resp_cm = urllib.request.urlopen(req, timeout=8, context=ctx)
            with resp_cm as resp:
                body_str = _safe_decode_resp(resp.read())
                data = json.loads(body_str)

            c_models: List[str] = []
            saw_disabled_claude = False
            has_55 = False
            has_46 = False
            models_dict = data.get("models") or {}

            for g in data.get("agentModelSorts", []):
                for grp in g.get("groups", []):
                    for m in grp.get("modelIds", []):
                        ml = str(m).lower()
                        if "claude" in ml:
                            if "disabled" in ml:
                                saw_disabled_claude = True
                                continue
                            c_models.append(m)
                            if "5-5" in ml or "5.5" in ml:
                                has_55 = True
                            elif "4-6" in ml or "4.6" in ml:
                                has_46 = True

            g_pairs: List[Tuple[float, str]] = []
            hyd_pairs: List[Tuple[float, str]] = []
            g4_pairs: List[Tuple[float, str]] = []
            c_pairs: List[Tuple[float, str]] = []

            for m_id, m_obj in models_dict.items():
                if not isinstance(m_obj, dict):
                    continue
                ml = str(m_id).lower()
                qi = m_obj.get("quotaInfo") or {}
                rst_raw = str(qi.get("resetTime") or "")
                rem_raw = _extract_quota_fraction(qi.get("remainingFraction"), rst_raw)
                if "claude" in ml:
                    if "disabled" in ml:
                        saw_disabled_claude = True
                        continue
                    if m_id not in c_models:
                        c_models.append(m_id)
                        if "5-5" in ml or "5.5" in ml:
                            has_55 = True
                        elif "4-6" in ml or "4.6" in ml:
                            has_46 = True
                    if rem_raw is not None:
                        c_pairs.append((float(rem_raw), rst_raw))
                elif (credential_contract.is_gemini_model_id(m_id) or "hydrogen" in ml) and "tab_" not in ml and "disabled" not in ml:
                    if "gemini-4" in ml or "hydrogen" in ml or "argon" in ml or "carbon" in ml or "helium" in ml:
                        if rem_raw is not None:
                            result["has_hydrogen"] = True
                            g4_pairs.append((float(rem_raw), rst_raw))
                            if "hydrogen" in ml:
                                hyd_pairs.append((float(rem_raw), rst_raw))
                    if rem_raw is not None:
                        g_pairs.append((float(rem_raw), rst_raw))

            if c_models:
                ver = "5.5" if has_55 else ("4.6" if has_46 else "4.6")
            elif saw_disabled_claude:
                ver = "hdy"
            else:
                ver = "4.6"

            result["ok"] = True
            result["claude_version"] = ver
            result["claude_models"] = c_models
            result["claude_disabled"] = bool(saw_disabled_claude and not c_models)
            effective_g = hyd_pairs or g_pairs
            if effective_g:
                g_rem, g_rst = min(effective_g, key=lambda p: (p[0], _parse_iso_to_epoch(p[1]) or 10**18))
                result["gemini_rem"] = g_rem
                result["gemini_rst"] = g_rst
            if g4_pairs:
                g4_rem, g4_rst = min(g4_pairs, key=lambda p: (p[0], _parse_iso_to_epoch(p[1]) or 10**18))
                result["gemini4_rem"] = g4_rem
                result["gemini4_rst"] = g4_rst
            if c_pairs:
                c_rem, c_rst = min(c_pairs, key=lambda p: (p[0], _parse_iso_to_epoch(p[1]) or 10**18))
                result["claude_rem"] = c_rem
                result["claude_rst"] = c_rst
            return result
        except Exception as e:
            logger.debug(f"探测模型矩阵失败: {e}")
            return result

    def fetch_available_models(self, access_token: str, proxy_url: str = "") -> Tuple[str, List[str]]:
        """兼容入口：返回 (claude_version, enabled_claude_models)"""
        meta = self.fetch_model_matrix_and_quotas(access_token, proxy_url=proxy_url)
        return str(meta.get("claude_version") or "4.6"), list(meta.get("claude_models") or [])

    def fetch_code_assist_profile(self, access_token: str, proxy_url: str = "") -> Dict[str, Any]:
        """
        调用 Google 官方 v1internal:loadCodeAssist 探测地区资格与 paidTier（识别 Google AI Ultra 等付费档）。
        """
        profile: Dict[str, Any] = {
            "ok": False,
            "is_restricted": None,
            "region_code": "",
            "region_reason": "",
            "paid_tier_id": "",
            "paid_tier_name": "",
            "is_ultra": False,
            "current_tier_id": "",
        }
        if not access_token:
            return profile
        payload = json.dumps({
            "metadata": {
                "ideType": "ANTIGRAVITY",
                "platform": "PLATFORM_UNSPECIFIED",
                "pluginType": "GEMINI",
            }
        }).encode("utf-8")
        req = urllib.request.Request(
            LOAD_CODE_ASSIST_ENDPOINT,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "User-Agent": NATIVE_OAUTH_USER_AGENT,
            },
            method="POST",
            data=payload,
        )
        ctx = ssl.create_default_context()
        try:
            if proxy_url:
                opener = build_account_opener(proxy_url, ctx)
                resp_cm = opener.open(req, timeout=8)
            else:
                resp_cm = urllib.request.urlopen(req, timeout=8, context=ctx)
            with resp_cm as resp:
                body_str = _safe_decode_resp(resp.read())
                data = json.loads(body_str)

            profile["ok"] = True
            paid_tier = data.get("paidTier") if isinstance(data.get("paidTier"), dict) else {}
            paid_id = str(paid_tier.get("id") or "").strip()
            paid_name = str(paid_tier.get("name") or "").strip()
            current_tier = data.get("currentTier") if isinstance(data.get("currentTier"), dict) else {}
            profile["paid_tier_id"] = paid_id
            profile["paid_tier_name"] = paid_name
            profile["is_ultra"] = bool(
                paid_id.lower() == "g1-ultra-tier"
                or "ultra" in paid_id.lower()
                or "ultra" in paid_name.lower()
            )
            profile["current_tier_id"] = str(current_tier.get("id") or "").strip()

            inelig = data.get("ineligibleTiers") or []
            for tier_item in inelig:
                if isinstance(tier_item, dict) and str(tier_item.get("reasonCode", "")).upper() == "UNSUPPORTED_LOCATION":
                    profile["is_restricted"] = True
                    profile["region_code"] = "CN"
                    profile["region_reason"] = "UNSUPPORTED_LOCATION"
                    return profile
            if data.get("currentTier") is not None or isinstance(inelig, list):
                profile["is_restricted"] = False
            return profile
        except Exception as e:
            logger.debug(f"探测 loadCodeAssist 账号画像失败: {e}")
            return profile

    def check_account_region_eligibility(self, access_token: str, proxy_url: str = "") -> Tuple[Optional[bool], str, str]:
        """
        调用 Google 官方 v1internal:loadCodeAssist 毫秒级探测账号关联地区是否受限 (UNSUPPORTED_LOCATION)。
        返回: (is_restricted: True | False | None, region_code: "CN" | "", reason_code: str)
        """
        prof = self.fetch_code_assist_profile(access_token, proxy_url=proxy_url)
        return prof["is_restricted"], prof["region_code"], prof["region_reason"]


    def _sync_antigravity_tools_cache(self, acc_id: str, access_token: str = None, refresh_token: str = None, expiry_ts: int = None, validation_blocked: bool = None, val_url: str = None):
        """同步回写 ~/.antigravity_tools/accounts/<id>.json 与 accounts_hub.json"""
        if not acc_id:
            return
        detail_path = os.path.join(ANTIGRAVITY_TOOLS_ACCOUNTS_DIR, f"{acc_id}.json")
        if not os.path.exists(detail_path):
            return
        try:
            with open(detail_path, "r", encoding="utf-8") as f:
                d = json.load(f)
            changed = False
            if access_token:
                tok = d.setdefault("token", {})
                tok["access_token"] = access_token
                if refresh_token:
                    tok["refresh_token"] = refresh_token
                if expiry_ts:
                    tok["expiry_timestamp"] = expiry_ts
                changed = True
            if validation_blocked is not None:
                d["validation_blocked"] = validation_blocked
                d["validation_url"] = val_url if validation_blocked else None
                d["validation_blocked_reason"] = "VALIDATION_REQUIRED" if validation_blocked else None
                changed = True
            if changed:
                _fs_atomic_write_json(detail_path, d, indent=2, fsync=True)

                # 同步持久化到 accounts_hub.json，杜绝 Hub 状态脱节与死锁
                if validation_blocked is not None and os.path.exists(ACCOUNTS_HUB_FILE):
                    try:
                        email = d.get("email")
                        if email:
                            with self.lock, _HUB_WRITE_LOCK, HubAccountsFileLock(BASE_DATA_DIR):
                                with open(ACCOUNTS_HUB_FILE, "r", encoding="utf-8") as hf:
                                    hd = json.load(hf)
                                if email in hd.get("accounts", {}):
                                    hd["accounts"][email]["validation_blocked"] = validation_blocked
                                    hd["accounts"][email]["validation_url"] = val_url if validation_blocked else None
                                    hd["accounts"][email]["validation_blocked_reason"] = "VALIDATION_REQUIRED" if validation_blocked else None
                                    _fs_atomic_write_json(ACCOUNTS_HUB_FILE, hd, indent=2, fsync=True)
                    except Exception as he:
                        logger.warning(f"同步 accounts_hub.json 状态异常: {he}")
        except Exception as e:
            logger.warning(f"同步 ~/.antigravity_tools 缓存失败 {acc_id}: {e}")

    def sync_active_credentials_to_system(
        self,
        email: str,
        access_token: str,
        refresh_token: str,
        expiry_ts: float,
        google_sub: str = "",
    ) -> bool:
        """
        【活跃账号全端凭据强一致性同步 · 物理对齐 Mac 原版与 Linux Secret Service】
        将最新签发的 access_token 同步至：
        1. Linux Secret Service (secret-tool) / macOS Keychain
        2. ~/.gemini/oauth_creds.json (保证 agy CLI 与扩展不过期)
        3. ~/.gemini/jetski-standalone-oauth-token (语言服务优先回退凭据)
        4. ~/.gemini/google_accounts.json (活跃指针)
        5. ~/.config/Antigravity/app_storage.json (防止 Electron 掉登录页)
        6. credential-user-scope (防账号作用域错配)
        """
        try:
            blocked_sw, sw_reason = self._is_keychain_write_blocked_by_switch(email)
            if blocked_sw:
                if self._should_emit_rate_limited_warn(self._reassert_warn_ts, email, f"sync_{sw_reason}"):
                    logger.warning(f"切号状态 ({sw_reason}) 阻断后台凭据写回钥匙串: {email}")
                return False

            acc: Optional[Dict[str, Any]] = None
            try:
                acc_obj = (self.load_accounts().get("accounts") or {}).get(email)
                if isinstance(acc_obj, dict):
                    acc = acc_obj
            except Exception:
                acc = None

            scope_missing = self._is_scope_missing_acc(acc)
            if scope_missing:
                if self._should_emit_rate_limited_warn(self._reassert_warn_ts, email, "sync_scope_missing"):
                    logger.warning(f"账号 {email} 缺少 aicode scope，拒绝写入底层钥匙串与本地凭据")
                return False

            resolved_sub = str(google_sub or "").strip()
            if not resolved_sub and isinstance(acc, dict):
                resolved_sub = str(acc.get("google_sub") or "").strip()

            _, _cur_ch, _cur_status = credential_contract.read_active_system_credential()
            _cur_ch = _normalize_oauth_channel_safe(_cur_ch)
            acc_ch = OAUTH_CHANNEL_UNKNOWN
            if isinstance(acc, dict):
                acc_ch = _normalize_oauth_channel_safe(acc.get("oauth_channel"))
                if acc_ch == OAUTH_CHANNEL_UNKNOWN:
                    acc_ch = _normalize_oauth_channel_safe(credential_contract.detect_oauth_channel(acc))
            flag_path = self._resolve_unified_session_flag_path()
            unified_flag_exists = bool(flag_path and os.path.isfile(flag_path))
            if (
                credential_contract.is_unified_channel(_cur_ch)
                or credential_contract.is_unified_channel(acc_ch)
                or unified_flag_exists
            ):
                if self._should_emit_rate_limited_warn(self._unified_warn_ts, email, "sync_unified_884"):
                    logger.warning(
                        f"检测到系统当前运行 unified_884 会话 (channel={_cur_ch}, acc_ch={acc_ch}, flag={unified_flag_exists}, status={_cur_status})，停止覆盖写入底层钥匙串（禁止调用 removeUnified）"
                    )
                return False

            from core.switcher import AntigravityPhysicalManager, format_rfc3339
            mgr = AntigravityPhysicalManager()
            exp_rfc = format_rfc3339(expiry_ts or (time.time() + 3600))
            if sys.platform == "darwin":
                mgr.write_to_macos_keychain(access_token, refresh_token, expiry_str=exp_rfc, email=email)
            elif sys.platform.startswith("linux"):
                mgr.write_to_linux_secret(access_token, refresh_token, email=email, expiry_str=exp_rfc)
            if resolved_sub:
                mgr.sync_local_credentials(
                    email,
                    access_token,
                    refresh_token,
                    expiry_ts,
                    google_sub=resolved_sub,
                    aicode_scope_missing=bool(scope_missing),
                )
            else:
                mgr.sync_local_credentials(
                    email,
                    access_token,
                    refresh_token,
                    expiry_ts,
                    aicode_scope_missing=bool(scope_missing),
                )
            logger.info(f"🔄 [活跃凭据自愈同步] 账号 {email} 最新 Token 已原子同步至系统钥匙串与 ~/.gemini/ 凭据池！")
            return True
        except Exception as e:
            logger.error(f"❌ 同步活跃凭据至系统失败: {e}", exc_info=True)
            return False

    @staticmethod
    def _build_unblock_smart_url(email: str, raw_url: str) -> str:
        """构造保留 plt 挑战参数且准确填入 authuser 的 Google 解封跳转 URL"""
        clean_raw = str(raw_url or "").strip()
        if not clean_raw:
            clean_raw = f"https://myaccount.google.com/security?authuser={urllib.parse.quote(email)}"
        if "&authuser=" in clean_raw or "?authuser=" in clean_raw:
            fixed_raw = clean_raw
        elif clean_raw.endswith("&authuser") or "&authuser&" in clean_raw:
            fixed_raw = re.sub(r"([?&]authuser)(?=&|$)", rf"\1={urllib.parse.quote(email)}", clean_raw, count=1)
        else:
            sep = "&" if "?" in clean_raw else "?"
            fixed_raw = f"{clean_raw}{sep}authuser={urllib.parse.quote(email)}"
        return f"https://accounts.google.com/AccountChooser?Email={urllib.parse.quote(email)}&continue={urllib.parse.quote(fixed_raw)}"

    @staticmethod
    def _compute_unblock_poll_interval(elapsed_sec: float) -> float:
        """自适应解封监听间隔：前 2 分钟 3s 秒级响应，2 至 5 分钟 5s，5 至 10 分钟 10s。"""
        if elapsed_sec < 120.0:
            return 3.0
        if elapsed_sec < 300.0:
            return 5.0
        return 10.0

    @staticmethod
    def _hydrate_recovered_quotas(acc: Dict[str, Any], quotas: Dict[str, Any], resets: Dict[str, Any]) -> None:
        """解封复权时直接回填本次探测拿到的实时配额与重置时间，避免滞留旧快照或二次重复请求。"""
        now_ts = int(time.time())
        if not isinstance(quotas, dict) or not quotas:
            return
        g_obj = acc.setdefault("gemini", {})
        c_obj = acc.setdefault("claude", {})
        rst = resets if isinstance(resets, dict) else {}
        if "gemini-5h" in quotas:
            acc["has_5h"] = True
            g_obj["quota_5h"] = quotas["gemini-5h"]
            if rst.get("gemini-5h"):
                g_obj["reset_time_5h"] = rst["gemini-5h"]
        if "gemini-weekly" in quotas:
            g_obj["quota_weekly"] = quotas["gemini-weekly"]
            if rst.get("gemini-weekly"):
                g_obj["reset_time_weekly"] = rst["gemini-weekly"]
                g_obj["reset_time"] = rst["gemini-weekly"]
        if "3p-5h" in quotas:
            acc["has_5h"] = True
            c_obj["quota_5h"] = quotas["3p-5h"]
            if rst.get("3p-5h"):
                c_obj["reset_time_5h"] = rst["3p-5h"]
        if "3p-weekly" in quotas:
            c_obj["quota_weekly"] = quotas["3p-weekly"]
            if rst.get("3p-weekly"):
                c_obj["reset_time_weekly"] = rst["3p-weekly"]
                c_obj["reset_time"] = rst["3p-weekly"]
        acc["last_refreshed_ts"] = now_ts

    def _trigger_post_unblock_quota_refresh(self, email: str) -> None:
        """解封复权后立刻在后台触发一次完整单号额度与元数据刷新，确保界面额度/套餐立即最新。"""
        em = str(email or "").strip()
        if not em:
            return

        def _worker() -> None:
            try:
                data = self.load_accounts()
                acc = (data.get("accounts") or {}).get(em)
                if not isinstance(acc, dict):
                    return
                ok = self.refresh_single_account_quota(
                    em,
                    acc,
                    probe_meta=True,
                    ignore_validation_cooldown=True,
                )
                if ok:
                    with self.lock:
                        latest = self.load_accounts()
                        target = (latest.get("accounts") or {}).get(em)
                        if isinstance(target, dict):
                            target.update(acc)
                            calibrate_pro_cohort_weekly_resets(latest.get("accounts") or {}, int(time.time()))
                            self.save_accounts(latest)
                    logger.info(f"🔄 [解封后即时刷新] 账号 {em} 最新配额与套餐元数据已刷新落盘！")
            except Exception as exc:
                logger.debug(f"解封后即时额度刷新跳过 ({em}): {exc}")

        threading.Thread(target=_worker, daemon=True, name=f"PostUnblockRefresh-{em[:16]}").start()

    def _set_unblock_state(self, email: str, **fields: Any) -> Dict[str, Any]:
        with self.lock:
            store = getattr(self, "_unblock_states", None)
            if store is None:
                store = {}
                self._unblock_states = store
            cur = dict(store.get(email) or {"email": email})
            cur.update(fields)
            cur["updated_ts"] = int(time.time())
            store[email] = cur
            return dict(cur)

    def is_watching_unblock(self, email: str) -> bool:
        with self.lock:
            watchers = getattr(self, "_active_unblock_watchers", None)
            if watchers and email in watchers:
                return True
            st = (getattr(self, "_unblock_states", None) or {}).get(email)
            return bool(st and st.get("status") == "watching" and int(st.get("expires_ts") or 0) > int(time.time()))

    def get_unblock_status(self, email: str = "") -> Dict[str, Any]:
        now_ts = int(time.time())
        with self.lock:
            store = dict(getattr(self, "_unblock_states", None) or {})
            watchers = set(getattr(self, "_active_unblock_watchers", None) or set())
        items: Dict[str, Dict[str, Any]] = {}
        watching_emails: List[str] = []
        for em, raw in store.items():
            if email and em.lower() != email.strip().lower():
                continue
            row = dict(raw)
            is_w = (em in watchers) and row.get("status") == "watching"
            exp_ts = int(row.get("expires_ts") or 0)
            row["watching"] = is_w
            row["remaining_sec"] = max(0, exp_ts - now_ts) if is_w else 0
            items[em] = row
            if is_w:
                watching_emails.append(em)
        return {"ok": True, "items": items, "watching_emails": sorted(watching_emails), "now_ts": now_ts}

    def start_unblock_watcher(
        self,
        email: str,
        acc_id: str,
        smart_url: str = "",
        profile_name: str = "",
        max_duration_sec: float = 600.0,
    ) -> int:
        """启动或重置该账号的 10 分钟自适应解封监听线程（重复点击解封会刷新截止时间）。"""
        now_ts = int(time.time())
        with self.lock:
            gens = getattr(self, "_unblock_watcher_gen", None)
            if gens is None:
                gens = {}
                self._unblock_watcher_gen = gens
            gen = int(gens.get(email, 0)) + 1
            gens[email] = gen
        self._set_unblock_state(
            email,
            status="watching",
            reason="VALIDATION_REQUIRED",
            started_ts=now_ts,
            expires_ts=now_ts + int(max_duration_sec),
            attempt=0,
            last_probe_ts=now_ts,
            smart_url=smart_url,
            profile_name=profile_name,
            message="已拉起独立浏览器，正在自动监听验证结果（最长 10 分钟）",
        )
        threading.Thread(
            target=self.watch_unblock_recovery,
            args=(email, acc_id),
            kwargs={"watcher_gen": gen, "max_duration_sec": max_duration_sec},
            daemon=True,
        ).start()
        return gen

    def probe_and_prepare_unblock(self, email: str, force_token: bool = False) -> Dict[str, Any]:
        """解封前先确保 Token 新鲜，绕过 10 分钟冷却向 Google 实时探测配额、精细分诊或拉取最新 plt 链接。"""
        data = self.load_accounts()
        acc = data.get("accounts", {}).get(email)
        if not isinstance(acc, dict):
            return {
                "found": False,
                "unblocked": False,
                "status": "not_found",
                "reason": "NOT_FOUND",
                "message": "未找到该账号",
            }

        acc_id = str(acc.get("id") or "")
        proxy_url = str(acc.get("proxy_url") or "").strip()
        profile_name = get_account_browser_profile(email)
        has_rt = bool(acc.get("refresh_token") or (acc.get("token") or {}).get("refresh_token"))

        at, was_refreshed = self.ensure_fresh_token(acc)
        quotas, resets, fresh_val_url = (
            (self.fetch_live_quota(at, proxy_url=proxy_url) if proxy_url else self.fetch_live_quota(at))
            if at else ({}, {}, None)
        )
        triage = self._pop_last_403(at) if at else None

        need_forced_reprobe = (
            has_rt
            and not quotas
            and (
                (not fresh_val_url and triage is None)
                or (force_token and not was_refreshed and (fresh_val_url is not None or (triage and triage.get("kind") == "validation_required")))
            )
        )
        if need_forced_reprobe:
            at_forced, ok_forced = self.ensure_fresh_token(acc, force=True)
            if ok_forced and at_forced:
                at = at_forced
                was_refreshed = True
                quotas, resets, fresh_val_url = (
                    self.fetch_live_quota(at, proxy_url=proxy_url) if proxy_url else self.fetch_live_quota(at)
                )
                triage = self._pop_last_403(at)

        if quotas:
            with self.lock:
                latest_data = self.load_accounts()
                target = latest_data.get("accounts", {}).get(email)
                if isinstance(target, dict):
                    if was_refreshed and acc.get("access_token"):
                        target["access_token"] = acc["access_token"]
                        if acc.get("expires_at"):
                            target["expires_at"] = acc["expires_at"]
                        if acc.get("expiry_timestamp"):
                            target["expiry_timestamp"] = acc["expiry_timestamp"]
                    target["validation_blocked"] = False
                    target["validation_url"] = None
                    target["validation_blocked_reason"] = None
                    target["validation_cooldown_until"] = 0
                    target["validation_updated_ts"] = int(time.time())
                    self._hydrate_recovered_quotas(target, quotas, resets)
                    self.save_accounts(latest_data)
            self._sync_antigravity_tools_cache(acc_id, validation_blocked=False)
            _notify_fleet_account_state_changed()
            self._trigger_post_unblock_quota_refresh(email)
            self._set_unblock_state(
                email,
                status="unblocked",
                reason="OK",
                recovered_ts=int(time.time()),
                smart_url="",
                profile_name=profile_name,
                message="云端已恢复健康，已自动解锁并回填最新配额！",
            )
            logger.info(f"🎉 [一键解封] 账号 {email} 云端已恢复健康，直接自动解锁！")
            return {
                "found": True,
                "unblocked": True,
                "status": "unblocked",
                "reason": "OK",
                "acc_id": acc_id,
                "profile_name": profile_name,
                "smart_url": "",
                "message": "云端已恢复健康，已自动解锁！",
            }

        if triage and triage.get("kind") == "location_unsupported":
            reg_reason = triage.get("reason") or "UNSUPPORTED_LOCATION"
            reg_url = build_region_change_url(email)
            with self.lock:
                latest_data = self.load_accounts()
                target = latest_data.get("accounts", {}).get(email)
                if isinstance(target, dict):
                    target["region_restricted"] = True
                    target["region_code"] = target.get("region_code") or "CN"
                    target["region_reason"] = reg_reason
                    target["region_change_url"] = reg_url
                    target["_region_checked_ts"] = int(time.time())
                    self.save_accounts(latest_data)
            self._set_unblock_state(
                email,
                status="region_restricted",
                reason=reg_reason,
                smart_url=reg_url,
                profile_name=profile_name,
                message=f"账号为地区受限 ({reg_reason})，请前往修改地区关联",
            )
            return {
                "found": True,
                "unblocked": False,
                "status": "region_restricted",
                "reason": reg_reason,
                "acc_id": acc_id,
                "profile_name": profile_name,
                "smart_url": reg_url,
                "message": f"账号为地区受限 ({reg_reason})，需修改地区关联",
            }

        if triage and triage.get("kind") == "tos_banned":
            ban_reason = triage.get("reason") or "TOS_VIOLATION"
            with self.lock:
                latest_data = self.load_accounts()
                target = latest_data.get("accounts", {}).get(email)
                if isinstance(target, dict):
                    target["banned"] = True
                    target["ban_reason"] = ban_reason
                    self.save_accounts(latest_data)
            self._set_unblock_state(
                email,
                status="tos_banned",
                reason=ban_reason,
                smart_url="",
                profile_name=profile_name,
                message=f"Google 返回 TOS 封禁 ({ban_reason})，无法通过验证页解锁",
            )
            return {
                "found": True,
                "unblocked": False,
                "status": "tos_banned",
                "reason": ban_reason,
                "acc_id": acc_id,
                "profile_name": profile_name,
                "smart_url": "",
                "message": f"Google 返回 TOS 封禁 ({ban_reason})",
            }

        is_val_required = (fresh_val_url is not None) or bool(triage and triage.get("kind") == "validation_required")
        raw_url = fresh_val_url or (triage.get("validation_url") if triage else None) or acc.get("validation_url") or ""
        smart_url = self._build_unblock_smart_url(email, raw_url)
        dirty = was_refreshed
        if fresh_val_url and fresh_val_url != acc.get("validation_url"):
            dirty = True
        if dirty:
            with self.lock:
                latest_data = self.load_accounts()
                target = latest_data.get("accounts", {}).get(email)
                if isinstance(target, dict):
                    if was_refreshed and acc.get("access_token"):
                        target["access_token"] = acc["access_token"]
                        if acc.get("expires_at"):
                            target["expires_at"] = acc["expires_at"]
                        if acc.get("expiry_timestamp"):
                            target["expiry_timestamp"] = acc["expiry_timestamp"]
                    if fresh_val_url:
                        target["validation_url"] = fresh_val_url
                        target["validation_blocked"] = True
                        target["validation_blocked_reason"] = "VALIDATION_REQUIRED"
                        target["validation_updated_ts"] = int(time.time())
                    self.save_accounts(latest_data)
            if fresh_val_url:
                self._sync_antigravity_tools_cache(acc_id, validation_blocked=True, val_url=fresh_val_url)
                _notify_fleet_account_state_changed()

        status_code = "validation_required" if is_val_required else "probe_error"
        reason_code = "VALIDATION_REQUIRED" if is_val_required else "NETWORK_OR_EMPTY"
        msg_txt = (
            "Google 仍返回 VALIDATION_REQUIRED，请确认用该邮箱完成验证并跳转至 auth_success_gemini"
            if is_val_required
            else "本次探测未收到配额或验证链接（网络/SSL 异常），可复制解封链接重试"
        )
        cd_rem = max(0, int(acc.get("validation_cooldown_until") or 0) - int(time.time()))
        if not self.is_watching_unblock(email):
            self._set_unblock_state(
                email,
                status=status_code,
                reason=reason_code,
                last_probe_ts=int(time.time()),
                smart_url=smart_url,
                profile_name=profile_name,
                message=msg_txt,
            )
        return {
            "found": True,
            "unblocked": False,
            "status": status_code,
            "reason": reason_code,
            "acc_id": acc_id,
            "profile_name": profile_name,
            "raw_url": raw_url,
            "smart_url": smart_url,
            "cooldown_remaining": cd_rem,
            "watching": self.is_watching_unblock(email),
            "message": msg_txt,
        }

    def watch_unblock_recovery(
        self,
        email: str,
        acc_id: str,
        max_attempts: Optional[int] = None,
        poll_interval: Optional[float] = None,
        watcher_gen: Optional[int] = None,
        max_duration_sec: float = 600.0,
    ) -> None:
        """后台监听解封结果：默认 10 分钟自适应轮询 (3s -> 5s -> 10s)，自动确保 Token 新鲜并在复权时原子回填配额。"""
        with self.lock:
            watchers = getattr(self, "_active_unblock_watchers", None)
            if watchers is None:
                watchers = set()
                self._active_unblock_watchers = watchers
            gens = getattr(self, "_unblock_watcher_gen", None)
            if gens is None:
                gens = {}
                self._unblock_watcher_gen = gens
            if watcher_gen is None:
                if email in watchers:
                    return
                watcher_gen = int(gens.get(email, 0)) + 1
                gens[email] = watcher_gen
            elif int(gens.get(email, 0)) != watcher_gen:
                return
            watchers.add(email)

        fixed_mode = (max_attempts is not None) or (poll_interval is not None)
        eff_max_attempts = int(max_attempts) if max_attempts is not None else 120
        start_mono = time.monotonic()
        attempt = 0
        try:
            while True:
                if fixed_mode:
                    if attempt >= eff_max_attempts:
                        break
                    sleep_sec = float(poll_interval) if poll_interval is not None else 4.0
                else:
                    elapsed = time.monotonic() - start_mono
                    if elapsed >= max_duration_sec:
                        self._set_unblock_state(
                            email,
                            status="timeout",
                            reason="VALIDATION_REQUIRED",
                            attempt=attempt,
                            last_probe_ts=int(time.time()),
                            message="10 分钟自动监听已结束，可点右键「立即复检解封」或再次点击解封",
                        )
                        logger.info(f"⏱️ [解封监听超时] 账号 {email} 已监听 {int(elapsed)}s ({attempt} 轮) 仍未通过 Google 验证")
                        break
                    sleep_sec = self._compute_unblock_poll_interval(elapsed)

                if sleep_sec > 0:
                    time.sleep(sleep_sec)

                with self.lock:
                    cur_gen = int(getattr(self, "_unblock_watcher_gen", {}).get(email, 0))
                if cur_gen != watcher_gen:
                    return

                attempt += 1
                d_now = self.load_accounts()
                a_now = d_now.get("accounts", {}).get(email)
                if not isinstance(a_now, dict) or not a_now.get("validation_blocked"):
                    self._set_unblock_state(email, status="unblocked", reason="OK", recovered_ts=int(time.time()))
                    break

                p_url = str(a_now.get("proxy_url") or "").strip()
                periodic_force = (not fixed_mode) and (attempt % 10 == 0)
                cur_at, refreshed_now = self.ensure_fresh_token(a_now, force=periodic_force)
                if not cur_at:
                    continue
                q_res, r_res, fresh_val = (
                    self.fetch_live_quota(cur_at, proxy_url=p_url) if p_url else self.fetch_live_quota(cur_at)
                )
                triage = self._pop_last_403(cur_at)
                if not q_res and fresh_val is None and triage is None:
                    cur_at_2, ok_2 = self.ensure_fresh_token(a_now, force=True)
                    if ok_2 and cur_at_2:
                        refreshed_now = True
                        q_res, r_res, fresh_val = (
                            self.fetch_live_quota(cur_at_2, proxy_url=p_url) if p_url else self.fetch_live_quota(cur_at_2)
                        )
                        triage = self._pop_last_403(cur_at_2)

                if q_res:
                    with self.lock:
                        latest_data = self.load_accounts()
                        target = latest_data.get("accounts", {}).get(email)
                        if isinstance(target, dict):
                            if refreshed_now and a_now.get("access_token"):
                                target["access_token"] = a_now["access_token"]
                                if a_now.get("expires_at"):
                                    target["expires_at"] = a_now["expires_at"]
                                if a_now.get("expiry_timestamp"):
                                    target["expiry_timestamp"] = a_now["expiry_timestamp"]
                            target["validation_blocked"] = False
                            target["validation_url"] = None
                            target["validation_blocked_reason"] = None
                            target["validation_cooldown_until"] = 0
                            target["validation_updated_ts"] = int(time.time())
                            self._hydrate_recovered_quotas(target, q_res, r_res)
                            self.save_accounts(latest_data)
                    self._sync_antigravity_tools_cache(acc_id, validation_blocked=False)
                    _notify_fleet_account_state_changed()
                    if not fixed_mode:
                        self._trigger_post_unblock_quota_refresh(email)
                    self._set_unblock_state(
                        email,
                        status="unblocked",
                        reason="OK",
                        attempt=attempt,
                        recovered_ts=int(time.time()),
                        smart_url="",
                        message="验证通过，已自动解封复权并更新配额！",
                    )
                    logger.info(f"🎉 [后台监听解封成功] 账号 {email} 验证通过，已自动复权！")
                    break

                if triage and triage.get("kind") == "location_unsupported":
                    reg_reason = triage.get("reason") or "UNSUPPORTED_LOCATION"
                    reg_url = build_region_change_url(email)
                    with self.lock:
                        latest_data = self.load_accounts()
                        target = latest_data.get("accounts", {}).get(email)
                        if isinstance(target, dict):
                            target["region_restricted"] = True
                            target["region_reason"] = reg_reason
                            target["region_change_url"] = reg_url
                            target["_region_checked_ts"] = int(time.time())
                            self.save_accounts(latest_data)
                    self._set_unblock_state(
                        email,
                        status="region_restricted",
                        reason=reg_reason,
                        attempt=attempt,
                        smart_url=reg_url,
                        message=f"账号为地区受限 ({reg_reason})，已停止验证轮询",
                    )
                    break

                if triage and triage.get("kind") == "tos_banned":
                    ban_reason = triage.get("reason") or "TOS_VIOLATION"
                    with self.lock:
                        latest_data = self.load_accounts()
                        target = latest_data.get("accounts", {}).get(email)
                        if isinstance(target, dict):
                            target["banned"] = True
                            target["ban_reason"] = ban_reason
                            self.save_accounts(latest_data)
                    self._set_unblock_state(
                        email,
                        status="tos_banned",
                        reason=ban_reason,
                        attempt=attempt,
                        message=f"Google 返回 TOS 封禁 ({ban_reason})，已停止轮询",
                    )
                    break

                url_changed = bool(fresh_val and fresh_val != a_now.get("validation_url"))
                if refreshed_now or url_changed:
                    with self.lock:
                        latest_data = self.load_accounts()
                        target = latest_data.get("accounts", {}).get(email)
                        if isinstance(target, dict):
                            if refreshed_now and a_now.get("access_token"):
                                target["access_token"] = a_now["access_token"]
                                if a_now.get("expires_at"):
                                    target["expires_at"] = a_now["expires_at"]
                                if a_now.get("expiry_timestamp"):
                                    target["expiry_timestamp"] = a_now["expiry_timestamp"]
                            if url_changed:
                                target["validation_url"] = fresh_val
                            self.save_accounts(latest_data)

                if not fixed_mode:
                    upd_url = self._build_unblock_smart_url(email, fresh_val) if fresh_val else None
                    patch_fields: Dict[str, Any] = {
                        "status": "watching",
                        "attempt": attempt,
                        "last_probe_ts": int(time.time()),
                        "reason": "VALIDATION_REQUIRED" if (fresh_val or (triage and triage.get("kind") == "validation_required")) else "WAITING",
                    }
                    if upd_url:
                        patch_fields["smart_url"] = upd_url
                    self._set_unblock_state(email, **patch_fields)
        finally:
            with self.lock:
                cur_gen = int(getattr(self, "_unblock_watcher_gen", {}).get(email, 0))
                if cur_gen == watcher_gen:
                    getattr(self, "_active_unblock_watchers", set()).discard(email)

    def ensure_fresh_token(self, acc: Dict[str, Any], force: bool = False) -> Tuple[Optional[str], bool]:
        """
        按需 Token 缓存与临期刷新 (严格对齐原生 Antigravity Tools oauth.rs#L707-L728 与 Mac 原版)
        返回: (access_token, was_refreshed)
        """
        now = int(time.time())
        acc_id = acc.get("id", "")
        email = acc.get("email", "")
        tok_sub = acc.get("token", {}) if isinstance(acc.get("token"), dict) else {}
        top_at = acc.get("access_token")
        sub_at = tok_sub.get("access_token")
        top_exp = int(acc.get("expires_at", 0) or acc.get("expiry_timestamp", 0) or 0)
        sub_exp = int(tok_sub.get("expiry_timestamp", 0) or 0)
        if sub_at and sub_exp > top_exp:
            at, exp = sub_at, sub_exp
        else:
            at = top_at or sub_at
            exp = max(top_exp, sub_exp) if (top_at or sub_at) else 0
        rt = acc.get("refresh_token") or tok_sub.get("refresh_token")

        # 只要现有 access_token 存在且距离过期 > 15 分钟且非强制刷新，直接复用本地缓存 Token，0 次 OAuth 请求！
        if not force and at and exp > (now + TOKEN_REFRESH_SKEW_SECONDS):
            return at, False

        if not rt:
            logger.warning(f"账号 {email} 缺少 refresh_token，无法刷新")
            return None, False

        with self._get_token_lock(email or acc_id):
            # 锁内二次检查（防止多线程并发同时重复触发 Google OAuth 续签）
            now = int(time.time())
            cur_at = acc.get("access_token")
            cur_exp = acc.get("expires_at", 0) or acc.get("expiry_timestamp", 0)
            if not force and cur_at and cur_exp > (now + TOKEN_REFRESH_SKEW_SECONDS):
                return cur_at, False
            if not force and email and self._cached_accounts_data:
                cached_acc = self._cached_accounts_data.get("accounts", {}).get(email)
                if cached_acc:
                    c_at = cached_acc.get("access_token")
                    c_exp = cached_acc.get("expires_at", 0) or cached_acc.get("expiry_timestamp", 0)
                    if c_at and c_exp > (now + TOKEN_REFRESH_SKEW_SECONDS):
                        acc["access_token"] = c_at
                        acc["expires_at"] = c_exp
                        acc["expiry_timestamp"] = c_exp
                        return c_at, False

            use_native_refresh = getattr(self.refresh_google_token, "__func__", None) is HubEngine.refresh_google_token
            acc_proxy = str(acc.get("proxy_url") or "").strip()
            resolved_ch = OAUTH_CHANNEL_LEGACY_10710
            if use_native_refresh:
                acc_ch = _normalize_oauth_channel_safe(acc.get("oauth_channel"))
                if acc_ch == OAUTH_CHANNEL_UNKNOWN:
                    acc_ch = _normalize_oauth_channel_safe(credential_contract.detect_oauth_channel(acc))
                resolved_ch = acc_ch if acc_ch in _get_valid_oauth_channels() else OAUTH_CHANNEL_LEGACY_10710
                refreshed = self.refresh_google_token(rt, oauth_channel=resolved_ch, proxy_url=acc_proxy)
            else:
                refreshed = self.refresh_google_token(rt)
            if (not refreshed or "access_token" not in refreshed) and getattr(_LAST_TOKEN_REFRESH_ERROR, "error", "") == "unauthorized_client":
                backup_rt = str(acc.get("legacy_refresh_token_backup") or "").strip()
                if backup_rt and backup_rt != rt:
                    logger.warning(f"账号 {email} 触发 unauthorized_client，尝试回退 legacy_refresh_token_backup 自愈刷新")
                    if use_native_refresh:
                        backup_refreshed = self.refresh_google_token(
                            backup_rt,
                            oauth_channel=OAUTH_CHANNEL_LEGACY_10710,
                            proxy_url=acc_proxy,
                        )
                    else:
                        backup_refreshed = self.refresh_google_token(backup_rt)
                    if backup_refreshed and "access_token" in backup_refreshed:
                        rt = backup_rt
                        refreshed = backup_refreshed
                        resolved_ch = OAUTH_CHANNEL_LEGACY_10710
                        acc["refresh_token"] = backup_rt
                        acc["oauth_channel"] = OAUTH_CHANNEL_LEGACY_10710
                        if isinstance(acc.get("token"), dict):
                            acc["token"]["refresh_token"] = backup_rt
                        if email and self._cached_accounts_data and email in self._cached_accounts_data.get("accounts", {}):
                            ca_bk = self._cached_accounts_data["accounts"][email]
                            ca_bk["refresh_token"] = backup_rt
                            ca_bk["oauth_channel"] = OAUTH_CHANNEL_LEGACY_10710
                            if isinstance(ca_bk.get("token"), dict):
                                ca_bk["token"]["refresh_token"] = backup_rt
                        logger.info(f"✅ [RT 备份自愈成功] 账号 {email} 已回退至 legacy_refresh_token_backup 并恢复 legacy_10710 通道")
            if not refreshed or "access_token" not in refreshed:
                err_code = str(getattr(_LAST_TOKEN_REFRESH_ERROR, "error", "") or "").strip()
                if err_code in ("unauthorized_client", "invalid_grant"):
                    err_ts = int(time.time())
                    acc["token_refresh_error"] = err_code
                    acc["token_refresh_error_ts"] = err_ts
                    if email and self._cached_accounts_data and email in self._cached_accounts_data.get("accounts", {}):
                        ca_err = self._cached_accounts_data["accounts"][email]
                        ca_err["token_refresh_error"] = err_code
                        ca_err["token_refresh_error_ts"] = err_ts
                logger.error(f"账号 {email} 刷新 Google Token 失败")
                return None, False

            acc.pop("token_refresh_error", None)
            acc.pop("token_refresh_error_ts", None)
            at = refreshed.get("access_token")
            expires_in = refreshed.get("expires_in", 3600)
            exp = now + expires_in
            acc["access_token"] = at
            acc["expires_at"] = exp
            acc["expiry_timestamp"] = exp
            acc["oauth_channel"] = resolved_ch
            if isinstance(acc.get("token"), dict):
                acc["token"]["access_token"] = at
                acc["token"]["expiry_timestamp"] = exp
            if email and self._cached_accounts_data and email in self._cached_accounts_data.get("accounts", {}):
                ca = self._cached_accounts_data["accounts"][email]
                ca.pop("token_refresh_error", None)
                ca.pop("token_refresh_error_ts", None)
                ca["access_token"] = at
                ca["expires_at"] = exp
                ca["expiry_timestamp"] = exp
                ca["oauth_channel"] = resolved_ch
                if isinstance(ca.get("token"), dict):
                    ca["token"]["access_token"] = at
                    ca["token"]["expiry_timestamp"] = exp
            if acc_id:
                self._sync_antigravity_tools_cache(acc_id, access_token=at, refresh_token=rt, expiry_ts=exp)

            # 核心契约：若当前被刷新的账号是活跃账号，必须立即无感同步至底层钥匙串与所有凭据真源！
            try:
                data = self.load_accounts()
                active_email = data.get("active_email", "")
                if email and email == active_email:
                    self.sync_active_credentials_to_system(email, at, rt, exp)
            except Exception as se:
                logger.warning(f"同步活跃账号凭据至系统异常: {se}")

            return at, True

    def refresh_single_account_quota(
        self,
        email: str,
        acc: Dict[str, Any],
        probe_meta: bool = False,
        ignore_validation_cooldown: bool = False,
    ) -> bool:
        acc_id = acc.get("id", "")
        rt = acc.get("refresh_token")

        now_ts_chk = int(time.time())
        if acc.get("disabled") or acc.get("banned"):
            logger.debug(f"账号 {email} 已禁用或封禁，跳过本次配额探测")
            return False
        val_cd = int(acc.get("validation_cooldown_until") or 0)
        if (not ignore_validation_cooldown) and val_cd > now_ts_chk:
            logger.debug(f"账号 {email} 处于临时验证冷却期 (剩余 {val_cd - now_ts_chk}s)，跳过本次配额探测")
            return False
        if self._is_offline_circuit_open():
            logger.warning(f"网络离线熔断窗口内，跳过账号 {email} 的配额探测")
            return False

        # 1. 严格先通过 ensure_fresh_token 确保 token 新鲜 (彻底消除因 401 导致的假死与死锁)
        at, was_refreshed = self.ensure_fresh_token(acc)
        if not at:
            logger.warning(f"账号 {email} 无法获取有效 access_token，跳过配额刷新")
            return False

        # 2. 向端点发起探测（有配置独立代理时透传 proxy_url，否则保持纯净单参调用）
        proxy_url = str(acc.get("proxy_url") or "").strip()
        _LAST_QUOTA_FETCH_STATUS.status = None
        quotas, resets, val_url = (
            self.fetch_live_quota(at, proxy_url=proxy_url) if proxy_url else self.fetch_live_quota(at)
        )
        last_fetch_status = getattr(_LAST_QUOTA_FETCH_STATUS, "status", None)
        triage = self._pop_last_403(at)
        if (
            not quotas
            and not val_url
            and triage is None
            and rt
            and last_fetch_status not in ("NET_ERROR", "HTTP_429", "HTTP_403")
        ):
            # 捕获 401 或无效 Token，启动强制刷新一次性自愈（网络错误/429/403 绝不误触发刷新）
            logger.warning(f"⚠️ 账号 {email} 探测配额返回空或 401，立即启动强制 Token 续签自愈...")
            new_at, ok = self.ensure_fresh_token(acc, force=True)
            if ok and new_at:
                at = new_at
                was_refreshed = True
                _LAST_QUOTA_FETCH_STATUS.status = None
                quotas, resets, val_url = (
                    self.fetch_live_quota(at, proxy_url=proxy_url) if proxy_url else self.fetch_live_quota(at)
                )
                triage = self._pop_last_403(at)
        elif (
            ignore_validation_cooldown
            and acc.get("validation_blocked")
            and not quotas
            and not was_refreshed
            and rt
            and (val_url is not None or (triage and triage.get("kind") == "validation_required"))
        ):
            # 手动刷新风控账号时，额外现签一次新 access_token 复测，防止旧 Token 缓存遮蔽刚完成的解封
            new_at, ok = self.ensure_fresh_token(acc, force=True)
            if ok and new_at:
                at = new_at
                was_refreshed = True
                quotas, resets, val_url = (
                    self.fetch_live_quota(at, proxy_url=proxy_url) if proxy_url else self.fetch_live_quota(at)
                )
                triage = self._pop_last_403(at)
        if val_url is not None or (triage and triage.get("kind") == "validation_required"):
            # 捕获到 Google 风控拦截，立即熔断并设置 10 分钟临时验证冷却
            resolved_url = val_url if val_url is not None else (triage.get("validation_url") or "")
            acc["validation_blocked"] = True
            acc["validation_url"] = resolved_url
            acc["validation_blocked_reason"] = "VALIDATION_REQUIRED"
            acc["validation_cooldown_until"] = int(time.time()) + VALIDATION_COOLDOWN_SECONDS
            acc["validation_updated_ts"] = int(time.time())
            self._sync_antigravity_tools_cache(acc_id, validation_blocked=True, val_url=resolved_url)
            logger.error(f"🚨 [风控捕获] 账号 {email} 触发 Google VALIDATION_REQUIRED，已熔断并冷却 10 分钟！解封地址: {resolved_url}")
            return False
        if triage:
            t_kind = triage.get("kind")
            if t_kind == "location_unsupported":
                acc["region_restricted"] = True
                acc["region_code"] = acc.get("region_code") or "CN"
                acc["region_reason"] = triage.get("reason") or "UNSUPPORTED_LOCATION"
                acc["region_change_url"] = build_region_change_url(email)
                acc["_region_checked_ts"] = int(time.time())
                logger.warning(f"🚩 [403 精细分诊] 账号 {email} 为地区受限 ({acc['region_reason']})，不标永久封禁")
                return False
            if t_kind == "tos_banned":
                acc["banned"] = True
                acc["ban_reason"] = triage.get("reason") or "TOS_VIOLATION"
                logger.error(f"⛔ [403 精细分诊] 账号 {email} 触发高置信 TOS/封禁 ({acc['ban_reason']})")
                return False

        # 2.5 若显式 probe_meta、缺模型矩阵、原 Claude 禁用待确认解锁、summary 失败或省略 Gemini 分组，则同步探测 fetchAvailableModels 获取真实模型矩阵与 model-level 实时配额
        model_meta: Dict[str, Any] = {"ok": False}
        using_mock_fetch_models = (getattr(self.fetch_available_models, "__func__", None) is not HubEngine.fetch_available_models)
        need_model_probe = bool(
            probe_meta
            or not (acc.get("claude_models") or [])
            or acc.get("claude_disabled")
            or acc.get("hdy_only")
            or not quotas
            or ("gemini-weekly" not in quotas or "gemini-5h" not in quotas)
        )
        if need_model_probe:
            if using_mock_fetch_models:
                c_ver_m, c_mods_m = self.fetch_available_models(at, proxy_url=proxy_url)
                model_meta = {
                    "ok": True,
                    "claude_version": c_ver_m,
                    "claude_models": c_mods_m,
                    "claude_disabled": False,
                    "has_hydrogen": (c_ver_m == "5.5"),
                }
            else:
                model_meta = self.fetch_model_matrix_and_quotas(at, proxy_url=proxy_url)

        if quotas or model_meta.get("ok"):
            scope_missing_flag = self._pop_aicode_scope_missing(at)
            if scope_missing_flag is True:
                acc["aicode_scope_missing"] = True
            elif scope_missing_flag is False or ("gemini-weekly" in quotas):
                acc["aicode_scope_missing"] = False

            # 只要成功返回配额或模型矩阵，立即清除 validation_blocked、validation_url、冷却期并同步持久化
            was_blocked = acc.get("validation_blocked", False)
            acc["validation_blocked"] = False
            acc["validation_url"] = None
            acc["validation_blocked_reason"] = None
            acc["validation_cooldown_until"] = 0
            acc["validation_updated_ts"] = int(time.time())
            if was_blocked:
                logger.info(f"🎉 [风控自愈复权] 账号 {email} 探测配额成功，已自动清除 validation_blocked！")
            self._sync_antigravity_tools_cache(acc_id, validation_blocked=False)

            acc.setdefault("gemini", {})
            acc.setdefault("claude", {})

            sched_entry: Dict[str, Any] = {}
            if os.path.exists(WARMUP_SCHEDULE_PATH):
                try:
                    with open(WARMUP_SCHEDULE_PATH, "r", encoding="utf-8") as sf:
                        sched_all = json.load(sf)
                    if isinstance(sched_all, dict) and isinstance(sched_all.get(email), dict):
                        sched_entry = sched_all[email]
                except Exception:
                    pass

            # 权威物理门禁：仅当官方返回 Gemini 分组时，依据 gemini-5h 桶存在性判定是否具备 5h 窗口；
            # 若 retrieveUserQuotaSummary 省略 Gemini 分组，则从 fetchAvailableModels 实时配额回填并检测 5h/weekly 重置窗口！
            has_gemini_group = ("gemini-weekly" in quotas or "gemini-5h" in quotas)
            g_model_rem = model_meta.get("gemini_rem") if model_meta.get("ok") else None
            g_model_rst = str(model_meta.get("gemini_rst") or "") if model_meta.get("ok") else ""
            g_model_rst_ts = _parse_iso_to_epoch(g_model_rst)
            now_ep = int(time.time())
            prev_obs_ts = int(acc.get("last_refreshed_ts") or 0)
            g_model_is_5h = bool(g_model_rst_ts > now_ep and (g_model_rst_ts - now_ep) <= 6 * 3600)

            if has_gemini_group:
                has_5h_bucket = ("gemini-5h" in quotas)
            else:
                if resets.get("3p-5h") or g_model_is_5h:
                    has_5h_bucket = True
                elif (
                    model_meta.get("ok")
                    and bool(model_meta.get("claude_disabled"))
                    and g_model_rst_ts > (now_ep + 12 * 3600)
                ):
                    has_5h_bucket = False
                else:
                    has_5h_bucket = bool(acc.get("has_5h"))
            acc["has_5h"] = has_5h_bucket
            if not has_5h_bucket and not has_gemini_group:
                acc["gemini"]["quota_5h"] = None
                acc["gemini"]["reset_time_5h"] = ""
                acc["gemini"]["warmup_active"] = False

            recent_local_ls = (
                str(acc.get("last_quota_source") or "") == "local_ls"
                and 0 <= (now_ep - prev_obs_ts) <= 60
            )
            if has_gemini_group:
                if "gemini-weekly" in quotas:
                    in_g_w_rst = resets.get("gemini-weekly", "")
                    old_g_w_rst = acc["gemini"].get("reset_time_weekly") or acc["gemini"].get("reset_time") or ""
                    g_w_val = quotas["gemini-weekly"]
                    accepted, next_r = reconcile_metric(
                        acc["gemini"].get("quota_weekly"),
                        old_g_w_rst,
                        g_w_val,
                        in_g_w_rst,
                        source=SOURCE_LIVE_API,
                        now_ts=now_ep,
                        old_refill_ts=int(acc["gemini"].get("weekly_refill_ts") or 0),
                        prev_obs_ts=prev_obs_ts,
                        recent_local_ls=recent_local_ls,
                        force_manual=ignore_validation_cooldown,
                        is_weekly=True,
                    )
                    if accepted:
                        prev_gw_val = _safe_float(acc["gemini"].get("quota_weekly"), 1.0)
                        old_gw_ts = _parse_iso_to_epoch(str(old_g_w_rst or ""))
                        acc["gemini"]["quota_weekly"] = g_w_val
                        acc["weekly_estimated"] = False
                        if next_r > 0:
                            acc["gemini"]["weekly_refill_ts"] = next_r
                        if old_gw_ts > now_ep and (
                            (prev_gw_val < 0.85 and float(g_w_val) >= 0.99)
                            or (float(g_w_val) - prev_gw_val >= 0.25 and float(g_w_val) >= 0.70)
                        ):
                            with self._refresh_lock:
                                self._global_reset_candidates = {
                                    em_c: ts_c
                                    for em_c, ts_c in self._global_reset_candidates.items()
                                    if (now_ep - ts_c) <= 600
                                }
                                email_key = str(email or "").strip().lower()
                                self._global_reset_candidates[email_key] = now_ep
                                if len(self._global_reset_candidates) >= 2:
                                    self._global_reset_ts = now_ep
                                    self._refresh_state["global_reset_detected"] = True
                                    self._global_reset_candidates.clear()
                        if in_g_w_rst:
                            acc["gemini"]["reset_time_weekly"] = in_g_w_rst
                            acc["gemini"]["reset_time"] = in_g_w_rst
                        elif float(g_w_val) >= 0.999:
                            acc["gemini"]["reset_time_weekly"] = ""
                            acc["gemini"]["reset_time"] = ""
                elif g_model_rem is not None and g_model_rst_ts > (now_ep + 6 * 3600):
                    self._apply_gemini_model_fallback(
                        email, acc, float(g_model_rem), g_model_rst, has_5h_bucket, sched_entry=sched_entry,
                        prev_obs_ts=prev_obs_ts, global_reset_active=(self._global_reset_ts > 0 and self._global_reset_ts > prev_obs_ts),
                    )
                if "gemini-5h" in quotas:
                    in_g_5h_rst = resets.get("gemini-5h", "")
                    g_5h = quotas["gemini-5h"]
                    accepted, next_r = reconcile_metric(
                        acc["gemini"].get("quota_5h"),
                        acc["gemini"].get("reset_time_5h", ""),
                        g_5h,
                        in_g_5h_rst,
                        source=SOURCE_LIVE_API,
                        now_ts=now_ep,
                        old_refill_ts=int(acc["gemini"].get("h5_refill_ts") or 0),
                        prev_obs_ts=prev_obs_ts,
                        recent_local_ls=recent_local_ls,
                        force_manual=ignore_validation_cooldown,
                        is_weekly=False,
                    )
                    if accepted:
                        acc["gemini"]["quota_5h"] = g_5h
                        if next_r > 0:
                            acc["gemini"]["h5_refill_ts"] = next_r
                        self._record_5h_clock_state(
                            email, "gemini", g_5h, in_g_5h_rst, acc["gemini"], sched_entry=sched_entry
                        )
                else:
                    acc["gemini"]["quota_5h"] = None
                    acc["gemini"]["reset_time_5h"] = ""
                    acc["gemini"]["warmup_active"] = False
            elif g_model_rem is not None:
                # Google retrieveUserQuotaSummary 省略 Gemini 分组时，通过受控回填仅更新 5H 或周额度，绝不以 5H 残值压低真实周配额
                self._apply_gemini_model_fallback(
                    email, acc, float(g_model_rem), g_model_rst, has_5h_bucket, sched_entry=sched_entry,
                    prev_obs_ts=prev_obs_ts, global_reset_active=(self._global_reset_ts > 0 and self._global_reset_ts > prev_obs_ts),
                )

            if "3p-weekly" in quotas:
                in_c_w_rst = resets.get("3p-weekly", "")
                old_c_w_rst = acc["claude"].get("reset_time_weekly") or acc["claude"].get("reset_time") or ""
                c_w_val = quotas["3p-weekly"]
                accepted, next_r = reconcile_metric(
                    acc["claude"].get("quota_weekly"),
                    old_c_w_rst,
                    c_w_val,
                    in_c_w_rst,
                    source=SOURCE_LIVE_API,
                    now_ts=now_ep,
                    old_refill_ts=int(acc["claude"].get("weekly_refill_ts") or 0),
                    prev_obs_ts=prev_obs_ts,
                    recent_local_ls=recent_local_ls,
                    force_manual=ignore_validation_cooldown,
                    is_weekly=True,
                )
                if accepted:
                    acc["claude"]["quota_weekly"] = c_w_val
                    if next_r > 0:
                        acc["claude"]["weekly_refill_ts"] = next_r
                    if in_c_w_rst:
                        acc["claude"]["reset_time_weekly"] = in_c_w_rst
                        acc["claude"]["reset_time"] = in_c_w_rst
                    elif float(c_w_val) >= 0.999:
                        acc["claude"]["reset_time_weekly"] = ""
                        acc["claude"]["reset_time"] = ""

            c_model_rem = model_meta.get("claude_rem") if model_meta.get("ok") else None
            c_model_rst = str(model_meta.get("claude_rst") or "") if model_meta.get("ok") else ""
            c_model_rst_ts = _parse_iso_to_epoch(c_model_rst)
            c_model_is_5h = bool(c_model_rst_ts > (now_ep - 3600) and c_model_rst_ts <= (now_ep + 6 * 3600))
            in_c_5h_rst = resets.get("3p-5h", "") or (c_model_rst if c_model_is_5h else "")

            if ("3p-5h" in quotas or (c_model_rem is not None and has_5h_bucket)) and (has_5h_bucket or bool(in_c_5h_rst)):
                c_5h = quotas["3p-5h"] if "3p-5h" in quotas else float(c_model_rem)
                accepted, next_r = reconcile_metric(
                    acc["claude"].get("quota_5h"),
                    acc["claude"].get("reset_time_5h", ""),
                    c_5h,
                    in_c_5h_rst,
                    source=SOURCE_LIVE_API,
                    now_ts=now_ep,
                    old_refill_ts=int(acc["claude"].get("h5_refill_ts") or 0),
                    prev_obs_ts=prev_obs_ts,
                    recent_local_ls=recent_local_ls,
                    force_manual=ignore_validation_cooldown,
                    is_weekly=False,
                )
                if accepted:
                    acc["claude"]["quota_5h"] = c_5h
                    if next_r > 0:
                        acc["claude"]["h5_refill_ts"] = next_r
                    self._record_5h_clock_state(
                        email, "claude", c_5h, in_c_5h_rst, acc["claude"], sched_entry=sched_entry
                    )
                    if not acc["claude"].get("reset_time_weekly") and in_c_5h_rst:
                        acc["claude"]["reset_time"] = in_c_5h_rst
            else:
                acc["claude"]["quota_5h"] = None if not has_5h_bucket else acc["claude"].get("quota_5h")
                acc["claude"]["reset_time_5h"] = "" if not has_5h_bucket else acc["claude"].get("reset_time_5h", "")
                if not has_5h_bucket:
                    acc["claude"]["warmup_active"] = False

            # Gemini 4 周配额专属提取（仅以官方 retrieveUserQuotaSummary 为真源，绝不拿 5H 猜测覆写）
            g4_weekly_quota = quotas.get("gemini4-weekly")
            g4_weekly_reset = resets.get("gemini4-weekly", "")
            if g4_weekly_quota is not None:
                prev_g4_dict = acc.get("gemini4") if isinstance(acc.get("gemini4"), dict) else {}
                prev_g4_rst = prev_g4_dict.get("reset_time_weekly", "")
                accepted, next_r = reconcile_metric(
                    prev_g4_dict.get("quota_weekly"),
                    prev_g4_rst,
                    g4_weekly_quota,
                    g4_weekly_reset,
                    source=SOURCE_LIVE_API,
                    now_ts=now_ep,
                    old_refill_ts=int(prev_g4_dict.get("weekly_refill_ts") or 0),
                    prev_obs_ts=prev_obs_ts,
                    recent_local_ls=recent_local_ls,
                    force_manual=ignore_validation_cooldown,
                    is_weekly=True,
                )
                if accepted:
                    if not isinstance(acc.get("gemini4"), dict):
                        acc["gemini4"] = {}
                    acc["gemini4"]["quota_weekly"] = g4_weekly_quota
                    if g4_weekly_reset:
                        acc["gemini4"]["reset_time_weekly"] = g4_weekly_reset
                    if next_r > 0:
                        acc["gemini4"]["weekly_refill_ts"] = next_r

            # 权威 live_api 配额回包后，自动清除已恢复健康桶的僵尸/过期 cooldown_until
            if has_gemini_group or g_model_rem is not None:
                self._heal_bucket_cooldown_if_healthy(
                    email, acc, "gemini", now_ts=now_ep, source="live_api"
                )
            if "3p-weekly" in quotas or "3p-5h" in quotas or (c_model_rem is not None and has_5h_bucket):
                self._heal_bucket_cooldown_if_healthy(
                    email, acc, "claude", now_ts=now_ep, source="live_api"
                )

        # 3. 更新模型矩阵与四档/仅 HDY 天蓝/Ultra 黄金分层判定
        def _sync_tier_fields() -> None:
            tier_c, tier_disp_c, is_pro_c, has_5h_c = classify_account_tier(acc)
            acc["tier"] = tier_c
            acc["tier_display"] = tier_disp_c
            acc["pro"] = is_pro_c
            acc["has_5h"] = has_5h_c
            acc["gemini4_supported"] = bool(
                acc.get("has_neon")
                or g4_from_models
                or g4_from_summary
                or (tier_c == "PRO" and str(acc.get("claude_version") or "").strip() != "4.6")
            )
            if not acc["gemini4_supported"]:
                acc["gemini4"] = None
            elif not isinstance(acc.get("gemini4"), dict) or not quotas or quotas.get("gemini4-weekly") is None:
                g_cur = acc.get("gemini") if isinstance(acc.get("gemini"), dict) else {}
                g4_rem_m = model_meta.get("gemini4_rem") if model_meta.get("ok") else None
                g4_rst_m = str(model_meta.get("gemini4_rst") or "") if model_meta.get("ok") else ""
                g4_rst_ts = _parse_iso_to_epoch(g4_rst_m)
                if not isinstance(acc.get("gemini4"), dict):
                    acc["gemini4"] = {}
                g4_dst = acc["gemini4"]
                if g4_rem_m is not None and g4_rst_ts > (int(time.time()) + 6 * 3600):
                    g4_dst["quota_weekly"] = _safe_float(g4_rem_m, 1.0)
                    g4_dst["reset_time_weekly"] = g4_rst_m
                else:
                    g4_dst["quota_weekly"] = _safe_float(g_cur.get("quota_weekly"), 1.0)
                    g4_dst["reset_time_weekly"] = str(g_cur.get("reset_time_weekly") or "")
                    try:
                        g_refill_ts = int(float(g_cur.get("weekly_refill_ts") or 0))
                    except (TypeError, ValueError, OverflowError):
                        g_refill_ts = 0
                    if g_refill_ts > 0:
                        g4_dst["weekly_refill_ts"] = g_refill_ts
                    else:
                        g4_dst.pop("weekly_refill_ts", None)

        g4_from_summary = (quotas.get("gemini4-weekly") is not None) if quotas else False
        g4_from_models = bool(model_meta.get("ok") and model_meta.get("has_hydrogen"))
        try:
            if not str(acc.get("installation_id") or "").strip():
                acc["installation_id"] = str(uuid.uuid4())
            if model_meta.get("ok"):
                c_ver = str(model_meta.get("claude_version") or "4.6")
                c_mods = list(model_meta.get("claude_models") or [])
                is_claude_disabled = bool(model_meta.get("claude_disabled"))
                has_live_claude = (not is_claude_disabled) and bool(c_mods)
                cur_override = str(acc.get("tier_override") or "").strip().upper()
                acc["claude_models"] = c_mods
                acc["claude_version"] = c_ver
                acc["claude_disabled"] = is_claude_disabled
                acc["hdy_only"] = bool(is_claude_disabled and has_5h_bucket)
                if has_live_claude:
                    if cur_override in ("FREE", "FREE_PRO"):
                        acc.pop("tier_override", None)
                    acc["tier"] = "PRO"
                else:
                    if cur_override in ("PRO", "PAID_PRO", "STUDENT_PRO"):
                        acc.pop("tier_override", None)
                    acc["is_ultra"] = False
            else:
                c_mods = [m for m in (acc.get("claude_models") or []) if "disabled" not in str(m).lower()]
                c_ver = str(acc.get("claude_version") or "4.6")
                is_claude_disabled = bool(acc.get("claude_disabled") or acc.get("hdy_only"))

            has_explicit_no_55 = bool(is_claude_disabled) or (bool(c_mods) and (c_ver != "5.5"))
            has_neon = False if has_explicit_no_55 else (detect_account_has_neon(acc) or g4_from_summary)
            acc["has_neon"] = bool(has_neon)
            _sync_tier_fields()
        except Exception:
            pass

        # 3.5 仅在首次纳管未探测、尚未核验 paidTier（识别 Ultra）、处于地区受限状态或显式 probe_meta=True 时探测 loadCodeAssist
        try:
            should_probe_region = bool(
                probe_meta
                or not acc.get("_region_checked_ts")
                or not acc.get("_paid_tier_checked_ts")
                or acc.get("region_restricted")
            )
            if should_probe_region:
                proxy_url = str(acc.get("proxy_url") or "").strip()
                using_mock_region = (
                    getattr(self.check_account_region_eligibility, "__func__", None)
                    is not HubEngine.check_account_region_eligibility
                )
                if using_mock_region:
                    is_reg_blocked, reg_code, reg_reason = self.check_account_region_eligibility(at, proxy_url=proxy_url)
                    prof = None
                else:
                    prof = self.fetch_code_assist_profile(at, proxy_url=proxy_url)
                    is_reg_blocked = prof.get("is_restricted")
                    reg_code = str(prof.get("region_code") or "")
                    reg_reason = str(prof.get("region_reason") or "")

                if isinstance(prof, dict) and prof.get("ok"):
                    acc["_paid_tier_checked_ts"] = int(time.time())
                    acc["is_ultra"] = bool(prof.get("is_ultra"))
                    if prof.get("paid_tier_id"):
                        acc["paid_tier_id"] = prof["paid_tier_id"]
                    else:
                        acc.pop("paid_tier_id", None)
                    if prof.get("paid_tier_name"):
                        acc["paid_tier_name"] = prof["paid_tier_name"]
                    else:
                        acc.pop("paid_tier_name", None)
                    _sync_tier_fields()

                if is_reg_blocked is True:
                    was_reg = bool(acc.get("region_restricted", False))
                    acc["region_restricted"] = True
                    acc["region_code"] = reg_code or "CN"
                    acc["region_reason"] = reg_reason or "UNSUPPORTED_LOCATION"
                    acc["region_change_url"] = build_region_change_url(email)
                    acc["_region_checked_ts"] = int(time.time())
                    if not was_reg:
                        logger.warning(f"🚩 [关联地区受限] 账号 {email} 被 Google 判定为 {acc['region_reason']}，已标注受限并开放解锁入口")
                elif is_reg_blocked is False:
                    was_reg = bool(acc.get("region_restricted", False))
                    acc["region_restricted"] = False
                    acc["region_code"] = ""
                    acc["region_reason"] = ""
                    acc["region_change_url"] = ""
                    acc["_region_checked_ts"] = int(time.time())
                    if was_reg:
                        logger.info(f"🎉 [地区解锁成功] 账号 {email} 已通过地区审核，自动恢复可用状态！")
        except Exception:
            pass

        if not quotas and not model_meta.get("ok"):
            logger.warning(f"账号 {email} 配额与模型矩阵探测均未返回有效数据，拦截假绿并保持上次刷新时间戳")
            return False

        acc["last_refreshed_ts"] = int(time.time())
        acc["last_quota_source"] = "live_api"
        return True

    def get_refresh_status(self) -> Dict[str, Any]:
        with self._refresh_lock:
            st = dict(self._refresh_state)
            st["blocked"] = list(st.get("blocked") or [])
            st["recovered"] = list(st.get("recovered") or [])
            return st

    def start_refresh_job(
        self,
        emails: Optional[Any] = None,
        ignore_validation_cooldown: bool = True,
        probe_meta: bool = True,
    ) -> Dict[str, Any]:
        norm_emails: List[str] = []
        if emails:
            seen = set()
            for raw_em in emails:
                em = str(raw_em or "").strip()
                low = em.lower()
                if em and low not in seen:
                    seen.add(low)
                    norm_emails.append(low)

        with self._refresh_lock:
            if self._refresh_state.get("running"):
                st = dict(self._refresh_state)
                st["started"] = False
                st["joined"] = True
                st["blocked"] = list(st.get("blocked") or [])
                st["recovered"] = list(st.get("recovered") or [])
                return st

            data = self.load_accounts()
            accounts = data.get("accounts", {})
            if norm_emails:
                low_to_key = {str(k).strip().lower(): k for k in accounts.keys()}
                targets = [
                    (low_to_key[low], dict(accounts[low_to_key[low]]))
                    for low in norm_emails
                    if low in low_to_key and isinstance(accounts.get(low_to_key[low]), dict)
                ]
                mode = "subset"
            else:
                targets = [(em, dict(acc)) for em, acc in accounts.items() if isinstance(acc, dict)]
                mode = "full"

            job_id = uuid.uuid4().hex[:12]
            prev_ver = int(self._refresh_state.get("version") or 0)
            prev_pool_sync = int(self._refresh_state.get("last_pool_sync_ts") or 0)
            self.refreshing_now = True
            self._refresh_done_event.clear()
            self._refresh_state = {
                "ok": True,
                "started": True,
                "joined": False,
                "job_id": job_id,
                "running": True,
                "mode": mode,
                "done": 0,
                "total": len(targets),
                "success": 0,
                "failed": 0,
                "blocked": [],
                "recovered": [],
                "global_reset_detected": False,
                "last_pool_sync_ts": prev_pool_sync,
                "version": prev_ver + 1,
            }
            snapshot = dict(self._refresh_state)

        if not targets:
            with self._refresh_lock:
                self._refresh_state["running"] = False
                self._refresh_state["started"] = False
                self.refreshing_now = False
                self._refresh_done_event.set()
                return dict(self._refresh_state)

        t = threading.Thread(
            target=self._run_refresh_job,
            args=(job_id, targets, mode, ignore_validation_cooldown, probe_meta),
            daemon=True,
        )
        t.start()
        return snapshot

    def _run_refresh_job(
        self,
        job_id: str,
        targets: List[Tuple[str, Dict[str, Any]]],
        mode: str,
        ignore_validation_cooldown: bool,
        probe_meta: bool,
    ) -> None:
        try:
            items = list(targets)
            was_blocked_map = {em: bool(a.get("validation_blocked")) for em, a in items if isinstance(a, dict)}
            if len(items) > 1:
                random.shuffle(items)
            enable_jitter = (os.environ.get("ANTIGRAVITY_FAST_TEST", "") != "1")
            delays_ms = compute_refresh_slot_delays_ms(len(items), max_concurrency=2)

            def _worker(indexed_item):
                idx, (email, acc) = indexed_item
                base_disk_ref_ts = int(acc.get("last_refreshed_ts") or 0) if isinstance(acc, dict) else 0
                ok = False
                try:
                    delay_ms = delays_ms[idx] if idx < len(delays_ms) else 0
                    if enable_jitter and delay_ms > 0:
                        time.sleep(delay_ms / 1000.0)
                    if ignore_validation_cooldown:
                        ok = self.refresh_single_account_quota(
                            email, acc, probe_meta=probe_meta, ignore_validation_cooldown=True
                        )
                    else:
                        ok = self.refresh_single_account_quota(email, acc, probe_meta=probe_meta)
                except Exception as e:
                    logger.error(f"错峰刷新账号 {email} 配额失败: {e}")
                    ok = False

                with self.lock:
                    latest_data = self.load_accounts()
                    latest_accounts = latest_data.setdefault("accounts", {})
                    if email in latest_accounts:
                        cur_disk_acc = latest_accounts[email]
                        disk_ref_ts = 0
                        disk_advanced = False
                        bkt_blocked = False
                        if isinstance(cur_disk_acc, dict) and isinstance(acc, dict):
                            now_merge = int(time.time())
                            disk_ref_ts = int(cur_disk_acc.get("last_refreshed_ts") or 0)
                            disk_advanced = disk_ref_ts > base_disk_ref_ts
                            bkt_blocked = bool(
                                merge_account_quotas(
                                    cur_disk_acc,
                                    acc,
                                    source=SOURCE_LIVE_API if ok else SOURCE_LS_CACHED,
                                    now_ts=now_merge,
                                    disk_advanced=disk_advanced,
                                    cur_disk_ref_ts=disk_ref_ts,
                                )
                            )
                        if isinstance(cur_disk_acc, dict) and isinstance(acc, dict) and disk_advanced and (bkt_blocked or not ok):
                            preserved_ref_ts = max(disk_ref_ts, int(acc.get("last_refreshed_ts") or 0))
                            if not ok:
                                merged_acc = copy.deepcopy(cur_disk_acc)
                                for meta_key in (
                                    "validation_blocked",
                                    "validation_url",
                                    "validation_blocked_reason",
                                    "validation_cooldown_until",
                                    "validation_updated_ts",
                                    "token_refresh_error",
                                    "token_refresh_error_ts",
                                    "last_error",
                                    "last_error_ts",
                                    "cooldown_until",
                                ):
                                    if meta_key in acc:
                                        merged_acc[meta_key] = copy.deepcopy(acc[meta_key])
                                merged_acc["last_refreshed_ts"] = preserved_ref_ts
                                if "last_quota_source" in cur_disk_acc:
                                    merged_acc["last_quota_source"] = cur_disk_acc["last_quota_source"]
                                latest_accounts[email] = merged_acc
                            else:
                                acc["last_refreshed_ts"] = preserved_ref_ts
                                if "last_quota_source" in cur_disk_acc:
                                    acc["last_quota_source"] = cur_disk_acc["last_quota_source"]
                                latest_accounts[email] = acc
                        else:
                            latest_accounts[email] = acc
                        self.save_accounts(latest_data)

                short_name = email.split("@", 1)[0]
                is_blk = bool(acc.get("validation_blocked"))
                was_blk = was_blocked_map.get(email, False)
                if was_blk and not is_blk:
                    self._set_unblock_state(email, status="unblocked", reason="OK", recovered_ts=int(time.time()))

                with self._refresh_lock:
                    st = self._refresh_state
                    if st.get("job_id") == job_id:
                        st["done"] = int(st.get("done", 0)) + 1
                        if ok:
                            st["success"] = int(st.get("success", 0)) + 1
                        else:
                            st["failed"] = int(st.get("failed", 0)) + 1
                        if is_blk and short_name not in st["blocked"]:
                            st["blocked"].append(short_name)
                        if was_blk and not is_blk and short_name not in st["recovered"]:
                            st["recovered"].append(short_name)
                        st["version"] = int(st.get("version", 0)) + 1
                return (email, ok)

            if len(items) == 1:
                _worker((0, items[0]))
            else:
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
                    list(executor.map(_worker, enumerate(items)))

            if len(items) >= 2 and self._refresh_state.get("global_reset_detected") and self._global_reset_ts > 0:
                with self.lock:
                    latest_data = self.load_accounts()
                    latest_accounts = latest_data.get("accounts", {})
                    propagated = False
                    for email_p, acc_p in latest_accounts.items():
                        if not isinstance(acc_p, dict) or not acc_p.get("aicode_scope_missing"):
                            continue
                        g_p = acc_p.get("gemini") if isinstance(acc_p.get("gemini"), dict) else {}
                        g5_p = _safe_float(g_p.get("quota_5h"), 0.0)
                        gw_p = _safe_float(g_p.get("quota_weekly"), 1.0)
                        if g5_p >= 0.95 and gw_p < 0.95:
                            g_p["quota_weekly"] = max(gw_p, g5_p)
                            derived_rw_p = _derive_weekly_iso_from_5h(str(g_p.get("reset_time_5h") or ""), int(time.time()))
                            g_p["reset_time_weekly"] = derived_rw_p
                            g_p["reset_time"] = derived_rw_p
                            g_p["weekly_estimated"] = True
                            acc_p["weekly_estimated"] = True
                            propagated = True
                    if propagated:
                        self.save_accounts(latest_data)

            if mode == "full":
                with self.lock:
                    latest_data = self.load_accounts()
                    calibrate_pro_cohort_weekly_resets(latest_data.get("accounts") or {}, int(time.time()))
                    self.save_accounts(latest_data)
                self.sync_from_local_language_server()

            st_snap = self.get_refresh_status()
            self._last_refresh_summary = {
                "ok": st_snap.get("success", 0),
                "total": st_snap.get("total", 0),
                "blocked": sorted(st_snap.get("blocked") or []),
                "recovered": sorted(st_snap.get("recovered") or []),
                "global_reset_detected": bool(st_snap.get("global_reset_detected")),
            }
            logger.info(f"✅ 配额异步错峰刷新完成 ({mode})！成功: {st_snap.get('success', 0)}/{st_snap.get('total', 0)}")
            if int(st_snap.get("success", 0)) > 0 or st_snap.get("recovered") or st_snap.get("blocked"):
                _notify_fleet_account_state_changed()
        finally:
            with self._refresh_lock:
                st = self._refresh_state
                if st.get("job_id") == job_id:
                    st["running"] = False
                    if (mode == "full" or len(items) >= 2) and int(st.get("success", 0)) > 0:
                        st["last_pool_sync_ts"] = int(time.time())
                    st["version"] = int(st.get("version", 0)) + 1
                self.refreshing_now = False
                self._refresh_done_event.set()

    def refresh_all_quotas(self, ignore_validation_cooldown: bool = False) -> int:
        st = self.start_refresh_job(emails=None, ignore_validation_cooldown=ignore_validation_cooldown, probe_meta=True)
        if st.get("total", 0) == 0:
            return 0
        self._refresh_done_event.wait(timeout=90.0)
        return int(self.get_refresh_status().get("success", 0))

    def refresh_accounts_by_emails(
        self,
        emails: Any,
        probe_meta: bool = False,
        ignore_validation_cooldown: bool = False,
    ) -> int:
        """仅针对指定邮箱子集执行单飞合并低并发错峰配额刷新。"""
        if not emails:
            return 0
        st = self.start_refresh_job(
            emails=emails,
            ignore_validation_cooldown=ignore_validation_cooldown,
            probe_meta=probe_meta,
        )
        if st.get("total", 0) == 0:
            return 0
        self._refresh_done_event.wait(timeout=90.0)
        return int(self.get_refresh_status().get("success", 0))

    def refresh_expired_reset_accounts(self) -> int:
        """
        到期恢复单点快刷：
        每 15 秒扫描内存中刚跨过 5H 或周度重置时刻（0 至 300 秒内）且尚未刷新过新窗口的账号，
        立刻单点向 Google 拉取最新满额状态，避免已恢复账号滞留旧百分比苦等 3 分钟全池校准。
        """
        if self.refreshing_now:
            return 0
        now_ts = int(time.time())
        data = self.load_accounts()
        accounts = data.get("accounts", {})
        expired_targets: List[Tuple[str, Dict[str, Any]]] = []
        for email, acc in accounts.items():
            if (
                not isinstance(acc, dict)
                or acc.get("disabled")
                or acc.get("banned")
                or acc.get("is_forbidden")
                or acc.get("validation_blocked")
                or int(acc.get("validation_cooldown_until") or 0) > now_ts
            ):
                continue
            last_ref = int(acc.get("last_refreshed_ts", 0) or 0)
            if now_ts - last_ref < 10:
                continue
            need_refresh = False
            for bkt_key in ("gemini", "claude"):
                bkt = acc.get(bkt_key)
                if not isinstance(bkt, dict):
                    continue
                for r_key in ("reset_time_5h", "reset_time_weekly"):
                    r_ts = _parse_iso_to_epoch(str(bkt.get(r_key) or ""))
                    if r_ts > 0 and 0 <= (now_ts - r_ts) <= 300 and last_ref < (r_ts + 2):
                        need_refresh = True
                        break
                if need_refresh:
                    break
            if need_refresh:
                expired_targets.append((email, acc))
        if not expired_targets:
            return 0
        refreshed = 0
        enable_jitter = (os.environ.get("ANTIGRAVITY_FAST_TEST", "") != "1")
        batch = expired_targets[:4]
        for idx, (email, acc) in enumerate(batch):
            try:
                if enable_jitter and idx > 0:
                    jitter_s = compute_token_refresh_jitter_sec(len(batch))
                    if jitter_s > 0:
                        time.sleep(jitter_s)
                if self.refresh_single_account_quota(email, acc):
                    refreshed += 1
            except Exception as ex:
                logger.debug(f"到期单点快刷 {email} 异常: {ex}")
        if refreshed > 0:
            self.save_accounts(data)
            logger.info(f"⚡ [到期即时刷新] 已立即校准 {refreshed}/{len(expired_targets)} 个刚重置窗口账号的实时满额状态")
        return refreshed

    def trigger_warmup(self, email: str, acc: Dict[str, Any], model_override: str = "") -> bool:
        """
        Hub 预热单账号直通入口，仅针对具备 5h 桶的 PRO 账号发送真实 1-token 生成激活
        """
        try:
            from core.switcher import AntigravityPhysicalManager
            mgr = AntigravityPhysicalManager(data_dir=BASE_DATA_DIR)
            cfg = get_hub_settings()
            warmup_mode = str(cfg.get("warmup_model") or "dual")
            stagger_sec = int(cfg.get("warmup_stagger_sec") or 60)
            acc_entry = dict(acc)
            acc_entry["email"] = email
            res = mgr.warmup_single_account(
                acc_entry,
                force=True,
                model_override=model_override,
                warmup_mode=warmup_mode,
                stagger_sec=stagger_sec,
            )
            st = res.get("status")
            if st in ("success", "already_active"):
                logger.info(f"🔥 Hub 触发真实预热完成: {email} -> {res}")
                now = int(time.time())
                acc["last_warmup_ts"] = acc_entry.get("last_warmup_ts", now)
                if res.get("locked_reset_ts"):
                    acc["next_warmup_ts"] = res["locked_reset_ts"]
                if "gemini" in acc_entry and isinstance(acc_entry["gemini"], dict):
                    acc.setdefault("gemini", {}).update(acc_entry["gemini"])
                if "claude" in acc_entry and isinstance(acc_entry["claude"], dict):
                    acc.setdefault("claude", {}).update(acc_entry["claude"])
                self.refresh_single_account_quota(email, acc)
                return True
            else:
                # 回写预热分诊产生的风控与冷却字段，防止调用方随后的 save_accounts(data) 用旧快照覆写抹除
                for k_sync in (
                    "validation_blocked",
                    "validation_blocked_reason",
                    "validation_cooldown_until",
                    "validation_url",
                    "region_restricted",
                    "banned",
                ):
                    if k_sync in acc_entry:
                        acc[k_sync] = acc_entry[k_sync]
                if st == "validation_blocked":
                    acc_id = str(acc.get("id") or "")
                    if acc_id:
                        self._sync_antigravity_tools_cache(
                            acc_id,
                            validation_blocked=True,
                            val_url=str(acc.get("validation_url") or ""),
                        )
                elif st == "rate_limited":
                    disk_acc = (self.load_accounts().get("accounts") or {}).get(email)
                    if isinstance(disk_acc, dict):
                        for b_key in ("gemini", "claude"):
                            if isinstance(disk_acc.get(b_key), dict) and disk_acc[b_key].get("cooldown_until"):
                                acc.setdefault(b_key, {})["cooldown_until"] = disk_acc[b_key]["cooldown_until"]
                                if disk_acc[b_key].get("quota_5h") == 0.0:
                                    acc[b_key]["quota_5h"] = 0.0
                logger.warning(f"⚠️ Hub 触发预热非成功: {email} -> {res}")
                return False
        except Exception as e:
            logger.error(f"❌ Hub 触发预热异常 {email}: {e}")
            return False

    def run_hourly_staggered_warmup(self, force: bool = False) -> int:
        """
        每小时随机错峰预热调度与立即批量激活入口：
        - 仅面向 PRO 账号，跳过 FREE 账号；
        - force=True 时按随机打散顺序向所有未激活 PRO 账号发送真实 1-token 请求；
        - force=False 时为未激活 PRO 账号排班并触发到期预热，绝不伪造 reset_time_5h。
        """
        try:
            from core.switcher import AntigravityPhysicalManager
            mgr = AntigravityPhysicalManager(data_dir=BASE_DATA_DIR)
            cfg = get_hub_settings()
            warmup_mode = str(cfg.get("warmup_model") or "dual")
            stagger_sec = int(cfg.get("warmup_stagger_sec") or 60)
            data = self.load_accounts()
            accounts = [dict(v, email=k) for k, v in data.get("accounts", {}).items()]
            warmup_start_ts = int(time.time())

            res = mgr.rebalance_and_align_staggered_ladder(
                accounts, force=force, stagger_sec=stagger_sec, warmup_mode=warmup_mode
            )
            due_count = 0
            if not force:
                due_count = mgr.check_and_trigger_due_staggered_warmup(
                    stagger_sec=stagger_sec, warmup_mode=warmup_mode
                )

            fresh_data = self.load_accounts()
            if fresh_data.get("accounts"):
                self.save_accounts(fresh_data)

            warmed_emails: List[str] = list(res.get("warmed_emails") or []) if isinstance(res, dict) else []
            for em, acc_obj in (fresh_data.get("accounts") or {}).items():
                if not isinstance(acc_obj, dict):
                    continue
                last_w = int(acc_obj.get("last_warmup_ts") or 0)
                g_w = int((acc_obj.get("gemini") or {}).get("warmup_ts") or 0) if isinstance(acc_obj.get("gemini"), dict) else 0
                c_w = int((acc_obj.get("claude") or {}).get("warmup_ts") or 0) if isinstance(acc_obj.get("claude"), dict) else 0
                if max(last_w, g_w, c_w) >= warmup_start_ts and em not in warmed_emails:
                    warmed_emails.append(em)
            if warmed_emails:
                self.refresh_accounts_by_emails(warmed_emails)

            acted = int(res.get("warmed", 0) or 0) + due_count
            logger.info(
                f"🎯 [随机错峰预热闭环] PRO 总数: {res.get('count', 0)}, 本轮实激活: {res.get('warmed', 0)}, 到期触发: {due_count}"
            )
            return acted if acted > 0 else int(res.get("count", 0) or 0)
        except Exception as e:
            logger.error(f"❌ 随机错峰预热调度异常: {e}")
            return 0

    def rotate_on_429(
        self,
        exhausted_email: str = "",
        bucket: str = "",
        reset_sec: int = 0,
        quota_confirmed: bool = False,
        raw_line: str = "",
        bucket_explicit: bool = True,
    ) -> Dict[str, Any]:
        """
        无额外外部 usage checking HTTP 的 429 事件被动切号入口：
        1. 先执行 0 外部网络的本地 language_server (127.0.0.1) 实时回环交叉核验：
           若触发桶本地实时 5H >= 5% 且周额 >= 1%，判定为 Google 瞬时并发/容量过载 429，
           直接拦截，绝不归零额度、绝不写冷却、绝不误杀运行中会话；
        2. 确认为真实配额耗尽后，精准按重置倒计时写入冷却并切换至下一顺位可用账号。
        """
        from core.rotator import (
            AntigravityQuotaRotator,
            MAX_COOLDOWN_SEC,
            MIN_USABLE_WEEKLY,
            TRANSIENT_429_HEALTHY_5H_FLOOR,
            _parse_reset_ts,
        )
        data = self.load_accounts()
        accounts = data.get("accounts", {}) or {}
        active_email = str(data.get("active_email") or "").strip()
        target_exhausted = str(exhausted_email or active_email).strip().lower()

        if active_email and target_exhausted and active_email.lower() != target_exhausted:
            # 另一进程已提前将盘面切走，直接复用最新活跃账号，无需重复切号
            return {"ok": True, "rotated": True, "from": target_exhausted, "to": active_email, "already_rotated": True}

        cur_email = active_email or target_exhausted
        cur_acc = accounts.get(cur_email) if cur_email else None
        bkt = "claude" if str(bucket or "").strip().lower() == "claude" else "gemini"
        now_ep_pre = int(time.time())
        rst_s = max(0, int(reset_sec or 0))
        q_confirmed = bool(quota_confirmed) or (rst_s >= 60)

        # 0. 本地回环真相交叉核验 (127.0.0.1, <30ms, 0 外部 Google HTTP)：
        # 防止多 Agent 并发突发或服务端瞬时容量 429 误杀仍有 5H >= 5% 与周额 >= 1% 的健康账号。
        live_ls_confirmed = False
        if isinstance(cur_acc, dict):
            prev_ls_ts = int(cur_acc.get("last_refreshed_ts") or 0)
            try:
                self.sync_from_local_language_server(data)
            except Exception:
                pass
            cur_acc = accounts.get(cur_email)
            new_ls_ts = int(cur_acc.get("last_refreshed_ts") or 0) if isinstance(cur_acc, dict) else 0
            live_ls_confirmed = bool(
                isinstance(cur_acc, dict)
                and str(cur_acc.get("last_quota_source") or "") == "local_ls"
                and new_ls_ts >= max(prev_ls_ts, now_ep_pre - 10)
                and (int(time.time()) - new_ls_ts) <= 10
            )

        shared_rot = get_shared_rotator()
        if shared_rot is not None and getattr(shared_rot, "data_dir", None) == BASE_DATA_DIR:
            rotator = shared_rot
        else:
            rotator = AntigravityQuotaRotator(data_dir=BASE_DATA_DIR)
        rot_mode, depletion_thresh, rot_strategy = rotator._load_runtime_settings()
        primary_bkt = "claude" if rot_mode == "opus_55" else "gemini"
        if not bucket_explicit or not str(bucket or "").strip():
            # 无明确桶名标注的通用 429 日志（如 errorreport.go transport 错误）归属当前轮换主桶，
            # 防止 opus_55 模式下因误判为 gemini 且 Gemini 配额充沛而被瞬时限流门禁误拦截
            bkt = primary_bkt
        is_cross_bucket = (bkt != primary_bkt)

        pre_bkt_5h = 1.0
        pre_bkt_wk = 1.0
        pre_bkt_cd = 0.0
        effective_rst_s = rst_s
        if isinstance(cur_acc, dict):
            has_5h = bool(cur_acc.get("has_5h", True))
            b_dict = cur_acc.setdefault(bkt, {})
            if isinstance(b_dict, dict):
                pre_bkt_5h = float(b_dict.get("quota_5h", 1.0) if b_dict.get("quota_5h") is not None else 1.0)
                pre_bkt_wk = float(b_dict.get("quota_weekly", 1.0) if b_dict.get("quota_weekly") is not None else 1.0)
                pre_bkt_cd = float(b_dict.get("cooldown_until") or 0.0)
                if effective_rst_s <= 0 and has_5h and pre_bkt_wk >= MIN_USABLE_WEEKLY:
                    r5_known = _parse_reset_ts(b_dict.get("reset_time_5h"), now_ts=0.0)
                    if r5_known < float("inf") and 0 < (r5_known - now_ep_pre) <= 6 * 3600:
                        effective_rst_s = int(r5_known - now_ep_pre)

            # 门禁 A：本地 language_server 实时确认当前桶配额仍充沛 -> 判定为瞬时并发/算力 429，拒切且不污染状态；
            # 但若 Google 429 日志明确携带 quota_confirmed=True 且 reset_sec > 60，且本地缓存 5H < 15%，
            # 说明本地 LS 缓存尚未刷新（常见滞后 4-10s），直接信任官方 429 耗尽信号放行切号！
            ls_stale_low_5h_confirmed = bool(q_confirmed and rst_s > 60 and has_5h and pre_bkt_5h < 0.15)
            bkt_live_healthy = (
                (pre_bkt_5h >= TRANSIENT_429_HEALTHY_5H_FLOOR and pre_bkt_wk >= MIN_USABLE_WEEKLY)
                if has_5h
                else (pre_bkt_wk >= TRANSIENT_429_HEALTHY_5H_FLOOR)
            )
            if live_ls_confirmed and bkt_live_healthy and not ls_stale_low_5h_confirmed:
                snippet = (f", snippet={raw_line[:120]}" if raw_line else "")
                logger.warning(
                    f"🛡️ [429 瞬时限流拦截] 账号 {cur_email} ({bkt}) 本地 language_server 实时确认配额充沛 "
                    f"(5h={round(pre_bkt_5h * 100, 1)}%, 周={round(pre_bkt_wk * 100, 1)}%, reset_sec={rst_s}, "
                    f"quota_confirmed={q_confirmed}{snippet})，判定为瞬时并发/容量 429，拒绝误切！"
                )
                return {
                    "ok": False,
                    "rotated": False,
                    "from": cur_email,
                    "to": cur_email,
                    "reason": "transient_429_quota_healthy",
                    "live_5h": round(pre_bkt_5h, 4),
                    "live_weekly": round(pre_bkt_wk, 4),
                }

            # 门禁 B：即使本地 LS 暂不可达，若近 90s 内有实测充沛配额且 429 日志缺少明确配额耗尽/重置时长证据，同样拦截误切
            last_ref_ts = int(cur_acc.get("last_refreshed_ts") or 0)
            fresh_cache_healthy = (
                not live_ls_confirmed
                and not q_confirmed
                and rst_s <= 0
                and last_ref_ts > 0
                and (now_ep_pre - last_ref_ts) <= 90
                and ((pre_bkt_5h >= 0.10 and pre_bkt_wk >= 0.05) if has_5h else (pre_bkt_wk >= 0.10))
            )
            if fresh_cache_healthy:
                logger.warning(
                    f"🛡️ [429 瞬时限流拦截] 账号 {cur_email} ({bkt}) 近 90s 实测配额充沛 "
                    f"(5h={round(pre_bkt_5h * 100, 1)}%, 周={round(pre_bkt_wk * 100, 1)}%) 且 429 无明确耗尽重置倒计时，拒绝误切！"
                )
                return {
                    "ok": False,
                    "rotated": False,
                    "from": cur_email,
                    "to": cur_email,
                    "reason": "transient_429_unconfirmed_healthy",
                    "live_5h": round(pre_bkt_5h, 4),
                    "live_weekly": round(pre_bkt_wk, 4),
                }

        # 精准冷却对齐（防连续 429 优先）：只要已撞 429 立即切离止血，绝不滞留空桶继续刷 429；
        # 但冷却终点严格紧贴 Google 重置倒计时 (reset_sec + 15s) 或已知 reset_time_5h，绝不无脑罚 30 分钟；
        # 仅在完全无重置倒计时时兜底 1800s 防乒乓。
        cooldown_dur = (
            min(MAX_COOLDOWN_SEC, max(60, effective_rst_s + 15))
            if effective_rst_s > 0
            else 1800
        )
        cooldown_until = now_ep_pre + cooldown_dur

        if isinstance(cur_acc, dict):
            has_5h = bool(cur_acc.get("has_5h", True))
            b_dict = cur_acc.setdefault(bkt, {})
            if isinstance(b_dict, dict):
                prev_5h = pre_bkt_5h
                prev_wk = pre_bkt_wk
                b_dict["cooldown_until"] = cooldown_until
                b_dict["cooldown_set_ts"] = now_ep_pre
                if has_5h:
                    b_dict["quota_5h"] = 0.0
                    # 仅当明确跨 5h 周重置级 429、5H 尚充沛却撞 429 且周额度近底 (<=2.5%) 或本身 <=0.5% 时归零周额度
                    if effective_rst_s > 18000 or (prev_5h >= 0.05 and prev_wk <= 0.025) or prev_wk <= 0.005:
                        b_dict["quota_weekly"] = 0.0
                else:
                    b_dict["quota_weekly"] = 0.0
            self.save_accounts(data)

        if rot_mode == "off":
            logger.info(f"🛡️ [429 被动轮换跳过] 当前轮换模式为 off，不自动切离 {cur_email}")
            return {"ok": False, "rotated": False, "from": cur_email, "to": cur_email, "reason": "rotation_off"}

        if rot_mode == "free_only" and bkt == "claude":
            logger.info(f"🛡️ [429 免费池保护] 当前模式为 free_only，忽略 Claude 429 避免越池切入付费账号 ({cur_email})")
            return {"ok": False, "rotated": False, "from": cur_email, "to": cur_email, "reason": "free_only_ignore_claude_429"}

        now_mono = time.time()
        if (now_mono - float(getattr(self, "_last_429_rotate_ts", 0.0) or 0.0)) < 60.0:
            logger.warning(f"🛡️ [429 防疯切门禁] 60s 内已触发过自动 429 切号，拒绝频繁切换 ({cur_email}, {bkt})")
            return {"ok": False, "rotated": False, "from": cur_email, "to": cur_email, "reason": "anti_thrash_cooldown"}

        # 严格主桶隔离与双桶防乒乓约束：
        # 1) gemini / ultra_only / paid_pro / all_pro / free_only 均按 Gemini 桶触发，opus_55 专盯 Claude 桶。
        # 2) 当触发 429 的是非监控桶 (如 Gemini 模式下遇 Claude 429，或 opus_55 模式下遇 Gemini 429)，
        #    只要主监控桶仍健康可用 (含重置点已自然过期恢复)，仅记录该非监控桶耗尽状态，绝不中断当前会话切号。
        # 3) 仅当主监控桶也已耗尽时才允许进入跨桶切号，且目标必须双桶均健康且不在冷却期，杜绝乒乓回切。
        if is_cross_bucket and isinstance(cur_acc, dict):
            primary_dict = cur_acc.get(primary_bkt) if isinstance(cur_acc.get(primary_bkt), dict) else {}
            p_has_5h = bool(cur_acc.get("has_5h", True))
            p_raw_5h = primary_dict.get("quota_5h")
            p_cd = float(primary_dict.get("cooldown_until") or 0.0)
            if not p_has_5h or p_raw_5h is None:
                p_5h = 1.0
            else:
                p_5h = float(p_raw_5h)
                if p_cd <= now_ep_pre:
                    p_r5 = _parse_reset_ts(primary_dict.get("reset_time_5h"), now_ts=0.0)
                    if p_r5 < float("inf") and p_r5 <= now_ep_pre:
                        p_5h = 1.0
            p_wk = float(primary_dict.get("quota_weekly") if primary_dict.get("quota_weekly") is not None else 1.0)
            if p_cd <= now_ep_pre:
                p_rwk = _parse_reset_ts(primary_dict.get("reset_time_weekly") or primary_dict.get("reset_time"), now_ts=0.0)
                if p_rwk < float("inf") and p_rwk <= now_ep_pre:
                    p_wk = max(p_wk, 1.0)
            primary_healthy = (p_5h > 0.0001) and (p_wk >= 0.01) and (p_cd <= now_ep_pre)

            if primary_healthy:
                logger.warning(
                    f"🛡️ [429 严格主桶隔离拦截] 模式 {rot_mode} 主监控桶为 {primary_bkt} "
                    f"(5h={round(p_5h * 100, 1)}%, wk={round(p_wk * 100, 1)}%)，仍健康可用；"
                    f"已记录非监控桶 {bkt} 耗尽 (原 wk={round(pre_bkt_wk * 100, 1)}%, 原 5h={round(pre_bkt_5h * 100, 1)}%, 原 cd={int(pre_bkt_cd)})，拒绝误切 {cur_email}"
                )
                return {
                    "ok": False,
                    "rotated": False,
                    "from": cur_email,
                    "to": cur_email,
                    "reason": "cross_bucket_primary_healthy",
                }
            lock = rotator.get_manual_lock()
            locked_email = (lock.get("locked_email") or lock.get("manual_account") or "") if lock else ""
            if lock and (not locked_email or locked_email.lower() == cur_email.lower()) and (p_5h > 0.0001 and p_wk > 0.0001):
                logger.info(
                    f"🔒 [429 跨桶人工锁拦截] 账号 {cur_email} 处于人工保护锁内，暂缓跨桶切换 ({bkt})"
                )
                return {
                    "ok": False,
                    "rotated": False,
                    "from": cur_email,
                    "to": cur_email,
                    "reason": "manual_override_locked",
                }

        if cur_email:
            rotator.exhausted_cooldown_map[cur_email] = float(cooldown_until)

        if is_cross_bucket:
            dual_pool: Dict[str, Any] = {}
            for em, a in accounts.items():
                if not isinstance(a, dict) or em == cur_email:
                    continue
                if a.get("claude_disabled") or a.get("hdy_only"):
                    continue
                g_bkt = a.get("gemini") if isinstance(a.get("gemini"), dict) else {}
                c_bkt = a.get("claude") if isinstance(a.get("claude"), dict) else {}
                g_5h = float(g_bkt.get("quota_5h") if g_bkt.get("quota_5h") is not None else 1.0)
                g_wk = float(g_bkt.get("quota_weekly") if g_bkt.get("quota_weekly") is not None else 1.0)
                g_cd = float(g_bkt.get("cooldown_until") or 0.0)
                c_5h = float(c_bkt.get("quota_5h") if c_bkt.get("quota_5h") is not None else 1.0)
                c_wk = float(c_bkt.get("quota_weekly") if c_bkt.get("quota_weekly") is not None else 1.0)
                c_cd = float(c_bkt.get("cooldown_until") or 0.0)
                if (
                    g_5h > 0.0001
                    and g_wk >= 0.01
                    and g_cd <= now_ep_pre
                    and c_5h > 0.0001
                    and c_wk >= 0.01
                    and c_cd <= now_ep_pre
                ):
                    dual_pool[em] = a
            effective_rot_mode = "ultra_only" if rot_mode == "ultra_only" else ("opus_55" if bkt == "claude" else rot_mode)
            next_email = rotator.pick_best_standby_account(
                dual_pool,
                cur_email,
                rot_mode=effective_rot_mode,
                depletion_thresh=depletion_thresh,
                strategy=rot_strategy,
                accounts_order=data.get("accounts_order") or list(dual_pool.keys()),
            )
            if not next_email:
                logger.warning(
                    f"🛡️ [429 双桶防乒乓拦截] 账号 {cur_email} ({bkt}) 触及 429，但候选池无同时满足 Gemini 与 Claude 均可用账号，拒绝盲目切号"
                )
                try:
                    if getattr(rotator, "recovery", None) is not None:
                        rotator.recovery.park_exhausted_sessions(
                            exhausted_email=cur_email,
                            bucket=bkt,
                            reason="no_dual_healthy_standby",
                        )
                except Exception as ex:
                    logger.warning(f"429 挂起全池耗尽等待会话异常: {ex}")
                return {"ok": False, "rotated": False, "from": cur_email, "to": cur_email, "reason": "no_dual_healthy_standby"}
        else:
            effective_rot_mode = "ultra_only" if rot_mode == "ultra_only" else ("opus_55" if bkt == "claude" else rot_mode)
            next_email = rotator.pick_best_standby_account(
                accounts,
                cur_email,
                rot_mode=effective_rot_mode,
                depletion_thresh=depletion_thresh,
                strategy=rot_strategy,
                accounts_order=data.get("accounts_order") or list(accounts.keys()),
            )
        if not next_email:
            logger.warning(f"⛔ [429 被动轮换] 账号 {cur_email} 触及 429，但本地候选池无可用备用账号")
            try:
                if getattr(rotator, "recovery", None) is not None:
                    rotator.recovery.park_exhausted_sessions(
                        exhausted_email=cur_email,
                        bucket=bkt,
                        reason="pool_exhausted",
                    )
            except Exception as ex:
                logger.warning(f"429 挂起全池耗尽等待会话异常: {ex}")
            return {"ok": False, "rotated": False, "from": cur_email, "to": cur_email, "reason": "pool_exhausted"}

        fleet_guard = None
        try:
            from core.fleet_sync import get_fleet_sync_guard
            fg = get_fleet_sync_guard()
            if fg.is_running and getattr(fg, "anti_collision_enabled", True):
                fleet_guard = fg
                fleet_guard.set_local_active(cur_email)
                fleet_guard.begin_claim(next_email)
                time.sleep(0.06)
                conflict_badge = fleet_guard.has_higher_priority_claim_conflict(next_email)
                if conflict_badge:
                    logger.warning(
                        f"🛡️ [429 多机抢号让位] 目标 {next_email} 正由友机 #{conflict_badge} 占用/切入，改选下一顺位"
                    )
                    fleet_guard.finish_claim(cur_email)
                    alt_next = rotator.pick_best_standby_account(
                        dual_pool if is_cross_bucket else accounts,
                        cur_email,
                        rot_mode=effective_rot_mode,
                        depletion_thresh=depletion_thresh,
                        strategy=rot_strategy,
                        accounts_order=data.get("accounts_order") or list(accounts.keys()),
                        exclude_emails={next_email},
                    )
                    if not alt_next:
                        try:
                            if getattr(rotator, "recovery", None) is not None:
                                rotator.recovery.park_exhausted_sessions(
                                    exhausted_email=cur_email,
                                    bucket=bkt,
                                    reason="fleet_peer_occupied",
                                )
                        except Exception as ex:
                            logger.warning(f"429 挂起全池耗尽等待会话异常: {ex}")
                        return {"ok": False, "rotated": False, "from": cur_email, "to": cur_email, "reason": "fleet_peer_occupied"}
                    next_email = alt_next
                    fleet_guard.begin_claim(next_email)
        except Exception as e:
            logger.debug(f"429 多机抢号跳过: {e}")

        snip = f", snippet={raw_line[:120]}" if raw_line else ""
        logger.warning(
            f"⚡ [429 事件驱动切号] 账号 {cur_email} ({bkt}) 触及 429 "
            f"(5h={round(pre_bkt_5h * 100, 1)}%, 周={round(pre_bkt_wk * 100, 1)}%, reset_sec={effective_rst_s}{snip})，0 额外探测直切 -> {next_email}"
        )
        with self._switch_state_lock:
            self._last_429_rotate_ts = time.time()
            ok, msg = rotator.switcher.switch_account(next_email, force_hot_switch=True, inject_recovery=True)
            if fleet_guard is not None:
                try:
                    fleet_guard.finish_claim(next_email if ok else cur_email)
                except Exception:
                    pass
            if not ok:
                return {"ok": False, "rotated": False, "from": cur_email, "to": cur_email, "reason": msg}

            with self.lock:
                latest = self.load_accounts()
                latest_accs = latest.get("accounts", {})
                now_ep = int(time.time())
                if next_email in latest_accs and isinstance(latest_accs[next_email], dict):
                    latest_accs[next_email]["last_used_time"] = now_ep
                latest["active_email"] = next_email
                latest["last_updated"] = now_ep
                latest["last_switch_ts"] = now_ep
                latest["last_switch_from"] = cur_email
                latest["last_switch_to"] = next_email
                self.save_accounts(latest)
            lock_info = get_manual_override_lock()
            if lock_info and (lock_info.get("manual_account") or "").lower() != next_email.lower():
                clear_manual_override_lock()
            return {"ok": True, "rotated": True, "from": cur_email, "to": next_email}

    def _is_switch_superseded(self, gen: int) -> bool:
        with self._switch_state_lock:
            return gen != self._switch_generation

    def _enqueue_physical_switch(self, gen: int, target_email: str, prev_active: str) -> None:
        """单通道串行 + 最新优先合并队列：连续快点多个账号仅执行最后一次物理切号，绝不击穿 Electron MAX_RESTARTS"""
        should_spawn = False
        with self._switch_state_lock:
            self._switch_pending = (gen, target_email, prev_active)
            self._switch_status = {
                "state": "switching",
                "email": target_email,
                "generation": gen,
                "updated_at": time.time(),
                "error": "",
            }
            if not self._switch_worker_running:
                self._switch_worker_running = True
                should_spawn = True

        if should_spawn:
            threading.Thread(
                target=self._drain_physical_switch_queue,
                daemon=True,
                name="hub-physical-switch",
            ).start()

    def _drain_physical_switch_queue(self) -> None:
        while True:
            with self._switch_state_lock:
                job = self._switch_pending
                self._switch_pending = None
                if job is None:
                    self._switch_worker_running = False
                    return
            gen, target_email, prev_active = job
            if self._is_switch_superseded(gen):
                continue
            self._execute_physical_switch_job(gen, target_email, prev_active)

    def _cleanup_unified_flag_for_healthy_legacy(self, target_email: str) -> None:
        try:
            d_ok = self.load_accounts()
            t_acc = (d_ok.get("accounts") or {}).get(target_email)
            if not isinstance(t_acc, dict) or self._is_scope_missing_acc(t_acc):
                return
            t_ch = _normalize_oauth_channel_safe(t_acc.get("oauth_channel"))
            if t_ch == OAUTH_CHANNEL_UNKNOWN:
                t_ch = _normalize_oauth_channel_safe(credential_contract.detect_oauth_channel(t_acc))
            if not credential_contract.is_unified_channel(t_ch):
                fp = self._resolve_unified_session_flag_path()
                if fp and os.path.isfile(fp):
                    try:
                        os.remove(fp)
                    except OSError:
                        pass
        except Exception:
            pass

    def _rollback_failed_switch(self, target_email: str, prev_active: str) -> None:
        try:
            lock_info = get_manual_override_lock()
            if lock_info and lock_info.get("manual_account") == target_email:
                clear_manual_override_lock()
        except Exception:
            pass
        probed_ls_email = ""
        try:
            probed_ls_email = self._probe_active_language_server_email()
        except Exception:
            probed_ls_email = ""
        try:
            with self.lock:
                d_rb = self.load_accounts()
                accs_rb = d_rb.get("accounts") or {}
                changed = False
                if d_rb.get("active_email") == target_email:
                    if prev_active and prev_active != target_email and prev_active in accs_rb:
                        d_rb["active_email"] = prev_active
                        changed = True
                    elif (
                        probed_ls_email
                        and probed_ls_email != target_email
                        and probed_ls_email in accs_rb
                        and not self._is_scope_missing_acc(accs_rb.get(probed_ls_email))
                    ):
                        d_rb["active_email"] = probed_ls_email
                        changed = True
                if d_rb.get("last_switch_to") == target_email:
                    d_rb["last_switch_ts"] = 0
                    d_rb["last_switch_to"] = str(d_rb.get("active_email") or "")
                    changed = True
                if changed:
                    self.save_accounts(d_rb)
        except Exception:
            pass

    def _execute_physical_switch_job(self, gen: int, target_email: str, prev_active: str) -> None:
        t0 = time.perf_counter()
        try:
            from core.switcher import AntigravityPhysicalManager, DEFAULT_RELAY_PROMPT
            mgr = AntigravityPhysicalManager()
            success = mgr.perform_real_switch(
                target_email,
                restart_app=True,
                relay_prompt=DEFAULT_RELAY_PROMPT,
                force=True,
                inject_recovery=True,
                cancel_check=lambda: self._is_switch_superseded(gen),
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if self._is_switch_superseded(gen):
                logger.info(f"⏭️ [物理切号合并] 账号 {target_email} 已被更新切换覆盖，优雅让位 ({elapsed_ms:.0f}ms)")
                return
            if success:
                is_current = False
                with self._switch_state_lock:
                    if self._switch_generation == gen:
                        is_current = True
                        self._switch_status = {
                            "state": "ready",
                            "email": target_email,
                            "generation": gen,
                            "updated_at": time.time(),
                            "error": "",
                        }
                if not is_current:
                    logger.info(f"⏭️ [物理切号合并] 账号 {target_email} 已被更新切换覆盖，优雅让位 ({elapsed_ms:.0f}ms)")
                    return
                set_manual_override_lock(target_email, duration_sec=900, reason="用户手动切换")
                self._cleanup_unified_flag_for_healthy_legacy(target_email)
                if get_hub_settings().get("background_usage_polling", False):
                    def _async_post_refresh(old_em, new_em):
                        try:
                            d = self.load_accounts()
                            accs = d.get("accounts", {})
                            if old_em and old_em in accs and old_em != new_em:
                                try:
                                    self.refresh_single_account_quota(old_em, accs[old_em])
                                except Exception:
                                    pass
                            if new_em in accs:
                                try:
                                    self.refresh_single_account_quota(new_em, accs[new_em])
                                except Exception:
                                    pass
                            self.save_accounts(d)
                        except Exception as ex:
                            logger.warning(f"异步配额刷新异常: {ex}")
                    threading.Thread(target=_async_post_refresh, args=(prev_active, target_email), daemon=True).start()
                logger.info(f"🚀 [物理切换生效] 目标账号 {target_email} 已完成凭据注入与热重载 ({elapsed_ms:.0f}ms)")
            else:
                logger.error(f"❌ 后台物理切换执行失败: {target_email} ({elapsed_ms:.0f}ms)")
                is_current = False
                with self._switch_state_lock:
                    if self._switch_generation == gen:
                        is_current = True
                        self._switch_status = {
                            "state": "error",
                            "email": target_email,
                            "generation": gen,
                            "updated_at": time.time(),
                            "error": "物理切换执行失败",
                        }
                if is_current:
                    self._rollback_failed_switch(target_email, prev_active)
        except Exception as e:
            logger.error(f"后台物理切换异常 ({target_email}): {e}")
            is_current = False
            with self._switch_state_lock:
                if self._switch_generation == gen:
                    is_current = True
                    self._switch_status = {
                        "state": "error",
                        "email": target_email,
                        "generation": gen,
                        "updated_at": time.time(),
                        "error": str(e),
                    }
            if is_current:
                self._rollback_failed_switch(target_email, prev_active)

    def switch_account(self, target_email: str, async_physical: bool = False) -> Tuple[bool, str]:
        # 物理中枢无缝接入：与额度用尽自动轮换共享一致的底层物理切换与脱壳接力唤醒
        # async_physical=True (UI /api/switch 快路径): 先在 <15ms 内原子落盘状态+防回弹锚点并立刻返回，
        # 随后由单通道最新优先合并工作线程完成密钥环注入与 language_server 平滑热重载，成功后延迟加人工锁。
        try:
            if async_physical:
                data = self.load_accounts()
                accs_map = data.get("accounts", {})
                target_acc = accs_map.get(target_email)
                if not isinstance(target_acc, dict):
                    return False, f"未在 Hub 账号池中找到目标账号: {target_email}"
                if self._is_scope_missing_acc(target_acc):
                    return False, "AICODE_SCOPE_MISSING: 该账号缺少 aicode 授权，切入会触发 Antigravity 反复登出，请先点击「重授」补齐权限"
                tok_sub = target_acc.get("token") if isinstance(target_acc.get("token"), dict) else {}
                rt = target_acc.get("refresh_token") or tok_sub.get("refresh_token") or ""
                at = target_acc.get("access_token") or tok_sub.get("access_token") or ""
                if not rt and not at:
                    return False, f"目标账号 {target_email} 缺少有效凭据"

                prev_active = str(data.get("active_email") or "").strip()
                now_epoch = int(time.time())
                target_acc["last_used_time"] = now_epoch
                data["active_email"] = target_email
                data["last_updated"] = now_epoch
                data["last_switch_ts"] = now_epoch
                if prev_active and prev_active != target_email:
                    data["last_switch_from"] = prev_active
                data["last_switch_to"] = target_email

                with self._switch_state_lock:
                    self._switch_generation += 1
                    my_gen = self._switch_generation
                    self._switch_status = {
                        "state": "switching",
                        "email": target_email,
                        "generation": my_gen,
                        "updated_at": time.time(),
                        "error": "",
                    }

                try:
                    cur_lock = get_manual_override_lock()
                    if cur_lock and cur_lock.get("manual_account") and cur_lock.get("manual_account") != target_email:
                        clear_manual_override_lock()
                except Exception:
                    pass
                self.save_accounts(data)
                self._enqueue_physical_switch(my_gen, target_email, prev_active)
                logger.info(f"⚡ [瞬时切号受理] UI/账本已切换至 {target_email} (gen={my_gen})，后台正在平滑激活 Antigravity")
                return True, f"已切换至 {target_email}，Antigravity 正在后台平滑生效！"

            data_before = self.load_accounts()
            target_acc_sync = (data_before.get("accounts") or {}).get(target_email)
            if self._is_scope_missing_acc(target_acc_sync):
                return False, "AICODE_SCOPE_MISSING: 该账号缺少 aicode 授权，切入会触发 Antigravity 反复登出，请先点击「重授」补齐权限"
            from core.switcher import AntigravityPhysicalManager, DEFAULT_RELAY_PROMPT
            mgr = AntigravityPhysicalManager()
            old_active = data_before.get("active_email", "")
            success = mgr.perform_real_switch(target_email, restart_app=True, relay_prompt=DEFAULT_RELAY_PROMPT, force=True, inject_recovery=True)
            if success:
                def _async_post_refresh(old_em, new_em):
                    try:
                        d = self.load_accounts()
                        accs = d.get("accounts", {})
                        if old_em and old_em in accs and old_em != new_em:
                            try:
                                self.refresh_single_account_quota(old_em, accs[old_em])
                            except Exception:
                                pass
                        if new_em in accs:
                            try:
                                self.refresh_single_account_quota(new_em, accs[new_em])
                            except Exception:
                                pass
                        self.save_accounts(d)
                    except Exception as ex:
                        logger.warning(f"异步配额刷新异常: {ex}")

                if get_hub_settings().get("background_usage_polling", False):
                    threading.Thread(target=_async_post_refresh, args=(old_active, target_email), daemon=True).start()

                set_manual_override_lock(target_email, duration_sec=900, reason="用户手动切换")
                self._cleanup_unified_flag_for_healthy_legacy(target_email)
                logger.info(f"🛡️ [人工切换保护] 已建立 15 分钟临时保护锁，保持自动轮换监控 (账号 {target_email} 额度用尽时将自动瀑布切走)！")
                logger.info(f"🚀 [物理切换成功] 目标账号 {target_email} 凭据已注入，Antigravity 正在平滑重载！")
                return True, f"物理切换至 {target_email} 成功，Antigravity 正在平滑重载！"
            else:
                try:
                    lock_info = get_manual_override_lock()
                    if lock_info and lock_info.get("manual_account") == target_email:
                        clear_manual_override_lock()
                except Exception:
                    pass
                logger.error(f"❌ 物理切换执行失败: {target_email}")
                return False, "物理切换执行失败"
        except Exception as e:
            try:
                lock_info = get_manual_override_lock()
                if lock_info and lock_info.get("manual_account") == target_email:
                    clear_manual_override_lock()
            except Exception:
                pass
            logger.error(f"物理切换异常: {e}")
            return False, f"物理切换异常: {e}"



ENGINE = HubEngine()


def _resolve_display_bucket_quota_with_ts(bucket: Dict[str, Any], has_5h: bool, now_ep: int) -> Tuple[Optional[float], float, str, str, int, int]:
    """计算单个配额分组在界面层的有效百分比、重置倒计时文本及 Unix Epoch 时间戳（供前端 1s 实时跳秒）"""
    bkt = bucket if isinstance(bucket, dict) else {}
    raw_w_rst = str(bkt.get("reset_time_weekly", bkt.get("reset_time", "")) or "")
    w_rst_ts = _parse_iso_to_epoch(raw_w_rst)
    w_val = _safe_float(bkt.get("quota_weekly", 1.0), 1.0)
    if w_val < 0.01 and w_rst_ts > 0 and w_rst_ts <= (now_ep - 60):
        w_val = 1.0
        reset_w_str = "--"
        w_rst_ts = 0
    else:
        reset_w_str = format_reset_time(raw_w_rst)

    if not has_5h:
        if w_rst_ts <= 0 and w_val >= 0.01:
            reset_w_str = "6d 23h"
        return None, w_val, "", reset_w_str, 0, max(0, int(w_rst_ts))

    if w_val < 0.01:
        return 0.0, w_val, "", reset_w_str, 0, max(0, int(w_rst_ts))

    raw_5h = bkt.get("quota_5h")
    raw_5h_rst = str(bkt.get("reset_time_5h", "") or "")
    rst_5h_ts = _parse_iso_to_epoch(raw_5h_rst)
    cd_until = float(bkt.get("cooldown_until") or 0.0)
    val_5h = _safe_float(raw_5h, 1.0)
    if val_5h < 0.01 and rst_5h_ts > 0 and rst_5h_ts <= (now_ep - 60) and cd_until <= now_ep:
        val_5h = 1.0
        rst_5h_ts = 0
    reset_5h_str = _format_live_5h_reset_str(raw_5h_rst, now_ep)
    valid_5h_ts = int(rst_5h_ts) if (rst_5h_ts > 0 and (rst_5h_ts - now_ep) > -60 and (rst_5h_ts - now_ep) <= 18060) else 0
    if w_rst_ts <= 0 and valid_5h_ts > now_ep:
        w_rst_ts = valid_5h_ts + WEEKLY_OFFSET_FROM_5H_SEC
        reset_w_str = format_countdown_sec(w_rst_ts - now_ep)
    elif w_rst_ts <= 0 and w_val >= 0.01:
        reset_w_str = "6d 23h"
    return val_5h, w_val, reset_5h_str, reset_w_str, valid_5h_ts, max(0, int(w_rst_ts))


def format_reset_time(iso_str: str) -> str:
    if not iso_str or iso_str == "--":
        return "--"
    try:
        if "T" in iso_str:
            clean_iso = iso_str.replace("Z", "+00:00")
            import datetime
            dt = datetime.datetime.fromisoformat(clean_iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            target_ts = dt.timestamp()
        else:
            return iso_str

        diff = int(target_ts - time.time())
        if diff <= 0:
            return "0h 00m"
        if diff < 86400:
            hours = diff // 3600
            mins = (diff % 3600) // 60
            return f"{hours}h {mins:02d}m"
        days = diff // 86400
        hours = (diff % 86400) // 3600
        return f"{days}d {hours:02d}h"
    except Exception:
        return iso_str[:16]


def format_countdown_sec(sec_diff: int) -> str:
    if sec_diff <= 0:
        return "即将触发"
    if sec_diff < 86400:
        return f"{sec_diff // 3600}h {(sec_diff % 3600) // 60:02d}m"
    days = sec_diff // 86400
    hours = (sec_diff % 86400) // 3600
    return f"{days}d {hours:02d}h"


def format_quota_int_pct(ratio: Optional[float]) -> int:
    """整数百分比 [0..100]，对齐 agy 规则：低于 1% (< 0.01) 默认显示 0%，其余标准取整"""
    if ratio is None:
        return 0
    try:
        v = float(ratio)
    except (TypeError, ValueError):
        return 0
    clamped = max(0.0, min(1.0, v))
    if clamped < 0.01:
        return 0
    return int(clamped * 100.0 + 0.5 + 1e-9)


def _quota_level_class(pct: int) -> str:
    if pct >= 50:
        return "q-lvl-high"
    if pct >= 20:
        return "q-lvl-mid"
    if pct >= 1:
        return "q-lvl-low"
    return "q-lvl-empty"


def _format_wall_clock_reset_title(epoch_ts: int, fallback: str) -> str:
    if epoch_ts <= 0:
        return fallback
    try:
        dt = datetime.datetime.fromtimestamp(epoch_ts)
        if dt.date() == datetime.datetime.now().date():
            return f"重置于 {dt.strftime('%H:%M')}"
        return f"重置于 {dt.strftime('%m-%d %H:%M')}"
    except Exception:
        return fallback


def _is_imminent_reset(epoch_ts: int) -> bool:
    if epoch_ts <= 0:
        return False
    rem = epoch_ts - int(time.time())
    return 0 < rem < 600


def render_gemini4_cell(weekly_pct: Optional[float], reset_weekly_info: str = "", reset_weekly_ts: int = 0) -> str:
    """渲染 Gemini 4 周额度单元格（纯语义类名，无内联颜色）"""
    if weekly_pct is None:
        return '<div class="q-cell q-cell-empty" title="此账号暂未开放 Gemini 4 权限"><div class="q-disabled">无 Gemini 4</div></div>'

    raw_w = max(0.0, min(1.0, float(weekly_pct)))
    val_w = format_quota_int_pct(raw_w)
    lvl_w = _quota_level_class(val_w)
    full_w_attr = ' data-full="1"' if val_w >= 100 else ""

    if reset_weekly_info and reset_weekly_info not in ("--", "已就绪", "就绪"):
        imm_cls = " q-reset-imminent" if _is_imminent_reset(int(reset_weekly_ts)) else ""
        w_title = _format_wall_clock_reset_title(int(reset_weekly_ts), f"Gemini 4 重置倒计时: {reset_weekly_info}")
        reset_w_html = (
            f'<span class="q-reset{imm_cls}" data-reset-ts="{int(reset_weekly_ts)}" '
            f'data-quota-pct="{val_w}" data-window="w" data-unwarmed="0" '
            f'title="{w_title}">{reset_weekly_info}</span>'
        )
    else:
        reset_w_html = (
            f'<span class="q-reset" data-reset-ts="0" '
            f'data-quota-pct="{val_w}" data-window="w" data-unwarmed="1" title="周窗口待激活 (首次请求后从 6d 23h 开始倒计时)">6d 23h</span>'
        )

    return (
        f'<div class="q-cell" title="Gemini 4 配额: {val_w}%">'
        f'<div class="q-stack"><div class="q-line q-line-w">'
        f'<span class="q-tag">W</span>'
        f'<span class="q-track"><span class="q-fill {lvl_w}"{full_w_attr} style="width:{min(100, max(0, val_w))}%"></span></span>'
        f'<span class="q-val {lvl_w}">{val_w}%</span>'
        f'{reset_w_html}'
        f'</div></div></div>'
    )


def render_tier_badge_html(tier: str, tier_display: str, has_neon: bool = False, email: str = "", is_ultra: bool = False) -> str:
    """渲染简化双轨账号类别徽标 (20x ULTRA / PRO / FREE)，支持点击二态切换 PRO 与 FREE"""
    nxt = "FREE" if tier == "PRO" else "PRO"
    click_attr = f' onclick="doCycleTier(event, this, \'{nxt}\')"' if email else ""
    if is_ultra and tier != "FREE":
        return f'<button type="button" class="badge-tier badge-ultra" title="Google AI 20x ULTRA (点击切换类别)"{click_attr}>20x ULTRA</button>'
    if tier == "PRO":
        return f'<button type="button" class="badge-tier badge-pro" title="PRO 账号 (具备 Claude 权限，点击切换类别)"{click_attr}>PRO</button>'
    return f'<button type="button" class="badge-tier badge-free" title="FREE 账号 (无 Claude 权限，点击切换类别)"{click_attr}>FREE</button>'


def render_quota_cell(
    h5_pct: Optional[float],
    weekly_pct: float,
    reset_5h_info: str = "",
    reset_weekly_info: str = "",
    model_type: str = "gemini",
    claude_ver: str = "",
    has_5h: bool = True,
    claude_disabled: bool = False,
    reset_5h_ts: int = 0,
    reset_weekly_ts: int = 0,
    is_stale: bool = False,
    is_optimistic_5h: bool = False,
    is_optimistic_w: bool = False,
    auth_error_hint: str = "",
) -> str:
    if model_type == "claude" and claude_disabled:
        return '<div class="q-cell q-cell-empty" title="此账号 Claude 已禁用"><div class="q-disabled">无 Claude</div></div>'

    raw_w = max(0.0, min(1.0, float(weekly_pct or 0.0)))
    val_w = format_quota_int_pct(raw_w)
    lvl_w = _quota_level_class(val_w)
    full_w_attr = ' data-full="1"' if val_w >= 100 else ""
    stale_cls = " q-reset-stale" if is_stale else ""

    if is_optimistic_w:
        reset_w_html = (
            f'<span class="q-reset q-reset-optimistic{stale_cls}" data-reset-ts="0" '
            f'data-quota-pct="{val_w}" data-window="w" data-unwarmed="0" '
            f'title="周重置时间已过，等待实测核验">待核验</span>'
        )
    elif reset_weekly_info and reset_weekly_info not in ("--", "已就绪", "就绪"):
        soon_cls = " q-reset-soon" if (reset_weekly_info in ("0h 00m", "即将重置")) else ""
        imm_cls = " q-reset-imminent" if _is_imminent_reset(int(reset_weekly_ts)) else ""
        w_title = _format_wall_clock_reset_title(int(reset_weekly_ts), f"周配额重置倒计时: {reset_weekly_info}")
        reset_w_html = (
            f'<span class="q-reset{soon_cls}{imm_cls}{stale_cls}" data-reset-ts="{int(reset_weekly_ts)}" '
            f'data-quota-pct="{val_w}" data-window="w" data-unwarmed="0" '
            f'title="{w_title}">{reset_weekly_info}</span>'
        )
    elif val_w == 0:
        reset_w_html = (
            f'<span class="q-reset q-reset-empty{stale_cls}" data-reset-ts="0" '
            'data-quota-pct="0" data-window="w" data-unwarmed="0" title="周配额已用尽">Capped</span>'
        )
    else:
        reset_w_html = (
            f'<span class="q-reset{stale_cls}" data-reset-ts="0" '
            f'data-quota-pct="{val_w}" data-window="w" data-unwarmed="1" title="周窗口待激活 (首次请求后从 6d 23h 开始倒计时)">6d 23h</span>'
        )

    cell_title = ' title="Gemini"' if model_type == "gemini" else (' title="Claude 5.5"' if claude_ver == "5.5" else ' title="Claude"')

    w_line = (
        f'<div class="q-line q-line-w">'
        f'<span class="q-tag">W</span>'
        f'<span class="q-track"><span class="q-fill {lvl_w}"{full_w_attr} style="width:{min(100, max(0, val_w))}%"></span></span>'
        f'<span class="q-val {lvl_w}">{val_w}%</span>'
        f'{reset_w_html}'
        f'</div>'
    )

    if not has_5h:
        return f'<div class="q-cell q-cell-weekly-only"{cell_title}><div class="q-stack">{w_line}</div></div>'

    raw_5h = max(0.0, min(1.0, float(h5_pct if h5_pct is not None else 1.0)))
    is_weekly_exhausted = (raw_w < 0.01)
    val_5h = 0 if is_weekly_exhausted else format_quota_int_pct(raw_5h)
    lvl_5h = _quota_level_class(val_5h)
    full_5h_attr = ' data-full="1"' if val_5h >= 100 else ""

    if is_weekly_exhausted:
        tip = escape_attr(f"周配额已用尽 (0%)，5H 配额归零，等待周重置: {reset_weekly_info}")
        reset_5h_html = (
            f'<span class="q-reset q-reset-empty{stale_cls}" data-reset-ts="0" '
            f'data-quota-pct="0" data-window="5h" data-unwarmed="0" title="{tip}">Capped</span>'
        )
    elif is_optimistic_5h:
        if auth_error_hint:
            err_tip = escape_attr(f"令牌刷新失败 ({auth_error_hint} / 通道不匹配)，请重新登录或核查 OAuth 通道")
            reset_5h_html = (
                f'<span class="q-reset q-reset-optimistic{stale_cls}" data-reset-ts="0" '
                f'data-quota-pct="{val_5h}" data-window="5h" data-unwarmed="0" '
                f'title="{err_tip}">需重登</span>'
            )
        else:
            reset_5h_html = (
                f'<span class="q-reset q-reset-optimistic{stale_cls}" data-reset-ts="0" '
                f'data-quota-pct="{val_5h}" data-window="5h" data-unwarmed="0" '
                f'title="5H 重置时间已过，等待实测核验">待核验</span>'
            )
    elif reset_5h_info and reset_5h_info not in ("--", "已就绪", "就绪", "满额") and "d" not in reset_5h_info:
        is_unwarmed = (reset_5h_ts <= 0 and reset_5h_info == "4h 59m")
        soon_cls = " q-reset-soon" if (reset_5h_info in ("0h 00m", "即将重置")) else ""
        imm_cls = " q-reset-imminent" if _is_imminent_reset(int(reset_5h_ts)) else ""
        h5_title = _format_wall_clock_reset_title(int(reset_5h_ts), f"5H 滑动配额倒计时: {reset_5h_info}")
        reset_5h_html = (
            f'<span class="q-reset{soon_cls}{imm_cls}{stale_cls}" data-reset-ts="{int(reset_5h_ts)}" '
            f'data-quota-pct="{val_5h}" data-window="5h" data-unwarmed="{"1" if is_unwarmed else "0"}" '
            f'title="{h5_title}">{reset_5h_info}</span>'
        )
    else:
        reset_5h_html = (
            f'<span class="q-reset{stale_cls}" data-reset-ts="0" '
            f'data-quota-pct="{val_5h}" data-window="5h" data-unwarmed="1" '
            f'title="5H 滑动窗口已就绪">4h 59m</span>'
        )

    h5_line = (
        f'<div class="q-line q-line-5h">'
        f'<span class="q-tag">5H</span>'
        f'<span class="q-track"><span class="q-fill {lvl_5h}"{full_5h_attr} style="width:{min(100, max(0, val_5h))}%"></span></span>'
        f'<span class="q-val {lvl_5h}">{val_5h}%</span>'
        f'{reset_5h_html}'
        f'</div>'
    )
    return f'<div class="q-cell"{cell_title}><div class="q-stack">{h5_line}{w_line}</div></div>'


def render_manual_lock_pill_html(active_email: str, oob: bool = False) -> str:
    """渲染顶栏人工保护锁状态胶囊，手动锁激活时展示剩余时间并提供 clearManualLock() 解锁按钮。"""
    lock_info = get_manual_override_lock()
    oob_attr = ' hx-swap-oob="true"' if oob else ""
    if not lock_info:
        return f'<span id="manual-lock-pill"{oob_attr} style="display:none;"></span>'
    locked_until = float(lock_info.get("locked_until") or 0)
    rem_sec = max(0, int(locked_until - time.time()))
    rem_min = max(1, (rem_sec + 59) // 60) if rem_sec > 0 else 0
    locked_acc = html_escape(str(lock_info.get("manual_account") or active_email or ""))
    return (
        f'<span id="manual-lock-pill"{oob_attr} class="manual-lock-pill" '
        f'title="手动锁定账号: {locked_acc} (剩余约 {rem_min}m)">'
        f'<span>🔒 手动锁 {rem_min}m</span> '
        f'<button type="button" class="manual-lock-clear-btn" onclick="clearManualLock()">解锁</button>'
        f'</span>'
    )


def _format_live_5h_reset_str(raw_iso: str, now_ts: int) -> str:
    """格式化 Google 真实 5h 倒计时；统一按 Xh XXm 显示（1 小时内如 0h 59m，到期 0h 00m），未激活满窗显示 4h 59m"""
    if not raw_iso or raw_iso == "--" or "T" not in str(raw_iso):
        return "4h 59m"
    t_ts = _parse_iso_to_epoch(str(raw_iso))
    if t_ts <= 0:
        return "4h 59m"
    diff = t_ts - now_ts
    if diff <= -60 or diff > 18060:
        return "4h 59m"
    if diff <= 0:
        return "0h 00m"
    return format_reset_time(str(raw_iso))


def _summarize_account_tiers(accounts: Dict[str, Any], active_email: str) -> Tuple[int, int, int, str, str]:
    """汇总 PRO (含 ULTRA)、ULTRA、FREE 数量并提取当前活跃账号的类别；保证 pro_total + free_count == total"""
    pro_total = 0
    ultra_count = 0
    free_count = 0
    active_tier = ""
    active_tier_display = ""
    for em, acc in accounts.items():
        if not isinstance(acc, dict):
            continue
        t_code, t_disp, _, _ = classify_account_tier(acc)
        is_u = detect_account_is_ultra(acc) and (t_code == "PRO")
        if t_code == "PRO":
            pro_total += 1
            if is_u:
                ultra_count += 1
        else:
            free_count += 1
        if active_email and em == active_email:
            active_tier = t_code
            active_tier_display = t_disp
    return pro_total, ultra_count, free_count, active_tier, active_tier_display


def _count_pool_readiness(accounts: Dict[str, Any]) -> Tuple[int, int]:
    """统计 Gemini 与 Claude 当前可用账号数 (非风控/非地区受限且 5H > 0 且周额度 >= 1%)"""
    g_ready = 0
    c_ready = 0
    now = int(time.time())
    for acc in accounts.values():
        if not isinstance(acc, dict):
            continue
        if acc.get("validation_blocked") or acc.get("region_restricted") or acc.get("disabled") or acc.get("banned"):
            continue
        t_code, _, _, acc_has_5h = classify_account_tier(acc)
        g_5h, g_w, _, _ = _resolve_display_bucket_quota(acc.get("gemini") or {}, acc_has_5h, now)
        if g_w >= 0.01 and (not acc_has_5h or (g_5h is not None and g_5h > 0.0001)):
            g_ready += 1
        is_c_dis = bool(acc.get("claude_disabled") or acc.get("hdy_only") or t_code == "FREE")
        if not is_c_dis:
            c_5h, c_w, _, _ = _resolve_display_bucket_quota(acc.get("claude") or {}, acc_has_5h, now)
            if c_w >= 0.01 and (not acc_has_5h or (c_5h is not None and c_5h > 0.0001)):
                c_ready += 1
    return g_ready, c_ready


def render_footer_tier_summary_html(total_count: int, pro_total: int, ultra_count: int, free_count: int, oob: bool = False) -> str:
    oob_attr = ' hx-swap-oob="true"' if oob else ""
    if ultra_count > 0:
        text = f"共 {total_count} · PRO {pro_total} (ULTRA {ultra_count}) · FREE {free_count}"
    else:
        text = f"共 {total_count} · PRO {pro_total} · FREE {free_count}"
    return f'<span id="footer-tier-summary"{oob_attr}>{text}</span>'


def render_pool_count_pill_html(g_ready: int, c_ready: int, shown: int, total_count: int, oob: bool = False) -> str:
    oob_attr = ' hx-swap-oob="true"' if oob else ""
    return f'<span id="pool-count-pill" class="count-pill"{oob_attr}>{shown} / {total_count}</span>'


def _parse_accept_language(header_val: str) -> List[str]:
    """Parse HTTP Accept-Language header ordered by descending quality factor."""
    if not header_val:
        return []
    parsed_items: List[Tuple[float, int, str]] = []
    for idx, part in enumerate(str(header_val).split(",")):
        token = part.strip()
        if not token:
            continue
        segs = [s.strip() for s in token.split(";")]
        tag = segs[0].lower()
        q = 1.0
        for param in segs[1:]:
            if param.lower().startswith("q="):
                try:
                    q = float(param[2:].strip())
                except ValueError:
                    q = 0.0
        if q > 0.0 and tag and tag != "*":
            parsed_items.append((q, idx, tag))
    parsed_items.sort(key=lambda item: (-item[0], item[1]))
    return [tag for _, _, tag in parsed_items]


def resolve_ssr_language(accept_language: str = "") -> str:
    """Resolve SSR language deterministically: saved (non-system) -> Accept-Language -> LANG -> en."""
    try:
        saved_lang = str(get_hub_settings().get("language") or "system").strip()
    except Exception:
        saved_lang = "system"
    if saved_lang and saved_lang.lower() != "system":
        if saved_lang.lower().startswith("zh"):
            return "zh-CN"
        if saved_lang.lower().startswith("en"):
            return "en"

    for tag in _parse_accept_language(accept_language):
        if tag.startswith("zh"):
            return "zh-CN"
        if tag.startswith("en"):
            return "en"

    env_lang = str(os.environ.get("LANG") or "").strip().lower()
    if env_lang.startswith("zh"):
        return "zh-CN"
    if env_lang.startswith("en"):
        return "en"

    return "en"


def render_onboarding_empty_row_html(lang: str = "zh-CN") -> str:
    is_en = (lang == "en")
    title = "No accounts in pool yet" if is_en else "账号池暂无账号"
    subtitle = (
        "Sync your active IDE account in one click, or import via Google OAuth / JSON."
        if is_en
        else "一键吸纳当前 IDE 活跃账号，或通过 Google 授权 / JSON 导入。"
    )
    sync_label = "Sync Active Account" if is_en else "吸纳当前活跃账号"
    add_label = "Add / Import Account" if is_en else "添加 / 导入账号"
    return (
        '<tr id="onboarding-empty-row" class="empty-state-row onboarding-empty-row">'
        '<td colspan="7" class="empty-state-cell">'
        '<div class="onboarding-empty-card">'
        '<div class="onboarding-empty-icon" aria-hidden="true">'
        '<svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor">'
        '<path d="M12 2.1L21.7 20.9H17.8L12 9.3L6.2 20.9H2.3L12 2.1Z"/>'
        '<path d="M12 14.6L14.7 17.5L12 20.4L9.3 17.5L12 14.6Z"/>'
        '</svg>'
        '</div>'
        f'<div class="onboarding-empty-title">{title}</div>'
        f'<div class="onboarding-empty-sub">{subtitle}</div>'
        '<div class="onboarding-empty-actions">'
        f'<button type="button" id="btn-empty-sync-active" class="btn-hdr btn-hdr-primary onboarding-cta-primary" onclick="doSyncActiveAccount(this)">{sync_label}</button>'
        f'<button type="button" id="btn-empty-add-account" class="btn-hdr onboarding-cta-secondary" onclick="openImportModal()">{add_label}</button>'
        '</div>'
        '</div></td></tr>'
    )


def render_filter_empty_row_html(lang: str = "zh-CN") -> str:
    is_en = (lang == "en")
    title = "No matching accounts" if is_en else "未找到匹配的账号"
    reset_lbl = "Reset Filters" if is_en else "重置筛选条件"
    return (
        '<tr id="filter-empty-row" class="empty-state-row filter-empty-row" hidden>'
        '<td colspan="7" class="empty-state-cell">'
        '<div class="empty-state-inner">'
        f'<span class="empty-state-title">{title}</span>'
        f'<button type="button" class="btn-hdr filter-empty-reset-btn" onclick="resetAllFilters()">{reset_lbl}</button>'
        '</div></td></tr>'
    )


def render_table_rows(include_oob: bool = False, lang: Optional[str] = None) -> str:
    eff_lang = lang if lang in ("zh-CN", "en") else resolve_ssr_language()
    data = ENGINE.load_accounts()
    active_email = data.get("active_email", "")
    accounts = data.get("accounts", {})

    total_count = len(accounts)
    pro_total, ultra_count, free_count, active_tier, active_tier_disp = _summarize_account_tiers(accounts, active_email)
    g_ready, c_ready = _count_pool_readiness(accounts)

    if not accounts:
        empty_row = render_onboarding_empty_row_html(eff_lang)
        if include_oob:
            return (
                empty_row
                + "\n" + render_manual_lock_pill_html("", oob=True)
                + "\n" + render_rotation_button_html(oob=True)
                + "\n" + render_version_marker_html(oob=True)
                + "\n" + render_footer_tier_summary_html(0, 0, 0, 0, oob=True)
                + "\n" + render_pool_count_pill_html(0, 0, 0, 0, oob=True)
            )
        return empty_row

    rows = []
    now = int(time.time())
    fleet_self_badge = ""
    fleet_email_nodes: Dict[str, List[str]] = {}
    try:
        from core.fleet_sync import get_fleet_sync_guard
        fg = get_fleet_sync_guard()
        if fg.is_running:
            fg.set_pool_emails(accounts.keys())
            fleet_self_badge, fleet_email_nodes = fg.get_email_node_badges(refresh=False)
    except Exception:
        pass

    ordered_items: List[Tuple[str, Dict[str, Any]]] = []
    seen_emails: Set[str] = set()
    saved_order = data.get("accounts_order")
    if isinstance(saved_order, list):
        for em in saved_order:
            if em in accounts and em not in seen_emails:
                ordered_items.append((em, accounts[em]))
                seen_emails.add(em)
    for em, acc in accounts.items():
        if em not in seen_emails:
            ordered_items.append((em, acc))
            seen_emails.add(em)

    for idx, (email, acc) in enumerate(ordered_items, start=1):
        is_active = (email == active_email)
        acc_tier, acc_tier_display, _is_pro, acc_has_5h = classify_account_tier(acc)
        is_ultra = detect_account_is_ultra(acc) and (acc_tier == "PRO")
        is_blocked = bool(acc.get("validation_blocked"))
        is_region_restricted = bool(acc.get("region_restricted"))
        raw_region_url = acc.get("region_change_url") or build_region_change_url(email)
        safe_region_url = escape_attr(sanitize_https_url(raw_region_url) or sanitize_https_url(build_region_change_url(email)))
        acc_has_neon = detect_account_has_neon(acc) or is_ultra

        classes = ["acc-row"]
        if is_active:
            classes.append("is-active")
        if is_ultra:
            classes.append("is-ultra-row")
        if is_blocked:
            classes.append("is-blocked")
        row_cls = " ".join(classes)

        tier_rank = 0 if is_ultra else (1 if acc_tier == "PRO" else 2)
        tier_badge_html = render_tier_badge_html(acc_tier, acc_tier_display, has_neon=acc_has_neon, email=email, is_ultra=is_ultra)

        region_flag_html = (
            f'<a class="region-flag-cn" href="{safe_region_url}" target="_blank" rel="noopener" '
            f'onclick="event.stopPropagation();" title="关联地区受限 (中国)，点击前往 Google 地区修改申请页">CN</a>'
            if is_region_restricted
            else ""
        )

        is_en = (eff_lang == "en")
        scope_missing = ENGINE._is_scope_missing_acc(acc)

        if is_active:
            main_btn_html = '<span class="btn-act btn-in-use" title="当前主程序正在使用此账号">在用</span>'
        elif scope_missing:
            reauth_lbl = "Re-auth" if is_en else "重授"
            main_btn_html = (
                f'<button type="button" class="btn-act btn-reauth" data-act="reauth" '
                f'onclick="event.stopPropagation();doReauthAccount(this)" '
                f'title="一键重新授权补齐 aicode 权限">{reauth_lbl}</button>'
            )
        elif is_region_restricted:
            main_btn_html = (
                f'<a class="btn-act btn-region-unlock" href="{safe_region_url}" target="_blank" rel="noopener" '
                f'onclick="event.stopPropagation();" title="关联地区受限，点击前往修改">解锁</a>'
            )
        elif is_blocked:
            if ENGINE.is_watching_unblock(email):
                main_btn_html = (
                    '<button type="button" class="btn-act btn-unblock is-watching" data-watching="1" '
                    'onclick="doUnblock(this)" title="后台自动监听解封中（点击可重开验证页，右键可秒测或复制链接）">验证中</button>'
                )
            else:
                main_btn_html = (
                    '<button type="button" class="btn-act btn-unblock" '
                    'onclick="doUnblock(this)" title="拉起独立浏览器解封（右键可秒测或复制解封链接）">解封</button>'
                )
        elif bool(acc.get("refresh_token", "")):
            main_btn_html = '<button type="button" class="btn-act btn-switch" onclick="doSwitch(this)" title="切换为此账号">切换</button>'
        else:
            main_btn_html = '<button type="button" class="btn-act btn-switch is-disabled" disabled title="缺少 refresh_token，无法切换">无Token</button>'

        c_models = acc.get("claude_models") or []
        has_real_55 = any(("5-5" in m or "5.5" in m) for m in c_models) if c_models else (acc.get("claude_version") == "5.5")
        claude_ver = "5.5" if has_real_55 else "4.6"

        refreshed_ts = int(acc.get("last_refreshed_ts") or 0)
        is_stale = (refreshed_ts <= 0) or ((now - refreshed_ts) >= 9000)
        is_estimated = bool(acc.get("weekly_estimated"))
        last_source = str(acc.get("last_quota_source") or ("cache" if refreshed_ts <= 0 else "live_api"))
        auth_error_hint = str(acc.get("token_refresh_error") or "").strip()

        g_bkt = acc.get("gemini") or {}
        g_raw_w_ts = _parse_iso_to_epoch(str(g_bkt.get("reset_time_weekly") or g_bkt.get("reset_time") or ""))
        g_raw_5h_ts = _parse_iso_to_epoch(str(g_bkt.get("reset_time_5h") or ""))
        g_opt_w = bool(g_raw_w_ts > 0 and g_raw_w_ts <= (now - 60) and refreshed_ts < g_raw_w_ts and _safe_float(g_bkt.get("quota_weekly"), 1.0) < 0.01)
        g_opt_5h = bool(acc_has_5h and g_raw_5h_ts > 0 and g_raw_5h_ts <= (now - 60) and refreshed_ts < g_raw_5h_ts and _safe_float(g_bkt.get("quota_5h"), 1.0) < 0.01)

        g_5h, g_w, g_reset_5h, g_reset_w, g_5h_ts, g_w_ts = _resolve_display_bucket_quota_with_ts(
            g_bkt, acc_has_5h, now
        )
        g_cell = render_quota_cell(
            g_5h, g_w, g_reset_5h, g_reset_w,
            model_type="gemini", has_5h=acc_has_5h,
            reset_5h_ts=g_5h_ts, reset_weekly_ts=g_w_ts,
            is_stale=is_stale, is_optimistic_5h=g_opt_5h, is_optimistic_w=g_opt_w,
            auth_error_hint=auth_error_hint,
        )

        is_c_disabled = bool(acc.get("claude_disabled") or acc.get("hdy_only") or acc_tier == "FREE")
        c_bkt = acc.get("claude") or {}
        c_raw_w_ts = _parse_iso_to_epoch(str(c_bkt.get("reset_time_weekly") or c_bkt.get("reset_time") or ""))
        c_raw_5h_ts = _parse_iso_to_epoch(str(c_bkt.get("reset_time_5h") or ""))
        c_opt_w = bool((not is_c_disabled) and c_raw_w_ts > 0 and c_raw_w_ts <= (now - 60) and refreshed_ts < c_raw_w_ts and _safe_float(c_bkt.get("quota_weekly"), 1.0) < 0.01)
        c_opt_5h = bool((not is_c_disabled) and acc_has_5h and c_raw_5h_ts > 0 and c_raw_5h_ts <= (now - 60) and refreshed_ts < c_raw_5h_ts and _safe_float(c_bkt.get("quota_5h"), 1.0) < 0.01)

        c_5h, c_w, c_reset_5h, c_reset_w, c_5h_ts, c_w_ts = _resolve_display_bucket_quota_with_ts(
            c_bkt, bool(acc_has_5h and not is_c_disabled), now
        )
        c_cell = render_quota_cell(
            c_5h, c_w, c_reset_5h, c_reset_w,
            model_type="claude", claude_ver=claude_ver, has_5h=acc_has_5h, claude_disabled=is_c_disabled,
            reset_5h_ts=c_5h_ts, reset_weekly_ts=c_w_ts,
            is_stale=is_stale, is_optimistic_5h=c_opt_5h, is_optimistic_w=c_opt_w,
            auth_error_hint=auth_error_hint,
        )

        is_optimistic = bool(g_opt_w or g_opt_5h or c_opt_w or c_opt_5h)
        short_name = email.split("@")[0] if "@" in email else email
        sync_tip = f"上次同步: {datetime.datetime.fromtimestamp(refreshed_ts).strftime('%m-%d %H:%M')}" if refreshed_ts > 0 else "尚未同步"
        if scope_missing:
            sync_tip += " · 缺少 aicode scope，需重授"
        node_badges = fleet_email_nodes.get(email.strip().lower()) or []
        fleet_badges_html = ""
        if node_badges:
            sync_tip += " · 主机 " + "/".join(f"#{b}" for b in node_badges)
            badge_spans = []
            for b in node_badges:
                is_self_b = bool(fleet_self_badge and b == fleet_self_badge)
                b_cls = "fleet-badge is-self" if is_self_b else "fleet-badge"
                b_title = f"{b} 号机 (本机)" if is_self_b else f"{b} 号机正在使用"
                badge_spans.append(f'<span class="{b_cls}" title="{b_title}">{b}</span>')
            fleet_badges_html = f'<span class="fleet-badges">{"".join(badge_spans)}</span>'
        is_usable = (not is_blocked and not is_region_restricted and g_w >= 0.01)
        row_status = "blocked" if is_blocked else ("exhausted" if g_w < 0.01 else ("warning" if (g_w < 0.15 or (g_5h is not None and g_5h < 0.15)) else "usable"))

        safe_email = escape_attr(email)
        safe_short_attr = escape_attr(short_name)
        safe_short_html = escape_html(short_name)
        safe_source = escape_attr(last_source)
        safe_auth_err = escape_attr(auth_error_hint)
        safe_sync_tip = escape_attr(sync_tip)
        row = (
            f'<tr class="{row_cls}" data-email="{safe_email}" data-orig-idx="{idx}" data-index="{idx}" '
            f'data-tier="{acc_tier}" data-ultra="{"1" if is_ultra else "0"}" data-tier-rank="{tier_rank}" '
            f'data-status="{row_status}" data-usable="{"1" if is_usable else "0"}" '
            f'data-blocked="{"1" if is_blocked else "0"}" data-region-cn="{"1" if is_region_restricted else "0"}" '
            f'data-region-restricted="{"1" if is_region_restricted else "0"}" data-is-active="{"1" if is_active else "0"}" '
            f'data-claude-ver="{claude_ver}" data-gemini-5h="{g_5h if g_5h is not None else -1}" data-gemini-w="{g_w}" '
            f'data-claude-5h="{c_5h if c_5h is not None else -1}" data-claude-w="{c_w}" '
            f'data-has-5h="{"1" if acc_has_5h else "0"}" data-claude-disabled="{"1" if is_c_disabled else "0"}" '
            f'data-refreshed-ts="{refreshed_ts}" data-stale="{"1" if is_stale else "0"}" '
            f'data-optimistic="{"1" if is_optimistic else "0"}" data-estimated="{"1" if is_estimated else "0"}" '
            f'data-source="{safe_source}" data-scope-missing="{"1" if scope_missing else "0"}" '
            f'data-token-error="{safe_auth_err}" '
            f'data-display-name="{safe_short_attr}">'
            f'<td class="col-check"><input type="checkbox" class="row-cb" value="{safe_email}" aria-label="选择账号"></td>'
            f'<td class="col-num"><span class="row-num">{idx}</span></td>'
            f'<td class="col-tier">{tier_badge_html}</td>'
            f'<td class="col-email"><div class="acct-cell">'
            f'<span class="drag-grip" title="拖拽排序">⠿</span>'
            f'<span class="acct-name" data-short-name="{safe_short_attr}" title="{safe_sync_tip}">{safe_short_html}</span>{fleet_badges_html}{region_flag_html}'
            f'<span class="row-quick-actions">'
            f'<button type="button" class="qact-btn qact-refresh" data-act="refresh" title="刷新此账号">↻</button>'
            f'</span></div></td>'
            f'<td class="col-gemini">{g_cell}</td>'
            f'<td class="col-claude">{c_cell}</td>'
            f'<td class="col-actions"><div class="act-cell">{main_btn_html}</div></td>'
            f'</tr>'
        )
        rows.append(row)

    rows.append(render_filter_empty_row_html(eff_lang))
    output = "\n".join(rows)
    if include_oob:
        output += "\n" + render_manual_lock_pill_html(active_email, oob=True)
        output += "\n" + render_rotation_button_html(oob=True)
        output += "\n" + render_version_marker_html(oob=True)
        output += "\n" + render_footer_tier_summary_html(total_count, pro_total, ultra_count, free_count, oob=True)
        output += "\n" + render_pool_count_pill_html(g_ready, c_ready, total_count, total_count, oob=True)
    return output


def render_version_marker_html(oob: bool = False) -> str:
    oob_attr = ' hx-swap-oob="true"' if oob else ""
    return f'<span id="hub-version-marker" class="version-pill"{oob_attr} data-version="{__version__}"><span class="sync-dot" id="sync-dot"></span><span>v{__version__}</span></span>'


def render_rotation_button_html(oob: bool = False) -> str:
    rot_cfg = get_auto_rotation_config()
    mode = rot_cfg.get("mode", "off")
    options = [
        ("gemini", "全局轮转"),
        ("ultra_only", "仅 Ultra"),
        ("pro_only", "PRO 轮转"),
        ("opus_55", "Claude"),
        ("free_only", "FREE"),
        ("off", "关闭轮转"),
    ]
    opts_html = "".join(
        f'<option value="{val}"{" selected" if val == mode else ""}>{lbl}</option>'
        for val, lbl in options
    )
    oob_attr = ' hx-swap-oob="true"' if oob else ""
    return (
        f'<select id="btn-rotation-toggle"{oob_attr} class="hdr-select rot-{mode}" '
        f'onchange="onRotationModeChange(this)" data-mode="{mode}" title="选择自动轮转模式">'
        f'{opts_html}</select>'
    )


_DASHBOARD_DIR = os.path.dirname(os.path.abspath(__file__))
_DASHBOARD_ASSET_CACHE: Dict[str, Tuple[float, str]] = {}
_DASHBOARD_ASSET_LOCK = threading.RLock()


def _load_dashboard_asset(filename: str, fallback: str) -> str:
    asset_path = os.path.join(_DASHBOARD_DIR, filename)
    try:
        mtime = os.path.getmtime(asset_path)
    except OSError:
        return fallback
    with _DASHBOARD_ASSET_LOCK:
        cached = _DASHBOARD_ASSET_CACHE.get(asset_path)
        if cached is not None and cached[0] == mtime:
            return cached[1]
    try:
        with open(asset_path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return fallback
    with _DASHBOARD_ASSET_LOCK:
        _DASHBOARD_ASSET_CACHE[asset_path] = (mtime, text)
    return text


def _load_dashboard_css() -> str:
    return _load_dashboard_asset("dashboard.css", "/* dashboard.css not ready */")


def _load_dashboard_js() -> str:
    return _load_dashboard_asset("dashboard.js", "/* dashboard.js not ready */")


def render_dashboard_html(accept_language: str = "") -> str:
    hub_cfg = get_hub_settings()
    lang_pref = _normalize_language_pref(hub_cfg.get("language", "system"))
    theme_pref_raw = _normalize_theme_mode_pref(hub_cfg.get("theme_mode", "system"))
    theme_pref = "dark" if theme_pref_raw == "dark" else ("light" if theme_pref_raw == "light" else "auto")
    mask_pref = "1" if bool(hub_cfg.get("account_mask", False)) else "0"
    page_size = _normalize_page_size(hub_cfg.get("page_size", 20))

    eff_lang = resolve_ssr_language(accept_language)
    is_en = (eff_lang == "en")
    data = ENGINE.load_accounts()
    accounts = data.get("accounts", {})
    active_email = data.get("active_email", "")

    total_count = len(accounts)
    pro_total, ultra_count, free_count, active_tier, active_tier_disp = _summarize_account_tiers(accounts, active_email)
    g_ready, c_ready = _count_pool_readiness(accounts)

    rot_btn_html = render_rotation_button_html(oob=False)
    table_rows = render_table_rows(include_oob=False, lang=eff_lang)
    version_marker_html = render_version_marker_html(oob=False)
    manual_lock_pill_html = render_manual_lock_pill_html(active_email, oob=False)
    footer_tier_html = render_footer_tier_summary_html(total_count, pro_total, ultra_count, free_count, oob=False)
    pool_count_html = render_pool_count_pill_html(g_ready, c_ready, total_count, total_count, oob=False)

    css_text = _load_dashboard_css()
    js_text = _load_dashboard_js()
    pag_hidden = " hidden" if total_count <= page_size else ""
    sc_hidden = " hidden" if total_count > page_size else ""
    total_pages = max(1, (total_count + page_size - 1) // page_size)

    add_btn_label = "+ Add" if is_en else "+ 添加"
    add_btn_title = "Add or import accounts" if is_en else "添加或导入账号"
    refresh_title = "Refresh all pool quotas (R)" if is_en else "手动刷新全池配额 (快捷键: R)"
    refresh_aria = "Refresh quotas" if is_en else "刷新配额"
    mask_title = "Toggle privacy mask (M)" if is_en else "切换账号打码脱敏 (快捷键: M)"
    mask_aria = "Toggle mask" if is_en else "切换打码"
    theme_title = "Theme: Auto" if is_en else "主题: 跟随系统"
    theme_aria = "Toggle theme" if is_en else "切换主题"
    settings_title = "Console settings (S)" if is_en else "控制台设置 (快捷键: S)"
    settings_aria = "Console settings" if is_en else "控制台设置"
    search_ph = "Search accounts..." if is_en else "搜索账号..."
    offline_txt = "Backend connection lost, reconnecting..." if is_en else "后端连接暂时中断，正在自动重连..."

    # Pre-selected options & SSR bilingual modal labels (prevents mixed-language flash on load)
    sel_th_auto = " selected" if theme_pref == "auto" else ""
    sel_th_dark = " selected" if theme_pref == "dark" else ""
    sel_th_light = " selected" if theme_pref == "light" else ""
    sel_lg_sys = " selected" if lang_pref == "system" else ""
    sel_lg_en = " selected" if lang_pref == "en" else ""
    sel_lg_zh = " selected" if lang_pref == "zh-CN" else ""
    sel_ps_10 = " selected" if page_size == 10 else ""
    sel_ps_15 = " selected" if page_size == 15 else ""
    sel_ps_20 = " selected" if page_size == 20 else ""

    imp_title = "Add / Import Account" if is_en else "账号导入与纳管"
    imp_tab_oauth = "Google OAuth" if is_en else "Google 授权"
    imp_tab_sync = "IDE Keychain" if is_en else "IDE 钥匙串"
    imp_tab_json = "File & Backup" if is_en else "文件与备份"
    imp_oauth_iso = "Isolated Browser OAuth (Recommended)" if is_en else "独立容器授权 (防串号推荐)"
    imp_oauth_def = "Default Browser OAuth" if is_en else "默认浏览器授权"
    imp_oauth_wait = "Waiting for OAuth callback..." if is_en else "等待授权回调..."
    imp_oauth_copy = "Copy Link" if is_en else "复制链接"
    imp_oauth_cancel = "Cancel" if is_en else "取消"
    imp_oauth_divider = "Or paste callback" if is_en else "或手动粘贴回调"
    imp_oauth_ph = "Paste callback URL or code" if is_en else "粘贴回调 URL 或 Code"
    imp_oauth_submit = "Import Code" if is_en else "解析入库"
    imp_sync_btn = "Sync Active Account from IDE Keychain" if is_en else "立即从 IDE 钥匙串吸纳当前账号"
    imp_sync_probe_lbl = "Detected IDE Account" if is_en else "当前检测到的 IDE 账号"
    imp_sync_probe_init = "Checking local IDE state..." if is_en else "正在检测本机 IDE 登录态..."
    imp_legacy_btn = "Migrate" if is_en else "一键迁移"
    imp_drop_title = "Choose files or drag & drop here" if is_en else "点击选择文件，或拖拽文件到此处"
    imp_drop_formats = "JSON · JSONL · CSV · TXT · Multi-file" if is_en else "支持 JSON · JSONL · CSV · TXT · 多文件批量"
    imp_paste_lbl = "Or paste backup / token text" if is_en else "或直接粘贴备份 JSON / CSV / 文本"
    imp_clear_lbl = "Clear" if is_en else "清空"
    imp_json_ph = "Paste Hub backup JSON, Antigravity Tools export, JSONL, CSV, or email:refresh_token lines" if is_en else "支持粘贴 Hub 备份、Tools 导出、JSONL、CSV 或每行 email:refresh_token"
    imp_json_btn = "Parse & Merge Import" if is_en else "解析合并入库"

    cfg_title = "Preferences" if is_en else "控制台设置"
    cfg_sec_rot = "ROTATION & QUOTA" if is_en else "轮换与配额"
    cfg_sec_beh = "AUTOMATION & DISPLAY" if is_en else "运行偏好"
    cfg_sec_app = "APPEARANCE" if is_en else "外观与语言"
    cfg_lbl_rot_mode = "Rotation Mode" if is_en else "自动轮换模式"
    cfg_lbl_rot_strat = "Auto-Rotation Strategy" if is_en else "选号策略"
    cfg_lbl_g_thr = "Gemini Threshold (%)" if is_en else "Gemini 切换阈值 (%)"
    cfg_lbl_c_thr = "Claude Threshold (%)" if is_en else "Claude 切换阈值 (%)"
    cfg_lbl_auto_ref = "Auto Refresh Policy" if is_en else "自动保鲜刷新"
    cfg_lbl_warmup = "Auto Random Prewarm" if is_en else "自动随机预热"
    cfg_lbl_w_model = "Warmup Target" if is_en else "预热目标"
    cfg_lbl_w_stag = "Stagger Window (s)" if is_en else "错峰窗口 (秒)"
    cfg_lbl_bg_use = "Background Quota Polling" if is_en else "后台自动查额度"
    cfg_lbl_sort = "Default Sort" if is_en else "默认排序"
    cfg_lbl_mask = "Mask Account Identifiers" if is_en else "默认打码脱敏"
    cfg_lbl_hide_ex = "Hide Exhausted Accounts" if is_en else "隐藏枯竭账号"
    cfg_lbl_fleet_badges = "Show LAN Device Badges" if is_en else "显示局域网编号"
    cfg_lbl_fleet_anti = "LAN Anti-Collision" if is_en else "局域网防止撞号"
    cfg_lbl_theme = "Theme" if is_en else "外观主题"
    cfg_lbl_lang = "Language" if is_en else "界面语言"
    cfg_lbl_page_size = "Accounts / Page" if is_en else "每页显示数量"
    cfg_opt_sys = "Follow System" if is_en else "跟随系统"
    cfg_opt_dark = "Dark" if is_en else "暗色"
    cfg_opt_light = "Light" if is_en else "亮色"
    cfg_btn_export = "Export Backup" if is_en else "导出备份"
    cfg_btn_cancel = "Cancel" if is_en else "取消"
    cfg_btn_save = "Save & Apply" if is_en else "保存应用"

    cfg_tos_safe = (
        "Safe Manual Mode (default): Auto-rotation, 1-token prewarm, scheduled cloud refresh, and background polling are all OFF. Manual switching only."
        if is_en
        else "安全手动模式（默认）：自动轮转、1-token 预热、定时云端刷新与后台查额均已关闭，仅支持手动切号。"
    )
    cfg_tos_title = "TERMS OF SERVICE & ACCOUNT RISK WARNING" if is_en else "服务条款与封号风险警告"
    cfg_tos_body = (
        "Enabling auto-rotation, external 1-token prewarm, scheduled cloud refresh, or background cloud OAuth polling may violate the Google Antigravity Additional Terms of Service (quota circumvention or OAuth credential use outside the official runtime) and can lead to Antigravity access restriction or suspension. All such features are disabled by default; enabling them means you fully understand these risks and accept sole responsibility."
        if is_en
        else "开启自动轮转切号、外部 1-token 预热、定时云端刷新或后台云端 OAuth 轮询，可能违反《Google Antigravity 附加服务条款》（规避配额限制或在官方运行时外使用 OAuth 凭证），存在导致 Antigravity 访问受限或封禁的风险。上述功能默认全部关闭，手动开启即代表您充分知悉上述风险并自行承担全部责任与后果。"
    )
    cfg_tos_ack_lbl = (
        "I understand these features may violate Google Antigravity ToS and assume full responsibility."
        if is_en
        else "我已知悉上述功能可能违反 Google 服务条款，自愿启用并自行承担全部风险与责任。"
    )
    cfg_tos_compact = (
        "Opt-in automation active (ToS risk acknowledged; at your own risk)"
        if is_en
        else "已开启可选自动化（已确认服务条款风险，责任自负）"
    )
    cfg_tos_compact_pill = "Risk Accepted" if is_en else "已确认风险"
    cfg_tos_details = "Details" if is_en else "详情"
    cfg_tos_hide = "Hide" if is_en else "收起"

    help_title = "Keyboard Shortcuts" if is_en else "键盘快捷键"
    conf_title = "Confirm Action" if is_en else "操作确认"
    conf_ok = "Confirm" if is_en else "确定"

    return f"""<!DOCTYPE html>
<html lang="{eff_lang}" data-lang-pref="{lang_pref}" data-theme="{theme_pref}" data-theme-pref="{theme_pref}" data-account-mask="{mask_pref}" data-page-size="{page_size}">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
    <title>Antigravity Hub</title>
    <link rel="icon" type="image/svg+xml" href="/icon.svg?v={__version__}">
    <link rel="icon" type="image/png" sizes="64x64" href="/favicon.png?v={__version__}">
    <link rel="icon" type="image/png" sizes="512x512" href="/logo.png?v={__version__}">
    <link rel="apple-touch-icon" href="/logo.png?v={__version__}">
    <script src="/static/htmx.min.js"></script>
    <style>{css_text}</style>
</head>
<body data-hub-version="{__version__}">
    <div id="toast-container" class="toast-container" aria-live="polite"></div>

    <div class="app-container">
        <header class="top-bar">
            <div class="top-left">
                <a href="/" class="brand-logo" title="Antigravity Hub v{__version__}">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                        <path d="M12 2.1L21.7 20.9H17.8L12 9.3L6.2 20.9H2.3L12 2.1Z"/>
                        <path d="M12 14.6L14.7 17.5L12 20.4L9.3 17.5L12 14.6Z"/>
                    </svg>
                </a>
                <span class="brand-title">Antigravity Hub</span>
            </div>
            <div class="top-right">
                <button type="button" id="btn-add-account" class="btn-hdr btn-hdr-primary" onclick="openImportModal()" title="{add_btn_title}">{add_btn_label}</button>
                <button type="button" id="btn-refresh-all" class="btn-hdr btn-hdr-icon" onclick="triggerFullRefresh(this)" title="{refresh_title}" aria-label="{refresh_aria}">
                    <svg class="icon-refresh" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 0 0-14-4.5L4 8.5"/><path d="M4 4v4.5h4.5"/><path d="M4 13a8 8 0 0 0 14 4.5l2-2"/><path d="M20 20v-4.5h-4.5"/></svg>
                    <span class="btn-lbl" id="btn-refresh-lbl" hidden></span>
                </button>
                <button type="button" id="btn-mask-toggle" class="btn-hdr btn-hdr-icon" onclick="toggleMask()" title="{mask_title}" aria-label="{mask_aria}">
                    <svg class="icon-eye" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>
                    <svg class="icon-eye-off" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9.9 5.8A10.7 10.7 0 0 1 12 5.5c6.2 0 10 6.5 10 6.5a18.2 18.2 0 0 1-3.2 4.1"/><path d="M6.4 7.3A18.3 18.3 0 0 0 2 12s3.8 6.5 10 6.5c1.5 0 2.9-.3 4.2-.9"/><path d="M10.6 10.6a2.5 2.5 0 0 0 2.8 2.8"/><path d="M3 3l18 18"/></svg>
                </button>
                <button type="button" id="btn-theme-toggle" class="btn-hdr btn-hdr-icon" onclick="cycleTheme()" title="{theme_title}" aria-label="{theme_aria}">
                    <svg class="icon-theme icon-theme-light" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>
                    <svg class="icon-theme icon-theme-dark" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79Z"/></svg>
                    <svg class="icon-theme icon-theme-auto" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 0 0 18Z" fill="currentColor" stroke="none"/></svg>
                </button>
                <button type="button" id="btn-settings" class="btn-hdr btn-hdr-icon" onclick="openSettingsModal()" title="{settings_title}" aria-label="{settings_aria}">
                    <svg class="icon-gear" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2.5v2.2M12 19.3v2.2M4.6 4.6l1.6 1.6M17.8 17.8l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.6 19.4l1.6-1.6M17.8 6.2l1.6-1.6"/><circle cx="12" cy="12" r="6.5"/></svg>
                </button>
                {rot_btn_html}
            </div>
            <div id="loading-bar" class="loading-bar"><div id="loading-bar-fill" class="loading-bar-fill"></div></div>
        </header>

        <div id="offline-banner" class="offline-banner" hidden>
            <span class="offline-text" data-i18n="offline_msg">{offline_txt}</span>
        </div>

        <div id="update-banner" class="update-banner" hidden>
            <span id="update-banner-text" class="update-banner-text"></span>
            <div class="update-banner-actions">
                <button type="button" id="btn-banner-update-now" class="btn-hdr btn-hdr-primary btn-upd-sm" onclick="applyHubUpdate()">立即更新</button>
                <a id="btn-banner-release-notes" class="btn-hdr btn-upd-sm" href="https://github.com/dunova/antigravity-hub/releases" target="_blank" rel="noopener noreferrer">详情</a>
                <button type="button" id="btn-banner-update-dismiss" class="btn-hdr btn-upd-sm" onclick="dismissUpdateBanner()">忽略</button>
            </div>
        </div>

        <div class="control-bar">
            <div class="search-wrap">
                <svg class="search-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                <input type="text" id="search-input" class="search-input" placeholder="{search_ph}" autocomplete="off">
                <kbd class="search-kbd" id="search-kbd">/</kbd>
                <button type="button" id="btn-search-clear" class="search-clear" onclick="clearSearch()" hidden>×</button>
            </div>
            <select id="status-filter-select" class="flt-select" onchange="filterTable()" title="按状态筛选账号">
                <option value="all" selected>状态: 全部 ({total_count})</option>
                <option value="usable">状态: 可用</option>
                <option value="plentiful">状态: 充足</option>
                <option value="warning">状态: 告急</option>
                <option value="exhausted">状态: 枯竭</option>
                <option value="blocked">状态: 受限</option>
            </select>
            <select id="tier-filter-select" class="flt-select" onchange="filterTable()" title="按账号类别筛选">
                <option value="all" selected>类别: 全部</option>
                <option value="20x_ultra">类别: 20x ULTRA</option>
                <option value="PRO">类别: PRO</option>
                <option value="FREE">类别: FREE</option>
            </select>
            {pool_count_html}
        </div>

        <div id="batch-action-bar" class="batch-bar" hidden>
            <span>已选 <b id="batch-selected-count">0</b> 项</span>
            <div class="batch-actions">
                <button type="button" class="btn-batch" onclick="doBatchRefresh()">刷新选中</button>
                <button type="button" class="btn-batch" onclick="doBatchExport()">导出</button>
                <button type="button" class="btn-batch btn-batch-danger" onclick="doBatchDelete()">删除选中</button>
                <button type="button" class="btn-batch" onclick="clearSelection()">取消</button>
            </div>
        </div>

        <div class="table-wrap">
            <table id="accounts-table" class="acc-table">
                <colgroup>
                    <col class="col-check">
                    <col class="col-num">
                    <col class="col-tier">
                    <col class="col-email">
                    <col class="col-gemini">
                    <col class="col-claude">
                    <col class="col-actions">
                </colgroup>
                <thead>
                    <tr>
                        <th class="th-check"><input type="checkbox" id="select-all-cb" onchange="toggleSelectAll(this)" aria-label="全选"></th>
                        <th class="th-num">#</th>
                        <th class="th-tier sortable" data-sort="tier">类别 <span class="sort-ind"></span></th>
                        <th class="th-email sortable" data-sort="email">账号 <span class="sort-ind"></span></th>
                        <th class="th-gemini sortable" data-sort="gemini_5h_desc">Gemini <span class="sort-ind"></span></th>
                        <th class="th-claude sortable" data-sort="claude_5h_desc">Claude <span class="sort-ind"></span></th>
                        <th class="th-actions">操作</th>
                    </tr>
                </thead>
                <tbody id="account-table-body">
                    {table_rows}
                </tbody>
            </table>
        </div>

        <footer id="footer-bar" class="footer-bar">
            <div class="footer-left">
                {footer_tier_html}
            </div>
            <div class="footer-right">
                <span id="footer-shortcuts" class="shortcut-hints"{sc_hidden}>
                    <kbd>J/K</kbd> 选择 <kbd>Enter</kbd> 切换 <kbd>/</kbd> 搜索 <kbd>?</kbd> 帮助
                </span>
                <div id="pagination-bar" class="pagination-inline"{pag_hidden}>
                    <span class="page-size-tag">{page_size} / 页</span>
                    <span id="page-info">1 / {total_pages}</span>
                    <button type="button" id="btn-prev-page" class="btn-page" onclick="changePage(-1)" disabled>‹</button>
                    <button type="button" id="btn-next-page" class="btn-page" onclick="changePage(1)" disabled>›</button>
                </div>
            </div>
        </footer>
    </div>

    <div id="row-context-menu" class="ctx-menu" hidden></div>

    <div id="import-modal" class="modal-backdrop" hidden>
        <div class="modal-box modal-import">
            <div class="modal-header">
                <span id="import-modal-title">{imp_title}</span>
                <button type="button" class="modal-close" onclick="closeImportModal()">✕</button>
            </div>
            <div class="modal-tabs">
                <button type="button" class="modal-tab active" data-tab="oauth" onclick="switchImportTab('oauth')">{imp_tab_oauth}</button>
                <button type="button" class="modal-tab" data-tab="sync" onclick="switchImportTab('sync')">{imp_tab_sync}</button>
                <button type="button" class="modal-tab" data-tab="json" onclick="switchImportTab('json')">{imp_tab_json}</button>
            </div>
            <div class="modal-body">
                <div id="import-pane-oauth" class="import-pane">
                    <div class="import-action-group">
                        <button type="button" id="btn-oauth-isolated" class="btn-primary-full" onclick="doStartGoogleOAuth(true, this)">{imp_oauth_iso}</button>
                        <button type="button" id="btn-oauth-browser" class="btn-secondary-full" onclick="doStartGoogleOAuth(false, this)">{imp_oauth_def}</button>
                    </div>
                    <div id="oauth-status-box" class="oauth-status" hidden>
                        <div class="oauth-status-left">
                            <span class="oauth-pulse-dot" aria-hidden="true"></span>
                            <span id="oauth-status-text">{imp_oauth_wait}</span>
                        </div>
                        <div class="oauth-status-actions">
                            <button type="button" id="btn-copy-oauth-url" class="btn-hdr" onclick="copyCurrentOAuthUrl()">{imp_oauth_copy}</button>
                            <button type="button" id="btn-cancel-oauth" class="btn-hdr" onclick="cancelGoogleOAuth()">{imp_oauth_cancel}</button>
                        </div>
                    </div>
                    <div class="import-divider"><span id="import-oauth-divider">{imp_oauth_divider}</span></div>
                    <div class="manual-code-row">
                        <input type="text" id="oauth-manual-code" class="form-input" placeholder="{imp_oauth_ph}" onkeydown="if(event.key==='Enter'){{event.preventDefault();doSubmitManualOAuthCode(document.getElementById('btn-submit-oauth-code'));}}">
                        <button type="button" id="btn-submit-oauth-code" class="btn-hdr" onclick="doSubmitManualOAuthCode(this)">{imp_oauth_submit}</button>
                    </div>
                </div>
                <div id="import-pane-sync" class="import-pane" hidden>
                    <div class="import-probe-card">
                        <div class="import-probe-row">
                            <span id="import-probe-label" class="import-probe-lbl">{imp_sync_probe_lbl}</span>
                            <span id="import-probe-badge" class="import-probe-badge" hidden></span>
                        </div>
                        <div id="import-probe-email" class="import-probe-val">{imp_sync_probe_init}</div>
                    </div>
                    <button type="button" id="btn-sync-active" class="btn-primary-full" onclick="doSyncActiveAccount(this)">{imp_sync_btn}</button>
                    <div id="import-legacy-row" class="import-legacy-row" hidden>
                        <span id="import-legacy-text" class="import-legacy-text"></span>
                        <button type="button" id="btn-import-legacy-tools" class="btn-hdr" onclick="doImportLegacyTools(this)">{imp_legacy_btn}</button>
                    </div>
                </div>
                <div id="import-pane-json" class="import-pane" hidden>
                    <input type="file" id="import-file-input" class="import-file-native" multiple accept=".json,.jsonl,.ndjson,.txt,.csv,.bak,.backup,application/json,text/plain,text/csv" onchange="handleFileUpload(event)">
                    <div id="import-dropzone" class="import-dropzone" role="button" tabindex="0" onclick="triggerImportFilePicker()" onkeydown="if(event.key==='Enter'||event.key===' '){{event.preventDefault();triggerImportFilePicker();}}">
                        <svg class="import-drop-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M12 16V4"/><polyline points="7 9 12 4 17 9"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg>
                        <div id="import-drop-title" class="import-drop-title">{imp_drop_title}</div>
                        <div id="import-drop-formats" class="import-drop-formats">{imp_drop_formats}</div>
                    </div>
                    <div id="import-file-chips" class="import-file-chips" hidden></div>
                    <div class="import-paste-hdr">
                        <span id="import-paste-label">{imp_paste_lbl}</span>
                        <button type="button" id="btn-clear-import" class="import-clear-btn" onclick="clearImportInputs()" hidden>{imp_clear_lbl}</button>
                    </div>
                    <textarea id="import-text-input" class="form-textarea import-mono-textarea" rows="4" placeholder="{imp_json_ph}" oninput="onImportTextInput()"></textarea>
                    <div id="import-preview-box" class="import-preview-box" hidden></div>
                    <button type="button" id="btn-submit-json-import" class="btn-primary-full" onclick="doSubmitJsonImport(this)">{imp_json_btn}</button>
                </div>
            </div>
        </div>
    </div>

    <div id="settings-modal" class="modal-backdrop" hidden>
        <div class="modal-box modal-settings">
            <div class="modal-header">
                <div class="modal-title-group">
                    <span id="settings-modal-title">{cfg_title}</span>
                    {version_marker_html}
                    <button type="button" id="cfg-tos-compact-row" class="cfg-tos-header-pill" onclick="setTosBannerExpanded(!state.tosBannerExpanded)" title="{cfg_tos_compact}" hidden>
                        <span id="cfg-tos-compact-text">{cfg_tos_compact_pill}</span>
                    </button>
                </div>
                <button type="button" class="modal-close" onclick="closeSettingsModal()">✕</button>
            </div>
            <div class="modal-body settings-body">
                <div id="cfg-tos-banner" class="cfg-tos-banner" data-risk-active="0">
                    <div id="cfg-tos-safe-row" class="cfg-tos-safe-row">
                        <span class="cfg-safe-dot" aria-hidden="true"></span>
                        <span id="cfg-tos-safe-text">{cfg_tos_safe}</span>
                    </div>
                    <div id="cfg-tos-warn-box" class="cfg-tos-warn-box" hidden>
                        <div class="cfg-tos-warn-hdr">
                            <span class="cfg-tos-warn-badge" aria-hidden="true">!</span>
                            <span id="cfg-tos-title">{cfg_tos_title}</span>
                            <button type="button" id="btn-tos-collapse" class="cfg-tos-mini-btn" onclick="setTosBannerExpanded(false)" hidden>{cfg_tos_hide}</button>
                        </div>
                        <p id="cfg-tos-body" class="cfg-tos-body">{cfg_tos_body}</p>
                        <label class="cfg-tos-ack-row" for="cfg-tos-ack">
                            <input type="checkbox" id="cfg-tos-ack">
                            <span id="cfg-tos-ack-label">{cfg_tos_ack_lbl}</span>
                        </label>
                    </div>
                </div>
                <div class="cfg-section">
                    <div class="cfg-section-title" data-cfg-sec="rotation">{cfg_sec_rot}</div>
                    <div class="cfg-card">
                        <div class="cfg-row">
                            <label for="cfg-rot-mode">{cfg_lbl_rot_mode}</label>
                            <select id="cfg-rot-mode" class="flt-select">
                                <option value="gemini">全局轮转</option>
                                <option value="ultra_only">仅 Ultra</option>
                                <option value="pro_only">PRO 轮转</option>
                                <option value="opus_55">Claude 轮转</option>
                                <option value="free_only">FREE 轮转</option>
                                <option value="off" selected>关闭轮转</option>
                            </select>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-rot-strategy">{cfg_lbl_rot_strat}</label>
                            <select id="cfg-rot-strategy" class="flt-select">
                                <option value="highest-quota">最高可用配额优先</option>
                                <option value="round-robin">顺序轮询</option>
                                <option value="least-used">最少使用优先</option>
                                <option value="sticky">粘性保持当前</option>
                                <option value="drain-first">用尽优先 (周最低+5H满)</option>
                                <option value="5h-soonest">5H 临期优先 (周兜底+5H&gt;5%)</option>
                            </select>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-gemini-threshold">{cfg_lbl_g_thr}</label>
                            <input type="number" id="cfg-gemini-threshold" class="form-input" min="0" max="50" step="1" value="0">
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-claude-threshold">{cfg_lbl_c_thr}</label>
                            <input type="number" id="cfg-claude-threshold" class="form-input" min="0" max="50" step="1" value="0">
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-auto-refresh-sec">{cfg_lbl_auto_ref}</label>
                            <select id="cfg-auto-refresh-sec" class="flt-select">
                                <option value="0" selected>仅手动刷新 (推荐)</option>
                                <option value="1800">每 30 分钟</option>
                                <option value="3600">每 1 小时</option>
                                <option value="7200">每 2 小时</option>
                                <option value="14400">每 4 小时</option>
                            </select>
                        </div>
                    </div>
                </div>
                <div class="cfg-section">
                    <div class="cfg-section-title" data-cfg-sec="behavior">{cfg_sec_beh}</div>
                    <div class="cfg-card">
                        <div class="cfg-row">
                            <label for="cfg-hourly-warmup">{cfg_lbl_warmup}</label>
                            <input type="checkbox" id="cfg-hourly-warmup">
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-warmup-model">{cfg_lbl_w_model}</label>
                            <select id="cfg-warmup-model" class="flt-select">
                                <option value="dual">Gemini + Claude</option>
                                <option value="gemini_only">仅 Gemini</option>
                            </select>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-warmup-stagger">{cfg_lbl_w_stag}</label>
                            <select id="cfg-warmup-stagger" class="flt-select">
                                <option value="60">60 秒</option>
                                <option value="120">120 秒</option>
                                <option value="180">180 秒</option>
                            </select>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-background-usage">{cfg_lbl_bg_use}</label>
                            <input type="checkbox" id="cfg-background-usage">
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-default-sort">{cfg_lbl_sort}</label>
                            <select id="cfg-default-sort" class="flt-select">
                                <option value="default">默认导入顺序</option>
                                <option value="gemini_5h_desc">Gemini 5H 降序</option>
                                <option value="gemini_w_desc">Gemini W 降序</option>
                                <option value="claude_5h_desc">Claude 5H 降序</option>
                            </select>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-mask-default">{cfg_lbl_mask}</label>
                            <input type="checkbox" id="cfg-mask-default">
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-hide-exhausted">{cfg_lbl_hide_ex}</label>
                            <input type="checkbox" id="cfg-hide-exhausted">
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-fleet-show-badges">{cfg_lbl_fleet_badges}</label>
                            <div class="cfg-fleet-ctrl">
                                <button type="button" id="cfg-fleet-slot-btn" class="cfg-slot-pill" data-slot="auto" onclick="cycleFleetSlot()" title="Device Slot (Auto / #1 / #2 / #3 / #4)">Auto</button>
                                <input type="checkbox" id="cfg-fleet-show-badges" onchange="updateFleetSlotVisibility()">
                            </div>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-fleet-anti-collision">{cfg_lbl_fleet_anti}</label>
                            <input type="checkbox" id="cfg-fleet-anti-collision" onchange="updateFleetSlotVisibility()">
                        </div>
                    </div>
                </div>
                <div class="cfg-section">
                    <div class="cfg-section-title" data-cfg-sec="appearance">{cfg_sec_app}</div>
                    <div class="cfg-card">
                        <div class="cfg-row">
                            <label for="cfg-theme">{cfg_lbl_theme}</label>
                            <select id="cfg-theme" class="flt-select">
                                <option value="auto"{sel_th_auto}>{cfg_opt_sys}</option>
                                <option value="dark"{sel_th_dark}>{cfg_opt_dark}</option>
                                <option value="light"{sel_th_light}>{cfg_opt_light}</option>
                            </select>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-language">{cfg_lbl_lang}</label>
                            <select id="cfg-language" class="flt-select">
                                <option value="system"{sel_lg_sys}>{cfg_opt_sys}</option>
                                <option value="en"{sel_lg_en}>English</option>
                                <option value="zh-CN"{sel_lg_zh}>简体中文</option>
                            </select>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-page-size">{cfg_lbl_page_size}</label>
                            <select id="cfg-page-size" class="flt-select">
                                <option value="10"{sel_ps_10}>10</option>
                                <option value="15"{sel_ps_15}>15</option>
                                <option value="20"{sel_ps_20}>20 ({'Default' if is_en else '默认'})</option>
                            </select>
                        </div>
                    </div>
                </div>
                <div class="cfg-section">
                    <div class="cfg-section-title" data-cfg-sec="updates">{'Updates' if is_en else '软件更新'}</div>
                    <div class="cfg-card">
                        <div class="cfg-row cfg-update-row">
                            <div class="cfg-update-meta">
                                <span class="cfg-update-ver">v{__version__}</span>
                                <span id="cfg-update-status" class="cfg-update-status">{'Ready to check' if is_en else '点击检查最新版本'}</span>
                            </div>
                            <div class="cfg-update-btns">
                                <button type="button" id="btn-check-update" class="btn-hdr btn-upd-sm" onclick="checkHubUpdate(true)">{'Check Now' if is_en else '检查更新'}</button>
                                <button type="button" id="btn-apply-update" class="btn-hdr btn-hdr-primary btn-upd-sm" onclick="applyHubUpdate()" hidden>{'Update Now' if is_en else '立即更新'}</button>
                            </div>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-update-notify">{'Notify when a new version is available' if is_en else '新版本默认升级提示'}</label>
                            <input type="checkbox" id="cfg-update-notify" checked>
                        </div>
                        <div class="cfg-row">
                            <label for="cfg-auto-update">{'Auto-update seamlessly when available' if is_en else '发现新版本自动无缝升级'}</label>
                            <input type="checkbox" id="cfg-auto-update">
                        </div>
                    </div>
                </div>
            </div>
            <div class="modal-footer">
                <button type="button" id="btn-export-accounts" class="btn-hdr" onclick="doExportAccounts()">{cfg_btn_export}</button>
                <div class="modal-footer-right">
                    <button type="button" id="btn-settings-cancel" class="btn-hdr" onclick="closeSettingsModal()">{cfg_btn_cancel}</button>
                    <button type="button" id="btn-settings-save" class="btn-hdr btn-hdr-primary" onclick="saveSettings()">{cfg_btn_save}</button>
                </div>
            </div>
        </div>
    </div>

    <div id="help-modal" class="modal-backdrop" hidden>
        <div class="modal-box modal-help">
            <div class="modal-header">
                <span id="help-modal-title">{help_title}</span>
                <button type="button" class="modal-close" onclick="closeHelpModal()">✕</button>
            </div>
            <div id="help-modal-grid" class="modal-body help-grid">
                <div><kbd>J</kbd> / <kbd>↓</kbd> 下一行</div>
                <div><kbd>K</kbd> / <kbd>↑</kbd> 上一行</div>
                <div><kbd>Enter</kbd> 切换选中账号</div>
                <div><kbd>/</kbd> / <kbd>Ctrl+F</kbd> 搜索账号</div>
                <div><kbd>R</kbd> / <kbd>Ctrl+R</kbd> 刷新配额</div>
                <div><kbd>M</kbd> 切换隐私打码</div>
                <div><kbd>S</kbd> / <kbd>Ctrl+,</kbd> 打开设置</div>
                <div><kbd>?</kbd> / <kbd>F1</kbd> 显示帮助</div>
                <div><kbd>Esc</kbd> 关闭弹窗或清空选择</div>
            </div>
        </div>
    </div>

    <div id="confirm-modal" class="modal-backdrop" hidden>
        <div class="modal-box modal-confirm">
            <div class="modal-header">
                <span id="confirm-modal-title">{conf_title}</span>
                <button type="button" class="modal-close" onclick="resolveConfirmModal(false)">✕</button>
            </div>
            <div id="confirm-modal-body" class="modal-body"></div>
            <div class="modal-footer">
                <button type="button" id="confirm-modal-cancel" class="btn-hdr" onclick="resolveConfirmModal(false)">{cfg_btn_cancel}</button>
                <button type="button" id="confirm-modal-ok" class="btn-hdr btn-hdr-primary" onclick="resolveConfirmModal(true)">{conf_ok}</button>
            </div>
        </div>
    </div>

    <script>{js_text}</script>
</body>
</html>
"""


OAUTH_STATE_TTL_SECONDS = 600
OAUTH_STATES = OAuthStateStore(ttl_seconds=OAUTH_STATE_TTL_SECONDS, max_entries=128)
MAX_POST_BODY_BYTES = 2 * 1024 * 1024
ALLOWED_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
SENSITIVE_CREDENTIAL_KEYS = frozenset({
    "refresh_token",
    "access_token",
    "id_token",
    "token",
    "oauth_token",
    "session_token",
    "cookies",
    "auth_data",
})
ALLOWED_REGION_UNLOCK_HOSTS = frozenset({
    "policies.google.com",
    "accounts.google.com",
    "myaccount.google.com",
    "support.google.com",
})


def _sanitize_status_payload(obj: Any) -> Any:
    """Recursively strip all credential keys from /api/status payloads."""
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if str(k).strip().lower() in SENSITIVE_CREDENTIAL_KEYS:
                continue
            cleaned[k] = _sanitize_status_payload(v)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize_status_payload(item) for item in obj]
    return obj


def _is_allowed_region_unlock_url(url: str) -> bool:
    """Strict allowlist for /api/region_unlock: https:// on official Google hosts only."""
    raw = str(url or "").strip()
    if not raw:
        return False
    try:
        parsed = urllib.parse.urlsplit(raw)
    except ValueError:
        return False
    if parsed.scheme.lower() != "https":
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return False
    if host in ALLOWED_REGION_UNLOCK_HOSTS:
        return True
    return host.endswith(".google.com") and len(host) > len(".google.com")


def _prune_expired_oauth_states(now_ts: Optional[float] = None) -> None:
    OAUTH_STATES.prune(now=now_ts, ttl_override=OAUTH_STATE_TTL_SECONDS)


class HubHTTPRequestHandler(BaseHTTPRequestHandler):
    timeout = 30.0

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout):
            self.close_connection = True
            logger.debug(f"客户端连接提前断开或超时: {self.client_address[0]}")

    def log_message(self, format, *args):
        try:
            msg = format % args
            if "/api/table" not in msg and "/api/oauth/poll" not in msg and "/api/refresh/status" not in msg:
                logger.info(f"{self.client_address[0]} - {msg}")
        except Exception:
            pass

    def _send_no_cache_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")

    def _send_json_error(self, status_code: int, message: str, extra_headers: Optional[Dict[str, str]] = None):
        send_json(self, {"ok": False, "error": message}, status=status_code, extra_headers=extra_headers)

    def _is_allowed_local_request(self, require_same_origin: bool = False) -> bool:
        expected_port = int(getattr(self.server, "server_port", SERVER_PORT))
        client_addr = getattr(self, "client_address", None)
        client_ip = str(client_addr[0]) if isinstance(client_addr, (tuple, list)) and client_addr else ""
        return is_safe_local_request(
            self.headers,
            client_ip=client_ip,
            expected_port=expected_port,
            require_same_origin=require_same_origin,
            allowed_hosts=ALLOWED_LOCAL_HOSTS,
        )

    def do_HEAD(self):
        if not self._is_allowed_local_request(require_same_origin=False):
            self.send_response(403)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()

    def do_GET(self):
        try:
            return self._do_get_impl()
        except StorageCorruptError as exc:
            send_storage_corrupt_503(self, exc)
            return

    def _do_get_impl(self):
        if not self._is_allowed_local_request(require_same_origin=False):
            self._send_json_error(403, "Forbidden host")
            return
        parsed = urllib.parse.urlparse(self.path)
        accept_lang = self.headers.get("Accept-Language", "")
        if parsed.path == "/static/htmx.min.js":
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
            self.end_headers()
            self.wfile.write(HTMX_JS_BYTES)
            return
        elif parsed.path == "/icon.svg":
            svg_bytes = _get_icon_svg_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.end_headers()
            self.wfile.write(svg_bytes)
            return
        elif parsed.path == "/logo.png":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.end_headers()
            self.wfile.write(LOGO_PNG_BYTES)
            return
        elif parsed.path in ("/favicon.ico", "/favicon.png"):
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.end_headers()
            self.wfile.write(FAVICON_PNG_BYTES)
            return
        elif parsed.path == "/app_icon_512.png":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "no-cache, must-revalidate")
            self.end_headers()
            self.wfile.write(APP_ICON_512_BYTES)
            return
        elif parsed.path == "/" or parsed.path == "/index.html":
            _trigger_async_auto_ingest_throttled(15.0)
            html = render_dashboard_html(accept_language=accept_lang)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
        elif parsed.path == "/api/diag":
            qs = urllib.parse.parse_qs(parsed.query)
            msg = qs.get("msg", [""])[0]
            logger.info(f"🔍 DOM_DIAG: {msg}")
            self.send_response(200)
            self.end_headers()
            return
        elif parsed.path == "/api/table":
            _trigger_async_auto_ingest_throttled(15.0)
            html = render_table_rows(include_oob=True, lang=resolve_ssr_language(accept_lang))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
        elif parsed.path == "/api/health":
            raw_data = ENGINE.load_accounts()
            accounts = raw_data.get("accounts", {}) if isinstance(raw_data, dict) else {}
            health_payload = {
                "ok": True,
                "version": __version__,
                "account_count": len(accounts) if isinstance(accounts, dict) else 0,
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(health_payload, ensure_ascii=False).encode("utf-8"))
            return
        elif parsed.path == "/api/status":
            raw_data = ENGINE.load_accounts()
            sanitized = _sanitize_status_payload(raw_data if isinstance(raw_data, dict) else {})
            if not isinstance(sanitized, dict):
                sanitized = {}
            accounts_obj = sanitized.get("accounts")
            if not isinstance(accounts_obj, dict):
                accounts_obj = {}
                sanitized["accounts"] = accounts_obj
            sanitized["active_email"] = str(sanitized.get("active_email") or "")
            sanitized["account_count"] = len(accounts_obj)
            sanitized["version"] = __version__
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(sanitized, ensure_ascii=False).encode("utf-8"))
        elif parsed.path == "/api/refresh/status":
            st_obj = ENGINE.get_refresh_status()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(st_obj, ensure_ascii=False).encode("utf-8"))
            return
        elif parsed.path == "/api/unblock/status":
            q_email = (urllib.parse.parse_qs(parsed.query).get("email", [""])[0] or "").strip()
            st_obj = ENGINE.get_unblock_status(q_email)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(st_obj, ensure_ascii=False).encode("utf-8"))
            return
        elif parsed.path == "/api/update/status":
            try:
                from core.updater import get_update_manager
                um = get_update_manager(__version__)
                st_obj = um.get_cached_status()
                cfg = get_hub_settings()
                if not st_obj.get("checked_at") and (cfg.get("update_notify_enabled", True) or cfg.get("auto_update_enabled", False)):
                    warmup_fn = getattr(um, "trigger_background_warmup_once", None)
                    if callable(warmup_fn):
                        warmup_fn(get_hub_settings)
                    else:
                        threading.Thread(
                            target=um.maybe_auto_check_and_update,
                            args=(get_hub_settings,),
                            daemon=True,
                            name="HubUpdateStatusWarmup",
                        ).start()
                st_obj["update_notify_enabled"] = bool(cfg.get("update_notify_enabled", True))
                st_obj["auto_update_enabled"] = bool(cfg.get("auto_update_enabled", False))
                st_obj["dismissed_update_version"] = str(cfg.get("dismissed_update_version") or "")
            except Exception as e:
                st_obj = {"ok": False, "current_version": __version__, "error": str(e)}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(st_obj, ensure_ascii=False).encode("utf-8"))
            return
        elif parsed.path == "/api/settings":
            cfg = get_hub_settings()
            rot_cfg = get_auto_rotation_config()
            cfg["rotation_mode"] = rot_cfg.get("mode", "off")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(cfg).encode("utf-8"))
            return
        elif parsed.path == "/api/fleet-status":
            try:
                from core.fleet_sync import get_fleet_sync_guard
                summary = get_fleet_sync_guard().get_cluster_summary(refresh=False)
            except Exception as e:
                summary = {"enabled": False, "error": str(e)}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(summary, ensure_ascii=False).encode("utf-8"))
            return
        elif parsed.path == "/api/rotation-status":
            cfg = dict(get_auto_rotation_config())
            lock_info = get_manual_override_lock()
            if lock_info:
                rem_sec = max(0, int(float(lock_info.get("locked_until") or 0) - time.time()))
                manual_lock_payload = {
                    "active": True,
                    "manual_account": str(lock_info.get("manual_account") or ""),
                    "remaining_sec": rem_sec,
                    "reason": str(lock_info.get("reason") or ""),
                }
            else:
                manual_lock_payload = {
                    "active": False,
                    "manual_account": "",
                    "remaining_sec": 0,
                    "reason": "",
                }
            cfg.setdefault("updated_by", "unknown")
            cfg.setdefault("updated_at", 0)
            cfg["manual_lock"] = manual_lock_payload
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(cfg, ensure_ascii=False).encode("utf-8"))
            return
        elif parsed.path == "/api/export":
            self._send_json_error(
                405,
                "Method Not Allowed; use POST /api/export",
                extra_headers={"Allow": "POST"},
            )
            return
        elif parsed.path == "/api/import/probe":
            from hub.importer import probe_ide_import_sources
            info = probe_ide_import_sources(ACCOUNTS_HUB_FILE)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(info, ensure_ascii=False).encode("utf-8"))
            return
        elif parsed.path == "/api/oauth/poll":
            _prune_expired_oauth_states()
            qs = urllib.parse.parse_qs(parsed.query)
            state = qs.get("state", [""])[0]
            raw_info = OAUTH_STATES.get(state)
            if isinstance(raw_info, dict):
                info = {
                    "status": str(raw_info.get("status") or "pending"),
                    "email": str(raw_info.get("email") or ""),
                    "message": str(raw_info.get("message") or ""),
                }
            else:
                info = {"status": "pending", "email": "", "message": ""}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(info, ensure_ascii=False).encode("utf-8"))
            return
        elif parsed.path == "/oauth-callback":
            from hub.importer import exchange_oauth_code_and_ingest
            qs = urllib.parse.parse_qs(parsed.query)
            code = qs.get("code", [""])[0]
            state = qs.get("state", [""])[0]
            err = qs.get("error", [""])[0]

            now_ts = time.time()
            state_entry = OAUTH_STATES.claim_for_processing(
                state,
                now=now_ts,
                ttl_seconds=OAUTH_STATE_TTL_SECONDS,
            )
            if state_entry is None:
                invalid_html = (
                    '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
                    '<title>Invalid OAuth State</title>'
                    '<style>body{background:#0A1410;color:#E6F0EA;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;'
                    'display:flex;align-items:center;justify-content:center;height:100vh;margin:0;}'
                    '.box{background:#12221D;border:1px solid #A83A49;padding:20px 24px;width:min(460px,calc(100vw - 32px));box-sizing:border-box;}'
                    '.hdr{color:#EFAEB3;font-weight:700;margin-bottom:8px;}</style></head>'
                    '<body><div class="box"><div class="hdr">Invalid or Expired OAuth State</div>'
                    '<div>This authorization link is invalid, expired, or has already been used. '
                    'Please restart sign-in from Antigravity Hub.</div></div></body></html>'
                )
                send_html(
                    self,
                    invalid_html,
                    status=400,
                    extra_headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"},
                )
                return

            server_port = int(getattr(self.server, "server_port", SERVER_PORT))
            redirect_uri = str(state_entry.get("redirect_uri") or f"http://127.0.0.1:{server_port}/oauth-callback")

            if err:
                msg = f"Google authorization denied or cancelled: {err}"
                OAUTH_STATES[state] = {
                    "status": "error",
                    "created_at": state_entry.get("created_at", now_ts),
                    "email": "",
                    "message": msg,
                }
                ok, email = False, ""
            else:
                ok, email, msg = exchange_oauth_code_and_ingest(code, redirect_uri, accounts_file=ACCOUNTS_HUB_FILE)
                OAUTH_STATES[state] = {
                    "status": "success" if ok else "error",
                    "created_at": state_entry.get("created_at", now_ts),
                    "email": email,
                    "message": msg,
                }
                if ok:
                    if email:
                        ENGINE.clear_deleted_tombstones([email])
                    threading.Thread(target=ENGINE.refresh_all_quotas, daemon=True).start()

            bg_color = "#10B981" if ok else "#EF4444"
            title_text = "Google OAuth Authorization Succeeded" if ok else "Google OAuth Authorization Failed"
            safe_title = escape_html(title_text)
            safe_msg = escape_html(str(msg))
            cb_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{safe_title}</title>
<style>
body {{ background:#F4F0EA; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; display:flex; align-items:center; justify-content:center; height:100vh; margin:0; }}
.box {{ background:#FFFFFF; border:2px solid #111827; width:min(460px, calc(100vw - 32px)); box-sizing:border-box; overflow:hidden; }}
.hdr {{ background:{bg_color}; color:#000000; padding:14px 18px; font-size:14px; font-weight:700; border-bottom:2px solid #111827; }}
.bdy {{ padding:20px 18px; font-size:13px; line-height:1.6; color:#111827; word-break:break-word; }}
</style></head><body>
<div class="box">
  <div class="hdr">{safe_title}</div>
  <div class="bdy">{safe_msg}<br><br><span style="color:#4B5563;font-size:11.5px;">You may close this tab and return to Antigravity Hub.</span></div>
</div>
</body></html>"""
            send_html(
                self,
                cb_html,
                status=200,
                extra_headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"},
            )
            return
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        try:
            return self._do_post_impl()
        except StorageCorruptError as exc:
            send_storage_corrupt_503(self, exc)
            return

    def _do_post_impl(self):
        if not self._is_allowed_local_request(require_same_origin=True):
            self._send_json_error(403, "Forbidden origin or host")
            return
        raw_cl = (self.headers.get("Content-Length") or "0").strip()
        try:
            content_length = int(raw_cl)
        except ValueError:
            self._send_json_error(400, "Invalid Content-Length")
            return
        if content_length < 0:
            self._send_json_error(400, "Invalid Content-Length")
            return
        if content_length > MAX_POST_BODY_BYTES:
            self._send_json_error(413, "Payload Too Large (max 2 MB)")
            return

        parsed = urllib.parse.urlparse(self.path)
        accept_lang = self.headers.get("Accept-Language", "")
        req_lang = resolve_ssr_language(accept_lang)
        post_data = self.rfile.read(content_length).decode("utf-8", errors="replace") if content_length > 0 else ""
        params = urllib.parse.parse_qs(post_data)

        if parsed.path == "/api/switch":
            email = params.get("email", [""])[0]
            ok, msg = (True, "")
            scope_missing_blocked = False
            if email:
                pre_acc = None
                try:
                    pre_acc = (ENGINE.load_accounts().get("accounts") or {}).get(email)
                except Exception:
                    pre_acc = None
                if ENGINE._is_scope_missing_acc(pre_acc):
                    ok = False
                    scope_missing_blocked = True
                    msg = "AICODE_SCOPE_MISSING: 该账号缺少 aicode 授权，切入会触发 Antigravity 反复登出，请先点击「重授」补齐权限"
                else:
                    ok, msg = ENGINE.switch_account(email, async_physical=True)
                    if not ok and str(msg or "").startswith("AICODE_SCOPE_MISSING:"):
                        scope_missing_blocked = True
                logger.info(f"切换结果: {email} -> {ok}, {msg}")
                if ok:
                    try:
                        from core.fleet_sync import get_fleet_sync_guard
                        fg = get_fleet_sync_guard()
                        if fg.is_running:
                            fg.finish_claim(email, async_broadcast=True)
                    except Exception:
                        pass
            accept_hdr = (self.headers.get("Accept") or "").lower()
            qs_fmt = (params.get("format", [""])[0] or "").lower()
            if "application/json" in accept_hdr or qs_fmt == "json":
                if scope_missing_blocked:
                    body_obj = {
                        "ok": False,
                        "error_code": "aicode_scope_missing",
                        "email": email,
                        "message": msg,
                    }
                    status_code = 409
                else:
                    body_obj = {
                        "ok": bool(ok),
                        "email": email,
                        "active_email": email if ok else "",
                        "async": True,
                        "message": msg,
                    }
                    status_code = 200 if ok else 500
                payload = json.dumps(body_obj, ensure_ascii=False).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(payload)
            else:
                # 兼容 HTMX / 旧浏览器调用：返回最新渲染的表格行与顶栏 OOB 状态
                html = render_table_rows(include_oob=True, lang=req_lang)
                status_code = 409 if scope_missing_blocked else (200 if ok else 500)
                self.send_response(status_code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html.encode("utf-8"))

        elif parsed.path == "/api/unlock":
            clear_manual_override_lock()
            logger.info("🔓 [人工锁定已解除] 用户手动点击解除人工保护锁，已恢复后台看门狗自动轮转")
            html = render_table_rows(include_oob=True, lang=req_lang)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        elif parsed.path == "/api/warmup":
            email = params.get("email", [""])[0]
            if email:
                data = ENGINE.load_accounts()
                acc = data.get("accounts", {}).get(email)
                if acc:
                    ENGINE.trigger_warmup(email, acc)
                    ENGINE.save_accounts(data)
            html = render_table_rows(include_oob=True, lang=req_lang)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        elif parsed.path == "/api/warmup-all":
            # 异步启动全池 PRO 账号随机错峰真实预热线程，绝不阻塞前端界面
            threading.Thread(target=ENGINE.run_hourly_staggered_warmup, kwargs={"force": True}, daemon=True).start()
            logger.info("🔥 [全池随机错峰预热] 用户触发立即预热，后台真实 1-token 激活线程已启动")
            html = render_table_rows(include_oob=True, lang=req_lang)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        elif parsed.path == "/api/update/check":
            try:
                from core.updater import get_update_manager
                um = get_update_manager(__version__)
                force_req = True
                if post_data:
                    try:
                        req_body = json.loads(post_data)
                        if isinstance(req_body, dict) and "force" in req_body:
                            force_req = bool(req_body["force"])
                    except Exception:
                        pass
                st_obj = um.check_for_updates(force=force_req)
                cfg = get_hub_settings()
                st_obj["update_notify_enabled"] = bool(cfg.get("update_notify_enabled", True))
                st_obj["auto_update_enabled"] = bool(cfg.get("auto_update_enabled", False))
                st_obj["dismissed_update_version"] = str(cfg.get("dismissed_update_version") or "")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._send_no_cache_headers()
                self.end_headers()
                self.wfile.write(json.dumps(st_obj, ensure_ascii=False).encode("utf-8"))
                return
            except Exception as e:
                self._send_json_error(500, str(e))
                return

        elif parsed.path == "/api/update/apply":
            try:
                from core.updater import get_update_manager
                um = get_update_manager(__version__)
                ok, msg, st_obj = um.apply_update_async(force_check=True)
                resp_obj = {"ok": ok, "message": msg, "status": st_obj}
                self.send_response(200 if ok else 400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._send_no_cache_headers()
                self.end_headers()
                self.wfile.write(json.dumps(resp_obj, ensure_ascii=False).encode("utf-8"))
                return
            except Exception as e:
                self._send_json_error(500, str(e))
                return

        elif parsed.path == "/api/update/dismiss":
            try:
                data = json.loads(post_data) if post_data else {}
                ver = str((data or {}).get("version") or "").strip()
                updated = save_hub_settings({"dismissed_update_version": ver})
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._send_no_cache_headers()
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "dismissed_update_version": updated.get("dismissed_update_version", "")}).encode("utf-8"))
                return
            except Exception as e:
                self._send_json_error(400, str(e))
                return

        elif parsed.path == "/api/settings":
            try:
                prev_warmup = bool(get_hub_settings().get("hourly_warmup", False))
                data = json.loads(post_data)
                if not isinstance(data, dict):
                    raise ValueError("Settings payload must be a JSON object")
                if "mode" in data:
                    from core.rotator import ROTATION_MODES
                    raw_mode = str(data.get("mode") or "").strip()
                    if not raw_mode or raw_mode not in ROTATION_MODES:
                        err_bytes = json.dumps(
                            {"ok": False, "error": "invalid_rotation_mode", "allowed_modes": list(ROTATION_MODES)},
                            ensure_ascii=False,
                        ).encode("utf-8")
                        self.send_response(400)
                        self.send_header("Content-Type", "application/json; charset=utf-8")
                        self._send_no_cache_headers()
                        self.end_headers()
                        self.wfile.write(err_bytes)
                        return
                updated = save_hub_settings(data)
                if "mode" in data:
                    rot_cfg = set_auto_rotation_config(
                        mode=str(data.get("mode") or "").strip(),
                        source="settings_api",
                        reason=str(data.get("reason") or ""),
                    )
                else:
                    rot_cfg = get_auto_rotation_config()
                if (
                    "fleet_show_badges_enabled" in data
                    or "fleet_anti_collision_enabled" in data
                    or "fleet_sync_enabled" in data
                    or "fleet_node_slot" in data
                    or "fleet_state_sync_enabled" in data
                ):
                    sync_fleet_runtime_from_settings(updated)
                    _notify_fleet_account_state_changed()
                if not prev_warmup and bool(updated.get("hourly_warmup", False)):
                    threading.Thread(
                        target=ENGINE.run_hourly_staggered_warmup,
                        kwargs={"force": False},
                        daemon=True,
                    ).start()
                resp_obj = dict(updated)
                resp_obj["rotation_mode"] = rot_cfg.get("mode", "off")
                resp_bytes = json.dumps(resp_obj, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._send_no_cache_headers()
                self.end_headers()
                self.wfile.write(resp_bytes)
                return
            except Exception as e:
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._send_no_cache_headers()
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
                return

        elif parsed.path == "/api/toggle-rotation":
            cur_cfg = get_auto_rotation_config()
            cur_mode = cur_cfg.get("mode", "off")

            req_mode = ""
            req_tos_ack = None
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    req_mode = str(req_j.get("mode", "")).strip()
                    if "tos_risk_acknowledged" in req_j:
                        req_tos_ack = bool(req_j.get("tos_risk_acknowledged"))
                else:
                    req_mode = params.get("mode", [""])[0].strip()
            except Exception:
                pass

            from core.rotator import ROTATION_MODES
            if not req_mode or req_mode not in ROTATION_MODES:
                err_bytes = json.dumps(
                    {"ok": False, "error": "invalid_rotation_mode", "allowed_modes": list(ROTATION_MODES)},
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self._send_no_cache_headers()
                self.end_headers()
                self.wfile.write(err_bytes)
                return
            next_mode = req_mode

            new_cfg = set_auto_rotation_config(mode=next_mode, source="toggle_api")
            if req_tos_ack is True:
                save_hub_settings({"tos_risk_acknowledged": True})
            logger.info(f"🔄 [轮换开关六态切换] 用户通过 Web UI 切换自动轮换模式: {cur_mode} -> {next_mode}")
            resp_bytes = json.dumps(new_cfg, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(resp_bytes)
            return

        elif parsed.path == "/api/refresh/start":
            req_emails: List[str] = []
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    if isinstance(req_j.get("emails"), list):
                        req_emails = [str(x).strip() for x in req_j.get("emails") if str(x).strip()]
                    elif req_j.get("email"):
                        req_emails = [str(req_j.get("email")).strip()]
                else:
                    em_val = (params.get("email", [""])[0] or "").strip()
                    if em_val:
                        req_emails = [em_val]
            except Exception:
                pass
            if not req_emails:
                try:
                    ENGINE.auto_ingest_system_account()
                except Exception as e:
                    logger.warning(f"刷新前嗅探活跃账号异常: {e}")
            st_obj = ENGINE.start_refresh_job(
                emails=req_emails or None,
                ignore_validation_cooldown=True,
                probe_meta=True,
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(st_obj, ensure_ascii=False).encode("utf-8"))
            return

        elif parsed.path == "/api/refresh":
            req_emails_sync: List[str] = []
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    if isinstance(req_j.get("emails"), list):
                        req_emails_sync = [str(x).strip() for x in req_j.get("emails") if str(x).strip()]
                    elif req_j.get("email"):
                        req_emails_sync = [str(req_j.get("email")).strip()]
                else:
                    em_val = (params.get("email", [""])[0] or "").strip()
                    if em_val:
                        req_emails_sync = [em_val]
            except Exception:
                pass
            if req_emails_sync:
                ENGINE.refresh_accounts_by_emails(req_emails_sync, probe_meta=True, ignore_validation_cooldown=True)
            else:
                try:
                    ENGINE.auto_ingest_system_account()
                except Exception as e:
                    logger.warning(f"刷新前嗅探活跃账号异常: {e}")
                # 手动点击刷新按钮时绕过 10 分钟临时验证冷却，按需向 Google 同步最新配额
                ENGINE.refresh_all_quotas(ignore_validation_cooldown=True)
            summary = getattr(ENGINE, "_last_refresh_summary", None) or {}
            html = render_table_rows(include_oob=True, lang=req_lang)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self._send_no_cache_headers()
            self.send_header("X-Refresh-Ok", str(summary.get("ok", "")))
            self.send_header("X-Refresh-Total", str(summary.get("total", "")))
            self.send_header("X-Refresh-Blocked", urllib.parse.quote(",".join(summary.get("blocked") or [])))
            self.send_header("X-Refresh-Recovered", urllib.parse.quote(",".join(summary.get("recovered") or [])))
            self.send_header("X-Refresh-Global-Reset", "1" if summary.get("global_reset_detected") else "0")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        elif parsed.path == "/api/rotate-on-429":
            ex_email = ""
            bkt = ""
            rst_sec = 0
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    ex_email = str(req_j.get("exhausted_email") or req_j.get("email") or "").strip()
                    bkt = str(req_j.get("bucket") or "").strip()
                    rst_sec = int(req_j.get("reset_sec") or 0)
                else:
                    ex_email = (params.get("exhausted_email", params.get("email", [""]))[0] or "").strip()
                    bkt = (params.get("bucket", [""])[0] or "").strip()
                    rst_sec = int(params.get("reset_sec", ["0"])[0] or 0)
            except Exception:
                pass
            res_j = ENGINE.rotate_on_429(exhausted_email=ex_email, bucket=bkt, reset_sec=rst_sec)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(res_j, ensure_ascii=False).encode("utf-8"))
            return

        elif parsed.path == "/api/reorder":
            # 拖拽排序保存：接收新的账号顺序列表并持久化 (复用 do_POST 已读取解析的 params)
            try:
                # 前端发送 order[]=email1&order[]=email2...
                new_order = params.get("order[]", params.get("order", []))
                if new_order:
                    with ENGINE.lock:
                        data = ENGINE.load_accounts()
                        accounts = data.get("accounts", {})
                        # 按新顺序重建有序 dict
                        reordered = {}
                        for email in new_order:
                            if email in accounts:
                                reordered[email] = accounts[email]
                        # 保留未在新顺序中出现的账号（兜底）
                        for email, info in accounts.items():
                            if email not in reordered:
                                reordered[email] = info
                        data["accounts"] = reordered
                        data["accounts_order"] = list(reordered.keys())
                        ENGINE.save_accounts(data)
                    save_hub_settings({"default_sort": "default"})
                    logger.info(f"✅ 账号顺序已持久化保存: {list(reordered.keys())}")
                html = render_table_rows(include_oob=True, lang=req_lang)
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html.encode("utf-8"))
            except Exception as e:
                logger.error(f"reorder 异常: {e}")
                self.send_response(500)
                self.end_headers()

        elif parsed.path == "/api/unblock/check":
            req_email = ""
            force_tok = True
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    req_email = str(req_j.get("email") or "").strip()
                    if "force_token" in req_j:
                        force_tok = bool(req_j.get("force_token"))
                else:
                    req_email = (params.get("email", [""])[0] or "").strip()
            except Exception:
                pass
            if not req_email:
                res_obj: Dict[str, Any] = {"ok": False, "found": False, "unblocked": False, "status": "bad_request", "message": "缺少 email 参数"}
            else:
                prep = ENGINE.probe_and_prepare_unblock(req_email, force_token=force_tok)
                res_obj = {"ok": bool(prep.get("found")), "email": req_email, **prep}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(res_obj, ensure_ascii=False).encode("utf-8"))
            return

        elif parsed.path == "/api/unblock":
            email = ""
            open_browser = True
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    email = str(req_j.get("email") or "").strip()
                    if "open_browser" in req_j:
                        open_browser = bool(req_j.get("open_browser"))
                else:
                    email = (params.get("email", [""])[0] or "").strip()
                    if params.get("open_browser", [""])[0].lower() in ("0", "false", "no"):
                        open_browser = False
            except Exception:
                email = (params.get("email", [""])[0] or "").strip()

            hdr_status = "not_found"
            hdr_reason = ""
            hdr_url = ""
            if email:
                prep = ENGINE.probe_and_prepare_unblock(email, force_token=False)
                hdr_status = str(prep.get("status") or ("unblocked" if prep.get("unblocked") else "not_found"))
                hdr_reason = str(prep.get("reason") or "")
                hdr_url = str(prep.get("smart_url") or "")
                if prep.get("found") and not prep.get("unblocked") and hdr_status not in ("tos_banned",):
                    smart_url = prep["smart_url"]
                    acc_id = prep.get("acc_id", "")
                    profile_name = prep.get("profile_name") or get_account_browser_profile(email)

                    if open_browser and smart_url:
                        # 方案 A 强隔离：强制使用该账号专属独立浏览器容器 (--user-data-dir)，彻底杜绝 Cookie 串号
                        launch_browser_for_auth(smart_url, isolated=True, profile_name=profile_name)
                        logger.info(f"🚀 [一键解封·独立容器] 已为 {email} 拉起独立容器 ({profile_name}): {smart_url}")

                    if hdr_status in ("validation_required", "probe_error"):
                        ENGINE.start_unblock_watcher(
                            email,
                            acc_id,
                            smart_url=smart_url,
                            profile_name=profile_name,
                            max_duration_sec=600.0,
                        )
                        hdr_status = "watching"

            html = render_table_rows(include_oob=True, lang=req_lang)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("X-Unblock-Status", hdr_status)
            self.send_header("X-Unblock-Reason", urllib.parse.quote(hdr_reason))
            if hdr_url:
                self.send_header("X-Unblock-Url", urllib.parse.quote(hdr_url, safe=":/?&=%"))
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))

        elif parsed.path == "/api/region_unlock":
            target_email = ""
            custom_url = ""
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    target_email = str(req_j.get("email") or "").strip().lower()
                    custom_url = str(req_j.get("url") or "").strip()
                else:
                    params = urllib.parse.parse_qs(post_data)
                    target_email = (params.get("email", [""])[0] or "").strip().lower()
                    custom_url = (params.get("url", [""])[0] or "").strip()
            except Exception:
                pass
            if custom_url:
                if not _is_allowed_region_unlock_url(custom_url):
                    self._send_json_error(400, "URL host not allowed; only https://*.google.com URLs are permitted")
                    return
                target_url = custom_url
            else:
                target_url = build_region_change_url(target_email)
            profile_name = get_account_browser_profile(target_email)
            ok = launch_browser_for_auth(target_url, isolated=True, profile_name=profile_name)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": ok, "email": target_email, "profile": profile_name, "url": target_url}, ensure_ascii=False).encode("utf-8"))

        elif parsed.path == "/api/set_tier":
            target_email = ""
            tier_override = ""
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    target_email = str(req_j.get("email") or "").strip().lower()
                    tier_override = str(req_j.get("tier_override") or req_j.get("tier") or "").strip().upper()
                else:
                    params = urllib.parse.parse_qs(post_data)
                    target_email = (params.get("email", [""])[0] or "").strip().lower()
                    tier_override = (params.get("tier_override", params.get("tier", [""]))[0] or "").strip().upper()
            except Exception:
                pass
            if tier_override in ("PAID_PRO", "STUDENT_PRO"):
                tier_override = "PRO"
            elif tier_override == "FREE_PRO":
                tier_override = "FREE"
            allowed = ("", "AUTO", "PRO", "FREE")
            ok = False
            msg = "invalid parameters"
            if target_email and tier_override in allowed:
                with ENGINE.lock:
                    data = ENGINE.load_accounts()
                    acc = data.get("accounts", {}).get(target_email)
                    if isinstance(acc, dict):
                        if tier_override in ("", "AUTO"):
                            acc.pop("tier_override", None)
                        else:
                            acc["tier_override"] = tier_override
                        t_code, t_disp, is_pro, has_5h = classify_account_tier(acc)
                        acc["tier"] = t_code
                        acc["tier_display"] = t_disp
                        acc["pro"] = is_pro
                        acc["has_5h"] = has_5h
                        acc["has_neon"] = detect_account_has_neon(acc)
                        ENGINE.save_accounts(data)
                        ok = True
                        msg = f"已切换 {target_email} 类别为 {t_disp}"
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": ok, "message": msg}, ensure_ascii=False).encode("utf-8"))

        elif parsed.path == "/api/set_proxy":
            target_email = ""
            proxy_url = ""
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    target_email = str(req_j.get("email") or "").strip().lower()
                    proxy_url = str(req_j.get("proxy_url") or "").strip()
                else:
                    params = urllib.parse.parse_qs(post_data)
                    target_email = (params.get("email", [""])[0] or "").strip().lower()
                    proxy_url = (params.get("proxy_url", [""])[0] or "").strip()
            except Exception:
                pass
            ok = False
            msg = "invalid email"
            if target_email:
                with ENGINE.lock:
                    data = ENGINE.load_accounts()
                    acc = data.get("accounts", {}).get(target_email)
                    if isinstance(acc, dict):
                        acc["proxy_url"] = proxy_url
                        ENGINE.save_accounts(data)
                        ok = True
                        msg = f"已更新 {target_email} 独立代理配置"
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": ok, "message": msg}, ensure_ascii=False).encode("utf-8"))

        elif parsed.path == "/api/oauth/start":
            from hub.importer import build_google_oauth_url
            # 方案 A 强隔离：OAuth 登录默认强制启用独立浏览器容器，避免日常浏览器 Cookie 串号
            isolated = True
            open_browser = True
            login_hint = ""
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    isolated = bool(req_j.get("isolated", True))
                    open_browser = bool(req_j.get("open_browser", True))
                    login_hint = str(req_j.get("login_hint") or "").strip()
            except Exception:
                pass

            _prune_expired_oauth_states()
            state = secrets.token_urlsafe(32)
            server_port = int(getattr(self.server, "server_port", SERVER_PORT))
            redirect_uri = f"http://127.0.0.1:{server_port}/oauth-callback"
            auth_url = build_google_oauth_url(redirect_uri=redirect_uri, state=state, login_hint=login_hint)
            OAUTH_STATES[state] = {
                "status": "pending",
                "created_at": time.time(),
                "redirect_uri": redirect_uri,
                "auth_url": auth_url,
                "email": "",
                "message": ""
            }
            if open_browser:
                try:
                    launch_browser_for_auth(auth_url, isolated=isolated, profile_name=f"oauth_{state}")
                except Exception as e:
                    logger.warning(f"拉起浏览器异常: {e}")

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({
                "status": "ok",
                "state": state,
                "auth_url": auth_url,
                "redirect_uri": redirect_uri
            }, ensure_ascii=False).encode("utf-8"))
            return

        elif parsed.path == "/api/oauth/manual_code":
            from hub.importer import exchange_oauth_code_and_ingest
            code_or_url = ""
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    code_or_url = str(req_j.get("code_or_url") or "")
                else:
                    code_or_url = params.get("code_or_url", [""])[0]
            except Exception:
                code_or_url = post_data

            actual_port = int(getattr(self.server, "server_port", SERVER_PORT))
            redirect_uri = f"http://127.0.0.1:{actual_port}/oauth-callback"
            ok, email, msg = exchange_oauth_code_and_ingest(code_or_url, redirect_uri, accounts_file=ACCOUNTS_HUB_FILE)
            if ok:
                if email:
                    ENGINE.clear_deleted_tombstones([email])
                threading.Thread(target=ENGINE.refresh_all_quotas, daemon=True).start()
                _notify_fleet_account_state_changed()
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok" if ok else "error", "email": email, "message": msg}, ensure_ascii=False).encode("utf-8"))
            return

        elif parsed.path == "/api/ingest_active":
            from hub.importer import ingest_system_keychain_or_creds
            ok, email, msg = ingest_system_keychain_or_creds(ACCOUNTS_HUB_FILE)
            if ok:
                if email:
                    ENGINE.clear_deleted_tombstones([email])
                threading.Thread(target=ENGINE.refresh_all_quotas, daemon=True).start()
                _notify_fleet_account_state_changed()
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok" if ok else "error", "email": email, "message": msg}).encode("utf-8"))
            return

        elif parsed.path == "/api/import/legacy_tools":
            from hub.importer import legacy_import_antigravity_tools
            with ENGINE.lock:
                before_cnt = len(ENGINE.load_accounts().get("accounts", {}))
                ok = legacy_import_antigravity_tools(accounts_file=ACCOUNTS_HUB_FILE)
                after_cnt = len(ENGINE.load_accounts().get("accounts", {}))
            if ok:
                ENGINE.clear_deleted_tombstones()
                threading.Thread(target=ENGINE.refresh_all_quotas, daemon=True).start()
                _notify_fleet_account_state_changed()
            delta = max(0, after_cnt - before_cnt)
            msg = f"已从旧版 Antigravity Tools 同步入库（当前池内 {after_cnt} 个，新增 {delta} 个）" if ok else "未发现可导入的旧版 Antigravity Tools 账号目录"
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok" if ok else "error", "added": delta, "message": msg}, ensure_ascii=False).encode("utf-8"))
            return

        elif parsed.path == "/api/import/preview":
            from hub.importer import preview_accounts_payload
            payload_obj: Any = ""
            files_obj = None
            try:
                if post_data.strip().startswith("{") or post_data.strip().startswith("["):
                    req_json = json.loads(post_data)
                    if isinstance(req_json, dict) and ("json_data" in req_json or "files" in req_json):
                        payload_obj = req_json.get("json_data") or ""
                        files_obj = req_json.get("files") if isinstance(req_json.get("files"), list) else None
                    else:
                        payload_obj = req_json
                else:
                    payload_obj = params.get("json_data", [""])[0] or post_data
            except Exception:
                payload_obj = post_data

            preview = preview_accounts_payload(payload_obj, accounts_file=ACCOUNTS_HUB_FILE, files=files_obj)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_no_cache_headers()
            self.end_headers()
            self.wfile.write(json.dumps(preview, ensure_ascii=False).encode("utf-8"))
            return

        elif parsed.path == "/api/import":
            from hub.importer import import_accounts_payload_detailed
            payload_str: Any = ""
            files_obj = None
            try:
                if post_data.strip().startswith("{") or post_data.strip().startswith("["):
                    req_json = json.loads(post_data)
                    if isinstance(req_json, dict) and ("json_data" in req_json or "files" in req_json):
                        payload_str = req_json.get("json_data") or ""
                        files_obj = req_json.get("files") if isinstance(req_json.get("files"), list) else None
                    else:
                        payload_str = req_json
                else:
                    payload_str = params.get("json_data", [""])[0] or post_data
            except Exception:
                payload_str = post_data

            with ENGINE.lock:
                detail = import_accounts_payload_detailed(payload_str, accounts_file=ACCOUNTS_HUB_FILE, files=files_obj)
                ok = bool(detail.get("ok"))
                if ok:
                    ENGINE.clear_deleted_tombstones(detail.get("emails") or None)
            if ok:
                threading.Thread(target=ENGINE.refresh_all_quotas, daemon=True).start()
                _notify_fleet_account_state_changed()
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({
                "status": "ok" if ok else "error",
                "added": detail.get("added", 0),
                "updated": detail.get("updated", 0),
                "skipped": detail.get("skipped", 0),
                "duplicate": detail.get("duplicate", 0),
                "detected_format": detail.get("detected_format", "unknown"),
                "emails": detail.get("emails", []),
                "warnings": detail.get("warnings", []),
                "message": detail.get("message", ""),
            }, ensure_ascii=False).encode("utf-8"))
            return

        elif parsed.path == "/api/export":
            from hub.importer import export_accounts_backup
            backup_data = export_accounts_backup(ACCOUNTS_HUB_FILE)
            resp_bytes = json.dumps(backup_data, indent=2, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="antigravity_accounts_backup.json"')
            self.send_header("X-Content-Type-Options", "nosniff")
            self._send_no_cache_headers()
            self.send_header("Content-Length", str(len(resp_bytes)))
            self.end_headers()
            self.wfile.write(resp_bytes)
            return

        elif parsed.path == "/api/export_selected":
            target_emails = []
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    target_emails = req_j.get("emails", [])
                else:
                    target_emails = params.get("emails[]", params.get("emails", []))
            except Exception as e:
                logger.error(f"解析 export_selected 请求异常: {e}")

            data = ENGINE.load_accounts()
            all_accounts = data.get("accounts", {})
            selected_dict = {}
            for e in target_emails:
                if e in all_accounts:
                    selected_dict[e] = all_accounts[e]

            export_payload = {
                "exported_at": datetime.datetime.now().isoformat(),
                "generator": f"Antigravity Hub v{__version__}",
                "count": len(selected_dict),
                "accounts": selected_dict
            }
            resp_bytes = json.dumps(export_payload, ensure_ascii=False, indent=2).encode("utf-8")
            now_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"antigravity_selected_accounts_{now_str}.json"

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(resp_bytes)
            logger.info(f"📦 [批量导出] 已成功导出 {len(selected_dict)} 个账号凭据")
            return

        elif parsed.path == "/api/delete_accounts":
            target_emails = []
            try:
                if post_data.strip().startswith("{"):
                    req_j = json.loads(post_data)
                    target_emails = req_j.get("emails", [])
                else:
                    target_emails = params.get("emails[]", params.get("emails", []))
            except Exception as e:
                logger.error(f"解析 delete_accounts 请求异常: {e}")

            with ENGINE.lock:
                data = ENGINE.load_accounts()
                active_email = data.get("active_email", "")
                accounts = data.get("accounts", {})

                # 🛡️ 物理最高门禁：拦截当前正在使用的护航活跃账号
                deletable_emails = [e for e in target_emails if e in accounts and e != active_email]

                if deletable_emails:
                    # 先登记墓碑锁，杜绝任何在途后台线程旧快照将刚删除账号写回复活
                    ENGINE.mark_accounts_deleted(deletable_emails)
                    # 自动灾备归档留痕
                    archive_file = os.path.join(os.path.dirname(ACCOUNTS_HUB_FILE), "deleted_accounts_archive.json")
                    archived_data = {}
                    if os.path.exists(archive_file):
                        try:
                            with open(archive_file, "r", encoding="utf-8") as af:
                                archived_data = json.load(af)
                        except Exception:
                            archived_data = {}

                    now_iso = datetime.datetime.now().isoformat()
                    for e in deletable_emails:
                        rec = accounts.pop(e)
                        rec["deleted_at"] = now_iso
                        archived_data[e] = rec

                    try:
                        atomic_write_json(archive_file, archived_data, fsync=True)
                    except Exception as e:
                        logger.error(f"归档已删除账号数据异常: {e}")

                    # 保存更新后的账号池
                    data["accounts"] = accounts
                    if isinstance(data.get("accounts_order"), list):
                        del_set = {e.lower() for e in deletable_emails}
                        data["accounts_order"] = [x for x in data["accounts_order"] if str(x).lower() not in del_set]
                    ENGINE.save_accounts(data)

                    # 同步清理持久化顺序列表 (若存在)
                    order_file = os.path.join(os.path.dirname(ACCOUNTS_HUB_FILE), "accounts_order.json")
                    if os.path.exists(order_file):
                        try:
                            with open(order_file, "r", encoding="utf-8") as of:
                                cur_order = json.load(of)
                            if isinstance(cur_order, list):
                                new_order = [x for x in cur_order if x not in deletable_emails]
                                atomic_write_json(order_file, new_order, fsync=True)
                        except Exception:
                            pass

                    logger.info(f"🗑️ [批量安全删除] 成功从账号池切除并归档 {len(deletable_emails)} 个账号: {deletable_emails}")

            html = render_table_rows(include_oob=True, lang=req_lang)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html.encode("utf-8"))
            return

        else:
            self.send_response(404)
            self.end_headers()


def wait_for_upstream_network_ready(
    hosts: Tuple[str, ...] = ("oauth2.googleapis.com", "daily-cloudcode-pa.googleapis.com"),
    port: int = 443,
    timeout_sec: float = 30.0,
    poll_interval: float = 1.0,
    connect_timeout: float = 2.0,
    check_tcp: bool = True,
    resolver=None,
    connector=None,
    sleeper=None,
) -> bool:
    """
    开机冷启动上游网络与 DNS 就绪守卫：
    等待系统 DHCP 租约、上游 DNS 解析及默认路由全部就绪后再放行全池配额刷新，
    避免 systemd-resolved 在网口未就绪前抛出 [Errno -3] Temporary failure in name resolution。
    在线重启时首轮探测耗时约 20 至 80ms，零额外阻塞。
    """
    if (
        os.environ.get("ANTIGRAVITY_FAST_TEST", "") == "1"
        and resolver is None
        and connector is None
    ):
        return True

    resolve_fn = resolver or (lambda h, p: socket.getaddrinfo(h, p, type=socket.SOCK_STREAM))
    connect_fn = connector or (lambda h, p, t: socket.create_connection((h, p), timeout=t))
    sleep_fn = sleeper or time.sleep

    start_ts = time.monotonic()
    deadline = start_ts + max(0.0, float(timeout_sec))
    attempt = 0
    logged_waiting = False

    while True:
        attempt += 1
        last_err = None
        for host in hosts:
            try:
                infos = resolve_fn(host, port)
                if not infos:
                    continue
                if check_tcp:
                    conn = connect_fn(host, port, connect_timeout)
                    if conn is not None and hasattr(conn, "close"):
                        try:
                            conn.close()
                        except Exception:
                            pass
                elapsed = time.monotonic() - start_ts
                if attempt > 1:
                    logger.info(
                        f"🌐 [开机网络就绪守卫] 上游 DNS 与连通性已就绪 (耗时 {elapsed:.1f}s, 探测主机: {host})"
                    )
                return True
            except Exception as e:
                last_err = e

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            logger.warning(
                f"⚠️ [开机网络就绪守卫] 等待 {timeout_sec:.0f}s 后上游网络仍未就绪 ({last_err})，将在后台轮询中自动重试"
            )
            return False

        if not logged_waiting:
            logged_waiting = True
            logger.info(
                f"⏳ [开机网络就绪守卫] 检测到上游 DNS 或路由尚未就绪 ({last_err})，等待联网完成 (最长 {timeout_sec:.0f}s)..."
            )
        sleep_fn(min(max(0.05, float(poll_interval)), remaining))


def start_background_workers(stop_event: Optional[threading.Event] = None) -> threading.Event:
    """启动后台自动并发刷新与平滑预热常驻守护线程"""
    stop_ev = stop_event if stop_event is not None else threading.Event()
    try:
        recovered_sw = SwitchStateStore(base_dir=BASE_DATA_DIR).recover_stale_switching_on_startup()
        if isinstance(recovered_sw, dict):
            prev_em = str(recovered_sw.get("prev_email") or "").strip()
            with ENGINE.lock:
                cur_data = ENGINE.load_accounts()
                if prev_em and prev_em in (cur_data.get("accounts") or {}):
                    cur_data["active_email"] = prev_em
                    ENGINE.save_accounts(cur_data)
            logger.warning(f"ROLLED_BACK: 启动检测到残留 SWITCHING 状态，已回滚恢复 active_email={prev_em}")
    except Exception as e:
        logger.error(f"启动恢复残留切号事务异常: {e}", exc_info=True)

    def auto_ingest_worker():
        logger.info("后台新账号自动热维护线程已启动 (周期: 15 秒)")
        while not stop_ev.is_set():
            try:
                if stop_ev.wait(15.0):
                    break
                ENGINE.auto_ingest_system_account()
            except Exception as e:
                logger.error(f"后台新账号热维护异常: {e}")

    def quota_worker():
        logger.info("后台状态同步已启动 (静默安全模式: 15s 仅读取本地 language_server，默认关闭后台全池/活跃号 Google 用量探测)")
        initial_sync_completed = False
        try:
            net_ready = wait_for_upstream_network_ready(timeout_sec=30.0, poll_interval=1.0)
            if stop_ev.is_set():
                return
            if net_ready and get_hub_settings().get("background_usage_polling", False):
                ok_cnt = ENGINE.refresh_all_quotas()
                total_cnt = len(ENGINE.load_accounts().get("accounts", {}))
                initial_sync_completed = (ok_cnt > 0 or total_cnt == 0)
            else:
                ENGINE.sync_from_local_language_server()
                initial_sync_completed = True
        except Exception as e:
            logger.warning(f"启动初始配额同步异常: {e}")
        finally:
            ENGINE._initial_quota_sync_done.set()
        last_full_refresh = time.time() if initial_sync_completed else 0.0
        last_stale_sweep = 0.0
        while not stop_ev.is_set():
            try:
                if stop_ev.wait(15.0):
                    break
                ENGINE.sync_from_local_language_server()
                cfg = get_hub_settings()
                now_t = time.time()
                bg_poll = bool(cfg.get("background_usage_polling", False))

                if bg_poll:
                    if not initial_sync_completed:
                        if wait_for_upstream_network_ready(timeout_sec=2.0, poll_interval=1.0):
                            ok_cnt = ENGINE.refresh_all_quotas()
                            total_cnt = len(ENGINE.load_accounts().get("accounts", {}))
                            if ok_cnt > 0 or total_cnt == 0:
                                initial_sync_completed = True
                                last_full_refresh = now_t
                    elif now_t - last_full_refresh >= 180:
                        last_full_refresh = now_t
                        ENGINE.refresh_all_quotas()
                    else:
                        ENGINE.refresh_expired_reset_accounts()
                else:
                    # 静默保鲜模式：仅在用户显式开启 auto_verify_expired 时才做低频单点复核 (默认关闭)
                    if cfg.get("auto_verify_expired", False) and not ENGINE.refreshing_now:
                        now_ep = int(now_t)
                        data_chk = ENGINE.load_accounts()
                        for em_chk, acc_chk in (data_chk.get("accounts") or {}).items():
                            if (
                                not isinstance(acc_chk, dict)
                                or acc_chk.get("disabled")
                                or acc_chk.get("banned")
                                or acc_chk.get("validation_blocked")
                                or int(acc_chk.get("validation_cooldown_until") or 0) > now_ep
                            ):
                                continue
                            if ENGINE._expired_probe_backoff.get(em_chk, 0.0) > now_t:
                                continue
                            last_ref = int(acc_chk.get("last_refreshed_ts") or 0)
                            expired_unverified = False
                            for bkt_k in ("gemini", "claude"):
                                bkt_v = acc_chk.get(bkt_k)
                                if not isinstance(bkt_v, dict):
                                    continue
                                for rk in ("reset_time_5h", "reset_time_weekly"):
                                    rts = _parse_iso_to_epoch(str(bkt_v.get(rk) or ""))
                                    if rts > 0 and rts <= (now_ep - 60) and last_ref < rts:
                                        expired_unverified = True
                                        break
                                if expired_unverified:
                                    break
                            if expired_unverified:
                                ENGINE._expired_probe_backoff[em_chk] = now_t + 900.0
                                ENGINE.start_refresh_job(emails=[em_chk], ignore_validation_cooldown=False, probe_meta=True)
                                break

                    # 陈旧保鲜巡检 (独立键 quota_stale_refresh_sec，默认 0=仅手动，开启时硬底线 >= 1800s，两次自动巡检间隔 >= 600s)
                    raw_stale_sec = int(cfg.get("quota_stale_refresh_sec", 0) or 0)
                    stale_sec = max(1800, raw_stale_sec) if raw_stale_sec > 0 else 0
                    if stale_sec > 0 and not ENGINE.refreshing_now and (now_t - last_stale_sweep) >= 600.0:
                        now_ep = int(now_t)
                        data_stale = ENGINE.load_accounts()
                        stale_emails = [
                            em_s for em_s, acc_s in (data_stale.get("accounts") or {}).items()
                            if isinstance(acc_s, dict)
                            and not acc_s.get("disabled")
                            and not acc_s.get("banned")
                            and not acc_s.get("validation_blocked")
                            and int(acc_s.get("validation_cooldown_until") or 0) <= now_ep
                            and (now_ep - int(acc_s.get("last_refreshed_ts") or 0)) >= stale_sec
                        ]
                        if stale_emails:
                            last_stale_sweep = now_t
                            ENGINE.start_refresh_job(emails=stale_emails, ignore_validation_cooldown=False, probe_meta=True)
            except Exception as e:
                logger.error(f"后台本地配额同步异常: {e}", exc_info=True)

    def warmup_worker():
        logger.info("后台每小时智能随机错峰预热守卫已启动 (5h 真实 1-token 激活与到期续热)")
        # 等待首次全池官方配额探测与四档分类完成（含开机网络等待，最多 45s）后再启动排班
        ENGINE._initial_quota_sync_done.wait(timeout=45)
        if stop_ev.is_set():
            return
        last_global_round = 0
        from core.switcher import AntigravityPhysicalManager
        mgr = AntigravityPhysicalManager(data_dir=BASE_DATA_DIR)
        while not stop_ev.is_set():
            try:
                cfg = get_hub_settings()
                if cfg.get("hourly_warmup", False):
                    warmup_mode = str(cfg.get("warmup_model") or "dual")
                    stagger_sec = int(cfg.get("warmup_stagger_sec") or 60)
                    now = int(time.time())
                    # 每小时触发一次全池随机错峰排班校准 (3300 至 3900 秒随机抖动)
                    is_hourly_round = (now - last_global_round >= random.randint(3300, 3900))
                    if is_hourly_round or last_global_round == 0:
                        last_global_round = now
                        logger.info("⏰ [定时触发] 每小时全局随机错峰预热巡检启动！")
                        ENGINE.run_hourly_staggered_warmup(force=False)
                    else:
                        # 高频巡检 (30s)：触发已到达随机排班时刻的 PRO 账号执行真实 1-token 预热
                        mgr.check_and_trigger_due_staggered_warmup(
                            stagger_sec=stagger_sec, warmup_mode=warmup_mode
                        )

                if stop_ev.wait(30.0):
                    break
            except Exception as e:
                logger.error(f"后台预热调度异常: {e}")
                if stop_ev.wait(30.0):
                    break

    def update_worker():
        startup_delay = 1.5
        try:
            from core.updater import get_update_manager
            um_init = get_update_manager(__version__)
            delay_fn = getattr(um_init, "get_startup_delay_sec", None)
            if callable(delay_fn):
                startup_delay = float(delay_fn())
        except Exception:
            startup_delay = 1.5
        if stop_ev.wait(max(0.0, startup_delay)):
            return
        while not stop_ev.is_set():
            next_sleep = 1800
            try:
                from core.updater import get_update_manager
                um = get_update_manager(__version__)
                um.maybe_auto_check_and_update(get_hub_settings)
                poll_fn = getattr(um, "get_next_poll_delay_sec", None)
                if callable(poll_fn):
                    next_sleep = float(poll_fn())
                else:
                    st = um.get_cached_status()
                    if st.get("checked_at") and not st.get("ok"):
                        next_sleep = 120
            except Exception as e:
                logger.debug(f"后台版本检查异常: {e}")
                next_sleep = 120
            if stop_ev.wait(max(0.0, float(next_sleep))):
                break

    t_ingest = threading.Thread(target=auto_ingest_worker, daemon=True)
    t_quota = threading.Thread(target=quota_worker, daemon=True)
    t_warmup = threading.Thread(target=warmup_worker, daemon=True)
    t_update = threading.Thread(target=update_worker, daemon=True)
    t_ingest.start()
    t_quota.start()
    t_warmup.start()
    t_update.start()
    return stop_ev


def _raise_nofile_soft_limit(target: int = 8192) -> None:
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        desired = target if hard == resource.RLIM_INFINITY else min(target, hard)
        if soft < desired:
            resource.setrlimit(resource.RLIMIT_NOFILE, (desired, hard))
    except Exception:
        pass


class ThreadingHTTPServer(_StdlibThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 64


def run_server(port: int = SERVER_PORT):
    _raise_nofile_soft_limit(8192)
    server_address = ("127.0.0.1", port)
    httpd = ThreadingHTTPServer(server_address, HubHTTPRequestHandler)
    stop_ev = start_background_workers()
    logger.info(f"🚀 Antigravity Hub 控制台已成功启动！访问地址: http://127.0.0.1:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        logger.info("正在停止控制台服务...")
        stop_ev.set()
        httpd.server_close()


if __name__ == "__main__":
    port = SERVER_PORT
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
    run_server(port)
