# M1b Vorphase: Wiederholung bei Raumlicht, UVC-Modi, P6/A4 gezielt, Belichtung (Windows-Haupt-PC)

**Stand:** 19.10.2026 · **Status:** durchgeführt, **nicht abgenommen**; M1b ist nicht abgeschlossen.

> **Nachtrag 20.10.2026 (siehe [`05-vergleich-gleiche-szene-bildfehler.md`](05-vergleich-gleiche-szene-bildfehler.md)):**
> - **Bildrate:** Bei gleicher, heller Szene erreichen alle drei Kameras ≈ 30 fps, auch A4 und P6. Die ≈ 15 fps unten hängen damit an der Szene bzw. am Licht und nicht an Kamera oder Port. B.1 in §9 ist dadurch stark gestützt, der Mechanismus aber weiter nicht durch Eingriff nachgewiesen.
> - **Nicht bestätigt (§2):** die Deutung, das Muster „etwa jeder zehnte Abstand 48 statt 32 ms“ erkläre die Abweichung von 30 fps. Die Abstände sind unter DSHOW in ≈ 16-ms-Stufen quantisiert (R-40).
> - Die Inhalte unten bleiben als Protokoll unverändert.

**Freigabe:** Nutzerauftrag vom 19.10.2026:
- Phase 1: alle drei Kameras erneut, je ≤ 3 s, nacheinander,
- Phase A: Kameramodi lesend ermitteln,
- Phase B: P6 in zwei Modi,
- Phase C: A4 mit höchstens zwei zusätzlichen Aufnahmen,
- Belichtung und Verstärkung nur auslesen.

Kein Umstecken, kein Neustart, kein Hub, kein Paralleltest.

**Rechner und Software:** Windows-Haupt-PC (i7-8700K), **nicht der Dell**. Alle Werte gelten nur für diesen Rechner und diese Steckbelegung.
- Python 3.13.16, OpenCV 4.14.0, Commit `856ecc1` mit nicht committeter M1b-Dokumentation (`git: dirty`).
- Produktionscode und Format v1 unverändert.

**Ausgangslage (Nutzerangabe):**
- Bei den Einzeltests in [`02-einzeltests-a4-p6.md`](02-einzeltests-a4-p6.md) (17:37–17:38 UTC) war die Raumbeleuchtung **möglicherweise ausgeschaltet**. Das lässt sich nachträglich nicht prüfen.
- Bei allen Aufnahmen dieses Dokuments (21:47–21:57 UTC, 23:47–23:57 Ortszeit) war das Raumlicht **eingeschaltet**. Der Nutzer hatte vorher geprüft, dass alle drei Kameras sichtbare Bilder liefern, und war während der Aufnahmen nicht in Bewegung.
- Die Kameras sind nicht montiert. Die Perspektive von A4 ist gegenüber 17:37 UTC leicht verändert: Ein Kabel im Bild fehlt jetzt.

## 1. Vorgehen
1. **Vor jeder Aufnahme:**
   - DirectShow-Geräteliste gelesen; Kamera-Instanz im DevicePath mit der erwarteten Zuordnung verglichen.
   - Ergebnis jedes Mal: 0 = P9, 1 = A4, 2 = P6, 3 = OBS Virtual Camera.
2. **Aufnahme** mit dem bestehenden Recorder (`python -m localdarts_vision record`, DSHOW, ohne Ausgabeumleitung), Daten in `%USERPROFILE%\LocalDartsData`.
3. **Während jeder Aufnahme** hat ein zweiter Prozess über den Hub-Treiber gelesen, welcher Port streamt:
   - Pipe-Zahl,
   - ab Phase B zusätzlich die Paketgröße des isochronen Endpunkts, also die ausgehandelte USB-Bandbreite.
   - **Jedes Mal streamte nur der Zielport.** Keine andere Kamera und nicht die OBS Virtual Camera wurde geöffnet.
4. **Auswertung:**
   - `info`, `verify`, `replay` für alle Aufnahmen.
   - Eigene, nur lesende Skripte: Bildabstände, bitgleiche Folgebilder (SHA-256), Schwarzbilder, Helligkeit (Grauwert je Bild, Perzentile über alle Pixel), **streifenförmig beschädigte Bilder** (§7).
