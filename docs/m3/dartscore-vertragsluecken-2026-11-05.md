# dartscore v0.1.0 gegen Vertrag v0.2 – Lückenanalyse (05.11.2026)

**Art des Nachweises: ausschließlich CODEINSPEKTION.** Kein Testlauf, kein Import, kein npm. Kein Eintrag ist ein Testergebnis; alle Fall-IDs bleiben formal `NOT_RUN`. Zeilenschätzungen sind Schätzungen, keine Messwerte.

- **Prüfgegenstand:** `.local/oss_sandbox/dartscore/` (Tag v0.1.0, `9598b54`). Pfade unten relativ zu `backend/src/dartscore/`, sofern nicht `frontend/…`, `tools/…` usw. Kurzformen: `base.py`, `x01.py`, `checkout.py`, `dart.py` = `game/…`; `games.py` = `services/games.py`; `detection.py` ohne Präfix = `vision/detection.py`; `app.py` = `api/app.py`.
- **Patch-Vergleich:** `dartscore_src_run/` weicht laut `diff -r` nur in `vision/sources.py` ab (Format-Parameter beim `open`, unter Windows kein `cap.set`). Alle Befunde gelten für beide Stände.
- **Sollvorgaben:** N2 = `03_X01_und_Spielzustandsvertrag.md`, N3 = `04_Daten_Integritaet_Backup_Sicherheit.md`, N4 = `06_Kern_Akzeptanzfaelle.md`.
- **Nicht geprüft:** `game/`-Modi außer X01, `vision/calibration`/`board`/`referee`/`model`, Bildteil von `vision/detection.py`, Abhängigkeiten (Laufzeitverhalten), Frontend außer gezielter Suche. Bei HIL-Fällen beschreibt der Status nur, was der Code strukturell zulässt.

**Ergebnis (45 Fälle):** erfüllt 13 · teilweise 14 · nicht erfüllt 17 · nur HIL prüfbar 1. Die 13 `erfüllt` sind fast nur Punktearithmetik. Die Ereignis-, Daten- und Sicherheitsfälle scheitern an fehlenden Vertragskonzepten, nicht an einzelnen Fehlern.

## 0. Neue Fehlerbefunde mit Belegen

| # | Befund | Beleg |
|---|---|---|
| F1 | Checkout bucht Leg/Match sofort beim Dart. Es gibt keine vorläufige Phase. | `game/base.py:275-276, 284-286, 314-327`; `services/games.py:569-574` |
| F2 | „Next“ ist nicht an einen Visit gebunden. Ein zweites Next überspringt den Folgespieler und erfindet dessen 3 Misses. | `game/base.py:160-162, 291-300`; `api/games.py:135-137` |
| F3 | Solo: Manuelles Next, danach Takeout erzeugt automatisch einen ganzen Geistervisit mit 3 Misses. Die Prüfung `turn.player == current_player` greift bei 1 Spieler immer. | `services/detection.py:244-250`; `game/base.py:122, 291-300`; `game/base.py:202-205` |
| F4 | Dart im Fehlerpfad: `game.throw` läuft vor dem Commit, ohne Rollback. Die Detektorschleife loggt nur und läuft weiter. Der nächste Dart hinterlässt eine `seq`-Lücke; beim Replay fehlt der Dart still. | `services/games.py:266-268`; `services/detection.py:214, 132-133` |
| F5 | Blockierter Detektor: Nach 8 s Ruhe wird das aktuelle Bild zum Leer-Referenzbild. Das ist ein Timeout-Fake-Leerzustand (ohne Takeout-Event). | `vision/detection.py:354-363`; `config.py:84` |
| F6 | Nach jedem Start, Reset, `set_enabled` oder Kalibrierwechsel gilt das erste Bild als leeres Board, auch mit steckenden Darts. | `vision/detection.py:336-339, 281-289`; `services/detection.py:72-82, 97-102` |
| F7 | Auto-Realign ist Standard, läuft auch im offenen Visit und baut den Detektor neu. Das ist heimliche Neukalibrierung plus Verlust von `darts_in_turn`. | `config.py:93`; `services/calibration_monitor.py:70, 83`; `api/calibration.py:57-59, 124`; `api/app.py:192` |
| F8 | Korrektur überschreibt `segment/multiplier/source` in der Eventzeile. Undo löscht die Zeile. Die Historie ist nicht append-only. | `services/games.py:316-317, 344-345, 295` |
| F9 | Kritisches Korrektur-Replay: Die Eventliste hat keine Spieler-/Visit-Bindung. Nach Korrektur eines Checkouts rutschen Folge-Darts in den alten Leg oder die Korrektur wird als Ganzes abgelehnt. | `game/base.py:25-31, 245-248`; `services/games.py:330-337` |
| F10 | `correct()` (Standard-UI-Pfad mit `turn_index:-1`) kann den Sieg-Dart eines nicht-letzten Legs nicht erreichen, weil `legs[-1]` schon der neue, leere Leg ist. | `game/base.py:174-179, 326`; `frontend/src/pages/Play.tsx:125` |
| F11 | Bust setzt den In-Status nicht zurück (N2 §3). Bei 301/501/701 unerreichbar (max. 180 pro Visit), aber erreichbar mit Handicap-Start oder 101/170. | `game/x01.py:62-67, 10, 30` |
| F12 | Absturz zwischen Dart-Commit und Status-Commit: Game bleibt `active`, Replay ist `finished`. `_load_active` ruft `_after_change` nicht auf; `create` verlässt das Spiel ohne Statuswechsel. Es bleibt dauerhaft verwaist und fehlt in `history`. | `services/games.py:541-580, 524-535, 177-183, 145` |
| F13 | Undo/Korrektur informieren den Detektor nicht (nur `next`/`new_game`). `darts_in_turn` kann von der Wertung abweichen. | `services/detection.py:254-259`; `services/games.py:282-297` |
| F14 | `back_to_turn_start` löst Takeout aus, obwohl ältere Darts stecken können (z. B. nach manuellem Next). | `vision/detection.py:441-448, 291-294, 494-496` |
| F15 | Eingefrorene oder ausgefallene Kamera liefert weiter `latest()`. `_latest` wird beim Reconnect nie geleert, das Frame-Alter nirgends geprüft. | `vision/camera.py:93-94, 120-142`; `services/detection.py:143-149` |

