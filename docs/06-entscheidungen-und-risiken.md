# Entscheidungen, Risiken und offene Punkte

## Festgelegte Entscheidungen
- Eigene App, offline/lokal, mögliche spätere Open-Source-Veröffentlichung.
- Lokale Erkennung auf der Ziel-CPU: klassisch, geometrisch, kompaktes ML (YOLO/ONNX Runtime/OpenVINO) oder hybrid, gleichberechtigt bewertet; keine Cloud-KI, keine großen generativen/VLM-Modelle, kein GPU-Zwang *(bewusste Präzisierung vom 18.10.2026, ADR-0001; ersetzt „klassische Bildverarbeitung“)*. Bewährte GitHub-Projekte als Baseline; keine unnötige Neuentwicklung.
- Drei OV9732-Kameras, Multi-Kamera-Fusion, möglichst automatische Kalibrierung mit optionalen Fixpunkten.
- Automatische Buchung bei hinreichend zuverlässiger Erkennung, sonst unaufdringliche Kennzeichnung ohne stille Falschbuchung; einfache manuelle Korrektur jedes Darts im aktuellen Turn; Usability sehr hoch priorisiert *(präzisiert 18.10.2026, Pflichtenheft v1.2 F-07/F-08)*.
- 501-MVP, alle Straight/Double/Master In-/Out-Kombinationen, Solo bis 4 Spieler, Teams, Profile, Basisstatistik, Checkout-Hilfe, Legs/Sets.
- Responsive dunkel-minimalistische Weboberfläche; TV/PC und Mobilgeräte gleichberechtigt.
- Autostart, lokale SSH/RDP-Wartung, Recovery, manuell freigegebene Updates mit Rollback.
- Bevorzugter Stack Python/OpenCV + Node/TS + React + SQLite; getrennte Dienste, Git-Monorepo. Begründete Abweichungen sind zulässig, aber vor grundlegenden Architekturänderungen abzustimmen und als ADR zu dokumentieren *(vereinheitlicht 18.10.2026)*.
- Vision-first, reproduzierbare Tests, kleine Meilensteine, Claude Code mit kontrollierter Autonomie.
- Entwicklung auf dem MacBook (bis M1a Schritt 2) und dem Windows-11-Haupt-PC (ab der Übergabe) über ein gemeinsames Git-Repository; Zielsystem Dell/Windows 11 Pro, ein **anderer** Rechner als der Haupt-PC; macOS-Tests sind kein Windows-Nachweis, Haupt-PC-Messwerte kein Dell-Nachweis *(D-5, präzisiert durch D-9, 18.10.2026; `docs/07-umgebungen.md`)*.

## Entscheidungen aus dem M0-Review (18.10.2026)
| ID | Entscheidung | Dokumentation |
|---|---|---|
| D-1 | ThrowVision ist als bevorzugte **Test-Baseline** angenommen; die endgültige Integrationsentscheidung ist offen (M3). Die 31/50 Punkte des Audits sind eine qualitative Bewertung, kein Messergebnis. | ADR-0002 |
| D-2 | Isolierte Ausführung von ThrowVision und Installation der dafür nötigen Abhängigkeiten in einer separaten Testumgebung sind grundsätzlich freigegeben (für M2) – kein Auftrag zur sofortigen Installation. Bedingungen in ADR-0002. | ADR-0002, `CLAUDE.md` |
| D-3 | Lizenzstrategie des eigenen Projekts wird vorerst **nicht** festgelegt; Open-Source-Veröffentlichung bleibt möglich. Lizenzbewertung ist vorläufig. | O-13, `docs/m0/04-lizenzbewertung.md` |
| D-4 | `tetrahOh/dartboard-system` ist derzeit nicht verfügbar (geprüft 18.10.2026, HTTP 404); keine Blockade, keine Ersatz-URL erfunden. | O-14, `docs/m0/02-repository-befunde.md` |
| D-5 | Entwicklungsumgebung korrigiert (macOS jetzt, Windows 11 später, Git als Austausch). | Pflichtenheft v1.2, `CLAUDE.md` |
| D-6 | Kleines Aufnahme-/Replay-Werkzeug freigegeben; zunächst nur Implementierungsplan, Umsetzung nach separater Freigabe. | `docs/m0/06-m1a-aufnahme-replay-plan.md` |

