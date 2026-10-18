# vision/ – Vision-Werkzeuge (Python)

Stand: M1a Schritt 1 (18.10.2026). Enthält die **Aufnahme- und Replay-Grundlage**: gemeinsame Frame-Quellen-Schnittstelle, synthetische Testquelle, Recorder, Replay und zeitbasierte Frame-Zuordnung. Live-Kameraquelle, Kommandozeile, Erkennung und Benutzeroberfläche sind noch nicht enthalten.

## Struktur
```text
vision/
  pyproject.toml              # Metadaten + pytest-Konfiguration (kein Build-Schritt)
  requirements.txt            # Laufzeitabhängigkeiten, exakt gepinnt
  requirements-dev.txt        # + pytest und transitive Abhängigkeiten, exakt gepinnt
  src/localdarts_vision/
    __init__.py               # Version, Werkzeugname
    recording/
      model.py                # Frame, CameraInfo, Clock/PerfCounterClock, FrameSource (Schnittstelle)
      format.py               # Formatkonstanten, Pfadprüfung, PNG-Codec, atomares Schreiben, Fehlerklassen
      synthetic.py            # SyntheticSource: reproduzierbare Testbilder ohne Kamera
      recorder.py             # Recorder + record(): Frames und Metadaten speichern
      replay.py               # ReplaySource: Aufnahmen prüfen und wiedergeben
      sync.py                 # FrameSet, group_by_time(): zeitbasierte Zuordnung mehrerer Kameras
  tests/                      # pytest, ohne Kamera lauffähig
```
Das Format ist in [`../docs/formats/recording-v1.md`](../docs/formats/recording-v1.md) beschrieben, die Python- und Abhängigkeitsentscheidung in [`../docs/adr/ADR-0003-python-3-11-und-abhaengigkeiten.md`](../docs/adr/ADR-0003-python-3-11-und-abhaengigkeiten.md).

## Voraussetzungen
- **Python 3.11.x** (gemeinsame Basis, ADR-0003)
- keine Kamera, keine GPU, kein Internet zur Laufzeit; Internet nur einmalig für `pip install`

## Installation unter macOS
```bash
# einmalig, falls python3.11 fehlt (Homebrew; ändert `python3` nicht):
brew install python@3.11

cd vision
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

## Installation unter Windows 11 (Entwicklungs-PC, später Dell)
Noch nicht auf Windows durchgeführt. Die folgenden Schritte sind der geplante Weg und müssen beim ersten Mal geprüft werden.
1. Python 3.11 (64 Bit) von python.org installieren. Der Launcher `py` reicht, „Add to PATH“ ist nicht nötig. Seit der Sicherheitsphase von 3.11 gibt es nur noch für ältere Patchversionen einen Windows-Installer (vermutlich 3.11.9) [Annahme]. Das ist ausreichend.
2. In PowerShell:
   ```powershell
   cd vision
   py -3.11 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   ```
3. Falls PowerShell die Aktivierung von Skripten blockiert: Es ist keine Aktivierung nötig, alle Befehle rufen `.venv\Scripts\python.exe` direkt auf.

## Tests ausführen
```bash
# macOS
cd vision && .venv/bin/python -m pytest
```
```powershell
# Windows
cd vision; .venv\Scripts\python.exe -m pytest
```
Die Kopfzeile des Testlaufs nennt Plattform sowie Python-, NumPy- und OpenCV-Version und gehört ins Testprotokoll. **Ein grüner Lauf auf macOS ist kein Nachweis für Windows.** Hinweis: Die Tests mit absichtlich beschädigten PNGs erzeugen Meldungen von OpenCV/libpng auf stderr (`libpng error: IDAT: CRC error` u. a.). Das ist erwartet.

## Nutzung (Python-API, Beispiel)
```python
from pathlib import Path
from localdarts_vision.recording import ReplaySource, SyntheticSource, record

data_root = Path(...)  # vom Aufrufer gewählt, außerhalb des Git-Repositorys

# synthetische Aufnahme mit drei Kameras, Jitter und einem fehlenden Frame
source = SyntheticSource(("cam_a", "cam_b", "cam_c"), num_frames=30,
                         jitter_ns=2_000_000, drops={"cam_b": [5]})
session_dir = record(source, data_root)

replay = ReplaySource(session_dir)
with replay:
    for frame in replay:                     # alle Frames in Zeitreihenfolge
        ...                                  # frame.image is None, wenn frame.status == "missing"

for fs in replay.frame_sets(tolerance_ns=10_000_000):   # zeitbasierte Frame-Sätze
    fs.frames, fs.missing, fs.skew_ns
```
Eine Kommandozeile für Aufnahme und Replay folgt mit der Live-Quelle (nächster Schritt).

## Grenzen des aktuellen Stands
Siehe [`../docs/m1a/README.md`](../docs/m1a/README.md).
