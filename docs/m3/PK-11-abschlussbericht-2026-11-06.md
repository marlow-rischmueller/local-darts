# Abschlussbericht Kalibrierung und Datensatz (06.11.2026)

Status AKTUELLE_HARDWARE, Dell, Lichtring an. Auftrag: `docs/quellen/Auftrag_2026-11-06_Datensatz.md`. Daten nur lokal, nicht in Git.

## Ergebnis
| Punkt | Stand |
|---|---|
| Kameras | S16 Gerät 0, S20 Gerät 1, S15 Gerät 2; 29,7 FPS, MJPG, 1280×720, 0 Wiederholbilder, Identität per Bildinhalt |
| Ruhemessung leeres Board | 150 s, bei `pixel_threshold=12` keine Änderung in allen Kameras, Tick 5,8 ms (`.local/pk11/noise-1.json`) |
| Kalibrierung `.local/kalibrierung/2026-11-06_abend/` | ANGENOMMEN, CV-RMS S15 0,69, S16 0,70, S20 0,78 mm; vom Nutzer vorläufig abgenommen (E-19). Keine produktive Installation |
| Probe `probe-2026-11-06` | 25 Platzierungen, 8 Szenen, 43 Zustände, 338 MB, 13:48 min, `verify` OK |
| Teil 1 `haupt-teil1-2026-11-06` | 60 Platzierungen, 23 Szenen, 109 Zustände, 838 MB, 29:07 min, `verify` OK |
| Summe | 85 Platzierungen, alle `dev`/`probe`, 3 Bilder je Kamera und Zustand, PNG. Ablage `%USERPROFILE%\LocalDartsData\datasets\` |
| Offen | Teil 2 (27), Holdout (38, an anderem Tag) |

Hand platziert, Set 1 und Set 2. **Ersetzt keine Prüfung mit echten Würfen.** Keine Trefferquote aus diesen Zahlen ableitbar: Die Erkennung wurde auf den neuen Daten noch nicht ausgeführt.

## Aufnahmeverhalten
Alle Bestätigungen vom Nutzer. 85 von 85 Platzierungen automatisch ausgelöst, kein manueller Auslöser, kein Kameraausfall im Protokoll, keine Burst-Verwerfung.

| Größe | Probe | Teil 1 |
|---|---:|---:|
| `aenderung_verworfen` (Fehlauslösung abgefangen) | 0 | 5 |
| Neu aufgenommen | 1 | 2 |
| `aenderung_nicht_in_allen_kameras` | 3 | 25 |
| `board_abweichung` | 1 | 1 |
| Feld abweichend vom Soll | 0 | 0 |
| `changed_px` je Kamera, Median | 106 | 127 |

Einzelne Darts ändern eine ferne Kamera kaum (Teil 1 bis 0 px, 24 Messwerte unter 25). Das ist Bildinhalt, kein Fehler, spricht aber für Verfahren, die Kameras einzeln gewichten.

## Wichtigster Befund: Bewegung des Aufbaus beim Stecken
In allen drei Kameras verschiebt sich das Bild während des Steckens um 0,5 bis 1 px in Bild-y gegenüber der Kalibrierung, nach der Pause zwischen Probe und Teil 1 ging das fast zurück:

| Zeitpunkt gegen `board_reference.png` | S15 | S16 | S20 |
|---|---:|---:|---:|
| Ende Probe | +0,83 | +1,00 | +0,59 |
| Start Teil 1, nach 29 min Pause | +0,38 | +0,30 | +0,04 |
| Zustand 0010, nach erster Szene | +0,60 | +0,92 | +0,53 |
| Ende Teil 1 | +0,74 | +0,95 | +0,66 |

Das erklärt die `board_abweichung` in Teil 1 (Szene H01A/HB1): Das Board war laut Nutzer leer, trotzdem lagen rund 1000 px Differenz vor. Das Differenzbild zeigt Kanten über das ganze Board, keinen Dart. Die `empty`-Aufnahme ist korrekt mit `zustand_verschoben_bestaetigt` gekennzeichnet; alle folgenden Leerbilder sind gegen sie unverändert (0 px).

Hypothese, ungeprüft: Das Drücken beim Stecken bewegt Board oder Halterung; Rückkehr in Ruhe. Die Verschiebung liegt in der Größenordnung des Kalibrierfehlers (bei 0,4 bis 1,1 mm/px). Für die Auswertung deshalb je Szene die `empty`-Aufnahme zur Lagekorrektur nutzen (`SessionCalibration`); pauschal gegen die Kalibrierung zu vergleichen wäre verfälscht. Ob das auch bei Würfen passiert, ist offen.

## Grenzen der Wahrheit
- Alle 85 Felder per „wie geplant“ bestätigt, Position `sicht_soll`, ±3 mm Augenmaß. Das ist Feldwahrheit, keine Millimeterwahrheit. Korrigiert wurde nichts, auch nicht bei 2 mm Grenznähe. Grenzfälle mit Vorsicht bewerten und später gegen die Bilder prüfen.
- `occlusion` steht überall auf `keine`, also dem Vorgabewert, obwohl Verdeckungen geplant waren. Das Feld ist unzuverlässig; maßgeblich sind die Tags und `occlusion_expected` der Pläne.
- Korrekturen: Probe 0042 und 0043 (Belegung, `korrekturen.jsonl`), Teil 1 H17A und HB2 tatsächlich Set 1 statt 2 (`anmerkungen.jsonl`; `state.json` nennt 2).
- Sektoren 6, 8, 9, 11, 13, 14 kommen im Hauptplan nur im Holdout vor, in der Probe nur teilweise. Das ist vor der Auswertung zu bewerten (PK-11f).
- Die innere Doppellinie liegt lokal bis 1,2 mm im Farbfeld (E-19, PK-12).

## Geprüft
PK-10b Codex Runde 3 FREIGABE; PK-11a Runde 4 FREIGABE; PK-11d Runde 1 FREIGABE (`docs/reviews/`). Offen ohne Einfluss auf heutige Daten: Holdout-Korrekturen erscheinen im `report` ohne Sperre (PK-11d MITTEL). Sichtprüfung `overlay.png`: Manager und Nutzer. Teststand siehe `docs/STATUS.md`.
