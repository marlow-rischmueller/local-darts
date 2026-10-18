# Aufnahmeformat v1 (`localdarts-recording`, `format_version = 1`)

**Status:** Entwurf, umgesetzt in M1a Schritt 1 (18.10.2026); in Schritt 2 (18.10.2026) um optionale Felder für Live-Aufnahmen ergänzt (§3a), ohne Versionswechsel · **Implementierung:** `vision/src/localdarts_vision/recording/` · **Tests:** `vision/tests/`

Das Format speichert Bildfolgen von 1–3 (technisch: beliebig vielen) Kameras samt Metadaten und Zeitstempeln, sodass sie plattformunabhängig (macOS, Windows) und bitgenau wieder an eine Erkennungspipeline übergeben werden können. Es ist bewusst **kein eigenes Videoformat**, sondern ein Verzeichnis aus Standarddateien: JSON, CSV und PNG.

## 1. Verzeichnisaufbau
```text
<datenstamm>/                     # vom Aufrufer vorgegeben, außerhalb des Git-Repositorys
  <session_id>/                   # Aufnahmeverzeichnis einer Sitzung
    session.json                  # Metadaten der Sitzung (UTF-8, JSON)
    <camera_id>/                  # ein Verzeichnis je logischer Kamera, z. B. cam_a
      frames.csv                  # Bildindex: eine Zeile je Bild bzw. Leseversuch
      00000000.png                # Bilder, verlustfrei
      00000001.png
      ...
```
- Der Datenstamm wird immer vom Aufrufer übergeben. Im Code gibt es keinen voreingestellten oder betriebssystemspezifischen Pfad. Die Kommandozeile liest ihn aus `--data-dir` oder, falls nicht angegeben, aus der Umgebungsvariable `LOCALDARTS_DATA_DIR`; ist beides nicht gesetzt, bricht `record` mit einer Meldung ab. Datenstämme innerhalb eines Git-Repositorys lehnt die Kommandozeile ab (siehe `vision/README.md`).
- Ein Aufnahmeverzeichnis ist **in sich geschlossen** und lässt sich verschieben, kopieren oder zwischen macOS und Windows austauschen. Alle Pfade darin sind relativ (Abschnitt 5).

## 2. Bezeichner
| Bezeichner | Regel | Beispiel |
|---|---|---|
| `camera_id` (logische Kamera-ID) | `^[a-z0-9][a-z0-9_-]{0,31}$`, nur Kleinbuchstaben (eindeutig auch auf Dateisystemen ohne Groß-/Kleinschreibung), keine unter Windows reservierten Namen (`con`, `nul`, `com1` …) | `cam_a`, `links` |
| `session_id` | `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`, ebenfalls keine reservierten Namen. Standard: UTC-Startzeit + 8 Hex-Zeichen Zufall | `20261018T160312Z-3f9a1c2b` |

Die logische Kamera-ID beschreibt die **Rolle** der Kamera (z. B. Montageposition), nicht das Gerät. Die Zuordnung zum Gerät steht in `device`. Die Live-Quelle (M1a Schritt 2) trägt dort OpenCV-Geräteindex und Backend ein (§3a); ein USB-Pfad oder Gerätename folgt frühestens in M1b, weil OpenCV ihn nicht liefert.

