import { DASH, decimal, statisticEntries } from "./modes/base.js";
import { legacyStatistics, presentationFor } from "./modes/index.js";
export { statsBlock, statsExtras } from "./modes/x01.js";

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

function goalFor(s, display) {
  const hint = display.goal;
  if (display.provisional || s.status === "BEENDET" || s.status === "ABGEBROCHEN") return null;
  if (typeof hint === "string" && hint) return { text: hint, segments: [] };
  if (!Array.isArray(hint) || hint.length < 1 || hint.length > 3) return null;
  if (!hint.every((x) => typeof x === "string" && /^[SDT]\d{1,2}$/.test(x))) return null;
  return { segments: [...hint], text: hint.map(checkoutLabel).join(" ") };
}

function bannerFor(s, display) {
  if (s.status === "HISTORISCH_KONFLIKT") return "HISTORISCHER_KONFLIKT";
  if (s.status === "BEENDET" && s.winner) return "SIEGER";
  if (s.status === "BEENDET" && display.draw_label) return "UNENTSCHIEDEN";
  if (s.mode === "RECOVERY_PRUEFUNG") return "RECOVERY";
  if (s.mode === "PAUSE") return "PAUSE";
  return display.provisional?.kind ?? null;
}

function visitNumber(id, phases = {}) {
  const numbered = /^v(\d+)$/.exec(id || "");
  if (numbered) return Number(numbered[1]);
  const index = Object.keys(phases).indexOf(id);
  return index >= 0 ? index + 1 : "?";
}

function isBotTurn(state) {
  return Object.hasOwn(state.bot_levels ?? {}, state.current_player)
    || Object.hasOwn(state.ghost_sources ?? {}, state.current_player);
}

// HW3/H3: „nachtragen“ nur für einen verworfenen neuen Wurf; ein nach Neustart gemeldeter, noch steckender Dart
// (geschützte Aufnahme, Warten auf leeres Board) wird ignoriert – sonst droht eine Doppelbuchung.
const LIVE_DART_NOTICES = Object.freeze({
  dart_verworfen: "Dart verworfen; Wurf manuell nachtragen. ",
  dart_ignoriert: "Steckender Dart ignoriert – bitte Darts ziehen. ",
});

export function restartTakeout(live) {
  return Boolean(live?.visit_guard && live.reference_hint && live.reference?.confirmed === false);
}

