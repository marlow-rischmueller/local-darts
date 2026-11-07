# PK-05 Schnittstelle Erkennung (Version 1)

Paket `localdarts_vision.detection`. Nur numpy und OpenCV. Keine Thread-, Uhr- oder Kamera-Abhängigkeit: Alles läuft als reine Funktionen und ein Automat, der Bilder und Zeiten übergeben bekommt, damit Replay Live-Kameras ersetzt. Anforderungen: DET-BASE-001/002, GAME-007/008, Fälle EVT-05, 06, 07, 15.

## Teil a: Dart aus Vorher-/Nachher-Bildern

```python
@dataclass(frozen=True)
class DetectionConfig:
    diff_threshold: int = 25; min_area_px: int = 120; max_area_px: int = 60000
    agreement_mm: float = 6.0; ...        # alle Schwellen benannt, keine Magie im Code

@dataclass(frozen=True)
class CameraObservation:
    camera_id: str; found: bool; reason: str; area_px: int
    tip_px: tuple[float, float] | None
    axis_px: tuple[tuple[float, float], tuple[float, float]] | None   # zwei Punkte der Schaftachse
    tip_mm: tuple[float, float] | None
    axis_mm: tuple[tuple[float, float], tuple[float, float]] | None    # Achse in der Board-Ebene

observe_camera(before, after, calibration, config=DetectionConfig()) -> CameraObservation
```
- Differenz vor/nach, Vordergrund, größte zusammenhängende, längliche Struktur.
- Die Schaftachse wird robust gefittet (PCA oder Hough). Die Spitze ist das boardseitige Ende der Achse.
- Sehr große Differenzen (Hand, Beleuchtung) ergeben `found=False`, `reason="zu_gross"`.

```python
class DartQuality(Enum): SICHER, UNSICHER, KEIN_TREFFER

@dataclass(frozen=True)
class FusedDart:
    quality: DartQuality; x_mm: float | None; y_mm: float | None; segment: str | None
    used_cameras: tuple[str, ...]; spread_mm: float | None; wire_distance_mm: float | None
    observations: tuple[CameraObservation, ...]

fuse(observations, config=DetectionConfig()) -> FusedDart
```
- Die Achsen werden in der Board-Ebene geschnitten. Je Kamerapaar entsteht ein Schnittpunkt mit Fehler = Abstand zu den Einzelspitzen der beteiligten Kameras. Gewählt wird das Paar mit dem kleinsten Fehler (Grundlage: Autodarts-Auswertung im Altbericht, eigene Umsetzung).
- Fast parallele Achsen liefern keinen Schnittpunkt. Dann gilt die Mitte der zwei einigsten Einzelspitzen.
- `SICHER` nur, wenn mindestens zwei Kameras innerhalb `agreement_mm` übereinstimmen. Eine einzelne Kamera: `UNSICHER`. Keine: `KEIN_TREFFER`, `segment=None`. Es wird nie ein Treffer erfunden.
- Liegt die Position näher als `spread_mm` an einem Draht: `UNSICHER`, wahrscheinlichster Wert bleibt.

## Teil b: Zustandsautomat

```python
class BoardObservation(Enum): LEER, BELEGT, TEILENTNAHME, UNBEKANNT

@dataclass(frozen=True)
class DartDetected: at: float; dart: FusedDart
@dataclass(frozen=True)
class BoardChanged: at: float; board: BoardObservation; evidence: str

class DetectionMachine:
    def __init__(self, calibrations, config=MachineConfig())
    def set_empty_reference(self, frames: dict[str, np.ndarray]) -> None
    def feed(self, frames: dict[str, np.ndarray] | None, at: float) -> list[DartDetected | BoardChanged]
    def reset_visit(self) -> None
    @property
    def state(self) -> str
```
- Zustände: `RUHE`, `BEWEGUNG`, `BEREIT_ZUR_AUSWERTUNG`, `ENTNAHME`, `GESPERRT`.
- `frames=None` oder fehlende Kamera: `BoardChanged(UNBEKANNT)`, keine Treffer und kein `LEER` (EVT-15).
- Bewegung zwischen zwei Bildsätzen (PK-05f): je Kamera verkleinertes (Faktor `scale_divisor`), geglättetes Bild; mindestens `motion_min_px` Pixel mit Differenz über `motion_threshold`. Sensorrauschen allein ist keine Bewegung.
- Nach Bewegung wird gewartet, bis `settle_s` lang keine Änderung vorliegt. Danach Vergleich mit dem letzten ruhigen Stand.
- Kleine, längliche Änderung: `DartDetected`. Große Änderung mit Rückkehr zur Leer-Referenz: `BoardChanged(LEER)`.
- `LEER` nur, wenn alle Kameras aktuell sind und über `empty_confirm_s` Sekunden nahe an der Leer-Referenz liegen. Timeouts erzeugen nie `LEER` (EVT-06).
- Teilweise Rückkehr zur Referenz: `TEILENTNAHME` (EVT-05). Große Abdeckung ohne Rückkehr: `UNBEKANNT`.
- Ein bereits gemeldeter Dart wird bei Bewegung anderer Darts nicht doppelt gemeldet.
- Der Automat kennt keine Spielregeln, Spieler oder Visits.

## Festlegungen des Managers zu Teil b (05.11.2026)
- Alle Namen werden aus `localdarts_vision.detection` exportiert. `MachineConfig(settle_s=0.3, empty_confirm_s=1.0, ...)`.
- Frische prüft nicht der Automat: Der Aufrufer übergibt `CameraRig.frames()`, das bei nicht frischen Bildern `None` liefert. Eingefrorene Bilder kommen so als `None` an (EVT-15).
- `BoardChanged` wird nur bei einem Wechsel gemeldet, nie wiederholt je Bild.
- Nach einem Ausfall bleibt der Automat `GESPERRT`. Ein währenddessen gesteckter Dart wird nicht nachgemeldet. Erst verifiziert `LEER` oder `reset_visit` mit gültigen Bildern hebt die Sperre auf.
- `reset_visit` macht das aktuelle ruhige Bild zur Basis: Steckende Darts werden nicht neu gemeldet, auf leerem Board folgt `RUHE`.
- Hand in einer Kamera bei zwei optisch leeren Kameras: `UNBEKANNT`.
- Zwei Darts innerhalb von `settle_s` sind außerhalb dieses Pakets; der Automat meldet dann mehrere Strukturen als `FusedDart` mit `UNSICHER` und erfindet keinen zweiten Treffer.
- Nach Review 1: Die Leerbestätigung zählt nur vollständig geprüfte Bildsätze. Ein Zeitrücksprung sperrt wie ein Ausfall (`evidence="zeitruecksprung"`). Eine Änderung gilt nur als Wackeln, wenn ihre Achse durch die bekannte Spitze läuft (`wobble_tip_mm`), aus derselben Richtung kommt (`wobble_axis_deg`) und im Band des Altdarts Pixel verschwunden sind; sonst neuer Dart, nahe einem Altdart höchstens `UNSICHER`.
- Laufzeit: Eine Auswertung darf 150 ms dauern, wenn der Aufrufer den nächsten Bildsatz überspringt. Der Automat hat keine Queue.

