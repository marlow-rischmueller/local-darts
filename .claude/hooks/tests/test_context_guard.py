"""Tests für context_guard.py mit simulierten Hook-Eingaben.

Ausführen (nur Standardbibliothek):
    python -I -m unittest discover -s .claude/hooks/tests -v
Alle Tests arbeiten in temporären Git-Repositorys mit Leerzeichen im Pfad.
"""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "context_guard.py"
SETTINGS = Path(__file__).resolve().parents[2] / "settings.json"

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                   env=dict(os.environ, **GIT_ENV))


def rmtree(path):
    def onexc(func, p, exc):
        os.chmod(p, 0o700)
        func(p)
    shutil.rmtree(path, onexc=onexc)


def tree_digest(root: Path) -> dict:
    """Hash aller Dateien außerhalb von .git (Nachweis: nichts verändert)."""
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".git" not in p.relative_to(root).parts:
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cg test "))
        self.repo = self.tmp / "mein repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "HANDOFF.md").write_text(
            "# Übergabe\n\n## Stand heute: Paket PK-99 läuft\n\nNächster Schritt: Review.\n\n"
            "## Arbeitsumgebung\nalt\n", encoding="utf-8")
        (self.repo / "docs" / "STATUS.md").write_text("# Status\n", encoding="utf-8")
        (self.repo / "app.py").write_text("print(1)\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "start")
        git(self.repo, "checkout", "-q", "-b", "feature/dev")
        self.handoffs = self.tmp / "sicherung mit leerzeichen"
        self.transcript = self.tmp / "transkript ordner" / "sess-1.jsonl"
        self.transcript.parent.mkdir()
        self.transcript.write_bytes(b'{"a":1}\n{"b":2}\n')
        self.fallback_tmp = self.tmp / "systemtemp"
        self.fallback_tmp.mkdir()

    def tearDown(self):
        rmtree(self.tmp)

    def env(self, **extra):
        e = dict(os.environ)
        e.pop("CONTEXT_GUARD_ACTIVE", None)
        e.update(CLAUDE_PROJECT_DIR=str(self.repo), CLAUDE_HANDOFF_DIR=str(self.handoffs),
                 TMP=str(self.fallback_tmp), TEMP=str(self.fallback_tmp))
        e.update(extra)
        return e

    def run_hook(self, event, payload, env=None, raw=None):
        data = raw if raw is not None else json.dumps(payload).encode("utf-8")
        t = time.monotonic()
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), event], input=data,
                           capture_output=True, env=env or self.env(), timeout=120)
        self.last_seconds = time.monotonic() - t
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        return r.stdout.decode("utf-8")

    def pre(self, sid="sess-1", trigger="auto", transcript=None, **kw):
        p = {"session_id": sid, "transcript_path": str(transcript or self.transcript),
             "cwd": str(self.repo), "hook_event_name": "PreCompact", "trigger": trigger,
             "custom_instructions": None}
        p.update(kw)
        return p

    def latest(self, sid="sess-1"):
        return json.loads((self.handoffs / "sessions" / sid / "latest.json")
                          .read_text(encoding="utf-8"))

    def log_lines(self):
        return [json.loads(l) for l in (self.handoffs / "hook.log")
                .read_text(encoding="utf-8").splitlines()]


