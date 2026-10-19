# M1b Vorphase: Einzeltests der Kameras an A4 und P6 (Windows-Haupt-PC)

**Stand:** 19.10.2026 · **Status:** durchgeführt. Bei P6 gibt es einen **unerwarteten Befund**, deshalb wurde vor weiteren Tests Rücksprache verlangt. **Nicht abgenommen; M1b ist nicht abgeschlossen.**

> **Nachtrag 19.10.2026 (Neubewertung in [`03-wiederholung-licht-modi-belichtung.md`](03-wiederholung-licht-modi-belichtung.md)):**
> - **Bedingungen:** Laut Nutzer war die Raumbeleuchtung bei diesen Aufnahmen **möglicherweise ausgeschaltet**.
> - **P6 schwarz:** Bei eingeschaltetem Licht war das nicht mehr reproduzierbar (E-1).
> - **≈ 15 fps bei A4 und P6:** bei Licht reproduziert (E-2), Belichtungsautomatik mit AE-Priorität plausibel.
> - **Helligkeitsschwankung bei A4:** nicht wieder aufgetreten.
> - Die Inhalte unten bleiben als Protokoll unverändert.

**Freigabe:** Nutzerfreigabe vom 19.10.2026: je eine Aufnahme von höchstens 3 s, nacheinander, ohne Umstecken, ohne Neustart, ohne Hub.

**Rechner und Software:** Windows-Haupt-PC (i7-8700K), **nicht der Dell**. Python 3.13.16, OpenCV 4.14.0. Commit `856ecc1` + nicht committete Dokumentation aus Schritt 1 (`git: dirty` in den Sitzungen). Produktionscode und Format v1 unverändert.

**Kurznamen der Anschlüsse:** P9, P6 und A4 wie in [`01-kameraidentifikation-haupt-pc.md`](01-kameraidentifikation-haupt-pc.md).

## 1. Ablauf
1. **Zuordnung unmittelbar vor jeder Aufnahme geprüft:**
   - Die DirectShow-Geräteliste war unverändert: 0 = P9, 1 = A4, 2 = P6, 3 = OBS.
   - Alle drei Kamera-Instanzen waren vorhanden, Status OK.
2. **Aufnahme mit dem bestehenden Recorder** (ohne Umleitung der Ausgabe):
   ```powershell
   # aus vision\, $env:PYTHONPATH = "src", $env:LOCALDARTS_DATA_DIR = Join-Path $HOME "LocalDartsData"
   .venv\Scripts\python.exe -m localdarts_vision record -c cam_a=1 --duration 3 --backend dshow --notes "M1b Einzeltest A4 …"
   .venv\Scripts\python.exe -m localdarts_vision record -c cam_a=2 --duration 3 --backend dshow --notes "M1b Einzeltest P6 …"
   ```
   Standardwerte: 1280×720, 30 fps, MJPG, PNG-Stufe 3, Puffer 60, Prüfsumme an. Die logische ID ist jeweils `cam_a`; Port und Instanz stehen in der Notiz.
3. **Unabhängige Gegenprobe während der Aufnahme:**
   - Ein zweiter Prozess fragte die Pipe-Zahl aller drei Ports alle 50 ms über den Hub-Treiber ab (nur lesend, öffnet keine Kamera).
   - **A4-Aufnahme:** Nur Port A4 wechselte in den Streamingzustand.
   - **P6-Aufnahme:** Nur P6 wechselte.
   - P9 und die jeweils andere Kamera blieben unverändert bei 1 Pipe.
   - **Damit wurde die richtige Kamera aufgenommen, keine zweite Kamera geöffnet und die OBS Virtual Camera nicht verwendet.**
   - Beim Öffnen unter DSHOW wechselte der Port viermal zwischen 0, 1 und 2 Pipes. Das passt dazu, dass DSHOW beim Setzen der Eigenschaften neu aushandelt [Schluss].
4. **Auswertung:**
   - `info`, `verify`, `replay` für beide Sitzungen.
   - Zusätzlich ein eigenes Skript außerhalb des Repositorys (nur lesend): Bildabstände, bitgleiche Folgebilder (SHA-256 der Pixel), Schwarzbilder (alle Pixel 0), fast schwarze Bilder (Mittelwert < 5), Helligkeit, Unterschiede zwischen Folgebildern.
   - Zum Vergleich wurde die P9-Aufnahme aus M1a §17.4 (`20261019T160943Z-970d3696`) mit demselben Skript ausgewertet.

