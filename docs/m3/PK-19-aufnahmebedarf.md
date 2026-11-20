# PK-19: Bedarf an neuen realen Testaufnahmen

Stand 20.11.2026, Manager (Opus 5.5). Planungsdokument, keine Messung. Zahlen sind, wo nicht anders begründet,
**vorläufige Planungsschätzungen**. Zählung immer in unabhängigen Darts (ein Dart = ein Wurf bzw. eine
Platzierung), nie in Bildern oder Bildsätzen.

## 1. Vorhandene Daten und Abdeckung

| Datensatz | Art | Darts | Wahrheit | Bereits in Entwicklung betrachtet |
|---|---|---:|---|---|
| Probe 06.11. | handplatziert, Set 1 | 25 | Feld + Soll-Lage je Dart (Plan) | ja (PK-14, PK-16i) |
| Teil 1 06.11. | handplatziert, 49 Set 1 / 11 Set 2 | 60 | Feld + Soll-Lage je Dart (Plan) | ja |
| Live 07.11. | geworfen | 34 | nur 6 korrigiert, Rest unbestätigt | ja |
| Spieltest 2, 12./13.11. | geworfen, **schwarz** | 90 | 14 Feld- + 2 Lagekorrekturen, **74 unbestätigt** | ja |
| Spieltest 3, 13.11. | geworfen, **silber** | 53 | 4 Feld- + 14 Lagekorrekturen, 35 implizit bestätigt | ja |

Abdeckung handplatziert (PK-11f): Single 40, Double 17, Triple 14, Bull 10, Miss 4; Sektor 13 fehlt, 8/9/11/14 je
einmal. Teil 2 (Plan `haupt-v1-teil2.json`, ~27 Platzierungen) und Holdout (`haupt-v1-holdout.json`, 38
Platzierungen in 16 Szenen) sind **nicht aufgenommen**.

## 2. Erkannte Datenlücken

1. **Keine unabhängige Prüfmenge.** Alle vorhandenen Daten wurden in PK-14/PK-16i zur Entwicklung genutzt. Die
   Verbesserungen (Schwarz 3/13 → 14/2, Silber 49/4 → 51/2, Hand 70/15 → 78/7) sind daher Entwicklungszahlen.
2. **Schwarze Darts: Auswahlverzerrung.** Die Zahl 14/2 bezieht sich nur auf die 16 Darts, die der Nutzer im Spiel
   korrigiert hatte – also auf ursprünglich falsch erkannte. Für 74 schwarze Darts gibt es keine Wahrheit; eine
   Trefferquote für Schwarz ist nicht bestimmbar.
3. **Keine explizite Bestätigung richtiger Felder bei Würfen.** „Unkorrigiert“ ≠ „bestätigt“ (Silber: implizit).
4. **Sektoren 13, 8, 9, 11, 14** kaum vorhanden; Doubles/Triples dünn je Sektor.
5. **Enge Gruppen und Verdeckung** nur wenige Fälle (handplatziert, Cluster-Familien); bei Würfen unbekannt.
6. **Kameraausfall/Verzögerung (PK-16k)** nur simuliert; **es gibt keine kontinuierliche Echtaufnahme** – alle Archive sind Einzelbursts (E-44), das neue Zeitgating ist am echten Strom unbelegt. E-41 verlangt einen Prüfpunkt am Board (Latenz,
   Sperrquote bei schnellem Sichtwechsel).
7. **Lagesprung mit steckenden Darts (PK-16g)**: nur 3 synthetische `xfail`-Tests, keine echte Aufnahme.
8. **Beleuchtung**: alle Daten mit Lichtring an, Raumlicht unverändert; keine Variation.
9. **Weitere Dartmodelle** (andere Schäfte/Flights) fehlen ganz.

## 3. Aufnahmeplan (priorisiert)