## Festlegungen des Managers zu Teil a (05.11.2026)
- Zwei Kameras, deren Spitzen weiter als `agreement_mm` auseinanderliegen: immer `UNSICHER`, auch wenn sich die Achsen schneiden. Ein falscher sicherer Treffer ist schlimmer als eine Rückfrage.
- Eine Kamera: `UNSICHER`, Position ist ihre Spitze, Segment gesetzt.
- „Fast parallel“: Achsenwinkel unter `min_axis_angle_deg = 8.0`.
- `spread_mm` = größter Abstand der verwendeten Punkte zur gewählten Position. `SICHER` verlangt `wire_distance_mm >= spread_mm`.
- `reason`-Werte: `keine_aenderung`, `zu_klein`, `zu_gross`, `nicht_laenglich`.
- Ein globaler Helligkeitssprung ergibt `zu_gross`; es wird nicht normalisiert.

## Nachtrag Manager nach Review 2 zu Teil a (06.11.2026)
- `SICHER` verlangt ab sofort: drei Kameras mit gefundener Achse, gewählte Position innerhalb `sicher_spread_mm` (3,0) aller drei, keine Mehrdeutigkeit, keine planare Deckung. Zwei Kameras ergeben höchstens `UNSICHER`.
- Das Spitzenende wählt `fuse` per Konsens über alle Kamerakombinationen; `observe_camera` liefert beide Enden.
- `mehrdeutig` hängt nur noch an nachgewiesenen zusätzlichen Strukturen oder Achsen, nicht am Flächenverhältnis.
- Eine nicht aussagekräftige Texturprüfung (Sättigung, konstante Werte) gilt als unbekannt und verhindert `SICHER`.
- **Historischer Fehler (Review 3, inzwischen Regression):** Zwei Darts innerhalb eines Ruheintervalls konnten zu einer sicheren Zwischenposition verschmelzen. Die frühere Begründung „im Spiel praktisch ausgeschlossen“ ist durch Review PK-05c widerlegt: Der Automat vergleicht nach Ruhe gegen die letzte abgeschlossene Basis. Beide Reviewpaare und die fünf historischen Sweep-Fälle sind jetzt Sicherheitsregressionen, siehe Nachbesserung unten.

## Teil c: Achsenschnitt (06.11.2026, E-18)
Anlass: Im Replay stimmen die Achsen der drei Kameras median auf 0,64 bis 1,38 mm überein, die gemeldeten Endpunkte streuen dagegen median 15 mm (`docs/m3/PK-10-linsenmodell-analyse.md`). Die Achse enthält den Eintrittspunkt auch dann, wenn die Spitze aus der Maske fällt; der sichtbare Endpunkt liegt außerdem über der Ebene und erzeugt Parallaxe.

**Maske (`observe_camera`):** Nach dem Achsfit der größten Komponente zählen auch abgetrennte Vordergrundpixel in einem schmalen Band um die verlängerte Achse zur Struktur, wenn sie boardseitig liegen. So fällt eine dünne, abgetrennte Spitze nicht weg. Ein einzelnes Rest- oder Schattenpixel darf den Endpunkt nicht verschieben; Endpunkte werden robust bestimmt (Quantil oder Mindestbelegung statt Extremwert).

**Fusion (`fuse`):**
- Position ist der Kleinste-Quadrate-Schnitt aller gültigen Achsen in der Board-Ebene, nicht ein Endpunktmittel.
- `SICHER` verlangt wie E-10 drei Kameras und mindestens 4 mm Drahtabstand. Der größte Querabstand zum gemeinsamen Schnitt (`axis_residual_mm`, Standard 3,0) ist nur ein Konsistenzmaß, keine Ortsfehlergrenze. Seit der Nachbesserung muss der Drahtabstand zusätzlich die fortgepflanzte Positionsunsicherheit decken. Der Endpunkt bleibt Plausibilitätsprüfung für `SICHER`: Schnitt vor dem Flight-Ende, Abstand zum boardseitigen Ende höchstens `max_tip_gap_mm` (40). Unsichere Positionsvorschläge im neuen Auswertungsprofil benötigen diese Endpunktstütze nicht.
- Mindestwinkel: Die drei Achsen müssen paarweise ausreichend verschieden sein, sonst ist der Schnitt schlecht bestimmt und das Ergebnis höchstens `UNSICHER`.
- Zwei Achsen liefern immer nur `UNSICHER`, weil ihr Schnitt keinen Restfehler kennt.
- Bestehende Sperren bleiben: mehrdeutige Struktur, Lichtwechsel, fehlende Textur, Muster in der Ebene.

### Festlegungen des Managers zu Teil c (06.11.2026)
- Winkel strikt paarweise: Für `SICHER` müssen alle drei Achsenpaare mindestens `min_axis_angle_deg` auseinanderliegen. Grund: Bei einem fast parallelen Paar bestimmt nur eine Kamera die Lage entlang dieser Linie, der Restfehler prüft dann nichts mehr. Der Dart liegt in diesem Fall nahe der Verbindungslinie zweier Kameras und wird `UNSICHER` gewertet und angezeigt (E-10). Zwei Alt-Tests erwarteten hier `SICHER` und wurden bewusst verschärft.
- `spread_mm` ist bei drei Achsen der Achsen-Restfehler, nicht mehr der größte Endpunktabstand. Neues Feld `FusedDart.axis_residual_mm: float | None`, `None` bei `KEIN_TREFFER`.
- `max_tip_gap_mm` und die Flight-Regel gelten je Kamera. Entartete Achsen (Länge 0) zählen nicht als gültig.
- Zwei Darts nebeneinander dürfen nicht zu einem sicheren Mittelpunkt verschmelzen: Da der Endpunktvergleich entfällt, braucht `observe_camera` dafür eine Strukturprüfung (Breite oder Restpixel), die `mehrdeutig` setzt.

