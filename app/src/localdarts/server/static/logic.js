/* PK-07: reine, DOM-freie Logik der TV-Oberfläche. */

const MAX_POLL_DELAY_MS = 10000;
const FIRST_POLL_DELAY_MS = 500;
const MODIFIER = { 1: "S", 2: "D", 3: "T" };

export function segmentFromInput(multiplier, number) {
  if (!Number.isInteger(multiplier) || multiplier < 1 || multiplier > 3) {
    throw new RangeError("Ungültiger Multiplikator");
  }
  if (!Number.isInteger(number) || number < 1 || (number > 20 && number !== 25)) {
    throw new RangeError("Ungültige Zahl");
  }
  if (number === 25 && multiplier === 3) throw new RangeError("Triple Bull gibt es nicht");
  return MODIFIER[multiplier] + number;
}

export function segmentValue(segment) {
  const m = /^([SDT])(\d{1,2})$/.exec(segment || "");
  if (!m) return 0;
  return { S: 1, D: 2, T: 3 }[m[1]] * Number(m[2]);
}

export function newCommand(type, fields, uuid) {
  return { ...fields, type, command_id: uuid() };
}

export function nextPollDelay(attempt) {
  const n = Number.isFinite(attempt) && attempt > 0 ? Math.floor(attempt) : 0;
  return Math.min(MAX_POLL_DELAY_MS, FIRST_POLL_DELAY_MS * 2 ** Math.min(n, 10));
}

// PK-18c: Anzeige des vom Server gelieferten Checkout-Vorschlags (Segmentcodes).
export function checkoutLabel(segment) {
  if (segment === "D25") return "Bull";
  if (segment === "S25") return "25";
  return segment;
}

function checkoutFor(s) {
  const hint = s.checkout_hint;
  if (!Array.isArray(hint) || hint.length < 1 || hint.length > 3) return null;
  if (!hint.every((x) => typeof x === "string" && /^[SDT]\d{1,2}$/.test(x))) return null;
  if (s.provisional_bust || s.provisional_checkout || s.status === "BEENDET" || s.status === "ABGEBROCHEN") return null;
  return { segments: [...hint], text: hint.map(checkoutLabel).join(" ") };
}

function bannerFor(s) {
  if (s.status === "HISTORISCH_KONFLIKT") return "HISTORISCHER_KONFLIKT";
  if (s.status === "BEENDET" && s.winner) return "SIEGER";
  if (s.mode === "RECOVERY_PRUEFUNG") return "RECOVERY";
  if (s.mode === "PAUSE") return "PAUSE";
  if (s.provisional_bust) return "BUST_VORLAEUFIG";
  if (s.provisional_checkout) return "CHECKOUT_VORLAEUFIG";
  return null;
}

function visitNumber(id, phases = {}) {
  const numbered = /^v(\d+)$/.exec(id || "");
  if (numbered) return Number(numbered[1]);
  const index = Object.keys(phases).indexOf(id);
  return index >= 0 ? index + 1 : "?";
}

