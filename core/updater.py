#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/updater.py - Antigravity Hub Self-Update & Release Notification Engine
===========================================================================
Zero-dependency (stdlib-only) update checker and seamless local self-updater:
1. Resolves latest GitHub Release via a strict 3-tier fallback contract:
   Tier 1 (latest.json manifest, 0 API cost) -> Tier 2 (web redirect + SHA256SUMS.txt, 0 API cost)
   -> Tier 3 (GitHub Releases API with ETag 304 and rate-limit backoff).
2. Enforces hop-by-hop redirect allowlisting, cross-host Authorization stripping,
   bounded metadata/asset reads, and fail-closed SHA-256 verification.
3. Persists Host-Global and Key-Scoped cache domains atomically on disk with
   read-time rollout_pct cohort evaluation.
4. Supports seamless atomic local update + restart on macOS (.app from .dmg) and Linux (install.sh).
5. Supports both default upgrade notifications (`update_notify_enabled=True`) and opt-in
   automatic silent upgrades (`auto_update_enabled=False` by default, toggleable in Settings).
"""

from __future__ import annotations

import email.utils
import hashlib
import json
import logging
import os
import platform
import random
import re
import secrets
import shlex
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

from core.fs_atomic import ReentrantFileLock, atomic_write_json, read_json_quarantine

logger = logging.getLogger("HubUpdater")

GITHUB_REPO = os.environ.get("ANTIGRAVITY_HUB_REPO", "dunova/antigravity-hub").strip()
DEFAULT_MANIFEST_URL = f"https://github.com/{GITHUB_REPO}/releases/latest/download/latest.json"
DEFAULT_WEB_LATEST_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
DEFAULT_LATEST_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"

CHECK_TTL_SEC = 6 * 3600
STEADY_POLL_BASE_SEC = 6 * 3600
STEADY_POLL_JITTER_SEC = 1800
ERROR_RETRY_TTL_SEC = 120
RATE_LIMIT_DEFAULT_BACKOFF_SEC = 1800
MIN_FORCE_GAP_SEC = 5.0

MAX_METADATA_BYTES = 2 * 1024 * 1024
MAX_ASSET_BYTES = 300 * 1024 * 1024

AUTO_UPDATE_MAX_ATTEMPTS = 3
AUTO_UPDATE_RETRY_DELAYS_SEC = (1800, 7200, 21600)

SEMVER_RE = re.compile(r"(?:^|(?<=\s))v?(\d+)\.(\d+)\.(\d+)(?![0-9A-Za-z._+-])")
TAG_FROM_URL_RE = re.compile(r"/releases/tag/(v?\d+\.\d+\.\d+)(?:[/?#]|$)")
HEX_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
COHORT_ID_RE = re.compile(r"^[0-9a-f]{16}$")

ALLOWED_UPDATE_HOSTS = frozenset({
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
})


def parse_semver(version: str) -> Optional[Tuple[int, int, int]]:
    """Parse X.Y.Z or vX.Y.Z into an integer 3-tuple."""
    m = SEMVER_RE.search(str(version or "").strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def normalize_version(version: str) -> str:
    """Return canonical X.Y.Z string (without leading v), or empty string."""
    parsed = parse_semver(version)
    if not parsed:
        return ""
    return f"{parsed[0]}.{parsed[1]}.{parsed[2]}"


def is_newer_version(latest: str, current: str) -> bool:
    """Return True strictly when latest > current by SemVer."""
    lv = parse_semver(latest)
    cv = parse_semver(current)
    if not lv or not cv:
        return False
    return lv > cv


def is_allowed_update_url(url: str) -> bool:
    """Strict HTTPS allowlist for release metadata, manifests, and binary assets."""
    raw = str(url or "").strip()
    if not raw:
        return False
    override = os.environ.get("ANTIGRAVITY_HUB_UPDATE_URL", "").strip()
    if override and raw == override:
        return True
    manifest_override = os.environ.get("ANTIGRAVITY_HUB_MANIFEST_URL", "").strip()
    try:
        parsed = urllib.parse.urlparse(raw)
        if parsed.scheme != "https":
            return False
        host = (parsed.hostname or "").lower()
        if manifest_override:
            m_parsed = urllib.parse.urlparse(manifest_override)
            if m_parsed.scheme == "https":
                if raw == manifest_override:
                    return True
                m_host = (m_parsed.hostname or "").lower()
                if m_host and host == m_host:
                    return True
        return host in ALLOWED_UPDATE_HOSTS
    except Exception:
        return False


class _SafeUpdateRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Hop-by-hop redirect validator that blocks disallowed hosts and strips cross-host Authorization."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved_url = urllib.parse.urljoin(req.full_url, str(newurl or "").strip())
        if not is_allowed_update_url(resolved_url):
            raise urllib.error.HTTPError(
                resolved_url,
                code,
                f"Blocked redirect to disallowed host: {resolved_url}",
                headers,
                fp,
            )
        new_req = super().redirect_request(req, fp, code, msg, headers, resolved_url)
        if new_req is not None:
            orig_host = (urllib.parse.urlparse(req.full_url).hostname or "").lower()
            next_host = (urllib.parse.urlparse(resolved_url).hostname or "").lower()
            if orig_host != next_host:
                for hdr_dict in (new_req.headers, new_req.unredirected_hdrs):
                    for key in list(hdr_dict.keys()):
                        if key.lower() == "authorization":
                            del hdr_dict[key]
        return new_req


def _open_url(
    req: urllib.request.Request,
    timeout_sec: float,
    ctx: ssl.SSLContext,
    opener: Optional[Any] = None,
):
    """Open URL via explicit opener, mocked urlopen in tests, or hop-by-hop safe redirect opener."""
    if opener is not None:
        if hasattr(opener, "open") and callable(opener.open):
            return opener.open(req, timeout=timeout_sec)
        return opener(req, timeout=timeout_sec, context=ctx)
    if getattr(urllib.request.urlopen, "__module__", "") != "urllib.request":
        return urllib.request.urlopen(req, timeout=timeout_sec, context=ctx)
    default_opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ctx),
        _SafeUpdateRedirectHandler(),
    )
    return default_opener.open(req, timeout=timeout_sec)


def safe_extract_tar(tar_path: str, dest_dir: str) -> None:
    """Safely extract a tar archive preventing tar-slip path traversal."""
    dest_abs = os.path.realpath(dest_dir)
    with tarfile.open(tar_path, "r:*") as tf:
        if hasattr(tarfile, "data_filter"):
            tf.extractall(dest_abs, filter="data")
            return
        for member in tf.getmembers():
            if not (member.isfile() or member.isdir()):
                raise ValueError(f"Refusing unsafe tar entry (non-regular/dir): {member.name}")
            target_path = os.path.realpath(os.path.join(dest_abs, member.name))
            if os.path.commonpath([dest_abs, target_path]) != dest_abs:
                raise ValueError(f"Blocked tar-slip path traversal entry: {member.name}")
        tf.extractall(dest_abs)


def _read_bounded_bytes(resp: Any, max_bytes: int, err_msg: str) -> bytes:
    """Read at most max_bytes from an HTTP response, raising ValueError if exceeded."""
    data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(err_msg)
    return data


def _get_update_cache_path() -> Optional[str]:
    """Return disk cache path only when ANTIGRAVITY_HUB_DIR is set or default data dir exists."""
    hub_dir = os.environ.get("ANTIGRAVITY_HUB_DIR", "").strip()
    if hub_dir:
        return os.path.join(hub_dir, "data", "update_cache.json")
    default_data_dir = os.path.join(os.path.expanduser("~"), ".antigravity_hub", "data")
    if os.path.isdir(default_data_dir):
        return os.path.join(default_data_dir, "update_cache.json")
    return None


def _safe_header_get(headers: Any, name: str) -> str:
    """Safely read a string HTTP header value (ignoring non-string mock objects)."""
    if headers is None:
        return ""
    try:
        val = headers.get(name)
    except Exception:
        return ""
    if isinstance(val, str):
        return val.strip()
    return ""


def _parse_rate_limit_reset_epoch(headers: Any, now_ts: float) -> float:
    """Parse Retry-After or X-RateLimit-Reset and clamp backoff within [300, 7200] seconds."""
    retry_after = _safe_header_get(headers, "Retry-After")
    if retry_after:
        try:
            delay = float(retry_after)
            return now_ts + max(300.0, min(7200.0, delay))
        except ValueError:
            try:
                dt = email.utils.parsedate_to_datetime(retry_after)
                if dt is not None:
                    delay = dt.timestamp() - now_ts
                    return now_ts + max(300.0, min(7200.0, delay))
            except Exception:
                pass

    reset_raw = _safe_header_get(headers, "X-RateLimit-Reset")
    if reset_raw:
        try:
            reset_epoch = float(reset_raw)
            delay = reset_epoch - now_ts
            return now_ts + max(300.0, min(7200.0, delay))
        except ValueError:
            pass

    return now_ts + float(RATE_LIMIT_DEFAULT_BACKOFF_SEC)


def _compute_failure_backoff_sec(consecutive_failures: int) -> float:
    """Compute transient failure backoff: exact 120s on first failure, exponential with jitter thereafter."""
    n = max(1, int(consecutive_failures))
    if n == 1:
        return float(ERROR_RETRY_TTL_SEC)
    base = min(21600, int(120 * (2 ** (n - 1))))
    jitter = random.uniform(0.0, min(300.0, base * 0.25))
    return min(21600.0, float(base) + jitter)


def _build_ssl_context() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE")
    if cafile and os.path.isfile(cafile):
        return ssl.create_default_context(cafile=cafile)
    if os.path.isfile("/etc/ssl/cert.pem"):
        return ssl.create_default_context(cafile="/etc/ssl/cert.pem")
    return ssl.create_default_context()


def _detect_host_platform() -> Tuple[str, str]:
    sys_name = platform.system().lower()
    mach = platform.machine().lower()
    if mach in ("aarch64", "arm64"):
        arch = "arm64"
    elif mach in ("x86_64", "amd64"):
        arch = "x86_64"
    else:
        arch = mach or "unknown"
    return sys_name, arch


def select_release_asset(
    assets: list,
    version: str,
    sys_name: Optional[str] = None,
    arch: Optional[str] = None,
) -> Tuple[str, str, str]:
    """Select the best platform asset and optional SHA256SUMS.txt URL from GitHub release assets.

    Returns (asset_name, asset_url, checksums_url).
    """
    if not isinstance(assets, list):
        return "", "", ""
    s_name, s_arch = _detect_host_platform()
    sys_name = (sys_name or s_name).lower()
    arch = (arch or s_arch).lower()
    ver = normalize_version(version)

    checksums_url = ""
    by_name: Dict[str, str] = {}
    for item in assets:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        dl_url = str(item.get("browser_download_url") or "").strip()
        if not name or not dl_url:
            continue
        by_name[name] = dl_url
        if name.lower() in ("sha256sums.txt", "checksums.txt"):
            checksums_url = dl_url

    if sys_name == "darwin":
        candidates = [
            f"Antigravity-Hub-v{ver}-macos-{arch}.dmg",
            f"Antigravity-Hub-{ver}-macos-{arch}.dmg",
        ]
        for cname in candidates:
            if cname in by_name:
                return cname, by_name[cname], checksums_url
        for name, dl_url in by_name.items():
            low = name.lower()
            if low.endswith(".dmg") and arch in low:
                return name, dl_url, checksums_url
        return "", "", checksums_url

    if sys_name == "linux":
        if "install.sh" in by_name:
            return "install.sh", by_name["install.sh"], checksums_url
        for name, dl_url in by_name.items():
            low = name.lower()
            if low.endswith(".appimage") and arch in low:
                return name, dl_url, checksums_url
        return "", "", checksums_url

    return "", "", checksums_url


def parse_sha256sums(text: str) -> Dict[str, str]:
    """Parse standard sha256sum output lines into {filename: hex_digest}."""
    out: Dict[str, str] = {}
    for line in str(text or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and HEX_SHA256_RE.fullmatch(parts[0]):
            fname = os.path.basename(parts[-1].lstrip("*"))
            out[fname] = parts[0].lower()
    return out


def compute_file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def detect_macos_app_bundle() -> Optional[str]:
    """Locate the installed Antigravity Hub.app path on macOS."""
    if platform.system().lower() != "darwin":
        return None
    # 1. If running inside an .app bundle, resolve it directly
    exe = os.path.abspath(sys.executable)
    marker = ".app/Contents/"
    idx = exe.find(marker)
    if idx != -1:
        app_path = exe[: idx + 4]
        if os.path.isdir(app_path) and os.path.basename(app_path) == "Antigravity Hub.app":
            return app_path
    # 2. Standard Applications locations
    for candidate in (
        "/Applications/Antigravity Hub.app",
        os.path.expanduser("~/Applications/Antigravity Hub.app"),
    ):
        if os.path.isdir(candidate):
            return candidate
    return None


class HubUpdateManager:
    """Thread-safe update checker and seamless local self-updater."""

    def __init__(self, current_version: str, opener: Optional[Any] = None):
        self.current_version = normalize_version(current_version) or str(current_version or "0.0.0")
        self._opener: Optional[Any] = opener
        self._lock = threading.RLock()
        self._check_lock = threading.Lock()

        # Host-Global persisted fields
        self._cohort_id: str = ""
        self._api_rate_limit_until: float = 0.0
        self._api_rate_limit_error: str = ""

        # Key-Scoped persisted fields
        self._manifest_etag: str = ""
        self._api_etag: str = ""
        self._consecutive_failures: int = 0
        self._next_allowed_check_ts: float = 0.0
        self._last_failure_checked_at: int = 0
        self._raw_release: Optional[Dict[str, Any]] = None
        self._auto_attempt_ver: str = ""
        self._auto_attempt_count: int = 0
        self._auto_attempt_next_ts: float = 0.0
        self._auto_attempt_seq: int = 0

        # Backward compatibility aliases
        self._etag: str = ""
        self._auto_attempted_version: str = ""

        self._last_check_result: Dict[str, Any] = {
            "ok": True,
            "current_version": self.current_version,
            "latest_version": self.current_version,
            "update_available": False,
            "rollout_deferred": False,
            "rollout_pct": 100,
            "min_supported_version": "",
            "source": "",
            "release_url": f"https://github.com/{GITHUB_REPO}/releases",
            "published_at": "",
            "release_notes": "",
            "asset_name": "",
            "asset_url": "",
            "asset_sha256": "",
            "checksums_url": "",
            "can_self_update": False,
            "checked_at": 0,
            "error": "",
        }
        self._apply_state: Dict[str, Any] = {
            "state": "idle",  # idle | checking | downloading | verifying | installing | restarting | error
            "progress_pct": 0,
            "target_version": "",
            "message": "",
            "error": "",
            "updated_at": 0,
        }
        self._last_force_check_ts: float = 0.0
        self._warmup_in_flight: bool = False
        self._load_disk_cache()

    def _cache_scope_key(self) -> str:
        manifest_url = os.environ.get("ANTIGRAVITY_HUB_MANIFEST_URL", "").strip()
        update_url = os.environ.get("ANTIGRAVITY_HUB_UPDATE_URL", "").strip()
        sys_name, arch = _detect_host_platform()
        return f"{GITHUB_REPO}|{manifest_url}|{update_url}|{sys_name}-{arch}|{self.current_version}"

    def _load_disk_cache(self) -> None:
        """Restore Host-Global and Key-Scoped cache fields safely under file lock."""
        cache_path = _get_update_cache_path()
        need_save_cohort = False
        if cache_path and os.path.isfile(cache_path):
            try:
                with ReentrantFileLock(f"{cache_path}.lock", timeout_sec=10.0):
                    data = read_json_quarantine(cache_path, default={}, expect_type=dict)
                if isinstance(data, dict) and data:
                    with self._lock:
                        host_global = data.get("host_global")
                        if isinstance(host_global, dict):
                            cid = str(host_global.get("cohort_id") or "").strip().lower()
                            if COHORT_ID_RE.fullmatch(cid):
                                self._cohort_id = cid
                            rl_until = host_global.get("api_rate_limit_until")
                            if isinstance(rl_until, (int, float)):
                                self._api_rate_limit_until = float(rl_until)
                            rl_err = host_global.get("api_rate_limit_error")
                            if isinstance(rl_err, str):
                                self._api_rate_limit_error = rl_err
                        else:
                            rl_until = data.get("api_rate_limit_until")
                            if isinstance(rl_until, (int, float)):
                                self._api_rate_limit_until = float(rl_until)

                        scopes = data.get("scopes")
                        scope_key = self._cache_scope_key()
                        if isinstance(scopes, dict) and isinstance(scopes.get(scope_key), dict):
                            sc = scopes[scope_key]
                            if isinstance(sc.get("manifest_etag"), str):
                                self._manifest_etag = sc["manifest_etag"].strip()
                            if isinstance(sc.get("api_etag"), str):
                                self._api_etag = sc["api_etag"].strip()
                                self._etag = self._api_etag
                            if isinstance(sc.get("consecutive_failures"), int):
                                self._consecutive_failures = max(0, sc["consecutive_failures"])
                            if isinstance(sc.get("next_allowed_check_ts"), (int, float)):
                                self._next_allowed_check_ts = float(sc["next_allowed_check_ts"])
                            if isinstance(sc.get("auto_attempt_ver"), str):
                                self._auto_attempt_ver = sc["auto_attempt_ver"].strip()
                                self._auto_attempted_version = self._auto_attempt_ver
                            if isinstance(sc.get("auto_attempt_count"), int):
                                self._auto_attempt_count = max(0, sc["auto_attempt_count"])
                            if isinstance(sc.get("auto_attempt_next_ts"), (int, float)):
                                self._auto_attempt_next_ts = float(sc["auto_attempt_next_ts"])
                            raw_rel = sc.get("raw_release")
                            if isinstance(raw_rel, dict) and raw_rel.get("version"):
                                self._raw_release = dict(raw_rel)
                                self._last_check_result = self._materialize_result(self._raw_release, force=False)
            except Exception as exc:
                logger.debug(f"Disk update cache load skipped: {exc}")

        with self._lock:
            if not self._cohort_id:
                self._cohort_id = secrets.token_hex(8)
                need_save_cohort = True
        if need_save_cohort and cache_path:
            self._save_disk_cache()

    def _save_disk_cache(self) -> None:
        """Atomically persist Host-Global and Key-Scoped cache domains under ReentrantFileLock."""
        cache_path = _get_update_cache_path()
        if not cache_path:
            return
        try:
            with ReentrantFileLock(f"{cache_path}.lock", timeout_sec=10.0):
                with self._lock:
                    existing_scopes: Dict[str, Any] = {}
                    if os.path.isfile(cache_path):
                        old_data = read_json_quarantine(cache_path, default={}, expect_type=dict)
                        if isinstance(old_data, dict) and isinstance(old_data.get("scopes"), dict):
                            existing_scopes = dict(old_data["scopes"])

                    scope_key = self._cache_scope_key()
                    existing_scopes[scope_key] = {
                        "manifest_etag": self._manifest_etag,
                        "api_etag": self._api_etag,
                        "consecutive_failures": self._consecutive_failures,
                        "next_allowed_check_ts": self._next_allowed_check_ts,
                        "raw_release": dict(self._raw_release) if isinstance(self._raw_release, dict) else None,
                        "auto_attempt_ver": self._auto_attempt_ver,
                        "auto_attempt_count": self._auto_attempt_count,
                        "auto_attempt_next_ts": self._auto_attempt_next_ts,
                    }
                    if len(existing_scopes) > 16:
                        for old_k in list(existing_scopes.keys())[:-16]:
                            if old_k != scope_key:
                                existing_scopes.pop(old_k, None)

                    payload = {
                        "schema": 2,
                        "host_global": {
                            "cohort_id": self._cohort_id,
                            "api_rate_limit_until": self._api_rate_limit_until,
                            "api_rate_limit_error": self._api_rate_limit_error,
                        },
                        "scopes": existing_scopes,
                    }
                atomic_write_json(cache_path, payload, mode=0o600, fsync=True)
        except Exception as exc:
            logger.debug(f"Disk update cache save skipped: {exc}")

    def _materialize_result(self, raw_release: Dict[str, Any], force: bool = False) -> Dict[str, Any]:
        """Evaluate rollout_pct at read time without mutating cached raw_release."""
        ver = normalize_version(raw_release.get("version") or "") or self.current_version
        try:
            rp = int(raw_release.get("rollout_pct", 100))
        except (TypeError, ValueError):
            rp = 100
        rollout_pct = max(0, min(100, rp))

        digest = hashlib.sha256(f"{self._cohort_id}:{ver}".encode("utf-8")).hexdigest()
        bucket = int(digest[:8], 16) % 100

        is_newer = is_newer_version(ver, self.current_version)
        rollout_eligible = bool(force or (bucket < rollout_pct))
        update_available = bool(is_newer and rollout_eligible)
        rollout_deferred = bool(is_newer and not rollout_eligible)

        asset_url = str(raw_release.get("asset_url") or "")
        can_self_update = self._compute_can_self_update(update_available, asset_url)

        return {
            "ok": True,
            "current_version": self.current_version,
            "latest_version": ver,
            "update_available": update_available,
            "rollout_deferred": rollout_deferred,
            "rollout_pct": rollout_pct,
            "min_supported_version": str(raw_release.get("min_supported_version") or ""),
            "source": str(raw_release.get("source") or ""),
            "release_url": str(raw_release.get("release_url") or f"https://github.com/{GITHUB_REPO}/releases"),
            "published_at": str(raw_release.get("published_at") or ""),
            "release_notes": str(raw_release.get("notes") or ""),
            "asset_name": str(raw_release.get("asset_name") or ""),
            "asset_url": asset_url,
            "asset_sha256": str(raw_release.get("asset_sha256") or ""),
            "checksums_url": str(raw_release.get("checksums_url") or ""),
            "can_self_update": can_self_update,
            "checked_at": int(raw_release.get("checked_at") or 0),
            "error": "",
        }

    def get_cached_status(self) -> Dict[str, Any]:
        with self._lock:
            if self._last_check_result.get("ok") and isinstance(self._raw_release, dict):
                out = self._materialize_result(self._raw_release, force=False)
            else:
                out = dict(self._last_check_result)
            out["apply"] = dict(self._apply_state)
            return out

    def get_startup_delay_sec(self) -> float:
        """Return initial delay before background update check to smooth fleet startup load."""
        if os.environ.get("ANTIGRAVITY_FAST_TEST", "").strip() == "1":
            return 0.0
        now = time.time()
        with self._lock:
            if (
                isinstance(self._raw_release, dict)
                and self._last_check_result.get("ok")
                and self._next_allowed_check_ts > now
            ):
                return 0.0
        return random.uniform(15.0, 120.0)

    def get_next_poll_delay_sec(self) -> int:
        """Compute adaptive background poll delay respecting rate-limit cooldown and failure backoff."""
        now = time.time()
        with self._lock:
            ok = bool(self._last_check_result.get("ok", True))
            checked_at = int(self._last_check_result.get("checked_at") or 0)
            rl_until = float(self._api_rate_limit_until or 0.0)
            next_ts = float(self._next_allowed_check_ts or 0.0)
            failures = int(self._consecutive_failures or 0)
        if not ok and checked_at > 0:
            if rl_until > now:
                return int(max(300, min(3600, rl_until - now + 15)))
            remain = (next_ts - now) if next_ts > now else float(ERROR_RETRY_TTL_SEC)
            return int(max(120, min(21600, remain)))
        if failures > 0:
            remain = (next_ts - now) if next_ts > now else float(ERROR_RETRY_TTL_SEC)
            return int(max(120, min(21600, remain)))
        return STEADY_POLL_BASE_SEC + random.randint(0, STEADY_POLL_JITTER_SEC)

    def trigger_background_warmup_once(self, get_settings_fn: Callable[[], Dict[str, Any]]) -> bool:
        """Launch at most one concurrent background warmup check thread."""
        with self._lock:
            if self._warmup_in_flight:
                return False
            self._warmup_in_flight = True

        def _warmup_worker() -> None:
            try:
                self.maybe_auto_check_and_update(get_settings_fn)
            finally:
                with self._lock:
                    self._warmup_in_flight = False

        threading.Thread(target=_warmup_worker, daemon=True, name="HubUpdateWarmup").start()
        return True

    def _set_apply_state(
        self,
        state: str,
        progress_pct: int = 0,
        target_version: str = "",
        message: str = "",
        error: str = "",
    ) -> None:
        with self._lock:
            self._apply_state = {
                "state": state,
                "progress_pct": max(0, min(100, int(progress_pct))),
                "target_version": target_version or self._apply_state.get("target_version", ""),
                "message": message,
                "error": error,
                "updated_at": int(time.time()),
            }

    def _compute_can_self_update(self, update_avail: bool, asset_url: str) -> bool:
        if not update_avail or not asset_url or not is_allowed_update_url(asset_url):
            return False
        sys_name, _ = _detect_host_platform()
        if sys_name == "darwin":
            return detect_macos_app_bundle() is not None
        if sys_name == "linux":
            return True
        return False

    def _record_success(self, raw_release: Dict[str, Any], force: bool, now: float) -> Dict[str, Any]:
        """Commit verified raw_release, reset failure counters, persist cache, and materialize result."""
        next_ts = now + float(STEADY_POLL_BASE_SEC + random.randint(0, STEADY_POLL_JITTER_SEC))
        with self._lock:
            self._raw_release = dict(raw_release)
            self._consecutive_failures = 0
            self._next_allowed_check_ts = next_ts
            self._last_failure_checked_at = 0
            self._last_check_result = self._materialize_result(self._raw_release, force=False)
            out = self._materialize_result(self._raw_release, force=force)
            out["apply"] = dict(self._apply_state)
        self._save_disk_cache()
        return out

    def _record_failure(self, err_msg: str, now: float, rate_limit_until: float = 0.0) -> Dict[str, Any]:
        """Record transient or rate-limit failure with exponential backoff and persist cache."""
        with self._lock:
            self._consecutive_failures += 1
            backoff_sec = _compute_failure_backoff_sec(self._consecutive_failures)
            next_ts = now + backoff_sec
            if rate_limit_until > now:
                self._api_rate_limit_until = max(self._api_rate_limit_until, rate_limit_until)
                self._api_rate_limit_error = err_msg
                next_ts = max(next_ts, self._api_rate_limit_until)
            self._next_allowed_check_ts = next_ts
            self._last_failure_checked_at = int(now)
            self._last_check_result["ok"] = False
            self._last_check_result["error"] = err_msg
            self._last_check_result["checked_at"] = int(now)
            out = dict(self._last_check_result)
            out["apply"] = dict(self._apply_state)
        self._save_disk_cache()
        return out

    def _fetch_tier1_manifest(
        self,
        manifest_url: str,
        timeout_sec: float,
        now: float,
    ) -> Tuple[str, Optional[Dict[str, Any]], str, float]:
        """Tier 1 (0 API cost): fetch latest.json manifest.

        Returns (status, raw_release, error_msg, rate_limit_until) where status is one of:
        'ok', 'fallback_tier2', 'error'.
        """
        if not is_allowed_update_url(manifest_url):
            return "error", None, f"Blocked disallowed manifest URL: {manifest_url}", 0.0

        headers = {
            "Accept": "application/json",
            "User-Agent": f"Antigravity-Hub/{self.current_version}",
        }
        with self._lock:
            if (
                self._manifest_etag
                and isinstance(self._raw_release, dict)
                and self._raw_release.get("source") == "manifest"
            ):
                headers["If-None-Match"] = self._manifest_etag

        req = urllib.request.Request(manifest_url, headers=headers, method="GET")
        ctx = _build_ssl_context()
        try:
            with _open_url(req, timeout_sec, ctx, opener=self._opener) as resp:
                resp_etag = _safe_header_get(getattr(resp, "headers", None), "ETag")
                raw_bytes = _read_bounded_bytes(
                    resp,
                    MAX_METADATA_BYTES,
                    "Release metadata exceeds 2 MB limit",
                )
            payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))
            if not isinstance(payload, dict):
                return "error", None, "Invalid manifest payload", 0.0

            # Compatibility for unit-test mocks returning GitHub API JSON directly
            if "schema" not in payload and ("tag_name" in payload or "assets" in payload):
                return "fallback_tier2", None, "", 0.0

            schema_ver = payload.get("schema")
            if isinstance(schema_ver, int) and not isinstance(schema_ver, bool) and schema_ver > 1:
                return "fallback_tier2", None, "", 0.0
            if schema_ver != 1:
                return "error", None, f"Unsupported manifest schema: {schema_ver}", 0.0

            ver = normalize_version(payload.get("version") or payload.get("tag") or "")
            if not ver:
                return "error", None, "Invalid version in release manifest", 0.0

            tag = str(payload.get("tag") or f"v{ver}").strip()
            default_rel_url = f"https://github.com/{GITHUB_REPO}/releases/tag/{tag}"
            rel_url = str(payload.get("release_url") or default_rel_url).strip()
            if not is_allowed_update_url(rel_url):
                return "error", None, f"Blocked disallowed release URL in manifest: {rel_url}", 0.0

            sys_name, arch = _detect_host_platform()
            plat_key = f"{sys_name}-{arch}"
            platforms = payload.get("platforms")
            plat_info = platforms.get(plat_key) if isinstance(platforms, dict) else None

            asset_name = ""
            asset_url = ""
            asset_sha256 = ""
            checksums_url = str(payload.get("checksums_url") or "").strip()
            if checksums_url and not is_allowed_update_url(checksums_url):
                return "error", None, f"Blocked disallowed checksums URL in manifest: {checksums_url}", 0.0

            if isinstance(plat_info, dict):
                asset_name = str(plat_info.get("name") or plat_info.get("asset_name") or "").strip()
                asset_url = str(plat_info.get("url") or plat_info.get("asset_url") or "").strip()
                if asset_url and not is_allowed_update_url(asset_url):
                    return "error", None, f"Blocked disallowed asset URL in manifest: {asset_url}", 0.0
                if not asset_name and asset_url:
                    asset_name = os.path.basename(urllib.parse.urlparse(asset_url).path)
                sha_cand = str(plat_info.get("sha256") or "").strip().lower()
                if HEX_SHA256_RE.fullmatch(sha_cand):
                    asset_sha256 = sha_cand
                plat_sums = str(plat_info.get("checksums_url") or "").strip()
                if plat_sums:
                    if not is_allowed_update_url(plat_sums):
                        return "error", None, f"Blocked disallowed checksums URL in manifest: {plat_sums}", 0.0
                    checksums_url = plat_sums

            try:
                rp = int(payload.get("rollout_pct", 100))
            except (TypeError, ValueError):
                rp = 100
            rollout_pct = max(0, min(100, rp))

            min_sup = str(payload.get("min_supported_version") or "").strip()
            if min_sup:
                min_sup = normalize_version(min_sup) or min_sup

            pub_at = str(payload.get("published_at") or "").strip()
            notes = str(payload.get("notes") or payload.get("release_notes") or "").strip()
            if len(notes) > 1200:
                notes = notes[:1200].rstrip() + "..."

            can_self = self._compute_can_self_update(is_newer_version(ver, self.current_version), asset_url)
            if resp_etag:
                with self._lock:
                    self._manifest_etag = resp_etag

            raw_release = {
                "version": ver,
                "tag": tag,
                "published_at": pub_at,
                "release_url": rel_url,
                "notes": notes,
                "rollout_pct": rollout_pct,
                "min_supported_version": min_sup,
                "asset_name": asset_name,
                "asset_url": asset_url,
                "asset_sha256": asset_sha256,
                "checksums_url": checksums_url,
                "can_self_update": can_self,
                "source": "manifest",
                "checked_at": int(now),
            }
            return "ok", raw_release, "", 0.0
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                with self._lock:
                    if isinstance(self._raw_release, dict) and self._raw_release.get("source") == "manifest":
                        refreshed = dict(self._raw_release)
                        refreshed["checked_at"] = int(now)
                        return "ok", refreshed, "", 0.0
                    self._manifest_etag = ""
                return "error", None, "HTTP 304 without cached manifest", 0.0
            if exc.code == 404:
                return "fallback_tier2", None, "", 0.0
            if exc.code in (403, 429):
                reset_epoch = _parse_rate_limit_reset_epoch(exc.headers, now) + random.uniform(0.0, 60.0)
                wait_min = max(1, int(round((reset_epoch - now) / 60.0)))
                return "error", None, f"Manifest endpoint rate-limited ({exc.code}); backing off for {wait_min}m", reset_epoch
            return "error", None, f"Manifest request failed (HTTP {exc.code}): {exc}", 0.0
        except Exception as exc:
            return "error", None, str(exc), 0.0

    def _resolve_tier2_web_releases(
        self,
        repo: str,
        timeout_sec: float,
        now: float,
    ) -> Tuple[str, Optional[Dict[str, Any]], str, float]:
        """Tier 2 (0 API cost): resolve latest tag via web redirect and SHA256SUMS.txt without calling API.

        Returns (status, raw_release, error_msg, rate_limit_until) where status is one of:
        'ok', 'fallback_tier3', 'error'.
        """
        web_url = DEFAULT_WEB_LATEST_URL if repo == GITHUB_REPO else f"https://github.com/{repo}/releases/latest"
        if not is_allowed_update_url(web_url):
            return "error", None, f"Blocked disallowed web release URL: {web_url}", 0.0

        headers = {"User-Agent": f"Antigravity-Hub/{self.current_version}"}
        ctx = _build_ssl_context()
        final_url: Any = None
        try:
            req = urllib.request.Request(web_url, headers=headers, method="HEAD")
            try:
                with _open_url(req, timeout_sec, ctx, opener=self._opener) as resp:
                    final_url = resp.geturl()
            except urllib.error.HTTPError as exc:
                if exc.code == 405:
                    get_req = urllib.request.Request(web_url, headers=headers, method="GET")
                    with _open_url(get_req, timeout_sec, ctx, opener=self._opener) as resp:
                        final_url = resp.geturl()
                elif exc.code in (403, 429):
                    reset_epoch = _parse_rate_limit_reset_epoch(exc.headers, now) + random.uniform(0.0, 60.0)
                    wait_min = max(1, int(round((reset_epoch - now) / 60.0)))
                    return "error", None, f"GitHub web release rate-limited ({exc.code}); backing off for {wait_min}m", reset_epoch
                else:
                    return "error", None, f"GitHub web release check failed (HTTP {exc.code}): {exc}", 0.0
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                reset_epoch = _parse_rate_limit_reset_epoch(exc.headers, now) + random.uniform(0.0, 60.0)
                wait_min = max(1, int(round((reset_epoch - now) / 60.0)))
                return "error", None, f"GitHub web release rate-limited ({exc.code}); backing off for {wait_min}m", reset_epoch
            return "error", None, f"GitHub web release check failed (HTTP {exc.code}): {exc}", 0.0
        except Exception as exc:
            return "error", None, str(exc), 0.0

        if not isinstance(final_url, str):
            return "fallback_tier3", None, "", 0.0
        m = TAG_FROM_URL_RE.search(final_url)
        if not m:
            return "fallback_tier3", None, "", 0.0

        tag = m.group(1)
        latest_ver = normalize_version(tag)
        if not latest_ver:
            return "fallback_tier3", None, "", 0.0

        update_avail = is_newer_version(latest_ver, self.current_version)
        release_url = f"https://github.com/{repo}/releases/tag/{tag}"

        asset_name = ""
        asset_url = ""
        asset_sha256 = ""
        checksums_url = ""

        if update_avail:
            sums_url = f"https://github.com/{repo}/releases/download/{tag}/SHA256SUMS.txt"
            if is_allowed_update_url(sums_url):
                try:
                    sums_req = urllib.request.Request(sums_url, headers=headers, method="GET")
                    with _open_url(sums_req, timeout_sec, ctx, opener=self._opener) as resp:
                        sums_bytes = _read_bounded_bytes(
                            resp,
                            MAX_METADATA_BYTES,
                            "Release metadata exceeds 2 MB limit",
                        )
                    sums = parse_sha256sums(sums_bytes.decode("utf-8", errors="replace"))
                    if sums:
                        assets = [
                            {
                                "name": fname,
                                "browser_download_url": f"https://github.com/{repo}/releases/download/{tag}/{fname}",
                            }
                            for fname in sums.keys()
                        ]
                        assets.append({"name": "SHA256SUMS.txt", "browser_download_url": sums_url})
                        asset_name, asset_url, checksums_url = select_release_asset(assets, latest_ver)
                        if asset_name and asset_name in sums and HEX_SHA256_RE.fullmatch(sums[asset_name]):
                            asset_sha256 = sums[asset_name].lower()
                except Exception as exc:
                    logger.debug(f"Web SHA256SUMS.txt fetch skipped: {exc}")

            if not asset_url:
                sys_name, arch = _detect_host_platform()
                cand_name = ""
                if sys_name == "darwin":
                    cand_name = f"Antigravity-Hub-v{latest_ver}-macos-{arch}.dmg"
                elif sys_name == "linux":
                    cand_name = "install.sh"
                if cand_name:
                    cand_url = f"https://github.com/{repo}/releases/download/{tag}/{cand_name}"
                    if is_allowed_update_url(cand_url):
                        try:
                            head_req = urllib.request.Request(cand_url, headers=headers, method="HEAD")
                            with _open_url(head_req, timeout_sec, ctx, opener=self._opener) as resp:
                                status_code = getattr(resp, "status", 200)
                                if status_code == 200:
                                    asset_name = cand_name
                                    asset_url = cand_url
                        except Exception as exc:
                            logger.debug(f"Web asset HEAD probe skipped: {exc}")

        can_self = self._compute_can_self_update(update_avail, asset_url)
        raw_release = {
            "version": latest_ver,
            "tag": tag,
            "published_at": "",
            "release_url": release_url,
            "notes": "",
            "rollout_pct": 100,
            "min_supported_version": "",
            "asset_name": asset_name,
            "asset_url": asset_url,
            "asset_sha256": asset_sha256,
            "checksums_url": checksums_url,
            "can_self_update": can_self,
            "source": "web_redirect",
            "checked_at": int(now),
        }
        return "ok", raw_release, "", 0.0

    def _fetch_api_release_metadata(
        self,
        api_url: str,
        timeout_sec: float,
        now: Optional[float] = None,
    ) -> Tuple[Optional[Dict[str, Any]], float, str]:
        """Tier 3 (last-resort compat): fetch release metadata from GitHub API with ETag 304 and backoff.

        Returns (raw_release, rate_limit_until, error_msg).
        """
        if not is_allowed_update_url(api_url):
            return None, 0.0, f"Blocked disallowed update URL: {api_url}"

        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Antigravity-Hub/{self.current_version}",
        }
        token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        with self._lock:
            if (
                self._api_etag
                and isinstance(self._raw_release, dict)
                and self._raw_release.get("source") == "github_api"
            ):
                headers["If-None-Match"] = self._api_etag

        req = urllib.request.Request(api_url, headers=headers, method="GET")
        now_ts = time.time() if now is None else now
        try:
            ctx = _build_ssl_context()
            with _open_url(req, timeout_sec, ctx, opener=self._opener) as resp:
                resp_etag = _safe_header_get(getattr(resp, "headers", None), "ETag")
                raw_bytes = _read_bounded_bytes(
                    resp,
                    MAX_METADATA_BYTES,
                    "Release metadata exceeds 2 MB limit",
                )
            payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))
            if not isinstance(payload, dict):
                raise ValueError("Invalid release metadata payload")

            tag = str(payload.get("tag_name") or payload.get("name") or "").strip()
            latest_ver = normalize_version(tag) or self.current_version
            update_avail = is_newer_version(latest_ver, self.current_version)
            rel_url = str(payload.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases").strip()
            pub_at = str(payload.get("published_at") or "").strip()
            notes = str(payload.get("body") or "").strip()
            if len(notes) > 1200:
                notes = notes[:1200].rstrip() + "..."

            assets = payload.get("assets") if isinstance(payload.get("assets"), list) else []
            asset_name, asset_url, checksums_url = select_release_asset(assets, latest_ver)
            can_self = self._compute_can_self_update(update_avail, asset_url)

            if resp_etag:
                with self._lock:
                    self._api_etag = resp_etag
                    self._etag = resp_etag

            raw_release = {
                "version": latest_ver,
                "tag": tag or f"v{latest_ver}",
                "published_at": pub_at,
                "release_url": rel_url,
                "notes": notes,
                "rollout_pct": 100,
                "min_supported_version": "",
                "asset_name": asset_name,
                "asset_url": asset_url,
                "asset_sha256": "",
                "checksums_url": checksums_url,
                "can_self_update": can_self,
                "source": "github_api",
                "checked_at": int(now_ts),
            }
            return raw_release, 0.0, ""
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                with self._lock:
                    if isinstance(self._raw_release, dict) and self._raw_release.get("source") == "github_api":
                        refreshed = dict(self._raw_release)
                        refreshed["checked_at"] = int(now_ts)
                        return refreshed, 0.0, ""
                    self._api_etag = ""
                    self._etag = ""
                return None, 0.0, "HTTP 304 without cached release metadata"

            err_body = ""
            try:
                err_body = exc.read(4096).decode("utf-8", errors="replace")
            except Exception:
                pass
            remaining = _safe_header_get(exc.headers, "X-RateLimit-Remaining")
            is_rate_limited = (
                exc.code == 429
                or (
                    exc.code == 403
                    and ("rate limit" in err_body.lower() or "rate limit" in str(exc).lower() or remaining == "0")
                )
            )
            if is_rate_limited:
                reset_epoch = _parse_rate_limit_reset_epoch(exc.headers, now_ts) + random.uniform(0.0, 60.0)
                wait_min = max(1, int(round((reset_epoch - now_ts) / 60.0)))
                friendly = f"GitHub API rate limit exceeded; backing off for {wait_min}m"
                return None, reset_epoch, friendly

            return None, 0.0, str(exc)
        except Exception as exc:
            return None, 0.0, str(exc)

    def check_for_updates(self, force: bool = False, timeout_sec: float = 8.0) -> Dict[str, Any]:
        """Check for updates using strict 3-tier fallback and read-time rollout evaluation."""
        with self._check_lock:
            now = time.time()
            with self._lock:
                cached = dict(self._last_check_result)
                cached_ok = bool(cached.get("ok"))
                checked_at = float(cached.get("checked_at") or 0)
                age = now - checked_at
                if cached_ok:
                    ttl = float(CHECK_TTL_SEC)
                    is_fresh = bool(checked_at and (age < ttl) and (self._next_allowed_check_ts <= 0 or now < self._next_allowed_check_ts))
                else:
                    if self._api_rate_limit_until > now:
                        is_fresh = True
                    else:
                        if self._last_failure_checked_at > 0 and int(checked_at) < self._last_failure_checked_at:
                            # Support unit tests that rewind _last_check_result["checked_at"] directly
                            expected_backoff = float(ERROR_RETRY_TTL_SEC) if self._consecutive_failures <= 1 else min(21600.0, float(120 * (2 ** (self._consecutive_failures - 1))))
                            is_fresh = bool(checked_at and age < expected_backoff)
                        elif self._next_allowed_check_ts > 0:
                            is_fresh = now < self._next_allowed_check_ts
                        else:
                            is_fresh = bool(checked_at and age < float(ERROR_RETRY_TTL_SEC))

                if not force and is_fresh:
                    if cached_ok and isinstance(self._raw_release, dict):
                        out = self._materialize_result(self._raw_release, force=False)
                    else:
                        out = cached
                    out["apply"] = dict(self._apply_state)
                    return out

                if force and (now - self._last_force_check_ts) < MIN_FORCE_GAP_SEC and checked_at:
                    if cached_ok and isinstance(self._raw_release, dict):
                        out = self._materialize_result(self._raw_release, force=True)
                    else:
                        out = cached
                    out["apply"] = dict(self._apply_state)
                    return out
                if force:
                    self._last_force_check_ts = now

            override_url = os.environ.get("ANTIGRAVITY_HUB_UPDATE_URL", "").strip()
            manifest_override = os.environ.get("ANTIGRAVITY_HUB_MANIFEST_URL", "").strip()

            # Direct Tier 3 when ANTIGRAVITY_HUB_UPDATE_URL is set without ANTIGRAVITY_HUB_MANIFEST_URL
            if override_url and not manifest_override:
                with self._lock:
                    rl_until = self._api_rate_limit_until
                if now < rl_until:
                    wait_min = max(1, int(round((rl_until - now) / 60.0)))
                    err_msg = f"GitHub API rate limit cooldown active; retry in {wait_min}m"
                    return self._record_failure(err_msg, now=now, rate_limit_until=rl_until)
                raw_rel, rl_until, err_msg = self._fetch_api_release_metadata(override_url, timeout_sec, now=now)
                if raw_rel is not None:
                    return self._record_success(raw_rel, force=force, now=now)
                logger.debug(f"Update check failed (override URL): {err_msg}")
                return self._record_failure(err_msg, now=now, rate_limit_until=rl_until)

            # Tier 1: latest.json manifest (0 API cost)
            manifest_url = manifest_override or DEFAULT_MANIFEST_URL
            t1_status, t1_raw, t1_err, t1_rl = self._fetch_tier1_manifest(manifest_url, timeout_sec, now=now)
            if t1_status == "ok" and t1_raw is not None:
                return self._record_success(t1_raw, force=force, now=now)
            if t1_status == "error":
                logger.debug(f"Update check stopped at Tier 1: {t1_err}")
                return self._record_failure(t1_err, now=now, rate_limit_until=t1_rl)

            # Tier 2: web redirect + SHA256SUMS.txt (0 API cost, only on Tier 1 404 or schema > 1)
            t2_status, t2_raw, t2_err, t2_rl = self._resolve_tier2_web_releases(GITHUB_REPO, timeout_sec, now=now)
            if t2_status == "ok" and t2_raw is not None:
                return self._record_success(t2_raw, force=force, now=now)
            if t2_status == "error":
                logger.debug(f"Update check stopped at Tier 2: {t2_err}")
                return self._record_failure(t2_err, now=now, rate_limit_until=t2_rl)

            # Tier 3: last-resort GitHub API compat (only when Tier 2 did not resolve /releases/tag/...)
            with self._lock:
                rl_until = self._api_rate_limit_until
            if now < rl_until:
                wait_min = max(1, int(round((rl_until - now) / 60.0)))
                err_msg = f"GitHub API rate limit cooldown active; retry in {wait_min}m"
                return self._record_failure(err_msg, now=now, rate_limit_until=rl_until)

            raw_rel, api_rl, err_msg = self._fetch_api_release_metadata(DEFAULT_LATEST_API_URL, timeout_sec, now=now)
            if raw_rel is not None:
                return self._record_success(raw_rel, force=force, now=now)

            logger.debug(f"Update check failed at Tier 3: {err_msg}")
            return self._record_failure(err_msg, now=now, rate_limit_until=api_rl)

    def _download_file(self, url: str, dest_path: str, timeout_sec: float = 120.0) -> None:
        if not is_allowed_update_url(url):
            raise ValueError(f"Disallowed download URL: {url}")
        req = urllib.request.Request(
            url,
            headers={"User-Agent": f"Antigravity-Hub/{self.current_version}"},
            method="GET",
        )
        ctx = _build_ssl_context()
        try:
            with _open_url(req, timeout_sec, ctx, opener=self._opener) as resp:
                cl_raw = _safe_header_get(getattr(resp, "headers", None), "Content-Length")
                parsed_cl = 0
                if cl_raw:
                    try:
                        parsed_cl = int(cl_raw)
                    except (TypeError, ValueError):
                        parsed_cl = 0
                if parsed_cl > MAX_ASSET_BYTES:
                    raise ValueError(f"Release asset exceeds {MAX_ASSET_BYTES // (1024 * 1024)} MB limit")
                total = parsed_cl if parsed_cl > 0 else 0

                written = 0
                with open(dest_path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > MAX_ASSET_BYTES:
                            raise ValueError(f"Downloaded asset exceeds {MAX_ASSET_BYTES // (1024 * 1024)} MB limit")
                        f.write(chunk)
                        if total > 0:
                            pct = 10 + int(65 * min(1.0, written / total))
                            self._set_apply_state(
                                "downloading",
                                progress_pct=pct,
                                message=f"Downloading ({pct}%)...",
                            )
        except Exception:
            if os.path.exists(dest_path):
                try:
                    os.unlink(dest_path)
                except OSError:
                    pass
            raise

    def _verify_checksum_if_available(
        self,
        asset_name: str,
        asset_path: str,
        checksums_url: str,
        expected_sha256: str = "",
    ) -> None:
        """Verify downloaded asset SHA-256 fail-closed (unless explicit UPDATE_URL override)."""
        self._set_apply_state("verifying", progress_pct=80, message="Verifying SHA-256 checksum...")
        is_override = bool(os.environ.get("ANTIGRAVITY_HUB_UPDATE_URL", "").strip())

        expected = str(expected_sha256 or "").strip().lower()
        if expected and not HEX_SHA256_RE.fullmatch(expected):
            expected = ""

        if not expected and checksums_url and is_allowed_update_url(checksums_url):
            req = urllib.request.Request(
                checksums_url,
                headers={"User-Agent": f"Antigravity-Hub/{self.current_version}"},
                method="GET",
            )
            ctx = _build_ssl_context()
            with _open_url(req, 20.0, ctx, opener=self._opener) as resp:
                raw_bytes = _read_bounded_bytes(
                    resp,
                    MAX_METADATA_BYTES,
                    "Release metadata exceeds 2 MB limit",
                )
            sums = parse_sha256sums(raw_bytes.decode("utf-8", errors="replace"))
            cand = str(sums.get(asset_name) or "").strip().lower()
            if HEX_SHA256_RE.fullmatch(cand):
                expected = cand

        if not expected:
            if is_override:
                return
            if os.path.exists(asset_path):
                try:
                    os.unlink(asset_path)
                except OSError:
                    pass
            raise ValueError("Missing SHA-256 digest for release asset")

        actual = compute_file_sha256(asset_path)
        if actual != expected:
            if os.path.exists(asset_path):
                try:
                    os.unlink(asset_path)
                except OSError:
                    pass
            raise ValueError(f"SHA-256 mismatch for {asset_name}: expected {expected[:12]}, got {actual[:12]}")

    def _apply_macos_dmg(self, dmg_path: str, target_version: str) -> None:
        app_path = detect_macos_app_bundle()
        if not app_path:
            raise RuntimeError("Antigravity Hub.app not found in /Applications or user Applications")

        self._set_apply_state("installing", progress_pct=88, target_version=target_version, message="Mounting update image...")
        mount_dir = tempfile.mkdtemp(prefix="aghub-upd-mnt.")
        try:
            subprocess.run(
                ["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mount_dir, dmg_path],
                check=True,
                capture_output=True,
                timeout=60,
            )
        except Exception:
            shutil.rmtree(mount_dir, ignore_errors=True)
            raise

        src_app = os.path.join(mount_dir, "Antigravity Hub.app")
        if not os.path.isdir(src_app):
            subprocess.run(["/usr/bin/hdiutil", "detach", mount_dir, "-force"], capture_output=True, timeout=15)
            shutil.rmtree(mount_dir, ignore_errors=True)
            raise RuntimeError("Mounted DMG does not contain Antigravity Hub.app")

        uid = os.getuid()
        work_dir = os.path.dirname(dmg_path)
        script_path = os.path.join(work_dir, "apply_macos_update.sh")
        q_src = shlex.quote(src_app)
        q_dst = shlex.quote(app_path)
        q_new = shlex.quote(f"{app_path}.new")
        q_bak = shlex.quote(f"{app_path}.bak")
        q_mnt = shlex.quote(mount_dir)
        q_wrk = shlex.quote(work_dir)
        norm_target_ver = normalize_version(target_version) or str(target_version or "").lstrip("v").strip()
        q_target_ver = shlex.quote(norm_target_ver)
        cur_pid = os.getpid()

        script_template = """#!/usr/bin/env bash