5. **Kameramodi (Phase A):** Konfigurationsdeskriptor je Port über `IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION` gelesen und dekodiert. Die Kamera wird dabei nicht geöffnet.
6. **Kameraeigenschaften:**
   - Den DirectShow-Filter des Geräts instanziieren, ohne Graph und ohne Stream.
   - Werte nur über `IAMCameraControl::Get/GetRange`, `IAMVideoProcAmp::Get/GetRange` und `IKsControl::KsProperty` mit `KSPROPERTY_TYPE_GET` lesen. **Es wurde kein Wert gesetzt.**

Die Skripte liegen außerhalb des Repositorys in `%USERPROFILE%\LocalDartsDiag\m1b\` (für den Neustart-Test, [`04-neustart-test-vorbereitung.md`](04-neustart-test-vorbereitung.md)).

## 2. Phase 1: alle drei Kameras bei Raumlicht (angefordert 1280×720, 30 fps, MJPG)
| | **P9** `20261019T214745Z-e04e1d92` | **A4** `20261019T214807Z-c06d58cc` | **P6** `20261019T214823Z-fff15c69` |
|---|---|---|---|
| USB-Anschluss | Intel Port 9, `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(9)` | ASMedia Port 4, `…#PCI(1C04)#PCI(0000)#USBROOT(0)#USB(4)` | Intel Port 6, `…#PCI(1400)#USBROOT(0)#USB(6)` |
| Windows-Instanz (Kamera) | `USB\VID_0BDA&PID_5844&MI_00\6&3906C1B3&0&0000` | `…&MI_00\7&785EAF9&0&0000` | `…&MI_00\6&1715945&0&0000` |
| DSHOW-Index | 0 | 1 | 2 |
| angefordert | 1280×720, 30 fps, MJPG | dito | dito |
| gemeldet (Backend) | 1280×720, 30 fps, MJPG; `set()` alle `True` | dito | dito |
| tatsächliche Bildgröße | 1280×720, 3 Kanäle | dito | dito |
| **gemessene FPS** | **28,43** | **15,04** | **15,02** |
| Bildabstände min / Median / max | 31,1 / 32,0 / 111,9 ms | 51,1 / 64,0 / 80,4 ms | 53,7 / 64,0 / 80,4 ms |
| gelesene / gespeicherte Frames | 87 / 87 | 47 / 47 | 47 / 47 |
| Lesefehler / ungültig | 0 / 0 | 0 / 0 | 0 / 0 |
| Pufferverluste (`buffer_full`) | 0 | 0 | 0 |
| bitgleiche Folgebilder | 0 | 0 | 0 |
| Schwarzbilder (alle 0) / fast schwarz (Mittel < 5) | 0 / 0 | 0 / 0 | 0 / 0 |
| mittlere Helligkeit (Grauwert je Bild, min / Median / max) | 116,6 / 122,4 / 123,3 | 141,0 / 141,1 / 145,3 | 141,1 / 143,5 / 145,5 |
| Helligkeitsverteilung (Perzentile 1 / 5 / 25 / 50 / 75 / 95 / 99 %) | 1 / 5 / 51 / 130 / 187 / 253 / 254 | 69 / 96 / 125 / 140 / 155 / 188 / 248 | 99 / 110 / 122 / 144 / 162 / 184 / 196 |
| Pixel min / max | 0 / 255 (11,8 % ≤ 10; 6,1 % ≥ 250) | 2 / 255 (0,9 % ≥ 250) | 33 / 228 |
| **streifenförmig beschädigte Bilder** (§7) | **2** (Bild 62, 74) | 0 | 0 |
| PNG-Speicherzeit Mittel / max | 76,8 / 85,5 ms | 83,1 / 92,1 ms | 81,8 / 93,3 ms |
| max. Pufferauslastung | 47/60 | 10/60 | 9/60 |
| Status | `complete` / `duration`, freigegeben | dito | dito |

