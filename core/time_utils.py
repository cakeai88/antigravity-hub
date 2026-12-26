#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/time_utils.py - Shared ISO8601/RFC3339 timestamp parser and finite float helpers.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Optional

_FRAC_SEC_RE = re.compile(r"\.(\d+)")
_TZ_NO_COLON_RE = re.compile(r"([+-]\d{2})(\d{2})$")


def safe_float(val: Any, default: float = 0.0) -> float:
    """Convert val to a finite float, rejecting bool, NaN, Inf, and overflow."""
    if val is None or isinstance(val, bool):
        return default
    try:
        num = float(val)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(num):
        return default
    return num


def parse_iso_ts(raw: Any) -> Optional[float]:
    """Parse Unix numeric timestamp or ISO8601/RFC3339 string into UTC epoch seconds."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        try:
            num = float(raw)
        except (TypeError, ValueError, OverflowError):
            return None
        return num if math.isfinite(num) else None

    orig = str(raw).strip()
    if not orig:
        return None

    s = orig
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    else:
        s = _TZ_NO_COLON_RE.sub(r"\1:\2", s)

    s = _FRAC_SEC_RE.sub(lambda m: "." + m.group(1)[:6].ljust(6, "0"), s)

    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        try:
            num = float(orig)
        except (TypeError, ValueError, OverflowError):
            return None
        return num if math.isfinite(num) else None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    try:
        ts = dt.timestamp()
    except (OSError, OverflowError):
        return None
    return ts if math.isfinite(ts) else None
