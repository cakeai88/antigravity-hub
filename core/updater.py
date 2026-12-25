#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/updater.py - Antigravity Hub Self-Update & Release Notification Engine
===========================================================================
Zero-dependency (stdlib-only) update checker and seamless local self-updater:
1. Checks GitHub Releases API (with 6h cache and strict SemVer comparison).
2. Verifies download URLs (HTTPS allowlist) and SHA-256 checksums against SHA256SUMS.txt.
3. Supports seamless atomic local update + restart on macOS (.app from .dmg) and Linux (install.sh).
4. Supports both default upgrade notifications (`update_notify_enabled=True`) and opt-in
   automatic silent upgrades (`auto_update_enabled=False` by default, toggleable in Settings).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import re
import shlex
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

logger = logging.getLogger("HubUpdater")

GITHUB_REPO = os.environ.get("ANTIGRAVITY_HUB_REPO", "dunova/antigravity-hub").strip()
DEFAULT_LATEST_API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
CHECK_TTL_SEC = 6 * 3600
ERROR_RETRY_TTL_SEC = 120
MIN_FORCE_GAP_SEC = 5.0
SEMVER_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")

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
    """Strict HTTPS allowlist for release metadata and binary assets."""
    raw = str(url or "").strip()
    if not raw:
        return False
    override = os.environ.get("ANTIGRAVITY_HUB_UPDATE_URL", "").strip()
    if override and raw == override:
        return True
    try:
        parsed = urllib.parse.urlparse(raw)
        if parsed.scheme != "https":
            return False
        host = (parsed.hostname or "").lower()
        return host in ALLOWED_UPDATE_HOSTS
    except Exception:
        return False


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
        if len(parts) >= 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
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

    def __init__(self, current_version: str):
        self.current_version = normalize_version(current_version) or str(current_version or "0.0.0")
        self._lock = threading.RLock()
        self._check_lock = threading.Lock()
        self._last_check_result: Dict[str, Any] = {
            "ok": True,
            "current_version": self.current_version,
            "latest_version": self.current_version,
            "update_available": False,
            "release_url": f"https://github.com/{GITHUB_REPO}/releases",
            "published_at": "",
            "release_notes": "",
            "asset_name": "",
            "asset_url": "",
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
        self._auto_attempted_version: str = ""
        self._last_force_check_ts: float = 0.0

    def get_cached_status(self) -> Dict[str, Any]:
        with self._lock:
            out = dict(self._last_check_result)
            out["apply"] = dict(self._apply_state)
            return out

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

    def check_for_updates(self, force: bool = False, timeout_sec: float = 8.0) -> Dict[str, Any]:
        """Check GitHub Releases for a newer version (cached for 6h on success, 2m on error unless force=True)."""
        with self._check_lock:
            now = time.time()
            with self._lock:
                cached = dict(self._last_check_result)
                age = now - float(cached.get("checked_at") or 0)
                ttl = CHECK_TTL_SEC if cached.get("ok") else ERROR_RETRY_TTL_SEC
                if not force and cached.get("checked_at") and age < ttl:
                    cached["apply"] = dict(self._apply_state)
                    return cached
                if force and (now - self._last_force_check_ts) < MIN_FORCE_GAP_SEC and cached.get("checked_at"):
                    cached["apply"] = dict(self._apply_state)
                    return cached
                if force:
                    self._last_force_check_ts = now

            api_url = os.environ.get("ANTIGRAVITY_HUB_UPDATE_URL", "").strip() or DEFAULT_LATEST_API_URL
            if not is_allowed_update_url(api_url):
                err = f"Blocked disallowed update URL: {api_url}"
                with self._lock:
                    self._last_check_result["ok"] = False
                    self._last_check_result["error"] = err
                    self._last_check_result["checked_at"] = int(now)
                    out = dict(self._last_check_result)
                    out["apply"] = dict(self._apply_state)
                    return out

            headers = {
                "Accept": "application/vnd.github+json",
                "User-Agent": f"Antigravity-Hub/{self.current_version}",
            }
            req = urllib.request.Request(api_url, headers=headers, method="GET")
            try:
                ctx = _build_ssl_context()
                with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
                    raw = resp.read(512 * 1024).decode("utf-8", errors="replace")
                payload = json.loads(raw)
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

                sys_name, _ = _detect_host_platform()
                can_self = False
                if update_avail and asset_url and is_allowed_update_url(asset_url):
                    if sys_name == "darwin":
                        can_self = detect_macos_app_bundle() is not None
                    elif sys_name == "linux":
                        can_self = True

                result = {
                    "ok": True,
                    "current_version": self.current_version,
                    "latest_version": latest_ver,
                    "update_available": update_avail,
                    "release_url": rel_url,
                    "published_at": pub_at,
                    "release_notes": notes,
                    "asset_name": asset_name,
                    "asset_url": asset_url,
                    "checksums_url": checksums_url,
                    "can_self_update": can_self,
                    "checked_at": int(now),
                    "error": "",
                }
                with self._lock:
                    self._last_check_result = result
                    out = dict(result)
                    out["apply"] = dict(self._apply_state)
                    return out
            except Exception as exc:
                err_msg = str(exc)
                logger.debug(f"Update check failed: {err_msg}")
                with self._lock:
                    self._last_check_result["ok"] = False
                    self._last_check_result["error"] = err_msg
                    self._last_check_result["checked_at"] = int(now)
                    out = dict(self._last_check_result)
                    out["apply"] = dict(self._apply_state)
                    return out

    def _download_file(self, url: str, dest_path: str, timeout_sec: float = 120.0) -> None:
        if not is_allowed_update_url(url):
            raise ValueError(f"Disallowed download URL: {url}")
        req = urllib.request.Request(
            url,
            headers={"User-Agent": f"Antigravity-Hub/{self.current_version}"},
            method="GET",
        )
        ctx = _build_ssl_context()
        with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            written = 0
            with open(dest_path, "wb") as f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
                    written += len(chunk)
                    if total > 0:
                        pct = 10 + int(65 * min(1.0, written / total))
                        self._set_apply_state(
                            "downloading",
                            progress_pct=pct,
                            message=f"Downloading ({pct}%)...",
                        )

    def _verify_checksum_if_available(
        self,
        asset_name: str,
        asset_path: str,
        checksums_url: str,
    ) -> None:
        if not checksums_url or not is_allowed_update_url(checksums_url):
            return
        self._set_apply_state("verifying", progress_pct=80, message="Verifying SHA-256 checksum...")
        req = urllib.request.Request(
            checksums_url,
            headers={"User-Agent": f"Antigravity-Hub/{self.current_version}"},
            method="GET",
        )
        ctx = _build_ssl_context()
        with urllib.request.urlopen(req, timeout=20.0, context=ctx) as resp:
            raw = resp.read(256 * 1024).decode("utf-8", errors="replace")
        sums = parse_sha256sums(raw)
        expected = sums.get(asset_name)
        if not expected:
            return
        actual = compute_file_sha256(asset_path)
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch for {asset_name}: expected {expected[:12]}, got {actual[:12]}")

    def _apply_macos_dmg(self, dmg_path: str, target_version: str) -> None:
        app_path = detect_macos_app_bundle()
        if not app_path:
            raise RuntimeError("Antigravity Hub.app not found in /Applications or ~/Applications")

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
if [ -d {q_dst} ]; then
  mv {q_dst} {q_bak}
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

    def apply_update_async(self, force_check: bool = True) -> Tuple[bool, str, Dict[str, Any]]:
        """Start a non-blocking seamless local self-update in a background thread."""
        with self._lock:
            cur_state = self._apply_state.get("state", "idle")
            if cur_state in ("checking", "downloading", "verifying", "installing", "restarting"):
                return True, "Update already in progress", self.get_cached_status()
            self._set_apply_state("checking", progress_pct=5, message="Checking latest release...")

        def _worker() -> None:
            work_dir = ""
            try:
                info = self.check_for_updates(force=force_check)
                if not info.get("ok"):
                    raise RuntimeError(info.get("error") or "Failed to check for updates")
                if not info.get("update_available"):
                    self._set_apply_state("idle", progress_pct=100, message="Already up to date")
                    return
                if not info.get("can_self_update") or not info.get("asset_url"):
                    raise RuntimeError("Automatic local install is unavailable on this setup; please download from GitHub Releases.")

                target_ver = str(info["latest_version"])
                asset_name = str(info["asset_name"])
                asset_url = str(info["asset_url"])
                checksums_url = str(info.get("checksums_url") or "")

                work_dir = tempfile.mkdtemp(prefix=f"antigravity-hub-update-{target_ver}.")
                dest_path = os.path.join(work_dir, os.path.basename(asset_name))
                self._set_apply_state("downloading", progress_pct=10, target_version=target_ver, message=f"Downloading v{target_ver}...")
                self._download_file(asset_url, dest_path)
                self._verify_checksum_if_available(asset_name, dest_path, checksums_url)

                sys_name, _ = _detect_host_platform()
                if sys_name == "darwin":
                    self._apply_macos_dmg(dest_path, target_ver)
                elif sys_name == "linux":
                    self._apply_linux_installer(dest_path, target_ver)
                else:
                    raise RuntimeError(f"Unsupported platform for seamless self-update: {sys_name}")
            except Exception as exc:
                logger.error(f"Seamless self-update failed: {exc}")
                self._set_apply_state("error", progress_pct=0, error=str(exc), message=f"Update failed: {exc}")
                if work_dir and os.path.isdir(work_dir):
                    shutil.rmtree(work_dir, ignore_errors=True)

        threading.Thread(target=_worker, daemon=True, name="HubSelfUpdater").start()
        return True, "Update started", self.get_cached_status()

    def maybe_auto_check_and_update(self, get_settings_fn: Callable[[], Dict[str, Any]]) -> None:
        """Called periodically by background worker: checks updates if notify/auto is enabled."""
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
            if auto_on and info.get("can_self_update") and target_ver and target_ver != self._auto_attempted_version:
                self._auto_attempted_version = target_ver
                logger.info(f"🚀 [自动升级] 发现新版本 v{target_ver}，已开启默认自动升级，开始无缝本地更新...")
                self.apply_update_async(force_check=False)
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
