// PK-19a: Oberfläche des Bestätigungsmodus (Testmodus). Eigenständiges Modul: es liest die Spiel-ID aus der
// Adresse, beobachtet Änderungen der Spielanzeige und nutzt nur die zusätzliche Schnittstelle
// GET/POST /api/matches/<id>/confirmation. Das Spiel bleibt davon unberührt und läuft auch bei Fehlern weiter.
import {
  FURTHER, THROW_MODES, DART_MODELS, actionsFor, ambiguityTitle, answerBody, bouncerBody, createBackoff, createReadGate,
  createSync, dartTitle, docIsStale, metaBody,
  metaFields, reasonText, reportBody, summaryText, tipBody, tipFromPointer, tipStillValid, verdictBody, verdictLine,
  visibleRows,
} from "./confirmation.js";
import { syncSegments } from "./profiles_ui.js";

const $ = (id) => document.getElementById(id);
const REFRESH_DELAY_MS = 300;
const POLL_MS = 1000;
const TIMEOUT_MS = 8000;  // Schreibvorgänge
// Lesen ist billig: nach 3 s gilt eine Anfrage als gescheitert. Ab STALL_MS gilt sie als hängend; ein Ereignis aus dem
// Spielzustand löst sie dann ab, so dass die Anzeige höchstens etwa STALL_MS + REFRESH_DELAY_MS veraltet bleibt.
const READ_TIMEOUT_MS = 3000;
const STALL_MS = 1500;
const VERSION_HEADER = "X-LocalDarts-Confirmation-Version";


// `sync`: Abgleich mit dem Server (Invariante I-A, siehe createSync): Schreibgenerationen gegen Lese-Schreib-Rennen
// (Review 1, Befund 9) und ein geschuldetes Nachladen, das nie verworfen wird (Review 2, Befund 3).
// `version`: Dokumentversion des Servers zu `doc` (ändert sich mit jedem Event und jeder Angabe, Runde 4, Befund 3).
// `sticky`: der angezeigte Hinweis stammt aus einer Nutzerhandlung und bleibt bis zur nächsten stehen (Runde 4).
// `reads`/`read`: höchstens eine Leseanfrage (Version oder voller GET) je Tab gleichzeitig; nutzergetriebenes Nachladen
// löst eine laufende ab (`supersede`), ihre Antwort wird verworfen. `again`: ein Nachladen wurde abgewiesen, weil eine
// läuft, und folgt nach deren Ende oder nach ihrem Stillstand (`stallTimer`). `graced`: ein erster Timeout kostet noch
// keinen Backoff-Aufschlag. `backoff`: Wartezeit nach Lesefehlern, 1 s bis 10 s (Runde 5).
// `modeWish`: das vom Nutzer gesetzte Kästchen, solange seine Angabe unterwegs ist (kein optisches Zurückspringen).
const ui = { matchId: null, doc: null, version: null, tipFor: null, all: false, timer: null, checkTimer: null,
  sticky: false, sync: createSync(), reads: createReadGate(), backoff: createBackoff(), again: false,
  note: "", modeWish: null, read: null, stallTimer: null, graced: false };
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

// `opts.timeout`: Zeitgrenze; `opts.handle`: bekommt `abort()`, mit dem ein Aufrufer die Anfrage ablösen kann (die
// Antwort geht dann verloren: der Aufruf endet mit einem Fehler "superseded").
async function call(method, path, body, opts = {}) {
  const ctl = new AbortController();
  // Zeitüberschreitung und Ablösen gelten auch dann, wenn ein Fetch das Abbrechen nicht beachtet: Das Lesetor
  // (höchstens eine Leseanfrage je Tab) darf nie dauerhaft belegt bleiben.
  let stop;
  const stopped = new Promise((_, reject) => { stop = (why) => { ctl.abort(); reject(new Error(why)); }; });
  stopped.catch(() => {});  // ein Abbruch nach Abschluss bleibt ohne Folgen
  const timer = setTimeout(() => stop("timeout"), opts.timeout ?? TIMEOUT_MS);
  if (opts.handle) opts.handle.abort = () => stop("superseded");
  try {
    const init = { method, headers: { "X-LocalDarts": "1" }, signal: ctl.signal };
    if (body !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(body); }
    const work = (async () => {
      const r = await fetch(path, init);
      let data = null;
      try { data = await r.json(); } catch { data = null; }
      return { code: r.status, data, version: r.headers.get(VERSION_HEADER) };
    })();
    work.catch(() => {});  // ein nach Zeitüberschreitung oder Ablösen scheiternder Fetch bleibt ohne Folgen
    return await Promise.race([work, stopped]);
  } finally {
    clearTimeout(timer);
  }
}

