"""Tests für session_handoff.py und die Handoff-Hooks in context_guard.py.

Ausführen (nur Standardbibliothek):
    python -I -m unittest discover -s .claude/hooks/tests -v
Die Claude-CLI wird durch eine Attrappe ersetzt (CLAUDE_HANDOFF_CLAUDE_BIN); es startet
keine echte Session. Der echte Wechsel ist in .claude/hooks/README.md dokumentiert.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[1]
SCRIPT = HOOKS / "session_handoff.py"
GUARD = HOOKS / "context_guard.py"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_context_guard import git, rmtree, tree_digest  # noqa: E402

FAKE = r'''
import json, os, sys
st = os.environ["FAKE_STATE"]
agents_f = os.path.join(st, "agents.json")
with open(os.path.join(st, "calls.log"), "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
agents = json.load(open(agents_f, encoding="utf-8")) if os.path.exists(agents_f) else []
a = sys.argv[1:]
if a[:2] == ["agents", "--json"]:
    print(json.dumps(agents)); sys.exit(0)
if a and a[0] == "stop":
    agents = [x for x in agents if x["id"] != a[1]]
    json.dump(agents, open(agents_f, "w", encoding="utf-8"))
    print("stopped " + a[1]); sys.exit(0)
if "--bg" in a:
    mode = os.environ.get("FAKE_MODE", "ok")
    if mode == "fail":
        sys.stderr.write("Workspace not trusted. Run `claude` once.\n"); sys.exit(1)
    name = a[a.index("-n") + 1]
    if mode == "ok":
        agents.append({"id": "succ1234", "pid": 4242, "cwd": os.getcwd() if False else os.environ["FAKE_CWD"],
                       "kind": "background", "sessionId": "succ1234-0000-4000-8000-000000000000",
                       "name": name, "status": "busy", "state": "working"})
        json.dump(agents, open(agents_f, "w", encoding="utf-8"))
    print("backgrounded · succ1234 · " + name); sys.exit(0)
sys.exit(2)
'''

PRED_SID = "pred5678-0000-4000-8000-000000000000"


class HandoffBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ho test "))
        self.repo = self.tmp / "mein repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "HANDOFF.md").write_text("# Übergabe\n\n## Stand\nPK-99\n",
                                                        encoding="utf-8")
        (self.repo / "app.py").write_text("print(1)\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "start")
        git(self.repo, "checkout", "-q", "-b", "feature/dev")
        self.state = self.tmp / "fake state"
        self.state.mkdir()
        self.fake = self.tmp / "fake claude.py"
        self.fake.write_text(FAKE, encoding="utf-8")
        self.jobs = self.tmp / "jobs"
        (self.jobs / "pred5678").mkdir(parents=True)
        self.set_pred_job("done", 0)
        self.projects = self.tmp / "projects"
        (self.projects / "slug").mkdir(parents=True)
        lines = [{"type": "user", "permissionMode": "auto"},
                 {"type": "assistant", "requestedModel": "claude-fable-5-2", "effort": "high",
                  "message": {"model": "claude-fable-5-2"}},
                 {"type": "assistant", "isSidechain": True, "requestedModel": "claude-haiku-5-5"}]
        (self.projects / "slug" / f"{PRED_SID}.jsonl").write_text(
            "\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
        self.handoffs = self.tmp / "sicherung"
        self.write_agents([self.pred_entry("working", "busy")])

    def tearDown(self):
        rmtree(self.tmp)

    def pred_entry(self, state, status):
        return {"id": "pred5678", "pid": 1111, "cwd": str(self.repo), "kind": "background",
                "sessionId": PRED_SID, "name": "alt", "status": status, "state": state}

    def write_agents(self, agents):
        (self.state / "agents.json").write_text(json.dumps(agents), encoding="utf-8")

    def agents(self):
        return json.loads((self.state / "agents.json").read_text(encoding="utf-8"))

    def calls(self):
        p = self.state / "calls.log"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def set_pred_job(self, state, tasks):
        (self.jobs / "pred5678" / "state.json").write_text(json.dumps(
            {"state": state, "inFlight": {"tasks": tasks, "kinds": ["local_bash"] * tasks},
             "respawnFlags": ["--permission-mode", "auto", "--model", "opus"]}), encoding="utf-8")

    def env(self, as_successor=False, mode="ok", **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        env.update(CLAUDE_HANDOFF_CLAUDE_BIN=str(self.fake), CLAUDE_HANDOFF_JOBS_DIR=str(self.jobs),
                   CLAUDE_HANDOFF_PROJECTS_DIR=str(self.projects),
                   CLAUDE_HANDOFF_DIR=str(self.handoffs), CLAUDE_PROJECT_DIR=str(self.repo),
                   CLAUDE_HANDOFF_CONFIRM_S="2", CLAUDE_HANDOFF_POLL_S="0.2",
                   FAKE_STATE=str(self.state), FAKE_MODE=mode, FAKE_CWD=str(self.repo))
        if as_successor:
            env.update(CLAUDE_CODE_SESSION_ID="succ1234-0000-4000-8000-000000000000",
                       CLAUDE_JOB_DIR=str(self.jobs / "succ1234"))
        else:
            env.update(CLAUDE_CODE_SESSION_ID=PRED_SID, CLAUDE_JOB_DIR=str(self.jobs / "pred5678"))
        env.update(extra)
        return env

    def run_ho(self, *args, **kw):
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True,
                           cwd=self.repo, env=self.env(**kw), timeout=120)
        out = json.loads(r.stdout.decode("utf-8"))
        return r.returncode, out

    def run_hook(self, event, payload, **kw):
        r = subprocess.run([sys.executable, "-I", str(GUARD), event],
                           input=json.dumps(payload).encode(), capture_output=True,
                           cwd=self.repo, env=self.env(**kw), timeout=60)
        self.assertEqual(r.returncode, 0)
        return r.stdout.decode("utf-8")

    def prepared(self, brief=True):
        rc, out = self.run_ho("prepare")
        self.assertEqual(rc, 0, out)
        hdir = Path(out["handoff_dir"])
        if brief:
            (hdir / "brief.md").write_text("# Fortsetzungsauftrag\n" + "Nächster Schritt: x. " * 20,
                                           encoding="utf-8")
        return hdir, out

    def events(self, hdir, name):
        return sorted((hdir / "events").glob(f"*_{name}.json")) if (hdir / "events").is_dir() else []


class TestPrepareLaunch(HandoffBase):
    def test_handoff_without_agents_launches_fresh_session(self):
        hdir, out = self.prepared()
        self.assertEqual(out["predecessor"]["kind"], "background")
        self.assertEqual(out["predecessor"]["short_id"], "pred5678")
        self.assertEqual(out["settings"]["model"], "claude-fable-5-2")  # Seitenkette ignoriert
        self.assertEqual(out["settings"]["effort"], "high")
        self.assertEqual(out["settings"]["permission_mode"], "auto")
        self.assertTrue((Path(out["snapshot"]) / "status.md").is_file())
        rc, res = self.run_ho("launch", str(hdir))
        self.assertEqual(rc, 0, res)
        self.assertEqual(res["successor"]["short_id"], "succ1234")
        bg = [c for c in self.calls() if "--bg" in c][0]
        self.assertNotIn("--resume", bg)
        self.assertNotIn("--continue", bg)
        for flag, val in (("--model", "claude-fable-5-2"), ("--effort", "high"),
                          ("--permission-mode", "auto")):
            self.assertEqual(bg[bg.index(flag) + 1], val)
        cfg = json.loads(Path(bg[bg.index("--settings") + 1]).read_text(encoding="utf-8"))
        self.assertEqual(cfg, {"worktree": {"bgIsolation": "none"}})
        self.assertIn("session_handoff.py resume", bg[-1])
        self.assertIn(hdir.name, bg[-1])
        rec = json.loads((hdir / "handoff.json").read_text(encoding="utf-8"))
        self.assertEqual(rec["status"], "launched")
        ptr = json.loads((self.handoffs / "handoffs" / "PENDING.json").read_text(encoding="utf-8"))
        self.assertEqual(ptr["status"], "launched")
        self.assertFalse([c for c in self.calls() if c[0] == "stop"])  # Vorgänger unberührt

    def test_uncommitted_worktree_changes_untouched(self):
        wt = self.tmp / "wt eins"
        git(self.repo, "worktree", "add", "-q", "-b", "feature/wt", str(wt))
        (wt / "app.py").write_text("print('unfertig')\n", encoding="utf-8")
        (wt / "neu.py").write_text("x = 1\n", encoding="utf-8")
        before_wt, before_repo = tree_digest(wt), tree_digest(self.repo)
        hdir, out = self.prepared()
        rc, res = self.run_ho("launch", str(hdir))
        self.assertEqual(rc, 0, res)
        self.assertEqual(tree_digest(wt), before_wt)
        self.assertEqual(tree_digest(self.repo), before_repo)
        status = (Path(out["snapshot"]) / "status.md").read_text(encoding="utf-8")
        self.assertIn("wt eins", status)
        self.assertTrue(list((Path(out["snapshot"]) / "git").glob("*.patch")))

    def test_failed_start_keeps_everything_and_allows_retry(self):
        hdir, _ = self.prepared()
        rc, res = self.run_ho("launch", str(hdir), mode="fail")
        self.assertEqual(rc, 1)
        self.assertEqual(res["status"], "launch_failed")
        self.assertIn("not trusted", res["error"])
        self.assertIn("Set-Location", res["manual"])
        self.assertIn("claude --model claude-fable-5-2", res["manual"])
        self.assertIn("prompt.md", res["manual"])
        self.assertTrue((hdir / "prompt.md").is_file())
        self.assertFalse([c for c in self.calls() if c[0] == "stop"])
        self.assertEqual([a["id"] for a in self.agents()], ["pred5678"])
        rc, res = self.run_ho("launch", str(hdir))  # erneuter Versuch erlaubt
        self.assertEqual(rc, 0, res)

    def test_silent_start_counts_as_failure(self):
        hdir, _ = self.prepared()
        rc, res = self.run_ho("launch", str(hdir), mode="silent")
        self.assertEqual(rc, 1)
        self.assertEqual(res["status"], "launch_failed")

    def test_no_second_launch_and_no_second_manager(self):
        hdir, _ = self.prepared()
        self.assertEqual(self.run_ho("launch", str(hdir))[0], 0)
        rc, res = self.run_ho("launch", str(hdir))
        self.assertEqual(rc, 1)
        self.assertIn("kein zweiter Start", res["error"])
        # Ein neuer Handoff, während die Nachfolgerin im selben Ordner arbeitet: abgelehnt.
        hdir2, out2 = self.prepared()
        self.assertEqual(out2["other_sessions_active"][0]["id"], "succ1234")
        rc, res = self.run_ho("launch", str(hdir2))
        self.assertEqual(rc, 1)
        self.assertIn("kein zweiter manager", res["error"].lower())
        self.assertEqual(sum(1 for c in self.calls() if "--bg" in c), 1)

    def test_idle_session_elsewhere_does_not_block(self):
        other = {"id": "else0001", "cwd": str(self.tmp / "anderes"), "kind": "background",
                 "sessionId": "x", "state": "working", "status": "busy"}
        self.write_agents([self.pred_entry("working", "busy"), other])
        hdir, _ = self.prepared()
        self.assertEqual(self.run_ho("launch", str(hdir))[0], 0)

    def test_preconditions_brief_and_handoff_doc(self):
        hdir, _ = self.prepared(brief=False)
        rc, res = self.run_ho("launch", str(hdir))
        self.assertEqual(rc, 1)
        self.assertIn("brief.md", res["error"])
        (hdir / "brief.md").write_text("x" * 300, encoding="utf-8")
        old = time.time() - 3 * 3600
        os.utime(self.repo / "docs" / "HANDOFF.md", (old, old))
        rc, res = self.run_ho("launch", str(hdir))
        self.assertEqual(rc, 1)
        self.assertIn("HANDOFF.md", res["error"])
        self.assertFalse([c for c in self.calls() if "--bg" in c])


class TestResume(HandoffBase):
    def launched(self):
        hdir, _ = self.prepared()
        self.assertEqual(self.run_ho("launch", str(hdir))[0], 0)
        return hdir

    def test_running_codex_task_defers_stop(self):
        hdir = self.launched()
        # Gemessen: laufende Hintergrundaufgabe -> status busy, state done
        self.write_agents([self.pred_entry("done", "busy")] + self.agents()[1:])
        self.set_pred_job("done", 1)
        rc, res = self.run_ho("resume", str(hdir), "--wait", "0", as_successor=True)
        self.assertEqual(rc, 0, res)
        self.assertIn("Hintergrundaufgabe", res["predecessor"])
        self.assertFalse([c for c in self.calls() if c[0] == "stop"])
        self.assertIn("pred5678", [a["id"] for a in self.agents()])

    def test_busy_predecessor_not_stopped(self):
        hdir = self.launched()
        rc, res = self.run_ho("resume", str(hdir), "--wait", "0", as_successor=True)
        self.assertIn("arbeitet noch", res["predecessor"])
        self.assertFalse([c for c in self.calls() if c[0] == "stop"])

    def test_idle_predecessor_stopped_once(self):
        hdir = self.launched()
        self.write_agents([self.pred_entry("done", "idle")] + self.agents()[1:])
        rc, res = self.run_ho("resume", str(hdir), "--wait", "0", as_successor=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual([c for c in self.calls() if c[0] == "stop"], [["stop", "pred5678"]])
        self.assertEqual([a["id"] for a in self.agents()], ["succ1234"])
        rc, res = self.run_ho("resume", str(hdir), "--wait", "0", as_successor=True)
        self.assertIn("läuft nicht mehr", res["predecessor"])
        self.assertEqual(len([c for c in self.calls() if c[0] == "stop"]), 1)

    def test_resume_refused_in_predecessor_and_ignored_in_stranger(self):
        hdir = self.launched()
        rc, res = self.run_ho("resume", str(hdir))
        self.assertEqual(rc, 1)
        rc, res = self.run_ho("resume", str(hdir), "--wait", "0", as_successor=True,
                              CLAUDE_CODE_SESSION_ID="fremd", CLAUDE_JOB_DIR=str(self.jobs / "fremd"))
        self.assertFalse(res["is_successor"])
        self.assertFalse([c for c in self.calls() if c[0] == "stop"])

    def test_interactive_predecessor_never_stopped(self):
        self.write_agents([dict(self.pred_entry("idle", "idle"), kind="interactive", id="ia000001")])
        rc, out = self.run_ho("prepare", CLAUDE_JOB_DIR="")
        hdir = Path(out["handoff_dir"])
        self.assertEqual(out["predecessor"]["kind"], "interactive")
        (hdir / "brief.md").write_text("y" * 300, encoding="utf-8")
        rc, res = self.run_ho("launch", str(hdir), CLAUDE_JOB_DIR="")
        self.assertEqual(rc, 0, res)
        self.assertIn("/exit", res["predecessor_end"])
        rc, res = self.run_ho("resume", str(hdir), "--wait", "0", as_successor=True)
        self.assertIn("interaktiv", res["predecessor"])
        self.assertFalse([c for c in self.calls() if c[0] == "stop"])
        rc, res = self.run_ho("next-attach", "--predecessor", PRED_SID)
        self.assertEqual(res["attach"], "succ1234")
        rc, res = self.run_ho("next-attach", "--predecessor", "andere")
        self.assertFalse(res["ok"])


class TestHooks(HandoffBase):
    def test_startup_hook_marks_successor_only(self):
        hdir, _ = self.prepared()
        self.run_ho("launch", str(hdir))
        none = self.run_hook("sessionstart", {"session_id": "fremd", "source": "startup",
                                              "cwd": str(self.repo)})
        self.assertEqual(none, "")
        out = self.run_hook("sessionstart", {"session_id": "succ1234-0000-4000-8000-000000000000",
                                             "source": "startup", "cwd": str(self.repo)})
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("frischem Kontext", ctx)
        self.assertIn(hdir.name, ctx)
        self.assertEqual(len(self.events(hdir, "sessionstart")), 1)
        # resume oder clear sind keine frische Nachfolge
        self.assertEqual(self.run_hook("sessionstart", {"session_id": "succ1234-0000-4000-8000-000000000000",
                                                        "source": "resume"}), "")

    def test_startup_hook_without_handoff_is_silent(self):
        self.assertEqual(self.run_hook("sessionstart", {"session_id": "a", "source": "startup"}), "")

    def test_sessionend_records_predecessor_end(self):
        hdir, _ = self.prepared()
        self.run_ho("launch", str(hdir))
        self.run_hook("sessionend", {"session_id": PRED_SID, "reason": "other"})
        self.run_hook("sessionend", {"session_id": "fremd", "reason": "other"})
        self.assertEqual(len(self.events(hdir, "predecessor_end")), 1)


if __name__ == "__main__":
    unittest.main()
