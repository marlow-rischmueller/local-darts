# M1b Vorphase: Neustart-Test am Windows-Haupt-PC

**Stand:** 20.10.2026 · **Status:** **durchgeführt (ein Neustart), nicht abgenommen.** Ergebnis in §6.
- Den Neustart hat der Nutzer manuell durchgeführt. Claude Code startet Windows nicht neu.
- M1b ist nicht abgeschlossen.
- **Kernergebnis:** DSHOW-Reihenfolge, Instanz-IDs und ContainerIds haben sich geändert, die LocationPaths nicht. Alle drei Kameras funktionieren mit ≈ 30 fps, ohne beschädigte Bilder in je 3 s.

**Ziel:** Offene Frage I-2 / O-25 beantworten: Bleiben Erkennung, Identität, Anschlussorte und DSHOW-Reihenfolge der drei OV9732 über einen Neustart gleich? Gilt nur für den Haupt-PC, **nicht für den Dell**.

## 1. Bedingungen
- Die drei Kameras bleiben an P9, P6 und A4 angeschlossen. **Nicht umstecken**, auch nicht während des Neustarts.
- Kein Hub, keine Treiber- oder Einstellungsänderung, keine neuen virtuellen Kameras. OBS bleibt, wie es ist.
- Raumlicht wie bei der Vergleichsaufnahme eingeschaltet. Die Szenen der Kameras möglichst unverändert lassen.
- Normaler Neustart über das Startmenü, kein Herunterfahren mit Schnellstart.
  - Hinweis: Nur ein echter Neustart startet USB-Geräte sicher neu. Beim Herunterfahren mit Windows-Schnellstart wird der Kernel nur in den Ruhezustand versetzt [Windows-Verhalten, nicht geprüft].
- Vor dem Neustart prüft der Nutzer, dass keine Anwendung eine Kamera geöffnet hat.

## 2. Vergleichsbasis vor dem Neustart
Gespeichert in `%USERPROFILE%\LocalDartsDiag\m1b\baseline_vor_neustart.json`, erhoben am 19.10.2026 um ≈ 23:58 Ortszeit. Letzter Systemstart laut Windows: 19.10.2026, 17:33:48.

| | **P9** | **A4** | **P6** |
|---|---|---|---|
| Kamera-Instanz (`MI_00`) | `USB\VID_0BDA&PID_5844&MI_00\6&3906C1B3&0&0000` | `…&MI_00\7&785EAF9&0&0000` | `…&MI_00\6&1715945&0&0000` |
| Verbundgerät | `USB\VID_0BDA&PID_5844\YHTEK` ¹ | `USB\VID_0BDA&PID_5844\6&240CC644&0&4` | `USB\VID_0BDA&PID_5844\5&222E27AA&0&6` |
| ContainerId | `{269CF862-CBD5-5ACA-89E9-145C451E1A30}` | `{7A96438F-CBD2-11F1-9480-7085C274F92E}` | `{7A96439D-CBD2-11F1-9480-7085C274F92E}` |
| LocationPath (Verbundgerät) | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(9)` | `PCIROOT(0)#PCI(1C04)#PCI(0000)#USBROOT(0)#USB(4)` | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(6)` |
| Status | OK | OK | OK |
| DSHOW-Index | 0 | 1 | 2 |
| Pipes im Ruhezustand | 1 | 1 | 1 |

¹ `Get-PnpDevice` schreibt die Instanz in Großbuchstaben (`YHTEK`); in [`01-…`](01-kameraidentifikation-haupt-pc.md) steht sie so, wie das Gerät die Seriennummer meldet (`YHTek`). Instanz-IDs sind unter Windows unabhängig von der Groß- und Kleinschreibung.

