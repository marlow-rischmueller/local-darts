"""Strenge Eingabeprüfung. HTTP erlaubt nur manuelle Quellen und keine Board-Beobachtung."""

from typing import Annotated, Literal, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator

from localdarts.game import (
    AbortMatch,
    CorrectDart,
    RemoveDart,
    RestoreDart,
    ResetDartCorrection,
    ManualNext,
    MatchConfig,
    OperatingMode,
    RecordDart,
    SetMode,
    Source,
    parse_segment,
)
from localdarts.game.config import (
    BOT_LEVELS, MAX_GHOST_LEGS, MAX_PLAYERS, MAX_TEAMS, MAX_TEAM_SIZE, X01_RULE_OVERRIDES,
    lineup_limit, validate_rule_overrides, validate_start_scores,
)
from localdarts.game.modes.registry import DEFAULT_MODE, mode_for
from localdarts.profile_fields import DEFAULT_AVATAR, validate_profile_id

_RESERVED_PREFIXES = ("resume:", "sys:", "live:")


def _public_command_id(value: str) -> str:
    if value.startswith(_RESERVED_PREFIXES):
        raise ValueError("Reservierter Namensraum")
    return value


Id = Annotated[str, Field(min_length=1, max_length=128)]
CommandId = Annotated[Id, AfterValidator(_public_command_id)]
SegmentCode = Annotated[str, Field(max_length=8), AfterValidator(parse_segment)]
Position = tuple[float, float]
Revision = Annotated[int, Field(ge=0)]
Player = Annotated[str, Field(min_length=1, max_length=64)]
Slot = Annotated[int, Field(ge=1, le=MAX_PLAYERS)]

# Die Leerzeichen von JavaScripts String.trim(), einschließlich BOM.
_GUEST_WHITESPACE = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006"
    "\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)


class EmptyGuestName(Exception):
    def __init__(self, slot: int) -> None:
        super().__init__("Gastname fehlt")
        self.slot = slot


_PLAYER_NAME = TypeAdapter(Player)


def _guest_name(name: str, slot: int) -> str:
    trimmed = name.strip(_GUEST_WHITESPACE)
    if not trimmed:
        raise EmptyGuestName(slot)
    return _PLAYER_NAME.validate_python(trimmed)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, frozen=True)


class Dartset(_Body):
    player: Player
    name: str

    @field_validator("name")
    @classmethod
    def trimmed_name(cls, value):
        name = value.strip()
        if len(name) > 40 or not name.isprintable():
            raise ValueError("Ungültiges Dartset")
        return name


class DiagnosticCaptureSetting(_Body):
    diagnostic_captures: bool


class NewProfile(_Body):
    name: str
    avatar: str = DEFAULT_AVATAR
    prefs: dict = Field(default_factory=dict)


class ProfilePatch(_Body):
    name: str | None = None
    avatar: str | None = None
    prefs: dict | None = None
    archived: bool | None = None

    @model_validator(mode="after")
    def supplied_fields(self):
        if not self.model_fields_set or any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("Für die Änderung sind Werte erforderlich")
        return self


class DeleteProfile(_Body):
    """Leeres JSON-Objekt, wie bei weiteren schreibenden Aktionen ohne Parameter."""


class CalibrationCaptureRequest(_Body):
    confirm_board_empty: bool


class CalibrationActivateRequest(_Body):
    dir: Annotated[str, Field(min_length=1, max_length=255, pattern=r'^[^./\\:<>"|?*\x00-\x1f][^/\\:<>"|?*\x00-\x1f]*$')]

    @field_validator("dir")
    @classmethod
    def direct_folder(cls, value: str) -> str:
        if value.endswith((".", " ")):
            raise ValueError("Ungültiger Ordnername")
        return value


