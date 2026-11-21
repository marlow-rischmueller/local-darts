"""PK-19a Runde 4 (Review 3, Befund 2 und NIEDRIG 1; Invariante I-Z).

Einheitliche Basis für alles rund um dichte Gruppen (Zähler und Nenner): gebuchte, im Endstand nicht entfernte Darts
eines Durchgangs, Lage = korrigiert, sonst erkannt; Gruppe = Einfachverkettung mit Spitzenabstand < 15 mm. Bezugsgröße
(Nenner) sind die dichten Gruppen des Endstands; eine Mehrdeutigkeit zählt im Zähler einer Gruppe, wenn zu ihrem
Zeitpunkt mindestens zwei Darts dieser Gruppe steckten. Damit liegt jeder gezählte Fall in einer gezählten Gruppe.
Die Gegenprobe des Reviewers (izprobe.py, Fälle A, A2, B) ist dauerhaft; dazu ein Property-Test, der Zähler und
Nenner gegeneinander und gegen eine unabhängige Nachrechnung prüft.
"""
from __future__ import annotations

import math
import random

import pytest

from localdarts.game import RemoveDart
from localdarts.server.confirmation import SCHEMA, UNKNOWN
from test_confirmation_logic import ann, doc, driver
from test_confirmation_review3 import _random_case, answer, lock


# === Gegenprobe izprobe.py ===========================================================================================
def removed_after_ambiguity():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20", position=(4.0, 103.0))
    lock(d)
    d.send(RemoveDart(d.new_id("rm"), 120.0, "v0001-d2", d.view.revision))
    a = answer(d, doc(d, []), "nein")
    return d, a


def test_reviewer_probe_a_removed_dart_never_makes_a_dense_group_case():
    """Fall A: dichtes Paar, Mehrdeutigkeit (Antwort nein), danach Dart 2 entfernt. Vorher: Zähler 1, Nenner 0."""
    d, a = removed_after_ambiguity()
    document = doc(d, [a])
    counts = document["counts"]
    assert counts["dense_groups"]["value"] == 0
    assert counts["ambiguities_in_dense_groups"] == {"min": 0, "max": 0}
    assert counts["ambiguities_per_dense_group"] is None  # keine Gruppe: keine Quote
    assert counts["per_dense_group"] == []
    item = document["ambiguities"][0]
    assert item["dense_group"] is False  # auf der Basis (nicht entfernte Darts) belegt: nur ein Dart steckte
    assert [s["removed"] for s in item["stuck_darts"]] == [False, True]  # das entfernte Paar bleibt sichtbar


def test_reviewer_probe_a2_unrelated_group_of_another_visit_gets_no_case():
    """Fall A2: zusätzlich ein unabhängiges dichtes Paar in Besuch 2. Vorher: Quote 1,0 ohne Beleg."""
    d, a = removed_after_ambiguity()
    d.next_player()
    d.record("S1", position=(0.0, -100.0))
    d.record("S1", position=(3.0, -100.0))
    counts = doc(d, [a])["counts"]
    assert counts["dense_groups"]["value"] == 1
    assert counts["ambiguities_in_dense_groups"] == {"min": 0, "max": 0}
    assert counts["ambiguities_per_dense_group"] == 0.0
    assert counts["per_dense_group"] == [{
        "group_id": "v0002:v0002-d1+v0002-d2", "visit_id": "v0002", "darts": ["v0002-d1", "v0002-d2"],
        "ambiguities": 0, "further_dart": {"ja": 0, "nein": 0, "unklar": 0, "offen": 0}}]


def test_reviewer_probe_b_further_dart_after_three_booked_darts_never_gives_four():
    """Fall B (NIEDRIG): Antwort „ja“ nach drei gebuchten Darts. Vorher darts_actual 4."""
    d = driver()
    for segment in ("S1", "S2", "S3"):
        d.record(segment, position=(0.0, 103.0 + 10 * int(segment[1])))
    lock(d)
    a = answer(d, doc(d, []), "ja")
    counts = doc(d, [a])["counts"]
    actual = counts["darts_actual"]
    assert actual["value"] == actual["min"] == actual["max"] == 3
    assert actual["limit_conflicts"] == 1  # die Angabe widerspricht der Obergrenze und wird ausgewiesen
    assert counts["ambiguities_per_100_darts"] == 33.33


def test_case_in_a_group_that_still_exists_is_counted_in_that_final_group():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20", position=(4.0, 103.0))
    lock(d)
    a = answer(d, doc(d, []), "nein")
    d.record("T20", position=(8.0, 103.0))  # dritter Dart erweitert die Gruppe
    counts = doc(d, [a])["counts"]
    assert counts["dense_groups"]["value"] == 1
    assert counts["ambiguities_in_dense_groups"] == {"min": 1, "max": 1}
    assert counts["ambiguities_per_dense_group"] == 1.0
    group = counts["per_dense_group"][0]
    assert group["darts"] == ["v0001-d1", "v0001-d2", "v0001-d3"] and group["ambiguities"] == 1
    assert group["further_dart"]["nein"] == 1