function turnStatusFor(s, previous, live, capabilities) {
  const number = visitNumber(s.current_visit_id, s.visit_phases);
  const phase = s.phase || (s.visit_phases || {})[s.current_visit_id];
  const heading = `Aufnahme ${number} · ${phase === "FINAL" ? "bestätigt" : "vorläufig"}`;
  if (s.status === "BEENDET") return `${heading}. Spiel gewonnen${s.winner ? `: ${s.winner}` : ""}.`;
  if (s.status === "ABGEBROCHEN") return `${heading}. Test beendet.`;
  if (s.status === "HISTORISCH_KONFLIKT") return `${heading}. Historischer Konflikt – Spielverlauf prüfen.`;
  if (s.mode === "PAUSE") return `${heading}. Pause – zum Weiterspielen fortsetzen.`;
  if (s.mode === "RECOVERY_PRUEFUNG") return `${heading}. Board prüfen – Wiederherstellung bestätigen.`;
  const manual = live?.enabled === false || s.mode === "MANUELL";
  if (!manual && s.board === "UNBEKANNT" && live?.board_evidence === "referenz_veraltet"
      && capabilities.canRecaptureEmpty) {
    return `${heading}. Board nicht als leer erkannt – alle Darts entfernen, dann Leerbild neu aufnehmen`;
  }
  const recovery = capabilities.canRecaptureEmpty
    ? 'Leerbild neu aufnehmen oder Aufnahme mit „Nächster Spieler · manuell bestätigen“ bestätigen.'
    : 'Aufnahme mit „Nächster Spieler · manuell bestätigen“ bestätigen.';
  const removalHint = `Board prüfen – bitte alle Darts entfernen. Board leer und Anzeige bleibt? ${recovery}`;
  // A discarded-dart notice may outlive the lock. Never request takeout just
  // because of that stale notice when the current state permits another dart.
  if (!manual && (s.board === "TEILENTNAHME" || s.board === "UNBEKANNT"
    || (!s.armed && live?.notice === "dart_verworfen"))) {
    const reason = s.board === "TEILENTNAHME" ? "Teilentnahme. "
      : live?.notice === "dart_verworfen" ? "Dart verworfen; Wurf manuell nachtragen. " : "";
    return `${heading}. ${reason}${removalHint}`;
  }

  const darts = (s.darts || []).filter((d) => d.visit_id === s.current_visit_id && !d.removed);
  if (s.provisional_bust || s.provisional_checkout || darts.length >= 3 || phase === "VORLAEUFIG_GESPERRT") {
    const result = s.provisional_bust ? "Überworfen (vorläufig). "
      : s.provisional_checkout ? "Checkout (vorläufig). " : "";
    return `${heading}. ${result}Bitte Darts entfernen.`;
  }

  const waiting = !manual && (!s.armed || !live?.ready || live.automation !== "aktiv"
    || live.notice === "worker_fehler" || live.notice === "worker_ausfall");
  const waitHint = !live ? "Live-Status wird geprüft; Wurf manuell eingeben."
    : live.automation !== "aktiv" ? "Automatik angehalten; Wurf manuell eingeben."
    : !live.ready || ["worker_fehler", "worker_ausfall"].includes(live.notice)
      ? "Live-Erkennung ausgefallen oder nicht bereit; Wurf manuell eingeben."
      : "Board prüfen – Automatik wartet; manuelle Ergänzung möglich.";
  if (darts.length) {
    const last = darts[darts.length - 1];
    const quality = last.source === "MANUELL" ? "manuell ergänzt"
      : `erkannt (${last.uncertain ? "UNSICHER" : "SICHER"})`;
    const next = waiting ? `Position prüfen. ${waitHint}`
      : manual ? `Position prüfen. Manueller Betrieb: Dart ${darts.length + 1} manuell eingeben.`
      : `Position prüfen oder weiterwerfen: bereit für Dart ${darts.length + 1}.`;
    return `${heading}. Dart ${darts.length} ${quality}. ${next}`;
  }
  if (waiting) return `${heading}. ${waitHint}`;

  // A manual next may retain a previously empty board. Only an observed new
  // empty-board transition can announce acceptance of the preceding visit.
  const tookOut = previous && previous.match_id === s.match_id
    && previous.current_visit_id !== s.current_visit_id
    && s.revision > previous.revision
    && previous.board !== "LEER_VERIFIZIERT" && s.board === "LEER_VERIFIZIERT"
    && (s.visit_phases || {})[previous.current_visit_id] === "FINAL";
  const accepted = tookOut
    ? `Board leer – Aufnahme ${visitNumber(previous.current_visit_id, s.visit_phases)} bestätigt. ` : "";
  return `${accepted}${heading}. ${manual ? "Manueller Betrieb: Bereit für Dart 1 – Wurf manuell eingeben." : "Bereit für Dart 1."}`;
}