**Ergebnis:**
- **P6 liefert wieder normale Bildinhalte.** Die praktisch schwarzen Bilder sind unter den aktuellen Bedingungen **nicht reproduzierbar**.
- **A4 und P6 liefern auch bei eingeschaltetem Raumlicht nur ≈ 15 fps**, mit gleichmäßigen Abständen von ≈ 64 ms, also zwei Perioden von 30 fps. P9 liefert ≈ 28,4 fps.
- **Angefordert, gemeldet und gemessen weichen voneinander ab:**
  - Angefordert sind bei allen dreien 30 fps.
  - Gemeldet sind bei allen dreien 30 fps.
  - **Gemessen** sind 28,4 / 15,0 / 15,0 fps.
- **P9:**
  - Etwa jeder zehnte Abstand beträgt 48 statt 32 ms. Das ist ein regelmäßiges Muster und erklärt den Großteil der Abweichung von 30 fps (O-24) [Schluss].
  - Hinzu kommen drei längere Lücken direkt nach den beiden beschädigten Bildern (§7).

## 3. Vergleich mit den bisherigen Messungen
| Kamera | früher (Licht möglicherweise aus) | jetzt (Licht an) | Bewertung |
|---|---|---|---|
| P9 | M1a §17.4, `20261019T160943Z-970d3696`: 28,88 fps, Helligkeit 119–128; **nachträglich: 3 beschädigte Bilder** (§7) | 28,43 fps, Helligkeit 117–123, 2 beschädigte Bilder | gleichwertig |
| A4 | 17:37 UTC: 15,10 fps, Helligkeit 112–134 (schwankend) | 15,04 fps; Wiederholung (Phase C) 15,03 fps; Helligkeit 141–146 (stabil) | **15 fps reproduziert**; die Helligkeitsschwankung nicht |
| P6 | 17:38 UTC: 15,15 fps, **fast schwarz** (Mittel 0,8–1,5) | 15,02 fps, Helligkeit 141–146 | **schwarz nicht reproduziert**; 15 fps reproduziert |

**Fast schwarze P6-Bilder von 17:38 UTC, nachträglich untersucht:**
- Untersucht wurde der Mittelwert aus 10 Bildern, auf den vollen Wertebereich gestreckt.
- Das Bild zeigt **keine Szenenstruktur**, nur Rauschen und einen kleinen hellen Fleck. Die Korrelation mit einem hellen Bild derselben Kamera beträgt 0,13.
- Kanalmittel: B 3,4, G 0,0, R 1,0.
- Das passt zu fast vollständig fehlendem Licht am Sensor, etwa durch Dunkelheit oder Abdeckung.
- **Einschränkung:** A4 lieferte eine Minute vorher normal helle Bilder. Völlige Dunkelheit im ganzen Raum erklärt deshalb nicht ohne Weiteres beide Aufnahmen. Möglich ist, dass die Szene von A4 von einer anderen Lichtquelle beleuchtet war, etwa einem Bildschirm [Annahme].

## 4. Phase A: angebotene UVC-Modi (lesend, ohne Kamera zu öffnen)
Der Konfigurationsdeskriptor ist an allen drei Ports **bytegleich**: 1002 Byte, SHA-256 `d237d341147a2e99…`. Die **Modustabellen der drei Kameras unterscheiden sich also nicht.**

| Format | Auflösung | angebotene Bildrate |
|---|---|---|
| **MJPG** | **1280×720** | **nur 30 fps** (zweimal gelistet: Frame-Index 1 und 10) |
| MJPG | 960×540, 848×480, **640×480**, 352×288, 320×240, 176×144, 160×120 | je nur 30 fps |
| MJPG | 800×600 | nur 15 fps |
| YUY2 | 1280×720 | nur 10 fps (zweimal gelistet) |
| YUY2 | 960×540, 848×480, 800×600 | je nur 15 fps |
| YUY2 | 640×480 (Standard), 352×288, 320×240, 176×144, 160×120 | je nur 30 fps |