## 1. Akzeptanzfälle (CODEINSPEKTION)

### X01

| Fall | Status | Begründung |
|---|---|---|
| X01-01 | erfüllt | `game/x01.py:57-70`, `game/base.py:277-279`: 481→421→420, Visit gesperrt, kein Legsieg. |
| X01-02 | erfüllt | `x01.py:51-55` zählt Nicht-Opener mit 0; D20 öffnet und zählt. |
| X01-03 | erfüllt | `game/checkout.py:25-36`: Master = Double oder Triple. |
| X01-04 | nicht erfüllt | Score 0 stimmt, aber `legs_won`/`winner` steigen beim Dart (F1). Negativorakel „Sieg vorzeitig endgültig“ tritt ein. |
| X01-05 | teilweise | Arithmetik richtig, Dart 3 gesperrt (`base.py:266-267`); „vorläufig“ fehlt (F1). |
| X01-06 | erfüllt | `x01.py:60-66`: Bust, Rest 40, 3. Platz gesperrt. |
| X01-07 | erfüllt | `x01.py:59, 66`: kein negativer Rest. |
| X01-08 | erfüllt | `x01.py:58-59`: Rest 1 ist Bust. |
| X01-09 | erfüllt | Gleiche Regel für Master (`min_left=2`). |
| X01-10 | teilweise | D25 korrekt als Double (`game/dart.py:54-55`); final sofort statt erst bei Takeout/Next (F1). |
| X01-11 | erfüllt | `x01.py:60-61`: S25 ist kein gültiger Finisher. |
| X01-12 | teilweise | T1 gültig (`checkout.py:32`); Final-Semantik fehlt (F1). |
| X01-13 | teilweise | Straight Out richtig (`checkout.py:28-29`); Final-Semantik fehlt (F1). |
| X01-14 | teilweise | Replay ergibt genau einen Sieg, aber Sieg wird zwischenzeitlich gebucht und zurückgenommen (`games.py:576-578`). Bei mehreren Legs scheitert `correct()` am Sieg-Dart (F10). |
| X01-15 | erfüllt | `x01.py:59, 66`: Rest 40, kein −20. |
| X01-16 | erfüllt | 501→501→461, `game/stats.py:95` zählt 3 Darts; keine Position bei manueller Eingabe. |
| X01-17 | erfüllt | `legs_to_win=2`, Starter-Rotation `base.py:326`, kein Leg 4 (`base.py:320-322`). „Abschluss“ ist hier der Checkout-Dart, siehe F1. |
| X01-18 | erfüllt | `x01.py:15-17`, `base.py:80`; UI-Standard 501/single/double/1 (`NewGame.tsx:142-150`), dort aber aus `localStorage` überschreibbar. |
| X01-19 | erfüllt | `Dart.parse` nimmt MISS und 0 (`dart.py:34-35`), 3 Versuche, keine Koordinate. |

