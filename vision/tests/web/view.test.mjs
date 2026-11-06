// SIMULIERT: /api/state -> pure display model and explicit confirmation payload.
// Unspecified form shape: flat API-like fields plus target/useTarget. Position
// options may be numbers or {value,label}. No banner wording is prescribed.
import test from 'node:test';
import assert from 'node:assert/strict';

const moduleUrl = new URL('../../src/localdarts_vision/dataset/web/view.mjs', import.meta.url);
const viewTest = (name, fn) => test(name, async () => fn(await import(moduleUrl)));
const phases = ['STARTEN', 'REFERENZ_STABILISIERT', 'BEREIT', 'AENDERUNG_ERKANNT', 'RUHE_ABWARTEN', 'AUFNAHME', 'BESTAETIGUNG', 'SZENE_ENDE', 'PLAN_ENDE', 'KAMERA_FEHLER'];

function state(overrides = {}) {
  return {
    schema: 1, dataset_id: 'probe-test', plan_id: 'probe-v1', split: 'probe',
    phase: 'BEREIT', phase_text: 'Bitte Dart 2 stecken',
    scene: { scene_id: 'P01', index: 1, count: 9, tags: ['cluster'] },
    step: {
      step_id: 'P01-2', action: 'place', dart: 2,
      target: { x_mm: 3, y_mm: 166, field: 'D20', ring_zone: 'double', boundary: null },
      instruction: 'Dart 2 von 3: D20, 3 mm neben Dart 1.', index: 2, count: 21,
    },
    darts: [
      { dart: 1, planned: { x_mm: 0, y_mm: 166, field: 'D20' }, confirmed: null, status: 'gesteckt' },
      { dart: 2, planned: { x_mm: 3, y_mm: 166, field: 'D20' }, confirmed: null, status: 'naechster' },
    ],
    cameras: Object.fromEntries(['S15', 'S16', 'S20'].map((id) => [id, {
      status: 'FRISCH', fps: 29.8, identity: true, motion: 0.0001, changed_px: 27, reason: null,
    }])),
    capture: { state_id: null, flags: [], ausloeser: null, change: {} },
    progress: { placed: 1, planned: 21 }, error: null,
    ...overrides,
  };
}

function form(overrides = {}) {
  return {
    step_id: 'P01-2', outcome: 'bestaetigt', field: 'D20',
    method: 'klick_grafik', x_mm: 2, y_mm: 166, uncertainty_mm: 3,
    occlusion: 'teilweise', note: 'Spitze sichtbar',
    target: { x_mm: 0, y_mm: 103, field: 'T20' }, useTarget: false,
    ...overrides,
  };
}

function valid(payload) {
  assert.ok(payload && !payload.error, `unexpected error: ${JSON.stringify(payload)}`);
  return payload;
}

function rejected(payload) {
  assert.ok(payload && typeof payload.error === 'string' && payload.error.trim().length > 0, `expected {error}, got ${JSON.stringify(payload)}`);
}

viewTest('viewModel provides the agreed display model', ({ viewModel }) => {
  const vm = viewModel(state());
  for (const key of ['banner', 'instruction', 'darts', 'showConfirm', 'showManual', 'showRetake', 'cameras', 'flags', 'progressText']) assert.ok(key in vm, `missing ${key}`);
  assert.equal(typeof vm.banner.text, 'string');
  assert.equal(typeof vm.banner.severity, 'string');
  assert.equal(typeof vm.showRetake, 'boolean');
  assert.equal(vm.instruction, state().step.instruction);
});

for (const phase of phases) {
  viewTest(`showConfirm is true only in BESTAETIGUNG: ${phase}`, ({ viewModel }) => {
    assert.equal(viewModel(state({ phase })).showConfirm, phase === 'BESTAETIGUNG');
  });
}

viewTest('manual capture is unavailable while confirming', ({ viewModel }) => {
  assert.equal(viewModel(state({ phase: 'BESTAETIGUNG' })).showManual, false);
});

viewTest('manual fallback is offered in BEREIT', ({ viewModel }) => {
  assert.equal(viewModel(state()).showManual, true);
});

