"""Abweichungen aus dem aktuellen Ereignisstand der Streuungsvermessungen."""

from math import isfinite

from localdarts.game import Source
from localdarts.game.modes.base import DartView
from localdarts.game.modes.streuung import SPEC, target_of
from localdarts.game.stats import replay_with_timing


def exclusion(dart: DartView) -> str | None:
    """Höchstens ein Ausschlussgrund je Dart. Entwertung und Unsicherheit spielen keine Rolle."""
    if dart.source is Source.BOT:
        return "bot"
    if dart.source is not Source.AUTOMATISCH:
        return "manual"
    if dart.removed:
        return "removed"
    if dart.corrected:
        return "corrected"
    if not dart.position or len(dart.position) < 2 or not all(isfinite(v) for v in dart.position[:2]):
        return "no_position"
    return None


def _empty() -> dict:
    return {"used": 0, "excluded": {"bot": 0, "manual": 0, "corrected": 0, "removed": 0, "no_position": 0},
            "deviations": []}


def _collect(game, results):
    for index, visit in enumerate(game.visits):
        if visit.player not in results or not visit.darts:
            continue
        target = target_of(game.config, index)
        result = results[visit.player]
        for dart in visit.darts:
            reason = exclusion(dart)
            if reason:
                result["excluded"][reason] += 1
            else:
                x, y = dart.position[:2]
                result["deviations"].append({"dx": x - target.x, "dy": y - target.y})
                result["used"] += 1


def match_spread(events, dartsets) -> dict:
    game, _ = replay_with_timing(events)
    config = game.config
    profiles = config.profiles or {}
    players = {name: {"name": name, "profile_id": profiles.get(name), "dartset": dartsets.get(name, ""),
                      **_empty()} for name in config.players}
    _collect(game, players)
    return {"match_id": config.match_id, "players": list(players.values())}


def dartset_names(store, profile_id) -> list[str]:
    names = {}
    with store.read_snapshot() as reader:
        reader.profile_prefs(profile_id)
        for match_id, player in reversed(reader.profile_matches(profile_id)):
            notes = reader.load_annotations(match_id)
            if any(a.kind == "session_meta" and a.data.get("confirmation_mode") for a in notes):
                continue
            for note in reversed(notes):
                if note.kind == "dartset" and note.key == player and note.data["name"]:
                    names[note.data["name"]] = None
    return list(names)


def profile_spread(store, profile_id, period, lower, upper, match_ids=None) -> dict:
    result = {"profile_id": profile_id, "period": period, "sessions": [], **_empty()}
    selected = None if match_ids is None else set(match_ids)
    with store.read_snapshot() as reader:
        reader.profile_prefs(profile_id)
        for match_id, player in reader.profile_matches(profile_id):
            events = reader.load_events(match_id)
            if events[0].data.get("rules_version") != SPEC.rules_version:
                continue
            # Auch ein später abgeschalteter Testmodus gilt für die ganze Partie.
            if any(a.kind == "session_meta" and a.data.get("confirmation_mode")
                   for a in reader.load_annotations(match_id)):
                continue
            game, timing = replay_with_timing(events)
            # Wie in der Profilstatistik zählt das Ende, bei laufenden Partien der Start.
            at = timing["ended_at"] if timing["ended_at"] is not None else timing["started_at"]
            if lower <= at < upper:
                sample = _empty()
                _collect(game, {player: sample})
                result["sessions"].append({"match_id": match_id, "at": at, "targets": game.config.targets,
                                           "used": sample["used"], "player": player,
                                           "dartset": reader.dartsets(match_id).get(player, "")})
                if selected is None or match_id in selected:
                    result["used"] += sample["used"]
                    result["deviations"].extend(sample["deviations"])
                    for reason, count in sample["excluded"].items():
                        result["excluded"][reason] += count
    result["sessions"].reverse()
    return result