## 3. `session.json`
Beispiel einer abgeschlossenen synthetischen Sitzung (gekürzt):
```json
{
  "format": "localdarts-recording",
  "format_version": 1,
  "session_id": "20261018T160312Z-3f9a1c2b",
  "status": "complete",
  "purpose": "reference",
  "created_utc": "2026-10-18T16:03:12.123456Z",
  "closed_utc": "2026-10-18T16:03:14.551020Z",
  "clock": {
    "source": "synthetic",
    "unit": "ns",
    "t0_mono_ns": 0,
    "details": { "simulated": true }
  },
  "tool": { "name": "localdarts-vision", "version": "0.1.0",
            "git": { "commit": "e3a9a75…", "dirty": true } },
  "host": { "os": "Darwin", "os_release": "25.6.0", "os_version": "…", "machine": "arm64",
            "python": "3.11.17", "numpy": "2.4.6", "opencv": "4.14.0" },
  "cameras": [
    {
      "id": "cam_a",
      "position": null,
      "width": 64, "height": 48, "pixel_format": "bgr24",
      "fps_nominal": 30.0,
      "device": { "kind": "synthetic" },
      "requested": { "width": 64, "height": 48, "fps": 30.0 },
      "parameters": { "generator": "noise-marker-v1", "seed": 0, "…": "…" },
      "storage": { "format": "png", "lossless": true, "png_compression": 3,
                   "dir": "cam_a", "index": "cam_a/frames.csv" },
      "frames": { "total": 10, "missing": 0, "t_rel_first_ns": 0, "t_rel_last_ns": 300000000 }
    }
  ],
  "notes": ""
}
```

| Feld | Typ | Bedeutung |
|---|---|---|
| `format` | string | immer `"localdarts-recording"` |
| `format_version` | int | Formatversion; Leser lehnen unbekannte Versionen ab |
| `session_id` | string | Sitzungs-ID, gleich dem Verzeichnisnamen beim Schreiben |
| `status` | string | `recording` (geöffnet **oder** abgestürzt), `complete` (regulär beendet), `aborted` (nach einem Fehler sauber geschlossen; Daten konsistent) |
| `purpose` | string | `reference` oder `diagnostic` (Abschnitt 6) |
| `created_utc` | string | Wanduhrzeit in UTC beim Sitzungsbeginn, ISO 8601 mit Mikrosekunden und `Z` |
| `closed_utc` | string \| null | Wanduhrzeit in UTC beim Schließen; `null`, solange `status = recording` |
| `clock.source` | string | Herkunft der Zeitstempel: `perf_counter_ns` (Live, vorgesehen), `synthetic` (Testquelle) |
| `clock.unit` | string | immer `"ns"` |
| `clock.t0_mono_ns` | int | Stand der Sitzungsuhr beim Sitzungsbeginn |
| `clock.details` | object | Eigenschaften der Uhr, z. B. Implementierung und Auflösung (`time.get_clock_info`) |
| `tool` | object | Name und Version des Werkzeugs; `git.commit`/`git.dirty`, sofern aus einem Git-Checkout ausgeführt, sonst `git: null` |
| `host` | object | Betriebssystem, Architektur, Python-, NumPy- und OpenCV-Version. **Bewusst ohne Hostnamen und Benutzernamen** |
| `cameras[]` | array | ein Eintrag je logischer Kamera, Reihenfolge = Kamerareihenfolge |
| `cameras[].width/height` | int | Bildabmessungen in Pixeln (für alle Bilder dieser Kamera identisch) |
| `cameras[].pixel_format` | string | `bgr24` (H×W×3, uint8, OpenCV-Kanalfolge) oder `gray8` (H×W, uint8) |
| `cameras[].fps_nominal` | number \| null | von der Quelle gemeldete Bildrate (**nicht gemessen**) |
| `cameras[].position` | string \| null | optionale Montageposition |
| `cameras[].device` | object | Gerät/Backend (frei strukturiert; keine Dateipfade oder Benutzernamen) |
| `cameras[].requested` | object | angeforderte Aufnahmeparameter (z. B. Breite, Höhe, FPS, FourCC) |
| `cameras[].parameters` | object | tatsächliche bzw. weitere Aufnahmeparameter (bei Live z. B. FourCC, Backend, Belichtung) |
| `cameras[].storage` | object | Speicherform (Abschnitt 6) und relative Pfade `dir`, `index` |
| `cameras[].frames` | object \| null | Zähler (`total`, `missing`) und relative Zeit des ersten und letzten Bildes; `null`, solange `status = recording` |
| `notes` | string | freier Kommentar |
| `sequence_digest` | object, optional | Prüfsumme je Kamera, §3a |
| `capture` | object, optional | Erfassungsstatistik der Quelle, §3a |

