# M0 / Aufgabe 2 – Befunde je Repository

**Belegkennzeichnung**
- **[Code]** im Quellcode nachgewiesen (Link auf gepinnten Commit)
- **[Doku]** Aussage aus README/Dokumentation, nicht im Code überprüft
- **[Annahme]** technisch plausible Schlussfolgerung, nicht belegt
- **[Offen]** nicht überprüft / nicht überprüfbar ohne Ausführung oder Hardware

Keine der Aussagen beruht auf einer Ausführung fremden Codes. **Es liegen keine Messwerte vor.** Alle Bewertungen zu Genauigkeit und Geschwindigkeit sind deshalb [Annahme] oder [Offen].

---

## 1. ThrowVision – kashiwagiren/ThrowVision
Commit `02ec1c6` · Basis-URL: `https://github.com/kashiwagiren/ThrowVision/blob/02ec1c658b5f0456a75e8e63c0e3b838ad9e8b28/`

### A. Allgemeines
- Zweck: vollständiges Auto-Scoring mit 3 USB-Kameras, Desktop-App (Electron) bzw. Browser-UI, Spielmodi X01/Cricket/Count-Up, Statistik, Match-Review [Doku][Code].
- Stand: Version 1.4.1 laut `package.json` [Code]; 109 Commits, **1 Autor**, Commits 20.03.–21.04.2026; GitHub: 0 Sterne, 1 Fork [Code/API].
- Sprachen/Bibliotheken: Python (Flask, Flask-SocketIO, OpenCV, NumPy, OpenVINO, PyYAML, pyserial, psutil; optional Ultralytics), Electron, Vanilla-JS-Frontend [Doku: README-Installationsbefehl][Code].
- Umfang [Code]: `server.py` 4.959 Zeilen, `detector.py` 1.705, `scorer.py` 893, `calibrator.py` 777, `frontend/app.js` 6.828.

### B. Treffererkennung (hybrid)
- **Neue Darts** [Code `detector.py` `_step_wait` ab Z. 730]: Grauwert-Differenz gegen Referenzbild in kleiner „Motion“-Auflösung (Board-Maske), Stabilitätsprüfung per Template-Korrelation über N Frames (`stable_frames`, Standard 10), Hand-Erkennung über großflächige Änderung mit Hysterese (≥ 4 Frames), Neuaufnahme der Referenz bei > 30 % Änderung. Zusätzlich adaptiver MOG2-Hintergrund.
- **Blob-Klassifikation** [Code `_classify_blobs` Z. 899]: Flächenschwellen Dart/Hand, Bevorzugung der „neuesten“ Kontur über Abstand zu bereits gewerteten Spitzen.
- **Spitzenlokalisierung**:
  - ML zuerst [Code `_extract_dart` Z. 1129, `_pose_tip_detect` Z. 980]: YOLO11n-Pose-Modell (ein Keypoint „tip“) über OpenVINO auf dem **Rohbild**; Keypoint → Homographie → mm; Filter: Sichtbarkeit ≥ 0,3, Radius ≤ 200 mm, Abstand zu alten Darts.
  - Klassischer Fallback [Code `_line_fit_tip` Z. 1225]: Differenzkontur im Rohbild, `cv2.fitLine`, Endbereich entlang der Achse, Entscheidung Spitze/Flight über Abstand zum Boardzentrum im entzerrten Raum (Fallback im Rohbild), Plausibilitätsprüfung (Spitze ≤ 205 mm Radius), Extrapolation bei dunklen Segmenten, Konfidenzmarkierung `LINE_FIT` vs. `LINE_FIT_WEAK`.
  - Letzter Fallback: Konturpunkt nächst dem Boardzentrum (`WARPED`).
- **Inferenzhäufigkeit** [Code]: Das Pose-Modell wird **nur bei erkanntem Dart** aufgerufen (einmal je Kamera und Dart), nicht pro Frame. Inferenzzeit wird geloggt (`[POSE] … infer=…ms`).
- **Fehldetektionen** [Code]: Cooldown-Frames, Ausschlussmasken um gewertete Darts, Hand-/Takeout-Zustand, Bounce-out-Bestätigungsverzögerung (`confirm_seconds`), Ausreißerverwerfung in der Fusion. Practice-/X01-Review mit „Bestätigen / Korrigieren / Fehlalarm / verpassten Dart ergänzen“ [Code `accuracy_stats.py`][Doku].
- **Latenz** [Code `config.py`]: Standardprofil `stable_frames=10`, `collect_seconds=1,4`, `confirm_seconds=2,5` → rechnerisch mehrere Sekunden bis zur endgültigen Wertung; Profil „HIGH“ 6 Frames/0,75 s/1,0 s. **Nicht gemessen.**

