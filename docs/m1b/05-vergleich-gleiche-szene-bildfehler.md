# M1b Vorphase: Vergleich der drei Kameras bei gleicher Szene, Bildbeschädigungen, Streifen in der Windows-Kamera-App (Windows-Haupt-PC)

**Stand:** 20.10.2026 · **Status:** durchgeführt, **nicht abgenommen**; M1b ist nicht abgeschlossen. Die Untersuchung der Bildbeschädigungen ist **nicht abschließend** (§4, §5).

**Freigabe:** Nutzerauftrag vom 20.10.2026:
- drei kurze Aufnahmen nacheinander (≤ 3 s), Auswertung, Bildfehlerdiagnose, Codevergleich mit Open-Source-Projekten, Neustart-Vorbereitung;
- keine Änderung von Kameraeinstellungen, kein Umstecken, kein Neustart, kein Paralleltest.

**Rechner:** Windows-Haupt-PC (i7-8700K), **nicht der Dell**. Python 3.13.16, OpenCV 4.14.0, Commit `856ecc1` mit nicht committeter M1b-Dokumentation. Produktionscode und Format v1 unverändert.

## 1. Testbedingungen (Nutzerangaben)
- Alle drei Kameras sind **neu ausgerichtet** und filmen **ungefähr dieselbe Szene** (helle Wand, Raumecke) bei eingeschaltetem Raumlicht. Kein Kamerabild ist identisch: P9 zeigt zusätzlich einen dunklen Fensterbereich oben links.
- **USB-Steckbelegung unverändert.** Kein Neustart seit dem letzten Systemstart (19.10.2026, 17:33:48).
- Statische Szene, keine Bewegung während der Aufnahmen.
- Aufnahmezeit: 19.10.2026, 22:42–22:43 UTC (00:42–00:43 Ortszeit am 20.10.).

**Vor den Aufnahmen geprüft:**
- Keine Windows-Kamera-App, kein OBS-Prozess, Dienst `FrameServer` gestoppt.
- **Unmittelbar vor jeder Aufnahme gab es nur zwei Abfragen. Keine von beiden öffnet eine Kamera oder sendet eine Anfrage an sie:**
  1. DirectShow-Geräteliste über `ICreateDevEnum`/`IPropertyBag`.
  2. Pipe-Zustand über den Hub-Treiber (`IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX`).
- **Keine Abfrage von Kameraeigenschaften** in diesem Auftrag (vgl. E-6).
- Zuordnung jedes Mal: 0 = P9, 1 = A4, 2 = P6, 3 = OBS Virtual Camera. Während jeder Aufnahme streamte **nur der Zielport**, mit 768 Byte je Mikroframe (Alt 2).