export function viewModel(state, previousState = null, live = null, capabilities = {}) {
  const s = state || {};
  const scores = s.scores || {};
  const legs = s.legs || {};
  const sets = s.sets || {};
  const running = s.status !== "BEENDET" && s.status !== "ABGEBROCHEN";
  const stats = capabilities.stats || null; // F3.3: optional, nur Anzeige
  const players = Object.keys(scores).map((name) => ({
    name,
    rest: scores[name],
    legs: legs[name] ?? 0,
    sets: sets[name] ?? 0,
    active: running && name === s.current_player,
    ...(averageLabel(stats, name) ? { average: averageLabel(stats, name) } : {}),
  }));
  const mine = (s.darts || []).filter((d) => d.visit_id === s.current_visit_id);
  const slots = [1, 2, 3].map((n) => {
    const d = mine.find((x) => !x.removed && x.slot === n);
    if (!d) {
      return { segment: null, uncertain: false, corrected: false, empty: true, dartId: null };
    }
    return {
      segment: d.segment,
      uncertain: Boolean(d.uncertain),
      corrected: Boolean(d.corrected),
      empty: false,
      dartId: d.dart_id,
      points: segmentValue(d.segment),
      source: d.source,
      voided: Boolean(d.voided),
    };
  });
  // The effective visit result comes from the engine, including Bust/In rules.
  const sum = Number.isFinite(s.visit_start_score) && Number.isFinite(scores[s.current_player])
    ? s.visit_start_score - scores[s.current_player]
    : slots.reduce((acc, x) => acc + (x.voided ? 0 : segmentValue(x.segment)), 0);
  return {
    players,
    visit: { slots, sum, darts: mine, removed: mine.filter((d) => d.removed) },
    banner: bannerFor(s),
    checkout: checkoutFor(s),
    warnings: Array.isArray(s.warnings) ? [...s.warnings] : [],
    armed: Boolean(s.armed),
    board: s.board ?? null,
    winner: s.winner ?? null,
    currentPlayer: s.current_player ?? null,
    visitId: s.current_visit_id ?? null,
    revision: s.revision ?? null,
    status: s.status ?? null,
    mode: s.mode ?? null,
    turnStatus: turnStatusFor(s, previousState, live, capabilities),
    statsRows: statsBlock(stats),
    statsTiming: timingLabel(stats),
    statsHeatmaps: statsHeatmaps(stats),
  };
}

/* F3.3: Anzeige der Basisstatistik (Daten kommen fertig berechnet von /api/matches/{id}/stats). */
const DASH = "–";
const decimal = (value) => (Number.isFinite(value) ? value.toFixed(2).replace(".", ",") : DASH);

export function averageLabel(stats, name) {
  const row = stats && stats.match ? stats.match[name] : null;
  return row ? `Ø ${decimal(row.average)}` : "";
}

export function statsBlock(stats) {
  if (!stats || !stats.match || !Array.isArray(stats.players)) return [];
  return stats.players.filter((name) => stats.match[name]).map((name) => {
    const m = stats.match[name];
    return {
      name,
      average: decimal(m.average),
      first9: decimal(m.first9_average),
      darts: m.darts,
      highestVisit: m.highest_visit,
      c100: m.count_100,
      c140: m.count_140,
      c180: m.count_180,
      legsWon: m.legs_won,
      highestFinish: m.highest_finish ?? DASH,
      checkout: Number.isFinite(m.checkout_rate) ? `${Math.round(m.checkout_rate * 100)} %` : DASH,
    };
  });
}

/* F3.3b: Spielzeit (aktive Zeit, Pause in Klammern) und Heatmap-Punkte; Board-mm, y wird für SVG gespiegelt. */
export function timingLabel(stats) {
  const t = stats && stats.timing;
  if (!t || !Number.isFinite(t.active_s)) return "";
  const minutes = (seconds) => Math.round(seconds / 60);
  const active = t.active_s > 0 && minutes(t.active_s) === 0 ? "< 1 min" : `${minutes(t.active_s)} min`;
  const pause = Number.isFinite(t.paused_s) && minutes(t.paused_s) > 0 ? ` (Pause ${minutes(t.paused_s)} min)` : "";
  return `Spielzeit ${active}${pause}`;
}

