# M0 – Empfehlung für die Test-Baseline, Testplan und nächster Meilenstein

**Status (M0-Review 18.10.2026):** ThrowVision ist als bevorzugte **Test-Baseline** angenommen (D-1). Die endgültige Integrationsentscheidung ist offen und fällt in M3 (ADR-0002). Meilensteinbezeichnungen folgen `docs/04-entwicklungsplan.md` (neu nummeriert).

## 1. Ausgangslage
- Kein untersuchtes Projekt ist als fertige Gesamtlösung übernehmbar; für **Genauigkeit und Zuverlässigkeit liegen nirgends belastbare Messwerte** vor.
- ThrowVision ist als einziges Projekt gleichzeitig:
  - 3 Kameras parallel,
  - Windows-orientiert,
  - hybrid (klassisch + CPU-Inferenz),
  - mit Linsen- und Board-Kalibrierung inkl. Automatikhilfen,
  - mit Takeout-Logik und Review-Werkzeugen,
  - mit permissiver Lizenz des Anwendungscodes (Modellgewichte gesondert, siehe `04-lizenzbewertung.md`).
- Die Audit-Punktzahl 31/50 ist eine **qualitative Bewertung** aus Code- und Dokumentationsanalyse, **kein gemessener Qualitätsnachweis**.
- Die vorhandenen Projekte bieten damit **eine ausreichende Grundlage für einen ersten Test**, aber **keine ausreichende Grundlage für eine sofortige Übernahme** als Produktkern.

## 2. Optionen für die spätere Integrationsentscheidung (M3)

| Option | Beschreibung | Vorteile | Nachteile / Risiken |
|---|---|---|---|
| **A – ThrowVision-Komponenten adaptieren** | Teilübernahme der MIT-lizenzierten Module (`detector`, `calibrator`, `lens_calibrator`, `scorer`, `openvino_inference`) in unsere Modulstruktur | schnellster Weg zu einer funktionierenden Erkennung; bewährte Detaillösungen (Kamera-Öffner, MJPEG, Takeout) | Monolith entflechten; Heuristik-Schichten ohne Tests; Fusion ohne Review-Zustand; Gewichtslizenz ungeklärt; Wartung liegt danach bei uns |
| **B – Eigene modulare Pipeline nach bewährten Prinzipien** | eigene Implementierung (OpenCV, optional ONNX Runtime/OpenVINO), ThrowVision nur als Referenz | saubere Schnittstellen, Testbarkeit, eigene Fusion mit Unsicherheit, klarere Lizenzlage | höherer Anfangsaufwand; Gefahr, bekannte Fallstricke neu zu lernen |
| **C – OpenDartboard portieren** | C++-Pipeline nach Windows portieren | starke automatische Kalibrierung | GPL-3.0, Linux-spezifisch, Erkennung unfertig, inaktiv → **nicht empfohlen** |

## 3. Empfehlung: „Messen vor Entscheiden“
1. **M1a:** kleines eigenes Aufnahme-/Replay-Werkzeug (Plan: [`06-m1a-aufnahme-replay-plan.md`](06-m1a-aufnahme-replay-plan.md)), plattformunabhängig auf macOS entwickelt und getestet.
2. **M1b:** Hardware-/USB-Diagnose der drei OV9732 auf dem Dell (Abschnitt 5) und erster Datensatz.
3. **M2:** ThrowVision (Commit `02ec1c6`) unverändert in einer isolierten Testumgebung auf dem Dell testen (Abschnitt 4) – klassischer und hybrider Modus, soweit die Implementierung das zulässt.
4. **M3:** Entscheidung A vs. B (bzw. Mischform) per ADR anhand der Kennzahlen in Abschnitt 6.
   - Tendenz [Annahme]: Mischform – ausgewählte ThrowVision-Bausteine (Kamera-Öffner, Linienfit, Linsenkalibrierung, OpenVINO-Wrapper) nach erneuter Lizenzprüfung übernehmen.
   - Fusion, Unsicherheit, Board-Leer-Logik und Schnittstellen eigenständig und testbar gestalten.

### Kombinierbare Komponenten und Prinzipien
| Baustein | Quelle | Art der Nutzung (vorläufig) |
|---|---|---|
| Kamera-Öffner (DSHOW → MSMF, MJPEG, Auflösungsleiter, ein Thread je Kamera) | ThrowVision | Code-Übernahme laut MIT-Lizenztext grundsätzlich möglich; vor Integration prüfen |
| Bewegungs-/Stillstands-/Hand-Zustandsautomat | ThrowVision, FreeDart | ThrowVision-Code oder eigene Umsetzung |
| Spitze per Linienfit + optional Keypoint-Modell | ThrowVision | Adaption; Modellnutzung abhängig von Gewichtslizenz (D-3/O-13) |
| Linsenkalibrierung mit Abdeckungsanzeige | ThrowVision, lksmlr | Übernahme grundsätzlich möglich |
| Automatische Board-Punkte (Ellipsen, Drähte, Orientierung) | OpenDartboard (Prinzip), ThrowVision (Code) | ThrowVision-Code + eigene Erweiterung |
| Fusion mit Konfidenz- und Konsistenzprüfung (F2) | eigene Erweiterung bekannter Verfahren (`03-algorithmen-kalibrierung-fusion.md` §3.3) | Kandidat, Entscheidung M3 (O-19) |
| Achsenschnitt-Fusion (H-F1) | eigene **experimentelle Hypothese** (§3.2) | erst nach mathematischer Prüfung, Simulation und Validierung |
| Triangulation / PnP | lksmlr (Apache-2.0), OpenCV-Standard | Prinzip, ggf. Code |
| Plugin-artige Detektor-Schnittstelle | OpenDartboard (Prinzip) | eigene Schnittstelle |

