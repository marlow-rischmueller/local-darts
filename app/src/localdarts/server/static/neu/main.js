/* U-Neu (E-137): Einstieg, Hash-Router und die Seiten Start, Setup, Sieg, Profile, System.
   Die Spielansicht steckt in game.js. Buchung nur über die bestehenden Server-Schnittstellen. */
import {
  parseRoute, routeHash, parentRoute, startGroups, cricketVariants, variantLabel, modeTldr, modeRules,
  replacesHistory, fieldDefaults, bestOf,
  entryLabel, lineupProblem, matchBody, entriesFromConfig, valuesFromConfig, moveItem, startErrorText,
  BOT_LEVELS, MAX_BOT_PLAYERS, TEAM_NAMES, maxPlayers, de1, percent, finalRows, teamName, teamNameProblem, teamNamesFromConfig,
  GHOST_LEGS, applyBullOrder, CAMERA_BULL_KEY, cameraBullOffBody, cameraBullOrder, bullOffView,
  HANDICAP_RULES, handicapRuleSummary,
} from "./model.js";
import { viewModel } from "../logic.js";
import { winSummary } from "./gameview.js";
import { battleshipBoards, battleshipLegend, golfScorecard, resultCorrection } from "./arcade.js";
import {
  $, esc, setHTML, api, ico, toast, ask, head, backButton, rulesMarkup, storage, fieldControl, handicapInput, updateHandicapLabel, uuid,
} from "./ui.js";
import { parseStartScore, START_SCORE_ERROR } from "../modes/x01.js";
import { MEASUREMENT, bindTargets, targetMarkup, targetProblem } from "./targets.js";
import { createGame } from "./game.js";
import { renderProfiles } from "./profiles.js";
import {
  bindDartsets, createSpread, dartsetEditor, dartsetInput, saveStartSets, spreadLinks, suggestDartsets,
} from "./spread.js";
import { showHandicapSuggestion } from "./handicap.js";
import { bullOffDialog } from "./bulloff.js";
import { createTournaments } from "./tournament.js";
import { readSetup, writeSetup } from "../setup-storage.js";
import { createSystem } from "./system.js";
import { createSelftestPoller } from "./selftest.js";
import { initDisplay } from "./display.js";
import { createCaller } from "../caller.js";
import { createMilestoneNotices } from "./milestones.js";
import { endStatsMarkup, timingView } from "./endstats.js";
import { createFeedbackDialog } from "./feedback.js";

initDisplay();

const view = $("#view");
const spread = createSpread(view);
const S = {
  modes: null,          // Katalog aus /api/modes
  legacyModes: [],
  profiles: new Map(),  // profile_id → Profil
  setups: new Map(),    // form_id → {entries, values, more}
  serverStartId: null,
  lastConfig: null,
  route: null,
  busy: false,
};
const tournaments = createTournaments({ view, loadProfiles: () => loadProfiles(), route: () => S.route,
  rememberStarterBull: (matchId, tournamentId, pairId) => storage.set(CAMERA_BULL_KEY, { matchId, tournamentId, pairId }),
  enterMatch: (state, id = null) => { if (state) game.prime(state); location.hash = routeHash("spiel", state?.match_id ?? id); } });
const caller = createCaller();
const milestones = createMilestoneNotices({ api, paint: (text) => { $("#milestone-notice").textContent = text; } });
const system = createSystem({ view, caller });
const selftest = createSelftestPoller();
const openFeedback = createFeedbackDialog($("#feedback-dialog"));
const game = createGame({ view, caller, milestones, openFeedback, onEnded: (id) => replaceHash(routeHash("sieg", id)), modeFor: (v) => modeByVersion(v),
  bullOff: { canApply: (id) => cameraSetup(id) !== null, apply: (st) => applyCameraBullOff(st), cancelled: (id) => cameraBullOffCancelled(id) } });

/* Daten ------------------------------------------------------------------------------------------------------- */
async function loadModes() {
  if (S.modes) return S.modes;
  const r = await api("GET", "/api/modes");
  if (r.code === 200) {
    S.modes = r.data.modes;
    S.legacyModes = r.data.legacy_modes ?? [];
  }
  return S.modes ?? [];
}

async function loadSetupScope(active) {
  const { code, data } = await api("GET", "/api/match-setup");
  if (S.route !== active) return;
  const startId = code === 200 ? data.server_start_id : null;
  if (S.serverStartId !== startId) {
    S.setups.clear();
    S.serverStartId = startId;
  }
  S.lastConfig = code === 200 ? data.last_config : null;
}

const modeByForm = (form) => (S.modes ?? []).find((m) => m.form_id === form) ?? null;
const modeByVersion = (version) => S.modes?.find((m) => m.rules_version === version)
  ?? S.legacyModes.find((m) => m.rules_version === version) ?? null;

async function loadProfiles() {
  const r = await api("GET", "/api/profiles");
  if (r.code === 200) S.profiles = new Map(r.data.profiles.map((p) => [p.profile_id, p]));
  return S.profiles;
}

/* Spiel anlegen: läuft noch ein Spiel, fragt ein Dialog, ob es beendet werden soll (wie bisherige Oberfläche). */
async function createMatch(body, notice, { created = null, rematchId = null, measurements = null } = {}) {
  if (S.busy) return false;
  S.busy = true;
  notice("");
  try {
    const path = rematchId ? `/api/matches/${encodeURIComponent(rematchId)}/rematch` : "/api/matches";
    let r = await api("POST", path, body);
    while (!rematchId && r.code === 409 && r.data?.detail === "match_in_progress") {
      const list = r.data.matches.map((m) => m.players.map((n) => `${n} ${m.scores?.[n] ?? ""}`.trim()).join(", ")).join(" · ");
      const yes = await ask("Laufendes Spiel beenden?", `Es läuft noch ein Spiel (${list}). Beim Start eines neuen Spiels wird es beendet.`,
        "Neues Spiel starten", { danger: true });
      if (!yes) return false;
      r = await api("POST", "/api/matches", { ...body, replace_match_ids: r.data.matches.map((m) => m.match_id) });
    }
    // Feste match_id (Übernahme des Kamera-Ausbullens): „gibt es schon“ heißt, ein früherer Versuch kam an.
    if (r.code === 409 && r.data?.detail === "match_exists" && body.match_id) {
      created?.(body.match_id);
      location.hash = routeHash("spiel", body.match_id);
      return true;
    }
    if (r.code === 201 || (rematchId && r.code === 200)) {
      created?.(r.data.match_id);
      game.prime(r.data);
      location.hash = routeHash("spiel", r.data.match_id);
      if (measurements) saveStartSets(r.data.match_id, measurements);
      return true;
    }
    if (r.code === 0) notice("Keine Verbindung zum Server.");
    else if (r.code === 409 && r.data?.detail === "bull_off_result_changed") notice("Das Ausbullen hat sich geändert. Bitte Ergebnis erneut prüfen.");
    else notice(startErrorText(r.code, r.data));
    return false;
  } finally {
    S.busy = false;
  }
}

