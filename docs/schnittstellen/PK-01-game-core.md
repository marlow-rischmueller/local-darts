# PK-01 Schnittstelle Spielkern (Version 1)

Paket `localdarts.game`, reines Python 3.13 ohne Abhängigkeiten, keine Uhr, kein I/O, kein Zufall. Fachliche Quelle: Vertrag 03. Alle Typen unveränderlich (frozen dataclasses), Enums tragen die deutschen Vertragsnamen.

```python
# dart.py
parse_segment("S20"|"D20"|"T20"|"S25"|"D25"|"MISS") -> Segment   # ValueError bei T25, S21, D0 ...
Segment.points: int; Segment.multiplier: int   # MISS: 0/0

# config.py
class InRule(Enum): STRAIGHT, DOUBLE, MASTER
class OutRule(Enum): STRAIGHT, DOUBLE, MASTER
@dataclass MatchConfig(match_id: str, players: tuple[str, ...], start_score: int = 501,
                       in_rule=STRAIGHT, out_rule=DOUBLE, legs_to_win_set: int = 1,
                       sets_to_win_match: int = 1, rules_version: str = "x01-v1")
# 1–4 Spieler, start_score in {301, 501, 701}; sonst ValueError

# state.py
class VisitPhase(Enum): OFFEN, VORLAEUFIG_GESPERRT, FINAL, HISTORISCH_KONFLIKT
class OperatingMode(Enum): AUTOMATIK_FREI, AUTOMATIK_GESPERRT, MANUELL, PAUSE, RECOVERY_PRUEFUNG
class BoardState(Enum): LEER_VERIFIZIERT, BELEGT_VERIFIZIERT, TEILENTNAHME, UNBEKANNT
class MatchStatus(Enum): LAEUFT, BEENDET, ABGEBROCHEN, HISTORISCH_KONFLIKT

# commands.py: jedes Kommando trägt command_id: str und at: float (vom Aufrufer gelieferte Zeit)
RecordDart(command_id, at, visit_id, segment, source: Source, base_revision=None,
           position=None, uncertain=False, detector=None)   # Source: AUTOMATISCH, MANUELL, BOT
CorrectDart(command_id, at, dart_id, segment, base_revision, position=None)
ObserveBoard(command_id, at, board: BoardState, visit_id=None, evidence="")
ManualNext(command_id, at, visit_id)
SetMode(command_id, at, mode: OperatingMode)
AbortMatch(command_id, at)
# ResolveConflict wird in PK-01 nicht gebaut; Konflikt bleibt bestehen (Nutzer-Gate P1g).

# match.py
Match.start(config, at) -> Match
Match.replay(events) -> Match            # deterministisch, gleicher Zustand wie live
match.handle(command) -> Outcome
Outcome.status: "ACCEPTED" | "DUPLICATE" | "REJECTED" | "CONFLICT"
Outcome.reason: str; Outcome.events: tuple[Event, ...]    # neue Events, in dieser Reihenfolge anhängen
match.events -> tuple[Event, ...]        # vollständiges Append-only-Log inkl. Audit
match.state() -> MatchView
```

`MatchView`: `match_id, status, revision, rules_version, mode, board, armed` (Automatik darf werten), `current_player, current_visit_id, phase, visit_start_score, in_open, darts` (Liste `DartView`: `dart_id, slot, visit_id, player, raw_segment, segment, source, position, uncertain, corrected, score_after, bust, checkout`), `scores` (Spieler → Rest), `legs`, `sets` (Spieler → gewonnen), `leg_number, set_number, winner, provisional_checkout, provisional_bust, warnings`, `out_rule` (konfigurierte Out-Regel), `checkout_hint` (PK-18c: Tupel von Segmentcodes oder `null`).

