# M1b Vorphase: Neustart-Test am Windows-Haupt-PC (vorbereitet, noch nicht durchgeführt)

**Stand:** 20.10.2026 (Basis nach den Vergleichsaufnahmen erneut geprüft) · **Status:** **vorbereitet, nicht durchgeführt.**
- Den Neustart führt der Nutzer manuell durch, erst nach ausdrücklicher Freigabe. Claude Code startet Windows nicht neu.
- M1b ist nicht abgeschlossen.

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