## Entscheidungen in M1a (18.10.2026)
| ID | Entscheidung | Dokumentation |
|---|---|---|
| D-7 | *(Python-Version abgelöst durch D-10)* Python 3.11.x als gemeinsame Basis (Nutzerentscheidung); isolierte `vision/.venv`; Abhängigkeiten exakt gepinnt in `vision/requirements.txt`/`requirements-dev.txt` (numpy 2.4.6, opencv-python 4.14.0.94, pytest 9.1.1). | ADR-0003 |
| D-8 | M1a-Umsetzung freigegeben; Schritt 1 ohne Live-Quelle. Erste Speicherform sind verlustfreie PNG-Einzelbilder (Nutzervorgabe); Unterscheidung von Referenz- (`reference`, verlustfrei) und Diagnoseaufnahmen (`diagnostic`) im Format verankert. | `docs/formats/recording-v1.md`, `docs/m1a/README.md` |
| D-9 | Drei getrennte Rechner: MacBook (bisherige Entwicklung), Windows-Haupt-PC (künftige Entwicklung und Windows-Tests, **nicht** der Dell), Dell (Zielsystem, verbindliche Hardware- und Performancetests). Die MacBook-Kamera wird bewusst nicht freigegeben (nicht erneut anfragen). Der erste echte Kameratest und M1a-Abnahmekriterium 3 erfolgen auf dem Windows-Haupt-PC statt auf macOS (Nutzervorgabe). | `docs/07-umgebungen.md`, `docs/m1a/README.md` §4/§12, `docs/m1a/windows-handover.md` |
| D-10 | **Python 3.13.x** (bevorzugt 3.13.16) ersetzt Python 3.11.x als gemeinsame Basis (Nutzerentscheidung 19.10.2026, nach isolierter Untersuchung); `requires-python = ">=3.13,<3.14"`; Paket-Pins unverändert; keine ML-Frameworks in diesem Schritt. Umgesetzt und getestet **nur auf dem Windows-Haupt-PC** (260/260, auch mit `-W error`); Dell und MacBook noch nicht unter 3.13 geprüft. ThrowVision bleibt isolierte M2-Baseline mit eigener Umgebung (D-1/D-2). Rückfall auf 3.11 ohne Codeänderung möglich. | ADR-0004, `docs/m1a/README.md` §14 |
| D-11 | **M1a abgeschlossen und fachlich abgenommen** (Entscheidung des Projektinhabers, 19.10.2026). Grundlage: Kriterien 1–5 erfüllt, 288/288 Tests auf dem Haupt-PC (Python 3.13.16), echte Aufnahmen mit einer OV9732 über DSHOW und MSMF inkl. `info`/`verify`/`replay`, manuell `replay --show` und Strg+C mit echter Kamera. Vorher freigegeben und umgesetzt: DSHOW fordert FourCC nach Größe und FPS an (Ursache: DSHOW setzt das Format beim Setzen der Größe zurück). Bekannte Einschränkungen akzeptiert und übertragen. | `docs/m1a/README.md` §16–§18 |

## Offene Entscheidungen vor/bei Umsetzung
| ID | Frage | Zeitpunkt |
|---|---|---|
Meilensteinangaben nach der Neunummerierung vom 18.10.2026 (`docs/04-entwicklungsplan.md`).