/* Start ------------------------------------------------------------------------------------------------------- */
async function renderStart() {
  const route = S.route;
  setHTML(view, `<div class="page">${head("LocalDarts", { back: false })}<p class="dim">Lade …</p></div>`);
  const [modes, , open] = await Promise.all([loadModes(), loadProfiles(), api("GET", "/api/matches?unfinished=true")]);
  if (S.route !== route) return;
  const running = open.code === 200 ? open.data.matches : [];
  let hero = "";
  if (running.length) {
    // Mehrere offene Spiele (z. B. nach Absturz): jedes einzeln fortsetzbar, wie bisherige Oberfläche.
    hero = running.map((m) => `<button type="button" class="hero" data-act="resume" data-id="${esc(m.match_id)}"><b>${ico("play")} Spiel fortsetzen</b>
      <span>${esc(m.players.join(", "))}</span></button>`).join("");
  }
  const names = [...S.profiles.values()].slice(0, 4).map((p) => p.name).join(" · ");
  const groups = startGroups(modes);
  setHTML(view, `<div class="page">${head("LocalDarts", { back: false,
    actions: '<button type="button" class="btn ghost" data-act="feedback" aria-haspopup="dialog">Feedback</button>' })}
    <div class="top-grid">${hero}
      <a class="card entry" href="#/profile"><b>${ico("chart")} Profile &amp; Statistik</b>
        <span class="dim">${esc(names || "Noch keine Profile angelegt")}</span><span class="more">Alle ansehen ›</span></a></div>
    <div id="systemcheck" aria-live="polite"></div>
    <p class="notice" id="start-notice" role="alert"></p>
    ${groups.map((g) => `<section class="cat" aria-labelledby="cat-${g.key}" data-category="${g.key}"><header><h2 id="cat-${g.key}">${esc(g.title)}</h2></header>
      <div class="tiles">${g.modes.map((m) => `<a class="card tile" href="${routeHash("setup", m.form_id)}" data-mode="${esc(m.form_id)}">
        <b>${esc(m.name)}${m.status === "vorschau" ? ' <span class="tag t-info">Vorschau</span>' : ""}</b></a>`).join("")}</div></section>`).join("")}
    <section class="cat" aria-labelledby="cat-turnier" data-category="turnier"><header><h2 id="cat-turnier">Turnier</h2></header><div class="tiles">
      <a class="card tile" href="${routeHash("turnier")}" data-mode="turnier"><b>Turnier</b></a></div></section>
    ${modes.length ? "" : '<p class="notice">Spielmodi konnten nicht geladen werden.</p>'}</div>`);
  selftest.start($("#systemcheck", view));
}

async function resumeMatch(id) {
  const r = await api("POST", `/api/matches/${encodeURIComponent(id)}/resume`, {});
  if (r.code === 409 && r.data?.detail === "calibration_in_progress") { $("#start-notice").textContent = r.data.message; return; }
  location.hash = routeHash("spiel", id);
}

/* Setup ------------------------------------------------------------------------------------------------------- */
function setupFor(mode) {
  let setup = S.setups.get(mode.form_id);
  if (!setup) {
    const saved = readSetup(`localdarts.neu.setup.${mode.form_id}`, S.serverStartId);
    const last = S.lastConfig ? entriesFromConfig(S.lastConfig) : [];
    const entries = (saved?.entries ?? last).filter((e) => e.kind === "guest" || e.kind === "bot"
      || S.profiles.has(e.id)).filter((e) => mode.bots || (e.kind !== "bot" && e.kind !== "ghost"));
    // Frühere Versionen haben auch das Dartset in der Aufstellung abgelegt.
    if (mode.form_id === MEASUREMENT) {
      for (const entry of entries) delete entry.dartset;
    }
    const teams = mode.teams !== false && Boolean(saved ? saved.teams : S.lastConfig?.rules_version === mode.rules_version && S.lastConfig?.teams);
    const lastNames = S.lastConfig?.rules_version === mode.rules_version ? teamNamesFromConfig(S.lastConfig) : [];
    const config = S.lastConfig?.rules_version === mode.rules_version ? S.lastConfig : null;
    const useConfig = config && (config.in_rules || config.out_rules || mode.form_id === MEASUREMENT);
    const values = saved?.values ?? (useConfig ? valuesFromConfig(mode, config)
      : config?.start_scores ? { start_score: config.start_score } : {});
    if (!saved && teams && config?.start_scores) values.teamStartScores = config.start_scores;
    setup = { entries: entries.slice(0, maxPlayers(teams, mode, entries)), teams, values: { ...fieldDefaults(mode), ...values }, more: false,
      teamNames: Array.isArray(saved?.teamNames) ? saved.teamNames : lastNames.map((n, i) => (n === TEAM_NAMES[i] ? "" : n)) };
    S.setups.set(mode.form_id, setup);
  }
  return setup;
}

function saveSetup(mode, setup) {
  // Das Dartset gehört zur einzelnen Messung, nicht zur gespeicherten Aufstellung.
  const entries = mode.form_id === MEASUREMENT ? setup.entries.map(({ dartset, ...entry }) => entry) : setup.entries;
  writeSetup(`localdarts.neu.setup.${mode.form_id}`, S.serverStartId,
    { entries, values: setup.values, teams: setup.teams, teamNames: setup.teamNames });
}

