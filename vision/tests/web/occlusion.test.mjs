// SIMULIERT: no browser packages, real app handlers with a minimal DOM/fetch fake.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { setImmediate as nextTurn } from 'node:timers/promises';
import { confirmPayload } from '../../src/localdarts_vision/dataset/web/view.mjs';

const web = new URL('../../src/localdarts_vision/dataset/web/', import.meta.url);
const page = readFileSync(new URL('index.html', web), 'utf8');
const select = page.match(/<select\b[^>]*\bid="occlusion"[^>]*>([\s\S]*?)<\/select>/)[1];
const options = [...select.matchAll(/<option\b([^>]*)>/g)].map(([, attrs]) => ({
  value: attrs.match(/\bvalue=["']([^"']*)["']/)?.[1] ?? '',
  selected: /\bselected\b/.test(attrs),
}));
const defaultOcclusion = (options.find(option => option.selected) ?? options[0]).value;

test('Verdeckung hat beim Öffnen und Formular-Reset keine Vorauswahl', async t => {
  assert.equal(defaultOcclusion, '');
  const { element } = await browser(t);
  assert.equal(element('occlusion').value, '');
});

for (const value of [undefined, null, '']) {
  test(`confirmPayload verlangt ausdrückliche Verdeckung (${String(value)})`, () => {
    const result = confirmPayload({ step_id: 'P01-1', outcome: 'bestaetigt', field: 'T20',
      method: 'keine', occlusion: value });
    assert.ok(result.error, JSON.stringify(result));
  });
}

async function browser(t) {
  const elements = new Map();
  class Element {
    value = ''; hidden = false; disabled = false; textContent = ''; innerHTML = '';
    classList = { toggle() {}, add() {}, remove() {} };
    listeners = new Map();
    addEventListener(name, fn) { this.listeners.set(name, fn); }
    querySelector(selector) { return element(`${this.id}/${selector}`); }
    querySelectorAll() { return []; }
    setAttribute() {}
    reset() {
      element('occlusion').value = defaultOcclusion;
      element('method').value = 'keine';
      element('uncertainty').value = '3';
    }
  }
  function element(id) {
    if (!elements.has(id)) elements.set(id, Object.assign(new Element(), { id }));
    return elements.get(id);
  }
  const state = { phase: 'BESTAETIGUNG', scene: { scene_id: 'P01' },
    step: { step_id: 'P01-1', action: 'place', dart: 1,
      target: { x_mm: 0, y_mm: 103, field: 'T20' } },
    capture: { state_id: '0002_P01-1', flags: [] }, cameras: {}, darts: [] };
  const posts = [];
  const globals = ['document', 'window', 'fetch', 'setTimeout', 'clearTimeout'];
  const saved = globals.map(key => [key, Object.getOwnPropertyDescriptor(globalThis, key)]);
  t.after(() => {
    for (const [key, descriptor] of saved) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor);
      else delete globalThis[key];
    }
  });
  globalThis.document = { getElementById: element, querySelector: element,
    querySelectorAll: () => [], addEventListener() {}, body: { dataset: {} } };
  globalThis.window = { confirm: () => true };
  const timers = [];
  globalThis.setTimeout = (fn) => { timers.push(fn); return 0; };
  globalThis.clearTimeout = () => {};
  globalThis.fetch = async (url, init) => {
    if (init.method === 'POST') posts.push({ url, payload: JSON.parse(init.body) });
    return { ok: true, status: 200, text: async () => JSON.stringify(state) };
  };
  await import(new URL(`app.mjs?occlusion-test=${encodeURIComponent(t.name)}`, web));
  await nextTurn();
  assert.equal(element('connection').hidden, true, element('connection').textContent);
  assert.equal(element('confirmation').hidden, false, 'Harness erreicht Bestätigung');
  return { element, posts, state, timers };
}

test('Browser sendet Sollbestätigung ohne Auswahl nicht an /api/confirm', async t => {
  const { element, posts } = await browser(t);
  // Simuliert bewusst einen leeren Wert, unabhängig vom separaten HTML-Default-Test.
  element('occlusion').value = '';
  element('confirm-target').listeners.get('click')();
  await nextTurn();
  assert.deepEqual(posts, []);
  assert.ok(element('message').textContent.trim());
});

test('Browser sendet die ausdrücklich gewählte Verdeckung', async t => {
  const { element, posts } = await browser(t);
  element('occlusion').value = 'teilweise';
  element('confirm-target').listeners.get('click')();
  await nextTurn();
  assert.equal(posts.length, 1, element('message').textContent || element('connection').textContent);
  assert.equal(posts[0].url, './api/confirm');
  assert.equal(posts[0].payload.occlusion, 'teilweise');
});

test('Nach Absenden startet die nächste Aufnahme ohne Vorauswahl', async t => {
  const { element, posts, state, timers } = await browser(t);
  element('occlusion').value = 'teilweise';
  element('confirm-target').listeners.get('click')();
  await nextTurn();
  assert.equal(posts.length, 1);
  Object.assign(state, { step: { ...state.step, step_id: 'P01-2', dart: 2 },
    capture: { state_id: '0003_P01-2', flags: [] } });
  for (const fn of timers.splice(0)) await fn();
  await nextTurn();
  assert.equal(element('occlusion').value, '');
});