- DSHOW-Index 3 ist die OBS Virtual Camera (kein DevicePath).
- **Gültigkeit der Basis geprüft am 20.10.2026, ≈ 00:45 Ortszeit**, nach den Vergleichsaufnahmen aus [`05-…`](05-vergleich-gleiche-szene-bildfehler.md): `m1b_snapshot.py --compare` meldet „NO DIFFERENCES“, Systemstart weiterhin 17:33:48. Die Basis ist damit weiterhin gültig und vollständig für Identität, Ort, Container und DSHOW-Reihenfolge.
- **FPS-Vergleichswerte (maßgeblich, gleiche Szene, Licht an, 1280×720/30/MJPG):**

  | Kamera | Sitzung | FPS | beschädigte Bilder |
  |---|---|---|---|
  | P9 | `20261019T224236Z-a22f597e` | 29,55 | 1/90 |
  | A4 | `20261019T224253Z-6743801a` | 29,92 | 0/91 |
  | P6 | `20261019T224310Z-49386258` | 29,90 | 0/91 |

  Alle drei meldeten MJPG, mit 768 B/Mikroframe. Die älteren Werte (P9 28,4, A4/P6 15,0 fps; [`03-…`](03-wiederholung-licht-modi-belichtung.md) §2) galten für andere Szenen.
- **Wichtig für die Vergleichbarkeit:** Die Bildrate hängt von Szene und Licht ab (R-38). Ausrichtung und Raumlicht deshalb über den Neustart **nicht verändern**.
- Kameraeigenschaften vor dem Neustart ([`03-…`](03-wiederholung-licht-modi-belichtung.md) §8): AE-Priorität 1 und Power Line Frequency 60 Hz bei allen drei.

