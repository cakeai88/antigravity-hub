#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity Hub - 原生账号导入、导出与多格式纳管引擎 (import_accounts_hub.py)
版本: v2.28.0 (20260926-v2.28.0-UNIVERSAL_INGESTION_AND_BACKUP)

【架构铁律】
1. 100% 独立纳管：彻底脱离对任何外部第三方工具或目录的硬依赖；
2. 弹性多格式兼容：支持 Hub 标准备份、字典映射、对象数组、单账号与系统钥匙串吸纳；
3. 安全无损合并：导入时智能更新 Token 与元数据，绝不冲刷本地预热与状态时间戳；
4. 导出原子闭环：支持 Web/CLI 一键全量导出标准备份 JSON。
产物持久化至: ~/.antigravity_hub/data/accounts_hub.json
"""

import os
import sys
import csv
import io
import re
import json
import time
import uuid
import base64
import random
import logging
import subprocess
import urllib.request
import urllib.parse
import ssl
from typing import Dict, Any, List, Optional, Tuple, Union

from core.credential_contract import (
    OAUTH_CHANNEL_LEGACY_10710,
    OAUTH_CHANNEL_UNIFIED_884,
    OAUTH_CHANNEL_UNKNOWN,
    detect_oauth_channel,
    get_unified_oauth_client_config,
    is_unified_channel,
    normalize_oauth_channel,
    read_active_system_credential,
)
from core.fs_atomic import (
    HubAccountsFileLock,
    StorageCorruptError,
    atomic_write_json as _fs_atomic_write_json,
    read_json_strict,
)

logger = logging.getLogger("HubImport")

BASE_DATA_DIR = os.environ.get("ANTIGRAVITY_HUB_DIR", os.path.expanduser("~/.antigravity_hub"))
HUB_DIR = os.path.join(BASE_DATA_DIR, "data")
HUB_ACCOUNTS_FILE = os.path.join(HUB_DIR, "accounts_hub.json")

# Legacy 兼容源（仅作为过渡检测，绝非必须依赖）
LEGACY_TOOLS_DIR = os.path.expanduser("~/.antigravity_tools")
LEGACY_INDEX = os.path.join(LEGACY_TOOLS_DIR, "accounts.json")
LEGACY_DETAILS_DIR = os.path.join(LEGACY_TOOLS_DIR, "accounts")

GOOGLE_ACCOUNTS_PATH = os.path.expanduser("~/.gemini/google_accounts.json")

# Google OAuth 2.0 自动化授权配置 (100% 同源对齐 Antigravity Tools oauth.rs & oauth_server.rs)
OAUTH_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
OAUTH_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
OAUTH_CLIENT_ID = os.environ.get(
    "ANTIGRAVITY_OAUTH_CLIENT_ID",
    base64.b64decode("==QbvNmL05WZ052bjJXZzVXZsd2bvdmLzBHch5CclNDM0cGNop2bs9Gd2VzMyUmcjxWMygmMul2czhWb01SM5UDM2AjNwATM3ATM"[::-1]).decode("utf-8")
)
OAUTH_CLIENT_SECRET = os.environ.get(
    "ANTIGRAVITY_OAUTH_CLIENT_SECRET",
    base64.b64decode("=YWQEFnN6RzQYNHOCxUbxoETkxkN4QjUXZEO1sULYB1UD90R"[::-1]).decode("utf-8")
)
AICODE_SCOPE = "https://www.googleapis.com/auth/aicode"
OAUTH_SCOPES = [
    "openid",
    AICODE_SCOPE,
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/cclog",
    "https://www.googleapis.com/auth/experimentsandconfigs"
]
try:
    from core.platform_utils import get_client_platform_user_agent as _get_importer_ua
    NATIVE_OAUTH_USER_AGENT = _get_importer_ua()
except Exception:
    NATIVE_OAUTH_USER_AGENT = "antigravity/2.36.0 linux/amd64"


def _resolve_lock_base_dir(accounts_file: str) -> str:
    """根据目标账本路径与当前环境变量动态推导 HubAccountsFileLock 所在根目录。"""
    if accounts_file:
        abs_path = os.path.abspath(os.path.expanduser(accounts_file))
        parent = os.path.dirname(abs_path)
        if os.path.basename(parent) == "data":
            up = os.path.dirname(parent)
            if up and up not in (parent, os.path.sep):
                return up
        return parent
    return os.environ.get("ANTIGRAVITY_HUB_DIR") or BASE_DATA_DIR


def _atomic_write_json(file_path: str, data: Any, indent: int = 2) -> bool:
    try:
        _fs_atomic_write_json(file_path, data, mode=0o600, fsync=True, indent=indent, ensure_ascii=False)
        return True
    except Exception as e:
        logger.error(f"原子写入 {file_path} 失败: {e}")
        return False


def _opt_float(val: Any, default: Optional[float] = 1.0) -> Optional[float]:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _opt_ts(val: Any, default: int) -> int:
    if val is None or val == "":
        return default
    try:
        num = int(float(val))
        if num > 10**12:
            num = num // 1000
        return num if num > 0 else default
    except (TypeError, ValueError):
        return default


_EMAIL_RE = re.compile(r"^[^@\s,;:'\"<>()\[\]]+@[^@\s,;:'\"<>()\[\]]+\.[^@\s,;:'\"<>()\[\]]+$")


def _looks_like_email(value: str) -> bool:
    s = str(value or "").strip()
    return bool(s and _EMAIL_RE.match(s))


def _looks_like_token(value: str) -> bool:
    s = str(value or "").strip()
    if len(s) < 10 or any(ch.isspace() for ch in s):
        return False
    return True


def _decode_raw_text(raw_input: Union[str, bytes]) -> str:
    if isinstance(raw_input, bytes):
        if raw_input.startswith(b"\xff\xfe") or raw_input.startswith(b"\xfe\xff"):
            text = raw_input.decode("utf-16", errors="replace")
        elif raw_input.startswith(b"\xef\xbb\xbf"):
            text = raw_input.decode("utf-8-sig", errors="replace")
        else:
            if b"\x00" in raw_input[:4096]:
                raise ValueError("检测到二进制文件内容，请上传 UTF-8 文本格式备份（JSON / JSONL / CSV / TXT）")
            text = raw_input.decode("utf-8", errors="replace")
    else:
        text = str(raw_input)
        if "\x00" in text[:4096]:
            raise ValueError("检测到二进制文件内容，请上传 UTF-8 文本格式备份（JSON / JSONL / CSV / TXT）")
    if text.startswith("\ufeff"):
        text = text.lstrip("\ufeff")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _strip_jsonc_and_trailing_commas(text: str) -> str:
    """移除 JSON 中的 // 与 /* */ 注释以及数组/对象尾随逗号，保持字符串字面量完整。"""
    out: List[str] = []
    i = 0
    n = len(text)
    in_str = False
    esc = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i = min(n, i + 2)
            continue
        out.append(ch)
        i += 1
    no_comments = "".join(out)

    # 移除仅出现在字符串外部的尾随逗号 (e.g. ,] 或 ,})
    res: List[str] = []
    in_str = False
    esc = False
    m = len(no_comments)
    i = 0
    while i < m:
        ch = no_comments[i]
        if in_str:
            res.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            res.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < m and no_comments[j] in " \t\n\r":
                j += 1
            if j < m and no_comments[j] in "}]":
                i += 1
                continue
        res.append(ch)
        i += 1
    return "".join(res)


