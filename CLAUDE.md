# Arbeitsregeln für Claude Code – CustomDartSoftware

Gültig ab 22.11.2026 (E-66). Frühere Fassung mit allen historischen Regeln: `docs/archiv/CLAUDE-bis-2026-11-22.md`.
Neuere ausdrückliche Nutzeranweisungen haben Vorrang.

## Einstieg
- Arbeitsplan: `docs/PLAN.md` (einzig gültiger Plan). Pakete: `docs/TASKS.md`. Laufende Arbeit: `docs/HANDOFF.md`.
  Stand: `docs/STATUS.md`. Entscheidungen: `docs/DECISIONS.md`. Entfernte Bestandteile: `docs/BEREINIGUNG.md`.
- Anforderungen: `docs/01-pflichtenheft.md`, Anforderungen v0.2 unter `.local/quellen_2026-11-03/` (Neuaufbau aus dem ZIP
  im Projektstamm), Initialauftrag `docs/quellen/Initialauftrag_2026-11-05.md`.
- Architektur Ist-Stand: `docs/02-architektur.md`; Schnittstellen `docs/schnittstellen/`.
- Oberfläche: Gestaltungsregeln `docs/DESIGN.md` (verbindlich für jede UI-Arbeit, E-137).

## Produkt
Lokale, offline lauffähige Steel-Darts-Software: drei OV9732-Kameras, Treffererkennung lokal auf der CPU (klassisch/
geometrisch; kompaktes ML zulässig nach ADR-0001), X01 mit Korrektur, Persistenz, Wiederherstellung, TV- und Mobil-UI.
- `vision/` (Python 3.13, OpenCV): Kameras, Kalibrierung, Erkennung, Live-Worker (JSON Lines über stdin/stdout, E-16).
- `app/` (Python, FastAPI, Vanilla-JS ohne Build, SQLite): Spielregeln, Ereignisspeicher, Server, Bridge, UI.
- Zielsystem und Entwicklungsrechner: Dell OptiPlex 3090 (`Dart-PC`), i3-10100, 16 GB, ohne dedizierte GPU, Windows 11.

## Leitplanken
- Offline zur Laufzeit; keine Cloud-KI, kein Konto, keine Telemetrie; keine großen generativen/VLM-Modelle.
- Keine ungefragten größeren Abhängigkeiten, GPL-/Lizenzbindungen oder riskanten Updates. Fremdcode/Modellgewichte nicht
  ins Repo; Fremdsoftware nur getrennt in `.local/oss_sandbox/` (ADR-0002, ADR-0005).
