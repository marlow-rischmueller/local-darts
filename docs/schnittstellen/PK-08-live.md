# PK-08 Schnittstelle Live-Strecke (Version 1)

Verbindet Kameras, Erkennung und Spiel, ohne die Pakete zu vermischen. Erkennung und Regeln bleiben getrennt: Die Vision läuft als eigener Prozess in `vision/.venv` und kennt weder Spieler noch Visits. Der Server bindet automatische Quellen nur im Prozess an; HTTP bleibt `MANUELL` (PK-06). Entscheidung und verworfene Alternativen: E-16.

## Protokoll Worker ↔ Server
JSON Lines, UTF-8, je Zeile ein Objekt, Pflichtfeld `type`. Stdout ist reines Protokoll, Protokollmeldungen gehen auf stderr. Unbekannter `type`: ignorieren und zählen. Unlesbare Zeile: nie ein Spielkommando, Status `protokollfehler`.

Worker an Server:
| `type` | Felder |
|---|---|
| `hello` | `protocol` (1), `worker` (Version) |
| `status` | `ready` (bool), `reason` (Text), `cameras` (Name → `{status, fps}`), `calibration` (Text) |
| `dart` | `seq` (ab 1, je Worker-Lauf streng steigend), `quality` (`SICHER`, `UNSICHER`, `KEIN_TREFFER`), `segment` (`"T20"` oder null), `x_mm`, `y_mm`, `spread_mm`, `wire_distance_mm`, `cameras` (Liste) |
| `board` | `seq`, `board` (`LEER`, `BELEGT`, `TEILENTNAHME`, `UNBEKANNT`), `evidence` (Text) |
| `error` | `code`, `message` |

PK-16c ergänzt optional `debug.empty` an Boardmeldungen: je Kamera `total_px`,
`max_blob_px` und `known_present` (Zahl noch vorhandener bekannter Dartprojektionen).
`evidence` bleibt Freitext; `referenz_veraltet` bezeichnet eine ruhige, anhaltende
Abweichung ohne vorhandenen bekannten Dart und meldet `UNBEKANNT`.
Bei aktivierter Testdatenerfassung werden `TEILENTNAHME`, `LEER` nach Darts und
`referenz_veraltet` mit Vorher-/Nachher-Originalbildern gespeichert; `capture_ref`
ist optional. Speicherung, PNG-Rückprüfung, Kollisions-/Stopp-Schutz, Fehlerpfad
und Journal entsprechen Dartcaptures; keine Änderung der Protokollversion.

**PK-19c (E-51), additiv, Protokollversion bleibt 1:** Zusätzlich speichert der Worker bei
aktivierter Testdatenerfassung eine Capture für `board=UNBEKANNT` mit `evidence`
`kamera_zuordnung_unklar` (Zuordnungssperre; Liste `live.AMBIGUITY_EVIDENCES`). Andere
UNBEKANNT-Belege (`keine_referenz`, `zeitruecksprung`, `bilder_fehlen`,
`kamera_zeit_ungueltig`, `grosse_abdeckung`, `unklare_aenderung`) lösen keine Capture aus.
`detection` enthält das Board-Ereignis mit `debug` einschließlich `debug.assignment`.
Höchstens eine Capture je Sperrepisode (Ende: Board-Meldung ungleich `UNBEKANNT`,
`reset_visit` oder Leerbild-Austausch) und höchstens `--max-ambiguity-captures` je
Worker-Lauf (Ganzzahl ≥ 0, Standard 100). Ist die Grenze erreicht, trägt die Board-Zeile
statt `capture_ref` das optionale Feld `capture_skipped: "ambiguity_capture_limit"`, und das
Journal erhält (Richtung `capture`) `{"type": "ambiguity_capture_limit", "seq", "binding",
"evidence", "limit"}`. Vor der ersten Marke (Marke 0) wird die Capture `discarded`
gespeichert und keine Board-Zeile gesendet. Ein Speicherfehler dieser Capture wirkt wie
bei allen Captures: Fehler `testdaten`, `status.ready=false`, der Worker wertet in diesem
Lauf nicht weiter (Exitcode 1); die betroffene Board-Zeile wird nicht gesendet.

**DET-008:** Die Bridge setzt `context.captures` als booleschen Wert in `reset_visit`,
`bind` und `rearm`. Mit `--test-data-dir` speichert der Worker automatische
Dart- und Boardaufnahmen bei `true` sowie bei fehlendem Feld (ältere Bridge).
Die ausdrückliche Leerbildaufnahme verwendet ihr Prüfarchiv. Der Server übernimmt
die Diagnoseeinstellung ab dem nächsten Durchgang. Beim Einschalten des
Bestätigungsmodus setzt die Bridge bei Bedarf `{"type":"captures","enabled":true}`.
Das Flag gilt für folgende Bildsätze bei gleicher Bindung und laufender Leerbildprüfung.
Der Match-Bericht enthält den letzten Aufnahmezustand
(`off`, `on`, `forced_by_test_mode`) und die protokollierten Bindungszustände je Durchgang.

Server an Worker:
| `type` | Felder | Wirkung |
|---|---|---|
| `reset_visit` | `visit_id` | `DetectionMachine.reset_visit()` |
| `stop` | – | sauber beenden, Kameras freigeben |

## Worker (Teil b): `python -m localdarts_vision.live`
Argumente: `--calibration-dir`, `--devices` (Standard: alle drei), `--fps` (Erkennungstakt, Standard 10, Kamera-FPS ≠ Erkennungs-FPS), optional `--test-data-dir` (Testdatenerfassung) und `--max-ambiguity-captures` (PK-19c, Standard 100). Ablauf: Rig starten, Identität per Bild prüfen (E-03), Kalibrierung laden und mit `compensate` gegen die Referenz prüfen, Leer-Referenz setzen, Takt: `feed` → Ausgaben als JSON. Nicht bereit: `status.ready=false` und Grund, keine Darts. Die Bildquelle ist injizierbar, damit Replay die Kameras ersetzt.

