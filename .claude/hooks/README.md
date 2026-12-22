# Kontextsicherung bei der Kompaktierung (E-35)

Projektweit über `.claude/settings.json` eingebunden. Nur Python-Standardbibliothek; es läuft kein Dienst im Hintergrund und es gibt keine Modellaufrufe.

| Ereignis | Aufruf | Wirkung |
|---|---|---|
| Kompaktierung | `autoCompactWindow` 300000, auch je Modell für Opus 5.5, Fable 5.2 und Sonnet 5.5 | Automatische Kompaktierung bei rund 300k Tokens, nur in diesem Projekt |
| `PreCompact` (auto, manuell) | `context_guard.py precompact` | Technischer Snapshot; die Ausgabe auf stdout wird zur Anweisung an die Zusammenfassung |
| `PostCompact` | `context_guard.py postcompact` | Speichert `compact_summary` |
| `SessionStart` mit `compact` | `context_guard.py sessionstart` | Fügt Hinweise zur Wiederaufnahme als `additionalContext` ein (unter 10.000 Zeichen) |

## Ablage `.local/claude-handoffs/` (nicht in Git)
- `hook.log`: eine JSON-Zeile je Aufruf mit `ok`, Fehlern und Dauer. Ist der Ordner nicht beschreibbar, landet der Eintrag in `%TEMP%\claude-handoffs-fallback.log`.
- `LATEST.json` und `sessions/<id>/latest.json`: Zeiger auf den letzten Snapshot und die letzte Zusammenfassung.
- `sessions/<id>/snapshots/<UTC-Zeit>_<auto|manual>/` enthält:
  - `status.md`: lesbare Übersicht
  - `meta.json`: Rohdaten
  - `git/*.patch`: `git diff HEAD` je verändertem Worktree, höchstens 2 MB
  - `docs/`: Kopien von HANDOFF, STATUS, TASKS, DECISIONS und CLAUDE.md
- `sessions/<id>/summaries/*.md`: Zusammenfassungen nach der Kompaktierung.
- `sessions/<id>/transcript/part-NNNN_<start>-<ende>.jsonl.gz`: inkrementelle gzip-Kopie des Transkripts, das Original wird nur gelesen. Wiederherstellen: den jüngsten Teil mit Start 0 nehmen und alle späteren Teile in Reihenfolge entpacken und anhängen.

Bestehende Dateien werden nie überschrieben, nur die Zeiger. Es wird nichts automatisch gelöscht; den Ordner bei Bedarf von Hand aufräumen.

## Inhalt des Snapshots
- **Git:** Branch, HEAD, `status`, Diff, letzte Commits, Worktrees mit uncommitteten Änderungen und Patch, Commits, die nicht im aktuellen Branch sind.
- **Prozesse:** codex, claude, python, node, git.
- **Agentenprotokolle:** Codex-Protokolle der letzten 24 h aus `.local/reviews` mit Session-ID und der Angabe, ob ein Bericht vorliegt.
- **Sonstiges:** Namen der Subagenten-Transkripte und ein Auszug des aktuellen HANDOFF-Abschnitts.

Git läuft nur lesend mit `GIT_OPTIONAL_LOCKS=0`, jeder Befehl hat 10 s Zeitgrenze, insgesamt höchstens 45 s. Gemessen am Dell mit 21 Worktrees: rund 2,7 s.

## Grenzen
- Der Snapshot ist rein technisch. Entscheidungen, die weder in `docs/` noch in Git stehen, rekonstruiert er nicht. Sie bleiben nur erhalten, wenn die Zusammenfassung sie korrekt übernimmt. Darum verlangt die PreCompact-Anweisung, undokumentierte Entscheidungen zu markieren, und nach der Wiederaufnahme trägt der Manager sie in `docs/` nach.
- Der Hook ändert nie `docs/*.md`. Für diese Dateien bleibt der Manager verantwortlich (CLAUDE.md, E-08, E-15).
- `SessionStart` läuft vor `PostCompact`, im echten Test 0,1 s früher. Der Wiederaufnahmehinweis enthält deshalb den Snapshot, aber noch nicht den Pfad der Zusammenfassung; die Zusammenfassung steht ohnehin im Kontext.
- Der Exit-Code ist immer 0, ein fehlgeschlagener Snapshot blockiert die Kompaktierung nie. Der Fehler erscheint in `hook.log`, in `status.md` (UNVOLLSTÄNDIG), in der Anweisung an die Zusammenfassung (WARNUNG) und im Wiederaufnahmehinweis.
- Die Anzeige laufender Agenten ist ein Hinweis aus Prozessliste und Protokollen, kein Nachweis.
- Transkripte können Vertrauliches enthalten. Sie bleiben lokal unter `.local/`: kein Upload, keine Synchronisierung.

