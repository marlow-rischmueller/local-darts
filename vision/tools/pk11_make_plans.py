"""Deterministische PK-11-Pläne; aus dem Worktree mit PYTHONPATH=vision/src starten.

Kein Kamerazugriff. Alle Maße sind Sollmaße, keine gemessene Ground Truth.
"""
from __future__ import annotations

import json
import math
import random
from collections import Counter
from pathlib import Path

from localdarts_vision.calibration.board import BoardGeometry, SEGMENT_ORDER, segment_at
from localdarts_vision.dataset.plan import load_plan

SEED = 20261106
ROOT = Path(__file__).resolve().parents[2]
G = BoardGeometry()
RADII = dict(double_innen=G.double_inner_r, double_aussen=G.double_outer_r,
             triple_innen=G.triple_inner_r, triple_aussen=G.triple_outer_r,
             bull_innen=G.bull_r, bull_aussen=G.outer_bull_r)
TAGS = set("einzeln zwei drei cluster gleiches_segment verdeckung ringgrenze "
           "sektorgrenze bull miss teilentnahme verteilt zwei_nah_einer_weit".split())
ZONES = dict(single_innen=(G.outer_bull_r + G.triple_inner_r) / 2,
             single_aussen=(G.triple_outer_r + G.double_inner_r) / 2,
             double=(G.double_inner_r + G.double_outer_r) / 2,
             triple=(G.triple_inner_r + G.triple_outer_r) / 2)


def xy(number, radius, tangent=0):
    a = math.radians(18 * SEGMENT_ORDER.index(number))
    return radius * math.sin(a) + tangent * math.cos(a), radius * math.cos(a) - tangent * math.sin(a)


def target(x, y, zone, boundary=None, note=None):
    t = dict(x_mm=round(x, 6), y_mm=round(y, 6), field=segment_at(x, y),
             ring_zone=zone, boundary=boundary)
    if boundary:
        boundary["side"] = t["field"]
    if note:
        t["placement_hint"] = note
    return t


def middle(number, zone, tangent=0, radial=0):
    return target(*xy(number, ZONES[zone] + radial, tangent), zone)


def ring(number, name, offset, zone, tangent=0):
    radius = RADII[name] + offset
    # Seitlicher Versatz bei unverändertem Abstand zum Kreis.
    return target(*xy(number, math.sqrt(radius ** 2 - tangent ** 2), tangent), zone,
                  dict(kind="ring", name=name, distance_mm=abs(offset)))


def sector(number, zone, distance, clockwise=True):
    i = SEGMENT_ORDER.index(number)
    neighbor = SEGMENT_ORDER[(i + (1 if clockwise else -1)) % 20]
    radius = ZONES[zone]
    a = math.radians(18 * i + (1 if clockwise else -1) *
                     (9 - math.degrees(math.asin(distance / radius))))
    return target(radius * math.sin(a), radius * math.cos(a), zone,
                  dict(kind="sector", name=f"S{number}/S{neighbor}", distance_mm=distance))


def bull(radius, angle=0, boundary=False):
    a = math.radians(angle)
    b = dict(kind="ring", name="bull_innen", distance_mm=radius - G.bull_r) if boundary else None
    return target(radius * math.sin(a), radius * math.cos(a),
                  "bull_innen" if radius < G.bull_r else "bull_aussen", b)


def instruction(t, dart, n, hint=None):
    text = f"Dart {dart} von {n}: Bitte {t['field']}"
    b = t["boundary"]
    if b:
        text += f" {b['distance_mm']:g} mm von {b['name']} auf der Seite {b['side']} platzieren."
    else:
        text += f" im Bereich {t['ring_zone']} mittig platzieren."
    if hint:
        text += " " + hint
    return text


