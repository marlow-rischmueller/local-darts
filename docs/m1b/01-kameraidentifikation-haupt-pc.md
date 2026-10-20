# M1b Vorphase: USB- und Kameraidentifikation am Windows-Haupt-PC

**Stand:** 19.10.2026 · **Status:** Untersuchung durchgeführt, **nicht abgenommen**; M1b ist nicht abgeschlossen.

> **Nachtrag 20.10.2026 (Neustart-Test, [`04-neustart-test-vorbereitung.md`](04-neustart-test-vorbereitung.md) §6):**
> - Die Tabellen unten beschreiben den Zustand **vor** dem Neustart und bleiben als Protokoll unverändert.
> - Nach dem Neustart: DSHOW **0 = A4, 1 = P6, 2 = P9**, 3 = OBS. Die Instanz `YHTEK` liegt jetzt an **A4**. P9 hat eine neue ortsbasierte Instanz (`…\5&222E27AA&0&9`, Kamera `…&MI_00\6&399E6B34&0&0000`) mit neuer ContainerId. P6 ist unverändert.
> - Unverändert sind nur die LocationPaths. Die Empfehlung in §8 ist damit bestätigt.
> - I-1: Die Kamera an A4 meldet ebenfalls „YHTek“; für P6 ist das offen. I-2: für einen Neustart beantwortet.

**Rechner:** Windows-Haupt-PC (Intel Core i7-8700K, 32 GB RAM, Windows 11 Pro 25H2, Build 10.0.26200). **Nicht der Dell OptiPlex 3090.** Alle Ergebnisse gelten **nur für diesen Rechner**. Der Dell hat andere USB-Controller und andere Anschlüsse und muss separat untersucht werden.

**Software:** Python 3.13.16, OpenCV 4.14.0 (`vision/.venv`), Commit `856ecc1` mit sauberer Arbeitskopie. **Kein Produktionscode geändert, Format v1 unverändert.**

**Aufbau (Nutzerangabe):** drei baugleiche OV9732-USB-Kameras, alle gleichzeitig direkt am Haupt-PC angeschlossen, ohne Hub. Jede Kamera wurde vorher einzeln in der Windows-Kamera-App getestet.

## 1. Vorgehen und Arbeitsgrenzen
Alle Schritte lesen nur. Es wurden keine Treiber, Registrierungswerte, USB-Anschlüsse oder Git-Einstellungen verändert.

| Schritt | Werkzeug | Wirkung auf die Geräte |
|---|---|---|
| PnP-Eigenschaften | `Get-PnpDevice`, `Get-PnpDeviceProperty` (InstanceId, ContainerId, LocationPaths, LocationInfo, Parent/Children, HardwareIds, Treiber, Installations- und Ankunftszeit) | keine |
| Registrierung | `HKLM\SYSTEM\CurrentControlSet\Enum\USB\VID_0BDA&PID_5844*` und `Control\UsbFlags`, nur lesend | keine |
| Ereignisprotokolle | `Microsoft-Windows-Kernel-PnP/Configuration`, `System` | keine |
| USB-Deskriptoren und Geschwindigkeit | eigenes Skript mit denselben Hub-IOCTLs wie Microsoft USBView: `IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX` (+`_V2`), `…_DRIVERKEY_NAME`, `IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION` | nur `GET_DESCRIPTOR`-Anfragen |
| DirectShow-Geräteliste | eigenes Skript: `ICreateDevEnum::CreateClassEnumerator(CLSID_VideoInputDeviceCategory)`, je Eintrag `FriendlyName`, `DevicePath`, `CLSID` aus der `IPropertyBag` | listet die Geräte auf, öffnet keines |
| OpenCV-Indizes | eigenes Skript: je Index `cv2.VideoCapture(i, CAP_DSHOW bzw. CAP_MSMF)`, **höchstens 1 s** lesen im Standardmodus der Kamera, danach `release()` | **nacheinander**, nie parallel, keine Bilder gespeichert |
| Gegenprobe der Zuordnung | Während ein Index offen ist, je USB-Port `NumberOfOpenPipes` über den Hub abfragen (siehe §5) | keine |

Die Skripte liegen nur im temporären Sitzungsverzeichnis von Claude Code, nicht im Repository. Ihr Verfahren ist oben vollständig beschrieben.

