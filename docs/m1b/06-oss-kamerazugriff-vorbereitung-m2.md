# Vorbereitung M2: Kamerazugriff in ThrowVision und AIDarts (Codeprüfung)

**Stand:** 20.10.2026 · **Status:** Vorbereitung. **M2 ist nicht begonnen.** Nichts installiert, nichts ausgeführt, nichts übernommen.

**Grundlage:** Lesende Prüfung des Quellcodes an den in M0 festgehaltenen Commits. Die Klone liegen in `%USERPROFILE%\LocalDartsDiag\oss\`, außerhalb des Repositorys, Hooks deaktiviert, Blobs über 1 MB nicht geladen (keine Modellgewichte).
- ThrowVision `02ec1c658b5f0456a75e8e63c0e3b838ad9e8b28`
- AIDarts `9dad0d9136e340055069aab400fcd50f9f1836a4`

**dart-vader-detection** war nicht Bestandteil der M0-Untersuchung (kein Eintrag in `docs/`) und wurde deshalb nicht geprüft.

**Kennzeichnung:**
- **[Code]** im Quellcode nachgewiesen,
- **[Doku]** nur in README/Dokumentation,
- **[offen]** nicht verifiziert.

## 1. ThrowVision (MIT, bevorzugte M2-Baseline)
| Thema | Befund | Beleg |
|---|---|---|
| Kamera-API | OpenCV `VideoCapture`, Backends **DSHOW, dann MSMF** (Windows); kein V4L2 | [Code] `detector.py` Z. 48, 351 |
| Format | **MJPG wird angefordert, aber vor Breite, Höhe und FPS gesetzt**: im `open()`-Parameterblock (`_try_open_atomic`) und ersatzweise sequenziell per `set()` (`_try_open_sequential`) | [Code] `detector.py` Z. 269–274, 308–311 |
| **Risiko** | Genau diese Reihenfolge führte in M1a unter DSHOW unbemerkt zu **YUY2** mit 2–6 fps (R-34). Ob der Parameterblock beim Öffnen anders wirkt, ist **[offen]** und in M2 zu messen | M1a §17, R-34 |
| Modusprüfung | Gilt als „geöffnet“, sobald 1 von 5 Testbildern gelesen wird. Größe, FPS und FourCC werden danach nur **gemeldet und protokolliert**, nicht verifiziert. Kommentar: „accepts YUY2 at full fps too“ | [Code] `detector.py` Z. 284–289, 328–389 |
| Auflösung | Standard **1920×1080** (größer als die 1280×720 der OV9732); Leiter darunter 848×480 … 320×240. **1280×720 steht nicht in der Leiter**, nur als einstellbare Konfiguration. Bilder werden auf die Konfigurationsauflösung **skaliert** (`cv2.resize`) | [Code] `config.py` Z. 53–59, 67; `detector.py` Z. 424–426 |
| FPS | Angefordert 30, Rückfall 10 und 5. Als Kamera-FPS wird **`CAP_PROP_FPS` (gemeldet)** angezeigt und verwendet, nicht gemessen | [Code] `detector.py` Z. 347, 370, 377; `server.py` Z. 3961 |
| Öffnen | Kameras **nacheinander** öffnen (0,5 s Pause), danach Lesethreads starten; Kommentar „claiming USB bandwidth“. Der Stream läuft aber schon ab dem Öffnen (Testbilder), danach also mit drei gleichzeitigen Streams | [Code] `server.py` Z. 2193–2220 |
| Hintergrundthreads | Je Kamera ein Daemon-Thread mit `cap.read()` in Endlosschleife | [Code] `detector.py` Z. 66–103 |
| Pufferung, alte Frames | **Kein Puffer, nur das neueste Bild** (wird überschrieben). Ältere Bilder gehen verloren. Neue Bilder erkennt `step()` an der Objektidentität (`id(frame)`) und verarbeitet jedes neue Bild höchstens einmal | [Code] `detector.py` Z. 85–94, 646–653 |
| Verarbeitung | Im RAM: Größe anpassen → Linsenentzerrung → Homographie-Warp → Bewegungsbild in ¼ Boardgröße; MOG2-Hintergrundmodell | [Code] `detector.py` Z. 405–457, 676–682 |
| Bewegungs- und Stabilitätslogik | **vorhanden:** Zustände `WAIT/STABLE/DART/HAND/TAKEOUT`, Stabilität über **Anzahl** stabiler Frames (`stable_frames`, Standard 10), Hand-Hysterese 4 Frames, Cooldown 15 Frames, Settle 7 Frames | [Code] `detector.py` Z. 110–116, 165–202; `config.py` Z. 82–85 |
| Folge der Frame-Zählung | Die Zeitkonstanten hängen von den **tatsächlichen** Kamera-FPS ab: 10 Frames ≈ 333 ms bei 30 fps, ≈ 667 ms bei 15 fps. Die AE-bedingte Halbierung der Bildrate (§3 in [`05-…`](05-vergleich-gleiche-szene-bildfehler.md)) verändert also das Zeitverhalten [Schluss] | – |
| Fehlerbehandlung | Nach 150 Lesefehlern in Folge „inaktiv“, Wiederaufnahme bei Erfolg. **Keine** Prüfung des Bildinhalts: Beschädigte Bilder (O-28) gelangen in die Erkennung | [Code] `detector.py` Z. 655–673 |
| Kamera-Probe | `/api/cameras/probe` öffnet alle Kameras **gleichzeitig in Threads** (DSHOW). `/api/cameras/resolutions` setzt bei laufender Kamera Breite und Höhe **ohne erneutes FourCC**, was nach R-34 einen Formatwechsel auslösen kann. Laut Kommentar führt ein zweites gleichzeitiges `VideoCapture` zu einem Heap-Fehler (`0xC0000374`) | [Code] `server.py` Z. 660–720, 736–780 |
| dauerhafte Speicherung | Keine Daueraufnahme. Einzelbilder (JPEG) je Dart und Turn-Ende für den Match-Review unter `data/match_reviews/…`; Debug-Screenshots auf Anforderung (JPEG 95) | [Code] `match_review.py` Z. 5, 104–197; `server.py` Z. 1958–1984 |
| Hardwareempfehlung | „USB 2.0 — each camera on its own USB controller“, „1080p recommended“ | [Doku] `README.md` Z. 155–156, 174 |

**Abgleich mit M0 ([`../m0/02-repository-befunde.md`](../m0/02-repository-befunde.md) §1 C):**
- **Bestätigt:** DSHOW, dann MSMF; MJPEG bevorzugt; Leiter für Auflösung und FPS; ein Lesethread je Kamera; erst alle öffnen, dann Lesethreads starten; Standard 1920×1080 mit Skalierung; 150 Lesefehler bis „inaktiv“.
- **Präzisiert:**
  - MJPEG wird zwar angefordert, aber in der unter DSHOW problematischen Reihenfolge, und der tatsächliche Modus wird nicht geprüft.
  - „Erst alle öffnen, dann starten“ verhindert keine gleichzeitigen Streams.
  - Die angezeigten FPS sind gemeldete Werte.

## 2. AIDarts (GPL-3.0; kein Modell verfügbar)
| Thema | Befund | Beleg |
|---|---|---|
| Kamera-API Linux | `linuxpy` (V4L2 direkt), **MJPG 640×480** angefordert; JPEG-Bytes werden durchgereicht, verworfene Bilder werden **nicht** kopiert oder dekodiert | [Code] `backend/api.py` Z. 228–245 |
| Kamera-API Windows/macOS | `cv2.VideoCapture(index)` **ohne Backend-, Format-, Größen- oder FPS-Vorgabe**. Jedes Bild wird dekodiert und für den Puffer wieder als JPEG kodiert | [Code] `backend/api.py` Z. 247–263 |
| Bildrate | Software-Drossel auf **15 fps** (`_CAM_FPS`): Überzählige Bilder werden verworfen, die Kamera läuft mit ihrer eigenen Rate weiter | [Code] Z. 32–33, 242–243, 257–258 |
| Threads, Puffer | Ein Daemon-Thread je Kamera. `FrameSlot`: **nur das neueste Bild** (JPEG-Bytes + dekodiertes Array, Sequenznummer, Condition) | [Code] Z. 166–201, 206–226 |
| Ereignissteuerung | Eigener Thread alle 0,1 s: `absdiff` der entzerrten Bilder gegen eine Referenz; Mittelwert > 2,0 → Inferenz im nächsten Zyklus; erneute Prüfung alle 3 s, solange Darts stecken | [Code] Z. 28–29, 366–419 |
| Fehlerbehandlung | Bei `read()`-Fehler 50 ms warten und erneut versuchen; keine Inhaltsprüfung | [Code] Z. 252–255 |
| dauerhafte Speicherung | keine Aufnahmen; Einstellungen in `data/settings.json` | [Doku] README Z. 64 |
| **„3 × OV9732“** | Steht **nur im README**: „Developed on … with 3x OV9732 USB cameras on a USB hub“. Im Code gibt es **keinen** kameramodellspezifischen Teil (kein Treffer für OV9732, keine Modustabellen). Die Aussage ist **nicht verifiziert** und als Herstellerangabe des Autors zu werten | [Doku] `README.md` Z. 5; [Code] Suche ohne Treffer |
| USB-Hub-Aussage | „the kernel's USB scheduler handles bus arbitration“ steht nur in der Dokumentation, ohne Messwerte | [Doku] README Z. 58 |

**Abgleich mit M0 (§2 C):**
- **Bestätigt:** ein Thread je Kamera; Linux `linuxpy` mit MJPEG 640×480; Windows `cv2.VideoCapture(index)` ohne Formatvorgabe; 15 fps.
- **Präzisiert:** Die 15 fps sind eine Software-Drossel, keine Kameraeinstellung. Die OV9732-Angabe ist nur dokumentiert.
- **Folge für unsere Hardware [Schluss, nicht gemessen]:** Unter Windows würde AIDarts den Standardmodus nutzen. Bei unseren Kameras ist das unter DSHOW YUY2 640×480, mit der höchsten USB-Reservierung (3072 B/Mikroframe, [`05-…`](05-vergleich-gleiche-szene-bildfehler.md) §7).

## 3. Auswirkungen auf M2 (Vorschläge, keine Umsetzung)
1. **ThrowVision unverändert testen und den tatsächlichen Modus messen.** Je Kamera FourCC über die Bildrate prüfen (MJPG 720p ≈ 30 fps bei heller Szene, YUY2 720p nur ≤ 10 fps) und die USB-Bandbreitenstufe über den Hub-Zustand lesen. So zeigt sich, ob die FourCC-zuerst-Reihenfolge unter DSHOW zu YUY2 führt.
2. **Auflösung in ThrowVision ausdrücklich auf 1280×720 setzen.** Sonst wird mit 1920×1080 angefordert und hochskaliert.
3. **Bildrate messen, nicht melden lassen:** ThrowVision zählt Stabilität in Frames, deshalb hängt sein Zeitverhalten von Licht und Szene ab (AE-Priorität, R-38).
4. **Beschädigte Bilder (O-28) berücksichtigen:** ThrowVision prüft keine Bildinhalte. Bei M2-Tests Kamera und Port mit bekannter Fehlerneigung (derzeit P9) protokollieren.
5. **Index ↔ Kamera:** ThrowVision nutzt reine OpenCV-Indizes (`--cameras 0,1,2`). Die OBS Virtual Camera auf Index 3 und die Indexstabilität (O-25, R-36) betreffen M2 direkt.
6. **H-01 bleibt nachrangig (D-12).** ThrowVision bringt bereits eine Bewegungs- und Stabilitätslogik mit (§1); ob sie reicht, zeigt M2.
