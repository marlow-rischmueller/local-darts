import test from 'node:test';
import assert from 'node:assert/strict';
import { createMilestoneNotices, milestoneMarkup } from '../../src/localdarts/server/static/neu/milestones.js';

const row = (key = 'first_180', value = 180, source = 'd3') => ({
  profile_id: 'p1', key, value, source, label: 'Erste 180', match_id: 'm', date: '2026-12-03T20:00:00Z',
});
const state = (revision, darts = [], status = 'LAEUFT') => ({
  match_id: 'm', rules_version: 'x01-v1', revision, darts: darts.map((dart_id) => ({ dart_id })), status, profiles: { Anna: 'p1' },
});

function harness() {
  let items = [], revision = 0, painted = '', serial = 0;
  const timers = new Map();
  const notices = createMilestoneNotices({
    api: async () => ({ code: 200, data: { match_id: 'm', revision, items } }),
    paint: (text) => { painted = text; },
    schedule: (fn, ms) => { const id = ++serial; timers.set(id, { fn, ms }); return id; },
    cancel: (id) => timers.delete(id),
  });
  return { notices, timers, text: () => painted,
    update: async (st, rows) => { revision = st.revision; items = rows; await notices.observe(st); },
  };
}

test('Profil zeigt erreichte Werte mit Datum/Partielink und nächste Ziele, HTML wird escaped', () => {
  const html = milestoneMarkup({ matches: 1, achieved: [{ ...row(), label: '<180>' }],
    next: [{ key: 'matches_10', label: '10 gewertete Partien' }] });
  assert.match(html, /Meilensteine/);
  assert.match(html, /&lt;180&gt;/);
  assert.match(html, /href="#\/sieg\/m"/);
  assert.match(html, /180/);
  assert.match(html, /03\.12\.2026/);
  assert.match(html, /10 gewertete Partien/);
});

test('Bestehende Momente werden beim Einstieg und nach Neuladen unterdrückt', async () => {
  for (let reload = 0; reload < 2; reload++) {
    const h = harness();
    await h.update(state(3, ['d1', 'd2', 'd3']), [row()]);
    assert.equal(h.text(), '');
    await h.update(state(4, ['d1', 'd2', 'd3']), [row()]);
    assert.equal(h.text(), '');
  }
});

test('Neue Leistung erscheint einmal, verschwindet nach 2,5 s und wird bei Korrektur entfernt', async () => {
  const h = harness();
  await h.update(state(0), []);
  await h.update(state(3, ['d1', 'd2', 'd3']), [row()]);
  assert.match(h.text(), /Anna.*Erste 180.*180/);
  assert.ok([...h.timers.values()].some((timer) => timer.ms === 2500));
  await h.update(state(4, ['d1', 'd2', 'd3']), []);
  assert.equal(h.text(), '');
  await h.update(state(5), [row()]);
  assert.equal(h.text(), '');
  await h.update(state(6), [row('highest_finish', 141, 'd9')]);
  const expiry = [...h.timers.values()].find((timer) => timer.ms === 2500);
  expiry.fn();
  assert.equal(h.text(), '');
  await h.update(state(7), [row('highest_finish', 141, 'd9')]);
  assert.equal(h.text(), '');
});

test('Partieabschluss wird beim Spielen eingeblendet und beim direkten Ergebnisaufruf unterdrückt', async () => {
  const h = harness();
  await h.update(state(0), []);
  await h.update(state(4, [], 'BEENDET'), [row('first_win', 1, 'match')]);
  assert.match(h.text(), /Anna/);
  const reloaded = harness();
  await reloaded.update(state(4, [], 'BEENDET'), [row('first_win', 1, 'match')]);
  assert.equal(reloaded.text(), '');
  h.notices.reset();
  assert.equal(h.text(), '');
  assert.equal(h.timers.size, 0);
});

test('Eine Korrektur vorhandener Darts kann einen neuen persönlichen Bestwert erzeugen', async () => {
  const h = harness();
  await h.update(state(3, ['d3']), [row('highest_finish', 100)]);
  assert.equal(h.text(), '');
  await h.update(state(4, ['d3']), [row('highest_finish', 140)]);
  assert.match(h.text(), /140/);
});

test('Eine neue Leistung während der ersten Abfrage geht nicht verloren, veraltete Antworten werden verworfen', async () => {
  const requests = [];
  let text = '';
  const n = createMilestoneNotices({ api: () => new Promise((resolve) => requests.push(resolve)),
    paint: (s) => { text = s; }, schedule: () => 1, cancel: () => {} });
  const first = n.observe(state(0));
  const second = n.observe(state(3, ['d1', 'd2', 'd3']));
  requests[1]({ code: 200, data: { match_id: 'm', revision: 3, items: [row()] } });
  await second;
  assert.match(text, /180/);
  requests[0]({ code: 200, data: { match_id: 'm', revision: 0, items: [] } });
  await first;
  assert.match(text, /180/);
  n.reset();
});

test('Andere Spielmodi erzeugen keine Meilensteinabfragen', async () => {
  let calls = 0;
  const notices = createMilestoneNotices({ api: async () => { calls++; }, paint: () => {} });
  await notices.observe({ ...state(0), rules_version: 'count-up-v1' });
  assert.equal(calls, 0);
});
