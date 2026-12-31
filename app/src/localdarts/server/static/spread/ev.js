// Aus dartlabor/src/core/ev.js (e210c0e), angepasst für LocalDarts.
// Erwartungswert eines Darts je Zielpunkt.
import { RADII, scoreAt, aimLabel, targets } from './board-score.js';
import { FIELDS, outcomeProbs } from './throw.js';

// Radix-2-FFT, in place; re/im der Länge n (Zweierpotenz).
function fft(re, im, n, cos, sin) {
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      let t = re[i]; re[i] = re[j]; re[j] = t;
      t = im[i]; im[i] = im[j]; im[j] = t;
    }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const half = len >> 1;
    const stride = n / len;
    for (let i = 0; i < n; i += len) {
      for (let k = 0; k < half; k++) {
        const c = cos[k * stride];
        const s = sin[k * stride];
        const p = i + k;
        const q = p + half;
        const x = re[q] * c + im[q] * s;
        const y = im[q] * c - re[q] * s;
        re[q] = re[p] - x; im[q] = im[p] - y;
        re[p] += x; im[p] += y;
      }
    }
  }
}

function fft2(re, im, n) {
  const cos = new Float64Array(n / 2);
  const sin = new Float64Array(n / 2);
  for (let k = 0; k < n / 2; k++) { cos[k] = Math.cos((2 * Math.PI * k) / n); sin[k] = Math.sin((2 * Math.PI * k) / n); }
  const lineR = new Float64Array(n);
  const lineI = new Float64Array(n);
  for (let y = 0; y < n; y++) fft(re.subarray(y * n, y * n + n), im.subarray(y * n, y * n + n), n, cos, sin);
  for (let x = 0; x < n; x++) {
    for (let y = 0; y < n; y++) { lineR[y] = re[y * n + x]; lineI[y] = im[y * n + x]; }
    fft(lineR, lineI, n, cos, sin);
    for (let y = 0; y < n; y++) { re[y * n + x] = lineR[y]; im[y * n + x] = lineI[y]; }
  }
}

// Spektrum des Boards (Zellmittel der Punkte, Zellbreite h); das zuletzt benutzte wird behalten.
let board = null;
function boardSpectrum(n, h) {
  if (board && board.n === n && board.h === h) return board;
  const re = new Float64Array(n * n);
  const im = new Float64Array(n * n);
  const sub = Math.max(4, Math.ceil(h / 0.1));
  const reach = Math.ceil(RADII.doubleOut / h) + 1;
  const at = (x, y) => scoreAt(x * h, y * h).score;
  for (let iy = -reach; iy <= reach; iy++) {
    for (let ix = -reach; ix <= reach; ix++) {
      let v = at(ix, iy);
      if ([-0.5, 0, 0.5].some((a) => [-0.5, 0, 0.5].some((b) => at(ix + a, iy + b) !== v))) {   // Feldgrenze: fein abtasten
        v = 0;
        for (let j = 0; j < sub; j++) {
          for (let i = 0; i < sub; i++) v += at(ix + (i + 0.5) / sub - 0.5, iy + (j + 0.5) / sub - 0.5);
        }
        v /= sub * sub;
      }
      re[((iy + n) % n) * n + ((ix + n) % n)] = v;
    }
  }
  fft2(re, im, n);
  board = { n, h, re, im };
  return board;
}

