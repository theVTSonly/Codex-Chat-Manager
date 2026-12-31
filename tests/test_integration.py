from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import codex_chat_manager as app


class ApplicationIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="codex-manager-integration-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.codex_home = self.home / ".codex"
        self.codex_home.mkdir(parents=True)
        self.project = self.root / "projet avec accents é"
        self.project.mkdir()

        environment = patch.dict(
            os.environ,
            {
                "HOME": str(self.home),
                "CODEX_HOME": str(self.codex_home),
                "CODEX_CHAT_MANAGER_DATA_DIR": str(self.home / ".local/share/codex-chat-manager"),
            },
        )
        environment.start()
        self.addCleanup(environment.stop)

        for name, value in (
            ("DEFAULT_CODEX_HOME", self.codex_home),
            ("DATA_DIR", self.home / ".local/share/codex-chat-manager"),
            ("BACKUP_DIR", self.home / ".local/share/codex-chat-manager/backups"),
            ("EXPORT_DIR", self.home / ".local/share/codex-chat-manager/exports"),
            ("TRASH_DIR", self.home / ".local/share/codex-chat-manager/trash"),
        ):
            attribute = patch.object(app, name, value)
            attribute.start()
            self.addCleanup(attribute.stop)

    def write_session(
        self,
        path: Path,
        session_id: str = "12345678-abcd-4000-8000-123456789abc",
        user_text: str = "Une session de test avec des accents : été.",
    ) -> tuple[Path, bytes]:
        path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = "2026-12-30T10:15:00Z"
        records = [
            {
                "type": "session_meta",
                "payload": {
                    "session_id": session_id,
                    "timestamp": timestamp,
                    "cwd": str(self.project),
                    "source": "cli",
                },
            },
            {
                "type": "response_item",
                "timestamp": timestamp,
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": user_text}],
                },
            },
            {
                "type": "response_item",
                "timestamp": timestamp,
                "payload": {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "Réponse synthétique."}],
                },
            },
        ]
        data = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records).encode("utf-8")
        path.write_bytes(data)
        return path, data

    def invoke(self, *arguments: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = app.main(["--codex-home", str(self.codex_home), *arguments])
        return result, stdout.getvalue(), stderr.getvalue()

    def invoke_failing(self, *arguments: str) -> tuple[str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as error:
                app.main(["--codex-home", str(self.codex_home), *arguments])
        return str(error.exception), stderr.getvalue()

    def test_reads_codex_jsonl_and_cli_queries(self) -> None:
        session_id = "12345678-abcd-4000-8000-123456789abc"
        source, _ = self.write_session(
            self.codex_home / "sessions" / "2026" / "12" / "conversation été.jsonl",
            session_id=session_id,
        )
        json_fixture = source.with_suffix(".json")
        json_fixture.write_text(
            json.dumps([json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()], ensure_ascii=False),
            encoding="utf-8",
        )

        self.assertEqual(app.session_files(self.codex_home), [source])
        _, listed, _ = self.invoke("list")
        self.assertIn("12345678", listed)
        self.assertIn("Une session de test", listed)

        _, searched, _ = self.invoke("search", "accents")
        self.assertIn("user:", searched)
        _, shown, _ = self.invoke("show", session_id)
        self.assertIn("Réponse synthétique.", shown)
        self.assertIn("projet avec accents é", shown)

        error, _ = self.invoke_failing("import", str(json_fixture))
        self.assertIn("Import failed", error)
        self.assertTrue(json_fixture.exists())

    def test_corrupt_jsonl_warns_and_invalid_import_preserves_source(self) -> None:
        mixed, original = self.write_session(
            self.codex_home / "sessions" / "conversation-corrompue.jsonl",
            user_text="Cette ligne valide reste lisible.",
        )
        mixed.write_bytes(original + b"{this is not JSON}\n")
        expected_mixed = mixed.read_bytes()

        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            sessions = app.load_sessions(self.codex_home)
        self.assertEqual(len(sessions), 1)
        self.assertEqual(sessions[0].messages[0].text, "Cette ligne valide reste lisible.")
        self.assertEqual(mixed.read_bytes(), expected_mixed)
        self.assertIn("invalid JSON", stderr.getvalue())

        invalid = self.root / "import invalide.jsonl"
        invalid.write_text("{not valid JSON}\n", encoding="utf-8")
        invalid_content = invalid.read_bytes()
        error, warning = self.invoke_failing("import", str(invalid))
        self.assertIn("Import failed", error)
        self.assertIn("invalid JSON", warning)
        self.assertEqual(invalid.read_bytes(), invalid_content)
        self.assertFalse((self.codex_home / "sessions" / "imported").exists())

        missing = self.root / "fichier absent.jsonl"
        error, _ = self.invoke_failing("import", str(missing))
        self.assertIn("Import failed", error)
        self.assertFalse(missing.exists())

    def test_export_markdown_and_jsonl_preserve_content(self) -> None:
        session_id = "12345678-abcd-4000-8000-123456789abc"
        source, original = self.write_session(
            self.codex_home / "sessions" / "session été.jsonl",
            session_id=session_id,
        )
        output_dir = self.root / "exports avec espaces"

        _, markdown_path, _ = self.invoke(
            "export", session_id, "--format", "markdown", "--output", str(output_dir)
        )
        markdown = Path(markdown_path.strip())
        self.assertTrue(markdown.is_file())
        self.assertIn("Une session de test avec des accents : été.", markdown.read_text(encoding="utf-8"))
        self.assertEqual(source.read_bytes(), original)

        _, jsonl_path, _ = self.invoke(
            "export", session_id, "--format", "jsonl", "--output", str(output_dir)
        )
        exported_jsonl = Path(jsonl_path.strip())
        self.assertEqual(exported_jsonl.read_bytes(), original)
        self.assertEqual(source.read_bytes(), original)

    def test_backup_copies_nested_sessions_and_history_without_rewriting(self) -> None:
        source, original = self.write_session(
            self.codex_home / "sessions" / "année 2026" / "session sauvegardée.jsonl"
        )
        history = self.codex_home / "history.jsonl"
        history.parent.mkdir(parents=True, exist_ok=True)
        history_content = b'{"session_id":"synthetic","text":"history"}\n'
        history.write_bytes(history_content)
        backup_dir = self.root / "sauvegarde locale"

        self.invoke("backup", "--output", str(backup_dir))

        self.assertEqual((backup_dir / source.relative_to(self.codex_home)).read_bytes(), original)
        self.assertEqual((backup_dir / "history.jsonl").read_bytes(), history_content)
        self.assertEqual(source.read_bytes(), original)

    def test_import_copies_and_uniquely_renames_collisions(self) -> None:
        source = self.root / "source avec espaces et été.jsonl"
        imported_dir = self.codex_home / "sessions" / "imported"
        fixed_datetime = type(
            "FixedDateTime",
            (app.dt.datetime,),
            {"now": classmethod(lambda cls, tz=None: cls(2026, 12, 30, 10, 15, 0, tzinfo=tz))},
        )

        with patch.object(app.dt, "datetime", fixed_datetime):
            for index in range(3):
                _, expected = self.write_session(
                    source,
                    session_id=f"imported-session-{index}",
                    user_text=f"Version importée {index}",
                )
                self.invoke("import", str(source))
                self.assertEqual(source.read_bytes(), expected)

        imported = sorted(imported_dir.glob("*.jsonl"))
        self.assertEqual(len(imported), 3)
        self.assertEqual(
            {app.extract_messages(path)[0]["session_id"] for path in imported},
            {f"imported-session-{index}" for index in range(3)},
        )
        self.assertTrue(any("-20261230-101500-2.jsonl" in path.name for path in imported))

    def test_delete_restore_and_conflicting_destination_preserve_both_files(self) -> None:
        session_id = "12345678-abcd-4000-8000-123456789abc"
        source, original = self.write_session(
            self.codex_home / "sessions" / "2026" / "session à déplacer.jsonl",
            session_id=session_id,
        )

        self.invoke("delete", session_id, "--yes")
        trashed = app.TRASH_DIR / source.relative_to(self.codex_home)
        self.assertFalse(source.exists())
        self.assertEqual(trashed.read_bytes(), original)

        source.parent.mkdir(parents=True, exist_ok=True)
        conflicting = b"existing destination must remain untouched\n"
        source.write_bytes(conflicting)
        error, _ = self.invoke_failing("restore", trashed.name)
        self.assertIn("Restore failed", error)
        self.assertEqual(source.read_bytes(), conflicting)
        self.assertEqual(trashed.read_bytes(), original)

        source.unlink()
        self.invoke("restore", trashed.name)
        self.assertEqual(source.read_bytes(), original)
        self.assertFalse(trashed.exists())

    def test_delete_collision_keeps_all_trashed_versions(self) -> None:
        relative = Path("sessions") / "same-name.jsonl"
        fixed_datetime = type(
            "FixedDateTime",
            (app.dt.datetime,),
            {"now": classmethod(lambda cls, tz=None: cls(2026, 12, 30, 10, 15, 0, tzinfo=tz))},
        )
        trashed_content = []
        with patch.object(app.dt, "datetime", fixed_datetime):
            for index in range(3):
                source, content = self.write_session(
                    self.codex_home / relative,
                    session_id=f"delete-session-{index}",
                    user_text=f"Version supprimée {index}",
                )
                self.invoke("delete", f"delete-session-{index}", "--yes")
                trashed_content.append(content)

        trashed_files = list((app.TRASH_DIR / "sessions").glob("*.jsonl"))
        self.assertEqual(len(trashed_files), 3)
        self.assertEqual({path.read_bytes() for path in trashed_files}, set(trashed_content))

    def test_empty_trash_removes_deleted_files(self) -> None:
        source, _ = self.write_session(self.codex_home / "sessions" / "to-delete.jsonl")
        self.invoke("delete", "12345678", "--yes")
        self.assertTrue(app.TRASH_DIR.exists())
        self.assertFalse(source.exists())

        _, output, _ = self.invoke("empty-trash", "--yes")

        self.assertIn("Deleted 1 file(s)", output)
        self.assertEqual(list(app.TRASH_DIR.rglob("*.jsonl")), [])
        self.assertTrue(app.TRASH_DIR.exists())

    def write_executable(self, path: Path, content: str) -> None:
        path.write_text(content, encoding="utf-8")
        path.chmod(0o755)

    def install_fake_terminal(self, directory: Path) -> tuple[Path, Path]:
        directory.mkdir(parents=True, exist_ok=True)
        terminal_log = self.root / "terminal-launch.json"
        bash = shutil.which("bash")
        self.assertIsNotNone(bash, "Linux integration runner needs bash")
        self.write_executable(
            directory / "gnome-terminal",
            f"""#!{sys.executable}
import json
import os
import subprocess
import sys

script = sys.argv[-1]
if script.endswith("; exec bash"):
    script = script[:-len("; exec bash")]
environment = os.environ.copy()
environment["PATH"] = os.environ["CODEX_TEST_CHILD_PATH"]
result = subprocess.run(
    [{bash!r}, "-c", script],
    cwd=os.getcwd(),
    env=environment,
    capture_output=True,
    text=True,
)
with open(os.environ["CODEX_TEST_TERMINAL_LOG"], "w", encoding="utf-8") as log:
    json.dump(
        {{
            "arguments": sys.argv[1:],
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }},
        log,
    )
""",
        )
        return terminal_log, Path(bash)

    def wait_for_json(self, path: Path) -> dict:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
            time.sleep(0.02)
        self.fail(f"Timed out waiting for {path}")

    def test_resume_launches_fake_codex_with_exact_id_and_working_directory(self) -> None:
        session_id = "resume-session-with-exact-id-0001"
        self.write_session(
            self.codex_home / "sessions" / "resume.jsonl",
            session_id=session_id,
        )
        fake_bin = self.root / "fake executables"
        fake_bin.mkdir()
        call_log = self.root / "codex-call.json"
        self.write_executable(
            fake_bin / "codex",
            f"""#!{sys.executable}
import json
import os
import sys

with open(os.environ["CODEX_TEST_CALL_LOG"], "w", encoding="utf-8") as log:
    json.dump({{"arguments": sys.argv[1:], "cwd": os.getcwd()}}, log)
""",
        )
        terminal_log, _ = self.install_fake_terminal(fake_bin)

        with patch.dict(
            os.environ,
            {
                "PATH": str(fake_bin),
                "CODEX_TEST_CALL_LOG": str(call_log),
                "CODEX_TEST_TERMINAL_LOG": str(terminal_log),
                "CODEX_TEST_CHILD_PATH": str(fake_bin),
            },
        ):
            self.invoke("resume", session_id)

        terminal = self.wait_for_json(terminal_log)
        call = self.wait_for_json(call_log)
        self.assertEqual(call["arguments"], ["resume", session_id])
        self.assertEqual(call["cwd"], str(self.project))
        self.assertEqual(terminal["returncode"], 0)
        self.assertIn("codex resume", terminal["arguments"][-1])

    def test_resume_reports_missing_codex_in_simulated_terminal(self) -> None:
        session_id = "resume-session-without-codex-0001"
        self.write_session(
            self.codex_home / "sessions" / "resume-missing-codex.jsonl",
            session_id=session_id,
        )
        terminal_bin = self.root / "terminal without codex"
        terminal_log, _ = self.install_fake_terminal(terminal_bin)

        with patch.dict(
            os.environ,
            {
                "PATH": str(terminal_bin),
                "CODEX_TEST_TERMINAL_LOG": str(terminal_log),
                "CODEX_TEST_CHILD_PATH": str(self.root / "empty-path"),
            },
        ):
            result, output, _ = self.invoke("resume", session_id)

        terminal = self.wait_for_json(terminal_log)
        self.assertEqual(result, 0)
        self.assertIn("Opened terminal", output)
        self.assertEqual(terminal["returncode"], 127)
        self.assertIn("codex", terminal["stderr"])
        self.assertRegex(terminal["stderr"], r"command not found|commande introuvable")


if __name__ == "__main__":
    unittest.main()
