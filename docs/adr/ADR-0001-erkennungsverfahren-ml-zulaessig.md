# ADR-0001: Präzisierung der Erkennungsverfahren – kompakte lokale ML-Modelle zulässig

- **Status:** Angenommen (Nutzerentscheidung vom 18.10.2026)
- **Art:** Bewusste Präzisierung der Anforderungen, kein Architekturwechsel
- **Betroffene Dokumente:** `CLAUDE.md`, `README.md`, `docs/01-pflichtenheft.md` (v1.1), `docs/02-architektur.md`, `docs/03-repository-audit.md`, `docs/04-entwicklungsplan.md`, `docs/05-testkonzept.md`, `docs/06-entscheidungen-und-risiken.md`, `planning/abnahmecheckliste.md`

## Kontext
Die Planungsbaseline (v1.0) formulierte „ausschließlich klassische Bildverarbeitung“ und „kein ML-/KI-Modell für die Treffererkennung ohne explizite neue Nutzerentscheidung“. Während des M0-Audits hat der Nutzer klargestellt, dass dies ein Missverständnis war: Ausgeschlossen werden sollten nicht ML/Deep Learning an sich, sondern Cloud-KI, große generative Modelle und GPU-Zwang.

## Entscheidung
Die Treffererkennung darf auf folgenden Verfahren basieren – **gleichberechtigt** bewertet nach technischer Eignung:
- klassische OpenCV-Bildverarbeitung,
- geometrische Verfahren,
- effiziente ML-/Deep-Learning-Modelle (z. B. YOLO), ausgeführt über lokale Inferenz-Backends wie ONNX Runtime oder OpenVINO,
- hybride Kombinationen dieser Verfahren.

**Ausgeschlossen bleiben:**
- cloudbasierte KI-Dienste,
- große generative KI- oder Vision-Language-Modelle,
- eine zwingende Abhängigkeit von dedizierten GPUs oder TPUs,
- unnötig komplexe oder ressourcenintensive Lösungen.

**Zielhardware unverändert:** Dell OptiPlex 3090 SFF, Intel Core i3-10100, 16 GB RAM, Windows 11 Pro, keine dedizierte GPU. Jedes Modell muss vollständig offline auf dieser CPU (optional zusätzlich auf der integrierten Intel-Grafik) lauffähig sein.

**Priorisierte Bewertungskriterien (vom Nutzer vorgegeben):**
1. Erkennungsgenauigkeit
2. Zuverlässigkeit
3. Ausreichende Geschwindigkeit auf der vorhandenen CPU
4. Möglichst automatische Kalibrierung
5. Multi-Kamera-Fähigkeit
6. Wartbarkeit und Wiederverwendbarkeit
7. Vollständige Offline-Funktionalität

## Zusätzliche Prüfpflichten für ML-Komponenten
Für jedes Modell sind vor Übernahme zu dokumentieren: Verfügbarkeit und **Lizenz der Gewichte** (inkl. Lizenzvermerke der Trainingswerkzeuge), Herkunft/Umfang der Trainingsdaten soweit bekannt, CPU-Kompatibilität, unterstützte Inferenz-Backends, erwartete und **gemessene** Inferenzzeit auf dem i3-10100, Optimierungsmöglichkeiten (z. B. INT8-Quantisierung, kleinere Eingabegröße, ROI-Zuschnitt), Abhängigkeiten und Installationsaufwand.

## Unverändert gültig
- Lokal/offline, keine Telemetrie, kein Konto.
- Keine ungeprüfte Übernahme fremder Dateien – das gilt ausdrücklich auch für Modellgewichte.
- Keine ungefragten GPL-/AGPL-/Lizenzbindungen (siehe M0-Lizenzbewertung, insbesondere zu Ultralytics-Modellen).
- Keine erfundenen Treffer; Unsicherheit muss auch bei ML-Verfahren explizit ausgewiesen werden (Konfidenz allein ist kein Ersatz für eine geprüfte Fusions-/Unsicherheitslogik).
- Messwerte nur mit Messung und Datensatzreferenz.

## Konsequenzen
- Der M0-Audit bewertet klassische, ML- und Hybridlösungen gleichberechtigt; ThrowVision wird nicht wegen YOLO11/OpenVINO abgewertet.
- Testkonzept: bei ML zusätzlich strikte Trennung Trainings-/Validierungs-/Abnahmedaten und Messung der Inferenzlatenz.
- Neue offene Frage zur Lizenzlage von Modellgewichten (siehe `docs/06-entscheidungen-und-risiken.md`, O-13).
