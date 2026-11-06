# PK-14 Auswertung der Erkennung gegen den Datensatz (Version 1)

Auftrag vom 06.11.2026 (Abend), §1, §3, §4, §5. Datensatzformat: `PK-11-datensatz.md`. Kein neues Python-Paket: Standardbibliothek, numpy, OpenCV. Ort: `vision/src/localdarts_vision/evaluation/`. Holdout ist für diesen Code **nicht erreichbar**.

## Module
| Datei | Inhalt |
|---|---|
| `locator.py` | Gemeinsame Schnittstelle der Lokalisierungsverfahren, Verfahren `pk05` |
| `truth.py` | Platzierungen und Wahrheit aus einem Datensatz |
| `lage.py` | Lagekorrektur je Szene oder Zustand |
| `score.py` | Einstufung und Aggregate, rein funktional |
| `automat.py` | Replay ganzer Szenen durch `DetectionMachine` |
| `__main__.py` | `python -m localdarts_vision.evaluation run ...` |

## Schnittstelle der Verfahren
```python
class Verdict(str, Enum): SICHER = "SICHER"; UNSICHER = "UNSICHER"; KEIN_TREFFER = "KEIN_TREFFER"

@dataclass(frozen=True)
class LocatorInput:
    before: Mapping[str, np.ndarray]      # Kamera -> BGR-Bild
    after: Mapping[str, np.ndarray]
    calibrations: Mapping[str, Any]       # CameraCalibration oder SessionCalibration
    known_tips_mm: tuple[tuple[float, float], ...] = ()   # bereits steckende Darts laut Vorlauf, nie Wahrheit

@dataclass(frozen=True)
class LocatorResult:
    verdict: Verdict
    x_mm: float | None
    y_mm: float | None
    field: str | None
    reason: str
    wire_distance_mm: float | None
    spread_mm: float | None
    used_cameras: tuple[str, ...]
    cameras: Mapping[str, Mapping[str, Any]]   # je Kamera mindestens found, reason, area_px, tip_mm, axis_mm

class Locator(Protocol):
    name: str
    def locate(self, data: LocatorInput) -> LocatorResult: ...
```
`Pk05Locator(config: DetectionConfig = DetectionConfig())`, `name = "pk05"`: ruft `observe_camera` je Kamera und `fuse`. `known_tips_mm` wird ignoriert. `REGISTRY: dict[str, Callable[[], Locator]]` nennt die Verfahren, die CLI wählt per Name. Ein Verfahren bekommt nie Plan, Soll oder Bestätigung.

## Wahrheit (`truth.py`)
`load_placements(path, split) -> list[Placement]`. `split` nur `"dev"` oder `"probe"`; `"holdout"` oder alles andere: `ValueError`, bevor der Datensatz geöffnet wird. `allow_holdout` wird nirgends gesetzt. Quelle ist `open_dataset(path).states(split=split)`.

Eine Platzierung ist ein Zustand `kind == "after"` mit `planned.action == "place"`. `confirmed.outcome` `bestaetigt` oder `korrigiert` mit `field`: gültig; sonst nicht bewertet, Zähler `ausgeschlossen` mit Grund.

`Placement` (frozen dataclass): `dataset_id`, `state_id`, `scene_id`, `step_id`, `dart`, `before_state_id` (`prev_state_id`), `empty_state_id` (der letzte `empty`-Zustand derselben Szene oder Datensatz-Reihenfolge davor), `field`, `x_mm`, `y_mm`, `uncertainty_mm`, `position_method`, `ring` (`single`, `double`, `triple`, `bull`, `miss`; `S25` und `D25` sind `bull`), `darts_on_board` (Länge von `effective_darts_on_board`), `tags` (Szenen-Tags), `dart_set` (`effective_dart_set`, sonst `state.dart_set`, sonst Plan, sonst 1), `occlusion` (`effective_occlusion`, sonst `{"value": "erwartet" wenn occlusion_expected sonst "unbekannt", "source": "plan"}`), `flags`, `wire_distance_mm`, `truth_class`.

`wire_distance_mm` aus `calibration.wire_distance_mm` an der bestätigten Position. `truth_class`: `grenznah`, wenn dieser Abstand **≤ uncertainty_mm** (±3 mm Augenmaß) ist, sonst `feld_sicher`. Grenznahe Felder sind bestätigte Labels, nicht als Millimeterwahrheit geprüft. Bilder werden lazy gelesen; `read_frames(placement_state_dir, camera) -> list[np.ndarray]` prüft sha256 gegen `state.json`.

## Lagekorrektur (`lage.py`)
Modi, CLI `--lage`:
- `keine`: Kalibrierung aus der Datensatzkopie `calibration/<Kamera>/board.json`.
- `szene`: Je Szene `compensate(base, reference, Bild 0 des empty-Zustands)`, im Speicher zwischengespeichert.
- `zustand`: Je Zustand `compensate(base, reference, Bild 0 des after-Zustands)`. Misst die Bewegung innerhalb einer Szene.

