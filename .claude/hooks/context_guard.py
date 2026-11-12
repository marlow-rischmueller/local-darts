#!/usr/bin/env python3
"""Kontextsicherung rund um die Kompaktierung von Claude Code.

Aufruf (aus .claude/settings.json):
    python -I context_guard.py precompact | postcompact | sessionstart | sessionend

sessionstart behandelt "compact" (Wiederaufnahme) und "startup" (Nachfolger eines
/handoff, siehe session_handoff.py); sessionend protokolliert nur.

Die Hook-Eingabe kommt als JSON auf stdin (offizielle Felder: session_id,
transcript_path, cwd, hook_event_name, trigger, custom_instructions,
compact_summary, source).

Grundsätze:
- Nur Standardbibliothek, keine Netzwerkzugriffe, keine Modellaufrufe,
  keine Hintergrundprozesse, kein Aufruf von claude.
- Schreibt ausschließlich unterhalb des Sicherungsordners
  (Standard <Projekt>/.local/claude-handoffs, Override CLAUDE_HANDOFF_DIR).
- Ändert nie Projektdateien, nie docs/*.md, nie das Originaltranskript.
- Git nur lesend und mit GIT_OPTIONAL_LOCKS=0 (kein index.lock).
- Exit-Code immer 0: eine fehlgeschlagene Sicherung blockiert die
  Kompaktierung nie; Fehler stehen in hook.log, im Snapshot und in den
  Anweisungen an die Zusammenfassung.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

VERSION = 1
GIT_TIMEOUT = 10          # Sekunden je Git-Befehl
GIT_BUDGET = 45           # Sekunden für den gesamten Git-Teil
MAX_PATCH_BYTES = 2_000_000
MAX_HOOK_TEXT = 9_000     # Grenze von Claude Code: 10.000 Zeichen je Hook
DOC_FILES = ("docs/HANDOFF.md", "docs/STATUS.md", "docs/TASKS.md",
             "docs/DECISIONS.md", "CLAUDE.md")
PROC_NAMES = ("codex", "claude", "python", "node", "pytest", "git")
GUARD_ENV = "CONTEXT_GUARD_ACTIVE"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# --------------------------------------------------------------------------
# Hilfsfunktionen
# --------------------------------------------------------------------------

def now_utc() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def stamp(t: _dt.datetime) -> str:
    return t.strftime("%Y%m%dT%H%M%S.%fZ")


def safe_id(value: object) -> str:
    text = str(value or "")
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", text)[:80].strip("_")
    return cleaned or "unbekannt"


def project_dir(data: dict) -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return Path(env)
    if data.get("cwd"):
        return Path(str(data["cwd"]))
    return Path.cwd()


def base_dir(proj: Path) -> Path:
    env = os.environ.get("CLAUDE_HANDOFF_DIR")
    return Path(env) if env else proj / ".local" / "claude-handoffs"


def write_new(path: Path, content, binary: bool = False) -> None:
    """Neue Datei anlegen, nie überschreiben."""
    mode = "xb" if binary else "x"
    kwargs = {} if binary else {"encoding": "utf-8", "newline": "\n"}
    with open(path, mode, **kwargs) as fh:
        fh.write(content)


def write_pointer(path: Path, obj: dict) -> None:
    """Zeigerdatei atomar ersetzen (enthält nur Verweise, keine Sicherung)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_json(path: Path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def unique_dir(parent: Path, stem: str) -> Path:
    parent.mkdir(parents=True, exist_ok=True)
    for i in range(1000):
        cand = parent / (stem if i == 0 else f"{stem}_{i}")
        try:
            cand.mkdir()
            return cand
        except FileExistsError:
            continue
    raise RuntimeError(f"kein freier Ordnername für {stem}")


def log_event(base: Path, entry: dict) -> None:
    line = json.dumps(entry, ensure_ascii=False)
    try:
        base.mkdir(parents=True, exist_ok=True)
        with open(base / "hook.log", "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return
    except OSError as exc:
        entry = dict(entry, log_error=str(exc))
    fallback = Path(tempfile.gettempdir()) / "claude-handoffs-fallback.log"
    try:
        with open(fallback, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
    print(f"context_guard: Protokoll nicht schreibbar ({base}); siehe {fallback}",
          file=sys.stderr)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cap(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 40].rstrip() + "\n[… gekürzt, Rest in den Dateien]"


# --------------------------------------------------------------------------
# Git
# --------------------------------------------------------------------------

class Git:
    def __init__(self) -> None:
        self.started = time.monotonic()
        self.env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0",
                        LC_ALL="C", LANG="C")
        self.env[GUARD_ENV] = "1"

    def over_budget(self) -> bool:
        return time.monotonic() - self.started > GIT_BUDGET

    def run(self, cwd: Path, *args: str, limit: int | None = None):
        cmd = ["git", "-c", "core.quotepath=off", "-C", str(cwd), *args]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=GIT_TIMEOUT,
                               env=self.env, stdin=subprocess.DEVNULL,
                               creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return None, f"Zeitüberschreitung ({GIT_TIMEOUT}s): git {' '.join(args)}"
        except OSError as exc:
            return None, f"git nicht ausführbar: {exc}"
        out = r.stdout
        truncated = False
        if limit is not None and len(out) > limit:
            out, truncated = out[:limit], True
        text = out.decode("utf-8", "replace")
        if truncated:
            text += "\n[… bei %d Bytes abgeschnitten]\n" % limit
        if r.returncode != 0:
            return None, (r.stderr.decode("utf-8", "replace").strip()
                          or f"git {' '.join(args)}: Exit {r.returncode}")
        return text, None


def parse_worktrees(text: str) -> list[dict]:
    items, cur = [], {}
    for line in text.splitlines():
        if not line.strip():
            if cur:
                items.append(cur)
            cur = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur["path"] = val
        elif key == "HEAD":
            cur["head"] = val
        elif key == "branch":
            cur["branch"] = val.removeprefix("refs/heads/")
        elif key in ("detached", "bare", "locked", "prunable"):
            cur[key] = val or True
    if cur:
        items.append(cur)
    return items


def git_snapshot(proj: Path, snap: Path, errors: list[str]) -> dict:
    g = Git()
    info: dict = {}
    top, err = g.run(proj, "rev-parse", "--show-toplevel")
    if err:
        errors.append(f"git: kein Repository oder Fehler: {err}")
        return info
    top_path = Path(top.strip())
    info["toplevel"] = str(top_path)

    def field(name, *args, **kw):
        out, e = g.run(top_path, *args, **kw)
        if e:
            errors.append(f"git {name}: {e}")
            return None
        return out.strip() if kw.get("limit") is None else out

    info["branch"] = field("branch", "rev-parse", "--abbrev-ref", "HEAD")
    info["head"] = field("head", "rev-parse", "HEAD")
    info["head_subject"] = field("subject", "log", "-1", "--format=%h %s")
    info["status"] = field("status", "status", "--porcelain=v1", "-b",
                           "--untracked-files=normal", limit=200_000)
    info["recent_log"] = field("log", "log", "--oneline", "-15")
    main_exists, _ = g.run(top_path, "rev-parse", "--verify", "--quiet", "refs/heads/main")
    if main_exists:
        info["ahead_of_main"] = field("ahead", "rev-list", "--count", "main..HEAD")
    patch, e = g.run(top_path, "diff", "HEAD", limit=MAX_PATCH_BYTES)
    if e:
        errors.append(f"git diff (Hauptverzeichnis): {e}")
    elif patch.strip():
        write_new(snap / "git" / "main.patch", patch)
        info["patch"] = "git/main.patch"

    wt_text, e = g.run(top_path, "worktree", "list", "--porcelain")
    worktrees = []
    if e:
        errors.append(f"git worktree list: {e}")
    else:
        base_branch = info.get("branch")
        for wt in parse_worktrees(wt_text):
            p = Path(wt.get("path", ""))
            entry = dict(wt)
            entry["name"] = p.name
            is_main = p.resolve() == top_path.resolve() if p.exists() else False
            entry["main"] = is_main
            if is_main:
                worktrees.append(entry)
                continue
            if g.over_budget():
                entry["skipped"] = "Zeitbudget erschöpft"
                worktrees.append(entry)
                continue
            if not p.exists():
                entry["missing"] = True
                worktrees.append(entry)
                continue
            st, e2 = g.run(p, "status", "--porcelain=v1", "--untracked-files=normal",
                           limit=100_000)
            if e2:
                entry["error"] = e2
                errors.append(f"worktree {p.name}: {e2}")
            else:
                lines = [l for l in st.splitlines() if l.strip()]
                entry["dirty_count"] = len(lines)
                entry["status_lines"] = lines[:60]
                if lines:
                    wp, e3 = g.run(p, "diff", "HEAD", limit=MAX_PATCH_BYTES)
                    if e3:
                        errors.append(f"worktree {p.name} diff: {e3}")
                    elif wp.strip():
                        name = f"worktree-{safe_id(p.name)}.patch"
                        write_new(snap / "git" / name, wp)
                        entry["patch"] = f"git/{name}"
            br = wt.get("branch")
            if br and base_branch and br != base_branch:
                cnt, e4 = g.run(top_path, "rev-list", "--count", f"{base_branch}..{br}")
                if not e4:
                    entry["not_in_base"] = int(cnt.strip() or 0)
                    if entry["not_in_base"]:
                        lg, _ = g.run(top_path, "log", "--oneline", "-5",
                                      f"{base_branch}..{br}")
                        entry["not_in_base_log"] = (lg or "").strip().splitlines()
            worktrees.append(entry)
    info["worktrees"] = worktrees
    info["git_seconds"] = round(time.monotonic() - g.started, 2)
    return info


# --------------------------------------------------------------------------
# Prozesse, Protokolle, Doku, Transkript
# --------------------------------------------------------------------------

def process_list(errors: list[str]) -> list[dict]:
    try:
        if os.name == "nt":
            r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                               timeout=10, stdin=subprocess.DEVNULL,
                               creationflags=NO_WINDOW)
            rows = []
            for line in r.stdout.decode("utf-8", "replace").splitlines():
                parts = [x.strip('"') for x in line.split('","')]
                if len(parts) >= 5 and any(n in parts[0].lower() for n in PROC_NAMES):
                    rows.append({"name": parts[0], "pid": parts[1], "mem": parts[4]})
            return rows
        r = subprocess.run(["ps", "-eo", "pid=,rss=,comm="], capture_output=True,
                           timeout=10, stdin=subprocess.DEVNULL)
        rows = []
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            parts = line.split(None, 2)
            if len(parts) == 3 and any(n in parts[2].lower() for n in PROC_NAMES):
                rows.append({"name": parts[2], "pid": parts[0], "mem": parts[1] + " K"})
        return rows
    except (OSError, subprocess.TimeoutExpired) as exc:
        errors.append(f"Prozessliste: {exc}")
        return []


def recent_agent_logs(proj: Path, errors: list[str]) -> list[dict]:
    """Codex-Protokolle der letzten 24 h mit Session-ID und Berichtsstatus."""
    rev = proj / ".local" / "reviews"
    out = []
    if not rev.is_dir():
        return out
    limit = time.time() - 24 * 3600
    try:
        logs = sorted((p for p in rev.glob("*.log") if p.stat().st_mtime >= limit),
                      key=lambda p: p.stat().st_mtime, reverse=True)[:15]
    except OSError as exc:
        errors.append(f"Protokollsuche: {exc}")
        return out
    for p in logs:
        st = p.stat()
        sid = None
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                for _ in range(40):
                    line = fh.readline()
                    if not line:
                        break
                    m = re.search(r"session id:\s*([0-9a-fA-F-]{8,})", line, re.I)
                    if m:
                        sid = m.group(1)
                        break
        except OSError:
            pass
        tail = ""
        try:
            with open(p, "rb") as fh:
                fh.seek(max(0, st.st_size - 300))
                tail = fh.read().decode("utf-8", "replace").strip().splitlines()[-1:]
                tail = tail[0][:160] if tail else ""
        except OSError:
            pass
        report = p.with_suffix(".md")
        out.append({
            "log": str(p.relative_to(proj)).replace("\\", "/"),
            "modified": _dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "size": st.st_size,
            "session_id": sid,
            "report_exists": report.exists(),
            "last_line": tail,
        })
    return out


def copy_docs(proj: Path, snap: Path, errors: list[str]) -> list[dict]:
    res = []
    (snap / "docs").mkdir(exist_ok=True)
    for rel in DOC_FILES:
        src = proj / rel
        if not src.is_file():
            res.append({"file": rel, "exists": False})
            continue
        try:
            data = src.read_bytes()
            write_new(snap / "docs" / Path(rel).name, data, binary=True)
            st = src.stat()
            res.append({"file": rel, "exists": True, "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "modified": _dt.datetime.fromtimestamp(st.st_mtime)
                        .isoformat(timespec="seconds")})
        except OSError as exc:
            errors.append(f"Doku {rel}: {exc}")
            res.append({"file": rel, "exists": True, "error": str(exc)})
    return res


def handoff_excerpt(proj: Path, limit: int = 3500) -> str | None:
    """Erster Abschnitt '## ...' aus docs/HANDOFF.md (der aktuelle Stand)."""
    p = proj / "docs" / "HANDOFF.md"
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    start = next((i for i, l in enumerate(lines) if l.startswith("## ")), None)
    if start is None:
        return cap("\n".join(lines), limit)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
               len(lines))
    return cap("\n".join(lines[start:end]).strip(), limit)