## 2. Ergebnisse (angefordert 1280×720, 30 fps, MJPG, DSHOW, 3 s)
| | **P9** `20261019T224236Z-a22f597e` | **A4** `20261019T224253Z-6743801a` | **P6** `20261019T224310Z-49386258` |
|---|---|---|---|
| USB-Anschluss | Intel Port 9, `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(9)` | ASMedia Port 4, `…#PCI(1C04)#PCI(0000)#USBROOT(0)#USB(4)` | Intel Port 6, `…#PCI(1400)#USBROOT(0)#USB(6)` |
| Windows-Instanz (Kamera) | `USB\VID_0BDA&PID_5844&MI_00\6&3906C1B3&0&0000` | `…&MI_00\7&785EAF9&0&0000` | `…&MI_00\6&1715945&0&0000` |
| DSHOW-Index | 0 | 1 | 2 |
| angefordert | 1280×720, 30 fps, MJPG | dito | dito |
| gemeldet (Backend) | 1280×720, 30 fps, MJPG; `set()` alle `True` | dito | dito |
| tatsächliche Bildgröße | 1280×720, 3 Kanäle | dito | dito |
| **gemessene FPS** | **29,55** | **29,92** | **29,90** |
| Bildabstände min / Median / max | 20,1 / 32,1 / 62,7 ms | 16,1 / 32,1 / 49,0 ms | 16,6 / 32,0 / 48,3 ms |
| gelesene / gespeicherte Frames | 90 / 90 | 91 / 91 | 91 / 91 |
| Lesefehler / ungültig | 0 / 0 | 0 / 0 | 0 / 0 |
| Pufferverluste (`buffer_full`) | 0 | 0 | 0 |
| bitgleiche Folgebilder | 0 | 0 | 0 |
| Schwarz- / fast schwarze Bilder | 0 / 0 | 0 / 0 | 0 / 0 |
| mittlere Helligkeit (Grauwert je Bild, min / Median / max) | 146,2 ¹ / 164,1 / 164,2 | 168,3 / 168,6 / 173,2 | 170,5 / 170,7 / 171,1 |
| Helligkeitsverteilung (Perzentile 1 / 5 / 25 / 50 / 75 / 95 / 99 %) | 43 / 55 / 162 / 171 / 193 / 200 / 210 | 72 / 143 / 159 / 169 / 184 / 191 / 193 | 130 / 148 / 157 / 166 / 189 / 196 / 200 |
| Pixel min / max | 0 / 251 | 1 / 251 | 1 / 252 |
| **beschädigte Bilder** (§4) | **1** (Bild 46) | 0 | 0 |
| PNG-Speicherzeit Mittel / max | 45,7 / 78,9 ms | 42,0 / 51,4 ms | 41,3 / 48,4 ms |
| PNG-Größe Mittel | 0,29 MB | 0,23 MB | 0,22 MB |
| max. Pufferauslastung | 24/60 | 19/60 | 18/60 |
| Status | `complete` / `duration` | dito | dito |

¹ Das beschädigte Bild 46.

**Angefordert, gemeldet und gemessen:**
- Angefordert sind bei allen dreien 30 fps, und das Backend meldet bei allen dreien 30 fps.
- **Gemessen** sind 29,6 / 29,9 / 29,9 fps.
- **Damit erreichen bei gleicher, heller Szene alle drei Kameras ≈ 30 fps (Fragen A–C: ja; D: nein).**

**Unterschiede trotz gleicher Szene (Frage E):**
- Bildrate und Bildabstände sind bei A4 und P6 praktisch gleich.
- P9 weicht nur durch das beschädigte Bild mit anschließender Lücke ab (§4). Die etwas andere Helligkeitsverteilung erklärt sich durch den dunklen Fensterbereich im Bild.
- Die PNG-Zeiten sind wegen der flächigen Motive deutlich kürzer als früher (≈ 41–46 statt 74–83 ms). Sie hängen stark vom Bildinhalt ab und sind nicht mit früheren Werten vergleichbar.

**Neuer Messhinweis: Die Bildabstände sind in ≈ 16-ms-Stufen quantisiert.**
- Unter DSHOW liegen fast alle Abstände bei 32, 48, 64 oder 80 ms (Histogramm in 0,1-ms-Auflösung). Bei einer Kamera mit ≈ 33,3 ms Periode entsteht so das Muster „meist 32 ms, etwa jeder zehnte Abstand 48 ms“.
- **Damit ist die Deutung in [`03-…`](03-wiederholung-licht-modi-belichtung.md) §2 nicht bestätigt.** Dort hieß es, dieses regelmäßige Muster erkläre die Abweichung von 30 fps bei P9 (O-24). Das Muster ist sehr wahrscheinlich ein Effekt der Übernahme-Zeitpunkte [Schluss]. Die Abweichung entsteht durch die Lücken nach beschädigten Bildern.
- Die Ursache der Quantisierung ist nicht untersucht. Vermutlich wartet die OpenCV-DSHOW-Übernahme mit der Windows-Timerauflösung von ≈ 15,6 ms [Annahme]. Unter MSMF ist die Quantisierung schwächer ausgeprägt.
- **Folge:** Die Zeitstempel sind unter DSHOW auf etwa ±16 ms genau, nicht auf 100 ns (R-40).

