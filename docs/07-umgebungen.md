# Entwicklungs-, Test- und Zielumgebungen

**Stand:** 18.10.2026 (Nutzervorgabe vor dem Wechsel der Entwicklungsumgebung) · präzisiert D-5, siehe D-9 in `06-entscheidungen-und-risiken.md` · ergänzt 19.10.2026 um den Python-Stand je Rechner (D-10, ADR-0004).

Es gibt **drei getrennte Rechner**. Der Austausch läuft ausschließlich über das gemeinsame private Git-Repository. Lokale Daten (virtuelle Umgebung, Aufnahmen, Konfiguration) werden **nicht** übertragen, sondern je Rechner neu angelegt.

| # | Umgebung | Rolle | Gültigkeit von Ergebnissen |
|---|---|---|---|
| 1 | **MacBook** (macOS, Apple M1 Pro) | bisherige Entwicklung und Dokumentation (M0, M1a Schritt 1 und 2). Ab dem nächsten Arbeitsschritt nicht mehr primäre Entwicklungsumgebung. | plattformunabhängige Tests; **kein** Windows-Nachweis, **kein** Hardware-Nachweis. Die MacBook-Kamera wurde **bewusst nicht freigegeben**; auf macOS gibt es keine echten Kameratests. |
| 2 | **Windows-Haupt-PC** (Windows 11, Intel Core i7-8700K) | künftige Entwicklung; Windows-Kompatibilitätstests (Tests, CLI, Pfade, Konsole, Kamera-Backends MSMF/DSHOW); erste echte Kameraaufnahme (M1a, Abnahmekriterium 3) | **Windows-Kompatibilität** ja. Messwerte (Bildrate, Frame-Verluste, CPU-Last, PNG-Durchsatz, USB-Verhalten) sind **nur indikativ** und gelten **nicht** für den Dell. |
| 3 | **Dell OptiPlex 3090 SFF** (Windows 11 Pro, i3-10100, 16 GB, keine dGPU) | späteres produktives Zielsystem; verbindliche Hardware-, USB- und Performancetests (ab M1b: 3 × OV9732, Hub, aktive Verlängerung) | **einzige** Grundlage für verbindliche Aussagen zu USB-Bandbreite, CPU-Last, Frame-Drops, Wärme und Dauerbetrieb |

## Python-Stand je Rechner (19.10.2026, ADR-0004)
Basis ist seit 19.10.2026 **Python 3.13.x**, bevorzugt **3.13.16** (vorher 3.11.x, ADR-0003).

| Rechner | CPU | Python in `vision/.venv` | Unter 3.13 geprüft |
|---|---|---|---|
| MacBook | Apple M1 Pro | bisher 3.11.17 (Homebrew) | **nein** – bei nächster Nutzung umstellen (`brew install python@3.13`, `.venv` neu, Tests) |
| Windows-Haupt-PC | Intel Core i7-8700K | **3.13.16** (`C:\Python313`) | **ja**: 260/260, auch mit `-W error`, `pip check`, NumPy-/OpenCV-Importtest (`docs/m1a/README.md` §14) |
| Dell OptiPlex 3090 | Intel Core i3-10100 | noch nicht eingerichtet | **nein** – vor/mit M1b mit derselben Patchversion 3.13.16 |

Die Migration ist bisher **nur auf dem Windows-Haupt-PC** praktisch getestet.

## Regeln
- **Windows-Haupt-PC ≠ Dell.** Beide laufen unter Windows 11, sind aber verschiedene Rechner mit anderer CPU, anderem USB-Controller, anderem Datenträger und anderen Treibern.
- Ein grüner Lauf auf macOS ist kein Windows-Nachweis. Ein grüner Lauf auf dem Haupt-PC ist ein Windows-Nachweis, aber **kein Dell-Nachweis** für Hardware und Leistung.
- Jedes Testprotokoll nennt den Rechner (MacBook / Haupt-PC / Dell), das Betriebssystem, die Python-Version (pytest-Kopfzeile) und den Git-Commit.
- Kameratests auf dem Haupt-PC sind **Funktionsproben** (öffnet, nimmt auf, wird geprüft und wiedergegeben). Eine einzelne OV9732 darf dort testweise angeschlossen werden; Aussagen zum Dreikamerabetrieb, zum Hub und zur Last gehören nach M1b auf den Dell.
- Datenverzeichnisse (`LOCALDARTS_DATA_DIR`) liegen je Rechner **außerhalb** des Repositorys; es gibt bewusst keinen Standardpfad.

## Übergaben
- MacBook → Windows-Haupt-PC: [`m1a/windows-handover.md`](m1a/windows-handover.md) (Stand 18.10.2026).
- Haupt-PC → Dell: wird vor M1b beschrieben.
