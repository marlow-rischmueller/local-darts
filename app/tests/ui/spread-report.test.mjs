import test from "node:test";
import assert from "node:assert/strict";
import { makeProfile } from "../../src/localdarts/server/static/spread/throw.js";
import { targets } from "../../src/localdarts/server/static/spread/board-score.js";
import { expectedScore, expectedScoreMap } from "../../src/localdarts/server/static/spread/ev.js";
import { analyse, cloud, distribution, neighborhood, practice, stability, targetText } from "../../src/localdarts/server/static/spread/report.js";

const profile = makeProfile({ sx: 15, sy: 25, bx: -9, by: 4, rho: -0.5 });
const t20 = { x: 0, y: 103.4 };

test("Zieltext folgt Zahl und Ring einschließlich Bull und Ausgleich außerhalb", () => {
  assert.match(targetText(t20), /Triple 20/);
  assert.match(targetText({ x: 0, y: 94 }), /20.*weiter innen \(Richtung Bull\)/);
  assert.match(targetText({ x: 120, y: 0 }), /6.*weiter außen/);
  assert.match(targetText({ x: -166, y: 0 }), /Double 11/);
  assert.match(targetText({ x: 0, y: 0 }), /Bull/);
  assert.match(targetText({ x: 0, y: -11 }), /Bull.*3/);
  assert.match(targetText({ x: 0, y: 180 }), /20.*weiter außen/);
  assert.match(neighborhood(t20), /^Neben der 20 liegen 1 und 5\.$/);
  assert.match(neighborhood(targets().find(t => t.label === "T19")), /19 liegen 7 und 3/);
  assert.match(neighborhood({ x: 0, y: 0 }), /Bull/);
});

test("Neue Stichproben bewerten immer dieselben beiden Zielpunkte", () => {
  const darts = Array.from({ length: 60 }, (_, i) => ({ aim: { x: 0, y: 0 }, hit: { x: i % 8, y: i % 13 } }));
  assert.deepEqual(stability(darts, t20), [0, 0]);
  const bull = { x: 0, y: 0 };
  assert.deepEqual(stability(darts, bull), stability(darts, bull));
});

test("Übung folgt den Achsen und berücksichtigt nur deutlichen Versatz", () => {
  assert.match(practice(profile, 150).join(" "), /Höhe.*links/);
  assert.match(practice({ ...profile, sx: 40 }, 150)[0], /Seite/);
  assert.doesNotMatch(practice({ ...profile, bx: 1, by: -1 }, 60).join(" "), /Versatz|links|rechts/);
});

test("Treffer sind reproduzierbar, Anteile je 100 Darts trennen Fehlwürfe von kleinen Zahlen", () => {
  assert.deepEqual(cloud(profile, t20), cloud(profile, t20));
  assert.equal(cloud(profile, t20).length, 200);
  const tight = makeProfile({ sx: 1, sy: 1 });
  assert.deepEqual(distribution(tight, t20), { high: 100, low: 0, ring: 100, miss: 0 });
  assert.deepEqual(distribution(tight, { x: 220, y: 0 }), { high: 0, low: 0, ring: 0, miss: 100 });
});

test("Felder, getrennte Bereiche, Zonen und Ausweichziele stammen aus demselben Profil", () => {
  const map = expectedScoreMap(profile);
  const result = analyse(profile, map, t20);
  assert.equal(result.fields.length, 81);
  assert.equal(result.areas.length, 3);
  assert.ok(result.zones.every(path => path.startsWith("M") && path.endsWith("Z") && !path.includes("NaN")));
  for (const [i, blocked] of ["T20", "T19"].entries()) {
    const triples = targets().filter(t => t.label.startsWith("T") && t.label !== blocked);
    const scores = triples.map(t => expectedScore(profile, t.x, t.y) * 3);
    assert.equal(result.alternatives[i].label, triples[scores.indexOf(Math.max(...scores))].label);
  }
});