### C. Kameras
- 3 Kameras (`num_cameras=3`), beliebige USB-UVC-Kameras [Code `config.py`].
- Öffnen über **DirectShow, dann Media Foundation**, MJPEG bevorzugt, Auflösungs-/FPS-Leiter, ein Lesethread je Kamera, alle Kameras zuerst öffnen, dann Streams starten [Code `detector.py` Z. 328 ff.]. Auflösung per Einstellung wählbar, u. a. 1280×720 [Code `server.py` Z. 724 ff.].
- Standard-Auflösung im Code 1920×1080 [Code]; OV9732 liefert (Annahme) max. 1280×720 → Einstellung auf 1280×720 nötig, sonst wird hochskaliert [Code `_grab`: `cv2.resize` auf Konfigurationsauflösung].
- Kamera-Ausfall: nach 150 aufeinanderfolgenden Lesefehlern „inaktiv“, Wiederaufnahme bei Erfolg [Code].
- **Fusion** [Code `scorer.py` `consensus` Z. 304; `server.py` ab Z. 4348]: (1) Schnittmenge der auf die Boardebene projizierten Differenzmasken aller Kameras („Cross-camera mask intersection“), (2) Mehrheitsentscheid der Segmentlabels mit Methodengewichten, (3) Ausreißerverwerfung (> 40 mm), (4) qualitätsgewichteter Mittelwert, (5) Ring-/Draht-Korrekturen, (6) **Einzelkamera-Fallback** [Code Z. 657–682].
- Verdeckte Spitzen: indirekt über Masken-Schnittmenge und Mehrheitsentscheid; kein explizites Unsicherheitsergebnis, das eine Buchung verhindert [Code].
- Synchronisierung: keine Hardware-Sync; „neuester Frame“ je Thread, Sammelfenster `collect_seconds` [Code]. Zuordnung über OpenCV-Index (`--cameras 0,1,2`) [Code].

### D. Kalibrierung
- **Linse** [Code `lens_calibrator.py`]: Schachbrett, Abdeckungs-Heatmap, `cv2.calibrateCamera`, Entzerrung jedes Frames.
- **Board** [Code `calibrator.py`]: 4- oder 8-Punkt-Homographie (Doppel-Außenring + Triple-Außenring an definierten Drahtwinkeln), RANSAC, mm-Homographie gespeichert, Radial-Bias-Korrektur, „Wobble“-Korrektur.
- **Automatische Hilfen**: HSV-Rot/Grün-Ellipsen (`auto_ellipse.py`), Anker-Verfeinerung an Drähten/Ringen (`anchor_refine.py`), ORB-Feature-Profile bekannter Aufbauten (`board_profile.py`), **ML-Kalibrierung** mit YOLO11m-Detektor (Klassen `20`, `3`, `bull`, `cal`, `cal1–3`) [Code `ml_calibration.py`, `models/calibration/…/metadata.yaml`].
- Wiederkalibrierung: Einstellung „Auto-Kalibrierung beim Start“ / „bei Kamerawechsel“ [Code `config.py`].

### E. Plattformen
- Windows: „tested“ [Doku]; Kamera-Backends DSHOW/MSMF [Code]; PyInstaller- + Electron-NSIS-Installer [Code `package.json`, `throwvision.spec`].
- macOS: Live-Kameras werden voraussichtlich **nicht** geöffnet, da nur DSHOW/MSMF versucht werden [Annahme aus Code]. Es gibt keinen Video-/Replay-Eingang (`--demo`, `--cameras`, `--fps`, `--no-detection`, `--port`) [Code Z. 4911 ff.].
- Hardware: „CPU-based OpenCV only, GPU not required“ [Doku]; OpenVINO-Gerät CPU/GPU/AUTO wählbar [Code].

