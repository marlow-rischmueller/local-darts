# ADR-0003: Python 3.11 als gemeinsame Basis und Abhängigkeitsverwaltung der Vision-Werkzeuge

- **Status:** Angenommen (Python-Version: Nutzerentscheidung vom 18.10.2026; Abhängigkeitsverwaltung und Versionen: technische Festlegung in M1a Schritt 1, zur Prüfung durch den Nutzer). **Entscheidung 1 (Python 3.11.x) am 19.10.2026 abgelöst durch [ADR-0004](ADR-0004-python-3-13-migration.md) (Python 3.13.x).** Die übrigen Festlegungen (isolierte `.venv`, `pip` mit exakten Pins, kein Build-Schritt, Paketversionen) gelten weiter.

> **Hinweis (19.10.2026):** Dieses ADR bleibt als Nachweis der ursprünglichen Entscheidung unverändert stehen. Aussagen zu Python 3.11 (Basis, `requires-python = ">=3.11,<3.12"`, Installationswege) sind historisch; maßgeblich für die Python-Version ist ADR-0004. Die Paket-Pins in Abschnitt 4 sind unverändert gültig und wurden unter Python 3.13.16 erneut getestet (ADR-0004).
- **Betroffen:** `vision/` (erster Code im Repository), `docs/m1a/README.md`, `docs/06-entscheidungen-und-risiken.md` (D-7)

## Kontext
Mit M1a entsteht der erste Python-Code (Aufnahme/Replay). Entwickelt wird auf macOS (MacBook), später zusätzlich auf einem Windows-11-Haupt-PC (ein anderer Rechner als der Dell, `docs/07-umgebungen.md`); Zielsystem ist der Dell OptiPlex 3090 SFF unter Windows 11 Pro (i3-10100, keine dedizierte GPU). Der M1a-Plan (`docs/m0/06-m1a-aufnahme-replay-plan.md` §5) sieht als Abhängigkeiten nur `opencv-python`, `numpy` und für Tests `pytest` vor.

## Entscheidung
1. *(Abgelöst am 19.10.2026 durch ADR-0004: Python 3.13.x.)* **Python 3.11.x** ist die gemeinsame Basis für macOS- und Windows-Entwicklung und das Zielsystem (Nutzerentscheidung). Begründung des Nutzers: breite Unterstützung durch OpenCV und NumPy, gute Kompatibilität mit CPU-basierten ML-Bibliotheken, bewährte Umgebung, geeignet für die Zielhardware.
2. **Isolierte virtuelle Umgebung** je Komponente: `vision/.venv` (in `.gitignore`), angelegt mit `python3.11 -m venv` bzw. `py -3.11 -m venv`. Keine systemweiten Paketinstallationen, keine Änderung der globalen Python-Konfiguration.
3. **Abhängigkeitsverwaltung ohne Zusatzwerkzeuge:** `pip` mit exakt gepinnten Anforderungsdateien:
   - `vision/requirements.txt`: Laufzeit (`numpy`, `opencv-python`),
   - `vision/requirements-dev.txt`: zusätzlich `pytest` **und dessen transitive Abhängigkeiten**, ebenfalls gepinnt.

   Begründung: Das ist der einfachste plattformübergreifende Weg, enthält keine weiteren Tools (kein Poetry, uv oder pip-tools) und bleibt reproduzierbar. `vision/pyproject.toml` enthält nur Metadaten und die pytest-Konfiguration; es gibt keinen Build- oder Paketierungsschritt. Seit M1a Schritt 2 (18.10.2026) begrenzt `requires-python = ">=3.11,<3.12"` die Basis ausdrücklich auf 3.11.x (Nutzervorgabe); die gepinnten Pakete sind damit vereinbar. Die Kommandozeile wird ohne Installation mit `PYTHONPATH=src` aufgerufen (`vision/README.md`).
4. **Gepinnte Versionen** (PyPI-Metadaten abgerufen am 18.10.2026):

   *Ergänzung 19.10.2026 (ADR-0004):* Unter Python 3.13.16 auf Windows installiert pip dieselben Versionen; numpy über das Wheel `cp313-win_amd64`, opencv-python über das abi3-Wheel. macOS-Wheels für cp313 sind nicht geprüft.

   | Paket | Version | Lizenz (laut PyPI) | Python-3.11-Wheels | Zweck |
   |---|---|---|---|---|
   | numpy | 2.4.6 (2026-05-18) | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | macOS arm64/x86_64, win_amd64 (cp311) | Bilddaten |
   | opencv-python | 4.14.0.94 (2026-07-29) | Apache 2.0 | abi3-Wheels (cp37+) für macOS 13+ arm64, macOS 14+ x86_64, win_amd64 | PNG-Kodierung, später Kamerazugriff |
   | pytest | 9.1.1 (2026-06-19) | MIT | reines Python | Tests (nur Entwicklung) |
   | iniconfig | 2.3.1 | MIT | reines Python | pytest-Abhängigkeit |
   | packaging | 26.3 | Apache-2.0 OR BSD-2-Clause | reines Python | pytest-Abhängigkeit |
   | pluggy | 1.7.0 | MIT | reines Python | pytest-Abhängigkeit |
   | pygments | 2.21.0 | BSD-2-Clause | reines Python | pytest-Abhängigkeit |
   | colorama | 0.4.6 (nur Windows) | BSD (PyPI-Klassifikator; Lizenzfeld leer) | reines Python | pytest-Abhängigkeit unter Windows |

   Hinweis: Laut Projektbeschreibung auf PyPI enthalten alle opencv-python-Wheels **FFmpeg (LGPL-2.1)**; Qt 5 (LGPL-3.0) steckt nur in den Linux-Wheels mit GUI. Weitere gebündelte Binärdateien listet `LICENSE-3RD-PARTY.txt` des Projekts auf. Diese Lizenzen sind vor einer Weitergabe des Produkts gesondert zu prüfen (D-3, O-13). Für die lokale Entwicklung ist das unkritisch.

