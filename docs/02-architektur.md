# Referenzarchitektur und Datenkonzept

## 1. Grundsatz
Bevorzugter Stack: **Python/OpenCV Vision-Service**, **Node.js/TypeScript Backend**, **React/TypeScript/Vite Web-App**, **SQLite**. Begründete Abweichungen sind zulässig, müssen aber **vor grundlegenden Architekturänderungen mit dem Nutzer abgestimmt** und als ADR dokumentiert werden *(vereinheitlicht 18.10.2026, M0-Review)*. Plattformunabhängige Komponenten sollen auf macOS und Windows entwickel- und testbar sein; keine fest codierten betriebssystemspezifischen Pfade; die Laufzeit ist vollständig lokal und offline. Eine bestehende, funktionierende Erkennung (Python, C++, klassisch, ML-basiert oder hybrid) darf nach Audit integriert werden. Das Vision-Verfahren kann klassisch, ML-basiert (kompakte Modelle, CPU-Inferenz z. B. über ONNX Runtime oder OpenVINO) oder hybrid sein; Cloud-KI, große generative/VLM-Modelle und GPU-Zwang sind ausgeschlossen. *(Bewusste Präzisierung vom 18.10.2026, `docs/adr/ADR-0001-erkennungsverfahren-ml-zulaessig.md`.)*

```text
3× OV9732 USB ──> Vision-Service ──(Treffer-/Statusereignisse)──> Spiel-Backend
                      │                                  │
                Kalibrierung/Diagnose                SQLite/Eventlog
                      │                                  │
                      └──────── lokale API ──────────────┤
                                                         │ WebSocket + HTTP
                                                React-Web-App (TV/PC/Mobil)
```

## 2. Verantwortlichkeiten
**Vision:** Geräteerkennung, gleichzeitige Streams, geometrische Kalibrierung, Hintergrund-/Bewegungsanalyse, Dart-Lokalisierung (klassisch und/oder per lokaler Modellinferenz), Fusion, Unsicherheit, Board-Leer-Zustand, Bilddiagnose. Keine 501-Regeln.

**Modellbetrieb (falls ML genutzt wird):** Modelle sind versionierte Artefakte mit Herkunfts- und Lizenznachweis; das Inferenz-Backend ist hinter einer Schnittstelle austauschbar; keine Modell-Downloads zur Laufzeit; Inferenz läuft auf der CPU (optional integrierte Intel-Grafik) und darf die Kameraerfassung nicht blockieren. Ablageort und Git-Policy für Gewichte (Größe, Lizenz) werden vor der ersten Modellintegration festgelegt.

**Backend:** autoritativer Match-Zustand, regelbasierte Punktewertung, Profile, Teams, Sets/Legs, Ereignislog, Korrektur und Replays, Berechtigungen, API, Wiederherstellung. Keine kamerabezogene Segmentgeometrie.

**Web:** responsive Scoreanzeige, Einstellungen, Kamera-/Kalibrieransicht, Schnellstart, Korrekturen, Diagnosen. Beide Bedienwege nutzen dieselben APIs.

## 3. Ereignisorientierte Spielverwaltung
Persistiere Roh-Erkennungsereignisse getrennt von **akzeptierten Dart-Ereignissen** und **Korrekturereignissen**. Ein Wurf besitzt stabile ID, Match-/Leg-/Turn-ID, Dartindex (1–3), Segment (0–20/25), Multiplikator, Zeitstempel, Quelle (`vision`/`manual`), Qualitäts-/Diagnosereferenz und Revisionsstatus. Die Spiel-Engine berechnet daraus den Stand deterministisch neu.

**Wichtig:** Kein bloßes `score += points`; nach Korrektur von Dart 1 können Bust-/Checkout-Entscheidungen für Dart 2/3 anders ausfallen. Die Engine muss den relevanten Spielabschnitt replayen. Ereignisse deduplizieren, Korrekturen revisionssicher speichern.

