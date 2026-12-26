#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/switch_hardening.py - Antigravity v4.6.0 切号加固与设备指纹隔离模块
========================================================================
提供 4 项最小化高价值加固能力：
1. state.vscdb 条款免弹窗与历史状态键同步 (onboarding + 删除旧初始化键)；
2. 每账号独立设备遥测指纹生成与 storage.json / state.vscdb 原子同步；
3. 热切号旧会话 scope 缓存清理与新 language_server PID 排除旧 PID 有界确认；
4. macOS Keychain security -i 标准输入管道命令构造，杜绝命令行 argv 暴露凭据。
"""

import errno
import fcntl
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Union

from core.credential_contract import get_hub_base_dir
from core.fs_atomic import (
    ReentrantFileLock,
    accounts_lock_path,
    atomic_write_json as _fs_atomic_write_json,
)

logger = logging.getLogger("AntigravitySwitchHardening")

DEFAULT_STALE_SCOPE_CACHE_PATHS = (
    "~/.gemini/antigravity/oauth_scope_cache.json",
    "~/.gemini/antigravity/session_scope_cache.json",
    "~/.gemini/antigravity/user_scope_cache.json",
    "~/.gemini/antigravity/token_scope_cache.json",
    "~/.gemini/antigravity/antigravity_scope_cache.json",
    "~/.gemini/antigravity-cli/oauth_scope_cache.json",
)


def get_credential_user_scope_path() -> str:
    """返回当前平台的 Antigravity credential-user-scope 文件路径"""
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Antigravity/credential-user-scope")
    if sys.platform.startswith("linux"):
        return os.path.expanduser("~/.config/Antigravity/credential-user-scope")
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~/AppData/Roaming")
    return os.path.join(appdata, "Antigravity", "credential-user-scope")


def compute_credential_user_scope(google_sub: str) -> str:
    """按 Antigravity 2.37+ 规范计算 credential-user-scope: 'u' + sha256(sub)[:16]"""
    clean_sub = str(google_sub or "").strip()
    if not clean_sub:
        return ""
    digest = hashlib.sha256(clean_sub.encode("utf-8")).hexdigest()[:16]
    return f"u{digest}"


def sync_credential_user_scope(
    google_sub: str = "",
    scope_path: Optional[str] = None,
    remove_if_unknown: bool = False,
) -> bool:
    """
    原子同步 Antigravity 2.37+ `credential-user-scope` 文件，消除切号后的账号作用域错配。
    - 目录不存在时不凭空创建，安全跳过；
    - 已知 google_sub 时，在 macOS 或原文件已存在场景下原子写入 `u<sha256(sub)[:16]>`；
    - 未知 google_sub 且 remove_if_unknown=True 时删除残留旧账号文件，防止触发 aborted_auth_change。
    """
    target_path = scope_path or get_credential_user_scope_path()
    parent_dir = os.path.dirname(os.path.abspath(target_path))
    if not os.path.isdir(parent_dir):
        return False

    scope_val = compute_credential_user_scope(google_sub)
    if not scope_val:
        if remove_if_unknown and os.path.isfile(target_path):
            try:
                os.remove(target_path)
                logger.info(f"🧹 [credential-user-scope] 目标账号 sub 未知，已清理陈旧作用域文件避免登录错配: {target_path}")
                return True
            except Exception as exc:
                logger.warning(f"⚠️ 清理陈旧 credential-user-scope 失败: {exc}")
        return False

    if sys.platform != "darwin" and scope_path is None and not os.path.isfile(target_path):
        return False

    tmp_path: Optional[str] = None
    try:
        if os.path.isfile(target_path):
            with open(target_path, "r", encoding="utf-8", errors="ignore") as rf:
                if rf.read().strip() == scope_val:
                    return True
        tmp_path = f"{target_path}.tmp.{os.getpid()}.{time.time()}"
        with open(tmp_path, "w", encoding="utf-8") as wf:
            wf.write(scope_val)
            wf.flush()
            os.fsync(wf.fileno())
        os.replace(tmp_path, target_path)
        tmp_path = None
        try:
            os.chmod(target_path, 0o600)
        except Exception:
            pass
        logger.info(f"✅ [credential-user-scope] 已原子同步账号作用域: {target_path} -> {scope_val}")
        return True
    except Exception as exc:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        logger.warning(f"⚠️ 同步 credential-user-scope 失败 ({target_path}): {exc}")
        return False


def get_global_storage_dir() -> str:
    """返回当前平台的 Antigravity User/globalStorage 目录路径"""
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Antigravity/User/globalStorage")
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~/AppData/Roaming")
        return os.path.join(appdata, "Antigravity", "User", "globalStorage")
    return os.path.expanduser("~/.config/Antigravity/User/globalStorage")


def get_storage_json_path() -> str:
    """返回当前平台的 Antigravity storage.json 路径"""
    return os.path.join(get_global_storage_dir(), "storage.json")


def get_state_vscdb_path() -> str:
    """返回当前平台的 Antigravity state.vscdb 路径"""
    return os.path.join(get_global_storage_dir(), "state.vscdb")


def _atomic_write_json(file_path: str, data: Any, indent: int = 2) -> bool:
    """通过 core.fs_atomic.atomic_write_json 实现临时文件 + fsync + os.replace 原子写入 JSON"""
    try:
        parent = os.path.dirname(os.path.abspath(file_path))
        if not os.path.isdir(parent):
            return False
        _fs_atomic_write_json(
            file_path,
            data,
            mode=0o600,
            fsync=True,
            indent=indent,
            ensure_ascii=False,
        )
        return True
    except Exception as exc:
        logger.warning(f"原子写入 {file_path} 失败: {exc}")
        return False


def backup_sqlite_db(src_path: str, dst_path: str) -> bool:
    """使用 sqlite3.backup() 对 SQLite 数据库（如 state.vscdb）执行在线一致性快照备份。"""
    if not src_path or not os.path.isfile(src_path) or not dst_path:
        return False
    parent = os.path.dirname(os.path.abspath(dst_path))
    if parent:
        os.makedirs(parent, mode=0o700, exist_ok=True)
    tmp_dst = f"{dst_path}.tmp.{os.getpid()}.{time.time()}"
    src_conn: Optional[sqlite3.Connection] = None
    dst_conn: Optional[sqlite3.Connection] = None
    try:
        src_conn = sqlite3.connect(src_path, timeout=5.0)
        dst_conn = sqlite3.connect(tmp_dst, timeout=5.0)
        src_conn.backup(dst_conn)
        dst_conn.close()
        dst_conn = None
        src_conn.close()
        src_conn = None
        try:
            os.chmod(tmp_dst, 0o600)
        except OSError:
            pass
        with open(tmp_dst, "rb") as f_sync:
            os.fsync(f_sync.fileno())
        os.replace(tmp_dst, dst_path)
        return True
    except Exception as exc:
        logger.warning(f"sqlite3.backup 备份 {src_path} -> {dst_path} 失败: {exc}")
        if os.path.exists(tmp_dst):
            try:
                os.remove(tmp_dst)
            except OSError:
                pass
        return False
    finally:
        for conn in (dst_conn, src_conn):
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


def restore_sqlite_db_safe(
    backup_path: str,
    target_path: str,
    is_ide_running: Optional[Callable[[], bool]] = None,
) -> bool:
    """
    安全恢复 state.vscdb 备份：
    1. 确认目标文件无存活 IDE 写入；
    2. 清理同名 -wal / -shm 残留文件；
    3. 优先通过 sqlite3.backup() 将备份原子恢复至目标库。
    """
    if not backup_path or not os.path.isfile(backup_path) or not target_path:
        return False
    try:
        ide_active = bool(is_ide_running()) if is_ide_running is not None else bool(probe_language_server_pids())
    except Exception:
        ide_active = True
    if ide_active:
        logger.warning(f"⚠️ 检测到存活 IDE/language_server 正在运行，跳过回滚 {target_path} 以防损坏 SQLite")
        return False

    parent = os.path.dirname(os.path.abspath(target_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    for suffix in ("-wal", "-shm"):
        wal_path = f"{target_path}{suffix}"
        if os.path.exists(wal_path):
            try:
                os.remove(wal_path)
            except OSError as exc:
                logger.warning(f"清理 {wal_path} 失败: {exc}")

    src_conn: Optional[sqlite3.Connection] = None
    dst_conn: Optional[sqlite3.Connection] = None
    try:
        src_conn = sqlite3.connect(backup_path, timeout=5.0)
        dst_conn = sqlite3.connect(target_path, timeout=5.0)
        src_conn.backup(dst_conn)
        dst_conn.close()
        dst_conn = None
        src_conn.close()
        src_conn = None
        for suffix in ("-wal", "-shm"):
            wal_path = f"{target_path}{suffix}"
            if os.path.exists(wal_path):
                try:
                    os.remove(wal_path)
                except OSError:
                    pass
        return True
    except Exception as exc:
        logger.warning(f"sqlite3.backup 恢复 {target_path} 失败，尝试回退文件替换: {exc}")
        for conn in (dst_conn, src_conn):
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        src_conn = None
        dst_conn = None
        tmp_restore = f"{target_path}.restore.{os.getpid()}.{time.time()}"
        try:
            shutil.copy2(backup_path, tmp_restore)
            with open(tmp_restore, "rb") as f_sync:
                os.fsync(f_sync.fileno())
            os.replace(tmp_restore, target_path)
            for suffix in ("-wal", "-shm"):
                wal_path = f"{target_path}{suffix}"
                if os.path.exists(wal_path):
                    try:
                        os.remove(wal_path)
                    except OSError:
                        pass
            return True
        except Exception as copy_exc:
            logger.warning(f"回退文件恢复 {target_path} 失败: {copy_exc}")
            if os.path.exists(tmp_restore):
                try:
                    os.remove(tmp_restore)
                except OSError:
                    pass
            return False
    finally:
        for conn in (dst_conn, src_conn):
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


def _upsert_vscdb_items(vscdb_path: str, items: Dict[str, str], delete_keys: Optional[List[str]] = None) -> bool:
    """向 state.vscdb 的 ItemTable 原子写入键值并删除指定旧键"""
    if not vscdb_path or not os.path.isfile(vscdb_path):
        return False
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = sqlite3.connect(vscdb_path, timeout=5.0)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='ItemTable'")
        if cur.fetchone() is None:
            return False
        for key, val in items.items():
            cur.execute(
                "INSERT OR REPLACE INTO ItemTable (key, value) VALUES (?, ?)",
                (str(key), str(val)),
            )
        for dkey in (delete_keys or []):
            cur.execute("DELETE FROM ItemTable WHERE key = ?", (str(dkey),))
        conn.commit()
        return True
    except Exception as exc:
        logger.warning(f"更新 state.vscdb ({vscdb_path}) 失败: {exc}")
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def sync_state_vscdb_onboarding(
    email: str,
    vscdb_path: Optional[str] = None,
    service_machine_id: str = "",
    is_gcp_tos: bool = False,
) -> bool:
    """
    同步 state.vscdb 的免弹窗条款与引导状态键，并移除旧初始化键 jetskiStateSync.agentManagerInitState。
    若 state.vscdb 不存在则优雅跳过并返回 False。
    """
    target_vscdb = vscdb_path or get_state_vscdb_path()
    tos_str = "true" if is_gcp_tos else "false"
    items: Dict[str, str] = {
        "agy.onboarding.lastLoginUsername": str(email or ""),
        "agy.onboarding.lastLoginIsGcpTos": tos_str,
        "jetski.onboarding.lastLoginUsername": str(email or ""),
        "jetski.onboarding.lastLoginIsGcpTos": tos_str,
        "antigravityOnboarding": "true",
        "antigravityChangelog/lastVersion": "9.9.9",
    }
    if service_machine_id:
        items["storage.serviceMachineId"] = str(service_machine_id)
    return _upsert_vscdb_items(
        target_vscdb,
        items=items,
        delete_keys=["jetskiStateSync.agentManagerInitState"],
    )


def ensure_account_device_profile(acc: Dict[str, Any]) -> Dict[str, str]:
    """
    为账号生成并持久化独立设备遥测指纹 (machineId, macMachineId, devDeviceId, sqmId)。
    严格保留已有字段，绝不改动账号既有的 installation_id。
    """
    if not isinstance(acc, dict):
        return {}
    existing = acc.get("device_profile") if isinstance(acc.get("device_profile"), dict) else {}

    machine_id = str(existing.get("machineId") or acc.get("machineId") or "").strip()
    if not machine_id:
        machine_id = hashlib.sha256(uuid.uuid4().bytes).hexdigest()

    mac_machine_id = str(existing.get("macMachineId") or acc.get("macMachineId") or "").strip()
    if not mac_machine_id:
        mac_machine_id = hashlib.sha256(uuid.uuid4().bytes).hexdigest()

    dev_device_id = str(existing.get("devDeviceId") or acc.get("devDeviceId") or "").strip()
    if not dev_device_id:
        dev_device_id = str(uuid.uuid4())

    sqm_id = str(existing.get("sqmId") or acc.get("sqmId") or "").strip()
    if not sqm_id:
        sqm_id = f"{{{str(uuid.uuid4()).upper()}}}"

    profile: Dict[str, str] = {
        "machineId": machine_id,
        "macMachineId": mac_machine_id,
        "devDeviceId": dev_device_id,
        "sqmId": sqm_id,
    }
    acc["device_profile"] = profile
    return profile


def sync_device_profile_to_storage(
    profile: Dict[str, str],
    storage_path: Optional[str] = None,
    vscdb_path: Optional[str] = None,
) -> bool:
    """
    将账号设备指纹原子写入 storage.json (同时更新扁平与嵌套 telemetry.* 及 storage.serviceMachineId)，
    首次写入前自动备份原 storage.json，并同步 state.vscdb 的 storage.serviceMachineId。
    目标目录缺失时优雅跳过并返回 False。
    """
    if not isinstance(profile, dict):
        return False
    machine_id = str(profile.get("machineId") or "").strip()
    mac_machine_id = str(profile.get("macMachineId") or "").strip()
    dev_device_id = str(profile.get("devDeviceId") or "").strip()
    sqm_id = str(profile.get("sqmId") or "").strip()
    if not (machine_id and mac_machine_id and dev_device_id and sqm_id):
        return False

    target_storage = storage_path or get_storage_json_path()
    parent_dir = os.path.dirname(os.path.abspath(target_storage))
    if not os.path.isdir(parent_dir):
        return False

    if os.path.isfile(target_storage):
        backup_path = f"{target_storage}.bak"
        if not os.path.exists(backup_path):
            try:
                shutil.copy2(target_storage, backup_path)
            except Exception as exc:
                logger.warning(f"备份 storage.json 失败: {exc}")

    data: Dict[str, Any] = {}
    if os.path.isfile(target_storage):
        try:
            with open(target_storage, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if not isinstance(loaded, dict):
                logger.warning("现有 storage.json 顶层非对象，为保护原有窗口配置跳过覆盖写入")
                return False
            data = loaded
        except Exception as exc:
            logger.warning(f"读取现有 storage.json 异常，为保护原有窗口配置跳过覆盖写入: {exc}")
            return False

    service_machine_id = dev_device_id
    data["telemetry.machineId"] = machine_id
    data["telemetry.macMachineId"] = mac_machine_id
    data["telemetry.devDeviceId"] = dev_device_id
    data["telemetry.sqmId"] = sqm_id
    data["storage.serviceMachineId"] = service_machine_id

    nested_telemetry = data.get("telemetry")
    if not isinstance(nested_telemetry, dict):
        nested_telemetry = {}
    nested_telemetry["machineId"] = machine_id
    nested_telemetry["macMachineId"] = mac_machine_id
    nested_telemetry["devDeviceId"] = dev_device_id
    nested_telemetry["sqmId"] = sqm_id
    data["telemetry"] = nested_telemetry

    ok = _atomic_write_json(target_storage, data)
    if not ok:
        return False

    target_vscdb = (
        vscdb_path
        if vscdb_path is not None
        else (os.path.join(parent_dir, "state.vscdb") if storage_path else get_state_vscdb_path())
    )
    if os.path.isfile(target_vscdb):
        _upsert_vscdb_items(target_vscdb, items={"storage.serviceMachineId": service_machine_id})

    return True


def cleanup_stale_session_scope_caches(cache_paths: Optional[List[str]] = None) -> List[str]:
    """清理已知旧会话 scope 缓存文件，文件不存在时安全跳过"""
    candidates = cache_paths if cache_paths is not None else list(DEFAULT_STALE_SCOPE_CACHE_PATHS)
    removed: List[str] = []
    for raw_path in candidates:
        path = os.path.expanduser(raw_path)
        try:
            if os.path.isfile(path):
                os.remove(path)
                removed.append(path)
        except Exception as exc:
            logger.warning(f"清理旧会话缓存文件 {path} 失败: {exc}")
    return removed


def _probe_language_server_pids_procfs() -> Set[str]:
    """Linux 零子进程 /proc 扫描 language_server antigravity PID (~3ms，且严格校验 argv[0] 杜绝误匹配 shell)"""
    from core.ls_discovery import is_ssh_orphan_ls_pid
    found: Set[str] = set()
    my_pid = str(os.getpid())
    try:
        for ent in os.scandir("/proc"):
            name = ent.name
            if not name.isdigit() or name == my_pid:
                continue
            try:
                with open(f"/proc/{name}/cmdline", "rb") as fh:
                    raw = fh.read()
                if not raw:
                    continue
                argv0 = raw.split(b"\x00", 1)[0]
                exe_base = argv0.rsplit(b"/", 1)[-1]
                if b"language_server" not in exe_base:
                    continue
                if b"antigravity" not in raw:
                    continue
                if b"/.antigravity-hub-server/" in raw:
                    continue
                if not is_ssh_orphan_ls_pid(int(name)):
                    found.add(name)
            except OSError:
                continue
    except OSError:
        return set()
    return found


def probe_language_server_pids() -> Set[str]:
    """探测当前运行中的 language_server antigravity 进程 PID 集合 (排除自身 PID 与 Remote-SSH 孤儿进程)"""
    from core.ls_discovery import is_ssh_orphan_ls_pid
    if sys.platform.startswith("linux") and getattr(subprocess.run, "__module__", "") == "subprocess" and os.path.isdir("/proc"):
        return _probe_language_server_pids_procfs()
    my_pid = str(os.getpid())
    try:
        res = subprocess.run(
            ["pgrep", "-f", "language_server.*antigravity"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        return {
            tok.strip()
            for tok in (res.stdout or "").split()
            if tok.strip().isdigit()
            and tok.strip() != my_pid
            and not is_ssh_orphan_ls_pid(int(tok.strip()))
        }
    except Exception:
        return set()


def _pid_is_alive(pid_str: str) -> bool:
    """零子进程 OS 级 PID 存活探测 (~0.01ms，比 pgrep 快 6000x)"""
    try:
        pid_int = int(str(pid_str).strip())
        if pid_int <= 0:
            return False
        os.kill(pid_int, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return False


def wait_for_pids_exit(
    killed_pids: Set[str],
    timeout_sec: float = 1.2,
    poll_interval_sec: float = 0.02,
    pid_probe: Optional[Callable[[], Set[str]]] = None,
    max_checks: int = 40,
) -> bool:
    """有界确认被终止的旧 language_server PID 已退出，防止退出钩子与 Post-Kill 凭据补写竞态"""
    if not killed_pids:
        return True
    interval = max(0.005, float(poll_interval_sec))
    checks_limit = max(1, int(max_checks))
    deadline = time.monotonic() + max(0.0, float(timeout_sec))
    for idx in range(checks_limit):
        if pid_probe is not None:
            cur_pids = pid_probe()
            still_alive = bool(cur_pids & killed_pids)
        else:
            still_alive = any(_pid_is_alive(p) for p in killed_pids)
        if not still_alive:
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0 or idx + 1 >= checks_limit:
            return False
        time.sleep(min(interval, remaining))
    return False


def wait_for_new_language_server_pid(
    killed_pids: Set[str],
    timeout_sec: float = 8.0,
    poll_interval_sec: float = 0.08,
    pid_probe: Optional[Callable[[], Set[str]]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Optional[str]:
    """有界轮询确认新的 language_server PID 拉起，严格排除已被杀死的旧 PID"""
    probe = pid_probe or probe_language_server_pids
    deadline = time.monotonic() + max(0.0, float(timeout_sec))
    interval = max(0.03, float(poll_interval_sec))
    while True:
        if cancel_check is not None and cancel_check():
            return None
        cur_pids = probe()
        new_pids = cur_pids - killed_pids
        if new_pids:
            return sorted(new_pids)[0]
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        time.sleep(min(interval, remaining))


def build_macos_keychain_stdin_command(
    full_val: str,
    service: str = "gemini",
    account: str = "antigravity",
) -> str:
    """构造 macOS security -i 的标准输入指令，避免凭据出现在命令行 argv 中"""
    clean_service = str(service or "").strip()
    clean_account = str(account or "").strip()
    clean_val = str(full_val or "")
    forbidden = ("\n", "\r", '"', "\\", "\x00")
    if not clean_service or not clean_account:
        raise ValueError("Keychain service and account must be non-empty")
    for label, text in (("service", clean_service), ("account", clean_account), ("payload", clean_val)):
        if any(ch in text for ch in forbidden):
            raise ValueError(f"Keychain {label} contains unsupported control, backslash, or quote characters")
    return f'add-generic-password -U -s "{clean_service}" -a "{clean_account}" -w "{clean_val}"\n'


class _BaseProcessFileLock:
    """跨进程 flock 文件锁基类，运行时解析锁路径，超时关闭句柄且防止未获锁误解锁。"""

    LOCK_PATH: Optional[str] = None
    DEFAULT_LOCK_FILENAME: str = "process.lock"

    def __init__(
        self,
        lock_file: Optional[Union[str, float, int]] = None,
        timeout: float = 15.0,
    ) -> None:
        if isinstance(lock_file, (int, float)):
            timeout = float(lock_file)
            lock_file = None
        self._explicit_lock_file: Optional[str] = str(lock_file) if lock_file else None
        self.timeout: float = float(timeout)
        self.lock_file: str = self._resolve_lock_path()
        self.fd: Optional[int] = None
        self._acquired: bool = False

    def _resolve_lock_path(self) -> str:
        if self._explicit_lock_file:
            return os.path.expanduser(self._explicit_lock_file)
        if self.LOCK_PATH:
            return os.path.expanduser(self.LOCK_PATH)
        return os.path.join(get_hub_base_dir(), "locks", self.DEFAULT_LOCK_FILENAME)

    def _close_fd(self) -> None:
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            finally:
                self.fd = None

    def __enter__(self) -> "_BaseProcessFileLock":
        self.lock_file = self._resolve_lock_path()
        self._acquired = False
        parent_dir = os.path.dirname(os.path.abspath(self.lock_file))
        os.makedirs(parent_dir, mode=0o700, exist_ok=True)
        try:
            os.chmod(parent_dir, 0o700)
        except OSError:
            pass

        self.fd = os.open(self.lock_file, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            try:
                os.chmod(self.lock_file, 0o600)
            except OSError:
                pass
            deadline = time.monotonic() + max(0.0, self.timeout)
            while True:
                try:
                    fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self._acquired = True
                    return self
                except OSError as exc:
                    if exc.errno not in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                        raise
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._close_fd()
                    raise TimeoutError(
                        f"Timed out acquiring file lock {self.lock_file} after {self.timeout}s"
                    )
                time.sleep(min(0.02, remaining))
        except Exception:
            self._acquired = False
            self._close_fd()
            raise

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        if self.fd is not None:
            try:
                if self._acquired:
                    try:
                        fcntl.flock(self.fd, fcntl.LOCK_UN)
                    except OSError:
                        pass
            finally:
                self._acquired = False
                self._close_fd()
        return False


class KeychainFileLock(_BaseProcessFileLock):
    """统一跨进程 Keychain 互斥锁，默认路径按运行时 ANTIGRAVITY_HUB_DIR 动态解析。"""

    LOCK_PATH: Optional[str] = None
    DEFAULT_LOCK_FILENAME: str = "keychain.lock"


class HubAccountsFileLock(ReentrantFileLock):
    """跨进程可重入 accounts_hub.json 账本互斥锁，复用 core.fs_atomic.ReentrantFileLock 单一锁源。"""

    LOCK_PATH: Optional[str] = None
    DEFAULT_LOCK_FILENAME: str = "hub_accounts.lock"

    def __init__(
        self,
        lock_file: Optional[Union[str, float, int]] = None,
        timeout: float = 15.0,
        *,
        base_dir: Optional[str] = None,
        timeout_sec: Optional[float] = None,
    ) -> None:
        if isinstance(lock_file, (int, float)):
            timeout = float(lock_file)
            lock_file = None
        eff_timeout = float(timeout_sec) if timeout_sec is not None else float(timeout)
        if lock_file:
            resolved = os.path.expanduser(str(lock_file))
        elif self.LOCK_PATH:
            resolved = os.path.expanduser(self.LOCK_PATH)
        else:
            resolved = accounts_lock_path(get_hub_base_dir(base_dir))
        super().__init__(resolved, timeout_sec=eff_timeout)
        self.lock_file: str = self.lock_path
        self.timeout: float = self.timeout_sec


class SwitchStateStore:
    """纯脱敏切号状态机持久化存储，仅记录可观测元数据，不保存任何凭据或令牌。"""

    STATE_IDLE = "IDLE"
    STATE_SWITCHING = "SWITCHING"
    STATE_COMMITTED = "COMMITTED"
    STATE_DEGRADED = "DEGRADED"
    STATE_ROLLED_BACK = "ROLLED_BACK"
    VALID_STATES = (
        STATE_IDLE,
        STATE_SWITCHING,
        STATE_COMMITTED,
        STATE_DEGRADED,
        STATE_ROLLED_BACK,
    )
    ALLOWED_FIELDS = (
        "switch_epoch",
        "switch_id",
        "state",
        "prev_email",
        "target_email",
        "old_ls_pids",
        "pid",
        "started_at",
        "deadline_ts",
        "last_error",
        "updated_at",
    )

    def __init__(self, base_dir: Optional[str] = None, lock_timeout: float = 5.0) -> None:
        self._base_dir: Optional[str] = str(base_dir) if base_dir else None
        self.lock_timeout: float = float(lock_timeout)

    def _hub_dir(self) -> str:
        return get_hub_base_dir(self._base_dir)

    @property
    def state_file(self) -> str:
        return os.path.join(self._hub_dir(), "switch_state.json")

    @property
    def lock_file(self) -> str:
        return os.path.join(self._hub_dir(), "locks", "switch_state.lock")

    def _default_state(self) -> Dict[str, Any]:
        return {
            "switch_epoch": 0,
            "switch_id": "",
            "state": self.STATE_IDLE,
            "prev_email": "",
            "target_email": "",
            "old_ls_pids": [],
            "pid": 0,
            "started_at": 0.0,
            "deadline_ts": 0.0,
            "last_error": "",
            "updated_at": 0.0,
        }

    def _sanitize(self, raw: Any) -> Dict[str, Any]:
        base = self._default_state()
        if not isinstance(raw, dict):
            return base
        state_val = str(raw.get("state") or self.STATE_IDLE)
        if state_val not in self.VALID_STATES:
            state_val = self.STATE_IDLE
        raw_pids = raw.get("old_ls_pids")
        clean_pids: List[str] = []
        if isinstance(raw_pids, (list, tuple, set)):
            for item in raw_pids:
                s = str(item or "").strip()
                if s:
                    clean_pids.append(s)
        return {
            "switch_epoch": int(raw.get("switch_epoch") or 0),
            "switch_id": str(raw.get("switch_id") or ""),
            "state": state_val,
            "prev_email": str(raw.get("prev_email") or ""),
            "target_email": str(raw.get("target_email") or ""),
            "old_ls_pids": clean_pids,
            "pid": int(raw.get("pid") or 0),
            "started_at": float(raw.get("started_at") or 0.0),
            "deadline_ts": float(raw.get("deadline_ts") or 0.0),
            "last_error": str(raw.get("last_error") or "")[:500],
            "updated_at": float(raw.get("updated_at") or 0.0),
        }

    def _read_unlocked(self) -> Dict[str, Any]:
        path = self.state_file
        if not os.path.isfile(path):
            return self._default_state()
        try:
            with open(path, "r", encoding="utf-8") as rf:
                return self._sanitize(json.load(rf))
        except Exception:
            return self._default_state()

    def _write_unlocked(self, record: Dict[str, Any]) -> None:
        clean = self._sanitize(record)
        path = self.state_file
        parent_dir = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent_dir, mode=0o700, exist_ok=True)
        _fs_atomic_write_json(path, clean, mode=0o600, fsync=True, indent=2, ensure_ascii=False)

    def _lock(self) -> _BaseProcessFileLock:
        return _BaseProcessFileLock(lock_file=self.lock_file, timeout=self.lock_timeout)

    def read_state(self) -> Dict[str, Any]:
        """读取当前脱敏切号状态。"""
        with self._lock():
            return self._read_unlocked()

    def _is_switching_unlocked(self, state: Dict[str, Any], now_ts: Optional[float] = None) -> bool:
        if state.get("state") != self.STATE_SWITCHING:
            return False
        now = time.time() if now_ts is None else float(now_ts)
        deadline = float(state.get("deadline_ts") or 0.0)
        if now > deadline:
            return False
        owner_pid = int(state.get("pid") or 0)
        return owner_pid > 0 and _pid_is_alive(str(owner_pid))

    def begin_switch(
        self,
        prev_email: str,
        target_email: str,
        old_ls_pids: Iterable[Any] = (),
        ttl_sec: float = 30.0,
        allow_override: bool = False,
    ) -> Dict[str, Any]:
        """开启新一轮切号事务，检查活跃切换防并发重入，单调递增 switch_epoch 并记录当前 PID 与截止时间。"""
        with self._lock():
            cur = self._read_unlocked()
            now = time.time()
            if self._is_switching_unlocked(cur, now_ts=now):
                cur_pid = int(cur.get("pid") or 0)
                if (cur_pid != os.getpid()) or (not allow_override):
                    raise RuntimeError(
                        f"Switch already in progress (epoch={cur.get('switch_epoch')}, pid={cur_pid})"
                    )
            next_epoch = int(cur.get("switch_epoch") or 0) + 1
            record = self._sanitize(
                {
                    "switch_epoch": next_epoch,
                    "switch_id": uuid.uuid4().hex[:16],
                    "state": self.STATE_SWITCHING,
                    "prev_email": str(prev_email or ""),
                    "target_email": str(target_email or ""),
                    "old_ls_pids": list(old_ls_pids or ()),
                    "pid": os.getpid(),
                    "started_at": now,
                    "deadline_ts": now + max(1.0, float(ttl_sec)),
                    "last_error": "",
                    "updated_at": now,
                }
            )
            self._write_unlocked(record)
            return record

    def _transition(
        self,
        switch_epoch: int,
        new_state: str,
        error: str = "",
        switch_id: str = "",
    ) -> bool:
        with self._lock():
            cur = self._read_unlocked()
            if int(cur.get("switch_epoch") or 0) != int(switch_epoch):
                return False
            if switch_id and str(cur.get("switch_id") or "") != str(switch_id):
                return False
            cur["state"] = new_state
            cur["last_error"] = str(error or "")[:500]
            cur["updated_at"] = time.time()
            self._write_unlocked(cur)
            return True

    def commit_switch(self, switch_epoch: int, switch_id: str = "") -> bool:
        """按 epoch 与可选 switch_id 执行 CAS 提交。"""
        return self._transition(switch_epoch, self.STATE_COMMITTED, error="", switch_id=switch_id)

    def rollback_switch(self, switch_epoch: int, error: str = "", switch_id: str = "") -> bool:
        """按 epoch 与可选 switch_id 执行 CAS 回滚标记。"""
        return self._transition(switch_epoch, self.STATE_ROLLED_BACK, error=error, switch_id=switch_id)

    def mark_degraded(self, switch_epoch: int, error: str = "", switch_id: str = "") -> bool:
        """按 epoch 与可选 switch_id 执行 CAS 降级标记。"""
        return self._transition(switch_epoch, self.STATE_DEGRADED, error=error, switch_id=switch_id)

    def is_switching(self, now_ts: Optional[float] = None) -> bool:
        """判断当前是否处于有效切号窗口内（未超期且持锁进程存活）。"""
        state = self.read_state()
        if state.get("state") != self.STATE_SWITCHING:
            return False
        now = time.time() if now_ts is None else float(now_ts)
        deadline = float(state.get("deadline_ts") or 0.0)
        if now > deadline:
            return False
        owner_pid = int(state.get("pid") or 0)
        return owner_pid > 0 and _pid_is_alive(str(owner_pid))

    def recover_stale_switching_on_startup(self) -> Optional[Dict[str, Any]]:
        """启动巡检：若残留 SWITCHING 且进程已死或超期，则标记 ROLLED_BACK 并返回记录。"""
        with self._lock():
            cur = self._read_unlocked()
            if cur.get("state") != self.STATE_SWITCHING:
                return None
            now = time.time()
            owner_pid = int(cur.get("pid") or 0)
            pid_dead = owner_pid <= 0 or not _pid_is_alive(str(owner_pid))
            expired = now > float(cur.get("deadline_ts") or 0.0)
            if not (pid_dead or expired):
                return None
            cur["state"] = self.STATE_ROLLED_BACK
            cur["last_error"] = "stale_switching_recovered_on_startup"
            cur["updated_at"] = now
            self._write_unlocked(cur)
            return cur
