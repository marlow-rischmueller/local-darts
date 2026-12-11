import { createCaller } from "./caller.js";
import { viewModel, segmentFromInput, newCommand, nextPollDelay, keyEntryInit, keyEntry, keyEntryTimeout, keyEntryText, KEY_ENTRY_WAIT_MS, manualAddInfo, manualAddHint, cameraRows, trackCameras, cameraOverall, cameraProcessRows, diagnosticCaptureView, calibrationView, calibrationQuality, calibrationJobView, rulesHelp, parseDisplayOptions, displayPlan, useCompactCards, DISPLAY_DEFAULTS } from "./logic.js";
import { boardMarkup, segmentAt, clickToBoard, labelOffsets, escapeHTML } from "./board.js";
import { createProfileUI, readRules, syncSegments } from "./profiles_ui.js";
import { arcadeBoardMarkup, modeLabel } from "./modes/index.js";
import { createTournamentUI } from "./tournaments.js";
import { cricketMarks } from "./neu/model.js";
import {
  createCorrection, step, grabTarget, loupeViewBox, pickLoupeCorner, moveOffset, describeSegment,
  sequenceRunning, startSequence, claimClick, OWNER_GESTURE, OWNER_CLICK,
} from "./correction.js";

const $ = (id) => document.getElementById(id);
const profilesUI = createProfileUI({ $, api, el, show, enterMatch, uuid });
const tournamentsUI = createTournamentUI({
  $, api, el, show, enterMatch, showOverview,
  currentMatch: () => app.matchId,
  returnToMatchBracket: (id) => {
    const finished = ["BEENDET", "ABGEBROCHEN"].includes(app.state?.status);
    returnToStart(finished ? app.matchId : null);
    tournamentsUI.open(id);
  },
});
const BANNERS = {
  HISTORISCHER_KONFLIKT: "Historischer Konflikt: Korrektur widerspricht dem Spielverlauf",
  SIEGER: "Sieger",
  RECOVERY: "Wiederherstellung: Board prüfen, dann fortsetzen",
  PAUSE: "Pause: Automatik angehalten",
};

const app = {
  matchId: new URLSearchParams(location.search).get("match"),
  state: null,
  previousState: null,
  stats: null,
  statsRevision: null,
  statsBusy: false,
  avatarsMatch: null,
  vm: null,
  live: null,
  exports: null,
  multiplier: 1,
  keys: keyEntryInit(),  // F3.8a: Tastatureingabe (logic.js keyEntry)
  keyTimer: null,
  keySwallowUntil: 0,  // F3.9: Restziffern einer beim Visitwechsel verworfenen Eingabe ignorieren
  correcting: null,
  manualAdd: null,   // F3.1a: Index (0-2) des Dartfelds, das per Board nachgetragen wird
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
  gesture: createCorrection(),  // PK-18b: Ziehen/Pfeiltasten, siehe correction.js
  preview: null,
  shown: null,
  pointerCtx: null,   // Gestenkontext, genau dann gesetzt, wenn der Automat eine Zeigerfolge führt (pressed/dragging/aborted)
  seq: null,          // Besitzer der letzten Zeigerfolge (pointerdown bis click), siehe correction.js startSequence/claimClick
  flushQueued: false,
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
  request.expired = true;
  request.syncPending = false;
  request.result = { state: "unknown", message: REFERENCE_UNKNOWN };
  app.referenceExpired = request;
  if (request === app.referenceActive) app.referenceNotice = null;
}

function receiveReferenceResult(request, result) {
  if (!retainedReference(request) || !result || result.request_id !== request.requestId) return;
  // Expiry releases the lock, never the identity or a known terminal result.
  if (result.state === "checking" && (request.expired || referenceTerminal(request.result))) return;
  if (result.state !== "checking" && !referenceTerminal(result)) return;
  request.result = result;
  request.requestNumber = result.request_number ?? request.requestNumber;
  request.syncPending = false;
  if (referenceTerminal(result)) {
    clearReferenceTimer(request);
    if (request === app.referenceActive && app.referenceExpired !== request) app.referenceExpired = null;
  }
  if (request === app.referenceActive) app.referenceNotice = null;
}

function hasReferenceBinding(live) {
  return live?.attached_match === app.matchId && Boolean(live?.reference_context_id);
}

function boundReferenceRequest(request, live) {
  return hasReferenceBinding(live) && request?.referenceContextId === live.reference_context_id ? request : null;
}

function remoteReference(live) {
  if (!hasReferenceBinding(live)) return null;
  const result = live.reference_recapture;
  if (result?.match_id && result.match_id !== app.matchId) return null;
  if (result?.reference_context_id && result.reference_context_id !== live.reference_context_id) return null;
  return result;
}

function resetReferenceRequests() {
  clearReferenceTimer(app.referenceActive);
  clearReferenceTimer(app.referenceExpired);
  app.referenceActive = null;
  app.referenceExpired = null;
  app.referenceNotice = null;
}

function currentReferenceResult(local, remote) {
  if (!local) return remote;
  if (!remote?.request_id || remote.request_id === local.requestId
      || remote.request_id === local.previousReferenceRequestId || local.result.state === "checking") {
    return local.result;
  }
  const newer = Number.isInteger(remote.request_number)
    ? remote.request_number > (local.requestNumber ?? local.previousReferenceRequestNumber ?? 0)
    : local.result.rejected;
  return newer ? remote : local.result;
}

function referenceMessage(live, active, result) {
  if (!hasReferenceBinding(live)) return "";
  const notice = app.referenceNotice;
  if (notice && (notice.contextId !== live.reference_context_id
      || notice.requestId !== result?.request_id || notice.state !== result?.state)) {
    app.referenceNotice = null;
  }
  let message = app.referenceNotice?.message || result?.message || "";
  const previous = boundReferenceRequest(app.referenceExpired, live);
  if (previous && previous !== active && result === active?.result
      && referenceTerminal(previous.result) && !referenceTerminal(result)) {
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

/* F3.3: Statistik nachladen, wenn sich die Revision geändert hat; Fehler lassen die Anzeige unverändert. */
async function refreshStats() {
  const state = app.state;
  if (!state || app.statsBusy || app.statsRevision === `${state.match_id}:${state.revision}`) return;
  app.statsBusy = true;
  const key = `${state.match_id}:${state.revision}`;
  try {
    const res = await api("GET", `/api/matches/${encodeURIComponent(state.match_id)}/stats`);
    if (res.code === 200 && res.data && app.matchId === state.match_id) {
      app.stats = res.data;
      app.statsRevision = key;
      render();
    }
  } catch { /* Anzeige bleibt ohne Statistik */ } finally {
    app.statsBusy = false;
  }
  if (app.state && app.statsRevision !== `${app.state.match_id}:${app.state.revision}` && app.statsRevision !== key) refreshStats();
}

const caller = createCaller();

function applyState(state) {
  if (!state || state.match_id !== app.matchId) return;
  if (app.state && state.revision < app.state.revision) return;
  if (app.state && app.state.current_visit_id !== state.current_visit_id) {
    if (app.keys.digit !== null) app.keySwallowUntil = Date.now() + KEY_ENTRY_WAIT_MS;
    clearKeyTimer();
    app.keys = keyEntryInit();
  }
  if (app.state && state.revision > app.state.revision) app.previousState = app.state;
  const before = app.state;
  app.state = state;
  caller.observe(before, state);
  if (!state.presentation?.bull_off) refreshStats();
  if (state.profiles && app.avatarsMatch !== state.match_id) {
    app.avatarsMatch = state.match_id;
    profilesUI.refreshCardAvatars().then((loaded) => {
      if (!loaded && app.avatarsMatch === state.match_id) app.avatarsMatch = null;
    });
  }
  if (app.inputVisit && app.inputVisit !== state.current_visit_id) {
    app.correcting = null;
    app.manualAdd = null;
    app.multiplier = 1;
    app.inputVisit = null;
    show($("notice"), "Der Besuch hat gewechselt. Eingabe verworfen, bitte neu wählen.");
  }
  render();
}

async function loadState() {
  const id = app.matchId;
  const r = await api("GET", `/api/matches/${encodeURIComponent(id)}`);
  if (app.matchId !== id) return r.code;
  if (r.code === 200) applyState(r.data);
  else if (r.code === 404) {
    $("game").hidden = false;
    $("start").hidden = true;
    $("overview").hidden = true;
    $("go-home").hidden = false;
    show($("notice"), "Spiel nicht gefunden");
  }
  return r.code;
}

function exportNotice(status) {
  if (status?.matchMissing) return "Exportstatus nicht verfügbar. Das Spiel ist nicht mehr vorhanden.";
  const notices = [];
  for (const [kind, label] of [["report", "Zusatzbericht"], ["confirmation", "Bestätigungsexport"]]) {
    if (status?.[kind] === "pending") notices.push(`${label} steht aus.`);
    if (status?.[kind] === "not_saved") notices.push(`${label} nicht gespeichert. JSON-Download verfügbar.`);
  }
  if (status?.stop_timed_out) notices.push("Exportfrist beim Serverstopp abgelaufen.");
  return notices.join(" ");
}

function readExportStatus(matchId) {
  return api("GET", `/api/matches/${encodeURIComponent(matchId)}/export-status`);
}

const EXPORT_STATUS_INTERVAL_MS = 1000;
const EXPORT_STATUS_BACKOFF_MAX_MS = 30000;
const EXPORT_STATUS_RETRY_WINDOW_MS = 10 * 60 * 1000;

function hasExportStatus(status, value) {
  return status.report === value || status.confirmation === value;
}

function pollExportStatus(matchId, update, failureDeadline = Infinity) {
  let timer;
  let stopped = false;
  let delay = EXPORT_STATUS_INTERVAL_MS;

  async function refresh() {
    if (performance.now() >= failureDeadline) return;
    let retry = true;
    try {
      const response = await readExportStatus(matchId);
      if (stopped || performance.now() >= failureDeadline) return;
      if (response.code === 404) {
        update({ matchMissing: true });
        return;
      }
      if (response.code === 200) {
        if (!update(response.data)) return;
        retry = hasExportStatus(response.data, "not_saved");
        failureDeadline = retry && !hasExportStatus(response.data, "pending")
          ? Math.min(failureDeadline, performance.now() + EXPORT_STATUS_RETRY_WINDOW_MS)
          : Infinity;
      }
    } catch { /* Beim nächsten Takt erneut versuchen. */ }
    const remaining = failureDeadline - performance.now();
    if (stopped || remaining <= 0) return;
    if (!retry) delay = EXPORT_STATUS_INTERVAL_MS;
    timer = setTimeout(refresh, Math.min(delay, remaining));
    if (retry) delay = Math.min(delay * 2, EXPORT_STATUS_BACKOFF_MAX_MS);
  }

  timer = setTimeout(refresh, delay);
  return {
    get failureDeadline() { return failureDeadline; },
    stop() {
      stopped = true;
      clearTimeout(timer);
    },
  };
}

let exportWatch;
function watchExports(matchId) {
  exportWatch?.stop();
  exportWatch = null;
  app.exports = null;
  const notice = $("export-notice");
  show(notice, "");
  if (!matchId) return;
  exportWatch = pollExportStatus(matchId, (status) => {
    app.exports = status;
    const text = exportNotice(status);
    if (notice.textContent !== text) show(notice, text);
    return true; // Die offene Ansicht beobachtet auch künftige Exporte.
  });
}

// Erfolgreiche Exporte verlassen die Liste. Fehlermeldungen bleiben für diese Seite sichtbar.
const finishedExports = new Map();
function showFinishedExports() {
  if (!$("stopped").hidden) return;
  const messages = [];
  for (const [matchId, status] of finishedExports) {
    const text = exportNotice(status);
    if (text) messages.push(`Spiel ${matchId} – ${text}`);
  }
  const notice = $("start-export-notice");
  const text = messages.join(" ");
  if (notice.textContent !== text) show(notice, text);
}

function watchFinishedExport(matchId) {
  if (!matchId || finishedExports.has(matchId)) return;
  const currentMatch = app.matchId === matchId;
  finishedExports.set(matchId, currentMatch ? app.exports : null);
  showFinishedExports();

  pollExportStatus(matchId, (status) => {
    const pending = hasExportStatus(status, "pending");
    const failed = hasExportStatus(status, "not_saved");
    if (status.matchMissing || pending || failed) finishedExports.set(matchId, status);
    else finishedExports.delete(matchId);
    showFinishedExports();
    return pending || failed;
  }, currentMatch ? exportWatch?.failureDeadline : undefined);
}

function invalidateLiveStatus() {
  // Configuration survives transport loss; readiness and notices need a fresh message.
  app.live = typeof app.live?.enabled === "boolean" ? { enabled: app.live.enabled } : null;
}

function connect() {
  if (!app.matchId) return;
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
      if (msg.type === "state") applyState(msg.state);
      if (msg.type === "live") {
        app.live = msg.live;
        if (app.live?.attached_match !== app.matchId) resetReferenceRequests();
        const update = remoteReference(app.live);
        for (const request of new Set([app.referenceActive, app.referenceExpired])) {
          if (!boundReferenceRequest(request, app.live)) continue;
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
      if (app.socket === ws) connect();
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
  const matchId = app.matchId;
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
        res = await api("POST", `/api/matches/${encodeURIComponent(matchId)}/commands`, command,
          Math.min(REQUEST_TIMEOUT_MS, left));
      } catch {
        if (attempt + 1 >= MAX_ATTEMPTS) break;
        if (app.matchId === matchId) setConn(false, "Keine Verbindung, sende erneut ...");
        await new Promise((ok) => setTimeout(ok, Math.min(nextPollDelay(attempt), Math.max(0, left))));
      }
    }
  } finally {
    app.inflight.delete(lockKey);
    if (app.matchId !== matchId) render();
  }
  if (app.matchId !== matchId) return;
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
      app.manualAdd = null;
      app.multiplier = 1;
      app.inputVisit = null;
    }
    if (cooldownMs) app.cooldown.set(lockKey, Date.now() + cooldownMs);
  } else if (res.code === 503 || d.status === "NOT_SAVED") {
    show($("notice"), "Aktion nicht gespeichert. Bitte erneut versuchen.");
  } else if (d.status === "CONFLICT") {
    await loadState();
    if (app.matchId !== matchId) return;
    show($("notice"), "Der Stand hat sich geändert. Bitte Eingabe prüfen und wiederholen.");
  } else if (res.code === 409 && d.reason === "resume_required") {
    show($("notice"), "Spiel muss zuerst fortgesetzt werden.");
  } else {
    show($("notice"), d.message || `Abgelehnt: ${d.reason || d.detail || res.code}`);
  }
  render();
  return res.code === 200;
}

