/* U-Neu: „Leerbild neu aufnehmen“ in der Spielansicht (Request-/Kontext-IDs, Zeitgrenze, Kamerabild-Vorschau).
   Ohne DOM: Logik 1:1 aus der bisherigen Oberfläche (app.js), gleiche Server-Schnittstellen
   (POST /api/matches/{id}/reference-recapture, live.reference_recapture / reference_context_id, GET /api/live/snapshot). */

import { restartTakeout } from "../logic.js";

export const REFERENCE_LIMIT_MS = 20000; // länger als die 15 s der Bridge
export const REFERENCE_UNKNOWN = "Ergebnis unbekannt, bitte Board prüfen und bei Bedarf erneut aufnehmen";
export const SNAPSHOT_INTERVAL_MS = 2000;
export const SNAPSHOT_MAX_INTERVAL_MS = 10000;

export const referenceTerminal = (result) => result?.state === "succeeded" || result?.state === "failed";

/* Wann ist die Aufnahme Thema? Nur dann erscheint der Bereich in der Spielansicht (sonst gar nichts). */
const EVIDENCE = new Set(["leerbild_bestaetigen", "referenz_veraltet"]);

export function createReference({ api, uuid, getMatchId, getLive, getState, onChange = () => {}, timers = {
  set: (fn, ms) => setTimeout(fn, ms), clear: (id) => clearTimeout(id) } }) {
  const R = { active: null, expired: null, notice: null, context: null };

  const clearTimer = (request) => { if (request) { timers.clear(request.timer); request.timer = null; } };
  const retained = (request) => Boolean(request) && (request === R.active || request === R.expired);
  const binding = (live) => live?.attached_match === getMatchId() && Boolean(live?.reference_context_id);
  const bound = (request, live) => (binding(live) && request?.referenceContextId === live.reference_context_id ? request : null);

  function remote(live) {
    if (!binding(live)) return null;
    const result = live.reference_recapture;
    if (result?.match_id && result.match_id !== getMatchId()) return null;
    if (result?.reference_context_id && result.reference_context_id !== live.reference_context_id) return null;
    return result ?? null;
  }

  function unknown(request) {
    if (!retained(request) || referenceTerminal(request.result)) return;
    clearTimer(request);
    request.expired = true;
    request.syncPending = false;
    request.result = { state: "unknown", message: REFERENCE_UNKNOWN };
    R.expired = request;
    if (request === R.active) R.notice = null;
  }

  function receive(request, result) {
    if (!retained(request) || !result || result.request_id !== request.requestId) return;
    // Ablauf gibt die Sperre frei, nie die Identität oder ein bekanntes Endergebnis.
    if (result.state === "checking" && (request.expired || referenceTerminal(request.result))) return;
    if (result.state !== "checking" && !referenceTerminal(result)) return;
    request.result = result;
    request.requestNumber = result.request_number ?? request.requestNumber;
    request.syncPending = false;
    if (referenceTerminal(result)) {
      clearTimer(request);
      if (request === R.active && R.expired !== request) R.expired = null;
    }
    if (request === R.active) R.notice = null;
  }

  function current(local, rem) {
    if (!local) return rem;
    if (!rem?.request_id || rem.request_id === local.requestId
        || rem.request_id === local.previousReferenceRequestId || local.result.state === "checking") return local.result;
    const newer = Number.isInteger(rem.request_number)
      ? rem.request_number > (local.requestNumber ?? local.previousReferenceRequestNumber ?? 0)
      : local.result.rejected;
    return newer ? rem : local.result;
  }

  function messageFor(live, active, result) {
    if (!binding(live)) return "";
    const n = R.notice;
    if (n && (n.contextId !== live.reference_context_id || n.requestId !== result?.request_id || n.state !== result?.state)) R.notice = null;
    let message = R.notice?.message || result?.message || "";
    const previous = bound(R.expired, live);
    if (previous && previous !== active && result === active?.result && referenceTerminal(previous.result) && !referenceTerminal(result)) {
      message += ` Vorherige Leerbildaufnahme: ${previous.result.message}`;
    }
    return message;
  }

  function reset() {
    clearTimer(R.active);
    clearTimer(R.expired);
    R.active = R.expired = R.notice = R.context = null;
  }

  /* Anzeigewerte für den aktuellen Stand. */
  function view(live = getLive(), state = getState()) {
    const local = bound(R.active, live);
    const result = current(local, remote(live));
    const checking = result?.state === "checking";
    const available = Boolean(live?.enabled) && Boolean(live?.ready) && Boolean(live?.reference_context_id) && live?.automation !== "gestoppt"
      && Boolean(state) && state.status === "LAEUFT" && live?.attached_match === getMatchId() && !checking;
    let message = messageFor(live, local, result);
    // Ein altes Erfolgsergebnis ohne eigene Aufnahme ist kein Anlass, den Bereich einzublenden.
    if (!local && result?.state === "succeeded") message = "";
    const live_ok = Boolean(live?.enabled) && !live?.standby && binding(live) && state?.status === "LAEUFT"
      && !["MANUELL", "PAUSE", "RECOVERY_PRUEFUNG"].includes(state.mode);
    const wanted = live_ok && !restartTakeout(live) && (EVIDENCE.has(live.board_evidence) || Boolean(live.reference_hint)
      || ["UNBEKANNT", "TEILENTNAHME"].includes(state.board));
    const showSnapshot = live_ok && ((wanted && available && live.board_evidence === "leerbild_bestaetigen")
      || ["checking", "failed"].includes(result?.state));
    const show = Boolean(message) || checking || (live_ok && wanted && (available || showSnapshot));
    return { show, available: available && show, checking, message, showSnapshot, contextId: live?.reference_context_id ?? null, state: result?.state ?? null };
  }

  function onOpen() {
    if (R.active) R.active.syncPending = R.active.result?.state === "checking";
  }

  /* Live-Nachricht vom WebSocket. */
  function onLive(live) {
    if (live?.attached_match !== getMatchId()) reset();
    const update = remote(live);
    for (const request of new Set([R.active, R.expired])) {
      if (!request || !bound(request, live)) continue;
      if (update?.request_id && update.request_id === request.requestId) receive(request, update);
    }
    const active = R.active;
    if (active?.result?.state === "checking" && update?.request_id !== active.requestId
        && (active.syncPending || live?.reference_recapture === null)) unknown(active);
    else if (!active) R.notice = null;
  }

  /* Dialog „Board wirklich leer?“ öffnen: Kontext merken. */
  function open() {
    const live = getLive();
    const state = getState();
    if (!state || !view(live, state).available) return false;
    R.context = { matchId: getMatchId(), revision: state.revision, referenceContextId: live.reference_context_id,
      referenceResult: current(bound(R.active, live), remote(live)) };
    return true;
  }

  /* Bestätigt: Anfrage senden. */
  async function confirm() {
    const live = getLive();
    const state = getState();
    if (bound(R.active, live)?.result?.state === "checking") return;
    const context = R.context;
    R.context = null;
    const stale = context && context.referenceContextId !== live?.reference_context_id;
    if (!context || stale || context.matchId !== getMatchId() || context.revision !== state?.revision || !view(live, state).available) {
      const result = stale ? null : context?.referenceResult;
      R.notice = { contextId: live?.reference_context_id, requestId: result?.request_id, state: result?.state,
        message: stale ? "Ansicht veraltet – bitte Leerbild erneut bestätigen."
          : "Spielstand oder Live-Status geändert. Leerbildaufnahme erneut öffnen." };
      onChange();
      return;
    }
    clearTimer(R.active);
    const previous = remote(live);
    const request = { requestId: uuid().replace(/-/g, ""), expired: false, syncPending: false,
      referenceContextId: context.referenceContextId, previousReferenceRequestId: previous?.request_id,
      previousReferenceRequestNumber: previous?.request_number,
      result: { state: "checking", message: "Leerbildaufnahme angefordert. Keine Darts werfen." } };
    R.active = request;
    request.timer = timers.set(() => {
      if (request === R.active && request.result.state === "checking") { unknown(request); onChange(); }
    }, REFERENCE_LIMIT_MS);
    R.notice = null;
    onChange();
    try {
      const response = await api("POST", `/api/matches/${encodeURIComponent(context.matchId)}/reference-recapture`,
        { confirmed: true, base_revision: context.revision, request_id: request.requestId, reference_context_id: context.referenceContextId },
        REFERENCE_LIMIT_MS);
      if (!retained(request)) return;
      if (response.code === 202) receive(request, response.data);
      else if (response.code === 0) {
        unknown(request);
        if (!referenceTerminal(request.result)) request.result.message = `Keine Bestätigung vom Server. ${REFERENCE_UNKNOWN}`;
      } else {
        receive(request, { request_id: request.requestId, state: "failed", rejected: true,
          message: typeof response.data?.detail === "string" ? response.data.detail : "Leerbildaufnahme abgelehnt. Live-Status prüfen." });
      }
    } finally {
      if (retained(request)) onChange();
    }
  }

  return { reset, view, onOpen, onLive, open, confirm, _state: R };
}

