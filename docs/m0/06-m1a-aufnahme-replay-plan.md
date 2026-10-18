# M1a – Minimaler Implementierungsplan: Aufnahme- und Replay-Grundlage

**Status:** Plan (Entscheidung D-6 vom 18.10.2026). Umsetzung am 18.10.2026 freigegeben; **Schritt 1 umgesetzt** – Arbeitsstand, Abweichungen vom Plan und offene Punkte in `docs/m1a/README.md`, Format in `docs/formats/recording-v1.md`, Python-Version in ADR-0003. Dieser Plan bleibt als Ausgangsdokument unverändert.
**Ziel:** Mit möglichst wenig Code Mehrkamera-Aufnahmen reproduzierbar erzeugen, beschreiben und identisch wieder an eine Erkennungspipeline übergeben – als Grundlage für M1b (Hardwarediagnose), M2 (ThrowVision-Test) und spätere Vision-Regressionstests. Keine umfangreiche neue Anwendung, keine Benutzeroberfläche, kein eigenes Framework.

## 1. Vorprüfung: Gibt es geeignete Funktionen in bestehenden Projekten?
Grundlage sind die M0-Befunde; es wurde keine neue Recherche durchgeführt.

| Projekt / Werkzeug | Vorhandene Funktion | Eignung für M1a |
|---|---|---|
| ThrowVision | kein Video-/Replay-Eingang (CLI nur `--demo`, `--cameras`, `--fps`, `--no-detection`, `--port`) [Code]; Match-Review speichert **einzelne JPEGs je Dart und Kamera** plus JSON je Match [Code `match_review.py`] | nicht geeignet (keine Streams, keine Zeitstempel je Frame); Idee für ereignisbezogene Schnappschüsse |
| OpenDartboard | Videodateien können statt Kameras übergeben werden (`--cams a.mp4,b.mp4,c.mp4`) [Doku/Code `camera.hpp`] | Prinzip „eine Videodatei je Kamera“ bestätigt; aber C++/Linux/GPL, keine Zeitstempel-/Metadatendatei → nicht übernehmbar |
| AIDarts, lksmlr, FreeDart, opencv-steel-darts | keine Aufnahme-/Replay-Funktion gefunden bzw. nur Testvideos [Code]; FreeDart nicht darauf geprüft [Offen] | nicht geeignet |
| OpenCV `VideoCapture`/`VideoWriter` (Apache-2.0) | Kameras **und** Videodateien lesen, Videos schreiben | geeignet als Basis; ohnehin im bevorzugten Stack |
| FFmpeg-Kommandozeile | Mehrfachaufnahme, ggf. MJPEG ohne Neukodierung [Annahme, nicht geprüft] | mögliche Alternative für die Speicherfrage (O-20); externes Binärprogramm, Lizenz abhängig vom Build, Zeitstempel je Frame schwieriger → höchstens optional |

**Ergebnis:** Kein untersuchtes Projekt bietet ein wiederverwendbares Aufnahme-/Replay-Werkzeug mit Zeitstempeln und Metadaten. Empfohlen wird ein sehr kleines eigenes Werkzeug auf Basis von **OpenCV + NumPy + Python-Standardbibliothek**.

## 2. Funktionsumfang
**Enthalten (v1):**
1. Aufnahme von 1–3 Kamerastreams gleichzeitig, je Kamera ein Lesethread.
2. Zuordnung logischer Kamera-IDs (z. B. `cam_a`, `cam_b`, `cam_c` bzw. Montageposition) zu Geräten (Index, Backend, soweit verfügbar Gerätename/-pfad).
3. Zeitstempel je Frame: monotone Uhr in Nanosekunden, Bezug zur Wanduhr (UTC) einmal je Sitzung.
4. Speicherung der Aufnahmeparameter: angefordert vs. tatsächlich (Auflösung, FPS, FourCC, Backend), Betriebssystem, OpenCV-Version, Werkzeugversion/Git-Commit.
5. Wiedergabe vorhandener Aufnahmen als Folge synchronisierter Frame-Sätze.
6. Gemeinsame Schnittstelle für Live- und Replay-Quellen, damit eine Erkennungspipeline reproduzierbar dieselben Daten erhält.
7. Optional: einfaches Format für manuell annotierte Ereignisse (Treffer, Board leer, Bounce-out).

**Nicht enthalten:** Benutzeroberfläche (höchstens ein optionales einfaches Vorschaufenster), Kalibrierung, Erkennung, Kamera-Feinsteuerung über Grundparameter hinaus, Netzwerkfunktionen, Hardware-Diagnoseberichte K1–K8 (gehören zu M1b, nutzen aber dieses Werkzeug).

## 3. Schnittstellen (konzeptionell, Namen vorläufig)
```text
FrameSource            # gemeinsame Schnittstelle
  open() / close()
  read() -> FrameSet | None
  info  -> SessionInfo

LiveSource(cameras: [CameraSpec])        # Kameras, ein Thread je Kamera
ReplaySource(session_dir, sync="time"|"index", tolerance_ms)
SyntheticSource(...)                     # erzeugt Testbilder, nur für automatisierte Tests
Recorder(session_dir).write(FrameSet)    # schreibt Daten + Metadaten

FrameSet: t_ref_ns, frames: {camera_id: Frame}
Frame:    image (BGR-Array), t_capture_ns, index, ok
```
Synchronisation erfolgt rein softwareseitig: Beim Replay werden Frames je Kamera nach nächstem Zeitstempel innerhalb einer Toleranz gruppiert; die maximale Zeitabweichung je Frame-Satz wird mitgeliefert.