**Weitere Angaben aus dem Deskriptor:**
- **Jeder Frame-Deskriptor enthält genau ein festes Frame-Intervall.** Es gibt **keinen 15-fps-MJPG-Modus bei 720p** und keine 10- oder 5-fps-Modi. Die gemessenen ≈ 15 fps bei A4 und P6 sind also **kein ausgehandelter Modus**.
- UVC 1.00, Takt 15 MHz. Standbildmethode 2.
- **Kamera-Terminal** (Steuerelemente): Auto-Exposure Mode, **Auto-Exposure Priority**, Exposure Time (Absolute), Roll.
- **Processing Unit:** Brightness, Contrast, Hue, Saturation, Sharpness, Gamma, WB Temperature (+ Auto), Backlight Compensation, **Gain**, **Power Line Frequency**.
- Außerdem eine herstellerspezifische Extension Unit (GUID `1229a78c-47b4-4094-b0ce-db07386fb938`), nicht untersucht.
- **Isochrone Alternate Settings 1–8:** 512, 768, 1024, 1536, 2048, 2496, 2688 und 3072 Byte je Mikroframe, also ≈ 4,1 bis 24,6 MB/s.
- **Ausgehandelt wurden (gemessen, Phase B/C):**

  | Modus | Byte je Mikroframe | Alternate Setting |
  |---|---|---|
  | MJPG 1280×720 | 768 | Alt 2 |
  | MJPG 640×480 | 512 | Alt 1 |
  | YUY2 640×480 | 3072 | Alt 8, Maximum |

  Für den späteren Paralleltest (R-15, O-02) ist das ein Hinweis: MJPG reserviert deutlich weniger Bandbreite als YUY2 [nur Einzelbetrieb gemessen].

**Grenzen:**
- Der Deskriptor zeigt, was die Firmware **anbietet**, nicht, was sie tatsächlich liefert.
- Aktuelle Werte der Steuerelemente stehen nicht im Deskriptor (§8).
- Die String-Deskriptoren sind weiterhin nicht live lesbar (I-6).
- Werkzeuge wie USBView oder GraphEdit sind nicht installiert und wurden nicht installiert.

## 5. Phase B: P6 gezielt (Licht an)
| | **A. Standardmodus** `20261019T215313Z-c1050db0` | **B. 1280×720/30/MJPG** `20261019T215354Z-f2756a90` | Phase 1 (5 min vorher) `…214823Z-fff15c69` | früher, fast schwarz `…173816Z-2d64ac7c` |
|---|---|---|---|---|
| angefordert | nichts | 1280×720, 30 fps, MJPG | dito B | dito B |
| gemeldetes Pixelformat | **YUY2** | MJPG | MJPG | MJPG |
| gemeldete FPS | – (nicht gemeldet) | 30 | 30 | 30 |
| Bildgröße | 640×480 | 1280×720 | 1280×720 | 1280×720 |
| **gemessene FPS** | **4,88** | **8,49** | 15,02 | 15,15 |
| Bildabstände min / Median / max | 64,0 / 191,9 / 400,1 ms (unregelmäßig) | 53,6 / 80,2 / 351,6 ms (unregelmäßig) | 53,7 / 64,0 / 80,4 ms | 27,2 / 64,0 / 80,1 ms |
| gelesene / gespeicherte Frames | 16 / 16 | 27 / 27 | 47 / 47 | 47 / 47 |
| Lesefehler / Pufferverluste | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Schwarzbilder / fast schwarz | 0 / 0 | 0 / 0 | 0 / 0 | 0 / **47** |
| Helligkeit (Grauwert je Bild min / Median / max) | 124,0 / 139,6 / 142,5 | 114,1 / 137,7 / 142,6 | 141,1 / 143,5 / 145,5 | ≈ 0,8–1,5 |
| Helligkeit Perzentile 1 / 50 / 99 % | 81 / 138 / 193 | 78 / 133 / 193 | 99 / 144 / 196 | – |
| **beschädigte Bilder** (§7) | **6 von 16** | **11 von 27** | 0 | 0 |
| ausgehandelte USB-Bandbreite | 3072 B/Mikroframe | 768 B/Mikroframe | nicht protokolliert | nicht protokolliert |
| PNG-Speicherzeit Mittel / max; Pufferspitze | 37,0 / 48,2 ms; 1/60 | 83,2 / 94,3 ms; 1/60 | 81,8 / 93,3 ms; 9/60 | – |

