# HW4 – Hardware-Testsitzung mit dem Nutzer (11.12.2026 abends; Kamera erst nach „HW4 bereit“)

Ziel: Korrekturen aus HW3 (H1–H4, U1–U7a, `HW3-nacharbeit.md`) und die offenen Teile C, E, F aus HW3 am echten Board prüfen.
Dauer ca. 1 h 40 min. B und C sind Pflicht, D wichtig, E und F einzeln abbrechbar. Ergebnisse `AKTUELLE_HARDWARE`.

**Abbruch:** Sofort stoppen und melden: falsch gebuchter Dart, den die Anzeige als SICHER führt; Board gilt als leer, obwohl ein Dart steckt; Dart doppelt oder verloren; Kalibrierung hängt über 2 min.

**Vom Nutzer:** 3 Darts, Lichtring, TV hochkant, Task-Manager für C4. Nach „HW4 bereit“ laufen keine Tests oder Agenten.

## Teil A – Start (5 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| A1 | Lichtring an, Board leer. Start per Desktop-Symbol „LocalDarts“. | Browser öffnet die Startseite, Systemcheck ohne Fehler, drei Kameras OK (System → Kameras). | Startpfad |
| A2 | Startseite aus Wurfdistanz ansehen. | Nur Modustitel, kein Knopf „Letztes Spiel wiederholen“, nicht mehr überladen. | U1 |

## Teil B – Kalibrierung, kritisch (20 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| B1 | X01 mit 2 Gästen starten, 1 Dart werfen und ziehen, dann ⋯ → „Spiel abbrechen“. Ohne Neustart System → Kalibrierung öffnen. | „Neu kalibrieren“ ist freigegeben. Kein Hinweis auf ein gebundenes Spiel. | H4 |
| B2 | „Kamerabilder prüfen“, dann „Neu kalibrieren“. Zeit vom Bestätigen bis „Kalibrierung aufgenommen“ notieren. | Fertig, kein Hängen. Vergleich HW2: ca. 22 s. Nach 2 min ohne Ergebnis abbrechen und melden. | H2, C1 |
| B3 | Werte ansehen und entscheiden: „Aktivieren“ oder alte Kalibrierung behalten. | Alle Kameras OK, Fit und Kreuzvalidierung höchstens 1,5 mm. Die alte bleibt als Rückweg erhalten. | C2 |
| B4 | X01 starten, 6 Kontrollwürfe: 2 × Single, 1 × Double, 1 × Triple, 1 × Bull, 1 × nahe am Draht. | Alle Felder richtig gebucht. Geworfenes und gebuchtes Feld bei Abweichung notieren. | C3 |

## Teil C – Leerbild und Neustart, kritisch (20 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| C1 | Aufnahme mit mindestens einem Dart in den Surround werfen, alle Darts ziehen, Hand weg, 15 s warten. Dreimal wiederholen. | Erkennung läuft jedes Mal von selbst weiter, ohne „Leerbild neu aufnehmen“. Im Spiel keine Erfolgsmeldung. | H1 |
| C2 | Gegenprobe: 2 Darts werfen, nur einen ziehen, 30 s warten. Danach den zweiten ziehen. | Solange ein Dart steckt: keine Freigabe, kein Spielerwechsel. Nach dem Ziehen geht es weiter. | H1 Gegenprobe |
| C3 | Gegenprobe Surround: 1 Dart in den Surround, 1 ins Board. Nur den Dart im Board ziehen, 30 s warten. | Board gilt nicht als leer, solange der Dart im Surround steckt. | H1 Restrisiko |
| C4 | 1 Dart werfen und stecken lassen. Claude nennt die Prozessnummer (PID), du beendest sie im Task-Manager. | Erkennung startet neu. „Steckender Dart ignoriert – bitte Darts ziehen.“, keine Aufforderung zum Nachtragen. | H3 |
| C5 | Dart ziehen, „Weiter“ tippen, 3 neue Darts werfen. | Der Dart aus C4 zählt genau einmal, die neuen Darts werden erkannt. | H3 |

