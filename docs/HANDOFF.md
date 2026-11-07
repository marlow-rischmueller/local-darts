# Übergabe

Nur der Manager ändert diese Datei; fortlaufend aktuell halten (E-08, E-15).

**Kurzstart:** Verbindlich sind `docs/quellen/Initialauftrag_2026-11-05.md`, `docs/quellen/Auftrag_2026-11-06_Datensatz.md` und `docs/DECISIONS.md`. Quellen v0.2: `.local/quellen_2026-11-03/`. Tests: `cd vision; .venv\Scripts\python.exe -m pytest` (Echtdaten: `LOCALDARTS_TEST_DATA=<Projekt>\.local`, rund 11 min), `cd app; .venv\Scripts\python.exe -m pytest`, `cd app; node --test tests/ui/logic.test.mjs`, `node --test vision/tests/web/`.

## Stand 07.11.2026, 05:35
| Paket | Stand |
|---|---|
| PK-05c | `feature/pk-05c-achsen`, Runde 3 NACHBESSERN, Festlegungen `9b4887a` (Doppelankunft unter 8 mm heruntergestuft auf Grenze), Testauftrag `.local/reviews/pk-05c-prompt-r4-tests.md`; danach Implementierung, frischer Kontrollseed nach Einfrieren (`LOCALDARTS_SWEEP_CONTROL_SEED`), Review |
| PK-05e/f | `feature/pk-05e` `9273ca0`, Basis PK-05c: `LEER` 32/32, 0 falsch; `_moved` real 0/302 Fehlbewegungen; Zyklisches Replay 121/121 Ruhe; 2 Tests werden angepasst; Review offen. Offen: Teilentnahme `0014_HB1-04` ohne Board-Änderung prüfen |
| PK-05d | Negatives Experiment, nicht gemergt, E-24 |
| PK-08a/b | `feature/pk-08-live`, a FREIGABE, b Runde 3 NACHBESSERN (1 HOCH), Runde 4 Tests laufen mit Sol, Vorgabe `.local/reviews/pk-08b-prompt-r4-tests.md`. Nach Freigabe mergen. `machine.py` kollidiert mit PK-05e beim Merge |
| Dann | App startet Worker, UI-Live-Status, Hardwarelauf; Modellvergleich aus echten Ergebnissen (`.local/reviews/agent_stats3.py`, `docs/MODELLVERGLEICH.md`) |

## Stand 07.11.2026, 02:30
PK-05c Runde 3 `06d415d` fertig (Opus high): Sweep Stride 1 je 2.000 Einzeldarts, 650 Paare, 0 falsche Felder, 0 Paare SICHER, beide Seeds; Feld 75/75/77 von 85, SICHER 2/0/1, 0 falsch, Automat 70. Offen Codex-Review Runde 3 ab 05:01 (auch PK-08b Runde 2). PK-05e in `.local/worktrees/pk-05e`, Vertrag `docs/schnittstellen/PK-05e-leererkennung.md`, Basis `feature/pk-05c-achsen`. Danach App-Anbindung Worker und UI-Status.

## Stand 07.11.2026, 00:27
PK-05c: `feature/pk-05c-achsen` `1ec775b`, Astra fertig, vom Manager reproduziert: PCA 77/74/76 von 85, 0 falsch SICHER, 2 bis 3 SICHER; Review Runde 2 läuft, Vergleich `.local/pk14/pk05c/comparison.md`, Prüfläufe `.local/pk14/pk05c-pruefung/`. Noch offen: getrennter Agent für Gegenfälle (E-22), Automat mit neuer Erkennung. PK-14, PK-11f, PK-09 gemergt; Bericht `docs/m3/PK-14-baseline-2026-11-06.md`. PK-08a FREIGABE, PK-08b Runde 2 läuft. Neu: PK-05e Leererkennung (0 von 32 Entnahmen). Codex-5-h-Limit 88 % um 00:25, Reset laut `~/.codex/sessions/.../rollout-*.jsonl` (`rate_limits.primary.resets_at`) 05:01; Wochenlimit 14 %. Nutzerauftrag: PK-05d mit Sol (`gpt-6.1-sol`, kein Astra) fortsetzen, `codex exec resume 01a1b309-051e-7002-9d29-dd8bc4174fdc`, Auftrag `.local/reviews/pk-05d-astra-resume.md`; bei erschöpftem Limit Reset abwarten (05:01), dann weiterlaufen lassen, falls noch aktiv eine Stunde warten. PK-05c Review Runde 2 NACHBESSERN (1 BLOCKER, 1 HOCH, 2 MITTEL), Festlegungen `ebf0379`, Testauftrag `.local/reviews/pk-05c-prompt-r3-tests.md`.

