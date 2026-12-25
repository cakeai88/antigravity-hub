#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/antiban.py - 反风控指纹对齐、错峰抖动、403 精细分诊与快照防覆盖核心模块
=============================================================================
对齐上游 lbjlaq/Antigravity-Manager 实践：
1. 本机官方客户端 (version, cl) 动态 User-Agent 指纹对齐（含进程内单例缓存与稳态回退 2.36.0）；
2. 多账号批量刷新与 Token 续签随机错峰抖动（单账号 0 延迟，多账号按槽位与让位抖动打散）；
3. 403 精细分诊与 10 分钟临时验证冷却（严格按优先级区分 region/tos/validation/ineligible/generic）；
4. 防旧/已过期配额快照覆盖更新的有效配额桶。
"""

import json
import os
import platform
import plistlib
import random
import re
import struct
import sys
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_OFFICIAL_VERSION = "2.36.0"
DEFAULT_OFFICIAL_CL = ""
VALIDATION_COOLDOWN_SECONDS = 600  # 10 分钟临时验证冷却

_FINGERPRINT_LOCK = threading.Lock()
_CACHED_FINGERPRINT: Optional[Tuple[str, str]] = None

_SEMVER_RE = re.compile(r"^(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)$")
_URL_RE = re.compile(r"https://[^\s\"'<>\\]+")


def _extract_version_cl_from_mapping(obj: Any) -> Tuple[str, str]:
    """从 package.json 或 product.json 字典中成对提取 (version, cl)。"""
    if not isinstance(obj, dict):
        return "", ""
    raw_ver = str(obj.get("antigravityVersion") or obj.get("version") or "").strip()
    m = _SEMVER_RE.match(raw_ver)
    ver = m.group(1) if m else ""
    if not ver:
        return "", ""
    raw_cl = (
        obj.get("cl")
        or obj.get("antigravityCl")
        or obj.get("buildCl")
        or obj.get("changelist")
        or ""
    )
    cl = str(raw_cl).strip() if raw_cl is not None else ""
    return ver, cl


def _read_asar_entries(asar_path: str, target_names: Tuple[str, ...]) -> Dict[str, bytes]:
    """轻量只读解析 Electron app.asar 头部，按文件名提取顶层 JSON 字节切片。"""
    results: Dict[str, bytes] = {}
    if not os.path.isfile(asar_path):
        return results
    try:
        with open(asar_path, "rb") as f:
            prefix = f.read(16)
            if len(prefix) < 16:
                return results
            header_pickle_size = struct.unpack("<I", prefix[4:8])[0]
            header_len = struct.unpack("<I", prefix[12:16])[0]
            if header_len <= 0 or header_len > 32 * 1024 * 1024:
                return results
            header_raw = f.read(header_len)
            if len(header_raw) < header_len:
                return results
            header_str = header_raw.decode("utf-8", errors="ignore").rstrip("\x00")
            last_brace = header_str.rfind("}")
            if last_brace != -1:
                header_str = header_str[: last_brace + 1]
            header = json.loads(header_str)
            files_map = header.get("files") if isinstance(header, dict) else None
            if not isinstance(files_map, dict):
                return results
            data_base = 8 + header_pickle_size
            for name in target_names:
                entry = files_map.get(name)
                if not isinstance(entry, dict):
                    continue
                offset = entry.get("offset")
                size = entry.get("size")
                if offset is None or size is None:
                    continue
                off_i = int(offset)
                size_i = int(size)
                if off_i < 0 or size_i <= 0 or size_i > 8 * 1024 * 1024:
                    continue
                f.seek(data_base + off_i)
                results[name] = f.read(size_i)
    except Exception:
        return results
    return results


def _probe_app_resources_dir(resources_dir: str) -> Tuple[str, str]:
    """扫描 resources 目录（优先解包 app 目录，其次 app.asar）成对提取 (version, cl)。"""
    if not resources_dir or not os.path.isdir(resources_dir):
        return "", ""

    app_dir = os.path.join(resources_dir, "app")
    for fname in ("product.json", "package.json"):
        fpath = os.path.join(app_dir, fname)
        if os.path.isfile(fpath):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                ver, cl = _extract_version_cl_from_mapping(data)
                if ver:
                    return ver, cl
            except Exception:
                pass

    asar_path = os.path.join(resources_dir, "app.asar")
    entries = _read_asar_entries(asar_path, ("product.json", "package.json"))
    for fname in ("product.json", "package.json"):
        raw = entries.get(fname)
        if not raw:
            continue
        try:
            text = raw.decode("utf-8", errors="ignore")
            first_brace = text.find("{")
            last_brace = text.rfind("}")
            if first_brace == -1 or last_brace < first_brace:
                continue
            data = json.loads(text[first_brace : last_brace + 1])
            ver, cl = _extract_version_cl_from_mapping(data)
            if ver:
                return ver, cl
        except Exception:
            pass
    return "", ""


def _probe_macos_info_plist(mac_app_dir: str) -> Tuple[str, str]:
    """兜底读取 macOS Antigravity.app/Contents/Info.plist 中的版本与构建号。"""
    plist_path = os.path.join(mac_app_dir, "Contents", "Info.plist")
    if not os.path.isfile(plist_path):
        return "", ""
    try:
        with open(plist_path, "rb") as f:
            plist_data = plistlib.load(f)
        if not isinstance(plist_data, dict):
            return "", ""
        raw_ver = str(plist_data.get("CFBundleShortVersionString") or "").strip()
        m = _SEMVER_RE.match(raw_ver)
        if not m:
            return "", ""
        cl = str(plist_data.get("AntigravityCL") or plist_data.get("CFBundleVersion") or "").strip()
        return m.group(1), cl
    except Exception:
        return "", ""


def detect_official_client_fingerprint(
    linux_app_dir: str = "/opt/Antigravity",
    mac_app_dir: str = "/Applications/Antigravity.app",
    force_refresh: bool = False,
) -> Tuple[str, str]:
    """
    扫描本机官方 Antigravity 客户端安装目录，成对提取 (version, cl)。
    使用默认路径时启用进程内单例缓存；提取失败优雅回退官方稳态基准 (2.36.0, "")。
    """
    global _CACHED_FINGERPRINT
    use_cache = (
        not force_refresh
        and linux_app_dir == "/opt/Antigravity"
        and mac_app_dir == "/Applications/Antigravity.app"
    )
    if use_cache:
        with _FINGERPRINT_LOCK:
            if _CACHED_FINGERPRINT is not None:
                return _CACHED_FINGERPRINT

    ver, cl = "", ""
    if sys.platform == "darwin":
        ver, cl = _probe_app_resources_dir(os.path.join(mac_app_dir, "Contents", "Resources"))
        if not ver:
            ver, cl = _probe_macos_info_plist(mac_app_dir)
    else:
        ver, cl = _probe_app_resources_dir(os.path.join(linux_app_dir, "resources"))
        if not ver and os.path.isdir(mac_app_dir):
            ver, cl = _probe_app_resources_dir(os.path.join(mac_app_dir, "Contents", "Resources"))

    if not ver:
        ver, cl = DEFAULT_OFFICIAL_VERSION, DEFAULT_OFFICIAL_CL

    result = (ver, cl)
    if use_cache:
        with _FINGERPRINT_LOCK:
            _CACHED_FINGERPRINT = result
    return result


def clear_fingerprint_cache() -> None:
    """清空进程内官方客户端指纹单例缓存（主要用于单元测试）。"""
    global _CACHED_FINGERPRINT
    with _FINGERPRINT_LOCK:
        _CACHED_FINGERPRINT = None


def format_client_user_agent(version: str = "", cl: str = "") -> str:
    """根据官方 (version, cl) 与当前宿主机系统架构格式化标准 User-Agent。"""
    ver = str(version or DEFAULT_OFFICIAL_VERSION).strip() or DEFAULT_OFFICIAL_VERSION
    os_name = "darwin" if sys.platform == "darwin" else ("windows" if sys.platform.startswith("win") else "linux")
    mach = (platform.machine() or "").lower()
    if mach in ("arm64", "aarch64"):
        arch = "arm64"
    elif mach in ("x86_64", "amd64", "x64"):
        arch = "amd64"
    else:
        arch = mach or "amd64"
    return f"antigravity/{ver} {os_name}/{arch}"


def compute_refresh_slot_delays_ms(
    total: int,
    max_concurrency: int = 2,
    rng: Optional[random.Random] = None,
) -> List[int]:
    """
    计算多账号批量刷新的错峰延迟（单位毫秒）：
    - 单账号 (total <= 1) 保持 0 延迟，绝不拖慢单点交互；
    - 多账号按槽位 250ms * slot + random(0 到 250ms) 与让位抖动 random(0 到 350ms) 打散突发请求。
    """
    n = int(total or 0)
    if n <= 0:
        return []
    if n == 1:
        return [0]
    conc = max(1, int(max_concurrency or 1))
    r = rng if rng is not None else random
    delays: List[int] = []
    for idx in range(n):
        slot = idx % conc
        slot_ms = 250 * slot + r.randint(0, 250)
        yield_jitter_ms = r.randint(0, 350)
        delays.append(slot_ms + yield_jitter_ms)
    return delays


def compute_token_refresh_jitter_sec(
    total: int = 1,
    rng: Optional[random.Random] = None,
) -> float:
    """多账号后台 Token 续签随机抖动（单账号返回 0.0，多账号返回 0.05 到 0.35 秒）。"""
    if int(total or 0) <= 1:
        return 0.0
    r = rng if rng is not None else random
    return round(r.uniform(0.05, 0.35), 4)


def _extract_validation_url(body: str, parsed_json: Optional[Dict[str, Any]]) -> Optional[str]:
    """从 403 响应体中提取 Google VALIDATION_REQUIRED 解封链接。"""
    if isinstance(parsed_json, dict):
        err_obj = parsed_json.get("error")
        if isinstance(err_obj, dict):
            details = err_obj.get("details")
            if isinstance(details, list):
                for det in details:
                    if not isinstance(det, dict):
                        continue
                    reason = str(det.get("reason") or "").upper()
                    meta = det.get("metadata") if isinstance(det.get("metadata"), dict) else {}
                    v_url = meta.get("validation_url") or meta.get("url")
                    if reason == "VALIDATION_REQUIRED" and v_url:
                        return str(v_url).strip()
                for det in details:
                    if isinstance(det, dict) and isinstance(det.get("metadata"), dict):
                        v_url = det["metadata"].get("validation_url")
                        if v_url:
                            return str(v_url).strip()
    if body:
        m = _URL_RE.search(body)
        if m:
            return m.group(0).rstrip(".,;)")
    return None


def classify_403_body(body: str) -> Dict[str, Any]:
    """
    403 精细分诊（严格按优先级区分）：
    1. location_unsupported（地区受限，不标永久封禁）
    2. tos_banned（高置信 TOS 或封禁）
    3. validation_required（提取 validation_url 并设置 10 分钟冷却）
    4. ineligible（资格/订阅不满足，如 SUBSCRIPTION_REQUIRED）
    5. generic_403（其余常规 403）
    """
    raw = str(body or "")
    low = raw.lower()
    parsed: Optional[Dict[str, Any]] = None
    reasons: List[str] = []
    try:
        obj = json.loads(raw) if raw.strip().startswith("{") else None
        if isinstance(obj, dict):
            parsed = obj
            err_obj = obj.get("error")
            if isinstance(err_obj, dict):
                if err_obj.get("status"):
                    reasons.append(str(err_obj["status"]).upper())
                for det in err_obj.get("details") or []:
                    if isinstance(det, dict) and det.get("reason"):
                        reasons.append(str(det["reason"]).upper())
    except Exception:
        parsed = None

    reason_blob = " ".join(reasons).lower()
    combined = f"{low} {reason_blob}"

    # 1. location_unsupported
    loc_markers = (
        "unsupported_location",
        "location_unsupported",
        "unsupported location",
        "not available in your country",
        "not available in your region",
        "country is not supported",
        "region is not supported",
    )
    if any(mk in combined for mk in loc_markers):
        return {
            "kind": "location_unsupported",
            "reason": "UNSUPPORTED_LOCATION",
            "validation_url": None,
            "permanent_ban": False,
            "cooldown_sec": 0,
        }

    # 2. 确定性高置信 TOS/封禁 reason 优先于模糊文本，但明确 VALIDATION_REQUIRED 不被条款链接误杀
    hard_tos_reasons = (
        "tos_violation",
        "terms_of_service_violation",
        "account_suspended",
        "account_disabled",
        "user_suspended",
        "abuse_detected",
    )
    if any(mk in reason_blob for mk in hard_tos_reasons):
        return {
            "kind": "tos_banned",
            "reason": "TOS_VIOLATION",
            "validation_url": None,
            "permanent_ban": True,
            "cooldown_sec": 0,
        }

    # 3. 确定性 VALIDATION_REQUIRED（置于模糊文本封禁匹配之前，防止携带条款链接的验证挑战被误标永久封禁）
    if "validation_required" in reason_blob or "validation_required" in low:
        val_url = _extract_validation_url(raw, parsed)
        return {
            "kind": "validation_required",
            "reason": "VALIDATION_REQUIRED",
            "validation_url": val_url or "",
            "permanent_ban": False,
            "cooldown_sec": VALIDATION_COOLDOWN_SECONDS,
        }

    # 4. 文本级高置信 TOS/封禁匹配（不使用裸词 terms_of_service）
    tos_markers = (
        "tos_violation",
        "terms_of_service_violation",
        "terms of service violation",
        "violated our terms",
        "account_suspended",
        "account_disabled",
        "user_suspended",
        "abuse_detected",
        "account has been suspended",
        "account has been disabled",
        "permanently banned",
    )
    if any(mk in combined for mk in tos_markers):
        return {
            "kind": "tos_banned",
            "reason": "TOS_VIOLATION",
            "validation_url": None,
            "permanent_ban": True,
            "cooldown_sec": 0,
        }

    # 5. 其余验证挑战线索
    val_markers = (
        "validation_url",
        "verify your account",
        "verification required",
    )
    if any(mk in combined for mk in val_markers):
        val_url = _extract_validation_url(raw, parsed)
        return {
            "kind": "validation_required",
            "reason": "VALIDATION_REQUIRED",
            "validation_url": val_url or "",
            "permanent_ban": False,
            "cooldown_sec": VALIDATION_COOLDOWN_SECONDS,
        }

    # 4. ineligible
    inelig_markers = (
        "subscription_required",
        "not_eligible",
        "no_subscription",
        "tier_not_eligible",
        "ineligible",
    )
    if any(mk in combined for mk in inelig_markers):
        return {
            "kind": "ineligible",
            "reason": "INELIGIBLE",
            "validation_url": None,
            "permanent_ban": False,
            "cooldown_sec": 0,
        }

    # 5. generic_403
    return {
        "kind": "generic_403",
        "reason": "HTTP_403",
        "validation_url": None,
        "permanent_ban": False,
        "cooldown_sec": 0,
    }


def _parse_iso_ts(iso_str: Optional[str]) -> float:
    """将 ISO8601 时间字符串解析为 Unix 秒级时间戳，失败返回 0.0。"""
    s = str(iso_str or "").strip()
    if not s:
        return 0.0
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return 0.0


def should_accept_quota_snapshot(
    prev_reset_iso: Optional[str],
    new_reset_iso: Optional[str],
    prev_observed_ts: float = 0.0,
    new_observed_ts: float = 0.0,
    now_ts: Optional[float] = None,
) -> bool:
    """
    防旧/已过期配额快照覆盖新桶：
    - 若新快照观测时间严格早于旧快照，且新快照重置时间已过期（或无有效未来锚点），拒绝覆写；
    - 若当前旧桶仍处于未来有效倒计时内 (prev_reset > now_ts)，而新快照携带已过期重置时间 (0 < new_reset <= now_ts)，拒绝覆写。
    """
    now_val = float(time.time() if now_ts is None else now_ts)
    prev_rst_ts = _parse_iso_ts(prev_reset_iso)
    new_rst_ts = _parse_iso_ts(new_reset_iso)
    prev_obs = float(prev_observed_ts or 0.0)
    new_obs = float(new_observed_ts or 0.0)

    # 观测时间倒流且新快照不是严格更新的未来桶：拒绝
    if prev_obs > 0 and new_obs > 0 and new_obs < prev_obs:
        if new_rst_ts <= now_val or (prev_rst_ts > 0 and new_rst_ts <= prev_rst_ts):
            return False

    # 现有桶仍在有效未来窗口，而新快照携带的是已过期重置时刻：拒绝
    if prev_rst_ts > now_val and new_rst_ts > 0 and new_rst_ts <= now_val:
        return False

    return True


def is_stale_same_window_regression(
    old_val: Any,
    old_reset_iso: Optional[str],
    new_val: Any,
    new_reset_iso: Optional[str],
    now_ts: Optional[float] = None,
    *,
    allow_zero_recovery: bool = True,
    window_tol_sec: float = 120.0,
    epsilon: float = 0.005,
    global_reset_floor: float = 0.98,
) -> bool:
    """
    判定新配额读数是否为同一活跃重置窗口内的陈旧向上回弹：
    - 仅当 old_val 与 new_val 均为数值、两侧重置时刻均为未来且差值在 window_tol_sec 内时生效；
    - 仅权威刷新（allow_zero_recovery=True，如 live_api 或 forceRefresh=True）允许同窗口全局重置至 >= global_reset_floor；
    - 缓存或友机读数（allow_zero_recovery=False）严禁拿陈旧 0.99 至 1.0 快照把已消耗或耗尽账号抬回满额；
    - 若 allow_zero_recovery=True 且 old_val <= 0.005，允许权威刷新修复假零。
    """
    if old_val is None or new_val is None or isinstance(old_val, bool) or isinstance(new_val, bool):
        return False
    try:
        old_f = float(old_val)
        new_f = float(new_val)
    except (TypeError, ValueError):
        return False

    now_val = float(time.time() if now_ts is None else now_ts)
    old_rst_ts = _parse_iso_ts(old_reset_iso)
    new_rst_ts = _parse_iso_ts(new_reset_iso)
    if old_rst_ts <= now_val or new_rst_ts <= now_val:
        return False
    if abs(new_rst_ts - old_rst_ts) > float(window_tol_sec):
        return False

    if allow_zero_recovery and new_f >= float(global_reset_floor):
        return False
    if allow_zero_recovery and old_f <= 0.005:
        return False
    return bool(new_f > old_f + float(epsilon))

