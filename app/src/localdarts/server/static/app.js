import { viewModel, segmentFromInput, newCommand, nextPollDelay } from "./logic.js";
import { boardMarkup, segmentAt, clickToBoard, labelOffsets, escapeHTML } from "./board.js";

const $ = (id) => document.getElementById(id);
const BANNERS = {
  HISTORISCHER_KONFLIKT: "Historischer Konflikt: Korrektur widerspricht dem Spielverlauf",
  SIEGER: "Sieger",
  RECOVERY: "Wiederherstellung: Board prüfen, dann fortsetzen",
  PAUSE: "Pause: Automatik angehalten",
  BUST_VORLAEUFIG: "Überworfen (vorläufig)",
  CHECKOUT_VORLAEUFIG: "Checkout (vorläufig): noch kein Sieg",
};
const WARNINGS = {
  historischer_konflikt: "Historischer Konflikt",
  darts_entwertet: "Darts entwertet: Besuch prüfen",
};
const BOARD = {
  LEER_VERIFIZIERT: "Board leer",
  BELEGT_VERIFIZIERT: "Board belegt",
  TEILENTNAHME: "Darts werden gezogen",
  UNBEKANNT: "Board unbekannt",
};

const app = {
  matchId: new URLSearchParams(location.search).get("match"),
  state: null,
  previousState: null,
  vm: null,
  live: null,
  report: null,
  multiplier: 1,
  correcting: null,
  inputVisit: null,
  inputGen: 0,
  inflight: new Set(),
  cooldown: new Map(),
  socket: null,
  attempt: 0,
  timer: null,
  referenceContext: null,
  referenceNotice: null,
  referenceActive: null,
  referenceExpired: null,
  referenceAbandoned: new Set(),
};