class ReferenceRecaptureRequest(_Body):
    confirmed: bool
    base_revision: Revision
    reference_context_id: str | None = None
    request_id: Annotated[str, Field(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")] | None = None

    @field_validator("request_id")
    @classmethod
    def explicit_request_id(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("request_id muss aus 32 kleinen Hex-Zeichen bestehen")
        return value


class LineupSlot(_Body):
    slot: Slot
    guest_name: str | None = None
    profile_id: Annotated[str, AfterValidator(validate_profile_id)] | None = None
    bot_level: int | None = None
    ghost_profile_id: Annotated[str, AfterValidator(validate_profile_id)] | None = None
    ghost_legs: Annotated[int, Field(ge=1, le=MAX_GHOST_LEGS)] = MAX_GHOST_LEGS

    @field_validator("bot_level")
    @classmethod
    def allowed_bot_level(cls, value: int | None) -> int:
        if value not in BOT_LEVELS:
            raise ValueError("Ungültige Bot-Stufe")
        return value

    @model_validator(mode="after")
    def one_player(self):
        selected = self.model_fields_set & {"guest_name", "profile_id", "bot_level", "ghost_profile_id"}
        if len(selected) != 1 or getattr(self, next(iter(selected))) is None:
            raise ValueError("Je Platz ist genau ein Gast, Profil, Bot oder Ghost erforderlich")
        if "ghost_legs" in self.model_fields_set and self.ghost_profile_id is None:
            raise ValueError("Anzahl der Quell-Legs gilt nur für Ghosts")
        return self

    def to_values(self) -> tuple[int, str | None, str | None]:
        name = _guest_name(self.guest_name, self.slot) if self.guest_name is not None else None
        return self.slot, name, self.profile_id


class NewTeam(_Body):
    name: Player
    players: Annotated[list[Player | Slot], Field(min_length=1, max_length=MAX_TEAM_SIZE)]


class BullOffResult(_Body):
    match_id: Id
    revision: Revision


class NewMatch(_Body):
    model_config = ConfigDict(extra="allow")

    players: Annotated[list[str], Field(min_length=1, max_length=MAX_PLAYERS)] | None = None
    rules_version: str = DEFAULT_MODE
    match_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")] | None = None
    profiles: Annotated[dict[str, str | None], Field(max_length=MAX_PLAYERS)] | None = None
    lineup: Annotated[list[LineupSlot], Field(min_length=1, max_length=MAX_PLAYERS)] | None = None
    teams: Annotated[list[NewTeam], Field(min_length=2, max_length=MAX_TEAMS)] | None = None
    start_scores: Annotated[list[int], Field(max_length=MAX_PLAYERS)] | None = None
    in_rules: Annotated[list[str], Field(max_length=MAX_PLAYERS)] | None = None
    out_rules: Annotated[list[str], Field(max_length=MAX_PLAYERS)] | None = None
    use_profile_prefs: bool = False
    replace_match_ids: list[Id] = Field(default_factory=list)
    bull_off_result: BullOffResult | None = None

    @model_validator(mode="after")
    def one_lineup_format(self):
        mode_for(self.rules_version).validate(self.model_extra or {})
        if self.lineup is None:
            if self.players is None or self.model_fields_set & {"lineup", "use_profile_prefs"}:
                raise ValueError("Spielerliste oder Aufstellung erforderlich")
            refs = set(self.players)
        elif self.model_fields_set & {"players", "profiles"} or len({place.slot for place in self.lineup}) != len(self.lineup):
            raise ValueError("Aufstellung mit eindeutigen Plätzen erforderlich")
        else:
            refs = {place.slot for place in self.lineup}
        if self.teams is None:
            bots = self.lineup is not None and any(
                place.bot_level is not None or place.ghost_profile_id is not None for place in self.lineup
            )
            limit = lineup_limit(mode_for(self.rules_version), bots)
            if "teams" in self.model_fields_set:
                raise ValueError("Teamaufstellung erforderlich")
            if len(refs) > limit or (self.lineup is not None and max(refs) > limit):
                raise ValueError(f"Höchstens {limit} Spieler in diesem Modus")
        elif any(ref not in refs for team in self.teams for ref in team.players):
            raise ValueError("Team enthält unbekannte Spieler oder Plätze")
        count = len(refs) if self.teams is None else len(self.teams)
        if "start_scores" in self.model_fields_set:
            validate_start_scores(self.rules_version, self.start_scores, count)
        for name, field in X01_RULE_OVERRIDES.items():
            if name in self.model_fields_set:
                validate_rule_overrides(self.rules_version, field, getattr(self, name), count)
        return self

    @field_validator("profiles")
    @classmethod
    def explicit_profiles(cls, value):
        if value is None:
            raise ValueError("Profilzuordnung muss ein Objekt sein")
        return value

    def to_config(self, match_id: str) -> MatchConfig:
        """ValueError, wenn der Spielkern die Konfiguration ablehnt."""
        if self.players is None:
            raise ValueError("Aufstellung muss im Store aufgelöst werden")
        assignments = self.profiles if self.profiles is not None else dict.fromkeys(self.players)
        if assignments.keys() != set(self.players):
            raise ValueError("Profilzuordnung muss alle Spieler enthalten")
        players = tuple(_guest_name(name, slot) if assignments[name] is None else _PLAYER_NAME.validate_python(name)
                        for slot, name in enumerate(self.players, start=1))
        names = dict(zip(self.players, players, strict=True))
        teams = None if self.teams is None else [
            {"name": team.name, "players": [names[ref] for ref in team.players]} for team in self.teams
        ]
        return MatchConfig(
            match_id=match_id,
            players=players,
            profiles={name: assignments[original] for name, original in zip(players, self.players, strict=True)},
            teams=teams,
            **self.rule_data(),
        )

    def rule_data(self) -> dict:
        data = {"rules_version": self.rules_version, **(self.model_extra or {})}
        for name in ("start_scores", *X01_RULE_OVERRIDES):
            if (value := getattr(self, name)) is not None:
                data[name] = value
        return data


class RecordDartBody(_Body):
    type: Literal["record_dart"]
    command_id: CommandId
    visit_id: Id
    segment: SegmentCode
    source: Literal["MANUELL"] = "MANUELL"
    base_revision: Revision | None = None
    position: Position | None = None
    uncertain: bool = False
    detector: Id | None = None

    def to_command(self, at: float) -> RecordDart:
        return RecordDart(
            command_id=self.command_id,
            at=at,
            visit_id=self.visit_id,
            segment=self.segment,
            source=Source.MANUELL,
            base_revision=self.base_revision,
            position=self.position,
            uncertain=self.uncertain,
            detector=self.detector,
        )


class CorrectDartBody(_Body):
    type: Literal["correct_dart"]
    command_id: CommandId
    dart_id: Id
    segment: SegmentCode
    base_revision: Revision  # Pflicht: ohne Revision entfiele die Konfliktprüfung (EVT-04)
    position: Position | None = None

    def to_command(self, at: float) -> CorrectDart:
        return CorrectDart(
            command_id=self.command_id,
            at=at,
            dart_id=self.dart_id,
            segment=self.segment,
            base_revision=self.base_revision,
            position=self.position,
        )


class DartEditBody(_Body):
    type: Literal["remove_dart", "restore_dart", "reset_dart_correction"]
    command_id: CommandId
    dart_id: Id
    base_revision: Revision

    def to_command(self, at: float):
        command_type = {"remove_dart": RemoveDart, "restore_dart": RestoreDart,
                        "reset_dart_correction": ResetDartCorrection}[self.type]
        return command_type(self.command_id, at, self.dart_id, self.base_revision)


class ManualNextBody(_Body):
    type: Literal["manual_next"]
    command_id: CommandId
    visit_id: Id

    def to_command(self, at: float) -> ManualNext:
        return ManualNext(self.command_id, at, self.visit_id)


class SetModeBody(_Body):
    type: Literal["set_mode"]
    command_id: CommandId
    mode: OperatingMode

    def to_command(self, at: float) -> SetMode:
        return SetMode(self.command_id, at, self.mode)


class AbortBody(_Body):
    type: Literal["abort"]
    command_id: CommandId

    def to_command(self, at: float) -> AbortMatch:
        return AbortMatch(self.command_id, at)


COMMAND = TypeAdapter(
    Annotated[
        Union[RecordDartBody, CorrectDartBody, DartEditBody, ManualNextBody, SetModeBody, AbortBody],
        Field(discriminator="type"),
    ]
)


# --- PK-19a: Bestätigungsmodus (additiv; keine Spielkommandos) ---------------------------------
AnnotationId = Annotated[str, Field(min_length=1, max_length=128)]


class MetaBody(_Body):
    type: Literal["meta"]
    annotation_id: AnnotationId
    confirmation_mode: bool | None = None
    throw_mode: Literal["wurf", "handplatziert"] | None = None
    dart_model: Annotated[str, Field(max_length=64)] | None = None

    @field_validator("confirmation_mode")
    @classmethod
    def mode_not_null(cls, value):
        if value is None:
            raise ValueError("confirmation_mode darf nicht null sein")
        return value


class DartVerdictBody(_Body):
    type: Literal["dart_verdict"]
    annotation_id: AnnotationId
    dart_id: Id
    verdict: Literal["richtig", "unklar", "offen"]
    # Anzeigebasis: das angezeigte Feld und die Revision des Darts (`dart_rev` der Zeile). Weicht der Serverstand ab,
    # lehnt der Server mit `anzeige_veraltet` ab (Review 1, Befund 4).
    shown_field: Annotated[str, Field(min_length=1, max_length=8)]
    dart_rev: Annotated[int, Field(ge=0)]


class TipPositionBody(_Body):
    type: Literal["tip_position"]
    annotation_id: AnnotationId
    dart_id: Id
    position: Position | None


class BouncerBody(_Body):
    type: Literal["bouncer"]
    annotation_id: AnnotationId
    dart_id: Id
    aktiv: bool = True


class AmbiguityReportBody(_Body):
    type: Literal["ambiguity_report"]
    annotation_id: AnnotationId
    visit_id: Id | None = None
    note: Annotated[str, Field(max_length=200)] | None = None


class AmbiguityAnswerBody(_Body):
    type: Literal["ambiguity_answer"]
    annotation_id: AnnotationId
    key: Annotated[str, Field(min_length=1, max_length=200)]
    further_dart: Literal["ja", "nein", "unklar"]
    note: Annotated[str, Field(max_length=200)] | None = None


ANNOTATION = TypeAdapter(
    Annotated[
        Union[MetaBody, DartVerdictBody, TipPositionBody, BouncerBody, AmbiguityReportBody, AmbiguityAnswerBody],
        Field(discriminator="type"),
    ]
)