def _try_parse_json_lenient(text: str) -> Tuple[bool, Any]:
    s = text.strip()
    if not s:
        return False, None
    try:
        return True, json.loads(s)
    except Exception:
        pass
    try:
        cleaned = _strip_jsonc_and_trailing_commas(s)
        return True, json.loads(cleaned)
    except Exception:
        return False, None


def _extract_nested_cred_dicts(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    objs: List[Dict[str, Any]] = []
    for k in ("token", "tokens", "oauth", "credentials", "credential", "auth", "account"):
        v = raw.get(k)
        if isinstance(v, dict):
            objs.append(v)
    return objs


def _first_str(sources: List[Dict[str, Any]], keys: Tuple[str, ...]) -> str:
    for src in sources:
        for k in keys:
            val = src.get(k)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ""


def _first_val(sources: List[Dict[str, Any]], keys: Tuple[str, ...]) -> Any:
    for src in sources:
        for k in keys:
            if k in src and src[k] is not None and src[k] != "":
                return src[k]
    return None


def _normalize_tier_fields(raw: Dict[str, Any]) -> Tuple[str, bool, bool, bool, str, str, str]:
    """
    归一化 tier / is_ultra / paid_tier_id / paid_tier_name / tier_display / has_5h / is_pro。
    """
    raw_tier = str(
        raw.get("tier")
        or raw.get("subscription_tier")
        or raw.get("subscriptionTier")
        or raw.get("plan")
        or raw.get("account_type")
        or raw.get("accountType")
        or "PRO"
    ).strip()
    tier_upper = raw_tier.upper().replace("-", "_").replace(" ", "_")

    paid_tier_id = str(raw.get("paid_tier_id") or raw.get("paidTierId") or "").strip()
    paid_tier_name = str(raw.get("paid_tier_name") or raw.get("paidTierName") or "").strip()
    tier_display = str(raw.get("tier_display") or raw.get("tierDisplay") or "").strip()

    is_ultra_raw = raw.get("is_ultra") if "is_ultra" in raw else raw.get("isUltra")
    is_ultra = bool(is_ultra_raw) if is_ultra_raw is not None else False
    if (
        "ULTRA" in tier_upper
        or "20X" in tier_upper
        or "ultra" in paid_tier_id.lower()
        or "ultra" in paid_tier_name.lower()
        or "ultra" in tier_display.lower()
    ):
        is_ultra = True

    if is_ultra:
        tier = "PAID_PRO" if tier_upper in ("PAID_PRO", "PRO", "ULTRA", "20X_ULTRA", "AI_ULTRA", "G1_ULTRA_TIER") else "PRO"
        if not paid_tier_id:
            paid_tier_id = "g1-ultra-tier"
        if not paid_tier_name:
            paid_tier_name = "Google AI Ultra"
        if not tier_display:
            tier_display = "20x ULTRA"
    elif tier_upper in ("FREE", "FREE_TIER", "STANDARD", "BASIC"):
        tier = "FREE"
    elif tier_upper in ("PAID_PRO", "STUDENT_PRO", "FREE_PRO", "PRO"):
        tier = tier_upper
    elif "PRO" in tier_upper or "PLUS" in tier_upper or "PAID" in tier_upper:
        tier = "PRO"
    else:
        tier = "PRO"

    raw_has_5h = raw.get("has_5h") if "has_5h" in raw else raw.get("has5h")
    if isinstance(raw_has_5h, bool):
        has_5h = raw_has_5h
    elif tier == "FREE":
        has_5h = False
    else:
        has_5h = True

    is_pro = is_ultra or tier in ("PAID_PRO", "STUDENT_PRO", "FREE_PRO", "PRO")
    return tier, is_pro, has_5h, is_ultra, paid_tier_id, paid_tier_name, tier_display


def normalize_account_record(raw: Dict[str, Any], default_email: str = "") -> Optional[Dict[str, Any]]:
    """
    将任意结构转换为 Hub 规范的 Account 字典。
    兼容 Hub 标准备份、Antigravity Tools 导出、camelCase 字段及嵌套 token/oauth/credentials 对象。
    必须包含合法 email 和 refresh_token（或 access_token）。
    """
    if not isinstance(raw, dict):
        return None

    nested = _extract_nested_cred_dicts(raw)
    sources = [raw] + nested

    email = _first_str(
        sources,
        ("email", "account_email", "accountEmail", "user_email", "userEmail", "mail", "user", "username"),
    )
    if not email or "@" not in email:
        email = str(default_email or "").strip()
    email = email.strip().lower()
    if not _looks_like_email(email):
        return None

    refresh_token = _first_str(
        sources,
        ("refresh_token", "refreshToken", "oauth_refresh_token", "oauthRefreshToken", "rt"),
    )
    access_token = _first_str(
        sources,
        ("access_token", "accessToken", "oauth_access_token", "oauthAccessToken", "at"),
    )
    # 若仅提供了裸 token 字符串键 (如 {"email": "...", "token": "1//..."})
    if not refresh_token and isinstance(raw.get("token"), str) and _looks_like_token(raw["token"]):
        tok_s = raw["token"].strip()
        if tok_s.startswith("ya29."):
            access_token = access_token or tok_s
        else:
            refresh_token = tok_s

    if not refresh_token and not access_token:
        return None

    now_ts = int(time.time())
    tier, is_pro, has_5h, is_ultra, paid_tier_id, paid_tier_name, tier_display = _normalize_tier_fields(raw)
    name = _first_str(sources, ("name", "display_name", "displayName", "label", "nickname")) or email.split("@")[0]
    inst_id = _first_str(sources, ("installation_id", "installationId", "device_id", "deviceId")) or str(uuid.uuid4())
    proxy_url = _first_str(sources, ("proxy_url", "proxyUrl", "proxy"))

    # 配额对象归一化 (兼容 Antigravity Hub 原生与 Antigravity Tools quota.models)
    gemini_data = raw.get("gemini", {})
    if not isinstance(gemini_data, dict):
        gemini_data = {}
    claude_data = raw.get("claude", {})
    if not isinstance(claude_data, dict):
        claude_data = {}

    if not gemini_data and not claude_data and isinstance(raw.get("quota"), dict):
        q_models = raw["quota"].get("models")
        if isinstance(q_models, list):
            for m_item in q_models:
                if not isinstance(m_item, dict):
                    continue
                m_name = str(m_item.get("name") or m_item.get("model") or "").lower()
                pct = m_item.get("percentage")
                if pct is None:
                    continue
                try:
                    frac = float(pct) / 100.0 if float(pct) > 1.0 else float(pct)
                except (TypeError, ValueError):
                    continue
                rst = str(m_item.get("reset_time") or m_item.get("resetTime") or "")
                if "claude" in m_name and not claude_data:
                    claude_data = {"quota_5h": frac, "quota_weekly": frac, "reset_time_5h": rst}
                elif "gemini" in m_name and not gemini_data:
                    gemini_data = {"quota_5h": frac, "quota_weekly": frac, "reset_time_5h": rst}

    default_5h = 1.0 if has_5h else None
    g_5h = _opt_float(gemini_data.get("quota_5h"), default_5h) if has_5h else None
    c_5h = _opt_float(claude_data.get("quota_5h"), default_5h) if has_5h else None

    exp_ts = _opt_ts(
        _first_val(sources, ("expiry_timestamp", "expiryTimestamp", "expires_at", "expiresAt", "expiry_date", "expiryDate")),
        now_ts + 3600,
    )
    expires_at_val = _opt_ts(
        _first_val(sources, ("expires_at", "expiresAt", "expiry_timestamp", "expiryTimestamp")),
        exp_ts,
    )

    rec: Dict[str, Any] = {
        "email": email,
        "name": name,
        "tier": tier,
        "pro": is_pro,
        "has_5h": has_5h,
        "has_neon": bool(raw.get("has_neon", is_ultra or tier in ("PAID_PRO", "STUDENT_PRO"))),
        "installation_id": inst_id,
        "proxy_url": proxy_url,
        "refresh_token": refresh_token,
        "access_token": access_token,
        "expiry_timestamp": exp_ts,
        "expires_at": expires_at_val,
        "added_at": _opt_ts(raw.get("added_at"), now_ts),
        "last_refreshed_ts": _opt_ts(raw.get("last_refreshed_ts"), 0),
        "next_warmup_ts": _opt_ts(raw.get("next_warmup_ts"), now_ts + random.randint(300, 1800)),
        "last_warmup_ts": _opt_ts(raw.get("last_warmup_ts"), 0),
        "validation_blocked": bool(raw.get("validation_blocked", False)),
        "validation_url": raw.get("validation_url") if raw.get("validation_blocked") else None,
        "validation_blocked_reason": raw.get("validation_blocked_reason") if raw.get("validation_blocked") else None,
        "gemini": {
            "quota_5h": g_5h,
            "quota_weekly": float(_opt_float(gemini_data.get("quota_weekly"), 1.0) or 0.0),
            "reset_time_5h": str(gemini_data.get("reset_time_5h", "")) if has_5h else "",
            "reset_time_weekly": str(gemini_data.get("reset_time_weekly", "")),
            "reset_time": str(gemini_data.get("reset_time", "")),
        },
        "claude": {
            "quota_5h": c_5h,
            "quota_weekly": float(_opt_float(claude_data.get("quota_weekly"), 1.0) or 0.0),
            "reset_time_5h": str(claude_data.get("reset_time_5h", "")) if has_5h else "",
            "reset_time_weekly": str(claude_data.get("reset_time_weekly", "")),
            "reset_time": str(claude_data.get("reset_time", "")),
        },
    }
    if is_ultra:
        rec["is_ultra"] = True
    if paid_tier_id:
        rec["paid_tier_id"] = paid_tier_id
    if paid_tier_name:
        rec["paid_tier_name"] = paid_tier_name
    if tier_display:
        rec["tier_display"] = tier_display
    if raw.get("id"):
        rec["id"] = str(raw["id"])
    if raw.get("claude_version"):
        rec["claude_version"] = str(raw["claude_version"])
    if isinstance(raw.get("claude_models"), list) and raw["claude_models"]:
        rec["claude_models"] = list(raw["claude_models"])
    if "claude_disabled" in raw:
        rec["claude_disabled"] = bool(raw["claude_disabled"])
    if "hdy_only" in raw:
        rec["hdy_only"] = bool(raw["hdy_only"])
    if "aicode_scope_missing" in raw and isinstance(raw.get("aicode_scope_missing"), bool):
        rec["aicode_scope_missing"] = raw["aicode_scope_missing"]
    norm_ch = normalize_oauth_channel(raw.get("oauth_channel"), default="")
    if raw.get("unified") is True:
        rec["unified"] = True
        rec["oauth_channel"] = OAUTH_CHANNEL_UNIFIED_884
    elif norm_ch in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884):
        rec["oauth_channel"] = norm_ch
    return rec


