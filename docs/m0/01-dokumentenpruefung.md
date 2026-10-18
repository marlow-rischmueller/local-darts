# M0 / Aufgabe 1 – Prüfung der Projektdokumentation

**Geprüft:** `CLAUDE.md`, `README.md`, `docs/01`–`06`, `planning/abnahmecheckliste.md`, `planning/erweiterungsregister.md` (Stand Commit `f75a2e6` zzgl. der Präzisierung vom 18.10.2026).
**Grundsatz:** Anforderungen wurden **nicht** eigenmächtig umgeschrieben. Einzige inhaltliche Änderung ist die vom Nutzer ausdrücklich beauftragte Präzisierung zu ML-Verfahren (ADR-0001). Alle anderen Punkte sind hier dokumentiert und warten auf Entscheidung.

## 0. Bearbeitungsstand nach M0-Review (18.10.2026)
| ID | Stand |
|---|---|
| W-01 | **Erledigt** (D-5): Entwicklungsumgebung in `CLAUDE.md`, Pflichtenheft v1.2 §2 und Entwicklungsplan korrigiert |
| W-02 | **Erledigt** (ADR-0001) |
| W-03 | **Erledigt**: Pflichtenheft v1.2 formuliert F-07/F-08 konsistent (automatische Buchung bei hinreichend zuverlässiger Erkennung, sonst unaufdringliche Kennzeichnung und einfache Korrektur). Die konkreten Zuverlässigkeitskriterien bleiben offen (O-18, nach Messung). |
| W-04 | **Dokumentiert**: Teams bleiben MVP; offene Teamregeln sind ausdrücklich im Pflichtenheft §5 aufgelistet (O-07), ohne sie festzulegen |
| W-05 | **Erledigt**: einheitliche Formulierung „bevorzugter Stack; begründete Abweichungen zulässig, aber vor grundlegenden Architekturänderungen abzustimmen“ in Architektur §1 und Register |
| W-06 | **Erledigt**: M0 ist ohne Messprotokoll abnehmbar; Messungen gehören zu M1b/M2 (`docs/04-entwicklungsplan.md`, `docs/03-repository-audit.md`) |
| W-07, W-08 | offen (in M1a/M1b zu konkretisieren) |
| W-09 | **bewusst offen** (D-3, O-13) |

Meilensteinangaben unten sind auf die neue Nummerierung umgestellt (M1 → M1b, M2 → M4, M3 → M5, M4 → M6, M5 → M7, M6 → M8, M7 → M9).

## 1. Gesamteindruck
Die Unterlagen sind konsistent strukturiert, priorisieren „Vision first“ sauber, trennen Erkennung und Spielregeln klar und vermeiden unbelegte Schwellenwerte. MVP und Erweiterungen sind über `planning/erweiterungsregister.md` gut getrennt. Die folgenden Punkte betreffen Widersprüche, Unschärfen und zu prüfende Annahmen.

## 2. Widersprüche und Unklarheiten

