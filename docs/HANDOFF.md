# Übergabe

Nur der Manager ändert diese Datei (E-08, E-15). Ältere Stände bis 07.11.2026: `docs/archiv/HANDOFF-bis-2026-11-07.md`.

## Stand 12.11.2026, 13:10 MEZ: Fable 5.2 leitet, PK-16c vor Review Runde 3

**Auftrag:** Nutzerauftrag 11.11.2026 (E-30): Fable 5.2 ist Manager und arbeitet eigenständig bis zur nächsten
Nutzeraktion; Codex implementiert, testet und prüft (Review immer in anderer, frischer Session). Ziel: vollständiges
501-Double-Out-Spiel mit automatischer Erkennung, Korrektur und zuverlässiger Bestätigung durch Entnahme.
**Hardware:** Lichtring und Beleuchtung sind seit 11.11. aus (Nutzer abwesend). Keine Kameratests, bis der Nutzer
Bereitschaft und Licht meldet. Bisher war keine Kamera nötig.

**Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main`. Uncommittet nur die zwei Auftragsdateien im Stamm.
**Nachtrag 13:40 Uhr:** Review Runde 3 (`pk16c-review-3.md`, Stand `be4ffc5`): NACHBESSERN mit nur einem MITTEL-Befund
(`test_02b` stellte den Fehler aus Runde 2 nicht nach; „die Produktkorrektur funktioniert“). Test korrigiert und
committet (Branch-HEAD nach `be4ffc5`; vom Manager gemessen: gegen den Quellstand `a06e83f` rot, auf HEAD grün).
**Gestartet:** Review Runde 4 (`.local/reviews/pk16c-review-prompt-4.md` → `pk16c-review-4.md`) und die volle
Vision-Suite auf `be4ffc5` (→ `.local/pk16c/results/pk16c-vision-full-v3.txt`, Produktivcode identisch zum HEAD).
Fehlen diese Ergebnisdateien, Schritt 1 und 2 unten selbst ausführen (Schritt 2 mit Prompt 4 statt 3).
Achtung bei Vergleichsläufen gegen alten Quellcode: `vision/pyproject.toml` setzt `pythonpath = ["src"]`; mit
`-o "pythonpath=<anderer src-Ordner>"` übersteuern.

### Sofort weiter (neue Session)
1. **PK-16c, Worktree `.local/worktrees/pk16c`, Branch `feature/pk16c-entnahme`, `be4ffc5` (sauber, alles committet).**
   Vom Manager auf `be4ffc5` geprüft: 47 PK-16c-Tests grün, 3 `xfail` (bekannte Grenze); Datensatz alle 85 Ergebnisse
   identisch zum Hauptbranch (70 korrekt, 1 `SICHER`, 0 falsch `SICHER`, Entnahme 32 von 32, 1 Zusatzereignis wie
   Hauptbranch). **Noch nicht auf `be4ffc5` gefahren:** `test_detection_machine.py`, `test_detection_empty.py`,
   `test_detection_motion.py`, `test_live.py` und die volle Vision-Suite (auf dem Vorgänger `a06e83f`: 2313 grün, rot
   nur der bekannte Replaytest, der nach dem Merge `xfail` ist).
   Befehl: `$w="<Repo>\.local\worktrees\pk16c"; $env:PYTHONPATH="$w\vision\src"; $env:LOCALDARTS_TEST_DATA="<Repo>\.local";
   $env:LOCALDARTS_LIVE501_DATA="$env:USERPROFILE\LocalDartsData\live501"; cd $w\vision;
   <Repo>\vision\.venv\Scripts\python.exe -m pytest -q --tb=line -p no:cacheprovider --basetemp (Join-Path $env:TEMP ...)`
   (rund 45 min, als Hintergrundbefehl).
2. **Review Runde 3** starten (Bash, Hintergrund):
   `cd <Repo>/.local/worktrees/pk16c && codex exec -s read-only -c model_reasoning_effort="high" -o <Repo>/.local/reviews/pk16c-review-3.md - < <Repo>/.local/reviews/pk16c-review-prompt-3.md > <Repo>/.local/reviews/pk16c-review-3.log 2>&1`
3. Bei FREIGABE: `git merge --no-ff feature/pk16c-entnahme` in `feature/mvp-auto-x01` (keine Konflikte erwartet; die
   `xfail`-Markierung E-33 des Hauptbranches bleibt), danach Vision-Suite gezielt und App-Suite, Doku nachziehen.
   Bei NACHBESSERN: Befund sachlich prüfen, Entwurf fortschreiben (§9), Codex-Implementierer, erneutes Review.
4. **PK-16b nachbessern:** Worktree `.local/worktrees/pk16b2` mit Branch `feature/pk16b-leerbild-v2` vom integrierten
   Stand anlegen, `feature/pk16b-leerbild` (`d87908f`) hineinmergen (Konflikte in `live.py` und `machine.py` zu
   erwarten, Manager löst sie oder lässt die Marker für Codex stehen und committet selbst), dann Codex mit
   `.local/prompts/pk16b-impl-2.md`, Suiten, unabhängiges Review, Merge.
5. Gesamtsuiten auf dem integrierten Stand (Vision mit Echtdaten, App, Node), dann **Testanleitung für den Nutzer**
   (Entnahme, Teilentnahme, Leerbild-Neuaufnahme, Außentreffer, vollständiges 501 bis Checkout) und anhalten.
6. Danach nach Bedarf: PK-16g (Lageausgleich), PK-16f (Vorschlag bei `UNSICHER`), PK-16e (Masken).

### Pakete
| Paket | Stand | Offen |
|---|---|---|
| PK-16a Auswertungswerkzeug | **FERTIG**, Review Runde 5 FREIGABE, gemergt `681c7d4` | Worktree `pk16a` entfernbar |
| PK-16d Statuszeile | **FERTIG**, Review Runde 3 FREIGABE, gemergt `08b219f`; App 1112 grün, 4 übersprungen, 46 Node-Tests | Worktree `pk16-ui` entfernbar |
| PK-16c Entnahme | `be4ffc5`, zwei Reviewrunden NACHBESSERN, alle Befunde bearbeitet, **Review Runde 3 ausstehend**, nicht gemergt | siehe oben, Schritte 1 bis 3 |
| PK-16b Leerbild-Neuaufnahme | `d87908f`, Review Runde 1: 2 HOCH, 2 MITTEL, nicht gemergt | Schritt 4 |
| 190 mm `4840fc6` | im Hauptbranch noch aktiv, unsicher (Review 2 HOCH) | entfällt mit Merge von PK-16c (dort 350 mm) |
| PK-16e Replaytest 20/130 | Ursache geklärt, `xfail(strict)` (E-33), `docs/m3/PK-16e-mehrdeutige-sichten.md` | Maskenverbesserung erst mit bestätigten Würfen |
| PK-16f Live-Wurffehler | Analyse `docs/m3/PK-16f-live-wurffehler.md` | Vorschlag bei `UNSICHER` plausibilisieren |
| PK-16g Lageausgleich | neu, nur beschrieben (Entwurf §8) | Lage und Helligkeit vor der Differenz ausgleichen |
| PK-17b bis d | zurückgestellt (E-32) | – |

### PK-16c in Kürze (Einzelheiten: `docs/m3/PK-16c-entnahme-entwurf.md`, Reviews: `docs/reviews/PK-16.md`)
- **Ursache des Live-Fehlers** (an echten Bildern reproduziert): Leerprüfung zählte verstreute Einzelpixel einer
  alternden Referenz; Entnahme wurde als Phantom-`MISS` gewertet; geschrumpfte Restmasken sperrten `LEER` dauerhaft;
  danach `not_armed`. 190 mm behob das nicht.
- **Gültiger Entwurf:** §3 mit den Änderungen aus §6 (J, L, M) und §8. §5 und §7 sind überholt. Umgesetzt in
  `vision/src/localdarts_vision/detection/machine.py` und `live.py`:
  Leerkriterium streng (Summe ≤ 60) oder gelockert (größte Fläche < 48, Summe ≤ 600), gelockert nur ohne offenes
  unerklärtes Erscheinen; Präsenz mit festem Nenner; Entnahme erzeugt nie einen Treffer aus Resten in alten
  Silhouetten; Leerreferenz wird nur als Abschluss einer Entnahme erneuert; eigene feste Referenz für die
  Trefferauswertung; `UNBEKANNT/referenz_veraltet` nach 5 s statt Hänger; Radius wieder 350 mm; Diagnosewerte und
  Board-Captures im Worker. Trefferauswertung für Erscheinendes unverändert wie vor PK-16c.
- **Verworfen:** Schalter „nichts Neues“ vor der Trefferauswertung (K, K′): verschluckt dünne Folgedarts.
- **Bekannte Grenzen:** (a) plötzlicher Lagesprung ab 0,7 px bei steckenden Darts ohne neuen Dart kann einen
  Zusatztreffer erzeugen, wie vor PK-16c (3 Tests `xfail(strict)`, Folgearbeit PK-16g); (b) Struktur mit Bruchstücken
  unter 20 Pixeln und Summe 61 bis 600 sperrt `LEER` nicht mehr; (c) Schwellen aus wenigen echten Entnahmen,
  Bestätigung am Board steht aus; (d) langsames Erscheinen ohne Bewegungsimpuls bleibt unbemerkt, wie vor PK-16c.
- **Messwerte:** leer höchstens 14 Pixel größte Fläche und 195 Summe, belegt mindestens 198 und 442; Leerprüfung
  Median rund 28 bis 34 ms je Bildsatz (vorher 17 ms).

## Arbeitsumgebung
- **Tests:** `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten `LOCALDARTS_TEST_DATA=<Repo>\.local`, 30 bis
  45 min; Live-Captures `LOCALDARTS_LIVE501_DATA=%USERPROFILE%\LocalDartsData\live501`), `cd app;
  .venv\Scripts\python.exe -m pytest` (rund 3 min), `cd app; node --test (Get-ChildItem tests\ui\*.test.mjs | % FullName)`.
  Bei pytest immer `--tb=line` oder `--tb=no` und Ausgabe kürzen (lange Assertions sprengen den Kontext).
