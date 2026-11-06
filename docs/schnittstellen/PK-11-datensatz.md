# PK-11 Aufnahmewerkzeug Ground-Truth-Datensatz (Version 1)

Auftrag: `docs/quellen/Auftrag_2026-11-06_Datensatz.md`. Teilpakete: **a** Python-Kern, Server, CLI, Kalibrieraufnahme; **b** Browseroberfläche (`web/`); **c** Pläne. Kein neues Python-Paket: nur Standardbibliothek, numpy, OpenCV. HTTP mit `http.server` (`ThreadingHTTPServer`), nur `127.0.0.1`. Fester Ort: `vision/src/localdarts_vision/dataset/`.

## Koordinaten und Felder
Board-mm wie `calibration/board.py`: Ursprung Bullmitte, `x` rechts, `y` oben (Blick aufs Board), 20 oben, `SEGMENT_ORDER` im Uhrzeigersinn. Radien aus `BoardGeometry`: 6,35 / 15,9 / 99,4 / 107,4 / 162 / 170 mm. Feldnamen wie `segment_at`: `S1..S20`, `D1..D20`, `T1..T20`, `S25`, `D25`, `MISS`. Inneres und äußeres Single haben denselben Feldnamen, Pläne unterscheiden sie über `ring_zone` (`single_innen`, `single_aussen`).

## Plan (JSON, versioniert unter `vision/datasets/plans/`)
```json
{"schema": "localdarts.dataset-plan/1", "plan_id": "probe-v1", "title": "...",
 "scenes": [{"scene_id": "P01", "family": "F01", "split": "probe",
   "tags": ["cluster", "gleiches_segment"],
   "steps": [
     {"step_id": "P01-1", "action": "place", "dart": 1,
      "target": {"x_mm": 0.0, "y_mm": 166.0, "field": "D20", "ring_zone": "double",
                 "boundary": null},
      "occlusion_expected": false, "instruction": "Dart 1 von 2: ..."},
     {"step_id": "P01-3", "action": "remove", "darts": [1, 2], "instruction": "..."}
   ]}]}
```
- `split`: `probe`, `dev`, `holdout`; eine Familie gehört nur zu einem Split.
- Szene optional `dart_set`: ganze Zahl 1 (Standard) oder 2 (kürzer), sonst `PlanError`.
  API `scene.dart_set`, `state.json.dart_set`, `dataset.json.dart_sets` = `{"1":"Standard","2":"kürzer"}`.
- `dart`: 1, 2, 3, stabile Identität innerhalb der Szene. Nach einem `place` steckt er bis zu einem `remove`.
- `boundary`: `null` oder `{"kind": "ring"|"sector", "name": "double_innen"|"S20/S5"|..., "distance_mm": 2.0, "side": "S20"}`; `side` ist das Feld, in dem die Spitze liegen soll.
- Gültig nur, wenn: `segment_at(x,y) == field`; Szene startet leer und endet leer; höchstens drei Darts gleichzeitig; keine doppelte Dart-Nummer; `step_id` eindeutig; `boundary.distance_mm` weicht höchstens 0,5 mm vom berechneten Abstand zur genannten Grenze ab; `MISS` liegt innerhalb r ≤ 225 mm (Surround). `load_plan(path) -> Plan` lehnt alles andere mit `PlanError` ab.

## Zustandsautomat `CaptureSession`
Rein logisch, ohne Threads und Uhrzeitquelle, alles injizierbar. Eingabe je Tick: `update(frames, now)` mit `frames: {camera_id: (bgr, t)}` nur frischer Bilder bzw. fehlender Kamera; Kamerazustand aus `CameraRig.snapshot()` als Argument `health`.

Zustände (`phase`):
`STARTEN`, `REFERENZ_STABILISIERT` (wartet auf Ruhe aller Kameras), `BEREIT` (Referenz liegt, Nutzer platziert), `AENDERUNG_ERKANNT` (Bewegung läuft), `RUHE_ABWARTEN`, `AUFNAHME` (Burst läuft), `BESTAETIGUNG` (Nutzer entscheidet), `BOARD_ABWEICHUNG` (Board passt nicht zur letzten Aufnahme), `SZENE_ENDE`, `PLAN_ENDE`, `KAMERA_FEHLER`.