function turnStatusFor(s, previous, live, capabilities, display) {
  const number = visitNumber(s.current_visit_id, s.visit_phases);
  const phase = s.phase || (s.visit_phases || {})[s.current_visit_id];
  const heading = `${display.progress ? `${display.progress} · ` : ""}Aufnahme ${number} · ${phase === "FINAL" ? "bestätigt" : "vorläufig"}`;
  const status = (instruction, detail = "", prefix = "") =>
    ({ instruction, detail: `${prefix}${heading}.${detail ? ` ${detail}` : ""}` });
  const bull = display.bull_off;
  if (s.status === "BEENDET" && bull) return status("Startreihenfolge ermittelt.");
  if (s.status === "BEENDET" && display.draw_label && !s.winner) return status(`${display.draw_label}.`);
  if (s.status === "BEENDET") return status(`Spiel gewonnen${s.winner ? `: ${s.winner}` : ""}.`);
  if (s.status === "ABGEBROCHEN") return status("Spiel abgebrochen.");
  if (s.status === "HISTORISCH_KONFLIKT") return status("Spielverlauf prüfen. Eine Korrektur widerspricht dem gespeicherten Stand.");
  if (s.mode === "PAUSE") return status("Spiel pausiert. Zum Weiterspielen „Fortsetzen“ wählen.", "Pause.");
  if (isBotTurn(s)) {
    if (phase === "VORLAEUFIG_GESPERRT") {
      const result = display.provisional ? `${display.provisional.text}. ` : "";
      return status(`${result}Bot-Aufnahme wird bestätigt.`);
    }
    return status(`${s.current_player} wirft.`);
  }
  if (s.mode === "RECOVERY_PRUEFUNG") return status("Board prüfen – Wiederherstellung bestätigen.");
  if (bull?.position_missing) return status("Position fehlt. Dart per Boardklick korrigieren oder Wurf wiederholen.");
  const manual = live?.enabled === false || s.mode === "MANUELL";
  if (!manual && restartTakeout(live)) {
    return status(`Darts ziehen, dann „${display.next_label ?? "Weiter"}“ tippen.`);
  }
  // K1 (E-136): unbestätigte Leer-Referenz – Klartext des Servers (Ursache: Einregeln, Objekt, Licht, Neustart),
  // dauerhaft sichtbar, bis die automatische Übernahme gelingt. Verworfene Darts stehen im Detail.
  if (!manual && typeof live?.reference_hint === "string" && live.reference_hint) {
    return status(live.reference_hint, LIVE_DART_NOTICES[live.notice]?.trim() ?? "");
  }
  if (!manual && s.board === "UNBEKANNT" && live?.board_evidence === "referenz_veraltet"
      && capabilities.canRecaptureEmpty) {
    return status("Licht oder Bild hat sich geändert – bitte kurz warten. "
      + "Bleibt die Meldung: alle Darts entfernen, dann Leerbild neu aufnehmen.");
  }
  // P1.2a: Nach Worker-Start ist die Leer-Referenz unbestätigt. Bitte, kein Fehler; der Text nennt den echten Knopf.
  if (!manual && live?.board_evidence === "leerbild_bestaetigen" && capabilities.canRecaptureEmpty) {
    return status("Board leer? Darts entfernen, Hand weg, dann „Leerbild neu aufnehmen“.");
  }
  const nextLabel = bull ? "Weiter" : "Nächster Spieler · manuell bestätigen";
  const recovery = capabilities.canRecaptureEmpty
    ? `Leerbild neu aufnehmen oder Aufnahme mit „${nextLabel}“ bestätigen.`
    : `Aufnahme mit „${nextLabel}“ bestätigen.`;
  const removalHint = `Board prüfen – bitte alle Darts entfernen. Board leer und Anzeige bleibt? ${recovery}`;
  // A discarded-dart notice may outlive the lock. Never request takeout just
  // because of that stale notice when the current state permits another dart.
  if (!manual && (s.board === "TEILENTNAHME" || s.board === "UNBEKANNT"
    || (!s.armed && Object.hasOwn(LIVE_DART_NOTICES, live?.notice)))) {
    const reason = s.board === "TEILENTNAHME" ? "Teilentnahme. "
      : Object.hasOwn(LIVE_DART_NOTICES, live?.notice) ? LIVE_DART_NOTICES[live.notice] : "";
    return status("Board leer? Bitte alle Darts ziehen.", `${reason}${removalHint}`);
  }

  if (display.turn_instruction) return status(display.turn_instruction);
  const darts = (s.darts || []).filter((d) => d.visit_id === s.current_visit_id && !d.removed);
  if (display.provisional || darts.length >= 3 || phase === "VORLAEUFIG_GESPERRT") {
    const result = display.provisional ? `${display.provisional.text}. ` : "";
    return status(`${result}Bitte Darts entfernen.`);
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
    const instruction = waiting ? "Position prüfen und den nächsten Dart manuell eingeben."
      : manual ? `Dart ${darts.length + 1} manuell eingeben.` : `Dart ${darts.length + 1} bitte werfen.`;
    return status(instruction, `Dart ${darts.length} ${quality}. ${next}`);
  }
  if (waiting) return status("Dart 1 manuell eingeben.", waitHint);

  // A manual next may retain a previously empty board. Only an observed new
  // empty-board transition can announce acceptance of the preceding visit.
  const tookOut = previous && previous.match_id === s.match_id
    && previous.current_visit_id !== s.current_visit_id
    && s.revision > previous.revision
    && previous.board !== "LEER_VERIFIZIERT" && s.board === "LEER_VERIFIZIERT"
    && (s.visit_phases || {})[previous.current_visit_id] === "FINAL";
  const accepted = tookOut
    ? `Board leer – Aufnahme ${visitNumber(previous.current_visit_id, s.visit_phases)} bestätigt. ` : "";
  return status(manual ? "Dart 1 manuell eingeben." : "Dart 1 bitte werfen.",
    manual ? "Manueller Betrieb: Bereit für Dart 1 – Wurf manuell eingeben." : "Bereit für Dart 1.", accepted);
}

