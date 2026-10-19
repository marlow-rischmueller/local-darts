# M1a – Minimale Aufnahme- und Replay-Grundlage (Arbeitsstand)

**Stand:** 18.10.2026, ergänzt 19.10.2026 (Windows-Prüfpunkte W-3/W-4, §15; **erster echter Kameratest mit einer OV9732 auf dem Windows-Haupt-PC, §16; DSHOW-Korrektur und erneuter Kameratest, §17**) · **Status:** Schritt 1 (synthetische Quelle, Recorder, Replay, Tests) geprüft und freigegeben; **Schritt 2 umgesetzt** (Live-Quelle, Kommandozeile, Pufferung, PNG-Messung; §7–§11). **M1a ist abgeschlossen und am 19.10.2026 vom Projektinhaber fachlich abgenommen** (§18): Abnahmekriterien §4, bekannte Einschränkungen §18.3, Übertrag offener Punkte §18.4. *(Vermerke „nicht abgenommen“ in §3–§17 sind historische Zwischenstände.)* **Plattform:** macOS und (seit 19.10.2026) Windows-Haupt-PC automatisiert getestet (§13), **ohne echte Kamera** (MacBook-Kamera bewusst nicht freigegeben). **Umgebungswechsel:** Die Entwicklung geht auf dem **Windows-Haupt-PC** weiter (nicht der Dell, siehe [`../07-umgebungen.md`](../07-umgebungen.md)). Übergabestand in §12, Anleitung in [`windows-handover.md`](windows-handover.md). **Python-Basis:** seit 19.10.2026 **Python 3.13** (ADR-0004; auf dem Haupt-PC umgestellt und getestet, §14; Dell und MacBook noch nicht). Die Testläufe in §3–§13 sind historisch mit Python 3.11 entstanden. **Kein Commit** durch Claude Code; Prüfung und Commit durch den Nutzer.

Grundlagen: Plan [`../m0/06-m1a-aufnahme-replay-plan.md`](../m0/06-m1a-aufnahme-replay-plan.md), Format [`../formats/recording-v1.md`](../formats/recording-v1.md), Python/Abhängigkeiten [`../adr/ADR-0003-python-3-11-und-abhaengigkeiten.md`](../adr/ADR-0003-python-3-11-und-abhaengigkeiten.md), Bedienung [`../../vision/README.md`](../../vision/README.md).

## 1. Ziel, Umfang und Abgrenzung von Schritt 1
| Enthalten | Nicht enthalten (bewusst) |
|---|---|
| Python-Projektstruktur `vision/` mit gepinnten Abhängigkeiten | Live-Kameraquelle (OpenCV `VideoCapture`) |
| Formatspezifikation v1 (`docs/formats/recording-v1.md`) | Kommandozeile, Datenstamm-Umgebungsvariable |
| Schnittstelle `FrameSource`, Datentypen `Frame`, `CameraInfo`, `Clock` | verlustbehaftete Diagnosespeicherung (MJPEG/AVI), O-20 |
| `SyntheticSource` (reproduzierbare Bilder und Zeitstempel, Jitter, Versatz, Frame-Verlust) | `annotations.json` (annotierte Ereignisse) |
| `Recorder`/`record()` (PNG, verlustfrei, atomar, absturzfest) | Erkennung, Kalibrierung, Spiel-Engine, UI |
| `ReplaySource` (vollständige Prüfung, Wiedergabe, Frame-Sätze) | M1b (Hardware), M2 (ThrowVision) |
| `group_by_time`/`FrameSet` (zeitbasierte Zuordnung mit sichtbarer Abweichung) | |
| 143 automatisierte Tests ohne Kamera | |

Architekturgrenzen: drei kleine Kernmodule (Quelle, Recorder, Replay) plus Formathilfen und Synchronisation. Keine Plugin-Mechanik, keine Hintergrunddienste, keine Threads in Schritt 1, keine Netzwerkzugriffe zur Laufzeit. Abhängigkeiten: nur `numpy`, `opencv-python` und die Standardbibliothek, für Tests `pytest`.

## 2. Wichtige Entwurfsentscheidungen (klein, technisch)
1. **Ein Verzeichnis je Sitzung aus JSON, CSV und PNG** statt eines eigenen Containerformats. Je Kamera ein Unterverzeichnis mit `frames.csv`.
2. **Fehlende Frames sind explizite Zeilen** (`status = missing`, keine Datei). Bildnummern sind je Kamera lückenlos; eine Lücke im Index gilt als Beschädigung, nicht als Frame-Verlust.
3. **Sitzungsuhr `perf_counter_ns`** statt `monotonic_ns` (Windows-Auflösung unter Python 3.11, siehe Format §7).
4. **Zeitbasierte Zuordnung ohne Referenzkamera:** Jeder Frame gehört zu genau einem Satz; fehlende Kameras und die zeitliche Streuung werden ausgewiesen. Eine Zuordnung über Bildnummern ist bewusst nicht vorgesehen.
5. **Strikte Leser:** Jede Abweichung erzeugt einen Fehler mit Ortsangabe. Es wird nichts stillschweigend repariert. Abgestürzte Sitzungen lassen sich nur mit `allow_incomplete=True` lesen.
6. **Bilder in Python lesen und schreiben, in OpenCV nur kodieren** (`imencode`/`imdecode`), weil `cv2.imread`/`cv2.imwrite` unter Windows keine Nicht-ASCII-Pfade verarbeiten.
7. **Keine personenbezogenen Metadaten:** kein Hostname, kein Benutzername, keine absoluten Pfade.

## 3. Ausgeführte Tests und Ergebnisse
**Umgebung:** MacBook, macOS 26.6 (Darwin 25.6.0, arm64), Python 3.11.17 (Homebrew), numpy 2.4.6, opencv-python 4.14.0.94, pytest 9.1.1, isolierte `vision/.venv`.
**Befehl:** `cd vision && .venv/bin/python -m pytest` · **Ergebnis:** `143 passed` (Laufzeit ≈ 3–5 s). Zusätzlich mit `-W error` (Warnungen als Fehler): `143 passed`.

| Testdatei | Prüft (Auswahl) |
|---|---|
| `test_roundtrip.py` | Aufnahme und Replay mit 1 Kamera und mit 3 Kameras (mit Jitter und Versatz); Bildreihenfolge = Zeitreihenfolge; bitgenaue PNG-Erhaltung (Farbe und Graustufen, Extremwerte, Kompressionsstufen 0 und 9); Replay entspricht exakt den ursprünglichen synthetischen Frames (`expected_image`, Marker); Zeitstempel und `t_rel_ns`; vollständige Metadaten; wiederholbares Replay; erneutes Aufnehmen eines Replays ergibt identische Daten; `max_frames` |
| `test_missing_frames.py` | Frame-Verlust wird als `missing` gespeichert und wiedergegeben (kein Bild, keine Datei, Zähler); Frame-Sätze markieren fehlende Kameras ohne Ersatz; Kamera außerhalb der Toleranz wird nicht kombiniert; große Toleranz zeigt den Versatz in `skew_ns`/`offset_ns` |
| `test_corrupt_data.py` | fehlende oder abgeschnittene `session.json`; unbekannte Formatversion; fehlende Pflichtfelder; ungültige Typen und Werte; fehlende oder abgeschnittene Indexdatei; Indexlücke; unvollständige letzte Zeile; Kopfzeile, Spalten, Ganzzahlen, Status, `t_rel`-Inkonsistenz, rückwärts laufende Zeit, Datei im falschen Verzeichnis; fehlende, abgeschnittene, leere, verfälschte (1 Byte) oder falsch dimensionierte PNGs; Absturzsituation (`status = recording` + halbe Zeile) nur mit `allow_incomplete` lesbar |
| `test_paths.py` | ausschließlich relative Pfade in `session.json` und Index; keine Pfade des Testrechners in den Metadaten; Sitzungsverzeichnis enthält genau die referenzierten Dateien; verschobene Aufnahme bleibt lesbar; Datenstamm mit Umlauten und Leerzeichen; 18 unsichere Pfadformen (Unix, Windows, UNC, `..`, Backslash, `:` …) werden abgelehnt; Kamera- und Sitzungs-IDs inkl. reservierter Windows-Namen |
| `test_recorder.py` | Statuswechsel `recording → complete`; nie überschreiben; ungültige Frames (Kamera, Nummer, Zeit, Form, Datentyp, Status); Fehler während der Aufnahme → `aborted`, Daten bleiben lesbar; keine `.tmp`-Reste; Konfigurationsprüfung; Format der Sitzungs-ID; `PerfCounterClock` monoton |
| `test_sync.py` | Gruppierung: synchron, außerhalb der Toleranz, jedes Element genau einmal, Wahl des nächsten Frames bei Toleranz < halbe Periode, Eingabeprüfung, `FrameSet`-Eigenschaften |
| `test_synthetic.py` | Determinismus (gleicher Seed → identisch), Zeitstempelmodell, Marker, Frame-Verlust, Uhr, Parameterprüfung |

**Gegenprobe der Testwirksamkeit (Mutationstest, manuell, auf einer temporären Kopie außerhalb des Repositorys):** Sieben absichtlich eingebaute Fehler wurden geprüft. Sechs davon erkennen die Tests:
- verlustbehaftete Speicherung (JPEG statt PNG),
- abgeschaltete Lückenprüfung,
- Kamera- statt Zeitreihenfolge,
- ignorierte Toleranz,
- falsches `t_rel`,
- ersetzte fehlende Frames.

Der siebte Fehler (abgeschaltete Vorprüfung absoluter Pfade) verändert das Verhalten nicht, weil die Zeichenprüfung je Pfadbestandteil dieselben Fälle abweist. Es ist eine gleichwertige Mutation, keine Testlücke.

**Nicht getestet:** Windows; echte Kameras; Schreibdurchsatz und Dateigrößen bei 720p; Langzeitaufnahmen; Stromausfall (nur der Absturzzustand wurde nachgestellt).

## 4. Abnahmekriterien M1a (Plan §7) – Stand bei Abnahme am 19.10.2026 (§18)
| # | Kriterium | Stand |
|---|---|---|
| 1 | Formatbeschreibung v1 dokumentiert | **erfüllt** (`docs/formats/recording-v1.md`, in Schritt 2 um optionale Felder §3a ergänzt) |
| 2 | Automatisierte Tests grün auf macOS; Windows offen kennzeichnen | **macOS erfüllt** (258/258, §9, bestätigt §12); **Windows-Haupt-PC erfüllt** (260/260 nach Korrektur eines Testfehlers, §13; bei Abnahme **288/288** unter Python 3.13.16, auch mit `-W error`, §17.3). Dell steht aus (M1b) |
| 3 | Live-Aufnahme mit mindestens einer Kamera ~~auf macOS~~ **auf dem Windows-Haupt-PC** *(geändert 18.10.2026, Nutzervorgabe D-9: MacBook-Kamera bewusst nicht freigegeben)*, Replay mit identischer Reihenfolge und identischen Zeitstempeln | **erfüllt und abgenommen 19.10.2026** (§16, §17, §18; zusätzlich manuell: echtes Strg+C mit Kamera und `replay --show`, §18.1): nach der DSHOW-Korrektur je eine 3-s-Aufnahme mit einer OV9732 über DSHOW (MJPG, 28,9 fps) und MSMF (30,6 fps), `verify` gültig, `replay` Prüfsumme identisch. **Einschränkungen:** MSMF liefert bitgleiche Bildwiederholungen mit ungeklärter Ursache (§17.4); PNG-Speicherung einfädig < 30 Bilder/s (§17.6) |
| 4 | Keine fest codierten OS-Pfade; keine Aufnahmedaten im Repository | **erfüllt** (Datenstamm über `--data-dir`/`LOCALDARTS_DATA_DIR`, kein Standardpfad; Datenstamm im Git-Repository wird abgelehnt; Tests schreiben nur in pytest-Temp-Verzeichnisse; `.gitignore` deckt `data/`, `recordings/`, `captures/` und `.venv/` ab) |
| 5 | Abhängigkeiten mit Lizenzen dokumentiert; Bedienung beschrieben | **erfüllt**: keine neuen Abhängigkeiten (Lizenzen in ADR-0003); Bedienung mit vier Befehlen in `vision/README.md` |

## 5. Grenzen und bekannte Einschränkungen
*(Schritt 1; aktualisiert nach Schritt 2. Neue Grenzen von Schritt 2 in §11.)*
- **Recorder ist einfädig** und kodiert PNG synchron im Hauptthread. Die Live-Quelle liest davon unabhängig in eigenen Threads; ein zu langsamer Recorder führt aber bei längeren Aufnahmen zu sichtbar gezählten Verlusten (`buffer_full`). Messwerte auf dem MacBook in §10/§10a. Für den i3-10100 ist **nichts gemessen**. Das ist der Kern der offenen Frage O-20.
- **Zeitstempel = Abholzeitpunkt** in Python, nicht der Belichtungszeitpunkt. Puffer-Latenzen je Kamera sind unbekannt (M1b).
- **Frames vor Sitzungsbeginn** lehnt der Recorder ab. Eine Live-Aufnahmeschleife muss solche Frames vorher verwerfen.
- **Dauerhaftigkeit:** `fsync` nur beim Schließen. Bei Stromausfall können die letzten Indexzeilen fehlen. Die Daten bleiben aber konsistent und sind mit `allow_incomplete` lesbar.
- **Windows-spezifische Punkte ungeprüft:**
  - `os.replace` bei Dateisperren (z. B. Virenscanner),
  - Pfadlängen > 260 Zeichen bei tief verschachteltem Datenstamm,
  - Python-Patchversion 3.11.9 vs. 3.11.17,
  - Auflösung von `perf_counter`.
- **Gruppierung** lädt alle Indexeinträge in den Speicher. Für das Replay ist das unkritisch (nur Zeitstempel, keine Bilder); für eine Live-Verarbeitung wäre eine Streaming-Variante nötig.
- **Git-Commit in den Metadaten** nur, wenn `git` verfügbar ist und aus einem Checkout gestartet wird; sonst `git: null`. `dirty` zählt auch unversionierte, nicht ignorierte Dateien.
- **Python 3.11 endet am 31.10.2027**; numpy 2.5 unterstützt 3.11 bereits nicht mehr (ADR-0003, R-23). *→ 19.10.2026: Wechsel auf Python 3.13 (ADR-0004, §14).*