def scene(sid, family, split, targets, tags=(), partial=None, hints=None, occluded=()):
    """partial ersetzt Dart 2 nach dem ersten vollständigen Zustand."""
    steps = []
    n = len(targets)
    hints = hints or {}
    for dart, t in enumerate(targets, 1):
        steps.append(dict(action="place", dart=dart, target=t,
                          occlusion_expected=dart in occluded,
                          instruction=instruction(t, dart, n, hints.get(dart))))
    if partial:
        steps.append(dict(action="remove", darts=[2], instruction="Bitte nur Dart 2 entfernen; Darts 1 und 3 stecken lassen."))
        steps.append(dict(action="place", dart=2, target=partial, occlusion_expected=False,
                          instruction=instruction(partial, 2, n, "Dart 2 neu platzieren.")))
    steps.append(dict(action="remove", darts=list(range(1, n + 1)),
                      instruction="Bitte alle Darts entfernen; Board erneut leer prüfen und bestätigen."))
    for i, step in enumerate(steps, 1):
        step["step_id"] = f"{sid}-{i:02d}"
    alltags = set(tags) | {{1: "einzeln", 2: "zwei", 3: "drei"}[n]}
    if partial:
        alltags.add("teilentnahme")
    for t in targets + ([partial] if partial else []):
        if t["boundary"]:
            alltags.add("ringgrenze" if t["boundary"]["kind"] == "ring" else "sektorgrenze")
        if t["field"] in ("D25", "S25"):
            alltags.add("bull")
        if t["field"] == "MISS":
            alltags.add("miss")
    return dict(scene_id=sid, family=family, split=split, tags=sorted(alltags), steps=steps)


def plan(pid, scenes):
    return dict(schema="localdarts.dataset-plan/1", plan_id=pid, title=f"PK-11 {pid}",
                kind="hand_platziert", warning="hand_platziert, ersetzt keine Wurfprüfung",
                seed=SEED, scenes=scenes)


def make_probe():
    scenes = []
    def add(targets, tags=(), **kw):
        i = len(scenes) + 1
        scenes.append(scene(f"P{i:02d}", f"PF{i:02d}", "probe", targets, tags, **kw))
    add([middle(20, "double"), middle(19, "triple"), middle(11, "single_aussen")], ["verteilt"])
    add([middle(20, "double"), middle(20, "double", tangent=5),
         ring(20, "triple_aussen", -2, "triple")], ["cluster"],
        hints={2: "Möglichst 5 mm tangential neben Dart 1.", 3: "2 mm unter der äußeren Triple-Grenze."})
    add([bull(0), bull(G.bull_r + 2, boundary=True), bull((G.bull_r + G.outer_bull_r) / 2, 180)])
    add([ring(16, "double_innen", 2, "double"), ring(16, "double_innen", -2, "single_aussen", tangent=12),
         ring(10, "triple_aussen", -2, "triple")], hints={2: "12 mm seitlich zur radialen Linie von Dart 1 versetzen."})
    add([sector(20, "single_aussen", 2, False), sector(1, "single_aussen", 2, False),
         sector(18, "single_innen", 2, True)])
    add([ring(17, "triple_aussen", 2, "single_aussen"), ring(19, "triple_aussen", -2, "triple"),
         ring(3, "triple_innen", -2, "single_innen")], ["verteilt"])
    add([middle(6, "single_aussen"), middle(6, "single_aussen", radial=8),
         middle(6, "single_aussen", tangent=10)], ["verdeckung", "gleiches_segment"],
        hints={2: "8 mm radial außen neben Dart 1; Schäfte überlappen lassen.",
               3: "10 mm tangential neben Dart 1; Schäfte überlappen lassen."}, occluded=(2, 3))
    add([middle(12, "double"), middle(14, "triple"), middle(9, "single_aussen")],
        ["verteilt"], partial=middle(8, "single_innen"))
    return plan("probe-v1", scenes)


