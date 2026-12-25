#!/usr/bin/env python3
"""
Cross-platform Antigravity language_server daemon discovery and SSH orphan filtering.

Prioritizes desktop hub_*.json daemons over ls_*.json (and other *.json),
ordered newest mtime first within each priority tier, while verifying process
liveness and excluding Remote-SSH orphan language_server processes.
"""

import datetime
import errno
import glob
import json
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_DAEMON_DIR = "~/.gemini/antigravity/daemon"
STALE_DAEMON_JSON_TTL_SEC = 300.0
PID_REUSE_GRACE_SEC = 2.0
_SSH_WORKSPACE_RE = re.compile(r"--workspace_id(?:\s+|=)agy-hub-ssh\b")


def _read_pid_cmdline(pid: int) -> str:
    """Read full command line for a PID on Linux (/proc) or macOS/POSIX (ps)."""
    if pid <= 0:
        return ""
    if sys.platform.startswith("linux"):
        proc_path = f"/proc/{pid}/cmdline"
        try:
            with open(proc_path, "rb") as fh:
                raw = fh.read()
            if isinstance(raw, (bytes, bytearray)):
                return raw.replace(b"\x00", b" ").decode("utf-8", errors="ignore").strip()
            return str(raw).replace("\x00", " ").strip()
        except OSError:
            return ""
    try:
        res = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode != 0:
            return ""
        return (res.stdout or "").strip()
    except Exception:
        return ""


