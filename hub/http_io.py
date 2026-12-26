#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hub/http_io.py - Unified HTTP request payload parsing and secure JSON/HTML response helpers.
Pure parameter injection with zero reverse imports from hub.server.
"""

from __future__ import annotations

import json
import urllib.parse
from typing import Any, Dict, Optional

from hub.security import build_security_headers


DEFAULT_MAX_PAYLOAD_BYTES = 2 * 1024 * 1024


def parse_request_payload(
    headers: Any,
    rfile: Any,
    content_length: Optional[int] = None,
    *,
    max_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
) -> Dict[str, Any]:
    """
    Safely read and parse JSON or application/x-www-form-urlencoded HTTP request bodies.
    Raises ValueError('payload_too_large') if content_length exceeds max_bytes.
    """
    if content_length is None:
        raw_len = headers.get("Content-Length", "0") if hasattr(headers, "get") else "0"
        try:
            length = int(raw_len or 0)
        except (TypeError, ValueError):
            length = 0
    else:
        length = int(content_length or 0)

    if length < 0:
        return {}
    if length > max_bytes:
        raise ValueError("payload_too_large")
    if length == 0 or rfile is None:
        return {}

    raw_bytes = rfile.read(length)
    if not raw_bytes:
        return {}
    raw_text = raw_bytes.decode("utf-8", errors="ignore")
    ctype = str(headers.get("Content-Type", "") if hasattr(headers, "get") else "").lower()

    if "application/json" in ctype or raw_text.lstrip().startswith(("{", "[")):
        try:
            parsed = json.loads(raw_text)
            if isinstance(parsed, dict):
                return parsed
            return {"_raw": parsed}
        except (json.JSONDecodeError, ValueError):
            if "application/json" in ctype:
                return {}

    if "application/x-www-form-urlencoded" in ctype or "=" in raw_text:
        qs = urllib.parse.parse_qs(raw_text, keep_blank_values=True)
        out: Dict[str, Any] = {}
        for k, vals in qs.items():
            if k.endswith("[]"):
                out[k] = list(vals)
            else:
                out[k] = vals[0] if len(vals) == 1 else list(vals)
        return out

    return {}


def _write_response(
    handler: Any,
    body_bytes: bytes,
    content_type: str,
    status: int = 200,
    extra_headers: Optional[Dict[str, str]] = None,
) -> None:
    handler.send_response(int(status))
    handler.send_header("Content-Type", content_type)
    handler.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
    handler.send_header("Pragma", "no-cache")
    sec_headers = build_security_headers()
    merged_extra = dict(extra_headers or {})
    merged_extra_lower = {k.lower() for k in merged_extra}
    for k, v in sec_headers.items():
        if k.lower() not in merged_extra_lower:
            handler.send_header(k, v)
    for k, v in merged_extra.items():
        handler.send_header(k, v)
    handler.send_header("Content-Length", str(len(body_bytes)))
    handler.end_headers()
    handler.wfile.write(body_bytes)


def send_json(
    handler: Any,
    payload: Any,
    status: int = 200,
    extra_headers: Optional[Dict[str, str]] = None,
) -> None:
    """Send a UTF-8 JSON response with Content-Length, no-store, and security headers."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    _write_response(
        handler,
        body,
        content_type="application/json; charset=utf-8",
        status=status,
        extra_headers=extra_headers,
    )


def send_html(
    handler: Any,
    html: str,
    status: int = 200,
    extra_headers: Optional[Dict[str, str]] = None,
) -> None:
    """Send a UTF-8 HTML response with Content-Length, no-store, and security headers."""
    body = str(html or "").encode("utf-8")
    _write_response(
        handler,
        body,
        content_type="text/html; charset=utf-8",
        status=status,
        extra_headers=extra_headers,
    )


def send_storage_corrupt_503(
    handler: Any,
    exc: BaseException,
    extra_headers: Optional[Dict[str, str]] = None,
) -> None:
    """Map StorageCorruptError to a structured HTTP 503 JSON response without overwriting ledgers."""
    send_json(
        handler,
        {
            "ok": False,
            "error": "storage_corrupt",
            "message": "Accounts ledger is corrupted and cannot be safely modified.",
            "detail": str(exc),
        },
        status=503,
        extra_headers=extra_headers,
    )
