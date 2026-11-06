import { boardMarkup, markerMarkup, boundaryMarkup, zoomViewBox, clickToBoard, segmentAt, escapeHTML as esc } from './board.mjs';
import { viewModel, confirmPayload, positionConflict, acceptPayload } from './view.mjs';

const $ = (id) => document.getElementById(id);
const cameraIds = ['S15', 'S16', 'S20'];
const kindText = { naechster: 'als Nächstes', gesteckt: 'gesteckt', bestaetigt: 'bestätigt', offen: 'offen' };
let state = {}, connected = false, busy = false, formKey = '', pendingConflict = null;
let revision = 0, selection = null, deviationKey = '';
const rendered = new WeakMap();
function html(element, markup) {
  if (rendered.get(element) !== markup) { element.innerHTML = markup; rendered.set(element, markup); }
}
function message(text = '') { $('message').textContent = text; $('message').hidden = !text; }
function resetConflict() { pendingConflict = null; $('conflict').hidden = true; }
function currentKey() { return `${state.step?.step_id ?? ''}:${state.capture?.state_id ?? ''}`; }

$('board-host').innerHTML = boardMarkup();
$('zoom-host').innerHTML = boardMarkup({ id: 'zoom-svg' });
const boards = [$('board-svg'), $('zoom-svg')];

function availability() {
  document.querySelectorAll('button').forEach((b) => { b.disabled = busy || !connected; });
  document.querySelectorAll('#confirm-form input, #confirm-form select, #confirm-form textarea').forEach((input) => { input.disabled = busy; });
  const target = state.step?.target;
  $('confirm-target').disabled ||= !target?.field || !Number.isFinite(target?.x_mm) || !Number.isFinite(target?.y_mm);
}

function drawSelection() {
  const p = selection;
  const markup = p ? `<path class="selection-symbol" d="M ${p.x_mm} ${-p.y_mm - 2.5} l 2.5 2.5 l -2.5 2.5 l -2.5 -2.5 Z"/>
    <text class="selection-text" x="${p.x_mm + 4}" y="${-p.y_mm + 5}">Ist ${esc(segmentAt(p.x_mm, p.y_mm))}</text>` : '';
  boards.forEach((svg) => html(svg.querySelector('[data-layer="selection"]'), markup));
}

function coordinateMode() {
  const method = $('method').value;
  $('coordinates').hidden = method === 'keine';
  $('x-mm').readOnly = $('y-mm').readOnly = method !== 'vermessen';
  const x = $('x-mm').value, y = $('y-mm').value;
  selection = method !== 'keine' && x.trim() && y.trim() && Number.isFinite(Number(x)) && Number.isFinite(Number(y)) ?
    { x_mm: Number(x), y_mm: Number(y) } : null;
  $('selection-info').textContent = selection ?
    `${method === 'vermessen' ? 'Vermessen' : 'Grafikklick'}: ${segmentAt(selection.x_mm, selection.y_mm)} · x ${selection.x_mm.toFixed(1)} / y ${selection.y_mm.toFixed(1)} mm · Unsicherheit ${$('uncertainty').value} mm` :
    'Noch keine tatsächliche Position angegeben.';
  drawSelection();
}

