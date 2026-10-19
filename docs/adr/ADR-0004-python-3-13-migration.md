# ADR-0004: Migration der Vision-Basis von Python 3.11 auf Python 3.13

- **Status:** Angenommen (Nutzerentscheidung vom 19.10.2026), **auf dem Windows-Haupt-PC umgesetzt und getestet; Dell und MacBook noch nicht unter Python 3.13 geprüft.** Freigabe der Migration insgesamt durch den Nutzer steht aus (Prüfung dieses Stands).
- **Ersetzt:** ADR-0003 Entscheidung 1 (Python 3.11.x als Basis). Alle übrigen Festlegungen aus ADR-0003 (isolierte `vision/.venv`, `pip` mit exakt gepinnten Anforderungsdateien, kein Build-Schritt, Paketversionen) **gelten unverändert weiter**.
- **Betroffen:** `vision/pyproject.toml`, `vision/requirements*.txt` (nur Kommentare), `vision/README.md`, `docs/m1a/windows-handover.md`, `docs/m1a/README.md` §14, `docs/06-entscheidungen-und-risiken.md` (D-10, R-23, R-25, R-27 bis R-30), `docs/07-umgebungen.md`, `CLAUDE.md`, `README.md`.

## Kontext
ADR-0003 hat am 18.10.2026 Python 3.11.x als gemeinsame Basis festgelegt und als Risiko R-23 festgehalten, dass Python 3.11 am 31.10.2027 das Support-Ende erreicht und NumPy die Version 3.11 mit 2.5 bereits aufgegeben hat. ADR-0003 empfahl, einen Wechsel vor M4 zu prüfen.

Diese Prüfung wurde vorgezogen. Eine **isolierte Untersuchung** (außerhalb von `vision/.venv`, Ergebnisse laut Nutzerangabe vom 19.10.2026, nicht im Repository abgelegt) ergab auf dem Windows-Haupt-PC:
- 260/260 Tests unter Python 3.11.9,
- 260/260 Tests unter Python 3.13.7,
- NumPy 2.4.6 und opencv-python 4.14.0.94 unter Python 3.13 lauffähig,
- keine Änderung am Produktionscode nötig,
- OpenVINO und ONNX Runtime nicht praktisch getestet.

Auf dieser Grundlage hat der Nutzer am 19.10.2026 entschieden, die Basis auf Python 3.13 umzustellen, bevorzugt Patchversion 3.13.16.

## Entscheidung
1. **Python 3.13.x** (64 Bit, Standard-Build mit GIL) ist die gemeinsame Basis für Entwicklung und Zielsystem. Bevorzugte Patchversion: **3.13.16**. `vision/pyproject.toml`: `requires-python = ">=3.13,<3.14"`.
2. **Paketversionen bleiben unverändert** (Pins aus ADR-0003): numpy 2.4.6, opencv-python 4.14.0.94, pytest 9.1.1 samt transitiven Abhängigkeiten. Keine gleichzeitige Aktualisierung von NumPy oder OpenCV. Ein Wechsel etwa auf numpy 2.5 oder opencv-python 5.x ist eine eigene, spätere Entscheidung.
3. **Nicht verwendet:** der experimentelle free-threaded Build (`python3.13t`) und der experimentelle JIT. Beide sind in 3.13 optional bzw. standardmäßig aus und bringen zusätzliches Risiko ohne nachgewiesenen Nutzen.
4. **Keine neuen Abhängigkeiten**, keine ML-Frameworks in diesem Schritt.
5. **Übergangsregel:** Solange Dell und MacBook nicht unter 3.13 geprüft sind, nutzt der Code keine Sprach- oder Bibliotheksfunktionen, die erst ab Python 3.12/3.13 verfügbar sind. So bleibt die Rückfallmöglichkeit (unten) ohne Codeänderung erhalten.

## Begründung
- **Lebensdauer:** Python 3.13 erhält laut Release-Zeitplan (PEP 719) Sicherheitsupdates bis **Oktober 2029**, Python 3.11 nur bis 31.10.2027 (PEP 664). Damit deckt 3.13 die absehbare Entwicklungs- und erste Betriebszeit ab [Termine aus den PEPs, am 19.10.2026 nicht erneut online geprüft].
- **Bibliotheksunterstützung:** NumPy unterstützt 3.11 ab 2.5 nicht mehr; für 3.13 stehen aktuelle Versionen offen. Für künftige CPU-Inferenz-Backends (ONNX Runtime, OpenVINO) ist bei einer neueren Python-Version eine längere Wheel-Verfügbarkeit zu erwarten [Annahme, nicht geprüft, siehe R-27/R-28].
- **Getestet ohne Codeänderung:** siehe Ergebnisse unten.
- **Gleiche Patchversion auf allen Rechnern möglich:** Für 3.11 gibt es nur noch Quellcode-Releases; der Windows-Haupt-PC lief mit 3.11.9, das MacBook mit 3.11.17. Für 3.13.16 liegt ein offizieller Windows-Installer vor (auf dem Haupt-PC installiert, Build vom 30.09.2026).

