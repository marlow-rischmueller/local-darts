# Übergabe

Nur der Manager ändert diese Datei. Kompakt halten (≤ ~120 Zeilen); Abgeschlossenes ins Archiv.
Frühere Übergaben: `docs/archiv/HANDOFF-bis-2026-11-07.md`, `docs/archiv/HANDOFF-2026-11-07-bis-2026-11-22.md`.

## Aktueller Stand (2026-12-30 nachts) – Plan „Streuung: Vergleich/Auswahl/Seite“ freigegeben (E-166)
- Reihenfolge: Entwurf 4 an Nutzer → Brainstorming (`.local/ideen/runde.sh`, je Runde Terra+Luna, read-only, Kopie im Scratchpad)
  → Codex-Bau N6/N7/N8 → nach Abnahme N4 → volle Suite → `main` + Push. Nutzerwunsch: Codex-/Brainstorming-Erkenntnisse in
  `~/.claude/skills/agenten-praxis/codex.md` festhalten.
- 31.12.: Brainstorming fertig (`.local/ideen/ideenbericht.html`, wartet auf Auswahl des Nutzers). Codex-Bau N6/N7/N8 läuft:
  Worktree `.local/worktrees/streu` (`feature/streu`), Auftrag/Log/Bericht `.local/ext/streu-impl-1*` (`gpt-6.2-sol` high).
  Danach: Diff, ein unabhängiges Codex-Review, Merge, hw5n-/streu-Worktree entfernen (BEREINIGUNG).

## Aktueller Stand (2026-12-30 abends) – HW5 bestanden, Nachbesserungen HW5-N laufen
- HW5 18/18 OK (AKTUELLE_HARDWARE, STATUS). Plan freigegeben (E-165): N5 Analyse (nur messen) → N1–N3 per Codex (Worktree
  `.local/worktrees/hw5n`) → N4 Entwurf an Nutzer, erst nach Freigabe bauen → volle Suite → Fast-Forward `main` + Push
  (Nutzer: erst nach Nachbesserung). Server/Firefox regulär beendet.
- N5 fertig (`analysen/hw5-erkennung.md`). Korrektur zum Plan: die Feld-10-Fälle waren vom 14.12., nicht vom 30.12.
- N1–N3 integriert (Merge `feature/hw5n`; Node 681, Python 960 laut Codex `.local/ext/hw5n-impl-1-bericht.md`, Manager-Diff;
  SIMULIERT, TV-Wahrnehmbarkeit offen). N4-Entwurf `.local/hw5/entwurf/streuung-entwurf.html` wartet auf Freigabe;
  danach Bau, volle Suite, `main` + Push; Worktree `hw5n` dann entfernen.

## Stand 2026-12-30 – HW5 vorbereitet (Manager Sonnet 5.6)
- **HW5** = E1/E2 + „Streuung vermessen“ in einer Sitzung (~50 min): `docs/pakete/HW5-testsitzung.md`, Checkliste
  `.local/hw5/checkliste.html` (18 Punkte, Erzeuger `build.py`). Ersetzt beide Einzelblätter. Plan vom Nutzer freigegeben.
- Ohne Hardware geprüft: Sicherung `LocalDartsData\snapshots\live501-app-vor-hw5-2026-12-30` + `.sha256` (integrity ok, Original
  unverändert), Kalibrierung `2026-12-12_184346` 40/40 SHA256, Startplan mit `--keep-captures`, Port frei, 3 USB-Kameras erkannt.
  Gezielte Tests (SIMULIERT, `.local/verify-hw5/`): Streuung/Feedback/In-Out 183 grün inkl. Firefox, Node 679/0.
- **Nur auf „HW5 bereit“:** `tools\Start-Live501.ps1 -Live -Hardwaretest -OpenBrowser`, neuen Aufnahmeordner auf `AUFBEWAHREN` prüfen.

## Stand 2026-12-29
- E-164 Modus „Streuung vermessen“ (Vorschau, mit Profil und Zielkarte) abgeschlossen: Pakete 1–5, lokal auf `feature/mvp-auto-x01`
  (`a39ac1f`). Nicht in `main`, kein Push. Details unten: „Session 28.12.2026“.
- Tests (SIMULIERT/REPLAY): Vision 4990/0, Node 679/0, App 173 Dateien (3926); 8 lastbedingt rote Dateien bei freier CPU
  einzeln grün (92 Tests, `.local/verify-streuung-app2/calm-*.txt`). Review des Modus: FREIGABE.
- Worktrees: registriert nur `.local/worktrees/pk18a` (geparkt, +7 Commits). Ordnerreste `st2b`, `st4` mit gesperrtem
  `.pytest_cache` (nur per Admin löschbar, E-148).
- Hintergrundaufgaben: keine eigenen. Uncommittet: nur die zwei unversionierten Nutzerdateien im Projektstamm.
- Offene Nutzerpunkte: Boardtest `docs/pakete/streuung-boardtest.md` (NOT_RUN); Merge nach `main`/Push nur mit Freigabe –
  **der nächste Push macht den übernommenen Dartlabor-Code im öffentlichen Repo sichtbar**.
**Nächster Schritt:** Nutzer macht den Boardtest „Streuung vermessen“; Manager wartet auf Ergebnis (kein Hardwarestart ohne Bereitschaftsmeldung).

## Stand 22.11.2026 – Bereinigung und Fertigstellung (E-66), Manager Opus 5.5
- Branch `feature/mvp-auto-x01`; Plan `docs/PLAN.md`; Pakete `docs/TASKS.md`.
- Erledigt: E-66 (Nutzerfreigabe), E-67 (Kalibrierung nach `%USERPROFILE%\LocalDartsData\calibration\2026-11-06_abend`,
  SHA256-Liste daneben), E-68 (Architektur P1.1), Git-Bereinigung (`docs/BEREINIGUNG.md`: 30 Branches, 32 Worktrees),
  Doku neu (`CLAUDE.md`, `README.md`, `AGENTS.md`, `docs/02-architektur.md`, `STATUS`, `TASKS`, dieses HANDOFF).
- Worktrees: nur `.local/worktrees/pk18a` (geparkt, venv-Junctions auf Hauptverzeichnis – vor Entfernen mit `rmdir` lösen).
- Branches: `feature/mvp-auto-x01`, `feature/pk18a-live-sitzung` (geparkt), `feature/pk-05d` (negatives Experiment,
  nur erzwungen löschbar → bleibt), `main`.
- Weiter erledigt: Anforderungsabdeckung `docs/ANFORDERUNGEN-ABDECKUNG.md` (Sonnet-Subagent `a81e5bed22628bdd8`, nur
  lesend; Manager korrigierte veraltete Messangabe 14/90 → Live-Test 1), Phase-3-Pakete F3.1–F3.10 in `PLAN.md`,
  P1.1-Spezifikation `docs/pakete/P1.1-dauerbetrieb.md`, B2.2 Teil 1 (fünf Einmalwerkzeuge entfernt, `da5e787`).
- **I1 auf Hauptlinie bestätigt** (Worker-Reproduktion rot, `.local/p14/test_i1_restart_leer.py`, Kopie in
  `docs/pakete/`). E-69: Reihenfolge P1.4 → P1.2a → P1.1 → P1.2b → P1.3; Spezifikationen `docs/pakete/P1.*.md` fertig.
- B0.3 und B0.4 fertig (siehe STATUS): alles grün bis auf seltenen Fehlschlag D1 im Aufnahmewerkzeug.
- D1 behoben (`c51af92`): Recorder bucht je Kamera atomar, `close()` schließt angefangenen Frame genau einmal ab; 5 neue
  Tests (Abbruch an jeder Stelle), Aufnahme-Testdateien 240 grün, `test_live.py` 5× grün. Codex-Review ab 27.11. nachholen.
- **Laufend:**
- F3.3 integriert (`84bb004`, Sonnet-Subagent, Manager-Diff): `game/stats.py`, `/api/matches/{id}/stats(.csv)`, Bericht,
  UI (Ø in Spielerzeile, Block bei Spielende). Festlegungen: 100+/140+ kumulativ, Finish-Möglichkeit = Rest ≤ 170 und laut
  `checkout_hint` lösbar. Edge-Browsertests nach B2.4 allein laufen lassen. Worktree/Branch entfernt.
- F3.7a integriert (`db2a78b`, Sonnet + Manager-Fix UTF-8/ungepuffert): `tools\Install-Autostart.ps1`, `LocalDarts.Common.ps1`,
  `Start-Live501.ps1 -OpenBrowser/-LogDir/-PlanOnly`; 31 Werkzeugtests grün. Echtlauf (Server+Browser) und Einrichten auf dem
  Dell offen → nach Bereitschaftsmeldung. F3.7b (Update/Rollback, Installationsskript) offen.
- B2.4 Teil 1 integriert (`23d1826`, Sonnet `a217a1ea9dd3c75c1`, Manager-Zählvergleich). F3.8a integriert (`234158c`,
  Sonnet; Tastatur T/D/S+Zahl, B, M/0; Edge 7/7). Worktrees/Branches b24, f38a entfernt.
- Verifikation `234158c`: App-Suite 1825 bestanden/4 Skip/2 Browser-rot → Ursache F3.3 (CSV-Link immer sichtbar, Ø-Zeile
  Umbruch → Layoutsprung unter Boardklick), behoben `5568e98`; danach alle 13 Browserdateien allein 123/123,
  Node 400/400 (`.local/verify-234158c/`).
- B2.4b integriert (Sonnet `a65b41efb113970e7`): 7 `confirmation_browser_review*` → `test_confirmation_browser.py`
  (Edge 47 = 47, vorher 1 Timing-Flake einzeln grün), `test_calibration_review` → `test_calibration_validate`; Zählungen
  gleich (Manager). Keine Runden-Testdateien mehr. Worktree/Branch entfernt.
- B2.2 abgeschlossen (E-71: Replay-Werkzeuge bleiben getrennt). Spezifikationen für Codex: F3.9 Bots (kritisch, nach
  P1.1) `docs/pakete/F3.9-bots.md`, F3.4/B2.5 Sicherung `docs/pakete/F3.4-backup.md`.
- Spezifikationen F3.2 Profile (Teams: Regelblatt-Entwurf, Nutzerfrage gestellt 23.11.), F3.6 Kalibrierung (a/b). B2.1
  entfällt (E-72).
- F3.1a integriert (`321fbce` + Hinweistext-Fix `907ff55`; Sonnet, Manager-Diff): leeres Dartfeld wählen → Boardklick
  bucht `record_dart` mit Position. Browser seriell: manual_add 8, correction 56, keyboard 7, ui 6, turn_status 5; Node 405.
- F3.5a integriert (Merge + Manager-Fix `a247132`: Klartext `IDENTITAET_UNBESTAETIGT`): eigenes `<details>` „Kameras“,
  nur lesend; Node 413, Browser seriell grün. Worktree/Branch entfernt.
- Verifikation `a247132` App: 1835 bestanden/4 Skip/2 rot in `test_ui_flows.py` – Ursache F3.1a (erstes leeres Feld jetzt
  wählbar; Tests nutzten „nicht deaktiviert“ als Ersatz für „gebucht“). Korrigiert `6cc5c0f`: direkte Zählung gebuchter
  Felder (strenger; dritte Stelle wäre sonst sofort wahr). `test_ui_flows.py` 15/15. Lehre: bei UI-Paketen immer alle
  Browserdateien laufen lassen.
- Vision `a247132` allein mit Echtdaten: 4677 bestanden, 3 Skip, 4 xfail (B0.3: 4671 + 1 rot D1; Differenz = D1 behoben
  + 5 neue D1-Tests). Damit Stand `6cc5c0f` vollständig grün (App 1837 inkl. Korrektur, Node 413, Vision 4677).
- F3.1b spezifiziert (kritisch, Codex): `docs/pakete/F3.1b-testmodus-bouncer.md`.
- B2.3 entfällt (Live-Worker lädt `dataset`/`evaluation` nicht).
- Spezifikationen F3.7b (Installation/Update/Rollback) und F3.5 (Kamera-Diagnose a/b) fertig. Codex-Aufträge vorbereitet:
  `.local/prompts/p14-impl-1.md`, `p12a-impl-1.md`, `p11-impl-1.md`, `d1-review-1.md`.
- 23.11. Nutzer: Bericht (Claude Docs), E-73 (Teams nach Vorschlag, Leerbild-Bestätigung mit drei Kamerabildern =
  P1.2c, Objektveto Pflicht, MVP nur Zwischenziel – F3.10 Pflicht bis Fertigstellung). Weiter autonom ohne Rückfragen.
- B2.4 Rest erledigt (`replay`-Marker an 2 Echtdatentests, Vision 4684 = 4684, 123 replay).
- **Laufend:** F3.3b Dauer/Heatmap – Sonnet-Subagent, Worktree `.local/worktrees/f33b` (Branch `feature/f33b-dauer-heatmap`).
- F3.10, F3.8b, F3.7c spezifiziert. F3.7c integriert (`2f06eca`, Sonnet, Manager-Diff + Echtdatenlauf ins Scratchpad:
  140 Einträge, 477 KB, nur Text). Speicherbereinigung 30,41 → 18,62 GB (BEREINIGUNG; Rest-Kandidaten pk16j 10,8 GB
  erst nach geprüfter Z:-Sicherung).
- F3.3b integriert (Merge + Manager-Fix `1fe8570`, E-74): `match_timing`, Heatmap, UI. Agent meldete 1 Flake
  `test_mobile_width_has_no_horizontal_overflow` (einzeln/Wiederholung grün). Danach alle Browserdateien seriell grün
  (133 + ui_flows 16, `.local/verify-1fe8570/browser.txt`).
- F3.8b integriert (Sonnet, Manager-Diff; E-75): Regelhilfe X01 (27 Kombinationen), Anzeigeoptionen, kompakte Karten,
  Viewport-Matrix 390x844…4K. Node 427, static/security 114, Browser seriell grün (Agent alle 11 Dateien; Manager
  viewport 19, help 7, turn_status 5, correction 56). Offen: kleine Kopfzeilenknöpfe (Touch, Phase 4), Konfiguration
  nur je Gerät gemerkt – besser `config` in MatchView (kleine Backend-Erweiterung, später).

## Session 23.11.2026 (Manager Opus 5.5, Nutzerauftrag „Fertigstellung fortsetzen“)
- Codex-Probe 23.11.: Limit weiter bis 27.11. 12:21 (Session `01a20951…`, nur „OK“-Probe).
- Z: wieder verbunden (Nutzerregel: **nur lesen/neu anlegen, nie ändern/löschen/umbenennen**). Projektsicherung
  `Z:\LocalDartsBackups\CustomDartSoftware\Projekt-Sicherungen\CustomDartSoftware_2026-11-22_181709` vollständig laut
  Kopier-/Prüfbericht (260 675 Dateien, 0 Abweichungen; 22 Fehler nur pytest-Caches). Hashvergleich `.local/pk16j`
  läuft (`.local/z-verify-2026-11-23/`). C: 75 GB frei → Löschen pk16j nicht dringend.
- Regelblatt X01 `docs/regeln/x01.md` (`d287f48`, Beispiele mit echtem Wertungscode nachgerechnet).
- F3.3c integriert (`70fdaa2`, Sonnet, Manager-Diff): First 12/15, Single-Dart-Ø, Doppelversuche je Zielfeld,
  Trefferhäufigkeit; CSV-Spalten am Ende; STATS_VERSION 3.
- F3.8c integriert (`d340e7c`): `GET /api/matches/{id}/config`, Regelhilfe auf allen Geräten richtig, Gerätespeicherung
  entfallen (E-75 ergänzt). Worktrees/Branches f33c, f38c entfernt.
- Verifikation `d340e7c` (`.local/verify-d340e7c/`): Node 431/431; App 1915 bestanden/4 Skip/1 rot = Flake Layoutmessung
  Regelhilfe (1 von 4 Läufen, Statuszeile setzt sich) → `2b500da` misst erst nach stabilem Layout, danach 5×8 grün.
- Z:-Hashprüfung `.local/pk16j`: 12 640 Dateien/14,4 GB identisch; Löschung bleibt zurückgestellt (C: 75 GB frei).
- Cricket-Regelblatt-Vorschlag `docs/regeln/cricket.md` (`66a7bc1`, Nutzerfreigabe vor Produktivfreigabe offen).
- Befund (nicht gemessen): `Store.list_matches` lädt bei jedem Aufruf jedes Match vollständig (Replay) → Startseite
  wird mit vielen Matches langsam. Als TASKS `S1` aufgenommen; erst messen (synthetisch, z. B. 500 Matches).
- Keine laufenden Agenten/Hintergrundbefehle; einziger Worktree `pk18a` (geparkt).
- **Als Nächstes:** ab 27.11. 12:21 Codex (P1.4 → P1.2a → P1.1, D1-Review; Aufträge `.local/prompts/p14-impl-1.md` usw.).
  Bis dahin nur risikoarme Arbeit (z. B. S1 messen, weitere Regelblätter F3.10b als Vorschlag).
- **Blocker:** Codex bis 27.11.2026 12:21. Hardware nur nach Bereitschaftsmeldung.

## Session 23.11.2026 abends (neue Manager-Session nach /handoff, Opus 5.5)
- S1 gemessen (SIMULIERT, `.local/s1/`): Replay quadratisch (`GameState._rescore` je Event über alle Visits);
  500 Matches à 155 Events → `list_matches` 52,8 s, à 23 Events 1,6 s; echte DB-Kopie (14 Matches) 159 ms. Betrifft auch
  `load_match`, `resume` (doppelt), Backup-Prüfung. Spezifikation `docs/pakete/S1-replay-linear.md`, E-76, Codex-Auftrag
  `.local/prompts/s1-impl-1.md` (kritisch, nach P1.1).
- Regelblatt-Vorschlag Training `docs/regeln/training.md` (F3.10b: 8 Modi, 4 offene Punkte für Nutzerfreigabe; Liste
  unlösbarer Reste mit `checkout_hint` geprüft).
- **Neuer Nutzerauftrag 23.11. abends → E-77** (`docs/quellen/Nutzerauftrag_2026-11-23_Fertigstellung.md`): eigenständig
  fertigstellen; während Codex-Limit **Claude-Subagenten** (Sonnet normal, Opus komplex/sicherheitskritisch), Reviews in
  frischer getrennter Session, ab Codex-Verfügbarkeit Codex (Sol) bevorzugt. Kein erneutes GO je Abschnitt nötig;
  Meilensteinberichte an den Nutzer ohne Arbeitsstopp. Grenzen siehe unten.
- Stand gesichert: Arbeitsbaum sauber (nur untracked Nutzerdateien), keine laufenden Agenten/Hintergrundbefehle.

## Nächste Schritte (neue Manager-Session, E-77)
1. **Vergleichspunkt:** Vision-Suite (mit Echtdaten), App-Suite, Node-Suite auf HEAD allein/seriell (E-46), Ergebnisse
   nach `.local/verify-<HEAD>/`; Skip/xfail/bekannte Fehler auflisten (Basis: B0.3, Verifikation `d340e7c`; App nach
   `2b500da` nicht erneut gelaufen). In STATUS als Vergleichspunkt festhalten.
2. **D1-Review** (Recorder `c51af92`) per frischem Opus-Subagent (Auftrag `.local/prompts/d1-review-1.md` sinngemäß).
3. **Phase 1** nacheinander, je Paket: Opus-Implementierer im Worktree `.local/worktrees/<paket>` (Tests zuerst,
   Spezifikation `docs/pakete/P1.*.md`, Aufträge `.local/prompts/p14-impl-1.md`, `p12a-impl-1.md`, `p11-impl-1.md` –
   von Codex- auf Subagent-Form umstellen), dann frischer Opus-Reviewer, Manager integriert:
   P1.4 → P1.2a → P1.1 → P1.2b/P1.2c → P1.3. PK-18a (`.local/worktrees/pk18a`, geparkt) nur als Quelle für Erkenntnisse
   und Regressionstests, Architektur nicht übernehmen. Danach Hardwaretest vorbereiten (Durchführung nur nach Bereitschaft).
4. **Produktgrundlagen:** F3.2 Profile/Gäste/Teams, F3.4 Backup/Aufbewahrung (+B2.5), F3.5b/F3.6 Diagnose/Kalibrierung
   (nach P1.1/P1.2a), F3.7b Installation/Update/Rollback (nach F3.4), F3.1b Testmodus; S1 Replay linear (E-76).
5. **Spielmodi/Funktionen:** F3.10 (Cricket, Training – Regelblätter als Vorschlag, Nutzerfreigabe offen), F3.9 Bots, Rest.
6. Systemabnahme (Phase 4) nach Bereitschaftsmeldung.

## Session 23.11.2026 spät (Manager Opus 5.5, E-77-Auftrag erneut übergeben)
- Bestandsaufnahme: HEAD `bfebe23`, seit `2b500da` nur Doku; Branches mvp/pk-05d/pk18a/main; Worktree `pk18a` geparkt.
- **Laufend:** Vergleichspunkt Vision→App→Node seriell (`.local/verify-bfebe23/`, Skript `run.sh`).
- **Laufend:** P1.4 Opus-Implementierer, Worktree `.local/worktrees/p14` (Branch `feature/p14-neustart-leer`), nur
  Einzeltestdateien; D1-Review Opus (nur Code, Tests danach durch Manager).
- **D1-Review (Opus, nur Code): Freigabe ja**, 0 blockierend/0 wichtig; gering G1 (Abbruch in `close()` nicht
  nachholbar, vorbestehend), G2 (I/O-Fehler beim Nachholen, vorbestehend), G3 (halbe letzte Zeile), G4 (veralteter
  `_pending`, unschädlich); Testlücken (missing-Frame, writerow/flush, .tmp, digest aus). Nicht nachgebessert (kein Risiko-
  zuwachs). Offen: `test_recorder.py`/`test_live.py` je Datei durch Manager nach Basislauf, `test_live`-Fall wiederholt.
- P1.4 implementiert (`0da65e9` auf `feature/p14-neustart-leer`, Opus): Schutz in `_sync_binding` beim ersten Binden,
  6 neue Tests (4 rot gegen Basis), 1 Bestandstest um „Weiter“ ergänzt (erwartete I1). **Laufend:** Opus-Review.
  P1.1-Spezifikation um `rearm`-Schutz ergänzt.
- P1.4-Review 1 (Opus): **nein** – W1 Schutz geht über RemoveDart→RestoreDart verloren, wiederholtes LEER schließt
  (reproduziert; Lücke auch im bestehenden Recapture-Schutz); W2 Zustand nicht sichtbar. G1: Bestandstest-Anpassung ist
  keine Abschwächung. Nachbesserung 1 an Implementierer (Schutz bis Durchgangswechsel, Prüfung beim Gebrauch; Hinweis im
  Status). Danach frisches Review.
- P1.4-Review 2 (Opus): **nein** – B1 Fehlbuchung (Schutz verwirft nur LEER, Board schärft → Folgespieler in altem
  Durchgang; Regression auch beim Recapture-Schutz), W3 Recapture-Schutz unsichtbar, W4 Bestandstestname. E-45 →
  Ansatz geändert: **E-78** geschützter Durchgang = nur manuell. Neuer Opus-Implementierer (frisch, high).
- P1.4 nach E-78 implementiert (`b2119aa` Tests, `24241a5` Umsetzung; Opus high): eine Prüfung in `_valid_binding`,
  `visit_guard` aus Schutz abgeleitet; 5 Bestandstests strenger umgestellt (im Bericht begründet). **Laufend:** Review 3.
- P1.4-Review 3 (Opus): **Freigabe ja** (G1 Anzeige ohne Worker → P1.1; G2 Knopfname → `c4d6a64`; Restrisiko → P1.2a,
  E-78-Nachtrag). Merge nach `feature/mvp-auto-x01` erst nach Ende des Basislaufs (läuft im Hauptverzeichnis).