### Besser selbst implementieren
- Replay-/Datensatzformat und Messwerkzeuge
- Fusion mit Unsicherheitsmodell und Buchungspolitik (Pflichtenheft F-07/F-08)
- Board-Leer-/Turn-Ende-Logik mit Zustandsautomat aus `docs/02-architektur.md`
- Ereignisschnittstelle Vision → Backend
- Kamerazuordnung über Portpfad
- Konfigurations- und Kalibrierungspersistenz außerhalb des Repositorys

## 4. Experimente

### M1a – macOS ohne Projekthardware (nach Freigabe der Umsetzung)
| Schritt | Inhalt | Ergebnis |
|---|---|---|
| 1 | Aufnahme-/Replay-Format und Werkzeug gemäß Plan; automatisierte Tests mit synthetischen Bildern | Format v1, Tests grün |
| 2 | Live-Test mit einer beliebigen Webcam (z. B. MacBook-Kamera) | Werkzeug lauffähig – **nur indikativ** |
| 3 | Optional: OpenDartboard-Mockvideos (3 Kameras, lokal, nicht einchecken) als Dateiquelle | Durchstich ohne Hardware |
| 4 | Optional: die 3 OV9732 direkt am MacBook | **Nur indikativ**, da macOS-Treiber und USB-Topologie ≠ Ziel; kein Windows-Nachweis |

ThrowVision wird **nicht** auf macOS getestet: Es öffnet dort voraussichtlich keine Live-Kameras und hat keinen Videoeingang [Annahme/Code]. Ein Test erforderte Änderungen an fremdem Code.

### M2 – ThrowVision isoliert auf dem Dell mit 3 × OV9732 (freigegeben durch D-2, Durchführung nach M1b)
1. **Testumgebung:** separater Ordner außerhalb des Projekt-Repositorys, eigene virtuelle Python-Umgebung, festgehaltener Commit, offline nach der Installation.
   - Abhängigkeiten möglichst ohne Ultralytics (`opencv-python numpy flask flask-socketio psutil openvino pyyaml`; `pyserial` nur bei TF-Luna).
   - Installierte Versionen, Lizenzen und Installationsschritte protokollieren (Bedingungen ADR-0002).
2. Kameraeinstellung 1280×720 MJPEG; erreichte FPS, Format und CPU je Kamera protokollieren.
3. Linsenkalibrierung je Kamera. Board-Kalibrierung in drei Varianten, jeweils mit Erfolg, Zeit und Restfehler:
   - (a) Auto/ML,
   - (b) HSV-Refine,
   - (c) manuell.
4. Modus *klassisch* (Pose, ML-Kalibrierung und YOLO-Verifier aus) und Modus *hybrid* (Standard mit YOLO11n-Pose über OpenVINO), jeweils mit demselben Wurfprotokoll. Erfassung über ThrowVisions Practice-Review **plus** eigenes Ground-Truth-Protokoll.
5. Inferenzzeiten aus dem Log (`[POSE] … infer=…ms`) auswerten; ergänzend Benchmark der beiden Modelle auf CPU und – falls verfügbar – auf der integrierten GPU.
6. Wo möglich parallel mit dem M1a-Werkzeug aufzeichnen, um später auf identischen Daten zu vergleichen. Die gleichzeitige Kameranutzung durch zwei Programme ist voraussichtlich nicht möglich [Annahme]; daher ggf. getrennte Durchläufe mit Wiederholung des Wurfprotokolls.

### M2/M3 – Vergleich auf identischen Daten
Gleiche Aufnahmen offline auswerten mit:
- (a) ThrowVision-Bausteinen bzw. -Ergebnissen,
- (b) einfachen eigenen Fusionsvarianten (F1/F2), **ohne** Produktivimplementierung;
- H-F1 nur nach vorheriger Simulation.

Dieser Vergleich ist die Entscheidungsgrundlage für M3.