| # | Zweck | Dartmodell | Darts (min / Ziel) | Zielpositionen | Besonderheiten | Bestätigung | Prio | Verwendung |
|---|---|---|---:|---|---|---|---|---|
| A | Unabhängige Trefferquote Würfe | Schwarz | 60 / 120 | normales Spiel 501 DO, zusätzlich je Runde ein bewusst gewähltes Ziel (T20, T19, D16, D20, Bull) | keine | **jeden** Dart: richtig / korrigiert / unklar | 1 | 50 % Holdout, 50 % Regression |
| B | dto. | Silber | 60 / 120 | wie A | keine | wie A | 1 | wie A |
| C | Holdout handplatziert | Set 1 + Set 2 | 38 / 38 | Plan `haupt-v1-holdout.json` unverändert | an anderem Tag als Entwicklung | Feld + Soll-Lage (Werkzeug PK-11) | 1 | **nur** abschließende Prüfung |
| D | Lücken Sektoren/Ringe | Schwarz + Silber je Hälfte | 40 / 80 | Sektoren 13, 8, 9, 11, 14: je D, T, S innen/außen; Drahtgrenzen | handplatziert | Feld + Soll-Lage | 2 | Entwicklung |
| E | Enge Gruppen / Verdeckung | gemischt | 30 / 60 (= 10/20 Aufnahmen à 3) | T20, T19, Bull | Abstand < 15 mm, ein Dart verdeckt einen anderen aus einer Kamera | jeden Dart, Verdeckung notieren | 2 | Entwicklung (PK-16e) |
| F | PK-16k Prüfpunkt Latenz/Ausfall | beliebig | 15 / 30 Würfe | beliebig | schnelle Würfe hintereinander; 3× Kamera-USB kurz ziehen (nur auf Ansage) | Buchungsanzahl je Aufnahme | 2 | Abnahme E-41 |
| G | PK-16g Lagesprung | beliebig | 5 / 10 Ereignisse | 2–3 steckende Darts | Board leicht anstoßen | keine neuen Treffer erwartet | 3 | Entwicklung PK-16g |
| H | Teil 2 Entwicklung | Set 1/2 | 27 / 27 | Plan `haupt-v1-teil2.json` | Umstecken (PK-11g) | Feld + Soll-Lage | 3 | Entwicklung |
| I | Licht | Silber | 0 / 30 | normales Spiel | Raumlicht an/aus bei Lichtring an | jeden Dart | 4 | Regression |
| K | PK-16k kontinuierlicher Nachweis (E-44) | beliebig | 3 / 6 Aufnahmen à 1 Spielrunde (≈ 30 / 60 Darts, zählt bei A/B mit) | normales Spiel | **Daueraufnahme aller drei Kameras** mit Aufnahmezeit je Bild (Recorder Format v1) parallel zum Spiel, inkl. Entnahmen | Buchungen je Wurf, Sperren notieren | 1 | Entwicklung + Regression PK-16k |
| J | Weitere Modelle | anderer Schaft/Flight | 0 / 30 | normales Spiel | – | jeden Dart | 4 | Regression |

Begründung Mengen A/B: Bei ~90 % Feldtreffern ergibt n = 60 ein 95-%-Intervall von etwa ±8 Prozentpunkten, n = 120
etwa ±5,5 – erst das trennt „gut“ von „inakzeptabel“ belastbar (vorläufige Schätzung, Binomialnäherung).

**Mindestumfang nächster Termin:** A 60 + B 60 + C 38 + F 15 ≈ 175 Darts, geschätzt 2,5–3 h inklusive Bestätigung.
**Zielumfang:** alle Zeilen Ziel, ≈ 545 Darts, verteilt auf mindestens zwei Termine (Holdout C an einem eigenen Tag).

## 4. Reihenfolge am Termin
1. Vorbereitung: Lichtring an, Kalibrierungsprüfung, Kamerazuordnung (`dataset check`).
2. F (kurz, prüft PK-16k live) – vor A/B, weil Latenzprobleme dort sonst die Zählung stören.
3. A und B abwechselnd in Spielen (je Spiel ein Dartmodell), jeden Dart bestätigen.
4. E und G am Ende der Wurfphase (Board-Zustand wird verändert).
5. C nur an einem eigenen Tag, nach Einfrieren der Parameter.