- Keine erfundenen Treffer: im Zweifel klarer Fehler-/Sperrzustand mit schneller Korrektur. Kein falsches `SICHER`.
- Erkennung und Spielregeln strikt getrennt; Vision per Replay ersetzbar.
- Jede akzeptierte Wurfentscheidung, Korrektur und Zustandsänderung persistieren; Wiederherstellung nach Absturz.
- Keine Secrets, Kamerabilder, Datenbanken, Kalibrierungen oder Maschinenkonfiguration in Git. Daten im Datenstamm
  `LOCALDARTS_DATA_DIR` (Standard `%USERPROFILE%\LocalDartsData`); produktive Kalibrierung unter `…\calibration\` (E-67).
- Rohaufnahmen, bestätigte Ground Truth und benötigte Kalibrierungen nie ändern oder löschen; Holdout nie zur Abstimmung.
- Echte Kamera-/Hardwaretests nur nach ausdrücklicher Bereitschaftsmeldung des Nutzers.
- Keine Messwerte ohne Messung und Datenreferenz; Status kennzeichnen: `NOT_RUN`, `SIMULIERT`, `REPLAY`,
  `AKTUELLE_HARDWARE`, `HISTORISCH_BERICHTET`. Stichproben nie als vollständige Prüfung darstellen.

## Arbeitsweise (E-66)
- Manager (Claude) plant, delegiert, prüft, integriert, dokumentiert und entscheidet technisch selbst; fragt nur bei
  Hardwareaktion, neuer Produktentscheidung ohne einfach änderbare Vorgabe, irreversibler Aktion oder fehlender Genehmigung.
- Codex für Implementierung und unabhängige Reviews (Review immer in anderer Session als die Implementierung; nur der
  Manager startet `codex review`). Codex-5h-Limit: abwarten, dieselbe Session fortsetzen. Wochenlimit (E-87): Stand
  sichern, Bericht an Nutzer; er entscheidet über Claude-Subagenten (dann E-77: Sonnet für überschaubare
  Implementierung/UI/Werkzeuge/Tests, Opus für Architektur, Zustandsmaschinen, sicherheitskritische Pakete; Review in
  frischer getrennter Session). Kostenfreie Codex-Resets nie selbst einlösen. Keine Modellbenchmarks.
- **Prüfaufwand nach Risiko:** kritisch (Erkennung, Kameraverwaltung, Spielzustand/Buchung, Datenintegrität) → Tests zuerst,
  unabhängiges Review; normal (UI, Werkzeuge, verhaltensneutrale Bereinigung mit Gleichheitsnachweis) → Tests + Manager-Diff;
  Doku → Manager. Tests nie abschwächen, um eine Freigabe zu erreichen. Nach zwei erfolglosen Nachbesserungen Ansatz
  grundsätzlich prüfen statt weiter zu flicken (E-45).
- Kleinste sinnvolle Änderung; Schnittstellen explizit; verhaltensneutrale Bereinigung per Replay-/Testvergleich belegen.
- E-100: nur eine Codex-Session gleichzeitig, höchstens zwei Codex-Reviews je Paket (danach Manager-Diff/Umfang reduzieren); ressourcenintensive Tests seriell (E-46: max. zwei Testdateien parallel bei
  ≥ 6 GB frei; Safety-Sweep, Edge-Browsertests und App-Suite allein).

## Git
- Lokal auf `feature/mvp-auto-x01` bzw. kurzlebigen Paketbranches/Worktrees (`.local/worktrees/`) committen.
- Kein Push, kein Merge nach `main`, keine erzwungenen Löschungen, keine History-Rewrites, Sicherungstags unverändert.
- Integrierte Branches/Worktrees nach Prüfung entfernen und in `docs/BEREINIGUNG.md` festhalten.

## Dokumentation
- Sofort dokumentieren: Entscheidungen mit Grund und verworfenen Alternativen in `DECISIONS.md`; Commits, Reviews,
  Blocker, Agenten (Session-ID, Auftrag, Protokoll) und nächste Schritte in `HANDOFF.md` (nur der Manager, kompakt halten).
- Überholtes ins Archiv (`docs/archiv/`), nicht neben aktuellen Plänen stehen lassen.
- Sessionwechsel: Nutzer gibt `/handoff` ein (E-36, `.claude/hooks/README.md`). Kontextsicherung bei Kompaktierung (E-35):
  danach eingefügte Hinweise lesen und mit `docs/HANDOFF.md` abgleichen. Context-Richtwerte: ab ~150K Handoff vorbereiten,
  ab ~200K Wechsel empfehlen.

## Lokale Dateien und Tokens
- Arbeits- und Diagnosedateien in `.local/` (nicht in Git); wiederverwendbare Werkzeuge versioniert (`vision/tools/`).
- `.local` nie pauschal löschen; externe Daten (`LocalDartsData`, `LocalDartsDiag`) nicht eigenständig löschen/verschieben.
- Große Dateien/Logs gezielt lesen; lange Ausgaben in `.local/` umleiten.

## Tests
- `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Repo>\.local`,
  `LOCALDARTS_LIVE501_DATA=%USERPROFILE%\LocalDartsData\live501`).
- `cd app; .venv\Scripts\python.exe -m pytest`; UI: `cd app; node --test tests/ui/*.test.mjs`.
- Browsertests: kein Edge/Chrome (E-144, Windows-Kontosperre); Firefox, eine Instanz je Testlauf (BT1).
- Umfang (E-146): regulär Kernlauf `-m "not browser"`; bei UI-Änderungen zusätzlich Browsertests; vor jedem Merge die volle Suite.
- **Volle Suite immer je Datei** (E-158, Speicherschutz): `powershell -File tools\Test-Suite.ps1 -Bereich vision|app|node|alle
  -Ausgabe .local\verify-<name>` – jede Testdatei eigener Prozess, seriell, wartet auf ≥ 6 GB frei, eigener TEMP (danach
  gelöscht), Summen aus JUnit in `summary.txt`. Nie die ganze Vision-Suite in einem pytest-Prozess.
- Live-Start: `tools\Start-Live501.ps1 -Live` (nur nach Bereitschaftsmeldung); bei Hardwaretests immer `-Live -Hardwaretest`
  (schützt die Aufnahmen, E-159).
