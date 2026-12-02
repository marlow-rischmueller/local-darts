/* U-Neu (E-137): Einstieg, Hash-Router und die Seiten Start, Setup, Sieg, Profile, System.
   Die Spielansicht steckt in game.js. Buchung nur über die bestehenden Server-Schnittstellen. */
import {
  parseRoute, routeHash, parentRoute, groupModes, modeTldr, modeTeaser, modeRules, modeSummary, fieldDefaults, bestOf,
  entryLabel, lineupProblem, matchBody, entriesFromConfig, valuesFromConfig, rematchBody, moveItem, startErrorText,
  BOT_LEVELS, MAX_PLAYERS, TEAM_NAMES, maxPlayers, de1, percent, finalRows, teamName, teamNameProblem, teamNamesFromConfig,
  GHOST_LEGS, applyBullOrder,
} from "./model.js";
import { viewModel } from "../logic.js";
import { winSummary } from "./gameview.js";
import { $, esc, setHTML, api, ico, toast, ask, head, rulesMarkup, storage } from "./ui.js";
import { createGame } from "./game.js";
import { renderProfiles } from "./profiles.js";
import { bullOffDialog } from "./bulloff.js";

const view = $("#view");
const S = {
  modes: null,          // Katalog aus /api/modes
  profiles: new Map(),  // profile_id → Profil
  setups: new Map(),    // form_id → {entries, values, more}
  depth: 0,             // Tiefe des aktuellen Verlaufseintrags in dieser App (0 = Einstieg; für „Zurück“)
  replacing: false,     // nächster hashchange ersetzt den Eintrag (gleiche Tiefe)
  route: null,
  busy: false,
};
const game = createGame({ view, onEnded: (id) => replaceHash(routeHash("sieg", id)), modeFor: (v) => modeByVersion(v) });

/* Daten ------------------------------------------------------------------------------------------------------- */
async function loadModes() {
  if (S.modes) return S.modes;
  const r = await api("GET", "/api/modes");
  if (r.code === 200) S.modes = r.data.modes;
  return S.modes ?? [];
}
const modeByForm = (form) => (S.modes ?? []).find((m) => m.form_id === form) ?? null;
const modeByVersion = (version) => (S.modes ?? []).find((m) => m.rules_version === version) ?? null;

async function loadProfiles() {
  const r = await api("GET", "/api/profiles");
  if (r.code === 200) S.profiles = new Map(r.data.profiles.map((p) => [p.profile_id, p]));
  return S.profiles;
}

/* Spiel anlegen: läuft noch ein Spiel, fragt ein Dialog, ob es beendet werden soll (wie bisherige Oberfläche). */
async function createMatch(body, notice) {
  if (S.busy) return;
  S.busy = true;
  notice("");
  try {
    let r = await api("POST", "/api/matches", body);
    while (r.code === 409 && r.data?.detail === "match_in_progress") {
      const list = r.data.matches.map((m) => m.players.map((n) => `${n} ${m.scores?.[n] ?? ""}`.trim()).join(", ")).join(" · ");
      const yes = await ask("Laufendes Spiel beenden?", `Es läuft noch ein Spiel (${list}). Beim Start eines neuen Spiels wird es beendet.`,
        "Neues Spiel starten", { danger: true });
      if (!yes) return;
      r = await api("POST", "/api/matches", { ...body, replace_match_ids: r.data.matches.map((m) => m.match_id) });
    }
    if (r.code === 201) {
      game.prime(r.data);
      location.hash = routeHash("spiel", r.data.match_id);
    } else if (r.code === 0) notice("Keine Verbindung zum Server.");
    else notice(startErrorText(r.code, r.data));
  } finally {
    S.busy = false;
  }
}