function paint() {
  const vm = viewModel(state);
  $('phase').textContent = vm.banner.text;
  $('phase').className = `banner ${vm.banner.severity}`;
  $('session').textContent = `${state.dataset_id ?? 'Sitzung'} · ${state.plan_id ?? 'Plan'} · ${state.split ?? '—'}`;
  document.body.dataset.phase = vm.phase;
  $('instruction').textContent = vm.instruction;
  if (vm.phase === 'SZENE_ENDE') $('instruction').textContent = 'Szene abgeschlossen · Board leer bestätigt';
  if (vm.phase === 'PLAN_ENDE') $('instruction').textContent = 'Plan abgeschlossen';
  $('progress').textContent = vm.progressText;
  html($('dart-order'), vm.darts.map((d) => `<li class="${esc(d.kind)}">${esc(d.dart)} · ${esc(d.field)} · ${esc(kindText[d.kind] ?? d.kind)}${d.kind === 'bestaetigt' && !d.positionKnown ? ' · Position unbekannt (nur Sollpunkt)' : ''}</li>`).join(''));
  $('flags').textContent = vm.flags.length ? `Aufnahmehinweise: ${vm.flags.join(' · ')}` : '';
  $('flags').hidden = !vm.flags.length;
  const cameras = cameraIds.map((id) => vm.cameras.find((c) => c.id === id) ?? { id, status: 'FEHLT', ok: false, reason: 'Keine Kameradaten' });
  html($('cameras'), cameras.map((c) => `<div class="camera ${c.ok ? '' : 'bad'}"><b>${esc(c.id)}</b>
    <span class="cstatus">${esc(c.status)}${c.identity === false ? ' · Identität fehlt' : ''}</span>
    <span>${Number.isFinite(c.fps) ? c.fps.toFixed(1) : '—'} FPS</span>
    <meter min="0" max="0.01" low="0.0015" high="0.003" optimum="0" value="${Number.isFinite(c.motion) ? Math.max(0, c.motion) : 0}" aria-label="Bewegung ${esc(c.id)}" title="Bewegung ${Number.isFinite(c.motion) ? `${(c.motion * 100).toFixed(3)} %` : '—'}"></meter>
    <span>${esc(c.changed_px ?? '—')} px</span>${c.reason ? `<span class="creason">${esc(c.reason)}</span>` : ''}</div>`).join(''));
  const markers = markerMarkup(vm.darts), boundary = boundaryMarkup(vm.target);
  boards.forEach((svg) => {
    html(svg.querySelector('[data-layer="markers"]'), markers);
    html(svg.querySelector('[data-layer="boundary"]'), boundary);
    svg.classList.toggle('can-select', vm.showConfirm && state.step?.action !== 'remove');
  });
  $('zoom-panel').hidden = !vm.showZoom;
  document.querySelector('.guide').classList.toggle('has-zoom', !!vm.showZoom);
  if (vm.showZoom) $('zoom-svg').setAttribute('viewBox', zoomViewBox(vm.target));
  $('boundary-text').textContent = vm.boundaryText;
  $('fallback').hidden = vm.phase === 'BESTAETIGUNG';
  $('manual').hidden = !vm.showManual;
  $('deviation').hidden = !vm.showDeviation;
  $('deviation-text').textContent = vm.deviationText;
  if (!vm.showDeviation) deviationKey = '';
  else if (!deviationKey) { deviationKey = vm.deviationDarts || 'keine'; $('accept-darts').value = vm.deviationDarts; }
  $('confirmation').hidden = !vm.showConfirm;
  $('retake').hidden = !vm.showRetake;
  const removing = state.step?.action === 'remove';
  $('occupancy').hidden = !removing;
  $('correction').hidden = removing;
  $('confirm-target').hidden = removing;
  $('confirm-empty').hidden = !removing;
  $('not-placed').hidden = removing;
  $('uncertain').hidden = removing;
  $('confirm-target').textContent = `Feld ${vm.target?.field ?? '—'} wie geplant bestätigen`;
  if (vm.showConfirm && formKey !== currentKey()) {
    formKey = currentKey();
    $('confirm-form').reset();
    html($('occupancy-options'), vm.occupancy.map(d => `<label><input type="checkbox" name="remaining-dart" value="${d.dart}" ${d.checked ? 'checked' : ''}> Dart ${d.dart} · Steckt noch</label>`).join(''));
    // Set actual checkbox values after reset, even when markup matches the preceding capture.
    $('occupancy-options').querySelectorAll('input').forEach(input => {
      input.checked = vm.occupancy.some(d => d.dart === Number(input.value) && d.checked);
    });
    resetConflict(); message(); coordinateMode();
  } else if (!vm.showConfirm) {
    formKey = ''; resetConflict(); selection = null; drawSelection();
  }
  if (vm.showConfirm) {
    const v = encodeURIComponent(state.capture?.state_id ?? 'live');
    html($('previews'), cameraIds.map((id) => `<figure><img src="./api/preview/${id}.jpg?v=${v}" alt="Vorschau Kamera ${id}"><figcaption>${id} · ${state.mock ? 'Attrappe' : 'Aufnahme'}</figcaption><p class="small preview-error" hidden>Vorschau nicht verfügbar</p></figure>`).join(''));
    $('capture-info').textContent = `Aufnahme ${state.capture?.state_id ?? '—'} · Auslöser ${state.capture?.ausloeser ?? '—'}`;
  }
  availability();
}