def backup_transcript(data: dict, sess_dir: Path, errors: list[str]) -> dict:
    """Inkrementelle, komprimierte Kopie des Transkripts.

    Teile heißen part-NNNN_<start>-<ende>.jsonl.gz. Ein Teil mit Start 0 ist
    eine Vollkopie; Wiederherstellung = jüngster Teil mit Start 0 plus alle
    späteren Teile in Reihenfolge. Das Original wird nur gelesen.
    """
    raw = data.get("transcript_path")
    if not raw:
        errors.append("Transkript: transcript_path fehlt in der Hook-Eingabe")
        return {"ok": False, "reason": "transcript_path fehlt"}
    src = Path(str(raw))
    if not src.is_file():
        errors.append(f"Transkript nicht gefunden: {src}")
        return {"ok": False, "reason": "nicht gefunden", "path": str(src)}
    tdir = sess_dir / "transcript"
    tdir.mkdir(parents=True, exist_ok=True)
    state_path = tdir / "state.json"
    state = read_json(state_path) or {}
    try:
        size = src.stat().st_size
        start, reason = 0, "erste Sicherung"
        off = state.get("offset")
        if isinstance(off, int) and 0 < off <= size and state.get("source") == str(src):
            with open(src, "rb") as fh:
                fh.seek(max(0, off - 4096))
                tail = fh.read(off - max(0, off - 4096))
            if hashlib.sha256(tail).hexdigest() == state.get("tail_sha256"):
                start, reason = off, "Fortsetzung"
            else:
                reason = "Quelle verändert, Vollkopie"
        elif isinstance(off, int) and off > size:
            reason = "Quelle kürzer als zuvor, Vollkopie"
        if start == size:
            return {"ok": True, "unchanged": True, "bytes": size, "path": str(src),
                    "dir": str(tdir)}
        n = int(state.get("parts", 0)) + 1
        name = f"part-{n:04d}_{start}-{size}.jsonl.gz"
        tmp = tdir / (name + ".tmp")
        h = hashlib.sha256()
        last = b""
        with open(src, "rb") as fin, open(tmp, "xb") as raw_out:
            with gzip.GzipFile(fileobj=raw_out, mode="wb", compresslevel=6) as gz:
                fin.seek(start)
                remaining = size - start
                while remaining > 0:
                    chunk = fin.read(min(1 << 20, remaining))
                    if not chunk:
                        raise OSError("Transkript während des Lesens kürzer geworden")
                    gz.write(chunk)
                    h.update(chunk)
                    last = (last + chunk)[-4096:]
                    remaining -= len(chunk)
        if size - start < 4096 and start > 0:
            with open(src, "rb") as fh:
                fh.seek(max(0, size - 4096))
                last = fh.read(size - max(0, size - 4096))
        os.replace(tmp, tdir / name)
        new_state = {"source": str(src), "offset": size,
                     "tail_sha256": hashlib.sha256(last).hexdigest(), "parts": n,
                     "updated": now_utc().isoformat()}
        write_pointer(state_path, new_state)
        return {"ok": True, "part": name, "start": start, "end": size,
                "sha256_of_part_bytes": h.hexdigest(), "reason": reason,
                "path": str(src), "dir": str(tdir),
                "gz_bytes": (tdir / name).stat().st_size}
    except (OSError, ValueError) as exc:
        errors.append(f"Transkriptsicherung: {exc}")
        return {"ok": False, "reason": str(exc), "path": str(src)}