### Umsetzung Teil c (06.11.2026)
- **`observe_camera`:** Enden nach Mindestbelegung (`end_min_px` Pixel auf 3 px Achsenlänge). Abgetrennte Stücke ab `tip_piece_min_px` (8) zählen zur Struktur, wenn mindestens `tip_piece_inside` (80 %) davon im Band liegen (`tip_band_px` 6 quer, `tip_band_len_px` 40 hinter dem Spitzenende). Danach wird die Achse neu gefittet. `axis_mm[1]` bleibt das Flight-Ende.
- **Strukturprüfung:** `ambiguous` gilt auch, wenn auf mindestens `fork_fraction` (0,4) der Länge quer zur Achse eine Lücke ab `fork_gap_px` (6) bleibt. Replay-Einzelwürfe erreichen höchstens 0,33, das Beispiel zweier Darts aus `test_detection_review1.py` 0,56 und 0,61 in zwei Kameras und 0,15 in der dritten.
- **`fuse`:** Position ist der Kleinste-Quadrate-Schnitt aller gültigen Achsen, solange jeder Endpunkt ihn stützt. Widerspricht ein Endpunkt (`max_tip_gap_mm` oder Flight-Regel), fällt die Kamera heraus; es bleibt die größte passende Gruppe. Bei Restfehler über der Grenze fällt eine Kamera nur heraus, wenn zwei Kameras in den Enden einig sind (`agreement_mm`) und ihr Endpunkt mehr als `outlier_tip_mm` (20) vom Paarschnitt abliegt. Fast parallele Gruppen nutzen weiter die Mitte der einigsten Enden.
- **`spitze_unklar` und Selbstwiderspruch:** Ist das Spitzenende markiert unklar, gelten beide Richtungen. `SICHER` verlangt mindestens zwei Kameras mit prüfbarem Endpunkt. Liegt `tip_mm` weiter als `sicher_spread_mm` vom Ende der eigenen Achse, widerspricht sich die Beobachtung selbst (`streuung`). Das Maß „innerhalb 3 mm“ ist davon getrennt `axis_residual_mm`.
- **`reason`-Werte:** neu `endpunkt` (drei gültige Achsen, weniger als drei passende Kameras), `winkel`, `achsen_restfehler`, `spitze_unklar`. Weiter `mehrdeutig`, `zu_wenig_kameras`, `textur_unbekannt`, `planar`, `streuung`, `drahtnah`, `uneinig`, `eine_kamera`.
- `FusedDart.axis_residual_mm` ist der größte Querabstand aller gültigen Achsen zur gewählten Position, auch von Kameras, die nicht in `used_cameras` stehen, und dient so der Diagnose.

### Replay Teil c (Teststatus REPLAY, 06.11.2026)
Daten: 45 Aufnahmen vom 24.10.2026 mit den eingebetteten Homographien. Keine Wahrheit: `detection.label` stammt aus einem Fremdprogramm und ist nur Vergleichswert. Die Schwellen 3,0 mm und 40 mm sind unverändert. Rohdaten: `.local/pk05c/replay_axis.csv`, Auswertung `.local/pk05c/neu.csv` und `.local/pk05c/alt.csv`.

| Größe | Vor Teil c | Nach Teil c |
|---|---:|---:|
| SICHER | 4 | 15 |
| UNSICHER | 41 | 30 |
| KEIN_TREFFER | 0 | 0 |
| Segment gleich Fremdlabel, alle | 40 von 45 | 41 von 45 |
| Segment gleich Fremdlabel, nur SICHER | 4 von 4 | 15 von 15 |
| Abstand zur Fremdposition, Median | 3,7 mm | 2,6 mm |

- Gründe nach Teil c: `endpunkt` 8, `uneinig` 7, `mehrdeutig` 6, `zu_wenig_kameras` 5, `drahtnah` 3, `achsen_restfehler` 1. Vor Teil c: `uneinig` 24, `zu_wenig_kameras` 12, `mehrdeutig` 3, `streuung` 2.
- Alle 4 früheren SICHER bleiben SICHER, 11 UNSICHER werden SICHER, keine Rückstufung.
- `axis_residual_mm` bei drei gefundenen Achsen (36 Aufnahmen): Median 1,98, P90 17,49, Maximum 154,83 mm; 24 davon höchstens 3,0 mm. Bei SICHER: Median 1,59, P90 2,45, Maximum 2,92 mm.
- Tip-Gap je Kamera: bei SICHER (45 Werte) Median 3,2, P90 11,4, Maximum 13,8 mm. In allen 36 Aufnahmen mit drei Achsen (108 Werte) Median 3,7, P90 79,6, Maximum 328 mm, 15 Werte über 40 mm. Die Grenze 40 mm liegt damit deutlich über den sicheren Fällen und trennt grobe Maskenfehler ab.

### Bekannte Grenzen Teil c
- **Historischer Sicherheitsfehler:** 5 von 650 gleichzeitig neuen Dartpaaren wurden `SICHER`, vier über 4 mm neben beiden Spitzen. Alle fünf sind aus den ursprünglichen Zufallsfolgen rekonstruiert und als feste Regressionen enthalten. Der Automat schützt nicht grundsätzlich davor; eine zusätzliche Strukturprüfung ist umgesetzt.
- Die Fälle `endpunkt` mit kleinem Restfehler (zwei Aufnahmen, Gap 63,3 und 94,8 mm) passen nicht zu `max_tip_gap_mm`. Sie bleiben `UNSICHER`; die Maskenursache ist nicht untersucht.
- `DetectionMachine._agreeing_tips` vertauscht Enden weiter nach Endpunktnähe, bevor `fuse` läuft. Vertauscht es ein richtiges Ende, greift die Flight-Regel und das Ergebnis wird `UNSICHER`. Das wirkt nur in die sichere Richtung, senkt aber möglicherweise die Quote; die Replay-Zahlen oben laufen ohne Automat.

