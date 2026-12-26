#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hub/http_io.py - Unified HTTP request payload parsing and secure JSON/HTML response helpers.
Pure parameter injection with zero reverse imports from hub.server.
"""

from __future__ import annotations

import json
import urllib.parse
from typing import Any, Dict, List, Mapping, Optional

from hub.security import build_security_headers


DEFAULT_MAX_PAYLOAD_BYTES = 2 * 1024 * 1024
_FORBIDDEN_EXTRA_HEADERS = frozenset({"content-length", "transfer-encoding"})


def _get_header_values(headers: Any, name: str) -> List[str]:
    if headers is None:
        return []
    if hasattr(headers, "get_all"):
        vals = headers.get_all(name)
        if vals:
            return [str(v) for v in vals if v is not None]
    target = name.lower()
    if isinstance(headers, Mapping):
        found: List[str] = []
        for k, v in headers.items():
            if str(k).lower() == target and v is not None:
                found.append(str(v))
        return found
    if hasattr(headers, "get"):
        val = headers.get(name)
        if val is None:
            val = headers.get(target)
        if val is not None:
            return [str(val)]
    return []


def _parse_strict_content_length(headers: Any, content_length: Optional[int]) -> int:
    te_vals = [v.strip() for v in _get_header_values(headers, "Transfer-Encoding") if v.strip()]
    if te_vals:
        raise ValueError("unsupported_transfer_encoding")

    if content_length is not None:
        try:
            length = int(content_length)
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid_content_length") from exc
        if length < 0:
            raise ValueError("invalid_content_length")
        return length

    cl_vals = _get_header_values(headers, "Content-Length")
    if not cl_vals:
        return 0

    parsed_lengths: List[int] = []
    for raw_val in cl_vals:
        for part in str(raw_val).split(","):
            tok = part.strip()
            if not tok or not tok.isascii() or not tok.isdigit():
                raise ValueError("invalid_content_length")
            parsed_lengths.append(int(tok))

    if not parsed_lengths:
        raise ValueError("invalid_content_length")
    if len(set(parsed_lengths)) > 1:
        raise ValueError("conflicting_content_length")
    return parsed_lengths[0]


def parse_request_payload(
    headers: Any,
    rfile: Any,
    content_length: Optional[int] = None,
    *,
    max_bytes: int = DEFAULT_MAX_PAYLOAD_BYTES,
) -> Dict[str, Any]:
    """
    Safely read and parse JSON or application/x-www-form-urlencoded HTTP request bodies.
    Raises ValueError on Transfer-Encoding, invalid/conflicting Content-Length, or oversized payload.
    """
    length = _parse_strict_content_length(headers, content_length)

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
    safe_extra: Dict[str, str] = {}
    for k, v in (extra_headers or {}).items():
        ks = str(k)
        vs = str(v)
        if "\r" in ks or "\n" in ks or "\r" in vs or "\n" in vs:
            continue
        if ks.strip().lower() in _FORBIDDEN_EXTRA_HEADERS:
            continue
        safe_extra[ks] = vs
    safe_extra_lower = {k.strip().lower() for k in safe_extra}
    for k, v in sec_headers.items():
        if k.lower() not in safe_extra_lower:
            handler.send_header(k, v)
    for k, v in safe_extra.items():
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