## 3. Vergleich mit allen bisherigen Messungen (1280×720/30/MJPG, DSHOW)
| Kamera | Sitzung (UTC) | Bedingungen | gemessene FPS | Helligkeit (Median) | beschädigt |
|---|---|---|---|---|---|
| P9 ² | `160943Z-970d3696` (M1a) | eigene Szene | 28,88 | ≈ 123 | 3 / 88 |
| P9 ² | `165333Z-c8cadbad` (M1a, Strg+C-Test) | eigene Szene | – ³ | – | 0 / 66 |
| P9 | `214745Z-e04e1d92` | eigene Szene, Licht an | 28,43 | 122 | 2 / 87 |
| **P9** | `224236Z-a22f597e` | **gleiche Szene, Licht an** | **29,55** | 164 | **1 / 90** |
| A4 | `173714Z-9edfd203` | Licht möglicherweise aus | 15,10 | ≈ 123 | 0 / 47 |
| A4 | `214807Z-c06d58cc`, `215620Z-0116f04f` | eigene Szene, Licht an | 15,04 / 15,03 | 141 / 142 | 0 / 94 |
| A4 | `215637Z-5e09b668` (640×480 MJPG) | eigene Szene, Licht an | 15,00 | 144 | 0 / 46 |
| **A4** | `224253Z-6743801a` | **gleiche Szene, Licht an** | **29,92** | 169 | **0 / 91** |
| P6 | `173816Z-2d64ac7c` | Licht möglicherweise aus | 15,15 | ≈ 1 (fast schwarz) | 0 / 47 ⁴ |
| P6 | `214823Z-fff15c69` | eigene Szene, Licht an | 15,02 | 144 | 0 / 47 |
| P6 | `215354Z-f2756a90` | nach Eigenschaftsabfragen | 8,49 (unregelmäßig) | 138 | **11 / 27** |
| **P6** | `224310Z-49386258` | **gleiche Szene, Licht an** | **29,90** | 171 | **0 / 91** |

² Die M1a-Kamera war am Anschluss P9. P9 war damals das einzige installierte Gerät; die Kameras an A4 und P6 wurden erst um 19:15 Ortszeit erstmals angeschlossen. Ob es dieselbe **physische** Kamera wie heute an P9 ist, ist nicht belegt (P9 wurde um 19:15:03 neu angeschlossen, siehe [`01-…`](01-kameraidentifikation-haupt-pc.md) §2).

³ Wegen Abbruch durch Strg+C nicht vergleichbar.

⁴ Bei fast schwarzen Bildern ist die Erkennung von Beschädigungen kaum aussagekräftig.

Außerdem gab es nicht-MJPG-Aufnahmen:
- P6 im Standardmodus YUY2 640×480 (`215313Z-c1050db0`): 4,88 fps, 6 / 16 beschädigt.
- M1a-Kamera mit alter DSHOW-Reihenfolge, tatsächlich YUY2 (`154858Z-fc662f2c`): 3 / 10 beschädigt.
- MSMF-Sitzungen der M1a-Kamera (`154841Z`, `160957Z`): 0 / 185.

**Bewertung:**
- **A4 und P6 erreichen ≈ 30 fps, wenn die Szene hell genug ist.** Kamera, Port und Kameraeinstellungen waren dabei unverändert; es wurden keine Einstellungen verändert.
- Die früheren ≈ 15 fps traten bei dunkleren Szenen auf (Median-Helligkeit 123–144 bei aktiver Automatik). Jetzt liegt der Median bei 169–171.
- **Bestätigt** ist damit der Zusammenhang zwischen Szene bzw. Licht und Bildrate. Der **Mechanismus** (Auto-Exposure Priority verlängert die Belichtung über 33 ms) bleibt sehr plausibel, ist aber ohne Eingriff in die Einstellungen **nicht nachgewiesen** (O-27).
- Die Vermutung aus Schritt 2, A4 und P6 seien grundsätzlich langsamer als P9, ist **nicht bestätigt**.