def make_main():
    scenes = []
    rng = random.Random(SEED)
    # Benachbarte Sektoren samt beidseitigen Grenzvarianten bilden eine Familie.
    holdout_families = {2, 7, 8}
    cluster_indices = {0, 4, 8, 12, 16}
    partial_indices = {1, 9, 17}
    for i, number in enumerate(SEGMENT_ORDER):
        fam = i // 2
        family = f"HF{fam + 1:02d}"
        split = "holdout" if fam in holdout_families else "dev"
        def add(suffix, targets, tags=(), **kw):
            scenes.append(scene(f"H{number:02d}{suffix}", family, split, targets, tags, **kw))
        d = 2 if i % 2 == 0 else 4
        double = ring(number, "double_innen", d, "double")
        outer = (ring(number, "triple_aussen", d, "single_aussen") if i % 4 >= 2 else
                 ring(number, "double_innen", -d, "single_aussen"))
        inner = (ring(number, "triple_innen", -d, "single_innen") if i % 4 < 2 else
                 sector(number, "single_innen", 2, i % 2 == 0))
        triple_name = "triple_innen" if i % 4 < 2 else "triple_aussen"
        triple = ring(number, triple_name, d if i % 4 < 2 else -d, "triple")
        extra_zone = ("single_innen", "single_aussen", "double", "triple")[(fam + i % 2) % 4]
        if i == 5:  # Double-Sektorgrenze auch im Holdout; Triple ist dort bereits vertreten.
            extra_zone = "double"
        extra = sector(number, extra_zone, 4, i % 2 == 0)
        tags = ["zwei_nah_einer_weit"] if i % 4 < 2 else ["verteilt"]
        add("A", [double, outer, inner], tags,
            partial=extra if i in partial_indices else None,
            hints={2: f"{2*d} mm radial innen neben Dart 1."} if i % 4 < 2 else None)
        if i in cluster_indices:
            add("B", [triple])
            add("C", [middle(number, "single_aussen", tangent=t) for t in (-4, 0, 4)],
                ["cluster", "gleiches_segment", "verdeckung"], occluded=(2, 3),
                hints={2: "4 mm tangential neben Dart 1; Schäfte überlappen lassen.",
                       3: "4 mm tangential neben Dart 2; Schäfte überlappen lassen."})
        elif i in partial_indices:
            add("B", [triple])
        else:
            add("B", [triple, extra])
    # Innen-Single-Ziele innerhalb der benachbarten Sektorfamilie tauschen:
    # verschiedene Sektoren, unveränderte Abdeckung und keine Split-Leckage.
    for i in range(0, 20, 2):
        pair = [next(s for s in scenes if s["scene_id"] == f"H{SEGMENT_ORDER[j]:02d}A")
                for j in (i, i + 1)]
        a, b = pair
        a["steps"][2]["target"], b["steps"][2]["target"] = b["steps"][2]["target"], a["steps"][2]["target"]
        for s in pair:
            s["steps"][2]["instruction"] = instruction(s["steps"][2]["target"], 3, 3)
            s["tags"] = sorted(set(s["tags"]) | {"verteilt"})
    for j in range(3):
        split = "holdout" if j == 2 else "dev"
        a = 120 * j
        targets = [bull(2, a), bull(10, a + 90), bull(12, a + 210)]
        scenes.append(scene(f"HB{j+1}", f"HBF{j+1}", split, targets,
                            partial=bull(3, a + 180) if j == 0 else None))
        count = 1 if j == 2 else 2
        miss = []
        for k in range(count):
            angle = math.radians(a + 30 + 30 * k)
            radius = rng.uniform(178, 195)
            miss.append(target(radius * math.sin(angle), radius * math.cos(angle), "surround"))
        scenes.append(scene(f"HM{j+1}", f"HMF{j+1}", split, miss))
    # Familien bleiben zusammen: ca. 30 % kürzere Darts, auch pro Split/Klasse.
    short_families = {"HF05", "HF10", "HBF2", "HMF2", "HF03"}
    for s in scenes:
        s["dart_set"] = 2 if s["family"] in short_families else 1
    # dev 1 -> dev 2 -> holdout 2 -> holdout 1: nur zwei Setwechsel.
    scenes.sort(key=lambda s: (s["split"] == "holdout",
                              s["dart_set"] if s["split"] == "dev" else -s["dart_set"]))
    return plan("haupt-v1", scenes)