# --------------------------------------------------------------------------
# Texte
# --------------------------------------------------------------------------

def git_short(info: dict) -> list[str]:
    out = []
    if not info.get("branch"):
        return ["Git-Stand nicht ermittelt."]
    status = info.get("status") or ""
    st_lines = [l for l in status.splitlines()[1:] if l.strip()]
    out.append(f"Branch {info['branch']} @ {(info.get('head') or '')[:7]} "
               f"({info.get('head_subject') or ''}); uncommittet/unversioniert im "
               f"Hauptverzeichnis: {len(st_lines)}")
    dirty = [w for w in info.get("worktrees", []) if w.get("dirty_count")]
    if dirty:
        out.append("Worktrees mit uncommitteten Änderungen: " + ", ".join(
            f"{w['name']} [{w.get('branch', '?')}] ({w['dirty_count']} Einträge)"
            for w in dirty))
    unmerged = [w for w in info.get("worktrees", []) if w.get("not_in_base")]
    if unmerged:
        out.append(f"Branches mit Commits, die nicht in {info['branch']} sind: " + ", ".join(
            f"{w.get('branch')} (+{w['not_in_base']})" for w in unmerged[:12]))
    skipped = [w["name"] for w in info.get("worktrees", []) if w.get("skipped")]
    if skipped:
        out.append("Nicht geprüft (Zeitbudget): " + ", ".join(skipped))
    return out


