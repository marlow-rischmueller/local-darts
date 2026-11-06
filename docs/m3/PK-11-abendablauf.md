# PK-11 Ablauf Kalibrierung und Datensatzaufnahme

Für Manager und Nutzer; eine neue Session kann hier direkt fortsetzen. Plan und Positionen: `docs/m3/PK-11-datensatzplan.md`. Format: `docs/schnittstellen/PK-11-datensatz.md`.

**Speicherorte, alle außerhalb von Git:**
- Kalibrierung: `.local/kalibrierung/<Name>/` (per `/.local/` ignoriert). Die produktive Kalibrierung `.local/oss_sandbox/dartscore_home/data/calibration/` wird nicht verändert.
- Datensätze: `%USERPROFILE%\LocalDartsData\datasets\<id>\`. Das Werkzeug lehnt Datenstämme innerhalb eines Git-Repositorys ab, auch `.local/`.

Befehle aus `vision/` mit `..\vision\.venv`-Python (`.venv\Scripts\python.exe`). Identität vor der ersten Kalibrierung per Sichtprüfung: Am unteren Bildrand steht die Kameranummer. Stand 06.11.2026: Gerät 0 = S16, 1 = S20, 2 = S15. Der DSHOW-Index ist nicht stabil, vor jeder Sitzung `check` ausführen.

## 1. Vorbedingungen
Nutzer bestätigt: am Board, Lichtring an, Board leer, Kalibrierung darf beginnen.

## 2. Kameras prüfen
```text
.venv\Scripts\python.exe -m localdarts_vision.dataset check --references <Kalibrierordner> --seconds 8 --out ..\.local\pk11\check-<Name>
```
Soll: 1280×720, MJPG, mindestens 20 FPS, 0 Wiederholbilder, Identität `bildinhalt`.

## 3. Kalibrieren
```text
.venv\Scripts\python.exe -m localdarts_vision.dataset calibrate --references <alt> --start <alt> --out ..\.local\kalibrierung\<Name> --confirm-board-empty --light lichtring_an --images 8 --interval 1.0 [--assign 0=S16,1=S20,2=S15]
```
Abnahme je Kamera: Status `ANGENOMMEN`, CV-RMS ≤ 1,5 mm, Restfehler und Bildrest in Grenzen (`fit-report.json`), Sichtprüfung `overlay.png`: Ringe und Drähte sitzen auf dem Board, Leerbild zeigt keinen Dart. Die Bestätigung des leeren Boards ersetzt keine dieser Prüfungen.

## 4. Probe
```text
.venv\Scripts\python.exe -m localdarts_vision.dataset run --plan datasets\plans\probe-v1.json --dataset-id probe-2026-11-06 --references ..\.local\kalibrierung\<Name> --calibration ..\.local\kalibrierung\<Name> --light lichtring_an
```
Oberfläche: `http://127.0.0.1:8765/`. Unterbrechung: Strg+C, Fortsetzen mit `--resume probe-2026-11-06`.
Rückfälle: „Jetzt aufnehmen“, „Neu aufnehmen“, „Schritt überspringen“.

## 5. Prüfen
```text
.venv\Scripts\python.exe -m localdarts_vision.dataset verify <Datensatzordner>
.venv\Scripts\python.exe -m localdarts_vision.dataset report <Datensatzordner>
```
Bildqualität, Kamerazuordnung, Metadaten, Stabilität, Wahrheitseingaben, fehlende Aufnahmen.

## 6. Hauptdatensatz
Nur nach Prüfung. `datasets\plans\haupt-v1.json`, `--dataset-id haupt-2026-11-06`. Reihenfolge: `dev` zuerst, dann `holdout`. Holdout-Daten nicht für Abstimmung öffnen.
