"""Lokale Rückmeldungen als JSON Lines."""

import os
import secrets
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, ValidationError


class FeedbackContext(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    page: Annotated[str, Field(max_length=200)]
    match_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9._:-]{1,128}$")] | None = None


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    kind: Literal["fehler", "wunsch"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    context: FeedbackContext


class _StoredContext(FeedbackContext):
    app_version: str | None = None


class _Entry(Feedback):
    id: Annotated[str, Field(min_length=1)]
    created_at: AwareDatetime
    context: _StoredContext
    status: Literal["neu"]


def installed_app_version() -> str | None:
    try:
        return version("localdarts-app")
    except PackageNotFoundError:
        return None


class FeedbackStore:
    def __init__(self, data_root: Path, app_version: str | None = None) -> None:
        self._path = data_root / "feedback" / "feedback.jsonl"
        self._app_version = app_version
        self._lock = Lock()

    def append(self, feedback: Feedback) -> str:
        entry = _Entry(
            id=secrets.token_hex(16),
            created_at=datetime.now().astimezone(),
            kind=feedback.kind,
            text=feedback.text,
            context=_StoredContext(**feedback.context.model_dump(), app_version=self._app_version),
            status="neu",
        )
        line = entry.model_dump_json(exclude_none=True).encode("utf-8") + b"\n"
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a+b") as file:
                # Einen Rest ohne Zeilenumbruch nach einem Schreibabbruch stehen lassen.
                if file.seek(0, os.SEEK_END):
                    file.seek(-1, os.SEEK_END)
                    if file.read(1) != b"\n":
                        line = b"\n" + line
                file.write(line)
                file.flush()
                os.fsync(file.fileno())
        return entry.id

    def listing(self) -> dict:
        entries = []
        skipped = 0
        with self._lock:
            try:
                file = self._path.open("rb")
            except FileNotFoundError:
                return {"entries": entries, "skipped": skipped}
            with file:
                for line in file:
                    try:
                        entry = _Entry.model_validate_json(line)
                    except ValidationError:
                        skipped += 1
                    else:
                        entries.append(entry.model_dump(mode="json", exclude_none=True))
        entries.reverse()
        return {"entries": entries, "skipped": skipped}