def status_markdown(meta: dict) -> str:
    g = meta.get("git", {})
    L = [f"# Technischer Snapshot vor Kompaktierung",
         "",
         "Automatisch erzeugt von `.claude/hooks/context_guard.py`. Rein technisch: "
         "enthält nur, was in Git, Dateien und Prozessliste vorlag. Entscheidungen, die "
         "weder dokumentiert noch committet sind, stehen hier nicht. Maßgeblich bleiben "
         "`docs/HANDOFF.md`, `STATUS.md`, `TASKS.md`, `DECISIONS.md`.",
         "",
         f"- Session: `{meta['session_id']}`",
         f"- Zeit: {meta['created_local']} (UTC {meta['created_utc']})",
         f"- Auslöser: {meta.get('trigger')}",
         f"- Zusatzanweisung bei /compact: {meta.get('custom_instructions') or '–'}",
         f"- Ergebnis: {'vollständig' if not meta['errors'] else 'UNVOLLSTÄNDIG'}",
         ""]
    if meta["errors"]:
        L += ["## Fehler", ""] + [f"- {e}" for e in meta["errors"]] + [""]
    L += ["## Git", ""] + [f"- {x}" for x in git_short(g)] + [""]
    if g.get("status"):
        L += ["```", g["status"].rstrip()[:6000], "```", ""]
    if g.get("patch"):
        L += [f"Diff gegen HEAD: `{g['patch']}`", ""]
    if g.get("recent_log"):
        L += ["Letzte Commits:", "```", g["recent_log"], "```", ""]
    if g.get("worktrees"):
        L += ["## Worktrees", "", "| Name | Branch | HEAD | uncommittet | nicht im Basisbranch | Patch |",
              "|---|---|---|---|---|---|"]
        for w in g["worktrees"]:
            dc = w.get("dirty_count", "–" if not w.get("main") else "siehe oben")
            if w.get("skipped") or w.get("missing") or w.get("error"):
                dc = w.get("skipped") or ("fehlt" if w.get("missing") else "Fehler")
            L.append(f"| {w.get('name')} | {w.get('branch', 'detached')} | "
                     f"{(w.get('head') or '')[:7]} | {dc} | {w.get('not_in_base', '–')} | "
                     f"{w.get('patch', '')} |")
        L.append("")
        for w in g["worktrees"]:
            if w.get("status_lines"):
                L += [f"**{w['name']}** uncommittet:", "```"] + w["status_lines"] + ["```", ""]
            if w.get("not_in_base_log"):
                L += [f"**{w['name']}** Commits nicht im Basisbranch:", "```"] + \
                     w["not_in_base_log"] + ["```", ""]
    procs = meta.get("processes") or []
    L += ["## Prozesse (Name, PID, Speicher)", ""]
    L += [f"- {p['name']} {p['pid']} {p['mem']}" for p in procs] or ["- keine passenden"]
    L.append("")
    logs = meta.get("agent_logs") or []
    if logs:
        L += ["## Agentenprotokolle der letzten 24 h (`.local/reviews`)", "",
              "| Protokoll | geändert | Session-ID | Bericht vorhanden | letzte Zeile |",
              "|---|---|---|---|---|"]
        for a in logs:
            last = (a.get("last_line") or "").replace("|", "/")
            L.append(f"| {a['log']} | {a['modified']} | {a.get('session_id') or '–'} | "
                     f"{'ja' if a['report_exists'] else 'nein'} | {last} |")
        L.append("")
    subs = meta.get("subagents") or []
    if subs:
        L += ["## Subagenten-Transkripte dieser Session", ""] + [f"- {s}" for s in subs] + [""]
    L += ["## Doku-Kopien (`docs/` in diesem Ordner)", ""]
    for d in meta.get("docs", []):
        if d.get("exists"):
            L.append(f"- {d['file']}: {d.get('bytes', '?')} Bytes, geändert {d.get('modified')}")
        else:
            L.append(f"- {d['file']}: fehlt")
    L.append("")
    t = meta.get("transcript", {})
    L += ["## Transkriptsicherung", "",
          f"- Quelle: `{t.get('path')}` (nur gelesen)",
          f"- Ergebnis: {json.dumps(t, ensure_ascii=False)}", ""]
    if meta.get("handoff_excerpt"):
        L += ["## Auszug `docs/HANDOFF.md` (aktueller Abschnitt)", "", meta["handoff_excerpt"], ""]
    return "\n".join(L)