## 3. Ablauf nach dem Neustart (neue Sitzung)
Arbeitsverzeichnis `vision\`. Python aus `vision\.venv`. Skripte aus `%USERPROFILE%\LocalDartsDiag\m1b\`. Alle Schritte 1–4 lesen nur.

| Schritt | Prüfung | Befehl (PowerShell) | erwartet, wenn stabil |
|---|---|---|---|
| 1 | Systemstart und Kamerastatus | `Get-PnpDevice -PresentOnly \| Where-Object InstanceId -like 'USB\VID_0BDA&PID_5844*'` | 6 Einträge (3 Verbundgeräte, 3 Kameras), alle `OK` |
| 2 | **Identität, Ort, Container und DSHOW-Reihenfolge gegen die Vergleichsbasis** | `.venv\Scripts\python.exe "$HOME\LocalDartsDiag\m1b\m1b_snapshot.py" "$HOME\LocalDartsDiag\m1b\nach_neustart.json" --compare "$HOME\LocalDartsDiag\m1b\baseline_vor_neustart.json"` | `last boot` neuer als 17:33:48; „NO DIFFERENCES …“ |
| 3 | DSHOW-Zuordnung und OBS | `.venv\Scripts\python.exe "$HOME\LocalDartsDiag\m1b\precheck.py"` | `mapping 0=P9 1=A4 2=P6 3=OBS: OK`; OBS ohne DevicePath |
| 4 | Modustabellen unverändert | `.venv\Scripts\python.exe "$HOME\LocalDartsDiag\m1b\uvc_modes.py"` | an allen drei Ports 1002 Byte, `d237d341147a2e99`, „identical: True“ |
| 5 | **Einzeltests MJPG (Freigabe in der neuen Sitzung bestätigen)** | vorher prüfen, dass Kamera-App und OBS geschlossen sind; je Kamera nacheinander, Index aus Schritt 3; parallel `poll_pipes2.py 13` als Gegenprobe; `record -c cam_a=<i> --duration 3 --backend dshow --notes "M1b nach Neustart <Port> …"` (ohne Ausgabeumleitung) | je MJPG gemeldet, nur der Zielport streamt mit 768 B/Mikroframe; bei unveränderter Szene alle ≈ 30 fps (Tabelle §2) |
| 6 | Auswertung | `info`, `verify`, `replay` je Sitzung; `analyze_session.py`, `brightness.py`, `corrupt2.py` (mehrere Merkmale, [`05-…`](05-vergleich-gleiche-szene-bildfehler.md) §4); markierte Bilder visuell prüfen | alle Exit 0; Prüfsummen identisch; FPS und Helligkeit wie in §2; beschädigte Bilder je Kamera zählen, Lücken danach (O-28) |

**Zusätzlich sinnvoll** (beantwortet E-6 ohne Mehraufwand):
- P6 in Schritt 5 **vor** jeder Eigenschaftsabfrage aufnehmen.
- Die Eigenschaften (`camprops.py`) erst ganz am Ende und nur ohne Stream lesen.
- Damit zeigt sich, ob P6 nach einem frischen Start wieder regelmäßig 15 fps ohne Beschädigungen liefert.

## 4. Auswertung und Bewertung
| Ergebnis | Bewertung |
|---|---|
| alles gleich | Für **diesen** Rechner und **diesen** Neustart sind Instanz-IDs, ContainerIds, LocationPaths und DSHOW-Reihenfolge stabil. Das ist ein Einzelnachweis, keine Garantie, und gilt nicht für Umstecken und nicht für den Dell |
| DSHOW-Reihenfolge anders, PnP gleich | Index ist nicht neustartstabil. Bestätigt Empfehlung §8 in [`01-…`](01-kameraidentifikation-haupt-pc.md): Index bei jedem Start über den LocationPath neu auflösen |
| Instanz `YHTEK` an anderem Port | Bestätigt R-37: Die seriennummerbasierte Instanz hängt an der Erkennungsreihenfolge. Die Instanz-ID ist als Schlüssel ungeeignet |
| Kamera fehlt oder Status ≠ OK | Fehlerzustand dokumentieren. Keine Ersatzzuordnung, keine Treiberänderung. Erst Rücksprache |
| OBS vor einer echten Kamera | R-36 verschärft: Die Indexposition virtueller Kameras ist nicht stabil |
| FPS oder Bildinhalt anders als vorher | als Befund dokumentieren (Licht/Szene beachten). Keine Ursache ohne Nachweis behaupten |

## 5. Nicht Teil dieses Tests
Umstecken, Kameratausch, Hub, Paralleltest, Ändern von Kameraeinstellungen (AE-Priorität, Power Line Frequency), MSMF-Indexprüfung mit Öffnen der Kameras (nur bei gesonderter Freigabe), Dell.

## 6. Durchführung und Ergebnis (20.10.2026)
**Ablauf:**
- Der Nutzer hat Windows regulär neu gestartet. Die Kameras blieben angeschlossen und wurden nicht umgesteckt (Nutzerangabe).
- Systemstart laut Windows: **20.10.2026, 01:13:25**. Prüfungen ab ≈ 01:16, Aufnahmen 01:20–01:21 Ortszeit (19.10., 23:20 UTC).
- Bedingungen: Raumlicht an, Kameras weiter auf ungefähr dieselbe Szene wie in [`05-…`](05-vergleich-gleiche-szene-bildfehler.md) gerichtet (Nutzerangabe).
- Vor jeder Aufnahme geprüft: kein OBS- und kein Kamera-App-Prozess, Dienst `FrameServer` gestoppt.
- Rechner: Haupt-PC, **nicht der Dell**. Python 3.13.16, OpenCV 4.14.0, Commit `8fe1af5` mit sauberer Arbeitskopie. Produktionscode und Format v1 unverändert. Keine Treiber, Einstellungen oder Anschlüsse verändert.

### 6.1 Geräte nach dem Neustart (Schritte 1–4)
`m1b_snapshot.py --compare` meldet Unterschiede. Der neue Zustand ist in `%USERPROFILE%\LocalDartsDiag\m1b\nach_neustart.json` gespeichert.

| | **P9** (Intel) ¹ | **A4** (ASMedia) ¹ | **P6** (Intel) ¹ |
|---|---|---|---|
| LocationPath (Verbundgerät) | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(9)`, **unverändert** | `PCIROOT(0)#PCI(1C04)#PCI(0000)#USBROOT(0)#USB(4)`, **unverändert** | `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(6)`, **unverändert** |
| LocationInfo | `Port_#0009.Hub_#0002`, unverändert | `Port_#0004.Hub_#0001`, unverändert | `Port_#0006.Hub_#0002`, unverändert |
| Verbundgerät vorher → nachher | `…\YHTEK` → **`…\5&222E27AA&0&9`** (neu, ortsbasiert) | `…\6&240CC644&0&4` → **`…\YHTEK`** | `…\5&222E27AA&0&6`, unverändert |
| Kamera-Instanz (`MI_00`) vorher → nachher | `6&3906C1B3&0&0000` → **`6&399E6B34&0&0000`** (neu) | `7&785EAF9&0&0000` → **`6&3906C1B3&0&0000`** (bisher P9) | `6&1715945&0&0000`, unverändert |
| ContainerId vorher → nachher | `{269CF862-…}` → **`{AFC27941-CC12-11F1-9481-7085C274F92E}`** (neu) | `{7A96438F-…}` → **`{269CF862-…}`** (bisher P9) | `{7A96439D-…}`, unverändert |
| erste Installation der jetzigen Instanz | **20.10. 01:13:43** (neu angelegt, Kernel-PnP 400/410) | 19.10. 17:38:03 | 19.10. 19:16:03 |
| letzte Ankunft | 01:13:43 | **01:13:38** | 01:13:43 |
| Treiberschlüssel Verbundgerät / Kamera | `…\0019` / `…\0004` (neu) | `…\0016` / `…\0001` | `…\0018` / `…\0003` |
| Status | OK | OK | OK |
| Seriennummer per Hub-Abfrage (`usb_desc.py`) | fehlgeschlagen | **„YHTek“** | fehlgeschlagen |
| **DSHOW-Index vorher → nachher** | 0 → **2** | 1 → **0** | 2 → **1** |
| Pipes im Ruhezustand | 1 | 1 | 1 |

