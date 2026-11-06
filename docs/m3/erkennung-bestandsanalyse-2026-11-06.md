# Bestandsanalyse Darterkennung (06.11.2026)

Teststatus REPLAY und CODEINSPEKTION, keine Produktänderung, kein Kamerazugriff. Einziger neuer Lauf: `.local/analysen/erkennung_2026-11-06/kombi.py` (unveränderter PK-05c-Code gegen vorhandene Oktober-Kalibriermodelle). Keine Wahrheit vorhanden: `detection.label` ist ein Fremdlabel von dartscore.

## Kernaussagen
- Die niedrige SICHER-Quote beruht nicht überwiegend auf der Kalibrierung, sondern auf Maske und Achsfindung. Die Kalibrierung war beim Replay 8 bis 23 Minuten alt.
- Bessere Kalibrierung auf denselben Bildern: 15 → 17 SICHER. Der Lauf ist kein Sicherheitsnachweis, der PK-05c-BLOCKER bleibt offen.
- Für den heutigen Aufbau ist die Kalibrierung dagegen veraltet (3,3 bis 5,4 mm Lageänderung bei r = 160 mm). Das Replay sagt darüber nichts aus.
- Es fehlt ein Datensatz mit Wahrheit. Ohne ihn ist keine Trefferquote und kein fairer Verfahrensvergleich möglich.

## Neu-Replay
45 Aufnahmen vom 24.10., PK-05c `observe_camera` und `fuse`, ohne Automat, ohne Lagekorrektur (P90 Referenz → Aufnahmen höchstens 0,69 px).

| Kalibrierung | SICHER | Segment = Fremdlabel, alle | davon SICHER | Achsen-Restfehler Median / P90 mm | Restfehler ≤ 3 mm |
|---|---:|---:|---:|---:|---:|
| Original, 9 Klicks | 15 | 41/45 | 15/15 | 1,98 / 17,49 | 24/36 |
| H+k1, Ringkanten | 17 | 41/45 | 17/17 | 1,14 / 15,89 | 27/38 |
| H+k1, Mittellinien | 17 | 41/45 | 17/17 | 1,21 / 16,66 | 27/37 |
| H neu, Mittellinien, ohne k1 | 17 | 42/45 | 17/17 | 1,20 / 12,11 | 26/35 |

- Die zwei neuen SICHER (`874490`, `990540`) sind beide MISS. Der Gewinn entsteht auch ohne k1, also aus dem besseren Fit, nicht aus dem Linsenterm.
- Gründe bei H+k1 Mittellinien: `uneinig` 8, `endpunkt` 7, `mehrdeutig` 6, `zu_wenig_kameras` 4, `drahtnah` 3.
- Der P90 des Restfehlers bleibt bei 12 bis 17 mm: Einzelne falsche Achsen, keine Geometrieunschärfe.

## Datenlage
- Kalibrierung lokal: S15 00:54:45, S20 01:02:42, S16 01:05:15; Würfe 01:13:29 bis 01:17:58 am 24.10.2026. Je 9 Klickpunkte, `undistorted: false`.
- Fremdlabels Nutzerwürfe: 34 Single, 5 Triple, 6 MISS, 0 Double, 0 Bull. 15 von 45 mit dartscore-Konfidenz unter 0,5.
- Nur von dartscore ausgelöste Würfe, also keine von dartscore verpassten Darts.
- Lichtzustand am 24.10. im Praxistest nicht festgehalten (am 22.10. Lichtring an). JPEG-Qualität 92. Helligkeit stabil (Mittel 130/130/115, Streuung 0,2 bis 1,3). Über 250 im Zentralausschnitt: S15 14,9 %, S16 17,3 %, S20 0,9 %; helle Segmente sind bei S15 und S16 teils gesättigt.
- Datum der Boardverstellung unbekannt. Liegt sie nach dem 05.11., gelten auch die Leerbilder vom 05.11. und die PK-10-Kandidaten nicht mehr.

## Vorschlag zur Entscheidung
Reihenfolge: PK-10b abschließen, neu kalibrieren, Wahrheitsdatensatz aufnehmen, PK-05c-Sicherheitsprüfung reparieren, Hough-Achse als Variante, dann austauschbare Schnittstelle und Verfahren B, Vergleich auf gesperrtem Testteil, Entscheidung per ADR. Noch nichts davon ist beauftragt.