### F. Wiederverwendung
- Gute Grenzziehung im Prinzip (Detector findet Kandidaten, Scorer fusioniert, Game-Engine kennt keine Kameras) [Doku `ARCHITECTURE.md` §14][Code].
- Aber: Orchestrierung, Erkennungsschleife, Spielablauf, Einstellungen und API in **einer** Datei `server.py`; viele globale Zustände [Code].
- Tests: 39 Testfunktionen für Bot, Statistik und Match-Review – **keine Vision-/Kalibrier-/Fusions-Tests** [Code `tests/`].
- Integration: `detector.py`, `calibrator.py`, `scorer.py`, `lens_calibrator.py`, `openvino_inference.py` sind als Module herauslösbar [Annahme]; Aufwand mittel.

### G. Lizenz
- `LICENSE`: **MIT**, „Copyright (c) 2025 kashiwagiren“ [Code].
- Modellgewichte im Repo: `models/tip/…` (YOLO11n-Pose, OpenVINO IR, ≈ 5,5 MB) und `models/calibration/…` (YOLO11m, ≈ 40 MB); `metadata.yaml` enthält jeweils `license: AGPL-3.0 License (https://ultralytics.com/license)` [Code]. Trainingsdaten (Pfade `/content/datasets/tip-2-26`, `cal-23`) sind **nicht** veröffentlicht [Code].
- Laufzeit-Inferenz nutzt nur `openvino` (Apache-2.0) [Code `openvino_inference.py`]; Ultralytics (AGPL-3.0) nur im optionalen Legacy-Verifier, der ohne `.pt`-Datei deaktiviert bleibt (`.pt` ist per `.gitignore` ausgeschlossen) [Code `yolo_verifier.py`].
- Details und Folgen: [`04-lizenzbewertung.md`](04-lizenzbewertung.md).

### ML-Zusatzprüfung
| Aspekt | Befund |
|---|---|
| Gewichte verfügbar | Ja, im Repo (OpenVINO IR, FP16-Export, Eingabe 1280×736) [Code] |
| Gewichtslizenz | AGPL-3.0-Vermerk aus Ultralytics-Export [Code]; Rechtsfolgen nicht abschließend beurteilt, siehe vorläufige Lizenzbewertung |
| CPU-Kompatibilität | OpenVINO-CPU-Plugin auf x86-64 [Annahme, Standard]; Gerät „AUTO/GPU“ könnte die integrierte UHD 630 nutzen [Offen] |
| Backends | OpenVINO (Runtime); Export aus Ultralytics; ONNX-Export technisch möglich, aber nicht vorhanden [Annahme] |
| Performance | **Nicht gemessen.** Grobe Abschätzung: YOLO11n-Pose bei 1280×736 im Bereich von ca. 50–200 ms je Aufruf auf einer 4-Kern-CPU ohne dGPU; YOLO11m (Kalibrierung, einmalig) eher im Sekundenbereich. [Annahme – muss in M2 gemessen werden] |
| Optimierung | INT8-Quantisierung (OpenVINO NNCF) mit eigenem Kalibrierdatensatz, kleinere Eingabe, ROI-Zuschnitt um die Differenzkontur, Parallelisierung über 3 Kameras [Annahme; jeweils zu messen] |
| Abhängigkeiten | `openvino` (pip, ≈ große Binärpakete), PyYAML; keine CUDA-Pflicht [Code] |
| Domänenrisiko | Training auf fremden Kameras/Board/Licht; Übertragbarkeit auf OV9732 + Blade 6 + Plasma Ice ist [Offen]. Tip-Modell heißt „…1280-720…“, passt also zur 720p-Auflösung [Code: Dateiname/imgsz]. |

### Fazit ThrowVision
Funktional der nächstliegende Kandidat; klassischer und ML-Pfad nebeneinander, Windows-orientiert, Anwendungscode unter MIT. Für eine Übernahme fehlen Tests, Replay und modulare Struktur; die Fusion kann im Zweifel eine Buchung erzeugen; Modellgewichte haben einen AGPL-Vermerk (Lizenzstatus vorläufig ungeklärt, die MIT-Lizenz des Codes gilt nicht automatisch für die Gewichte). **Status:** bevorzugte Test-Baseline (D-1); Integrationsentscheidung offen (M3).

