// PK-19a: Oberfläche des Bestätigungsmodus (Testmodus). Eigenständiges Modul: es liest die Spiel-ID aus der
// Adresse, beobachtet Änderungen der Spielanzeige und nutzt nur die zusätzliche Schnittstelle
// GET/POST /api/matches/<id>/confirmation. Das Spiel bleibt davon unberührt und läuft auch bei Fehlern weiter.
import {
  FURTHER, THROW_MODES, DART_MODELS, actionsFor, ambiguityTitle, answerBody, createSync, dartTitle, docIsStale, metaBody,
  metaFields, reasonText, reportBody, summaryText, tipBody, tipFromPointer, tipStillValid, verdictBody, verdictLine,
  visibleRows,
} from "./confirmation.js";

const $ = (id) => document.getElementById(id);
const REFRESH_DELAY_MS = 300;
const TIMEOUT_MS = 8000;


// `sync`: Abgleich mit dem Server (Invariante I-A, siehe createSync): Schreibgenerationen gegen Lese-Schreib-Rennen
// (Review 1, Befund 9) und ein geschuldetes Nachladen, das nie verworfen wird (Review 2, Befund 3).
const ui = { matchId: null, doc: null, tipFor: null, all: false, timer: null, token: 0, sync: createSync() };
const busy = () => ui.sync.busy;
// Spielstand-Revision, die der Spielbildschirm anzeigt (app.js setzt sie bei jedem Rendern).
const observedRevision = () => Number($("game")?.dataset.revision);

const uuid = () => (globalThis.crypto?.randomUUID ? crypto.randomUUID()
  : Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) => x.toString(16).padStart(2, "0")).join(""));

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

const currentMatch = () => new URLSearchParams(location.search).get("match");
const url = (id) => `/api/matches/${encodeURIComponent(id)}/confirmation`;

async function call(method, path, body) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const init = { method, headers: { "X-LocalDarts": "1" }, signal: ctl.signal };
    if (body !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(body); }
    const r = await fetch(path, init);
    let data = null;
    try { data = await r.json(); } catch { data = null; }
    return { code: r.status, data };
  } finally {
    clearTimeout(timer);
  }
}

function message(text) {
  const node = $("confirm-msg");
  node.hidden = !text;
  node.textContent = text || "";
}

/* Laden */

async function refresh(note = "") {
  const id = currentMatch();
  if (!id || $("game").hidden) return;
  if (id !== ui.matchId) { ui.matchId = id; ui.doc = null; ui.tipFor = null; ui.all = false; message(""); }
  clearTimeout(ui.timer);
  ui.timer = null;
  const token = ++ui.token;
  const ticket = ui.sync.ticket();
  try {
    const r = await call("GET", url(id));
    if (token !== ui.token || id !== currentMatch()) return;  // ein jüngeres Nachladen übernimmt
    if (!ui.sync.accept(ticket)) { scheduleRefresh(); return; }  // ein Schreibvorgang war schneller: Antwort veraltet
    if (r.code === 200 && r.data?.match_id === id) { ui.doc = r.data; message(note); }
    else { ui.sync.failed(); if (r.code !== 404) message("Bestätigungsdaten nicht lesbar."); }
  } catch { if (token === ui.token) { ui.sync.failed(); message("Keine Verbindung für die Bestätigung."); } }
  render();
}

// Jede beobachtete Änderung führt zu einem Nachladen: sofort geplant oder, während eines Schreibvorgangs, geschuldet
// und nach dessen Ende ausgeführt. Kein Modusfilter: ein anderes Gerät kann den Testmodus eingeschaltet haben.
// Gedrosselt statt entprellt: ein laufender Zeitgeber wird nicht verschoben, damit Dauerereignisse nichts aushungern.
function scheduleRefresh() {
  if (!ui.sync.changed()) return;
  if (ui.timer !== null) return;
  ui.timer = setTimeout(() => { ui.timer = null; refresh(); }, REFRESH_DELAY_MS);
}

// Spielbildschirm hat neu gerendert: nachladen, wenn das Dokument älter ist als der angezeigte Spielstand.
function gameChanged() {
  const id = currentMatch();
  if (!id) return;
  if (id !== ui.matchId) { refresh(); return; }  // erstes Rendern oder Spielwechsel: sofort laden
  if (!busy() && !ui.sync.owed && !docIsStale(ui.doc, id, observedRevision())) return;
  scheduleRefresh();
}

/* Schreiben */

// Angaben laufen nacheinander; eine zweite Eingabe während der ersten geht nicht verloren. Das Spiel wird beim Klick
// festgehalten: Wechselt die Adresse inzwischen auf ein anderes Spiel, geht die Angabe trotzdem an das gemeinte.
let chain = Promise.resolve();
function post(body) {
  const id = ui.matchId || currentMatch();  // vor dem ersten Laden gilt die Adresse
  const run = chain.then(() => send(id, body));
  chain = run.catch(() => {});
  return run;
}

