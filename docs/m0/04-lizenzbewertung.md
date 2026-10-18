# M0 – Vorläufige Lizenzbewertung

> **Status: vorläufige technische Einschätzung (Stand 18.10.2026).** Dieses Dokument dient der Projektsteuerung und ist **keine Rechtsberatung**. Es enthält keine verbindlichen rechtlichen Aussagen. Vor jeder tatsächlichen **Integration** fremder Bestandteile in unsere Anwendung und vor jeder **Weiterverbreitung** sind die dann maßgeblichen Lizenzbedingungen erneut zu prüfen, ggf. rechtlich.
>
> **Entscheidung D-3:** Die Lizenzstrategie unseres eigenen Projekts ist bewusst **noch nicht festgelegt**; eine spätere Open-Source-Veröffentlichung bleibt möglich.

Quellen: `LICENSE`-Dateien der gepinnten Commits, `metadata.yaml` der Modelle, Zeichenkettenanalyse des Modell-Pickles (ohne Laden), PyPI-JSON-API (Abruf 18.10.2026). Kennzeichnung: [Code] belegt im Repository, [Doku] Aussage aus Dokumentation, [Annahme] Einschätzung, [Offen] nicht geprüft.

## 1. Betrachtungsebenen
Lizenzfragen müssen pro Ebene getrennt beurteilt werden. **Die Lizenz einer Ebene überträgt sich nicht automatisch auf eine andere** – insbesondere gilt die MIT-Lizenz des ThrowVision-Anwendungscodes **nicht automatisch** für die mitgelieferten Modellgewichte.

| Ebene | ThrowVision (Beispiel) | Stand der Einschätzung |
|---|---|---|
| 1. Anwendungscode | MIT, „Copyright (c) 2025 kashiwagiren“ [Code `LICENSE`] | Lizenztext eindeutig; erlaubt laut Wortlaut Nutzung, Änderung und Weitergabe bei Beibehaltung von Copyright- und Lizenzhinweis |
| 2. Bibliotheken (Laufzeit) | OpenCV (Apache-2.0), NumPy (BSD), Flask (BSD-3), Flask-SocketIO (MIT), PyYAML (MIT), psutil (BSD-3), pyserial (BSD) [PyPI] | überwiegend permissiv; Einzelprüfung der konkret installierten Versionen bei Integration nötig |
| 3a. Inferenz-Laufzeit (OpenVINO) | `openvino` Apache-2.0 [PyPI]; ThrowVision lädt Modelle nur darüber [Code `openvino_inference.py`] | permissiv |
| 3b. YOLO-Framework (Ultralytics) | AGPL-3.0 [PyPI]; bei ThrowVision nur im optionalen Legacy-Verifier, der ohne `.pt`-Datei inaktiv bleibt [Code `yolo_verifier.py`]; Trainings- und Exportwerkzeug der Modelle [Code `metadata.yaml`] | Copyleft (AGPL); betrifft Nutzung/Weitergabe des Frameworks selbst |
| 4. Modellgewichte | YOLO11n-Pose (Tip) und YOLO11m (Kalibrierung), OpenVINO IR; `metadata.yaml`: `license: AGPL-3.0 License (https://ultralytics.com/license)` [Code] | **ungeklärt** – siehe Abschnitt 3 |
| 5. Trainingsdaten | Pfade `/content/datasets/tip-2-26`, `cal-23`; Daten nicht veröffentlicht, Herkunft und Bedingungen unbekannt [Code/Offen] | **unbekannt** |
| 6. Nutzung zum internen Testen | isolierte Testumgebung, keine Weitergabe (D-2) | nach vorläufiger Einschätzung unkritisch [Annahme]; Bedingungen der Komponenten trotzdem beachten |
| 7. Integration in unsere Anwendung | noch nicht vorgesehen (Entscheidung erst M3) | je Ebene vor Integration erneut prüfen |
| 8. Weiterverbreitung (Release, Open Source) | noch nicht vorgesehen | hängt von Lizenzstrategie (D-3) und Ergebnis der Prüfung je Ebene ab |

## 2. Projekte (Anwendungscode)