| ID | Fundstelle | Befund | Auswirkung | Vorschlag (nicht umgesetzt) |
|---|---|---|---|---|
| W-01 | `CLAUDE.md` („Entwicklung auf separatem Windows-PC“), Pflichtenheft §2 | Tatsächlich wird derzeit auf **macOS** entwickelt, Windows 11 folgt später. | Kamera-Backends unterscheiden sich (macOS: AVFoundation; Windows: Media Foundation/DirectShow). Kameratests auf macOS sind für das Ziel nicht repräsentativ. Skripte/Pfade müssen plattformneutral sein. | Dokumente auf „macOS + Windows 11, Ziel Windows 11“ anpassen (Entscheidung D-5). |
| W-02 | Pflichtenheft F-02, `CLAUDE.md`, Architektur §1 | „Ausschließlich klassische Bildverarbeitung“ vs. tatsächliche Absicht. | – | **Erledigt** durch ADR-0001 (bewusste Präzisierung). |
| W-03 | F-07 vs. F-06/F-08 | Automatisch buchen ohne Bestätigung, aber keine stille Falschbuchung und kein erfundener Treffer. | Zielkonflikt: Jede Automatik hat eine Fehlbuchungsrate > 0. Es fehlt eine Regel, wann gebucht und wann `NEEDS_REVIEW` gesetzt wird. | Explizite Buchungspolitik (Konfidenz-/Konsensbedingungen) definieren und als Kennzahlenpaar „Fehlbuchungsrate vs. Review-Quote“ messen; Schwelle erst nach Messungen (M2, endgültig M5) festlegen. |
| W-04 | F-12 (Teams = MUSS), O-07 | Teams sind MVP, aber Teamregeln sind ungeklärt. | MVP-Umfang und Datenmodell hängen an einer offenen Frage. | O-07 früh (vor Datenmodell-Entwurf M7) klären; Datenmodell teamfähig auslegen. |
| W-05 | `06` („Festgelegte Entscheidungen: Python/OpenCV + Node/TS + React + SQLite; getrennte Dienste“) vs. `02` („kein Dogma“) | Der Stack wird einmal als festgelegt, einmal als Ausgangsbasis bezeichnet. | Zwei Laufzeitumgebungen (Python + Node) auf dem Dell bedeuten zusätzlichen Installations-, Update- und IPC-Aufwand. Die beste Fremdbasis (ThrowVision) ist Python-Monolith (Flask/Socket.IO). | Stackfrage nach Freigabe der Vision-Baseline per ADR entscheiden (siehe Abschnitt 5). |
| W-06 | `03-repository-audit.md` „Erwartete Ergebnisse: Messprotokoll“ | In M0 durfte kein fremder Code ausgeführt werden, Hardware fehlt. | Messprotokoll in M0 nicht erstellbar. | Messprotokoll in M1b/M2 verschieben (umgesetzt im Entwicklungsplan). |
| W-07 | Testkonzept §1 („drei **synchron** zuordenbare Kameraperspektiven“) | UVC-Webcams haben keine Hardware-Synchronisation. | „Synchron“ ist nur per Software-Zeitstempel erreichbar. Für ruhende Darts unkritisch, für Bewegung/Herausziehen relevant. | Begriff definieren: „gleiche Szene nach Stillstand, Zeitstempelabstand ≤ x ms“ (x messen). |
| W-08 | F-04 (MUSS automatische Kamerazuordnung) vs. F-05 (SOLL Zahlenring-Orientierung) | F-04 hängt praktisch von einer Identifikationsmethode ab (USB-Portpfad, Seriennummer, visuelle Orientierung). Drei baugleiche OV9732-Module haben vermutlich keine unterscheidbare Seriennummer (Annahme). | F-04 könnte faktisch von F-05 (nur SOLL) abhängen. | Abhängigkeit explizit machen; Zuordnung über Portpfad **und** visuelle Prüfung vorsehen. |
| W-09 | `CLAUDE.md` „keine GPL-/Lizenzbindungen“ + `06` „mögliche spätere Open-Source-Veröffentlichung“ | Lizenz des eigenen Projekts ist offen. | Entscheidet, ob AGPL-vermerkte Modellgewichte (Ultralytics) oder GPL-Code überhaupt in Frage kommen. | Neue offene Frage O-13 (Entscheidung D-3). |