def _is_zombie_pid(pid: int) -> bool:
    """Return True if PID is in zombie state (Z) via /proc or ps."""
    if pid <= 0:
        return False
    if sys.platform.startswith("linux"):
        stat_path = f"/proc/{pid}/stat"
        try:
            with open(stat_path, "r", encoding="utf-8", errors="ignore") as fh:
                stat_text = fh.read().strip()
            rparen = stat_text.rfind(")")
            if rparen != -1:
                after = stat_text[rparen + 1:].strip().split()
                if after and "Z" in after[0].upper():
                    return True
                if after:
                    return False
        except OSError:
            pass
    try:
        res = subprocess.run(
            ["ps", "-p", str(pid), "-o", "state="],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode != 0:
            return False
        state = (res.stdout or "").strip().upper()
        return "Z" in state
    except Exception:
        return False


def _read_pid_start_ts(pid: int) -> Optional[float]:
    """Optional process start timestamp lookup to guard against PID reuse."""
    if pid <= 0:
        return None
    try:
        env = os.environ.copy()
        env["LC_ALL"] = "C"
        res = subprocess.run(
            ["ps", "-p", str(pid), "-o", "lstart="],
            capture_output=True,
            text=True,
            timeout=2,
            env=env,
        )
        if res.returncode != 0:
            return None
        raw = " ".join((res.stdout or "").strip().split())
        if not raw:
            return None
        dt = datetime.datetime.strptime(raw, "%a %b %d %H:%M:%S %Y")
        return dt.timestamp()
    except Exception:
        return None


def _is_ssh_orphan_cmdline(cmdline: str) -> bool:
    """Return True if cmdline belongs to a Remote-SSH orphan language_server."""
    if not cmdline:
        return False
    if "/.antigravity-hub-server/" in cmdline:
        return True
    if _SSH_WORKSPACE_RE.search(cmdline):
        return True
    return False


def _is_in_real_daemon_dir(file_path: str) -> bool:
    """Return True if file_path resides directly inside the real default daemon directory."""
    try:
        file_dir = os.path.realpath(os.path.dirname(os.path.abspath(file_path)))
        expected_suffix = os.path.join(".gemini", "antigravity", "daemon")
        if not file_dir.endswith(expected_suffix):
            return False
        real_default = os.path.realpath(os.path.expanduser(DEFAULT_DAEMON_DIR))
        return file_dir == real_default
    except OSError:
        return False


def is_ssh_orphan_ls_pid(pid: Any) -> bool:
    """Return True if pid belongs to a Remote-SSH orphan language_server process."""
    try:
        pid_int = int(str(pid).strip())
    except (TypeError, ValueError):
        return False
    if pid_int <= 0:
        return False
    cmdline = _read_pid_cmdline(pid_int)
    return _is_ssh_orphan_cmdline(cmdline)


def _daemon_sort_key(path: str) -> Tuple[int, float, str]:
    base = os.path.basename(path)
    if base.startswith("hub_"):
        tier = 0
    elif base.startswith("ls_"):
        tier = 1
    else:
        tier = 2
    try:
        mtime = os.path.getmtime(path) if os.path.exists(path) else 0.0
    except OSError:
        mtime = 0.0
    return (tier, -mtime, base)


def _lazy_cleanup_stale_hub_json(file_path: str, json_mtime: float, now_ts: float) -> None:
    """Safely remove stale hub_*.json whose PID returned ESRCH and mtime exceeded 300s."""
    if not os.path.basename(file_path).startswith("hub_"):
        return
    if json_mtime <= 0.0 or (now_ts - json_mtime) <= STALE_DAEMON_JSON_TTL_SEC:
        return
    try:
        os.remove(file_path)
    except OSError:
        pass


def find_live_daemon_entries(daemon_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Discover live, non-SSH-orphan language_server daemon JSON entries.

    Ordering:
    1. Desktop hub_*.json strictly before ls_*.json (and other *.json).
    2. Within the same tier, newest mtime first.
    """
    target_dir = daemon_dir if daemon_dir is not None else os.path.expanduser(DEFAULT_DAEMON_DIR)
    if not target_dir:
        return []

    daemon_files = sorted(
        glob.glob(os.path.join(target_dir, "*.json")),
        key=_daemon_sort_key,
    )

    now_ts = time.time()
    entries: List[Dict[str, Any]] = []
    for jf in daemon_files:
        try:
            try:
                json_mtime = os.path.getmtime(jf)
            except OSError:
                json_mtime = 0.0

            with open(jf, "r", encoding="utf-8") as fh:
                d_info = json.load(fh)
            if not isinstance(d_info, dict):
                continue
            pid = d_info.get("pid")
            http_port = d_info.get("httpPort")
            csrf = d_info.get("csrfToken")
            if not pid or not http_port or not csrf:
                continue
            pid_int = int(pid)
            if pid_int <= 0:
                continue

            # 1. 进程存活探测，确认 ESRCH 且陈旧超过 300s 时惰性清理 hub_*.json
            try:
                os.kill(pid_int, 0)
            except ProcessLookupError:
                _lazy_cleanup_stale_hub_json(jf, json_mtime, now_ts)
                continue
            except OSError as exc:
                if exc.errno == errno.ESRCH:
                    _lazy_cleanup_stale_hub_json(jf, json_mtime, now_ts)
                continue

            # 2. 排除僵尸态进程
            if _is_zombie_pid(pid_int):
                continue

            # 3. 命令行核验: 排除 SSH 孤儿, 真实 daemon 目录下非空命令行必须含 language_server
            if is_ssh_orphan_ls_pid(pid_int):
                continue
            if _is_in_real_daemon_dir(jf):
                cmdline = _read_pid_cmdline(pid_int)
                if cmdline and "language_server" not in cmdline.lower():
                    continue

            # 4. 可选启动时间核验, 避免 PID 复用误命中
            if json_mtime > 0.0:
                proc_start_ts = _read_pid_start_ts(pid_int)
                if proc_start_ts is not None and proc_start_ts > (json_mtime + PID_REUSE_GRACE_SEC):
                    continue

            entry = dict(d_info)
            entry["pid"] = pid_int
            entry["httpPort"] = int(http_port) if str(http_port).isdigit() else http_port
            entry["csrfToken"] = str(csrf)
            entry["_path"] = jf
            entry["_filename"] = os.path.basename(jf)
            entries.append(entry)
        except Exception:
            continue

    return entries
