"""Basisstatistik (F3.3): reine Funktion des gefalteten Spielzustands.

Keine Uhr, kein I/O, keine neuen Events. Quelle sind `GameState.visits`; Korrekturen,
entfernte und entwertete Darts sind dort bereits berücksichtigt. Gezählt werden
geschlossene Visits sowie die Darts des offenen Visits.

Definitionen:
- Dart zählt, wenn er weder `removed` noch `voided` ist.
- Visit-Punkte = Startrest minus Rest nach dem letzten gezählten Dart. Bust-Visit: 0
  Punkte, Darts zählen; Punkte vor erfülltem Double-In: 0.
- Average = 3 * Punkte / Darts (2 Nachkommastellen); First 9 = erste drei Visits des
  Spielers im Leg.
- count_100 / count_140 zählen kumulativ (Visit >= 100 bzw. >= 140), count_180 genau 180.
- Finish-Möglichkeit: Visit mit Startrest <= 170, der laut `checkout_hint` mit drei Darts
  lösbar ist (oder tatsächlich zum Leg-Sieg führte); Checkout-Quote = gewonnene Legs / Möglichkeiten.
"""

from .checkout_hint import checkout_hint
from .scoring import SLOTS_PER_VISIT

STATS_VERSION = 1
_MAX_FINISH = 170
_FIRST_NINE_VISITS = 3


def _counted(visit) -> list:
    return [dart for dart in visit.darts if not dart.removed and not dart.voided]


def _visit_points(visit, counted: list) -> int:
    return visit.start_score - counted[-1].score_after if counted else 0


def _average(points: int, darts: int) -> float | None:
    return round(3 * points / darts, 2) if darts else None


def _metrics(entries: list[dict], out_rule) -> dict:
    """Kennzahlen aus den Visit-Einträgen eines Spielers (Wurfreihenfolge) in einem Umfang."""
    darts = sum(entry["darts"] for entry in entries)
    points = sum(entry["points"] for entry in entries)
    first = entries_first_nine(entries)
    won = [entry for entry in entries if entry["won"]]
    chances = sum(
        1 for entry in entries
        if entry["won"] or (entry["start"] <= _MAX_FINISH
                            and checkout_hint(entry["start"], SLOTS_PER_VISIT, out_rule) is not None)
    )
    leg_darts = {}
    for entry in entries:
        leg_darts[entry["leg"]] = leg_darts.get(entry["leg"], 0) + entry["darts"]
    return {
        "average": _average(points, darts),
        "first9_average": _average(sum(e["points"] for e in first), sum(e["darts"] for e in first)),
        "darts": darts,
        "points": points,
        "visits": len(entries),
        "highest_visit": max((entry["points"] for entry in entries), default=0),
        "count_100": sum(entry["points"] >= 100 for entry in entries),
        "count_140": sum(entry["points"] >= 140 for entry in entries),
        "count_180": sum(entry["points"] == 180 for entry in entries),
        "legs_won": len(won),
        "highest_finish": max((entry["points"] for entry in won), default=None),
        "best_leg_darts": min((leg_darts[entry["leg"]] for entry in won), default=None),
        "checkout_chances": chances,
        "checkout_rate": round(len(won) / chances, 4) if chances else None,
    }


def entries_first_nine(entries: list[dict]) -> list[dict]:
    """Die ersten drei Visits je Leg (Einträge eines Spielers, Wurfreihenfolge)."""
    seen: dict[int, int] = {}
    chosen = []
    for entry in entries:
        seen[entry["leg"]] = seen.get(entry["leg"], 0) + 1
        if seen[entry["leg"]] <= _FIRST_NINE_VISITS:
            chosen.append(entry)
    return chosen


def match_statistics(state) -> dict:
    """Statistik für Match und je Leg aus einem `GameState`; verändert den Zustand nicht."""
    config = state.config
    players = list(config.players)
    leg, set_number, leg_in_set = 1, 1, 1
    set_legs = dict.fromkeys(players, 0)
    entries: list[dict] = []
    leg_info: dict[int, dict] = {}
    for visit in state.visits:
        counted = _counted(visit)
        if counted:
            info = leg_info.setdefault(leg, {"leg": leg, "set": set_number, "leg_in_set": leg_in_set,
                                             "winner": None})
            entries.append({
                "player": visit.player, "leg": leg, "start": visit.start_score,
                "darts": len(counted), "points": _visit_points(visit, counted),
                "won": visit.closed and visit.won,
            })
            if visit.closed and visit.won:
                info["winner"] = visit.player
        if visit.closed and visit.won:
            leg_info.setdefault(leg, {"leg": leg, "set": set_number, "leg_in_set": leg_in_set,
                                      "winner": visit.player})
            set_legs[visit.player] += 1
            leg += 1
            if set_legs[visit.player] >= config.legs_to_win_set:
                set_legs = dict.fromkeys(players, 0)
                set_number += 1
                leg_in_set = 1
            else:
                leg_in_set += 1

    def scope(selected: list[dict]) -> dict:
        return {name: _metrics([e for e in selected if e["player"] == name], config.out_rule)
                for name in players}

    return {
        "stats_version": STATS_VERSION,
        "match_id": config.match_id,
        "players": players,
        "match": scope(entries),
        "legs": [
            {**info, "players": scope([e for e in entries if e["leg"] == info["leg"]])}
            for info in sorted(leg_info.values(), key=lambda item: item["leg"])
        ],
    }
