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

_FRAC_SEC_RE = re.compile(r"(\.\d{6})\d+")
_TZ_NO_COLON_RE = re.compile(r"([+-]\d{2})(\d{2})$")


def safe_float(val: Any, default: float = 0.0) -> float:
    """Convert val to a finite float, rejecting bool, NaN, and Inf."""
    if val is None or isinstance(val, bool):
        return default
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return num


def parse_iso_ts(raw: Any) -> Optional[float]:
    """Parse Unix numeric timestamp or ISO8601/RFC3339 string into UTC epoch seconds."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        num = float(raw)
        return num if math.isfinite(num) else None

    s = str(raw).strip()
    if not s:
        return None

    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    else:
        s = _TZ_NO_COLON_RE.sub(r"\1:\2", s)

    s = _FRAC_SEC_RE.sub(r"\1", s)

    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    ts = dt.timestamp()
    return ts if math.isfinite(ts) else None
