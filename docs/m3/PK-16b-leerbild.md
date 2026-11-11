# PK-16b – Referenz-Leerbild im laufenden Spiel

Implementierung vom 11.11.2026 auf `feature/pk16b-leerbild`, Basis
`8141019e540264844cc70538f6b49244f274d9c2`. Schnittstelle:
[`PK-08-live.md`](../schnittstellen/PK-08-live.md#pk-16b-leerbild-im-laufenden-spiel-neu-aufnehmen-11112026).
Unabhängiges Review durch den Manager: **AUSSTEHEND**. HANDOFF bleibt beim Manager.

## Design und Abnahmeumfang

Ziel: explizit bestätigte Neuaufnahme ohne Neustart, Spielrevision oder Besuchsabschluss.
Worker, Bridge, HTTP und vorhandene Offline-UI bleiben getrennt. Keine Abhängigkeiten
und keine Erkennungsparameter geändert.

- Prüfung in einer Kopie der bestehenden DetectionMachine gegen die aktive Referenz
  einschließlich bekannter Dartprojektionen. Zusätzlich Leerprüfung gegen das Original
  der Kalibrierung: Ein schon beim Workerstart steckender Dart darf nicht durch eine
  Neuaufnahme zur vermeintlichen Leerreferenz werden.
- Neue zeitliche Leerbestätigung, mindestens drei frische Bildsätze aller drei Kameras;
  Kameraidentität, Generation, Einzelzeitstempel, Bildlücken und Ruhe werden geprüft.
  Ein bereits unterwegs befindlicher Bildsatz zählt nicht. Schweigende Quellen haben
  eine Frist; die Bridge entwertet bei Timeout die Bindung.
- Neue Capture-Verzeichnisse mit sechs verlustfrei zurückgelesenen Original-PNGs
  (bisherige/neue Referenz), Hashes, Zeitstempeln, Messwerten und Kontext. Publikation
  vor der kurzen atomaren Referenzübernahme unter Workersperre. Originalkalibrierung
  bleibt unverändert; Archivfehler und Rebinding verhindern die Übernahme.
- Installation ersetzt ausschließlich Leerreferenz, Prüfschranken und deren Cache.
  Vergleichsbasis, bekannte Darts und Visit bleiben erhalten. Keine Spielkommandos
  aus Antworten; während der Prüfung blockiert die Bridge auch bereits unterwegs
  befindliche Spielmeldungen atomar unter der Sitzungssperre.
- Automatisches LEER bleibt nach einer begonnenen Prüfung bis zum nächsten bewussten
  Besuchswechsel gesperrt. Dialog und Rückmeldungen erklären die notwendige manuelle
  Bestätigung. Kein verstecktes Bestätigen oder Entfernen vorhandener Treffer.

Bewusste Entscheidung: konservative Ablehnung statt eines erzwungenen Überschreibens.
Größere Licht-/Lageänderungen können deshalb auch auf einem leeren Board scheitern.
Ohne `--test-data-dir` wird abgelehnt, damit kein Backup verloren geht. Neue Referenzen
gelten für den laufenden Worker; ein Neustart lädt die unveränderte Kalibrierung.
Die vorhandene pixelbasierte Leerlogik liefert keinen universellen Nachweis gegen
jede denkbare optisch unsichtbare Dartprojektion. Reale Prüfung bleibt offen.

## TDD und Tests (SIMULIERT)

Vor Implementierung tatsächlich rot:

- Worker: Timeout beim Warten auf das bislang fehlende Antwort-Ereignis.
- Bridge: `AttributeError` für die fehlende Methode `reference_recapture`.
- UI: zwei Node-Tests rot wegen fehlendem Knopf/Dialog und Statusanzeige.
- Zusätzliche Race-Regression zuerst zweimal rot (Boardmeldung schloss den Visit,
  Dartmeldung änderte den Score), danach unter gemeinsamer Sitzungssperre grün.

Neue Fälle: erfolgreicher Austausch/Backup, mehrere neue Frames, belegtes Board,
Startbild mit Dart, entfernte Darts ohne Besuchsbestätigung, fehlende/eingefrorene/
alte Kameradaten, fehlende Metadaten, Generation, Bindungswechsel auch während
Archivierung, Kameraverlust während Archivierung, Timeout, Archivfehler,
Duplikate, Workerbestätigung, fehlendes Archiv, HTTP-Schema/Origin/Revision,
Dialogabbruch, Fortschritt, sichtbare Fehler und veralteter Dialog.

Ausgeführte grüne Prüfungen:

- Vision erweitert: **258 bestanden**, darin Machine/Leer **152** sowie Worker,
  Quellen und Capture-/Stopp-Regressionen. Nach weiteren Absicherungen Worker/Capture
  nochmals **98 bestanden**, abschließende Neuaufnahmefälle **20 bestanden**.
- Bridge/Server/Integration/Diagnose nach Race-/Timeout-Absicherung: **81 bestanden**.
- App-UI `node --test app/tests/ui/*.test.mjs`: **44 bestanden**.
- Vision-Web `node --test vision/tests/web/`: **85 bestanden**.
- Vollständige App-Suite abschließend einschließlich Race-/Timeout-Absicherung:
  **1117 bestanden, 4 übersprungen**, 160,40 s; eine bestehende Starlette-Warnung.

Umgebung: primäre `vision/.venv/Scripts/python.exe` bzw. `app/.venv/Scripts/python.exe`
unter `C:/Users/Darts/Projects/CustomDartSoftware`, `PYTHONPATH` jeweils auf die Quellen
dieses Worktrees. Alle pytest-Tempverzeichnisse außerhalb des Repos, keine Holdout-Daten.
Der erste volle App-Lauf in der Sandbox hatte Edge-/CDP-Abbrüche und zwei Fehler,
weil das unveränderte Backupskript eine venv im Worktree erwartet. Die erfolgreiche
Wiederholung lief außerhalb der Sandbox mit temporärer Junction `app/.venv` auf die
primäre App-venv (danach entfernt). Vier Windows-Symlinkfälle wurden wegen fehlender
Systemberechtigung übersprungen. Keine Änderungen an den betroffenen Tests/Skripten.

Quellcodesicherung vor Änderungen außerhalb des Worktrees:
`%TEMP%/pk16b-before-20261111-175335.zip`, SHA-256
`B36568BC131C183042B5743A2BF54632BEAB8179099894F9CB71B62A98B6C727`.
Keine Kameras gestartet, keine Hardwareabnahme, kein Push/Merge.
