#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hub/security.py - HTML/URL escaping, atomic OAuthStateStore, security headers, and local request guard.
Pure functions/classes with parameter injection and zero reverse imports from hub.server.
"""

from __future__ import annotations

import collections.abc
import html as _html
import threading
import time
import urllib.parse
from typing import Any, Dict, Iterable, Iterator, Mapping, Optional, Tuple


DEFAULT_ALLOWED_LOCAL_HOSTS: Tuple[str, ...] = ("127.0.0.1", "localhost", "::1")
_LOOPBACK_CLIENT_IPS = frozenset({"127.0.0.1", "::1", "::ffff:127.0.0.1", "localhost"})


def escape_html(val: Any) -> str:
    """Escape raw untrusted text for safe HTML body interpolation."""
    if val is None:
        return ""
    return _html.escape(str(val), quote=True)


def escape_attr(val: Any) -> str:
    """Escape raw untrusted text for safe HTML attribute interpolation."""
    if val is None:
        return ""
    return _html.escape(str(val), quote=True)


def sanitize_https_url(url: Any) -> str:
    """
    Allow only https:// URLs (and loopback http://127.0.0.1 / localhost / [::1]).
    Rejects javascript:, data:, vbscript:, control characters, and malformed URLs.
    """
    raw = str(url or "").strip()
    if not raw:
        return ""
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in raw):
        return ""
    try:
        parsed = urllib.parse.urlsplit(raw)
    except ValueError:
        return ""
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if scheme == "https":
        if not parsed.netloc or not host:
            return ""
        return raw
    if scheme == "http" and host in DEFAULT_ALLOWED_LOCAL_HOSTS:
        return raw
    return ""


class OAuthStateStore(collections.abc.MutableMapping):
    """
    Thread-safe OAuth state store with TTL expiration, bounded capacity, and atomic
    pending -> processing claiming to prevent /oauth-callback concurrent replay.
    """

    def __init__(self, ttl_seconds: float = 600.0, max_entries: int = 128) -> None:
        self._lock = threading.RLock()
        self._data: Dict[str, Dict[str, Any]] = {}
        self.ttl_seconds = max(1.0, float(ttl_seconds))
        self.max_entries = max(1, int(max_entries))

    def _prune_unlocked(self, now: Optional[float] = None, ttl_override: Optional[float] = None) -> int:
        cur = time.time() if now is None else float(now)
        eff_ttl = self.ttl_seconds if ttl_override is None else max(1.0, float(ttl_override))
        expired = [
            key
            for key, info in list(self._data.items())
            if not isinstance(info, dict) or (cur - float(info.get("created_at") or 0.0)) > eff_ttl
        ]
        for key in expired:
            self._data.pop(key, None)

        evicted = len(expired)
        if len(self._data) > self.max_entries:
            ordered = sorted(
                self._data.items(),
                key=lambda kv: float(kv[1].get("created_at") or 0.0) if isinstance(kv[1], dict) else 0.0,
            )
            overflow = len(self._data) - self.max_entries
            for key, _ in ordered[:overflow]:
                self._data.pop(key, None)
                evicted += 1
        return evicted

    def prune(self, now: Optional[float] = None, ttl_override: Optional[float] = None) -> int:
        with self._lock:
            return self._prune_unlocked(now=now, ttl_override=ttl_override)

    def claim_for_processing(
        self,
        state_key: str,
        *,
        now: Optional[float] = None,
        ttl_seconds: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        """Atomically transition a valid pending state to processing under one lock."""
        if not state_key:
            return None
        with self._lock:
            now_ts = time.time() if now is None else float(now)
            self._prune_unlocked(now=now_ts, ttl_override=ttl_seconds)
            entry = self._data.get(state_key)
            eff_ttl = self.ttl_seconds if ttl_seconds is None else max(1.0, float(ttl_seconds))
            if not isinstance(entry, dict):
                return None
            if entry.get("status") != "pending":
                return None
            if (now_ts - float(entry.get("created_at") or 0.0)) > eff_ttl:
                self._data.pop(state_key, None)
                return None
            entry["status"] = "processing"
            return dict(entry)

    def __getitem__(self, key: str) -> Dict[str, Any]:
        with self._lock:
            return self._data[key]

    def __setitem__(self, key: str, value: Dict[str, Any]) -> None:
        with self._lock:
            self._prune_unlocked()
            self._data[key] = value
            if len(self._data) > self.max_entries:
                self._prune_unlocked()

    def __delitem__(self, key: str) -> None:
        with self._lock:
            del self._data[key]

    def __iter__(self) -> Iterator[str]:
        with self._lock:
            return iter(list(self._data.keys()))

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)

    def __contains__(self, key: object) -> bool:
        with self._lock:
            return key in self._data

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


def build_security_headers() -> Dict[str, str]:
    """Return baseline HTTP security headers for local Hub responses."""
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "SAMEORIGIN",
        "Referrer-Policy": "no-referrer",
    }


def _header_get(headers: Any, name: str) -> str:
    if headers is None:
        return ""
    if hasattr(headers, "get"):
        val = headers.get(name)
        if val is not None:
            return str(val).strip()
        val_low = headers.get(name.lower())
        if val_low is not None:
            return str(val_low).strip()
    if isinstance(headers, Mapping):
        target = name.lower()
        for k, v in headers.items():
            if str(k).lower() == target and v is not None:
                return str(v).strip()
    return ""


def is_safe_local_request(
    headers: Any,
    client_ip: str = "",
    *,
    expected_port: Optional[int] = None,
    require_same_origin: bool = False,
    allowed_hosts: Iterable[str] = DEFAULT_ALLOWED_LOCAL_HOSTS,
) -> bool:
    """
    Validate Host / Origin / Sec-Fetch-Site against DNS rebinding and cross-site CSRF,
    while allowing local 127.0.0.1 / ::1 CLI, Qt6, Swift, and test requests without Origin.
    """
    if client_ip:
        ip_norm = str(client_ip).strip().lower()
        if ip_norm not in _LOOPBACK_CLIENT_IPS:
            return False

    allowed = {str(h).lower() for h in allowed_hosts}
    host_header = _header_get(headers, "Host")
    if not host_header or any(ch in host_header for ch in (" ", "\t", "/", "@", "?", "#")):
        return False
    try:
        parsed_host = urllib.parse.urlsplit(f"//{host_header}")
        host_name = (parsed_host.hostname or "").lower()
        host_port = parsed_host.port
    except ValueError:
        return False
    if (
        parsed_host.username is not None
        or parsed_host.password is not None
        or parsed_host.path
        or parsed_host.query
        or parsed_host.fragment
    ):
        return False
    if host_name not in allowed:
        return False
    if expected_port is not None:
        effective_host_port = host_port if host_port is not None else 80
        if effective_host_port != int(expected_port):
            return False

    if require_same_origin:
        sec_fetch_site = _header_get(headers, "Sec-Fetch-Site").lower()
        if sec_fetch_site and sec_fetch_site not in ("same-origin", "none"):
            return False

        origin_header = _header_get(headers, "Origin")
        if origin_header:
            if origin_header.lower() == "null":
                return False
            try:
                parsed_origin = urllib.parse.urlsplit(origin_header)
                origin_scheme = (parsed_origin.scheme or "").lower()
                origin_host = (parsed_origin.hostname or "").lower()
                origin_port = parsed_origin.port
            except ValueError:
                return False
            if (
                parsed_origin.username is not None
                or parsed_origin.password is not None
                or parsed_origin.path not in ("", "/")
                or parsed_origin.query
                or parsed_origin.fragment
            ):
                return False
            if origin_scheme != "http" or origin_host not in allowed:
                return False
            if expected_port is not None:
                effective_origin_port = origin_port if origin_port is not None else 80
                if effective_origin_port != int(expected_port):
                    return False

    return True