## 2. Erkannte Windows-Geräte
Jede Kamera erscheint als **USB-Verbundgerät** (`usbccgp`) mit **einer Kamera-Schnittstelle** `MI_00` (`usbvideo`, Klasse `Camera`). Alle Geräte melden VID `0BDA` (Realtek) und PID `5844`. Sie nutzen den Windows-eigenen UVC-Treiber (Anbieter Microsoft, 10.0.26100.9711), Status OK. Ein USB-Audiogerät wurde nicht gefunden.

Kurznamen in diesem Dokument: **P9**, **P6** und **A4** stehen für den jeweiligen USB-Anschluss, nicht für eine Kamera.

| | **P9** | **P6** | **A4** |
|---|---|---|---|
| Kamera-Instanz (`MI_00`) | `USB\VID_0BDA&PID_5844&MI_00\6&3906C1B3&0&0000` | `…&MI_00\6&1715945&0&0000` | `…&MI_00\7&785EAF9&0&0000` |
| Verbundgerät (Parent) | `USB\VID_0BDA&PID_5844\YHTek` | `USB\VID_0BDA&PID_5844\5&222E27AA&0&6` | `USB\VID_0BDA&PID_5844\6&240CC644&0&4` |
| Art der Instanz-ID des Verbundgeräts | **aus der USB-Seriennummer** („YHTek“) | aus dem Anschlussort (Hub-Präfix + Port 6) | aus dem Anschlussort (Hub-Präfix + Port 4) |
| ContainerId | `{269CF862-CBD5-5ACA-89E9-145C451E1A30}` | `{7A96439D-CBD2-11F1-9480-7085C274F92E}` | `{7A96438F-CBD2-11F1-9480-7085C274F92E}` |
| Form der ContainerId | GUID Version 5 (aus einem Namen abgeleitet) | GUID Version 1 (zeitbasiert, beim ersten Anschließen erzeugt) | GUID Version 1 (zeitbasiert) |
| LocationPath (Verbundgerät) | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(9)` | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(6)` | `PCIROOT(0)#PCI(1C04)#PCI(0000)#USBROOT(0)#USB(4)` |
| ACPI-Pfad | `…#ACPI(XHC_)#ACPI(RHUB)#ACPI(HS09)` | `…#ACPI(XHC_)#ACPI(RHUB)#ACPI(HS06)` | `…#ACPI(RP05)#ACPI(PXSX)#ACPI(RHUB)#ACPI(HHS2)` |
| LocationInfo | `Port_#0009.Hub_#0002` | `Port_#0006.Hub_#0002` | `Port_#0004.Hub_#0001` |
| erste Installation / letzte Ankunft | 17:38:03 / **19:15:03** | 19:16:03 / 19:16:03 | 19:15:46 / 19:15:46 |
| Treiberschlüssel | `{36fc9e60-…}\0016` | `…\0018` | `…\0017` |

In der Registrierung gibt es für VID_0BDA&PID_5844 genau diese drei Verbundgeräte und drei Kamera-Instanzen. Frühere Instanzen an anderen Anschlüssen existieren nicht. Unter `UsbFlags\0BDA58440001` steht nur ein Wert `osvc` (Windows-Standard). `IgnoreHWSerNum` ist nicht gesetzt.

Kernel-PnP-Protokoll seit dem Systemstart (17:33:48): Die Ereignisse 400/410 („konfiguriert“, „gestartet“) treten für P9 um 17:38:03 auf, für A4 um 19:15:46 und für P6 um 19:16:03. Ein Ereignis zu doppelten Seriennummern wurde nicht gefunden. Die USB-Betriebsprotokolle (USBXHCI, UCMUCSICX) sind leer. Laut `LastArrivalDate` wurde P9 um 19:15:03 erneut angeschlossen, ohne Neustart. Ein eigenes Ereignis dazu gibt es nicht, weil das Gerät bereits konfiguriert war.

## 3. USB-Topologie
| Controller | PCI | Root-Hub | Kameras | weitere Geräte am selben Root-Hub |
|---|---|---|---|---|
| **Intel USB 3.0 xHCI** (`VEN_8086&DEV_A2AF`, Chipsatz, PCI-Bus 0 / Gerät 20) | `PCI(1400)` | `USB\ROOT_HUB30\4&556f44c&0&0` | **P9** (Port 9 = HS09), **P6** (Port 6 = HS06) | ASMedia-Hub `174C:2074`/`174C:3074` (Port 3/23), Logitech G915 (Port 7), LIGHTSPEED-Empfänger (Port 8) |
| **ASMedia USB 3.1 xHCI** (`VEN_1B21&DEV_2142`, hinter PCIe-Root-Port RP05, PCI-Bus 5) | `PCI(1C04)#PCI(0000)` | `USB\ROOT_HUB30\5&3a7c32b6&0&0` | **A4** (Port 4 = HHS2) | keine |

