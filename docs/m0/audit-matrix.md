# M0 – Vergleichstabelle und Bewertungsmatrix

Grundlage: Quellcode-/Dokumentationsanalyse der gepinnten Commits (siehe [`README.md`](README.md)), **ohne** Ausführung und **ohne** Messungen.

> **Wichtig:** Alle Punktwerte und Summen (z. B. ThrowVision 31/50) sind eine **qualitative Audit-Bewertung** – begründete Einschätzungen aus Code und Dokumentation. Sie sind **kein gemessener Qualitätsnachweis** und sagen nichts Belastbares über Erkennungsgenauigkeit oder Zuverlässigkeit auf unserer Hardware aus. Diese Nachweise folgen in M1b/M2. Klassische, ML- und Hybridverfahren werden gemäß ADR-0001 gleichberechtigt bewertet.

## 1. Vergleichstabelle

| | ThrowVision | OpenDartboard | FreeDart | AIDarts | lksmlr/autodarts | opencv-steel-darts |
|---|---|---|---|---|---|---|
| Verfahren | **Hybrid**: Differenz + Linienfit, YOLO11n-Pose (OpenVINO) | klassisch | klassisch | ML (Multi-View-U-Net, ONNX) | ML (YOLOv8-Pose) + Triangulation | klassisch |
| Modellgewichte verfügbar | ja (AGPL-Vermerk) | nein (leere Dateien) | – | **nein** | ja (`.pt`, AGPL-Vermerk) | – |
| Kameras | 3, parallel | 3, parallel | 3 | 3 (Modell verlangt genau 3) | 3, **sequenziell** | 2 |
| Windows | ja [Doku: getestet] | nein (V4L2/GStreamer) | geplant [Doku] | eingeschränkt (cv2-Fallback) | ja (DSHOW) | veraltet |
| macOS | Live-Kamera voraussichtlich nein | nein | [Offen] | ja (cv2) | [Offen] | nein |
| Kalibrierung | Linse + 4/8-Punkt + HSV/Anker/ORB/ML-Hilfen | **vollautomatisch** (Farbe, Ellipsen, Drähte, PnP, Orientierung) | manuell Ringe/Speichen | manuell 4 Punkte | Schachbrett + PnP (5 Klickpunkte) | Ellipse + Hough (halbautomatisch) |
| Fusion | Maskenschnitt + Mehrheit + Ausreißer + Fallback | Label-Mehrheit, sonst 1. Kamera | Cluster + Abstimmung + Retry | im Netz | paarweise Triangulation | Ecken-Anzahl |
| Board-Leer/Takeout | ja (Hand-/Takeout-Zustand) | CLEAN-Zustand | Entnahme-Monitor | periodische Neuprüfung | nein | einfach |
| Tests | keine Vision-Tests | keine | keine | keine | keine | keine |
| Replay/Videoeingang | nein | **ja** (Mock-Videos) | [Offen] | nein | nein | Testvideos |
| Pflege | aktiv bis 04/2026, 1 Autor | inaktiv seit 07/2025 | 04/2026, Beta | 04/2026 | Studienprojekt | 2019 |
| Code-Lizenz | **MIT** | GPL-3.0 | GPL-3.0 | GPL-3.0 | **Apache-2.0** | GPL-3.0 |

## 2. Qualitative Bewertungsmatrix (0 = ungeeignet/nicht vorhanden … 5 = sehr gut belegt)
Kriterien gemäß `docs/03-repository-audit.md` (Kriterium 1 präzisiert durch ADR-0001).

