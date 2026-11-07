import { viewModel, segmentFromInput, newCommand, nextPollDelay } from "./logic.js";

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
  vm: null,
  live: null,
  multiplier: 1,
  correcting: null,
  inputVisit: null,
  inputGen: 0,
  inflight: new Set(),
  cooldown: new Map(),
  socket: null,
  attempt: 0,
  timer: null,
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
    return { code: r.status, data };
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

function connect() {
  clearTimeout(app.timer);
  const url = new URL(`/ws/matches/${encodeURIComponent(app.matchId)}`, location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(url);
  app.socket = ws;
  ws.onopen = () => { app.attempt = 0; app.live = null; renderLive(); setConn(true, "Verbunden"); };
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "state") applyState(msg.state);
      if (msg.type === "live") {
        app.live = msg.live;
        renderLive();
      }
    } catch { /* ungültige Nachricht ignorieren */ }
  };
  ws.onclose = () => {
    if (app.socket !== ws) return;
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
  render();
}

/* Darstellung */

function renderLive() {
  const live = app.live;
  if (!live || !live.enabled) { show($("live-status"), ""); return; }
  const active = live.ready && live.automation !== "gestoppt";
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
  const vm = viewModel(app.state);
  app.vm = vm;
  $("start").hidden = true;
  $("game").hidden = false;
  renderLive();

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
    if (s.uncertain) marks.push("unsicher");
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
  $("sum").textContent = String(vm.visit.sum);

  const flags = $("flags");
  flags.replaceChildren();
  flags.append(el("span", "flag", BOARD[vm.board] || ""));
  flags.append(el("span", vm.armed ? "flag" : "flag bad", vm.armed ? "Automatik bereit" : "Automatik gesperrt"));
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
  if (ended && $("confirm").open) $("confirm").close();
}

function submitSegment(segment) {
  const st = app.state;
  if (!st) return;
  if (app.correcting) {
    const dart = (st.darts || []).find((x) => x.dart_id === app.correcting);
    if (!dart || dart.visit_id !== st.current_visit_id) return;
    const id = app.correcting;
    send((cid) => ({ type: "correct_dart", command_id: cid, dart_id: id, segment, base_revision: st.revision }),
      `correct:${id}`);
  } else {
    const visit = st.current_visit_id;
    send((cid) => newCommand("record_dart", { visit_id: visit, segment, source: "MANUELL" }, () => cid),
      "dart");
  }
}

function buildPad() {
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
  $("cancel-correct").addEventListener("click", () => { app.correcting = null; app.inputGen++; render(); });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !$("confirm").open) {
      if (app.correcting) { app.correcting = null; app.inputGen++; render(); }
    }
  });
}

/* Startbildschirm */

function enterMatch(id) {
  app.matchId = id;
  app.state = null;
  history.replaceState(null, "", `?match=${encodeURIComponent(id)}`);
  loadState().catch(() => {}).then(() => connect());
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
