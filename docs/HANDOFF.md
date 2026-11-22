# Übergabe

Nur der Manager ändert diese Datei (E-08, E-15). Ältere Stände bis 07.11.2026: `docs/archiv/HANDOFF-bis-2026-11-07.md`.

## Stand 21.11.2026, Session Opus 5.5 Medium: Ziel Live-Testbereitschaft (E-55, E-56)

- Bestandsaufnahme 21.11.: `feature/mvp-auto-x01` = `e21cb8a` sauber, keine Codex-/Python-Prozesse, ~10 GB frei. Integriert
  zuletzt PK-18b (`bc1c886`). PK-19a Runde 5b lag fertig, aber uncommittet im Worktree → Manager-Commit **`6f4b556`**
  (Belege `.local/pk19a-r5b/`). PK-16k: Opus-High-Grundsatzanalyse (Regel B) fertig, Worktree unverändert `470a64e`.
- Nutzer-GO 21.11. mit erweiterter Autonomie und **bis zu zwei Codex-Sessions parallel** (E-55); P-B1/P-B2 vom Manager
  entschieden (E-56: band 3 px, Einzelsicht-Band 6 px, Nahe-/Einzelsicht-Buchungen nie SICHER; Abbruchregel → Rückfall
  ohne PK-16k).
- Plan: A = PK-19a abschließen, PK-16k R9 (Rückfallebene erlaubt), PK-19c, Testanleitung/Aufnahmeplan; B = Replay-Adapter
  Bestätigungsexport (neue Datei in `vision/tools`), PK-19b; C = PK-18a, PK-16j-b, PK-16g, 3D-Pose, PK-16e.
- **Laufend (gestartet 21.11.):**
  - PK-19a **Nachprüfung 5b**: Codex Medium read-only, Session `01a1fdfb-8365-7b31-8380-cbe827867761`, Prompt
    `.local/reviews/pk19a-review-prompt-5b.md`, Log `pk19a-review-5b.log`, Bericht `pk19a-review-5b.md`.
  - PK-16k **Runde 9** (Regel B): frische Codex High, Session `01a1fdfb-8365-7a31-a025-eddf0e75bafe`, Auftrag
    `.local/prompts/pk16k-impl-9.md`, Log `.local/reviews/pk16k-impl-9.log`, Bericht `pk16k-impl-9.md`, Belege `.local/pk16k-r9/`.
- **PK-19a Nachprüfung 5b: NACHBESSERN** (`.local/reviews/pk19a-review-5b.md`, 1× MITTEL I-A: `scheduleCheck()` nutzt den
  Lese-Backoff auch für spielgetriebene Prüfungen → 8,3 s statt ≤ 3,5 s; Rest bestätigt, `_review2` 5× grün). **Runde 6**
  (frische Codex Medium, Auftrag `.local/prompts/pk19a-impl-6.md`, Log `.local/reviews/pk19a-impl-6.log`, Bericht
  `pk19a-impl-6.md`): eine Regel „ereignisgetrieben nur gedrosselt, Backoff nur für den Sekundentakt“. Danach frische Nachprüfung.
  **Runde 6 fertig `47674ed`** (Probe 8,3 s → 1,6 s, 298 Testausführungen grün). **Nachprüfung 6 läuft** (frische Codex Medium
  read-only, Prompt `.local/reviews/pk19a-review-prompt-6.md`, Log/Bericht `pk19a-review-6.log`/`.md`).
  **Nachprüfung 6: NACHBESSERN** (MITTEL: abgebrochene `/version`-Abfragen laufen serverseitig weiter, 40 Threads nach 62 s,
  `POST /commands` blockiert; Fehlerinjektion; 5b-Befund behoben). **Runde 7** (gleiche Session `01a1fe09-efee-7363-9ecd-10cb93c154ae`,
  Auftrag `.local/prompts/pk19a-impl-7.md`): Invariante I-B, nicht blockierender Semaphor (2) + Lock-Timeout 1 s → 503 `busy`.
  Zweite Nachbesserung in Folge: scheitert die nächste Nachprüfung erneut an Last-/Zeitklassen, Ansatz grundsätzlich prüfen (E-45).
  **Runde 7 fertig `e9987db`** (max. 2 Serverleser, 18/20 → 503 < 0,5 s, Kommando 14 ms; 467 Testausführungen grün).
  **Nachprüfung 7 läuft** (frische Codex Medium read-only, Prompt `.local/reviews/pk19a-review-prompt-7.md`, Log/Bericht `pk19a-review-7.*`).
- **PK-16k Runde 9 fertig `9feeb01`** (`.local/reviews/pk16k-impl-9.md`, Belege `.local/pk16k-r9/`): Generator 2400 Läufe = G4
  (Doppelbuchung 120 → 64, Fehlsperren 104 → 80, verloren 120 → 96), N4 invertiert, Raster dicht 2/20, Echtdaten 121/121,
  53/53, LEER 32/32, Replay 244/244, Feed 180/180, 2039 grün (21 Dateien einzeln), 3 Drift-xfail. `widen-one5-S15` (6,6 px)
  bleibt Doppelbuchungsgrenze (Auftragsliste unvollständig, sachlich G4). **Review 6 läuft** (frische Codex High read-only,
  Prompt `.local/reviews/pk16k-review-prompt-6.md`, Log/Bericht `pk16k-review-6.*`). Safety-Sweep danach allein (Manager).
- **14:0x Codex-Nutzungslimit bis 18:01** (zwei parallele Sessions): PK-19a Nachprüfung 7 (Session `01a1fe2d-6ad9-7c03-aacb-48bb82b0fc3c`)
  und PK-16k Review 6 (Session `01a1fe31-a2af-7a42-8704-50c19f4f3942`) unterbrochen, kein Bericht. Hintergrundbefehl
  `.local/prompts/resume-after-limit.sh` wartet bis 18:03 und setzt beide Sessions fort (Auftrag
  `.local/prompts/review-resume-limit.md`, Logs `pk19a-review-7b.log`, `pk16k-review-6b.log`, Berichte `pk19a-review-7.md`,
  `pk16k-review-6.md`). **Endet die Manager-Session vorher: Skript von Hand starten.**
- Bis dahin Manager-Tests ohne Codex: PK-16k R9 Safety-Sweep + alle Vision-Dateien einzeln + App-Suite des Branches
  (`.local/pk16k-r9-manager/all.sh`, Ergebnis `summary.txt`). Auftrag PK-19c vorbereitet (`.local/prompts/pk19c-impl-1.md`,
  Platzhalter BASIS = integrierter Stand nach PK-19a/PK-16k); Replay-Adapter-Auftrag `.local/prompts/pk19-replay-adapter-1.md`.
- **~14:55 Nutzer (E-57): Opus-Subagenten erlaubt, Ziel Testbeginn 20:00 (spätestens 20:30).** Resume-Skript neu (nur PK-16k
  Review 6 um 18:03, Hintergrund `b9d73m6wk`). Worktree **`pk19c`** (Branch `feature/pk19c-mehrdeutig-capture`, `a2dfa83` =
  `e9987db` + Merge `9feeb01`, `app\.venv` Junction). Laufend: Opus-Subagent PK-19c-Implementierung (Auftrag
  `.local/prompts/pk19c-impl-1.md`, Bericht `.local/reviews/pk19c-impl-1.md`, Belege `.local/pk19c/`, Ziel 17:15);
  Opus-Subagent PK-19a Nachprüfung 7 (Prompt `pk19a-review-prompt-7.md`, Bericht `pk19a-review-7.md`, Proben
  `.local/pk19a-review7-claude/`, Ziel 16:45). Danach: PK-19a-Merge + App-Suite; 18:03 Codex PK-16k Review 6 + PK-19c-Review.
- **Manager-Tests PK-16k R9 `9feeb01` fertig** (`.local/pk16k-r9-manager/summary.txt`): Safety-Sweep 94 grün/1 skip, alle 78
  übrigen Vision-Dateien einzeln grün (u. a. Entnahme 28 + 3 Drift-xfail), App 1217 grün/4 skip; 2 Fehler in
  `test_live501_tools.py` nur durch fehlende `app\.venv`-Junction im Worktree (Backup-Skript ruft Worktree-venv) → Junction
  angelegt, Datei 21/21 grün.
- **PK-19c Implementierung fertig `384eebc`** (Opus-Subagent, Bericht `.local/reviews/pk19c-impl-1.md`, Belege `.local/pk19c/`):
  Capture nur bei `kamera_zuordnung_unklar`, eine je Sperrepisode, Grenze 100/Lauf (`--max-ambiguity-captures`), additiv
  `capture_skipped` in Bridge/`link_capture` (Manager akzeptiert), Grund `worker_capture_limit`; 16 Dateien einzeln grün.
  Offen: `docs/schnittstellen/PK-08-live.md` ergänzen. **Review 1 läuft** (frischer Opus-Subagent, Codex-Limit, E-57; Prompt
  `.local/reviews/pk19c-review-prompt-1.md`, Bericht `pk19c-review-1.md`). Codex 18:03 nur noch PK-16k Review 6.
- **15:20 Stand:** PK-19a Review 7 **FREIGABE** (Opus-Subagent, `.local/reviews/pk19a-review-7.md`, 2× NIEDRIG → E-58) →
  **gemergt `bbd53ec`**; App-Suite + Node auf dem Merge läuft (`.local/integ-pk19a/summary.txt`). PK-19c Review 1 NACHBESSERN
  (MITTEL Schnittstellendoku, NIEDRIG Episodenende bei Leerbild-Austausch) → Runde 2 **`e52009a`** (gleicher Implementierer);
  **Nachprüfung 2 läuft** (frischer Opus-Subagent, Prompt `pk19c-review-prompt-2.md`, Bericht `pk19c-review-2.md`).
  **PK-16k Review 6 jetzt durch frischen Opus-Subagenten** (E-57, Bericht `pk16k-review-6.md`, Proben `.local/pk16k-review6-claude/`);
  Codex-Fortsetzung 18:03 abgesagt (Session `01a1fe31-…` bleibt unvollendet).
- **Integrationssuite nach PK-19a-Merge** (`.local/integ-pk19a/`): App 1748 grün/4 skip, 1 Fehler
  `test_turn_status_browser.py::test_four_players…` (reproduzierbar: `confirm-download` im zugeklappten `<details>` zählt in
  Edge als sichtbar außerhalb 1280×720). Manager-Fix (1 CSS-Zeile, `.confirm-panel:not([open]) > .confirm-inner {display:none}`),
  danach Datei 5/5, `test_confirmation_browser` 7, `_review7` 3, `test_ui_static` 28, Node 364/364 grün.
- **PK-19c Nachprüfung 2: FREIGABE** (`.local/reviews/pk19c-review-2.md`, `e52009a`; NIEDRIG: Textabweichung Gründe
  PK-01 vs. confirmation.py, N2 offen). Merge erst zusammen mit PK-16k (Basis) nach dessen Review 6; ohne PK-16k entfällt PK-19c.
- **PK-16k Review 6: NACHBESSERN** (HOCH 1 Vervollständigung Einzelsicht → Doppelbuchung bis in SQLite; MITTEL 1 Bildrand
  akzeptiert). **E-59: Runde 10 läuft** (frischer Opus-Subagent, Auftrag `.local/prompts/pk16k-impl-10.md`, Bericht
  `pk16k-impl-10.md`, Belege `.local/pk16k-r10/`, Ziel 17:15). Danach frisches Review 7 + Safety-Sweep; Stichtag 18:45, sonst
  Test ohne PK-16k/PK-19c.
- **PK-16k R10 fertig `a8ae6d4`** (`.local/reviews/pk16k-impl-10.md`, Belege `.local/pk16k-r10/`): neue Familie Einzelsicht-
  Vervollständigung 160 → 0 Doppelbuchungen, G4-Familien unverändert, +8 Fehlsperren (P-B2-Zwilling); 19 Dateien 2150 grün;
  Replay 244/244, Feed 180/180. Auslegung „verankert ODER in L_max“ (nur zusätzliche Sperren) vom Manager akzeptiert.
  **Review 7 läuft** (frischer Opus-Subagent, Prompt `pk16k-review-prompt-7.md`, Bericht `pk16k-review-7.md`); Manager
  Safety-Sweep + Kerndateien (`.local/pk16k-r10-manager/summary.txt`).
- **17:40 LIVE-TEST VORBEREITET:** PK-16k Review 7 FREIGABE → Merges `1033cb8` (PK-16k), `303e99d` (PK-19c), Doku-Korrektur
  Bildrand 8/68. Abschlusslauf Code `01eb114` (`.local/integ-final/summary.txt`): Vision 81 Dateien 4627 grün, App 1791/4 Skip,
  Node 364. Anleitung festgeschrieben. Keine laufenden Agenten/Codex-Sessions. **Wartet auf Bereitschaftsmeldung des Nutzers**
  (dann: Kamerazuordnung/Kalibrierung prüfen, Start `tools\Start-Live501.ps1 -Live`, Anleitung Teil B–F).
- **Live-Test 1 beendet 20:25 (Nutzer unterbricht), Ergebnis `docs/m3/PK-19-livetest-1-ergebnis.md`:** 105 Würfe, 101 Feld
  richtig, 0 übersehen, 0 Phantom; Betriebsbefunde (Git-Hänger Worker, Dauersperre, B5). Sicherung `Z:`
  `2026-11-21_live501` (Nutzerfreigabe). Bericht + Plan zur Nutzerprüfung: `.local/livetest-2026-11-21/bericht-und-plan.html`.
  **Nächster Schritt: Nutzerentscheidungen zum Plan abwarten** (Sperr-Grundsatz, Reihenfolge, Kameras ab Serverstart).
- **Live-Test 21.11. ab ca. 18:38 (Nutzerbereitschaft gemeldet), Lauf `2026-11-21T173819-673872Z-9df2c982…`:**
  - Start: S15-Weißabgleich in den ersten ~6 s rosa → `grosse_abdeckung` → Sperre vor dem ersten Wurf; mit
    Leerbild neu (B4 ok) behoben. Kamerazuordnung per Bildinhalt korrekt. Folgearbeit: PK-18a vorziehen + globale
    Farb-/Helligkeitsänderung selbst erholen lassen.
  - B1 ok (7 Aufnahmen, 21/21 Felder richtig, 0 übersehen, 0 Phantom), B2 ok, B3 ok.
  - **B5 NICHT OK (Defekt, reproduziert):** Leerbild-Neuaufnahme mit ruhig auf dem Board liegender Hand angenommen
    (Prüfung nur frische Kameras + 1 s Ruhe + Lagekompensation, kein Abgleich mit `board_reference`), danach Phantom S11
    (`binding-12-seq-54`, Einzelsicht S20) und `grosse_abdeckung`. Zweites Leerbild (`binding-13-seq-56`) sauber.
    Folgearbeit: Leerbild gegen Kalibrierreferenz plausibilisieren, große Abweichung ablehnen.
  - B7 ok (Ziehen mit Lupe, Pfeiltasten/Enter, Escape). B8: von Hand gesteckter Dart S5 wurde automatisch erkannt →
    Nachtrag selbst noch nicht geprüft; Ersatzweg: gebuchten Dart entfernen (B9) und von Hand nachtragen.
  - B9 ok. B8: Anleitung war falsch (leere Slots sind bewusst deaktiviert; Nachtrag über das Eingabefeld) →
    Anleitung korrigiert, B8 im Pilot prüfen.
  - B8 ok (Eingabefeld). Nutzerwunsch PK-18d (Nachtrag über Slot + Klick aufs Board); B5 → PK-18e, Start-Sperre → PK-18f.
  - Das Spiel mit B1–B9 ist **Softwaretest, nicht Datensatz**. Pilot = Spiel 1 `S-SCHWARZ` + Spiel 2 `S-SILBER`, je 5
    Besuche; Ablauf und Kriterien in `.local/livetest-2026-11-21/livetest.html`.
- **21.11. abends, Bewertung PK-19b/Replay-Adapter vor Aufnahme (Nutzerfrage, keine Implementierung):** Offline-Kette
  verifiziert (`.local/pk19-e2e/`, SIMULIERT): echter Worker → 3 Darts mit Capture → Bridge → Korrektur/richtig/unklar →
  Export `/4` → jede `capture.row_id` auf `capture.json` + PNG-Hashes aufgelöst, Feld = Detektion. Empfehlung E (Pilot
  20–30 Würfe, dann entscheiden; Replay-Adapter erst nach dem Pilot auf Echtdaten).