def _merge_parsed_record(parsed_map: Dict[str, Dict[str, Any]], norm: Dict[str, Any]) -> bool:
    """合入单条已归一化记录；返回 True 表示批次内重复邮箱并已择优合并。"""
    email = norm["email"]
    if email not in parsed_map:
        parsed_map[email] = norm
        return False
    prev = parsed_map[email]
    # 优先保留非空 refresh_token 与更新的 expiry_timestamp
    if norm.get("refresh_token") and not prev.get("refresh_token"):
        parsed_map[email] = norm
    elif norm.get("refresh_token") and int(norm.get("expiry_timestamp", 0)) >= int(prev.get("expiry_timestamp", 0)):
        merged = dict(prev)
        merged.update(norm)
        parsed_map[email] = merged
    return True


def _extract_from_json_obj(
    data: Any,
    parsed_map: Dict[str, Dict[str, Any]],
    stats: Dict[str, Any],
    source_label: str = "",
) -> str:
    """从已解析 JSON 对象中提取账号，返回识别格式标签。"""
    detected = ""
    container_keys = ("accounts", "data", "items", "users", "pool", "records", "list", "credentials", "entries")

    if isinstance(data, dict):
        # 1. 容器字段 (支持 dict 或 list，兼容 Hub 备份 / Antigravity Tools 列表包装)
        for ckey in container_keys:
            if ckey not in data:
                continue
            container = data[ckey]
            if isinstance(container, dict):
                detected = "hub_backup" if ckey == "accounts" else f"json_{ckey}_map"
                for email_key, acc_val in container.items():
                    stats["total_candidates"] += 1
                    norm = None
                    if isinstance(acc_val, dict):
                        norm = normalize_account_record(acc_val, default_email=str(email_key))
                    elif isinstance(acc_val, str) and _looks_like_email(str(email_key)) and _looks_like_token(acc_val):
                        norm = normalize_account_record({"email": email_key, "token": acc_val})
                    if norm:
                        if _merge_parsed_record(parsed_map, norm):
                            stats["duplicate_count"] += 1
                    else:
                        stats["skipped_count"] += 1
                return detected
            elif isinstance(container, list):
                detected = "antigravity_tools_list" if ckey == "accounts" else f"json_{ckey}_list"
                for item in container:
                    stats["total_candidates"] += 1
                    if isinstance(item, dict):
                        norm = normalize_account_record(item)
                        if norm:
                            if _merge_parsed_record(parsed_map, norm):
                                stats["duplicate_count"] += 1
                        else:
                            stats["skipped_count"] += 1
                    else:
                        stats["skipped_count"] += 1
                return detected

        # 2. 键为邮箱的映射 {"user@gmail.com": {...}} 或 {"user@gmail.com": "1//..."}
        email_keys = [k for k in data.keys() if _looks_like_email(str(k))]
        if email_keys:
            detected = "email_map"
            for email_key, acc_val in data.items():
                if not _looks_like_email(str(email_key)):
                    continue
                stats["total_candidates"] += 1
                norm = None
                if isinstance(acc_val, dict):
                    norm = normalize_account_record(acc_val, default_email=str(email_key))
                elif isinstance(acc_val, str) and _looks_like_token(acc_val):
                    norm = normalize_account_record({"email": email_key, "token": acc_val})
                if norm:
                    if _merge_parsed_record(parsed_map, norm):
                        stats["duplicate_count"] += 1
                else:
                    stats["skipped_count"] += 1
            return detected

        # 3. 单账号对象 {"email": "...", "refresh_token": "..."} 或 Antigravity Tools 单文件
        stats["total_candidates"] += 1
        norm = normalize_account_record(data)
        if norm:
            if _merge_parsed_record(parsed_map, norm):
                stats["duplicate_count"] += 1
            return "antigravity_tools_single" if isinstance(data.get("token"), dict) else "single_object"
        stats["skipped_count"] += 1
        return "invalid_json_object"

    if isinstance(data, list):
        detected = "json_array"
        for item in data:
            stats["total_candidates"] += 1
            if isinstance(item, dict):
                norm = normalize_account_record(item)
                if norm:
                    if _merge_parsed_record(parsed_map, norm):
                        stats["duplicate_count"] += 1
                else:
                    stats["skipped_count"] += 1
            elif isinstance(item, str):
                rec = _parse_text_line_to_record(item)
                if rec:
                    if _merge_parsed_record(parsed_map, rec):
                        stats["duplicate_count"] += 1
                else:
                    stats["skipped_count"] += 1
            else:
                stats["skipped_count"] += 1
        return detected

    return detected


