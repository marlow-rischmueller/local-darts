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

function turnStatusFor(s, previous) {
  const number = visitNumber(s.current_visit_id, s.visit_phases);
  const phase = s.phase || (s.visit_phases || {})[s.current_visit_id];
  const heading = `Aufnahme ${number} · ${phase === "FINAL" ? "bestätigt" : "vorläufig"}`;
  if (s.status === "BEENDET") return `${heading}. Spiel gewonnen${s.winner ? `: ${s.winner}` : ""}.`;
  if (s.status === "ABGEBROCHEN") return `${heading}. Test beendet.`;
  if (s.status === "HISTORISCH_KONFLIKT") return `${heading}. Historischer Konflikt – Spielverlauf prüfen.`;
  if (s.mode === "PAUSE") return `${heading}. Pause – zum Weiterspielen fortsetzen.`;
  if (s.mode === "RECOVERY_PRUEFUNG") return `${heading}. Board prüfen – Wiederherstellung bestätigen.`;
  if (s.board === "TEILENTNAHME") return `${heading}. Teilentnahme – bitte alle Darts entfernen.`;

  const darts = (s.darts || []).filter((d) => d.visit_id === s.current_visit_id && !d.removed);
  if (s.provisional_bust || s.provisional_checkout || darts.length >= 3 || phase === "VORLAEUFIG_GESPERRT") {
    const result = s.provisional_bust ? "Überworfen (vorläufig). "
      : s.provisional_checkout ? "Checkout (vorläufig). " : "";
    return `${heading}. ${result}Bitte Darts entfernen.`;
  }

  const waiting = s.board === "UNBEKANNT" || !s.armed;
  if (darts.length) {
    const last = darts[darts.length - 1];
    const quality = last.source === "MANUELL" ? "manuell ergänzt"
      : `erkannt (${last.uncertain ? "UNSICHER" : "SICHER"})`;
    const next = waiting ? "Position prüfen. Board prüfen – Automatik wartet; manuelle Ergänzung möglich."
      : `Position prüfen oder weiterwerfen: bereit für Dart ${darts.length + 1}.`;
    return `${heading}. Dart ${darts.length} ${quality}. ${next}`;
  }
  if (waiting) return `${heading}. Board prüfen – Automatik wartet; manuelle Ergänzung möglich.`;

  // A manual next may retain a previously empty board. Only an observed new
  // empty-board transition can announce acceptance of the preceding visit.
  const tookOut = previous && previous.match_id === s.match_id
    && previous.current_visit_id !== s.current_visit_id
    && s.revision > previous.revision
    && previous.board !== "LEER_VERIFIZIERT" && s.board === "LEER_VERIFIZIERT"
    && (s.visit_phases || {})[previous.current_visit_id] === "FINAL";
  const accepted = tookOut
    ? `Board leer – Aufnahme ${visitNumber(previous.current_visit_id, s.visit_phases)} bestätigt. ` : "";
  return `${accepted}${heading}. Bereit für Dart 1.`;
}

export function viewModel(state, previousState = null) {
  const s = state || {};
  const scores = s.scores || {};
  const legs = s.legs || {};
  const sets = s.sets || {};
  const running = s.status !== "BEENDET" && s.status !== "ABGEBROCHEN";
  const players = Object.keys(scores).map((name) => ({
    name,
    rest: scores[name],
    legs: legs[name] ?? 0,
    sets: sets[name] ?? 0,
    active: running && name === s.current_player,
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
    warnings: Array.isArray(s.warnings) ? [...s.warnings] : [],
    armed: Boolean(s.armed),
    board: s.board ?? null,
    winner: s.winner ?? null,
    currentPlayer: s.current_player ?? null,
    visitId: s.current_visit_id ?? null,
    revision: s.revision ?? null,
    status: s.status ?? null,
    mode: s.mode ?? null,
    turnStatus: turnStatusFor(s, previousState),
  };
}