Ablauf je Schritt:
1. Referenz: Alle drei Kameras frisch, Identität gültig, Bewegung `≤ still_fraction` über `settle_s`. Dann Burst `before` speichern, außer die letzte Nachher-Aufnahme desselben Boardzustands ist höchstens `reuse_before_s` alt und aktuell unverändert: Dann verweist `before` per `state_id` darauf (`prev_state_id` bleibt gesetzt) und es wird kein Burst geschrieben. Erreicht der Unterschied zur letzten Aufnahme `min_change_px` (im Betrieb wie nach Wiederaufnahme): kein `before`, Phase `BOARD_ABWEICHUNG` mit `deviation` in `/api/state`. Verschwindet die Abweichung, geht es automatisch weiter. Ausweg: `accept_reference` (neuer `before`-Burst mit den Flags `zustand_verschoben` und `zustand_verschoben_bestaetigt`, Feld `abweichung`, genannte statt geplanter Belegung; genannt werden nur Darts, die laut Protokoll stecken) oder `skip_step`. Beim Akzeptieren wird das reduzierte Bild je Kamera festgehalten (`abweichung.basis`: sha256, Form, `changed_px` des Bursts); weicht der Burst davon um mindestens `min_change_px` ab, entsteht kein `before` (Ereignis `referenz_verworfen`, zurück nach `BOARD_ABWEICHUNG`). `skip_step` verwirft immer die Referenz; die nächste wird gegen die letzte Aufnahme erfasst.
   Leer-Basis: Die Sitzung hält datensatzweit die letzte nachweislich leere Aufnahme (erstes `empty`, jedes spätere `empty`, bestätigte `removed` mit `leer_technisch_bestaetigt`; nach Wiederaufnahme daraus wiederhergestellt). Jedes weitere `empty` wird dagegen verglichen und trägt das Ergebnis in `leer_basis` (`state_id`, `min_change_px`, `changed_px`). Ab `min_change_px` kein `empty`, `BOARD_ABWEICHUNG` mit „Board ist nicht leer“. `accept_reference` mit Darts meldet sie nur (Ereignis `darts_gemeldet`), die Szene bleibt gesperrt, bis sie entfernt sind; mit leerer Liste bestätigt der Nutzer ein leeres Board (z. B. Lichtänderung), `empty` erhält die Flags `zustand_verschoben` und `zustand_verschoben_bestaetigt`.
2. Änderung: Mindestens eine Kamera mit Bewegung `> motion_fraction` oder Differenz zur Referenz `≥ min_change_px`.
3. Ruhe: Alle drei Kameras frisch und Bewegung `≤ still_fraction` über `settle_s`.
4. Prüfung vor Aufnahme: Differenz je Kamera gegen Referenz. Keine Kamera `≥ min_change_px`: zurück nach `BEREIT`, Protokoll `aenderung_verworfen`, keine Aufnahme. Weniger als drei Kameras: Aufnahme mit Flag `aenderung_nicht_in_allen_kameras`. Anteil geänderter Pixel `> max_change_fraction` in einer Kamera: Flag `grossflaechige_aenderung`.
5. Burst `after`: `burst` aufeinanderfolgende, **paarweise verschiedene und zeitlich neuere** Originalbilder je Kamera. Gleiche Bytes oder `t` nicht neuer als das letzte Bild: nicht zählen. Burst nach `burst_timeout_s` unvollständig: Aufnahme ungültig, nichts wird veröffentlicht, Zustand `KAMERA_FEHLER` oder zurück zu `RUHE_ABWARTEN`. Für alle Burstarten gilt: Erreichen zwei Bilder einer Kamera paarweise `min_change_px`, wird der Burst verworfen (Ereignis `burst_inkonsistent`), danach `RUHE_ABWARTEN`, bei `empty`/`before` `REFERENZ_STABILISIERT`. Das gilt auch für `manual_capture`. Bis zum nächsten veröffentlichten Burst zeigt `/api/state` den Zähler je Schritt in `notice` („Bild nicht ruhig, Aufnahme wiederholt, n-mal“) und `burst_inkonsistent` in `capture.flags`.
6. `BESTAETIGUNG`: Weiter erst nach `confirm`. Eine Kamera, die fehlt, blockiert: Es entsteht nie ein gültiger Zustand mit weniger als drei Kameras.
7. Jedes `remove` speichert `leer_vergleich` (`state_id`, `min_change_px`, `changed_px` aller drei Kameras) gegen die Leer-Basis. Alle Werte `< min_change_px` setzen `leer_technisch_bestaetigt: true`; erwartet die Entnahme noch Darts, zusätzlich Flag `leer_statt_teilentnahme`. Eine erwartete vollständige Entnahme mit Reständerung erhält `leer_nicht_bestaetigt`. Nutzer bestätigt immer ausdrücklich. Die Anzeige übernimmt die konkrete Plananweisung und hebt die zu entfernenden Darts hervor.