## Prüfen
- Tests: `python -I -m unittest discover -s .claude/hooks/tests -v` (18 Fälle, rund 20 s)
- Wirksames Fenster: `claude -p --model fable "/autocompact"` im Projekt. Unter Git Bash vorher `MSYS_NO_PATHCONV=1` setzen, sonst wird `/autocompact` als Pfad umgeschrieben.

# /handoff: Sessionwechsel mit frischem Kontext (E-36)

Stillgelegt am 22.12.2026: Der Projekt-Skill wurde entfernt; `/handoff` ist jetzt ein globaler Skill, der nur den Stand sichert. Die folgende Beschreibung (früher drei Phasen) gilt nur als Referenz für die verbliebenen Skripte. Werkzeug: `session_handoff.py`, nur Standardbibliothek.

| Phase | Wer | Was |
|---|---|---|
| A | alte Session (Modell) | Git, Worktrees, laufende Aufgaben prüfen; `docs/HANDOFF.md` (Pflicht), bei Bedarf `STATUS.md`, `TASKS.md`, `DECISIONS.md` aktualisieren; optional nur diese Doku committen. Dann `session_handoff.py prepare`: Snapshot über `context_guard` (Trigger `handoff`), Erkennung von Sessionart, Modell, Effort und Rechtemodus, Liste anderer Claude-Sessions im Projektordner |
| B | alte Session (Modell) | schreibt den Kurzauftrag `brief.md` in den Handoff-Ordner |
| C | `session_handoff.py launch` | prüft Vorbedingungen und startet `claude --bg` mit Kurzauftrag, wartet bis die Session in `claude agents --json` erscheint |
| Start | neue Session | Hook `SessionStart` (`startup`) erkennt sie als Nachfolgerin und fügt einen Hinweis ein; erster Schritt laut Startauftrag ist `session_handoff.py resume`, das den Vorgänger sicher beendet |

## Ablage
`.local/claude-handoffs/handoffs/<UTC-Zeit>_<Session>/`: `handoff.json` (Zustand `prepared` → `launching` → `launched` oder `launch_failed`), `brief.md`, `prompt.md`, `successor-settings.json`, `launch_*.log` (Ausgabe von `claude --bg`), `events/` (`sessionstart`, `resume`, `retire`, `predecessor_end`). Zeiger: `handoffs/PENDING.json`. Snapshot wie bei der Kompaktierung unter `sessions/<id>/snapshots/*_handoff/`. Status abfragen: `python -I .claude/hooks/session_handoff.py status [<ordner>]`.

## Neue Session
- `claude --bg -n "Manager <Datum>" --settings <successor-settings.json> --model <zuletzt> --effort <zuletzt> --permission-mode <zuletzt> "<Startauftrag>"`. Frischer Kontext: kein `--resume`, kein `--continue`, das Transkript beginnt mit dem Startauftrag; der Hook sieht `source: startup`.
- Modell, Effort und Rechtemodus stammen aus dem eigenen Transkript (`requestedModel`, `effort`, `permissionMode` der Hauptkette), ergänzt um `respawnFlags` aus `~/.claude/jobs/<id>/state.json`.
- `successor-settings.json` setzt nur für die neue Session `worktree.bgIsolation: none`. Ohne das blockiert Claude Code Edit und Write einer `--bg`-Session im gemeinsamen Checkout (gemessen). Der Manager arbeitet wie bisher im Hauptverzeichnis, Implementierungen weiter in Worktrees.
- Der Startauftrag verweist auf `CLAUDE.md`, die vier Doku-Dateien und `brief.md` und verlangt: laufende Aufgaben nicht neu starten, uncommittete Änderungen nicht anfassen, mit dem nächsten Schritt weiterarbeiten.
- Ansehen: in der Agentenansicht (`claude agents`) oder `claude attach <id>`.

