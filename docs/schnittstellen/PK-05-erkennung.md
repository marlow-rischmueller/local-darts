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
- **Dokumentierte Grenze (Review 3):** Zwei Darts, die innerhalb eines Ruheintervalls (`settle_s` = 0,3 s) gleichzeitig landen, sich dabei in allen drei Kameras so überlagern, dass kein Restpixel- oder Zweitstrukturmerkmal anschlägt, und deren Spitzen wenige Millimeter auseinanderliegen, können zu einer sicheren Zwischenposition verschmelzen (Beispiel: Spitzen (48,06; 67,28) und (55,13; 69,66), Ergebnis SICHER bei (51,6; 69,9), Streuung 2,9 mm). Im Spiel ist das praktisch ausgeschlossen, weil der Automat jeden Dart gegen das Bild davor auswertet. Folge: Eine Zwischenposition ist möglich, die Korrektur des Darts bleibt jederzeit möglich. Es gibt dafür keine weitere Heuristik.

## Teil c: Achsenschnitt (06.11.2026, E-18)
Anlass: Im Replay stimmen die Achsen der drei Kameras median auf 0,64 bis 1,38 mm überein, die gemeldeten Endpunkte streuen dagegen median 15 mm (`docs/m3/PK-10-linsenmodell-analyse.md`). Die Achse enthält den Eintrittspunkt auch dann, wenn die Spitze aus der Maske fällt; der sichtbare Endpunkt liegt außerdem über der Ebene und erzeugt Parallaxe.

**Maske (`observe_camera`):** Nach dem Achsfit der größten Komponente zählen auch abgetrennte Vordergrundpixel in einem schmalen Band um die verlängerte Achse zur Struktur, wenn sie boardseitig liegen. So fällt eine dünne, abgetrennte Spitze nicht weg. Ein einzelnes Rest- oder Schattenpixel darf den Endpunkt nicht verschieben; Endpunkte werden robust bestimmt (Quantil oder Mindestbelegung statt Extremwert).

**Fusion (`fuse`):**
- Position ist der Kleinste-Quadrate-Schnitt aller gültigen Achsen in der Board-Ebene, nicht ein Endpunktmittel.
- `SICHER` verlangt wie E-10 drei Kameras und mindestens 4 mm Drahtabstand. Maß für „innerhalb 3 mm“ ist künftig der größte Querabstand der Achsen zum gemeinsamen Schnitt (`axis_residual_mm`, Standard 3,0). Die Strenge sinkt dadurch nicht: Der Endpunkt jeder Kamera bleibt Plausibilitätsprüfung. Der Schnitt muss in Spitzenrichtung vor dem Flight-Ende liegen, und der Abstand zum boardseitigen Endpunkt darf `max_tip_gap_mm` nicht überschreiten (Standard 40, begründet aus der Länge von Spitze und Schaft, im Replay prüfen).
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
- **Synthetik, zwei gleichzeitig neue Darts:** Zufallssweep aus zwei Läufen mit 8 bis 70 mm Abstand: 5 von 650 Paaren `SICHER`, davon 4 mehr als 4 mm neben beiden Darts (bis 14,4 mm, ein Fall mit 46,9 mm Dartabstand). Das geht über die Grenze aus Review 3 hinaus. Im Spiel wertet der Automat jeden Dart gegen das Bild davor aus, darum bleibt es eine dokumentierte Grenze ohne weitere Heuristik.
- Die Fälle `endpunkt` mit kleinem Restfehler (zwei Aufnahmen, Gap 63,3 und 94,8 mm) passen nicht zu `max_tip_gap_mm`. Sie bleiben `UNSICHER`; die Maskenursache ist nicht untersucht.
- `DetectionMachine._agreeing_tips` vertauscht Enden weiter nach Endpunktnähe, bevor `fuse` läuft. Vertauscht es ein richtiges Ende, greift die Flight-Regel und das Ergebnis wird `UNSICHER`. Das wirkt nur in die sichere Richtung, senkt aber möglicherweise die Quote; die Replay-Zahlen oben laufen ohne Automat.