def precompact_instructions(meta: dict, snap_rel: str) -> str:
    L = ["Anweisungen für die Zusammenfassung (automatisch vom PreCompact-Hook des Projekts):",
         "Erhalte konkret und vollständig, mit Dateipfaden, Commit-Hashes, Branch- und "
         "Worktree-Namen sowie Session-IDs:",
         "1. Aktives Arbeitspaket, Ziel und die Kernforderungen der Nutzeraufträge dieser Session.",
         "2. Bereits durchgeführte Änderungen (Dateien, Commits) und was davon noch uncommittet ist.",
         "3. Entscheidungen dieser Session mit Begründung und verworfenen Alternativen; markiere "
         "ausdrücklich, welche noch NICHT in docs/DECISIONS.md oder docs/HANDOFF.md stehen.",
         "4. Laufende oder möglicherweise noch laufende Hintergrundbefehle, Codex- und "
         "Agenten-Sessions mit IDs, Auftrags-, Protokoll- und Berichtspfaden.",
         "5. Ausstehende Tests und Reviews sowie die letzten Testergebnisse mit Zahlen.",
         "6. Offene Fehler, Blocker, offene Nutzerentscheidungen und unbeantwortete Fragen.",
         "7. Die nächsten konkreten Schritte in Reihenfolge, Abhängigkeiten und Fortsetzungsbefehle.",
         "Trenne gemessene oder geprüfte Ergebnisse von Plänen und Vermutungen. Erfinde nichts; "
         "Unbekanntes als unbekannt kennzeichnen.",
         f"Technischer Snapshot dieses Zeitpunkts: {snap_rel}/status.md (Git, Worktrees, "
         "Patches, Prozesse, Doku-Kopien, Transkriptsicherung). Nenne diesen Pfad in der "
         "Zusammenfassung.",
         "Git-Kurzstand laut Snapshot:"]
    L += ["- " + x for x in git_short(meta.get("git", {}))]
    logs = [a for a in meta.get("agent_logs", []) if not a["report_exists"]][:6]
    if logs:
        L.append("Agentenprotokolle der letzten 24 h ohne Bericht: " + "; ".join(
            f"{a['log']} (Session {a.get('session_id') or '?'}, geändert {a['modified']})"
            for a in logs))
    if meta["errors"]:
        L.append("WARNUNG: Der technische Snapshot ist unvollständig: " +
                 "; ".join(meta["errors"][:8]) + ". Halte das in der Zusammenfassung fest.")
    return cap("\n".join(L), MAX_HOOK_TEXT)