## 4. Bildbeschädigungen
**Verfahren** (Skript `corrupt2.py`, nur lesend; Schwellen sind Diagnosewerte, nicht validiert):
1. Als Referenz dient der pixelweise Median aller Bilder der Sitzung (statische Szene).
2. Je Bild und je waagerechtem Streifen (45 Streifen) werden mehrere Merkmale bestimmt:
   - Abweichung der Farbkanäle (Cr/Cb) und der Helligkeit (Y),
   - die Zeile, ab der alle Streifen bis zum unteren Rand abweichen („ab Zeile X bis unten“),
   - die mittlere Farbabweichung des ganzen Bildes (trennt flächige Belichtungs- oder Weißabgleichsänderungen von Streifenschäden),
   - die Bildabstände davor und danach.
3. Markiert wird ab einer Farbabweichung von > 8 Graustufen in mindestens einem Streifen.
4. **Alle markierten Bilder der neuen Sitzungen und Stichproben aller älteren wurden visuell geprüft.**

Es wird **nicht** nach magentafarbenen Pixeln gezählt. Das reale Motiv könnte solche Farben enthalten; die Referenz ist das Motiv selbst.

**Trennschärfe in den neuen Sitzungen:**
- Unmarkierte Bilder erreichen höchstens 3,5 (A4) bzw. 5,3 (P6, Bild 0) Graustufen Farbabweichung.
- Bei P6 Bild 0 ist die Abweichung über das ganze Bild verteilt: Einschwingen beim Start, keine Streifenstruktur.
- Das markierte P9-Bild liegt bei 37,7.

**Ergebnis neue Sitzungen:**

| Kamera | beschädigt | Bild | Merkmale | Abstand davor / danach |
|---|---|---|---|---|
| P9 | **1 von 90** | 46 (t ≈ 1,5 s) | ab Zeile ≈ 256 bis unten magenta/violett verfärbt, Struktur darunter erkennbar; Farbabweichung 37,7, Helligkeitsabweichung 38,4 | 33,1 / **62,7 ms** (danach fehlt ≈ 1 Bild) |
| A4 | 0 von 91 | – | höchste Abweichung 3,5 | – |
| P6 | 0 von 91 | – | höchste Abweichung 5,3 (Bild 0, flächig) | – |

**Übereinstimmung mit älteren Fehlern:**
- Gleiches Erscheinungsbild wie in M1a (`970d3696`: Bilder 37, 42, 81), bei P9 am 19.10. (`e04e1d92`: 62, 74) und bei P6 in Phase B.
- Immer eine Verfärbung von einer Bildzeile bis zum unteren Rand. Die Startzeile ist unterschiedlich: 256–704 bei 720p.
- **In allen 6 Fällen in den MJPG-Aufnahmen von P9 bzw. der M1a-Kamera folgte unmittelbar eine Lücke von 63–112 ms statt ≈ 32 ms.** Die YUY2-Sitzung `154858Z` mit ≈ 5 fps ist dafür nicht auswertbar. Es fehlen also jeweils ein bis zwei Bilder, bevor OpenCV sie liefert. Der Recorder kann das nicht zählen: Lesefehler und `buffer_full` bleiben 0.

**Gesamtbild je Port (alle DSHOW-Aufnahmen, automatisch erkannt):**

| Port | betroffene Sitzungen | beschädigte Bilder |
|---|---|---|
| P9 (inkl. M1a-Kamera) | 4 von 5 | 9 von 341 |
| P6 | 2 von 5, nur in der Phase-B-Episode | 17 von 228 |
| A4 | 0 von 5 | 0 von 278 |

**Nicht abschließend:**
- Die Aufnahmen sind kurz (≤ 3 s), die Fehler sind selten und zeitlich unregelmäßig. „Nicht beobachtet“ heißt nicht „nicht vorhanden“, besonders bei A4.
- Die Erkennung findet sicher nur deutliche Streifen gegen eine **statische** Szene. Kleinere Fehler (einzelne Blöcke, Zeilenversatz ohne Farbänderung) oder Fehler in bewegten Szenen können übersehen werden.
- Beschädigte Bilder wurden **nicht korrigiert und nicht verworfen**. Die Aufnahmen bleiben unverändert.