- **Laufend:** P1.2a Opus-Implementierer, Worktree `.local/worktrees/p12a` (Branch `feature/p12a-leerreferenz` auf
  P1.4-Branch `c4d6a64`; nach P1.4-Merge zusammenführen).
- Basislauf `bfebe23`: **Vision 4677 bestanden/3 Skip/4 xfail** (55 min, = Verifikation a247132); App läuft (1 F bei 11 %).
- P1.2a implementiert (`f4fa27d` Tests, `335da53` Umsetzung, `1097cab` Bestandstests; Opus): unbestätigte Referenz nach
  `_arm`, `REFERENCE_SETTLE_S=8`, Recapture auch bei `_untrusted` wenn unbestätigt; Testhelfer `confirmed=True` für
  ~650 Betriebstests. Offene Frage: ohne Capture-Archiv keine Bestätigung (Startweg prüfen). **Laufend:** Opus-Review.
- Basislauf fertig (STATUS „Vergleichspunkt“): Vision 4677/3/4xf, App 1915/4 Skip/1 Flake (Kamerastatus-Layout), Node 433.
- **P1.4 integriert `e47b794`**; nach Merge grün: restart_guard 13, live_bridge 70, reference_recapture 73, server_api 111.
  D1 Tests: recorder 26, test_live-Fehlfall 5/5. Worktree p14 bleibt bis P1.2a-Merge (p12a basiert darauf).
- **Laufend:** Sonnet Flake-Fix Kamerastatus-Layout (Worktree `.local/worktrees/flake-cam`); P1.2a-Review (Opus).
- P1.2a-Review 1 (Opus): Sicherheitskern ok, **nein** wegen W1 (Einregelzeit ab `source.start()` statt erstem Bildsatz)
  und W2 (2 Bestandstests in `test_live_worker.py` prüfen nach Fixture-LEER nichts mehr). G2 → P1.2b: Leerbild mit
  steckenden Darts bestätigt → nach „Weiter“ schärft LEER gegen Referenz mit Darts; erst Objektveto hilft. Startweg ok
  (`Start-Live501.ps1 -Live`/Autostart setzen `--test-data-dir`). Nachbesserung 1 an Implementierer.
- Flake Kamerastatus-Layout behoben (Sonnet, Testrace: Server-`live`-Frame beim Verbinden überschrieb simulierte
  Meldung; Produkt unverändert), gemergt, Manager 5/5 grün; Worktree/Branch entfernt.
- **Laufend:** P1.2b Objektveto Opus (Worktree `.local/worktrees/p12b`, Branch `feature/p12b-objektveto`): erst reine
  Funktion `detection/object_veto.py` + Messwerkzeug `vision/tools/veto_measure.py` + Bericht `.local/p12b-veto/`;
  Anbindung an Recapture nach P1.2a-Merge. P1.2a-Nachbesserung 1 läuft.
- **P1.2a integriert `4f0d67f`** (Nachbesserung `3c2af12`, Manager-Diff nach Reviewer-Empfehlung), E-79; gezielte Tests
  grün (`.local/verify-4f0d67f/targeted.txt`). Worktrees p14/p12a entfernt. Offen: volle Vision-/App-Suite + Safety-Sweep
  seriell, sobald P1.2b-Messung fertig.
- **Laufend:** P1.1 Opus high, Worktree `.local/worktrees/p11` (Branch `feature/p11-dauerbetrieb`, Basis `c47e82a`).
  Manager-Festlegungen: `rearm` behält bestätigte Referenz nur ohne Generationswechsel/Ausfall (sonst unbestätigt),
  E-78-Schutz via `sent_visit=None`, P1.4-G1 (Hinweis ohne Worker), Standby „kein Spiel“ kein Fehlerbild.
- **26.11. Wiederaufnahme nach Wochenlimit:** P1.1-Agent nicht fortsetzbar und ohne gespeicherten Stand (Worktree p11
  unverändert) → frischer Opus-Implementierer gestartet, auf Nutzerhinweis wieder gestoppt (Neustart = neues Paket,
  Auftrag 26.11.: nur Begonnenes abschließen). P1.1 offen, Auftrag `.local/prompts/p11-impl-1.md` + Festlegungen.
  P1.2b Schritt 1: Messlauf war fertig (672/672), Bericht vom Manager `.local/p12b-veto/BERICHT.md`; Review Opus
  **Freigabe ja** (Auflage W1 Herleitungstext → `072eb24`, 13/13 grün); E-80. Merge nach Gesamtsuite.
  Gesamtsuite auf `42a7d6b` läuft (`.local/verify-42a7d6b/`).
- **26.11. Gesamtsuite `42a7d6b` abgebrochen** (Claude Code beendete den Hintergrundlauf wegen Speichermangel, nicht
  wegen eines Testfehlers): Vision bis 64 % ohne Fehlschlag, App/Node/Safety-Sweep NOT_RUN (`.local/verify-42a7d6b/`).
  Nicht eigenständig neu gestartet. **P1.2b-Merge zurückgestellt** bis zu einem grünen Gesamtlauf: Branch
  `feature/p12b-objektveto` `072eb24` (nur 3 neue Dateien, Review Freigabe ja), Worktree `.local/worktrees/p12b` bleibt.
- **Nächste Schritte (nach Nutzeranweisung):** Gesamtsuite seriell bei ausreichend freiem Speicher → P1.2b mergen →
  P1.1 neu umsetzen (Opus, Auftrag `.local/prompts/p11-impl-1.md`) → P1.2b Schritt 2 (Live-Anbindung, Pflichten E-80).

## Session 27.11.2026 (Manager Opus 5.5, Nutzerauftrag: Codex wieder primär, Speicherschutz, /goal Fertigstellung)
- Bestandsaufnahme: HEAD `dfbd0c8` bestätigt; Worktrees p11 (unverändert `c47e82a`), p12b (`072eb24`, 3 neue Dateien),
  pk18a (geparkt). Keine laufenden Agenten.