# --------------------------------------------------------------------------
# Ereignisse
# --------------------------------------------------------------------------

def on_precompact(data: dict, proj: Path, base: Path) -> dict:
    t = now_utc()
    sid = safe_id(data.get("session_id"))
    trigger = str(data.get("trigger") or "unbekannt")
    errors: list[str] = []
    sess = base / "sessions" / sid
    snap = unique_dir(sess / "snapshots", f"{stamp(t)}_{safe_id(trigger)}")
    (snap / "git").mkdir()
    meta = {"version": VERSION, "event": "PreCompact", "session_id": sid,
            "trigger": trigger, "custom_instructions": data.get("custom_instructions"),
            "created_utc": t.isoformat(),
            "created_local": t.astimezone().isoformat(timespec="seconds"),
            "project_dir": str(proj), "transcript_path": data.get("transcript_path"),
            "errors": errors}
    steps = [
        ("git", lambda: git_snapshot(proj, snap, errors)),
        ("processes", lambda: process_list(errors)),
        ("agent_logs", lambda: recent_agent_logs(proj, errors)),
        ("docs", lambda: copy_docs(proj, snap, errors)),
        ("handoff_excerpt", lambda: handoff_excerpt(proj)),
        ("transcript", lambda: backup_transcript(data, sess, errors)),
    ]
    for key, fn in steps:
        try:
            meta[key] = fn()
        except Exception as exc:  # jeder Schritt einzeln abgesichert
            errors.append(f"{key}: {type(exc).__name__}: {exc}")
            meta[key] = None
    try:
        tp = data.get("transcript_path")
        if tp:
            sub = Path(str(tp)).with_suffix("") / "subagents"
            if sub.is_dir():
                meta["subagents"] = sorted(p.name for p in sub.iterdir())[:50]
    except OSError as exc:
        errors.append(f"subagents: {exc}")
    meta["ok"] = not errors
    write_new(snap / "meta.json", json.dumps(meta, ensure_ascii=False, indent=2, default=str))
    write_new(snap / "status.md", status_markdown(meta))
    pointer = {"session_id": sid, "snapshot_dir": str(snap), "created_utc": t.isoformat(),
               "trigger": trigger, "ok": meta["ok"], "errors": errors[:20]}
    write_pointer(sess / "latest.json", pointer)
    write_pointer(base / "LATEST.json", pointer)
    try:
        snap_rel = str(snap.relative_to(proj)).replace("\\", "/")
    except ValueError:
        snap_rel = str(snap)
    return {"stdout": precompact_instructions(meta, snap_rel), "ok": meta["ok"],
            "snapshot": str(snap), "errors": errors}


def on_postcompact(data: dict, proj: Path, base: Path) -> dict:
    t = now_utc()
    sid = safe_id(data.get("session_id"))
    trigger = str(data.get("trigger") or "unbekannt")
    summary = data.get("compact_summary")
    sess = base / "sessions" / sid
    if not isinstance(summary, str) or not summary.strip():
        return {"ok": False, "errors": ["compact_summary fehlt oder ist leer"]}
    sdir = sess / "summaries"
    sdir.mkdir(parents=True, exist_ok=True)
    path = None
    for i in range(1000):
        cand = sdir / (f"{stamp(t)}_{safe_id(trigger)}" + (f"_{i}" if i else "") + ".md")
        try:
            write_new(cand, f"<!-- session {sid}, {t.isoformat()}, trigger {trigger} -->\n"
                            + summary)
            path = cand
            break
        except FileExistsError:
            continue
    if path is None:
        return {"ok": False, "errors": ["kein freier Dateiname für die Zusammenfassung"]}
    latest = read_json(sess / "latest.json") or {"session_id": sid}
    latest["summary"] = str(path)
    latest["summary_utc"] = t.isoformat()
    write_pointer(sess / "latest.json", latest)
    return {"ok": True, "summary": str(path), "errors": []}


HANDOFF_MATCH_WINDOW_S = 15 * 60