## 5. Streifen in der Windows-Kamera-App
**Nutzerbeobachtung:**
- In der Windows-Kamera-App erscheinen gelegentlich waagerechte lila bzw. magentafarbene Streifen.
- Die Streifen sind unregelmäßig und verschwinden wieder.
- Die betroffene Kamera ist **unbekannt**.

**Einordnung:**

| Aussage | Stand | Begründung |
|---|---|---|
| A. Fehler nur in der Kamera-App | **widerlegt** | Gleichartige Streifen sind in OpenCV/DSHOW-Aufnahmen nachgewiesen (§4) |
| B. Fehler auch in OpenCV/DSHOW | **nachgewiesen** (P9 wiederholt, P6 in einer Episode) | §4 |
| C. Fehler möglicherweise unabhängig von der Anwendung | **plausibel, nicht nachgewiesen** | Die Kamera-App nutzt Media Foundation bzw. den Frame Server mit eigener Dekodierung, OpenCV nutzt DSHOW. Beide teilen Kamera, Kabel, USB-Port und den Windows-UVC-Treiber (`usbvideo.sys`). Gleiches Fehlerbild in zwei Anwendungen spricht für eine gemeinsame Ursache unterhalb der Anwendung. Belegt ist das erst, wenn die App-Streifen derselben Kamera zugeordnet sind und der Modus der App bekannt ist |

**Eingrenzung der betroffenen Kamera aus vorhandenen Daten:**
- Am häufigsten und wiederholt betroffen ist **P9** (4 von 5 Sitzungen, auch heute bei gleicher Szene).
- P6 war nur in einer Episode betroffen; A4 nie.
- **Wahrscheinlichster Kandidat ist damit P9** [Schluss]. Für eine verlässliche Zuordnung reicht das nicht: Die App kann einen anderen Modus nutzen, und die Beobachtung ist selten.

**Zuverlässige Zuordnung ohne Umstecken (Vorschlag, braucht den Nutzer):**
1. Der Nutzer öffnet die Windows-Kamera-App und wählt mit „Kamera wechseln“ die Kamera, bei der er die Streifen sieht. Er meldet: „App läuft, Kamera X sichtbar“.
2. Claude liest **nur** den Hub-Zustand, 10–20 s lang mit `poll_pipes2.py`; es wird keine Kamera geöffnet. Der Port mit 2 Pipes ist die angezeigte Kamera.
   - Die Paketgröße zeigt zusätzlich die Bandbreitenstufe, die die App aushandelt: 768 Byte wie bei unserem MJPG 720p, 3072 Byte wie bei YUY2 640×480.
3. Optional schaltet der Nutzer in der App auf die nächste Kamera um. Das Protokoll zeigt dann den Wechsel, so lassen sich alle drei Kameras der App zuordnen.
4. Danach schließt der Nutzer die App vollständig, bevor weitere Aufnahmen stattfinden.

Ergänzend kann der Nutzer bei aktiver App die Linse **kurz mit der Hand abdecken**, um die physische Kamera zu erkennen. Ein Umstecken ist nicht nötig.

### 5.1 Ergebnis der Zuordnung (durchgeführt 20.10.2026, 01:03–01:07 Ortszeit)
**Methode:**
- Die Windows-Kamera-App war vom Nutzer bereits geöffnet (Prozess `WindowsCamera`, einziger Kameraprozess). Der Nutzer bediente die App selbst.
- Claude las je Ansicht 15 s lang **nur** den Hub-Zustand: Pipe-Zahl und Paketgröße des isochronen Endpunkts, mit `poll_pipes2.py`, Abfrage alle 50 ms.
- Keine Kamera wurde über OpenCV oder DirectShow geöffnet. Es wurden keine Einstellungen gelesen oder verändert und keine Aufnahmen gemacht.
- Die Geräteliste (PnP, DSHOW-Reihenfolge) war dabei unverändert gegenüber `baseline_vor_neustart.json`.

