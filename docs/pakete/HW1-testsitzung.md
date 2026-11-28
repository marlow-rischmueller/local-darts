# HW1 – Hardware-Testsitzung mit dem Nutzer (geplant 29./30.11.2026)

Ziel: In **einer** Sitzung von ca. 60–75 min alle offenen Hardwarenachweise und die Messdaten für P1.3 (Licht) und M1
(Leerbild-Automatik) gewinnen. Der Nutzer führt nur Handgriffe aus. Ein geführtes Skript sagt jeden Schritt an,
nimmt Daten auf und protokolliert. Ausgewertet wird danach offline durch Manager/Codex (REPLAY).

## Vorbereitung (Manager, vor der Sitzung, ohne Hardware)
1. Werkzeug **`tools/Start-HwSitzung.ps1`** und **`vision/tools/hw_sitzung.py`** (Codex, normal; Tests mit Fake-Kameras):
   - Ansage je Schritt im Terminal (groß, eindeutig); der Nutzer drückt **Enter**, sobald der Zustand hergestellt ist.
     Danach läuft die Aufnahme automatisch für die vorgegebene Dauer. **Ton** beim Ende. **`w`** wiederholt den Schritt,
     **`s`** überspringt ihn.
   - Kamerazugriff und Zuordnung S15/S16/S20 wie im Live-Worker (gleiche Identifikation, gleiche Auflösung). Kalibrierung
     aus `LocalDartsData\calibration\`.
   - Je Schritt: kontinuierlicher Bildstrom (verlustfrei, 5 Bilder/s je Kamera) plus **Protokoll-Label** (Board-Zustand,
     Zone, Licht) als Ground Truth in `LocalDartsData\hw1\<Sitzung>\`. Das Label stammt aus dem angesagten Schritt.
     Vorab Prüfung freier Speicher (Budget ≤ 8 GB); Abbruch mit Meldung, wenn er fehlt.
   - Zusätzlich je Schritt: Helligkeits-/Farbstatistik je Kamera, Objektveto-Ergebnis gegen K (wie live) als Online-Probe.
   - Am Ende: Zusammenfassung (Schritte ok/übersprungen, Datenmenge) und SHA256-Liste.
2. Checkliste Live-Teil (diese Datei, Teil B) mit erwarteten Anzeigen.
3. Vorabtest des Werkzeugs mit Fake-Kameras und `-PlanOnly` (zeigt alle Ansagen ohne Kamerazugriff).

## Stand Werkzeug (28.11.)
FERTIG `11c428f`: `tools\Start-HwSitzung.ps1` (Vorschau: `-PlanOnly`), `vision/tools/hw_sitzung.py` (`summary <Sitzung>`, `--bench`).
Schreib-Pool (2 Threads, Warteschlange 50), verpasste Zeitfenster werden gezählt (> 10 % → Schritt `failed`, `w` wiederholt).
Durchsatz `AKTUELLE_HARDWARE` ohne Kameras (Dart-PC, REPLAY-Bild 1280×720, 28.11. 09:35): 11,7–11,9 Sätze/s bei Bedarf 5
(Ziel ≥ 6) – Reserve für die Kamera-Threads. Vor der Sitzung prüft der Manager mit `--bench` erneut. Erwartete Daten ≈ 5,5 GB
(6000 PNG à ≈ 0,9 MB), Budget 8 GB.

**Ablauf für den Nutzer (Teil A):** Live-Server vorher beenden → `tools\Start-HwSitzung.ps1` → Ansage lesen, Zustand herstellen,
Enter → Ton abwarten → Enter für den nächsten Schritt (`w` wiederholt, `s` überspringt). Abbruch jederzeit mit Strg+C (bisherige
Schritte bleiben gültig).

## Vom Nutzer benötigt
- 3 Darts, Lampe/Lichtring schaltbar, ca. 75 min am Board, Handy oder zweiter Bildschirm für die Mobil-Ansicht (optional).
- Bereitschaftsmeldung „HW1 bereit“. Erst dann Kamerazugriff.

## Teil A – Geführte Aufnahmen (ca. 30 min, Skript `Start-HwSitzung.ps1`)
Reihenfolge ist auf wenige Handgriffe optimiert (Licht bleibt so lange wie möglich gleich, Darts werden nur nachgesteckt).

| # | Zustand (Ansage) | Dauer | Liefert |
|---|---|---|---|
| A1 | Board leer, Raumlicht normal, niemand davor | 60 s | Leer-Ruhe (M1 Fehlablehnung, P1.3 Basis) |
| A2 | Board leer, Person geht 2× langsam vor dem Board vorbei (Schatten) | 30 s | Bewegung/Schatten |
| A3 | Hand flach auf das Board halten, 5 s, wegnehmen, wiederholen | 30 s | Hand-Veto |
| A4 | 1 Dart im Feld nahe Mitte (Bull/Single) | 20 s | belegt, Board |
| A5 | + 2. Dart im Triple-/Doppelring | 20 s | belegt, Board, Rand der Doppelzone |
| A6 | + 3. Dart außerhalb des Doppelrings (Zahlenring, 170–230 mm) | 20 s | belegt, **Randband** |
| A7 | Alle Darts ziehen, nur 1 Dart im Zahlenring/Rand lassen | 20 s | nur Randband |
| A8 | 1 Dart ganz außen (Surround/neben dem Board) | 20 s | außerhalb |
| A9 | Board leer | 30 s | Leer nach Belegung |
| A10 | Board leer, Raumlicht **aus** (nur Board-Licht) | 30 s | Lichtwechsel |
| A11 | Board leer, Board-Licht aus / anders, Raumlicht an | 30 s | Lichtwechsel |
| A12 | Licht im Wechsel an/aus alle 5 s (Ansage zählt) | 30 s | schneller Wechsel, P1.3 |
| A13 | Licht normal, 1 Dart Board, dann Raumlicht aus | 30 s | Belegt + Lichtwechsel (Veto unter Licht) |
| A14 | Board leer, Licht normal (Abschluss) | 30 s | Rückkehr |

Ergebnis: ca. 7 min Bildstrom, beschriftet. Damit misst M1 Fehlannahmen und -ablehnungen je Zone, und P1.3 sieht die Erholung bei
Licht. Status später `REPLAY` aus `AKTUELLE_HARDWARE`-Aufnahmen.

## Teil B – Live-Betrieb (ca. 30 min, `tools\Start-Live501.ps1 -Live -OpenBrowser`)
Der Nutzer arbeitet die Liste ab und notiert nur Abweichungen (z. B. „B5 nicht wie erwartet“). Alles andere protokolliert
das System (Captures, Journal, Berichte).

| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| B1 | Start, Spiel 501 anlegen | Hinweis „Leerbild bestätigen“ **mit drei Kamerabildern** | P1.2c |
| B2 | 1 Dart stecken lassen, „Leerbild übernehmen“ | Ablehnung „Objekt im Board“, alte Referenz bleibt | P1.2b2 Veto |
| B3 | Dart ziehen, übernehmen | Erfolg nach ca. 4–8 s, Bilder verschwinden | P1.2b2/c |
| B4 | 2 Durchgänge à 3 Darts werfen, ziehen | korrekte Buchung, Durchgang schließt bei leerem Board | Grundfunktion |
| B5 | Mitten im Durchgang (1 Dart steckt) zur Startseite, Spiel fortsetzen | Durchgang bleibt offen, kein falsches Schließen; Leerbild-Hinweis | P1.1 rearm/E-81 |
| B6 | Zweites Spiel anlegen, wieder zum ersten wechseln | Standby dazwischen in Statuszeile, kein Datenmix | P1.1/P1.2c |
| B7 | Im Standby: USB einer Kamera ziehen, 10 s, einstecken | Statuszeile zeigt Ausfall im Standby, danach wieder ok | P1.2c G1 |
| B8 | Im Spiel: Kamera ziehen, einstecken | Sperre, sichtbarer Grund, Erholung, Leerbild nötig | P1.1/PK-16k |
| B9 | Erkennungsprozess beenden (Taskmanager, `python` des Workers) | Neustart automatisch, Leerbild unbestätigt, kein Dart verloren/doppelt | P1.1/G3 |
| B10 | 10 min normal spielen (1 Leg) | keine Fehlbuchung; Abweichungen notieren | Dauerbetrieb |
| B11 | Mobil-Ansicht öffnen (optional) | Bestätigung und Bilder auch mobil bedienbar | P1.2c UI |

## Teil C – Autostart (ca. 5 min)
| # | Handlung | Erwartet |
|---|---|---|
| C1 | `tools\Install-Autostart.ps1` ausführen (Anleitung im Skript) | Eintrag angelegt |
| C2 | Abmelden/anmelden (oder Neustart) | Server startet, Browser öffnet Startseite |

## Danach (Manager, ohne Nutzer)
- Auswertung A (M1: Fehlannahmen je Zone, Fehlablehnungen, Zeit bis Freigabe; P1.3: Häufigkeit und Dauer von Sperren bei
  Licht) → Entscheidungsvorlage M1 für den Nutzer, ggf. Paket P1.3b.
- Auswertung B/C → Status `AKTUELLE_HARDWARE` für P1.1/P1.2b/P1.2c/F3.7a in STATUS; Fehler als Pakete.
- Daten: Rohaufnahmen nie ändern; Pfade und SHA256 im Bericht.
