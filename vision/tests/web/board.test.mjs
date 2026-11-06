// SIMULIERT: Python oracle + pure SVG/coordinate contracts; no DOM or packages.
// Unspecified shapes: labelOffsets takes SVG {x,y} points and returns absolute
// {x,y} anchors or {dx,dy} offsets. viewBox input uses SVG's standard string.
// Number footprint assumed 6 x 8 mm; points need a 4 mm clearance.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, statSync } from 'node:fs';

const moduleUrl = new URL('../../src/localdarts_vision/dataset/web/board.mjs', import.meta.url);
const fixtureUrl = new URL('./fixtures/segments.json', import.meta.url);
const fixture = JSON.parse(readFileSync(fixtureUrl, 'utf8'));
const order = [20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5];
const boardTest = (name, fn) => test(name, async () => fn(await import(moduleUrl)));
const near = (actual, expected, epsilon = 1e-8) => {
  assert.ok(Number.isFinite(actual), `not finite: ${actual}`);
  assert.ok(Math.abs(actual - expected) <= epsilon, `${actual} != ${expected}`);
};
const polar = (r, degrees) => ({ x: r * Math.sin(degrees * Math.PI / 180), y: r * Math.cos(degrees * Math.PI / 180) });

function attributes(tag) {
  return Object.fromEntries([...tag.matchAll(/([\w:-]+)\s*=\s*["']([^"']*)["']/g)].map((m) => [m[1], m[2]]));
}

function drawnRadii(markup) {
  const radii = [];
  for (const match of markup.matchAll(/<(?:circle|path)\b[^>]*>/g)) {
    const attrs = attributes(match[0]);
    if (attrs.r !== undefined) radii.push(Number(attrs.r));
    for (const arc of (attrs.d ?? '').matchAll(/[Aa]\s*(-?[\d.]+(?:e[-+]?\d+)?)[ ,]+(-?[\d.]+(?:e[-+]?\d+)?)/gi)) {
      if (Math.abs(Number(arc[1]) - Number(arc[2])) < 1e-6) radii.push(Number(arc[1]));
    }
  }
  return radii;
}

function anchors(points, result) {
  assert.equal(result.length, points.length);
  return result.map((p, i) => {
    const anchor = 'dx' in p && 'dy' in p
      ? { x: points[i].x + p.dx, y: points[i].y + p.dy } : p;
    assert.ok(Number.isFinite(anchor.x) && Number.isFinite(anchor.y));
    return anchor;
  });
}

function viewBoxParts(value) {
  if (typeof value === 'string') return value.trim().split(/[\s,]+/).map(Number);
  if (Array.isArray(value)) return value;
  return [value.x, value.y, value.width, value.height];
}

test('Fixture has >= 3000 deterministic oracle points and is < 300 KB', () => {
  assert.equal(fixture.schema, 'localdarts.pk11-segments/1');
  assert.ok(fixture.points.length >= 3000);
  assert.ok(statSync(fixtureUrl).size < 300_000);
  assert.deepEqual(Object.keys(fixture.groups), ['grid', 'rings', 'sectors', 'bull_miss']);
  assert.equal(new Set(fixture.points.map(([x, y]) => `${x},${y}`)).size, fixture.points.length);
  assert.ok(fixture.points.some(([, , field]) => field === 'D25'));
  assert.ok(fixture.points.some(([, , field]) => field === 'S25'));
  assert.ok(fixture.points.some(([, , field]) => field === 'MISS'));
});

boardTest('segmentAt matches Python segment_at for every fixture point', ({ segmentAt }) => {
  for (const [x, y, field] of fixture.points) {
    assert.equal(segmentAt(x, y), field, `Python oracle at (${x}, ${y})`);
  }
});

boardTest('GEOMETRY radii match BoardGeometry in millimetres', ({ GEOMETRY }) => {
  for (const [key, radius] of Object.entries(fixture.geometry)) near(GEOMETRY[key], radius);
});

boardTest('SEGMENT_ORDER is clockwise from 20', ({ SEGMENT_ORDER }) => {
  assert.deepEqual([...SEGMENT_ORDER], order);
});

