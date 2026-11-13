# PK-16 – Ergebnis des zweiten Live-Spieltests (13.11.2026, 00:28–01:15 MEZ)

Hardwaretest am Dell mit drei OV9732, Lichtring an, Stand `dc2010f` (`feature/mvp-auto-x01`, enthält PK-16a–d).
Leitung: Manager-Session (Opus 5.5), keine Codeänderungen während des Tests. Start mit
`tools\Start-Live501.ps1 -Live`, Server am Ende geordnet beendet ("Application shutdown complete").

## Daten (nicht in Git)
| Was | Ort |
|---|---|
| Spiel 1 (501 DO, 24 Aufnahmen, 62 Darts) | Bericht `%USERPROFILE%\LocalDartsData\live501\app\reports\956d032ce5c54368b206a6e8e6273a6b.json`, Captures `...\captures\2026-11-12T232929-341536Z-37b33cfd…` |
| Spiel 2 (501 DO, Prüfpunkte 3–8, 10 Aufnahmen, 28 Darts) | Bericht `...\reports\56b1753f97ca4127bc4e4aa12d6a6461.json`, Captures `...\captures\2026-11-12T235320-931528Z-6ef41a7c…` |
| Vorab-Kopie der App-Daten vom 07.11. | `%USERPROFILE%\LocalDartsData\snapshots\live501-app-vor-2026-11-13` |
| Protokoll des Managers, Serverlog, Auswertung | `.local/pk16-spieltest2/` (`notizen.md`, `server.log`, `report-auswertung.txt`) |

Sicherung auf `Z:` noch **nicht** erfolgt: Ziel `\\192.168.178.41\DevShare` war nicht erreichbar (Ping fehlgeschlagen).
Planlauf `Backup-Live501.ps1 -Generation 2026-11-13_live501` ohne `-Transfer` geprüft; Transfer nach Nutzerfreigabe
und erreichbarem Ziel.

## Prüfpunkte
| Nr. | Ergebnis | Beleg |
|---|---|---|
| 1 Entnahme nach drei Darts | **bestanden** | Kein Zusatztreffer beim Ziehen (Hauptfehler aus Test 1 behoben) |
| 2 Fünf Aufnahmen zügig | **bestanden** (im ganzen Spiel) | 34 von 34 Aufnahmen beider Spiele durch Entnahme bestätigt (`via TAKEOUT`), keine Teilentnahme-Hänger, keine abgewiesenen Darts |
| 3 Teilentnahme | **bestanden** | „Teilentnahme. Board prüfen …“, Bestätigung erst nach dem letzten Dart |
| 4 Hand vor dem Board | **bestanden** | Kein Treffer, keine Bestätigung |
| 5 Fehlwurf im Zahlenring | **bestanden** (aus Spiel 1) | 13 MISS bei r = 175–193 mm, keine vorzeitige Bestätigung |
| 6 Korrektur bleibt | **bestanden** | T20→T1 in Aufnahme 1 mit korrigiertem Wert bestätigt |
| 7 Leerbild neu aufnehmen | **NICHT bestanden** | Zweimal reproduziert (01:00:21, 01:00:46): „Leerbild nicht übernommen: Kamera S15 ohne frische, zugeordnete Daten.“ Ursache unten |
| 8 Ablehnung bei Bewegung | nicht aussagekräftig | Wegen Fehler 7 wird immer abgelehnt; Ablehnungspfad selbst sauber (Meldung, nichts geändert, Knopf wieder bedienbar) |
| 9 „Board nicht als leer erkannt“ | nicht aufgetreten | – |
| 10 Vollständiges 501 DO | **bestanden** (zweimal) | Überworfen/Checkout (vorläufig) richtig, „Spiel gewonnen“, Bericht herunterladbar |

Spielablauf und Entnahme sind damit am echten Board nachgewiesen. Offen sind die Leerbild-Neuaufnahme und vor allem
die Treffergenauigkeit.

