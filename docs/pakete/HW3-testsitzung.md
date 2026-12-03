# HW3 – Hardware-Testsitzung mit dem Nutzer (Termin offen; nur nach „HW3 bereit“, E-138)

Ziel: ca. 1,5 h am Board. Abnahme der seit HW2 gebauten Funktionen auf echter Hardware, vor allem der neuen Oberfläche am
Hochkant-TV. Der Nutzer führt Handgriffe aus und notiert nur Abweichungen; Messwerte aus Journal, Captures und
Bestätigungsexport (Status `AKTUELLE_HARDWARE`, Auswertung danach `REPLAY`). Teile einzeln abbrechbar, Reihenfolge nach Wichtigkeit.
Ablaufvorlage und Werkzeuge wie HW2 (`docs/pakete/HW2-testsitzung.md`, `vision/tools/hw2_auswertung.py`).

## Vorbereitung (Manager, ohne Hardware)
1. Hauptlinie vollständig grün (App-Suite allein, Node, Vision mit Echtdaten), Stand im Bericht.
2. Sicherung der produktiven Kalibrierung + App-DB + `camera_assignment` als neuer Snapshot unter `LocalDartsData\snapshots\` mit SHA256 (nur anlegen).
3. Checkliste `.local/hw3/checkliste.html` im Stil der Oberfläche (Druck/TV).
4. Neue UI unter `/neu` auf 1080×1920 und 1920×1080 per Screenshot vorab geprüft.

## Vom Nutzer benötigt
- 3 Darts, ca. 1,5 h, TV hochkant (kein Handy: Handytests ruhen, E-134). Bereitschaftsmeldung „HW3 bereit“ – erst dann Kamerazugriff. Live-Server vorher beenden.

## Teil A – Neue Oberfläche am Hochkant-TV (ca. 30 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| A1 | Start per Verknüpfung, Browser auf `/neu` | Start mit Modi nach Kategorien, lesbar aus Wurfdistanz | U-Neu, DESIGN.md |
| A2 | X01 501, 2 Spieler, Best of 3 Legs, 2 Legs spielen | Treffer sofort sichtbar, Legs-Anzeige, Checkout-Vorschlag | U-Neu Spielansicht |
| A3 | Einen Dart per Tippen und per Pfeiltasten korrigieren | Korrektur ohne Zahlenfeld, Enter bestätigt | DESIGN.md Direkte Bedienung |
| A4 | Spielende ansehen | Siegseite, Spieldauer, Heatmap | U-Neu Teil 4 |
| A5 | Cricket mit 6 Spielern (Nutzer wirft für alle), 3 Runden | Kompaktansicht, Marks-Tabelle scrollbar | Paket C |
| A6 | Profil öffnen, Statistik mit Zeitraum, Vergleich zweier Profile | Kennzahlen, Achsenbeschriftung | STAT2 |

## Teil B – Leerbild automatisch und Ausbullen per Kamera (ca. 25 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| B1 | Nach einem Durchgang Darts ziehen | Leerbild wird selbst aufgenommen, keine Rückfrage | K1 |
| B2 | Einen Dart stecken lassen, 30 s warten | Klartext „Objekt erkannt … bitte entfernen“, CPU-Anzeige moderat | K1b (Backoff, CPU) |
| B3 | Kill-Test: Erkennung beenden (Service) während ein Dart steckt | Hinweis „Erkennung neu gestartet …“, kein Dart verloren/doppelt | K1 |
| B4 | Ausbullen per Kamera mit 2 Spielern, je 1 Dart | Rangfolge mit Abstand in mm; Messschieber-Kontrolle von 2 Darts | F3.11 B, RULE-004 |

## Teil C – Kalibrierung parallel (ca. 15 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| C1 | System → Kalibrierung → „Neu kalibrieren“ (Board leer) | Fit spürbar schneller als HW2 (Zeit notieren), Ampel/Klartext | V1 |
| C2 | Während C1 nichts tun; danach alte Kalibrierung behalten oder übernehmen (Nutzer entscheidet) | Erkennung läuft danach normal | V1, CAL-Versionierung |
| C3 | 6 Kontrollwürfe im Testmodus | korrekt gebucht | Kalibrierqualität |

## Teil D – Sicherung (5 min)
| D1 | System → „Sicherung jetzt anlegen“ | Erfolgsmeldung, Eintrag „manuell“ in der Liste | F1, BK1 |

## Auswertung danach (ohne Hardware)
Latenz/Erkennungsquote aus Journal und Bestätigungsexport, CPU-Verlauf bei steckendem Dart, Fit-Dauer; Bericht mit Status
`AKTUELLE_HARDWARE`/`REPLAY` und Datenreferenz. Rohaufnahmen nie ändern.