function gameActionFlags(s, live) {
  const flags = [];
  if (s.warnings?.includes("historischer_konflikt")) flags.push("Spielverlauf prüfen · Korrektur kontrollieren.");
  if (s.warnings?.includes("darts_entwertet")) flags.push("Darts entwertet · Aufnahme prüfen.");
  if (s.warnings?.includes("next_bei_belegtem_board")) flags.push("Vor dem nächsten Wurf · Alle Darts ziehen.");
  if (s.status !== "LAEUFT" || ["MANUELL", "PAUSE", "RECOVERY_PRUEFUNG"].includes(s.mode) || !live?.enabled
      || isBotTurn(s)) return flags;

  const actions = {
    dart_verworfen: "Dart verworfen · Wurf manuell nachtragen.",
    dart_ignoriert: "Steckender Dart ignoriert – bitte Darts ziehen.",
    kein_treffer: "Kein Treffer erkannt · Wurf prüfen.",
    abgelehnt: "Wurf nicht übernommen · Spielstand prüfen.",
    automatik_gestoppt: "Aktion nicht gespeichert · Spielstand prüfen.",
    protokollfehler: "Kameraerkennung prüfen · Wurf manuell eingeben.",
  };
  const restart = restartTakeout(live);
  if (Object.hasOwn(actions, live.notice) && !(restart && Object.hasOwn(LIVE_DART_NOTICES, live.notice))) {
    flags.push(actions[live.notice]);
  }
  if (live.visit_guard) {
    if (!restart) flags.push("Aufnahme geschützt · Darts manuell eingeben.");
  }
  else if (!live.standby && (!live.ready || live.automation === "gestoppt")) {
    flags.push("Automatik gesperrt · Wurf manuell eingeben.");
  }
  return flags;
}