Die Aufnahmen liegen in `%USERPROFILE%\LocalDartsData`, außerhalb des Repositorys.

## 2. Ergebnisse
| | **A4** `20261019T173714Z-9edfd203` | **P6** `20261019T173816Z-2d64ac7c` | Vergleich **P9** (M1a §17.4) |
|---|---|---|---|
| Windows-Instanz (Kamera) | `USB\VID_0BDA&PID_5844&MI_00\7&785EAF9&0&0000` | `…&MI_00\6&1715945&0&0000` | `…&MI_00\6&3906C1B3&0&0000` |
| USB-Anschlussort | `PCIROOT(0)#PCI(1C04)#PCI(0000)#USBROOT(0)#USB(4)` (ASMedia) | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(6)` (Intel) | `…#PCI(1400)#USBROOT(0)#USB(9)` (Intel) |
| OpenCV-Index (DSHOW) | 1 | 2 | 0 |
| angefordert | 1280×720, 30 fps, MJPG | 1280×720, 30 fps, MJPG | dito |
| `set()` akzeptiert | width, height, fps, fourcc: alle `True` | alle `True` | alle `True` |
| gemeldet | 1280×720, 30 fps, **MJPG** | 1280×720, 30 fps, **MJPG** | 1280×720, 30 fps, MJPG |
| tatsächliche Bildgröße | 1280×720, 3 Kanäle | 1280×720, 3 Kanäle | 1280×720, 3 Kanäle |
| **gemessener Takt** | **15,10 fps** | **15,15 fps** | 28,88 fps |
| Bildabstände min / Median / Mittel / max | 39,3 / 64,0 / 66,2 / 80,2 ms | 27,2 / 64,0 / 66,0 / 80,1 ms | 20,5 / 32,0 / 34,6 / 79,5 ms |
| Abstände in 10-ms-Klassen | 30–40: 1 · 60–70: 37 · 70–80: 3 · 80–90: 5 | 20–30: 1 · 50–60: 3 · 60–70: 30 · 70–80: 6 · 80–90: 6 | überwiegend 30–40 |
| gelesene Frames (`read_attempts`) | 47 | 47 | 88 |
| gespeicherte Frames | 47 (47 ok) | 47 (47 ok) | 88 |
| Lesefehler / ungültig | 0 / 0 | 0 / 0 | 0 / 0 |
| Pufferverluste (`buffer_full`) | 0 | 0 | 0 |
| Schwarzbilder (alle Pixel 0) | 0 | 0 | 0 |
| **fast schwarze Bilder** (Mittel < 5) | 0 | **47 von 47** | 0 |
| Helligkeit (Mittel je Bild) | 111,7 … 134,0 (schwankend) | **0,8 … 1,5** (Graustufen-Maximum 1–3) | 118,7 … 127,6 |
| bitgleiche Folgebilder | 0 | 0 | 0 |
| verschiedene Bilder | 47 (≈ 15,1/s) | 47 (≈ 15,2/s) | 88 (≈ 28,9/s) |
| Folgebilder: mittlere Differenz / geänderte Pixel | 3,2–7,0 / 95–99 % | 0,2–0,6 / 22–50 % | 3,0–5,0 / 91–96 % |
| **PNG-Speicherzeit** je Bild Mittel / max | 74,0 / 81,2 ms | 25,9 / 32,7 ms ¹ | 68,8 / 71,2 ms |
| PNG-Größe Mittel / Sitzung | 0,52 MB / 24,4 MB | 0,02 MB / 1,0 MB ¹ | 0,50 MB / 43,6 MB |
| **max. Pufferauslastung** | 5/60 | 1/60 | 44/60 |
| Status / Stopgrund | `complete` / `duration` | `complete` / `duration` | `complete` / `duration` |
| Freigabe | `released: true`, `reader_stuck: false` | dito | dito |

¹ Nicht repräsentativ: Fast schwarze Bilder lassen sich fast beliebig komprimieren.

