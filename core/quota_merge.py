#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/quota_merge.py - 配额同窗口防回弹与权威补满合并单一真源 (SSOT)
==================================================================
纯函数、零副作用，供 hub/server.py 与 core/fleet_sync.py 共同调用：
1. 统一定义配额来源等级与权威补满戳 (h5_refill_ts / weekly_refill_ts) 裁决规则；
2. 消除分散在多处的重复防回弹判断，防范双机时钟偏移乒乓、v1 伪造大戳与并发写盘覆盖。
"""

import copy
import math
import time
from typing import Any, Dict, Optional, Tuple

from core.antiban import should_accept_quota_snapshot
from core.time_utils import parse_iso_ts


QUOTA_MERGE_PROTOCOL_VERSION = 2
SOURCE_LIVE_API = "live_api"
SOURCE_LS_FORCE = "ls_force"
SOURCE_LS_REALTIME = "ls_realtime"
SOURCE_LS_CACHED = "ls_cached"
SOURCE_PEER_SYNC = "peer_sync"

WINDOW_TOL_SEC = 120.0
EPSILON = 0.005
SIGNIFICANT_REFILL_DELTA = 0.15
FULL_RESET_FLOOR = 0.98
ZERO_RECOVERY_CEIL = 0.005
REFILL_STAMP_COOLDOWN_SEC = 300
PEER_REFILL_SKEW_SEC = 30
REFILL_TS_FIELDS = ("h5_refill_ts", "weekly_refill_ts")


def _to_finite_float(val: Any) -> Optional[float]:
    """排除 None 与 bool，返回有限 float 或 None。"""
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if math.isfinite(f) else None


def clamp_refill_ts(raw_ts: Any, now_ts: float) -> int:
    """安全将补满时间戳钳制在 [0, int(now_ts) + PEER_REFILL_SKEW_SEC]。"""
    if raw_ts is None or isinstance(raw_ts, bool):
        return 0
    try:
        ts_i = int(float(raw_ts))
    except (TypeError, ValueError, OverflowError):
        return 0
    if ts_i <= 0:
        return 0
    upper = max(0, int(now_ts) + PEER_REFILL_SKEW_SEC)
    return min(ts_i, upper)


def is_same_active_window(
    old_rst_iso: Optional[str],
    new_rst_iso: Optional[str],
    now_ts: float,
    window_tol_sec: float = WINDOW_TOL_SEC,
) -> bool:
    """判定两侧重置时刻是否均处于未来且落在同一活跃重置窗口容差内。"""
    old_ts = parse_iso_ts(old_rst_iso)
    new_ts = parse_iso_ts(new_rst_iso)
    if old_ts is None or new_ts is None:
        return False
    if old_ts <= now_ts or new_ts <= now_ts:
        return False
    return abs(new_ts - old_ts) <= float(window_tol_sec)


def reconcile_metric(
    old_val: Any,
    old_rst: Optional[str],
    new_val: Any,
    new_rst: Optional[str],
    *,
    source: str,
    now_ts: float,
    old_refill_ts: int = 0,
    new_refill_ts: int = 0,
    prev_obs_ts: float = 0.0,
    recent_local_ls: bool = False,
    force_manual: bool = False,
    is_weekly: bool = False,
    peer_legacy: bool = False,
    remote_source: str = "",
) -> Tuple[bool, int]:
    """
    单一配额指标裁决：返回 (accepted, effective_refill_ts)。
    """
    old_r = clamp_refill_ts(old_refill_ts, now_ts)
    new_f = _to_finite_float(new_val)
    if new_f is None or not should_accept_quota_snapshot(
        old_rst, new_rst, prev_obs_ts, now_ts, now_ts
    ):
        return False, old_r

    new_r = clamp_refill_ts(new_refill_ts, now_ts)
    base_r = max(old_r, new_r)

    old_f = _to_finite_float(old_val)
    if old_f is None:
        if source == SOURCE_PEER_SYNC:
            if not peer_legacy and (parse_iso_ts(new_rst) or 0) > now_ts and new_r > 0:
                return True, new_r
            return True, 0
        return True, (new_r if source in (SOURCE_LIVE_API, SOURCE_LS_FORCE) else 0)
    if not is_same_active_window(old_rst, new_rst, now_ts):
        if (
            source == SOURCE_PEER_SYNC
            and not peer_legacy
            and (parse_iso_ts(new_rst) or 0) > now_ts
            and new_r > old_r + PEER_REFILL_SKEW_SEC
        ):
            return True, new_r
        return True, 0
    if new_f <= old_f + EPSILON:
        if source == SOURCE_PEER_SYNC and new_f < old_f - EPSILON:
            rem_src_norm = str(remote_source or "").strip().lower()
            is_legacy_lan_drop = (
                peer_legacy
                and (old_f - new_f) >= SIGNIFICANT_REFILL_DELTA
                and (not rem_src_norm or rem_src_norm.startswith("lan_sync"))
            )
            if (old_r > 0 and new_r + PEER_REFILL_SKEW_SEC < old_r) or is_legacy_lan_drop:
                return False, old_r
        return True, old_r

    # 同活跃未来窗口且向上跃升 (new_f > old_f + EPSILON)
    is_significant = (
        (old_f <= ZERO_RECOVERY_CEIL)
        or (new_f >= FULL_RESET_FLOOR)
        or ((new_f - old_f) >= SIGNIFICANT_REFILL_DELTA)
    )
    now_i = int(now_ts)

    if source == SOURCE_LIVE_API:
        if force_manual or is_significant or not recent_local_ls:
            if is_significant and (now_i - old_r) >= REFILL_STAMP_COOLDOWN_SEC:
                return True, now_i
            return True, base_r
        return False, old_r

    if source == SOURCE_LS_FORCE:
        if is_significant:
            if (now_i - old_r) >= REFILL_STAMP_COOLDOWN_SEC:
                return True, now_i
            return True, base_r
        return False, old_r

    if source == SOURCE_PEER_SYNC:
        if not peer_legacy and new_r > old_r + PEER_REFILL_SKEW_SEC:
            return True, new_r
        return False, old_r

    return False, old_r


def merge_quota_bucket(
    local_bkt: Any,
    incoming_bkt: Any,
    *,
    source: str,
    now_ts: float,
    include_5h: bool = True,
    disk_advanced: bool = False,
    cur_disk_ref_ts: int = 0,
    peer_legacy: bool = False,
    remote_source: str = "",
) -> Tuple[Any, bool]:
    """
    桶级配额合并，保持非原地 deepcopy 语义，返回 (merged_bucket, blocked)。
    """
    if not isinstance(incoming_bkt, dict) or not isinstance(local_bkt, dict):
        return copy.deepcopy(incoming_bkt), False

    merged = copy.deepcopy(incoming_bkt)
    blocked = False

    def _set_refill_stamp(refill_key: str, stamp: int) -> None:
        if stamp > 0:
            merged[refill_key] = stamp
        else:
            merged.pop(refill_key, None)

    def _revert_field(
        val_key: str,
        rst_keys: Tuple[str, ...],
        refill_key: str,
        old_r: int,
    ) -> None:
        if val_key in local_bkt:
            merged[val_key] = copy.deepcopy(local_bkt.get(val_key))
        else:
            merged.pop(val_key, None)
        for rk in rst_keys:
            if rk in local_bkt:
                merged[rk] = copy.deepcopy(local_bkt.get(rk))
            else:
                merged.pop(rk, None)
        loc_cd = _to_finite_float(local_bkt.get("cooldown_until"))
        if loc_cd is not None and loc_cd > now_ts:
            merged["cooldown_until"] = copy.deepcopy(local_bkt.get("cooldown_until"))
        _set_refill_stamp(refill_key, old_r)

    def _extract_rst(bkt: Dict[str, Any], rst_keys: Tuple[str, ...]) -> Optional[str]:
        return bkt.get(rst_keys[0]) or (
            bkt.get(rst_keys[1]) if len(rst_keys) > 1 else None
        )

    field_specs = []
    if include_5h:
        field_specs.append(("quota_5h", ("reset_time_5h",), "h5_refill_ts", False))
    field_specs.append(("quota_weekly", ("reset_time_weekly", "reset_time"), "weekly_refill_ts", True))

    if source == SOURCE_LIVE_API and not disk_advanced:
        for val_key, rst_keys, refill_key, _ in field_specs:
            old_v = local_bkt.get(val_key)
            new_v = merged.get(val_key)
            old_rst = _extract_rst(local_bkt, rst_keys)
            new_rst = _extract_rst(merged, rst_keys)
            old_r = clamp_refill_ts(local_bkt.get(refill_key), now_ts)
            new_r = clamp_refill_ts(merged.get(refill_key), now_ts)
            old_f = _to_finite_float(old_v)
            new_f = _to_finite_float(new_v)
            if new_f is None:
                if old_f is not None:
                    _revert_field(val_key, rst_keys, refill_key, old_r)
                    blocked = True
                else:
                    _set_refill_stamp(refill_key, old_r)
                continue
            if not should_accept_quota_snapshot(old_rst, new_rst, 0.0, now_ts, now_ts):
                _revert_field(val_key, rst_keys, refill_key, old_r)
                blocked = True
                continue
            if old_f is None:
                final_r = new_r
            elif is_same_active_window(old_rst, new_rst, now_ts):
                final_r = max(old_r, new_r)
            else:
                final_r = 0
            _set_refill_stamp(refill_key, final_r)
        return merged, blocked

    if disk_advanced:
        disk_ref_i = clamp_refill_ts(cur_disk_ref_ts, now_ts)
        for val_key, rst_keys, refill_key, _ in field_specs:
            old_v = local_bkt.get(val_key)
            new_v = merged.get(val_key)
            old_rst = _extract_rst(local_bkt, rst_keys)
            new_rst = _extract_rst(merged, rst_keys)
            old_r = clamp_refill_ts(local_bkt.get(refill_key), now_ts)
            new_r = clamp_refill_ts(merged.get(refill_key), now_ts)
            old_f = _to_finite_float(old_v)
            new_f = _to_finite_float(new_v)
            if new_f is None:
                if old_f is not None:
                    _revert_field(val_key, rst_keys, refill_key, old_r)
                    blocked = True
                else:
                    _set_refill_stamp(refill_key, old_r)
                continue
            if not should_accept_quota_snapshot(old_rst, new_rst, 0.0, now_ts, now_ts):
                _revert_field(val_key, rst_keys, refill_key, old_r)
                blocked = True
                continue
            if old_f is not None and is_same_active_window(old_rst, new_rst, now_ts):
                if new_f > old_f + EPSILON:
                    allow_up = (
                        (source == SOURCE_LIVE_API and new_r > old_r and new_r >= disk_ref_i)
                        or (source == SOURCE_LS_FORCE and new_r > max(old_r, disk_ref_i))
                    )
                    if allow_up:
                        _set_refill_stamp(refill_key, new_r)
                    else:
                        _revert_field(val_key, rst_keys, refill_key, old_r)
                        blocked = True
                elif new_f < old_f - EPSILON and old_r > new_r:
                    _revert_field(val_key, rst_keys, refill_key, old_r)
                    blocked = True
                else:
                    _set_refill_stamp(refill_key, old_r)
            elif old_f is not None:
                _set_refill_stamp(refill_key, 0)
            else:
                _set_refill_stamp(
                    refill_key,
                    new_r if source in (SOURCE_LIVE_API, SOURCE_LS_FORCE) else 0,
                )
        return merged, blocked

    for val_key, rst_keys, refill_key, is_weekly in field_specs:
        old_v = local_bkt.get(val_key)
        new_v = merged.get(val_key)
        old_r = clamp_refill_ts(local_bkt.get(refill_key), now_ts)
        new_r = clamp_refill_ts(merged.get(refill_key), now_ts)
        old_f = _to_finite_float(old_v)
        if _to_finite_float(new_v) is None:
            if old_f is not None:
                _revert_field(val_key, rst_keys, refill_key, old_r)
                blocked = True
            else:
                _set_refill_stamp(refill_key, old_r)
            continue
        old_rst = _extract_rst(local_bkt, rst_keys)
        new_rst = _extract_rst(merged, rst_keys)
        accepted, eff_r = reconcile_metric(
            old_v,
            old_rst,
            new_v,
            new_rst,
            source=source,
            now_ts=now_ts,
            old_refill_ts=old_r,
            new_refill_ts=new_r,
            is_weekly=is_weekly,
            peer_legacy=peer_legacy,
            remote_source=remote_source,
        )
        if not accepted:
            _revert_field(val_key, rst_keys, refill_key, old_r)
            blocked = True
        else:
            _set_refill_stamp(refill_key, eff_r)

    return merged, blocked


def merge_account_quotas(
    cur_disk_acc: Any,
    new_acc: Any,
    *,
    source: str,
    now_ts: float,
    disk_advanced: bool = False,
    cur_disk_ref_ts: int = 0,
) -> bool:
    """账号级三桶合并 (gemini, claude, gemini4)，就地更新 new_acc 桶并返回是否有任意阻断。"""
    if not isinstance(cur_disk_acc, dict) or not isinstance(new_acc, dict):
        return False
    any_blocked = False
    for bkt_key, inc_5h in (("gemini", True), ("claude", True), ("gemini4", False)):
        cur_b = cur_disk_acc.get(bkt_key)
        new_b = new_acc.get(bkt_key)
        if isinstance(cur_b, dict) and isinstance(new_b, dict):
            merged_b, bkt_blocked = merge_quota_bucket(
                cur_b,
                new_b,
                source=source,
                now_ts=now_ts,
                include_5h=inc_5h,
                disk_advanced=disk_advanced,
                cur_disk_ref_ts=cur_disk_ref_ts,
            )
            new_acc[bkt_key] = merged_b
            if bkt_blocked:
                any_blocked = True
        elif isinstance(cur_b, dict) and (disk_advanced or source != SOURCE_LIVE_API):
            new_acc[bkt_key] = copy.deepcopy(cur_b)
            any_blocked = True
    return any_blocked


def clamp_refill_timestamps_recursive(
    obj: Any,
    now_ts: Optional[float] = None,
    depth: int = 0,
    max_depth: int = 32,
) -> Any:
    """递归钳制同步载荷中的 h5_refill_ts / weekly_refill_ts 至合法范围。"""
    if depth >= max_depth:
        return copy.deepcopy(obj)
    now_val = time.time() if now_ts is None else float(now_ts)
    if isinstance(obj, dict):
        out: Dict[str, Any] = {}
        for k, v in obj.items():
            if k in REFILL_TS_FIELDS:
                out[k] = clamp_refill_ts(v, now_val)
            else:
                out[k] = clamp_refill_timestamps_recursive(v, now_val, depth + 1, max_depth)
        return out
    if isinstance(obj, list):
        return [
            clamp_refill_timestamps_recursive(item, now_val, depth + 1, max_depth)
            for item in obj
        ]
    return copy.deepcopy(obj)