## Bridge (Teil a): `localdarts.live`
- `LiveBridge(session_lookup, clock, spawn, on_change)`: startet den Worker über eine injizierte Funktion (Fake in Tests), liest in eigenem Thread, sendet Kommandos über `GameSession.handle`.
- Standard aus. `Settings.live_worker` (Liste von Argumenten oder `None`) aktiviert sie; `None` lässt den Server wie bisher manuell laufen. CLI: `--live-worker-arg` wiederholbar oder Standardbefehl über `--live`.
- `attach(match_id)` beim Anlegen und Resume eines Matches; nur ein Match zur Zeit. Ohne Match verworfen und gezählt.
- `dart` mit Segment → `RecordDart(command_id="live:<lauf>:<seq>", visit_id=aktuell, source=AUTOMATISCH, position=(x_mm, y_mm), uncertain=quality!="SICHER", detector="pk05")`. `KEIN_TREFFER` erzeugt keinen Wurf, nur einen sichtbaren Hinweis.
- `board` → `ObserveBoard(command_id="live:<lauf>:<seq>", ...)`. `LEER` wird nur weitergegeben, wenn der Worker zuletzt `ready=true` meldete; ein Worker-Ausfall erzeugt `UNBEKANNT`, nie `LEER`.
- Nach jedem angenommenen Kommando Hub benachrichtigen. Wechselt der Visit (auch durch manuelle Kommandos), sendet die Bridge `reset_visit`.
- Abgelehnte Kommandos (`REJECTED`, `CONFLICT`) ändern nichts, werden gezählt und im Status sichtbar. `NOT_SAVED` stoppt die Automatik sichtbar.
- Worker-Ausfall: Spiel bleibt manuell bedienbar. Neustart mit Backoff (1, 2, 5, 10 s, dann 30 s). Laufnummer wechselt, damit `command_id` eindeutig bleibt.
- Beenden des Servers: `stop`, Frist, dann Prozess beenden. Kein verwaister Kameraprozess.
- `GET /api/live`: `{enabled, running, ready, reason, cameras, calibration, attached_match, counters}`. WebSocket: `{"type":"live","live":...}` bei Statuswechsel. HTTP-`command_id` mit Präfix `live:` wird gesperrt wie `resume:` und `sys:`.
- Ergänzung PK-16b (12.11.2026): optionales `board_evidence` (Text oder `null`)
  im Live-Status, identisch über HTTP und WebSocket. Es enthält die Evidence der
  letzten nach Bereitschaft, Sequenz und Bindung gültigen Boardmeldung. Veraltete
  Zeilen ändern es nicht. Ausfall, Besuchswechsel, angenommener Dart und erfolgreiche
  Neuaufnahme löschen es; die nächste gültige Boardmeldung ersetzt es.
  Bei Spielzustand `UNBEKANNT` und `board_evidence="referenz_veraltet"` zeigt die UI
  „Licht oder Bild hat sich geändert – bitte kurz warten. Bleibt die Meldung: alle Darts entfernen, dann
  Leerbild neu aufnehmen“ (K1, vorher „Board nicht als leer erkannt …“),
  sofern der bedienbare Neuaufnahme-Knopf (`data-action="recapture-empty"`) vorhanden ist.

## Präzisierung nach Testentwurf (06.11.2026)
Öffentliche Form und Zähler stehen in `app/tests/test_live_bridge.py`. Festlegungen:
- `LiveBridge(command, session_lookup, clock, spawn=None, on_change=None, wait=None)` mit `start`, `stop(grace=4.0)`, `attach`, `detach`, `notify_changed`, `status`. `create_app(settings, clock=..., live_spawn=None)`, `Settings.live_worker: list[str] | None = None`.
- HW3/H4: Erreicht das gebundene Spiel `BEENDET` oder `ABGEBROCHEN` (HTTP, Bot, Live-Kommando), ruft die Bridge in `notify_changed`/nach eigenem Kommando `detach(match_id)` auf (Worker `standby`). Eine Korrektur, die das Spiel wieder öffnet, bindet wie bisher neu; `POST /api/matches/{id}/end-test` bleibt idempotent und ist auf der Kalibrierseite der neuen Oberfläche als „Spiel lösen“ erreichbar, falls eine Bindung an ein beendetes Spiel besteht.
- `dart` trägt optional `visit_id`, das Echo des letzten `reset_visit`. Weicht sie vom aktuellen Visit ab, wird der Dart verworfen (`stale`). Der Worker von Teil b sendet sie immer.
- Gleiche `seq` im selben Lauf: `duplicates`. Kleinere `seq`: `stale`. Nichts davon wird weitergegeben.
- `dart` wird nur bei `ready=true` weitergegeben, sonst `not_ready`. Wechsel von `ready=true` auf `false` und Worker-Ende erzeugen `ObserveBoard(UNBEKANNT)`.
- `hello` mit falschem `protocol`: Dieser Lauf wird nie bereit. `segment=null` ist nur bei `KEIN_TREFFER` gültig.
- Match-Wechsel: Worker stoppen und neuen Lauf starten, damit keine alte Zeile das falsche Match trifft.
- `NOT_SAVED`: Automatik bleibt aus, bis ein erneutes `attach` sie aktiviert.
- Backoff 1, 2, 5, 10, dann 30 s; Reset, sobald ein Worker 60 s lang `ready=true` war.

## Nachtrag nach Codex-Runde 1 (06.11.2026)
Review: `.local/reviews/pk-08a-review-1.md`. Statt einzelner Abdichtungen gilt ein gemeinsamer Mechanismus, die **Bindung**:
- `binding` ist eine ganze Zahl, je Lauf streng steigend, vergeben vom Server. `reset_visit` trägt `visit_id` und `binding`. Neu: `bind` mit `binding` ändert nur die Marke, der Automat des Workers bleibt unverändert (z. B. nach einer Korrektur, damit die bekannten Darts erhalten bleiben).
- Jede `dart`- und `board`-Zeile trägt Pflichtfeld `binding`, die zuletzt empfangene Marke. Fehlt sie oder passt sie nicht: nie ein Kommando, `stale`. Das frühere `visit_id`-Echo entfällt.
- Prüfung und `handle` geschehen atomar unter der Sperre. Hat sich die Revision seit dem letzten eigenen Kommando der Bridge geändert (HTTP-Kommando, Korrektur, manueller Dart), ist die Zeile `stale`, und die Bridge vergibt eine neue Bindung. Ein so verworfener Dart wird als Hinweis `dart_verworfen` sichtbar und ist manuell nachzutragen. Falsch verworfen ist besser als falsch gezählt.
- `ObserveBoard` erhält immer die `visit_id` der Bindung.
- `board`-Zeilen gehen wie `dart` nur bei `ready=true` weiter; das gilt für alle Werte. Der einzige Weg zu `UNBEKANNT` bei Nicht-Bereitschaft ist der Übergang selbst.
- `error` gilt als Verlust der Bereitschaft (wie `ready=false`, mit `UNBEKANNT`), bis der Worker wieder `ready=true` meldet.
- `command_id`: `live:<boot>:<lauf>:<seq>`. `boot` ist je Bridge-Instanz eindeutig (Standard zufällig, in Tests injizierbar über `boot_id`). Eigene IDs wie `lost` und `end` enthalten `boot` ebenfalls.
- Hub: `live` belegt einen eigenen Platz je Abonnement (nur der neueste Stand). Ein `state` wird nie durch `live` verdrängt.

## Festlegungen PK-08c (07.11.2026)
- `status()["stderr"]` ist das jüngste stderr-Ende als Text, maximal 65.536 UTF-8-Bytes. Separates Lesen verhindert blockierte Worker; das Ende bleibt über Ausfall und Neustart erhalten.
- Keine Neustartgrenze: Nach 1, 2, 5, 10 s bleibt der Backoff bei 30 s. Der Ausfall bleibt sichtbar, manuelles Spielen bleibt möglich.
- Bei aktiviertem Live folgt beim WebSocket-Verbinden auf den initialen `state` der aktuelle `live`-Status, auch ohne weiteren Worker-Statuswechsel. Ohne Live bleibt der manuelle Stream unverändert. Die UI zeigt Ausfall, Wiederkehr und `dart_verworfen` mit Aufforderung zum manuellen Nachtragen. HW3/H3: Meldet der Worker einen Dart in einer geschützten Aufnahme (E-78) oder solange die Bridge nach Neustart/`rearm` auf ein leeres Board wartet, setzt die Bridge stattdessen `notice="dart_ignoriert"` („Steckender Dart ignoriert – bitte Darts ziehen.“, ohne Nachtragen; ein angenommenes `LEER` löscht ihn). Wiederbereitschaft löscht den Worker-Ausfallhinweis.
- Live bleibt optional und standardmäßig aus. Prozessprüfungen verwenden ausschließlich externe Testdaten und Fake-Worker, keine Kamera oder produktive Kalibrierung.

