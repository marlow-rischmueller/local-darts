# M1b am Dell: USB-Zuordnung und Kamerastabilität (Einzel- und Parallelbetrieb)

**Stand:** 21.10.2026, ergänzt 19:40 (§9), 20:30 (§9.8) und 20:50 (§9.9); 22.10.2026 Kameraset B (§10) · **Status: vorläufiger M1b-Arbeitsstand, nicht abgenommen.** M1b ist nicht abgeschlossen. Bewertung und fachliche Freigabe liegen beim Projektinhaber.

> **Korrekturen und Fortsetzung (21.10.2026, nach Erstellung von §1–§8):**
> - Die „1046 Verdachtsfälle“ (§5.1, §6.1) enthalten 10 schwarze Bilder. Getrennt gezählt: **1036 Magenta-Verdachtsfälle + 10 schwarze Bilder** (Parallel 1, M).
> - Die Aussage „An L und R keine Verdachtsfälle“ (§6.1 Nr. 4) gilt nur für 15:17–15:31. **Ab 16:38 zeigte auch R visuell bestätigte Beschädigungen** (§9.2).
> - Kamerakabel zyklisch rotiert, neue Identifikation, weitere Messungen und Bewertung: **§9**. §1–§8 bleiben als Stand von 15:39 unverändert.

**Durchführung:** unbeaufsichtigt (Projektinhaber abwesend), 15:07–15:39 Ortszeit; Kamerazugriff 15:11–15:15 (Gegenprobe) und 15:17–15:31 (Messungen, Hardware-Laufzeit insgesamt 833 s). Kein physischer Eingriff, kein Neustart, keine Treiber-, Geräte-, Energie-, Netzwerk- oder Kameraeinstellungen verändert (keine Belichtungs-, Gain- oder sonstigen UVC-Einstellungen). Keine neue Abhängigkeit, kein Produktionscode geändert.

## 1. Ziel
- **Teil A:** Kette physische Kamera L/M/R → DSHOW-Index → DevicePath → Kamera-Instanz → USB-Verbundgerät → LocationPath → logischer Port am Dell ermitteln und belegen.
- **Teil B–F:** Stabilität der drei OV9732 am Dell mit 1280×720, MJPG, 30 fps über DSHOW: je 60 s einzeln, 2 × 300 s parallel. Bildrate, Bildabstände, Lesefehler, Bildfehler-Verdachtsfälle, Helligkeit, CPU und RAM.

## 2. Umgebung
| | |
|---|---|
| Rechner | Dell OptiPlex 3090 SFF `Dart-PC`, Intel Core i3-10100 (4 Kerne / 8 logische Prozessoren), 16 GB RAM (16 098 MB gemeldet), Intel UHD 630, Windows 11 Pro 10.0.26200 |
| Energie | Schema „Ausbalanciert“; Standby und Ruhezustand im Netzbetrieb „nie“; selektives USB-Energiesparen aktiviert (nur gelesen, nicht verändert) |
| Software | Python 3.13.16, OpenCV 4.14.0, numpy 2.4.6 (`vision/.venv`); Commit `d66ea35`, Arbeitskopie sauber |
| Kameras | drei OV9732 (`0BDA:5844`), fest montiert und beschriftet L (1), M (2), R (3); direkt am Dell, **ohne Hub und ohne aktive Verlängerung** |
| Licht | nur wechselndes Tageslicht, LED-Lichtring noch nicht montiert |
| Systemstart | 21.10.2026 12:51:27; kein Neustart bis Ende der Messungen |
| Vorbedingungen | kein Kamera-App- oder OBS-Prozess, Dienst `FrameServer` gestoppt, keine virtuelle Kamera |

## 3. Teil A – USB-Zuordnung
### 3.1 Methoden (alle lesend)
1. **DirectShow-Geräteliste** über `ICreateDevEnum` (ctypes, Standardbibliothek): `FriendlyName`, `DevicePath`. Zweimal gelesen, identisch; genau drei „USB Camera“.
2. **PnP-Eigenschaften** (`Get-PnpDeviceProperty`): Parent, LocationPaths, LocationInfo, ContainerId, HardwareIds, Treiberschlüssel, Ankunftszeit, `_PLD`; Parent-Kette bis zum Controller.
3. **Hub-IOCTLs** wie Microsoft USBView am Root-Hub: Portstatus, Geschwindigkeit, offene Pipes, Treiberschlüssel je Port.
4. **Streaming-Gegenprobe** wie am Haupt-PC (`01-…` §5): je Index allein öffnen (1280×720/30/MJPG, ≈ 2,5 s), Hub alle 50 ms abfragen. Reihenfolgen 0, 1, 2 und 2, 1, 0.
5. **Szenenvergleich** jedes Index mit den Referenzbildern der Abdeckungsidentifikation (14:44, Graustufen 160×90, normierte Kreuzkorrelation NCC).

### 3.2 Ergebnis
| Physische Kamera | DSHOW-Index | Kamera-Instanz (`MI_00`) | Verbundgerät | LocationPath (Verbundgerät) | Hub-Port | Nachweisstatus |
|---|---|---|---|---|---|---|
| L (1) | 0 | `USB\VID_0BDA&PID_5844&MI_00\6&3906C1B3&0&0000` | `USB\VID_0BDA&PID_5844\YHTEK` (seriennummerbasiert) | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(13)` (`ACPI(HS13)`) | 13 | gestützt ¹ |
| M (2) | 1 | `…&MI_00\6&431EE3A&0&0000` | `…\5&2366DB4D&0&6` (ortsbasiert) | `…#USBROOT(0)#USB(6)` (`ACPI(HS06)`) | 6 | gestützt ¹ |
| R (3) | 2 | `…&MI_00\6&16EB9EDF&0&0000` | `…\5&2366DB4D&0&5` (ortsbasiert) | `…#USBROOT(0)#USB(5)` (`ACPI(HS05)`) | 5 | gestützt ¹ |

¹ Nachweisstufen:
- **Direkt gemessen:** DSHOW-Index ↔ DevicePath ↔ Instanz ↔ Verbundgerät ↔ LocationPath ↔ Hub-Port.
  - Die Treiberschlüssel der Hub-Ports 13/6/5 (`…\0005`, `…\0006`, `…\0007`) stimmen mit denen der Verbundgeräte überein.
  - In beiden Reihenfolgen streamte beim Öffnen von Index 0/1/2 jeweils **nur** Port 13/6/5 (2 Pipes, isochron 768 B/Mikroframe), danach wieder alle Ports im Ruhezustand (1 Pipe).
- **Gestützt durch mehrere unabhängige Beobachtungen:** physische Kamera ↔ Index.
  - Direkt belegt durch die Abdeckung um 14:44–14:48.
  - Verbunden mit der Gegenprobe (15:11–15:15) über: kein Neustart; Instanzen, ContainerIds, LocationPaths und Ankunftszeiten (14:14–14:18) unverändert gegenüber dem Snapshot von 14:43; Szene je Index NCC 0,980–0,992 zur eigenen und 0,49–0,63 zu fremden Referenzen.
  - Eine Abdeckung *während* der Gegenprobe war ohne Anwesenheit nicht möglich.
- **Nicht ermittelt:** welche physische Buchse am Dell HS05, HS06 und HS13 ist.

> DirectShow-Indizes sind keine dauerhaften physischen Kameraidentitäten und können sich nach Neustarts oder Änderungen der USB-Verbindungen verändern. Am Haupt-PC änderten sich bei einem Neustart auch Instanz-IDs (insbesondere `YHTEK`) und ContainerIds (`04-…` §6). Eine dauerhafte, neustartfeste Zuordnung über den LocationPath ist am Dell **noch nicht nachgewiesen**.

### 3.3 Topologie
- **Ein Controller:** Intel USB 3.1 xHCI `PCI\VEN_8086&DEV_06ED&SUBSYS_0B8A1028` (`PCI(1400)`), ein Root-Hub mit 26 Ports. Alle drei Kameras hängen daran.
- **Logische Ports:** HS05, HS06, HS13, je High-Speed (USB 2.0, `bcdUSB 0200`). Logische Portnummer ≠ physische Buchse.
- **Kein Hub** in der Topologie: Die Verbundgeräte sind direkte Kinder des Root-Hubs.
- **Weitere Geräte am selben Root-Hub:** Port 7 und 8 Low-Speed-Eingabegeräte, Port 12 ein High-Speed-Gerät der Netzwerkklasse (`2357:012d`, vermutlich WLAN-Adapter). Ein Einfluss auf die Kameras ist nicht untersucht.
- **Firmware-Ortsangabe `_PLD`:** Gruppenposition 7 (HS05), 8 (HS06), 9 (HS13), Panel-Feld 0, keine Offsets. Ungeprüfte BIOS-Angabe, keine Aussage über eine bestimmte Buchse.
- **Nach den Messungen** (Snapshot 15:38): unverändert, siehe §6.4.

## 4. Teil B–F – Messverfahren
**Werkzeug:** `.local/m1b/scripts/m1b_stability.py` (neu, nur Diagnose) mit Ablaufskript `run_stability_suite.py`. Je Messung ein eigener Prozess mit hartem Zeitlimit. Vor jeder Messung lesende Vorprüfung: DSHOW-Liste wie erwartet, alle Kamera-Ports im Ruhezustand, keine Kamera-App.