| ID | Frage | Zeitpunkt |
|---|---|---|
| O-01 | Welche öffentliche Vision-Baseline ist technisch und lizenzrechtlich geeignet? *(Teilweise beantwortet: ThrowVision als Test-Baseline angenommen (D-1); Integrationsentscheidung offen – ADR-0002)* | M3 |
| O-02 | Unterstützt USB-Hub samt aktiver Verlängerung 3×720p/30fps stabil? | M1b |
| O-03 | Sind Kameraidentitäten stabil, und ist Zahlenring-Erkennung für Zuordnung robust? | M1b–M4 |
| O-04 | Welche realistischen Genauigkeits-/Latenzschwellen gelten? | Nach M2 und M5/M6 |
| O-05 | Was gilt bei Nicht-Treffer/Bounce-out, Dart fällt heraus, Grenztreffer und uneindeutigen Frames? | M5–M7 |
| O-06 | Exakte Master-In/Out-Bull-Regeln und Checkout-Tabellen? | M7 |
| O-07 | Teamformat, Zugreihenfolge, gemeinsame Punkte und Statistikregeln? Offene Einzelregeln sind im Pflichtenheft §5 aufgelistet. | Vor Teamimplementierung M7 |
| O-08 | Definition von „Best of X Sets“ und Legs pro Set; sinnvolle Standardwerte? | M7 |
| O-09 | Einzelspieler-Leg-Abschluss, Pause, Abbruch und Wiederaufnahme? | M7 |
| O-10 | Authentisierung und Berechtigungen für lokale Steuerung/Admin-API? | M8–M9 |
| O-11 | Exakte Regeln für automatische Turn-Wechsel bei unsicherem Board-Leer-Zustand? | M6/M8 |
| O-12 | Ghost-Gegner: Wurf-/Turn-Timing, Auswahl „beste X“, vorzeitiger Checkout? | P1 |
| O-13 | Lizenzstrategie für eine spätere Veröffentlichung? **Bewusst offen (D-3).** Davon hängt u. a. ab, ob Ultralytics-Gewichte (AGPL-Vermerk) integriert oder weitergegeben werden können; vor Integration/Weiterverbreitung erneut prüfen. *(neu aus M0)* | vor erster Integration oder Weitergabe fremder Gewichte/Komponenten |
| O-14 | „dartboard-system“: `tetrahOh/dartboard-system` am 18.10.2026 nicht öffentlich auffindbar (HTTP 404). **Derzeit nicht verfügbar (D-4)**; nur bei verifizierbarer alternativer URL erneut prüfen. *(neu aus M0)* | bei Bedarf |
| O-15 | ~~Freigabe der isolierten ThrowVision-Ausführung~~ **Entschieden (D-2)**: grundsätzlich freigegeben für M2 unter den Bedingungen in ADR-0002. *(neu aus M0)* | erledigt |
| O-16 | ~~Entwicklungsumgebung korrigieren~~ **Erledigt (D-5)**. *(neu aus M0)* | erledigt |
| O-17 | Tatsächliche Kamera-Montagegeometrie (Winkel, Abstand, Höhe der König-Halter)? *(neu aus M0)* | M1b |
| O-18 | Buchungspolitik: konkrete Zuverlässigkeitskriterien für automatische Buchung vs. `NEEDS_REVIEW` (Pflichtenheft F-07/F-08)? *(neu aus M0)* | nach M2-Messung, endgültig M5 |
| O-19 | Welches Multi-Kamera-Fusionsverfahren? Kandidaten: Punktfusion mit Konfidenz-/Konsistenzprüfung; Achsenschnitt nur als **experimentelle Hypothese** (`docs/m0/03-algorithmen-kalibrierung-fusion.md` §3). *(neu aus M0-Review)* | M3 (Entscheidung), M5 (Umsetzung) |
| O-20 | Aufnahmeformat M1a: Speicherung der Kameradaten (MJPEG-Durchreichung vs. Neukodierung vs. Einzelbilder)? *(neu aus M0-Review)* **Teilweise entschieden (D-8):** v1 speichert verlustfreie PNG-Einzelbilder (Referenzaufnahmen); ob und welche kompaktere Diagnose-Speicherform ergänzt wird, wird nach Messungen mit echten Kameradaten entschieden. **Messung M1a Schritt 2 (MacBook, synthetisch):** ein PNG-Kodier-Thread schafft bei 720p/Stufe 3 nur ≈ 13–16 Bilder/s für nicht flache Inhalte, zwei Threads ≈ das Doppelte (`docs/m1a/README.md` §10a); Optionen (parallele Kodierung, Stufe 0/1, Diagnosespeicherung) dort. **Messung mit echten OV9732-Bildern (Haupt-PC i7-8700K, 19.10.2026, indikativ):** einfädig Stufe 3 ≈ 13–14,5 Bilder/s in `record` (≈ 69–77 ms je Bild inkl. ≈ 5 ms SHA-256), zwei Threads ≈ doppelt (nur gemessen); Puffer bei 30 fps nach ≈ 3,4–4,2 s voll (`docs/m1a/README.md` §16.6, §17.6). | M1a (PNG), M1b (Messung Dell, Entscheidung) |
| O-21 | **Welche Bildrate benötigt die Treffererkennung tatsächlich: 30 FPS, oder reichen 15, 10 oder 5 FPS?** Zu unterscheiden: **Kamera-FPS** (von der Kamera über Backend geliefert, inkl. Zahl verschiedener Bilder), **Aufnahme-FPS** (dauerhaft speicherbar) und **Erkennungs-FPS** (von der Erkennung tatsächlich verarbeitete Bilder je Kamera und Sekunde). Kriterien: Erkennungsquote, Fehlbuchungen, Latenz, Hand im Bild/Herausziehen/Board-leer, Bounce-outs, CPU am i3-10100, USB-Bandbreite (R-15), Speicherlast (R-24). Vorgehen: 30-fps-Aufnahmen im Replay auf 15/10/5 fps ausdünnen und vergleichen; verfügbare niedrigere MJPG-Modi der OV9732 prüfen. *(neu 19.10.2026, M1a-Abschluss, `docs/m1a/README.md` §18.5)* | M1b (Kameramodi), M2 (Baseline), M3/M5 (Entscheidung) |
| O-22 | Ursache der **bitgleichen Bildwiederholungen unter MSMF** (5 von 93 Bildern, jeweils 7–8 ms nach dem Vorgänger; DSHOW: keine) und ob ein Diagnosezähler für bitgleiche Folgebilder eingeführt wird (berührt `capture`, Format v1 §3a). Bei statischer Szene nur Diagnosebefund, kein Verlustnachweis. *(neu 19.10.2026, `docs/m1a/README.md` §17.4)* | M1b (Messung am Dell), Entscheidung durch Nutzer |
| O-23 | **Kamera-Backend am Dell:** DSHOW (MJPG anforderbar und nachweisbar, auf dem Haupt-PC ohne Wiederholungen) oder MSMF (FourCC nicht setzbar, Kameraformat nicht sichtbar)? Modusaushandlung je Kamera prüfen. *(neu 19.10.2026)* | M1b |
| O-24 | Warum liefern beide Backends nur ≈ 29 statt 30 verschiedene Bilder/s (Belichtungsautomatik/Licht oder Verlust vor OpenCV)? *(neu 19.10.2026, `docs/m1a/README.md` §17.4)* | M1b |