**Verbindungsdaten (Hub-IOCTL, alle drei gleich):** `bcdUSB 0200`, Geschwindigkeit **High-Speed (USB 2.0, 480 Mbit/s)**, Klasse `EF/02/01` (Verbundgerät mit Interface Association), eine Konfiguration. Jede Kamera ist direkt an einem eigenen Root-Port angeschlossen, nicht an einem Hub.

**Bandbreite:** P9 und P6 hängen am selben Intel-Controller, A4 an einem zweiten, getrennten Controller. Ob P9 und P6 sich USB-2.0-Bandbreite teilen oder unabhängig sind, ist **nicht nachgewiesen**. Das hängt von der Planung des xHCI-Controllers ab und wurde nicht gemessen; ein Parallelbetrieb war in diesem Schritt nicht erlaubt. Dasselbe gilt für die Frage, ob A4 dadurch unabhängig ist.

## 4. Seriennummern und Geräteidentität
**Deskriptoren (Hub-IOCTL):** Für alle drei Kameras sind Geräte- und Konfigurationsdeskriptor identisch:
- VID/PID `0BDA:5844`, `bcdDevice 0001`,
- String-Indizes: iManufacturer 3, iProduct 1, iSerialNumber 2,
- Konfigurationsdeskriptor 1002 Byte mit derselben SHA-256-Prüfsumme (`d237d341147a2e99…`).

**Seriennummer:**
- P9 liefert für iSerialNumber `"YHTek"`. Derselbe Wert steht in der Instanz-ID `USB\VID_0BDA&PID_5844\YHTek`.
- Bei P6 und A4 schlug dieselbe Abfrage fehl (`ERROR_GEN_FAILURE`).
- Auch alle übrigen String-Abfragen schlugen bei allen drei Geräten fehl, einschließlich LANGID, Hersteller und Produkt.
- Der Wert „YHTek“ kam deshalb wahrscheinlich aus dem Zwischenspeicher des Hub-Treibers, nicht aus einer neuen Abfrage an das Gerät [Schluss].
- Der Produktname „USB Camera“ ist als `BusReportedDeviceDesc` bekannt.

**Bewertung:**
- **Bestätigt:** Die drei Kameras lassen sich über ihre USB-Deskriptoren nicht unterscheiden. Für P9 ist die Seriennummer „YHTek“ belegt. Sie ist ein **Hersteller- bzw. Modellkennzeichen**, keine Seriennummer je Gerät.
- **Plausibel, nicht direkt belegt:** P6 und A4 melden dieselbe Seriennummer „YHTek“. Dafür sprechen zwei Beobachtungen. Erstens sind Deskriptoren und String-Indizes identisch. Zweitens erhielten P6 und A4 ortsbasierte Instanz-IDs, obwohl sie eine Seriennummer ankündigen (iSerialNumber 2). Und sie wurden erst angeschlossen, als die Instanz „YHTek“ bereits vorhanden war. Windows weicht auf ortsbasierte IDs aus, wenn eine Seriennummer fehlt, ungültig oder bereits vergeben ist. Ein direkter Nachweis wäre: P6 oder A4 **allein** anschließen und die Instanz-ID ansehen. Dafür ist ein physischer Eingriff nötig, siehe §8.
- **Folge:** Eine **Geräteidentität (A)** im Sinne eines dauerhaften, je Kamera eindeutigen Hardware-Merkmals ist an diesem Rechner **nicht verfügbar**. Eine bestimmte Kamera lässt sich nur durch eine **physische Kennzeichnung** (Aufkleber, Kabelmarkierung) und eine **Bildprüfung** wiedererkennen. Später kommt dafür auch die Board-Orientierung infrage (M4, F-05).

## 5. OpenCV-Geräteindizes
**DirectShow-Geräteliste (Reihenfolge des Enumerators, zweimal identisch):**
| DSHOW-Index | FriendlyName | DevicePath (enthält die Kamera-Instanz-ID) | Anschluss |
|---|---|---|---|
| 0 | USB Camera | `\\?\usb#vid_0bda&pid_5844&mi_00#6&3906c1b3&0&0000#{65e8773d-…}\global` | P9 |
| 1 | USB Camera | `…#7&785eaf9&0&0000#…` | A4 |
| 2 | USB Camera | `…#6&1715945&0&0000#…` | P6 |
| 3 | **OBS Virtual Camera** | keiner (virtueller Filter, CLSID `{A3FCE0F5-3493-419F-958A-ABA1250EC20B}`) | – |

