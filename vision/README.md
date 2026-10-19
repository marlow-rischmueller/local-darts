# vision/ – Vision-Werkzeuge (Python)

Stand: M1a abgeschlossen und abgenommen (19.10.2026; `../docs/m1a/README.md` §18). Enthält die **Aufnahme- und Replay-Grundlage**:
- gemeinsame Frame-Quellen-Schnittstelle, synthetische Testquelle, **Live-Kameraquelle (OpenCV)**,
- Recorder, Replay, zeitbasierte Frame-Zuordnung, vollständige Prüfung,
- eine **minimale Kommandozeile** (`record`, `info`, `verify`, `replay`).

Erkennung, Kalibrierung und Benutzeroberfläche sind nicht enthalten.

## Struktur
```text
vision/
  pyproject.toml              # Metadaten + pytest-Konfiguration (kein Build-Schritt), Python >=3.13,<3.14
  requirements.txt            # Laufzeitabhängigkeiten, exakt gepinnt
  requirements-dev.txt        # + pytest und transitive Abhängigkeiten, exakt gepinnt
  src/localdarts_vision/
    __init__.py               # Version, Werkzeugname
    __main__.py               # Einstieg für `python -m localdarts_vision`
    cli.py                    # Kommandozeile (argparse): record, info, verify, replay
    recording/
      model.py                # Frame, CameraInfo, Clock/PerfCounterClock, FrameSource (Schnittstelle)
      format.py               # Formatkonstanten, Pfadprüfung, PNG-Codec, atomares Schreiben, Prüfsumme
      synthetic.py            # SyntheticSource: reproduzierbare Testbilder ohne Kamera
      live.py                 # LiveSource, CameraSpec: Kameras über OpenCV VideoCapture
      recorder.py             # Recorder + record(): Frames und Metadaten speichern
      replay.py               # ReplaySource: Aufnahmen prüfen und wiedergeben
      sync.py                 # FrameSet, group_by_time(): zeitbasierte Zuordnung mehrerer Kameras
      verify.py               # verify_session(): vollständige Prüfung einer Aufnahme
  tests/                      # pytest, ohne Kamera lauffähig (simulierte Kameras: fake_camera.py)
  tools/bench_png.py          # PNG-Schreibtest (Durchsatz, Dateigrößen, CPU)
  tools/fake_record.py        # `record` mit simulierten Kameras (z. B. manueller Strg+C-Test)
```
Das Format ist in [`../docs/formats/recording-v1.md`](../docs/formats/recording-v1.md) beschrieben, die Abhängigkeitsentscheidung in [`../docs/adr/ADR-0003-python-3-11-und-abhaengigkeiten.md`](../docs/adr/ADR-0003-python-3-11-und-abhaengigkeiten.md), die Python-Version in [`../docs/adr/ADR-0004-python-3-13-migration.md`](../docs/adr/ADR-0004-python-3-13-migration.md).

## Voraussetzungen
- **Python 3.13.x**, bevorzugt 3.13.16, 64 Bit (gemeinsame Basis seit 19.10.2026, ADR-0004; `requires-python = ">=3.13,<3.14"`). Bisher nur auf dem Windows-Haupt-PC geprüft; Dell und MacBook noch nicht.
- keine GPU, kein Internet zur Laufzeit; Internet nur einmalig für `pip install`
- für `record`: eine Kamera, die OpenCV öffnen kann; alle Tests laufen ohne Kamera

