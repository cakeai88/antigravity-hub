#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
start_hub.py - Antigravity Hub 一键启动入口
===========================================
支持一键拉起 Neo-Brutalism + HTMX 高密管理看板与后台配额看门狗守护。

用法:
    python3 start_hub.py [--port 18088] [--data-dir ~/.antigravity_hub] [--no-rotator] [--open-browser]
"""

import os
import sys
import time
import signal
import argparse
import threading
import logging
import webbrowser

# 将当前目录加入模块搜索路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hub.server import run_server
from core.rotator import AntigravityQuotaRotator
from core.switcher import BASE_DATA_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [AntigravityHub] %(message)s"
)
logger = logging.getLogger("AntigravityHub")


def _raise_nofile_limit(target: int = 8192) -> None:
    """Raise POSIX RLIMIT_NOFILE soft limit so macOS LaunchAgent's 256-FD default never exhausts sockets."""
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        if soft >= target:
            return
        new_soft = target if hard == resource.RLIM_INFINITY else min(target, hard)
        if new_soft > soft:
            resource.setrlimit(resource.RLIMIT_NOFILE, (new_soft, hard))
            logger.info(f"📈 已提升进程文件描述符软上限 (RLIMIT_NOFILE): {soft} -> {new_soft}")
    except Exception as _rl_err:
        logger.debug(f"提升 RLIMIT_NOFILE 跳过: {_rl_err}")


def main():
    _raise_nofile_limit(8192)
    parser = argparse.ArgumentParser(description="Antigravity Hub 一键启动器")
    parser.add_argument("--port", type=int, default=18088, help="Web 看板监听端口 (默认: 18088)")
    parser.add_argument("--data-dir", type=str, default=BASE_DATA_DIR, help="数据存储目录 (默认: ~/.antigravity_hub)")
    parser.add_argument("--no-rotator", action="store_true", help="不启动后台配额看门狗守护线程")
    parser.add_argument("--open-browser", action="store_true", help="启动后自动打开浏览器访问看板")
    parser.add_argument("--export", dest="export_file", type=str, help="导出全量账号备份到指定 JSON 文件并退出")
    parser.add_argument("--import", dest="import_file", type=str, help="从指定 JSON 文件导入账号并退出")
    parser.add_argument("--sync-active", action="store_true", help="从当前系统钥匙串/IDE吸纳活跃账号并退出")
    args = parser.parse_args()

    os.environ["ANTIGRAVITY_HUB_DIR"] = os.path.abspath(os.path.expanduser(args.data_dir))
    os.makedirs(os.environ["ANTIGRAVITY_HUB_DIR"], exist_ok=True)
    hub_accounts_file = os.path.join(os.environ["ANTIGRAVITY_HUB_DIR"], "data", "accounts_hub.json")

    # CLI 独立操作模式
    if args.export_file:
        from hub.importer import export_accounts_backup
        import json
        data = export_accounts_backup(hub_accounts_file)
        with open(args.export_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"✅ 账号数据已成功导出至: {args.export_file} (包含 {len(data.get('accounts', {}))} 个账号)")
        sys.exit(0)

    if args.import_file:
        from hub.importer import import_accounts_payload
        if not os.path.exists(args.import_file):
            print(f"❌ 导入文件不存在: {args.import_file}")
            sys.exit(1)
        with open(args.import_file, "r", encoding="utf-8") as f:
            content = f.read()
        ok, added, updated, msg = import_accounts_payload(content, accounts_file=hub_accounts_file)
        print(f"{'✅' if ok else '❌'} {msg}")
        sys.exit(0 if ok else 1)

    if args.sync_active:
        from hub.importer import ingest_system_keychain_or_creds
        ok, email, msg = ingest_system_keychain_or_creds(accounts_file=hub_accounts_file)
        print(f"{'✅' if ok else '❌'} {msg}")
        sys.exit(0 if ok else 1)

    banner = """
    ╔═══════════════════════════════════════════════════════════╗
    ║                                                           ║
    ║               🚀  A N T I G R A V I T Y  H U B            ║
    ║             多账号无感轮换 · 零风控配额看门狗守护中枢             ║
    ║                                                           ║
    ╚═══════════════════════════════════════════════════════════╝
    """
    print(banner)
    logger.info(f"📁 数据存储基准目录: {os.environ['ANTIGRAVITY_HUB_DIR']}")

    # 0.5 按设置状态初始化局域网/虚拟局域网多机防撞号信标（默认关闭，零端口零发包）
    try:
        from hub.server import sync_fleet_runtime_from_settings
        sync_fleet_runtime_from_settings()
    except Exception as _fg_err:
        logger.debug(f"多机防撞号初始化跳过: {_fg_err}")

    # 1. 启动后台配额看门狗 (可选)
    if not args.no_rotator:
        rotator = AntigravityQuotaRotator(check_interval=10, data_dir=os.environ["ANTIGRAVITY_HUB_DIR"])
        try:
            import hub.server as _hub_server_mod
            if hasattr(_hub_server_mod, "set_shared_rotator"):
                _hub_server_mod.set_shared_rotator(rotator)
        except Exception as _sr_err:
            logger.debug(f"注入共享轮换器跳过: {_sr_err}")

        t_rot = threading.Thread(target=rotator.run_daemon, daemon=True)
        t_rot.start()
        logger.info("🛡️ 后台 5 小时配额看门狗守护线程已成功就绪")

    # 2. 自动打开浏览器
    if args.open_browser:
        def open_browser():
            time.sleep(1.0)
            url = f"http://127.0.0.1:{args.port}"
            logger.info(f"🌐 正在自动打开浏览器: {url}")
            webbrowser.open(url)

        threading.Thread(target=open_browser, daemon=True).start()

    def _handle_exit_signal(signum, _frame):
        logger.info(f"🛑 收到退出信号 ({signum})，立即终止 Hub 服务及全部后台守护/预热线程...")
        os._exit(0)

    signal.signal(signal.SIGTERM, _handle_exit_signal)
    signal.signal(signal.SIGINT, _handle_exit_signal)

    # 3. 启动 Web 控制台
    logger.info(f"🌟 Web 管理看板启动中: http://127.0.0.1:{args.port}")
    run_server(port=args.port)


if __name__ == "__main__":
    main()