viewTest('KAMERA_FEHLER banner includes camera reason with severity fehler', ({ viewModel }) => {
  const input = state({ phase: 'KAMERA_FEHLER', error: 'S16: Bild eingefroren' });
  input.cameras.S16 = { status: 'EINGEFROREN', identity: true, fps: 0, motion: 0, changed_px: 0, reason: 'Bild eingefroren' };
  const vm = viewModel(input);
  assert.equal(vm.banner.severity, 'fehler');
  assert.match(vm.banner.text, /Bild eingefroren/);
});

viewTest('camera failure remains visible when only per-camera reason is provided', ({ viewModel }) => {
  const input = state({ phase: 'KAMERA_FEHLER', error: null });
  input.cameras.S15.status = 'FEHLT'; input.cameras.S15.reason = 'Kamera getrennt';
  const vm = viewModel(input);
  assert.equal(vm.banner.severity, 'fehler');
  assert.match(vm.banner.text, /Kamera getrennt/);
});

viewTest('camera models retain IDs, health and measured values', ({ viewModel }) => {
  const vm = viewModel(state());
  assert.deepEqual(vm.cameras.map((c) => c.id).sort(), ['S15', 'S16', 'S20']);
  for (const camera of vm.cameras) {
    assert.equal(camera.status, 'FRISCH'); assert.equal(camera.ok, true);
    assert.equal(camera.reason, null); assert.equal(camera.fps, 29.8);
    assert.equal(camera.motion, 0.0001); assert.equal(camera.changed_px, 27);
  }
});

viewTest('camera with invalid identity is never ok', ({ viewModel }) => {
  const input = state(); input.cameras.S20.identity = false;
  const camera = viewModel(input).cameras.find((c) => c.id === 'S20');
  assert.equal(camera.ok, false);
});

viewTest('capture flags are exposed visibly in the display model', ({ viewModel }) => {
  const input = state(); input.capture.flags = ['aenderung_nicht_in_allen_kameras', 'nicht_stabil'];
  const vm = viewModel(input);
  assert.deepEqual(vm.flags, input.capture.flags);
});

viewTest('progress text includes placed and planned counts', ({ viewModel }) => {
  const text = viewModel(state({ progress: { placed: 7, planned: 21 } })).progressText;
  assert.equal(typeof text, 'string'); assert.match(text, /\b7\b/); assert.match(text, /\b21\b/);
});

viewTest('dart status maps to kind and stable numbered labels', ({ viewModel }) => {
  for (const kind of ['naechster', 'gesteckt', 'bestaetigt', 'offen']) {
    const input = state(); input.darts = [{ dart: 3, planned: { x_mm: -2, y_mm: 166, field: 'D20' }, confirmed: null, status: kind }];
    const darts = viewModel(input).darts;
    assert.equal(darts.length, 1);
    assert.equal(darts[0].dart, 3); assert.equal(darts[0].kind, kind);
    assert.equal(darts[0].x_mm, -2); assert.equal(darts[0].y_mm, 166);
    assert.match(String(darts[0].label), /3/);
  }
});

viewTest('confirmed measured position takes precedence over planned target', ({ viewModel }) => {
  const input = state();
  input.darts = [{ dart: 1, status: 'bestaetigt', planned: { x_mm: 0, y_mm: 166, field: 'D20' },
    confirmed: { field: 'S20', position: { x_mm: 4, y_mm: 158, method: 'vermessen', uncertainty_mm: 2 } } }];
  const dart = viewModel(input).darts[0];
  assert.equal(dart.kind, 'bestaetigt'); assert.equal(dart.x_mm, 4); assert.equal(dart.y_mm, 158);
});

viewTest('viewModel leaves the API state unchanged', ({ viewModel }) => {
  const input = state(); const before = structuredClone(input);
  viewModel(input); assert.deepEqual(input, before);
});

viewTest('confirmPayload builds API payload with explicitly entered field and position', ({ confirmPayload }) => {
  assert.deepEqual(valid(confirmPayload(form())), {
    step_id: 'P01-2', outcome: 'bestaetigt', field: 'D20',
    position: { x_mm: 2, y_mm: 166, method: 'klick_grafik', uncertainty_mm: 3 },
    occlusion: 'teilweise', note: 'Spitze sichtbar',
  });
});

