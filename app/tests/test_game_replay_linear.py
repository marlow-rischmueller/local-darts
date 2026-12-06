"""S1: vollständige MatchView nach jedem Event gegen die bisherige Wertung."""

import os
import random
import shutil
import statistics
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from helpers import GameDriver, config, plan_darts, rich_config, rich_scenario
from localdarts.game import BoardState, Match, MatchConfig, MatchStatus, OperatingMode
from localdarts.game.commands import RemoveDart, ResetDartCorrection, RestoreDart
from localdarts.game.config import START_SCORES, InRule, OutRule
from localdarts.game.modes.registry import DEFAULT_MODE
from localdarts.game.events import EventType
from localdarts.game.scoring import Scoreboard, Visit
from localdarts.game.state import GameState
from localdarts.storage import EventStore


class FullRescoreState(GameState):
    # Kopie aus state.py vor S1. Beide Faltungen benutzen dieselben Spielregeln,
    # diese Referenz übernimmt aber keinen Zwischenstand aus einem früheren Event.
    def _rescore(self, reconcile: bool = False) -> None:
        scoreboard = Scoreboard(self.config)
        for index, visit in enumerate(self.visits):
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
            self._visit_count += 1
            visit = Visit(f"v{self._visit_count:04d}", scoreboard.current_player)
            scoreboard.play(visit)
            self.visits.append(visit)


def assert_equal_replay(events, *, paths=None):
    cfg = MatchConfig.from_data(events[0].data)
    replay = GameState(cfg)
    reference = FullRescoreState(cfg)
    previous = reference.view()
    for event in events:
        replay.apply(event)
        reference.apply(event)
        expected = reference.view()
        assert replay.view() == expected, (cfg.match_id, event.seq, event.type)
        if paths is not None:
            paths.observe(event, previous, expected)
        previous = expected


def test_rich_scenario():
    with patch("localdarts.game.match.GameState", FullRescoreState):
        game = GameDriver(rich_config())
        rich_scenario(game)
    assert_equal_replay(game.match.events)


class ScenarioCollector:
    """Sammelt auch direkt oder per Replay erzeugte Matches der Spielkerntests."""

    def __init__(self):
        self.matches = []
        self.logs_checked = 0

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_protocol(self, item, nextitem):
        init = Match.__init__

        def collect(match, events):
            init(match, events)
            self.matches.append(match)

        with patch.object(Match, "__init__", collect):
            try:
                return (yield)
            finally:
                self.matches.clear()

    def pytest_runtest_teardown(self):
        # Viele Tests replayen ihre Präfixe selbst. Dieselbe Folge nur einmal prüfen.
        for events in dict.fromkeys(match.events for match in self.matches):
            assert_equal_replay(events)
            self.logs_checked += 1