boardTest('20 above bull, 5 immediately left, 1 immediately right', ({ segmentAt }) => {
  assert.equal(segmentAt(0, 130), 'S20');
  const left = polar(130, -18), right = polar(130, 18);
  assert.equal(segmentAt(left.x, left.y), 'S5');
  assert.equal(segmentAt(right.x, right.y), 'S1');
});

boardTest('every sector centre follows clockwise order in single, triple, double', ({ segmentAt }) => {
  for (const [radius, prefix] of [[60, 'S'], [130, 'S'], [103, 'T'], [166, 'D']]) {
    order.forEach((number, i) => {
      const p = polar(radius, i * 18);
      assert.equal(segmentAt(p.x, p.y), `${prefix}${number}`);
    });
  }
});

boardTest('axis ring boundaries have Python inclusion semantics', ({ segmentAt }) => {
  for (const [radius, below, at] of [[6.35, 'D25', 'S25'], [15.9, 'S25', 'S20'], [99.4, 'S20', 'T20'], [107.4, 'T20', 'S20'], [162, 'S20', 'D20'], [170, 'D20', 'MISS']]) {
    assert.equal(segmentAt(0, radius - 0.01), below);
    assert.equal(segmentAt(0, radius), at);
    assert.equal(segmentAt(0, radius + 0.01), at);
  }
});

boardTest('svgPoint retains x and flips y without rescaling', ({ svgPoint }) => {
  for (const [x, y] of [[0, 0], [-19.2, 166], [22, -107.4]]) {
    const p = svgPoint(x, y);
    near(p.x, x); near(p.y, -y);
  }
});

boardTest('boardMarkup contains complete SVG and numbers 1 to 20', ({ boardMarkup }) => {
  const markup = boardMarkup();
  assert.equal(typeof markup, 'string');
  assert.match(markup, /<svg\b/);
  assert.match(markup, /<\/svg>/);
  const numbers = [...markup.matchAll(/<text\b[^>]*>\s*(\d+)\s*<\/text>/g)].map((m) => Number(m[1]));
  assert.deepEqual(numbers.filter((n) => n >= 1 && n <= 20).sort((a, b) => a - b), Array.from({ length: 20 }, (_, i) => i + 1));
});

boardTest('boardMarkup draws each ring at its physical radius', ({ boardMarkup }) => {
  const radii = drawnRadii(boardMarkup());
  for (const radius of Object.values(fixture.geometry)) {
    assert.ok(radii.some((r) => Math.abs(r - radius) < 1e-6), `missing drawn radius ${radius} mm`);
  }
});

for (const { name, rect, box } of [
  { name: 'square', rect: { left: 31, top: 49, width: 450, height: 450 }, box: [-225, -225, 450, 450] },
  { name: 'landscape letterbox', rect: { left: 100, top: 50, width: 900, height: 450 }, box: [-225, -225, 450, 450] },
  { name: 'portrait letterbox', rect: { left: 23, top: 71, width: 300, height: 900 }, box: [-225, -225, 450, 450] },
  { name: 'rectangular zoom viewBox', rect: { left: 11, top: 17, width: 721, height: 303 }, box: [-40, -180, 80, 40] },
]) {
  boardTest(`clickToBoard reverses SVG mapping: ${name}`, ({ clickToBoard, svgPoint }) => {
    const [vx, vy, vw, vh] = box;
    const scale = Math.min(rect.width / vw, rect.height / vh);
    const padX = (rect.width - vw * scale) / 2, padY = (rect.height - vh * scale) / 2;
    for (const [u, v] of [[0.5, 0.5], [0, 0], [1, 1], [0.2, 0.8]]) {
      const x = vx + u * vw, y = -(vy + v * vh);
      const p = svgPoint(x, y);
      const actual = clickToBoard(rect.left + padX + (p.x - vx) * scale, rect.top + padY + (p.y - vy) * scale, rect, box.join(' '));
      near(actual.x_mm, x); near(actual.y_mm, y);
    }
  });
}

