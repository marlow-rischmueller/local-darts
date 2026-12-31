/* U-Neu (E-137): reine, DOM-freie Logik der neuen Oberfläche: Adressen, Modus-Katalog, Aufstellung, Anzeige-Werte.
   Spielregeln und Buchung bleiben auf dem Server; hier wird nur aufbereitet. */

import { IN_RULES, OUT_RULES, parseStartScore, startScoreOverrides, START_SCORE_ERROR } from "../modes/x01.js";

/* Adressen ---------------------------------------------------------------------------------------------------- */
const PAGES = new Set(["start", "setup", "spiel", "sieg", "profile", "streuung", "system", "turnier"]);

export function parseRoute(hash) {
  const raw = String(hash ?? "").replace(/^#\/?/, "");
  const parts = raw.split("/").filter(Boolean).map((part) => {
    try { return decodeURIComponent(part); } catch { return part; }
  });
  const page = PAGES.has(parts[0]) ? parts[0] : "start";
  const known = PAGES.has(parts[0]) || raw === "";
  return { page, id: known ? parts[1] ?? null : null, sub: known ? parts[2] ?? null : null, known };
}

export function routeHash(page, id = null, sub = null) {
  return `#/${[page, id, sub].filter((x) => x !== null && x !== undefined && x !== "")
    .map((x) => encodeURIComponent(String(x))).join("/")}`;
}

export function parentRoute(route, systemOrigin = null) {
  if (route.page === "streuung" && route.sub) {
    if (route.id === "profil") return routeHash("profile", route.sub);
    if (route.id === "spiel") return routeHash("sieg", route.sub);
  }
  if (route.page === "profile" && route.id) return routeHash("profile");
  if (route.page === "turnier" && route.id) return routeHash("turnier");
  if (route.page === "spiel" && route.sub) return routeHash("sieg", route.id);
  if (route.page === "system") {
    if (route.sub) return routeHash("system", systemTab(route.id));
    if (parseRoute(systemOrigin).page === "spiel") return systemOrigin;
  }
  return routeHash("start");
}

// Verlauf (U5): Wechsel innerhalb der System-Seiten (Reiter, Untermenüs) ersetzt den Verlaufseintrag statt einen neuen
// anzulegen, damit „Zurück“ direkt in das Spiel bzw. die vorherige Hauptseite führt.
export function replacesHistory(current, target) {
  return current?.page === "system" && target?.page === "system" && Boolean(target.known);
}

/* Modus-Katalog ----------------------------------------------------------------------------------------------- */
export const CATEGORIES = Object.freeze([
  { key: "x01", title: "X01", text: "Der Klassiker: von 301, 501 oder 701 auf genau 0." },
  { key: "cricket", title: "Cricket", text: "15 bis 20 und Bull schließen, Punkte sammeln." },
  { key: "training", title: "Training & Übungen", text: "Checkouts, Segmente und Ziele gezielt üben." },
  { key: "party", title: "Party", text: "Für Runden mit Freunden: schnelle Spiele mit Pfiff." },
  { key: "other", title: "Weitere Modi", text: "" },
]);

const TRAINING = new Set(["checkout-121", "random-checkout", "finish-170", "checkout-training", "segment-training",
  "streuung-vermessen", "target-training", "around-the-clock", "bobs-27", "round-the-world", "catch-40"]);
const PARTY = new Set(["count-up", "highscore", "shanghai", "halve-it", "bermuda", "killer", "gotcha", "elimination",
  "monster-hunt", "fruit-samurai", "bingo", "golf", "treasure-hunt", "space-defense", "battleship"]);

export function categoryOf(mode) {
  const id = mode?.form_id ?? "";
  if (id === "x01") return "x01";
  if (id.startsWith("cricket")) return "cricket";
  if (TRAINING.has(id)) return "training";
  if (PARTY.has(id)) return "party";
  return "other";
}

export function groupModes(modes) {
  const groups = CATEGORIES.map((category) => ({ ...category, modes: [] }));
  for (const mode of modes ?? []) {
    if (mode.rules_version === "bull-off-v1") continue; // Ausbullen gehört in den Spielstart, nicht in die Moduswahl
    groups.find((group) => group.key === categoryOf(mode)).modes.push(mode);
  }
  return groups.filter((group) => group.modes.length);
}

/* Startseite (U1): Cricket erscheint nur als eine Kachel „Cricket“; die Varianten (Cut-Throat, No Score, …) wählt man im
   Cricket-Setup. Katalog und Server-API bleiben unverändert (jede Variante ist weiter ein eigener Modus). */
export const CRICKET_HOME = "cricket-standard";

export function startGroups(modes) {
  return groupModes(modes).map((group) => group.key !== "cricket" ? group
    : { ...group, modes: group.modes.filter((m) => m.form_id === CRICKET_HOME).map((m) => ({ ...m, name: "Cricket" })) })
    .filter((group) => group.modes.length);
}

export function cricketVariants(modes) {
  return (modes ?? []).filter((m) => categoryOf(m) === "cricket");
}

// Kurzname der Variante für die Auswahl im Setup („Cricket Cut-Throat“ → „Cut-Throat“).
export const variantLabel = (mode) => (mode?.form_id === CRICKET_HOME ? "Standard" : String(mode?.name ?? "").replace(/^Cricket\s+/, ""));

export const fieldDefaults = (mode) => Object.fromEntries((mode?.fields ?? []).map((f) => [f.name, f.default]));

function fieldValue(field, values) {
  const value = values?.[field.name];
  return value === null && field.none_label ? null : value ?? field.default;
}

const X01_TLDR = "Von {start_score} genau auf 0 herunterwerfen. Wer überwirft, dessen Aufnahme zählt nicht.";

function fillText(text, values) {
  return String(text).replace(/\{(\w+)\}/g, (_, name) => String(values?.[name] ?? ""));
}

// Kurzregel (TL;DR): erster Satz der ersten Regel-Abschnitte, Platzhalter mit den gewählten Werten gefüllt.
export function modeTldr(mode, values = null) {
  const data = { ...fieldDefaults(mode), ...(values ?? {}) };
  if (mode?.form_id === "x01") {
    const out = { DOUBLE: " Der letzte Dart muss ein Double sein.", MASTER: " Der letzte Dart muss ein Double oder Triple sein." };
    return fillText(X01_TLDR, data) + (out[data.out_rule] ?? "");
  }
  // Cricket-Varianten teilen „Ablauf“; erst ab „Marks“ unterscheiden sie sich.
  const sections = (mode?.help_sections ?? []).slice(mode?.form_id?.startsWith("cricket") ? 1 : 0);
  if (!sections.length) return "";
  const texts = sections.slice(0, 2).map((s) => fillText(s.text, data));
  const first = (text) => (/^(.*?[.!?])(\s|$)/.exec(text)?.[1] ?? text);
  return texts.map(first).join(" ");
}

export function modeRules(mode, values = null) {
  const data = { ...fieldDefaults(mode), ...(values ?? {}) };
  return {
    sections: (mode?.help_sections ?? []).map((s) => ({ heading: s.heading, text: fillText(s.text, data) })),
    example: (mode?.help_example ?? []).map((text) => fillText(text, data)),
  };
}

export function choiceLabel(field, value) {
  return field?.choices?.find((c) => c.value === value)?.label ?? String(value);
}

export const HANDICAP_RULES = [
  { field: "in_rule", wire: "in_rules", player: "inRule", team: "teamInRules", label: "Eingang", choices: IN_RULES },
  { field: "out_rule", wire: "out_rules", player: "outRule", team: "teamOutRules", label: "Ausgang", choices: OUT_RULES },
];

export function handicapRuleSummary(names, ruleFor) {
  return names.map((name, index) => {
    const labels = HANDICAP_RULES.map((rule) => rule.choices[ruleFor(rule, name, index)]).filter(Boolean);
    return labels.length ? `${name} ${labels.join(" / ")}` : "";
  }).filter(Boolean).join(" · ");
}

export function modeSummary(mode, config) {
  if (!mode) return "";
  const parts = (mode.summary ?? []).map((name) => {
    const field = mode.fields.find((f) => f.name === name);
    if (!field) return "";
    const value = fieldValue(field, config);
    if (value === null) return field.none_label;
    if (name === "start_score") return config?.start_scores ? "Handicap" : String(value);
    if (field.choices) return choiceLabel(field, value);
    return field.type === "integer" ? `${value} ${field.label}` : String(value); // Freitext (z. B. Zielliste) ohne Erklärtext
  }).filter(Boolean);
  if (mode.show_name_in_summary) parts.unshift(mode.name);
  const overrides = handicapRuleSummary(config?.teams?.map((t) => t.name) ?? config?.players ?? [],
    ({ field, wire }, _, index) => config[wire]?.[index] === config[field] ? undefined : config[wire]?.[index]);
  return [...parts, overrides].filter(Boolean).join(" · ");
}

/* Best of: legs_to_win_set / sets_to_win_match sind „Erster mit n“. */
export function bestOf(config) {
  const legs = Number(config?.legs_to_win_set) || 1;
  const sets = Number(config?.sets_to_win_match) || 1;
  const active = legs > 1 || sets > 1;
  const text = !active ? "" : sets > 1
    ? `Best of ${2 * sets - 1} Sets · je Set Best of ${2 * legs - 1} Legs`
    : `Best of ${2 * legs - 1} Legs`;
  return { active, legs, sets, showSets: sets > 1, text };
}

/* Aufstellung ------------------------------------------------------------------------------------------------- */
export const MAX_PLAYERS = 4; // Vorgabe für Modi ohne max_players (Altstand); Server liefert die Höchstzahl je Modus.
export const MAX_BOT_PLAYERS = 4; // Partien mit Bot oder Ghost behalten 4 Plätze (F3.11 C).
export const MAX_TEAM_PLAYERS = 8; // Teams: bis 4 Teams zu je 2 Spielern
export const TEAM_NAMES = Object.freeze(["Team A", "Team B", "Team C", "Team D"]);
export const hasBots = (entries = []) => entries.some((e) => e.kind === "bot" || e.kind === "ghost");
// Gleiche Grenze wie der Server (game/config.py lineup_limit): Modus-Höchstzahl, mit Bot/Ghost höchstens 4, Teams 8.
export function maxPlayers(teams, mode = null, entries = []) {
  if (teams) return MAX_TEAM_PLAYERS;
  const limit = Number.isInteger(mode?.max_players) ? mode.max_players : MAX_PLAYERS;
  return hasBots(entries) ? Math.min(limit, MAX_BOT_PLAYERS) : limit;
}
export const BOT_LEVELS = Object.freeze([20, 30, 40, 50, 60, 70, 80, 90, 100]);

// Eintrag: {kind: "profile"|"guest"|"bot"|"ghost", id?, name?, level?}
export function entryLabel(entry, profiles = new Map()) {
  if (entry.kind === "profile") return profiles.get(entry.id)?.name ?? "Profil";
  if (entry.kind === "guest") return entry.name?.trim() || "Gast";
  if (entry.kind === "bot") return `Bot ${entry.level}`;
  if (entry.kind === "ghost") return `Ghost von ${profiles.get(entry.id)?.name ?? "Profil"}`;
  return "?";
}

export function placeFor(entry, slot) {
  if (entry.kind === "profile") return { slot, profile_id: entry.id };
  if (entry.kind === "bot") return { slot, bot_level: entry.level };
  if (entry.kind === "ghost") return { slot, ghost_profile_id: entry.id, ...(entry.legs ? { ghost_legs: entry.legs } : {}) };
  return { slot, guest_name: entry.name ?? "" };
}

export function lineupProblem(entries, mode, teams = false) {
  const min = mode?.minimum_players ?? 1;
  if (entries.length < min) return min > 1 ? `Bitte mindestens ${min} Spieler wählen.` : "Bitte Spieler hinzufügen.";
  const limit = maxPlayers(teams, mode, entries);
  if (entries.length > limit) return `Höchstens ${limit} Spieler${hasBots(entries) && !teams && limit < maxPlayers(teams, mode) ? " mit Bot oder Ghost" : ""}.`;
  if (teams) {
    const sizes = TEAM_NAMES.map((_, t) => entries.filter((e) => (e.team ?? 0) === t).length);
    if (sizes.filter(Boolean).length < 2) return "Für Teams mindestens zwei Teams bilden.";
    if (sizes.some((n) => n > 2)) return "Höchstens zwei Spieler je Team.";
  }
  if (entries.some((e) => e.kind === "guest" && !e.name?.trim())) return "Gastname fehlt – bitte eingeben.";
  if (mode && !mode.bots && entries.some((e) => e.kind === "bot" || e.kind === "ghost")) {
    return `${mode.name} unterstützt keine Bots.`;
  }
  const names = entries.filter((e) => e.kind === "guest").map((e) => e.name.trim().toLowerCase());
  if (new Set(names).size !== names.length) return "Gastnamen müssen verschieden sein.";
  return "";
}

export function matchBody(mode, values, entries, teams = false, teamNames = TEAM_NAMES) {
  const rules = { rules_version: mode.rules_version };
  for (const field of mode.fields) {
    const value = fieldValue(field, values);
    rules[field.name] = value !== null && field.type === "integer" ? Number(value) : value;
  }
  const body = { ...rules, lineup: entries.map((entry, index) => placeFor(entry, index + 1)) };
  if (teams) body.teams = teamsFor(entries, teamNames);
  if (mode.form_id === "x01") {
    body.start_score = parseStartScore(values?.start_score ?? rules.start_score);
    if (body.start_score === null) throw new RangeError(START_SCORE_ERROR);
    const raw = teams ? body.teams.map(({ players }) => values?.teamStartScores?.[entries[players[0] - 1].team ?? 0])
      : entries.map((entry) => entry.startScore);
    const scores = startScoreOverrides(raw, body.start_score);
    if (scores) body.start_scores = scores;
    const groups = teams ? body.teams.map(({ players }) => players.map((slot) => entries[slot - 1]))
      : entries.map((entry) => [entry]);
    for (const { field, wire, player, team, choices } of HANDICAP_RULES) {
      const common = body[field];
      const overrides = groups.map((group) => {
        const entry = group[0];
        const rule = teams ? values?.[team]?.[entry.team ?? 0] : entry[player];
        return group.some((member) => member.kind === "ghost") || !Object.hasOwn(choices, rule) ? common : rule;
      });
      if (overrides.some((rule) => rule !== common)) body[wire] = overrides;
    }
  }
  return body;
}

// Teams in Reihenfolge des ersten Auftretens in der Aufstellung; Plätze = Positionen der Aufstellung.
export function teamsFor(entries, names = TEAM_NAMES) {
  const order = [];
  entries.forEach((e) => { const t = e.team ?? 0; if (!order.includes(t)) order.push(t); });
  return order.map((t) => ({ name: teamName(names, t), players: entries.flatMap((e, i) => ((e.team ?? 0) === t ? [i + 1] : [])) }));
}

// Eigener Teamname (getrimmt) oder Standardname „Team A“ …
export const teamName = (names, index) => String(names?.[index] ?? "").trim() || TEAM_NAMES[index];

export function teamNameProblem(entries, names) {
  const used = [...new Set(entries.map((e) => e.team ?? 0))].map((t) => teamName(names, t).toLowerCase());
  if (new Set(used).size !== used.length) return "Teamnamen müssen verschieden sein.";
  return "";
}

/* Ghost: Anzahl der jüngsten Legs des Profils, aus denen der Ghost seine Aufnahmen nimmt (Server: ghost_legs 1–5). */
export const GHOST_LEGS = Object.freeze([1, 2, 3, 4, 5]);

// Teamnamen aus einer gespeicherten Konfiguration (Reihenfolge = Teamindex der Einträge).
export const teamNamesFromConfig = (config) => (config?.teams ?? []).map((t) => t.name);

// Gespeicherte Konfiguration (/api/matches/{id}/config bzw. /api/match-setup/last) → Einträge in Wurfreihenfolge.
export function entriesFromConfig(config) {
  const profiles = config?.profiles ?? {};
  const bots = config?.bots ?? {};
  const teamOf = (name) => {
    const index = (config?.teams ?? []).findIndex((team) => team.players.includes(name));
    return index < 0 ? {} : { team: index };
  };
  return (config?.players ?? []).map((name, index) => {
    const entry = { ...entryFor(name), ...teamOf(name) };
    if (!config.teams) {
      if (config.start_scores) entry.startScore = config.start_scores[index];
      for (const { field, wire, player } of HANDICAP_RULES) {
        const value = config[wire]?.[index];
        if (value && value !== config[field]) entry[player] = value;
      }
    }
    return entry;
  });
  function entryFor(name) {
    if (Object.hasOwn(bots, name)) {
      const bot = bots[name];
      return bot.profile_id ? { kind: "ghost", id: bot.profile_id, ...(bot.limit ? { legs: bot.limit } : {}) }
        : { kind: "bot", level: bot.level };
    }
    return profiles[name] ? { kind: "profile", id: profiles[name] } : { kind: "guest", name };
  }
}

export function valuesFromConfig(mode, config) {
  const values = Object.fromEntries((mode?.fields ?? []).map((f) => [f.name, fieldValue(f, config)]));
  if (config?.teams) {
    for (const { field, wire, team } of HANDICAP_RULES) {
      if (config[wire]) values[team] = config[wire].map((value) => value === config[field] ? "" : value);
    }
  }
  return values;
}

export function repeatBody(mode, config) {
  const body = matchBody(mode, valuesFromConfig(mode, config), entriesFromConfig(config));
  if (config.teams?.length) body.teams = config.teams.map((team) => ({
    name: team.name, players: team.players.map((p) => config.players.indexOf(p) + 1),
  }));
  if (config.start_scores) body.start_scores = config.start_scores;
  for (const { field, wire } of HANDICAP_RULES) {
    if (config[wire]?.some((rule) => rule !== config[field])) body[wire] = config[wire];
  }
  return body;
}

export function moveItem(list, index, delta) {
  const target = index + delta;
  if (index < 0 || index >= list.length || target < 0 || target >= list.length) return list;
  const copy = [...list];
  [copy[index], copy[target]] = [copy[target], copy[index]];
  return copy;
}

/* Startfehler → Klartext (gleiche Fälle wie die bisherige Oberfläche). */
export function startErrorText(code, data) {
  const detail = data?.detail;
  if (code === 409 && detail === "rematch_unavailable") return "Für diese Partie ist keine Revanche verfügbar.";
  if (code === 409 && detail === "match_in_progress") return "Es läuft bereits ein Spiel. Beende es zuerst.";
  if (code === 409 && detail === "calibration_in_progress") return data.message || "Ein Kalibrierauftrag läuft. Bitte warten.";
  if (code === 409 && detail === "match_status_unknown") return "Spielstatus unklar. Der Start eines neuen Spiels ist gesperrt.";
  if (code === 422 && detail === "ghost_no_matching_leg") return data.message || "Für den Ghost gibt es kein passendes Leg.";
  if (code === 409 && detail === "profile_unavailable") return "Ein gewähltes Profil ist nicht mehr verfügbar – bitte neu wählen.";
  if (code === 422 && detail === "empty_guest_name") return "Gastname fehlt – bitte eingeben.";
  if (code === 422 && detail === "duplicate_players") return "Spielernamen müssen verschieden sein.";
  if (code === 503) return "Spiel nicht gespeichert. Bitte erneut versuchen.";
  return "Spiel konnte nicht angelegt werden. Bitte die Eingaben prüfen.";
}

/* Zahlen ------------------------------------------------------------------------------------------------------ */
export const de1 = (n) => (Number.isFinite(n) ? n.toLocaleString("de-DE", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : "–");
export const percent = (r) => (Number.isFinite(r) ? `${Math.round(r * 100)} %` : "–");

/* Profile: Zeitraum (STAT2: period=all|365d|90d|30d|7d, Server-Uhr) und Darstellung von Kennzahlen. */
export const PERIODS = Object.freeze([
  { key: "all", label: "Insgesamt" },
  { key: "365d", label: "12 Monate" },
  { key: "90d", label: "90 Tage" },
  { key: "30d", label: "30 Tage" },
  { key: "7d", label: "7 Tage" },
]);

export const periodParam = (key) => `period=${PERIODS.some((p) => p.key === key) ? key : "all"}`;

// Wert einer Kennzahl nach Einheit (STAT2-Metadaten) als Text; fehlend → „–“ (nie 0).
export function metricText(value, unit) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "–";
  const n = Number(value);
  if (unit === "Anteil 0-1") return `${(n * 100).toLocaleString("de-DE", { maximumFractionDigits: 1 })} %`;
  if (unit === "Sekunden") return durationText(n);
  if (Number.isInteger(n)) return n.toLocaleString("de-DE");
  return n.toLocaleString("de-DE", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
}

export function durationText(seconds) {
  const s = Math.round(Number(seconds) || 0);
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

// Vergleich: je Kennzahl Zeile mit Werten je Profil; bester Wert markiert (nur wenn eindeutig besser bestimmbar).
export function compareRows(compare) {
  const profiles = compare?.profiles ?? [];
  return (compare?.metrics ?? []).map((m) => {
    const values = profiles.map((p) => p.metrics?.[m.key] ?? null);
    const numbers = values.filter((v) => Number.isFinite(v));
    let best = null;
    if (m.better && numbers.length > 1) {
      const target = m.better === "higher" ? Math.max(...numbers) : Math.min(...numbers);
      if (numbers.filter((v) => v === target).length === 1) best = values.indexOf(target);
    }
    return { key: m.key, label: m.label, unit: m.unit, cells: values.map((v, i) => ({ text: metricText(v, m.unit), best: i === best })) };
  });
}

export function niceTicks(min, max, count = 4) {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [];
  if (min === max) { min = Math.max(0, min - 10); max += 10; }
  const raw = (max - min) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((f) => f * mag).find((s) => s >= raw);
  const ticks = [];
  for (let v = Math.floor(min / step) * step; v <= max + step * 1e-9; v += step) ticks.push(Math.round(v * 1000) / 1000);
  if (ticks[ticks.length - 1] < max) ticks.push(ticks[ticks.length - 1] + step);
  return ticks;
}

// Kurzer Text für die Moduskachel: bei Cricket der unterscheidende (letzte) Satz, sonst Sätze bis ca. 40 Zeichen.
export function modeTeaser(mode) {
  const text = modeTldr(mode);
  const sentences = (text.match(/[^.!?]+[.!?]/g) ?? [text]).map((s) => s.trim()).filter(Boolean);
  if (mode?.form_id?.startsWith("cricket") && sentences.length > 1) return sentences[sentences.length - 1];
  let out = "";
  for (const s of sentences) {
    out = out ? `${out} ${s}` : s;
    if (out.length >= 40) break;
  }
  return out;
}

/* Ausbullen ohne Kamera (wie bisherige Oberfläche, bull-off.js): erst Verfahren wählen, dann je Teilnehmer
   Treffer (Bull/Outer Bull/kein Bull) oder Abstand-Reihenfolge; Gleichstand an der Spitze → nur diese wiederholen. */
export const BULL_HITS = Object.freeze([["Bull", 2], ["Outer Bull", 1], ["kein Bull", 0]]);

export function bullStart(ids) {
  return { phase: "choose", method: null, order: [...ids], contenders: [...ids], scores: {}, tied: [] };
}

export function bullMethod(state, method) {
  return { ...state, phase: method, method, scores: {}, tied: [] };
}

// Nächster Teilnehmer beim Treffer-Verfahren (oder null, wenn alle geworfen haben).
export const bullNextHit = (state) => state.contenders.find((id) => !Object.hasOwn(state.scores, id)) ?? null;
export const bullRemaining = (state) => state.contenders.filter((id) => !Object.hasOwn(state.scores, id));

export function bullHit(state, rank) {
  const id = bullNextHit(state);
  if (id === null) return state;
  return bullCheck({ ...state, scores: { ...state.scores, [id]: rank } });
}

// Abstand: die gewählte Gruppe (ein Teilnehmer oder mehrere mit gleichem Abstand) ist die nächstbeste.
export function bullDistance(state, group) {
  const rank = state.contenders.length - Object.keys(state.scores).length;
  const scores = { ...state.scores };
  for (const id of group) scores[id] = rank;
  return bullCheck({ ...state, scores });
}

function bullCheck(state) {
  if (bullRemaining(state).length) return state;
  const ranked = [...state.contenders].sort((a, b) => state.scores[b] - state.scores[a]);
  const leaders = ranked.filter((id) => state.scores[id] === state.scores[ranked[0]]);
  const order = [...ranked, ...state.order.filter((id) => !state.contenders.includes(id))];
  if (leaders.length > 1) return { ...state, order, phase: "tie", tied: leaders };
  return { ...state, order, phase: "result", tied: [] };
}

export function bullRepeat(state) {
  return { ...state, phase: state.method, contenders: state.tied, scores: {}, tied: [] };
}

// Ergebnis auf die Aufstellung anwenden: Einzel → Einträge in Reihenfolge; Teams → Teams in Reihenfolge, je Team
// bleibt die Reihenfolge der Mitglieder.
export function applyBullOrder(entries, order, teams) {
  if (teams) return order.flatMap((t) => entries.filter((e) => (e.team ?? 0) === t));
  return order.map((i) => entries[i]);
}

/* Ausbullen mit Kamera (bull-off-v1, F3.11 B): gleiche Server-API wie die bisherige Oberfläche. Das Ausbullen ist eine eigene
   Partie; Bots und Ghosts werfen dort nicht selbst, sondern stehen als Gast mit ihrem Namen (wie profiles_ui.cameraMatchBody). */
export const CAMERA_BULL_KEY = "localdarts.neu.bullOffSetup.v1";

export function cameraBullOffBody(entries, teams = false, teamNames = TEAM_NAMES, profiles = new Map()) {
  const lineup = entries.map((e, i) => (e.kind === "bot" || e.kind === "ghost"
    ? { slot: i + 1, guest_name: entryLabel(e, profiles) } : placeFor(e, i + 1)));
  return { rules_version: "bull-off-v1", lineup, ...(teams ? { teams: teamsFor(entries, teamNames) } : {}) };
}

// Ergebnis des Servers (Namen der Spieler bzw. Teams) → IDs für applyBullOrder; null, wenn etwas nicht passt.
export function cameraBullOrder(order, { players = [], entries = [], teams = false, teamNames = TEAM_NAMES } = {}) {
  const keys = [...new Set(entries.map((e) => e.team ?? 0))];
  const ids = order.map((name) => (teams ? keys.find((k) => teamName(teamNames, k) === name) : players.indexOf(name)));
  const count = teams ? keys.length : entries.length;
  if (ids.length !== count || ids.some((id) => id === undefined || id < 0) || new Set(ids).size !== ids.length) return null;
  return ids;
}

// Anzeige des Kamera-Ausbullens: wer wirft, gemessener Abstand, Rangliste (Gleichstand gruppiert, Rang wie Wettkampf).
export function bullOffView(state) {
  const bull = state?.presentation?.bull_off;
  if (!bull) return null;
  const ended = state.status === "BEENDET" || state.status === "ABGEBROCHEN";
  const name = state.teams?.find((t) => t.players.includes(state.current_player))?.name ?? state.current_player;
  const mm = (d) => `${Number(d).toLocaleString("de-DE", { maximumFractionDigits: 2 })} mm`;
  let rank = 1;
  const ranking = (bull.ranking ?? []).map((group) => {
    const row = { rank, tie: group.length > 1, text: group.map((t) => `${t.name} · ${fieldLabelOf(t.segment)} · ${mm(t.distance_mm)}`).join(" / ") };
    rank += group.length;
    return row;
  });
  return {
    turn: ended ? "" : `${bull.rethrow ? `Nachwurf: ${bull.throwers.join(", ")} · ` : ""}${name} ist dran`,
    distance: bull.distance_mm === null || bull.distance_mm === undefined ? "" : `Abstand zum Bull: ${mm(bull.distance_mm)}`,
    missing: Boolean(bull.position_missing),
    ranking,
    order: [...(bull.order ?? [])],
    done: state.status === "BEENDET" && (bull.order ?? []).length > 0,
  };
}

const fieldLabelOf = (s) => (s === "D25" ? "Bull" : s === "S25" ? "Outer Bull" : s === "MISS" ? "daneben" : s);

/* Cricket: Marks je Zahl aus der Server-Darstellung „15: 2 · 16: 0 · … · ?“ (Hidden: „?“ = noch verdeckt). */
export function cricketMarks(detail) {
  const parts = String(detail ?? "").split(" · ").filter(Boolean);
  if (!parts.length) return null;
  const out = [];
  for (const part of parts) {
    if (part === "?") { out.push({ label: "?", marks: null }); continue; }
    const m = /^(\d{1,2}|Bull): (\d+)$/.exec(part);
    if (!m) return null;
    out.push({ label: m[1], marks: Number(m[2]) });
  }
  return out;
}

// Cricket: 0 bleibt leer, 1 /, 2 X, 3+ ⊗ (geschlossen); Text für Screenreader.
export function markSymbol(marks) {
  if (marks === null) return { sym: "?", text: "verdeckt" };
  if (marks >= 3) return { sym: "⊗", text: "geschlossen" };
  return { sym: ["", "/", "X"][marks], text: `${marks} ${marks === 1 ? "Mark" : "Marks"}` };
}

// Cricket (U6): Zahl, die alle Spieler geschlossen haben – dort kann niemand mehr punkten („tot“). Verdeckte Zahlen nie.
export function deadTargets(players) {
  const rows = (players ?? []).map((p) => p.marks);
  if (rows.length < 2 || rows.some((marks) => !Array.isArray(marks))) return new Set();
  const dead = new Set();
  rows[0].forEach((field, i) => {
    if (field.marks !== null && rows.every((marks) => marks[i]?.label === field.label && marks[i].marks >= 3)) dead.add(field.label);
  });
  return dead;
}

/* Siegseite für Nicht-X01-Modi: Endstand je Spieler/Team aus dem Anzeige-Modell (viewModel), Sieger markiert. */
export function finalRows(vm) {
  return (vm?.players ?? []).map((p) => ({ name: p.name, value: p.rest, members: p.members ?? null,
    label: vm.scoreLabel ?? "Punkte", winner: p.name === vm.winner }));
}

/* Turnier (K.-o., 4–8 Teilnehmer; Server: /api/tournaments). Gleicher Funktionsumfang wie tournaments.js. */
export const TOURNAMENT_MIN = 4;
export const TOURNAMENT_MAX = 8;
export const TOURNAMENT_STATUS = Object.freeze({
  active: "Läuft", aborted: "Abgebrochen", finished: "Beendet",
  bye: "Freilos", ready: "Spielbereit", running: "Läuft gerade", waiting: "Offen",
  forfeit: "Kampflos gewertet", cancelled: "Entfällt",
});

export function tournamentProblem(entries, min = TOURNAMENT_MIN, max = TOURNAMENT_MAX) {
  if (entries.length < min) return `Bitte mindestens ${min} Teilnehmer wählen.`;
  if (entries.length > max) return `Höchstens ${max} Teilnehmer.`;
  if (entries.some((e) => e.kind === "guest" && !e.name?.trim())) return "Gastname fehlt – bitte eingeben.";
  const names = entries.filter((e) => e.kind === "guest").map((e) => e.name.trim().toLowerCase());
  if (new Set(names).size !== names.length) return "Gastnamen müssen verschieden sein.";
  return "";
}

export const BUILDER_MIN = 3;
export const BUILDER_MAX = 16;
const validTournamentBestOf = (value) => Number.isInteger(Number(value)) && Number(value) >= 1 && Number(value) <= 39 && Number(value) % 2 === 1;
export const isEliminationPhase = ({ kind }) => kind === "knockout" || kind === "double_elimination";

export function groupOptions(phase, count) {
  const bySize = phase.groupBy === "size";
  const field = bySize ? "group_size" : "group_count";
  const requested = Number(phase[field] ?? (bySize ? 4 : Math.ceil(count / 4)));
  const groups = bySize ? Math.ceil(count / requested) : requested;
  const valid = Number.isInteger(requested) && requested >= (bySize ? 2 : 1)
    && requested <= BUILDER_MAX && groups >= 1 && groups <= Math.floor(count / 2);
  const smallest = valid ? Math.floor(count / groups) : 0;
  let recommended = 1;
  let best = Infinity;
  for (let advance = 1; advance <= smallest; advance++) {
    const total = groups * advance;
    if (total < 2) continue;
    const byes = 2 ** Math.ceil(Math.log2(total)) - total;
    const cost = byes * BUILDER_MAX + Math.abs(advance - 2);
    if (cost < best) {
      recommended = advance;
      best = cost;
    }
  }
  const advance = Number(phase.advance ?? recommended);
  return { field, requested, groups, smallest, largest: valid ? Math.ceil(count / groups) : 0, advance,
    next: valid && Number.isInteger(advance) && advance >= 1 && advance <= smallest ? groups * advance : 0 };
}

export function swissTargets(phase, count) {
  const suggested = Math.max(1, Math.ceil(Math.log2(Math.max(2, count))) - 1);
  return ["win_target", "loss_limit"].map((key) => Number(phase[key] || suggested));
}

function swissOverrides(phase, count) {
  const [wins, losses] = swissTargets(phase, count);
  return Object.entries(phase.record_best_of ?? {}).filter(([key, value]) => {
    const [w, l] = key.split("-").map(Number);
    return w < wins && l < losses && value !== "";
  });
}

export function builderProblem(entries, phases) {
  const problem = tournamentProblem(entries, BUILDER_MIN, BUILDER_MAX);
  if (problem) return problem;
  if (!phases.length) return "Bitte mindestens eine Phase hinzufügen.";
  let count = entries.length;
  let afterSwiss = false;
  for (const [index, phase] of phases.entries()) {
    if (count < 2) return "Mindestens zwei Spieler müssen in die nächste Phase weiterkommen.";
    const rounds = Math.ceil(Math.log2(count));
    const invalidRound = Object.entries(phase.round_best_of ?? {}).some(([round, value]) =>
      Number(round) <= rounds && value !== "" && !validTournamentBestOf(value));
    if (!validTournamentBestOf(phase.best_of) || invalidRound) {
      return "Best of muss eine ungerade Zahl von 1 bis 39 sein.";
    }
    if (phase.kind === "groups") {
      const options = groupOptions(phase, count);
      if (afterSwiss && options.field === "group_size" && options.requested === 2) {
        return "Nach Swiss muss die maximale Gruppengröße mindestens drei betragen.";
      }
      count = options.next;
      if (!count) return "Bitte Gruppenaufteilung und Weiterkommende je Gruppe prüfen.";
    }
    if (phase.kind === "swiss") {
      if (count < 3) return "Swiss benötigt mindestens drei Teilnehmer.";
      if (swissTargets(phase, count).some((n) => !Number.isInteger(n) || n < 1 || n > BUILDER_MAX)) {
        return "Swiss-Schwellen müssen ganze Zahlen von 1 bis 16 sein.";
      }
      if (swissOverrides(phase, count).some(([, value]) => !validTournamentBestOf(value))) {
        return "Best of je Swiss-Bilanz muss eine ungerade Zahl von 1 bis 39 sein.";
      }
      afterSwiss = true;
    }
    if (phase.kind === "double_elimination") {
      if (index !== phases.length - 1) return "Double Elimination muss das Turnier abschließen.";
      if (count < 3) return "Double Elimination benötigt mindestens drei Teilnehmer.";
      const lower = roundOverrides(phase.loser_round_best_of, 2 * rounds - 2);
      if (lower.some(([, value]) => !validTournamentBestOf(value))
          || (phase.final_best_of != null && phase.final_best_of !== "" && !validTournamentBestOf(phase.final_best_of))) {
        return "Best of muss eine ungerade Zahl von 1 bis 39 sein.";
      }
    }
  }
  return "";
}

const tournamentMode = (modes, phase) => modes.find((mode) => mode.rules_version === phase.version) ?? modes[0];

function phaseBody(modes, phase) {
  const mode = tournamentMode(modes, phase);
  const { rules } = tournamentBody(mode, phase.values[mode.rules_version], []);
  delete rules.legs_to_win_set;
  delete rules.sets_to_win_match;
  const data = { kind: phase.kind, rules, best_of: Number(phase.best_of) };
  if (phase.starter) data.starter = phase.starter;
  return data;
}

function roundOverrides(values, rounds) {
  return Object.entries(values ?? {}).filter(([round, value]) => Number(round) <= rounds && value !== "");
}

function eliminationOptions(phase, rounds) {
  const overrides = (values, limit) => Object.fromEntries(
    roundOverrides(values, limit).map(([round, value]) => [round, Number(value)]));
  const data = { round_best_of: overrides(phase.round_best_of, rounds) };
  if (phase.kind === "double_elimination") {
    data.loser_round_best_of = overrides(phase.loser_round_best_of, 2 * rounds - 2);
    if (phase.final_best_of != null && phase.final_best_of !== "") data.final_best_of = Number(phase.final_best_of);
  } else if (phase.third_place) data.third_place = true;
  return data;
}

function swissOptions(phase, count) {
  const data = { first_round: phase.first_round ?? "random",
    record_best_of: Object.fromEntries(swissOverrides(phase, count).map(([key, value]) => [key, Number(value)])) };
  for (const key of ["win_target", "loss_limit", "draw_seed"]) {
    if (phase[key] != null && phase[key] !== "") data[key] = Number(phase[key]);
  }
  return data;
}

export function templateBody(modes, name, seeding, phases) {
  return { name, seeding, phases: phases.map((phase) => {
    const data = phaseBody(modes, phase);
    if (isEliminationPhase(phase)) return { ...data, ...eliminationOptions(phase, 4) };
    if (phase.kind === "swiss") return { ...data, ...swissOptions(phase, BUILDER_MAX) };
    const groupBy = phase.groupBy === "size" ? "size" : "count";
    data.group_by = groupBy;
    for (const key of [`group_${groupBy}`, "advance"]) {
      if (phase[key] != null && phase[key] !== "") data[key] = Number(phase[key]);
    }
    return data;
  }) };
}

export function templatePhases(template) {
  return template.phases.map(({ rules, group_by, ...phase }) => ({
    ...phase, version: rules.rules_version, values: { [rules.rules_version]: rules },
    starter: phase.starter ?? "seeded",
    ...(phase.kind === "groups" ? { groupBy: group_by ?? (phase.group_count === undefined ? "size" : "count") }
      : isEliminationPhase(phase) ? { round_best_of: phase.round_best_of ?? {} } : {}),
  }));
}

export function builderBody(modes, entries, seeding, phases) {
  const modeFor = (phase) => tournamentMode(modes, phase);
  const lineupMode = phases.map(modeFor).find((mode) => mode.form_id === "x01") ?? modeFor(phases[0]);
  const { participants } = tournamentBody(lineupMode, {}, entries);
  let count = entries.length;
  return { participants, seeding, phases: phases.map((phase) => {
    const data = phaseBody(modes, phase);
    if (phase.kind === "groups") {
      const options = groupOptions(phase, count);
      data[options.field] = options.requested;
      data.advance = options.advance;
      count = options.next;
    } else if (phase.kind === "swiss") {
      Object.assign(data, swissOptions(phase, count));
    } else {
      Object.assign(data, eliminationOptions(phase, Math.ceil(Math.log2(count))));
    }
    return data;
  }) };
}

export function tournamentBody(mode, values, entries, seeding = "input") {
  const rules = { rules_version: mode.rules_version };
  for (const field of mode.fields) {
    const value = values?.[field.name] ?? field.default;
    rules[field.name] = field.type === "integer" ? Number(value) : value;
  }
  return {
    participants: entries.map((e) => {
      const place = e.kind === "profile" ? { profile_id: e.id } : { guest_name: e.name.trim() };
      if (mode.form_id === "x01" && e.startScore !== undefined && e.startScore !== "") {
        place.start_score = parseStartScore(e.startScore);
      }
      return place;
    }),
    seeding: seeding === "random" ? "random" : "input",
    rules,
  };
}

export function tournamentErrorText(code, data) {
  if (data?.detail === "duplicate_players") return "Jeder Teilnehmer braucht einen eigenen Namen.";
  if (data?.detail === "profile_unavailable") return "Ein Profil ist nicht mehr verfügbar. Bitte neu auswählen.";
  if (code === 422) return "Bitte Teilnehmer und Spielregeln prüfen.";
  if (code === 0) return "Keine Verbindung zum Server.";
  return "Das Speichern des Turniers konnte nicht bestätigt werden.";
}

const ROUND_NAMES = [
  ["Finale", "F"], ["Halbfinale", "HF"], ["Viertelfinale", "VF"], ["Achtelfinale", "AF"],
];

// Turnierbaum: Runden in Spielreihenfolge, je Paarung Namen, Sieger, Zustand und Hinweise.
export function bracketRounds(data, swiss = false) {
  const pairings = data?.pairings ?? [];
  if (!pairings.length) return [];
  const name = (seed) => data.participants?.[seed - 1]?.name ?? "?";
  const upper = pairings.filter((p) => !p.third_place && (!p.bracket || p.bracket === "winner"));
  const last = Math.max(...upper.map((p) => p.round));
  const lastLoser = Math.max(...pairings.filter((p) => p.bracket === "loser").map((p) => p.round));
  const rounds = [];
  const codes = new Map();
  let loserNumber = 0;
  for (const p of pairings) {
    const roundNumber = p.third_place ? last + 1 : p.round;
    const bracket = p.bracket ?? "winner";
    const [label, prefix] = p.third_place ? ["Spiel um Platz 3", "P3"]
      : bracket === "final" ? ["Grand Final", "GF"]
      : swiss ? [`Runde ${p.round}`, ""]
      : bracket === "loser" ? p.round === lastLoser ? ["Loser-Finale", "LF"] : [`Runde ${p.round}`, "L"]
      : p.bracket === "winner" && p.round === last ? ["Winner-Finale", "WF"]
      : ROUND_NAMES[last - p.round] ?? [`Runde ${p.round}`, `R${p.round}-`];
    let round = rounds.find((r) => r.bracket === bracket && r.round === roundNumber);
    if (!round) {
      round = { bracket, round: roundNumber, label, thirdPlace: Boolean(p.third_place), pairs: [] };
      rounds.push(round);
    }
    const code = prefix === "L" ? `L${++loserNumber}`
      : prefix && bracket === "winner" && p.round < last && !p.third_place ? `${prefix}${round.pairs.length + 1}` : prefix;
    codes.set(p.pair_id, code);
    round.pairs.push({
      id: p.pair_id,
      code,
      sources: p.sources ?? [],
      sides: p.seeds.map((seed) => ({
        name: seed ? name(seed) : p.status === "bye" ? "Freilos" : p.status === "forfeit" ? "Kein Gegner" : "Noch offen",
        open: !seed,
        winner: Boolean(seed) && seed === p.winner,
      })),
      status: p.status,
      statusText: TOURNAMENT_STATUS[p.status] ?? p.status,
      note: p.phase_index !== undefined ? (p.status === "bye" ? "" : `Best of ${p.best_of}${p.match_id || p.status === "forfeit" ? ` · ${p.score.join(":")}` : ""}`) :
        p.locked && p.match_id ? (p.result_changed
        ? "Partieergebnis geändert. Der Platz in der Folgerunde bleibt festgeschrieben."
        : "Sieger beim Start der Folgerunde festgeschrieben.") : "",
      matchId: p.match_id && p.status !== "running" ? p.match_id : null,
      next: p.pair_id === data.next_pairing_id,
      ...(swiss ? {
        records: p.records.filter(Boolean).map((record) => record.join("–")).join(" / "),
        pairingNotice: [
          p.cross_record ? "Ausweichpaarung mit unterschiedlicher Bilanz." : "",
          p.rematch_round ? `Wiederholung der Paarung aus Runde ${p.rematch_round}.` : "",
        ].filter(Boolean).join(" "),
      } : {}),
    });
  }
  for (const round of rounds) {
    for (const pair of round.pairs) {
      pair.sources.forEach(([id, outcome], index) => {
        const side = pair.sides[index];
        if (side.open && pair.status === "waiting" && codes.has(id)) {
          side.name = `${outcome === "winner" ? "Sieger" : "Verlierer"} ${codes.get(id)}`;
        }
      });
    }
  }
  return rounds.sort((a, b) => a.round - b.round);
}

export function tournamentHeadline(data) {
  const winner = data?.winner ? data.participants?.[data.winner - 1]?.name : null;
  if (winner) return { text: `Turniersieger: ${winner}`, tone: "ok" };
  if (data?.status === "aborted") return { text: "Turnier abgebrochen", tone: "bad" };
  return { text: "", tone: "" };
}

export function tournamentListLabel(item) {
  const names = (item.participants ?? []).map((p) => p.name).join(" · ");
  const state = item.winner ? `Turniersieger: ${item.participants[item.winner - 1]?.name}` : TOURNAMENT_STATUS[item.status] ?? "";
  return { title: `${item.mode_name} · ${(item.participants ?? []).length} Teilnehmer`, names, state };
}

/* System (U-Neu Teil 2) --------------------------------------------------------------------------------------- */
export const SYSTEM_TABS = Object.freeze({
  sicherungen: "Sicherungen", kameras: "Kameras", kalibrierung: "Kalibrierung", service: "Service", beenden: "Beenden",
});
export const systemTab = (tab) => (Object.hasOwn(SYSTEM_TABS, tab ?? "") ? tab : "sicherungen");

const BACKUP_REASON = {
  startup: "Beim Start", scheduled: "Täglich", manual: "Von Hand", "pre-update": "Vor Update",
  "pre-migration": "Vor Datenumstellung", "pre-restore": "Vor Wiederherstellung",
};
const BACKUP_STATUS = { verified: ["Geprüft", "ok"], defective: ["Defekt", "bad"], failed: ["Unvollständig", "bad"] };

function backupDate(iso) {
  const d = typeof iso === "string" ? new Date(iso) : null;
  if (!d || !Number.isFinite(d.getTime())) return "Datum unbekannt";
  return d.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

// Neueste zuerst; Grund und Status als Klartext.
export function backupRows(data) {
  const list = Array.isArray(data?.generations) ? data.generations : [];
  return list.map((g) => {
    const [status, tone] = BACKUP_STATUS[g?.status] ?? ["Unbekannt", "warn"];
    return { name: String(g?.name ?? ""), when: backupDate(g?.created_at), at: Date.parse(g?.created_at ?? "") || 0,
      reason: BACKUP_REASON[g?.reason] ?? (g?.reason ? String(g.reason) : "Grund unbekannt"), status, tone };
  }).sort((a, b) => b.at - a.at || b.name.localeCompare(a.name));
}

// Antwort von POST /api/backups/now als kurze Rückmeldung.
export function backupNowText(code, data) {
  if (code === 201) return { ok: true, text: "Sicherung angelegt und geprüft." };
  if (code === 409 && data?.detail !== "network_backup_exists") {
    return { ok: false, text: "Eine Sicherung läuft bereits. Bitte kurz warten." };
  }
  if (code === 507) return { ok: false, text: "Zu wenig freier Speicherplatz für eine Sicherung." };
  if (code === 0) return { ok: false, text: "Keine Antwort vom Server. Bitte erneut versuchen." };
  return { ok: false, text: typeof data?.message === "string" && data.message ? data.message : "Sicherung fehlgeschlagen." };
}

export function networkBackupSummary(result) {
  if (!result) return "Noch keine Netzsicherung in dieser Sitzung.";
  const size = result.size_bytes.toLocaleString("de-DE");
  return `Letzte Netzsicherung · ${backupDate(result.created_at)} · ${size} Byte`;
}
