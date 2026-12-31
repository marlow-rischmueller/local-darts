"""FastAPI-Anwendung: übersetzt HTTP und WebSocket in Kommandos an `GameSession`."""

import asyncio
import logging
import os
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import asynccontextmanager, contextmanager, nullcontext
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import Annotated, BinaryIO
from uuid import uuid4

import anyio
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from starlette.background import BackgroundTask
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from localdarts.game import (
    AbortMatch, CorrectDart, ManualNext, Match, MatchStatus, MatchView, OperatingMode, RecordDart, Source, VisitPhase,
)
from localdarts.game.config import MAX_PLAYERS, X01_RULE_OVERRIDES, MatchConfig, is_profile_id
from localdarts.game.modes import bingo
from localdarts.game.modes.bull_off import VERSION as BULL_OFF
from localdarts.game.modes.registry import DEFAULT_MODE, all_modes, mode_for
from localdarts.game.modes.streuung import SPEC as SPREAD_MODE
from localdarts.live import LiveBridge
from localdarts.profile_fields import AVATARS, InvalidProfile
from localdarts.storage import CorruptDatabaseError, EventStore, GameSession, StorageError
from localdarts.storage import backup as storage_backup
from localdarts.storage.ghosts import NoMatchingGhostLeg
from localdarts.storage.profiles import DuplicatePlayers, ProfileError, ProfileSlotError
from localdarts.storage.tournaments import TOURNAMENT_MODES, TournamentMatch, pairing_config

from .hub import Hub, Subscription
from .backups import CHECK_INTERVAL_S, BackupBusy, Backups
from .confirmation import CONFIRMATION_VERSION, EXPORT_DIR, Confirmations, ConfirmationBusy, ConfirmationError, current_meta
from .data_dir_lock import lock_data_dir
from .elo import X01History
from .feedback import Feedback, FeedbackStore, installed_app_version
from .milestones import MilestoneHistory
from .exports import Exports
from .profile_stats import profile_statistics, time_bound
from .spread import dartset_names, match_spread, profile_spread
from .stats_compare import H2H_LIMIT_MAX, MAX_COMPARE, compare_statistics, head_to_head
from .stats_extended import period_bounds
from .report import camera_assignment_path, report_filename, statistics_csv, statistics_from_events
from .schemas import (
    ANNOTATION, COMMAND, CalibrationActivateRequest, CalibrationCaptureRequest, CorrectDartBody, DeleteProfile,
    Dartset, DiagnosticCaptureSetting, EmptyGuestName,
    NewMatch, NewProfile, ProfilePatch, ReferenceRecaptureRequest,
)
from .security import SecurityMiddleware
from .selftest import system_checks
from .serialize import state_json, to_json
from .settings import Settings, worker_path
from .shutdown import Shutdown
from .tournaments import (
    AbortTournament, HideTournament, NewTournament, StartPairing, StartTournamentMatch, TemplateName, TournamentTemplate,
    WithdrawParticipant, can_reopen_pairing, load_template, overview as tournament_overview, phase_match_locked,
    save_template, template_list,
)

STATIC_DIR = Path(__file__).parent / "static"
_DB_FILE = "localdarts.db"
EXPORT_DRAIN_TIMEOUT_S = 2.0
_STATUS_CODES = {"ACCEPTED": 200, "DUPLICATE": 200, "REJECTED": 409, "CONFLICT": 409, "NOT_SAVED": 503}
_ENDED = (MatchStatus.BEENDET, MatchStatus.ABGEBROCHEN)
_STORE_ERRORS = (StorageError, sqlite3.Error, OSError)
_TELEMETRY_OFF = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False,
}


def _invalid() -> HTTPException:
    return HTTPException(422, "invalid_request")


def _parse_body(model, body: bytes):
    try:
        return model.model_validate_json(body)
    except ValidationError:
        raise _invalid() from None


def _envelope(status_code: int, status: str, reason: str, view: MatchView,
              report: dict | None = None, *, message: str | None = None) -> JSONResponse:
    content = {"status": status, "reason": reason, "state": state_json(view)}
    if message is not None:
        content["message"] = message
    headers = None
    if report:
        status = "saved" if report["saved"] else "pending" if report.get("pending") else "not_saved"
        headers = {"X-LocalDarts-Report": status}
    return JSONResponse(content, status_code, headers=headers)


class _LiveSession:
    """Automatische Kommandos laufen unter demselben Lock wie HTTP-Kommandos."""

    def __init__(self, session: GameSession, lock: threading.RLock, on_unpublished_events: Callable[[], None]) -> None:
        self._session = session
        self._lock = lock
        self._on_unpublished_events = on_unpublished_events

    def handle(self, command):
        with self._lock:
            outcome = self._session.handle(command)
            if outcome.events and outcome.status != "ACCEPTED":
                self._on_unpublished_events()  # z. B. ein gespeichertes COMMAND_REJECTED
            return outcome

    def state(self) -> MatchView:
        return self._session.state()