---

## 2. AIDarts – raphael-mendes-dev/AIDarts
Commit `9dad0d9` · Basis-URL: `https://github.com/raphael-mendes-dev/AIDarts/blob/9dad0d9136e340055069aab400fcd50f9f1836a4/`

### A. Allgemeines
- Zweck: 3-Kamera-Dart-Scoring mit X01-UI [Doku][Code]. 35 Commits, 1 Autor, 19.03.–02.04.2026 [Code]. README verweist auf `github.com/Palhera/AIDarts` als Klon-URL (abweichender Account) [Doku].
- Python/FastAPI-Backend (≈ 950 Zeilen), Vanilla-JS-Frontend; Abhängigkeiten: fastapi, uvicorn, opencv-python-headless, onnxruntime, numpy, Pillow, scipy, linuxpy [Code `requirements.txt`].
- Entwickelt laut README auf **Qualcomm QRB2210 (Arduino UNO Q, 2 GB) mit 3 × OV9732 an einem USB-Hub** und Autodarts-3D-Druck-Halterungen [Doku] – also nominell unserer Kamerahardware.

### B. Treffererkennung (ML)
- **ONNX-Modell**: U-Net v2 (depthwise separable), Eingabe = 3 Kamerabilder als **9-Kanal-Tensor** (je 192×192 Standard), Ausgabe = Dart-Anzahl (0–3) + Heatmap mit Spitzen-Keypoints, Subpixel-Verfeinerung [Code `backend/detector.py`].
- Kameras werden vorher per Homographie in eine Normansicht entzerrt und maskiert [Code `api.py` `_warp_crop_mask`].
- Neue Darts: Mittelwert der Absolutdifferenz gewarpter Bilder > 2,0 → Inferenz im nächsten Zyklus; periodische Neubewertung alle 3 s, wenn Darts stecken (Erkennung des Herausziehens) [Code `api.py` Z. 371 ff.].
- **Das Modell `dart_keypoints.onnx` ist nicht enthalten** [Doku][Code]; ohne Modell ist die Erkennung nicht funktionsfähig.

### C. Kameras
- Ein Thread je Kamera; Linux: `linuxpy` direkt auf V4L2 mit MJPEG 640×480; Windows/macOS: `cv2.VideoCapture(index)` **ohne** Formatvorgabe; Bildrate auf 15 fps gedrosselt [Code `api.py` Z. 32, 206 ff.].
- Fusion: **implizit im Modell** (alle 3 Ansichten gemeinsam) [Code] – konzeptionell stark bei Verdeckung, aber nur mit einem auf exakt dieser Kamerageometrie trainierten Modell [Annahme]. „3 cameras required“ [Doku].

### D. Kalibrierung
Manuell: 4 Ziehpunkte einer Draht-Overlay-SVG je Kamera, 4-Punkt-Homographie, 18°-Rotationsknöpfe [Doku][Code].

### E. Plattformen
Python 3.10+, Linux/macOS/Windows laut README [Doku]; unter Windows ohne MJPEG-Vorgabe [Code] → Bandbreitenprobleme bei 3 Kameras möglich [Annahme].

### F. Wiederverwendung
`detector.py` ist bewusst als „copy this file + ONNX model“ gestaltet [Code]; ohne Modell wertlos. Keine Tests.

### G. Lizenz
**GPL-3.0** [Code `LICENSE`]; `linuxpy` GPL-3.0-or-later [PyPI]. Modellgewichte: nicht verfügbar, Lizenz unbekannt [Offen].

### ML-Zusatzprüfung
| Aspekt | Befund |
|---|---|
| Gewichte | **Nicht verfügbar** |
| CPU | ONNX Runtime CPU; README nennt CPU-Inferenz auf QRB2210 [Doku] |
| Performance | kleine Eingabe (192²) spricht für geringe CPU-Last [Annahme]; nicht prüfbar |
| Fazit | Erkenntnis: Multi-View-Fusion im Netz ist ein interessantes Prinzip; Projekt ist ohne Modell und wegen GPL nicht übernehmbar. Nützlich als Erfahrungsquelle zu **3 × OV9732 an einem Hub** (nach Rückfrage beim Autor). |

