---
name: handoff
description: Schließt die aktuelle Manager-Session sauber ab (Doku, Snapshot, Kurzauftrag) und startet eine neue Claude-Code-Session mit frischem Kontext, die eigenständig weiterarbeitet. Nur durch den Nutzer mit /handoff auszulösen.
disable-model-invocation: true
---

# /handoff – Sessionwechsel mit frischem Kontext (E-36)

Der Nutzer hat `/handoff` eingegeben. Arbeite die drei Phasen **in dieser Reihenfolge** ab.
Technik und Grenzen: `.claude/hooks/README.md`, Abschnitt „/handoff“.

## Verbote während des Handoffs
- Keine vollständigen Testläufe, keine Änderungen an Produktivcode, kein Commit unfertiger
  Implementierungen, kein Push, kein Merge nach `main`.
- Keine laufende Codex- oder Claude-Aufgabe beenden, nichts löschen, keine Prozesse abschießen.
- Keine neuen Agenten oder Implementierungen starten.
- Läuft gerade ein eigener Hintergrundbefehl, der in wenigen Minuten fertig wird und dessen
  Ergebnis für den Übergabestand wichtig ist, darf kurz darauf gewartet werden. Sonst den
  laufenden Stand mit Session-ID, Protokoll- und Berichtspfad dokumentieren und weitermachen.

## Phase A – Übergabestand sichern
1. Lesend prüfen: `git status --short`, `git branch --show-current`, `git worktree list`,
   und für Worktrees mit aktiver Arbeit `git -C <wt> status --short` und `git -C <wt> log -1 --oneline`.
2. Laufende Aufgaben erfassen: eigene Hintergrundbefehle und Subagenten dieser Session,
   Codex-Protokolle unter `.local/reviews/` (Session-ID, Bericht vorhanden?),
   `claude agents --json` (unter Git Bash).
3. Aus dem Gesprächsverlauf festhalten, was nur dort steht: abgeschlossene und offene
   Arbeiten, Entscheidungen mit Begründung, reproduzierte Befunde, ausstehende Tests und
   Reviews, Blocker, offene Nutzerfragen, die konkreten nächsten Schritte.
4. Dokumente aktualisieren (nur Doku, knapp und tatsächlich):
   - `docs/HANDOFF.md`: aktueller Stand, laufende Agenten mit IDs und Pfaden, Worktrees mit
     uncommitteten Änderungen, nächster sicherer Schritt. Pflicht – `launch` lehnt ab, wenn
     die Datei älter als 2 Stunden ist.
   - `docs/STATUS.md`, `docs/TASKS.md`: nur wenn sich etwas geändert hat.
   - `docs/DECISIONS.md`: neue Entscheidungen dieser Session, die dort noch fehlen.
5. Optional, wenn der aktuelle Branch nicht `main` ist: nur diese Doku-Dateien committen,
   z. B. `git commit -m "Docs: handoff <Thema>" -- docs/HANDOFF.md docs/STATUS.md docs/TASKS.md docs/DECISIONS.md`
   (nur Dateien angeben, die geändert wurden). Nie andere Dateien stagen oder committen.
6. Snapshot und Handoff-Ordner anlegen:
   `python -I .claude/hooks/session_handoff.py prepare`
   Die JSON-Ausgabe nennt `handoff_dir`, `brief`, erkannte Sessionart, Modell, Effort,
   Rechtemodus und weitere Claude-Sessions im Projektordner. Steht etwas in
   `other_sessions_active`, **abbrechen** und dem Nutzer melden (kein zweiter Manager).

## Phase B – Kurzauftrag für die neue Session
Schreibe mit dem Write-Werkzeug genau an den absoluten Pfad aus dem Feld `brief` der
prepare-Ausgabe (neue Datei, 30–80 Zeilen, Deutsch):

```
# Fortsetzungsauftrag <Datum Uhrzeit>
## Aktives Arbeitspaket
<Paket, Ziel, Branch/Worktree, Stand in 2–4 Sätzen>
## Laufende Aufgaben – NICHT neu starten
<je Aufgabe: Art (Codex/Claude/Befehl), Session-ID, Worktree, Auftrags-, Protokoll-, Berichtspfad, erwartetes Ende; oder „keine“>
## Uncommittete Änderungen
<Worktree: Dateien, gehört zu welcher Aufgabe, nicht anfassen bis …; oder „keine“>
## Ausstehende Tests und Reviews
<…>
## Nächster Schritt
<eine konkrete, sofort ausführbare Aufgabe mit Befehlen/Pfaden; danach die folgenden 2–4 Schritte>
## Offene Nutzerentscheidungen und Grenzen
<was die neue Session nicht selbst entscheiden darf; Hardwaretests nur nach Bereitschaftsmeldung>
```

Nur belegte Angaben; Unbekanntes als unbekannt markieren. Keine Geheimnisse.

## Phase C – Neue Session starten
1. `python -I .claude/hooks/session_handoff.py launch "<handoff_dir>"`
   - Startet `claude --bg` mit demselben Modell, Effort und Rechtemodus und einem kurzen
     Startauftrag (verweist auf `brief.md` und die Doku). Die neue Session hat frischen
     Kontext. Prüft per `claude agents --json`, dass sie läuft.
   - Bei Ablehnung (`ok: false` mit `error`): Ursache beheben (z. B. HANDOFF.md
     aktualisieren) und `launch` erneut ausführen. Nicht mit `--skip-doc-check` oder
     `--allow-other-active` umgehen, außer der Nutzer verlangt es.
2. Ergebnis melden, dann **keine weiteren Werkzeugaufrufe**:
   - Erfolg: Kurz-ID der neuen Session, `claude attach <id>` zum Ansehen, Handoff-Ordner,
     und das Feld `predecessor_end` wörtlich. Hintergrund-Vorgänger werden von der neuen
     Session per `claude stop` beendet, sobald sie untätig sind; ihr Transkript bleibt.
   - Fehlschlag (`status: launch_failed`): Fehlertext, den Befehl aus `manual` und den
     Hinweis, dass diese Session weiterläuft und nichts verloren ist.
3. Nach erfolgreichem Start ist die neue Session zuständig. Treffen in dieser Session danach
   noch Meldungen ein (z. B. Abschluss einer Codex- oder Hintergrundaufgabe), nur mit einem
   Satz bestätigen und auf die neue Session verweisen: keine Werkzeugaufrufe, keine neue
   Arbeit. Die neue Session verfolgt solche Aufgaben über Protokoll- und Berichtsdateien.
