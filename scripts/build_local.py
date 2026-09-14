from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def artifact_name() -> str:
    system = {"Linux": "linux", "Windows": "windows", "Darwin": "macos"}.get(platform.system())
    if system is None:
        raise RuntimeError(f"Unsupported build platform: {platform.system()}")
    machine = platform.machine().lower().replace("amd64", "x86_64").replace("aarch64", "arm64")
    suffix = ".exe" if system == "windows" else ""
    return f"ucas-sign-in-{system}-{machine}{suffix}"


def main() -> int:
    if not (ROOT / "static" / "index.html").is_file():
        print("Missing static/index.html.", file=sys.stderr)
        return 1

    name = artifact_name()
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name",
        name.removesuffix(".exe"),
        "--add-data",
        f"static{';' if sys.platform == 'win32' else ':'}static",
        "launcher.py",
    ]
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)
    print(f"Executable created: {ROOT / 'dist' / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
