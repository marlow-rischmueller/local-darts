# M1b – Hardware- und USB-Diagnose (Arbeitsstand)

**Stand:** 23.10.2026 · **Status:** Vorphase am Windows-Haupt-PC durchgeführt; Dell-Messungen (Schritte 8–11) als vorläufiger Arbeitsstand. **M1b ist nicht abgeschlossen.** Verbindliche Hardware- und Performancetests finden am Dell statt ([`../04-entwicklungsplan.md`](../04-entwicklungsplan.md), [`../07-umgebungen.md`](../07-umgebungen.md)).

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
| 8 | **Dell:** Abdeckungsidentifikation L/M/R, USB-Zuordnung, Einzeltests 3 × 60 s, Paralleltests 2 × 300 s (In-Memory, CPU/RAM) | **Dell** | **durchgeführt am 21.10.2026 (unbeaufsichtigt), vorläufiger Arbeitsstand, nicht abgenommen** | [`08-dell-usb-und-kamerastabilitaet.md`](08-dell-usb-und-kamerastabilitaet.md) §1–§8 |
| 9 | **Dell:** Vergleich M + R 900 s, Referenz bei Deckenlicht 60 s, zyklische Kabelrotation, neue Identifikation, 2 × 1200 s L + M + R, 18 Öffnungszyklen, 12 Zyklen Öffnungsreihenfolge/Verzögerung | **Dell** | **durchgeführt am 21.10.2026, vorläufiger Arbeitsstand, nicht abgenommen** | [`08-dell-usb-und-kamerastabilitaet.md`](08-dell-usb-und-kamerastabilitaet.md) §9 |
| 10 | **Dell, Kameraset B** am provisorischen Dartboard-Aufbau (LED-Lichtring): Identifikation über den Bildausschnitt, 24 Öffnungszyklen, 1200 s Dauertest, Bildqualität, erste ThrowVision-Ausführung in einer Sandbox | **Dell** | **durchgeführt am 22.10.2026, vorläufiger Arbeitsstand, nicht abgenommen** | [`08-dell-usb-und-kamerastabilitaet.md`](08-dell-usb-und-kamerastabilitaet.md) §10 |
| 11 | **Dell, endgültiger Wandaufbau:** USB-Hub + aktive 5-m-Verlängerung (Topologie, Identifikation, 240 s parallel, 4 Öffnungszyklen), ThrowVision als vollständige Anwendung am TV (Kalibrierung, Practice, 501-Spiel, Leistung) | **Dell** | **durchgeführt am 23.10.2026, vorläufiger Arbeitsstand, nicht abgenommen** | [`08-dell-usb-und-kamerastabilitaet.md`](08-dell-usb-und-kamerastabilitaet.md) §11 |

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

Grenzen dieses Stands (Haupt-PC, Schritte 1–7):
- nur ein Neustart; kein Umstecken,
- kein Paralleltest mehrerer Kameras,
- kein Hub,
- kein Dell,
- keine produktive Kamerazuordnung implementiert.

Befunde aus Schritt 8 (Dell, 21.10.2026, vorläufig):
- **Zuordnung (Zustand 21.10., ohne Neustart):** L = DSHOW 0 = `USB(13)`, M = 1 = `USB(6)`, R = 2 = `USB(5)`, alle am selben Intel-Controller, ohne Hub.
  - Index ↔ LocationPath ist direkt gemessen (Streaming-Gegenprobe).
  - Kamera ↔ Index ist gestützt (Abdeckung, Kontinuität, Szenenvergleich).
  - Physische Buchsen und Neustartfestigkeit sind offen.
- **Alle drei gleichzeitig mit 1280×720 MJPG:** ja. L und R liefern einzeln und parallel 29,71 fps ohne Lesefehler und ohne Verdachtsfall.
- **M episodisch gestört:** Einzel und Parallel 1 nur 19,7 fps, 1046 automatische Magenta-Verdachtsfälle (5 visuell bestätigt), danach Lücken. Parallel 2 fehlerfrei mit 29,71 fps.
  - Keine Beeinflussung von L und R.
  - Der Bildausschnitt von M verschob sich während der Messungen um bis zu 13 px.
  - Ursache offen; kein Defektschluss.
- **Last:** drei Streams inkl. Diagnose ≈ 1 logischer Prozessor (≈ 13 % des i3-10100), ≈ 0,45 GB privater Speicher.
- Nur Tageslicht; kein LED-Ring, kein Hub, keine Verlängerung.
- *Korrektur (21.10.2026, abends):* Die 1046 Verdachtsfälle sind 1036 Magenta-Verdachtsfälle + 10 schwarze Bilder. „L und R ohne Verdachtsfall“ gilt nur bis 15:31; R ist ab 16:38 ebenfalls betroffen (Schritt 9).