viewTest('method keine clears all position values, including stale input', ({ confirmPayload }) => {
  const payload = valid(confirmPayload(form({ method: 'keine', x_mm: 99, y_mm: 103, uncertainty_mm: 0.5 })));
  assert.deepEqual(payload.position, { x_mm: null, y_mm: null, method: 'keine', uncertainty_mm: null });
});

for (const outcome of ['bestaetigt', 'korrigiert']) {
  for (const field of ['', '   ', undefined]) {
    viewTest(`${outcome} requires explicit field (${JSON.stringify(field)})`, ({ confirmPayload }) => {
      rejected(confirmPayload(form({ outcome, field })));
    });
  }
}

for (const method of ['klick_grafik', 'sicht_soll']) {
  viewTest(`${method} rejects uncertainty below 2 mm`, ({ confirmPayload }) => {
    for (const uncertainty_mm of [0, 0.5, 1.99]) rejected(confirmPayload(form({ method, uncertainty_mm })));
  });
  viewTest(`${method} accepts exactly 2 mm uncertainty`, ({ confirmPayload }) => {
    assert.equal(valid(confirmPayload(form({ method, uncertainty_mm: 2 }))).position.uncertainty_mm, 2);
  });
  viewTest(`${method} offers only 2, 3, 5, 10 mm`, ({ positionOptions }) => {
    const options = positionOptions(method).map((p) => Number(typeof p === 'object' ? p.value : p));
    assert.deepEqual(options, [2, 3, 5, 10]);
  });
}

viewTest('vermessen offers the agreed uncertainty choices', ({ positionOptions }) => {
  const options = positionOptions('vermessen').map((p) => Number(typeof p === 'object' ? p.value : p));
  assert.deepEqual(options, [2, 3, 5, 10]);
});

viewTest('non-keine methods reject nonpositive or missing uncertainty', ({ confirmPayload }) => {
  for (const method of ['klick_grafik', 'sicht_soll', 'vermessen']) {
    for (const uncertainty_mm of [0, -1, null, undefined, '', NaN, Infinity]) {
      rejected(confirmPayload(form({ method, uncertainty_mm })));
    }
  }
});

viewTest('position coordinates must be finite and explicitly supplied', ({ confirmPayload }) => {
  for (const bad of [null, undefined, '', NaN, Infinity]) {
    rejected(confirmPayload(form({ x_mm: bad })));
    rejected(confirmPayload(form({ y_mm: bad })));
  }
});

for (const useTarget of [undefined, false, 'true', 1]) {
  viewTest(`target is never adopted without literal useTarget true (${JSON.stringify(useTarget)})`, ({ confirmPayload }) => {
    for (const method of ['klick_grafik', 'sicht_soll', 'vermessen']) {
      rejected(confirmPayload(form({ method, useTarget, x_mm: undefined, y_mm: undefined, field: 'S20' })));
      const explicit = valid(confirmPayload(form({ method, useTarget, field: 'D20' })));
      assert.equal(explicit.field, 'D20');
      assert.equal(explicit.position.x_mm, 2); assert.equal(explicit.position.y_mm, 166);
    }
  });
}

viewTest('target never fills an empty field even when useTarget is true', ({ confirmPayload }) => {
  rejected(confirmPayload(form({ useTarget: true, field: '' })));
});

viewTest('method keine never adopts target coordinates, even when opted in', ({ confirmPayload }) => {
  const payload = valid(confirmPayload(form({ method: 'keine', useTarget: true })));
  assert.deepEqual(payload.position, { x_mm: null, y_mm: null, method: 'keine', uncertainty_mm: null });
});

viewTest('explicit conflict acceptance is forwarded to the API', ({ confirmPayload }) => {
  assert.equal(valid(confirmPayload(form({ accept_conflict: true }))).accept_conflict, true);
});

viewTest('unbestimmt and nicht_platziert can omit field with method keine', ({ confirmPayload }) => {
  for (const outcome of ['unbestimmt', 'nicht_platziert']) {
    const payload = valid(confirmPayload(form({ outcome, field: '', method: 'keine' })));
    assert.equal(payload.outcome, outcome);
    assert.equal(payload.position.x_mm, null); assert.equal(payload.position.y_mm, null);
  }
});

