/* Adapter für X01-Daten im bestehenden Austauschformat und die berechnete Regelhilfe. */

import { DASH, decimal, statisticEntries } from "./base.js";

export const version = "x01-v1";

const LEGACY_FIELDS = ["start_score", "in_rule", "out_rule", "legs_to_win_set", "sets_to_win_match"];
const NUMERIC_FIELDS = new Set(["legs_to_win_set", "sets_to_win_match"]);

export function readLegacyRules(form) {
  return Object.fromEntries(LEGACY_FIELDS.map((name) => {
    const item = form.elements.namedItem(name);
    return [name, name === "start_score" ? parseStartScore(item.value)
      : NUMERIC_FIELDS.has(name) ? Number(item.value) : item.value];
  }));
}

export function writeLegacyRules(form, values, sync) {
  for (const name of LEGACY_FIELDS) {
    const item = form.elements.namedItem(name);
    item.value = values[name];
    sync(item);
  }
}

export function legacySummary(config) {
  return `${config.start_scores ? "Handicap" : config.start_score} · ${OUT_RULES[config.out_rule]}`;
}

export function presentation(state) {
  const cards = Object.fromEntries(Object.entries(state.scores || {}).map(([name, value]) => [
    name, { value, detail: `Legs ${state.legs?.[name] ?? 0} · Sets ${state.sets?.[name] ?? 0}` },
  ]));
  const team = state.teams?.find(({ players }) => players.includes(state.current_player))?.name ?? state.current_player;
  const score = state.scores?.[team];
  const start = state.visit_start_score;
  return {
    cards,
    goal: state.checkout_hint,
    goal_label: "Checkout",
    visit_points: Number.isFinite(start) && Number.isFinite(score) ? start - score : null,
    restart_label: "Neues 501",
    provisional: state.provisional_bust
      ? { kind: "BUST_VORLAEUFIG", text: "Überworfen", banner: "Überworfen (vorläufig)" }
      : state.provisional_checkout
        ? { kind: "CHECKOUT_VORLAEUFIG", text: "Checkout", banner: "Checkout (vorläufig): noch kein Sieg" }
        : null,
    legacy_stats: true,
  };
}

export const statsColumns = [["Spieler", "name"], ["Average", "average"], ["First 9", "first9"], ["Darts", "darts"],
  ["Höchster Besuch", "highestVisit"], ["100+", "c100"], ["140+", "c140"], ["180", "c180"],
  ["Legs", "legsWon"], ["Höchstes Finish", "highestFinish"], ["Checkout-Quote", "checkout"]];

export function statsBlock(stats) {
  return statisticEntries(stats).map(([name, m]) => ({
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
  }));
}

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

export const START_SCORES = [301, 501, 701];
export const START_SCORE_MIN = 2;
export const START_SCORE_MAX = 100001;
export const START_SCORE_ERROR = `Startwert muss eine ganze Zahl von ${START_SCORE_MIN} bis ${START_SCORE_MAX} sein.`;
export const X01_STATS_SCOPE = "X01-Statistik umfasst 301, 501 und 701 mit gleichem Startwert für alle.";

export function parseStartScore(value) {
  const score = typeof value === "string" && /^\d+$/.test(value) ? Number(value) : value;
  return Number.isInteger(score) && score >= START_SCORE_MIN && score <= START_SCORE_MAX ? score : null;
}

export function startScoreOverrides(values, common) {
  const scores = values.map((value) => value === "" || value === undefined ? common : parseStartScore(value));
  if (scores.includes(null)) throw new RangeError(START_SCORE_ERROR);
  return scores.some((score) => score !== common) ? scores : undefined;
}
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
  const start = parseStartScore(config.start_score);
  if (start === null || !(config.in_rule in IN_RULES) || !(config.out_rule in OUT_RULES)) return null;
  const count = (v) => (Number.isInteger(Number(v)) && Number(v) >= 1 ? Number(v) : 1);
  return {
    start_score: start, in_rule: config.in_rule, out_rule: config.out_rule,
    start_scores: config.start_scores,
    legs_to_win_set: count(config.legs_to_win_set), sets_to_win_match: count(config.sets_to_win_match),
  };
}

const CORRECTION_TEXT = "Ein falscher Dart wird angetippt und dann mit Multiplikator und Zahl neu eingegeben oder auf dem Board verschoben. "
  + "Falsches Ereignis entfernen nimmt einen Dart zurück, Korrektur rückgängig stellt die Eingabe davor wieder her. "
  + "Der Spielstand wird nach jeder Korrektur komplett neu berechnet.";

function exampleLines(c) {
  const open = c.in_rule === "DOUBLE";
  const after = c.start_score - (open ? 160 : 180);
  if (after <= 1) return ["Beim Überwerfen gilt wieder der Rest zu Beginn der Aufnahme."];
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

export function help(config) {
  const section = (heading, text) => ({ heading, text });
  const c = validConfig(config);
  if (!c) {
    const list = (labels) => Object.values(labels).join(", ");
    return {
      known: false,
      title: "Regeln X01 (allgemein)",
      sections: [
        section("Ziel", `Wer seinen Rest als Erster genau auf 0 bringt, gewinnt das Leg. Der Startwert ist frei wählbar. Schnellwahl: ${START_SCORES.join(", ")}.`),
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
      section("Ziel", `${c.start_scores ? "Mit Handicap gilt der eingestellte Startwert je Spieler oder Team." :
        `Jeder Spieler startet bei ${c.start_score}.`} Wer den Rest als Erster genau auf 0 bringt, gewinnt das Leg.`),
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