¹ *Korrektur 20.10.2026:* Die Tabelle nannte hier „Mitte“, „rechts“ und „links“. Das war die ungeprüft übernommene Nutzerangabe vom Sitzungsbeginn. Nach späterer Klarstellung des Nutzers zeigt P9 die Perspektive der physisch **LINKEN** Kamera. Die Lage der Kameras an A4 und P6 ist ungeprüft ([`07-…`](07-tauschtest-p9-a4.md) §9). Messwerte unverändert.

Weitere Befunde:
- **Anzahl und Status:** 3 Verbundgeräte und 3 Kameras vorhanden, alle `OK`. Keine Kamera fehlt.
- **Alte A4-Instanzen** (`…\6&240CC644&0&4`, `…&MI_00\7&785EAF9&0&0000`) bleiben als „nicht vorhanden“ in der Registrierung (Status `Unknown`).
- **OBS Virtual Camera:** weiterhin DSHOW-Index 3, ohne DevicePath.
- **Modustabellen** (`uvc_modes.py`): an allen drei Ports 1002 Byte, `d237d341147a2e99`, identisch.
- **Controller:** unverändert, P9 und P6 am Intel-, A4 am ASMedia-Controller.
- `precheck.py` meldet erwartungsgemäß `MISMATCH`, weil es die alte Zuordnung fest enthält. Für die Aufnahmen wurde der Index je Port **neu aufgelöst**:
  - DirectShow-Liste wie in `precheck.py` gelesen,
  - Zuordnung Instanz → Port aus `nach_neustart.json`,
  - Hilfsskript nur im Sitzungsverzeichnis von Claude Code, nicht im Repository.