- **Korrektur:** Vision-Lauf `42a7d6b` war vollständig (4687 bestanden/3 Skip/4 xfail/**4 rot**, alle
  `test_pk16j_replay.py`: `git rev-parse` Exit `0xC0000142` = Prozessstart bei Speichermangel). Einzeln 56/56 grün
  (`.local/verify-dfbd0c8/pk16j-einzeln.txt`). Abgebrochen war die App-Suite (~18 %).
- Codex CLI 0.172.0; Modellcache: `gpt-6.2-sol`, `gpt-6.2-astra` (low…ultra). Konfiguration unverändert (6.1-sol);
  Modell je Aufruf `-m gpt-6.2-sol -c model_reasoning_effort=...`. Limit bis 12:21.
- Gesamtprüfung dateiweise (`.local/verify-dfbd0c8/`, STATUS „Vergleichspunkt 27.11.“): Vision 4704/3/4xf/0 rot,
  App 1932/4 Skip/1 Flake (Tastatur-Browsertest, 5/5 grün), Node 437. **P1.2b Schritt 1 integriert `bb6cbfb`**;
  Worktree/Branch p12b entfernt. Worktree p11 auf `bb6cbfb` vorgespult.
- D1-Review: durch Opus (23.11.) mit Freigabe erledigt; kein weiteres Codex-Review nötig.
- **Als Nächstes:** P1.1 per Codex `gpt-6.2-sol` high ab 12:21 (Auftrag `.local/prompts/p11-impl-2.md`, Manager-
  Festlegungen bestätigte Referenz/E-78/G1; Codex committet nicht, Manager committet). Danach frisches Codex-Review.
- Spezifikation P1.2b Schritt 2 `docs/pakete/P1.2b2-veto-live.md` (`f6244ac`, nach P1.1).
- **Laufend (12:22):** Codex P1.1, `gpt-6.2-sol` high, Session `01a21cbe-0340-7850-8bd2-cee0e3ffa503`, Worktree p11,
  Protokoll `.local/reviews/p11-impl-2.log`, Bericht `p11-impl-2.md`. Fortsetzen:
  `codex exec resume <id> -c sandbox_mode="workspace-write" - < Auftrag`. Während Codex keine schweren Tests.
- **12:3x Codex-Lauf von Claude Code beendet (Speicherschutz, Sitzung im Leerlauf; kein Test lief zuletzt).** Danach
  10,3 GB frei, keine Restprozesse. Teilstand gesichert `88178c1` auf `feature/p11-dauerbetrieb` (ungeprüft, WIP:
  bridge/app/live.py/UI/Doku + neue Tests `test_live_rearm.py`, `test_live_dauerbetrieb.py`). Laut Vorgabe nicht
  eigenständig neu gestartet → Nutzer fragen; Fortsetzung per `resume` mit Session-ID oben.
- Nutzer: fortsetzen. Codex-Resume lieferte P1.1 (`c483663`; Bericht `.local/reviews/p11-impl-2.md`): Abnahmetests rot
  gegen `bb6cbfb` (Vision 14/15, App 8/8), danach grün; Einzeldateien grün. Claude-Code-Sitzung zwischendurch neu
  gestartet (Codex lief bis Berichtsende). Manager-Entscheidung: 3 Bestandstests, die den Prozessneustart forderten,
  auf Dauerbetrieb umgestellt statt entfernt (`51b1a08`, Bericht `p11-impl-3.md`, alle fachlichen Prüfungen erhalten).
- P1.1-Review 1 (Codex Sol high, frische Session): **vom OpenAI-Inhaltsfilter abgebrochen** („cybersecurity risk“,
  Fehlalarm), aber zuvor Befund reproduziert (Log `.local/reviews/p11-review-1.log`): erhaltene bestätigte Referenz →
  schwacher bekannter Dart nach `rearm` = LEER. **E-81:** `rearm` immer unbestätigt. Nachbesserung 1 läuft (Codex-Resume
  Impl.-Session, Auftrag `p11-impl-4.md`). Danach Review 2 frisch mit neutralerem Auftrag `p11-review-2.md`.
- Nachbesserung 1 `d2ddef5` (Erhalt-Code entfernt, Abnahmetest rot→grün). Review 2 (Codex, frisch): wieder Filterabbruch,
  zuvor Befund verspätete Bestätigung A→B→A (E-82). **Laufend:** Nachbesserung 2 (Codex-Resume, `p11-impl-5.md`).
  Danach Review 3 durch frischen Opus-Subagenten (E-82), dann Browser-Testdateien seriell durch Manager.
- Nachbesserung 2 `c3c960f` (`reference_context_id`, 409 bei veralteter Ansicht; Abnahmetest rot→grün). Manager im
  Worktree: alle 11 Browserdateien grün bis auf Flake `test_correction_browser.py::test_tap_beyond_old_hit_radius_…`
  (Spielstart-Marker, einzeln 5/5 grün), Node 440/440 (`.local/verify-p11/`). Bekannte Browser-Flakes: Tastatur D5,
  Korrektur-Marker → späteres Stabilisierungspaket.
- Review 3 (Opus-Subagent, frisch, `.local/reviews/p11-review-3.md`): kein B im Produkt; nein nur wegen W1 (E-81-Test
  Timing-Wettlauf, ganze Datei 0/4). Manager-Testfix `92d9fd1` (auf übernommene Marke warten, Muster der Datei) →
  ganze Datei 5/5 grün. G1–G3 als Nachträge in P1.2b2/P1.2c-Spezifikation. **P1.1 integriert `9e177fe`.**
- Gesamtprüfung `9e177fe` dateiweise (`.local/verify-9e177fe/`, 15:41–16:52): **Vision 4719/3 Skip/4 xfail, App
  1942/4 Skip, Node 440, 0 rot.** Worktree/Branch p11 entfernt.
- **Laufend:** P1.2b Schritt 2, Codex `gpt-6.2-sol` high, frische Session, Worktree `.local/worktrees/p12b2` (Branch
  `feature/p12b2-veto-live`), Auftrag `.local/prompts/p12b2-impl-1.md`, Log `.local/reviews/p12b2-impl-1.log`,
  Session `01a21db5-234c-78f3-a7c2-315ae981289c`. **Gegen ~17:05 vom Claude-Code-Speicherschutz beendet** (Leerlauf;
  danach 9,6 GB frei). Teilstand ungeprüft als WIP `49ea410` gesichert (10 Dateien, u. a. `test_live_object_veto.py`,
  `live.py`, `bridge.py`). Nutzer: fortsetzen; künftig nach Speicherschutz-Abbruch selbst fortsetzen, bei erneutem
  Abbruch an gleicher Stelle erst Ursache lösen (Memory `speicherschutz-abbruch-autonom`).
- Resume fertig → `49eb85d` (Bericht `.local/reviews/p12b2-impl-1.md`): Hilfsthread + `Future`, fail-closed; Prüfung
  ~5,2 s (SIMULIERT); Vision 308, App 192 grün laut Bericht. Manager: V5[bind] 1× rot (Test-Wettlauf, zweite legitime
  Aufnahme endete nach Freigabe) → Testfix `54dd14b` (strenger: zweite Aufnahme muss „Vorherige Objektprüfung läuft
  noch“ scheitern), Datei 5/5 + 2/2 mit Echtdaten (16) grün. Echtdatenfall nur mit `LOCALDARTS_LIVE501_DATA` gesammelt.
- **Ursache Speicherabbrüche (gemessen, `.local/verify-p12b2/peak*`, `.local/reviews/p12b2-mem.log`):** einzelne
  Testprozesse `test_reference_recapture.py` 5,9 GB und `test_p12a_confirmed_reference.py` 5,4 GB Spitze – **auf der
  Basis gleich** (6,0/5,3 GB), also vorbestehend. Übrige Live-Dateien ≤ 1,6 GB. Folge: diese zwei nie neben Codex/anderen
  Tests; Codex-Aufträge schließen sie aus (Manager fährt sie). Paket T1 (Speicherbedarf der Tests senken) in TASKS.
- Review 1 (Codex Sol high frisch, `.local/reviews/p12b2-review-1.md`): nein. B1 Wurf während ~5 s Prüfung bleibt
  unsichtbar (nur `confirmed_empty`, verkleinerte Bewegung); B2 dasselbe während Archivierung (vorbestehend);
  B3 hängender Prüfthread sperrt Aufnahmen (fail-closed); W1 Zeitbudget knapp, SIFT doppelt; G1 G3 zählt Startversuche.
  Manager: B1 Pflicht (Vollbildprüfung des letzten Bildsatzes vor Austausch), B2 erst per Test belegen, B3 nur Meldung,
  W1 messen.
- Nachbesserung 1 `20fad78` (Bericht `p12b2-impl-2.md`): Vollbild-Leerprüfung nach Veto und auf erstem frischen Satz
  nach Archiv (B1/B2 rot→grün; B2 war auf Basis reproduzierbar: dünner Dart nie gemeldet), B3 Meldung, Frist 12 s
  (gemessen SIMULIERT 7,1–7,5 s, REPLAY 4,2 s). `machine.py` nur additiv (`refresh_confirmed_empty`). Manager allein:
  reference_recapture 125, p12a 13 grün (Spitze 6,9/5,8 GB).
- Review 2 (Codex frisch, `p12b2-review-2.md`): nein – B: Satz wird vor `_lock` gestempelt, verspätete Verarbeitung
  → veralteter Satz autorisiert `LEER`; W: `processing_s` kann Lücke verdecken; W: Veto-Kennzahlen fehlen bei früher
  Ablehnung. **E-45 → Manager-Ursachenanalyse: E-83** (ein Schlusstor als Invariante statt Prüfkette; `processing_s`
  bleibt). E-83 zusätzlich uncommittet in Worktree-DECISIONS kopiert (Codex muss es lesen; beim Merge identisch).
- Nachbesserung 2 `16b5a53` (E-83-Schlusstor, Alter am Entscheidungspunkt; Kennzahlen bei früher Ablehnung; rot→grün).
  Worktree-Kopie von E-83 wieder verworfen. Manager allein: reference_recapture 125, p12a 13 grün.
- Review 3 (`p12b2-review-3.md`): nein – B: Alter am Tor über Lesezeit `at` statt Kamerazeit (meine E-83-(b)-Formulierung
  ungenau); W: Stop nicht atomar (unkritisch); W: OpenCV unter `_rebind_lock` kann `stop` blockieren. Design-Neubewertung:
  Entwurf trägt; Reviews jagten zunehmend Ereignisse *nach* dem autorisierenden Bild → **E-84** Garantieumfang +
  Präzisierung (b). Branch hat Hauptlinie gemergt (`c482476`, Docs).
- Nachbesserung 3 `d7ce02f` (Alter über `source_t`, Vollbildvergleich vor Lock; 2 Tests rot→grün; PK-08-Text Manager).
  Manager allein: reference_recapture 125, p12a 13 grün.
- Review 4 (Codex frisch, Session `01a21e1b-…`): nein, ein B (55-px-Objekt im autorisierenden Satz unter Vollbildgrenze
  60, über Veto 50). Manager-Rückfrage im selben Review (`p12b2-review-4b.md`) mit E-83(c)-Maßstab → Reviewer zieht B
  zurück (kein Schaden anders als bei regulärem `LEER`; strengere Grenze wäre ungemessen) → **FREIGABE ja**.
  **P1.2b2 integriert `e94d116`.**
- Gesamtprüfung `e94d116` (`.local/verify-e94d116/`, 18:50–20:02): App 1943/4 Skip grün, Node 440 grün, **Vision 23 rot**
  in zwei Dateien, die während P1.2b2 keiner lief: `test_pk16k_camera_outage.py` 21 (Archiv leer), `test_pk19c_
  ambiguity_capture.py` 2 (Zeitüberschreitung Leerbild). Vermutlich veraltete Testaufbauten (Veto/Schlusstor).
  Lehre: Codex-Aufträge kritischer Pakete müssen alle Testdateien nennen, die den geänderten Pfad nutzen (grep).
- Nutzer 27.11. abends: Analyse Leerbild-Automatik (`docs/analysen/leerbild-automatik.md`, Task A1) – Plan bestätigt;
  Nutzer stundenlang abwesend, eigenständig weiter; Lichtmessung/Hardwaretests erst nach seiner Meldung.
- Folgekorrektur (Codex medium, `p12b2fix-impl-1.md`): Ursache Testaufbau (K-Kontext fehlte bzw. kein Satz nach
  Archiv), kein Produktfehler; nur Tests, Assertions 184 = 184 (Manager-Diff geprüft). Merge `df571ed`; auf Hauptlinie
  pk19c 18, pk16k 507 grün. Damit Gesamtstand `df571ed`: Vision vollständig grün (4752 − 23 korrigiert), App, Node grün.
  Worktrees p12b2/p12b2fix entfernt.
- P1.2c umgesetzt `9cc8f8d` (Codex, Bericht `p12c-impl-1.md`): Worker `snapshot`, `GET /api/live/snapshot`, UI-Kacheln,
  `standby`-Feld, Standby-Ausfall in Statuszeile (Hub `publish(None)` an alle), CSP `img-src data:`. Snapshot SIMULIERT
  ~126 KB, Median 88 ms. Manager im Worktree: rearm 15, snapshot 5, reference_recapture 125, p12a 13, object_veto 26.
- Review 1 (Codex frisch): FREIGABE nein – B1 Snapshot (168 KB JSONL) schreibt synchron in Kameraschleife unter `_out_lock`, kann bei langsamem Bridge-Leser Schleife/Kommandos blockieren; W1 Standby-Broadcast trägt Spieldaten des Vorspiels; W2 alte Ansicht pollt nach Spielwechsel weiter; G1 Grund doppelt.
- Nachbesserung `87364df` (Codex, Bericht `p12c-impl-2.md`, nach 5h-Limit per resume): Schreib-Thread als einzige Worker-Ausgabe, Snapshot-Kodierung im Hilfsthread, 320 px/Q70 (JSONL ~66 KB SIMULIERT), Standby-Broadcast nur Kamera-/Workerstatus, Spielwechsel benachrichtigt alte Ansicht, G1. Codex 44 Dateien/2023 Tests grün; Manager reference_recapture 125, p12a 13.
- Review 2: FREIGABE nein – B1 Warteschlange kann bei blockierter Pipe Meldungen sammeln, die bei hartem Ende verloren gehen; W1 attach A→B behält Spieldaten von A; W2 Polling bei Dauer-HTTP-Fehler; W3 Quellen-Startfehler im Standby unsichtbar; G1 UI-Konsistenz. Ursachenanalyse nach E-45 → **E-85** (Schreib-Thread bleibt, Zustellgarantie, Restfrist zum Leeren).
- Nachbesserung 2 `dc71c3c` (nach Merge Hauptlinie `c8d98d7`; Bericht `p12c-impl-3.md`): Schreib-Restfrist 3 s nach Kamerafreigabe, höchstens eine ausstehende Snapshot-Ablehnung, attach leert Spielfelder, Polling 4xx stopp/5xx Backoff bis 10 s, Quellenfehler im Standby sichtbar, gemeinsame Ergebnisauswahl. Codex 44 Dateien/2030 grün; Manager reference_recapture 125, p12a 13.
- Review 3: FREIGABE nein – B1 feste 3-s-Restfrist verlor im künstlichen Rückstau (320 Darts) Meldungen; W1 Polling 10 s bei Serverfehler; W2 Ausgabequeue unbegrenzt; G1 alter Hinweistext verdeckt Ergebnis; G2 PK-08 veraltet. Manager: E-85 präzisiert (b gilt für Normalfall, (e) begrenzte Queue → fail-closed Neustart; W1 beabsichtigt).
- Nachbesserung 3 `fd8a3c7` (Bericht `p12c-impl-4.md`): Queue-Grenze 2000 Zeilen → Exitcode 4 fail-closed, Normalfall-Test, Hinweis an Auswahl gebunden, PK-08. Codex 44 Dateien/2035 grün. Manager: `test_reference_recapture.py` 1/8 Läufe rot (`test_delivery_failure_after_exchange…[OSError]`, Ursache Testwettlauf mit Schreib-Thread) → Testfix `6d9d330` (warten statt sofort lesen, Assertions gleich), danach 3× 125 grün; p12a 13.
- Review 4 (Session-Log `p12c-review-4.log`): FREIGABE nein – B1 hängt der Bridge-Leser selbst, startet nach Exitcode 4 nichts neu (vorbestehend, → E-85-Abgrenzung, Task T2); W1 Ansichten behalten Standby-Status nach Bindung aus Standby. Rest aus Review 1–3 bestätigt behoben.
- W1 behoben `138eff1` (Codex medium, `p12c-impl-5.md`). Review 4 fortgesetzt (`p12c-review-4b.md`): B1 zurückgezogen (vorbestehend, T2), W1 behoben, **FREIGABE ja**. Merge `af29822`.
- Gesamtprüfung `af29822` (`.local/verify-af29822/`, 00:18–01:30): Vision 4763/0 rot/7 Skip, App 1959/0/4, Node 453/0 – **vollständig grün**. Worktree p12c entfernt.
- A1 fertig (Codex, `a1-impl-1.md`; Merge `849eabc`; Ergebnis in `docs/analysen/leerbild-automatik.md`): 112 Versuche, 0 Fehlannahmen/0 Fehlablehnungen nach Labels, aber nur 1 belegter Fall mit Ruhe → M1 mit vorhandenen Daten nicht entscheidbar; Veto 1,9 s. **Für Nutzer:** gezielte Aufnahmesitzung (Zonen, Hand, Licht) zusammen mit Lichtmessung P1.3.
- T2-Analyse (`t2-analyse-1.md`): Wurfpfad schreibt Bericht/Bestätigung synchron (fsync) unter Matches-Lock; Lock-Inversion Export↔Store (1-s-Frist). → **E-86** Variante b (Export-Thread, je Spiel zusammengefasst).
- Zwischenbericht an Nutzer 28.11. 01:55 gegeben (Stand, Plan, Hardwarebedarf: Lichtmessung + M1-Aufnahmesitzung + Hardwarenachweis P1.1/P1.2b/P1.2c + Autostart).
- Nutzer 28.11.: **E-87** Codex-Wochenlimit → Stand sichern + Bericht, Nutzer entscheidet über Subagenten (Memory/CLAUDE.md angepasst). Hardware-Testsitzung **HW1** geplant für 29./30.11. (`docs/pakete/HW1-testsitzung.md`): A geführte Aufnahmen (Licht/M1), B Live-Checkliste, C Autostart; Werkzeug vorab.
- T2 umgesetzt (Codex `01a21fa6…`, Bericht `.local/reviews/t2-impl-1.md`): `server/exports.py` (ein Export-Thread, je Spiel zusammengefasst), Export-Locks entfernt, `/export-status` + UI-Hinweis, Stopp 2 s, Nachholen beim Start; App 1320 grün (35 Dateien), Node 453, Edge Bestätigung 48. Commit `99091f6` auf `feature/t2-export-entkopplung`.
- T2-Review 1 (`t2-review-1.md`): FREIGABE nein – B1 alter Schreiber nach Stopp überschreibt neueren Export; W2 Exporter hält Store-Lock beim Lesen; W3 Bestätigungsfehler blockiert Bericht; W4 UI verliert späten Exportfehler nach Testende.
- Nachbesserung 1 `216f5da`; Review 2 (`t2-review-2.md`) FREIGABE nein: B1 Hänger innerhalb `os.replace`, W2 WAL nicht geprüft, W3 UI „Neues 501“. Manager: E-86-Nachtrag (ein Schreiber je Datenstamm, WAL fail-closed). Manager-Lauf `test_export_worker.py` 5×10 grün (TEMP auf Job-Ordner, da Codex `pytest-of-Darts` mit Sandbox-Rechten anlegt).
- Nachbesserung 2 `a94b963`/`a3daa06`; Review 3 (`t2-review-3.md`) FREIGABE nein (überlappender Start, Logging im Stopp, UI-404, Groß/Klein-IDs). **E-45-Analyse (Manager):** Befunde entstehen aus zugelassener Mehrfachinstanz je Datenstamm → E-86 Nachtrag 2: exklusive Datenstamm-Sperre statt Übergabelogik.
- Nachbesserung 3 `b965efb` (Sperre `server.lock`); Review 4 FREIGABE nein: B1 Logging-Hänger beim Prozessende (Manager: vorbestehend → T3, E-86 Nachtrag 3), W2 kollidierende Alt-IDs (live501: 0 Kollisionen) → fail-closed, H3 UI-Hinweise. Manager-Läufe: export_worker 3×15, server_api 112, live_snapshot 10 grün.
- Nachbesserung 4 `24d1732`; Review 5 FREIGABE nein (Kollisionswettlauf ſ/S, Hash-Name = echte ID, Endlos-Polling bei dauerhaftem not_saved). Manager: gemeinsame Ursache nicht injektive ID→Dateiname → E-86 Nachtrag 4 (injektive Namen, Laufzeitprüfung entfällt).
- Nachbesserung 5 `dea4470`; Review 6 FREIGABE nein: B1 Altdateien neben `h.<hash>` (echter Bestand: 0 betroffen → angenommen, E-86 Nachtrag 5, T4), W2 UI-Frist verschluckt späten zweiten Fehler.
- Nachbesserung 6 `b75fc13` (UI-Frist, 1 Zeile, Manager-Diff ok). **T2 gemergt `4bdefb5`** (E-86 + Nachträge 1–5; Reviews 1–6 in `.local/reviews/t2-review-*.md`; Restrisiken: T3 Logging, T4 Replay-Duplikate).
- Gesamtprüfung `4bdefb5`: App 1977/0/4 Skip, Node 463/0 → **T2 FERTIG**; Worktree/Branch t2 entfernt (Restordner bleibt).
- **HW1-Werkzeug FERTIG `11c428f`** (Codex `01a22139…` + Manager-Fix UTF-8-Konsole): 23 Vision- + 35 Werkzeugtests grün; Bench 11,7–11,9 Sätze/s (Bedarf 5, AKTUELLE_HARDWARE ohne Kameras); Plan-Only auf Hauptlinie ok. Worktree/Branch hw1 entfernt.
- **T1 FERTIG `a5e7089`** (Codex `01a2214a…`, Nachstart nach Speicherschutz mit Teilmengen-Messung): Ursache Referenzzyklus Testquelle↔Worker hielt Bildhistorien; schwache Referenz + Leeren im Teardown (nur Tests). Manager: 11 Worker-Fixture-Dateien seriell grün (u. a. recapture 125, p12a 13, pk16k 507), Spitze 1292/1350 MB. Die zwei Dateien müssen nicht mehr allein laufen.
- **T3 FERTIG `71e4fa4`** (Codex frisch, `t3-impl-1.md`; Manager-Diff + 8 App-Dateien seriell grün: logging 5, export 18, server_api 112, live501_tools 21, autostart 10, hw_sitzung_tools 4, confirmation_api 63, live_bridge 71). Root-/Uvicorn-Logs über begrenzte Queue; hängendes stderr blockiert weder Threads noch Prozessende.
- **T4 FERTIG `6d1dbda`** (Codex frisch; Manager 14/14, Diff). Bestand: 0 Duplikate.
- P1.3: Messung der Häufigkeit braucht gezielte Lichtwechsel → nach HW1 (A10–A13), nicht SIMULIERT vorziehen.
- **S1 IMPL fertig** (Codex Sol high, `s1-impl-1.md`): `2e65bce` Tests, `9367cd6` Umsetzung, Manager-Fix `2e2d271` (Echt-DB liegt unter `live501/app/`; Orakel mit temporärer Kopie der echten DB grün, Original unverändert). Bench 500×155: 53,7 → 4,8 s (SIMULIERT), Faktor 2×Events 4,01 → 1,98.
- S1-Review 1 (`s1-review-1.md`): FREIGABE nein – Wertgleichheit bestätigt; Befund 1 (Remove-Schleife quadratisch, wie Basis) angenommen (DECISIONS E-76 Nachtrag); Befund 2 Testlücken → Nachbesserung `s1-impl-2.md` (Resume Impl-Session).
- S1-Nachbesserung `9ffd26d` (Sammeltreiber 935 Logs, Fuzz-Pfadzähler); **Review 2 FREIGABE: ja** (`s1-review-2.md`, 36 525 eigene Präfixe wertgleich).
- **S1 FERTIG `f9029c1`.** Suite im Worktree: App 2008/3 rot/4 Skip, Node 463/0. Die 3 roten = T3-Regression in `test_live_supervisor.py` (Stub `list.append` ohne kwargs; ich hatte die Datei bei T3 nicht mitgeprüft) → Testfix `3977823` (Stub + Logging-Setup gepatcht), 22/22. Lehre: nach Änderungen am Server-Einstieg `test_live_supervisor.py` mitprüfen.
- Browser-Flake-Beobachtung `a5e7089`+ (`.local/flake-2026-11-28/`, seriell, allein): keyboard 7, correction 56, ui_flows 16, camera_status 2 je 5×5 grün → bekannte Flakes treten nur unter Parallellast auf; kein Paket, Browserdateien weiter allein fahren.
- F3.2a IMPL fertig (Codex `01a2218a…`): `824fe1c` Tests, `c44cdfe` WIP, `af662f0` Persistenz/API (Schema 3 additiv, `profiles`, `profile_log`, `MATCH_STARTED.profiles`), `95c3134` UI/Schnellstart. Echt-DB-Kopien: 14 Spiele/832 Events identisch.
- F3.2a-Review 1: FREIGABE nein – (H) Store speichert Startereignis, das Replay ablehnt; (M) Backup-Prüfung Profil↔Log; (M) UI leert Platz bei Archivierung still. Suite gestoppt (Code ändert sich).
- F3.2a Nachbesserung 2 `76b0c89`; Review 2 FREIGABE nein (Startsperre hängt an Katalog-Aktualität; Backup-Prüfung Einzelfelder). → **E-88** (E-45-Ansatzwechsel): Server einzige Prüfinstanz für Aufstellung, Backup-Prüfung als vollständige Log-Faltung.
- F3.2a Nachbesserung 3 (E-88) `e4b23c8`/`4a13399`; Review 3 FREIGABE nein, aber Vorbefunde grundsätzlich abgedeckt; neu: Faltung ohne Schreibpfad-Validierung (prefs 777), Leerzeichen-Gastname. Neue Fehlerklassen, kein Flickmuster → gezielte Nachbesserung 4 (`f32a-impl-4.md`). Suite gestoppt.
- F3.2a Nachbesserung 4 `29b16aa`/`dfdb88b`; Review 4 FREIGABE nein (Wie-zuletzt verwirft Alt-Leerzeichen-Gast; Profil-ID-Format in Faltung). → E-88 Nachtrag (Bedrohungsmodell Backup-Prüfung, abschließender Grundsatz). Suite gestoppt.
- F3.2a Nachbesserung 5 `ff861d0`/`7f8992f`; Review 5 FREIGABE nein nur wegen UI (übernommener Gastplatz nicht bewusst leerbar); Datenmodell/Backup/Atomarität ohne Befund; Hinweis `-0.0` (außerhalb Bedrohungsmodell). Entscheidung: UI-Rest = Risiko normal → Nachbesserung 6 (`f32a-impl-6.md`) + Manager-Diff/Node/Edge, kein Review 6.
- F3.2a FERTIG: Nachbesserung 6 `9dbb2f2`/`c3a903f` (UI, Manager-Diff ok); Suite `.local/verify-f32a/` App 2102/0/4 Skip, Node 471/0; Profil-Browser/ui_flows/profiles auf Endstand erneut grün. Merge `772d241`, Branch/Worktree entfernt.
- **HW1 läuft** (Nutzer 28.11. 18:3x bereit). Alle Hintergrundaufgaben pausiert: F3.4-Timer gestoppt, kein Codex/Test läuft. Bench 11,5 Sätze/s, 90,9 GB frei. Testplan `.local/hw1/HW1-Testplan.html`. Nach Teil A: Auswertung parallel (offline, leicht). Nach HW1: F3.4 fortsetzen (`codex exec resume 01a22282-ab2a-7020-baa6-18c5464f367f`, Prompt `f34-impl-1.md`, Log `f34-impl-1b.log`).
- HW1 Teil A FERTIG (Sitzungen `20261128T174249Z-6826b3c1` A1/A2, `20261128T180058Z-1dad617d` A3–A14; 4,9 GB; Werkzeug `d107066`/`87087ed` Countdown/Positionen). Teil B läuft; Befund Leerbild-Übernahme scheitert gehäuft (`.local/hw1/teil-b-notizen.md`). Auswertung A (`.local/hw1/auswertung_a.py`) und Kopie nach `Z:\LocalDartsBackups\CustomDartSoftware6-11-28_hw1\` (robocopy ohne Überschreiben) pausiert bis nach Teil B.
- HW1 FERTIG 28.11. ~20:30 (B1–B6, B9, B10 ok; B7/B8/B11/C entfallen, E-89). Befunde in `.local/hw1/teil-b-notizen.md`: Leerbild-Übernahme scheitert gehäuft (nach „Nächster Spieler“ ok), Strg+C beendet Server/HW1-Werkzeug nicht, Freigabe gefühlt zu lang (Median 7,4 s inkl. Ziehen). **Fehler Z:-Kopie:** Ordner `2026-11-28_hw1$s` (nicht expandierte Variable) mit vermischten Sitzungen angelegt – bleibt unverändert (Z:-Regel); korrekte Kopie läuft nach `2026-11-28_hw1\hw1|live501\…` mit SHA256-Prüfung (`.local/hw1/kopie-z-2.out`). Laufend: volle Auswertung A (`.local/hw1/auswertung-voll/`), Codex F3.4 resume 01a22282 (`.local/reviews/f34-impl-1b.log`).
- Nutzer 28.11. ~20:45: erst Auswertung + ausführlicher Bericht, **keine Entwicklung bis Freigabe**. Codex F3.4 gestoppt (Testcommit `e4c76dc` auf `feature/f34-backup`, ungeprüft), Server beendet, falscher Z:-Ordner vom Nutzer gelöscht. Z:-Kopie 7951 Dateien SHA256 ok. Bericht `docs/analysen/bericht-2026-11-28-hw1.md` (M1 nein, Leerbild-Ursache vermutlich Hintergrundbewegung S15, Vorschlag L1 zuerst).
- Speicher (28.11.): C: 29 GB frei; Plan `docs/analysen/speicher-bereinigung-2026-11-28.md` (≈ 70 GB Test-Temp aus eigenem `--basetemp` je Datei, 13,4 GB `pk16j` audit-inputs). Gruppe 1 freigegeben und gelöscht (frei 99,8 GB); Rest bleibt bis Gesamtprüfung `.local`. Ab sofort kein eigenes `--basetemp`.
- **Reihenfolge danach:** HW1-Werkzeug (Codex, `.local/prompts/hw1-tool-1.md`, Worktree `hw1`) → T2-Review frisch → HW1-Werkzeug Manager-Prüfung + Merge → T1.
- Lehre P1.2b2: Sicherheitsanforderung von Anfang an als Invariante am Entscheidungspunkt mit Garantieumfang
  formulieren (E-83/E-84), sonst jagen Reviews Zeitfenster Runde für Runde.
- **Nutzerfreigabe 28.11. ~21:30:** eigenständig weiter; Reihenfolge L1 → T5 sauberes Beenden → U1 (E-89) → F3.4/B2.5 → Rest Plan. L1-Ursache per Vorversuch bestätigt (`.local/hw1/bewegung_roi*.csv`: S15-Hintergrund 39 % → 0 % mit Board-Maske). Spezifikationen `docs/pakete/L1-ruhe-board-umgebung.md`, `T5-sauberes-beenden.md`, `U1-bedienung-e89.md`. **Laufend:** Codex L1 Sol high, Worktree `.local/worktrees/l1` (Branch `feature/l1-ruhe-roi`), Log `.local/reviews/l1-impl-1.log`.
- **Codex-WOCHENLIMIT 28.11. 23:07 (bis 04.12. 12:22)** während L1 (Session `01a2240f-c832-7723-8184-5556414a82d1`). E-87: Stand gesichert, Bericht an Nutzer, er entscheidet über Claude-Subagenten. L1-Stand: 5 Commits `496690f`…`094956c` auf `feature/l1-ruhe-roi` (Maske 260 mm + 30 px, Diagnose `measurements.motion`, Licht-Hinweis); Zwischenbericht `.local/worktrees/l1/.local/l1/BERICHT.md`: Replay live501/Datensätze identische Segmente/Darts/LEER, 3 Positionsabweichungen ≤ 1,6 mm (S15-Hintergrund entfällt); HW1 A1/A2/A9/A10/A14 0 bewegte Paare. Manager: test_detection_machine + test_live_object_veto 120/120 grün auf Endstand. Offen: restliche Testdateien, unabhängiges Review.
- Nutzer hat Codex-Limit selbst zurückgesetzt → Codex weiter. Manager-Prüfung L1 `094956c`: 9 Dateien grün (s. o.), **rot test_autofreigabe_replay 4** (Kalibrierung ohne Projektion → Maskenaufbau `mapping_homography` None; Hauptlinie 14/14). Nachbesserung: Codex-Resume `01a2240f…`, Auftrag `.local/prompts/l1-impl-2.md`, Log `.local/reviews/l1-impl-2.log`.
- L1 Nachbesserung `b52d78c`/`05aa54b` (Legacy-Homographie). Review 1 (Codex frisch `01a22481…`, `.local/reviews/l1-review-1.md`): FREIGABE nein – B Maske blendet Flights vor dem Board aus (62°-Kamera), W Bildgröße, W Maskenaufbau 460 ms in Kameraschleife, W Replay ohne Timing, H Negativtest. Manager: Posenschätzung → 3D-Volumen deckt 92–94 % → **E-90** Hochpass außerhalb der Maske (A14 S15 → 0 %). Nachbesserung 3 läuft (Resume `01a2240f…`, `.local/prompts/l1-impl-3.md`). Gegentest vorbereitet `.local/hw2/HW2-Gegentest.html`. T5-Worktree `.local/worktrees/t5` + Auftrag `t5-impl-1.md` bereit.
- L1 Nachbesserung 3 (E-90) committet `01a5922`/`f25df60`/`2dbe858` (Bericht `.local/worktrees/l1/.local/l1/BERICHT-E90.md`): Reviewer-Szenarien wie Basis (LEER 2,6 s), HW1 leer 0 Paare, live501 105 LEER-Zeiten/346 Darts gleich, erster feed 87–92 % der Basis (Maskenaufbau außerhalb `_lock`, Generationsprüfung in `_arm`). Codex-5h-Limit bis 04:57 → danach frisches Review. Manager-Testlauf läuft. E-91 eingetragen.
- Manager-Testlauf L1 `2dbe858` seriell alle grün (roi 22, autofreigabe 14, machine 89, veto 32, recapture 125, worker 57, calib 6, pk16k 39/328/507, dataset 82; `.local/worktrees/l1/.local/l1/manager/`). Review-2-Prompt `.local/prompts/l1-review-2.md` startet nach Codex-Limit 04:57.
- L1 Review 2 (Codex frisch `01a22575…`, `.local/reviews/l1-review-2.md`): FREIGABE nein (B Hochpass blendet unscharfe/dunkle Objekte vor dem Board aus, W veralteter Automat nach `_lock`-Freigabe, W Lesepause, W Replay, H Diagnose). E-45-Ansatzprüfung → **E-92**: Spielpfad exakt Basis `3930803`, Hintergrundtoleranz nur bei manueller Leerbildaufnahme. Nachbesserung 4 läuft (Resume `01a2240f…`, `.local/prompts/l1-impl-4.md`).
- L1 E-92 umgesetzt (`7a0d93a`/`b250bd9`/`2640e2f`, `machine.py` bytegleich Basis). Review 3 (Codex frisch `01a225b5…`; erster Versuch `01a225ae…` an Fehlalarm „cybersecurity“ abgebrochen, Prompt umformuliert): FREIGABE nein – B schwacher Dart im Zahlenring (36 px) + Wandänderung → belegte Referenz; W Maskenaufbau 444 ms doppelt. Nachbesserung 5 läuft (`l1-impl-5.md`: Basisvergleich ohne Wand, Aufnahme innen strenger + kumulativ, ein Cache).
- L1 Nachbesserung 5 `c38cce6`/`74d87d0`/`7b7ce57`/`5e268f8` (Bericht `BERICHT-R3.md`): Lücke bestand schon in Basis; Aufnahme jetzt kumulativ gegen ersten Ruhesatz, innen 16 px (Leerrauschen max 9), Maske einmal außerhalb Sperre. Review 4 per Codex 2× an Fehlalarm „cybersecurity“ abgebrochen (`01a226b0…`, Retry) → ersatzweise frischer Opus-Subagent (E-77-analog, nur lesend). T5 Codex läuft (Worktree t5, `t5-impl-1.md`, Log `.local/reviews/t5-impl-1.log`).
- L1 Review 4 (Opus-Subagent, `.local/reviews/l1-review-4.md`): FREIGABE ja mit Bedingung W1 → **E-93** (Anker nach Bewegung neu); Nachbesserung 6 läuft (`l1-impl-6.md`). T5 umgesetzt (Codex `01a226b8…`, `c2f847d`/`62ffc50`/`cf8bc5f`, 533 Tests; Ende ≤ 4,69 s, Job-Objekt für Worker-Baum, Watchdog 4,65 s, Exit 130). Manager-Diff gesichtet; Review-Prompt `t5-review-1.md` startet nach L1.
- L1 E-93 umgesetzt (`58a09b7`/`c82163c`/`1f31e78`/`bca3fb2`), Opus-Nachprüfung FREIGABE ja. Manager-Gesamtlauf Vision: 4 failed/4833 passed – Zeitüberschreitungen in `test_live_object_veto` (allein 2/3 Läufe 1 Fehler, v3 5–8,6 s statt 4,7 s Basis) → Nachbesserung 7 (`l1-impl-7.md`) nach Codex-Limit 15:01. T5 Review 1 (Codex `01a226e5…`): FREIGABE nein (B Watchdog-Logsperre, B Strg+C beim Start verloren, W Neustart nach stop, W Job, W Logdatei); Nachbesserung `t5-impl-2.md` vom Limit unterbrochen (uncommittete Tests im Worktree t5).
- L1 R5 (`b8b2086`/`0c595eb`/`80c74b7`): Verkleinerungen 12→3 je Satz, Veto 5× grün; Vision-Suite 2 läuft. T5 Review 2 (Codex `01a227bf…`) FREIGABE nein → **E-94** Vereinfachung, Nachbesserung 3 läuft (`t5-impl-3.md`). **E-95** Nutzer: einfacher Ansatz zuerst. Nutzer wünscht Zwischenbericht nach Abschluss und Meldung, wenn HW2 bereit (Checkliste aktualisiert für E-92/E-93).
- **E-96** (Nutzer): Review-Befunde nach Wahrscheinlichkeit/Folge gewichten. T5 Review 3 (Codex `01a227db…`) nein: B1 HW1-Launcher (realistisch, Regression) und B2 Worker im Ersatzpfad (selten, aber Regression ggü. Doku) → Nachbesserung 4 begonnen, Codex-5h-Limit bis 20:04, uncommittete Änderungen im Worktree t5. Vision-Suite 2 L1: 4 Veto-Zeitfehler unter Parallellast; allein 3× 42/42, `test_live*` 232/232; Suite 3 allein läuft. HW2 verschoben (Nutzer).
- L1 Suite 3 (allein): dieselben 4 Veto-Fehler → Ursache: `autofreigabe_replay.run` u. a. setzen `cv2.setNumThreads(1)` prozessweit, danach Maskenaufbau 8,5 s (Reproduktion per Plugin). Fix: autouse-Fixture in `vision/tests/conftest.py` setzt Threadzahl zurück (Commit auf `feature/l1-ruhe-roi`); Reihenfolgetest 145/145; Suite 4 läuft. Produktion nicht betroffen (src setzt keine Threadzahl).
- **L1 integriert** (`e6ce256`): Vision allein 4838 bestanden/3 Skip/4 xfail (`.local/l1/manager/vision-suite-4.log`), App 2100/6 Skip, Node 471/471. Branch gelöscht, Worktree abgemeldet. Nächste: T5 (Codex ab 20:04), dann U1, F3.4.
- T5 Nachbesserung 4 (`72cd48d`/`11b9ab1`, 660 Tests); Review 4 (Codex `01a228b8…`, mit E-96-Gewichtung): Review-3-Befunde behoben, 2 B-Regressionen (Logdatei nicht öffnbar → kein Start; Snapshot wartet 2 s während Bereinigung) → Nachbesserung 5 läuft. Danach Manager-Diff + Tests (T5 = normales Risiko), kein weiteres Review. U1 Codex-Implementierung läuft (Worktree `.local/worktrees/u1`). Zwischenbericht `.local/berichte/Zwischenbericht-2026-11-29.html`.
- T5 Nachbesserung 5 (`4c3e2d9`/`f2789fd`), Manager-Diff ok; Manager-Tests: App 2131/5 Skip grün, Node+Vision laufen (`.local/worktrees/t5/.local/t5/manager/`). U1 Review 1 (`01a228c8…`) und 2 (`01a228dd…`) nein → **E-97** Vereinfachung; Codex `01a228b3…` begann (Commits `c007cd3`, `90887f0`, uncommittete Umsetzung), Codex-5h-Limit bis 30.11. 01:06 → danach dieselbe Session fortsetzen (`.local/prompts/u1-impl-3.md`).
- **T5 integriert** (`244ed2c`). T5-Stand Vision: 4 Veto-Fehler = OpenCV-Thread-Ursache (Plugin-Gegenprobe), auf Hauptlinie behoben. Hauptlinie `244ed2c`: Vision 4847/3 Skip/4 xfail, App 2131/5 Skip (`.local/verify-244ed2c/`), Node 471 (T5). Nächste: U1 ab 01:08 fortsetzen, dann HW2 melden, dann F3.4.
- 30.11. 01:10: Codex U1 (`01a228b3…`, `u1-impl-3b.md`) und F3.4 (`01a22282…`, `f34-impl-2.md`: erst Hauptlinie mergen, Konflikt `test_live501_tools.py`) parallel gestartet.
- **U1 integriert** (`4e6227d`, E-98: Review 3 `01a229cf…` – einziger B nur bei Altarchiv ~1.000 Partien; echte DB 17 Partien → Restrisiko). Manager-Tests App/Node auf Hauptlinie laufen (`.local/verify-4e6227d/`). Worktree u1 noch entfernen. F3.4: Codex-Umsetzung (`4ee410d` Merge, Tests `e4c76dc`…`9ed91d8`, Umsetzung `30516bb`/`c7d78e9`), Review 1 (`01a229dd…`) nein mit B1–B6/W1/W2 → Nachbesserung `f34-impl-3.md` läuft.
- Hauptlinie `4e6227d`: App 2145 + 2 rot → `test_held_write…` deterministisch (zweites Spiel ohne U1-Bestätigung → 409), Test auf `replace_match_ids` angepasst (Assertions unverändert, `fc0a9ea`); `test_busy_notice…` Last-Flake. Danach beide Browserdateien allein 48/48, 56/56; Node 479/479. U1 aufgeräumt. F3.4 Nachbesserung `0b99a12`/`ffc64ae`/`7338823` (522 Tests), Review 2 läuft.
- F3.4 Review 2 (`01a229f3…`) nein → **E-99** Umfangsreduktion (lokale Sicherung; Transfer = Hauptlinie; keine Diagnosebereinigung), Umsetzung `1c8a027`/`f5011f6`/`98a0b80` (528 Tests). Review 3 (`01a22a01…`) nein: B1/B3/B4/B5/W1 einfach → Nachbesserung 5 läuft; B2 (Hardlink-shm, selten, Hauptlinie) Restrisiko.
- 30.11. 02:20: Codex-5h-Limit bis 06:09; F3.4 Nachbesserung 5 halb fertig (Test `fad6c4b`, Umsetzung uncommittet) → danach Session `01a22282…` fortsetzen.
- F3.4: Nachbesserung 5 `fad6c4b`/`c70912b`; Review 4 (`01a22ae2…`) nein: B1 Transfer ohne DB, W1 Dialog-Status, W2 Pre-Update ohne Kalibrierung → Nachbesserung 6 `a4db1de`/`269c125`/`4fe1e0c`, Manager-Diff geprüft (E-45/E-96, kleine Korrektur). **Merge `d4f2e52`** (DECISIONS-Konflikt: Hauptlinie behalten). App 2172 bestanden/5 Skip, Node 480 (`.local/verify-d4f2e52/`). Worktree entfernt. Restrisiken: Hardlink auf `-shm` (selten), Restore-Befehl braucht App-venv, Abbruchreste. Weiter: F3.6a + F3.9 parallel (Codex).
- 30.11. 06:55: **Codex-Wochenlimit bis 05.12. 23:57** (E-87): Stand gesichert, Bericht an Nutzer, Entscheidung über Claude-Subagenten liegt beim Nutzer.
  F3.6a: Worktree `.local/worktrees/f36a`, Branch `feature/f36a-kalibrierung`, Codex `01a22aff-8a02-7b82-8d46-fd40680d5315`, nur Tests `e4d89d7` (Umsetzung offen), Prompt `.local/prompts/f36a-impl-1.md`.
  F3.9: Worktree `.local/worktrees/f39`, Branch `feature/f39-bots`, Codex `01a22aff-8ae2-7f62-af73-07c16737f9af`, Tests `5440346` + WIP-Umsetzung (ungeprüft, Manager-Commit), Prompt `.local/prompts/f39-impl-1.md`.
- 30.11. 07:10: Nutzer hat Codex-Reset selbst eingelöst → F3.6a/F3.9 in denselben Sessions fortgesetzt (Sol, Effort medium für Fortsetzung, Review high). Nutzervorgabe: Aufträge knapp/zielgenau, Limits sparen (Memory `codex-limit-sparsam`).
- 30.11. 13:20: **E-100** (Nutzer): eine Codex-Session gleichzeitig, max. 2 Reviews/Paket, danach Auftrag schärfen/Manager-Diff.
  F3.9: Codex `9b37573`, Reviews 1/2 (`01a22c4b…`), Manager-Fix `660cd0a` → **Merge `8600059`** (E-101).
  F3.6a: Codex `e1f4596`, Review 1, Manager-Fix `f13f671` → **Merge `fc8965f`** (E-102). Gesamtsuiten laufen (`.local/verify-fc8965f/`).
- Verifikation `fc8965f` (`.local/verify-fc8965f/`): App 2206 + 2 rot (Profil-Browser zählte Bot-Optionen mit), Node 483, Vision 4850 + 4 rot (Rearm-Vergleichsworker ohne Kalibrierstatus). Beide Testanpassungen ohne Abschwächung (`> option` = nur Profile; Vergleichsworker erhält denselben Status), Dateien allein grün 7/7, 15/15. Weiter: F3.7b (E-103) Codex.
- F3.7b (E-103): Codex `0f4b200`/`a4e1bc0` (Effort medium), Manager-Fix `28e2b93` (PS-5.1-Einzelelement-Array in history.json), Manager-Diff → **Merge `a1a3eee`**; Werkzeugtests 11/22/26 auf Hauptlinie. Hinweis: existiert `%LOCALAPPDATA%\LocalDarts\current`, startet `Start-Live501.ps1` das installierte Release (bisher keine Installation auf dem Dell). Restrisiko: harter Abbruch zwischen Junction-Wechsel und Verlauf. Worktree-Rest `.local/worktrees/f37b` (Löschen durch Nutzer).
- F3.1b: Codex impl `5cebee3`/`45d9d74` (high), Review 1 (`01a22cc4-d5ad-71e1-a1be-6f4b118c1089`) B1 realistisch: Bouncer exportierte noch `corrected_position_mm` → Manager-Fix `8d28cd7` (Test vorher rot). **Merge `5968f51`**; Bestätigung 296, Edge-Bestätigung 49, Node 484. Worktree-Rest `.local/worktrees/f31b`.
- Weiter: F3.2b Teams (Codex, Prompt `.local/prompts/f32b-impl-1.md`).
- F3.2b: Codex impl `641b7a4`/`af5f631`/`01dd916` (Session `01a22ccd-b207-7ab0-9cd3-412f3e737d9e`), Review 1 (`01a22cda-ed08-7d22-aa78-5550d0745cfd`) B1 realistisch (Leg 2 falscher Werfer) → Manager-Fix `a585c82` (Test vorher rot, E-104). App ohne Browser 2048/5 Skip mit Echtdaten, Node 484. **Merge `9a647e4`**; Browserdateien seriell laufen (`.local/verify-9a647e4/`).
- Weiter: F3.6b1 Worker-Neukalibrierung (Prompt `.local/prompts/f36b1-impl-1.md`), danach F3.6b2 App/UI.
- Browser seriell auf `9a647e4`: alle grün außer Viewport 8 rot (ausgeblendete Teamwahl hat Breite 0) → Test filtert `[hidden]` und prüft zusätzlich Teammodus (`83187c5`), 19/19.
- F3.6b1 (Worker `calibrate`/`activate_calibration`): Codex `6167369`/`9fbe558`/`0f1f20f` (Session `01a22cf5-1074-7670-a05a-f4d514026e8d`), Review 1 (`01a22cfd-e932-7461-9e87-6282a1d4abca`) 2B/2W → Nachbesserung `a7f1151`/`9dd92b0`, Review 2 (`01a22d06-c6c3-7411-8778-94ce26eb0492`) Rest W2 → Manager-Fix; **Merge `05a44b6`** (E-105). Kalibrierung 22, Worker 64, Rearm 15 grün (SIMULIERT). Branch bleibt für F3.6b2 (Prompt `.local/prompts/f36b2-impl-1.md`).
- Vision-Suite auf `05a44b6` mit Echtdaten: 4875 bestanden, 3 Skip, 4 xfail, 1 rot (Test patchte `identity.load_references`, live importiert jetzt direkt) → Testanpassung, Datei 21/21.
- F3.6b2 (App/UI Neukalibrierung): Codex `9cc0a64`/`7d396dc` (Session `01a22d3e-951a-7cd3-8fc8-e76fa6105bf5`), Review 1 (`01a22d48-1a94-7003-9f32-0f37849b85a6`) 2B → `a265f4a`/`672c2b5`, Review 2 (`01a22d4e-800c-7781-8687-026cf7ec9168`) Rest als Restrisiko (E-106). **Merge `6c597d1`**. Echtlauf der Neukalibrierung nur nach Bereitschaftsmeldung.
- Verifikation `6c597d1` App-Suite mit Echtdaten: 2269 bestanden, 5 Skip, 4 rot (Standby-Feldliste ohne `calibration_job`/`previous_calibration_dir`; Sichtbarkeitstest zählte Inhalt eingeklappter `details`) → Testanpassungen adcdc45, Dateien 11/11 und 6/6; Node 488.
- F3.5b1: Codex `f24cfa6`/`338f6d0` (Session `01a22d63-5491-75a1-a6ea-8ae6628c6ea2`), Review 1 (`01a22d70-3785-7790-b278-2cb937c70fad`) → `81531e3`/`bbfabaf`, Manager-Diff; Rearm-Vergleich ignoriert `metrics` (`3d08ee6`). Kamera/Health/Live-Vision 987+5→ alle grün nach Anpassung. **Merge `4c7785a`** (E-107).
- Vision-Suite `61b47a1` mit Echtdaten: 4881 bestanden, 3 Skip, 4 xfail, 1 rot = eigener W2-Test (Rennen: Bilder vor Auftragsannahme) → synchronisiert 97d6d38, 6×22 grün.
- App-Suite `61b47a1`: 2278 bestanden, 5 Skip, 3 rot (Standby-Feldliste ohne `metrics`/`server_metrics`) → Testanpassung 2030cfc; Node 490.
- F3.5b2: Codex `a2e9891`/`30fea29` (Session `01a22dc8-261c-7b50-99d4-0086d393f65b`), Review 1 (`01a22dd8-ce78-71b0-ba74-4928e5e7f6e3`) FREIGABE nein: B1 Neubinden beim Einschalten verwirft ungebuchten Dart, B3 bricht Leerbildprüfung ab (beide realistisch) → Nachbesserung (Capture-Flag ohne neue Bindung); B2/B4 selten → Restrisiko bzw. klein. U2a-Prompt `.local/prompts/u2a-impl-1.md` bereit.
- F3.5b2: Nachbesserung `5d7cf5c`/`b0745a8`, Review 2 (`01a22de1-7468-7461-ad7f-957319e37c37`) FREIGABE ja. **Merge `10f4146`** (E-109). F3.5 vollständig.
- Gezielte Tests nach F3.5b2 auf Hauptlinie grün: capture_diagnostics 16, snapshot 11, bridge 75, stats 27, confirmation_logic 296, confirmation_browser 49, camera_status_browser 3, Node 492, live_worker 70, live_calibration 22, live_rearm 15. U2a gestartet (Worktree `u2`, Prompt `.local/prompts/u2a-impl-1.md`).
- U2a: Codex `c2bc694` (Session `01a22de3-8b4b-7223-b484-2dd9f76344e3`), Manager-Diff (Segmente spiegeln Selects, Sync bei Profil/Wie zuletzt), Node 492 + alle 16 Edge-Dateien seriell grün (195). **Merge `d59b029`**. Screenshots/Klickpfade `.local/u2/`. U2b gestartet (Prompt `.local/prompts/u2b-impl-1.md`: Wie zuletzt primär, Nächster Spieler unter Besuch, Korrekturhinweis kurz, Kontrast-Schnellschalter).
- U2b: Codex `a7d73c1`/`c585b98` (Session `01a22e1a-0ddb-7e60-b7b5-124e2d34977c`), Manager-Diff (Testanpassungen strenger), Node 492 + 16 Edge-Dateien seriell grün (198). **Merge `95b3bd0`**. U2 fertig. P1.3 per E-91 geschlossen. Nächstes: F3.10a (Prompt `.local/prompts/f310a-impl-1.md`).
- F3.10a: Codex Session `01a22e3d-03b1-76f3-b2c9-d27e50b332a6`, Test-Commit `5cfa25c`, Umsetzung uncommittet; 5h-Limit bis 22:57 → automatische Fortsetzung derselben Session.
- **HW2 geplant 02.12.2026 abends** (E-110): Ablauf/Skript bis 02.12. nachmittags, vorher volle Suiten grün.
- F3.10a Erstfassung `5cfa25c`/`3e7e89d`/`2850aef` (Count Up Vorschau, X01 bitgleich, 1047 Py/495 Node/28 Edge). Umbau auf Modulstruktur (E-111) läuft in derselben Session (Prompt `.local/prompts/f310a-impl-3.md`); danach Review 1.
- 30.11. abends, AKTUELLE_HARDWARE (Nutzerbericht): Desktop-Verknüpfung Live-Start + U2-Oberfläche angesehen; Strg+C beendet den Server in der Konsole sauber (T5 bestätigt). UI-Rückmeldung → U3 (E-112).
- F3.10a Modulumbau `8cef20c`/`e496bf2`; Review 1 (`01a22e9a-c2fa-78e2-b1e6-d66e7f15c0b7`) FREIGABE nein: B3 altes Tab öffnet beendetes Match neben neuem (fix generisch), W1 Vertragstests/Basistyp (fix), B1/B2 Korrektur nach Ende/Neustart → nur falls nicht X01-gleich. Nachbesserung läuft (`f310a-impl-4.md`).
- F3.10a Nachbesserung `49f5704`/`e221f9a`/`e3eb7d2`, Review 2 (`01a22ea5-985b-7033-a2dc-e7021b540c34`) nein (B2) → Manager-Fix `c23454a` + Test. **Merge `8bdf461`** (E-113). Nächstes: U3.
- U3: Codex `7d46b51`..`cfa6b0a` (Session `01a22ea8-1ded-7fd1-b0b9-3e43629eb847`, am Ende 5h-Limit vor Abschlusslauf) → Manager: Diff (Shutdown über T5-Pfad + SecurityMiddleware; Testanpassungen = gleichwertige Verlagerung auf Übersicht), Node 500 + Shutdown 1 + 17 Edge-Dateien seriell grün. **Merge `aa4236f`**. Screenshots `.local/u3/`.
- HW2-Plan `docs/pakete/HW2-testsitzung.md`, Prüfmenge `.local/hw2/pruefmenge.json` (SHA256 69a017cc…, 60 Darts, Seed 20261202). Nach F3.10b1: Codex Auswertewerkzeug (Prompt `.local/prompts/hw2-tool-1.md`). F3.10b1 startet automatisch 04:01 (Codex-Limit).
- F3.10b1: Codex `ba70503`/`6792908` (Session `01a22f8d-dc23-7a32-9dc2-615dd8bc191c`), Review 1 (`01a22f9a-385d-75d2-b71d-e30bd280998e`) nein: B1 Bob's 27 Kern-Reconcile löscht fremde Aufnahme → Kernänderung zurück, Ziel je eigener Aufnahmezahl, Ausgeschiedene bleiben in Reihenfolge (E-95); W1 Radiogruppen. Nachbesserung läuft.
- F3.10b1 Nachbesserung `107489c`/`d108f59`, Review 2 (`01a22fa8-1813-70a0-8668-d9f6718a3b8b`): B1/W1 behoben, B2 entfällt (nie integrierte Erstfassung). **Merge `eeae584`** (E-114). Nächstes: HW2-Auswertewerkzeug, dann F3.10b2.
- 01.12.: Hauptlinie-Fix `21ee47d` (Test-Stub `_send_dart` ohne `capture` seit F3.5b2 → 9 rote Vision-Tests; Datei 507 grün). HW2-Auswertewerkzeug Codex `db4c9a1` (Session `01a22fa9-a06e-7590-9b3d-ae79457366bc`, Worktree hw2t); Latenz war `NOT_RUN` (keine UTC-Bildzeit) → Ergänzung `after_at_utc` im Aufnahme-Manifest läuft (`hw2-tool-2.md`).
- HW2-Auswertung integriert `19b6bb0` (`db4c9a1` Werkzeug `vision/tools/hw2_auswertung.py`, `4c3d0ef` additiv `after_at_utc` im Capture-Manifest; Manager-Diff, Codex 771 Vision + 16 App seriell grün). Nächstes: F3.10b2, vor HW2 volle Suiten.
- HW2-Vorbereitung: Kalibrierung `2026-11-06_abend` 40/40 SHA256 ok; Checkliste `.local/hw2/checkliste.html` (mit Prüfmenge).
- F3.10b2 integriert **`3529bf0`** (E-115). Vision-Gesamtsuite läuft (`.local/verify-hw2/vision.txt`), danach App, Node, Edge seriell.
- F3.10c1 Cricket integriert **`7c0e825`** (E-116). Nächstes: F3.10c2 (Tactics, Hidden, Random Cricket).
- F3.10c2 integriert **`3ddadf4`** (E-117). Cricket komplett (6 Varianten, Vorschau). Nächstes: F3.10d (Übungen) bzw. Suiten vor HW2.
- F3.10d (Übungen) Codex Session `01a23008-250f-7661-a903-bbfc37d87d39`, Worktree f310c Branch `feature/f310d-uebungen` (Test-Commit `5711526`, Umsetzung uncommittet): 5h-Limit bis 09:02, Fortsetzung automatisch 09:03 (`f310d-impl-2.md`).
- Vision-Gesamtsuite `c683729` mit Echtdaten: 4901 bestanden/3 Skip/4 xfail, 0 Fehler (`.local/verify-hw2/vision.txt`).
- App-Gesamtsuite `2ddacf0` (inkl. Edge-Browserdateien seriell im Lauf): 2652 bestanden/6 Skip, 0 Fehler; Live501-Dateien mit Echtdaten 49/1 Skip; Node 502/0. **Hauptlinie vor HW2 grün** (Stand Cricket komplett).
- F3.10d integriert **`b10dd8a`** (E-118, Manager-Fix Profilvalidierung). Nächstes: F3.10e Party.
- F3.10e1 integriert **`fa61bc9`** (E-119, Review ja). Nächstes: F3.10e2 (Killer, Gotcha, Elimination).
- F3.10e2 integriert **`d917c06`** (E-120). Nächstes: F3.10f Ausbullen manuell, F3.10g Turnier.
- F3.10f integriert **`16ef8b1`** (E-121). Nächstes: F3.10g Turnier.
- F3.10g Turnier: Codex `ba8a248`…`caa7a11` (Session `01a230d4-7940-7af0-8214-533c83b14eb9`, Schema 3→4 additiv), Review 1 (`01a230f1-9aeb-7440-b01b-06f32077a450`) nein: B1 Siegerkorrektur Halbfinale nach 2. Halbfinale blockiert, B2 Gastname U+0085 blockiert Backups, W1 WAL-Test; R1 Restrisiko. Nachbesserung läuft.
- F3.10g Turnier integriert **`b7ca02e`** (E-122, Schema 4). Nächstes: Suiten vor HW2 (wegen Schemawechsel), dann F3.10h Statistik.
- Vor Schema 4: Sicherungskopie Live-DB (Schema 3) `%USERPROFILE%\LocalDartsData\snapshots\live501-app-vor-schema4-2026-12-01` (SHA256 daddf4dc…, integrity ok). App-Suite nach `b7ca02e` läuft.
- Verifikation `c3117fc` (Schema 4): App 2934 bestanden/4 Skip/1 rot → `test_real_old_database_copy…` erwartete Live-DB v2 (seit 30.11. v3, vorher wegen SCHEMA_VERSION 3 übersprungen); Test prüft jetzt auch v3→v4 inkl. Profile, 25/25 grün. Node 507/0. (`.local/verify-hw2/app2.txt`)
- F3.10h1 Statistik: Codex-Session `01a23116-912f-70d3-ad3a-417fd7baccd1`, Test-Commit `8335816`, Umsetzung uncommittet im Worktree f310c; 5h-Limit bis 14:03 → Fortsetzung derselben Session (Browsertests seriell, committen).
- F3.10h1 integriert **`897bfb4`** (E-123). Nächstes: F3.10i Arcade/Ghost-Bot (Lizenzprüfung) bzw. h2 Trainingsziele.
- F3.10i1 Arcade: Codex `129e89a`/`c77215a` (Session `01a231bb-79df-72f0-afed-bc94c05a8fad`, MIT geprüft, kein Fremdcode), Review 1 (`01a231cc-b16b-7150-8640-3f5316c51473`) nein: B1 Cricket-Hinweis „nicht gewertet“ verloren, B2 Korrekturzugang nach leerer Schlussaufnahme; Nachbesserung läuft.
- F3.10i1 integriert **`4b2ad33`** (E-124). Nächstes: Ghost-Bot (BOT-002) bzw. F3.10h2 Trainingsziele; vor HW2 App-Suite erneut.
- F3.10h2 integriert **`cbfc7c7`** (E-125; keine Auslieferung zwischen `b7ca02e` und `cbfc7c7`). Nächstes: Ghost-Bot (BOT-002, KANN); App-Suite vor HW2.
- Verifikation `64f390d`: App 3009/6 rot (`.local/verify-hw2/app3.txt`). Ursache: Pakete h1/i1 verletzten statische Regeln (Codex lief nur Teilmengen): `random` in monster_hunt (PURE-02), SVG-Namensraum-URL in profile_stats_ui.js, `innerHTML` in app.js; Manager-Fix `23353fd` (SHA-256-Ziehung, Monster-Hunt-Fixture neu: Match-ID arcade-hunt-107, Endstand abgeleitet). Danach Purity/Static/Security/Monster/Replay 165, Product-Edge 3×18, Keyboard 4×8, Node 510 grün. Keyboard-D5/S5 einmal unter Volllast rot → Timing-Flake, einzeln stabil. Lehre: Codex-Aufträge um `test_purity.py`, `test_ui_static.py`, `test_server_security.py` ergänzen.
- F3.10i2 integriert **`57dec42`** (E-126). Nächstes: App-Suite auf Hauptlinie (allein), Bericht, dann 5–8 Spieler oder inkrementelles Backup.
- Verifikation `af93971`: App **3041 bestanden/4 Skip/0 Fehler** (inkl. Edge, Live501-Echtdaten), Node 510/0 (`.local/verify-hw2/app4.txt`). Vision seit `c683729` unverändert (4901 grün).
- F3.8d integriert **`a650d7c`** (E-128). Regelblatt-Freigabeseite `.local/berichte/Regelblaetter-Freigabe.html` (Generator `.local/regeln-freigabe/build.py`). Offen: Nutzerfreigaben, HW2.
- Verifikation `dc434ea` (Software komplett): App **3044/4 Skip/0 Fehler**, Node 510/0 (`.local/verify-hw2/app5.txt`); Vision `c683729` 4901 (unverändert). HW2-Teil C um C7–C10 ergänzt (`8870ba4`), Prüfmenge unverändert (SHA 69a017cc…). Warten auf Nutzer: Regelblatt-Freigabe, „HW2 bereit“ (Mi 02.12. abends).
- Verifikation Vision auf `02c1892` (Endstand, Echtdaten): **4901 bestanden/3 Skip/4 xfail/0 Fehler** (`.local/verify-hw2/vision2.txt`). Hauptlinie damit vollständig grün für HW2.
- 01.12. abends: Nutzerauftrag Ausbullen automatisch, Reihenfolge-Einstellung, bis 8 Spieler, Turnier-Baukasten (3+ Teilnehmer, Phasen K.-o./Gruppen/Swiss/Double-Elim, Best-of je Phase). Erst Machbarkeit + Plan: `.local/berichte/Plan-Ausbullen-Spieler-Turnier.html` (Pakete A, B, C, D1–D3; Fragen B1, C1, D1q). **Wartet auf Nutzerfreigabe**, Umsetzung erst danach, Merge nach HW2. Bericht um „Was du prüfen musst“ ergänzt.
- **E-129 Nutzerfreigabe** Plan A→B→C→D (`docs/pakete/F3.11-…md`). Start Paket A (Codex, Branch `feature/f311a-reihenfolge`), Merge erst nach HW2.
- F3.11 A fertig auf Branch `feature/f311a-reihenfolge` (`fc00d79`/`741878f`, Codex `01a232a9-dd6c-7770-8190-e244c13e4755`, Manager-Diff ok: Testanpassungen an neuen Ablauf, nicht abgeschwächt; Node 514, Edge 83/83). **Nicht gemergt bis nach HW2.** B gestartet auf `feature/f311b-ausbullen-auto` (gestapelt auf A), Prompt `.local/prompts/f311b-impl-1.md`.
- F3.11 B: Codex `01a232bc-8b80-7b33-a3a0-1191d4176e0c` Tests `4b018aa`, Umsetzung uncommittet im Worktree f310c; 5h-Limit → Fortsetzung 19:08 automatisch (`.local/reviews/f311b-impl-1b.*`).
- E-130: A gemergt **`e268d53`**; B-Merge nur bei Review ok + grünen Suiten bis Mi 12:00. Vor HW2 App-Suite auf finalem Stand nötig.
- F3.11 B umgesetzt `4b018aa`/`b88bde1`/`c9088b9`/`c1f6b0f` (Codex `01a232bc-…`, Tests laut Codex grün). Review 1 läuft (`.local/reviews/f311b-review-1.*`).
- F3.11 B Review 1 `01a232d8-4692-7903-9857-5ff581cf06b6`: nein (B1 Reopen-Sperre nach Ausbullen-Abbruch, B2 Kamerabindung nach Wiederöffnen); R1 Browserentwurf, R2 Client-Vertrauen, R3 RULE-004. Nachbesserung läuft (`f311b-impl-2`).
- E-131: B nicht vor HW2 (Review 2 nein: B3/B4). Nachbesserung `f311b-impl-3` läuft; danach Manager-Diff, Merge nach HW2. Vor HW2: App-Suite auf Hauptlinie (mit A).
- E-132: D1+ freigegeben, neues Paket X (X01 freier Startwert/Handicap) zwischen C und D.
- F3.11 B Fix B3/B4 `5fa9143`/`dbc58db`/`003052a` Manager-Diff ok → B fertig auf Branch, Merge nach HW2. C gestartet `feature/f311c-spielerzahl` (gestapelt auf B). App-Suite Hauptlinie (mit A) läuft parallel zu Codex (Abweichung von E-46 wegen HW2-Termin; rote Browsertests einzeln wiederholen).
- **Codex-Wochenlimit bis 07.12.2026 12:49** (E-87). C: nur Tests `0eeb88a` (Session `01a232f1-5c57-7420-bb22-fd96f6c934eb`), Worktree sauber. Stand gesichert; Nutzer entscheidet über Claude-Subagenten (E-77) für C, X, D.

### PAUSE 01.12.2026 abends (Nutzerwunsch) – Wiedereinstieg hier
- Hauptlinie `feature/mvp-auto-x01`: Software komplett + F3.11 A (`e268d53`). Für HW2 gilt dieser Stand. App-Suite auf diesem Stand: `.local/verify-hw2/app6.txt`
  → **3049 bestanden / 4 Skip / 2 rot, Node 514/0**. Rot nur Browser-Timing: `test_correction_browser::test_busy_notice…` einzeln 5/5 grün;
  `test_profile_statistics_browser::test_overview_profile_statistics_filters_and_empty_state` wackelt (Wartezeit Profildialog) – **vorbestehend, nicht durch A**:
  vor A (`f36090c`) 2/6 grün, mit A (`e268d53`) 6/6 grün. Offene Aufgabe nach der Pause: Testwartezeit stabilisieren (Klasse normal). Vision unverändert grün (`vision2.txt`).
  Bewertung: Hauptlinie für HW2 geeignet.
- Branches (gestapelt): `feature/f311a-reihenfolge` (gemergt, löschbar nach Prüfung) → `feature/f311b-ausbullen-auto` `003052a` (fertig, Merge nach HW2 + App-Suite)
  → `feature/f311c-spielerzahl` `0eeb88a` (nur Tests; Worktree `.local/worktrees/f310c` steht auf diesem Branch, sauber).
- Offen: C Umsetzung (Prompt `.local/prompts/f311c-impl-1.md`), X, D1/D1+/D2/D3 (Spezifikation `docs/pakete/F3.11-…md`, E-129–E-132).
- Codex-Wochenlimit bis 07.12. 12:49 (Session C `01a232f1-5c57-7420-bb22-fd96f6c934eb`). **Nutzerentscheidung offen:** warten oder Claude-Subagenten (E-77).
- Wartet auf Nutzer: Regelblatt-Freigabe (`.local/berichte/Regelblaetter-Freigabe.html`), „HW2 bereit“ (Mi 02.12. abends, Checkliste `.local/hw2/checkliste.html`).
- Berichte: `.local/berichte/Zwischenbericht-2026-12-01-abend.html`, Plan `.local/berichte/Plan-Ausbullen-Spieler-Turnier.html` (freigegeben).

### Wiedereinstieg 02.12.2026 (neue Session) – HW2 heute abends mit dem Nutzer
1. **Regelblätter:** alle 33 freigegeben (E-133). Paket R (Status vorschau → freigegeben) erst **nach** HW2.
2. **HW2 vorbereiten:** Hauptlinie `feature/mvp-auto-x01` (Software komplett + F3.11 A `e268d53`) ist der Prüfstand; App-Suite `app6.txt` 3049/2 Flakes
   (vorbestehend, nicht durch A), Node 514/0; Vision `vision2.txt` 4901/0. **Keine Merges bis HW2 vorbei.**
3. **HW2 nur nach Nutzermeldung „HW2 bereit“**: Ablauf `docs/pakete/HW2-testsitzung.md`, Checkliste `.local/hw2/checkliste.html` (Teil A Start, B Live-501 mit
   fester Prüfmenge SHA `69a017cc…`, C1–C10 neue Funktionen; Paket A Reihenfolge ist neu – beim Spielstart mit nutzen). Start `tools\Start-Live501.ps1 -Live`.
   Ergebnisse mit Status `AKTUELLE_HARDWARE` und Datenreferenz dokumentieren; Rohaufnahmen nie ändern.
4. **Nach HW2:** B mergen (`feature/f311b-ausbullen-auto` `003052a`, danach App-Suite), Paket R, Flake `test_profile_statistics_browser` stabilisieren,
   dann C (Tests `0eeb88a`), X, D. Codex-Wochenlimit bis 07.12. 12:49 – Nutzerentscheidung offen: warten oder Claude-Subagenten (E-77).

### HW2-Vorbereitung 02.12.2026 (Manager, ohne Hardware) – erledigt
- HEAD `32695d4` = `e268d53` + nur Doku → Suiten `app6.txt`/`vision2.txt` gelten weiter, kein erneuter Lauf. Arbeitsbaum sauber (nur die zwei bekannten untracked Quelldateien).
- Prüfmenge SHA256 `69a017cc…c0e` = `.sha256`-Datei ✓. Kalibrierung `calibration\2026-11-06_abend` gegen Manifest 40/40 ✓.
- Neue Sicherung (nur angelegt): `LocalDartsData\snapshots\live501-app-vor-hw2-2026-12-02` (App-DB, camera_assignment, gesamte `calibration`) + `….sha256` (113 Dateien).
- Auswertung bereit: `vision/tools/hw2_auswertung.py <live501> --match letztes --pruefmenge .local\hw2\pruefmenge.json --out <Ordner>` (Test `test_hw2_auswertung.py`).
- Keine Python-/Server-Prozesse aktiv; C: 60 GB frei, RAM ~9,8 GB frei. Desktop-Verknüpfung `LocalDarts.lnk` vorhanden. Wartet auf „HW2 bereit“.

### HW2 läuft (02.12.2026 ab ~17:20, „HW2 bereit“ erteilt) – Befunde laufend
- Start `tools\Start-Live501.ps1 -Live` (Log `.local/hw2/start-live-2026-12-02.log`), Server nur 127.0.0.1:8765.
- **Gestrichen (Nutzer):** B6 und C7 (Handy) – derzeit unwichtig. Hinweis: Server bindet nur localhost, Handyzugriff bräuchte LAN-Bindung (später).
- **A1/A2 AKTUELLE_HARDWARE:** Kalibrierung `calibration\2026-12-02_172728` angenommen; RMS Fit/CV S15 0,643/0,697, S16 0,552/0,696, S20 0,683/0,76 mm
  (Grenze 1,5). Dauer laut Dateizeiten: Leerbilder 17:27:28–37,6 (~9 s, 8 Bilder je Kamera à 1 s), Fit seriell S15 ~5 s, S16 ~4 s, S20 ~4 s → gesamt ~22 s.
- **Befunde UI (Pakete nach HW2):** (1) Checkliste nennt „Ampel“ – UI zeigt Textzeile „Kalibrierung gut …“ (Doku anpassen). (2) Checkliste: Service/Testmodus
  nur im Menü eines laufenden Spiels. (3) X01-Einstellungsseite zeigt oben nochmals alle Spielmodi mit vertikaler Schrift – unbrauchbar, soll weg.
  (4) **Designvorgabe Nutzer: primär vertikaler TV (Hochformat)** – bei allen UI-Paketen berücksichtigen.
- **Wunsch Nutzer:** Kalibrierung visualisieren – Live-Bilder der 3 Kameras mit überlagertem virtuellem Board (Ringe/Sektoren) zur Sichtprüfung statt nur Zahl.
  Statisch existiert je Kamera `overlay.png` im Kalibrierordner. Standbild reicht vorerst; Live-Überlagerung später besser.
- **Wünsche Nutzer (02.12., Pakete nach HW2):** (5) Leerbild-Bestätigung beim Spielstart automatisch; nur bei erkanntem Dart/Fremdkörper Meldung
  „entfernen + bestätigen“ – so viel wie möglich automatisch. (6) Kalibrier-Fit der 3 Kameras parallelisieren, falls ohne großen Aufwand.
  (7) Manuelle Feinkorrektur der Kalibrierung **nicht nötig**, solange die Automatik gut genug ist (Nutzer, 02.12.) (Eindruck: S16 Linie bei D17 ungenau; CV-Fold Sektoren 2/17/3/19 = 0,72 mm, unauffällig).
  (8) Design: primär Hochformat-TV, muss aber in allen Orientierungen/Fenstergrößen dynamisch funktionieren (responsiv).
- B1 erledigt: Spiel mit 2 Spielern, Startreihenfolge (Paket A) angepasst – funktioniert. Testmodus aktiv.
- **A4 AKTUELLE_HARDWARE (Nutzerangabe, Daten im Testmodus-Spiel der App-DB):** 6 Kontrollwürfe (2 Durchgänge), Ziele nicht getroffen, aber alle 6 Treffer
  im richtigen Segment erkannt. Exakte Nachrechnung über Bestätigungsexport nach HW2. Teil A abgeschlossen.
- **Teil B:** A4-Spiel abgebrochen, neues Spiel 501 DO 2 Spieler, Testmodus an. Nutzer wirft die Prüfmenge nur **grob in Zielrichtung** (Bereich/Draht/
  außerhalb), Ground Truth = Bestätigung. Abweichung vom Prüfplan im Bericht vermerken (Verteilung angenähert, nicht exakt).
- Durchgänge 1–10 geworfen (~Abend 02.12.), weiter mit B4 Licht.
- **B4 AKTUELLE_HARDWARE (Nutzerbeobachtung):** Raumlicht aus/an → keine Fehlbuchung; bei Licht aus Sperre „Darts entfernen oder Leerbild neu
  aufnehmen“, nach Licht an automatisch zurück zu „Dart 1 bitte werfen“. Bestanden. Befund (11, UI): Meldetext passt nicht zur Ursache
  (Lichtänderung, kein Dart) – Klartext wie „Lichtverhältnisse geändert, warte…“ prüfen.
- B1–B3: alle 20 Durchgänge geworfen (Nutzer wartete nicht nach D10/D15, da Checkliste das nicht sagte → Checkliste ergänzen). Auswertung nach HW2.
- **B5 AKTUELLE_HARDWARE – TEILWEISE / BEFUND KRITISCH (12):** Extra-Durchgang nach Prüfmenge, Dart 1 S20 gebucht + steckend; Worker 16204 um
  18:21:53 hart beendet, Neustart nach ~2 s (restarts=1). Dart 1 blieb genau einmal gebucht ✓. UI: „Board leer? Bitte alle Darts ziehen“, nach Ziehen
  **keine** Aufforderung zur Leerbild-Bestätigung; Dart 2/3 still verworfen (stderr „Dart verworfen (Rebinding, Ausfall oder Leerbild unbestätigt)“),
  `automation: aktiv`, `notice: null`. Erwartet: klarer Sperrzustand + Aufforderung (bzw. künftig automatisches Leerbild, Wunsch 5). Daten:
  `.local/hw2/live-nach-b5.json`. Klasse kritisch (Kameraverwaltung/Spielzustand) → Tests zuerst + unabhängiges Review.
  Erholung: Nutzer zog Darts, „Leerbild neu aufnehmen“ manuell → 3 Kontrolldarts wieder erkannt ✓.
- **Teil C (Nutzer, AKTUELLE_HARDWARE):** C2/C3/C8 bewusst übersprungen. C1 Count Up ✓ (Summe/Sieger korrekt). C4 Werte da (3× 29,7 FPS, 0 Aussetzer).
  C10 Monster Hunt Treffer passen. C5/C9 nicht gefunden (s. u.). Befunde/Wünsche (Pakete nach HW2):
  (13) Siegbildschirm zu unauffällig → hervorgehoben + Spielübersicht mit mehr Statistik. (14) CPU-Anzeige „Worker 124 %“ = Anteil eines Kerns
  (i3-10100, 8 Threads ≈ 16 % gesamt; Taskmanager 20–25 % gesamt) → als Systemanteil anzeigen. (15) F3.4: keine „Sicherung jetzt anlegen“ in der UI
  (nur Liste + Konsolenbefehl zum Wiederherstellen; nur GET /api/backups) – Checkliste/Spezifikation vs. Stand prüfen, Knopf ergänzen.
  (16) Profilstatistik nur über Profile verwalten → Profil wählen → „Statistik“ (versteckt bis Auswahl) – nicht auffindbar, sichtbarer machen.
  (17) Nicht-Standardmodi brauchen Kurzregel (TL;DR) auf der Einstellungsseite vor Spielstart; Monster Hunt intuitiver. (18) Browser-Zurück
  funktioniert in der App nicht (History/Routing).
- C6 Beenden ✓ (Server-Prozess Ende Code 130, alle Prozesse weg, Port frei). Teil D verschoben, Autostart zurückgestellt (E-134). **HW2 beendet.**
- Auswertung Teil B in `STATUS.md` (HW2 02.12.): 62/66 automatisch korrekt, 0 Fehlbuchungen, Latenz Median 654 ms; 73/75 `UNSICHER`.
- **Nächste Schritte:** Bericht an Nutzer im UI-Stil; Merge B nach B3/B4-Nachbesserung (E-131); Paketliste aus Befunden (1)–(18) priorisieren,
  kritisch zuerst: (12) stille Sperre nach Worker-Neustart + (5) automatisches Leerbild; Besprechung (9) „unsicher“. Codex bis 07.12. gesperrt.
- Bericht `.local/berichte/HW2-Bericht-2026-12-02.html` (Ergebnis, „unsicher“-Analyse: 42/73 `textur_unbekannt`, 15 `mehrdeutig`, 6 `drahtnah`;
  Paketvorschlag K1 → K2 → B → U-Neu-Entwurf → U-Neu+F1/V1 → R/C/X/D; Empfehlung Oberfläche neu aufbauen, Fundament behalten, Apple-HIG-Tabelle).
  **Wartet auf Nutzer:** Freigabe Paketliste, Besprechung „unsicher“ erledigt (E-135: keine Anzeige im Spiel, K2 entfällt), U-Neu ja/nein + Entwurf zuerst, danach Subagenten vs. Codex-Warten.
- **Beleg für (9) „unsicher“:** `last_detection` in derselben Datei: S20, 3 Kameras, Streuung 0,098 mm, Drahtabstand 12,8 mm → trotzdem `UNSICHER`.
- **Nach HW2 mit Nutzer besprechen (9): Logik „unsicher“** – Eindruck Nutzer: fast alle Darts als unsicher angezeigt, obwohl korrekt; auch in
  früheren Tests. Vor Besprechung aus HW2-Daten belegen (Anteil unsicher bei korrekt/falsch, Gründe), dann Schwellen/Logik überdenken (kein falsches SICHER bleibt Pflicht).
- **UI-Wunsch (10), Spielansicht minimalistisch:** zentral nur virtuelles Dartboard + aktuelle Scores, im Checkoutbereich Checkout-Vorschläge. Alles andere
  ausblenden/nur bei Bedarf (z. B. Zahlenfeld zur Eingabe entfällt, Korrektur per Klick aufs virtuelle Board). Je nach Fenstergröße derzeit überladen.
  Orientierung: Gestaltungsprinzipien von Apple-Apps, Anmutung ähnlich Autodarts (nur als Stilreferenz, nichts übernehmen).

### Arbeitsauftrag 02.12.2026 abends (E-136): K1 → F3.11 B → U-Neu-Prototyp, dann PAUSE mit Bericht + Prototyp im Browser
- Subagenten erlaubt, max. 2 parallel. Laufend: **K1** (Opus, Worktree `.local/worktrees/k1`, Branch `feature/k1-leerbild-auto`, Basis `00f96cb`;
  Auftrag inkl. Nachtrag „auch nach Neustart automatisch“) und **Prototyp** (Sonnet, `.local/prototyp-u-neu/`, nur Entwurf).
- Danach: F3.11 B (B3/B4, Opus) → je unabhängiges Review (frische Session) für K1 und B → Merge → Bericht.
- **Prototyp fertig** (Sonnet): `.local/prototyp-u-neu/index.html` (+ `screens/`), nur X01 mit Logik; Lücken im Agentenbericht (andere Modi nur Setup, Board nicht per Tastatur).
- **F3.11 B gemergt** `31d0e49` (Manager-Diff `dbc58db..003052a` B3/B4 ok, nach 2 Reviews E-100). `test_bull_off.py` 21/21 (`.local/verify-31d0e49/bull_off-4.txt`).
  Volle App-Suite folgt zusammen mit K1-Integration (allein laufen lassen).
- Manager-Testläufe: `TEMP/TMP` = Scratchpad außerhalb des Repos (in `.local` verweigert der Store „Datenstamm in Git-Repository“). Liegengeblieben:
  `.local/tmp-manager/` (eigener Fehlversuch, klein) – Löschen erst nach Nutzerfreigabe.
- **K1 fertig** (Opus `a787c0cfaa4f1d204`): `e94aa21` Tests rot, `c29c5db` Testumgebung, `a054e6a` Umsetzung (Details E-136). Agent: Vision
  4806 bestanden/106 Skip/3 xfail, UI 518/518, App 3052/6 Skip/3 rot (Edge: Training einzeln grün, Statistik-Flake bekannt, Tastatur-Test
  zeitabhängig auch ohne K1 rot). Ausgaben `.local/verify-k1/`. `merge-tree` mit `fcc5ea3` konfliktfrei.
  Unabhängiges Review läuft (Opus `a94ce0448da9660b2`, frische Session, Diffs `.local/reviews/k1-*-diff.txt`).
- **Review K1: FREIGABE** (kein blockierender Befund; gezielte Tests grün, `.local/verify-k1/review-*.txt`). **Gemergt `4a49e0e`.**
  Folgepunkte (nicht blockierend): (1) CPU bei steckendem Objekt ~30–40 % eines Kerns durch 3-s-Retry → Abstand erhöhen/Backoff;
  (2) Knopf während laufendem Auto-Versuch → alarmierender Text „Vorherige Objektprüfung läuft noch … Live-Server beenden“;
  (3) seltener Ablauf Auto-Erfolg während Nutzeraufnahme → Board bleibt UNBEKANNT bis erneute Aufnahme; (5) „Dart verworfen“ verschwindet
  aus Spielanweisung; fehlende Tests: Nutzeraufnahme bricht Auto-Versuch ab, neue Marke/`reset_visit` während Auto-Versuch.
  Vorbestehender Flake: `vision/tests/test_reference_recapture.py::test_any_capture_error_before_exchange_disables_capture_and_preserves_state[prepared_board]`
  (auch auf `fcc5ea3` 2/6 rot).
- Verifikation `4a49e0e` (App-Suite allein, `.local/verify-4a49e0e/`): 3054 bestanden, 26 rot → 23 durch zu langen TEMP-Pfad (Scratchpad;
  SQLite „unable to open database file“ in backups/export/live501_tools) – mit kurzem `TEMP=C:\Users\Darts\AppData\Local\Temp\mt` 61/61 grün;
  3 Edge-Zeitflakes (confirmation 49/49, training + keyboard einzeln wiederholt grün). Node 518/518. Lehre: TEMP immer kurz halten.
- **PAUSE (Nutzerauftrag erfüllt):** Bericht `.local/berichte/Pause-Bericht-2026-12-02.html` + Prototyp im Browser geöffnet. Keine weiteren
  Subagenten ohne neue Freigabe. Nächstes: Nutzerrückmeldung zum Prototyp → U-Neu (inkl. K1-Folgepunkte: Retry-Abstand/CPU, Knopftext, 2 Tests).

### Nachtarbeit 02.→03.12.2026 bis 9:00 (E-137): U-Neu umsetzen, Statistik erweitern
- Gestaltungsregeln `docs/DESIGN.md` (verbindlich, in CLAUDE.md verlinkt), E-137 `721f507`.
- Laufend: **U-Neu** (Opus `a08daa8a6f53c8840`, Worktree `.local/worktrees/uneu`, Branch `feature/uneu-oberflaeche`, neue UI unter eigener
  Adresse parallel zur alten; Schritte Router → Start/Kategorien → Setup → Spielansicht inkl. Pfeiltasten-Korrektur/Legs-Sets → Sieg →
  Profile-Gerüst; Ausgaben `.local/verify-uneu/`) und **STAT2** (Sonnet `a3512aeaff12a18b7`, Worktree `.local/worktrees/stat2`, Branch
  `feature/stat2-statistik`: mehr Kennzahlen, `period=`, `/api/stats/compare`, `/api/stats/h2h`, Achsen-Metadaten; `.local/verify-stat2/`).
  Beide Worktrees mit venv-Junctions (vor Entfernen `rmdir`). TEMP kurz halten (`…\Temp\un`, `…\Temp\st2`).
- Danach geplant: STAT2-UI in neuer Oberfläche (Vergleich/H2H), K1-Folgepunkte (Retry-Abstand, Knopftext, 2 Tests; kritisch → Review).
- 9:00: laufende Arbeiten abschließen, Stand sichern, Bericht `.local/berichte/`.
- Nachtplan vom Nutzer bestätigt (02.12. ~23:30): (1) STAT2 und U-Neu prüfen/mergen (STAT2 zuerst) → (2) U-Neu weiter: Profile/Statistik
  inkl. Vergleich/H2H, weitere Modi in neuer Spielansicht, Systembereich inkl. „Sicherung jetzt anlegen“, CPU-Systemanteil, Checkliste →
  (3) K1-Folgepunkte (kritisch: Tests zuerst + Review) → (4) V1 Kalibrier-Fit parallel (nur mit Gleichheitsnachweis) → (5) R, C, X, D.
  Nicht ohne Nutzer: Umschalten auf neue UI, Hardware. 08:27 Abschluss-Erinnerung (Cron, nur Session).
- **STAT2 gemergt `1b22825`** (Sonnet, Manager-Diff; Agent: App ohne Browser 2879/6 Skip, `.local/verify-stat2/app-suite.txt`; Manager:
  Statistiktests 24/24). Worktree/Branch entfernt. Details E-137-Nachtrag.
- Laufend zusätzlich: **K1b** (Opus `a39daa0711e80e34b`, Worktree `.local/worktrees/k1b`, Branch `feature/k1b-folgepunkte`, Basis `1b22825`;
  Backoff/CPU, Knopftext, Auto-Erfolg während Nutzeraufnahme, 2 fehlende Tests; kritisch → danach unabhängiges Review). U-Neu-Agent über
  STAT2-API informiert.
- **U-Neu Teil 1 gemergt `c9f155a`** (Opus `a08daa8a6f53c8840`; Manager-Diff: rein additiv, nur Route `GET /neu` + `static/neu/`; Screenshots
  gesichtet). Agent: Node 544/544, Edge 23 Dateien 263 bestanden + 1 bekannter Flake (einzeln grün), `test_neu_browser.py` 7/7,
  `.local/verify-uneu/` (+ `screens/`). Festlegungen Teil 1: Statuszeile nur bei Handlungsbedarf, `turnDetail` nie angezeigt (E-135),
  Checkout mit „Weiter“ bestätigen, Spiel→Sieg ersetzt Verlaufseintrag, Tastaturkorrektur ohne Position (Feldmitte).
- Laufend: **U-Neu Teil 2** (Opus `af33ab96332087d76`, gleicher Worktree `uneu`, Branch `feature/uneu2-oberflaeche`, Basis `c9f155a`):
  alle Modi in neuer Spielansicht, Turnier, Systembereich inkl. „Sicherung jetzt anlegen“ (F1, Tests zuerst) und CPU-Systemanteil,
  Umlaute/Teamnamen/Ghost-Legs. Ausgaben `.local/verify-uneu2/`. Abgabe spätestens 07:45.
- **U-Neu Teil 2 fertig** (Opus `af33ab96332087d76`, 7 Commits auf `feature/uneu2-oberflaeche` bis `9b5f457`): alle 27 Modi in neuer
  Spielansicht, Turnier, Systembereich (Sicherungen, Kameras lesend, Kalibrierung inkl. Prüfbild, Service, Beenden), F1
  `POST /api/backups/now` (Lock gegen Timer, Grund `manual`), CPU als Anteil am System (app+vision `process_metrics.py`).
  Agent: Node 562/562, App ohne Browser 2905 + 4 Last-Zeitgrenzen (einzeln grün), Edge 25 Dateien (bekannte Flakes einzeln grün),
  `.local/verify-uneu2/`. Offen: Kamera-Ausbullen in neuer UI, Bestätigungsmodus/Diagnose/Testspiele (Link alte UI), echte
  Live-Überlagerung (gibt es auch alt nicht). Nutzerfrage für Bericht: manuelle Sicherung vor Tagesrotation schützen?
- 5h-Limit 03:50 zurückgesetzt; K1b-Agent per Nachricht fortgesetzt. Review F1/CPU läuft (Opus `a309d5e4e4b10582e`,
  Diff `.local/reviews/uneu2-kritisch-diff.txt`). Merge U-Neu Teil 2 erst nach Freigabe.
- **Review F1/CPU: FREIGABE MIT AUFLAGEN** (Opus `a309d5e4e4b10582e`; 25+6 Tests grün, `.local/verify-uneu2/review-*.txt`). Auflage
  erfüllt: Restrisiken in PK-09 (`0c2c8b3`). **U-Neu Teil 2 gemergt `0f0b297`.** Optional später: `after_exit` auf `_run_lock` warten,
  eigene Ausnahmeklasse für Platzmangel, 503 bei reinem Rotationsfehler präzisieren.
- Laufend: **U-Neu Teil 3** (Opus `af56a57a9915c8fca`, Worktree `uneu`, Branch `feature/uneu3-oberflaeche`, Basis `0f0b297`): Kamera-
  Ausbullen, Bestätigungsmodus/Diagnose/Testspiele, Funktionsabgleich `docs/ui-funktionsabgleich.md`; Abgabe 07:40. K1b läuft weiter.
- Volle App-/Browser-Verifikation der Hauptlinie erst nach K1b-Merge (Ressourcen, E-46).
- **K1b fertig** (Opus `a39daa0711e80e34b`, `ece49c6` Tests rot, `1d61a70` live.py, `0a49f17` PK-08): Backoff 3/6/10 s mit Rücksetzen
  durch Bildänderung/Marke/Licht, Nutzeraufnahme wartet statt abzulehnen (Neustarthinweis erst ab 8 s), `_leer_binding=None` je
  Nutzerauftrag. Agent: Vision gesamt 4816/106 Skip/3 xfail, App ohne Browser 2880, Node 518; CPU-Abschätzung SIMULIERT ~15–20 %
  eines Kerns (Deckel 20 s → ~10 %). `.local/verify-k1b/`. Unabhängiges Review läuft (Opus `a92f5e427803bc69d`).
- **Review K1b: FREIGABE MIT AUFLAGEN** (Opus `a92f5e427803bc69d`, `.local/verify-k1b/review-*.txt`); Auflage (a) in DECISIONS (E-136-Nachtrag
  K1b) festgehalten, (b) bekannter Flake: `vision/tests/test_live_object_veto.py::test_v1_confirmed_request_with_steckenden_darts_blocks_weiter`
  (lastabhängig, `real_sleep`, schon vor K1b in `.local/l1/manager/vision-suite-2/3.log`). **K1b gemergt `5a5059a`**, Worktree/Branch entfernt.
- Laufend (04:20): **V1** Kalibrier-Fit parallel (Opus `a79ec8cd3f5c1606c`, Worktree `.local/worktrees/v1`, Branch `feature/v1-kalibrierung-parallel`,
  Basis `6ffbb98`; Pflicht Gleichheitsnachweis parallel==seriell; `.local/verify-v1/`; Abgabe 08:00) und U-Neu Teil 3.
- **U-Neu Teil 3 gemergt `cbd4001`** (Opus `af56a57a9915c8fca`; Manager-Diff: nur static/neu + Tests + `docs/ui-funktionsabgleich.md`).
  Agent: Node 567/567, neu-Browserdateien 7/9/12/5 + bull_off 4 + confirmation 49 grün, `.local/verify-uneu3/`.
- Laufend: **U-Neu Teil 4** (Sonnet `aa589b2b43659fa97`, Worktree `uneu`, Branch `feature/uneu4-oberflaeche`, Basis `cbd4001`: Lücken aus
  Funktionsabgleich – Ausbullen im Verlauf, 800x600, Leerbild-Vorschau im Spiel, Test-Abzeichen, Anzeigeoptionen, Avatar/Ziele,
  Heatmap/Zeiten am Spielende; Abgabe 07:45) und V1. Volle App-Suite auf `cbd4001` läuft allein (`.local/verify-cbd4001/`).
- Verifikation `cbd4001` volle App-Suite allein (TEMP kurz): **3160 bestanden, 6 Skip, 2 rot = bekannte Edge-Zeitflakes**
  (`test_keyboard_entry_browser::test_one_five_sends_s15_and_b_and_m`, `test_profile_statistics_browser::test_overview_…`),
  `.local/verify-cbd4001/full-app.txt`. Status SIMULIERT.
- **U-Neu Teil 4 gemergt `24489bf`** (Sonnet `aa589b2b43659fa97`; Manager-Diff: UI + additiv `MatchSummary.rules_version`). Agent: Node 595/595,
  neu-Browser 7/9/7/5 + neu3 11/12 (Startflake, einzeln grün), `.local/verify-uneu4/`. App ohne Browser auf `24489bf` läuft (Manager).
- Laufend (05:10): **Paket R** Regelblätter-Status (Sonnet `a51c4d73c2685bbcc`, Worktree `uneu`, Branch `feature/r-regelblaetter`; Kamera-
  Ausbullen bleibt Vorschau; `.local/verify-r/`) und V1.
- 05:34 Manager-Fix `5b81fdb`: `endstats.js` Inline-`style` → `<progress>` (App ohne Browser auf `24489bf`: 2919/1 rot genau dieser
  statische Sicherheitstest; danach static 35, Node endstats 6, neu4-Browser 7 grün). Volle Suite auf neuem Stand folgt nach R.
- **V1 fertig auf Branch** `feature/v1-kalibrierung-parallel` (`28fd707`, `ad2da11`; Opus `a79ec8cd3f5c1606c`): Fit je Kamera in
  spawn-Prozessen, Frist 120 s, `cv2.setNumThreads(1)`. Gleichheitsnachweis REPLAY (`.local/verify-v1/compare_*.txt`): HW2-Satz 4 Läufe
  seriell/parallel 40/40 Dateien gleich, Fit 14–19 s → 8–11 s; 1106-Satz gleich (Quelle ≠ wegen Metadaten). Kalibriertests 592,
  App-Kalibrierung 30, Node 6 grün. Erkennungsnah → unabhängiges Review (frische Opus-Session) vor Merge.
- **Paket R gemergt `1293670`** (Sonnet `a51c4d73c2685bbcc`, `c50e120`; Manager-Diff: nur `status` vorschau→freigegeben in 21 ModeSpecs,
  32 Regelblätter, Count-Up-Titel; Kamera-Ausbullen `bull-off-v1` bleibt Vorschau). Agent: App ohne Browser 2919/1 rot (endstats, bereits
  behoben `5b81fdb`), Node 595, Browser product/bull_off/neu4 29 grün, `.local/verify-r/`.
- Laufend (05:40): **Paket C** (Opus, Worktree `f310c`, Branch `feature/f311c-spielerzahl`, merged Hauptlinie zuerst; Abgabe 07:50,
  `.local/verify-c/`); kritisch → Review vor Merge. V1 wartet auf Vision-Gesamtlauf, dann Review.
- **Unterbrechung 05:40–12:27:** 5h-Limit (Reset 08:50) stoppte C- und V1-Agent; 9-Uhr-Bericht dadurch verspätet. V1-Vision-Gesamtlauf
  danach vollständig: **4925 bestanden, 3 Skip, 4 xfail** (`.local/verify-v1/pytest_vision_full.txt`). C-Stand: Merge Hauptlinie `2f16689`/
  `b736756`, Server `bfe7363`, neue UI `399d905`, alte UI uncommittet in Arbeit. 12:30: C-Agent fortgesetzt (Abschluss 13:45), V1-Review
  (frische Opus-Session, `.local/reviews/v1-review-claude.md`) gestartet.
- **V1 gemergt `c3b8247`** (Review frische Opus-Session `a013a207d75d5fe0e`: FREIGABE MIT AUFLAGEN, `.local/reviews/v1-review-claude.md`;
  Auflagen vom Manager umgesetzt `760a869`: stdout→stderr im Fit-Kind + Isolationstest (Gegenprobe rot ohne Fix), BELOW_NORMAL;
  live_calibration/parallel/worker 101 grün). Restrisiko: kein E2E-Test mit echten Prozessen über den Worker. Worktree `v1` noch zu entfernen.
- Nachtbericht `.local/berichte/Nachtbericht-2026-12-03.html` (12:35). C läuft (Agent `a8e7c8a1800a9851e`), danach Review + Merge + volle Suite.
- **E-138 (Nutzer, nachmittags 03.12.):** Codex wieder frei (Sol medium), keine neuen Claude-Subagenten nach C. Nächste Schritte: C abschließen
  (Agent `a8e7c8a1800a9851e`) → Codex-Review C → Tests/Merge → volle Regression → Paket „manuelle Sicherung nie automatisch löschen“ →
  Flakes untersuchen → X → D → HW3-Vorbereitung.
- Laufend: **BK1** manuelle Sicherungen schützen (Codex Sol medium, Worktree `bk1`, Branch `feature/backup-manual-protect`, Prompt
  `.local/prompts/bk1-impl-1.md`, Log `.local/reviews/bk1-impl-1.log`). Befund Manager: `manual` fehlte in `PROTECTED_REASONS` → wurde rotiert.
  Danach Codex-Review (frisch) für BK1 und C nacheinander.
- **Flake-Ursachen (Manager, `46e539e`):** (1) `test_keyboard_entry_browser::test_one_five…`: Zahlenfeld existiert vor dem ersten
  Spielstand, Tasten ohne `app.state` werden verworfen → unter Last „1“ verloren, Ergebnis S5. Testfix: auf `aria-busy=false` (erstes render) warten.
  (2) `test_profile_statistics_browser`: `#overview-profiles` klickt den bis zum Profil-Laden gesperrten `#profiles-open` → früher Klick ging still
  verloren (**kleiner Produktfehler**). Fix: `#overview-profiles` ebenfalls gesperrt bis geladen; Tests (auch profile_training, viewport_matrix) warten.
  Static 63, Node 595 grün; Edge-Läufe der 4 Dateien ausstehend (nach C, seriell).
- **BK1 gemergt `290fed6`** (Codex impl `01a23bb6-e543-76a2-9a51-6c93d99c44a0` Sol medium; Review frisch: 131 grün, Urteil KEINE FREIGABE wegen
  Rollback auf Alt-Release → Manager: Restrisiko, siehe DECISIONS E-138-Nachtrag). Worktree/Branch entfernt.
- **C fertig auf Branch** (Claude-Opus `a8e7c8a1800a9851e`, letzter Claude-Subagent nach E-138; HEAD `dc0e9e1`): App ohne Browser 2954/6 Skip,
  Node 597, Browser seriell 189/1 (neu2 Cricket „Dart 3“, einzeln 9/9), `.local/verify-c/`. Offen zur Nutzerbestätigung: **Killer ab 21 Spielern
  mit geteilten Doubles** (Manager: vorläufig beibehalten, leicht änderbar). Laufend: Codex-Review C (`.local/reviews/c-review-1.*`, Sol medium).
- Codex-Review C 1 (`01a23bc5-e242-7182-95b1-2a6e3127f1fc`): KEINE FREIGABE – alte UI kappt Plätze beim Team-/Bot-Wechsel; Killer-21+-Regel
  Selbstverlust; neue UI Cricket ≥ 5 ohne Gegner-Marks; Kompakt-Reihenfolge aus Objektschlüsseln. Manager: Killer auf 20 begrenzen (keine unbestätigte
  Regel; > 20 als Nutzerfrage). Nachbesserung Codex (frisch, Sol medium) `.local/prompts/c-fix-1.md`, Log `.local/reviews/c-fix-1.*`. Danach Review 2 (letzte Runde).
- **C gemergt `cb8b8f5`** nach Codex-Fix (`01a23bca-29c9-73a1-a747-85ff59c06df9`, 506 Py/598 Node/38 Edge) und Review 2 FREIGABE
  (`01a23bd6-e830-7581-8d1e-8c0e76583025`). Worktrees v1/f310c entfernt. Nächster Schritt: volle Regression `cb8b8f5` allein (`.local/verify-cb8b8f5/`).
- Regression `cb8b8f5` App-Suite allein: **3239 bestanden, 6 Skip, 3 rot** = Replay-/Export-Prüfsummen (linear, determinism, x01_compat). Ursache C:
  `player_order` in jedem Spielstand → Ausgabe nicht mehr byte-gleich. Manager-Fix `ffa9803`: nur ausgeben, wenn Namen JS-Ganzzahlschlüssel sind (nur
  dann ordnet JS um). 81 grün (Guards + large_lineups + purity), Node logic 33. Die zwei früheren Flakes waren in diesem Lauf grün.
  Node 598? siehe `.local/verify-cb8b8f5/node.txt`; Vision läuft. Killer-Hilfe/Regelblatt final 20 (Nutzer); manuelle Sicherungen rotieren nicht (Nutzer).
- Regression Vision `cb8b8f5` (Echtdaten `.local`, ohne LIVE501): **4913 bestanden, 14 Skip, 4 xfail**. Node 598/598. App 3239 + 3 behoben (siehe oben).
- Laufend: **Paket X** Codex Sol medium im Worktree `uneu` (Branch `feature/x-startwert` @ `c2e7b9f`), Prompt `.local/prompts/x-impl-1.md`, Log `.local/reviews/x-impl-1.*`.
  HW3-Checkliste `.local/hw3/checkliste.html` (ohne Handy, E-134).
- X impl Codex `01a23c28-f63f-7852-a24c-764ef2fe1bbd` (832 Py/601 Node/16 Edge). Review 1 `01a23c3b-dea7-74a0-8e4d-ccbde9706069`: KEINE FREIGABE –
  Bot-Zielwahl vor Eingang bei kleinen Startwerten (D20 statt D1 bei 2 DI/DO; S2 bei MI); gering: Hinweis D1 vor Eingang; Restrisiko Ghost > 3600 akzeptiert.
  Nachbesserung Codex frisch `.local/prompts/x-fix-1.md`, danach Review 2 (letzte Runde).
- X Fix Codex `x-fix-1` (Bot-Zielwahl, Hinweis vor Eingang, Ghost-Grenze dokumentiert) + Manager: Startwert 3 bei Double/Master-In+Out abgelehnt
  (einziger unbeendbarer Wert, Durchrechnung 2–100001). Review 2 `01a23c45-b5e5-7b01-9cf9-ce09c455b78c`: KEINE FREIGABE nur wegen Turnier-Anlage mit
  Startwert 3 → Manager-Fix mit Test zuerst (E-100, Reviewlimit erreicht). Merge **`a77b6a7`**. Volle App-Suite + Node laufen (`.local/verify-a77b6a7/`).
- Verifikation `a77b6a7`: App 3314 bestanden/6 Skip/6 rot → 3 Profiltests nutzten 201/777 als ungültige Startwerte (seit X gültig; jetzt 1/100002),
  Ghost-Browsertest klickte entfallenes Radio 301 (jetzt Schnellwahl), Zusammenfassung „501 Startwert“ (jetzt „501“ bzw. „Handicap“) → `45fe0c7`, `83a0a02`;
  neu2 Cricket einzeln grün (Timing, beobachten). Node 601/601. Nächstes: D1 Codex Sol medium im Worktree `.local/worktrees/d1` (`feature/d1-turnier`).
- D1 impl Codex `01a23c64-cb8a-7bd2-9eb7-be0e0e117dfe` (`7e8e81a`, `fd12e30`, `357ba5b`; Schema 5, Phasen, Gruppen, Setzliste; 887 Py/603 Node/11 Edge).
  Review 1 läuft (`.local/reviews/d1-review-1.*`).
- D1 Review 1 `01a23c77-c61b-76e0-8a8d-4bed00ef33a6`: KEINE FREIGABE – Übersicht spielt alle Partien neu ab (100 TN, 449 Partien: 9,77 s > UI-Timeout 8 s);
  Restrisiko: Backup-Verifikation prüft Turnierverweise nicht. Fix Codex frisch `.local/prompts/d1-fix-1.md`, danach Review 2 (letzte).
- D1 Fix Codex `01a23c7e-7d1c-7c22-acfb-15831f39d06e` (`e911a7e`..`5d1e57a`; Übersicht 9,6 s → 0,04 s warm; Backup prüft Verweise).
  Review 2 `01a23c85-71cb-7861-a480-cc6842af5922` durch **Codex-5h-Limit bis 17:43** unterbrochen (Teilergebnisse: Lebenszyklus-Proben bestanden; kalter
  Cache 100 TN: UI-Abbruch 8 s, Cache nach 23 s gefüllt, Retries dann 1,2 s). Nach 17:43 dieselbe Session fortsetzen (`codex exec resume`).
  Währenddessen volle App-Suite auf `feature/d1-turnier` (`.local/verify-d1-fix/`).
- **E-139 (Nutzer 17:40):** Grenzen 20 Spieler/Partie, 32 Turnierteilnehmer. Umsetzung per Codex nach D1-Review 2 auf `feature/d1-turnier`
  (dort auch 2 veraltete Tests anpassen: v1-DB-Test muss `tournament_phase_*` droppen; `bull-off` max).
- D1 Review 2 (fortgesetzt nach Limit): **FREIGABE** (362 bestanden/4 Skip). App-Suite `feature/d1-turnier`: 3344/6 Skip/2 rot (veraltete Tests, s. o.),
  Node 603. Merge erst mit Grenzen-Paket. Nutzer erwägt 16 statt 20/32 (Frage offen 17:50; Killer 16 oder 20?) → Prompt `.local/prompts/lim-impl-1.md`
  vor Start anpassen.
- **D1 gemergt `8fa9092`** (inkl. Testanpassung v1-DB/Ausbullen). Edge Turnierbaukasten grün. Worktree `d1` bleibt für Grenzen-Paket bis Nutzerantwort.
- **E-139 final (Nutzer 17:55): 16 überall** (Partie inkl. Killer, Turnier), mehrere Boards verworfen. Codex Grenzen-Paket in Worktree `lim`
  (`feature/grenzen-16`), Prompt `.local/prompts/lim-impl-1.md`. Danach D1+ → D2 Swiss → D3 Double Elimination.
- Grenzen 16 Codex `01a23cd0-0d90-7900-bba4-99340ac35a30` (`e5c2644`, Manager-Diff: nur Grenzwerte/Texte, Phasen-ID-Schritt unverändert) gemergt.
  Messung 16 TN/120 Gruppenspiele: kalt 4,5 s, warm 21 ms (SIMULIERT). 1067 Py/603 Node/11 Edge. Volle App-Suite läuft (`.local/verify-lim/`).
  Bericht `.local/berichte/Zwischenbericht-2026-12-03-abend.html`. Nächstes: D1+ (inkl. Gruppengröße, Nutzer).
- D1+ impl Codex `01a23cf2-663a-7d02-951b-fa6eeff333cb` (Punkte 1–4: Empfehlungen, Snake, Erklärungen, Platz 3, Abschlusstabelle, Aufgabe/Nichtantritt;
  Schema 6). Offen: Anwurf je Partie, Vorlagen → D1+b. Review 1 läuft.
- D1+ Review 1 `01a23d03-9a64-7a82-a0b5-d6f9ddda8721`: **FREIGABE** (gering: Regeltext Aufgabe bei Serie → Manager korrigiert). Merge **`4494271`**.
  Volle App-Suite läuft (`.local/verify-d1plus/`). Nächstes: D1+b (Anwurf je Partie, Vorlagen), dann D2.
- Verifikation D1+: App 3371/6 Skip/1 rot (v1-DB-Simulation kannte Schema-6-Tabelle nicht → generisch `tournament%`, `0d48178`), Node 604. Lehre: bei
  Schemaänderung `tests/test_confirmation_api.py` in den Codex-Testumfang. Laufend: D1+b Codex (`feature/d1plusb`, `.local/worktrees/d1pb`).
- D1+b impl `01a23d22-a696-7150-91be-bb164a1fc9ea`, Review `01a23d2f-6556-7441-ba3c-3c44703456e6` **FREIGABE**; Merge (Anwurf je Partie, Vorlagen in
  `schema_meta` mit Präfix). Restrisiken (niedrig): Vorlage mit Gruppen-Empfehlung + abweichender Weiterkommenden-Zahl braucht manuelle Korrektur;
  Kamera-Ausbullen-Zuordnung im Browserspeicher. Volle Suite nach D2 (gemeinsam). Laufend: D2 Swiss Codex (`feature/d2-swiss`, `.local/worktrees/d2`).
- D2 impl `01a23d32-9c0d-7d60-9285-95fe9c5dff0e` (`40092e3`..`3238060`; Swiss, Schema 6 bleibt; 571 Py/606 Node/6 Edge). Review 1 läuft.
- D2 Review `01a23d3f-a758-76e1-8e19-96f15dd4b3c2` **FREIGABE** (2 niedrig → in D3-Auftrag). Merge. Laufend: D3 Codex (`feature/d3-double`, `.local/worktrees/d3`).
- Verifikation D1+b+D2: App 3421/6 Skip/1 rot (neu2 Cricket, erster Seitenaufruf der Datei >10 s unter Volllast; 2. Auftreten → Wartezeit 30 s), Node 606.
  Laufend: D3 Codex.
- D3 impl `01a23d5d-9388-7dc0-bf0f-82467ecde302` (`f8ff364`..`f70d845`; Double Elimination + D2-Reste). Review 1 läuft.
- D3 Review `01a23d67-9ca9-7f33-92df-93e6ab316d9f` **FREIGABE** (2 niedrig → im Caller-Auftrag). Merge. **D-Turnier komplett.** Laufend: F3.12a Punkteansage
  Codex (`feature/caller`, `.local/worktrees/snd`). Volle Suite nach Caller.
- F3.12a Caller Codex `01a23d6b-1177-7ba0-8f56-69f28df7710b` (`476b9e5`, D3-Reste `24c09e4`, `a498eaa`), Manager-Diff (nur lokale Stimmen, kein Netz,
  Audio optional mit try/catch), Merge. Volle App-Suite + Node läuft (`.local/verify-caller/`). Nächstes: F3.12b Elo.
- Verifikation `48c5369` (D3 + Caller): **App 3452 bestanden/6 Skip/0 rot, Node 611/611.** Laufend: F3.12b Elo + Handicap-Vorschlag Codex (`feature/elo`).
- F3.12b Elo + Handicap-Vorschlag Codex `01a23d92-4c75-75a2-8187-6c8eb88e44d5` (`a46f52d`, `99fa0f5`), Manager-Fix: Stärkster behält Startwert
  (vorher auf Zehner gerundet, 501→500), kein Vorschlag unter Startwert 10; Elo/Handicap/neu-Browser 20/20, Node 614. Merge.
  Zwischenbericht 22 Uhr: `.local/berichte/Zwischenbericht-2026-12-03-22uhr.html`. Nächstes: F3.12c Meilensteine, dann MODE-008.
  Laufend: F3.12c Meilensteine Codex (`feature/milestones`, `.local/worktrees/ms`).
- 21:38 Codex-5h-Limit (Meilensteine-Session `01a23da0-b292-7813-9d4e-20ca8ea0e1d6`, noch nichts geändert) bis 22:46 → dann `resume`. Inzwischen volle App-Suite mit Elo (`.local/verify-elo/`).
- Verifikation `95339b9`+ (Elo): **App 3465 bestanden/6 Skip/0 rot, Node 614/614.**
- F3.12c Meilensteine Codex `01a23da0-b292-7813-9d4e-20ca8ea0e1d6` (nach 5h-Limit resume 22:47; `08bd7d7`..`0cc1f5f`), Manager-Diff + Messung
  live() warm 20 ms bei 16×1000 Partien, Merge `d833a0b`. E-141: MODE-008 per Regelblatt-Entwürfen erfüllt. Nächstes: Gesamtprüfung (App, Node,
  Vision mit Echtdaten/LIVE501, seriell).
- Gesamtprüfung `7fe15b3`: App 3486/6 Skip/0 rot, Node 621/621. Vision-Lauf 1 durch Speicherschutz abgebrochen (00:0x, Stelle unbekannt) → einmal allein mit -v neu (`.local/verify-gesamt/vision2.txt`).
- **Gesamtprüfung `7fe15b3` abgeschlossen (SIMULIERT/REPLAY, keine Hardware):** App 3486 bestanden/6 Skip/0 rot, Node 621/621, Vision mit Echtdaten
  (LOCALDARTS_TEST_DATA, LIVE501) 4926 bestanden/3 Skip/4 xfail/0 rot (2. Lauf allein; 1. Lauf Speicherschutz-Abbruch). Belege `.local/verify-gesamt/`.
- Restrisiken (dokumentiert, nicht blockierend): Ghost nur bis Startwert 3600; Turnier-Übersicht kalt bei 16 Teilnehmern ~4,5 s (warm 21 ms);
  Vorlagen mit Gruppen-Empfehlung ggf. manuell korrigieren; Kamera-Ausbullen-Zuordnung im Browserspeicher; BK1-Schutz fehlt bei Rücksprung auf
  Version vor BK1; Punkteansage EN braucht englische Windows-Stimme am Dell; Meilenstein-Live-Abfrage ~20 ms/Dart bei 1000 Partien.
- **Autonom offen: nichts.** Wartet auf Nutzer: HW3-Termin („HW3 bereit“), danach Umschalten `/`→`/neu`, Autostart/Update am Dell; Auswahl
  Vorschläge und MODE-008-Umsetzung (E-141); Löschfreigabe Restordner `.local/tmp-manager/`, `.local/worktrees/{uneu,f310c,d1p,d1pb,d2,d3,snd,elo,ms}`.
- 04.12. Nutzer: **HW3 heute ca. 19:00** (Checkliste `.local/hw3/checkliste.html`). Arcade-Regelvorschläge zur Entscheidung:
  `.local/berichte/Arcade-Regelvorschlaege.html` (aus `docs/regeln/arcade-entwuerfe.md`); Nutzer entscheidet danach über Umsetzung.
- 04.12. E-142: Arcade-Modi freigegeben. Laufend A1 Bingo+Golf Codex (`feature/a1-bingo-golf`, `.local/worktrees/a1`); danach A2 Schatzsuche+Weltraum, A3 Schiffe. HW3 19:00.
- E-143: `/`→neue UI vor HW3 (Paket SW, Prompt `.local/prompts/sw-impl-1.md`, startet direkt nach A1-Implementierung, vor A1-Review); danach volle App-Suite. Später S1/R1/N1.
- A1 impl `01a240c4-7611-7820-ac19-af16b74f1b30` (`a2433c0`..`65c3454`, 382 Py/621 Node/5 Edge). Review nach SW. Laufend: SW Codex.
- SW Codex `01a240ce-e30a-78e2-a309-a1412c794f6c` (`29786ea`, `6803ccb`; 245 Edge seriell, 621 Node), Manager-Diff, Merge. Volle App-Suite läuft (`.local/verify-sw/`), danach A1-Review.
- Verifikation `d612aab` (SW): **App 3494/6 Skip/0 rot, Node 621/621.** HW3-bereit. Laufend: A1-Review.
- A1 Review 1 `01a24102-5e25-7e63-99b4-f525dcea1408`: NICHT FREIGEGEBEN (Golf-Stechen ohne Limit). Fix per resume A1-Session; Regel: max. 3 Stechrunden, danach Erster der Gleichplatzierten in Wurfreihenfolge (gemeinsame Gleichstandsregel).
- A1 Fix (resume, `e6ec6ba`, `57c1468`), Review 2 `01a24107-5132-7692-bcfa-6e010b7d0912`: Fixes bestätigt; Befund „Golf-Positionskorrektur
  nach Spielende wechselt Sieger ohne Neubestätigung“ → Manager-Entscheidung (E-100, Reviewlimit): gleiches Verhalten wie freigegebenes
  Monster Hunt, in `golf.md` dokumentiert (kein Eingriff in gemeinsames `state.py`). Merge `178dbaf`. Laufend: A2 Schatzsuche+Weltraum Codex.
- A2 impl `01a2410a-1fe7-7e13-a83c-e8d2f8bfc83f` (`00035cd`..`244b0d0`; 347+107 Py/624 Node/2 Edge; Bestenliste entfällt). Review 1 läuft.
- A2 Review `01a24117-b40f-7e11-8c5f-21b28736fd51` **FREIGABE** (Rest: Ergebnisseite nach Neustart „Darts korrigieren“ → in A3-Auftrag). Merge.
  Laufend: A3 Schiffe versenken Codex (`feature/a3-schiffe`). Volle App-Suite vor HW3 nach A3 bzw. spätestens 17:30.
- A3 impl `01a2411b-172f-77f1-850c-d37769ed8777` (`d21f483`..`3c50db4`; 540 Py/627 Node/5 Edge). Review 1 läuft.
- A3 Review `01a24127-f9e1-7743-9c1a-0461814f5908` **FREIGABE** (Rest gering: „Darts korrigieren“ bei älteren Partien derselben Sitzung sichtbar, Server lehnt begründet ab). Merge. MODE-008 als spielbare Vorschau erfüllt. Volle App-Suite läuft (`.local/verify-arcade/`); danach S1.
- Verifikation `d087949`+: App 3618/6 Skip/2 rot (A1-Browsertest öffnete `/` statt `/alt`, vor SW geschrieben) → korrigiert, Datei 5/5; Node 627/627. Laufend: S1 Selbsttest Codex.
- S1 Codex `01a2414a-3402-7f23-b237-f19205392a82` (`af1701e`; /api/selftest lesend, 8 ms; 82 Py/630 Node/11 Edge), Manager-Diff, Merge. Restrisiko: kurz nach Start gelb „noch keine Sicherung gemeldet“ bis Start-Tick. Laufend: R1 Revanche Codex.
- R1 impl `01a24151-bc2b-7431-bfb3-9f56194eb689` (`1a9fe33`..`f06eb7f`; 451 Py/630 Node/12 Edge). Review 1 läuft.
- R1 Review `01a2415b-4f89-79d0-a762-f89cf9d9b54d` **FREIGABE** (Rest mittel: nach Serverneustart öffnet erneuter Revanche-Tipp die gespeicherte
  Partie ohne Sitzung → 409 `resume_required`, Wiederaufnahme über „Spiel fortsetzen“ funktioniert). Merge `11bb37f`. Laufend: N1 Netzsicherung Codex;
  danach volle App-Suite vor HW3.
- N1 Codex `01a2415e-bf24-7653-99f8-e34b4de7a480`: 5h-Limit 15:11 bis 17:15 (1 Commit `bb4f7e0` Tests, Rest uncommittet im Worktree n1x) → danach resume. Zwischenzeit: volle App-Suite auf `11bb37f`+ (`.local/verify-r1/`).
- Verifikation `11bb37f`+: App 3649/6 Skip/1 rot (Flake Turnierseite noch nicht gerendert, einzeln grün; Wartebedingung ergänzt), Node 630/630 (`.local/verify-r1/`). Hauptlinie bereit für HW3.
- N1 impl fortgesetzt (`bb4f7e0`..`8d5bb5d`; 158 Py/631 Node/6 Edge), Manager-Diff unauffällig (nur mkdir/`xb`). Review 1 läuft.
- N1 Review 1 `01a241db-7c3e-7e50-9b76-1c8676877d12`: KEINE FREIGABE (Marker vor Inhalt sichtbar; Kopie ohne Zeitlimit blockiert POST/Sperre). Mittel: Quellhandle vs. Rotation; TOCTOU-Junctiontausch → Restrisiko (lokaler Angreifer nötig). Fix-Runde per resume.
- N1 Fix `1b46b45`..`c313dd2` (176 Py/631 Node/7 Edge). Review 2 läuft (letzte Runde nach E-100).
- N1 Review 2 `01a241e4-f004-7870-af6d-efebdc4c946e`: KEINE FREIGABE. Manager-Gewichtung (E-96/E-100, keine 3. Review): TOCTOU-Junctiontausch
  nur mit lokalem Angreifer zur Laufzeit → Restrisiko; Probe legt Ordner nach Timeout noch an → harmlos (Neuanlage erlaubt); fsync-Fehler nach
  vollständigem Marker → Daten vollständig, Restrisiko. Zu beheben (Codex, reduziert, danach Manager-Diff): hängende Kopie blockiert Rotation/
  Klicks unbegrenzt; Überschneidungsprüfung vor Zielanlage.
- N1 Fix 2 (`be9dccf`..`3dddfb5`: 600-s-Stillstandswächter, Rotation schont nur Quellgeneration, Überschneidungsprüfung vorher) per Manager-Diff
  angenommen, Merge `bcc28b2`. Gezielt nach Merge: 186 bestanden/4 Skip (Backup, Netz, System-Browser, Selftest), Node 631/631. Restrisiken
  (Junction-TOCTOU, Ordneranlage nach Probe-Timeout, fsync nach Marker) im Code kommentiert. Echtlauf auf Z: nur durch Nutzerklick.
  **F3.13 vollständig.** Nächstes: HW3 (nach „HW3 bereit“), danach Golf-Feedback, ggf. volle Suite nach N1 außerhalb HW3.
- Verifikation `bcc28b2`: App 3686/6 Skip/1 rot (`test_neu2_browser.py::test_cricket_setup_marks_and_win` Zeitüberschreitung Dart 2, bekannter Volllast-Flake, Datei allein 9/9) (`.local/verify-n1/`). Offen: Flake-Ursache nach HW3 an Codex. Warten auf „HW3 bereit“.
- Flake-Ursache (Codex `01a2420f-9fec-71a2-96df-645635539f59`): echter UI-Fehler – zweiter Tastendruck während ausstehender POST-Antwort verworfen; Fix `9f8af0c` puffert Tastatureingaben (Edge 5×9/9, Node 633). Review 1 läuft.
- Flake-Fix Review 1 `01a24217-0c3c-78c3-97e3-d6ddbd996e28`: KEINE FREIGABE (Puffer sendet nach Undo/Korrektur, WS-Reconnect, 503 bei Weiter). Fixrunde: eine Regel – gepufferter Dart nur, wenn seit eigener Antwort keine fremde Änderung (Revision) und kein anderer Befehl; Branch nicht gemergt, Hauptlinie für HW3 unverändert.
- Flake-Fix Runde 1 `b43c0f0` (Node 641, Edge 3×9/9). Review 2 läuft (letzte Runde).
- **E-144 Kontosperre:** Edge-Browsertests gesperrt (`LOCALDARTS_ALLOW_CHROMIUM`), globale Regeln + Hook angelegt. Laufend: BT1 Firefox-Harness
  (Codex). Branch `fix/neu2-flake` verworfen (Nutzer: Doppeleingabe unrealistisch), bleibt ungemergt.
- BT1 Firefox-Harness Codex gestartet 18:45 (`feature/bt1-firefox`, Prompt `.local/prompts/bt1-impl-1.md`).
- 04.12. 19:00 Zwischenbericht mit Git-Übersicht `.local/berichte/Zwischenbericht-2026-12-04-abend.html`; Workflow-Doku projektunabhängig unter `C:\Users\Darts\Projects\DevWorkflow\` (nicht im Repo). `grenzen-16` entfernt.
- Nächster Schritt nach BT1 (E-145): voller App-Lauf allein mit `--durations=0` → Laufzeitanalyse + Bericht, danach ggf. Paket T1.
- 19:30 BT1 impl fertig `0176736` (Firefox 327 bestanden/2 Skip Touch-pointer:coarse, kein msedge); Review 1 gestartet.
- 19:30 BT1 Review 1 `01a2424e` FREIGABE. Zwei Test-Restpunkte in `test_correction_browser.py` (Abdeckung „gesendet, Antwort offen“; feste 450 ms) per resume `01a24227` nachgebessert → danach Manager-Diff, Merge, voller Lauf mit `--durations=0` (E-145). Restrisiko: Firefox bleibt bei hartem pytest-Abbruch evtl. offen.
- 2806bcd BT1 gemergt (Worktree-Restordner bt1 bleibt, nicht leer). Voller App-Lauf mit --durations=0 gestartet → .local/verify-bt1/.
- 20:10 Voller App-Lauf nach BT1 (Firefox, allein): 3684 bestanden/8 Skip/1 Flake in 24:53 (vorher Edge 31–33 min), Beleg `.local/verify-bt1/`. Flake Lupenbeschriftung behoben `0394a56` (Datei 56/56). Laufzeitbericht `.local/berichte/Testlaufzeit-2026-12-04.html` (E-145): Vorschlag Kernlauf `-m "not browser"` im Alltag; Paket T1 (Server je Datei, gesteuerte Uhr Bestätigungstests) wartet auf Nutzer. Worktree-Restordner `bt1` nicht leer (bleibt).
- 20:25 E-146 (Testumfang); T1 Codex gestartet (`feature/t1-testlaufzeit`, Worktree tl1, Prompt `.local/prompts/tl1-impl-1.md`). HW3-Checkliste um Teil F ergänzt (`.local/hw3/checkliste.html`, alte Fassung daneben).
- 20:30 Nutzer: HW3 verschoben auf 05.12. oder 06.12. (Sonntag); weiterhin erst nach „HW3 bereit“.
- 20:50 T1 impl `01a2427a` fertig (`160279b..55f75a3`; Browser 937→455 s, Bestätigung 288→132 s, Zählung 3693/329 gleich). Review 1 gestartet.
- 20:55 Codex 5h-Limit bis 22:17 (Review-Session `01a24298` nach Sammlung abgebrochen, ohne Urteil). Wartezeit: voller Lauf auf T1-Branch → `.local/verify-tl1/`; danach Review per resume.
- 21:05 T1 voller Lauf (Branch, allein): 3685 bestanden/8 Skip/0 rot in 17:09 (vorher 24:53), `.local/verify-tl1/`. Review-Fortsetzung nach 22:17.
- 22:20 T1 Review `01a24298` (Fortsetzung) FREIGABE; Restrisiko MITTEL/selten: scheitert ein Vorrat-Server beim Start, scheitern
  auch folgende Server-Fixtures (laut, kein falsches Grün) → nicht behoben (E-96). **T1 gemergt `df41468`**, Worktree/Branch
  entfernt. Kernlauf nach Merge 3358 bestanden/6 Skip/0 rot in 9:23 (`.local/verify-df41468/`). Nächstes: HW3 (05./06.12., nach „HW3 bereit“, vorher volle Suite allein).
- 05.12. 15:30 Speicher-/Sicherungsprüfung (nur Plan): C: frei 29,3 GB, Temp wieder 68,7 GB. Bericht `docs/analysen/speicher-bereinigung-2026-12-05.md` (Empfehlung ≈ 82 GB Löschung). Delta-Sicherung auf Z: vorbereitet (`.local/backup-2026-12-05/Backup-Delta.ps1`, Plan 35 800 Dateien/2,0 GB). **Löschen und Sicherung warten auf Nutzerfreigabe.**
- 05.12. 16:30 Delta-Sicherung Z: `CustomDartSoftware_delta_2026-12-05_153748` (35 811 Dateien/2,02 GB, geprüft) erstellt; Gruppen 1, 2, 3, 4a gelöscht → C: frei 107,9 GB. Reste mit Zugriffsverweigerung (Codex-Sandbox): Temp 2,05 GB, 36 Worktree-Restordner 228 MB. Details `docs/analysen/speicher-bereinigung-2026-12-05.md`.
- 06.12. 16:40 HW3-Vorbereitung: Commit `64382af`; volle Suite seriell (App → Node → Vision Echtdaten) läuft im Hintergrund → `.local/verify-hw3/`
  (`status.txt`), ETA ≈ 18:05. E-147: Autostart endgültig verworfen (kein Eintrag vorhanden, geprüft); Desktop-Verknüpfung `LocalDarts.lnk`
  angelegt (öffnet Standardbrowser = Edge, normales Nutzerprofil). Checkliste `.local/hw3/checkliste.html` dem Nutzer in Firefox geöffnet.
- 06.12. 17:25 Lauf 1 ungültig: `%TEMP%\pytest-of-Darts` (angelegt 06.12. 03:12) verweigert Zugriff → 2328 Setup-Fehler App/Vision
  (Infrastruktur, kein Codefehler; Belege `lauf1-*.txt`). Neustart mit `TEMP=%LOCALAPPDATA%\Temp\ld-hw3`, ETA ≈ 18:45.
  Git-Bericht `.local/berichte/Git-Pushstatus-2026-12-06.html`: letzter Push 20.10.; Empfehlung nach HW3 Fast-Forward `main` + Tag + Push (Nutzerfreigabe).
- 06.12. 18:43 **Volle Suite auf `0de06e3` grün** (SIMULIERT/REPLAY, allein, seriell): App 3685/8 Skip/0 rot (17:25 min, Firefox), Node 631/631,
  Vision mit Echtdaten 4926/3 Skip/4 xfail/0 rot (60 min). Belege `.local/verify-hw3/`. Temp `ld-hw3` (7,5 GB) gelöscht (E-148).
  **HW3-bereit** – wartet auf „HW3 bereit“. Nach HW3 ohne kritischen Befund: FF `main` + Tag `hw3-2026-12-06` + Push (Nutzerfreigabe).
- 06.12. 18:59 Nutzer: **„HW3 bereit“** – Kamerazugriff freigegeben. Kein Live-Server lief (Port 8765 frei); Checkliste geöffnet, Start per Desktop-Verknüpfung durch Nutzer.
- 06.12. 20:35 **HW3 beendet** (A, B, D; C1 hängt, C3/E/F → HW4). Befunde: H1 Teilentnahme nach Surround ohne Auto-Leerbild, H2 V1-Parallelfit
  hängt live, H3 falscher „nachtragen“-Hinweis nach Worker-Neustart (Doppelbuchungsgefahr), H4 beendetes Spiel bleibt gebunden; UI U1–U7.
  Plan `docs/pakete/HW3-nacharbeit.md` (TASKS HW3-N), Bericht `.local/berichte/HW3-Bericht-2026-12-06.html`, Rohnotizen `.local/hw3/feedback-A.md`.
  Live-Server läuft noch (Nutzer beendet). Wartet auf Nutzer: Freigabe Nacharbeit, Push Feature-Branch, Details Punkteansage (U7). `main` erst nach HW4.
- 06.12. 21:00 E-149: Feature-Branch gepusht (`origin/feature/mvp-auto-x01`). HW3-N per Claude-Subagenten (Codex-Limit): Paket A (H2, H3, H4) Opus-Subagent
  `aa996933c71d62b0e` im Worktree `.local/worktrees/hw3a` (`feature/hw3n-a`), danach frischer Opus-Review, dann H1 (Opus), dann U2/U3/U7a, U1/U4/U5/U6 (Sonnet).
  U7: „8.“ → Ordinalaussprache (caller.js `${points}.`); Stimme robotisch (nur Hedda/Katja/Stefan) → U7b Offline-Neuralstimme = Nutzerentscheidung.
- 06.12. Paket A fertig (Opus): `5c21bd5` H2, `6f85140` H3, `dfaf685` H4; Kern 3370/6/0, Node 639, Vision calib 511. Review Opus `aff4cd92b521b9b65` läuft. Restrisiko H2: echter Startpfad erst HW4.
- 06.12. Review A `aff4cd92b521b9b65` FREIGABE (Restrisiko: neuer Wurf in geschützter Aufnahme heißt auch „Steckender Dart ignoriert“ → HW4 beobachten; H2 ohne Fortschritt je Kamera/echten Startpfad-Test). Merge `2e034f3`, Worktree/Branch entfernt. Start H1 Worktree hw3b.
- 06.12. H1 fertig (Opus `a3c8fb0c3c39bb2cd`): `d353229` auf feature/hw3n-b; machine.removal_residue + Auto-Versuch trigger=entnahme nach 5 s Ruhe, Veto Pflicht; Vision 4942/3/4xf/0, Kern 3371/0, Node 639; Replay 621 Captures 0 Fehlannahmen (REPLAY synthetisch). Restrisiko Dart > 170 mm (Veto-Grenze). Review läuft; parallel U2/U3/U7a (Sonnet) in hw3u. E-151: nur relevante Tests je Paket.
- 06.12. Review H1 `a59383e46d22f762e` FREIGABE; Merge, Worktree hw3b entfernt (nur ignorierte .local-Dateien darin). Restrisiko (mittel, selten): beim Ziehen mitbewegter Dart im Surround >170 mm → vorzeitiges LEER/TAKEOUT, keine Fehlbuchung; Vorschlag _note_unexplained im Entnahmezweig → nach HW4. Fehlender Bridge-Test Schutz+trigger=entnahme nachreichen. test_live_object_veto 2 Last-Flakes (einzeln grün).
- 06.12. Globaler Kompaktierungs-Hook (Nutzerauftrag): ~/.claude/hooks/context_guard_global.py, in ~/.claude/settings.json (Sicherung .bak-20261206); überspringt Projekte mit eigenem context_guard.py. Parallel 2. UI-Paket U1/U4/U5/U6 (Sonnet) in hw3v gestartet.
- 06.12. U2/U3/U7a (Sonnet `a0b8ad2b5fc5f0c8d`): `804b1a9`, `99027cc`; Node 644, 11 Firefox-Dateien grün; Testerwartungen Pfeiltaste=Segment → Position umgestellt (neu, battleship, a2_arcade). Manager-Diff ok, gemergt, Worktree entfernt. Restrisiko: Lupe am Hochkant-TV ungeprüft.
- 06.12. U1/U4/U5/U6 (Sonnet `a1d90ea3a575a5ee3`) gemergt `95e1050` (Importkonflikt game.js vom Manager gelöst), Node 647/647; Worktree entfernt. Volle Suite läuft (`.local/verify-hw3n/`).
- 07.12. Volle Suite auf `382d1ce` (.local/verify-hw3n): Vision 4942/3/4xf/0 (1:05 h), Node 647/647, App 3706/7 skip/2 rot → test_real_database_replay: Orakel nur X01, Datenstamm enthält seit HW3 andere Modi (Testumfang korrigiert `9f54466`, 25 grün); test_milestones_browser: Last/Parallel-Firefox einer anderen Session, einzeln 4/4 grün. Temp gelöscht. Push feature-Branch; main erst nach HW4.
- 07.12. Nutzer: HW4 Dienstag 08.12. abends (C-Rest, E, F, H1–H4 wiederholen, UI-Sichtprüfung TV). Checkliste vorher bereitstellen.
- 11.12. Nutzer: `main` = `d6c0e5c` gepusht und Repo öffentlich war gewollt (E-152). **HW4 heute abend** (für den 08.12. liegt kein HW4-Nachweis vor). Vorbereitet:
  Testblatt `docs/pakete/HW4-testsitzung.md`, Checkliste `.local/hw4/checkliste.html` (28 Punkte, Erzeuger `build.py` daneben), Snapshot
  `LocalDartsData\snapshots\live501-app-vor-hw4-2026-12-11` + `.sha256` (274 Dateien, DB integrity ok). App+Node auf `d6c0e5c` grün: App 3708/7 Skip/0 rot (18:15 min), Node 647/647 (`.local/verify-hw4/`)
  (Vision nicht wiederholt: Code seit `382d1ce` unverändert). Kamera erst nach „HW4 bereit“. N1-Echtlauf auf Z: war bereits in HW3 erfolgreich (D1).
- 11.12. 17:58 Nutzer: **HW4 bereit** (Lichtring an, Darts bereit) – Kamerazugriff freigegeben. `git fetch`: GitHub hat nichts Neueres (`main` = `origin/main` =
  `d6c0e5c`, lokal 2 Doku-Commits voraus). Port 8765 frei, keine eigenen Testläufe. README auf `main` ist bewusst für Portfolio/CV angepasst → nicht ohne
  Auftrag ändern. Offene Punkte (H1-Rest, Piper, PRIV-002, Driftanzeige, CAL-006, Board-Überlagerung, TASKS/Abdeckung veraltet) in den HW4-Bericht aufnehmen.
- 11.12. 19:31 **HW4 bestanden** (A–F; F4 optional ausgelassen), E-153. 114 Darts automatisch, 0 Feldkorrekturen, 0 Kameraausfälle. Neue Kalibrierung
  `2026-12-11_180847` aktiv (Rückweg `2026-12-02_172728`). Am Board weiter nicht belegt: H1-Automatikversuch (nie ausgelöst), D25, Elo-/Handicap-Verlauf.
  17 Befunde/Wünsche K1–K17: Rohnotizen `.local/hw4/feedback.md`, Bericht `.local/berichte/HW4-Bericht-2026-12-11.html` (Paketvorschlag 1–8, Turnierbaum A/B).
  Live-Server über `/api/shutdown` beendet und Firefox geschlossen (Nutzerauftrag), DB integrity ok. **Wartet auf Besprechung mit dem Nutzer**, danach HW4-N per Codex.
- 11.12. Nutzer: Besprechung erledigt, **HW4-N freigegeben (E-154)**. Spezifikation `docs/pakete/HW4-nacharbeit.md`. Start Paket 1 per Codex (Sol medium)
  im Worktree `.local/worktrees/hw4a` (`feature/hw4n-1`), Prompt `.local/prompts/hw4n1-impl-1.md`, Ausgabe `.local/hw4n/`.
- 11.12. HW4-N 1 gemergt `b258fa2` (Codex `01a2666e`; Manager-Diff + Node 648/648, Bridge/Cricket/Modi 527, Firefox 46 grün). Restrisiko: zwei Touch-Fälle
  nicht automatisierbar (Firefox ohne `pointer: coarse`). Worktree hw4a entfernt. Start Paket 2 (Worktree hw4b, `feature/hw4n-2`, Prompt `hw4n2-impl-1.md`).
  Nutzer lädt weitere Windows-Stimmen (Sprachausgabe) nach.
- 11.12. HW4-N 2 gemergt `ee6f75f` (Codex `01a2667e`; `/api/match-setup` mit Server-Start-ID, „Kein Limit“ für Cricket ohne neue Regelversion).
  Manager: veralteten Turniertest an HW4-N 1 angeglichen (Zurück → Turnierliste, `cd60a2c`). Node 650, Server/Modi 804, Firefox+Alt-UI 91 grün.
  Start Paket 3 (kritisch; Worktree hw4c, `feature/hw4n-3`, Codex Sol high, Prompt `hw4n3-impl-1.md`, Log `.local/hw4n/p3-impl.log`); danach Review in frischer Session.
- 11.12. HW4-N 3 abgeschlossen `7f39040` mit **E-155**: Korrektur nach zwei negativen Reviews verworfen (H1-Rückfall), nur Tests übernommen
  (Bridge visit_guard + trigger=entnahme; Kipp-Fälle strict xfail). Vision h1 12+2xfail, Bridge 77 grün. Codex-Sessions: Impl `01a2668f`,
  Reviews `01a266b2`, `01a266dc`. Branch `feature/hw4n-3` bleibt (verworfen). Nutzer: über Nacht weiterarbeiten. Start Paket 4 (Worktree hw4d).
- 11.12. HW4-N 4 gemergt `b788402` (Codex `01a266e7`; Kürzel/Herkunft, Entwurf A für SE/DE, Linien-Schalter, Ausblenden über schema_meta-Kennzeichen,
  Trigger unverändert). Manager-Diff + Node 656, Turnier/Backup/Store 300, Firefox Turnier 18 grün. Offen: Sichtprüfung am Hochkant-TV (Boardtest).
  Reste `.local/worktrees/hw4c`, `hw4d` (Permission denied beim Entfernen, nicht mehr registriert) – nicht löschen ohne Bedarf. Start Paket 5 (hw4e).
- 11.12. 22:14 Codex-5h-Limit bei Paket 5 (Session `01a266f3`, noch keine Änderung). Fortsetzung automatisch 12.12. 00:50 per `codex exec resume`
  (Hintergrundbefehl), Log `.local/hw4n/p5-impl2.log`.
- 11.12. Nutzer: begleitende Codex-Effizienzbeobachtung (ohne Benchmarks/Zusatz-Sessions). Notizen lokal `.local/codex-effizienz.md`; globale
  Agentenpraxis hat noch keine Codex-Struktur → erst nach Abgleich mit anderer Session ergänzen. Je Paket Modell/Effort/Dauer/Token/Nacharbeit nachtragen.
- 12.12. HW4-N 5 gemergt `eafcfa2` (Codex `01a266f3` nach Resume, Sol medium; `bingo-v2` mit Einfach/Mittel/Schwer, `bingo-v1` bleibt
  wiedergebbar und wählbar nur als Altvorgabe → startet als v2/Schwer). Manager: Diff, Bingo/Vertrag/Profile/Ghost/Static 470, Node 656,
  Firefox Bingo/Golf 6 grün. Altfehler behoben `7502f4a`: P2 `server_start_id` aus `secrets` (uuid4 verschob Referenz-Hash Ghost-Bot),
  P4 Turnierlinien ohne `innerHTML`. Werkzeug/HW-Sitzung/Shutdown 46 grün (Codex-Fehlschläge dort = Sandbox). Worktree hw4e/Branch entfernt.
  Nächstes: Paket 6 Kalibrierung.
- 12.12. Start Paket 6 (Codex Sol medium, Worktree hw4f, `feature/hw4n-6`, Prompt `.local/prompts/hw4n6-impl-1.md`, Log `.local/hw4n/p6-impl.log`).
  K6 Ursache geklärt: Live-Fit übernimmt `rms_px` der Startkalibrierung unverändert (`fit_cli.save_calibration`), mm-Werte sind neu.
- 12.12. HW4-N 6 gemergt `d957c55` (Codex Sol medium, 145k Token; K6 `rms_px` neuer Fits = null, K3 Fortschritt, K4 Vergleich alt/neu mm,
  K5 overlay.png je Kamera, CAL-007 Driftempfehlung, Bereinigung `.YYYY-MM-DD_HHMMSS.tmp` > 1 h beim nächsten Auftrag). Manager-Diff;
  Vision Kalibrierung/Live 584 + Echtdaten 63, App 215, Node 659, Firefox 11 grün. Rest `.local/worktrees/hw4f` (Permission denied, abgemeldet).
- 12.12. E-157 (Diagnosebilder 30 Tage, Bestandsschutz `aufbewahren.txt`). Start Paket 7 (kritisch; Codex Sol medium, Worktree hw4g,
  `feature/hw4n-7`, Prompt `hw4n7-impl-1.md`); danach Review Sol high in frischer Session. Vor Merge: `aufbewahren.txt` mit 29 Läufen anlegen.
- 12.12. HW4-N 7 gemergt `7e7bbc4` (Codex Impl `01a2679c…`-Folgesession Sol medium 82k+30k; Reviews Sol high 75k NACHBESSERN → 44k NACHBESSERN
  nur case-sensitiver Listenname → Manager-Fix `0da8c3f`). `LocalDartsData\live501\captures\aufbewahren.txt` mit allen 29 Läufen angelegt
  (geprüft 29/29 geschützt). Restrisiko: Wettlauf Prüfung→rmtree. Vision Capture/Live/Dataset 338 grün. Rest `.local/worktrees/hw4g` (abgemeldet).
  Nächstes: Paket 8 Endabnahme (volle Suite).
- 12.12. Paket 8: Arcade-Modi freigegeben `5cae6e9` (Manager; Bull-off bleibt Vorschau), TASKS `04921f2`, Anforderungsabdeckung neu `c6209ed`
  (Codex **Terra** medium 54k + Manager-Stichprobe: RULE-004 → TEILWEISE, SND-001 → UMGESETZT). Volle Suite: App 3738 bestanden/8 Skip/8 rot →
  alle 8 eigene Folgefehler (SVG-Namespace-URL aus `7502f4a`, Browsertests erwarteten „Vorschau“), behoben `83cff3e`, betroffene 129 grün;
  Node 659 grün. **Vision-Suite bei 58 % von Claude Code wegen Speichermangel abgebrochen** (nicht neu gestartet; Nutzer entscheidet).
  Offen: Vision-Suite, kurzer Boardtest (Surround-Fall, 2 Touch-Fälle, Turnierbaum Hochkant-TV, Stimmen, Kalibrier-UI K3–K5 live).
- 12.12. mittags: Vision-Abbruch geklärt (Einzelprozess statt je Datei) → `tools/Test-Suite.ps1` + CLAUDE.md (E-158, `1c97a31`);
  volle Vision-Suite je Datei läuft (`.local/verify-hw4n-vision/`). Nutzer E-159 (`bc411d7`): HW-Tests immer schützen, normale
  Spiele 7 Tage/2 GiB → Paket HW4-N 9, Codex Sol medium im Worktree `.local/worktrees/hw4n9` (`feature/hw4n9-aufbewahrung`),
  Auftrag `.local/prompts/hw4n9-impl-1.md`, Log `.local/hw4n/p9-impl-1.log`. Delta-Sicherung Z: (Skript
  `.local/backup-2026-12-12/Backup-Delta.ps1`, Langpfad-Fix, + backup-staging/live501-Stamm) Plan läuft, danach `-Transfer` (Nutzerauftrag).
- 12.12. 14:30: Vision-Suite je Datei grün (88 Dateien, 4973/0/11 Skip, 69 min, min. 8 GB frei, `.local/verify-hw4n-vision/`).
  HW4-N 9: Codex Sol medium `24006cc`/`da05030`/`fc80342` (81k), Review Sol high NACHBESSERN (64k): 2 Befunde per Manager-Fix
  `8b3f734` (Liste vor jeder Löschung neu lesen; Teillöschung nur Rest anrechnen), 2 als Restrisiko (zweiter Worker – Startskript
  verhindert; Markierung scheitert → Capture fail-closed wie bisher). Merge `a4d560f`, Retention 27/Live 69/Worker 73/Werkzeuge 52 grün.
  Delta-Sicherung Z: `…\Projekt-Sicherungen\CustomDartSoftware_delta_2026-12-12_132129` (2415 Dateien, 439 MB; 13 während der Kopie
  geänderte Arbeitsdateien abweichend, Daten vollständig). Boardtest-Checkliste `docs/pakete/HW4N-boardtest.md` (`d5ef0a4`);
  Start dann mit `-Live -Hardwaretest -OpenBrowser`. Nutzer: Merge/Push `main` erst nach unauffälligem Boardtest.
- 12.12. abends Boardtest HW4-N (`docs/pakete/HW4N-boardtest.md`, AKTUELLE_HARDWARE, Start `-Live -Hardwaretest`; neuer Lauf
  `2026-12-12T173957-…` mit `AUFBEWAHREN`, beim Start nichts gelöscht): **A bestanden** (neue Kalibrierung `2026-12-12_184346` aktiv,
  alte 11.12. bleibt), **B bestanden** (Surround: kein Leer/kein Wechsel, nach Ziehen automatisch weiter < 15 s, Ansage ok),
  **C1 bestanden** (Firefox-Touch-Simulation; Server nur lokal), C2 entfällt (TV ohne Touch), **D1 bestanden**, D2 wie umgesetzt
  (Ausblenden per Knopf), D3 Stimmen: Hedda (de), Susan (en); Natürlichkeit/Caller-Stimmung unbefriedigend, bleibt vorerst.
  Wünsche: Spielphase im Turnier-Setup ohne Vorauswahl (heute KO vorausgewählt); ausgeblendete Turniere ansehen und wieder einblenden.
- 12.12. abends: Server per `/api/shutdown` beendet (keine Live-Prozesse). Merge/Push: `main` = `feature/mvp-auto-x01` = `08382d7` (Fast-Forward,
  Nutzerfreigabe nach Boardtest). E-160: Paket HW4-N 10 vorbereitet (Auftrag `.local/prompts/hw4n10-impl-1.md`), **Codex wartet auf Nutzerfreigabe**.
- 12.12. 19:15–19:30 HW4-N 10: Codex Sol medium `c350de8`/`6072048` (8 min, 97k), Manager-Diff ok, Tests: Turnier-Python 177, Firefox 7 Dateien
  (builder 8, tournaments 1, neu2 9, setup_scope 1, x01_start_scores 3, neu 23, viewport 20/2 Skip), Node 661. Merge lokal, Worktree/Branch entfernt.
  Push von HW4-N 10 noch offen (nicht am Board getestet).
- 14.12. Boardtest HW4-N 10 (AKTUELLE_HARDWARE, Start `-Live -Hardwaretest -OpenBrowser`, Hochkant-TV): **bestanden**:
  1 Turnier-Setup ohne vorausgewählte Spielphase, 2 Turnier ausblenden/ausgeblendete ansehen/wieder einblenden, 3 Turnierspiel
  mit Würfen (Erkennung, Turnierbaum fortgeschrieben). Server per TaskStop beendet (`/api/shutdown` von außen 403), keine Live-Prozesse.
  HW4-N 10 war schon auf `origin/main` (`937d4ad`); diese Doku gepusht.
  Nachtrag Nutzer 14.12.: 2 Darts korrigiert, beide am Draht von Feld 10 (einmal Grenze zu 6, einmal zu 15); 1 Bull-Treffer
  korrekt erkannt. Grenzfälle 10/6 und 10/15 für spätere Erkennungsauswertung vormerken.
- 17.12. Nutzer (E-161): E1–E4 eigenständig, danach Stopp mit Bericht + vorbereitetem Hardwaretest (Ausführung später durch Nutzer).
  E0 Doku `1129774`. E1 Codex Sol medium im Worktree `.local/worktrees/e1` (`feature/e1-feedback`, venv-Junction), Auftrag
  `.local/prompts/e1-impl-1.md`, Log `.local/ext/e1-impl-1.log`.
- 17.12. E1 gemergt `ab4847a` (Codex `01a28500…`, Manager-Diff: Revanche-ID `rematch.<hash>` wurde vom Kontextmuster abgelehnt → Fix `e378457`
  + Test). Tests: Feedback/Server/Static 203, Firefox feedback+neu+neu2+viewport 53/2 Skip (pointer: coarse), Node 664. Worktree e1 entfernt.
  E4 ohne Code (E-162). E3 Codex Sol medium läuft (Worktree e3, `.local/ext/e3-impl-1.log`); danach E2 (Sol high, kritisch).
- 17.12. E3 gemergt `f35a4ed` (Codex `01a28508…` 59k; Manager-Fix `991b5d5`: Live-DB hatte nach TaskStop 14.12. 2 MB WAL → Kopie mitlesen
  statt abbrechen). Echtlauf nur lesend (SHA DB+WAL vor/nach gleich), Berichte `.local/e3/`, Analyse `docs/analysen/erkennung-kennzahlen-2026-12.md`.
  E2 Codex Sol high läuft (Worktree e2, `feature/e2-inout`, Log `.local/ext/e2-impl-1.log`); danach Review Sol high frische Session.
- 17.12. E2 gemergt `f1364a0` (Codex Impl `01a2850d` Sol high 146k; Review `01a28518` Sol high 91k NACHBESSERN, 2 vorbestehende Statistikbefunde
  → E-163, Folgepaket E5). Boardtest-Checkliste `docs/pakete/E-boardtest.md` (Feedback + In/Out, ~20 min, Termin durch Nutzer).
  Volle Suite je Datei (`.local/verify-e1e4/`, Code `9871e96`, 18:48–20:22): Vision 4990/0 rot/11 Skip, App 3840/0 rot/7 Skip, Node 666/0.
  **E1–E4 abgeschlossen, Stopp (E-161).** Offen: Boardtest `docs/pakete/E-boardtest.md` (Nutzer), danach Merge `main` nur mit Freigabe; E5 unbeauftragt.
  Bericht `.local/berichte/e1-e4-bericht.html`.

## Session 28.12.2026 – Streuung vermessen (E-164), Manager Sonnet 5.6
- Plan (vom Nutzer freigegeben): `C:\Users\Darts\.claude\plans\lies-den-auftrag-c-users-darts-replicated-flask-of-36e0d514-6da2-4d8b-8660-ef280a926765.md`;
  Regeln `docs/regeln/streuung-vermessen.md`. Ziel: Pakete 1, 2a, 2b, 3, 4, 5 lokal auf `feature/mvp-auto-x01`; kein Push/Merge nach `main`/Hardwarestart.
- Paket 1 fertig (`7b4c3c4`).
- Paket 2a läuft: Worktree `.local/worktrees/st2a` (`feature/streuung-modus`), Codex Sol high, Auftrag `.local/ext/st2a-impl-1.md`,
  Log `st2a-impl-1.log`. Danach Review in frischer Session (Sol high), Merge, dann 2b/3/4.
- Paket 2a fertig und gemergt (Codex Sol high; Review 1 NACHBESSERN, Review 2 FREIGABE). 397 Tests Modus + Vertrag, 60 neue grün.
  Festlegung: keine doppelten Ziele; reine Lagekorrektur öffnet nicht neu. Paket 3 muss lagekorrigierte Darts ausschließen.
- Als Nächstes 2b (`.local/ext/st2b-impl-1.md`, Worktree `st2b`), dann 3 (`st3-impl-1.md`, Sollwerte `.local/ext/st3-referenz/`), 4, 5.
- Paket 2b fertig und gemergt (Codex Sol medium, 1.014 Tests grün, Manager-Diff + Screenshots). Paket 3 läuft: Worktree `st3`
  (`feature/streuung-rechnung`), Auftrag `.local/ext/st3-impl-1.md`.
- Paket 3 fertig und gemergt (Codex Sol medium; 378 Python/676 Node grün, Referenz gegen Dartlabor in Toleranz; SIMULIERT). Endpunkte
  `/api/profiles/{id}/spread`, `/api/matches/{id}/spread`; Worker `static/spread/worker.js` (bestAim+Karte in Node 0,2–0,6 s).
  Paket 4 läuft: Worktree `st4` (`feature/streuung-ansicht`), Auftrag `.local/ext/st4-impl-1.md`.
- Paket 4 fertig und gemergt (Codex Sol medium; 679 Node, 193 pytest inkl. 10 Firefox grün; Manager-Diff + Screenshots; Karte bei 60 Darts
  1,46 s in Firefox). Paket 5 läuft: volle Suite je Datei nach `.local/verify-streuung`, dann Boardtest-Checkliste.
- Paket 5: volle Suite je Datei (`.local/verify-streuung/`, 28.12. 18:50–21:07, SIMULIERT/REPLAY): Vision 89 Dateien 4990/0 rot/11 Skip; Node 679/0;
  App 173 Dateien 3926 Tests, 9 rot + 2 Fehler in 7 Dateien. Einzelwiederholung: 4 Dateien grün; rot bleiben `test_product_browser.py`
  (Monster-Hunt auf `/alt` startet X01), `test_profile_statistics.py` (1,05 s statt < 1 s), `test_server_shutdown.py` (Zeitgrenzen).
  Alle drei auf Basis `b92645a` ebenso rot → nicht durch E-164. CPU dabei 100 % (fremde Simulationen). Wiederholung bei freier CPU offen.
- 28./29.12. bei freier CPU: `test_profile_statistics.py` 8/0, `test_server_shutdown.py` 20/0; Monster-Hunt-Test war ein Test-Wettlauf, behoben
  (`cc4a05e`, 18/18 zweimal). Neuer App-Lauf `.local/verify-streuung-app2/`: erneut Last 100 % durch fremde Simulationen, 8 Dateien rot
  (Firefox-Start > 10 s, Zeitgrenzen). Wiederholung der acht Dateien wartet auf freie CPU (`calm-*.txt` im selben Ordner).
- Abschluss offen nur: diese Wiederholung. Boardtest `docs/pakete/streuung-boardtest.md` macht der Nutzer (NOT_RUN). **Nächster Push macht den
  übernommenen Dartlabor-Code öffentlich.**
- 29.12. 09:32 bei freier CPU: alle acht roten Dateien aus `.local/verify-streuung-app2/` einzeln grün (92 Tests, `calm-*.txt`).
  Damit App je Datei ohne Fehler (im Gesamtlauf plus Wiederholung). Paket 5 und E-164 abgeschlossen.
- Reste: `.local/worktrees/st2b` und `st4` enthalten gesperrte `.pytest_cache` (nur per Admin löschbar, E-148).
