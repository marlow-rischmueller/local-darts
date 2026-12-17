/* U-Neu: Anzeige-Modell der Spielansicht (rein). Baut auf viewModel() der bisherigen Oberfläche auf,
   zeigt aber keine Kennzeichnung der Erkennungssicherheit (E-135) und eine Statuszeile nur, wenn etwas zu tun ist. */
import { restartTakeout, viewModel } from "../logic.js";
import { bestOf, cricketMarks, HANDICAP_RULES } from "./model.js";
import { fieldLabel } from "./fieldnav.js";

const ENDED = new Set(["BEENDET", "ABGEBROCHEN"]);
// Reine Wurfaufforderungen sind kein Handlungsbedarf: sie stehen als „Dart n von 3“ in der Kopfzeile.
const PLAIN = /^(Dart \d bitte werfen|Dart \d manuell eingeben|Position prüfen und den nächsten Dart manuell eingeben)\.$/;
const RULE_INITIAL = { STRAIGHT: "S", DOUBLE: "D", MASTER: "M" };

export const isEnded = (state) => ENDED.has(state?.status);

export function isBotTurn(state) {
  return Boolean(state && (Object.hasOwn(state.bot_levels ?? {}, state.current_player)
    || Object.hasOwn(state.ghost_sources ?? {}, state.current_player)));
}

export function currentDarts(state) {
  return (state?.darts ?? []).filter((d) => d.visit_id === state.current_visit_id && !d.removed)
    .sort((a, b) => a.slot - b.slot);
}

export function canEnterDarts(state) {
  return Boolean(state) && state.status === "LAEUFT" && state.mode !== "PAUSE" && !isBotTurn(state)
    && state.phase !== "FINAL" && state.phase !== "VORLAEUFIG_GESPERRT" && currentDarts(state).length < 3;
}

export function canCorrect(state) {
  return Boolean(state) && state.status === "LAEUFT" && state.mode !== "PAUSE" && state.phase !== "FINAL" && !isBotTurn(state);
}

// Position korrigieren: wie canCorrect, zusätzlich nach Spielende, wenn der Modus es erlaubt (Kamera-Ausbullen).
export function canCorrectPosition(state) {
  if (canCorrect(state)) return true;
  return Boolean(state) && state.status === "BEENDET" && state.mode !== "PAUSE" && Boolean(state.presentation?.can_correct_finished);
}

export const dartPoint = (d) => (d.corrected ? d.corrected_position : d.position);

/* Statuszeile: {tone: "info"|"warn", text, detail, action: {kind, label}|null} oder null. */
export function gameStatus(state, vm, live, selection = null) {
  if (!state) return null;
  if (selection?.dartIndex != null) {
    const ring = { SI: "Inneres Single", SO: "Äußeres Single" }[selection.field?.ring];
    const label = selection.segment ? ` → ${ring ? `${ring} ${selection.field.number}` : fieldLabel(selection.segment)}` : "";
    return {
      tone: "info",
      text: `Dart ${selection.dartIndex + 1} ändern${label}`,
      detail: selection.stage === "adjust"
        ? "Enter oder Loslassen bestätigt; Feld antippen setzt neu, Esc bricht ab."
        : "Feld im Board antippen, Marker ziehen oder mit den Pfeiltasten fein verschieben (Umschalt: grob); Esc bricht ab.",
      action: { kind: "deselect", label: "Abbrechen" },
    };
  }
  if (state.status === "ABGEBROCHEN") return { tone: "warn", text: "Spiel abgebrochen.", detail: "", action: { kind: "home", label: "Neues Spiel" } };
  if (state.status === "BEENDET") return null;
  if (state.mode === "PAUSE") return { tone: "info", text: "Spiel pausiert.", detail: "", action: { kind: "resume", label: "Fortsetzen" } };
  const flags = vm.actionFlags ?? [];
  const instruction = vm.turnInstruction ?? "";
  const takeout = /entfernen|Darts ziehen/.test(instruction);
  const nextLabel = vm.presentation?.next_label ?? "Weiter";
  if (PLAIN.test(instruction) && !flags.length) return null;
  const warn = vm.presentation?.bull_off?.position_missing ? true : takeout ? false : Boolean(live?.reference_hint) || flags.length > 0 || /prüfen|gesperrt|ausgefallen/i.test(instruction);
  const bust = state.provisional_bust;
  return {
    tone: bust || warn ? "warn" : "info",
    text: PLAIN.test(instruction) ? flags[0] : instruction,
    detail: [takeout && !restartTakeout(live) ? `Danach ist der nächste Spieler dran. Board schon leer? „${nextLabel}“ tippen.` : "",
      ...(PLAIN.test(instruction) ? flags.slice(1) : flags)].filter(Boolean).join(" "),
    action: takeout && !isBotTurn(state) ? { kind: "next", label: nextLabel } : null,
  };
}