function handicapRow(index, name, start, setup, ghost) {
  const { entries, teams, values } = setup;
  const slot = index + 1;
  const picks = HANDICAP_RULES.map(({ field, player, team, label, choices }) => {
    const value = ghost ? "" : (teams ? values[team]?.[index] : entries[index][player]) ?? "";
    return `<label class="opt"><span>${label}</span>
      <select class="input" data-handicap-rule="${field}" data-rule-slot="${slot}" data-focus="${field}${slot}"
        aria-label="${label} für ${esc(name)}" ${ghost ? "disabled" : ""}>
        <option value="">wie Spiel</option>${Object.entries(choices).map(([rule, text]) =>
          `<option value="${rule}" ${rule === value ? "selected" : ""}>${text}</option>`).join("")}
      </select></label>`;
  });
  return `<div class="handicap-row">${handicapInput(slot, name, start, values.start_score)}${picks.join("")}</div>`;
}

function renameHandicapRow(slot, name) {
  updateHandicapLabel(slot, name);
  for (const { field, label } of HANDICAP_RULES) {
    $(`[data-rule-slot="${slot}"][data-handicap-rule="${field}"]`)?.setAttribute("aria-label", `${label} für ${name}`);
  }
}

function renderSetup(form) {
  const mode = modeByForm(form);
  if (!mode) {
    setHTML(view, `<div class="page">${head("Spielmodus")}<p class="notice">Diesen Spielmodus gibt es nicht.</p></div>`);
    return;
  }
  const setup = setupFor(mode);
  const keep = view.scrollTop;
  const focusKey = document.activeElement?.dataset?.focus;
  const { entries, values } = setup;
  const teams = setup.teams;
  const limit = maxPlayers(teams, mode, entries);
  const modeLimit = maxPlayers(teams, mode);
  const botsOk = entries.length < MAX_BOT_PLAYERS || teams;
  const problem = setupProblem(mode, setup);
  const usedTeams = teams ? [...new Set(entries.map((e) => e.team ?? 0))].sort() : [];
  const handicapGroups = teams ? usedTeams.map((t) => ({
    slot: t + 1,
    profiles: entries.filter((entry) => (entry.team ?? 0) === t).map((entry) => entry.kind === "profile" ? entry.id : null),
  })) : entries.map((entry, i) => ({
    slot: i + 1, profiles: [entry.kind === "profile" ? entry.id : null],
  }));
  const used = new Set(entries.filter((e) => e.kind === "profile").map((e) => e.id));
  const free = [...S.profiles.values()].filter((p) => !used.has(p.profile_id));
  const ghostOk = mode.bots && mode.form_id === "x01";
  const min = mode.minimum_players ?? 1;
  const measurement = mode.form_id === MEASUREMENT;
  const [main, ...more] = measurement ? [] : mode.fields;
  const presets = measurement ? entries.filter((e) => e.kind === "profile")
    .map((e) => S.profiles.get(e.id)).filter((p) => p?.prefs?.rules_version === mode.rules_version) : [];
  const best = bestOf(values);
  const variants = mode.form_id.startsWith("cricket") ? cricketVariants(S.modes) : [];
  const optRow = (f) => `<div class="opt"><span>${esc(f.label)}</span>${fieldControl(f, values[f.name])}</div>`;
  setHTML(view, `<div class="page" data-setup="${esc(mode.form_id)}">${head(variants.length > 1 ? "Cricket" : mode.name)}
    ${variants.length > 1 ? `<section class="card" aria-labelledby="cv"><h2 id="cv">Variante</h2><div class="seg" id="cricket-variants" role="group" aria-label="Cricket-Variante">${variants.map((m) =>
      `<button type="button" data-act="variant" data-id="${esc(m.form_id)}" aria-pressed="${m.form_id === mode.form_id}">${esc(variantLabel(m))}</button>`).join("")}</div></section>` : ""}
    <section class="card tldr" aria-label="Kurzregel">${ico("info")}<div><b>Kurzregel</b><p id="tldr">${esc(modeTldr(mode, values))}</p>
      ${mode.help_sections?.length ? `<details><summary>Ganze Regel</summary>${rulesMarkup(modeRules(mode, values))}</details>` : ""}</div></section>
    <section class="card" aria-labelledby="sp"><h2 id="sp">Spieler <span class="dim">(${min === modeLimit ? min : `${min} bis ${modeLimit}`})</span></h2>
      ${mode.teams !== false ? `<div class="seg mb" role="group" aria-label="Spielform"><button type="button" data-act="teams" data-val="0" aria-pressed="${!teams}">Einzeln</button><button type="button" data-act="teams" data-val="1" aria-pressed="${teams}">Teams</button></div>` : ""}
      <ol class="rows" id="lineup">${entries.map((e, i) => `<li class="row" data-i="${i}"><span class="n">${i + 1}</span>
        ${e.kind === "guest" ? `<input class="input" data-guest="${i}" data-focus="g${i}" value="${esc(e.name ?? "")}" placeholder="Name des Gasts" aria-label="Name von Gast ${i + 1}" maxlength="64">`
          : `<span class="nm">${esc(entryLabel(e, S.profiles))}</span>`}
        ${e.kind === "ghost" ? `<select class="input ghostlegs" data-ghostlegs="${i}" data-focus="l${i}" aria-label="Legs für den Ghost">${GHOST_LEGS.map((n) => `<option value="${n}" ${(e.legs ?? 5) === n ? "selected" : ""}>${n === 1 ? "letztes Leg" : `letzte ${n} Legs`}</option>`).join("")}</select>` : ""}
        ${teams ? `<select class="input team" data-team="${i}" data-focus="t${i}" aria-label="Team von ${esc(entryLabel(e, S.profiles))}">${TEAM_NAMES.map((t, k) => `<option value="${k}" ${(e.team ?? 0) === k ? "selected" : ""}>${esc(teamName(setup.teamNames, k))}</option>`).join("")}</select>` : ""}
        <button type="button" class="btn ghost" data-act="mv" data-i="${i}" data-d="-1" data-focus="u${i}" aria-label="${esc(entryLabel(e, S.profiles))} nach oben" ${i === 0 ? "disabled" : ""}>${ico("up")}</button>
        <button type="button" class="btn ghost" data-act="mv" data-i="${i}" data-d="1" data-focus="d${i}" aria-label="${esc(entryLabel(e, S.profiles))} nach unten" ${i === entries.length - 1 ? "disabled" : ""}>${ico("down")}</button>
        <button type="button" class="btn ghost" data-act="rm" data-i="${i}" aria-label="${esc(entryLabel(e, S.profiles))} entfernen">${ico("x")}</button></li>`).join("")}</ol>
      ${entries.length < limit ? `<div class="chips" id="add">${free.map((p) => `<button type="button" class="chip" data-act="add-profile" data-id="${esc(p.profile_id)}" data-focus="p${esc(p.profile_id)}">+ ${esc(p.name)}</button>`).join("")}
        <button type="button" class="chip" data-act="add-guest" data-focus="guest">+ Gast</button>
        ${mode.bots && botsOk ? `<select class="input" data-add="bot" aria-label="Bot hinzufügen"><option value="">+ Bot …</option>${BOT_LEVELS.map((l) => `<option value="${l}">Bot ${l}</option>`).join("")}</select>` : ""}
        ${ghostOk && botsOk && S.profiles.size ? `<select class="input" data-add="ghost" aria-label="Ghost hinzufügen"><option value="">+ Ghost …</option>${[...S.profiles.values()].map((p) => `<option value="${esc(p.profile_id)}">Ghost von ${esc(p.name)}</option>`).join("")}</select>` : ""}</div>` : ""}
      ${teams ? `<div class="teamnames" aria-label="Teamnamen">${usedTeams.map((k) => `<label class="opt"><span>Name ${esc(TEAM_NAMES[k])}</span>
        <input class="input" data-teamname="${k}" data-focus="n${k}" value="${esc(setup.teamNames?.[k] ?? "")}" placeholder="${esc(TEAM_NAMES[k])}" maxlength="64"></label>`).join("")}</div>` : ""}
      <p class="dim mt">${teams ? "Teams werfen abwechselnd, im Team wechseln sich die Spieler ab. Bis 4 Teams zu je 2 Spielern."
        : "Die Reihenfolge ist die Wurfreihenfolge; mit den Pfeilen ändern."}
        ${(teams ? usedTeams.length : entries.length) > 1 ? ` Oder per <button type="button" class="btn" data-act="bull" data-focus="bull" ${problem ? "disabled" : ""}>Ausbullen</button> festlegen.` : ""}</p></section>
    ${measurement ? `<div class="card">
      ${presets.map((p) => `<button type="button" class="btn mb" data-act="target-prefs" data-id="${esc(p.profile_id)}">Vorgaben von ${esc(p.name)} übernehmen</button>`).join("")}
      ${targetMarkup(values)}
      ${entries.map((entry, i) => dartsetInput(entryLabel(entry, S.profiles), entry.dartset, i, true)).join("")}</div>` : ""}
    ${main ? `<section class="card" aria-labelledby="mo"><h2 id="mo">${esc(main.label)}</h2>${fieldControl(main, values[main.name])}</section>` : ""}
    ${mode.form_id === "x01" && entries.length ? `<details class="card" id="setup-handicap" ${setup.handicapOpen ? "open" : ""}>
      <summary>Handicap</summary>
      ${(teams ? usedTeams.map((t) => handicapRow(t, teamName(setup.teamNames, t), values.teamStartScores?.[t], setup,
        entries.some((e) => (e.team ?? 0) === t && e.kind === "ghost")))
        : entries.map((e, i) => handicapRow(i, entryLabel(e, S.profiles), e.startScore, setup, e.kind === "ghost"))).join("")}
      <div data-handicap-suggestion></div>
    </details>` : ""}
    ${more.length ? `<details class="card" id="more" ${setup.more ? "open" : ""}><summary>Weitere Optionen${best.active ? ` · ${esc(best.text)}` : ""}</summary>
      ${more.map(optRow).join("")}${mode.form_id === "x01" ? `<p class="dim">${best.active ? esc(best.text) : "Ein Leg entscheidet das Spiel."} „Legs je Set“ und „Sets“ geben an, wie viele zum Sieg nötig sind.</p>` : ""}</details>` : ""}
    <div class="startbar"><p class="notice" id="setup-notice" role="alert"></p>
      <button type="button" class="btn primary big" data-act="start" ${problem ? "disabled" : ""}>${ico("play")} Spiel starten</button>
      <p class="dim center" id="setup-problem">${esc(problem)}</p></div></div>`);
  if (measurement) {
    bindTargets($(".targets", view));
    for (const input of view.querySelectorAll("[data-set-start]")) {
      const entry = entries[Number(input.dataset.setStart)];
      if (entry.kind === "profile") suggestDartsets(input, entry.id);
    }
  }
  view.scrollTop = keep;
  if (focusKey) $(`[data-focus="${CSS.escape(focusKey)}"]`)?.focus({ preventScroll: true });
  showHandicapSuggestion($("#setup-handicap"), view.querySelector("input[name=start_score]"), handicapGroups, (scores) => {
    for (const { slot, score } of scores) {
      if (teams) (values.teamStartScores ??= {})[slot - 1] = score;
      else entries[slot - 1].startScore = score;
    }
    setup.handicapOpen = true;
    saveSetup(mode, setup);
    renderSetup(form);
    $(`#setup-handicap [data-handicap-slot="${scores[0].slot}"]`)?.focus();
  });
}