/* Darstellung */

const SNAPSHOT_INTERVAL_MS = 2000;
const SNAPSHOT_MAX_INTERVAL_MS = 10000;
let referenceSnapshot = null;
let snapshotBusy = false;

function syncReferenceSnapshot(context) {
  if ((referenceSnapshot?.context ?? null) === context) return;
  clearTimeout(referenceSnapshot?.timer);
  referenceSnapshot = context === null ? null : { context, timer: null, interval: SNAPSHOT_INTERVAL_MS };
  const panel = $("reference-snapshot");
  panel.hidden = context === null;
  panel.replaceChildren();
  if (referenceSnapshot) {
    panel.append(el("p", "hint", "Kamerabilder werden geladen …"));
    pollReferenceSnapshot(referenceSnapshot);
  }
}

async function pollReferenceSnapshot(current) {
  if (snapshotBusy) return;
  snapshotBusy = true;
  const started = Date.now();
  let code;
  let snapshot;
  try {
    const result = await api("GET", "/api/live/snapshot", undefined, 3000);
    code = result.code;
    if (code === 200) snapshot = result.data;
  } catch { /* Vorschau meldet den Verbindungsfehler im eigenen Bereich. */ }
  snapshotBusy = false;
  if (referenceSnapshot !== current) {
    if (referenceSnapshot) pollReferenceSnapshot(referenceSnapshot);
    return;
  }
  const panel = $("reference-snapshot");
  const cameras = Object.entries(snapshot?.cameras || {}).sort(([a], [b]) => a.localeCompare(b));
  if (snapshot?.available && cameras.length) {
    panel.replaceChildren(...cameras.map(([name, camera]) => snapshotTile(name, camera)));
  } else {
    panel.replaceChildren(el("p", "hint", snapshot?.reason || "Kamerabilder gerade nicht verfügbar."));
  }
  if (code >= 400 && code < 500) return;
  current.interval = code === 200 ? SNAPSHOT_INTERVAL_MS : Math.min(2 * current.interval, SNAPSHOT_MAX_INTERVAL_MS);
  current.timer = setTimeout(() => { pollReferenceSnapshot(current); },
    Math.max(0, current.interval - (Date.now() - started)));
}

function snapshotTile(name, camera) {
  const tile = el("figure", "snapshot-tile");
  const caption = el("figcaption", "", name);
  tile.append(caption);
  const at = Number.isFinite(camera?.at) ? new Date(camera.at * 1000) : null;
  if (at && Number.isFinite(at.getTime())) {
    const time = el("time", "", at.toLocaleTimeString("de-DE"));
    time.dateTime = at.toISOString();
    caption.append(time);
  }
  if (typeof camera?.jpeg === "string" && camera.jpeg) {
    const image = el("img");
    image.alt = `Kamerabild ${name}`;
    image.addEventListener("error", () => image.replaceWith(el("p", "hint", "Kamerabild nicht lesbar.")));
    image.src = `data:image/jpeg;base64,${camera.jpeg}`;
    tile.append(image);
  } else {
    tile.append(el("p", "hint", camera?.reason || "Kein aktuelles Bild"));
  }
  return tile;
}

function renderLive() {
  renderDiagnostics();
  const live = app.live;
  const local = boundReferenceRequest(app.referenceActive, live);
  const recapture = currentReferenceResult(local, remoteReference(live));
  const button = $("reference-recapture");
  button.hidden = !live?.enabled;
  button.disabled = !live?.ready || !live.reference_context_id || live.automation === "gestoppt" || !app.state
    || app.state.status !== "LAEUFT" || live.attached_match !== app.matchId
    || recapture?.state === "checking";
  show($("reference-status"), referenceMessage(live, local, recapture));
  const showSnapshot = live?.enabled && !live.standby && hasReferenceBinding(live)
    && app.state?.status === "LAEUFT" && !["MANUELL", "PAUSE", "RECOVERY_PRUEFUNG"].includes(app.state.mode)
    && ((!button.disabled && live.board_evidence === "leerbild_bestaetigen")
      || ["checking", "failed"].includes(recapture?.state));
  syncReferenceSnapshot(showSnapshot ? live.reference_context_id ?? null : null);
  if (!live || !live.enabled) { showLiveDetails(""); return; }
  if (live.standby) { showLiveDetails(cameraOverall(live)); return; }
  const active = live.ready && live.automation === "aktiv";
  const parts = [active ? "Live-Erkennung bereit" : "Live-Erkennung ausgefallen oder nicht bereit. Manuell weiterspielen."];
  if (live.reason) parts.push(live.reason);
  if (typeof live.reference_hint === "string" && live.reference_hint) parts.push(live.reference_hint);
  const notices = {
    dart_verworfen: "Dart verworfen. Bitte manuell nachtragen.",
    dart_ignoriert: "Steckender Dart ignoriert – bitte Darts ziehen.",
    automatik_gestoppt: "Automatik gestoppt: Aktion nicht gespeichert.",
    kein_treffer: "Kein Treffer erkannt. Bitte Wurf prüfen.",
    protokollfehler: "Protokollfehler bei der Live-Erkennung.",
    abgelehnt: "Automatisches Kommando abgelehnt. Bitte Stand prüfen.",
  };
  if (notices[live.notice]) parts.push(notices[live.notice]);
  // E-78: protected visit is manual only (server text, shown as is).
  if (typeof live.visit_guard === "string" && live.visit_guard) parts.push(live.visit_guard);
  showLiveDetails(parts.join(" "));
}

function showLiveDetails(text) {
  const node = $("live-status");
  if (node.textContent !== text) node.textContent = text;
  node.hidden = $("turn-technical").hidden || !text;
}

function toggleTurnDetails(open) {
  $("turn-technical").hidden = !open;
  $("turn-details-toggle").setAttribute("aria-expanded", String(open));
  showLiveDetails($("live-status").textContent);
}

/* F3.8b: Kompaktansicht der Spielerkarten (nur Klasse, kein Eingriff in den Spielzustand). Einmal kompakt bleibt
   kompakt bis zur Größenänderung, damit die Karten im laufenden Spiel nicht hin- und herspringen. */
let compactSticky = false;
function applyCompact(count) {
  const box = $("players");
  let compact = new URLSearchParams(location.search).get("cards") === "compact" || useCompactCards(count);
  if (!compact && compactSticky) compact = true;
  if (!compact && typeof innerHeight === "number" && document.documentElement && box.getBoundingClientRect) {
    const root = document.documentElement;
    compact = useCompactCards(count, {
      overflowX: root.scrollWidth > root.clientWidth + 1,
      heightRatio: box.getBoundingClientRect().height / innerHeight,
    });
  }
  compactSticky = compact;
  box.classList.toggle("compact", compact);
}

function appendPlayerName(node, name, active) {
  const assignments = app.state.profiles;
  const profileId = assignments && Object.hasOwn(assignments, name) ? assignments[name] : null;
  if (profileId) {
    const avatar = el("span", "profile-avatar", profilesUI.avatar(profileId));
    avatar.dataset.profileId = profileId;
    avatar.setAttribute("aria-hidden", "true");
    node.append(avatar);
  }
  const sources = app.state.ghost_sources ?? {};
  const ghost = Object.hasOwn(sources, name) ? sources[name] : null;
  if (ghost || Object.hasOwn(app.state.bot_levels ?? {}, name)) {
    node.append(el("span", "bot-level", name));
  } else {
    node.append(name);
  }
  if (active) node.append(el("span", "turn", " am Wurf"));
  if (ghost) node.append(el("small", "ghost-source", `Quelle · Leg ${ghost.leg} · ${ghost.match_id}`));
}