## 5. Trennung Entwicklung / Prüfung
- Entwicklung: alle vorhandenen Daten, D, E, G, H.
- Regression: je Hälfte von A/B (festgelegt nach Aufnahmereihenfolge: ungerade Spiele).
- Holdout: C und gerade Spiele aus A/B. Nicht ansehen, nicht für Parameter verwenden; Auswertung nur einmal nach
  Freeze, Ergebnis mit Commit-Hash dokumentieren.
- Bereits verbraucht (kein Holdout mehr): Probe, Teil 1, Live 07.11., Spieltest 2 und 3.

## 6. Vorbereitung der Erfassung (offline möglich)
**PK-19a Bestätigungsmodus**: Im Spiel bzw. in der Abschlussansicht je Dart „richtig / korrigiert / unklar“
erfassen (richtige Felder ausdrücklich bestätigen, optional Spitzenposition per Klick, Kennzeichnung Wurf vs.
handplatziert, Dartmodell je Spiel). Ausgabe im Format, das `pk16j_replay.py` als Wahrheitsklasse `bestaetigt`
lesen kann. Feldbestätigung bleibt klar getrennt von Lagemessung.

## 6a. Mehrdeutigkeitszählung (E-48)
Im Spieltest jede Sperre `kamera_zuordnung_unklar` bzw. jeden MEHRDEUTIG-Fall protokollieren: Zeit, Spiel/Durchgang,
Dart-Nr., Worker-Grund, ob tatsächlich ein weiterer Dart steckte (Nutzerangabe), Capture-/Aufnahmereferenz. Auswertung:
Fälle je 100 Darts und je dichter Gruppe (Abstand < 15 mm). Grundlage der Entscheidung P1 vs. P2/P2+. Vorbereitung
offline: Zähler/Export im Worker-/Bridge-Protokoll (prüfen, ob vorhandene Ereignisse genügen), Notizfeld in PK-19a.

## 6b. Speicherbedarf (gemessen 20.11.2026 an vorhandenen Daten)
| Datenart | Inhalt | Größe |
|---|---|---|
| Spiel-Datenbank (`live501/app/localdarts.db`) | Spiele, Würfe, Korrekturen | 0,2 MB für alle bisherigen Spiele |
| Live-Capture je erkanntem Dart | je Kamera Vorher-/Nachher-PNG 1280×720 (6 × ~0,86 MB) + `capture.json` | ~5,3 MB/Dart (244 Darts = 1,3 GB) |
| → je Spiel 501 (~50–60 Darts) | | ~0,3 GB |
| Datensatz handplatziert (PK-11) | Bursts je Zustand, Leerbilder, Kalibrierung, Bericht | ~13,5–14 MB/Platzierung (Probe 25 = 338 MB, Teil 1 60 = 838 MB) |
| Daueraufnahme Zeile K (Recorder v1, PNG verlustfrei) | 3 Kameras × 10 Bilder/s × ~0,86 MB | **~26 MB/s ≈ 1,5 GB/min** (rechnerisch, nicht gemessen) |
Folgerung Zeile K (E-49: Umsetzung als Ereignisaufnahme mit RAM-Ringpuffer, PK-19b): nur kurze Abschnitte (je 1 Spielrunde ≈ 2–3 min ≈ 3–5 GB), insgesamt ≤ ~30 GB; freier Platz C: 108 GB
(20.11.). Verlustbehaftete Kompression (JPEG) verworfen, solange Bewegungs-/Rauschverhalten geprüft wird.

## 7. Bis zur Datenerfassung zurückgestellt
- Abschlussbewertung der Treffergenauigkeit (Holdout).
- PK-16e Masken (E-33: erst mit bestätigter Wahrheit).
- PK-12 Kalibrierung zweier Ringkanten.
- E-41 Prüfpunkte PK-16k am Board, Prüfpunkte 7–9 PK-16h.
- PK-16g kann offline entwickelt werden, Nachweis am Board offen.
