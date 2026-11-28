# Analyse: Leerbild-Bestätigung automatisieren (27.11.2026, Manager)

Status: Überlegung, nichts umgesetzt. Aufwände sind **Schätzungen**, Laufzeiten nur wo gemessen (Quelle genannt).

## Ausgangslage
- Heute (E-63, E-79, E-81): neue Leer-Referenz nur per Nutzerklick, zusätzlich Objektveto gegen die
  Kalibrierreferenz K (E-80, P1.2b2). Klick nötig nach Prozessstart, nach jedem `rearm` (Spielwechsel/Fortsetzen),
  nach Worker-Neustart. Nach regulärer Entnahme erkennt das System LEER bereits automatisch (gegen bestätigte Referenz).
- Messdaten: Veto REPLAY 0/282 saubere Leerbilder abgelehnt, 356/356 belegte abgelehnt, Abstand ~8×/~11×
  (`.local/p12b-veto/BERICHT.md`); nur Board ≤ 170 mm. Band 170–230 mm (Zahlenring/Außenrand) nicht prüfbar (reale
  Leerbilder dort bis L = 2848). Lichtwechsel nicht gemessen. Vetodauer: ~2,2 s (E-80), 2,6 s SIMULIERT bzw. 1,1 s
  REPLAY (P1.2b2-Messung); Aufnahme gesamt 4,2–7,5 s.
- E-63 hatte eine automatische Freigabe verworfen (damals kein qualifizierter Schwellensatz). Mit E-80 liegt jetzt
  ein Kriterium mit 0 Fehlannahmen und 0 Fehlablehnungen auf den vorhandenen Daten vor – Grundlage neu zu bewerten.

## Methoden

### M1 Auto-Freigabe durch das Objektveto
Nach Einregelzeit und ≥ 1 s Ruhe löst der Worker die Aufnahme selbst aus; übernommen nur, wenn Veto für alle Kameras
„ok“ und das Schlusstor (E-83/E-84) besteht. Sonst bleibt der Hinweis mit Bildern (P1.2c) und Klick als Rückfall.
- Restrisiko: Objekt im Band 170–230 mm (Dart im Zahlenring/Außenrand, Hand am Rand) würde in die Referenz übernommen;
  dünne/farbgleiche Strukturen (E-63: synthetisch nicht alle erkannt); Lichtwechsel gegen alte K → eher Fehlablehnung
  (sicher, aber lästig).
- Implementierung: klein–mittel (1 Paket; Auslöser im Worker, Wiederholungsgrenze, UI-Text „automatisch bestätigt“,
  Tests). Kritisch → Review. Vorher: Replay-Simulation über alle Captures (wie oft/wie schnell würde Auto-Freigabe
  greifen, Fehlannahmen) und Lichtwechselmessung am Board (Hardware, nur nach Freigabe).
- Betrieb: nur in unbestätigten Phasen; je Versuch ein Veto (~1–2,6 s auf einem Kern); Wiederholung höchstens alle
  ~10 s bei Veto → grob ≤ 25 % eines Kerns, nur solange unbestätigt; im Spiel 0. Klicks: 0 im Normalfall.
- Produktentscheidung nötig (Abkehr von E-63-Grundsatz).

### M2 Referenz über Spielwechsel erhalten (Kontinuität)
Statt nach jedem `rearm` neu zu bestätigen, beobachtet der Worker das Board auch im Standby weiter. Die bestätigte
Referenz bleibt nur gültig, wenn seit der letzten bestätigten LEER-Meldung keine Bewegung/Abweichung auftrat
(Vollbild leer gegen Referenz bei `rearm`) und zusätzlich das Veto gegen K „ok“ ist; sonst Hinweis wie heute.
- Adressiert den häufigsten Fall (Spielwechsel/Fortsetzen). E-81 hatte den Erhalt verworfen, weil ein schwach
  sichtbarer bekannter Dart als leer galt; M2 verlangt deshalb ununterbrochene Beobachtung + Veto statt Erhalt allein.