export function viewModel(state, previousState = null, live = null, capabilities = {}) {
  const s = state || {};
  const display = presentationFor(s);
  const turn = turnStatusFor(s, previousState, live, capabilities, display);
  const scores = s.scores || {};
  const legs = s.legs || {};
  const sets = s.sets || {};
  const running = s.status !== "BEENDET" && s.status !== "ABGEBROCHEN";
  const stats = capabilities.stats || null; // F3.3: optional, nur Anzeige
  const cards = s.teams || (s.player_order ?? Object.keys(scores)).map((name) => ({ name, players: [name] }));
  const currentTeam = cards.find((card) => card.players.includes(s.current_player))?.name;
  const players = cards.map(({ name, players: members }) => {
    const average = averageLabel(stats, name, s.teams ? "teams" : "match");
    return {
      name,
      rest: display.cards?.[name]?.value ?? scores[name],
      legs: legs[name] ?? 0,
      sets: sets[name] ?? 0,
      active: running && name === currentTeam,
      ...(s.teams ? { members } : {}),
      ...(average ? { average } : {}),
    };
  });
  const allDarts = s.darts || [];
  let shownVisit = s.current_visit_id;
  // Nach Spielende kann die Schlussaufnahme leer sein (z. B. Count Up): dann die letzte Aufnahme mit Darts zur Korrektur zeigen.
  if (!running && !allDarts.some((d) => d.visit_id === shownVisit && !d.removed)) {
    shownVisit = [...allDarts].reverse().find((d) => !d.removed)?.visit_id ?? shownVisit;
  }
  const mine = allDarts.filter((d) => d.visit_id === shownVisit);
  const slots = Array.from({ length: display.slots_per_visit ?? 3 }, (_, index) => {
    const n = index + 1;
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
      points: d.effect ?? segmentValue(d.segment),
      source: d.source,
      voided: Boolean(d.voided),
    };
  });
  // The effective visit result comes from the engine, including Bust/In rules.
  const sum = shownVisit === s.current_visit_id && Number.isFinite(display.visit_points)
    ? display.visit_points
    : slots.reduce((acc, x) => {
      if (x.voided) return acc;
      return acc + (Number.isFinite(x.points) ? x.points : segmentValue(x.segment));
    }, 0);
  return {
    players,
    visit: { slots, sum, darts: mine, removed: mine.filter((d) => d.removed) },
    banner: bannerFor(s, display),
    checkout: goalFor(s, display),
    presentation: display,
    roundLabel: display.progress,
    scoreLabel: display.score_label,
    warnings: Array.isArray(s.warnings) ? [...s.warnings] : [],
    armed: Boolean(s.armed),
    board: s.board ?? null,
    winner: s.winner ?? null,
    currentPlayer: s.current_player ?? null,
    visitId: s.current_visit_id ?? null,
    revision: s.revision ?? null,
    status: s.status ?? null,
    mode: s.mode ?? null,
    turnStatus: `${turn.detail} ${turn.instruction}`,
    turnDetail: turn.detail,
    turnInstruction: turn.instruction,
    actionFlags: gameActionFlags(s, live),
    statsColumns: display.stats_columns ?? (display.legacy_stats ? legacyStatistics.statsColumns : []),
    statsRows: display.legacy_stats ? legacyStatistics.statsBlock(stats) : describedStatsRows(stats, display.stats_columns),
    statsTiming: display.legacy_stats ? timingLabel(stats) : "",
    statsExtras: display.legacy_stats ? legacyStatistics.statsExtras(stats) : [],
    statsHeatmaps: display.legacy_stats ? statsHeatmaps(stats) : [],
  };
}

/* F3.3: Anzeige der Basisstatistik (Daten kommen fertig berechnet von /api/matches/{id}/stats). */
function describedStatsRows(stats, columns) {
  if (!columns?.length) return [];
  return statisticEntries(stats).map(([name, row]) => {
    const cells = { ...row, name, average: decimal(row.average) };
    return Object.fromEntries(columns.map(([, key]) => [
      key, Array.isArray(cells[key]) ? cells[key].join(" · ") || DASH : cells[key] ?? DASH,
    ]));
  });
}

export function averageLabel(stats, name, scope = "match") {
  const row = stats?.[scope]?.[name];
  return row ? `Ø ${decimal(row.average)}` : "";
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
    const dropouts = live?.metrics?.cameras?.[id]?.dropouts;
    const seen = tracked && tracked[id];
    return {
      id,
      text: known ? known[0] : `Unbekannt: ${status || "(kein Status)"}`,
      ok: known ? known[1] : false,
      fps,
      dropouts: Number.isInteger(dropouts) && dropouts >= 0 ? String(dropouts) : "–",
      since: seen && seen.status === status ? sinceText(nowMs - seen.at) : "–",
    };
  });
}

const PROCESS_NUMBER = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 1 });

function processValue(value, unit) {
  return Number.isFinite(value) && value >= 0 ? `${PROCESS_NUMBER.format(value)} ${unit}` : "–";
}

// CPU als Anteil am Gesamtsystem (alle Kerne, wie der Task-Manager); RAM als Arbeitsspeicher des Prozesses.
export function cameraProcessRows(live) {
  return [["Worker", live?.metrics], ["Server", live?.server_metrics]].map(([label, metrics]) => {
    const cpu = processValue(metrics?.cpu_percent, "%");
    return `${label} · CPU ${cpu === "–" ? cpu : `${cpu} des Systems`} · RAM ${processValue(metrics?.rss_mb, "MB")}`;
  });
}