**Geprüfte Indizes:** DSHOW 0–4, MSMF 0–3. Begründung: drei Kameras plus eine virtuelle Kamera, und je Backend ein Index über der erwarteten Anzahl als Gegenprobe. Weitere Indizes wurden nicht abgesucht.

**Gegenprobe über den USB-Zustand (unabhängig von OpenCV):**
- Eine UVC-Kamera hat im Ruhezustand eine offene Pipe (Steuerendpunkt).
- Beim Streamen wechselt sie in eine Alternate Setting mit isochronem Endpunkt. Dann sind es zwei Pipes.
- Während ein Index offen war, wurde die Pipe-Zahl aller drei Ports abgefragt.

| Lauf | Index → Port, an dem gestreamt wurde (Pipes 1 → 2) | danach |
|---|---|---|
| DSHOW, Reihenfolge 0, 1, 2, 3, 4 | 0 → **P9**, 1 → **A4**, 2 → **P6**; 3 (OBS): kein USB-Port; 4: öffnet nicht | jeweils alle Ports wieder 1 Pipe (freigegeben) |
| DSHOW, Reihenfolge 2, 1, 0 | 2 → **P6**, 1 → **A4**, 0 → **P9** | dito |
| MSMF, 0, 1, 2, 3 | 0 → **P9**, 1 → **A4**, 2 → **P6**; 3: öffnet nicht (OBS wird von MSMF nicht gelistet) | dito |

**Begleitwerte** (Standardmodus ohne Anforderung, je ≤ 1 s, **nur zur Plausibilisierung, keine Messung**):
- Alle Indizes lieferten 640×480.
- Gemeldetes Format: DSHOW YUY2, OBS NV12, MSMF `0x16` (Ausgabeformat).
- Öffnungszeit: beim allerersten Öffnen 4,87 s (wie in M1a §16.2), sonst 0,3–1,2 s.
- Bilder in der ersten Sekunde: DSHOW P9 28–30, A4 15–16, P6 2–6; MSMF je 18.
- Die niedrigen Werte von P6 und A4 unter DSHOW sind ungeklärt. Mögliche Ursachen sind Anlaufzeit, Belichtungsautomatik oder Licht. Sie werden in den Einzeltests der Kameras geprüft (§9) und nicht als Befund gewertet.
- Mittlere Bildhelligkeit je Port in beiden Backends gleich (P9 ≈ 121, A4 ≈ 144, P6 ≈ 140–144). Das passt zur Zuordnung, ist aber kein eigener Nachweis.

**Ergebnis:**
- **Nachgewiesen (Haupt-PC, aktuelle Steckbelegung, zwei DSHOW-Läufe in verschiedener Reihenfolge):** DSHOW-Index i öffnet genau das Gerät an Position i der DirectShow-Geräteliste. Damit ist die Kette **DSHOW-Index → DevicePath → Kamera-Instanz-ID → LocationPath (Port)** belegt: 0 = P9, 1 = A4, 2 = P6. Die OBS Virtual Camera steht **hinter** den drei echten Kameras auf Index 3.
- **Nachgewiesen:** Unter MSMF ist die Reihenfolge der echten Kameras in diesem Zustand gleich (0 = P9, 1 = A4, 2 = P6). MSMF zählt OBS nicht mit.
- **Nicht nachgewiesen:** dass diese Reihenfolge nach Neustart, Umstecken oder Treiber-/Softwareänderungen gleich bleibt. Die heutige Reihenfolge entspricht der Reihenfolge der **ersten Installation** (17:38 → 19:15:46 → 19:16:03), nicht der Portnummer und nicht dem Controller. Ob das die Regel ist, ist offen (O-25).
- **Vergleich mit M1a:** Mit einer Kamera war OBS DSHOW-Index 1 (M1a §16.1), jetzt Index 3. Der Index einer virtuellen Kamera hängt also von der Zahl der echten Kameras ab.

