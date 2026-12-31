# Codex Chat Manager

**Codex Chat Manager** is a small, local-first app for browsing, searching, exporting, backing up, importing, and restoring Codex chat sessions. It reads the JSONL files in your Codex home folder and does not need third-party Python packages.

The command line is written for Python 3.10 or newer. The optional desktop app uses Tkinter. Resuming a chat also requires the Codex CLI to be installed and available on `PATH`.

## Features

- List and search local sessions, then inspect their messages.
- Resume a session in a terminal (Linux, macOS, and Windows).
- Export a session as Markdown or JSONL and back up sessions with `history.jsonl`.
- Import JSONL session files into Codex under `sessions/imported/`.
- Move sessions to the manager's local trash and restore them later.
- Use the graphical interface when Tkinter is available.

## Quick start

```bash
git clone https://github.com/TheVTSonly/Codex-Chat-Manager.git
cd Codex-Chat-Manager
python3 codex_chat_manager.py --help
python3 codex_chat_manager.py list
python3 codex_chat_manager.py gui
```

On Linux, if Tkinter is missing, install the Tkinter package provided by your distribution. On Windows, use `py` in place of `python3` if needed. No install step or dependency file is required for the CLI.

## Compatibility and testing

This project has only been manually tested on Ubuntu Linux. macOS and Windows support has not been verified. GitHub Actions runs cross-platform CLI smoke checks. A separate integration workflow runs on a self-hosted Linux runner for pushes, pull requests, or manual dispatch; it uses synthetic session files, an isolated temporary home, and a fake Codex executable. The integration tests use only Python's standard library and do not test the graphical interface. Since repository code runs on that machine, use a dedicated runner with no personal files or credentials.

## Desktop releases

Pushing a version tag triggers GitHub Actions to build and publish these assets:

- Linux x86_64 AppImage.
- macOS app bundles for Apple Silicon and Intel, packaged as ZIP files.
- Windows x86_64 executable.

On Linux, the AppImage opens the graphical interface when launched without arguments. Make it executable if needed, then run it:

```bash
chmod +x CodexChatManager-x86_64.AppImage
./CodexChatManager-x86_64.AppImage
```

On macOS, download the ZIP for Apple Silicon or Intel, extract it, then open `CodexChatManager.app`. On Windows, download and run `CodexChatManager.exe`.

The Codex CLI must still be installed separately to resume sessions. App exports, backups, and trash are stored under `${XDG_DATA_HOME:-~/.local/share}/codex-chat-manager/` when running the Linux AppImage. The macOS and Windows builds are currently unsigned, so those operating systems may show a security confirmation before first launch.

## Commands

```text
list [-n COUNT] [-q TEXT]        List sessions
search TEXT [--all]              Search messages
show SESSION [--role ROLE]       Print a session
resume SESSION                   Resume a session in a terminal
export SESSION [-f FORMAT]       Export Markdown (default) or JSONL
import FILE.jsonl                Copy a session into Codex sessions
backup [-o DIRECTORY]            Back up sessions and history.jsonl
delete SESSION                   Move a session to the manager trash
restore FILE                     Restore a session from the manager trash
empty-trash                      Permanently empty the manager trash
gui                              Open the Tkinter interface
```

Use `--codex-home PATH` before the command to select another Codex home folder. Otherwise the app uses `CODEX_HOME`, then `~/.codex`.

Examples:

```bash
python3 codex_chat_manager.py --codex-home /path/to/.codex list
python3 codex_chat_manager.py export 019f1295 --format markdown
python3 codex_chat_manager.py import ./shared-session.jsonl
python3 codex_chat_manager.py restore 2026-06-29_10-53_019f1295
```

Exports go to `exports/` and backups to `backups/` by default. Import copies the chosen file; it leaves the original in place. Delete moves a session into this app's `trash/` directory, and restore puts it back under the configured Codex home. Existing sessions are never overwritten during restore. Permanent deletion requires confirmation unless `--yes` is passed.

## Privacy

Session files can contain private conversation content, paths, and code. Keep exports and backups private. The app runs locally and does not upload session data.

## Contributing

Issues and pull requests are welcome. Updates may be made from time to time, but ongoing maintenance is not guaranteed. Pull requests that improve the project, preserve existing behavior, and stay aligned with its core purpose will be accepted. Keep changes compatible with Python 3.10+, avoid unnecessary runtime dependencies, and do not commit personal session files, exports, backups, or local configuration. See [CONTRIBUTING](CONTRIBUTING.md) for details.

## License

This project is released under the MIT License. See [LICENSE](LICENSE) for details.