`reference` ist `<--calibration>/<Kamera>/board_reference.png`. **Vor dem Lauf:** `sha256(<--calibration>/<Kamera>/board.json)` muss `dataset.json.calibration[<Kamera>].sha256` entsprechen, sonst Abbruch. Eine andere Kalibrierung als die der Aufnahme wird nicht still angewendet.

`CalibrationError`: Die Platzierung wird mit der unkorrigierten Kalibrierung gerechnet, trägt `lage_fehler` und zählt getrennt. `drift_px` je Kamera und `lage_fehler` stehen in der Ergebniszeile, zusätzlich Spitzenversatz in mm gegenüber `keine` an der bestätigten Position (`lage_versatz_mm`).

## Einstufung (`score.py`)
`classify(placement, result) -> outcome`:
`KEIN_TREFFER` → `nicht_erkannt`; `field == placement.field` → `korrekt_sicher`/`korrekt_unsicher`; sonst `falsch_sicher`/`falsch_unsicher`.

`Fehlerart` nur bei falsch: `sektor` (Ring gleich, Zahl anders), `ring` (Zahl gleich, Ring anders; `single`/`double`/`triple`), `bull` (genau eine Seite Bull-Klasse oder S25/D25 vertauscht), `miss` (genau eine Seite MISS), `beides`.

`aggregate(rows, by=None) -> dict`: Anzahl `n`; Zähler je `outcome`; `feld_korrekt_anteil`, `sicher_anteil`, `unsicher_anteil`, `nicht_erkannt_anteil`, `falsch_sicher_anteil_von_sicher`; 95-%-Wilson-Intervall für Anteile. Grundgesamtheit immer ausgeben; bei `n == 0` `None`, nie 0.
Gruppen: gesamt, `ring`, `darts_on_board`, `truth_class`, `dart_set`, `dataset_id`, `occlusion.value`, je Tag (`cluster`, `verdeckung`, `ringgrenze`, `sektorgrenze`, `gleiches_segment`, `zwei_nah_einer_weit`, `drei`, `bull`, `miss`), `reason`, Grund je Kamera. `falsch_sicher` wird immer zusätzlich nach `truth_class` getrennt ausgewiesen.

`soll_abstand_mm`: Abstand Ergebnis zu bestätigter Position; Median und P90 nur für `feld_sicher`, Vermerk ±3 mm im Bericht. Das ist keine Positionswahrheit.

## Automat (`automat.py`)
Je Szene neue `DetectionMachine(calibrations, MachineConfig())`. `set_empty_reference` mit Bild 0 von `empty`. Zustände der Szene in Aufnahmereihenfolge; jeder wird als Bewegung plus Ruhe eingespielt: Die drei Bilder des Bursts im 0,1-s-Raster, dann Wiederholung des letzten Bilds, bis `settle_s` sicher überschritten ist (synthetische Zeit, kein `sleep`). Ereignisse (`DartDetected`, `BoardChanged`) werden je Szene gesammelt. Zuordnung zur Wahrheit: in Reihenfolge je Zustand, höchstens ein `DartDetected` je Platzierung. Mehr Ereignisse: `zusatz_ereignis`. Ausgabe wie `classify`, zusätzlich Entnahme: Wird nach einem `removed`-Zustand, dessen Effektiv-Belegung leer ist, das Board als leer gemeldet.

Bei einem Teil-`removed` und bei `before`-Zuständen gibt es keine Platzierung; sie laufen nur durch. Fehlende Wurfdynamik: Das Ergebnis ist kein Wurfnachweis.

## CLI
```text
python -m localdarts_vision.evaluation run --dataset <Ordner> [--dataset <Ordner>] --split-of <dataset_id>=<dev|probe> ...
    --calibration <Ordner> --locator pk05 --lage keine|szene|zustand --modus einzeln|automat --frame 0 --out <neuer Ordner>
```
`--split-of` entfällt, wenn der Split aus dem Plan eindeutig ist; `holdout` im Plan wird übersprungen und nicht gelesen. `--out` muss neu sein. Standard für Rohausgaben: `.local/pk14/<lauf>/`.

Ausgabe:
- `results.jsonl`: je Platzierung eine Zeile mit allen `Placement`-Feldern, Ergebnis, `outcome`, Fehlerart, Kameradaten, `drift_px`, `lage_versatz_mm`, `lage_fehler`.
- `summary.json`, `summary.md`: Alle Aggregate, Metadaten: Git-Commit und `dirty`, Datensatz-IDs, `plan_sha256`, Kalibrier-Hashes, Verfahren, `DetectionConfig`, Modus, Lagemodus, Frame.
- `timing.json`: Getrennt, je Platzierung Laufzeit: Bilddekodierung, Lage, jede Kamera, Fusion, Summe. Median, P95, Maximum; Prozessor, Python, OpenCV-Threads. Einstufung ohne Laufzeit ist deterministisch: Zwei Läufe ergeben byteidentische `results.jsonl`.