### Ereignis- und Boardzustände

| Fall | Status | Begründung |
|---|---|---|
| EVT-01 | nicht erfüllt | Reihenfolge Takeout→Next: zweites Next überspringt Spieler (F2). Reihenfolge Next→Takeout nur bei ≥2 Spielern geschützt, Solo: F3. |
| EVT-02 | nicht erfüllt | Kein Kommando-/Visit-Parameter (`api/games.py:135-137`). Nur UI-seitiges `busy` je Client; Aufrufe werden seriell nachgeholt (`Play.tsx:104, 144`). |
| EVT-03 | nicht erfüllt | `DartDetection` hat keine Visit-Bindung (`vision/detection.py:57-65`). `_second_look` läuft vor der Zustandsabfrage (`services/detection.py:200-206`); `active_state()`/`throw()` sind nicht atomar. |
| EVT-04 | nicht erfüllt | Keine Revision im Kommando (`api/games.py:89-96, 213-220`). K2 wird nie als Konflikt erkannt; bei gleichem Dart gewinnt der letzte Schreiber. |
| EVT-05 | teilweise | `removal`-Zweig löst keinen Takeout aus (`vision/detection.py:477-484`); kein `TEILENTNAHME`-Zustand, nur `Evaluation.kind`. Nachweis HIL. |
| EVT-06 | nicht erfüllt | Leer-Prüfung ist reiner Bildvergleich (`detection.py:440, 447`), ohne Hand-/Abdeckungsnachweis; Timeout setzt Leer-Referenz (F5). Kein `UNBEKANNT`. Nachweis HIL. |
| EVT-07 | nicht erfüllt | Visit endet einmal, aber Dart 2/3 werden als `implicit_misses` eingefügt (`base.py:296-300`) und zählen in `game/stats.py:95`. Negativorakel tritt ein. |
| EVT-08 | teilweise | Mehrspieler: keine Auto-Wirkung (`detection.py:457`, `services/detection.py:246-248`). Bewusstes Next erzeugt 3 Misses (`base.py:291-294`); Solo auch automatisch (F3). |
| EVT-09 | teilweise | Alter Dart bleibt in der Referenz und wird nicht neu gezählt; aber kein Warnhinweis, keine Sperre der Automatik für v2 (`services/detection.py:204`). |
| EVT-10 | nicht erfüllt | Kein Pausenkonzept (0 Treffer für `pause` in `backend/src/dartscore/**/*.py` ohne Migrationen). Reaktivierung = Reset, aktuelles Bild wird „leer“ (F6). |
| EVT-11 | teilweise | Sperre verhindert Buchung (`services/detection.py:204`). Das verworfene Ereignis steht nur im RAM-Deque und ggf. Aufnahme-`meta.json` ohne Visit-Bezug; keine Konflikt-/Ergänzungsführung. |
| EVT-12 | teilweise | `base.py:257-258` und `services/detection.py:242-243` schützen das finale Spiel. Keine Match-ID im Kommando: späte Events treffen ein neues aktives Spiel. Keine Ablehnungs-Auditspur. |
| EVT-13 | nicht erfüllt | Kein `HISTORISCH_KONFLIKT`. Entweder stille Neuberechnung mit falsch zugeordneten Folge-Darts oder Ablehnung (F9). |
| EVT-14 | nicht erfüllt | Original D20 wird überschrieben (F8). `x_mm/y_mm` bleiben in der DB, aber Heatmap paart sie mit der korrigierten Wertung (`services/stats.py:183-185`). |
| EVT-15 | nicht erfüllt | Keine Frischeprüfung (F15). Sim+HIL zur Bestätigung. |
| EVT-16 | nicht erfüllt | Kalibrierung hängt an `cfg.id`, Gerät unter Windows an Index (`sources.py:92`, `devices.py:120-137`); keine Identitäts-/Perspektivprüfung. Nachweis HIL. |
| EVT-17 | teilweise | Next ohne Kamera möglich; Score korrekt. Fügt aber 2 Miss-Darts in die Statistik ein; Folgespieler nur per Rotation, nicht wählbar. |

### Daten, Sicherheit, Offline