| App-Ansicht | Messzeit | streamender Port (2 Pipes) | übrige Ports | Bandbreitenstufe | Windows-Instanz | bisheriger DSHOW-Index |
|---|---|---|---|---|---|---|
| 1 – **vom Nutzer als die Kamera mit früheren Streifen ausgewählt** | 01:03:48–01:04:03 | **P9** (Intel Port 9) | P6, A4: Ruhezustand (1 Pipe) | 768 B/Mikroframe | `…&MI_00\6&3906C1B3&0&0000` (Verbundgerät `…\YHTEK`) | 0 |
| 2 – nach dem ersten Wechsel | 01:05:48–01:06:03 | **A4** (ASMedia Port 4) | P9, P6: Ruhezustand | 768 B/Mikroframe | `…&MI_00\7&785EAF9&0&0000` | 1 |
| 3 – nach dem zweiten Wechsel | 01:06:48–01:07:03 | **P6** (Intel Port 6) | P9, A4: Ruhezustand | 768 B/Mikroframe | `…&MI_00\6&1715945&0&0000` | 2 |

> **Nachtrag 20.10.2026 (Widerspruch, ungeklärt; [`07-…`](07-tauschtest-p9-a4.md) §9):**
> - Gemessen ist hier nur „App-Ansicht → Port“. Welche Kamera in der Glasschale die Ansicht zeigte, wurde nicht geprüft.
> - Nach späterer Klarstellung des Nutzers gelten zwei Beobachtungen:
>   1. Die Streifen in der App zeigte die physisch **MITTLERE** Kamera.
>   2. P9 trägt die Perspektive der physisch **LINKEN** Kamera (Fenster oben links).
> - Beides lässt sich nicht damit vereinbaren, dass die als gestreift gewählte Ansicht 1 über P9 streamte.
> - Die Messdaten unten bleiben unverändert. Die Folgerungen „Übereinstimmung mit den OpenCV-Befunden“ und „dieselbe Kamera bzw. derselbe Anschluss“ sind damit **nicht belegt**.

**Sicherheit:**
- Die Zuordnung „App-Ansicht → Port“ ist für alle drei Ansichten **eindeutig**: Jeweils genau ein Port streamte, durchgehend über 15 s, und jeder Wechsel war im Protokoll sichtbar.
- Dass Ansicht 1 die Kamera mit den früher beobachteten Streifen ist, beruht auf der **Auswahl des Nutzers**. Während der Messung wurden keine Streifen geprüft; sie mussten auch nicht auftreten.
- **Die visuelle Beobachtung des Nutzers und die USB-Zuordnung sind getrennte Belege.**

**Modus der App:**
- Die App nutzt bei allen drei Kameras dieselbe Bandbreitenstufe wie unsere MJPG-Aufnahmen bei 1280×720 (768 B/Mikroframe).
- YUY2 640×480 (3072 B, gemessen) und YUY2 1280×720 (≥ 18,4 MB/s) sind damit ausgeschlossen.
- Den genauen Modus kann man so nicht lesen. Rechnerisch passen MJPG oder ein sehr kleiner YUY2-Modus bis 320×240 [Schluss].

**Übereinstimmung mit den OpenCV-Befunden:**
- Die vom Nutzer als auffällig gewählte Kamera hängt an **P9**. Das ist der Port mit den meisten beschädigten OpenCV-Bildern (9/341 in 4/5 Sitzungen, alle mit magentafarbener Verfärbung ab einer Bildzeile, danach fehlende Bilder; §4).
- Zwei unabhängige Anwendungen (Media-Foundation-App und OpenCV/DSHOW) zeigen damit gleichartige Streifen an derselben Kamera bzw. demselben Anschluss.
- **Folgerung:** Die Ursache liegt sehr wahrscheinlich **unterhalb der Anwendung** (§5 C nun gestützt). Infrage kommen Kamera, Firmware, Kabel, Port, Controller oder der Windows-UVC-Treiber. Eine davon nachzuweisen ist mit diesen Daten **nicht möglich**.
- P6 (eine Episode mit beschädigten Bildern) und A4 (nie) hat der Nutzer in der App nicht als auffällig benannt. Dass dort keine Streifen auftreten, ist damit **nicht** belegt.

