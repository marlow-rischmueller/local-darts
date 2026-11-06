import { segmentAt } from './board.mjs';

const phaseInfo = {
  STARTEN: ['Starten · Kameras verbinden', 'warten'],
  REFERENZ_STABILISIERT: ['Referenz · Ruhe abwarten', 'warten'],
  BEREIT: ['Bereit · Dart platzieren', 'bereit'],
  AENDERUNG_ERKANNT: ['Bewegung erkannt · Hände zurück', 'warten'],
  RUHE_ABWARTEN: ['Ruhe abwarten · Board nicht berühren', 'warten'],
  AUFNAHME: ['Aufnahme · Bitte warten', 'aufnahme'],
  BESTAETIGUNG: ['Bestätigung · Aufnahme prüfen', 'bestaetigung'],
  BOARD_ABWEICHUNG: ['Board weicht ab', 'warnung'],
  SZENE_ENDE: ['Szene abgeschlossen', 'bereit'],
  PLAN_ENDE: ['Plan abgeschlossen · Vielen Dank', 'bereit'],
  KAMERA_FEHLER: ['Kamerafehler', 'fehler'],
};
const list = (v) => Array.isArray(v) ? v : [];
const numeric = (v) => typeof v === 'number' && Number.isFinite(v);
const point = (v) => numeric(v?.x_mm) && numeric(v?.y_mm);

export function viewModel(input = {}) {
  const state = input ?? {}, phase = state.phase ?? 'STARTEN';
  const [title, severity] = phaseInfo[phase] ?? ['Unbekannter Zustand', 'warten'];
  const cameras = Object.entries(state.cameras ?? {}).map(([id, value]) => {
    const c = value ?? {};
    return { id, status: c.status ?? 'UNBEKANNT', ok: c.status === 'FRISCH' && c.identity === true,
      identity: c.identity, fps: numeric(c.fps) ? c.fps : null,
      motion: numeric(c.motion) ? c.motion : null, changed_px: numeric(c.changed_px) ? c.changed_px : null,
      reason: c.reason ?? null };
  });
  const errors = [state.error, ...cameras.filter((c) => !c.ok).map((c) => c.reason ? `${c.id}: ${c.reason}` : '')].filter(Boolean);
  const darts = list(state.darts).filter(Boolean).map((d) => {
    const actual = d.confirmed?.position;
    const p = point(actual) && actual.method !== 'keine' ? actual : d.planned;
    return { dart: d.dart, label: String(d.dart ?? '?'), kind: d.status ?? 'offen',
      removing: state.step?.action === 'remove' && list(state.step.darts).includes(d.dart),
      x_mm: p?.x_mm ?? null, y_mm: p?.y_mm ?? null, planned: d.planned ?? null,
      confirmed: d.confirmed ?? null, positionKnown: point(actual) && actual.method !== 'keine',
      field: d.confirmed?.field ?? d.planned?.field ?? '—' };
  });
  const step = state.step ?? {}, target = step.target;
  const targetPoint = point(target);
  const near = darts.some((a, i) => point(a) && darts.some((b, j) => i !== j && point(b) && Math.hypot(a.x_mm - b.x_mm, a.y_mm - b.y_mm) < 15));
  const boundary = target?.boundary;
  const deviation = phase === 'BOARD_ABWEICHUNG' ? state.deviation ?? {} : null;
  const expected = list(deviation?.darts_on_board).join(', ');
  const emptyWarning = phase === 'BESTAETIGUNG' && list(state.capture?.flags).includes('leer_statt_teilentnahme');
  const setText = state.scene?.dart_set ? `${state.scene.dart_set_changed ? 'SETWECHSEL · ' : ''}Set ${state.scene.dart_set} verwenden` : '';
  const boundaryHint = phase === 'BESTAETIGUNG' && boundary ? 'Spitze prüfen; im Zweifel Unbestimmt wählen.' : '';
  return {
    phase, banner: { text: [setText, title, state.phase_text, step.action === 'remove' ? step.instruction : '',
      emptyWarning ? 'Board wirkt leer statt Teilentnahme. Belegung mit „Steckt noch“ ausdrücklich prüfen.' : '',
      boundaryHint, state.notice, ...errors].filter(Boolean).join(' · '),
      severity: emptyWarning || state.scene?.dart_set_changed && ['STARTEN', 'REFERENZ_STABILISIERT'].includes(phase) ? 'warnung' : severity },
    instruction: step.instruction ?? state.phase_text ?? 'Auf Sitzung warten …',
    occupancy: list(state.capture?.darts_before).map(dart => ({ dart,
      checked: list(state.capture?.darts_on_board).includes(dart) })),
    darts, target, showZoom: targetPoint && (!!boundary || near),
    boundaryText: boundary ? `Spitze auf der ${boundary.side ?? target.field}-Seite, ${boundary.distance_mm ?? '?'} mm neben dem Draht` : 'Enger Cluster · Zielposition in der Mitte · Ausschnitt ±30 mm',
    showConfirm: phase === 'BESTAETIGUNG', showManual: !['BESTAETIGUNG', 'BOARD_ABWEICHUNG'].includes(phase),
    showDeviation: !!deviation, deviationDarts: expected,
    deviationText: deviation ? `Das Board passt nicht zur letzten Aufnahme (${Object.entries(deviation.changed_px ?? {}).map(([id, px]) => `${id} ${px} px`).join(', ')}, Grenze ${deviation.min_change_px ?? '?'} px). Erwartet: Darts ${expected || 'keine'}. Stand wiederherstellen, dann geht es automatisch weiter.` : '',
    showRetake: phase === 'BESTAETIGUNG', cameras, flags: list(state.capture?.flags),
    progressText: `${state.progress?.placed ?? 0} von ${state.progress?.planned ?? '?'} Platzierungen · Szene ${state.scene?.index ?? '?'} / ${state.scene?.count ?? '?'} · Schritt ${step.index ?? '?'} / ${step.count ?? '?'}`,
  };
}