def test_case_with_unknown_position_is_a_range_but_only_where_a_group_can_exist():
    d = driver()
    d.record("T20", position=(0.0, 103.0))
    d.record("T20")  # ohne Lage
    lock(d)
    a = answer(d, doc(d, []), "nein")
    counts = doc(d, [a])["counts"]
    assert counts["ambiguities_in_dense_groups"] == {"min": 0, "max": 1}
    assert counts["dense_groups"]["min"] == 0 and counts["dense_groups"]["max"] == 1


def test_format_version_four_documents_the_basis():
    d = driver()
    document = doc(d, [])
    assert document["schema"] == SCHEMA == "localdarts.pk19a-confirmation/4"
    text = document["counts"]["definitions"]["dense_basis"]
    assert "nicht entfernte" in text and "Endstand" in text


# === Property-Test: Zähler und Nenner gegeneinander und gegen unabhängige Nachrechnung ==============================
def _clusters(points):
    """Unabhängige Einfachverkettung (< 15 mm) für die Nachrechnung."""
    groups = [{i} for i in range(len(points))]
    merged = True
    while merged:
        merged = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if any(math.dist(points[a], points[b]) < 15.0 for a in groups[i] for b in groups[j]):
                    groups[i] |= groups.pop(j)
                    merged = True
                    break
            if merged:
                break
    return groups


def _known_case(seed: int):
    """Alle Lagen bekannt, alle Antworten „nein“: Zähler und Nenner sind exakt nachrechenbar. Darts liegen um wenige
    Zentren, damit dichte Gruppen, Fälle in Gruppen und Entfernungen oft vorkommen."""
    rng = random.Random(10_000 + seed)
    d = driver()
    annotations = []
    centers = [(0.0, 103.0), (12.0, 103.0), (0.0, -100.0), (60.0, 20.0)]
    for _ in range(rng.randint(2, 16)):
        step = rng.random()
        if step < 0.5 and len(d.visit_darts()) < 3:
            cx, cy = rng.choice(centers)
            d.record("T20", position=(cx + rng.uniform(-9, 9), cy + rng.uniform(-9, 9)))
        elif step < 0.75:
            lock(d)
            key = doc(d, annotations)["ambiguities"][-1]["key"]
            annotations.append(ann(d, "ambiguity_answer", key, {"further_dart": "nein", "note": None}))
        elif step < 0.87 and d.visit_darts():
            target = rng.choice([x for x in d.view.darts if not x.removed and x.visit_id == d.view.current_visit_id]
                                or [None])
            if target is not None:
                d.send(RemoveDart(d.new_id("rm"), 200.0, target.dart_id, d.view.revision))
        elif d.visit_darts():
            d.next_player()
    return d, annotations


@pytest.mark.parametrize("seed", range(80))
def test_numerator_and_denominator_share_one_basis(seed):
    check_basis(*_random_case(seed))


@pytest.mark.parametrize("seed", range(80))
def test_numerator_and_denominator_share_one_basis_fully_known(seed):
    d, annotations = _known_case(seed)
    assert check_basis(d, annotations), "Fall muss vollständig bekannt sein"


def test_fully_known_generator_reaches_cases_in_groups_and_removals():
    """Der Property-Test prüft nur etwas, wenn die Erzeugung die interessanten Fälle auch trifft."""
    hits = {"cases": 0, "removed": 0, "groups": 0}
    for seed in range(80):
        counts = doc(*_known_case(seed))["counts"]
        document = doc(*_known_case(seed))
        hits["cases"] += counts["ambiguities_in_dense_groups"]["min"] > 0
        hits["groups"] += counts["dense_groups"]["value"] not in (0, UNKNOWN)
        hits["removed"] += any(x["removed"] for a in document["ambiguities"] for x in a["stuck_darts"])
    assert min(hits.values()) >= 10, hits