def _parse_concatenated_json_stream(text: str, parsed_map: Dict[str, Dict[str, Any]], stats: Dict[str, Any]) -> bool:
    """支持 JSONL / NDJSON 以及多个连续拼接的 JSON 对象/数组。"""
    s = _strip_jsonc_and_trailing_commas(text).strip()
    if not s or s[0] not in "{[":
        return False
    decoder = json.JSONDecoder()
    idx = 0
    n = len(s)
    decoded_count = 0
    while idx < n:
        while idx < n and s[idx] in " \t\r\n,":
            idx += 1
        if idx >= n:
            break
        try:
            obj, end_idx = decoder.raw_decode(s, idx)
        except Exception:
            break
        decoded_count += 1
        _extract_from_json_obj(obj, parsed_map, stats)
        idx = end_idx
    return decoded_count > 0


def _parse_text_line_to_record(line: str) -> Optional[Dict[str, Any]]:
    """
    解析单行账号文本，支持常见分隔符：
    - email:refresh_token
    - email|refresh_token[|tier]
    - email----refresh_token
    - email,refresh_token[,access_token[,tier]]
    - email\trefresh_token
    - email refresh_token
    - email=foo@bar.com refresh_token=1//...
    """
    s = line.strip()
    if not s or s.startswith("#") or s.startswith("//"):
        return None

    # key=value 格式
    if "email=" in s.lower() and ("refresh_token=" in s.lower() or "token=" in s.lower() or "rt=" in s.lower()):
        kv: Dict[str, Any] = {}
        for part in re.split(r"[\s,;|&]+", s):
            if "=" in part:
                k, v = part.split("=", 1)
                kv[k.strip().lower()] = v.strip().strip("\"'")
        return normalize_account_record(kv)

    # 显式多字符分隔符优先
    parts: List[str] = []
    if "----" in s:
        parts = [p.strip() for p in s.split("----") if p.strip()]
    elif "\t" in s:
        parts = [p.strip() for p in s.split("\t") if p.strip()]
    elif "|" in s:
        parts = [p.strip() for p in s.split("|") if p.strip()]
    elif "," in s:
        try:
            row = next(csv.reader([s]))
            parts = [p.strip() for p in row if p.strip()]
        except Exception:
            parts = [p.strip() for p in s.split(",") if p.strip()]
    elif ";" in s:
        parts = [p.strip() for p in s.split(";") if p.strip()]
    elif ":" in s and not s.startswith("{"):
        # email:refresh_token (refresh_token 含 / 与 -，但可能带 proxy_url 含 :，先按邮箱切)
        first, rest = s.split(":", 1)
        if _looks_like_email(first.strip()):
            parts = [first.strip(), rest.strip()]
        else:
            parts = [p.strip() for p in s.split() if p.strip()]
    else:
        parts = [p.strip() for p in s.split() if p.strip()]

    if len(parts) < 2:
        return None

    email = ""
    rt = ""
    at = ""
    tier = ""
    proxy = ""
    for p in parts:
        pl = p.lower()
        if not email and _looks_like_email(p):
            email = p
        elif p.startswith("1//") and not rt:
            rt = p
        elif p.startswith("ya29.") and not at:
            at = p
        elif pl.startswith(("http://", "https://", "socks5://", "socks5h://")):
            proxy = p
        elif pl in ("ultra", "20x_ultra", "20x ultra", "pro", "paid_pro", "student_pro", "free_pro", "free"):
            tier = p
        elif not rt and email and _looks_like_token(p):
            rt = p

    if not email or (not rt and not at):
        return None

    raw_rec: Dict[str, Any] = {"email": email}
    if rt:
        raw_rec["refresh_token"] = rt
    if at:
        raw_rec["access_token"] = at
    if tier:
        raw_rec["tier"] = tier
    if proxy:
        raw_rec["proxy_url"] = proxy
    return normalize_account_record(raw_rec)


def _parse_csv_or_lines(text: str, parsed_map: Dict[str, Dict[str, Any]], stats: Dict[str, Any]) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        return ""

    # 1. 检测带表头的 CSV / TSV / 分号表
    first_line = lines[0]
    for delim in (",", "\t", ";", "|"):
        if delim not in first_line:
            continue
        try:
            header_cells = [c.strip().lower().replace(" ", "_").replace("-", "_") for c in next(csv.reader([first_line], delimiter=delim))]
        except Exception:
            continue
        email_aliases = {"email", "mail", "account", "account_email", "user_email", "user", "username"}
        token_aliases = {"refresh_token", "refreshtoken", "rt", "token", "oauth_refresh_token", "access_token", "accesstoken", "at"}
        if any(h in email_aliases for h in header_cells) and any(h in token_aliases for h in header_cells):
            reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delim)
            for row in reader:
                if not row:
                    continue
                clean_row = {
                    str(k or "").strip().lower().replace(" ", "_").replace("-", "_"): str(v or "").strip()
                    for k, v in row.items()
                    if k is not None
                }
                if not any(clean_row.values()):
                    continue
                stats["total_candidates"] += 1
                norm = normalize_account_record(clean_row)
                if norm:
                    if _merge_parsed_record(parsed_map, norm):
                        stats["duplicate_count"] += 1
                else:
                    stats["skipped_count"] += 1
            return "csv_table" if delim == "," else "tsv_table"

    # 2. 逐行自由格式 (JSONL 混合 / email:token / CSV 无表头)
    for ln in lines:
        s = ln.strip()
        stats["total_candidates"] += 1
        if s.startswith("{") and s.endswith("}"):
            ok_j, obj = _try_parse_json_lenient(s)
            if ok_j and isinstance(obj, dict):
                norm = normalize_account_record(obj)
                if norm:
                    if _merge_parsed_record(parsed_map, norm):
                        stats["duplicate_count"] += 1
                    continue
        norm = _parse_text_line_to_record(s)
        if norm:
            if _merge_parsed_record(parsed_map, norm):
                stats["duplicate_count"] += 1
        else:
            stats["skipped_count"] += 1

    return "txt_lines"