## Nachbesserung und Achsenvergleich (07.11.2026)

Status: **SIMULIERT / REPLAY**, unabhängiges Review ausstehend. WIP-Basis `3e96792` vom Manager gesichert; anschließende Änderungen uncommittet. Keine produktive Kalibrierung, Leererkennung oder Holdout-Daten geändert/verwendet. PK-10-Werkzeuge `vision/tools/pk10_{analyse,diagnostics,tables}.py` sind im aktuellen Stand vorhanden (Reviewbefund 4 bezog sich auf den früheren Stand); die PK-10-Analyse wurde hier nicht neu ausgeführt.

### Sicherheitsreparaturen

- **Befund 1 → `fuse._position_uncertainty`, `observe_camera`:** Neues Diagnosefeld `FusedDart.position_uncertainty_mm`. Jeder Bildachsenendpunkt erhält über den vollständigen lokalen Jacobian der Kalibrierung ein Querfehlerbudget (`CameraObservation.axis_endpoint_error_mm`). Pixelbudget: `axis_pixel_error_px=1`, ein Pixel für die Rasterlokalisierung, nicht auf Feldlabels abgestimmt. Bei Hough kommt der Hebelarm mal Sinus des halben Winkelbins hinzu. Am Schnitt werden beide Endfehler mit `|1-t|` und `|t|` interpoliert/extrapoliert; dazu kommt der größte beobachtete Achsenrest. Für die Matrix der Einheitsnormalen N ist die maximale Norm von `N⁺ b` über alle Vorzeichenkombinationen dieser Budgets die Positionsunsicherheit. Kleine Schnittwinkel verstärken damit den Ortsfehler. `wire_distance_mm` muss mindestens diese Unsicherheit, `spread_mm` und 4 mm abdecken. `spread_mm` bleibt aus Kompatibilitätsgründen unverändert; Restfehler und Positionsunsicherheit sind verschiedene Größen.
- Die D17-Reproduktion liefert bei PCA Rest **1,828 mm**, Unsicherheit **7,041 mm**, Drahtabstand **4,785 mm**: **UNSICHER, drahtnah**, statt falschem SICHER. Der gemessene Ortsfehler der Reproduktion ist 6,21 mm. Im Automaten werden beim Endentausch auch die zugehörigen Fehlerbudgets getauscht.
- **Befund 2 → `observe._forked`:** Zusätzlich zur bisherigen Prüfung über die Gesamtlänge werden zwei benachbarte 3-px-Abschnitte mit mindestens 6 px Querlücke im spitzenseitigen Schaftbereich als mehrdeutig behandelt. Die 6 px liegen über dem bisherigen 5-px-Schließkern; der Schaftbereich ist der bereits vorhandene `shaft_min_fraction=0.3`. So bleiben kurz getrennte Spitzen erkennbar, auch wenn die Projektionen später zusammenlaufen. Das ist eine konservative Strukturheuristik, kein Nachweis für jede denkbare Überdeckung. Die ältere, am Oktober-Replay gewählte `fork_fraction=0.4` bleibt zusätzlich bestehen; sie ist kein unabhängiger Sicherheitsnachweis.
- **Befund 3 → `observe_camera`:** Jedes Zusatzstück der Bandsuche bekommt eine eigene Texturprüfung. Erhaltene Textur (`kept`) schließt es aus. Unbekannte Textur darf den unsicheren Endpunkt ergänzen, propagiert aber `texture_unknown` und sperrt `SICHER`. Die 5×5-Schattenfälle verschieben den Endpunkt nicht mehr.
- Regressionen in `test_detection_axis_safety.py`: D17 direkt und im Automaten, beide Reviewpaare direkt/im Ruhefenster, alle fünf Sweep-Fälle (Seeds 77/78, ursprüngliche Rauschslots), Schatten je Kamera, unbekannte Zusatztextur, Fehlerfortpflanzung/Winkel, Drahtprüfung bei Restfehler null. Die Bildfälle laufen für PCA und Hough, jeweils mit altem und neuem Positions-/Maskenprofil. Bestehende Tests wurden nicht abgeschwächt.

### Wählbare Verfahren und unsichere Vorschläge

- `DetectionConfig.axis_method`: `pca` (bisheriger Abschnittsfit unverändert) oder `hough`. Hough sucht mit `cv2.HoughLinesP` auf einem morphologischen Mittellinienskelett. Längster Linienzug, deterministische Gleichstandsauflösung; gemeinsame Endpunkt- und Sicherheitsprüfungen. Parameter: Mindestlänge 12 px (vier Abschnitte), Lückenüberbrückung 6 px (zwei Abschnitte), acht Stimmen, Winkelraster 1°. Keine neuen Pakete, keine Optimierung dieser Werte an den 85 Labels.
- `DetectionConfig.position_method`: Standard `end_supported` erhält die bisherige Auswahl. `supported_pair` ändert ausschließlich **UNSICHER**: Bei drei Achsen gewinnt der nicht parallele Paarschnitt mit dem geringsten Abstand zur übrigen Achse; bei zwei Achsen ihr Schnitt. Endpunkte sind keine Vorbedingung für diesen Vorschlag. Ohne brauchbaren Schnitt bleibt das bisherige Ergebnis. `reason` bekommt das Präfix `achsenvorschlag_`; `axis_residual_mm` berücksichtigt weiterhin alle gültigen Achsen. Sichere Ergebnisse bleiben exakt der geprüfte Dreiachsenschnitt. Die dritte Achse beweist keinen Ausreißer und hebt die Qualität nicht an.
- `DetectionConfig.axis_close`: Standard `False`; bei `True` zusätzliche gerichtete Schließung entlang der vorläufigen Achse der Hauptkomponente. Linienkern mit doppeltem bisherigem Schließradius, bei 5×5 also 9 px, ohne breiteren Querkern. Danach unveränderte Textur-, Zweitstruktur- und Verzweigungsprüfungen. Bei großer Abdeckung wird der zusätzliche Fit übersprungen. Diese Variante ist auf den 85 Fällen explorativ ausgewählt, keine unabhängige Validierung.
- `evaluation.locator.REGISTRY`: `pk05c` = PCA, `supported_pair`, `axis_close=True`; `pk05c_hough` identisch mit Hough. `pk05` bleibt das Kompatibilitätsprofil des aktuellen Codes, **nicht** der archivierte PK-05-alt-Benchmark. Die neuen Profile sind für `--modus einzeln`. Der Auswertungsautomat lehnt abweichende Konfigurationen ab, statt versehentlich Standard-Detection mit anders benannten Metadaten zu messen. `DetectionMachine` und seine Standardkonfiguration bleiben ansonsten unverändert, insbesondere `empty_max_full_px`.

