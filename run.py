#!/usr/bin/env python3
"""
AI Nexus - 跨平台 AI 协作中枢
===============================
统一管理多个 AI 平台的项目上下文、任务和交接流程。

用法:
  python run.py                    # 启动 Web 仪表盘 (默认端口 9800)
  python run.py --port 8080        # 指定端口
  python run.py --mcp              # 以 MCP 服务器模式启动 (stdio)
  python run.py --no-browser       # 不自动打开浏览器
"""

import argparse
import os
import sys
import threading
import webbrowser


ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA = os.path.join(ROOT, "data")


def main():
    parser = argparse.ArgumentParser(
        description="AI Nexus - 跨平台 AI 协作中枢",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py                     启动 Web 仪表盘
  python run.py --port 8080         使用端口 8080
  python run.py --mcp               以 MCP 模式启动 (用于 Cursor/反重力 集成)
  python run.py --data-dir ./mydata 指定数据存储目录
        """,
    )
    parser.add_argument(
        "--port",
        type=int,
        default=9800,
        help="HTTP 服务端口 (默认: 9800)",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="以 MCP 服务器模式启动 (通过 stdio 通信，用于 Cursor/反重力 集成)",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default=DEFAULT_DATA,
        help="数据存储目录 (默认: 项目目录下的 data，与启动位置无关)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="启动时不自动打开浏览器",
    )
    parser.add_argument(
        "--install-mcp",
        action="store_true",
        help="把 AI Nexus 注册到 Cursor / Codex / 反重力 的 MCP 配置 (先预览，加 --yes 才真正写入)",
    )
    parser.add_argument("--yes", action="store_true", help="配合 --install-mcp：确认写入")
    args = parser.parse_args()

    if args.install_mcp:
        import json
        sys.path.insert(0, ROOT)
        from nexus.sync import install_mcp

        res = install_mcp(os.path.join(ROOT, "run.py"), args.data_dir, dry_run=not args.yes)
        print(("【预览模式，未写入任何文件；确认无误后加 --yes 执行】" if res["dry_run"] else "【已写入】"))
        for name, r in res["targets"].items():
            print(f"  {name:12s} {r['action']:10s} {r['path']}  {r.get('note','')}")
            if r.get("backup"):
                print(f"               已备份原文件 -> {r['backup']}")
        return

    # 确保项目根目录在 sys.path 中
    project_root = os.path.dirname(os.path.abspath(__file__))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    # 设置数据目录环境变量
    os.environ["NEXUS_DATA_DIR"] = os.path.abspath(args.data_dir)

    if args.mcp:
        # ---- MCP 服务器模式 ----
        try:
            from nexus.mcp_bridge import run_mcp_server

            print("[ai-nexus] MCP server starting...", file=sys.stderr)
            run_mcp_server(args.data_dir)
        except ImportError as e:
            print(f"❌ MCP 模式需要安装 mcp 包: pip install mcp", file=sys.stderr)
            print(f"   错误详情: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        # ---- Web 仪表盘模式 ----
        try:
            from nexus.server import create_app
        except ImportError as e:
            print(f"❌ 需要安装依赖: pip install -r requirements.txt", file=sys.stderr)
            print(f"   错误详情: {e}", file=sys.stderr)
            sys.exit(1)

        # 已经在运行了？直接打开浏览器，不再重复启动
        import socket
        with socket.socket() as _s:
            _s.settimeout(0.5)
            if _s.connect_ex(("127.0.0.1", args.port)) == 0:
                print(f"AI Nexus 已在运行: http://localhost:{args.port}")
                if not args.no_browser:
                    webbrowser.open(f"http://localhost:{args.port}")
                return

        app = create_app(args.data_dir)

        if not args.no_browser:

            def open_browser():
                import time

                time.sleep(1.5)
                webbrowser.open(f"http://localhost:{args.port}")

            threading.Thread(target=open_browser, daemon=True).start()

        banner = f"""
╔════════════════════════════════════════════════════╗
║                                                    ║
║           🌐  AI Nexus 已启动                      ║
║           跨平台 AI 协作中枢                        ║
║                                                    ║
║   Dashboard:  http://localhost:{args.port:<5}              ║
║   REST API:   http://localhost:{args.port:<5}/api          ║
║                                                    ║
║   MCP 模式:   python run.py --mcp                  ║
║   按 Ctrl+C 停止服务                                ║
║                                                    ║
╚════════════════════════════════════════════════════╝
"""
        print(banner)
        app.run(host="127.0.0.1", port=args.port, debug=False)  # 仅本机访问，避免局域网暴露


if __name__ == "__main__":
    main()
