#!/usr/bin/env python3
"""Sessionwechsel für den Projekt-Skill /handoff (E-36).

Aufruf (aus .claude/skills/handoff/SKILL.md bzw. von der Nachfolge-Session):
    python -I .claude/hooks/session_handoff.py prepare
    python -I .claude/hooks/session_handoff.py launch <handoff-ordner>
    python -I .claude/hooks/session_handoff.py resume <handoff-ordner>
    python -I .claude/hooks/session_handoff.py status [<handoff-ordner>]
    python -I .claude/hooks/session_handoff.py next-attach --predecessor <session-id>

Ablauf:
- prepare: technischer Snapshot über context_guard (Trigger "handoff"), Erkennung von
  Modell, Effort, Rechtemodus und Sessionart, Liste aktiver Claude-Sessions; legt
  .local/claude-handoffs/handoffs/<zeit>_<sid>/handoff.json an.
- launch: prüft Vorbedingungen (Kurzauftrag brief.md vorhanden, docs/HANDOFF.md
  aktuell, kein zweiter arbeitender Manager im Projekt, Handoff noch nicht
  gestartet) und startet eine NEUE Hintergrund-Session mit `claude --bg` und
  frischem Kontext. Prüft per `claude agents --json`, dass sie läuft. Der Vorgänger
  wird hier nie beendet. Scheitert der Start, bleibt alles erhalten und ein
  manueller Befehl wird ausgegeben.
- resume: läuft in der Nachfolge-Session. Bestätigt den Start und beendet eine
  Hintergrund-Vorgängersession mit dem offiziellen `claude stop` erst, wenn sie
  nicht mehr arbeitet und keine Hintergrundaufgaben mehr hat. Ihr Transkript
  bleibt erhalten. Interaktive Vorgänger beendet der Nutzer selbst mit /exit.

Grundsätze: nur Standardbibliothek, kein Prozessabschuss, keine Löschung, keine
Änderung an Projektdateien außer unter dem Sicherungsordner, Git nur lesend.
Bestehende Dateien werden nie überschrieben; nur handoff.json (Zustand) und die
Zeiger werden atomar ersetzt.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import context_guard as cg  # noqa: E402

VERSION = 1
BRIEF_MIN_CHARS = 200
DOC_MAX_AGE_S = 2 * 3600          # docs/HANDOFF.md muss in den letzten 2 h geändert sein
AGENTS_TIMEOUT = 30
LAUNCH_TIMEOUT = 90
CONFIRM_SECONDS = float(os.environ.get("CLAUDE_HANDOFF_CONFIRM_S", 45))  # Warten auf `claude agents`
RETIRE_WAIT_S = 90                # resume wartet so lange auf einen untätigen Vorgänger
                                  # (unter der 2-min-Grenze des Bash-Werkzeugs)
POLL_S = float(os.environ.get("CLAUDE_HANDOFF_POLL_S", 3))
ACTIVE_STATES = {"working", "busy", "starting", "running"}
# Umgebungsvariablen der laufenden Session, die nicht an die neue vererbt werden.
SCRUB_ENV = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_JOB_DIR", "CLAUDE_PID",
             "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_MESSAGING_SOCKET",
             "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_EFFORT", "CLAUDE_CODE_SESSION_ATTENDED",
             "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_ALT_SCREEN_FULL_REPAINT",
             "CLAUDE_CODE_HOST_SHORT_TEMP_DIRS", cg.GUARD_ENV)
MODEL_ALIASES = (("fable", "fable"), ("opus", "opus"), ("sonnet", "sonnet"), ("haiku", "haiku"))


class HandoffError(Exception):
    pass


# --------------------------------------------------------------------------
# Hilfen
# --------------------------------------------------------------------------

def norm_path(p: str | os.PathLike) -> str:
    return os.path.normcase(os.path.normpath(str(p))).rstrip("\\/")


def handoffs_root(proj: Path) -> Path:
    return cg.base_dir(proj) / "handoffs"


def claude_bin() -> str:
    env = os.environ.get("CLAUDE_HANDOFF_CLAUDE_BIN")  # nur für Tests
    if env:
        return env
    found = shutil.which("claude")
    if found:
        return found
    exe = os.environ.get("CLAUDE_CODE_EXECPATH")
    if exe and Path(exe).is_file():
        return exe
    raise HandoffError("claude-CLI nicht gefunden (PATH, CLAUDE_CODE_EXECPATH)")


def clean_env() -> dict:
    env = dict(os.environ)
    for k in SCRUB_ENV:
        env.pop(k, None)
    return env


def run_claude(args: list[str], timeout: int, cwd: Path | None = None) -> subprocess.CompletedProcess:
    exe = claude_bin()
    cmd = [exe, *args]
    if exe.lower().endswith(".py"):  # Test-Attrappe
        cmd = [sys.executable, "-I", exe, *args]
    return subprocess.run(cmd, capture_output=True, timeout=timeout, env=clean_env(),
                          cwd=str(cwd) if cwd else None, stdin=subprocess.DEVNULL,
                          creationflags=cg.NO_WINDOW)


def list_sessions() -> list[dict]:
    r = run_claude(["agents", "--json"], AGENTS_TIMEOUT)
    if r.returncode != 0:
        raise HandoffError("claude agents --json fehlgeschlagen: " +
                           r.stderr.decode("utf-8", "replace")[:300])
    data = json.loads(r.stdout.decode("utf-8", "replace") or "[]")
    return data if isinstance(data, list) else []


def jobs_dir() -> Path:
    env = os.environ.get("CLAUDE_HANDOFF_JOBS_DIR")  # nur für Tests
    return Path(env) if env else Path.home() / ".claude" / "jobs"


def job_state(short_id: str) -> dict | None:
    return cg.read_json(jobs_dir() / short_id / "state.json")


def is_active(entry: dict) -> bool:
    """Arbeitet die Session gerade an einem Zug? Maßgeblich ist `state`.

    `status: busy` bei `state: done` bedeutet nur laufende Hintergrundaufgaben
    (gemessen 12.11.2026, CLI 2.1.322); die prüft resume getrennt über inFlight.
    """
    state = str(entry.get("state") or "").lower()
    if state:
        return state in ACTIVE_STATES
    return str(entry.get("status", "")).lower() == "busy"


def find_transcript(sid: str) -> Path | None:
    if not sid:
        return None
    root = Path(os.environ.get("CLAUDE_HANDOFF_PROJECTS_DIR")
                or Path.home() / ".claude" / "projects")
    try:
        for p in root.glob(f"*/{sid}.jsonl"):
            return p
    except OSError:
        pass
    return None


def session_settings(transcript: Path | None) -> dict:
    """Zuletzt verwendetes Modell, Effort und Rechtemodus aus dem Transkript."""
    out: dict = {}
    if not transcript or not transcript.is_file():
        return out
    try:
        with open(transcript, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"requestedModel"' not in line and '"effort"' not in line \
                        and '"permissionMode"' not in line:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("isSidechain"):
                    continue
                msg = o.get("message") if isinstance(o.get("message"), dict) else {}
                model = o.get("requestedModel") or msg.get("model")
                if o.get("type") == "assistant" and model:
                    out["model"] = str(model)
                if o.get("type") == "assistant" and o.get("effort"):
                    out["effort"] = str(o["effort"])
                if o.get("permissionMode"):
                    out["permission_mode"] = str(o["permissionMode"])
    except OSError:
        pass
    return out


def model_flag(model: str | None) -> str | None:
    if not model:
        return None
    if re.fullmatch(r"[A-Za-z0-9._\[\]-]+", model):
        return model
    return None


def self_identity(proj: Path, sessions: list[dict]) -> dict:
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    job = os.environ.get("CLAUDE_JOB_DIR", "")
    ident = {"session_id": sid or None, "kind": "unknown", "short_id": None, "pid": None}
    if job:
        ident["short_id"] = Path(job).name
        ident["kind"] = "background"
    for e in sessions:
        if (sid and e.get("sessionId") == sid) or (ident["short_id"] and
                                                    e.get("id") == ident["short_id"]):
            ident["kind"] = e.get("kind") or ident["kind"]
            ident["short_id"] = e.get("id") or ident["short_id"]
            ident["pid"] = e.get("pid")
            ident["session_id"] = ident["session_id"] or e.get("sessionId")
    if ident["kind"] == "unknown" and sid:
        ident["kind"] = "interactive"
    return ident


def is_self(entry: dict, ident: dict) -> bool:
    return bool((ident.get("short_id") and entry.get("id") == ident["short_id"]) or
                (ident.get("session_id") and entry.get("sessionId") == ident["session_id"]))


def other_managers(proj: Path, sessions: list[dict], ident: dict) -> tuple[list, list]:
    """Aktive bzw. untätige Claude-Sessions im selben Projektordner (ohne diese)."""
    me = norm_path(proj)
    active, idle = [], []
    for e in sessions:
        if is_self(e, ident) or norm_path(e.get("cwd", "")) != me:
            continue
        (active if is_active(e) else idle).append(
            {k: e.get(k) for k in ("id", "kind", "name", "state", "status", "sessionId")})
    return active, idle


def save_record(hdir: Path, rec: dict) -> None:
    rec["updated_utc"] = cg.now_utc().isoformat()
    cg.write_pointer(hdir / "handoff.json", rec)


def load_record(hdir: Path) -> dict:
    rec = cg.read_json(hdir / "handoff.json")
    if not isinstance(rec, dict):
        raise HandoffError(f"kein gültiges handoff.json in {hdir}")
    return rec


def write_event(hdir: Path, name: str, obj: dict) -> Path:
    edir = hdir / "events"
    edir.mkdir(exist_ok=True)
    t = cg.now_utc()
    obj = {"time_utc": t.isoformat(), **obj}
    for i in range(100):
        p = edir / (f"{cg.stamp(t)}_{name}" + (f"_{i}" if i else "") + ".json")
        try:
            cg.write_new(p, json.dumps(obj, ensure_ascii=False, indent=2, default=str))
            return p
        except FileExistsError:
            continue
    raise HandoffError("kein freier Ereignisname")


def rel(proj: Path, p: Path) -> str:
    try:
        return str(p.relative_to(proj)).replace("\\", "/")
    except ValueError:
        return str(p)


def resolve_hdir(proj: Path, arg: str | None) -> Path:
    if arg:
        p = Path(arg)
        return p if p.is_absolute() else proj / p
    ptr = cg.read_json(handoffs_root(proj) / "PENDING.json")
    if not ptr or not ptr.get("handoff_dir"):
        raise HandoffError("kein Handoff-Ordner angegeben und kein PENDING.json vorhanden")
    return Path(ptr["handoff_dir"])


# --------------------------------------------------------------------------
# prepare
# --------------------------------------------------------------------------

def cmd_prepare(proj: Path, args) -> dict:
    t = cg.now_utc()
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    errors: list[str] = []
    try:
        sessions = list_sessions()
    except Exception as exc:
        sessions = []
        errors.append(f"Sessionliste: {exc}")
    ident = self_identity(proj, sessions)
    transcript = find_transcript(sid)
    settings = session_settings(transcript)
    if ident["short_id"]:
        st = job_state(ident["short_id"]) or {}
        flags = st.get("respawnFlags") or []
        for flag, key in (("--model", "model"), ("--effort", "effort"),
                          ("--permission-mode", "permission_mode")):
            if flag in flags and flags.index(flag) + 1 < len(flags):
                settings.setdefault(key, flags[flags.index(flag) + 1])
    settings.setdefault("effort", os.environ.get("CLAUDE_EFFORT") or None)
    base = cg.base_dir(proj)
    snap = cg.on_precompact({"session_id": sid or "unbekannt", "trigger": "handoff",
                             "transcript_path": str(transcript) if transcript else None,
                             "cwd": str(proj)}, proj, base)
    errors += [f"Snapshot: {e}" for e in snap.get("errors", [])]
    hdir = cg.unique_dir(handoffs_root(proj), f"{cg.stamp(t)}_{cg.safe_id(sid)[:8]}")
    active, idle = other_managers(proj, sessions, ident)
    rec = {"version": VERSION, "status": "prepared", "created_utc": t.isoformat(),
           "project_dir": str(proj), "handoff_dir": str(hdir),
           "predecessor": {**ident, "transcript": str(transcript) if transcript else None},
           "settings": settings, "snapshot_dir": snap.get("snapshot"),
           "other_sessions_active": active, "other_sessions_idle": idle,
           "errors": errors}
    save_record(hdir, rec)
    return {"ok": True, "handoff_dir": str(hdir), "brief": str(hdir / "brief.md"),
            "snapshot": snap.get("snapshot"), "predecessor": ident, "settings": settings,
            "other_sessions_active": active, "other_sessions_idle": idle,
            "warnings": errors,
            "next": f"brief.md schreiben, dann: python -I .claude/hooks/session_handoff.py "
                    f"launch \"{rel(proj, hdir)}\""}


# --------------------------------------------------------------------------
# launch
# --------------------------------------------------------------------------

def build_prompt(proj: Path, hdir: Path, rec: dict) -> str:
    h = rel(proj, hdir)
    pred = rec["predecessor"]
    return " ".join([
        "Neue Manager-Session nach /handoff (frischer Kontext, kein --resume).",
        f"Übergabeordner: {h}.",
        f"Vorgänger: {pred.get('kind')} {pred.get('short_id') or pred.get('session_id')}.",
        "Schritt 1: Führe aus: python -I .claude/hooks/session_handoff.py resume",
        f"\"{h}\" und folge seiner Ausgabe (bestätigt den Start und beendet den Vorgänger",
        "nur sicher; nichts sonst beenden).",
        "Schritt 2: Lies CLAUDE.md vollständig, dann docs/HANDOFF.md, docs/STATUS.md,",
        f"docs/TASKS.md, docs/DECISIONS.md (Kopf und neueste Einträge) und {h}/brief.md.",
        "Schritt 3: Prüfe git status, git worktree list und die im Brief genannten",
        "Worktrees; uncommittete Änderungen bleiben unangetastet.",
        "Schritt 4: Laufende Codex- oder Claude-Aufgaben aus Brief und HANDOFF NICHT neu",
        "starten; ihren Fortschritt über Protokoll- und Berichtsdateien verfolgen (ihre",
        "Abschlussmeldung erreicht nur den Vorgänger).",
        "Schritt 5: Arbeite eigenständig mit dem im Brief genannten nächsten Schritt",
        "weiter (CLAUDE.md, E-30). Bei Widerspruch zwischen Brief und Git/Dateien gelten",
        "Git und Dateien.",
    ])


def manual_command(rec: dict, prompt_file: Path) -> str:
    s = rec.get("settings") or {}
    parts = [f"Set-Location '{rec.get('project_dir')}';", "claude"]
    if model_flag(s.get("model")):
        parts += ["--model", s["model"]]
    if s.get("effort"):
        parts += ["--effort", s["effort"]]
    if s.get("permission_mode"):
        parts += ["--permission-mode", s["permission_mode"]]
    return " ".join(parts) + f" (Get-Content -Raw -Encoding utf8 '{prompt_file}')"


def cmd_launch(proj: Path, args) -> dict:
    hdir = resolve_hdir(proj, args.handoff_dir)
    rec = load_record(hdir)
    if rec.get("status") not in ("prepared", "launch_failed"):
        raise HandoffError(f"Handoff hat Status {rec.get('status')!r}; kein zweiter Start "
                           "(siehe status). Für einen neuen Wechsel erneut prepare ausführen.")
    brief = hdir / "brief.md"
    if not brief.is_file() or len(brief.read_text(encoding="utf-8").strip()) < BRIEF_MIN_CHARS:
        raise HandoffError(f"{brief} fehlt oder ist kürzer als {BRIEF_MIN_CHARS} Zeichen")
    handoff_md = proj / "docs" / "HANDOFF.md"
    if not args.skip_doc_check:
        if not handoff_md.is_file():
            raise HandoffError("docs/HANDOFF.md fehlt")
        age = time.time() - handoff_md.stat().st_mtime
        if age > DOC_MAX_AGE_S:
            raise HandoffError(f"docs/HANDOFF.md ist {int(age // 60)} min alt; erst "
                               "aktualisieren (Phase A), dann launch")
    sessions = list_sessions()
    ident = self_identity(proj, sessions)
    active, _idle = other_managers(proj, sessions, ident)
    if active and not args.allow_other_active:
        raise HandoffError("weitere arbeitende Claude-Session im Projektordner: " +
                           ", ".join(f"{a['id']} ({a.get('name')}, {a.get('state')})"
                                     for a in active) +
                           ". Kein zweiter Manager; erst klären.")
    prompt = build_prompt(proj, hdir, rec)
    prompt_file = hdir / "prompt.md"
    if not prompt_file.exists():
        cg.write_new(prompt_file, prompt + "\n")
    s = rec.get("settings") or {}
    name = "Manager " + _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    # Wie die bisherige Manager-Session im gemeinsamen Checkout arbeiten: ohne diese
    # Einstellung blockiert Claude Code Edit/Write einer --bg-Session außerhalb eines
    # Worktrees (bgIsolation). Gilt nur für die neue Session, nicht projektweit.
    succ_settings = hdir / "successor-settings.json"
    if not succ_settings.exists():
        cg.write_new(succ_settings, json.dumps({"worktree": {"bgIsolation": "none"}}))
    cargs = ["--bg", "-n", name, "--settings", str(succ_settings)]
    if model_flag(s.get("model")):
        cargs += ["--model", s["model"]]
    if s.get("effort"):
        cargs += ["--effort", str(s["effort"])]
    if s.get("permission_mode"):
        cargs += ["--permission-mode", str(s["permission_mode"])]
    cargs.append(prompt)
    before = {e.get("id") for e in sessions}
    rec.update(status="launching", launch_started_utc=cg.now_utc().isoformat(),
               launch_args=cargs[:-1], session_name=name)
    save_record(hdir, rec)
    cg.write_pointer(handoffs_root(proj) / "PENDING.json",
                     {"handoff_dir": str(hdir), "status": "launching",
                      "predecessor": rec["predecessor"], "updated_utc": cg.now_utc().isoformat()})
    out = err = ""
    rc = None
    try:
        r = run_claude(cargs, LAUNCH_TIMEOUT, cwd=proj)
        rc = r.returncode
        out = r.stdout.decode("utf-8", "replace")
        err = r.stderr.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired, HandoffError) as exc:
        err = f"{type(exc).__name__}: {exc}"
    cg.write_new(hdir / f"launch_{cg.stamp(cg.now_utc())}.log",
                 f"rc={rc}\n--- stdout\n{out}\n--- stderr\n{err}\n")
    m = re.search(r"backgrounded\s*·\s*([0-9a-f]{6,})", out)
    short = m.group(1) if m else None
    found = None
    deadline = time.monotonic() + CONFIRM_SECONDS
    while rc == 0 and time.monotonic() < deadline:
        try:
            for e in list_sessions():
                if (short and e.get("id") == short) or (not short and e.get("id") not in before
                                                        and e.get("name") == name):
                    found = e
        except Exception:
            pass
        if found:
            break
        time.sleep(POLL_S)
    if rc == 0 and found and str(found.get("state", "")).lower() not in ("failed", "error"):
        rec.update(status="launched", launched_utc=cg.now_utc().isoformat(),
                   successor={"short_id": found.get("id"), "session_id": found.get("sessionId"),
                              "pid": found.get("pid"), "name": name,
                              "state_at_launch": found.get("state")})
        save_record(hdir, rec)
        cg.write_pointer(handoffs_root(proj) / "PENDING.json",
                         {"handoff_dir": str(hdir), "status": "launched",
                          "predecessor": rec["predecessor"], "successor": rec["successor"],
                          "updated_utc": cg.now_utc().isoformat()})
        pred = rec["predecessor"]
        if pred.get("kind") == "background":
            end = ("Die bisherige Hintergrund-Session wird von der neuen Session mit "
                   "`claude stop` beendet, sobald sie untätig ist. Keine weiteren Werkzeug"
                   "aufrufe mehr in dieser Session.")
        else:
            end = (f"Diese interaktive Session mit /exit beenden. Danach: claude attach "
                   f"{found.get('id')} (der Starter claude-manager.ps1 macht das automatisch).")
        return {"ok": True, "status": "launched", "successor": rec["successor"],
                "attach": f"claude attach {found.get('id')}", "predecessor_end": end}
    rec.update(status="launch_failed", launch_failed_utc=cg.now_utc().isoformat(),
               launch_error=(err or out)[-800:], launch_rc=rc)
    save_record(hdir, rec)
    cg.write_pointer(handoffs_root(proj) / "PENDING.json",
                     {"handoff_dir": str(hdir), "status": "launch_failed",
                      "predecessor": rec["predecessor"], "updated_utc": cg.now_utc().isoformat()})
    return {"ok": False, "status": "launch_failed", "rc": rc,
            "error": (err or out).strip()[-600:] or "neue Session nicht in claude agents gefunden",
            "manual": manual_command(rec, prompt_file),
            "hint": "Diese Session läuft weiter; nichts wurde beendet. Manuell in einem "
                    "neuen Terminal im Projektordner starten oder launch erneut ausführen."}


# --------------------------------------------------------------------------
# resume (in der Nachfolge-Session)
# --------------------------------------------------------------------------

def cmd_resume(proj: Path, args) -> dict:
    hdir = resolve_hdir(proj, args.handoff_dir)
    rec = load_record(hdir)
    my_sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    my_job = Path(os.environ["CLAUDE_JOB_DIR"]).name if os.environ.get("CLAUDE_JOB_DIR") else None
    succ = rec.get("successor") or {}
    pred = rec.get("predecessor") or {}
    is_succ = bool((my_job and my_job == succ.get("short_id")) or
                   (my_sid and my_sid == succ.get("session_id")))
    if pred.get("session_id") and my_sid == pred.get("session_id"):
        raise HandoffError("resume läuft in der Vorgängersession; nur die neue Session darf das")
    write_event(hdir, "resume", {"session_id": my_sid, "job": my_job, "is_successor": is_succ,
                                 "record_status": rec.get("status")})
    result = {"ok": True, "handoff_dir": str(hdir), "is_successor": is_succ,
              "brief": str(hdir / "brief.md"), "snapshot": rec.get("snapshot_dir")}
    if not is_succ:
        result["warning"] = ("Diese Session ist nicht als Nachfolger eingetragen; Vorgänger "
                             "wird nicht angefasst.")
        return result
    if pred.get("kind") != "background" or not pred.get("short_id"):
        result["predecessor"] = ("interaktiv: der Nutzer beendet sie mit /exit; hier "
                                 "nichts zu tun")
        write_event(hdir, "retire", {"action": "none", "reason": "interactive"})
        return result
    pid = pred["short_id"]
    deadline = time.monotonic() + (args.wait if args.wait is not None else RETIRE_WAIT_S)
    reason = ""
    while True:
        try:
            entry = next((e for e in list_sessions() if e.get("id") == pid), None)
        except Exception as exc:
            entry, reason = None, f"Sessionliste: {exc}"
            break
        if entry is None:
            result["predecessor"] = f"{pid} läuft nicht mehr; nichts zu tun"
            write_event(hdir, "retire", {"action": "none", "reason": "not running"})
            return result
        st = job_state(pid) or {}
        inflight = (st.get("inFlight") or {}).get("tasks") or 0
        idle = not is_active(entry) and str(st.get("state", "")).lower() not in ACTIVE_STATES
        if idle and inflight and not args.allow_inflight:
            reason = (f"Vorgänger {pid} hat {inflight} laufende Hintergrundaufgabe(n) "
                      f"({', '.join((st.get('inFlight') or {}).get('kinds') or [])}).")
            break
        if idle:
            r = run_claude(["stop", pid], AGENTS_TIMEOUT)
            ok = r.returncode == 0
            write_event(hdir, "retire", {"action": "stop", "ok": ok, "inflight": inflight,
                                         "stdout": r.stdout.decode("utf-8", "replace")[-300:],
                                         "stderr": r.stderr.decode("utf-8", "replace")[-300:]})
            result["predecessor"] = (f"{pid} mit claude stop beendet (Transkript bleibt, "
                                     f"claude attach {pid} öffnet es wieder)" if ok else
                                     f"claude stop {pid} fehlgeschlagen; Vorgänger läuft weiter")
            result["ok"] = ok
            return result
        if time.monotonic() >= deadline:
            reason = f"Vorgänger {pid} arbeitet noch (state {entry.get('state')})."
            break
        time.sleep(POLL_S)
    write_event(hdir, "retire", {"action": "deferred", "reason": reason})
    result["predecessor"] = (reason + " Nicht beendet. Später erneut ausführen: python -I "
                             f".claude/hooks/session_handoff.py resume \"{rel(proj, hdir)}\". "
                             "Laufende Codex-Aufgaben bleiben unberührt.")
    return result


# --------------------------------------------------------------------------
# status, next-attach
# --------------------------------------------------------------------------

def cmd_status(proj: Path, args) -> dict:
    hdir = resolve_hdir(proj, args.handoff_dir)
    rec = load_record(hdir)
    events = []
    edir = hdir / "events"
    if edir.is_dir():
        for p in sorted(edir.glob("*.json")):
            events.append({"file": p.name, **(cg.read_json(p) or {})})
    return {"ok": True, "record": rec, "events": events}


def cmd_next_attach(proj: Path, args) -> dict:
    """Für claude-manager.ps1: Nachfolger-ID, wenn die beendete Session übergeben hat."""
    ptr = cg.read_json(handoffs_root(proj) / "PENDING.json") or {}
    pred = ptr.get("predecessor") or {}
    if ptr.get("status") == "launched" and args.predecessor and \
            pred.get("session_id") == args.predecessor:
        return {"ok": True, "attach": (ptr.get("successor") or {}).get("short_id")}
    return {"ok": False}


COMMANDS = {"prepare": cmd_prepare, "launch": cmd_launch, "resume": cmd_resume,
            "status": cmd_status, "next-attach": cmd_next_attach}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="session_handoff.py")
    ap.add_argument("--project-dir", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("prepare")
    p = sub.add_parser("launch")
    p.add_argument("handoff_dir", nargs="?")
    p.add_argument("--skip-doc-check", action="store_true")
    p.add_argument("--allow-other-active", action="store_true")
    p = sub.add_parser("resume")
    p.add_argument("handoff_dir", nargs="?")
    p.add_argument("--wait", type=int, default=None)
    p.add_argument("--allow-inflight", action="store_true")
    p = sub.add_parser("status")
    p.add_argument("handoff_dir", nargs="?")
    p = sub.add_parser("next-attach")
    p.add_argument("--predecessor", required=True)
    args = ap.parse_args(argv[1:])
    proj = Path(args.project_dir or os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()).resolve()
    started = time.monotonic()
    try:
        result = COMMANDS[args.cmd](proj, args)
    except HandoffError as exc:
        result = {"ok": False, "error": str(exc)}
    except Exception as exc:  # unerwartet: sichtbar melden, nichts beenden
        result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    cg.log_event(cg.base_dir(proj), {"time": cg.now_utc().isoformat(),
                                     "event": f"handoff-{args.cmd}", "ok": bool(result.get("ok")),
                                     "errors": [result["error"]] if result.get("error") else [],
                                     "seconds": round(time.monotonic() - started, 2)})
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False, indent=2,
                                       default=str).encode("utf-8") + b"\n")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
