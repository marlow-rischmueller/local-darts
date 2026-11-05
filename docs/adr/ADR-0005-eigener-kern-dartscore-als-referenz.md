# ADR-0005 – Eigener Kern, dartscore als Referenz

**Status:** selbst entschieden im Rahmen des Initialauftrags §5/§9.3 (05.11.2026), reversibel; Nutzerabnahme offen.
**Bezug:** ADR-0001, ADR-0002 (bleibt für den Vision-Baseline-Test historisch gültig), Initialauftrag, Vertrag 03/04.

## Kontext
- Geprüft: dartscore v0.1.0, Commit `9598b54…`, MIT. Bericht `docs/m3/dartscore-vertragsluecken-2026-11-05.md` (CODEINSPEKTION) und Berichte vom 24.10. (HISTORISCH_BERICHTET).
- Inspektion gegen 45 Vertragsfälle: 13 erfüllt, 14 teilweise, 17 nicht erfüllt, 1 nur HIL. Die Lücken sitzen genau im Kern: keine vorläufige Phase, keine Kommando-/Visit-/Revisions-Identität, keine Append-only-Historie, Board-Leer nicht verifiziert, Dart vor Commit angewendet, `0.0.0.0` ohne Zugriffsschutz.
- `game/base.py` trägt alle 16 Modi; Umbau geschätzt 2 500–4 900 Zeilen gegenüber ≈ 1 500 Zeilen der betroffenen Kernmodule.

## Entscheidung
1. **Eigene saubere Implementierung** von Spielkern, Persistenz, API, Erkennungs-Zustandsautomat, Kamerabetrieb und einfacher TV-UI.
2. **dartscore bleibt unverändert in `.local/oss_sandbox/`** als lauffähige Referenz. Kein Fremdcode wird importiert.
3. Eine spätere gezielte Übernahme einzelner MIT-Module (`game/checkout`, Teile von `vision/*`) bleibt zulässig: nur nach Review, mit Lizenzvermerk und eigenem DECISIONS-Eintrag. Bild- und Audio-Assets (ElevenLabs, ChatGPT) sind wegen unklarer Rechte ausgeschlossen.
4. Eigene Daten aus den Tests (Kalibrierpunkte `board.json`, 45 Aufnahmen, `ws_events.jsonl`) dürfen als Daten gelesen werden; Aufnahmen bleiben außerhalb von Git.

## Stack
- Python 3.13, exakt gepinnt (ADR-0003/0004). `app/` = Spielkern, Persistenz, Server, UI; `vision/` = Kamera, Kalibrierung, Erkennung. Vision importiert die App nie; die App spricht Vision über eine schmale Ereignisschnittstelle an, damit Replay die Live-Kameras ersetzen kann.
- SQLite aus der Standardbibliothek (Append-only-Eventlog, WAL, `synchronous=FULL`).
- FastAPI + uvicorn, nur `127.0.0.1`, Origin-Prüfung für HTTP und WebSocket.
- UI: statisches HTML/CSS/JS ohne Node-Build, lokal ausgeliefert.

## Verworfene Alternativen
| Option | Grund |
|---|---|
| Vollständiger Fork | Altbericht-Empfehlung; nach Gegenprüfung müsste der Fork seinen Kern ersetzen, trägt aber 16 Modi, 69 Endpunkte, Node-Build und Assets unklarer Rechte mit |
| Teilübernahme jetzt | Dateien `dart`, `checkout`, `db` sind klein; der Nutzen rechtfertigt derzeit keine Fremdcode-Grenze |

## Folgen und Risiken
- Weitere Spielmodi, Bots und Statistiken fehlen zunächst; sie sind keine MVP-Blocker.
- **Größtes Risiko:** Die Erkennungsqualität muss neu erreicht werden. Replay gegen die 45 Aufnahmen liefert nur Konsistenz, keine Trefferquote.
- Die Upstream-Tests von dartscore bleiben `NOT_RUN`: Das Ausführen wurde durch die Auto-Mode-Sperre (externer Code) blockiert und ist für diese Entscheidung nicht nötig.
- **Rücknahme:** Die Entscheidung liegt auf einem Feature-Branch. Rückfall ist Option 1/2 des Altberichts; der Spielkern bleibt in jedem Fall nutzbar.
