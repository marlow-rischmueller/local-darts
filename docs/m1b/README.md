# M1b – Hardware- und USB-Diagnose (Arbeitsstand)

**Stand:** 20.10.2026 · **Status:** Vorphase am Windows-Haupt-PC läuft. **M1b ist nicht abgeschlossen.** Verbindliche Hardware- und Performancetests finden am Dell statt ([`../04-entwicklungsplan.md`](../04-entwicklungsplan.md), [`../07-umgebungen.md`](../07-umgebungen.md)).

**Priorität (Nutzerentscheidung 19.10.2026, D-12):**
- Primäre Strategie bleibt die **Wiederverwendung einer bestehenden Open-Source-Darterkennung**: ThrowVision isoliert in M2 testen, Entscheidung in M3.
- M1b liefert dafür die Hardwaregrundlagen, aber **keine Anforderungen an die Erkennung**.
- Die Architekturhypothese [H-01](../m3/H-01-zustandsbasierte-ereigniserkennung.md) und reduzierte Bildraten (5/10/15 fps) sind **nachrangig**. Sie werden bis nach M2 nicht weiterentwickelt.

| Nr. | Schritt | Rechner | Status | Dokument |
|---|---|---|---|---|
| 1 | USB- und Kameraidentifikation, Zuordnung OpenCV-Index ↔ Windows-Gerät | Haupt-PC | **vom Nutzer freigegeben (19.10.2026), Ausgangsbasis** | [`01-kameraidentifikation-haupt-pc.md`](01-kameraidentifikation-haupt-pc.md) |
| 2 | Einzeltests der Kameras an A4 und P6 (DSHOW, 1280×720, MJPG, 3 s) | Haupt-PC | durchgeführt, Raumlicht möglicherweise aus. Befunde in Schritt 3 neu bewertet | [`02-einzeltests-a4-p6.md`](02-einzeltests-a4-p6.md) |
| 3 | Wiederholung aller drei Kameras bei Raumlicht, UVC-Modi, P6/A4 gezielt, Belichtung | Haupt-PC | durchgeführt, nicht abgenommen. Siehe Befundzeilen unter der Tabelle | [`03-wiederholung-licht-modi-belichtung.md`](03-wiederholung-licht-modi-belichtung.md) |
| 4 | Neustart-Test (I-2, O-25) | Haupt-PC | **vorbereitet, nicht durchgeführt**; Basis am 20.10.2026 erneut geprüft; Neustart nur manuell durch den Nutzer nach Freigabe | [`04-neustart-test-vorbereitung.md`](04-neustart-test-vorbereitung.md) |
| 5 | Vergleich der drei Kameras bei gleicher Szene, Bildbeschädigungen, Streifen in der Windows-Kamera-App | Haupt-PC | durchgeführt, nicht abgenommen; Bildfehleranalyse **nicht abschließend** | [`05-vergleich-gleiche-szene-bildfehler.md`](05-vergleich-gleiche-szene-bildfehler.md) |
| 6 | Kamerazugriff in ThrowVision und AIDarts (Codeprüfung als Vorbereitung für M2) | – | durchgeführt; M2 nicht begonnen | [`06-oss-kamerazugriff-vorbereitung-m2.md`](06-oss-kamerazugriff-vorbereitung-m2.md) |

Befunde aus Schritt 3:
- P6 schwarz: **nicht reproduzierbar**.
- A4/P6 ≈ 15 fps: bei Licht reproduziert, AE-Priorität plausibel.
- **neu:** beschädigte Bilder (E-5) und P6 zeitweise unregelmäßig (E-6).

Befunde aus Schritt 5:
- **Bei gleicher, heller Szene liefern alle drei ≈ 30 fps.** Die 15 fps hingen an Szene bzw. Licht.
- **Beschädigte Bilder** (magentafarben ab einer Zeile, danach fehlende Bilder) treten wiederholt an P9 auf.
- **Streifen in der Windows-Kamera-App** auch dort beobachtet. Die vom Nutzer gewählte auffällige Ansicht streamt **über P9**, nachgewiesen über den USB-Zustand am 20.10.2026; die anderen Ansichten sind A4 und P6 (§5.1). Die Ursache ist offen.
- Die Zeitstempel unter DSHOW sind in ≈ 16-ms-Stufen quantisiert.

Grenzen dieses Stands:
- kein Paralleltest mehrerer Kameras,
- kein Hub,
- kein Dell,
- keine produktive Kamerazuordnung implementiert.

Offene Punkte aus M1a: [`../m1a/README.md`](../m1a/README.md) §18.4.