**Kamerabetrieb:**
- DSHOW, angefordert 1280×720, 30 fps, MJPG in der Reihenfolge des M1a-Recorders (Breite, Höhe, FPS, FourCC zuletzt; `live.py`, `FOURCC_LAST_BACKENDS`).
- Kameras nacheinander geöffnet, dann gemeinsam offen. Je Kamera ein **Lesethread** (nur `read()` und `perf_counter_ns`) und ein **Analysethread**, Warteschlange 60 Bilder; Analyseverluste werden gezählt (es gab keine).
- Nach dem Öffnen 3 s Einschwingen; dann Messfenster 60 s bzw. 300 s.
- **Keine PNG-Daueraufzeichnung.** Während die Kameras offen sind, wird nichts geschrieben. Diagnosebilder höchstens 30 insgesamt und 100 MB, erst nach der Freigabe gespeichert. Tatsächlich: 14 Bilder, 8,5 MB.

**Bildfehler-Heuristik** (wie `stripe_diag.py`, `07-…` §4.1, zur Vergleichbarkeit; Schwellen nicht validiert):
- Bild auf 320×180 verkleinert, YCrCb. Referenz: pixelweiser Median von 9 früheren unauffälligen Bildern (jedes 3.), alle 15 Bilder neu berechnet; statische Szene vorausgesetzt.
- 45 waagerechte Streifen: mittlere Farbabweichung (`maxC`, Cr/Cb) und Helligkeitsabweichung (`maxY`) je Streifen; vorzeichenbehaftete Farbrichtung im schlimmsten Streifen; Startzeile, ab der alle Streifen bis unten abweichen.
- **Verdacht bei `maxC` > 8.** Kategorien: `magenta_onset` (Cr und Cb positiv, durchgehend bis unten), `magenta_other` (Cr und Cb positiv, ohne durchgehende Startzeile), `global_shift` (flächig), `color_other`.
- Zusätzlich gezählt: fast schwarze Bilder (Y-Mittel < 16), bitgleiche und fast gleiche Folgebilder, lokale Helligkeitssprünge.
- **Automatische Verdachtsfälle sind keine bestätigten Beschädigungen.** Bestätigt wird nur durch visuelle Prüfung der gespeicherten Bilder.

**CPU und RAM** (1 Hz, Standardbibliothek über ctypes):
- **Prozess-CPU:** `GetProcessTimes` (Kernel + User aller Threads des Diagnoseprozesses) je Wandzeit. Angegeben in % **eines** logischen Prozessors und in % der **Gesamtkapazität** (÷ 8).
- **System-CPU:** `GetSystemTimes`, 1 − Leerlauf/Gesamt, alle Prozesse.
- **RAM:** Prozess Working Set und Private Bytes (`GetProcessMemoryInfo`), System belegt (`GlobalMemoryStatusEx`).
- Die Prozess-CPU enthält MJPG-Dekodierung (in `read()`), Lesethreads **und die Diagnoseanalyse**. Die Analyse kostete gemessen 4,3–6,4 ms Wandzeit je Bild.
- Leerlaufbezug ohne Kamera, je 20 s: vorher 15,8 % System-CPU (Mittel), nachher 3,1 %. Der vorherige Wert ist durch andere Aktivität auf dem Rechner beeinflusst und als Bezug unsicher.

**Zeitstempel:** Unter DSHOW sind die Bildabstände in ≈ 16-ms-Stufen quantisiert (R-40). Abstände von 48–72 ms können daher auch ohne fehlendes Bild entstehen. Aus Lücken wird **keine** Zahl verlorener Kamerabilder abgeleitet.

## 5. Ergebnisse
### 5.1 Übersicht
Angefordert und vom Backend gemeldet bei allen Messungen und Kameras: 1280×720, 30,00003 fps, MJPG; alle `set()` `True`, erstes Bild 720×1280×3; Öffnen 0,35–0,53 s. **Lesefehler: 0. Analyseverluste: 0. Alle Kameras sauber freigegeben (`release()` 0,26–0,32 s), danach alle Ports wieder im Ruhezustand.** Kein Abbruch, kein Monitor-Stillstand (kein Hinweis auf Energiesparmodus).

| Messung | Kamera | Zeit (Ortszeit) | Dauer | Frames | FPS gelesen | Lesefehler | Abstände > 50 / > 100 / > 500 ms | max. Abstand | Bildfehler-Verdacht (automatisch) | Helligkeit Y (Median) |
|---|---|---|---|---|---|---|---|---|---|---|
| Einzel L | L (Index 0) | 15:17:19 | 60 s | 1783 | **29,72** | 0 | 1 / 0 / 0 | 50 ms | 0 | 156 |
| Einzel M | M (Index 1) | 15:18:32 | 60 s | 1181 | **19,68** | 0 | 367 / 94 / 0 | 409 ms | **385 (32,6 %)** | 159 |
| Einzel R | R (Index 2) | 15:19:45 | 60 s | 1782 | **29,70** | 0 | 182 / 0 / 0 | 74 ms | 0 | 155 |
| Parallel 1 | L | 15:21:04 | 300 s | 8913 | **29,71** | 0 | 165 / 0 / 0 | 71 ms | 0 | 155 |
| Parallel 1 | M | 15:21:04 | 300 s | 5898 | **19,66** | 0 | 1200 / 338 / **34** | **1001 ms** | **661 (11,2 %)** | 161 |
| Parallel 1 | R | 15:21:04 | 300 s | 8912 | **29,71** | 0 | 120 / 0 / 0 | 72 ms | 0 | 155 |
| Parallel 2 | L | 15:26:23 | 300 s | 8912 | **29,71** | 0 | 68 / 0 / 0 | 63 ms | 0 | 161 |
| Parallel 2 | M | 15:26:23 | 300 s | 8913 | **29,71** | 0 | 76 / 0 / 0 | 63 ms | **0** | 163 |
| Parallel 2 | R | 15:26:23 | 300 s | 8913 | **29,71** | 0 | 56 / 0 / 0 | 67 ms | 0 | 161 |

- **Angefordert / gemeldet / gemessen:** 30 / 30,00003 / 29,70–29,72 fps (L, R, M in Parallel 2) bzw. 19,7 fps (M in Einzel M und Parallel 1).
- 29,71 fps entsprechen dem am Haupt-PC gemessenen Wert bei heller Szene (`07-…` §4, §8). Die Abweichung von 30 fps ist bei allen Kameras gleich.
- **Bildabstände bei L, R und M (Parallel 2):** Median 32,0 ms, 99 % ≤ 48,6–67 ms, nie > 100 ms. Die Abstände über 50 ms (56–182 je Lauf) gehen mit gleichbleibend 29,71 fps einher. Das spricht für Schwankungen bei der Übergabe (Quantisierung) und nicht für fehlende Bilder [Schluss].
- **Bitgleiche Folgebilder:** 0, außer 3 bei M in Parallel 1 (siehe §5.3). Fast schwarze Bilder: 0, außer 10 bei M in Parallel 1.

### 5.2 CPU und RAM
| Messung | Prozess-CPU, % eines log. Prozessors (Mittel / max.) | Prozess-CPU, % gesamt (Mittel / max.) | System-CPU % (Mittel / max.) | Prozess Private MB (Beginn → Ende, max.) | Working Set MB (max.) | System belegt MB (max.) |
|---|---|---|---|---|---|---|
| Einzel L | 35 / 42 | 4,4 / 5,3 | 20,7 / 37,2 | 308 → 309, 321 | 112 | 6936 |
| Einzel M | 32 / 61 | 4,0 / 7,6 | 12,9 / 19,9 | 317 → 317, 332 | 123 | 7070 |
| Einzel R | 54 / 73 | 6,7 / 9,2 | 9,4 / 15,7 | 306 → 312, 324 | 115 | 6857 |
| Parallel 1 | 99 / 141 | 12,4 / 17,6 | 14,6 / 25,2 | 426 → 446, 459 | 238 | 7022 |
| Parallel 2 | 105 / 144 | 13,1 / 18,0 | 15,1 / 28,2 | 431 → 460, 472 | 251 | 6771 |

- **Drei parallele 720p-MJPG-Streams einschließlich Dekodierung und Diagnoseanalyse:** im Mittel ≈ 1 logischer Prozessor, d. h. ≈ 13 % der Gesamtkapazität, Spitzen 18 %. Die System-CPU lag im Mittel bei 15 %, mit Spitzen bis 28 %.
- Grobe Aufteilung, nur als Schätzung: Die Analyse benötigt ≈ 4,5 ms Wandzeit je Bild, bei ≈ 89 Bildern/s also ≈ 0,4 Prozessoren. Für Erfassung und Dekodierung bleiben damit ≈ 0,6–0,7 Prozessoren [Schätzung aus Wandzeiten, nicht gemessen getrennt].
- **RAM:**
  - Private Bytes stiegen während der 300-s-Läufe um 20–30 MB (≈ 4,7–4,9 MB/min).
  - Der Diagnoseprozess sammelt je Bild Messwerte im Speicher (≈ 27 000 Zeilen je Lauf) und hält Kandidaten für Diagnosebilder (je 2,7 MB). Das erklärt einen Teil der Zunahme [Schluss].
  - Ein Speicherzuwachs im Kamerapfad ist damit **weder belegt noch ausgeschlossen**; dafür wäre ein längerer Lauf ohne Datensammlung nötig (nicht freigegeben).
  - System belegt 6,5–7,1 GB von 16 GB, ohne Trend.
