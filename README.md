# Local Darts (CustomDartSoftware)

Lokale, offline lauffähige Steel-Darts-Software mit drei OV9732-USB-Kameras, Treffererkennung auf der CPU, X01-Spiel
mit Korrektur, Ereignisspeicher, Wiederherstellung und Browser-Oberfläche für TV und Mobilgerät.

## Einstieg
- Regeln: `CLAUDE.md` · Plan: `docs/PLAN.md` · Stand: `docs/STATUS.md` · Pakete: `docs/TASKS.md` · Übergabe:
  `docs/HANDOFF.md` · Entscheidungen: `docs/DECISIONS.md` · Bereinigungen: `docs/BEREINIGUNG.md`
- Anforderungen: `docs/01-pflichtenheft.md`; Architektur Ist-Stand: `docs/02-architektur.md`; Schnittstellen:
  `docs/schnittstellen/`; Formate: `docs/formats/`; ADRs: `docs/adr/`.
- Historisches (Meilensteine M0/M1a/M1b, alte Pläne, Übergaben): `docs/m0/`, `docs/m1a/`, `docs/m1b/`, `docs/m3/`,
  `docs/archiv/`.

## Code
- `vision/` – Kameras, Kalibrierung, Erkennung, Live-Worker, Aufnahme/Replay (`vision/README.md`).
- `app/` – Spielregeln, Speicher/Backup, Server, Live-Bridge, Oberfläche.
- `tools/` – Start- und Sicherungsskripte für den Dell.

## Start (Dell)
`tools\Start-Live501.ps1` (ohne Kameras) bzw. `tools\Start-Live501.ps1 -Live` (mit Kameras), Browser
`http://127.0.0.1:8765/`. Daten liegen im Datenstamm `%USERPROFILE%\LocalDartsData`, nie im Repository.

Autostart nach Windows-Login: `tools\Install-Autostart.ps1` (Entfernen mit `-Remove`); Serverlogs unter
`%USERPROFILE%\LocalDartsData\live501\logs` (die neuesten 10).
Diagnose-Export fuer Support: `tools\Export-Diagnose.ps1` (`-Runs 5`, `-WhatIf`) erzeugt ein ZIP auf dem Desktop (nur Logs,
Lauf-Textdateien, Versionen, Kalibrier-Hashes; keine Bilder/Datenbank).