def parse_accounts_data_detailed(
    raw_input: Union[str, bytes, dict, list, None] = None,
    files: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    通用高兼容解析器：支持多文件批量解析、Hub 标准备份、Antigravity Tools 导出、
    JSON/JSONC/JSONL/NDJSON、带/无表头 CSV/TSV 与逐行 TXT (email:refresh_token 等)。
    """
    parsed_map: Dict[str, Dict[str, Any]] = {}
    stats: Dict[str, Any] = {
        "total_candidates": 0,
        "skipped_count": 0,
        "duplicate_count": 0,
        "warnings": [],
        "errors": [],
    }
    formats_seen: List[str] = []

    def _process_single(item: Union[str, bytes, dict, list], label: str = "") -> None:
        if item is None:
            return
        if isinstance(item, (dict, list)):
            fmt = _extract_from_json_obj(item, parsed_map, stats, source_label=label)
            if fmt:
                formats_seen.append(fmt)
            return
        try:
            text = _decode_raw_text(item)
        except ValueError as ve:
            prefix = f"[{label}] " if label else ""
            stats["errors"].append(f"{prefix}{ve}")
            return
        stripped = text.strip()
        if not stripped:
            return

        # 优先尝试标准 / 宽容 JSON (含 BOM / 注释 / 尾随逗号)
        ok_json, data = _try_parse_json_lenient(stripped)
        if ok_json and isinstance(data, (dict, list)):
            fmt = _extract_from_json_obj(data, parsed_map, stats, source_label=label)
            if fmt:
                formats_seen.append(fmt)
            return

        # 次选：多个拼接 JSON / JSONL / NDJSON
        before_n = len(parsed_map)
        if stripped.startswith(("{", "[")) and _parse_concatenated_json_stream(stripped, parsed_map, stats):
            if len(parsed_map) > before_n or stats["total_candidates"] > 0:
                formats_seen.append("jsonl")
                return

        # 兜底：CSV / TSV / 逐行 TXT (email:token / email|token / email,token)
        fmt = _parse_csv_or_lines(stripped, parsed_map, stats)
        if fmt:
            formats_seen.append(fmt)

    # 支持 {"files": [{"name": "...", "content": "..."}], "json_data": "..."} 复合载荷
    if isinstance(raw_input, dict) and isinstance(raw_input.get("files"), list) and files is None:
        files = raw_input.get("files")
        raw_input = raw_input.get("json_data") or raw_input.get("text") or ""

    if files:
        for f_idx, f_entry in enumerate(files):
            if isinstance(f_entry, dict):
                fname = str(f_entry.get("name") or f"file_{f_idx + 1}")
                fcontent = f_entry.get("content")
                if fcontent is not None:
                    _process_single(fcontent, label=fname)
            elif isinstance(f_entry, (str, bytes)):
                _process_single(f_entry, label=f"file_{f_idx + 1}")

    if raw_input is not None and raw_input != "":
        _process_single(raw_input)

    if stats["skipped_count"] > 0 and parsed_map:
        stats["warnings"].append(f"已跳过 {stats['skipped_count']} 条无效或不完整记录（缺少合法邮箱或 Token）")
    if stats["duplicate_count"] > 0:
        stats["warnings"].append(f"批次内合并了 {stats['duplicate_count']} 条重复邮箱记录")

    if len(formats_seen) > 1:
        detected_format = "multi_file"
    elif formats_seen:
        detected_format = formats_seen[0]
    else:
        detected_format = "unknown"

    return {
        "accounts": parsed_map,
        "detected_format": detected_format,
        "total_candidates": stats["total_candidates"],
        "valid_count": len(parsed_map),
        "skipped_count": stats["skipped_count"],
        "duplicate_count": stats["duplicate_count"],
        "warnings": stats["warnings"],
        "errors": stats["errors"],
    }


def parse_accounts_data(raw_input: Union[str, dict, list]) -> Dict[str, Dict[str, Any]]:
    """
    通用解析器：输入字符串、字典或列表，返回清洗后的 {email: account_record} 映射。
    """
    return parse_accounts_data_detailed(raw_input).get("accounts", {})


def preview_accounts_payload(
    payload: Union[str, bytes, dict, list, None] = None,
    accounts_file: str = HUB_ACCOUNTS_FILE,
    files: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    无副作用导入预检：解析并比对当前账号池，返回新增/更新/跳过/格式/邮箱预览。
    """
    res = parse_accounts_data_detailed(payload, files=files)
    parsed = res["accounts"]

    existing_emails = set()
    if os.path.exists(accounts_file):
        try:
            with open(accounts_file, "r", encoding="utf-8") as f:
                hub_data = json.load(f)
            existing_emails = {str(k).strip().lower() for k in (hub_data.get("accounts") or {}).keys()}
        except Exception:
            pass

    will_add = [e for e in parsed.keys() if e not in existing_emails]
    will_update = [e for e in parsed.keys() if e in existing_emails]
    preview_items = [
        {
            "email": e,
            "tier": rec.get("tier_display") or ("20x ULTRA" if rec.get("is_ultra") else rec.get("tier", "PRO")),
            "action": "update" if e in existing_emails else "add",
            "has_rt": bool(rec.get("refresh_token")),
        }
        for e, rec in parsed.items()
    ]

    ok = len(parsed) > 0
    if not ok:
        err_msg = res["errors"][0] if res["errors"] else "未能从输入中识别出任何有效账号凭据（需包含合法邮箱与 Refresh/Access Token）"
    else:
        err_msg = ""

    return {
        "ok": ok,
        "detected_format": res["detected_format"],
        "valid_count": len(parsed),
        "add_count": len(will_add),
        "update_count": len(will_update),
        "skipped_count": res["skipped_count"],
        "duplicate_count": res["duplicate_count"],
        "items": preview_items[:50],
        "warnings": res["warnings"],
        "errors": res["errors"],
        "message": err_msg,
    }


def import_accounts_payload_detailed(
    payload: Union[str, bytes, dict, list, None] = None,
    accounts_file: str = HUB_ACCOUNTS_FILE,
    files: Optional[List[Dict[str, Any]]] = None,
    clear_blocked: bool = False,
) -> Dict[str, Any]:
    """
    批量导入或合并账号，返回结构化详情字典。
    默认保留已有账号的 validation_blocked 显式阻断标记，仅在 clear_blocked=True 时清除。
    """
    res = parse_accounts_data_detailed(payload, files=files)
    parsed = res["accounts"]
    if not parsed:
        err_msg = res["errors"][0] if res["errors"] else "未能从输入中识别出任何有效的账号凭据（需包含合法 email 与 refresh_token）"
        return {
            "ok": False,
            "added": 0,
            "updated": 0,
            "skipped": res["skipped_count"],
            "duplicate": res["duplicate_count"],
            "detected_format": res["detected_format"],
            "emails": [],
            "warnings": res["warnings"],
            "message": err_msg,
        }

    has_unified_client = get_unified_oauth_client_config() is not None
    added_count = 0
    updated_count = 0

    lock_base_dir = _resolve_lock_base_dir(accounts_file)
    with HubAccountsFileLock(base_dir=lock_base_dir, timeout_sec=15.0):
        # 严格读取现有账本：文件不存在允许初始化，但损坏/不可读时禁止静默重置清库
        default_hub = {"active_email": "", "accounts": {}, "last_updated": int(time.time())}
        try:
            hub_data = read_json_strict(
                accounts_file,
                missing_ok=True,
                default=default_hub,
                expect_type=dict,
            )
        except (StorageCorruptError, OSError) as exc:
            logger.error(f"拒绝覆盖损坏或不可读的账本 {accounts_file}: {exc}")
            return {
                "ok": False,
                "added": 0,
                "updated": 0,
                "skipped": res["skipped_count"],
                "duplicate": res["duplicate_count"],
                "detected_format": res["detected_format"],
                "emails": [],
                "warnings": res["warnings"],
                "message": f"账号底表损坏或不可读，已中止导入以防止数据覆盖: {exc}",
            }

        existing_accounts = hub_data.get("accounts")
        if not isinstance(existing_accounts, dict):
            logger.error(
                f"拒绝覆盖结构异常的账本 {accounts_file}: accounts 字段类型为 {type(existing_accounts).__name__}"
            )
            return {
                "ok": False,
                "added": 0,
                "updated": 0,
                "skipped": res["skipped_count"],
                "duplicate": res["duplicate_count"],
                "detected_format": res["detected_format"],
                "emails": [],
                "warnings": res["warnings"],
                "message": f"账号底表损坏或不可读，已中止导入以防止数据覆盖: accounts 字段非字典 ({type(existing_accounts).__name__})",
            }

        for email, new_rec in parsed.items():
            if email in existing_accounts:
                # 智能更新已有账号凭据与元数据，保留原有的调度与预热进度
                cur = existing_accounts[email]
                now_imp_ts = int(time.time())
                cur_channel = normalize_oauth_channel(cur.get("oauth_channel"), default="")
                new_channel = normalize_oauth_channel(new_rec.get("oauth_channel"), default="")
                is_cur_legacy = cur_channel == OAUTH_CHANNEL_LEGACY_10710 or (
                    not cur_channel and bool(cur.get("refresh_token"))
                )
                is_new_unified = is_unified_channel(new_channel) or (
                    not new_channel and is_unified_channel(detect_oauth_channel(new_rec))
                )
                block_channel_overwrite = (
                    is_cur_legacy
                    and is_new_unified
                    and not has_unified_client
                )
                if block_channel_overwrite:
                    logger.warning(
                        f"保护 legacy_10710 凭据不被无密钥 unified_884 覆盖: {email}"
                    )
                else:
                    if new_channel in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884):
                        cur["oauth_channel"] = new_channel
                    if new_rec.get("refresh_token"):
                        old_rt = cur.get("refresh_token")
                        if old_rt != new_rec["refresh_token"]:
                            if is_cur_legacy and old_rt:
                                cur["legacy_refresh_token_backup"] = old_rt
                            cur["credentials_updated_ts"] = now_imp_ts
                        cur["refresh_token"] = new_rec["refresh_token"]
                    if new_rec.get("access_token"):
                        cur["access_token"] = new_rec["access_token"]
                        cur["expires_at"] = new_rec.get("expires_at") or cur.get("expires_at")
                        cur["expiry_timestamp"] = new_rec.get("expiry_timestamp") or cur.get("expiry_timestamp")
                        cur.setdefault("credentials_updated_ts", now_imp_ts)
                    if "aicode_scope_missing" in new_rec and isinstance(new_rec.get("aicode_scope_missing"), bool):
                        if new_rec["aicode_scope_missing"] is False:
                            cur["aicode_scope_missing"] = False
                            cur.pop("token_refresh_error", None)
                            cur.pop("token_refresh_error_ts", None)
                            if isinstance(cur.get("token"), dict):
                                cur["token"]["aicode_scope_missing"] = False
                        else:
                            cur["aicode_scope_missing"] = True
                            if isinstance(cur.get("token"), dict):
                                cur["token"]["aicode_scope_missing"] = True

                # 保留原账本已存在的 validation_blocked=True，除非显式传入 clear_blocked=True
                if cur.get("validation_blocked") is True:
                    if clear_blocked:
                        cur["validation_blocked"] = False
                        cur["validation_url"] = None
                        cur["validation_blocked_reason"] = None
                        cur["validation_cooldown_until"] = 0
                        cur["validation_updated_ts"] = now_imp_ts
                elif new_rec.get("validation_blocked"):
                    cur["validation_blocked"] = True
                    cur["validation_url"] = new_rec.get("validation_url")
                    cur["validation_blocked_reason"] = new_rec.get("validation_blocked_reason")
                    cur["validation_updated_ts"] = now_imp_ts

                if new_rec.get("tier"):
                    cur["tier"] = new_rec["tier"]
                    cur["pro"] = bool(new_rec.get("pro"))
                    cur["has_5h"] = bool(new_rec.get("has_5h", True))
                if new_rec.get("is_ultra"):
                    cur["is_ultra"] = True
                for meta_key in ("paid_tier_id", "paid_tier_name", "tier_display", "proxy_url"):
                    if new_rec.get(meta_key):
                        cur[meta_key] = new_rec[meta_key]
                # 若已有配额为初始占位值 (1.0 且无 reset)，而新导入有真实配额，则更新
                if new_rec.get("gemini", {}).get("reset_time_5h") and not cur.get("gemini", {}).get("reset_time_5h"):
                    cur["gemini"] = new_rec["gemini"]
                if new_rec.get("claude", {}).get("reset_time_5h") and not cur.get("claude", {}).get("reset_time_5h"):
                    cur["claude"] = new_rec["claude"]
                updated_count += 1
            else:
                # 全新账号
                existing_accounts[email] = new_rec
                added_count += 1

        hub_data["accounts"] = existing_accounts
        if not hub_data.get("active_email") and existing_accounts:
            hub_data["active_email"] = next(iter(existing_accounts.keys()))
        hub_data["last_updated"] = int(time.time())

        ok = _atomic_write_json(accounts_file, hub_data)

    if ok:
        skip_suffix = f"，跳过无效: {res['skipped_count']}" if res["skipped_count"] > 0 else ""
        msg = f"成功导入 {added_count + updated_count} 个账号（新增: {added_count}，更新: {updated_count}{skip_suffix}）"
        logger.info(f"✅ {msg}")
        return {
            "ok": True,
            "added": added_count,
            "updated": updated_count,
            "skipped": res["skipped_count"],
            "duplicate": res["duplicate_count"],
            "detected_format": res["detected_format"],
            "emails": list(parsed.keys()),
            "warnings": res["warnings"],
            "message": msg,
        }
    return {
        "ok": False,
        "added": 0,
        "updated": 0,
        "skipped": res["skipped_count"],
        "duplicate": res["duplicate_count"],
        "detected_format": res["detected_format"],
        "emails": [],
        "warnings": res["warnings"],
        "message": "原子写入账号底表文件失败",
    }


