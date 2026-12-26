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

_ALLOWED_PROXY_SCHEMES = frozenset({"http", "https", "socks4", "socks4a", "socks5", "socks5h"})


def build_ssl_context() -> ssl.SSLContext:
    """Build a verified SSLContext honoring SSL_CERT_FILE when present."""
    cafile = str(os.environ.get("SSL_CERT_FILE") or "").strip()
    if cafile and os.path.isfile(cafile):
        return ssl.create_default_context(cafile=cafile)
    return ssl.create_default_context()


def build_account_opener(proxy_url: str = "") -> urllib.request.OpenerDirector:
    """Build a urllib OpenerDirector that forces direct connection when proxy_url is empty."""
    ssl_ctx = build_ssl_context()
    https_handler = urllib.request.HTTPSHandler(context=ssl_ctx)
    cleaned = str(proxy_url or "").strip()
    if not cleaned:
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), https_handler)

    parsed = urllib.parse.urlsplit(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme in _ALLOWED_PROXY_SCHEMES and parsed.netloc:
        proxy_handler = urllib.request.ProxyHandler({"http": cleaned, "https": cleaned})
        return urllib.request.build_opener(proxy_handler, https_handler)

    logger.warning("Ignoring invalid proxy URL scheme or host: %r", cleaned)
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), https_handler)


def safe_decode_resp(resp: Any, max_bytes: int = 2 * 1024 * 1024) -> str:
    """Read at most max_bytes from resp and decode safely as UTF-8."""
    if resp is None:
        return ""
    limit = max(0, int(max_bytes))
    if isinstance(resp, bytes):
        return resp[:limit].decode("utf-8", errors="replace")
    if isinstance(resp, str):
        return resp[:limit]

    chunk = resp.read(limit + 1)
    if isinstance(chunk, str):
        return chunk[:limit]
    return bytes(chunk[:limit]).decode("utf-8", errors="replace")