## Regeln, die der Test festnageln muss
- `Event` ist ein unveränderlicher Datensatz mit `seq`, `type`, `at`, `command_id`, `data` (JSON-fähig).
- `handle` ergänzt bei `REJECTED`, `DUPLICATE` und `CONFLICT` höchstens ein Audit-Event `COMMAND_REJECTED` und ändert `revision` nicht. Gleiche `command_id` erneut: `DUPLICATE`, keine Wirkung.
- `revision` steigt je fachlich wirksamem Kommando um genau 1. `base_revision` gesetzt und veraltet: `CONFLICT` (EVT-04).
- `visit_id` veraltet: `REJECTED`; nie dem Folgespieler zurechnen (EVT-03).
- Automatische `RecordDart` nur bei `armed=True`, sonst `REJECTED`. Manuelle `RecordDart` sind in jedem Betriebsmodus außer `PAUSE` erlaubt.
- `armed` wird nach einem Visitwechsel erst durch `ObserveBoard(LEER_VERIFIZIERT)` wahr (EVT-09). Beim Matchstart ebenso.
- `ObserveBoard(LEER_VERIFIZIERT)` finalisiert nur, wenn für diesen Visit zuvor `BELEGT_VERIFIZIERT` belegt war und mindestens ein Dart existiert (EVT-07, EVT-08, DEF-V02-01). `TEILENTNAHME` und `UNBEKANNT` finalisieren nie.
- Ein automatisch gebuchter Dart setzt `board=BELEGT_VERIFIZIERT`.
- `ManualNext` finalisiert genau einmal, ohne `LEER_VERIFIZIERT` zu setzen, und warnt bei belegtem Board.
- Korrektur bewahrt `raw_segment` und `position`; Replay der Darts des Visits in Reihenfolge. Hebt sie Checkout/Bust auf, wird der Visit wieder `OFFEN`, falls Plätze frei sind.
- Korrektur eines finalen Visits ohne Folgewiderspruch rechnet neu; ändert sie einen Leg-Sieg, dem bereits Spiel folgte: `HISTORISCH_KONFLIKT`, keine Events werden entfernt (EVT-13).
- Nach `BEENDET` wird jedes Kommando außer Korrektur abgewiesen (EVT-12).
- Legstarter rotieren nach fester Startfolge (DEF-V02-05).
- `SetMode(PAUSE)`: automatische und manuelle Darts abgewiesen. Rückkehr: `armed` erst nach neuem `ObserveBoard(LEER_VERIFIZIERT)` oder passendem `BELEGT_VERIFIZIERT` je Vertrag EVT-10.

## Nachtrag Version 2: Festlegungen des Managers (05.11.2026)
Reversible Auslegungen des Vertrags, jeweils bis zur Nutzerkorrektur gültig.

| Nr. | Punkt | Festlegung |
|---|---|---|
| F-1 | `scores` im offenen Visit | Vorläufiger Rest nach dem letzten Dart; nach Bust wieder Visit-Anfang |
| F-2 | `MatchView.darts` | Alle Darts des Matches in Wurfreihenfolge, damit Korrekturen auswählbar sind |
| F-3 | `Segment` | `points` = Gesamtwert (T20 = 60), `base` = 20, `multiplier` = 3 |
| F-4 | `armed` nach Finalisierung | Finalisiert `LEER_VERIFIZIERT` den Visit, ist der Folgevisit sofort `armed`. Nach `ManualNext` braucht es eine neue Leer-Beobachtung (EVT-09) |
| F-5 | Anfangszustand | `mode=AUTOMATIK_FREI`, `board=UNBEKANNT`, `armed=False`. `SetMode` auf den gleichen Modus: `REJECTED`, Grund `mode_unchanged` |
| F-6 | EVT-13 | Status `ACCEPTED`, `revision` + 1, `MatchStatus` und betroffene Visit-`phase` = `HISTORISCH_KONFLIKT`, `legs` bleiben der letzte Stand, Warnung `historischer_konflikt`, `winner=None`. `CONFLICT` bleibt veralteter `base_revision` vorbehalten |
| F-7a | Korrektur des entscheidenden Checkouts ohne Folgespiel (Match beendet oder Folgeleg ohne Darts) | Regulär neu berechnen: Leg-/Match-Gewinn entfällt, `status=LAEUFT`, Visit wieder `OFFEN` bzw. `VORLAEUFIG_GESPERRT`; keine Events entfernen |
| F-7b | Korrektur erzeugt Checkout/Bust auf früherem Dart desselben Visits | Spätere Darts bleiben erhalten mit `DartView.voided=True`, zählen nicht, Warnung `darts_entwertet` |
| F-8 | `CorrectDart.position` | Rohposition bleibt in `position`; neue Angabe landet in `DartView.corrected_position` |
| F-9 | `Source.BOT` | Nicht an `armed` gebunden, in `PAUSE` abgewiesen |
| F-10 | Sperren | Nach `ABGEBROCHEN` wird alles abgewiesen. In `PAUSE` werden `ManualNext` und `CorrectDart` abgewiesen. Veraltete `ObserveBoard`: `REJECTED` |
| F-11 | Sets | `leg_number` zählt je Set. Die Startfolge rotiert über die Gesamtzahl der Legs im Match |
| F-12 | Treffer auf 0 | Nur `MISS`, kein `S0`. Doppelte Spielernamen: `ValueError` |