Bewegung und Differenz: Graubild, Kantenlänge halbiert zweimal (Faktor 4), Gaußfilter 5×5, Betrag der Differenz `> pixel_threshold` zählt, Anteil bzw. Anzahl im reduzierten Bild. Maske optional aus Kalibrierung (Boardumkreis r ≤ 225 mm); ohne Kalibrierung ganzes Bild. Standardwerte in `CaptureConfig`: `settle_s=1.5`, `pixel_threshold=12`, `still_fraction=0.0015`, `motion_fraction=0.003`, `min_change_px=25`, `max_change_fraction=0.15`, `burst=3`, `burst_timeout_s=3.0`, `reuse_before_s=120`. Die Werte sind vorläufig und werden am Abend gemessen.

Kein Fortschritt allein durch Zeit: Die einzige Zeitfunktion ist die Dauer der Ruhe. `manual_capture()` ist der Rückfall: Verlangt alle drei Kameras frisch, nimmt Burst auf, setzt `ausloeser: "manuell"` und ggf. Flag `nicht_stabil` oder `keine_aenderung_gemessen`. `retake()` verwirft die letzte unbestätigte Aufnahme (Ordner bleibt unter `verworfen/`, Protokollereignis `verworfen`) und kehrt zu `BEREIT` zurück.

`KAMERA_FEHLER`: Jede fehlende, eingefrorene, nicht frische oder identitätslose Kamera. Sichtbar in `/api/state` mit Grund. Laufende Ruhephase und Burst werden abgebrochen; Rückkehr erst nach `settle_s` Ruhe.

## Bestätigung (`confirm`)
```json
{"step_id": "P01-1", "outcome": "bestaetigt"|"korrigiert"|"unbestimmt"|"nicht_platziert",
 "field": "D20", "position": {"x_mm": 1.0, "y_mm": 166.0,
   "method": "keine"|"sicht_soll"|"klick_grafik"|"vermessen", "uncertainty_mm": 3.0},
 "occlusion": "keine"|"teilweise"|"stark", "note": ""}
```
- `field` wird ausdrücklich vom Nutzer gesetzt; der Server übernimmt nie selbst die Sollwerte. Fehlt `field` bei `bestaetigt`/`korrigiert`: HTTP 422.
- Bei jedem `place` ist `occlusion` Pflicht (auch bei `unbestimmt`/`nicht_platziert`), sonst HTTP 422. Das Formular startet ohne Auswahl; gespeicherte Bestätigungen tragen `occlusion_explicit: true`.
- `method="keine"` hat `x_mm=y_mm=uncertainty_mm=null`. Alle anderen Methoden verlangen `uncertainty_mm > 0`, `klick_grafik` und `sicht_soll` mindestens 2 mm.
- `segment_at(position) != field`: gespeichert mit Flag `feld_position_widerspruch`, erst nach zweitem Absenden mit `"accept_conflict": true`.
- Datei speichert `planned` und `confirmed` getrennt, dazu `annotator`, `confirmed_at`.
- Bei `remove` optional `darts_on_board`: eindeutige Liste als Teilmenge der vor der
  Entnahme protokollierten Darts. Ohne Liste gilt die Planerwartung; abweichende Angabe
  wird mit `belegung_korrigiert` und `confirmed.darts_on_board` gespeichert und gilt für
  Folgeschritte und Wiederaufnahme. Bei `leer_statt_teilentnahme` ist die Liste Pflicht
  (sonst HTTP 422). Kontrollkästchen „Steckt noch“ bestätigen die tatsächliche Belegung.