| Fall | Status | Begründung |
|---|---|---|
| SYS-01 | teilweise | Commit vor Publish (`games.py:268-269`), Replay beim Start. Event-ID ist nur `(game_id, seq)`. `PRAGMA synchronous` nicht gesetzt (`storage/db.py:24-29`): Stromausfallverhalten `unklar`. Fault-Injection nötig. |
| SYS-02 | teilweise | Visitwechsel selbst ist atomar (eine `next`-Zeile, Spieler abgeleitet). Status/Statistik liegen in zweiter Transaktion (F12). |
| SYS-03 | nicht erfüllt | F4: kein Status „nicht gespeichert“, Automatik läuft weiter, RAM und DB laufen auseinander. |
| SYS-04 | teilweise | SQLite-Online-Backup liefert konsistenten DB-Stand (`storage/backup.py:20-21`). Kalibrierung, Linse und Avatare fehlen; keine Revisionen; kein isolierter Restore-Pfad. |
| SYS-05 | nicht erfüllt | Kein geschütztes Vor-Update-Backup, kein Netzbackup. Teilziel entsteht direkt unter finalem Namen und zählt bei Rotation mit (`backup.py:19-23`); keine Integritätsprüfung. |
| SYS-06 | nicht erfüllt | `migrate()` läuft bei jedem Start ohne Vorab-Backup (`api/app.py:132`). Keine Rollback-Warnung, keine Sicherung neuer Daten. |
| SYS-07 | nicht erfüllt | Standard `0.0.0.0`, keine Authentifizierung (Abschnitt 4). Bindung an 127.0.0.1 ist per Konfiguration möglich, nimmt aber zugleich den Handyzugriff. Nachweis Dell-Netz. |
| SYS-08 | nicht erfüllt | Keine Origin-/Host-/CSRF-Prüfung; bodylose POST-Mutationen und `/ws` offen; Körpergröße unbegrenzt (Abschnitt 4). |
| SYS-09 | nur HIL prüfbar | Keine externen URLs in `backend/src`, `frontend/src`, `frontend/index.html`. Mobil-/Browserverhalten (`speechSynthesis`) und Offline-Erststart nur real prüfbar. |

## 2. Strukturlücken zum Vertrag und Ergänzungskosten im Fork

Kosten: klein < 100, mittel 100–350, groß > 350 geänderte/neue Produktivzeilen (Schätzung, ohne Tests).

| Thema | Ist-Stand (Beleg) | Lücke | Kosten im Fork |
|---|---|---|---|
| Drei Zustandsdimensionen | Wertung nur `_awaiting_next`, `_leg_break`, `Turn.closed` (`base.py:60, 236-238`); Board `DetectorState` idle/motion/blocked (`detection.py:38-42`); Betrieb nur `_enabled` (`services/detection.py:54`). Nichts davon persistiert. | Keine der drei Dimensionen existiert wie gefordert, Wertung und Board sind vermischt. | groß, 400–700 |
| Vorläufig vs. final | F1; `finished_at`, Status und Statistik werden beim Dart geschrieben (`games.py:560-575`). | I3 verletzt. Basisklasse trägt alle 16 Modi, Änderung wirkt überall. | groß, 300–500 |
| Implizite Misses | `Turn.implicit_misses`, `base.py:36, 52-53, 291-300`; `game/stats.py:95` zählt mit. | Vertrag: ungeworfen ≠ 0-Dart (DEF-V02-01). | klein, 40–90 (X01); Folgen für andere Modi `unklar` |
| Event-/Kommando-IDs, Idempotenz | Nur `(game_id, seq)` (`models.py:84`); `seq` wird nach Undo wiederverwendet (`games.py:295, 542`). `Takeout` ist leer (`detection.py:68-70`). | Keine ID, keine Leg-/Visit-/Set-ID, keine Zielangabe, kein Duplikatschutz. | mittel, 200–350 |
| Revisionen, optimistische Konkurrenz | Keine. `event_count` ist nur Anzeige (`games.py:663`). Hub verwirft älteste Nachricht ohne Sequenznummer (`hub.py:47-49`). | N3 §2 und EVT-04 strukturell unmöglich. | mittel, 120–250 |
| Rohvorschlag vs. korrigierte Wertung | F8. Nur `live_label` in Aufnahme-Metadaten, wenn `record` aktiv. | I7 verletzt; Originalherkunft `auto` geht verloren. | mittel, 150–300 |
| Position bei Korrektur | Engine verwirft sie (`base.py:190`, `games.py:331`), DB behält sie, Reload filtert bewusst (`games.py:72-80`). Kein Koordinatenraum, keine Kalibrierungsversion am Event. | Nicht unterscheidbar: Messposition / Wertungsposition; `URSPRUNG_UNVERÄNDERT…` fehlt. | klein, 30–80 (nach Roh-/Korrekturtrennung) |
| Teilentnahme | `removal` nur Diagnose (`detection.py:477-484`), `board_darts=None`. F14. | Kein Boardzustand, keine UI-/Spielsicht, Takeout-Fehlpfad. | mittel, 100–200 + HIL |
| Hand/Freeze ≠ leer | F5, F6, Hand-Nachweis fehlt (`detection.py:440`). | `UNBEKANNT` fehlt; Leerstatus nicht frische-/perspektivgebunden. | mittel bis groß, 200–400 + HIL |
| Atomarer Visit-Abschluss | Gut: Next als eine Zeile. Lücke: F12. | Wertungs-/Statuswirkung nicht in einer Transaktion. | klein, 60–120 |
| Absturz-Recovery | Auto-Resume (`games.py:524-535`), Detektor startet sofort (`app.py:141`), erstes Bild „leer“ (F6). Scheitern → stilles `aborted` (`games.py:536-539`); nur `GameError` wird gefangen. | Kein `RECOVERY_PRUEFUNG`, kein Abgleich Dartanzahl/Board. | mittel, 150–300 |
| Betrieb MANUELL/PAUSE/RECOVERY | Nur An/Aus plus Reset (`api/detection.py:39-49`). Manuelle Endpunkte sind immer offen (gut für Grundregel „Regeln hängen nicht am Kamerastatus“). | Keine Pause, keine Sperrgründe, keine Reaktivierungsprüfung. | mittel, 200–350 |
| Kamerafrische | `Frame.timestamp` wird im Erkennungspfad nicht genutzt; Teilmenge der Kameras reicht (`services/detection.py:143-151`). F15. | Keine Altersgrenze, Freeze-Erkennung, Aggregatstatus. | klein bis mittel, 80–180 |
| Takeout-Herkunft | Nur `source="auto"` auf `NextEvent`; keine Evidenz (Kameras, Frische, Referenzalter). Hub sendet `takeout` mit `None` (`services/detection.py:240`). | Status/Evidenz aus N3 §1 fehlt. Takeout ist nicht „Board leer verifiziert“ (F14). | klein bis mittel, 80–150 |
| Konflikt `HISTORISCH_KONFLIKT` | F9. Ablehnung oder stille Neuberechnung, Spielerbindung fehlt. | I2, I8 verletzt; K1–K3 bleiben Nutzerentscheidung. | groß, 300–600 |
| Spielzeit | Nur Wanduhr `created_at`/`finished_at` (`models.py:46-47`); Ende beim Checkout-Dart. | Keine Pausenintervalle, kein Monotonbezug, Ende nicht final. | mittel, 100–200 |
| Detektor-Spiel-Sync | F13. | Zählstände können divergieren. | klein, 30–80 |