### 6.2 Bewertung der Identifikatoren
| Merkmal | über diesen Neustart |
|---|---|
| LocationPath, LocationInfo, Controller je Port | **stabil** |
| ortsbasierte Instanz an P6 (mit ContainerId) | stabil |
| seriennummerbasierte Instanz `YHTEK` | **gewandert** von P9 zu A4 |
| Instanz und ContainerId an P9 | **neu angelegt**, mit neuer Treiberinstallation |
| Instanz und ContainerId an A4 | durch `YHTEK` ersetzt; die alte ortsbasierte Instanz ist nicht vorhanden |
| DSHOW-Reihenfolge der echten Kameras | **geändert** (0 = A4, 1 = P6, 2 = P9) |
| DSHOW-Index der OBS Virtual Camera | stabil (3) |

**Nachgewiesen (Haupt-PC, dieser eine Neustart):**
- **Weder DSHOW-Index noch Instanz-ID noch ContainerId sind neustartstabil.** Stabil geblieben ist je Port nur der LocationPath. Das bestätigt die Empfehlung in [`01-…`](01-kameraidentifikation-haupt-pc.md) §8: Rolle über den LocationPath, Index bei jedem Start neu auflösen.
- **Folge eines gespeicherten Index:** DSHOW-Index 0 öffnete vor dem Neustart die Kamera an P9, jetzt die an A4 *(ursprünglich „die mittlere Kamera, jetzt die rechte“; Positionsangaben korrigiert, siehe ¹)*. Mit einem gespeicherten Index wäre still die falsche Kamera verwendet worden. Dasselbe gilt für die Instanz `…&MI_00\6&3906C1B3&0&0000`: Sie gehört jetzt zur Kamera an A4.
- **R-37 bestätigt:** Die Instanz `YHTEK` hängt weder an einem Port noch an einer bestimmten Kamera.
- **I-1 teilweise beantwortet:** Auch die Kamera an A4 meldet die Seriennummer „YHTek“. Belege: Windows hat ihr die seriennummerbasierte Instanz gegeben, und die Hub-Abfrage liefert jetzt an A4 „YHTek“. Damit ist für die Kameras an P9 und A4 belegt, dass sie dieselbe Seriennummer melden. Für P6 ist das weiter nur plausibel.

**Gestützt, nicht bewiesen [Schluss]:**
- **Wer `YHTEK` erhält:** Die Kamera an A4 (ASMedia) kam 5 s vor P6 und P9 (Intel) an (01:13:38 bzw. 01:13:43) und erhielt `YHTEK`. Das passt zur Annahme, dass die zuerst erkannte Kamera die seriennummerbasierte Instanz bekommt. Ob die ASMedia-Kamera bei jedem Start zuerst erkannt wird, ist offen.
- **DSHOW-Reihenfolge:** Vorher und nachher entspricht sie der Reihenfolge der ersten Installation der jeweiligen Kamera-Instanz (Treiberschlüssel vorher `\0001`, `\0002`, `\0003`, jetzt `\0001`, `\0003`, `\0004`), nicht Port oder Controller. Das sind zwei Beobachtungen, der Mechanismus ist nicht belegt.
- **Ortsbasierte IDs:** Die ID an P6 blieb gleich, die neue ID an P9 folgt demselben Muster (`5&222E27AA&0&<Port>`). Ortsbasierte IDs sind damit vermutlich je Port reproduzierbar. Eine Kamera erhält sie aber nur, wenn sie nicht `YHTEK` bekommt.

**Physische Kamera je Port:** Jeder Port zeigt dieselbe Szene wie vor dem Neustart (§6.4). Zusammen mit der Nutzerangabe „nicht umgesteckt“ hängt an jedem Port dieselbe physische Kamera wie vorher. Welche **Lage in der Glasschale** das ist, belegt der Bildvergleich nicht (siehe ¹).

