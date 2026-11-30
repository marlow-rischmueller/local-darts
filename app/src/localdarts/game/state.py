"""Spielzustand als Faltung über die Events, dazu die unveränderlichen Sichten."""

from dataclasses import dataclass, field, replace
from enum import Enum

from .commands import Source
from .checkout_hint import checkout_hint
from .config import MatchConfig, OutRule
from .dart import Segment, parse_segment
from .events import REVISION_EVENTS, Event, EventType, thaw
from .scoring import SLOTS_PER_VISIT, Scoreboard, Visit

VIA_TAKEOUT = "TAKEOUT"
VIA_MANUAL_NEXT = "MANUAL_NEXT"


class VisitPhase(Enum):
    OFFEN = "OFFEN"
    VORLAEUFIG_GESPERRT = "VORLAEUFIG_GESPERRT"
    FINAL = "FINAL"
    HISTORISCH_KONFLIKT = "HISTORISCH_KONFLIKT"


class OperatingMode(Enum):
    AUTOMATIK_FREI = "AUTOMATIK_FREI"
    AUTOMATIK_GESPERRT = "AUTOMATIK_GESPERRT"
    MANUELL = "MANUELL"
    PAUSE = "PAUSE"
    RECOVERY_PRUEFUNG = "RECOVERY_PRUEFUNG"


class BoardState(Enum):
    LEER_VERIFIZIERT = "LEER_VERIFIZIERT"
    BELEGT_VERIFIZIERT = "BELEGT_VERIFIZIERT"
    TEILENTNAHME = "TEILENTNAHME"
    UNBEKANNT = "UNBEKANNT"


class MatchStatus(Enum):
    LAEUFT = "LAEUFT"
    BEENDET = "BEENDET"
    ABGEBROCHEN = "ABGEBROCHEN"
    HISTORISCH_KONFLIKT = "HISTORISCH_KONFLIKT"


@dataclass(frozen=True)
class DartView:
    dart_id: str
    slot: int
    visit_id: str
    player: str
    raw_segment: Segment
    segment: Segment
    source: Source
    position: tuple[float, ...] | None
    uncertain: bool
    corrected: bool = False
    score_after: int = 0
    bust: bool = False
    checkout: bool = False
    voided: bool = False
    corrected_position: tuple[float, ...] | None = None
    removed: bool = False


@dataclass(frozen=True)
class MatchView:
    match_id: str
    status: MatchStatus
    revision: int
    rules_version: str
    mode: OperatingMode
    board: BoardState
    armed: bool
    current_player: str
    current_visit_id: str
    phase: VisitPhase
    visit_start_score: int
    in_open: bool
    darts: tuple[DartView, ...]
    scores: dict[str, int]
    legs: dict[str, int]
    sets: dict[str, int]
    leg_number: int
    set_number: int
    winner: str | None
    provisional_checkout: bool
    provisional_bust: bool
    warnings: tuple[str, ...]
    conflict_visit_ids: tuple[str, ...] = ()
    visit_phases: dict[str, VisitPhase] = field(default_factory=dict)
    out_rule: OutRule = OutRule.DOUBLE
    checkout_hint: tuple[str, ...] | None = None
    profiles: dict[str, str | None] | None = None
    bot_levels: dict[str, int] | None = None
    teams: list[dict] | None = None

    @property
    def current_team(self) -> str:
        if self.teams is None:
            return self.current_player
        return next(team["name"] for team in self.teams if self.current_player in team["players"])


def _position(value) -> tuple[float, ...] | None:
    return None if value is None else tuple(value)