### Ursachenempfehlungen 1–3: Ablation auf allen Burstbildern

85 hand platzierte Darts je Bild, identische Dev-/Probe-Splits und szenenweise Lagekorrektur. Feldlabels sind die Wahrheit; Positionen ±3 mm Augenmaß, grenznahe Fälle nur Labels. Auswahl auf denselben 85 Fällen bedeutet Auswahlverzerrung. Die drei Burstbilder sind Wiederholungen derselben Darts, **nicht 255 unabhängige Versuche**.

| Kandidat | Feld korrekt Bild 0 / 1 / 2 (je 85) | Spanne |
|---|---|---|
| PK-05 alt, Manager-Baseline | 50 / 56 / 59 | 58,8–69,4 % |
| WIP PCA, Endpunktstütze | 55 / 59 / 59 | 64,7–69,4 % |
| WIP Hough, Endpunktstütze | 57 / 62 / 57 | 67,1–72,9 % |
| PCA, unsicherer Dreiachsenschnitt | 70 / 70 / 72 | 82,4–84,7 % |
| PCA, unsicherer gestützter Paarschnitt | 74 / 71 / 73 | 83,5–87,1 % |
| Hough, unsicherer gestützter Paarschnitt | 74 / 68 / 67 | 78,8–87,1 % |
| PCA + gerichteter Schluss + Paarschnitt | 77 / 74 / 76 | 87,1–90,6 % |
| PCA + verlängertes Band + Paarschnitt | 73 / 72 / 72 | 84,7–85,9 % |
| PCA + gerichteter Schluss + verlängertes Band + Paarschnitt | 77 / 75 / 76 | 88,2–90,6 % |
| PCA + Altdartpixel-Ausschluss + Paarschnitt | 77 / 72 / 75 | 84,7–90,6 % |

**Entscheidung:** Paarschnitt und gerichteter Schluss verbessern alle drei Bilder und werden übernommen. Die Bandverlängerung über eine sichtbare Objektlänge bringt isoliert keine stabile Verbesserung; zusätzlich zum gerichteten Schluss gewinnt sie nur auf Bild 1 einen Fall. Nicht übernommen. Der Altdartversuch entfernt Pixel, die im Vorherbild von der ersten Basis seit dem letzten Leer-/Entnahmeübergang abweichen; keine Wahrheitsposition wird verwendet. Er hilft gegenüber unveränderter Maske auf allen Bildern, bleibt aber auf Bild 1/2 unter dem gerichteten Schluss. Er benötigt zusätzliche Zustandshaltung und kann neuen Dartanteil auf einem alten Dart entfernen. Ohne gemessenen Zusatznutzen zur gewählten Variante nicht übernommen; kein behaupteter additiver Gewinn.

Die Rohablation konserviert Freigaben zusätzlich über einen Vergleich mit dem unveränderten PCA-Ergebnis. Eine gesonderte Nachrechnung ohne diesen Versuchsfilter ergibt für gerichteten Schluss + Paarschnitt **2/3/2 SICHER, jeweils 0 falsch**, bei unveränderten 77/74/76 korrekten Feldern. Dieser zusätzliche Versuchsfilter ist kein Produktcode. Alle Abzweigungen/Parameter und Berichte: `.local/pk14/pk05c/compare_candidates.py`, `ablation-f{0,1,2}/<Kandidat>/{results.jsonl,summary.json,summary.md}`. Nur die Eingabebeobachtungen werden für Nachrechnungen gecacht (`observations.pkl`); Bild-/Kalibrierhashprüfungen erfolgen durch den Auswertungsrunner.

### Finaler Vergleich und Tests

Identische Maske (gerichteter Schluss), Sicherheitsregeln, Kalibrierung und unsichere Paarauswahl; nur `axis_method` unterscheidet PCA/Hough. Alle Intervalle 95 % Wilson, je Lauf 85 Darts.

| Verfahren / Bild | Feld korrekt [Wilson] | SICHER korrekt | falsch SICHER [Wilson, von SICHER] | Erkennung Median / P95 / Maximum ms |
|---|---|---:|---|---|
| PCA 0 | 77/85 = 90,6 % [82,5; 95,2] | 2 | 0 [0; 65,8] | 66,4 / 107,6 / 152,2 |
| PCA 1 | 74/85 = 87,1 % [78,3; 92,6] | 3 | 0 [0; 56,1] | 66,5 / 103,8 / 138,2 |
| PCA 2 | 76/85 = 89,4 % [81,1; 94,3] | 2 | 0 [0; 65,8] | 65,4 / 88,6 / 118,0 |
| Hough 0 | 75/85 = 88,2 % [79,7; 93,5] | 3 | 0 [0; 56,1] | 85,8 / 140,5 / 197,8 |
| Hough 1 | 73/85 = 85,9 % [76,9; 91,7] | 3 | 0 [0; 56,1] | 72,7 / 85,5 / 92,6 |
| Hough 2 | 69/85 = 81,2 % [71,6; 88,1] | 1 | 0 [0; 79,3] | 81,9 / 101,4 / 122,1 |
| PCA, Zustand, Bild 0 | 77/85 = 90,6 % [82,5; 95,2] | 3 | 0 [0; 56,1] | 73,2 / 90,2 / 107,5 |

**Messung:** Spanne PCA 87,1–90,6 %, Hough 81,2–88,2 %. SICHER-Quote PCA je Bild 2,4 / 3,5 / 2,4 %; Wilson für 2/85 [0,6; 8,2] %, für 3/85 [1,2; 9,9] %. Hough 3,5 / 3,5 / 1,2 %, für 1/85 [0,2; 6,4] %. Kein Lagefehler und kein falsch SICHER in allen sieben Läufen, einschließlich Zustandslage-Gegenprobe. **Interpretation:** PCA gewinnt hier auf jedem Burstbild und im schlechtesten Bild; die Intervalle überlappen deutlich. Keine Behauptung einer allgemeinen Überlegenheit oder kleinen Fehlerrate. Rohdaten `final-pk05c-szene-f{0,1,2}`, `final-pk05c_hough-szene-f{0,1,2}` und `final-pk05c-zustand-f0`, kompakt `comparison.md`.

