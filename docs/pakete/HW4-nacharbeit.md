# HW4-Nacharbeit (E-153, E-154)

Grundlage: HW4 am 11.12.2026. Reihenfolge fest; je Paket ein Branch, nur relevante Tests (E-151), volle Suite einmal vor dem nächsten Push.
UI-Regeln: `docs/DESIGN.md`. Hochkant-TV ist der Hauptbildschirm.

## Paket 1 – Navigation und Anzeige (normal)
1. **Zurück in der App** = eine Ebene nach oben, auf allen Seiten; unabhängig vom Browserverlauf. Browser-Zurück bleibt Browser-Zurück (U5 gilt weiter).
   Profil anlegen/ansehen → Profile → Start. Setup → Start. Turnier neu/Baum → Turnierliste → Start. Ergebnis → Start.
   System-Reiter sind gleichrangig: Zurück führt ins Spiel, wenn System aus einem Spiel geöffnet wurde, sonst zum Start; Unterseiten eines Reiters → Reiter.
2. **Systemcheck** der Startseite aktualisiert sich selbst, solange die Seite offen ist, in beide Richtungen (bereit ↔ Fehler).
3. **Regeln im Spiel**: sichtbarer „?“-Knopf mit vorhandenem Regeldialog, in allen Modi.
4. **Ergebnisseite**: Statistik samt Heatmap standardmäßig ausgeklappt.
5. **Cricket-Marks**: 0 Treffer = leeres Feld (Text für Screenreader bleibt).
6. **Kurzregeln** von Cricket Random und Hidden unterscheiden sich sichtbar.
7. **Neustart-Meldung** (K7): genau ein klarer Schritt („Darts ziehen, dann „Weiter“ tippen“) statt mehrerer Anweisungen; Schutz E-78/H3 unverändert.
8. **Wurf nach Überwerfen/Aufnahmeende** (K8): weiterhin nicht buchen, aber keine Fehlermeldung „Spielstand prüfen“; Hinweis endet spätestens mit leerem
   Board bzw. neuer Aufnahme. Andere Ablehnungen bleiben sichtbar.

## Paket 2 – Spieleinstellungen (normal)
„Kein Limit“ beim Rundenlimit (Cricket-Varianten mit Limit). Setup-Werte und Spielerauswahl gelten nur für den laufenden Serverstart (E-154).

## Paket 3 – Leerbild-Restfall (kritisch, Tests zuerst, unabhängiges Review)
Mitbewegter Surround-Dart > 170 mm darf kein frühes LEER auslösen; Bridge-Test Schutz + `trigger=entnahme`; Replay ohne Verschlechterung.

## Paket 4 – Turnierbaum und Ausblenden (normal)
Entwurf A: Kürzel (VF1, HF1, WF, L1, LF), Herkunft statt „Noch offen“, Linien mit Schalter, Grand Final abgesetzt. Größen ab 16 Spielern gesondert lösen.
Beendete und abgebrochene Turniere ausblenden; Datensätze bleiben.

## Paket 5 – Bingo-Schwierigkeit (normal)
Einfach (Single + Bull in der Mitte, Standard), Mittel (zwei bis drei Double), Schwer (wie bisher). Neue Regelversion, alte Partien bleiben wiedergabefähig.

## Paket 6 – Kalibrierung (normal, `rms_px`-Prüfung zuerst)
Fortschritt, Vergleich zur letzten Kalibrierung, Board-Raster auf den Kamerabildern, Drifthinweis (CAL-007), Aufräumen abgebrochener Aufträge.

## Paket 7 – Diagnosebilder (Datenintegrität → unabhängiges Review)
Automatisch nach 30 Tagen löschen (PRIV-002); bestätigte Ground Truth, Prüfdaten und Kalibrierungen nie.

## Paket 8 – Endabnahme
Dauerbetrieb, Latenz, Offline, Kern-Akzeptanzfälle; Arcade-Modi freigeben; TASKS/Abdeckung aktualisieren; kurzer Boardtest nur mit nicht automatisierbaren Punkten.

## Paket 9 – Aufbewahrung nach Nutzerentscheidung E-159 (Datenintegrität → Review)
`Start-Live501.ps1 -Live -Hardwaretest` markiert neue Läufe mit `AUFBEWAHREN`; ungeschützte Läufe löschen ab 7 Tagen oder über 2 GiB (älteste zuerst).

## Paket 10 – Turnier-UI nach Boardtest (normal, E-160; Codex erst nach Nutzerfreigabe)
Turnier-Setup ohne vorausgewählte Spielphase („Turnier anlegen“ erst mit Abschlussphase); ausgeblendete Turniere anzeigen und wieder einblenden
(`?hidden=1`, `POST …/unhide`). Auftrag `.local/prompts/hw4n10-impl-1.md`.