Befunde aus Schritt 9 (Dell, 21.10.2026, vorläufig; `08-…` §9):
- **Vor der Rotation:**
  - 900 s M + R: M 29,53 fps mit 180 Verdachtsfällen, R 28,28 fps mit 879 Verdachtsfällen und 102 Lücken > 100 ms.
  - Beschädigungen an M und R visuell bestätigt.
  - 60 s L + M + R bei Deckenlicht ohne Auffälligkeit.
- **Kabelrotation** (L ← Kabel R, M ← Kabel L, R ← Kabel M):
  - Gemessen hängen jetzt L an HS05 (Index 2), M an HS06 (Index 1) und R an HS13 (Index 0). L und R haben also die Ports getauscht.
  - Instanzen und LocationPaths gehören zum Port, nicht zum Modul. Nur die Abdeckung belegt das Modul.
  - Herunterfahren mit Schnellstart, kein Kaltstart der Kernelsitzung.
- **Nach der Rotation:**
  - 2 × 1200 s, alle drei Kameras mit je 29,71 fps, 0 Verdachtsfälle, 0 Lesefehler.
  - 18 Öffnungszyklen: M 5/18 Starts gestört (stark), R 5/18 (mild), L 0/18.
  - Visuell bestätigt: M 15 Bilder, R 7 Bilder.
- **Muster:** Gestörte Streams waren von Beginn an gestört. Kein fehlerfreier Stream wurde später gestört [Hypothese: Entscheidung beim Streamstart].
- **Bewertung (vorläufig, Sicherheit mittel):**
  - Die Störungen folgen den Modulen M und R, nicht den Kabeln oder Ports.
  - Die LiveKernelEvent-1a8-Einträge sind Meldeversuche eines einzigen Live-Dumps vom 19.10. (Grafiktreiberinstallation) und für die Kameras nicht relevant.
  - Empfehlung: M und R ersetzen bzw. reklamieren, den Ersatz mit dem Öffnungszyklen-Test prüfen; Halterung von L fixieren (Drift ≈ 1 px/min).
- **M1b bleibt offen.**

Befunde Öffnungsreihenfolge/Verzögerung/Einschwingzeit (Dell, 21.10.2026 20:13–20:24, vorläufig; `08-…` §9.8):
- 12 Zyklen, alle 6 Reihenfolgen ohne und mit 3 s Pause; jede Kamera 4× an jeder Position.
- Jede Kameraöffnung startet den USB-Stream viermal (`VideoCapture` und `set` Höhe/FPS/FourCC).
- Gestört (visuell bestätigt): M 2/12, R 3/12, L 0/12. M und R auch als erste Kamera gestört; kein belastbarer Effekt von Position oder Pause (4/18 vs. 1/18, nicht gesichert).
- Einschwingzeit 20 s statt 3 s ohne Nutzen: kein gestörter Stream erholte sich.
- Abgleich: ThrowVision öffnet anders (Parameter beim Öffnen); diese Öffnungsart ist noch nicht gemessen.
- **M1b bleibt offen.**

Befunde ThrowVision-Öffnungsart (Dell, 21.10.2026 20:32–20:42, vorläufig; `08-…` §9.9):
- ThrowVision unverändert landet mit OpenCV 4.14 im Ersatzweg (`float`-Parameter abgelehnt): YUY2, 10 fps bei 1280 × 720.
- Mit `int`-Parametern: 1 statt 4 Stream-Starts, ≈ 2 s schneller je Kamera.
- 12 Zyklen in dieser Art: M 5/12, R 2/12, L 0/12 gestört (visuell bestätigt) – kein Unterschied zur bisherigen Öffnung.
- Korrektur: Streams können auch nach fehlerfreiem Start später gestört werden (M) oder vorübergehende Episoden zeigen (R); laufende Überwachung statt reiner Startprüfung nötig.
- **M1b bleibt offen.**

Befunde Kameraset B (Dell, 22.10.2026 17:05–18:03, vorläufig; `08-…` §10):
- Set A vollständig durch Set B ersetzt (Module und Kabel), gleiche Ports. Aufbau **provisorisch**: Scheibe mit Surround und LED-Lichtring auf dem Boden, Halterungen teils geklebt; keine Würfe, keine Kalibrierung.
- Identifikation ohne Abdeckung über den Bildausschnitt: **S20** = Index 0/HS06, **S15** = Index 1/HS05, **S16** = Index 2/HS13; automatisch wiederholbar, eindeutig.
- Direkte Öffnung mit `int`-Parametern: in allen 75 Öffnungen MJPG 1280 × 720, 1 USB-Streamstart, erstes Bild nach 0,4–0,65 s, gemessen 29,7 fps (gemeldet 0,0).
- **24 Öffnungszyklen: 0/24 auffällige Starts je Modul**; Dauertest 1200 s: 29,71 fps je Kamera, keine Verdachtsfälle, schwarzen Bilder, Lücken > 100 ms oder Lesefehler. Gegenüber A-M/A-R statistisch deutlich weniger Startfehler.
- Bildqualität brauchbar; helle Segmente bei S15/S16 überbelichtet; Bilddrift S20 bis ≈ 30 px, S15 bis ≈ 62 px (Halterungen), S16 stabil.
- ThrowVision-Kameraöffnung im Original: Voreinstellung 1080p → MJPG 720p mit 30 fps (hochskaliert), Einstellung 720p → YUY2 mit 10 fps.
- ThrowVision-ML-Kalibrierung offline (nach Installation der Visual-C++-Laufzeit durch den Projektinhaber): 6/6 melden Erfolg (2,2–2,5 px), aber **4/6 sind spiegelverkehrt** (Zahlenprobe). Eigene Plausibilitätsprüfung nötig. CPU-Inferenz ≈ 1,0 s (Kalibriermodell) bzw. ≈ 0,13 s (Spitzenmodell) je Bild.
- **M1b bleibt offen.**