- Implementierung: mittel–groß (Zustandsautomat Worker/Bridge, Standby-Auswertung, E-81 ersetzen, viele Abläufe testen).
  Kritisch, mehrere Reviews zu erwarten.
- Betrieb: Standby-Auswertung kostet wie die laufende Erkennung (Kameras sind seit P1.1 ohnehin offen; Last nicht
  gemessen); ein Veto je `rearm`. Klicks: nur noch nach Prozessstart/Neustart/Unregelmäßigkeit.

### M3 Kombination M1 + M2
Klickfreier Normalbetrieb; Klick nur, wenn Veto oder Kontinuität scheitern. Aufwand Summe von M1 und M2 (M1 zuerst,
da kleiner und unabhängig).

### M4 Kalibrierreferenz K aktuell halten
K bei jeder Kalibrierung neu und mit Lichtausgleich vergleichen, damit das Veto bei geändertem Licht seltener
fälschlich ablehnt. Verbessert M1/M2-Verfügbarkeit, nicht die Sicherheit. Mittel; braucht Messreihe Licht (Hardware).

### M5 Kompaktes ML-Modell „Board leer?“ (ADR-0001)
Kleines CNN je Kamera auf Board-Ausschnitt; Trainingsdaten aus Captures (≥ 282 leer, ≥ 356 belegt, mehr nötig).
- Könnte das Band 170–230 mm abdecken. Groß (Datenaufbereitung, Training, Validierung, Generalisierung Licht,
  Wartung). Betrieb: voraussichtlich < 0,2 s je Bildsatz auf CPU (nicht gemessen). Erst sinnvoll, wenn M1 an
  Fehlablehnungen oder am Randband scheitert.

## Empfehlung
1. Jetzt nichts ändern; P1.2c (Bilder beim Bestätigen) fertigstellen – Voraussetzung jeder Variante als Rückfall.
2. Als nächstes Messpaket **M1-Replay-Simulation** (ohne Hardware, klein): Auto-Freigabe über alle Captures
   nachspielen; Kennzahlen Fehlannahmen, Fehlablehnungen, Zeit bis Freigabe; Randband-Fälle zählen.
3. Bei gutem Ergebnis: Nutzerentscheidung M1; danach Lichtmessung am Board (nach Bereitschaftsmeldung).
4. M2 erst nach M1 und nur, wenn Klicks bei Spielwechseln dann noch stören.

## Ergebnis A1 (28.11.2026, REPLAY, Bericht `.local/a1-autofreigabe/BERICHT.md`, Werkzeug `vision/tools/autofreigabe_replay.py`)
- 11 Sitzungen mit Captures (441 Paare, 597 Bildzeitpunkte); 112 Versuche mit belegter Ruhe: 0 Fehlannahmen, 0 Fehlablehnungen
  **nach vorhandenen Labels** – 109+2 leer (überwiegend schwache Labels: historische LEER-Ereignisse), 1 Hand (von allen drei
  Kameras gesperrt). Nur 3 belegte Bildsätze im Proxy (alle abgelehnt), Zonen unbekannt; 5 akzeptierte Sätze unklar.
- Veto-Rechenzeit Median 1,88 s, p95 1,98 s je Versuch (dieser Rechner, REPLAY).
- Schlusstor E-83/E-84 nicht nachspielbar (Captures sind ereignisgebundene Einzelpaare, kein Bildstrom); Zeit bis Freigabe offen.
- Folgerung: Die vorhandenen Daten belegen M1 **nicht** ausreichend (zu wenige belegte Fälle, keine Zonen 170–230 mm, kein
  Lichtwechsel). Für eine Entscheidung nötig: gezielte Aufnahmesitzung mit dem Nutzer (Hardware, nach Bereitschaftsmeldung) –
  kontinuierlicher Strom bei leerem Board, je Zone Darts (Board, Randband 170–230 mm, außen), Hand/Arm, Lichtwechsel; am besten
  zusammen mit der Lichtmessung P1.3. Bis dahin bleibt die manuelle Bestätigung (E-63).