- Bei Grenzfällen in `BESTAETIGUNG`: „Spitze prüfen; im Zweifel Unbestimmt wählen.“

## Ablage
Datenstamm: `LOCALDARTS_DATA_DIR`, Standard `%USERPROFILE%\LocalDartsData`, nie im Git-Repository (Prüfung wie `record`). Ziel: `<Datenstamm>/datasets/<dataset_id>/`.
```text
dataset.json            Schema localdarts.dataset/1, Art hand_platziert, Warntext, plan_id, plan_sha256, Git-Commit, config, Kameras, Licht, Kalibrierung
plan.json               Kopie des Plans
calibration/<Kamera>/   Kopie board.json, baseline.json, fit-report.json, overlay.png
events.jsonl            append-only, je Zeile Ereignis, seq, Zeit, sha256 der Vorzeile
korrekturen.jsonl       optionale separate Hashkette für Belegung, Dart-Set und Verdeckung
states/<NNNN>_<step_id>/  state.json, <Kamera>_<i>.png (i=0..burst-1)
verworfen/...           verworfene Aufnahmen
holdout-Szenen liegen in states_holdout/ statt states/
```
`state.json`: `state_id`, `scene_id`, `step_id`, `kind` (`empty`, `before`, `after`, `removed`), `prev_state_id`, `darts_on_board` (Liste Dart-Nummern), `ausloeser`, `flags`, `change` (je Kamera `changed_px`, `changed_fraction`), `cameras` (je Kamera `device`, `frames`: `file`, `sha256`, `t`, `mean`, `saturated_fraction`, `sharpness`), `captured_at`, `planned`, `confirmed` (nach `confirm`).

Veröffentlichung atomar: Burst in Tempordner, alle PNG geschrieben und zurückgelesen, Umbenennen, dann Ereignis `state_published`. `confirm` schreibt zuerst Ereignis `bestaetigung_vorgemerkt` mit dem neuen Hash, dann `state.json` per Temp+`os.replace`, dann Ereignis `confirmed`.

`dataset.json` enthält je Kamera: Identitätsnachweis (`method`: `bildinhalt` oder `manuell_zugewiesen`, Inlier), FourCC, Größe, FPS gemessen, Backend, Geräteindex; `light` (Nutzerangabe, z. B. `lichtring_an`); `calibration` je Kamera (Pfad, `sha256` von board.json, Modell, CV-RMS). Fehlt die Kalibrierung, Start nur mit `--no-calibration` und Flag.

Wiederaufnahme: `dataset run --resume <id>` liest `events.jsonl`, setzt nach dem letzten bestätigten Schritt fort, prüft Kette, Plan-Hash und gleiche Kalibrierung. Unbestätigte Aufnahme wird wieder zur Bestätigung vorgelegt. Abweichender Hash: Abbruch; einzige Ausnahme ist ein noch unbestätigter Zustand, dessen Hash zu `bestaetigung_vorgemerkt` passt (Absturz zwischen `os.replace` und Ereignis, `confirmed` mit `nachgetragen: true`). Fehlt das Ereignis `verworfen` und liegt der unveränderte Ordner unter `verworfen/`, wird es nachgetragen. `simulate --resume` auf realen Daten und umgekehrt bricht ab.

Holdout: `open_dataset(path).states(split="dev")`; `split="holdout"` nur mit `allow_holdout=True`, jede Öffnung wird nach `holdout_access.log` geschrieben.