## 3a. Optionale Felder für Live-Aufnahmen (ab M1a Schritt 2, kein Versionswechsel)
Die Felder sind nach §10 rückwärtskompatibel. Ältere v1-Aufnahmen ohne diese Felder bleiben gültig. Ein v1-Leser ohne Kenntnis der Felder ignoriert sie. Der aktuelle Leser prüft ihren Typ, wenn sie vorhanden sind. Beide Felder werden erst beim Schließen geschrieben und fehlen deshalb nach einem Absturz (`status = recording`).

**`sequence_digest`** (vom Recorder, wenn `sequence_digest=True`; in der Kommandozeile Standard):
```json
"sequence_digest": { "algorithm": "sha256-frames-v1",
                     "cameras": { "cam_a": "<64 Hex-Zeichen>" } }
```
SHA-256 je Kamera über alle Frames in Bildnummernreihenfolge. Je Frame gehen ein: die Zeile `"<frame_index>,<status>,<t_mono_ns>\n"` (fehlender Frame) bzw. `"<frame_index>,<status>,<t_mono_ns>,<H>x<W>[x<C>],<dtype>\n"` gefolgt von den rohen Bilddaten (C-Reihenfolge). Gleiche Prüfsumme bei Aufnahme und Replay belegt identische Reihenfolge, identische Zeitstempel und bitgenau identische Bilder je Kamera. Die Verschränkung der Kameras untereinander geht nicht ein: Bei gleichen Zeitstempeln zweier Kameras ist sie nicht eindeutig; der Replay ordnet dann nach Kamerareihenfolge.

**`capture`** (von der Quelle über `FrameSource.capture_summary()`; nur Live-Quelle):
```jsonc
"capture": {
  "source": "opencv-videocapture",
  "timestamp": "Übernahmezeitpunkt in der Anwendung (Rückkehr von VideoCapture.read), nicht Belichtungszeitpunkt",
  "stop_reason": "duration",            // frame_limit | duration | stop_requested | interrupted | error | closed
  "error": null,                        // Fehlermeldung, wenn stop_reason = error
  "limits": { "frames_per_camera": null, "duration_s": 2.0 },
  "buffer": { "max_images": 60, "max_pending": 1084, "peak_images": 12, "peak_pending": 12 },
  "cameras": { "cam_a": {
      "read_attempts": 61,
      "delivered": { "ok": 60, "read_failed": 1, "invalid_frame": 0, "buffer_full": 0 },
      "delivered_total": 61,
      "discarded_on_close": 0,          // gelesen, aber wegen Abbruch nicht mehr gespeichert
      "lost_overrun": 0,                // Puffer auch für fehlende Frames voll → Abbruch
      "pickup_timing": { "ok_frames": 60, "fps_measured": 29.98, "interval_ms_mean": 33.36,
                         "interval_ms_min": 20.1, "interval_ms_max": 49.8 },
      "released": true, "reader_stuck": false } }
}
```
- `delivered` schlüsselt die Frames der Indexdatei nach Ursache auf: Alle Nicht-`ok`-Ursachen stehen in `frames.csv` als `missing`. Bei `status = complete` gilt `delivered_total = cameras[].frames.total` und `delivered.ok = total − missing`. `verify` prüft das.
- `pickup_timing` ist aus den Übernahmezeitpunkten **gemessen**, nicht vom Treiber gemeldet. Es beschreibt den Takt, in dem Bilder in der Anwendung ankamen, nicht die Belichtung.