**Bestätigt** (vom Testagenten ausgelegt): `legs_to_win_set`/`sets_to_win_match` ≤ 0 ergeben `ValueError`; `slot` beginnt bei 1; `score_after` eines Bust-Darts ist der Visit-Anfang; Belegung aus dem Vorvisit zählt nicht; Leer-Beobachtung in `PAUSE` finalisiert nicht; `BELEGT_VERIFIZIERT` ohne Dart schaltet nicht scharf; `armed=False` in `MANUELL`, `AUTOMATIK_GESPERRT`, `RECOVERY_PRUEFUNG`; `Source` liegt in `commands.py`; `visit_id=None` bei `ObserveBoard` meint den aktuellen Visit.

## Nachtrag Version 3: Nachbesserung 1 (05.11.2026)
Manager-Entscheidungen zu den Review-Befunden; sie gelten bis zur Nutzerkorrektur.
1. **Eventdaten unveränderlich:** `Event.data` wird rekursiv eingefroren (Mappings schreibgeschützt, Listen als Tupel) und beim Anlegen kopiert. `Event.to_dict()` und `Event.from_dict()` liefern/lesen die JSON-Form; Replay nach JSON-Roundtrip bleibt gleich.
2. **Historischer Konflikt sperrt:** Solange `MatchStatus.HISTORISCH_KONFLIKT` gilt, werden `RecordDart`, `ManualNext` und finalisierende `ObserveBoard` mit `REJECTED`, Grund `historischer_konflikt`, abgewiesen. Erlaubt bleiben `CorrectDart`, `AbortMatch` (und nicht finalisierende Beobachtungen, `SetMode`). Hebt eine Korrektur den Widerspruch auf, entfällt der Konflikt und das Spiel läuft weiter; alle Events bleiben.
3. **Revision bei Beobachtung:** Eine angenommene `ObserveBoard`, die `board` oder `armed` ändert, erhöht `revision` um genau 1; mit Finalisierung zusammen ebenfalls nur um 1. Wirkungslose Wiederholung: keine Erhöhung.
4. **Belegungsnachweis je Visit:** Wird je Visit gespeichert, unabhängig davon, ob schon ein Dart gebucht ist. Belegung aus einem Vorvisit zählt nicht; Belegung ohne Dart schaltet nicht scharf.
5. **`MatchView.visit_phases`:** Mapping `visit_id -> VisitPhase` für alle Visits; betroffene Visits zeigen `HISTORISCH_KONFLIKT`. `conflict_visit_ids` bleibt, `phase` meint weiter den aktuellen Visit.
6. **`ManualNext`-Warnung:** `next_bei_belegtem_board` auch bei `TEILENTNAHME`.
7. **Eventdaten ohne `dict`-Vererbung (Nachbesserung 2):** `Event.data` ist ein `FrozenMapping` (`collections.abc.Mapping`, kein `dict`, rekursiv, picklebar, gleich zu normalen Mappings). JSON ausschließlich über `Event.to_dict()`; `json.dumps(event.data)` ist nicht vorgesehen.
8. **Matchende-Sperre nur ohne Konflikt:** Im `HISTORISCH_KONFLIKT` nach beendetem Match bleiben `CorrectDart`, `AbortMatch` und `SetMode` möglich; ein Abbruch dort ergibt `ABGEBROCHEN`.
9. **Belegungsnachweis wird verbraucht:** Jede vollständige `LEER_VERIFIZIERT`-Beobachtung verbraucht den Nachweis des Visits, auch ohne Finalisierung mangels Darts. Belegung vor manueller Buchung gilt bis zur zugehörigen Entnahme.
10. **Eventdaten als JSON-Text (Nachbesserung 3):** `Event` speichert `data` intern als kanonischen JSON-Text (`sort_keys=True`, `ensure_ascii=False`); `Event.data` liefert bei jedem Zugriff eine neue `FrozenMapping`-Ansicht. Mutation herausgegebener Strukturen (auch via `__reduce__`, `__getstate__`, `_store`) wirkt nie auf das Event. Bedrohungsmodell: versehentliche Mutation im Prozess, nicht absichtliche Manipulation privater Attribute.
11. **Konflikt nach Matchende:** Die Sperre `match_finished` gilt nur bei konfliktfreiem Match. Im Konflikt werden `RecordDart`, `ManualNext` und finalisierende `ObserveBoard` mit `historischer_konflikt` abgewiesen; nicht finalisierende Beobachtungen bleiben erlaubt.