**Ergebnis:**
- **Beide Modi liefern bei Licht normal helle Bilder.** Schwarze Bilder treten in keinem Modus mehr auf.
- **Unerwartet:** Fünf Minuten nach der regelmäßigen 15-fps-Aufnahme lieferte P6 in **beiden** Modi unregelmäßige Bildabstände und zahlreiche streifenförmig beschädigte Bilder. Alle diese Bilder wurden als `ok` gespeichert.
- **Standardmodus:** Ein niedriger Takt passt zur Identifikation (Schritt 1, §5): Dort lieferte P6 im Standardmodus in der ersten Sekunde 2–6 Bilder, damals ohne parallele Eigenschaftsabfrage.
- **MJPG 720p:** 8,5 fps stehen gegen 15,0 fps fünf Minuten zuvor.
- **Mögliche Einflussgröße, nicht ausgeschlossen:**
  - Unmittelbar vor Phase B wurden die Kameraeigenschaften von P6 erstmals gelesen.
  - Während Aufnahme A geschah das zusätzlich alle 250 ms aus einem zweiten Prozess (≈ 50 Leseabfragen).
  - Während Aufnahme B lief keine Abfrage, nur davor und danach.
  - Ob die Leseabfragen den Zustand von P6 beeinflusst haben, ist **offen** (E-6).
  - Dagegen spricht: A4 wurde ebenfalls einmal ohne Stream abgefragt und lieferte danach unverändert regelmäßig 15 fps ohne Beschädigungen (Phase C).

## 6. Phase C: A4 gezielt (Licht an, zwei zusätzliche Aufnahmen)
| | **1280×720/30/MJPG** `20261019T215620Z-0116f04f` | **640×480/30/MJPG** `20261019T215637Z-5e09b668` |
|---|---|---|
| angeforderte / gemeldete FPS | 30 / 30 | 30 / 30 |
| gemeldetes Format, Größe | MJPG, 1280×720 | MJPG, 640×480 |
| **gemessene FPS** | **15,03** | **15,00** |
| Bildabstände min / Median / max | 52,7 / 64,1 / 80,5 ms | 56,5 / 64,0 / 80,3 ms |
| Frames gelesen / gespeichert; Fehler; Pufferverluste | 47 / 47; 0; 0 | 46 / 46; 0; 0 |
| Helligkeit (Grauwert je Bild min / Median / max) | 141,5 / 141,6 / 145,8 | 143,4 / 143,5 / 143,6 |
| bitgleich / schwarz / beschädigt | 0 / 0 / 0 | 0 / 0 / 0 |
| ausgehandelte USB-Bandbreite | 768 B/Mikroframe | 512 B/Mikroframe |
| PNG-Speicherzeit Mittel / max; Pufferspitze | 82,8 / 85,1 ms; 10/60 | 29,8 / 32,3 ms; 1/60 |

**Ergebnis:**
- **A4 liefert auch bei Licht und auch bei 640×480 genau ≈ 15 fps**, regelmäßig im Abstand von ≈ 64 ms.
- Die Bildrate hängt damit nicht von Auflösung, Datenmenge oder ausgehandelter Bandbreite ab.
- Formatunterschiede gibt es keine: Beide Aufnahmen melden MJPG.
- **Hinweise auf Belichtungsautomatik:**
  - Die mittlere Helligkeit liegt mit ≈ 141–146 stabil im mittleren Bereich, ohne übersteuerte Bereiche. Das passt zu einer Automatik, die die Helligkeit regelt. Ob sie dafür die Belichtung verlängert, ist nicht messbar (§8).
  - Bei 1280×720 ist das erste Bild um ≈ 4 Graustufen heller als die folgenden (Einschwingen) [Schluss].
  - Die frühere Schwankung von 112–134 trat nicht mehr auf.

## 7. Neuer Befund: streifenförmig beschädigte Bilder
- **Erkennung:**
  - Vergleich jedes Bildes mit dem pixelweisen Median der Sitzung (statische Szene) in 45 waagerechten Streifen.
  - Ein Bild ist markiert, wenn in mindestens einem Streifen die Farbkanäle im Mittel um mehr als 8 Graustufen abweichen.
  - Der Schwellenwert ist ein **Diagnosewert, nicht validiert**.
  - Stichproben wurden **visuell bestätigt**: Ab einer Bildzeile bis zum unteren Rand ist das Bild magenta oder violett verfärbt, die Struktur bleibt erkennbar.
