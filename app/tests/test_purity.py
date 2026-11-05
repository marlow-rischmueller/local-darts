"""Kein I/O, keine Uhr, kein Zufall, keine Abhängigkeiten (Schnittstelle PK-01, PURE-*)."""

import ast
import builtins
import os
import random
import socket
import sys
import time
import uuid
from pathlib import Path

import pytest

from helpers import GameDriver, config, rich_config, rich_scenario
from localdarts.game.commands import ManualNext, RecordDart, Source
from localdarts.game.dart import parse_segment
from localdarts.game.match import Match

GAME_DIR = Path(__file__).resolve().parents[1] / "src" / "localdarts" / "game"
FORBIDDEN_MODULES = {
    "asyncio",
    "datetime",
    "http",
    "io",
    "logging",
    "multiprocessing",
    "os",
    "pathlib",
    "random",
    "secrets",
    "shutil",
    "socket",
    "sqlite3",
    "ssl",
    "subprocess",
    "tempfile",
    "threading",
    "time",
    "urllib",
    "uuid",
}
FORBIDDEN_CALLS = {"open", "print", "input", "exec", "eval", "__import__"}


def source_files() -> list[Path]:
    return sorted(GAME_DIR.glob("**/*.py"))


def imported_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_pure_01_contract_modules_exist():
    """PURE-01: Die Schnittstelle nennt dart, config, state, commands und match."""
    names = {path.stem for path in source_files()}
    assert {"dart", "config", "state", "commands", "match"} <= names


def test_pure_02_imports_are_stdlib_only_and_without_io():
    """PURE-02: Nur Standardbibliothek, nichts aus I/O, Uhr oder Zufall."""
    for path in source_files():
        roots = imported_roots(ast.parse(path.read_text(encoding="utf-8")))
        foreign = {
            root
            for root in roots
            if root not in sys.stdlib_module_names and root != "localdarts"
        }
        assert not foreign, f"{path.name}: Fremdabhängigkeit {sorted(foreign)}"
        forbidden = roots & FORBIDDEN_MODULES
        assert not forbidden, f"{path.name}: verbotene Module {sorted(forbidden)}"


def test_pure_03_no_io_builtins_are_called():
    """PURE-03: Keine I/O- oder Ausführungs-Builtins."""
    for path in source_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        called = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        forbidden = called & FORBIDDEN_CALLS
        assert not forbidden, f"{path.name}: verbotene Aufrufe {sorted(forbidden)}"


def test_pure_04_game_runs_with_io_clock_and_randomness_disabled(monkeypatch):
    """PURE-04: Ein vollständiges Szenario läuft, ohne Datei, Uhr, Zufall oder Netz zu berühren."""

    def forbidden(*_args, **_kwargs):
        raise AssertionError("Spielkern darf keine Uhr, kein I/O und keinen Zufall nutzen")

    game = GameDriver(rich_config())
    with monkeypatch.context() as patched:
        for target, name in (
            (builtins, "open"),
            (builtins, "print"),
            (time, "time"),
            (time, "time_ns"),
            (time, "monotonic"),
            (time, "perf_counter"),
            (random, "random"),
            (random, "randint"),
            (random, "getrandbits"),
            (uuid, "uuid4"),
            (os, "urandom"),
            (socket, "socket"),
        ):
            patched.setattr(target, name, forbidden)
        rich_scenario(game)


def test_pure_05_command_time_is_the_only_time():
    """PURE-05: Eventzeiten stammen aus dem Kommando, nicht aus einer Uhr."""
    game = GameDriver(rich_config())
    command = game.record_command("S20")
    outcome = game.send(command)
    assert {event.at for event in outcome.events} == {command.at}


@pytest.mark.parametrize("scale", [1.0, 1000.0])
def test_pure_06_result_does_not_depend_on_time_values(scale):
    """PURE-06: Die gelieferte Zeit beeinflusst keine Spiellogik."""
    match = Match.start(config(("A", "B")), 1.0 * scale)
    visit = match.state().current_visit_id
    match.handle(
        RecordDart(
            command_id="c1",
            at=2.0 * scale,
            visit_id=visit,
            segment=parse_segment("S20"),
            source=Source.MANUELL,
        )
    )
    match.handle(ManualNext(command_id="c2", at=3.0 * scale, visit_id=visit))
    view = match.state()
    assert view.scores == {"A": 481, "B": 501}
    assert view.current_player == "B"