**Live-Einträge in `cameras[]`:**
| Feld | Inhalt bei der Live-Quelle |
|---|---|
| `device` | `{"kind": "opencv", "index": 0, "backend_requested": "auto", "backend": "AVFOUNDATION"}`. `backend` ist der Name, den OpenCV für das geöffnete Gerät meldet |
| `requested` | angeforderte Werte `width`, `height`, `fps`, `fourcc`, `backend` (`null` = nicht angefordert) |
| `parameters.reported` | vom Backend **gemeldete** Werte nach dem Anfordern (`width`, `height`, `fps`, `fourcc`, `fourcc_raw`). Das ist kein Nachweis des tatsächlichen Modus |
| `parameters.set_accepted` | Rückgabewert von `VideoCapture.set()` je angeforderter Eigenschaft. Auch `true` beweist nicht, dass der Modus umgesetzt wurde |
| `parameters.frame_size` | Größe des ersten tatsächlich gelesenen Bildes. Daraus stammen `width`, `height` und `pixel_format` der Kamera |
| `parameters.probe` | Leseversuche beim Öffnen bis zum ersten gültigen Bild (das Probebild wird nicht gespeichert) |
| `fps_nominal` | vom Backend gemeldete Bildrate (`null`, wenn ≤ 0 gemeldet) – **nicht gemessen** |

## 4. `frames.csv` (je Kamera)
UTF-8, Trennzeichen `,`, Zeilenende `\n` (unabhängig vom Betriebssystem), Kopfzeile Pflicht:
```text
frame_index,status,t_mono_ns,t_rel_ns,file
0,ok,0,0,cam_a/00000000.png
1,ok,33333333,33333333,cam_a/00000001.png
2,missing,66666666,66666666,
3,ok,99999999,99999999,cam_a/00000003.png
```
| Spalte | Bedeutung |
|---|---|
| `frame_index` | Bildnummer je Kamera, lückenlos ab 0; **jeder Leseversuch zählt**, auch fehlgeschlagene |
| `status` | `ok` (Bild gespeichert) oder `missing` (die Quelle hat kein Bild geliefert, z. B. Lesefehler) |
| `t_mono_ns` | Zeitstempel in der Sitzungsuhr (Abschnitt 7), je Kamera nicht fallend |
| `t_rel_ns` | `t_mono_ns − clock.t0_mono_ns`, also die Zeit seit Sitzungsbeginn (≥ 0, redundant zur Konsistenzprüfung) |
| `file` | relativer Pfad des Bildes zum Aufnahmeverzeichnis; leer bei `missing` |

Fehlende Frames werden **explizit** als Zeile mit `status = missing` geführt und beim Replay als Frame ohne Bild geliefert. Sie werden nie durch ein anderes Bild ersetzt oder interpoliert.

## 5. Pfadregeln (plattformunabhängig)
- Alle gespeicherten Pfade sind **relativ zum Aufnahmeverzeichnis** und verwenden `/` als Trenner, auch unter Windows.
- Verboten sind absolute Pfade (`/…`, `C:…`, `\\server\…`), Backslashes, `:`, `..`, `.`, leere Bestandteile und Zeichen außerhalb von `[A-Za-z0-9._-]`. Leser prüfen das und lehnen Verstöße ab.
- Bilder einer Kamera liegen im Verzeichnis `storage.dir` dieser Kamera.
- Der Leser setzt Pfade über die Plattformbibliothek zusammen (`Path.joinpath`), nie über Zeichenkettenverkettung.
- Bilddateien werden im Speicher kodiert bzw. dekodiert (`cv2.imencode`/`cv2.imdecode`) und über Python gelesen bzw. geschrieben, weil `cv2.imread`/`cv2.imwrite` unter Windows keine Nicht-ASCII-Pfade unterstützen. Datenstamm-Pfade mit Umlauten und Leerzeichen sind getestet (auf macOS).

## 6. Referenz- und Diagnoseaufnahmen, Speicherform
| `purpose` | Zweck | Anforderung an die Speicherung |
|---|---|---|
| `reference` | fairer Vergleich von Erkennungsverfahren, Regressionstests, Ground-Truth-Datensätze | **verlustfrei**: Die Bilder sind bitgenau so gespeichert, wie die Quelle sie geliefert hat (bei Live-Kameras: nach der Dekodierung durch OpenCV/Treiber). Leser lehnen `reference` mit `lossless = false` ab |
| `diagnostic` | Fehleranalyse, kompakte Mitschnitte | darf verlustbehaftet sein (z. B. MJPEG); in v1 noch nicht implementiert |

