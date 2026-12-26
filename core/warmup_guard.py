#!/usr/bin/env python3
"""
Antigravity Hub v4.6.0 智能预热安全门控与模型去重守卫模块
对齐上游 PR #4126, PR #4085 与 handlers/warmup.rs 实践:
1. 统一预热资格硬门控 is_account_eligible_for_warmup(acc, now_ts)
2. 现役轻模校验与 (email, bucket) 5H 周期去重 (严禁回退 gemini-3.8-* 或 gemini-2.5-flash-lite)
3. 标准客户端结构化预热报文与 HTTP 200 真实响应内容核验
4. 预热 403/429 响应精细分诊
"""

import json
import re
import threading
import time
import uuid
from typing import Any, Dict, Iterable, List, Optional, Tuple

from core.antiban import classify_http_403
from core.credential_contract import pick_active_light_gemini_model

PREFERRED_GEMINI_WARMUP_MODEL = "gemini-4-hydrogen-sonar"
RETIRED_WARMUP_MODEL_PREFIXES = ("gemini-3.8",)
NON_QUOTA_WARMUP_MODELS = frozenset({"gemini-2.5-flash-lite"})
VALIDATION_COOLDOWN_SEC = 600
WARMUP_CYCLE_WINDOW_SEC = 18000

_VALIDATION_URL_RE = re.compile(r"https://accounts\.google\.com/[^\s\"'<>]+")


def extract_refresh_token(acc: Dict[str, Any]) -> str:
    """提取账号 refresh_token (兼容顶层与 token 子字典)"""
    if not isinstance(acc, dict):
        return ""
    tok = acc.get("token") if isinstance(acc.get("token"), dict) else {}
    return str(acc.get("refresh_token") or tok.get("refresh_token") or "").strip()


def _safe_int_ts(val: Any) -> int:
    if val is None or val == "":
        return 0
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return 0


def get_warmup_ineligible_reason(
    acc: Dict[str, Any],
    now_ts: Optional[int] = None,
    require_refresh_token: bool = True,
) -> str:
    """
    统一预热资格硬门控原因判定:
    过滤 disabled, banned, region_restricted, is_forbidden,
    活跃 validation_blocked 或未过期 validation_cooldown_until > now_ts,
    以及无 refresh_token 的账号。返回空字符串表示允许预热。
    """
    if not isinstance(acc, dict):
        return "invalid_account"
    ts = int(time.time()) if now_ts is None else int(now_ts)

    if acc.get("disabled"):
        return "disabled"
    if acc.get("banned"):
        return "banned"
    if acc.get("region_restricted"):
        return "region_restricted"
    if acc.get("is_forbidden"):
        return "is_forbidden"
    if acc.get("validation_blocked"):
        return "validation_blocked"

    cd_until = _safe_int_ts(acc.get("validation_cooldown_until"))
    if cd_until > ts:
        return "validation_cooldown"

    if require_refresh_token and not extract_refresh_token(acc):
        return "no_refresh_token"
    return ""


def is_account_eligible_for_warmup(
    acc: Dict[str, Any],
    now_ts: Optional[int] = None,
    require_refresh_token: bool = True,
) -> bool:
    """统一预热资格硬门控 (手动与自动预热链路共用)"""
    return get_warmup_ineligible_reason(acc, now_ts=now_ts, require_refresh_token=require_refresh_token) == ""


def is_retired_or_disabled_model(model_id: str, acc: Optional[Dict[str, Any]] = None) -> bool:
    """
    校验模型是否属于已下线、不扣配额或账号缓存中标记为禁用的模型。
    严禁使用 gemini-3.8-* 或 gemini-2.5-flash-lite。
    """
    m = str(model_id or "").strip()
    if not m:
        return True
    m_low = m.lower()
    if m_low.endswith("-disabled"):
        return True
    if any(m_low.startswith(prefix) for prefix in RETIRED_WARMUP_MODEL_PREFIXES):
        return True
    if m_low in NON_QUOTA_WARMUP_MODELS:
        return True

    if not isinstance(acc, dict):
        return False

    disabled_models = acc.get("disabled_models")
    if isinstance(disabled_models, (list, tuple, set)):
        dis_set = {str(x).strip().lower() for x in disabled_models}
        if m_low in dis_set or f"{m_low}-disabled" in dis_set:
            return True
    elif isinstance(disabled_models, dict):
        if disabled_models.get(m) or disabled_models.get(m_low):
            return True

    models_map = acc.get("models")
    if isinstance(models_map, dict) and models_map:
        entry = models_map.get(m)
        if isinstance(entry, dict) and entry.get("disabled"):
            return True
        if f"{m}-disabled" in models_map:
            return True

    for key in ("active_models", "available_models"):
        cached = acc.get(key)
        if isinstance(cached, (list, tuple, set)) and len(cached) > 0:
            cached_low = {str(x).strip().lower() for x in cached}
            if f"{m_low}-disabled" in cached_low:
                return True
            if m_low not in cached_low:
                return True

    return False


