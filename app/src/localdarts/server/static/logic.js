/* PK-07: reine, DOM-freie Logik der TV-Oberfläche. */

const MAX_POLL_DELAY_MS = 10000;
const FIRST_POLL_DELAY_MS = 500;
const MODIFIER = { 1: "S", 2: "D", 3: "T" };
export const COUNT_UP = "count-up-v1";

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
  if (s.status === "BEENDET" && s.rules_version === COUNT_UP) return "UNENTSCHIEDEN";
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

function turnStatusFor(s, previous, live, capabilities, roundLabel) {
  const number = visitNumber(s.current_visit_id, s.visit_phases);
  const phase = s.phase || (s.visit_phases || {})[s.current_visit_id];
  const heading = `${roundLabel ? `${roundLabel} · ` : ""}Aufnahme ${number} · ${phase === "FINAL" ? "bestätigt" : "vorläufig"}`;
  if (s.status === "BEENDET" && roundLabel && !s.winner) return `${heading}. Unentschieden.`;
  if (s.status === "BEENDET") return `${heading}. Spiel gewonnen${s.winner ? `: ${s.winner}` : ""}.`;
  if (s.status === "ABGEBROCHEN") return `${heading}. Spiel abgebrochen.`;
  if (s.status === "HISTORISCH_KONFLIKT") return `${heading}. Historischer Konflikt – Spielverlauf prüfen.`;
  if (s.mode === "PAUSE") return `${heading}. Pause – zum Weiterspielen fortsetzen.`;
  if (s.bot_levels && Object.hasOwn(s.bot_levels, s.current_player)) {
    if (phase === "VORLAEUFIG_GESPERRT") {
      const result = s.provisional_bust ? "Überworfen. " : s.provisional_checkout ? "Checkout. " : "";
      return `${heading}. ${result}Bot-Aufnahme wird bestätigt.`;
    }
    return `${heading}. ${s.current_player} wirft.`;
  }
  if (s.mode === "RECOVERY_PRUEFUNG") return `${heading}. Board prüfen – Wiederherstellung bestätigen.`;
  const manual = live?.enabled === false || s.mode === "MANUELL";
  if (!manual && s.board === "UNBEKANNT" && live?.board_evidence === "referenz_veraltet"
      && capabilities.canRecaptureEmpty) {
    return `${heading}. Board nicht als leer erkannt – alle Darts entfernen, dann Leerbild neu aufnehmen`;
  }
  // P1.2a: Nach Worker-Start ist die Leer-Referenz unbestätigt. Bitte, kein Fehler; der Text nennt den echten Knopf.
  if (!manual && live?.board_evidence === "leerbild_bestaetigen" && capabilities.canRecaptureEmpty) {
    return `${heading}. Board leer? Darts entfernen, Hand weg, dann „Leerbild neu aufnehmen“.`;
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
  const countUp = s.rules_version === COUNT_UP;
  const roundLabel = countUp ? `Runde ${s.round_number} von ${s.rounds}` : null;
  const scores = s.scores || {};
  const legs = s.legs || {};
  const sets = s.sets || {};
  const running = s.status !== "BEENDET" && s.status !== "ABGEBROCHEN";
  const stats = capabilities.stats || null; // F3.3: optional, nur Anzeige
  const cards = s.teams || Object.keys(scores).map((name) => ({ name, players: [name] }));
  const currentTeam = cards.find((card) => card.players.includes(s.current_player))?.name;
  const players = cards.map(({ name, players: members }) => {
    const average = averageLabel(stats, name, s.teams ? "teams" : "match");
    return {
      name,
      rest: scores[name],
      legs: legs[name] ?? 0,
      sets: sets[name] ?? 0,
      active: running && name === currentTeam,
      ...(s.teams ? { members } : {}),
      ...(average ? { average } : {}),
    };
  });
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
  const score = scores[currentTeam];
  const start = s.visit_start_score;
  const sum = Number.isFinite(start) && Number.isFinite(score)
    ? (countUp ? score - start : start - score)
    : slots.reduce((acc, x) => acc + (x.voided ? 0 : segmentValue(x.segment)), 0);
  return {
    players,
    visit: { slots, sum, darts: mine, removed: mine.filter((d) => d.removed) },
    banner: bannerFor(s),
    checkout: countUp ? null : checkoutFor(s),
    ...(countUp ? { roundLabel, scoreLabel: "Summe" } : {}),
    warnings: Array.isArray(s.warnings) ? [...s.warnings] : [],
    armed: Boolean(s.armed),
    board: s.board ?? null,
    winner: s.winner ?? null,
    currentPlayer: s.current_player ?? null,
    visitId: s.current_visit_id ?? null,
    revision: s.revision ?? null,
    status: s.status ?? null,
    mode: s.mode ?? null,
    turnStatus: turnStatusFor(s, previousState, live, capabilities, roundLabel),
    statsRows: countUp ? statisticEntries(stats).map(([name, row]) => ({
      name, average: decimal(row.average), progress: row.progress?.join(" · ") || DASH,
    })) : statsBlock(stats),
    statsTiming: countUp ? "" : timingLabel(stats),
    statsExtras: countUp ? [] : statsExtras(stats),
    statsHeatmaps: countUp ? [] : statsHeatmaps(stats),
  };
}

/* F3.3: Anzeige der Basisstatistik (Daten kommen fertig berechnet von /api/matches/{id}/stats). */
const DASH = "–";
const decimal = (value) => (Number.isFinite(value) ? value.toFixed(2).replace(".", ",") : DASH);

export function averageLabel(stats, name, scope = "match") {
  const row = stats?.[scope]?.[name];
  return row ? `Ø ${decimal(row.average)}` : "";
}

function statisticEntries(stats) {
  if (!stats || !stats.match || !Array.isArray(stats.players)) return [];
  return [
    ...stats.players.filter((name) => stats.match[name]).map((name) => [name, stats.match[name]]),
    ...Object.entries(stats.teams || {}),
  ];
}

export function statsBlock(stats) {
  return statisticEntries(stats).map(([name, m]) => {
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

/* F3.3c: Doppelquote und häufigstes Feld je Spieler (Ausgabe ergänzt statsBlock, ändert es nicht). */
export function statsExtras(stats) {
  return statisticEntries(stats).map(([name, m]) => {
    const attempts = m.checkout_attempts;
    const doubles = attempts > 0
      ? `Doppel: ${m.checkout_hits}/${attempts} · ${Math.round(m.checkout_dart_rate * 100)} %` : "Doppel: –";
    let best = null;
    for (const [code, count] of Object.entries(m.segment_counts || {})) {
      if (best === null || count > best[1] || (count === best[1] && code < best[0])) best = [code, count];
    }
    return { name, doubles, favorite: best ? `Häufigstes Feld: ${best[0]} (${best[1]}×)` : "" };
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

export function cameraProcessRows(live) {
  return [["Worker", live?.metrics], ["Server", live?.server_metrics]].map(([label, metrics]) =>
    `${label} · CPU ${processValue(metrics?.cpu_percent, "%")} · RAM ${processValue(metrics?.rss_mb, "MB")}`);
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
  ];
  const rows = Object.keys(calibration.cameras || {}).sort().map((id) => {
    const quality = calibration.cameras[id];
    const values = metrics.filter(([key]) => Number.isFinite(quality[key]))
      .map(([key, label, unit]) => `${label} ${format.format(quality[key])} ${unit}`);
    return `${id} · ${values.join(" · ") || "RMS nicht verfügbar"}`;
  });
  return { summary: `${calibration.dir} · ${date}`, rows };
}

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
  if (job?.state === "running") message = "Kalibrierauftrag läuft …";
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

/* F3.8b: Regelhilfe X01 (RULE-002). Reine Texterzeugung aus der Konfiguration, keine Spiellogik. */
export const START_SCORES = [301, 501, 701];
export const IN_RULES = { STRAIGHT: "Straight In", DOUBLE: "Double In", MASTER: "Master In" };
export const OUT_RULES = { STRAIGHT: "Straight Out", DOUBLE: "Double Out", MASTER: "Master Out" };

const IN_TEXT = {
  STRAIGHT: "Jedes Feld zählt sofort, auch ein einfaches.",
  DOUBLE: "Erst ein Treffer im Double-Ring öffnet das Spiel. Darts davor zählen nicht.",
  MASTER: "Erst ein Treffer im Double- oder Triple-Ring öffnet das Spiel. Darts davor zählen nicht.",
};
const OUT_TEXT = {
  STRAIGHT: "Das Leg endet mit jedem Treffer, der den Rest genau auf 0 bringt.",
  DOUBLE: "Das Leg endet nur mit einem Double, das den Rest genau auf 0 bringt (das Bullseye zählt als Double).",
  MASTER: "Das Leg endet nur mit einem Double oder Triple, das den Rest genau auf 0 bringt.",
};

function validConfig(config) {
  if (!config || typeof config !== "object") return null;
  const start = Number(config.start_score);
  if (!START_SCORES.includes(start) || !(config.in_rule in IN_RULES) || !(config.out_rule in OUT_RULES)) return null;
  const count = (v) => (Number.isInteger(Number(v)) && Number(v) >= 1 ? Number(v) : 1);
  return {
    start_score: start, in_rule: config.in_rule, out_rule: config.out_rule,
    legs_to_win_set: count(config.legs_to_win_set), sets_to_win_match: count(config.sets_to_win_match),
  };
}

const CORRECTION_TEXT = "Ein falscher Dart wird angetippt und dann mit Multiplikator und Zahl neu eingegeben oder auf dem Board verschoben. "
  + "Falsches Ereignis entfernen nimmt einen Dart zurück, Korrektur rückgängig stellt die Eingabe davor wieder her. "
  + "Der Spielstand wird nach jeder Korrektur komplett neu berechnet.";

function exampleLines(c) {
  const open = c.in_rule === "DOUBLE";
  const after = c.start_score - (open ? 160 : 180);
  const first = open
    ? `Aufnahme D20, T20, T20 = 160 Punkte (das Double öffnet): ${c.start_score} - 160 = ${after}.`
    : `Aufnahme T20, T20, T20 = 180 Punkte: ${c.start_score} - 180 = ${after}.`;
  const finish = { STRAIGHT: "Checkout: Bei Rest 20 beendet S20 das Leg.",
    DOUBLE: "Checkout: Bei Rest 40 beendet D20 das Leg.",
    MASTER: "Checkout: Bei Rest 60 beendet T20 das Leg." }[c.out_rule];
  const bust = { STRAIGHT: "Überworfen: Bei Rest 20 ergibt T20 minus 40, die Aufnahme zählt nicht.",
    DOUBLE: "Überworfen: Bei Rest 20 ergibt S20 genau 0 ohne Double, die Aufnahme zählt nicht.",
    MASTER: "Überworfen: Bei Rest 20 ergibt S20 genau 0 ohne Double oder Triple, die Aufnahme zählt nicht." }[c.out_rule];
  return [first, finish, bust];
}

export function rulesHelp(config) {
  const section = (heading, text) => ({ heading, text });
  if (config?.rules_version === COUNT_UP) {
    const format = config.rounds === 1 ? "Das Spiel läuft über eine Runde." : `Das Spiel läuft über ${config.rounds} Runden.`;
    return {
      known: true,
      title: "Count Up (Vorschau)",
      sections: [
        section("Ziel", "Die höchste Summe gewinnt. Bei gleicher Höchstsumme endet das Spiel unentschieden."),
        section("Ablauf", `${format} Pro Runde hat jeder Spieler eine Aufnahme mit bis zu drei Darts. Die Punkte eines Teams werden addiert.`),
        section("Korrektur", "Eine Feldkorrektur nach Spielende öffnet die letzte Aufnahme zur erneuten Bestätigung."),
      ],
      example: ["T20, D25 und S25 ergeben zusammen 135 Punkte."],
      note: "",
    };
  }
  const c = validConfig(config);
  if (!c) {
    const list = (labels) => Object.values(labels).join(", ");
    return {
      known: false,
      title: "Regeln X01 (allgemein)",
      sections: [
        section("Ziel", `Wer den Rest von ${START_SCORES.join(", ")} (je nach Spiel) als Erster genau auf 0 bringt, gewinnt das Leg.`),
        section("Eingang", `Wählbar: ${list(IN_RULES)}. Bei Straight In zählt jedes Feld, bei Double In erst ein Double, bei Master In erst ein Double oder Triple.`),
        section("Ausgang", `Wählbar: ${list(OUT_RULES)}. Der letzte Dart muss den Rest genau auf 0 bringen und zur Ausgangsregel passen.`),
        section("Überwerfen", "Unter 0, auf 0 mit falschem Feld oder (bei Double und Master Out) auf Rest 1 zählt die Aufnahme nicht; der Rest bleibt wie zu Beginn der Aufnahme."),
        section("Legs und Sets", "Die Anzahl der Legs je Set und der Sets wird beim Start festgelegt."),
        section("Korrektur", CORRECTION_TEXT),
      ],
      example: exampleLines({ start_score: 501, in_rule: "STRAIGHT", out_rule: "DOUBLE" }),
      note: "Die Konfiguration dieses Spiels ist auf diesem Gerät nicht bekannt. Gezeigt werden alle Varianten.",
    };
  }
  const bustOne = c.out_rule === "STRAIGHT"
    ? "Die Aufnahme zählt nicht (Bust), wenn der Rest unter 0 fällt. Der Rest bleibt wie zu Beginn der Aufnahme."
    : `Die Aufnahme zählt nicht (Bust), wenn der Rest unter 0 fällt, auf 0 mit einem Feld ohne ${OUT_RULES[c.out_rule]} oder auf Rest 1 steht. Der Rest bleibt wie zu Beginn der Aufnahme.`;
  const format = c.legs_to_win_set === 1 && c.sets_to_win_match === 1
    ? "Ein Leg entscheidet das Spiel."
    : `Ein Set gewinnt, wer ${c.legs_to_win_set} Leg(s) gewinnt. Das Spiel gewinnt, wer ${c.sets_to_win_match} Set(s) gewinnt.`;
  return {
    known: true,
    title: `Regeln ${c.start_score} · ${IN_RULES[c.in_rule]} · ${OUT_RULES[c.out_rule]}`,
    sections: [
      section("Ziel", `Jeder Spieler startet bei ${c.start_score}. Wer den Rest als Erster genau auf 0 bringt, gewinnt das Leg.`),
      section("Eingang", `${IN_RULES[c.in_rule]}: ${IN_TEXT[c.in_rule]}`),
      section("Ausgang", `${OUT_RULES[c.out_rule]}: ${OUT_TEXT[c.out_rule]}`),
      section("Überwerfen", bustOne),
      section("Legs und Sets", format),
      section("Korrektur", CORRECTION_TEXT),
    ],
    example: exampleLines(c),
    note: "",
  };
}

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