**Summe im Fork (Schätzung): etwa 2 500–4 900 Zeilen**, konzentriert auf `game/base.py` (344), `services/games.py` (689), `services/detection.py` (293), `vision/detection.py`-Automat (≈190), zusammen ≈1 500 Zeilen. Der Umbauumfang übersteigt also den Umfang dieser Module, und die Änderungen an `base.py` treffen zusätzlich alle anderen Modi.

## 3. Modulempfehlung

| Modul (Zeilen) | Empfehlung | Geschätzter Aufwand | Begründung |
|---|---|---|---|
| `game/dart.py` (70) | **übernehmen** | klein, < 10 | Regeln korrekt; `parse("")` absichern (`dart.py:41`). |
| `game/checkout.py` (94) | **übernehmen** | keiner | Regelprädikate decken X01-Sollwerte ab. |
| `game/x01.py` (104) | **übernehmen+umbauen** | klein, 30–60 | `_score_dart` als reine Regelfunktion; In-Reset (F11); Modus-Klasse entfällt. |
| `game/base.py` (344) | **selbst neu** | groß, 400–700 | Jede Kernannahme ändert sich: Sieg beim Dart, implizite Misses, Events ohne Bindung, Index-Korrektur. Für X01 eigener Kern günstiger als Fork über 16 Modi. |
| `game/stats.py` (169) | **übernehmen+umbauen** | klein, 40–90 | Formeln nutzbar; ohne direkte Tests. Nur finale Visits, keine impliziten Misses. |
| `services/games.py` (689) | **selbst neu** | groß, 600–1 000 | Transaktions-, Korrektur-, Undo- und Recovery-Modell passt nicht. Hilfsteile (Spielerinfo, Teams) einzeln kopierbar. |
| `services/detection.py` (293) | **selbst neu** | mittel bis groß, 300–500 | Brücke braucht Visit-/Revisionsbindung, Frische, Moduslogik. `_second_look`/`_record` können Vorlage sein, `record` standardmäßig aus. |
| `vision/detection.py` Automat (≈190) | **selbst neu** | groß, 300–500 + HIL | F5, F6, F14 sitzen im Kern. Flächenklassifikation und `removal`-Idee als Primitive übernehmen; Bildteil hier nicht bewertet. |
| `vision/camera.py` (195) | **übernehmen+umbauen** | klein, 60–120 | Thread-/Reconnect-Struktur tragfähig; Frische, Freeze, Leeren von `_latest` ergänzen. |
| `vision/sources.py` (259) | **übernehmen+umbauen** | klein, 30–60 | Protokoll und `SyntheticSource` nutzbar; `OpenCVSource.open` durch eigene Logik ersetzen. Eigenes `vision/src/localdarts_vision/recording/live.py` nutzt Größe→FPS→FourCC, Sandbox-Patch dagegen Open-Parameter: Variante per Dell-Messung wählen. |
| `vision/devices.py` (143) | **selbst neu** | mittel, 150–250 | Stabile Identität nur Linux; Windows-Pfad ist Index-Probe ohne Backend/Name (`devices.py:120-137`). |
| `storage/db.py` (53) | **übernehmen** | klein, < 20 | `synchronous` bewusst setzen und begründen. |
| `storage/models.py` (139) | **übernehmen+umbauen** | mittel, 150–250 | Spieler-/Match-Tabellen nutzbar; Events als Append-only-Journal neu. |
| `storage/migrations/*` | **selbst neu** | klein | Keine Altdaten: eigene Basis statt 11 Fremdmigrationen; Alembic-Einbindung bleibt. |
| `storage/backup.py` (71) | **übernehmen+umbauen** | mittel, 150–250 | Online-API behalten; Temp-Datei + Prüfung + Umbenennen, 7/4/3, geschützte Generationen, Kalibrierung einschließen. |
| `api/app.py` (248) | **übernehmen+umbauen** | mittel, 100–180 | Host-/Origin-Prüfung, Auth, Körperlimit, Fehlercodes ergänzen. Router-Struktur bleibt. |
| `api/games.py` (237) | **selbst neu** | mittel bis groß, 250–400 | Kommando-Hülle mit ID/Zielstand/Revision ändert fast jeden Endpunkt. |
| `api/ws.py` (52), `services/hub.py` (50) | **übernehmen+umbauen** | klein, 40–100 | Origin/Auth, Nachrichten-Sequenz, Resync. |
| `config.py` (172) | **übernehmen+umbauen** | klein, 10–30 | Standardwerte ändern: Host lokal, `record=false`, `auto_realign=false`, `blocked_timeout`-Regel ersetzen. |
| Übrige `api/*` (`cameras`, `calibration`, `diagnostics`, `lens`, `players`, `stats`) | `unklar` | – | Nur gezielt gelesen; keine Bewertung ohne Rechte-Review. |

