# M1b Vorphase: Tauschtest P9 ↔ A4 – Phase A vor dem Tausch (Windows-Haupt-PC)

**Stand:** 20.10.2026, ≈ 02:30 · **Status:**
- Phase A durchgeführt.
- Umgesteckt am 20.10.2026 um ≈ 01:52; betroffen waren laut Windows die Ports **A4 und P6**, nicht P9 (§7).
- Danach portbezogene 60-s-Diagnose an P9, A4 und P6 (§8).
- **M1b ist nicht abgeschlossen.**

> **Korrektur der Kamerapositionen (Nutzerangabe 20.10.2026, nach §7):**
> - Bezeichnet wird ausschließlich nach der **physischen Lage in der Glasschale** (LINKS, MITTE, RECHTS), nicht nach Bildinhalten.
> - Bestätigte Beobachtungen des Nutzers:
>   1. Die Perspektive mit dem **Fenster oben links** gehört zur physisch **LINKEN** Kamera.
>   2. Die **Magentastreifen in der Windows-Kamera-App** zeigte die physisch **MITTLERE** Kamera, vor und nach dem Neustart.
>   3. Umgesteckt wurden die Stecker der physisch **MITTLEREN** und **RECHTEN** Kamera. Die **LINKE** wurde nicht umgesteckt.
> - **Die Zuordnung „Mitte = P9, Rechts = A4, Links = P6“ in §1–§7 war nicht gemessen.** Sie stammt aus der Nutzerangabe zu Beginn der Sitzung, und Claude Code hat sie ungeprüft übernommen.
> - Nach Beobachtung 1 ist sie für P9 falsch: P9 zeigt seit mindestens 19.10., 22:42 UTC das Fenster oben links.
> - Positionsangaben in §1–§7 sind deshalb nur als „Szene an Port X“ zu lesen. Gesichertes und Offenes stehen in §9.
> - Messwerte und Rohdaten sind unverändert.

**Ziel:** Klären, ob die magentafarbenen Bildbeschädigungen **mit der physischen Kamera wandern** oder **am Anschluss P9 bleiben** (O-28, O-30). Dazu werden nur die USB-Stecker der mittleren und der rechten Kamera getauscht. Die Kameramodule bleiben an ihrer Position.

**Rechner:** Windows-Haupt-PC (i7-8700K), **nicht der Dell**. Python 3.13.16, OpenCV 4.14.0 (`vision/.venv`), Commit `8fe1af5` mit nicht committeter M1b-Dokumentation. Kein Produktionscode, kein Format v1 geändert. Keine Kameraeinstellungen, Treiber oder Anschlüsse verändert. Systemstart weiterhin 20.10.2026, 01:13:25.

## 1. Neue Nutzerbeobachtung nach dem Neustart
- Der Nutzer hat die Windows-Kamera-App nach dem Neustart erneut geöffnet.
- Zunächst waren keine Fehler sichtbar. **Nach einiger Zeit traten erneut waagerechte lila bzw. magentafarbene Streifen auf.**
- Betroffen war laut Nutzer **dieselbe physische Kamera wie vor dem Neustart: die physisch mittlere Kamera.** *(Korrigiert: Der frühere Zusatz „weiterhin an P9“ war eine ungeprüfte Übernahme; welcher Port die mittlere Kamera trägt, ist offen, §9.)*
- **Damit ist widerlegt, dass der Neustart den Fehler dauerhaft behoben hat** ([`04-…`](04-neustart-test-vorbereitung.md) §6.5).
- Die Ursache bleibt offen: Kamera, Kabel, USB-Port, Controller, Firmware oder Treiber.
- **Art des Belegs:** visuelle Beobachtung des Nutzers in der App. Ein Screenshot wurde nicht gefunden (gesucht: Bilder, Bildschirmfotos, Desktop, Downloads, Diagnoseordner; letzte 3 h). Die App-Beobachtung ist damit ein **anderer Beleg als direkt empfangene OpenCV-Frames** (§4).
- Vor den Messungen in §4 war die Kamera-App geschlossen (kein Prozess `WindowsCamera`, kein OBS, Dienst `FrameServer` gestoppt).

## 2. USB-Ausgangszustand vor dem Tausch
`m1b_snapshot.py`, gespeichert als `%USERPROFILE%\LocalDartsDiag\m1b\vor_tausch.json`. Vergleich mit `nach_neustart.json`: **keine Unterschiede.** Die Daten nach dem Neustart bleiben unverändert erhalten.