## 6. Die vier Begriffe getrennt
| | Begriff | Was es am Haupt-PC ist | Stabilität (Stand der Belege) |
|---|---|---|---|
| **A** | **Geräteidentität** (welche physische Kamera) | Kein eindeutiges Hardware-Merkmal: Deskriptoren identisch, Seriennummer „YHTek“ für P9 belegt, für die anderen wahrscheinlich gleich | nur über physische Kennzeichnung und Bildprüfung herstellbar |
| **B** | **physische Anschlussposition** | LocationPath bzw. ACPI-Pfad des Verbundgeräts, z. B. `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(9)` | hängt am Port, nicht an der Kamera. Bei gleicher Hardware und Firmware vermutlich stabil über Neustarts [Annahme, ungeprüft]. Ändert sich bei anderem Port, Hub, Controller oder Rechner (Dell hat eigene Pfade) |
| **C** | **Windows-Geräteinstanz** | ortsbasiert (P6, A4) oder seriennummerbasiert (P9 = „YHTek“); die Kamera-Instanz `MI_00` wird aus der Instanz des Verbundgeräts abgeleitet | ortsbasierte IDs hängen am Port. Die ID „YHTek“ hängt **weder sicher am Port noch an einer bestimmten Kamera**: Vermutlich erhält sie die Kamera, die als erste ohne Konflikt erkannt wird [Annahme, O-25] |
| **D** | **OpenCV-Geräteindex** | Position in der Geräteliste des Backends; DSHOW mit virtuellen Kameras, MSMF ohne | nur für den Moment der Abfrage belegt. Kann sich durch Neustart, Umstecken, neue oder entfernte (virtuelle) Kameras und je Backend ändern |

## 7. Was sich beim Umstecken oder Neustart voraussichtlich ändert
| Merkmal | Neustart, gleiche Belegung | Kamera an anderen Port | Kameras untereinander vertauscht | neue/entfernte virtuelle Kamera | Rechnerwechsel (Dell) |
|---|---|---|---|---|---|
| Deskriptoren / Seriennummer | gleich (für alle gleich) | gleich | gleich | gleich | gleich |
| LocationPath (Port) | gleich [Annahme] | **neu** (Port) | gleich (Port bleibt, Kamera wechselt) | gleich | **anders** |
| ortsbasierte Instanz-ID (P6, A4) | gleich [Annahme] | **neu**, mit neuer ContainerId und neuer Treiberinstallation; der alte Eintrag bleibt als „nicht vorhanden“ in der Registrierung | gleich (gehört zum Port) | gleich | anders |
| Instanz „YHTek“ (P9) | **offen**: kann an einer anderen Kamera und einem anderen Port landen, je nach Erkennungsreihenfolge [Annahme, O-25] | offen | offen | gleich | eigene Zuordnung |
| ContainerId | gleich [Annahme] | neu (Version 1) bzw. abgeleitet (Version 5, für „YHTek“ überall gleich) | gleich | gleich | anders |
| DSHOW-Index | **offen** (O-25) | **wahrscheinlich anders** | Index bleibt beim Port, zeigt aber auf eine andere Kamera | **kann sich verschieben** | anders |
| MSMF-Index | offen | wahrscheinlich anders | wie DSHOW | unverändert, sofern MSMF sie nicht listet | anders |
| Zuordnung physische Kamera ↔ Rolle | nur über Port und Kennzeichnung haltbar | **bricht**, wenn nur der Port gespeichert ist | **bricht unbemerkt**, wenn sie nur über den Port läuft | – | neu herzustellen |

Wichtig: **Auch der Port belegt nicht, welche physische Kamera steckt.** Werden zwei Kameras vertauscht, sieht Windows keinen Unterschied. Ein Vertauschen lässt sich nur über das Bild erkennen.

**Hinweis zu M1a (keine Änderung an M1a):** M1a §17 nennt dieselbe Kamera-Instanz `6&3906C1B3&0&0000` als Hinweis auf „dieselbe OV9732 am selben Anschluss“. Weil diese Instanz aus der Seriennummer „YHTek“ entsteht und alle drei Kameras vermutlich dieselbe Nummer melden, belegt die gleiche Instanz-ID **nicht**, dass es dieselbe physische Kamera war. Die Aussage stützt sich damit nur auf die Nutzerangabe. Für die M1a-Ergebnisse ist das unerheblich, weil dort immer nur eine Kamera angeschlossen war.