/* Start ------------------------------------------------------------------------------------------------------- */
async function renderStart() {
  setHTML(view, `<div class="page">${head("LocalDarts", { back: false })}<p class="dim">Lade …</p></div>`);
  const [modes, , last, open] = await Promise.all([loadModes(), loadProfiles(),
    api("GET", "/api/match-setup/last"), api("GET", "/api/matches?unfinished=true")]);
  if (S.route.page !== "start") return;
  const running = open.code === 200 ? open.data.matches : [];
  const config = last.code === 200 && last.data?.players?.length ? last.data : null;
  const lastMode = config && modeByVersion(config.rules_version);
  let hero = "";
  if (running.length) {
    hero = `<button type="button" class="hero" data-act="resume" data-id="${esc(running[0].match_id)}"><b>${ico("play")} Spiel fortsetzen</b>
      <span>${esc(running[0].players.join(", "))}</span></button>`;
  } else if (config && lastMode) {
    hero = `<button type="button" class="hero" data-act="repeat"><b>${ico("repeat")} Letztes Spiel wiederholen</b>
      <span>${esc(modeSummary(lastMode, config) || lastMode.name)} · ${esc(config.players.join(", "))}</span></button>`;
  }
  const names = [...S.profiles.values()].slice(0, 4).map((p) => p.name).join(" · ");
  const groups = groupModes(modes);
  setHTML(view, `<div class="page">${head("LocalDarts", { back: false })}
    <div class="top-grid">${hero}
      <a class="card entry" href="#/profile"><b>${ico("chart")} Profile &amp; Statistik</b>
        <span class="dim">${esc(names || "Noch keine Profile angelegt")}</span><span class="more">Alle ansehen ›</span></a></div>
    <p class="notice" id="start-notice" role="alert"></p>
    ${groups.map((g) => `<section class="cat" aria-labelledby="cat-${g.key}" data-category="${g.key}"><header><h2 id="cat-${g.key}">${esc(g.title)}</h2>
      <span class="dim">${esc(g.text)}</span></header><div class="tiles">${g.modes.map((m) => `<a class="card tile" href="${routeHash("setup", m.form_id)}" data-mode="${esc(m.form_id)}">
        <b>${esc(m.name)}${m.status === "vorschau" ? ' <span class="tag t-info">Vorschau</span>' : ""}</b><span class="d">${esc(modeTeaser(m))}</span></a>`).join("")}</div></section>`).join("")}
    <section class="cat" aria-labelledby="cat-turnier" data-category="turnier"><header><h2 id="cat-turnier">Turnier</h2>
      <span class="dim">K.-o.-Turniere mit 4 bis 8 Teilnehmern.</span></header><div class="tiles">
      <a class="card tile" href="/"><b>Turnier</b><span class="d">Turniere laufen vorerst in der bisherigen Oberfläche.</span></a></div></section>
    ${modes.length ? "" : '<p class="notice">Spielmodi konnten nicht geladen werden.</p>'}</div>`);
  S.lastConfig = config;
}

async function repeatLast() {
  const config = S.lastConfig;
  const mode = config && modeByVersion(config.rules_version);
  if (!mode) return;
  const body = matchBody(mode, valuesFromConfig(mode, config), entriesFromConfig(config));
  if (config.teams?.length) body.teams = config.teams.map((t) => ({ name: t.name, players: t.players.map((p) => config.players.indexOf(p) + 1) }));
  await createMatch(body, (t) => { const n = $("#start-notice"); if (n) n.textContent = t; });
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
    const saved = storage.get(`localdarts.neu.setup.${mode.form_id}`);
    const last = S.lastConfig ? entriesFromConfig(S.lastConfig) : [];
    const entries = (saved?.entries ?? last).filter((e) => e.kind === "guest" || e.kind === "bot"
      || S.profiles.has(e.id)).filter((e) => mode.bots || (e.kind !== "bot" && e.kind !== "ghost"));
    const teams = mode.teams !== false && Boolean(saved ? saved.teams : S.lastConfig?.rules_version === mode.rules_version && S.lastConfig?.teams);
    const lastNames = S.lastConfig?.rules_version === mode.rules_version ? teamNamesFromConfig(S.lastConfig) : [];
    setup = { entries: entries.slice(0, maxPlayers(teams)), teams, values: { ...fieldDefaults(mode), ...(saved?.values ?? {}) }, more: false,
      teamNames: Array.isArray(saved?.teamNames) ? saved.teamNames : lastNames.map((n, i) => (n === TEAM_NAMES[i] ? "" : n)) };
    S.setups.set(mode.form_id, setup);
  }
  return setup;
}

function saveSetup(mode, setup) {
  storage.set(`localdarts.neu.setup.${mode.form_id}`, { entries: setup.entries, values: setup.values, teams: setup.teams, teamNames: setup.teamNames });
}

