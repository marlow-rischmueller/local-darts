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

`MatchView`: `match_id, status, revision, rules_version, mode, board, armed` (Automatik darf werten), `current_player, current_visit_id, phase, visit_start_score, in_open, darts` (Liste `DartView`: `dart_id, slot, visit_id, player, raw_segment, segment, source, position, uncertain, corrected, score_after, bust, checkout`), `scores` (Spieler → Rest), `legs`, `sets` (Spieler → gewonnen), `leg_number, set_number, winner, provisional_checkout, provisional_bust, warnings`.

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