class Matches:
    """Sitzungen im Speicher. Der Lock hält Änderung und Benachrichtigung in gleicher Reihenfolge."""

    def __init__(self, store: EventStore, hub: Hub, clock: Callable[[], float], exports: Exports) -> None:
        self.store = store
        self.hub = hub
        self.clock = clock
        self._sessions: dict[str, GameSession] = {}
        self._last_setup: dict | None = None
        self._bot_match_id: str | None = None
        self.exports = exports
        self._lock = threading.RLock()

    def _publish(self, match_id: str, view: MatchView) -> None:
        self.exports.request(match_id)
        report = self.exports.report_status(match_id)
        self.hub.publish(match_id, {"type": "state", "state": state_json(view), "report": report})

    def report(self, match_id: str) -> dict:
        with self._lock:
            self.view(match_id)  # Unknown match returns 404, never an empty report.
            with self.store.read_snapshot() as reader:
                events = reader.load_events(match_id)
                capture_history = reader.diagnostic_capture_history(match_id)
                dartsets = reader.dartsets(match_id)
        return self.exports.build_report(events, capture_history, dartsets)

    def statistics(self, match_id: str) -> dict:
        with self._lock:
            self.view(match_id)  # Unknown match returns 404.
            return statistics_from_events(self.store.load_events(match_id))

    def statistics_csv(self, match_id: str) -> str:
        with self._lock:
            view = self.view(match_id)
            stats = statistics_from_events(self.store.load_events(match_id))
            return statistics_csv(stats, mode_for(view.rules_version))

    def config(self, match_id: str) -> dict:
        with self._lock:
            self.view(match_id)  # Unknown match returns 404.
            return self.store.load_events(match_id)[0].to_dict()["data"]

    def last_setup(self) -> dict | None:
        with self._lock:
            return self._last_setup

    def _stored(self, match_id: str) -> MatchView | None:
        try:
            return self.store.load_match(match_id).state()
        except CorruptDatabaseError:
            raise
        except StorageError:  # Der Store unterscheidet "unbekannt" und Lesefehler nicht per Typ.
            if self.store.match_id_ignoring_case(match_id) == match_id:
                raise
            return None

    def _view(self, match_id: str) -> MatchView | None:
        session = self._sessions.get(match_id)
        return session.state() if session else self._stored(match_id)

    def view(self, match_id: str) -> MatchView:
        view = self._view(match_id)
        if view is None:
            raise HTTPException(404, "match_not_found")
        return view

    def result_state(self, match_id: str) -> dict:
        with self._lock:
            return {**state_json(self.view(match_id)), "session_active": match_id in self._sessions}

    def write_failed(self) -> bool:
        return any(session.write_failed for session in tuple(self._sessions.values()))

    def _confirmed_bull(self, result) -> MatchView:
        bull = self._view(result.match_id)
        if (bull is None or bull.rules_version != BULL_OFF or bull.status is not MatchStatus.BEENDET
                or bull.revision != result.revision):
            raise HTTPException(409, "bull_off_result_changed")
        return bull

    def create(self, body: NewMatch | MatchConfig, *, tournament_match: TournamentMatch | None = None,
               test_mode: bool = False) -> MatchView | JSONResponse:
        match_id = body.match_id or uuid4().hex
        try:
            config = body
            if isinstance(body, NewMatch):
                config = body.to_config(match_id) if body.lineup is None else None
        except ValueError:
            raise _invalid() from None
        with self._lock:
            existing = self.store.match_id_ignoring_case(match_id)
            if existing is not None:
                raise HTTPException(409, "match_exists" if existing == match_id else "match_id_case_conflict")
            # Profilprüfung und Spielstart verwenden denselben Profilstand.
            with self.store.lock:
                if isinstance(body, NewMatch) and body.bull_off_result is not None:
                    self._confirmed_bull(body.bull_off_result)
                unfinished = None
                try:
                    if config is None:
                        slots = [place.to_values() for place in body.lineup]
                        bots_by_slot = {
                            place.slot: {"level": place.bot_level, "seed": secrets.randbits(64)}
                            for place in body.lineup if place.bot_level is not None
                        }
                        ghosts_by_slot = {
                            place.slot: (place.ghost_profile_id, place.ghost_legs)
                            for place in body.lineup if place.ghost_profile_id is not None
                        }
                        if ghosts_by_slot:
                            # Auch ältere Partien brauchen für die Quellsuche gültige Abschlussvermerke.
                            unfinished = self.store.load_unfinished_matches()
                        config = self.store.lineup_config(match_id, slots, body.rule_data(),
                                                         use_profile_prefs=body.use_profile_prefs,
                                                         bots_by_slot=bots_by_slot,
                                                         ghosts_by_slot=ghosts_by_slot,
                                                         teams=[team.model_dump() for team in body.teams]
                                                         if body.teams is not None else None)
                    elif tournament_match is None:
                        self.store.validate_match_profiles(config)
                    if config.rules_version == bingo.LEGACY_VERSION:
                        config = MatchConfig.from_data(dict(
                            config.to_data(), rules_version=bingo.VERSION, difficulty=bingo.Difficulty.SCHWER.name,
                        ))
                    # Regelabhängige Aufstellungen prüfen, bevor eine laufende Partie ersetzt wird.
                    config.spec.rules(config)
                except DuplicatePlayers:
                    raise HTTPException(422, "duplicate_players") from None
                except NoMatchingGhostLeg as exc:
                    return JSONResponse({"detail": "ghost_no_matching_leg", "message": str(exc)}, 422)
                except ValueError:
                    raise _invalid() from None

                if unfinished is None:
                    unfinished = self.store.load_unfinished_matches()
                unknown = [{"match_id": old_id, "status": "STATUS_UNKLAR"}
                           for old_id, match in unfinished.items() if match is None]
                if unknown:
                    return JSONResponse({"detail": "match_status_unknown", "matches": unknown}, 409)
                replace_ids = body.replace_match_ids if isinstance(body, NewMatch) else ()
                if unfinished and set(unfinished) != set(replace_ids):
                    summaries = [
                        {"match_id": view.match_id, "players": list(view.scores), "scores": dict(view.scores)}
                        for view in (match.state() for match in unfinished.values())
                    ]
                    return JSONResponse({"detail": "match_in_progress", "matches": summaries}, 409)

                for old_id, match in unfinished.items():
                    old = self._sessions.get(old_id) or GameSession(self.store, match)
                    outcome = old.handle(AbortMatch(f"sys:replace:{uuid4().hex}", self.clock()))
                    if outcome.status != "ACCEPTED":
                        raise StorageError("Spielabbruch vor Neustart fehlgeschlagen")
                    self._publish(old_id, old.state())

                session = GameSession.start(self.store, config, self.clock(), tournament_match=tournament_match,
                                            test_mode=test_mode)
            self._sessions[match_id] = session
            if config.rules_version != BULL_OFF:
                self._last_setup = config.to_data()
            self._bot_match_id = match_id if config.bots else None
            self.exports.request(match_id)
            return session.state()

    def rematch(self, source_id: str) -> MatchView | JSONResponse:
        with self._lock, self.store.lock:
            source = self.view(source_id)
            if (source.status is not MatchStatus.BEENDET or source.rules_version == BULL_OFF
                    or self.store.tournament_for_match(source_id) is not None):
                raise HTTPException(409, "rematch_unavailable")
            # Der Punkt liegt außerhalb der für öffentliche Start-IDs erlaubten Zeichenmenge.
            match_id = "rematch." + sha256(source_id.encode("utf-8")).hexdigest()[:56]
            if self.store.match_id_ignoring_case(match_id) == match_id:
                return JSONResponse(state_json(self.view(match_id)), 200)

            data = self.config(source_id)
            data["match_id"] = match_id
            order = "teams" if "teams" in data else "players"
            for key in (order, "start_scores", *X01_RULE_OVERRIDES):
                if key in data:
                    data[key] = data[key][1:] + data[key][:1]
            try:
                config = MatchConfig.from_data(data, validate_players=True)
            except ValueError:
                raise _invalid() from None
            test_mode = current_meta(self.store.load_annotations(source_id))["confirmation_mode"]
            return self.create(config, test_mode=test_mode)

    def start_tournament(self, tournament_id: str, request: StartPairing, *, tiebreak=False,
                         starter_bull=False) -> MatchView | JSONResponse:
        # Derselbe Lock wie für Korrektur, Wiederaufnahme und normalen Spielstart.
        with self._lock, self.store.lock:
            bracket = tournament_overview(self.store, tournament_id)
            pair_id = request.pair_id
            if "phases" not in bracket and pair_id > 7:
                raise _invalid()
            key = "next_tiebreak_id" if tiebreak else "next_pairing_id"
            if bracket.get(key) != pair_id:
                raise HTTPException(409, "tournament_pairing_unavailable")
            pair = next(row for row in bracket["pairings"] if row["pair_id"] == pair_id)
            seeds = pair["seeds"]
            phase_index, best_of = pair.get("phase_index"), pair.get("best_of", 1)
            needs_bull = pair.get("starter") == "bull_off" and pair["starter_seed"] is None
            if starter_bull:
                if not needs_bull:
                    raise HTTPException(409, "tournament_pairing_unavailable")
                config = pairing_config(bracket, seeds, phase_index=phase_index, best_of=0)
                return self.create(NewMatch(rules_version=BULL_OFF, players=config["players"]))

            starter = pair.get("starter_seed")
            if isinstance(request, StartTournamentMatch):
                supplied = request.starter_seed
                result = request.bull_off_result
                expected_seeds = request.expected_seeds
                if (supplied is not None and result is not None
                        or supplied is not None and expected_seeds is None
                        or expected_seeds is not None and supplied is None and "records" not in pair and "bracket" not in pair
                        or not needs_bull and (supplied is not None or result is not None)):
                    raise _invalid()
                if expected_seeds is not None and tuple(expected_seeds) != tuple(seeds):
                    raise HTTPException(409, "tournament_pairing_unavailable")
                if result is not None:
                    bull = self._confirmed_bull(result)
                    names = {bracket["participants"][seed - 1]["name"]: seed for seed in seeds}
                    if bull.scores.keys() != names.keys() or bull.winner not in names:
                        raise HTTPException(409, "bull_off_result_changed")
                    supplied = names[bull.winner]
                if needs_bull:
                    if supplied is None:
                        raise HTTPException(409, "tournament_starter_bull_off_required")
                    if supplied not in seeds:
                        raise _invalid()
                    starter = supplied
            ordered = seeds[::-1] if starter is not None and starter != seeds[0] else seeds
            body = NewMatch(**pairing_config(bracket, ordered, phase_index=phase_index, best_of=best_of))
            return self.create(body, tournament_match=TournamentMatch(tournament_id, pair_id, seeds, phase_index, best_of))

    def command(self, match_id: str, body, *, binding_conflict: JSONResponse | None = None) -> JSONResponse:
        with self._lock, self.store.lock:
            session = self._sessions.get(match_id)
            finished_correction = isinstance(body, CorrectDartBody)
            if session is None or finished_correction:
                before = session.state() if session is not None else self.view(match_id)
                finished_correction = finished_correction and before.status is MatchStatus.BEENDET
            if finished_correction and phase_match_locked(self.store, match_id):
                return _envelope(409, "REJECTED", "match_reopen_blocked", before,
                                 message="Das Turnierergebnis ist für den weiteren Spielplan festgeschrieben.")
            tournament_reopen = finished_correction and can_reopen_pairing(self.store, match_id)
            if session is None:
                if not tournament_reopen and not (finished_correction and before.rules_version == BULL_OFF):
                    return _envelope(409, "REJECTED", "resume_required", before)
                session = GameSession(self.store, self.store.load_match(match_id))
            command = body.to_command(self.clock())
            if finished_correction and (conflict := self._reopening_conflict(
                    before, session, command, tournament_reopen, binding_conflict)):
                return conflict
            outcome = session.handle(command)
            view = session.state()
            code = _STATUS_CODES[outcome.status]
            if outcome.status == "ACCEPTED":
                self._sessions[match_id] = session
                if finished_correction and view.status not in _ENDED:
                    self._activate_bots(view)
                self._publish(match_id, view)
            elif outcome.events:
                self.exports.request(match_id)
        reason = "not_saved" if outcome.status == "NOT_SAVED" else outcome.reason  # ohne Interna
        return _envelope(code, outcome.status, reason, view, self.exports.report_status(match_id))

    def _reopening_conflict(self, before: MatchView, session: GameSession, command: CorrectDart,
                            tournament_reopen: bool, binding_conflict: JSONResponse | None) -> JSONResponse | None:
        # Aufruf unter demselben Lock wie Start und Wiederaufnahme.
        can_reopen = (tournament_reopen or before.match_id == self.store.latest_match_id(
            include_bull_off=before.rules_version == BULL_OFF)) and not self.store.unfinished_matches()
        if can_reopen and binding_conflict is None:
            return None
        # Nur ein Wechsel aus dem Endzustand ist gesperrt. Die Probe ändert die Sitzung nicht.
        preview = Match.replay(session.events)
        preview.handle(command)
        if preview.status() is MatchStatus.BEENDET:
            return None
        if can_reopen:
            return binding_conflict
        return _envelope(
            409, "REJECTED", "match_reopen_blocked", before,
            message="Die Partie kann nicht wieder geöffnet werden. "
                    "Es wurde eine neuere Partie gestartet oder eine andere Partie ist noch offen.",
        )

    def live_session(self, match_id: str) -> _LiveSession | None:
        session = self._sessions.get(match_id)
        return _LiveSession(session, self._lock, lambda: self.exports.request(match_id)) if session else None

    def publish_state(self, match_id: str) -> None:
        """Für Änderungen der Live-Bridge. Unter dem Lock kann kein älterer Zustand überholen."""
        with self._lock:
            session = self._sessions.get(match_id)
            if session is not None:
                self._publish(match_id, session.state())

    def resume(self, match_id: str) -> JSONResponse:
        with self._lock:
            view = self.view(match_id)
            if view.status in _ENDED:
                return _envelope(409, "REJECTED", "match_finished", view)
            if match_id not in self._sessions:
                session = GameSession.resume(self.store, match_id, self.clock())
                view = session.state()
                if view.mode is not OperatingMode.RECOVERY_PRUEFUNG:
                    raise RuntimeError(f"Resume von {match_id} ohne Recovery-Modus")
                self._sessions[match_id] = session
                self._publish(match_id, view)
            self._activate_bots(view)
        return _envelope(200, "ACCEPTED", "", view)

    def _activate_bots(self, view: MatchView) -> None:
        self._bot_match_id = view.match_id if view.bot_levels or getattr(view, "ghost_sources", None) else None

    def play_bot(self) -> str | None:
        """Prüft und bucht genau einen Bot-Schritt unter demselben Lock wie HTTP und Live."""
        with self._lock:
            mid = self._bot_match_id
            if mid is None:
                return None
            session = self._sessions[mid]
            view = session.state()
            if view.status is not MatchStatus.LAEUFT or view.mode is OperatingMode.PAUSE:
                return None
            if (view.current_player not in (view.bot_levels or {})
                    and view.current_player not in (getattr(view, "ghost_sources", None) or {})):
                return None

            visit = view.current_visit_id
            command_id = f"sys:bot:{uuid4().hex}"
            at = self.clock()
            if view.phase is VisitPhase.VORLAEUFIG_GESPERRT:
                command = ManualNext(command_id, at, visit)
            else:
                config = session.events[0].data
                bot = config["bots"][view.current_player]
                darts = [dart for dart in view.darts if dart.visit_id == visit]
                slot = 1 + sum(not dart.removed for dart in darts)
                draw_slot = 1 + sum(dart.source is Source.BOT for dart in darts)
                bot_throw = mode_for(view.rules_version).bot_throw
                segment, position = bot_throw(config, bot, view, slot, draw_slot)
                command = (ManualNext(command_id, at, visit) if segment is None
                           else RecordDart(command_id, at, visit, segment, Source.BOT, view.revision, position))
            outcome = session.handle(command)
            if outcome.status == "ACCEPTED":
                self._publish(mid, session.state())
                return mid
            if outcome.events:
                self.exports.request(mid)
            return None

    async def drive_bots(self, interval: float, notify_changed: Callable[[str], None]) -> None:
        def tick() -> str | None:
            mid = self.play_bot()
            if mid is not None:
                notify_changed(mid)
            return mid

        delay = interval
        while True:
            await asyncio.sleep(delay)
            played = self._bot_match_id is not None and await run_in_threadpool(tick) is not None
            delay = interval or (0 if played else 0.01)

    def subscribe(self, subscription: Subscription) -> dict | None:
        """Zustand und Anmeldung sind atomar: Keine Änderung geht dazwischen verloren."""
        with self._lock:
            view = self._view(subscription.match_id)
            if view is None:
                return None
            self.hub.subscribe(subscription)
            return state_json(view)