| Projekt | Lizenzdatei | Lizenz | Vorläufige Einschätzung für eine spätere Übernahme |
|---|---|---|---|
| ThrowVision | ja | **MIT** | laut Lizenztext grundsätzlich möglich; Copyright-/Lizenzhinweis beibehalten; vor Integration erneut prüfen |
| lksmlr/autodarts | ja (seit 07.05.2026) | **Apache-2.0** | laut Lizenztext grundsätzlich möglich; Lizenztext, NOTICE (falls vorhanden) und Änderungsvermerke beibehalten; Hinweis: Lizenzdatei wurde nachträglich ergänzt |
| MattR2718/Automatic-Darts-Scoring | ja | MIT | grundsätzlich möglich (geringe Relevanz) |
| OpenDartboard | ja | **GPL-3.0** | Code-Übernahme würde nach verbreiteter Auslegung Copyleft-Pflichten für das abgeleitete Werk auslösen [Annahme] → vorerst **nur Prinzipien, kein Code** |
| AIDarts | ja | GPL-3.0 | wie OpenDartboard |
| FreeDart | ja | GPL-3.0 | wie OpenDartboard |
| opencv-steel-darts | ja | GPL-3.0 (+ FFmpeg-DLLs im Repo) | wie OpenDartboard |
| vassdoki/opencv-darts | ja | GPL-3.0 | wie OpenDartboard |
| LarsG21/Darts_Project | **nein** | keine Lizenz angegeben | ohne Lizenz grundsätzlich keine Nutzungsrechte [Annahme] → keine Übernahme |
| JoeT234/dart-scorer | **nein** | keine | keine Übernahme |
| wmcnally/deep-darts | **nein** | keine (Datensatz auf IEEE Dataport, Bedingungen [Offen]) | keine Code-Übernahme; Datensatz nur nach Prüfung seiner Bedingungen |
| bnww/dart-sense | ja | **CC BY-NC 4.0**, README zusätzlich „non-commercial, non-distributable“ | für unsere Zwecke ausgeschlossen |
| tetrahOh/dartboard-system | – | nicht verfügbar (D-4) | nicht bewertbar |

## 3. Modellgewichte und Trainingsdaten (ML-Zusatzprüfung)

| Modell | Herkunft | Vermerk | Trainingsdaten | Vorläufige Einschätzung |
|---|---|---|---|---|
| ThrowVision `models/tip/y11-p-1280-720-26032026` (YOLO11n-Pose, OpenVINO IR) | Ultralytics 8.4.24 [Code] | AGPL-3.0 [Code] | nicht veröffentlicht | Gewichte **nicht** durch MIT des Repos abgedeckt anzunehmen; Status ungeklärt |
| ThrowVision `models/calibration/y11-d-m-1280-rect-10-2-2026` (YOLO11m) | Ultralytics 8.4.5 [Code] | AGPL-3.0 [Code] | nicht veröffentlicht | wie oben |
| lksmlr `models/model_v1.pt` (YOLOv8-Pose, PyTorch) | Ultralytics 8.3.150 [Code] | AGPL-3.0 [Code: Pickle-Metadaten] | nicht veröffentlicht | wie oben; zusätzlich Torch/Ultralytics zur Laufzeit |
| AIDarts `dart_keypoints.onnx` | nicht veröffentlicht | – | unbekannt | nicht verfügbar |
| OpenDartboard `models/dart.*` | leere Dateien | – | – | – |
| Dart Sense `weights.pt` | Ultralytics YOLOv8n [Doku] | Repo CC BY-NC 4.0 | laut README u. a. DeepDarts-Daten und Bilder aus YouTube-Videos [Doku] | ausgeschlossen; Beispiel dafür, dass auch Trainingsdaten eigene Bedingungen haben können |

### 3.1 Was der AGPL-Vermerk aussagt – und was nicht
- **Belegt [Code]:** Der Ultralytics-Export schreibt den Vermerk `AGPL-3.0` automatisch in die Modellmetadaten.
- **Nach Darstellung von Ultralytics [Annahme – Aussage auf ultralytics.com/license, nicht geprüft]:** Modelle, die mit dem Framework trainiert wurden, sollen ohne Enterprise-Lizenz unter AGPL-3.0 fallen.
- **Nicht geklärt:** ob und in welchem Umfang Gewichte urheberrechtlich als Werk bzw. abgeleitetes Werk gelten, welche Rechte der ThrowVision-Autor an den Gewichten einräumt und welche Bedingungen für die (unbekannten) Trainingsdaten gelten. **Ein Vermerk allein reicht nicht, um die rechtlichen Konsequenzen abschließend zu beurteilen.**
- **Vorläufige Konsequenz:** Gewichte nur in der isolierten Testumgebung verwenden, nicht in unser Repository übernehmen und nicht weitergeben, bis die Lage für das konkrete Szenario (Integration bzw. Weiterverbreitung) geprüft ist.