- **Bewertung:** Die drei Kamerastreams belasten den Dell in dieser Form **nicht erheblich**. Aussagen über die spätere vollständige Darterkennung sind daraus nicht ableitbar.

### 5.3 Kamera M: Bildbeschädigungen und Bildrate
**Rohdaten:**
- **Einzel M (15:18:32–15:19:32):** 385 Verdachtsfälle von 1181 Bildern; 311 davon mit durchgehender Startzeile. In jedem 5-s-Intervall 14–44 Verdachtsfälle, 15–25 fps.
- **Parallel 1 (15:21–15:26):** 661 Verdachtsfälle von 5898 Bildern.
  - In den ersten ≈ 85 s nur 3–16 fps mit Abständen bis 1,0 s.
  - Danach meist 17–29 fps mit weiterhin 1–23 Verdachtsfällen je 5 s, bis zum Ende des Laufs.
- **Parallel 2 (15:26–15:31):** **0** Verdachtsfälle, durchgehend 30 fps je 5-s-Intervall, max. Abstand 63 ms.
- **Farbrichtung der Verdachtsfälle:** Cr bis +74, Cb +10 bis +64, also magenta/violett. Die Startzeilen verteilen sich über das ganze Bild (Zeile 0–704).
- **Auf die Verdachtsbilder folgte meist eine Lücke:** in Einzel M 241 von 385, in Parallel 1 659 von 661 (Median 64 bzw. 80 ms).
- **Parallel 1, 10 schwarze Bilder** (Y = 0,0): Jedes folgte auf einen Abstand von genau ≈ 1000 ms. 3 davon sind bitgleiche Folgebilder (schwarz auf schwarz).
  - Das spricht dafür, dass `read()` nach ≈ 1 s ohne neues Kamerabild ein leeres Bild liefert. Es wäre dann kein von der Kamera gesendetes Bild [Schluss, nicht geprüft].
  - Gezählt wurden diese Bilder trotzdem als erfolgreich gelesen. Die 19,66 fps enthalten sie.
- **L und R** lieferten in derselben Zeit durchgehend 29,71 fps, ohne Verdachtsfall und ohne Abstand > 72 ms.

**Visuelle Prüfung** (5 gespeicherte Verdachtsbilder, jeweils die mit der höchsten Farbabweichung):
- Alle 5 sind **eindeutig beschädigt**: magenta mit feinem Gittermuster, die Bildstruktur bleibt erkennbar.
- 4 Bilder sind ab Zeile 0–32 bis unten verfärbt. 1 Bild (Einzel M, Bild 914) zeigt zwei magentafarbene Bänder mit einem unbeschädigten Streifen dazwischen.
- Das Erscheinungsbild entspricht den Beschädigungen am Haupt-PC (`05-…` §4, `07-…` §4.2).
- **Bestätigt sind nur diese 5 Bilder.** Die übrigen 1041 Verdachtsfälle sind automatisch erkannt und nicht einzeln geprüft. Wegen ihrer gleichen Farbsignatur sind sie mit hoher Wahrscheinlichkeit gleichartig [Schluss].
- Stichprobenbilder (je Kamera und Lauf ein automatisch unauffälliges Bild): 5 von 9 visuell geprüft, alle unauffällig.

**Bildausschnitt von M verschiebt sich (Beobachtung):**
- Phasenkorrelation der gespeicherten Bilder gegen die Referenz von 14:44:
  - M: 14:48 +0,7 px, 15:19 +5,3 px, ≈ 15:23 +8,6 px, ≈ 15:28 +13,0 px waagerecht, dazu −2 bis −5 px senkrecht.
  - L: konstant ≈ 2 px; R: ≤ 0,6 px.
  - Die Szenenkorrelation von M zur eigenen Referenz sank entsprechend (0,98 → 0,92).
- Kamera M (oder ihre Halterung bzw. ihr Kabel) hat sich also während der Messungen **langsam bewegt**, obwohl niemand anwesend war.
- Ein Zusammenhang mit den Beschädigungen ist **nicht belegt**: Die Bewegung setzte sich in Parallel 2 fort, während M fehlerfrei war.

**Hinweis aus der Identifikation (14:48):** Schon im R-Durchgang lieferte M (nicht abgedeckt) unregelmäßig 8–24 fps. Das passt zeitlich zu derselben Episode. Bildfehler wurden damals nicht ausgewertet.

### 5.4 Licht
- Helligkeit (Y-Mittel je Bild) bei L und R 150–163, ohne dunkle Phasen. Kein Lauf zeigte das von schwachem Licht bekannte ≈ 15-fps-Verhalten.
- In Parallel 2 war es etwas heller als in Parallel 1 (L/R-Median 161 statt 155).
- Bei M ist die Helligkeit wegen der Beschädigungen (magenta verändert Y) nicht sauber vom Licht zu trennen. Ein Zusammenhang zwischen Licht und Fehlerepisode ist mit diesen Daten **nicht bewertbar**.

## 6. Bewertung
### 6.1 Antworten auf die Fragen des Auftrags
| Nr. | Frage | Antwort (Stand dieser Messungen) |
|---|---|---|
| 1 | Alle drei gleichzeitig mit 1280×720 MJPG öffnen? | **Ja**, in beiden Parallelläufen, jeweils gemeldet und mit tatsächlicher Bildgröße 720×1280 |
| 2 | Tatsächliche Bildraten? | L und R: 29,70–29,72 fps einzeln und parallel. M: 19,7 fps einzeln und in Parallel 1, 29,71 fps in Parallel 2 |
| 3 | Gegenseitige Beeinflussung? | **Kein Hinweis.** M zeigte dieselben Störungen einzeln (andere Kameras geschlossen) und parallel. L und R blieben während der M-Episode unbeeinflusst. Gemeinsame FPS-Einbrüche: keine |
| 4 | Magentafarbene Beschädigungen? | **Ja, an M**, 5 Bilder visuell bestätigt, 1046 automatische Verdachtsfälle in zwei Läufen. An L und R: keine Verdachtsfälle in 3 × 60 s + 2 × 300 s (das belegt keine Fehlerfreiheit) |
| 5 | Wiederholbare Auffälligkeiten bei M? | **Ja, episodisch:** in zwei aufeinanderfolgenden Läufen (Einzel M 15:18, Parallel 1 15:21–15:26) betroffen, Hinweis schon um 14:48; Parallel 2 (15:26–15:31) unauffällig. Zusätzlich langsame Verschiebung des Bildausschnitts |
| 6 | CPU/RAM? | §5.2: ≈ 1 logischer Prozessor (13 % gesamt) für drei Streams inkl. Diagnose; Prozess ≈ 0,45 GB privat |
| 7 | Einschränkungen durch Tageslicht? | Während der Messung hell genug, kein 15-fps-Verhalten. Ergebnisse gelten nur für dieses Licht; bei Dämmerung ist mit niedrigeren Bildraten zu rechnen (bekannt vom Haupt-PC, R-38). Licht-Einfluss auf die M-Episode nicht bewertbar |
| 8 | Auf LocationPaths abbildbar? | **Momentan ja** (Index → LocationPath direkt gemessen, Kamera → Index gestützt). **Dauerhaft noch nicht belegt**: Neustart- und Umsteckverhalten am Dell ungeprüft, physische Buchsen unbekannt |
| 9 | Später nötig mit LED-Ring, Hub, Verlängerung? | §7 |

### 6.2 Getrennte Ebenen
- **Beobachtete Rohdaten:**
  - Bildzeitstempel, Lesefehler, Bildmerkmale je Bild, CPU und RAM je Sekunde, Hub-Zustand.
  - 5 beschädigte Bilder an M (visuell).
  - Die Verschiebung des Bildausschnitts von M.
- **Berechnete Messwerte:** FPS, Abstandsverteilungen und Verdachtsfälle nach der Heuristik in §4.
- **Technische Interpretation:**
  - Die Beschädigungen gehen bei M mit fehlenden Bildern einher. Das gleiche Muster zeigte sich am Haupt-PC.
  - Die Störung trat unabhängig vom Parallelbetrieb auf.
  - Die Rechnerlast ist gering.
- **Nicht bestätigte Hypothesen** (keine davon ist nachgewiesen):
  - Kamera M selbst (Modul, Firmware) ist die Ursache.
  - Kabel oder Steckkontakt von M ist die Ursache. Dazu passt die beobachtete Bewegung der Kamera bzw. des Kabels, belegt ist es aber nicht.
  - Port HS06 ist die Ursache.
  - Temperatur oder Laufzeit sind die Ursache.
  - Das Licht ist die Ursache.
- **Kein Defektschluss.** Kamera und Port bzw. Kabel sind ohne Tausch nicht zu trennen.

### 6.3 Bezug zum Haupt-PC
- Am Haupt-PC zeigte die **physisch mittlere** Kamera Streifen in der Windows-Kamera-App (Befund A, `07-…` §9). Am Dell zeigt jetzt die als **M** beschriftete Kamera magentafarbene Beschädigungen in OpenCV.
- Das ist ein anderer Rechner mit anderem Controller und anderem Port. Das **stützt** die Hypothese, dass der Fehler an der Kamera M bzw. ihrem Kabel hängt und nicht am Anschluss.
- **Nicht belegt:**
  - dass „mittlere Kamera“ am Haupt-PC und „M“ am Dell dasselbe Modul mit demselben Kabel sind (Nutzerangabe, nicht geprüft);
  - dass die App-Streifen und die OpenCV-Beschädigungen dieselbe Ursache haben.