**RED/GREEN:** Ursprünglich sechs rote Reviewtests (D17, Paar direkt/Automat, drei Schattenkameras), danach alle fünf rekonstruierten Sweep-Fälle rot; das schon abgefangene ältere Reviewpaar blieb grün. Vier zusätzliche Tests für die endpunktunabhängigen Vorschläge waren vor Implementierung rot. Final **63 Sicherheitstests grün**, einschließlich beider Achsenmethoden und beider Profile. Gezielter Lauf: **539 bestanden, 3 übersprungen**, danach zwei zusätzliche Automaten-Konfigurationstests bestanden. Abschlusslauf aller `tests/test_detection_*.py`: **577 bestanden, 5 übersprungen** (fehlender optionaler `LOCALDARTS_TEST_DATA`-Oktober-Replay; die fünf sind keine Sicherheitsregressionen). Alle `tests/test_evaluation_*.py`: **142 bestanden**. `git diff --check` ohne Befund. Alle Läufe mit dem Hauptprojekt-Python 3.13.16, Worktree-Import nachgewiesen, pytest-Temp unter `%TEMP%`, keine Worktree-venv.

### Reproduktion, Laufzeit und Grenzen

Finale CLI-Messung: `.local/pk14/pk05c/final_runs.py`, aus dem Worktree-Verzeichnis `vision`, vorhandenes Hauptprojekt-Python und `PYTHONPATH=src`. Das Skript ruft die unveränderte CLI mit den beauftragten Datensatz-/Kalibrierpfaden auf, beide Verfahren mit `--lage szene --modus einzeln --frame 0/1/2`, den Gewinner zusätzlich mit `--lage zustand --frame 0`. Ein OpenCV-Thread wird explizit mit `cv2.setNumThreads(1)` gesetzt. Quellhashes: `final-source-sha256.json`. Die frühen WIP-Läufe liefen tatsächlich mit acht Threads; die Umgebungsvariable allein begrenzte sie nicht.

Laufzeit auf dem **Dell / Intel Core i3-10100**, Windows 11, Python 3.13.16, OpenCV 4.14.0, **parallel genutzter Rechner**: Die Tabellenzeit umfasst drei `observe_camera` plus `fuse` (`verfahren` in `timing.json`). In den sechs Szenenläufen blieb sie jeweils unter 200 ms. **Das gilt nicht für den ganzen Offline-Lauf inklusive PNG-Lesen und Lagekorrektur:** PCA-Szenenläufe inklusive dieser Schritte: Median 185–187 ms, P95 1,85–1,89 s, Maximum bis 2,83 s. Die initiale SIFT-Lagekorrektur einer Szene dominiert diese Spitzen; sie ist keine regelmäßige Dart-Lokalisierung. Kein Nachweis eines 200-ms-Budgets für vollständige Dekodierung plus laufende Lagekorrektur, keine Live-/USB-Durchsatzgarantie. Keine globale Threadzahl im Produktmodul verändert.

Bei Lage **zustand** wird SIFT je Platzierung wiederholt: reine Erkennung maximal 107,5 ms, gesamte Verarbeitung Median **1,94 s**, P95 **2,12 s**, Maximum **2,34 s**. Auch diese Gegenprobe ist keine geeignete Architektur für eine laufende 200-ms-Gesamtpipeline. Die Prüfung der gespeicherten Quellhashes nach allen Läufen war erfolgreich; zwischen Messung und Abschluss wurde nur Dokumentation ergänzt.

Die geometrische Unsicherheit ist ein konservativ fortgepflanztes **Modellbudget**, kein kalibriertes 95-%-Intervall und keine absolute Fehlergarantie. Gemeinsame Kalibrierfehler, falsche gemeinsame Achsen und vollständig verdeckte Doppelwürfe können unentdeckt bleiben. 0 beobachtete falsche SICHER bei kleinen Fallzahlen ist kein Nachweis einer kleinen Fehlerrate. Wilson-Intervalle werden je Lauf genannt, Burstbilder nicht gepoolt. Kein Wurfdynamik- oder Live-USB-Nachweis; der Dell wird parallel genutzt. Auswahl und Messung erfolgten auf Dev/Probe, Holdout blieb unangetastet.

## Festlegungen nach Codex-Runde 2 PK-05c (07.11.2026)
1. **Unsicherheit gegen Sweep prüfen, nicht gegen Einzelbeispiele.** Die Freigabe `SICHER` wird über einen festen, deterministischen synthetischen Sweep abgesichert: mindestens 2.000 Einzeldarts (`make_rig`, `Sim`, Positionen in Ringnähe, Neigung, Azimut, Roll, mehrere Rauschslots), dazu mindestens 650 Doppelankünfte. Gemessen wird der echte Ortsfehler gegen die vorhergesagte Unsicherheit. Harte Abnahme: 0 falsche Felder bei `SICHER` im Sweep, auch im Automaten. Eine zweite Sweep-Stichprobe mit anderem Seed, die nicht zur Abstimmung diente, muss ebenfalls 0 ergeben. Bei Zielkonflikt gewinnt Sicherheit, die `SICHER`-Quote darf fallen.
2. **Doppelankunft:** Mehr als ein neuer Dart im Auswertefenster darf nie `SICHER` ergeben.
3. **Maskenschluss:** Die Texturprüfung gilt für jedes durch Schluss angebundene Stück, angeschlossene Schatten und Boardkanten als Gegenfälle.
4. **Ein Profil:** Das gemessene Profil wird Standard von `DetectionConfig`, `MachineConfig().detection` nutzt es. Die Einschränkung in `runner.py` fällt für dieses Profil; Automat und `einzeln` werden auf derselben Konfiguration gemessen.
5. **Keine Quote erzwingen:** 0 `SICHER` auf dem Datensatz wäre besser als eine unbelegte Freigabe.

## Runde 3 PK-05c: Freigabe aus Sweep-Messung (07.11.2026, ersetzt Abweichendes oben)
Status **SIMULIERT / HAND PLATZIERT**, Review ausstehend. Abstimmung nur auf Seed 20261107 sowie den zusätzlichen Seeds 20261201 und 20261202. Seed 20261108 ist Kontrolle: kein Wert stammt von ihm. Analyse: `.local/pk05c/r3/`.