function setupProblem(mode, setup) {
  const problem = lineupProblem(setup.entries, mode, setup.teams) || (setup.teams ? teamNameProblem(setup.entries, setup.teamNames) : "");
  if (mode.form_id === MEASUREMENT) return targetProblem(setup.values) || problem;
  if (problem || mode.form_id !== "x01") return problem;
  const scores = setup.teams ? setup.entries.map((e) => setup.values.teamStartScores?.[e.team ?? 0])
    : setup.entries.map((e) => e.startScore);
  return parseStartScore(setup.values.start_score) === null
    || scores.some((score) => score !== "" && score !== undefined && parseStartScore(score) === null) ? START_SCORE_ERROR : "";
}

// Ausbullen ohne Kamera: Ergebnis ordnet die Aufstellung (bei Teams die Teams) neu; danach wie gewohnt starten.
async function runBullOff(mode, setup) {
  const participants = new Map(setup.teams
    ? [...new Set(setup.entries.map((e) => e.team ?? 0))].map((t) => [t, teamName(setup.teamNames, t)])
    : setup.entries.map((e, i) => [i, entryLabel(e, S.profiles)]));
  const order = await bullOffDialog(participants);
  if (!order || S.route.page !== "setup" || S.route.id !== mode.form_id) return;
  if (order === "camera") return startCameraBullOff(mode, setup);
  setup.entries = applyBullOrder(setup.entries, order, setup.teams);
  saveSetup(mode, setup);
  renderSetup(mode.form_id);
  $("#setup-notice").textContent = `Startreihenfolge: ${order.map((id) => participants.get(id)).join(" → ")}`;
}