## Risiken und Gegenmaßnahmen
| Risiko | Gegenmaßnahme |
|---|---|
| R-01 USB-Strom/Bandbreite/Frame-Drops | Paralleler Lasttest; ggf. aktiver Hub, Ports/Topologie ändern |
| R-02 Kalibrierung nicht vollautomatisch möglich | Fixpunkte und geführte Korrektur vorsehen; Erfolg messen |
| R-03 Verdeckte Dartspitzen | Mehrkamera-Fusion, Unsicherheitsstatus, Korrektur statt Raten |
| R-04 Bestehende Repos ungeeignet/unvollständig | Vergleich mehrerer Kandidaten; modulare Ersatzstrategie |
| R-05 Lizenzkonflikt bei späterem Open Source | Audit vor Codeübernahme, Herkunfts-/NOTICE-Dokumentation |
| R-06 UI wird vor Vision zu groß | Vision-Meilensteine als Gates; minimaler UI-Scope bis M8 |
| R-07 Korrektur beschädigt Spielstand | Eventlog, deterministischer Replay, Revisionstests |
| R-08 Ausfall während steckender Darts | Recovery-Pending und explizite Boardzustandsprüfung |
| R-09 TV-Hochformat/Teilfenster unleserlich | Responsive E2E-Tests, Containergrößen, klare Typografieskala |
| R-10 Dell-Wärme/Windows-Updates/Autostart | Temperatur-/Lasttest, Updatefenster, Dienstüberwachung |
| R-11 Offene LAN-API wird missbraucht | Authentisierung, LAN-Firewall, getrennte Adminrechte |
| R-12 Modellgewichte mit AGPL-Vermerk (Ultralytics); Rechtsfolgen nicht abschließend beurteilt *(neu aus M0)* | Gewichte nur in der isolierten Testumgebung nutzen, nicht ins Repository; vor Integration/Weiterverbreitung Lizenzlage erneut prüfen (O-13); ggf. eigene Gewichte mit permissiver Trainingskette |
| R-13 Fremdmodelle auf fremdem Aufbau trainiert, Trainingsdaten unveröffentlicht *(neu aus M0)* | Messung auf eigenem Datensatz; klassischer Fallback; ggf. Feinabstimmung mit eigenen Daten |
| R-14 Basisprojekt mit einem Autor und kurzer Historie (ThrowVision) *(neu aus M0)* | gepinnter Commit; Übernahme nur modular und mit eigenen Tests; Wartung einplanen |
| R-15 Gemeinsamer USB-2.0-Bus hinter Hub: nur MJPEG realistisch, UVC-Bandbreitenreservierung *(neu aus M0)* | Kameratest K3/K4; Ports/Topologie variieren; reduzierte Modi |
| R-16 Baugleiche Kameras ohne unterscheidbare Seriennummer → Index-Wechsel *(neu aus M0)* | Zuordnung über USB-Portpfad + visuelle Plausibilisierung (Test K6) |
| R-17 100°-Weitwinkel-Verzeichnung verfälscht Linienfits und Homographie *(neu aus M0)* | Linsenkalibrierung je Kamera; Reprojektionsfehler messen |
| R-18 Heuristische Fusion liefert im Zweifel trotzdem einen Treffer *(neu aus M0)* | Fusion mit Konfidenz-/Konsistenzprüfung und `NEEDS_REVIEW` (Verfahren per M3 entscheiden, O-19); Kennzahl Fehlbuchungsrate |
| R-21 Ungeprüfte Fusionshypothese wird vorschnell zur Baseline *(neu aus M0-Review)* | Achsenschnitt nur nach mathematischer Prüfung, Simulation und Validierung auf Aufnahmen einsetzen |
| R-22 macOS-Ergebnisse werden fälschlich als Windows-Nachweis gewertet *(neu aus M0-Review)* | Testberichte nennen Plattform; Kamera-/USB-/Performance-Nachweise nur auf Windows/Zielsystem |
| R-26 Messwerte vom Windows-Haupt-PC (Bildrate, Verluste, CPU, PNG-Durchsatz, USB) werden fälschlich als Dell-Nachweis gewertet *(neu 18.10.2026, D-9)* | Protokolle nennen den Rechner; Haupt-PC-Werte als „indikativ“ kennzeichnen; verbindliche Messungen nur auf dem Dell (M1b) |
| R-19 Kamerazugriff aus Windows-Dienst/Session 0 bzw. durch Datenschutzeinstellungen blockiert *(neu aus M0)* | Test K7; Vision ggf. als Benutzerprozess per geplanter Aufgabe |
| R-20 Keine Replay-/Testfähigkeit in den Fremdprojekten *(neu aus M0)* | eigenes Aufnahme-/Replay-Werkzeug (M1a) |
| R-23 Python 3.11 erreicht am 31.10.2027 das Support-Ende; numpy ≥ 2.5 unterstützt 3.11 bereits nicht mehr, weitere Bibliotheken (z. B. ONNX Runtime/OpenVINO) könnten folgen *(neu aus M1a)* | **Behandelt durch D-10/ADR-0004 (19.10.2026): Wechsel auf Python 3.13.** Erledigt, sobald alle drei Rechner umgestellt sind (Haupt-PC: erledigt; Dell, MacBook: offen, R-30) |
| R-24 PNG-Referenzaufnahmen mit 3 × 720p × 30 fps sind auf dem i3-10100 möglicherweise zu langsam oder zu groß *(neu aus M1a; auf dem MacBook bestätigt: einfädig < 30 fps schon für eine Kamera, synthetisch gemessen, M1a §10a; 19.10.2026 mit echten OV9732-Bildern auf dem Haupt-PC bestätigt: ≈ 13–14,5 Bilder/s einfädig, M1a §17.6; Dell nicht gemessen)* | Verluste werden sichtbar gezählt (`buffer_full`), nicht verschwiegen; Messung am Dell mit `vision/tools/bench_png.py` in M1b; parallele Kodierung bzw. Stufe 0/1 prüfen; PNG nur für kurze Referenzclips; kompakte Diagnosevariante (O-20) |
| R-25 Unter Windows hat `time.monotonic()` mit Python 3.11 nur ca. 15,6 ms Auflösung *(neu aus M1a)* | Sitzungsuhr `time.perf_counter_ns()`; tatsächliche Auflösung wird je Sitzung protokolliert und in M1b auf dem Dell geprüft. *Unter Python 3.13 nutzt `time.monotonic()` auch unter Windows `QueryPerformanceCounter()` (auf dem Haupt-PC gemessen: 100 ns statt 15,625 ms, ADR-0004); die Sitzungsuhr bleibt dennoch `perf_counter_ns`.* |
| R-27 OpenVINO unter Python 3.13 nicht praktisch getestet (Wheels für Windows/cp313, Verhalten auf dem i3-10100, Zusammenspiel mit numpy 2.4.6) *(neu 19.10.2026, ADR-0004)* | Vor Nutzung in isolierter Umgebung prüfen (M2/M3); Aufnahme als Abhängigkeit nur nach Freigabe; Rückfall auf 3.11 bleibt möglich |
| R-28 ONNX Runtime unter Python 3.13 nicht praktisch getestet *(neu 19.10.2026, ADR-0004)* | wie R-27 |
| R-29 Offline-Betrieb und Telemetrie von ML-Backends ungeprüft; OpenVINO enthält nach bisherigem Kenntnisstand eine optionale Telemetrie-Komponente [Annahme] *(neu 19.10.2026, ADR-0004)* | Im fertigen System darf keine Telemetrie Daten übertragen: Telemetrie nachweislich deaktivieren bzw. nicht installieren; Offline-Test ohne Netzwerk und Beobachtung ausgehender Verbindungen bei der Integration |
| R-31 Windows PowerShell beendet `record` bei Strg+C hart, wenn dessen Ausgabe umgeleitet oder gepipet ist (`>`, `\|`); die Sitzung bleibt im Absturzzustand `recording`, die Kamera gibt nur das Betriebssystem frei *(neu 19.10.2026, gemessen auf dem Haupt-PC mit simulierten Kameras, `docs/m1a/README.md` §15.2)* | In allen Anleitungen: `record` in PowerShell nicht umleiten, für Protokolle `cmd /c "… > datei 2>&1"`; absturzfestes Format (lesbar mit `--allow-incomplete`) bleibt die Rückfallebene. Für den späteren Dauerbetrieb (Autostart, Dienst) Beenden über ein eigenes Signal/Ereignis statt über die Konsole vorsehen (M1b/M9) |
| R-32 Umgeleitete Konsolenausgabe unter Windows ist cp1252 und wird von Windows PowerShell 5.1 als Codepage 850 gelesen (Umlaute verfälscht) *(neu 19.10.2026; Absturz durch `UnicodeEncodeError` behoben, W-3)* | Kein Einfluss auf Aufnahmedaten (`session.json`/`frames.csv` sind UTF-8 bzw. ASCII); Abhilfe für Protokolle dokumentiert (`vision/README.md`); Maschinenlesbares über `info --json` (bytegenau UTF-8) |
| R-30 Python-3.13-Umgebung nur auf dem Windows-Haupt-PC geprüft; Dell und MacBook ungeprüft, Patchversionen können abweichen *(neu 19.10.2026, ADR-0004)* | Dell: 3.13.16 installieren und Tests vor/mit M1b; MacBook: bei nächster Nutzung umstellen und testen; jedes Protokoll nennt Rechner und Python-Version |
| R-33 MSMF liefert bitgleiche Bildwiederholungen als gültige Frames; der gemessene Übernahme-Takt kann die Zahl verschiedener Bilder überschätzen *(neu 19.10.2026, Haupt-PC, eine OV9732; Ursache ungeklärt, O-22)* | Zahl verschiedener Bilder in Messungen getrennt ausweisen; am Dell erneut messen; DSHOW als Vergleich; keine automatische Verwerfung ohne Entscheidung |
| R-34 Modusaushandlung ist backend- und kameraabhängig: `set()` = `True` und gemeldete Werte beweisen keinen Modus (DSHOW fiel mit FourCC-zuerst unbemerkt auf YUY2 mit ≈ 2–6 fps zurück) *(neu 19.10.2026, behoben für DSHOW, M1a §17)* | Reihenfolge DSHOW Größe → FPS → FourCC (Regressionstests); je Kamera und Rechner gemeldeten Modus **und** gemessenen Takt prüfen; andere Backends erst nach Messung ändern |
| R-35 Vom Backend als gelesen gemeldete Schwarz- oder Fehlbilder werden als gültige Frames gespeichert und könnten später die Erkennung stören *(neu 19.10.2026; beobachtet nur mit alter DSHOW-Reihenfolge/YUY2)* | in Messungen auswerten; Plausibilitätsprüfung (Diagnose, keine stille Verwerfung) in M6 bzw. bei Bedarf früher; Erkennung darf aus solchen Bildern keine Treffer erzeugen |
| R-36 DSHOW zählt virtuelle Kameras (z. B. OBS Virtual Camera) als Geräteindex mit; Indizes unterscheiden sich je Backend *(neu 19.10.2026, Haupt-PC)* | Index je Aufnahme protokollieren und visuell prüfen; stabile Zuordnung über Gerätemerkmale (R-16, M1b/M4); auf dem Dell keine virtuellen Kameras installieren |

## Entscheidungsvorlage für Claude Code
Für wesentliche Abweichungen: Ausgangsproblem, Alternativen, Auswirkungen auf Lizenz/Leistung/Wartbarkeit/Usability, Testnachweise, klare Empfehlung, benötigte Nutzerfreigabe. Entscheidung als ADR in `docs/adr/` ablegen.