def import_accounts_payload(
    payload: Union[str, dict, list],
    accounts_file: str = HUB_ACCOUNTS_FILE,
    files: Optional[List[Dict[str, Any]]] = None,
    clear_blocked: bool = False,
) -> Tuple[bool, int, int, str]:
    """
    批量导入或合并账号（向后兼容 4 元组返回值）：
    返回: (成功状态, 新增数量, 更新数量, 消息文本)
    """
    detail = import_accounts_payload_detailed(
        payload,
        accounts_file=accounts_file,
        files=files,
        clear_blocked=clear_blocked,
    )
    return bool(detail["ok"]), int(detail["added"]), int(detail["updated"]), str(detail["message"])


def export_accounts_backup(accounts_file: str = HUB_ACCOUNTS_FILE) -> Dict[str, Any]:
    """
    全量导出当前 Hub 账号池备份 JSON。
    """
    if not os.path.exists(accounts_file):
        return {"version": "v2.28.0", "active_email": "", "accounts": {}, "exported_at": int(time.time())}
    try:
        with open(accounts_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["exported_at"] = int(time.time())
        data["version"] = "v2.28.0"
        return data
    except Exception as e:
        logger.error(f"导出账号数据异常: {e}")
        return {"error": str(e), "accounts": {}}


def build_google_oauth_url(redirect_uri: str, state: str = "", login_hint: str = "") -> str:
    """
    构造与 Antigravity Tools (oauth.rs#L17-L48) 100% 同源的 Google OAuth 2.0 授权 URL。
    """
    params = [
        ("client_id", OAUTH_CLIENT_ID),
        ("redirect_uri", redirect_uri),
        ("response_type", "code"),
        ("scope", " ".join(OAUTH_SCOPES)),
        ("access_type", "offline"),
        ("prompt", "consent"),
        ("include_granted_scopes", "true")
    ]
    if state:
        params.append(("state", state))
    hint = str(login_hint or "").strip()
    if hint:
        params.append(("login_hint", hint))
    return f"{OAUTH_AUTH_URL}?{urllib.parse.urlencode(params)}"


def exchange_oauth_code_and_ingest(
    code_or_url: str,
    redirect_uri: str,
    accounts_file: str = HUB_ACCOUNTS_FILE
) -> Tuple[bool, str, str]:
    """
    【Google OAuth 2.0 授权码自动换取 Refresh Token 与邮箱并入库】
    支持直接传入回调 code 或完整回调 URL (如 http://127.0.0.1:18088/oauth-callback?code=4/0A...)。
    返回: (成功状态, email, 消息文本)
    """
    raw = str(code_or_url or "").strip()
    if not raw:
        return False, "", "授权码 (code) 或回调链接不能为空"

    code = raw
    effective_redirect_uri = redirect_uri
    if raw.startswith("http://") or raw.startswith("https://") or "code=" in raw:
        try:
            if "://" not in raw and "?" not in raw:
                raw = "?" + raw
            parsed_u = urllib.parse.urlparse(raw)
            qs = urllib.parse.parse_qs(parsed_u.query)
            if "code" in qs and qs["code"]:
                code = qs["code"][0].strip()
            if parsed_u.scheme and parsed_u.netloc and parsed_u.path:
                effective_redirect_uri = f"{parsed_u.scheme}://{parsed_u.netloc}{parsed_u.path}"
        except Exception:
            pass

    if not code:
        return False, "", "未能从回调链接中提取出有效授权码 (code)"

    ctx = ssl.create_default_context()
    # 1. 用 code 换取 access_token 与 refresh_token
    token_params = urllib.parse.urlencode({
        "client_id": OAUTH_CLIENT_ID,
        "client_secret": OAUTH_CLIENT_SECRET,
        "code": code,
        "redirect_uri": effective_redirect_uri,
        "grant_type": "authorization_code"
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            OAUTH_TOKEN_URL,
            data=token_params,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": NATIVE_OAUTH_USER_AGENT
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
            token_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as he:
        err_body = he.read().decode("utf-8", errors="ignore")
        logger.error(f"OAuth Token 交换 HTTP {he.code}: {err_body}")
        return False, "", f"Google OAuth 令牌交换失败 (HTTP {he.code}): {err_body[:160]}"
    except Exception as e:
        logger.error(f"OAuth Token 交换异常: {e}")
        return False, "", f"Google OAuth 令牌交换网络异常: {e}"

    access_token = str(token_data.get("access_token") or "").strip()
    refresh_token = str(token_data.get("refresh_token") or "").strip()
    expires_in = int(token_data.get("expires_in") or 3600)

    if not access_token:
        return False, "", "Google 未返回有效 access_token"
    if not refresh_token:
        return False, "", "未获取到 Refresh Token，请在 Google 授权页重新点击同意授权"

    # 2. 用 access_token 查询 userinfo 获取真实邮箱与昵称
    email = ""
    name = ""
    t_info: Optional[Dict[str, Any]] = None
    try:
        u_req = urllib.request.Request(
            OAUTH_USERINFO_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "User-Agent": NATIVE_OAUTH_USER_AGENT
            },
            method="GET"
        )
        with urllib.request.urlopen(u_req, timeout=10, context=ctx) as u_resp:
            u_info = json.loads(u_resp.read().decode("utf-8"))
            email = str(u_info.get("email") or "").strip().lower()
            name = str(u_info.get("name") or "").strip()
    except Exception as e:
        logger.warning(f"获取 userinfo 失败，尝试 tokeninfo 兜底: {e}")

    if not email:
        try:
            t_body = urllib.parse.urlencode({"access_token": access_token}).encode("utf-8")
            t_req = urllib.request.Request(
                "https://oauth2.googleapis.com/tokeninfo",
                data=t_body,
                headers={
                    "User-Agent": NATIVE_OAUTH_USER_AGENT,
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                method="POST",
            )
            with urllib.request.urlopen(t_req, timeout=8, context=ctx) as t_resp:
                parsed_ti = json.loads(t_resp.read().decode("utf-8"))
                if isinstance(parsed_ti, dict):
                    t_info = parsed_ti
                    email = str(t_info.get("email") or "").strip().lower()
        except Exception as e:
            return False, "", f"无法获取授权账号邮箱信息: {type(e).__name__}"

    if not email or "@" not in email:
        return False, "", "未能从 Google 授权凭据中解析出有效邮箱地址"

    # 3. 精确核验 aicode scope（在获取文件锁前完成全部 HTTP I/O；严禁将含 access_token 的 URL 打入日志）
    raw_scope = str(token_data.get("scope") or "").strip()
    if not raw_scope and isinstance(t_info, dict):
        raw_scope = str(t_info.get("scope") or "").strip()
    if not raw_scope:
        try:
            ti_body = urllib.parse.urlencode({"access_token": access_token}).encode("utf-8")
            ti_req = urllib.request.Request(
                "https://oauth2.googleapis.com/tokeninfo",
                data=ti_body,
                headers={
                    "User-Agent": NATIVE_OAUTH_USER_AGENT,
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                method="POST",
            )
            with urllib.request.urlopen(ti_req, timeout=6, context=ctx) as ti_resp:
                parsed_ti2 = json.loads(ti_resp.read().decode("utf-8"))
                if isinstance(parsed_ti2, dict):
                    raw_scope = str(parsed_ti2.get("scope") or "").strip()
        except Exception as e:
            logger.warning(f"OAuth tokeninfo scope 核验跳过 ({email}): {type(e).__name__}")

    scope_missing_verified: Optional[bool] = None
    if raw_scope:
        granted_scopes = set(raw_scope.split())
        scope_missing_verified = (AICODE_SCOPE not in granted_scopes)

    now_ts = int(time.time())
    exp_ts = now_ts + expires_in
    record: Dict[str, Any] = {
        "email": email,
        "name": name or email.split("@")[0],
        "tier": "PRO",
        "refresh_token": refresh_token,
        "access_token": access_token,
        "expiry_timestamp": exp_ts,
        "expires_at": exp_ts
    }
    if scope_missing_verified is not None:
        record["aicode_scope_missing"] = scope_missing_verified
    ok, added, updated, msg = import_accounts_payload([record], accounts_file=accounts_file)
    if ok:
        action_label = "新增入库" if added > 0 else "刷新凭据"
        return True, email, f"Google OAuth 授权成功！账号 {email} 已自动{action_label}"
    return False, email, msg


def probe_ide_import_sources(accounts_file: str = HUB_ACCOUNTS_FILE) -> Dict[str, Any]:
    """
    无弹窗、只读探测本机 IDE 登录态与旧版 Antigravity Tools 目录，用于导入弹窗展示实时状态。
    """
    ide_email = ""
    if os.path.exists(GOOGLE_ACCOUNTS_PATH):
        try:
            with open(GOOGLE_ACCOUNTS_PATH, "r", encoding="utf-8") as f:
                g_acc = json.load(f)
            ide_email = str(g_acc.get("active") or "").strip().lower()
        except Exception:
            pass

    existing_emails = set()
    if os.path.exists(accounts_file):
        try:
            with open(accounts_file, "r", encoding="utf-8") as f:
                hub_data = json.load(f)
            existing_emails = {str(k).strip().lower() for k in (hub_data.get("accounts") or {}).keys()}
        except Exception:
            pass

    legacy_count = 0
    if os.path.exists(LEGACY_INDEX):
        try:
            with open(LEGACY_INDEX, "r", encoding="utf-8") as f:
                ext_idx = json.load(f)
            legacy_count = len(ext_idx.get("accounts") or [])
        except Exception:
            legacy_count = 0

    return {
        "ok": True,
        "platform": sys.platform,
        "ide_active_email": ide_email,
        "already_in_hub": bool(ide_email and ide_email in existing_emails),
        "legacy_tools_count": legacy_count,
    }


def ingest_system_keychain_or_creds(accounts_file: str = HUB_ACCOUNTS_FILE) -> Tuple[bool, str, str]:
    """
    【从当前 IDE/系统钥匙串一键吸纳】
    通过 credential_contract 统一读取活跃槽位凭据与通道标识，无 884 密钥时严禁覆盖 legacy_10710。
    返回: (成功状态, email, 消息文本)
    """
    at = ""
    rt = ""
    detected_email = ""
    detected_channel = OAUTH_CHANNEL_UNKNOWN

    # 1. 通过统一凭据契约按 active() 语义读取系统钥匙串
    try:
        kd, detected_channel, kc_status = read_active_system_credential(timeout=10.0)
        detected_channel = normalize_oauth_channel(detected_channel, default=OAUTH_CHANNEL_UNKNOWN)
        if kc_status == "OK" and isinstance(kd, dict):
            tok = kd.get("token") if isinstance(kd.get("token"), dict) else {}
            at = str(tok.get("access_token") or kd.get("access_token") or "").strip()
            rt = str(tok.get("refresh_token") or kd.get("refresh_token") or "").strip()
            if kd.get("id_token_email"):
                detected_email = str(kd.get("id_token_email") or "").strip().lower()
    except Exception:
        pass

    # 2. 探测 Token 所属邮箱
    if at and not detected_email:
        try:
            t_qs = urllib.parse.urlencode({"access_token": at})
            t_url = f"https://oauth2.googleapis.com/tokeninfo?{t_qs}"
            req = urllib.request.Request(t_url, headers={"User-Agent": "AntigravityHub/2.28"})
            ctx = ssl.create_default_context()
            with urllib.request.urlopen(req, timeout=3, context=ctx) as r:
                t_info = json.loads(r.read().decode("utf-8"))
                detected_email = str(t_info.get("email") or "").strip().lower()
        except Exception:
            pass

    # 3. 兜底从 google_accounts.json 获取
    if not detected_email and os.path.exists(GOOGLE_ACCOUNTS_PATH):
        try:
            with open(GOOGLE_ACCOUNTS_PATH, "r", encoding="utf-8") as f:
                g_acc = json.load(f)
                detected_email = str(g_acc.get("active") or "").strip().lower()
        except Exception:
            pass

    if not detected_email or "@" not in detected_email:
        return False, "", "未在系统钥匙串中探测到有效 Antigravity 登录凭据，请先在 IDE 中完成登录！"

    if not rt and not at:
        return False, detected_email, f"探测到账号 {detected_email}，但未能获取到有效凭据 Token"

    # 组装账号记录并导入（附带 oauth_channel，无 884 密钥时由合并层阻止覆盖 legacy_10710）
    record: Dict[str, Any] = {
        "email": detected_email,
        "tier": "PRO",
        "refresh_token": rt,
        "access_token": at,
    }
    if detected_channel in (OAUTH_CHANNEL_LEGACY_10710, OAUTH_CHANNEL_UNIFIED_884):
        record["oauth_channel"] = detected_channel
    ok, added, updated, msg = import_accounts_payload([record], accounts_file=accounts_file)
    if ok:
        action_desc = "新账号纳管入库" if added > 0 else "凭据同步更新"
        return True, detected_email, f"成功从 IDE 钥匙串完成【{action_desc}】: {detected_email}"
    return False, detected_email, msg


def legacy_import_antigravity_tools(accounts_file: str = HUB_ACCOUNTS_FILE) -> bool:
    """
    旧版 .antigravity_tools 单向只读迁移适配器（仅在无数据时作为初始化检测）。
    """
    if not os.path.exists(LEGACY_INDEX):
        return False

    try:
        with open(LEGACY_INDEX, "r", encoding="utf-8") as f:
            ext_idx = json.load(f)
    except Exception:
        return False

    account_ids = ext_idx.get("accounts", [])
    if not account_ids:
        return False

    records = []
    for acc_item in account_ids:
        aid = acc_item.get("id") if isinstance(acc_item, dict) else str(acc_item)
        if not aid:
            continue
        detail_path = os.path.join(LEGACY_DETAILS_DIR, f"{aid}.json")
        if not os.path.exists(detail_path):
            continue
        try:
            with open(detail_path, "r", encoding="utf-8") as df:
                d = json.load(df)
            norm = normalize_account_record(d)
            if norm:
                norm["id"] = aid
                records.append(norm)
        except Exception:
            continue

    if records:
        ok, added, updated, _ = import_accounts_payload(records, accounts_file=accounts_file)
        if ok and ext_idx.get("active_email"):
            try:
                with HubAccountsFileLock(base_dir=_resolve_lock_base_dir(accounts_file), timeout_sec=15.0):
                    cur = read_json_strict(accounts_file, missing_ok=False, expect_type=dict)
                    accounts = cur.get("accounts")
                    if isinstance(accounts, dict) and ext_idx["active_email"] in accounts:
                        cur["active_email"] = ext_idx["active_email"]
                        _atomic_write_json(accounts_file, cur)
            except Exception:
                pass
        return ok
    return False


def import_accounts_read_only(accounts_file: str = HUB_ACCOUNTS_FILE) -> bool:
    """
    Hub 首次初始化自检入口：
    1. 优先尝试从 IDE 活跃钥匙串吸纳（零门槛原生自适应）；
    2. 若无钥匙串，检查是否存在 legacy 旧版目录迁移；
    3. 绝不向外部目录回写一字节。
    """
    os.makedirs(os.path.dirname(os.path.abspath(accounts_file)), exist_ok=True)
    if os.path.exists(accounts_file):
        return True

    # 先尝试 Keychain 嗅探
    ok, email, _ = ingest_system_keychain_or_creds(accounts_file=accounts_file)
    if ok:
        logger.info(f"✨ 首次启动自动从系统钥匙串吸纳初始账号: {email}")
        return True

    # 再尝试 Legacy 迁移
    if legacy_import_antigravity_tools(accounts_file=accounts_file):
        logger.info("✨ 首次启动已从旧版数据平滑完成初始化迁移")
        return True

    logger.info("ℹ️ 全新纯净环境初始化完成，当前账号池为空，等待用户添加新账号")
    return False


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Antigravity Hub 导入导出与纳管 CLI")
    parser.add_argument("--export", type=str, help="导出账号备份到指定 JSON 文件")
    parser.add_argument("--import", dest="import_file", type=str, help="从指定 JSON 文件导入账号")
    parser.add_argument("--sync-active", action="store_true", help="从当前系统钥匙串/IDE 吸纳活跃账号")
    args = parser.parse_args()

    if args.export:
        data = export_accounts_backup()
        with open(args.export, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"✅ 账号数据已成功导出至: {args.export} (包含 {len(data.get('accounts', {}))} 个账号)")
    elif args.import_file:
        with open(args.import_file, "r", encoding="utf-8") as f:
            content = f.read()
        ok, added, updated, msg = import_accounts_payload(content)
        print(f"{'✅' if ok else '❌'} {msg}")
    elif args.sync_active:
        ok, email, msg = ingest_system_keychain_or_creds()
        print(f"{'✅' if ok else '❌'} {msg}")
    else:
        parser.print_help()