- **Nutzer 21.11.: PK-19b (Ringpuffer) erstes Folgepaket NACH dem Live-Test**; Test mit bestehender Capture-Funktion, fehlende
  Bilder nicht erkannter Würfe als Grenze in der Anleitung.
- Danach: PK-19a Merge + App-Suite allein → Replay-Adapter (Codex Medium, parallel zu PK-16k) → PK-16k Managertests +
  Review 6 → PK-19c (nach PK-16k-Merge oder auf Hauptlinie bei Rückfall) → PK-19b.

## Stand 20.11.2026, Sessionstart Opus 5.5 Medium: Pause aufgehoben (E-43)

- Bestandsaufnahme: `feature/mvp-auto-x01` = `305f8c6` (+ Doku), Worktree `pk16k` sauber auf WIP `f542cd4`, keine
  Codex-/Python-Prozesse, ~9,9 GB RAM frei, Codex CLI 0.167.0.
- **PK-16k Runde 4 fortgesetzt** (gleiche Session `01a1d783-eff0-7422-9e12-7c2f2e6f1ac3`, High, Auftrag
  `.local/prompts/pk16k-impl-4-resume.md`, Protokoll `.local/reviews/pk16k-impl-4b.log`, Bericht
  `.local/reviews/pk16k-impl-4.md`). Danach Managertests dateiweise inkl. `feed_timed`-Echtdaten, Review 3 frisch High.
- **PK-18c läuft parallel** als Sonnet-Subagent (Claude Code, nur App-Tests) im Worktree `.local/worktrees/pk18c`,
  Branch `feature/pk18c-checkout` ab `f85d2de`. Danach unabhängiges Review (Codex Medium nach PK-16k-Zyklus oder
  frischer Sonnet-High-Reviewer).
- **PK-18c Implementierung fertig**, Worktree-Commit `f36a894` (neu `game/checkout_hint.py`, `MatchView` additiv
  `out_rule`/`checkout_hint`, Anzeige in der Karte des aktiven Spielers). Sonnet: App 1216 grün, 2 rot nur mangels
  venv im Worktree; Manager mit venv-Verknüpfung (`app/.venv` → Haupt-venv, ignoriert): `test_live501_tools`,
  checkout, contract 76 grün; Node 298 grün. Offen: unübliche Wege (121 → T20 T7 D20, 80 → T16 D16).
  **Review 1 läuft** (frischer Sonnet-High-Subagent, Bericht `.local/reviews/pk18c-review-1.md`).
- **PK-18c Review 1 NACHBESSERN** (MITTEL: unübliche Setup-Darts T1–T9/S25), Runde 2 `753bf4e` (Strafzahl im
  Auswahlschlüssel: 121 → T17 T10 D20, 43 → S3 D20; Tail-Konsistenz-, Entfernen-, Konflikt-, Spielende-Tests),
  **Review 2 FREIGABE** (`.local/reviews/pk18c-review-2.md`; Brute-Force 0 Abweichungen). Doku-Nachtrag `MatchView`
  vom Manager. **Gemergt `644e462`.** Gesamtsuite auf dem Merge: **App 1231 grün, 4 Skips;
  Node 298 grün** (`.local/pk18c-merge-app.txt`, `.local/pk18c-merge-node.txt`). Bekannte Grenze: 80 → T16 D16.
- **PK-18b läuft** (Sonnet High statt Codex Medium, weil Codex mit PK-16k belegt; UI klar abgegrenzt): Worktree
  `.local/worktrees/pk18b`, Branch `feature/pk18b-korrektur` ab `644e462` (`app/.venv` als Verknüpfung), inkl.
  Textkorrektur „Weiter“-Knopf. Danach unabhängiges Review.
- **PK-18b Implementierung fertig**, Worktree-Commit `9e7bd87` (neu `static/correction.js`, Lupe per `<use>`,
  Pfeiltasten 0,5/5 mm, Enter sendet genau eine `correct_dart`; keine Serveränderung, Meldungstext in `bridge.py`).
  Sonnet: App 1245 grün, 4 Skips; Node 321 grün; 10 neue Edge-Tests. Offen: Flüssigkeit am Dell ungemessen,
  `touch-action: none` aufs ganze Board. **Review 1 läuft** (frischer Sonnet High, `.local/reviews/pk18b-review-1.md`).
- **PK-18b Review 1 NACHBESSERN:** MITTEL Enter auf fokussierten Buttons sendet Korrektur; Greiftoleranz 22 px
  verdrängt alten Klickweg; `touch-action: none` aufs ganze Board. Manager: Enter nur bei Fokus Board/Marker/body;
  Auswahl per Tippen ≤ 8 mm (wie vorher), Ziehen ab ≤ min(12 mm, 16 px); `touch-action` nur bei ziehbaren Markern;
  NIEDRIG-Punkte mit. **Runde 2 läuft** (gleiche Implementierer-Session).
- **PK-18b Runde 2** (`13e5e06`, App 1253 grün, Node 324): **Review 2 NACHBESSERN** – MITTEL Fokus-Wiederherstellung
  scrollt Seite zum Board (`focus()` ohne `preventScroll`), MITTEL zeitbasierte 300-ms-Klicksperre verschluckt Klick
  nach Marker-Tippen (echter Fehler, Testpause verdeckte ihn). **Runde 3 läuft** (Sperre nur für den Klick derselben
  Ziehgeste, Reset bei `pointerdown`).
- **PK-18b Runde 3** (`774a489`, App 1257 grün, Node 324): **Review 3 NACHBESSERN** – beide MITTEL behoben; neuer
  HOCH (Regression R3): Escape/`blur` beim Ziehen mit gewähltem Dart sendet über alten Klickweg trotzdem Korrektur;
  NIEDRIG Layoutsprung 21 px über dem Board, Busy-Meldung im alten Klickweg. **Runde 4 läuft.** Reviewer-Kontext
  groß → Review 4 ggf. frischer Reviewer.
- **PK-16k Runde 5 fertig** (`8975859`, nur Tests/Doku, `vision/src` hashgleich): 112 grün, 6 strikte xfail (E-44),
  12 neue aktive Archiv-Sicherheitsfälle. Managertests dateiweise laufen (`.local/pk16j/pk16k-r5-manager/summary.txt`),
  danach Review 3 Codex High (Prompt `.local/reviews/pk16k-review-prompt-3.md`).
- **Managertests PK-16k R5 durch RAM-Schutz von Claude Code abgebrochen** (parallel liefen Edge/App-Suite des
  PK-18b-Agenten): grün motion 39+6 xfail, empty 65, outage 499, machine 89, live_worker 57, pk16c_entnahme 28+3 xfail,
  pk16c_review1 14, pk16c_live_replay 2, replay_timing 8, reference_recapture 125. **`test_detection_safety_sweep.py`
  unvollständig: nach 51 Tests ein `F` (Test 53) direkt vor dem Abbruch** – Ursache ungeklärt (möglich MemoryError
  unter Speicherdruck; Codex meldete die Datei 94 grün). App-Teil nicht gelaufen. Neustart nur auf Nutzeranweisung
  (Systemvorgabe nach Speicherabbruch). Lehre: keine Vision-Testreihe parallel zu einem Agenten mit Edge/App-Suite.
- **PK-18b Runde 4** als WIP `0f4421e` (Escape/blur-Klicksperre über `ctx.dragged`/`ctx.aborted`, `refreshRect` bei
  Render während Geste, Mindesthöhe `.turn-status` auf schmalen Anzeigen, Busy-Meldung im alten Klickweg). Tests
  unvollständig (RAM-Abbruch): Node 324 grün, `test_correction_browser.py` einmal 27 grün; volle App-Suite und
  3×-Stabilität ohne `settle_layout()` offen. Wartet auf Nutzerfreigabe zum Testneustart, danach frisches Review 4.
- **PK-16k Review 3 läuft** (frische Codex-Session High read-only, einziger schwerer Prozess, Prompt
  `.local/reviews/pk16k-review-prompt-3.md`, Protokoll `.local/reviews/pk16k-review-3.log`).
- **PK-16k Review 3: NACHBESSERN** (`.local/reviews/pk16k-review-3.md`, Session `01a1f91b-ea57-76a2-90c3-bf8c95fe00ed`):
  Review-2-HOCH 1 (Rauschen) und 2 (Doppelbuchung, 481/1 über SQLite) **behoben**; E-44-Tests sachgerecht. Neu
  2× HOCH Fehlsperren echter Folgewürfe: (1) Pflichtmenge = Vereinigung alter/neuer Sichtkameras verlangt Bewegung
  einer Kamera, die den neuen Dart nicht sieht (`machine.py:762`); (2) spätere Einzelbewegung löscht gültigen
  gemeinsamen Nachweis (`machine.py:295,786`). **Runde 6 läuft** (gleiche Session `01a1d783-…`, Auftrag
  `.local/prompts/pk16k-impl-6.md`, Protokoll `.local/reviews/pk16k-impl-6.log`): Pflichtmenge nur Kameras mit neuer
  Beobachtung, haftender Bewegungsnachweis, Doppelbuchungsschutz bleibt. Scheitert Review 4 erneut an der
  Freigaberegel: Opus-High-Designanalyse erwägen (Nutzerauftrag 20.11. §4). PK-18b ruht solange (RAM).
- **Nutzer 20.11. nachmittags: GO** für Testneustarts + Fortsetzung; neue Regeln **E-45** (Eskalation: nach 2 negativen
  Reviews Opus-High-Ursachenanalyse) und **E-46** (max. 2 Testdateien parallel, RAM-gesteuert; Runner
  `.local/pk16k-r6-manager/prun.sh`/`run.sh`).
- **PK-16k Runde 6 fertig** (`03aa356`, Bericht `.local/reviews/pk16k-impl-6.md`): Codex 1206 grün, 9 xfail, 1 skip;
  Sperrquoten Verdeckung 0/20 bzw. 2/20, Ein-Kamera-kompatibel 20/20 (bewusst); Replay 244/244. Codex danach
  **Nutzungslimit bis 17:21**.
- **Safety-Sweep-F aufgeklärt:** Abbruchartefakt (Prozesspool beim RAM-Abbruch beendet); auf `8975859` allein beide
  Seeds grün (`.local/pk16k-r6-manager/sweep-old.txt`).
- **E-44 kritisch geprüft – Befund:** Originalverträge aus `88618a8` (Archiv als lückenloser Strom) gegen R6: HB1 grün,
  Gesamt-Ruhe **rot, 6/121 echte Zustände GESPERRT** (P03-03, H01A-02…05, H20C-03), keine falschen LEER/Entnahmetreffer.
  D. h. sofort (ohne Vorbewegung) erscheinende Darts nahe gebuchter Darts werden gesperrt – Verfügbarkeitsrisiko, das die
  xfail-Umstellung nicht sichtbar machte. Nach E-45 **Opus-High-Designanalyse gestartet** (Subagent, Bericht
  `.local/reviews/pk16k-design-analyse.md`, Proben `.local/pk16k-design/`). Review 4 erst nach der Analyse.
- **PK-18b R4** (`0f4421e`): **App 1262 grün, 4 Skips; Node 324/324** (allein, `.local/pk18b-r4/`). **Review 4 läuft**
  als frischer Opus-High-Subagent mit Ursachenanalyse nach E-45 (3 negative Reviews, Regressionen je Runde in
  Gesten-/Klicklogik), Bericht `.local/reviews/pk18b-review-4.md`.
- **PK-18b Review 4 NACHBESSERN** (2× MITTEL: Hängezustand nach Escape+blur/visibilitychange über `ignorePointer`;
  Tippen-wählt-nur hängt davon ab, dass Edge kein `click` liefert; 5× NIEDRIG). Ursache (E-45): vier konkurrierende
  Eingabewege, gekoppelt über Flags unterschiedlicher Lebensdauer. Empfehlung: Besitz der Zeigerfolge bei
  `pointerdown`, Klickweg aus `pointerup` über `correctAt()`, ein Ausgang `finishSequence()`, Flags entfallen;
  22-Folgen-Abnahmetabelle. **Runde 5 = Umbau** durch frischen Sonnet-High-Implementierer (Codex für PK-16k
  reserviert, UI-Umbau klein), TDD mit der Tabelle; danach unabhängiges Review 5.
- **PK-16k Designanalyse fertig** (`.local/reviews/pk16k-design-analyse.md`, Proben `.local/pk16k-design/`): Grundursache
  Bewegung als Unterscheidungsmerkmal; Empfehlung Ansatz D (Regel E geometrisch); Prototyp alter Echtdatenvertrag
  121/121, R1–R3 grün, 81 `leading1`-Testfälle mehrdeutig. **E-47** dokumentiert. **Runde 7 = Umbau** durch **frische**
  Codex-High-Session ab 17:22 (Auftrag `.local/prompts/pk16k-impl-7.md`, Protokoll `.local/reviews/pk16k-impl-7.log`,
  Bericht `pk16k-impl-7.md`). **Offene Nutzer-Produktentscheidung:** Ausgang MEHRDEUTIG P1 (Sperre) vs. P2 (Hinweis,
  Schattendart, Folgewürfe laufen weiter).
- **PK-18b Runde 5 (Gestenumbau)** fertig, `991cb78`: Besitz der Zeigerfolge bei `pointerdown`, `finishSequence()`,
  `correctAt()`, Zustand `aborted`; Flags entfallen. 29 neue Browsertests (22-Zeilen-Tabelle, 11 rot auf `0f4421e`),
  10 Node. App 1291 grün/4 Skips, Node 334, Korrektur-Browser 56. **Review 5 läuft** (Reviewer aus Review 4,
  Opus High, nicht Implementierer; Browserproben nur ohne laufenden Codex), Bericht `.local/reviews/pk18b-review-5.md`.
- **PK-18b Review 5: FREIGABE unter Bedingung** (statisch + Node 334): Browserproben B1–B5
  (`.local/pk18b-review4/test_probe_r5.py`, B5 Kosten je Bewegung deutlich < 16 ms) + `test_correction_browser.py`
  müssen grün sein; sonst NACHBESSERN. Manager führt sie allein aus, sobald Codex PK-16k R7 fertig ist; danach Merge
  und Merge-Suite. NIEDRIG (Härtung `down` in `pressed`/`dragging`) offen, optional.
- **PK-18b Bedingung erfüllt:** B1–B5 grün (B5: 1,91 ms je Mausbewegung), `test_correction_browser.py` 56 grün
  (`.local/pk18b-review4/probe-r5-run.txt`, `.local/pk18b-r4/corr-r5.txt`). **Gemergt `bc1c886`.** Merge-Suite **App 1291 grün,
  4 Skips; Node 334/334** (`.local/pk18b-merge/`).
- **PK-16k Runde 7 fertig** (`b92118f`, frische Codex-Session `01a1f9c3-ce94-7662-8ad2-ba8bd2b1d348`, Bericht
  `.local/reviews/pk16k-impl-7.md`): Regel E, 87 Zeilen weniger, E-44-xfails entfernt, alter Echtdatenvertrag 121/121,
  53/53, LEER 32/32; 328 Invariantentests; 1598 grün, 3 Drift-xfail, 1 Skip; Feed-Replay 180/180 identisch;
  81 `leading1`-Erwartungen dokumentiert geändert. **Review 4** (frischer Codex High read-only, Prompt
  `.local/reviews/pk16k-review-prompt-4.md`, Protokoll `pk16k-review-4.log`) **läuft**.
- **PK-16k Review 4 NACHBESSERN** (`.local/reviews/pk16k-review-4.md`, Session `01a1f9f7-4ace-75a1-9fc9-f5fda5ec38bb`):
  HOCH Vervollständigung einer gebuchten Teilsicht (kein Flächenverlust) gilt als UNABHÄNGIG → Doppelbuchung 16/16,
  SQLite 501→461 (`machine.py:768`; Hauptlinie ebenfalls betroffen, R6 sperrte); MITTEL Feed-Replay-Adapter erzeugt
  rückläufige Zeiten bei Offsetwechsel (`pk16k_feed_replay.py:61`). Bestätigt: 121/121, 53/53, 481/1, 81 Änderungen
  sachgerecht. Nächster Schritt: Opus-Analyst präzisiert Regel E (Nachtrag in `pk16k-design-analyse.md`), danach
  Codex Runde 8.