/* Ausbullen mit Kamera (F3.11 B): eigene Partie bull-off-v1 mit Live-Erkennung; die eingerichtete Aufstellung wird lokal
   gemerkt und nach dem Ausbullen in der ermittelten Reihenfolge gestartet (Server prüft bull_off_result). Gleicher Ablauf
   und gleiche Server-API wie die bisherige Oberfläche (profiles_ui.js: cameraMatchBody, applyCameraBullOff). */
function cameraSetup(matchId) {
  const setup = storage.get(CAMERA_BULL_KEY);
  return setup?.matchId === matchId && (setup.formId || setup.tournamentId) ? setup : null;
}

async function startCameraBullOff(mode, setup) {
  saveSetup(mode, setup);
  const remember = { formId: mode.form_id, targetId: uuid(), entries: setup.entries, teams: setup.teams,
    teamNames: setup.teamNames ?? [], values: setup.values };
  await createMatch(cameraBullOffBody(setup.entries, setup.teams, setup.teamNames, S.profiles),
    (t) => { const n = $("#setup-notice"); if (n) n.textContent = t; },
    { created: (matchId) => storage.set(CAMERA_BULL_KEY, { ...remember, matchId }) });
}

async function applyCameraBullOff(state) {
  const setup = cameraSetup(state.match_id);
  const order = state.presentation?.bull_off?.order ?? [];
  if (!setup || !order.length) return "Die Spielaufstellung ist hier nicht verfügbar.";
  if (setup.tournamentId) {
    const message = await tournaments.applyStarterBull(state, setup);
    if (!message) storage.set(CAMERA_BULL_KEY, null);
    return message;
  }
  const [cfg] = await Promise.all([api("GET", `/api/matches/${encodeURIComponent(state.match_id)}/config`), loadModes(), loadProfiles()]);
  if (cfg.code !== 200) return "Die Aufstellung des Ausbullens konnte nicht geladen werden.";
  const mode = modeByForm(setup.formId);
  const ids = cameraBullOrder(order, { players: cfg.data.players, entries: setup.entries, teams: setup.teams, teamNames: setup.teamNames });
  if (!mode || !ids) return "Die Spielaufstellung passt nicht zum Ausbullen. Bitte neu einrichten.";
  const entries = applyBullOrder(setup.entries, ids, setup.teams);
  const body = { ...matchBody(mode, setup.values, entries, setup.teams, setup.teamNames), match_id: setup.targetId,
    bull_off_result: { match_id: state.match_id, revision: state.revision } };
  let message = "";
  const ok = await createMatch(body, (t) => { message = t; }, { measurements: mode.form_id === MEASUREMENT ? entries : null, created: () => {
    storage.set(CAMERA_BULL_KEY, null);
    const kept = setupFor(mode);
    kept.entries = entries; // Setup merkt sich die ermittelte Reihenfolge
    saveSetup(mode, kept);
  } });
  return ok ? "" : message;
}

// Ausbullen abgebrochen: zurück zur unveränderten Aufstellung des Modus.
function cameraBullOffCancelled(matchId) {
  const setup = cameraSetup(matchId);
  storage.set(CAMERA_BULL_KEY, null);
  location.hash = setup?.tournamentId ? routeHash("turnier", setup.tournamentId)
    : setup ? routeHash("setup", setup.formId) : "#/start";
}

function setupAction(act, node) {
  const mode = modeByForm(S.route.id);
  if (!mode) return;
  const setup = setupFor(mode);
  const i = Number(node.dataset.i);
  if (act === "variant") {
    const target = modeByForm(node.dataset.id);
    if (!target || target.form_id === mode.form_id) return;
    const next = setupFor(target);
    next.entries = setup.entries.map((e) => ({ ...e }));
    saveSetup(target, next);
    saveSetup(mode, setup);
    return replaceHash(routeHash("setup", target.form_id));
  }
  if (act === "target-prefs" && mode.form_id === MEASUREMENT) {
    const prefs = S.profiles.get(node.dataset.id)?.prefs;
    if (prefs?.rules_version === mode.rules_version) Object.assign(setup.values, valuesFromConfig(mode, prefs));
  }
  if (act === "opt") setup.values[node.dataset.name] = JSON.parse(node.dataset.val);
  if (act === "step") {
    const field = mode.fields.find((f) => f.name === node.dataset.name);
    const max = field.form_maximum ?? field.maximum ?? 99;
    setup.values[field.name] = Math.min(max, Math.max(field.minimum ?? 1, Number(setup.values[field.name]) + Number(node.dataset.d)));
  }
  if (act === "mv") setup.entries = moveItem(setup.entries, i, Number(node.dataset.d));
  if (act === "rm") setup.entries.splice(i, 1);
  const nextTeam = () => (setup.teams ? { team: setup.entries.length % 2 } : {});
  if (act === "add-profile") setup.entries.push({ kind: "profile", id: node.dataset.id, ...nextTeam() });
  if (act === "add-guest") setup.entries.push({ kind: "guest", name: "", ...nextTeam() });
  if (act === "teams") {
    setup.teams = node.dataset.val === "1";
    if (setup.teams) setup.entries.forEach((e, k) => { e.team ??= k % 2; });
    else setup.entries = setup.entries.slice(0, maxPlayers(false, mode, setup.entries));
  }
  if (act === "start") {
    if (setupProblem(mode, setup)) return;
    saveSetup(mode, setup);
    return createMatch(matchBody(mode, setup.values, setup.entries, setup.teams, setup.teamNames),
      (t) => { $("#setup-notice").textContent = t; }, { measurements: mode.form_id === MEASUREMENT ? setup.entries : null });
  }
  if (act === "bull") return runBullOff(mode, setup);
  saveSetup(mode, setup);
  renderSetup(mode.form_id);
  if (act === "add-guest") $(`[data-guest="${setup.entries.length - 1}"]`)?.focus();
}