## Installation unter macOS
Unter Python 3.13 noch nicht auf dem MacBook geprüft (ADR-0004). Geplanter Weg:
```bash
# einmalig, falls python3.13 fehlt (Homebrew; ändert `python3` nicht):
brew install python@3.13

cd vision
rm -rf .venv                      # nur falls eine alte 3.11-Umgebung existiert
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

## Installation unter Windows 11 (Windows-Haupt-PC, später Dell)
Auf dem Windows-Haupt-PC am 19.10.2026 mit Python 3.13.16 durchgeführt und getestet (`../docs/m1a/README.md` §14). Auf dem Dell noch nicht durchgeführt. Ausführliche Schritt-für-Schritt-Anleitung mit Fehlerbehebung: [`../docs/m1a/windows-handover.md`](../docs/m1a/windows-handover.md). Haupt-PC und Dell sind verschiedene Rechner ([`../docs/07-umgebungen.md`](../docs/07-umgebungen.md)).
1. Python 3.13.16 (64 Bit) von python.org installieren (oder `winget install --id Python.Python.3.13 -e`, dabei die installierte Patchversion prüfen). Der Launcher `py` reicht, „Add to PATH“ ist nicht nötig. Andere installierte Python-Versionen bleiben unberührt.
2. In PowerShell:
   ```powershell
   cd vision
   py -3.13 -m venv .venv
   .venv\Scripts\python.exe --version     # muss 3.13.x zeigen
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
Die Kopfzeile des Testlaufs nennt Plattform sowie Python-, NumPy- und OpenCV-Version und gehört ins Testprotokoll. **Ein grüner Lauf auf macOS ist kein Nachweis für Windows.** Hinweise:
- Die Tests mit absichtlich beschädigten PNGs erzeugen Meldungen von OpenCV/libpng auf stderr (`libpng error: IDAT: CRC error` u. a.). Das ist erwartet.
- Die Tests der Live-Quelle und der Kommandozeile verwenden **simulierte Kameras** (`tests/fake_camera.py`) und starten echte Lesethreads. Einige Tests lösen absichtlich `SIGINT` (Strg+C) im eigenen Prozess aus, um den Benutzerabbruch zu prüfen.
- `tests/test_cli_signals.py` startet `record` als eigenen Prozess und sendet ein echtes Strg+C (Windows: über eine eigene, versteckte Konsole; sonst SIGINT). `tests/test_cli_encoding.py` prüft die Ausgabe bei Umleitung (cp1252 wie unter Windows).

## Kommandozeile
Das Paket wird nicht installiert (kein Build-Schritt, ADR-0003). Python findet es über `PYTHONPATH=src`. Alle Befehle werden aus `vision/` aufgerufen:
```bash
# macOS (einmal je Terminal-Sitzung)
cd vision
export PYTHONPATH=src
export LOCALDARTS_DATA_DIR="$HOME/LocalDartsData"   # Beispiel; Verzeichnis außerhalb des Repositorys
.venv/bin/python -m localdarts_vision --help
```
```powershell
# Windows PowerShell (einmal je Sitzung)
cd vision
$env:PYTHONPATH = "src"
$env:LOCALDARTS_DATA_DIR = Join-Path $HOME "LocalDartsData"   # Beispiel; Verzeichnis außerhalb des Repositorys
.venv\Scripts\python.exe -m localdarts_vision --help
```
Die Beispiele unten schreiben kurz `python -m localdarts_vision …`; gemeint ist jeweils der Python-Interpreter aus `.venv`.

### Datenverzeichnis
| Reihenfolge | Quelle |
|---|---|
| 1 | `--data-dir PFAD` (Vorrang) |
| 2 | Umgebungsvariable `LOCALDARTS_DATA_DIR` |
| – | weder noch: `record` bricht mit einer Meldung ab (Exit-Code 2). Es gibt **bewusst keinen Standardpfad** |

Liegt der Datenstamm innerhalb eines Git-Repositorys (ein übergeordnetes Verzeichnis enthält `.git`), lehnt `record` ihn ab. So landen Kamerabilder nicht versehentlich im Repository. `--allow-inside-git` hebt den Schutz auf; das ist nur für Sonderfälle gedacht. `info`, `verify` und `replay` akzeptieren einen Sitzungspfad oder eine Sitzungs-ID im Datenstamm.

