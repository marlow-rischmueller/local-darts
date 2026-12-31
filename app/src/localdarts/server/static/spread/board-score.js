// Aus dartlabor/src/core/board.js (e210c0e), angepasst für LocalDarts.
// Dartboard-Geometrie. Maße in mm, Mitte = (0, 0), x nach rechts, y nach oben.

import { GEOMETRY, SEGMENT_ORDER } from '../board.js';

export const SECTORS = SEGMENT_ORDER;
export const RADII = Object.freeze({
  bull: GEOMETRY.bull_r, outerBull: GEOMETRY.outer_bull_r,
  tripleIn: GEOMETRY.triple_inner_r, tripleOut: GEOMETRY.triple_outer_r,
  doubleIn: GEOMETRY.double_inner_r, doubleOut: GEOMETRY.double_outer_r,
});
const single = (RADII.tripleOut + RADII.doubleIn) / 2;
const triple = (RADII.tripleIn + RADII.tripleOut) / 2;
const double = (RADII.doubleIn + RADII.doubleOut) / 2;

const LETTER = ['', 'S', 'D', 'T'];

export function scoreAt(x, y) {
  const r = Math.hypot(x, y);
  if (r <= RADII.bull) return { score: 50, mult: 2, number: 25, double: true, label: 'BULL' };
  if (r <= RADII.outerBull) return { score: 25, mult: 1, number: 25, double: false, label: '25' };
  if (!(r <= RADII.doubleOut)) return { score: 0, mult: 0, number: 0, double: false, label: '–' };
  const turn = Math.atan2(x, y) / (2 * Math.PI);          // 0 = oben, im Uhrzeigersinn
  const number = SECTORS[Math.floor(turn * 20 + 20.5) % 20];
  const mult = r >= RADII.doubleIn ? 2 : r >= RADII.tripleIn && r <= RADII.tripleOut ? 3 : 1;
  return { score: number * mult, mult, number, double: mult === 2, label: LETTER[mult] + number };
}

// Beschriftung eines Zielpunkts: Wer knapp außerhalb zielt, meint das angrenzende Double.
export function aimLabel(x, y) {
  const r = Math.hypot(x, y);
  const k = r > RADII.doubleOut ? double / r : 1;
  return scoreAt(x * k, y * k).label;
}

// Benannte Zielpunkte in Feldmitte; Singles im größeren äußeren Feld.
export function targets() {
  const list = [];
  for (const [letter, r] of [['S', single], ['D', double], ['T', triple]]) {
    SECTORS.forEach((number, i) => {
      const a = (i * Math.PI) / 10;
      list.push({ label: letter + number, x: r * Math.sin(a), y: r * Math.cos(a) });
    });
  }
  list.push({ label: '25', x: 0, y: 11.1 }, { label: 'BULL', x: 0, y: 0 });
  return list;
}
