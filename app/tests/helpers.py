"""Gemeinsame Testhilfen für PK-01 (X01-Spielkern).

Sollwerte stammen ausschließlich aus Vertrag 03 und Akzeptanzfällen 06 und sind
unabhängig nachgerechnet. Die Hilfen verlassen sich nur auf die Schnittstelle
`docs/schnittstellen/PK-01-game-core.md`.

Bewusst offen gelassene Stellen der Schnittstelle (siehe Bericht an den Manager):
- `MatchView.darts` kann nur den laufenden Visit oder die ganze Historie enthalten.
  Deshalb filtert `visit_darts()` nach `current_visit_id`, und Tests merken sich
  `dart_id` im Moment des Wurfs.
- Der Anfangsmodus ist nicht festgelegt. `arm()` setzt ihn nur, wenn nötig.
- Ob `armed` schon durch die finalisierende Leer-Beobachtung wahr wird, ist nicht
  festgelegt. `rearm()` beobachtet nur dann erneut, wenn `armed` noch falsch ist.
"""

from __future__ import annotations

import dataclasses

from localdarts.game.commands import (
    AbortMatch,
    CorrectDart,
    ManualNext,
    ObserveBoard,
    RecordDart,
    SetMode,
    Source,
)
from localdarts.game.config import InRule, MatchConfig, OutRule
from localdarts.game.dart import parse_segment
from localdarts.game.match import Match
from localdarts.game.state import BoardState, OperatingMode

# Markiert "aktuellen Visit einsetzen"; None bleibt als echter Parameterwert möglich.
CURRENT = object()

ACCEPTED = "ACCEPTED"
DUPLICATE = "DUPLICATE"
REJECTED = "REJECTED"
CONFLICT = "CONFLICT"

MISS_VISIT = ("MISS", "MISS", "MISS")

# Neun-Dart-Leg bei Straight In / Double Out, unabhängig nachgerechnet:
# 501 -180 = 321, -180 = 141, -51 (T17) = 90, -50 (D25) = 40, -40 (D20) = 0.
LEG_PATH = {
    501: ("T20", "T20", "T20"),
    321: ("T20", "T20", "T20"),
    141: ("T17", "D25", "D20"),
}

# Wie LEG_PATH, endet aber bei Rest 40 (141 -51 -50 = 40), damit der Checkout frei wählbar ist.
PATH_TO_40 = {
    501: ("T20", "T20", "T20"),
    321: ("T20", "T20", "T20"),
    141: ("T17", "D25", "MISS"),
}

MAX_VISITS_PER_LEG = 60


def plan_darts(delta: int) -> list[str]:
    """Dartfolge, die genau `delta` Punkte abwirft, ohne Double/Triple als Finish zu brauchen."""
    darts: list[str] = []
    while delta > 0:
        if delta >= 60:
            darts.append("T20")
            delta -= 60
        elif delta >= 20:
            darts.append("S20")
            delta -= 20
        else:
            darts.append(f"S{delta}")
            delta = 0
    return darts


def business_fields(view) -> dict:
    """Alle Felder der MatchView außer `warnings`."""
    return {
        field.name: getattr(view, field.name)
        for field in dataclasses.fields(view)
        if field.name != "warnings"
    }


def event_type(event) -> str:
    """Eventtyp als Text, egal ob Implementierung `str` oder Enum wählt."""
    return getattr(event.type, "name", event.type)


def assert_audit_only(outcome) -> None:
    """Schnittstelle: höchstens ein Audit-Event `COMMAND_REJECTED`."""
    assert len(outcome.events) <= 1
    for event in outcome.events:
        assert event_type(event) == "COMMAND_REJECTED"


def assert_no_effect(before, driver: "GameDriver", outcome, status: str) -> None:
    """Abgewiesenes Kommando: Status stimmt, keine fachliche Änderung, nur Audit."""
    assert outcome.status == status
    assert business_fields(driver.view) == business_fields(before)
    assert_audit_only(outcome)
    if status in (REJECTED, CONFLICT):
        assert outcome.reason, "Ablehnung muss nachvollziehbar begründet sein"