- **Nachtrag Designanalyse fertig** (N1–N5): Regel E + VERVOLLSTÄNDIGUNG/ANWACHSEN (K ≥ 2 Sichten); weitere Lücken
  `tip_half`, `wide` gefunden; Prototyp 16/16 eine Buchung, alter Vertrag grün, Invarianten 328/328. Restrisiko:
  seitliches Anwachsen in ≥ 2 Kameras. **Runde 8** Auftrag `.local/prompts/pk16k-impl-8.md`, startet nach PK-19a-Review
  (eine Codex-Session).
- **PK-19a Implementierung fertig** (`9772770`, Sonnet High): Schema v2 `annotations` (append-only), Export
  `confirmations/<match_id>.json`, Panel „Testmodus / Bestätigung“; Einzeldateien 828 grün + Edge-Dateien grün, Node 341;
  E-50 dokumentiert. **Review 1 läuft** (frischer Codex High read-only, Prompt `.local/reviews/pk19a-review-prompt-1.md`,
  Log `pk19a-review-1.log`). Volle App-Suite auf dem Branch noch nicht gelaufen.
- **PK-19a Review 1 NACHBESSERN** (Codex Session `01a1fa1b-d4d2-7ae1-8372-67efe639d50b`, `.local/reviews/pk19a-review-1.md`):
  10× MITTEL (Migration ändert abgelehnte Datei/ungeprüfte Trigger; append-only per INSERT OR REPLACE umgehbar;
  „unklar“ nach Korrektur verloren; veraltete Anzeige bestätigt anderes Feld; Exportreihenfolge; Capture-Link fehlt im
  Export; E-48 ohne Capture und ohne Dichte-Gruppen-Auswertung; Moduscache bei DUPLICATE; UI-GET-Rennen; Spitzenmodus
  nach Ausschalten). **Runde 2 läuft** (frischer Sonnet High, kein `vision/`-Eingriff).
- **PK-19a Runde 2** `289ed16` (frischer Sonnet High): alle 10 Befunde mit roten Belegen (`.local/pk19a-r2/`),
  Exportschema `/2`, Dateien einzeln grün, Node 348. **Review 2 läuft** (frischer Codex High read-only,
  `.local/reviews/pk19a-review-2.log`). Hinweis: v2-DBs von `9772770` werden abgelehnt (keine Echtdaten betroffen).
- **PK-19a Review 2 NACHBESSERN** (Codex Session `01a1fa34-5686-7d30-8e5c-97d7a19a65d0`, `.local/reviews/pk19a-review-2.md`):
  Review-1-Befunde 1–6, 8–10 behoben; 4× MITTEL: (1) Worker-Capture für Mehrdeutigkeit fehlt → per **E-51** nach
  **PK-19c** (nach PK-16k-Merge, Pflicht vor Spieltest); (2) E-48-Bezugsgröße/`dense_group` bei ungebuchten weiteren
  Darts falsch; (3) UI verliert Spieländerung während POST; (4) Schemaversion 0/−1 akzeptiert. Nach E-45: **Runde 3 durch
  Opus-High-Spezialist** (Ursachenanalyse + Fix, Belege `.local/pk19a-r3/`) fertig: `f0a8af8` (E-53, Schema /3, 98+7 neue Tests rot auf 289ed16, Node 357). **Review 3 läuft** (frischer Sonnet-High-Reviewer, Codex-Kontingent für PK-16k reserviert; Bericht `.local/reviews/pk19a-review-3.md`).
  **Review 3 NACHBESSERN** (3× MITTEL: verlorener Klick durch Neurendern, Zähler/Nenner dichte Gruppe auf
  verschiedener Basis, Mehrdeutigkeit ohne Revisionssprung nicht angezeigt; 3× NIEDRIG). I-S bestätigt. **Runde 4**
  durch denselben Opus-High-Spezialisten fertig: `a47229b` (E-54, Schema /4, 178 neue Tests rot auf f0a8af8, Node 357).
  **Review 4 FREIGABE** (`.local/reviews/pk19a-review-4.md`, 6× NIEDRIG; Fuzz 1500 Spiele, API-Pfadproben 404).
  Vor Integration **Runde 5** (frischer Sonnet High) für NIEDRIG 3 (Exportfehler darf Spielkommando/Hub nie stören),
  6 (I-Z), 2 (Backoff), 4, 5, 1 (Doku); danach Gegenprüfung, Merge, volle App-Suite allein.
  Runde 5 `ec53995` (6 NIEDRIG behoben); **Nachprüfung NACHBESSERN**: MITTEL Lesetor verzögert Nachladen bis ~10,5 s
  (I-A), `_review2`-Browsertest instabil; NIEDRIG 500 nach Commit. **Runde 5b** (gleicher Implementierer) läuft.
- **PK-16k Runde 8 fertig** `470a64e` (Codex Session `01a1fa23-8653-7c72-b64a-8bbf1bc63ab7`, `.local/reviews/pk16k-impl-8.md`):
  Review-4-Repro rot auf R7 (64 rot) → grün; SQLite 481/1; 1756 grün, 3 Drift-xfail, 1 Skip; Echtdaten 121/121, 53/53,
  LEER 32/32; Replay 244/244, Feed 180/180. Dichte Verdeckung sperrt 2/20 → 18/20, N4 bleibt aktiv getestetes Restrisiko
  → **E-52** (akzeptiert, Nutzer informiert). **Review 5 läuft** (frischer Codex High read-only, Prompt
  `.local/reviews/pk16k-review-prompt-5.md`, Log `pk16k-review-5.log`, Session
  `01a1fac3-81ac-7cb3-8995-80ea6c92af13`) – **Codex-Nutzungslimit** um 22:0x; Fortsetzung derselben Session per `resume`
  automatisch ab 22:24 (Log `pk16k-review-5b.log`).
- **PK-16k Review 5 NACHBESSERN** (`.local/reviews/pk16k-review-5.md`): HOCH beidseitige axiale Vervollständigung
  (Doppelbuchung 8/8, 461/2), HOCH Einzelsicht-K wächst + zwei späte Sichten (8/8), MITTEL Fehlsperre 102 mm entfernter
  Folgedart am Achsenende (R7 8/8 zwei Treffer → R8 8/8 gesperrt). E-52 trägt für den engen Fall; Echtdaten grün.
  Dritte Patchrunde derselben Klasse → **Opus-High-Grundsatzanalyse** (prinzipielles Kriterium, adversarialer Generator,
  ehrliche Grenze) läuft; danach Codex Runde 9 oder Produktentscheidung des Nutzers.
- (alt) **PK-16k Runde 8 läuft** (frische Codex High Session, Auftrag `.local/prompts/pk16k-impl-8.md`, Log
  `.local/reviews/pk16k-impl-8.log`, Bericht `pk16k-impl-8.md`).
- (alt) **PK-19a Bestätigungsmodus läuft** (Sonnet High, Worktree `.local/worktrees/pk19a`, Branch
  `feature/pk19a-bestaetigung` ab `bc1c886`, `app/.venv` Verknüpfung); `pk16j_replay.py` bewusst unberührt (Konflikt
  mit PK-16k), Adapter nach PK-16k-Merge. PK-18a wartet auf PK-16k-Merge (berührt `live.py`).
- (erledigt) Offen beim Nutzer: Freigabe, die abgebrochenen Tests neu zu starten (PK-16k Safety-Sweep + App-Teil; PK-18b
  App-Suite), nacheinander ohne parallele Agenten.
- **PK-16k Runde 4 fertig** (Bericht `.local/reviews/pk16k-impl-4.md`, Worktree-Commit **`ca396eb`**): Rauschen
  (gleiches Bewegungsmaß für Barriere und `_moved`), Doppelbuchung (Freigabe nur mit gemeinsamer Bewegung + Ruhe),
  Replay-Lückenhelfer (Lücke > 1 s ⇒ Ausfall). 1147 grün, **6 rot** (Archiv ohne kontinuierlichen Strom), Matrix 499,
  getrennte Würfe 0/20 Sperren, statische komplementäre Sichten 20/20 gesperrt, Latenz ≤ +0,4 s, Live-Replay 244/244
  gleich. **E-44:** 6 Verträge `xfail(strict)` + aktive Sicherheitstests. **Runde 5 läuft** (gleiche Session, Auftrag
  `.local/prompts/pk16k-impl-5.md`, Protokoll `.local/reviews/pk16k-impl-5.log`). Danach Managertests, Review 3 frisch
  Codex High.
- **Aufnahmebedarf dokumentiert:** `docs/m3/PK-19-aufnahmebedarf.md` (Mindestumfang nächster Termin ≈ 175 Darts:
  60 schwarz + 60 silber mit Bestätigung jedes Darts, 38 Holdout handplatziert, 15 Würfe PK-16k-Prüfpunkt).
- Plan danach: PK-18b (Korrektur-UX) → PK-18a (Vorbereitung beim Start, simuliert) → PK-19a (Bestätigungsmodus) →
  PK-16j-b → UI-Texte („Weiter“-Knopfname) → PK-16g (Lageausgleich, Codex High).

## Stand 13.11.2026, 11:50 MEZ: Managerwechsel Fable 5.2 → Opus 5.5 (Fable-Wochenlimit)

Nutzerauftrag „Entwicklungsleitung übernehmen und autonom fortsetzen“: Codex `gpt-6.1-sol` bevorzugt, eine
Codex-Session zugleich, PK-16i-1 erst nach unabhängiger FREIGABE integrieren (Sicherheit vor Feldquote).

- **Ursache „exit code 1“ der Runde 3:** Codex-5h-Limit um 10:56 („try again at 12:34 PM“), kurz nach dem
  Singleton-Audit (`.local/pk16j/pk16i1-r3-equivalence.log`: Live 460 Aufrufe, 459 gleiche Geometrie, 1 explizite
  Mehrdeutigkeit; Hand 403/399/4; kein verlorener Texturzweifel). Kein Bericht `pk16i1-impl-3.md`, nichts committet.
  Kein Codex-Prozess lief bei Übernahme.
- **Gesichert:** uncommittete Änderungen im Worktree `pk16i1` auf `3605a84` (`observe.py` +353/−60, `config.py`,
  Doku, neu `vision/tests/test_pk16i_review1.py`) als `.local/backups/pk16i1-r3-20261113/uncommitted.patch` plus
  Testdatei; Worktree unverändert.
- **Fortsetzung:** Hintergrundbefehl wartet bis 12:36 und setzt dieselbe Session `01a1d2bd-16ef-73d1-bd6f-6e65c8d47860`
  fort (High, Auftrag `.local/prompts/pk16i1-impl-3-resume.md`, Protokoll `.local/reviews/pk16i1-impl-3b.log`,
  Bericht `.local/reviews/pk16i1-impl-3.md`). Endet die Manager-Session vorher, diesen Befehl von Hand neu starten.
  Danach: Manager prüft, committet im Worktree, Review Runde 2 in frischer Codex-Session High (alle drei HOCH-Befunde
  ausdrücklich nachprüfen).
- **13:32: Fortsetzung abgebrochen (Speichermangel).** Codex lief ab 12:36 (Protokoll `pk16i1-impl-3b.log`) und war in
  der abschließenden vollen Vision-Suite bei 94 % ohne Fehler/XPASS (`.local/pk16j/pk16i1-r3-abschluss-vision-voll.txt`),
  als Claude Code den Hintergrundbefehl wegen kritisch wenig RAM beendete. Kein Bericht `pk16i1-impl-3.md`, Worktree
  weiter uncommittet, keine Codex-/Python-Prozesse mehr. Neustart nur auf Nutzeranweisung (Systemvorgabe nach
  Speicherabbruch). Nächster Schritt danach: dieselbe Session fortsetzen, nur Suite-Rest bzw. Bericht abschließen.
- **15:56: Nutzer-Freigabe „WEITER“ mit geändertem Ablauf:** Codex (gleiche Session, High) schreibt nur noch den
  Bericht, **keine volle Suite** (Protokoll bis ca. 97 % auswerten, Gesamtlauf als unvollständig kennzeichnen);
  danach testet der Manager ressourcenschonend in getrennten Testgruppen nacheinander; nicht ausgeführte Tests gelten
  nicht als bestanden. RAM-Schutz von Claude Code bleibt aktiv (`CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP` NICHT
  setzen). Code im Worktree seit erster Sicherung unverändert, nur Doku gewachsen; zweite Sicherung
  `.local/backups/pk16i1-r3b-20261113/`. Auftrag `.local/prompts/pk16i1-impl-3-resume2.md`, Protokoll
  `.local/reviews/pk16i1-impl-3c.log`. Bei erneutem Speicherengpass sauber anhalten und dokumentieren.
- **16:01 Runde 3 fertig** (Bericht `.local/reviews/pk16i1-impl-3.md`, Codex-Session beendet). Alle drei HOCH laut
  Implementierer behoben; Preis: Schwarz 15/1 → **14/2**, Hand 79/6 → **77/8**, Silber/07.11. unverändert; verloren
  Schwarz `v0008-d3`, Probe `0009_P02-02`, neue Nichterkennung Hand `0005_H01A-02`, 07.11. `v0010-d1` Ortsfehler
  6,57 → 189 mm (Feld MISS richtig); HB1-05 164,98 → 64,36 mm (= Baseline); Laufzeit 77/262 Bildsätze > +10 ms, max.
  +41,8 ms; kein falsches `SICHER`, Entnahmen 32/32. Gesamtsuite unvollständig (97 %, 2530 Punkte, 4 xfail, 1 Skip,
  keine Fehler).
- **Managerprüfung (16:05–16:40), getrennte Prozesse nacheinander:** fehlender Rest `test_reference_recapture.py`
  125 grün, `test_roundtrip/sync/synthetic/verify` 48 grün; `test_pk16i_*`, `test_detection_machine/fuse/safety_sweep`,
  `test_pk16c_entnahme` 364 grün, 3 xfail, 4 Skip (ohne Echtdaten); mit Echtdaten `test_pk16i_review1/segmente` 26
  grün; **alle 10 Reviewtests scheitern auf `3605a84`** (eigener alter Baum im Scratchpad, Echtdaten). Protokolle
  `.local/pk16j/pk16i1-r3-manager-*.txt`. Hinweis: pytest setzt `pythonpath=src` vor `PYTHONPATH`; Prüfungen alter
  Stände nur mit vollständigem altem Baum. **Worktree-Commit `5ec35c4`.**
- **Review Runde 2 läuft seit ca. 16:45** (frische Codex-Session, High, read-only, Prompt
  `.local/reviews/pk16i1-review-prompt-2.md`, Protokoll `.local/reviews/pk16i1-review-2.log`, Session
  `01a1d57d-aac3-74e2-adec-67c3b1aab494`).
- **Review Runde 2: NACHBESSERN** (`.local/reviews/pk16i1-review-2.md`). R1(b) und R1(c) behoben bestätigt; R1(a)
  **nicht vollständig**: neuer HOCH – kurzer zweiter Dart mit schmalerem Flight wird mit Hauptdart gruppiert, `ok`
  ohne Zweifel, `SICHER` (auch Baseline betroffen, aber Ein-Dart-Garantie verletzt). MITTEL: H01A-02-Folgenichterkennung
  vermeidbar; Laufzeit 77/262 > +10 ms. Verluste bewertet: `v0008-d3` begründet (Veto), `P02-02` und `v0010-d1`
  exakte Baseline (`v0010-d1` ist `UNSICHER/eine_kamera`, also gekennzeichnet). Manager: HOCH und H01 angenommen,
  Laufzeit nachrangig.
- **Runde 4 läuft** (gleiche Implementierer-Session `01a1d2bd-…`, High, Auftrag `.local/prompts/pk16i1-impl-4.md`,
  Protokoll `.local/reviews/pk16i1-impl-4.log`, Bericht `.local/reviews/pk16i1-impl-4.md`; keine volle Suite durch
  Codex, Messläufe einmal am Ende nacheinander). Danach Managertests in Gruppen, Review Runde 3 frisch.
