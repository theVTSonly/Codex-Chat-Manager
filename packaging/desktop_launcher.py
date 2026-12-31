"""Entry point used by the macOS and Windows desktop bundles."""

from __future__ import annotations

import os
import sys
from pathlib import Path


if sys.platform == "darwin":
    data_root = Path.home() / "Library" / "Application Support"
elif os.name == "nt":
    data_root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
else:
    data_root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
os.environ.setdefault("CODEX_CHAT_MANAGER_DATA_DIR", str(data_root / "CodexChatManager"))

bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
icon_path = bundle_root / "assets" / "codex-chat-manager.png"
if icon_path.is_file():
    os.environ.setdefault("CODEX_CHAT_MANAGER_ICON", str(icon_path))

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from codex_chat_manager import main


if __name__ == "__main__":
    raise SystemExit(main(["gui"]))