## Teil D – Korrektur und Spielansicht am Hochkant-TV (20 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| D1 | 2–3 Darts eng zusammen werfen. Marker aus Wurfdistanz ansehen. | Kleine Marker mit Nummer, Darts einzeln erkennbar. | U3 |
| D2 | Einen Dart antippen und mit den Pfeiltasten verschieben, Enter. | Die Position wandert fein, die Lupe zeigt die Stelle, Enter übernimmt. | U2 |
| D3 | Einen Dart mit Maus oder Finger ziehen und loslassen. | Lupe erscheint und verdeckt die Stelle nicht, Korrektur sitzt. | U2 |
| D4 | X01 mit kleinem Startwert starten und absichtlich überwerfen. | „Überworfen“ deutlich im Spielbereich, aus Wurfdistanz lesbar. | U4 |
| D5 | Im Spiel ⋯ → „Test & Bestätigung“, dort zwischen Systembereichen wechseln, dann einmal Browser-Zurück. | Direkt zurück im Spiel. | U5 |
| D6 | Cricket: Variante im Setup wählen, 2 Spieler, einige Runden. | Varianten im Setup statt eigener Kacheln, Marks gut lesbar. | U1, U6 |
| D7 | In Cricket eine Zahl von beiden Spielern schließen (Darts dürfen angetippt werden). | Die Zahl ist klar als tot markiert. | U6 |

## Teil E – Ansage, Turnier, Statistik (20 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| E1 | System → Service → Anzeige und Ton: Punkteansage an, jede Stimme mit „Probe anhören“ prüfen, Sprechtempo einstellen. | Alle lokalen Stimmen wählbar. Beste Stimme notieren. | U7a |
| E2 | Eine Aufnahme mit 8 Punkten werfen oder eintragen. | Gesprochen „acht“, nicht „achte“. Lautstärke am TV reicht. | U7a |
| E3 | Sprache auf Englisch stellen und Probe anhören. | Englische Ansage oder klarer Hinweis auf das fehlende Sprachpaket. | E1 aus HW3 |
| E4 | Turnier anlegen: 8 Gäste, Double Elimination, nur Übersicht ansehen. | Beide Bäume am Hochkant-TV lesbar. | E2 aus HW3 |
| E5 | Profil öffnen: Spielstärke (Elo) und Meilensteine. | Werte und Verlauf plausibel. | E3 aus HW3 |
| E6 | X01 mit zwei Profilen, Handicap-Vorschlag ansehen. | Vorschlag nur bei genug Partien, sonst keiner. | E4 aus HW3 |

## Teil F – Revanche und Arcade (15 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| F1 | Kurzes X01 zu Ende spielen, dann „Revanche“. | Gleiche Spieler und Einstellungen, Anwurf wechselt. | F2 aus HW3 |
| F2 | Golf: 2 Bahnen werfen. | Bahnziel und Schläge verständlich. Eindruck notieren. | F3 aus HW3 |
| F3 | Bingo oder Schiffe versenken (Einfach): 2 Runden. | Treffer markiert, Regeln verständlich. | F4 aus HW3 |
| F4 | Optional: Weltraum-Abwehr oder Schatzsuche anspielen. | Am Hochkant-TV lesbar. | F5 aus HW3 |

## Auswertung danach (ohne Hardware)
Ereignisse in `localdarts.db`, Worker-Protokoll `captures/*/events.jsonl` und Serverlog lesen: Kalibrierdauer, Zeit vom Ziehen bis LEER (C1),
Verhalten nach Neustart (C4/C5), Trefferquote der Kontrollwürfe. Rohaufnahmen nie ändern. Befunde nach Schwere in ein Nacharbeitspaket.

## Ergebnis (11.12.2026, AKTUELLE_HARDWARE)
Bestanden, kein kritischer Befund. A–E und F1–F3 durchgeführt, F4 ausgelassen; E5/E6 vom Manager geprüft (nur Startwerte, keine gewertete Partie zwischen zwei
Profilen). Kalibrierung 23,6 s; Kontrollwürfe 6/6; Neustart der Erkennung ~8 s ohne Doppelbuchung. Der H1-Automatikversuch wurde nicht ausgelöst. Festlegungen: E-153.