function uuid() {
  if (globalThis.crypto && crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function show(node, text) {
  node.hidden = !text;
  node.textContent = text || "";
}

/* Netzwerk */

const REQUEST_TIMEOUT_MS = (() => {
  const v = Number(new URLSearchParams(location.search).get("request_timeout_ms"));
  return Number.isFinite(v) && v >= 100 && v <= 60000 ? v : 8000;
})();

const MAX_ATTEMPTS = 3;
const TOTAL_LIMIT_MS = 20000;
const REFERENCE_LIMIT_MS = 20000; // longer than the bridge's 15 s deadline
const REFERENCE_UNKNOWN = "Ergebnis unbekannt, bitte Board prüfen und bei Bedarf erneut aufnehmen";

function referenceTerminal(result) {
  return result?.state === "succeeded" || result?.state === "failed";
}

function clearReferenceTimer(request) {
  if (!request) return;
  clearTimeout(request.timer);
  request.timer = null;
}

function retainedReference(request) {
  return request && (request === app.referenceActive || request === app.referenceExpired);
}

function unknownReferenceResult(request) {
  if (!retainedReference(request) || referenceTerminal(request.result)) return;
  clearReferenceTimer(request);
  if (!request.requestId && request.httpPending && app.live?.reference_recapture?.state === "checking"
      && !app.referenceAbandoned.has(app.live.reference_recapture.request_id)) {
    request.requestId = app.live.reference_recapture.request_id;
  }
  if (request.requestId) app.referenceAbandoned.add(request.requestId);
  request.expired = true;
  request.syncPending = false;
  request.result = { state: "unknown", message: REFERENCE_UNKNOWN };
  app.referenceExpired = request;
  if (request === app.referenceActive) app.referenceNotice = null;
}

function receiveReferenceResult(request, result) {
  if (!retainedReference(request) || !result) return;
  // Expiry releases the lock, never the identity or a known terminal result.
  if (result.state === "checking" && (request.expired || referenceTerminal(request.result))) return;
  if (result.state !== "checking" && !referenceTerminal(result)) return;
  request.result = result;
  request.syncPending = false;
  if (referenceTerminal(result)) {
    clearReferenceTimer(request);
    if (request === app.referenceActive && app.referenceExpired !== request) app.referenceExpired = null;
  }
  if (request === app.referenceActive) app.referenceNotice = null;
}

function referenceMessage(live) {
  const active = app.referenceActive;
  let message = app.referenceNotice || active?.result?.message || live?.reference_recapture?.message || "";
  const previous = app.referenceExpired;
  if (previous && previous !== active && referenceTerminal(previous.result) && !referenceTerminal(active?.result)) {
    message += ` Vorherige Leerbildaufnahme: ${previous.result.message}`;
  }
  return message;
}

/* Zeitgrenze für den gesamten Request einschließlich Antwortkörper */
async function api(method, path, body, timeoutMs = REQUEST_TIMEOUT_MS) {
  const init = { method, headers: { "X-LocalDarts": "1" } };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const ctl = new AbortController();
  init.signal = ctl.signal;
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  const timeout = () => Object.assign(new Error("timeout"), { timeout: true });
  try {
    let r;
    try { r = await fetch(path, init); } catch (e) { throw ctl.signal.aborted ? timeout() : e; }
    let data = null;
    try { data = await r.json(); } catch { if (ctl.signal.aborted) throw timeout(); data = null; }
    return { code: r.status, data, report: r.headers?.get("X-LocalDarts-Report") };
  } finally {
    clearTimeout(timer);
  }
}

function setConn(ok, text) {
  const c = $("conn");
  c.textContent = text;
  c.classList.toggle("bad", !ok);
}

function applyState(state) {
  if (!state || state.match_id !== app.matchId) return;
  if (app.state && state.revision < app.state.revision) return;
  if (app.state && state.revision > app.state.revision) app.previousState = app.state;
  app.state = state;
  if (app.inputVisit && app.inputVisit !== state.current_visit_id) {
    app.correcting = null;
    app.multiplier = 1;
    app.inputVisit = null;
    show($("notice"), "Der Besuch hat gewechselt. Eingabe verworfen, bitte neu wählen.");
  }
  render();
}

async function loadState() {
  const r = await api("GET", `/api/matches/${encodeURIComponent(app.matchId)}`);
  if (r.code === 200) applyState(r.data);
  else if (r.code === 404) {
    $("game").hidden = false;
    $("start").hidden = true;
    show($("notice"), "Spiel nicht gefunden");
  }
  return r.code;
}

function invalidateLiveStatus() {
  // Configuration survives transport loss; readiness and notices need a fresh message.
  app.live = typeof app.live?.enabled === "boolean" ? { enabled: app.live.enabled } : null;
}

function connect() {
  clearTimeout(app.timer);
  const url = new URL(`/ws/matches/${encodeURIComponent(app.matchId)}`, location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(url);
  app.socket = ws;
  ws.onopen = () => {
    if (app.socket !== ws) return;
    app.attempt = 0;
    if (app.referenceActive) app.referenceActive.syncPending = app.referenceActive.result?.state === "checking";
    invalidateLiveStatus(); render(); setConn(true, "Verbunden");
  };
  ws.onmessage = (ev) => {
    if (app.socket !== ws) return;
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "state") { if (msg.report) app.report = msg.report; applyState(msg.state); }
      if (msg.type === "live") {
        app.live = msg.live;
        const update = msg.live?.reference_recapture;
        for (const request of new Set([app.referenceActive, app.referenceExpired])) {
          if (!request) continue;
          if (request.httpPending && update?.request_id) request.updates.set(update.request_id, update);
          if (update?.request_id && update.request_id === request.requestId) receiveReferenceResult(request, update);
        }
        const active = app.referenceActive;
        if (active?.result?.state === "checking" && update?.request_id !== active.requestId
            && (active.syncPending || msg.live?.reference_recapture === null)) {
          unknownReferenceResult(active);
        } else if (!active) {
          app.referenceNotice = null;
        }
        render();
      }
    } catch { /* ungültige Nachricht ignorieren */ }
  };
  ws.onclose = () => {
    if (app.socket !== ws) return;
    invalidateLiveStatus();
    render();
    setConn(false, "Getrennt, verbinde neu ...");
    const delay = nextPollDelay(app.attempt++);
    app.timer = setTimeout(async () => {
      try { await loadState(); } catch { /* weiter versuchen */ }
      connect();
    }, delay);
  };
  ws.onerror = () => ws.close();
}

/* Kommandos: jede bewusste Aktion bekommt eine neue command_id; nur die
   Transportwiederholung nach einem Netzfehler nutzt dieselbe ID.
   lockKey sperrt dieselbe Aktion, solange sie läuft; cooldownMs sperrt sie danach kurz. */

async function send(build, lockKey, cooldownMs = 0) {
  if (app.inflight.has(lockKey)) return;
  if (Date.now() < (app.cooldown.get(lockKey) || 0)) return;
  const command = build(uuid());
  const gen = app.inputGen;
  app.inflight.add(lockKey);
  render();
  show($("notice"), "");
  let res = null;
  try {
    /* Alle Transportfehler und Timeouts zählen: höchstens MAX_ATTEMPTS Versuche und
       TOTAL_LIMIT_MS Gesamtdauer; Nutzlast und command_id bleiben gleich. */
    const start = Date.now();
    for (let attempt = 0; res === null; attempt++) {
      const left = TOTAL_LIMIT_MS - (Date.now() - start);
      if (attempt >= MAX_ATTEMPTS || left <= 0) break;
      try {
        res = await api("POST", `/api/matches/${encodeURIComponent(app.matchId)}/commands`, command,
          Math.min(REQUEST_TIMEOUT_MS, left));
      } catch {
        if (attempt + 1 >= MAX_ATTEMPTS) break;
        setConn(false, "Keine Verbindung, sende erneut ...");
        await new Promise((ok) => setTimeout(ok, Math.min(nextPollDelay(attempt), Math.max(0, left))));
      }
    }
  } finally {
    app.inflight.delete(lockKey);
  }
  if (res === null) {
    setConn(false, "Keine Antwort vom Server");
    show($("notice"), "Keine Antwort vom Server. Bitte Stand prüfen und erneut versuchen.");
    loadState().catch(() => {});
    render();
    return;
  }
  const d = res.data || {};
  if (res.report) app.report = { saved: res.report === "saved" };
  if (d.state) applyState(d.state);
  if (res.code === 200) {
    setConn(true, "Verbunden");
    if (app.inputGen === gen) {  /* nur Eingabe zurücksetzen, die zu dieser Aktion gehört */
      app.correcting = null;
      app.multiplier = 1;
      app.inputVisit = null;
    }
    if (cooldownMs) app.cooldown.set(lockKey, Date.now() + cooldownMs);
  } else if (res.code === 503 || d.status === "NOT_SAVED") {
    show($("notice"), "Aktion nicht gespeichert. Bitte erneut versuchen.");
  } else if (d.status === "CONFLICT") {
    await loadState();
    show($("notice"), "Der Stand hat sich geändert. Bitte Eingabe prüfen und wiederholen.");
  } else if (res.code === 409 && d.reason === "resume_required") {
    show($("notice"), "Spiel muss zuerst fortgesetzt werden.");
  } else {
    show($("notice"), `Abgelehnt: ${d.reason || d.detail || res.code}`);
  }
  if (app.report && !app.report.saved) show($("notice"), "Spiel gespeichert, Zusatzbericht nicht gespeichert. JSON-Download erneut versuchen.");
  render();
  return res.code === 200;
}

/* Darstellung */

function renderLive() {
  renderDiagnostics();
  const live = app.live;
  const recapture = app.referenceActive?.result || live?.reference_recapture;
  const button = $("reference-recapture");
  button.hidden = !live?.enabled;
  button.disabled = !live?.ready || live.automation === "gestoppt" || !app.state
    || app.state.status !== "LAEUFT" || live.attached_match !== app.matchId
    || recapture?.state === "checking"
    || (live.reference_recapture?.state === "checking"
      && !app.referenceAbandoned.has(live.reference_recapture.request_id));
  show($("reference-status"), referenceMessage(live));
  if (!live || !live.enabled) { show($("live-status"), ""); return; }
  const active = live.ready && live.automation === "aktiv";
  const parts = [active ? "Live-Erkennung bereit" : "Live-Erkennung ausgefallen oder nicht bereit. Manuell weiterspielen."];
  if (live.reason) parts.push(live.reason);
  const notices = {
    dart_verworfen: "Dart verworfen. Bitte manuell nachtragen.",
    automatik_gestoppt: "Automatik gestoppt: Aktion nicht gespeichert.",
    kein_treffer: "Kein Treffer erkannt. Bitte Wurf prüfen.",
    protokollfehler: "Protokollfehler bei der Live-Erkennung.",
    abgelehnt: "Automatisches Kommando abgelehnt. Bitte Stand prüfen.",
  };
  if (notices[live.notice]) parts.push(notices[live.notice]);
  show($("live-status"), parts.join(" "));
}

function render() {
  if (!app.state) return;
  renderLive(); // Update control availability before computing the status instruction.
  const canRecaptureEmpty = [...document.querySelectorAll('[data-action="recapture-empty"]')]
    .some((node) => node.tagName.toLowerCase() === "button" && !node.hidden && !node.disabled);
  const vm = viewModel(app.state, app.previousState, app.live, { canRecaptureEmpty });
  app.vm = vm;
  $("start").hidden = true;
  $("game").hidden = false;
  // Avoid re-announcing unchanged instructions when a duplicate state arrives.
  if ($("turn-status").textContent !== vm.turnStatus) $("turn-status").textContent = vm.turnStatus;

  const banner = $("banner");
  const text = vm.banner === "SIEGER" ? `Sieger: ${vm.winner}` : BANNERS[vm.banner];
  show(banner, text);
  banner.dataset.kind = vm.banner || "";

  const box = $("players");
  box.replaceChildren();
  box.dataset.count = String(vm.players.length);
  for (const p of vm.players) {
    const card = el("article", p.active ? "card active" : "card");
    if (p.active) card.setAttribute("aria-current", "true");
    const head = el("div", "name", p.name);
    if (p.active) head.append(el("span", "turn", " am Wurf"));
    card.append(head, el("div", "rest", String(p.rest)));
    card.append(el("div", "legs", `Legs ${p.legs} · Sets ${p.sets}`));
    box.append(card);
  }

  const slots = $("slots");
  const focusedSlot = document.activeElement && document.activeElement.dataset
    ? document.activeElement.dataset.slot : undefined;
  slots.replaceChildren();
  vm.visit.slots.forEach((s, i) => {
    const li = el("li");
    const b = el("button", "slot");
    b.type = "button";
    b.dataset.slot = String(i);
    b.disabled = s.empty;
    b.append(el("span", "slot-n", `Dart ${i + 1}`));
    b.append(el("span", "slot-v", s.empty ? "-" : s.segment));
    const marks = [];
    if (!s.empty) marks.push(s.source === "MANUELL" ? "manuell ergänzt" :
      `${s.corrected ? "manuell bestätigt; Automatik: " : ""}${s.uncertain ? "UNSICHER" : "SICHER"}`);
    if (!s.empty) marks.push(`${s.voided ? 0 : s.points} Punkte`);
    if (s.voided) marks.push("nicht gewertet");
    if (s.corrected) marks.push("korrigiert");
    if (marks.length) b.append(el("span", "slot-m", marks.join(", ")));
    if (s.uncertain) b.classList.add("uncertain");
    if (s.corrected) b.classList.add("corrected");
    if (!s.empty && app.correcting === s.dartId) b.classList.add("selected");
    if (!s.empty) b.setAttribute("aria-label", `Dart ${i + 1} korrigieren, aktuell ${s.segment}`);
    b.addEventListener("click", () => {
      app.correcting = s.dartId;
      app.inputGen++;
      app.inputVisit = app.state.current_visit_id;
      render();
    });
    li.append(b);
    slots.append(li);
  });
  if (focusedSlot !== undefined) {
    const again = slots.querySelector(`[data-slot="${focusedSlot}"]`);
    if (again && !again.disabled) again.focus();
  }
  renderBoard();
  renderRemoved();
  $("sum").textContent = String(vm.visit.sum);

  const flags = $("flags");
  flags.replaceChildren();
  flags.append(el("span", "flag", BOARD[vm.board] || ""));
  flags.append(el("span", vm.armed ? "flag" : "flag bad", vm.armed ? "Automatik bereit" : "Automatik gesperrt"));
  if (app.report && !app.report.saved) flags.append(el("span", "flag bad", "Zusatzbericht NICHT gespeichert"));
  for (const w of vm.warnings) flags.append(el("span", "flag bad", WARNINGS[w] || w));

  const ended = vm.status === "BEENDET" || vm.status === "ABGEBROCHEN";
  const idx = app.correcting ? vm.visit.slots.findIndex((s) => s.dartId === app.correcting) : -1;
  if (app.correcting && idx < 0) app.correcting = null;
  $("pad-hint").textContent = idx >= 0 ? `Dart ${idx + 1} korrigieren: neues Feld wählen` : "Dart eingeben";
  $("cancel-correct").hidden = idx < 0;
  const lock = ended;
  for (const b of document.querySelectorAll("#mult button")) {
    b.setAttribute("aria-pressed", String(Number(b.dataset.m) === app.multiplier));
    b.disabled = lock;
  }
  for (const b of document.querySelectorAll("#numbers button, #miss")) b.disabled = lock;
  $("bull").disabled = lock || app.multiplier === 3;
  $("game").setAttribute("aria-busy", String(app.inflight.size > 0));
  $("next").disabled = lock || app.inflight.has("next");
  $("pause").disabled = lock || app.inflight.has("mode");
  $("pause").textContent = vm.mode === "PAUSE" ? "Fortsetzen" : "Pause";
  $("abort").disabled = lock;
  const selected = (app.state.darts || []).find((d) => d.dart_id === app.correcting);
  const editable = !ended && vm.mode !== "PAUSE" && selected && !selected.removed
    && selected.visit_id === app.state.current_visit_id && app.state.phase !== "FINAL";
  $("remove-dart").hidden = !editable;
  $("reset-correction").hidden = !editable || !selected.corrected;
  $("new-501").hidden = !ended;
  $("end-test").hidden = false;
  $("report-download").href = `/api/matches/${encodeURIComponent(app.matchId)}/report`;
  renderDiagnostics();
  if (ended && $("confirm").open) $("confirm").close();
}

function submitSegment(segment, position) {
  const st = app.state;
  if (!st) return;
  if (app.correcting) {
    const dart = (st.darts || []).find((x) => x.dart_id === app.correcting);
    if (!dart || dart.visit_id !== st.current_visit_id) return;
    const id = app.correcting;
    send((cid) => ({ type: "correct_dart", command_id: cid, dart_id: id, segment, base_revision: st.revision, ...(position ? { position } : {}) }),
      `correct:${id}`);
  } else {
    const visit = st.current_visit_id;
    send((cid) => newCommand("record_dart", { visit_id: visit, segment, source: "MANUELL" }, () => cid),
      "dart");
  }
}

function renderDiagnostics() {
  const node = $("diagnostic-json");
  if (node) node.textContent = JSON.stringify({ match: app.state, live: app.live, report: app.report }, null, 2);
}

function selectDart(id) {
  app.correcting = id;
  app.inputGen++;
  app.inputVisit = app.state.current_visit_id;
  render();
}

function editDart(type, id) {
  const st = app.state;
  if (!st) return;
  send((cid) => ({ type, command_id: cid, dart_id: id, base_revision: st.revision }), `${type}:${id}`);
}

function renderRemoved() {
  const box = $("removed-darts");
  box.replaceChildren();
  const ended = ["BEENDET", "ABGEBROCHEN"].includes(app.state.status);
  for (const dart of app.vm.visit.removed) {
    const row = el("div", "removed-row");
    row.append(el("span", "", `Entfernt: ${dart.dart_id} · ${dart.segment} ? Rohfeld ${dart.raw_segment} · ${dart.uncertain ? "UNSICHER" : "SICHER"}`));
    const restore = el("button", "", "Wiederherstellen");
    restore.type = "button";
    restore.dataset.dartId = dart.dart_id;
    restore.disabled = ended || app.state.mode === "PAUSE" || app.vm.visit.slots.every((s) => !s.empty);
    restore.addEventListener("click", () => editDart("restore_dart", dart.dart_id));
    row.append(restore);
    box.append(row);
  }
}

function renderBoard() {
  const svg = $("board-host").querySelector("svg");
  if (!svg) return;
  const layer = svg.querySelector('[data-layer="markers"]');
  const darts = app.vm.visit.darts.filter((d) => !d.removed);
  const point = (d) => d.corrected ? d.corrected_position : d.position;
  const located = darts.filter((d) => Array.isArray(point(d)));
  const anchors = labelOffsets(located.map((d) => {
    const p = point(d);
    return { x: p[0], y: -p[1] };
  }));
  const markup = located.map((d, index) => {
    const [x, y] = point(d);
    const a = anchors[index];
    const raw = d.corrected_position && d.position;
    return `<g class="game-marker ${d.uncertain ? "uncertain" : "certain"} ${d.dart_id === app.correcting ? "selected" : ""} ${d.voided ? "voided" : ""}" data-dart-id="${escapeHTML(d.dart_id)}" role="button" tabindex="0" aria-label="Dart ${d.slot}, ${d.voided ? "nicht gewertet, " : ""}${d.source === "MANUELL" ? "manuell ergänzt" : d.uncertain ? "UNSICHER" : "SICHER"}">
      ${raw ? `<path class="raw-point" d="M ${raw[0]-3} ${-raw[1]-3} l 6 6 M ${raw[0]-3} ${-raw[1]+3} l 6 -6"/><line class="correction-line" x1="${raw[0]}" y1="${-raw[1]}" x2="${x}" y2="${-y}"/>` : ""}
      <circle class="hit-target" cx="${x}" cy="${-y}" r="8"/>
      <circle class="position-point" cx="${x}" cy="${-y}" r="1.5"/>
      <line x1="${x}" y1="${-y}" x2="${a.x}" y2="${a.y}"/>
      <circle class="marker-label-bg" cx="${a.x}" cy="${a.y}" r="6"/>
      <text x="${a.x}" y="${a.y}" text-anchor="middle" dominant-baseline="central">${d.slot}</text></g>`;
  }).join("");
  const rawOnly = darts.filter((d) => d.corrected && !d.corrected_position && d.position).map((d) => {
    const [x, y] = d.position;
    return `<g class="game-marker raw-only" data-dart-id="${escapeHTML(d.dart_id)}" role="button" tabindex="0" aria-label="Rohposition Dart ${d.slot}; aktuelle Korrektur ohne Position"><path class="raw-point" d="M ${x-3} ${-y-3} l 6 6 M ${x-3} ${-y+3} l 6 -6"/><text x="${x+8}" y="${-y}">R${d.slot}</text></g>`;
  }).join("");
  layer.replaceChildren();
  layer.insertAdjacentHTML("beforeend", markup + rawOnly);
  for (const marker of layer.querySelectorAll("[data-dart-id]")) {
    marker.addEventListener("click", (ev) => { ev.stopPropagation(); selectDart(marker.dataset.dartId); });
    marker.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); selectDart(marker.dataset.dartId); }
    });
  }
  $("board-hint").textContent = app.correcting
    ? "Position korrigieren: auf das Board klicken. Die Rohposition bleibt gespeichert."
    : "Dart 1–3 auswählen, dann zur Korrektur auf das Board klicken.";
}