## 6. Offene Aufgaben nach Schritt 1 (Vorschlag aus Schritt 1, Stand nach Schritt 2)
Die Punkte 1–4 sind in Schritt 2 umgesetzt (§7–§10). Abweichungen vom Vorschlag: Die Kommandozeile heißt `python -m localdarts_vision …` (wie im Auftrag), nicht `python -m localdarts_vision.recording …`. Die Live-Vorschau bei `record` entfällt; ein Vorschaufenster gibt es nur bei `replay --show`.
1. **`LiveSource`** auf Basis von OpenCV `VideoCapture`:
   - ein Lesethread je Kamera, `PerfCounterClock`,
   - angeforderte vs. tatsächliche Parameter (Auflösung, FPS, FourCC, Backend AVFoundation/MSMF/DSHOW),
   - Lesefehler als `missing`,
   - Ausgabe in Zeitreihenfolge.
2. **Minimale Kommandozeile** (`python -m localdarts_vision.recording …`):
   - `record` (Datenstamm, Kamera-Zuordnung `cam_a=0`, Dauer, Zweck),
   - `info`/`verify` (Sitzung prüfen, Kennzahlen ausgeben),
   - `replay` (optional mit einfachem Vorschaufenster),
   - Namen der Umgebungsvariable für den Datenstamm festlegen (Vorschlag: `LOCALDARTS_DATA_DIR`).
3. ~~**Manuelle Live-Probe auf macOS** mit der MacBook-Kamera~~ – entfällt: MacBook-Kamera bewusst nicht freigegeben (D-9). Die Live-Probe (Abnahmekriterium 3) erfolgt auf dem Windows-Haupt-PC.
4. **Kurze Messung zu O-20:**
   - PNG-Schreibrate und -größe bei 720p mit synthetischen und echten Bildern auf dem MacBook (indikativ),
   - Entscheidung, ob in M1a zusätzlich eine `diagnostic`-Variante (MJPEG/AVI) nötig ist oder ob das bis zu den M1b-Messungen am Dell warten kann.
5. **Testlauf auf dem Windows-Haupt-PC** mit Protokoll (pytest-Kopfzeile); Anleitung `windows-handover.md`.
6. Optional: Format für `annotations.json`, sobald der erste reale Datensatz geplant wird.
7. Repo-Konfiguration: Die in M0 empfohlene `.gitattributes` ist angelegt (einheitliche Zeilenenden). Beim ersten Commit prüfen, ob die Einstellungen passen.

---

## 7. Schritt 2: Umfang und Abgrenzung
| Enthalten | Nicht enthalten (bewusst) |
|---|---|
| `LiveSource` + `CameraSpec` (`recording/live.py`): 1–3 Kameras (technisch beliebig viele), ein Lesethread je Kamera, begrenzter Puffer, sichtbare Verluste, definierte Fehlerzustände | Geräteliste/Gerätenamen, stabile Zuordnung über USB-Merkmale (M1b) |
| Angefordert vs. gemeldet vs. tatsächlich (Größe des ersten Bildes); Backend; Zeitstempel = Übernahmezeitpunkt | Live-Vorschau während der Aufnahme |
| Recorder: optionale Prüfsumme je Kamera (`sequence_digest`) und Erfassungsstatistik (`capture`) beim Schließen | parallele PNG-Kodierung, MJPEG-/Diagnosespeicherung (O-20, Entscheidung offen) |
| `verify_session()` (`recording/verify.py`): vollständige Prüfung inkl. aller Bilder, Prüfsumme, Zähler, unerwarteter Dateien | Formatversion 2 (nicht nötig, §3a ist rückwärtskompatibel) |
| Kommandozeile (`cli.py`, argparse): `record`, `info`, `verify`, `replay`; Datenstamm `--data-dir` > `LOCALDARTS_DATA_DIR`; Strg+C geordnet | Installation als Paket (kein Build-Schritt, ADR-0003; Aufruf mit `PYTHONPATH=src`) |
| PNG-Schreibtest `vision/tools/bench_png.py` | Messungen auf Windows/Dell (M1b) |
| `pyproject.toml`: `requires-python = ">=3.11,<3.12"` | Änderungen an gepinnten Paketversionen |

**Keine neuen Abhängigkeiten:** nur Standardbibliothek (`argparse`, `threading`, `hashlib`, `signal`), `numpy`, `opencv-python`. Kompatibilität der Pins mit `>=3.11,<3.12` geprüft (Requires-Python laut installierten Paketmetadaten: numpy 2.4.6 `>=3.11`, opencv-python 4.14.0.94 `>=3.6`, pytest 9.1.1 `>=3.10`, iniconfig/pluggy `>=3.10`, packaging/pygments `>=3.9`).

## 8. Schritt 2: Entwurfsentscheidungen (klein, technisch)
1. **Gemeinsamer begrenzter Puffer statt einer Warteschlange je Kamera.** Zeitstempel und Einreihen geschehen unter derselben Sperre. Die Ausgabe ist dadurch ohne Zusammenführungslogik über alle Kameras zeitlich sortiert. Das erfüllt den `FrameSource`-Vertrag.
2. **Zwei Grenzen:** `buffer_frames` (Bilder, also Speicher; Standard 60 ≈ 166 MB bei 720p) und `max_pending` (Einträge inkl. fehlender Frames, Standard `buffer_frames + 1024`).
   - Ist der Puffer voll, wird das neue Bild verworfen und als `missing` mit Zeitstempel gespeichert (`buffer_full`).
   - Läuft auch `max_pending` über, liest der Verbraucher nicht mehr; die Erfassung endet dann mit Fehler.
   - Ein altes Bild wird nie wiederverwendet.
3. **Ursachen nur als Zähler.** In `frames.csv` gibt es weiterhin nur `ok`/`missing` (Format v1). Die Ursachen `read_failed`, `invalid_frame` und `buffer_full` stehen je Kamera in `capture.cameras[].delivered`. Eine Ursache je Zeile hätte Format v2 erfordert.
4. **Lesethreads starten erst mit dem ersten `read()`.** So liegen alle Frames nach dem Sitzungsbeginn des Recorders (`t0`), und `record()` funktioniert unverändert. Ein Probebild beim Öffnen bestimmt die tatsächliche Bildgröße und wird nicht gespeichert.
5. **Definierte Fehlerzustände:** 30 aufeinanderfolgende Lesefehler, 5 s ohne Leseergebnis einer Kamera, Pufferüberlauf.
   - Alle bereits gepufferten Frames werden noch ausgeliefert und gespeichert.
   - Danach endet die Quelle mit `LiveSourceError`, und der Recorder schließt mit `status = aborted`.
6. **Freigabe genau einmal und nie parallel zu `read()`:**
   - Der Lesethread gibt seine Kamera selbst frei (`finally`).
   - Nie gestartete Kameras gibt `close()` frei.
   - Hängt ein Thread, wird das gemeldet (`reader_stuck`), und die Freigabe folgt, sobald `read()` zurückkehrt.
7. **Strg+C in der CLI:** Das erste Signal setzt nur ein Flag. Die Schleife beendet daraufhin geordnet, die Sitzung ist `complete` mit Stopgrund `interrupted`. Das zweite Signal löst den normalen `KeyboardInterrupt` aus, die Sitzung ist `aborted` (Exit-Code 130). So wird nie mitten in einem Schreibvorgang unterbrochen und danach weitergeschrieben.
8. **Prüfsumme je Kamera statt global:** Die Verschränkung bei gleichen Zeitstempeln ist nicht eindeutig. Die Prüfsumme kostet ≈ 1,3–1,5 ms je 720p-Bild (gemessen, §10a) und ist in der CLI standardmäßig an.
9. **Datenstamm:** `--data-dir` vor `LOCALDARTS_DATA_DIR`, sonst Abbruch mit Meldung, kein Standardpfad. Liegt der Datenstamm in einem Git-Repository, wird er abgelehnt (`--allow-inside-git` als bewusste Ausnahme).
10. **Parameterreihenfolge beim Anfordern:** FourCC → Breite/Höhe → FPS. Manche Backends wechseln den Modus erst mit dem Format [Annahme, in M1b auf Windows prüfen]. *→ 19.10.2026 mit OV9732 auf dem Haupt-PC widerlegt für DSHOW: Das spätere Setzen der Größe setzt dort das Format auf YUY2 zurück; MJPG bleibt nur, wenn FourCC zuletzt gesetzt wird (§16.4). **Seit 19.10.2026 korrigiert (§17): DSHOW Größe → FPS → FourCC; alle anderen Backends unverändert FourCC → Größe → FPS** (dort weiterhin Annahme).*

## 9. Schritt 2: Tests
**Umgebung:** wie §3 (MacBook Pro M1 Pro, macOS 26.6, Python 3.11.17, numpy 2.4.6, opencv-python 4.14.0.94, pytest 9.1.1).
**Befehl:** `cd vision && .venv/bin/python -m pytest` · **Ergebnis:** `258 passed` (143 bisherige + 115 neue; ≈ 7 s), mit `-W error` ebenfalls `258 passed`. Die Thread- und CLI-Tests liefen zusätzlich 40-mal hintereinander ohne Fehler (nach Behebung des unten genannten Wettlaufs).

| Testdatei | Prüft (Auswahl) |
|---|---|
| `test_live.py` (53) | Konfigurationsprüfung (`CameraSpec`, `LiveSource`); logische ID ≠ Gerät; Reihenfolge und Werte von `set()`; angefordert/gemeldet/tatsächlich, bei Abweichung zählt das Bild; Graustufen; FourCC-Dekodierung; fehlende Kamera, Fehler bei zweiter Kamera (erste wird freigegeben), kein Probebild, nicht unterstütztes Format; neue Bilder je Frame, lückenlose Nummern, Sitzungsuhr; Start erst mit `read()`; drei parallele Lesethreads, zeitlich sortierte Ausgabe; Lesefehler und ungültige Bilder als `missing` ohne Ersatzbild; Abbruch nach aufeinanderfolgenden Lesefehlern; Ausnahme im Lesethread; hängende Kamera (Erkennung, Freigabe erst nach Rückkehr); Dauer, Framezahl, `stop()`, `stop()` vor Start; `close()` während des Laufs (Threads beendet, Freigabe genau einmal, verworfene Frames gezählt); voller Puffer (Spitze ≤ Grenze, Verluste sichtbar); Pufferüberlauf → Fehler; Stopgrund bei gleichzeitig endenden Threads; Live → Recorder → Replay identisch inkl. Prüfsumme; Fehler → `aborted` mit Statistik; Strg+C über die API → `aborted`, Kamera freigegeben, Daten gültig |
| `test_cli.py` (45) | Kameraangaben; Vorrang `--data-dir` vor Umgebungsvariable; fehlender Datenstamm; Schutz vor Datenstamm im Git-Repository; ungültige Argumente/Werte (Exit-Code 2); `record` mit 3 simulierten Kameras inkl. Ausgabe der Parameter und anschließendem `verify`; `--no-digest`; fehlende Kamera (keine Sitzung angelegt); Kameraausfall → `aborted`, lesbar; erstes Strg+C → geordnet `complete`/`interrupted`, Signal-Handler wiederhergestellt; zweites Strg+C → 130/`aborted`; `info` (Text, `--json`, Sitzungs-ID über Umgebungsvariable, unlesbare Sitzung); `verify` (gültig, abgeschnittenes PNG, manipulierte Zähler, unvollständige Sitzung); `replay` (Zählung, `--list` in Zeitreihenfolge, Frame-Sätze, Prüfsumme identisch, veränderter Zeitstempel erkannt, beschädigtes Bild, ungültige Optionen); `python -m localdarts_vision --help` als Subprozess |
| `test_verify.py` (17) | Prüfsumme gespeichert und gleich der Quelle; standardmäßig aus, ältere Sitzungen gültig; Prüfsumme hängt von Reihenfolge, Zeit, Status und Pixeln ab; vertauschte Bilder; alle Bildfehler gesammelt; Formatfehler; unerwartete Dateien/Verzeichnisse, `.DS_Store` nur Warnung; Reste eines Abbruchs nur Warnung; unvollständige Sitzung nur mit Flag; Zähler gegen Index; ungültige optionale Felder; verschobene Aufnahme (Pfad mit Umlaut) |

**Beim Testen gefundener und behobener Fehler:** Erreichten mehrere Kameras ihr Framelimit fast gleichzeitig, konnte der Stopgrund verloren gehen. Er wurde dann fälschlich als `closed` gespeichert (in 4 von 40 Läufen). Jetzt setzt ihn der zuletzt endende Thread unter der Sperre. Regressionstest: `test_stop_reason_is_reliable_when_cameras_finish_simultaneously`.

## 10. Schritt 2: Kameratest MacBook (indikativ, kein Windows-Nachweis)
**Stand:** **entfällt auf macOS.** Der erste Versuch (`record -c cam_a=0 --duration 2`) wurde von macOS mangels Kameraberechtigung abgelehnt (`OpenCV: not authorized to capture video (status 0), requesting...`). Die Fehlerbehandlung hat dabei wie vorgesehen funktioniert: verständliche Meldung mit Hinweis auf die Systemeinstellungen, Exit-Code 1, Kamera freigegeben, kein Sitzungsverzeichnis angelegt.

**Nutzerentscheidung 18.10.2026 (D-9):** Der Zugriff auf die MacBook-Kamera wird **bewusst nicht** freigegeben und soll **nicht erneut angefragt** werden. Auf macOS finden keine Kameratests statt. Der erste echte Kameratest erfolgt auf dem Windows-Haupt-PC (`windows-handover.md` H/I).

## 10a. Schritt 2: PNG-Schreibtest
**Befehl:** `cd vision && PYTHONPATH=src .venv/bin/python tools/bench_png.py --frames 60 --levels 0,1,3,6 --threads 1,2` · **Rechner:** MacBook Pro, Apple M1 Pro (10 Kerne), 16 GB RAM, interne SSD, macOS 26.6, Python 3.11.17, OpenCV 4.14.0 · **Je Messung:** 60 Bilder 1280 × 720 × 3 (BGR), Kodierung (`cv2.imencode`) und atomares Schreiben wie im Recorder; 10 verschiedene Bilder je Inhalt, zyklisch. CPU-Kerne = Prozess-CPU-Zeit / Wanduhrzeit.