| # | Kriterium | ThrowVision | OpenDartboard | FreeDart | AIDarts | lksmlr | opencv-steel-darts |
|---|---|---|---|---|---|---|---|
| 1 | Lokale CPU-Tauglichkeit des Verfahrens | 4 | 3 | 3 | 1 | 2 | 2 |
| 2 | 3 parallele USB-Kameras / OV9732 | 4 | 3 | 3 | 3 | 1 | 1 |
| 3 | Windows 11 + i3-10100 | 4 | 1 | 2 | 2 | 2 | 0 |
| 4 | Kalibrierung / Wiederkalibrierung | 4 | 4 | 2 | 1 | 2 | 2 |
| 5 | Multi-Kamera-Fusion / Verdeckung | 3 | 1 | 3 | 2 | 3 | 1 |
| 6 | Erkennungsqualität mit reproduzierbaren Testdaten | 1 | 2 | 1 | 0 | 0 | 1 |
| 7 | Board-Leer, Deduplizierung, Ausfall | 3 | 2 | 3 | 2 | 0 | 1 |
| 8 | Modularität / Schnittstellen | 2 | 3 | 2 | 2 | 2 | 0 |
| 9 | Pflegezustand / Dokumentation | 3 | 1 | 2 | 2 | 1 | 0 |
| 10 | Lizenz (inkl. Gewichte) für unser Projekt | 3 | 1 | 1 | 0 | 2 | 1 |
| | **Summe (qualitativ, ungewichtet, max. 50)** | **31** | **21** | **22** | **15** | **15** | **9** |

### Begründungen der wichtigsten Werte
- **ThrowVision K1 = 4:** hybrid mit klassischem Fallback, Inferenz nur ereignisgesteuert über OpenVINO-CPU; nicht 5, weil keine Messung vorliegt.
- **ThrowVision K4 = 4:** umfangreichste Werkzeugkette (Linse, 8 Punkte, mehrere Auto-Hilfen inkl. ML); nicht 5, weil Vollautomatik auf unserem Board unbelegt ist.
- **ThrowVision K5 = 3:** mehrstufiger Konsens inkl. Masken-Schnittmenge, aber Einzelkamera-Fallback ohne Review-Zustand.
- **ThrowVision K6 = 1:** Review-Werkzeuge zur Genauigkeitsmessung vorhanden, aber weder veröffentlichter Datensatz noch Messwerte noch Regressionstests.
- **ThrowVision K10 = 3:** Code MIT; die mitgelieferten Gewichte tragen einen AGPL-Vermerk (siehe Lizenzbewertung).
- **OpenDartboard K4 = 4:** einziges Projekt mit konsequent automatischer klassischer Kalibrierung; K3 = 1 wegen reiner Linux-Bindung.
- **AIDarts K1 = 1:** ONNX auf CPU wäre geeignet, aber ohne verfügbares Modell nicht funktionsfähig.
- **lksmlr K2 = 1:** Kameras werden nacheinander geöffnet; K5 = 3 für saubere Triangulation, die aber sichtbare Spitzen voraussetzt.

### Gewichtung nach Nutzerpriorität (Information)
Die vom Nutzer vorgegebene Reihenfolge (Genauigkeit, Zuverlässigkeit, CPU-Geschwindigkeit, Kalibrierung, Multi-Kamera, Wartbarkeit, Offline) lässt sich für **Genauigkeit und Zuverlässigkeit derzeit für kein Projekt belegen** (K6 überall ≤ 2). Die Rangfolge oben beruht deshalb vor allem auf Plattform-, Kamera- und Kalibriereignung. Eine belastbare Gewichtung ist erst nach den Messungen in M1b und M2 möglich.

## 3. Ergebnis – Rolle im weiteren Vorgehen
(Reihenfolge nach Nutzen für uns, nicht streng nach Summe; FreeDart und OpenDartboard liegen praktisch gleichauf.)

1. **ThrowVision** – bevorzugte **Test-Baseline** (angenommen, D-1); Integrationsentscheidung offen bis M3 (ADR-0002).
2. **OpenDartboard** – Ideenquelle für automatische Kalibrierung und Plugin-Schnittstelle; Mock-Videos für lokale Tests; keine Codeübernahme (GPL, Linux).
3. **FreeDart** – Ideenquelle für Fusion mit Retry und Board-Leer-Monitor; keine Codeübernahme (GPL).
4. **lksmlr/autodarts** – kompaktes Beispiel für Intrinsik/PnP/Triangulation (Standard-OpenCV-Verfahren).
5. **AIDarts** – Prinzip „Multi-View im Netz“ und Hardware-Erfahrung (OV9732 × 3); nicht nutzbar.
6. **opencv-steel-darts** – historische Referenz.