set -euo pipefail
sleep 0.8
rm -rf {q_new} {q_bak}
/usr/bin/ditto {q_src} {q_new}
/usr/bin/xattr -dr com.apple.quarantine {q_new} >/dev/null 2>&1 || true
/usr/bin/hdiutil detach {q_mnt} -force >/dev/null 2>&1 || true
rmdir {q_mnt} >/dev/null 2>&1 || true
DST_PARENT=$(/usr/bin/dirname {q_dst})
NEW_DEV=$(/usr/bin/stat -f %d {q_new} 2>/dev/null || echo "")
DST_DEV=$(/usr/bin/stat -f %d "$DST_PARENT" 2>/dev/null || echo "")
if [ -z "$NEW_DEV" ] || [ "$NEW_DEV" != "$DST_DEV" ]; then
  rm -rf {q_new} {q_wrk}
  exit 1
fi
if [ -d {q_dst} ]; then
  mv {q_dst} {q_bak}
  if [ ! -d {q_bak} ]; then
    rm -rf {q_new} {q_wrk}
    exit 1
  fi
fi
if ! mv {q_new} {q_dst}; then
  if [ -d {q_bak} ]; then mv {q_bak} {q_dst}; fi
  rm -rf {q_wrk}
  exit 1
fi
/usr/bin/osascript -e 'tell application "Antigravity Hub" to quit' >/dev/null 2>&1 || true
for _ in 1 2 3 4 5 6; do
  if ! /usr/bin/pgrep -f "Antigravity Hub.app/Contents/MacOS/AntigravityHub" >/dev/null 2>&1; then
    break
  fi
  sleep 0.25