/* Sieg -------------------------------------------------------------------------------------------------------- */
async function renderWin(id) {
  setHTML(view, `<section class="win"><p class="dim">Lade Ergebnis …</p></section>`);
  const [st, stats, , tour] = await Promise.all([api("GET", `/api/matches/${encodeURIComponent(id)}?include_session=true`),
    api("GET", `/api/matches/${encodeURIComponent(id)}/stats`), loadModes(),
    api("GET", `/api/tournaments/by-match/${encodeURIComponent(id)}`)]);
  const tournamentId = tour.code === 200 ? tour.data?.tournament_id ?? null : null;
  if (S.route.page !== "sieg" || S.route.id !== id) return;
  if (st.code !== 200) {
    setHTML(view, `<div class="page">${head("Ergebnis")}<p class="notice">Spiel nicht gefunden.</p></div>`);
    return;
  }
  const state = st.data;
  milestones.observe(state);
  const bull = bullOffView(state);
  if (bull) { renderBullResult(id, state, bull, tournamentId, stats.data); return; }
  const w = winSummary(state, stats.data);
  const mode = modeByVersion(state.rules_version);
  const x01 = state.rules_version === "x01-v1";
  const ruleSummary = x01 ? handicapRuleSummary(Object.keys(state.scores),
    ({ wire }, name) => Object.hasOwn(state[wire] ?? {}, name) ? state[wire][name] : undefined) : "";
  const kpis = x01 && w.winner ? `<div class="kpis"><div class="kpi"><b>${de1(w.average)}</b><span>3-Dart-Average</span></div>
      <div class="kpi"><b>${w.highest ?? "–"}</b><span>Höchste Aufnahme</span></div>
      <div class="kpi"><b>${percent(w.doubleRate)}</b><span>Checkout-Quote${w.doubleAttempts ? ` (${w.doubleHits}/${w.doubleAttempts})` : ""}</span></div>
      <div class="kpi"><b>${w.darts ?? "–"}</b><span>Darts</span></div></div>` : "";
  const ended = state.status === "BEENDET";
  const aborted = state.status === "ABGEBROCHEN";
  const measurement = mode?.form_id === MEASUREMENT && (ended || aborted);
  const spreadData = measurement ? await api("GET", `/api/matches/${encodeURIComponent(id)}/spread`) : null;
  const measured = spreadData?.data?.players ?? [];
  if (S.route.page !== "sieg" || S.route.id !== id) return;
  const cooperative = state.presentation?.cooperative;
  const battleship = state.presentation?.battleship;
  const drawLabel = state.presentation?.draw_label ?? "Unentschieden";
  const title = aborted ? "Spiel abgebrochen" : !ended ? "Spiel läuft noch" : cooperative?.outcome ?? (w.draw ? drawLabel : w.winner);
  setHTML(view, `<section class="win" aria-labelledby="wn" data-match="${esc(id)}">${ended && !w.draw ? `<div class="check">${ico("check")}</div><div class="kicker">Gewinner</div>` : ""}
    <h1 class="name" id="wn" tabindex="-1">${esc(title ?? "")}</h1>
    ${x01 && w.checkout.length && w.winner ? `<p class="co">Checkout ${w.checkoutPoints ?? ""} · ${esc(w.checkout.join(" · "))}</p>` : ""}
    ${ruleSummary ? `<p class="dim">${esc(ruleSummary)}</p>` : ""}
    ${ended ? `<p class="dim duration" id="win-duration">${esc(timingView(stats.data?.timing)?.summary ?? "")}</p>` : ""}
    ${kpis}
    ${x01 ? `<p class="others">${w.others.map((o) => `${esc(o.name)}: noch ${esc(o.score)}`).join(" · ")}</p>`
      : cooperative ? `<p class="cooperative-result co">${esc(cooperative.points)} Punkte · Runde ${esc(cooperative.round)} · ${esc(cooperative.lives)} Leben</p>`
      : finalTable(state, mode)}
    ${golfScorecard(state.presentation, state.player_order ?? Object.keys(state.scores))}
    ${battleship?.darts_to_sink ? `<p class="co">Flotte in ${esc(battleship.darts_to_sink)} Darts versenkt</p>` : ""}
    ${battleship ? battleshipLegend(battleship.fleets) + battleshipBoards(battleship.fleets) : ""}
    ${resultCorrection(state)}
    ${measurement ? spreadLinks(id, Object.fromEntries(measured.map(p => [p.name, p.profile_id]))) : ""}
    ${measurement && !measured.length ? '<p class="notice">Dartsets konnten nicht geladen werden. Bitte Seite neu laden.</p>' : ""}
    ${measured.map((p, i) => dartsetEditor(id, p.name, p.dartset, i)).join("")}
    <div class="acts">${backButton()}${!ended && !aborted ? `<a class="btn primary big" href="${routeHash("spiel", id)}">Zum Spiel</a>` : ""}
      ${ended && tour.code === 200 && !tournamentId ? `<button type="button" class="btn primary big" data-act="rematch">${ico("repeat")} Revanche</button>` : ""}
      ${tournamentId ? `<a class="btn primary big" href="${routeHash("turnier", tournamentId)}" data-act-link="turnier">Zum Turnierbaum</a>` : ""}
      <a class="btn big" href="#/start">Neues Spiel</a></div>
    <p class="notice" id="win-notice" role="alert"></p>
    ${ended || aborted ? endStatsMarkup(stats.data) : ""}
    <p class="dim downloads">Herunterladen: <a href="/api/matches/${encodeURIComponent(id)}/report" download>Spielbericht (JSON)</a> · <a href="/api/matches/${encodeURIComponent(id)}/stats.csv" download>Statistik (CSV)</a></p></section>`);
  if (measurement) {
    bindDartsets(view);
    view.querySelectorAll(".dartset input").forEach((input, i) => suggestDartsets(input, measured[i].profile_id));
  }
  $("#wn").focus({ preventScroll: true });
}

