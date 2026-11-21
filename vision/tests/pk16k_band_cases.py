"""Fester Generatorbestand aus der Designanalyse G4/G6 (SIMULIERT)."""
from __future__ import annotations

TIP = (128.0, 70.0)
END = {'S15': (48.0, 120.0), 'S16': (128.0, 170.0), 'S20': (208.0, 120.0)}
IDS = ('S15', 'S16', 'S20')
GREY = (210, 210, 210)
TICKS = (7, 18, 30, 50)


# ---------------------------------------------------------------- Spezifikationen
def view(intervals=((0., 1.),), w=6, grow=None, tip=TIP, ends=END, shift=(0., 0.)):
    """Zeichenvorschrift einer Dartprojektion je Kamera. grow: ('sym', g) | ('one', g, side ±1)."""
    return dict(intervals=[list(i) for i in intervals], w=w, grow=grow, tip=list(tip),
                ends={c: list(e) for c, e in ends.items()}, shift=list(shift))


def spec(name, family, A, B, expect, tags=()):
    """A/B: dict Kamera -> Liste von Projektionen. expect: 1 (sicher: derselbe Dart) oder 2 (echter Folgedart)."""
    return dict(name=name, family=family, A=A, B=B, expect=expect, tags=list(tags))


def full(cams=IDS, **kw):
    return {c: [view(**kw)] for c in cams}


def merge(*parts):
    out = {c: [] for c in IDS}
    for p in parts:
        for c, vs in p.items():
            out[c].extend(vs)
    return out


PARTIAL = {'tip': ((.5, 1.),), 'flight': ((0., .5),), 'both': ((.25, .75),), 'middle': ((0., .35), (.65, 1.))}
SUBSETS = (('S15',), ('S20',), ('S15', 'S20'), ('S15', 'S16', 'S20'))


def safety_specs():
    rows = []
    for kind, iv in PARTIAL.items():
        for sub in SUBSETS:
            if kind == 'tip' and sub == ('S15', 'S16', 'S20'):
                continue   # ohne jede Spitzensicht entsteht in A kein Treffer
            A = {c: [view(intervals=iv)] if c in sub else [view()] for c in IDS}
            tags = ['review4'] if kind == 'flight' and sub in (('S15',),) else []
            tags += ['review5_hoch1'] if kind == 'both' and sub == ('S15', 'S20') else []
            rows.append(spec(f'complete-{kind}-{"+".join(sub)}', 'Ergänzung', A, full(), 1, tags))
    for grow in (('sym', 2.5), ('one', 2, 1), ('one', 3, 1), ('one', 5, 1)):
        for sub in (('S15',), ('S15', 'S20'), IDS):
            B = {c: [view(grow=grow)] if c in sub else [view()] for c in IDS}
            label = f'{grow[0]}{grow[1]}'
            tags = ['n4'] if grow[0] == 'sym' and sub == ('S15', 'S20') else []
            rows.append(spec(f'widen-{label}-{"+".join(sub)}', 'Verbreiterung', full(), B, 1, tags))
    for booked in (('S15',), ('S20',), ('S15', 'S16'), ('S15', 'S20')):
        A = {c: [view()] if c in booked else [] for c in IDS}
        rows.append(spec(f'late-from-{"+".join(booked)}', 'Spät', A, full(), 1))
    combos = [
        ('late+widen-solo', {'S15': [view()], 'S16': [], 'S20': []},
         {'S15': [view(grow=('sym', 2.5))], 'S16': [view()], 'S20': [view()]}, ['review5_hoch2']),
        ('late+complete', {'S15': [view(intervals=PARTIAL['flight'])], 'S16': [view()], 'S20': []}, full(), []),
        ('late+complete-both', {'S15': [view(intervals=PARTIAL['both'])], 'S16': [view()], 'S20': []}, full(), []),
        ('complete+widen', {'S15': [view(intervals=PARTIAL['flight'])], 'S16': [view()], 'S20': [view()]},
         {'S15': [view()], 'S16': [view()], 'S20': [view(grow=('sym', 2.5))]}, []),
        ('complete+widen-one', {'S15': [view(intervals=PARTIAL['tip'])], 'S16': [view()], 'S20': [view()]},
         {'S15': [view()], 'S16': [view(grow=('one', 3, -1))], 'S20': [view()]}, []),
        ('late2+complete-middle', {'S15': [view(intervals=PARTIAL['middle'])], 'S16': [], 'S20': [view()]},
         full(), []),
        ('late+widen-two', {'S15': [view()], 'S16': [view()], 'S20': []},
         {'S15': [view(grow=('sym', 2.5))], 'S16': [view(grow=('sym', 2.5))], 'S20': [view()]}, []),
        ('all-three-kinds', {'S15': [view(intervals=PARTIAL['both'])], 'S16': [view()], 'S20': []},
         {'S15': [view()], 'S16': [view(grow=('sym', 2.5))], 'S20': [view()]}, []),
    ]
    for name, A, B, tags in combos:
        rows.append(spec(f'combo-{name}', 'Kombination', A, B, 1, tags))
    return rows