## HTTP (`server.py`)
Nur `127.0.0.1`; Standardport 8765, Host-Header muss `127.0.0.1:<port>` oder `localhost:<port>` sein. POST nur `application/json` und `Origin` leer oder gleich. Statisch aus `dataset/web/`.

| Methode | Pfad | Inhalt |
|---|---|---|
| GET | `/api/state` | Zustand, Polling 250 ms |
| GET | `/api/plan` | Plan (nur laufende Sitzung) |
| GET | `/api/preview/<kamera>.jpg?v=<state_id|live>` | Vorschau, JPEG, max. 640 px; gespeichert nur der aktuell zu prüfende Zustand |
| POST | `/api/confirm` | Bestätigung |
| POST | `/api/manual_capture` | `{}` |
| POST | `/api/retake` | `{}` |
| POST | `/api/accept_reference` | `{"reason": "...", "darts_on_board": [1]}`, nur in `BOARD_ABWEICHUNG` |
| POST | `/api/skip_step` | `{"reason": "..."}`, Schritt und Abhängige als `uebersprungen` markiert |

`/api/state`:
```json
{"schema": 1, "dataset_id": "...", "plan_id": "...", "split": "probe",
 "phase": "BEREIT", "phase_text": "Bitte Dart 1 stecken",
 "scene": {"scene_id": "P01", "index": 1, "count": 9, "tags": []},
 "step": {"step_id": "P01-1", "action": "place", "dart": 1, "target": {...}, "instruction": "...",
          "index": 1, "count": 21},
 "darts": [{"dart": 1, "planned": {...}, "confirmed": null, "status": "naechster"|"gesteckt"|"bestaetigt"|"offen"}],
 "cameras": {"S15": {"status": "FRISCH", "fps": 29.8, "identity": true, "motion": 0.0001,
                     "changed_px": 0, "reason": null}},
 "capture": {"state_id": null, "flags": [], "ausloeser": null, "change": {}},
 "progress": {"placed": 0, "planned": 21},
 "error": null}
```

## CLI (`python -m localdarts_vision.dataset`)
- `check --references <Ordner> [--assign 0=S16,1=S20,2=S15] [--seconds 5] [--out <Ordner>]`: öffnet Kameras, Identität per `cameras.identify`, misst FPS, einzigartige Bilder, FourCC, Größe, Helligkeit, Sättigung, Schärfe; schreibt Bericht und je Kamera ein Vorschaubild. `--assign` nur, wenn Bildinhalt unsicher; Vermerk `manuell_zugewiesen`. Exit 0 nur, wenn alle drei die Soll-Werte haben: 1280×720, MJPG, mindestens 20 FPS, keine Wiederholbilder.
- `calibrate --references <Ordner> --start <Ordner mit S15|S16|S20/board.json> --out <neuer Ordner> --confirm-board-empty [--images 8] [--interval 1.0]`: nimmt Leerbilder je Kamera in `<out>/_leerbilder/<Kamera>/` auf, ruft `calibrate_fit(..., confirm_board_empty=True)` je Kamera, Ziel `<out>/<Kamera>/`. Ohne `--confirm-board-empty` Abbruch vor Kamerazugriff. Abgelehnte Kamera: Bericht, Exit 1. Schreibt `<out>/kalibrierung.json` mit CV-RMS, Ergebnisstatus, Lichtangabe `--light`. Überschreibt nie eine vorhandene Kalibrierung.
- `run --plan <datei> --dataset-id <id> --references <Ordner> --calibration <Ordner> --light lichtring_an [--scene <id>] [--port 8765] [--no-calibration]`, `run --resume <id> ...`
- `verify <Ordner> [--json]`: Hash aller Bilder, Kette `events.jsonl`, `prev_state_id`, Vollständigkeit je Schritt, drei Kameras, Burstgröße, Bildgröße, vorher ≠ nachher, Dartzahlen stimmig, jede Szene endet leer und bestätigt, Flags, unbestätigte Schritte. Exit 0 nur ohne Fehler; Warnungen getrennt.
- `report <Ordner> [--include-holdout]`: Tabelle je Schritt (Soll, Bestätigt, Flags, `changed_px` je Kamera) und Kontaktbogen `report.html` lokal. Ohne Freigabe erscheinen auch in Warnungen keine Holdout-Korrekturdetails.
- `correct <Ordner> (--state <state_id> | --scene <scene_id>) [--darts-on-board "2"] [--dart-set 1|2] [--occlusion keine|teilweise|stark] --reason "..." --by nutzer`:
  hängt nur an `korrekturen.jsonl` an, verändert niemals Zustände, Bilder oder Ereignisse.
  Mindestens eine Art ist Pflicht; Szenen erlauben nur `dart_set`. Leere Belegung bedeutet leeres Board.
  Records enthalten genau `state_id` oder `scene_id`, die angegebenen Korrekturfelder, `reason`, `by` und die bisherigen Kettenfelder. Alte Belegungsrecords bleiben gültig; ihre Bytes werden nicht verändert.
  `open_dataset(...).states()` ergänzt `effective_darts_on_board`, `effective_dart_set`, `effective_occlusion`, `korrigiert` und ggf. `korrektur`. Je Art gilt die letzte Korrektur.
  Set-Priorität: Szenenkorrektur vor Zustandskorrektur vor `state.dart_set` vor Plan-Szene vor 1.
  Verdeckung: Korrektur vor Nutzerangabe mit `occlusion_explicit is True` vor Plan; Ausgabe `{"value": "keine|teilweise|stark|erwartet|unbekannt", "source": "korrektur|nutzer|plan"}`. Ohne explizite Angabe gilt bei `planned.occlusion_expected == true` der Wert `erwartet`, sonst `unbekannt`.
  `verify` prüft Kette und bekannte Zustands-/Szenen-IDs und meldet Korrekturen als Warnung (Exit 0).