## Festlegungen PK-08b (07.11.2026)
- `live.main(argv, *, stdin, stdout, stderr, source_factory, clock, sleep) -> int`. `source_factory(devices)` liefert `start()`, `stop()`, `frames()` (blockiert, Dict je Kamera oder `None` bei unvollständigem Satz), `status()`. Identitätsprüfung liegt in der Quelle. Zeit für `feed` aus `clock()` direkt nach `frames()`.
- `live.compensate` und `live.DetectionMachine` sind Modulattribute. Kalibrierverzeichnis `<dir>/<Kamera>/board.json` und `board_reference.png`.
- `--devices 0,1,2`, Standard `0,1,2`.
- Vor der ersten Marke: Worker darf `ready=true` melden; Darts tragen `binding=0`, die Bridge verwirft sie als veraltet. `board`-Zeilen erst ab der ersten Marke. Ein `BELEGT` im selben Schritt wie ein Dart wird nicht gesondert gesendet.
- Ungültige Eingabezeilen wirken nicht und bekommen keine Antwort auf stdout; Hinweis nur auf stderr.
- Beim Rebinding wird ein noch berechneter Dart verworfen, nie unter neuer Bindung gesendet.
- Nach Kameraausfall und wieder vollständigen Bildern: erst `status` mit `ready=true` senden, wenn Bildsätze wieder vollständig sind, der Automat bleibt bis zur nächsten Marke ohne Wertung. Der Exit-Code bei Kalibrierfehlern ist 0, wenn stdin-EOF den Worker sauber beendet.
- Nach Kameraausfall oder Quellenfehler wertet der Worker erst nach dem nächsten `reset_visit` wieder, bis dahin nur `UNBEKANNT`. Marken müssen streng steigen. Offene Prüffrage: Geht ein LEER in dieser Sperre verloren, muss die Bridge das über `UNBEKANNT` absichern.

## Nachtrag nach Codex-Runde 1 PK-08b (07.11.2026)
1. **Bindung am Bild:** Die Marke wird **vor** `frames()` gelesen und gehört zum Bildsatz. Ein Dart aus diesem Bildsatz geht nur hinaus, wenn die aktuelle Marke nach `_step()` noch gleich ist; sonst wird er verworfen, nie neu gebunden.
2. **Wiederanlauf:** In der Sperre nach Kameraausfall geht `BELEGT` und jeder Dart nicht hinaus, `LEER` aber schon: Er beruht nur auf dem Vergleich mit der Leerreferenz, nicht auf bekannten Darts. Der Worker sendet nach Wiederkehr vollständiger Bilder den aktuellen Boardzustand, falls die Maschine bereits `LEER` hält. `DetectionMachine` bekommt dafür die Lese-Eigenschaft `board`. Ein `reset_visit` oder `LEER` hebt die Sperre auf.
3. **Quelle:** `frames()` gibt nach jedem Generationswechsel oder Lesefehler mindestens einmal `None` zurück, bevor wieder Bilder kommen, auch wenn Identifikation in derselben Warteschleife gelingt.
4. **Stop:** Taktpause über `threading.Event.wait`, `stop` und stdin-EOF unterbrechen sie sofort; `sleep`-Injektion bleibt für Tests.
5. **Tests der echten Quelle** mit Fake-Rig unter `vision/tests/`: permutierte Indizes mit korrekten Kamera-IDs, unbekannte und mehrdeutige Identität, Prüfausnahme, Generationswechsel während Identifikation und Teilbestätigung, erneute Zuordnung nach Ausfall, kurzer Ausfall mit `None`, unveränderte Zeitstempel, Stop während Warten, Identifikation und blockiertem Lesen.

## Nachtrag nach Codex-Runde 2 PK-08b (07.11.2026)
1. **Atomar:** Bindung und Rebinding-Zähler sind ein gemeinsamer Wert, unter einer Sperre gesetzt und gelesen. Kein Fenster, in dem ein Zähler ohne zugehörige Bindung sichtbar ist.
2. **`LEER` wiederholen:** Nach jeder neuen Marke (`bind`, `reset_visit`) sendet der Worker `LEER` mit der neuen Bindung erneut, wenn der Automat aktuell ein bestätigtes `LEER` hält und seither keine Bewegung lag. So kann ein von der Bridge als veraltet verworfenes `LEER` den Wiederanlauf nicht blockieren. Die Bridge muss wiederholtes `LEER` idempotent behandeln.
3. Integrationstest Worker–Bridge: Ausfall, neues `LEER`, manuelle Revision mit neuer Bindung, wiederholtes `LEER`, Bridge verlässt `UNBEKANNT`.

## PK-16b: Leerbild im laufenden Spiel neu aufnehmen (Nachbesserung 12.11.2026)

- `POST /api/matches/{match_id}/reference-recapture`: striktes JSON
  `{confirmed:true, base_revision:<aktuelle Revision>, request_id?:<32 kleine Hex-Zeichen>}`.
  Die UI erzeugt die Kennung vor dem POST aus `crypto.randomUUID()` ohne Bindestriche;
  sie bleibt für diese Anfrage unverändert. Das optionale Body-Feld muss exakt
  `[0-9a-f]{32}` entsprechen; explizites `null` ist ungültig (422).
  Ohne Feld erzeugt die Bridge weiterhin `uuid4().hex` für bestehende Clients.
  Die Bridge speichert die letzten 256 angenommenen Kennungen in FIFO-Reihenfolge
  über Worker-Neustarts hinweg. Jede Wiederverwendung aus diesem Speicher wird
  mit 409 ohne Zustandsänderung oder weiteren Workerauftrag abgelehnt. Abgelehnte
  Aufrufe verändern auch die FIFO-Reihenfolge nicht. Dieser Speicher ist nicht
  über Serverneustarts persistiert. Nach Verdrängung ist eine Kennung wieder
  annehmbar; jede neue Anfrage erhält eine frische Worker-Bindung (`bind`, kein
  Automatenreset), damit alte Antworten auch dann nicht wirken können.
  Expliziter Bestätigungsdialog
  in der Live-UI. Antwort `202` mit Anfragezustand; `409` bei fehlender Bestätigung,
  veraltetem Stand, anderer Spielbindung, Nichtbereitschaft oder laufender Anfrage;
  ungültiges Schema `422`. Bestehender lokaler Origin-/Header-Schutz gilt.