def rotated_ends(deg):
    import math
    r = math.radians(deg)
    out = {}
    for c, e in END.items():
        vx, vy = e[0] - TIP[0], e[1] - TIP[1]
        out[c] = (TIP[0] + vx * math.cos(r) - vy * math.sin(r), TIP[1] + vx * math.sin(r) + vy * math.cos(r))
    return out


def avail_specs():
    rows = []
    vis_sets = {'alle': IDS, 'S16-verdeckt': ('S15', 'S20'), 'nur-S15': ('S15',)}
    for d in (2, 3, 4, 6, 8, 12):
        for direction in ((1., 0.), (0., 1.)):
            for vis, cams in vis_sets.items():
                shift = (d * direction[0], d * direction[1])
                B = merge(full(), {c: [view(shift=shift)] for c in cams})
                cls = 'nah ≤4 mm' if d <= 4 else 'mittel 6–12 mm'
                rows.append(spec(f'near-{d}mm-{"x" if direction[0] else "y"}-{vis}', cls, full(), B, 2))
    for deg in (20, 35):
        for vis, cams in (('alle', IDS), ('nur-S15', ('S15',))):
            B = merge(full(), {c: [view(shift=(3., 0.), ends={k: (e[0] + 3, e[1]) for k, e in rotated_ends(deg).items()})]
                               for c in cams})
            rows.append(spec(f'near-3mm-lean{deg}-{vis}', 'nah, andere Neigung', full(), B, 2))
    for d in (25, 40, 60):
        for vis, cams in (('alle', IDS), ('nur-S15', ('S15',))):
            B = merge(full(), {c: [view(shift=(d, 0.))] for c in cams})
            rows.append(spec(f'far-{d}mm-{vis}', 'fern ≥25 mm', full(), B, 2))
    for cam in IDS:
        for lateral in (0., 25.):
            e = END[cam]
            vx, vy = e[0] - TIP[0], e[1] - TIP[1]
            n = (-vy / (vx * vx + vy * vy) ** .5, vx / (vx * vx + vy * vy) ** .5)
            a = (e[0] + .02 * vx + lateral * n[0], e[1] + .02 * vy + lateral * n[1])
            b = (e[0] + .70 * vx + lateral * n[0], e[1] + .70 * vy + lateral * n[1])
            seg = view(tip=a, ends={cam: b})
            name = f'axial-end-{cam}' if not lateral else f'axial-end-{cam}-control25'
            tags = ['review5_mittel'] if cam == 'S16' and not lateral else []
            rows.append(spec(name, 'axial am Schaftende, eine Kamera', full(), merge(full(), {cam: [seg]}), 2, tags))
    return rows


def droop_specs():
    """Derselbe Dart dreht sich um seine Spitze (Nachsacken/Wackeln) in 1/2/3 Kameras, mit und ohne Verbreiterung."""
    rows = []
    for deg in (1.5, 3., 6.):
        rot = rotated_ends(deg)
        for sub in (('S15',), ('S15', 'S20'), IDS):
            B = {c: [view(ends={**END, c: rot[c]})] if c in sub else [view()] for c in IDS}
            rows.append(spec(f'droop-{deg:g}deg-{"+".join(sub)}', 'Drehung um Spitze', full(), B, 1))
    return rows


# ---------------------------------------------------------------- Zeichnen
def render(phase_spec, index, original):
    import cv2
    import numpy as np
    frames = original('empty', index)
    for cid in IDS:
        for v in phase_spec.get(cid, []):
            tip = np.add(v['tip'], v['shift'])
            end = np.add(v['ends'][cid], v['shift'])
            vec = end - tip
            unit = vec / max(float(np.hypot(*vec)), 1e-9)
            normal = np.array([-unit[1], unit[0]])
            for a, b in v['intervals']:
                p, q = tip + a * vec, tip + b * vec
                w = v['w']
                if v['grow'] and v['grow'][0] == 'sym':
                    w = int(round(w + 2 * v['grow'][1]))
                cv2.line(frames[cid], tuple(np.round(p).astype(int)), tuple(np.round(q).astype(int)), GREY, w)
                if v['grow'] and v['grow'][0] == 'one':
                    g, side = v['grow'][1], v['grow'][2]
                    off = side * normal * (v['w'] / 2 + g / 2)
                    cv2.line(frames[cid], tuple(np.round(p + off).astype(int)), tuple(np.round(q + off).astype(int)),
                             GREY, int(g))
    return frames