def on_handoff_startup(data: dict, proj: Path, base: Path) -> dict:
    """SessionStart (startup): Nachfolger eines /handoff erkennen und Hinweis einfügen.

    Liest nur handoffs/PENDING.json und schreibt ein Ereignis in den Handoff-Ordner.
    Erkennung über die von launch eingetragene Session-ID oder, falls launch sie noch
    nicht eintragen konnte, über Status "launching" im selben Projektordner innerhalb
    von 15 Minuten.
    """
    ptr = read_json(base / "handoffs" / "PENDING.json")
    if not ptr or ptr.get("status") not in ("launching", "launched"):
        return {"ok": True, "stdout": "", "errors": [], "skipped": "kein offener Handoff"}
    hdir = Path(str(ptr.get("handoff_dir") or ""))
    rec = read_json(hdir / "handoff.json") or {}
    sid = str(data.get("session_id") or "")
    succ = (ptr.get("successor") or rec.get("successor") or {})
    pred = ptr.get("predecessor") or {}
    if sid and sid == pred.get("session_id"):
        return {"ok": True, "stdout": "", "errors": [], "skipped": "Vorgänger"}
    match = bool(sid and sid == succ.get("session_id"))
    if not match and ptr.get("status") == "launching":
        try:
            started = _dt.datetime.fromisoformat(str(rec.get("launch_started_utc")))
            fresh = (now_utc() - started).total_seconds() < HANDOFF_MATCH_WINDOW_S
        except (TypeError, ValueError):
            fresh = False
        same = os.path.normcase(str(data.get("cwd") or proj)) == os.path.normcase(str(proj))
        match = fresh and same
    if not match:
        return {"ok": True, "stdout": "", "errors": [], "skipped": "keine Nachfolge-Session"}
    edir = hdir / "events"
    edir.mkdir(parents=True, exist_ok=True)
    t = now_utc()
    try:
        write_new(edir / f"{stamp(t)}_sessionstart.json", json.dumps(
            {"time_utc": t.isoformat(), "session_id": sid, "source": data.get("source"),
             "model": data.get("model"), "transcript_path": data.get("transcript_path")},
            ensure_ascii=False, indent=2))
    except OSError:
        pass
    try:
        hrel = str(hdir.relative_to(proj)).replace("\\", "/")
    except ValueError:
        hrel = str(hdir)
    text = cap("\n".join([
        "Diese Session wurde durch /handoff als neue Manager-Session mit frischem Kontext "
        "gestartet (Hinweis des Projekt-Hooks).",
        f"- Übergabeordner: {hrel} (brief.md, handoff.json, prompt.md)",
        f"- Vorgänger: {pred.get('kind')} {pred.get('short_id') or pred.get('session_id')}",
        f"- Technischer Snapshot: {rec.get('snapshot_dir')}",
        "- Zuerst den Startauftrag ausführen (session_handoff.py resume), keine laufenden "
        "Agenten doppelt starten, uncommittete Änderungen nicht anfassen.",
    ]), MAX_HOOK_TEXT)
    out = json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                             "additionalContext": text}}, ensure_ascii=False)
    return {"ok": True, "stdout": out, "errors": [], "handoff": str(hdir)}


def on_sessionend(data: dict, proj: Path, base: Path) -> dict:
    """SessionEnd: nur protokollieren; beim Vorgänger eines Handoffs Ereignis schreiben."""
    ptr = read_json(base / "handoffs" / "PENDING.json") or {}
    sid = str(data.get("session_id") or "")
    pred = ptr.get("predecessor") or {}
    if sid and sid == pred.get("session_id") and ptr.get("handoff_dir"):
        edir = Path(str(ptr["handoff_dir"])) / "events"
        try:
            edir.mkdir(parents=True, exist_ok=True)
            t = now_utc()
            write_new(edir / f"{stamp(t)}_predecessor_end.json", json.dumps(
                {"time_utc": t.isoformat(), "session_id": sid, "reason": data.get("reason")},
                ensure_ascii=False, indent=2))
        except OSError as exc:
            return {"ok": False, "errors": [f"Ereignis: {exc}"]}
        return {"ok": True, "errors": [], "handoff": ptr["handoff_dir"]}
    return {"ok": True, "errors": [], "skipped": "kein Handoff-Vorgänger"}