- **Datensatzvergleich:** `python -m localdarts_vision.evaluation run --dataset <datasets>\probe-2026-11-06 --dataset
  <datasets>\haupt-teil1-2026-11-06 --calibration .local\kalibrierung\2026-11-06_abend --lage szene --modus automat
  --frame 0 --out <neuer Ordner>`; Vergleichsbasis Hauptbranch `.local/pk16c/results/pk14-automat-szene-f0-main-080421`.
- **Worktrees:** keine eigene venv; `PYTHONPATH=<worktree>\vision\src` bzw. `\app\src` mit der venv des Hauptprojekts.
  Kein `--basetemp` im Repository. Alte gemergte Worktrees (`pk-03` bis `pk-14`, `live501-*`, `pk16a`, `pk16-ui`)
  können entfernt werden (nicht ohne Nutzerwunsch löschen).
- **Codex:** CLI 0.167.0, Modell `gpt-6.1-sol`. Immer als Hintergrundbefehl aus der Bash-Shell (UTF-8), Ende meldet
  sich selbst. Read-only-Sessions können pytest nicht ausführen. **Die Sandbox kann in Worktrees nicht committen
  (`index.lock`); der Manager committet nach eigenem Testlauf.** Fortsetzen einer Session:
  `codex exec resume <session id> -c sandbox_mode="workspace-write" - < Auftrag` (ID steht im Protokollkopf).
  Aufträge `.local/prompts/`, Reviewprompts und Berichte `.local/reviews/`.