def check_basis(d, annotations) -> bool:
    document = doc(d, annotations)
    counts = document["counts"]
    final = {x.dart_id: x for x in d.view.darts if not x.removed}

    def pos(dart):
        p = dart.corrected_position if dart.corrected_position is not None else dart.position
        return None if p is None else (float(p[0]), float(p[1]))

    listed = counts["per_dense_group"]
    # 1. Jede gelistete Gruppe ist eine Gruppe des Endstands: nicht entfernte Darts eines Durchgangs, Lagen bekannt.
    for group in listed:
        darts = [final.get(i) for i in group["darts"]]
        assert all(x is not None and pos(x) is not None and x.visit_id == group["visit_id"] for x in darts), group
        assert len(darts) >= 2
    # 2. Zähler: jeder als dicht gezählte Fall liegt in genau einer gelisteten Gruppe; Summe = Zähler-Minimum.
    in_groups = sum(g["ambiguities"] for g in listed)
    dense_cases = [a for a in document["ambiguities"] if a["dense_group"] is True]
    assert in_groups == len(dense_cases) == counts["ambiguities_in_dense_groups"]["min"]
    for item in dense_cases:
        owners = [g for g in listed if set(item["dense_group_darts"]) <= set(g["darts"])]
        assert len(owners) == 1, item
        assert all(i in final for i in item["dense_group_darts"])
    # 3. Spannen geordnet; ohne mögliche Gruppe kein Fall in einer Gruppe.
    numerator, denominator = counts["ambiguities_in_dense_groups"], counts["dense_groups"]
    assert numerator["min"] <= numerator["max"] <= len(document["ambiguities"])
    assert denominator["min"] <= denominator["max"]
    if denominator["max"] == 0:
        assert numerator["max"] == 0
    # 4. Vollständig bekannt: exakte, unabhängig nachgerechnete Werte.
    known = (all(pos(x) is not None for x in final.values())
             and all(a["further_dart"] == "nein" and a["visit_id"] is not None for a in document["ambiguities"]))
    if known:
        by_visit = {}
        for x in final.values():
            by_visit.setdefault(x.visit_id, []).append(pos(x))
        expected_groups = sum(1 for pts in by_visit.values() for g in _clusters(pts) if len(g) >= 2)
        expected_cases = 0
        for item in document["ambiguities"]:
            pts = [tuple(s["position_mm"]) for s in item["stuck_darts"] if not s["removed"]]
            expected_cases += any(len(g) >= 2 for g in _clusters(pts))
        assert denominator["value"] == expected_groups
        assert numerator == {"min": expected_cases, "max": expected_cases}
        assert len(listed) == expected_groups
        expected_rate = None if expected_groups == 0 else round(expected_cases / expected_groups, 2)
        assert counts["ambiguities_per_dense_group"] == expected_rate
    # 5. Quote nur mit Beleg.
    if isinstance(counts["ambiguities_per_dense_group"], float):
        assert numerator["min"] == numerator["max"] and denominator["min"] == denominator["max"] > 0
    # 6. Höchstens drei Darts je Durchgang.
    visits = {x.visit_id for x in d.view.darts} | {a["visit_id"] for a in document["ambiguities"] if a["visit_id"]}
    unknown_visit = sum(1 for a in document["ambiguities"] if a["visit_id"] is None)
    assert counts["darts_actual"]["max"] <= 3 * len(visits) + unknown_visit
    return known


# === Befund 3: Dokumentversion vom Server (I-A: jede Änderung des Dokuments ist erkennbar) ===========================
from test_confirmation_api import enable, post  # noqa: E402
from test_server_support import client, clock, dart, new_match, ok  # noqa: E402,F401

VERSION = "x-localdarts-confirmation-version"


def version(client, mid):
    r = client.get(f"/api/matches/{mid}/confirmation/version")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    return r.json()["version"]


def test_document_version_changes_with_every_event_and_every_annotation(client):
    mid = new_match(client)["match_id"]
    ok(dart(client, mid, "T20"))
    first = version(client, mid)
    got = client.get(f"/api/matches/{mid}/confirmation")
    assert got.headers[VERSION] == first and got.headers["cache-control"] == "no-store"
    enable(client, mid)
    second = version(client, mid)
    assert second != first  # Angabe ohne Spieländerung
    r = post(client, mid, {"type": "ambiguity_report", "note": None})
    assert r.status_code == 200 and r.headers[VERSION] == version(client, mid) != second
    third = version(client, mid)
    ok(dart(client, mid, "S5"))
    assert version(client, mid) != third
    assert client.get(f"/api/matches/{mid}/confirmation").headers[VERSION] == version(client, mid)


def test_board_observation_without_revision_change_changes_the_version(tmp_path):
    """Reviewer (test_second_ambiguity_without_board_change_is_listed): zweite Sperrmeldung ohne Revisionssprung."""
    from localdarts.game import BoardState, ObserveBoard
    from test_server_support import FakeClock, make_app, make_client
    app = make_app(tmp_path, FakeClock())
    c = make_client(app)
    mid = new_match(c)["match_id"]
    ok(dart(c, mid, "T20"))
    matches = app.state.matches
    vid = c.get(f"/api/matches/{mid}").json()["current_visit_id"]
    seen = []
    for n in (1, 2):
        out = matches.live_session(mid).handle(ObserveBoard(
            f"obs-{n}", 2000.0 + n, BoardState.UNBEKANNT, evidence="kamera_zuordnung_unklar", visit_id=vid))
        assert out.status == "ACCEPTED"
        seen.append((c.get(f"/api/matches/{mid}").json()["revision"], version(c, mid)))
    assert seen[0][0] == seen[1][0], "Voraussetzung: Spielrevision bleibt gleich"
    assert seen[0][1] != seen[1][1]


def test_version_of_unknown_match_is_404(client):
    assert client.get("/api/matches/unbekannt/confirmation/version").status_code == 404
