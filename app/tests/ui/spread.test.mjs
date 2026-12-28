// Generator und Sollwerte aus gen.mjs und referenz.json (dartlabor e210c0e, LocalDarts-Radien).
import test from 'node:test';
import assert from 'node:assert/strict';
import { fitProfile, outcomeProbs, FIELDS } from '../../src/localdarts/server/static/spread/throw.js';
import { expectedScoreMap, bestAim } from '../../src/localdarts/server/static/spread/ev.js';
import { targets } from '../../src/localdarts/server/static/spread/board-score.js';

// deterministische synthetische Würfe (LCG + Box-Muller)
function throwsFor(n, sx, sy, bx, by) {
  let s = 12345; const rnd = () => (s = (s * 48271) % 2147483647) / 2147483647;
  return Array.from({ length: n }, () => {
    const r = Math.sqrt(-2 * Math.log(rnd())); const a = 2 * Math.PI * rnd();
    return { aim: { x: 0, y: 0 }, hit: { x: bx + sx * r * Math.cos(a), y: by + sy * r * Math.sin(a) } };
  });
}

const reference = {
  eng: {
    args: [200, 9, 14, 3, -5],
    profile: {"sx": 9.335325918900196, "sy": 13.065108112502456, "rho": -0.000821028719824381, "bx": 2.605243437217688, "by": -6.678008497442867, "n": 200},
    best: {"x": -3.255634062217688, "y": 110.77761787244286, "ev": 27.515820599634942, "label": "T20"},
    t20: {"miss": 1.17134509045364e-08, "t20": 0.1941582394792215, "s20": 0.6835832112467111, "ev": 25.650730963035727},
    map: {"size": 181, "samples": [[0, 0, 21.94388198852539], [0, 104, 25.85765838623047], [-60, -80, 13.27123737335205], [140, 0, 6.667817115783691], [0, -178, 0.6585919857025146]]},
  },
  mittel: {
    args: [150, 22, 28, -8, 6],
    profile: {"sx": 22.946502483998273, "sy": 27.6776177454022, "rho": -0.015623124147021336, "bx": -8.950472518453548, "by": 1.106438477180042, "n": 150},
    best: {"x": -30.923759699915966, "y": -102.96716663709896, "ev": 15.965920528385881, "label": "S19"},
    t20: {"miss": 0.011100619122042434, "t20": 0.05608975158721455, "s20": 0.41926373774422876, "ev": 15.121747117216897},
    map: {"size": 181, "samples": [[0, 0, 13.895641326904297], [0, 104, 15.14127254486084], [-60, -80, 14.514753341674805], [140, 0, 9.42996883392334], [0, -178, 3.7774224281311035]]},
  },
  weit: {
    args: [60, 55, 45, 0, 0],
    profile: {"sx": 55.5475549746324, "sy": 42.99593639785935, "rho": -0.14110506814897264, "bx": -0.5817422249522028, "by": -3.9898454563709063, "n": 60},
    best: {"x": -43.7698202750478, "y": -56.39101391862909, "ev": 12.880959775244362, "label": "S7"},
    t20: {"miss": 0.09254743437599383, "t20": 0.017151685336749156, "s20": 0.17578351080163968, "ev": 11.483554208216443},
    map: {"size": 181, "samples": [[0, 0, 12.210392951965332], [0, 104, 11.462273597717285], [-60, -80, 12.40146541595459], [140, 0, 7.568217754364014], [0, -178, 4.300734996795654]]},
  },
};

function close(actual, expected, tolerance = Math.abs(expected) * 1e-6) {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} statt ${expected}`);
}

for (const [name, ref] of Object.entries(reference)) {
  test(`Dartlabor-Referenz ${name}`, () => {
    const profile = fitProfile(throwsFor(...ref.args));
    for (const [key, value] of Object.entries(ref.profile)) close(profile[key], value);
    const start = performance.now();
    const best = bestAim(profile);
    const map = expectedScoreMap(profile, { step: 2, radius: 180 });
    console.log(`${name}: bestAim + Karte ${(performance.now() - start).toFixed(1)} ms`);
    close(best.x, ref.best.x, 0.01);
    close(best.y, ref.best.y, 0.01);
    close(best.ev, ref.best.ev);
    assert.equal(best.label, ref.best.label);
    assert.equal(map.size, ref.map.size);
    assert.equal(map.step, 2);
    assert.equal(map.origin, -180);
    for (const [x, y, value] of ref.map.samples) {
      const index = ((y - map.origin) / map.step) * map.size + (x - map.origin) / map.step;
      close(map.values[index], value);
    }
    const q = outcomeProbs(profile, { x: 0, y: 103.4 });
    close(q.reduce((sum, p) => sum + p, 0), 1, 1e-9);
    close(q[0], ref.t20.miss);
    close(q[60], ref.t20.t20);
    close(q[20], ref.t20.s20);
    close(q.reduce((sum, p, i) => sum + p * FIELDS[i].score, 0), ref.t20.ev);
  });
}

test('Feldmitten der benannten Ziele', () => {
  const points = targets();
  for (const [label, y] of [['S20', 134.7], ['D20', 166], ['T20', 103.4]]) {
    assert.equal(points.find(t => t.label === label).y, y);
  }
});

test('Worker: Schwelle, Versatz, Vergleich und Fehlerantwort', async () => {
  const ref = reference.weit;
  const deviations = throwsFor(...ref.args).map(({ hit }) => ({ dx: hit.x, dy: hit.y }));
  const messages = [];
  globalThis.self = { postMessage: (data, transfer) => messages.push(structuredClone(data, { transfer })) };
  try {
    await import('../../src/localdarts/server/static/spread/worker.js');
    self.onmessage({ data: { id: 1, deviations: deviations.slice(1) } });
    self.onmessage({ data: { id: 2, deviations } });
    self.onmessage({ data: { id: 3, deviations: [{ dx: NaN, dy: 1 }] } });
  } finally {
    delete globalThis.self;
  }
  const [short, full, error] = messages;
  assert.deepEqual(short, { id: 1, count: 59 });
  assert.equal(full.id, 2);
  assert.equal(full.count, 60);
  assert.equal(full.profile.n, 60);
  close(full.best.x, ref.best.x, 0.01);
  close(full.best.y, ref.best.y, 0.01);
  close(full.map.values[90 * 181 + 90], ref.map.samples[0][2]);
  assert.deepEqual(full.compare.map(t => t.label), ['T20', 'T19', 'Bull']);
  close(full.compare[0].ev, ref.t20.ev);
  for (const { label, ev } of full.compare) {
    const point = targets().find(t => t.label === label.toUpperCase());
    const q = outcomeProbs(full.profile, point);
    close(ev, q.reduce((sum, p, i) => sum + p * FIELDS[i].score, 0));
  }
  assert.equal(error.id, 3);
  assert.ok(error.error);
});