## Fehler Leerbild-Neuaufnahme (PK-16b), Ursache
Aus Journal und Code, an beiden Versuchen gleich: Ruheprüfung erfüllt (11 Bildsätze, 1,01 s Ruhe, Kameras
identifiziert), Erfolg als `prepared_output` journalisiert, danach Archivierung der sechs PNG (ca. 1,5 s auf dem Dell).
Anschließend prüft `vision/src/localdarts_vision/live.py:841` mit `_stamps(self._source_metadata(), self._clock())`
erneut `jetzt − source_t ≤ max_frame_gap_s` (1,0 s). Während der Archivierung verarbeitet der Worker keine neuen
Bildsätze, die Stempel sind also zwangsläufig älter als 1 s → Ablehnung; S15 erscheint nur, weil sie zuerst geprüft
wird. Kalibrierreferenz blieb unverändert, Zustand sicher. Die Tests decken das nicht ab, weil die Archivierung dort
schnell ist. Nachbesserung: Schlussprüfung muss Unverändertheit der Stempel gegenüber der Ruheprüfung prüfen, nicht
ihr Alter relativ zur Uhr nach der Archivierung (bzw. Alter relativ zum Archivierungsbeginn); Test mit künstlich
verzögerter Archivierung.

## Treffergenauigkeit
Korrekturregel des Nutzers: korrigiert wurde in der Regel nur ein **falsches Feld**; richtiges Feld mit abweichender
Lage im Segment meist nicht. Die Zahlen sind daher eine Untergrenze der Feldfehler; Lagefehler innerhalb des Segments
sind daraus nicht messbar. Unkorrigierte Darts sind keine Ground Truth.

| | Spiel 1 | Spiel 2 | gesamt |
|---|---|---|---|
| automatische Darts | 62 | 28 | 90 |
| Feld korrigiert | 9 | 5 | **14 (16 %)** |
| nur Lage korrigiert, Feld gleich | 1 | 1 | 2 |
| Abstand erkannt↔Klick, Median / max | 12 / 50 mm | 19 / 147 mm | – |

Zusammenhang mit der Uneinigkeit der Kameras (`spread_mm` aus dem Worker-Journal, Zuordnung über die Position,
90 von 90 zugeordnet):

| Spread | Darts | Feld falsch |
|---|---|---|
| 0–10 mm | 33 | 0 |
| 10–50 mm | 14 | 1 |
| 50–100 mm | 28 | 4 |
| > 100 mm | 15 | **9** |

77 Darts aus nur zwei Kameras (14 Feldfehler), 12 aus drei Kameras (0 Feldfehler), 1 aus einer Kamera.
Beispiel 01:05 (Spiel 2, v0004-d2): S16+S20 mit 268 mm Spread als S8 gebucht, tatsächlich S20 (147 mm daneben).
Nutzerbewertung: „viel zu viele“ Korrekturen, im Vergleich zu Autodarts und dem Open-Source-Projekt „sehr
enttäuschend“, grobe Fehllagen „völlig inakzeptabel“.

Folgerung (Hypothese, noch zu belegen): Nicht eine übergewichtete Kamera, sondern die Fusion bucht Kamerapaare trotz
großen Widerspruchs, statt die dritte Sicht heranzuziehen oder abzulehnen; die meisten Fehler liegen nahe an
Draht/Ringgrenzen (3–20 mm). Zu prüfen: Spitzenschätzung je Kamera, warum die dritte Kamera so selten beiträgt
(PK-16e: mehrdeutige Sichten), Paarwahl und Gating nach Spread. Die gespeicherten Captures je Wurf sind die
Grundlage; 14 korrigierte Felder plus 33 Darts mit Spread < 10 mm ohne Feldfehler.

## Nutzerwünsche aus dem Test (neue Produktanforderungen)
1. Kameras und Worker beim Start des Werkzeugs im Hintergrund vorbereiten, damit nach „Spiel starten“ sofort
   geworfen werden kann (spürbare Wartezeit beim Start).
2. Korrektur am Board vereinfachen: Drag-and-drop des Treffers, optional Lupe; Treffer anklicken und mit
   Pfeiltasten verschieben.
3. Checkout-Vorschläge anzeigen, sobald der Spieler im Checkout-Bereich ist.

## Nebenbefunde
- Worker-Journal von Spiel 2 endet ohne `stop`-Eintrag (Sitzung 1 hatte einen). Prüfen, ob der Worker beim
  Serverende geordnet beendet wird.
- `vision/tools/pk16_live_auswertung.py` bricht auf den neuen Daten ab („capture missing command_prefix“, vermutlich
  Captures der Leerbild-Neuaufnahme oder der Vorab-Sitzung ohne Spielbindung); die Auswertung oben ist ein
  einmaliges Lesen der Berichte und Journale, kein Ersatz für das Werkzeug.
- Wrapper-Exitcode 58 beim Beenden durch Ctrl+Break ist der PowerShell-Debugmodus, kein Serverfehler.