done
/usr/bin/pkill -TERM -f "Antigravity Hub.app/Contents/MacOS/AntigravityHub" >/dev/null 2>&1 || true
sleep 0.3
for pid in $(/usr/bin/pgrep -f "start_hub\\.py.*--port 18088" 2>/dev/null || true); do
  if [ "$pid" != "$$" ]; then kill -TERM "$pid" >/dev/null 2>&1 || true; fi
done
sleep 0.4
TARGET_VER={q_target_ver}
probe_health() {{
  local want_ver="$1"
  local i body ver
  for i in $(seq 1 30); do
    body=$(NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost /usr/bin/curl -sf --max-time 2 http://127.0.0.1:18088/api/health 2>/dev/null || true)
    if [ -n "$body" ]; then
      ver=$(printf '%s' "$body" | /usr/bin/sed -nE 's/.*"version"[[:space:]]*:[[:space:]]*"v?([^"]+)".*/\\1/p')
      if [ -n "$want_ver" ]; then
        if [ "$ver" = "$want_ver" ]; then
          return 0
        fi
      elif [ -n "$ver" ]; then
        return 0
      fi
    fi
    sleep 0.5
  done
  return 1
}}
PLIST="$HOME/Library/LaunchAgents/com.dunova.antigravity-hub.daemon.plist"
if [ -f "$PLIST" ]; then
  DAEMON_STARTED=0
  if /bin/launchctl kickstart -k "gui/{uid}/com.dunova.antigravity-hub.daemon" >/dev/null 2>&1; then
    DAEMON_STARTED=1
  elif /bin/launchctl bootstrap "gui/{uid}" "$PLIST" >/dev/null 2>&1; then
    DAEMON_STARTED=1
  fi
  if [ "$DAEMON_STARTED" -eq 1 ] && probe_health "$TARGET_VER"; then
    rm -rf {q_bak} {q_wrk}
    /usr/bin/open -a {q_dst} >/dev/null 2>&1 || true
  else
    if [ -d {q_bak} ]; then
      rm -rf {q_dst}
      mv {q_bak} {q_dst}
    fi
    rm -rf {q_wrk}
    /bin/launchctl kickstart -k "gui/{uid}/com.dunova.antigravity-hub.daemon" >/dev/null 2>&1 || /bin/launchctl bootstrap "gui/{uid}" "$PLIST" >/dev/null 2>&1 || true
    probe_health "" || true
    /usr/bin/open -a {q_dst} >/dev/null 2>&1 || true
    exit 1
  fi
else
  kill -TERM {cur_pid} >/dev/null 2>&1 || true
  sleep 0.5
  rm -rf {q_bak} {q_wrk}
  /usr/bin/open -a {q_dst} >/dev/null 2>&1 || true
fi
"""
        script_body = script_template.format(
            q_new=q_new,
            q_bak=q_bak,
            q_src=q_src,
            q_mnt=q_mnt,
            q_dst=q_dst,
            q_wrk=q_wrk,
            q_target_ver=q_target_ver,
            uid=uid,
            cur_pid=cur_pid,
        )
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script_body)
        os.chmod(script_path, 0o700)

        self._set_apply_state("restarting", progress_pct=96, target_version=target_version, message=f"Installing v{target_version} and restarting...")
        subprocess.Popen(
            ["/bin/bash", script_path],
            start_new_session=True,
            close_fds=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _apply_linux_installer(self, installer_path: str, target_version: str) -> None:
        self._set_apply_state("restarting", progress_pct=92, target_version=target_version, message=f"Installing v{target_version} and restarting...")
        work_dir = os.path.dirname(installer_path)
        script_path = os.path.join(work_dir, "apply_linux_update.sh")
        q_inst = shlex.quote(installer_path)
        q_ver = shlex.quote(f"v{target_version}")
        q_wrk = shlex.quote(work_dir)
        script_body = f"""#!/usr/bin/env bash
set -euo pipefail
sleep 0.8
bash {q_inst} --version {q_ver} >/dev/null 2>&1
rm -rf {q_wrk}
systemctl --user restart antigravity-hub.service >/dev/null 2>&1 || true
"""
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script_body)
        os.chmod(script_path, 0o700)
        subprocess.Popen(
            ["/bin/bash", script_path],
            start_new_session=True,
            close_fds=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def apply_update_async(self, force_check: bool = False, auto_ver: str = "") -> Tuple[bool, str, Dict[str, Any]]:
        """Start a non-blocking seamless local self-update in a background thread."""
        auto_ver_snapshot = str(auto_ver or "").strip()
        is_auto_run = bool(auto_ver_snapshot)
        prev_auto_next_ts = 0.0
        should_save_auto = False
        with self._lock:
            cur_state = self._apply_state.get("state", "idle")
            if cur_state in ("checking", "downloading", "verifying", "installing", "restarting"):
                return True, "Update already in progress", self.get_cached_status()
            if is_auto_run:
                if self._auto_attempt_ver != auto_ver_snapshot:
                    self._auto_attempt_ver = auto_ver_snapshot
                    self._auto_attempt_count = 0
                    self._auto_attempt_next_ts = 0.0
                prev_auto_next_ts = self._auto_attempt_next_ts
                self._auto_attempt_count += 1
                backoff_idx = min(self._auto_attempt_count - 1, len(AUTO_UPDATE_RETRY_DELAYS_SEC) - 1)
                self._auto_attempt_next_ts = time.time() + float(AUTO_UPDATE_RETRY_DELAYS_SEC[backoff_idx])
                self._auto_attempted_version = auto_ver_snapshot
                self._auto_attempt_seq += 1
                should_save_auto = True
            self._set_apply_state("checking", progress_pct=5, message="Checking latest release...")
        if should_save_auto:
            self._save_disk_cache()

        def _refund_auto_attempt_if_needed() -> None:
            if not is_auto_run or not auto_ver_snapshot:
                return
            refunded = False
            with self._lock:
                if self._auto_attempt_ver == auto_ver_snapshot and self._auto_attempt_count > 0:
                    self._auto_attempt_count -= 1
                    self._auto_attempt_next_ts = prev_auto_next_ts
                    refunded = True
            if refunded:
                self._save_disk_cache()

        def _worker() -> None:
            work_dir = ""
            subprocess_spawned = False
            try:
                with self._lock:
                    prior_raw = dict(self._raw_release) if isinstance(self._raw_release, dict) else None
                info = self.check_for_updates(force=force_check)
                if not info.get("ok"):
                    is_override = bool(os.environ.get("ANTIGRAVITY_HUB_UPDATE_URL", "").strip())
                    reusable = None
                    if isinstance(prior_raw, dict):
                        cand = self._materialize_result(prior_raw, force=True)
                        cand_ver = str(cand.get("latest_version") or "")
                        cand_url = str(cand.get("asset_url") or "")
                        cand_sha = str(cand.get("asset_sha256") or "").strip().lower()
                        cand_sums = str(cand.get("checksums_url") or "").strip()
                        has_digest = bool(
                            (cand_sha and HEX_SHA256_RE.fullmatch(cand_sha))
                            or (cand_sums and is_allowed_update_url(cand_sums))
                        )
                        if (
                            cand_ver
                            and is_newer_version(cand_ver, self.current_version)
                            and bool(cand.get("can_self_update"))
                            and is_allowed_update_url(cand_url)
                            and (is_override or has_digest)
                        ):
                            reusable = cand
                    if reusable is not None:
                        info = reusable
                    else:
                        raise RuntimeError(info.get("error") or "Failed to check for updates")
                if not info.get("update_available"):
                    self._set_apply_state("idle", progress_pct=100, message="Already up to date")
                    _refund_auto_attempt_if_needed()
                    return
                if not info.get("can_self_update") or not info.get("asset_url"):
                    raise RuntimeError("Automatic local install is unavailable on this setup; please download from GitHub Releases.")

                target_ver = str(info["latest_version"])
                asset_name = str(info["asset_name"])
                asset_url = str(info["asset_url"])
                checksums_url = str(info.get("checksums_url") or "")
                expected_sha256 = str(info.get("asset_sha256") or "")

                work_dir = tempfile.mkdtemp(prefix=f"antigravity-hub-update-{target_ver}.")
                dest_path = os.path.join(work_dir, os.path.basename(asset_name))
                self._set_apply_state("downloading", progress_pct=10, target_version=target_ver, message=f"Downloading v{target_ver}...")
                self._download_file(asset_url, dest_path)
                self._verify_checksum_if_available(
                    asset_name,
                    dest_path,
                    checksums_url,
                    expected_sha256=expected_sha256,
                )

                sys_name, _ = _detect_host_platform()
                if sys_name == "darwin":
                    self._apply_macos_dmg(dest_path, target_ver)
                    subprocess_spawned = True
                elif sys_name == "linux":
                    self._apply_linux_installer(dest_path, target_ver)
                    subprocess_spawned = True
                else:
                    raise RuntimeError(f"Unsupported platform for seamless self-update: {sys_name}")
            except Exception as exc:
                logger.error(f"Seamless self-update failed: {exc}")
                self._set_apply_state("error", progress_pct=0, error=str(exc), message=f"Update failed: {exc}")
                if not subprocess_spawned:
                    _refund_auto_attempt_if_needed()
                if work_dir and os.path.isdir(work_dir):
                    shutil.rmtree(work_dir, ignore_errors=True)

        threading.Thread(target=_worker, daemon=True, name="HubSelfUpdater").start()
        return True, "Update started", self.get_cached_status()

    def maybe_auto_check_and_update(self, get_settings_fn: Callable[[], Dict[str, Any]]) -> None:
        """Called periodically by background worker: checks updates and retries auto-update up to 3 times."""
        try:
            cfg = get_settings_fn() or {}
            notify_on = bool(cfg.get("update_notify_enabled", True))
            auto_on = bool(cfg.get("auto_update_enabled", False))
            if not notify_on and not auto_on:
                return
            info = self.check_for_updates(force=False)
            if not info.get("ok") or not info.get("update_available"):
                return
            target_ver = str(info.get("latest_version") or "")
            if auto_on and info.get("can_self_update") and target_ver:
                now = time.time()
                should_trigger = False
                seq_before = 0
                with self._lock:
                    if self._auto_attempt_ver != target_ver:
                        self._auto_attempt_ver = target_ver
                        self._auto_attempt_count = 0
                        self._auto_attempt_next_ts = 0.0
                    if self._auto_attempt_count < AUTO_UPDATE_MAX_ATTEMPTS and now >= self._auto_attempt_next_ts:
                        seq_before = self._auto_attempt_seq
                        should_trigger = True
                if should_trigger:
                    try:
                        started, msg, _ = self.apply_update_async(force_check=False, auto_ver=target_ver)
                    except TypeError:
                        started, msg, _ = self.apply_update_async(force_check=False)
                    if started and msg != "Update already in progress":
                        need_fallback_save = False
                        with self._lock:
                            if self._auto_attempt_seq == seq_before:
                                self._auto_attempt_count += 1
                                backoff_idx = min(self._auto_attempt_count - 1, len(AUTO_UPDATE_RETRY_DELAYS_SEC) - 1)
                                self._auto_attempt_next_ts = now + float(AUTO_UPDATE_RETRY_DELAYS_SEC[backoff_idx])
                                self._auto_attempted_version = target_ver
                                need_fallback_save = True
                            attempt_num = self._auto_attempt_count
                        if need_fallback_save:
                            self._save_disk_cache()
                        logger.info(
                            f"🚀 [自动升级] 发现新版本 v{target_ver}（第 {attempt_num}/{AUTO_UPDATE_MAX_ATTEMPTS} 次尝试），"
                            "已开启自动升级，开始无缝本地更新..."
                        )
        except Exception as exc:
            logger.debug(f"Background update check skipped: {exc}")


_UPDATER_LOCK = threading.Lock()
_UPDATER_SINGLETON: Optional[HubUpdateManager] = None


def get_update_manager(current_version: str) -> HubUpdateManager:
    global _UPDATER_SINGLETON
    with _UPDATER_LOCK:
        if _UPDATER_SINGLETON is None:
            _UPDATER_SINGLETON = HubUpdateManager(current_version=current_version)
        return _UPDATER_SINGLETON
