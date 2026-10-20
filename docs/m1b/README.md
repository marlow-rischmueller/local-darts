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
| 4 | Neustart-Test (I-2, O-25) | Haupt-PC | **durchgeführt am 20.10.2026 (ein Neustart), nicht abgenommen**; Ergebnis §6 | [`04-neustart-test-vorbereitung.md`](04-neustart-test-vorbereitung.md) |
| 5 | Vergleich der drei Kameras bei gleicher Szene, Bildbeschädigungen, Streifen in der Windows-Kamera-App | Haupt-PC | durchgeführt, nicht abgenommen; Bildfehleranalyse **nicht abschließend** | [`05-vergleich-gleiche-szene-bildfehler.md`](05-vergleich-gleiche-szene-bildfehler.md) |
| 6 | Kamerazugriff in ThrowVision und AIDarts (Codeprüfung als Vorbereitung für M2) | – | durchgeführt; M2 nicht begonnen | [`06-oss-kamerazugriff-vorbereitung-m2.md`](06-oss-kamerazugriff-vorbereitung-m2.md) |
| 7 | Tauschtest P9 ↔ A4 (Kamera oder Anschluss?): Phase A vor dem Tausch, In-Memory-Diagnose je 60 s | Haupt-PC | **Phase A durchgeführt (20.10.2026). Laut Windows wurden A4 und P6 umgesteckt, P9 nicht (§7); portbezogene Diagnose aller drei Ports (§8); Positionen korrigiert, Widerspruch offen (§9)** | [`07-tauschtest-p9-a4.md`](07-tauschtest-p9-a4.md) |

Befunde aus Schritt 3:
- P6 schwarz: **nicht reproduzierbar**.
- A4/P6 ≈ 15 fps: bei Licht reproduziert, AE-Priorität plausibel.
- **neu:** beschädigte Bilder (E-5) und P6 zeitweise unregelmäßig (E-6).

Befunde aus Schritt 5:
- **Bei gleicher, heller Szene liefern alle drei ≈ 30 fps.** Die 15 fps hingen an Szene bzw. Licht.
- **Beschädigte Bilder** (magentafarben ab einer Zeile, danach fehlende Bilder) treten wiederholt an P9 auf.
- **Streifen in der Windows-Kamera-App** auch dort beobachtet. Die vom Nutzer gewählte auffällige Ansicht streamt **über P9**, nachgewiesen über den USB-Zustand am 20.10.2026; die anderen Ansichten sind A4 und P6 (§5.1). Die Ursache ist offen. *(Widerspruch zur späteren Klarstellung „Streifen = physisch MITTE, P9 = physisch LINKS“, ungeklärt; Schritt 7, `07-…` §9.)*
- Die Zeitstempel unter DSHOW sind in ≈ 16-ms-Stufen quantisiert.

Befunde aus Schritt 4 (Neustart, 20.10.2026):
- **DSHOW-Reihenfolge geändert:** vorher 0 = P9, 1 = A4, 2 = P6, jetzt **0 = A4, 1 = P6, 2 = P9**. OBS bleibt auf Index 3.
- **Instanz `YHTEK` von P9 zu A4 gewandert**; P9 erhielt eine neue Instanz mit neuer ContainerId. P6 blieb unverändert. R-37 ist damit bestätigt.
- **Stabil blieben nur die LocationPaths** je Port. Der Index muss bei jedem Start über den LocationPath neu aufgelöst werden.
- Die Kamera an A4 meldet ebenfalls die Seriennummer „YHTek“ (I-1 für A4 belegt).
- Alle drei Kameras liefern ≈ 30 fps (29,8–30,0). In je 3 s gab es **keine beschädigten Bilder, auch nicht an P9**. Das belegt nicht, dass die Ursache behoben ist.

Befunde aus Schritt 7 (Phase A, 20.10.2026):
- **Der Nutzer sah nach dem Neustart erneut Streifen in der Kamera-App, an der physisch mittleren Kamera.** Damit ist widerlegt, dass der Neustart den Fehler behoben hat. *(Die ursprünglich hier genannte Zuordnung „an P9“ war ungeprüft und ist nach Klarstellung des Nutzers widersprüchlich, siehe unten.)*
- **In-Memory-Diagnose über 60 s:**
  - **P9:** 48 von 1677 Bildern beschädigt (2,9 %), alle magenta ab einer Bildzeile. Auf 47 davon folgte eine Lücke; insgesamt 100 Lücken. 28,2 fps.
  - **A4:** 0 von 1770 beschädigt, 8 kurze Lücken, 29,7 fps.
- `precheck.py` (extern) löst den Index jetzt über den LocationPath auf und bricht ab, wenn die Zuordnung nicht eindeutig ist.
- **Nach dem Umstecken:**
  - Windows-Kennungen und DSHOW-Reihenfolge sind unverändert.
  - Laut Ankunftszeiten und Bildabgleich wurden aber **A4 und P6** umgesteckt, P9 nicht. Die Szenen von A4 und P6 haben die Ports getauscht.
- **Korrektur der Kamerapositionen (Nutzer, 20.10.2026):**
  - Die Perspektive „Fenster oben links“ (an P9) gehört zur physisch **LINKEN** Kamera.
  - Die App-Streifen zeigte die physisch **MITTLERE** Kamera.
  - Getauscht wurden die Stecker von MITTE und RECHTS.
  - Die frühere Zuordnung „Mitte = P9, Rechts = A4, Links = P6“ war ungeprüft.
  - Plausibel ist jetzt: P9 = LINKS; MITTE und RECHTS an A4/P6 in unbekannter Reihenfolge.
  - Widerspruch zur App-Zuordnung in `05-…` §5.1: ungeklärt.
- **Portbezogene Diagnose 02:22–02:27 (je 60 s):** P9, A4 und P6 je **0 / 1770** auffällige Bilder, je 29,71 fps.
  - An P9 waren es um 01:40, ohne Umstecken dazwischen, noch 48 / 1677.
  - Befund A (App, MITTE) und Befund B (OpenCV, P9) werden getrennt geführt (`07-…` §9).
- Diagnoseskripte und -daten liegen ab jetzt in `.local/m1b/` (von Git ignoriert, Projektregel in `CLAUDE.md`).

Grenzen dieses Stands:
- nur ein Neustart; kein Umstecken,
- kein Paralleltest mehrerer Kameras,
- kein Hub,
- kein Dell,
- keine produktive Kamerazuordnung implementiert.

Offene Punkte aus M1a: [`../m1a/README.md`](../m1a/README.md) §18.4.
