"""Strenge Eingabeprüfung. HTTP erlaubt nur manuelle Quellen und keine Board-Beobachtung."""

from typing import Annotated, Literal, Union

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter, field_validator

from localdarts.game import (
    AbortMatch,
    CorrectDart,
    RemoveDart,
    RestoreDart,
    ResetDartCorrection,
    InRule,
    ManualNext,
    MatchConfig,
    OperatingMode,
    OutRule,
    RecordDart,
    SetMode,
    Source,
    parse_segment,
)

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


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, frozen=True)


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


class NewMatch(_Body):
    players: Annotated[list[Player], Field(min_length=1, max_length=4)]
    start_score: int = 501
    in_rule: InRule = InRule.STRAIGHT
    out_rule: OutRule = OutRule.DOUBLE
    legs_to_win_set: int = 1
    sets_to_win_match: int = 1
    match_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")] | None = None

    def to_config(self, match_id: str) -> MatchConfig:
        """ValueError, wenn der Spielkern die Konfiguration ablehnt."""
        return MatchConfig(
            match_id=match_id,
            players=tuple(self.players),
            start_score=self.start_score,
            in_rule=self.in_rule,
            out_rule=self.out_rule,
            legs_to_win_set=self.legs_to_win_set,
            sets_to_win_match=self.sets_to_win_match,
        )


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
        Union[MetaBody, DartVerdictBody, TipPositionBody, AmbiguityReportBody, AmbiguityAnswerBody],
        Field(discriminator="type"),
    ]
)