async function api(path, payload) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 4000);
  try {
    const response = await fetch(`./api/${path}`, { method: payload === undefined ? 'GET' : 'POST',
      headers: payload === undefined ? { Accept: 'application/json' } : { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: payload === undefined ? undefined : JSON.stringify(payload), cache: 'no-store', signal: controller.signal });
    const text = await response.text();
    let result;
    try { result = text ? JSON.parse(text) : {}; } catch { result = { error: text.slice(0, 300) || 'Ungültige Serverantwort' }; }
    if (!response.ok) {
      const err = new Error(`HTTP ${response.status}: ${typeof result.error === 'string' ? result.error : result.message ?? JSON.stringify(result)}`);
      err.status = response.status; err.body = result; throw err;
    }
    if (path === 'state' && (!result || typeof result !== 'object' || Array.isArray(result) || !text || result.error && !result.phase)) throw new Error('Ungültiger Sitzungszustand');
    return result;
  } finally { clearTimeout(timer); }
}

// A single recursive poll: no setInterval and no overlapping state requests.
async function poll() {
  const started = performance.now(), version = revision;
  try {
    if (!busy) {
      const result = await api('state');
      if (version === revision) {
        state = result; connected = true; $('connection').hidden = true; paint();
      }
    }
  } catch (err) {
    if (version === revision) {
      connected = false;
      $('connection').textContent = `Verbindung verloren · ${err.name === 'AbortError' ? 'Server antwortet nicht' : err.message} · Wiederverbinden …`;
      $('connection').hidden = false; availability();
    }
  } finally { setTimeout(poll, Math.max(0, 250 - (performance.now() - started))); }
}

async function action(path, payload, conflictAllowed = false) {
  if (busy || !connected) return;
  busy = true; revision++; availability(); message();
  const key = currentKey();
  try {
    await api(path, payload);
    resetConflict();
    // Retain the current form until a successful /state refresh identifies the
    // next capture. Freeze actions so an old capture cannot be sent twice.
    connected = false;
    message(path === 'confirm' ? 'Bestätigung gespeichert · Zustand wird aktualisiert …' : 'Aktion ausgeführt · Zustand wird aktualisiert …');
  } catch (err) {
    message(err.name === 'AbortError' ? 'Zeitüberschreitung. Der Zustand wird erneut abgefragt; bitte Aufnahme prüfen.' : err.message);
    if (err.name === 'AbortError' || !err.status) connected = false;
    if (conflictAllowed && [409, 422].includes(err.status) && positionConflict(payload) && currentKey() === key) {
      pendingConflict = { payload: structuredClone(payload), key };
      $('conflict-text').textContent = `Eingegebenes Feld ${payload.field}, Position liegt in ${segmentAt(payload.position.x_mm, payload.position.y_mm)}. Soll dieser Widerspruch ausdrücklich gespeichert werden?`;
      $('conflict').hidden = false;
    }
  } finally { busy = false; availability(); }
}

function entered(outcome, planned = false) {
  return confirmPayload({ step_id: state.step?.step_id, outcome,
    field: planned ? state.step?.target?.field : $('field').value,
    method: planned ? 'sicht_soll' : ['unbestimmt', 'nicht_platziert'].includes(outcome) ? 'keine' : $('method').value,
    x_mm: $('x-mm').value, y_mm: $('y-mm').value, uncertainty_mm: Number($('uncertainty').value),
    occlusion: $('occlusion').value, note: $('note').value, target: state.step?.target, useTarget: planned });
}

function submit(outcome, planned = false) {
  if (state.phase !== 'BESTAETIGUNG' || formKey !== currentKey()) return message('Aufnahme ist nicht mehr aktuell.');
  const payload = entered(outcome, planned);
  if (payload.error) return message(payload.error);
  resetConflict();
  void action('confirm', payload, true);
}