- Bridge → Worker: `{type:"reference_recapture", request_id, binding, confirmed:true}`.
  Worker → Bridge: `{type:"reference_recapture", request_id, binding,
  state:"checking"|"succeeded"|"failed", message, at, measurements?, capture_ref?}`.
  `request_id` ist je Anfrage eindeutig; Antworten alter Läufe/Bindungen oder fremder
  Anfragen wirken nicht. Die Antwort ist **kein Spielkommando** und verbraucht keine
  Spielrevision. `GET /api/live` und bestehender WebSocket-Livekanal liefern den letzten
  Zustand unter `reference_recapture`. Bridge-Frist: 15 s; Worker-Frist: 10 s,
  auch bei einer schweigenden Quelle. Kein automatischer Neuversuch.
  Der Live-Anfragezustand enthält zusätzlich `request_number`: eine fortlaufende
  Nummer pro Bridge-Instanz. Der Bridge-Timer bindet sich ausschließlich an diese
  konkrete Anfrage, nicht an ihre Kennung. Erfolg, Ablehnung, Abbruch, Ersetzen,
  Workerende/-wechsel sowie Stop/Shutdown canceln den Timer; nach einem Abschluss
  vor der Installation wird er nicht mehr gestartet. Bereits laufende verspätete
  Callbacks prüfen die Nummer erneut, auch nach dem Sitzungslookup. Übergabefehler
  und die Prüfung vor Trefferschutz/Ergebnis behandeln die Nummer ebenso strikt.
  Die Bridge entwertet nach Timeout die Bindung per `bind`, damit auch eine noch
  wartende Worker-Anfrage vor einer späteren Übernahme abbricht.
  Die UI ordnet HTTP-Bestätigung und WebSocket-Ergebnisse ausschließlich über
  Gleichheit mit der beim Klick festgelegten `request_id` zu. Kein Übernehmen einer
  Kennung aus HTTP oder WebSocket. Ein fremder Zustand beendet keine laufende
  eigene Anfrage; ein passendes WS-Endergebnis wirkt bereits vor HTTP.
  HTTP 202 ohne gültigen Zustand/passende Kennung wird ignoriert und verändert
  weder Zuordnung noch bekanntes Ergebnis. Bis zum eigenen Endergebnis oder der
  lokalen 20-s-Frist ist der Knopf gesperrt, auch bei Doppelklick. Die Frist löst
  nur die Sperre: Spätes eigenes Ende ersetzt den vorläufig unbekannten Ausgang;
  ein älteres A kann höchstens als Zusatzinformation neben B erscheinen, niemals
  dessen Ergebnis überschreiben. Kennung, Workerauftrag, Journal und Liveantwort
  verwenden denselben Wert; die Bridge verhindert weiterhin parallele Aufnahmen.
  Der Bridge-Zustand enthält zusätzlich den Anfragekontext `match_id`, `visit_id`
  und `protect_visit` (aktive Darts bei Anfragebeginn). Kann die Antwort wegen
  Ausfall, Rebinding oder Timeout nicht eindeutig zugeordnet werden, meldet die
  Bridge `state:"failed", outcome:"unknown"`: Dies sagt nichts darüber aus,
  ob der Worker bereits übernommen hat. Der gebundene Visit bleibt bei aktiven
  Darts vorsorglich geschützt. Eine eindeutige Worker-Ablehnung erzeugt keinen
  neuen Schutz.
- Während der Prüfung keine normalen Dart-/Boardausgaben; die Bridge verwirft auch
  noch unterwegs befindliche Spielzeilen. Mindestens drei **nach Anfragebeginn neu
  gelesene** Bildsätze, fortlaufende Zeitstempel **jeder** Kamera, unveränderte
  Generation und bestätigte Identität sind Pflicht. Alter und Bildlücken maximal
  gemäß unverändertem `MachineConfig.max_frame_gap_s`. Fehlende Metadaten, Frames,
  Kamerawechsel, Rücksprung oder Stillstand einer Kamera brechen ab.
- Annahmekriterium wie beim Start: drei frische, per Bildinhalt identifizierte
  Kameras, mindestens 1 s ununterbrochene Ruhe über mehrere neue Bildsätze nach
  dem unveränderten Bewegungsmaß der DetectionMachine, dann `compensate` gegen
  die Kalibrierreferenz mit unveränderter Driftgrenze (derzeit 12 px). Bewegung
  beginnt die Ruhezeit erneut; bei Timeout nennt die Antwort Bewegung/fehlende
  Frische. Fehlende Kamera bzw. gescheiterte Lagekompensation nennen ihren Grund.
  Pixelnähe zur bisherigen oder ursprünglichen Leerreferenz ist kein
  Annahmekriterium. Ob das Board tatsächlich leer ist, bestätigt der Nutzer
  im Dialog; die Software kann das ebenso wenig unabhängig prüfen wie beim Start.
- Alle drei Homographien werden neu bestimmt und ein neuer Automat mit neuer
  Leerreferenz aufgebaut. Archivierung und Prüfungen erfolgen vor dem atomaren
  Austausch. Scheitert eine Kamera, Kompensation oder Archivierung, bleibt der
  bisherige Automat samt Referenz aktiv. Ein unvollständiger Bildsatz läuft
  auch während der Neuaufnahme durch `feed(None)`, `_untrusted` und
  `ready=false`; danach gelten die normalen Wiederanlaufregeln (`LEER`/Reset).
- Voraussetzung ist `--test-data-dir`: altes und neues Referenzbild aller drei Kameras
  werden als geprüftes Vorher-/Nachher-PNG-Paar in einem neuen Capture archiviert,
  inklusive Messwerten, Quellzeitstempeln, Bindung, Kontext und Vorgängerreferenz.
  Erst nach vollständiger Veröffentlichung wird die Referenz im Speicher atomar
  getauscht; kein Überschreiben der Kalibrierung, Originalbilder oder früherer Captures.
  Ereignisse mit UTC-Journalzeit und Workerzeit sowie stderr-Diagnose halten auch
  Ablehnungen fest. Bei Archivfehler bleibt die bisherige Referenz aktiv.
  Die Serialisierung und Journalisierung der Abschlussmeldungen erfolgen vor
  dem Austausch unter `direction="prepared_output"`. Solche Journaleinträge sind
  Vorbereitungen, kein Beleg einer erfolgten Übernahme/Ausgabe. Der abschließende
  Austausch umfasst Automat, Homographien, Referenzkennung und sämtliche
  Referenz-/Basismetadaten gemeinsam; unmittelbar davor Stop/Shutdown prüfen.
  Bei Ausgabefehler danach bleibt der neue Zustand installiert. Capture-Fehlerpfad:
  Journal deaktivieren, erfolgte Übernahme melden, `testdaten` und nicht bereit;
  niemals nachträglich „Leerbild nicht übernommen“ melden.
  PK-16c-Erneuerungen erhöhen die öffentliche `reference_version` des Automaten;
  der Worker führt `_reference_at` und `_reference_metadata` nach jedem `feed`
  mit, sodass das nächste Backup die tatsächliche Herkunft beschreibt.
- Spielstand, Visit und gewertete Treffer bleiben erhalten; die interne
  Vergleichsbasis und bekannten Projektionen des Workers werden mit dem neuen
  Automaten neu aufgebaut. Nach `succeeded` sendet der Worker `LEER` mit Evidence
  `leerbild_neu`. Ohne aktive (nicht entfernte) Darts im aktuellen Visit gibt die
  Bridge es als `ObserveBoard` weiter und schärft die Automatik. Mit aktiven Darts
  unterdrückt sie dieses und alle weiteren `LEER` dieses Visits unter Sitzungssperre:
  kein automatischer Abschluss, keine verlorenen Treffer. Der Nutzer bestätigt
  mit „Weiter“. Nach dem Besuchswechsel wiederholt `_resend_leer` das bestätigte,
  seither ungestörte `LEER` mit neuer Bindung und schärft die neue Aufnahme.
  Der Schutz ist in der Bridge je Match-ID/Visit-ID gespeichert und überlebt
  Worker-Neustart und Reconnect. Er endet bei Besuchswechsel, Spielende oder
  wenn keine aktiven Darts mehr vorhanden sind. Er ist nicht persistiert:
  Serverneustart verliert ihn; die bestehende `RECOVERY_PRUEFUNG` gilt weiterhin.
  Keine Erweiterung des Spielereignismodells in PK-16b.
  Eine fehlgeschlagene Anfrage erzeugt kein künstliches `LEER`; die normale
  Erkennung und Wiederanlaufregel bleiben aktiv.
  Neue Referenzen gelten für den aktuellen Worker-Lauf; Neustart lädt weiterhin
  die Originalkalibrierung. Kein Hardware-/Qualitätsnachweis durch Simulation.