### 2.1 A4
- MJPG ist gemeldet. Die Aufnahme liefert 1280×720 mit gleichmäßig ≈ 15 Bildern/s. 45 von 46 Abständen liegen bei 60–80 ms, also etwa zwei Perioden von 30 fps.
- Es gibt keine Wiederholungen, keine Schwarzbilder und keine erkannten Verluste.
- **Die Helligkeit schwankt bei unbewegter Szene zwischen 112 und 134.** Das passt zu einer arbeitenden Belichtungsautomatik [Schluss, nicht geprüft].
- Ob MJPG tatsächlich aktiv ist, ist nur über die Meldung des Treibers belegt. Bei P9 sprach zusätzlich der Takt von ≈ 29 fps für MJPG, weil YUY2 bei 1280×720 dort nur ≈ 5–6 fps schaffte. Bei 15 fps fällt dieses Zusatzargument weg. Der MJPG-Status von A4 ist deshalb **gemeldet, aber schwächer belegt** als bei P9.

### 2.2 P6 – unerwarteter Befund
- MJPG ist gemeldet. Die Aufnahme liefert 1280×720 mit ≈ 15 Bildern/s, wie bei A4.
- **Alle 47 Bilder sind praktisch schwarz:** mittlere Helligkeit 0,8–1,5, Graustufen-Maximum 1–3, Standardabweichung ≈ 0,4. Es ist kein Szeneninhalt erkennbar.
- Das sind **keine** Schwarzbilder im Sinne von „alle Pixel 0“ (R-35). Die Folgebilder unterscheiden sich minimal (Rauschen) und sind nicht bitgleich.
- Die Kamera liefert also echte, aber fast dunkle Bilder, und der Recorder speichert sie korrekt als `ok`. Bildinhalte werden bewusst nicht geprüft (M1a §18.3 Nr. 8).
- **Widerspruch zur Identifikation (Schritt 1):** Dieselbe Kamera lieferte dort im Standardmodus (640×480, YUY2) Bilder mit Helligkeit ≈ 138–144.
- Mögliche Ursachen, **keine davon geprüft:**
  - Fehlverhalten der Kamera oder Firmware im Modus MJPG/1280×720,
  - Belichtungsautomatik bzw. Belichtungs- oder Verstärkungswerte aus einer früheren Sitzung,
  - Szene oder Objektiv zwischen den Tests verändert (z. B. Licht, Abdeckung),
  - Fehler bei der MJPG-Dekodierung.
- Laut Arbeitsgrenze („bei unerwarteten Problemen erst Rücksprache“) wurden **keine weiteren Diagnoseaufnahmen** gemacht.

## 3. Verluste und Wiederholungen getrennt
- **Nachgewiesene Frame-Verluste: keine.** Lesefehler 0, ungültig 0, Puffer voll 0, die Indizes sind lückenlos, und `verify`/`replay` sind fehlerfrei.
- **Bitgleiche Folgebilder: keine** bei A4, P6 und P9 (DSHOW). Die bekannten Wiederholungen traten nur unter MSMF auf (O-22).
- **Niedrige Bildrate ≠ nachgewiesener Verlust:**
  - A4 und P6 liefern gleichmäßig ≈ 15 Bilder/s statt 30.
  - Wäre das ein zufälliger Verlust in USB, Treiber oder Backend, müssten die Abstände unregelmäßig sein (Mischung aus 33 und 67 ms). Sie liegen aber fast alle bei ≈ 64 ms.
  - Das spricht dafür, dass die Kamera selbst nur ≈ 15 Bilder/s ausgibt, z. B. durch die Belichtungsautomatik bei weniger Licht [Schluss, nicht nachgewiesen].
  - Ein Verlust vor `VideoCapture.read()` lässt sich mit diesen Daten nicht ausschließen.

## 4. Datenintegrität
| | A4 | P6 |
|---|---|---|
| `info` | Exit 0; Format v1, `complete`, Uhr `perf_counter_ns` (QueryPerformanceCounter, 100 ns), git `856ecc1 (dirty)`; angefordert/gemeldet/gespeichert getrennt; Zähler passen zum Index | Exit 0, dito |
| `verify` | Exit 0: „47 Frames (47 ok, 0 fehlend), 47 Bilder dekodiert, Prüfsumme stimmt“, Format v1 vollständig lesbar | Exit 0, dito |
| `replay` | Exit 0: 47 wiedergegeben, Zeitstempel nicht fallend, Bildnummern lückenlos, **Prüfsumme identisch** | Exit 0, dito, **Prüfsumme identisch** |