Reihenfolge: eigener X01-Kern + Journal zuerst gegen die X01-Sollfolgen testen, danach API, Detektor-Brücke, zuletzt Board-Zustand am Dell. Das ist eine Empfehlung, keine Architekturentscheidung; ADR und Freigabe stehen aus.

## 4. Fremd-Sicherheit (CODEINSPEKTION, grep-basiert)

| Thema | Fundstelle | Bewertung |
|---|---|---|
| Netzwerk-Bindung | `config.py:27`, `config.example.toml:10`, `packaging/config.template.toml:12`, `cli.py:45-48`; Dev: `frontend/vite.config.ts` `host: true` | Standard ist alle Schnittstellen, widerspricht N3 §6. |
| Authentifizierung | Kein `Depends(`, keine Middleware in `backend/src`; `create_app` ohne `add_middleware` (`api/app.py:154`). PIN nur Profilaktionen und laut `storage/models.py:32` „not a security feature“. | Fehlt vollständig. Im LAN offen u. a.: `api/games.py:152` (abort), `api/calibration.py:347` (Kalibrierung löschen), `api/detection.py:39-49`, `api/cameras.py:142, 156` (Bilder/Stream), `api/games.py:223` (Dart-Fotos), Export (`app.py:220`). |
| CORS/Origin | Keine CORS-Middleware, kein TrustedHost, `ws.py:17` akzeptiert ohne Origin-Prüfung. | Antworten sind für Fremdursprünge nicht lesbar und Preflights scheitern, aber bodylose POST bleiben möglich: `active/next`, `active/undo`, `active/abort`, `rematch`, `detection/reset`. WebSocket fremdseitig lesbar. DNS-Rebinding ungeschützt. Wirkung neuerer Browser-Sperren für lokale Netze: `unklar`. |
| Upload | `api/players.py:152` `await request.body()`, danach `services/avatars.py:41` | Grenze 12 MiB existiert, greift aber erst nach vollständigem Einlesen in den RAM. `cv2.imdecode` auf ungeprüften Daten (`avatars.py:43`), Pixelgrenze `unklar`. |
| Eingabegrößen | `api/games.py:58` `settings: dict[str, Any]`, `:67` `dart: str` ohne Längenlimit; kein Body-Limit im Server | Gespeicherte Settings unbegrenzt. |
| Eingabe-Robustheit | `dart.py:41` `""` → `IndexError`; `game/__init__.py:83` nicht-numerisches `legs_to_win` → `ValueError`, nur `TypeError` gefangen (`:119`) | HTTP 500 ohne Zustandsänderung; Nebenbefund. |
| Pfade | `services/recordings.py:55-60` prüft `kind` und Basisverzeichnis; Avatar-Pfad aus Integer-ID | Keine Traversal-Fundstelle. |
| Externe URLs Backend | Nur lokale Adressen `cli.py:56, 61, 84`, `api/app.py:240`; UDP-`connect` auf TEST-NET zur Schnittstellenwahl `app.py:104` | Keine Fremdziele. |
| Externe URLs Frontend | `frontend/src`: 0 Treffer `http(s)://`, `ws(s)://`. `fetch` relativ (`api.ts`, `caller.ts:62`), WS same-origin (`LiveGame.tsx:42`). `public/chessboard.html:17` nur SVG-Namespace. | Keine Fremdziele. Browserstimmen `caller.ts:49-53`: Online-Verhalten `unklar`. |
| Außerhalb der Laufzeit | `tools/caller/generate.py:73` (ElevenLabs-API), `packaging/install.sh:105, 114` (GitHub, `curl | sh`), `training/train.py:26` (Ultralytics, AGPL) | Nicht in Fork-Build übernehmen. |
| Telemetrie | 0 Treffer für `telemetry`, `analytics`, `sentry`, `posthog`, `gtag`, `sendBeacon` in `backend/src` und `frontend/src`; kein Update-Check | Keine Fundstelle. Abhängigkeiten nicht geprüft. |
| eval/exec/pickle/shell | 0 Treffer `eval(`, `exec(`, `pickle`, `shell=True`, `os.system`, `yaml.load` in `backend/src` | Keine Fundstelle. |
| subprocess | `vision/sources.py:76`, `vision/devices.py:72`: Argumentliste, nur `v4l2-ctl` unter Linux | Unter Windows nicht erreicht. |
| ONNX-Modell | `services/detection.py:62` lädt Datei aus Datenordner | Herkunfts-/Hashprüfung: `model.py` nicht gelesen, `unklar`. |
| Rohbild-Speicherung | `config.py:88` `record=True`; `_record` schreibt je Dart Bilder (`services/detection.py:261-290`); keine Bereinigung (`rmtree`/`unlink` nur in Backup, Avatar, Kalibrierung, Datensatzexport) | Widerspricht N3 §5 und CLAUDE.md. |