// values[iy * size + ix] gehört zum Ziel x = origin + ix * step, y = origin + iy * step (y nach oben).
export function expectedScoreMap(profile, { step = 2, radius = 180 } = {}) {
  const { sx, sy, rho, bx, by } = profile;
  const cells = Math.floor(radius / step + 1e-9);
  const size = 2 * cells + 1;
  const fine = Math.ceil(step / Math.max(0.5, Math.min(2, Math.min(sx, sy) / 2)) - 1e-9);
  const h = step / fine;
  // Periodische Faltung: Abstand so groß, dass die Wiederholung des Boards nichts beiträgt.
  const span = cells * step + RADII.doubleOut + 5 * Math.max(sx, sy) + Math.max(Math.abs(bx), Math.abs(by));
  let n = 64;
  while (n * h < span) n *= 2;
  const spec = boardSpectrum(n, h);
  const re = new Float64Array(n * n);
  const im = new Float64Array(n * n);
  // Das Zellmittel streut selbst mit h²/12 je Achse; das wird abgezogen.
  const vx = sx * sx - (h * h) / 12;
  const vy = sy * sy - (h * h) / 12;
  const cxy = rho * sx * sy;
  const w = (2 * Math.PI) / (n * h);
  for (let j = 0; j < n; j++) {
    const wy = (j < n / 2 ? j : j - n) * w;
    for (let i = 0; i < n; i++) {
      const wx = (i < n / 2 ? i : i - n) * w;
      const g = Math.exp(-(vx * wx * wx + 2 * cxy * wx * wy + vy * wy * wy) / 2) / (n * n);
      const phase = wx * bx + wy * by;
      const c = g * Math.cos(phase);
      const s = g * Math.sin(phase);
      const p = j * n + i;
      // konjugiert abgelegt: Vorwärts-FFT des Konjugierten = konjugierte Rücktransformation
      re[p] = spec.re[p] * c - spec.im[p] * s;
      im[p] = -(spec.re[p] * s + spec.im[p] * c);
    }
  }
  fft2(re, im, n);
  const values = new Float32Array(size * size);
  for (let iy = 0; iy < size; iy++) {
    const y = ((iy - cells) * fine + n) % n;
    for (let ix = 0; ix < size; ix++) values[iy * size + ix] = Math.max(0, re[y * n + (((ix - cells) * fine + n) % n)]);
  }
  return { values, size, step, origin: -cells * step };
}

export function expectedScore(profile, x, y) {
  const q = outcomeProbs(profile, { x, y });
  let sum = 0;
  for (let i = 0; i < q.length; i++) sum += q[i] * FIELDS[i].score;
  return sum;
}

// x/y ist der anzupeilende Punkt, label das Feld, in dem dann die Treffermitte liegt.
// Grobe Karte liefert Startpunkte, danach örtliche Suche mit den genauen Wahrscheinlichkeiten.
export function bestAim(profile) {
  const { bx, by } = profile;
  const centered = { ...profile, bx: 0, by: 0 };          // erst den besten Trefferschwerpunkt suchen, dann Versatz abziehen
  const { values, size, step, origin } = expectedScoreMap(centered, { step: 4, radius: 176 });
  const peaks = [];
  for (let iy = 1; iy < size - 1; iy++) {
    for (let ix = 1; ix < size - 1; ix++) {
      const p = iy * size + ix;
      const v = values[p];
      if (v >= values[p - 1] && v > values[p + 1] && v >= values[p - size] && v > values[p + size]) {
        peaks.push({ x: origin + ix * step, y: origin + iy * step, v });
      }
    }
  }
  peaks.sort((a, b) => b.v - a.v);
  const named = targets().map((t) => ({ x: t.x, y: t.y, v: expectedScore(centered, t.x, t.y) })).sort((a, b) => b.v - a.v);
  let best = null;
  for (const seed of [...named.slice(0, 3), ...peaks.slice(0, 6)]) {
    let { x, y } = seed;
    let v = expectedScore(centered, x, y);
    for (let d = 3; d > 0.004; d /= 2) {
      for (let moved = true, guard = 0; moved && guard < 40; guard++) {
        moved = false;
        for (const [ux, uy] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, -1], [1, -1], [-1, 1]]) {
          const nv = expectedScore(centered, x + ux * d, y + uy * d);
          if (nv > v + 1e-9) { x += ux * d; y += uy * d; v = nv; moved = true; break; }
        }
      }
    }
    if (!best || v > best.v + 1e-9) best = { x, y, v };
  }
  const x = best.x - bx;
  const y = best.y - by;
  return { x, y, ev: expectedScore(profile, x, y), label: aimLabel(best.x, best.y) };
}
