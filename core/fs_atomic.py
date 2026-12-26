#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/fs_atomic.py - Atomic file I/O, reentrant file locking, and strict JSON readers.
"""

from __future__ import annotations

import copy
import errno
import json
import logging
import os
import tempfile
import threading
import time
from typing import Any, Dict, Optional

try:
    import fcntl
except ImportError:  # pragma: no cover (Windows fallback)
    fcntl = None  # type: ignore[assignment]

logger = logging.getLogger("AntigravityHub.fs_atomic")

# Global lock acquisition order across the entire codebase to prevent deadlocks.
LOCK_ORDER = (
    "switch_state",
    "keychain",
    "accounts_hub",
    "cache_cooldowns",
    "fleet_sync",
)

_NON_RETRYABLE_LOCK_ERRNOS = frozenset(
    code
    for code in (
        getattr(errno, "EACCES", None),
        getattr(errno, "EPERM", None),
        getattr(errno, "EROFS", None),
    )
    if code is not None
)

_RETRYABLE_LOCK_ERRNOS = frozenset(
    code
    for code in (
        getattr(errno, "EAGAIN", None),
        getattr(errno, "EWOULDBLOCK", None),
    )
    if code is not None
)


class StorageCorruptError(ValueError):
    """Raised when a critical ledger or credential JSON file is corrupt or invalid."""


def atomic_write_bytes(
    path: str,
    data: bytes,
    mode: int = 0o600,
    fsync: bool = True,
    skip_if_unchanged: bool = False,
) -> bool:
    """Atomically write bytes to path using mkstemp + fsync + chmod + os.replace."""
    real_target = os.path.realpath(path)
    parent = os.path.dirname(real_target)
    if parent:
        os.makedirs(parent, exist_ok=True)

    if skip_if_unchanged and os.path.isfile(real_target):
        try:
            with open(real_target, "rb") as existing:
                if existing.read() == data:
                    return False
        except OSError:
            pass

    fd, tmp_path = tempfile.mkstemp(
        dir=parent or ".",
        prefix=f".{os.path.basename(real_target)}.",
        suffix=".tmp",
    )
    closed = False
    try:
        with os.fdopen(fd, "wb") as handle:
            closed = True
            handle.write(data)
            handle.flush()
            if fsync:
                os.fsync(handle.fileno())
        try:
            os.chmod(tmp_path, mode)
        except OSError:
            if os.name != "nt":
                raise
        os.replace(tmp_path, real_target)
        return True
    except BaseException:
        if not closed:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise


def atomic_write_text(
    path: str,
    text: str,
    mode: int = 0o600,
    fsync: bool = True,
    encoding: str = "utf-8",
    skip_if_unchanged: bool = False,
) -> bool:
    """Atomically write UTF-8 text to path."""
    return atomic_write_bytes(
        path,
        text.encode(encoding),
        mode=mode,
        fsync=fsync,
        skip_if_unchanged=skip_if_unchanged,
    )


def atomic_write_json(
    path: str,
    payload: Any,
    mode: int = 0o600,
    fsync: bool = True,
    indent: int = 2,
    ensure_ascii: bool = False,
    skip_if_unchanged: bool = False,
) -> bool:
    """Atomically serialize payload as UTF-8 JSON and write to path."""
    raw = json.dumps(payload, indent=indent, ensure_ascii=ensure_ascii).encode("utf-8")
    return atomic_write_bytes(
        path,
        raw,
        mode=mode,
        fsync=fsync,
        skip_if_unchanged=skip_if_unchanged,
    )


def _default_for_missing(default: Any, expect_type: Optional[type]) -> Any:
    if default is not None:
        return copy.deepcopy(default)
    if expect_type is dict:
        return {}
    return None


def read_json_strict(
    path: str,
    missing_ok: bool = True,
    default: Any = None,
    expect_type: Optional[type] = dict,
) -> Any:
    """Read JSON strictly: missing files honor missing_ok; corrupt data raises StorageCorruptError."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except FileNotFoundError:
        if missing_ok:
            return _default_for_missing(default, expect_type)
        raise

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise StorageCorruptError(f"Invalid UTF-8 in JSON file {path}: {exc}") from exc

    try:
        obj = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise StorageCorruptError(f"Corrupt JSON in file {path}: {exc}") from exc

    if expect_type is not None and not isinstance(obj, expect_type):
        raise StorageCorruptError(
            f"Unexpected JSON root type in {path}: expected {expect_type.__name__}, got {type(obj).__name__}"
        )
    return obj


def read_json_quarantine(
    path: str,
    default: Any = None,
    expect_type: Optional[type] = dict,
) -> Any:
    """Read non-critical cache JSON; quarantine corrupt files and return default."""
    try:
        return read_json_strict(
            path,
            missing_ok=True,
            default=default,
            expect_type=expect_type,
        )
    except StorageCorruptError as exc:
        real = os.path.realpath(path)
        quarantine_path = f"{real}.corrupt.{int(time.time())}"
        try:
            os.replace(real, quarantine_path)
            logger.warning("Quarantined corrupt cache %s to %s: %s", real, quarantine_path, exc)
        except OSError as rename_err:
            logger.warning("Failed to quarantine corrupt cache %s: %s (orig: %s)", real, rename_err, exc)
        return _default_for_missing(default, expect_type)