**Synthetische Bilder** (nicht repräsentativ für echte Kamerabilder):
| Inhalt | Stufe | Threads | Bilder/s | ms/Bild | CPU-Kerne | MB/Bild | MB/s |
|---|---|---|---|---|---|---|---|
| Rauschen (ungünstigster Fall) | 0 | 1 | 60,5 | 16,5 | 0,99 | 2,77 | 167,5 |
| | 1 | 1 | 16,4 | 61,1 | 1,0 | 2,77 | 45,3 |
| | 3 | 1 | 16,3 | 61,2 | 1,0 | 2,77 | 45,3 |
| | 3 | 2 | 32,0 | 31,3 | 1,99 | 2,77 | 88,6 |
| | 6 | 1 | 14,9 | 66,9 | 1,0 | 2,77 | 41,4 |
| Verlauf + Rauschen σ ≈ 2 | 0 | 1 | 63,5 | 15,8 | 1,0 | 2,77 | 175,9 |
| | 1 | 1 | 26,5 | 37,8 | 1,0 | 1,43 | 37,9 |
| | 1 | 2 | 51,8 | 19,3 | 1,99 | 1,43 | 74,2 |
| | 3 | 1 | 12,7 | 79,0 | 1,0 | 1,38 | 17,4 |
| | 3 | 2 | 24,8 | 40,3 | 2,0 | 1,38 | 34,1 |
| | 6 | 1 | 4,7 | 214,8 | 1,0 | 1,33 | 6,2 |
| einfarbig (günstigster Fall) | 3 | 1 | 76,2 | 13,1 | 1,0 | 0,014 | 1,0 |

Prüfsumme (SHA-256) je 720p-Bild: 1,3–1,5 ms.

**Echte Kamerabilder:** ausstehend. Es gibt noch keine echte Aufnahme (§10). Die Messung mit `--session` erfolgt zuerst auf dem Windows-Haupt-PC (indikativ, nicht für den Dell) und verbindlich in M1b auf dem Dell.

**Einordnung (nur für dieses MacBook):**
- Ein Kodier-Thread mit Stufe 3 schafft bei nicht flachen Bildern nur ≈ 13–16 Bilder/s, also **weniger als 30 fps für eine einzige Kamera**. Bei Aufnahmen, die länger sind, als der Puffer überbrücken kann (60 Bilder ≈ 2 s bei 30 fps), entstehen sichtbare Verluste (`buffer_full`). Echte Kamerabilder liegen in der Komprimierbarkeit vermutlich zwischen „Verlauf“ und „Rauschen“ [Annahme, wird mit §10 gemessen].
- Stufe 1 ist bei glatten Inhalten ≈ 2× schneller als Stufe 3 bei kaum größeren Dateien. Bei Rauschen bringt sie nichts.
- Stufe 0 (unkomprimiert) schafft ≈ 60 Bilder/s, erzeugt aber 2,77 MB je Bild: ≈ 83 MB/s je Kamera, ≈ 250 MB/s für 3 × 30 fps.
- Zwei Threads verdoppeln den Durchsatz nahezu (OpenCV gibt den GIL frei). Parallele Kodierung wäre also eine wirksame, kleine Recorder-Erweiterung.
- **Keine Hochrechnung auf den Dell:** Der i3-10100 (4 Kerne/8 Threads) ist ein anderer Prozessor mit anderer Plattform und anderem Datenträger. Ob und mit welcher Stufe und Threadzahl 3 × 720p × 30 fps als PNG möglich sind, kann nur eine Messung in M1b zeigen (`tools/bench_png.py` ist dafür vorbereitet).

## 11. Schritt 2: Grenzen, offene Probleme, Vorschläge (Freigabe erforderlich)
**Grenzen**
- **PNG-Durchsatz** reicht auf dem MacBook mit einem Thread nicht für dauerhafte 30 fps bei 720p (§10a). Verluste werden gezählt, nicht verhindert.
- **Aufruf mit `PYTHONPATH=src`**, weil es keinen Installationsschritt gibt. Eine Alternative wäre `pip install -e .` mit Build-Backend; das ist eine Änderung an ADR-0003 und bräuchte eine Freigabe.
- **Kameraauswahl nur über den Index**, ohne Geräteliste und ohne Gerätenamen. Die Reihenfolge kann sich nach Neustart oder Umstecken ändern.
- **Gleiche angeforderte Parameter für alle Kameras** einer Aufnahme.
- **Ursache je fehlendem Frame** nur als Summe in `capture`, nicht je Zeile (Format v1).
- **Zeitstempel = Übernahmezeitpunkt.** Treiberpuffer sind unbekannt; der erste Frame nach dem Start kann ein älteres, gepuffertes Bild sein.
- **Hängende Lesethreads** (Treiber blockiert in `read()`) werden erkannt und gemeldet, lassen sich aber nicht abbrechen. Die Kamera gibt der Thread erst frei, wenn `read()` zurückkehrt. Endet der Prozess vorher, gibt das Betriebssystem das Gerät frei.
- `replay --show` wurde nur über die Tests ohne Fenster geprüft; das Fenster selbst ist ungetestet (auch unter Windows).
- Windows, die Backends MSMF/DSHOW und die OV9732 sind ungetestet. Bisher gab es überhaupt keine Aufnahme mit einer echten Kamera (§10).

**Vorschläge (je Freigabe nötig)**
1. **O-20 / R-24 entscheiden**, sobald Messungen am Dell vorliegen (M1b). Mögliche Optionen, auch kombinierbar:
   - (a) parallele PNG-Kodierung im Recorder (kleine Änderung, ≈ 2× je zusätzlichem Kern auf dem MacBook gemessen),
   - (b) niedrigere Stufe (1) bzw. Stufe 0 bei schnellem Datenträger,
   - (c) verlustbehaftete Diagnosespeicherung bzw. MJPEG-Durchreichung für lange Mitschnitte, PNG nur für kurze Referenzclips.

   Empfehlung: (a) als kleiner nächster Schritt; über (c) erst nach den Messungen in M1b entscheiden.
2. Optional: Befehl zur Geräteerkennung (Indizes 0…N probeweise öffnen), sinnvoll erst mit den OV9732 in M1b.
3. Windows-Testlauf nach der Anleitung in `windows-handover.md` (Haupt-PC).

---

## 12. Übergabestand MacBook → Windows-Haupt-PC (18.10.2026)
Letzter Arbeitsschritt auf dem MacBook. Es wurden keine Funktionen geändert, nur Dokumentation. Umgebungen: [`../07-umgebungen.md`](../07-umgebungen.md); Anleitung und Arbeitsauftrag: [`windows-handover.md`](windows-handover.md).

**Implementiert (M1a Schritt 1 + 2):**
- Format v1 mit optionalen Feldern (§3a),
- `FrameSource`-Schnittstelle, `SyntheticSource`, `LiveSource`/`CameraSpec` (OpenCV, ein Lesethread je Kamera, begrenzter Puffer),
- `Recorder`/`record()` (verlustfreie PNG, atomar, absturzfest, Prüfsumme je Kamera, Erfassungsstatistik),
- `ReplaySource`, `group_by_time`/`FrameSet`, `verify_session()`,
- Kommandozeile `python -m localdarts_vision` (`record`, `info`, `verify`, `replay`),
- PNG-Schreibtest `vision/tools/bench_png.py`.

**Erneuter Testlauf vor der Übergabe (MacBook):**
| Merkmal | Wert |
|---|---|
| Rechner | MacBook Pro, Apple M1 Pro, macOS 26.6 (Darwin 25.6.0, arm64) |
| Python | 3.11.17 (Homebrew), isolierte `vision/.venv` |
| Pakete (`pip freeze`) | numpy 2.4.6, opencv-python 4.14.0.94, pytest 9.1.1, iniconfig 2.3.1, packaging 26.3, pluggy 1.7.0, Pygments 2.21.0 (entspricht ADR-0003) |
| Commit | `0381bed` (Arbeitskopie ohne Codeänderungen) |
| Befehl | `cd vision && .venv/bin/python -m pytest` bzw. zusätzlich `-W error -q` |
| Ergebnis | **258 passed** (7,2 s); mit `-W error`: **258 passed** (7,4 s) |
| Einschränkungen | Alle Kamera-Tests verwenden simulierte Kameras (`tests/fake_camera.py`). Keine echte Kamera, kein Windows. Erwartete `libpng error`-Meldungen auf stderr. |

**Auf macOS erfolgreich:** alle 258 automatisierten Tests (Format, Recorder, Replay, Synchronisation, Pfade inkl. Windows-Pfadformen, Datenbeschädigung, Live-Quelle mit simulierten Kameras, CLI inkl. Strg+C) sowie der synthetische PNG-Schreibtest (§10a).

**Noch offen bzw. fehlend:**
| # | Was | Wo |
|---|---|---|
| W-1 | Testsuite unter Windows (Abnahmekriterium 2) – **erledigt 19.10.2026, 260/260, §13** | Haupt-PC |
| W-2 | Erste echte Kameraaufnahme mit `verify` und `replay`, Backends MSMF und DSHOW (Abnahmekriterium 3) – **durchgeführt 19.10.2026 mit einer OV9732, §16; DSHOW-Modus korrigiert und erneut aufgenommen, §17; MSMF-Bildwiederholungen als Diagnosebefund offen** | Haupt-PC |
| W-3 | **Konsolenkodierung:** Die CLI gibt Zeichen außerhalb von cp1252 aus (`≈`, `←`, `→`). Auf stderr ist das unkritisch, weil Python dort ersetzt statt abbricht. `info` schreibt `≈` aber auf **stdout**: Bei Umleitung in eine Datei oder Pipe unter Windows ist ein `UnicodeEncodeError` zu erwarten [Analyse am Code, nicht unter Windows geprüft]. Die Tests decken das nicht ab (sie fangen die Ausgabe in Python ab). Vorläufige Abhilfe: `$env:PYTHONIOENCODING = "utf-8"`. Ein Fix braucht eine Freigabe. – **Erledigt 19.10.2026: Fehler reproduziert, behoben, Regressionstests, §15.1** | Haupt-PC |
| W-4 | Strg+C-Tests (`signal.raise_signal(SIGINT)`) und echtes Strg+C in PowerShell – **Erfolgreich nachgewiesen 19.10.2026:** automatisiert mit echtem Konsolen-Strg+C (§15.2) und manuell per Tastendruck in einer interaktiven PowerShell (§15.3). **Der Tastendruck erfolgte über Microsoft Remote Desktop** (vom MacBook auf den Haupt-PC); ein Test direkt an der Windows-Tastatur ist möglich, für M1a aber nicht zwingend. Neuer Befund: Umleitung der `record`-Ausgabe in PowerShell führt bei Strg+C zum harten Beenden (§15.2) | Haupt-PC |
| W-5 | `os.replace` bei Virenscanner, Pfade mit Umlaut/Leerzeichen, Auflösung von `perf_counter` unter Windows (§5) – **teilweise: Uhr §14 (100 ns); bei allen Haupt-PC-Aufnahmen keine `os.replace`-Fehler beobachtet (nicht gezielt geprüft); Umlaut/Leerzeichen nur automatisiert. Rest → M1b (§18.4)** | Haupt-PC; Uhr verbindlich auf dem Dell |
| W-6 | `replay --show` (Fenster) – **erledigt 19.10.2026, manuell, §18.1** | Haupt-PC |
| W-7 | PNG-Schreibtest mit echten Kamerabildern (§10a) – **Haupt-PC indikativ erledigt 19.10.2026, §16.6** | Haupt-PC indikativ, Dell verbindlich (M1b) |
| – | OV9732, drei Kameras, Hub, USB-Bandbreite, CPU-Last, Dauerbetrieb, O-20-Entscheidung | **nur Dell (M1b)** |

**M1a ist nicht abgenommen.** Die Abnahme erfordert W-1 und W-2 sowie die Prüfung durch den Nutzer. *→ W-1 und W-2 erfüllt; M1a am 19.10.2026 abgenommen (§18).*

---

## 13. Windows-Haupt-PC: erster Testlauf (19.10.2026)
Rechner: **Windows-Haupt-PC (nicht der Dell)**. Keine Kamera angeschlossen, keine Kameratests. Ergebnisse gelten nur für den Haupt-PC.

**Ausgangslage:** Erster Lauf nach frischem Klon (Commit `fb9449e`): `257 passed, 1 failed`. Fehlgeschlagen: `tests/test_cli.py::test_replay_detects_changed_timestamps` mit `assert 'Prüfsumme weicht ab für cam_a' in ''`; `replay` meldete stattdessen `cam_a/frames.csv: Kopfzeile fehlt oder ist ungültig`.

**Ursache (am Code bestätigt, reiner Testfehler):** Der Test schrieb die manipulierte `frames.csv` mit `Path.write_text()`. Ohne `newline`-Argument übersetzt Python beim Schreiben im Textmodus `\n` in `os.linesep`, unter Windows also in `\r\n`. Replay liest den Index bytegenau, trennt nur an `\n` (Format v1 §4: Zeilenende `\n` unabhängig vom Betriebssystem) und vergleicht die Kopfzeile exakt. Die Kopfzeile endete daher auf `\r` und wurde zu Recht abgelehnt, bevor der Prüfsummenvergleich lief. Recorder (`newline=""`, `lineterminator="\n"`) und Replay sind korrekt; **Produktionscode und Format v1 bleiben unverändert**, die strenge Prüfung ebenfalls.

**Gleiches Muster in weiteren Tests (Prüfung aller `read_text`/`write_text`-Stellen):**
| Stelle | Befund | Änderung |
|---|---|---|
| `test_cli.py::test_replay_detects_changed_timestamps` | schlug unter Windows fehl (s. o.) | Lesen/Schreiben über `read_lines`/`write_lines` (bytegenau, LF) |
| `test_paths.py::test_unsafe_path_in_index_is_rejected_on_open` | **bestand unter Windows aus dem falschen Grund**: abgelehnt wurde die CRLF-Kopfzeile, nicht der unsichere Pfad (per Probe nachgewiesen) | bytegenau (LF) schreiben; zusätzlich `match="nicht relativ"`, damit der Test den beabsichtigten Fehler prüft |
| `helpers.write_json` | schrieb `session.json` unter Windows mit CRLF. Für JSON unschädlich, weicht aber vom Recorder (LF) ab | bytegenau mit LF und Schlusszeilenumbruch, wie `write_json_atomic` |
| `helpers.read_lines` | `read_text()` wandelt `\r\n` beim Lesen in `\n` und hätte CR in geprüften Dateien verborgen | bytegenau lesen |
| `test_cli.py` (`session.json` = `"{"`), `test_paths.py` (`json.dumps` ohne Einrückung), `test_corrupt_data.py` (`open(..., newline="")`), alle `write_bytes`-Stellen | kein Zeilenumbruch bzw. bereits bytegenau | keine |