class GameState:
    """Reine Faltung: `apply` kennt nur Events, nie Kommandos, Uhr oder Zufall."""

    def __init__(self, config: MatchConfig) -> None:
        self.config = config
        self.revision = 0
        self.calibration = None
        self.mode = OperatingMode.AUTOMATIK_FREI
        self.board = BoardState.UNBEKANNT
        self.armed = False
        self.may_resume = False  # passendes BELEGT genügt zur Rückkehr (EVT-10)
        self.occupied_visits: set[str] = set()  # Belegungsnachweis je Visit (DEF-V02-01)
        self._observe_bumped = False
        self.next_warning = False
        self.aborted = False
        self.visits: list[Visit] = []
        self.conflicts: list[str] = []
        self.seen: set[str] = set()
        self._visit_count = 0
        # Der letzte Visit kann nach Matchende geschlossen sein. Auch dann
        # beginnt seine Neuwertung beim Stand unmittelbar vor diesem Visit.
        self._before_current = Scoreboard(config)
        self._rescore()

    @property
    def current(self) -> Visit:
        return self.visits[-1]

    @property
    def bot_turn(self) -> bool:
        return self.config.bots is not None and self.current.player in self.config.bots

    @property
    def finished(self) -> bool:
        return self.scoreboard.finished

    @property
    def occupied(self) -> bool:
        return self.current.visit_id in self.occupied_visits

    @property
    def phase(self) -> VisitPhase:
        return self._visit_phase(self.current)

    def _visit_phase(self, visit: Visit) -> VisitPhase:
        if visit.closed:
            if visit.visit_id in self.conflicts:
                return VisitPhase.HISTORISCH_KONFLIKT
            return VisitPhase.FINAL
        if visit.checkout or visit.bust or sum(not d.removed for d in visit.darts) >= SLOTS_PER_VISIT:
            return VisitPhase.VORLAEUFIG_GESPERRT
        return VisitPhase.OFFEN

    def find_dart(self, dart_id: str) -> DartView | None:
        for visit in self.visits:
            for dart in visit.darts:
                if dart.dart_id == dart_id:
                    return dart
        return None

    def apply(self, event: Event) -> None:
        self.seen.add(event.command_id)
        data = event.data  # je Event nur einmal dekodieren
        observe_bumped, self._observe_bumped = self._observe_bumped, False
        if event.type in REVISION_EVENTS:
            takeout = data.get("via") == VIA_TAKEOUT
            if not (event.type == EventType.VISIT_FINALIZED and takeout and observe_bumped):
                self.revision += 1
        match event.type:
            case EventType.DART_RECORDED:
                self._on_dart(data)
            case EventType.DART_CORRECTED:
                self._on_correction(data)
            case EventType.DART_REMOVED | EventType.DART_RESTORED | EventType.DART_CORRECTION_RESET:
                self._on_edit(event.type, data)
            case EventType.VISIT_FINALIZED:
                self._on_finalized(data)
            case EventType.BOARD_OBSERVED:
                self._on_board(data)
            case EventType.MODE_CHANGED:
                self.mode = OperatingMode[data["mode"]]
                self._suspend_automation()
            case EventType.MATCH_ABORTED:
                self.aborted = True
            case EventType.CALIBRATION_BOUND:
                self.calibration = data["calibration"]
            case EventType.MATCH_STARTED | EventType.COMMAND_REJECTED:
                pass
            case _:
                raise ValueError(f"Unbekannter Eventtyp: {event.type!r}")

    def _on_dart(self, data: dict) -> None:
        segment = parse_segment(data["segment"])
        source = Source[data["source"]]
        self.current.darts.append(
            DartView(
                dart_id=data["dart_id"],
                slot=data["slot"],
                visit_id=data["visit_id"],
                player=data["player"],
                raw_segment=segment,
                segment=segment,
                source=source,
                position=_position(data["position"]),
                uncertain=data["uncertain"],
            )
        )
        if source is Source.AUTOMATISCH:
            self.board = BoardState.BELEGT_VERIFIZIERT
            self.occupied_visits.add(self.current.visit_id)
        self._rescore()

    def _on_correction(self, data: dict) -> None:
        for visit in self.visits:
            for index, dart in enumerate(visit.darts):
                if dart.dart_id == data["dart_id"]:
                    position = _position(data["position"])
                    visit.darts[index] = replace(
                        dart,
                        segment=parse_segment(data["segment"]),
                        corrected=True,
                        corrected_position=position,
                    )
        self._rescore(reconcile=True)

    def _on_edit(self, event_type: str, data: dict) -> None:
        for index, dart in enumerate(self.current.darts):
            if dart.dart_id == data["dart_id"]:
                if event_type == EventType.DART_CORRECTION_RESET:
                    edited = replace(dart, segment=dart.raw_segment, corrected=False,
                                     corrected_position=None)
                else:
                    edited = replace(dart, removed=event_type == EventType.DART_REMOVED)
                self.current.darts[index] = edited
                break
        self._rescore()

    def _on_finalized(self, data: dict) -> None:
        visit = self.current
        visit.closed = True
        visit.won = visit.checkout
        self.may_resume = False
        if data["via"] == VIA_MANUAL_NEXT:
            self.armed = False  # EVT-09: Next ist kein Boardnachweis
            self.next_warning = data["board_occupied"]
        self._rescore()

    def _on_board(self, data: dict) -> None:
        before = (self.board, self.armed)
        self._observe(data)
        if (self.board, self.armed) != before:
            self.revision += 1
            self._observe_bumped = True

    def _observe(self, data: dict) -> None:
        self.board = BoardState[data["board"]]
        free = self.mode is OperatingMode.AUTOMATIK_FREI
        if self.board is not BoardState.BELEGT_VERIFIZIERT:
            self.next_warning = False
        if self.board is BoardState.LEER_VERIFIZIERT:
            self.occupied_visits.discard(self.current.visit_id)  # Nachweis verbraucht
            if free:
                self.armed, self.may_resume = True, False
        elif self.board is BoardState.BELEGT_VERIFIZIERT:
            self.occupied_visits.add(self.current.visit_id)
            if self.current.darts:
                if free and self.may_resume:
                    self.armed, self.may_resume = True, False
        else:
            self._suspend_automation()

    def _suspend_automation(self) -> None:
        self.may_resume = self.may_resume or self.armed
        self.armed = False

    def _rescore(self, reconcile: bool = False) -> None:
        if reconcile:
            scoreboard = Scoreboard(self.config)
            visits = self.visits
        else:
            scoreboard = self._before_current.copy()
            # Entfernte Darts bleiben im Visit. Wiederholtes Buchen und Entfernen
            # im selben offenen Visit kann deshalb weiterhin quadratisch werden.
            visits = self.visits[-1:]
        for index, visit in enumerate(visits):
            if reconcile:
                # _reconcile kann die Liste bis zu diesem Visit kürzen.
                self._before_current = scoreboard.copy()
            scoreboard.play(visit)
            if reconcile and visit.closed:
                if visit.checkout != visit.won:
                    self._reconcile(index, visit)
                elif visit.visit_id in self.conflicts:
                    self.conflicts.remove(visit.visit_id)  # Widerspruch durch Korrektur aufgelöst
            if visit.closed:
                scoreboard.close(visit)
        self.scoreboard = scoreboard
        if not scoreboard.finished and (not self.visits or self.current.closed):
            self._before_current = scoreboard.copy()
            self._visit_count += 1
            visit = Visit(f"v{self._visit_count:04d}", scoreboard.current_player)
            scoreboard.play(visit)
            self.visits.append(visit)

    def _reconcile(self, index: int, visit: Visit) -> None:
        """Korrektur ändert einen Leg-Sieg: mit Folgespiel Konflikt, sonst regulär neu."""
        if visit.visit_id in self.conflicts:
            return
        if any(later.darts for later in self.visits[index + 1 :]):
            self.conflicts.append(visit.visit_id)  # EVT-13: Legs bleiben der letzte Stand
            return
        del self.visits[index + 1 :]  # F-7a: Folgevisits ohne Darts entfallen
        visit.closed = visit.won = visit.checkout

    def status(self) -> MatchStatus:
        if self.aborted:
            return MatchStatus.ABGEBROCHEN
        if self.conflicts:
            return MatchStatus.HISTORISCH_KONFLIKT
        return MatchStatus.BEENDET if self.finished else MatchStatus.LAEUFT

    def _warnings(self) -> tuple[str, ...]:
        voided = any(dart.voided for visit in self.visits for dart in visit.darts)
        flagged = (
            (self.next_warning, "next_bei_belegtem_board"),
            (voided, "darts_entwertet"),
            (bool(self.conflicts), "historischer_konflikt"),
        )
        return tuple(text for active, text in flagged if active)

    def _checkout_hint(self, visit: Visit, team: str, running: bool) -> tuple[str, ...] | None:
        """Anzeigehilfe aus dem aktuell angezeigten Rest; nie bei Bust, Checkout oder Konflikt."""
        if not running or visit.closed or visit.bust or visit.checkout or self.conflicts:
            return None
        if not self.scoreboard.in_open[team]:
            return None
        left = SLOTS_PER_VISIT - sum(not dart.removed for dart in visit.darts)
        return checkout_hint(self.scoreboard.scores[team], left, self.config.out_rule)

    def view(self) -> MatchView:
        visit = self.current
        scoreboard = self.scoreboard
        team = self.config.team_for(visit.player)
        running = not (self.aborted or self.finished)
        profiles = self.config.profiles
        return MatchView(
            match_id=self.config.match_id,
            status=self.status(),
            revision=self.revision,
            rules_version=self.config.rules_version,
            mode=self.mode,
            board=self.board,
            armed=self.armed and running,
            current_player=visit.player,
            current_visit_id=visit.visit_id,
            phase=self.phase,
            visit_start_score=visit.start_score,
            in_open=scoreboard.in_open[team],
            darts=tuple(dart for each in self.visits for dart in each.darts),
            scores=dict(scoreboard.scores),
            legs=dict(scoreboard.legs),
            sets=dict(scoreboard.sets),
            leg_number=scoreboard.leg_number,
            set_number=scoreboard.set_number,
            winner=None if self.conflicts else scoreboard.winner,
            provisional_checkout=visit.checkout and not visit.closed,
            provisional_bust=visit.bust and not visit.closed,
            warnings=self._warnings(),
            conflict_visit_ids=tuple(self.conflicts),
            visit_phases={each.visit_id: self._visit_phase(each) for each in self.visits},
            out_rule=self.config.out_rule,
            checkout_hint=self._checkout_hint(visit, team, running),
            profiles=dict(profiles) if profiles and any(profiles.values()) else None,
            bot_levels={name: bot["level"] for name, bot in self.config.bots.items()} if self.config.bots else None,
            teams=thaw(self.config.teams),
        )