| Position (damalige Nutzerangabe, **für P9 widerlegt**, sonst ungeprüft) | Port | Controller | LocationPath (Verbundgerät) | Verbundgerät | Kamera-Instanz (`MI_00`) | ContainerId | DSHOW |
|---|---|---|---|---|---|---|---|
| **Mitte** | P9 | Intel | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(9)` | `…\5&222E27AA&0&9` | `6&399E6B34&0&0000` | `{AFC27941-CC12-11F1-9481-7085C274F92E}` | **2** |
| **Rechts** | A4 | ASMedia | `PCIROOT(0)#PCI(1C04)#PCI(0000)#USBROOT(0)#USB(4)` | `…\YHTEK` | `6&3906C1B3&0&0000` | `{269CF862-CBD5-5ACA-89E9-145C451E1A30}` | **0** |
| **Links** | P6 | Intel | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(6)` | `…\5&222E27AA&0&6` | `6&1715945&0&0000` | `{7A96439D-CBD2-11F1-9480-7085C274F92E}` | **1** |

- Alle drei Status `OK`. OBS Virtual Camera auf DSHOW-Index 3. Alle Ports im Ruhezustand mit 1 Pipe.
- Zuordnung physische Kamera ↔ Port: Nutzerangabe. Der Bildvergleich in [`04-…`](04-neustart-test-vorbereitung.md) §6.4 belegt nur, dass **an jedem Port dieselbe Szene wie vorher** zu sehen war, nicht die Lage in der Glasschale.

## 3. `precheck.py` (externes Diagnoseskript) umgestellt
- **Vorher (v1):** feste Erwartung „0 = P9, 1 = A4, 2 = P6, 3 = OBS“ über Instanz-IDs. Bei Abweichung nur `MISMATCH` ausgegeben, **ohne Abbruch** (Exit 0). Ein Zielindex wurde ungeprüft akzeptiert.
- **Jetzt (v2, 20.10.2026):** Zuordnung über den LocationPath:
  1. DirectShow-Liste lesen,
  2. aus dem DevicePath die Kamera-Instanz entnehmen,
  3. deren LocationPath (`…#USB(n)#USBMI(0)`) mit dem LocationPath des Ports vergleichen.
- **Abbruch mit Exit 1**, wenn
  - ein Port fehlt oder mehrfach belegt ist,
  - eine Kamera nicht `OK` ist,
  - eine echte Kamera keinem bekannten Port zugeordnet werden kann.
- Aufruf `precheck.py [P9|A4|P6]` gibt den Zielindex nur bei eindeutiger Zuordnung aus. Die Kamera wird nicht geöffnet.
- Geprüft:
  - Normalfall: P9 → DSHOW 2, A4 → 0, P6 → 1; OBS als sonstiges Gerät erkannt.
  - Abbruchfall: simulierter falscher Port-Pfad ergab Exit 1 mit Fehlermeldung.