async function send(id, body) {
  if (!id) return false;
  ui.sync.writeStart();  // laufende Leseanfragen sind damit überholt
  render();
  let ok = false;
  let text = "";
  try {
    const r = await call("POST", url(id), body);
    if (r.code === 200 && r.data?.confirmation?.match_id === id) {
      ok = true;
      text = r.data.export_saved === false ? "Gespeichert, die Exportdatei konnte aber nicht geschrieben werden." : "";
      if (id === ui.matchId) ui.doc = r.data.confirmation;  // nie das Dokument eines anderen Spiels übernehmen
    } else {
      text = r.code === 409 || r.code === 404 ? reasonText(r.data?.reason ?? r.data?.detail) : "Angabe nicht gespeichert.";
    }
  } catch {
    text = "Keine Verbindung. Angabe nicht gespeichert.";
  }
  // Ende des Schreibvorgangs: Ablehnung oder unbekanntes Ergebnis (der Server kann trotzdem gespeichert haben) und
  // jede währenddessen beobachtete Spieländerung führen zum Nachladen; der Hinweis bleibt dabei stehen.
  const owed = ui.sync.writeEnd(ok);
  const reload = owed || (ok && !busy() && docIsStale(ui.doc, ui.matchId, observedRevision()));
  if (id === ui.matchId) message(text);
  render();
  if (reload) refresh(id === ui.matchId ? text : "");  // lädt immer das jetzt angezeigte Spiel
  return ok;
}

/* Anzeige */

function button(text, onClick, { pressed = null, disabled = false } = {}) {
  const b = el("button", "", text);
  b.type = "button";
  b.disabled = disabled || busy();
  if (pressed !== null) b.setAttribute("aria-pressed", String(pressed));
  b.addEventListener("click", onClick);
  return b;
}

function renderMeta(meta) {
  $("confirm-mode").checked = meta.mode;
  $("confirm-mode").disabled = busy();
  $("confirm-fields").hidden = !meta.mode;
  $("confirm-throw").value = meta.throwMode;
  if (document.activeElement !== $("confirm-model")) $("confirm-model").value = meta.dartModel;
}

function renderDarts(doc, meta) {
  const list = $("confirm-darts");
  list.replaceChildren();
  for (const row of visibleRows(doc, ui.all)) {
    const act = actionsFor(row, meta.mode);
    const li = el("li", `confirm-dart verdict-${row.verdict}`);
    li.dataset.dartId = row.dart_id;
    const text = el("div", "confirm-dart-text");
    text.append(el("strong", "", dartTitle(row)), el("span", "confirm-state", verdictLine(row)));
    const tools = el("div", "confirm-tools");
    const tipActive = ui.tipFor === row.dart_id;
    const tip = button(tipActive ? "Spitze: aufs Board klicken" : "Spitze setzen",
      () => { ui.tipFor = tipActive ? null : row.dart_id; render(); }, { disabled: !act.tip, pressed: tipActive });
    tip.dataset.action = "tip";
    const right = button("Richtig", () => post(verdictBody(row, "richtig", uuid)), { disabled: !act.richtig });
    right.dataset.action = "richtig";
    const unclear = button("Unklar", () => post(verdictBody(row, "unklar", uuid)), { disabled: !act.unklar });
    unclear.dataset.action = "unklar";
    tools.append(right, unclear, tip);
    if (act.clearTip) tools.append(button("Spitze löschen", () => post(tipBody(row.dart_id, null, uuid))));
    li.append(text, tools);
    list.append(li);
  }
  const total = (doc.darts ?? []).filter((r) => r.verdict !== "entfernt").length;
  const more = $("confirm-more");
  more.hidden = total <= visibleRows(doc, false).length;
  more.textContent = ui.all ? "Nur die letzten Darts zeigen" : `Alle ${total} Darts zeigen`;
}

function renderAmbiguities(doc, meta) {
  const list = $("confirm-ambiguities");
  list.replaceChildren();
  for (const item of doc.ambiguities ?? []) {
    const li = el("li", "confirm-ambiguity");
    li.dataset.key = item.key;
    li.append(el("strong", "", ambiguityTitle(item)));
    if (item.note) li.append(el("span", "confirm-state", `Notiz: ${item.note}`));
    const tools = el("div", "confirm-tools");
    tools.append(el("span", "confirm-question", "Steckte ein weiterer Dart?"));
    for (const [value, label] of Object.entries(FURTHER)) {
      const b = button(label, () => post(answerBody(item.key, value, null, uuid)),
        { pressed: item.further_dart === value, disabled: !meta.mode });
      b.dataset.answer = value;
      tools.append(b);
    }
    li.append(tools);
    list.append(li);
  }
  $("confirm-ambiguity-empty").hidden = (doc.ambiguities ?? []).length > 0;
}