### Vorteile gegenüber Python 3.11
| Punkt | Python 3.11 | Python 3.13 | Nachweis |
|---|---|---|---|
| Support-Ende (Sicherheitsupdates) | 31.10.2027 | Oktober 2029 | PEP 664 / PEP 719 |
| NumPy-Unterstützung | endet mit 2.4.x | aktuelle Linien | ADR-0003, PyPI-Metadaten (18.10.2026) |
| Windows: `time.monotonic()` | `GetTickCount64()`, 15,625 ms Auflösung | `QueryPerformanceCounter()`, 100 ns | **gemessen** auf dem Haupt-PC mit `time.get_clock_info("monotonic")`, 3.11.9 vs. 3.13.16 |
| Windows-Installer | nur bis 3.11.9 | 3.13.16 verfügbar | auf dem Haupt-PC installiert |
| Interpreter-Leistung | – | Verbesserungen aus 3.12/3.13 laut Release Notes | **nicht gemessen**; keine Aussage für dieses Projekt |

Die Sitzungsuhr bleibt `time.perf_counter_ns()` (Format v1 §7). Das Aufnahmeformat ändert sich nicht. Der Vorteil bei `time.monotonic()` betrifft nur künftigen Code.

## Ergebnisse der Kompatibilitätstests (Windows-Haupt-PC, 19.10.2026)
| Merkmal | Wert |
|---|---|
| Rechner | Windows-Haupt-PC (Intel Core i7-8700K), Windows 11 Pro 25H2 (Build 10.0.26200), AMD64 – **nicht der Dell** |
| Python | 3.13.16 (`C:\Python313\python.exe`, `tags/v3.13.16:cbc944f`, MSC v.1944, 64 Bit) |
| Umgebung | `vision/.venv`, neu angelegt mit `C:\Python313\python.exe -m venv .venv` |
| Pakete (`pip freeze --all`) | colorama 0.4.6, iniconfig 2.3.1, numpy 2.4.6 (Wheel `cp313-win_amd64`), opencv-python 4.14.0.94 (Wheel `cp37-abi3-win_amd64`), packaging 26.3, pip 26.2.1, pluggy 1.7.0, Pygments 2.21.0, pytest 9.1.1 – entspricht den Pins |
| `pip check` | `No broken requirements found.` |
| NumPy-Import | `numpy 2.4.6` aus `.venv`, einfache Rechenprobe ok (mit `-W error`) |
| OpenCV-Import | `cv2 4.14.0` aus `.venv`; PNG-Kodierung/-Dekodierung 1280 × 720 verlustfrei identisch; Build-Info: Media Foundation YES, DirectShow YES, FFMPEG YES, GUI WIN32UI (mit `-W error`) |
| Testsuite | `.venv\Scripts\python.exe -m pytest` → **260 passed** (19,2 s) |
| Testsuite `-W error` | `.venv\Scripts\python.exe -m pytest -W error -q` → **260 passed** (19,1 s) |
| CLI | `python -m localdarts_vision --help` → Exit-Code 0 |
| Commit | `3310df1` + nicht committete Änderungen dieses Schritts (nur Konfiguration und Dokumentation) |
| Nicht getestet | Kamera (bewusst, nicht Teil des Auftrags), OpenVINO, ONNX Runtime, Dell, MacBook |

Laufzeiten sind nur indikativ für den Haupt-PC (3.11.9 am 19.10.2026: 21,2 s; nicht unter gleichen Bedingungen verglichen, keine Leistungsaussage).

## Stand je Rechner
| Rechner | Python 3.13 | Status |
|---|---|---|
| MacBook (Apple M1 Pro, macOS) | nicht installiert/geprüft | Bisher 3.11.17 (Homebrew). Umstellung erst bei der nächsten Arbeit auf dem MacBook: `brew install python@3.13`, `.venv` neu anlegen, Tests. Verfügbarkeit von numpy-2.4.6-Wheels für macOS arm64/cp313 vorher prüfen [Annahme: vorhanden]. |
| Windows-Haupt-PC (Intel i7-8700K, Windows 11) | **3.13.16, getestet** | Umgestellt am 19.10.2026 (siehe oben). Python 3.10, 3.11 und 3.12 bleiben unverändert installiert. |
| Dell OptiPlex 3090 (Intel i3-10100, Windows 11 Pro) | nicht installiert/geprüft | Prüfung vor bzw. mit M1b: gleiche Patchversion 3.13.16 installieren, `.venv` anlegen, Tests, Importtests. **Ergebnisse vom Haupt-PC gelten nicht für den Dell** (`docs/07-umgebungen.md`). |

**Die Migration ist bisher nur auf dem Windows-Haupt-PC praktisch getestet.**