- Die alte Fassung ist als `precheck_v1_feste_indizes.py.bak` aufbewahrt. Alles liegt in `%USERPROFILE%\LocalDartsDiag\m1b\`, nicht im Repository.

## 4. In-Memory-Diagnose (60 s je Kamera)
### 4.1 Verfahren (`stripe_diag.py`, außerhalb des Repositorys)
Nur vorhandene Bibliotheken (OpenCV, numpy aus `vision/.venv`). Keine neue Abhängigkeit, kein Produktionscode.

**Ablauf:**
1. Index über `precheck.resolve()` (LocationPath) bestimmen. Ohne eindeutige Zuordnung Abbruch.
2. Kamera über DSHOW öffnen. Anfordern in derselben Reihenfolge wie im M1a-Recorder: 1280×720, dann 30 fps, dann MJPG.
3. Gemeldete Werte und das erste Bild prüfen. Bei Abweichung Abbruch.
4. Lesen und Auswerten sind getrennt:
   - Ein Lese-Thread ruft nur `read()` auf und stempelt die Zeit (`perf_counter_ns`).
   - Ein Analyse-Thread wertet aus.
   - Die Warteschlange ist auf 60 Bilder begrenzt; Analyseverluste werden gezählt.
5. **Während die Kamera offen ist, wird nichts geschrieben.**
   - Im Speicher bleiben nur markierte Bilder: höchstens 12 Ereignisse, je bis zu 3 Vorgänger und 2 Nachfolger.
   - Dazu kommt ein unauffälliges Referenzbild.
   - Gespeichert wird erst nach `release()`, als PNG.
6. Je Bild wird eine Zeile in `frames.csv` geschrieben. Dazu kommen `summary.json` und das Ausgabeverzeichnis `%USERPROFILE%\LocalDartsDiag\m1b\stripe_diag\<UTC>_<Port>\`.
7. Parallel lief `poll_pipes2.py` als Gegenprobe, um zu sehen, welcher Port streamt.

**Merkmale je Bild** (wie `corrupt2.py`, [`05-…`](05-vergleich-gleiche-szene-bildfehler.md) §4):
- **Referenz:** pixelweiser Median aus 9 früheren Bildern (jedes dritte), auf 1/4 verkleinert, in YCrCb. Vorausgesetzt ist eine statische Szene.
- **Abweichung je Streifen:** Farbe (`maxC`) und Helligkeit (`maxY`) in 45 waagerechten Streifen.
- **Startzeile:** Zeile, ab der alle Streifen bis unten abweichen (`onset`).
- **Globale Farbabweichung:** über das ganze Bild (`globalC`).
- **Farbrichtung im schlimmsten Streifen:** vorzeichenbehaftet (`dCr`, `dCb`). Magenta bedeutet: beide positiv.
- **Bildabstand davor** und **bitgleiche Folgebilder**.
- **Markierung:** bei `maxC` > 8 Graustufen. Das ist ein Diagnosewert, nicht validiert. Es werden **nicht** nur magentafarbene Pixel gezählt.

**Grenzen:**
- Ausgewertet werden **dekodierte OpenCV-Bilder**. Der MJPEG-Datenstrom vom USB wird nicht aufgezeichnet.
- Bewegung in der Szene würde ebenfalls markiert.
- Kleine Fehler ohne Farbänderung können übersehen werden.
- Bildabstände sind unter DSHOW in ≈ 16-ms-Stufen quantisiert (R-40). Abstände von 48–50 ms können daher auch ohne fehlendes Bild entstehen.

**Offline-Validierung vor dem Kameraeinsatz:**
- Ein Ersatz-Capture ohne Kamera spielte die P9-Sitzung `20261019T224236Z-a22f597e` ab.
- Das bekannte beschädigte Bild wurde erkannt: Startzeile 256, `maxC` 37,6, `dCr` +25,9, `dCb` +49,3.
- Unauffällige Bilder erreichten höchstens 1,5. Die Testausgabe liegt nicht im Diagnoseordner.

### 4.2 Ergebnisse
| | **P9** (Szene „Fenster oben links“) `20261019T234020Z_P9` | **A4** `20261019T234226Z_A4` |
|---|---|---|
| Zeit (Ortszeit) | 01:40:29–01:41:29 | 01:42:30–01:43:30 |
| DSHOW-Index (per LocationPath) | 2 (`…MI_00\6&399E6B34&0&0000`) | 0 (`…MI_00\6&3906C1B3&0&0000`) |
| Gegenprobe Hub | nur Port 9 streamte, 768 B/Mikroframe; danach wieder 1 Pipe | nur A4 streamte, 768 B; danach 1 Pipe |
| gemeldet | 1280×720, 30,00 fps, MJPG; `set()` alle `True`; erstes Bild 720×1280×3 | dito |
| analysierte Bilder | 1690 gelesen, 1677 analysiert (13 Einschwingbilder für die Referenz) | 1783 gelesen, 1770 analysiert |
| Lesefehler / Analyseverluste / bitgleiche Folgebilder | 0 / 0 / 0 | 0 / 0 / 0 |
| **gemessene FPS** | **28,16** | **29,72** |
| Bildabstände min / Median / Mittel / max | 19,1 / 32,0 / 35,5 / **143,7 ms** | 18,3 / 32,0 / 33,7 / 68,2 ms |
| **Lücken** (> 1,5 Perioden = 50 ms) | **100**, davon 47 direkt nach einem markierten Bild | **8** (50–68 ms) |
| geschätzt fehlende Bilder (Σ gerundet Lücke/33,3 − 1) | ≈ 109 | ≈ 8 (die 50-ms-Werte können auch Quantisierung sein) |
| **markierte (beschädigte) Bilder** | **48 von 1677 (2,9 %)** | **0 von 1770** |
| unauffällige Bilder: höchste Farbabweichung | 2,5 | 1,0 |
| gespeicherte Diagnosebilder | 12 Ereignisse (Bilder 49 bis 892) mit Nachbarn, 1 Referenzbild, 74 PNG | 1 Referenzbild |
| Kamera freigegeben | ja (`release()`, Hub danach 1 Pipe) | ja |

**P9, Einzelheiten:**
- **Erscheinungsbild:** Alle 48 markierten Bilder haben dieselbe Farbsignatur. Im schlimmsten Streifen liegt `dCr` bei +21,6 bis +42,8 und `dCb` bei +36,4 bis +53,9, also magenta bzw. violett.
- **Startzeile:** 46 der 48 Bilder zeigen das Muster „ab Zeile X bis unten“, mit X zwischen 16 und 704 und breit verteilt. Zwei Bilder haben keine durchgehende Startzeile, bei hoher Abweichung (Bilder 1030 und 1513).
- **Visuelle Prüfung** (Bilder 49, 264, 490 mit Nachbarn):
  - Ab der Startzeile ist das Bild magenta mit feinem Gittermuster, die Bildstruktur bleibt erkennbar.
  - Die Nachbarbilder davor und danach sind unauffällig.
  - Bei Bild 49 wirkt der Bildinhalt zusätzlich leicht versetzt. Das ist nur ein Eindruck und nicht geprüft.
- **Zeitlicher Zusammenhang:**
  - Auf 47 von 48 markierten Bildern folgt eine Lücke (Median 63,6 ms, also ein fehlendes Bild).
  - Bei unmarkierten Bildern folgt nur auf 53 von 1640 eine Lücke.
  - **53 Lücken stehen nicht direkt nach einem markierten Bild.** Dort fehlen Bilder, ohne dass ein beschädigtes Bild sichtbar wurde.
- **Verteilung über die Zeit:** Je 10 s waren es 3, 4, 4, 13, 11 und 13 markierte Bilder. In der zweiten Hälfte der Minute traten mehr auf. Ob das Zufall ist oder eine Abhängigkeit von der Laufzeit, zum Beispiel durch Erwärmung, ist **offen**.
- **Vergleich:**
  - Bisher waren an P9 9 von 341 Bildern beschädigt (≈ 2,6 %) in kurzen Aufnahmen.
  - In der 3-s-Aufnahme nach dem Neustart: 0 von 91.
  - Jetzt: 2,9 %. Die fehlerfreie Kurzaufnahme war damit **kein Zeichen einer Behebung**.

**A4:**
- Keine markierten Bilder, Farbabweichung höchstens 1,0.
- 8 Lücken von 50–68 ms, gleichmäßig verteilt, ohne Zusammenhang mit Bildfehlern.
- **Ein fehlerfreier Durchlauf von 60 s belegt nicht, dass A4 fehlerfrei ist.** Er zeigt nur einen deutlichen Unterschied zu P9 unter gleichen Bedingungen.

### 4.3 Bewertung (vor dem Tausch)
**Bestätigt (gemessen, portbezogen):**
- Die Kombination „Kamera an P9 (Szene Fenster oben links) + Kabel + Port P9 + Intel-Controller“ lieferte um 01:40 häufig beschädigte Bilder (≈ 3 %).
- Nach fast jedem beschädigten Bild fehlt ein Bild.
- Zusätzlich fehlen Bilder ohne sichtbares beschädigtes Bild.
- Die Kombination an A4 (ASMedia) zeigte in 60 s keine Beschädigung.
- ~~In der App (Nutzer) und in OpenCV/DSHOW betrifft der Fehler dieselbe Kamera bzw. denselben Anschluss.~~ **Korrigiert:** Das beruhte auf der ungeprüften Positionszuordnung. Nach der Korrektur ist offen, ob App-Befund und OpenCV-Befund dieselbe Kamera betreffen (§9).

**Nicht trennbar ohne Tausch:** Kamera und Kabel einerseits, Port und Controller andererseits. Genau das soll der Tausch klären.

**Hypothese (nicht belegt):** Die zusätzlichen Lücken ohne sichtbaren Fehler sind beschädigte Bilder, die schon vor OpenCV verworfen wurden [Schluss].

## 5. Anleitung zum manuellen Steckertausch (Phase B wartet auf Freigabe)
*Hinweis (Korrektur): Diese Anleitung setzte die ungeprüfte Zuordnung „Mitte = P9“ voraus. Der Nutzer hat die Stecker der physisch mittleren und rechten Kamera getauscht; Windows erkannte dabei A4 und P6 neu (§7).*

Claude Code löst den Tausch nicht aus und führt bis zur Bestätigung keine Kameratests durch.

1. **Kamera-App, OBS und alle Programme mit Kamerazugriff schließen.** Claude Code führt in dieser Zeit nichts aus.
2. **Kabel kennzeichnen**, bevor etwas gezogen wird:
   - das Kabel der **mittleren** Kamera (steckt in **P9**) z. B. mit „M“,
   - das Kabel der **rechten** Kamera (steckt in **A4**) mit „R“.
   - Die linke Kamera an **P6** nicht berühren.
3. **Beide Stecker abziehen:** zuerst „M“ aus P9, dann „R“ aus A4. Etwa 10 s warten.
4. **Kabel „M“ (mittlere Kamera) in A4 stecken.** Etwa 10 s warten.
5. **Kabel „R“ (rechte Kamera) in P9 stecken.** Etwa 10 s warten.
6. **Nicht verändern:** Kameramodule in der Glasschale, Ausrichtung, Beleuchtung. Keine Verlängerung oder Hub dazwischen; dieselben Kabel wie bisher, nur die Ports getauscht.
7. **Auf Windows-Meldungen achten**, z. B. „USB-Gerät wurde nicht erkannt“, und sie notieren.
8. **Rückmeldung an Claude Code:**
   - ungefähre Uhrzeit von Abziehen und Einstecken,
   - Reihenfolge, falls sie abweicht,
   - Bestätigung: „M steckt in A4, R steckt in P9, P6 unverändert“,
   - etwaige Meldungen,
   - Kamera-App und OBS geschlossen.

**Hinweis zur Auswertung [Schluss, nicht geprüft]:**
- Mit dieser Reihenfolge erhält vermutlich die mittlere Kamera an A4 die Instanz `YHTEK`: Sie wird zuerst eingesteckt, und `YHTEK` ist dann frei.
- Die rechte Kamera an P9 erhält vermutlich die vorhandene ortsbasierte Instanz `…\5&222E27AA&0&9`.
- **Windows-Instanzen und LocationPaths könnten damit genau wie vorher aussehen, obwohl die Kameras getauscht sind.**
- Der Tausch ist nur über das Bild nachweisbar, also über die unterschiedliche Szene der mittleren und der rechten Kamera.
- Phase B ordnet die physischen Kameras deshalb **per Bildvergleich** mit den Referenzbildern aus §4 zu.

## 6. Phase B (noch nicht ausgeführt)
Erst nach ausdrücklicher Bestätigung des Tauschs:
1. USB-Snapshot und Vergleich mit `vor_tausch.json`.
2. Index per `precheck.py` neu bestimmen.
3. Physische Kameras per Bildvergleich zuordnen.
4. Dieselbe Diagnose mit 60 s je Kamera: mittlere Kamera an A4, rechte Kamera an P9.

Auswertung nach den Fällen:
- **A:** Der Fehler wandert mit der mittleren Kamera.
- **B:** Der Fehler bleibt an P9.
- **C:** Beide zeigen Fehler.
- **D:** Keine Fehler.

Ein einzelner fehlerfreier Durchlauf reicht für keine abschließende Aussage.

## 7. Prüfung nach dem Umstecken (20.10.2026, ≈ 01:55–02:00)
**Nutzerangabe:**
- Getauscht wurden nur die Stecker am PC; Kameras und Kabel blieben an ihrer Position.
- Angegebene neue Belegung:
  - mittlere Kamera an A4,
  - rechte Kamera an P9,
  - linke Kamera unverändert an P6.
- Licht an, Kamera-App und OBS geschlossen (bestätigt: kein Prozess).

### 7.1 USB-Zustand (`nach_tausch.json`, gespeichert in `.local/m1b/snapshots/`)
- **Windows-Kennungen unverändert gegenüber `vor_tausch.json`** (`m1b_snapshot.py --compare`: „NO DIFFERENCES“):
  - Instanzen, ContainerIds und LocationPaths sind gleich,
  - die DSHOW-Reihenfolge ist gleich (0 = A4, 1 = P6, 2 = P9, 3 = OBS),
  - alle drei Kameras `OK`, Controller unverändert.
- **Ankunftszeiten (`LastArrivalDate`) des Verbundgeräts je Port:**

| Port | vor dem Umstecken | nach dem Umstecken |
|---|---|---|
| A4 (`…\YHTEK`) | 01:13:38 (Systemstart) | **01:52:24** |
| P6 (`…\5&222E27AA&0&6`) | 01:13:43 (Systemstart) | **01:52:34** |
| P9 (`…\5&222E27AA&0&9`) | 01:13:43 (Systemstart) | **01:13:43, unverändert** |

- **Folgerung:** Windows hat an **A4 und P6** neue Geräte erkannt. **An P9 wurde seit dem Systemstart nichts abgezogen oder eingesteckt** [Schluss aus den Ankunftszeiten].
- Die Stecker kamen im Abstand von 10 s an, passend zur Anleitung in §5.
- Kernel-PnP-Ereignisse gibt es keine, weil die Instanzen bereits konfiguriert waren.

### 7.2 Bildabgleich je Port (je ≈ 2 s, nacheinander, nur lesend; `identify.py`)
- Je Port: Index per LocationPath bestimmt, Medianbild aus ≈ 49 Bildern gebildet.
- Verglichen mit den Szenen, die **vor dem Umstecken an den Ports** zu sehen waren:
  - Szene P9: Diagnose 01:40, Bild 30,
  - Szene A4: Diagnose 01:42, Bild 30,
  - Szene P6: Aufnahme nach dem Neustart.
- Die Ports wurden nacheinander geöffnet und danach wieder freigegeben.
- *Korrektur:* Die Spalten hießen ursprünglich „Mitte“, „Rechts“ und „Links“. Das war die ungeprüfte Positionszuordnung; die Zahlen sind unverändert.

| Port (DSHOW) | Korrelation zur früheren Szene an P9 | an A4 | an P6 | visuell | Szene jetzt |
|---|---|---|---|---|---|
| P9 (2) | **0,989** | 0,154 | 0,181 | Fenster oben links wie vorher | **unverändert** |
| A4 (0) | 0,167 | 0,340 | **0,946** | frühere P6-Szene | **früher an P6** |
| P6 (1) | 0,151 | **0,903** | 0,324 | frühere A4-Szene | **früher an A4** |

**Ergebnis (portbezogen, gesichert):**
- Ankunftszeiten und Bildabgleich stimmen überein: Umgesteckt wurden die Stecker an **A4 und P6**. P9 blieb unverändert.
- Zusammen mit der Nutzerangabe (Mitte und Rechts getauscht, Links nicht) ergibt sich **plausibel**:
  - **P9 = physisch LINKS** (dazu passt Nutzerbeobachtung 1, Fenster oben links),
  - **MITTE und RECHTS liegen an A4 und P6**, in unbekannter Reihenfolge.
- Das ist eine Rekonstruktion, kein unabhängiger Identitätsnachweis.
- ~~„Tatsächlich getauscht sind die Stecker der rechten und der linken Kamera (A4 ↔ P6). Die mittlere Kamera steckt weiterhin in P9.“~~ **Korrigiert:** Diese Aussage beruhte auf der ungeprüften Positionszuordnung und widerspricht den Nutzerbeobachtungen.
- Die Korrelation allein ist kein Identitätsnachweis, weil die Szenen ähnlich sind. Sie belegt hier nur, welche **Szene** mit welchem Stecker gewandert ist.

**Bestätigt:** Windows erkennt einen Tausch von Kameras nicht. Instanzen, ContainerIds und DSHOW-Indizes sehen exakt wie vorher aus (R-16, R-37). Erkennbar war der Tausch nur über die Ankunftszeiten und das Bild.

### 7.3 Nicht ausgeführt
Die ursprünglich geplanten Diagnosen „mittlere Kamera an A4“ und „rechte Kamera an P9“ wurden nicht ausgeführt. Stattdessen folgte auf Wunsch des Nutzers eine rein portbezogene Messung (§8).

## 8. Portbezogene Diagnose nach dem Umstecken (20.10.2026, 02:22–02:27)
**Bedingungen:**
- Verkabelung wie in §7, nicht verändert. Licht an, Kamera-App und OBS geschlossen (vor jedem Lauf geprüft).
- Vorab-Snapshot `vor_porttest.json`: identisch mit `nach_tausch.json`, einschließlich der Ankunftszeiten.
- `precheck.py`: P9 → DSHOW 2, A4 → 0, P6 → 1, OBS 3; Zuordnung eindeutig.
- Je Port `stripe_diag.py` (unverändert gegenüber §4, gleiche Schwellen), 60 s, nacheinander.
- Parallel `poll_pipes2.py`: Bei jedem Lauf streamte **nur der Zielport** (768 B/Mikroframe), danach wieder 1 Pipe.
- Ausgaben in `.local/m1b/results/stripe_diag/20261020T0022*`. Die physische Lage der Kameras wird hier **nicht** vorausgesetzt.

| | **P9** `20261020T002240Z_P9` | **A4** `20261020T002423Z_A4` | **P6** `20261020T002605Z_P6` |
|---|---|---|---|
| DSHOW-Index | 2 | 0 | 1 |
| gemeldet | 1280×720, 30 fps, MJPG; erstes Bild 720×1280×3 | dito | dito |
| **A. Rohbeobachtung (dekodierte Bilder)** | keine Verfärbung sichtbar; keine Diagnosebilder außer dem Referenzbild, da nichts markiert | dito | dito |
| **B. Automatische Erkennung:** analysierte / markierte Bilder | 1770 / **0** | 1770 / **0** | 1770 / **0** |
| höchste Farbabweichung unmarkierter Bilder (Schwelle 8) | 0,91 | 0,92 | 1,28 |
| Verteilung über die Zeit | – | – | – |
| **C. Zeit:** gemessene FPS | **29,71** | **29,71** | **29,71** |
| Bildabstände min / Median / max | 17,1 / 32,0 / **56,9 ms** | 24,1 / 32,0 / **54,3 ms** | 17,9 / 32,0 / **68,4 ms** |
| Abstände > 50 ms (gemessen) | 10 | 2 | 9 |
| geschätzt fehlende Bilder (Σ gerundet Abstand/33,3 − 1) | ≈ 10 | ≈ 2 | ≈ 9 |
| Lesefehler / Analyseverluste / bitgleiche Folgebilder | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |

- Die Abstände über 50 ms liegen fast alle bei 50–57 ms. Bei den in ≈ 16-ms-Stufen quantisierten Zeitstempeln (R-40) ist dort nicht sicher, ob ein Bild fehlt. Die Schätzung ist eine **Obergrenze**.
- **D. Interpretation:** im Vergleich unten.

**Szenen-Gegenprobe:** Die Referenzbilder (Bild 30) korrelieren mit den früheren Szenen. P9 mit der früheren P9-Szene: 0,956. A4 mit der früheren P6-Szene: 0,804. P6 mit der früheren A4-Szene: 0,737. Das bestätigt die Rekonstruktion aus §7.2 für Szenen. Die etwas niedrigeren Werte an A4 und P6 passen zu leicht veränderter Ausrichtung beim Umstecken [Annahme].

### 8.1 Vergleich vor/nach dem Umstecken (portbezogen)
| Port | vor dem Umstecken (60 s) | nach dem Umstecken (60 s) | Stecker umgesteckt? |
|---|---|---|---|
| P9 | 01:40: **48 / 1677**, 28,16 fps, 100 Abstände > 50 ms, längster 143,7 ms | 02:22: **0 / 1770**, 29,71 fps, 10 Abstände > 50 ms, längster 56,9 ms | **nein** (Ankunftszeit unverändert) |
| A4 | 01:42: 0 / 1770, 29,72 fps, 8 Abstände | 02:24: 0 / 1770, 29,71 fps, 2 Abstände | ja, jetzt mit früherer P6-Szene |
| P6 | nur 3 s nach dem Neustart: 0 / 91; ältere Episode 19.10. (Phase B) 11/27 MJPG, 6/16 YUY2 | 02:26: 0 / 1770, 29,71 fps, 9 Abstände | ja, jetzt mit früherer A4-Szene |

**Interpretation (D):**
- **P9: deutlicher Rückgang ohne Umstecken an P9.** Bei konstanter Fehlerrate von 2,9 % und unabhängigen Fehlern wären 0 von 1770 praktisch ausgeschlossen (0,971¹⁷⁷⁰ ≈ 10⁻²³). Selbst bei stark gehäuften Fehlern spricht das für eine **zeitlich veränderliche Fehlerrate**.
  - Zwischen den beiden Messungen wurden an **demselben Intel-Controller** (P6) und an A4 Stecker gezogen und gesteckt. Ob das, die Laufzeit, die Temperatur oder Zufall den Rückgang erklärt, ist **offen** und nicht geprüft.
- **Der Tausch A4 ↔ P6 hat an keinem der beiden Ports Fehler sichtbar gemacht.** Die Kameras mit den früheren A4- und P6-Szenen zeigten an beiden Ports in je 60 s keine Beschädigung. Nach der Rekonstruktion ist darunter die physisch mittlere Kamera. **Befund A ließ sich heute in OpenCV damit nicht reproduzieren.** Das belegt nicht, dass sie fehlerfrei ist.
- Die Frage **„Defekte Kamera an P9 oder Port P9?“** ist durch diesen Tausch **nicht** testbar, weil P9 nicht umgesteckt wurde.
- Die Frage **„Tritt der App-Fehler der mittleren Kamera auch in OpenCV auf, und an welchem Port?“** ist offen, weil die Zuordnung von MITTE und RECHTS zu A4 und P6 fehlt.

## 9. Gesichert, widersprüchlich, offen (Stand 20.10.2026, 02:30)
**Gesichert durch Messung (portbezogen):**
- Port P9 (Intel, `USB(9)`) wurde seit 19.10., 19:15:03 nicht neu angeschlossen; ein Neustart ändert die Stecker nicht. Die Kamera an P9 zeigt seit mindestens 19.10., 22:42 UTC die Szene „Fenster oben links“.
- An P9 traten in OpenCV/DSHOW wiederholt magentafarbene Beschädigungen auf. Beispiele: 01:40 heute 48/1677; frühere Sitzungen 9/341 ([`05-…`](05-vergleich-gleiche-szene-bildfehler.md) §4). Um 01:20 waren es 0/91, um 02:22 0/1770.
- Für die M1a-Sitzungen vor 19:15:03 (19.10.) ist nicht belegt, dass dieselbe Kamera an P9 hing.
- Am 20.10., 01:03–01:07, streamte die App-Ansicht, die der Nutzer als die gestreifte **auswählte**, über **P9** (Hub-Zustand, [`05-…`](05-vergleich-gleiche-szene-bildfehler.md) §5.1). **Gemessen ist nur Ansicht → Port**, nicht, welche Kamera in der Schale es war. Während der Messung wurden keine Streifen geprüft.
- Beim Umstecken um 01:52 wurden A4 und P6 neu erkannt, P9 nicht. Die Szenen von A4 und P6 haben die Ports getauscht.

**Gesichert durch Nutzerbeobachtung:**
1. Die Szene „Fenster oben links“ gehört zur physisch **LINKEN** Kamera.
2. **Befund A:** Magentastreifen in der Windows-Kamera-App an der physisch **MITTLEREN** Kamera, vor und nach dem Neustart.
3. Umgesteckt wurden die Stecker der physisch **MITTLEREN** und **RECHTEN** Kamera; die **LINKE** nicht.

**Plausible Rekonstruktion (nicht unabhängig bewiesen):**
- P9 = LINKS.
- MITTE und RECHTS liegen an A4 und P6, in unbekannter Reihenfolge.
- Dann gehören die OpenCV-Beschädigungen an P9 (**Befund B**, z. B. 48/1677) zur physisch **LINKEN** Kamera.

**Widerspruch (ungeklärt):**
- Die gemessene Zuordnung „vom Nutzer als gestreift gewählte App-Ansicht → P9“ (01:03) lässt sich nicht mit beiden Aussagen zugleich vereinbaren: „P9 = LINKS“ und „Streifen in der App = MITTE“.
- Ohne weitere Messung lässt sich nicht entscheiden, welche Annahme nicht zutrifft. Ebenso offen ist, ob die linke Kamera in der App ebenfalls Streifen zeigt.
- Rohdaten und Messwerte bleiben unverändert.

**Ungesicherte frühere Annahmen (korrigiert):**
- „Mitte = P9, Rechts = A4, Links = P6“, übernommen aus der Nutzerangabe zu Sitzungsbeginn: für P9 widerlegt, für A4/P6 ungeprüft.
- „App-Befund und OpenCV-Befund betreffen dieselbe Kamera“ ([`05-…`](05-vergleich-gleiche-szene-bildfehler.md) §5.1, [`07-…`](07-tauschtest-p9-a4.md) §4.3): **nicht belegt**.
- „Die mittlere Kamera steckt weiterhin in P9“ (§7, erste Fassung): widerlegt durch Nutzerbeobachtung 1.

**Befund A und Befund B:**
- Befund A: App, physisch MITTE, Nutzerbeobachtung ohne Screenshot.
- Befund B: OpenCV, Port P9, nach der Rekonstruktion physisch LINKS.
- Beide sind **getrennt** zu führen. Möglich sind dasselbe Fehlerbild an zwei Kameras, unterschiedliche Fehler oder eine fehlerhafte frühere Zuordnung. Offen.

**Fehlerbild an P9 im Vergleich mit der Nutzerbeschreibung:**
- Die gespeicherten Diagnosebilder von 01:40 (Bilder 49, 264, 490) zeigen:
  - eine waagerechte Grenze,
  - ab der die Verfärbung bis zum unteren Bildrand reicht,
  - magenta bzw. violett verfärbt, mit feinem Gittermuster,
  - die Bildstruktur bleibt erkennbar.
- Das passt zur Beschreibung „horizontale lila bzw. magentafarbene Streifen“.
- Ein **direkter Vergleich mit den App-Streifen ist nicht möglich**, weil es weder Screenshot noch App-Frames gibt. Gleichartigkeit ist **offen**. Auch große Ähnlichkeit würde nicht belegen, dass dieselbe Kamera betroffen ist.

**Zu klären (Vorschlag, Freigabe nötig):**
1. **Lage ↔ Port physisch bestimmen**, ohne Umstecken: Claude öffnet je Port kurz die Kamera und liest die Bildhelligkeit fortlaufend. Der Nutzer deckt nacheinander die Linse der LINKEN, MITTLEREN und RECHTEN Kamera ab. Der Port, dessen Bild dunkel wird, gehört zu dieser Lage.
2. **App-Befund dem Port zuordnen:** Kamera-App öffnen, auf die gestreifte Ansicht wechseln, Claude liest nur den Hub-Zustand. Zusätzlich deckt der Nutzer die mittlere Linse ab, um Ansicht und Lage zu verknüpfen.
3. Danach erst entscheiden, welcher Tausch die Frage „Kamera oder Port“ für Befund A bzw. Befund B beantwortet.