viewTest('confirmPayload leaves entered form and target unchanged', ({ confirmPayload }) => {
  const input = form(); const before = structuredClone(input);
  confirmPayload(input); assert.deepEqual(input, before);
});

const deviation = { changed_px: { S15: 120, S16: 3, S20: 40 }, min_change_px: 25, darts_on_board: [1, 2] };
const load = () => import(moduleUrl);
test('Boardabweichung zeigt Warnbanner, Hinweis und Ausweg', async () => {
  const { viewModel } = await load();
  const vm = viewModel({ phase: 'BOARD_ABWEICHUNG', phase_text: 'Board weicht ab', deviation });
  assert.equal(vm.banner.severity, 'warnung');
  assert.equal(vm.showDeviation, true);
  assert.equal(vm.showManual, false);
  assert.match(vm.deviationText, /S15 120 px/);
  assert.match(vm.deviationText, /1, 2/);
  assert.equal(vm.deviationDarts, '1, 2');
});

test('Ohne Abweichung bleibt der Hinweis verborgen', async () => {
  const { viewModel } = await load();
  const vm = viewModel({ phase: 'BEREIT', deviation: null });
  assert.equal(vm.showDeviation, false);
  assert.equal(vm.showManual, true);
});

test('Belegung wird ausdrücklich gelesen', async () => {
  const { acceptPayload } = await load();
  assert.deepEqual(acceptPayload({ reason: ' Dart fiel heraus ', darts: '1, 2' }),
    { reason: 'Dart fiel heraus', darts_on_board: [1, 2] });
  assert.deepEqual(acceptPayload({ reason: 'leer', darts: '  ' }), { reason: 'leer', darts_on_board: [] });
  assert.ok(acceptPayload({ reason: '', darts: '1' }).error);
  assert.ok(acceptPayload({ reason: 'x', darts: '1,a' }).error);
  assert.ok(acceptPayload({ reason: 'x', darts: '1,1' }).error);
  assert.ok(acceptPayload({ reason: 'x', darts: '4' }).error);
});

test('Hinweis der Sitzung steht im Banner', async () => {
  const { viewModel } = await load();
  const vm = viewModel({ phase: 'RUHE_ABWARTEN', notice: 'Bild nicht ruhig, Aufnahme wiederholt, 2-mal' });
  assert.match(vm.banner.text, /wiederholt, 2-mal/);
});

viewTest('Teilentnahme behält Anweisung und markiert nur entnommene Darts', ({ viewModel }) => {
  const instruction = 'Bitte nur Dart 2 entfernen; Darts 1 und 3 stecken lassen.';
  const vm = viewModel(state({ step: { action: 'remove', darts: [2], instruction } }));
  assert.equal(vm.instruction, instruction);
  assert.match(vm.banner.text, /nur Dart 2 entfernen/);
  assert.equal(vm.darts.find(d => d.dart === 2).removing, true);
  assert.equal(vm.darts.find(d => d.dart === 1).removing, false);
});

viewTest('Leeres Board statt Teilentnahme warnt sichtbar', ({ viewModel }) => {
  const vm = viewModel(state({ phase: 'BESTAETIGUNG', capture: { flags: ['leer_statt_teilentnahme'] } }));
  assert.equal(vm.banner.severity, 'warnung');
  assert.match(vm.banner.text, /leer.*Steckt noch/i);
});

viewTest('Dart-Set bleibt während der Szene sichtbar und Wechsel fällt auf', ({ viewModel }) => {
  for (const phase of phases) {
    const vm = viewModel(state({ phase, scene: { dart_set: 2, dart_set_changed: true } }));
    assert.match(vm.banner.text, /Set 2 verwenden/);
    assert.match(vm.banner.text, /SETWECHSEL/);
  }
});

viewTest('Grenzfall-Bestätigung erinnert an Unbestimmt', ({ viewModel }) => {
  const input = state({ phase: 'BESTAETIGUNG' });
  input.step.target.boundary = { kind: 'ring', side: 'D20' };
  assert.match(viewModel(input).banner.text, /Spitze prüfen; im Zweifel Unbestimmt wählen\./);
});