## P1.2a: Leer-Referenz erst nach Nutzerbestätigung (23.11.2026, E-63/E-69/E-78)

Additive Protokolländerung (Protokollversion bleibt 1; neue `evidence`, keine neuen Felder).
- **Unbestätigt nach `_arm`:** Die beim Start gebildete Leer-Referenz gilt als unbestätigt; Prozessstart ist
  immer unbestätigt (auch Neustart nach Absturz). Der Worker meldet `ready=true`, sendet aber weder `dart` noch
  irgendeine Board-Zeile des Automaten: weder `LEER`/`BELEGT`/`TEILENTNAHME` noch `UNBEKANNT` (auch nicht
  `bilder_fehlen`, PK-19c-Mehrdeutigkeit `kamera_zuordnung_unklar` oder `referenz_veraltet`); der Ausfall ist über
  `status ready=false` sichtbar. Captures von Entnahme-/Darts-Ereignissen tragen `disposition="discarded"`;
  PK-19c-Mehrdeutigkeiten erzeugen unbestätigt keine Capture und verbrauchen nicht `max_ambiguity_captures`.
  Stattdessen genau einmal je Marke (ab Marke 1, nach vollständigem Bildsatz):
  `{type:"board", seq, binding, board:"UNBEKANNT", evidence:"leerbild_bestaetigen"}`. Nach Ausfall und
  Wiederkehr (`ready=false` → `true`) wird der Hinweis unter derselben Marke erneut gesendet, weil die Bridge
  `board_evidence` bei Ausfall löscht. Ein LEER hebt im unbestätigten Zustand die Ausfallsperre nicht auf.
- **Bestätigung:** über den unveränderten Ablauf `reference_recapture` (PK-16b). Im unbestätigten Zustand ist die
  Anfrage auch während der Ausfallsperre (`_untrusted`) erlaubt; alle übrigen Vorbedingungen bleiben (gültige
  Kennung, `confirmed:true`, aktuelle Marke ≠ 0, Automat vorhanden, Capture-Archiv `--test-data-dir` aktiv und
  intakt, drei frische Kameras, 1 s Ruhe, Kompensation). Zusätzlich gilt für jede Aufnahme die Einregelzeit
  `REFERENCE_SETTLE_S = 8.0` s ab dem ersten vollständigen Bildsatz (Zeitbasis `clock`; `source.start()` kehrt
  zurück, bevor die Kameras geöffnet sind). Wechselt die `generation` einer Kamera in den Bildmetadaten
  (Wiederverbindung), beginnt die Einregelzeit neu. Vorher `state:"failed"` mit „Kameras regeln noch ein; …“. Erfolg (`succeeded` + `LEER`/`leerbild_neu`) setzt den Zustand „bestätigt“ und
  hebt die Ausfallsperre auf. Ohne Capture-Archiv ist keine Bestätigung möglich (Automatik bleibt aus, fail-closed).
- **Bestätigt:** Verhalten wie bisher. Die Erstbindungsausnahme in `_resend_leer` entfällt: ein bestätigtes, seither
  ungestörtes `LEER` wird unter jeder neuen Marke (`bind`, `reset_visit`) mit `evidence:"referenz_bestaetigt"`
  wiederholt, auch unter der ersten.
- **Bridge:** unverändert. `leerbild_bestaetigen` läuft als `ObserveBoard(UNBEKANNT)` und erscheint als
  `board_evidence`. Der E-78-Durchgangsschutz verwirft auch diese Zeile; die Regel „Leerbild nach Neuaufnahme
  schließt keinen Durchgang mit Darts“ bleibt. Folge für den Neustart mit steckenden Darts: Der geschützte
  Durchgang bleibt manuell; nach „Weiter“ ohne Entnahme meldet der Worker nur den Hinweis, kein `LEER`, bis der
  Nutzer das Leerbild bestätigt.
- **UI:** Bei `board_evidence="leerbild_bestaetigen"`, nicht manuellem Betrieb und bedienbarem Knopf
  (`data-action="recapture-empty"`) lautet die Aufnahmezeile „… Board leer? Darts entfernen, Hand weg, dann
  „Leerbild neu aufnehmen“.“ (kein Fehlerhinweis). Der Text nennt die vorhandene Knopfbeschriftung.

## P1.1: Dauerhafter Kamerabetrieb (E-68)

Die Bridge startet den Worker im Live-Modus beim Serverstart. Der Prozess und die Bildquelle
bleiben über Spielwechsel, „Test beenden“ und „Fortsetzen“ geöffnet. Beim Serverende sendet die
Bridge `stop`. Bei einem tatsächlichen Prozessausfall gilt weiterhin der dokumentierte Backoff.
Der vom Server gestartete Worker wartet mit `LOCALDARTS_LIVE_MANAGED=1` auf die erste Spielbindung.
Der Aufruf des Workers ohne diese Einstellung behält das Verhalten vor der ersten Marke bei.

| Server an Worker | Felder | Wirkung |
|---|---|---|
| `rearm` | `binding`, `context` | Bricht eine laufende Leerbildaufnahme ab. Verwirft den Automaten und baut ihn mit dem nächsten vollständigen, unter der neuen Bindung angeforderten Bildsatz neu auf. |
| `standby` | `binding` | Bricht eine laufende Leerbildaufnahme ab und verwirft den Automaten. Die Quelle liefert weiter Kamerastatus und Bildsätze. Die Erkennung pausiert, es gibt keine Dart- oder Boardmeldungen. |

- Beide Kommandos brauchen eine streng steigende ganzzahlige Marke. Der alte Bildsatz bleibt
  an seiner bisherigen Marke. Der Sequenzzähler läuft im selben Prozess weiter. `rearm` beendet
  den Standby und geht dem `reset_visit` für den neuen Durchgang voraus. Bereits unterwegs
  befindliche Meldungen werden anhand der Marken verworfen.
- `status` und `error` tragen zusätzlich die beim Senden gültige `binding`. Ab dem ersten `rearm`
  oder `standby` wertet die Bridge für den aktuellen Modus nur Meldungen ab dessen Marke aus.
  Im Standby lautet der Live-Status `ready=false`, `reason="kein Spiel"`. Die Kameradiagnose
  bleibt sichtbar. Die UI zeigt Standby als Betriebszustand.
- Nach jedem `rearm` gilt die Leer-Referenz wie beim Prozessstart als unbestätigt (E-81).
  Bis zur erfolgreichen `reference_recapture` mit ausdrücklicher Nutzerbestätigung ist der
  P1.2a-Boardhinweis `UNBEKANNT` mit `evidence="leerbild_bestaetigen"` die einzige Spielmeldung
  des Workers. Mit Übernahme der geprüften Aufnahme meldet er `LEER` mit `evidence="leerbild_neu"`.
- Beim Neubinden schützt E-78 einen Durchgang mit aktiven Darts vollständig vor automatischen
  Ereignissen. Ein zuvor geschärfter Durchgang ohne aktive Darts wird beim Neubinden auf
  `UNBEKANNT` gesetzt. Bis zur Annahme eines neuen `LEER` filtert die Bridge `BELEGT` und
  Dartmeldungen für diese Spielbindung. Das gilt auch, wenn eine manuelle Eingabe das `LEER`
  einer bereits übernommenen Leerbildaufnahme unterwegs durch eine neue Marke entwertet.