### 6.3 Einzeltests (Schritte 5–6)
Je Kamera nacheinander, `record -c cam_a=<i> --duration 3 --backend dshow` (Standard 1280×720, 30 fps, MJPG, PNG-Stufe 3), ohne Ausgabeumleitung. Parallel lief `poll_pipes2.py 13` als Gegenprobe. Reihenfolge P9, A4, P6. Keine Eigenschaftsabfragen vorher oder danach.

| | **P9** `20261019T232001Z-21b69d6b` | **A4** `20261019T232019Z-a5e21961` | **P6** `20261019T232040Z-b72142b1` |
|---|---|---|---|
| DSHOW-Index (neu aufgelöst) | 2 | 0 | 1 |
| Gegenprobe Hub | nur Port 9 streamte, zuletzt 768 B/Mikroframe | nur A4, 768 B | nur P6, 768 B |
| gemeldet | 1280×720, 30 fps, MJPG; `set()` alle `True` | dito | dito |
| tatsächliche Bildgröße | 1280×720, 3 Kanäle | dito | dito |
| **gemessene FPS** | **29,95** | **29,79** | **29,79** |
| Bildabstände min / Median / max | 13,2 ¹ / 32,1 / 48,1 ms | 29,0 / 32,0 / 48,7 ms | 29,5 / 32,0 / 48,1 ms |
| Abstände > 1,5 Perioden (Lücken) | 0 | 0 | 0 |
| gelesene / gespeicherte Frames | 91 / 91 | 91 / 91 | 91 / 91 |
| Lesefehler / ungültig / `buffer_full` | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| bitgleiche Folgebilder | 0 | 0 | 0 |
| Schwarz- / fast schwarze Bilder | 0 / 0 | 0 / 0 | 0 / 0 |
| Helligkeit (Grauwert je Bild, min / Median / max) | 160,2 / 160,4 / 160,5 | 166,9 / 167,0 / 167,2 | 168,3 / 168,4 / 168,5 |
| Helligkeitsverteilung (Perzentile 1 / 5 / 25 / 50 / 75 / 95 / 99 %) | 41 / 54 / 159 / 166 / 187 / 193 / 205 | 54 / 144 / 157 / 168 / 182 / 189 / 191 | 129 / 146 / 155 / 164 / 184 / 192 / 198 |
| **beschädigte Bilder** (`corrupt2.py`) | **0 / 91** (höchste Farbabweichung 0,9) | 0 / 91 (1,0) | 0 / 91 (0,7) |
| PNG-Speicherzeit Mittel / max | 43,9 / 49,7 ms | 40,8 / 44,7 ms | 41,2 / 44,1 ms |
| max. Pufferauslastung | 22/60 | 17/60 | 17/60 |
| `info` / `verify` / `replay` | Exit 0 / Exit 0, Prüfsumme stimmt / Exit 0, Prüfsumme identisch | dito | dito |

¹ Erster Abstand nach Bild 0 (Anlauf), danach alle ≥ 29 ms. Die Abstände sind wie bisher in ≈ 16-ms-Stufen quantisiert (R-40): je Sitzung 80 × ≈ 32 ms, 9 × ≈ 48 ms.

Zum Öffnen:
- Wie vor dem Neustart wechselte der Port beim Öffnen mehrmals zwischen 0, 1 und 2 Pipes, kurz auch mit 3072 B, bevor 768 B/Mikroframe stand.
- Das **erste Öffnen nach dem Neustart** (P9) dauerte ≈ 3,9 s vom Aufnahmestart bis zum ersten Streamingzustand, bei A4 und P6 ≈ 0,6 s. Das stammt aus dem Pipe-Protokoll, enthält den Python-Start und ist nur indikativ. Es passt zu M1a §16.2 (erstes Öffnen 4,87 s).

