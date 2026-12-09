#!/usr/bin/env python3
"""
Cross-platform Antigravity language_server daemon discovery and SSH orphan filtering.

Prioritizes desktop hub_*.json daemons over ls_*.json (and other *.json),
ordered newest mtime first within each priority tier, while verifying process
liveness and excluding Remote-SSH orphan language_server processes.
"""

import glob
import json
import os
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_DAEMON_DIR = "~/.gemini/antigravity/daemon"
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


def is_ssh_orphan_ls_pid(pid: Any) -> bool:
    """Return True if pid belongs to a Remote-SSH orphan language_server process."""
    try:
        pid_int = int(str(pid).strip())
    except (TypeError, ValueError):
        return False
    if pid_int <= 0:
        return False
    cmdline = _read_pid_cmdline(pid_int)
    if not cmdline:
        return False
    if "/.antigravity-hub-server/" in cmdline:
        return True
    if _SSH_WORKSPACE_RE.search(cmdline):
        return True
    return False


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


def find_live_daemon_entries(daemon_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Discover live, non-SSH-orphan language_server daemon JSON entries.

    Ordering:
    1. Desktop `hub_*.json` strictly before `ls_*.json` (and other `*.json`).
    2. Within the same tier, newest mtime first.
    """
    target_dir = daemon_dir if daemon_dir is not None else os.path.expanduser(DEFAULT_DAEMON_DIR)
    if not target_dir or not os.path.isdir(target_dir):
        return []

    daemon_files = sorted(
        glob.glob(os.path.join(target_dir, "*.json")),
        key=_daemon_sort_key,
    )

    entries: List[Dict[str, Any]] = []
    for jf in daemon_files:
        try:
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
            try:
                os.kill(pid_int, 0)
            except OSError:
                continue
            if is_ssh_orphan_ls_pid(pid_int):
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