def select_gemini_warmup_model(
    available_models: Optional[Iterable[str]],
    acc: Optional[Dict[str, Any]] = None,
) -> str:
    """从现役可用模型清单中挑选轻量 Gemini 预热模型，委托 credential_contract 契约函数。"""
    if not available_models:
        return ""
    raw_items = available_models.keys() if isinstance(available_models, dict) else available_models
    filtered = [
        str(m).strip()
        for m in raw_items
        if str(m or "").strip() and not is_retired_or_disabled_model(str(m), acc)
    ]
    return pick_active_light_gemini_model(filtered, fallback="")


def pick_bucket_warmup_models(
    acc: Dict[str, Any],
    bucket: str,
    model_override: str = "",
) -> List[str]:
    """
    根据账号可用模型矩阵返回指定 5h 桶的现役轻模候选列表。
    Gemini 首选 gemini-4-hydrogen-sonar, 绝不回退至已下线或不扣配额模型。
    """
    if model_override:
        cand = str(model_override).strip()
        return [] if is_retired_or_disabled_model(cand, acc) else [cand]

    if bucket == "claude":
        c_mods = acc.get("claude_models") or []
        if c_mods:
            has_55 = any(("5-5" in str(m) or "5.5" in str(m)) for m in c_mods)
        else:
            has_55 = str(acc.get("claude_version") or "").strip() == "5.5"
        cand = "claude-sonnet-5-5-low" if has_55 else "claude-sonnet-4-6"
        return [] if is_retired_or_disabled_model(cand, acc) else [cand]

    return [] if is_retired_or_disabled_model(PREFERRED_GEMINI_WARMUP_MODEL, acc) else [PREFERRED_GEMINI_WARMUP_MODEL]


class WarmupDedupGuard:
    """按 (email, bucket) 维度进行同一 5H 周期去重, 支持 TTL 剪枝与单调时钟防回拨"""

    def __init__(self, window_sec: int = WARMUP_CYCLE_WINDOW_SEC) -> None:
        self._window_sec = max(60, int(window_sec))
        self._lock = threading.Lock()
        self._sent: Dict[Tuple[str, str], Dict[str, Any]] = {}

    def _prune_expired_locked(self, now_ts: int, mono_now: float) -> None:
        expired_keys: List[Tuple[str, str]] = []
        for k, rec in self._sent.items():
            rec_ts = int(rec.get("ts", 0))
            rec_reset_ts = int(rec.get("reset_ts", 0))
            rec_mono = float(rec.get("mono", mono_now))
            if rec_reset_ts > 0 and now_ts >= rec_reset_ts:
                expired_keys.append(k)
                continue
            wall_elapsed = now_ts - rec_ts
            mono_elapsed = mono_now - rec_mono
            if wall_elapsed >= self._window_sec or mono_elapsed >= float(self._window_sec):
                expired_keys.append(k)
        for k in expired_keys:
            self._sent.pop(k, None)

    def is_duplicate(
        self,
        email: str,
        bucket: str,
        now_ts: int,
        reset_ts: int = 0,
        ignore_dedup: bool = False,
    ) -> bool:
        if ignore_dedup:
            return False
        em = str(email or "").strip().lower()
        bkt = str(bucket or "").strip().lower()
        if not em or not bkt:
            return False

        # 当前 5H 重置时刻已过期时, 允许新一轮预热
        if reset_ts > 0 and reset_ts <= now_ts:
            return False

        mono_now = time.monotonic()
        with self._lock:
            self._prune_expired_locked(int(now_ts), mono_now)
            rec = self._sent.get((em, bkt))
            if not rec:
                return False
            last_ts = int(rec.get("ts", 0))
            rec_reset_ts = int(rec.get("reset_ts", 0))
            rec_mono = float(rec.get("mono", mono_now))
            if rec_reset_ts > 0 and now_ts >= rec_reset_ts:
                self._sent.pop((em, bkt), None)
                return False
            wall_elapsed = int(now_ts) - last_ts
            if wall_elapsed >= self._window_sec:
                self._sent.pop((em, bkt), None)
                return False
            if wall_elapsed >= 0:
                return True
            # 宿主机墙钟回拨时使用单调时钟兜底判定, 防止重复预热
            return 0.0 <= (mono_now - rec_mono) < float(self._window_sec)

    def record_sent(self, email: str, bucket: str, now_ts: int, reset_ts: int = 0) -> None:
        em = str(email or "").strip().lower()
        bkt = str(bucket or "").strip().lower()
        if not em or not bkt:
            return
        mono_now = time.monotonic()
        with self._lock:
            self._prune_expired_locked(int(now_ts), mono_now)
            self._sent[(em, bkt)] = {
                "ts": int(now_ts),
                "reset_ts": int(reset_ts or 0),
                "mono": mono_now,
            }

    def clear(self, email: Optional[str] = None, bucket: Optional[str] = None) -> None:
        with self._lock:
            if email is None:
                self._sent.clear()
                return
            em = str(email).strip().lower()
            if bucket is None:
                for k in [k for k in self._sent if k[0] == em]:
                    self._sent.pop(k, None)
            else:
                self._sent.pop((em, str(bucket).strip().lower()), None)


