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

This project has only been manually tested on Ubuntu Linux. macOS and Windows support has not been verified. The GitHub Actions workflow is provided as a basic cross-platform CLI check, but passing that check does not guarantee that the graphical interface or terminal launching works on every system.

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

Issues and pull requests are welcome. Updates may be made from time to time, but ongoing maintenance is not guaranteed. Pull requests are considered as time allows; submitting one does not guarantee review, acceptance, or merge. Keep changes compatible with Python 3.10+, avoid unnecessary runtime dependencies, and do not commit personal session files, exports, backups, or local configuration.

## License

This project is released under the MIT License. See [LICENSE](LICENSE) for details.