- **Alle vorhandenen Aufnahmen** (nur lesend ausgewertet):

  | Sitzung | Kamera / Modus | beschädigt |
  |---|---|---|
  | `20261019T154858Z-fc662f2c` (M1a, alte DSHOW-Reihenfolge) | M1a-Kamera Index 0, tatsächlich YUY2 | 3 von 10 |
  | `20261019T160943Z-970d3696` (**M1a-Referenz §17.4**) | M1a-Kamera Index 0, MJPG 720p | **3 von 88** (37, 42, 81) |
  | `20261019T214745Z-e04e1d92` | P9, MJPG 720p | 2 von 87 (62, 74) |
  | `20261019T215313Z-c1050db0` | P6, YUY2 640×480 | 6 von 16 |
  | `20261019T215354Z-f2756a90` | P6, MJPG 720p | 11 von 27 |
  | alle A4-Sitzungen (4), P6 17:38 und 21:48 UTC, MSMF-Sitzungen (2), `165333Z` | – | 0 |

- **Zeitliche Kopplung (nachgewiesen in den P9- bzw. M1a-Aufnahmen):** In allen 5 Fällen folgt auf ein beschädigtes Bild **unmittelbar eine Lücke** von 64–112 ms statt 32 ms. Danach fehlen also ein oder mehrere Bilder.
- Damit gibt es **Bildverluste vor `VideoCapture.read()`**, die der Recorder nicht zählen kann. Lesefehler und `buffer_full` bleiben 0.
- **Plausible Erklärung [Schluss, nicht nachgewiesen]:**
  - Unvollständig übertragene oder in der Kamera beschädigte Bilder.
  - Bei MJPG verschiebt ein Fehler in den differenziell kodierten Farb-Gleichanteilen alle folgenden Blöcke farblich.
  - Bei YUY2 vertauscht ein Byteversatz Helligkeits- und Farbwerte.
  - Beides erzeugt eine Verfärbung „ab Zeile X bis unten“.
- **Ungeklärt:**
  - ob USB-Übertragung, Kamera-Firmware oder Treiber die Ursache ist,
  - warum A4 nie betroffen war,
  - warum P6 nur in Phase B betroffen war.
- **Bedeutung:**
  - Solche Bilder würden ohne Prüfung in die Erkennung gelangen (R-35).
  - Die Integrität der **gespeicherten** Dateien ist davon nicht betroffen: Prüfsumme und Replay sind korrekt. Betroffen ist der **Bildinhalt**, den die Kamera bzw. das Backend geliefert hat.

## 8. Belichtung und Verstärkung (nur ausgelesen)
Alle drei Kameras lieferten **identische** Werte, ohne Stream gelesen:

| Eigenschaft | Wert | Bereich / Standard |
|---|---|---|
| Exposure (DirectShow, log₂ Sekunden) | **−6, Automatik** (≈ 15,6 ms) | −14 … 0, Standard −6, Auto/Manuell möglich |
| **Auto-Exposure Priority** (`KSPROPERTY_CAMERACONTROL_AUTO_EXPOSURE_PRIORITY`) | **1** | – |
| Gain | 64, Flag „manuell“ | 1 … 128, Standard 64 |
| Brightness / Contrast / Saturation / Sharpness / Gamma | 0 / 40 / 64 / 50 / 300 | jeweils Standard |
| White Balance | 4600 K, Automatik | 2800 … 6500 |
| Backlight Compensation | 0 | 0 … 2 |
| **Power Line Frequency** | **2 (60 Hz)** | 0 … 2, **Standard 1 (50 Hz)** |

**Grenzen:**
- Während Aufnahme A von P6 wurden die Werte alle 250 ms gelesen. Exposure blieb −6, Gain blieb 64.
- Die gelesenen Werte bilden also **nicht** nachweisbar die aktuelle Belichtungsautomatik ab. Es sind entweder zwischengespeicherte Treiberwerte, oder die Firmware meldet die automatisch gewählte Belichtung nicht zurück.
- Eine echte Belichtungszeit je Bild war mit den vorhandenen Mitteln nicht messbar.
- Bei aktiver AE-Priorität sind ≈ 15,6 ms nicht mit den gemessenen ≈ 64-ms-Abständen vereinbar. Auch das spricht gegen Live-Werte [Schluss].

