# Audit öffentlicher Implementierungen – verbindlicher erster Arbeitsschritt

## Ziel
Nicht nachbauen, bevor eine vorhandene Lösung auf Windows mit drei OV9732-Kameras hinsichtlich Erkennung, Kalibrierung, Performance, Lizenz und Wartbarkeit untersucht wurde. Aussagen unten sind **Kandidatenhinweise, keine geprüften Befunde**.

## Kandidaten
| Projekt | URL | Besonders zu prüfen |
|---|---|---|
| ThrowVision | https://github.com/kashiwagiren/ThrowVision | 3 Kameras, klassische Erkennung, Windows-Betrieb, Kalibrierung, Build und Lizenz |
| AIDarts | https://github.com/raphael-mendes-dev/AIDarts | OV9732-/Hub-Erfahrungen; tatsächliche ML-/ONNX-Abhängigkeiten; Lizenzkompatibilität |
| OpenDartboard | https://github.com/OpenDartboard/OpenDartboard | C++/OpenCV-Geometrie, Windows-Portierbarkeit, Wartungsstand |
| opencv-steel-darts | https://github.com/hanneshoettinger/opencv-steel-darts | Klassische geometrische Verfahren; Kamerazahl und Grenzen |
| dartboard-system | https://github.com/tetrahOh/dartboard-system | Modultrennung und Schnittstellen |
| lksmlr/autodarts | https://github.com/lksmlr/autodarts | Historische Referenz, Lizenz und technischer Stand; nicht mit offiziellem Autodarts verwechseln |
| Offizielles Autodarts | https://autodarts.com/de/downloads | **Nur unabhängige Hardware-/Funktionsbaseline**; keine Annahme über offenen Quellcode |

## Bewertungsmatrix (je 0–5, mit Belegen)
1. Klassische Bildverarbeitung ohne zwingendes ML (Ausschlusskriterium für Vision-Kern)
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
3. Wo ohne Hardware möglich: Installierbarkeit, Beispielbilder, Unit-/Replay-Tests und Windows-Build prüfen.
4. Nach Hardwarelieferung: parallele Streams, Latenz, Genauigkeit, Kalibrierung, Fehlerszenarien mit identischem Datensatz vergleichen.
5. Empfehlung abgeben: übernehmen, modular adaptieren, als Referenz verwenden oder verwerfen; Kosten und Lizenzfolgen begründen.

## Rechtliche Stop-Regeln
Keine fremden Codeblöcke, Gewichte, Bilder oder Assets ohne Herkunfts- und Lizenzprüfung übernehmen. GPL-Pflichten bei Kombination/Verbreitung rechtlich/technisch prüfen; MIT-/Apache-Angaben nicht ungeprüft übernehmen. „Konzept nachbauen“ darf nicht zum Kopieren geschützter Implementierungsdetails führen. Bei unklarer Lizenz keine Übernahme.

## Erwartete Ergebnisse
`audit-matrix.md`, reproduzierbare Setup-Notizen, Liste lizenzrechtlicher Risiken, Messprotokoll, bevorzugte Vision-Baseline, Alternativlösung und Entscheidungsanfrage an den Nutzer.