function returnToStart() {
  clearTimeout(app.timer);
  const socket = app.socket;
  app.socket = null;
  if (socket) socket.close();
  app.state = null;
  app.previousState = null;
  app.vm = null;
  app.live = null;
  app.matchId = null;
  app.correcting = null;
  app.inputVisit = null;
  history.replaceState(null, "", location.pathname || "/");
  $("game").hidden = true;
  $("start").hidden = false;
  loadResumable();
}

function buildPad() {
  $("board-host").insertAdjacentHTML("beforeend", boardMarkup());
  const board = $("board-host").querySelector("svg");
  if (board) board.addEventListener("click", (ev) => {
    if (!app.correcting || !app.state || app.state.mode === "PAUSE"
      || ["BEENDET", "ABGEBROCHEN"].includes(app.state.status)
      || app.state.phase === "FINAL") return;
    const p = clickToBoard(ev.clientX, ev.clientY, board.getBoundingClientRect(), board.getAttribute("viewBox"));
    const segment = segmentAt(p.x_mm, p.y_mm);
    if (segment) submitSegment(segment, [p.x_mm, p.y_mm]);
  });
  $("remove-dart").addEventListener("click", () => editDart("remove_dart", app.correcting));
  $("reset-correction").addEventListener("click", () => editDart("reset_dart_correction", app.correcting));
  $("new-501").addEventListener("click", returnToStart);
  $("end-test").addEventListener("click", async () => {
    if (!app.state) return;
    const id = app.matchId;
    if (!["BEENDET", "ABGEBROCHEN"].includes(app.state.status)) {
      const accepted = await send((cid) => newCommand("abort", {}, () => cid), "abort");
      if (!accepted) return;
    }
    try {
      const result = await api("POST", `/api/matches/${encodeURIComponent(id)}/end-test`, {});
      if (result.code !== 200) { show($("notice"), "Live-Stopp fehlgeschlagen. Serverterminal mit Strg+C schließen."); return; }
      const reportFailed = app.report && !app.report.saved;
      returnToStart();
      show($("start-msg"), `Test beendet. Serverterminal mit Strg+C schließen. Spieldaten sind lokal gespeichert.${reportFailed ? " Zusatzbericht nicht gespeichert; JSON-Download erneut versuchen." : ""}`);
    } catch { show($("notice"), "Keine Stoppbestätigung. Serverterminal mit Strg+C schließen."); }
  });
  const box = $("numbers");
  for (let n = 1; n <= 20; n++) {
    const b = el("button", "num", String(n));
    b.type = "button";
    b.addEventListener("click", () => submitSegment(segmentFromInput(app.multiplier, n)));
    box.append(b);
  }
  for (const b of document.querySelectorAll("#mult button")) {
    b.addEventListener("click", () => {
      app.multiplier = Number(b.dataset.m);
      app.inputGen++;
      if (app.multiplier !== 1 && app.state) app.inputVisit = app.state.current_visit_id;
      render();
    });
  }
  $("bull").addEventListener("click", () => submitSegment(segmentFromInput(app.multiplier, 25)));
  $("miss").addEventListener("click", () => submitSegment("MISS"));
  $("next").addEventListener("click", () => {
    const st = app.state;
    if (!st) return;
    const visit = st.current_visit_id;
    send((cid) => newCommand("manual_next", { visit_id: visit }, () => cid), "next", 500);
  });
  $("pause").addEventListener("click", () => {
    const mode = app.vm && app.vm.mode === "PAUSE" ? "AUTOMATIK_FREI" : "PAUSE";
    send((cid) => newCommand("set_mode", { mode }, () => cid), "mode");
  });
  const dlg = $("confirm");
  $("abort").addEventListener("click", () => { dlg.showModal(); $("confirm-no").focus(); });
  dlg.addEventListener("close", () => $("abort").focus());
  $("confirm-no").addEventListener("click", () => dlg.close());
  $("confirm-yes").addEventListener("click", () => {
    dlg.close();
    send((cid) => newCommand("abort", {}, () => cid), "abort");
  });
  const referenceDialog = $("reference-confirm");
  $("reference-recapture").addEventListener("click", () => {
    if ($("reference-recapture").disabled) return;
    app.referenceContext = { matchId: app.matchId, revision: app.state.revision };
    referenceDialog.showModal();
    $("reference-no").focus();
  });
  $("reference-no").addEventListener("click", () => referenceDialog.close());
  referenceDialog.addEventListener("close", () => $("reference-recapture").focus());
  $("reference-yes").addEventListener("click", async () => {
    if (!referenceDialog.open || app.referenceActive?.result?.state === "checking") return;
    const context = app.referenceContext;
    referenceDialog.close();
    if (!context || context.matchId !== app.matchId || context.revision !== app.state?.revision
        || $("reference-recapture").disabled) {
      app.referenceNotice = "Spielstand oder Live-Status geändert. Leerbildaufnahme erneut öffnen.";
      renderLive();
      return;
    }
    clearReferenceTimer(app.referenceActive);
    const request = { requestId: null, httpPending: true, expired: false, syncPending: false,
      updates: new Map(), result: { state: "checking", message: "Leerbildaufnahme angefordert. Keine Darts werfen." } };
    app.referenceActive = request;
    request.timer = setTimeout(() => {
      if (request === app.referenceActive && request.result.state === "checking") {
        unknownReferenceResult(request);
        render();
      }
    }, REFERENCE_LIMIT_MS);
    app.referenceNotice = null;
    renderLive();
    try {
      const response = await api("POST", `/api/matches/${encodeURIComponent(context.matchId)}/reference-recapture`,
        { confirmed: true, base_revision: context.revision });
      if (!retainedReference(request)) return;
      if (response.code === 202) {
        request.requestId = response.data.request_id;
        if (request.expired) app.referenceAbandoned.add(request.requestId);
        // Only a result of this request can supersede its HTTP acknowledgement.
        receiveReferenceResult(request, request.updates.get(request.requestId) || response.data);
      } else {
        receiveReferenceResult(request, { state: "failed", message: typeof response.data?.detail === "string"
          ? response.data.detail : "Leerbildaufnahme abgelehnt. Live-Status prüfen." });
      }
    } catch {
      if (!retainedReference(request)) return;
      unknownReferenceResult(request);
      if (!referenceTerminal(request.result)) request.result.message = `Keine Bestätigung vom Server. ${REFERENCE_UNKNOWN}`;
    } finally {
      request.httpPending = false;
      request.updates.clear();
      if (retainedReference(request)) {
        renderLive();
      }
    }
  });
  $("cancel-correct").addEventListener("click", () => { app.correcting = null; app.inputGen++; render(); });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !$("confirm").open) {
      if (app.correcting) { app.correcting = null; app.inputGen++; render(); }
    }
  });
}