- `GET /api/live` und WebSocket-`live` enthalten die Kennung `reference_context_id` als
  Zeichenkette. Sie bezeichnet den aktuellen Worker-Anlauf, wechselt bei Worker-Start,
  `rearm` und `standby` und ist ohne laufenden Worker `null`. `reset_visit` und `bind` innerhalb
  desselben Anlaufs lassen die Kennung bestehen.
- `POST /api/matches/{match_id}/reference-recapture` verlangt zusätzlich zu `confirmed` und
  `base_revision` die `reference_context_id` aus dem angezeigten Live-Status. Die UI hält sie beim
  Öffnen des Bestätigungsdialogs fest. Wechselt sie bei geöffnetem Dialog, muss die Bestätigung
  erneut geöffnet werden. Fehlende, `null` oder veraltete Kennungen beantwortet der Server mit
  `409` und „Ansicht veraltet – bitte Leerbild erneut bestätigen.“ Die Ablehnung erzeugt keinen
  Workerauftrag. Das gilt für unbestätigte und bereits bestätigte Leer-Referenzen.

## P1.2b Schritt 2 – Objektveto bei der Leerbildaufnahme (E-80)

- Für jede Leerbildaufnahme prüft der Worker den Bildsatz des vorbereiteten Automaten gegen
  die Kalibrierreferenz K. Die Prüfkontexte werden einmal je Kalibrierung aufgebaut und bei
  `rearm` und `standby` weiterverwendet. Eine widersprechende Kamera, ein fehlender Prüfkontext
  oder ein Prüffehler genügt zur Ablehnung. Die ausdrückliche Nutzerbestätigung und alle
  bisherigen Vorbedingungen bleiben erforderlich.
- Während der Objektprüfung meldet `reference_recapture` weiterhin `state="checking"`, jetzt mit
  `message="Objektprüfung läuft"`. Ein Hilfsthread prüft den aufgenommenen Bildsatz, während
  der Worker Kommandos und neue Bildsätze verarbeitet. Neue Sätze sichern die Kamerafrische
  und die ununterbrochene Ruhe bis zur Archivierung. Die bisherige Referenz bleibt bis zum
  atomaren Austausch installiert. Die Objektprüfung zählt zur Worker-Frist von jetzt 12 s.
  Die Bridge wartet bis zu 15 s auf die Antwort.
- Nach erfolgreichem Veto prüft der Worker den aktuellen Satz mit der strengen Vollbildregel
  des Automaten gegen die vorbereitete Leer-Referenz. Am Schlusstor nach E-83 unter
  `_rebind_lock` autorisiert nur ein nach Veto, Archivierung und Journal gelesener,
  vollständiger und kamerafrischer Satz den Austausch und `LEER`. Er muss gegen die neue
  Referenz im Vollbild leer sein. Das Alter seiner Kamerabilder zum Entscheidungszeitpunkt (`clock() - min(source_t)`, E-84)
  darf `max_frame_gap_s` nicht überschreiten. Das Veto muss für alle Kameras `ok` sein.
  Bindung, Stop und Worker-Frist werden am selben Tor geprüft.
- Eine Ablehnung erscheint als `reference_recapture` mit `state="failed"` und verständlichem
  Grund. Ein vorliegendes Veto-Ergebnis steht in `measurements.object_veto` und im Journal.
  Eine angenommene Prüfung wird im bestehenden Capture unter `detection.object_veto`
  archiviert. `decision` enthält das Gesamtergebnis und `cameras` die Kennzahlen je Kamera,
  darunter `zones` mit `n` und `l`, `drift_px` und `reason`. Archiviert werden weiterhin die
  bisherigen Vorher-/Nachher-Bilder.
- `bind`, `rearm` und `standby` brechen die laufende Aufnahme ab. Kameraausfall oder
  Generationswechsel während der Prüfung führen zu `failed`. Ein abgebrochener Prüflauf
  kann die Referenz nicht mehr übernehmen. Bei Stop endet die Aufnahme ohne Ergebniszeile.
  Hängt der Prüflauf dauerhaft, wird der Live-Server über seinen normalen Startweg neu gestartet
  (`Start-Live501.ps1 -Live`); die nächste Aufnahme nennt das erst ab `RECAPTURE_THREAD_HANG_S` = 8 s Laufzeit
  der alten Prüfung, vorher wartet sie auf deren Ende (K1b).
- Nach einem Worker-Neustart wartet die Bridge wie nach `rearm` auf ein unter der aktuellen
  Bindung angenommenes `LEER`. Bis dahin filtert sie `BELEGT` und Dartmeldungen. Das gilt
  auch, wenn eine manuelle Buchung einen Durchgang mit zuvor geschärfter Automatik ergänzt.

## P1.2c – Kamerabilder für die Leerbild-Bestätigung (E-73)

Die Protokollversion bleibt 1.

| Richtung | `type` | Felder |
|---|---|---|
| Server an Worker | `snapshot` | `request_id` (nichtleere Zeichenkette) |
| Worker an Server | `snapshot` | `request_id` (Echo), `cameras` (Kamera-ID → `{status, at, jpeg, reason}`) |
| Worker an Server, während ein Snapshot aussteht und keine Ablehnung wartet | `snapshot` | `request_id` (Echo), `available: false`, `reason` |

- Die Kameraschleife hinterlegt Bildreferenzen und Zeitstempel aus dem letzten Leseschritt,
  auch im Standby. Bei einem unvollständigen Satz verwendet die Vorschau bereits gepufferte
  Einzelbilder mit bestätigter Gerätegeneration. Ein Hilfsthread kodiert die Bilder.
- Ein Schreib-Thread gibt vollständige JSONL-Zeilen in Reihenfolge der Warteschlange aus.
  Bei `stop` oder stdin-EOF hat der Worker bis zu 0,75 s für Vision-Stopp und Quellenfreigabe.
  Nach der Quellenfreigabe erhält der Schreib-Thread bis zu 3 s Restfrist. Im Normalfall
  stellt er währenddessen die ausstehenden Zeilen an die lesende Bridge zu. Nach Ablauf
  der Stoppfrist endet der Worker mit Exitcode 3, sofern keine volle Warteschlange den Stopp
  ausgelöst hat. Die Bridge wartet bis zu 1 s auf das
  Schreiben von `stop` und danach standardmäßig 4 s auf das Worker-Ende. Anschließend
  folgt `terminate` und nach weiteren 2 s bei Bedarf `kill`.
- Erreicht die Ausgabequeue 2.000 wartende JSONL-Zeilen oder passt eine zusammengehörige
  Gruppe von Zeilen nicht mehr hinein, beendet der Worker die Ausgabeannahme, gibt die
  Kameras frei und meldet den Leserausfall auf stderr. Bereits eingereihte Zeilen können
  in der vorgesehenen Restfrist abfließen. Der Worker endet mit Exitcode 4. Die Bridge
  behandelt das Ende wie einen Absturz und startet mit unbestätigtem Leerbild neu (E-81, E-85).
- Vom Annehmen bis zum Flush hält der Worker höchstens einen Snapshot und eine weitere
  Antwort mit `available: false`. Solange die Ablehnung aussteht, bleiben weitere
  Snapshot-Anfragen ohne Worker-Antwort. Dafür greift der HTTP-Timeout.
- Pro Kamera enthält `status` den Kamerastatus. Bei einem frischen Bild ist `at` seine
  Aufnahmezeit in Unix-Sekunden, `jpeg` das Base64-kodierte JPEG (Breite höchstens 320 px,
  Qualität 70) und `reason` gleich `null`. Bei fehlendem, älter als einer Sekunde erfasstem
  oder nicht kodierbarem Bild sind `at` und `jpeg` gleich `null` und `reason` enthält den Grund.