- **17:01 Runde 4 fertig** (Bericht `.local/reviews/pk16i1-impl-4.md`): Veto bei mehreren einzeln vollständigen
  Dartformen; abgelehnte Einzelkomponenten behalten Baseline-Geometrie mit beiden Zweifelflags (H01A-02 wieder S1).
  Schwarz 14/2, Silber 50/3, 07.11. 5/0, **Hand 78/7**; kein falsches `SICHER`; Entnahmen 32/32; Singleton Live
  459/460, Hand 413/414; Laufzeit 78/262 > +10 ms, max. +45 ms, Median ~90 ms. Neu: `H01A-01` kein Ereignis → MISS
  1823 mm (Reviewer prüft Kennzeichnung). Codex-Tests 256 grün, 3 xfail (Einzeldateien).
- **Managerprüfung:** 23 Tests `test_pk16i_review2.py` scheitern auf `5ec35c4` (alter Baum, Echtdaten);
  fuse 92, axis 237, axis_safety 62, replay 2, review1 67+1 xfail, evaluation_automat 13, safety_sweep 94 (+1 Skip
  frischer Seed) grün (`.local/pk16j/pk16i1-r4-manager-*.txt`). Geänderter R3-Test nicht abgeschwächt (verlangt
  weiter `mehrdeutig` und beide Zweifel, plus Baseline-Geometrie). **Worktree-Commit `198c118`.**
- **Review Runde 3 läuft seit ca. 17:20** (frisch, High, read-only, Prompt `.local/reviews/pk16i1-review-prompt-3.md`,
  Protokoll `.local/reviews/pk16i1-review-3.log`, Session `01a1d5af-6bae-7f31-b439-3dc35cec38fc`).
- **Review Runde 3: NACHBESSERN** (`.local/reviews/pk16i1-review-3.md`): Texturzweifel, HB1-05, H01 (MISS 1823 mm
  ist `UNSICHER/uneinig`, identisch zur Baseline) und geänderter Test bestätigt; Ein-Dart-Garantie weiter verletzt
  (`narrow_pair(width=3)`, zerfallener zweiter Dart 39+55 px → `SICHER`; Baseline ebenso). Laufzeit MITTEL,
  für Ruheauswertung vertretbar. **Managerentscheidung E-40:** gruppierte Beobachtungen (`merged_components > 1`)
  tragen immer Zuordnungszweifel, nie `SICHER`; keine weiteren Formheuristiken.
- **Runde 5 läuft** (Implementierer-Session `01a1d2bd-…`, High, Auftrag `.local/prompts/pk16i1-impl-5.md`,
  Protokoll `.local/reviews/pk16i1-impl-5.log`, Bericht `.local/reviews/pk16i1-impl-5.md`).
- **17:38 Runde 5 fertig:** `observe.py` setzt Zuordnungszweifel für jede Gruppe bedingungslos (Kompatibilitätsband
  entfernt, Formvetos bleiben). Alle 177 Live-Darts und 85 Handplatzierungen in Feld und Position identisch zu R4;
  `SICHER` 0/3/0/1 unverändert, keines verloren; gruppierte Beobachtungen Live 267 / Hand 127, alle mit Zweifel;
  Singleton-Äquivalenz unverändert; Entnahmen 32/32; Codex-Tests 364 grün, 3 xfail; keine Alttests angepasst.
  Manager: 22 von 32 Tests `test_pk16i_review3.py` rot auf `198c118`, grün auf HEAD; axis_safety 62, review1 67+1 xfail
  grün. **Worktree-Commit `9705cad`.**
- **Review Runde 4 läuft seit ca. 17:45** (frisch, High, read-only, Prompt `.local/reviews/pk16i1-review-prompt-4.md`,
  Protokoll `.local/reviews/pk16i1-review-4.log`, Session `01a1d5c6-b63d-7541-9976-5cef7e0a04c7`).
- **Review Runde 4: NACHBESSERN** (`.local/reviews/pk16i1-review-4.md`): Zahlen, H01, Textur, HB1-05, Gruppen mit
  Zweifel, keine Phantomtreffer bestätigt. Neuer HOCH: kurze Achsschließung (`observe.py:787/809`, baselinegleich)
  verbindet zwei Rohkomponenten, setzt aber `merged_components=1` → E-40 umgangen, `SICHER` (Baseline ebenso).
  Berührende Doppelstrukturen in einer Komponente: baselinegleich `SICHER`, bekannte Grenze (→ PK-16i-2/Folgepaket).
  Laufzeit MITTEL, für Ruheauswertung vertretbar.
- **Runde 6 läuft** (Implementierer `01a1d2bd-…`, High, Auftrag `.local/prompts/pk16i1-impl-6.md`, Protokoll
  `.local/reviews/pk16i1-impl-6.log`): Komponentenherkunft durch alle Pfade, Geometrie unverändert, verlorene
  `SICHER` zählen.
- **18:22 Runde 6 fertig** (`.local/reviews/pk16i1-impl-6.md`, Worktree-WIP-Commit `d991bf2`): Herkunft aus Rohpixeln
  vor jeder Morphologie, Geometrie unverändert, alle Pfade erfasst; aber 588/727 Live-Aufrufe „mehrquellig“, alle 4
  korrekten `SICHER` verloren (SICHER faktisch abgeschafft; in der App nur Anzeige `uncertain`). **E-40a:** Herkunft
  nach baselinegleicher Rauschmorphologie, vor Achsschluss/Gruppierung/Anbindung.
- **Runde 7 läuft** (Implementierer `01a1d2bd-…`, High, Auftrag `.local/prompts/pk16i1-impl-7.md`, Protokoll
  `.local/reviews/pk16i1-impl-7.log`). Danach Managertests, Review Runde 5 frisch.
- **18:52 Runde 7 fertig** (`.local/reviews/pk16i1-impl-7.md`): Herkunft nach Rauschmorphologie; `SICHER` 0/3/0/1
  wieder wie R5, kein falsches; Felder/Positionen identisch; HB1-05 2 Quellen, 64,36 mm; Review-1–4-Gegenbeispiele
  unsicher; Codex-Tests 434 grün, 3 xfail. Manager: `test_pk16i_e40a.py` rot auf `d991bf2`, PK-16i-Tests +
  axis_safety 197 grün. **Worktree-Commit `cd40f07`.**
- **Review Runde 5 läuft seit ca. 19:00** (frisch, High, read-only, Prompt `.local/reviews/pk16i1-review-prompt-5.md`,
  Protokoll `.local/reviews/pk16i1-review-5.log`, Session `01a1d60a-c99a-7641-a895-c087cbd24a44`).
- **Review Runde 5: FREIGABE** (`.local/reviews/pk16i1-review-5.md`): alle fünf HOCH (R1 ×3, R2/R3, R4) behoben;
  Herkunftsbasis pixelgenau baselinegleich (72 Kombinationen), 120 Varianten ohne Lücke, vier `SICHER` einzeln
  bestätigt (je eine Quelle, kein Zweifel, richtiges Feld), keine Phantomtreffer. Bleibt MITTEL: Laufzeit 78/262
  > +10 ms, max. +45 ms, für Ruheauswertung vertretbar. Bekannte Grenze: berührende Darts in einer Komponente
  (baselinegleich). Hinweise für PK-16i-2: Herkunfts-/Texturzweifel durch Endumkehr, Kameraauswahl und
  Qualitätsentscheidung erhalten; Spitzenstützung und Schnittunsicherheit begrenzen widersprechende Sichten, grobe
  Fehllagen (H01, Silber S20) kennzeichnen.
- **PK-16i-1 gemergt `3b25a80`** in `feature/mvp-auto-x01`. Gesamttests auf integriertem Stand laufen dateiweise
  nacheinander mit Echtdaten (`.local/pk16j/integration-3b25a80/summary.txt`, Speicherwächter < 2 GB → Stopp).
- **Integrierte Vision-Suite 19:04–19:45 (dateiweise, Echtdaten): alles grün außer 1 Test**
  (`test_detection_axis.py::test_detached_tips_in_all_cameras_give_the_true_position` erwartet `SICHER` für abgetrennte
  Spitze, widerspricht E-40; Datei lief nach E-40 in keiner Runde). 3 xfail (PK-16c), 1 Skip (frischer Seed).
  Freier RAM konstant 9,5–9,8 GB (Nutzerfrage zur Last: Speicherabbruch 13:32 entstand bei einem einzigen
  pytest-Prozess über 37 min parallel zu Codex; dateiweise Prozesse sind die Regel). **Integration damit noch nicht
  vollständig grün.**
- **Testkorrektur läuft:** Worktree `pk16i1fix`, Branch `feature/pk16i1-axis-test` (ab `3a6e796`), Implementierer
  `01a1d2bd-…` Medium, Auftrag `.local/prompts/pk16i1-fix-1.md`, Protokoll `.local/reviews/pk16i1-fix-1.log`; danach
  kurzes frisches Review, Merge, Datei erneut. Dann PK-16i-2 (Auftrag bereit: `.local/prompts/pk16i2-impl-1.md`).
- **Testnachtrag fertig:** Lücke überlebt Rauschmorphologie (2 Quellen je Kamera), Test erwartet `UNSICHER`, alle
  geometrischen Invarianten bleiben (`.local/reviews/pk16i1-fix-1.md`); Kurzreview Codex Medium frisch (Session
  `01a1d643-ab01-7a32-b23c-e23a508a192e`): **FREIGABE** (`.local/reviews/pk16i1-fix-review-1.md`). **Gemergt `60bf21b`**,
  `test_detection_axis.py` 237 grün. **App-Suite 1183 grün, 4 übersprungen.** Integrierter Stand damit vollständig
  grün (Vision dateiweise + Nachtest, App).
- **PK-16i-2 läuft seit ca. 20:00:** Worktree `.local/worktrees/pk16i2`, Branch `feature/pk16i2-fusion` (ab
  `60bf21b`), Codex High, Session `01a1d647-d245-7d42-b84a-9664af380720`, Auftrag `.local/prompts/pk16i2-impl-1.md`,
  Protokoll `.local/reviews/pk16i2-impl-1.log`, Bericht `.local/reviews/pk16i2-impl-1.md`. Ziele: Spitzen als
  gewichtete Messung, dritte Kamera nutzen, grobe Widersprüche kennzeichnen, Silber ≤ 2 Feldfehler, Schwarz/Hand nicht
  schlechter (14/2, 78/7), kein neuer `SICHER`-Weg, E-40 erhalten, ≤ +10 ms; Ablation aller Kamerakombinationen.
  Danach: Managertests dateiweise, Review frisch High.
- **20:55 Codex-5h-Limit („try again at 10:37 PM“)** während des abschließenden Sicherheitssweeps; kein Bericht,
  uncommittet: `fuse.py` (+161), `test_detection_axis.py`, `test_detection_fuse.py` (Alttests geändert – im Review
  prüfen), neu `test_pk16i2_fusion.py`, `docs/m3/PK-16i-2-fusion.md`. Gesichert `.local/backups/pk16i2-r1-20261113/`.
  Kein Python-Prozess mehr aktiv. **Hintergrundbefehl wartet bis 22:39** und setzt dieselbe Session fort (Auftrag
  `.local/prompts/pk16i2-impl-1-resume.md`, Protokoll `.local/reviews/pk16i2-impl-1b.log`). Endet die Manager-Session
  vorher: `cd .local/worktrees/pk16i2 && codex exec resume 01a1d647-d245-7d42-b84a-9664af380720 -c
  model_reasoning_effort="high" -c sandbox_mode="workspace-write" - < <Repo>/.local/prompts/pk16i2-impl-1-resume.md`.
- **23:06 PK-16i-2 Runde 1 fertig** (Bericht `.local/reviews/pk16i2-impl-1.md`, „keine Eigenfreigabe“). Gegen R7:
  Schwarz 14/2 =, Silber 50/3 → **51/2** (Ziel), 07.11. 5/0 → **4/1** (`v0004-d1` T20→S20, 1,25 mm über Ringgrenze),
  Hand 78/7 → **77/8** (`0019_P04-02` S16→MISS: einzelne formal saubere, 26 mm falsche Spitze verdrängt gutes
  Achsenpaar). `SICHER` 0/3/0/1, kein falsches, kein neuer Weg; grobe Fehllagen gekennzeichnet (`einzelsicht_zweifel`,
  `sicht_widerspruch`, `lage_unplausibel`); Laufzeit max. +4,9 ms; Entnahmen 32/32; Ablation dokumentiert. Zwei
  bestätigte Regressionen → **Managerentscheidung: nachbessern**. WIP-Commit im Worktree **`c3f4e01`**.
- **23:15 Runde 2 gestartet** (gleiche Session, High, Auftrag `.local/prompts/pk16i2-impl-2.md`, Protokoll
  `.local/reviews/pk16i2-impl-2.log`, Bericht `.local/reviews/pk16i2-impl-2.md`): Einzelspitze darf konsistenten
  Achsschnitt nur begrenzen, nicht ersetzen; unsichere Messung darf nicht über Feldgrenze ziehen; Silber 51/2 und
  Kennzeichen halten. Danach Managertests dateiweise, Review frisch High.
- **14.11. 00:40 Runde 2 fertig** (Bericht `.local/reviews/pk16i2-impl-2.md`): beide Regressionen behoben
  (Ursache: falsche saubere Spitze zuerst gewählt bzw. gröbere Spitzenmessung 6,0 mm gegen Schnitt 3,7 mm). Werte
  Schwarz 14/2, Silber 51/2, 07.11. 5/0, Hand 78/7; keine Feldverschlechterung gegen R7; `SICHER` 0/3/0/1 unverändert;
  Kennzeichen erhalten; Laufzeit max. +4,0 ms; Codex 888 Tests grün (dateiweise). Messdaten im Worktree
  `.local/pk16i2-r2/`. **Worktree-Commit `e46d243`.** Managertests laufen (`.local/pk16j/pk16i2-r2-manager/`),
  danach Review (Prompt `.local/reviews/pk16i2-review-prompt-1.md`).
- **Managertests grün** (seriell, Echtdaten, `.local/pk16j/pk16i2-r2-manager/summary.txt`): 826 bestanden, 3 xfail,
  1 Skip über 14 Dateien (fusion, fuse, axis, machine, safety_sweep, pk16c_entnahme, pk16i_*). Rot belegt: neue Tests
  auf `c3f4e01` 36 rot/61 grün (alter Baum im Scratchpad). **Review 1 läuft** (frische Codex-Session, High,
  read-only, Protokoll `.local/reviews/pk16i2-review-1.log`).
- **Review 1: FREIGABE** (`.local/reviews/pk16i2-review-1.md`, Session `01a1d755-f325-75d0-b030-53c00633d278`):
  kein neuer `SICHER`-Pfad, Vetos erhalten, Zahlen und Hashes unabhängig nachgerechnet, Altteständerungen sachgerecht.
  Einziger Befund **NIEDRIG**: `fuse.py:403` `budget ** 2` wirft `OverflowError` bei extremem endlichem Budget
  (1e200, synthetisch, kein Echtdatenfall) → kleiner Nachtrag offen. **Integriert als `88618a8`** in
  `feature/mvp-auto-x01`. Gesamttests dateiweise laufen (`.local/pk16j/integration-88618a8/summary.txt`).
- **Integrierte Gesamttests grün** (seriell, Echtdaten): Vision 67 Dateien + App = 3994 bestanden, 4 xfail, 5 Skips,
  0 Fehler; App allein 1183 grün, 4 Skips. E-38-Kriterien erfüllt (Schwarz 11 von 13 Feldfehlern behoben, Hand 78 ≥ 75,
  Silber 2 Fehler, kein falsches `SICHER`, Entnahmen 32/32, ≤ +10 ms).
- **PK-16k gestartet** (Kameraausfall-Matrix im Worker + NIEDRIG-Nachtrag Overflow `fuse.py:403`): Worktree
  `.local/worktrees/pk16k`, Branch `feature/pk16k-ausfall` ab `88618a8`, Codex High, Session
  `01a1d783-eff0-7422-9e12-7c2f2e6f1ac3`, Auftrag `.local/prompts/pk16k-impl-1.md`, Protokoll
  `.local/reviews/pk16k-impl-1.log`, Bericht `.local/reviews/pk16k-impl-1.md`. Danach Managertests, Review frisch High,
  dann PK-18c, PK-18b, PK-18a, PK-16j-b, PK-16g.