def twin_specs():
    """probe_twins.py plus jede verbleibende Sicherheitsgrenze aus G4.

    Partner wird unabhängig als paralleler Dart gezeichnet, nicht als Kopie
    des Wachstumsbilds. Kappenrasterung kann wenige Pixel unterscheiden.
    """
    import copy
    import numpy as np
    names = {f'widen-one{g}-{cams}' for g in (2, 3, 5)
             for cams in ('S15', 'S15+S20', 'S15+S16+S20')}
    names.add('combo-complete+widen-one')
    pairs = []
    for a in safety_specs():
        if a['name'] not in names:
            continue
        b = copy.deepcopy(a)
        b.update(name='parallel-twin-' + a['name'], expect=2)
        for cid, views in b['B'].items():
            for v in list(views):
                if v['grow'] and v['grow'][0] == 'one':
                    _, g, side = v['grow']
                    vec = np.subtract(v['ends'][cid], v['tip'])
                    unit = vec / np.hypot(*vec)
                    normal = np.array([-unit[1], unit[0]])
                    v['grow'] = None
                    parallel = copy.deepcopy(v)
                    parallel['shift'] = list(side * normal * g)
                    views.append(parallel)
        pairs.append((a, b))
    far = (128., 240.)
    a = spec('truncated-S16-becomes-full', 'Zwilling', full(),
             {**full(), 'S16': [view(ends={**END, 'S16': far})]}, 1)
    b = next(s for s in avail_specs() if s['name'] == 'axial-end-S16')
    pairs.append((a, b))
    return pairs


SOLO_FAMILY = 'Vervollständigung Einzelsicht'
# Review 6 HOCH 1: K nur in einer Kamera gebucht, Spitze verdeckt (a > 0) bzw. nur das
# Spitzenstück sichtbar (0, f); danach wird dieselbe Sicht vollständig, optional mit späten Sichten.
SOLO_INTERVALS = ((.25, .75), (.5, 1.), (.3, 1.), (.15, 1.), (0., .3), (0., .4), (0., .5), (0., .6))


def _unit_normal(cid):
    import math
    vx, vy = END[cid][0] - TIP[0], END[cid][1] - TIP[1]
    n = math.hypot(vx, vy)
    return (vx / n, vy / n), (-vy / n, vx / n)


def solo_completion_specs():
    """Vervollständigung einer Einzelsicht (Physik: derselbe Dart → nie zweite Buchung) und echte Folgedarts."""
    rows = []
    for cid in IDS:
        for iv in SOLO_INTERVALS:
            A = full((cid,), intervals=(iv,))
            for late in (False, True):
                B = full() if late else full((cid,))
                rows.append(spec(f'solo-complete-{cid}-{iv[0]:g}-{iv[1]:g}{"-late" if late else ""}',
                                 SOLO_FAMILY, A, B, 1, ['review6_hoch1']))
    for cid in IDS:
        A = full((cid,), intervals=((.5, 1.),))
        (ux, uy), (nx, ny) = _unit_normal(cid)
        # Echter Folgedart fern (alle Kameras) bzw. quer neben der K-Geraden (nur diese Kamera).
        rows.append(spec(f'solo-follow-far40-{cid}', SOLO_FAMILY, A, merge(A, full(shift=(40., 0.))), 2))
        rows.append(spec(f'solo-follow-lateral25-{cid}', SOLO_FAMILY, A,
                         merge(A, {cid: [view(shift=(25 * nx, 25 * ny))]}), 2))
        if cid == 'S16':
            continue   # Bild zu kurz für eine Vereinigung > L_max auf der S16-Achse
        far = END[cid]
        # Kollinear vor der Spitze, nur diese Kamera: Vereinigung mit der gebuchten Achse > L_max (180 px).
        a = (far[0] - 150 * ux, far[1] - 150 * uy)
        b = (far[0] - 195 * ux, far[1] - 195 * uy)
        rows.append(spec(f'solo-follow-axial-beyond-{cid}', SOLO_FAMILY, A,
                         merge(A, {cid: [view(tip=a, ends={cid: b})]}), 2))
        # Kollinear vor der Spitze innerhalb L_max, nur diese Kamera: Zwilling der Vervollständigung → P-B2 Sperre.
        a = (TIP[0] - 15 * ux, TIP[1] - 15 * uy)
        b = (TIP[0] - 45 * ux, TIP[1] - 45 * uy)
        rows.append(spec(f'solo-follow-axial-front-{cid}', SOLO_FAMILY, A,
                         merge(A, {cid: [view(tip=a, ends={cid: b})]}), 2, ['p_b2']))
    return rows