## Stand 06.11.2026, 23:35: neue Session, Auftrag „Entwicklung nach Datensatzaufnahme“
Claude-5-h-Limit lief 22:50 bis 23:30 aus, Agenten fortgesetzt. Offener Nutzerauftrag: Nach Abschluss der Pakete Modellvergleich Codex-Modelle und Subagenten analog `docs/MODELLVERGLEICH.md`, nur aus echten Entwicklungsergebnissen, keine simulierten Tests. Nutzer will laufend über Codex-Läufe informiert werden. Codex-Limit 23:55 alle Läufe abgebrochen, wartet auf Reset durch Nutzer. Danach nur `codex exec resume` für PK-05c und PK-05d (`.local/reviews/pk-05*-astra-resume.md`), keine neuen Astra-Läufe (E-22).
| Paket | Stand |
|---|---|
| PK-14 | `feature/pk-14`, Werkzeug `f594297`, Vertrag `docs/schnittstellen/PK-14-auswertung.md`. Codex Runde 1 NACHBESSERN (`.local/reviews/pk-14-review-1.md`), Tests `eb67b48`, Implementierung läuft. Automat-Modus bis dahin ungültig |
| Vorläufige Baseline | `.local/pk14/baseline-1$1-*` (Ordnername Tippfehler), Lage `szene`: 85 Darts, 58,8 % Feld korrekt, 1 SICHER, 0 falsch SICHER, 0 nicht erkannt, `uneinig` 61. Vor Freigabe des Werkzeugs nicht als Ergebnis verwenden; Lauf ohne Set-Korrektur |
| Ursachen | Analyse läuft, `.local/pk14/analyse/ursachen.md` |
| PK-11f | `feature/pk-11f`, Codex Runde 1 NACHBESSERN, Runde 2 im Review. Danach mergen und Teil-1-Set-Korrektur per `dataset correct --scene` anwenden |
| PK-09 | `feature/pk-09-backup`, Runde 2 NACHBESSERN (2 HOCH), Runde 3 läuft; Vorgaben `.local/reviews/pk-09-prompt-r3-*.md` |
| PK-08a | Auftrag bereit: `.local/reviews/pk-08a-prompt-impl-2.md` |

Lagekorrektur geprüft: `compensate` gegen `board_reference.png` 0 Ausfälle bei 116 Zuständen, Burst-Streuung rund 0,02 px, 0,27 s je Aufruf (`.local/pk14/lage_check.*`). Die Kalibrierung wird nur per Hash gegen `dataset.json` zugelassen.

## Stand 06.11.2026, Abend: Sessionwechsel
**Heutiges Ergebnis:** PK-10b und PK-11 fertig und in `feature/mvp-auto-x01` gemergt. Kalibrierung und 85 Platzierungen aufgenommen. Bericht: `docs/m3/PK-11-abschlussbericht-2026-11-06.md`. Nächster inhaltlicher Schritt: Erkennung gegen den Datensatz messen.