- **14.11. 02:13 PK-16k Runde 1 fertig** (Bericht `.local/reviews/pk16k-impl-1.md`, Doku
  `docs/m3/PK-16k-kameraausfall.md`; Worktree-Commit **`f8baa8c`**). Matrix 232 Fälle Vision + 36 App, 797 Tests grün
  (einzeln). Behoben: Teil A Overflow (`fuse.py:399`), MITTEL veraltete Einzelzeit je Kamera (`source.py:75`), HOCH
  Doppelbuchung bei zeitversetzten komplementären Sichten → neue Sperre `UNBEKANNT/kamera_zuordnung_unklar`
  (`machine.py:607`, `_unassigned_complement`). Offene Produktfragen: Nachtrag nicht erkannter Würfe nach Ausfall
  (manuell vs. Abgleichdialog); automatisches Wiederöffnen nach USB-Abziehen (heute Worker-Neustart).
  **Managerbedenken:** Die Sperre könnte bei eng gruppierten echten Darts fälschlich greifen (Einzelsicht-Achse nahe
  Altdart). Prüfung: Live-Replay mit PK-16k-Code gegen PK-16i-2 (`.local/pk16j/pk16k-live`, `pk16k-compare-live`).
  **Ergebnis:** 244 Captures, 0 Feldwechsel, 0 verlorene/zusätzliche Treffer, Sperre greift nie (Replay umgeht
  `feed`-Gates). Managertests seriell grün: 15 Dateien, 1064 bestanden, 3 xfail, 1 Skip
  (`.local/pk16j/pk16k-manager/summary.txt`). **Review 1 läuft** (frische Codex-Session High read-only, Prompt
  `.local/reviews/pk16k-review-prompt-1.md`, Protokoll `.local/reviews/pk16k-review-1.log`).
- **Review 1 PK-16k: NACHBESSERN** (`.local/reviews/pk16k-review-1.md`, Session `01a1d7b1-f3dc-7a13-b5a8-70113f3811d9`):
  HOCH Doppelbuchung bei zeitversetzten Sichten mit gemeinsamer Kamera (auch Basis, 501 → 461 über Bridge/SQLite);
  NIEDRIG Reset direkt nach Sperre wirkungslos; NIEDRIG Sperre bei dichten T20-Gruppen 18/20 (synthetisch). Bestätigt:
  Frische je Kamera ok (`time.monotonic`), Overflow-Fix basisgleich, Matrix echt, Wiederverbindung F-23 offen.
  **Managerrichtung:** Ursache (zeitlich versetzte Kamerabilder im ausgewerteten Satz) beheben – nur Sätze auswerten,
  in denen jede Kamera nach Bewegungsende + Ruhe aufgenommen hat; Sperre nur Rückfall, ohne Versetzung 0/20 Sperren;
  Latenz ≤ +0,3 s. **Runde 2 läuft** (gleiche Session `01a1d783-…`, Auftrag `.local/prompts/pk16k-impl-2.md`,
  Protokoll `.local/reviews/pk16k-impl-2.log`).
- **02:47 Codex-5h-Limit („try again at 3:39 AM“)** in der Analysephase, Worktree unverändert (`f8baa8c`).
  **Hintergrundbefehl wartet bis 03:41** und setzt dieselbe Session fort (Auftrag `.local/prompts/pk16k-impl-2-resume.md`,
  Protokoll `.local/reviews/pk16k-impl-2b.log`). Endet die Manager-Session vorher: `cd .local/worktrees/pk16k && codex
  exec resume 01a1d783-eff0-7422-9e12-7c2f2e6f1ac3 -c model_reasoning_effort="high" -c sandbox_mode="workspace-write"
  - < <Repo>/.local/prompts/pk16k-impl-2-resume.md`.
- **04:44 PK-16k Runde 2 fertig** (Bericht `.local/reviews/pk16k-impl-2.md`; Worktree-Commit **`9a9d9d1`**). Ursache:
  Worker reichte Einzelzeiten je Kamera nicht an `feed` weiter. Jetzt Zeitbarriere (alle Kameras nach letzter Bewegung
  + Ruhe), vorgemerkter Reset, Überlappungsschutz. Doppelbuchung 461 → 481 (ein Dart); dichte Gruppen getrennte Würfe
  0/20 (R1 18/20); schneller Sichtwechsel weiter 18/20 Rückfallsperre; Latenz bis +0,4 s bei 0,4 s Versatz.
  Live-Replay 244/244 exakt gleich. Codex 927 Tests grün. **E-41** (Grenzen vorläufig angenommen, Prüfpunkt im
  nächsten Spieltest). Managertests laufen (`.local/pk16j/pk16k-r2-manager/`), danach Review 2
  (`.local/reviews/pk16k-review-prompt-2.md`).
- **Managertests R2: 1 Echtdaten-Regression.** `test_detection_motion.py::test_real_replay_without_repeating_the_last_frame_reaches_rest`
  rot auf `9a9d9d1` (grün auf `88618a8`): 6 echte Hand-Szenen enden `GESPERRT` (P03-03, H01A-02..05, H20C-03).
  Codex hatte die Datei nicht ausgeführt. Übrige 15 Dateien grün (`.local/pk16j/pk16k-r2-manager/summary.txt`).
  **Runde 3 läuft** (gleiche Session, Auftrag `.local/prompts/pk16k-impl-3.md`, Protokoll
  `.local/reviews/pk16k-impl-3.log`): Ursache je Szene, allgemein beheben, alle Echtdaten-`feed`-Tests einzeln.
- **06:24 Codex-5h-Limit („try again at 8:41 AM“)** in Runde 3; uncommittet `machine.py`, `test_pk16k_camera_outage.py`,
  Doku, gesichert `.local/backups/pk16k-r3-20261114/uncommitted.patch`. **Hintergrundbefehl wartet bis 08:43** und setzt
  dieselbe Session fort (Auftrag `.local/prompts/pk16k-impl-3-resume.md`, Protokoll `.local/reviews/pk16k-impl-3b.log`).
  Endet die Manager-Session vorher: `cd .local/worktrees/pk16k && codex exec resume 01a1d783-eff0-7422-9e12-7c2f2e6f1ac3
  -c model_reasoning_effort="high" -c sandbox_mode="workspace-write" - < <Repo>/.local/prompts/pk16k-impl-3-resume.md`.
- **09:05 Runde 3 fertig** (Bericht `.local/reviews/pk16k-impl-3.md`; Worktree-Commit **`55b419e`**). Ursache: `feed`
  ohne Einzelzeiten galt nie als zeitlich getrennte Episode, plus Wackelveto ohne spätere Bewegung → Fehlsperren
  (H01A-02 vererbt auf -03..-05). Fix `machine.py:94,261,318,760,908`. Alle 6 Szenen in Ruhe; Sperrquoten/Latenz
  wie R2; Live-Replay 244/244 gleich; Codex 986 Tests grün (14 Dateien inkl. aller Echtdaten-`feed`-Tests).
  Managertests grün (7 Dateien, 614 bestanden, 3 xfail; `.local/pk16j/pk16k-r3-manager/`). **Review 2 läuft**
  (frische Session High read-only, Prompt `.local/reviews/pk16k-review-prompt-2.md`, Protokoll
  `.local/reviews/pk16k-review-2.log`).
- **Review 2 PK-16k: NACHBESSERN** (`.local/reviews/pk16k-review-2.md`, Session `01a1d925-81b3-7102-8608-eb66aab5d983`).
  Reset und dichte Gruppen behoben. **HOCH 1:** Zeitbarriere zählt Vollbild-Rauschpixel (`machine.py:294`) → im
  Live-Pfad `feed_timed` nie Ruhe, keine Treffer (echte H01A-02-Bursts 307–439 Rauschpixel); Tests nutzen nur `feed`.
  **HOCH 2:** Zeitabstand allein schaltet Doppelbuchungsschutz ab (`machine.py:765`; 1,8 s Verzögerung → 501 → 461).
  **Runde 4 läuft** (gleiche Session, Auftrag `.local/prompts/pk16k-impl-4.md`, Protokoll
  `.local/reviews/pk16k-impl-4.log`): Barriere mit `_moved`-Kriterium, Echtdatentests auch über `feed_timed`, Episode
  nur mit gemeinsamer Bewegung aller sehenden Kameras, im Zweifel Sperre statt Doppelbuchung.
- **10:40 Codex-WOCHENLIMIT („try again at Nov 20th, 2026 2:42 AM“)** mitten in Runde 4 (Prüfblock lief). Kein
  Bericht. Stand gesichert: `.local/backups/pk16k-r4-20261114/` und Worktree-WIP-Commit **`f542cd4`** (ungeprüft, nicht
  integrieren). Codex-Notizen `.local/worktrees/pk16k/.local/pk16k-r4/progress.md`: alle 6 Echtszenen in `feed` und
  `feed_timed` in Ruhe mit Treffern; Matrix 499 grün, Maschine/Worker/Entnahme grün; **offene Frage an den Manager:**
  `test_detection_motion.py` 2 rot bei `0008_P02-02-before` (Rohbilder mit 102 s Aufzeichnungslücke, Produktion
  sperrt mangels gemeinsamer Bewegung, vererbt auf 0009/0010) – Testvertrag des Replays über Aufzeichnungslücken
  klären (Vorschlag Manager: Lücke > `max_frame_gap_s` = Ausfall/Neustart im Replay abbilden, Assertion nicht lockern).
  Kein Python-/Codex-Prozess aktiv. Integrierter Stand `feature/mvp-auto-x01` = `88618a8` (+Doku) grün; PK-16k nicht
  integriert. **Nutzerentscheidung E-42: bis 20.11. 02:42 warten**, dann fortsetzen: `cd .local/worktrees/pk16k && codex exec resume 01a1d783-eff0-7422-9e12-7c2f2e6f1ac3 -c model_reasoning_effort="high" -c sandbox_mode="workspace-write" - < <Repo>/.local/prompts/pk16k-impl-4-resume.md > <Repo>/.local/reviews/pk16k-impl-4b.log 2>&1` (Auftrag enthält Managerantwort zur P02-Frage). Danach Managertests inkl. `feed_timed`-Echtdatentests, Review 3 frisch High.

## Stand 13.11.2026, 02:45 MEZ: GO erteilt, Umsetzung läuft (neue Manager-Session)

Nutzerauftrag „Autonome Entwicklungsleitung fortsetzen“ (E-38): Plan freigegeben, Codex-Wochenlimit vom Nutzer
zurückgesetzt, **Codex `gpt-6.1-sol` wieder Implementierer und Reviewer** (Low/Medium/High nach Schwierigkeit; Review
frisch und read-only, High bei Erkennung/Fusion/Kamera/Zustand). **Höchstens eine Codex-Session zugleich**, keine
volle Vision-Suite parallel. Opus nur Ersatz. Bestandsaufnahme: Vorsession hat nur Dokumente geändert, kein Code,
keine Agenten; alle Worktrees sauber übernommen.

- **Sicherung ERLEDIGT (03:02):** Generation `Z:\LocalDartsBackups\CustomDartSoftware\2026-11-13_live501`,
  `manifest.json` `complete=true`, 3916 Dateien, 2,46 GB, alle SHA256-geprüft (Datensätze 2041, Kalibrierung 40,
  Captures 1827 aus allen 7 Sitzungen vom 07.11. und 13.11., Berichte 6, DB-Snapshot 2); Stichprobe des Managers
  25 Dateien vom Ziel gegen Manifest ohne Abweichung. Protokoll `.local/live501/backup-logs/2026-11-13_live501-7125db4f….log`.
  Nutzer informiert, zweiter PC darf aus. Freigabe galt nur für diese Sicherung; keine weiteren Netzwerktransfers.
- **PK-16h FERTIG, gemergt `6127211`** (Worktree `pk16h`, Commit `fa84329`): `ReferenceRecapture.ensure_unchanged`
  prüft nach der Archivierung Unverändertheit (Generation, Stempel, Identität) statt Alter; Kamerastatus und
  `TIMEOUT_S` (10 s ab Beginn) begrenzen weiter. Implementierung Codex Medium (Session `01a1d291-…`, Bericht
  `.local/reviews/pk16h-impl-1.md`), Review Codex High frisch und read-only: **Runde 1 FREIGABE, keine Befunde**
  (`.local/reviews/pk16h-review-1.md`; Probe mit echtem Workercode: 1,5 s Archivierung gelingt, Folgebildsatz,
  Bewegung während Archivierung und alle Abbruchpfade geprüft). Tests: `test_reference_recapture.py` 125 (Manager
  nachgeprüft), `test_live.py` 69 (Codex). Volle Vision-Suite erst bei der Integration von PK-16i. **Offen: Prüfpunkte
  7–9 am Board** (nach Licht und Bereitschaft).
- **PK-16j-a FERTIG, gemergt `9184bc1`** (Worktree `pk16ja`, Commits `f1141eb`, `f7c0139`): Replay-Werkzeug
  `vision/tools/pk16j_replay.py` (`run`, `compare`, `--cameras`, `--session`, Wahrheitsregeln
  `pk16j_truth_rules.json`), `pk16_live_auswertung.py` repariert, Doku `docs/m3/PK-16j-replay-werkzeug.md`.
  Implementierung Codex Medium (Session `01a1d2a1-5952-7642-aef9-cc4b47ba88a8`), Review Runde 1 NACHBESSERN (MITTEL:
  Verlust/Zusatz bei fehlenden Zeilen nicht gezählt), Runde 2 **FREIGABE** (`.local/reviews/pk16ja-review-{1,2}.md`).
  Tests 56 + 33 grün (Manager nachgeprüft). **Baseline `.local/pk16j/baseline-4a7a2fa/`** (Erkennung unverändert):
  Schwarz 90 Darts, bestätigte Felder 3 richtig / 13 falsch (live 2/14; eine Rekonstruktionsabweichung `v0005-d1`
  S1→T1, kein Fortschritt); Silber 49/4; 07.11. 1/4. Replay reproduziert 174 von 177 Livefeldern, 151 Positionen
  innerhalb 1 mm (Startreferenz und Zwischenbilder nicht archiviert). `_evaluate` median rund 215 ms je Bildsatz.
  Grenze: `--cameras` misst die Erkennung mit kleinerem Kamerasatz, nicht das Worker-Verhalten bei Kameraausfall.