Das belegt die Integrität der gespeicherten Daten. Es belegt **nicht**, dass die Erfassung verlustfrei war, und **nicht**, dass der Bildinhalt brauchbar ist (P6).

## 5. PNG-Speicherung
- **A4:** 74,0 ms je Bild, also ≈ 13,5 Bilder/s bei ≈ 15,1 Bildern/s Zufluss.
  - Der Puffer wächst um ≈ 1,6 Bilder/s. Nach 3 s lag die Spitze bei 5, das passt.
  - Rechnerisch ist er nach ≈ 37 s voll; danach entstehen sichtbar gezählte `buffer_full`-Verluste. Das ist eine Rechnung, nicht gemessen.
  - Der Engpass ist damit kleiner als bei P9 (30 fps), besteht aber weiter (O-20, R-24).
- **P6:** 25,9 ms je Bild, wegen der fast schwarzen Bilder ohne Aussagekraft.
- Für drei Kameras zusammen und für den Dell gibt es weiterhin keine Messung.

## 6. Unterschiede zur Kamera an P9
| Merkmal | P9 | A4 | P6 |
|---|---|---|---|
| Takt bei angefordertem 1280×720/30/MJPG | ≈ 29 fps | **≈ 15 fps** | **≈ 15 fps** |
| Bildinhalt | normal | normal, Helligkeit schwankend | **praktisch schwarz** |
| Controller | Intel | ASMedia | Intel |

- Weil A4 (ASMedia) und P6 (Intel) beide ≈ 15 fps liefern, ist der **Controller als alleinige Ursache unwahrscheinlich** [Schluss]. Wahrscheinlicher sind Kamera, Firmware, Belichtung oder Szene.
- Welche **physische** Kamera an welchem Port steckt, ist wegen der identischen Seriennummern nicht über Windows feststellbar (Schritt 1, §4). Ob die Unterschiede an der Kamera oder am Anschluss hängen, lässt sich nur durch Umstecken klären (nicht freigegeben).

## 7. Offene Hardwarefragen
| Nr. | Frage | möglicher Nachweis (je Freigabe) |
|---|---|---|
| E-1 | Warum liefert P6 bei MJPG 1280×720 praktisch schwarze Bilder? | P6 kurz im Standardmodus und im MJPG-Modus wiederholen; Sichtprüfung der Szene/des Objektivs durch den Nutzer; Belichtungs- und Verstärkungseigenschaften nur **lesen** (`CAP_PROP_EXPOSURE`, `CAP_PROP_AUTO_EXPOSURE`, `CAP_PROP_GAIN`) |
| E-2 | Warum liefern A4 und P6 nur ≈ 15 statt ≈ 29 Bilder/s? Belichtungsautomatik bei weniger Licht, Kameraeigenschaft oder Verlust vor OpenCV? | Belichtungs- und Lichtbedingungen vergleichen; Kamera an P9 und P6 vertauschen (Umstecken, nicht freigegeben); später K5 (Belichtung fixierbar?) |
| E-3 | Unterstützt jede OV9732 dieselben MJPG-Modi (auch niedrigere FPS)? | Modusliste je Kamera aus dem UVC-Konfigurationsdeskriptor. Der Deskriptor ist bei allen drei identisch (Schritt 1, §4); die Auswertung der Formate steht aus |
| E-4 | Schwankende Belichtung bei A4 und P9 (Helligkeit ± 10 %) | K5 |

## 8. Nächster sinnvoller M1b-Test (Vorschlag, Freigabe nötig)
1. **E-1 eingrenzen, ohne Umstecken:**
   - Der Nutzer prüft kurz Szene und Objektiv von P6.
   - Danach je eine Aufnahme von 2–3 s mit P6, erst im Standardmodus und dann mit MJPG/1280×720.
   - Belichtungs- und Verstärkungswerte vor und nach der Aufnahme nur lesen. Es wird nichts verstellt.
2. **Modusliste aus dem Konfigurationsdeskriptor** auslesen (nur lesend, keine Kamera öffnen). Damit lässt sich klären, welche MJPG-Auflösungen und Bildraten die OV9732 anbieten (O-21, E-3).
3. Danach, mit Zustimmung: Umsteck- und Tauschtest (Schritt 1, I-3), um Kamera- und Anschlusseinflüsse zu trennen (E-2).