---

## 3. OpenDartboard – OpenDartboard/OpenDartboard
Commit `c919ef8` · Basis-URL: `https://github.com/OpenDartboard/OpenDartboard/blob/c919ef85998f77789ee99b0a57253d6dbd82b4bb/`

### A. Allgemeines
- Zweck: „Headless Scorer“ auf Raspberry Pi Zero 2 W mit 3 Kameras, Ausgabe über WebSocket-API [Doku]. README-Banner: „early development and not ready for production use“ [Doku].
- 142 Commits, 1 Autor, 27.05.–31.07.2025; seither inaktiv [Code]. 21 Sterne, 7 Forks [API].
- C++17, OpenCV, GStreamer, nlohmann/json, cpp-httplib; Build in Docker/Debian, `.deb` für arm64, systemd/udev [Code `CMakeLists.txt`, `apt-packages.txt`].

### B. Treffererkennung (klassisch, unfertig)
- Bewegung → Frame-Mittelung → Differenz zum Hintergrund → Morphologie → Anteil geänderter Pixel ≥ 0,22 % ⇒ Zustand `DART_1..3` [Code `dart_processing.cpp` Z. 375].
- Spitze = Punkt der konvexen Hülle mit größtem Abstand zum Schwerpunkt der größten Kontur [Code Z. 121–137].
- Scoring je Kamera über Ellipsen-Ringtests und Drahtwinkel [Code `score_processing.cpp`].
- **Fehlerbehandlung problematisch** [Code]: ohne Orientierung wird „Segment 20“ angenommen (Z. 100); ohne Konsens wird die erste Kamera genommen (Z. 272); ohne Ergebnis wird `MISS` gemeldet (Z. 285).
- ML: `src/detector/ai/*.test` (YOLO über ncnn) nicht im Build; `models/dart.bin`/`dart.param` sind **leere Dateien (0 Byte)** [Code].

### C. Kameras
3 Kameras, V4L2 (`CAP_V4L2`) mit MJPEG; Skript `lock_cams.sh` fixiert 640×360@10 fps [Code]. Fusion: Label-Mehrheit (≥ 2 Kameras), sonst erste Kamera [Code]. Keine Verdeckungslogik.

### D. Kalibrierung (vollautomatisch – stärkstes Merkmal)
Pipeline je Kamera [Code `geometry_calibration.cpp` ab Z. 25]: ROI → Rot/Grün-Farbsegmentierung → Bull-Erkennung → Masken → Ellipsen der Ringe → **Drahterkennung** (Hough bzw. Ensemble) → Ring-Draht-Schnittpunkte → `solvePnP`-Rektifizierung → **Orientierung** über „Clip-Wires“ der Spinne und eine „Star-Camera“-Heuristik zur Lage der 20 [Code `orientation_processing.cpp` ab Z. 179]. Kalibrierung wird beim Start aus 30 gemittelten Frames berechnet [Code]. Die Orientierungsheuristik setzt eine bestimmte Spinnen-/Kameraanordnung voraus [Annahme] – Eignung für Winmau Blade 6 [Offen].

### E. Plattformen
Nur Linux (V4L2, GStreamer, systemd, `system("mkdir -p …")`) [Code]. Windows-Portierung: Kamera-Layer, Build und Dienste neu [Annahme: hoher Aufwand]. macOS: nicht unterstützt.

### F. Wiederverwendung
Gut gegliederte Kalibrierschritte und Plugin-Schnittstelle `DetectorInterface` [Code/Doku `docs/detectors.md`]. Keine Tests. **Drei synchrone 3-Kamera-Mockvideos** (`mocks/cam_{1,2,3}.mp4`, je ≈ 45 MB, laut README 1280×720) [Code/Doku] – wertvoll als hardwarefreies Testmaterial (nur lokal, GPL).

### G. Lizenz
**GPL-3.0** [Code]. Abhängigkeiten: nlohmann/json (MIT), cpp-httplib (MIT) [Code: CMake-Kommentar], GStreamer (LGPL) [Annahme].

---