- Der Widerspruch zu Befund B am Haupt-PC (OpenCV-Beschädigungen an P9, plausibel LINKS) bleibt offen.

### 6.4 Gerätezustand nach den Messungen
PnP-Snapshot um 15:38 (`pnp_snapshot_ext_B.json`):
- 6 Geräte `OK` (3 Verbundgeräte, 3 Kameras), keine Altinstanzen, kein Neustart.
- Gegenüber 14:43 und 15:07 **keine Unterschiede** in Instanzen, Parent, LocationPaths, LocationInfo, ContainerIds und Ankunftszeiten.
- Die Kameras wurden also während der Messungen nicht neu erkannt, auch nicht während der Störungen an M.
- Alle eigenen Diagnoseprozesse sind beendet.

## 7. Offene Fragen und nächste Schritte (je Freigabe)
1. **Kamera M ↔ Port/Kabel trennen:** Tauschtest M ↔ R an den Buchsen (nur Stecker tauschen) mit je 60–300 s In-Memory-Diagnose. Vorher die Halterung und Kabelführung von M prüfen (Bewegung des Bildausschnitts).
2. **Physische Buchsen** HS05, HS06 und HS13 bestimmen (`.local/m1b/results/dell_usb_mapping.md` §6, mit `port_watch.py`).
3. **Neustart-Test am Dell:** LocationPaths, Instanzen, ContainerIds und DSHOW-Reihenfolge vorher/nachher; Abdeckungsprobe zur Bestätigung.
4. **Häufigkeit der M-Episoden:** wiederholte Läufe zu verschiedenen Zeiten und nach Kaltstart (Wärme/Laufzeit als Hypothese).
5. **Länger laufender Paralleltest** (z. B. 30–60 min) mit reduzierter Datensammlung, um Speicher- und Stabilitätstrends zu prüfen.
6. **Mit LED-Lichtring:** Bildrate und Belichtung bei endgültiger Beleuchtung; Einfluss von Flimmern (Power Line Frequency) prüfen, ohne vorher Einstellungen zu ändern.
7. **Mit Hub und aktiver Verlängerung:** neue Topologie und LocationPaths; Bandbreite und Stromversorgung bei drei Streams; Wiederholung dieser Messungen.
8. Einfluss weiterer Geräte am selben Controller (WLAN an Port 12) – nur bei Bedarf.

## 8. Rohdaten und Werkzeuge (lokal, nicht in Git)
- **Werkzeuge** unter `.local/m1b/scripts/`:
  - `m1b_win.py`: DSHOW-Enumerator, Hub-IOCTL, CPU/RAM.
  - `dell_usb_probe.py`: Streaming-Gegenprobe.
  - `pnp_snapshot_ext.ps1`: PnP-Snapshot.
  - `build_mapping_json.py`: Zusammenführung der USB-Daten.
  - `m1b_stability.py`, `run_stability_suite.py`: Stabilitätsmessungen.
  - `port_watch.py`: für die spätere manuelle Buchsenprüfung.
  - Bestehend: `m1b_cover_identify.py`, `pnp_snapshot.ps1`.
- **Ergebnisse** unter `.local/m1b/results/`:
  - USB: `dell_usb_mapping.md`, `dell_usb_mapping.json`, `dell_usb_probe.json`, `pnp_snapshot_ext_A.json`, `pnp_snapshot_ext_B.json`.
  - Stabilität: `dell_single_camera_tests.json`, `dell_stab_<lauf>.json`, `dell_stab_<lauf>_monitor.csv`, `dell_stab_<lauf>_frames_<L|M|R>.csv`, `dell_stab_suite.json`, `dell_stab_suite_console.log`.
  - Zusammenfassung: `dell_test_summary.md`.
- **Diagnosebilder:** `.local/m1b/snapshots/stab_*.png` (14 Bilder, 8,5 MB).
- Selbsttest vor den Messungen: 10 s parallel. Ergebnisse verworfen, nur zur Funktionsprüfung.

## 9. Fortsetzung 21.10.2026: Vergleichstest, Kabelrotation, erweiterte Stabilitätsmessungen
Ausführlicher Bericht: `.local/m1b/results/dell_kabelrotation_abschlussbewertung.md` (lokal, nicht in Git); dazu `analyse_bildfehler_m_vor_kabeltausch.md`, `bericht_vergleichstest_MR_vor_kabeltausch.md`, `bericht_vor_kabelrotation_deckenlicht_60s.md`. Kennzeichnung: **[M]** Messwert, **[B]** Beobachtung, **[S]** Schluss, **[H]** Hypothese.

### 9.1 Nachauswertung der Daten bis 15:31
- **[M]** Auf 658 von 661 Verdachtsbildern in Parallel 1 folgte eine Lücke; außerhalb der Fehlerphasen gab es höchstens eine Lücke > 100 ms je Lauf (0 bzw. 1).
- **[M]** Die 10 schwarzen Bilder (Parallel 1, M): gültige Arrays, alle Pixel 0, jeweils nach 999–1001 ms Wartezeit, meist zwischen Magenta-Bildern. **[H]** Ersatzbild der Aufnahmekette nach ≈ 1 s ohne Kamerabild; der OpenCV-/DirectShow-Quelltext wurde nicht geprüft.
- **[M]** Die Heuristik trennt dieses Fehlerbild deutlich (Verdachtsfälle `maxC` im Median ≈ 70, unauffällige Bilder ≤ 6,9 bei Schwelle 8).

### 9.2 Vor der Rotation: Vergleichstest M + R und Referenztest bei Deckenlicht
| Lauf | Kamera (Kabel, Port) | Dauer | fps | Verdachtsfälle | Lücken > 100 ms (max.) |
|---|---|---|---|---|---|
| Funktionstest 16:38:48 | R (Kabel R, HS05) | 8 s | 28,5 | 5 | 1 |
| Vergleich 16:40:14 (L geschlossen) | M (Kabel M, HS06) | 900 s | 29,53 | 180 | 0 (98 ms) |
| Vergleich 16:40:14 | R (Kabel R, HS05) | 900 s | 28,28 | 879 | 102 (512 ms) |
| Referenz 17:30:24, Deckenlicht | L / M / R | 60 s | 29,72 / 29,72 / 29,70 | 0 / 0 / 0 | 0 / 0 / 0 |

- **[B]** Visuell bestätigt: R 2 Bilder (16:38) und 2 Bilder (16:40–16:55), M 2 Bilder (16:40–16:55). **R ist damit ebenfalls betroffen.**
- **[M]** Die Störepisoden von M und R im 900-s-Lauf waren zeitlich nicht gekoppelt (52 gemeinsame Sekunden bei 59,5 zufällig erwarteten). Keine USB- oder Kameraereignisse in Windows.
- **[S]** Der fehlerfreie 60-s-Lauf widerlegt die bestätigten Beschädigungen nicht.

### 9.3 Kabelrotation und neue Identifikation
- **Rotation (Projektinhaber, 17:40–17:50):** L ← Kabel R, M ← Kabel L, R ← Kabel M. Herunterfahren mit Windows-Schnellstart: Die Kernelsitzung wurde fortgesetzt, `LastBootUpTime` blieb 12:51:27 **[M]**.
- **Gemessene Zuordnung** (PnP, USB-Pipe-Gegenprobe in beiden Reihenfolgen, Abdeckung 18:05–18:13):

| Modul | DSHOW-Index | Kamera-Instanz (`MI_00`) | LocationPath | Port | Kabel |
|---|---|---|---|---|---|
| L (1) | **2** | `…\6&16EB9EDF&0&0000` | `…#USBROOT(0)#USB(5)` | **HS05** | Kabel R |
| M (2) | 1 | `…\6&431EE3A&0&0000` | `…#USB(6)` | HS06 | Kabel L |
| R (3) | **0** | `…\6&3906C1B3&0&0000` (`YHTEK`) | `…#USB(13)` | **HS13** | Kabel M |

- **[M]** L und R hängen jetzt an vertauschten Ports. Die Buchsen sind unbeschriftet; der Projektinhaber hielt die Vertauschung für wahrscheinlich. Kabel R steckt weiterhin in HS05.
- **[M]** Instanzen, DevicePaths, LocationPaths und ContainerIds sind unverändert, sie gehören zum Port. **Der DSHOW-Index identifiziert also den Port, nicht das Modul.** Nur die Abdeckung hat die Modulzuordnung belegt.
- **[M]** Abdeckung: L → Index 2 (2 % Helligkeit), M → 1 (1 %), R → 0 (49 %, zweiter Versuch). Der erste R-Versuch war formal unklar, weil sich L verschoben hatte; es wurde keine erzwungene Zuordnung vorgenommen.
- **[B]** Kamera L hat sich bewegt: zunächst durch eine Berührung bei der Abdeckung, danach gleichmäßig ≈ 1 px/min weiter (Test 1 +4 → +22 px, Test 2 +27 → +38 px). Die Halterung gibt vermutlich nach **[S]**.

