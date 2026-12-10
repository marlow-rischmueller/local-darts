# Local Darts – interne Dokumentation und Bedienung

> Früheres Haupt-README. Pfade sind relativ zur Wurzel des Repositorys angegeben.

Lokale, offline lauffähige Steel-Darts-Software mit drei OV9732-USB-Kameras, Treffererkennung auf der CPU, X01-Spiel
mit Korrektur, Ereignisspeicher, Wiederherstellung und Browser-Oberfläche für TV und Mobilgerät.

## Einstieg
- Öffentliche Projektvorstellung (Englisch): `README.md`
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

`tools\Install-Verknuepfung.ps1` legt **LocalDarts** auf dem Desktop an. Die Verknüpfung startet Local Darts mit
Kameras und öffnet den Browser. `-Ziel Autostart` legt sie stattdessen für die Windows-Anmeldung an.
`-Remove` entfernt die Verknüpfung am gewählten Ziel. Die letzten zehn Serverlogs liegen unter
`%USERPROFILE%\LocalDartsData\live501\logs`.

Mit **Zur Startseite** verlässt du die Spielansicht. Über **Fortsetzen** gelangst du zurück ins laufende Spiel.
Wenn du ein neues Spiel startest, zeigt Local Darts zuerst die Spieler und Restpunkte des laufenden Spiels an.
Erst nach deiner Bestätigung wird das alte Spiel beendet und das neue gestartet.

Diagnose-Export fuer Support: `tools\Export-Diagnose.ps1` (`-Runs 5`, `-WhatIf`) erzeugt ein ZIP auf dem Desktop (nur Logs,
Lauf-Textdateien, Versionen, Kalibrier-Hashes; keine Bilder/Datenbank).