- `GET /api/live/snapshot` antwortet mit `{available: true, cameras}` oder
  `{available: false, reason}`. Gleichzeitige Anfragen teilen die ausstehende Antwort. Nach
  zwei Sekunden oder bei Worker-Ende wird sie als unverfügbar gemeldet. Fremde oder verspätete
  Kennungen werden verworfen. Der Endpunkt nutzt die bestehenden Host-Regeln und
  `Cache-Control: no-store`. Bilder bleiben in Worker, Bridge und Browser im Speicher.
- `GET /api/live` und WebSocket-`live` enthalten `standby` (bool). Das Feld ist bei
  aktivierter Live-Strecke ohne Spielbindung wahr. Die Statuszeile meldet im Standby auch
  Kamerastörungen. Im Standby und beim Wechsel der Live-Bindung erhält die bisherige Ansicht
  die Felder `enabled`, `running`, `ready`, `standby`, `reason`, `cameras` und `calibration`.
  Im Standby erhalten alle offenen Spielansichten diesen Kamerastatus. Eine Leerbildmeldung
  gehört zu ihrer `match_id` und `reference_context_id`.
- Die Vorschau ist lesend. Die Leerbildaufnahme prüft frische Bilder weiterhin über
  `reference_recapture` mit Objektveto und Schlusstor nach E-83/E-84.

## Geführte Neukalibrierung (F3.6b1)

| Richtung | `type` | Felder |
|---|---|---|
| Server an Worker | `calibrate` | `request_id`, `confirm_board_empty` |
| Worker an Server | `calibration_result` | `request_id`, `ok`, `dir`, `cameras`, `reason` |
| Server an Worker | `activate_calibration` | `request_id`, `dir` |
| Worker an Server | `calibration_activated` | `request_id`, `ok`, `dir`, `reason` |

- Beide Kommandos setzen Standby und einen mit `--calibration-pointer` konfigurierten Zeiger voraus.
  `request_id` ist eine Zeichenkette mit 1 bis 128 Zeichen und wird in der Antwort zurückgegeben.
  `reason` ist bei Erfolg `null` und bei einer Ablehnung eine Erklärungszeichenkette.
  Solange ein Kalibrierauftrag läuft, protokolliert der Worker Wiederholungen derselben
  `calibrate`-Anfrage nur auf stderr. Andere Kennungen werden abgewiesen.
- `calibrate` verlangt den JSON-Wert `true` für `confirm_board_empty`. Die laufende Quelle liefert
  acht frische, unterschiedliche Bildsätze im Abstand von mindestens einer Sekunde. Die Ruheprüfung
  vergleicht jedes Bild mit dem ersten Bild seiner Kamera. Bewegung, fehlende frische Bilder oder
  ein Wechsel der Kamerageneration brechen die Aufnahme ab. Eine Spielbindung während der Aufnahme
  bricht diese ebenfalls ab. Während eines laufenden Fits verarbeitet der Worker weiterhin
  Kamerabilder und Kommandos, die Erkennung bleibt bis zum Ergebnis pausiert.
- Der Fit verwendet die aktive Kalibrierung als Startwert und schreibt neben dem Zeiger zunächst
  in `.<name>.tmp`. Nach dem Fit veröffentlicht der Worker den neuen direkten Unterordner
  `JJJJ-MM-TT_HHMMSS` per Umbenennung. Bei einem Stopp während des Fits bleibt der Zielname
  unveröffentlicht. Temporäre Ordner sind von der Aktivierung ausgeschlossen. Existiert der
  Zielordner bereits, schlägt der Auftrag fehl. `dir` enthält den veröffentlichten Namen oder
  `null`. `cameras` enthält je
  Kamera `{ok, normal_rms_mm, cv_rms_mm, reason}`. Fehlende Messwerte sind `null`, bei einem
  Abbruch vor dem Fit ist `cameras` leer. `ok` erfordert für alle Kameras höchstens 1,5 mm
  Normal-RMS und CV-RMS sowie höchstens 1,8 mm RMS für jedes Eingabebild (CAL-010).
- `activate_calibration` nimmt den Ordnernamen aus `dir` entgegen. Der direkte Unterordner muss
  die Kalibrierung, das Referenzbild und einen bestandenen `fit-report.json` für jede laufende
  Kamera enthalten. Der Worker baut alle Prüfkontexte und Identitätsreferenzen auf, bevor er den
  Zeiger mit den SHA256-Hashes atomar ersetzt. Die laufende Bildquelle übernimmt die neuen
  Identitätsreferenzen, und der Worker meldet die neue `calibration` im Status. Bei Fehlern bleibt die
  bisherige Kalibrierung aktiv. Ein früherer gültiger Ordner lässt sich mit demselben Kommando
  wieder aktivieren. Die Kalibrierordner bleiben erhalten.

## K1: Leer-Referenz automatisch, nie stilles Verwerfen (02.12.2026, E-136)
Ändert P1.2a/E-63 für den Normalfall. Additiv; ältere Gegenseiten ignorieren die neuen Felder/Typen.
- **Automatik (Worker):** Ist die Leer-Referenz unbestätigt (Prozessstart, `rearm`, nach Standby) und gibt es eine
  Marke ≠ 0, startet der Worker selbst die unveränderte Prüfung `reference_recapture` (Frische, Identität, Ruhe,
  Lagekompensation, Objektveto, Archiv, Schlusstor) mit `request_id="auto-<n>"` (je Worker-Lauf fortlaufend) unter
  seiner aktuellen Marke, frühestens `REFERENCE_SETTLE_S` nach dem ersten vollständigen Bildsatz. Abstand zum
  nächsten Versuch (Zeit von `clock`, K1b): `AUTO_REFERENCE_BACKOFF_S` = 3 s → 6 s → 10 s (gedeckelt) bei
  Ablehnungen in Folge (Objekt, sonstige Ablehnung); 3 s und Stufe zurück auf Anfang nach Ablehnung wegen Bewegung/
  Licht (`licht`), nach neutralem Abbruch (z. B. neue Marke, Nutzeraufnahme), bei jeder neuen Marke und sobald sich
  das Bild gegenüber dem ersten Bildsatz nach dem letzten Versuch deutlich ändert (Stichprobe jedes 8. Pixels,
  ≥ 12 Pixel einer Kamera mit > 40 Stufen Differenz; z. B. Hand beim Ziehen) – dann frühestens 3 s nach der Änderung.
  Die Änderungsprüfung plant nur; jede Übernahme durchläuft alle Prüfungen. Solange Bewegungsmaske oder
  Objektprüfung eines Versuchs noch laufen, keiner. Erfolg: wie die Nutzeraufnahme `reference_recapture
  state="succeeded"`, dann `board LEER evidence="leerbild_neu"`. Voraussetzung wie bisher: Capture-Archiv
  (`--test-data-dir`). `--manual-reference` schaltet die Automatik ab (nur Nutzerbestätigung wie E-63).
  Eine Nutzeraufnahme (`reference_recapture` von der Bridge) beendet einen laufenden automatischen Versuch; das Feld
  `automatic` in Eingabezeilen wird ignoriert. Läuft die Bewegungsmaske eines beendeten Versuchs noch, entsteht die
  der Nutzeraufnahme parallel; läuft dessen Objektprüfung noch, prüft die Nutzeraufnahme weiter die Ruhe und startet
  ihre eigene Objektprüfung erst danach (nie zwei gleichzeitig). Erst wenn ein solcher Thread älter als
  `RECAPTURE_THREAD_HANG_S` = 8 s ist, scheitert die Aufnahme mit „… hängt offenbar. Live-Server beenden und mit
  Start-Live501.ps1 -Live erneut starten.“ (K1b).