### `record` – Live-Aufnahme
```bash
python -m localdarts_vision record --camera cam_a=0 --duration 5
python -m localdarts_vision record -c cam_a=0 -c cam_b=1 -c cam_c=2 --frames 150 --backend msmf
```
| Option | Bedeutung | Standard |
|---|---|---|
| `--camera ID=INDEX` / `-c` | logische Kamera-ID (Rolle, z. B. `cam_a`, `links`) und OpenCV-Geräteindex; mehrfach angebbar. `-c 1` vergibt die ID automatisch (`cam_a`, `cam_b`, … nach Reihenfolge) | `cam_a=0` |
| `--width`, `--height` | angeforderte Auflösung (`0` = nicht anfordern) | 1280 × 720 |
| `--fps` | angeforderte Bildrate (`0` = nicht anfordern) | 30 |
| `--fourcc` | bevorzugtes Pixelformat, z. B. `MJPG`, `YUY2`; `none` = nicht anfordern | `MJPG` |
| `--backend` | `auto`, `avfoundation` (macOS), `msmf`, `dshow` (Windows), `v4l2` (Linux) | `auto` |
| `--duration SEK` **oder** `--frames N` | Pflicht: Dauer bzw. Leseversuche je Kamera (fehlgeschlagene zählen mit) | – |
| `--data-dir`, `--session-id`, `--purpose`, `--notes` | Datenstamm, Sitzungs-ID, `reference`/`diagnostic`, Kommentar | – |
| `--png-compression 0-9` | PNG-Stufe (verlustfrei; beeinflusst nur Größe und Rechenzeit) | 3 |
| `--buffer-frames N` | max. gepufferte Bilder zwischen Kamera und Speicherung (Speicher: N × B × H × 3 Byte, bei 720p ≈ 2,8 MB je Bild) | 60 |
| `--no-digest` | keine SHA-256-Prüfsumme je Kamera (spart ≈ 1,5 ms je Bild, gemessen auf M1 Pro) | Prüfsumme an |
| `--quiet` | keine Fortschrittsanzeige | – |

Ablauf und Ausgabe:
1. Kameras öffnen, Parameter anfordern. Ausgegeben werden **angeforderte**, **vom Backend gemeldete** und **tatsächliche** Werte (Größe des ersten gelesenen Bildes). Nur das tatsächliche Bild ist ein Nachweis. Gemeldete FPS und FourCC sind Angaben des Treibers, kein Beweis für den aktiven Modus.
2. Aufnahme mit Fortschritt (Frames, fehlende Frames, Pufferfüllung). **Strg+C** beendet geordnet: Gepufferte Frames werden noch gespeichert, Status `complete`, Stopgrund `interrupted`. Ein **zweites Strg+C** bricht sofort ab: Status `aborted`, Daten konsistent, Exit-Code 130.
3. Zusammenfassung je Kamera: Frames ok/fehlend nach Ursache (Lesefehler, Puffer voll, ungültiges Bild), gemessener Übernahme-Takt, Schreibzeit je Bild, Pufferspitze.

Exit-Codes: `0` Erfolg, `1` Kamera-/Aufnahme-/Prüffehler, `2` Bedien- oder Konfigurationsfehler, `130` sofortiger Abbruch.

**Windows PowerShell: Ausgabe von `record` nicht umleiten** (`>`, `2>`, `|`, `Tee-Object`). Ist die Ausgabe umgeleitet, beendet PowerShell den Prozess bei Strg+C sofort hart, bevor er die Sitzung schließen kann (Status bleibt `recording`, lesbar nur mit `--allow-incomplete`; gemessen, `../docs/m1a/README.md` §15.2). Für ein Protokoll: `cmd /c ".venv\Scripts\python.exe -m localdarts_vision record … > log.txt 2>&1"`.

**Simulierte Aufnahme ohne Kamera** (z. B. um Strg+C zu prüfen): `tools/fake_record.py` nimmt dieselben Optionen wie `record`; Geräteindizes 0–2 sind simulierte Kameras, `--sim-size BxH` und `--sim-fps` steuern Bildgröße und Takt.
```powershell
$env:PYTHONPATH = "src"; .venv\Scripts\python.exe tools\fake_record.py --duration 30 --data-dir (Join-Path $HOME "LocalDartsData-Test")
```

