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
from typing import Any, Callable, Dict, List, Optional, Set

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

    try:
        if os.path.isfile(target_path):
            with open(target_path, "r", encoding="utf-8", errors="ignore") as rf:
                if rf.read().strip() == scope_val:
                    return True
        tmp_path = f"{target_path}.tmp.{os.getpid()}.{time.time()}"
        with open(tmp_path, "w", encoding="utf-8") as wf:
            wf.write(scope_val)
        os.replace(tmp_path, target_path)
        try:
            os.chmod(target_path, 0o600)
        except Exception:
            pass
        logger.info(f"✅ [credential-user-scope] 已原子同步账号作用域: {target_path} -> {scope_val}")
        return True
    except Exception as exc:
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
    """通过临时文件 + fsync + os.replace 原子写入 JSON"""
    try:
        parent = os.path.dirname(os.path.abspath(file_path))
        if not os.path.isdir(parent):
            return False
        tmp_path = f"{file_path}.tmp.{os.getpid()}.{time.time()}"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, file_path)
        return True
    except Exception as exc:
        logger.warning(f"原子写入 {file_path} 失败: {exc}")
        return False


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
    """探测当前运行中的 language_server antigravity 进程 PID 集合 (排除 Remote-SSH 孤儿进程)"""
    from core.ls_discovery import is_ssh_orphan_ls_pid
    if sys.platform.startswith("linux") and getattr(subprocess.run, "__module__", "") == "subprocess" and os.path.isdir("/proc"):
        return _probe_language_server_pids_procfs()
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
            if tok.strip().isdigit() and not is_ssh_orphan_ls_pid(int(tok.strip()))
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