class GameDriver:
    """Dünner Testtreiber: erzeugt Kommando-IDs und Zeiten, enthält keine Spielregeln."""

    def __init__(self, config: MatchConfig):
        self._clock = 0.0
        self._serial = 0
        self.after_send = None
        self.match = Match.start(config, self._tick())

    def _tick(self) -> float:
        self._clock += 1.0
        return self._clock

    def new_id(self, prefix: str = "cmd") -> str:
        self._serial += 1
        return f"{prefix}-{self._serial:04d}"

    def _visit(self, visit_id):
        return self.view.current_visit_id if visit_id is CURRENT else visit_id

    @property
    def view(self):
        return self.match.state()

    def visit_darts(self) -> list:
        view = self.view
        return [dart for dart in view.darts if dart.visit_id == view.current_visit_id]

    def send(self, command):
        outcome = self.match.handle(command)
        if self.after_send is not None:
            self.after_send(command, outcome)
        return outcome

    # Kommandos, geben das Outcome zurück und prüfen nichts.

    def record_command(
        self, segment, *, source=Source.MANUELL, visit_id=CURRENT, command_id=None, **extra
    ):
        return RecordDart(
            command_id=command_id or self.new_id("rec"),
            at=self._tick(),
            visit_id=self._visit(visit_id),
            segment=parse_segment(segment),
            source=source,
            **extra,
        )

    def record(self, segment, **kwargs):
        return self.send(self.record_command(segment, **kwargs))

    def auto(self, segment, **kwargs):
        return self.record(segment, source=Source.AUTOMATISCH, **kwargs)

    def next_command(self, *, visit_id=CURRENT, command_id=None):
        return ManualNext(
            command_id=command_id or self.new_id("next"),
            at=self._tick(),
            visit_id=self._visit(visit_id),
        )

    def next_player(self, **kwargs):
        return self.send(self.next_command(**kwargs))

    def observe_command(self, board, *, visit_id=CURRENT, command_id=None):
        return ObserveBoard(
            command_id=command_id or self.new_id("obs"),
            at=self._tick(),
            board=board,
            visit_id=self._visit(visit_id),
            evidence="test",
        )

    def observe(self, board, **kwargs):
        return self.send(self.observe_command(board, **kwargs))

    def correct_command(self, dart_id, segment, *, base_revision=None, position=None, command_id=None):
        return CorrectDart(
            command_id=command_id or self.new_id("cor"),
            at=self._tick(),
            dart_id=dart_id,
            segment=parse_segment(segment),
            base_revision=self.view.revision if base_revision is None else base_revision,
            position=position,
        )

    def correct(self, dart_id, segment, **kwargs):
        return self.send(self.correct_command(dart_id, segment, **kwargs))

    def set_mode_command(self, mode, *, command_id=None):
        return SetMode(
            command_id=command_id or self.new_id("mode"), at=self._tick(), mode=mode
        )

    def set_mode(self, mode, **kwargs):
        return self.send(self.set_mode_command(mode, **kwargs))

    def abort(self):
        return self.send(AbortMatch(command_id=self.new_id("abort"), at=self._tick()))

    # Abläufe mit Prüfung der Voraussetzungen.

    def play(self, segment, **kwargs):
        """Bucht einen Dart, verlangt ACCEPTED, gibt dessen DartView zurück."""
        outcome = self.record(segment, **kwargs)
        assert outcome.status == ACCEPTED, outcome.reason
        return self.view.darts[-1]

    def play_auto(self, segment, **kwargs):
        return self.play(segment, source=Source.AUTOMATISCH, **kwargs)

    def throws(self, *segments, **kwargs) -> list:
        return [self.play(segment, **kwargs) for segment in segments]

    def advance(self):
        """`Nächster Spieler` für den aktuellen Visit, muss angenommen werden."""
        outcome = self.next_player()
        assert outcome.status == ACCEPTED, outcome.reason
        return outcome

    def arm(self):
        """Stellt Automatik auf frei und belegt das Board als leer."""
        if self.view.mode is not OperatingMode.AUTOMATIK_FREI:
            assert self.set_mode(OperatingMode.AUTOMATIK_FREI).status == ACCEPTED
        self.observe(BoardState.LEER_VERIFIZIERT)
        assert self.view.armed

    def rearm(self):
        """Nach einem Visitwechsel durch Entnahme scharf schalten, falls noch nicht geschehen."""
        if not self.view.armed:
            self.observe(BoardState.LEER_VERIFIZIERT)
        assert self.view.armed

    def takeout(self):
        """Vollständige Entnahme: erst Belegung nachweisen, dann leer."""
        self.observe(BoardState.BELEGT_VERIFIZIERT)
        return self.observe(BoardState.LEER_VERIFIZIERT)

    def close_visit(self, closer: str):
        """Schließt den Visit per `next` oder `takeout` und prüft die Annahme."""
        outcome = self.next_player() if closer == "next" else self.takeout()
        assert outcome.status == ACCEPTED, outcome.reason
        return outcome

    def reach_rest(self, target: int) -> None:
        """Nur Solo: spielt bis zum Rest `target` und lässt einen frischen Visit offen."""
        player = self.view.current_player
        darts = plan_darts(self.view.scores[player] - target)
        for start in range(0, len(darts), 3):
            self.throws(*darts[start : start + 3])
            self.advance()
        assert self.view.scores[player] == target
        assert self.view.current_player == player

    def win_leg(self, winner: str, *, checkout=None) -> list:
        """Lässt `winner` das laufende Leg gewinnen (Straight In, Double Out).

        Gegner werfen drei Miss und bleiben auf dem Startwert. Ohne `checkout` endet
        das Leg auf D20. Mit `checkout` wird über Rest 40 mit dieser Dartfolge beendet.
        Gibt die DartViews des letzten Visits zurück, jeder Visit wird per Next beendet.
        """
        path = LEG_PATH if checkout is None else PATH_TO_40
        for _ in range(MAX_VISITS_PER_LEG):
            view = self.view
            if view.current_player != winner:
                self.throws(*MISS_VISIT)
                self.advance()
                continue
            rest = view.scores[winner]
            final_rest = 141 if checkout is None else 40
            darts = checkout if rest == 40 else path[rest]
            thrown = self.throws(*darts)
            self.advance()
            if rest == final_rest:
                return thrown
        raise AssertionError("Leg endet nicht innerhalb der erwarteten Visits")