**Neue Regressionstests (2):**
- `test_paths.py::test_index_and_metadata_use_lf_line_endings_on_every_os`: `session.json` und alle `frames.csv` einer Drei-Kamera-Aufnahme (mit fehlendem Frame) enthalten kein `\r` und enden auf `\n`.
- `test_corrupt_data.py::test_index_with_crlf_line_endings_is_rejected`: Ein in CRLF umgewandelter Index wird mit „Kopfzeile“ abgelehnt. Das hält die strenge Formatprüfung fest.

**Geänderte Dateien:** `vision/tests/helpers.py`, `vision/tests/test_cli.py`, `vision/tests/test_paths.py`, `vision/tests/test_corrupt_data.py` (nur Tests); diese Dokumentation und `windows-handover.md` F.

**Testlauf nach der Korrektur:**
| Merkmal | Wert |
|---|---|
| Rechner | Windows-Haupt-PC, Windows 11 Pro 25H2 (Build 10.0.26200), AMD64 |
| Python | 3.11.9, isolierte `vision\.venv` |
| Pakete | numpy 2.4.6, opencv 4.14.0, pytest 9.1.1, pluggy 1.7.0 (pytest-Kopfzeile) |
| Commit | `fb9449e` + nicht committete Teständerungen (s. o.) |
| Einzeltest | `.venv\Scripts\python.exe -m pytest -W error -q tests/test_cli.py::test_replay_detects_changed_timestamps` → **1 passed** |
| Testsuite | `.venv\Scripts\python.exe -m pytest` → **260 passed** (21,2 s); `-W error -q` → **260 passed** (21,5 s); keine übersprungenen Tests |
| Arbeitsverzeichnis | `vision\` (Projektkonfiguration `vision/pyproject.toml`) |

260 = 258 bisherige + 2 neue Regressionstests. Damit ist **W-1 erfüllt** (Abnahmekriterium 2 für Windows auf dem Haupt-PC). Die automatisierten Strg+C-Tests (`signal.raise_signal(SIGINT)`, W-4 teilweise) laufen unter Windows grün; echtes Strg+C in PowerShell ist mit W-2 noch zu prüfen. Laufzeit unter Windows ≈ 3× macOS, nicht weiter untersucht (indikativ, kein Dell-Wert).

**Weiter offen (Stand §13):** W-2 (echte Kameraaufnahme), W-3 (Konsolenkodierung bei Umleitung), W-4 (echtes Strg+C), W-5, W-6, W-7. **M1a ist weiterhin nicht abgenommen.**

---

## 14. Python-3.13-Migration auf dem Windows-Haupt-PC (19.10.2026)
Entscheidung und Begründung: [`../adr/ADR-0004-python-3-13-migration.md`](../adr/ADR-0004-python-3-13-migration.md) (D-10). Rechner: **Windows-Haupt-PC (nicht der Dell)**. Keine Code- oder Teständerungen, keine Kameratests, keine neuen Abhängigkeiten.

**Vorgehen:**
1. Bestehende `vision\.venv` geprüft: Python 3.11.9 (`C:\Python311`), Inhalt exakt die Pins aus ADR-0003 plus pip 26.2.1 und setuptools 65.5.0 (`ensurepip`). `pyvenv.cfg` und `pip freeze --all` außerhalb des Repositorys gesichert; nichts Projektspezifisches in der Umgebung.
2. `vision/pyproject.toml`: `requires-python = ">=3.13,<3.14"`.
3. `.venv` gelöscht und mit `C:\Python313\python.exe -m venv .venv` neu angelegt; `pip install -r requirements-dev.txt` (Pins unverändert). Andere Python-Installationen (3.10, 3.11, 3.12) und PATH unverändert.

**Ergebnisse:**
| Merkmal | Wert |
|---|---|
| Rechner | Windows-Haupt-PC (Intel Core i7-8700K), Windows 11 Pro 25H2 (Build 10.0.26200), AMD64 |
| Python | **3.13.16** (`tags/v3.13.16:cbc944f`, MSC v.1944, 64 Bit), `vision\.venv` |
| Pakete (`pip freeze --all`) | colorama 0.4.6, iniconfig 2.3.1, numpy 2.4.6 (`cp313-win_amd64`), opencv-python 4.14.0.94 (`cp37-abi3-win_amd64`), packaging 26.3, pip 26.2.1, pluggy 1.7.0, Pygments 2.21.0, pytest 9.1.1 |
| `pip check` | `No broken requirements found.` |
| NumPy-Importtest | `import numpy` aus `.venv`, Version 2.4.6, Rechenprobe ok (`-W error`) |
| OpenCV-Importtest | `import cv2` aus `.venv`, Version 4.14.0; PNG-Roundtrip 1280 × 720 bitgenau; Media Foundation, DirectShow, FFMPEG, Win32-GUI im Build (`-W error`) |
| Commit | `3310df1` + nicht committete Änderungen (Konfiguration, Dokumentation) |
| Testsuite | `.venv\Scripts\python.exe -m pytest` → **260 passed** (19,2 s), keine übersprungenen Tests |
| Testsuite `-W error` | `.venv\Scripts\python.exe -m pytest -W error -q` → **260 passed** (19,1 s) |
| pytest-Kopfzeile | `platform win32 -- Python 3.13.16, pytest-9.1.1, pluggy-1.7.0` / `python: 3.13.16, numpy: 2.4.6, opencv: 4.14.0` |
| CLI | `python -m localdarts_vision --help` → Exit-Code 0 |
| Uhr | `time.get_clock_info("monotonic")`: 3.11.9 `GetTickCount64()` 0,015625 s; 3.13.16 `QueryPerformanceCounter()` 1e-07 s. `perf_counter` in beiden 1e-07 s |

Erwartete `libpng error`-Meldungen auf stderr wie bisher. Bei umgeleiteter Ausgabe erscheint `–` in der `--help`-Ausgabe als Ersatzzeichen; das ist das bekannte Kodierungsthema W-3 und unabhängig von der Python-Version.

**Nicht geprüft:** Dell, MacBook, echte Kamera, OpenVINO, ONNX Runtime (R-27 bis R-30). **M1a ist weiterhin nicht abgenommen**; W-2 bis W-7 bleiben offen und werden künftig unter Python 3.13 geprüft.

---

## 15. Windows-Prüfpunkte W-3 (Kodierung) und W-4 (Strg+C) (19.10.2026)
Rechner: **Windows-Haupt-PC (nicht der Dell)**, Windows 11 Pro 25H2 (Build 10.0.26200), Windows PowerShell 5.1.26100.9711, Python 3.13.16, Commit `cf45dd0` + nicht committete Änderungen dieses Abschnitts. **Keine Kamera geöffnet**: Alle Aufnahmen liefen mit simulierten Kameras (`tests/fake_camera.py`) über den unveränderten CLI-Code, Dauer jeweils wenige Sekunden, Daten nur in temporären Verzeichnissen außerhalb des Repositorys.

**Prüfaufbau:** Jede Probe lief in einer **neuen, versteckten Konsole** (`CREATE_NEW_CONSOLE`) mit der Standardeinstellung dieses Rechners: Konsolen-Codepage 850 (OEM), ANSI-Codepage cp1252, kein `PYTHONUTF8`/`PYTHONIOENCODING`. Strg+C wurde mit `GenerateConsoleCtrlEvent(CTRL_C_EVENT, 0)` an alle Prozesse dieser Konsole gesendet. Das ist derselbe Weg, den ein Tastendruck Strg+C nimmt; ein Mensch hat dabei nicht gedrückt (§15.3).

### 15.1 W-3: Konsolenkodierung – Fehler bestätigt und behoben
**Reproduktion (vor der Änderung):** `info` einer synthetischen Sitzung (Notiz `Prüfung ≈ × – Ω`) brach bei jeder Umleitung mit `UnicodeEncodeError: 'charmap' codec can't encode character '≈'` ab, Exit-Code 1, Ausgabe nach der Hälfte abgeschnitten. Betroffen waren PowerShell `>`, `| Out-File`, `cmd /c "… > datei"` und `info --json` (Datei leer). In der Konsole ohne Umleitung war alles korrekt (Exit 0, `≈`, `Ω`, Umlaute richtig dargestellt).

**Ursache (bestätigt):** Python 3.13 schreibt in die Konsole über die Unicode-Schnittstelle, kodiert umgeleitetes stdout/stderr unter Windows aber mit der ANSI-Codepage (`cp1252`). stdout bricht bei Zeichen außerhalb davon ab (gemeldete Fehlerbehandlung `surrogateescape`, für `≈` gleichbedeutend mit Abbruch); stderr ersetzt bereits (`backslashreplace`). Auslöser waren das feste `≈` in `info` sowie Nutzerdaten auf stdout: Notizen und Pfade mit Zeichen außerhalb cp1252 (`info`, `verify`, Zusammenfassung von `record` – dort **nach** dem Schließen der Sitzung, die Aufnahme selbst war also gültig, der Exit-Code aber 1).

**Änderung (`vision/src/localdarts_vision/cli.py`, klein, ohne globale Einstellungen):**
1. `robust_output_streams()` am Anfang von `main()`: stdout (und stderr, falls nötig) ersetzen nicht darstellbare Zeichen durch `\uXXXX` statt abzubrechen. Kodierung, Konsolen-Codepage und eine bewusst gesetzte Fehlerbehandlung (z. B. über `PYTHONIOENCODING`) bleiben unverändert.
2. `info --json` gibt `session.json` **bytegenau** (UTF-8) aus, wie in der Hilfe versprochen („unverändert“), statt es in cp1252 umzukodieren.
3. Feste Texte ohne Zeichen außerhalb cp1252: `≈` → `ca.`, `←` → `:`, `→` → `>` (`info`, Pufferangabe und Kamerazeile von `record`, Berechtigungshinweis). Umlaute, `×`, `–` und `…` sind in cp1252 enthalten und bleiben.

**Ergebnis nach der Änderung (gleiche Probe):**
| Fall | Exit-Code | Inhalt |
|---|---|---|
| Konsole ohne Umleitung (`info`, `replay --list`, Fehlermeldung mit `Ω`) | 0 / 0 / 2 | korrekt, auch `≈` und `Ω` in der Notiz |
| PowerShell `info > datei`, `info \| Out-File` | 0 | vollständig; `≈`/`Ω` aus der Notiz als `≈`/`Ω`; **Umlaute, `×`, `–` verfälscht** (`Übernahme` → `▄bernahme`), weil Windows PowerShell 5.1 die Bytes der Anwendung mit der Konsolen-Codepage 850 statt cp1252 liest. Das ist Verhalten von PowerShell, kein Absturz |
| `cmd /c "… info … > datei"` | 0 | cp1252, Umlaute/`×`/`–` korrekt, `≈`/`Ω` als `\uXXXX` |
| PowerShell mit `$env:PYTHONIOENCODING="utf-8"` und `[Console]::OutputEncoding=[Text.Encoding]::UTF8` (nur diese Sitzung) | 0 | vollständig korrekt inkl. `≈`, `Ω`; Codepage nach Rücksetzen wieder 850 |
| `info --json > datei` | 0 | Bytes = `session.json` (UTF-8); in PowerShell 5.1 durch dieselbe Umkodierung verfälscht, mit `cmd /c` bytegenau |
| stderr umgeleitet (unbekannte Sitzung `…-Ω`) | 2 | unverändert: `Ω`; PowerShell verpackt stderr als `NativeCommandError` |
| `verify`, `--help` umgeleitet | 0 | korrekt |
| `replay --list \| Select-Object -First 2` | −1 | erste 2 Zeilen korrekt; PowerShell beendet den Prozess nach Erhalt der Zeilen (wie §15.2), kein Python-Fehler |

**Regressionstests** (`vision/tests/test_cli_encoding.py`, 9 Tests): strikter cp1252-Strom wie unter Windows (auf jedem Betriebssystem) für `info`, `verify`, `replay`, `record` mit `≈`/`Ω` in Notiz und Datenstamm; `info --json` bytegleich zu `session.json`; feste Texte ohne Ersatzdarstellung; bewusst gesetzte Fehlerbehandlung bleibt; echter Prozess `python -m localdarts_vision` mit Pipe (Systemvoreinstellung und `PYTHONIOENCODING=cp1252`). **Gegenprobe:** Mit dem alten `cli.py` schlagen 8 der 9 Tests fehl (der neunte, `replay`, war nicht betroffen).

**W-3 ist erledigt** (kein Absturz mehr, Exit-Codes korrekt). Verbleibend und dokumentiert: verfälschte Umlaute bei Umleitung **in Windows PowerShell 5.1** (Abhilfe oben bzw. `cmd /c`).

### 15.2 W-4: echtes Strg+C – Ergebnis
**Vorhandene Behandlung (Code geprüft, unverändert):** Das erste SIGINT setzt nur ein Flag und stellt den Standard-Handler wieder her. Die Schleife stoppt daraufhin die Quelle, speichert gepufferte Frames und schließt `complete` mit Stopgrund `interrupted`. Das zweite SIGINT löst `KeyboardInterrupt` aus: Recorder schließt `aborted`, Exit-Code 130. Der Signal-Handler wird im `finally` zurückgesetzt, Lesethreads sind Daemon-Threads und geben ihre Kamera selbst frei. Der Verbraucher wartet mit Zeitlimit (0,2 s), daher bleibt Strg+C auch unter Windows wirksam.