**Profil:** `DetectionConfig()` ist jetzt das gemessene Profil (`pca`, `supported_pair`, `axis_close=True`), `MachineConfig().detection` nutzt es, `pk05` und `pk05c` sind identisch. Die Sperre in `runner.py` entfällt; der Automat läuft mit der Konfiguration des gewählten Verfahrens, fremde Verfahren bleiben abgelehnt.

**Unsicherheit (Ursache des Reviewbefunds 1):** Gemessen je Kamera am wahren Dart: Querfehler der Achse an der Spitze P50 0,35, P99 5,2, Maximum 11,3 px. Ein Pixel Budget war zu klein. Der Fehler hängt an der Streckung (Länge / mittlere Breite im Bild): Zeigt der Dart zur Kamera, beherrscht der Flight den Fit. Streckung 4 bis 5: bis 11,3 px, 14 bis 20: bis 2,5 px.
- Pixelbudget je Achsenende: `max(axis_pixel_error_px, axis_shape_error_px / Streckung)`, sonst unverändert Jacobian, Rest und Schnittwinkel über `N⁺`.
- `axis_shape_error_px=40`: Reserve 1,39 gegenüber dem größten Verhältnis Ortsfehler/Unsicherheit auf 6.000 Abstimmdarts.

| `axis_shape_error_px` | SICHER von 6.000 | größtes Fehler/Unsicherheit |
|---|---:|---:|
| 30 | 1.270 | 0,95 |
| **40** | **1.110** | **0,72** |
| 50 | 902 | 0,59 |

**Dartkörper (`CameraObservation.core_width_mm`):** Unteres Quartil der Abschnittsbreiten bei 15 bis 60 % der Länge ab der Spitze, Maßstab kleinster Singulärwert des Jacobians (Bildrichtung ohne Verkürzung). Außerhalb `min_core_width_mm` (3) bis `max_core_width_mm` (10) gilt die Struktur als `mehrdeutig`.
- Obergrenze, Reviewbefund 2: Überlagerte Darts ohne Lücke. Seeds 20261107 und 20261201: Einzeldart SICHER P99 9,3 mm, zuvor unerkannte Paare ab 12 mm. Paare unter 8 mm Abstand sind nicht beprobt.
- Untergrenze: Eine hochkant gesehene Flightkante wirkt wie ein gestreckter Dart (1,7 mm, nächste Freigabe 6,0 mm; ein einziger Fall, Ortsfehler 8,5 mm).

**Maskenschluss (Reviewbefund 3):** Jedes durch den Achsschluss angebundene Stück ab `tip_piece_min_px` bekommt eine eigene Texturprüfung. Erhält es den Boardzustand, unterbleibt die Anbindung; unklare Textur setzt `texture_unknown`. Kleinere Stücke schließen nur Lücken innerhalb der Struktur. Pixel aus dem Achsschluss zählen nicht zur Texturprüfung der Hauptkomponente. Direkt angeschlossene Stücke prüft `_tip_zone_keeps_board` in den ersten `tip_zone_px` (15) ab der Spitze: Eine flächige, abgedunkelte Pixelgruppe, die `Nachher = Faktor * Vorher + Versatz` folgt (`shadow_gains` 1,0 und 0,8, `shadow_band` 4) und Textur hat, setzt `texture_unknown`.

**Vorschlag `supported_pair`:** Nur noch bei `uneinig` und `mehrdeutig`, ohne Präfix im `reason`. Eine durch Endpunkte gestützte Gruppe (`endpunkt`) und der Dreiachsenschnitt bleiben bestehen.

### Messung Runde 3
**Sweep, voller Abnahmelauf (`LOCALDARTS_SWEEP_MACHINE_STRIDE=1`), je 2.000 Einzeldarts und 650 Doppelankünfte:**

| Seed | SICHER Fusion / Automat | falsche Felder | größter Ortsfehler (Unsicherheit dort) | Fehler > Unsicherheit | Paar SICHER |
|---|---|---:|---|---:|---:|
| 20261107 Abstimmung | 377 / 384 | 0 | 6,06 mm (8,38 mm) | 0 | 0 |
| 20261108 Kontrolle | 364 / 366 | 0 | 3,96 mm (5,57 mm) | 0 | 0 |

**Dev/Probe, 85 hand platzierte Darts je Lauf, Lage `szene`, ein OpenCV-Thread, Dell i3-10100, kein Holdout** (`.local/pk14/pk05c-r3/`, Vergleichswerte Stand `1ec775b`: Feld 77/74/76, SICHER 2/3/2):

| Lauf | Feld korrekt [Wilson] | SICHER korrekt | falsch SICHER | Erkennung Median / P95 / Maximum ms |
|---|---|---:|---:|---|
| Bild 0 | 75/85 = 88,2 % [79,7; 93,5] | 2 | 0 | 89 / 102 / 118 |
| Bild 1 | 75/85 = 88,2 % [79,7; 93,5] | 0 | 0 | 88 / 103 / 119 |
| Bild 2 | 77/85 = 90,6 % [82,5; 95,2] | 1 | 0 | 89 / 101 / 123 |
| Automat, Bild 0 | 70/85 = 82,4 % | 2 | 0 | nicht getrennt messbar |

Bilder sind Wiederholungen derselben Darts, nicht 255 Versuche. 0 falsch bei 2 oder 1 Freigabe: Wilson [0; 65,8] und [0; 79,3] %. Die Schwellen sind an der Simulation gemessen; eine Übertragung auf Wurfdaten ist nicht belegt. Im Automaten sind 0 von 32 Entnahmen als leer gemeldet, die Leererkennung ist hier nicht Gegenstand.

