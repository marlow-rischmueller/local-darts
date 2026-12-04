// Reused from our dataset/web/board.mjs. Inline HTML SVG needs no xmlns declaration.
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

export function boardMarkup({
  id = 'board-svg', viewBox = '-240 -240 480 480', arcadeOverlay = false,
  overlayMarkup = '', label = 'Dartboard, 20 oben, Koordinaten in Millimetern',
} = {}) {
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
  return `<svg id="${escapeHTML(id)}" class="dartboard" viewBox="${escapeHTML(viewBox)}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${escapeHTML(label)}">
    <g id="${escapeHTML(id)}-art">
    <circle r="225" fill="#292e34"/><circle r="207" fill="#111518"/>
    ${fields}<circle r="15.9" fill="#087f50" data-field="S25"/><circle r="6.35" fill="#c73536" data-field="D25"/>
    <g class="wires" fill="none" stroke="#c4c8bf" stroke-width="0.45">${spokes}${Object.values(GEOMETRY).map((r) => `<circle r="${r}"/>`).join('')}</g>
    <g fill="#f4f1e9" font-size="16">${numbers}</g>
    <g data-layer="boundary"></g>${arcadeOverlay ? `<g data-layer="arcade" pointer-events="none" aria-hidden="true">${overlayMarkup}</g>` : ''}<g data-layer="markers"></g><g data-layer="selection"></g>
    </g>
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