export function heatmapDots(stats, name) {
  const entry = stats && stats.heatmap ? stats.heatmap[name] : null;
  if (!entry) return { dots: [], withoutPosition: 0 };
  const dots = (entry.points || []).filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y))
    .map((p) => ({ x: p.x, y: -p.y, leg: p.leg, segment: p.segment }));
  return { dots, withoutPosition: entry.without_position || 0 };
}

export function statsHeatmaps(stats) {
  if (!stats || !stats.heatmap || !Array.isArray(stats.players)) return [];
  return stats.players.filter((name) => stats.heatmap[name]).map((name) => ({ name, ...heatmapDots(stats, name) }));
}

/* F3.8a: Tastatureingabe für Würfe. Reiner Zustandsautomat ohne Timer und ohne DOM; die Zeit wird übergeben.
   Zustand: {multiplier 1..3, digit: "1"|"2"|null (wartende erste Ziffer), since: ms}.
   Aktionen: multiplier{value}, submit{segment}, pending, clear, reject, none; optional `then` = Folgeaktion
   (erst die wartende Zahl absenden, dann die neue Taste auswerten). Absenden setzt den Multiplikator zurück. */
export const KEY_ENTRY_WAIT_MS = 600;
export const keyEntryInit = () => ({ multiplier: 1, digit: null, since: 0 });

const NONE = { type: "none" };
const fresh = (state) => ({ ...state, multiplier: 1, digit: null, since: 0 });
const submit = (state, segment) => ({ state: fresh(state), action: { type: "submit", segment } });

function chain(first, second) {
  let tail = first.action;
  const copy = { ...tail };
  let node = copy;
  while (tail.then) { node.then = { ...tail.then }; node = node.then; tail = tail.then; }
  node.then = second.action;
  return { state: second.state, action: copy };
}

function flush(state) {
  return submit(state, segmentFromInput(state.multiplier, Number(state.digit)));
}

function fresh_key(state, k, nowMs) {
  if (k === "S" || k === "D" || k === "T") {
    return { state: { ...state, multiplier: { S: 1, D: 2, T: 3 }[k] }, action: { type: "multiplier", value: { S: 1, D: 2, T: 3 }[k] } };
  }
  if (k === "M" || k === "0") return submit(state, "MISS");
  if (k === "B") {
    return state.multiplier === 3 ? { state, action: { type: "reject" } } : submit(state, segmentFromInput(state.multiplier, 25));
  }
  if (/^[1-9]$/.test(k)) {
    if (k === "1" || k === "2") return { state: { ...state, digit: k, since: nowMs }, action: { type: "pending" } };
    return submit(state, segmentFromInput(state.multiplier, Number(k)));
  }
  return { state, action: NONE };
}

export function keyEntry(state, key, nowMs, mods = {}) {
  if (mods && (mods.ctrlKey || mods.altKey || mods.metaKey)) return { state, action: NONE };
  const k = String(key).length === 1 ? String(key).toUpperCase() : String(key);
  if (state.digit === null) return fresh_key(state, k, nowMs);
  if (nowMs - state.since >= KEY_ENTRY_WAIT_MS) return chain(flush(state), fresh_key(fresh(state), k, nowMs));
  if (k === "Backspace") return { state: { ...state, digit: null, since: 0 }, action: { type: "clear" } };
  if (/^[0-9]$/.test(k)) {
    if (state.digit === "1" || k === "0") return submit(state, segmentFromInput(state.multiplier, Number(state.digit + k)));
    const done = flush(state);  // 2 + (1..9): erst S2/D2/T2, dann neue Eingabe
    return chain(done, fresh_key(done.state, k, nowMs));
  }
  if (k === "S" || k === "D" || k === "T" || k === "M" || k === "B") {
    const done = flush(state);
    return chain(done, fresh_key(done.state, k, nowMs));
  }
  return { state, action: NONE };
}