**Speicherform in v1:** ausschließlich `storage.format = "png"` (verlustfrei, `png_compression` 0–9, Standard 3; der Wert beeinflusst nur Dateigröße und Rechenzeit, nicht die Bilddaten). Weitere Speicherformen (MJPEG/AVI, Durchreichen der Kamera-MJPEG-Daten) werden erst nach Messungen mit echten Kameradaten ergänzt (offene Frage O-20). Sie bekommen dann eigene `storage.format`-Werte; der Leser lehnt bis dahin unbekannte Formate ab.

**Hinweis zu „unverändert“:** Auch eine PNG-Referenzaufnahme enthält bei Live-Kameras die Bilder **nach** der Dekodierung durch Treiber/OpenCV (z. B. aus MJPEG). Die Kompressionsartefakte der Kamera selbst bleiben also enthalten. Es kommt nur keine weitere Verlustquelle hinzu.

## 7. Zeitstempel und Synchronisation
| Wert | Wo | Bedeutung |
|---|---|---|
| `created_utc` | `session.json` | Wanduhr (UTC) beim Sitzungsbeginn. **Nur zur Einordnung** (Datum, Uhrzeit); nicht für Zeitdifferenzen verwenden |
| `clock.t0_mono_ns` | `session.json` | Stand der monotonen Sitzungsuhr beim Sitzungsbeginn, unmittelbar nach `created_utc` abgelesen |
| `t_mono_ns` | `frames.csv` | monotoner Zeitstempel je Bild in derselben Sitzungsuhr für **alle** Kameras einer Sitzung; Nullpunkt beliebig, nur innerhalb der Sitzung vergleichbar |
| `t_rel_ns` | `frames.csv` | Zeit seit Sitzungsbeginn = `t_mono_ns − t0_mono_ns` |

- **Uhr:** Live-Quellen verwenden `time.perf_counter_ns()` (`clock.source = "perf_counter_ns"`, umgesetzt in M1a Schritt 2), **nicht** `time.monotonic_ns()`. Unter Windows hat `time.monotonic()` bis einschließlich Python 3.12 laut Python-Dokumentation nur ca. 15,6 ms Auflösung (GetTickCount64); erst Python 3.13 wechselt auf QueryPerformanceCounter. Bei 30 fps (≈ 33 ms je Bild) wäre das zu grob. Die tatsächlich verwendete Uhr und ihre Auflösung stehen in `clock.details`. [Doku; auf dem Dell in M1b prüfen]
- **Bedeutung des Zeitstempels:** Zeitpunkt, an dem das Bild von der Quelle **abgeholt** wurde, nicht der Belichtungszeitpunkt. Bei der Live-Quelle ist das der Moment unmittelbar nach der Rückkehr von `VideoCapture.read()` im Lesethread. Zeitstempel und Einreihen in den Puffer geschehen unter einer gemeinsamen Sperre; deshalb ist die Ausgabe über alle Kameras zeitlich sortiert. Puffer in Treiber und Kamera verschieben den Zeitpunkt um unbekannte, möglicherweise je Kamera unterschiedliche Beträge. Das wird in M1b gemessen. Der erste Frame nach dem Start kann ein im Treiber gepuffertes, älteres Bild sein.
- **Ungefähre Wanduhrzeit eines Bildes:** `created_utc + t_rel_ns`. Das ist nur eine Näherung, weil die Wanduhr während der Sitzung verstellt werden kann.
- **Keine Synchronitätsbehauptung:** Die drei Kameras haben keine Hardware-Synchronisation. Das Format speichert je Kamera unabhängige Zeitstempel und behauptet keine Gleichzeitigkeit.

**Zeitbasierte Zuordnung beim Replay** (`ReplaySource.frame_sets(tolerance_ns)`, Implementierung `sync.py`):
1. Das Fenster beginnt beim frühesten noch nicht zugeordneten Frame (Anker).
2. Jede Kamera steuert ihren nächsten noch nicht zugeordneten Frame bei, wenn er höchstens `tolerance_ns` nach dem Anker liegt.
3. Jeder Frame gehört zu genau einem Frame-Satz. Es wird nichts verdoppelt, verworfen oder ersetzt.
4. Kameras ohne Frame im Fenster oder mit fehlendem Frame stehen in `FrameSet.missing`.
5. `FrameSet.skew_ns` (Spanne der Zeitstempel) und `FrameSet.offset_ns(cam)` legen die zeitliche Abweichung offen.