## Festlegungen nach Codex-Runde 3 PK-05c (07.11.2026)
1. **Grenze, Manager-Entscheidung:** Zwei gleichzeitig ankommende Darts unter 8 mm Abstand mit gleicher Pose (Review BLOCKER Runde 3) sind Doppelankünfte, die sich physisch kaum von einem Dart trennen lassen: Barrels berühren sich bei rund 7 mm, zwischen zwei Würfen liegt mehr als die Ruhezeit 0,3 s. Das Ergebnis liegt innerhalb der Unsicherheit beider Spitzen, das Feld ist richtig, es fehlt ein Dart; das fällt auf und ist korrigierbar. Kein falsches Feld, Befund heruntergestuft auf dokumentierte Grenze. Prüffall für echte Würfe.
2. **Frische Kontrolle:** Parameter einfrieren, dann ein neuer, zuvor nie ausgewerteter Seed als Abnahme. Seed wird erst nach dem Einfrieren gewählt und notiert.
3. **Unsicherheit als Sperre:** `single.uncovered == 0` ist harte Abnahme, im Sweep und im Automaten aggregiert.
4. **Formen:** Sweep mit Barrel-/Schaftradien im Bereich der echten Sets und Neigungen bis 75°. Kamerageometrie bleibt das aufgebaute Rig.
5. **Schatten:** Angeschlossene texturerhaltende Schatten mit Spitzenversatz unter 3 px bleiben dokumentierte Grenze, sofern das Pixelbudget sie deckt; Test belegt die Deckung.

## Runde 4 PK-05c: Eingefrorene Grenzen (07.11.2026, ersetzt Abweichendes oben)
Status **SIMULIERT / HAND PLATZIERT**, Review ausstehend. Abstimmung nur auf Seed 20261107 und den neuen Seeds 20261211 bis 20261215, je 2.000 Einzeldarts mit variierenden Formen und Neigungen bis 75°. Seed 20261108 diente nicht zur Abstimmung. Analyse: `.local/pk05c/r4/`.

**Eingefroren:** `axis_shape_error_px=70`, `axis_pixel_error_px=1`, `shadow_gains=(1,0; 0,9; …; 0,2)`, `shadow_band=4`, `light_corr=0,85`, `light_min_texture=6`, `const_after_std=1`, `tip_zone_px=15`, `min_core_width_mm=3`, `max_core_width_mm=10`. Änderungen daran brauchen eine neue Abstimmung und einen frischen Kontrollseed.

**Regel für `axis_shape_error_px`:** Vor der Auswertung der letzten Seeds festgelegt: kleinster 10er-Wert, bei dem das größte Verhältnis Ortsfehler/Unsicherheit über alle Abstimmseeds höchstens 0,714 beträgt (Reserve mindestens 1,4). Zwischenwerte sind nicht fein abgestimmt.

| `axis_shape_error_px` | SICHER von 12.000 (Fusion) | größtes Fehler/Unsicherheit | Reserve |
|---|---:|---:|---:|
| 60 | 1.301 | 0,80 | 1,25 |
| **70** | **1.020** | **0,685** | **1,46** |
| 80 | 822 | 0,60 | 1,67 |

**Schatten (Grenze aus Festlegung 5):** Die Ursache war die feste Faktorliste 1,0/0,8; ein multiplikativer Schatten mit Faktor 0,4 bis 0,6 lag auf keiner Kennlinie. `_tip_zone_keeps_board` prüft jetzt das Raster 1,0 bis 0,2 in Schritten von 0,1. Zusätzlich muss die Gruppe im Nachher-Bild streuen (`const_after_std`) und mit dem Vorher-Bild korrelieren (`light_corr`): Bei kleinem Faktor deckt das Band sonst einen einfarbigen Dart ab. Treffer setzen `texture_unknown`, die Position bleibt unverändert. Abdunklung unter Faktor 0,2 ist nicht abgedeckt.

### Messung Runde 4
Stand `e5fca3a`, `dirty: False`. **Sweep, voller Abnahmelauf (`LOCALDARTS_SWEEP_MACHINE_STRIDE=1`), je 2.000 Einzeldarts, 650 Doppelankünfte, 150 Paare unter 8 mm:**

| Seed | SICHER Fusion / Automat | falsche Felder | größter Ortsfehler (Unsicherheit dort) | Fehler > Unsicherheit | Paar SICHER |
|---|---|---:|---|---:|---:|
| 20261107 Abstimmung | 168 / 171 | 0 | 7,45 mm (15,77 mm) | 0 | 0 |
| 20261108 zweite Stichprobe | 169 / 173 | 0 | 3,08 mm (7,30 mm) | 0 | 0 |

Der frische Kontrollseed aus Festlegung 2 steht aus, der Manager wählt ihn. **Seed 20261108 ist keine unberührte Kontrolle:** Der RED-Lauf hat ihn ausgewertet, der einzige ungedeckte Fall (3,709 mm gegen 3,689 mm) kann nur von dort stammen, denn Seed 20261107 war bei `axis_shape_error_px=40` auch mit vollem Automaten grün. Dass dieser Stand nachgezogen werden musste, ging aus dem Fall hervor; der Wert 70 kommt allein aus den Abstimmseeds.

**Dev/Probe, 85 hand platzierte Darts je Lauf, Lage `szene`, ein OpenCV-Thread, Dell i3-10100, kein Holdout** (`.local/pk14/pk05c-r4/`, Vergleich Runde 3: Feld 75/75/77/70, SICHER 2/0/1/2):

| Lauf | Feld korrekt [Wilson] | SICHER korrekt | falsch SICHER |
|---|---|---:|---:|
| Bild 0 | 75/85 = 88,2 % [79,7; 93,5] | 1 | 0 |
| Bild 1 | 75/85 = 88,2 % [79,7; 93,5] | 0 | 0 |
| Bild 2 | 77/85 = 90,6 % [82,5; 95,2] | 0 | 0 |
| Automat, Bild 0 | 70/85 = 82,4 % | 1 | 0 |

Bei je einer Freigabe sagt 0 falsch fast nichts über die Fehlerrate. Die Grenzen sind an der Simulation gemessen, die reale `SICHER`-Quote liegt bei 0 bis 1 von 85.

**Laufzeit:** Die Messläufe entstanden unter Fremdlast: Median 160 bis 209 ms, Maximum 312 ms, nicht vergleichbar mit Runde 3 (88 bis 89 ms). Wiederholung Bild 0 bei geringerer Last: 127 / 161 / 170 ms (Median / P95 / Maximum), `results.jsonl` bytegleich. Wechselnder A/B-Lauf im selben Prozess: Das Faktorraster kostet rund 7 ms je Platzierung (Zonenprüfung 2,7 auf 9,8 ms, drei Kameras 89,1 auf 96,2 ms). Diese Werte stammen von synthetischen Bildern. Eine Messung ohne Last steht aus.