/* F3.11 C: Cricket mit vielen Spielern – Marks als Tabelle, waagerecht scrollbar, Feldspalte fixiert. */
const MARK_SYMBOLS = ["–", "/", "X", "Ⓧ"];
function cricketTable(vm) {
  if (!String(app.state.rules_version ?? "").startsWith("cricket")) return null;
  const rows = vm.players.map((p) => [p.name, cricketMarks(vm.presentation.cards?.[p.name]?.detail)]);
  const fields = rows[0]?.[1];
  if (!fields || rows.some(([, marks]) => !marks || marks.length !== fields.length)) return null;
  const wrap = el("div", "cricket-scroll");
  wrap.id = "cricket-scroll";
  wrap.tabIndex = 0;
  wrap.setAttribute("aria-label", "Marks aller Spieler");
  const table = el("table", "cricket-table");
  const head = el("tr");
  head.append(el("th", "", "Feld"), ...rows.map(([name]) => el("th", "", name)));
  const thead = el("thead");
  thead.append(head);
  const tbody = el("tbody");
  fields.forEach((field, index) => {
    const row = el("tr");
    const label = el("th", "", field.label);
    label.scope = "row";
    row.append(label, ...rows.map(([, marks]) => {
      const value = marks[index].marks;
      return el("td", value >= 3 ? "closed" : "", value === null ? "?" : MARK_SYMBOLS[Math.min(3, value)]);
    }));
    tbody.append(row);
  });
  table.append(thead, tbody);
  wrap.append(table);
  return wrap;
}

const bullDistance = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 2 });
const describeBullDistance = (distance) => `${bullDistance.format(distance)} mm`;

function renderBullOff(bull, ended) {
  $("bull-off-live").hidden = !bull;
  if (!bull) return;
  const state = app.state;
  const name = state.teams?.find((team) => team.players.includes(state.current_player))?.name ?? state.current_player;
  const turn = ended ? "" : `${bull.rethrow ? `Nachwurf · ${bull.throwers.join(", ")} · ` : ""}${name} ist dran`;
  const distance = bull.distance_mm === null ? "" : describeBullDistance(bull.distance_mm);
  const text = [turn, distance].filter(Boolean).join(" · ");
  if ($("bull-off-turn").textContent !== text) show($("bull-off-turn"), text);
  let rank = 1;
  $("bull-off-rank").replaceChildren(...bull.ranking.map((group) => {
    const entries = group.map(({ name, segment, distance_mm }) => `${name} · ${segment} · ${describeBullDistance(distance_mm)}`);
    const row = el("li", "", entries.join(" / ") + (group.length > 1 ? " (Gleichstand)" : ""));
    row.value = rank;
    rank += group.length;
    return row;
  }));
  $("bull-off-rank").hidden = bull.ranking.length === 0;
  const busy = app.inflight.size > 0;
  $("bull-off-apply").hidden = !bull.order.length || !profilesUI.cameraSetup(state.match_id);
  $("bull-off-apply").disabled = busy;
  $("bull-off-live-cancel").disabled = busy;
}

