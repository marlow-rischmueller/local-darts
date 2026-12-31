// Modellwerte für die Auswertung. Koordinaten in mm, Ertrag je Aufnahme (drei Darts).
import { RADII, SECTORS, scoreAt, targets } from "./board-score.js";
import { expectedScore, bestAim } from "./ev.js";
import { FIELDS, outcomeProbs, fitProfile } from "./throw.js";

const t20 = targets().find(t => t.label === "T20");
const value = (p, q) => 3 * expectedScore(p, q.x, q.y);
const cm = mm => (mm / 10).toFixed(1).replace(".", ",") + " cm";

function sector(x, y) {
  return SECTORS[Math.round(Math.atan2(x, y) * 10 / Math.PI + 20) % 20];
}

export function neighborhood({ x, y }) {
  const neighbors = number => {
    const i = SECTORS.indexOf(number);
    return `Neben der ${number} liegen ${SECTORS[(i + 1) % 20]} und ${SECTORS[(i + 19) % 20]}.`;
  };
  const n = sector(x, y);
  if (Math.hypot(x, y) <= RADII.outerBull) return neighbors(20) + " Rund ums Bull liegen alle 20 Zahlen.";
  return n === 20 ? neighbors(20) : neighbors(20) + " " + neighbors(n);
}

export function targetText({ x, y }) {
  const r = Math.hypot(x, y);
  const number = sector(x, y);
  if (r <= RADII.bull) return "Auf das Bull";
  if (r <= RADII.outerBull) return `Auf das äußere Bull in Richtung der ${number}`;
  const distance = edge => Math.max(1, Math.round(Math.abs(edge - r)));
  if (r > RADII.doubleOut) return `Auf die ${number}, ${distance(RADII.doubleOut)} mm weiter außen als der Doppelring`;
  if (r >= RADII.doubleIn) return `Auf Double ${number}`;
  if (r < RADII.tripleIn) return `Auf die ${number}, ${distance(RADII.tripleIn)} mm weiter innen (Richtung Bull) als der Triple-Ring`;
  if (r > RADII.tripleOut) return `Auf die ${number}, ${distance(RADII.tripleOut)} mm weiter außen als der Triple-Ring`;
  const edge = r < RADII.tripleIn + 2 ? ", am inneren Rand (Richtung Bull)"
    : r > RADII.tripleOut - 2 ? ", am äußeren Rand" : "";
  return `Auf Triple ${number}${edge}`;
}

export function practice({ sx, sy, bx, by }, n) {
  const axis = Math.max(sx, sy) < 1.1 * Math.min(sx, sy) ? "Höhe und Seite streuen ähnlich stark."
    : sy > sx ? "Die Höhe streut stärker. Achte beim Üben auf die Höhe deiner Gruppe."
      : "Die Seite streut stärker. Achte beim Üben auf die Breite deiner Gruppe.";
  const tips = [`${axis} Streuung in der Höhe: ${cm(sy)}, zur Seite: ${cm(sx)}.`];
  // Erst ab 3 mm und mindestens zwei geschätzten Standardfehlern eine Richtung benennen.
  for (const [shift, sigma, minus, plus] of [[bx, sx, "links", "rechts"], [by, sy, "unten", "oben"]]) {
    if (Math.abs(shift) >= Math.max(3, 2 * sigma / Math.sqrt(n))) {
      tips.push(`Deine Treffermitte liegt rund ${Math.round(Math.abs(shift))} mm nach ${shift < 0 ? minus : plus} versetzt. Prüfe bei der nächsten Messung, ob der Versatz bleibt.`);
    }
  }
  return tips;
}

export function distribution(profile, aim) {
  const probs = outcomeProbs(profile, aim);
  const count = predicate => Math.round(100 * probs.reduce((sum, p, i) => sum + (predicate(FIELDS[i]) ? p : 0), 0));
  return {
    high: count(f => f.score >= 14), low: count(f => f.score >= 1 && f.score <= 7),
    ring: count(f => f.mult >= 2 && f.number <= 20), miss: count(f => !f.score),
  };
}

// Gleiche Zufallsfolge für beide Ziele und bei jedem erneuten Öffnen.
function generator() {
  let seed = 7;
  return () => (seed = seed * 48271 % 2147483647) / 2147483647;
}

export function cloud({ sx, sy, bx, by, rho }, aim) {
  const draw = generator();
  return Array.from({ length: 200 }, () => {
    const radius = Math.sqrt(-2 * Math.log(draw()));
    const angle = 2 * Math.PI * draw();
    const u = radius * Math.cos(angle);
    const v = radius * Math.sin(angle);
    const x = aim.x + bx + sx * u;
    const y = aim.y + by + sy * (rho * u + Math.sqrt(1 - rho ** 2) * v);
    return { x, y, score: scoreAt(x, y).score };
  });
}