## 9. Bewertung: Belichtung als Erklärung
**A. Nachgewiesen** (Haupt-PC, aktuelle Belegung):
1. Die praktisch schwarzen P6-Bilder sind bei Raumlicht in vier Aufnahmen und zwei Modi **nicht reproduzierbar**.
2. A4 und P6 liefern bei 1280×720/MJPG auch bei Raumlicht ≈ 15 fps:
   - A4 dreimal, P6 einmal regelmäßig.
   - A4 auch bei 640×480/MJPG.
   - P9 liefert ≈ 28,4 fps.
3. Die Firmware bietet MJPG 1280×720 und 640×480 **nur mit 30 fps** an. 15 fps sind kein ausgehandelter Modus, die Kamera liefert sie selbst.
4. Auto-Exposure Priority steht bei allen drei Kameras auf **1**. Laut UVC-Spezifikation darf die Kamera dann die Bildrate zugunsten der Belichtung dynamisch senken.
5. Power Line Frequency steht bei allen drei auf 60 Hz statt auf dem Gerätestandard 50 Hz. Wer den Wert gesetzt hat, ist unbekannt.
6. Streifenförmig beschädigte Bilder kommen vor und werden als `ok` gespeichert (§7). Bei P9 folgen darauf jeweils fehlende Bilder.

**B. Plausible Erklärungen** (nicht nachgewiesen):
1. **≈ 15 fps durch Belichtungsautomatik mit AE-Priorität:**
   - Bei für die Automatik zu wenig Licht verlängert die Kamera die Belichtung über 33 ms. Damit halbiert sich die Bildrate auf genau zwei Perioden (≈ 64–67 ms).
   - **Dafür sprechen:** die sehr gleichmäßigen 64-ms-Abstände; die Unabhängigkeit von Auflösung und Bandbreite (A4: 720p und 480p gleich); die aktive AE-Priorität; P9 sieht eine hellere, teils übersteuerte Szene (6 % der Pixel ≥ 250, weiße Wand) und erreicht ≈ 29 fps.
   - Das Raumlicht reicht für die Szenen von A4 und P6 offenbar weiterhin nicht für ≤ 33 ms Belichtung [Annahme].
   - **Nachweis nur durch Verändern einer Einstellung möglich:** AE-Priorität 0 oder feste Belichtung. Das ist eine Schreiboperation und nicht freigegeben.
2. **P6 fast schwarz um 17:38 UTC:** Es kam fast kein Licht am Sensor an, etwa durch Dunkelheit, Abdeckung oder Ausrichtung auf einen unbeleuchteten Bereich. Die verstärkten Bilder enthalten keine Szenenstruktur.
3. **Helligkeitsschwankung bei A4 (früher):**
   - Möglich ist Flimmern einer Lichtquelle in Kombination mit der Flimmerunterdrückung von 60 Hz, sofern das Stromnetz 50 Hz hat [Annahme zum Netz].
   - Möglich ist auch das Nachregeln der Automatik.
   - Bei der jetzigen Beleuchtung ist die Schwankung nicht aufgetreten.
4. Sensorrauschen ist bei allen Kameras vorhanden: 96 % der Pixel ändern sich zwischen Folgebildern, im Mittel um ≈ 4 Graustufen. Es ist bei Licht ähnlich wie bei den früheren Aufnahmen.

**C. Ungeklärt:**
1. Warum P6 in Phase B unregelmäßig lieferte (4,9 bzw. 8,5 fps, Lücken bis 400 ms) und viele beschädigte Bilder hatte, fünf Minuten nach einer sauberen 15-fps-Aufnahme. Auch ein Einfluss der Eigenschaftsabfragen ist nicht ausgeschlossen (E-6).
2. Die Ursache der beschädigten Bilder und warum A4 nie betroffen war (E-5).
3. Ob der Unterschied P9 ↔ A4/P6 an der Kamera, der Szene oder dem Anschluss liegt. Klären lässt sich das nur mit einem Tauschtest (nicht freigegeben).
4. Ob die ausgelesenen Belichtungswerte Live-Werte sind (§8).

**Gekennzeichnet als „nicht mehr reproduzierbar“:** O-26 (P6 schwarz) und die frühere Helligkeitsschwankung von A4. Die Dokumentation in [`02-einzeltests-a4-p6.md`](02-einzeltests-a4-p6.md) bleibt unverändert erhalten.

