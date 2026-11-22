# Status

Nur der aktuelle Stand. Frühere Stände: `docs/archiv/STATUS-bis-2026-11-22.md`.

## 22.11.2026 – Bereinigung und Fertigstellung gestartet (E-66)
- **Integrationsbranch:** `feature/mvp-auto-x01`. Letzter Code-Stand vor der Bereinigung: PK-18g (`b23296f`); seither
  Doku, Skript-Pfade (Kalibrierung, E-67) und Git-Bereinigung.
- **Erkennung, zuletzt gemessen** (Live-Test 1, 21.11., AKTUELLE_HARDWARE, Code `01eb114`): 105 bestätigte Würfe,
  101 Feld richtig, 4 korrigiert, 0 übersehen, 0 Phantom, 0 falsch `SICHER` (`docs/m3/PK-19-livetest-1-ergebnis.md`).
- **Tests, Ausgangsmessung B0.3** (22./23.11., Code `178929a`, SIMULIERT/REPLAY, `.local/baseline-2026-11-22/`):
  Vision 83 Dateien 4 671 bestanden, 3 Skip, 4 erwartete `xfail`, **1 Fehlschlag** (`test_live.py::
  test_user_interrupt_during_api_recording_closes_cleanly`, danach 10/10 + Datei grün → nicht deterministisch); Safety-Sweep
  94 + 1 Skip (10:42 min); App 1 791 bestanden/4 Skip (12:13 min); Node 364/364. JUnit je Datei als Testliste.
- **Replay-Referenz B0.4** (23.11., Code `04184c7`, REPLAY, `.local/baseline-2026-11-22/replay-178929a/`): 443 Darts aus
  allen Captures (07./12./13./21.11.); bestätigt Feld 19/25 + 17/18 + 35/35 richtig, **0 falsch SICHER**; 314 Abweichungen
  zum Live-Ergebnis (bekannte Grenze des Standbild-Replays, `docs/m3/PK-16j-replay-werkzeug.md`). Vergleich künftiger
  Stände: `pk16j_replay.py compare <referenz> <neu>`; maßgeblich ist Gleichheit je Dart, nicht die Live-Trefferquote.
- **Bekannte Defekte:** Aufnahmewerkzeug: Strg+C kann `frames.csv` eine Zeile mehr als `session.json` hinterlassen (D1, selten); Leerbild mit Hand angenommen (B5 → P1.2), Start-Sperre durch Weißabgleich (P1.3), Kamera-Neustart
  bei Spielwechsel (P1.1), I1 (P1.4, aus Analyse, noch nicht auf Hauptlinie reproduziert).
- **Blocker:** Codex-Wochenlimit bis 27.11.2026 12:21; Hardwaretests nur nach Bereitschaftsmeldung.

## Stand je Ebene
| Ebene | Inhalt |
|---|---|
| Implementiert | X01-Kern mit Korrektur/Legs/Sets/In-Out, Ereignisspeicher, Backup/Restore, Server, TV-UI (Hoch/Quer), Kamerabetrieb, Kalibrierung, Erkennung mit Entnahme, Live-Worker/Bridge, Bestätigungsmodus, Checkout-Vorschläge |
| Unabhängig geprüft | alle integrierten Pakete bis PK-18g (Reviews `docs/reviews/`, `.local/reviews/`) |
| Am Board nachgewiesen | Live-Test 1 (21.11.): vollständige Spiele mit automatischer Erkennung, Entnahme, Korrektur |
| Nicht nachgewiesen | Kern-Akzeptanzfälle (NOT_RUN), Funktionen der Phase 3, Dauerbetrieb über Spielwechsel |
