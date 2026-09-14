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
    parser = argparse.ArgumentParser(description="Start UCAS Course Sign in locally")
    parser.add_argument("--port", type=int, default=0, help="Local port; selects a free port by default")
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser after startup")
    args = parser.parse_args()

    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")

    static_root = application_root() / "static"
    if not (static_root / "index.html").is_file():
        print("Frontend file static/index.html was not found.", file=sys.stderr)
        return 1

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = LocalAppServer(("127.0.0.1", args.port), create_handler(static_root))
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"UCAS Course Sign in is running at {url}")
    print("Credentials are processed only in local memory. Press Ctrl+C to stop.")

    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping the local server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