class PreCompactTests(Base):
    def test_auto_snapshot_with_dirty_tree_worktree_and_spaces(self):
        (self.repo / "app.py").write_text("print(2)\n", encoding="utf-8")
        (self.repo / "neu datei.txt").write_text("x", encoding="utf-8")
        wt = self.tmp / "wt eins"
        git(self.repo, "worktree", "add", "-q", "-b", "feature/wt", str(wt))
        (wt / "extra.py").write_text("y=1\n", encoding="utf-8")
        git(wt, "add", "extra.py")
        git(wt, "commit", "-q", "-m", "wt commit")
        (wt / "app.py").write_text("print(3)\n", encoding="utf-8")
        before = tree_digest(self.repo)
        before_wt = tree_digest(wt)

        out = self.run_hook("precompact", self.pre())

        self.assertIn("Anweisungen für die Zusammenfassung", out)
        self.assertIn("Branch feature/dev", out)
        self.assertIn("wt eins [feature/wt] (1 Einträge)", out)
        self.assertIn("feature/wt (+1)", out)
        self.assertNotIn("WARNUNG", out)
        self.assertLess(len(out), 10_000)
        self.assertLess(self.last_seconds, 20)
        snap = Path(self.latest()["snapshot_dir"])
        self.assertTrue(self.latest()["ok"])
        meta = json.loads((snap / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["trigger"], "auto")
        self.assertIn('?? "neu datei.txt"', meta["git"]["status"])
        self.assertIn("print(2)", (snap / "git" / "main.patch").read_text(encoding="utf-8"))
        self.assertIn("print(3)", (snap / "git" / "worktree-wt_eins.patch")
                      .read_text(encoding="utf-8"))
        self.assertTrue((snap / "docs" / "HANDOFF.md").is_file())
        self.assertIn("Paket PK-99", (snap / "status.md").read_text(encoding="utf-8"))
        # Projekt und Worktree unverändert, Original-Transkript unverändert
        self.assertEqual(before, tree_digest(self.repo))
        self.assertEqual(before_wt, tree_digest(wt))
        self.assertEqual(self.transcript.read_text(encoding="utf-8"), '{"a":1}\n{"b":2}\n')

    def test_manual_trigger_records_custom_instructions(self):
        self.run_hook("precompact", self.pre(trigger="manual",
                                             custom_instructions="Fokus auf PK-16b"))
        snap = Path(self.latest()["snapshot_dir"])
        self.assertTrue(snap.name.endswith("_manual"))
        meta = json.loads((snap / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["custom_instructions"], "Fokus auf PK-16b")
        self.assertEqual(self.log_lines()[-1]["trigger"], "manual")

    def test_missing_transcript_is_reported_not_hidden(self):
        out = self.run_hook("precompact", self.pre(transcript=self.tmp / "fehlt.jsonl"))
        self.assertIn("WARNUNG", out)
        self.assertIn("Transkript nicht gefunden", out)
        self.assertFalse(self.latest()["ok"])
        self.assertFalse(self.log_lines()[-1]["ok"])
        status = (Path(self.latest()["snapshot_dir"]) / "status.md").read_text(encoding="utf-8")
        self.assertIn("UNVOLLSTÄNDIG", status)

    def test_invalid_input_never_blocks(self):
        out = self.run_hook("precompact", None, raw=b"kein json {")
        self.assertIn("Anweisungen", out)
        self.assertIn("WARNUNG", out)
        self.assertIn("input_warning", self.log_lines()[-1])
        out = self.run_hook("precompact", None, raw=b"")
        self.assertIn("Anweisungen", out)

    def test_transcript_directory_instead_of_file(self):
        out = self.run_hook("precompact", self.pre(transcript=self.tmp))
        self.assertIn("Transkript nicht gefunden", out)

    def test_repeated_runs_never_overwrite_and_copy_incrementally(self):
        self.run_hook("precompact", self.pre())
        first = Path(self.latest()["snapshot_dir"])
        self.run_hook("precompact", self.pre())
        second = Path(self.latest()["snapshot_dir"])
        self.assertNotEqual(first, second)
        self.assertTrue((first / "meta.json").is_file())
        tdir = self.handoffs / "sessions" / "sess-1" / "transcript"
        self.assertEqual(len(list(tdir.glob("part-*.gz"))), 1)  # unverändert: keine Kopie
        with open(self.transcript, "a", encoding="utf-8") as fh:
            fh.write('{"c":3}\n')
        self.run_hook("precompact", self.pre())
        parts = sorted(tdir.glob("part-*.gz"))
        self.assertEqual(len(parts), 2)
        self.assertTrue(parts[1].name.startswith("part-0002_16-"))
        restored = b"".join(gzip.decompress(p.read_bytes()) for p in parts)
        self.assertEqual(restored, self.transcript.read_bytes())
        self.assertEqual(len(list((self.handoffs / "sessions" / "sess-1" / "snapshots")
                                  .iterdir())), 3)

    def test_rewritten_transcript_gets_full_copy(self):
        self.run_hook("precompact", self.pre())
        self.transcript.write_text('{"x":9}\n{"y":8}\n{"z":7}\n', encoding="utf-8")
        self.run_hook("precompact", self.pre())
        tdir = self.handoffs / "sessions" / "sess-1" / "transcript"
        newest = sorted(tdir.glob("part-*.gz"))[-1]
        self.assertTrue(newest.name.startswith("part-0002_0-"))
        self.assertEqual(gzip.decompress(newest.read_bytes()), self.transcript.read_bytes())

    def test_missing_handoff_files(self):
        shutil.rmtree(self.repo / "docs")
        out = self.run_hook("precompact", self.pre())
        self.assertIn("Anweisungen", out)
        meta = json.loads((Path(self.latest()["snapshot_dir"]) / "meta.json")
                          .read_text(encoding="utf-8"))
        self.assertTrue(all(not d["exists"] for d in meta["docs"]
                            if d["file"].startswith("docs/")))
        self.assertIsNone(meta["handoff_excerpt"])

    def test_write_failure_is_logged_and_does_not_block(self):
        blocker = self.tmp / "ist eine datei"
        blocker.write_text("x", encoding="utf-8")
        env = self.env(CLAUDE_HANDOFF_DIR=str(blocker / "unter"))
        out = self.run_hook("precompact", self.pre(), env=env)
        self.assertIn("WARNUNG: Der technische Snapshot ist fehlgeschlagen", out)
        fb = self.fallback_tmp / "claude-handoffs-fallback.log"
        self.assertTrue(fb.is_file())
        entry = json.loads(fb.read_text(encoding="utf-8").splitlines()[-1])
        self.assertFalse(entry["ok"])

    def test_not_a_git_repo(self):
        rmtree(self.repo / ".git")
        out = self.run_hook("precompact", self.pre())
        self.assertIn("Git-Stand nicht ermittelt", out)
        self.assertIn("WARNUNG", out)

    def test_nested_call_guard(self):
        out = self.run_hook("precompact", self.pre(), env=self.env(CONTEXT_GUARD_ACTIVE="1"))
        self.assertEqual(out, "")
        self.assertFalse(self.handoffs.exists())

    def test_two_sessions_are_separated(self):
        self.run_hook("precompact", self.pre(sid="A"))
        self.run_hook("precompact", self.pre(sid="B/../../x"))
        names = sorted(p.name for p in (self.handoffs / "sessions").iterdir())
        self.assertEqual(names[0], "A")
        self.assertTrue(all("/" not in n and ".." not in n for n in names))


class PostCompactAndResumeTests(Base):
    def test_summary_saved_and_resume_context(self):
        wt = self.tmp / "wt zwei"
        git(self.repo, "worktree", "add", "-q", "-b", "feature/x", str(wt))
        (wt / "app.py").write_text("kaputt\n", encoding="utf-8")
        self.run_hook("precompact", self.pre())
        self.run_hook("postcompact", {"session_id": "sess-1", "trigger": "auto",
                                      "hook_event_name": "PostCompact",
                                      "transcript_path": str(self.transcript),
                                      "compact_summary": "Zusammenfassung: PK-99 Review offen"})
        latest = self.latest()
        summary = Path(latest["summary"])
        self.assertIn("PK-99 Review offen", summary.read_text(encoding="utf-8"))
        # zweite Zusammenfassung überschreibt nicht
        self.run_hook("postcompact", {"session_id": "sess-1", "trigger": "auto",
                                      "compact_summary": "zweite"})
        self.assertEqual(len(list(summary.parent.iterdir())), 2)
        self.assertTrue(summary.is_file())

        out = self.run_hook("sessionstart", {"session_id": "sess-1", "source": "compact",
                                             "hook_event_name": "SessionStart"})
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("status.md", ctx)
        self.assertIn("wt zwei [feature/x] (1 Einträge)", ctx)
        self.assertIn("Paket PK-99", ctx)
        self.assertIn("Gesicherte Zusammenfassung", ctx)
        self.assertLess(len(ctx), 10_000)

    def test_empty_summary_is_error_without_file(self):
        self.run_hook("postcompact", {"session_id": "sess-1", "compact_summary": ""})
        self.assertFalse((self.handoffs / "sessions" / "sess-1" / "summaries").exists())
        self.assertFalse(self.log_lines()[-1]["ok"])

    def test_resume_without_snapshot_warns(self):
        out = self.run_hook("sessionstart", {"session_id": "neu", "source": "compact"})
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("WARNUNG: Für diese Session liegt kein technischer Snapshot vor", ctx)

    def test_resume_with_missing_handoff(self):
        (self.repo / "docs" / "HANDOFF.md").unlink()
        self.run_hook("precompact", self.pre())
        out = self.run_hook("sessionstart", {"session_id": "sess-1", "source": "compact"})
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("docs/HANDOFF.md fehlt", ctx)

    def test_sessionstart_other_sources_are_silent(self):
        for src in ("startup", "resume", "clear"):
            self.assertEqual(self.run_hook("sessionstart",
                                           {"session_id": "s", "source": src}), "")


class SettingsTests(unittest.TestCase):
    def test_settings_valid_and_reference_existing_script(self):
        cfg = json.loads(SETTINGS.read_text(encoding="utf-8"))
        self.assertEqual(cfg["autoCompactWindow"], 300000)
        for model in ("claude-opus-5-5", "claude-fable-5-2"):
            self.assertEqual(cfg["modelSettings"][model]["autoCompactWindow"], 300000)
        events = {"PreCompact": "precompact", "PostCompact": "postcompact",
                  "SessionStart": "sessionstart"}
        for event, arg in events.items():
            hook = cfg["hooks"][event][0]["hooks"][0]
            self.assertEqual(hook["type"], "command")
            self.assertEqual(hook["args"][-1], arg)
            self.assertTrue(hook["args"][1].endswith("/.claude/hooks/context_guard.py"))
            self.assertLessEqual(hook["timeout"], 120)
        self.assertEqual(cfg["hooks"]["SessionStart"][0]["matcher"], "compact")
        self.assertTrue(SCRIPT.is_file())


if __name__ == "__main__":
    unittest.main()