export function keyEntryTimeout(state, nowMs) {
  if (state.digit === null || nowMs - state.since < KEY_ENTRY_WAIT_MS) return { state, action: NONE };
  return flush(state);
}

export function keyEntryText(state) {
  if (state.digit !== null) return `Eingabe: ${MODIFIER[state.multiplier]}${state.digit}…`;
  return state.multiplier !== 1 ? `Eingabe: ${MODIFIER[state.multiplier]}…` : "";
}

// F3.1a: manueller Nachtrag per Board. Nur das nächste freie Feld ist wählbar (Darts werden der Reihe nach gebucht).
export function manualAddHint(index) {
  return `Dart ${index + 1} nachtragen: Feld wählen oder auf das Board klicken`;
}

export function manualAddInfo(slots, allowed, selected) {
  const first = allowed ? slots.findIndex((s) => s.empty) : -1;
  const selectable = slots.map((_, i) => i === first);
  const chosen = Number.isInteger(selected) && selectable[selected] ? selected : null;
  return { selectable, selected: chosen, hint: chosen === null ? null : manualAddHint(chosen) };
}

// F3.5a: Kameraanzeige (nur lesend). Status aus dem Worker, unbekannte Werte nie als OK.
const CAMERA_TEXT = {
  FRISCH: ["OK (frisches Bild)", true],
  NICHT_FRISCH: ["Kein aktuelles Bild", false],
  SCHWARZ: ["Schwarzes Bild", false],
  BESCHAEDIGT: ["Bild beschädigt", false],
  AUSGEFALLEN: ["Kamera ausgefallen", false],
  IDENTITAET_UNBESTAETIGT: ["Kamerazuordnung nicht bestätigt", false],  // cameras/source.py UNCONFIRMED
};

function cameraMap(live) {
  const c = live && live.cameras;
  return c && typeof c === "object" && !Array.isArray(c) ? c : {};
}

function cameraStatus(entry) {
  return entry && typeof entry.status === "string" ? entry.status : "";
}

// Merkt je Kamera, seit wann der aktuelle Status gilt: {id: {status, at}}.
export function trackCameras(prev, live, nowMs) {
  const next = {};
  for (const [id, entry] of Object.entries(cameraMap(live))) {
    const status = cameraStatus(entry);
    const old = prev && prev[id];
    next[id] = old && old.status === status ? old : { status, at: nowMs };
  }
  return next;
}

function sinceText(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  if (s < 2) return "gerade eben";
  if (s < 60) return `seit ${s} s`;
  return `seit ${Math.floor(s / 60)} min ${s % 60} s`;
}

export function cameraRows(live, tracked, nowMs) {
  return Object.keys(cameraMap(live)).sort().map((id) => {
    const entry = cameraMap(live)[id];
    const status = cameraStatus(entry);
    const known = CAMERA_TEXT[status];
    const fps = entry && typeof entry.fps === "number" && Number.isFinite(entry.fps) && entry.fps >= 0
      ? entry.fps.toFixed(1) : "–";
    const seen = tracked && tracked[id];
    return {
      id,
      text: known ? known[0] : `Unbekannt: ${status || "(kein Status)"}`,
      ok: known ? known[1] : false,
      fps,
      since: seen && seen.status === status ? sinceText(nowMs - seen.at) : "–",
    };
  });
}

export function cameraOverall(live) {
  if (!live || !live.enabled) return "Keine Live-Erkennung aktiv.";
  const calibration = live.calibration ? ` · Kalibrierung: ${live.calibration}` : "";
  if (live.ready) return `Erkennung bereit${calibration}`;
  return `Erkennung gesperrt: ${live.reason || "Grund unbekannt"}${calibration}`;
}