**Echtes Strg+C, simulierte Aufnahme** (`tools/fake_record.py`, 320 × 240; für „zweimal“ 1280 × 720 mit PNG-Stufe 9, damit sich der Puffer füllt):
| Szenario | Exit-Code | `status` / Stopgrund | Ende nach Strg+C | Befund |
|---|---|---|---|---|
| direkt, einmal | 0 | `complete` / `interrupted` | 0,09 s | 17 Frames; `verify` OK, Prüfsumme stimmt; Kamera freigegeben, kein hängender Lesethread, keine `.tmp` |
| direkt, zweimal (0,5 s Abstand) | 130 | `aborted` / `interrupted` | 0,6 s | 11 Frames gespeichert, 8 gepufferte verworfen (`discarded_on_close`); `verify` OK mit Warnung; freigegeben |
| PowerShell, einmal | – ¹ | `complete` / `interrupted` | 0,12 s | wie „direkt“ |
| PowerShell, einmal, Puffer voll | – ¹ | `complete` / `interrupted` | 2,67 s | PowerShell kehrte erst zurück, **nachdem** Python alle 42 Frames gespeichert hatte |
| PowerShell, zweimal | – ¹ | `aborted` / `interrupted` | 0,61 s | wie „direkt, zweimal“ |
| PowerShell, `record … > datei` | – ¹ | **`recording`** (Absturzzustand) | 0,02 s | **Python-Prozess von PowerShell hart beendet**: kein Stopgrund, Ausgabedatei leer. `verify` → Exit 1 (nicht abgeschlossen); `verify --allow-incomplete` → OK, 16 Indexzeilen = 16 PNG, keine Reste |
| PowerShell, `record … \| Out-File datei` | – ¹ | **`recording`** | 0,03 s | wie `> datei` |
| PowerShell, `cmd /c "… record … > datei 2>&1"` | – ¹ | `complete` / `interrupted` | 0,1 s | Protokolldatei vollständig |

¹ PowerShell bricht das aufrufende Skript bei Strg+C ab; `$LASTEXITCODE` war dort nicht auswertbar. Maßgeblich sind `session.json` und die Ausgabe.

**Bestätigte Ursache des neuen Befunds:** Ist die Ausgabe eines Programms in PowerShell umgeleitet oder in eine Pipeline gegeben, beendet PowerShell 5.1 bei Strg+C das Programm selbst, wenige Millisekunden nach dem Signal; ohne Umleitung wartet PowerShell auf das Programm. Beobachtet in allen Läufen (auch der Exit-Code −1 bei `Select-Object -First` in §15.1); die PowerShell-Interna wurden nicht im Quelltext geprüft. Die Anwendung kann ein hartes Beenden nicht abfangen. Das absturzfeste Format (§8 des Formats) greift wie vorgesehen: keine Indexzeile ohne Bild, lesbar mit `--allow-incomplete`. **Konsequenz:** `record` in PowerShell **nicht** mit `>`, `2>`, `|`, `Tee-Object` o. Ä. aufrufen. Für ein Protokoll `cmd /c "… > datei 2>&1"` verwenden oder danach `info` aufrufen.

**Automatisierte Tests** (`vision/tests/test_cli_signals.py`, 2 Tests, Hilfsskript `tests/ctrl_c_probe.py`): `record` als eigener Prozess mit simulierten Kameras, unter Windows echtes CTRL_C_EVENT in einer eigenen versteckten Konsole, unter macOS/Linux SIGINT an den Prozess. Geprüft: Exit-Code 0 bzw. 130, Status und Stopgrund, Kameras freigegeben, kein hängender Lesethread, keine `.tmp`, `verify_session` gültig. 10 Wiederholungen der CLI-, Signal- und Kodierungstests ohne Fehler. Die vorhandenen Tests mit `signal.raise_signal` (test_cli.py) laufen weiterhin.

**Kleine Auffälligkeit (unverändert):** Nach doppeltem Strg+C meldet `verify` „Sitzung wurde nach einem Fehler beendet (status = aborted)“. Format v1 definiert `aborted` als „nach einem Fehler sauber geschlossen“; der Benutzerabbruch fällt darunter. Nur der Text ist ungenau.

### 15.3 Manueller Strg+C-Test per Tastendruck (19.10.2026, Nutzer)
Durchgeführt vom Nutzer nach `windows-handover.md` I („Manueller Strg+C-Test ohne Kamera“): interaktive PowerShell auf dem Windows-Haupt-PC, `tools\fake_record.py` (**simulierte Kameras, keine echte Kamera**), Ausgabe **nicht** umgeleitet. **Bedienung über Microsoft Remote Desktop vom MacBook aus**; die Tastenkombination Control+C wurde über die Remotedesktop-Sitzung an das PowerShell-Fenster übertragen. Ergebnisse laut Nutzerangabe (Bildschirmausgabe, nicht als Datei abgelegt):

| Merkmal | A: einmal Strg+C | B: zweimal Strg+C |
|---|---|---|
| Meldung | geordnetes Beenden | „Sofortiger Abbruch“ erkannt |
| `status` / Stopgrund | `complete` / `interrupted` | `aborted` / `interrupted` |
| Zusammenfassung von `record` | 88 Frames, 0 fehlend | 30 Frames; 37 beim Beenden verworfen |
| gespeichert / von `verify` dekodiert | 88 / 88 | 29 / 29 |
| Prüfsumme | stimmt | stimmt |
| `verify` | erfolgreich | erfolgreich |
| `Traceback` | keiner | keiner |

**Bewertung der Zähler in B (30 gemeldet, 29 gespeichert, 37 verworfen) – erwartetes Verhalten, keine Codeänderung:**
- Die Zahl in der Zusammenfassung ist `delivered_total`: Frames, die die Quelle an die Speicherschleife **übergeben** hat. Gespeichert ist ein Frame erst, wenn PNG und Indexzeile geschrieben sind (`frames.total`).
- Das zweite Strg+C löst `KeyboardInterrupt` im Hauptthread aus, typischerweise während `recorder.write()` gerade ein Bild kodiert oder schreibt (bei 1280 × 720 und PNG-Stufe 9 dauert das am längsten). Dieser eine Frame war übergeben, aber noch nicht im Index: 30 − 29 = 1. Die automatisierte Probe zeigte dasselbe Muster (12 übergeben, 11 gespeichert, §15.2).
- Die 37 verworfenen Frames lagen beim Abbruch noch im Puffer (`discarded_on_close`). Beim sofortigen Abbruch werden sie bewusst nicht mehr gespeichert.
- Die Schreibreihenfolge (Format §8: PNG über `.tmp` atomar umbenennen, **danach** Indexzeile) verhindert eine Indexzeile ohne Bild. Möglich ist höchstens eine nicht referenzierte PNG- oder `.tmp`-Datei des unterbrochenen Frames; `verify` meldet sie bei `aborted` nur als Warnung.
- Die Gleichheit `delivered_total = frames.total` verlangen Format (§3a) und `verify` nur bei `status = complete`; bei `aborted` ist die Abweichung zulässig. Die Prüfsumme deckt genau die gespeicherten Frames ab und stimmte.
- Mögliche spätere Verbesserung (nicht umgesetzt, Freigabe nötig): In der Zusammenfassung bei `aborted` zusätzlich „gespeichert: N“ ausgeben, damit die Zahlen nicht widersprüchlich wirken.

**W-4 ist damit erfolgreich nachgewiesen**, mit der Einschränkung, dass der manuelle Tastendruck über **Microsoft Remote Desktop** erfolgte. Ein zusätzlicher Test direkt an der Windows-Tastatur des Haupt-PCs ist möglich, für den aktuellen M1a-Schritt aber **nicht zwingend erforderlich**: Ein Remotedesktop-Strg+C erreicht das Konsolenfenster als normale Tastatureingabe, und der automatisierte Test (§15.2) hat denselben Signalweg (CTRL_C_EVENT der Konsole) unabhängig davon geprüft. Mit echter Kamera wird Strg+C im Rahmen von W-2 ohnehin erneut geprüft.