/* Startbildschirm */

function enterMatch(id) {
  clearReferenceTimer(app.referenceActive);
  clearReferenceTimer(app.referenceExpired);
  app.referenceActive = null;
  app.referenceExpired = null;
  app.referenceNotice = null;
  app.referenceAbandoned.clear();
  const previousSocket = app.socket;
  app.socket = null;
  previousSocket?.close();
  clearTimeout(app.timer);
  invalidateLiveStatus();
  app.matchId = id;
  app.state = null;
  app.previousState = null;
  app.report = null;
  history.replaceState(null, "", `?match=${encodeURIComponent(id)}`);
  loadState().catch(() => {}).then(() => { if (app.matchId === id) connect(); });
}

async function startMatch(ev) {
  ev.preventDefault();
  const f = new FormData($("new"));
  const players = ["p1", "p2", "p3", "p4"].map((k) => String(f.get(k) || "").trim()).filter(Boolean);
  if (players.length < 1) { show($("start-msg"), "Mindestens ein Spielername nötig."); return; }
  if (new Set(players).size !== players.length) { show($("start-msg"), "Spielernamen müssen verschieden sein."); return; }
  const body = {
    players,
    start_score: Number(f.get("start_score")),
    in_rule: f.get("in_rule"),
    out_rule: f.get("out_rule"),
    legs_to_win_set: Number(f.get("legs_to_win_set")),
    sets_to_win_match: Number(f.get("sets_to_win_match")),
  };
  try {
    const r = await api("POST", "/api/matches", body);
    if (r.code === 201) { show($("start-msg"), ""); enterMatch(r.data.match_id); }
    else if (r.code === 503) show($("start-msg"), "Spiel nicht gespeichert. Bitte erneut versuchen.");
    else show($("start-msg"), "Spiel konnte nicht angelegt werden.");
  } catch {
    show($("start-msg"), "Keine Verbindung zum Server.");
  }
}

async function loadResumable() {
  try {
    const r = await api("GET", "/api/matches");
    if (r.code !== 200) return;
    const open = r.data.matches.filter((m) => m.status === "LAEUFT" || m.status === "HISTORISCH_KONFLIKT");
    const list = $("resume-list");
    list.replaceChildren();
    for (const m of open) {
      const li = el("li");
      const b = el("button", "resume-btn", `Fortsetzen: ${m.players.join(", ")}`);
      b.type = "button";
      b.addEventListener("click", async () => {
        const rr = await api("POST", `/api/matches/${encodeURIComponent(m.match_id)}/resume`, {});
        if (rr.code === 200) enterMatch(m.match_id);
        else show($("start-msg"), "Spiel konnte nicht fortgesetzt werden.");
      });
      li.append(b);
      list.append(li);
    }
    $("resume").hidden = open.length === 0;
  } catch { /* Server nicht erreichbar */ }
}

async function main() {
  buildPad();
  $("new").addEventListener("submit", startMatch);
  if (app.matchId) {
    try { await loadState(); } catch { setConn(false, "Keine Verbindung"); }
    connect();
  } else {
    setConn(true, "Bereit");
    loadResumable();
  }
}

main();