def boundary_distance(t):
    """Unabhängig vom Loader: Kreis bzw. begrenztes radiales Drahtstück."""
    b = t["boundary"]
    x, y = t["x_mm"], t["y_mm"]
    if b["kind"] == "ring":
        return abs(math.hypot(x, y) - RADII[b["name"]])
    a, c = (int(s[1:]) for s in b["name"].split("/"))
    ia, ic = SEGMENT_ORDER.index(a), SEGMENT_ORDER.index(c)
    assert (ia - ic) % 20 in (1, 19)
    wire = ia if (ic - ia) % 20 == 1 else ic
    angle = math.radians(18 * wire + 9)
    ux, uy = math.sin(angle), math.cos(angle)
    along = min(G.double_outer_r, max(G.outer_bull_r, x * ux + y * uy))
    return math.hypot(x - along * ux, y - along * uy)


def placements(p):
    return [st for s in p["scenes"] for st in s["steps"] if st["action"] == "place"]


def sector_counts(p):
    fields = Counter(st["target"]["field"] for st in placements(p))
    return {n: sum(fields[f"{prefix}{n}"] for prefix in "SDT") for n in range(1, 21)}


def make_parts(mainplan):
    """Feste, klassengemischte Auswahl ganzer dev-Szenen; keine Zieländerungen.

    Die ersten 16 Platzierungen enthalten bereits alle geforderten Klassen.
    Drei Set-Blöcke (20/18/22) begrenzen Setwechsel auf zwei. Die sechs
    ausschließlich im Holdout vorhandenen Sektoren bleiben unangetastet.
    """
    blocks = (
        (1, "H01A HB1 H20C HM1 H18B H01B H04B H15B".split()),
        (2, "H17A HB2 H12A HM2 H02A H05A".split()),
        (1, "H10A H07A H19B H18A H03B H16A H03A H10B H07B".split()),
    )
    by_id = {s["scene_id"]: s for s in mainplan["scenes"]}
    selected = []
    for dart_set, ids in blocks:
        for sid in ids:
            s = by_id[sid]
            assert s["split"] == "dev" and s["dart_set"] == dart_set
            selected.append(s)
    chosen = {s["scene_id"] for s in selected}
    def part(suffix, scenes):
        return dict(mainplan, plan_id=f"haupt-v1-{suffix}",
                    title=f"PK-11 haupt-v1-{suffix}", scenes=scenes)
    parts = (
        part("teil1", selected),
        part("teil2", [s for s in mainplan["scenes"]
                       if s["split"] == "dev" and s["scene_id"] not in chosen]),
        part("holdout", [s for s in mainplan["scenes"] if s["split"] == "holdout"]),
    )
    check_parts(mainplan, parts)
    return parts


def set_blocks(p):
    blocks = []
    for s in p["scenes"]:
        count = len(placements({"scenes": [s]}))
        if blocks and blocks[-1][0] == s["dart_set"]:
            blocks[-1][1] += count
        else:
            blocks.append([s["dart_set"], count])
    return blocks