5. **Bewusst nicht gewählt:**
   - **numpy 2.5.x:** verlangt Python ≥ 3.12 und ist damit mit der Basisentscheidung nicht vereinbar.
   - **opencv-python 5.0.0.93:** neue Hauptversion (erste Veröffentlichung 02.07.2026) mit möglichen API-Änderungen. Die 4.x-Linie ist konservativer („keine riskanten Updates“) und bleibt näher an dem, was die untersuchten Fremdprojekte nutzen [Annahme]. Ein Wechsel auf 5.x wäre eine eigene Entscheidung.
   - **opencv-python-headless:** würde die optionale Vorschau (M1b) ausschließen. Beide Pakete dürfen nie gleichzeitig installiert sein (Paketkonflikt).

## Konsequenzen und Risiken
- **Lebensdauer von Python 3.11** *(→ mit ADR-0004 vorgezogen umgesetzt: Wechsel auf 3.13 am 19.10.2026)*: Laut PEP 664 bzw. endoflife.date endet die Unterstützung (Sicherheitsupdates) am **31.10.2027**. NumPy hat 3.11 bereits mit 2.5 (Juni 2026) aufgegeben. Weitere Bibliotheken werden folgen; neue Versionen, etwa für ONNX Runtime oder OpenVINO in M2–M5, sind dann für 3.11 möglicherweise nicht mehr verfügbar. **Empfehlung:** Vor M4 (Integration in die eigene Anwendung), spätestens Mitte 2027, einen Wechsel auf eine neuere Python-Version prüfen (eigener ADR). Der Code nutzt keine 3.11-spezifischen Eigenheiten, die einen Wechsel erschweren. → Risiko R-23.
- **Windows-Installer:** python.org bietet für 3.11 seit der Sicherheitsphase nur noch Quellcode-Releases an. Der letzte Windows-Installer ist nach bisherigem Kenntnisstand **3.11.9** [Annahme, auf dem Windows-PC prüfen]. macOS (Homebrew) nutzt derzeit 3.11.17. Patchversionen können sich also zwischen den Plattformen unterscheiden. Das ist für die Tests unkritisch, wird aber in jedem Testprotokoll mit ausgegeben (pytest-Kopfzeile).
- **Uhr unter Windows:** `time.monotonic()` hat unter Windows bis Python 3.12 nur etwa 15,6 ms Auflösung. Deshalb wird für Zeitstempel `time.perf_counter_ns()` verwendet (`docs/formats/recording-v1.md` §7).
- **Reproduzierbarkeit:** Exakte Versionen sind gepinnt, Hashes (`--require-hashes`) vorerst nicht. Das wäre ein späterer, kleiner Schritt für Release-Builds auf dem Dell (M9).
- **Aktualisierung:** Versionen ändern sich nur bewusst: neue Pins in beiden Dateien, Testlauf auf macOS und Windows, Eintrag in diesem ADR oder einem Nachfolger.

## Bereitstellung von Python 3.11 (Stand 18.10.2026; historisch, aktuelle Anleitung für 3.13 in `vision/README.md` und ADR-0004)
- **macOS (MacBook):** Python 3.11 war nicht vorhanden (nur System-Python 3.9.6 und ein von einem früheren `uv` hinterlassenes CPython 3.12.11). Nach Freigabe durch den Nutzer wurde es per `brew install python@3.11` (3.11.17) installiert. Homebrew legt dabei nur `python3.11` an; `python3` bleibt das System-Python 3.9.6. Rückbau: `brew uninstall python@3.11`.
- **Windows 11 (Haupt-PC, später Dell):** offizieller python.org-Installer 3.11.x (64 Bit) oder `winget install --id Python.Python.3.11 -e`, Option „Add to PATH“ nicht nötig, Aufruf über den Launcher `py -3.11`. Schritte siehe `docs/m1a/windows-handover.md` und `vision/README.md`. Auf Windows noch nicht durchgeführt (Stand 18.10.2026).