- **PK-16i-1 LÄUFT:** Worktree `.local/worktrees/pk16i1`, Branch `feature/pk16i1-maske` (ab `9184bc1`), Auftrag
  `.local/prompts/pk16i1-impl-1.md` (Bruchstücke entlang der Dartachse zusammenführen, TDD, Vorher-Nachher mit
  Replay und Hand 85, volle Vision-Suite durch Codex am Ende). Codex **High**, gestartet ca. 03:35, Protokoll
  `.local/reviews/pk16i1-impl-1.log` (Session-ID im Kopf), Bericht `.local/reviews/pk16i1-impl-1.md`, Messläufe
  `.local/pk16j/pk16i1-*`. Danach Review Codex High, frisch, read-only.
  **Runde 1 fertig 05:17** (Session `01a1d2bd-16ef-73d1-bd6f-6e65c8d47860`, Zwischencommit im Worktree, ungeprüft;
  Bericht `.local/reviews/pk16i1-impl-1.md`, Doku `docs/m3/PK-16i-1-maskenzusammenfuehrung.md` im Worktree):
  bestätigte Felder richtig/falsch Schwarz 3/13 → **14/2** (11 repariert, 0 verschlechtert), Silber 49/4 → **51/2**
  (3 repariert, 1 verschlechtert), 07.11. 1/4 → 5/0, Hand 85 70 → **74**; drei Achsen Schwarz 74 → 87 von 90, Silber
  31 → 53 von 53; `nicht_laenglich` Silber S16 18 → 0; Spitze > 40 mm Schwarz 10/12/3 → 2/1/1 von 16. `SICHER`
  unverändert, keines falsch. Gesamtsuite 2541 bestanden, 4 xfail, 37 min; Hand-Entnahmen 32/32. `fuse.py`,
  `machine.py` unverändert. **Offen (Runde 2 läuft seit 05:20, Auftrag `.local/prompts/pk16i1-impl-2.md`, gleiche
  Session):** Laufzeitspitzen (32 von 262 Bildsätzen über +10 ms, max. +267 ms; Median schneller), Altdartkaskade
  (Hand `0050_HB2-02`, `0051_HB2-03`, `0079_H07A-02` Feld verschlechtert). Silber `v0013-d3` MISS→S18 ist Paarwahl
  → PK-16i-2. Messläufe Runde 1 `.local/pk16j/pk16i1-final2*`, Runde 2 `.local/pk16j/pk16i1-r2-*`.
  **05:29 Codex-5h-Limit erreicht („try again at 7:31 AM“), Runde 2 unterbrochen.** Im Worktree liegen
  unvollständige, uncommittete Änderungen auf `b9161d7` (`observe.py`, `config.py`, neu `test_pk16i_budget.py`) –
  nicht anfassen, nicht selbst fertigstellen (E-39). Ein Hintergrundbefehl der Manager-Session wartet bis 07:34 und
  setzt dann dieselbe Session fort (`codex exec resume 01a1d2bd-… - < .local/prompts/pk16i1-impl-2-resume.md`,
  Protokoll `.local/reviews/pk16i1-impl-2b.log`, Bericht `.local/reviews/pk16i1-impl-2.md`). Endet die
  Manager-Session vorher, diesen Befehl nach 07:31 von Hand neu starten. Bis dahin keine Managerarbeit nötig.
  **Runde 2 fertig 08:58** (automatisch fortgesetzt, Bericht `.local/reviews/pk16i1-impl-2.md`, Worktree-Commit
  nach `b9161d7`, ungeprüft): bestätigte Felder Schwarz **15/1**, Silber **50/3**, 07.11. 5/0, Hand 85 **79/6**;
  Laufzeit nur noch 1 Bildsatz über +10 ms (Hand `H01A-01` +93 ms, viele Komponenten), sonst schneller als Baseline.
  Ursache der „Altdartkaskade“ war fehlerhafte Gruppierung, behoben in `observe.py`; `machine.py`/`fuse.py`
  unverändert. Gesamtsuite 2579 bestanden, 1 Skip, 4 xfail; Entnahmen 32/32; kein falsches `SICHER`. Verbleibend:
  Schwarz 2 `v0005-d2` S12→S5, Silber `v0008-d2` (R1-Reparatur verloren, 2,6 mm), Hand `H07A-02` D7 statt S7,
  Hand `HB1-05` 165 mm (vorher 64 mm), Silber `v0013-d3` MISS→S18 (S20-Spitze 94 mm falsch) → Themen für PK-16i-2.
  Messläufe `.local/pk16j/pk16i1-r2-*`. **Review Codex High läuft seit 09:00** (Prompt
  `.local/reviews/pk16i1-review-prompt-1.md`, Bericht `.local/reviews/pk16i1-review-1.md`). Nächstes Codex-Limit
  beachten: bei „usage limit“ Resetzeit aus dem Protokoll lesen und warten.
  **Review Runde 1 (09:12): NACHBESSERN, drei HOCH, alle berechtigt** (`.local/reviews/pk16i1-review-1.md`):
  (1) zwei kollineare vollständige Darts werden zu einem `ok` zusammengeführt, mit Reststück über
  `DetectionMachine.feed` sogar `UNSICHER → SICHER`; (2) Texturzweifel der Hauptkomponente geht nach Gruppierung
  verloren; (3) Hand `HB1-05` 64 → 165 mm ist Segmentierungsregression ohne Gruppierung (entfernte kurze
  Achsschließung ändert den Hauptflächenfit). Zahlen vom Reviewer unabhängig bestätigt (Schwarz 15/1, Silber 50/3,
  07.11. 5/0, Hand 79/6; kein falsches `SICHER` in den Messdaten). Hinweis für PK-16i-2: Spitzenstützung und
  Schnittunsicherheit gemeinsam, grob widersprechende Sicht (Silber S20) kennzeichnen, Gruppen- und Texturzweifel
  bis zur Qualitätsentscheidung erhalten. **Runde 3 des Implementierers läuft seit 09:15** (gleiche Session,
  Auftrag `.local/prompts/pk16i1-impl-3.md`, Bericht `.local/reviews/pk16i1-impl-3.md`, Messläufe
  `.local/pk16j/pk16i1-r3-*`); Worktree-Stand `3605a84`. Danach Review Runde 2 (frische Session, High).
- **Reihenfolge danach:** PK-16i-1 (Maske, Codex High) → PK-16i-2 (Fusion, Codex High) → Integration, Gesamtsuiten,
  Sicherheits-Sweep mit frischem Seed, Kamera-Ablation und Ausfallfolgen (Nutzerauftrag §6) → PK-18c, PK-18b, PK-18a,
  PK-16j-b, Wortlaut „Weiter“, PK-16g. Erfolgskriterien: Nutzerauftrag §7 (in `docs/TASKS.md` bei PK-16i).
- **Codex-5h-Limit (Nutzer, 13.11. ca. 03:05, E-39):** Ist das Limit erschöpft, auf den Reset warten und dieselbe
  Codex-Session fortsetzen (`codex exec resume <id>`). Aufgaben nicht selbst und nicht durch Opus/Claude-Agenten
  beenden; Claude-Limits sparsam nutzen. In der Wartezeit keine tokenintensive Managerarbeit.
- **Kamerasperre (Nutzer, 13.11. ca. 02:50):** Lichtring und Raumlicht sind bis auf Weiteres aus. Keinerlei
  Kamerazugriff (auch kein Geräte-Probing, kein `Start-Live501.ps1 -Live`, keine Tests mit echten Kameras), bis der
  Nutzer Licht und Bereitschaft meldet. Kameraabhängige Aufgaben zurückstellen; nur Replay, Simulation, Offline-Tests.
- **Wartet auf Nutzer:** Board-Bestätigung PK-16h (Prüfpunkte 7–9) und Spieltest nach PK-16i, erst nach Bereitschaft.

## Stand 13.11.2026, später: PK-16i-Analyse fertig, Plan lag beim Nutzer (GO inzwischen erteilt, siehe oben)

Manager Fable 5.2 (Effort medium), Nutzerauftrag „Entwicklungsleitung nach dem zweiten Live-Spieltest“. Phase 1
(nur Analyse und Plan) abgeschlossen; **kein Produktivcode geändert, keine Agenten gestartet**. Uncommittet:
`docs/m3/PK-16i-ursachenanalyse.md` und dieser Abschnitt.

- **Ursache der Feldfehler belegt** (`docs/m3/PK-16i-ursachenanalyse.md`): Maske reißt am dunklen Barrel ab, Spitze
  70–125 mm zu kurz, Achse nur aus Flight/Schaft und dadurch 9–14 mm quer daneben; Fusion verwirft deshalb die
  dritte Kamera (74 von 90 Darts hatten drei Achsen) und wählt Paare ohne Spitzenstützung. Gleiches Muster auf den
  85 Handplatzierungen. Skripte und Ausgaben `.local/pk16i/`.
- **PK-16h geprüft:** `live.py:841` ruft `_stamps(..., self._clock())`; `frame_metadata` beschreibt die zuletzt
  gelieferten Bilder, die Stempel sind nach der Archivierung also unverändert, aber älter als 1 s. Reparatur:
  Schlussprüfung auf Gleichheit von Generation/Stempel/Identität ohne Altersgrenze; Gesamtdauer bleibt durch
  `TIMEOUT_S` und Kamerastatus begrenzt.
- **Geplante Pakete (erst nach GO):** PK-16h → PK-16j-a (Replay-Messwerkzeug für Live-Captures) → PK-16i-1
  (Maske entlang der Achse vervollständigen) → PK-16i-2 (Fusion mit Spitzenstützung, Kennzeichnung unplausibler
  Lagen) → Integration; danach PK-18c, PK-18b, PK-18a (bisher doppelt vergeben als PK-17a–c), PK-16j-b, PK-16g.
- **Spieltest 3 (silberne Barrels, 13.11., 02:00–02:16, unveränderte Software):** 53 Darts, 4 Feldfehler (8 % gegen
  16 %), zu kurze Spitzen 0–4 % statt 25–39 %; Analyse bestätigt. Neu: Maske reißt am hellen Schaft, S16
  `nicht_laenglich` 19 von 53; Paar S15+S20 radial schlecht bestimmt. Strategie angepasst (Nachtrag in der
  Ursachenanalyse): A = Bruchstücke farbunabhängig zusammenführen, B = Spitzen als gewichtete Messung. Daten: Match
  `faf7b1cc…`, Captures `2026-11-13T010023…`, Protokoll `.local/pk16-spieltest3/`. Server beendet, keine Prozesse.
  Wahrheit: alle 53 Darts vom Nutzer geprüft (korrigiert oder implizit bestätigt). Sicherung auf `Z:` offen.
- **Regeln dieses Auftrags:** Codex-Wochenlimit erschöpft, keine Codex-Aufrufe; Claude-Agenten (Sonnet einfach,
  Opus komplex), Review durch Opus in frischer Session; ein Agent zugleich; kein Netzlaufwerktransfer ohne Freigabe
  (`Z:` am 13.11. weiter nicht erreichbar).

## Stand 13.11.2026, 01:20 MEZ: Zweiter Spieltest durchgeführt

Manager-Session (Opus 5.5) hat den Live-Test geleitet; keine Codeänderung, keine Codex-Aufträge, keine Agenten.
Branch `feature/mvp-auto-x01`, Code unverändert `dc2010f`, nur Doku-Commit dazu. Server geordnet beendet, keine
Python-Prozesse mehr. Ergebnis: `docs/m3/PK-16-spieltest-2-ergebnis.md`; Rohprotokoll `.local/pk16-spieltest2/`.

- Bestanden am Board: Entnahme (PK-16c), Teilentnahme, Hand vor Board, Fehlwurf, Korrektur, vollständiges 501 DO (zweimal).
- Nicht bestanden: Leerbild-Neuaufnahme (PK-16b) → **PK-16h**, Ursache `live.py:841` (Stempelalter nach Archivierung).
- Treffergenauigkeit ungenügend → **PK-16i** (Priorität 1 des Nutzers); Fehler korrelieren mit Kamera-Spread, fast nur
  Zwei-Kamera-Darts.
- Neue Nutzerwünsche: PK-17a (Kamera-Vorwärmen beim Werkzeugstart), PK-17b (Korrektur per Drag-and-drop/Lupe/Pfeiltasten),
  PK-17c (Checkout-Vorschläge). Nebenbefunde PK-16j.
- Daten: App-Daten vom 07.11. vorab kopiert nach `%USERPROFILE%\LocalDartsData\snapshots\live501-app-vor-2026-11-13`.
  **Sicherung offen:** `\\192.168.178.41\DevShare` (Z:) nicht erreichbar. Nach Erreichbarkeit und Nutzerfreigabe:
  `powershell -ExecutionPolicy Bypass -File tools\Backup-Live501.ps1 -Generation 2026-11-13_live501 -Transfer`
  (neue Generation nötig; Standard ist die vom 07.11.).

### Sofort weiter
1. Sicherung, sobald Ziel erreichbar und vom Nutzer freigegeben.
2. PK-16h (klein, Codex-Implementierung + unabhängiges Review), danach Prüfpunkte 7–9 erneut am Board.
3. PK-16i: Ursachenanalyse der 14 Feldfehler an den Captures (Manager-Analyse, dann Plan); PK-17a–c einplanen.

## Nachtrag 12.11.2026, 18:10 MEZ: Skill /handoff (E-36)

Separate Hintergrund-Session (nicht die PK-16b-Manager-Session) hat den Skill `/handoff` gebaut und lokal auf `feature/mvp-auto-x01` committet: `.claude/skills/handoff/SKILL.md`, `.claude/hooks/session_handoff.py`, `.claude/hooks/claude-manager.ps1`, Hook-Erweiterung in `context_guard.py` (SessionStart `startup`, SessionEnd) und `.claude/settings.json`. Tests: 33 Einheitstests grün (`python -I -m unittest discover -s .claude/hooks/tests`), echte Wechsel nur im Testprojekt `.local/handoff-test/e2e` mit Haiku; die PK-16b-Arbeit wurde nicht berührt. Bedienung und Grenzen: `.claude/hooks/README.md`, Abschnitt „/handoff“. Der PK-16b-Stand unten gilt unverändert.

## Stand 12.11.2026, spätabends: PK-16b integriert, WARTET AUF NUTZER (Spieltest)

Manager-Session Fable 5.2 (Effort medium), Nutzerauftrag „Autonome Entwicklung fortsetzen“ vom 12.11. Dieser Abschnitt
ist der gültige Stand; die Abschnitte darunter sind Verlauf.

**Nutzerregeln bis auf Weiteres:** höchstens eine Codex-Session zugleich; keine volle Vision-Suite parallel zu Codex;
Tests nacheinander; keine Kameratests ohne Bereitschaftsmeldung; `/handoff` löst nur der Nutzer aus; kein Push, kein
Merge nach `main`.

**Branch:** `feature/mvp-auto-x01`, Merge **`df41192`** (PK-16b) plus Doku-Commit. Enthält PK-16a, b, c, d, alle mit
unabhängiger Codex-FREIGABE. Es laufen keine Agenten und keine Hintergrundprozesse.

**PK-16b, Verlauf dieser Session** (Einzelheiten `docs/reviews/PK-16.md`, Fehlerpfad-Tabelle `docs/m3/PK-16b-leerbild.md`):
- Unterbrochener Stand im Worktree `pk16b2` gesichert (`.local/pk16b/pk16b2-uncommitted-2026-11-12-vor-fortsetzung.patch`),
  Codex-Session `01a1cfd4-d49f-73b0-85db-508b262d46c9` fortgesetzt, Commit `2f726cc`.
- Review 5 NACHBESSERN (2 MITTEL, UI-Zuordnung) → **E-37**: UI erzeugt die `request_id` selbst → `30e7986`.
- Review 6 NACHBESSERN (1 MITTEL, alter Timer trifft wiederverwendete Kennung) → Kennungen je Bridge einmalig, Timer
  an Anfragenummer gebunden, zusätzlich neue Bindung je Anfrage → `5a9e258`.
- **Review 7 FREIGABE** ohne Befunde → `git merge --no-ff`, `df41192`.
- Aufträge `.local/prompts/pk16b-impl-5b.md`, `-6.md`, `-7.md`; Reviewprompts und Berichte
  `.local/reviews/pk16b-review-prompt-5..7.md`, `pk16b-review-5..7.md`.

**Gemessen auf `df41192` (Dell, 12.11.):** Vision voll mit Echtdaten und Live-Captures 2404 grün, 1 übersprungen,
4 `xfail` (38 min, `.local/pk16b/vision-voll-df41192.txt`); App 1183 grün, 4 übersprungen; Node 296 grün.
Datensatzvergleich (85 Platzierungen, Automat, Szene, Frame 0): alle 85 Ergebnisse identisch zur Vergleichsbasis
`.local/pk16c/results/pk14-automat-szene-f0-main-080421` (neu: `.local/pk16b/results/automat-szene-f0-df41192`;
Aufruf braucht `PYTHONPATH=<Repo>\vision\src`).

**Testanleitung:** `docs/m3/PK-16-spieltest-anleitung.md`, mit Knopf- und Meldungstexten von `df41192` abgeglichen.

### Sofort weiter
1. **Warten auf den Nutzer:** Bereitschaft und Licht für den zweiten Spieltest (vollständiges 501 Double Out).
   Start erst danach: `powershell -ExecutionPolicy Bypass -File tools\Start-Live501.ps1 -Live`.
2. Nach dem Test: Notizen des Nutzers und Captures auswerten (PK-16a-Werkzeug), Befunde einordnen.
3. Ohne Hardware möglich, aber nicht vor dem Test nötig: Wortlaut „Weiter“ in den Meldungen an den Knopf
   „Nächster Spieler · manuell bestätigen“ angleichen (klein, `logic.js`, Worker-Meldung); PK-16f (Vorschlag bei
   `UNSICHER`), PK-16g (Lageausgleich), PK-16e (Masken, braucht bestätigte Würfe). Der Nutzer will den Hardwaretest
   nicht durch weitere Erkennungsoptimierung verzögern.
