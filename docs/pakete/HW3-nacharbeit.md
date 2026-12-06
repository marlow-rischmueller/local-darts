# HW3-Nacharbeit (Befunde 06.12.2026, Status AKTUELLE_HARDWARE)

Quelle: HW3 am Dell (Teile A, B, D; C1 abgebrochen, C3/E/F verschoben), Nutzerfeedback `.local/hw3/feedback-A.md`,
Ereignisse in `localdarts.db` und Worker-Protokoll `captures/2026-12-06T181806…/events.jsonl`. Bericht
`.local/berichte/HW3-Bericht-2026-12-06.html`.

## Kritisch (Tests zuerst, unabhängiges Review)

### H1 Leerbild bleibt nach Surround-Treffern in TEILENTNAHME hängen
- Beleg: Match `10870a0f…`, 19:49:29–38 MISS (r ≈ 181/228 mm, Surround) und S13. Nach dem Ziehen meldet der Worker 19:49:43
  `TEILENTNAHME/teilweise_rueckkehr` und bleibt dort 2 min 12 s; nur Statusmeldungen, **kein automatischer Leerbildversuch**.
  „Weiter“ (19:50:08) ändert nichts. Manuelles „Leerbild neu aufnehmen“ 19:51:55 wird sofort angenommen → Board war leer.
- Ursache (Arbeitshypothese aus dem Protokoll): K1 versucht die automatische Übernahme nur bei unbestätigter Referenz, nicht im
  Zustand TEILENTNAHME. Eine bleibende Bildänderung im Surround (Loch/Abdruck/verschobener Ring) gilt als „Dart noch da“.
- Plan: Steht TEILENTNAHME ≥ 5 s unverändert (Stichprobenbild ruhig), startet der Worker denselben automatischen Leerbildversuch
  mit Objektveto wie K1. Objekt erkannt → Klartext „Objekt erkannt (Kamera …) – bitte entfernen“ + Knopf; kein Objekt → neue
  Referenz still übernehmen. Kein falsches LEER: Veto bleibt Pflicht. Tests: synthetische Folge Surround-Treffer → Ziehen → Restabdruck;
  Gegenprobe steckender Dart bleibt TEILENTNAHME. Replay-Abgleich M1/live501 (keine Verschlechterung).

### H2 Kalibrierung hängt im Live-Betrieb (V1-Parallelfit)
- Beleg: 20:30:52 startet der Worker drei `multiprocessing`-spawn-Prozesse; nach > 90 s je 19 MB / 0,15 s CPU (nie über den
  Interpreterstart hinaus), Job `running`, `cameras={}`. Replay-/Testlauf von V1 war grün; im Live-Startpfad (Konsolen-Starter,
  Job-Objekt, stdin/stdout als JSON-Kanal) laufen die Kinder nicht an. Frist 120 s greift erst danach.
- Plan (einfacher Ansatz zuerst): Live-Fit wieder **seriell** im Worker (HW2: ~22 s gesamt, bewährt); V1-Parallelfit bleibt im Code
  abgeschaltet, bis ein Test mit dem echten Startpfad (Starter → Worker → Fit) grün ist. Zusätzlich: Fortschritt je Kamera in der
  Oberfläche und klare Meldung bei Frist. Test: Kalibrier-Job über den echten Startweg mit Replay-Kameras endet < 60 s.

### H3 Falscher Hinweis „Dart verworfen; manuell nachtragen“ nach Erkennungsneustart
- Beleg: B3 — S1 gebucht (seq 18), Neustart, „Weiter“, danach Hinweis „nachtragen“. Folgt man ihm, wird S1 doppelt gebucht.
- Ursache: `bridge.py` setzt `dart_verworfen` auch, wenn der neue Worker einen **schon steckenden** Dart in einer geschützten
  Aufnahme (E-78) bzw. bei `wait_for_empty` meldet.
- Plan: In diesen beiden Fällen eigener Hinweis ohne Nachtragen („Steckender Dart ignoriert – bitte ziehen“);
  „nachtragen“ nur, wenn ein neuer Wurf einer offenen Aufnahme verworfen wurde. Tests für beide Pfade + Gegenprobe.

## Hoch (normal, Tests + Review des Diffs)

### H4 Beendetes/abgebrochenes Spiel bleibt an die Kameras gebunden
- Beleg: B4-Spiel `ea214005…` ABGEBROCHEN, `attached_match` bleibt → „Kalibrierung ist nur ohne gebundenes Spiel möglich“; der
  einzige Weg („Test beenden“) war nicht auffindbar → Neustart nötig.
- Plan: Server löst die Bindung automatisch bei Spielende/Abbruch (Standby); Kalibrierseite bietet bei Bindung „Spiel lösen“.

## Oberfläche (normal, Firefox-Browsertests)
- U1 Startseite entschlacken: nur Modustitel; Erklärung erst auf der Modusseite. „Letztes Spiel wiederholen“ entfernen (Revanche
  nach Spielende bleibt). Cricket-Varianten (No Score, Cut Throat …) als Optionen im Cricket-Setup statt eigener Modi.
- U2 Korrektur wie in der alten Oberfläche: Pfeiltasten verschieben die **Position** fein (mit Lupe), Ziehen mit Lupe; Segmentwahl
  separat. Regression aus U-Neu.
- U3 Treffermarker klein (Punkt + Kontur, Nummer daneben), überlappende Darts auseinanderhaltbar; Tippen trifft das Board, nicht
  den Marker, wenn ein Dart ausgewählt ist.
- U4 Überworfen (Bust) deutlich im Spielbereich (Overlay/Farbe, ggf. Ansage), nicht nur Statuszeile.
- U5 Browser-Zurück aus ⋯-Menüs führt direkt ins Spiel (Menüs ersetzen den Verlaufseintrag statt neue anzulegen).
- U6 Cricket: Marks (0/1/2/3) größer; Zahl, die alle geschlossen haben, deutlich als „tot“ markieren.
- U7a Punkteansage (Nutzer 06.12.: Zahl/Zeitpunkt ok; „8.“ wird als Ordinalzahl gesprochen; Stimme robotisch; Option 1 = Windows-Stimmen):
  Text ohne Punkt nach Zahlen (`caller.js` `${points}.`); Stimmenauswahl (gibt es schon: System › Service › Anzeige und Ton › Stimme)
  gut sichtbar mit Knopf „Probe anhören“ (Beispielansage, z. B. „Acht. Sie benötigen 32“); alle lokalen Stimmen der Sprache listen;
  Sprechtempo als Einstellung (0,8–1,3). Hinweis: Edge zeigt Hedda/Katja/Stefan, Firefox nur Hedda (SAPI). U7b Piper: nach HW4 (E-150).
- Bestätigt (keine Änderung): Erfolgreiche automatische Leerbildaufnahme bleibt im Spiel still; Meldung nur bei Fehlschlag, im Testmodus sichtbar.

## Reihenfolge
1. H2 seriell (klein) → 2. H3 → 3. H4 → 4. H1 (größter Umfang, Replay) → 5. U2+U3 (Korrektur) → 6. U1, U4, U5, U6 → 7. HW4 (Rest C, E, F + Wiederholung H1–H4).
Merge nach `main` erst nach HW4 ohne kritischen Befund; bis dahin nur Feature-Branch pushen (nach Nutzerfreigabe).