async def _raw_body(request: Request) -> bytes:
    return await request.body()


Body = Annotated[bytes, Depends(_raw_body)]


def _storage_failed(_request, _exc) -> JSONResponse:
    return JSONResponse({"detail": "storage_unavailable"}, 503)


async def _stream(websocket: WebSocket, subscription: Subscription) -> None:
    """Sendet, bis der Client trennt. Die Task-Gruppe bricht bei jedem Ende beide Tasks ab und wartet."""

    async def until_disconnect() -> None:
        try:
            while (await websocket.receive())["type"] != "websocket.disconnect":
                pass
        except RuntimeError:
            pass

    async def send_states() -> None:
        try:
            while True:
                await websocket.send_json(await subscription.queue.get())
        except (WebSocketDisconnect, RuntimeError):
            pass

    async with anyio.create_task_group() as group:

        async def first_ends(work) -> None:
            await work()
            group.cancel_scope.cancel()

        group.start_soon(first_ends, until_disconnect)
        group.start_soon(first_ends, send_states)


def create_app(
    settings: Settings,
    clock: Callable[[], float] = time.time,
    live_spawn: Callable | None = None,
    *,
    shutdown: Shutdown | None = None,
    backup_clock: Callable[[], float] = time.time,
    backup_interval: float = CHECK_INTERVAL_S,
) -> FastAPI:
    settings = replace(settings, data_dir=settings.data_dir.resolve())
    data_dir_lock = lock_data_dir(settings.data_dir)
    try:
        store = EventStore(settings.data_dir / _DB_FILE)
        try:
            backups = Backups(settings, backup_clock)
            return _create_app(settings, clock, live_spawn, store, data_dir_lock, shutdown, backups, backup_interval)
        except BaseException:
            store.close()
            raise
    except BaseException:
        data_dir_lock.close()
        raise