### Kameraauswahl
- OpenCV spricht Kameras über einen **Geräteindex** an (0, 1, 2 …). Gerätenamen oder USB-Pfade liefert OpenCV nicht. Die Reihenfolge kann sich nach einem Neustart oder Umstecken ändern (Risiko, Testkonzept §4 Szenario 8). Die Zuordnung „logische ID ↔ Index“ deshalb bei jeder Aufnahme prüfen, z. B. per `replay --show`.
- Die logische ID (Rolle) und das Gerät bleiben getrennt: In `session.json` steht die ID als Kamera-ID, Index und Backend stehen unter `device`.
- Ein Index darf nur einer logischen Kamera zugeordnet sein.
- Eine stabile Zuordnung über Gerätemerkmale ist Thema von M1b.

### `info` – Metadaten anzeigen
```bash
python -m localdarts_vision info <sitzung>          # lesbar
python -m localdarts_vision info <sitzung> --json   # session.json unverändert
```
Zeigt Status, Zeiten, Uhr, Werkzeug-/Systemversionen und je Kamera: Gerät, angeforderte/gemeldete/gespeicherte Parameter, Frames ok/fehlend, Zeitbereich, gemessene Bildabstände und Erfassungszähler. Funktioniert auch für abgestürzte Sitzungen.

### `verify` – Aufnahme prüfen
```bash
python -m localdarts_vision verify <sitzung> [--allow-incomplete]
```
Prüft alle Formatregeln (Metadaten, Indexdateien), dekodiert **jedes** Bild, vergleicht die Prüfsumme je Kamera und die Erfassungszähler mit dem Index und meldet unerwartete Dateien. Alle Fehler werden mit Ort ausgegeben. Exit-Code `0` bedeutet vollständig gültig, `1` bedeutet fehlerhaft.

### `replay` – Wiedergabe
```bash
python -m localdarts_vision replay <sitzung>                      # ohne Fenster: Zählung + Prüfung
python -m localdarts_vision replay <sitzung> --list               # jeden Frame mit Zeit ausgeben
python -m localdarts_vision replay <sitzung> --tolerance-ms 10    # zusätzlich Frame-Sätze
python -m localdarts_vision replay <sitzung> --show --realtime    # Fenster je Kamera, Taste q beendet
```
Gibt alle Frames in Zeitreihenfolge wieder (Bildnummern je Kamera lückenlos, fehlende Frames ohne Bild) und meldet je Kamera die Zahl erfolgreicher und fehlender Frames. Ist eine Prüfsumme gespeichert, vergleicht `replay` sie. Stimmt sie, sind Reihenfolge, Zeitstempel und Bilddaten identisch zur Aufnahme.

## Nutzung (Python-API, Beispiel)
```python
from pathlib import Path
from localdarts_vision.recording import CameraSpec, LiveSource, ReplaySource, SyntheticSource, record

data_root = Path(...)  # vom Aufrufer gewählt, außerhalb des Git-Repositorys

# Live: zwei Kameras, je 90 Leseversuche, Prüfsumme speichern
live = LiveSource([CameraSpec("cam_a", 0, width=1280, height=720, fps=30, fourcc="MJPG"),
                   CameraSpec("cam_b", 1, width=1280, height=720, fps=30, fourcc="MJPG")],
                  frames_per_camera=90)
session_dir = record(live, data_root, sequence_digest=True)

# synthetisch (Tests): drei Kameras, Jitter und ein fehlender Frame
source = SyntheticSource(("cam_a", "cam_b", "cam_c"), num_frames=30,
                         jitter_ns=2_000_000, drops={"cam_b": [5]})
session_dir = record(source, data_root)

with ReplaySource(session_dir) as replay:
    for frame in replay:                     # alle Frames in Zeitreihenfolge
        ...                                  # frame.image is None, wenn frame.status == "missing"
    for fs in replay.frame_sets(tolerance_ns=10_000_000):   # zeitbasierte Frame-Sätze
        fs.frames, fs.missing, fs.skew_ns
```