## 4. Datenformat v1 (plattformübergreifend)
```text
<session-id>/
  session.json          # Metadaten (siehe unten)
  cam_a.<container>     # eine Datei bzw. ein Ordner je Kamera (Speicherform: O-20)
  cam_a.frames.csv      # frame_index, t_mono_ns, t_rel_ms, ok
  cam_b.* / cam_c.*
  annotations.json      # optional
```
- **`session.json`:**
  - `format_version`, `session_id`, `created_utc`
  - `tool {name, version, git_commit}`, `host {os, os_version, python, opencv}`
  - `clock {type: "monotonic_ns", monotonic_ns_at_start, wall_utc_at_start}`
  - `cameras[] {id, position, device {index, backend, name?, path?}, requested {w, h, fps, fourcc}, actual {w, h, fps, fourcc}, storage {file, codec, quality}}`
  - `notes`
- **`annotations.json` (optional):** `format_version`, `events[] {event_id, t_rel_ms, kind: dart|board_clear|bounce_out|miss, dart_index?, segment?, multiplier?, x_mm?, y_mm?, annotator, comment?}`
- **Plattformregeln:** UTF-8, nur relative Pfade innerhalb der Sitzung, keine Laufwerksbuchstaben oder Benutzerpfade; der Datenstamm wird per Kommandozeilenargument oder Umgebungsvariable gesetzt (Name in M1a festlegen) und liegt außerhalb des Git-Repositorys.
- **Offene Speicherfrage (O-20):**

  | Variante | Speicherung | Vorteile | Nachteile |
  |---|---|---|---|
  | A | MJPG/AVI über OpenCV `VideoWriter` | einfach | Neukodierung kostet CPU und Qualität |
  | B | verlustfreie Einzelbilder (PNG) | exakt | groß |
  | C | Durchreichen der Kamera-MJPEG-Daten ohne Neukodierung | verlustfrei bezüglich Kamera, wenig CPU | backendabhängig [Annahme] |

  Vorschlag: mit A beginnen, B für kleine Test-Fixtures; Entscheidung nach kurzem Test in M1a.

## 5. Abhängigkeiten
Nur `opencv-python` (Apache-2.0), `numpy` (BSD) und die Python-Standardbibliothek; für Tests `pytest` (MIT). Keine weiteren Pakete. Python-Version und Paketstruktur werden zu Beginn von M1a vorgeschlagen und mit dem Nutzer abgestimmt (erster Code im Repository).

## 6. Tests
- **Automatisiert, ohne Kamera, auf macOS und Windows:**
  - `SyntheticSource` mit nummerierten Testbildern erzeugt Aufnahmen.
  - Roundtrip Aufnahme → Replay: Anzahl, Reihenfolge, monotone Zeitstempel, Vollständigkeit der Metadaten.
  - Gruppierung bei künstlichem Jitter und Frame-Verlust.
  - Prüfung, dass keine absoluten Pfade gespeichert werden.
- **Manuell auf macOS (nur indikativ):**
  - Aufnahme mit einer Kamera, z. B. der MacBook-Kamera.
  - Optional: lokale Wiedergabe der OpenDartboard-Mockvideos als Dateiquellen (nicht ins Repository übernehmen).
- **Auf Windows/Dell:** erst in M1b. Ein macOS-Erfolg ist kein Windows-Nachweis. *(Präzisiert 18.10.2026, D-9: Eine Funktionsprobe mit einer Kamera erfolgt schon in M1a auf dem Windows-Haupt-PC; die Messungen mit den OV9732 auf dem Dell bleiben M1b.)*

## 7. Abnahmekriterien M1a (Vorschlag)
1. Formatbeschreibung v1 dokumentiert (z. B. `docs/formats/recording-v1.md`).
2. Automatisierte Tests laufen grün auf macOS. Auf Windows wird nachgeprüft, sobald der Windows-PC verfügbar ist; bis dahin als offen kennzeichnen.
3. Live-Aufnahme mit mindestens einer Kamera auf macOS und anschließende Wiedergabe liefern identische Frame-Reihenfolge und Zeitstempel. *(Geändert 18.10.2026, D-9: Die MacBook-Kamera wird nicht freigegeben; die Live-Aufnahme erfolgt auf dem Windows-Haupt-PC, siehe `docs/m1a/README.md` §4.)*
4. Keine fest codierten Betriebssystempfade; keine Aufnahmedaten im Repository.
5. Abhängigkeiten mit Lizenzen dokumentiert; Bedienung (wenige Kommandozeilenbefehle) beschrieben.

## 8. Risiken
- Unterschiedliches Verhalten der OpenCV-Backends (AVFoundation vs. Media Foundation/DirectShow).
- Zeitstempel bilden den Abholzeitpunkt ab, nicht den Belichtungszeitpunkt.
- Schreibdurchsatz bei 3 × 720p.
- CPU-Last durch Neukodierung auf dem i3-10100.

Alle Punkte werden in M1a/M1b gemessen und dokumentiert.