## Nachtrag PK-19a: Bestätigungsmodus (20.11.2026, rein additiv)
Spielkern, Events, Kommandos, `MatchView` und Spielbericht bleiben unverändert. Beschreibung der Bedienung und des Exportformats:
`docs/m3/PK-19a-bestaetigungsmodus.md`.
1. **Speicher:** `SCHEMA_VERSION = 2`. Neue Tabelle `annotations(match_id, seq, annotation_id, kind, key, at, event_seq, data_json)`,
   append-only (Trigger gegen Ändern und Löschen; der Einfüge-Trigger lehnt jede vorhandene `seq` **und** jede vorhandene
   `annotation_id` ab, damit auch `INSERT OR REPLACE`/`REPLACE`/UPSERT über die UNIQUE-Kollision nichts ersetzt), eindeutig je `(match_id, annotation_id)`. `EventStore.add_annotation`
   (idempotent über `annotation_id`, liest `event_seq` in derselben Transaktion), `load_annotations`, `annotated_matches`; Datentyp `storage.Annotation`.
2. **Migration:** Vor jeder Änderung wird der gesamte Schemakatalog (`sqlite_master`: Tabellen, Trigger, Indizes, Sichten, jeweils
   mit normalisiertem SQL-Text) gegen die Sollstruktur geprüft; fremde Objekte, eine fremde `annotations`-Tabelle oder wirkungslose
   gleichnamige Trigger führen zu `CorruptDatabaseError`, die Datei bleibt dabei byte-identisch (auch ohne Wechsel in den WAL-Modus).
   Nur eine exakt bestätigte v1-Datei wird in einer Transaktion auf v2 gehoben; das Ergebnis wird **vor dem COMMIT** gegen die
   Sollstruktur v2 geprüft (sonst ROLLBACK). Bei Fehler oder Absturz bleibt sie v1. `EventStore._verify_schema` (auch von
   `backup.py` genutzt) prüft v1 wie v2 über dieselben Definitionen. Hinweis: Das Format bleibt Version 2; eine mit dem
   ungeprüften Stand `9772770` erzeugte v2-Datei (alter Einfüge-Trigger) wird als abweichend abgelehnt.
3. **API:** `GET /api/matches/{id}/confirmation` liefert das abgeleitete Dokument (aktuell Schema `localdarts.pk19a-confirmation/4`, siehe Punkte 5, 9 und 10;
   `Content-Disposition: attachment`; 404 unbekanntes Spiel). `POST /api/matches/{id}/confirmation` nimmt genau einen strikten
   JSON-Körper mit `annotation_id` (1 bis 128 Zeichen, Idempotenz) und `type`:
   `meta` (`confirmation_mode`, `throw_mode` wurf|handplatziert|null, `dart_model` max. 64 Zeichen; nur gesetzte Felder ändern sich),
   `dart_verdict` (`dart_id`, `verdict` richtig|unklar|offen, **Pflicht** `shown_field` = angezeigtes Feld und `dart_rev` = Revision
   des Darts aus der Dokumentzeile; weicht eines vom Serverstand ab, 409 `anzeige_veraltet`, nichts wird gespeichert), `tip_position` (`dart_id`, `position` [x, y] mm bis 250 mm oder null),
   `ambiguity_answer` (`key`, `further_dart` ja|nein|unklar, `note`), `ambiguity_report` (`visit_id` optional, `note`).
   Antwort 200 `{status: ACCEPTED|DUPLICATE, confirmation, export_saved, export_status}`; Ablehnung 409 `{status: REJECTED, reason}` mit
   `bestaetigung_aus`, `dart_unbekannt`, `dart_entfernt`, `anzeige_veraltet`, `position_ausserhalb`, `durchgang_unbekannt`, `mehrdeutigkeit_unbekannt`;
   422 bei ungültigem Körper. Dieselben Sicherheitsregeln wie die übrigen POST-Endpunkte (Header, Content-Type, Größenlimit).