## 5. Assets ohne eindeutige Lizenz

Einzige Lizenzdatei ist `LICENSE` (MIT) im Wurzelverzeichnis; kein NOTICE, keine Asset-Lizenz, keine Herkunftsnachweise je Datei.

| Asset | Herkunftsangabe im Repo | Code-Kopplung | Ohne das Asset |
|---|---|---|---|
| `frontend/public/caller/en/` (222 MP3 + `manifest.json`) | `manifest.json`: „George (ElevenLabs)“, `eleven_v3`; `tools/caller/generate.py:1, 19`. Nutzungsrechte: `unklar` | `frontend/src/caller.ts:57-92` (`CLIP_DIR`, Default `voice:'stadium'` Zeile 12), `target.ts`, `pages/Settings.tsx:7`, Texte in `i18n/locales/{de,en}.ts` | Fallback vorhanden: leeres `clips` → `speak()` (`caller.ts:68-70, 97`). |
| `frontend/public/avatars/` + `avatars/bots/` (je 16 WebP) | `tools/avatars/README.md:3, 51`: ChatGPT/Codex. Rechte: `unklar` | `services/avatars.py:14-17, 27, 30`, `services/games.py:227-234`, `api/players.py:161-172, 196`, `AvatarEditor.tsx:85, 131` | Bots erhalten weiter URLs, `Avatar.tsx` zeigt defektes Bild (kein Fehler-Fallback). `GALLERY=()` allein reicht nicht: `random.choice` wirft bei Leerliste (`games.py:227`). Kleiner Umbau, 10–20 Zeilen. |
| `frontend/public/arcade/` (15 Dateien) | `tools/arcade/README.md:3`: ChatGPT. `docs/PRD.md:683` Autorenaussage zu OpenAI-Bedingungen, nicht geprüft. `PRD.md:675` nennt `tools/arcade/generate.py`, das nicht existiert. | `ArcadeStage.tsx:235, 390`, `FruitStage.tsx:228, 276, 343, 525`, `MonsterPuppets.tsx:294, 460`, `VoltageStage.tsx:110`, CSS `ArcadeStage/FruitStage/VoltageStage.module.css:27/27/29` | Nur Monster Hunt, Fruit Samurai und X01-Theme `voltage` betroffen. Für P1: Theme aus `X01Settings` entfernen, Arcade-Modi nicht übernehmen. |
| Icons `favicon.png`, `icon-*.png`, `apple-touch-icon.png`, `packaging/icons/*` | Keine Herkunftsangabe gefunden | `manifest.webmanifest`, `packaging/windows/dartscore.iss:28-29` | Ersetzen. Herkunft `unklar`. |

