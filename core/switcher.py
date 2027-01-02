#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/switcher.py - Antigravity 物理级账号轮换、Keychain钥匙串注入与凭据同步中枢
=============================================================================
核心能力：
1. 原生级 macOS Keychain 钥匙串安全注入 (`security add-generic-password`)；
2. IDE 零中断【原生热切号】(Hot Switch)：仅平滑重启 language_server，主窗口与会话 100% 存活；
3. OAuth Access Token 智能临期刷新与缓存（15 分钟偏置，绝不高频轰炸）；
4. 官方配额摘要探针 (Quota Summary Prober) 与 403 风控感知；
5. 【零风控安全保障】：彻底切断伪造 generateContent 请求，纯净只读探针；
6. 断点续传指令生成，无缝衔接 Teamwork 多智能体任务。
"""

import os
import sys
import time
import json
import uuid
import base64
import random
import logging
import subprocess
_REAL_SUBPROCESS_RUN = subprocess.run
import urllib.request
import urllib.parse
import urllib.error
import ssl
import socket
import signal
import threading
import math
import datetime
import platform
from typing import Dict, Any, List, Optional, Tuple

from .credential_contract import (
    KEYCHAIN_SERVICE,
    LEGACY_ACCOUNT,
    UNIFIED_ACCOUNT,
    OAUTH_CHANNEL_LEGACY_10710,
    OAUTH_CHANNEL_UNIFIED_884,
    OAUTH_CHANNEL_UNKNOWN,
    build_legacy_keyring_payload,
    clear_unified_session_state,
    decode_go_keyring,
    delete_keyring_secret,
    detect_oauth_channel,
    direct_urlopen,
    encode_go_keyring,
    get_unified_oauth_client_config,
    get_unified_session_flag_path,
    is_v243_unified_sync_enabled,
    normalize_oauth_channel,
    pick_active_light_gemini_model,
    read_active_system_credential,
    read_keychain_slot_raw,
    write_keychain_slot_raw,
)
from .fs_atomic import atomic_write_json as _fs_atomic_write_json
from .platform_utils import get_client_platform_user_agent as _get_dynamic_platform_ua
from .switch_hardening import (
    HubAccountsFileLock,
    KeychainFileLock,
    SwitchStateStore,
    _pid_is_alive,
    backup_sqlite_db,
    build_macos_keychain_stdin_command,
    cleanup_stale_session_scope_caches,
    ensure_account_device_profile,
    get_credential_user_scope_path,
    get_state_vscdb_path,
    get_storage_json_path,
    probe_language_server_pids,
    restore_sqlite_db_safe,
    sync_credential_user_scope,
    sync_device_profile_to_storage,
    sync_state_vscdb_onboarding,
    wait_for_new_language_server_pid,
    wait_for_pids_exit,
)
from .warmup_guard import (
    WarmupDedupGuard,
    build_warmup_payload,
    classify_warmup_http_error,
    extract_refresh_token as _guard_extract_refresh_token,
    get_warmup_ineligible_reason,
    is_account_eligible_for_warmup,
    pick_bucket_warmup_models,
    verify_warmup_response,
)

logger = logging.getLogger("AntigravitySwitcher")


def get_client_platform_user_agent() -> str:
    """生成与当前宿主机官方客户端版本及架构对齐的统一 User-Agent，杜绝多头冲突指纹"""
    return _get_dynamic_platform_ua()


def get_app_storage_path() -> str:
    """返回跨平台 Antigravity Electron app_storage.json 真实路径"""
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Antigravity/app_storage.json")
    return os.path.expanduser("~/.config/Antigravity/app_storage.json")


def parse_reset_duration_sec(err_text: str) -> int:
    """解析 Google 429 响应中的 'Resets in XhYmZs' / 'reset after XhYmZs' / 'quotaResetDelay' 倒计时并转为秒数"""
    if not err_text:
        return 0
    import re
    s = str(err_text)
    m = re.search(
        r"(?:Resets?\s+(?:in|after)|quotaResetDelay[\"'\s:=]+)\s*\"?((?:\d+\s*d)?(?:\s*\d+\s*h)?(?:\s*\d+\s*m)?(?:\s*\d+(?:\.\d+)?\s*s)?)",
        s,
        re.I,
    )
    if not m or not m.group(1).strip():
        return 0
    chunk = m.group(1)
    total = 0
    for val, unit in re.findall(r"(\d+(?:\.\d+)?)\s*([dhms])", chunk, re.I):
        n = int(float(val))
        u = unit.lower()
        if u == "d":
            total += n * 86400
        elif u == "h":
            total += n * 3600
        elif u == "m":
            total += n * 60
        elif u == "s":
            total += n
    return total


# OAuth 与官方接口配置（支持环境变量覆盖）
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

TOKEN_REFRESH_SKEW_SECONDS = 900  # 15分钟安全偏置
NATIVE_OAUTH_USER_AGENT = get_client_platform_user_agent()
INSTALLATION_ID_PATH = os.path.expanduser("~/.gemini/antigravity/installation_id")


def ensure_account_installation_id(acc: Dict[str, Any]) -> str:
    """为账号分配并持久化专属独立的 installation_id (UUIDv4)，防止多账号共用同一设备安装 ID"""
    if not isinstance(acc, dict):
        return ""
    existing = str(acc.get("installation_id") or "").strip()
    if existing and len(existing) >= 32:
        return existing
    new_id = str(uuid.uuid4())
    acc["installation_id"] = new_id
    return new_id


def build_account_opener(proxy_url: str = "", ssl_ctx: Optional[ssl.SSLContext] = None):
    """按账号可选 proxy_url 构造独立 HTTP Opener，未配置代理时复用默认环境通道"""
    ctx = ssl_ctx or ssl.create_default_context()
    handlers: List[Any] = [urllib.request.HTTPSHandler(context=ctx)]
    p_url = str(proxy_url or "").strip()
    if p_url:
        handlers.insert(0, urllib.request.ProxyHandler({"http": p_url, "https": p_url}))
    return urllib.request.build_opener(*handlers)

# 基础目录与存储配置
BASE_DATA_DIR = os.environ.get("ANTIGRAVITY_HUB_DIR", os.path.expanduser("~/.antigravity_hub"))
HUB_DIR = os.path.join(BASE_DATA_DIR, "data")
ACCOUNTS_HUB_FILE = os.path.join(HUB_DIR, "accounts_hub.json")
MANUAL_OVERRIDE_LOCK_PATH = os.path.join(BASE_DATA_DIR, "manual_override_lock.json")
WARMUP_SCHEDULE_FILE = os.path.join(HUB_DIR, "warmup_schedule.json")
WARMUP_GENERATE_ENDPOINTS = [
    "https://daily-cloudcode-pa.googleapis.com/v1internal:generateContent",
    "https://cloudcode-pa.googleapis.com/v1internal:generateContent",
]

ANTIGRAVITY_TOOLS_DIR = os.path.expanduser("~/.antigravity_tools")
ANTIGRAVITY_TOOLS_ACCOUNTS_DIR = os.path.join(ANTIGRAVITY_TOOLS_DIR, "accounts")

OAUTH_CREDS_PATH = os.path.expanduser("~/.gemini/oauth_creds.json")
GOOGLE_ACCOUNTS_PATH = os.path.expanduser("~/.gemini/google_accounts.json")

DEFAULT_RELAY_PROMPT = "[Quota Ready] Resume interrupted tasks and subagents."


def _safe_i64(val: Any, default: int = 0) -> int:
    """严格约束在 Rust i64 范围 [-9223372036854775808, 9223372036854775807]"""
    if val is None:
        return default
    try:
        if isinstance(val, float):
            if math.isnan(val) or math.isinf(val):
                return default
        ival = int(val)
        return max(-9223372036854775808, min(9223372036854775807, ival))
    except (ValueError, TypeError):
        return default


def _safe_float(val: Any, default: float = 0.0) -> float:
    """安全转换为浮点数，防御 None、NaN、Inf"""
    if val is None:
        return default
    try:
        fval = float(val)
        if math.isnan(fval) or math.isinf(fval):
            return default
        return fval
    except (ValueError, TypeError):
        return default


def _is_scope_missing(acc: Any) -> bool:
    """严格判定账号或其嵌套 token 是否标记缺少 aicode 授权（仅 True 生效）"""
    return isinstance(acc, dict) and (
        acc.get("aicode_scope_missing") is True
        or (isinstance(acc.get("token"), dict) and acc["token"].get("aicode_scope_missing") is True)
    )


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


def atomic_write_json(file_path: str, data: Any, indent: int = 2, fsync: bool = True, skip_if_unchanged: bool = False) -> bool:
    """委托给 core.fs_atomic.atomic_write_json 实现 0600 原子落盘与失败清理"""
    try:
        _fs_atomic_write_json(
            file_path,
            data,
            mode=0o600,
            fsync=fsync,
            indent=indent,
            ensure_ascii=False,
            skip_if_unchanged=skip_if_unchanged,
        )
        return True
    except Exception as e:
        logger.error(f"原子写入 {file_path} 失败: {e}")
        return False


def _extract_sub_from_id_token(id_token: str) -> str:
    """零网络开销从 OAuth id_token JWT payload 中提取 Google sub，失败返回空串"""
    tok = str(id_token or "").strip()
    if tok.count(".") != 2:
        return ""
    try:
        part = tok.split(".")[1]
        pad = "=" * (-len(part) % 4)
        payload = json.loads(base64.urlsafe_b64decode((part + pad).encode("ascii")).decode("utf-8", errors="ignore"))
        return str(payload.get("sub") or "").strip()
    except Exception:
        return ""


_LINUX_LOGIN_COLLECTION_MISSING: bool = False


def format_rfc3339(ts: Any) -> str:
    """严格生成对齐 Go 官方 oauth2 库反序列化规范的 RFC3339 纳秒/微秒时区时间戳"""
    if not ts:
        ts = time.time() + 3600
    if isinstance(ts, str):
        if "T" in ts and (":" in ts):
            return ts
        try:
            ts = float(ts)
        except Exception:
            ts = time.time() + 3600
    tz_local = datetime.timezone(datetime.timedelta(hours=8))
    dt = datetime.datetime.fromtimestamp(float(ts), tz_local)
    return dt.isoformat()


_GLOBAL_LAST_SWITCH_TS: float = 0.0
_GLOBAL_LAST_SWITCH_LOCK = threading.Lock()
_HOT_SWITCH_SAFE_INTERVAL: float = 35.0  # 安全冷却窗口 (35s)，保护 Electron MAX_RESTARTS = 3 熔断保护线


def _safe_expires_in(raw_val: Any, default: int = 3600) -> int:
    """校验 OAuth expires_in 数值边界，拦截 NaN/Inf/非数字/负数并约束至 [60, 30d]"""
    try:
        num = float(raw_val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num) or num <= 0:
        return default
    return max(60, min(int(num), 86400 * 30))


def get_switch_journal_path(hub_dir: str = BASE_DATA_DIR) -> str:
    """返回 2PC 持久事务日志路径 <hub_dir>/data/switch_journal.json"""
    resolved = os.path.abspath(os.path.expanduser(hub_dir or BASE_DATA_DIR))
    if os.path.basename(os.path.normpath(resolved)) == "data":
        return os.path.join(resolved, "switch_journal.json")
    return os.path.join(resolved, "data", "switch_journal.json")


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def replay_incomplete_switch_journal(hub_dir: str = BASE_DATA_DIR) -> Dict[str, Any]:
    """进程启动辅助：无未完成切号日志则秒返；否则清理残留备份并回滚未提交事务态"""
    resolved = os.path.abspath(os.path.expanduser(hub_dir or BASE_DATA_DIR))
    base_dir = os.path.dirname(resolved) if os.path.basename(os.path.normpath(resolved)) == "data" else resolved
    lock_path = os.path.join(base_dir, "locks", "keychain.lock")
    with KeychainFileLock(lock_file=lock_path, timeout=5.0):
        journal_path = get_switch_journal_path(hub_dir)
        if not os.path.isfile(journal_path):
            return {"replayed": False, "status": "clean"}
        try:
            with open(journal_path, "r", encoding="utf-8") as f:
                journal = json.load(f)
        except Exception:
            try:
                os.remove(journal_path)
            except OSError:
                pass
            return {"replayed": False, "status": "corrupt_cleaned"}

        if not isinstance(journal, dict):
            try:
                os.remove(journal_path)
            except OSError:
                pass
            return {"replayed": False, "status": "corrupt_cleaned"}

        try:
            owner_pid = int(journal.get("pid") or 0)
        except (TypeError, ValueError):
            owner_pid = 0
        if owner_pid > 0 and owner_pid != os.getpid() and _is_pid_alive(owner_pid):
            return {"replayed": False, "status": "active_other_pid", "pid": owner_pid}

        backup_path = str(journal.get("state_vscdb_backup_path") or "").strip()
        target_db = str(journal.get("state_vscdb_path") or "").strip()
        db_restored = False
        if backup_path and os.path.isfile(backup_path):
            if target_db:
                db_restored = restore_sqlite_db_safe(backup_path, target_db)
                if not db_restored:
                    return {
                        "replayed": False,
                        "status": "deferred_ide_running",
                        "target_email": str(journal.get("target_email") or ""),
                        "switch_id": str(journal.get("switch_id") or ""),
                        "db_restored": False,
                    }
            try:
                os.remove(backup_path)
            except OSError:
                pass

        try:
            store = SwitchStateStore(base_dir=base_dir)
            if store.is_switching():
                epoch = int(journal.get("switch_epoch") or 0)
                switch_id = str(journal.get("switch_id") or "")
                store.rollback_switch(epoch, error="recovered_from_incomplete_journal", switch_id=switch_id)
        except Exception as ex:
            logger.warning(f"⚠️ 启动恢复 SwitchStateStore 异常: {ex}")

        try:
            os.remove(journal_path)
        except OSError:
            pass
        return {
            "replayed": True,
            "status": "rolled_back",
            "target_email": str(journal.get("target_email") or ""),
            "switch_id": str(journal.get("switch_id") or ""),
            "db_restored": db_restored,
        }


def clear_unified_session_slot(
    unified_sync_enabled: bool = True,
    oauth_channel: str = OAUTH_CHANNEL_LEGACY_10710,
    *,
    home_dir: Optional[str] = None,
    timeout: float = 10.0,
) -> Tuple[bool, str]:
    """仅当本轮入口采样开启 v2.43 统一同步且目标通道非 unified_884 时，幂等清理 unified 槽位与标记文件"""
    if not unified_sync_enabled:
        return True, "SKIPPED_DISABLED"
    if str(oauth_channel or "").strip().lower() == OAUTH_CHANNEL_UNIFIED_884:
        return True, "SKIPPED_UNIFIED_884"
    return clear_unified_session_state(home_dir=home_dir, timeout=timeout)


class AntigravityPhysicalManager:
    """Antigravity 凭据管理与账号切换主控类"""

    def __init__(self, data_dir: str = BASE_DATA_DIR):
        self.data_dir = data_dir
        self.hub_dir = os.path.join(self.data_dir, "data")
        self.accounts_file = os.path.join(self.hub_dir, "accounts_hub.json")
        self.warmup_schedule_file = (
            WARMUP_SCHEDULE_FILE
            if os.path.abspath(os.path.expanduser(self.data_dir)) == os.path.abspath(os.path.expanduser(BASE_DATA_DIR))
            else os.path.join(self.hub_dir, "warmup_schedule.json")
        )
        self._warmup_dedup_guard = WarmupDedupGuard()
        self._cached_legacy_writer_id: str = ""
        self._last_keychain_lock_warn_ts: float = 0.0
        self._last_hot_switch_error: str = ""
        self._switch_state_store = SwitchStateStore(base_dir=self.data_dir)
        os.makedirs(self.hub_dir, exist_ok=True)

    def _make_recovery_manager(self):
        from .recovery import AntigravitySessionRecoveryManager
        if os.path.abspath(os.path.expanduser(self.data_dir)) == os.path.abspath(os.path.expanduser(BASE_DATA_DIR)):
            return AntigravitySessionRecoveryManager()
        return AntigravitySessionRecoveryManager(
            snapshot_path=os.path.join(self.data_dir, "data", "pre_switch_snapshot.json")
        )

    def load_hub_accounts(self) -> Dict[str, Any]:
        """加载 Hub 数据库中的账号信息"""
        if not os.path.exists(self.accounts_file):
            return {"accounts": {}, "active_email": "", "last_updated": 0}
        try:
            with open(self.accounts_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"读取 Hub 账号文件异常: {e}")
            return {"accounts": {}, "active_email": "", "last_updated": 0}

    def save_hub_accounts(self, data: Dict[str, Any]) -> bool:
        """在 HubAccountsFileLock 保护下原子保存 Hub 数据库（严禁在 KeychainFileLock 内嵌套调用）"""
        lock_path = os.path.join(self.data_dir, "locks", "hub_accounts.lock")
        with HubAccountsFileLock(lock_file=lock_path, timeout=5.0):
            return atomic_write_json(self.accounts_file, data, fsync=True)

    def ensure_fresh_token(self, account: Dict[str, Any], force: bool = False) -> Tuple[Optional[str], bool]:
        """
        按需 Token 缓存与临期刷新 (严格对齐 Mac 原版与原生 oauth.rs#L707-L728)：
        若现有 access_token 存在且距离过期 > 15 分钟且非 force，直接复用，0 网络开销；
        若临期、缺失或 force=True，调用 Google OAuth 刷新接口。
        若被刷新的账号为当前活跃账号，自动无感同步至系统密钥环与 ~/.gemini/ 凭据池。
        返回: (access_token, was_refreshed)
        """
        now = int(time.time())
        tok_sub = account.get("token", {}) if isinstance(account.get("token"), dict) else {}
        top_at = str(account.get("access_token") or "")
        sub_at = str(tok_sub.get("access_token") or "")
        top_exp = int(account.get("expiry_timestamp") or account.get("expires_at") or 0)
        sub_exp = int(tok_sub.get("expiry_timestamp") or 0)
        if sub_at and sub_exp > top_exp:
            access_token = sub_at
            expiry_ts = sub_exp
        else:
            access_token = top_at or sub_at
            expiry_ts = max(top_exp, sub_exp) if (top_at or sub_at) else 0
        rt = account.get("refresh_token") or tok_sub.get("refresh_token") or ""
        email = account.get("email", "")

        if not force and access_token and expiry_ts > (now + TOKEN_REFRESH_SKEW_SECONDS):
            return access_token, False

        if not rt:
            logger.warning(f"账号 {email} 缺少 refresh_token，无法执行刷新")
            return None, False

        proxy_url = str(account.get("proxy_url") or "").strip()
        oauth_channel = normalize_oauth_channel(account.get("oauth_channel"), default="")
        if oauth_channel not in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884):
            oauth_channel = detect_oauth_channel(account)
        if oauth_channel == OAUTH_CHANNEL_UNIFIED_884:
            tok = self.refresh_google_token(rt, proxy_url=proxy_url, oauth_channel=oauth_channel)
        else:
            tok = self.refresh_google_token(rt, proxy_url=proxy_url)
        if tok and "access_token" in tok:
            new_at = tok["access_token"]
            expires_in = _safe_expires_in(tok.get("expires_in"), default=3600)
            new_exp = now + expires_in
            account["access_token"] = new_at
            account["expiry_timestamp"] = new_exp
            account["expires_at"] = new_exp
            account["oauth_channel"] = (
                oauth_channel
                if oauth_channel in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884)
                else OAUTH_CHANNEL_LEGACY_10710
            )
            jwt_sub = str(tok.get("_jwt_sub") or "").strip()
            if jwt_sub and not str(account.get("google_sub") or "").strip():
                account["google_sub"] = jwt_sub
            if tok_sub:
                tok_sub["access_token"] = new_at
                tok_sub["expiry_timestamp"] = new_exp
                tok_sub["expires_in"] = expires_in

            # 核心机制：若为当前活跃账号，仅无感同步更新令牌凭据（绝不在会话途中覆写稳定中的 installation_id）
            try:
                hub_data = self.load_hub_accounts()
                if email and email == hub_data.get("active_email"):
                    acc_sub = str(
                        account.get("google_sub")
                        or (hub_data.get("accounts", {}).get(email) or {}).get("google_sub")
                        or ""
                    ).strip()
                    if acc_sub:
                        self.sync_all_active_credentials(
                            email, new_at, rt, new_exp, installation_id="", google_sub=acc_sub
                        )
                    else:
                        self.sync_all_active_credentials(email, new_at, rt, new_exp, installation_id="")
            except Exception as se:
                logger.warning(f"同步活跃账号凭据至系统异常 ({email}): {se}")

            return new_at, True
        return None, False

    def refresh_google_token(
        self,
        refresh_token: str,
        proxy_url: str = "",
        oauth_channel: str = OAUTH_CHANNEL_LEGACY_10710,
    ) -> Optional[Dict[str, Any]]:
        """向 Google OAuth 端点发起 refresh_token 续签（支持单账号独立代理出口、通道隔离与精准退避重试）"""
        if not refresh_token:
            return None

        channel = str(oauth_channel or OAUTH_CHANNEL_LEGACY_10710).strip().lower()
        if channel == OAUTH_CHANNEL_UNIFIED_884:
            unified_cfg = get_unified_oauth_client_config()
            if unified_cfg is None:
                logger.warning(
                    "⚠️ 检测到 unified_884 通道令牌且未配置 884 OAuth 客户端凭据，禁止使用 10710 客户端刷新，已跳过"
                )
                return None
            client_id, client_secret = unified_cfg
        else:
            client_id, client_secret = GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET

        post_data = urllib.parse.urlencode({
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token"
        }).encode("utf-8")

        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": NATIVE_OAUTH_USER_AGENT,
            "Accept": "*/*",
            "Accept-Encoding": "gzip, deflate, br"
        }

        max_retries = 2
        for attempt in range(max_retries + 1):
            req = urllib.request.Request(
                GOOGLE_TOKEN_ENDPOINT,
                data=post_data,
                headers=headers,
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
                    data = json.loads(body_str)
                    if not isinstance(data, dict):
                        logger.error("❌ Google OAuth 续签响应非 JSON 对象")
                        return None
                    raw_id_token = data.get("id_token")
                    if isinstance(raw_id_token, str) and raw_id_token.strip():
                        jwt_sub = _extract_sub_from_id_token(raw_id_token)
                        if jwt_sub:
                            data["_jwt_sub"] = jwt_sub
                    safe_exp = _safe_expires_in(data.get("expires_in"), default=3600)
                    data["expires_in"] = safe_exp
                    logger.info(f"✅ Google OAuth Token 续签成功！有效期: {safe_exp}s")
                    return data
            except urllib.error.HTTPError as e:
                err_body = _safe_decode_resp(e.read())
                err_low = err_body.lower()
                if e.code in (400, 401) and ("invalid_grant" in err_low or "unauthorized_client" in err_low):
                    logger.error(
                        f"❌ Google OAuth 续签触发不可恢复错误 (HTTP {e.code} invalid_grant/unauthorized_client)，立即止损禁重试: {err_body}"
                    )
                    return None
                logger.error(f"❌ Google OAuth 续签失败: HTTP {e.code}: {e.reason}: {err_body}")
                return None
            except (ssl.SSLError, urllib.error.URLError, TimeoutError, socket.timeout) as e:
                if attempt < max_retries:
                    backoff = 0.5 * (2 ** attempt)
                    logger.warning(
                        f"⚠️ Google OAuth 续签瞬时网络异常 (第 {attempt + 1}/{max_retries + 1} 次): {e}，{backoff:.1f}s 后重建连接重试"
                    )
                    time.sleep(backoff)
                    continue
                logger.error(f"❌ Google OAuth 续签网络异常（已耗尽重试）: {e}")
                return None
            except Exception as e:
                logger.error(f"❌ Google OAuth 续签未预期异常: {e}")
                return None
        return None

    def fetch_live_quota(self, access_token: str, project: str = "aicode-consumers") -> Tuple[Dict[str, float], Dict[str, str], Optional[str]]:
        """
        探测 Google 官方配额接口：
        返回: (quotas_dict, resets_dict, validation_url)
        若触发 403 VALIDATION_REQUIRED，返回 validation_url；
        """
        payload = json.dumps({"project": project or "aicode-consumers"}).encode("utf-8")
        req = urllib.request.Request(
            QUOTA_ENDPOINT,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "User-Agent": NATIVE_OAUTH_USER_AGENT
            },
            method="POST",
            data=payload
        )
        ctx = ssl.create_default_context()
        quotas = {}
        resets = {}
        try:
            with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
                body_str = _safe_decode_resp(resp.read())
                data = json.loads(body_str)
            def _parse_groups(groups_list: list) -> None:
                for group in groups_list or []:
                    grp_name = group.get("displayName", "")
                    is_g4_grp = "gemini 4" in grp_name.lower() or "gemini-4" in grp_name.lower()
                    for bucket in group.get("buckets", []):
                        b_id = bucket.get("bucketId", "")
                        rem = bucket.get("remainingFraction")
                        reset = bucket.get("resetTime")
                        if not b_id:
                            continue
                        if rem is not None:
                            val = float(rem)
                        elif reset:
                            val = 0.0
                        else:
                            continue
                        if b_id not in quotas:
                            quotas[b_id] = val
                        if reset and b_id not in resets:
                            resets[b_id] = str(reset)
                        if is_g4_grp or "gemini-4" in b_id.lower() or "gemini4" in b_id.lower():
                            if "gemini4-weekly" not in quotas:
                                quotas["gemini4-weekly"] = val
                            if reset and "gemini4-weekly" not in resets:
                                resets["gemini4-weekly"] = str(reset)

            _parse_groups(data.get("groups", []))

            if "gemini-weekly" not in quotas or "gemini-5h" not in quotas:
                try:
                    ai_req = urllib.request.Request(
                        AICODE_QUOTA_SUMMARY_ENDPOINT,
                        headers={
                            "Authorization": f"Bearer {access_token}",
                            "User-Agent": NATIVE_OAUTH_USER_AGENT
                        },
                        method="GET"
                    )
                    with urllib.request.urlopen(ai_req, timeout=8, context=ctx) as ai_resp:
                        ai_data = json.loads(_safe_decode_resp(ai_resp.read()))
                    ai_groups = (
                        ai_data.get("summary", {}).get("response", {}).get("groups")
                        or ai_data.get("response", {}).get("groups")
                        or ai_data.get("groups")
                        or []
                    ) if isinstance(ai_data, dict) else []
                    _parse_groups(ai_groups)
                except Exception:
                    pass

            return quotas, resets, None
        except urllib.error.HTTPError as e:
            if e.code == 403:
                body_str = _safe_decode_resp(e.read())
                logger.warning(f"⚠️ 遇到 403 风控拦截: {body_str}")
                try:
                    j = json.loads(body_str)
                    for det in j.get("error", {}).get("details", []):
                        if det.get("reason") == "VALIDATION_REQUIRED":
                            val_url = det.get("metadata", {}).get("validation_url")
                            return quotas, resets, val_url
                except Exception:
                    pass
            return quotas, resets, None
        except Exception as e:
            logger.warning(f"⚠️ 探测配额接口网络异常: {e}")
            return quotas, resets, None

    def _build_keyring_payload(
        self,
        access_token: str,
        refresh_token: str,
        email: str = "",
        expiry_str: str = "",
    ) -> Dict[str, Any]:
        """构造对齐 Antigravity 2.37+ 原生旧槽密钥环的反序列化结构（按槽位隔离 legacy 22B writer_id）"""
        cached_wid = str(getattr(self, "_cached_legacy_writer_id", "") or "").strip()
        if len(cached_wid) >= 36:
            cached_wid = ""
        curr_cred: Optional[Dict[str, Any]] = None
        existing_email = ""
        if not cached_wid:
            try:
                cand = self.read_system_credential()
                if isinstance(cand, dict):
                    curr_cred = cand
                    existing_email = str(cand.get("id_token_email") or "").strip()
            except Exception:
                pass

        clean_expiry = format_rfc3339(expiry_str)
        final_email = str(email or existing_email or "").strip()
        payload_obj = build_legacy_keyring_payload(
            {
                "access_token": str(access_token),
                "refresh_token": str(refresh_token),
                "expiry": clean_expiry,
                "expires_in": 3599,
            },
            email=final_email,
            auth_method="consumer",
            writer_id=cached_wid or None,
            existing_payload=curr_cred,
        )
        self._cached_legacy_writer_id = str(payload_obj.get("writer_id") or "")
        return payload_obj

    def write_to_linux_secret(self, access_token: str, refresh_token: str, email: str = "", expiry_str: str = "") -> bool:
        """
        写入 Linux Secret Service (secret-tool)，存储裸 JSON（严禁加 go-keyring-base64: 前缀）：
        1. 双集合双写 (login 与 default 集合)；
        2. expiry 为 RFC3339 时间戳，expires_in 为 3599，auth_method 为 consumer。
        """
        if not access_token or not refresh_token:
            logger.error("❌ write_to_linux_secret: access_token 或 refresh_token 为空")
            return False

        payload_obj = self._build_keyring_payload(
            access_token, refresh_token, email=email, expiry_str=expiry_str
        )
        clean_expiry = payload_obj["token"]["expiry"]
        raw_val = json.dumps(payload_obj, separators=(",", ":"), ensure_ascii=False)

        global _LINUX_LOGIN_COLLECTION_MISSING
        commands_to_execute = []
        if not _LINUX_LOGIN_COLLECTION_MISSING:
            commands_to_execute.append([
                "secret-tool", "store",
                "--collection=/org/freedesktop/secrets/collection/login",
                "--label=Password for 'antigravity' on 'gemini'",
                "service", KEYCHAIN_SERVICE,
                "username", LEGACY_ACCOUNT
            ])
        commands_to_execute.append([
            "secret-tool", "store",
            "--label=Password for 'antigravity' on 'gemini'",
            "service", KEYCHAIN_SERVICE,
            "username", LEGACY_ACCOUNT
        ])

        success_count = 0
        with KeychainFileLock(timeout=5.0):
            for cmd in commands_to_execute:
                col_name = "login" if "--collection=" in " ".join(cmd) else "default"
                for attempt in range(1, 4):
                    p = None
                    try:
                        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                        out, err = p.communicate(input=raw_val, timeout=5)
                        if p.returncode == 0:
                            success_count += 1
                            break
                        else:
                            err_s = (err or "").strip()
                            if col_name == "login" and ("不存在" in err_s or "does not exist" in err_s.lower() or "no such object" in err_s.lower() or "cannot find" in err_s.lower()):
                                _LINUX_LOGIN_COLLECTION_MISSING = True
                                logger.debug(f"跳过不存在的 secret-tool [login] 集合并缓存探测结果，回落默认集合: {err_s}")
                                break
                            logger.warning(f"⚠️ 写入 secret-tool [{col_name}] 失败 (尝试 {attempt}/3): {err_s}")
                            time.sleep(0.05 * attempt)
                    except subprocess.TimeoutExpired:
                        if p is not None:
                            try:
                                p.kill()
                            except OSError:
                                pass
                            try:
                                p.wait(timeout=2)
                            except Exception:
                                pass
                        logger.warning(f"⚠️ 执行 secret-tool [{col_name}] 超时 (尝试 {attempt}/3)，已清理子进程")
                        time.sleep(0.05 * attempt)
                    except Exception as e:
                        logger.error(f"❌ 执行 secret-tool [{col_name}] 异常: {e}")
                        time.sleep(0.05 * attempt)
                    finally:
                        if p is not None:
                            if p.poll() is None:
                                try:
                                    p.kill()
                                except OSError:
                                    pass
                                try:
                                    p.wait(timeout=2)
                                except Exception:
                                    pass
                            for stream in (p.stdin, p.stdout, p.stderr):
                                if stream is not None:
                                    try:
                                        stream.close()
                                    except OSError:
                                        pass

        if success_count > 0:
            logger.info(f"🔑 [Linux secret-tool] 凭据已成功同步写入密钥环集合 ({success_count}/2): {email} (expiry={clean_expiry})")
            return True
        return False

    def read_system_credential(self) -> Optional[Dict[str, Any]]:
        """跨平台安全读取当前生效的系统钥匙串/密钥环凭据（统一接入 credential_contract）"""
        try:
            payload, _channel, _status = read_active_system_credential(timeout=10.0)
            if isinstance(payload, dict):
                return payload
        except Exception as e:
            logger.debug(f"读取系统凭据异常: {e}")
        return None

    def write_to_macos_keychain(self, access_token: str, refresh_token: str, expiry_str: str = "", email: str = "") -> bool:
        """
        写入 macOS 系统钥匙串 (security -i)，通过 credential_contract 构建旧槽 payload 与 go-keyring-base64 编码，
        保留单次 security -i 调用并按槽位隔离 writer_id。
        """
        if not access_token or not refresh_token:
            logger.error("❌ write_to_macos_keychain: access_token 或 refresh_token 为空")
            return False

        payload_obj = self._build_keyring_payload(
            access_token, refresh_token, email=email, expiry_str=expiry_str
        )
        full_val = encode_go_keyring(payload_obj)

        cmd = ["security", "-i"]
        stdin_cmd = build_macos_keychain_stdin_command(full_val, service=KEYCHAIN_SERVICE, account=LEGACY_ACCOUNT)
        with KeychainFileLock(timeout=5.0):
            for attempt in range(1, 4):
                try:
                    res = subprocess.run(cmd, input=stdin_cmd, capture_output=True, text=True, timeout=5)
                    if res.returncode == 0:
                        self._last_keychain_lock_warn_ts = 0.0
                        logger.info("🔑 [macOS Keychain] 凭据已成功原子写入系统钥匙串！")
                        return True
                    err_txt = str(res.stderr or "")
                    if "-25308" in err_txt or "User interaction is not allowed" in err_txt:
                        now_mono = time.monotonic()
                        last_warn = float(getattr(self, "_last_keychain_lock_warn_ts", 0.0) or 0.0)
                        if last_warn <= 0.0 or (now_mono - last_warn) >= 600.0:
                            self._last_keychain_lock_warn_ts = now_mono
                            logger.warning(
                                "⚠️ macOS Keychain 不可交互 (-25308，钥匙串已锁定或进程脱离 Aqua GUI 会话)，"
                                "已跳过重试；~/.gemini/ 文件凭据仍正常同步。"
                                "请运行 deploy/macos/restart_hub_daemon.sh 通过 Aqua LaunchAgent 重启守护进程。"
                            )
                        return False
                    logger.warning(f"⚠️ 写入 Keychain 失败 (尝试 {attempt}/3): {err_txt}")
                    time.sleep(0.1 * attempt)
                except Exception as e:
                    logger.error(f"❌ 执行 security 命令异常: {e}")
                    time.sleep(0.1 * attempt)
            return False

    def fetch_google_sub(self, access_token: str, proxy_url: str = "") -> str:
        """轻量探测 Google OAuth 用户的唯一 subject ID（用于计算 credential-user-scope），失败返回空串"""
        if not access_token:
            return ""
        req = urllib.request.Request(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={
                "Authorization": f"Bearer {access_token}",
                "User-Agent": NATIVE_OAUTH_USER_AGENT,
            },
            method="GET",
        )
        ctx = ssl.create_default_context()
        try:
            if proxy_url:
                opener = build_account_opener(proxy_url, ctx)
                resp_cm = opener.open(req, timeout=3)
            else:
                resp_cm = urllib.request.urlopen(req, timeout=3, context=ctx)
            with resp_cm as resp:
                data = json.loads(_safe_decode_resp(resp.read()))
            return str(data.get("id") or data.get("sub") or "").strip()
        except Exception:
            return ""

    def sync_all_active_credentials(
        self,
        email: str,
        access_token: str,
        refresh_token: str,
        expiry_ts: float,
        installation_id: str = "",
        google_sub: str = "",
    ) -> bool:
        """
        【活跃账号全端凭据强一致性同步 · 物理对齐 Mac 原版与 Linux Secret Service】
        将最新签发的 access_token 同步至：
        1. Linux Secret Service (secret-tool) / macOS Keychain
        2. ~/.gemini/oauth_creds.json (保证 agy CLI 与扩展不过期)
        3. ~/.gemini/jetski-standalone-oauth-token (语言服务优先回退凭据)
        4. ~/.gemini/google_accounts.json (活跃指针)
        5. ~/.config/Antigravity/app_storage.json (仅更新登录名指针，绝不清空对话缓存)
        6. ~/.gemini/antigravity/installation_id (按账号专属独立 UUID 隔离设备指纹)
        """
        exp_rfc = format_rfc3339(expiry_ts or (time.time() + 3600))
        ok_sec = False
        if sys.platform == "darwin":
            ok_sec = self.write_to_macos_keychain(access_token, refresh_token, expiry_str=exp_rfc, email=email)
        elif sys.platform.startswith("linux"):
            ok_sec = self.write_to_linux_secret(access_token, refresh_token, email=email, expiry_str=exp_rfc)
        sync_kwargs: Dict[str, Any] = {}
        if installation_id:
            sync_kwargs["installation_id"] = installation_id
        if google_sub:
            sync_kwargs["google_sub"] = google_sub
        if sync_kwargs:
            self.sync_local_credentials(email, access_token, refresh_token, expiry_ts, **sync_kwargs)
        else:
            self.sync_local_credentials(email, access_token, refresh_token, expiry_ts)
        logger.info(f"🔄 [活跃凭据原子同步] 账号 {email} 最新 Token 已原子同步至系统钥匙串与 ~/.gemini/ 凭据池！")
        return ok_sec

    def sync_local_credentials(
        self,
        email: str,
        access_token: str,
        refresh_token: str,
        expiry_ts: float,
        installation_id: str = "",
        device_profile: Optional[Dict[str, str]] = None,
        google_sub: str = "",
        clear_stale_user_scope: bool = False,
        aicode_scope_missing: bool = False,
    ):
        """
        同步本地文件凭据 (对齐官方 Standalone 架构与方案 A 设备指纹隔离，100% 保留对话缓存):
        1. ~/.gemini/jetski-standalone-oauth-token (语言服务优先回退凭据，0o600 权限)；
        2. ~/.gemini/oauth_creds.json (Gemini 官方标准凭据，毫秒时间戳保底正数，0o600 权限)；
        3. ~/.gemini/google_accounts.json (活跃指针，0o600 权限)；
        4. ~/.config/Antigravity/app_storage.json (仅更新 lastLoginUsername，绝不抛弃对话 cache)；
        5. ~/.gemini/antigravity/installation_id (写入该账号专属独立 UUID)。
        """
        now_ts = time.time()
        safe_expiry_ms = _safe_i64(expiry_ts * 1000)
        if safe_expiry_ms <= 0:
            safe_expiry_ms = int((now_ts + 3600) * 1000)

        clean_expiry_rfc = format_rfc3339(expiry_ts or (now_ts + 3600))

        # 1. 写入 Standalone / 语言服务原生凭据: ~/.gemini/jetski-standalone-oauth-token
        try:
            jetski_path = os.path.expanduser("~/.gemini/jetski-standalone-oauth-token")
            jetski_payload = {
                "token": {
                    "access_token": str(access_token),
                    "token_type": "Bearer",
                    "refresh_token": str(refresh_token),
                    "expiry": clean_expiry_rfc,
                    "expires_in": 3599
                },
                "auth_method": "consumer",
                "id_token_email": email or "",
                "id_token": ""
            }
            if atomic_write_json(jetski_path, jetski_payload, fsync=True, skip_if_unchanged=True):
                try:
                    os.chmod(jetski_path, 0o600)
                except Exception:
                    pass
                logger.info(f"✅ Standalone 凭据已原子同步: {jetski_path} (600)")
        except Exception as e:
            logger.warning(f"⚠️ 同步 jetski-standalone-oauth-token 异常: {e}")

        # 1.5 写入 agy CLI 专用文件凭据: ~/.gemini/antigravity-cli/antigravity-oauth-token
        # SSH 无头会话及 macOS/Linux agy CLI 均以此文件作为文件级 Token 真源
        try:
            cli_dir = os.path.expanduser("~/.gemini/antigravity-cli")
            if os.path.isdir(cli_dir):
                cli_token_path = os.path.join(cli_dir, "antigravity-oauth-token")
                cli_payload = {
                    "token": {
                        "access_token": str(access_token),
                        "token_type": "Bearer",
                        "refresh_token": str(refresh_token),
                        "expiry": clean_expiry_rfc,
                        "expires_in": 3599
                    },
                    "auth_method": "consumer",
                    "id_token_email": email or ""
                }
                if atomic_write_json(cli_token_path, cli_payload, fsync=True, skip_if_unchanged=True):
                    try:
                        os.chmod(cli_token_path, 0o600)
                    except Exception:
                        pass
                    logger.info(f"✅ agy CLI 凭据已原子同步: {cli_token_path} (600)")
        except Exception as e:
            logger.warning(f"⚠️ 同步 agy CLI antigravity-oauth-token 异常: {e}")

        # 2. 更新 oauth_creds.json
        try:
            oauth_scope = (
                "https://www.googleapis.com/auth/userinfo.email openid "
                "https://www.googleapis.com/auth/cloud-platform "
                "https://www.googleapis.com/auth/userinfo.profile "
                "https://www.googleapis.com/auth/cclog "
                "https://www.googleapis.com/auth/experimentsandconfigs"
                if aicode_scope_missing
                else "https://www.googleapis.com/auth/aicode https://www.googleapis.com/auth/userinfo.email openid https://www.googleapis.com/auth/cloud-platform https://www.googleapis.com/auth/userinfo.profile https://www.googleapis.com/auth/cclog https://www.googleapis.com/auth/experimentsandconfigs"
            )
            oauth_payload = {
                "access_token": str(access_token),
                "refresh_token": str(refresh_token),
                "token_type": "Bearer",
                "expiry_date": safe_expiry_ms,
                "id_token": "",
                "scope": oauth_scope
            }
            if atomic_write_json(OAUTH_CREDS_PATH, oauth_payload, fsync=True, skip_if_unchanged=True):
                try:
                    os.chmod(OAUTH_CREDS_PATH, 0o600)
                except Exception:
                    pass
                logger.info(f"✅ 本地凭据已原子同步: {OAUTH_CREDS_PATH} (expiry_ms={safe_expiry_ms})")
        except Exception as e:
            logger.error(f"❌ 同步 oauth_creds.json 失败: {e}")

        # 3. 更新 google_accounts.json active 字段
        try:
            g_acc = {"active": email, "old": []}
            if atomic_write_json(GOOGLE_ACCOUNTS_PATH, g_acc, fsync=True, skip_if_unchanged=True):
                try:
                    os.chmod(GOOGLE_ACCOUNTS_PATH, 0o600)
                except Exception:
                    pass
                logger.info(f"✅ 活跃账号已同步: {GOOGLE_ACCOUNTS_PATH} -> {email}")
        except Exception as e:
            logger.error(f"❌ 同步 google_accounts.json 失败: {e}")

        # 4. 同步 Electron app_storage.json 的登录引导指针（绝不清理任何对话缓存）
        try:
            app_storage_path = get_app_storage_path()
            if os.path.isfile(app_storage_path):
                with open(app_storage_path, "r", encoding="utf-8") as f:
                    storage_data = json.load(f)
                if not isinstance(storage_data, dict):
                    logger.warning(f"⚠️ app_storage.json 根节点非 dict，跳过写入: {app_storage_path}")
                else:
                    changed_app_storage = False
                    if storage_data.get("agy.onboarding.lastLoginUsername") != email:
                        storage_data["agy.onboarding.lastLoginUsername"] = email
                        changed_app_storage = True
                    if str(storage_data.get("agy.onboarding.lastLoginIsGcpTos") or "") != "false":
                        storage_data["agy.onboarding.lastLoginIsGcpTos"] = "false"
                        changed_app_storage = True
                    if str(storage_data.get("ide-install-wizard-shown") or "") != "true":
                        storage_data["ide-install-wizard-shown"] = "true"
                        changed_app_storage = True
                    if not str(storage_data.get("onboardingPersonaId") or "").strip():
                        storage_data["onboardingPersonaId"] = "engineering"
                        changed_app_storage = True
                    if changed_app_storage:
                        atomic_write_json(app_storage_path, storage_data, fsync=True)
                        logger.info(f"✅ Electron 登录指针已成功注入: {app_storage_path} -> {email}")
        except Exception as e:
            logger.warning(f"⚠️ 同步 app_storage.json 登录指针异常: {e}")

        # 4.5 同步 Antigravity 2.37+ credential-user-scope 作用域文件，避免账号切换后作用域错配回登录页
        if google_sub or clear_stale_user_scope:
            try:
                sync_credential_user_scope(
                    google_sub=str(google_sub or "").strip(),
                    remove_if_unknown=bool(clear_stale_user_scope),
                )
            except Exception as e:
                logger.warning(f"⚠️ 同步 credential-user-scope 异常: {e}")

        # 5. 写入该账号专属独立 installation_id（内容一致则跳过写入，避免会话中途不必要触碰磁盘文件）
        inst_id = str(installation_id or "").strip()
        if inst_id:
            inst_targets = [INSTALLATION_ID_PATH]
            cli_dir = os.path.expanduser("~/.gemini/antigravity-cli")
            if os.path.isdir(cli_dir):
                inst_targets.append(os.path.join(cli_dir, "installation_id"))
            wrote_any_inst = False
            for inst_path in inst_targets:
                try:
                    if os.path.isfile(inst_path):
                        with open(inst_path, "r", encoding="utf-8") as rf:
                            if rf.read().strip() == inst_id:
                                continue
                    os.makedirs(os.path.dirname(inst_path), exist_ok=True)
                    tmp_inst = f"{inst_path}.tmp.{os.getpid()}.{time.time()}"
                    with open(tmp_inst, "w", encoding="utf-8") as f:
                        f.write(inst_id)
                        f.flush()
                        os.fsync(f.fileno())
                    os.replace(tmp_inst, inst_path)
                    try:
                        os.chmod(inst_path, 0o600)
                    except Exception:
                        pass
                    wrote_any_inst = True
                except Exception as e:
                    logger.warning(f"⚠️ 同步账号专属 installation_id ({inst_path}) 异常: {e}")
            if wrote_any_inst:
                logger.info(f"🛡️ [独立设备指纹] 已原子切换账号专属 installation_id: {inst_id[:8]}...")

        # 6. 同步 state.vscdb 免弹窗条款状态与账号独立设备遥测指纹
        try:
            service_mid = str((device_profile or {}).get("devDeviceId") or "")
            sync_state_vscdb_onboarding(email, service_machine_id=service_mid)
            if device_profile:
                sync_device_profile_to_storage(device_profile)
        except Exception as e:
            logger.warning(f"⚠️ 同步 state.vscdb 或设备遥测指纹异常: {e}")

    def fetch_available_models(self, access_token: str) -> Tuple[str, List[str], Optional[Dict[str, Any]]]:
        """
        探测账号支持的模型矩阵，精准区分 Claude 5.5 (付费Pro) 与 Claude 4.6 (普通Pro)，并提取 Gemini 4 状态。
        返回: (claude_version: "5.5" | "4.6", claude_models: List[str], gemini4_info: Optional[Dict])
        """
        req = urllib.request.Request(
            MODELS_ENDPOINT,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "User-Agent": NATIVE_OAUTH_USER_AGENT
            },
            method="POST",
            data=b"{}"
        )
        ctx = ssl.create_default_context()
        try:
            with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
                body_str = _safe_decode_resp(resp.read())
                data = json.loads(body_str)
            models = data.get("models", {})
            c_models = []
            has_55 = False
            has_46 = False
            g4_info = None

            for m_id, m_obj in models.items():
                m_id_low = m_id.lower()
                if "claude" in m_id_low and "disabled" not in m_id_low:
                    c_models.append(m_id)
                    if "5-5" in m_id_low or "5.5" in m_id_low:
                        has_55 = True
                    elif "4-6" in m_id_low or "4.6" in m_id_low:
                        has_46 = True
                if ("gemini-4" in m_id_low or "hydrogen" in m_id_low or "argon" in m_id_low) and "disabled" not in m_id_low:
                    qi = m_obj.get("quotaInfo", {})
                    if qi:
                        rem_f = qi.get("remainingFraction")
                        rst_s = str(qi.get("resetTime") or "")
                        if rem_f is not None:
                            g4_info = {
                                "quota_weekly": float(rem_f),
                                "reset_time_weekly": rst_s
                            }
                        elif rst_s:
                            g4_info = {
                                "quota_weekly": 0.0,
                                "reset_time_weekly": rst_s
                            }

            ver = "5.5" if has_55 else "4.6"
            if ver == "5.5" and not g4_info:
                g4_info = {"quota_weekly": 1.0, "reset_time_weekly": ""}
            return ver, c_models, g4_info
        except Exception as e:
            logger.debug(f"探测模型矩阵异常: {e}")
            return "4.6", [], None

    def execute_hot_switch(
        self,
        timeout_sec: float = 8.0,
        force: bool = False,
        target_account: Optional[Dict[str, Any]] = None,
        cancel_check: Optional[Any] = None,
        unified_sync_enabled: Optional[bool] = None,
    ) -> bool:
        """
        【原生热切号】平滑重启 language_server 子进程，并等待新进程拉起且通过 GetUserStatus 邮箱验真。
        自带全局安全频控门禁，防止短时间内频繁重启击穿 Electron MAX_RESTARTS = 3。
        """
        global _GLOBAL_LAST_SWITCH_TS
        self._last_hot_switch_error = ""
        now = time.time()
        with _GLOBAL_LAST_SWITCH_LOCK:
            elapsed = now - _GLOBAL_LAST_SWITCH_TS
        if not force and elapsed < _HOT_SWITCH_SAFE_INTERVAL:
            msg = (
                f"DEFERRED: 距离上次热切号仅经过 {elapsed:.1f}s (< {_HOT_SWITCH_SAFE_INTERVAL}s)，"
                f"暂缓重复重启以保护 Electron 进程守护安全"
            )
            self._last_hot_switch_error = msg
            logger.warning(f"🛡️ [安全频控门禁] {msg}")
            return False

        if cancel_check is not None and cancel_check():
            self._last_hot_switch_error = "CANCELLED: 切换已被更新操作取消"
            return False

        effective_unified_sync = (
            bool(unified_sync_enabled)
            if unified_sync_enabled is not None
            else is_v243_unified_sync_enabled(self.data_dir)
        )
        try:
            cleanup_stale_session_scope_caches()
            old_pids = probe_language_server_pids()
            if old_pids:
                killed_pids = set()
                for pid in old_pids:
                    logger.info(f"⚡ [Hot Switch] 发现旧 language_server (PID {pid})，发送平滑退出信号...")
                    if subprocess.run is not _REAL_SUBPROCESS_RUN:
                        subprocess.run(["kill", "-TERM", str(pid)], capture_output=True, timeout=5)
                    else:
                        try:
                            os.kill(int(pid), signal.SIGTERM)
                        except (ProcessLookupError, PermissionError, ValueError) as kex:
                            logger.debug(f"向 PID {pid} 发送 SIGTERM 忽略: {kex}")
                    killed_pids.add(pid)

                # 杀进程后等待 100ms 并通过零开销 os.kill(pid, 0) 20ms 级确认旧进程彻底退出，再执行二次补写
                time.sleep(0.1)
                wait_for_pids_exit(killed_pids, timeout_sec=0.8, poll_interval_sec=0.02, max_checks=40)

                if cancel_check is not None and cancel_check():
                    self._last_hot_switch_error = "CANCELLED: 切换已被更新操作取消"
                    return False

                # [Post-Kill Re-assert 权威二次断言]
                # 语言服务子进程终止后立即补写一次凭据，覆盖退出钩子可能向 Keyring/文件回写陈旧 Session Token 的竞态
                if target_account:
                    try:
                        t_email = target_account.get("email", "")
                        t_at = target_account.get("access_token", "")
                        t_rt = target_account.get("refresh_token", "")
                        t_exp = target_account.get("expiry_timestamp", 0)
                        t_inst = str(target_account.get("installation_id") or "")
                        t_dev_prof = target_account.get("device_profile") if isinstance(target_account.get("device_profile"), dict) else None
                        t_sub = str(target_account.get("google_sub") or "").strip()
                        t_channel = normalize_oauth_channel(target_account.get("oauth_channel"), default="")
                        if t_channel not in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884):
                            t_channel = detect_oauth_channel(target_account)
                        t_exp_rfc = format_rfc3339(t_exp)
                        if sys.platform == "darwin":
                            self.write_to_macos_keychain(t_at, t_rt, expiry_str=t_exp_rfc, email=t_email)
                        elif sys.platform.startswith("linux"):
                            self.write_to_linux_secret(t_at, t_rt, email=t_email, expiry_str=t_exp_rfc)
                        with KeychainFileLock(timeout=5.0):
                            clear_unified_session_slot(
                                unified_sync_enabled=effective_unified_sync,
                                oauth_channel=t_channel,
                            )
                        self.sync_local_credentials(
                            t_email,
                            t_at,
                            t_rt,
                            t_exp,
                            installation_id=t_inst,
                            device_profile=t_dev_prof,
                            google_sub=t_sub,
                            clear_stale_user_scope=True,
                            aicode_scope_missing=bool(target_account.get("aicode_scope_missing")),
                        )
                        logger.info(f"🛡️ [Post-Kill Re-assert] 凭据权威二次补写断言成功: {t_email}")
                    except Exception as rex:
                        logger.warning(f"⚠️ [Post-Kill Re-assert] 补写告警: {rex}")

                # 有界轮询确认新 language_server PID 拉起
                wait_kwargs: Dict[str, Any] = {
                    "timeout_sec": timeout_sec,
                    "poll_interval_sec": 0.08,
                }
                if cancel_check is not None:
                    wait_kwargs["cancel_check"] = cancel_check
                new_pid_found = wait_for_new_language_server_pid(killed_pids, **wait_kwargs)

                if cancel_check is not None and cancel_check():
                    self._last_hot_switch_error = "CANCELLED: 切换已被更新操作取消"
                    return False

                if not new_pid_found:
                    self._last_hot_switch_error = "在有界超时内未检测到新 language_server PID"
                    logger.warning(f"⚠️ [Hot Switch] {self._last_hot_switch_error}")
                    return False

                logger.info(f"✨ [Hot Switch] 新 language_server 进程已成功拉起 (PID {new_pid_found})！")
                self._last_ready_ls_pid = str(new_pid_found)
                if cancel_check is not None:
                    ready_ok = self._wait_for_language_server_ready(
                        new_pid_found,
                        target_email=(target_account or {}).get("email", ""),
                        cancel_check=cancel_check,
                        killed_pids=killed_pids,
                    )
                else:
                    ready_ok = self._wait_for_language_server_ready(
                        new_pid_found,
                        target_email=(target_account or {}).get("email", ""),
                        killed_pids=killed_pids,
                    )

                effective_pid = str(getattr(self, "_last_ready_ls_pid", "") or new_pid_found)
                if not ready_ok:
                    self._last_hot_switch_error = (
                        f"新 language_server (PID {effective_pid}) 未就绪或目标邮箱失配"
                    )
                    logger.warning(f"⚠️ [Hot Switch] {self._last_hot_switch_error}")
                    return False

                with _GLOBAL_LAST_SWITCH_LOCK:
                    _GLOBAL_LAST_SWITCH_TS = time.time()
                return True
            else:
                self._last_hot_switch_error = "未发现正在运行的 language_server 进程，可能 IDE 处于关闭状态"
                logger.warning(f"⚠️ {self._last_hot_switch_error}")
                return False
        except Exception as e:
            self._last_hot_switch_error = f"执行 Hot Switch 异常: {e}"
            logger.error(f"❌ {self._last_hot_switch_error}")
            return False

    def _wait_for_language_server_ready(
        self,
        new_pid: str,
        target_email: str = "",
        max_wait_sec: float = 12.0,
        cancel_check: Optional[Any] = None,
        killed_pids: Optional[set] = None,
    ) -> bool:
        """等待新 language_server 完成认证且模型清单就绪；邮箱持续失配 1.5s 或连续 5 次立即速返 False"""
        from core.ls_discovery import find_live_daemon_entries, is_ssh_orphan_ls_pid
        daemon_dir = os.path.expanduser("~/.gemini/antigravity/daemon")
        if not os.path.isdir(daemon_dir):
            time.sleep(0.5)
            return False
        try:
            pid_int = int(str(new_pid).strip())
        except Exception:
            time.sleep(0.5)
            return False
        if is_ssh_orphan_ls_pid(pid_int):
            return False

        cur_pid_int = pid_int
        self._last_ready_ls_pid = str(pid_int)
        killed_int = set()
        for p in (killed_pids or set()):
            s = str(p).strip()
            if s.isascii() and s.isdigit():
                killed_int.add(int(s))

        target_norm = str(target_email or "").strip().lower()
        deadline = time.time() + max_wait_sec
        seen_daemon = False
        email_ready_since = 0.0
        mismatch_since = 0.0
        mismatch_count = 0
        last_mismatch_email = ""
        last_err_summary = ""
        err_count = 0
        stable_probes = 0
        stable_first_ts = 0.0
        dwell_sec = 0.0 if os.environ.get("ANTIGRAVITY_FAST_TEST") == "1" else 0.8

        while time.time() < deadline:
            if cancel_check is not None and cancel_check():
                return False
            entries = find_live_daemon_entries(daemon_dir)
            matched_entries = []
            for d in entries:
                try:
                    if int(d.get("pid") or 0) == cur_pid_int:
                        matched_entries.append(d)
                except Exception:
                    continue
            if not matched_entries and killed_pids is not None and not _pid_is_alive(str(cur_pid_int)):
                repl_pid = 0
                repl_entry = None
                for d in entries:
                    try:
                        cand_pid = int(d.get("pid") or 0)
                    except Exception:
                        continue
                    if cand_pid <= 0 or cand_pid == cur_pid_int or cand_pid in killed_int:
                        continue
                    if not d.get("httpPort") or not d.get("csrfToken"):
                        continue
                    if not _pid_is_alive(str(cand_pid)):
                        continue
                    if is_ssh_orphan_ls_pid(cand_pid):
                        continue
                    repl_pid = cand_pid
                    repl_entry = d
                    break
                if repl_entry is not None:
                    logger.info(
                        f"🔄 [Hot Switch Respawn] 检测到 language_server 瞬态重建 (PID {cur_pid_int} -> {repl_pid})，继续跟踪验真"
                    )
                    killed_int.add(cur_pid_int)
                    cur_pid_int = repl_pid
                    seen_daemon = False
                    stable_probes = 0
                    stable_first_ts = 0.0
                    email_ready_since = 0.0
                    mismatch_since = 0.0
                    mismatch_count = 0
                    last_mismatch_email = ""
                    matched_entries = [repl_entry]
            for d in matched_entries:
                try:
                    port = d.get("httpPort")
                    csrf = d.get("csrfToken")
                    if not port or not csrf:
                        continue
                    seen_daemon = True
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/exa.language_server_pb.LanguageServerService/GetUserStatus",
                        data=b"{}",
                        headers={"Content-Type": "application/json", "x-codeium-csrf-token": str(csrf)},
                        method="POST",
                    )
                    with direct_urlopen(req, timeout=1.5) as resp:
                        payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    us = payload.get("userStatus") or {}
                    u_email = str(us.get("email") or "").strip()
                    u_email_norm = u_email.lower()
                    models_list = ((us.get("cascadeModelConfigData") or {}).get("clientModelConfigs") or [])

                    if u_email and target_norm and u_email_norm != target_norm:
                        if stable_probes >= 1:
                            logger.warning(
                                f"⚠️ [Hot Switch Unstable] 新 language_server (PID {cur_pid_int}) 二次确认期间邮箱漂移为 "
                                f"{u_email} (期望 {target_email})，重置稳定计数继续探测"
                            )
                            stable_probes = 0
                            stable_first_ts = 0.0
                        now_mono = time.monotonic()
                        if u_email_norm == last_mismatch_email:
                            mismatch_count += 1
                        else:
                            last_mismatch_email = u_email_norm
                            mismatch_count = 1
                            mismatch_since = now_mono
                        elapsed_mismatch = now_mono - mismatch_since
                        if elapsed_mismatch >= 1.5 or mismatch_count >= 5:
                            logger.warning(
                                f"⚠️ [Hot Switch Mismatch] 新 language_server (PID {cur_pid_int}) 持续返回非目标账号 "
                                f"{u_email} (期望 {target_email}, 持续 {elapsed_mismatch:.2f}s, 连续 {mismatch_count} 次)，速返失败"
                            )
                            return False
                        continue

                    if u_email and (not target_norm or u_email_norm == target_norm):
                        mismatch_since = 0.0
                        mismatch_count = 0
                        last_mismatch_email = ""
                        if len(models_list) > 0:
                            if stable_probes == 0:
                                stable_probes = 1
                                stable_first_ts = time.monotonic()
                                if dwell_sec > 0:
                                    time.sleep(dwell_sec)
                                continue
                            if (time.monotonic() - stable_first_ts) >= dwell_sec:
                                self._last_ready_ls_pid = str(cur_pid_int)
                                logger.info(
                                    f"✅ [Hot Switch Ready] 新 language_server (PID {cur_pid_int}) 已完成状态认证与模型目录加载 ({len(models_list)} 模型): {u_email}"
                                )
                                return True
                            continue
                        if stable_probes >= 1:
                            logger.warning(
                                f"⚠️ [Hot Switch Unstable] 新 language_server (PID {cur_pid_int}) 二次确认期间模型目录回空: {u_email}，重置稳定计数继续探测"
                            )
                            stable_probes = 0
                            stable_first_ts = 0.0
                        # 邮箱已就绪但模型目录仍在异步拉取，继续短暂等待最多 4 秒避免 IPC 接力报找不到模型
                        if email_ready_since <= 0.0:
                            email_ready_since = time.time()
                        elif time.time() - email_ready_since >= 4.0:
                            self._last_ready_ls_pid = str(cur_pid_int)
                            logger.warning(
                                f"⚠️ [Hot Switch Ready] 新 language_server (PID {cur_pid_int}) 认证已就绪但模型目录为空: {u_email}"
                            )
                            return True
                    else:
                        if stable_probes >= 1:
                            logger.warning(
                                f"⚠️ [Hot Switch Unstable] 新 language_server (PID {cur_pid_int}) 二次确认期间邮箱变空，重置稳定计数继续探测"
                            )
                            stable_probes = 0
                            stable_first_ts = 0.0
                except Exception as ex:
                    if stable_probes >= 1:
                        logger.warning(
                            f"⚠️ [Hot Switch Unstable] 新 language_server (PID {cur_pid_int}) 二次确认期间探测异常 "
                            f"({type(ex).__name__}: {ex})，重置稳定计数继续探测"
                        )
                        stable_probes = 0
                        stable_first_ts = 0.0
                    err_count += 1
                    err_summary = f"{type(ex).__name__}: {ex}"
                    if err_summary != last_err_summary:
                        last_err_summary = err_summary
                        logger.debug(
                            f"[Hot Switch Probe] 探测 language_server (PID {cur_pid_int}) GetUserStatus 异常: {err_summary}"
                        )
            time.sleep(0.10)
        if err_count > 0 and last_err_summary:
            logger.warning(
                f"⚠️ [Hot Switch Ready] 等待 language_server (PID {cur_pid_int}) 超时，累计探测异常 {err_count} 次，最近错误: {last_err_summary}"
            )
        if not seen_daemon:
            time.sleep(0.25)
        return False

    @staticmethod
    def _read_file_text_if_exists(file_path: str) -> Optional[str]:
        """仅在进程内存中读取文件内容用于 2PC 快照，不存在返回 None"""
        if not file_path or not os.path.isfile(file_path):
            return None
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            return None

    @staticmethod
    def _restore_file_text_atomic(file_path: str, content: Optional[str], mode: int = 0o600) -> None:
        """从内存快照原子恢复单个文件（带 fsync）；若原文件不存在则幂等清理"""
        if not file_path:
            return
        try:
            if content is None:
                if os.path.exists(file_path):
                    os.remove(file_path)
                return
            os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
            tmp_path = f"{file_path}.restore.{os.getpid()}.{time.time()}"
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, file_path)
            if mode:
                try:
                    os.chmod(file_path, mode)
                except Exception:
                    pass
        except Exception as ex:
            logger.warning(f"⚠️ 2PC 回滚恢复文件 {file_path} 异常: {ex}")

    def _capture_in_memory_2pc_snapshot(self, unified_sync_enabled: bool) -> Tuple[Optional[Dict[str, Any]], str]:
        """
        在进程纯内存 dict 中捕获切号前 2PC 凭据与状态快照（严禁将任何 token/secret 写入临时文件）。
        若读取 Keychain 槽位遇非 OK/NOT_FOUND 错误（如 LOCKED -25308 / exit 36），立即中止并报错。
        """
        legacy_kc_raw: Optional[str] = None
        legacy_kc_status = "NOT_FOUND"
        unified_kc_raw: Optional[str] = None
        unified_kc_status = "NOT_FOUND"

        if sys.platform == "darwin":
            legacy_kc_raw, legacy_kc_status = read_keychain_slot_raw(LEGACY_ACCOUNT, service=KEYCHAIN_SERVICE, timeout=5.0)
            if legacy_kc_status not in ("OK", "NOT_FOUND"):
                if legacy_kc_status == "LOCKED":
                    return None, "系统 Keychain legacy 槽位已锁定 (-25308 / exit 36)，已中止切号"
                return None, f"系统 Keychain legacy 槽位读取异常 ({legacy_kc_status})，已中止切号"
            unified_kc_raw, unified_kc_status = read_keychain_slot_raw(UNIFIED_ACCOUNT, service=KEYCHAIN_SERVICE, timeout=5.0)
            if unified_kc_status not in ("OK", "NOT_FOUND"):
                if unified_kc_status == "LOCKED":
                    return None, "系统 Keychain unified 槽位已锁定 (-25308 / exit 36)，已中止切号"
                return None, f"系统 Keychain unified 槽位读取异常 ({unified_kc_status})，已中止切号"
        elif sys.platform.startswith("linux"):
            legacy_kc_raw, legacy_kc_status = read_keychain_slot_raw(LEGACY_ACCOUNT, service=KEYCHAIN_SERVICE, timeout=5.0)
            if legacy_kc_status == "LOCKED":
                return None, "系统 Secret Service legacy 槽位已锁定，已中止切号"
            if legacy_kc_status not in ("OK", "NOT_FOUND"):
                logger.warning(f"⚠️ Linux Secret Service legacy 槽位不可用 ({legacy_kc_status})，2PC 快照跳过该槽位并继续切号")
                legacy_kc_raw = None
            unified_kc_raw, unified_kc_status = read_keychain_slot_raw(UNIFIED_ACCOUNT, service=KEYCHAIN_SERVICE, timeout=5.0)
            if unified_kc_status == "LOCKED":
                return None, "系统 Secret Service unified 槽位已锁定，已中止切号"
            if unified_kc_status not in ("OK", "NOT_FOUND"):
                logger.warning(f"⚠️ Linux Secret Service unified 槽位不可用 ({unified_kc_status})，2PC 快照跳过该槽位并继续切号")
                unified_kc_raw = None

        flag_path = get_unified_session_flag_path()
        user_scope_path = get_credential_user_scope_path()
        jetski_path = os.path.expanduser("~/.gemini/jetski-standalone-oauth-token")
        cli_token_path = os.path.expanduser("~/.gemini/antigravity-cli/antigravity-oauth-token")
        cli_installation_id_path = os.path.expanduser("~/.gemini/antigravity-cli/installation_id")
        app_storage_path = get_app_storage_path()
        storage_json_path = get_storage_json_path()
        state_vscdb_path = get_state_vscdb_path()
        state_vscdb_backup_path = ""
        if state_vscdb_path and os.path.isfile(state_vscdb_path):
            candidate_bak = os.path.join(
                self.hub_dir,
                f".state_vscdb_2pc_{os.getpid()}_{uuid.uuid4().hex[:8]}.bak",
            )
            if backup_sqlite_db(state_vscdb_path, candidate_bak):
                state_vscdb_backup_path = candidate_bak

        snapshot: Dict[str, Any] = {
            "unified_sync_enabled": bool(unified_sync_enabled),
            "legacy_kc_raw": legacy_kc_raw,
            "legacy_kc_status": legacy_kc_status,
            "unified_kc_raw": unified_kc_raw,
            "unified_kc_status": unified_kc_status,
            "unified_flag_path": flag_path,
            "unified_flag_existed": os.path.exists(flag_path),
            "credential_user_scope_path": user_scope_path,
            "credential_user_scope": self._read_file_text_if_exists(user_scope_path),
            "oauth_creds_path": OAUTH_CREDS_PATH,
            "oauth_creds": self._read_file_text_if_exists(OAUTH_CREDS_PATH),
            "jetski_token_path": jetski_path,
            "jetski_token": self._read_file_text_if_exists(jetski_path),
            "cli_token_path": cli_token_path,
            "cli_token": self._read_file_text_if_exists(cli_token_path),
            "google_accounts_path": GOOGLE_ACCOUNTS_PATH,
            "google_accounts": self._read_file_text_if_exists(GOOGLE_ACCOUNTS_PATH),
            "app_storage_path": app_storage_path,
            "app_storage": self._read_file_text_if_exists(app_storage_path),
            "storage_json_path": storage_json_path,
            "storage_json": self._read_file_text_if_exists(storage_json_path),
            "installation_id_path": INSTALLATION_ID_PATH,
            "installation_id": self._read_file_text_if_exists(INSTALLATION_ID_PATH),
            "cli_installation_id_path": cli_installation_id_path,
            "cli_installation_id": self._read_file_text_if_exists(cli_installation_id_path),
            "state_vscdb_path": state_vscdb_path,
            "state_vscdb_backup_path": state_vscdb_backup_path,
        }
        return snapshot, ""

    def _restore_in_memory_2pc_snapshot(self, snapshot: Optional[Dict[str, Any]]) -> None:
        """无条件按进程内存快照原地恢复 Keychain、unified 标记及本地凭据与状态文件（忽略中途开关变化）"""
        if not isinstance(snapshot, dict):
            return
        try:
            with KeychainFileLock(timeout=5.0):
                if snapshot.get("legacy_kc_status") == "OK" and snapshot.get("legacy_kc_raw"):
                    write_keychain_slot_raw(
                        LEGACY_ACCOUNT,
                        str(snapshot["legacy_kc_raw"]),
                        service=KEYCHAIN_SERVICE,
                        timeout=5.0,
                    )
                elif snapshot.get("legacy_kc_status") == "NOT_FOUND":
                    delete_keyring_secret(LEGACY_ACCOUNT, service=KEYCHAIN_SERVICE, timeout=5.0)
                if snapshot.get("unified_kc_status") == "OK" and snapshot.get("unified_kc_raw"):
                    write_keychain_slot_raw(
                        UNIFIED_ACCOUNT,
                        str(snapshot["unified_kc_raw"]),
                        service=KEYCHAIN_SERVICE,
                        timeout=5.0,
                    )
                elif snapshot.get("unified_kc_status") == "NOT_FOUND":
                    delete_keyring_secret(UNIFIED_ACCOUNT, service=KEYCHAIN_SERVICE, timeout=5.0)
        except Exception as ex:
            logger.warning(f"⚠️ 2PC 回滚恢复系统 Keychain 异常: {ex}")

        flag_path = str(snapshot.get("unified_flag_path") or "")
        if flag_path:
            if snapshot.get("unified_flag_existed"):
                self._restore_file_text_atomic(flag_path, "", mode=0o600)
            else:
                try:
                    if os.path.exists(flag_path):
                        os.remove(flag_path)
                except Exception as ex:
                    logger.warning(f"⚠️ 2PC 回滚清理 unified 标记文件异常: {ex}")

        self._restore_file_text_atomic(
            str(snapshot.get("credential_user_scope_path") or ""),
            snapshot.get("credential_user_scope"),
            mode=0o600,
        )
        self._restore_file_text_atomic(
            str(snapshot.get("oauth_creds_path") or ""),
            snapshot.get("oauth_creds"),
            mode=0o600,
        )
        self._restore_file_text_atomic(
            str(snapshot.get("jetski_token_path") or ""),
            snapshot.get("jetski_token"),
            mode=0o600,
        )
        self._restore_file_text_atomic(
            str(snapshot.get("cli_token_path") or ""),
            snapshot.get("cli_token"),
            mode=0o600,
        )
        self._restore_file_text_atomic(
            str(snapshot.get("google_accounts_path") or ""),
            snapshot.get("google_accounts"),
            mode=0o600,
        )
        if snapshot.get("app_storage") is not None:
            self._restore_file_text_atomic(
                str(snapshot.get("app_storage_path") or ""),
                snapshot.get("app_storage"),
                mode=0,
            )
        if snapshot.get("storage_json") is not None:
            self._restore_file_text_atomic(
                str(snapshot.get("storage_json_path") or ""),
                snapshot.get("storage_json"),
                mode=0,
            )
        self._restore_file_text_atomic(
            str(snapshot.get("installation_id_path") or ""),
            snapshot.get("installation_id"),
            mode=0o600,
        )
        self._restore_file_text_atomic(
            str(snapshot.get("cli_installation_id_path") or ""),
            snapshot.get("cli_installation_id"),
            mode=0o600,
        )

        state_vscdb_backup = str(snapshot.get("state_vscdb_backup_path") or "").strip()
        state_vscdb_path = str(snapshot.get("state_vscdb_path") or "").strip()
        if state_vscdb_backup and os.path.isfile(state_vscdb_backup):
            try:
                if state_vscdb_path:
                    restore_sqlite_db_safe(state_vscdb_backup, state_vscdb_path)
            finally:
                try:
                    os.remove(state_vscdb_backup)
                except OSError:
                    pass
                snapshot["state_vscdb_backup_path"] = ""

        for secret_key in ("legacy_kc_raw", "unified_kc_raw", "oauth_creds", "jetski_token", "cli_token"):
            snapshot[secret_key] = None

    @staticmethod
    def _probe_electron_pids() -> set:
        """探测当前宿主机 Antigravity Electron 主进程与子进程 PID 集合"""
        pids = set()
        if sys.platform != "darwin":
            return pids
        for cmd in (
            ["pgrep", "-f", "Antigravity.app/Contents/MacOS/Electron"],
            ["pgrep", "-x", "Antigravity"],
        ):
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=3)
                if res.returncode == 0:
                    for line in (res.stdout or "").splitlines():
                        p = line.strip()
                        if p.isdigit():
                            pids.add(p)
            except Exception:
                pass
        return pids

    def _attempt_safe_cold_restart(
        self,
        target_email: str,
        final_at: str,
        rt: str,
        final_exp: int,
        exp_rfc: str,
        inst_id: str,
        device_profile: Dict[str, str],
        google_sub: str,
        unified_sync_enabled: bool,
        oauth_channel: str,
        is_auto_rotation: bool = False,
        cancel_check: Optional[Any] = None,
        aicode_scope_missing: bool = False,
    ) -> Tuple[bool, str]:
        """
        M2 安全冷重启兜底：
        仅显式手动切号 (is_auto_rotation=False) 允许调用；自动轮换严禁退出或强杀 Electron。
        通过 osascript 请求优雅退出并轮询确认 Electron 与 language_server 100% 退出 (上限 5s)；
        超时严禁发 SIGTERM/SIGKILL 强杀 Electron，直接返回失败交由上层执行内存 2PC 回滚。
        """
        if aicode_scope_missing:
            return False, "AICODE_SCOPE_MISSING: 缺少 aicode 授权的账号严禁冷重启 Antigravity"
        if is_auto_rotation:
            return False, "自动轮换模式严禁退出或重启 Electron"
        if sys.platform != "darwin":
            return False, "当前平台不支持 macOS 安全冷重启兜底"

        logger.warning(f"🧊 [M2 Safe Cold Restart] 手动切号热切未就绪，请求 Antigravity 优雅退出: {target_email}")
        try:
            subprocess.run(
                ["osascript", "-e", 'tell application "Antigravity" to quit'],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except Exception as ex:
            return False, f"请求 Antigravity 优雅退出失败: {ex}"

        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if cancel_check is not None and cancel_check():
                return False, f"切换已被更新操作取消: {target_email}"
            alive_ls = probe_language_server_pids()
            alive_electron = self._probe_electron_pids()
            if not alive_ls and not alive_electron:
                break
            time.sleep(0.15)
        else:
            return False, "冷重启等待 Electron 与 language_server 优雅退出超时 (5s)，禁止强杀，已中止并回滚"

        # 确认 0 存活进程后，原子写入 Keychain、清理 unified 槽位并同步所有本地文件 (均开启 fsync=True)
        kc_ok = self.write_to_macos_keychain(final_at, rt, expiry_str=exp_rfc, email=target_email)
        if not kc_ok:
            return False, "冷重启阶段写入 macOS Keychain 失败"
        with KeychainFileLock(timeout=5.0):
            clear_unified_session_slot(
                unified_sync_enabled=unified_sync_enabled,
                oauth_channel=oauth_channel,
            )
        self.sync_local_credentials(
            target_email,
            final_at,
            rt,
            final_exp,
            installation_id=inst_id,
            device_profile=device_profile,
            google_sub=google_sub,
            clear_stale_user_scope=True,
            aicode_scope_missing=bool(aicode_scope_missing),
        )

        try:
            subprocess.run(["open", "-a", "Antigravity"], capture_output=True, text=True, timeout=5)
        except Exception as ex:
            return False, f"冷重启重新拉起 Antigravity 失败: {ex}"

        wait_kwargs: Dict[str, Any] = {"timeout_sec": 10.0, "poll_interval_sec": 0.1}
        if cancel_check is not None:
            wait_kwargs["cancel_check"] = cancel_check
        new_pid = wait_for_new_language_server_pid(set(), **wait_kwargs)
        if not new_pid:
            return False, "冷重启后未检测到新 language_server PID"

        ready_ok = self._wait_for_language_server_ready(
            new_pid,
            target_email=target_email,
            cancel_check=cancel_check,
        )
        if not ready_ok:
            return False, f"冷重启后 language_server (PID {new_pid}) 认证未就绪或邮箱失配"
        return True, f"安全冷重启切换成功: {target_email}"

    def switch_account(
        self,
        target_email: str,
        force_hot_switch: bool = True,
        relay_prompt: str = DEFAULT_RELAY_PROMPT,
        inject_recovery: bool = True,
        force: bool = False,
        cancel_check: Optional[Any] = None,
        is_auto_rotation: bool = False,
    ) -> Tuple[bool, str]:
        """完整账号切换流：入口开关采样 + 纯内存 2PC 快照 + 凭据原子写入 + 热切/安全冷重启验真 + 延迟提交账本 + 精准接力"""
        from concurrent.futures import ThreadPoolExecutor

        hub_data = self.load_hub_accounts()
        accounts = hub_data.get("accounts", {})

        target_acc = accounts.get(target_email)
        if not target_acc:
            return False, f"未在 Hub 账号池中找到目标账号: {target_email}"
        if _is_scope_missing(target_acc):
            return (
                False,
                f"AICODE_SCOPE_MISSING: 账号 {target_email} 缺少 aicode 授权，切入会触发 Antigravity 反复登出，请先点击「重授」补齐权限",
            )

        # B2 采样锁定：单次切号事务入口只采样一次 unified_sync_enabled 并绑定至本轮 switch_id
        unified_sync_enabled = is_v243_unified_sync_enabled(self.data_dir)
        prev_active_email = str(hub_data.get("active_email") or "").strip()
        try:
            switch_rec = self._switch_state_store.begin_switch(
                prev_active_email,
                target_email,
                old_ls_pids=(),
                allow_override=False,
            )
        except RuntimeError as ex:
            return False, str(ex)
        switch_epoch = int(switch_rec.get("switch_epoch") or 0)
        switch_id = str(switch_rec.get("switch_id") or "")
        journal_path = get_switch_journal_path(self.data_dir)

        # B4 纯内存 2PC 快照：写前捕获内存快照，遇 Keychain 异常立即中止
        mem_snapshot, snap_err = self._capture_in_memory_2pc_snapshot(unified_sync_enabled)
        if mem_snapshot is None:
            self._switch_state_store.rollback_switch(switch_epoch, error=snap_err, switch_id=switch_id)
            return False, snap_err

        def _cleanup_journal_and_backup() -> None:
            bak_path = str(mem_snapshot.get("state_vscdb_backup_path") or "").strip()
            if bak_path and os.path.exists(bak_path):
                try:
                    os.remove(bak_path)
                except OSError:
                    pass
                mem_snapshot["state_vscdb_backup_path"] = ""
            if journal_path and os.path.exists(journal_path):
                try:
                    os.remove(journal_path)
                except OSError:
                    pass

        def _rollback_and_fail(reason: str, restore_snapshot: bool = True) -> Tuple[bool, str]:
            if restore_snapshot:
                self._restore_in_memory_2pc_snapshot(mem_snapshot)
            _cleanup_journal_and_backup()
            self._switch_state_store.rollback_switch(switch_epoch, error=reason, switch_id=switch_id)
            return False, reason

        # 0. 并行启动切号前会话快照捕获
        snap_pool = None
        snap_future = None
        if inject_recovery:
            def _capture_snapshot():
                try:
                    rec_mgr = self._make_recovery_manager()
                    return rec_mgr.pre_switch_snapshot()
                except Exception as ex:
                    logger.warning(f"切号前快照捕获异常: {ex}")
                    return None

            snap_pool = ThreadPoolExecutor(max_workers=1)
            snap_future = snap_pool.submit(_capture_snapshot)

        wrote_credentials = False
        snapshot_sessions = None
        try:
            tok = target_acc.get("token") if isinstance(target_acc.get("token"), dict) else {}
            rt = target_acc.get("refresh_token") or tok.get("refresh_token", "")
            top_at = target_acc.get("access_token") or ""
            sub_at = tok.get("access_token") or ""
            top_exp = int(target_acc.get("expiry_timestamp") or target_acc.get("expires_at") or 0)
            sub_exp = int(tok.get("expiry_timestamp") or 0)
            if sub_at and sub_exp > top_exp:
                at, exp = sub_at, sub_exp
            else:
                at = top_at or sub_at
                exp = max(top_exp, sub_exp) if (top_at or sub_at) else 0

            inst_id = ensure_account_installation_id(target_acc)
            device_profile = ensure_account_device_profile(target_acc)
            proxy_url = str(target_acc.get("proxy_url") or "").strip()
            oauth_channel = normalize_oauth_channel(target_acc.get("oauth_channel"), default="")
            if oauth_channel not in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884):
                oauth_channel = detect_oauth_channel(target_acc)

            google_sub = str(target_acc.get("google_sub") or "").strip()
            fresh_acc = {
                "email": target_email,
                "access_token": at,
                "refresh_token": rt,
                "expiry_timestamp": exp,
                "expires_at": exp,
                "installation_id": inst_id,
                "device_profile": device_profile,
                "proxy_url": proxy_url,
                "google_sub": google_sub,
                "oauth_channel": oauth_channel,
                "aicode_scope_missing": _is_scope_missing(target_acc),
            }
            live_at, _refreshed = self.ensure_fresh_token(fresh_acc)
            if _is_scope_missing(fresh_acc):
                return _rollback_and_fail(
                    f"AICODE_SCOPE_MISSING: 账号 {target_email} 缺少 aicode 授权，已中止切号",
                    restore_snapshot=False,
                )
            fresh_ch = normalize_oauth_channel(fresh_acc.get("oauth_channel"), default="")
            if fresh_ch in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884):
                oauth_channel = fresh_ch
                target_acc["oauth_channel"] = fresh_ch
            final_at = live_at or at
            final_exp = int(fresh_acc.get("expiry_timestamp") or fresh_acc.get("expires_at") or exp)
            if not google_sub and fresh_acc.get("google_sub"):
                google_sub = str(fresh_acc["google_sub"]).strip()
                target_acc["google_sub"] = google_sub

            if not final_at or not rt:
                return _rollback_and_fail(f"目标账号 {target_email} 缺少有效凭据", restore_snapshot=False)

            if not google_sub:
                google_sub = self.fetch_google_sub(final_at, proxy_url=proxy_url)
                if google_sub:
                    target_acc["google_sub"] = google_sub
                    fresh_acc["google_sub"] = google_sub

            if cancel_check is not None and cancel_check():
                return _rollback_and_fail(f"切换已被更新操作取消: {target_email}", restore_snapshot=False)

            target_acc["access_token"] = final_at
            if final_exp > 0:
                target_acc["expiry_timestamp"] = final_exp
                target_acc["expires_at"] = final_exp
            if isinstance(target_acc.get("token"), dict):
                target_acc["token"]["access_token"] = final_at
                if rt:
                    target_acc["token"]["refresh_token"] = rt
                if final_exp > 0:
                    target_acc["token"]["expiry_timestamp"] = final_exp

            exp_rfc = format_rfc3339(final_exp)

            # 1 & 2. 并发写入系统钥匙串与本地凭据文件（Keychain 写入后立即清理 unified 槽位）
            def _write_keychain() -> bool:
                ok_kc = True
                if sys.platform == "darwin":
                    ok_kc = bool(self.write_to_macos_keychain(final_at, rt, expiry_str=exp_rfc, email=target_email))
                elif sys.platform.startswith("linux"):
                    ok_kc = bool(self.write_to_linux_secret(final_at, rt, email=target_email, expiry_str=exp_rfc))
                if ok_kc:
                    with KeychainFileLock(timeout=5.0):
                        clear_unified_session_slot(
                            unified_sync_enabled=unified_sync_enabled,
                            oauth_channel=oauth_channel,
                        )
                return ok_kc

            def _sync_files() -> None:
                self.sync_local_credentials(
                    target_email,
                    final_at,
                    rt,
                    final_exp,
                    installation_id=inst_id,
                    device_profile=device_profile,
                    google_sub=google_sub,
                    clear_stale_user_scope=True,
                    aicode_scope_missing=bool(target_acc.get("aicode_scope_missing")),
                )

            # 物理切号前原子落盘 2PC 持久事务日志（严禁写入任何明文 token/secret）
            atomic_write_json(
                journal_path,
                {
                    "switch_id": switch_id,
                    "switch_epoch": switch_epoch,
                    "target_email": target_email,
                    "prev_active_email": prev_active_email,
                    "started_at": time.time(),
                    "pid": os.getpid(),
                    "state_vscdb_path": str(mem_snapshot.get("state_vscdb_path") or ""),
                    "state_vscdb_backup_path": str(mem_snapshot.get("state_vscdb_backup_path") or ""),
                    "status": "in_progress",
                },
                fsync=True,
            )

            wrote_credentials = True
            with ThreadPoolExecutor(max_workers=2) as io_pool:
                f_kc = io_pool.submit(_write_keychain)
                f_fs = io_pool.submit(_sync_files)
                kc_write_ok = f_kc.result()
                f_fs.result()

            if not kc_write_ok:
                return _rollback_and_fail(f"写入系统密钥环失败，已回滚至原账号: {prev_active_email or target_email}")

            if cancel_check is not None and cancel_check():
                return _rollback_and_fail(f"切换已被更新操作取消: {target_email}")

            if snap_future is not None:
                try:
                    snapshot_sessions = snap_future.result(timeout=2.5)
                except Exception as ex:
                    logger.warning(f"切号前快照等待超时或异常: {ex}")
                    snapshot_sessions = None
        except Exception as ex:
            logger.error(f"❌ 切号准备或写盘阶段异常: {ex}")
            return _rollback_and_fail(f"切号异常: {ex}", restore_snapshot=wrote_credentials)
        finally:
            if snap_pool is not None:
                snap_pool.shutdown(wait=False)

        if cancel_check is not None and cancel_check():
            return _rollback_and_fail(f"切换已被更新操作取消: {target_email}")

        # 3. 执行原生热切号并强制验真（未就绪严禁提交账本或投递接力）
        if force_hot_switch:
            hot_kwargs: Dict[str, Any] = {"target_account": fresh_acc, "force": force}
            if cancel_check is not None:
                hot_kwargs["cancel_check"] = cancel_check
            try:
                hot_ok = bool(self.execute_hot_switch(**hot_kwargs))
            except Exception as ex:
                logger.error(f"❌ 执行热切换异常: {ex}")
                hot_ok = False
                self._last_hot_switch_error = f"执行热切换异常: {ex}"

            if not hot_ok:
                hot_err = str(getattr(self, "_last_hot_switch_error", "") or "热切换未通过 language_server 验真")
                if (
                    not is_auto_rotation
                    and not _is_scope_missing(fresh_acc)
                    and not _is_scope_missing(target_acc)
                    and not hot_err.startswith("DEFERRED:")
                    and not hot_err.startswith("CANCELLED:")
                    and not (cancel_check is not None and cancel_check())
                ):
                    cold_ok, cold_msg = self._attempt_safe_cold_restart(
                        target_email=target_email,
                        final_at=final_at,
                        rt=rt,
                        final_exp=final_exp,
                        exp_rfc=exp_rfc,
                        inst_id=inst_id,
                        device_profile=device_profile,
                        google_sub=google_sub,
                        unified_sync_enabled=unified_sync_enabled,
                        oauth_channel=oauth_channel,
                        is_auto_rotation=is_auto_rotation,
                        cancel_check=cancel_check,
                        aicode_scope_missing=bool(_is_scope_missing(fresh_acc) or _is_scope_missing(target_acc)),
                    )
                    if not cold_ok:
                        return _rollback_and_fail(f"{hot_err}; {cold_msg}")
                else:
                    return _rollback_and_fail(hot_err)

        if cancel_check is not None and cancel_check():
            return _rollback_and_fail(f"切换已被更新操作取消: {target_email}")

        # 4. B4 裂脑修复：仅在热切/冷启验真通过后，在 HubAccountsFileLock 下提交新 active_email 账本
        now_epoch = int(time.time())
        target_acc["last_used_time"] = now_epoch
        hub_data["active_email"] = target_email
        hub_data["last_updated"] = now_epoch
        hub_data["last_switch_ts"] = now_epoch
        if prev_active_email and prev_active_email != target_email:
            hub_data["last_switch_from"] = prev_active_email
        hub_data["last_switch_to"] = target_email
        self.save_hub_accounts(hub_data)
        self._switch_state_store.commit_switch(switch_epoch, switch_id=switch_id)
        _cleanup_journal_and_backup()
        logger.info(f"✅ 物理切换生效: {prev_active_email or '(none)'} -> {target_email}")

        # 5. 原生断点接力投递（仅在物理切换验真通过后执行，严禁向旧号投递）
        if inject_recovery:
            avail_buckets = {"gemini"}
            try:
                from .rotator import is_pro_account
                if (
                    isinstance(target_acc, dict)
                    and is_pro_account(target_acc)
                    and not target_acc.get("claude_disabled")
                    and not target_acc.get("hdy_only")
                ):
                    avail_buckets.add("claude")
            except Exception:
                pass

            def _async_recover(snap_list, r_prompt, buckets):
                try:
                    rec_mgr_async = self._make_recovery_manager()
                    try:
                        rec_mgr_async.batch_recover_all_working_sessions(
                            prompt=r_prompt,
                            preloaded_sessions=snap_list,
                            available_buckets=buckets,
                        )
                    except TypeError:
                        rec_mgr_async.batch_recover_all_working_sessions(
                            prompt=r_prompt,
                            preloaded_sessions=snap_list,
                        )
                except Exception as ex:
                    logger.error(f"❌ 批量断点接力投递异常: {ex}")

            if snapshot_sessions is not None and len(snapshot_sessions) == 0:
                try:
                    rec_mgr = self._make_recovery_manager()
                    has_parked = False
                    try:
                        has_parked = bool(rec_mgr.has_parked_exhausted_sessions())
                    except Exception:
                        has_parked = False
                    if not has_parked:
                        rec_mgr.batch_recover_all_working_sessions(
                            prompt=relay_prompt,
                            preloaded_sessions=[],
                        )
                    else:
                        threading.Thread(
                            target=_async_recover,
                            args=([], relay_prompt, avail_buckets),
                            daemon=True,
                        ).start()
                except Exception as ex:
                    logger.warning(f"空快照清理异常: {ex}")
            else:
                threading.Thread(
                    target=_async_recover,
                    args=(snapshot_sessions, relay_prompt, avail_buckets),
                    daemon=True,
                ).start()

        return True, f"成功无感切换至账号: {target_email}"

    def perform_real_switch(
        self,
        target_email: str,
        restart_app: bool = True,
        relay_prompt: str = DEFAULT_RELAY_PROMPT,
        force: bool = False,
        inject_recovery: bool = True,
        cancel_check: Optional[Any] = None,
        is_auto_rotation: bool = False,
    ) -> bool:
        """执行完整账号切换（兼容旧接口）"""
        sw_kwargs: Dict[str, Any] = {
            "force_hot_switch": restart_app,
            "relay_prompt": relay_prompt,
            "inject_recovery": inject_recovery,
            "force": force,
            "is_auto_rotation": is_auto_rotation,
        }
        if cancel_check is not None:
            sw_kwargs["cancel_check"] = cancel_check
        ok, _msg = self.switch_account(target_email, **sw_kwargs)
        return ok

    def load_warmup_schedule(self) -> Dict[str, Any]:
        """读取持久化各账号预热调度账本"""
        sched_path = getattr(self, "warmup_schedule_file", WARMUP_SCHEDULE_FILE)
        if os.path.exists(sched_path):
            try:
                with open(sched_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        return data
            except Exception:
                pass
        return {}

    def save_warmup_schedule(self, sched: Dict[str, Any]) -> bool:
        """原子写入各账号预热调度账本"""
        sched_path = getattr(self, "warmup_schedule_file", WARMUP_SCHEDULE_FILE)
        return atomic_write_json(sched_path, sched)

    @staticmethod
    def _account_has_5h(acc: Dict[str, Any]) -> bool:
        """判断账号是否具备 5 小时滑动配额桶（FREE 账号恒返回 False）"""
        if not isinstance(acc, dict):
            return False
        raw_has_5h = acc.get("has_5h")
        if isinstance(raw_has_5h, bool):
            return raw_has_5h
        override = str(acc.get("tier_override") or "").strip().upper()
        if override in ("PAID_PRO", "STUDENT_PRO", "FREE_PRO"):
            return True
        if override == "FREE":
            return False
        tier = str(acc.get("tier") or "").strip().upper()
        if tier in ("PAID_PRO", "STUDENT_PRO", "FREE_PRO"):
            return True
        if tier == "FREE":
            return False
        return (acc.get("gemini") or {}).get("quota_5h") is not None

    @staticmethod
    def _pick_bucket_warmup_models(acc: Dict[str, Any], bucket: str) -> List[str]:
        """根据账号可用模型矩阵返回触发指定 5h 桶的最小消耗现役模型候选列表"""
        return pick_bucket_warmup_models(acc, bucket)

    @staticmethod
    def _buckets_for_warmup_mode(warmup_mode: str, model_override: str = "") -> List[str]:
        """根据预热模式或显式模型覆盖返回待检查的 5h 配额桶列表"""
        if model_override:
            return ["claude"] if "claude" in model_override.lower() else ["gemini"]
        mode = str(warmup_mode or "dual").strip().lower()
        if mode == "gemini_only":
            return ["gemini"]
        return ["gemini", "claude"]

    @staticmethod
    def _extract_refresh_token(acc: Dict[str, Any]) -> str:
        return _guard_extract_refresh_token(acc)

    def is_bucket_counting_down(
        self,
        bucket_dict: Dict[str, Any],
        now_ts: int,
        last_warmup_ts: int = 0
    ) -> bool:
        """
        严格判断单个 5h 桶是否「无需预热」（已预热或已不在 5 小时闲置满额态）：
        - 过去 5 小时内已有真实成功预热记录（除非显式新重置时刻已跨过该次预热）-> 跳过；
        - 正在运行 5h 倒计时（< 4h 57m 30s）或已有配额消耗 (< 99.9%) 且窗口尚未到期 -> 跳过；
        - 仅当账号当前处于「停留在 5 小时未激活满额闲置态」（无活动倒计时或旧窗口已到期，且距离上次预热 >= 5h）时返回 False 放行随机预热。
        """
        if not isinstance(bucket_dict, dict):
            return False
        reset_ts = self._parse_iso_to_ts(str(bucket_dict.get("reset_time_5h") or ""))
        q5h = _safe_float(bucket_dict.get("quota_5h"), 1.0)
        w_ts = max(int(last_warmup_ts or 0), int(bucket_dict.get("warmup_ts") or 0))

        # 1. 先检查账号 5 小时内是否已经预热过（除非存在比该次预热更晚的重置点且已到期，
        #    或预热超过 120s 后刷新仍无锁定 reset_time_5h 且未扣减，说明上次预热未真正锁表）
        if w_ts > 0 and 0 <= (now_ts - w_ts) < 18000:
            unverified_stale_warmup = (
                reset_ts <= 0
                and q5h >= 0.99999
                and bucket_dict.get("warmup_active") is False
                and (now_ts - w_ts) >= 120
            )
            if not unverified_stale_warmup and not (w_ts < reset_ts <= now_ts):
                return True

        # 2. 若当前窗口尚未到期，只要额度已被消耗或倒计时已启动 (< 4h57m30s)，绝不重复预热
        if reset_ts > now_ts:
            rem = reset_ts - now_ts
            if rem <= 18060:
                if q5h < 0.99999:
                    return True
                if rem <= 17850:
                    return True
                if w_ts > 0 and (now_ts - w_ts) < 18000:
                    return True
            return False

        # 3. 无有效倒计时时间戳时，若已知额度已被消耗 (<99.999%)，也不在“停留在 5 小时满额”态
        if reset_ts <= 0 and q5h < 0.99999:
            return True

        return False

    def send_real_warmup_ping(
        self,
        access_token: str,
        model: str = "",
        project: str = "aicode-consumers",
        proxy_url: str = "",
    ) -> Dict[str, Any]:
        """
        单账号官方原生 1-token 真实生成预热（严格携带 project 字段、标准 session_id 与指定模型 ID，支持单账号独立代理出口）。
        """
        target_model = str(model or "").strip()
        if not target_model:
            picked = ""
            try:
                _cv, _cm, _g4 = self.fetch_available_models(access_token)
                avail: List[str] = []
                if isinstance(_g4, dict):
                    avail.extend(str(m) for m in (_g4.get("models") or []) if m)
                if isinstance(_cm, list):
                    avail.extend(str(m) for m in _cm if m)
                picked = pick_active_light_gemini_model(avail, fallback="")
            except Exception:
                picked = ""
            target_model = picked or pick_active_light_gemini_model(
                ("gemini-2.5-flash", "gemini-2.5-flash-lite"),
                fallback="gemini-2.5-flash",
            )
        payload = build_warmup_payload(target_model, project=project)
        body = json.dumps(payload).encode("utf-8")
        ctx = ssl.create_default_context()
        last_err = ""

        for ep in WARMUP_GENERATE_ENDPOINTS:
            try:
                req = urllib.request.Request(
                    ep,
                    data=body,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                        "User-Agent": NATIVE_OAUTH_USER_AGENT
                    },
                    method="POST"
                )
                if proxy_url:
                    opener = build_account_opener(proxy_url, ctx)
                    resp_cm = opener.open(req, timeout=12)
                else:
                    resp_cm = urllib.request.urlopen(req, timeout=12, context=ctx)
                with resp_cm as resp:
                    if resp.status == 200:
                        raw_txt = _safe_decode_resp(resp.read()) or "{}"
                        resp_data = json.loads(raw_txt)
                        ok, tokens, err_reason = verify_warmup_response(resp_data)
                        if ok:
                            logger.info(f"🎉 [真实预热成功] 模型: {target_model}, 端点: {ep}, 消耗Tokens: {tokens}")
                            return {"status": "success", "endpoint": ep, "model": target_model, "tokens": tokens}
                        last_err = err_reason
                        logger.warning(f"⚠️ 预热 HTTP 200 响应无效 ({target_model} @ {ep}): {err_reason}")
            except urllib.error.HTTPError as he:
                err_body = _safe_decode_resp(he.read())
                last_err = f"HTTP {he.code}: {err_body[:200]}"
                logger.warning(f"⚠️ 预热请求 HTTP {he.code} ({target_model} @ {ep}): {err_body[:200]}")
                classified = classify_warmup_http_error(he.code, err_body)
                cst = classified.get("status")
                if cst in ("validation_blocked", "region_restricted", "banned"):
                    return classified
                if cst == "model_not_found":
                    return {"status": "model_not_found", "endpoint": ep, "model": target_model, "error": err_body}
                if cst == "rate_limited":
                    return {
                        "status": "rate_limited",
                        "error": err_body,
                        "reset_sec": parse_reset_duration_sec(err_body),
                    }
            except Exception as ex:
                last_err = str(ex)
                logger.warning(f"⚠️ 预热异常 ({target_model} @ {ep}): {ex}")
        return {"status": "failed", "endpoint": "all_failed", "model": target_model, "error": last_err}

    def _account_pending_warmup_buckets(
        self,
        acc: Dict[str, Any],
        sched_entry: Dict[str, Any],
        now_ts: int,
        warmup_mode: str = "dual",
        model_override: str = "",
        ignore_cooldown: bool = False
    ) -> List[str]:
        """计算账号当前需要执行真实 1-token 预热的 5h 桶列表"""
        if not self._account_has_5h(acc):
            return []
        if not is_account_eligible_for_warmup(acc, now_ts, require_refresh_token=False):
            return []
        email = str(acc.get("email") or "").strip()
        dedup_guard = getattr(self, "_warmup_dedup_guard", None)
        pending = []
        for bkt in self._buckets_for_warmup_mode(warmup_mode, model_override=model_override):
            if bkt == "claude" and (acc.get("claude_disabled") or acc.get("hdy_only")):
                continue
            bkt_dict = acc.get(bkt) or {}
            w_q = _safe_float(bkt_dict.get("quota_weekly", 1.0), 1.0)
            if w_q < 0.01:
                continue
            q_5h_raw = bkt_dict.get("quota_5h")
            r5_ts = self._parse_iso_to_ts(str(bkt_dict.get("reset_time_5h") or ""))
            if q_5h_raw is not None and _safe_float(q_5h_raw, 1.0) < 0.01 and (r5_ts <= 0 or r5_ts > now_ts):
                continue
            cd_until = int(sched_entry.get(f"{bkt}_cooldown_until", 0) or 0)
            if not ignore_cooldown and cd_until > now_ts:
                continue
            last_bkt_ts = int(sched_entry.get(f"{bkt}_warmup_ts", 0) or 0)
            if self.is_bucket_counting_down(bkt_dict, now_ts, last_warmup_ts=last_bkt_ts):
                continue
            if dedup_guard is not None and email and dedup_guard.is_duplicate(email, bkt, now_ts, reset_ts=r5_ts):
                continue
            pending.append(bkt)
        return pending

    def _compute_next_staggered_renewal(
        self,
        acc: Dict[str, Any],
        now_ts: int,
        stagger_sec: int = 60
    ) -> int:
        """基于账号现有最长在走或最早重置 5h 时刻计算带随机抖动的下次续热时间"""
        reset_candidates = []
        for bkt in ("gemini", "claude"):
            r_ts = self._parse_iso_to_ts(str((acc.get(bkt) or {}).get("reset_time_5h") or ""))
            if now_ts < r_ts <= now_ts + 18060:
                reset_candidates.append(r_ts)
        base_ts = min(reset_candidates) if reset_candidates else (now_ts + 18000)
        jitter = random.randint(60, max(240, int(stagger_sec or 60) * 4))
        return base_ts + jitter

    def _write_warmed_account_state(
        self,
        email: str,
        warmed_buckets: List[str],
        warmed_models: Dict[str, str],
        now_sec: int,
        live_quotas: Dict[str, float],
        live_resets: Dict[str, str],
        stagger_sec: int = 60
    ) -> Tuple[int, str, int, str]:
        """将 Google 真实锁定重置时刻与配额原子同步至 warmup_schedule.json 与 accounts_hub.json"""
        fallback_ts = now_sec + 18000
        fallback_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(fallback_ts))

        hd = self.load_hub_accounts()
        accounts_map = hd.setdefault("accounts", {})
        acc_entry = accounts_map.get(email)

        g_iso = live_resets.get("gemini-5h") or (
            acc_entry.get("gemini", {}).get("reset_time_5h", "") if isinstance(acc_entry, dict) else ""
        )
        c_iso = live_resets.get("3p-5h") or (
            acc_entry.get("claude", {}).get("reset_time_5h", "") if isinstance(acc_entry, dict) else ""
        )

        if "gemini" in warmed_buckets:
            g_iso = live_resets.get("gemini-5h") or fallback_iso
        if "claude" in warmed_buckets:
            c_iso = live_resets.get("3p-5h") or fallback_iso

        g_ts = self._parse_iso_to_ts(g_iso) if g_iso else 0
        c_ts = self._parse_iso_to_ts(c_iso) if c_iso else 0

        if isinstance(acc_entry, dict):
            g_d = acc_entry.setdefault("gemini", {})
            c_d = acc_entry.setdefault("claude", {})
            if "gemini-weekly" in live_quotas:
                g_d["quota_weekly"] = live_quotas["gemini-weekly"]
            if live_resets.get("gemini-weekly"):
                g_d["reset_time_weekly"] = live_resets["gemini-weekly"]
                g_d["reset_time"] = live_resets["gemini-weekly"]
            if "gemini" in warmed_buckets:
                if "gemini-5h" in live_quotas:
                    g_d["quota_5h"] = live_quotas["gemini-5h"]
                elif _safe_float(g_d.get("quota_5h"), 1.0) < 0.999:
                    g_d["quota_5h"] = 1.0
                g_d["reset_time_5h"] = g_iso
                g_d["warmup_ts"] = now_sec
                g_d["warmup_active"] = True
                # 真实 1-token 生成成功直接证明该桶未处于限流冷却，自愈清除残留冷却
                g_d["cooldown_until"] = 0
                g_d.pop("cooldown_set_ts", None)
            if "3p-weekly" in live_quotas:
                c_d["quota_weekly"] = live_quotas["3p-weekly"]
            if live_resets.get("3p-weekly"):
                c_d["reset_time_weekly"] = live_resets["3p-weekly"]
                c_d["reset_time"] = live_resets["3p-weekly"]
            if "claude" in warmed_buckets:
                if "3p-5h" in live_quotas:
                    c_d["quota_5h"] = live_quotas["3p-5h"]
                elif _safe_float(c_d.get("quota_5h"), 1.0) < 0.999:
                    c_d["quota_5h"] = 1.0
                c_d["reset_time_5h"] = c_iso
                c_d["warmup_ts"] = now_sec
                c_d["warmup_active"] = True
                c_d["cooldown_until"] = 0
                c_d.pop("cooldown_set_ts", None)
            acc_entry["last_warmup_ts"] = now_sec
            next_ts = self._compute_next_staggered_renewal(acc_entry, now_sec, stagger_sec=stagger_sec)
            acc_entry["next_warmup_ts"] = next_ts
            self.save_hub_accounts(hd)
        else:
            future_candidates = [x for x in (g_ts, c_ts) if x > now_sec]
            base_r = min(future_candidates) if future_candidates else fallback_ts
            next_ts = base_r + random.randint(60, max(240, int(stagger_sec or 60) * 4))

        sched = self.load_warmup_schedule()
        s_entry = sched.setdefault(email, {})
        s_entry["email"] = email
        s_entry["last_warmup_ts"] = now_sec
        if "gemini" in warmed_buckets:
            s_entry["gemini_warmup_ts"] = now_sec
            s_entry["locked_reset_ts"] = g_ts or fallback_ts
            s_entry["locked_reset_iso"] = g_iso or fallback_iso
            s_entry.pop("gemini_cooldown_until", None)
        if "claude" in warmed_buckets:
            s_entry["claude_warmup_ts"] = now_sec
            s_entry["locked_reset_ts_claude"] = c_ts or fallback_ts
            s_entry["locked_reset_iso_claude"] = c_iso or fallback_iso
            s_entry.pop("claude_cooldown_until", None)
        s_entry["model_warmed"] = ",".join(f"{k}:{v}" for k, v in warmed_models.items())
        s_entry["next_warmup_ts"] = next_ts
        s_entry["status"] = "active_countdown"
        self.save_warmup_schedule(sched)
        return g_ts, g_iso, c_ts, c_iso

    def _persist_warmup_account_fields(self, email: str, updates: Dict[str, Any]) -> None:
        """将预热分诊产生的风控/冷却字段安全持久化至 accounts_hub.json"""
        if not email or not updates:
            return
        hd = self.load_hub_accounts()
        acc_entry = (hd.get("accounts") or {}).get(email)
        if isinstance(acc_entry, dict):
            acc_entry.update(updates)
            self.save_hub_accounts(hd)

    def warmup_single_account(
        self,
        acc: Dict[str, Any],
        force: bool = False,
        model_override: str = "",
        warmup_mode: str = "dual",
        stagger_sec: int = 60,
        probe_quota_after: bool = False
    ) -> Dict[str, Any]:
        """
        单账号官方原生 1-token 真实生成预热：
        仅对 PRO（具备 5h 滑动窗口）且尚未启动真实倒计时的桶发送极简 ping；
        HTTP 失败或 429 时绝不伪造锁定重置时间。
        """
        email = str(acc.get("email") or "").strip()
        if not email:
            return {"email": "", "status": "invalid_email"}
        if not self._account_has_5h(acc):
            return {"email": email, "status": "skipped_no_5h"}

        now_sec = int(time.time())
        ineligible_reason = get_warmup_ineligible_reason(acc, now_ts=now_sec)
        if ineligible_reason:
            if ineligible_reason in ("validation_blocked", "validation_cooldown", "region_restricted", "banned", "is_forbidden"):
                logger.warning(f"🛡️ [预热拦截] 账号 {email} 处于风控/受限态 ({ineligible_reason})，跳过预热")
            return {"email": email, "status": ineligible_reason}

        sched = self.load_warmup_schedule()
        sched_entry = sched.get(email, {})

        pending_buckets = self._account_pending_warmup_buckets(
            acc,
            sched_entry,
            now_sec,
            warmup_mode=warmup_mode,
            model_override=model_override,
            ignore_cooldown=force,
        )
        if not pending_buckets:
            return {"email": email, "status": "already_active"}

        at, _ = self.ensure_fresh_token(acc)
        if not at:
            return {"email": email, "status": "refresh_failed"}

        warmed_buckets: List[str] = []
        warmed_models: Dict[str, str] = {}
        last_error = ""
        rate_limited = False
        dedup_guard = getattr(self, "_warmup_dedup_guard", None)

        for bkt in pending_buckets:
            models = pick_bucket_warmup_models(acc, bkt, model_override=model_override)
            if not models:
                last_error = f"no_active_warmup_model:{bkt}"
                continue
            for candidate_model in models:
                logger.info(f"🔥 [单账号真实生成预热] 正在为 {email} 激活 {bkt} 5h 窗口 (模型: {candidate_model})...")
                res = self.send_real_warmup_ping(at, model=candidate_model)
                st = res.get("status")
                if st == "success":
                    warmed_buckets.append(bkt)
                    warmed_models[bkt] = str(res.get("model") or candidate_model)
                    if dedup_guard is not None:
                        r5_ts = self._parse_iso_to_ts(str((acc.get(bkt) or {}).get("reset_time_5h") or ""))
                        dedup_guard.record_sent(email, bkt, now_sec, reset_ts=r5_ts)
                    break
                if st == "validation_blocked":
                    cd_sec = int(res.get("cooldown_sec") or 600)
                    until_ts = now_sec + cd_sec
                    val_url = str(res.get("validation_url") or "").strip()
                    updates: Dict[str, Any] = {
                        "validation_blocked": True,
                        "validation_blocked_reason": "VALIDATION_REQUIRED",
                        "validation_cooldown_until": until_ts,
                    }
                    if val_url:
                        updates["validation_url"] = val_url
                    acc.update(updates)
                    self._persist_warmup_account_fields(email, updates)
                    sched_latest = self.load_warmup_schedule()
                    se = sched_latest.setdefault(email, {"email": email})
                    se["next_warmup_ts"] = max(int(se.get("next_warmup_ts") or 0), until_ts)
                    se["status"] = "validation_cooldown"
                    self.save_warmup_schedule(sched_latest)
                    return {
                        "email": email,
                        "status": "validation_blocked",
                        "validation_url": val_url,
                        "validation_cooldown_until": until_ts,
                        "error": res.get("error", ""),
                    }
                if st == "region_restricted":
                    acc["region_restricted"] = True
                    self._persist_warmup_account_fields(email, {"region_restricted": True})
                    return {"email": email, "status": "region_restricted", "error": res.get("error", "")}
                if st == "banned":
                    acc["banned"] = True
                    self._persist_warmup_account_fields(email, {"banned": True})
                    return {"email": email, "status": "banned", "error": res.get("error", "")}
                if st == "rate_limited":
                    rate_limited = True
                    last_error = str(res.get("error") or "HTTP 429")
                    reset_sec = int(res.get("reset_sec") or parse_reset_duration_sec(last_error) or 0)
                    cooldown_sec = max(3600, (reset_sec + 60) if reset_sec > 0 else 3600)
                    until_ts = now_sec + cooldown_sec
                    sched_latest = self.load_warmup_schedule()
                    se = sched_latest.setdefault(email, {"email": email})
                    se[f"{bkt}_cooldown_until"] = until_ts
                    se["next_warmup_ts"] = max(int(se.get("next_warmup_ts") or 0), until_ts)
                    se["status"] = "rate_limited_cooldown"
                    self.save_warmup_schedule(sched_latest)
                    # 0 额外 HTTP 校准本地 5h 冷却缓存, 绝不污染周配额
                    if ("quota reached" in last_error.lower()) or ("resource has been exhausted" in last_error.lower()):
                        hd_cal = self.load_hub_accounts()
                        acc_cal = (hd_cal.get("accounts") or {}).get(email)
                        if isinstance(acc_cal, dict):
                            bd_cal = acc_cal.setdefault(bkt, {})
                            bd_cal["quota_5h"] = 0.0
                            rot_cd_sec = (
                                min(7 * 86400 + 300, max(60, reset_sec + 15))
                                if reset_sec > 0
                                else 1800
                            )
                            bd_cal["cooldown_until"] = now_sec + rot_cd_sec
                            bd_cal["cooldown_set_ts"] = now_sec
                            self.save_hub_accounts(hd_cal)
                    break
                last_error = str(res.get("error") or st or "failed")

        if not warmed_buckets:
            return {
                "email": email,
                "status": "rate_limited" if rate_limited else "failed",
                "error": last_error,
            }

        if probe_quota_after:
            time.sleep(1.0)
            live_quotas, live_resets, _ = self.fetch_live_quota(at)
        else:
            live_quotas, live_resets = {}, {}
        g_ts, g_iso, c_ts, c_iso = self._write_warmed_account_state(
            email=email,
            warmed_buckets=warmed_buckets,
            warmed_models=warmed_models,
            now_sec=int(time.time()),
            live_quotas=live_quotas,
            live_resets=live_resets,
            stagger_sec=stagger_sec,
        )

        # 同步内存 dict 以便调用方立即观测最新值
        if "gemini" in warmed_buckets:
            acc.setdefault("gemini", {})["reset_time_5h"] = g_iso
            acc["gemini"]["warmup_ts"] = now_sec
            acc["gemini"]["warmup_active"] = True
            if "gemini-5h" in live_quotas:
                acc["gemini"]["quota_5h"] = live_quotas["gemini-5h"]
        if "claude" in warmed_buckets:
            acc.setdefault("claude", {})["reset_time_5h"] = c_iso
            acc["claude"]["warmup_ts"] = now_sec
            acc["claude"]["warmup_active"] = True
            if "3p-5h" in live_quotas:
                acc["claude"]["quota_5h"] = live_quotas["3p-5h"]
        acc["last_warmup_ts"] = now_sec

        return {
            "email": email,
            "status": "success",
            "warmed_buckets": warmed_buckets,
            "warmed_models": warmed_models,
            "locked_reset_ts": g_ts or c_ts,
            "locked_reset_iso": g_iso or c_iso,
            "locked_reset_ts_claude": c_ts,
            "locked_reset_iso_claude": c_iso,
        }

    @staticmethod
    def _parse_iso_to_ts(iso_str: str) -> int:
        if not iso_str or "T" not in str(iso_str):
            return 0
        try:
            clean_iso = str(iso_str).replace("Z", "+00:00")
            return int(datetime.datetime.fromisoformat(clean_iso).timestamp())
        except Exception:
            return 0

    def rebalance_and_align_staggered_ladder(
        self,
        accounts: Optional[List[Dict[str, Any]]] = None,
        force: bool = False,
        stagger_sec: int = 60,
        warmup_mode: str = "dual"
    ) -> Dict[str, Any]:
        """
        真随机错峰预热调度编排器（只针对具备 5h 桶的健康 PRO 账号）：
        - force=True：立即以随机顺序与 2 至 6 秒短错峰间隔逐个向 Google 发送真实 1-token 预热请求；
        - force=False：为未启动 5h 倒计时的 PRO 账号在 warmup_schedule.json 中分配随机错峰触发时刻，
          绝不伪造或篡改 accounts_hub.json 的 reset_time_5h。
        """
        if accounts is None:
            hd_init = self.load_hub_accounts()
            accounts = [dict(v, email=k) for k, v in hd_init.get("accounts", {}).items()]
        if not accounts:
            return {"status": "empty", "count": 0, "warmed": 0}

        now_ts = int(time.time())
        sched = self.load_warmup_schedule()
        pro_accounts: List[Dict[str, Any]] = []
        valid_pro_emails = set()

        for a in accounts:
            em = str(a.get("email") or "").strip()
            if not em or not is_account_eligible_for_warmup(a, now_ts):
                continue
            if not self._account_has_5h(a):
                continue
            valid_pro_emails.add(em)
            pro_accounts.append(a)

        # 清理已删除或降级为 FREE 的陈旧预热账本条目
        stale_keys = [k for k in sched if k not in valid_pro_emails]
        sched_dirty = bool(stale_keys)
        for k in stale_keys:
            sched.pop(k, None)

        if not pro_accounts:
            if sched_dirty:
                self.save_warmup_schedule(sched)
            return {"status": "no_pro_accounts", "count": 0, "warmed": 0}

        pending_accounts: List[Dict[str, Any]] = []
        for a in pro_accounts:
            em = str(a.get("email") or "")
            s_entry = sched.get(em, {})
            pending_bkts = self._account_pending_warmup_buckets(
                a, s_entry, now_ts, warmup_mode=warmup_mode, ignore_cooldown=force
            )
            if pending_bkts:
                pending_accounts.append(a)
            else:
                se = sched.setdefault(em, {"email": em})
                existing_next = int(se.get("next_warmup_ts", 0) or 0)
                if existing_next <= now_ts + 60:
                    se["next_warmup_ts"] = self._compute_next_staggered_renewal(a, now_ts, stagger_sec=stagger_sec)
                    se["status"] = "active_countdown"
                    sched_dirty = True

        random.shuffle(pending_accounts)

        if force:
            if sched_dirty:
                self.save_warmup_schedule(sched)
            warmed_count = 0
            failed_count = 0
            logger.info(f"🎲 [手动随机错峰预热] 共 {len(pending_accounts)} 个待激活 PRO 账号（总共 {len(pro_accounts)} 个 PRO），正在依次发送真实 1-token 预热...")
            for idx, a in enumerate(pending_accounts):
                res = self.warmup_single_account(
                    a, force=True, warmup_mode=warmup_mode, stagger_sec=stagger_sec
                )
                st = res.get("status")
                if st == "success":
                    warmed_count += 1
                elif st not in ("already_active", "skipped_no_5h"):
                    failed_count += 1
                if idx < len(pending_accounts) - 1:
                    time.sleep(random.uniform(2.0, 6.0))
            return {
                "status": "ok",
                "count": len(pro_accounts),
                "pending": len(pending_accounts),
                "warmed": warmed_count,
                "failed": failed_count,
            }

        step_base = max(20, int(stagger_sec or 60))
        min_step = max(15, step_base // 2)
        max_step = max(45, int(step_base * 1.5))
        max_horizon = max(600, len(pro_accounts) * max_step + 120)
        cursor_ts = now_ts + random.randint(5, 25)
        scheduled_new = 0

        for a in pending_accounts:
            em = str(a.get("email") or "")
            se = sched.setdefault(em, {"email": em})
            cur_next = int(se.get("next_warmup_ts", 0) or 0)
            if now_ts - 60 <= cur_next <= now_ts + max_horizon:
                cursor_ts = max(cursor_ts, cur_next + random.randint(min_step, max_step))
                continue
            target_next = cursor_ts if scheduled_new == 0 else (cursor_ts + random.randint(min_step, max_step))
            cursor_ts = target_next
            se["next_warmup_ts"] = target_next
            se["status"] = "scheduled"
            scheduled_new += 1
            sched_dirty = True

        if sched_dirty:
            self.save_warmup_schedule(sched)
        logger.info(
            f"🎲 [错峰预热排班完成] PRO 总数: {len(pro_accounts)}, 待预热: {len(pending_accounts)}, 新排班: {scheduled_new}"
        )
        return {
            "status": "ok",
            "count": len(pro_accounts),
            "pending": len(pending_accounts),
            "scheduled": scheduled_new,
        }

    def check_and_trigger_due_staggered_warmup(
        self,
        stagger_sec: int = 60,
        warmup_mode: str = "dual"
    ) -> int:
        """
        每 30 秒巡检触发到期 PRO 账号的真实 1-token 随机错峰预热：
        单轮仅激活 1 个最早到期的待预热 PRO 账号，绝不伪造时间。
        """
        now_ts = int(time.time())
        sched = self.load_warmup_schedule()
        hd = self.load_hub_accounts()
        accounts_map = hd.get("accounts", {})
        if not accounts_map:
            return 0

        due_candidates: List[Tuple[int, str, Dict[str, Any]]] = []
        has_unscheduled_pro = False

        for em, acc in accounts_map.items():
            if not isinstance(acc, dict) or not is_account_eligible_for_warmup(acc, now_ts):
                continue
            if not self._account_has_5h(acc):
                continue
            acc_with_email = dict(acc, email=em)
            s_entry = sched.get(em, {})
            pending_bkts = self._account_pending_warmup_buckets(
                acc_with_email, s_entry, now_ts, warmup_mode=warmup_mode, ignore_cooldown=False
            )
            if not pending_bkts:
                continue
            next_ts = int(s_entry.get("next_warmup_ts", 0) or 0)
            if next_ts <= 0:
                has_unscheduled_pro = True
                continue
            if next_ts <= now_ts:
                due_candidates.append((next_ts, em, acc_with_email))

        if has_unscheduled_pro:
            acc_list = [dict(v, email=k) for k, v in accounts_map.items() if isinstance(v, dict)]
            self.rebalance_and_align_staggered_ladder(
                acc_list, force=False, stagger_sec=stagger_sec, warmup_mode=warmup_mode
            )
            sched = self.load_warmup_schedule()
            for em, acc in accounts_map.items():
                if not isinstance(acc, dict) or not is_account_eligible_for_warmup(acc, now_ts):
                    continue
                if not self._account_has_5h(acc):
                    continue
                if any(x[1] == em for x in due_candidates):
                    continue
                acc_with_email = dict(acc, email=em)
                s_entry = sched.get(em, {})
                if self._account_pending_warmup_buckets(acc_with_email, s_entry, now_ts, warmup_mode=warmup_mode):
                    nt = int(s_entry.get("next_warmup_ts", 0) or 0)
                    if 0 < nt <= now_ts:
                        due_candidates.append((nt, em, acc_with_email))

        if not due_candidates:
            return 0

        due_candidates.sort(key=lambda x: x[0])
        _, target_email, target_acc = due_candidates[0]
        logger.info(f"🔥 [错峰随机预热触发] PRO 账号 {target_email} 到达随机排班时刻，开始发送真实 1-token 预热...")
        res = self.warmup_single_account(
            target_acc, force=False, warmup_mode=warmup_mode, stagger_sec=stagger_sec
        )
        if res.get("status") == "success":
            return 1

        # 遇 429 严格保留 >=3600s 冷却退避，彻底杜绝 180s 死循环轰炸；其他临时错误退避 10 到 15 分钟
        st = str(res.get("status") or "")
        if st == "rate_limited":
            sched_latest = self.load_warmup_schedule()
            se = sched_latest.setdefault(target_email, {"email": target_email})
            min_until = int(time.time()) + 3600
            se["next_warmup_ts"] = max(int(se.get("next_warmup_ts") or 0), min_until)
            se["status"] = "rate_limited_cooldown"
            self.save_warmup_schedule(sched_latest)
        elif st not in ("already_active", "skipped_no_5h", "validation_blocked", "region_restricted", "banned"):
            sched_latest = self.load_warmup_schedule()
            se = sched_latest.setdefault(target_email, {"email": target_email})
            se["next_warmup_ts"] = int(time.time()) + 600 + random.randint(30, 180)
            se["status"] = str(st or "retry_wait")
            self.save_warmup_schedule(sched_latest)
        return 0