| Thema | Stand |
|---|---|
| Kalibrierung | `.local/kalibrierung/2026-11-06_abend/`, vorläufig abgenommen (E-19), nicht produktiv installiert. Produktiv unverändert `.local/oss_sandbox/dartscore_home/data/calibration/` |
| Datensätze | `%USERPROFILE%\LocalDartsData\datasets\`: `probe-2026-11-06` (25), `haupt-teil1-2026-11-06` (60). Beide `verify` OK, außerhalb Git |
| Noch aufzunehmen | `haupt-v1-teil2` (27), `haupt-v1-holdout` (38, anderer Tag). Vorher PK-11g |
| Aufnahme und Kalibrierung | Ablauf `docs/m3/PK-11-abendablauf.md`, Format `docs/schnittstellen/PK-11-datensatz.md`, Pläne `docs/m3/PK-11-datensatzplan.md` |

**Datenbesonderheiten, vor jeder Auswertung beachten:**
1. **Bewegung:** Bild verschiebt sich beim Stecken um 0,5 bis 1 px gegen die Kalibrierung, nach Pause fast zurück (Hypothese Board oder Halterung, ungeprüft). Je Szene `empty` zur Lagekorrektur nutzen (`SessionCalibration`). Teil 1 Zustand `0010_HB1-empty` trägt deshalb `zustand_verschoben_bestaetigt`; das Board war laut Nutzer leer.
2. **Set:** Teil 1 Szenen H17A und HB2 (Platzierungen 21 bis 27) tatsächlich Set 1, `state.json` nennt 2. Maßgeblich `anmerkungen.jsonl` im Datensatz.
3. **Belegung:** Probe 0042, 0043 korrigiert in `korrekturen.jsonl`; `open_dataset(...).states()` liefert `effective_darts_on_board`.
4. **Wahrheit:** Alle 85 Felder „wie geplant“, ±3 mm Augenmaß, keine Millimeterwahrheit. Grenzfälle ungeprüft gegen Bilder. `occlusion` ist überall der Vorgabewert `keine`, unzuverlässig; Plan-Tags nutzen.
5. **Art:** `hand_platziert`, keine Wurfprüfung. Holdout nie zur Abstimmung nutzen. Sektoren 6, 8, 9, 11, 13, 14 sind im Hauptplan nur im Holdout.

## Pakete
| Paket | Branch, Stand | Nächster Schritt |
|---|---|---|
| PK-11f | offen | `dataset correct` um `dart_set`, Set-Abdeckung Teil 1, Sektorverteilung bewerten; Holdout-Korrekturen im `report` filtern (Codex MITTEL) |
| PK-11g | offen | Umstecken in Plänen vor Teil 2 und Holdout |
| PK-12 | optional | beide Ringkanten, boardspezifische Radien, ggf. `k2`; bei Bedarf Messwerte des Nutzers |
| PK-13 | offen, nach PK-08 | Boardgrafik in Spiel-UI |
| PK-05c Achsenfusion | `feature/pk-05c-achsen`, `11cca8e`. Codex Runde 1 NACHBESSERN mit 1 BLOCKER, 1 HOCH, 2 MITTEL (`.local/reviews/pk-05c-review-1.md`). Replay 4 → 15 `SICHER` **nicht belastbar** | 1. Falscher sicherer Treffer D17 → S17: Restfehler begrenzt den Ortsfehler nicht, Drahtabstand muss geometrisch abgeleitete Unsicherheit abdecken. 2. Zwei Darts im selben Fenster verschmelzen zu `SICHER`: dagegen sichern, 5 von 650 Fälle und beide Review-Beispiele als Regressionstests. 3. Bandsuche: Texturprüfung auch für Zusatzstücke. 4. Die `pk10_*`-Werkzeuge sind inzwischen gemergt. Getrennte Test- und Implementierungsagenten |
| PK-08a Bridge | `feature/pk-08-live`, Tests `22bc270` rot, Runde 1 NACHBESSERN | Frischer Agent setzt „Nachtrag nach Codex-Runde 1“ in `docs/schnittstellen/PK-08-live.md` um, danach Review |
| PK-08b Worker | nicht begonnen | `python -m localdarts_vision.live`, sendet `binding` in `dart` und `board`, beendet sich bei stdin-EOF, nutzt `DetectionMachine` |
| PK-08 UI | offen | `live`-Status in `app.js`, Hinweis `dart_verworfen`, Live-Status beim Verbinden |
| PK-09 Backup | `feature/pk-09-backup`, Tests `9dcbc29` rot, Runde 1 NACHBESSERN | Frischer Agent setzt `.local/reviews/pk-09-nachbesserung-1.md` um, dann Review |
| PK-01 bis PK-07, PK-10, PK-11 | gemergt, Codex FREIGABE (`docs/reviews/`) | Grenzen dort |

**Nächste sichere Schritte:** Erst PK-11f, dann Erkennung gegen Teil 1 und Probe auswerten (`dev` und `probe`, nie Holdout), Bestandsanalyse Abschnitt „Vorschlag“: PK-05c-Sicherheit, Hough als Variante, gemeinsame Schnittstelle, Verfahren B, Vergleich. Danach Auftrag 06.11. §10. PK-08 und PK-09 parallel möglich. E-16 steht in `docs/DECISIONS.md` auf `pk-08`, beim Merge ordnen.

**Regeln aus heutigem Vorfall:** Codex immer direkt als Hintergrundbefehl starten (`codex exec ... ; echo exit`), damit das Prozessende meldet; nie nur auf eine Ausgabedatei warten. Limitfehler stehen im Log. Am 06.11. fiel dadurch 17:10 bis 18:38 aus.

## Umgebung
- **Branch:** `feature/mvp-auto-x01`, kein Push, kein Merge nach `main` (`main` = `7b922d9`).
- **Uncommittet:** nur Auftragsdateien im Projektstamm (bewusst).
- **Worktrees:** `pk-03`, `pk-04`, `pk-05`, `pk-10`, `pk-11a`, `pk-11b` sauber und gemergt, können entfernt werden; `pk-05c`, `pk-08`, `pk-09` aktiv. Keine venv in Worktrees: `PYTHONPATH=<worktree>\vision\src` mit `vision\.venv` des Hauptprojekts. Werkzeug im Hauptprojekt: aus `vision/` mit `PYTHONPATH=src`. Kein `--basetemp` im Repository. Codex read-only kann pytest nicht ausführen, Suiten prüft der Manager.
- **Geräte:** DSHOW-Index nicht stabil; heute 0 = S16, 1 = S20, 2 = S15. Lichtring heute an; vor neuer Aufnahme neu bestätigen lassen.
- **Letzte Tests:** siehe `docs/STATUS.md`.
- **Sicherung:** `%USERPROFILE%\LocalDartsBackups\2026-11-05_vor_entwicklungsstart\` (Stand vor Entwicklung). Datensätze sind nicht gesichert.
- **Codex:** Sonderfreigabe bis 07.11.2026, 00:16 MEZ; Kontingentreset löst nur der Nutzer ein.
- **Laufende Hintergrundarbeit beim Schreiben:** keine Agenten, keine Kameras, kein Server.

**Offene Fehler und Risiken**
- Bildverschiebung beim Stecken (siehe oben); Einfluss auf Würfe unbekannt.
- Sättigung Boardzentrum S16 und S15 (rund 25 %) ungeprüft in ihrer Wirkung auf die Erkennung.
- Schwellen von PK-05 sind synthetisch; jetzt gegen den Datensatz nachziehen.
- Sporadisch je einmal: `test_sys01…[kill]` und `test_live::test_user_interrupt_during_api_recording_closes_cleanly`, Ursache offen.
- Nachbesserungen PK-05 und PK-07 nicht zusammen unter Last gemessen.

**Offen beim Nutzer:** dartscore-Ausführung bleibt gesperrt; Entscheidung, ob die Abend-Kalibrierung produktiv werden soll; Kontingentreset.