def check_parts(mainplan, parts):
    original = {s["scene_id"]: s for s in mainplan["scenes"]}
    assert len(original) == len(mainplan["scenes"])
    seen = set()
    for p, split in zip(parts, ("dev", "dev", "holdout"), strict=True):
        check(p)
        for s in p["scenes"]:
            sid = s["scene_id"]
            assert sid not in seen, f"Doppelte Szene in Teilplänen: {sid}"
            assert s == original[sid], f"Veränderte Szene: {sid}"
            assert s["split"] == split
            seen.add(sid)
    assert seen == set(original), "Teilpläne sind keine exakte Partition"
    first = parts[0]
    assert 58 <= len(placements(first)) <= 62
    counts = sector_counts(first)
    available = sector_counts({"scenes": [s for s in mainplan["scenes"] if s["split"] == "dev"]})
    assert {n for n, count in counts.items() if count} == {n for n, count in available.items() if count}
    assert max(counts.values()) - min(c for c in counts.values() if c) <= 1
    required = ("bull", "miss", "double_boundary", "triple_boundary", "sector_boundary",
                "cluster", "occlusion", "partial", "single", "two", "three")
    # Volle Klassenabdeckung schon vor dem ersten Drittel, auch innerhalb
    # einer Szene nach jeder einzelnen Platzierung nachvollziehbar.
    prefix = []
    for s in first["scenes"]:
        prefix.append(s)
        if len(placements({"scenes": prefix})) >= 16:
            break
    for p in (first, {"scenes": prefix}):
        c = coverage(p)
        assert all(c[k] > 0 for k in required)
        assert "zwei_nah_einer_weit" in {tag for s in p["scenes"] for tag in s["tags"]}
        ts = [st["target"] for st in placements(p)]
        assert {"D25", "S25"} <= {t["field"] for t in ts}
        assert set(ZONES) <= {t["ring_zone"] for t in ts}
        names = {t["boundary"]["name"] for t in ts if t["boundary"]}
        assert {"double_innen", "triple_innen", "triple_aussen"} <= names
    blocks = set_blocks(first)
    assert [b[0] for b in blocks] in ([1, 2], [1, 2, 1])
    short = sum(n for dart_set, n in blocks if dart_set == 2)
    assert .25 <= short / len(placements(first)) <= .35


def check(p):
    ids, families = set(), {}
    for s in p["scenes"]:
        assert set(s["tags"]) <= TAGS
        assert families.setdefault(s["family"], s["split"]) == s["split"]
        board = {}
        for st in s["steps"]:
            assert st["step_id"] not in ids
            ids.add(st["step_id"])
            if st["action"] == "remove":
                assert len(st["darts"]) == len(set(st["darts"]))
                for dart in st["darts"]:
                    del board[dart]
                continue
            dart, t = st["dart"], st["target"]
            assert dart in (1, 2, 3) and dart not in board
            assert f"Dart {dart} von " in st["instruction"]
            board[dart] = t
            assert len(board) <= 3
            x, y = t["x_mm"], t["y_mm"]
            r = math.hypot(x, y)
            assert segment_at(x, y) == t["field"]
            zone = t["ring_zone"]
            limits = dict(single_innen=(G.outer_bull_r, G.triple_inner_r),
                          single_aussen=(G.triple_outer_r, G.double_inner_r),
                          triple=(G.triple_inner_r, G.triple_outer_r),
                          double=(G.double_inner_r, G.double_outer_r),
                          bull_innen=(0, G.bull_r), bull_aussen=(G.bull_r, G.outer_bull_r),
                          surround=(G.double_outer_r, 225.000001))
            assert limits[zone][0] <= r < limits[zone][1]
            if t["field"] == "MISS":
                assert r <= 225
            if t["boundary"]:
                b = t["boundary"]
                assert b["side"] == t["field"]
                assert abs(boundary_distance(t) - b["distance_mm"]) <= 0.5
        assert not board and s["steps"][-1]["action"] == "remove"
        assert "leer" in s["steps"][-1]["instruction"]
        if "cluster" in s["tags"] and p["plan_id"].startswith("haupt-v1"):
            ts = [st["target"] for st in s["steps"] if st["action"] == "place"]
            assert len(ts) == 3 and len({t["field"] for t in ts}) == 1
            for a, b in ((ts[0], ts[1]), (ts[0], ts[2]), (ts[1], ts[2])):
                assert 2.999 <= math.hypot(a["x_mm"]-b["x_mm"], a["y_mm"]-b["y_mm"]) <= 8.001