- **LEER nach gescheiterter Nutzeraufnahme (K1b):** Die Bridge bindet vor jeder Nutzeraufnahme neu und verwirft
  Board-Zeilen, solange sie läuft. Mit jedem Nutzerauftrag vergisst der Worker daher, unter welcher Marke er das
  bestätigte LEER zuletzt gesendet hat; scheitert die Aufnahme, folgt bei bestätigter Referenz und ruhigem leerem
  Board erneut `board LEER evidence="referenz_bestaetigt"` unter der aktuellen Marke (bei Erfolg ohnehin
  `leerbild_neu`).
- **Zustand in `status` (Worker → Bridge):** optionales Feld `reference`: `{"confirmed": true}` oder
  `{"confirmed": false, "cause": c, "message": Text}` mit `c` ∈ `einregeln` (Einregelzeit läuft), `pruefen`
  (Versuch läuft), `objekt` („Objekt erkannt (Kamera …) – bitte entfernen.“), `licht` („Licht oder Bild hat sich
  geändert – bitte kurz warten.“; Bewegung/Bildänderung während der Prüfung), `warten` (sonstige Ablehnung, neuer
  Versuch folgt), `manuell` (Automatik aus oder kein Archiv: „Board leer? Darts entfernen, dann „Leerbild neu
  aufnehmen“.“). Fehlt ohne Automat und im Standby. Eine Änderung löst sofort eine `status`-Zeile aus, sonst
  Herzschlag. Der P1.2a-Hinweis `board UNBEKANNT/leerbild_bestaetigen` bleibt unverändert (einmal je Marke).
- **Verworfener Dart (Worker → Bridge):** neuer Typ `{type:"dart_discarded", binding, reason}` mit `reason` ∈
  `leerbild_unbestaetigt`, `ausfall`, `marke` für jeden Dart, den der Worker nicht als `dart` sendet (ab Marke ≠ 0).
  Die Bridge zählt ihn als `discarded` und setzt `notice="dart_verworfen"` (Zeilen eines anderen Laufs oder vor
  dem aktuellen Moduswechsel: `stale`). Spielkommandos entstehen daraus nie.
- **Bridge:** `/api/live` enthält zusätzlich `reference` (letzter Worker-Zustand, `null` bis zur ersten Statuszeile
  eines Laufs bzw. bei älterem Worker) und `reference_hint` (Klartext oder `null`): gesetzt, solange der Lauf bereit,
  ein Spiel gebunden und `reference.confirmed=false` ist. Im geschützten Durchgang (P1.4/E-78, Neustart mit Darts)
  lautet er „Erkennung neu gestartet – bitte Darts ziehen; bisherige Darts bleiben gezählt.“ (bei Ursache `licht`
  plus deren Text), sonst `reference.message`. `reference_recapture` mit `request_id` `auto-…` verändert den
  Nutzer-Aufnahmezustand `reference_recapture` nicht; nur `state="succeeded"` wirkt: Hat der aktuelle Durchgang
  aktive Darts, wird er geschützt (E-78, wie bei der Nutzeraufnahme) – auch wenn die Meldung wegen neuerer Marke
  verworfen wird –, damit das folgende LEER ihn nie als Entnahme schließt; bei gültiger Marke wird
  `board_evidence` gelöscht. Ohne aktive Darts schärft das folgende LEER den Durchgang wie bisher.
- **UI:** `reference_hint` ist die Spielanweisung (vor allen Board-Hinweisen), verworfene Darts stehen im Detail;
  die Live-Zeile zeigt ihn ebenfalls. Der Knopf „Leerbild neu aufnehmen“ bleibt als Rückfall.
- **Restrisiko (E-63):** Das Objektveto übersieht dünne/farbgleiche Strukturen (Messung 26/248 synthetisch). Deshalb
  bleibt ein Durchgang mit aktiven Darts nach automatischer Übernahme bis „Weiter“ manuell (E-78).

## H1: Automatischer Leerbildversuch nach Entnahme mit Restabdruck (06.12.2026, HW3-Nacharbeit)
Additiv zu K1; ältere Gegenseiten ignorieren die neuen Felder.
- **Anlass (Worker):** Referenz bestätigt, Automatik aktiv (Archiv, ohne `--manual-reference`), Marke ≠ 0 und
  `DetectionMachine.removal_residue()`: Seit der letzten LEER-Bestätigung wurde eine Entnahme erkannt, der Automat ist
  ruhig (`RUHE`), Board `TEILENTNAHME`, `BELEGT` oder `UNBEKANNT/referenz_veraltet`, es bleibt eine Abweichung zur
  Leer-Referenz, keine unerklärte Struktur, und **jeder noch bekannte Dart ist in mindestens `removal_min_cameras`
  (2) Kameras verschwunden**. Ein bekannter Dart, der noch in der Kameramehrheit steht (Board oder Surround), schließt
  den Anlass aus – das Objektveto prüft nur bis 170 mm.
- **Ruhe:** Der Anlass muss `RESIDUE_QUIET_S` = 5 s bestehen, ohne dass sich die K1b-Stichprobe (jedes 8. Pixel,
  ≥ 12 Pixel einer Kamera mit > 40 Stufen) gegenüber dem Beginn ändert; eine Änderung beginnt die 5 s neu und setzt
  die Backoff-Stufe zurück. Danach startet der Worker die unveränderte K1-Prüfung (`request_id="auto-<n>"`, Frische,
  Ruhe ≥ 1 s, Lagekompensation, Objektveto, Archiv, Schlusstor) mit zusätzlichem Feld `trigger="entnahme"` in allen
  `reference_recapture`-Meldungen dieses Versuchs. Wiederholung nach Ablehnung mit denselben Stufen
  `AUTO_REFERENCE_BACKOFF_S` (3 s → 6 s → 10 s).
- **Ablehnung durch Objektveto:** `status.reference` = `{"confirmed": true, "cause": "objekt", "message":
  "Objekt erkannt (Kamera …) – bitte entfernen."}`, bis ein Versuch gelingt oder der Automat ruhig ohne Anlass ist
  (LEER, neuer Dart). Andere Ablehnungen bleiben ohne Hinweis (neuer Versuch folgt). Board bleibt nicht leer.
- **Erfolg:** wie K1 `reference_recapture state="succeeded"` (mit `trigger`), dann `board LEER evidence="leerbild_neu"`;
  `status.reference` = `{"confirmed": true}` (keine Meldung).
- **Bridge:** `reference.confirmed=true` mit `message` ergibt `reference_hint` = diese Meldung. Ein Auto-Erfolg mit
  `trigger="entnahme"` schützt den Durchgang nicht (kein E-78-Schutz): Das folgende LEER schließt ihn wie eine
  normale Entnahme (`TAKEOUT`). Ohne `trigger` (unbestätigte Referenz, Neustart) bleibt K1 unverändert.
- **Restrisiko:** Ein nie erkannter Dart ohne unerklärte Struktur, oder ein steckender Dart, dessen gespeicherte
  Projektion in zwei Kameras durch Nachbardarts/Wackeln verfälscht wurde, würde außerhalb des Vetobereichs (> 170 mm)
  in die Referenz übernommen.
