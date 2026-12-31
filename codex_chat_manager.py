#!/usr/bin/env python3
"""Manage local Codex chat sessions.

This tool reads Codex JSONL session files from ~/.codex and provides a small
CLI plus an optional Tkinter GUI. It avoids destructive operations by design.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shlex
import subprocess
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("CODEX_CHAT_MANAGER_DATA_DIR", APP_DIR)).expanduser()
DEFAULT_CODEX_HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
BACKUP_DIR = DATA_DIR / "backups"
EXPORT_DIR = DATA_DIR / "exports"
TRASH_DIR = DATA_DIR / "trash"


@dataclass
class Message:
    timestamp: str
    role: str
    text: str


@dataclass
class Session:
    session_id: str
    timestamp: str
    cwd: str
    source: str
    path: Path
    first_user_text: str
    messages: list[Message]

    @property
    def title(self) -> str:
        text = " ".join(self.first_user_text.split())
        return text[:90] + ("..." if len(text) > 90 else "")


INTERNAL_PREFIXES = (
    "<environment_context>",
    "<collaboration_mode>",
    "<skills_instructions>",
    "<permissions instructions>",
)


def codex_home(value: str | None = None) -> Path:
    return Path(value).expanduser() if value else DEFAULT_CODEX_HOME


def session_files(home: Path) -> list[Path]:
    sessions_dir = home / "sessions"
    if not sessions_dir.exists():
        return []
    return sorted(sessions_dir.rglob("*.jsonl"), reverse=True)


def read_jsonl(path: Path) -> Iterable[dict]:
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"Warning: invalid JSON in {path}:{line_no}: {exc}", file=sys.stderr)


def content_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    chunks: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        text = item.get("text")
        if isinstance(text, str):
            chunks.append(text)
    return "\n".join(chunks).strip()


def is_internal_context(text: str) -> bool:
    stripped = text.lstrip()
    return any(stripped.startswith(prefix) for prefix in INTERNAL_PREFIXES)


def extract_messages(path: Path) -> tuple[dict, list[Message]]:
    meta: dict = {}
    messages: list[Message] = []
    current_ts = ""

    for record in read_jsonl(path):
        timestamp = str(record.get("timestamp") or current_ts)
        if timestamp:
            current_ts = timestamp

        if record.get("type") == "session_meta" and isinstance(record.get("payload"), dict):
            meta = record["payload"]
            continue

        payload = record.get("payload")
        if not isinstance(payload, dict) or payload.get("type") != "message":
            continue

        role = str(payload.get("role") or "unknown")
        text = content_text(payload.get("content"))
        if text and not is_internal_context(text):
            messages.append(Message(timestamp=timestamp, role=role, text=text))

    return meta, messages


def load_sessions(home: Path) -> list[Session]:
    sessions: list[Session] = []
    for path in session_files(home):
        meta, messages = extract_messages(path)
        session_id = str(meta.get("session_id") or meta.get("id") or path.stem)
        first_user = next((message.text for message in messages if message.role == "user"), "")
        timestamp = str(meta.get("timestamp") or (messages[0].timestamp if messages else ""))
        sessions.append(
            Session(
                session_id=session_id,
                timestamp=timestamp,
                cwd=str(meta.get("cwd") or ""),
                source=str(meta.get("source") or ""),
                path=path,
                first_user_text=first_user,
                messages=messages,
            )
        )
    return sorted(sessions, key=lambda item: item.timestamp or item.path.name, reverse=True)


def find_session(sessions: list[Session], selector: str) -> Session:
    matches = [
        session
        for session in sessions
        if session.session_id == selector
        or session.session_id.startswith(selector)
        or session.path.name.startswith(selector)
    ]
    if not matches:
        raise SystemExit(f"No session matches: {selector}")
    if len(matches) > 1:
        raise SystemExit(f"Ambiguous selector: {selector} ({len(matches)} matches)")
    return matches[0]


def short_id(session_id: str) -> str:
    return session_id[:8] if session_id else "unknown"


def local_time(value: str) -> str:
    if not value:
        return ""
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return value


def cmd_list(args: argparse.Namespace) -> int:
    home = codex_home(args.codex_home)
    sessions = load_sessions(home)
    query = (args.query or "").lower()
    if query:
        sessions = [
            session
            for session in sessions
            if query in session.title.lower()
            or query in session.session_id.lower()
            or query in session.cwd.lower()
        ]

    limit = args.limit if args.limit > 0 else len(sessions)
    for session in sessions[:limit]:
        print(
            f"{short_id(session.session_id):10}  {local_time(session.timestamp):16}  "
            f"{len(session.messages):3} msg  {session.title}"
        )
    print(f"\n{min(limit, len(sessions))}/{len(sessions)} sessions shown")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    sessions = load_sessions(codex_home(args.codex_home))
    needle = args.text.lower()
    count = 0
    for session in sessions:
        for message in session.messages:
            haystack = message.text.lower()
            if needle not in haystack:
                continue
            idx = max(0, haystack.find(needle) - 60)
            excerpt = " ".join(message.text[idx : idx + 180].split())
            print(f"{short_id(session.session_id)}  {local_time(session.timestamp)}  {message.role}: {excerpt}")
            count += 1
            if not args.all:
                break
    print(f"\n{count} match(es)")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    session = find_session(load_sessions(codex_home(args.codex_home)), args.session)
    print(f"Session: {session.session_id}")
    print(f"Date:    {local_time(session.timestamp)}")
    print(f"CWD:     {session.cwd}")
    print(f"File:    {session.path}")
    print("")
    for message in session.messages:
        if args.role and message.role != args.role:
            continue
        print(f"## {message.role}  {local_time(message.timestamp)}")
        print(message.text.strip())
        print("")
    return 0


def markdown_for(session: Session) -> str:
    lines = [
        f"# Codex session {session.session_id}",
        "",
        f"- Date: {local_time(session.timestamp)}",
        f"- CWD: {session.cwd}",
        f"- Source file: {session.path}",
        "",
    ]
    for message in session.messages:
        lines.extend([f"## {message.role} - {local_time(message.timestamp)}", "", message.text.strip(), ""])
    return "\n".join(lines).rstrip() + "\n"


def safe_name(session: Session, suffix: str) -> str:
    date_part = local_time(session.timestamp).replace(":", "-").replace(" ", "_") or "unknown-date"
    return f"{date_part}_{short_id(session.session_id)}{suffix}"


def collision_safe_path(path: Path) -> Path:
    if not path.exists() and not path.is_symlink():
        return path
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.stem}-{stamp}{path.suffix}")
    sequence = 2
    while candidate.exists() or candidate.is_symlink():
        candidate = path.with_name(f"{path.stem}-{stamp}-{sequence}{path.suffix}")
        sequence += 1
    return candidate


def cmd_export(args: argparse.Namespace) -> int:
    session = find_session(load_sessions(codex_home(args.codex_home)), args.session)
    out_dir = Path(args.output).expanduser() if args.output else EXPORT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.format == "jsonl":
        out_path = out_dir / safe_name(session, ".jsonl")
        shutil.copy2(session.path, out_path)
    else:
        out_path = out_dir / safe_name(session, ".md")
        out_path.write_text(markdown_for(session), encoding="utf-8")

    print(out_path)
    return 0


def cmd_backup(args: argparse.Namespace) -> int:
    home = codex_home(args.codex_home)
    sessions = load_sessions(home)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.output).expanduser() if args.output else BACKUP_DIR / f"codex-sessions-{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)

    for session in sessions:
        rel = session.path.relative_to(home)
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(session.path, target)

    history = home / "history.jsonl"
    if history.exists():
        shutil.copy2(history, out_dir / "history.jsonl")

    print(f"Backed up {len(sessions)} session(s) to {out_dir}")
    return 0


def trash_session(session: Session, home: Path) -> Path:
    rel = session.path.relative_to(home)
    target = TRASH_DIR / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target = collision_safe_path(target)
    shutil.move(str(session.path), str(target))
    return target


def cmd_delete(args: argparse.Namespace) -> int:
    home = codex_home(args.codex_home)
    session = find_session(load_sessions(home), args.session)
    if not args.yes:
        print(f"Session: {session.session_id}")
        print(f"Title:   {session.title}")
        answer = input("Move this session to the tool trash? [y/N] ").strip().lower()
        if answer not in {"y", "yes", "o", "oui"}:
            print("Canceled")
            return 1
    target = trash_session(session, home)
    print(f"Moved to {target}")
    return 0


def terminal_command_for_session(session: Session) -> list[str]:
    cwd = session.cwd if session.cwd and Path(session.cwd).exists() else str(Path.home())
    if sys.platform == "darwin":
        script = f"cd {shlex.quote(cwd)}; codex resume {shlex.quote(session.session_id)}"
        return ["osascript", "-e", f'tell application "Terminal" to do script "{script.replace(chr(34), chr(92) + chr(34))}"']
    if os.name == "nt":
        return ["cmd", "/c", "start", "", "cmd", "/k", f'cd /d "{cwd}" && codex resume {session.session_id}']
    script = f"cd {shlex.quote(cwd)} && codex resume {shlex.quote(session.session_id)}; exec bash"

    if shutil.which("gnome-terminal"):
        return ["gnome-terminal", "--", "bash", "-lc", script]
    if shutil.which("x-terminal-emulator"):
        return ["x-terminal-emulator", "-e", "bash", "-lc", script]
    if shutil.which("konsole"):
        return ["konsole", "-e", "bash", "-lc", script]
    if shutil.which("xfce4-terminal"):
        return ["xfce4-terminal", "--command", f"bash -lc {shlex.quote(script)}"]
    raise RuntimeError("No supported terminal emulator found")


def launch_resume_terminal(session: Session) -> None:
    subprocess.Popen(terminal_command_for_session(session), start_new_session=True)


def cmd_resume(args: argparse.Namespace) -> int:
    session = find_session(load_sessions(codex_home(args.codex_home)), args.session)
    launch_resume_terminal(session)
    print(f"Opened terminal for Codex session {session.session_id}")
    return 0


def trash_file_count() -> int:
    if not TRASH_DIR.exists():
        return 0
    return sum(1 for path in TRASH_DIR.rglob("*") if path.is_file())


def trash_files() -> list[Path]:
    return sorted((path for path in TRASH_DIR.rglob("*.jsonl") if path.is_file()), reverse=True) if TRASH_DIR.exists() else []


def restore_trash_file(source: Path, home: Path) -> Path:
    source = source.expanduser().resolve()
    if not source.is_relative_to(TRASH_DIR.resolve()) or not source.is_file():
        raise ValueError("Select a session file inside the manager trash")
    target = home / source.relative_to(TRASH_DIR.resolve())
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(f"A session already exists at {target}; refusing to overwrite it")
    shutil.move(str(source), str(target))
    return target


def import_session_file(source: Path, home: Path) -> Path:
    source = source.expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".jsonl":
        raise ValueError("Import expects an existing .jsonl session file")
    records = list(read_jsonl(source))
    if not records or not any(isinstance(record, dict) for record in records):
        raise ValueError("The selected file does not contain a valid Codex JSONL session")
    sessions_dir = home / "sessions" / "imported"
    sessions_dir.mkdir(parents=True, exist_ok=True)
    target = sessions_dir / source.name
    target = collision_safe_path(target)
    shutil.copy2(source, target)
    return target


def cmd_import(args: argparse.Namespace) -> int:
    try:
        target = import_session_file(Path(args.file), codex_home(args.codex_home))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Import failed: {exc}")
    print(f"Imported to {target}")
    return 0


def cmd_restore(args: argparse.Namespace) -> int:
    matches = [p for p in trash_files() if p.name == args.file or p.stem.startswith(args.file)]
    if len(matches) != 1:
        raise SystemExit("No matching trash file" if not matches else "Ambiguous trash file selector")
    try:
        target = restore_trash_file(matches[0], codex_home(args.codex_home))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Restore failed: {exc}")
    print(f"Restored to {target}")
    return 0


def empty_trash() -> int:
    count = trash_file_count()
    if TRASH_DIR.exists():
        shutil.rmtree(TRASH_DIR)
    TRASH_DIR.mkdir(parents=True, exist_ok=True)
    return count


def cmd_empty_trash(args: argparse.Namespace) -> int:
    count = trash_file_count()
    if count == 0:
        print("Trash is already empty")
        return 0
    if not args.yes:
        answer = input(f"Permanently delete {count} file(s) from the tool trash? [y/N] ").strip().lower()
        if answer not in {"y", "yes", "o", "oui"}:
            print("Canceled")
            return 1
    deleted = empty_trash()
    print(f"Deleted {deleted} file(s) from {TRASH_DIR}")
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError as exc:
        raise SystemExit(f"Tkinter is not available: {exc}")

    home = codex_home(args.codex_home)
    sessions = load_sessions(home)

    root = tk.Tk(className="CodexChatManager")
    root.title("Codex Chat Manager")
    icon_path = os.environ.get("CODEX_CHAT_MANAGER_ICON")
    if icon_path and Path(icon_path).is_file():
        try:
            app_icon = tk.PhotoImage(file=icon_path)
            root.iconphoto(True, app_icon)
            root._app_icon = app_icon
        except tk.TclError:
            pass
    root.geometry("1240x780")
    root.minsize(800, 520)

    query_var = tk.StringVar()
    role_var = tk.StringVar(value="Tous les rôles")
    status_var = tk.StringVar()
    selected_var = tk.StringVar(value="Sélectionne une conversation")

    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure("AppTitle.TLabel", font=("TkDefaultFont", 15, "bold"))
    style.configure("Subtle.TLabel", foreground="#687386")
    style.configure("Primary.TButton", padding=(12, 7))

    header = ttk.Frame(root, padding=(16, 12, 16, 8))
    header.pack(fill="x")
    ttk.Label(header, text="Codex Chat Manager", style="AppTitle.TLabel").pack(side="left")
    ttk.Label(header, textvariable=status_var, style="Subtle.TLabel").pack(side="right", padx=8)

    controls = ttk.Frame(root, padding=(16, 4, 16, 12))
    controls.pack(fill="x")
    ttk.Label(controls, text="Rechercher").pack(side="left")
    query_entry = ttk.Entry(controls, textvariable=query_var, width=42)
    query_entry.pack(side="left", padx=(8, 4), ipady=4)
    ttk.Button(controls, text="×", width=3, command=lambda: clear_search()).pack(side="left", padx=(0, 18))
    ttk.Label(controls, text="Afficher").pack(side="left")
    role_box = ttk.Combobox(controls, textvariable=role_var, values=["Tous les rôles", "Utilisateur", "Assistant"], width=16, state="readonly")
    role_box.pack(side="left", padx=8)
    ttk.Label(controls, text="Astuce : Ctrl+F pour chercher", style="Subtle.TLabel").pack(side="right")

    body = ttk.PanedWindow(root, orient="horizontal")
    # Keep a fixed strip free for the action bar; the expanding pane otherwise
    # consumes the whole window on some Tk window managers.
    body.pack(fill="both", expand=True, padx=16, pady=(0, 54))

    sidebar = ttk.Frame(body, padding=(0, 0, 10, 0))
    body.add(sidebar, weight=1)
    ttk.Label(sidebar, text="CONVERSATIONS", style="Subtle.TLabel").pack(anchor="w", pady=(0, 6))
    list_frame = ttk.Frame(sidebar)
    list_frame.pack(fill="both", expand=True)
    session_list = tk.Listbox(list_frame, width=38, exportselection=False, activestyle="none", borderwidth=0,
                              highlightthickness=1, highlightcolor="#7c9cff", selectbackground="#dbe5ff",
                              selectforeground="#17233c", font="TkDefaultFont", relief="flat")
    list_scroll = ttk.Scrollbar(list_frame, orient="vertical", command=session_list.yview)
    session_list.configure(yscrollcommand=list_scroll.set)
    session_list.pack(side="left", fill="both", expand=True)
    list_scroll.pack(side="right", fill="y")

    conversation = ttk.Frame(body)
    body.add(conversation, weight=3)
    ttk.Label(conversation, textvariable=selected_var, style="AppTitle.TLabel", wraplength=800).pack(anchor="w", pady=(0, 8))
    viewer_frame = ttk.Frame(conversation)
    viewer_frame.pack(fill="both", expand=True)
    viewer = tk.Text(viewer_frame, wrap="word", undo=False, padx=18, pady=14, borderwidth=0,
                     highlightthickness=1, highlightbackground="#d8dee8", font="TkDefaultFont", spacing1=2, spacing3=7)
    viewer_scroll = ttk.Scrollbar(viewer_frame, orient="vertical", command=viewer.yview)
    viewer.configure(yscrollcommand=viewer_scroll.set, state="disabled")
    viewer.pack(side="left", fill="both", expand=True)
    viewer_scroll.pack(side="right", fill="y")
    viewer.tag_configure("meta", foreground="#687386", font=("TkDefaultFont", 9))
    viewer.tag_configure("user", foreground="#3158a6", font=("TkDefaultFont", 10, "bold"), spacing1=12)
    viewer.tag_configure("assistant", foreground="#187252", font=("TkDefaultFont", 10, "bold"), spacing1=12)
    viewer.tag_configure("body", foreground="#252b36", font="TkDefaultFont")

    footer = ttk.Frame(root, padding=(16, 0, 16, 6))
    footer.place(relx=0, rely=1, anchor="sw", relwidth=1)
    action_row = ttk.Frame(footer)
    action_row.pack(fill="x")
    ttk.Button(action_row, text="▶ Reprendre", style="Primary.TButton", command=lambda: resume_selected()).pack(side="left")
    ttk.Button(action_row, text="Exporter…", command=lambda: export_selected("markdown")).pack(side="left", padx=(6, 0))
    ttk.Button(action_row, text="Importer…", command=lambda: import_files_gui()).pack(side="left", padx=(6, 0))
    ttk.Button(action_row, text="Sauvegarder…", command=lambda: backup_all()).pack(side="left", padx=(6, 0))
    ttk.Button(action_row, text="Corbeille…", style="Primary.TButton", command=lambda: restore_trash_gui()).pack(side="left", padx=(6, 0))
    ttk.Button(action_row, text="Mettre à la corbeille", command=lambda: delete_selected()).pack(side="left", padx=(6, 0))

    filtered: list[Session] = []

    def refresh(preferred_session_id: str | None = None) -> None:
        nonlocal filtered
        query = query_var.get().strip().lower()
        previous = selected_session()
        filtered = []
        for session in sessions:
            text = "\n".join([session.title, session.cwd, *[m.text for m in session.messages]]).lower()
            if query and query not in text:
                continue
            filtered.append(session)
        session_list.delete(0, tk.END)
        for session in filtered:
            session_list.insert(tk.END, f"{session.title or 'Conversation sans titre'}\n{local_time(session.timestamp)}  ·  {short_id(session.session_id)}")
        status_var.set(f"{len(filtered)} conversation(s) affichée(s) sur {len(sessions)}")
        if filtered:
            target_id = preferred_session_id or (previous.session_id if previous else None)
            index = next((i for i, item in enumerate(filtered) if target_id and item.session_id == target_id), 0)
            session_list.selection_set(index)
            session_list.see(index)
            show_selected()
        else:
            selected_var.set("Aucune conversation ne correspond à la recherche")
            viewer.configure(state="normal")
            viewer.delete("1.0", tk.END)
            viewer.configure(state="disabled")

    def clear_search() -> None:
        query_var.set("")
        refresh()
        query_entry.focus_set()

    def reload_sessions(selected_path: Path | None = None, message: str | None = None) -> None:
        nonlocal sessions
        sessions = load_sessions(home)
        query_var.set("")

        def update_view() -> None:
            selected = next(
                (item for item in sessions if selected_path and item.path.resolve() == selected_path.resolve()),
                None,
            )
            refresh(selected.session_id if selected else None)
            if message:
                status_var.set(message)

        # Run after file dialogs and the trash window have closed so Tk paints
        # the newly loaded list and selected transcript in the main window.
        root.after_idle(update_view)

    def selected_session() -> Session | None:
        selection = session_list.curselection()
        if not selection:
            return None
        return filtered[selection[0]]

    def show_selected(_event: object | None = None) -> None:
        session = selected_session()
        viewer.configure(state="normal")
        viewer.delete("1.0", tk.END)
        if not session:
            viewer.configure(state="disabled")
            return
        selected_var.set(session.title or "Conversation sans titre")
        viewer.insert(tk.END, f"{local_time(session.timestamp)}   ·   {session.session_id}\n{session.cwd}\n\n", "meta")
        role = {"Utilisateur": "user", "Assistant": "assistant"}.get(role_var.get())
        for message in session.messages:
            if role and message.role != role:
                continue
            label = {"user": "Utilisateur", "assistant": "Assistant"}.get(message.role, message.role.capitalize())
            viewer.insert(tk.END, f"{label}  ·  {local_time(message.timestamp)}\n", message.role if message.role in {"user", "assistant"} else "meta")
            viewer.insert(tk.END, message.text.strip() + "\n\n", "body")
        viewer.configure(state="disabled")
        viewer.yview_moveto(0)

    def resume_selected() -> None:
        session = selected_session()
        if not session:
            return
        try:
            launch_resume_terminal(session)
        except Exception as exc:
            messagebox.showerror("Resume", f"Impossible d ouvrir un terminal:\n{exc}")

    def export_selected(fmt: str) -> None:
        session = selected_session()
        if not session:
            return
        target = filedialog.asksaveasfilename(
            title="Export session",
            initialfile=safe_name(session, ".md" if fmt == "markdown" else ".jsonl"),
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("All files", "*.*")],
        )
        if not target:
            return
        Path(target).write_text(markdown_for(session), encoding="utf-8")
        messagebox.showinfo("Export", f"Saved to {target}")

    def backup_all() -> None:
        target = filedialog.askdirectory(title="Choose backup folder")
        if not target:
            return
        backup_args = argparse.Namespace(codex_home=args.codex_home, output=target)
        cmd_backup(backup_args)
        messagebox.showinfo("Backup", f"Backup written to {target}")

    def delete_selected() -> None:
        nonlocal sessions
        session = selected_session()
        if not session:
            return
        ok = messagebox.askyesno(
            "Mettre à la corbeille",
            "Déplacer cette conversation dans la corbeille de l’application ?\n\n"
            f"{local_time(session.timestamp)}\n{session.title}",
        )
        if not ok:
            return
        target = trash_session(session, home)
        sessions = [item for item in sessions if item.session_id != session.session_id]
        refresh()
        messagebox.showinfo("Corbeille", f"Conversation déplacée dans la corbeille.\n{target.name}")

    def empty_trash_gui() -> None:
        count = trash_file_count()
        if count == 0:
            messagebox.showinfo("Corbeille", "La corbeille est deja vide.")
            return
        ok = messagebox.askyesno(
            "Vider corbeille",
            f"Supprimer definitivement {count} fichier(s) de la corbeille interne ?",
        )
        if not ok:
            return
        deleted = empty_trash()
        messagebox.showinfo("Vider corbeille", f"{deleted} fichier(s) supprime(s) definitivement.")

    def import_files_gui() -> None:
        nonlocal sessions
        paths = filedialog.askopenfilenames(title="Importer des sessions Codex", filetypes=[("Codex JSONL", "*.jsonl"), ("Tous les fichiers", "*.*")])
        imported = []
        for path in paths:
            try:
                imported.append(import_session_file(Path(path), home))
            except (OSError, ValueError) as exc:
                messagebox.showerror("Import", f"{path}\n\n{exc}")
        if imported:
            reload_sessions(imported[-1], f"{len(imported)} fichier(s) importé(s)")

    def restore_trash_gui() -> None:
        nonlocal sessions
        files = trash_files()
        if not files:
            messagebox.showinfo("Corbeille", "La corbeille ne contient aucune session à restaurer.")
            return
        picker = tk.Toplevel(root)
        picker.title("Corbeille des conversations")
        picker.geometry("720x420")
        picker.minsize(520, 300)
        ttk.Label(picker, text="Les conversations dans la corbeille peuvent être restaurées.", padding=(12, 12)).pack(anchor="w")
        list_area = ttk.Frame(picker, padding=(12, 0, 12, 8))
        list_area.pack(fill="both", expand=True)
        box = tk.Listbox(list_area, selectmode="browse", exportselection=False, activestyle="none")
        scroll = ttk.Scrollbar(list_area, orient="vertical", command=box.yview)
        box.configure(yscrollcommand=scroll.set)
        box.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for path in files:
            box.insert(tk.END, str(path.relative_to(TRASH_DIR)))
        def restore() -> None:
            selection = box.curselection()
            if not selection:
                return
            try:
                target = restore_trash_file(files[selection[0]], home)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Restauration impossible", str(exc), parent=picker)
                return
            picker.destroy()
            reload_sessions(target, f"Session restaurée : {target.name}")
        buttons = ttk.Frame(picker, padding=(12, 0, 12, 12))
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Vider la corbeille…", command=lambda: empty_trash_gui()).pack(side="left")
        ttk.Button(buttons, text="Restaurer la sélection", style="Primary.TButton", command=restore).pack(side="right")

    query_var.trace_add("write", lambda *_args: refresh())
    root.bind("<Control-f>", lambda _event: (query_entry.focus_set(), query_entry.selection_range(0, tk.END)))
    root.bind("<Control-F>", lambda _event: query_entry.focus_set())
    session_list.bind("<Return>", lambda _event: resume_selected())
    session_list.bind("<<ListboxSelect>>", show_selected)
    role_box.bind("<<ComboboxSelected>>", show_selected)
    refresh()
    root.mainloop()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage local Codex chat sessions")
    parser.add_argument("--codex-home", help="Codex home directory, defaults to CODEX_HOME or ~/.codex")
    sub = parser.add_subparsers(dest="command", required=True)

    list_parser = sub.add_parser("list", help="List sessions")
    list_parser.add_argument("-n", "--limit", type=int, default=30)
    list_parser.add_argument("-q", "--query")
    list_parser.set_defaults(func=cmd_list)

    search_parser = sub.add_parser("search", help="Search session text")
    search_parser.add_argument("text")
    search_parser.add_argument("--all", action="store_true", help="Show all message matches per session")
    search_parser.set_defaults(func=cmd_search)

    show_parser = sub.add_parser("show", help="Show a session")
    show_parser.add_argument("session", help="Full or short session id")
    show_parser.add_argument("--role", choices=["user", "assistant"])
    show_parser.set_defaults(func=cmd_show)

    export_parser = sub.add_parser("export", help="Export one session")
    export_parser.add_argument("session", help="Full or short session id")
    export_parser.add_argument("-f", "--format", choices=["markdown", "jsonl"], default="markdown")
    export_parser.add_argument("-o", "--output", help="Output directory")
    export_parser.set_defaults(func=cmd_export)

    backup_parser = sub.add_parser("backup", help="Copy all sessions and history to a backup folder")
    backup_parser.add_argument("-o", "--output", help="Output directory")
    backup_parser.set_defaults(func=cmd_backup)

    resume_parser = sub.add_parser("resume", help="Open a terminal and resume one Codex session")
    resume_parser.add_argument("session", help="Full or short session id")
    resume_parser.set_defaults(func=cmd_resume)

    delete_parser = sub.add_parser("delete", help="Move one session to the tool trash")
    delete_parser.add_argument("session", help="Full or short session id")
    delete_parser.add_argument("-y", "--yes", action="store_true", help="Do not ask for confirmation")
    delete_parser.set_defaults(func=cmd_delete)

    empty_parser = sub.add_parser("empty-trash", help="Permanently delete files from the tool trash")
    empty_parser.add_argument("-y", "--yes", action="store_true", help="Do not ask for confirmation")
    empty_parser.set_defaults(func=cmd_empty_trash)

    import_parser = sub.add_parser("import", help="Import a JSONL session into the Codex sessions folder")
    import_parser.add_argument("file", help="Path to a Codex .jsonl session file")
    import_parser.set_defaults(func=cmd_import)

    restore_parser = sub.add_parser("restore", help="Restore a session from the manager trash")
    restore_parser.add_argument("file", help="Trash filename or unambiguous filename prefix")
    restore_parser.set_defaults(func=cmd_restore)

    gui_parser = sub.add_parser("gui", help="Open the Tkinter interface")
    gui_parser.set_defaults(func=cmd_gui)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