4. Worktrees `pk16b`, `pk16b2` und ältere gemergte sind entfernbar, aber nur auf Nutzerwunsch.
## Stand 12.11.2026, 14:20 MEZ: Fable 5.2 leitet, PK-16c integriert, PK-16b in Nachbesserung

**Auftrag:** Nutzerauftrag 11.11.2026 (E-30): Fable 5.2 ist Manager und arbeitet eigenständig bis zur nächsten
Nutzeraktion; Codex implementiert, testet und prüft (Review immer in anderer, frischer Session). Ziel: vollständiges
501-Double-Out-Spiel mit automatischer Erkennung, Korrektur und zuverlässiger Bestätigung durch Entnahme.
**Hardware:** Lichtring und Beleuchtung sind seit 11.11. aus (Nutzer abwesend). Keine Kameratests, bis der Nutzer
Bereitschaft und Licht meldet. Bisher war keine Kamera nötig.

**Branch:** `feature/mvp-auto-x01` (`3ea26a5` plus Doku), kein Push, kein Merge nach `main`. Uncommittet nur die zwei
Auftragsdateien im Stamm.
**Integriert und freigegeben:** PK-16a, PK-16d, **PK-16c** (Review Runde 4 FREIGABE, gemergt `3ea26a5`; Leerradius
wieder 350 mm). Suiten: PK-16c-Branch voll mit Echtdaten 2311 grün, 1 rot (bekannter Replaytest, im Hauptbranch
`xfail`), 3 `xfail`; integrierter Stand gezielt 79 grün, 4 `xfail`; App 1112 grün, 4 übersprungen.
**Laufend (gestartet 14:20):** Codex-Implementierer für PK-16b im Worktree `.local/worktrees/pk16b2`
(Branch `feature/pk16b-leerbild-v2`, Merge-Commit der ersten Fassung liegt vor), Auftrag
`.local/prompts/pk16b-impl-2.md`, Bericht `.local/reviews/pk16b-impl-2.md`, Protokoll `pk16b-impl-2.log`.
Der Hintergrundbefehl hängt an der Manager-Session. Fehlt der Bericht und ist der Worktree unverändert, neu starten
(Bash): `cd <Repo>/.local/worktrees/pk16b2 && codex exec -s workspace-write -c model_reasoning_effort="high" -o
<Repo>/.local/reviews/pk16b-impl-2.md - < <Repo>/.local/prompts/pk16b-impl-2.md > <Repo>/.local/reviews/pk16b-impl-2.log 2>&1`.
Achtung bei Vergleichsläufen gegen alten Quellcode: `vision/pyproject.toml` setzt `pythonpath = ["src"]`; mit
`-o "pythonpath=<anderer src-Ordner>"` übersteuern.

**Nachtrag 14:35 Uhr:** PK-16b-Nachbesserung von Codex geliefert, vom Manager geprüft (Vision 101, Node 55, App 1124
grün; 2 Backup-Skript-Tests brauchen `app/.venv` und sind nur im Hauptverzeichnis grün) und im Worktree `pk16b2`
committet. **Review Runde 2 läuft** (`.local/reviews/pk16b-review-prompt-2.md` → `pk16b-review-2.md`); fehlt der
Bericht, mit diesem Prompt neu starten (read-only, Effort high). Entwurf der Testanleitung:
`docs/m3/PK-16-spieltest-anleitung.md` (nach dem Merge von PK-16b gegen die echte Oberfläche abgleichen:
Knopf- und Meldungstexte).

**Nachtrag 15:00 Uhr:** PK-16b Review Runde 2: NACHBESSERN (2 HOCH, 1 MITTEL, 1 NIEDRIG, alle berechtigt; siehe
`docs/reviews/PK-16.md`). Codex-Session des Implementierers fortgesetzt mit `.local/prompts/pk16b-impl-3.md`
(Protokoll `.local/reviews/pk16b-impl-3.log`; Session-ID steht im Kopf von `pk16b-impl-2.log`). Danach: Manager
prüft und committet, Review Runde 3 (Prompt aus Runde 2 anpassen: Umfang ab dem letzten Commit, Befunde der Runde 2).

**Nachtrag 15:40 Uhr:** PK-16b Runde-2-Befunde behoben und committet (Vision 150 grün, 3 `xfail`; Node 55; App 1135
grün). Review Runde 3: NACHBESSERN mit zwei neuen MITTEL-Befunden (Steuerthread stirbt bei Journalfehler im
Timeout-Pfad; Knopf bleibt nach Serverneustart gesperrt). Codex-Session `01a1cfd4-d49f-73b0-85db-508b262d46c9`
fortgesetzt mit `.local/prompts/pk16b-impl-4.md` (Protokoll `pk16b-impl-4.log`). Danach: Manager prüft und committet,
Review Runde 4 (Prompt `.local/reviews/pk16b-review-prompt-3.md` als Vorlage, Umfang ab letztem Commit, Befunde aus
`pk16b-review-3.md`).

**Nachtrag 16:20 Uhr:** PK-16b Runde-3-Befunde behoben und committet (Vision 120, Node 63, App 1135 grün). Review
Runde 4: NACHBESSERN mit zwei neuen MITTEL-Befunden (UI ignoriert späten Erfolg nach 20-Sekunden-Frist;
`CaptureError` vor dem Austausch lässt den Worker bereit). Codex-Session `01a1cfd4-…` fortgesetzt mit
`.local/prompts/pk16b-impl-5.md` (Protokoll `pk16b-impl-5.log`), diesmal mit vollständiger Durchsicht aller
Fehlerpfade. Danach: prüfen, committen, Review Runde 5 (Vorlage `.local/reviews/pk16b-review-prompt-4.md`).
Die Befunde sind seit Runde 3 nur noch MITTEL in seltenen Fehlerpfaden; der Normalpfad ist seit Runde 2 bestätigt.

**Nachtrag 16:10 Uhr, ANGEHALTEN:** Claude Code hat den Hintergrundbefehl mit der fortgesetzten Codex-Session
(`pk16b-impl-5`) wegen knappen Arbeitsspeichers beendet, mitten in der Arbeit (Protokoll endet mit „runner pipe closed“).
Das ist kein Fehler des Auftrags. **Stand im Worktree `pk16b2`: letzter Commit `b2a3346` (Runde-3-Nachbesserung,
geprüft); darüber liegen uncommittete, unfertige und ungeprüfte Änderungen** in `bridge.py`, `app.js`, `live.py` und
vier Testdateien. Nicht committen, nicht mergen. Es laufen keine Codex-, Python- oder Node-Prozesse mehr; frei waren
danach 9 von 16 GB. **Erst auf Wunsch des Nutzers neu starten** (Bash, Hintergrund):
`cd <Repo>/.local/worktrees/pk16b2 && codex exec resume 01a1cfd4-d49f-73b0-85db-508b262d46c9 -c model_reasoning_effort="high" -c sandbox_mode="workspace-write" - < <Repo>/.local/prompts/pk16b-impl-5.md > <Repo>/.local/reviews/pk16b-impl-5b.log 2>&1`
(dem Auftrag einen Satz voranstellen: Sitzung wurde unterbrochen, uncommitteten Stand prüfen und fortsetzen).
Speicher schonen: nur eine Codex-Session zugleich, keine volle Vision-Suite parallel.

**Nachtrag 17:20 Uhr, Infrastruktur (E-35):** Kontextsicherung eingerichtet und committet: Auto-Compact bei 300k
nur in diesem Projekt; PreCompact-, PostCompact- und SessionStart-Hooks (`.claude/hooks/context_guard.py`, Anleitung
`.claude/hooks/README.md`, Ablage `.local/claude-handoffs/`). Getestet mit 18 simulierten Fällen und einem echten
`/compact` an einer Test-Session. Kein Eingriff in PK-16b oder in den Worktree `pk16b2`. Nach einer Kompaktierung
zuerst die eingefügten Hinweise lesen.

### Sofort weiter (Stand 14:20, überholt, siehe oben)
1. **PK-16b:** (Stand siehe Nachträge oben.) Änderungen im Worktree `pk16b2` selbst prüfen
   (Vision: `test_reference_recapture.py`, `test_live.py`, `test_pk16c_*`, `test_detection_machine.py`; App: ganze
   Suite und Node-Tests), committen (die Codex-Sandbox kann nicht committen), dann unabhängiges Codex-Review
   (frische Session, read-only; Prüfpunkte aus `.local/reviews/pk16b-review-prompt-1.md` plus die sechs Punkte aus
   `.local/prompts/pk16b-impl-2.md`), Befunde bearbeiten, bei FREIGABE `git merge --no-ff feature/pk16b-leerbild-v2`.
2. Gesamtsuiten auf dem integrierten Stand: Vision mit `LOCALDARTS_TEST_DATA` und `LOCALDARTS_LIVE501_DATA`
   (rund 45 min), App, Node; Datensatzvergleich gegen `.local/pk16c/results/pk14-automat-szene-f0-main-080421`.
3. **Testanleitung für den Nutzer** schreiben (`docs/m3/PK-16-spieltest-anleitung.md`): Start, Entnahme aller Darts,
   Teilentnahme, Leerbild-Neuaufnahme, Außentreffer, `referenz_veraltet`, vollständiges 501 bis Checkout, was zu
   notieren ist (bestätigtes Feld je Wurf für PK-16f). Dann anhalten und den Nutzer um Bereitschaft und Licht bitten.
4. Danach nach Bedarf: PK-16g (Lageausgleich), PK-16f (Vorschlag bei `UNSICHER`), PK-16e (Masken).

### Pakete
| Paket | Stand | Offen |
|---|---|---|
| PK-16a Auswertungswerkzeug | **FERTIG**, Review Runde 5 FREIGABE, gemergt `681c7d4` | Worktree `pk16a` entfernbar |
| PK-16d Statuszeile | **FERTIG**, Review Runde 3 FREIGABE, gemergt `08b219f` | Worktree `pk16-ui` entfernbar |
| PK-16c Entnahme | **FERTIG**, vier Reviewrunden, Runde 4 FREIGABE, gemergt `3ea26a5` | Bestätigung am Board; Worktree `pk16c` entfernbar |
| PK-16b Leerbild-Neuaufnahme | **FERTIG**, sieben Reviewrunden, Runde 7 FREIGABE, gemergt `df41192` | Bestätigung am Board; Worktrees `pk16b`, `pk16b2` entfernbar |
| 190 mm `4840fc6` | erledigt: mit PK-16c auf 350 mm zurückgenommen | – |
| PK-16e Replaytest 20/130 | Ursache geklärt, `xfail(strict)` (E-33), `docs/m3/PK-16e-mehrdeutige-sichten.md` | Maskenverbesserung erst mit bestätigten Würfen |
| PK-16f Live-Wurffehler | Analyse `docs/m3/PK-16f-live-wurffehler.md` | Vorschlag bei `UNSICHER` plausibilisieren |
| PK-16g Lageausgleich | neu, nur beschrieben (Entwurf PK-16c §8) | Lage und Helligkeit vor der Differenz ausgleichen |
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
- PK-16c ist freigegeben und integriert, aber nur simuliert und im Replay geprüft; die Bestätigung am Board fehlt.
- PK-16b ist freigegeben und integriert, aber nur simuliert geprüft; die Bestätigung am Board fehlt.
- Trefferkorrektheit der Live-Würfe ist nicht gemessen (keine Ground Truth); 3 grobe Fehlortungen unter 34 Darts,
  25 von 36 Darts nur zwei Kameras, fast alles `UNSICHER`.
- Bildlage wandert langsam gegen die Kalibrierung; Wirkung auf lange Sitzungen ungeprüft.
- Vollständiges 501-Double-Out-Spiel mit Checkout wurde noch nie abgeschlossen.
- `test_live.py::test_user_interrupt_during_api_recording_closes_cleanly` ist sporadisch rot (11.11. einmal), Ursache offen.

**Offen beim Nutzer:** Bereitschaft und Licht für den nächsten Spieltest; Kalibrierung produktiv ja/nein (E-19).

## Stand 21.11., 21:10 – E-61 umgesetzt ab Phase 1 (Manager Opus Medium)
- Nutzerentscheidungen nach Live-Test 1 als **E-61** (`docs/DECISIONS.md`). Hardware bleibt vorbehalten; höchstens **eine**
  Codex-Session zugleich; ressourcenintensive Tests seriell; keine Sonnet-Subagenten; Netzwerksicherung nur nach Freigabe.
- **Sicherung `Z:\…\2026-11-21_live501` vollständig und SHA256-geprüft**, Ground Truth 105/105 bestätigt, eindeutig
  zugeordnet, aus gesicherter DB identisch reproduzierbar; keine getrennte Prüfmenge (alles Entwicklung). Details:
  `docs/m3/PK-19-livetest-1-ergebnis.md` Abschnitt „Sicherung und Ground-Truth-Prüfung“. Commit `ff5caa0`.
- Ursachen Sperren 18:38/19:06: `docs/m3/PK-18f-sperrkonzept-analyse.md` (Teil 1). Feldfehleranalyse (nur Analyse):
  `docs/m3/PK-19-livetest-1-feldfehler.md` (keiner SICHER, alle drahtnah, `spread_mm` irreführend).
- **Laufend:** PK-18g Implementierung (Phase 1.1), Codex Medium, Worktree `.local/worktrees/pk18g`, Branch
  `feature/pk18g-worker-ohne-git` (Basis `ff5caa0`), Auftrag `.local/prompts/pk18g-impl-1.md`, Log/Bericht
  `.local/reviews/pk18g-impl-1.{log,md}`, Belege `.local/pk18g/`.
- **Als Nächstes (seriell, je 1 Codex):** PK-18g Review (frisch, read-only) → Designanalyse Sperr-/Referenz-/Sitzungskonzept
  (Auftrag `.local/prompts/pk18f-design-1.md`, Codex High read-only) → Pakete 1.4 PK-18e, 1.2 PK-18a, 1.3 PK-18f nach
  Designreihenfolge → Phase 2 (PK-18d, PK-18h), 3.2 Replay-Adapter → Bereitschaftsmeldung Live-Test 2.
- Vorschlag an Nutzer (offen, keine Umsetzung ohne Freigabe): inkrementelle Sicherungsgenerationen.
- 21:15 E-62: inkrementelle Sicherung freigegeben (nach Phase 1), zweite Codex-Session nur bei Mehrwert. **Parallel gestartet:**
  Designanalyse Codex High read-only (Repo-Hauptverzeichnis), Log/Bericht `.local/reviews/pk18f-design-1.{log,md}`.
  PK-18g-Session `01a1ffb1-2e77-7a72-ae34-f74d0e12012b`.
- PK-18g **Implementierung fertig `3e3a38d`** (Worktree pk18g; Hänge-Attrappe: Basis > 12 s nicht bereit → `hello` 0,011 s,
  bereit 1,75 s; 328 Tests in 13 Dateien grün; Bericht `.local/reviews/pk18g-impl-1.md`). **Review 1 läuft** (frische Codex
  High read-only, Prompt `.local/reviews/pk18g-review-prompt-1.md`, Log/Bericht `pk18g-review-1.*`). Designanalyse läuft parallel.
- PK-18g **Review 1: NACHBESSERN** (`.local/reviews/pk18g-review-1.md`): 2× MITTEL (stat/open-Austausch, Ref-Ausbruch über
  Junction – reproduziert), 1× NIEDRIG (gültige Ref-Namen abgelehnt), Testgrenze 3 s inkl. Interpreterstart riskant.
  Windows-Job-Zweig unauffällig (Handles stabil, Assign-/Resume-Fehler sauber). **pytest im read-only-Sandbox nicht
  lauffähig** (kein tmp) → Tests führt künftig der Manager selbst aus bzw. Review mit workspace-write ohne Codeänderung.
  **Runde 2 läuft** (Resume Session `01a1ffb1…`, Auftrag `.local/prompts/pk18g-impl-2.md`, Log/Bericht `pk18g-impl-2.*`).
- **Designanalyse fertig** → `docs/m3/PK-18f-sperrkonzept-analyse.md` Teil 2 + Manager-Bewertung (`729aa58`). Reihenfolge
  PK-18a → PK-18e → PK-18f; PK-18e-Tor: erweiterter Prüfraum offline qualifizieren. Zwei Bedienentscheidungen vorläufig vom
  Manager gesetzt (jeder Browser darf Sitzung beenden; Sitzungsende erhält Spiel, sperrt Automatik) – Nutzer informiert.
