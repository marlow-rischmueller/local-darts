// Board millimetres: bull origin, x right, y up. SVG alone flips the y axis.
export const SEGMENT_ORDER = Object.freeze([20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5]);
export const GEOMETRY = Object.freeze({
  bull_r: 6.35, outer_bull_r: 15.9, triple_inner_r: 99.4,
  triple_outer_r: 107.4, double_inner_r: 162, double_outer_r: 170,
});
export const escapeHTML = (value) => String(value ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export function segmentAt(x_mm, y_mm) {
  if (!Number.isFinite(x_mm) || !Number.isFinite(y_mm)) return null;
  const r = Math.hypot(x_mm, y_mm);
  if (r >= GEOMETRY.double_outer_r) return 'MISS';
  if (r < GEOMETRY.bull_r) return 'D25';
  if (r < GEOMETRY.outer_bull_r) return 'S25';
  const angle = ((Math.atan2(x_mm, y_mm) * 180 / Math.PI) % 360 + 360) % 360;
  // Same tolerance and boundary inclusion as calibration/board.py.
  const n = SEGMENT_ORDER[Math.floor((angle + 9) / 18 + 1e-9) % 20];
  return `${r >= 162 ? 'D' : r >= 99.4 && r < 107.4 ? 'T' : 'S'}${n}`;
}

export const svgPoint = (x, y) => ({ x, y: -y });
const polar = (r, angle) => ({ x: r * Math.sin(angle * Math.PI / 180), y: -r * Math.cos(angle * Math.PI / 180) });
const xy = (p) => `${p.x} ${p.y}`;

export function clickToBoard(clientX, clientY, rect, viewBox = '-225 -225 450 450') {
  const [vx, vy, vw, vh] = String(viewBox).trim().split(/[\s,]+/).map(Number);
  const scale = Math.min(rect.width / vw, rect.height / vh);
  const padX = (rect.width - vw * scale) / 2;
  const padY = (rect.height - vh * scale) / 2;
  return { x_mm: vx + (clientX - rect.left - padX) / scale,
    y_mm: -(vy + (clientY - rect.top - padY) / scale) };
}

function wedge(inner, outer, a, b) {
  return `M ${xy(polar(inner, a))} L ${xy(polar(outer, a))} A ${outer} ${outer} 0 0 1 ${xy(polar(outer, b))} L ${xy(polar(inner, b))} A ${inner} ${inner} 0 0 0 ${xy(polar(inner, a))} Z`;
}

export function boardMarkup({ id = 'board-svg', viewBox = '-240 -240 480 480' } = {}) {
  const fields = SEGMENT_ORDER.map((number, i) => {
    const a = i * 18 - 9, b = a + 18;
    return [[15.9, 99.4, i % 2 ? '#e5d6b5' : '#181b1b'],
      [99.4, 107.4, i % 2 ? '#087f50' : '#c73536'],
      [107.4, 162, i % 2 ? '#e5d6b5' : '#181b1b'],
      [162, 170, i % 2 ? '#087f50' : '#c73536']]
      .map(([inner, outer, fill]) => `<path d="${wedge(inner, outer, a, b)}" fill="${fill}" data-field="${inner === 99.4 ? 'T' : inner === 162 ? 'D' : 'S'}${number}"/>`).join('');
  }).join('');
  const spokes = SEGMENT_ORDER.map((_, i) => {
    const a = polar(15.9, i * 18 + 9), b = polar(170, i * 18 + 9);
    return `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"/>`;
  }).join('');
  const numbers = SEGMENT_ORDER.map((n, i) => {
    const p = polar(192, i * 18);
    return `<text x="${p.x}" y="${p.y}" class="board-number" text-anchor="middle" dominant-baseline="central">${n}</text>`;
  }).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" id="${escapeHTML(id)}" class="dartboard" viewBox="${escapeHTML(viewBox)}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Dartboard, 20 oben, Koordinaten in Millimetern">
    <circle r="225" fill="#292e34"/><circle r="207" fill="#111518"/>
    ${fields}<circle r="15.9" fill="#087f50"/><circle r="6.35" fill="#c73536"/>
    <g class="wires" fill="none" stroke="#c4c8bf" stroke-width="0.45">${spokes}${Object.values(GEOMETRY).map((r) => `<circle r="${r}"/>`).join('')}</g>
    <g fill="#f4f1e9" font-size="16">${numbers}</g>
    <g data-layer="boundary"></g><g data-layer="markers"></g><g data-layer="selection"></g>
  </svg>`;
}

// Label anchors are SVG coordinates, with independent clusters and stable solos.
export function labelOffsets(points) {
  const labels = [];
  return points.map((p, i) => {
    const neighbours = points.filter((q) => Math.hypot(q.x - p.x, q.y - p.y) < 15);
    const centre = neighbours.reduce((s, q) => ({ x: s.x + q.x / neighbours.length, y: s.y + q.y / neighbours.length }), { x: 0, y: 0 });
    const dx = p.x - centre.x, dy = p.y - centre.y;
    const direction = neighbours.length === 1 ? -Math.PI / 4 :
      Math.hypot(dx, dy) < 0.01 ? -Math.PI / 2 : Math.atan2(dy, dx);
    let anchor;
    search: for (const radius of [14, 20, 28, 38, 50, 64]) {
      for (const turn of [0, 0.45, -0.45, 0.9, -0.9, 1.5, -1.5, Math.PI]) {
        const a = direction + turn;
        const candidate = { x: p.x + Math.cos(a) * radius, y: p.y + Math.sin(a) * radius };
        if (points.some((q) => Math.hypot(candidate.x - q.x, candidate.y - q.y) < 8)) continue;
        if (labels.some((q) => Math.abs(q.x - candidate.x) < 10 && Math.abs(q.y - candidate.y) < 11)) continue;
        anchor = candidate; break search;
      }
    }
    anchor ??= { x: p.x + 80 + i * 12, y: p.y - 80 };
    labels.push(anchor);
    return anchor;
  });
}

export function markerMarkup(darts = []) {
  const usable = darts.filter((d) => Number.isFinite(d.x_mm) && Number.isFinite(d.y_mm));
  const anchors = labelOffsets(usable.map((d) => svgPoint(d.x_mm, d.y_mm)));
  return usable.map((d, i) => {
    const { x, y } = svgPoint(d.x_mm, d.y_mm), a = anchors[i];
    const kind = ['naechster', 'gesteckt', 'bestaetigt', 'offen'].includes(d.kind) ? d.kind : 'offen';
    const planned = d.planned;
    const displaced = kind === 'bestaetigt' && planned && Number.isFinite(planned.x_mm) && Number.isFinite(planned.y_mm) &&
      Math.hypot(planned.x_mm - d.x_mm, planned.y_mm - d.y_mm) > 0.01;
    return `<g class="marker ${kind}${d.removing ? ' removing' : ''}${kind === 'bestaetigt' && d.positionKnown === false ? ' position-unknown' : ''}" data-dart="${escapeHTML(d.dart)}" data-x-mm="${d.x_mm}" data-y-mm="${d.y_mm}">
      ${d.removing ? `<circle class="remove-ring" cx="${x}" cy="${y}" r="7"/>` : ''}
      ${displaced ? `<line class="deviation" x1="${planned.x_mm}" y1="${-planned.y_mm}" x2="${x}" y2="${y}"/><circle class="planned-point" cx="${planned.x_mm}" cy="${-planned.y_mm}" r="1"/>` : ''}
      ${kind === 'naechster' ? `<circle class="pulse" cx="${x}" cy="${y}" r="4"/><path class="crosshair" d="M ${x - 8} ${y} h 5 M ${x + 3} ${y} h 5 M ${x} ${y - 8} v 5 M ${x} ${y + 3} v 5"/>` : ''}
      <circle class="dart-point" cx="${x}" cy="${y}" r="1"/>
      <line class="leader" x1="${x}" y1="${y}" x2="${a.x}" y2="${a.y}"/>
      <rect class="label-bg" x="${a.x - 4.5}" y="${a.y - 5}" width="9" height="10" rx="2"/>
      <text class="dart-label" x="${a.x}" y="${a.y}" text-anchor="middle" dominant-baseline="central">${escapeHTML(d.label ?? d.dart)}</text>
    </g>`;
  }).join('');
}

export function boundaryMarkup(target) {
  const boundary = target?.boundary;
  if (!boundary || !Number.isFinite(target.x_mm) || !Number.isFinite(target.y_mm)) return '';
  let wire = '';
  if (boundary.kind === 'ring') {
    const radii = { bull: 6.35, bull_innen: 6.35, bull_aussen: 15.9, outer_bull: 15.9,
      triple_innen: 99.4, triple_aussen: 107.4, double_innen: 162, double_aussen: 170,
      ...GEOMETRY };
    const radius = radii[boundary.name];
    if (radius !== undefined) wire = `<circle cx="0" cy="0" r="${radius}"/>`;
  } else if (boundary.kind === 'sector') {
    const sectors = String(boundary.name).split('/').map((name) => Number(name.replace(/^[SDT]/i, '')));
    const i = SEGMENT_ORDER.indexOf(sectors[0]);
    let angle;
    if (i >= 0 && SEGMENT_ORDER[(i + 1) % 20] === sectors[1]) angle = i * 18 + 9;
    else if (i >= 0 && SEGMENT_ORDER[(i + 19) % 20] === sectors[1]) angle = i * 18 - 9;
    if (angle !== undefined) {
      const a = polar(15.9, angle), b = polar(170, angle);
      wire = `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"/>`;
    }
  }
  return `<g class="boundary-wire" fill="none" stroke="#ffe46a" stroke-width="0.9">${wire}</g>
    <text class="boundary-side" x="${target.x_mm + 3}" y="${-target.y_mm + 10}">${escapeHTML(boundary.side)}</text>`;
}

export function zoomViewBox(target, halfSize = 30) {
  return `${target.x_mm - halfSize} ${-target.y_mm - halfSize} ${2 * halfSize} ${2 * halfSize}`;
}
