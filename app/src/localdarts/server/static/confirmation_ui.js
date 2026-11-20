// PK-19a: Oberfläche des Bestätigungsmodus (Testmodus). Eigenständiges Modul: es liest die Spiel-ID aus der
// Adresse, beobachtet Änderungen der Spielanzeige und nutzt nur die zusätzliche Schnittstelle
// GET/POST /api/matches/<id>/confirmation. Das Spiel bleibt davon unberührt und läuft auch bei Fehlern weiter.
import {
  FURTHER, THROW_MODES, DART_MODELS, actionsFor, ambiguityTitle, answerBody, createGate, dartTitle, metaBody,
  metaFields, reasonText, reportBody, summaryText, tipBody, tipFromPointer, tipStillValid, verdictBody, verdictLine,
  visibleRows,
} from "./confirmation.js";

const $ = (id) => document.getElementById(id);
const REFRESH_DELAY_MS = 300;
const TIMEOUT_MS = 8000;


// `gate`: Generation der Schreibvorgänge. Eine Leseantwort älterer Generation wird verworfen (Review 1, Befund 9).
const ui = { matchId: null, doc: null, tipFor: null, all: false, timer: null, busy: false, token: 0, gate: createGate() };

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
  const token = ++ui.token;
  const generation = ui.gate.ticket();
  try {
    const r = await call("GET", url(id));
    if (token !== ui.token || id !== currentMatch()) return;
    if (!ui.gate.isCurrent(generation)) { scheduleRefresh(); return; }  // ein Schreibvorgang war schneller: Antwort veraltet
    if (r.code === 200) { ui.doc = r.data; message(note); } else if (r.code !== 404) message("Bestätigungsdaten nicht lesbar.");
  } catch { if (token === ui.token) message("Keine Verbindung für die Bestätigung."); }
  render();
}

function scheduleRefresh() {
  if (ui.busy) return;
  const id = currentMatch();
  if (id && id === ui.matchId && ui.doc && !metaFields(ui.doc).mode) return;  // Modus aus: kein Nachladen bei jeder Änderung
  clearTimeout(ui.timer);
  ui.timer = setTimeout(refresh, REFRESH_DELAY_MS);
}

/* Schreiben */

// Angaben laufen nacheinander; eine zweite Eingabe während der ersten geht nicht verloren.
let chain = Promise.resolve();
function post(body) {
  const run = chain.then(() => send(body));
  chain = run.catch(() => {});
  return run;
}

async function send(body) {
  const id = currentMatch();
  if (!id) return false;
  ui.busy = true;
  ui.gate.bump();  // Beginn des Schreibvorgangs: laufende Leseanfragen sind damit überholt
  render();
  let reload = "";
  try {
    const r = await call("POST", url(id), body);
    if (r.code === 200 && r.data?.confirmation) {
      ui.doc = r.data.confirmation;
      message(r.data.export_saved === false ? "Gespeichert, die Exportdatei konnte aber nicht geschrieben werden." : "");
      return true;
    }
    message(r.code === 409 || r.code === 404 ? reasonText(r.data?.reason ?? r.data?.detail) : "Angabe nicht gespeichert.");
    if (r.code === 409 && r.data?.reason === "anzeige_veraltet") reload = reasonText("anzeige_veraltet");
  } catch {
    message("Keine Verbindung. Angabe nicht gespeichert.");
  } finally {
    ui.gate.bump();  // Ende des Schreibvorgangs
    ui.busy = false;
    render();
  }
  if (reload) refresh(reload);  // Anzeige war veraltet: neu laden und den Hinweis stehen lassen
  return false;
}

/* Anzeige */

function button(text, onClick, { pressed = null, disabled = false } = {}) {
  const b = el("button", "", text);
  b.type = "button";
  b.disabled = disabled || ui.busy;
  if (pressed !== null) b.setAttribute("aria-pressed", String(pressed));
  b.addEventListener("click", onClick);
  return b;
}

function renderMeta(meta) {
  $("confirm-mode").checked = meta.mode;
  $("confirm-mode").disabled = ui.busy;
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
  const watch = new MutationObserver(scheduleRefresh);
  for (const id of ["players", "slots", "removed-darts"]) watch.observe($(id), { childList: true, subtree: true });
  refresh();
  setInterval(() => { if (currentMatch() !== ui.matchId) refresh(); }, 1000);
}

init();