export function buildGameView(state, { live = null, config = null, stats = null, selection = null, canRecaptureEmpty = false } = {}) {
  const vm = viewModel(state, null, live, { stats, canRecaptureEmpty });
  const best = bestOf(config);
  const display = vm.presentation ?? {};
  const players = vm.players.map((p) => {
    const row = stats?.[state.teams ? "teams" : "match"]?.[p.name];
    const card = display.cards?.[p.name];
    const detail = display.legacy_stats || card?.marked || card?.holes ? "" : card?.detail ?? "";
    // Cricket: Marks je Zahl als eigene Zeile statt Fließtext (gleiche Serverdaten).
    const marks = String(state.rules_version ?? "").startsWith("cricket") ? cricketMarks(detail) : null;
    const rules = HANDICAP_RULES.flatMap(({ wire, choices }) => {
      const rule = Object.hasOwn(state[wire] ?? {}, p.name) ? state[wire][p.name] : undefined;
      return rule ? [{ code: RULE_INITIAL[rule] + (wire === "in_rules" ? "I" : "O"), label: choices[rule] }] : [];
    });
    return {
      ...p,
      marks,
      rules,
      bingo: card?.marked,
      playoff: card?.playoff,
      detail: marks ? "" : detail,
      average: Number.isFinite(row?.average) ? row.average : null,
      darts: Number.isInteger(row?.darts) ? row.darts : null,
    };
  });
  const darts = currentDarts(state);
  const perVisit = display.slots_per_visit ?? 3;
  const slots = Array.from({ length: perVisit }, (_, i) => i).map((i) => {
    const d = darts.find((x) => x.slot === i + 1);
    return d ? { index: i, dartId: d.dart_id, segment: d.segment, label: fieldLabel(d.segment), effect: d.effect,
      corrected: Boolean(d.corrected), voided: Boolean(d.voided) }
      : { index: i, dartId: null, segment: null, label: "–", empty: true };
  });
  const parts = [];
  if (vm.roundLabel) parts.push(vm.roundLabel);
  if (best.active) {
    parts.push(best.showSets ? `Set ${state.set_number ?? 1} · Leg ${state.leg_number ?? 1}` : `Leg ${state.leg_number ?? 1}`);
    parts.push(best.text);
  }
  const running = state.status === "LAEUFT";
  const dartNo = Math.min(perVisit, darts.length + 1);
  return {
    vm,
    best,
    players,
    slots,
    sum: vm.visit.sum,
    bust: Boolean(state.provisional_bust),
    checkout: running ? vm.checkout?.text ?? null : null,
    checkoutLabel: display.goal_label ?? "Checkout",
    progress: parts.join(" · "),
    throwLabel: running && !isBotTurn(state) && canEnterDarts(state) ? (perVisit === 1 ? "Ein Dart" : `Dart ${dartNo} von ${perVisit}`) : "",
    showSum: display.show_visit_sum !== false,
    status: gameStatus(state, vm, live, selection),
    canUndo: canCorrect(state) && darts.length > 0,
    canNext: running && state.mode !== "PAUSE" && !isBotTurn(state),
    manual: !live?.enabled || state.mode === "MANUELL",
  };
}

/* F3.11 C: ab 5 Spielern kompakt – aktiver Spieler groß, die nächsten zwei sichtbar, übrige als scrollbare Liste
   in Wurfreihenfolge. Bis 4 Spieler null (bisherige Kartenansicht unverändert). */
export const COMPACT_FROM = 5;
export function compactPlayers(players, next = 2) {
  if (!Array.isArray(players) || players.length < COMPACT_FROM) return null;
  const at = Math.max(0, players.findIndex((p) => p.active));
  const order = players.map((_, k) => players[(at + k) % players.length]);
  return { active: order[0], next: order.slice(1, 1 + next), rest: order.slice(1 + next) };
}

/* Siegbildschirm: Kennzahlen des Siegers und Checkout aus der Schlussaufnahme. */
export function winSummary(state, stats) {
  const winner = state?.winner ?? null;
  const darts = (state?.darts ?? []).filter((d) => !d.removed && !d.voided);
  const lastVisit = [...darts].reverse().find((d) => d.player === winner || d.team === winner)?.visit_id
    ?? darts[darts.length - 1]?.visit_id;
  const finish = darts.filter((d) => d.visit_id === lastVisit);
  const row = stats?.match?.[winner] ?? stats?.teams?.[winner] ?? null;
  const others = Object.entries(state?.scores ?? {}).filter(([name]) => name !== winner)
    .map(([name, score]) => ({ name, score }));
  return {
    winner,
    draw: state?.status === "BEENDET" && !winner,
    checkout: finish.map((d) => fieldLabel(d.segment)),
    checkoutPoints: Number.isInteger(row?.highest_finish) && finish.length ? finishPoints(finish) : null,
    average: row?.average ?? null,
    highest: row?.highest_visit ?? null,
    doubleHits: row?.legs_won ?? null,
    doubleAttempts: row?.checkout_chances ?? null,
    doubleRate: row?.checkout_rate ?? null,
    darts: row?.darts ?? null,
    others,
  };
}

function finishPoints(darts) {
  const value = (s) => { const m = /^([SDT])(\d+)$/.exec(s); return m ? { S: 1, D: 2, T: 3 }[m[1]] * Number(m[2]) : 0; };
  return darts.reduce((sum, d) => sum + (Number.isFinite(d.effect) ? d.effect : value(d.segment)), 0);
}