Befunde endgültiger Wandaufbau (Dell, 23.10.2026 21:00–22:52, vorläufig; `08-…` §11):
- **USB:** Die drei Kameras hängen an einem busgespeisten USB-2.0-Hub (1A40:0101) hinter einer aktiven 5-m-Verlängerung (Genesys-Hub-Chip) an HS05. Alle laufen mit High Speed über **eine** gemeinsame Verbindung.
- **Zuordnung** bildbasiert eindeutig: **S20 = Index 1, S15 = 2, S16 = 0**.
- **Kurztest:**
  - 240 s parallel: je 29,708 fps, 0 Bildfehler, 0 Lücken > 100 ms (max. 52 ms), 0 Lesefehler, 0 Windows-Ereignisse.
  - 4 Öffnungszyklen: 0/12 auffällige Starts.
  - Bilddrift < 1 px dank Verschraubung.
  - **Hub für MJPG geeignet**, für unkomprimiertes YUY2 reicht die Bandbreite nur für eine Kamera.
- **ThrowVision** (Commit `02ec1c6`) lief **unverändert als vollständige Anwendung** am TV: Kalibrierung, Practice, 501-Spiel mit Turn-Review, Statistik.
  - **Kalibrierung:** ML-Kalibrierung bei Cam S16 erneut **gespiegelt** trotz gemeldetem Erfolg; neue Händigkeitsprüfung 6/6 bestätigt.
  - **Fehler in ThrowVision:** Ringklassen vertauscht, Folge ist eine radiale Zusatzkorrektur, die Triple, Double und Bull als Single zählen würde. Umgehung: Accept.
  - **Startprüfung** scheitert am Hub, weil sie die Kameras ohne Format öffnet. Umgehung: F5.
  - **501:** 29–30 von 35 Darts richtig bei langsamem Wurftempo; die obere Kamera wird bei Darts im Bereich der 20 oft verworfen (Prüfmodell fehlt im Repository).
  - **Tempo:** Erkennung strikt Dart für Dart; Median 1,6 s bis zur Anzeige plus 1,0 s Bestätigung, keine Warteschlange, Turn-Review ist Pflicht.
  - **Leistung:** ThrowVision 58 % der Gesamt-CPU im Mittel (eigenes Werkzeug für drei Kameras ≈ 13 %).
- **Bewertung Projektinhaber:** Die Wartezeit zwischen den Würfen macht ThrowVision unbrauchbar. **Nicht geeignet.**
- **Für M3:** Werfen ohne Pause, Auswertung mehrerer Darts aus dem Board-Zustand spätestens beim Herausziehen (stützt H-01).
- Korrektur: System-CPU-Werte dieses Tages enthalten bis ≈ 12,5 Prozentpunkte eines hängengebliebenen eigenen Hilfsprozesses.
- **Autodarts-Vergleich** (Selbsttest des Projektinhabers, Analyse nur lesend, `08-…` §11.6): Median 0,2 s bis zur Wurfmeldung, ≈ 3 ms Rechenzeit je Dart, ≈ 10 % CPU. Klassische Pipeline: Differenz zum Board-Zustand, Schaftlinien, Schnittpunkt in der Board-Ebene. Kalibrierung über die Cloud. Dient nur als Referenz (Konto, Cloud, proprietär).
- **Letzter OSS-Check** (`08-…` §11.7): Einziger neuer Kandidat mit lohnendem Test ist **abartholomaei/dartscore** (MIT, offline, drei OV9732 an einem USB-2.0-Hub als Referenz). Risiko: Kameraöffnung unter Windows. richiela/opendarts hat keine eigene Spieloberfläche. Nichts gestartet.
- **Firewall bereinigt (23:55):** Die zwei beim ThrowVision-Start angelegten `python.exe`-Regeln sind entfernt; keine anderen Regeln geändert (`08-…` §11.3).
- **Offen:** Entscheidung dartscore-Test oder Architekturplanung M3.
- **M1b bleibt offen.**

Offene Punkte aus M1a: [`../m1a/README.md`](../m1a/README.md) §18.4.