export function cameraOverall(live) {
  if (!live || !live.enabled) return "Keine Live-Erkennung aktiv.";
  const text = typeof live.calibration === "string" ? live.calibration : live.calibration?.status;
  const calibration = text ? ` · Kalibrierung: ${text}` : "";
  if (live.standby) {
    const problems = cameraRows(live, {}, 0)
      .filter((row) => !row.ok)
      .map((row) => `${row.id}: ${row.text}`);
    if (live.reason && live.reason !== "kein Spiel" && !problems.includes(live.reason)) problems.unshift(live.reason);
    return ["Kameras im Standby", "kein Spiel", ...problems].join(" · ") + calibration;
  }
  if (live.ready) return `Erkennung bereit${calibration}`;
  return `Erkennung gesperrt: ${live.reason || "Grund unbekannt"}${calibration}`;
}

export function diagnosticCaptureView(settings) {
  const available = settings?.available === true;
  const hint = settings == null ? "Einstellung wird geladen."
    : available ? "Gilt ab nächstem Spiel/Durchgang. Im Bestätigungsmodus sind Aufnahmen automatisch an."
    : "Aufnahmeverzeichnis fehlt (--test-data-dir).";
  return { checked: available && settings.diagnostic_captures === true, disabled: !available, hint };
}

const CALIBRATION_LIMITS_MM = { fit_rms_mm: 1.5, cv_rms_mm: 1.5, image_rms_mm: 1.8 };
const calibrationErrorIsMeasured = (value) => Number.isFinite(value) && value >= 0;

export function calibrationQuality(live) {
  const action = "Board leeren, Kamera und Lichtring prüfen und neu kalibrieren.";
  if (!live) return { tone: "neutral", summary: "Kalibrierstatus nicht verfügbar." };
  if (!live.enabled) return { tone: "neutral", summary: "Kalibrierung inaktiv." };
  const calibration = live.calibration;
  if (calibration?.error) return { tone: "bad", summary: "Kalibrierung nicht verwendbar.", action };
  if (!calibration?.dir) return { tone: "warn", summary: "Kalibrierung fehlt." };
  const cameras = Object.entries(calibration.cameras ?? {});
  const limits = Object.entries(CALIBRATION_LIMITS_MM);
  const failed = cameras.filter(([, quality]) => limits.some(([key, limit]) =>
    calibrationErrorIsMeasured(quality?.[key]) && quality[key] > limit));
  if (failed.length) {
    return { tone: "bad", summary: `Kalibrierung zu ungenau (${failed.map(([id]) => id).join(", ")}).`, action };
  }
  if (!cameras.length || cameras.some(([, quality]) =>
    limits.some(([key]) => !calibrationErrorIsMeasured(quality?.[key])))) {
    return { tone: "warn", summary: "Kalibrierung geladen, Messwerte unvollständig." };
  }
  const fit = Math.max(...cameras.map(([, quality]) => quality.fit_rms_mm));
  const value = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 1 }).format(fit);
  return { tone: "ok", summary: `Kalibrierung gut · Fit-Abweichung ca. ${value} mm` };
}

export function calibrationView(live) {
  if (!live?.enabled) return { summary: "Keine Live-Erkennung aktiv.", rows: [] };
  const calibration = live.calibration;
  if (!calibration?.dir) {
    return { summary: calibration?.error || "Kalibrierung noch nicht verfügbar.", rows: [] };
  }
  const date = calibration.created_at?.slice(0, 10) || "Datum unbekannt";
  const format = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 3 });
  const metrics = [
    ["cv_rms_mm", "RMS Kreuzvalidierung", "mm"],
    ["fit_rms_mm", "RMS Fit", "mm"],
    ["rms_px", "RMS Bild", "px"],
    ["image_rms_mm", "RMS Bild (größte Abweichung je Bild)", "mm"],
  ];
  const rows = Object.keys(calibration.cameras || {}).sort().map((id) => {
    const quality = calibration.cameras[id];
    const values = metrics.filter(([key]) => Number.isFinite(quality[key]))
      .map(([key, label, unit]) => `${label} ${format.format(quality[key])} ${unit}`);
    return `${id} · ${values.join(" · ") || "RMS nicht verfügbar"}`;
  });
  return { summary: `${calibration.dir} · ${date}`, rows };
}