## 10. Datenintegrität aller neuen Aufnahmen
| Sitzung | `info` | `verify` | `replay` |
|---|---|---|---|
| `20261019T214745Z-e04e1d92` (P9) | Exit 0 | Exit 0: 87 Frames, 87 dekodiert, Prüfsumme stimmt | Exit 0: 87 wiedergegeben, Zeitstempel nicht fallend, Bildnummern lückenlos, **Prüfsumme identisch** |
| `20261019T214807Z-c06d58cc` (A4) | Exit 0 | Exit 0: 47/47 | Exit 0, Prüfsumme identisch |
| `20261019T214823Z-fff15c69` (P6) | Exit 0 | Exit 0: 47/47 | Exit 0, Prüfsumme identisch |
| `20261019T215313Z-c1050db0` (P6 Standard) | Exit 0, gemeldet YUY2, fps – | Exit 0: 16/16 | Exit 0, Prüfsumme identisch |
| `20261019T215354Z-f2756a90` (P6 MJPG) | Exit 0 | Exit 0: 27/27 | Exit 0, Prüfsumme identisch |
| `20261019T215620Z-0116f04f` (A4 720p) | Exit 0 | Exit 0: 47/47 | Exit 0, Prüfsumme identisch |
| `20261019T215637Z-5e09b668` (A4 480p) | Exit 0 | Exit 0: 46/46 | Exit 0, Prüfsumme identisch |

Alle Sitzungen haben Format v1, Status `complete` und Stopgrund `duration`. Phase B und C sind mit dem Zweck `diagnostic` gekennzeichnet.

## 11. Offene Fragen (Fortschreibung von [`02-…`](02-einzeltests-a4-p6.md) §7)
| Nr. | Frage | Stand | möglicher Nachweis (je Freigabe) |
|---|---|---|---|
| E-1 | P6 praktisch schwarz | **nicht reproduzierbar** bei Licht; Dunkelheit oder Abdeckung plausibel | bei erneutem Auftreten sofort Szene prüfen |
| E-2 | A4/P6 nur ≈ 15 fps | **bei Licht reproduziert**; AE-Priorität plausibel | AE-Priorität kurz auf 0 bzw. feste Belichtung (Schreibzugriff, Freigabe nötig, danach zurücksetzen); mehr Licht auf die Szene; Tauschtest |
| E-3 | gleiche Modi je Kamera? | **beantwortet:** Deskriptoren identisch, MJPG nur 30 fps (außer 800×600) | – |
| E-4 | schwankende Belichtung | bei Licht nicht aufgetreten; Power Line Frequency 60 Hz auffällig (E-8) | K5 |
| **E-5** | Ursache der streifenförmig beschädigten Bilder mit folgender Lücke (P9, M1a-Kamera, P6); warum nie bei A4? | neu | Aufnahmen über längere Zeit je Port; nach dem Neustart erneut messen; Tauschtest; Dell |
| **E-6** | P6 in Phase B unregelmäßig (4,9 / 8,5 fps) und mit Beschädigungen. Kameraeigenschaft, Zustand nach Abfragen oder Zufall? | neu | **nach dem Neustart** P6 mit 1280×720/MJPG ohne vorherige Eigenschaftsabfrage wiederholen |
| **E-7** | Sind die gelesenen Belichtungswerte Live-Werte? | neu, eher nein (§8) | andere Lesewege (MSMF-Erweiterungen) prüfen; niedrige Priorität |
| **E-8** | Power Line Frequency 60 Hz statt 50 Hz. Wer setzt das, und wirkt es auf Flimmern und Belichtung? | neu | nur lesen; Ändern erst nach Freigabe |

## 12. Grenzen dieses Stands
- **Nur Haupt-PC**, nur diese Steckbelegung, nur Einzelbetrieb, nur kurze Aufnahmen (≤ 3 s). Daraus folgt nichts für den Dell (R-26).
- Die Szenen sind keine Dartscheibe. Die Kameras sind nicht montiert, und die Szenen unterscheiden sich je Kamera.
- Lichtverhältnisse wurden nicht gemessen. Grundlage sind nur die Nutzerangaben „möglicherweise aus“ und „an“.