### 9.4 Messungen nach der Rotation (Deckenlicht an)
Methodik wie §4, `m1b_stability.py` v3 mit **unveränderten Erkennungskriterien**; zusätzlich Kontextbilder um den Episodenbeginn, gestreute Verdachtsbilder und Bildpaare um Lücken.

| Lauf | Dauer | L (Kabel R, HS05) | M (Kabel L, HS06) | R (Kabel M, HS13) |
|---|---|---|---|---|
| Funktionstest 18:17:46 | 15 s | 29,73 fps, 0 | **13,6 fps, 9 Verdachtsfälle**, Lücken bis 714 ms | 29,73 fps, 0 |
| **Test 1** 18:19:08 | 1200 s | 29,71 fps, 0, 0 Lücken > 100 ms | 29,71 fps, 0, 0 | 29,71 fps, 0, 0 |
| **Test 2** 18:40:55 | 1200 s | 29,71 fps, 0, 0 | 29,71 fps, 0, 0 | 29,71 fps, 0, 0 |
| **Test 3** 19:03–19:16: 18 Öffnungen à 25 s | 450 s | **0 / 18** Starts gestört | **5 / 18** gestört: 2,7–18 fps, 72 Verdachtsfälle, 285 Lücken > 100 ms, 16 schwarze Bilder | **5 / 18** mit 1–2 Verdachtsfällen, 26,5–28,8 fps; 3 weitere mit je 1 Lücke |

- **[M]** Lesefehler 0 und Analyseverluste 0 in allen Läufen. Prozess-CPU 12,7–14,2 % gesamt, System-CPU im Mittel 15,5–16 %, Prozess privat ≤ 530 MB.
- **[B]** Visuell bestätigt nach der Rotation: **M 15 Bilder, R 7 Bilder**, jeweils waagerechte Magenta-Bänder mit Gittermuster. Die geprüften Kontext- und Lückenbilder ohne Verdacht waren unauffällig. Die übrigen 59 Verdachtsfälle von M sind automatisch erkannt und nicht einzeln geprüft.
- **[M]** Test 3 begründet sich aus den Daten (vorab dokumentiert): In allen 6 gestörten Streams vor Test 3 begann die Störung 0–6 s nach Messbeginn und hielt bis zum Ende an. Keiner der 18 fehlerfreien Streams (bis 1200 s) wurde später gestört.
- **[H]** Ob ein Stream gestört läuft, entscheidet sich beim Anlaufen des Streams. Bei M in Test 3 bestätigt; bei R, mit Ereignissen nach 0,8–17 s, nicht entscheidbar.

### 9.5 Windows-Ereignisse
- **LiveKernelEvent 1a8:** Alle 40 WER-Einträge (19.–21.10., auch die um 16:53–17:16) tragen dieselbe Berichts-ID und verweisen auf den Live-Dump `WATCHDOG-20261019-1346.dmp`.
  - Dieser entstand am 19.10. um 13:46, 5 min nach der Windows-Installation, während der Installation des Intel-Grafiktreibers.
  - Es handelt sich um **wiederholte Meldeversuche eines Berichts**, nicht um neue Ereignisse **[M/S]**.
  - Die Bedeutung von 0x1A8 ist nicht anhand von Microsoft-Dokumentation geprüft. Dump und WER-Ordner sind ohne Administratorrechte nicht lesbar.
- Während der Messungen gab es nur RDP-Sitzungswechsel (virtuelle Geräte), Store-App-Updates und Lizenzierungsereignisse, **keine USB-, Kamera-, Treiber- oder Hardwareereignisse**, auch nicht während der gestörten Starts.
- Das Fehlen von Ereignissen beweist nicht, dass keine USB- oder Hardwareprobleme vorlagen.

### 9.6 Bewertung (vorläufig, kein Defektnachweis)
| | vorher: Starts gestört | nachher: Starts gestört |
|---|---|---|
| Modul L | 0 / 4 (Kabel L, HS13) | 0 / 21 (Kabel R, HS05) |
| Modul M | 3 / 5 (Kabel M, HS06) | 6 / 21 (Kabel L, HS06) |
| Modul R | 2 / 6 (Kabel R, HS05) | 5 / 21 (Kabel M, HS13) |

- **[S] Gestützt:** Die Störungen folgen den **Modulen M und R**, nicht den Kabeln (Kabel R an L fehlerfrei, Kabel L an M gestört) und nicht den Ports (HS05 jetzt fehlerfrei, HS13 jetzt gestört). HS06 ist nicht von Modul M getrennt.
- **[S] Unwahrscheinlicher geworden:** Kabel, USB-Ports, gemeinsame Controller-Überlastung (Störungen auch im Einzelbetrieb, geringe Last) und Licht (Störungen auch bei Deckenlicht).
- **Offen:**
  - Ursache im Modul: Exemplar, Firmware oder Initialisierung beim Streamstart.
  - Einfluss der Öffnungsreihenfolge: L wurde in Mehrkameraläufen immer zuerst geöffnet.
  - Dauerbetrieb über Stunden.
- **Grenzen:**
  - Alle Stecker wurden neu gesteckt.
  - Die Kernelsitzung wurde nicht neu gestartet (Schnellstart).
  - Die Zahlen sind klein, die Zeitpunkte und das Licht verschieden.
- **Empfehlung** (Sicherheit mittel, Details im lokalen Bericht §9–§10):
  - Module **M und R ersetzen** bzw. reklamieren und den Ersatz mit dem Öffnungszyklen-Test prüfen.
  - Bis dahin nur mit Startprüfung und automatischem Neuöffnen weiterentwickeln.
  - Die Halterung von L fixieren.
  - Weitere Diagnose ohne neue Hardware bringt voraussichtlich wenig zusätzliche Erkenntnis.
- Für die spätere Anwendung **[S]:** Ein erfolgreicher `read()` belegt kein gültiges Kamerabild (Nullbilder). Je Kamera ist eine Plausibilitätsprüfung nötig (Bildrate, Lücken, Farbsignatur).
- **M1b bleibt offen.**

### 9.7 Werkzeuge und Daten (lokal, nicht in Git)
- **Skripte:** `m1b_stability.py` v3 (v2 archiviert), `m1b_cover_identify.py` (`--subdir`, `--pre-covered`), `run_mr_vergleich.py`, `run_dreier_referenz.py`, `run_nach_rotation.py`, `run_zusatz_oeffnungszyklen.py`, `analyse_frames.py`, `vergleich_kabelrotation.py`, `win_events.ps1`.
- **Ergebnisse:** `.local/m1b/results/` (u. a. `vergleich_kabelrotation.json`, `nach_kabelrotation/`, `nach_kabelrotation_R2/`).
- **Bilder:** `.local/m1b/snapshots/`, nach der Rotation 115 Diagnosebilder (38,7 MB) und 18 Identifikationsbilder (8,5 MB).
- Rohdaten vor der Rotation unverändert.

### 9.8 Öffnungsreihenfolge, Startverzögerung und Einschwingzeit (20:13–20:24)
Lokaler Bericht: `.local/m1b/results/dell_test_oeffnungsreihenfolge_und_verzoegerung.md`. Hardware, Kabel, Ports und Licht wie §9.4; Zuordnung per Vorprüfung (Instanzen, Ports, Abdeckungsnachweise) und Szenenvergleich in allen 36 Streams bestätigt. `m1b_stability.py` v4: Erkennungskriterien unverändert, ergänzt um Zeitstempel der Initialisierung, Staffelung, Aufzeichnung ab dem ersten Bild und USB-Abfrage alle 50 ms in der Öffnungsphase.

- **Plan:** 12 Zyklen, alle 6 Reihenfolgen je einmal ohne und mit 3 s Pause zwischen den Öffnungen (zwei lateinische Quadrate, abwechselnd). Jede Kamera 4× an jeder Position. Einschwingzeit 3 s vs. 20 s aus derselben Aufzeichnung (Fenster [3, 23) s und [20, 40) s nach Start der letzten Kamera). Dauer 11 min 37 s.
- **[M] Jede Kameraöffnung startet den USB-Stream viermal** (alle 36 Öffnungen): bei `VideoCapture` und nach `set` Höhe, FPS und FourCC; erst der vierte Start (768 B/Mikroframe) ist der MJPG-Stream. Initialisierung 2,3–3,0 s je Kamera.

| | Pos. 1 | Pos. 2 | Pos. 3 | ohne Pause | 3 s Pause |
|---|---|---|---|---|---|
| L | 0/4 | 0/4 | 0/4 | 0/6 | 0/6 |
| M | 1/4 | 1/4 | 0/4 | 2/6 | 0/6 |
| R | 2/4 | 1/4 | 0/4 | 2/6 | 1/6 |