## Risiken und Einschränkungen
- **R-27 OpenVINO unter 3.13 nicht praktisch getestet.** Wheel-Verfügbarkeit für `cp313-win_amd64`, Verhalten auf dem i3-10100 und Zusammenspiel mit numpy 2.4.6 sind offen. Prüfung in einer isolierten Umgebung, wenn ein ML-Verfahren in M2/M3 konkret wird. Keine Installation in diesem Schritt.
- **R-28 ONNX Runtime unter 3.13 nicht praktisch getestet.** Wie R-27.
- **R-29 Offline-Betrieb und Telemetrie:** Das fertige System muss ohne Internet laufen. OpenVINO enthält nach bisherigem Kenntnisstand eine optionale Telemetrie-Komponente [Annahme, bei der Prüfung von R-27 am Paket verifizieren]. Sie muss im fertigen System nachweislich deaktiviert sein bzw. darf keine Daten übertragen (Leitplanke „keine Telemetrie“). Offline-Betrieb und ausbleibende Netzwerkverbindungen sind bei der späteren Integration zu prüfen (z. B. Test ohne Netzwerk, Beobachtung ausgehender Verbindungen).
- **ThrowVision bleibt isolierte M2-Baseline** (ADR-0002, D-1/D-2). Diese Migration betrifft nur die eigene `vision/.venv`. Welche Python-Version die separate ThrowVision-Testumgebung braucht, wird in M2 unabhängig festgestellt; Fremdcode und Gewichte kommen weiterhin nicht ins Repository.
- **R-30 Dell und MacBook ungeprüft** (siehe oben). Abweichungen der Patchversion zwischen Rechnern sind möglich (Homebrew); jedes Testprotokoll nennt die Version (pytest-Kopfzeile).
- **Windows-Installer-Verfügbarkeit:** Sobald 3.13 in die reine Sicherheitsphase wechselt, gibt es voraussichtlich – wie bei 3.11 – keine neuen Windows-Installer mehr [Annahme]. 3.13.16 ist dann ggf. eine der letzten binären Patchversionen; für Dell und Haupt-PC sollte dieselbe Version verwendet werden.
- **`requires-python` wird nicht automatisch erzwungen:** Es gibt keinen Installationsschritt des eigenen Pakets (ADR-0003), pip prüft die Angabe daher nicht. Eine mit falscher Version angelegte `.venv` fällt nur über `--version` bzw. die pytest-Kopfzeile auf. Die Anleitungen verlangen deshalb diese Prüfung.
- **numpy 2.4.x** bleibt gepinnt, obwohl unter 3.13 neuere Linien möglich wären. Das ist beabsichtigt (eine Änderung zur Zeit); eine spätere Aktualisierung ist eine eigene Entscheidung mit Testlauf auf allen Rechnern.
- **Isolierte Voruntersuchung mit 3.13.7, Umsetzung mit 3.13.16:** Die Ergebnisse dieser Umsetzung oben beziehen sich auf 3.13.16; die Voruntersuchung ist nur laut Nutzerangabe dokumentiert.

## Rückfallmöglichkeit auf Python 3.11
Die Paket-Pins sind mit 3.11 und 3.13 vereinbar, der Code nutzt keine 3.12+-Funktionen (Übergangsregel). Rückfall ohne Codeänderung:
1. `vision/pyproject.toml`: `requires-python = ">=3.11,<3.12"` (bzw. diese Änderung per Git zurücknehmen).
2. In `vision\`: `Remove-Item -Recurse -Force .venv`, dann `py -3.11 -m venv .venv` (Windows; auf dem Haupt-PC ist 3.11.9 unter `C:\Python311` weiterhin installiert) bzw. `python3.11 -m venv .venv` (macOS).
3. `.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`, Testsuite ausführen.
4. Entscheidung dokumentieren (ADR-0004 auf „zurückgenommen“ setzen).

Die gesicherte Paketliste der früheren 3.11-Umgebung (`pip freeze --all`: zusätzlich setuptools 65.5.0 aus `ensurepip` von 3.11) entsprach exakt den Pins; es gingen beim Neuanlegen keine Informationen verloren.

## Konsequenzen
- Neue Umgebungen werden mit Python 3.13 angelegt (`py -3.13 -m venv .venv` bzw. `python3.13 -m venv .venv`); Anleitungen sind angepasst.
- R-23 (Support-Ende 3.11) ist für die eigene Umgebung erledigt, sobald alle drei Rechner umgestellt sind; R-25 (`time.monotonic()`-Auflösung) entfällt unter 3.13 für Windows, die Sitzungsuhr bleibt dennoch `perf_counter_ns`.
- Vor der ersten Nutzung eines ML-Backends ist dessen 3.13-Kompatibilität in einer isolierten Umgebung nachzuweisen (R-27/R-28) und vor einer Abhängigkeitsaufnahme freizugeben.