def coverage(p, split=None):
    scenes = [s for s in p["scenes"] if split is None or s["split"] == split]
    ts = [st["target"] for s in scenes for st in s["steps"] if st["action"] == "place"]
    fields = Counter(t["field"] for t in ts)
    tags = Counter(tag for s in scenes for tag in s["tags"])
    bounds = [t for t in ts if t["boundary"]]
    return dict(placements=len(ts), scenes=len(scenes), families=len({s["family"] for s in scenes}),
                bull=fields["D25"]+fields["S25"], miss=fields["MISS"],
                double_boundary=sum(t["boundary"]["kind"] == "ring" and t["boundary"]["name"].startswith("double") for t in bounds),
                triple_boundary=sum(t["boundary"]["kind"] == "ring" and t["boundary"]["name"].startswith("triple") for t in bounds),
                sector_boundary=sum(t["boundary"]["kind"] == "sector" for t in bounds),
                cluster=tags["cluster"], occlusion=tags["verdeckung"], partial=tags["teilentnahme"],
                single=tags["einzeln"], two=tags["zwei"], three=tags["drei"],
                sectors=min(sum(fields[f"{prefix}{n}"] for prefix in "SDT") for n in range(1, 21)))


def check_requirements(probe, main):
    assert 22 <= len(placements(probe)) <= 25
    assert 100 <= len(placements(main)) <= 125
    assert 120 <= len(placements(probe)) + len(placements(main)) <= 150
    assert all(s["split"] == "probe" and s["family"].startswith("PF") for s in probe["scenes"])
    assert [s["scene_id"] for s in probe["scenes"]] == [f"P{i:02d}" for i in range(1, 9)]
    split_order = [s["split"] for s in main["scenes"]]
    assert split_order == sorted(split_order, key=lambda s: s == "holdout")
    family_sets = {}
    for s in main["scenes"]:
        assert family_sets.setdefault(s["family"], s["dart_set"]) == s["dart_set"]
    for split in ("dev", "holdout"):
        all_steps = placements({"scenes": [s for s in main["scenes"] if s["split"] == split]})
        short_steps = placements({"scenes": [s for s in main["scenes"]
                                           if s["split"] == split and s["dart_set"] == 2]})
        assert .25 <= len(short_steps) / len(all_steps) <= .35
    ts = [st["target"] for st in placements(main)]
    for n in range(1, 21):
        nt = [t for t in ts if t["field"] in (f"S{n}", f"D{n}", f"T{n}")]
        assert len(nt) >= 5, (n, len(nt))
        assert set(ZONES) <= {t["ring_zone"] for t in nt}
    c = coverage(main)
    assert c["bull"] >= 10 and 4 <= c["miss"] <= 6
    assert c["double_boundary"] >= 10 and c["triple_boundary"] >= 12 and c["sector_boundary"] >= 14
    assert c["cluster"] >= 5 and c["occlusion"] >= 5 and c["partial"] >= 3 and c["single"] >= 4
    for t in ts:
        if t["field"] == "MISS":
            assert 178 <= math.hypot(t["x_mm"], t["y_mm"]) <= 195
    for split in ("dev", "holdout"):
        c = coverage(main, split)
        assert all(c[k] > 0 for k in ("bull", "miss", "double_boundary", "triple_boundary",
                                     "sector_boundary", "cluster", "occlusion", "partial", "single", "two", "three"))
        bt = [st["target"] for s in main["scenes"] if s["split"] == split for st in s["steps"]
              if st["action"] == "place" and st["target"]["boundary"]]
        for prefix in ("double", "triple"):
            ringts = [t for t in bt if t["boundary"]["kind"] == "ring" and t["boundary"]["name"].startswith(prefix)]
            assert {2, 4} <= {t["boundary"]["distance_mm"] for t in ringts}
            assert {"S", "D" if prefix == "double" else "T"} <= {t["field"][0] for t in ringts}
        for name in ("double_innen", "triple_innen", "triple_aussen"):
            rb = [t for t in bt if t["boundary"]["name"] == name]
            assert {(d, side) for d in (2, 4) for side in (-1, 1)} <= {
                (t["boundary"]["distance_mm"], 1 if math.hypot(t["x_mm"], t["y_mm"]) > RADII[name] else -1)
                for t in rb}, (split, name)
        sb = [t for t in bt if t["boundary"]["kind"] == "sector"]
        assert set(ZONES) <= {t["ring_zone"] for t in sb}, split
        assert {2, 4} <= {t["boundary"]["distance_mm"] for t in sb}