- **[B]** Alle 5 gestörten Streams visuell bestätigt (Magenta-Bänder); M zusätzlich 24 schwarze Bilder und 2,8–7,4 fps; R 22–28 fps. Lesefehler 0, CPU ≈ 11–13 %, keine USB-/Kamera-Ereignisse.
- **[M] Position:** L auch als 2. und 3. Kamera fehlerfrei (seit der Rotation 0/33). M und R auch als **erste** Kamera gestört. Kein belastbarer Positionseffekt (R an Position 3 war in Test 3 5/18 gestört).
- **[M] Staffelung:** 4/18 vs. 1/18 gestörte Streams, statistisch nicht gesichert (Fisher p ≈ 0,3). R war in Zyklus 12 gestört, **bevor eine weitere Kamera geöffnet wurde**.
- **[M] Einschwingzeit:** Dieselben Streams waren in beiden Fenstern gestört; kein Stream erholte sich (Fall A: 0), kein ungestörter Stream bekam später Bildbeschädigungen (nur 2 R-Streams mit je 2 einzelnen Lücken). **Längere Einschwingzeit ohne Nutzen.**
- **[M]** Bei R zeigen Bildrate und Lücken die Störung nach 0,1–2 s, Magenta-Verdachtsfälle erst nach 19–28 s.
- **[S]** Die Störung bleibt modulgebunden; Reihenfolge, Position und Einschwingzeit erklären sie nicht. Durch die Daten gestützt ist für die Software nur: **nach dem Öffnen Bildrate, Lücken, Nullbilder und Farbsignatur prüfen und bei Störung neu öffnen.**
- **Abgleich ThrowVision (Quelltext, nicht ausgeführt, `.local/fremdcode/`):** öffnet mit Parametern im `open()`-Aufruf, Lesethreads erst nach allen Öffnungen, 0,5 s Pause. Diese Öffnungsart ist mit unseren Messungen **nicht abgedeckt**; ob sie weniger Stream-Starts und weniger Störungen ergibt, ist offen. Die Streifen traten früher auch in der Windows-Kamera-App auf (§07), also nicht nur mit unserer Methode.
- **M1b bleibt offen.**

### 9.9 Folgetest: ThrowVision-Öffnungsart (20:32–20:42)
Nachbau des ThrowVision-Öffnungsablaufs (Commit `02ec1c6`, `detector.py:257–326`, `server.py:2193–2220`) in `m1b_stability.py` v5; ThrowVision selbst nicht ausgeführt. Lokaler Bericht §13.

- **[M] ThrowVision unverändert:** Mit OpenCV 4.14 lehnt die Python-Bindung die `float`-Parameterliste ab (`Can't parse 'params'`). ThrowVision fällt auf `set()` mit FourCC zuerst zurück: bei 1280 × 720 **YUY2 mit 10 fps**, 4 Stream-Starts. R zeigte auch so ein Magenta-Band **[B]**.
- **[M] Beabsichtigter Weg mit `int`-Parametern:** MJPG direkt, **1 Stream-Start je Kamera**, erstes Bild nach 0,5–0,7 s statt 2,3–3,0 s.
- **Serie:** 12 Zyklen in dieser Öffnungsart (L → M → R, 3 s Einschwingen, 25 s, wie Test 3), 7 min 41 s; in allen 36 Öffnungen genau 1 Stream-Start.

| | bisherige Öffnung (Test 3 + §9.8) | ThrowVision-Art, 1 Start |
|---|---|---|
| L | 0/30 | 0/12 |
| M | 7/30 | 5/12 |
| R | 8/30 | 2/12 |

- **[B]** Alle 7 gestörten Streams visuell bestätigt. Lesefehler 0, CPU 10–14 %, keine USB-/Kamera-Ereignisse.
- **[S]** Kein Unterschied erkennbar (M + R 15/60 vs. 7/24, Fisher p ≈ 0,8). Die mehrfachen Stream-Starts der `set()`-Folge sind als Ursache nicht gestützt. Die Störungen treten mit beiden Öffnungsarten, in MJPG und YUY2 und früher in der Windows-Kamera-App auf; sie hängen an den Modulen M und R.
- **[M] Korrektur zu §9.4/§9.8:** M war in Zyklus 7 16 s fehlerfrei und danach bis zum Ende gestört; R hatte zwei vorübergehende Episoden nach fehlerfreiem Start (4–10 s, 8–10 s). **„Der Zustand steht beim Start fest“ gilt nicht allgemein.** Eine Startprüfung reicht nicht; nötig ist laufende Überwachung je Kamera mit kontrolliertem Neuöffnen.
- **Für die eigene Anwendung [S]:** Öffnen mit `int`-Parametern ist schneller und startet den Stream nur einmal, behebt die Bildfehler aber nicht.
- **Für M2:** ThrowVision läuft mit aktuellem OpenCV bei 1280 × 720 nur mit YUY2/10 fps; bei seiner Voreinstellung 1920 × 1080 ungeprüft. In M2 dokumentieren. *(Nachtrag 22.10.: mit dem Originalcode gemessen, §10.6.)*
- **M1b bleibt offen.**

## 10. Kameraset B am provisorischen Dartboard-Aufbau (22.10.2026)
Lokale Berichte: `.local/m1b/results/vergleich_kameraset_A_B.md` und `.local/m1b/results/erste_evaluation_dartboard_repositories.md`. Kennzeichnung wie oben; **[A]** = Angabe des Projektinhabers.

### 10.1 Aufbau und Hardware
- **[A]** Set A (Module und Kabel) vollständig durch **Set B** ersetzt: drei neue OV9732-Module mit je eigenem neuen Kabel, dieselben drei Dell-Ports. LED-Lichtring an.
- **[A] Aufbau provisorisch:** Dartscheibe mit Surround, Lichtring und Kamerahalterungen liegt auf dem Boden, Halterungen teils mit Klebeband, Bewegung durch Bodenvibration möglich. Keine Würfe, **keine Kalibrierung**. Kamerapositionen, Lichtring und Belichtung nicht verändert; kein Neustart.
- **[M]** An HS13 meldet das Modul die Seriennummer `200901010001` (Set A: `YHTEK`). HS05/HS06 haben ortsgebundene Instanzen; dort kann Windows einen Modulwechsel nicht anzeigen.

### 10.2 Identifikation über den Bildausschnitt
Abdecken hätte die Halterungen bewegt. Benennung nach dem Single-Feld an der Montagestelle (Wunsch des Projektinhabers): **S20** über Segment 20, **S15** bei 15, **S16** bei 16.
- **Verankerung [B]:** Ablesen der Zahlen am unteren Bildrand (kameranah): 1 · 20 · 5 → S20, 2 · 15 · 10 → S15, 8 · 16 · 7 → S16. Referenzbilder lokal gespeichert.
- **Wiederholbare Prüfung [M]:** neue Bilder gegen die Referenzbilder (ORB-Merkmale, RANSAC-Homographie); Zuordnung nur bei ≥ 40 Übereinstimmungen und Faktor ≥ 2 zum Zweitbesten. 17:06: eigene 2751–2848 vs. fremde ≤ 146; 18:03 nach Drift: 1517–2085 vs. ≤ 141. Zusätzlich Szenenvergleich in allen 25 Messläufen richtig.

| Modul | DSHOW-Index | Kamera-Instanz (`MI_00`) | LocationPath | Port |
|---|---|---|---|---|
| S20 | 0 | `…\6&431EE3A&0&0000` | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(6)` | HS06 |
| S15 | 1 | `…\6&16EB9EDF&0&0000` | `…#USB(5)` | HS05 |
| S16 | 2 | `…\6&3390689C&0&0000` (Seriennummer) | `…#USB(13)` | HS13 |

- **[M]** DSHOW-Indizes anders als bei Set A; vor jedem Lauf über PnP neu aufgelöst. Nach der Wandmontage ist eine neue Verankerung nötig.

### 10.3 Initialisierung
Direkte Übergabe ganzzahliger Parameter beim Öffnen: `cap.open(i, CAP_DSHOW, [FOURCC, MJPG, WIDTH, 1280, HEIGHT, 720, FPS, 30])`, Lesetest, 0,5 s Pause, Lesethreads nach dem Öffnen aller Kameras (`m1b_stability.py` v5, Erkennungskriterien unverändert).
- **[M] In allen 75 Öffnungen:** direkter Weg erfolgreich, MJPG 1280 × 720, **genau 1 USB-Streamstart** (768 B/Mikroframe), erstes Bild nach 0,41–0,65 s.
- **[M] FPS:** angefordert 30, gemeldet 0,0, gemessen 29,70–29,73.

### 10.4 Öffnungszyklen und Dauertest
| [M] | S20 (HS06) | S15 (HS05) | S16 (HS13) |
|---|---|---|---|
| **24 Öffnungszyklen** à 40 s (17:17–17:38): auffällige Starts | **0/24** | **0/24** | **0/24** |
| Verdachtsfälle / schwarze Bilder / Lücken > 100 ms / Lesefehler | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| größte Lücke je Zyklus | 60–73 ms | 49–69 ms | 54–71 ms |
| **Dauertest 1200 s** (17:39–17:59), alle drei gleichzeitig: FPS | 29,709 | 29,709 | 29,708 |
| Dauertest: Verdachtsfälle / schwarze Bilder / Lücken > 100 ms / Lesefehler | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |

- **[M] Ressourcen:** Diagnoseprozess 12–15 % der Gesamt-CPU (Dauertest Mittel 14,4 %, max 18,2 %), System-CPU ≈ 16 %, Arbeitsspeicher ≤ 301 MB. Keine USB-, Kamera- oder Treiberereignisse in Windows.