## 4. opencv-steel-darts – hanneshoettinger/opencv-steel-darts
Commit `f079e7d` · Basis-URL: `https://github.com/hanneshoettinger/opencv-steel-darts/blob/f079e7dc5677178b886f425aad8dc557f2563196/`

- **A:** Historisches Projekt (2017–2019, 10 Commits), Raspberry Pi 3 + **2** Webcams; README: „not ready to work out of the box“ [Doku]. Python 2 + OpenCV 2.4 (`import cv2.cv`, `print`-Anweisungen) [Code]. 294 Sterne – meistzitierte Referenz [API].
- **B (klassisch):** Differenzbild → Blur → `goodFeaturesToTrack` (Harris) → Eckenfilter → Linien-Extremum als Spitze → Transformation → Segment [Code `DartsRecognition.py` ab Z. 127]. Spielregeln (501, Double-Out) im selben Code [Code].
- **C:** 2 Kameras; „Fusion“: bei gleichem Ergebnis übernehmen, sonst die Kamera mit mehr Ecken [Code Z. 227 ff.]. README nennt USB-Bandbreitenprobleme bei der zweiten Kamera [Doku].
- **D:** Ellipse finden, Ellipse→Kreis-Transformation, Hough-Linien der Segmentgrenzen, Schnittpunkte als Quellpunkte für Perspektivtransformation [Doku][Code `Calibration_1.py`]. Hinweise: Zahlenring nahe Doppel-Draht stört; LED-Kasten gegen Schatten [Doku].
- **E:** Raspberry Pi/Windows-DLLs (`opencv_ffmpeg2412*.dll` im Repo) [Code]; heute nicht lauffähig ohne Portierung [Annahme].
- **F:** Monolithisch, keine Tests, GUI vermischt [Code].
- **G:** **GPL-3.0** [Code]; mitgelieferte FFmpeg-DLLs (eigene Lizenz) [Code/Annahme].
- **Fazit:** Nur historische Algorithmus-Referenz (Ellipse→Kreis, Hough-Segmentgrenzen).

---

## 5. dartboard-system – tetrahOh/dartboard-system
- `https://github.com/tetrahOh/dartboard-system` → **HTTP 404**; GitHub-API: „Not Found“. Der Account `tetrahOh` hat öffentlich nur `pickleball-planner`, `resumecoach`, `xmas-games` [API, Abruf 18.10.2026].
- Repo ist privat, gelöscht oder umbenannt [Offen]. Eine GitHub-Suche nach „dartboard-system“ ergab keinen passenden Treffer dieses Autors. **Nicht bewertbar.**
- **Prüfdatum:** 18.10.2026. **Status (Entscheidung D-4): derzeit nicht verfügbar.** Es liegt keine verifizierbare alternative URL vor; es wird keine URL oder Repository-Identität angenommen. Die Untersuchung wird dadurch nicht blockiert.

---

## 6. lksmlr/autodarts
Commit `6e2be88` · Basis-URL: `https://github.com/lksmlr/autodarts/blob/6e2be885994fe92da84001f606cb48ac0df1e263/`

- **A:** Studienprojekt (Modul „Datenfusion“, TH Nürnberg) [Doku]; 5 Commits, 2 Autoren; Code am 13.08.2025 aus anderem Repo übernommen, `LICENSE` am 07.05.2026 ergänzt [Code]. Nicht mit dem kommerziellen Autodarts verwandt. Python: OpenCV, Ultralytics, Streamlit, Matplotlib [Code].
- **B (ML + Geometrie):** YOLOv8-Pose-Modell `models/model_v1.pt` (PyTorch, ≈ 23 MB) liefert Spitzen-Keypoints je Kamera mit `conf=0.04` [Code `triangulation/detect.py`]. Kein Bewegungs-/Zustandsautomat: jede Kamera wird pro Abfrage geöffnet, ein Frame gelesen und wieder geschlossen [Code]. Keine Board-Leer-Erkennung.
- **C:** 3 Kameras **nacheinander**, nicht gleichzeitig [Code]. **Fusion: echte Triangulation** – Entzerrung der Punkte (`undistortPoints`), paarweise `cv2.triangulatePoints`, Mittelwert der 3D-Punkte (Z. 95–143) [Code `triangulate.py`]. Voraussetzung: Spitze in ≥ 2 Kameras sichtbar. Mögliche Zuordnungsinkonsistenz: `detect.py` mappt Index 0→„left“, 1→„mid“; `triangulate.py` mappt „left“→1, „mid“→0 [Code; Auswirkung nicht verifiziert].
- **D:** Intrinsik per Schachbrett (`calibrateCamera`), Extrinsik per `solvePnP` aus 5 manuell geklickten Punkten (12/3/6/9 Uhr am Doppel-Außenring + Bull), Reprojektionsfehler 0,29–0,51 px gespeichert [Code/JSON].
- **E:** `CAP_DSHOW` im Kalibrierskript → unter Windows entwickelt [Code/Annahme]; Streamlit-Web-UI.
- **F:** Kleines, verständliches Beispiel für Intrinsik/Extrinsik/Triangulation; nicht produktionsreif.
- **G:** **Apache-2.0** (Code) [Code]. Modell-Pickle enthält `ultralytics 8.3.150` und `AGPL-3.0 License`-Vermerk [Code: Zeichenkettenanalyse ohne Laden]. Ultralytics (Laufzeit) AGPL-3.0 [PyPI].