4. **Live-Bridge:** optionaler Rückruf `LiveBridge(..., on_capture=fn(match_id, command_id, capture_ref))` nach angenommenem
   Dart- oder Boardkommando, wenn die Workermeldung `capture_ref` enthält. **Seit PK-19c (E-51)** zusätzlich nach angenommenem
   Boardkommando mit genau `{"capture_skipped": "ambiguity_capture_limit"}` als drittem Argument, wenn die Board-Zeile keine
   `capture_ref`, aber `capture_skipped: "ambiguity_capture_limit"` trägt (Worker-Grenze `--max-ambiguity-captures` erreicht);
   eine vorhandene `capture_ref` hat Vorrang, andere `capture_skipped`-Werte werden ignoriert. Empfänger müssen beide Formen
   unterscheiden (`Confirmations.link_capture` speichert die Markierung als `capture_link` ohne Referenz).
   Fehler im Rückruf stören das Spiel nie. Ohne Rückruf ändert sich nichts.
5. **Formatversion `localdarts.pk19a-confirmation/2`** (historisch, aktuell `/4`, Punkte 9 und 10; gegenüber /1: Zusätze und die Pflichtfelder von `dart_verdict`):
   Zeile je Dart zusätzlich `dart_rev` (Event-Seq der letzten Buchung/Bearbeitung des Darts), `current_field`, `verdict_field`.
   „unklar“ bleibt nach einer späteren Korrektur `unklar` (E-50), `current_field` zeigt das korrigierte Feld, es entsteht keine
   Klasse `bestaetigt…`; nur „richtig“ wird durch spätere Bearbeitung ungültig. Mehrdeutigkeit zusätzlich `capture_reason`
   (`worker_ohne_capture_referenz` | `worker_capture_limit` | `manuell_ohne_aufnahme`, sonst null; **Werteliste seit PK-19c
   erweitert um `worker_capture_limit`, Formatversion bleibt `/4`**, da kein Feld hinzukommt und der Grund nur bei
   `capture: null` gesetzt ist. Bedeutung: `worker_capture_limit` = Workermeldung ohne Aufnahme, weil die Worker-Grenze je Lauf
   erreicht war; `worker_ohne_capture_referenz` = Workermeldung ohne Referenz und ohne Grenzmarkierung, d. h. Altdaten vor PK-19c,
   Worker ohne `--test-data-dir` oder Bestätigungsmodus beim Eintreffen aus; `manuell_ohne_aufnahme` = manuelle Meldung), `stuck_darts` (`dart_id`, `position_mm`,
   `position_source` korrigiert|erkannt|null), `dense_group` (true | false | `"unbekannt"`) und `dense_group_darts`.
   `counts.dense_group` ({ja, nein, unbekannt}) und `counts.per_dense_group` (je dichter Gruppe: `group_id`, `visit_id`, `darts`,
   `ambiguities`, `further_dart`). Dichte Gruppe = Spitzenabstand < 15 mm (Einfachverkettung) unter den zum Zeitpunkt der
   Mehrdeutigkeit steckenden Darts des Besuchs; Lage = korrigierte Lage, sonst erkannte; fehlt eine Lage und gibt es kein bekanntes
   dichtes Paar, lautet die Angabe `"unbekannt"` (nie geraten).
6. **Exportdateien (E-86)**. Nach dem SQLite-Commit melden Spielkommandos, Angaben und `link_capture` den Export an.
   Ein gemeinsamer Thread für Bericht und Bestätigung fasst wartende Aufträge je Spiel zusammen und schreibt den
   aus SQLite gelesenen Stand atomar. Der Modus-Cache wird nach jeder Angabe (auch `DUPLICATE`) und bei `link_capture`
   aus dem persistierten Zustand abgeleitet. `GET /api/matches/{id}/export-status` liefert für `report` und
   `confirmation` jeweils `pending`, `saved`, `not_saved` oder `null` (kein Export vorhanden oder erforderlich).
   Das Feld `export_status` im Bestätigungs-POST bezieht sich auf die Bestätigungsdatei. `export_saved` ist bei
   `saved` wahr. Der Header `X-LocalDarts-Report` im Kommando-POST meldet den Berichtsstatus. Beide JSON-Downloads
   verwenden SQLite als Quelle. Der Server gibt dem Export beim Stopp bis zu zwei Sekunden und meldet beim nächsten
   Start die Dateien aus SQLite erneut zum Export an. Bei unvollständigem Leeren meldet der Exportstatus
   `stop_timed_out: true`. Die OS-Sperre auf `server.lock` erlaubt eine Serverinstanz je Datenstamm. Sie bleibt
   bei hängendem Exportthread bis zu dessen Ende oder bis zum Prozessende belegt. Beim Anlegen beantwortet die API
   eine Match-ID, die sich nur in der Schreibweise von einer vorhandenen unterscheidet, mit `409 match_id_case_conflict`.
   Für Berichte und Bestätigungen ist der Dateistamm die Match-ID, wenn sie `[a-z0-9_-]{1,64}` erfüllt. Für andere
   IDs besteht er aus `h.` und dem SHA-256-Hexwert der UTF-8-ID. Bei dauerhaftem `not_saved` endet die UI-Abfrage
   nach zehn Minuten. Der Fehlerhinweis mit Verweis auf den JSON-Download bleibt sichtbar.