// Hinweise einer Nutzerhandlung (`sticky`) bleiben stehen, bis der Nutzer erneut handelt; ein automatisches Nachladen
// löscht nur Lesefehler (Runde 4, NIEDRIG: vorher löschte jedes Nachladen „Angabe nicht gespeichert.“ sofort).
function message(text, sticky = true) {
  const node = $("confirm-msg");
  ui.sticky = !!text && sticky;
  node.hidden = !text;
  node.textContent = text || "";
}

/* Laden */

// `urgent`: nutzergetriebenes Nachladen (eigener Schreibvorgang, Ablehnung, Aufklappen): löst eine laufende Leseanfrage
// ab und übernimmt das Tor sofort. Sonst wartet es auf deren Ende, bei Stillstand (ab STALL_MS) löst es sie ebenfalls ab.
async function refresh(note = "", urgent = false) {
  const id = currentMatch();
  if (!id || $("game").hidden) return;
  if (id !== ui.matchId) {
    ui.matchId = id; ui.doc = null; ui.version = null; ui.tipFor = null; ui.all = false; message("");
  }
  if (ui.read) {
    if (!urgent && !stalled()) {  // eine Leseanfrage läuft: danach nachladen, nie parallel
      ui.again = true;
      if (note) ui.note = note;
      armStall();
      return;
    }
    supersede();
  }
  clearTimeout(ui.timer);
  ui.timer = null;
  note = note || ui.note;
  ui.note = "";
  const mine = startRead();
  const ticket = ui.sync.ticket();
  try {
    const r = await call("GET", url(id), undefined, { timeout: READ_TIMEOUT_MS, handle: mine });
    if (ui.read !== mine) return;  // abgelöst: die Antwort gilt nicht mehr, das ablösende Nachladen übernimmt
    if (id !== currentMatch()) { ui.again = true; return; }  // Spielwechsel unterwegs: das neue Spiel laden
    if (!ui.sync.accept(ticket)) { ui.again = true; return; }  // ein Schreibvorgang war schneller: Antwort veraltet
    if (r.code === 200 && r.data?.match_id === id) {
      readOk();
      ui.doc = r.data;
      ui.version = r.version;
      if (note) message(note); else if (!ui.sticky) message("");
    } else {
      ui.sync.failed();
      if (r.code !== 404) {
        readFailed();
        // Vorübergehend belegte Server-Leseplätze: Backoff wie bei Lesefehlern, ohne irreführende Fehlermeldung.
        if (r.code !== 503 || r.data?.status !== "busy") message("Bestätigungsdaten nicht lesbar.", false);
      }
    }
  } catch (error) {
    if (ui.read !== mine) return;
    ui.sync.failed();
    readFailed(error);
    message("Keine Verbindung für die Bestätigung.", false);
  } finally {
    readEnded(mine);
  }
  render();
}

// Leseanfragen: genau eine je Tab (`ui.read`); `startRead` belegt das Tor, `readEnded` gibt es frei und holt ein
// währenddessen abgewiesenes Nachladen nach, `supersede` löst die laufende Anfrage ab (ihr Ende ist dann folgenlos).
function startRead() {
  const mine = { since: Date.now(), abort: null };
  ui.read = mine;
  ui.reads.begin();
  return mine;
}

function readEnded(mine) {
  if (ui.read !== mine) return;  // abgelöst: das Tor gehört schon der nächsten Anfrage
  ui.read = null;
  ui.reads.end();
  clearTimeout(ui.stallTimer);
  ui.stallTimer = null;
  if (ui.again) { ui.again = false; scheduleRefresh(); }
}

function supersede() {
  const old = ui.read;
  ui.read = null;
  ui.reads.end();
  clearTimeout(ui.stallTimer);
  ui.stallTimer = null;
  ui.again = false;  // das ablösende Nachladen erledigt, was abgewiesen worden war
  old?.abort?.();
}