def config(
    players=("A",),
    *,
    match_id="m-1",
    start_score=501,
    in_rule=InRule.STRAIGHT,
    out_rule=OutRule.DOUBLE,
    legs_to_win_set=1,
    sets_to_win_match=1,
) -> MatchConfig:
    return MatchConfig(
        match_id=match_id,
        players=tuple(players),
        start_score=start_score,
        in_rule=in_rule,
        out_rule=out_rule,
        legs_to_win_set=legs_to_win_set,
        sets_to_win_match=sets_to_win_match,
    )


def driver(players=("A",), **kwargs) -> GameDriver:
    return GameDriver(config(players, **kwargs))


def solo_at_rest(rest: int, **kwargs) -> GameDriver:
    """Solo-Match, geöffnet, Rest `rest`, frischer Visit (Vertrag kennt nur X01-Startwerte)."""
    game = driver(("A",), **kwargs)
    game.reach_rest(rest)
    return game


def rich_config() -> MatchConfig:
    return config(("A", "B"), match_id="m-rich", legs_to_win_set=2)


def rich_scenario(game: GameDriver) -> None:
    """Spielt Regel-, Ablehnungs-, Pause- und Konfliktpfade für Replay und Reinheit durch."""
    leg1_finish = game.win_leg("A")

    # Leg 2: Automatik mit Position, Unsicherheit, Korrektur, vierter Dart, Entnahme.
    game.arm()
    game.auto("T20", position=(12.5, -3.25), detector="det-test")
    uncertain = game.auto("S5", position=(1.0, 2.0), uncertain=True)
    assert uncertain.status == ACCEPTED
    game.correct(game.view.darts[-1].dart_id, "S20")
    game.auto("MISS")
    game.auto("S1")
    stale_visit = game.view.current_visit_id
    game.takeout()
    game.rearm()

    # Veraltet, Pause, Doppelzustellung, veraltete Revision.
    game.auto("S20", visit_id=stale_visit)
    duplicate = game.record_command("S20", source=Source.AUTOMATISCH)
    game.send(duplicate)
    game.send(duplicate)
    dart_id = game.view.darts[-1].dart_id
    old_revision = game.view.revision
    game.set_mode(OperatingMode.PAUSE)
    game.record("S20")
    game.set_mode(OperatingMode.AUTOMATIK_FREI)
    game.observe(BoardState.BELEGT_VERIFIZIERT)
    game.auto("D20")
    game.correct(dart_id, "S1", base_revision=old_revision)
    game.correct(dart_id, "S1")
    current_visit = game.view.current_visit_id
    game.next_player()
    game.next_player(visit_id=current_visit)
    game.observe(BoardState.TEILENTNAHME)
    game.observe(BoardState.UNBEKANNT)

    # Korrektur des Leg-1-Finishs erzeugt den historischen Konflikt (EVT-13).
    game.correct(leg1_finish[-1].dart_id, "S20")
    game.record("S1")
