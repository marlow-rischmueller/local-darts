"""Bytevergleich mit dem X01-Stand vor F3.10a (a4decec)."""

import hashlib
import json
from dataclasses import replace

from helpers import GameDriver, rich_config, rich_scenario
from localdarts.game import Match
from localdarts.server.confirmation import build_confirmation
from localdarts.server.report import build_report, save_report, statistics_csv
from localdarts.server.serialize import state_json
from test_teams import play_visit, team_game


def x01_fingerprints(tmp_path):
    singles = GameDriver(rich_config())
    rich_scenario(singles)
    legacy = list(singles.match.events)
    data = legacy[0].to_dict()["data"]
    del data["rules_version"]
    legacy[0] = replace(legacy[0], data=data)

    teams = team_game()
    play_visit(teams, "A1", "T20", "T20", "T20")
    play_visit(teams, "B1", "S20")
    play_visit(teams, "A2", "T20", "T19", "D2")

    def digest(blob):
        return hashlib.sha256(blob).hexdigest()

    def encoded(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()

    fingerprints = []
    for events in (legacy, teams.match.events):
        snapshots = [state_json(Match.replay(events[:i]).state()) for i in range(1, len(events) + 1)]
        report = build_report(events)
        assert save_report(tmp_path, report, cancelled=lambda: False)
        fingerprints.append((
            digest(encoded(snapshots)),
            digest((tmp_path / (report["match_id"] + ".json")).read_bytes()),
            digest(statistics_csv(report["statistics"]).encode()),
            digest(encoded(build_confirmation(events, {}, generated_at=1000))),
        ))
    return tuple(fingerprints)


def test_x01_replay_and_exports_stay_byte_identical(tmp_path):
    assert x01_fingerprints(tmp_path) == (
        (
            "00f492eee95c109099878b12738d0a19e67543ed02d7d130f2c218e4044e6fc2",
            "1c541a75579fb013618de1d475b3ac42ac23a62006f58dad9796dd779f719429",
            "43421c6525249360518f6423423d386b6b371385f70bfccc1c16e088967dad2b",
            "ad6308cc63541ab0e43e9ef66bbbfbf43646be9bdab9a7c4e522716d2b51d773",
        ),
        (
            "f1104d2d780dc67b577c8431ec968cb8b28d5b0f905dbc138a71f400af6a1a82",
            "a828ad90904bea47825330cf3a858aebf85be0f98c0aa265b4e330ca4dd553a8",
            "ad4fa1d9c2d9f2726932309c77d4b5642553e00f4b7b837a54a4ba2acea1df5e",
            "dc8d2044d7c1c767aa96510e34194faeceadeffbd295d8394fd2286c93df68c0",
        ),
    )