## 6. Bewertung möglicher Ursachen
| Nr. | Hypothese | dafür | dagegen / offen | Stand |
|---|---|---|---|---|
| 1 | beschädigte MJPEG-Daten | Muster „ab Zeile X bis unten verfärbt, Struktur erhalten“ passt zu gestörten, differenziell kodierten Farb-Gleichanteilen im JPEG | Gleiches Muster auch in YUY2-Sitzungen (`154858Z`, `215313Z`) | nicht MJPEG-spezifisch; MJPEG als **alleinige** Ursache unwahrscheinlich |
| 2 | USB-Übertragungsprobleme | Nach jedem Fehlerbild fehlen Bilder (6/6 bei P9), passend zu unvollständig übertragenen bzw. verworfenen Bildern; isochrone Übertragung wiederholt nichts | Keine USB-Fehlerzähler verfügbar; Reservierung je Kamera nur 768 B/Mikroframe; im Einzelbetrieb keine Konkurrenz | **plausibel**, nicht nachgewiesen |
| 3 | Kamera/Firmware | Fehler wiederholt an P9 über Tage und Modi; auch in einer anderen Anwendung (App) gesehen | Kamera und Port nicht getrennt (kein Tausch); identische Deskriptoren | **plausibel** |
| 4 | DSHOW/Windows-UVC-Treiber | `usbvideo.sys` ist App und OpenCV gemeinsam | DSHOW allein scheidet aus, wenn die App betroffen ist (§5 C) | DSHOW-only **unwahrscheinlich**; Treiber offen |
| 5 | Dekodierung | – | Auch YUY2 (ohne Dekodierung) betroffen; App und OpenCV dekodieren unterschiedlich | als alleinige Ursache **unwahrscheinlich** |
| 6 | Kameramodi | Häufigkeit unterschied sich bei P6 (YUY2 6/16, MJPG 11/27, sonst 0) | In MJPG 720p und YUY2 640×480 aufgetreten | nicht modusgebunden; Einfluss auf die Häufigkeit offen |
| 7 | Automatische Belichtung | **erklärt die 15 ↔ 30 fps** (§3) | Kein Zusammenhang mit Beschädigungen: P9 hat sie bei 30 fps, A4 bei 15 fps nie | für Bildrate **sehr plausibel**, für Beschädigungen **kein Hinweis** |
| 8 | Flimmerunterdrückung 60 Hz | – | In den neuen Aufnahmen stabile Helligkeit (Schwankung ≤ 5 Graustufen); nicht untersucht | **offen**, kein Hinweis |
| 9 | USB-Anschluss/Controller | Fehler an P9 deutlich häufiger als an A4 | P9 und P6 am selben Intel-Controller, P6 meist fehlerfrei; Controller allein erklärt es nicht | Port oder Kamera, **nicht trennbar** ohne Tausch |
| 10 | Kabel/Kontakt | Sporadisches, an einen Anschluss gebundenes Fehlerbild passt dazu | Nicht prüfbar ohne physischen Eingriff | **offen** |

**Nachgewiesen:**
- Beschädigte Bilder an P9 (wiederholt) und P6 (Episode), gespeichert als `ok`.
- Fehlende Bilder unmittelbar danach (6/6).
- A4 und P6 erreichen bei heller Szene ≈ 30 fps.
- Die Bildabstände unter DSHOW sind quantisiert.

**Plausibel:** USB-Übertragung bzw. Kamera an P9 als Quelle der Beschädigungen; Belichtungsautomatik mit AE-Priorität als Ursache der 15 fps.