function renderTips() {
  const svg = $("board-host").querySelector("svg");
  if (!svg) return;
  const art = svg.querySelector("g[id$='-art']") ?? svg;
  let layer = art.querySelector('[data-layer="tips"]');
  if (!layer) {
    layer = document.createElementNS(svg.namespaceURI, "g");
    layer.setAttribute("data-layer", "tips");
    art.append(layer);
  }
  layer.replaceChildren();
  const marked = metaFields(ui.doc).mode ? visibleRows(ui.doc, false).filter((r) => Array.isArray(r.tip_position_mm)) : [];
  for (const row of marked) {
    const [x, y] = row.tip_position_mm;
    const mark = document.createElementNS(svg.namespaceURI, "path");
    mark.setAttribute("class", "tip-mark");
    mark.setAttribute("d", `M ${x - 4} ${-y} L ${x + 4} ${-y} M ${x} ${-y - 4} L ${x} ${-y + 4}`);
    layer.append(mark);
  }
  svg.classList.toggle("tip-mode", !!ui.tipFor);
}

function render() {
  if (!ui.matchId) return;
  const doc = ui.doc;
  const meta = metaFields(doc);
  // Spitzenmodus nur bei eingeschaltetem Testmodus und vorhandenem Dart (Befund 10): sonst vollständig zurücksetzen.
  if (ui.tipFor && !tipStillValid(doc, ui.tipFor)) ui.tipFor = null;
  renderMeta(meta);
  $("confirm-body").hidden = !doc || !meta.mode;
  $("confirm-download").href = url(ui.matchId);
  $("confirm-download").hidden = !doc;
  $("confirm-summary").textContent = doc && meta.mode ? summaryText(doc) : "";
  if (doc && meta.mode) {
    renderDarts(doc, meta);
    renderAmbiguities(doc, meta);
  }
  $("confirm-tip-hint").hidden = !ui.tipFor;
  renderTips();
}

/* Spitzenposition: Klick aufs Board, getrennt von Feldbestätigung und Korrektur */

function tipEvent(ev) {
  if (!ui.tipFor) return;
  if (!tipStillValid(ui.doc, ui.tipFor)) { ui.tipFor = null; render(); return; }  // Modus aus: normale Korrektur bekommt die Eingabe
  ev.stopPropagation();  // Capture-Phase: die Korrekturgesten des Boards bekommen die Zeigerfolge nicht
  ev.preventDefault();
  if (ev.type !== "click") return;
  const svg = $("board-host").querySelector("svg");
  const position = svg && tipFromPointer(ev.clientX, ev.clientY, svg.getBoundingClientRect(), svg.getAttribute("viewBox"));
  if (!position) { message("Außerhalb des Boards. Bitte auf die Boardgrafik klicken."); return; }
  const dartId = ui.tipFor;
  ui.tipFor = null;
  post(tipBody(dartId, position, uuid));
}

function init() {
  if (!$("confirm-panel")) return;
  for (const type of ["pointerdown", "pointerup", "pointermove", "mousedown", "mouseup", "click"]) {
    $("board-host").addEventListener(type, tipEvent, true);
  }
  for (const [value, label] of [["", "nicht angegeben"], ...Object.entries(THROW_MODES)]) {
    const o = el("option", "", label);
    o.value = value;
    $("confirm-throw").append(o);
  }
  for (const name of DART_MODELS) $("confirm-model-list").append(Object.assign(el("option"), { value: name }));
  $("confirm-mode").addEventListener("change", (ev) => {
    const wanted = ev.target.checked;  // vor dem Rendern lesen: render() setzt das Kästchen auf den Serverstand zurück
    if (!wanted) { ui.tipFor = null; render(); }  // Ausschalten beendet den Spitzenmodus sofort
    post(metaBody({ confirmation_mode: wanted }, uuid)).then((ok) => { if (!ok) renderMeta(metaFields(ui.doc)); });
  });
  $("confirm-throw").addEventListener("change", (ev) => post(metaBody({ throw_mode: ev.target.value || null }, uuid)));
  $("confirm-model").addEventListener("change", (ev) => post(metaBody({ dart_model: ev.target.value.trim() }, uuid)));
  $("confirm-more").addEventListener("click", () => { ui.all = !ui.all; render(); });
  $("confirm-report").addEventListener("click", () => {
    const note = $("confirm-report-note").value.trim();
    post(reportBody(null, note, uuid)).then((ok) => { if (ok) $("confirm-report-note").value = ""; });
  });
  document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && ui.tipFor) { ui.tipFor = null; render(); } });
  // Zugeklappter Bereich: Der Spitzenmodus endet (sonst fängt er unsichtbar Boardklicks ab). Aufklappen lädt nach,
  // damit Angaben anderer Geräte sichtbar werden.
  $("confirm-panel").addEventListener("toggle", () => {
    if (!$("confirm-panel").open) { if (ui.tipFor) { ui.tipFor = null; render(); } }
    else if (ui.sync.changed()) refresh();
  });
  // Spieländerungen: Revision des Spielbildschirms; zusätzlich die bisherigen Anzeigebereiche als Rückfallebene.
  new MutationObserver(gameChanged).observe($("game"), { attributes: true, attributeFilter: ["data-revision"] });
  const watch = new MutationObserver(gameChanged);
  for (const id of ["players", "slots", "removed-darts"]) watch.observe($(id), { childList: true, subtree: true });

  refresh();
  setInterval(() => { if (currentMatch() !== ui.matchId) refresh(); }, 1000);
}

init();