/* Kamerabild-Vorschau: fragt /api/live/snapshot ab, solange gewünscht (Takt 2 s, bei Fehlern bis 10 s). */
export function createSnapshotPoller({ api, onData, timers = { set: (fn, ms) => setTimeout(fn, ms), clear: (id) => clearTimeout(id) }, now = Date.now }) {
  let current = null;
  let busy = false;

  async function poll(job) {
    if (busy) return;
    busy = true;
    const started = now();
    let code;
    let snapshot;
    try {
      const result = await api("GET", "/api/live/snapshot", undefined, 3000);
      code = result.code;
      if (code === 200) snapshot = result.data;
    } catch { /* Vorschau meldet den Verbindungsfehler im eigenen Bereich */ }
    busy = false;
    if (current !== job) { if (current) poll(current); return; }
    onData(snapshot ?? null, code);
    if (code >= 400 && code < 500) return;
    job.interval = code === 200 ? SNAPSHOT_INTERVAL_MS : Math.min(2 * job.interval, SNAPSHOT_MAX_INTERVAL_MS);
    job.timer = timers.set(() => poll(job), Math.max(0, job.interval - (now() - started)));
  }

  /* context: reference_context_id oder null (aus). Gleicher Kontext = nichts tun. */
  function sync(context) {
    if ((current?.context ?? null) === context) return false;
    if (current) timers.clear(current.timer);
    current = context === null ? null : { context, timer: null, interval: SNAPSHOT_INTERVAL_MS };
    if (current) poll(current);
    return true;
  }

  return { sync, active: () => current?.context ?? null };
}

/* Kameras für die Vorschau: [{name, time, jpeg, reason}], sortiert; leere Liste mit Grund, wenn nichts verfügbar. */
export function snapshotTiles(snapshot) {
  const cameras = Object.entries(snapshot?.cameras || {}).sort(([a], [b]) => a.localeCompare(b));
  if (!snapshot?.available || !cameras.length) {
    return { tiles: [], reason: snapshot?.reason || "Kamerabilder gerade nicht verfügbar." };
  }
  return { tiles: cameras.map(([name, camera]) => {
    const at = Number.isFinite(camera?.at) ? new Date(camera.at * 1000) : null;
    return { name, time: at && Number.isFinite(at.getTime()) ? at.toLocaleTimeString("de-DE") : "",
      jpeg: typeof camera?.jpeg === "string" && camera.jpeg ? camera.jpeg : null, reason: camera?.reason || "Kein aktuelles Bild" };
  }), reason: "" };
}