def on_sessionstart(data: dict, proj: Path, base: Path) -> dict:
    if str(data.get("source") or "") == "startup":
        return on_handoff_startup(data, proj, base)
    if str(data.get("source") or "") != "compact":
        return {"ok": True, "stdout": "", "errors": [], "skipped": "source != compact"}
    sid = safe_id(data.get("session_id"))
    sess = base / "sessions" / sid
    latest = read_json(sess / "latest.json")
    L = ["Der Kontext wurde soeben komprimiert. Hinweise des Projekt-Hooks zur Wiederaufnahme:"]
    errors: list[str] = []
    meta = None
    if not latest or not latest.get("snapshot_dir"):
        L.append("- WARNUNG: Für diese Session liegt kein technischer Snapshot vor "
                 f"(erwartet unter {sess}). Stand aus docs/HANDOFF.md und Git selbst prüfen.")
        errors.append("kein Snapshot")
    else:
        snap = Path(latest["snapshot_dir"])
        meta = read_json(snap / "meta.json")
        state = "vollständig" if latest.get("ok") else "UNVOLLSTÄNDIG: " + "; ".join(
            latest.get("errors", [])[:5])
        L.append(f"- Technischer Snapshot vor der Kompaktierung: {snap / 'status.md'} "
                 f"({latest.get('created_utc')}, {state}). Enthält Git-Status, Worktree-"
                 "Patches, Prozessliste, Agentenprotokolle und Doku-Kopien.")
        if latest.get("summary"):
            L.append(f"- Gesicherte Zusammenfassung: {latest['summary']}")
        if meta:
            L += ["- " + x for x in git_short(meta.get("git") or {})]
            procs = meta.get("processes") or []
            names = {}
            for p in procs:
                names[p["name"]] = names.get(p["name"], 0) + 1
            if names:
                L.append("- Prozesse zum Snapshotzeitpunkt: " +
                         ", ".join(f"{k} ×{v}" for k, v in sorted(names.items())))
            open_logs = [a for a in meta.get("agent_logs") or [] if not a["report_exists"]][:6]
            if open_logs:
                L.append("- Agentenprotokolle (24 h) ohne Bericht, ggf. noch laufend: " +
                         "; ".join(f"{a['log']} (Session {a.get('session_id') or '?'})"
                                   for a in open_logs))
        else:
            errors.append("meta.json nicht lesbar")
            L.append("- WARNUNG: meta.json des Snapshots nicht lesbar.")
    L += ["Vorgehen: (1) Zusammenfassung mit dem aktuellen Abschnitt von docs/HANDOFF.md "
          "abgleichen; bei Widerspruch gelten Git und Dateien. (2) Hintergrundbefehle und "
          "Agenten prüfen, bevor neue gestartet werden. (3) Entscheidungen aus der "
          "Zusammenfassung, die noch nicht in docs/DECISIONS.md oder docs/HANDOFF.md stehen, "
          "dort nachtragen. Das Originaltranskript nur gezielt durchsuchen, nicht ganz lesen."]
    excerpt = handoff_excerpt(proj, 4500)
    if excerpt:
        L += ["", "Aktueller Abschnitt aus docs/HANDOFF.md (Auszug):", excerpt]
    else:
        L.append("- docs/HANDOFF.md fehlt oder ist nicht lesbar.")
    text = cap("\n".join(L), MAX_HOOK_TEXT)
    out = json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                             "additionalContext": text}},
                     ensure_ascii=False)
    return {"ok": not errors, "stdout": out, "errors": errors}


HANDLERS = {"precompact": on_precompact, "postcompact": on_postcompact,
            "sessionstart": on_sessionstart, "sessionend": on_sessionend}


def main(argv: list[str]) -> int:
    started = time.monotonic()
    event = argv[1].lower() if len(argv) > 1 else ""
    if os.environ.get(GUARD_ENV):
        return 0  # Schutz gegen verschachtelte Aufrufe
    raw = ""
    data: dict = {}
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", "replace")
        parsed = json.loads(raw) if raw.strip() else {}
        data = parsed if isinstance(parsed, dict) else {}
    except ValueError:
        data = {}
    proj = project_dir(data)
    base = base_dir(proj)
    entry = {"time": now_utc().isoformat(), "event": event,
             "session_id": safe_id(data.get("session_id")),
             "trigger": data.get("trigger") or data.get("source")}
    result: dict = {}
    if event not in HANDLERS:
        entry.update(ok=False, errors=[f"unbekanntes Ereignis {event!r}"])
        log_event(base, entry)
        return 0
    if not data:
        entry["input_warning"] = "Hook-Eingabe fehlt oder ist kein JSON-Objekt"
    try:
        result = HANDLERS[event](data, proj, base)
    except Exception as exc:
        result = {"ok": False, "errors": [f"{type(exc).__name__}: {exc}"],
                  "traceback": traceback.format_exc(limit=5)}
        if event == "precompact":
            result["stdout"] = (
                "Anweisungen für die Zusammenfassung: Erhalte aktives Arbeitspaket, "
                "Änderungen, Entscheidungen (markiere undokumentierte), laufende Agenten "
                "und Befehle mit IDs, ausstehende Tests und Reviews, Blocker, offene "
                "Nutzerentscheidungen und die nächsten Schritte mit Pfaden und Hashes.\n"
                f"WARNUNG: Der technische Snapshot ist fehlgeschlagen ({type(exc).__name__}: "
                f"{exc}). Halte das in der Zusammenfassung fest.")
    entry.update(ok=bool(result.get("ok")), errors=result.get("errors", []),
                 seconds=round(time.monotonic() - started, 2))
    for k in ("snapshot", "summary", "traceback", "skipped", "handoff"):
        if result.get(k):
            entry[k] = result[k]
    log_event(base, entry)
    text = result.get("stdout")
    if text:
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    try:
        code = main(sys.argv)
    except BaseException:  # letzte Sicherung: nie blockieren
        code = 0
    sys.exit(code)
