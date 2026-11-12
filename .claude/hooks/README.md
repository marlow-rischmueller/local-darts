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