### 10.5 Bildqualität und Bilddrift (provisorischer Aufbau)
- **Technisch [B/M]:** keine Bildbeschädigungen; Scheibe in allen drei Ansichten vollständig, Zahlenring, Triple, Double und Bull erkennbar, Schärfe grundsätzlich brauchbar. Blickwinkel deutlich verschieden (≈ 120°).
- **Belichtung [M/B]:** Bei S15 und S16 sind die hellen Segmente großflächig gesättigt (17–19 % des Zentralausschnitts > 250), bei S20 kaum (0,2 %); Rot/Grün wirken entsättigt. Vermutlich automatische Belichtung bei hellem Lichtring und weißem Surround **[S]**. Nicht verändert; feste Belichtung erst nach Freigabe prüfen.
- **Position [B]:** Scheibe liegt flach, ferne Hälfte stark verkürzt; Weitwinkelverzeichnung am Bildrand. In späteren Bildern von S20/S15 eine unscharfe helle Fläche am linken Rand (vermutlich Halterung/Klebeband/Lichtring nah am Objektiv **[S]**).
- **[M] Bilddrift** gegen die Referenz von 17:05: **S20** bis ≈ 30 px (langsam, im Dauertest senkrecht ≈ 20 px hin und her), **S15** bis ≈ 62 px (langsam, plus Sprung von ≈ 20 px um 17:33), **S16** ≤ 4 px. Bilder dabei unbeschädigt und scharf: geometrische Bewegung der Halterungen, kein Kameradefekt **[S]**.
- **Erst nach der Montage bewertbar:** Blickwinkel, Reflexionen und Schatten an der Wand, endgültige Belichtung, Kalibrierung, Treffergenauigkeit.

### 10.6 Erste Repository-Evaluation (Sandbox `.local/oss_sandbox/`)
- Nur ThrowVision ausgeführt, eigener Klon am Commit `02ec1c6`, eigene Python-Umgebung (OpenCV 4.14.0.94 und numpy 2.4.6 wie `vision/.venv`, dazu OpenVINO 2026.4.1, PyYAML); unveränderte Module importiert, kein Server.
- **[O][M] Kameraöffnung im Original:** Voreinstellung 1920 × 1080 → nach gescheiterter `float`-Übergabe `set()`-Folge → **MJPG 1280 × 720, 29,7–29,8 fps**, 4 Streamstarts, hochskaliert auf 1080p, FourCC unlesbar gemeldet. Einstellung 1280 × 720 → **YUY2, 9,95 fps** (bestätigt §9.9 mit Originalcode). Gemeldet werden in beiden Fällen 30 fps.
- **[M] ML-Boardkalibrierung:** Erster Versuch scheiterte, weil `msvcp140.dll` (Visual-C++-Laufzeit) fehlte. Der Projektinhaber hat die Laufzeit installiert (geprüft: x64 14.51.36247), danach lief `ml_calibrate` offline auf 6 Standbildern (je Kamera 17:05 und 18:01, ohne Linsenkalibrierung, nichts gespeichert).
  - Alle 6 meldeten **Erfolg** mit 2,2–2,5 px Fehler (41 bzw. 35 Korrespondenzen).
  - **[B] Zahlenprobe** (Zahlenpositionen über die gelieferte Homographie ins Bild zurückprojiziert): **4 von 6 Ergebnissen spiegelverkehrt** an der Achse 20–3 (15 ↔ 16, 1 ↔ 5 …); richtig nur S20 17:05 und S15 18:01.
  - **[S]** Ringmarken sind spiegelsymmetrisch, die Marken „20“ und „3“ liegen auf der Spiegelachse; der gemeldete Fehler unterscheidet die Spiegelung nicht. Für M2/M3 ist eine unabhängige Plausibilitätsprüfung der Kalibrierung nötig.
  - **[M] CPU-Inferenz (i3-10100):** Kalibriermodell YOLO11m ≈ 1,0–1,1 s je Bild, Spitzenmodell YOLO11n-pose ≈ 0,13 s je Bild; GPU nicht getestet.
- AIDarts, OpenDartboard, lksmlr, opencv-steel-darts: mit dem heutigen Aufbau ohne Erkenntnisgewinn ausführbar (kein Modell, Linux/C++, Würfe bzw. Schachbrett nötig).
- Modellgewichte von ThrowVision laut Metadaten AGPL-3.0 (Ultralytics); für lokale Tests unkritisch, für Übernahme offen (O-13).

### 10.7 Vergleich mit Set A und Bewertung
| gestörte Starts | Set A schrittweise | Set A direkt | **Set B direkt** |
|---|---|---|---|
| A-L / A-M / A-R | 0/30 · 7/30 · 8/30 | 0/12 · 5/12 · 2/12 | – |
| S20 / S15 / S16 | – | – | **0/24 · 0/24 · 0/24** |

- **[M]** Fisher, zweiseitig: A-M 12/42 gegen 0/24 p ≈ 0,003; A-R 10/42 gegen 0/24 p ≈ 0,01.
- **[S] Belastbar:** Der Startfehler von A-M/A-R tritt mit Set B unter den heutigen Bedingungen nicht auf; das stützt, dass er an diesen Set-A-Modulen lag.
- **[S] Nicht belastbar:** seltene Fehler (< ≈ 10 % je Start), Stunden-/Tagesbetrieb, Verhalten nach Neustart, Wandmontage und anderem Licht. Die Bedingungen unterscheiden sich (Lichtring statt Deckenlicht, andere Szene, nur direkte Öffnung).
- **Empfehlungen:**
  - Set B weiterverwenden.
  - Laufende Kameraüberwachung mit Neuöffnen beibehalten.
  - Halterungen vor jeder Kalibrierung fest montieren und die Drift erneut messen.
  - Belichtung (K5) zur Freigabe vorlegen.
  - ML-Kalibrierung fremder Projekte nur mit eigener Plausibilitätsprüfung verwenden (§10.6).
- **M1b bleibt offen.**

## 11. Endgültiger Wandaufbau: USB-Hub und ThrowVision-Praxistest (23.10.2026)
Lokale Berichte: `.local/m1b/results/usb_hub_aktivverlaengerung_setb.md` und `.local/m1b/results/throwvision_praxistest_finaler_aufbau.md`. Kennzeichnung wie oben; **[A]** = Angabe des Projektinhabers, **[O]** = Originalcode ausgeführt.

### 11.1 Aufbau und USB-Topologie
- **[A]** Scheibe an der Wand mit Surround, LED-Ring und drei verschraubten Halterungen. Set B unverändert. Kameras an einem **busgespeisten USB-Hub**, dieser über eine **aktive 5-m-Verlängerung** an einer rückseitigen USB-3-Buchse des Dell. Neu ist ein Funkempfänger für Maus und Tastatur. Neustart 20:17.
- **[M] Topologie:** HS05 → Genesys 05E3:0610/0620 (2 Ports, vermutlich in der Verlängerung **[S]**) → Terminus 1A40:0101 (4-Port-USB-2.0-Hub) → S15 an Port 1, S16 an Port 2, S20 an Port 3. Alle mit High Speed.
- **[M]** Alle drei teilen sich **eine** High-Speed-Verbindung: MJPG 720p 3 × 768 B je Mikroframe passt, unkomprimiertes YUY2 (3072 B je Kamera) passt nur für **eine** Kamera (§11.4).

### 11.2 Identifikation und Kurztest
- **[M]** Bildbasiert gegen die Referenzbilder vom 22.10. eindeutig (690–1129 gegen ≤ 200 Übereinstimmungen), Sichtprüfung an den kameranahen Zahlen. **S20 = DSHOW 1, S15 = 2, S16 = 0**; S16 zusätzlich über die Seriennummer bestätigt. Neuer Referenzsatz `setb_ident_wand1`.
- **[M] Paralleltest 240 s:** je 29,708 fps, 0 Verdachtsfälle, schwarze Bilder, Lücken > 100 ms und Lesefehler. Größter Bildabstand 50–52 ms.
- **[M] 4 Öffnungszyklen:** 0/12 auffällige Starts, je 1 USB-Streamstart.
- **[M]** 0 Windows-Ereignisse. Bilddrift < 1 px; am 22.10. waren es bis 62 px, die Verschraubung wirkt.
- **[M]** Gesättigte Pixel im Vollbild: S16 10,7 %, S15 9,1 %, S20 4,8 %. Belichtung nicht verändert.
- **[S]** Hub und Verlängerung sind für MJPG-Betrieb geeignet. Nicht belastbar sind Langzeitbetrieb und Kaltstart.
- **Korrektur:** Die System-CPU-Werte dieses Tages enthalten bis ≈ 12,5 Prozentpunkte eines hängengebliebenen eigenen Hilfsprozesses (21:01–22:52). Prozesswerte sind nicht betroffen.

### 11.3 ThrowVision als vollständige Anwendung
- **[O]** ThrowVision 1.4.1, Commit `02ec1c6`, **ohne Quellcodeänderung** in der offiziellen Browser-Variante gestartet (`python server.py`, Edge am TV), aus einer Laufkopie desselben Commits in der Sandbox (ADR-0002).
  - Nachinstalliert in der Sandbox-Umgebung nach Freigabe: flask 3.1.3, flask-socketio 5.7.0, psutil 7.2.2.
  - Desktop-App (Node.js 24.22.1 portabel, Electron 34.5.8) installiert, nicht gestartet.
  - Firewall: zwei Allow-Regeln (Profil Privat) für `python.exe` aus Python 3.13 entstanden durch Bestätigen des Dialogs. **Nachtrag 23.10.2026 23:55:** beide Regeln (Ereignis 2097 um 21:16:15, eindeutig dem ThrowVision-Start zugeordnet) mit `.local/m1b/scripts/firewall_python_regeln_entfernen.ps1` (exakte Regel-IDs, Admin-Bestätigung durch den Projektinhaber) entfernt; Kontrolle: 0 Python-Regeln, Firewall-Protokoll zeigt genau zwei Löschereignisse (2052), keine weiteren Änderungen. Log: `.local/m1b/results/firewall_python_regeln_entfernt.log`.