boards.forEach((svg) => svg.addEventListener('click', (event) => {
  if (state.phase !== 'BESTAETIGUNG' || state.step?.action === 'remove' || busy || !connected) return;
  const p = clickToBoard(event.clientX, event.clientY, svg.getBoundingClientRect(), svg.getAttribute('viewBox'));
  const [vx, vy, vw, vh] = svg.getAttribute('viewBox').split(/\s+/).map(Number);
  if (p.x_mm < vx || p.x_mm > vx + vw || -p.y_mm < vy || -p.y_mm > vy + vh || Math.hypot(p.x_mm, p.y_mm) > 225) return;
  $('x-mm').value = String(p.x_mm); $('y-mm').value = String(p.y_mm);
  $('method').value = 'klick_grafik'; $('field').value = segmentAt(p.x_mm, p.y_mm);
  $('more').open = true; resetConflict(); coordinateMode(); message('Klickposition gesetzt. Bitte Feld prüfen und „Korrektur bestätigen“ wählen.');
}));
$('confirm-form').addEventListener('submit', (event) => { event.preventDefault(); submit('korrigiert'); });
$('confirm-form').addEventListener('input', () => { resetConflict(); coordinateMode(); });
$('confirm-form').addEventListener('change', () => { resetConflict(); coordinateMode(); });
$('confirm-target').addEventListener('click', () => submit('bestaetigt', true));
$('uncertain').addEventListener('click', () => submit('unbestimmt'));
$('not-placed').addEventListener('click', () => submit('nicht_platziert'));
$('confirm-empty').addEventListener('click', () => {
  if (state.phase !== 'BESTAETIGUNG' || state.step?.action !== 'remove') return;
  void action('confirm', { step_id: state.step.step_id, outcome: 'bestaetigt', field: null,
    darts_on_board: [...$('occupancy-options').querySelectorAll('input:checked')].map(input => Number(input.value)),
    position: { x_mm: null, y_mm: null, method: 'keine', uncertainty_mm: null },
    occlusion: $('occlusion').value, note: $('note').value });
});
$('accept-conflict').addEventListener('click', () => {
  if (!pendingConflict || pendingConflict.key !== currentKey() || state.phase !== 'BESTAETIGUNG') return resetConflict();
  void action('confirm', { ...pendingConflict.payload, accept_conflict: true });
});
$('cancel-conflict').addEventListener('click', () => { resetConflict(); $('field').focus(); });
$('manual').addEventListener('click', () => { if (state.phase !== 'BESTAETIGUNG') void action('manual_capture', {}); });
$('retake').addEventListener('click', () => { if (state.phase === 'BESTAETIGUNG') void action('retake', {}); });
$('skip-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const reason = $('skip-reason').value.trim();
  if (!reason) return message('Zum Überspringen einen Grund angeben.');
  if (state.phase !== 'BESTAETIGUNG') void action('skip_step', { reason });
});
$('accept-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const payload = acceptPayload({ reason: $('accept-reason').value, darts: $('accept-darts').value });
  if (payload.error) return message(payload.error);
  const named = payload.darts_on_board.length ? `Darts ${payload.darts_on_board.join(', ')}` : 'keine Darts';
  if (state.phase === 'BOARD_ABWEICHUNG' && window.confirm(`Aktuelles Bild als neue Referenz übernehmen? Es stecken ${named}. Das wird im Datensatz vermerkt.`)) void action('accept_reference', payload);
});
const lightbox = $('lightbox');
function closeLightbox() { lightbox.hidden = true; }
$('previews').addEventListener('click', (event) => {
  if (event.target.tagName !== 'IMG') return;
  lightbox.querySelector('img').src = event.target.src; lightbox.hidden = false;
});
lightbox.addEventListener('click', closeLightbox);
document.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeLightbox(); });
$('previews').addEventListener('error', (event) => {
  if (event.target.tagName === 'IMG') event.target.parentElement.querySelector('.preview-error').hidden = false;
}, true);
availability();
void poll();