**Zustandsautomat (Entwurf):** `READY` → `TURN_ACTIVE` → `AWAIT_BOARD_CLEAR` → `NEXT_TURN` oder `LEG_FINISHED`; `VISION_UNAVAILABLE`, `NEEDS_REVIEW` und `RECOVERY_PENDING` als definierte Neben-/Fehlerzustände. Ein Treffer während `AWAIT_BOARD_CLEAR` darf nicht als neuer Dart gezählt werden.

## 4. Schnittstellen (vorläufig)
- `GET /api/health` – Prozess-, Datenbank- und Kamerastatus.
- `GET /api/cameras`, `POST /api/cameras/assign` – Vorschau/Zuordnung.
- `POST /api/calibration/start`, `GET /api/calibration/status`, `POST /api/calibration/anchors` – Kalibrierung.
- `POST /api/matches`, `GET /api/matches/:id` – Spiele.
- `POST /api/turns/:id/darts/:index/correction` – idempotente Dart-Korrektur mit Revision.
- `POST /api/matches/:id/override` – autorisierte manuelle Steuerung.
- WebSocket-Ereignisse: `vision.dart_candidate`, `vision.dart_confirmed`, `vision.board_cleared`, `vision.status_changed`, `match.updated`, `match.recovered`.

Diese Namen sind **Vorschläge**, keine bereits implementierten Verträge. Definiere JSON-Schemas, Versionsfelder, Fehlercodes, Authentisierung und Idempotenzschlüssel vor Implementierung.

## 5. Datenhaltung
SQLite mit Migrationen und Backups: `players`, `teams`, `team_members`, `matches`, `legs`, `turns`, `dart_events`, `event_revisions`, `vision_observations`, `match_events`, `settings` (Bezeichner vorläufig). Konfiguration und Kalibrierungen separat in lokalem Datenverzeichnis; Diagnoseframes separat und mit Aufbewahrungsregel. **Datenverzeichnis außerhalb des Git-Checkout.**

Für spätere Ghost-Legs bereits jetzt speichern: tatsächliche Reihenfolge, einzelne Dartsegmente, Zeitstempel, regelbezogene Wertung, Abschluss, Teilnehmer, Match-Konfiguration und Versionsnummer des Regelschemas. Replay muss auch bei späteren Regeländerungen reproduzierbar bleiben.

## 6. Deployment und Betrieb
Windows-Dienste/Task Scheduler je nach Eignung, Browser-Autostart im geeigneten Windows-Benutzerkontext. Dienste mit Restart-Policy; Kamera-Wiederverbindung unabhängig von Backend-Recovery. Bindung ans Heimnetz mit Windows-Firewall; keine Router-Portfreigabe. Für Mobilzugriff eine stabile lokale Adresse/Hostname und Schutz schreibender/adminbezogener Aktionen vorsehen. SSH und RDP nur intern.

Update: Release-Tag/Artefakt auswählen → Backup Datenbank/Konfiguration → Prozesse kontrolliert stoppen → neue Version/Migration installieren → Health-Check/Smoke-Test → Freigabe oder Rollback. Bei irreversiblen DB-Migrationen Daten-Restore ausdrücklich einplanen. Keine Updates während aktiver Partie ohne Warnung/Abbruch.

## 7. Architekturfolgen späterer Features
- **Ghost-Gegner:** vollständige Einzelwurf-Events und deterministisches Replay heute; Ghost-UI später.
- **Weitere Spielmodi:** Spielregeln als austauschbare Engine/Strategie, nicht im Vision-Service.
- **Themes:** Design-Tokens und responsive Komponenten; MVP nur ein Theme.
- **Erweiterte Statistik:** stabile Events statt nur aggregierter Werte.
- **Teams:** Team-/Spielerzuordnung und Match-Schema schon im MVP.
- **Kameraalternativen:** Geräteadapter statt fest codierter USB-Indizes.