const stalled = () => !!ui.read && Date.now() - ui.read.since >= STALL_MS;

// Ein abgewiesenes Nachladen wartet höchstens bis die laufende Anfrage STALL_MS alt ist, dann löst es sie ab.
function armStall() {
  if (ui.stallTimer !== null || !ui.read) return;
  ui.stallTimer = setTimeout(() => {
    ui.stallTimer = null;
    if (ui.again && stalled()) refresh("", false);
  }, Math.max(0, STALL_MS - (Date.now() - ui.read.since)) + 20);
}

// Lesefehler: Backoff; der erste Timeout in Folge kostet noch keinen Aufschlag (das folgende Nachladen startet sofort).
function readFailed(error) {
  if (error?.message === "timeout" && !ui.graced) { ui.graced = true; return; }
  ui.backoff.failure();
}

function readOk() {
  ui.backoff.success();
  ui.graced = false;
}

// Billige Prüfung, ob sich das Dokument auf dem Server geändert hat (Version aus Events und Angaben). Deckt alles ab,
// was das Dokument ändert, auch ohne Revisionssprung des Spiels (Runde 4, Befund 3): weitere Sperrmeldung bei schon
// unbekanntem Board, Angaben anderer Geräte, Aufnahme-Verknüpfungen.
async function check(fromGame = false) {
  const id = currentMatch();
  if (!id || id !== ui.matchId || $("game").hidden) return;
  if (busy()) { ui.sync.changed(); return; }  // während des Schreibens: Nachladen danach (geschuldet)
  if (ui.read) {  // eine Leseanfrage läuft: keine zweite, auch nicht neben einer hängenden
    if (fromGame) { ui.again = true; armStall(); }  // Ereignis aus dem Spielzustand: spätestens bei Stillstand nachladen
    return;
  }
  const mine = startRead();
  try {
    const r = await call("GET", `${url(id)}/version`, undefined, { timeout: READ_TIMEOUT_MS, handle: mine });
    if (ui.read !== mine) return;
    if (r.code === 200) {
      readOk();
      if (id === ui.matchId && r.data?.version !== ui.version) scheduleRefresh();
    } else if (r.code !== 404) readFailed();
  } catch (error) {
    if (ui.read === mine) readFailed(error);  // kein Netz: der nächste Takt prüft erneut
  } finally { readEnded(mine); }
}

function scheduleCheck() {
  if (ui.checkTimer !== null) return;  // gedrosselt wie scheduleRefresh
  // Ein neues Spielereignis wartet nie auf den Lesebackoff; der gilt ausschließlich für den periodischen Takt.
  ui.checkTimer = setTimeout(() => { ui.checkTimer = null; check(true); }, REFRESH_DELAY_MS);
}

// Jede beobachtete Änderung führt zu einem Nachladen: sofort geplant oder, während eines Schreibvorgangs, geschuldet
// und nach dessen Ende ausgeführt. Kein Modusfilter: ein anderes Gerät kann den Testmodus eingeschaltet haben.
// Gedrosselt statt entprellt: ein laufender Zeitgeber wird nicht verschoben, damit Dauerereignisse nichts aushungern.
function scheduleRefresh() {
  if (!ui.sync.changed()) return;
  if (ui.timer !== null) return;
  ui.timer = setTimeout(() => { ui.timer = null; refresh(); }, REFRESH_DELAY_MS);
}

