# Audit öffentlicher Implementierungen – verbindlicher erster Arbeitsschritt

## Ziel
Nicht nachbauen, bevor eine vorhandene Lösung auf Windows mit drei OV9732-Kameras hinsichtlich Erkennung, Kalibrierung, Performance, Lizenz und Wartbarkeit untersucht wurde. Aussagen unten sind **Kandidatenhinweise, keine geprüften Befunde**.

## Kandidaten
| Projekt | URL | Besonders zu prüfen |
|---|---|---|
| ThrowVision | https://github.com/kashiwagiren/ThrowVision | 3 Kameras, klassische/hybride Erkennung, Windows-Betrieb, Kalibrierung, Build und Lizenz |
| AIDarts | https://github.com/raphael-mendes-dev/AIDarts | OV9732-/Hub-Erfahrungen; tatsächliche ML-/ONNX-Abhängigkeiten; Lizenzkompatibilität |
| OpenDartboard | https://github.com/OpenDartboard/OpenDartboard | C++/OpenCV-Geometrie, Windows-Portierbarkeit, Wartungsstand |
| opencv-steel-darts | https://github.com/hanneshoettinger/opencv-steel-darts | Klassische geometrische Verfahren; Kamerazahl und Grenzen |
| dartboard-system | https://github.com/tetrahOh/dartboard-system | Modultrennung und Schnittstellen *(am 18.10.2026 nicht verfügbar, HTTP 404)* |
| lksmlr/autodarts | https://github.com/lksmlr/autodarts | Historische Referenz, Lizenz und technischer Stand; nicht mit offiziellem Autodarts verwechseln |
| Offizielles Autodarts | https://autodarts.com/de/downloads | **Nur unabhängige Hardware-/Funktionsbaseline**; keine Annahme über offenen Quellcode |

## Bewertungsmatrix (je 0–5, mit Belegen)
1. Lokale CPU-Tauglichkeit des Erkennungsverfahrens – klassisch, ML oder hybrid **gleichberechtigt**; Ausschluss nur bei Cloud-KI, großen generativen/VLM-Modellen oder GPU-Zwang *(präzisiert 18.10.2026, ADR-0001; vorher „klassische Bildverarbeitung ohne zwingendes ML“ als Ausschlusskriterium)*
2. Drei parallele USB-Kameras / OV9732-Kompatibilität
3. Windows 11 + i3-10100 Ressourcenbedarf
4. Kalibrierung und Wiederkalibrierung
5. Multi-Kamera-Fusion / Verdeckungen
6. Erkennungsqualität anhand reproduzierbarer Testdaten
7. Board-Leer-Erkennung, Deduplizierung, Ausfallbehandlung
8. Modulare Wiederverwendbarkeit / APIs
9. Aktueller Pflegezustand, Reproduzierbarkeit, Dokumentation
10. **Lizenzkompatibilität, Copyright, Drittkomponenten und Modellgewichte**

## Ablauf
1. Repo/Release/Commit pinnen; LICENSE, NOTICE, Abhängigkeiten, Build-Anleitung, Assets und Modelle prüfen.
2. Architektur skizzieren; Erkennungsverfahren und ggf. nicht-offene Komponenten feststellen.
3. Wo ohne Hardware möglich: Installierbarkeit, Beispielbilder, Unit-/Replay-Tests und Windows-Build prüfen. *(Ausführung fremden Codes nicht Teil von M0; freigegeben für M2 in isolierter Umgebung, ADR-0002.)*
4. Mit Hardware: parallele Streams, Latenz, Genauigkeit, Kalibrierung, Fehlerszenarien mit identischem Datensatz vergleichen. *(Nicht Teil von M0 – erfolgt in M1b/M2, `docs/04-entwicklungsplan.md`.)*
5. Empfehlung abgeben: übernehmen, modular adaptieren, als Referenz verwenden oder verwerfen; Kosten und Lizenzfolgen begründen.

## Rechtliche Stop-Regeln
Keine fremden Codeblöcke, Gewichte, Bilder oder Assets ohne Herkunfts- und Lizenzprüfung übernehmen. GPL-Pflichten bei Kombination/Verbreitung rechtlich/technisch prüfen; MIT-/Apache-Angaben nicht ungeprüft übernehmen. „Konzept nachbauen“ darf nicht zum Kopieren geschützter Implementierungsdetails führen. Bei unklarer Lizenz keine Übernahme.

## Zusatzprüfung bei ML-Komponenten *(seit 18.10.2026)*
Verfügbarkeit und Lizenz der Modellgewichte (inkl. Lizenzvermerke des Trainingswerkzeugs), CPU-Kompatibilität, unterstützte Inferenz-Backends, erwartete bzw. gemessene Performance, Optimierungsmöglichkeiten, Abhängigkeiten und Installationsaufwand.

## Erwartete Ergebnisse
`audit-matrix.md`, reproduzierbare Setup-Notizen, Liste lizenzrechtlicher Risiken, bevorzugte Test-Baseline, Alternativlösung und Entscheidungsanfrage an den Nutzer. Das **Messprotokoll** ist kein M0-Ergebnis; es entsteht in M1b (Hardware) und M2 (isolierter Baseline-Test) *(präzisiert im M0-Review 18.10.2026)*.

## Status
M0-Ergebnisse (18.10.2026) liegen unter `docs/m0/` (Einstieg: `docs/m0/README.md`) und sind zur Abnahme vorgelegt. ThrowVision ist als bevorzugte Test-Baseline angenommen (D-1, ADR-0002). `tetrahOh/dartboard-system` war am 18.10.2026 öffentlich nicht auffindbar (HTTP 404) und ist als derzeit nicht verfügbar gekennzeichnet (D-4).