### 3.2 Mögliche Szenarien (nur zur Orientierung, nicht verbindlich)
| Szenario | Vorläufige Einschätzung [Annahme] | Vor Umsetzung prüfen |
|---|---|---|
| Internes Testen in separater Umgebung (M2) | voraussichtlich unkritisch | Nutzungsbedingungen der Komponenten |
| Integration der Gewichte in unsere lokal betriebene Anwendung ohne Weitergabe | voraussichtlich weniger kritisch als Weitergabe; AGPL enthält jedoch Pflichten bei Netzwerknutzung durch Dritte | Lizenztexte, Nutzungskontext (Heimnetz, Mobilgeräte) |
| Weiterverbreitung unter einer Copyleft-Lizenz (GPL/AGPL) | AGPL-Vermerk wäre ggf. vereinbar | Kompatibilität im Detail, Pflichten zur Quellcodebereitstellung |
| Weiterverbreitung unter einer permissiven Lizenz (MIT/Apache) | Mitlieferung AGPL-vermerkter Gewichte könnte konfliktträchtig sein | Alternativen: Gewichte nicht mitliefern, eigene Gewichte mit permissiver Trainingskette, klassischer Pfad als Standard |

## 4. Abhängigkeiten (PyPI-Metadaten, Abruf 18.10.2026)

| Paket | Version (aktuell) | Lizenz laut Metadaten | Verwendet von | Vorläufige Einschätzung |
|---|---|---|---|---|
| opencv-python / -contrib | 5.0.0.93 | Apache-2.0 | alle Python-Projekte | permissiv (Hinweis: OpenCV 5 aktuell; Kompatibilität der Fremdprojekte mit 5.x [Offen]) |
| numpy | 2.5.4 | BSD-3-Clause u. a. | alle | permissiv |
| openvino | 2026.4.1 | Apache-2.0 | ThrowVision | permissiv |
| onnxruntime | 1.31.0 | MIT | AIDarts | permissiv |
| ultralytics | 8.4.182 | **AGPL-3.0** | ThrowVision (optional), lksmlr | in der Testumgebung möglichst nicht installieren; für eigene Nutzung nur nach Prüfung |
| Flask | 3.1.3 | BSD-3-Clause | ThrowVision | permissiv |
| Flask-SocketIO | 5.7.0 | MIT | ThrowVision | permissiv |
| PyYAML | 6.0.3 | MIT | ThrowVision | permissiv |
| psutil | 7.2.2 | BSD-3-Clause | ThrowVision | permissiv |
| pyserial | 3.5 | BSD | ThrowVision (TF-Luna) | permissiv |
| pyinstaller | 6.22.3 | GPL-2.0+ mit Bootloader-Ausnahme | ThrowVision (Build) | Build-Werkzeug; Ausnahme betrifft erzeugte Programme [Annahme] |
| fastapi | 0.144.0 | MIT | AIDarts | permissiv |
| linuxpy | 0.25.0 | **GPL-3.0-or-later** | AIDarts | Copyleft |
| scipy | 1.18.1 | BSD | AIDarts | permissiv |
| streamlit | 1.66.0 | Apache-2.0 | lksmlr | permissiv |
| pygame | 2.6.1 | LGPL | FreeDart | LGPL-Bedingungen bei Weitergabe beachten |
| Electron | – | MIT [Annahme, nicht geprüft] | ThrowVision | – |
| nlohmann/json, cpp-httplib | – | MIT [Code: CMake-Kommentar bzw. Annahme] | OpenDartboard | – |

Hinweis: Die tatsächlich installierten Versionen in einer späteren Testumgebung können abweichen; sie werden dort erneut dokumentiert (Bedingung D-2).

## 5. Vorläufige Konsequenzen
1. **Kandidaten für spätere Code-Übernahme** (nach erneuter Prüfung): ThrowVision (MIT), lksmlr (Apache-2.0); Nachweis in einer `THIRD_PARTY_NOTICES.md` ab der ersten tatsächlichen Übernahme.
2. **GPL-Projekte:** vorerst nur Prinzipien. Da GPL-Code im Audit gelesen wurde, sollten eigene Implementierungen sich an Standardverfahren (Lehrbuch, OpenCV-Dokumentation) orientieren und nicht an konkreten Codeformulierungen (`docs/03-repository-audit.md`, „Rechtliche Stop-Regeln“).
3. **Modellgewichte:** Status ungeklärt (Abschnitt 3); nur isoliert testen. Vor Integration oder Weitergabe erneute Prüfung, abhängig von der dann gewählten Lizenzstrategie (D-3, O-13).
4. **Eigene Modelle (falls später nötig):** Trainingsketten mit permissiver Lizenz existieren [Annahme – konkrete Kandidaten erst bei Bedarf prüfen]; eigene Trainingsdaten wären ohnehin zur Anpassung an OV9732 + Blade 6 + Plasma Ice sinnvoll und hätten eine klare Herkunft.
