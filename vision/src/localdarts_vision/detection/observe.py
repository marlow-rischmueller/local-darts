"""PK-05 Teil a und c: Dart aus Vorher-/Nachher-Bild einer Kamera."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..calibration import CameraCalibration
from .config import DetectionConfig

Point = tuple[float, float]


@dataclass(frozen=True)
class CameraObservation:
    camera_id: str
    found: bool
    reason: str
    area_px: int
    tip_px: Point | None
    axis_px: tuple[Point, Point] | None
    tip_mm: Point | None
    axis_mm: tuple[Point, Point] | None
    ambiguous: bool = False       # mehrere überlagerte Strukturen: nie SICHER
    tip_ambiguous: bool = False   # Spitzenende unklar: Spitze nur über Achsenschnitt anderer Kameras
    texture_unknown: bool = False  # Texturprüfung nicht aussagekräftig (Sättigung, konstante Werte): nie SICHER
    end_a_mm: Point | None = None  # beide Achsenenden in der Boardebene; die Fusion wählt das Ende per Konsens
    end_b_mm: Point | None = None
    end_a_width_px: float = 0.0
    end_b_width_px: float = 0.0
    axis_endpoint_error_mm: tuple[float, float] = (0.0, 0.0)  # Querfehler an axis_mm[0/1]; exakte Eingaben: 0
    elongation: float = 0.0        # Länge / mittlere Breite der Struktur im Bild; klein: Dart zeigt zur Kamera
    core_width_mm: float = 0.0     # Breite des Dartkörpers vor dem Flight, quer zur Blickrichtung

    merged_components: int = 1     # Anzahl tatsächlich gruppierter Maskenkomponenten
    max_join_gap_px: float = 0.0    # größte überbrückte Lücke entlang der Suchachse (Bildpixel)
    grouping_limited: bool = False  # Arbeitsbudget überschritten: keine Gruppierung, nie SICHER


def _fail(cid: str, reason: str, area: int = 0) -> CameraObservation:
    return CameraObservation(cid, False, reason, int(area), None, None, None, None)


def _foreground(before: np.ndarray, after: np.ndarray, config: DetectionConfig):
    """Differenzevidenz mit dem bisherigen quadratischen Schließkern."""
    diff = cv2.absdiff(after, before)
    if diff.ndim == 3:
        diff = cv2.max(cv2.max(diff[..., 0], diff[..., 1]), diff[..., 2])
    mask = (diff >= config.diff_threshold).astype(np.uint8)
    k = max(1, int(config.close_kernel_px))
    if k > 1:
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    return mask


def _close_along_axis(mask, before, after, config, fit=None):
    """Schmale Längslücken verbinden, ohne den quadratischen Quer-Schließradius zu erhöhen.

    Vorläufige Achse der Hauptkomponente; Linienkern mit doppeltem bisherigen
    Radius (bei 5x5: 9 Pixel). Keine neue an Labels angepasste Längenschwelle.
    Jedes angebundene Stück ab `tip_piece_min_px` braucht eigene Texturevidenz: Erhält es den Boardzustand,
    unterbleibt seine Anbindung, unklare Textur meldet Zweifel. Kleinere Stücke zählen nur innerhalb der Struktur.
    """
    if cv2.countNonZero(mask) > config.max_area_px:
        return mask, False, None  # große Abdeckung/Lichtwechsel braucht keinen aufwendigen Achsfit
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count < 2 or config.close_kernel_px <= 1:
        return mask, False, None
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[best, cv2.CC_STAT_AREA] < config.min_area_px:
        return mask, False, None
    ys, xs = np.nonzero(labels == best)
    if fit is None:
        fit = _fit_axis(np.column_stack([xs, ys]).astype(float), config)
    if fit is None:
        return mask, False, None
    radius = int(config.close_kernel_px) - 1
    kernel = np.zeros((2 * radius + 1, 2 * radius + 1), np.uint8)
    start = tuple(np.round(radius - radius * fit[1]).astype(int))
    end = tuple(np.round(radius + radius * fit[1]).astype(int))
    cv2.line(kernel, start, end, 1)
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    _, joined = cv2.connectedComponents(closed, connectivity=8)
    main = np.bincount(joined[ys, xs])[1:].argmax() + 1
    rows, cols = np.nonzero((joined == main) & (labels != best) & (labels != 0))
    order = np.argsort(labels[rows, cols], kind="stable")
    rows, cols = rows[order], cols[order]
    found, starts = np.unique(labels[rows, cols], return_index=True)
    members = [(int(label), r, k) for label, r, k in zip(found, np.split(rows, starts[1:]), np.split(cols, starts[1:]))]
    along = lambda rows, cols: (np.column_stack([cols, rows]) - fit[0]) @ fit[1]
    reach = along(ys, xs)
    low, high = reach.min(), reach.max()
    removed = np.zeros(count, np.uint8)
    doubtful = False
    for label, rows, cols in members:
        if len(rows) < config.tip_piece_min_px:
            continue
        state = _texture_state(before, after, rows, cols, config)
        removed[label] = state == "kept"
        doubtful |= state == "unknown"
        if state != "kept":
            reach = along(rows, cols)
            low, high = min(low, reach.min()), max(high, reach.max())
    for label, rows, cols in members:  # Restpixel füllen Lücken, verlängern die Struktur aber nie
        if len(rows) < config.tip_piece_min_px:
            removed[label] = not low <= along(rows, cols).mean() <= high
    if removed.any():  # Vollbild-Labels nur hier: Der Normalfall bleibt schnell
        gone = removed[labels]
        closed = cv2.morphologyEx(mask & (1 - gone), cv2.MORPH_CLOSE, kernel) | gone
    return closed, doubtful, fit


def _dart_length_px(calibration, centre, config):
    """Physische Länge mit dem unverkürzten lokalen Maßstab in Bildpixel umrechnen.

    Der größte Bildmaßstab entspricht der Richtung quer zum flachen Blick.
    Die Rückprojektion entlang der Dartachse in die Boardebene wäre hier falsch:
    der Dart steht aus der Ebene heraus. Die Kalibrierung enthält keine volle
    3D-Pose; 180 statt etwa 150 mm lässt eine begrenzte Perspektivreserve.
    """
    origin = calibration.to_image([(0., 0.)])[0]
    points = np.asarray([centre, origin])
    offsets = np.array([[.5, 0], [-.5, 0], [0, .5], [0, -.5]])
    mm = calibration.to_board((points[:, None, :] + offsets).reshape(-1, 2)).reshape(2, 4, 2)
    jac = np.stack([mm[:, 0] - mm[:, 1], mm[:, 2] - mm[:, 3]], axis=2)
    scales = np.linalg.svd(jac, compute_uv=False)[:, -1]
    return config.max_dart_length_mm / max(float(scales.min()), 1e-9)


def _group_pieces(labels, stats, best, before, after, calibration, config, raw=None, main_fit=None, short_only=False):
    """Eine gemeinsame Gruppe, ohne erfundene Brückenpixel oder Endpunkte.

    Jede längliche Komponente kann die Suchachse liefern, auch ein kleines
    Barrel neben einem großen runden Flight. Nur längs getrennte, quer passende
    Stücke zählen; der gemeinsame Fit und alle bisherigen Gabel-/Breitenregeln
    prüfen danach die tatsächlichen Pixel. Unbenutzte Labels bleiben sichtbar.
    """
    def pixels(label):
        x, y, w, h = stats[label, :4]
        rows, cols = np.nonzero(labels[y:y+h, x:x+w] == label)
        return np.column_stack([cols+x, rows+y]).astype(float)

    main = pixels(best)
    if not config.axis_close:
        return main, {best}, False, 0., False, main_fit
    if short_only and len(main) < config.min_area_px:
        return main, {best}, False, 0., False, main_fit
    evidence = main.astype(int)
    if raw is not None:
        evidence = evidence[raw[evidence[:, 1], evidence[:, 0]] != 0]
    main_state = _texture_state(before, after, evidence[:, 1], evidence[:, 0], config)
    main_doubt = main_state == "unknown"
    centre = main.mean(axis=0)
    limit = _dart_length_px(calibration, centre, config)
    short_tip = short_outward = short_normal = None
    if short_only:
        main_fit = _fit_axis(main, config) if main_fit is None else main_fit
        own_ends = None if main_fit is None else _choose_tip_end(main, *main_fit[:4], main_fit[6], calibration, config)
        if own_ends is None:
            return main, {best}, main_doubt, 0., False, main_fit
        sign = own_ends[0]
        short_tip = main_fit[0]+(main_fit[2] if sign == 1 else main_fit[3])*main_fit[1]
        short_outward = -sign*main_fit[1]
        short_normal = np.array([-short_outward[1], short_outward[0]])
    pieces = {best: main}
    for label in range(1, len(stats)):
        if label == best or stats[label, cv2.CC_STAT_AREA] < config.tip_piece_min_px:
            continue
        x, y, w, h = stats[label, :4]
        if short_only:
            box = np.array([[x,y], [x+w-1,y], [x,y+h-1], [x+w-1,y+h-1]])-short_tip
            t, n = box @ short_outward, box @ short_normal
            if t.max() < 0 or t.min() > config.tip_band_len_px or n.max() < -config.tip_band_px or n.min() > config.tip_band_px:
                continue
        nearest = np.clip(centre, [x, y], [x+w-1, y+h-1])
        if not short_only and np.linalg.norm(nearest-centre) > limit:
            continue
        p = pixels(label)
        if short_only or np.linalg.norm(p.mean(axis=0)-centre) <= limit:
            pieces[label] = p
            if len(pieces) > config.max_group_pieces:
                return main, {best}, True, 0., True, main_fit
    # Labelreihenfolge ist auch bei gleich großen Gruppen der bisherige Tie-Break.
    pieces = dict(sorted(pieces.items()))
    if len(pieces) == 1:
        return main, {best}, main_doubt, 0., False, main_fit
    fits = {} if main_fit is None else {best: main_fit}
    states = {best: main_state}
    supports = {}

    def axis(label):
        if label not in fits:
            fits[label] = _fit_axis(pieces[label], config)
        return fits[label]

    def texture(label):
        if label not in states:
            p = pieces[label].astype(int)
            if raw is not None:
                p = p[raw[p[:, 1], p[:, 0]] != 0]
            states[label] = _texture_state(before, after, p[:, 1], p[:, 0], config)
        return states[label]

    def body(label):
        if label not in supports:
            supports[label] = _body_support(pieces[label], axis(label), config)
        return supports[label]

    chosen = (main, {best}, main_doubt, 0., False, main_fit)
    score = len(main)
    examined = set()
    conflicting_sequence = False
    rejected_short_candidate = False
    ids = np.array(list(pieces))
    boxes = stats[ids, :4]
    xy, end = boxes[:, :2], boxes[:, :2]+boxes[:, 2:]-1
    corners = np.stack([xy, np.column_stack([end[:, 0], xy[:, 1]]),
                        np.column_stack([xy[:, 0], end[:, 1]]), end], axis=1)
    seeds = [(best, True)] if short_only else [(i, False) for i in pieces]
    for seed, short_candidate in seeds:
        # Eine Suchachse braucht selbst mindestens die bisherige Mindestfläche.
        # Ein schmaler Restfleck darf einem großen runden Flight keine Richtung
        # erfinden; kleine Spitzenstücke können einer gestützten Achse folgen.
        if len(pieces[seed]) < config.min_area_px or texture(seed) == "kept":
            continue
        fit = axis(seed)
        if (fit is None
                or fit[4] < config.hough_min_length_px or fit[4] / fit[5] < config.min_elongation):
            continue
        c, u = fit[:2]
        v = np.array([-u[1], u[0]])
        seed_ends = _choose_tip_end(pieces[seed], *fit[:4], fit[6], calibration, config) if short_candidate else None
        if short_candidate and seed_ends is None:
            continue
        intervals = {}
        bounds = (corners-c) @ v
        spans = np.ptp(bounds, axis=1)+1.
        band0 = max(config.tip_band_px, fit[5])
        limits = np.where(spans > config.shaft_width_factor*fit[5], band0,
                          np.maximum(band0, spans/4))
        possible = (bounds.min(axis=1) <= limits) & (bounds.max(axis=1) >= -limits)
        for label in ids[possible]:
            p = pieces[label]
            q = p-c
            t, n = q @ u, q @ v
            if short_candidate:
                sign = seed_ends[0]
                tip_t = fit[2] if sign == 1 else fit[3]
                outward = (tip_t-t)*sign
                inside = (outward >= 0.) & (outward <= config.tip_band_len_px) & (np.abs(n) <= config.tip_band_px)
                if (label == best or inside.mean() >= config.tip_piece_inside) and texture(label) != "kept":
                    intervals[label] = (float(t.min()), float(t.max()))
                continue
            width = float(np.ptp(n)) + 1.
            # Ein Flight darf breit sein und die Achse im belegten Umriss
            # schneiden. Ein schmaler Körper liegt im engen Dartband.
            band = max(config.tip_band_px, fit[5], width/4)
            wide = width > config.shaft_width_factor*fit[5]
            if label != seed and ((not wide and abs(float((n.min()+n.max())/2)) > band)
                                  or (wide and (n.min() > max(config.tip_band_px, fit[5])
                                               or n.max() < -max(config.tip_band_px, fit[5])))):
                continue
            if texture(label) == "kept":
                continue
            other = axis(label)
            if (label != seed and not wide and other is not None and other[4]/other[5] >= config.min_elongation):
                # Beide Enden einer schlanken Komponente müssen zur Geraden
                # passen; ein kreuzender zweiter Schaft darf nicht verschwinden.
                ends = (other[0] + np.array([other[2], other[3]])[:, None]*other[1] - c) @ v
                if np.max(np.abs(ends)) > max(config.tip_band_px, fit[5], other[5]):
                    continue
            intervals[label] = (float(t.min()), float(t.max()))
        if seed not in intervals:
            continue  # ein gekrümmter Rest liefert keine gestützte Suchachse
        members = {seed}
        low, high = intervals[seed]
        gap = 0.
        while True:
            options = []
            for label, (a, b) in intervals.items():
                if label in members:
                    continue
                distance = max(low-b, a-high, 0.)
                # Längs überlappende, getrennte Flächen sind zwei Äste und
                # werden nicht nachträglich zu einer einzigen Struktur erklärt.
                overlap = min(high, b)-max(low, a)
                if (overlap > config.slice_px or distance > config.join_gap_fraction*limit
                        or distance > config.join_gap_support_ratio*min(high-low, b-a)
                        or max(high, b)-min(low, a) > limit):
                    continue
                if texture(label) != "kept":
                    options.append((distance, -len(pieces[label]), label))
            if not options:
                break
            distance, _, label = min(options)
            members.add(label)
            a, b = intervals[label]
            low, high = min(low, a), max(high, b)
            gap = max(gap, distance)
        if short_candidate:
            members = set(intervals)
            ordered = sorted(intervals.values())
            end = ordered[0][1]
            gap = 0.
            for a, b in ordered[1:]:
                gap = max(gap, a-end)
                end = max(end, b)
        if len(members) < 2:
            continue
        key = frozenset(members)
        if key in examined:
            continue  # Fit und Evidenz hängen nur von den Stücken ab, nicht vom Startseed
        examined.add(key)
        pts = np.vstack([pieces[i] for i in sorted(members)])
        if len(pts) <= score:
            continue
        refit = _fit_axis(pts, config)
        if refit is None:
            continue
        if refit[4] > limit or refit[4]/refit[5] < config.min_elongation:
            if short_candidate and _choose_tip_end(pts, *refit[:4], refit[6], calibration, config) is not None:
                rejected_short_candidate = True
            continue
        if short_candidate:
            body_labels = {i for i in members if body(i) is not None}
        else:
            normal = np.array([-refit[1][1], refit[1][0]])
            narrow_width = min(axis(i)[5] for i in members if axis(i) is not None)
            evidence_parts = []
            body_labels = set()
            for i in members:
                q = pieces[i]-refit[0]
                across = np.ptp(q @ normal)+1.
                if (across > config.shaft_width_factor*narrow_width
                        and np.ptp(q @ refit[1]) < across):
                    continue  # breite Queransicht des Flights, keine eigene Schaftachse
                evidence = body(i)
                if evidence is not None:
                    evidence_parts.append(evidence)
                    body_labels.add(i)
            if not evidence_parts:
                continue
            body_fit = _fit_axis(np.vstack([e[0] for e in evidence_parts]), config)
            if body_fit is not None:
                c_body, u_body = body_fit[:2]
                normal = np.array([-u_body[1], u_body[0]])
                if any(np.max(np.abs((centers-c_body) @ normal)) > max(config.tip_band_px, body_width)
                       for centers, body_width in evidence_parts):
                    continue
                t, n = (pts-c_body) @ u_body, (pts-c_body) @ normal
                low, high = _robust_ends(t, config)
                length = high-low
                refit = (c_body, u_body, low, high, length, len(pts)/max(length, 1.),
                         widths_sign(t, n, low, high, config))
        if refit[4] > limit or refit[4]/refit[5] < config.min_elongation:
            continue  # ein vorhandener Schaft darf nicht zugunsten eines Nachbarstücks verschwinden
        ends = _choose_tip_end(pts, *refit[:4], refit[6], calibration, config)
        if ends is None:
            continue
        if not _single_flight_sequence(pts, refit, ends[0], config):
            conflicting_sequence = True
            rejected_short_candidate |= short_candidate
            continue  # zwei Breitenfolgen dürfen nicht als ein Dart verschwinden
        near_width, far_width = (ends[3], ends[4]) if ends[0] == 1 else (ends[4], ends[3])
        if near_width > config.end_width_ratio*far_width:
            tip_t = refit[2] if ends[0] == 1 else refit[3]
            tip_label = min(members, key=lambda i: float(np.min(np.abs((pieces[i]-refit[0]) @ refit[1]-tip_t))))
            if tip_label not in body_labels:
                rejected_short_candidate |= short_candidate
                continue  # Plausibilität allein macht aus dem breiten Flightende keine Spitze
        chosen = pts, members, any(texture(i) == "unknown" for i in members), gap, False, refit
        score = len(pts)
    pts, members, doubtful, gap, limited, fitted = chosen
    if short_only and len(members) == 1 and rejected_short_candidate:
        return np.empty((0, 2)), members, True, gap, limited, None
    doubtful |= conflicting_sequence or any(texture(i) == "unknown" for i in members)
    for i in sorted(members, key=lambda i: (i != best, i)):
        if doubtful:
            break  # reine ODER-Prüfungen: ein vorhandener Zweifel kann nicht mehr wachsen oder gelöscht werden
        p, f = pieces[i], axis(i)
        if f is not None:
            own_ends = _choose_tip_end(p, *f[:4], f[6], calibration, config)
            own_sign = f[6] if own_ends is None else own_ends[0]
            tip_t = f[2] if own_sign == 1 else f[3]
            doubtful |= _tip_zone_keeps_board(before, after, p, f[0], f[1], tip_t, own_sign, config)
    # Kein Qualitätsgewinn aus der neuen langen Suche: Nur genau die kurze,
    # einseitige Spitzenzuordnung der Baseline darf ihre bisherige Qualität
    # behalten. Das ist ein Qualitätsveto, kein zweiter Such-/Anbindepfad.
    assignment_doubt = len(members) > 1
    if assignment_doubt and best in members:
        f = axis(best)
        ends = None if f is None else _choose_tip_end(main, *f[:4], f[6], calibration, config)
        if ends is not None:
            sign = ends[0]
            tip = f[0]+(f[2] if sign == 1 else f[3])*f[1]
            outward = -sign*f[1]
            normal = np.array([-outward[1], outward[0]])
            eligible = set()
            for i, p in pieces.items():
                if i == best:
                    continue
                t, n = (p-tip) @ outward, (p-tip) @ normal
                inside = (t >= 0.) & (t <= config.tip_band_len_px) & (np.abs(n) <= config.tip_band_px)
                if inside.mean() >= config.tip_piece_inside and texture(i) != "kept":
                    eligible.add(i)
            second = max(config.min_second_area_px, config.second_area_fraction*len(main))
            assignment_doubt = (members != eligible | {best}
                                or any(len(pieces[i]) >= second for i in members-{best}))
    if not (doubtful or assignment_doubt) and len(members) > 1:
        # Eigene vollständige Dartformen bleiben zwei Objekte, auch wenn ihr
        # Breitenmaßstab verschieden ist und beide ins kurze Band passen.
        complete = 0
        for i in members:
            complete += _complete_dart_piece(pieces[i], config, axis(i))
            if complete > 1:
                assignment_doubt = True
                break
    chosen = pts, members, doubtful or assignment_doubt, gap, limited, fitted if fitted is not None else fits.get(best)
    return chosen


def _single_flight_sequence(pts, fit, sign, config):
    """Ein breites Flightende; kein zweiter Flight hinter belegtem schmalem Körper."""
    c, u, low, high, length = fit[:5]
    t, n = (pts-c) @ u, (pts-c) @ np.array([-u[1], u[0]])
    bins = max(3, int(length/config.slice_px))
    idx = np.clip(((t-low)/length*bins).astype(int), 0, bins-1)
    mn, mx = np.full(bins, np.inf), np.full(bins, -np.inf)
    np.minimum.at(mn, idx, n)
    np.maximum.at(mx, idx, n)
    occupied = np.isfinite(mn)
    widths = np.where(occupied, mx-mn+1., 0.)
    if sign == -1:
        widths, occupied = widths[::-1], occupied[::-1]
    narrow = float(np.percentile(widths[occupied], config.core_quantile))
    broad = widths > config.shaft_width_factor*narrow
    peaks = np.flatnonzero(broad)
    if len(peaks) == 0:
        return True  # ohne belegten Flight bleibt die Gruppenzuordnung unsicher
    between = occupied[peaks[0]:peaks[-1]+1] & ~broad[peaks[0]:peaks[-1]+1]
    positions = np.flatnonzero(between)
    runs = np.split(positions, np.flatnonzero(np.diff(positions) != 1)+1)
    return max(map(len, runs))*length/bins < config.hough_min_length_px


def _complete_dart_piece(pts, config, fit=None):
    """Eigenständige Flight-plus-Körper-Folge, nicht bloß ein breites Barrel."""
    fit = _fit_axis(pts, config) if fit is None else fit
    support = _body_support(pts, fit, config)
    if support is None:
        return False
    across = (pts-fit[0]) @ np.array([-fit[1][1], fit[1][0]])
    return bool(np.ptp(across)+1. > config.shaft_width_factor*support[1])


def _body_support(pts, fit, config):
    """Belegte schmale Körperachse; eine bloße Flightfläche liefert keine.

    Abschnittsmitten wie im Achsfit. Bei Breitenkontrast zählt ein durchgehender
    schmaler Lauf mit dem schon geforderten Schaft-Mindestlängenanteil. Ohne
    Kontrast muss auch Länge/maximale Breite länglich sein, nicht nur Länge/
    mittlere Breite (eine dünne Queransicht des Flights reicht dafür nicht).
    """
    if fit is None:
        return None
    c, u, low, high, length = fit[:5]
    v = np.array([-u[1], u[0]])
    t, n = (pts-c) @ u, (pts-c) @ v
    bins = max(3, int(length/config.slice_px))
    idx = np.clip(((t-low)/length*bins).astype(int), 0, bins-1)
    mn, mx = np.full(bins, np.inf), np.full(bins, -np.inf)
    np.minimum.at(mn, idx, n)
    np.maximum.at(mx, idx, n)
    occupied = np.isfinite(mn)
    widths = np.where(occupied, mx-mn+1., 0.)
    typical = float(np.percentile(widths[occupied], config.core_quantile))
    if widths.max() <= config.shaft_width_factor*typical:
        if length/widths.max() < config.min_elongation:
            return None
        return c+np.array([low, high])[:, None]*u, fit[5]
    narrow = np.flatnonzero(occupied & (widths <= config.shaft_width_factor*typical))
    runs = np.split(narrow, np.flatnonzero(np.diff(narrow) != 1)+1)
    run = max(runs, key=len)
    if len(run)/bins < config.shaft_min_fraction:
        return None
    tc = low+(run+.5)*length/bins
    centers = c+tc[:, None]*u+((mn[run]+mx[run])/2)[:, None]*v
    return centers, typical


def _fit_axis(pts: np.ndarray, config: DetectionConfig):
    """Liefert (Mittelpunkt, Richtung, tmin, tmax, Länge, mittlere Breite, Spitzenende +1/-1) oder None.
    (Letzter Wert: Spitze am kleinen t = +1, sonst -1.)"""
    if config.axis_method == "hough":
        return _fit_axis_hough(pts, config)
    if config.axis_method != "pca":
        raise ValueError(f"Unbekanntes Achsenverfahren: {config.axis_method}")
    c = pts.mean(axis=0)
    q = pts - c
    _, vecs = np.linalg.eigh(np.cov(q.T))
    u = vecs[:, 1]
    for _ in range(2):
        v = np.array([-u[1], u[0]])
        t, n = q @ u, q @ v
        tmin, tmax = float(t.min()), float(t.max())
        length = tmax - tmin
        if length < 3.0:
            return None
        nb = max(3, int(length / config.slice_px))
        idx = np.minimum(((t - tmin) / length * nb).astype(int), nb - 1)
        cnt = np.bincount(idx, minlength=nb)
        sum_n = np.bincount(idx, weights=n, minlength=nb)
        mn = np.full(nb, np.inf)
        mx = np.full(nb, -np.inf)
        np.minimum.at(mn, idx, n)
        np.maximum.at(mx, idx, n)
        ok = cnt > 0
        centers = np.zeros(nb)
        centers[ok] = (mn[ok] + mx[ok]) / 2.0
        widths = np.zeros(nb)
        widths[ok] = mx[ok] - mn[ok] + 1.0
        tc = tmin + (np.arange(nb) + 0.5) * length / nb
        e = max(1, int(round(nb * config.end_fraction)))
        w_lo = widths[:e][ok[:e]].mean() if ok[:e].any() else np.inf
        w_hi = widths[-e:][ok[-e:]].mean() if ok[-e:].any() else np.inf
        sign = 1 if w_lo <= w_hi else -1      # +1: Spitze am kleinen t
        tip_w = min(w_lo, w_hi)
        order = np.arange(nb) if sign == 1 else np.arange(nb)[::-1]
        frac = (np.arange(nb) + 0.5) / nb if sign == 1 else 1.0 - (np.arange(nb) + 0.5) / nb
        use = ok & ((frac <= config.shaft_min_fraction) | (widths <= config.shaft_width_factor * max(tip_w, 1.0)))
        if use.sum() < 2:
            use = ok
        if use.sum() < 2:
            return None
        # Gerade n = a + b t durch die Abschnittsmitten
        b, a = np.polyfit(tc[use], centers[use], 1)
        u_new = u + b * v
        u_new /= np.linalg.norm(u_new)
        c = c + a * v
        q = pts - c
        u = u_new
    t = q @ u
    v = np.array([-u[1], u[0]])
    n = q @ v
    tmin, tmax = _robust_ends(t, config)
    length = tmax - tmin
    return c, u, tmin, tmax, length, float(len(pts)) / max(length, 1.0), widths_sign(t, n, tmin, tmax, config)


def _fit_axis_hough(pts, config):
    """Probabilistische Hough-Suche auf dem morphologischen Mittellinienskelett.

    Der längste gestützte Linienzug gewinnt (deterministische Tie-Breaks).
    Das Skelett verhindert, dass eine Barrel-Außenkante als Schaftachse gilt.
    Enden und Sicherheitsprüfungen sind mit PCA identisch.
    """
    origin = np.floor(pts.min(axis=0)).astype(int) - 1
    local = np.round(pts - origin).astype(int)
    width, height = local.max(axis=0) + 2
    mask = np.zeros((height, width), np.uint8)
    mask[local[:, 1], local[:, 0]] = 255
    skeleton = np.zeros_like(mask)
    cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    while cv2.countNonZero(mask):
        eroded = cv2.erode(mask, cross)
        skeleton |= cv2.subtract(mask, cv2.dilate(eroded, cross))
        mask = eroded
    lines = cv2.HoughLinesP(skeleton, 1, np.deg2rad(config.hough_theta_deg),
                            config.hough_votes, minLineLength=config.hough_min_length_px,
                            maxLineGap=config.hough_max_gap_px)
    if lines is None:
        return None
    candidates = lines[:, 0].astype(float)
    chosen = min(candidates, key=lambda a: (-np.linalg.norm(a[2:] - a[:2]), tuple(a)))
    a, b = chosen[:2] + origin, chosen[2:] + origin
    c = (a + b) / 2
    u = (b - a) / np.linalg.norm(b - a)
    q = pts - c
    t, n = q @ u, q @ np.array([-u[1], u[0]])
    tmin, tmax = _robust_ends(t, config)
    length = tmax - tmin
    if length < config.slice_px:
        return None
    return c, u, tmin, tmax, length, len(pts) / length, widths_sign(t, n, tmin, tmax, config)


def _robust_ends(t: np.ndarray, config: DetectionConfig) -> tuple[float, float]:
    """Ende der Struktur nach Mindestbelegung: Ein einzelnes Rest- oder Schattenpixel verschiebt es nicht."""
    start = float(t.min())
    counts = np.bincount((t - start).astype(int))
    window = min(3, len(counts))
    occupied = np.nonzero(np.convolve(counts, np.ones(window, int), "valid") >= config.end_min_px)[0]
    if len(occupied) == 0:
        return start, float(t.max())
    return start + float(occupied[0]), min(float(t.max()), start + float(occupied[-1] + window))


def widths_sign(t, n, tmin, tmax, config) -> int:
    """Spitzenende nach dem endgültigen Fit: schmaleres Ende (+1: kleines t)."""
    length = tmax - tmin
    e = config.end_fraction * length
    lo, hi = t <= tmin + e, t >= tmax - e
    w_lo = np.ptp(n[lo]) if lo.any() else np.inf
    w_hi = np.ptp(n[hi]) if hi.any() else np.inf
    return 1 if w_lo <= w_hi else -1


def _structure_residual(pts, c, u, tmin, tmax, sign, config) -> float:
    """Anteil der Pixel im Schaftbereich, die weit außerhalb eines Dart-Bandes liegen (zweite Struktur)."""
    v = np.array([-u[1], u[0]])
    q = pts - c
    t, n = q @ u, q @ v
    length = tmax - tmin
    s = (t - tmin) if sign == 1 else (tmax - t)
    nb = max(3, int(length / config.slice_px))
    idx = np.clip((s / length * nb).astype(int), 0, nb - 1)
    mn = np.full(nb, np.inf)
    mx = np.full(nb, -np.inf)
    np.minimum.at(mn, idx, n)
    np.maximum.at(mx, idx, n)
    widths = np.where(np.isfinite(mn), mx - mn + 1.0, 0.0)
    e = max(1, int(nb * config.end_fraction))
    tip_w = max(float(widths[:e][widths[:e] > 0].mean()) if (widths[:e] > 0).any() else 1.0, 1.0)
    over = np.nonzero(widths > config.shaft_width_factor * tip_w)[0]
    flight = int(over[0]) if len(over) else nb
    zone = idx < flight
    if not zone.any():
        return 0.0
    out = zone & (np.abs(n) > config.shaft_width_factor * tip_w / 2.0)
    return float(out.sum()) / float(zone.sum())


def _forked(pts, c, u, tmin, config, sign=1) -> bool:
    """Zwei Darts nebeneinander: Ihre Struktur läuft nur stellenweise zusammen, über große Teile der Länge bleibt quer
    zur Achse eine Lücke, die ein einzelner Dart nicht hat."""
    v = np.array([-u[1], u[0]])
    q = pts - c
    along = q @ u - tmin
    if sign < 0:
        along = along.max() - along
    idx = np.maximum((along / config.slice_px).astype(int), 0)
    nn = q @ v
    order = np.lexsort((nn, idx))
    idx, nn = idx[order], nn[order]
    same = idx[1:] == idx[:-1]
    hollow = np.unique(idx[1:][same & (np.diff(nn) >= config.fork_gap_px)])
    if len(hollow) >= config.fork_fraction * len(np.unique(idx)):
        return True
    # Am Spitzen-/Schaftanfang gibt es keinen Flight. Eine durchgehende Lücke
    # in zwei Abschnitten (6 px, größer als der 5-px-Schließkern) beweist dort
    # zwei Äste, auch wenn die Projektionen später zusammenlaufen. Kein Anteil
    # an der Gesamt-/Flightlänge: der verwischte zweite Schaft war sonst unsichtbar.
    tip_hollow = hollow[hollow * config.slice_px < config.shaft_min_fraction * along.max()]
    runs = np.split(tip_hollow, np.flatnonzero(np.diff(tip_hollow) != 1) + 1)
    return any(len(run) >= config.fork_tip_slices for run in runs)


def _core_width_px(pts, c, u, t_tip, t_far, config) -> float:
    """Breite des Dartkörpers: unteres Quartil der Abschnittsbreiten vor dem Flight, ohne Spitze. Zwei überlagerte
    Darts ohne Lücke sind hier breiter als jeder einzelne, eine hochkant gesehene Flightkante schmaler als jeder Körper;
    die Quartilswahl lässt den Flight außen vor."""
    v = np.array([-u[1], u[0]])
    q = pts - c
    length = abs(t_far - t_tip)
    bins = max(3, int(length / config.slice_px))
    idx = (((q @ u) - t_tip) * np.sign(t_far - t_tip) / config.slice_px).astype(int)
    zone = (idx >= int(config.core_start * bins)) & (idx < max(1, int(config.core_end * bins)))
    if not zone.any():
        return 0.0
    used, slices = np.unique(idx[zone], return_inverse=True)
    n = q[zone] @ v
    low = np.full(len(used), np.inf)
    high = np.full(len(used), -np.inf)
    np.minimum.at(low, slices, n)
    np.maximum.at(high, slices, n)
    return float(np.percentile(high - low + 1.0, config.core_quantile))


def _choose_tip_end(pts, c, u, tmin, tmax, sign, calibration, config):
    """Beide Enden prüfen: Das Ende, dessen Boardprojektion auf der Scheibe liegt, gewinnt. Liefert (Spitzenseite,
    Ende unklar, Boardpunkte beider Enden, Breiten beider Enden) oder None."""
    mm = calibration.to_board([c + tmin * u, c + tmax * u])
    if not np.all(np.isfinite(mm)):
        return None
    plausible = [float(np.hypot(*m)) <= config.plausible_radius_mm for m in mm]
    if not any(plausible):
        return None
    v = np.array([-u[1], u[0]])
    q = pts - c
    t, nn = q @ u, q @ v
    e = config.end_fraction * (tmax - tmin)
    w_lo = float(np.ptp(nn[t <= tmin + e])) + 1.0
    w_hi = float(np.ptp(nn[t >= tmax - e])) + 1.0
    tip_ambiguous = False
    if plausible[0] != plausible[1]:
        sign = 1 if plausible[0] else -1
    else:
        # beide plausibel: Breitenvergleich nur bei deutlichem Unterschied entscheidend
        tip_ambiguous = max(w_lo, w_hi) / min(w_lo, w_hi) < config.end_width_ratio
    return sign, tip_ambiguous, mm, w_lo, w_hi


def _texture_state(before, after, sel_rows, sel_cols, config) -> str:
    """"kept": Boardtextur bleibt erhalten (Beleuchtung); "unknown": Prüfung nicht aussagekräftig; sonst "lost"."""
    b = before[sel_rows, sel_cols].astype(float)
    a = after[sel_rows, sel_cols].astype(float)
    if a.ndim == 1:
        a, b = a[:, None], b[:, None]
    sat = np.all(a >= config.sat_high, axis=1) | np.all(a <= config.sat_low, axis=1)
    bg, ag = b.mean(axis=1), a.mean(axis=1)
    if sat.mean() > config.sat_fraction or ag.std() < config.const_after_std:
        return "unknown"
    if bg.std() < config.light_min_texture:
        return "unknown"  # flaches Board: Korrelation sagt nichts über Licht oder Dart
    corr = float(np.corrcoef(bg, ag)[0, 1])
    if corr >= config.light_corr:
        return "kept"
    return "lost" if corr < config.light_lost_corr else "unknown"  # Zwischenbereich: teilweise Textur, unklar


def _tip_zone_keeps_board(before, after, pts, c, u, t_tip, sign, config) -> bool:
    """Das boardseitige Ende braucht eigene Evidenz: Ein dort angeschlossenes Stück, das die Boardtextur erhält
    (Schatten, Boardkante), verlängert die Struktur ohne Dart. Sucht in der Endzone eine Pixelgruppe, die der Kennlinie
    Nachher = Faktor * Vorher + Versatz folgt, obwohl ihr Vorher-Bild Textur hat und beide Bilder korrelieren. Ein Dart
    ersetzt das Board: Er folgt keiner solchen Kennlinie; die weiche Kante eines Darts folgt ihr nur als Linie, nicht als
    Fläche. Das Faktorraster ist dicht genug, dass ein Faktor dazwischen eine texturierte Gruppe nicht verfehlt."""
    zone = ((pts - c) @ u - t_tip) * sign <= config.tip_zone_px
    rows, cols = pts[zone, 1].astype(int), pts[zone, 0].astype(int)
    if len(rows) == 0:
        return False
    # Die R1-Entscheidung verlangt eine vollständige 3x3-Fläche. Ihre möglichen
    # Nachbarschaften einmal im lokalen Ausschnitt bestimmen, statt für jede
    # Kennlinie immer wieder Raster anzulegen und zu erodieren.
    index = np.full((np.ptp(rows)+3, np.ptp(cols)+3), -1, np.int32)
    rr, cc = rows-rows.min()+1, cols-cols.min()+1
    index[rr, cc] = np.arange(len(rows))
    yy, xx = np.nonzero(cv2.erode((index >= 0).astype(np.uint8), np.ones((3, 3), np.uint8), borderValue=0))
    if len(yy) == 0:
        return False
    dy, dx = np.mgrid[-1:2, -1:2]
    neighbors = index[yy[:, None]+dy.ravel(), xx[:, None]+dx.ravel()]
    b, a = before[rows, cols].astype(float), after[rows, cols].astype(float)
    if a.ndim == 2:
        b, a = b.mean(axis=1), a.mean(axis=1)
    for gain in config.shadow_gains:
        rest = a - gain * b
        centres = np.unique(np.round(rest / config.shadow_band)) * config.shadow_band
        values = rest[neighbors]
        # Ein Intervall muss alle neun Restwerte enthalten können. Die Reserve
        # betrifft nur Gleitkommarundung beim Vorfilter; der anschließende Test
        # nutzt exakt die bisherige abs(rest-centre)-Bedingung.
        rounding = 4*np.finfo(float).eps*(np.abs(rest).max()+np.abs(centres).max()+config.shadow_band)
        starts = np.searchsorted(centres, values.max(axis=1)-config.shadow_band-rounding, side="left")
        stops = np.searchsorted(centres, values.min(axis=1)+config.shadow_band+rounding, side="right")
        valid = starts < stops
        changes = (np.bincount(starts[valid], minlength=len(centres)+1)
                   - np.bincount(stops[valid], minlength=len(centres)+1))
        candidates = centres[np.cumsum(changes[:-1]) > 0]
        for centre in candidates:
            group = np.abs(rest - centre) <= config.shadow_band
            if not group[neighbors].all(axis=1).any():
                continue
            if (group.sum() < config.tip_piece_min_px or b[group].std() < config.light_min_texture
                    or a[group].std() < config.const_after_std  # konstant: Das Band allein trennt keinen einfarbigen Dart
                    or a[group].mean() >= b[group].mean()):  # Schatten dunkeln ab
                continue
            if np.corrcoef(b[group], a[group])[0, 1] < config.light_corr:
                continue
            return True  # dieselbe 3x3-Fläche, dieselben photometrischen Bedingungen
    return False


def observe_camera(before: np.ndarray, after: np.ndarray, calibration: CameraCalibration,
                   config: DetectionConfig = DetectionConfig()) -> CameraObservation:
    cid = calibration.camera_id
    if before.shape != after.shape:
        return _fail(cid, "keine_aenderung")
    raw = mask = _foreground(before, after, config)
    closed, closing_doubt, main_fit = (_close_along_axis(raw, before, after, config)
                                      if config.axis_close else (raw, False, None))
    total = cv2.countNonZero(mask)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        return _fail(cid, "keine_aenderung")
    areas = stats[1:, cv2.CC_STAT_AREA]
    best = int(np.argmax(areas)) + 1
    area = int(areas[best - 1])
    if total > config.max_area_px or cv2.countNonZero(closed) > config.max_area_px or area > config.max_area_px:
        return _fail(cid, "zu_gross", max(total, cv2.countNonZero(closed), area))
    pts, members, doubtful_piece, gap, grouping_limited, group_fit = _group_pieces(
        labels, stats, best, before, after, calibration, config, raw, main_fit)
    closing_conflict = False
    if len(members) == 1 and config.axis_close:
        # Kein neuer Verbund: dieselbe kurze Formnormalisierung wie 9184bc1.
        # Sie liefert keinen zweiten langen Suchpfad und keine extrapolierte Spitze.
        if not np.array_equal(raw, closed):
            nn, ll, ss, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)
            if nn <= 1:
                return _fail(cid, "keine_aenderung")
            bb = int(np.argmax(ss[1:, cv2.CC_STAT_AREA]))+1
            x, y, w, h = ss[bb, :4]
            rows, cols = np.nonzero(ll[y:y+h, x:x+w] == bb)
            normalized = np.column_stack([cols+x, rows+y]).astype(float)
            closed_fit = _fit_axis(normalized, config)
            original_labels = np.unique(labels[rows+y, cols+x])
            joined = sum(i != 0 and stats[i, cv2.CC_STAT_AREA] >= config.tip_piece_min_px for i in original_labels)
            if joined > 1 and closed_fit is not None and not grouping_limited:
                complete = 0
                for i in original_labels:
                    if i == 0 or stats[i, cv2.CC_STAT_AREA] < config.tip_piece_min_px:
                        continue
                    x0, y0, ww, hh = stats[i, :4]
                    rr, cc = np.nonzero(labels[y0:y0+hh, x0:x0+ww] == i)
                    complete += _complete_dart_piece(np.column_stack([cc+x0, rr+y0]).astype(float), config)
                    if complete > 1:
                        break
                closing_conflict = complete > 1
            if closing_conflict:
                # Belegte Baseline-Geometrie bleibt als unsichere Beobachtung
                # erhalten. Kein Abdeckungszustand, der Folgedarts verschluckt.
                mask, labels, stats, n, best = closed, ll, ss, nn, bb
                areas, area = stats[1:, cv2.CC_STAT_AREA], int(stats[best, cv2.CC_STAT_AREA])
                pts, members, group_fit = normalized, {best}, closed_fit
                doubtful_piece = True
            else:
                mask, labels, stats, n, best = closed, ll, ss, nn, bb
                areas, area = stats[1:, cv2.CC_STAT_AREA], int(stats[best, cv2.CC_STAT_AREA])
                pts, members, group_fit = normalized, {best}, closed_fit
                pts, members, short_doubt, gap, short_limit, group_fit = _group_pieces(
                    labels, stats, best, before, after, calibration, config, raw, group_fit, short_only=True)
                doubtful_piece |= short_doubt
                grouping_limited |= short_limit
        else:
            group_fit = main_fit
            pts, members, short_doubt, gap, short_limit, group_fit = _group_pieces(
                labels, stats, best, before, after, calibration, config, raw, group_fit, short_only=True)
            doubtful_piece |= short_doubt
            grouping_limited |= short_limit
    if len(pts) == 0:
        return CameraObservation(cid, False, "mehrdeutig", area, None, None, None, None,
                                 ambiguous=True, texture_unknown=True)
    if cv2.countNonZero(mask) > config.max_area_px or area > config.max_area_px:
        return _fail(cid, "zu_gross", max(cv2.countNonZero(mask), area))
    if area < config.noise_area_px:
        return _fail(cid, "keine_aenderung", area)
    if area < config.min_area_px:
        return _fail(cid, "zu_klein", area)
    changed = raw[pts[:, 1].astype(int), pts[:, 0].astype(int)] != 0
    texture = _texture_state(before, after, pts[changed, 1].astype(int), pts[changed, 0].astype(int), config)
    if texture == "kept":
        return _fail(cid, "lichtaenderung", area)
    fit = group_fit if group_fit is not None else _fit_axis(pts, config)
    if fit is None:
        return _fail(cid, "nicht_laenglich", area)
    c, u, tmin, tmax, length, width, sign = fit
    if width <= 0 or length / width < config.min_elongation:
        return _fail(cid, "nicht_laenglich", area)

    ends = _choose_tip_end(pts, c, u, tmin, tmax, sign, calibration, config)
    if ends is None:
        return _fail(cid, "nicht_laenglich", area)
    sign, tip_ambiguous, ends_mm, w_lo, w_hi = ends
    lo_mm, hi_mm = ends_mm
    t_tip, t_far = (tmin, tmax) if sign == 1 else (tmax, tmin)
    if closing_doubt or doubtful_piece or _tip_zone_keeps_board(before, after, pts, c, u, t_tip, sign, config):
        texture = "unknown"
    tip = c + t_tip * u
    far = c + t_far * u
    tip_px = (float(tip[0]), float(tip[1]))
    far_px = (float(far[0]), float(far[1]))
    mm = calibration.to_board([tip_px, far_px])
    direction = mm[1] - mm[0]
    normal = np.array([-direction[1], direction[0]]) / max(np.linalg.norm(direction), 1e-9)
    errors = []
    elongation = length * length / max(len(pts), 1)
    lateral_mm_per_px = 0.0
    for pixel in (tip, far):
        # Voller lokaler Jacobian statt geometrischem Mittel mm/px: der
        # Querfehler ist ||n^T J|| mal Pixelbudget, auch bei schräger Projektion.
        offsets = np.array([[0.5, 0], [-0.5, 0], [0, 0.5], [0, -0.5]])
        projected = calibration.to_board(pixel + offsets)
        jacobian = np.column_stack([projected[0] - projected[1], projected[2] - projected[3]])
        if not errors:  # kleinster Singulärwert: Bildrichtung ohne Verkürzung, also Maßstab quer zur Blickrichtung
            lateral_mm_per_px = float(np.linalg.svd(jacobian, compute_uv=False)[-1])
        pixel_budget = max(config.axis_pixel_error_px, config.axis_shape_error_px / max(elongation, 1e-9))
        if config.axis_method == "hough":
            pixel_budget += abs(float((pixel - c) @ u)) * np.sin(np.deg2rad(config.hough_theta_deg / 2))
        errors.append(float(np.linalg.norm(normal @ jacobian)) * pixel_budget)
    core_width_mm = _core_width_px(pts, c, u, t_tip, t_far, config) * lateral_mm_per_px
    ambiguous = (grouping_limited or closing_conflict or _structure_residual(pts, c, u, tmin, tmax, sign, config) > config.structure_residual
                 or _forked(pts, c, u, tmin, config, sign)
                 or not config.min_core_width_mm <= core_width_mm <= config.max_core_width_mm
                 or any(int(a) >= max(config.min_second_area_px, config.second_area_fraction * area) for i, a in enumerate(areas, 1) if i not in members))
    return CameraObservation(cid, True, "mehrdeutig" if ambiguous else "ok", len(pts), tip_px, (tip_px, far_px),
                             (float(mm[0][0]), float(mm[0][1])),
                             ((float(mm[0][0]), float(mm[0][1])), (float(mm[1][0]), float(mm[1][1]))),
                             ambiguous, tip_ambiguous, texture == "unknown",
                             (float(lo_mm[0]), float(lo_mm[1])), (float(hi_mm[0]), float(hi_mm[1])), w_lo, w_hi,
                             tuple(errors), elongation, core_width_mm, len(members), gap, grouping_limited)