// Feste Markierung gegen T20 prüfen, ohne für jede Stichprobe ein neues Optimum zu suchen.
export function stability(throws, best) {
  const draw = generator();
  const gains = Array.from({ length: 200 }, () => {
    const sample = throws.map(() => throws[Math.floor(draw() * throws.length)]);
    const profile = fitProfile(sample);
    return value(profile, best) - value(profile, t20);
  }).sort((a, b) => a - b);
  return [gains[5], gains[194]];
}

export function measurement(throws) {
  const distances = throws.map(({ hit }) => Math.hypot(hit.x, hit.y)).sort((a, b) => a - b);
  const middle = Math.floor(distances.length / 2);
  const median = (distances[middle] + distances[Math.ceil(distances.length / 2) - 1]) / 2;
  const profile = fitProfile(throws);
  return { profile, median, t20: value(profile, t20), best: bestAim(profile).ev * 3 };
}

// Zellkanten am Schwellwert linear interpolieren und über ihre Rasterindizes verketten.
function contour({ size, values, origin, step }, level) {
  const edges = new Map();
  const position = i => [origin + i % size * step, origin + Math.floor(i / size) * step];
  const scores = values.map((v, i) => Math.hypot(...position(i)) <= 170 ? v * 3 : -1000);
  for (let row = 0; row < size - 1; row++) {
    for (let col = 0; col < size - 1; col++) {
      const start = row * size + col;
      const corners = [start, start + 1, start + 1 + size, start + size];
      const cuts = [];
      for (let k = 0; k < 4; k++) {
        const a = corners[k], b = corners[(k + 1) % 4];
        if ((scores[a] >= level) === (scores[b] >= level)) continue;
        const id = Math.min(a, b) * 2 + Number(Math.abs(a - b) === size);
        if (!edges.has(id)) {
          const t = (level - scores[a]) / (scores[b] - scores[a]);
          const [x, y] = position(a), [u, v] = position(b);
          edges.set(id, { x: x + t * (u - x), y: y + t * (v - y), links: [] });
        }
        cuts.push(edges.get(id));
      }
      for (let i = 0; i < cuts.length; i += 2) {
        cuts[i].links.push(cuts[i + 1]);
        cuts[i + 1].links.push(cuts[i]);
      }
    }
  }
  const paths = [];
  const xy = (x, y) => `${x.toFixed(2)} ${(-y).toFixed(2)}`;
  for (const first of edges.values()) {
    if (first.visited) continue;
    const loop = [];
    let point = first;
    while (point && !point.visited) {
      point.visited = true;
      loop.push(point);
      point = point.links.find(next => !next.visited);
    }
    const mid = (a, b) => xy((a.x + b.x) / 2, (a.y + b.y) / 2);
    paths.push("M" + mid(loop.at(-1), first) + loop.map((a, i) =>
      "Q" + xy(a.x, a.y) + " " + mid(a, loop[(i + 1) % loop.length])).join("") + "Z");
  }
  return paths.join("");
}

function separated(points, distance) {
  const picked = [];
  for (const q of points) {
    if (picked.every(p => Math.hypot(p.x - q.x, p.y - q.y) > distance)) picked.push(q);
    if (picked.length === 3) break;
  }
  return picked;
}

export function analyse(profile, map, best) {
  const fields = [{ key: "D25", label: "Bull", x: 0, y: 0, value: value(profile, { x: 0, y: 0 }) }];
  const numbers = SECTORS.map((n, i) => {
    const angle = i * Math.PI / 10;
    const scores = [["S", 60], ["T", 103.4], ["S", 134.7], ["D", 166]].map(([letter, r]) => {
      const point = { x: r * Math.sin(angle), y: r * Math.cos(angle) };
      const label = letter + n;
      const score = value(profile, point);
      fields.push({ ...point, key: label + (r === 60 ? "i" : ""), label, value: score });
      return score;
    });
    return Math.max(...scores);
  });
  fields.sort((a, b) => b.value - a.value);
  const alternatives = ["T20", "T19"].map(blocked => fields.find(f => f.key.startsWith("T") && f.key !== blocked));
  const points = [];
  const { values, origin, size, step } = map;
  for (let i = 0; i < values.length; i++) {
    const x = origin + i % size * step, y = origin + Math.floor(i / size) * step;
    if (Math.hypot(x, y) <= 170) points.push({ x, y, value: 3 * values[i] });
  }
  points.sort((a, b) => b.value - a.value);
  const zones = [1, 2.5].map(delta => contour(map, points[0].value - delta));
  return {
    fields, numbers, alternatives, zones, ranks: separated(fields, 40), areas: separated(points, 85),
    parts: [t20, best].map(q => distribution(profile, q)),
    clouds: [t20, best].map(q => cloud(profile, q)),
    practice: practice(profile, profile.n), target: targetText(best), neighbors: neighborhood(best),
  };
}