function fieldControl(field, value) {
  const id = `f-${field.name}`;
  if (field.choices) {
    return `<div class="seg" role="group" aria-label="${esc(field.label)}">${field.choices.map((c) =>
      `<button type="button" data-act="opt" data-name="${esc(field.name)}" data-val="${esc(JSON.stringify(c.value))}" aria-pressed="${c.value === value}">${esc(c.label)}</button>`).join("")}</div>`;
  }
  if (field.type === "integer") {
    const max = field.form_maximum ?? field.maximum ?? 99;
    return `<div class="stepper" role="group" aria-label="${esc(field.label)}">
      <button type="button" class="btn" data-act="step" data-name="${esc(field.name)}" data-d="-1" aria-label="${esc(field.label)} verringern" ${value <= field.minimum ? "disabled" : ""}>−</button>
      <output id="${id}" aria-live="polite">${esc(value)}</output>
      <button type="button" class="btn" data-act="step" data-name="${esc(field.name)}" data-d="1" aria-label="${esc(field.label)} erhöhen" ${value >= max ? "disabled" : ""}>+</button></div>`;
  }
  return `<input class="input" id="${id}" data-field="${esc(field.name)}" value="${esc(value)}" aria-label="${esc(field.label)}">`;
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
  const limit = maxPlayers(teams);
  const problem = setupProblem(mode, setup);
  const usedTeams = teams ? [...new Set(entries.map((e) => e.team ?? 0))].sort() : [];
  const used = new Set(entries.filter((e) => e.kind === "profile").map((e) => e.id));
  const free = [...S.profiles.values()].filter((p) => !used.has(p.profile_id));
  const ghostOk = mode.bots && mode.form_id === "x01";
  const min = mode.minimum_players ?? 1;
  const [main, ...more] = mode.fields;
  const best = bestOf(values);
  const optRow = (f) => `<div class="opt"><span>${esc(f.label)}</span>${fieldControl(f, values[f.name])}</div>`;
  setHTML(view, `<div class="page" data-setup="${esc(mode.form_id)}">${head(mode.name)}
    <section class="card tldr" aria-label="Kurzregel">${ico("info")}<div><b>Kurzregel</b><p id="tldr">${esc(modeTldr(mode, values))}</p>
      ${mode.help_sections?.length ? `<details><summary>Ganze Regel</summary>${rulesMarkup(modeRules(mode, values))}</details>` : ""}</div></section>
    <section class="card" aria-labelledby="sp"><h2 id="sp">Spieler <span class="dim">(${min === limit ? min : `${min} bis ${limit}`})</span></h2>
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
        ${mode.bots ? `<select class="input" data-add="bot" aria-label="Bot hinzufügen"><option value="">+ Bot …</option>${BOT_LEVELS.map((l) => `<option value="${l}">Bot ${l}</option>`).join("")}</select>` : ""}
        ${ghostOk && S.profiles.size ? `<select class="input" data-add="ghost" aria-label="Ghost hinzufügen"><option value="">+ Ghost …</option>${[...S.profiles.values()].map((p) => `<option value="${esc(p.profile_id)}">Ghost von ${esc(p.name)}</option>`).join("")}</select>` : ""}</div>` : ""}
      ${teams ? `<div class="teamnames" aria-label="Teamnamen">${usedTeams.map((k) => `<label class="opt"><span>Name ${esc(TEAM_NAMES[k])}</span>
        <input class="input" data-teamname="${k}" data-focus="n${k}" value="${esc(setup.teamNames?.[k] ?? "")}" placeholder="${esc(TEAM_NAMES[k])}" maxlength="64"></label>`).join("")}</div>` : ""}
      <p class="dim mt">${teams ? "Teams werfen abwechselnd, im Team wechseln sich die Spieler ab. Bis 4 Teams zu je 2 Spielern."
        : "Die Reihenfolge ist die Wurfreihenfolge; mit den Pfeilen ändern."}
        ${(teams ? usedTeams.length : entries.length) > 1 ? ` Oder per <button type="button" class="btn" data-act="bull" data-focus="bull" ${problem ? "disabled" : ""}>Ausbullen</button> festlegen.` : ""}</p></section>
    ${main ? `<section class="card" aria-labelledby="mo"><h2 id="mo">${esc(main.label)}</h2>${fieldControl(main, values[main.name])}</section>` : ""}
    ${more.length ? `<details class="card" id="more" ${setup.more ? "open" : ""}><summary>Weitere Optionen${best.active ? ` · ${esc(best.text)}` : ""}</summary>
      ${more.map(optRow).join("")}${mode.form_id === "x01" ? `<p class="dim">${best.active ? esc(best.text) : "Ein Leg entscheidet das Spiel."} „Legs je Set“ und „Sets“ geben an, wie viele zum Sieg nötig sind.</p>` : ""}</details>` : ""}
    <div class="startbar"><p class="notice" id="setup-notice" role="alert"></p>
      <button type="button" class="btn primary big" data-act="start" ${problem ? "disabled" : ""}>${ico("play")} Spiel starten</button>
      <p class="dim center" id="setup-problem">${esc(problem)}</p></div></div>`);
  view.scrollTop = keep;
  if (focusKey) $(`[data-focus="${CSS.escape(focusKey)}"]`)?.focus({ preventScroll: true });
}

function setupProblem(mode, setup) {
  return lineupProblem(setup.entries, mode, setup.teams) || (setup.teams ? teamNameProblem(setup.entries, setup.teamNames) : "");
}

// Ausbullen ohne Kamera: Ergebnis ordnet die Aufstellung (bei Teams die Teams) neu; danach wie gewohnt starten.
async function runBullOff(mode, setup) {
  const participants = new Map(setup.teams
    ? [...new Set(setup.entries.map((e) => e.team ?? 0))].map((t) => [t, teamName(setup.teamNames, t)])
    : setup.entries.map((e, i) => [i, entryLabel(e, S.profiles)]));
  const order = await bullOffDialog(participants);
  if (!order || S.route.page !== "setup" || S.route.id !== mode.form_id) return;
  setup.entries = applyBullOrder(setup.entries, order, setup.teams);
  saveSetup(mode, setup);
  renderSetup(mode.form_id);
  $("#setup-notice").textContent = `Startreihenfolge: ${order.map((id) => participants.get(id)).join(" → ")}`;
}

function setupAction(act, node) {
  const mode = modeByForm(S.route.id);
  if (!mode) return;
  const setup = setupFor(mode);
  const i = Number(node.dataset.i);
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
    else setup.entries = setup.entries.slice(0, MAX_PLAYERS);
  }
  if (act === "start") {
    saveSetup(mode, setup);
    return createMatch(matchBody(mode, setup.values, setup.entries, setup.teams, setup.teamNames), (t) => { $("#setup-notice").textContent = t; });
  }
  if (act === "bull") return runBullOff(mode, setup);
  saveSetup(mode, setup);
  renderSetup(mode.form_id);
  if (act === "add-guest") $(`[data-guest="${setup.entries.length - 1}"]`)?.focus();
}

/* Sieg -------------------------------------------------------------------------------------------------------- */
async function renderWin(id) {
  setHTML(view, `<section class="win"><p class="dim">Lade Ergebnis …</p></section>`);
  const [st, stats, cfg] = await Promise.all([api("GET", `/api/matches/${encodeURIComponent(id)}`),
    api("GET", `/api/matches/${encodeURIComponent(id)}/stats`), api("GET", `/api/matches/${encodeURIComponent(id)}/config`), loadModes()]);
  if (S.route.page !== "sieg" || S.route.id !== id) return;
  if (st.code !== 200) {
    setHTML(view, `<div class="page">${head("Ergebnis")}<p class="notice">Spiel nicht gefunden.</p></div>`);
    return;
  }
  const state = st.data;
  const w = winSummary(state, stats.data);
  const mode = modeByVersion(state.rules_version);
  S.rematch = cfg.code === 200 && mode ? rematchBody(mode, cfg.data) : null;
  const x01 = state.rules_version === "x01-v1";
  const kpis = x01 && w.winner ? `<div class="kpis"><div class="kpi"><b>${de1(w.average)}</b><span>3-Dart-Average</span></div>
      <div class="kpi"><b>${w.highest ?? "–"}</b><span>Höchste Aufnahme</span></div>
      <div class="kpi"><b>${percent(w.doubleRate)}</b><span>Checkout-Quote${w.doubleAttempts ? ` (${w.doubleHits}/${w.doubleAttempts})` : ""}</span></div>
      <div class="kpi"><b>${w.darts ?? "–"}</b><span>Darts</span></div></div>` : "";
  const ended = state.status === "BEENDET";
  const title = !ended ? "Spiel läuft noch" : w.draw ? "Unentschieden" : w.winner;
  setHTML(view, `<section class="win" aria-labelledby="wn" data-match="${esc(id)}">${ended && !w.draw ? `<div class="check">${ico("check")}</div><div class="kicker">Gewinner</div>` : ""}
    <h1 class="name" id="wn" tabindex="-1">${esc(title ?? "")}</h1>
    ${x01 && w.checkout.length && w.winner ? `<p class="co">Checkout ${w.checkoutPoints ?? ""} · ${esc(w.checkout.join(" · "))}</p>` : ""}
    ${kpis}
    ${x01 ? `<p class="others">${w.others.map((o) => `${esc(o.name)}: noch ${esc(o.score)}`).join(" · ")}</p>`
      : finalTable(state, mode)}
    <div class="acts">${!ended ? `<a class="btn primary big" href="${routeHash("spiel", id)}">Zum Spiel</a>` : ""}
      ${S.rematch && ended ? `<button type="button" class="btn primary big" data-act="rematch">${ico("repeat")} Revanche</button>` : ""}
      <a class="btn big" href="#/start">Neues Spiel</a></div>
    <p class="notice" id="win-notice" role="alert"></p></section>`);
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

/* System ------------------------------------------------------------------------------------------------------ */
async function renderSystem(tab) {
  const tabs = { sicherungen: "Sicherungen", service: "Kameras & Kalibrierung", beenden: "Beenden" };
  const current = Object.hasOwn(tabs, tab) ? tab : "sicherungen";
  const nav = `<nav class="tabs" aria-label="Systembereiche">${Object.entries(tabs).map(([k, t]) =>
    `<a href="${routeHash("system", k)}" ${k === current ? 'aria-current="page"' : ""}>${esc(t)}</a>`).join("")}</nav>`;
  let body = "";
  if (current === "service") {
    body = `<div class="card"><h2>Kameras, Kalibrierung und Service</h2><p class="dim">Diese Bereiche sind noch nicht in die neue Oberfläche übernommen.
      Sie stehen vollständig in der bisherigen Oberfläche bereit.</p><p class="mt"><a class="btn primary" href="/">Bisherige Oberfläche öffnen</a></p></div>`;
  } else if (current === "beenden") {
    body = `<div class="card"><h2>LocalDarts beenden</h2><p class="dim">Laufende Spiele sind gespeichert und lassen sich nach dem Neustart fortsetzen.</p>
      <p class="mt"><button type="button" class="btn danger" data-act="quit">${ico("power")} LocalDarts beenden</button></p></div>`;
  } else {
    body = `<div class="card"><h2>Sicherungen</h2><ul class="list" id="backups"><li class="dim">Lade …</li></ul>
      <p class="dim mt" id="restore-hint"></p></div>`;
  }
  setHTML(view, `<div class="page">${head("System")}${nav}${body}</div>`);
  if (current === "sicherungen") {
    const r = await api("GET", "/api/backups");
    const list = $("#backups");
    if (!list) return;
    const rows = r.code === 200 ? r.data.generations ?? [] : [];
    setHTML(list, rows.length ? rows.map((g) => `<li><span>${esc(g.name ?? g.created_at ?? JSON.stringify(g))}</span><span class="dim">${esc(g.size_text ?? "")}</span></li>`).join("")
      : `<li class="dim">${r.code === 200 ? "Noch keine Sicherung vorhanden." : "Sicherungen konnten nicht geladen werden."}</li>`);
    if (r.data?.restore_command) $("#restore-hint").textContent = `Wiederherstellen: ${r.data.restore_command}`;
  }
}

/* Router ------------------------------------------------------------------------------------------------------ */
function route() {
  game.leave();
  S.route = parseRoute(location.hash);
  if (!location.hash || !S.route.known) { replaceHash(routeHash("start")); return; }
  view.className = "";
  view.scrollTop = 0;
  const { page, id, sub } = S.route;
  document.title = { start: "LocalDarts", setup: "Spiel einrichten · LocalDarts", spiel: "Spiel · LocalDarts", sieg: "Ergebnis · LocalDarts",
    profile: "Profile · LocalDarts", system: "System · LocalDarts" }[page];
  const done = (p) => Promise.resolve(p).then(() => {
    if (page !== "spiel" && page !== "sieg") $("h1", view)?.focus({ preventScroll: true });
  });
  if (page === "start") return done(renderStart());
  if (page === "setup") return done(Promise.all([loadModes(), loadProfiles(), S.lastConfig === undefined ? api("GET", "/api/match-setup/last").then((r) => { S.lastConfig = r.code === 200 ? r.data : null; }) : null])
    .then(() => { if (S.route.page === "setup") renderSetup(id); }));
  if (page === "spiel") return loadModes().then(() => { if (S.route.page === "spiel") game.enter(id); });
  if (page === "sieg") return done(renderWin(id));
  if (page === "profile") return done(renderProfiles(view, id, sub, { loadModes }));
  if (page === "system") return done(renderSystem(id));
}

/* Verlauf: jeder Eintrag trägt seine Tiefe in history.state. „Zurück“ geht zur vorigen Seite der App; ohne
   vorige Seite (direkt aufgerufene Adresse) zur logischen Elternseite, statt die App zu verlassen. */
function replaceHash(hash) {
  S.replacing = true;
  location.replace(hash);
}

function trackDepth() {
  const known = history.state?.neuDepth;
  if (Number.isInteger(known)) S.depth = known;
  else {
    if (!S.replacing) S.depth += 1;
    history.replaceState({ ...(history.state ?? {}), neuDepth: S.depth }, "");
  }
  S.replacing = false;
}

function goBack() {
  if (S.depth > 0) history.back();
  else replaceHash(parentRoute(S.route));
}

if (!Number.isInteger(history.state?.neuDepth)) history.replaceState({ ...(history.state ?? {}), neuDepth: 0 }, "");
S.depth = history.state.neuDepth;
window.addEventListener("hashchange", () => { trackDepth(); route(); });

document.addEventListener("click", async (event) => {
  const node = event.target.closest("[data-act]");
  if (!node || node.disabled || !view.contains(node)) return;
  const act = node.dataset.act;
  if (act === "back") return goBack();
  if (S.route.page === "start" && act === "repeat") return repeatLast();
  if (S.route.page === "start" && act === "resume") return resumeMatch(node.dataset.id);
  if (S.route.page === "setup") return setupAction(act, node);
  if (S.route.page === "sieg" && act === "rematch" && S.rematch) {
    return createMatch(S.rematch, (t) => { $("#win-notice").textContent = t; });
  }
  if (S.route.page === "system" && act === "quit") {
    if (!await ask("LocalDarts beenden?", "Laufende Spiele bleiben gespeichert.", "Beenden", { danger: true })) return;
    const r = await api("POST", "/api/shutdown", {});
    toast(r.code === 200 ? "LocalDarts wird beendet." : "Beenden ist hier nicht verfügbar.");
  }
});

document.addEventListener("change", (event) => {
  const node = event.target;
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
  if (S.route?.page !== "setup") return;
  const mode = modeByForm(S.route.id);
  const setup = mode && setupFor(mode);
  if (!setup) return;
  if (node.dataset.guest !== undefined) setup.entries[Number(node.dataset.guest)].name = node.value;
  else if (node.dataset.field) setup.values[node.dataset.field] = node.value;
  else if (node.dataset.teamname !== undefined) {
    setup.teamNames = [...(setup.teamNames ?? [])];
    setup.teamNames[Number(node.dataset.teamname)] = node.value;
    document.querySelectorAll(`select[data-team] option[value="${Number(node.dataset.teamname)}"]`)
      .forEach((o) => { o.textContent = teamName(setup.teamNames, Number(node.dataset.teamname)); });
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
  if (event.target.id === "more" && S.route?.page === "setup") {
    const mode = modeByForm(S.route.id);
    if (mode) setupFor(mode).more = event.target.open;
  }
}, true);

S.lastConfig = undefined;
route();