// Ausbullen (bull-off-v1) hat keinen Sieger und keine Punkte: Ergebnisseite zeigt die Rangfolge mit Abstand.
function renderBullResult(id, state, bull, tournamentId, stats) {
  const aborted = state.status === "ABGEBROCHEN";
  const title = aborted ? "Ausbullen abgebrochen" : "Ausbullen";
  const items = bull.ranking.length ? `<ol class="bull-order" id="bull-result">${bull.ranking.map((r) => `<li value="${r.rank}">${esc(r.text)}${r.tie ? " (Gleichstand)" : ""}</li>`).join("")}</ol>`
    : '<p class="dim">Kein Ergebnis erfasst.</p>';
  setHTML(view, `<section class="win bullresult" aria-labelledby="wn" data-match="${esc(id)}">${aborted ? "" : '<div class="kicker">Rangfolge</div>'}
    <h1 class="name small" id="wn" tabindex="-1">${esc(title)}</h1>${items}
    <p class="dim">${tournamentId ? "Die Reihenfolge entscheidet den Gleichstand in der Gruppe."
      : "Das Ausbullen legt nur die Startreihenfolge fest. Es zählt nicht als Spiel."}</p>
    <div class="acts">${backButton()}${tournamentId ? `<a class="btn primary big" href="${routeHash("turnier", tournamentId)}" data-act-link="turnier">Zum Turnier</a>`
      : '<a class="btn primary big" href="#/start">Neues Spiel</a>'}</div>
    ${endStatsMarkup(stats)}</section>`);
  $("#wn").focus({ preventScroll: true });
}

// Endstand für alle Nicht-X01-Modi: gleiche Werte und Einheit wie in der Spielansicht, Sieger zuerst markiert.
function finalTable(state, mode) {
  const rows = finalRows(viewModel(state));
  if (!rows.length) return "";
  return `<table class="final" aria-label="Endstand${mode ? ` ${esc(mode.name)}` : ""}"><thead><tr><th scope="col">${state.teams ? "Team" : "Spieler"}</th>
    <th scope="col" class="num">${esc(rows[0].label)}</th></tr></thead><tbody>${rows.map((r) => `<tr${r.winner ? ' class="winner"' : ""} data-final="${esc(r.name)}">
    <td>${r.winner ? `${ico("check")} ` : ""}${esc(r.name)}${r.members ? ` <span class="dim">(${esc(r.members.join(", "))})</span>` : ""}${r.winner ? '<span class="sr"> (Sieger)</span>' : ""}</td>
    <td class="num">${esc(r.value)}</td></tr>`).join("")}</tbody></table>`;
}

/* Router ------------------------------------------------------------------------------------------------------ */
function route() {
  spread.leave();
  selftest.stop();
  game.leave();
  system.leave();
  S.route = parseRoute(location.hash);
  if (!["spiel", "sieg"].includes(S.route.page)) milestones.reset();
  if (S.route.page !== "sieg") caller.reset();
  if (!location.hash || !S.route.known) { replaceHash(routeHash("start")); return; }
  view.className = "";
  view.scrollTop = 0;
  const { page, id, sub } = S.route;
  const active = S.route;
  document.title = { start: "LocalDarts", setup: "Spiel einrichten · LocalDarts", spiel: "Spiel · LocalDarts", sieg: "Ergebnis · LocalDarts",
    profile: "Profile · LocalDarts", streuung: "Streuung · LocalDarts", system: "System · LocalDarts", turnier: "Turnier · LocalDarts" }[page];
  const done = (p) => Promise.resolve(p).then(() => {
    if (S.route === active && page !== "spiel" && page !== "sieg") $("h1", view)?.focus({ preventScroll: true });
  });
  if (page === "start") return done(renderStart());
  if (page === "setup") return done(Promise.all([loadModes(), loadProfiles(), loadSetupScope(active)])
    .then(() => { if (S.route === active) renderSetup(id); }));
  if (page === "spiel") return loadModes().then(() => { if (S.route === active) game.enter(id, sub); });
  if (page === "sieg") return done(renderWin(id));
  if (page === "streuung") return done(spread.enter(id, sub));
  if (page === "profile") return done(renderProfiles(view, id, sub, { loadModes }));
  if (page === "system") return done(system.render(id, sub));
  if (page === "turnier") {
    if (id !== "neu") return done(tournaments.render(id));
    return done(loadSetupScope(active).then(() => {
      if (S.route === active) return tournaments.render(id, S.serverStartId);
    }));
  }
}

/* Die Einträge teilen eine Routenliste im Tab. Ersetzungen gelten so auch für vorhandene Vorwärts-Einträge. */
const historyKey = history.state?.neuHistory?.key ?? `localdarts.neu.history.${uuid()}`;
let routes = [];
try { routes = JSON.parse(sessionStorage.getItem(historyKey)) ?? []; } catch { /* Verlauf im Speicher */ }
let historyIndex = history.state?.neuHistory?.index ?? 0;
let renderedHash = location.hash;

function saveHistory(index, hash) {
  historyIndex = index;
  routes[index] = hash;
  try { sessionStorage.setItem(historyKey, JSON.stringify(routes)); } catch { /* Verlauf im Speicher */ }
  history.replaceState({ ...history.state, neuHistory: { key: historyKey, index } }, "", hash || undefined);
}

function replaceHash(hash) {
  if (location.hash === hash) return;
  saveHistory(historyIndex, hash);
  renderedHash = hash;
  route();
}

function trackHistory() {
  const entry = history.state?.neuHistory;
  if (entry?.key === historyKey) historyIndex = entry.index;
  else {
    routes = routes.slice(0, historyIndex + 1);
    saveHistory(historyIndex + 1, location.hash);
  }
  if (renderedHash !== location.hash) {
    renderedHash = location.hash;
    route();
  }
}