7. **Bekannte Lücke (E-48):** Der Vision-Worker liefert derzeit keine Aufnahme zu Mehrdeutigkeiten (`kamera_zuordnung_unklar`);
   Capture-Referenzen gibt es nur für gebuchte Darts. Der Bridge-Test mit eingespeister Boardreferenz ist ein Vertragstest.
   Nachfolge: PK-19c (Worker-Erweiterung nach dem PK-16k-Merge, E-51, Pflicht vor dem nächsten Spieltest; Export: `limitations`).
8. **Wirkung auf das Spiel:** keine. Annotationen sind Meta-Information; Fehler beim Schreiben der Annotation oder der Exportdatei
   (`<data-dir>/confirmations/<Dateistamm>.json`) verändern weder Spielstand noch Spielbericht. Standard ist ausgeschaltet.
9. **Runde 3 (Formatversion `localdarts.pk19a-confirmation/3`, additiv gegenüber /2):** `counts.darts_actual`
   ({value, min, max, booked, unbooked_confirmed, unbooked_possible}), `counts.ambiguities_per_100_darts` bezogen auf
   tatsächliche Darts (Zahl oder `"unbekannt"`) mit `ambiguities_per_100_darts_range`, `ambiguities_per_100_booked_darts`,
   `counts.dense_groups` ({value, min, max, visits_unknown}), `ambiguities_in_dense_groups` ({min, max}),
   `ambiguities_per_dense_group(_range)`; je Mehrdeutigkeit `further_dart_booked` und `dense_group_reason`; je Dart
   `meta_source`; oben `definitions` und `limitations`. Geänderte Bedeutung: `dense_group` ist ohne Antwort „nein“ oder bei
   fehlender Lage `"unbekannt"` statt false; bei unbekanntem Besuch sind `visit_id`, `darts_booked_before`, `dart_no` null.
   Speicher: nur Schemaversion `"1"`/`"2"` (kanonisch), geprüft über eine nur lesende Verbindung vor jeder Änderung; gilt
   auch für `create_backup`, `verify` und `restore`. Die API-Endpunkte bleiben unverändert. Einzelheiten:
   `docs/m3/PK-19a-bestaetigungsmodus.md` §5.
10. **Runde 4 (Formatversion `localdarts.pk19a-confirmation/4`):** Eine Basis für Zähler und Nenner „je dichter Gruppe“
   (`counts.definitions.dense_basis`: gebuchte, im Endstand nicht entfernte Darts, Endlage). Geänderte Bedeutung:
   `per_dense_group` listet alle bekannten Gruppen des Endstands (auch ohne Fall), `ambiguities_in_dense_groups` zählt
   Fälle in Gruppen des Endstands, `dense_group` je Fall ohne entfernte Darts. Neu: `stuck_darts[].removed`,
   `darts_actual.limit_conflicts` (Obergrenze 3 Darts je Durchgang gilt auch für `min`). API additiv: Antwortkopf
   `X-LocalDarts-Confirmation-Version` (GET und POST `/confirmation`) und `GET /api/matches/{id}/confirmation/version` →
   `{"version": "<schema>:<event_seq>.<annotation_seq>"}` (404 unbekanntes Spiel, `Cache-Control: no-store`). Speicher:
   `EventStore.match_versions(match_id)`, nur lesend. Spielkern, `MatchView` und `app.js` unverändert.
