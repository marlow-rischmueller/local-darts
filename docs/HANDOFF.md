# Übergabe

Nur der Manager ändert diese Datei (E-08, E-15). Ältere Stände bis 07.11.2026: `docs/archiv/HANDOFF-bis-2026-11-07.md`.

## Stand 11.11.2026: Fable 5.2 leitet, PK-16 in Arbeit

**Auftrag:** Nutzerauftrag 11.11.2026 (E-30): Fable 5.2 ist Manager und arbeitet eigenständig bis zur nächsten
Nutzeraktion; Codex implementiert, testet und prüft (Review immer in anderer, frischer Session). Ziel: vollständiges
501-Double-Out-Spiel mit automatischer Erkennung, Korrektur und zuverlässiger Bestätigung durch Entnahme.
**Hardware:** Lichtring und Beleuchtung sind seit 11.11. aus (Nutzer abwesend). Keine Kameratests, bis der Nutzer
Bereitschaft und Licht meldet.

**Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main`. Uncommittet nur die zwei Auftragsdateien im Stamm.

### Ergebnisse dieser Session
- **Zählungen PK-16a geklärt:** 38 = 36 Captures + 2 `calibration`-Ordner; 36 Dart-Ausgaben = 34 gewertet + 2 vom
  Spiel abgelehnt. Keine Trefferquote ableitbar.
- **Ursache der Entnahmeprobleme an echten Bildern reproduziert** (`docs/m3/PK-16c-entnahme-entwurf.md`):
  Leerprüfung zählt verstreute Einzelpixel einer alternden Referenz (Grenze 60), Entnahme wird als Phantom-`MISS`
  gewertet, geschrumpfte Restmasken sperren `LEER` dauerhaft; danach `not_armed`. 190 mm behebt das nicht.
- **Entwurf PK-16c festgelegt** (A Flächenkriterium, B mitlaufende Referenz, C fester Nenner, D Entnahme vor Treffer,
  E `referenz_veraltet`, F zurück auf 350 mm, G Diagnose), E-31.
- **Reviews Runde 1, alle NACHBESSERN** (`docs/reviews/PK-16.md`, Rohberichte `.local/reviews/pk16*-review-1.md`).
  Nichts davon ist bisher integriert.

### Pakete
| Paket | Branch, Worktree | Stand | Nächster Schritt |
|---|---|---|---|
| PK-16c Entnahme | `feature/pk16c-entnahme`, `.local/worktrees/pk16c` | Entwurf `4cd63fc`; Codex-Testautor läuft | Tests prüfen (ROT aus richtigem Grund), frischer Codex-Implementierer, Manager fährt Suiten inkl. Echtdaten und PK-14-Replay, unabhängiges Review, Merge |
| Statuszeile | `feature/pk16-statuszeile`, `.local/worktrees/pk16-ui` | Codex-Nachbesserung läuft | Suiten, unabhängiges Review, Merge |
| PK-16a Werkzeug | `feature/pk16a-auswertung`, `.local/worktrees/pk16a`, `d518f76` | Review: 1 HOCH, 2 MITTEL (Vollständigkeitsabgleich, Identitätsprüfung, `audit()`-Tests); Zahlen bestätigt | Codex-Nachbesserung, Review, Merge |
| PK-16b Leerbild | `feature/pk16b-leerbild`, `.local/worktrees/pk16b`, `d87908f` | Review: 2 HOCH, 2 MITTEL | Nach Merge von PK-16c auf neuen Stand heben und nach Entwurf §3 nachbessern (Annahme wie Workerstart, Ausfallpfad, Schärfen, `request_id`) |
| 190 mm `4840fc6` | im Hauptbranch | Review: 2 HOCH, unsicher | Wird in PK-16c auf 350 mm zurückgenommen (E-31) |
| Roter Replaytest 20/130 | Hauptbranch | offen | Nach PK-16c untersuchen (Phase D) |
| PK-17b bis d | – | zurückgestellt (E-32) | Kein automatisierter Autodarts-Zugriff ohne geklärte Zulässigkeit |

**Laufende Hintergrundarbeit:** zwei Codex-Sessions (`pk16c-tests-1`, `pk16-statuszeile-impl-1`), Protokolle
`.local/reviews/*.log`, Aufträge `.local/prompts/`. Keine Kameras, kein Server.

### Reihenfolge bis zum nächsten Spieltest
1. PK-16c implementieren, prüfen, mergen. 2. Statuszeile und PK-16a mergen. 3. PK-16b nachbessern, prüfen, mergen.
4. Roten Replaytest klären. 5. Gesamtsuiten auf dem integrierten Stand. 6. Testanleitung für den Nutzer
(Entnahme, Teilentnahme, Leerbild-Neuaufnahme, Außentreffer, vollständiges 501 bis Checkout), dann anhalten.

## Arbeitsumgebung
- **Tests:** `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten `LOCALDARTS_TEST_DATA=<Projekt>\.local`, rund
  11 bis 30 min; Live-Captures `LOCALDARTS_LIVE501_DATA=%USERPROFILE%\LocalDartsData\live501`), `cd app;
  .venv\Scripts\python.exe -m pytest`, `cd app; node --test tests/ui/`, `node --test vision/tests/web/`.
- **Worktrees:** keine eigene venv; `PYTHONPATH=<worktree>\vision\src` bzw. `\app\src` mit der venv des Hauptprojekts.
  Kein `--basetemp` im Repository. Alte gemergte Worktrees (`pk-03` bis `pk-14`, `live501-*`) können entfernt werden.
- **Codex:** CLI 0.167.0, Modell `gpt-6.1-sol`. Immer als Hintergrundbefehl mit Prozessende-Meldung starten
  (`codex exec -s read-only|workspace-write --add-dir <Repo>\.git -c model_reasoning_effort=... -o <Bericht> - < Auftrag`),
  aus der Bash-Shell wegen UTF-8. Read-only-Sessions können pytest nicht ausführen; Suiten fährt der Manager.
- **Daten:** Live-Captures `%USERPROFILE%\LocalDartsData\live501` (36 Captures, Kopie auf `Z:`), Datensätze
  `%USERPROFILE%\LocalDartsData\datasets\` (Probe 25, Teil 1 60; Besonderheiten siehe Archiv-Handoff und
  `docs/m3/PK-11-abschlussbericht-2026-11-06.md`). Holdout nie zur Abstimmung. Originale nie ändern.
- **Kalibrierung:** `.local/kalibrierung/2026-11-06_abend/`, vorläufig abgenommen (E-19).
- **Start Live-501:** `powershell -ExecutionPolicy Bypass -File tools\Start-Live501.ps1 -Live`, http://127.0.0.1:8765/
  (ohne `-Live` Simulation). Nur nach Bereitschaftsmeldung des Nutzers.
- **Geräte:** DSHOW-Index nicht stabil, Identität per Bildinhalt (E-03). Lichtring vor jeder Aufnahme bestätigen lassen.

## Offene Risiken
- Schwellen der Leerprüfung stützen sich auf wenige echte Entnahmen; Bestätigung am Board steht aus.
- Trefferkorrektheit der Live-Würfe ist nicht gemessen (keine Ground Truth); fast alles `UNSICHER`.
- Bildlage wandert langsam gegen die Kalibrierung; Wirkung auf lange Sitzungen ungeprüft.
- Vollständiges 501-Double-Out-Spiel mit Checkout wurde noch nie abgeschlossen.

**Offen beim Nutzer:** Bereitschaft und Licht für den nächsten Spieltest; Kalibrierung produktiv ja/nein (E-19).