### 6.4 Vergleich vor/nach dem Neustart
| Kamera | FPS vorher → nachher | beschädigt vorher → nachher | Helligkeit (Median) vorher → nachher | Szene: Korrelation zum eigenen Port vorher / höchste zu einem fremden Port |
|---|---|---|---|---|
| P9 | 29,55 → 29,95 | 1 / 90 → 0 / 91 | 164,1 → 160,4 | 0,89 / 0,20 |
| A4 | 29,92 → 29,79 | 0 / 91 → 0 / 91 | 168,6 → 167,0 | 0,84 / 0,37 |
| P6 | 29,90 → 29,79 | 0 / 91 → 0 / 91 | 170,7 → 168,4 | 0,91 / 0,47 |

- Vorher-Sitzungen: `20261019T224236Z-a22f597e` (P9), `…224253Z-6743801a` (A4), `…224310Z-49386258` (P6).
- **Szenenvergleich:** Median aus jedem zehnten Bild, Graustufen auf 160×90 verkleinert, Korrelation. Zusätzlich eine Gegenüberstellung visuell geprüft (nicht gespeichert im Repository). P9 zeigt vorher und nachher den dunklen Fensterbereich oben links. Bei A4 ist eine leichte Verschiebung des Bildausschnitts möglich (niedrigste Korrelation, Kante oben).
- **Bewertung:** Alle drei Kameras liefern nach dem Neustart bei gleicher Szene ≈ 30 fps. Die Unterschiede von 0,1–0,4 fps liegen im Bereich der quantisierten Zeitstempel. Die Helligkeit ist 1–4 Graustufen niedriger, passend zu leicht anderem Licht. Eine Ursache ist nicht belegt.

### 6.5 Bildbeschädigungen, besonders an P9
- **Nach dem Neustart:** in keiner der drei Aufnahmen beschädigte Bilder, auch keine Lücken. An P9 lag die höchste Farbabweichung bei 0,9 Graustufen. Das beschädigte Bild vor dem Neustart lag bei 37,7.
- **Das belegt nicht, dass die Ursache behoben ist:**
  - Bisher waren an P9 9 von 341 Bildern beschädigt (≈ 2,6 %), in 4 von 5 Sitzungen. Schon vor dem Neustart war eine P9-Sitzung fehlerfrei (`165333Z`, 0/66).
  - Bei unabhängigen Fehlern mit dieser Rate wäre eine fehlerfreie Sitzung mit 91 Bildern in ≈ 9 % der Fälle zu erwarten (0,974⁹¹). Diese Rechnung ist nur eine grobe Einordnung, weil die Fehler gehäuft auftreten können.
- **Bestätigt bleibt:** P9 hat vor dem Neustart wiederholt beschädigte Bilder geliefert, mit Lücken danach (OpenCV), und die Windows-Kamera-App zeigte Streifen an P9 ([`05-…`](05-vergleich-gleiche-szene-bildfehler.md) §4, §5.1).
- **Hypothesen unverändert offen:** Übertragung über USB, Kamera bzw. Firmware, Kabel und Port. Neu und offen: Der Fehler könnte an einen Zustand gebunden sein, den der Neustart zurückgesetzt hat. Dazu zählen Treiber, Controller und das Wiederanschließen um 19:15:03. Eine Sitzung bestätigt oder widerlegt das nicht.
- **Zu beachten:** P9 läuft jetzt unter einer neuen Windows-Instanz mit neuer Treiberinstallation. Kamera, Kabel und Port sind unverändert. Ein Einfluss der Instanz wird nicht angenommen [Annahme], ist aber nicht ausgeschlossen.
- Die Windows-Kamera-App wurde nach dem Neustart nicht geprüft.

### 6.6 Nicht geprüft
- MSMF-Reihenfolge (nur mit Öffnen der Kameras möglich, nicht freigegeben).
- Kameraeigenschaften (AE-Priorität, Power Line Frequency): nicht erneut gelesen.
- Windows-Kamera-App nach dem Neustart.
- Weitere Neustarts, Kaltstart, Herunterfahren mit Schnellstart, Umstecken.
- Paralleltest, Hub, Dell.
