from __future__ import annotations

import argparse
import logging
import sys
import webbrowser
from pathlib import Path

from local_app.server import LocalAppServer, create_handler


def application_root() -> Path:
    bundle_root = getattr(sys, "_MEIPASS", None)
    return Path(bundle_root) if bundle_root else Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="在本机启动 UCAS Course Sign in")
    parser.add_argument("--port", type=int, default=0, help="本地端口；默认自动选择")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    args = parser.parse_args()

    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0 到 65535 之间")

    static_root = application_root() / "static"
    if not (static_root / "index.html").is_file():
        print("未找到前端静态文件 static/index.html。", file=sys.stderr)
        return 1

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = LocalAppServer(("127.0.0.1", args.port), create_handler(static_root))
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"UCAS Course Sign in 已启动：{url}")
    print("账号和密码仅在本机内存中处理。按 Ctrl+C 退出。")

    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\n正在关闭本地服务...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
