# M1a – Minimale Aufnahme- und Replay-Grundlage (Arbeitsstand)

**Stand:** 18.10.2026 · **Status:** Schritt 1 umgesetzt (synthetische Quelle, Recorder, Replay, Tests). **M1a ist nicht abgeschlossen**: Live-Quelle, Kommandozeile und die Abnahmekriterien 3 und 5 sind offen. **Plattform:** nur macOS getestet. **Kein Commit** durch Claude Code; Prüfung und Commit durch den Nutzer.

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

## 4. Abnahmekriterien M1a (Plan §7) – Stand
| # | Kriterium | Stand |
|---|---|---|
| 1 | Formatbeschreibung v1 dokumentiert | **erfüllt** (`docs/formats/recording-v1.md`) |
| 2 | Automatisierte Tests grün auf macOS; Windows offen kennzeichnen | **macOS erfüllt** (143/143); **Windows offen** (Windows-PC noch nicht verfügbar) |
| 3 | Live-Aufnahme mit mindestens einer Kamera auf macOS, Replay mit identischer Reihenfolge und identischen Zeitstempeln | **offen** (Live-Quelle in Schritt 2) |
| 4 | Keine fest codierten OS-Pfade; keine Aufnahmedaten im Repository | **erfüllt** (Datenstamm wird übergeben; Tests schreiben nur in pytest-Temp-Verzeichnisse; `.gitignore` deckt `data/`, `recordings/`, `captures/` und `.venv/` ab) |
| 5 | Abhängigkeiten mit Lizenzen dokumentiert; Bedienung beschrieben | **teilweise**: Lizenzen in ADR-0003; die Bedienung über wenige Kommandozeilenbefehle fehlt noch (CLI in Schritt 2) |

## 5. Grenzen und bekannte Einschränkungen
- **Keine Live-Quelle und keine Kommandozeile.** Bisher ist nur die Python-API nutzbar.
- **Recorder ist einfädig** und kodiert PNG synchron. Ob 3 × 720p × 30 fps als PNG auf dem i3-10100 in Echtzeit schreibbar sind und welche Datenmengen dabei entstehen, ist **nicht gemessen**. Die Größenordnung (verlustfreie 720p-Bilder, je nach Bildinhalt etwa im Megabyte-Bereich pro Bild) lässt erwarten, dass PNG eher für kurze Referenzclips als für lange Mitschnitte taugt [Annahme]. Das ist der Kern der offenen Frage O-20.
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
- **Python 3.11 endet am 31.10.2027**; numpy 2.5 unterstützt 3.11 bereits nicht mehr (ADR-0003, R-23).

## 6. Offene Aufgaben für den nächsten M1a-Schritt (Vorschlag, Freigabe erforderlich)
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
3. **Manuelle Live-Probe auf macOS** mit der MacBook-Kamera (Abnahmekriterium 3; nur indikativ, kein Windows-Nachweis).
4. **Kurze Messung zu O-20:**
   - PNG-Schreibrate und -größe bei 720p mit synthetischen und echten Bildern auf dem MacBook (indikativ),
   - Entscheidung, ob in M1a zusätzlich eine `diagnostic`-Variante (MJPEG/AVI) nötig ist oder ob das bis zu den M1b-Messungen am Dell warten kann.
5. **Testlauf auf dem Windows-11-PC** (sobald verfügbar) mit Protokoll (pytest-Kopfzeile).
6. Optional: Format für `annotations.json`, sobald der erste reale Datensatz geplant wird.
7. Repo-Konfiguration: Die in M0 empfohlene `.gitattributes` ist angelegt (einheitliche Zeilenenden). Beim ersten Commit prüfen, ob die Einstellungen passen.