**Offen:**
- Kamera oder Port bzw. Kabel?
- Welche Kamera ist in der App betroffen, und in welchem Modus läuft die App?
- Warum war P6 nur in Phase B betroffen? Die Eigenschaftsabfragen davor sind nicht ausgeschlossen (E-6).
- Verhalten bei drei gleichzeitigen Streams.
- Verhalten am Dell.

## 7. USB-Bandbreite, theoretische Einordnung
| | Größe | Einordnung |
|---|---|---|
| **USB 2.0 High-Speed** | nominell 480 Mbit/s | Für isochrone (periodische) Übertragung höchstens 80 % je Mikroframe nutzbar, ≈ 6000 Byte je 125 µs ≈ 48 MB/s je Bus [Spezifikation, nominell]. Ein Endpunkt kann höchstens 3 × 1024 Byte je Mikroframe übertragen, ≈ 24,6 MB/s |
| **A. YUY2 unkomprimiert** | 1280×720×2 Byte×30 = 55,3 MB/s (442 Mbit/s); 640×480 bei 30 fps = 18,4 MB/s | 720p bei 30 fps passt nicht einmal für eine Kamera in einen Endpunkt. Die Firmware bietet 720p deshalb nur mit 10 fps an (18,4 MB/s). Für YUY2 640×480 wird **gemessen** die höchste Stufe 3072 B/Mikroframe ausgehandelt; drei solche Kameras an einem Bus wären rechnerisch zu viel |
| **B. MJPEG** | **Bildgröße der MJPEG-Daten nicht gemessen** | Gemessen ist nur die **Reservierung**: 768 B/Mikroframe ≈ 6,1 MB/s (≈ 49 Mbit/s) je Kamera bei 720p und 512 B bei 640×480. Die Kamera wählt diese Stufe selbst. Drei Kameras zusammen reservieren 18,4 MB/s, rechnerisch innerhalb eines USB-2.0-Busses. Ob die reservierte Stufe für jedes Bild reicht, ist offen (Hypothese 2) |
| **C. dekodiertes BGR im RAM** | 1280×720×3 = 2,76 MB je Bild; bei 30 fps ≈ 83 MB/s je Kamera, ≈ 249 MB/s für drei | Arbeitsspeicher- und CPU-Last (Dekodierung) am Rechner, **keine** USB-Last |
| **D. PNG auf SSD** | gemessen 0,22–0,67 MB je Bild, je nach Motiv; bei 30 fps ≈ 7–20 MB/s je Kamera | Engpass ist die Kodierzeit (41–83 ms je Bild, einfädig), nicht die SSD. **PNG-Größe ≠ MJPEG-Größe auf dem USB-Bus** |

**Nicht abgeleitet:** keine tatsächliche MJPEG-Datenrate und keine Auslastung bei drei gleichzeitigen Streams. Beides braucht eine Messung (Paralleltest, nicht freigegeben). Gemeinsame USB-Bandbreite ist als Ursache nicht nachgewiesen: Bisher lief immer nur eine Kamera.

## 8. Mögliche nächste Diagnoseschritte (je Freigabe)
1. **Kamera der App-Streifen zuordnen** (§5; nur Hub-Zustand lesen, Nutzer bedient die App).
2. **Neustart-Test** wie vorbereitet ([`04-…`](04-neustart-test-vorbereitung.md)). Szene und Licht dabei nicht verändern, damit die FPS vergleichbar bleiben. *Durchgeführt am 20.10.2026 (`04-…` §6): alle drei ≈ 30 fps; in je 3 s keine beschädigten Bilder, auch nicht an P9. Das ist kein Nachweis, dass die Ursache behoben ist.*
3. **Längere Einzelaufnahme von P9**, z. B. 30–60 s bei reduzierter Speicherlast, um die Fehlerrate statistisch zu erfassen. Freigabe nötig; die PNG-Last begrenzt die Dauer (R-24).
4. **Tausch- bzw. Umstecktest P9 ↔ A4**, um Kamera und Port bzw. Kabel zu trennen (I-3, physischer Eingriff, Freigabe nötig).
5. Später: Paralleltest (K3) und Dell.