## Ende der alten Session
- **Hintergrund-Session (Agentenansicht, `claude --bg`):** endet automatisch. Die neue Session ruft `resume` auf. Ist der Vorgänger untätig (`state` nicht `working`) und hat keine laufenden Hintergrundaufgaben (`inFlight.tasks` = 0), beendet `claude stop` ihn. Das Transkript bleibt, `claude attach <id>` öffnet es wieder. Laufen noch Aufgaben (z. B. Codex), wird der Stopp zurückgestellt; die neue Session ruft `resume` nach deren Ende erneut auf. `resume` wartet höchstens 90 s.
- **Interaktive Session im Terminal:** kann sich nicht selbst beenden. Der Nutzer gibt `/exit` ein und dann `claude attach <id>`. Mit dem Starter `powershell -ExecutionPolicy Bypass -File .claude\hooks\claude-manager.ps1 [Optionen]` genügt `/exit`: Er erkennt den Handoff und öffnet die neue Session im selben Terminal.
- Es wird nie ein Prozess abgeschossen, nichts gelöscht. Die alte Session wird erst nach bestätigtem Start der neuen beendet.

## Schutz und Fehler
- `launch` lehnt ab, wenn `brief.md` fehlt (unter 200 Zeichen), `docs/HANDOFF.md` älter als 2 h ist, eine andere Claude-Session im Projektordner gerade arbeitet (kein zweiter Manager) oder dieser Handoff schon gestartet wurde. Übersteuern nur auf Nutzerwunsch (`--skip-doc-check`, `--allow-other-active`).
- Scheitert der Start (Exitcode, keine Session in `claude agents`), wird `launch_failed` gespeichert und ein manueller PowerShell-Befehl mit `prompt.md` ausgegeben. Die alte Session läuft weiter; `launch` darf erneut aufgerufen werden.
- `resume` in der alten Session oder in einer fremden Session beendet nichts.
- `SessionEnd`-Hook protokolliert nur (Ereignis `predecessor_end`).

## Grenzen (gemessen am 12.11.2026, Claude Code 2.1.322, Dell)
- Ein nahtloser Wechsel im selben interaktiven Terminal ist mit offiziellen Mitteln nicht möglich; daher der optionale Starter.
- `--bg` ignoriert `--session-id`; die ID kommt aus der Ausgabe `backgrounded · <id>` und aus `claude agents --json`.
- Umgebungsvariablen werden nicht an `--bg`-Sessions vererbt (Daemon).
- Nur vertrauenswürdige Ordner: in einem nicht bestätigten Ordner scheitert `--bg` mit „Workspace not trusted“ (real geprüft, ergibt `launch_failed`).
- Hintergrundbefehle des Vorgängers laufen nach `claude stop` weiter (Heartbeat-Test), ihre Abschlussmeldung erreicht aber niemanden. Deshalb verfolgt die neue Session sie über Dateien, und der Stopp wartet standardmäßig auf ihr Ende.
- `claude agents --json` meldet bei laufender Hintergrundaufgabe `status: busy` trotz `state: done`; `session_handoff.py` wertet deshalb `state` und `inFlight` aus.
- Eine nach dem Start blockierte Session (`state: blocked`, wartet auf Eingabe) gilt als untätig und wird gestoppt; ihre Konversation bleibt erhalten.
- Ein untätiger Vorgänger belegt bis zum Stopp rund 300 MB RAM.
- Der Starter `claude-manager.ps1` ist nur per PowerShell-Parser und über den Einheitstest von `next-attach` geprüft, nicht in einem echten interaktiven Terminal.
- Ein Skill lässt sich nicht per Nachricht aus einer anderen Session auslösen; `/handoff` muss der Nutzer eingeben.
- Die Vollständigkeit der Übergabe hängt an Phase A, also am Modell. Der Snapshot sichert nur den technischen Stand.

## Tests
- Einheitstests mit `claude`-Attrappe: `test_session_handoff.py` (15 Fälle, zusammen mit `test_context_guard.py` 33).
- Echte Läufe im Testprojekt `.local/handoff-test/e2e` (ohne eigenes Git, Haiku, Effort low) am 12.11.2026:
  1. `/handoff` ohne laufende Agenten: Vorgänger `8abd53eb` → Nachfolgerin `28bbddb9` in 43 s, Hook-Ereignis `startup`, Vorgänger 9 s später gestoppt, nächste Aufgabe aus HANDOFF erledigt (`result/next_done.txt`), Gesamtdauer 75 s.
  2. Laufende Hintergrundaufgabe (Heartbeat als Codex-Ersatz): Stopp zurückgestellt, Aufgabe lief vollständig durch (150 von 150 Zeilen), danach `resume` → Vorgänger gestoppt.
  3. Fehlstart in nicht vertrautem Ordner: `launch_failed`, manueller Befehl, nichts beendet.
  4. Kontrolle: `--bg` ohne `bgIsolation: none` wird bei Write blockiert, mit der Einstellung nicht.
  5. Hauptrepository: HEAD und `git status` vor und nach allen Läufen identisch.