## 3. Technische Annahmen, die noch überprüft werden müssen
| ID | Annahme in den Unterlagen | Warum prüfen | Wann |
|---|---|---|---|
| A-01 | 3 × OV9732 „720p/30 fps“ gleichzeitig über einen Hub + aktive USB-3.2-Verlängerung (5 m) | Die Kameras sind (Annahme) USB-2.0-Geräte. Hinter dem Hub teilen sie sich einen USB-2.0-Bus (480 Mbit/s). Unkomprimiertes YUY2 1280×720@30 fps benötigt rechnerisch ≈ 442 Mbit/s pro Kamera – für drei Kameras unmöglich. **MJPEG ist daher Pflicht**; außerdem reservieren UVC-Kameras isochrone Bandbreite teils unabhängig von der Kompression. | M1b |
| A-02 | Kameras liefern 100° Sichtfeld | Weitwinkel → deutliche Linsenverzeichnung; Geraden (Dartschaft, Drähte) werden gekrümmt abgebildet. Linsenkalibrierung (Schachbrett) wird voraussichtlich nötig. | M2/M4 |
| A-03 | Winmau-Blade-6-Maße entsprechen den Normmaßen | Alle untersuchten Projekte nutzen 170/162/107/99/15,9/6,35 mm (Radien). Abweichungen von 1–2 mm verschieben Ring-Grenzen. | M1b/M2 (nachmessen) |
| A-04 | Plasma-Ice-Ringlicht ist für die Erkennung günstig | Reduziert Schatten (positiv); kann Farbsättigung der roten/grünen Felder verändern, was farbbasierte Auto-Kalibrierung beeinflusst. | M2/M4 |
| A-05 | Windows-Dienste für Vision (F-21, Architektur §6) | Ein Windows-Dienst (Session 0) hat ggf. keinen bzw. eingeschränkten Kamerazugriff; zusätzlich greifen die Kamera-Datenschutzeinstellungen von Windows 11. | M1b/M9 |
| A-06 | i3-10100 reicht für 3 Streams + Erkennung (+ ggf. ML-Inferenz) | Nur durch Messung belegbar; die i3-10100 hat eine integrierte Intel-UHD-630-Grafik, die OpenVINO möglicherweise nutzen kann (zu prüfen). | M1b/M2 |
| A-07 | Kamerapositionen/-halter | ThrowVision setzt laut README ca. 120°-Abstände, ca. 45° Neigung, 35–45 cm Abstand voraus. Unsere tatsächliche Montage (König-Halter) ist nicht dokumentiert. | M1b |

## 4. Trennung MVP / Erweiterungen
- **Sauber:** Ghost-Gegner, Themes, weitere Spielmodi und Statistiken sind als P1/Später geführt; die nötige Architekturvorsorge (Einzelwurf-Events, parametrisierte X01-Engine) ist benannt.
- **Hinweis:** Der MVP ist trotzdem umfangreich (Teams, Sets, alle In-/Out-Kombinationen, SSH/RDP, Updates mit Rollback, Autostart, Recovery). Das ist keine Inkonsistenz, aber ein Terminrisiko; die Vision-Gates (M1a–M6) schützen davor, dass die UI vorauseilt.
- **Präzisierung erledigt:** „ML-basierte Erkennung“ stand fälschlich unter „Nicht MVP“ und wurde mit ADR-0001 entfernt.

## 5. Möglicherweise zu früh festgelegte Architekturentscheidungen
| Entscheidung | Einschätzung |
|---|---|
| Getrennter **Node.js/TypeScript-Backend-Dienst** neben Python-Vision | Für einen Ein-Rechner-Betrieb nicht zwingend; ein Python-Backend (z. B. FastAPI) mit getrennten Modulen könnte Installation und Updates vereinfachen. Umgekehrt sprechen Typsicherheit und Web-Ökosystem für TS. Stand M0-Review: Der bevorzugte Stack (inkl. Node/TS) bleibt gültig; eine Abweichung wäre nur begründet und nach Abstimmung per ADR möglich. Hier lediglich als Beobachtung festgehalten. |
| React/Vite-Web-App | Unkritisch, aber erst ab M8 relevant – nicht vorziehen. |
| WebSocket-Ereignisnamen und REST-Endpunkte | Korrekt als „Vorschläge“ gekennzeichnet; erst nach Vision-Datenmodell festlegen. |
| SQLite + Eventlog | Gut begründet und unabhängig von der Vision-Wahl. |

## 6. Ergebnis
Keine Anforderung blockiert M1a/M1b. Nach dem M0-Review offen: konkrete Buchungskriterien (O-18, nach Messung), Teamregeln (O-07), W-07/W-08 sowie die bewusst offene Lizenzstrategie (W-09/D-3).