def test_existing_scenarios():
    app = Path(__file__).resolve().parents[1]
    run = subprocess.run(
        [sys.executable, __file__],
        cwd=app,
        env={**os.environ, "PYTHONPATH": str(app / "src"), "PYTHONIOENCODING": "utf-8"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    print(run.stdout, end="")


def finish_leg(game, start_score, winner, rng, *, edit_checkout=False):
    """Schließt ein frisches Leg unter jeder getesteten In-/Out-Regel ab."""
    opening = rng.choice((18, 19, 20))
    darts = [f"D{opening}", *plan_darts(start_score - 2 * opening - 40), "D20"]
    for start in range(0, len(darts), 3):
        while game.view.current_player != winner:
            if rng.choice((True, False)):
                game.play("MISS")
            game.advance()
        thrown = game.throws(*darts[start : start + 3])
        if edit_checkout and thrown[-1].checkout:
            exercise_checkout_edits(game, thrown[-1].dart_id)
        game.advance()
    assert thrown[-1].checkout
    return thrown[-1].dart_id


def edit_dart(game, edit, dart_id):
    return game.send(edit(game.new_id("edit"), game._tick(), dart_id, game.view.revision))


def exercise_checkout_edits(game, dart_id):
    """Bei Rest 40 kippt derselbe Dart zwischen Checkout, offen und Bust."""
    assert game.view.provisional_checkout
    assert edit_dart(game, RemoveDart, dart_id).status == "ACCEPTED"
    assert not game.view.provisional_checkout
    assert edit_dart(game, RestoreDart, dart_id).status == "ACCEPTED"
    assert game.view.provisional_checkout

    assert game.correct(dart_id, "T20").status == "ACCEPTED"
    assert game.view.provisional_bust
    assert edit_dart(game, RemoveDart, dart_id).status == "ACCEPTED"
    assert not game.view.provisional_bust
    assert edit_dart(game, RestoreDart, dart_id).status == "ACCEPTED"
    assert game.view.provisional_bust
    assert edit_dart(game, ResetDartCorrection, dart_id).status == "ACCEPTED"
    assert game.view.provisional_checkout


def exercise_match_end(game, cfg, rng):
    winner = rng.choice(cfg.players)
    for leg in range(1, cfg.legs_to_win_set + 1):
        checkout_id = finish_leg(game, cfg.start_score, winner, rng,
                                 edit_checkout=leg == cfg.legs_to_win_set)
    assert game.view.status is MatchStatus.BEENDET
    for edit in EDITS:
        outcome = edit_dart(game, edit, checkout_id)
        assert (outcome.status, outcome.reason) == ("REJECTED", "match_finished")

    if rng.choice((True, False)):
        assert game.correct(checkout_id, "D20", position=(1.0, 2.0)).status == "ACCEPTED"
    else:
        assert game.correct(checkout_id, "MISS").status == "ACCEPTED"
        assert game.view.status is MatchStatus.LAEUFT
        assert edit_dart(game, ResetDartCorrection, checkout_id).status == "ACCEPTED"
        game.advance()
    assert game.view.status is MatchStatus.BEENDET


def exercise_old_leg(game, cfg, rng):
    """Erzeugt Setgrenzen sowie Konflikt oder Rücknahme eines alten Leg-Siegs."""
    winner = rng.choice(cfg.players)
    for _ in range(cfg.legs_to_win_set):
        checkout_id = finish_leg(game, cfg.start_score, winner, rng)
    assert game.view.set_number == 2

    keep_followup = rng.choice((True, False))
    if keep_followup:
        game.play("MISS")
    else:
        for _ in range(rng.randint(1, 3)):
            game.advance()

    assert game.correct(checkout_id, "MISS").status == "ACCEPTED"
    if keep_followup:
        assert game.view.conflict_visit_ids
    else:
        assert game.view.current_visit_id == checkout_id.rsplit("-d", 1)[0]
    assert game.correct(checkout_id, "D20").status == "ACCEPTED"
    assert not game.view.conflict_visit_ids
    if not keep_followup:
        game.advance()

    dart_id = game.play("MISS").dart_id
    assert game.correct(dart_id, "S1").status == "ACCEPTED"
    for edit in EDITS:
        assert edit_dart(game, edit, dart_id).status == "ACCEPTED"


SEGMENTS = ("MISS", "S1", "S20", "D20", "T20", "T19", "T17", "D25")
EDITS = (RemoveDart, RestoreDart, ResetDartCorrection)
EDIT_EVENTS = {EventType.DART_REMOVED, EventType.DART_RESTORED, EventType.DART_CORRECTION_RESET}
EDIT_COMMANDS = {command.__name__ for command in EDITS}


class FuzzPaths:
    def __init__(self):
        self.events = Counter()
        self.dart_legs = {}

    def observe(self, event, before, after):
        was_finished = before.status is MatchStatus.BEENDET
        if not was_finished and after.status is MatchStatus.BEENDET:
            self.events["Matchende"] += 1

        leg = (before.set_number, before.leg_number)
        if event.type == EventType.DART_RECORDED:
            self.dart_legs[event.data["dart_id"]] = leg
        elif event.type == EventType.DART_CORRECTED:
            if was_finished:
                self.events["Korrektur nach Ende"] += 1
            if self.dart_legs[event.data["dart_id"]] < leg:
                self.events["Korrektur altes Leg"] += 1
        elif event.type in EDIT_EVENTS:
            if before.provisional_checkout != after.provisional_checkout:
                self.events["Edit mit Checkout"] += 1
            if before.provisional_bust != after.provisional_bust:
                self.events["Edit mit Bust"] += 1
        elif event.type == EventType.COMMAND_REJECTED and was_finished:
            data = event.data
            if data["command"] in EDIT_COMMANDS and data["reason"] == "match_finished":
                self.events["Edit nach Ende abgelehnt"] += 1


def random_commands(game, rng):
    for _ in range(rng.randint(12, 32)):
        action = rng.randrange(10)
        view = game.view
        segment = rng.choice(SEGMENTS)
        if action < 4:
            book = game.auto if action == 0 else game.record
            book(segment, uncertain=rng.choice((True, False)))
        elif action == 4:
            game.next_player()
        elif action == 5:
            game.observe(rng.choice(list(BoardState)))
        elif action == 6:
            game.set_mode(rng.choice(list(OperatingMode)))
        elif view.darts:
            if action == 7:
                game.correct(rng.choice(view.darts).dart_id, segment, position=(1.0, -2.0))
            else:
                current = [dart for dart in view.darts if dart.visit_id == view.current_visit_id]
                if current:
                    edit_dart(game, rng.choice(EDITS), rng.choice(current).dart_id)


@pytest.mark.parametrize("batch", range(20))
def test_fuzz_replay(batch):
    matches_by_path = Counter()
    events_by_path = Counter()
    for number in range(batch * 100, (batch + 1) * 100):
        rng = random.Random(20261128 + number)
        old_leg = number % 10 == 0
        match_end = number % 10 in (1, 2)
        cfg = config(
            tuple("ABCD"[: rng.randint(1, 4)]),
            match_id=f"fuzz-{number}",
            start_score=rng.choice(START_SCORES),
            in_rule=rng.choice(list(InRule)),
            out_rule=rng.choice(list(OutRule)),
            legs_to_win_set=rng.randint(1, 2 if match_end else 3),
            sets_to_win_match=1 if match_end else rng.randint(2 if old_leg else 1, 3),
        )
        with patch("localdarts.game.match.GameState", FullRescoreState):
            game = GameDriver(cfg)
            if old_leg:
                exercise_old_leg(game, cfg, rng)
            if match_end:
                exercise_match_end(game, cfg, rng)
            random_commands(game, rng)
        paths = FuzzPaths()
        assert_equal_replay(game.match.events, paths=paths)
        matches_by_path.update(paths.events.keys())
        events_by_path.update(paths.events)

    for path, minimum in (
        ("Matchende", 20),
        ("Korrektur nach Ende", 20),
        ("Edit nach Ende abgelehnt", 20),
        ("Edit mit Checkout", 20),
        ("Edit mit Bust", 20),
        ("Korrektur altes Leg", 10),
    ):
        assert matches_by_path[path] >= minimum, (path, matches_by_path)
        print(f"Fuzz-Pfad {path}: {matches_by_path[path]} Matches, {events_by_path[path]} Events")


def test_events_on_finished_visit():
    # Auch ein direkt geliefertes Log kann auf dem letzten geschlossenen Visit
    # weiterwerten. Das Replay führt dabei keine Kommando-Ablehnungsprüfung aus.
    with patch("localdarts.game.match.GameState", FullRescoreState):
        game = GameDriver(config())
        game.win_leg("A")
    events = game.match.events
    dart = next(event for event in reversed(events) if event.type == EventType.DART_RECORDED)
    finalize = events[-1]
    late_data = dict(dart.data, dart_id=f"{dart.data['visit_id']}-d4", slot=4, segment="MISS")
    late_dart = replace(dart, seq=finalize.seq + 1, at=finalize.at + 1, command_id="late", data=late_data)
    remove = replace(late_dart, seq=late_dart.seq + 1, command_id="remove",
                     type=EventType.DART_REMOVED, data={"dart_id": dart.data["dart_id"]})
    finish_again = replace(finalize, seq=remove.seq + 1, at=remove.at + 1, command_id="finalize-again")
    assert_equal_replay((*events, late_dart, remove, finish_again))


def test_real_database_replay(tmp_path):
    data_root = os.environ.get("LOCALDARTS_LIVE501_DATA")
    if not data_root:
        pytest.skip("LOCALDARTS_LIVE501_DATA fehlt")

    # Live-Datenstamm: Server-Datenbank liegt unter app/ (tools\Start-Live501.ps1); flacher Datenstamm ebenfalls zulässig.
    root = Path(data_root)
    source = next((p for p in (root / "app" / "localdarts.db", root / "localdarts.db") if p.is_file()),
                  root / "app" / "localdarts.db")
    assert source.is_file(), f"Keine Datenbank unter {source}"
    wal = source.with_name(source.name + "-wal")

    def fingerprints():
        sizes_and_times = {}
        for path in (source, wal):
            try:
                stat = path.stat()
            except FileNotFoundError:
                if path == source:
                    raise
            else:
                sizes_and_times[path] = (stat.st_size, stat.st_mtime_ns)
        return sizes_and_times

    # Dateikopie eines ruhenden Datenstamms. SQLite öffnet nur die Kopie und
    # kann dort den WAL-Index neu aufbauen.
    before = fingerprints()
    for path in before:
        shutil.copyfile(path, tmp_path / path.name)
    assert fingerprints() == before, "Datenbank während des Kopierens geändert"

    with closing(EventStore(tmp_path / source.name, allow_in_repo=True)) as store:
        ids = store.match_ids()
        assert ids, "Datenbank enthält keine Matches"
        # Das Orakel (FullRescoreState) kennt nur X01; andere Modi (seit HW3 im Datenstamm) haben eigene Tests.
        checked = 0
        for match_id in ids:
            events = store.load_events(match_id)
            if MatchConfig.from_data(events[0].data).rules_version != DEFAULT_MODE:
                continue
            assert_equal_replay(events)
            checked += 1
        assert checked, "Datenbank enthält keine X01-Matches"


def long_log():
    game = GameDriver(config())
    game.throws("MISS", "MISS", "MISS")
    game.advance()
    started, *visit_events = game.match.events
    events = [started]
    for number in range(1, 501):
        visit_id = f"v{number:04d}"
        for template in visit_events:
            data = dict(template.data, visit_id=visit_id)
            if template.type == EventType.DART_RECORDED:
                data["dart_id"] = f"{visit_id}-d{data['slot']}"
            seq = len(events) + 1
            events.append(replace(template, seq=seq, at=float(seq), command_id=f"cmd-{seq}", data=data))
    return events


def test_replay_time_scales_linearly():
    events = long_log()
    prefixes = (events[:1000], events[:2000])
    times = ([], [])
    for _ in range(5):
        for prefix, samples in zip(prefixes, times):
            start = time.perf_counter()
            Match.replay(prefix)
            samples.append(time.perf_counter() - start)
    small, large = map(statistics.median, times)
    print(f"Replay 1000/2000 Events: {small * 1000:.2f}/{large * 1000:.2f} ms (×{large / small:.2f})")
    assert large <= 3 * small, f"1000 Events: {small:.4f}s, 2000 Events: {large:.4f}s"


if __name__ == "__main__":
    collector = ScenarioCollector()
    scenarios = [
        f"tests/test_{name}.py"
        for name in (
            "board_finalization", "checkout_hint", "command_protocol", "config", "confirmation_logic",
            "contract_shape", "corrections", "in_out_rules", "invariants", "legs_sets",
            "live501_end_to_end", "live501_report", "live501_requirements", "pause_modes", "purity",
            "replay_determinism", "stats", "stats_extended", "storage_session", "x01_cases", "x01_table",
        )
    ]
    scenarios += [
        "tests/test_backup.py::test_bkp_base_001_p_provisional_darts_corrections_config_calibration_restored",
        "tests/test_backup.py::test_sys_04_open_visit_backup_restores_exact_snapshot_and_game_continues",
        "tests/test_confirmation_api.py::test_unklar_survives_reset_of_the_correction_and_removal_restore",
        "tests/test_confirmation_api.py::test_rows_carry_a_dart_revision_that_changes_with_every_edit",
        "tests/test_server_api.py::test_three_darts_correction_next",
        "tests/test_server_api.py::test_501_to_checkout",
        "tests/test_storage_store.py::test_pk02_roundtrip_events_and_state",
        "tests/test_storage_store.py::test_pk02_unfinished_matches_lists_only_running",
    ]
    status = pytest.main(["-q", *scenarios], plugins=[collector])
    assert collector.logs_checked, "Keine Spielkern-Logs gesammelt"
    print(f"{collector.logs_checked} Szenario-Logs gegen die Referenz geprüft")
    sys.exit(status)
