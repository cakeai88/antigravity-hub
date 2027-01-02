#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/rotator.py - Antigravity 5 小时配额看门狗与瀑布级联轮转守护进程
===================================================================
核心功能：
1. 5小时滑动桶实时守护与短板感知；
2. 级联瀑布选号算法：多维综合打分，优先使用健康高配额候选；
3. 人工干预保护锁 (Manual Override Lock)：尊重用户手动指定的账号，锁定期内绝不夺权；
4. 429 限流主动嗅探与智能避让；
5. 自动串联物理钥匙串热切号与 Teamwork 零 UI 断点接力。
"""

import inspect
import math
import os
import sys
import threading
import time
import json
import re
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

from core.fs_atomic import atomic_write_json
from core.time_utils import parse_iso_ts
from .switcher import (
    AntigravityPhysicalManager,
    BASE_DATA_DIR,
    MANUAL_OVERRIDE_LOCK_PATH,
    _safe_float,
    parse_reset_duration_sec,
)
from .recovery import AntigravitySessionRecoveryManager

logger = logging.getLogger("QuotaRotator")

ROTATOR_COOLDOWNS_PATH = os.path.join(BASE_DATA_DIR, "rotator_cooldowns.json")

EXHAUSTED_EPS = 0.0001          # 周额度彻底耗尽物理门禁 (<= 0.01% -> 真 0% 才切)
H5_PREEMPTIVE_CUT_THRESH = 0.009  # 5H 预切安全底线 (<= 0.9%，Hub 界面 < 1% 显示 0%，不留一堆 1% 且提前切号避开 429)
MIN_USABLE_WEEKLY = 0.01        # 备用选号池最低可见周额度 (UI < 1% 显示 0%，不选作新目标；但在用账号周额度烧穿至 <= EXHAUSTED_EPS)
LOW_WEEKLY_SWEEP_MAX = 0.025    # 1% 至 2% 周残余清零优先阈值 (< 2.5% 即 UI 显示 <= 2%)
SWEEP_MIN_5H = 0.15             # 扫尾清零所需最低 5H (>= 15%)，确保切换过去即可一次烧至 0%
HEALTHY_5H_MIN = 0.015          # >= 1.5% 避免残丝 5H 抢占健康候选
H5_SOONEST_MIN_5H = 0.05        # 5H 临期优先门槛：> 5% 即可参与临期抢救排序
WEEKLY_RESCUE_WINDOW_SEC = 6 * 3600  # 周临期兜底窗口 (<= 6 小时内优先抢救周额度)
MID_5H_FAST_POLL_THRESH = 0.15  # 活跃账号 5H < 15% 时温和收紧上限至 10s (0 外部 HTTP)
LOW_5H_FAST_POLL_THRESH = 0.05  # 活跃账号 5H < 5% 时进入低残量区 (2.5s 至 5.0s 本地回环，绝不每秒狂刷)
POLL_IDLE_MAX_SEC = 20.0        # 高余量/慢速消耗/空闲时本地回环上限 (秒)
POLL_MID_MAX_SEC = 10.0         # 中低残量区 (5% 至 15%) 本地回环上限 (秒)
POLL_LOW_MAX_SEC = 5.0          # 低残量区 (< 5%) 空闲/慢速上限 (秒)
POLL_MIN_SEC = 2.5              # 全局本地回环最短间隔地板 (秒，杜绝 1s 高频狂刷)
TRANSIENT_429_HEALTHY_5H_FLOOR = 0.05  # 429 核验安全底线：本地 LS 实证 5H >= 5% 且周额 >= 1% 时判定为瞬时并发/容量 429，拒绝误切
MAX_COOLDOWN_SEC = 7 * 86400 + 300  # 冷却上限（7 天 + 5 分钟），防止异常大值永久拉黑账号

_LOG_429_RE = re.compile(
    r"(?:"
    r"transport error \(ResourceExhausted,\s*HTTP\s*429\)"
    r"|RESOURCE_EXHAUSTED"
    r"|code\s*=\s*ResourceExhausted"
    r"|\bHTTP\s*429\b.*?(?:quota|exhausted|capacity)"
    r"|exhausted your capacity"
    r")",
    re.I,
)


_LOG_429_NOISE_RE = re.compile(
    r"(?:"
    r"\bI\d{4}\s+\d{2}:\d{2}:\d{2}"
    r"|runner\.go:"
    r"|llm_monitor\.go:"
    r"|Monitor\s+\w+\s+(?:FINISHED|SKIPPED|Starting)"
    r"|tool_safety"
    r"|csrf_interceptor\.go:"
    r"|run_command"
    r")",
    re.I,
)


# Google 服务端瞬时算力过载 / 并发 RPM 限流特征（账号自身 5H 与周额度依然充沛，切号只会打断 Swarm 且无法解决服务端拥塞）
_LOG_429_TRANSIENT_CAPACITY_RE = re.compile(
    r"(?:"
    r"MODEL_CAPACITY_EXHAUSTED"
    r"|No capacity available"
    r"|currently overloaded"
    r"|high demand"
    r"|requests?\s+per\s+minute"
    r"|rate\s*limit\s*exceeded"
    r"|\b(?:RPM|QPM|TPM)\b"
    r"|too\s+many\s+concurrent"
    r")",
    re.I,
)


# 明确指向账号配额真正耗尽的强特征（区分于通用瞬时 "Resource has been exhausted (e.g. check quota)."）
_LOG_429_QUOTA_CONFIRMED_RE = re.compile(
    r"(?:"
    r"QUOTA_EXHAUSTED"
    r"|quotaResetDelay"
    r"|quotaResetTimeStamp"
    r"|exhausted\s+your\s+capacity\s+on\s+this\s+model"
    r"|(?:Third[-_\s]party|Individual|User)\s+quota\s+reached"
    r"|Resets?\s+(?:in|after)\s+\d+"
    r")",
    re.I,
)


_CLAUDE_429_HINT_RE = re.compile(
    r"(?:third[-_\s]party\s+quota|\bclaude\b|\bopus\b|\bsonnet\b|\banthropic\b)",
    re.I,
)


_GEMINI_429_HINT_RE = re.compile(
    r"(?:\bgemini\b|\bhydrogen\b|\bargon\b|\bneon\b|\bcarbon\b)",
    re.I,
)


def get_language_server_log_path() -> str:
    """返回跨平台 Antigravity IDE language_server.log 路径"""
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Logs/Antigravity/language_server.log")
    return os.path.expanduser("~/.config/Antigravity/logs/language_server.log")


class PassiveLog429Watcher:
    """
    零额外 HTTP 开销的 IDE 日志增量尾随器：
    启动时锚定文件末尾 (EOF)，仅解析新增真实 HTTP 429 行并防抖触发被动切号。
    """

    def __init__(self, log_path: Optional[str] = None, debounce_sec: float = 45.0):
        self.log_path = log_path or get_language_server_log_path()
        self.debounce_sec = float(debounce_sec)
        self._inode: Optional[int] = None
        self._offset: int = 0
        self._last_trigger_ts: float = 0.0
        self._anchor_eof()

    def anchor_eof(self) -> None:
        """切号后重新锚定日志末尾，避免旧 language_server 临终残留 429 误伤新账号"""
        self._anchor_eof()

    def _anchor_eof(self) -> None:
        try:
            st = os.stat(self.log_path)
            self._inode = getattr(st, "st_ino", None)
            self._offset = int(st.st_size)
        except OSError:
            self._inode = None
            self._offset = 0

    def poll(self, now_ts: Optional[float] = None) -> Optional[Dict[str, Any]]:
        now = time.time() if now_ts is None else float(now_ts)
        try:
            st = os.stat(self.log_path)
        except OSError:
            self._inode = None
            self._offset = 0
            return None

        ino = getattr(st, "st_ino", None)
        size = int(st.st_size)
        if self._inode != ino or size < self._offset:
            self._inode = ino
            self._offset = 0

        if size <= self._offset:
            return None

        read_start = max(self._offset, size - 262144)
        try:
            with open(self.log_path, "r", encoding="utf-8", errors="replace") as f:
                f.seek(read_start)
                chunk = f.read(262144)
            self._offset = size
        except OSError:
            return None

        matched_line = ""
        context_block = ""
        lines = chunk.splitlines()
        for idx in range(len(lines) - 1, -1, -1):
            line = lines[idx]
            if _LOG_429_NOISE_RE.search(line):
                continue
            if _LOG_429_RE.search(line):
                # 关联上下多行 JSON 响应上下文（[-8, +12] 行），解决多行 JSON 中
                # "status": "RESOURCE_EXHAUSTED" 单独成行导致漏判 Claude 桶、漏判瞬时算力过载与漏读 reset_sec 的根因
                ctx_lo = max(0, idx - 8)
                ctx_hi = min(len(lines), idx + 13)
                ctx_lines = [
                    ln.strip()
                    for ln in lines[ctx_lo:ctx_hi]
                    if ln.strip() and not _LOG_429_NOISE_RE.search(ln)
                ]
                cand_block = "\n".join(ctx_lines)
                cand_rst = parse_reset_duration_sec(cand_block)
                cand_quota_confirmed = bool(_LOG_429_QUOTA_CONFIRMED_RE.search(cand_block)) or (cand_rst >= 60)
                if _LOG_429_TRANSIENT_CAPACITY_RE.search(cand_block) and not cand_quota_confirmed:
                    logger.info(
                        f"🛡️ [429 日志瞬时容量过载忽略] 检测到服务端算力/并发瞬时限流，不触发切号: {line.strip()[:160]}"
                    )
                    continue
                matched_line = line.strip()
                context_block = cand_block
                break

        if not matched_line:
            return None

        if (now - self._last_trigger_ts) < self.debounce_sec:
            return None

        self._last_trigger_ts = now
        ctx_text = context_block or matched_line
        has_claude_hint = bool(_CLAUDE_429_HINT_RE.search(ctx_text))
        has_gemini_hint = bool(_GEMINI_429_HINT_RE.search(ctx_text))
        bucket = "claude" if has_claude_hint else "gemini"
        bucket_explicit = bool(has_claude_hint or has_gemini_hint)
        reset_sec = parse_reset_duration_sec(ctx_text)
        quota_confirmed = bool(_LOG_429_QUOTA_CONFIRMED_RE.search(ctx_text)) or (reset_sec >= 60)
        return {
            "bucket": bucket,
            "bucket_explicit": bucket_explicit,
            "reset_sec": reset_sec,
            "quota_confirmed": quota_confirmed,
            "line": matched_line[:240],
        }


def _has_usable_refresh_token(acc: Dict[str, Any]) -> bool:
    """若账号明确声明 token/refresh_token 字段则校验其非空；无字段的合成测试对象默认放行"""
    if not isinstance(acc, dict):
        return False
    if "refresh_token" not in acc and "token" not in acc:
        return True
    tok = acc.get("token")
    rt = acc.get("refresh_token") or (tok.get("refresh_token") if isinstance(tok, dict) else "")
    return bool(str(rt or "").strip())


def _parse_reset_ts(raw_iso: Any, now_ts: Optional[float] = None) -> float:
    """解析 ISO-8601 重置时间为 UTC Epoch 秒；无效、缺失或已过去返回 inf（排在明确临近重置之后）"""
    if not raw_iso or isinstance(raw_iso, bool):
        return float("inf")
    s = str(raw_iso).strip()
    if not s or "T" not in s:
        return float("inf")
    ts = parse_iso_ts(s)
    if ts is None:
        return float("inf")
    ref = time.time() if now_ts is None else now_ts
    return ts if ts > ref else float("inf")


def _has_explicit_no_opus55(acc: Dict[str, Any]) -> bool:
    """账号已实测返回模型清单且明确仅有 Claude 4.6 或 Claude 已禁用（不具备 Opus/Sonnet 5.5 权限）"""
    if not isinstance(acc, dict):
        return False
    if acc.get("claude_disabled") or acc.get("hdy_only"):
        return True
    c_mods = [m for m in (acc.get("claude_models") or []) if "disabled" not in str(m).lower()]
    if c_mods:
        return not any(("5-5" in str(m) or "5.5" in str(m)) for m in c_mods)
    ver = str(acc.get("claude_version") or "").strip().lower()
    return ver in ("4.6", "hdy", "disabled")


ROTATION_MODES = ("gemini", "ultra_only", "pro_only", "opus_55", "free_only", "off")
_MODE_TO_POLICY = {
    "gemini": "gemini_first",
    "ultra_only": "ultra_only",
    "pro_only": "pro_only",
    "opus_55": "opus_55_only",
    "free_only": "free_only",
    "off": "gemini_first",
}
_POLICY_TO_MODE = {
    "ultra_only": "ultra_only",
    "pro_only": "pro_only",
    "paid_pro_only": "pro_only",
    "all_pro_only": "pro_only",
    "opus_55_only": "opus_55",
    "claude_only": "opus_55",
    "free_only": "free_only",
}
_LEGACY_MODE_ALIASES = {
    "paid_pro": "pro_only",
    "paid_pro_only": "pro_only",
    "all_pro": "pro_only",
    "all_pro_only": "pro_only",
    "pro": "pro_only",
    "claude": "opus_55",
    "claude_only": "opus_55",
    "opus_55_only": "opus_55",
}


def normalize_rotation_mode(
    mode: Any = "",
    enabled: Optional[bool] = True,
    policy: Any = "",
) -> Tuple[str, str]:
    """统一归一化六态自动轮换模式与策略名。"""
    raw_mode = str(mode or "").strip().lower()
    raw_mode = _LEGACY_MODE_ALIASES.get(raw_mode, raw_mode)
    if raw_mode in ROTATION_MODES:
        norm_mode = raw_mode
    elif enabled is False:
        norm_mode = "off"
    else:
        norm_mode = _POLICY_TO_MODE.get(str(policy or "").strip().lower(), "gemini")
    return norm_mode, _MODE_TO_POLICY.get(norm_mode, "gemini_first")


def is_pro_account(acc: Dict[str, Any]) -> bool:
    """判断账号是否为 PRO 账号（仅看 Claude 可用性；Ultra 属于 PRO 子集）。"""
    if not isinstance(acc, dict):
        return False
    c_ver = str(acc.get("claude_version") or "").strip().lower()
    if acc.get("claude_disabled") or acc.get("hdy_only") or c_ver in ("hdy", "disabled"):
        return False
    override = str(acc.get("tier_override") or "").strip().upper()
    if override == "FREE":
        return False
    if override in ("PRO", "PAID_PRO", "STUDENT_PRO"):
        return True
    tier = str(acc.get("tier") or "").strip().upper()
    if tier == "FREE":
        return False
    if tier in ("PRO", "PAID_PRO", "STUDENT_PRO"):
        return True
    c_mods = [m for m in (acc.get("claude_models") or []) if "disabled" not in str(m).lower()]
    if c_mods or c_ver in ("5.5", "4.6", "4.5", "3.8") or acc.get("has_neon") is True:
        return True
    return False


def is_ultra_account(acc: Dict[str, Any]) -> bool:
    """判断账号是否为 Google AI Ultra 账号（必须具备 Claude 权限）。"""
    if not is_pro_account(acc):
        return False
    paid_id = str(acc.get("paid_tier_id") or "").strip().lower()
    paid_name = str(acc.get("paid_tier_name") or acc.get("paid_tier") or "").strip().lower()
    return bool(
        acc.get("is_ultra") is True
        or paid_id == "g1-ultra-tier"
        or "ultra" in paid_id
        or "ultra" in paid_name
    )


def is_free_account(acc: Dict[str, Any]) -> bool:
    """判断账号是否为 FREE 账号（不具备可用 Claude 权限）。"""
    if not isinstance(acc, dict):
        return False
    return not is_pro_account(acc)


_is_ultra_account = is_ultra_account


class AntigravityQuotaRotator:
    """配额看门狗与自动轮转守护进程"""

    def __init__(
        self,
        check_interval: int = 10,
        depletion_threshold: float = 0.0,
        data_dir: str = BASE_DATA_DIR
    ):
        self.check_interval = check_interval
        self.depletion_threshold = depletion_threshold
        self.data_dir = data_dir
        self.switcher = AntigravityPhysicalManager(data_dir=self.data_dir)
        self.recovery = self.switcher._make_recovery_manager()
        self._cooldown_lock = threading.Lock()
        self._cooldowns_path = os.path.join(self.data_dir, "rotator_cooldowns.json")
        self._bucket_cooldowns_path = os.path.join(self.data_dir, "bucket_cooldowns.json")
        self.bucket_cooldown_map: Dict[str, float] = {}
        self.exhausted_cooldown_map: Dict[str, float] = self._load_cooldowns()
        self.last_full_refresh_ts: float = 0.0
        self.log_watcher = PassiveLog429Watcher()
        self._last_seen_bucket: Dict[Tuple[str, str], Tuple[float, float]] = {}
        self._cliff_zero_streak: Dict[Tuple[str, str], int] = {}
        self._last_active_5h: float = 1.0
        self._last_active_email: str = ""
        self._last_active_5h_ts: float = 0.0
        self._burn_rate_5h_per_sec: float = 0.0
        self._last_no_standby_log: Tuple[Tuple[str, str], float] = (("", ""), 0.0)
        self._last_park_scan_ts: float = 0.0
        self._scope_diag_lock = threading.Lock()
        self._scope_skip_log_ts: Dict[str, float] = {}
        self._last_skipped_scope_missing: List[str] = []

    def _maybe_park_exhausted(
        self,
        active_email: str,
        is_opus_55_mode: bool,
        now_ts: float,
        reason: str = "pool_exhausted",
    ) -> None:
        if getattr(self, "recovery", None) is not None and (
            self._last_park_scan_ts <= 0.0 or (now_ts - self._last_park_scan_ts) >= 30.0
        ):
            self._last_park_scan_ts = now_ts
            try:
                self.recovery.park_exhausted_sessions(
                    exhausted_email=active_email,
                    bucket="claude" if is_opus_55_mode else "gemini",
                    reason=reason,
                )
            except Exception as ex:
                logger.warning(f"挂起全池耗尽等待会话异常: {ex}")

    def _compute_active_bucket_healthy_map(
        self,
        active_email: str,
        active_acc: Dict[str, Any],
        depletion_thresh: float,
        now_ts: float,
    ) -> Dict[str, bool]:
        result: Dict[str, bool] = {}
        has_5h = active_acc.get("has_5h")
        is_blocked = bool(active_acc.get("validation_blocked"))
        for bkt in ("gemini", "claude"):
            if bkt == "claude" and (
                not is_pro_account(active_acc)
                or active_acc.get("claude_disabled")
                or active_acc.get("hdy_only")
            ):
                result[bkt] = False
                continue
            if is_blocked or self._is_in_bucket_cooldown(active_email, bkt, now_ts):
                result[bkt] = False
                continue
            b_info = active_acc.get(bkt) if isinstance(active_acc.get(bkt), dict) else {}
            if _safe_float(b_info.get("cooldown_until"), 0.0) > now_ts:
                result[bkt] = False
                continue
            raw_5h = b_info.get("quota_5h")
            if has_5h is False or raw_5h is None:
                b_5h = 1.0
            else:
                b_5h = _safe_float(raw_5h, 1.0)
            b_wk = _safe_float(b_info.get("quota_weekly", 1.0), 1.0)
            wk_rst_ts = _parse_reset_ts(
                b_info.get("reset_time_weekly", b_info.get("reset_time", "")),
                now_ts=0.0,
            )
            if wk_rst_ts < float("inf") and wk_rst_ts > 0 and wk_rst_ts <= (now_ts - 60):
                b_wk = max(b_wk, 1.0)
            if has_5h is not False and raw_5h is not None:
                h5_rst_ts = _parse_reset_ts(b_info.get("reset_time_5h", ""), now_ts=0.0)
                if h5_rst_ts < float("inf") and h5_rst_ts > 0 and h5_rst_ts <= (now_ts - 60):
                    b_5h = 1.0
            if b_wk <= EXHAUSTED_EPS:
                b_5h = 0.0
            result[bkt] = bool(
                (b_wk > EXHAUSTED_EPS)
                and (
                    has_5h is False
                    or raw_5h is None
                    or (
                        b_5h > H5_PREEMPTIVE_CUT_THRESH
                        and (depletion_thresh <= H5_PREEMPTIVE_CUT_THRESH or b_5h >= depletion_thresh)
                    )
                )
            )
        return result

    def get_last_skipped_scope_missing(self) -> List[str]:
        """线程安全返回最近一次选号扫描因缺少 aicode 权限跳过的账号列表副本"""
        lock = getattr(self, "_scope_diag_lock", None)
        if lock is not None:
            with lock:
                return list(getattr(self, "_last_skipped_scope_missing", []))
        return list(getattr(self, "_last_skipped_scope_missing", []))

    def _load_runtime_settings(self) -> Tuple[str, float, str]:
        """读取轮换模式 (gemini | ultra_only | paid_pro | opus_55 | all_pro | free_only | off)、对应桶告急阈值与自动选号策略。
        公开版默认安全态为 'off' (仅手动切号)，仅在用户显式落盘配置开启后生效。"""
        rot_mode = "off"
        rot_cfg_path = os.path.join(self.data_dir, "auto_rotation_config.json")
        if os.path.isfile(rot_cfg_path):
            try:
                with open(rot_cfg_path, "r", encoding="utf-8") as f:
                    raw_rot = json.load(f)
                if isinstance(raw_rot, dict):
                    rot_mode, _ = normalize_rotation_mode(
                        mode=raw_rot.get("mode"),
                        enabled=raw_rot.get("enabled", False),
                        policy=raw_rot.get("policy"),
                    )
            except Exception as ex:
                logger.debug(f"读取 auto_rotation_config.json 异常: {ex}")

        thresh = _safe_float(self.depletion_threshold, 0.0)
        strategy = "highest-quota"
        settings_path = self._resolve_settings_path()
        if os.path.isfile(settings_path):
            try:
                with open(settings_path, "r", encoding="utf-8") as f:
                    hub_cfg = json.load(f)
                if isinstance(hub_cfg, dict):
                    strategy = str(hub_cfg.get("rotation_strategy") or "highest-quota").strip() or "highest-quota"
                    if rot_mode == "opus_55":
                        thresh = _safe_float(hub_cfg.get("claude_threshold", thresh), thresh)
                    else:
                        thresh = _safe_float(hub_cfg.get("gemini_threshold", thresh), thresh)
            except Exception as ex:
                logger.debug(f"读取 hub_settings.json 异常: {ex}")

        return rot_mode, max(0.0, thresh), strategy

    def _resolve_settings_path(self) -> str:
        settings_path = os.path.join(self.data_dir, "data", "hub_settings.json")
        if not os.path.isfile(settings_path):
            alt_path = os.path.join(self.data_dir, "hub_settings.json")
            if os.path.isfile(alt_path):
                return alt_path
        return settings_path

    def _is_background_usage_polling_enabled(self) -> bool:
        """默认关闭后台主动 usage checking，防止无会话轮询触发风控"""
        settings_path = self._resolve_settings_path()
        if os.path.isfile(settings_path):
            try:
                with open(settings_path, "r", encoding="utf-8") as f:
                    hub_cfg = json.load(f)
                if isinstance(hub_cfg, dict):
                    return bool(hub_cfg.get("background_usage_polling", False))
            except Exception:
                pass
        return False

    @staticmethod
    def _bucket_cooldown_key(email: str, bucket: str) -> str:
        return f"{str(email or '').strip()}|{str(bucket or 'gemini').strip().lower()}"

    def _load_cooldowns(self) -> Dict[str, float]:
        """启动加载双文件冷却映射 (bucket_cooldowns.json + rotator_cooldowns.json) 并过滤已过期条目。"""
        flat_path = getattr(self, "_cooldowns_path", os.path.join(self.data_dir, "rotator_cooldowns.json"))
        bucket_path = getattr(self, "_bucket_cooldowns_path", os.path.join(self.data_dir, "bucket_cooldowns.json"))
        now_ts = time.time()
        loaded_buckets: Dict[str, float] = {}
        loaded_flat: Dict[str, float] = {}

        if os.path.isfile(bucket_path):
            try:
                with open(bucket_path, "r", encoding="utf-8") as f:
                    raw_bkt = json.load(f)
                if isinstance(raw_bkt, dict):
                    for k, val in raw_bkt.items():
                        ts = _safe_float(val, 0.0)
                        if ts > now_ts and "|" in str(k):
                            k_str = str(k)
                            loaded_buckets[k_str] = ts
                            em = k_str.rsplit("|", 1)[0]
                            if em:
                                loaded_flat[em] = max(loaded_flat.get(em, 0.0), ts)
            except Exception as ex:
                logger.debug(f"加载按桶冷却映射异常: {ex}")

        if os.path.isfile(flat_path):
            try:
                with open(flat_path, "r", encoding="utf-8") as f:
                    raw_flat = json.load(f)
                if isinstance(raw_flat, dict):
                    for email, val in raw_flat.items():
                        ts = _safe_float(val, 0.0)
                        if ts > now_ts:
                            em = str(email)
                            loaded_flat[em] = max(loaded_flat.get(em, 0.0), ts)
            except Exception as ex:
                logger.debug(f"加载冷却映射异常: {ex}")

        self.bucket_cooldown_map = loaded_buckets
        return loaded_flat

    def _set_bucket_cooldown(self, email: str, bucket: str, until_ts: float) -> bool:
        em = str(email or "").strip()
        if not em:
            return False
        ts = _safe_float(until_ts, 0.0)
        bkey = self._bucket_cooldown_key(em, bucket)
        lock = getattr(self, "_cooldown_lock", None)
        if lock is not None:
            with lock:
                self.bucket_cooldown_map[bkey] = ts
                self.exhausted_cooldown_map[em] = max(_safe_float(self.exhausted_cooldown_map.get(em), 0.0), ts)
        else:
            self.bucket_cooldown_map[bkey] = ts
            self.exhausted_cooldown_map[em] = max(_safe_float(self.exhausted_cooldown_map.get(em), 0.0), ts)
        return self._save_cooldowns()

    def _is_in_bucket_cooldown(self, email: str, bucket: str, now_ts: float) -> bool:
        em = str(email or "").strip()
        if not em:
            return False
        bkt = str(bucket or "gemini").strip().lower()
        bkey = self._bucket_cooldown_key(em, bkt)
        lock = getattr(self, "_cooldown_lock", None)

        def _check() -> bool:
            bucket_map = getattr(self, "bucket_cooldown_map", None) or {}
            if _safe_float(bucket_map.get(bkey), 0.0) > now_ts:
                return True
            prefix = f"{em}|"
            active_other_max = 0.0
            for k, v in list(bucket_map.items()):
                if str(k).startswith(prefix):
                    ts_v = _safe_float(v, 0.0)
                    if ts_v > active_other_max:
                        active_other_max = ts_v
            flat_ts = _safe_float(self.exhausted_cooldown_map.get(em), 0.0)
            if active_other_max > now_ts:
                return flat_ts > (active_other_max + 1.0) and flat_ts > now_ts
            return flat_ts > now_ts

        if lock is not None:
            with lock:
                return _check()
        return _check()

    def _save_cooldowns(self) -> bool:
        """线程安全原子双写冷却映射: bucket_cooldowns.json (email|bucket) 与 rotator_cooldowns.json (兼容 v5.9.7 回滚)。"""
        flat_path = getattr(self, "_cooldowns_path", os.path.join(self.data_dir, "rotator_cooldowns.json"))
        bucket_path = getattr(self, "_bucket_cooldowns_path", os.path.join(self.data_dir, "bucket_cooldowns.json"))
        lock = getattr(self, "_cooldown_lock", None)

        def _build_and_write() -> bool:
            now_ts = time.time()
            bucket_map = getattr(self, "bucket_cooldown_map", None)
            if bucket_map is None:
                bucket_map = {}
                self.bucket_cooldown_map = bucket_map

            bucket_payload: Dict[str, float] = {}
            bucket_max_by_email: Dict[str, float] = {}
            bucket_emails_seen: set = set()
            for k, ts in list(bucket_map.items()):
                k_str = str(k)
                if "|" in k_str:
                    em_seen = k_str.rsplit("|", 1)[0]
                    if em_seen:
                        bucket_emails_seen.add(em_seen)
                ts_f = _safe_float(ts, 0.0)
                if ts_f > now_ts and "|" in k_str:
                    bucket_payload[k_str] = ts_f
                    em = k_str.rsplit("|", 1)[0]
                    if em:
                        bucket_max_by_email[em] = max(bucket_max_by_email.get(em, 0.0), ts_f)
                else:
                    bucket_map.pop(k, None)

            flat_payload: Dict[str, float] = {}
            for email, ts in list(self.exhausted_cooldown_map.items()):
                ts_f = _safe_float(ts, 0.0)
                if ts_f > now_ts:
                    flat_payload[str(email)] = ts_f
                else:
                    self.exhausted_cooldown_map.pop(email, None)
            for em in bucket_emails_seen:
                if em in bucket_max_by_email:
                    flat_payload[em] = bucket_max_by_email[em]
                    self.exhausted_cooldown_map[em] = bucket_max_by_email[em]
                else:
                    flat_payload.pop(em, None)
                    self.exhausted_cooldown_map.pop(em, None)

            try:
                atomic_write_json(bucket_path, bucket_payload, mode=0o600)
                atomic_write_json(flat_path, flat_payload, mode=0o600)
                return True
            except Exception as ex:
                logger.debug(f"持久化冷却映射异常: {ex}")
                return False

        if lock is not None:
            with lock:
                return _build_and_write()
        return _build_and_write()

    def get_manual_lock(self) -> Optional[Dict[str, Any]]:
        """检查是否存在有效的人工干预保护锁，过期时顺手清理锁文件。"""
        lock_path = os.path.join(self.data_dir, "manual_override_lock.json")
        if not os.path.exists(lock_path):
            if self.data_dir == BASE_DATA_DIR and os.path.exists(MANUAL_OVERRIDE_LOCK_PATH):
                lock_path = MANUAL_OVERRIDE_LOCK_PATH
            else:
                return None
        try:
            with open(lock_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("locked_until", 0) > time.time():
                return data
            try:
                os.remove(lock_path)
            except FileNotFoundError:
                pass
            except OSError:
                pass
            return None
        except Exception:
            return None

    def clear_manual_lock(self) -> bool:
        """清理过期或已被自动轮换穿破的陈旧人工干预保护锁"""
        cleared = False
        for lock_path in (
            os.path.join(self.data_dir, "manual_override_lock.json"),
            MANUAL_OVERRIDE_LOCK_PATH if self.data_dir == BASE_DATA_DIR else "",
        ):
            if lock_path and os.path.exists(lock_path):
                try:
                    os.remove(lock_path)
                    cleared = True
                except Exception:
                    pass
        return cleared

    def pick_best_standby_account(
        self,
        accounts: Dict[str, Any],
        current_email: str,
        rot_mode: str = "gemini",
        depletion_thresh: Optional[float] = None,
        strategy: str = "highest-quota",
        accounts_order: Optional[List[str]] = None,
        exclude_emails: Optional[set] = None,
    ) -> Optional[str]:
        """
        三级清零瀑布选号算法（兼容 highest-quota / round-robin / least-used / sticky / drain-first / 5h-soonest）：
        1. 硬性过滤：当前账号、多机协同友机在用账号、30m 冷却期、风控锁定(validation_blocked)、禁用(disabled)、无可用 refresh_token、
           以及 5H 已触底 (<= EXHAUSTED_EPS 或低于 5H 阈值) 或 周额度 < 1% (< MIN_USABLE_WEEKLY) 的账号；
        2. 分级池：
           - Tier 0 (1% 至 2% 周残余清零优先池): 0.01 <= 周额度 < 2.5% 且 5H >= 15% (含无 5H 限制账号)，优先切回彻底烧穿至 0%，杜绝留一堆 1% 至 2% 残号；
           - Tier 1 (健康主力池): 周额度 >= 2.5% 且 5H 健康，按 rotation_strategy / 周重置优先挑选；
           - Tier 2 (低 5H 残丝兜底池): 仅剩 5H 偏低 (< 15% 但未耗尽) 账号时作为最终兜底。
        """
        now_ts = time.time()
        thresh = _safe_float(
            self.depletion_threshold if depletion_thresh is None else depletion_thresh,
            0.0,
        )
        rot_mode, _ = normalize_rotation_mode(mode=rot_mode)
        ultra_only = (rot_mode == "ultra_only")
        pro_only = (rot_mode == "pro_only")
        opus_55_only = (rot_mode == "opus_55")
        free_only = (rot_mode == "free_only")

        excluded_lower = {str(e).strip().lower() for e in (exclude_emails or set()) if e}
        peer_occupied: Dict[str, str] = {}
        try:
            from core.fleet_sync import get_fleet_sync_guard
            fg = get_fleet_sync_guard()
            if fg.is_running and getattr(fg, "anti_collision_enabled", True):
                fg.set_pool_emails(accounts.keys())
                peer_occupied = fg.get_peer_occupied_accounts(refresh=True, timeout_sec=0.6)
        except Exception as e:
            logger.debug(f"多机协同友机占位拉取跳过: {e}")

        skipped_scope_emails: List[str] = []
        candidates: List[Dict[str, Any]] = []
        for email, acc in accounts.items():
            if not isinstance(acc, dict) or email == current_email:
                continue
            em_low = str(email).strip().lower()
            if em_low in excluded_lower:
                continue
            if em_low in peer_occupied:
                logger.info(f"🛡️ [多机防撞号] 跳过友机 #{peer_occupied[em_low]} 正在使用的账号: {email}")
                continue

            if ultra_only and not is_ultra_account(acc):
                continue

            if (pro_only or opus_55_only) and not is_pro_account(acc):
                continue

            if free_only and not is_free_account(acc):
                continue

            target_bucket = "claude" if opus_55_only else "gemini"
            if self._is_in_bucket_cooldown(email, target_bucket, now_ts):
                continue

            if _safe_float(acc.get("cooldown_until"), 0.0) > now_ts:
                continue

            if (
                acc.get("validation_blocked")
                or acc.get("region_restricted")
                or acc.get("disabled")
                or acc.get("banned")
                or acc.get("is_forbidden")
                or _safe_float(acc.get("validation_cooldown_until"), 0.0) > now_ts
            ):
                continue

            if acc.get("aicode_scope_missing"):
                skipped_scope_emails.append(email)
                now_mono = time.monotonic()
                should_log = False
                lock = getattr(self, "_scope_diag_lock", None)
                if lock is not None:
                    with lock:
                        ts_map = getattr(self, "_scope_skip_log_ts", None)
                        if ts_map is None:
                            ts_map = {}
                            self._scope_skip_log_ts = ts_map
                        stale_keys = [k for k, v in ts_map.items() if (now_mono - v) >= 300.0]
                        for k in stale_keys:
                            ts_map.pop(k, None)
                        last_ts = ts_map.get(em_low)
                        if last_ts is None or (now_mono - last_ts) >= 300.0:
                            ts_map[em_low] = now_mono
                            should_log = True
                else:
                    should_log = True
                if should_log:
                    logger.info(
                        f"🛡️ [缺少 aicode 权限跳过] 账号 {email} 缺少 aicode scope，"
                        f"切入将触发 IDE 强制登出，跳过自动选号（请重新 OAuth 授权）"
                    )
                continue

            if not _has_usable_refresh_token(acc):
                continue

            # opus_55 模式专盯 Claude/Opus 5.5 桶，彻底与 Gemini 配额解耦；其余模式盯 Gemini 桶
            quota_info = (acc.get("claude") or {}) if opus_55_only else (acc.get("gemini") or {})
            if _safe_float(quota_info.get("cooldown_until"), 0.0) > now_ts:
                continue
            # FREE 账号无 5H 限制 (quota_5h 为 None 或 has_5h=False)，5h 维度视作 1.0，由周配额单独约束
            has_5h = acc.get("has_5h")
            raw_5h = quota_info.get("quota_5h")
            if has_5h is False or raw_5h is None:
                k_5h = 1.0
            else:
                k_5h = _safe_float(raw_5h, 1.0)
                # 静默模式不主动轮询 Google 时，若记录的 5h 重置点已自然过期且账号不在冷却期，本地判定窗口已重置
                r5_ts = _parse_reset_ts(quota_info.get("reset_time_5h"), now_ts=0.0)
                if r5_ts < float("inf") and r5_ts <= now_ts:
                    k_5h = 1.0
            k_wk = _safe_float(quota_info.get("quota_weekly", 1.0), 1.0)
            rwk_raw = _parse_reset_ts(quota_info.get("reset_time_weekly") or quota_info.get("reset_time"), now_ts=0.0)
            if rwk_raw < float("inf") and rwk_raw <= now_ts:
                k_wk = max(k_wk, 1.0)

            # 周额度 < 1% (UI 显示 0% 用尽) 不作为自动选号新目标；5H 需高于 0.5% 预切底线且不低于设定 5H 软阈值
            if k_wk < MIN_USABLE_WEEKLY:
                k_5h = 0.0
            if k_5h <= H5_PREEMPTIVE_CUT_THRESH or (thresh > H5_PREEMPTIVE_CUT_THRESH and k_5h < thresh) or k_wk < MIN_USABLE_WEEKLY:
                continue

            prio_raw = acc.get("priority")
            priority = 999 if prio_raw is None else int(_safe_float(prio_raw, 999))
            last_used = int(_safe_float(acc.get("last_used_time") or acc.get("last_switched_at") or 0, 0))
            eff_quota = min(k_5h, k_wk)
            reset_wk_ts = _parse_reset_ts(
                quota_info.get("reset_time_weekly") or quota_info.get("reset_time"),
                now_ts=now_ts,
            )
            reset_5h_ts = (
                float("inf")
                if (has_5h is False or raw_5h is None)
                else _parse_reset_ts(quota_info.get("reset_time_5h"), now_ts=now_ts)
            )
            # 6 小时为一档：跨天/跨半天时严格优先消耗最快重置的周额度，同 6 小时档内按剩余可用额度降序
            reset_wk_bucket = (
                int((reset_wk_ts - now_ts) // (6 * 3600))
                if reset_wk_ts < float("inf")
                else 10**9
            )

            is_sweep_scrap = (k_wk < LOW_WEEKLY_SWEEP_MAX) and (
                has_5h is False or raw_5h is None or k_5h >= SWEEP_MIN_5H
            )
            if is_sweep_scrap:
                tier = 0
            elif k_wk >= LOW_WEEKLY_SWEEP_MAX and k_5h >= HEALTHY_5H_MIN and (thresh <= EXHAUSTED_EPS or k_5h > thresh):
                tier = 1
            else:
                tier = 2

            candidates.append({
                "email": email,
                "tier": tier,
                "priority": priority,
                "eff_quota": eff_quota,
                "k_5h": k_5h,
                "k_wk": k_wk,
                "last_used": last_used,
                "reset_wk_ts": reset_wk_ts,
                "reset_wk_bucket": reset_wk_bucket,
                "reset_5h_ts": reset_5h_ts,
            })

        lock = getattr(self, "_scope_diag_lock", None)
        if lock is not None:
            with lock:
                self._last_skipped_scope_missing = list(skipped_scope_emails)
        else:
            self._last_skipped_scope_missing = list(skipped_scope_emails)

        if not candidates:
            return None

        best_tier = min(c["tier"] for c in candidates)
        pool = [c for c in candidates if c["tier"] == best_tier]
        if best_tier == 0:
            pool.sort(
                key=lambda c: (
                    c["priority"],
                    round(c["k_wk"], 6),
                    c["reset_wk_ts"],
                )
            )
            logger.info(
                f"🧹 [周残余清零优先] 优先切往 {pool[0]['email']} "
                f"(周={round(pool[0]['k_wk'] * 100, 1)}%, 5h={round(pool[0]['k_5h'] * 100, 1)}%) 烧穿至 0%"
            )
            return pool[0]["email"]
        if best_tier == 2:
            logger.info("⚠️ [低 5H 残丝兜底选号] 无更高健康账号，低 5H 候选进入最终兜底挑选")

        if strategy == "round-robin":
            pool_emails = {c["email"] for c in pool}
            full_order: List[str] = []
            seen_lower = set()
            key_by_lower = {k.lower(): k for k in accounts.keys()}
            for em in (accounts_order or list(accounts.keys())):
                em_s = str(em).strip()
                if not em_s:
                    continue
                real_key = em_s if em_s in accounts else key_by_lower.get(em_s.lower())
                if real_key and real_key.lower() not in seen_lower:
                    full_order.append(real_key)
                    seen_lower.add(real_key.lower())
            for k in accounts.keys():
                if k.lower() not in seen_lower:
                    full_order.append(k)
                    seen_lower.add(k.lower())

            if current_email in full_order:
                start_idx = (full_order.index(current_email) + 1) % len(full_order)
            else:
                cur_low = (current_email or "").lower()
                low_list = [x.lower() for x in full_order]
                start_idx = ((low_list.index(cur_low) + 1) % len(full_order)) if cur_low in low_list else 0

            for offset in range(len(full_order)):
                candidate_email = full_order[(start_idx + offset) % len(full_order)]
                if candidate_email in pool_emails:
                    return candidate_email

        if strategy == "drain-first":
            # 用尽优先策略（EDF + Best-Fit 装箱）：
            # 1. 优先即将迎来周重置的账号（距最早周重置 6 小时内归为同档，防止周额度过期浪费）；
            # 2. 同周重置档内，优先 5H 满额（>= 95%）的账号，避免切入半残 5H 触发频繁切号；
            # 3. 同 5H 档内，按周剩余额度升序（周额度最少优先），彻底用完一个账号再用下一个；
            # 4. 平局按 5H 更高 -> 重置更近 -> priority 决胜。
            finite_resets = [c["reset_wk_ts"] for c in pool if c["reset_wk_ts"] < float("inf")]
            earliest_reset = min(finite_resets) if finite_resets else float("inf")
            pool.sort(
                key=lambda c: (
                    c["priority"],
                    int((c["reset_wk_ts"] - earliest_reset) // (6 * 3600))
                    if (c["reset_wk_ts"] < float("inf") and earliest_reset < float("inf"))
                    else 10**9,
                    0 if c["k_5h"] >= 0.95 else 1,
                    round(c["k_wk"], 6),
                    -round(c["k_5h"], 6),
                    c["reset_wk_ts"],
                )
            )
            logger.info(
                f"🎯 [用尽优先选号] 选中 {pool[0]['email']} "
                f"(周={round(pool[0]['k_wk'] * 100, 1)}%, 5h={round(pool[0]['k_5h'] * 100, 1)}%) 优先烧尽单号"
            )
            return pool[0]["email"]

        if strategy == "5h-soonest":
            # 5H 临期优先（周临期兜底 + 5H > 5% 最早截止期优先 EDF）：
            # 1. 优先 5H > 5%（round 6 位对齐）的候选，避免切入极残丝 5H 触发频繁切号；
            # 2. 若有账号周重置在 (0, 6h] 内，优先兜底抢救即将过期的周额度（按周重置升序）；
            # 3. 常规档：已有未来 5H 倒计时的账号排在未起表 / FREE 无 5H 倒计时账号之前，按 reset_time_5h 升序；
            # 4. 平局按周剩余升序（与 drain-first 一致，先烧小余量）-> 周重置升序 -> 5H 剩余降序决胜。
            def _h5_soonest_key(c: Dict[str, Any]) -> Tuple[Any, ...]:
                rwk = c["reset_wk_ts"]
                r5h = c["reset_5h_ts"]
                in_wk_rescue = (
                    math.isfinite(rwk)
                    and 0.0 < (rwk - now_ts) <= WEEKLY_RESCUE_WINDOW_SEC
                )
                h5_ok = 0 if round(c["k_5h"], 6) > H5_SOONEST_MIN_5H else 1
                return (
                    c["priority"],
                    h5_ok,
                    0 if in_wk_rescue else 1,
                    rwk if in_wk_rescue else float("inf"),
                    0 if math.isfinite(r5h) else 1,
                    r5h,
                    round(c["k_wk"], 6),
                    rwk,
                    -round(c["k_5h"], 6),
                )

            pool.sort(key=_h5_soonest_key)
            logger.info(
                f"⏱️ [5H 临期优先选号] 选中 {pool[0]['email']} "
                f"(5h={round(pool[0]['k_5h'] * 100, 1)}%, 周={round(pool[0]['k_wk'] * 100, 1)}%)"
            )
            return pool[0]["email"]

        if strategy == "least-used":
            pool.sort(
                key=lambda c: (
                    c["last_used"],
                    c["priority"],
                    -round(c["eff_quota"], 6),
                    -round(c["k_wk"], 6),
                    -round(c["k_5h"], 6),
                )
            )
            return pool[0]["email"]

        if opus_55_only:
            # Opus 5.5 专属排程：按周恢复时间越近越优先（每 6 小时一档避免额度过期浪费），同档内按可用剩余额度降序
            pool.sort(
                key=lambda c: (
                    c["priority"],
                    c["reset_wk_bucket"],
                    -round(c["eff_quota"], 6),
                    -round(c["k_wk"], 6),
                    -round(c["k_5h"], 6),
                    c["reset_wk_ts"],
                )
            )
            return pool[0]["email"]

        if free_only:
            pool.sort(
                key=lambda c: (
                    c["priority"],
                    -round(c["eff_quota"], 6),
                    -round(c["k_wk"], 6),
                    -round(c["k_5h"], 6),
                )
            )
            return pool[0]["email"]

        # highest-quota / sticky / 默认：优先选择马上到期的（距最早周重置 6 小时内归为同档），同档内额度最多的优先
        finite_resets = [c["reset_wk_ts"] for c in pool if c["reset_wk_ts"] < float("inf")]
        earliest_reset = min(finite_resets) if finite_resets else float("inf")
        pool.sort(
            key=lambda c: (
                c["priority"],
                int((c["reset_wk_ts"] - earliest_reset) // (6 * 3600))
                if (c["reset_wk_ts"] < float("inf") and earliest_reset < float("inf"))
                else 10**9,
                -round(c["eff_quota"], 6),
                -round(c["k_wk"], 6),
                -round(c["k_5h"], 6),
                c["reset_wk_ts"],
            )
        )
        return pool[0]["email"]

    def check_and_rotate_once(self) -> bool:
        """执行单次配额检查与必要时的自动轮换 (零额外 HTTP 本地 LS 感知 + 429 事件被动切号)"""
        rot_mode, depletion_thresh, rot_strategy = self._load_runtime_settings()
        if rot_mode == "off":
            return False

        bg_usage_polling = self._is_background_usage_polling_enabled()

        ENGINE = None
        if self.data_dir == BASE_DATA_DIR:
            try:
                from hub.server import ENGINE as _LIVE_ENGINE
                ENGINE = _LIVE_ENGINE
            except Exception:
                ENGINE = None

        if ENGINE is not None:
            hub_data = ENGINE.load_accounts()
        else:
            hub_data = self.switcher.load_hub_accounts()

        accounts = hub_data.get("accounts", {})
        active_email = hub_data.get("active_email", "")

        if not active_email or active_email not in accounts:
            return False

        # 0.5 零网络开销 IDE 429 日志增量被动嗅探：发现真实配额耗尽 429 才触发被动切号（先经本地 LS 真相核验，拦截瞬时并发 429）
        if getattr(self, "log_watcher", None) is not None:
            ev429 = self.log_watcher.poll(now_ts=time.time())
            if ev429:
                ev_bkt = ev429["bucket"]
                ev_bkt_explicit = bool(ev429.get("bucket_explicit", True))
                ev_rst = int(ev429.get("reset_sec") or 0)
                ev_confirmed = bool(ev429.get("quota_confirmed", False))
                ev_line = str(ev429.get("line") or "")
                if ENGINE is not None:
                    res429 = ENGINE.rotate_on_429(
                        exhausted_email=active_email,
                        bucket=ev_bkt,
                        reset_sec=ev_rst,
                        quota_confirmed=ev_confirmed,
                        raw_line=ev_line,
                        bucket_explicit=ev_bkt_explicit,
                    )
                    if res429.get("rotated"):
                        self.log_watcher.anchor_eof()
                        return True
                else:
                    # 独立运行模式：先检查最近缓存是否明确健康且无配额耗尽证据，拦截瞬时并发 429
                    now_ev = time.time()
                    primary_bkt = "claude" if rot_mode == "opus_55" else "gemini"
                    if not ev_bkt_explicit:
                        ev_bkt = primary_bkt
                    bkt_obj = accounts[active_email].setdefault(ev_bkt, {})
                    prev_5h_ev = _safe_float(bkt_obj.get("quota_5h", 1.0), 1.0)
                    prev_wk_ev = _safe_float(bkt_obj.get("quota_weekly", 1.0), 1.0)
                    has_5h_ev = bool(accounts[active_email].get("has_5h", True))
                    last_ref_ev = int(accounts[active_email].get("last_refreshed_ts") or 0)
                    fresh_healthy_ev = (
                        not ev_confirmed
                        and ev_rst <= 0
                        and last_ref_ev > 0
                        and (now_ev - last_ref_ev) <= 90
                        and ((prev_5h_ev >= 0.10 and prev_wk_ev >= 0.05) if has_5h_ev else (prev_wk_ev >= 0.10))
                    )
                    if fresh_healthy_ev:
                        logger.warning(
                            f"🛡️ [429 瞬时限流拦截] 账号 {active_email} ({ev_bkt}) 近期实测配额充沛 "
                            f"(5h={round(prev_5h_ev * 100, 1)}%, 周={round(prev_wk_ev * 100, 1)}%) 且无耗尽重置时长，拒绝误切"
                        )
                    else:
                        eff_rst_ev = max(0, int(ev_rst or 0))
                        if eff_rst_ev <= 0 and has_5h_ev and prev_wk_ev >= MIN_USABLE_WEEKLY:
                            r5_ev = _parse_reset_ts(bkt_obj.get("reset_time_5h"), now_ts=0.0)
                            if r5_ev < float("inf") and 0 < (r5_ev - now_ev) <= 6 * 3600:
                                eff_rst_ev = int(r5_ev - now_ev)
                        if not is_free_account(accounts[active_email]) and accounts[active_email].get("has_5h") is not False:
                            bkt_obj["quota_5h"] = 0.0
                        cd_dur = (
                            min(MAX_COOLDOWN_SEC, max(60, eff_rst_ev + 15))
                            if eff_rst_ev > 0
                            else 1800
                        )
                        until_ts = now_ev + cd_dur
                        bkt_obj["cooldown_until"] = until_ts
                        bkt_obj["cooldown_set_ts"] = int(now_ev)
                        if eff_rst_ev > 18000:
                            bkt_obj["quota_weekly"] = 0.0
                        self._set_bucket_cooldown(active_email, ev_bkt, until_ts)
                        self.switcher.save_hub_accounts(hub_data)

        # 1. 优先从运行中的本地 language_server 实时同步当前活跃账号配额 (0 外部 HTTP 开销)
        # 即使静默模式关闭了 Google usage checking，仍每 60s 检查活跃账号 OAuth2 access_token 临期自动续签，绝不让令牌挂掉导致掉登录页
        now_ts = time.time()
        if ENGINE is not None:
            ls_synced = ENGINE.sync_from_local_language_server(hub_data)
            saved_sync = False
            poll_gap = 60.0 if (ls_synced or not bg_usage_polling) else 15.0
            if now_ts - self.last_full_refresh_ts >= poll_gap:
                active_acc = accounts[active_email]
                if bg_usage_polling:
                    ok_ref = ENGINE.refresh_single_account_quota(active_email, active_acc)
                    if ok_ref:
                        ENGINE.save_accounts(hub_data)
                        saved_sync = True
                else:
                    _, was_ref = ENGINE.ensure_fresh_token(active_acc)
                    if was_ref:
                        ENGINE.save_accounts(hub_data)
                        saved_sync = True
                self.last_full_refresh_ts = now_ts
            if ls_synced and not saved_sync:
                ENGINE.save_accounts(hub_data)
        else:
            active_acc = accounts[active_email]
            if now_ts - self.last_full_refresh_ts >= 60.0:
                at, was_ref = self.switcher.ensure_fresh_token(active_acc)
                if was_ref:
                    self.switcher.save_hub_accounts(hub_data)
                if bg_usage_polling and at:
                    quotas, resets, val_url = self.switcher.fetch_live_quota(at)
                    if val_url:
                        active_acc["validation_blocked"] = True
                        active_acc["validation_url"] = val_url
                        self.switcher.save_hub_accounts(hub_data)
                    elif quotas:
                        if "gemini-weekly" in quotas or "gemini-5h" in quotas:
                            has_5h_bkt = ("gemini-5h" in quotas)
                            active_acc["has_5h"] = has_5h_bkt
                            g_obj = active_acc.setdefault("gemini", {})
                            if "gemini-weekly" in quotas:
                                g_obj["quota_weekly"] = quotas["gemini-weekly"]
                            if resets.get("gemini-weekly"):
                                g_obj["reset_time_weekly"] = resets["gemini-weekly"]
                                g_obj["reset_time"] = resets["gemini-weekly"]
                            if has_5h_bkt:
                                g_obj["quota_5h"] = quotas["gemini-5h"]
                                if resets.get("gemini-5h"):
                                    g_obj["reset_time_5h"] = resets["gemini-5h"]
                            else:
                                g_obj["quota_5h"] = None
                                g_obj["reset_time_5h"] = ""
                        if "3p-weekly" in quotas:
                            c_obj = active_acc.setdefault("claude", {})
                            c_obj["quota_weekly"] = quotas["3p-weekly"]
                            if resets.get("3p-weekly"):
                                c_obj["reset_time_weekly"] = resets["3p-weekly"]
                        if "3p-5h" in quotas:
                            c_obj = active_acc.setdefault("claude", {})
                            c_obj["quota_5h"] = quotas["3p-5h"]
                            if resets.get("3p-5h"):
                                c_obj["reset_time_5h"] = resets["3p-5h"]
                        if "gemini4-weekly" in quotas:
                            g4_obj = active_acc.setdefault("gemini4", {})
                            g4_obj["quota_weekly"] = quotas["gemini4-weekly"]
                            if resets.get("gemini4-weekly"):
                                g4_obj["reset_time_weekly"] = resets["gemini4-weekly"]
                        self.switcher.save_hub_accounts(hub_data)
                self.last_full_refresh_ts = now_ts

        active_acc = accounts[active_email]
        is_opus_55_mode = (rot_mode == "opus_55")
        bucket_info = (active_acc.get("claude") or {}) if is_opus_55_mode else (active_acc.get("gemini") or {})
        bucket_label = "Opus 5.5" if is_opus_55_mode else "Gemini"
        has_5h = active_acc.get("has_5h")
        raw_5h = bucket_info.get("quota_5h")
        if has_5h is False or raw_5h is None:
            check_5h = 1.0
        else:
            check_5h = _safe_float(raw_5h, 1.0)
        check_wk = _safe_float(bucket_info.get("quota_weekly", 1.0), 1.0)
        cd_until = float(bucket_info.get("cooldown_until") or 0.0)
        if cd_until <= now_ts:
            wk_rst_ts = _parse_reset_ts(bucket_info.get("reset_time_weekly", bucket_info.get("reset_time", "")), now_ts=0.0)
            if wk_rst_ts < float("inf") and wk_rst_ts > 0 and wk_rst_ts <= (now_ts - 60):
                check_wk = 1.0
            h5_rst_ts = _parse_reset_ts(bucket_info.get("reset_time_5h", ""), now_ts=0.0)
            if h5_rst_ts < float("inf") and h5_rst_ts > 0 and h5_rst_ts <= (now_ts - 60):
                check_5h = 1.0
        if check_wk <= EXHAUSTED_EPS:
            check_5h = 0.0
        self._update_5h_burn_velocity(active_email, check_5h, now_ts)

        # 2. 防 429 分层门禁：
        #    - 5H 触及 <= 0.5% (H5_PREEMPTIVE_CUT_THRESH，Hub 界面显示 0%) 即预切，零 429 避开高峰期中转风控；
        #    - 周额度必须彻底烧穿至真 0% (<= EXHAUSTED_EPS) 才算周耗尽，绝不提前浪费周余额；
        #    - 若用户设置了高于 0.5% 的软阈值 (depletion_thresh)，按用户阈值对 5H 生效。
        is_5h_preemptive = (has_5h is not False and raw_5h is not None and check_5h <= H5_PREEMPTIVE_CUT_THRESH)
        is_wk_exhausted = (check_wk <= EXHAUSTED_EPS)
        is_truly_exhausted = (is_5h_preemptive or is_wk_exhausted)
        if depletion_thresh <= H5_PREEMPTIVE_CUT_THRESH:
            is_depleted = is_truly_exhausted
        else:
            is_depleted = is_truly_exhausted or (check_5h < depletion_thresh)

        bkt_track_key = (active_email, "claude" if is_opus_55_mode else "gemini")
        prev_seen = self._last_seen_bucket.get(bkt_track_key)
        if not is_depleted:
            self._last_seen_bucket[bkt_track_key] = (check_5h, check_wk)
            self._cliff_zero_streak.pop(bkt_track_key, None)

        tier_mismatch_ultra_only = (rot_mode == "ultra_only" and not is_ultra_account(active_acc))
        tier_mismatch_free_only = (rot_mode == "free_only" and is_pro_account(active_acc))
        tier_mismatch_pro_only = (rot_mode in ("pro_only", "opus_55") and not is_pro_account(active_acc))
        if (
            not is_depleted
            and not active_acc.get("validation_blocked")
            and not tier_mismatch_ultra_only
            and not tier_mismatch_free_only
            and not tier_mismatch_pro_only
        ):
            if getattr(self, "recovery", None) is not None:
                try:
                    if self.recovery.has_parked_exhausted_sessions():
                        bkt_health = self._compute_active_bucket_healthy_map(
                            active_email, active_acc, depletion_thresh, now_ts
                        )
                        self.recovery.recover_parked_exhausted_sessions(
                            active_email=active_email,
                            active_bucket_healthy_map=bkt_health,
                        )
                except Exception as ex:
                    logger.warning(f"检查/唤醒挂起等待会话异常: {ex}")
            return False

        # 2.5 单帧断崖归零防抖：若上一轮采样周额度 >= 5% 却单帧骤降至 0%（或 5H >= 15% 骤降至 0%），
        #     必须连续 2 轮独立采样均确认归零才允许热切，防止本地 language_server 瞬时毛刺误杀会话
        if (
            is_depleted
            and not active_acc.get("validation_blocked")
            and not tier_mismatch_ultra_only
            and not tier_mismatch_free_only
            and not tier_mismatch_pro_only
            and prev_seen is not None
        ):
            prev_5h, prev_wk = prev_seen
            is_wk_cliff = (prev_wk >= 0.05 and check_wk <= EXHAUSTED_EPS)
            # 若周额度同期出现真实扣减（如 Opus 5.5 5H 100% -> 0% 同时周 100% -> 50%），证明为真实消耗而非单帧假零毛刺，直接放行切号
            wk_dropped_with_consumption = (check_wk > EXHAUSTED_EPS and (prev_wk - check_wk) >= 0.01)
            is_5h_cliff = (
                check_wk > EXHAUSTED_EPS
                and not wk_dropped_with_consumption
                and prev_5h >= 0.25
                and check_5h <= EXHAUSTED_EPS
            )
            if is_wk_cliff or is_5h_cliff:
                streak = int(self._cliff_zero_streak.get(bkt_track_key, 0)) + 1
                self._cliff_zero_streak[bkt_track_key] = min(streak, 2)
                if streak < 2:
                    logger.warning(
                        f"🛡️ [断崖假零防抖拦截] 账号 {active_email} ({bucket_label}) 单帧由 "
                        f"5h={round(prev_5h * 100, 1)}%/周={round(prev_wk * 100, 1)}% 骤降至 "
                        f"5h={round(check_5h * 100, 1)}%/周={round(check_wk * 100, 1)}%，暂缓切号等待下一轮复核 (1/2)"
                    )
                    return False

        # 3. 检查人工干预保护锁：若配额尚未彻底枯竭且人工锁针对当前账号仍有效，暂缓切号；彻底耗尽 (<=0.0001) 时强制接管轮换
        lock = self.get_manual_lock()
        locked_email = (lock.get("locked_email") or lock.get("manual_account") or "") if lock else ""
        lock_applies = bool(lock) and (not locked_email or locked_email.lower() == active_email.lower())
        if lock_applies and not active_acc.get("validation_blocked") and not is_truly_exhausted:
            remaining_sec = int(lock.get("locked_until", 0) - time.time())
            logger.info(f"🔒 [人工保护锁生效中] 锁定账号: {locked_email or active_email}，剩余时长: {remaining_sec}s，暂缓切号")
            return False

        # 4. 寻找最佳备用候选（开启多机防撞号时先声明抢号租约并按编号裁决并发冲突）
        next_email = self.pick_best_standby_account(
            accounts,
            active_email,
            rot_mode=rot_mode,
            depletion_thresh=depletion_thresh,
            strategy=rot_strategy,
            accounts_order=hub_data.get("accounts_order") or list(accounts.keys()),
        )
        if not next_email:
            no_standby_key = (active_email, rot_mode)
            prev_key, prev_ts = self._last_no_standby_log
            if prev_key != no_standby_key or (now_ts - prev_ts) >= 300.0:
                self._last_no_standby_log = (no_standby_key, now_ts)
                eff_cut_pct = round(max(H5_PREEMPTIVE_CUT_THRESH, depletion_thresh) * 100, 1)
                logger.warning(
                    f"🚨 [{bucket_label} 防 429 预切预警] 账号: {active_email} ({rot_mode}/{rot_strategy}) · "
                    f"5h={round(check_5h * 100, 2)}%, 周={round(check_wk * 100, 2)}%, 5H底线={eff_cut_pct}%"
                )
                logger.error("❌ 全池备用账号均已耗尽或处于不可用状态，无法自动切号！(同类提示 5 分钟内折叠)")
            self._maybe_park_exhausted(active_email, is_opus_55_mode, now_ts, reason="pool_exhausted")
            return False

        self._last_no_standby_log = (("", ""), 0.0)
        if tier_mismatch_ultra_only and not is_depleted and not active_acc.get("validation_blocked"):
            logger.info(
                f"🏆 [仅限 Ultra 池保护] 当前活跃账号 {active_email} 非 Google AI Ultra，自动切换至 Ultra 账号池"
            )
        elif tier_mismatch_free_only and not is_depleted and not active_acc.get("validation_blocked"):
            logger.info(
                f"🛡️ [仅限免费池保护] 当前活跃账号 {active_email} 属于 PRO，自动切换至 FREE 账号池以保护付费额度"
            )
        elif tier_mismatch_pro_only and not is_depleted and not active_acc.get("validation_blocked"):
            logger.info(
                f"👑 [PRO 池保护] 当前活跃账号 {active_email} 属于 FREE 账号，自动切换至 PRO 账号池"
            )
        else:
            eff_cut_pct = round(max(H5_PREEMPTIVE_CUT_THRESH, depletion_thresh) * 100, 1)
            logger.warning(
                f"🚨 [{bucket_label} 防 429 预切预警] 账号: {active_email} ({rot_mode}/{rot_strategy}) · "
                f"5h={round(check_5h * 100, 2)}%, 周={round(check_wk * 100, 2)}%, 5H底线={eff_cut_pct}%，启动零 429 瀑布轮换！"
            )

        fleet_guard = None
        claim_active = False
        handoff_to_switch = False
        try:
            from core.fleet_sync import get_fleet_sync_guard
            fg = get_fleet_sync_guard()
            if fg.is_running and getattr(fg, "anti_collision_enabled", True):
                fleet_guard = fg
                fleet_guard.set_local_active(active_email)
                tried_emails = {next_email}
                while True:
                    fleet_guard.begin_claim(next_email)
                    claim_active = True
                    time.sleep(0.06)
                    conflict_badge = fleet_guard.has_higher_priority_claim_conflict(next_email)
                    if not conflict_badge:
                        handoff_to_switch = True
                        break
                    logger.warning(
                        f"🛡️ [多机抢号让位] 目标 {next_email} 正由友机 #{conflict_badge} 占用/切入，改选下一顺位"
                    )
                    fleet_guard.finish_claim(active_email)
                    claim_active = False
                    alt_next = self.pick_best_standby_account(
                        accounts,
                        active_email,
                        rot_mode=rot_mode,
                        depletion_thresh=depletion_thresh,
                        strategy=rot_strategy,
                        accounts_order=hub_data.get("accounts_order") or list(accounts.keys()),
                        exclude_emails=tried_emails,
                    )
                    if not alt_next:
                        self._maybe_park_exhausted(
                            active_email, is_opus_55_mode, now_ts, reason="fleet_peer_occupied"
                        )
                        return False
                    tried_emails.add(alt_next)
                    next_email = alt_next
        except Exception as e:
            logger.debug(f"多机协同抢号跳过: {e}")
        finally:
            if fleet_guard is not None and claim_active and not handoff_to_switch:
                try:
                    fleet_guard.finish_claim(active_email)
                except Exception:
                    pass
                claim_active = False

        logger.info(f"🚀 [自动瀑布切号] 触发账号平滑轮换 ({rot_strategy}): {active_email} -> {next_email}")
        switch_kwargs: Dict[str, Any] = {
            "force_hot_switch": True,
            "inject_recovery": True,
        }
        try:
            sig_params = inspect.signature(self.switcher.switch_account).parameters
            if "is_auto_rotation" in sig_params:
                switch_kwargs["is_auto_rotation"] = True
            elif "allow_cold_restart" in sig_params:
                switch_kwargs["allow_cold_restart"] = False
            elif "cold_restart" in sig_params:
                switch_kwargs["cold_restart"] = False
        except (TypeError, ValueError):
            pass

        ok = False
        msg = ""
        try:
            ok, msg = self.switcher.switch_account(next_email, **switch_kwargs)
        finally:
            if fleet_guard is not None and claim_active:
                try:
                    fleet_guard.finish_claim(next_email if ok else active_email)
                except Exception:
                    pass

        active_bkt = "claude" if is_opus_55_mode else "gemini"
        if ok:
            # 仅当人工锁明确指向被切走的旧号 active_email 时清理锁文件，绝不清除指向 next_email 或切号途中新设的锁
            cur_lock = self.get_manual_lock()
            if cur_lock:
                cur_locked_email = (cur_lock.get("locked_email") or cur_lock.get("manual_account") or "").strip().lower()
                if (
                    cur_locked_email
                    and cur_locked_email == active_email.strip().lower()
                    and cur_locked_email != next_email.strip().lower()
                ):
                    self.clear_manual_lock()
            # 成功切走后精准对齐原账号冷却期：5H 预切且已知未来 reset_time_5h 时按真实剩余时间 + 15s 冷却（不再无脑罚 30 分钟）；
            # 周耗尽或未知重置时间时保持 1800s 防乒乓冷却锁。
            self._last_seen_bucket.pop(bkt_track_key, None)
            self._cliff_zero_streak.pop(bkt_track_key, None)
            self._last_active_5h = 1.0
            self._last_park_scan_ts = 0.0
            now_post = time.time()
            cd_sec = 1800.0
            if not is_wk_exhausted and check_wk >= MIN_USABLE_WEEKLY:
                raw_h5_rst = _parse_reset_ts(bucket_info.get("reset_time_5h", ""), now_ts=0.0)
                if raw_h5_rst < float("inf") and 0 < (raw_h5_rst - now_post) <= 6 * 3600:
                    cd_sec = float(max(60, int(raw_h5_rst - now_post) + 15))
            self._set_bucket_cooldown(active_email, active_bkt, now_post + cd_sec)
            if getattr(self, "log_watcher", None) is not None:
                self.log_watcher.anchor_eof()
            logger.info(f"✅ {msg}")
            return True
        else:
            # 目标切换失败，短冷却 5 分钟避免死循环撞墙
            self._set_bucket_cooldown(next_email, active_bkt, time.time() + 300.0)
            logger.error(f"❌ 切换账号失败: {msg}")
            return False

    def _update_5h_burn_velocity(self, active_email: str, cur_5h: float, now_ts: float) -> None:
        """按连续本地 language_server 采样更新 5H 消耗速率 (EMA，空闲自动衰减归零)。"""
        prev_em = self._last_active_email
        prev_5h = self._last_active_5h
        prev_ts = self._last_active_5h_ts
        if active_email != prev_em or prev_ts <= 0.0 or cur_5h > prev_5h + 0.01:
            # 切号、首次采样或 5H 重置回满：清空历史速率
            self._burn_rate_5h_per_sec = 0.0
        else:
            dt = now_ts - prev_ts
            if dt >= 0.5:
                dq = prev_5h - cur_5h
                if dq > 1e-6:
                    inst_rate = dq / dt
                    if self._burn_rate_5h_per_sec <= 0.0:
                        self._burn_rate_5h_per_sec = inst_rate
                    else:
                        self._burn_rate_5h_per_sec = 0.6 * inst_rate + 0.4 * self._burn_rate_5h_per_sec
                else:
                    # 无消耗时逐轮指数衰减，空闲迅速回落到慢速轮询
                    self._burn_rate_5h_per_sec *= 0.5
                    if self._burn_rate_5h_per_sec < 1e-6:
                        self._burn_rate_5h_per_sec = 0.0
        self._last_active_email = active_email
        self._last_active_5h = cur_5h
        self._last_active_5h_ts = now_ts

    def _compute_next_poll_sleep(self) -> float:
        """零外网轮询·用量速率自适应 (TTE) 本地回环间隔：
        - 用的快 -> 依据预计触底时间 TTE = (5H - 0.9%) / v 取 TTE / 3 自动提速；
        - 用的慢/空闲 -> 自动放缓至 10s 至 20s；
        - 5H < 5% 低残量区收紧至 2.5s 至 5.0s，全局地板 2.5s 绝不每秒狂刷。
        """
        if getattr(self, "_cliff_zero_streak", None):
            return POLL_MIN_SEC
        cur_5h = float(getattr(self, "_last_active_5h", 1.0))
        rate = float(getattr(self, "_burn_rate_5h_per_sec", 0.0))

        if cur_5h < LOW_5H_FAST_POLL_THRESH:
            ceil_sec = POLL_LOW_MAX_SEC
        elif cur_5h < MID_5H_FAST_POLL_THRESH:
            ceil_sec = POLL_MID_MAX_SEC
        else:
            ceil_sec = max(float(self.check_interval), POLL_IDLE_MAX_SEC)

        if rate > 1e-6:
            margin = max(0.0, cur_5h - H5_PREEMPTIVE_CUT_THRESH)
            tte_sec = margin / rate
            # 预留约 3 次采样机会捕捉 0.9% 切点
            target_sec = tte_sec / 3.0
            return round(max(POLL_MIN_SEC, min(ceil_sec, target_sec)), 2)

        return round(max(POLL_MIN_SEC, ceil_sec), 2)

    def run_daemon(self, stop_event: Optional[threading.Event] = None):
        """常驻守护进程循环，支持通过可选 stop_event 优雅停止"""
        logger.info(f"🛡️ Antigravity 配额看门狗守护进程已启动 (检查间隔: {self.check_interval}s)")
        try:
            from hub.server import wait_for_upstream_network_ready
            wait_for_upstream_network_ready(timeout_sec=30.0, poll_interval=1.0)
        except Exception:
            pass
        while not (stop_event is not None and stop_event.is_set()):
            try:
                self.check_and_rotate_once()
            except Exception as e:
                logger.error(f"❌ 看门狗循环异常: {e}")
            sleep_sec = self._compute_next_poll_sleep()
            if stop_event is not None:
                stop_event.wait(sleep_sec)
            else:
                time.sleep(sleep_sec)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [QuotaRotator] %(message)s"
    )
    rotator = AntigravityQuotaRotator()
    rotator.run_daemon()