def main():
    probe, mainplan = make_probe(), make_main()
    for p in (probe, mainplan):
        check(p)
    check_requirements(probe, mainplan)
    out = ROOT / "vision/datasets/plans"
    out.mkdir(parents=True, exist_ok=True)
    mainpath = out / "haupt-v1.json"
    original_bytes = mainpath.read_bytes() if mainpath.exists() else None
    if original_bytes is not None:
        source = load_plan(mainpath).raw
        assert source == mainplan, "Bestehender Hauptplan weicht vom Generator ab"
    else:
        source = mainplan
    parts = make_parts(source)
    for p in (probe, mainplan, *parts):
        path = out / f"{p['plan_id']}.json"
        data = (json.dumps(p, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if path != mainpath or original_bytes is None:
            if not path.exists() or path.read_bytes() != data:
                path.write_bytes(data)
        loaded = load_plan(path)
        assert loaded.place_count == len(placements(p))
        print(f"{p['plan_id']}: {loaded.place_count} Platzierungen; load_plan OK; sha256 {loaded.sha256}")
    if original_bytes is not None:
        assert mainpath.read_bytes() == original_bytes, "Hauptplan wurde verändert"
    check_parts(load_plan(mainpath).raw, tuple(load_plan(out / f"{p['plan_id']}.json").raw for p in parts))
    first = parts[0]
    print("\nTeil1-Abdeckung:", coverage(first))
    print("Teil1-Sektoren:", sector_counts(first))
    print("Nur im Holdout vorhandene Sektoren:", [n for n, c in sector_counts(first).items() if not c])
    print("Teil1-Set-Blöcke (Set, Platzierungen):", set_blocks(first))
    print("Teil1-Set-Verteilung:", dict(Counter(s["dart_set"] for s in first["scenes"]
                                                for st in s["steps"] if st["action"] == "place")))
    print("\nAbdeckung (Grenzfälle = Platzierungen; Cluster/Verdeckung/Teilentnahme = Szenen)")
    print("Plan/Split       Plätze Szenen Familien Bull Miss D/S T/S Sektor Cluster Verdeckt Teil Einzeln Zwei Drei")
    for p, split in ((probe, "probe"), (mainplan, "dev"), (mainplan, "holdout"), (mainplan, None)):
        c = coverage(p, split)
        keys = ("placements", "scenes", "families", "bull", "miss", "double_boundary", "triple_boundary",
                "sector_boundary", "cluster", "occlusion", "partial", "single", "two", "three")
        print(f"{p['plan_id']}/{split or 'gesamt'} " + " ".join(f"{c[k]:4}" for k in keys))
    print("\nSektor | Single innen | Single außen | Double | Triple | Gesamt")
    ts = [st["target"] for st in placements(mainplan)]
    for n in range(1, 21):
        counts = [sum(t["field"] in (f"S{n}", f"D{n}", f"T{n}") and t["ring_zone"] == z for t in ts) for z in ZONES]
        print(f"{n:6} | " + " | ".join(f"{v:12}" for v in counts) + f" | {sum(counts)}")
    print("\nDart-Sets: Split / Set / Plätze / Szenen / Bull / Miss / D/S / T/S / Sektor / Cluster / Teil")
    for split in ("dev", "holdout", None):
        for dart_set in (1, 2):
            selected = [s for s in mainplan["scenes"] if s["dart_set"] == dart_set
                        and (split is None or s["split"] == split)]
            c = coverage({"scenes": selected})
            print(f"{split or 'gesamt'} / {dart_set}: " + " / ".join(str(c[k]) for k in (
                "placements", "scenes", "bull", "miss", "double_boundary", "triple_boundary",
                "sector_boundary", "cluster", "partial")))


if __name__ == "__main__":
    main()