### ML-Zusatzprüfung
PyTorch-`.pt` → zur Laufzeit Torch + Ultralytics nötig (groß, AGPL); ONNX/OpenVINO-Export technisch möglich [Annahme]. Trainingsdaten nicht veröffentlicht. Performance [Offen].

---

## 7. Zusätzlich untersuchte Projekte (Screening)

| Projekt | Kurzbefund | Verfahren | Kameras | Lizenz | Relevanz |
|---|---|---|---|---|---|
| **gibson2142/FreeDart** (`2e5566f`) | Python/pygame, Raspberry-Pi-orientiert, Beta v0.6.1, 12 Commits, 1 Autor [Code] | klassisch: Baseline-Differenz, RANSAC-Linie, Breitenprofil; **Fusion über Clusterbildung (≤ 30 px) und gewichtete Abstimmung, Einzel-Retry je Kamera** [Code `freedart_core.py` Z. 671 ff.] | 3 USB | GPL-3.0 | Referenz für Fusion/Retry und Board-Leer-Monitor; Kalibrierung manuell (Ringe/Speichen) |
| **LarsG21/Darts_Project** (`6c29dd1`) | Uni-Projekt TU Darmstadt, PySide2 [Doku] | ArUco-Marker + Kreis, Differenzbild, Dreieck-Fit für Spitze [Doku] | 1 | **keine Lizenzdatei** (alle Rechte vorbehalten) | nur Idee (ArUco als Kalibrierhilfe) |
| **MattR2718/Automatic-Darts-Scoring** (`d996e85`) | Python-Server + C++/ImGui-Client [Doku] | klassisch | 1 | MIT | gering |
| **vassdoki/opencv-darts** (`d056936`) | Scala, 2 Seitenkameras, Autor verweist auf kommerzielles Nachfolgeprodukt [Doku] | klassisch, Triangulation [Doku, nicht im Code geprüft] | 2 | GPL-3.0 | historisch |
| **JoeT234/dart-scorer** (`49b34a4`) | Python, angelegt und zuletzt geändert am 18.03.2026; Hintergrundsubtraktion [Doku: Repo-Beschreibung] | klassisch | 1 | keine Lizenzdatei | gering |
| **wmcnally/deep-darts** (`d064a82`) | Paper CVSports 2021, Keypoints-als-Objekte (YOLOv4-tiny, TensorFlow 2.3, CUDA) [Doku] | ML | 1 (frontal) | **keine Lizenzdatei**; Datensatz auf IEEE Dataport (Lizenz [Offen]) | Methodenreferenz; Datensatz evtl. für Vortests |
| **bnww/dart-sense** (`6cbcb91`) | YOLOv8n erkennt Darts + 4 Board-Kalibrierpunkte, Smartphone-Stream [Doku] | ML | 1 | **CC BY-NC 4.0**, README: „non-commercial, non-distributable“ | Methodenreferenz (Kalibrierpunkte per Modell); Übernahme ausgeschlossen |
| Offizielles Autodarts | nicht quelloffen | – | 3 | proprietär | nur Funktionsvergleich (gemäß `03-repository-audit.md`) |