### 15.4 Tests
| Befehl (aus `vision\`) | Ergebnis |
|---|---|
| `.venv\Scripts\python.exe -m pytest -W error -q tests/test_cli_encoding.py tests/test_cli_signals.py` | 11 passed |
| `.venv\Scripts\python.exe -m pytest` | **271 passed** (26,7 s) |
| `.venv\Scripts\python.exe -m pytest -W error -q` | **271 passed** (26,3 s) |

271 = 260 bisherige + 9 (Kodierung) + 2 (Strg+C). pytest-Kopfzeile: `platform win32 -- Python 3.13.16, pytest-9.1.1, pluggy-1.7.0` / `python: 3.13.16, numpy: 2.4.6, opencv: 4.14.0`. Laufzeit +7 s gegenüber §14, überwiegend Subprozesse der neuen Tests.

**Geänderte Dateien:** `vision/src/localdarts_vision/cli.py`; neu: `vision/tests/test_cli_encoding.py`, `vision/tests/test_cli_signals.py`, `vision/tests/ctrl_c_probe.py`, `vision/tools/fake_record.py`; Dokumentation (diese Datei, `windows-handover.md`, `vision/README.md`, `docs/06-entscheidungen-und-risiken.md`). Format v1, Abhängigkeiten und Python-Version unverändert. **M1a ist weiterhin nicht abgenommen**; offen bleiben W-2 (echte Kamera) und W-5 bis W-7. W-3 und W-4 sind erledigt (§15.1–§15.3).

---

## 16. Erster echter Kameratest: eine OV9732 am Windows-Haupt-PC (19.10.2026)
**Rechner:** Windows-Haupt-PC (Intel Core i7-8700K, 32 GB RAM, RTX 3090 Ti), **nicht der Dell OptiPlex 3090**. Windows 11 Pro 25H2 (Build 10.0.26200), Python 3.13.16, numpy 2.4.6, OpenCV 4.14.0, Commit `5055a1a` (Arbeitskopie vor dem Test sauber). **Alle Werte gelten nur für diesen Rechner und sind indikativ; keine Aussage über den Dell** (CPU, USB-Controller, Datenträger verschieden).

**Aufbau:** genau **eine** OV9732-Kamera (laut Nutzer; eine der drei gelieferten) direkt am Haupt-PC, nicht montiert, nicht kalibriert, ohne Hub. Kein Treiber installiert oder verändert. Datenstamm `%USERPROFILE%\LocalDartsData` über `LOCALDARTS_DATA_DIR` (außerhalb des Repositorys). **Produktionscode unverändert.** Die Befehle liefen über die PowerShell-Werkzeuge von Claude Code; deren Ausgabe wird vom Werkzeug mitgelesen, aber **nicht** mit `>`, `|` oder `Tee-Object` umgeleitet. Strg+C wurde nicht verwendet (feste Dauer).

Vorab: `.venv\Scripts\python.exe -m pytest -q` → **271 passed** (26,9 s).

### 16.1 Kameraerkennung
| Merkmal | Ergebnis |
|---|---|
| Windows-Gerät (`Get-PnpDevice -Class Camera,Image`) | genau ein Gerät: **„USB Camera“**, Klasse `Camera`, Status OK, `USB\VID_0BDA&PID_5844&MI_00\…` (VID 0BDA = Realtek), Treiberanbieter „Microsoft“ (Windows-eigener UVC-Treiber). Der Sensortyp OV9732 ist aus dem Windows-Namen **nicht** ablesbar (Nutzerangabe) |
| Datenschutz (Registrierung, nur gelesen) | Kamerazugriff `Allow`, Desktop-Apps (`NonPackaged`) `Allow` |
| OpenCV MSMF, Index 0–3 | **nur Index 0** öffnet (USB Camera) |
| OpenCV DSHOW, Index 0–3 | Index 0 = USB Camera; **Index 1 = „OBS Virtual Camera“** (virtueller DirectShow-Filter laut Registrierung, Kategorie `VideoInputDeviceCategory`; liefert 640×480 NV12). Kein echtes Gerät |
| verwendeter Index | **0** (beide Backends) |

**Folgerung:** Windows-Gerätename und OpenCV-Index sind verschieden: OpenCV liefert keine Namen, und DSHOW zählt zusätzlich virtuelle Kameras mit, MSMF nicht. Die Indizes können sich je Backend, nach Umstecken oder durch installierte Software (hier OBS) unterscheiden. Bei mehreren Kameras ist eine Zuordnung über Gerätemerkmale nötig (M1b, §11).

### 16.2 Aufnahmen (je 3 s, `record -c cam_a=0 --duration 3`, Standardwerte 1280×720, 30 fps, MJPG, PNG-Stufe 3, Puffer 60)
| | **MSMF** `20261019T154841Z-dc0f2d72` | **DSHOW** `20261019T154858Z-fc662f2c` |
|---|---|---|
| angefordert | 1280×720, 30 fps, MJPG | 1280×720, 30 fps, MJPG |
| `set()` akzeptiert | FourCC **nein**, Breite/Höhe/FPS ja | alle ja |
| gemeldet (Backend) | 1280×720, 30 fps, FourCC `0x00000016` (= 22, `MFVideoFormat_RGB32`: das **Ausgabeformat** von OpenCV/MSMF, nicht das Kameraformat) | 1280×720, 30 fps, FourCC **YUY2** |
| tatsächlich (erstes Bild) | 1280×720, 3 Kanäle (bgr24) | 1280×720, 3 Kanäle (bgr24) |
| Übernahme-Takt (gemessen) | **30,19 fps**; Abstand min/Mittel/max 6,4 / 33,1 / 64,6 ms | **2,48 fps**; 95,9 / 402,7 / 1000,1 ms |
| Frames | 92 (92 ok, 0 fehlend) | 10 (10 ok, 0 fehlend) |
| fehlend nach Ursache | Lesefehler 0, Puffer voll 0, ungültig 0 | 0 / 0 / 0 |
| **unerkannte Auffälligkeiten** | **4 bitgleiche Folgebilder** (Duplikate, §16.5) → 88 verschiedene Bilder | **letztes Bild vollständig schwarz** (alle Pixel 0) nach exakt 1000 ms Wartezeit; als `ok` gespeichert |
| Speichern je Bild (PNG + Prüfsumme + Schreiben) | Mittel 77,8 ms, max 82,4 ms | Mittel 90,2 ms, max 99,0 ms |
| Puffer-Spitze | **54/60** | 1/60 |
| Dateigröße | 0,70 MB/Bild, Sitzung 62 MB | 0,83 MB/Bild (Schwarzbild 0,01 MB), 8 MB |
| Status / Stopgrund / Exit | `complete` / `duration` / 0 | `complete` / `duration` / 0 ¹ |
| Kamera freigegeben | `released: true`, `reader_stuck: false` | dito |

¹ Dauer laut letztem Zeitstempel 3,80 s: Der letzte `read()` begann vor Ablauf der 3 s und blockierte 1 s.

Kamera-Freigabe zusätzlich praktisch geprüft: Die DSHOW-Aufnahme öffnete die Kamera unmittelbar nach der MSMF-Aufnahme, danach öffnete eine weitere Probe sie erneut (MSMF, Bild erhalten). Öffnungszeiten aus der Probe (§16.4): MSMF 0,7–1,1 s + 0,4 s bis zum ersten Bild; DSHOW 0,6 s (beim allerersten Öffnen 4,0 s).

### 16.3 `info`, `verify`, `replay`
| Befehl | MSMF | DSHOW |
|---|---|---|
| `info` | Exit 0; Metadaten vollständig und plausibel (Format v1, `complete`, Uhr `perf_counter_ns`, git `5055a1a`, System Windows 11/Python 3.13.16/OpenCV 4.14.0, Notiz) | Exit 0, dito |
| `verify` | Exit 0: „92 Frames (92 ok, 0 fehlend), 92 Bilder dekodiert, Prüfsumme stimmt“, Format v1, vollständig lesbar | Exit 0: 10/10 dekodiert, Prüfsumme stimmt |
| `replay` | Exit 0: 92 wiedergegeben, „Zeitstempel nicht fallend, Bildnummern je Kamera lückenlos“, **Prüfsumme identisch** | Exit 0: 10 wiedergegeben, Reihenfolge ok, **Prüfsumme identisch** |
| Zeitstempel | erster `t_rel` 217,9 ms, letzter 3232,5 ms, streng steigend | 174,2 ms … 3798,3 ms, steigend |

Damit ist die **Integrität der gespeicherten Daten** nachgewiesen (Reihenfolge, Zeitstempel, Bilddaten identisch zur Aufnahme). Das beweist **nicht**, dass während der Erfassung keine Kamerabilder verloren gingen: Verluste vor `VideoCapture.read()` (Kamera, USB, Treiber, Backend) sieht die Anwendung nicht, und §16.5 zeigt, dass MSMF solche Verluste durch Duplikate verdecken kann.

`replay --show` (Fenster, W-6) wurde nicht geprüft; dafür ist eine Sichtprüfung am Bildschirm nötig.

### 16.4 Diagnose: Parameterreihenfolge und Modus (Probe außerhalb des Repositorys, nichts gespeichert)
Eigene kurze Skripte im temporären Verzeichnis, direkt mit `cv2.VideoCapture`, Index 0, je 30–90 Leseversuche:

| Backend | Reihenfolge der `set()`-Aufrufe | gemeldet | Takt | Duplikate / Schwarzbilder (90 Bilder) |
|---|---|---|---|---|
| MSMF | ohne Anforderung | 640×480, 30 fps | 30,3 fps | – |
| MSMF | Breite → Höhe → FPS (FourCC nicht setzbar) | 1280×720, 30 fps | 29,9–30,3 fps | **14** / 0 → ≈ **25,4 verschiedene Bilder/s** |
| DSHOW | ohne Anforderung | 640×480, YUY2 | 29,5 fps | – |
| DSHOW | **FourCC → Breite → Höhe → FPS (wie Code)** | 1280×720, **YUY2** | **1,6–5,6 fps** | 5 / **17** |
| DSHOW | Breite → Höhe → FourCC → FPS | 1280×720, YUY2 | 6,4 fps | – |
| DSHOW | **Breite → Höhe → FPS → FourCC** | 1280×720, **MJPG** | **29,2–30,2 fps** | **0 / 0** |
| DSHOW | Breite → Höhe → FPS | 1280×720, YUY2 | 4,8 fps | – |

**Ergebnis:**
- **DSHOW:** MJPG mit 1280×720 bei ≈ 30 fps ist möglich, aber **nur wenn FourCC als letztes gesetzt wird**. Die im Code verwendete Reihenfolge (§8 Nr. 10) führt zu YUY2 mit wenigen Bildern je Sekunde, obwohl `set()` für alle Werte `True` meldet und die gemeldeten Werte 30 fps zeigen. In diesem Modus liefert DSHOW zusätzlich **Schwarzbilder mit `ok = True`** (in der Probe 17 von 90, jeweils nach ≈ 1 s Wartezeit) und einige Duplikate. 1280×720 YUY2 erreicht an diesem Rechner nur ≈ 5–6 fps.
- **MSMF:** FourCC lässt sich über OpenCV nicht setzen; MSMF wählt das Kameraformat selbst. Den tatsächlichen Kameramodus meldet OpenCV nicht (`0x16` ist das Ausgabeformat). Dass 1280×720 mit ≈ 30 fps ankommen, YUY2 bei dieser Größe aber nur ≈ 5–6 fps schafft, spricht dafür, dass MSMF intern MJPG verwendet [Schluss aus den Messungen, kein direkter Nachweis].
- **MJPG-Status:** Die Kamera unterstützt MJPG 1280×720 bei ≈ 30 fps (über DSHOW mit passender Reihenfolge nachgewiesen: gemeldet MJPG und gemessener Takt). In den beiden CLI-Aufnahmen war MJPG **nicht** nachweisbar aktiv (DSHOW: YUY2; MSMF: unbekannt).

### 16.5 Befund: Duplikate unter MSMF und Schwarzbilder unter DSHOW
- **MSMF:** In der Aufnahme sind die Frames #16, #25, #35, #44 bitgleich zu ihrem Vorgänger (SHA-256 der Pixel). Jedes Duplikat kam 6–8 ms nach dem Vorgänger an, kurz danach folgt jeweils eine Lücke von ≈ 64 ms (≈ zwei Bildperioden). Bei echtem Sensorrauschen sind bitgleiche Folgebilder praktisch ausgeschlossen (mittlere Differenz zwischen anderen Folgebildern bis 3,2 Graustufen). ~~Wahrscheinlich liefert MSMF dasselbe Bild erneut aus, während ein neues Kamerabild fehlt [Ursache Kamera vs. Backend nicht eindeutig getrennt]. Folge: **Der gemessene Übernahme-Takt (30,2 fps) überschätzt die Zahl verschiedener Bilder; Verluste werden als gültige Frames verdeckt.**~~ In der längeren Probe: 14 von 90 Bildern. *→ Korrigiert 19.10.2026 (§17.4): Die Szene ist bewusst statisch. Bitgleiche Folgebilder sind ein **Diagnosebefund mit ungeklärter Ursache**, kein Nachweis eines Frame-Verlusts. In der Wiederholung lieferten MSMF und DSHOW gleich viele verschiedene Bilder (je 88); die Wiederholungen kamen dort **zusätzlich**, nicht anstelle neuer Bilder.*
- **DSHOW (Code-Reihenfolge):** Schwarzbilder werden als gültige Frames (`ok`) gespeichert. Die Live-Quelle prüft nur Größe, Kanalzahl und Datentyp, nicht den Inhalt.
- Der Grundsatz „Verluste werden nie verschwiegen und nie durch alte Bilder ersetzt“ (§8, Live-Quelle) gilt damit für **unseren** Code, aber nicht automatisch für das, was das Backend als „gelesen“ meldet.
- Mit DSHOW + MJPG (FourCC zuletzt) traten in 90 Bildern weder Duplikate noch Schwarzbilder auf.

### 16.6 Speicherleistung (W-7, indikativ für den Haupt-PC)
`tools\bench_png.py --session …dc0f2d72 --content gradient --levels 0,1,3 --threads 1,2 --frames 60`, i7-8700K (12 Threads), interne SSD:

| Inhalt | Stufe | Threads | Bilder/s | ms/Bild | MB/Bild |
|---|---|---|---|---|---|
| echte Kamerabilder (MSMF-Aufnahme) | 0 | 1 / 2 | 38,4 / 71,2 | 26,1 / 14,0 | 2,77 |
| | 1 | 1 / 2 | 21,3 / 41,2 | 47,0 / 24,3 | 0,76 |
| | **3 (Standard)** | 1 / 2 | **14,2** / 28,2 | **70,3** / 35,5 | 0,70 |
| synthetisch Verlauf | 3 | 1 / 2 | 8,6 / 17,3 | 115,6 / 57,8 | 1,38 |

SHA-256-Prüfsumme je 720p-Bild: **4,9–5,0 ms** (MacBook M1 Pro: 1,3–1,5 ms).

**Trennung der Ursachen:**
- **A. Kamera lesen:** keine Lesefehler, keine ungültigen Bilder. MSMF: Takt ≈ 30 fps, aber Duplikate (§16.5). DSHOW: niedriger Takt wegen falschem Modus (YUY2), nicht wegen Lesefehlern.
- **B. Kodieren/Speichern:** einfädig mit Stufe 3 ≈ 78 ms je Bild in `record` (≈ 70 ms PNG + ≈ 5 ms Prüfsumme + Schreiben), also ≈ 12,8 Bilder/s gegenüber ≈ 30 fps Zufluss. Der Puffer füllt sich mit ≈ 17 Bildern/s und war nach 3 s bei 54/60. **Ab etwa 3,5 s Aufnahmedauer sind bei MSMF/30 fps `buffer_full`-Verluste zu erwarten** (Rechnung, nicht gemessen; keine längere Aufnahme ohne Freigabe). Das bestätigt O-20/R-24 jetzt auch mit echten Bildern auf einem schnellen Desktop-Prozessor. Zwei Threads verdoppeln den Durchsatz (Messung, keine Implementierung).
- **C. Windows-Backend:** DSHOW-Reihenfolgeabhängigkeit, MSMF-Duplikate, nicht setzbarer FourCC unter MSMF, virtuelle Kamera als DSHOW-Index 1.

### 16.7 Vorschläge (nicht umgesetzt, Freigabe erforderlich)
1. *(Freigegeben und umgesetzt 19.10.2026, §17.)* **DSHOW-Reihenfolge (klein):** In `LiveSource._request` FourCC **nach** Größe und FPS setzen. Regressionstest mit simulierter Kamera, die die Reihenfolge der `set()`-Aufrufe prüft. Danach je eine 3-s-Aufnahme mit DSHOW und MSMF wiederholen. Für MSMF voraussichtlich ohne Wirkung, weil FourCC dort nicht setzbar ist [nach Änderung zu prüfen].
2. **Duplikat-Erkennung (mittel, Formatfrage):** bitgleiche Folgebilder je Kamera erkennen (Vergleich mit dem Vorgängerbild, z. B. über eine Prüfsumme) und als eigene Ursache zählen, wahlweise als `missing` speichern. Berührt die Semantik von `capture` (Format v1 §3a); daher erst nach Entscheidung.
3. **Backend-Empfehlung für den Haupt-PC:** DSHOW mit MJPG (nach Fix 1), weil dort weder Duplikate noch Schwarzbilder auftraten. Für den Dell erst in M1b entscheiden.
4. **Speicherdurchsatz:** unverändert O-20 (parallele Kodierung o. ä.), Entscheidung nach Messungen am Dell.

### 16.8 Bekannte Einschränkungen dieses Tests
Nur eine Kamera, kein Hub, nicht montiert; Bildinhalt (unbewegte Szene, mittlere Helligkeit ≈ 156) nicht repräsentativ für eine beleuchtete Dartscheibe. Nur 3-s-Aufnahmen; Dauerbetrieb, Strg+C mit echter Kamera, `replay --show` und Datenstamm mit Umlaut/Leerzeichen mit echter Kamera nicht geprüft. USB-Geschwindigkeit des Anschlusses nicht ermittelt. Ursache der MSMF-Duplikate (Kamera oder Backend) nicht eindeutig. **Alle Werte nur für den Windows-Haupt-PC.** **M1a ist weiterhin nicht abgenommen.**

**Geänderte Dateien:** nur diese Dokumentation. Kein Produktionscode, keine Tests, keine Abhängigkeiten. Aufnahmen liegen außerhalb des Repositorys.

---

## 17. DSHOW-Korrektur und erneuter Kameratest (19.10.2026)
Freigabe durch den Nutzer am 19.10.2026 (gezielte DSHOW-Korrektur, zwei 3-s-Aufnahmen). Rechner, Software und Kamera wie §16: **Windows-Haupt-PC (i7-8700K), nicht der Dell**; dieselbe OV9732 am selben USB-Anschluss (gleiche Windows-Instanz-ID `USB\VID_0BDA&PID_5844&MI_00\6&3906C1B3&0&0000`), einzige angeschlossene Kamera, ohne Hub. Commit `5055a1a` + nicht committete Änderungen dieses Abschnitts (`git: dirty` in den Sitzungen).

**Statische Kameraperspektive:** Die Kamera ist fest positioniert und filmt eine nahezu vollständig statische Szene; während der Aufnahmen wurde nichts bewegt (Nutzerangabe). Unterschiede zwischen Folgebildern stammen daher überwiegend aus Sensorrauschen und Kompression. Bitgleiche Folgebilder sind unter dieser Bedingung **nur ein Diagnosebefund**: Sie beweisen weder einen Frame-Verlust noch einen Defekt.

### 17.1 Ursache des DSHOW-Problems
Unter DirectShow setzt das Setzen von Breite/Höhe das zuvor angeforderte Pixelformat auf die Voreinstellung der Kamera zurück (hier YUY2). `set()` meldet dabei für alle Werte `True`, und die gemeldeten Werte zeigen 30 fps. Die Kamera liefert 1280×720 in YUY2 aber nur mit ≈ 2–6 fps (vermutlich durch die USB-Bandbreite begrenzt [Annahme, USB-Geschwindigkeit nicht ermittelt]), und in diesem Modus traten Schwarzbilder auf (§16.4). Die frühere Annahme in §8 Nr. 10 („manche Backends wechseln den Modus erst mit dem Format“, deshalb FourCC zuerst) ist für DSHOW damit **widerlegt**. Die DirectShow-Interna wurden nicht im Quelltext geprüft; der Befund ist durch die Messung belegt.

### 17.2 Korrektur (`vision/src/localdarts_vision/recording/live.py`)
- Neue Konstante `FOURCC_LAST_BACKENDS = frozenset({"dshow"})`.
- `LiveSource._request`: Bei DSHOW lautet die Reihenfolge **Breite → Höhe → FPS → FourCC**, bei allen anderen Backends unverändert **FourCC → Breite → Höhe → FPS**.
- **Begründung für die backendspezifische Lösung:** Der Fehler ist nur für DSHOW gemessen. Unter MSMF lässt sich FourCC über OpenCV gar nicht setzen (`set()` = `False`), eine Umstellung brächte dort nichts. Für AVFoundation und V4L2 gibt es keine Messung. Eine gemeinsame Reihenfolge hätte ungeprüft das Verhalten dieser Backends verändert (Vorgabe: keine unnötigen Änderungen an MSMF).
- Unverändert: `CameraSpec` (Felder, Prüfung, `requested()`), Format v1, CLI-Optionen, Abhängigkeiten. Angeforderte Werte (`requested`), Rückgabewerte von `set()` (`set_accepted`), gemeldete Werte (`reported`) und tatsächliche Bildgröße (`frame_size`, Probebild) werden weiterhin getrennt gespeichert. Ein abgelehntes `set()` bricht das Öffnen nicht ab; maßgeblich bleibt das tatsächliche Bild. Es wird nicht vorausgesetzt, dass alle Kameras dieselben Modi unterstützen: Jede Kamera meldet ihre eigenen Werte.
- Die Schlüssel in `set_accepted` stehen in `session.json` in **Aufrufreihenfolge** (JSON wird nicht sortiert). Das ist eine informative Eigenschaft der Ausgabe, keine Formatregel; Format v1 bleibt unverändert.
- Bei `--backend auto` ändert sich nichts (unter Windows wählt OpenCV in der Regel MSMF). DSHOW muss ausdrücklich gewählt werden.

### 17.3 Regressionstests (simulierte Kameras)
Erweiterung der Attrappe `tests/fake_camera.py`: `reject_set` (einzelne Eigenschaften ablehnen), `set_error` (`set()` wirft `cv2.error`), `size_resets_fourcc` (Setzen der Größe setzt FourCC zurück, wie unter DSHOW beobachtet).

| Test | Prüft |
|---|---|
| `test_live.py::test_dshow_requests_fourcc_after_size_and_fps` | DSHOW-Reihenfolge der `set()`-Aufrufe; `set_accepted` in Aufrufreihenfolge; `requested` unverändert |
| `test_live.py::test_other_backends_keep_fourcc_first` (4 Fälle) | `auto`, `msmf`, `avfoundation`, `v4l2` unverändert FourCC zuerst |
| `test_live.py::test_dshow_order_keeps_mjpg_when_setting_the_size_resets_the_format` | mit simuliertem DSHOW-Verhalten bleibt MJPG gemeldet; Gegenprobe mit alter Reihenfolge: `set()` = `True`, gemeldet YUY2 |
| `test_live.py::test_dshow_sets_only_requested_parameters` (4 Fälle) | nur angeforderte Eigenschaften werden gesetzt, auch Teilanforderungen |
| `test_live.py::test_dshow_rejected_set_is_recorded_and_actual_frame_size_wins` | abgelehntes FourCC: Öffnen gelingt, `set_accepted.fourcc = false`, gemeldet YUY2, tatsächliche Bildgröße zählt |
| `test_live.py::test_dshow_all_set_rejected_still_opens_with_actual_frame` | alle `set()` abgelehnt: Öffnen mit tatsächlicher Bildgröße |
| `test_live.py::test_exception_in_set_releases_all_opened_cameras` (DSHOW, MSMF) | Ausnahme in `set()` bei der zweiten Kamera: beide Kameras freigegeben, kein Probebild |
| `test_live.py::test_dshow_probe_failure_after_request_releases_camera` | kein Bild nach der Anforderung: Fehler, Kamera freigegeben |
| `test_live.py::test_camera_spec_interface_is_unchanged` | Felder von `CameraSpec`, `requested()`, Backend-Liste unverändert |
| `test_cli.py::test_record_dshow_requests_fourcc_last_and_stores_set_results_in_order` | `record --backend dshow`: Aufrufreihenfolge, `session.json` (`requested`, `set_accepted`-Reihenfolge, `reported` MJPG, tatsächliche Größe), Konsolenausgabe |

**Gegenprobe:** Mit deaktivierter Korrektur (`FOURCC_LAST_BACKENDS = frozenset()`) schlagen 5 der neuen Tests fehl; die übrigen prüfen Verhalten, das in beiden Fällen gilt (Freigabe, abgelehntes `set()`, Schnittstelle, andere Backends).

| Befehl (aus `vision\`) | Ergebnis |
|---|---|
| `.venv\Scripts\python.exe -m pytest -W error -q tests/test_live.py tests/test_cli.py -k "…"` (neue und Reihenfolge-Tests) | 18 passed |
| `.venv\Scripts\python.exe -m pytest` | **288 passed** (26,7 s) |
| `.venv\Scripts\python.exe -m pytest -W error -q` | **288 passed** (25,7 s) |

288 = 271 + 17 neue Tests. pytest-Kopfzeile: `platform win32 -- Python 3.13.16, pytest-9.1.1, pluggy-1.7.0` / `python: 3.13.16, numpy: 2.4.6, opencv: 4.14.0`.

### 17.4 Erneute Aufnahmen (je 3 s, `record -c cam_a=0 --duration 3 --backend …`, 1280×720, 30 fps, MJPG, PNG-Stufe 3, Puffer 60)
Ausgeführt über das PowerShell-Werkzeug von Claude Code ohne `>`, `|` oder `Tee-Object`; kein Strg+C.

| | **A. DSHOW** `20261019T160943Z-970d3696` | **B. MSMF** `20261019T160957Z-2d3e819b` |
|---|---|---|
| angefordert | 1280×720, 30 fps, MJPG | 1280×720, 30 fps, MJPG |
| `set()` (in Aufrufreihenfolge) | width ✓, height ✓, fps ✓, fourcc ✓ | fourcc ✗, width ✓, height ✓, fps ✓ |
| gemeldet | 1280×720, 30 fps, **MJPG** | 1280×720, 30 fps, `0x00000016` (Ausgabeformat RGB32, nicht das Kameraformat) |
| tatsächliche Bildgröße | 1280×720, 3 Kanäle | 1280×720, 3 Kanäle |
| MJPG-Aushandlung | **erfolgreich**: gemeldet MJPG und 28,9 fps bei 1280×720 (YUY2 schafft hier nur ≈ 5–6 fps) | nicht feststellbar (OpenCV meldet unter MSMF nur das Ausgabeformat); ≈ 30 fps bei 1280×720 spricht für MJPG intern [Schluss] |
| Frames (aufgenommen = Index) | 88 | 93 |
| gespeicherte Bilder (PNG) | 88 | 93 |
| Übernahme-Takt | **28,88 fps** | **30,62 fps** |
| Abstände min / Median / max | 20,5 / 32,0 / 79,5 ms | 6,9 / 32,1 / 71,8 ms |
| Abstände > 1,5 Perioden / < 0,5 Perioden | 3 / 0 | 4 / 7 |
| erwartete Bilder bei exakt 30 fps über die Spanne | 91,4 (Spanne 3013 ms) | 91,2 (3005 ms) |
| **A. Lesefehler** | 0 | 0 |
| ungültige Frames | 0 | 0 |
| **B. Pufferverluste (`buffer_full`)** | 0 | 0 |
| **C. bitgleiche Wiederholungen** | **0** | **5** (#19, #29, #38, #48, #57; je 6,9–8,0 ms nach dem Vorgänger) |
| verschiedene Bilder | 88 (28,9/s) | 88 (29,0/s) |
| **D. Schwarzbilder** | **0** | 0 |
| Speichern je Bild Mittel / max | **68,8 / 71,2 ms** | **76,8 / 83,2 ms** |
| Speicherrate (1 / Mittel) | ≈ 14,5 Bilder/s, ≈ 7,2 MB/s | ≈ 13,0 Bilder/s, ≈ 7,5 MB/s |
| PNG-Größe Mittel / Sitzung | 0,50 MB / 43,6 MB | 0,58 MB / 53,6 MB |
| Puffer-Spitze | 44/60 | **54/60** |
| Status / Stopgrund / Exit | `complete` / `duration` / 0 | `complete` / `duration` / 0 |
| Freigabe | `released: true`, `reader_stuck: false` | dito (MSMF öffnete direkt nach DSHOW) |

**Einordnung der Bilddaten (statische Szene):**
- Nicht identische Folgebilder unterscheiden sich in **91–93 % der Pixel** (mittlere absolute Differenz 3,0–5,0 Graustufen; Sensorrauschen und Kompression). Bitgleiche Folgebilder fallen deshalb auch bei statischem Motiv auf.
- **C. MSMF-Wiederholungen – Ursache ungeklärt:** Alle 5 kamen 7–8 ms nach dem Vorgänger, also deutlich vor dem nächsten regulären Bild. Beide Backends lieferten in ≈ 3 s **gleich viele verschiedene Bilder (88)**; die Wiederholungen kamen bei MSMF **zusätzlich** und ersetzten in dieser Aufnahme kein neues Bild. Ob MSMF ein Bild doppelt ausliefert oder die Kamera es doppelt sendet, ist nicht geklärt. Ein Frame-Verlust ist dadurch **nicht** nachgewiesen. Die frühere Formulierung in §16.5 („Verluste werden verdeckt“) ist entsprechend korrigiert.
- **Effektive Bildrate:** beide ≈ 29 verschiedene Bilder/s, also etwas unter 30. Ob die Kamera tatsächlich mit ≈ 29 fps belichtet (z. B. durch die automatische Belichtung) oder einzelne Bilder vor OpenCV verloren gehen, lässt sich aus diesen Daten **nicht** entscheiden (3–4 Abstände > 50 ms je Aufnahme). Nachgewiesene Verluste gibt es in beiden Aufnahmen **keine**.
- **D. Schwarzbilder:** keine. Sie traten nur mit der alten DSHOW-Reihenfolge im YUY2-Modus auf (§16.4/§16.5).
- Wie vorgegeben werden Wiederholungen und Schwarzbilder **nicht** verworfen und **nicht** als `missing` gespeichert; sie stehen als gültige Bilder in der Aufnahme.

### 17.5 `info`, `verify`, `replay`
| | DSHOW | MSMF |
|---|---|---|
| `info` | Exit 0; Format v1, `complete`, Uhr `perf_counter_ns`, git `5055a1a (dirty)`, angefordert/gemeldet/gespeichert getrennt, Zähler konsistent mit dem Index | Exit 0, dito |
| `verify` | Exit 0: 88 Frames, **88 Bilder dekodiert, Prüfsumme stimmt**, Format v1 vollständig lesbar | Exit 0: 93/93 dekodiert, Prüfsumme stimmt |
| `replay` | Exit 0: 88 wiedergegeben, Zeitstempel nicht fallend, Bildnummern lückenlos, **Prüfsumme identisch** | Exit 0: 93, dito, **Prüfsumme identisch** |
| Zeitstempel | `t_rel` 0,150 … 3,163 s, steigend | 0,161 … 3,166 s, steigend |

Wie in §16.3: Das belegt die Integrität der gespeicherten Daten, nicht die Verlustfreiheit der Erfassung vor `VideoCapture.read()`.

### 17.6 Speicherleistung (indikativ, nur Haupt-PC)
`tools\bench_png.py --session … --content flat --threads 1 --frames 60` (nur PNG-Kodierung + Schreiben, ohne Kamera):

| Bilder | Stufe | Bilder/s | ms/Bild | MB/Bild |
|---|---|---|---|---|
| DSHOW-Aufnahme | 1 | 23,5 | 42,6 | 0,57 |
| DSHOW-Aufnahme | 3 | 15,7 | 63,8 | 0,50 |
| MSMF-Aufnahme | 3 | 14,0 | 71,4 | 0,58 |

SHA-256 je Bild ≈ 5,0 ms. Die Zeit je Bild in `record` (68,8 bzw. 76,8 ms) setzt sich also im Wesentlichen aus PNG-Kodierung und Schreiben (≈ 64–71 ms) und Prüfsumme (≈ 5 ms) zusammen. Die MSMF-Bilder sind etwas schlechter komprimierbar (andere Dekodierung/Farbumrechnung im Backend [Annahme]).

**Trennung:**
- **A. Kameralesegeschwindigkeit:** DSHOW 28,9 fps, MSMF 30,6 fps (inkl. 5 Wiederholungen), je ≈ 29 verschiedene Bilder/s; keine Lese- oder Formatfehler.
- **B. PNG-Kodierung und Speicherung:** einfädig ≈ 13–14,5 Bilder/s (≈ 7,2–7,5 MB/s), also **etwa halb so schnell wie die Kamera**. Der Puffer füllt sich mit ≈ 14 (DSHOW) bzw. ≈ 17,6 (MSMF) Bildern/s und ist rechnerisch nach ≈ 4,2 s (DSHOW) bzw. ≈ 3,4 s (MSMF) voll; danach entstehen sichtbar gezählte `buffer_full`-Verluste (Rechnung, keine längere Aufnahme ohne Freigabe). Der PNG-Engpass (O-20, R-24) ist damit mit echten Bildern bestätigt. Parallele Kodierung wurde wie vorgegeben nicht implementiert.
- **C. Backend-Verhalten:** DSHOW mit korrigierter Reihenfolge: MJPG, keine Wiederholungen, keine Schwarzbilder. MSMF: FourCC nicht setzbar, Kameraformat nicht sichtbar, bitgleiche Wiederholungen kurz nach einem Bild. DSHOW zählt virtuelle Kameras (OBS) als Indizes mit.

**Keine Dell-Werte:** Der i3-10100 hat weniger und andere Kerne, einen anderen USB-Controller und einen anderen Datenträger. Ob der Dell 1 × oder 3 × 720p × 30 fps als PNG schafft, zeigt nur eine Messung in M1b.

### 17.7 Vergleich MSMF vs. DSHOW (nur Haupt-PC, eine Kamera)
| Kriterium | DSHOW (korrigiert) | MSMF |
|---|---|---|
| MJPG anforderbar / nachweisbar | ja / ja (gemeldet + Takt) | nein / nein |
| verschiedene Bilder pro s | ≈ 28,9 | ≈ 29,0 |
| bitgleiche Wiederholungen | 0 | 5 von 93 |
| Schwarzbilder | 0 | 0 |
| Speichern je Bild (PNG-Stufe 3) | 68,8 ms | 76,8 ms |
| Puffer-Spitze nach 3 s | 44/60 | 54/60 |
| Geräteindex | zählt virtuelle Kameras mit (OBS = 1) | nur echte Kamera |

Empfehlung für weitere Tests auf dem Haupt-PC: **DSHOW** (`--backend dshow`). Für den Dell erst in M1b entscheiden.

### 17.8 Verbleibende Risiken und offene Punkte
- **MSMF-Bildwiederholungen** (Ursache ungeklärt). Ob eine Erkennung als Diagnosezähler sinnvoll ist, bleibt eine Entscheidung des Nutzers (§16.7 Nr. 2, Formatfrage); keine automatische Verwerfung.
- **PNG-Speicherengpass:** einfädig ≈ 13–14,5 Bilder/s auf dem i7-8700K; Aufnahmen > ≈ 3,5–4 s verlieren Bilder (`buffer_full`, sichtbar gezählt). Entscheidung O-20 nach Messung am Dell.
- **Effektive Bildrate ≈ 29 statt 30 fps:** Ursache (Kamera/Belichtung oder Verlust vor OpenCV) nicht geklärt.
- **Geräteindex** ohne Namen; DSHOW zählt virtuelle Kameras mit. Bei drei Kameras ist eine stabile Zuordnung nötig (M1b).
- Die übrigen zwei OV9732 sind noch nicht geprüft (Modi können abweichen; jede Kamera meldet ihre eigenen Werte).
- Nicht geprüft: Strg+C mit echter Kamera, `replay --show` (W-6), Datenstamm mit Umlaut/Leerzeichen mit echter Kamera, längere Aufnahmen, USB-Geschwindigkeit, AVFoundation/V4L2 mit echter Kamera.
- Ausnahme `cv2.error` aus `set()` wird nicht in `LiveSourceError` übersetzt (Kamera wird freigegeben, aber die CLI würde einen Traceback zeigen). Bisher nicht beobachtet, unverändert.

**Geänderte Dateien:** `vision/src/localdarts_vision/recording/live.py`, `vision/tests/fake_camera.py`, `vision/tests/test_live.py`, `vision/tests/test_cli.py`, diese Dokumentation. Format v1, Abhängigkeiten, Python-Version und CLI-Schnittstelle unverändert. **M1a ist weiterhin nicht abgenommen.** *(→ abgenommen 19.10.2026, §18)*

---

## 18. Abschluss und Abnahme M1a (19.10.2026)

### 18.1 Manuelle Abschlusstests (durchgeführt vom Nutzer, Windows-Haupt-PC, eine OV9732)
Ergebnisse laut Nutzerangabe (Bildschirmausgabe); Sitzungsdaten, soweit vorhanden, von Claude Code mit `info` gegengeprüft. Rechner, Software und Kamera wie §17 (Commit `5055a1a` + nicht committete Änderungen aus §17, `git: dirty`).

**A. Grafisches Replay (W-6)** – `replay <sitzung> --show --realtime` einer DSHOW-Aufnahme (Sitzungs-ID vom Nutzer nicht genannt; DSHOW-Aufnahmen mit MJPG: `20261019T160943Z-970d3696`, `20261019T165333Z-c8cadbad`):
| Merkmal | Ergebnis |
|---|---|
| Fenster | geöffnet, Kamerabild sichtbar angezeigt |
| Wiedergabe | im Takt der Zeitstempel erfolgreich durchgelaufen |
| Ende | Fenster schloss sich nach dem letzten Bild selbsttätig (`destroyAllWindows`, wie implementiert) |
| Prüfsumme | identisch zur Aufnahme |

**B. Echte Kamera mit Strg+C (W-4 mit Kamera)** – `record` mit DSHOW, 1280×720, MJPG, Ausgabe nicht umgeleitet, einmal Strg+C. Sitzung `20261019T165333Z-c8cadbad` (Notiz „M1a manueller Strg-C-Test“):
| Merkmal | Ergebnis |
|---|---|
| Strg+C | einmal gedrückt, erkannt, geordnetes Beenden |
| `status` / Stopgrund | `complete` / `interrupted` |
| gemeldet / tatsächlich | 1280×720, 30 fps, MJPG / 1280×720 bgr24 |
| Frames | 66 gespeichert (66 ok, 0 fehlend: Lesefehler 0, Puffer voll 0, ungültig 0) |
| Zeitbereich / Takt (`info`) | 0,217 … 2,395 s; ≈ 29,84 fps, Abstand min/Mittel/max 17,8 / 33,5 / 48,6 ms |
| Puffer-Spitze | 27/60 |
| `verify` | erfolgreich, Prüfsumme identisch |

Ob der Tastendruck direkt am Haupt-PC oder über Remotedesktop erfolgte, ist nicht festgehalten. Doppeltes Strg+C mit echter Kamera wurde nicht geprüft (nur simuliert, §15).

### 18.2 Abnahme
**Entscheidung des Projektinhabers vom 19.10.2026: M1a ist fachlich abgenommen und abgeschlossen** (D-11 in `docs/06-entscheidungen-und-risiken.md`). Grundlage: Abnahmekriterien 1–5 (§4) erfüllt; Windows-Tests 288/288 (§17.3); echte Aufnahmen mit DSHOW und MSMF inkl. `info`/`verify`/`replay` (§16, §17); manuelle Tests §18.1. Die folgenden Einschränkungen sind bei der Abnahme bekannt und akzeptiert; sie werden in den Folge-Meilensteinen behandelt (§18.4).

### 18.3 Bekannte Einschränkungen bei Abnahme
**Messbasis**
1. Alle Kameramessungen stammen vom **Windows-Haupt-PC (i7-8700K)** mit **einer** OV9732, ohne Hub, nicht montiert, statische Szene, Aufnahmen ≤ 3 s. **Keine Aussage über den Dell** (R-26). Die anderen zwei OV9732, drei Kameras parallel, Hub, aktive Verlängerung und Dauerbetrieb sind ungeprüft.
2. Python 3.13 nur auf dem Haupt-PC geprüft (R-30).

**Erfassung und Kamera-Backends**
3. **Zeitstempel = Übernahmezeitpunkt** nach `VideoCapture.read()`, nicht Belichtung; Puffer in Kamera/Treiber unbekannt.
4. **Verluste vor `VideoCapture.read()`** (Kamera, USB, Treiber, Backend) sieht die Anwendung nicht. Identische Replay-Prüfsumme belegt die Integrität der gespeicherten Daten, nicht die Verlustfreiheit der Erfassung.
5. **Effektive Bildrate** ≈ 29 statt 30 verschiedene Bilder/s (DSHOW und MSMF), Ursache ungeklärt (O-24).
6. **MSMF:** FourCC über OpenCV nicht setzbar, tatsächliches Kameraformat nicht sichtbar (`0x16` = Ausgabeformat); **bitgleiche Bildwiederholungen** 7–8 ms nach dem Vorgänger mit ungeklärter Ursache (O-22, R-33). Keine Duplikat-Erkennung; Wiederholungen werden bewusst nicht verworfen.
7. **Parameterreihenfolge** backendspezifisch: DSHOW Größe → FPS → FourCC (gemessen), übrige Backends FourCC zuerst (Annahme; AVFoundation/V4L2 nie mit echter Kamera geprüft). `set()` = `True` beweist keinen Modus (R-34).
8. **Bildinhalt wird nicht geprüft:** Vom Backend als gelesen gemeldete Schwarz- oder Fehlbilder werden als `ok` gespeichert (bisher nur mit der alten DSHOW-Reihenfolge beobachtet; R-35). Bewusst keine automatische Verwerfung.
9. **Kameraauswahl nur über den OpenCV-Index**, ohne Gerätenamen; Indizes unterscheiden sich je Backend, DSHOW zählt virtuelle Kameras mit (hier OBS = Index 1; R-36, R-16).
10. Gleiche angeforderte Parameter für alle Kameras einer Aufnahme.
11. Hängende Lesethreads werden erkannt, lassen sich aber nicht abbrechen (Freigabe erst nach Rückkehr von `read()`).
12. Eine Ausnahme `cv2.error` aus `set()` wird nicht in `LiveSourceError` übersetzt (Kamera wird freigegeben, CLI zeigt einen Traceback); nicht beobachtet.

**Speicherung**
13. **PNG-Speicherung einfädig:** auf dem Haupt-PC ≈ 13–14,5 Bilder/s bei Stufe 3 (≈ 69–77 ms je Bild inkl. ≈ 5 ms SHA-256), also etwa halb so schnell wie die Kamera. Bei 30 fps ist der Puffer (60 Bilder) rechnerisch nach ≈ 3,4–4,2 s voll; danach sichtbar gezählte `buffer_full`-Verluste (O-20, R-24). Für den Dell nicht gemessen.
14. Ursache je fehlendem Frame nur als Summe in `capture` (Format v1).
15. `fsync` nur beim Schließen; bei Stromausfall können letzte Indexzeilen fehlen (Daten konsistent, lesbar mit `--allow-incomplete`).
16. `annotations.json` (annotierte Ereignisse) noch nicht definiert.

**Bedienung und Windows**
17. Aufruf mit `PYTHONPATH=src`, kein Installationsschritt.
18. `record` in Windows PowerShell nicht umleiten (`>`, `|`), sonst hartes Beenden bei Strg+C (R-31); umgeleitete Ausgabe cp1252/Codepage 850 (R-32).
19. Doppeltes Strg+C mit echter Kamera nicht geprüft (simuliert ok); Text bei Benutzerabbruch („nach einem Fehler beendet“) und Zähler `delivered_total` vs. gespeichert bei `aborted` sind sprachlich ungenau (§15.2, §15.3).
20. `os.replace` bei Virenscanner nicht gezielt geprüft (bei allen Aufnahmen kein Fehler); Datenstamm mit Umlaut/Leerzeichen nur automatisiert, nicht mit echter Kamera; Pfadlängen > 260 Zeichen ungeprüft.
21. `group_by_time` lädt alle Indexeinträge in den Speicher (für Replay unkritisch, für Live-Verarbeitung nicht geeignet).

### 18.4 Übertrag offener Punkte
| Punkt | Folge-Meilenstein | Register |
|---|---|---|
| 3 × OV9732 parallel über Hub/aktive Verlängerung: Modi, MJPG, Kamera-FPS, Frame-Drops, CPU/RAM, USB-Stabilität am Dell | M1b | O-02, R-01, R-15 |
| die zwei weiteren OV9732 einzeln prüfen (Modi, MJPG, Bildrate; je Kamera eigene Werte) | vor bzw. mit M1b (Einzeltests am Haupt-PC laut Nutzer, verbindlich am Dell) | R-34 |
| Backendwahl am Dell (DSHOW vs. MSMF), Modusaushandlung je Kamera, Reihenfolge erneut prüfen | M1b | O-23, R-34 |
| stabile Kamerazuordnung trotz Index ohne Namen, virtuelle Kameras, Umstecken | M1b (Diagnose), M4 (Zuordnung) | O-03, R-16, R-36 |
| Ursache der MSMF-Bildwiederholungen; optionaler Diagnosezähler (Formatfrage) | M1b (Messung), Entscheidung durch Nutzer | O-22, R-33 |
| effektive Bildrate ≈ 29 fps (Belichtung/Licht vs. Verlust) | M1b | O-24 |
| PNG-Durchsatz am Dell; Entscheidung parallele Kodierung / Stufe / Diagnoseformat | M1b (Messung), danach Entscheidung | O-20, R-24 |
| **Benötigte Bildrate der Treffererkennung (30 vs. 15/10/5 fps); Kamera-FPS vs. Erkennungs-FPS** | M1b (Kameramodi), M2 (Baseline), M3/M5 (Entscheidung) | **O-21** |
| Plausibilitätsprüfung von Bildinhalten (Schwarz-/Fehlbilder) | M6 (Robustheit), bei Bedarf früher | R-35 |
| Python 3.13.16 auf dem Dell (und MacBook) | M1b | R-30 |
| W-5-Reste: `os.replace`/Virenscanner, Umlaut-Datenstamm mit Kamera, `perf_counter` am Dell | M1b | R-25 |
| Beenden ohne Konsole (Autostart/Dienst) statt Strg+C | M9 | R-31, R-19 |
| `cv2.error` aus `set()` als `LiveSourceError` melden; Abbruchtexte präzisieren | bei nächster Änderung der Live-Quelle (M1b), je Freigabe | – |
| Format `annotations.json` | mit dem ersten realen Datensatz (M1b/M2) | – |
| Streaming-Variante der Zeitgruppierung für Live-Verarbeitung | M5 | – |

### 18.5 Untersuchungsfrage Bildrate (O-21)
**Frage:** Benötigt die Treffererkennung tatsächlich 30 FPS, oder reichen 5, 10 oder 15 FPS?

Zu unterscheiden sind ausdrücklich:
| Begriff | Bedeutung | bisher gemessen (Haupt-PC, 1 Kamera) |
|---|---|---|
| **Kamera-FPS** (geliefert) | Bilder je Sekunde, die eine Kamera über Backend und `VideoCapture.read()` liefert (Übernahme-Takt); getrennt davon die Zahl **verschiedener** Bilder | 28,9–30,6 fps geliefert, ≈ 29 verschiedene Bilder/s |
| **Aufnahme-FPS** (gespeichert) | Bilder je Sekunde, die der Recorder dauerhaft speichern kann | ≈ 13–14,5 Bilder/s (PNG, einfädig) |
| **Erkennungs-FPS** (verarbeitet) | Bilder je Sekunde und Kamera, die die Erkennungspipeline tatsächlich auswertet (ggf. nur jedes n-te Bild oder nur bei Bewegung) | noch nicht vorhanden |

Die Kamera-FPS können höher sein als die Erkennungs-FPS (Verarbeitung nur jedes n-ten oder des jeweils neuesten Bildes). Eine niedrigere Erkennungsrate würde CPU-Last am i3-10100 senken; eine niedrigere Kamera-FPS zusätzlich USB-Bandbreite (R-15) und Speicherlast (R-24). Mögliche Kriterien: Erkennungsquote und Fehlbuchungen, Latenz bis zur Anzeige, sichere Erkennung von Hand im Bild, Herausziehen und Board-leer, Bounce-outs.

**Vorgehen (Vorschlag, nichts umgesetzt):** kurze 30-fps-Aufnahmen mit M1a-Werkzeug; im Replay auf 15/10/5 fps ausdünnen und Erkennungsergebnis, Latenz und CPU je Rate vergleichen (M2 mit der Baseline, M5 mit der eigenen Pipeline); in M1b prüfen, welche niedrigeren MJPG-Modi die OV9732 tatsächlich liefern. Keine Festlegung vor Messwerten.

### 18.6 Dokumentation dieses Schritts
Geändert: diese Datei (§4, §12, Kopf, §18), `CLAUDE.md` (Startanweisung), `README.md` (Status), `docs/04-entwicklungsplan.md` (M1a-Status, Übertrag nach M1b/M2/M3/M5/M6), `docs/05-testkonzept.md` (FPS-Begriffe), `docs/06-entscheidungen-und-risiken.md` (D-11, O-20 bis O-24, R-24, R-33 bis R-36), `vision/README.md` (Stand, Einschränkungen), `docs/m1a/windows-handover.md` (Statushinweis). **Kein Produktionscode geändert** in diesem Schritt.
