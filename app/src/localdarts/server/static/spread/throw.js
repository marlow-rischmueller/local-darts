// Aus dartlabor/src/core/throw.js (e210c0e), angepasst für LocalDarts.
// Wurfstreuung als bivariate Normalverteilung: Treffer = Ziel + (bx, by) + Rauschen(sx, sy, rho).
import { SECTORS, RADII } from './board-score.js';

const MIN_SIGMA = 0.5;
const MAX_RHO = 0.98;

export function makeProfile({ sx, sy, rho = 0, bx = 0, by = 0 }) {
  if (![sx, sy, rho, bx, by].every(Number.isFinite) || sx <= 0 || sy <= 0) throw new RangeError('Ungültiges Streuungsprofil');
  return {
    sx: Math.max(MIN_SIGMA, sx),
    sy: Math.max(MIN_SIGMA, sy),
    rho: Math.max(-MAX_RHO, Math.min(MAX_RHO, rho)),
    bx,
    by,
  };
}

// Index: 0 daneben, 1–20 Single, 21–40 Double, 41–60 Triple (jeweils + Zahl), 61 = 25, 62 = BULL.
export const FIELDS = Object.freeze([
  { score: 0, mult: 0, number: 0, double: false, label: '–' },
  ...['S', 'D', 'T'].flatMap((letter, m) => Array.from({ length: 20 }, (_, i) => (
    { score: (m + 1) * (i + 1), mult: m + 1, number: i + 1, double: m === 1, label: letter + (i + 1) }))),
  { score: 25, mult: 1, number: 25, double: false, label: '25' },
  { score: 50, mult: 2, number: 25, double: true, label: 'BULL' },
].map(Object.freeze));

// Gauß-Legendre, 8 Knoten auf [-1, 1].
const GL_X = [0.1834346424956498, 0.525532409916329, 0.7966664774136267, 0.9602898564975363];
const GL_W = [0.362683783378362, 0.3137066458778873, 0.2223810344533745, 0.1012285362903763];

// erf über Stützstellen (Abstand 1/64) und Taylor-Glied; Fehler unter 1e-13.
const ERF_STEP = 64;
const ERF_MAX = 6;
const ERF_TABLE = (() => {
  const t = new Float64Array(ERF_MAX * ERF_STEP + 2);
  const h = 0.5 / ERF_STEP;
  for (let i = 1; i < t.length; i++) {
    const mid = (i - 0.5) / ERF_STEP;
    let sum = 0;
    for (let k = 0; k < 4; k++) sum += GL_W[k] * (Math.exp(-((mid + h * GL_X[k]) ** 2)) + Math.exp(-((mid - h * GL_X[k]) ** 2)));
    t[i] = t[i - 1] + (2 / Math.sqrt(Math.PI)) * h * sum;
  }
  return t;
})();

// gauss = exp(-x²) liegt beim Aufrufer schon vor. Entwicklung von x aus zurück zur Stützstelle.
function erf(x, gauss) {
  const a = Math.abs(x);
  if (a >= ERF_MAX) return x < 0 ? -1 : 1;
  const i = Math.round(a * ERF_STEP);
  const h = i / ERF_STEP - a;
  const a2 = a * a;
  const series = h * (1 + h * (-a + h * ((2 * a2 - 1) / 3 + h * ((a * (3 - 2 * a2)) / 6 + (h * (3 + a2 * (4 * a2 - 12))) / 30))));
  const v = ERF_TABLE[i] - 1.1283791670955126 * gauss * series;
  return x < 0 ? -v : v;
}

const RINGS = [0, RADII.bull, RADII.outerBull, RADII.tripleIn, RADII.tripleOut, RADII.doubleIn, RADII.doubleOut];
const NEGLIGIBLE = 40;                                    // exp(-40) ≈ 4e-18