## Live-Quelle: Verhalten im Überblick
- **Ein Lesethread je Kamera.** Die Threads lesen unabhängig von der Speicherung. Der Verbraucher (Recorder) kodiert PNG im Hauptthread. OpenCV gibt dabei den GIL frei, Lesen und Kodieren laufen also parallel.
- **Begrenzter Puffer:** höchstens `--buffer-frames` Bilder im Speicher. Ist der Puffer voll, wird das neue Bild verworfen und als **fehlender Frame** mit Zeitstempel gespeichert (Zähler `buffer_full`). Es wird nie ein altes Bild wiederverwendet. Fehlende Frames belegen zusätzlich höchstens 1024 kleine Einträge. Liest der Verbraucher gar nicht mehr, endet die Erfassung mit einem Fehler statt mit unbegrenztem Speicher.
- **Lesefehler** (`read()` ohne Bild) und Bilder mit unerwarteter Größe werden als fehlende Frames gespeichert. Nach 30 aufeinanderfolgenden Lesefehlern oder 5 s ohne Leseergebnis endet die Aufnahme mit Fehler (Status `aborted`, Daten lesbar).
- **Zeitstempel:** Übernahmezeitpunkt in der Anwendung (`perf_counter_ns` direkt nach `read()`), **nicht** Belichtungszeitpunkt.
- **Freigabe:** Jede Kamera wird genau einmal freigegeben, auch bei Fehlern beim Öffnen. Hängt ein Lesethread in `read()`, gibt er die Kamera selbst frei, sobald `read()` zurückkehrt (nie parallel aus zwei Threads). In der Statistik steht dann `reader_stuck: true`.
- **Probebild:** Beim Öffnen wird ein Bild gelesen (nicht gespeichert), um die tatsächliche Bildgröße zu bestimmen.

## PNG-Schreibtest
```bash
PYTHONPATH=src .venv/bin/python tools/bench_png.py                         # synthetisch
PYTHONPATH=src .venv/bin/python tools/bench_png.py --session <sitzung>     # + echte Kamerabilder
```
```powershell
$env:PYTHONPATH="src"; .venv\Scripts\python.exe tools\bench_png.py --levels 0,1,3 --threads 1,2,4
```
Ergebnisse und ihre Grenzen: [`../docs/m1a/README.md`](../docs/m1a/README.md).

## Windows-Testanleitung (Windows-Haupt-PC, später Dell; Protokoll aufbewahren)
Ausführliche Fassung für den Haupt-PC: [`../docs/m1a/windows-handover.md`](../docs/m1a/windows-handover.md). Ergebnisse vom Haupt-PC sind Windows-Nachweise, aber keine Dell-Messwerte.
1. Installation wie oben; `pytest` ausführen und die Kopfzeile sowie das Ergebnis notieren.
2. Datenstamm außerhalb des Repositorys setzen (`$env:LOCALDARTS_DATA_DIR = Join-Path $HOME "LocalDartsData"`).
3. Kamerazugriff erlauben: Einstellungen → Datenschutz und Sicherheit → Kamera → „Desktop-Apps den Zugriff erlauben“.
4. Kurze Aufnahme je Backend, z. B. 3 s:
   ```powershell
   .venv\Scripts\python.exe -m localdarts_vision record -c cam_a=0 --duration 3 --backend msmf --notes "Win msmf"
   .venv\Scripts\python.exe -m localdarts_vision record -c cam_a=0 --duration 3 --backend dshow --notes "Win dshow"
   ```
   Notieren: angeforderte, gemeldete und tatsächliche Werte, gemessener Takt, fehlende Frames nach Ursache, Schreibzeit je Bild, Pufferspitze.
