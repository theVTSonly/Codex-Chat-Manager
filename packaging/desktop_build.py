"""Build the native desktop bundle for the current macOS or Windows runner."""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "desktop"
DIST = ROOT / "dist"
ICON = ROOT / "packaging" / "appimage" / "codex-chat-manager.png"
LAUNCHER = ROOT / "packaging" / "desktop_launcher.py"


def build() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    DIST.mkdir(parents=True, exist_ok=True)
    system = platform.system()
    separator = ";" if system == "Windows" else ":"
    name = "CodexChatManager"
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        name,
        "--add-data",
        f"{ICON}{separator}assets",
        "--distpath",
        str(DIST),
        "--workpath",
        str(BUILD / "work"),
        "--specpath",
        str(BUILD),
    ]

    if system == "Darwin":
        command.append("--onedir")
    elif system == "Windows":
        command.append("--onefile")
    else:
        raise SystemExit(f"Unsupported desktop build platform: {system}")

    command.append(str(LAUNCHER))
    subprocess.run(command, cwd=ROOT, check=True)

    if system == "Darwin":
        architecture = "arm64" if platform.machine() == "arm64" else "x86_64"
        app_bundle = DIST / f"{name}.app"
        archive = DIST / f"CodexChatManager-macos-{architecture}.zip"
        if archive.exists():
            archive.unlink()
        subprocess.run(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app_bundle), str(archive)],
            check=True,
        )
        print(f"Built {archive}")
    else:
        executable = DIST / f"{name}.exe"
        print(f"Built {executable}")


if __name__ == "__main__":
    build()