- **[O]** Kameras laufen mit MJPG 1280 × 720 bei 30 fps, hochskaliert auf die eingestellten 1920 × 1080.
- **[M] Kalibrierung:** Auto (ML) meldete immer Erfolg (2,7–3,6 px). **Cam 1 (S16) war gespiegelt** (Händigkeit det > 0, Zahlenprobe). Erst nach wiederholtem Auto stimmten alle drei.
  - Neue Prüfung: Die **Händigkeit** der Homographie (det < 0 = richtig) stimmt an den 6 Bildern vom 22.10. zu 6/6 mit der Zahlenprobe überein.
- **[M] Fehler in ThrowVision:** Die Ringklassen `cal1`/`cal2` sind in `_CLASS_RADIUS` gegenüber dem ausgelieferten Modell vertauscht (gemessen 107,8 statt 162 mm bzw. 161,3 statt 107 mm). Die daraus berechnete „radiale Korrektur“ würde T20 → S20, D20 → S20 und Bull → Single zählen.
  - Umgehung ohne Code: „Accept“, also Neuberechnung aus den 8 Ankern ohne Zusatzkorrektur.
- **[O] Startprüfung:** `/api/cameras/probe` öffnet die Kameras parallel und **ohne Format** (Standard YUY2 640 × 480). Über den Hub besteht nur 1/3 die Prüfung.
  - Umgehung: Kameras in Calibrate öffnen, F5, dann Practice/Game.
- **[O] Weitere Ablaufprobleme:**
  - Board-Profil ist Pflicht.
  - Nach dem Speichern der Settings hing die Erkennung (Stop/Start nötig).
  - Standard ist „Straight Out“, obwohl die README Double-Out angibt.
  - Das Frontend lädt Socket.IO und Schriften aus dem Internet; offline nicht geprüft.

### 11.4 Würfe, Bedienung und Leistung
- **[A][O] Tempo:** ThrowVision erkennt strikt Dart für Dart (Bewegung → Ruhe → Auswertung → Bestätigung), ohne Warteschlange.
  - „Default“: ≈ 4–5 s je Dart. Bei normalem Wurftempo gingen Darts verloren.
  - Profil „Fast“ (Einstellung): Median **1,58 s** bis zur Anzeige plus 1,0 s Bestätigung. Laut Projektinhaber nur minimal schneller.
- **[M] 501-Spiel** bei langsamem Wurftempo (35 Darts; Wahrheit = Turn-Review des Projektinhabers):
  - **29–30 richtig**, 4 nicht erkannt (darunter T20 und T5), 1–2 falsch (u. a. D5 statt S5).
  - Bust und Spielende richtig.
  - Bei Darts im Bereich der 20 verwarf ThrowVision die obere Kamera (S20) 12× als „zu groß ohne YOLO“; das dafür vorgesehene Modell fehlt im Repository.
- **[A] Bedienung:**
  - Bei 100 % Browser-Zoom war der eigene Punktestand nicht sichtbar, bei 90 % gut lesbar.
  - Die Turn-Review nach jeder Aufnahme ist Pflicht und verschlechtert die Erfahrung.
  - **Die Wartezeit zwischen den Würfen ist für den Projektinhaber das Ausschlusskriterium.**
- **[M] Leistung:**
  - Mit aktiver Erkennung belegt ThrowVision **58 % der Gesamt-CPU im Mittel** (p95 71 %, max 76 %), RAM ≈ 1,8 GB. Die Last verteilt sich auf ≈ 15 Threads.
  - Unser eigenes Werkzeug liest drei Kameras mit ≈ 13 %. **[S]** Die Last liegt vor allem an ThrowVisions Verarbeitung (Hochskalierung, Dauerschleifen), nicht an der Dell-Hardware.
  - Kamerastreams stabil bei 30 fps.

### 11.5 Bewertung
- **[S]** ThrowVision läuft als vollständiges System unverändert, ist für unsere Anforderungen aber **nicht geeignet**.
  - Ausschlussgründe: Wurfpausen ohne Warteschlange und Pflicht-Review.
  - Fehlerquellen: unzuverlässige ML-Kalibrierung (Spiegelung, vertauschte Ringklassen), Hub-Inkompatibilität der Startprüfung.
- Für M3 als Anforderung festhalten: **Werfen ohne Pause, Auswertung mehrerer Darts aus dem Board-Zustand spätestens beim Herausziehen.** Das stützt die zurückgestellte Hypothese H-01.
- Kalibrierungen fremder Systeme nur mit Händigkeits- und Zahlenprobe übernehmen.
- Nächster Kandidat laut Projektinhaber: Autodarts, Selbsttest durch den Projektinhaber. Proprietär, Konto und Cloud widersprechen den Leitplanken; daher nur als Vergleichsmaßstab, getrennt dokumentiert.
- **M1b bleibt offen.**

### 11.6 Vergleich: Autodarts Desktop (Selbsttest des Projektinhabers, Analyse nur lesend)
Lokaler Bericht: `.local/m1b/results/autodarts_analyse_vergleich.md`. Proprietäre Software, Konto und Cloud nötig. Reverse Engineering mit Erlaubnis des Projektinhabers für private Zwecke: nur beobachtet und Parameternamen ausgewertet, nichts dekompiliert, kein Code übernommen.
- **[M]** Autodarts Desktop 2.0.2, natives Programm mit eingebautem OpenCV 5.0, ohne ML-Laufzeitsystem. Kameras über Media Foundation mit 1280×720 MJPG 30 fps.
- **[M]** Am Dell im Practice- und 501-Betrieb:
  - **Median 0,2 s** vom Einschlag bis zur Wurfmeldung, Rechenzeit ≈ 3 ms je Dart.
  - Würfe im Abstand von ≈ 2 s vollständig erkannt.
  - **≈ 10 % CPU**, ≈ 250 MB RAM.
  - Projektinhaber: „super schnell und genau“.
- **Verfahren** (aus Parametern, Debug-Dump und Debug-Bildern):
  - Bewegungs- und Hand-/Takeout-Automat auf ¼-Auflösung (3 ruhige Bilder, 6 Wartebilder).
  - Je Dart die Differenz zum letzten Board-Zustand, mit Pixelklassen „neu / unverändert / verschoben“.
  - Skelettierung, Hough-Schaftlinie, Projektion in die Board-Ebene, Schnittpunkte der Kamerapaare, Abstimmung (Unanimous/Best/Cam+1, Enthaltung).
- **Kalibrierung über die Cloud:** Kamerabild hochladen, Ringpunkte zurück; lokal folgen Homographie, einfaches Linsenmodell und Spitzenrichtung. Die Cloud kann über die Dauerverbindung lokale Daten einschließlich Kamerabildern anfordern.
- **[S] Bewertung:** Das gewünschte Spielgefühl ist auf dem Dell **ohne ML zur Laufzeit** und mit geringer CPU-Last machbar. Autodarts verletzt die Leitplanken (Konto, Cloud, proprietär) und dient nur als **Referenz für Verhalten und Messwerte**.
- **Vorschlag für M3:** zustandsbasierte geometrische Erkennung (H-01) als Hauptlinie, mit lokaler Kalibrierung, Händigkeits- und Zahlenprobe. Erfordert ADR und Freigabe.
- **M1b bleibt offen.**

### 11.7 Letzter Open-Source-Check (nach den Praxistests)
Lokaler Bericht: `.local/m1b/results/oss_repository_abschlusscheck.md`. Nur Dokumentation und GitHub-API gelesen, kein Klon, nichts ausgeführt.
- **[A]** Autodarts erfüllt funktional fast alle Anforderungen; es fehlen Individualisierung und lokaler Betrieb ohne Konto und Cloud. Weitere Zuverlässigkeitstests mit Autodarts sind nicht nötig.
- **Neu seit M0:**
  - **abartholomaei/dartscore** (MIT, v0.1.0 vom 29.09.2026, ein Autor): drei Kameras, zustandsbasierte klassische Erkennung (Ruhezeit 0,3 s), Takeout ohne Hände, 20+ Spiele, Web-Oberfläche für TV und Handy, offline ohne Konto, Windows-Build. Die Referenz-Hardware ist **3× OV9732 an einem Genesys-USB-2.0-Hub**.
    - **Einziger Kandidat, dessen Test sich lohnt.**
    - Risiken: sehr jung; kein trainiertes Modell im Release; Windows ist nicht die Referenzplattform. Die Kameraöffnung per `set()`-Folge ergab bei uns mit ThrowVision YUY2 mit 10 fps; dann ginge über den Hub nur eine Kamera. Vorab in ≈ 10 min prüfbar.
  - **richiela/opendarts** (AGPL): keine eigene Spieloberfläche (Schnittstelle für einen externen Spiel-Client), virtueller Kamerafilter als Systemeingriff. Nicht empfohlen.
- **Nicht gestartet**, Entscheidung beim Projektinhaber.
- **M1b bleibt offen.**