export const CALIBRATION_PHASES = Object.freeze({
  capture: "Leerbilder aufnehmen", fit: "Fit berechnen", check: "Ergebnisse prüfen",
  save: "Kalibrierung speichern", activate: "Kalibrierung aktivieren",
});

export function calibrationJobView(live) {
  const job = live?.calibration_job;
  const active = live?.calibration?.dir;
  let blocked = "";
  if (!live?.enabled) blocked = "Keine Live-Erkennung aktiv.";
  else if (live.attached_match || live.standby === false) blocked = "Kalibrierung ist nur ohne gebundenes Spiel möglich.";
  else if (!live.running) blocked = "Kein Live-Worker verfügbar.";
  else if (job?.state === "running") blocked = "Ein Kalibrierauftrag läuft.";

  const format = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 3 });
  const rows = Object.entries(job?.cameras ?? {}).sort(([a], [b]) => a.localeCompare(b)).map(([id, camera]) => {
    const parts = [id, camera.ok === true ? "OK" : camera.reason || "Fehlgeschlagen"];
    if (Number.isFinite(camera.normal_rms_mm)) parts.push(`RMS Fit ${format.format(camera.normal_rms_mm)} mm`);
    if (Number.isFinite(camera.cv_rms_mm)) parts.push(`RMS Kreuzvalidierung ${format.format(camera.cv_rms_mm)} mm`);
    return parts.join(" · ");
  });
  let message = "";
  let activateDir = null;
  if (job?.state === "running") {
    const label = Object.hasOwn(CALIBRATION_PHASES, job.progress?.phase) && CALIBRATION_PHASES[job.progress.phase];
    const cameras = job.progress?.cameras?.join(", ");
    message = label ? `${label}${cameras ? ` · ${cameras}` : ""} …` : "Kalibrierauftrag läuft …";
  }
  if (job?.state === "failed") message = job.reason || "Kalibrierauftrag fehlgeschlagen.";
  if (job?.state === "done" && job.ok === true) {
    if (rows.length) {
      message = `Kalibrierung aufgenommen · ${job.dir}`;
      if (job.dir !== active) activateDir = job.dir;
    } else {
      message = `Kalibrierung aktiviert · ${job.dir}`;
    }
  }
  const previousDir = live?.previous_calibration_dir;
  return { blocked, message, rows, activateDir, previousDir: previousDir !== active ? previousDir || null : null };
}

export function calibrationComparison(live) {
  const active = live?.calibration;
  const job = live?.calibration_job;
  if (!active?.dir || job?.state === "running" || job?.dir === active.dir || !job?.cameras) return [];
  const format = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 3 });
  const signed = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 3, signDisplay: "exceptZero" });
  const metrics = [["Fit", "fit_rms_mm", "normal_rms_mm"], ["CV", "cv_rms_mm", "cv_rms_mm"]];
  const old = active.cameras ?? {};
  const ids = Object.keys(job.cameras);
  if (!ids.length) return [];
  return [...new Set([...Object.keys(old), ...ids])].sort().flatMap((camera) => metrics.map(([label, oldKey, newKey]) => {
    const before = old[camera]?.[oldKey];
    const after = job.cameras[camera]?.[newKey];
    const delta = calibrationErrorIsMeasured(before) && calibrationErrorIsMeasured(after) ? after - before : null;
    const roundingError = Number.EPSILON * Math.max(1, before, after);
    return {
      camera, label,
      before: calibrationErrorIsMeasured(before) ? format.format(before) : "—",
      after: calibrationErrorIsMeasured(after) ? format.format(after) : "—",
      delta: delta === null ? "—" : signed.format(delta),
      rating: delta === null ? "" : Math.abs(delta) + roundingError < 0.02 ? "gleich" : delta < 0 ? "besser" : "schlechter",
    };
  }));
}