## Tests
Nur synthetisch (`dataset/sim.py`, Fixtures), kein Zugriff auf `LocalDartsData`. Pflicht: Holdout-Abweisung; `classify` und alle Fehlerarten; Wilson; `n == 0`; `truth_class`-Grenze genau bei `uncertainty_mm`; Fehlerpfade der Lagekorrektur; Hash-Abbruch bei falscher Kalibrierung; Korrekturen fließen ein (`effective_darts_on_board`); unbestimmte Platzierung ausgeschlossen; Determinismus von `results.jsonl`; `Locator`-Austausch per Fake; Automat mit Fake-Maschine oder Sim-Szene.

## Festlegungen nach Testagent (06.11.2026)
- `score.wilson_interval(k, n) -> (low, high) | None`. `classify` gibt schlichte Zeichenketten zurück. Zeilenschlüssel in `results.jsonl`: `fehlerart`, `soll_abstand_mm`, `lage_fehler`, `drift_px` (Dict je Kamera), `lage_versatz_mm`.
- `aggregate`: flache Zähler je `outcome`, Anteile als float, Wilson-Intervalle unter `<anteil>_wilson`; `by="ring"` gibt `{gruppe: aggregat}`.
- `truth.read_frames(state_dir, camera)`; Hash-Abweichung: `ValueError`.
- `evaluation.__main__.main(argv) -> int`; ungleich 0 bedeutet Abbruch, auch bei unbekanntem Verfahren.
- Split eindeutig heißt: alle Nicht-Holdout-Szenen des Datensatzes haben denselben Split. Sonst `--split-of` Pflicht.
- Hash-Prüfung der Kalibrierung gilt in allen Lagemodi. Fehlt `board_reference.png` bei `szene` oder `zustand`: Abbruch vor dem ersten Verfahrensaufruf.
- `known_tips_mm`: Positionen der vorherigen Ergebnisse desselben Verfahrens in derselben Szene seit dem letzten `empty` (nicht `KEIN_TREFFER`); nie Wahrheit. Nach `removed` bleiben sie nur für laut Belegung noch steckende Darts; ohne bekannte Zuordnung leer.
- `position.method == "keine"`: `wire_distance_mm = None`, `truth_class = "ohne_position"`, `soll_abstand_mm = None`.
- Fehlerart: Ist genau eine Seite MISS, gilt immer `miss`, vor `bull`.
- Automat: `summary.json` enthält `entnahme = {"erwartet": n, "leer_gemeldet": m}`; `summary.md` vermerkt, dass kein Wurfnachweis vorliegt.

## Nachtrag nach Codex-Runde 1 (06.11.2026, ersetzt Abweichendes oben)
- Pfade: `state_dir` und Bildpfade müssen aufgelöst innerhalb `<Datensatz>/states/<state_id>/` liegen, sonst `ValueError` vor jedem Dateizugriff. Absolute oder ausbrechende Pfade werden nie geöffnet.
- `known_tips_mm`: Ergebnisse (nicht `KEIN_TREFFER`) früherer Platzierungen derselben Szene seit dem letzten `empty` oder `removed`. Jeder `removed` oder `empty` leert die Liste, auch bei Teilentnahme. Kein Filter nach Belegung, Dart-Nummer oder sonstiger Wahrheit. Die Schleife läuft dafür über alle Zustände der Szene in Aufnahmereihenfolge, auch unbewertete Platzierungen.
- Automat: Nach dem letzten Burstbild eines Zustands läuft das Replay mindestens `max(settle_s, empty_confirm_s)` + 0,5 s mit Wiederholung des letzten Bilds weiter, gemessen ab dem letzten Bild mit Bewegung; synthetische Zeit, kein `sleep`. Bei `removed` ohne Restdart darf die Leermeldung nicht an der Replaydauer scheitern.
- Automat: Szenen ohne bewertbare Platzierung laufen vollständig durch, `entnahme.erwartet` zählt jede erwartete vollständige Entnahme.
- Automat-Laufzeit: Getrennte Kamera- und Fusionszeiten gibt es ohne Eingriff in `detection/` nicht. `timing.json` weist im Automaten `kamera`, `fusion` als `null` mit Vermerk aus und je Zustand aller Arten `feed_s`, dazu `init_s` und die Summe je Szene.
- Fehlt `board_reference.png` bei `szene` oder `zustand`: immer Abbruch vor dem ersten Verfahrensaufruf, kein Lauf mit Fehlerzeilen.

## Nachtrag nach Codex-Runde 2 (06.11.2026)
- **Grenze:** Der Holdout-Schutz wirkt gegen versehentliche Nutzung. Ein gezielt manipulierter Datensatzordner, etwa eine Junction unter `states/`, ist nicht im Bedrohungsmodell (Manager-Entscheidung, Review-Befund BLOCKER Runde 2 heruntergestuft: `DatasetView.states()` gehört zu `dataset/`, der Datensatz ist vertrauenswürdig und per `verify` geprüft).
- Lage im Automaten: Die Kalibrierung einer Szene hängt nie von der Bewertbarkeit ab. Szenen ohne bewertbare Platzierung bekommen dieselbe Lagekorrektur wie alle anderen.
- `summe_s` je Szene enthält auch die Dekodierung der Leerreferenz.
