# HW4-N – Kurzer Boardtest mit dem Nutzer (12.12.2026 abends; Kamera erst nach „Boardtest bereit“)

Ziel: Nur die Punkte der HW4-Nacharbeit (E-154, E-159), die sich nicht automatisch prüfen lassen. Dauer ca. 30 min.
Ergebnisse `AKTUELLE_HARDWARE`. Ist alles unauffällig, folgen danach Merge und Push nach `main` (Nutzer 12.12.).

**Abbruch:** Sofort stoppen und melden: falsch gebuchter Dart, den die Anzeige als SICHER führt; Board gilt als leer, obwohl ein Dart
steckt; Dart doppelt oder verloren; Kalibrierung hängt über 2 min.

**Vom Nutzer:** 3 Darts, Lichtring an, TV hochkant, Firefox am PC (Server ist nur lokal erreichbar, Handytests nach E-134 gestrichen). Nach „Boardtest bereit“ laufen keine Tests oder Agenten.

**Start (Claude):** `tools\Start-Live501.ps1 -Live -Hardwaretest -OpenBrowser` (nicht das Desktop-Symbol: das startet ohne Schutz der
Aufnahmen). Claude prüft danach selbst: neuer Aufnahmeordner enthält `AUFBEWAHREN`; beim Start wurde kein geschützter Lauf gelöscht.

## Teil A – Kalibrierung (Paket 6, 10 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| A1 | Board leer. System → Kalibrierung → „Neu kalibrieren“. | Schrittliste mit Häkchen läuft sichtbar durch, kein Hängen. | K3 |
| A2 | Ergebnis ansehen. | Tabelle „RMS-Vergleich (mm)“ bisher/neu je Kamera, plausible Werte. | K4 |
| A3 | Board-Raster je Kamera ansehen. | Ringe und Sektorlinien liegen auf dem echten Board (Abweichung höchstens etwa Drahtbreite). | K5 |
| A4 | Entscheiden: „Aktivieren“ oder alte behalten. Danach X01, 3 Kontrollwürfe (Single, Double/Triple, Bull). | Alle drei richtig gebucht. | Kalibrierung |

## Teil B – Leerbild-Restfall Surround (Paket 3, kritisch, 8 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| B1 | 1 Dart ins Board, 1 Dart weit außen in den Surround. Nur den Board-Dart ziehen und dabei den Surround-Dart leicht anstoßen. Hand weg, 30 s warten. | Board gilt nicht als leer, solange der Surround-Dart steckt; kein Spielerwechsel. | E-155 |
| B2 | Surround-Dart ziehen, 15 s warten. | Erkennung geht von selbst weiter, ohne „Leerbild neu aufnehmen“. | E-155 |

## Teil C – Touch (Paket 1, 5 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| C1 | Am PC in Firefox: Strg+Umschalt+M (Bildschirmgrößen testen), Gerät 390 × 844, Touch-Simulation an. Startseite, „Spiel einrichten“, Turnier einrichten, Turnierbaum, je einen Dialog öffnen und schließen. | Knöpfe groß genug für einen Finger, nichts überlappt oder ist abgeschnitten. | Touchziele 390 px |
| C2 | Falls der TV Touch hat: dieselben Seiten am Hochkant-TV. Sonst überspringen. | Wie C1. | Touchziele 1080 px |

## Teil D – Turnierbaum und Ansage (Pakete 4 und 1, 7 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| D1 | Turnier: 8 Gäste, Double Elimination. Baum am Hochkant-TV ansehen, Linien-Schalter ein/aus. | Kürzel (VF1, HF1, WF, L1, LF), Herkunft statt „Noch offen“, Grand Final abgesetzt, aus Wurfdistanz lesbar. | Entwurf A |
| D2 | Turnier abbrechen. Turnierliste ansehen. | Abgebrochenes Turnier ist ausgeblendet. | Paket 4 |
| D3 | System → Service → Anzeige und Ton: Punkteansage an, die neu geladenen Stimmen mit „Probe anhören“ prüfen. | Alle Stimmen wählbar und verständlich; beste Stimme notieren. | Stimmen |

## Nach dem Test (Claude)
Server regulär beenden. Neue Aufnahmeordner sind durch `AUFBEWAHREN` geschützt (zusätzlich in `aufbewahren.txt` eintragen ist nicht nötig).
Ergebnisse in `docs/HANDOFF.md` und `docs/STATUS.md`; bei unauffälligem Ergebnis Merge/Push nach `main`.