## 8. Empfehlung für ein stabiles Kamera-Mapping (Vorschlag, nicht umgesetzt)
1. **Rolle ↔ Anschlussposition (B) als technischer Schlüssel**, nicht Instanz-ID und nicht OpenCV-Index. Je Rolle (z. B. `cam_a`) wird der LocationPath des USB-Verbundgeräts gespeichert, als Maschinenkonfiguration außerhalb von Git. Die Instanz-ID „YHTek“ ist als Schlüssel ungeeignet.
2. **Index bei jedem Start neu auflösen:**
   - DirectShow-Geräteliste lesen,
   - aus dem DevicePath die Instanz-ID entnehmen und deren LocationPath (vom Verbundgerät) bestimmen,
   - daraus den Index ableiten,
   - die Kamera unmittelbar danach öffnen.
   - Es wird nie ein gespeicherter Index verwendet.
   - Fehlt ein Port oder ist er doppelt belegt: Fehlerzustand, keine Ersatzzuordnung.
   - Technisch geht das mit der Windows-Schnittstelle über `ctypes`, ohne neue Abhängigkeit (Prototyp siehe §1). Ob das so umgesetzt wird, entscheidet M4 (Freigabe nötig).
3. **Physische Kennzeichnung:** Kamera, Kabel und Port gleich beschriften und die Belegung dokumentieren. Am Dell auch die Hub-Ports.
4. **Bildprüfung bei Einrichtung und nach jeder Änderung der Belegung:**
   - Vorschau je Rolle mit Beschriftung; der Bediener bestätigt sie.
   - Später automatisch über die Board-Orientierung bzw. den Zahlenring (M4, F-05) als Plausibilisierung.
   - Bei Widerspruch: Fehlerzustand statt stiller Zuordnung.
5. **Protokollieren:** Pro Aufnahme die Rolle, das Backend, den Index, den DevicePath bzw. die Instanz-ID und den LocationPath speichern. Format v1 enthält heute nur Index und Backend unter `device`. Eine Erweiterung ist eine Formatfrage und braucht eine Entscheidung.
6. **Dell:** keine virtuellen Kameras installieren (R-36). Die Topologie mit Hub und aktiver Verlängerung separat erheben. Mit einem Hub enthält der LocationPath die Hub-Ports und bleibt damit je Port eindeutig, ändert sich aber beim Tausch des Hubs.

## 9. Offene Untersuchungsfragen
| Nr. | Frage | Nachweis | Physischer Eingriff |
|---|---|---|---|
| I-1 | Melden P6 und A4 ebenfalls die Seriennummer „YHTek“? | Kamera einzeln anschließen und Instanz-ID ansehen, oder Seriennummer bei der Erkennung lesen | ja |
| I-2 | Wer erhält nach einem Neustart die Instanz „YHTek“? Bleiben LocationPaths, ortsbasierte Instanz-IDs und die DSHOW-/MSMF-Reihenfolge gleich? | Neustart ohne Umstecken, danach §2 und §5 wiederholen | Neustart |
| I-3 | Verhalten beim Umstecken an einen anderen Port und beim Vertauschen zweier Kameras (K6) | Umstecken, danach §2 und §5 wiederholen, Bildprüfung | ja |
| I-4 | Teilen sich P9 und P6 (gleicher Intel-Controller) USB-2.0-Bandbreite? | erst mit freigegebenem Paralleltest (K3), nicht in diesem Schritt | – |
| I-5 | Warum lieferten P6 und A4 unter DSHOW im Standardmodus in der ersten Sekunde nur 2–16 Bilder? | Einzeltests der Kameras (Modi, MJPG, Takt) | nein |
| I-6 | Warum schlagen Live-Abfragen von String-Deskriptoren bei allen drei Kameras fehl? | nur für I-1 relevant, sonst niedrige Priorität | nein |

## 10. Nächster sinnvoller M1b-Test (Vorschlag, Freigabe nötig)
1. **Einzeltests der Kameras A4 und P6** am Haupt-PC mit dem M1a-Werkzeug, je 3 s über DSHOW mit 1280×720, MJPG und 30 fps. Index wie in §5 unmittelbar vorher auflösen; je Kamera gemeldeter Modus und gemessener Takt (R-34, I-5). Kein Umstecken nötig, aber **nacheinander**, nicht parallel.
2. Danach, mit Zustimmung: **Neustart-Test I-2** ohne Umstecken, anschließend die lesende Diagnose wiederholen.
3. Danach, mit Zustimmung: **Umsteck- und Tauschtest I-3/I-1** (K6), mit Kennzeichnung der Kameras.
4. Paralleltest und Bandbreite (K3) erst nach diesen Schritten und nur nach Freigabe. Verbindlich sind sie nur am Dell.