// Spielbildschirm hat neu gerendert: nachladen, wenn das Dokument älter ist als der angezeigte Spielstand, sonst die
// Dokumentversion prüfen (jedes Neuzeichnen kann eine Änderung ohne Revisionssprung bedeuten).
function gameChanged() {
  const id = currentMatch();
  if (!id) return;
  if (id !== ui.matchId) { refresh(); return; }  // erstes Rendern oder Spielwechsel: sofort laden
  if (busy() || ui.sync.owed || docIsStale(ui.doc, id, observedRevision())) scheduleRefresh();
  else scheduleCheck();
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
  let forceReload = false;
  try {
    const r = await call("POST", url(id), body);
    if (r.code === 200 && !r.data?.confirmation && ["ACCEPTED", "DUPLICATE"].includes(r.data?.status)) {
      ok = true;  // gespeichert, die Ableitung des Dokuments scheiterte auf dem Server: Anzeige wird nachgeladen
      forceReload = true;
      text = "Gespeichert, die Anzeige wird nachgeladen.";
    } else if (r.code === 200 && r.data?.confirmation?.match_id === id) {
      ok = true;
      text = r.data.export_saved === false && r.data.export_status === undefined
        ? "Gespeichert, die Exportdatei konnte aber nicht geschrieben werden." : "";
      if (id === ui.matchId) { ui.doc = r.data.confirmation; ui.version = r.version; }  // nie ein fremdes Spiel
    } else {
      text = reasonText(r.data?.reason ?? r.data?.detail);
    }
  } catch {
    text = "Keine Verbindung. Angabe nicht gespeichert.";
  }
  // Ende des Schreibvorgangs: Ablehnung oder unbekanntes Ergebnis (der Server kann trotzdem gespeichert haben) und
  // jede währenddessen beobachtete Spieländerung führen zum Nachladen; der Hinweis bleibt dabei stehen.
  const owed = ui.sync.writeEnd(ok);
  const reload = owed || forceReload || (ok && !busy() && docIsStale(ui.doc, ui.matchId, observedRevision()));
  if (id === ui.matchId) message(text);
  render();
  if (reload) refresh(id === ui.matchId ? text : "", true);  // nutzergetrieben: löst eine hängende Leseanfrage ab
  return ok;
}

/* Anzeige */