boardTest('three darts 3 mm apart have separate radial labels and clear points', ({ labelOffsets }) => {
  const points = [{ x: -3, y: -130 }, { x: 0, y: -130 }, { x: 3, y: -130 }];
  const labels = anchors(points, labelOffsets(points));
  for (let i = 0; i < labels.length; i++) {
    for (const p of points) assert.ok(Math.hypot(labels[i].x - p.x, labels[i].y - p.y) >= 4, 'label covers a dart');
    for (let j = i + 1; j < labels.length; j++) {
      assert.ok(Math.abs(labels[i].x - labels[j].x) >= 6 || Math.abs(labels[i].y - labels[j].y) >= 8, 'number boxes overlap');
    }
  }
  assert.ok(labels[0].x < points[0].x && labels[2].x > points[2].x, 'outer labels move away from cluster centre');
});

boardTest('well-separated darts retain their singleton label offset', ({ labelOffsets }) => {
  const points = [{ x: 0, y: -166 }, { x: -130, y: 0 }, { x: 100, y: 100 }];
  const labels = anchors(points, labelOffsets(points));
  points.forEach((p, i) => {
    const solo = anchors([p], labelOffsets([p]))[0];
    near(labels[i].x, solo.x); near(labels[i].y, solo.y);
  });
});

boardTest('next dart has its own visible marker class', ({ markerMarkup }) => {
  const markups = ['naechster', 'gesteckt', 'bestaetigt'].map((kind) => markerMarkup([{ dart: 1, kind, x_mm: 2, y_mm: 130, label: '1' }], {}));
  const classes = markups.map((m) => new Set([...m.matchAll(/class=["']([^"']+)["']/g)].flatMap((match) => match[1].split(/\s+/))));
  assert.ok([...classes[0]].some((c) => !classes[1].has(c) && !classes[2].has(c)), 'next marker needs an exclusive CSS class');
  for (const markup of markups) assert.match(markup, /<text\b[^>]*>\s*1\s*<\/text>/);
});

boardTest('markers retain all three dart identities and their concrete SVG positions', ({ markerMarkup }) => {
  const darts = [
    { dart: 1, kind: 'bestaetigt', x_mm: -3, y_mm: 130, label: '1' },
    { dart: 2, kind: 'gesteckt', x_mm: 0, y_mm: 130, label: '2' },
    { dart: 3, kind: 'naechster', x_mm: 3, y_mm: 130, label: '3' },
  ];
  const markup = markerMarkup(darts, {});
  for (const dart of darts) assert.match(markup, new RegExp(`<text\\b[^>]*>\\s*${dart.dart}\\s*</text>`));
  const circles = [...markup.matchAll(/<circle\b[^>]*>/g)].map((m) => attributes(m[0]));
  for (const dart of darts) assert.ok(circles.some((c) => Math.abs(Number(c.cx) - dart.x_mm) < 1e-6 && Math.abs(Number(c.cy) + dart.y_mm) < 1e-6), `missing point ${dart.dart}`);
});

boardTest('ring boundary shows the actual wire and intended side', ({ boundaryMarkup }) => {
  const markup = boundaryMarkup({ x_mm: 0, y_mm: 160, field: 'S20', boundary: { kind: 'ring', name: 'double_innen', distance_mm: 2, side: 'S20' } });
  assert.ok(drawnRadii(markup).some((r) => Math.abs(r - 162) < 1e-6));
  assert.match(markup, /<text\b[^>]*>[^<]*S20[^<]*<\/text>/);
});

boardTest('sector boundary shows wire geometry and intended side', ({ boundaryMarkup }) => {
  const markup = boundaryMarkup({ x_mm: -18, y_mm: 120, field: 'S20', boundary: { kind: 'sector', name: 'S20/S5', distance_mm: 2, side: 'S20' } });
  assert.match(markup, /<(?:line|path)\b/);
  assert.match(markup, /<text\b[^>]*>[^<]*S20[^<]*<\/text>/);
});

boardTest('no boundary target produces no boundary overlay', ({ boundaryMarkup }) => {
  assert.ok(!boundaryMarkup({ x_mm: 0, y_mm: 130, field: 'S20', boundary: null }));
});

boardTest('zoomViewBox centres physical target with y flipped', ({ zoomViewBox }) => {
  for (const target of [{ x_mm: -18, y_mm: 160 }, { x_mm: 33, y_mm: -70 }]) {
    const [x, y, w, h] = viewBoxParts(zoomViewBox(target, 24));
    near(w, 48); near(h, 48);
    near(x + w / 2, target.x_mm); near(y + h / 2, -target.y_mm);
  }
});