// Wahrscheinlichkeit je Feld. Radial geschlossen (erf), über den Winkel Gauß-Legendre; "daneben" wird ebenfalls
// integriert (nicht als Rest gesetzt), dadurch ist die Summe 1 eine echte Kontrolle.
export function outcomeProbs(profile, aim) {
  const { sx, sy, rho } = profile;
  const mx = aim.x + profile.bx;
  const my = aim.y + profile.by;
  const det = sx * sx * sy * sy * (1 - rho * rho);
  const ixx = (sy * sy) / det;
  const iyy = (sx * sx) / det;
  const ixy = (-rho * sx * sy) / det;
  const d = ixx * mx * mx + 2 * ixy * mx * my + iyy * my * my;
  const norm = 1 / (2 * Math.PI * Math.sqrt(det));

  const half = (sx * sx + sy * sy) / 2;
  const sMin = Math.sqrt(det / (half + Math.sqrt(Math.max(0, half * half - det))));
  const reach = Math.max(RADII.doubleOut, Math.hypot(mx, my));
  const panels = Math.max(1, Math.ceil(Math.PI / 10 / ((2 * sMin) / reach)));
  const h = Math.PI / 20 / panels;                        // halbe Breite eines Teilstücks

  const out = new Float64Array(FIELDS.length);
  const band = new Float64Array(8);                       // Ringe 1..6 und außerhalb
  for (let s = 0; s < 20; s++) {
    band.fill(0);
    const start = ((s - 0.5) * Math.PI) / 10;
    for (let p = 0; p < panels; p++) {
      const mid = start + (2 * p + 1) * h;
      for (let k = 0; k < 8; k++) {
        const theta = mid + (k < 4 ? h : -h) * GL_X[k & 3];
        const ux = Math.sin(theta);
        const uy = Math.cos(theta);
        const a = ixx * ux * ux + 2 * ixy * ux * uy + iyy * uy * uy;
        const c = ux * (ixx * mx + ixy * my) + uy * (ixy * mx + iyy * my);
        const r0 = c / a;
        if ((r0 > 0 ? d - c * r0 : d) > 2 * NEGLIGIBLE) continue;
        const f = GL_W[k & 3] * h * norm * Math.exp(-(d - c * r0) / 2);
        const root = Math.sqrt(a / 2);
        const e1 = -1 / a;
        const e2 = (r0 * Math.sqrt(Math.PI)) / (2 * root);
        // Stammfunktion von r·exp(-a(r-r0)²/2)
        let z = -r0 * root;
        let g = Math.exp(-z * z);
        let prev = e1 * g + e2 * erf(z, g);
        for (let i = 1; i < 7; i++) {
          z = (RINGS[i] - r0) * root;
          g = Math.exp(-z * z);
          const cur = e1 * g + e2 * erf(z, g);
          band[i] += f * (cur - prev);
          prev = cur;
        }
        band[7] += f * (e2 - prev);
      }
    }
    const n = SECTORS[s];
    out[62] += band[1];
    out[61] += band[2];
    out[n] += band[3] + band[5];
    out[40 + n] += band[4];
    out[20 + n] += band[6];
    out[0] += band[7];
  }
  return out;
}

const PRIOR = { sigma: 25, weight: 3 };                   // Annahme ohne Daten: Hobbyspieler
const MIN_THROWS = 3;
const CUTOFF = 13.8;                                      // Mahalanobis²: 0,1 % der echten Würfe liegen weiter weg

const median = (list) => {
  const s = [...list].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

// Schätzt das Profil aus eigenen Würfen. Ausreißer werden verworfen; mit wenigen Würfen werden Streuung, Verhältnis
// der Achsen, Korrelation und Versatz zu vorsichtigen Annahmen gezogen. n = Zahl der gültigen Würfe.
// Unter MIN_THROWS Würfen kommt das Annahmeprofil zurück.
export function fitProfile(throws) {
  const dx = [];
  const dy = [];
  for (const t of throws) {
    const x = t?.hit?.x - t?.aim?.x;
    const y = t?.hit?.y - t?.aim?.y;
    if (Number.isFinite(x) && Number.isFinite(y)) { dx.push(x); dy.push(y); }
  }
  const n = dx.length;
  if (n < MIN_THROWS) return { ...makeProfile({ sx: PRIOR.sigma, sy: PRIOR.sigma }), n };

  const prior = PRIOR.sigma ** 2;
  const shrink = (v, target, weight, count) => (weight * target + count * v) / (weight + count);
  const mad = (list, m) => (1.4826 * median(list.map((v) => Math.abs(v - m)))) ** 2;
  let mx = median(dx);
  let my = median(dy);
  let vx = shrink(mad(dx, mx), prior, PRIOR.weight, n);
  let vy = shrink(mad(dy, my), prior, PRIOR.weight, n);
  let rho = 0;
  let used = n;
  // Der Beschnitt bei CUTOFF verkleinert die Varianz einer Normalverteilung um diesen Faktor.
  const tail = Math.exp(-CUTOFF / 2);
  const loss = 1 - ((CUTOFF / 2) * tail) / (1 - tail);

  for (let iter = 0; iter < 30; iter++) {
    let count = 0, ax = 0, ay = 0, xx = 0, yy = 0, xy = 0;
    for (let i = 0; i < n; i++) {
      const u = (dx[i] - mx) / Math.sqrt(vx);
      const v = (dy[i] - my) / Math.sqrt(vy);
      if ((u * u - 2 * rho * u * v + v * v) / (1 - rho * rho) > CUTOFF) continue;
      count++; ax += dx[i]; ay += dy[i]; xx += dx[i] ** 2; yy += dy[i] ** 2; xy += dx[i] * dy[i];
    }
    if (count < MIN_THROWS) break;
    ax /= count;
    ay /= count;
    const df = (count - 1) * loss;
    const cx = Math.max(0, xx - count * ax * ax) / df;
    const cy = Math.max(0, yy - count * ay * ay) / df;
    const pooled = shrink((cx + cy) / 2, prior, PRIOR.weight, 2 * (count - 1));
    const nx = shrink(cx, pooled, 8, count - 1);
    const ny = shrink(cy, pooled, 8, count - 1);
    const r = cx > 0 && cy > 0 ? (xy - count * ax * ay) / df / Math.sqrt(cx * cy) : 0;
    const change = Math.abs(nx - vx) + Math.abs(ny - vy) + Math.abs(ax - mx) + Math.abs(ay - my);
    mx = ax; my = ay; vx = nx; vy = ny; used = count;
    rho = Math.max(-0.95, Math.min(0.95, r)) * (count / (count + 10));
    if (change < 1e-9) break;
  }
  const keep = used / (used + 5);
  return { ...makeProfile({ sx: Math.sqrt(vx), sy: Math.sqrt(vy), rho, bx: mx * keep, by: my * keep }), n };
}