- **PK-18a Implementierung läuft** (Codex High, Worktree `.local/worktrees/pk18a`, Branch `feature/pk18a-live-sitzung`,
  Basis `729aa58`, venv-Junctions auf Hauptverzeichnis, Auftrag `.local/prompts/pk18a-impl-1.md`, Log/Bericht
  `.local/reviews/pk18a-impl-1.*`, Belege `.local/pk18a/`). Parallel PK-18g Runde 2 (2 Codex-Sessions, E-62: kritischer Pfad).
- PK-18g **Runde 2 fertig `201977e`** (fstat am Handle, realpath-Grenzen, Git-Ref-Regeln, äußere Testgrenze 15 s; 290 grün,
  6 begründete Skips). **Nachprüfung 2 läuft** (frische Codex High, workspace-write nur für pytest-tmp, keine Codeänderung;
  Prompt `.local/reviews/pk18g-review-prompt-2.md`, Log/Bericht `pk18g-review-2.*`).
- **PK-18g integriert `b23296f`** (Nachprüfung 2 FREIGABE, `.local/reviews/pk18g-review-2.md`: 245 Testausführungen grün,
  Junction/Handle/Ref-Namen unabhängig reproduziert behoben). Manager-Nachtest integriert: git_metadata + live_start_no_git
  45 grün/2 begründete Skips; Worker 57, Shutdown-Capture 21, Recorder 21 grün. Der Behelf „PATH ohne Git“ ist damit nicht mehr nötig.
  Hinweis: PK-18a basiert auf `729aa58` (ohne PK-18g); bei Integration mergen.
- **PK-18e Vorqualifizierung läuft** (Codex High, nur Analyse, schreibt nur `.local/pk18e-quali/`; Auftrag
  `.local/prompts/pk18e-quali-1.md`, Log/Bericht `.local/reviews/pk18e-quali-1.*`): erweiterter Prüfraum, Fehlannahmen = 0 an
  allen Live-Test-1-Fällen. Grund für Parallelität: PK-18e-Abnahmetor liegt auf dem kritischen Pfad nach PK-18a.
  Danach `git status` im Hauptverzeichnis prüfen (Session läuft dort mit workspace-write).
- **21:5x Codex-Nutzungslimit bis 23:03:** PK-18a (Session `01a1ffca-bbaa-7583-833f-6fd26d758aa4`, Worktree pk18a mit
  **uncommitteten** Änderungen – nicht anfassen) und PK-18e-Vorqualifizierung (Session `01a1ffd7-7418-7740-89bf-80406a2820d1`,
  Teilergebnisse `.local/pk18e-quali/`) unterbrochen. Hintergrundbefehl `.local/prompts/resume-after-limit-2.sh` wartet bis
  23:06 und setzt beide fort (Auftrag `.local/prompts/impl-resume-limit.md`, Logs `pk18a-impl-1b.log`, `pk18e-quali-1b.log`,
  Berichte `pk18a-impl-1.md`, `pk18e-quali-1.md`). **Endet die Manager-Session vorher: Skript von Hand starten.**
- 23:06 Fortsetzung lief planmäßig. **PK-18a fertig `385eafa`** (23:10; Bericht `.local/reviews/pk18a-impl-1.md`,
  `docs/m3/PK-18a-implementierung.md` im Branch; 302 App-, 81 Vision-, 368 UI-Fälle grün laut Bericht; 125 Vision-Referenztests
  am Endstand **nicht** wiederholt). Manager-Merge `7d2a487` (mvp-auto-x01 mit PK-18g in PK-18a). **Review 1 läuft** (frische
  Codex High, keine Codeänderung, Prompt `.local/reviews/pk18a-review-prompt-1.md`, Log/Bericht `pk18a-review-1.*`).
  PK-18e-Vorqualifizierung läuft weiter (`pk18e-quali-1b.log`).
- **PK-18a Review 1: NACHBESSERN** (`.local/reviews/pk18a-review-1.md`; 531 pytest + 368 Node grün, Spawn-Freiheit bestätigt):
  HOCH Stopp schreibt alte Spielauswahl zurück → Wurf im falschen Spiel (reproduziert); MITTEL UI nach Sitzungsende veraltet;
  MITTEL dauerhafte Startfehler ohne Spiel unsichtbar. **Runde 2 läuft** (Resume `01a1ffca…`, Auftrag
  `.local/prompts/pk18a-impl-2.md`, Log/Bericht `pk18a-impl-2.*`, Belege `.local/pk18a/r2/`).
- **PK-18e-Vorqualifizierung fertig** (`.local/reviews/pk18e-quali-1.md`, Daten/Skripte `.local/pk18e-quali/`): automatische
  Referenzübernahme **nicht qualifiziert** → **E-63**: Übernahme nur mit Nutzerbestätigung + automatischem Objektveto.
  PK-18e-Auftrag folgt nach Integration von PK-18a (gemeinsame Dateien).
- **PK-18a Runde 2 fertig `89d7dbb`** (3 Befunde behoben; Startfehler sofort sichtbar, nach 30 s ohne Bereitschaft
  `KAMERA_AUSFALL`; Bericht `.local/reviews/pk18a-impl-2.md`). **Nachprüfung 2 läuft** (frische Codex High, Prompt
  `.local/reviews/pk18a-review-prompt-2.md`, Log/Bericht `pk18a-review-2.*`). Zweite Nachbesserung in Folge bei NACHBESSERN →
  E-45/E-61: Design-Analyse statt Patch.
- **PK-18a Nachprüfung 2: NACHBESSERN** (`.local/reviews/pk18a-review-2.md`): 3 Befunde aus Review 1 behoben; neuer MITTEL:
  unterwegs befindliche Meldung aus Spiel A ruft nach Spielwechsel `_sync_binding()` mit altem Kontext vor der Markenprüfung
  (reproduziert, B-Würfe verworfen). Gleiche Klasse wie Review-1-HOCH (veralteter Kontext mit Seiteneffekt). Zweites negatives
  Review → **Opus-High-Ursachen-/Designanalyse läuft** (Claude-Subagent, read-only, Probeskripte `.local/pk18a/design/`).
  Danach eine Implementierungsrunde nach Invariantenmodell, dann frische Nachprüfung.
- **Opus-High-Analyse PK-18a fertig** (`.local/pk18a/design/ANALYSE.md` + Proben): Ursache Klasse M1–M4 (Lesen→Lock frei→
  handeln; Prüfung mit Seiteneffekt; Nachweis ohne Generation; Status aus Teilfeldern). 6 weitere Fälle reproduziert, davon
  **P1b HOCH** (Fremdmeldung hebt Recapture-Schutz auf → automatischer Durchgangsabschluss) und **P2 HOCH** (`armed` aus alter
  Sitzung → erster Dart ohne Boardnachweis gebucht). Manager: Variante A (Generation + Compare-and-Set + zentrale Sync).
  **Runde 3 läuft** (frische Codex High, Auftrag `.local/prompts/pk18a-impl-3.md`, Log/Bericht `pk18a-impl-3.*`, Belege
  `.local/pk18a/r3/`), danach frische Nachprüfung 3.
- **PK-18a Runde 3 fertig** `a71c552`, `54c4436` (Bericht `.local/pk18a/r3/BERICHT.txt`; R1–R7 rot→2× grün, Matrix 530
  geprüft/30 unerreichbar ×2 ohne Verletzung, 570 pytest + 371 UI grün laut Bericht). **Nachprüfung 3 läuft** (frische Codex
  High, führt Analyseproben selbst aus; Prompt `.local/reviews/pk18a-review-prompt-3.md`, Log/Bericht `pk18a-review-3.*`).
- **00:47 Codex-Nutzungslimit bis 04:06** (22.11.): PK-18a Nachprüfung 3 (Session `01a2007e-5677-7f82-924a-57fbe7c71d17`)
  ohne Bericht unterbrochen. Hintergrundbefehl `.local/prompts/resume-after-limit-3.sh` wartet bis 04:09 und setzt fort
  (Auftrag `.local/reviews/review-resume-limit-3.md`, Log `pk18a-review-3b.log`, Bericht `pk18a-review-3.md`).
  **Endet die Manager-Session vorher: Skript von Hand starten.**
- **PK-18a Nachprüfung 3: NACHBESSERN** (`.local/reviews/pk18a-review-3.md`): P1a–P7/P9 auf HEAD behoben (selbst geprüft),
  443 pytest + 371 Node grün. Neu: HOCH 1 Entwertung per `ObserveBoard(UNBEKANNT)` behält `may_resume` → BELEGT gibt alten
  Nachweis nach A→B→A bzw. Stop/Start wieder frei (441→381); HOCH 2 Speicherfehler bei Entwertung wird übergangen;
  MITTEL 3 `/resume` für `HISTORISCH_KONFLIKT` → 409 (Regression); MITTEL 4 Matrix deckt P1b nicht ab.
  **Manager-Bewertung:** Lücke in der I5-Spezifikation der Analyse (UNBEKANNT ≠ Entwertung), kein Ansatzfehler → keine neue
  Designanalyse; präzise Vorgaben V1–V4 (eigenes Ereignis `RevokeBoardEvidence`-artig, fail-closed mit Vormerkung,
  Fortsetzen ≠ Binden, Matrix-Erweiterung mit Mutationsnachweis). **Runde 4 läuft** (Resume Session
  `01a2005f-c1da-7bf1-9a2a-20178160ed59`, Auftrag `.local/prompts/pk18a-impl-4.md`, Log/Bericht `pk18a-impl-4.*`, Belege
  `.local/pk18a/r4/`). Scheitert die nächste Nachprüfung erneut an Entwertung/Kontext: Ansatz grundsätzlich prüfen (E-45).
- **PK-18a Runde 4 fertig `c056a3c`** (Bericht `.local/pk18a/r4/BERICHT.txt`; laut Bericht 4 Gegenproben rot→2× grün, Matrix
  erweitert, beide Mutationen erkannt, 692 pytest + 371 UI grün). **Nachprüfung 4 läuft** (frische Codex High, Prompt
  `.local/reviews/pk18a-review-prompt-4.md`, Log/Bericht `pk18a-review-4.*`).
- **PK-18a Nachprüfung 4: NACHBESSERN** (`.local/reviews/pk18a-review-4.md`): Review-3-Befunde behoben, Altlog-Replay ok,
  1053 pytest + 371 Node grün. Neu 2× HOCH derselben Restklasse „alter Nachweis überlebt Grenze“: (1) Widerrufskennung aus
  unveränderter Generation → `DUPLICATE` gilt als Erfolg → T20 ohne LEER gebucht; (2) EVT-10 `may_resume` überlebt neue
  Bindungsmarke aus Revisionssync (Korrektur bei `ready=false`), Barrierenvariante sogar ohne Markenwechsel.
  Zweites negatives Review nach dem Umbau → **E-45: zweite Opus-High-Analyse läuft** (Herkunft des Nachweises statt
  imperativer Widerruf; Probeskripte `.local/pk18a/design2/`). Kein Patch vor Analyse.
- **Zweite Opus-High-Analyse fertig** (`.local/pk18a/design2/ANALYSE.md`, Proben ebd.) → **E-64**: Nachweis trägt Herkunft
  (opaker Kontext, Prüfung `Match._refusal`, `stale_evidence`), Widerruf nicht mehr sicherheitstragend. Neuer Fund I1 (LEER nach
  Absturz schließt Durchgang) → PK-18f. **Runde 5 läuft** (frische Codex High, Auftrag `.local/prompts/pk18a-impl-5.md`,
  Log/Bericht `pk18a-impl-5.*`, Belege `.local/pk18a/r5/`).
- **~06:00 Codex-Limit bis 09:09:** PK-18a Runde 5 (Session `01a20180-e21f-7cf0-a37d-a6e02b9cf191`) hat `f97e151` committet und
  `.local/pk18a/r5/BERICHT.txt` angelegt, aber keinen Abschlussbericht. `.local/prompts/resume-after-limit-5.sh` setzt ab 09:12
  fort (Log `pk18a-impl-5b.log`, Bericht `pk18a-impl-5.md`). **Endet die Manager-Session vorher: Skript von Hand starten.**
- **PK-18a Runde 5 fertig `f97e151`** (Bericht `.local/reviews/pk18a-impl-5.md`, Belege `.local/pk18a/r5/`): Herkunftskontext
  umgesetzt; laut Bericht neue Tests rot→2× grün, Matrix 5140 Zellen inkl. ohne Widerruf, 4 Mutationen rot, 2355 Tests grün;
  **5 Browser-Bestandsfehler** (`test_confirmation_browser_review5/6.py` Backoff, `test_turn_status_browser.py` Layout 740>720 px)
  angeblich auch auf `c056a3c`. Manager prüft dieselben Dateien auf `feature/mvp-auto-x01`. **Nachprüfung 5 läuft** (frische Codex
  High, Prompt `.local/reviews/pk18a-review-prompt-5.md`, Log/Bericht `pk18a-review-5.*`; prüft auch Herkunft der Browserfehler).
- Manager-Gegenprobe Browserdateien auf `feature/mvp-auto-x01` (`8b7ea57`, ohne PK-18a): review5 7/7, review6 7/7,
  turn_status 5/5 grün → die 5 Fehler stammen vermutlich aus PK-18a (Layout 740 px eher UI-Änderung als Timing); Review 5 klärt.
- **BLOCKER 22.11. ~09:29: Codex-Limit bis 27.11.2026 12:21** (Wochenlimit). PK-18a Nachprüfung 5 (Session
  `01a20254-7def-74d0-946a-c45e1f8e871f`) ohne Bericht unterbrochen; Worktree unverändert. Der Reviewer hat einen temporären
  Worktree `%TEMP%\pk18a-review5-baseline-729aa58` (detached `729aa58`) angelegt, noch registriert – nach Abschluss des Reviews
  per `git worktree remove` entfernen (eigener Temp-Worktree, nicht löschen ohne Bedarf). Fortsetzung: `codex exec resume
  01a20254-… ` mit `.local/reviews/review-resume-limit-3.md`-analogem Auftrag. Nutzerentscheidung zum Vorgehen angefragt.
- **PK-18a Nachprüfung 5 (Opus, E-65): NACHBESSERN** (`.local/reviews/pk18a-review-5-opus.md`, Proben
  `%TEMP%\pk18a-review5-opus\`). Sicherheit hält (keine Umgehung des Nachweiskontexts, Review-4-HOCH behoben, Mutationen
  erkannt). Befunde: **M1** L2-Regression nach früherem Ausfall (`mark_ready_epoch` nicht erneuert → Auto-Darts `stale_evidence`,
  fail-closed, Dart ohne Nachtrag verloren); **M2** Widerrufsprüfung `Match.replay` unter globalem Lock O(Visits²) (5 004 Ereignisse
  31,9 s, typ. Spiel ≈ 1 s); **M3** Browser-Regressionen aus PK-18a (`89d7dbb` `app.js:222` render statt renderSession → Polling
  umgeht Backoff; `385eafa` Aside → 740 px); N1 Matrix erkennt Kernmutationen nicht; N2 `_set_ready` ohne Sitzung.
  **Stand: Manager wartet laut Nutzer (E-65) auf weitere Instruktionen.** Keine laufenden Agenten/Codex-Sessions.
  Codex-Limit bis 27.11. 12:21. Temp-Worktree `%TEMP%\pk18a-review5-baseline-729aa58` noch registriert (sauber).
  Vorschlag Runde 6 (nach Freigabe): M1 Epoche bei frischem LEER erneuern, M2 Widerrufsprüfung auf gefalteten Zustand,
  M3 `renderSession()` wiederherstellen + Aside-Layout, N1 Matrix-Orakel gegen unabhängigen Kontext, N2 fail-closed.
- **22.11.: Entwicklung unterbrochen (Nutzer, unabhängige Gesamtüberprüfung).** Git-Sicherung: `docs/SICHERUNG-2026-11-22.md`,
  Tags `sicherung-2026-11-22-vor-gesamtpruefung` (Integrationsbranch) und `sicherung-2026-11-22-pk18a-r5` (`f97e151`).
  Nutzer erstellt ZIP-Sicherung selbst. Keine weitere Arbeit ohne neue Anweisung.