def _create_app(settings: Settings, clock: Callable[[], float], live_spawn: Callable | None,
                store: EventStore, data_dir_lock: BinaryIO, shutdown: Shutdown | None,
                backups: Backups, backup_interval: float) -> FastAPI:
    camera_assignment = camera_assignment_path(settings.live_worker)
    captures_available = camera_assignment is not None
    exports = Exports(store, clock, settings.data_dir / "reports", settings.data_dir / EXPORT_DIR,
                      camera_assignment=camera_assignment)
    matches = Matches(store, Hub(), clock, exports)
    server_start_id = secrets.token_hex(16)  # eigene Quelle: uuid4 bleibt für Partie-IDs reproduzierbar
    confirmations = Confirmations(store, clock, lambda match_id: exports.request(match_id, report_changed=False))
    data_root = settings.data_root or Path(os.environ.get("LOCALDARTS_DATA_DIR") or settings.backup_root)
    feedback = FeedbackStore(data_root, installed_app_version())

    def capture_mode(match_id: str, visit_id: str, previous: str | None) -> str:
        forced = captures_available and confirmations.mode_on(match_id)
        mode = "forced_by_test_mode" if forced else previous or "off"
        try:
            reopened = False
            if previous is None:
                history = store.diagnostic_capture_history(match_id, visit_id)
                previous = history[-1]["mode"] if history else None
                reopened = bool(history) and store.last_diagnostic_capture_visit(match_id) != visit_id
                if not forced and captures_available:
                    mode = previous or ("on" if store.diagnostic_captures() else "off")
            if mode != previous or reopened:
                store.record_diagnostic_capture_binding(match_id, visit_id, mode, clock())
                exports.request(match_id)
        except _STORE_ERRORS:
            logging.getLogger("localdarts.server").exception("Aufnahmemodus für Spiel %s nicht speicherbar", match_id)
        return mode

    def live_for_match(live: dict, match_id: str | None) -> dict:
        if match_id is not None and (not live["enabled"] or live["attached_match"] == match_id):
            return live
        fields = ("enabled", "running", "ready", "standby", "reason", "cameras", "calibration",
                  "metrics", "server_metrics", "calibration_job", "previous_calibration_dir")
        return {field: live[field] for field in fields}

    def live_changed(kind: str, match_id: str | None) -> None:
        if kind == "state":
            if match_id is not None:
                matches.publish_state(match_id)
        else:
            live = bridge.status()
            if kind == "live_standby_ended":
                public_live = live_for_match(live, None)
                # Fremde Ansichten erhalten nach der Bindung keine weiteren Kamera-Updates.
                public_live["cameras"] = {}
                public_live["metrics"] = None
                matches.hub.publish(None, {"type": "live", "live": public_live}, exclude_match_id=match_id)
            elif match_id is not None or live["standby"]:
                matches.hub.publish(match_id, {"type": "live", "live": live_for_match(live, match_id)})

    bridge = LiveBridge(settings.live_worker, matches.live_session, clock, spawn=live_spawn, on_change=live_changed,
                        on_capture=confirmations.link_capture, capture_mode=capture_mode)
    # Der Kalibrierstart darf nicht zwischen Spielspeicherung und Worker-Bindung liegen.
    binding_lock = threading.Lock()

    def calibration_binding_conflict() -> JSONResponse | None:
        if bridge.calibration_in_progress():
            return JSONResponse({"detail": "calibration_in_progress",
                                 "message": "Ein Kalibrierauftrag läuft. Bitte warte, bis er abgeschlossen ist."}, 409)

    if shutdown is not None:
        shutdown.worker_cleanup = bridge.kill_worker_without_job

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        deadline = None
        try:
            exports.start()
            try:
                bridge.start()
                backups.start(backup_interval)
                async with anyio.create_task_group() as tasks:
                    tasks.start_soon(matches.drive_bots, settings.bot_interval, bridge.notify_changed)
                    try:
                        yield
                    finally:
                        tasks.cancel_scope.cancel()
            finally:
                backups.request_stop()
                deadline = shutdown.deadline if shutdown else None
                try:
                    # Worker-Ausfall noch speichern und zum Export anmelden.
                    if deadline is None:
                        await run_in_threadpool(bridge.stop)
                    else:
                        await run_in_threadpool(bridge.stop, deadline=deadline - 0.40)
                finally:
                    timeout = EXPORT_DRAIN_TIMEOUT_S
                    if deadline is not None:
                        timeout = max(0, min(timeout, deadline - time.monotonic() - 0.25))
                    drained = await run_in_threadpool(exports.stop, timeout)
                    if deadline is not None and not drained:
                        logging.getLogger(__name__).warning("Stoppfrist für Exporte erreicht; Neuaufbau beim Start.")
        finally:
            try:
                timeout = 1.0 if deadline is None else max(0, min(1.0, deadline - time.monotonic() - 0.25))
                await run_in_threadpool(backups.join, timeout)
            finally:
                try:
                    store.close()
                finally:
                    exports.after_exit(lambda: backups.after_exit(data_dir_lock.close))

    app = FastAPI(
        telemetry=_TELEMETRY_OFF,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.matches = matches
    app.state.live = bridge
    app.state.confirmations = confirmations
    app.add_middleware(SecurityMiddleware, settings=settings)
    for error in _STORE_ERRORS:
        app.add_exception_handler(error, _storage_failed)

    @app.exception_handler(ProfileError)
    async def profile_failed(_request, exc: ProfileError) -> JSONResponse:
        reason = str(exc)
        if isinstance(exc, ProfileSlotError):
            return JSONResponse({"detail": reason, "slot": exc.slot, "reason": exc.reason}, 409)
        return JSONResponse({"detail": reason}, 404 if reason == "profile_not_found" else 409)

    @app.exception_handler(InvalidProfile)
    async def invalid_profile(_request, _exc) -> JSONResponse:
        return JSONResponse({"detail": "invalid_request"}, 422)

    @app.exception_handler(EmptyGuestName)
    async def empty_guest_name(_request, exc: EmptyGuestName) -> JSONResponse:
        return JSONResponse({"detail": "empty_guest_name", "slot": exc.slot}, 422)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "write_failed": matches.write_failed(), "backup_failed": backups.failed}

    @app.get("/api/selftest")
    def selftest() -> dict:
        return {"checks": system_checks(bridge.status(), health(), data_root, backups.last_verified_at, backups.clock())}

    @app.post("/api/feedback", status_code=201)
    def post_feedback(body: Body) -> dict:
        return {"id": feedback.append(_parse_body(Feedback, body))}

    @app.get("/api/feedback")
    def get_feedback() -> dict:
        return feedback.listing()

    @app.post("/api/shutdown")
    async def request_shutdown() -> JSONResponse:
        if shutdown is None:
            raise HTTPException(503, "shutdown_unavailable")
        # Starlette runs the background task after sending the complete response.
        return JSONResponse({"status": "shutting_down"}, background=BackgroundTask(shutdown.request))

    @app.get("/api/settings/diagnostic-captures")
    def get_diagnostic_capture_setting() -> dict:
        return {"diagnostic_captures": store.diagnostic_captures(), "available": captures_available}

    @app.put("/api/settings/diagnostic-captures")
    def put_diagnostic_capture_setting(body: Body) -> dict:
        enabled = _parse_body(DiagnosticCaptureSetting, body).diagnostic_captures
        if enabled and not captures_available:
            raise HTTPException(409, "capture_directory_unavailable")
        store.set_diagnostic_captures(enabled)
        return {"diagnostic_captures": enabled, "available": captures_available}

    @app.get("/api/backups")
    def backups_status() -> dict:
        return {"generations": backups.listing(), "restore_command": backups.restore_command()}

    @app.post("/api/backups/now", status_code=201)
    def backup_now() -> JSONResponse:
        # F1: löst die bestehende Sicherungslogik aus (Backups.run_now); Antworten ohne Pfade.
        try:
            result = backups.run_now()
        except BackupBusy:
            return JSONResponse({"detail": "backup_running",
                                 "message": "Eine Sicherung läuft bereits. Bitte kurz warten."}, 409)
        except storage_backup.BackupCancelled:
            return JSONResponse({"detail": "backup_cancelled", "message": "LocalDarts wird beendet."}, 503)
        except storage_backup.BackupError as exc:
            if str(exc).startswith("Zu wenig freier Platz"):
                return JSONResponse({"detail": "backup_no_space",
                                     "message": "Zu wenig freier Speicherplatz für eine Sicherung."}, 507)
            return JSONResponse({"detail": "backup_failed",
                                 "message": "Sicherung fehlgeschlagen. Details im Serverprotokoll."}, 503)
        except Exception:  # noqa: BLE001 – Fehler ist protokolliert und in /api/health sichtbar
            return JSONResponse({"detail": "backup_failed",
                                 "message": "Sicherung fehlgeschlagen. Details im Serverprotokoll."}, 503)
        return JSONResponse({"name": result.path.name, "reason": "manual", "status": "verified",
                             "created_at": result.created_at.isoformat()}, 201)

    @app.get("/api/backups/network")
    def network_backup_status() -> dict:
        return backups.network_status()

    @app.post("/api/backups/network", status_code=202)
    def backup_to_network() -> JSONResponse:
        try:
            backups.start_network()
        except BackupBusy:
            return JSONResponse({"detail": "backup_running",
                                 "message": "Eine Netzsicherung läuft bereits. Bitte kurz warten."}, 409)
        except Exception:
            return JSONResponse({"detail": "network_backup_failed",
                                 "message": "Netzsicherung konnte nicht gestartet werden."}, 503)
        return JSONResponse({"status": "running"}, 202)

    @app.get("/api/matches")
    def list_matches(unfinished: bool = False) -> dict:
        if unfinished:
            open_matches = store.load_unfinished_matches()
            return {"matches": [
                {"match_id": view.match_id,
                 "players": list(view.scores) if view.teams is None else
                 [player for team in view.teams for player in team["players"]],
                 "status": view.status.name}
                for view in (match.state() for match in open_matches.values() if match is not None)
            ]}
        return {"matches": to_json(store.list_matches())}

    @app.get("/api/modes")
    def game_modes() -> dict:
        return {"default": DEFAULT_MODE, "modes": [spec.describe() for spec in all_modes()],
                "legacy_modes": [bingo.LEGACY_SPEC.describe()]}

    @app.get("/api/match-setup")
    def match_setup() -> JSONResponse:
        return JSONResponse({"server_start_id": server_start_id, "last_config": matches.last_setup()},
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/match-setup/last")
    def last_match_config() -> JSONResponse:
        config = matches.last_setup()
        if config is None:
            return JSONResponse({"detail": "match_not_found"}, 404, headers={"Cache-Control": "no-store"})
        return JSONResponse(config, headers={"Cache-Control": "no-store"})

    @app.get("/api/profiles")
    def list_profiles(include_archived: bool = False) -> dict:
        return {
            "profiles": store.list_profiles(include_archived=include_archived),
            "avatars": [{"key": key, "label": label, "icon": icon} for key, label, icon in AVATARS],
        }

    @app.post("/api/profiles", status_code=201)
    def create_profile(body: Body) -> dict:
        profile = _parse_body(NewProfile, body)
        return store.create_profile(profile.model_dump(mode="json"), clock())

    @app.patch("/api/profiles/{profile_id}")
    def update_profile(profile_id: str, body: Body) -> dict:
        patch = _parse_body(ProfilePatch, body)
        return store.update_profile(profile_id, patch.model_dump(mode="json", exclude_unset=True), clock())

    @app.delete("/api/profiles/{profile_id}", status_code=204)
    def delete_profile(profile_id: str, body: Body) -> Response:
        if body:
            _parse_body(DeleteProfile, body)
        store.delete_profile(profile_id, clock())
        return Response(status_code=204)

    def statistics_filter(mode: str, from_: str, to: str, period: str) -> tuple[float, float]:
        try:
            if mode != "all":
                mode_for(mode)
            if period != "all":
                if from_ or to:
                    raise ValueError("period und from/to schliessen sich aus")
                return period_bounds(period, clock())
            lower, upper = time_bound(from_), time_bound(to, end=True)
            if lower >= upper:
                raise ValueError("Leerer Zeitraum")
        except ValueError:
            raise HTTPException(422, "invalid_statistics_filter") from None
        return lower, upper

    x01_history = X01History(store)
    milestone_history = MilestoneHistory(store)

    @app.get("/api/profiles/{profile_id}/milestones")
    def get_profile_milestones(profile_id: str) -> dict:
        with store.read_snapshot() as reader:
            reader.profile_prefs(profile_id)
        return milestone_history.profiles([profile_id])[profile_id]

    @app.get("/api/matches/{match_id}/milestones")
    def get_match_milestones(match_id: str) -> dict:
        matches.view(match_id)
        return milestone_history.live(match_id)

    @app.get("/api/profiles/{profile_id}/dartsets")
    def get_dartsets(profile_id: str) -> JSONResponse:
        return JSONResponse({"names": dartset_names(store, profile_id)}, headers={"Cache-Control": "no-store"})

    @app.get("/api/profiles/{profile_id}/spread")
    def get_profile_spread(profile_id: str, period: str = "all",
                           match_ids: list[str] | None = Query(None)) -> JSONResponse:
        lower, upper = statistics_filter("all", "", "", period)
        data = profile_spread(store, profile_id, period, lower, upper, match_ids)
        if match_ids and set(match_ids).difference(s["match_id"] for s in data["sessions"]):
            raise HTTPException(422, "invalid_spread_selection")
        return JSONResponse(data, headers={"Cache-Control": "no-store"})

    @app.get("/api/matches/{match_id}/spread")
    def get_match_spread(match_id: str) -> JSONResponse:
        if store.match_id_ignoring_case(match_id) != match_id:
            raise HTTPException(404, "match_not_found")
        with store.read_snapshot() as reader:
            events = reader.load_events(match_id)
            dartsets = reader.dartsets(match_id)
        if events[0].data.get("rules_version") != SPREAD_MODE.rules_version:
            raise HTTPException(422, "invalid_spread_mode")
        return JSONResponse(match_spread(events, dartsets), headers={"Cache-Control": "no-store"})

    @app.post("/api/matches/{match_id}/dartset")
    def save_dartset(match_id: str, body: Body) -> dict:
        entry = _parse_body(Dartset, body)
        if store.match_id_ignoring_case(match_id) != match_id:
            raise HTTPException(404, "match_not_found")
        config = matches.config(match_id)
        if config["rules_version"] != SPREAD_MODE.rules_version or entry.player not in config["players"]:
            raise _invalid()
        store.add_annotation(match_id, annotation_id=f"dartset:{uuid4().hex}", kind="dartset", key=entry.player,
                             at=clock(), data={"name": entry.name})
        exports.request(match_id)
        return {"name": entry.name}

    @app.get("/api/profiles/{profile_id}/stats")
    def get_profile_stats(profile_id: str, mode: str = "all", from_: str = Query("", alias="from"),
                          to: str = "", period: str = "all") -> dict:
        lower, upper = statistics_filter(mode, from_, to, period)
        result = profile_statistics(store, profile_id, mode, lower, upper)
        if mode in ("all", DEFAULT_MODE):
            result["elo"] = x01_history.ratings([profile_id], history=True)[profile_id]
        return result

    @app.get("/api/stats/handicap-averages")
    def get_handicap_averages(profiles: str = "") -> dict:
        ids = profiles.split(",") if profiles else []
        if not 2 <= len(ids) <= MAX_PLAYERS or len(set(ids)) != len(ids) or not all(map(is_profile_id, ids)):
            raise HTTPException(422, "invalid_statistics_filter")
        return x01_history.recent_averages(ids)

    @app.get("/api/stats/compare")
    def get_stats_compare(profiles: str = "", mode: str = "all", from_: str = Query("", alias="from"),
                          to: str = "", period: str = "all") -> dict:
        ids = profiles.split(",") if profiles else []
        if not 2 <= len(ids) <= MAX_COMPARE or len(set(ids)) != len(ids) or not all(map(is_profile_id, ids)):
            raise HTTPException(422, "invalid_statistics_filter")
        lower, upper = statistics_filter(mode, from_, to, period)
        result = compare_statistics(store, ids, mode, lower, upper)
        if mode in ("all", DEFAULT_MODE):
            ratings = x01_history.ratings(ids)
            for profile in result["profiles"]:
                profile["elo"] = ratings[profile["profile_id"]]
        return result

    @app.get("/api/stats/h2h")
    def get_stats_h2h(a: str, b: str, mode: str = "all", from_: str = Query("", alias="from"),
                      to: str = "", period: str = "all", limit: int = Query(10, ge=1, le=H2H_LIMIT_MAX)) -> dict:
        if a == b or not is_profile_id(a) or not is_profile_id(b):
            raise HTTPException(422, "invalid_statistics_filter")
        lower, upper = statistics_filter(mode, from_, to, period)
        result = head_to_head(store, a, b, mode, lower, upper, limit)
        if mode in ("all", DEFAULT_MODE):
            ratings = x01_history.ratings([a, b])
            result["a"]["elo"], result["b"]["elo"] = ratings[a], ratings[b]
        return result

    def start_bound_match(create: Callable[[], MatchView | JSONResponse]) -> JSONResponse:
        with binding_lock:
            if conflict := calibration_binding_conflict():
                return conflict
            result = create()
            if isinstance(result, JSONResponse):
                return result
            bridge.start()
            bridge.attach(result.match_id)
        return JSONResponse(state_json(result), 201)

    @app.get("/api/tournament-templates")
    def list_tournament_templates() -> dict:
        return {"templates": template_list(store)}

    @app.post("/api/tournament-templates", status_code=201)
    def create_tournament_template(body: Body) -> dict:
        template = _parse_body(TournamentTemplate, body)
        with store.lock:
            return save_template(store, template)

    @app.get("/api/tournament-templates/{template_id}")
    def get_tournament_template(template_id: str) -> dict:
        return {"id": template_id, **load_template(store, template_id).data()}

    @app.patch("/api/tournament-templates/{template_id}")
    def rename_tournament_template(template_id: str, body: Body) -> dict:
        name = _parse_body(TemplateName, body).name
        with store.lock:
            template = load_template(store, template_id)
            return save_template(store, template.model_copy(update={"name": name}), template_id)

    @app.delete("/api/tournament-templates/{template_id}", status_code=204)
    def delete_tournament_template(template_id: str) -> Response:
        if not store.delete_tournament_template(template_id):
            raise HTTPException(404, "tournament_template_not_found")
        return Response(status_code=204)

    @app.get("/api/tournaments")
    def list_tournaments(hidden: bool = False) -> dict:
        with store.lock:
            visible_ids = store.tournament_ids(include_hidden=False)
            visible = set(visible_ids)
            ids = store.tournament_ids() if hidden else visible_ids
            return {
                "modes": [mode_for(version).describe() for version in TOURNAMENT_MODES],
                "tournaments": [
                    {**tournament_overview(store, tournament_id), "hidden": tournament_id not in visible}
                    for tournament_id in ids
                ],
            }

    @app.post("/api/tournaments", status_code=201)
    def create_tournament(body: Body) -> dict:
        parsed = _parse_body(NewTournament, body)
        with store.lock:
            phases = parsed.phase_data(create=True)
            rules = parsed.rule_data() if phases is None else phases[0]["rules"]
            slots = parsed.slots()
            averages = {}
            if parsed.seeding == "profile_average":
                active_profiles = {profile["profile_id"] for profile in store.list_profiles()}
                for _, _, profile_id in slots:
                    if profile_id in active_profiles and profile_id not in averages:
                        stats = profile_statistics(store, profile_id, DEFAULT_MODE, float("-inf"), float("inf"))
                        averages[profile_id] = stats["average"]
            try:
                tournament_id = store.create_tournament(
                    slots, rules, parsed.random_seed(), clock(), start_scores=parsed.start_scores_by_slot(),
                    phases=phases, seeding=parsed.seeding, averages=averages,
                )
            except DuplicatePlayers:
                raise HTTPException(422, "duplicate_players") from None
            return tournament_overview(store, tournament_id)

    @app.get("/api/tournaments/by-match/{match_id}")
    def tournament_for_match(match_id: str) -> dict:
        return {"tournament_id": store.tournament_for_match(match_id)}

    @app.get("/api/tournaments/{tournament_id}")
    def get_tournament(tournament_id: str) -> dict:
        with store.lock:
            return tournament_overview(store, tournament_id)

    @app.post("/api/tournaments/{tournament_id}/start")
    def start_tournament_match(tournament_id: str, body: Body) -> JSONResponse:
        parsed = _parse_body(StartTournamentMatch, body)
        return start_bound_match(lambda: matches.start_tournament(tournament_id, parsed))

    @app.post("/api/tournaments/{tournament_id}/starter-bull-off")
    def start_tournament_starter_bull_off(tournament_id: str, body: Body) -> JSONResponse:
        parsed = _parse_body(StartPairing, body)
        return start_bound_match(lambda: matches.start_tournament(tournament_id, parsed, starter_bull=True))

    @app.post("/api/tournaments/{tournament_id}/bull-off")
    def start_tournament_bull_off(tournament_id: str, body: Body) -> JSONResponse:
        parsed = _parse_body(StartPairing, body)
        return start_bound_match(lambda: matches.start_tournament(tournament_id, parsed, tiebreak=True))

    @app.post("/api/tournaments/{tournament_id}/abort")
    def abort_tournament(tournament_id: str, body: Body) -> dict:
        if body:
            _parse_body(AbortTournament, body)
        with store.lock:
            bracket = tournament_overview(store, tournament_id)
            if bracket["status"] == "finished":
                raise HTTPException(409, "tournament_finished")
            if bracket["status"] != "aborted":
                store.abort_tournament(tournament_id)
            return tournament_overview(store, tournament_id)

    @app.post("/api/tournaments/{tournament_id}/hide", status_code=204)
    def hide_tournament(tournament_id: str, body: Body) -> Response:
        if body:
            _parse_body(HideTournament, body)
        with store.lock:
            bracket = tournament_overview(store, tournament_id)
            if bracket["status"] not in ("aborted", "finished"):
                raise HTTPException(409, "tournament_active")
            store.hide_tournament(tournament_id)
        return Response(status_code=204)

    @app.post("/api/tournaments/{tournament_id}/unhide", status_code=204)
    def unhide_tournament(tournament_id: str, body: Body) -> Response:
        if body:
            _parse_body(HideTournament, body)
        with store.lock:
            if store.tournament_setup(tournament_id) is None:
                raise HTTPException(404, "tournament_not_found")
            store.unhide_tournament(tournament_id)
        return Response(status_code=204)

    @app.post("/api/tournaments/{tournament_id}/withdraw")
    def withdraw_tournament_participant(tournament_id: str, body: Body) -> dict:
        seed = _parse_body(WithdrawParticipant, body).seed
        with store.lock:
            bracket = tournament_overview(store, tournament_id)
            if not 1 <= seed <= len(bracket["participants"]):
                raise HTTPException(422, "invalid_request")
            if seed in bracket.get("withdrawn", ()):
                return bracket
            if seed not in bracket.get("withdrawable", ()):
                raise HTTPException(409, "tournament_withdrawal_unavailable")
            store.withdraw_tournament_participant(tournament_id, seed)
            return tournament_overview(store, tournament_id)

    @app.post("/api/matches")
    def create_match(body: Body) -> JSONResponse:
        parsed = _parse_body(NewMatch, body)
        return start_bound_match(lambda: matches.create(parsed))

    @app.post("/api/matches/{match_id}/rematch")
    def create_rematch(match_id: str) -> JSONResponse:
        return start_bound_match(lambda: matches.rematch(match_id))

    @app.get("/api/matches/{match_id}")
    def get_match(match_id: str, include_session: bool = False) -> dict:
        return matches.result_state(match_id) if include_session else state_json(matches.view(match_id))

    @app.get("/api/matches/{match_id}/config")
    def match_config(match_id: str) -> dict:
        return matches.config(match_id)

    @app.get("/api/matches/{match_id}/report")
    def match_report(match_id: str) -> JSONResponse:
        report = matches.report(match_id)
        return JSONResponse(report, headers={"Content-Disposition": f'attachment; filename="{report_filename(report["match_id"])}"',
                                             "Cache-Control": "no-store"})

    @app.get("/api/matches/{match_id}/export-status")
    def match_export_status(match_id: str) -> JSONResponse:
        status = exports.status(match_id)
        if status["report"] is None:
            matches.view(match_id)
        return JSONResponse(status, headers={"Cache-Control": "no-store"})

    @app.get("/api/matches/{match_id}/stats")
    def match_stats(match_id: str) -> dict:
        return matches.statistics(match_id)

    @app.get("/api/matches/{match_id}/stats.csv")
    def match_stats_csv(match_id: str) -> Response:
        contents = matches.statistics_csv(match_id)
        name = report_filename(match_id).removesuffix(".json") + "-statistik.csv"
        return Response(contents, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    def confirmation_busy() -> JSONResponse:
        return JSONResponse({"status": "busy"}, 503, headers={"Retry-After": "1", "Cache-Control": "no-store"})

    @app.get("/api/matches/{match_id}/confirmation")
    def get_confirmation(match_id: str) -> JSONResponse:
        try:
            with confirmations.read_slot():
                document, version = confirmations.versioned(match_id)
        except ConfirmationBusy:
            return confirmation_busy()
        except ConfirmationError as exc:
            raise HTTPException(404 if exc.not_found else 409, exc.reason) from None
        filename = report_filename(match_id).removesuffix(".json") + "-bestaetigung.json"
        return JSONResponse(document, headers={"Content-Disposition": f'attachment; filename="{filename}"',
                                               CONFIRMATION_VERSION: version, "Cache-Control": "no-store"})

    @app.get("/api/matches/{match_id}/confirmation/version")
    def get_confirmation_version(match_id: str) -> JSONResponse:
        """PK-19a, Runde 4: billige Abfrage, ob sich das Bestätigungsdokument geändert hat (Invariante I-A)."""
        try:
            with confirmations.read_slot():
                version = confirmations.version(match_id)
        except ConfirmationBusy:
            return confirmation_busy()
        except ConfirmationError as exc:
            raise HTTPException(404 if exc.not_found else 409, exc.reason) from None
        return JSONResponse({"version": version}, headers={"Cache-Control": "no-store"})

    @app.post("/api/matches/{match_id}/confirmation")
    def post_confirmation(match_id: str, body: Body) -> JSONResponse:
        try:
            parsed = ANNOTATION.validate_json(body)
        except ValidationError:
            raise _invalid() from None
        mode_change = (captures_available and parsed.type == "meta"
                       and "confirmation_mode" in parsed.model_fields_set)
        try:
            # Testmodus und Capture-Flag vor dem nächsten Spielkommando gemeinsam übernehmen.
            with matches._lock if mode_change else nullcontext():
                status, document, version = confirmations.apply(match_id, parsed)
                if mode_change:
                    bridge.notify_changed(match_id, refresh_captures=True)
        except ConfirmationError as exc:
            if exc.not_found:
                raise HTTPException(404, exc.reason) from None
            return JSONResponse({"status": "REJECTED", "reason": exc.reason},
                                400 if exc.reason == "bouncer_nur_miss" else 409)
        export_status = exports.status(match_id)["confirmation"]
        result = {"status": status, "confirmation": document, "export_saved": export_status == "saved",
                  "export_status": export_status}
        headers = {"Cache-Control": "no-store"}
        if version is None:  # gespeichert, Ableitung gescheitert: die Oberfläche lädt nach
            result["notice"] = "gespeichert_anzeige_wird_nachgeladen"
        else:
            headers[CONFIRMATION_VERSION] = version
        return JSONResponse(result, headers=headers)

    @app.post("/api/matches/{match_id}/end-test")
    def end_test(match_id: str) -> dict:
        if matches.view(match_id).status not in _ENDED:
            raise HTTPException(409, "match_still_running")
        if not bridge.detach(match_id):
            raise HTTPException(409, "different_match_attached")
        return {"status": "stopped", "live": bridge.status()}

    @app.post("/api/matches/{match_id}/commands")
    def post_command(match_id: str, body: Body) -> JSONResponse:
        try:
            parsed = COMMAND.validate_json(body)
        except ValidationError:
            raise _invalid() from None
        if isinstance(parsed, CorrectDartBody):
            with binding_lock, matches._lock:
                was_finished = matches.view(match_id).status is MatchStatus.BEENDET
                conflict = calibration_binding_conflict() if was_finished else None
                response = matches.command(match_id, parsed, binding_conflict=conflict)
                if was_finished and response.status_code == 200 and matches.view(match_id).status not in _ENDED:
                    bridge.start()
                    bridge.attach(match_id)
        else:
            response = matches.command(match_id, parsed)
        bridge.notify_changed(match_id)
        return response

    @app.post("/api/matches/{match_id}/resume")
    def resume_match(match_id: str) -> JSONResponse:
        with binding_lock:
            if conflict := calibration_binding_conflict():
                return conflict
            response = matches.resume(match_id)
            if response.status_code == 200:
                bridge.start()
                bridge.attach(match_id)
        return response

    @app.get("/api/live")
    def live_status() -> dict:
        return bridge.status()

    @app.get("/api/live/snapshot")
    def live_snapshot() -> dict:
        return bridge.snapshot()

    @app.get("/api/calibration/overlay")
    def calibration_overlay(directory: str, camera: str) -> Response:
        missing = HTTPException(404, "Board-Raster nicht verfügbar.")
        live = bridge.status()
        active = live["calibration"]
        candidate = live["calibration_job"] or {}
        is_active = isinstance(active, dict) and directory == active.get("dir")
        if is_active:
            selected = active
        elif candidate.get("state") in ("done", "failed") and directory == candidate.get("dir"):
            selected = candidate
        else:
            raise missing
        cameras = selected.get("cameras")
        info = cameras.get(camera) if isinstance(cameras, dict) else None
        folder = info.get("overlay_dir") if isinstance(info, dict) else None
        try:
            CalibrationActivateRequest(dir=directory)
            CalibrationActivateRequest(dir=folder)
            pointer = worker_path(settings.live_worker, "--calibration-pointer")
            root = pointer.parent if pointer is not None else settings.backup_root / "calibration"
            fallback = worker_path(settings.live_worker, "--calibration-dir") or settings.active_calibration
            if is_active and fallback.name == directory and (pointer is None or not pointer.is_file()):
                root = fallback.parent
            path = root.resolve() / directory / folder / "overlay.png"
            if path.resolve() == path and path.is_file():
                return Response(path.read_bytes(), media_type="image/png")
        except (ValidationError, OSError, RuntimeError):
            pass
        raise missing

    @app.post("/api/calibration/capture")
    def calibration_capture(body: Body) -> JSONResponse:
        try:
            parsed = CalibrationCaptureRequest.model_validate_json(body)
        except ValidationError:
            raise HTTPException(400, "Bitte bestätigen, dass das Board leer ist.") from None
        if not parsed.confirm_board_empty:
            raise HTTPException(400, "Bitte bestätigen, dass das Board leer ist.")
        try:
            with binding_lock:
                result = bridge.calibrate()
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        return JSONResponse(result, 202)

    @app.post("/api/calibration/activate")
    def calibration_activate(body: Body) -> JSONResponse:
        parsed = _parse_body(CalibrationActivateRequest, body)
        try:
            with binding_lock:
                result = bridge.activate_calibration(parsed.dir)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        return JSONResponse(result, 202)

    @app.post("/api/matches/{match_id}/reference-recapture")
    def reference_recapture(match_id: str, body: Body) -> JSONResponse:
        try:
            parsed = ReferenceRecaptureRequest.model_validate_json(body)
        except ValidationError:
            raise _invalid() from None
        matches.view(match_id)
        try:
            result = bridge.reference_recapture(match_id, confirmed=parsed.confirmed,
                                                base_revision=parsed.base_revision,
                                                request_id=parsed.request_id,
                                                reference_context_id=parsed.reference_context_id)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        return JSONResponse(result, 202)

    @app.websocket("/ws/matches/{match_id}")
    async def watch_match(websocket: WebSocket, match_id: str) -> None:
        # Vor dem Worker angelegt, damit `finally` die Anmeldung auch bei Abbruch sicher erreicht.
        subscription = Subscription(match_id, asyncio.get_running_loop())
        try:
            try:
                state = await run_in_threadpool(matches.subscribe, subscription)
            except _STORE_ERRORS:
                await websocket.close(code=1011)
                return
            if state is None:
                await websocket.close(code=1008)
                return
            await websocket.accept()
            await websocket.send_json({"type": "state", "state": state,
                                       "report": exports.report_status(match_id)})
            await websocket.send_json({"type": "live", "live": live_for_match(bridge.status(), match_id)})
            await _stream(websocket, subscription)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            matches.hub.unsubscribe(subscription)

    @app.get("/")
    @app.get("/neu")
    def index_new() -> FileResponse:
        return FileResponse(STATIC_DIR / "neu" / "index.html")

    @app.get("/alt")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


class _ConsoleServer(uvicorn.Server):
    @contextmanager
    def capture_signals(self):
        # The CLI handles console events and owns the exit code and process deadline.
        yield


def run(settings: Settings, *, log_config: dict | None = uvicorn.config.LOGGING_CONFIG,
        shutdown: Shutdown | None = None) -> None:
    if shutdown is not None and settings.live_worker:
        shutdown.contain_worker_startup()
    config = uvicorn.Config(
        create_app(settings, shutdown=shutdown),
        host=settings.host,
        port=settings.port,
        access_log=False,
        log_config=log_config,
        reload=False,
        workers=1,
        server_header=False,
        ws_max_size=settings.max_body_bytes,
        timeout_graceful_shutdown=0.2 if shutdown else None,
    )
    server = uvicorn.Server(config) if shutdown is None else _ConsoleServer(config)
    if shutdown is not None:
        shutdown.bind(server)
    server.run()