/* HW3/H4: Kameras an ein beendetes/abgebrochenes Spiel gebunden → „Spiel lösen“ (POST end-test). `match` ist der
   Zustand des gebundenen Spiels (GET /api/matches/<id>); ein laufendes Spiel wird hier nie gelöst. */
export function calibrationReleaseView(live, match) {
  const id = live?.attached_match;
  if (!id || match?.match_id !== id || !["BEENDET", "ABGEBROCHEN"].includes(match.status)) return null;
  return { matchId: id, label: "Spiel lösen" };
}

export function calibrationReleaseText(code, data) {
  if (code === 200) return `Spiel gelöst.${data?.live?.standby ? " Kameras im Standby." : ""}`;
  if (code === 0) return "Keine Antwort vom Server. Der Status wird neu geladen.";
  if (data?.detail === "match_still_running") return "Das Spiel läuft noch. Bitte zuerst beenden oder abbrechen.";
  if (data?.detail === "different_match_attached") return "Inzwischen ist ein anderes Spiel gebunden.";
  return "Spiel konnte nicht gelöst werden.";
}

/* F3.8b: Regelhilfe X01 (RULE-002). Reine Texterzeugung aus der Konfiguration, keine Spiellogik. */
export { START_SCORES, IN_RULES, OUT_RULES } from "./modes/x01.js";
export { rulesHelp } from "./modes/index.js";

/* F3.8b: Anzeigeoptionen (UI-011). Speicherzugriff liegt in app.js; hier nur Normalisierung und Plan. */
export const DISPLAY_DEFAULTS = Object.freeze({ fontPercent: 100, highContrast: false, reducedMotion: null });
const FONT_PERCENTS = [100, 125, 150];

export function parseDisplayOptions(raw) {
  let data = null;
  try { data = typeof raw === "string" ? JSON.parse(raw) : null; } catch { data = null; }
  if (!data || typeof data !== "object" || Array.isArray(data)) return { ...DISPLAY_DEFAULTS };
  return {
    fontPercent: FONT_PERCENTS.includes(data.fontPercent) ? data.fontPercent : DISPLAY_DEFAULTS.fontPercent,
    highContrast: data.highContrast === true,
    reducedMotion: typeof data.reducedMotion === "boolean" ? data.reducedMotion : null,
  };
}

export function displayPlan(options, systemReducedMotion) {
  const o = { ...DISPLAY_DEFAULTS, ...(options || {}) };
  const classes = [];
  if (o.fontPercent === 125 || o.fontPercent === 150) classes.push(`fs-${o.fontPercent}`);
  if (o.highContrast) classes.push("hc");
  if (o.reducedMotion === null ? Boolean(systemReducedMotion) : o.reducedMotion) classes.push("rm");
  return { classes, scale: FONT_PERCENTS.includes(o.fontPercent) ? o.fontPercent / 100 : 1 };
}

/* F3.8b: Kompakte Spielerkarten (UI-005) ab 5 Spielern oder wenn die Karten nicht passen. */
export const COMPACT_MIN_PLAYERS = 5;
export const COMPACT_MAX_HEIGHT_RATIO = 0.6;
export function useCompactCards(count, metrics = {}) {
  if (count >= COMPACT_MIN_PLAYERS) return true;
  const m = metrics || {};
  return m.overflowX === true || (Number.isFinite(m.heightRatio) && m.heightRatio > COMPACT_MAX_HEIGHT_RATIO);
}