function render() {
  if (!app.state || !$("stopped").hidden) return;
  renderLive(); // Update control availability before computing the status instruction.
  const canRecaptureEmpty = [...document.querySelectorAll('[data-action="recapture-empty"]')]
    .some((node) => node.tagName.toLowerCase() === "button" && !node.hidden && !node.disabled);
  const vm = viewModel(app.state, app.previousState, app.live, { canRecaptureEmpty, stats: app.stats });
  app.vm = vm;
  const ended = vm.status === "BEENDET" || vm.status === "ABGEBROCHEN";
  const bull = vm.presentation.bull_off;
  const canCorrectAtEnd = ended && correctionAllowed();
  $("start").hidden = true;
  $("overview").hidden = true;
  $("game").hidden = false;
  $("go-home").hidden = false;
  // PK-19a: angezeigte Spielrevision für den Bestätigungsbereich (Abgleich nach Spieländerungen); nur Anzeige.
  $("game").dataset.revision = String(app.state.revision);
  // Avoid re-announcing unchanged instructions when a duplicate state arrives.
  if ($("turn-instruction").textContent !== vm.turnInstruction) $("turn-instruction").textContent = vm.turnInstruction;
  if ($("turn-technical").textContent !== vm.turnDetail) $("turn-technical").textContent = vm.turnDetail;

  const banner = $("banner");
  const text = vm.banner === "SIEGER" ? `Sieger: ${vm.winner}`
    : vm.banner === "UNENTSCHIEDEN" ? vm.presentation.draw_label
    : BANNERS[vm.banner] || vm.presentation.provisional?.banner || vm.presentation.provisional?.text;
  show(banner, bull && vm.banner === "SIEGER" ? "" : text);
  banner.dataset.kind = vm.banner || "";

  const box = $("players");
  box.replaceChildren();
  box.dataset.count = String(vm.players.length);
  const cards = [];
  // Große Aufstellung: „am Wurf“ folgt aus der Position (aria-current), nicht aus Zusatztext im Namen.
  const many = vm.players.length >= 5 && !bull;
  for (const p of vm.players) {
    const card = el("article", p.active ? "card active" : "card");
    if (p.active) card.setAttribute("aria-current", "true");
    const head = el("div", "name");
    if (p.members) {
      head.append(p.name);
      for (const name of p.members) {
        const member = el("div", "team-member");
        appendPlayerName(member, name, p.active && name === vm.currentPlayer);
        head.append(member);
      }
    } else {
      appendPlayerName(head, p.name, p.active && !many);
    }
    card.append(head);
    const detail = vm.presentation.cards?.[p.name]?.detail;
    const start = Object.hasOwn(app.state.start_scores ?? {}, p.name) ? app.state.start_scores[p.name] : undefined;
    const detailClass = vm.presentation.wrap_card_detail ? "legs wrap" : "legs";
    if (!bull) card.append(el("div", p.rest >= 10000 ? "rest wide" : "rest", String(p.rest)),
      el("div", detailClass, [start === undefined ? "" : `Startwert ${start}`, detail, p.average || "Ø –"].filter(Boolean).join(" · ")));
    if (p.active && vm.checkout) {
      const label = vm.presentation.goal_label;
      const hint = el("div", "checkout", label ? `${label}: ${vm.checkout.text}` : vm.checkout.text);
      if (vm.checkout.segments.length) hint.dataset.checkout = vm.checkout.segments.join(" ");
      card.append(hint);
    }
    cards.push(card);
  }
  // F3.11 C: ab 5 Spielern aktiver Spieler groß, die nächsten zwei sichtbar, übrige als scrollbare Liste.
  const at = vm.players.findIndex((p) => p.active);
  if (many && at >= 0) {
    const order = cards.map((_, k) => cards[(at + k) % cards.length]);
    const queue = el("div", "next-players");
    queue.setAttribute("aria-label", "Als Nächstes");
    queue.append(...order.slice(1, 3));
    const rest = el("div", "remaining-players");
    rest.setAttribute("aria-label", "Weitere Spieler");
    rest.tabIndex = 0;
    rest.append(...order.slice(3));
    box.append(order[0], queue, rest);
    const table = cricketTable(vm);
    if (table) box.append(table);
  } else {
    box.append(...cards);
  }
  box.classList.toggle("many", many);
  applyCompact(vm.players.length);

  const slots = $("slots");
  const focusedSlot = document.activeElement && document.activeElement.dataset
    ? document.activeElement.dataset.slot : undefined;
  slots.replaceChildren();
  const addInfo = manualAddInfo(vm.visit.slots, !ended && correctionAllowed() && !app.correcting, app.manualAdd);
  app.manualAdd = addInfo.selected;
  vm.visit.slots.forEach((s, i) => {
    const li = el("li");
    const b = el("button", "slot");
    b.type = "button";
    b.dataset.slot = String(i);
    b.disabled = s.empty && !addInfo.selectable[i];
    b.append(el("span", "slot-n", `Dart ${i + 1}`));
    b.append(el("span", "slot-v", s.empty ? "-" : s.segment));
    const marks = [];
    const arcadeEffect = vm.presentation.arcade && typeof s.points === "string";
    if (!s.empty) marks.push(s.source === "MANUELL" ? "manuell ergänzt" :
      `${s.corrected ? "manuell bestätigt; Automatik: " : ""}${s.uncertain ? "UNSICHER" : "SICHER"}`);
    if (!s.empty && !bull) {
      const effect = s.voided && !arcadeEffect ? 0 : s.points;
      const text = Number.isFinite(effect) ? `${effect} ${vm.presentation.dart_unit ?? "Punkte"}`
        : vm.presentation.dart_effect_labels?.[effect] ?? String(effect);
      marks.push(text);
    }
    if (s.voided && !arcadeEffect) marks.push("nicht gewertet");
    if (s.corrected) marks.push("korrigiert");
    if (marks.length) b.append(el("span", "slot-m", marks.join(", ")));
    if (s.uncertain) b.classList.add("uncertain");
    if (s.corrected) b.classList.add("corrected");
    if ((!s.empty && app.correcting === s.dartId) || (s.empty && app.manualAdd === i)) b.classList.add("selected");
    if (!s.empty) b.setAttribute("aria-label", `Dart ${i + 1} korrigieren, aktuell ${s.segment}`);
    b.addEventListener("click", () => {
      app.manualAdd = s.empty ? i : null;
      app.correcting = s.empty ? null : s.dartId;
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
  $("visit-sum").hidden = vm.presentation.show_visit_sum === false;

  const flags = $("flags");
  flags.replaceChildren(...vm.actionFlags.map((text) => el("span", "flag bad", text)));
  flags.hidden = vm.actionFlags.length === 0;

  const idx = app.correcting ? vm.visit.slots.findIndex((s) => s.dartId === app.correcting) : -1;
  if (app.correcting && idx < 0) app.correcting = null;
  const keyText = keyEntryText({ ...app.keys, multiplier: app.multiplier });
  $("pad-hint").textContent = (idx >= 0 ? `Dart ${idx + 1} korrigieren: neues Feld wählen` : app.manualAdd !== null ? manualAddHint(app.manualAdd) : "Dart eingeben") + (keyText ? ` · ${keyText}` : "");
  $("cancel-correct").hidden = idx < 0 && app.manualAdd === null;
  const lock = bull ? ended || (!vm.visit.slots[0].empty && idx < 0) : ended && !(canCorrectAtEnd && idx >= 0);
  for (const b of document.querySelectorAll("#mult button")) {
    b.setAttribute("aria-pressed", String(Number(b.dataset.m) === app.multiplier));
    b.disabled = lock;
  }
  for (const b of document.querySelectorAll("#numbers button, #miss")) b.disabled = lock;
  $("bull").disabled = lock || app.multiplier === 3;
  $("game").setAttribute("aria-busy", String(app.inflight.size > 0));
  $("next").textContent = bull ? "Weiter" : "Nächster Spieler · manuell bestätigen";
  $("next").disabled = ended || app.inflight.has("next") || Boolean(bull && (bull.distance_mm === null || vm.mode === "PAUSE"));
  $("pause").disabled = ended || app.inflight.has("mode");
  $("pause-label").textContent = vm.mode === "PAUSE" ? "Fortsetzen" : "Pause";
  $("pause").dataset.paused = String(vm.mode === "PAUSE");
  $("abort").disabled = ended;
  const selected = (app.state.darts || []).find((d) => d.dart_id === app.correcting);
  const editable = !ended && vm.mode !== "PAUSE" && selected && !selected.removed
    && selected.visit_id === app.state.current_visit_id && app.state.phase !== "FINAL";
  $("remove-dart").hidden = !editable;
  $("reset-correction").hidden = !editable || !selected.corrected;
  $("new-501").hidden = !ended || Boolean(bull);
  $("new-501").textContent = vm.presentation.restart_label ?? "Neues Spiel";
  $("end-test").hidden = false;
  $("report-download").href = `/api/matches/${encodeURIComponent(app.matchId)}/report`;
  $("stats-csv").href = `/api/matches/${encodeURIComponent(app.matchId)}/stats.csv`;
  $("stats-csv").hidden = !ended || Boolean(bull);
  renderBullOff(bull, ended);
  renderStats(ended, vm);
  renderDiagnostics();
  if (ended && $("confirm").open) $("confirm").close();
}

/* F3.3: Statistikblock am Spielende (nur Anzeige). */
function renderStats(ended, vm) {
  const box = $("stats-block");
  const rows = ended ? vm.statsRows : [];
  box.hidden = rows.length === 0;
  const table = $("stats-table");
  table.replaceChildren();
  $("stats-timing").textContent = rows.length ? vm.statsTiming : "";
  $("stats-heatmaps").replaceChildren();
  $("stats-extras").replaceChildren();
  if (!rows.length) return;
  const columns = vm.statsColumns;
  const head = el("tr");
  for (const [label, key] of columns) {
    head.append(el("th", "", key === "name" && app.state.teams ? "Spieler / Team" : label));
  }
  table.append(head);
  for (const row of rows) {
    const tr = el("tr");
    for (const [, key] of columns) tr.append(el("td", "", String(row[key])));
    table.append(tr);
  }
  for (const extra of vm.statsExtras) {
    $("stats-extras").append(el("li", "", [extra.name, extra.doubles, extra.favorite].filter(Boolean).join(" · ")));
  }
  renderHeatmaps(vm.statsHeatmaps);
}

/* F3.3b: je Spieler eine kleine Board-Skizze mit den Treffern (nur lesend). */
function renderHeatmaps(heatmaps) {
  const host = $("stats-heatmaps");
  heatmaps.forEach((heat, index) => {
    const note = `${heat.dots.length} mit Lage` + (heat.withoutPosition ? `, ${heat.withoutPosition} ohne Lage` : "");
    host.insertAdjacentHTML("beforeend", `<div class="heatmap"><h3>${escapeHTML(heat.name)}</h3>`
      + `${boardMarkup({ id: `heatmap-${index}` })}<p class="hint">${escapeHTML(note)}</p></div>`);
    // Punkte per DOM in die Markerebene (kein Textersatz im Board-Markup); Randzahlen blendet CSS aus.
    const layer = host.lastElementChild.querySelector('[data-layer="markers"]');
    for (const d of heat.dots) {
      const dot = document.createElementNS(layer.namespaceURI, "circle");
      dot.setAttribute("class", "heat-dot");
      dot.setAttribute("cx", String(Number(d.x)));
      dot.setAttribute("cy", String(Number(d.y)));
      dot.setAttribute("r", "5");
      layer.append(dot);
    }
  });
}

function submitSegment(segment, position) {
  const st = app.state;
  if (!st) return;
  if (app.correcting) {
    const id = app.correcting;
    if (!editableDart(id)) return;
    return send((cid) => ({ type: "correct_dart", command_id: cid, dart_id: id, segment, base_revision: st.revision, ...(position ? { position } : {}) }),
      `correct:${id}`);
  }
  const visit = st.current_visit_id;
  // F3.1a: Position nur beim Nachtrag per Board (Pad und Tastatur übergeben keine).
  return send((cid) => newCommand("record_dart", { visit_id: visit, segment, source: "MANUELL", ...(position ? { position } : {}) }, () => cid),
    "dart");
}

/* PK-18b: Korrektur per Ziehen, Lupe und Pfeiltasten. Die Logik steckt in correction.js (rein);
   hier stehen nur DOM-Anbindung und das Senden. Während des Ziehens ändern sich nur Attribute
   (Marker-transform, Lupen-viewBox), gesammelt höchstens einmal je Animationsframe; das SVG wird
   nicht neu aufgebaut. Gesendet wird erst beim Loslassen bzw. mit Enter. */

const pointOf = (d) => (d.corrected ? d.corrected_position : d.position);
const samePoint = (a, b) => Array.isArray(a) && Array.isArray(b) && a[0] === b[0] && a[1] === b[1];

function correctionAllowed() {
  const st = app.state;
  if (!st || st.mode === "PAUSE" || st.status === "ABGEBROCHEN") return false;
  if (st.status === "BEENDET") return Boolean(app.vm?.presentation.can_correct_finished);
  return st.phase !== "FINAL";
}

function visitDart(id) {
  return (app.vm?.visit.darts || []).find((d) => d.dart_id === id && !d.removed) || null;
}

function editableDart(id) {
  const dart = id ? visitDart(id) : null;
  return !!(correctionAllowed() && dart
    && (app.state.status === "BEENDET" || dart.visit_id === app.state.current_visit_id));
}

function grabbableMarkers() {
  return (app.vm?.visit.darts || [])
    .filter((d) => !d.removed && Array.isArray(pointOf(d)) && editableDart(d.dart_id))
    .map((d) => ({ dartId: d.dart_id, point: [pointOf(d)[0], pointOf(d)[1]] }));
}

function boardSvg() { return $("board-host").querySelector("svg"); }

function findMarker(dartId) {
  const layer = boardSvg()?.querySelector('[data-layer="markers"]');
  return layer ? [...layer.querySelectorAll("[data-dart-id]")].find((m) => m.dataset.dartId === dartId) || null : null;
}

function dispatchCorrection(event) {
  const result = step(app.gesture, event);
  app.gesture = result.state;
  applyEffect(result.effect);
  return result;
}

function applyEffect(effect) {
  switch (effect.kind) {
    case "select":
      selectDart(effect.dartId);
      break;
    case "deselect":
      app.correcting = null;
      app.inputGen++;
      render();
      break;
    case "preview":
      app.preview = { ...effect, pending: false };
      scheduleFlush();
      break;
    case "cancel":
      app.preview = null;
      clearPreviewDom();
      break;
    case "commit":
      commitCorrection(effect);
      break;
    default:
  }
}

function commitCorrection(effect) {
  if (!editableDart(effect.dartId)) { app.preview = null; clearPreviewDom(); return; }
  if (app.preview) app.preview.pending = true;  // Vorschau bleibt bis zur Antwort, damit nichts zurückspringt
  app.correcting = effect.dartId;
  app.manualAdd = null;
  app.inputGen++;
  app.inputVisit = app.state.current_visit_id;
  const mine = app.preview;
  const dart = visitDart(effect.dartId);
  announce(`${dart ? `Dart ${dart.slot}` : "Dart"}: ${describeSegment(effect.segment)} gesendet.`);
  const done = submitSegment(effect.segment, effect.position);
  // Nur die eigene Vorschau aufräumen; eine inzwischen begonnene neue Geste bleibt unberührt.
  Promise.resolve(done).finally(() => {
    if (app.preview === mine) { app.preview = null; clearPreviewDom(); }
    clearBusyNotice();
  });
}

function announce(text) {
  const node = $("correction-announce");
  if (node && node.textContent !== text) node.textContent = text;  // Bildschirmleser nur bei Segmentwechsel und Bestätigung
}

// Läuft noch eine Korrektur (Senden oder Antwort), wird eine neue Geste sichtbar abgelehnt statt still verworfen.
function correctionBusy() {
  return !!app.preview?.pending || [...app.inflight].some((key) => String(key).startsWith("correct:"));
}

const BUSY_TEXT = "Die vorige Korrektur wird noch gespeichert. Bitte kurz warten.";

function rejectBusy() {
  show($("notice"), BUSY_TEXT);
}

// Die Wartemeldung verschwindet, sobald die Korrektur abgeschlossen ist (andere Meldungen bleiben).
function clearBusyNotice() {
  const notice = $("notice");
  if (notice && notice.textContent === BUSY_TEXT && !correctionBusy()) show(notice, "");
}

function scheduleFlush() {
  if (app.flushQueued) return;
  app.flushQueued = true;
  const run = () => { app.flushQueued = false; flushPreview(); };
  if (typeof requestAnimationFrame === "function") requestAnimationFrame(run); else run();
}

function readoutText(p) {
  const dart = visitDart(p.dartId);
  const name = dart ? `Dart ${dart.slot}` : "Dart";
  if (p.via === "key") {
    return `${name}: ${p.text}, x ${p.position[0].toFixed(1)} mm, y ${p.position[1].toFixed(1)} mm. Enter bestätigt, Escape bricht ab.`;
  }
  return p.outside ? `${name}: außerhalb des Boards, Loslassen bricht ab.` : `${name}: ${p.text}. Loslassen bestätigt, Escape bricht ab.`;
}

function outlineMarkup(svg, segment, origin) {
  const parts = [];
  for (const node of svg.querySelectorAll(`[data-field="${segment}"]`)) {
    const d = node.getAttribute("d");
    const r = node.getAttribute("r");
    if (d) parts.push(`<path class="target-outline" d="${escapeHTML(d)}"/>`);
    else if (r) parts.push(`<circle class="target-outline" r="${escapeHTML(r)}"/>`);
  }
  parts.push(`<circle class="origin-ghost" cx="${origin[0]}" cy="${-origin[1]}" r="2.2"/>`);
  return parts.join("");
}

function clearPreviewDom() {
  const svg = boardSvg();
  const loupe = $("loupe");
  if (svg) {
    for (const marker of svg.querySelectorAll("[data-dart-id]")) marker.removeAttribute("transform");
    svg.querySelector('[data-layer="selection"]')?.replaceChildren();
    svg.classList.toggle("dragging", false);
  }
  if (loupe) loupe.hidden = true;
  show($("correction-readout"), "");
  app.shown = null;
}

function flushPreview() {
  const p = app.preview;
  if (!p) return;
  const svg = boardSvg();
  const loupe = $("loupe");
  if (!svg || !loupe) return;
  const shown = app.shown && app.shown.dartId === p.dartId ? app.shown
    : (app.shown = { dartId: p.dartId, marker: null, corner: null, segment: null, readout: null, announced: null });
  if (!shown.marker || !shown.marker.isConnected) shown.marker = findMarker(p.dartId);
  const [dx, dy] = moveOffset(p.origin, p.position);
  shown.marker?.setAttribute("transform", `translate(${dx} ${dy})`);
  if (p.via === "pointer") svg.classList.toggle("dragging", true);
  loupe.hidden = false;
  loupe.querySelector("svg").setAttribute("viewBox", loupeViewBox(p.position));
  const corner = pickLoupeCorner(shown.corner, p.position);
  if (corner !== shown.corner) { shown.corner = corner; loupe.dataset.corner = corner; }
  if (p.segment !== shown.segment) {
    shown.segment = p.segment;
    loupe.querySelector(".loupe-label").textContent = p.segment;
    const layer = svg.querySelector('[data-layer="selection"]');
    layer.replaceChildren();
    layer.insertAdjacentHTML("beforeend", outlineMarkup(svg, p.segment, p.origin));
  }
  const text = readoutText(p);
  if (text !== shown.readout) { shown.readout = text; show($("correction-readout"), text); }
  if (p.segment !== shown.announced) {
    shown.announced = p.segment;
    const dart = visitDart(p.dartId);
    announce(`${dart ? `Dart ${dart.slot}` : "Dart"}: ${p.text}`);
  }
}

/* Nach jedem render(): Auswahl in den Automaten spiegeln und eine laufende Vorschau auf die neuen Marker legen. */
function reconcileCorrection() {
  const g = app.gesture;
  if (sequenceRunning(g)) {
    if (!editableDart(g.dartId)) { finishSequence("cancel"); dispatchCorrection({ type: "cancel" }); }
  } else {
    const id = app.correcting;
    const dart = id && editableDart(id) ? visitDart(id) : null;
    if (dart) {
      const point = pointOf(dart);
      const origin = Array.isArray(point) ? [point[0], point[1]] : null;
      const sel = g.selection;
      if (!sel || sel.dartId !== id || (origin ? !samePoint(sel.origin, origin) : sel.origin !== null)) {
        dispatchCorrection({ type: "select", dartId: id, origin });
      }
    } else if (g.selection || g.mode !== "idle") {
      dispatchCorrection({ type: "deselect" });
    }
  }
  const p = app.preview;
  if (p?.pending) {
    const now = visitDart(p.dartId);
    if (!now || !samePoint(pointOf(now), p.origin)) app.preview = null;  // Server hat die neue Position geliefert
  }
  if (app.preview) { app.shown = null; flushPreview(); } else if (app.shown) clearPreviewDom();
}

function viewBoxWidth(svg) { return Number(String(svg.getAttribute("viewBox")).trim().split(/[\s,]+/)[2]) || 480; }

function boardMm(ev, ctx) {
  const p = clickToBoard(ev.clientX, ev.clientY, ctx.rect, ctx.viewBox);
  return [p.x_mm, p.y_mm];
}

/* Zeigerfolge. Bei pointerdown wird einmal festgelegt, wem sie gehört (app.seq): der Geste (Marker in Greifweite) oder dem
   alten Klickweg. Ein click, das zu einer Gestenfolge gehört, wird immer verworfen, egal ob und wohin der Browser es liefert.
   Jedes Ende (pointerup, pointercancel, lostpointercapture, Escape-Folge, blur, Sichtbarkeit, Maus ohne Taste, Besuchs-
   oder Dartwechsel) läuft durch finishSequence: danach ist pointerCtx null und der Automat wieder in idle/selected. */

function freshRect(ctx) {
  const rect = ctx.svg.getBoundingClientRect();  // je Ereignis neu: Layoutänderungen über dem Board bleiben ohne Wirkung
  if (rect.width && rect.height) ctx.rect = rect;  // abgelöst oder ausgeblendet: altes Rechteck behalten
  return ctx.rect;
}

// Scroll/Größenänderung ohne Zeigerbewegung: Marker bleibt unter dem Zeiger.
function redispatchMove() {
  const ctx = app.pointerCtx;
  if (!ctx) return;
  freshRect(ctx);
  const [clientX, clientY] = ctx.last;
  dispatchCorrection({ type: "move", pointerId: ctx.pointerId, client: [clientX, clientY], mm: boardMm({ clientX, clientY }, ctx) });
}

const onWindowBlur = () => finishSequence("cancel");
const onVisibility = () => { if (document.hidden) finishSequence("cancel"); };

function watchGesture(on) {
  const method = on ? "addEventListener" : "removeEventListener";
  window[method]("scroll", redispatchMove, true);
  window[method]("resize", redispatchMove);
  window[method]("blur", onWindowBlur);
  document[method]("visibilitychange", onVisibility);
}

// Der einzige Ausgang einer Zeigerfolge. kind "up" mit dem pointerup-Ereignis, alles andere ist Abbruch.
function finishSequence(kind, ev) {
  const ctx = app.pointerCtx;
  if (!ctx) return;
  app.pointerCtx = null;
  watchGesture(false);
  try { ctx.svg.releasePointerCapture(ctx.pointerId); } catch { /* schon frei */ }
  if (kind === "up") {
    const client = [ev.clientX, ev.clientY];
    // Der zweite Druck eines Doppelklicks wählt nicht aus und korrigiert nicht (der erste Klick hat bereits gewirkt).
    const doubled = app.seq?.dbl && app.gesture.mode === "pressed";
    freshRect(ctx);
    const mm = boardMm(ev, ctx);
    // Letzte Zeigerposition mit frischem Rechteck: die Korrektur gilt dem Punkt unter dem Zeiger, auch nach einer Layoutverschiebung.
    if (!doubled) dispatchCorrection({ type: "move", pointerId: ctx.pointerId, client, mm });
    const result = dispatchCorrection(doubled ? { type: "cancel_pointer", pointerId: ctx.pointerId }
      : { type: "up", pointerId: ctx.pointerId, client, mm });
    if (result.effect.kind === "tap_outside") correctAt(ev.clientX, ev.clientY);  // alter Klickweg, ohne auf ein click zu warten
  } else {
    dispatchCorrection({ type: "cancel_pointer", pointerId: ctx.pointerId });
  }
  if (sequenceRunning(app.gesture)) dispatchCorrection({ type: "cancel" });  // Sicherung der Invariante
}

function onPointerDown(ev) {
  if (!ev.isPrimary || (ev.pointerType === "mouse" && ev.button !== 0)) return;
  finishSequence("cancel");  // nie beendete Folge (verlorenes Ereignis): hier heilen, nicht hängen bleiben
  dispatchCorrection({ type: "abandon" });  // eine Pfeilverschiebung endet, sobald auf das Board gezeigt wird
  const svg = ev.currentTarget;
  const ctx = { svg, rect: svg.getBoundingClientRect(), viewBox: svg.getAttribute("viewBox"), pointerId: ev.pointerId, last: [ev.clientX, ev.clientY] };
  const mm = boardMm(ev, ctx);
  const hit = grabTarget(grabbableMarkers(), mm, Math.min(ctx.rect.width, ctx.rect.height) / viewBoxWidth(svg));
  if (!hit || correctionBusy()) {
    if (hit) rejectBusy();
    app.seq = startSequence(ev.pointerId, OWNER_CLICK);  // alter Klickweg
    return;
  }
  app.seq = startSequence(ev.pointerId, OWNER_GESTURE);
  const origin = pointOf(visitDart(hit.dartId));
  app.pointerCtx = ctx;
  watchGesture(true);
  try { svg.setPointerCapture(ev.pointerId); } catch { /* ohne Capture weiter */ }
  dispatchCorrection({ type: "down", pointerId: ev.pointerId, pointerType: ev.pointerType || "mouse", dartId: hit.dartId,
    origin: [origin[0], origin[1]], client: [ev.clientX, ev.clientY], mm, distance: hit.distance });
}

function onPointerMove(ev) {
  const ctx = app.pointerCtx;
  if (!ctx || ev.pointerId !== ctx.pointerId) return;
  if (ev.pointerType === "mouse" && ev.buttons === 0) { finishSequence("cancel"); return; }  // Taste unbemerkt losgelassen
  freshRect(ctx);
  ctx.last = [ev.clientX, ev.clientY];
  dispatchCorrection({ type: "move", pointerId: ev.pointerId, client: ctx.last, mm: boardMm(ev, ctx) });
}

function endPointer(ev, kind) {
  const ctx = app.pointerCtx;
  if (!ctx || ev.pointerId !== ctx.pointerId) return;
  finishSequence(kind, ev);
}

// Korrektur der gewählten Dart auf einen Boardpunkt (alter Klickweg), aus click oder aus dem pointerup eines Tippens.
function correctAt(clientX, clientY) {
  const svg = boardSvg();
  if (!svg || (!app.correcting && app.manualAdd === null) || !correctionAllowed()) return;
  const p = clickToBoard(clientX, clientY, svg.getBoundingClientRect(), svg.getAttribute("viewBox"));
  const segment = segmentAt(p.x_mm, p.y_mm);
  if (segment) Promise.resolve(submitSegment(segment, [p.x_mm, p.y_mm])).finally(clearBusyNotice);
}

// click: nur verarbeiten, wenn er nicht zu einer Gestenfolge gehört (oder gar keine Zeigerfolge vorausging).
function ownClick(ev) {
  const result = claimClick(app.seq, ev.detail);
  app.seq = result.seq;
  return result.process;
}

// Enter gehört nur dann der Korrektur, wenn der Fokus auf Board, Marker oder nirgends liegt.
function enterTargetOk(target) {
  if (!target || target === document.body || target === document.documentElement) return true;
  return !!(target.closest && target.closest("#board-host"));
}

function onKeyDown(ev) {
  if (!$("stopped").hidden || ev.ctrlKey || ev.altKey || ev.metaKey) return;
  if (!app.pointerCtx) app.seq = null;  // Tastaturbedienung: ein folgendes click gehört keiner Zeigerfolge mehr
  const target = ev.target;
  const tag = target && target.tagName ? String(target.tagName).toLowerCase() : "";
  if (tag === "input" || tag === "select" || tag === "textarea" || (target && target.isContentEditable)) return;
  if ($("confirm").open || $("reference-confirm").open || document.querySelectorAll("dialog[open]").length) return;
  if (ev.key === "Enter" && !enterTargetOk(target)) return;
  const wantsCorrection = ev.key.startsWith("Arrow") || (ev.key === "Enter" && app.gesture.mode === "adjusting");
  if (wantsCorrection && app.gesture.selection && correctionBusy()) {
    rejectBusy();
    ev.preventDefault();
    ev.stopPropagation();
    return;
  }
  const result = dispatchCorrection({ type: "key", key: ev.key, shift: ev.shiftKey });
  if (result.handled) { ev.preventDefault(); ev.stopPropagation(); return; }
  if (keyEntryAllowed(ev)) {
    if (/^[0-9]$/.test(ev.key) && Date.now() < app.keySwallowUntil) {
      app.keySwallowUntil = Date.now() + KEY_ENTRY_WAIT_MS;
      ev.preventDefault();
      ev.stopPropagation();
      return;
    }
    const r = keyEntry({ ...app.keys, multiplier: app.multiplier }, ev.key, Date.now(), ev);
    if (r.action.type !== "none") { ev.preventDefault(); ev.stopPropagation(); }
    applyKeyEntry(r);
  }
}

/* F3.8a: Tastatureingabe endet in denselben Funktionen wie die Knöpfe (submitSegment, Multiplikator).
   Vorrang haben Spielende, laufende Korrekturgeste und laufende Korrektur. */
function keyEntryAllowed(ev) {
  if (ev.repeat || !app.state) return false;
  if (app.vm?.presentation.bull_off && (app.state.status === "BEENDET"
    || (!app.vm.visit.slots[0].empty && !app.correcting))) return false;
  if (["BEENDET", "ABGEBROCHEN"].includes(app.state.status) && !(app.correcting && correctionAllowed())) return false;
  if (app.gesture.mode !== "idle" && app.gesture.mode !== "selected") return false;
  return !correctionBusy();
}

function clearKeyTimer() {
  if (app.keyTimer !== null) { clearTimeout(app.keyTimer); app.keyTimer = null; }
}

function runKeyAction(action) {
  for (let a = action; a; a = a.then) {
    if (a.type === "multiplier") {
      app.multiplier = a.value;
      app.inputGen++;
      if (app.multiplier !== 1 && app.state) app.inputVisit = app.state.current_visit_id;
    } else if (a.type === "submit") {
      if (!app.correcting && app.inflight.has("dart")) { show($("notice"), "Vorige Eingabe wird noch gespeichert. Bitte erneut eingeben."); continue; }
      submitSegment(a.segment);
    } else if (a.type === "reject") {
      show($("notice"), "Triple Bull gibt es nicht.");
    }
  }
}

function applyKeyEntry(r) {
  clearKeyTimer();
  app.keys = r.state;
  runKeyAction(r.action);
  if (app.keys.digit !== null) {
    app.keyTimer = setTimeout(() => {
      app.keyTimer = null;
      if (!keyEntryAllowed({})) { app.keys = keyEntryInit(); render(); return; }
      const t = keyEntryTimeout({ ...app.keys, multiplier: app.multiplier }, Date.now());
      app.keys = t.state;
      runKeyAction(t.action);
      render();
    }, KEY_ENTRY_WAIT_MS);
  }
  render();
}

function renderDiagnostics() {
  const node = $("diagnostic-json");
  if (node) node.textContent = JSON.stringify({ match: app.state, live: app.live, exports: app.exports }, null, 2);
  renderCameras();
  renderCalibration();
}

let standbyCalibrationLive = null;
let calibrationPoll, calibrationReading = false, calibrationPollVersion = 0;
let calibrationSubmitting = false, calibrationError = "", calibrationIntent = null;

function calibrationLive() {
  return app.matchId ? app.live : standbyCalibrationLive;
}

const diagnosticCapturePath = "/api/settings/diagnostic-captures";

function setupDiagnosticCaptures() {
  const panel = $("camera-status");
  const input = $("diagnostic-captures");
  const hint = $("diagnostic-captures-hint");
  let settings = null;
  let pending = false;

  async function update(method, body) {
    if (pending) return;
    pending = true;
    input.disabled = true;
    let error = "";
    try {
      const result = await api(method, diagnosticCapturePath, body);
      if (result.code !== 200 || !result.data) throw new Error();
      settings = result.data;
    } catch {
      if (method === "PUT") {
        error = "Speichern konnte nicht bestätigt werden.";
        try {
          const current = await api("GET", diagnosticCapturePath);
          settings = current.code === 200 ? current.data : null;
        } catch { settings = null; }
      } else {
        settings = null;
        error = "Einstellung konnte nicht geladen werden.";
      }
    } finally {
      pending = false;
      const view = diagnosticCaptureView(settings);
      input.checked = view.checked;
      input.disabled = view.disabled;
      hint.textContent = error || view.hint;
    }
  }

  panel.addEventListener("toggle", () => {
    if (panel.open) update("GET");
    pollStandbyCalibration();
  });
  input.addEventListener("change", () => update("PUT", { diagnostic_captures: input.checked }));
}

function renderCalibration() {
  const live = calibrationLive();
  const active = calibrationView(live);
  $("calibration-overall").textContent = active.summary;
  const quality = calibrationQuality(live);
  const label = { neutral: live ? "Inaktiv" : "Unbekannt", ok: "Gut", warn: "Prüfen", bad: "Handlungsbedarf" };
  systemStatus("calibration", label[quality.tone], quality.tone);
  $("calibration-quality").textContent = quality.summary;
  $("calibration-quality").dataset.tone = quality.tone;
  show($("calibration-action"), quality.action);
  $("calibration-list").replaceChildren(...active.rows.map((text) => el("li", "", text)));
  const { blocked, message, rows, activateDir, previousDir } = calibrationJobView(live);
  const status = $("calibration-job-status");
  const text = calibrationError || message;
  if (status.textContent !== text) show(status, text);
  $("calibration-job-list").replaceChildren(...rows.map((row) => el("li", "", row)));
  show($("calibration-blocked"), live?.calibration_job?.state === "running" && !live.attached_match
    && live.standby ? "" : blocked);
  const previous = previousDir || (activateDir && live?.calibration?.dir);
  show($("calibration-previous"), previous ? `Bisheriger Ordner: ${previous}` : "");
  const disabled = Boolean(blocked) || calibrationSubmitting;
  $("calibration-capture").disabled = disabled;
  $("calibration-activate").hidden = !activateDir;
  $("calibration-activate").disabled = disabled || !activateDir;
  show($("calibration-rollback"), previousDir ? `Zurück zu ${previousDir}` : "");
  $("calibration-rollback").disabled = disabled || !previousDir;
}

async function pollStandbyCalibration() {
  clearTimeout(calibrationPoll);
  const open = () => $("system-dialog").open;
  const needed = () => !app.matchId && $("stopped").hidden && (open() || !$("overview").hidden);
  if (!needed() || calibrationReading) return;
  calibrationReading = true;
  const version = calibrationPollVersion;
  try {
    const result = await api("GET", "/api/live");
    if (version === calibrationPollVersion && !calibrationSubmitting) {
      standbyCalibrationLive = result.code === 200 ? result.data : null;
    }
  } catch {
    if (version === calibrationPollVersion && !calibrationSubmitting) standbyCalibrationLive = null;
  } finally {
    calibrationReading = false;
  }
  if (needed()) {
    renderCalibration();
    renderCameras();
    calibrationPoll = setTimeout(pollStandbyCalibration, open() ? 750 : 5000);
  }
}

function moveCalibrationPanel() {
  const container = $(app.matchId ? "game-details" : "calibration-home");
  for (const id of ["camera-status", "calibration-status"]) {
    const panel = $(id);
    if (panel.parentElement && panel.parentElement !== container) {
      container.insertBefore(panel, app.matchId ? $("end-test").parentElement : null);
    }
  }
  calibrationPollVersion++;
  standbyCalibrationLive = null;
  calibrationError = "";
  renderCameras();
  renderCalibration();
  pollStandbyCalibration();
}

function updateGameNavigation() {
  const match = Boolean(app.matchId);
  const settings = $("header-settings");
  if (match) $("menu-settings").append(settings);
  else $("header-menu").before(settings);
  $("game-menu-actions").hidden = !match;
  closeService();
  delete $("game-details").dataset.testMode;
  $("service-close").hidden = false;
  toggleTurnDetails(false);
}

function closeService() {
  $("game-details").hidden = true;
  $("service-open").setAttribute("aria-expanded", "false");
  for (const id of ["confirm-panel", "diagnostics", "camera-status", "calibration-status", "calibration-explanation"]) {
    $(id).open = false;
  }
}

function setupCalibration() {
  const dialog = $("calibration-confirm");
  $("calibration-status").addEventListener("toggle", pollStandbyCalibration);
  for (const [id, field] of [["capture", null], ["activate", "activateDir"], ["rollback", "previousDir"]]) {
    $("calibration-" + id).addEventListener("click", () => {
      const view = calibrationJobView(calibrationLive());
      const dir = field ? view[field] : null;
      if (view.blocked || calibrationSubmitting || (field && !dir)) return;
      calibrationIntent = { field, dir };
      $("calibration-question").textContent = field
        ? `Kalibrierung aus „${dir}“ aktivieren?`
        : "Board leer, Lichtring an?";
      dialog.showModal();
    });
  }
  $("calibration-confirm-no").addEventListener("click", () => dialog.close());
  $("calibration-confirm-yes").addEventListener("click", async () => {
    if (!dialog.open || !calibrationIntent) return;
    const { field, dir } = calibrationIntent;
    dialog.close();
    const view = calibrationJobView(calibrationLive());
    if (view.blocked || calibrationSubmitting || (field && dir !== view[field])) return;
    calibrationSubmitting = true;
    calibrationError = "";
    calibrationPollVersion++;
    renderCalibration();
    try {
      const result = await api("POST", field ? "/api/calibration/activate" : "/api/calibration/capture",
        field ? { dir } : { confirm_board_empty: true });
      if (result.code === 202) {
        if (!app.matchId && standbyCalibrationLive) {
          standbyCalibrationLive = { ...standbyCalibrationLive, calibration_job: result.data };
        }
      } else {
        calibrationError = result.data?.detail || "Kalibrierauftrag konnte nicht gestartet werden.";
      }
    } catch {
      calibrationError = "Keine Antwort auf den Kalibrierauftrag. Der Status wird neu geladen.";
    } finally {
      calibrationSubmitting = false;
      renderCalibration();
      pollStandbyCalibration();
    }
  });
}

let cameraSeen = {};
function renderCameras() {
  const list = $("camera-list");
  const overall = $("camera-overall");
  if (!list || !overall) return;
  const now = Date.now();
  const live = calibrationLive();
  cameraSeen = trackCameras(cameraSeen, live, now);
  overall.textContent = cameraOverall(live);
  $("camera-process-list").replaceChildren(...cameraProcessRows(live).map((text) => el("li", "", text)));
  const rows = cameraRows(live, cameraSeen, now);
  const ready = rows.length > 0 && rows.every((row) => row.ok);
  systemStatus("camera", !live ? "Unbekannt" : !live.enabled ? "Inaktiv"
    : ready ? "Bereit" : rows.length ? "Prüfen" : "Warten",
    !live?.enabled ? "neutral" : ready ? "ok" : "warn");
  list.replaceChildren(...rows.map((row) => {
    const item = document.createElement("li");
    item.dataset.camera = row.id;
    item.dataset.ok = row.ok ? "1" : "0";
    item.textContent = `${row.id}: ${row.text} · ${row.fps} FPS · ${row.since} · Aussetzer ${row.dropouts}`;
    return item;
  }));
}

function selectDart(id) {
  app.correcting = id;
  app.manualAdd = null;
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
  const arcade = svg.querySelector('[data-layer="arcade"]');
  arcade.replaceChildren();
  arcade.insertAdjacentHTML("beforeend", arcadeBoardMarkup(app.vm.presentation.arcade));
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
    return `<g class="game-marker ${d.uncertain ? "uncertain" : "certain"} ${d.dart_id === app.correcting ? "selected" : ""} ${d.voided ? "voided" : ""}" data-dart-id="${escapeHTML(d.dart_id)}" role="button" tabindex="0" aria-describedby="board-hint" aria-label="Dart ${d.slot}, ${d.voided ? "nicht gewertet, " : ""}${d.source === "MANUELL" ? "manuell ergänzt" : d.uncertain ? "UNSICHER" : "SICHER"}">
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
  const focused = document.activeElement;
  const focusId = focused && focused.classList && focused.classList.contains("game-marker") ? focused.dataset.dartId : undefined;  // nur ein tatsächlich fokussierter Marker wird wiederhergestellt
  layer.replaceChildren();
  layer.insertAdjacentHTML("beforeend", markup + rawOnly);
  for (const marker of layer.querySelectorAll("[data-dart-id]")) {
    marker.addEventListener("click", (ev) => { ev.stopPropagation(); if (ownClick(ev)) selectDart(marker.dataset.dartId); });
    marker.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        const id = marker.dataset.dartId;
        selectDart(id);
        findMarker(id)?.focus({ preventScroll: true });  // render() hat die Marker ersetzt; Fokus für die Pfeiltasten behalten
      }
    });
  }
  if (focusId) findMarker(focusId)?.focus({ preventScroll: true });  // nie scrollen: render() läuft auch bei jedem Live-Update
  // touch-action: none nur, solange es ziehbare Marker gibt; sonst scrollt das Board normal mit.
  const draggable = grabbableMarkers().length > 0;
  svg.classList.toggle("has-markers", draggable);
  $("board-hint").textContent = app.manualAdd !== null ? `${manualAddHint(app.manualAdd)}. Escape bricht ab.`
    : app.correcting ? "Treffer ziehen oder auf das gewünschte Feld klicken."
    : app.vm.presentation.bull_off ? "Treffer ziehen oder Dart 1 auswählen und auf das Board klicken."
    : "Treffer ziehen oder Dart 1–3 auswählen und auf das Board klicken.";
  reconcileCorrection();
}

function returnToStart(finishedMatchId = null) {
  watchFinishedExport(finishedMatchId);
  clearTimeout(app.timer);
  clearKeyTimer();
  finishSequence("cancel");
  app.gesture = createCorrection();
  app.preview = null;
  app.keys = keyEntryInit();
  app.multiplier = 1;
  app.inputGen++;
  syncReferenceSnapshot(null);
  const socket = app.socket;
  app.socket = null;
  if (socket) socket.close();
  caller.reset();
  app.state = null;
  app.manualAdd = null;
  app.previousState = null;
  app.stats = null;
  app.statsRevision = null;
  app.vm = null;
  app.live = null;
  app.matchId = null;
  tournamentsUI.matchChanged(null);
  app.avatarsMatch = null;
  watchExports(null);
  app.correcting = null;
  app.inputVisit = null;
  history.replaceState(null, "", location.pathname || "/");
  $("game").hidden = true;
  $("start").hidden = true;
  $("overview").hidden = false;
  $("play-title").parentElement.after($("resume"));
  moveCalibrationPanel();
  updateGameNavigation();
  $("go-home").hidden = true;
  setConn(true, "Bereit");
  refreshStartProfiles();
  loadResumable();
  window.scrollTo(0, 0);
}

function buildPad() {
  $("board-host").insertAdjacentHTML("beforeend", boardMarkup({ arcadeOverlay: true }));
  const board = $("board-host").querySelector("svg");
  $("board-host").insertAdjacentHTML("beforeend",
    '<div id="loupe" class="loupe" data-corner="tl" aria-hidden="true" hidden>'
    + '<svg viewBox="-15 -15 30 30" preserveAspectRatio="xMidYMid slice"><use href="#board-svg-art"/></svg>'
    + '<span class="loupe-label"></span></div>');
  if (board) {
    board.addEventListener("pointerdown", onPointerDown);
    board.addEventListener("pointermove", onPointerMove);
    board.addEventListener("pointerup", (ev) => endPointer(ev, "up"));
    board.addEventListener("pointercancel", (ev) => endPointer(ev, "cancel"));
    board.addEventListener("lostpointercapture", (ev) => endPointer(ev, "cancel"));
    board.addEventListener("mousedown", (ev) => { if (app.seq && ev.detail >= 2) app.seq.dbl = true; });  // zweiter Druck eines Doppelklicks
    board.addEventListener("click", (ev) => { if (ownClick(ev)) correctAt(ev.clientX, ev.clientY); });
  }
  $("remove-dart").addEventListener("click", () => editDart("remove_dart", app.correcting));
  $("reset-correction").addEventListener("click", () => editDart("reset_dart_correction", app.correcting));
  $("new-501").addEventListener("click", () => {
    returnToStart(app.matchId);
    openSetup();
  });
  $("go-home").addEventListener("click", () => {
    if (app.matchId) returnToStart();
  });
  $("end-test").addEventListener("click", async () => {
    if (!app.state) return;
    const id = app.matchId;
    if (!["BEENDET", "ABGEBROCHEN"].includes(app.state.status)) {
      const accepted = await send((cid) => newCommand("abort", {}, () => cid), "abort");
      if (!accepted) return;
    }
    try {
      const result = await api("POST", `/api/matches/${encodeURIComponent(id)}/end-test`, {});
      if (result.code !== 200) { show($("notice"), "Testende konnte nicht bestätigt werden."); return; }
      const standby = result.data?.live?.standby ? " Kameras im Standby." : "";
      returnToStart(id);
      openSetup();
      show($("start-msg"), `Test beendet. Spieldaten sind lokal gespeichert.${standby}`);
    } catch { show($("notice"), "Testende konnte nicht bestätigt werden."); }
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
    send((cid) => newCommand("manual_next", { visit_id: visit }, () => cid), "next", st.presentation?.bull_off ? 0 : 500);
  });
  $("bull-off-apply").addEventListener("click", async () => {
    const state = app.state;
    if (!state?.presentation?.bull_off?.order.length || app.inflight.size) return;
    app.inflight.add("apply-bull-off");
    render();
    show($("notice"), "");
    try {
      const message = await profilesUI.applyCameraBullOff(state);
      if (app.matchId === state.match_id) show($("notice"), message);
    } catch { show($("notice"), "Spielstart konnte nicht bestätigt werden. Bitte erneut versuchen."); }
    finally {
      app.inflight.delete("apply-bull-off");
      render();
    }
  });
  $("bull-off-live-cancel").addEventListener("click", async () => {
    const state = app.state;
    if (!state?.presentation?.bull_off || app.inflight.size) return;
    const ended = state.status === "BEENDET" || state.status === "ABGEBROCHEN";
    if (!ended && !await send((cid) => newCommand("abort", {}, () => cid), "abort")) return;
    if (app.matchId !== state.match_id) return;
    await profilesUI.restoreCameraSetup(state.match_id);
    returnToStart(state.match_id);
    openSetup();
  });
  $("pause").addEventListener("click", () => {
    const mode = app.vm && app.vm.mode === "PAUSE" ? "AUTOMATIK_FREI" : "PAUSE";
    send((cid) => newCommand("set_mode", { mode }, () => cid), "mode");
  });
  const dlg = $("confirm");
  const menu = $("menu-dialog");
  $("abort").addEventListener("click", () => {
    menu.close();
    dlg.returnValue = "";
    dlg.showModal();
    $("confirm-no").focus();
  });
  dlg.addEventListener("close", () => {
    const abort = $("abort");
    if (dlg.returnValue !== "abort" && !abort.disabled) {
      menu.showModal();
      abort.focus();
    } else {
      $("header-menu").focus();
    }
  });
  $("confirm-no").addEventListener("click", () => dlg.close());
  $("confirm-yes").addEventListener("click", () => {
    dlg.close("abort");
    send((cid) => newCommand("abort", {}, () => cid), "abort");
  });
  const referenceDialog = $("reference-confirm");
  $("reference-recapture").addEventListener("click", () => {
    if ($("reference-recapture").disabled) return;
    const live = app.live;
    const local = boundReferenceRequest(app.referenceActive, live);
    app.referenceContext = { matchId: app.matchId, revision: app.state.revision,
      referenceContextId: live.reference_context_id,
      referenceResult: currentReferenceResult(local, remoteReference(live)) };
    referenceDialog.showModal();
    $("reference-no").focus();
  });
  $("reference-no").addEventListener("click", () => referenceDialog.close());
  referenceDialog.addEventListener("close", () => $("reference-recapture").focus());
  $("reference-yes").addEventListener("click", async () => {
    if (!referenceDialog.open || boundReferenceRequest(app.referenceActive, app.live)?.result?.state === "checking") return;
    const context = app.referenceContext;
    referenceDialog.close();
    const staleContext = context && context.referenceContextId !== app.live?.reference_context_id;
    if (!context || staleContext || context.matchId !== app.matchId || context.revision !== app.state?.revision
        || $("reference-recapture").disabled) {
      const result = staleContext ? null : context?.referenceResult;
      app.referenceNotice = {
        contextId: app.live?.reference_context_id, requestId: result?.request_id, state: result?.state,
        message: staleContext ? "Ansicht veraltet – bitte Leerbild erneut bestätigen."
          : "Spielstand oder Live-Status geändert. Leerbildaufnahme erneut öffnen.",
      };
      renderLive();
      return;
    }
    clearReferenceTimer(app.referenceActive);
    const previous = remoteReference(app.live);
    const request = { requestId: uuid().replace(/-/g, ""), expired: false, syncPending: false,
      referenceContextId: context.referenceContextId,
      previousReferenceRequestId: previous?.request_id,
      previousReferenceRequestNumber: previous?.request_number,
      result: { state: "checking", message: "Leerbildaufnahme angefordert. Keine Darts werfen." } };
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
        { confirmed: true, base_revision: context.revision, request_id: request.requestId,
          reference_context_id: context.referenceContextId });
      if (!retainedReference(request)) return;
      if (response.code === 202) {
        receiveReferenceResult(request, response.data);
      } else {
        receiveReferenceResult(request, { request_id: request.requestId, state: "failed", rejected: true,
          message: typeof response.data?.detail === "string"
          ? response.data.detail : "Leerbildaufnahme abgelehnt. Live-Status prüfen." });
      }
    } catch {
      if (!retainedReference(request)) return;
      unknownReferenceResult(request);
      if (!referenceTerminal(request.result)) request.result.message = `Keine Bestätigung vom Server. ${REFERENCE_UNKNOWN}`;
    } finally {
      if (retainedReference(request)) {
        renderLive();
      }
    }
  });
  $("cancel-correct").addEventListener("click", () => { app.correcting = null; app.manualAdd = null; app.inputGen++; render(); });
  document.addEventListener("keydown", onKeyDown, true);
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !$("confirm").open) {
      if (app.correcting || app.manualAdd !== null) { app.correcting = null; app.manualAdd = null; app.inputGen++; render(); }
    }
  });
}

/* Startbildschirm */

function enterMatch(id, initialState = null) {
  if (id !== app.matchId && ["BEENDET", "ABGEBROCHEN"].includes(app.state?.status)) {
    watchFinishedExport(app.matchId);
  }
  syncReferenceSnapshot(null);
  resetReferenceRequests();
  const previousSocket = app.socket;
  app.socket = null;
  previousSocket?.close();
  clearTimeout(app.timer);
  invalidateLiveStatus();
  if (id !== app.matchId) {
    app.correcting = null;
    app.manualAdd = null;
    app.inputVisit = null;
    app.multiplier = 1;
  }
  app.matchId = id;
  tournamentsUI.hide();
  tournamentsUI.matchChanged(id);
  show($("overview-msg"), "");
  moveCalibrationPanel();
  updateGameNavigation();
  caller.reset();
  app.state = null;
  app.previousState = null;
  app.stats = null;
  app.statsRevision = null;
  watchExports(id);
  history.replaceState(null, "", `?match=${encodeURIComponent(id)}`);
  if (initialState) applyState(initialState);
  loadState().catch(() => {}).then(() => { if (app.matchId === id) connect(); });
}

/* F3.8b: Anzeigeoptionen und Regelhilfe. Speicher je Gerät, jeder Zugriff geschützt; ohne Speicher gelten Standardwerte. */
const DISPLAY_KEY = "localdarts.display.v1";
function storageGet(key) { try { return localStorage.getItem(key); } catch { return null; } }
function storageSet(key, value) { try { localStorage.setItem(key, value); } catch { /* ohne Speicher: nur für diese Sitzung */ } }
let displayOptions = { ...DISPLAY_DEFAULTS };

function applyDisplay() {
  const root = document.documentElement;
  if (!root || !root.classList) return;
  const system = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const plan = displayPlan(displayOptions, system);
  for (const name of ["fs-125", "fs-150", "hc", "rm"]) root.classList.toggle(name, plan.classes.includes(name));
  $("contrast-toggle").setAttribute("aria-pressed", String(displayOptions.highContrast));
  $("opt-contrast").checked = displayOptions.highContrast;
  compactSticky = false;
}

/* F3.8c: Konfiguration laufender Spiele vom Server, je matchId einmal im Seitenspeicher; Fehler werden nicht gemerkt. */
const serverConfigs = new Map();
async function matchConfig(id) {
  if (serverConfigs.has(id)) return serverConfigs.get(id);
  try {
    const r = await api("GET", `/api/matches/${encodeURIComponent(id)}/config`);
    if (r.code === 200 && r.data && typeof r.data === "object") { serverConfigs.set(id, r.data); return r.data; }
  } catch { /* kein Netz: Hilfe zeigt alle Varianten */ }
  return undefined;
}

async function openRules() {
  $("menu-dialog").close();
  const id = app.matchId;
  const config = id ? await matchConfig(id) : readRules($("new"));
  const help = rulesHelp(config, config && profilesUI.modeFor(config.rules_version));
  $("rules-title").textContent = help.title;
  show($("rules-note"), help.note);
  const body = $("rules-body");
  body.replaceChildren();
  for (const sec of help.sections) body.append(el("h3", "", sec.heading), el("p", "", sec.text));
  body.append(el("h3", "", "Rechenbeispiel"));
  const list = el("ul");
  for (const line of help.example) list.append(el("li", "", line));
  body.append(list);
  $("rules-dialog").showModal();
}

function openDisplay() {
  $("menu-dialog").close();
  $("opt-font").value = String(displayOptions.fontPercent);
  $("opt-motion").value = displayOptions.reducedMotion === null ? "auto" : displayOptions.reducedMotion ? "on" : "off";
  syncSegments($("opt-font"));
  syncSegments($("opt-motion"));
  $("display-dialog").showModal();
}

function saveDisplay() {
  storageSet(DISPLAY_KEY, JSON.stringify(displayOptions));
  applyDisplay();
}

function changeDisplay() {
  const motion = $("opt-motion").value;
  displayOptions = parseDisplayOptions(JSON.stringify({
    fontPercent: Number($("opt-font").value), highContrast: $("opt-contrast").checked,
    reducedMotion: motion === "auto" ? null : motion === "on",
  }));
  saveDisplay();
}

function setupHelpAndDisplay() {
  displayOptions = parseDisplayOptions(storageGet(DISPLAY_KEY));
  applyDisplay();
  $("rules-open").addEventListener("click", openRules);
  $("rules-close").addEventListener("click", () => $("rules-dialog").close());
  $("display-open").addEventListener("click", openDisplay);
  $("contrast-toggle").addEventListener("click", () => {
    displayOptions.highContrast = !displayOptions.highContrast;
    saveDisplay();
  });
  $("display-close").addEventListener("click", () => $("display-dialog").close());
  caller.mount($("caller-host"));
  for (const id of ["opt-font", "opt-contrast", "opt-motion"]) $(id).addEventListener("change", changeDisplay);
  if (typeof addEventListener === "function") {
    addEventListener("resize", () => { compactSticky = false; if (app.vm) applyCompact(app.vm.players.length); });
  }
}

async function loadResumable() {
  try {
    const r = await api("GET", "/api/matches?unfinished=true");
    if (r.code !== 200) return;
    const open = r.data.matches;
    const list = $("resume-list");
    list.replaceChildren();
    for (const m of open) {
      const li = el("li");
      const b = el("button", "resume-btn", `Fortsetzen: ${m.players.join(", ")}`);
      b.type = "button";
      b.addEventListener("click", async () => {
        try {
          const rr = await api("POST", `/api/matches/${encodeURIComponent(m.match_id)}/resume`, {});
          if (rr.code === 200) {
            show($("start-msg"), "");
            enterMatch(m.match_id);
            return;
          }
          if (rr.code === 409 && rr.data?.detail === "calibration_in_progress") {
            show($("start-msg"), rr.data.message);
            show($("overview-msg"), rr.data.message);
            return;
          }
        } catch { /* Die Liste auch nach einem Transportfehler neu laden. */ }
        show($("start-msg"), "Spiel konnte nicht fortgesetzt werden.");
        show($("overview-msg"), "Spiel konnte nicht fortgesetzt werden.");
        await loadResumable();
      });
      li.append(b);
      list.append(li);
    }
    $("resume-title").textContent = open.length === 1 ? "Laufendes Spiel" : "Laufende Spiele";
    $("resume").hidden = open.length === 0;
  } catch { /* Server nicht erreichbar */ }
}

async function refreshStartProfiles() {
  await loadOverviewModes();
  await profilesUI.refreshStart();
}

function showOverview() {
  $("start").hidden = true;
  $("overview").hidden = false;
  $("go-home").hidden = true;
  $("play-title").parentElement.after($("resume"));
  pollStandbyCalibration();
  window.scrollTo(0, 0);
  $("new-game").focus();
}

async function openSetup(mode) {
  await profilesUI.refreshStart();
  $("overview").hidden = true;
  $("setup-resume").append($("resume"));
  $("start").hidden = false;
  if (mode) {
    const select = $("new").elements.rules_version;
    select.value = mode;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }
  window.scrollTo(0, 0);
  $("start").querySelector("h1").focus();
}

async function loadOverviewModes() {
  const ready = await profilesUI.loadModes();
  const list = $("overview-modes");
  if (ready && !list.childElementCount) {
    for (const mode of profilesUI.modes()) {
      const button = el("button", "", modeLabel(mode));
      button.type = "button";
      button.dataset.mode = mode.rules_version;
      button.addEventListener("click", () => openSetup(mode.rules_version));
      list.append(button);
    }
  }
  show($("overview-modes-message"), ready ? "" : "Spielmodi konnten nicht geladen werden.");
}

function systemStatus(id, text, tone) {
  const status = $("overview-" + id + "-status");
  status.dataset.tone = tone;
  status.textContent = text;
}

async function openHistory() {
  const dialog = $("history-dialog");
  const message = $("history-message");
  const list = $("history-list");
  dialog.showModal();
  list.replaceChildren();
  message.textContent = "Spiele werden geladen …";
  try {
    const { code, data } = await api("GET", "/api/matches");
    if (code !== 200) throw new Error();
    const games = data.matches.filter((match) => ["BEENDET", "ABGEBROCHEN"].includes(match.status));
    for (const match of games.reverse()) {
      const row = el("li");
      const button = el("button", "", match.players.join(" · "));
      button.type = "button";
      button.addEventListener("click", () => {
        dialog.close();
        enterMatch(match.match_id);
      });
      row.append(button, el("span", "hint", match.status === "BEENDET" ? "Beendet" : "Abgebrochen"));
      list.append(row);
    }
    message.textContent = games.length ? "" : "Noch keine abgeschlossenen Spiele.";
  } catch {
    message.textContent = "Spielverlauf konnte nicht geladen werden.";
  }
}

function setupOverview() {
  $("new-game").addEventListener("click", () => openSetup());
  $("setup-back").addEventListener("click", showOverview);
  $("overview-profiles").addEventListener("click", () => $("profiles-open").click());
  $("overview-rules").addEventListener("click", openRules);
  $("overview-display").addEventListener("click", openDisplay);
  $("overview-backups").addEventListener("click", () => $("backups-open").click());
  const system = $("system-dialog");
  for (const [button, panel, other] of [["cameras", "camera-status", "calibration-status"],
    ["calibration", "calibration-status", "camera-status"]]) {
    $("overview-" + button).addEventListener("click", () => {
      $(other).open = false;
      $(panel).open = true;
      system.showModal();
      pollStandbyCalibration();
    });
  }
  $("system-close").addEventListener("click", () => system.close());
  system.addEventListener("close", pollStandbyCalibration);
  $("history-open").addEventListener("click", openHistory);
  $("history-close").addEventListener("click", () => $("history-dialog").close());

  const menu = $("menu-dialog");
  $("header-menu").addEventListener("click", () => menu.showModal());
  $("menu-close").addEventListener("click", () => menu.close());
  $("service-open").addEventListener("click", () => {
    menu.close();
    $("game-details").hidden = false;
    $("service-open").setAttribute("aria-expanded", "true");
    $("service-title").focus();
  });
  $("service-close").addEventListener("click", () => {
    closeService();
    $("header-menu").focus();
  });
  $("turn-details-toggle").addEventListener("click", () => toggleTurnDetails($("turn-technical").hidden));
  const dialog = $("shutdown-dialog");
  for (const id of ["shutdown-open", "overview-shutdown"]) {
    $(id).addEventListener("click", () => {
      menu.close();
      show($("shutdown-error"), "");
      dialog.showModal();
    });
  }
  const yes = $("shutdown-yes");
  const no = $("shutdown-no");
  no.addEventListener("click", () => dialog.close());
  dialog.addEventListener("cancel", (event) => { if (yes.disabled) event.preventDefault(); });
  yes.addEventListener("click", async () => {
    yes.disabled = no.disabled = true;
    try {
      const { code, data } = await api("POST", "/api/shutdown", {});
      if (code !== 200 || data?.status !== "shutting_down") throw new Error();
      dialog.close();
      tournamentsUI.hide();
      for (const id of ["bar", "overview", "start", "game", "start-export-notice", "backup-warning"]) $(id).hidden = true;
      $("stopped").hidden = false;
      const socket = app.socket;
      app.socket = null;
      socket?.close();
      app.matchId = null;
      caller.reset();
      app.state = null;
      history.replaceState(null, "", location.pathname || "/");
      clearKeyTimer();
      clearTimeout(app.timer);
      clearTimeout(calibrationPoll);
      syncReferenceSnapshot(null);
      watchExports(null);
      $("stopped").querySelector("h1").focus();
    } catch {
      show($("shutdown-error"), "Das Beenden konnte nicht bestätigt werden. Bitte prüfe die Verbindung.");
    } finally {
      yes.disabled = no.disabled = false;
    }
  });
}

async function main() {
  for (const select of document.querySelectorAll("#new .opts select, #profile-form .profile-prefs select")) syncSegments(select);
  setupHelpAndDisplay();
  setupOverview();
  setupCalibration();
  setupDiagnosticCaptures();
  moveCalibrationPanel();
  buildPad();
  profilesUI.setup();
  tournamentsUI.setup();
  const tournament = new URLSearchParams(location.search).get("tournament");
  if (app.matchId) {
    $("overview").hidden = true;
    updateGameNavigation();
    profilesUI.loadModes();
    watchExports(app.matchId);
    tournamentsUI.matchChanged(app.matchId);
    try { await loadState(); } catch { setConn(false, "Keine Verbindung"); }
    connect();
  } else {
    setConn(true, "Bereit");
    refreshStartProfiles();
    loadResumable();
    if (tournament) tournamentsUI.open(tournament);
  }
}

main();