function goBack() {
  const previous = routes.slice(0, historyIndex);
  const origin = S.route.page === "system" ? previous.findLast((hash) => parseRoute(hash).page !== "system") : null;
  const parent = parentRoute(S.route, origin);
  const index = previous.findLastIndex((hash) => {
    const { page, id, sub } = parseRoute(hash);
    return routeHash(page, id, sub) === parent;
  });
  if (index >= 0) history.go(index - historyIndex);
  else replaceHash(parent);
}

saveHistory(historyIndex, location.hash);
window.addEventListener("popstate", trackHistory);
window.addEventListener("hashchange", trackHistory);

// U5: Links innerhalb der System-Seiten (Reiter, Untermenüs) ersetzen den Verlaufseintrag, damit „Zurück“ ins Spiel führt.
document.addEventListener("click", (event) => {
  const link = event.target.closest("a[href^='#/']");
  if (!link || !view.contains(link) || event.defaultPrevented || event.button !== 0
    || event.ctrlKey || event.metaKey || event.shiftKey || link.target) return;
  if (!replacesHistory(S.route, parseRoute(link.getAttribute("href")))) return;
  event.preventDefault();
  if (link.getAttribute("href") !== location.hash) replaceHash(link.getAttribute("href"));
});

document.addEventListener("click", async (event) => {
  const node = event.target.closest("[data-act]");
  if (!node || node.disabled || !view.contains(node)) return;
  const act = node.dataset.act;
  if (act === "back") return goBack();
  if (S.route.page === "start" && act === "feedback") {
    node.focus();
    return openFeedback(routeHash("start"));
  }
  if (S.route.page === "start" && act === "resume") return resumeMatch(node.dataset.id);
  if (S.route.page === "setup") return setupAction(act, node);
  if (S.route.page === "turnier") return tournaments.action(act, node);
  if (S.route.page === "sieg" && act === "rematch") {
    const notice = $("#win-notice");
    node.disabled = true;
    try {
      await createMatch({}, (t) => { notice.textContent = t; }, { rematchId: S.route.id });
    } finally {
      node.disabled = false;
    }
  }
  if (S.route.page === "system") return system.action(act, node);
});

document.addEventListener("change", (event) => {
  const node = event.target;
  if (S.route?.page === "system") return system.change(node);
  if (S.route?.page !== "setup" || (!node.dataset?.add && node.dataset?.team === undefined && node.dataset?.ghostlegs === undefined)) return;
  const mode = modeByForm(S.route.id);
  const setup = mode && setupFor(mode);
  if (!setup || !node.value) return;
  if (node.dataset.team !== undefined) setup.entries[Number(node.dataset.team)].team = Number(node.value);
  else if (node.dataset.ghostlegs !== undefined) setup.entries[Number(node.dataset.ghostlegs)].legs = Number(node.value);
  else {
    const team = setup.teams ? { team: setup.entries.length % 2 } : {};
    setup.entries.push(node.dataset.add === "bot" ? { kind: "bot", level: Number(node.value), ...team } : { kind: "ghost", id: node.value, ...team });
  }
  saveSetup(mode, setup);
  renderSetup(mode.form_id);
});

document.addEventListener("input", (event) => {
  const node = event.target;
  if (S.route?.page === "turnier") return tournaments.input(node);
  if (S.route?.page !== "setup") return;
  const mode = modeByForm(S.route.id);
  const setup = mode && setupFor(mode);
  if (!setup) return;
  if (node.dataset.setStart !== undefined) {
    setup.entries[Number(node.dataset.setStart)].dartset = node.value;
  } else if (node.dataset.guest !== undefined) {
    const index = Number(node.dataset.guest);
    const entry = setup.entries[index];
    entry.name = node.value;
    const setInput = $(`[data-set-start="${index}"]`, view);
    if (setInput) $("span", setInput.closest("label")).textContent = `Dartset · ${entryLabel(entry, S.profiles)}`;
    if (!setup.teams) renameHandicapRow(index + 1, entryLabel(entry, S.profiles));
  } else if (node.dataset.handicapSlot !== undefined) {
    const index = Number(node.dataset.handicapSlot) - 1;
    const value = node.validity.badInput ? "?" : node.value;
    if (setup.teams) (setup.values.teamStartScores ??= {})[index] = value;
    else setup.entries[index].startScore = value;
  } else if (node.dataset.handicapRule) {
    const index = Number(node.dataset.ruleSlot) - 1;
    const { player, team } = HANDICAP_RULES.find(({ field }) => field === node.dataset.handicapRule);
    if (setup.teams) (setup.values[team] ??= {})[index] = node.value;
    else setup.entries[index][player] = node.value;
  } else if (node.dataset.field) {
    setup.values[node.dataset.field] = node.value;
    if (node.dataset.field === "start_score") {
      document.querySelectorAll('[data-act=opt][data-name=start_score]').forEach((button) => {
        button.setAttribute("aria-pressed", String(parseStartScore(node.value) === Number(button.dataset.val)));
      });
      document.querySelectorAll("#setup-handicap input").forEach((input) => { input.placeholder = node.value; });
    }
  } else if (node.dataset.teamname !== undefined) {
    setup.teamNames = [...(setup.teamNames ?? [])];
    const index = Number(node.dataset.teamname);
    setup.teamNames[index] = node.value;
    const name = teamName(setup.teamNames, index);
    document.querySelectorAll(`select[data-team] option[value="${index}"]`).forEach((o) => { o.textContent = name; });
    renameHandicapRow(index + 1, name);
  } else return;
  saveSetup(mode, setup);
  const problem = setupProblem(mode, setup);
  $("[data-act=start]").disabled = Boolean(problem);
  const bull = $("[data-act=bull]");
  if (bull) bull.disabled = Boolean(problem);
  $("#setup-problem").textContent = problem;
  $("#tldr").textContent = modeTldr(mode, setup.values);
});

document.addEventListener("toggle", (event) => {
  if (["more", "setup-handicap"].includes(event.target.id) && S.route?.page === "setup") {
    const mode = modeByForm(S.route.id);
    if (mode) setupFor(mode)[event.target.id === "more" ? "more" : "handicapOpen"] = event.target.open;
  }
}, true);

route();