// Invariante I-A, Runde 4 (Befund 1): Neuzeichnen ersetzt nie Knoten, auf denen gerade gezeigt, getippt oder
// fokussiert wird. Schaltflächen werden während eines Schreibvorgangs nicht gesperrt (Angaben laufen ohnehin
// nacheinander, siehe post); Listen werden abgeglichen statt ersetzt; Eingabefelder behalten während eines
// Schreibvorgangs den Wert des Nutzers. Vorher ersetzte das `change` beim Verlassen des Modellfelds die Schaltfläche
// zwischen Drücken und Loslassen, der Klick ging lautlos verloren.
function button(text, onClick) {
  const b = el("button", "", text);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

const setText = (node, text) => { if (node.textContent !== text) node.textContent = text; };
const setClass = (node, cls) => { if (node.className !== cls) node.className = cls; };
const setFlag = (node, name, on) => { if (node[name] !== on) node[name] = on; };
const setPressed = (node, on) => { if (node.getAttribute("aria-pressed") !== String(on)) node.setAttribute("aria-pressed", String(on)); };

// Abgleich einer Liste: vorhandene Knoten (Schlüssel `data-key`) bleiben erhalten und werden nur aktualisiert; neue
// entstehen, überzählige verschwinden, die Reihenfolge wird mit möglichst wenigen Verschiebungen hergestellt.
function reconcile(list, items, keyOf, create, update) {
  const wanted = new Set(items.map(keyOf));
  // Überzählige Knoten zuerst entfernen: so verschiebt das Einfügen keine Knoten mit Fokus (Review 4, NIEDRIG 4).
  // Hat der entfernte Knoten selbst den Fokus, geht er auf die gleiche Schaltfläche des Nachbarn.
  for (const node of [...list.children]) {
    if (wanted.has(node.dataset.key)) continue;
    if (node.contains(document.activeElement)) moveFocusToNeighbour(node, wanted);
    node.remove();
  }
  const existing = new Map([...list.children].map((node) => [node.dataset.key, node]));
  let cursor = list.firstElementChild;
  for (const item of items) {
    const key = keyOf(item);
    let node = existing.get(key);
    if (!node) { node = create(item); node.dataset.key = key; }
    update(node, item);
    if (node === cursor) cursor = cursor.nextElementSibling;
    else list.insertBefore(node, cursor);
  }
}

function moveFocusToNeighbour(node, wanted) {
  const kept = (n) => n && wanted.has(n.dataset.key);
  let target = node.nextElementSibling;
  while (target && !kept(target)) target = target.nextElementSibling;
  if (!target) { target = node.previousElementSibling; while (target && !kept(target)) target = target.previousElementSibling; }
  if (!target) return;
  const active = document.activeElement;
  const selector = active.dataset?.action ? `[data-action="${active.dataset.action}"]`
    : active.dataset?.answer ? `[data-answer="${active.dataset.answer}"]` : "button";
  const button = target.querySelector(`${selector}:not(:disabled)`) ?? target.querySelector("button:not(:disabled)");
  if (button) button.focus();
}

function renderMeta(meta) {
  // Während eines Schreibvorgangs zeigt das Kästchen bzw. Feld den Wert des Nutzers (seine Angabe ist unterwegs);
  // danach wieder den Serverstand.
  setFlag($("confirm-mode"), "checked", ui.modeWish ?? meta.mode);  // eigene Angabe unterwegs: kein Zurückspringen
  const service = $("game-details");
  if (meta.mode && service.dataset.testMode !== "true") {
    service.hidden = false;
    $("confirm-panel").open = true;
    $("service-open").setAttribute("aria-expanded", "true");
  }
  service.dataset.testMode = String(meta.mode);
  setFlag($("service-close"), "hidden", meta.mode);
  if (!busy()) {
    const throwChoice = $("confirm-throw");
    if (throwChoice.value !== meta.throwMode) {
      throwChoice.value = meta.throwMode;
      syncSegments(throwChoice);
    }
    if (document.activeElement !== $("confirm-model") && $("confirm-model").value !== meta.dartModel) {
      $("confirm-model").value = meta.dartModel;
    }
  }
  setFlag($("confirm-fields"), "hidden", !meta.mode);
}

function createDart() {
  const li = el("li");
  const text = el("div", "confirm-dart-text");
  li.title_ = el("strong");
  li.state_ = el("span", "confirm-state");
  text.append(li.title_, li.state_);
  // Die Angabe nimmt die Zeile, die beim Klick angezeigt war (li.row_), nie eine später geladene.
  li.right_ = button("Richtig", () => post(verdictBody(li.row_, "richtig", uuid)));
  li.right_.dataset.action = "richtig";
  li.unclear_ = button("Unklar", () => post(verdictBody(li.row_, "unklar", uuid)));
  li.unclear_.dataset.action = "unklar";
  li.bouncer_ = button("Bouncer", () => post(bouncerBody(li.row_, uuid)));
  li.bouncer_.dataset.action = "bouncer";
  li.tip_ = button("Spitze setzen", () => {
    ui.tipFor = ui.tipFor === li.row_.dart_id ? null : li.row_.dart_id;
    render();
  });
  li.tip_.dataset.action = "tip";
  li.clear_ = button("Spitze löschen", () => post(tipBody(li.row_.dart_id, null, uuid)));
  li.clear_.dataset.action = "clear-tip";
  const tools = el("div", "confirm-tools");
  tools.append(li.right_, li.unclear_, li.bouncer_, li.tip_, li.clear_);
  li.append(text, tools);
  return li;
}

function updateDart(li, row, meta) {
  li.row_ = row;
  const act = actionsFor(row, meta.mode);
  const tipActive = ui.tipFor === row.dart_id;
  setClass(li, `confirm-dart verdict-${row.verdict}`);
  li.dataset.dartId = row.dart_id;
  setText(li.title_, dartTitle(row));
  setText(li.state_, verdictLine(row));
  setFlag(li.right_, "disabled", !act.richtig);
  setFlag(li.unclear_, "disabled", !act.unklar);
  setFlag(li.bouncer_, "hidden", !meta.mode || row.final_field !== "MISS");
  setPressed(li.bouncer_, row.bouncer === true);
  setText(li.tip_, tipActive ? "Spitze: aufs Board klicken" : "Spitze setzen");
  setFlag(li.tip_, "disabled", !act.tip);
  setPressed(li.tip_, tipActive);
  setFlag(li.clear_, "hidden", !act.clearTip);
}

function renderDarts(doc, meta) {
  reconcile($("confirm-darts"), visibleRows(doc, ui.all), (row) => `d:${row.dart_id}`, createDart,
    (li, row) => updateDart(li, row, meta));
  const total = (doc.darts ?? []).filter((r) => r.verdict !== "entfernt").length;
  const more = $("confirm-more");
  setFlag(more, "hidden", total <= visibleRows(doc, false).length);
  setText(more, ui.all ? "Nur die letzten Darts zeigen" : `Alle ${total} Darts zeigen`);
}

function createAmbiguity() {
  const li = el("li", "confirm-ambiguity");
  li.title_ = el("strong");
  li.note_ = el("span", "confirm-state");
  const tools = el("div", "confirm-tools");
  tools.append(el("span", "confirm-question", "Steckte ein weiterer Dart?"));
  li.answers_ = {};
  for (const [value, label] of Object.entries(FURTHER)) {
    const b = button(label, () => post(answerBody(li.item_.key, value, null, uuid)));
    b.dataset.answer = value;
    li.answers_[value] = b;
    tools.append(b);
  }
  li.append(li.title_, li.note_, tools);
  return li;
}

function updateAmbiguity(li, item, meta) {
  li.item_ = item;
  setText(li.title_, ambiguityTitle(item));
  setText(li.note_, item.note ? `Notiz: ${item.note}` : "");
  setFlag(li.note_, "hidden", !item.note);
  for (const [value, b] of Object.entries(li.answers_)) {
    setPressed(b, item.further_dart === value);
    setFlag(b, "disabled", !meta.mode);
  }
}

function renderAmbiguities(doc, meta) {
  reconcile($("confirm-ambiguities"), doc.ambiguities ?? [], (item) => item.key, createAmbiguity,
    (li, item) => updateAmbiguity(li, item, meta));
  setFlag($("confirm-ambiguity-empty"), "hidden", (doc.ambiguities ?? []).length > 0);
}

function renderTips() {
  const svg = $("board-host").querySelector("svg");
  if (!svg) return;
  const art = svg.querySelector("g[id$='-art']") ?? svg;
  let layer = art.querySelector('[data-layer="tips"]');
  if (!layer) {
    layer = document.createElementNS(svg.namespaceURI, "g");
    layer.setAttribute("data-layer", "tips");
    layer.setAttribute("pointer-events", "none");  // Markierungen fangen nie einen Klick ab (sie werden neu gezeichnet)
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
  syncSegments($("confirm-throw"));
  for (const name of DART_MODELS) $("confirm-model-list").append(Object.assign(el("option"), { value: name }));
  $("confirm-mode").addEventListener("change", (ev) => {
    const wanted = ev.target.checked;
    ui.modeWish = wanted;  // bleibt bis zum Ende des Schreibvorgangs sichtbar, auch bei dazwischen liegendem Rendern
    if (!wanted) { ui.tipFor = null; render(); }  // Ausschalten beendet den Spitzenmodus sofort
    post(metaBody({ confirmation_mode: wanted }, uuid)).finally(() => {
      if (ui.modeWish === wanted) ui.modeWish = null;  // danach gilt wieder der Serverstand (auch nach Ablehnung)
      renderMeta(metaFields(ui.doc));
    });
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
    else if (ui.sync.changed()) refresh("", true);
  });
  // Spieländerungen: Revision des Spielbildschirms; zusätzlich die bisherigen Anzeigebereiche als Rückfallebene.
  new MutationObserver(gameChanged).observe($("game"), { attributes: true, attributeFilter: ["data-revision"] });
  const watch = new MutationObserver(gameChanged);
  for (const id of ["players", "slots", "removed-darts"]) watch.observe($(id), { childList: true, subtree: true });

  refresh();
  // Takt: Spielwechsel laden; sonst die Dokumentversion prüfen, solange der Bereich offen oder der Testmodus an ist
  // (Angaben anderer Geräte und Sperrmeldungen ohne Spieländerung). Ohne Testmodus und zugeklappt: keine Abfrage, auch
  // nicht bei Spieländerungen (gameChanged merkt nur vor; Aufklappen lädt nach).
  // Takt je Sekunde; nach Lesefehlern wird nur jeder n-te Takt genutzt (Backoff bis 10 s). Nach einem Erfolg gilt schon
  // der nächste Sekundentakt wieder.
  let lastPoll = 0;
  setInterval(() => {
    const now = Date.now();
    if (now - lastPoll + 100 < ui.backoff.delay) return;
    lastPoll = now;
    if (currentMatch() !== ui.matchId) refresh();
    else if ($("confirm-panel").open || metaFields(ui.doc).mode) check();
  }, POLL_MS);
}

init();