def build_warmup_payload(
    model: str,
    project: str = "aicode-consumers",
    session_id: str = "",
) -> Dict[str, Any]:
    """构造官方完整客户端结构化预热请求报文"""
    target_model = str(model or PREFERRED_GEMINI_WARMUP_MODEL).strip()
    sid = str(session_id or "").strip() or f"warmup-{uuid.uuid4()}"
    return {
        "project": str(project or "aicode-consumers"),
        "model": target_model,
        "userAgent": "antigravity",
        "requestId": f"agent-{uuid.uuid4()}",
        "request": {
            "sessionId": sid,
            "contents": [{"role": "user", "parts": [{"text": "Say hi"}]}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": 1,
            },
        },
    }


def verify_warmup_response(resp_data: Any) -> Tuple[bool, Dict[str, Any], str]:
    """
    严格校验 HTTP 200 响应体:
    必须为有效 JSON 对象, 无 error 字段, 且包含非空 candidates 或非空 usageMetadata。
    """
    if not isinstance(resp_data, dict):
        return False, {}, "invalid_json_root"
    if resp_data.get("error"):
        return False, {}, f"response_contains_error: {str(resp_data.get('error'))[:120]}"

    inner = resp_data.get("response") if isinstance(resp_data.get("response"), dict) else resp_data
    if inner.get("error"):
        return False, {}, f"inner_response_contains_error: {str(inner.get('error'))[:120]}"

    candidates = inner.get("candidates")
    usage = inner.get("usageMetadata")
    has_candidates = isinstance(candidates, list) and len(candidates) > 0
    has_usage = isinstance(usage, dict) and len(usage) > 0

    if not has_candidates and not has_usage:
        return False, {}, "empty_warmup_response_missing_candidates_and_usage"

    return True, (usage if isinstance(usage, dict) else {}), ""


def classify_warmup_http_error(status_code: int, err_body: str) -> Dict[str, Any]:
    """
    预热 403/404/429 精细分诊 (委托 core.antiban.classify_http_403):
    严格优先级: AICODE_SCOPE_MISSING -> VALIDATION_REQUIRED -> UNSUPPORTED_LOCATION -> TOS_VIOLATION -> RATE_LIMITED
    - 403 VALIDATION_REQUIRED -> validation_blocked (10 分钟冷却 + validation_url, 不标永久封禁)
    - 403 UNSUPPORTED_LOCATION -> region_restricted (标记 region_restricted=True, 不标永久封禁)
    - 403 TOS_VIOLATION -> banned (标记 banned=True)
    - 429 -> rate_limited (优雅退避, 绝不污染周配额)
    """
    body = str(err_body or "")
    if status_code == 404:
        return {"status": "model_not_found", "error": body}
    if status_code == 429:
        return {"status": "rate_limited", "error": body}

    if status_code == 403:
        triage = classify_http_403(status_code, body)
        reason = str(triage.get("reason") or "").upper()
        if reason == "AICODE_SCOPE_MISSING":
            return {"status": "aicode_scope_missing", "reason": "AICODE_SCOPE_MISSING", "error": body}
        if reason == "VALIDATION_REQUIRED":
            validation_url = str(triage.get("validation_url") or "").strip()
            if not validation_url:
                m = _VALIDATION_URL_RE.search(body)
                if m:
                    validation_url = m.group(0)
            return {
                "status": "validation_blocked",
                "reason": "VALIDATION_REQUIRED",
                "validation_url": validation_url,
                "cooldown_sec": VALIDATION_COOLDOWN_SEC,
                "error": body,
            }
        if reason == "UNSUPPORTED_LOCATION":
            return {"status": "region_restricted", "reason": "UNSUPPORTED_LOCATION", "error": body}
        if reason == "TOS_VIOLATION":
            return {"status": "banned", "reason": "TOS_VIOLATION", "error": body}
        if reason == "RATE_LIMITED":
            return {"status": "rate_limited", "error": body}
        return {"status": "forbidden", "reason": "HTTP_403", "error": body}

    return {"status": "failed", "error": f"HTTP {status_code}: {body[:200]}"}
