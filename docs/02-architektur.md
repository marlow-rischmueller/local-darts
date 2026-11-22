# Architektur (Ist-Stand 22.11.2026)

Ursprüngliche Referenzarchitektur (Node/React-Vorschlag, Oktober 2026): `docs/archiv/02-architektur-referenz-2026-10.md`.
Abweichung begründet in ADR-0005 und E-04 (UI ohne Node-Build), E-16 (Worker als eigener Prozess).

```text
3× OV9732 ──► Vision-Worker (Prozess, vision/live.py) ──JSON Lines stdin/stdout──► LiveBridge (app/live/bridge.py)
               Kamera-Rig, Kalibrierung, Lageausgleich,            Marke (binding), Sequenzprüfung,
               DetectionMachine (Bewegung/Ruhe, Beobachtung        Übersetzung in Spielkommandos
               je Kamera, Fusion, Board-Zustand), Captures                     │
                                                                                ▼
Browser (TV/PC/Mobil) ◄─HTTP/WebSocket─► FastAPI-Server (app/server) ─► GameSession ─► Match (Event Sourcing)
 Vanilla-JS, ohne Build                    Sicherheit, Hub, Bestätigung              Regeln: app/game
                                                                                     Speicher: SQLite append-only
```

## Verantwortlichkeiten
- **Vision-Worker** (`vision/src/localdarts_vision/live.py`): kennt weder Spieler noch Wertung. Meldet `hello`, `status`,
  `dart` (Feld, Lage in mm, Qualität `SICHER`/`UNSICHER`/`KEIN_TREFFER`), `board` (`LEER`/`BELEGT`/`TEILENTNAHME`/
  `UNBEKANNT` mit Begründung), `error`, `reference_recapture`. Kommandos: `reset_visit`, `bind`, `reference_recapture`,
  `stop`. Jede Meldung trägt die zuletzt empfangene Marke; Meldungen mit alter Marke verwirft die Bridge.
  Vertrag: `docs/schnittstellen/PK-08-live.md`.
- **Erkennung** (`vision/.../detection`): `observe.py` (Differenz, Maske, Achse, Spitze je Kamera), `fuse.py`
  (Achsenschnitt, Qualität), `machine.py` (Ruhe, Treffer, Entnahme, Sperren, Kamerazuordnung). Schwellen benannt in
  `config.py`/`MachineConfig`.
- **Kalibrierung/Kameras** (`vision/.../calibration`, `cameras`): Homographie + k1 (E-17), Identität per Bildinhalt (E-3),
  Lageausgleich gegen Referenzbild. Produktive Kalibrierung im Datenstamm (E-67).
- **LiveBridge** (`app/src/localdarts/live/bridge.py`): einziger Ort, an dem Worker-Meldungen zu Spielkommandos werden
  (`RecordDart`, `ObserveBoard`); Bindung an Spiel und Durchgang über Marken; Ausfall ⇒ `UNBEKANNT`, nie `LEER`.
- **Spiel** (`app/src/localdarts/game`): Kommandos → Ereignisse → Zustand; X01 mit In/Out, Legs/Sets, Bust, Korrektur
  mit Neuberechnung; automatische Darts nur bei `armed` (bestätigtes `LEER`). Vertrag: `docs/schnittstellen/PK-01-game-core.md`.
- **Speicher** (`app/src/localdarts/storage`): SQLite, Tabellen `matches`, `events` (append-only), `annotations`
  (Bestätigungsmodus, E-50); Backup/Restore mit Manifest (`backup.py`).
- **Server/UI** (`app/src/localdarts/server`): REST + WebSocket, lokale Sicherheitsmiddleware, statische UI.

## Betrieb
- Start über `tools/Start-Live501.ps1`; mit `-Live` startet der Server den Worker (Kameras) beim Serverstart, ohne
  `-Live` nie (Offline-Tests). Zielbild Kamerabetrieb über Spielwechsel hinweg: E-68 / `docs/PLAN.md` P1.1.
- Daten: `%USERPROFILE%\LocalDartsData` (`live501/app` DB, `live501/captures`, `datasets`, `calibration`).