Ist `tolerance_ns` kleiner als die halbe Bildperiode, wird stets der zeitlich nächste Frame gewählt. Eine Zuordnung über Bildnummern ist bewusst nicht vorgesehen: Bei Frame-Verlust würde sie falsche Bilder kombinieren.

## 8. Schreibreihenfolge und Absturzverhalten
1. `open()`: Verzeichnis anlegen (ein vorhandenes wird **nie** überschrieben), `session.json` mit `status = recording` schreiben, je Kamera `frames.csv` mit Kopfzeile anlegen.
2. Je Frame: PNG erst als `*.png.tmp` schreiben, dann atomar umbenennen. **Danach** die Indexzeile anhängen und den Puffer leeren (kein `fsync` je Frame).
3. `close()`: Indexdateien per `fsync` sichern; Zähler, `closed_utc` und `status = complete` (bzw. `aborted`) setzen; `session.json` atomar ersetzen.

Nach einem Absturz bleibt `status = recording`. Möglich sind dann höchstens eine unvollständige letzte Indexzeile und eine verwaiste PNG- oder `.tmp`-Datei, aber **nie eine Indexzeile ohne Bild**. Solche Sitzungen liest der Replay nur mit `allow_incomplete=True` und verwirft dabei die unvollständige letzte Zeile.

## 9. Prüfungen beim Lesen
Der Replay prüft beim Öffnen alle Metadaten und Indexdateien vollständig und beim Lesen jedes Bild. Jede Abweichung führt zu `RecordingFormatError` (bzw. `IncompleteRecordingError`) mit Orts- und Dateiangabe. Es wird nichts repariert oder übersprungen. Geprüft werden u. a.:
- Format, Version, Pflichtfelder und Typen in `session.json`; eindeutige Kamera-IDs; `reference` nur mit verlustfreier Speicherung.
- Kopfzeile, Spaltenzahl, Ganzzahlen, lückenlose `frame_index`, gültiger Status, `t_rel_ns`-Konsistenz, nicht fallende Zeitstempel, sichere Pfade innerhalb des Kameraverzeichnisses.
- Übereinstimmung der Zeilen- und Fehlzähler mit `cameras[].frames` (erkennt abgeschnittene oder veränderte Indexdateien).
- Bilddatei vorhanden, dekodierbar (PNG-Prüfsummen über libpng) sowie Abmessungen, Kanalzahl und Datentyp wie in den Metadaten.

## 10. Versionierung
- Änderungen, die bestehende Leser brechen (neue Pflichtfelder, andere Bedeutung, neue Spalten), erhöhen `format_version`.
- Neue optionale Felder in `session.json` sind ohne Versionswechsel zulässig, sofern ein v1-Leser sie ignorieren kann.
- Ältere Versionen sollen lesbar bleiben (eigener Leserzweig). Einen Konverter gibt es erst bei Bedarf.

## 11. Abgrenzung (noch nicht Teil von v1)
- `annotations.json` für manuell annotierte Ereignisse (Treffer, Board leer, Bounce-out) aus dem M1a-Plan: Das Format wird mit dem ersten realen Datensatz festgelegt.
- Verlustbehaftete Diagnosespeicherung und MJPEG-Durchreichung (O-20). Messwerte zum PNG-Durchsatz stehen in `docs/m1a/README.md`.
- Ursache je fehlendem Frame in `frames.csv`: In v1 gibt es nur den Status `missing`. Die Ursachen stehen als Summen in `capture` (§3a). Eine Ursache je Zeile wäre eine neue Spalte und damit eine neue Formatversion.
- Prüfsummen über ganze Dateien (die PNG-internen CRCs erkennen bereits Beschädigungen der Bilddaten).