## 5. Minimaler Kameratestplan (M1b, Dell/Windows 11)
| Nr. | Test | Messung |
|---|---|---|
| K1 | Geräteerkennung: Modi je Kamera (Formate, Auflösungen, FPS) auflisten; Treiber, VID/PID, Seriennummer, Geräteinstanzpfad | Tabelle je Kamera |
| K2 | Einzelkamera 1280×720 MJPEG 30 fps, 10 min | erreichte FPS, Drops, CPU |
| K3 | Drei Kameras gleichzeitig, gleiche Einstellung, 30 min. Varianten: (a) direkt an PC-Ports, (b) über Hub, (c) über Hub + aktive 5-m-Verlängerung | FPS je Kamera, Drop-Rate, Disconnects, CPU, RAM, Temperatur |
| K4 | Reduzierte Modi (z. B. 1280×720@15, 848×480@30), falls K3 scheitert | dto. |
| K5 | Belichtung/Weißabgleich fixierbar? (Auto-Belichtung stört Differenzbilder) | Steuerbarkeit je Parameter |
| K6 | Kamerazuordnung nach Neustart und Umstecken | stabile Identifikation ja/nein, Methode |
| K7 | Windows-Kontext: Zugriff aus normaler Benutzersitzung, aus geplanter Aufgabe bei Anmeldung, aus Dienst | funktioniert ja/nein |
| K8 | Latenz Kamera → Software (z. B. abgefilmte Stoppuhr) | ms, Median/P95 |

## 6. Qualitätskennzahlen (ohne vorab festgelegte Grenzwerte)
| Kennzahl | Definition |
|---|---|
| Segmentgenauigkeit | Anteil Würfe mit korrektem Segment **und** Multiplikator; zusätzlich getrennt: Sektor korrekt, Ring korrekt |
| Positionsfehler | Abstand ermittelte ↔ tatsächliche Eintrittsposition in mm (Median, P90, P95); Ground Truth über frontales Referenzfoto + manuelle Annotation |
| Grenzfall-Genauigkeit | Segmentgenauigkeit für Würfe ≤ 2 mm (bzw. ≤ 5 mm) von einem Draht |
| **Fehlbuchungsrate** | automatisch gebuchte falsche Ergebnisse je 100 Würfe (kritischste Kennzahl, F-08) |
| Review-Quote | Anteil Würfe im Zustand „zur Prüfung“ je 100 Würfe (Gegenspieler der Fehlbuchungsrate) |
| Verpasste Würfe | reale Würfe ohne Ereignis je 100 Würfe |
| Phantom-Ereignisse | Ereignisse ohne Wurf je Stunde Laufzeit |
| Board-Leer-Erkennung | falsch, zu früh, zu spät; Doppelbuchungen beim Herausziehen |
| Latenz | Dart steckt → Ereignis gebucht (Median, P95) |
| Inferenz | ms je Modellaufruf (Median, P95), Aufrufe je Dart, Gerät |
| Systemlast | CPU, RAM, FPS je Kamera, Drop-Rate, Disconnects/h |
| Kalibrierung | Erfolgsquote automatisch, Dauer, Reprojektionsfehler in mm an Referenzpunkten, Drift nach Neustart bzw. nach leichtem Anstoßen |

Grenzwerte werden gemäß `docs/05-testkonzept.md` erst nach den Baseline-Messungen gemeinsam festgelegt. Jede Messung nennt Plattform, Datensatzversion und Software-Commit.

## 7. Reproduzierbarer Testdatensatz (Vorschlag)
- Ablage **außerhalb** von Git in einem konfigurierbaren Datenverzeichnis (Pfad per Konfiguration oder Umgebungsvariable, nicht fest codiert); Versionierung über Ordnernamen `dataset-vNN`.
- Je Fall:
  - Aufnahmesitzung im M1a-Format (Frames vor dem Wurf, nach Stillstand, nach Herausziehen; Zeitstempel),
  - Ground Truth (Segment, Multiplikator, ggf. mm-Position, Dart-Reihenfolge, Verdeckung, Licht, Kamera-Setup, Kalibrierungs-ID, Software-Commit).
- Abdeckung gemäß `docs/05-testkonzept.md` §1. Startumfang [Annahme]: ca. 300 Würfe Entwicklungsdaten + ca. 150 getrennt gehaltene Abnahmewürfe, gezielt mit Grenz- und Gruppierungsfällen.
- Trennung Entwicklung/Abnahme vor der ersten Parameteroptimierung einfrieren; bei ML zusätzlich Trainingsdaten getrennt.

## 8. Nächster Meilenstein
**M1a „Minimale Aufnahme-/Replay-Grundlage“** – Details, Umfang und Abnahmekriterien in [`06-m1a-aufnahme-replay-plan.md`](06-m1a-aufnahme-replay-plan.md). Beginn erst nach Freigabe durch den Nutzer. Danach M1b (Dell) und M2 (ThrowVision isoliert).

**Offene technische Nachweise (bewusst nicht Teil von M0):**
- tatsächliche Kameraparameter und USB-Stabilität (M1b),
- CPU-/Inferenzlast auf dem i3-10100 (M1b/M2),
- Kalibrier- und Erkennungsgenauigkeit (M2),
- Eignung der Fusionsverfahren (M2/M3).