- **Codex-Limit:** Am 11.11. um 19:30 MEZ „usage limit“ nach rund 1,5 h mit bis zu vier Sessions, frei ab 22:52 Uhr.
  Seitdem höchstens zwei Sessions zugleich. Bei Limit warten, nicht ersatzweise neu starten. Den Kontingentreset
  löst nur der Nutzer ein.
- **Freigaben am Rechner:** Ist der Nutzer abwesend, werden Befehle mit Rückfrage abgelehnt. Bewährt ohne Rückfrage:
  PowerShell für Tests und Git, Bash für `codex exec` und kurze Git-Befehle, Edit/Write für Dateien. Vermeiden:
  Bash mit `export`, Heredoc plus pytest in einem Befehl.
- **Daten:** Live-Captures `%USERPROFILE%\LocalDartsData\live501` (36 Captures, Kopie auf `Z:`), Datensätze
  `%USERPROFILE%\LocalDartsData\datasets\` (Probe 25, Teil 1 60; Besonderheiten im Archiv-Handoff und in
  `docs/m3/PK-11-abschlussbericht-2026-11-06.md`). Holdout nie zur Abstimmung. Originale nie ändern.
- **Kalibrierung:** `.local/kalibrierung/2026-11-06_abend/`, vorläufig abgenommen (E-19).
- **Start Live-501:** `powershell -ExecutionPolicy Bypass -File tools\Start-Live501.ps1 -Live`, http://127.0.0.1:8765/
  (ohne `-Live` Simulation). Nur nach Bereitschaftsmeldung des Nutzers.
- **Geräte:** DSHOW-Index nicht stabil, Identität per Bildinhalt (E-03). Lichtring vor jeder Aufnahme bestätigen lassen.

## Offene Risiken
- PK-16c ist nicht freigegeben; der Hauptbranch enthält weiter die fehlerhafte Entnahmeerkennung mit 190 mm.
- Trefferkorrektheit der Live-Würfe ist nicht gemessen (keine Ground Truth); 3 grobe Fehlortungen unter 34 Darts,
  25 von 36 Darts nur zwei Kameras, fast alles `UNSICHER`.
- Bildlage wandert langsam gegen die Kalibrierung; Wirkung auf lange Sitzungen ungeprüft.
- Vollständiges 501-Double-Out-Spiel mit Checkout wurde noch nie abgeschlossen.
- Suiten Hauptbranch (11.11.): `vision` 2 rot (Entnahme 31 von 32 mit 190 mm; sporadischer `test_user_interrupt…`).

**Offen beim Nutzer:** Bereitschaft und Licht für den nächsten Spieltest; Kalibrierung produktiv ja/nein (E-19).
