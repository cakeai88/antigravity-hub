#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/http_utils.py - Shared TLS context, proxy-safe urllib opener, and bounded response decoder.
"""

from __future__ import annotations

import logging
import os
import ssl
import urllib.parse
import urllib.request
from typing import Any

logger = logging.getLogger("AntigravityHub.http_utils")

_ALLOWED_PROXY_SCHEMES = frozenset({"http", "https"})


def _redact_proxy_url(raw_url: str) -> str:
    """Return proxy URL with any userinfo credentials redacted for safe logging."""
    try:
        parsed = urllib.parse.urlsplit(raw_url)
        host = parsed.hostname or ""
        try:
            port_val = parsed.port
        except ValueError:
            port_val = None
        port_part = f":{port_val}" if port_val is not None else ""
        if parsed.username is not None or parsed.password is not None or "@" in (parsed.netloc or ""):
            netloc = f"***@{host}{port_part}"
        else:
            netloc = parsed.netloc
        return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))
    except ValueError:
        return "<invalid-proxy-url>"


def build_ssl_context() -> ssl.SSLContext:
    """Build a verified SSLContext honoring SSL_CERT_FILE when present."""
    cafile = str(os.environ.get("SSL_CERT_FILE") or "").strip()
    if cafile and os.path.isfile(cafile):
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


def build_account_opener(proxy_url: str = "") -> urllib.request.OpenerDirector:
    """Build a urllib OpenerDirector; empty proxy forces direct, invalid non-empty proxy raises ValueError."""
    ssl_ctx = build_ssl_context()
    https_handler = urllib.request.HTTPSHandler(context=ssl_ctx)
    cleaned = str(proxy_url or "").strip()
    if not cleaned:
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), https_handler)

    try:
        parsed = urllib.parse.urlsplit(cleaned)
        _ = parsed.port
    except ValueError as exc:
        redacted = _redact_proxy_url(cleaned)
        logger.warning("Rejecting malformed proxy URL: %s", redacted)
        raise ValueError(f"Invalid proxy URL: {redacted}") from exc

    scheme = (parsed.scheme or "").lower()
    if scheme in _ALLOWED_PROXY_SCHEMES and parsed.hostname:
        proxy_handler = urllib.request.ProxyHandler({"http": cleaned, "https": cleaned})
        return urllib.request.build_opener(proxy_handler, https_handler)

    redacted = _redact_proxy_url(cleaned)
    logger.warning("Rejecting unsupported or invalid proxy URL: %s", redacted)
    raise ValueError(f"Invalid proxy URL: {redacted}")


def safe_decode_resp(resp: Any, max_bytes: int = 2 * 1024 * 1024) -> str:
    """Read at most max_bytes from resp and decode safely as UTF-8."""
    if resp is None:
        return ""
    try:
        limit = int(max_bytes)
    except (TypeError, ValueError):
        return ""
    if limit <= 0:
        return ""
    if isinstance(resp, bytes):
        return resp[:limit].decode("utf-8", errors="replace")
    if isinstance(resp, str):
        return resp[:limit]

    chunk = resp.read(limit + 1)
    if chunk is None:
        return ""
    if isinstance(chunk, str):
        return chunk[:limit]
    return bytes(chunk[:limit]).decode("utf-8", errors="replace")