export function acceptPayload(form = {}) {
  const reason = String(form.reason ?? '').trim();
  if (!reason) return { error: 'Grund für die Abweichung angeben.' };
  const parts = String(form.darts ?? '').split(/[\s,;]+/).filter(Boolean);
  if (!parts.every((p) => /^[1-3]$/.test(p))) return { error: 'Steckende Darts als Nummern 1 bis 3 angeben, z. B. 1, 2. Leer bedeutet: keine.' };
  const darts = parts.map(Number);
  if (new Set(darts).size !== darts.length) return { error: 'Jede Dart-Nummer nur einmal angeben.' };
  return { reason, darts_on_board: darts };
}

export const positionOptions = () => [2, 3, 5, 10];

export function normalizeField(value) {
  const text = String(value ?? '').trim().toUpperCase().replace(/\s+/g, '');
  return ({ BULL: 'D25', BULLSEYE: 'D25', '50': 'D25', '25': 'S25', OUTERBULL: 'S25', SINGLEBULL: 'S25', DOUBLEBULL: 'D25', MISS: 'MISS' })[text] ?? text;
}
export const validField = (field) => /^(?:[SDT](?:[1-9]|1[0-9]|20)|[SD]25|MISS)$/.test(field);

export function confirmPayload(form = {}) {
  const error = (message) => ({ error: message });
  if (!String(form.step_id ?? '').trim()) return error('Schritt fehlt. Bitte Zustand neu laden.');
  if (!['bestaetigt', 'korrigiert', 'unbestimmt', 'nicht_platziert'].includes(form.outcome)) return error('Ergebnis auswählen.');
  const field = normalizeField(form.field);
  if (['bestaetigt', 'korrigiert'].includes(form.outcome) && !field) return error('Trefferfeld ausdrücklich eingeben oder die Sollposition bestätigen.');
  if (field && !validField(field)) return error('Feld ungültig: S/D/T + 1–20, S25, D25 (Bull) oder Miss.');
  const method = form.method ?? 'keine';
  if (!['keine', 'sicht_soll', 'klick_grafik', 'vermessen'].includes(method)) return error('Positionsmethode ungültig.');
  let position = { x_mm: null, y_mm: null, method, uncertainty_mm: null };
  if (method !== 'keine') {
    const source = form.useTarget === true ? form.target : form;
    // Empty strings and null must never become zero through Number().
    const supplied = (v) => (typeof v === 'number' || typeof v === 'string' && v.trim() !== '') && Number.isFinite(Number(v));
    if (!supplied(source?.x_mm) || !supplied(source?.y_mm)) return error('Beide Positionskoordinaten ausdrücklich angeben.');
    if (!supplied(form.uncertainty_mm) || Number(form.uncertainty_mm) <= 0) return error('Positive Positionsunsicherheit in mm angeben.');
    if (['sicht_soll', 'klick_grafik'].includes(method) && Number(form.uncertainty_mm) < 2) return error('Sicht/Klick erfordert mindestens 2 mm Unsicherheit.');
    position = { x_mm: Number(source.x_mm), y_mm: Number(source.y_mm), method, uncertainty_mm: Number(form.uncertainty_mm) };
    if (Math.hypot(position.x_mm, position.y_mm) > 225) return error('Position liegt außerhalb des Surrounds (225 mm).');
  }
  const occlusion = form.occlusion ?? 'keine';
  if (!['keine', 'teilweise', 'stark'].includes(occlusion)) return error('Verdeckung ungültig.');
  const payload = { step_id: form.step_id, outcome: form.outcome, field: field || null, position, occlusion, note: String(form.note ?? '') };
  if (form.accept_conflict === true) payload.accept_conflict = true;
  return payload;
}

export function positionConflict(payload) {
  const p = payload?.position;
  return !!payload?.field && point(p) && segmentAt(p.x_mm, p.y_mm) !== payload.field;
}