def ensure_one_time_backup(
    path: str,
    suffix: str = ".v5.9.7.bak.json",
    mode: int = 0o600,
) -> Optional[str]:
    """Write a one-time 0600 atomic backup of path if it exists and backup does not."""
    if not os.path.isfile(path):
        return None
    backup_path = f"{path}{suffix}"
    if os.path.exists(backup_path):
        return None
    with open(path, "rb") as handle:
        raw = handle.read()
    atomic_write_bytes(backup_path, raw, mode=mode, fsync=True)
    return backup_path


class _LockSlot:
    __slots__ = ("rlock", "fd", "count", "owner")

    def __init__(self) -> None:
        self.rlock = threading.RLock()
        self.fd: Optional[int] = None
        self.count: int = 0
        self.owner: Optional[int] = None


_SLOTS_GUARD = threading.Lock()
_LOCK_SLOTS: Dict[str, _LockSlot] = {}


def _get_lock_slot(real_path: str) -> _LockSlot:
    with _SLOTS_GUARD:
        slot = _LOCK_SLOTS.get(real_path)
        if slot is None:
            slot = _LockSlot()
            _LOCK_SLOTS[real_path] = slot
        return slot


class ReentrantFileLock:
    """Thread-reentrant and cross-process advisory file lock with fast failure on permission errors."""

    def __init__(
        self,
        lock_path: str,
        timeout_sec: float = 10.0,
        poll_interval_sec: float = 0.02,
    ) -> None:
        self.lock_path = os.path.realpath(lock_path)
        self.timeout_sec = max(0.0, float(timeout_sec))
        self.poll_interval_sec = max(0.005, float(poll_interval_sec))
        self._slot = _get_lock_slot(self.lock_path)

    def acquire(self, timeout_sec: Optional[float] = None) -> bool:
        eff_timeout = self.timeout_sec if timeout_sec is None else max(0.0, float(timeout_sec))
        deadline = time.monotonic() + eff_timeout

        acquired_thread = self._slot.rlock.acquire(timeout=eff_timeout)
        if not acquired_thread:
            raise TimeoutError(f"Timed out waiting for thread lock: {self.lock_path}")

        try:
            if self._slot.count > 0:
                self._slot.count += 1
                return True

            if fcntl is None:
                self._slot.count = 1
                self._slot.owner = threading.get_ident()
                return True

            parent = os.path.dirname(self.lock_path)
            if parent:
                os.makedirs(parent, exist_ok=True)

            fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                while True:
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(f"Timed out acquiring file lock: {self.lock_path}")
                        time.sleep(self.poll_interval_sec)
                    except OSError as exc:
                        if exc.errno in _NON_RETRYABLE_LOCK_ERRNOS:
                            if exc.errno in (getattr(errno, "EACCES", -1), getattr(errno, "EPERM", -1)):
                                raise PermissionError(exc.errno, exc.strerror, self.lock_path) from exc
                            raise
                        if exc.errno in _RETRYABLE_LOCK_ERRNOS:
                            if time.monotonic() >= deadline:
                                raise TimeoutError(f"Timed out acquiring file lock: {self.lock_path}") from exc
                            time.sleep(self.poll_interval_sec)
                            continue
                        raise
            except BaseException:
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise

            self._slot.fd = fd
            self._slot.count = 1
            self._slot.owner = threading.get_ident()
            return True
        except BaseException:
            self._slot.rlock.release()
            raise

    def release(self) -> None:
        if self._slot.owner != threading.get_ident() or self._slot.count <= 0:
            return
        try:
            self._slot.count -= 1
            if self._slot.count == 0:
                self._slot.owner = None
                if self._slot.fd is not None:
                    fd = self._slot.fd
                    self._slot.fd = None
                    try:
                        if fcntl is not None:
                            fcntl.flock(fd, fcntl.LOCK_UN)
                    finally:
                        try:
                            os.close(fd)
                        except OSError:
                            pass
        finally:
            self._slot.rlock.release()

    def __enter__(self) -> "ReentrantFileLock":
        self.acquire()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.release()


def accounts_lock_path(base_dir: str) -> str:
    """Return canonical lockfile path for accounts_hub.json under base_dir/data/."""
    resolved = os.path.abspath(os.path.expanduser(base_dir))
    return os.path.join(resolved, "data", ".accounts_hub.lock")


def HubAccountsFileLock(
    base_dir: Optional[str] = None,
    timeout_sec: float = 10.0,
) -> ReentrantFileLock:
    """Construct the canonical reentrant file lock for accounts_hub.json."""
    resolved_base = (
        base_dir
        or os.environ.get("ANTIGRAVITY_HUB_DIR")
        or os.path.join(os.path.expanduser("~"), ".antigravity_hub")
    )
    return ReentrantFileLock(accounts_lock_path(resolved_base), timeout_sec=timeout_sec)
