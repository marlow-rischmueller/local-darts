# PK-06 Schnittstelle Server (Version 1)

Paket `localdarts.server`. FastAPI + uvicorn. Quellen: Vertrag 04 §6, SEC-001/002, SEC-BASE-001, Fälle SYS-07, SYS-08, GAME-BASE-002. Die Regeln bleiben im Spielkern; der Server übersetzt nur.

```python
@dataclass(frozen=True)
class Settings:
    data_dir: Path; host: str = "127.0.0.1"; port: int = 8765
    max_body_bytes: int = 16384
# host außerhalb von 127.0.0.1/::1: ValueError. data_dir kommt vom Aufrufer.

create_app(settings: Settings, clock: Callable[[], float] = time.time) -> FastAPI
run(settings) -> None     # uvicorn, access-log aus, eine Instanz, keine Reloads
python -m localdarts.server --data-dir <Pfad> [--port N]
```

**Endpunkte**
| Methode | Pfad | Inhalt |
|---|---|---|
| GET | `/api/health` | `{"status":"ok","write_failed":false}` |
| GET | `/api/matches` | Liste der Matches |
| GET | `/api/matches?unfinished=true` | Fortsetzen-Liste mit `match_id`, `players` und `status` für abspielbare offene Spiele |
| POST | `/api/matches` | Spielaufstellung (`players` oder `lineup`), Regeln, optional `match_id` und `replace_match_ids`; Ergebnis Zustand, 201 |
| GET | `/api/matches/{id}` | Zustand |
| POST | `/api/matches/{id}/commands` | Kommando, siehe unten |
| POST | `/api/matches/{id}/resume` | lädt ein unterbrochenes Match, Modus `RECOVERY_PRUEFUNG` |
| WS | `/ws/matches/{id}` | sendet beim Verbinden und nach jeder Änderung den Zustand |
| GET | `/` und `/static/*` | statische UI aus `localdarts/server/static/` (PK-07), lokal, keine externen URLs |

Wenn ein Spiel läuft, antwortet `POST /api/matches` mit HTTP 409 und
`{"detail":"match_in_progress","matches":[{"match_id":...,"players":[...],"scores":{...}}]}`.
Zur Bestätigung sendet der Client dieselbe Aufstellung mit den angezeigten Spiel-IDs in `replace_match_ids`.
Der Server vergleicht die IDs mit dem aktuellen Bestand. Er speichert `MATCH_ABORTED` für jedes laufende Spiel,
bevor er das neue anlegt.
Die Fortsetzen-Liste verwendet dieselbe Abfrage für offene Spiele. Bei nicht abspielbaren Altpartien liefert der
Startschutz HTTP 409 mit `{"detail":"match_status_unknown","matches":[{"match_id":...,"status":"STATUS_UNKLAR"}]}`.
Die Startanfrage bleibt gesperrt, während die Fortsetzen-Liste die abspielbaren offenen Partien anbietet.

**Kommando:** `{"type":"record_dart"|"correct_dart"|"manual_next"|"observe_board"|"set_mode"|"abort","command_id":str, ...Felder wie Spielkern...}`. Die Zeit setzt der Server über `clock`. Automatische Quellen sind über HTTP nicht erlaubt: `source` darf nur `MANUELL` sein; die Erkennung bindet PK-08 prozessintern an. `observe_board` ist über HTTP ebenfalls verboten, damit ein Browser keine Board-Leer-Beobachtung erfinden kann (I5).

**Antwort:** `{"status":..., "reason":..., "state":...}`. HTTP 200 bei `ACCEPTED`/`DUPLICATE`, 409 bei `REJECTED`/`CONFLICT`, 503 bei `NOT_SAVED`, 422 bei ungültiger Eingabe, 404 bei unbekanntem Match. `state` ist reines JSON aus `MatchView` (Enums als Namen, Darts vollständig).

**Sicherheit**
- Jede Anfrage: `Host` muss `127.0.0.1:<port>` oder `localhost:<port>` sein, sonst 403 (DNS-Rebinding).
- Schreibende Anfragen: `Content-Type: application/json` und, falls vorhanden, `Origin` gleich der eigenen Herkunft; fehlt `Origin`, ist Header `X-LocalDarts: 1` Pflicht. Sonst 403. Kein CORS.
- WebSocket: `Origin` ist Pflicht und muss der eigenen Herkunft entsprechen.
- Körper über `max_body_bytes`: 413, ohne ihn vollständig einzulesen.
- Antwort-Header: `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*`, `Cache-Control: no-store` für `/api`.
- Keine Stacktraces nach außen; Fehler ohne interne Pfade.

**Betrieb:** Eine `GameSession` je Match im Speicher. `GameSession` ist threadsicher; Endpunkte sind synchron (Threadpool), WebSocket-Benachrichtigung über `loop.call_soon_threadsafe`. Kommandos, die den Zustand nicht ändern, senden nichts.

**Telemetrie:** FastAPI 0.162 bringt `opentelemetry-api` und ein eingebautes Telemetriemodul mit. Ohne SDK und Exporter ist es wirkungslos, die Codeprüfung fand keine eigene Netzwerkverbindung. Der Server schaltet es trotzdem ausdrücklich ab (`FastAPI(telemetry=...)` mit allen Signalen aus, `auto_configure` falsch), und ein Test prüft das. Das OpenTelemetry-SDK darf nicht installiert werden.

## Festlegungen des Managers (06.11.2026)
- `segment`/`raw_segment` im Zustand sind Text (`"S20"`). WebSocket sendet `{"type":"state","state":...}`. `GET /api/matches` liefert `{"matches":[...]}`. Resume liefert `{"status":"ACCEPTED","reason":"","state":...}` mit 200.
- `source` fehlt: `MANUELL`. `source` ungleich `MANUELL` und `observe_board` über HTTP: 422. Doppelte `match_id`: 409. Unbekannte Zusatzfelder: 422. `Content-Type` mit `charset` ist zulässig.
- `Origin` muss exakt `http://<Host-Header>` entsprechen.
- GET eines unterbrochenen Matches nach Neustart liefert den Zustand aus dem Store. Kommandos ohne Resume: 409, Grund `resume_required`. Resume eines beendeten Matches: 409. Resume eines geladenen Matches ist idempotent.
- Schreibfehler beim Anlegen: 503. `/api/health.write_failed` spiegelt alle geladenen Sitzungen. `/docs`, `/redoc`, `/openapi.json` sind abgeschaltet. Unerwartete Fehler: 500 ohne Interna.

## Nachtrag nach Review 1 (06.11.2026)
`base_revision` ist bei HTTP-`correct_dart` Pflicht und nicht nullable. Die Präfixe `resume:` und `sys:` sind für HTTP-`command_id` gesperrt. Resume prüft den tatsächlichen Modus frisch geladener Sitzungen.

## PK-16b (12.11.2026)

`GET /api/live` und WebSocket-`live` enthalten zusätzlich `board_evidence`
(Text oder `null`) für die letzte gültige Boardmeldung, insbesondere
`referenz_veraltet`. Dies erweitert nur den Live-Status, nicht `MatchView` oder
gespeicherte Spielereignisse. Lebensdauer und Neuaufnahme-Protokoll einschließlich
`POST /api/matches/{id}/reference-recapture`, `request_id` und Trefferschutz:
[`PK-08-live.md`](PK-08-live.md#pk-16b-leerbild-im-laufenden-spiel-neu-aufnehmen-nachbesserung-12112026).
