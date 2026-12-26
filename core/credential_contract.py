#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/credential_contract.py: Antigravity Hub 凭据契约 SSOT 模块

提供统一的 Keychain 槽位常量、运行时路径与开关解析、go-keyring 编解码、
OAuth 通道识别、Go Struct 兼容 Payload 构建、双平台 Keychain 读写与幂等清理、
免代理回环 HTTP 访问封装以及现役轻量 Gemini 模型选择工具。
全部实现仅依赖 Python 标准库。
"""

import base64
import json
import os
import secrets
import ssl
import subprocess
import sys
import urllib.request
from typing import Any, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Tuple

KEYCHAIN_SERVICE = "gemini"
LEGACY_ACCOUNT = "antigravity"
UNIFIED_ACCOUNT = "antigravity-unified"
DISABLE_V243_FLAG_NAME = "DISABLE_V243_UNIFIED_SYNC"

OAUTH_CHANNEL_LEGACY_10710 = "legacy_10710"
OAUTH_CHANNEL_UNIFIED_884 = "unified_884"
OAUTH_CHANNEL_UNKNOWN = "unknown"
VALID_OAUTH_CHANNELS: FrozenSet[str] = frozenset({OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884})


class ActiveSystemCredential(NamedTuple):
    payload: Optional[Dict[str, Any]]
    channel: str
    status: str

ROTATION_MODES = ("gemini", "ultra_only", "pro_only", "opus_55", "free_only", "off")
GEMINI_MODEL_PREFIXES = ("gemini-", "gemini-4-", "gemini-helium")
RETIRED_GEMINI_MODELS = frozenset({"gemini-4-hydrogen-sonar"})
GO_KEYRING_PREFIX = "go-keyring-base64:"

_ORIG_URLOPEN = urllib.request.urlopen


def get_hub_base_dir(base_dir: Optional[str] = None) -> str:
    """运行时动态解析 Hub 数据根目录，优先显式参数，其次环境变量，最后用户家目录。"""
    if base_dir:
        return os.path.expanduser(str(base_dir))
    env_dir = (os.environ.get("ANTIGRAVITY_HUB_DIR") or "").strip()
    if env_dir:
        return os.path.expanduser(env_dir)
    return os.path.join(os.path.expanduser("~"), ".antigravity_hub")


def get_unified_session_flag_path(home_dir: Optional[str] = None) -> str:
    """运行时动态解析 antigravity-unified-session 标记文件路径。"""
    base_home = os.path.expanduser(str(home_dir)) if home_dir else os.path.expanduser("~")
    return os.path.join(base_home, ".gemini", "antigravity-unified-session")


get_unified_flag_path = get_unified_session_flag_path


def is_v243_unified_sync_enabled(base_dir: Optional[str] = None) -> bool:
    """检查 v243 统一槽位同步是否启用（仅控制 removeUnified 降级，防毒化始终生效）。"""
    flag_file = os.path.join(get_hub_base_dir(base_dir), DISABLE_V243_FLAG_NAME)
    if os.path.exists(flag_file):
        return False
    if os.environ.get("ANTIGRAVITY_V243_UNIFIED_SYNC") == "0":
        return False
    return True


def get_unified_oauth_client_config() -> Optional[Tuple[str, str]]:
    """仅当环境变量同时提供 client_id 与 client_secret 时返回统一通道 OAuth 配置。"""
    cid = (os.environ.get("ANTIGRAVITY_UNIFIED_OAUTH_CLIENT_ID") or "").strip()
    secret = (os.environ.get("ANTIGRAVITY_UNIFIED_OAUTH_CLIENT_SECRET") or "").strip()
    if cid and secret:
        return (cid, secret)
    return None


def encode_go_keyring(payload: Dict[str, Any]) -> str:
    """将凭据字典编码为紧凑 JSON 的 go-keyring-base64 字符串。"""
    raw_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    return f"{GO_KEYRING_PREFIX}{encoded}"


def decode_go_keyring(raw: str) -> Optional[Dict[str, Any]]:
    """解码 go-keyring-base64 字符串或裸 JSON 字符串，解析失败或非字典返回 None。"""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        if text.startswith(GO_KEYRING_PREFIX):
            b64_data = text[len(GO_KEYRING_PREFIX):].strip()
            decoded = base64.b64decode(b64_data).decode("utf-8")
            obj = json.loads(decoded)
        else:
            obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def normalize_oauth_channel(raw: Any, default: str = OAUTH_CHANNEL_UNKNOWN) -> str:
    """将原始通道标识归一化为受支持的合法通道名，其余任何值一律回退为 default。"""
    if not isinstance(raw, str):
        return default
    cleaned = raw.strip().lower()
    if cleaned in VALID_OAUTH_CHANNELS:
        return cleaned
    return default


def detect_oauth_channel(
    payload: Optional[Dict[str, Any]],
    *,
    from_unified_slot: bool = False,
) -> str:
    """根据槽位来源与凭据结构判定 OAuth 通道类型（不以 access_token 长度推断通道）。"""
    if from_unified_slot:
        return OAUTH_CHANNEL_UNIFIED_884
    if not isinstance(payload, dict) or not payload:
        return OAUTH_CHANNEL_UNKNOWN
    if payload.get("unified") is True:
        return OAUTH_CHANNEL_UNIFIED_884

    declared = normalize_oauth_channel(payload.get("oauth_channel"), default="")
    if declared in VALID_OAUTH_CHANNELS:
        return declared

    tok = payload.get("token") if isinstance(payload.get("token"), dict) else payload
    has_expires_in = "expires_in" in tok and tok.get("expires_in") is not None
    id_token_val = str(payload.get("id_token") or (tok.get("id_token") if tok is not payload else "") or "").strip()
    writer_id = str(payload.get("writer_id") or "")

    if len(writer_id) >= 36 and not has_expires_in and not id_token_val:
        return OAUTH_CHANNEL_UNIFIED_884
    return OAUTH_CHANNEL_LEGACY_10710


def is_unified_channel(ch: str) -> bool:
    """判断通道标识是否为 unified_884。"""
    return ch == OAUTH_CHANNEL_UNIFIED_884


def _generate_legacy_writer_id() -> str:
    """生成旧槽位使用的 22 字节 URL 安全随机 writer_id。"""
    return base64.urlsafe_b64encode(os.urandom(16)).rstrip(b"=").decode("ascii")


def _generate_unified_writer_id() -> str:
    """生成统一槽位使用的 43 字节 URL 安全随机 writer_id。"""
    return secrets.token_urlsafe(32)


def build_legacy_keyring_payload(
    token_dict: Optional[Dict[str, Any]] = None,
    email: str = "",
    *,
    auth_method: str = "consumer",
    writer_id: Optional[str] = None,
    existing_payload: Optional[Dict[str, Any]] = None,
    existing: Optional[Dict[str, Any]] = None,
    access_token: Optional[str] = None,
    refresh_token: Optional[str] = None,
    expires_in: Optional[int] = None,
    id_token: Optional[str] = None,
) -> Dict[str, Any]:
    """构建旧槽位 Go Struct 凭据负载，隔离 22B writer_id 且不写入 unified 标记。"""
    prev_payload = existing_payload if isinstance(existing_payload, dict) else existing
    resolved_wid = (writer_id or "").strip()
    if not resolved_wid and isinstance(prev_payload, dict):
        cand = str(prev_payload.get("writer_id") or "").strip()
        if cand and len(cand) < 36 and prev_payload.get("unified") is not True:
            resolved_wid = cand
    if not resolved_wid:
        resolved_wid = _generate_legacy_writer_id()

    flat_mode = token_dict is None
    src_token = dict(token_dict or {})
    if access_token is not None and "access_token" not in src_token:
        src_token["access_token"] = access_token
    if refresh_token is not None and "refresh_token" not in src_token:
        src_token["refresh_token"] = refresh_token
    if expires_in is not None and "expires_in" not in src_token:
        src_token["expires_in"] = expires_in

    resolved_id_token = str((id_token if id_token is not None else src_token.pop("id_token", "")) or "")
    if not resolved_id_token and isinstance(prev_payload, dict):
        resolved_id_token = str(prev_payload.get("id_token") or "")

    token_out: Dict[str, Any] = dict(src_token)
    if "token_type" not in token_out or not token_out.get("token_type"):
        token_out["token_type"] = "Bearer"
    if "expires_in" not in token_out:
        token_out["expires_in"] = 3599

    payload: Dict[str, Any] = {
        "auth_method": str(auth_method or "consumer"),
        "id_token": resolved_id_token,
        "id_token_email": str(email or ""),
        "token": token_out,
        "writer_id": resolved_wid,
    }
    if flat_mode and "expires_in" in token_out:
        payload["expires_in"] = token_out["expires_in"]
    return payload


def build_unified_keyring_payload(
    token_dict: Optional[Dict[str, Any]] = None,
    email: str = "",
    *,
    auth_method: str = "consumer",
    writer_id: Optional[str] = None,
    existing_payload: Optional[Dict[str, Any]] = None,
    existing: Optional[Dict[str, Any]] = None,
    user_tier: Optional[Any] = None,
    access_token: Optional[str] = None,
    refresh_token: Optional[str] = None,
    id_token: Optional[str] = None,
) -> Dict[str, Any]:
    """构建统一槽位 Go Struct 凭据负载，遵循 omitempty，不写入空 id_token 或 expires_in。"""
    prev_payload = existing_payload if isinstance(existing_payload, dict) else existing
    resolved_wid = (writer_id or "").strip()
    if not resolved_wid and isinstance(prev_payload, dict):
        cand = str(prev_payload.get("writer_id") or "").strip()
        if len(cand) >= 36:
            resolved_wid = cand
    if not resolved_wid:
        resolved_wid = _generate_unified_writer_id()

    src_token = dict(token_dict or {})
    if access_token is not None and "access_token" not in src_token:
        src_token["access_token"] = access_token
    if refresh_token is not None and "refresh_token" not in src_token:
        src_token["refresh_token"] = refresh_token
    resolved_id_token = str((id_token if id_token is not None else src_token.pop("id_token", "")) or "").strip()
    src_token.pop("expires_in", None)

    token_out: Dict[str, Any] = dict(src_token)
    if "token_type" not in token_out or not token_out.get("token_type"):
        token_out["token_type"] = "Bearer"

    payload: Dict[str, Any] = {
        "auth_method": str(auth_method or "consumer"),
        "id_token_email": str(email or ""),
        "token": token_out,
        "unified": True,
        "writer_id": resolved_wid,
    }
    if resolved_id_token:
        payload["id_token"] = resolved_id_token

    resolved_tier = user_tier
    if resolved_tier is None and isinstance(prev_payload, dict):
        resolved_tier = prev_payload.get("user_tier")
    if resolved_tier is not None:
        payload["user_tier"] = resolved_tier

    return payload


def _is_macos_keychain_locked(returncode: int, stderr: str) -> bool:
    """判断 macOS security 命令返回是否表示 Keychain 已锁定、禁止交互或用户取消。"""
    err = stderr or ""
    err_low = err.lower()
    return (
        returncode in (36, 128)
        or "-25308" in err
        or "-128" in err
        or "user interaction is not allowed" in err_low
        or "user canceled" in err_low
        or "user cancelled" in err_low
    )


def read_keychain_slot_raw(
    account: str,
    *,
    service: str = KEYCHAIN_SERVICE,
    timeout: float = 10.0,
) -> Tuple[Optional[str], str]:
    """跨平台读取指定 Keychain 槽位原始字符串，返回 (raw_or_None, status)。"""
    try:
        if sys.platform == "darwin":
            res = subprocess.run(
                ["security", "find-generic-password", "-s", service, "-a", account, "-w"],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if res.returncode == 0:
                return (res.stdout.strip(), "OK")
            if res.returncode == 44:
                return (None, "NOT_FOUND")
            if _is_macos_keychain_locked(res.returncode, res.stderr):
                return (None, "LOCKED")
            return (None, "ERROR")

        if sys.platform.startswith("linux"):
            try:
                res = subprocess.run(
                    ["secret-tool", "lookup", "service", service, "username", account],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
            except FileNotFoundError:
                return (None, "UNAVAILABLE")
            if res.returncode == 0:
                return (res.stdout.strip(), "OK")
            stderr_s = (res.stderr or "").strip()
            if res.returncode == 1 and not stderr_s:
                return (None, "NOT_FOUND")
            stderr_l = stderr_s.lower()
            if (
                "collection is locked" in stderr_l
                or "keyring is locked" in stderr_l
                or ("locked" in stderr_l and "unlock" not in stderr_l)
            ):
                return (None, "LOCKED")
            if any(
                sig in stderr_l
                for sig in (
                    "cannot autolaunch",
                    "d-bus",
                    "dbus",
                    "org.freedesktop.secrets",
                    "no such interface",
                    "cannot open display",
                    "failed to unlock",
                    "secret service",
                    "no such file",
                )
            ):
                return (None, "UNAVAILABLE")
            return (None, "ERROR")

        return (None, "ERROR")
    except subprocess.TimeoutExpired:
        return (None, "ERROR")
    except Exception:
        return (None, "ERROR")


def read_active_system_credential(
    *,
    home_dir: Optional[str] = None,
    timeout: float = 10.0,
) -> ActiveSystemCredential:
    """按 language_server active() 顺序读取当前生效系统凭据，返回 ActiveSystemCredential(payload, channel, status)。"""
    flag_path = get_unified_session_flag_path(home_dir=home_dir)
    use_unified = os.path.exists(flag_path)
    account = UNIFIED_ACCOUNT if use_unified else LEGACY_ACCOUNT
    raw, status = read_keychain_slot_raw(account, timeout=timeout)
    if status != "OK" or not raw:
        return ActiveSystemCredential(None, OAUTH_CHANNEL_UNKNOWN, status)
    payload = decode_go_keyring(raw)
    if payload is None:
        return ActiveSystemCredential(None, OAUTH_CHANNEL_UNKNOWN, "ERROR")
    channel = detect_oauth_channel(payload, from_unified_slot=use_unified)
    return ActiveSystemCredential(payload, channel, "OK")


def remove_unified_session_flag(*, home_dir: Optional[str] = None) -> bool:
    """幂等删除 antigravity-unified-session 标记文件，文件不存在视为成功。"""
    flag_path = get_unified_session_flag_path(home_dir=home_dir)
    try:
        os.remove(flag_path)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def clear_unified_slot(
    *,
    service: str = KEYCHAIN_SERVICE,
    timeout: float = 10.0,
) -> Tuple[bool, str]:
    """幂等删除统一凭据槽位，macOS 退出码 0 与 44 均视为成功。"""
    try:
        if sys.platform == "darwin":
            res = subprocess.run(
                ["security", "delete-generic-password", "-s", service, "-a", UNIFIED_ACCOUNT],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if res.returncode == 0:
                return (True, "OK")
            if res.returncode == 44:
                return (True, "NOT_FOUND")
            if _is_macos_keychain_locked(res.returncode, res.stderr):
                return (False, "LOCKED")
            return (False, "ERROR")

        if sys.platform.startswith("linux"):
            res = subprocess.run(
                ["secret-tool", "clear", "service", service, "username", UNIFIED_ACCOUNT],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if res.returncode == 0:
                return (True, "OK")
            return (False, "ERROR")

        return (False, "ERROR")
    except subprocess.TimeoutExpired:
        return (False, "ERROR")
    except Exception:
        return (False, "ERROR")


def read_keyring_secret(
    account: str,
    *,
    service: str = KEYCHAIN_SERVICE,
    timeout: float = 10.0,
) -> Tuple[str, Optional[str]]:
    """按 (status, value) 顺序返回指定 Keychain 槽位读取结果。"""
    raw, status = read_keychain_slot_raw(account, service=service, timeout=timeout)
    return (status, raw)


def delete_keyring_secret(
    account: str = UNIFIED_ACCOUNT,
    *,
    service: str = KEYCHAIN_SERVICE,
    timeout: float = 10.0,
) -> bool:
    """幂等删除指定 Keychain 槽位，macOS 退出码 0 与 44 均视为成功。"""
    try:
        if sys.platform == "darwin":
            res = subprocess.run(
                ["security", "delete-generic-password", "-s", service, "-a", account],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return res.returncode in (0, 44)
        if sys.platform.startswith("linux"):
            res = subprocess.run(
                ["secret-tool", "clear", "service", service, "username", account],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return res.returncode == 0
        return False
    except Exception:
        return False


def clear_unified_session_state(
    *,
    home_dir: Optional[str] = None,
    timeout: float = 10.0,
) -> Tuple[bool, str]:
    """按 language_server removeUnified() 语义先删标记文件再清空统一槽位。"""
    flag_ok = remove_unified_session_flag(home_dir=home_dir)
    slot_ok, slot_status = clear_unified_slot(timeout=timeout)
    if not slot_ok:
        return (False, slot_status)
    if not flag_ok:
        return (False, "ERROR")
    return (True, slot_status)


def write_keychain_slot_raw(
    account: str,
    raw_value: str,
    *,
    service: str = KEYCHAIN_SERVICE,
    timeout: float = 10.0,
) -> Tuple[bool, str]:
    """向指定 Keychain 槽位原地写入原始字符串（macOS 走 security -i stdin，Linux 走 secret-tool store）。"""
    clean_service = str(service or "").strip()
    clean_account = str(account or "").strip()
    clean_val = str(raw_value or "")
    if not clean_service or not clean_account:
        return (False, "ERROR")
    try:
        if sys.platform == "darwin":
            forbidden = ("\n", "\r", '"', "\\", "\x00")
            for text in (clean_service, clean_account, clean_val):
                if any(ch in text for ch in forbidden):
                    return (False, "ERROR")
            stdin_cmd = (
                f'add-generic-password -U -s "{clean_service}" '
                f'-a "{clean_account}" -w "{clean_val}"\n'
            )
            res = subprocess.run(
                ["security", "-i"],
                input=stdin_cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if res.returncode == 0:
                return (True, "OK")
            if _is_macos_keychain_locked(res.returncode, res.stderr):
                return (False, "LOCKED")
            return (False, "ERROR")

        if sys.platform.startswith("linux"):
            res = subprocess.run(
                [
                    "secret-tool",
                    "store",
                    "--label",
                    f"{clean_service}:{clean_account}",
                    "service",
                    clean_service,
                    "username",
                    clean_account,
                ],
                input=clean_val,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if res.returncode == 0:
                return (True, "OK")
            return (False, "ERROR")

        return (False, "ERROR")
    except subprocess.TimeoutExpired:
        return (False, "ERROR")
    except Exception:
        return (False, "ERROR")


def build_direct_opener(ssl_ctx: Optional[ssl.SSLContext] = None) -> urllib.request.OpenerDirector:
    """构造强制绕过系统代理的直连 Opener，适用于回环与局域网请求。"""
    empty_proxy = urllib.request.ProxyHandler({})
    handlers: List[Any] = [empty_proxy]
    if ssl_ctx is not None:
        handlers.append(urllib.request.HTTPSHandler(context=ssl_ctx))
    opener = urllib.request.build_opener(*handlers)
    if not any(isinstance(h, urllib.request.ProxyHandler) for h in opener.handlers):
        opener.handlers.append(empty_proxy)
    return opener


def direct_urlopen(
    req: Any,
    data: Optional[bytes] = None,
    timeout: float = 5.0,
    *,
    context: Optional[ssl.SSLContext] = None,
) -> Any:
    """发起免代理直连 HTTP 请求；若检测到测试正在 patch urllib.request.urlopen 则自动回退。"""
    if urllib.request.urlopen is not _ORIG_URLOPEN:
        kwargs: Dict[str, Any] = {"timeout": timeout}
        if context is not None:
            kwargs["context"] = context
        if data is not None:
            return urllib.request.urlopen(req, data, **kwargs)
        return urllib.request.urlopen(req, **kwargs)
    opener = build_direct_opener(context)
    if data is not None:
        return opener.open(req, data=data, timeout=timeout)
    return opener.open(req, timeout=timeout)


def is_gemini_model_id(model_id: str) -> bool:
    """判断模型标识是否属于 Gemini 系列（含 gemini-helium 族）。"""
    clean = str(model_id or "").strip().lower()
    if not clean:
        return False
    return any(clean.startswith(prefix) for prefix in GEMINI_MODEL_PREFIXES)


def pick_active_light_gemini_model(
    available_models: Iterable[str],
    fallback: str = "",
) -> str:
    """从现役模型列表中挑选轻量 Gemini 模型，排除已退役模型并优先匹配 flash、helium-low、hydrogen-low、low。"""
    candidates: List[str] = []
    for item in available_models or ():
        name = str(item or "").strip()
        if name and is_gemini_model_id(name) and name.lower() not in RETIRED_GEMINI_MODELS:
            candidates.append(name)
    if not candidates:
        return str(fallback or "")

    for keyword in ("flash", "helium-low", "hydrogen-low", "low"):
        for name in candidates:
            if keyword in name.lower():
                return name
    return candidates[0]