**Backend ohne Assets baubar: ja (Codeinspektion).** `backend/src` liest keine dieser Dateien; es baut nur URL-Strings. Frontend wird optional eingehängt (`api/app.py:243-245`). `backend/tests/test_api_games.py:471-473` und `test_bot.py:169` prüfen nur URL-Strings.

**Frontend-Quellen ohne Assets baubar: voraussichtlich ja, nicht ausgeführt.** Keine `import`-Bindung an Bild-/Audiodateien in `frontend/src` (0 Treffer), Zugriffe laufen über Laufzeit-URLs, `tsc -b` ist daher nicht betroffen. Die absoluten `url('/arcade/…')` in CSS-Modulen behandelt Vite nach allgemeinem Verhalten als Laufzeitpfade; für diese Version `unklar`, bis ein Build in freigegebener Umgebung läuft. Ein Fork muss `public/caller`, `public/avatars`, `public/arcade` und die Icons vor jedem Release entfernen oder Rechte klären; `dist` übernimmt sonst alles aus `public/`.

## 6. Korrekturen an der vorhandenen Einordnung (Abschnitte 2.6–2.15)

**Bestätigt:** 118 Commits (117/1), 109 Claude-Trailer, Branch `claude/closed-source-online-license-3e5c5d` vorhanden, 173 Testfunktionen, Testzahlen je Datei, `0.0.0.0`, `record=True`, 14 Backups, WAL, Rollback bei fehlgeschlagener Korrektur, keine `eval`/`pickle`/`shell=True`-Treffer, Kopplungsstellen 2.11.

**Zu korrigieren:**
- 2.6/2.14 „Änderungsaufwand gering“, „≈ 90 %“ für Engine und `services/games.py`: gegen v0.2 nicht haltbar. Die Bewertung stammt aus der Zeit vor diesem Vertrag.
- 2.6 „kleiner Mangel“ Position: Die Position bleibt in der DB; der größere Mangel ist der überschriebene Rohvorschlag (F8).
- 2.6 „Event Sourcing“: Eventliste ist veränderlich (Überschreiben, Löschen).
- 2.6 „Korrektur … Leitplanke erfüllt“: nur teilweise (F9, F10).
- 2.6 „Regelprüfungen ergänzen“: einzige gefundene Regelabweichung ist F11; das Hauptproblem ist Final-Semantik.
- 2.9 „ohne Größengrenze“: Grenze existiert, greift aber zu spät.
- 2.9 „Für einen Heimaufbau akzeptabel“: widerspricht N3 §6 (Heimrouter ist keine Zugriffskontrolle).
- 2.9 fehlte: CSRF über bodylose POST und WebSocket ohne Origin-Prüfung.
- 2.11 „lose“: Die Vision-Engine-Kopplung ist schmal, aber fachlich unsicher (F3, F13).
- 2.14 `vision/detection.py` Automat „≈ 70 %, mittel“: zu optimistisch (F5, F6, F14).
- 2.15 Quote „7 500–8 500 von 10 700 Zeilen“ und „35–45 %“: für den Vertragskern nicht haltbar; neu berechnen, nachdem die Modulentscheidung gefallen ist.

## 7. Offen / `unklar`

- Tatsächliches `synchronous`-Verhalten der gebündelten SQLite-Bibliothek in WAL.
- Rechte an ElevenLabs-, ChatGPT- und Icon-Assets; Upstream-Vertragsstatus.
- Reale Erkennungswerte zu Hand, Freeze, Teilentnahme: nur HIL am Dell.
- Browserverhalten bei Fremdursprung-Zugriffen auf lokale Adressen.
- Nicht geprüfte Module (siehe Kopfteil), inkl. `bot.py` außerhalb Zeilen 150–239 und `model.py`.