5. `verify` und `replay` (mit und ohne `--show`) für jede Sitzung; Prüfsumme muss „identisch“ melden.
6. Strg+C während einer Aufnahme (einmal und zweimal) prüfen, **ohne** Umleitung der Ausgabe; danach muss die Kamera sofort wieder nutzbar sein (z. B. erneute Aufnahme). Ohne Kamera vorab mit `tools/fake_record.py` (`../docs/m1a/windows-handover.md` I).
7. Pfad mit Umlaut/Leerzeichen als Datenstamm testen.
8. `tools\bench_png.py` mit synthetischen und echten Bildern ausführen.
9. **Verbindliche Messungen mit den OV9732 erst in M1b** (Dell, Hub, drei Kameras): MJPG-Anforderung, tatsächliche Auflösung und Bildrate, Frame-Verluste, CPU-Last. Auf dem Haupt-PC ist eine Funktionsprobe mit einer einzelnen Kamera (auch einer OV9732) zulässig, die Werte sind aber nur indikativ.

## Bekannte Einschränkungen
- **PNG-Kodierung ist einfädig** im Hauptthread. Auf dem MacBook (M1 Pro) schafft ein Thread bei 720p und Stufe 3 mit synthetischen, nicht flachen Bildern nur etwa 13–16 Bilder/s, also weniger als 30 fps. Ist der Bildinhalt ähnlich schwer komprimierbar, läuft der Puffer bei längeren Aufnahmen voll. Frames gehen dann als `buffer_full` verloren: sichtbar gezählt, aber verloren. Messwerte, auch mit echten Kamerabildern, sowie Abhilfe und Entscheidung: siehe `docs/m1a/README.md` (O-20).
- `PYTHONPATH=src` ist nötig, weil es keinen Installationsschritt gibt.
- Die Kameraauswahl erfolgt nur über den Index. Es gibt keine Geräteliste und keine Gerätenamen.
- Für alle Kameras einer Aufnahme gelten dieselben angeforderten Parameter.
- `--show` braucht ein grafisches Fenster (opencv-python mit GUI); unter Windows auf dem Haupt-PC manuell geprüft (19.10.2026).
- **Windows-Backends** (gemessen auf dem Haupt-PC mit einer OV9732, `../docs/m1a/README.md` §16–§17): Mit `--backend dshow` wird MJPG angefordert und gemeldet (FourCC wird bei DSHOW nach Größe und FPS gesetzt, sonst fällt DSHOW auf YUY2 mit wenigen fps zurück). Unter `msmf` lässt sich FourCC nicht setzen, das Kameraformat ist nicht sichtbar, und es traten bitgleiche Bildwiederholungen auf. DSHOW zählt virtuelle Kameras (z. B. OBS) als Index mit. Für Tests auf dem Haupt-PC wird `--backend dshow` empfohlen; für den Dell offen (M1b).
- Bildinhalte werden nicht geprüft: Schwarz- oder Wiederholungsbilder, die das Backend als gelesen meldet, werden als gültige Frames gespeichert.
- **Umgeleitete Ausgabe unter Windows** (Datei, Pipe) ist cp1252-kodiert. Zeichen außerhalb davon, etwa in Notizen oder Pfaden, erscheinen als `\uXXXX`; die Kommandozeile bricht deshalb nicht mehr ab (behoben 19.10.2026, `../docs/m1a/README.md` §15.1). Windows PowerShell 5.1 liest umgeleitete Ausgabe mit der Konsolen-Codepage (850) und verfälscht dabei Umlaute. Abhilfe für die aktuelle Sitzung: `$env:PYTHONIOENCODING = "utf-8"; [Console]::OutputEncoding = [Text.Encoding]::UTF8`, oder `cmd /c "… > datei"`. `info --json` gibt `session.json` bytegenau (UTF-8) aus.
- Weitere Grenzen: [`../docs/m1a/README.md`](../docs/m1a/README.md).