- `coverage <Ordner> [<Ordner>...] [--json]`: rein lesend, nur `dev`/`probe`; bewertet sind Zustände mit `kind="after"`, `planned.action="place"`, `confirmed.outcome` in `bestaetigt`/`korrigiert` und gesetztem `confirmed.field`.
  JSON: `{"datasets": {"<dataset_id>": {"n": 0, "sets": {"1": 0, "2": 0}, "sektoren": {"1": 0, "...": 0, "20": 0, "bull": 0, "miss": 0}, "ringe": {"single": 0, "double": 0, "triple": 0, "bull": 0, "miss": 0}, "tags": {}}}, "gesamt": {"...": "gleiche Zählfelder"}, "nur_holdout_sektoren": []}`.
  Alle Set-/Sektor-/Ringschlüssel sind auch bei Null enthalten. Effektive Sets zählen, Sektor/Ring folgen dem bestätigten Feld (`S25`/`D25` beide Bull); Szenentags zählen je Platzierung einmal pro Tag. Gleiche Datensatz-IDs werden zusammengezählt.
  `nur_holdout_sektoren` ist die sortierte Differenz der numerischen Plansektoren aus Holdout gegenüber allen Dev-/Probe-Plänen der übergebenen Ordner (auch noch nicht aufgenommenen Szenen). Keine Holdout-Zustände oder Bilder werden gelesen, kein `holdout_access.log` geschrieben.
- `simulate --plan <datei> ...`: wie `run`, aber synthetische Kameras (ohne Hardware, gerenderte Szene mit Dart-Linien), Änderungen per `/api/sim/place`; nur mit `--simulate`-Flag aktiv. Dient Oberflächen- und Ablauftests.

## Tests
`SIMULIERT`: Automat mit Bildfolgen, inkl. eingefrorenes Bild, Kameraausfall in Ruhe und Burst, Hand fährt vorbei, nur eine Kamera ändert sich, Teilentnahme, Absturz und Wiederaufnahme, verfälschtes Bild in `verify`, Holdout-Sperre, Fehlbestätigung. Kameras nur als Fake, kein Hardwarezugriff in Tests.
