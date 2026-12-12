/* Turnier-Baukasten und Spielplan. */
import {
  routeHash, entryLabel, moveItem, builderProblem, builderBody, tournamentErrorText, bracketRounds, tournamentHeadline,
  tournamentListLabel, fieldDefaults, modeTldr, groupOptions, swissTargets, templateBody, templatePhases, isEliminationPhase,
  BUILDER_MAX, BUILDER_MIN, TOURNAMENT_STATUS,
} from "./model.js";
import { $, esc, setHTML, api, ico, ask, head, fieldControl, handicapInput, updateHandicapLabel, storage } from "./ui.js";
import { readSetup, writeSetup } from "../setup-storage.js";
import { bullOffDialog } from "./bulloff.js";
import { showHandicapSuggestion } from "./handicap.js";
import { parseStartScore, START_SCORE_ERROR } from "../modes/x01.js";

const ROOT = "/api/tournaments";
const TEMPLATES = "/api/tournament-templates";
const KEY = "localdarts.neu.turnier";
const LINES_KEY = "localdarts.neu.turnier.linien";
const drawRules = "Zufall mischt die Eingabereihenfolge mit einem gespeicherten Seed. Gruppen werden für neue Turniere abwechselnd vorwärts und rückwärts besetzt. Die besten Setzplätze liegen in verschiedenen Hälften des K.-o.-Baums und erhalten zuerst ein Freilos.";
const groupRules = "Es zählen Siege, dann Legdifferenz (bei Partienserien Partiedifferenz), dann Siege im direkten Vergleich der Gleichplatzierten. Bleibt ein Gleichstand, entscheidet Ausbullen.";
const swissRules = "Die erste Runde folgt der Setzliste oder wird mit gespeichertem Seed ausgelost. Danach spielen möglichst gleiche Bilanzen gegeneinander. In jeder ungeraden Bilanzgruppe erhält der niedrigste Setzplatz ohne bisheriges Freilos einen Sieg. Hatten alle eines, ist der niedrigste Setzplatz an der Reihe. Nach den Freilosen wählt die Auslosung die Runde mit den wenigsten Wiederholungen. Bei Gleichstand zählt zuerst die Anzahl der Ausweichpaarungen und danach ihr Gesamtbilanzabstand. Jeweils der kleinere Wert entscheidet. Bei unvermeidbaren Wiederholungen kommen ältere Begegnungen zuerst infrage. Bei ungleicher Bilanz gilt das höhere Best of. Die Rangfolge ergibt sich aus mehr Siegen, weniger Niederlagen, Buchholz (Summe der Siege gewerteter Gegner) und Setzplatz.";
const doubleRules = "Alle beginnen im Winner Bracket. Die erste Niederlage führt ins Loser Bracket, die zweite zum Ausscheiden. Wo mehrere Verlierer aus derselben Winner-Runde nachrücken, wechseln benachbarte Spieler die Zweige, um frühe Wiederholungen zu vermeiden. Leere Plätze führen zu Freilosen. Im Grand Final treffen die beiden Bracket-Sieger in einer einzigen Partie oder Serie ohne Reset aufeinander. Der Gewinner belegt Platz 1. Der Verlierer belegt Platz 2, auch wenn es seine erste Niederlage ist. Die übrigen Plätze folgen der Ausscheiderunde im Loser Bracket.";
const phaseLabels = { groups: "Gruppenphase", swiss: "Swiss-Phase", knockout: "K.-o.-Phase", double_elimination: "Double Elimination" };
const starterLabels = { seeded: "Gesetzter beginnt", bull_off: "Ausbullen", random: "Zufall" };
const starterRules = {
  seeded: "Der Spieler mit dem besseren Setzplatz beginnt.",
  bull_off: "Wer das Ausbullen gewinnt, beginnt die erste Partie der Paarung.",
  random: "Die Turnier-ID und die Paarungsnummer bestimmen den Anwurf reproduzierbar.",
};
const info = (label, rules) => `<details><summary>${label}</summary><p class="dim">${rules}</p></details>`;

export function createTournaments({ view, loadProfiles, route, enterMatch, rememberStarterBull }) {
  const T = { modes: [], profiles: new Map(), form: null, bracket: null, busy: false, templates: [], templateId: "", serverStartId: null };
  let lineObserver;

  const current = () => route();
  const notice = (text) => { const n = $("#t-notice"); if (n) n.textContent = text; };

  async function render(id, serverStartId) {
    lineObserver?.disconnect();
    setHTML(view, `<div class="page">${head("Turnier")}<p class="dim">Lade …</p></div>`);
    if (id === "neu") {
      if (T.serverStartId !== serverStartId) {
        T.serverStartId = serverStartId;
        T.form = null;
        T.templateId = "";
      }
      return renderForm();
    }
    if (id) return renderBracket(id);
    return renderList();
  }

  /* Liste ----------------------------------------------------------------------------------------------------- */
  function listItems(items) {
    return `<ul class="list tlist">${items.map((item) => {
      const l = tournamentListLabel(item);
      return `<li${item.hidden ? ' class="dim"' : ""}><a href="${routeHash("turnier", item.tournament_id)}" data-tid="${esc(item.tournament_id)}"><b>${esc(l.title)}</b>
        <span class="dim">${esc(l.names)}</span></a><span class="tag ${item.winner ? "t-ok" : item.status === "aborted" ? "t-bad" : "t-info"}">${esc(l.state)}</span>
        ${item.hidden || ["finished", "aborted"].includes(item.status) ? `<button type="button" class="btn ghost"
          data-act="${item.hidden ? "t-unhide" : "t-hide"}" data-tid="${esc(item.tournament_id)}">${item.hidden ? "Einblenden" : "Ausblenden"}</button>` : ""}</li>`;
    }).join("")}</ul>`;
  }

  async function renderList() {
    const r = await api("GET", `${ROOT}?hidden=1`);
    if (current().page !== "turnier" || current().id) return;
    if (r.code === 200) T.modes = r.data.modes;
    const items = r.code === 200 ? [...r.data.tournaments].reverse() : [];
    const visible = items.filter((item) => !item.hidden);
    const hidden = items.filter((item) => item.hidden);
    const hiddenOpen = $("#t-hidden")?.open;
    setHTML(view, `<div class="page" data-turnier="liste">${head("Turnier")}
      <p class="mt"><a class="btn primary big" href="${routeHash("turnier", "neu")}" data-t="new">${ico("plus")} Neues Turnier</a></p>
      <p class="notice" id="t-notice" role="alert">${r.code === 200 ? "" : "Turniere konnten nicht geladen werden."}</p>
      ${visible.length ? `<h2 class="mt">Bisherige Turniere</h2>${listItems(visible)}`
        : hidden.length ? '<p class="dim mt">Keine eingeblendeten Turniere.</p>'
        : r.code === 200 ? '<p class="dim mt">Noch kein Turnier angelegt.</p>' : ""}
      ${hidden.length ? `<details class="mt" id="t-hidden" ${hiddenOpen ? "open" : ""}>
        <summary class="dim">Ausgeblendete anzeigen (${hidden.length})</summary>${listItems(hidden)}</details>` : ""}</div>`);
  }

  /* Neues Turnier --------------------------------------------------------------------------------------------- */
  async function renderForm() {
    const [r, templates] = await Promise.all([
      T.modes.length ? null : api("GET", ROOT), api("GET", TEMPLATES), loadProfiles().then((p) => { T.profiles = p; }),
    ]);
    if (r?.code === 200) T.modes = r.data.modes;
    if (current().page !== "turnier" || current().id !== "neu") return;
    if (!T.modes.length) {
      setHTML(view, `<div class="page">${head("Neues Turnier")}<p class="notice">Turnier-Spielmodi konnten nicht geladen werden.</p></div>`);
      return;
    }
    if (!T.form) {
      const saved = readSetup(KEY, T.serverStartId);
      const version = T.modes.some((m) => m.rules_version === saved?.version) ? saved.version : T.modes[0].rules_version;
      T.form = { entries: (saved?.entries ?? []).filter((e) => e.kind === "guest" || T.profiles.has(e.id)), seeding: saved?.seeding ?? "input",
        phases: saved?.phases?.map((phase) => ({ starter: "seeded", ...phase }))
          ?? (saved ? [{ ...newPhase("knockout"), version, values: saved.values ?? {} }] : []) };
    }
    T.templates = templates.data?.templates ?? [];
    if (!T.templates.some(({ id }) => id === T.templateId)) T.templateId = "";
    drawForm();
    if (templates.code !== 200) $("#t-template-notice").textContent = "Vorlagen konnten nicht geladen werden.";
  }

  const formMode = (phase) => T.modes.find((m) => m.rules_version === phase.version) ?? T.modes[0];
  const phaseValues = (phase, mode) => ({ ...fieldDefaults(mode), ...phase.values[mode.rules_version] });
  const newPhase = (kind) => ({ kind, version: T.modes[0].rules_version, values: {}, best_of: "1", starter: "seeded",
    ...(kind === "groups" ? { groupBy: "size" } : kind === "swiss" ? { first_round: "random", record_best_of: {} }
      : { round_best_of: {} }) });
  const save = () => writeSetup(KEY, T.serverStartId, T.form);
  const number = (label, key, value, max, step = 1, min = 1, placeholder = "") => `<label class="opt"><span>${esc(label)}</span>
    <input class="input" type="number" min="${min}" max="${max}" step="${step}" data-phase-field="${key}"
      value="${esc(value)}" placeholder="${esc(placeholder)}"></label>`;

  function groupSummary(options, hasNext, variable) {
    if (!options.smallest) return "Mindestens zwei Spieler je Gruppe erforderlich.";
    if (variable) return "Die Gruppeneinteilung richtet sich nach der Zahl der Weiterkommenden aus Swiss.";
    const size = options.smallest === options.largest ? options.smallest : `${options.smallest}–${options.largest}`;
    const layout = `${options.groups} ${options.groups === 1 ? "Gruppe" : "Gruppen"} mit je ${size} Spielern.`;
    return hasNext && options.next ? `${layout} Es kommen ${options.next} Spieler in die nächste Phase.` : layout;
  }

  function groupFields(phase, count, hasNext, variable) {
    const options = groupOptions(phase, count);
    const bySize = options.field === "group_size";
    return `<div class="seg" role="group" aria-label="Gruppenaufteilung">
      <button type="button" data-act="t-group-by" data-val="size" aria-pressed="${bySize}">Nach Gruppengröße</button>
      <button type="button" data-act="t-group-by" data-val="count" aria-pressed="${!bySize}">Nach Gruppenanzahl</button></div>
      ${number(bySize ? "Gruppengröße (höchstens)" : "Gruppenanzahl", options.field,
        phase[options.field] ?? options.requested, bySize ? BUILDER_MAX : Math.max(1, Math.floor(count / 2)), 1, bySize ? (variable ? 3 : 2) : 1)}
      <p class="dim" data-group-recommended ${phase[options.field] == null ? "" : "hidden"}>Empfehlung</p>
      ${number("Weiterkommende je Gruppe", "advance", phase.advance ?? options.advance, Math.max(1, options.smallest))}
      <p class="dim" data-advance-recommended ${phase.advance == null ? "" : "hidden"}>Empfehlung</p>
      <p class="dim" data-group-summary aria-live="polite">${groupSummary(options, hasNext, variable)}</p>`;
  }

  function swissRecordFields(phase, count) {
    const [wins, losses] = swissTargets(phase, count);
    if ([wins, losses].some((n) => !Number.isInteger(n) || n < 1 || n > BUILDER_MAX)) return "";
    const records = [];
    for (let w = 0; w < wins; w++) {
      for (let l = 0; l < losses; l++) records.push([w, l]);
    }
    const selected = records.some((record) => record.join("-") === phase.editRecord) ? phase.editRecord : "0-0";
    return `<label class="opt"><span>Bilanz (Siege–Niederlagen)</span><select class="input" data-phase-field="editRecord">
      ${records.map(([w, l]) => {
        const key = `${w}-${l}`;
        return `<option value="${key}" ${key === selected ? "selected" : ""}>${w}–${l}</option>`;
      }).join("")}</select></label>
      ${number("Best of für diese Bilanz", `record-${selected}`, phase.record_best_of?.[selected] ?? "", 39, 2, 1, phase.best_of)}`;
  }

  function swissFields(phase, count) {
    const [suggested] = swissTargets({}, count);
    const label = `Automatisch (bis ${suggested})`;
    return `<label class="opt"><span>Erste Runde</span><select class="input" data-phase-field="first_round">
      <option value="random" ${phase.first_round !== "seeded" ? "selected" : ""}>Zufällig</option>
      <option value="seeded" ${phase.first_round === "seeded" ? "selected" : ""}>Nach Setzliste</option></select></label>
      ${number("Siege zum Weiterkommen", "win_target", phase.win_target ?? "", BUILDER_MAX, 1, 1, label)}
      ${number("Niederlagen zum Ausscheiden", "loss_limit", phase.loss_limit ?? "", BUILDER_MAX, 1, 1, label)}
      <details data-phase-rounds ${phase.roundsOpen ? "open" : ""}><summary>Best of je Bilanz</summary>
        <div data-swiss-record>${swissRecordFields(phase, count)}</div></details>
      ${info("Swiss-Regeln", swissRules)}`;
  }

  function roundFields(phase, count, variable) {
    const rounds = Math.ceil(Math.log2(Math.max(2, count)));
    const upper = Array.from({ length: rounds }, (_, index) => {
      const round = index + 1;
      return number((!variable && ["Finale", "Halbfinale", "Viertelfinale"][rounds - round]) || `Runde ${round}`,
        `round-${round}`, phase.round_best_of[round] ?? "", 39, 2);
    }).join("");
    if (phase.kind === "knockout") return upper;
    const lower = Array.from({ length: 2 * rounds - 2 }, (_, index) => {
      const round = index + 1;
      return number(`Runde ${round}`, `loser-round-${round}`, phase.loser_round_best_of?.[round] ?? "", 39, 2);
    }).join("");
    return `<h3>Winner Bracket</h3>${upper}<h3>Loser Bracket</h3>${lower}
      ${number("Grand Final", "final_best_of", phase.final_best_of ?? "", 39, 2)}`;
  }

  function formProblem() {
    if (!T.form.phases.length) return "Spielphase wählen";
    if (!isEliminationPhase(T.form.phases.at(-1))) return "K.-o.-Phase oder Double Elimination hinzufügen.";
    const problem = builderProblem(T.form.entries, T.form.phases);
    if (problem) return problem;
    const x01 = T.form.phases.filter((phase) => formMode(phase).form_id === "x01");
    if (!x01.length) return "";
    return x01.some((phase) => parseStartScore(phaseValues(phase, formMode(phase)).start_score) === null)
      || T.form.entries.some(({ startScore }) =>
      startScore !== undefined && startScore !== "" && parseStartScore(startScore) === null) ? START_SCORE_ERROR : "";
  }

  function drawPhase(phase, i, count, variable) {
    const mode = formMode(phase);
    const values = phaseValues(phase, mode);
    const fields = mode.fields.filter(({ name }) => name !== "legs_to_win_set" && name !== "sets_to_win_match");
    const optRow = (fd) => `<div class="opt"><span>${esc(fd.label)}</span>${fieldControl(fd, values[fd.name], `p${i}-`)}</div>`;
    return `<section class="card tphase" data-phase="${i}" aria-labelledby="phase-${i}">
      <div class="opt"><h2 id="phase-${i}">${phaseLabels[phase.kind]}</h2>
        <button type="button" class="btn ghost" data-act="t-rm-phase" aria-label="Phase ${i + 1} entfernen">${ico("x")}</button></div>
      <div class="seg mb" role="group" aria-label="Spielmodus">${T.modes.map((m) =>
        `<button type="button" data-act="t-mode" data-val="${esc(m.rules_version)}" aria-pressed="${m.rules_version === mode.rules_version}">${esc(m.name)}</button>`).join("")}</div>
      <p class="dim">${esc(modeTldr(mode, values))}</p>
      ${fields.slice(0, 1).map(optRow).join("")}
      ${number(mode.form_id === "x01" ? "Best of Legs" : "Best of Partien", "best_of", phase.best_of, 39, 2)}
      <div class="opt"><span>Anwurf</span><div class="seg" role="group" aria-label="Anwurf">
        ${Object.entries(starterLabels).map(([rule, label]) => `<button type="button" data-act="t-starter"
          data-val="${rule}" data-focus="starter-${i}-${rule}" aria-pressed="${phase.starter === rule}">${label}</button>`).join("")}</div></div>
      ${phase.kind === "groups" ? groupFields(phase, count, i < T.form.phases.length - 1, variable)
        : phase.kind === "swiss" ? swissFields(phase, count)
        : `<details data-phase-rounds ${phase.roundsOpen ? "open" : ""}><summary>Best of je Runde</summary><div data-round-fields>
          ${roundFields(phase, count, variable)}</div></details>
          ${phase.kind === "knockout" ? `<label class="opt"><span>Spiel um Platz 3</span><input type="checkbox" data-phase-field="third_place"
            ${phase.third_place ? "checked" : ""}></label>` : info("Double-Elimination-Regeln", doubleRules)}`}
      ${fields.length > 1 ? `<details data-phase-more ${phase.more ? "open" : ""}><summary>Weitere Optionen</summary>${fields.slice(1).map(optRow).join("")}</details>` : ""}</section>`;
  }

  function drawForm() {
    const f = T.form;
    const problem = formProblem();
    const used = new Set(f.entries.filter((e) => e.kind === "profile").map((e) => e.id));
    const free = [...T.profiles.values()].filter((p) => !used.has(p.profile_id));
    const keep = view.scrollTop;
    const focusKey = document.activeElement?.dataset?.focus;
    const templatesOpen = $("#t-templates")?.open;
    const templateName = $("#t-template-name")?.value;
    const x01Phase = f.phases.findIndex((phase) => formMode(phase).form_id === "x01");
    let count = f.entries.length;
    let variable = false;
    const phaseMarkup = f.phases.map((phase, i) => {
      const markup = drawPhase(phase, i, count, variable);
      if (phase.kind === "groups") count = groupOptions(phase, count).next;
      if (phase.kind === "swiss") variable = true;
      return markup;
    }).join("");
    setHTML(view, `<div class="page" data-turnier="neu">${head("Neues Turnier")}
      <details id="t-templates" ${templatesOpen ? "open" : ""}><summary>Eigene Vorlagen</summary>
        <label class="opt"><span>Vorlage</span><select class="input" id="t-template" data-focus="template">
          <option value="">Vorlage auswählen</option>${T.templates.map(({ id, name }) =>
            `<option value="${esc(id)}" ${id === T.templateId ? "selected" : ""}>${esc(name)}</option>`).join("")}
        </select></label>
        <label class="opt"><span>Name</span><input class="input" id="t-template-name" maxlength="80"
          data-focus="template-name" value="${esc(templateName ?? "")}"></label>
        <div class="acts tacts">${[["save", "Aufbau speichern"], ["load", "Laden"], ["rename", "Umbenennen"], ["delete", "Löschen"]]
          .map(([act, label]) => `<button type="button" class="btn" data-act="t-template-${act}" data-focus="template-${act}"
            ${act !== "save" && !T.templateId ? "disabled" : ""}>${label}</button>`).join("")}</div>
        <p class="notice" id="t-template-notice" role="status"></p></details>
      <section class="card" aria-labelledby="tp"><h2 id="tp">Teilnehmer <span class="dim">(${BUILDER_MIN} bis ${BUILDER_MAX})</span></h2>
        <ol class="rows">${f.entries.map((e, i) => `<li class="row" data-i="${i}"><span class="n">${i + 1}</span>
          ${e.kind === "guest" ? `<input class="input" data-tguest="${i}" data-focus="tg${i}" value="${esc(e.name ?? "")}" placeholder="Name des Gasts" aria-label="Name von Gast ${i + 1}" maxlength="64">`
            : `<span class="nm">${esc(entryLabel(e, T.profiles))}</span>`}
          <button type="button" class="btn ghost" data-act="t-mv" data-i="${i}" data-d="-1" aria-label="${esc(entryLabel(e, T.profiles))} nach oben" ${i === 0 ? "disabled" : ""}>${ico("up")}</button>
          <button type="button" class="btn ghost" data-act="t-mv" data-i="${i}" data-d="1" aria-label="${esc(entryLabel(e, T.profiles))} nach unten" ${i === f.entries.length - 1 ? "disabled" : ""}>${ico("down")}</button>
          <button type="button" class="btn ghost" data-act="t-rm" data-i="${i}" aria-label="${esc(entryLabel(e, T.profiles))} entfernen">${ico("x")}</button></li>`).join("")}</ol>
        ${f.entries.length < BUILDER_MAX ? `<div class="chips">${free.map((p) => `<button type="button" class="chip" data-act="t-add-profile" data-id="${esc(p.profile_id)}" data-focus="tp${esc(p.profile_id)}">+ ${esc(p.name)}</button>`).join("")}
          <button type="button" class="chip" data-act="t-add-guest" data-focus="tguest">+ Gast</button></div>` : ""}
        ${x01Phase >= 0 && f.entries.length ? `<details id="t-handicap" ${f.handicapOpen ? "open" : ""}><summary>X01-Handicap für alle Phasen</summary>
          ${f.entries.map((e, i) => handicapInput(i + 1, entryLabel(e, T.profiles), e.startScore, "Startwert der Phase")).join("")}
          <div data-handicap-suggestion></div></details>` : ""}
        <div class="opt mt"><span>Setzliste</span><div class="seg" role="group" aria-label="Setzliste">
          <button type="button" data-act="t-seed" data-val="input" aria-pressed="${f.seeding === "input"}">Wie eingegeben</button>
          <button type="button" data-act="t-seed" data-val="random" aria-pressed="${f.seeding === "random"}">Zufällig</button>
          <button type="button" data-act="t-seed" data-val="profile_average" aria-pressed="${f.seeding === "profile_average"}">Profil-Average</button></div></div>
        ${info("Regeln zur Setzliste", drawRules)}</section>
      <h2 class="mt">Spielphasen</h2>${phaseMarkup}
      <div class="acts tacts"><button type="button" class="btn" data-act="t-add-group">${ico("plus")} Gruppenphase</button>
        <button type="button" class="btn" data-act="t-add-swiss">${ico("plus")} Swiss-Phase</button>
        ${f.phases.some(isEliminationPhase) ? "" : `<button type="button" class="btn" data-act="t-add-knockout">${ico("plus")} K.-o.-Phase</button>
          <button type="button" class="btn" data-act="t-add-double">${ico("plus")} Double Elimination</button>`}</div>
      <div class="startbar"><p class="notice" id="t-notice" role="alert"></p>
        <button type="button" class="btn primary big" data-act="t-create" ${problem ? "disabled" : ""}>${ico("play")} Turnier anlegen</button>
        <p class="dim center" id="t-problem" aria-live="polite">${esc(problem)}</p></div></div>`);
    const groups = f.entries.map((entry, i) => ({
      slot: i + 1, profiles: [entry.kind === "profile" ? entry.id : null],
    }));
    showHandicapSuggestion($("#t-handicap"), view.querySelector(`[data-phase="${x01Phase}"] input[name=start_score]`), groups, (scores) => {
      for (const { slot, score } of scores) f.entries[slot - 1].startScore = score;
      rememberDetails();
      save();
      drawForm();
      $(`#t-handicap [data-handicap-slot="${scores[0].slot}"]`)?.focus();
    });
    view.scrollTop = keep;
    if (focusKey) $(`[data-focus="${CSS.escape(focusKey)}"]`)?.focus({ preventScroll: true });
  }

  async function changeTemplate(action) {
    if (T.busy) return;
    const id = T.templateId;
    const name = $("#t-template-name").value.trim();
    const path = `${TEMPLATES}/${encodeURIComponent(id)}`;
    const tell = (message) => { const node = $("#t-template-notice"); if (node) node.textContent = message; };
    if ((action === "save" || action === "rename") && !name) {
      $("#t-template-name").focus();
      return tell("Bitte einen Namen für die Vorlage eingeben.");
    }
    T.busy = true;
    try {
      const selected = T.templates.find((item) => item.id === id);
      if (action === "delete" && !await ask("Vorlage löschen?", selected.name, "Vorlage löschen", { danger: true })) return;
      const r = action === "save" ? await api("POST", TEMPLATES, templateBody(T.modes, name, T.form.seeding, T.form.phases))
        : action === "load" ? await api("GET", path)
          : action === "rename" ? await api("PATCH", path, { name }) : await api("DELETE", path, {});
      if (current().page !== "turnier" || current().id !== "neu") return;
      if (![200, 201, 204].includes(r.code)) {
        const messages = {
          invalid_tournament_template: "Die gespeicherte Vorlage ist ungültig und konnte nicht geladen werden.",
          tournament_template_name_exists: "Dieser Vorlagenname ist bereits vergeben.",
          invalid_request: "Bitte die Phasen und Einstellungen der Vorlage prüfen.",
          tournament_template_not_found: "Die Vorlage wurde nicht gefunden.",
        };
        return tell(messages[r.data?.detail] ?? "Die Vorlage konnte nicht verarbeitet werden.");
      }
      if (action === "load") {
        rememberDetails();
        T.form.phases = templatePhases(r.data);
        T.form.seeding = r.data.seeding;
        save();
      } else {
        T.templates = T.templates.filter((item) => item.id !== id || action === "save");
        T.templateId = r.data?.id ?? "";
        if (r.data) T.templates.push({ id: r.data.id, name: r.data.name });
        T.templates.sort((a, b) => a.name.localeCompare(b.name, "de"));
        $("#t-template-name").value = r.data?.name ?? "";
      }
      drawForm();
      tell({ save: "Vorlage gespeichert.", load: "Vorlage geladen.", rename: "Vorlage umbenannt.", delete: "Vorlage gelöscht." }[action]);
    } finally {
      T.busy = false;
    }
  }

  async function create() {
    if (T.busy) return;
    if (formProblem()) return;
    T.busy = true;
    notice("");
    try {
      const r = await api("POST", ROOT, builderBody(T.modes, T.form.entries, T.form.seeding, T.form.phases));
      if (r.code === 201) location.hash = routeHash("turnier", r.data.tournament_id);
      else notice(tournamentErrorText(r.code, r.data));
    } finally {
      T.busy = false;
    }
  }

  /* Turnierbaum ----------------------------------------------------------------------------------------------- */
  async function renderBracket(id) {
    const r = await api("GET", `${ROOT}/${encodeURIComponent(id)}`);
    if (current().page !== "turnier" || current().id !== id) return;
    if (r.code !== 200) {
      setHTML(view, `<div class="page">${head("Turnier")}<p class="notice">${r.code === 404 ? "Turnier wurde nicht gefunden." : "Turnier konnte nicht geladen werden."}</p></div>`);
      return;
    }
    drawBracket(r.data);
  }

  function drawBracket(data, message = "") {
    lineObserver?.disconnect();
    T.bracket = data;
    const top = tournamentHeadline(data);
    const phases = data.phases ?? [{ kind: "knockout", pairings: data.pairings }];
    const next = data.pairings.find((p) => p.pair_id === data.next_pairing_id);
    const nextNames = next ? next.seeds.map((s) => data.participants[s - 1]?.name).join(" gegen ") : "";
    const needsBull = next?.starter === "bull_off" && next.starter_seed == null;
    const decision = data.pairings.find((p) => p.pair_id === data.next_tiebreak_id);
    setHTML(view, `<div class="page" data-turnier="baum" data-tid="${esc(data.tournament_id)}">${head(data.phases ? "Turnier" : "Turnierbaum")}
      <p class="dim">${esc(data.mode_name)} · ${data.participants.length} Teilnehmer</p>
      ${data.phases ? info("Regeln zur Setzliste", `${drawRules}${data.seed == null ? "" : ` Seed dieses Turniers: ${esc(data.seed)}.`}`) : ""}
      ${top.text ? `<p class="tbanner ${top.tone}" role="status">${top.tone === "ok" ? ico("check") : ico("warn")} ${esc(top.text)}</p>` : ""}
      ${data.status === "finished" && !data.winner ? '<p class="tbanner" role="status">Turnier beendet</p>' : ""}
      <div class="acts tacts">
        ${data.active_match_id ? `<button type="button" class="btn primary big" data-act="t-resume">${ico("play")} Partie fortsetzen</button>` : ""}
        ${!data.active_match_id && next ? `<button type="button" class="btn primary big" data-act="t-next">${ico("play")}
          ${needsBull ? "Um Anwurf ausbullen" : "Nächstes Spiel"}: ${esc(nextNames)}</button>` : ""}
        ${decision ? `<button type="button" class="btn primary big" data-act="t-bull">${ico("play")} Ausbullen starten · Gruppe ${decision.group}</button>` : ""}
        ${data.status === "active" ? `<button type="button" class="btn danger" data-act="t-abort">${ico("x")} Turnier abbrechen</button>` : ""}</div>
      <p class="notice" id="t-notice" role="alert">${esc(message)}</p>
      ${next?.starter_seed != null ? `<p class="dim">Anwurf: ${esc(data.participants[next.starter_seed - 1].name)}</p>` : ""}
      ${data.withdrawn?.length ? `<p class="dim">Aufgegeben oder nicht angetreten:
        ${data.withdrawn.map((seed) => esc(data.participants[seed - 1].name)).join(", ")}</p>` : ""}
      ${data.withdrawable?.length ? `<details><summary>Aufgabe oder Nichtantritt eintragen</summary>
        <ul class="list">${data.withdrawable.map((seed) => `<li>
          <button type="button" class="btn ghost" data-act="t-withdraw" data-seed="${seed}">${esc(data.participants[seed - 1].name)}</button>
        </li>`).join("")}</ul></details>` : ""}
      ${phases.map((phase, index) => {
        const title = phaseLabels[phase.kind];
        const heading = data.phases ? `<h2 class="mt">${title}${phases.length > 1 ? ` · Phase ${index + 1}` : ""}</h2>
          ${phase.starter ? info(`Anwurf · ${starterLabels[phase.starter]}`,
            `${starterRules[phase.starter]} Bei Best of wechselt der Anwurf nach jedem Leg oder jeder gewerteten Partie.`) : ""}` : "";
        if (phase.status === "waiting") return `${heading}<p class="dim">Teilnehmer stehen nach der vorigen Phase fest.</p>`;
        if (isEliminationPhase(phase)) {
          const rules = phase.kind === "double_elimination" ? info("Double-Elimination-Regeln", doubleRules) : "";
          return heading + rules + drawTree(bracketRounds({ ...data, pairings: phase.pairings }), index);
        }
        const swiss = phase.kind === "swiss";
        return heading + (phase.kind === "groups" ? drawGroups(phase, data.participants, index < phases.length - 1)
          : (swiss ? drawSwiss(phase, data.participants) : "")
            + drawRounds(bracketRounds({ ...data, pairings: phase.pairings }, swiss), index, swiss));
      }).join("")}${data.standings?.length ? drawStandings(data) : ""}</div>`);
    observeLines();
  }

  function drawStandings(data) {
    const format = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 2 });
    return `<table class="final mt"><caption>Abschlusstabelle</caption><thead><tr>
      <th scope="col">Platz</th><th scope="col">Spieler</th><th scope="col" class="num">Siege</th>
      <th scope="col" class="num">Legs</th><th scope="col" class="num">3-Dart-Average</th></tr></thead>
      <tbody>${data.standings.map((row) => `<tr><td>${row.place}</td>
        <th scope="row">${esc(data.participants[row.seed - 1].name)}</th>
        <td class="num">${row.wins}</td><td class="num">${row.legs}</td>
        <td class="num">${row.average == null ? "–" : format.format(row.average)}</td></tr>`).join("")}</tbody></table>`;
  }

  function drawGroups(phase, participants, hasNext) {
    const name = (seed) => esc(participants[seed - 1].name);
    const difference = phase.rules.rules_version === "x01-v1" ? "Legdifferenz" : "Partiedifferenz";
    const criteria = { difference: `${difference} entscheidet`, direct: "Direkter Vergleich entscheidet",
      bull_off: "Ausbullen hat entschieden", bull_off_needed: "Gleichstand: Ausbullen nötig" };
    return info("Regeln zur Gruppenwertung", groupRules) + phase.groups.map((group) => `<section class="tgroup">
      <table class="final"><caption>Gruppe ${group.number}</caption><thead><tr><th scope="col">Spieler</th>
        <th scope="col" class="num">Spiele</th><th scope="col" class="num">Siege</th><th scope="col" class="num">${difference}</th></tr></thead>
      <tbody>${group.standings.map((row, i) => `<tr><th scope="row">${name(row.seed)}
        ${row.withdrawn ? '<small class="dim"> · Aufgabe</small>' :
          row.decided_by ? `<small class="dim"> · ${criteria[row.decided_by]}</small>` : ""}
        ${group.complete && !row.withdrawn && (hasNext ? i < phase.advance : i === 0)
          ? `<small class="dim"> · ${hasNext ? "Weiter" : "Gruppensieg"}</small>` : ""}</th>
        <td class="num">${row.played}</td><td class="num">${row.wins}</td><td class="num">${row.leg_difference}</td></tr>`).join("")}</tbody></table>
      <details><summary>Partien</summary><ul class="list">${phase.pairings.filter((pair) => pair.group === group.number).map((pair) => `<li>
        <span>${pair.best_of ? pair.seeds.map(name).join(" gegen ") : `Ausbullen · ${pair.seeds.map(name).join(", ")}`}</span>
        <span class="dim">${(pair.match_id || pair.status === "forfeit") && pair.best_of ? `${pair.score.join(":")} · ` : ""}${esc(TOURNAMENT_STATUS[pair.status] ?? "Abgebrochen")}</span>
        ${pair.match_id && pair.status !== "running" ? `<a class="btn ghost" href="${routeHash("sieg", pair.match_id)}">Partie ansehen</a>` : ""}</li>`).join("")}</ul></details>
      </section>`).join("");
  }

  function drawSwiss(phase, participants) {
    const states = { active: "Im Rennen", qualified: "Weiter", eliminated: "Ausgeschieden", withdrawn: "Aufgabe" };
    const pairing = phase.first_round === "seeded" ? "Erste Runde nach Setzliste." : `Seed der ersten Runde: ${esc(phase.draw_seed)}.`;
    return `${info("Swiss-Regeln", `${swissRules} ${pairing}`)}
      <p class="dim">${phase.win_target} Siege zum Weiterkommen · ${phase.loss_limit} Niederlagen zum Ausscheiden</p>
      <table class="final"><caption>Swiss-Tabelle</caption><thead><tr><th scope="col">Spieler</th>
        <th scope="col" class="num">Bilanz</th><th scope="col" class="num">Buchholz</th><th scope="col">Status</th></tr></thead>
      <tbody>${phase.swiss_standings.map((row) => `<tr><th scope="row">${esc(participants[row.seed - 1].name)}</th>
        <td class="num">${row.wins}–${row.losses}</td><td class="num">${row.buchholz}</td><td>${states[row.status]}</td></tr>`).join("")}</tbody></table>`;
  }

  function drawTree(rounds, index) {
    if (!rounds.length) return '<p class="dim">Keine Paarung erforderlich.</p>';
    const upper = rounds.filter((r) => r.bracket === "winner" && !r.thirdPlace);
    const lower = rounds.filter((r) => r.bracket === "loser");
    const final = rounds.find((r) => r.bracket === "final");
    const bronze = rounds.find((r) => r.thirdPlace);
    const columns = final ? Math.max(upper.length + 1, lower.length) : upper.length;
    const lines = storage.get(LINES_KEY) !== false;
    return `<button type="button" class="btn" data-act="t-lines" aria-pressed="${lines}" aria-controls="t-tree-${index}">Linien</button>
      <div class="tree-scroll" id="t-tree-${index}" tabindex="0" role="region" aria-label="Turnierbaum">
        <div class="bracket elimination" data-columns="${columns}" data-lines="${lines}">
          <svg class="tree-lines" aria-hidden="true"></svg>
          ${treeSection(upper, "winner", final ? "Winner Bracket" : "")}
          ${final ? `<section class="tree-special" data-bracket="final" data-column="${columns}">
            <h3>Grand Final</h3>${pairCard(final.pairs[0], "article")}</section>` : ""}
          ${lower.length ? treeSection(lower, "loser", "Loser Bracket") : ""}
          ${bronze ? `<section class="tree-special" data-column="${columns}">
            <h3>${bronze.label}</h3>${pairCard(bronze.pairs[0], "article")}</section>` : ""}
        </div>
      </div>`;
  }

  function treeSection(rounds, bracket, label) {
    const rows = new Map();
    return `${label ? `<h3 class="tree-heading">${label}</h3>` : ""}
      <section class="tree-section" data-bracket="${bracket}" aria-label="${label || "K.-o.-Runden"}">
      ${rounds.map((round, column) => `<h4 data-column="${column + 1}">${esc(round.label)}</h4>
        ${round.pairs.map((pair, position) => {
          const feeds = pair.sources.filter(([id, outcome]) => outcome === "winner" && rows.has(id));
          // Ein Sieger bleibt auf seiner Höhe. Zwei Sieger treffen sich in der Mitte.
          const row = feeds.length ? feeds.reduce((sum, [id]) => sum + rows.get(id), 0) / feeds.length
            : 2 + position * 2;
          rows.set(pair.id, row);
          return pairCard(pair, "article", `data-row="${row}" data-column="${column + 1}"`);
        }).join("")}`).join("")}</section>`;
  }

  function observeLines() {
    const tree = $(".elimination");
    if (!tree) return;
    tree.style.setProperty("--columns", tree.dataset.columns);
    for (const node of tree.querySelectorAll("[data-column]")) {
      node.style.gridColumn = node.dataset.column;
      if (node.dataset.row) node.style.gridRow = `${node.dataset.row} / span 2`;
    }
    const svg = tree.querySelector(".tree-lines");
    const cards = new Map([...tree.querySelectorAll("[data-pair]")].map((card) => [card.dataset.pair, card]));
    lineObserver = new ResizeObserver((_, observer) => {
      if (!tree.isConnected) return observer.disconnect();
      if (tree.dataset.lines === "false") return;
      const bounds = tree.getBoundingClientRect();
      const paths = [];
      for (const card of cards.values()) {
        const to = card.getBoundingClientRect();
        for (const id of card.dataset.feeds.split(" ").filter(Boolean)) {
          const from = cards.get(id).getBoundingClientRect();
          const y1 = from.top + from.height / 2 - bounds.top;
          const y2 = to.top + to.height / 2 - bounds.top;
          if (from.left === to.left) {
            const x = to.left - bounds.left + to.width * 0.85;
            paths.push(`M${x} ${from.top - bounds.top}V${to.bottom - bounds.top}`);
          } else {
            const x1 = from.right - bounds.left;
            const x2 = to.left - bounds.left;
            const mid = x2 - Math.min(20, (x2 - x1) / 2);
            paths.push(`M${x1} ${y1}H${mid}V${y2}H${x2}`);
          }
        }
      }
      svg.replaceChildren(...paths.map((d) => {
        const line = document.createElementNS(svg.namespaceURI, "path");
        line.setAttribute("d", d);
        return line;
      }));
    });
    lineObserver.observe(tree);
    for (const card of cards.values()) lineObserver.observe(card);
  }

  function drawRounds(rounds, index, swiss) {
    return `<div class="bracket" aria-label="${swiss ? "Swiss-Runden" : "Turnierbaum"}">${rounds.map((round) => {
      const id = `t-round-${index}-${round.round}`;
      return `<section class="bround" aria-labelledby="${id}"><h2 id="${id}">${esc(round.label)}</h2>
        <ul>${round.pairs.map((p) => pairCard(p, "li")).join("")}</ul></section>`;
    }).join("")}</div>`;
  }

  function pairCard(p, tag, placement = "") {
    return `<${tag} class="card pair${p.next ? " next" : ""}" data-pair="${p.id}" data-status="${esc(p.status)}"
          data-feeds="${p.sources.filter(([, outcome]) => outcome === "winner").map(([id]) => id).join(" ")}" ${placement}>
          ${p.code ? `<b class="pair-code">${esc(p.code)}</b>` : ""}
          ${p.sides.map((s) => `<div class="side${s.winner ? " won" : ""}${s.open ? " open" : ""}">${s.winner ? ico("check") : ""}<span>${esc(s.name)}</span>${s.winner ? '<span class="sr"> (weiter)</span>' : ""}</div>`).join("")}
          ${p.status !== "bye" ? `<span class="tag ${p.status === "running" ? "t-info" : p.status === "finished" ? "t-ok" : ""}">${esc(p.next ? "Als Nächstes" : p.statusText)}</span>` : ""}
          ${p.note ? `<p class="dim">${esc(p.note)}</p>` : ""}
          ${p.records ? `<p class="dim">Bilanz ${esc(p.records)}</p>` : ""}
          ${p.pairingNotice ? `<p class="notice" data-swiss-pairing-notice>${esc(p.pairingNotice)}</p>` : ""}
          ${p.matchId ? `<a class="btn ghost" href="${routeHash("sieg", p.matchId)}">Partie ansehen</a>` : ""}</${tag}>`;
  }

  async function play(resume, bull = false) {
    const data = T.bracket;
    if (!data || T.busy) return;
    T.busy = true;
    notice("");
    try {
      const body = { pair_id: bull ? data.next_tiebreak_id : data.next_pairing_id };
      let action = bull ? "bull-off" : "start";
      const pair = data.pairings.find((row) => row.pair_id === body.pair_id);
      if (!resume && pair?.starter === "bull_off" && pair.starter_seed == null) {
        const participants = new Map(pair.seeds.map((seed) => [seed, data.participants[seed - 1].name]));
        const order = await bullOffDialog(participants);
        if (!order || current().page !== "turnier" || current().id !== data.tournament_id) return;
        if (order === "camera") action = "starter-bull-off";
        else Object.assign(body, { starter_seed: order[0], expected_seeds: pair.seeds });
      }
      if (action === "start" && (pair?.records || pair?.bracket)) body.expected_seeds = pair.seeds;
      const r = resume ? await api("POST", `/api/matches/${encodeURIComponent(data.active_match_id)}/resume`, {})
        : await api("POST", `${ROOT}/${encodeURIComponent(data.tournament_id)}/${action}`, body);
      if (r.code === 201) {
        if (action === "starter-bull-off") rememberStarterBull(r.data.match_id, data.tournament_id, body.pair_id);
        return enterMatch(r.data);
      }
      if (resume && r.code === 200) return enterMatch(r.data.state ?? null, data.active_match_id);
      if (r.data?.detail === "match_in_progress") {
        notice("Eine andere Partie läuft. Bitte sie zuerst beenden (Startseite → Spiel fortsetzen).");
        return;
      }
      const again = await api("GET", `${ROOT}/${encodeURIComponent(data.tournament_id)}`);
      if (again.code === 200 && current().id === data.tournament_id) drawBracket(again.data, r.data?.message || "Der Spielstart konnte nicht bestätigt werden.");
      else notice(r.data?.message || "Der Spielstart konnte nicht bestätigt werden.");
    } finally {
      T.busy = false;
    }
  }

  async function applyStarterBull(state, { tournamentId, pairId }) {
    const r = await api("POST", `${ROOT}/${encodeURIComponent(tournamentId)}/start`, {
      pair_id: pairId, bull_off_result: { match_id: state.match_id, revision: state.revision },
    });
    if (r.code === 201) {
      enterMatch(r.data);
      return "";
    }
    if (r.data?.detail === "bull_off_result_changed") return "Das Ausbullen hat sich geändert. Bitte Ergebnis erneut prüfen.";
    if (r.data?.detail === "tournament_pairing_unavailable") return "Die Paarung ist im Turnier nicht mehr zum Start verfügbar.";
    if (r.data?.detail === "match_in_progress") return "Eine andere Partie läuft. Bitte sie zuerst beenden.";
    return r.code === 0 ? "Keine Verbindung zum Server." : "Die Turnierpartie konnte nicht gestartet werden.";
  }

  async function abort() {
    const data = T.bracket;
    if (!data) return;
    if (!await ask("Turnier abbrechen?", "Gespielte Partien bleiben gespeichert. Das Turnier kann danach nicht fortgesetzt werden.",
      "Turnier abbrechen", { danger: true, cancel: "Weiterspielen" })) return;
    const r = await api("POST", `${ROOT}/${encodeURIComponent(data.tournament_id)}/abort`, {});
    if (current().id !== data.tournament_id) return;
    if (r.code === 200) drawBracket(r.data);
    else notice("Das Turnier konnte nicht abgebrochen werden.");
  }

  async function withdraw(seed) {
    const data = T.bracket;
    if (!data || T.busy) return;
    T.busy = true;
    try {
      const name = data.participants[seed - 1].name;
      if (!await ask("Aufgabe oder Nichtantritt eintragen?", `${name} verliert alle offenen Partien. Der Eintrag ist endgültig.`,
        "Aufgabe eintragen", { danger: true, cancel: "Zurück" })) return;
      const r = await api("POST", `${ROOT}/${encodeURIComponent(data.tournament_id)}/withdraw`, { seed });
      if (current().id !== data.tournament_id) return;
      if (r.code === 200) drawBracket(r.data);
      else notice("Die Aufgabe konnte nicht eingetragen werden. Bitte Turnierstatus prüfen.");
    } finally {
      T.busy = false;
    }
  }

  async function changeVisibility(id, hide) {
    if (T.busy) return;
    T.busy = true;
    try {
      if (hide && !await ask("Turnier ausblenden?", "Das Turnier verschwindet aus der Liste. Gespielte Partien bleiben gespeichert.",
        "Ausblenden", { cancel: "Zurück" })) return;
      const r = await api("POST", `${ROOT}/${encodeURIComponent(id)}/${hide ? "hide" : "unhide"}`, {});
      if (current().page !== "turnier" || current().id) return;
      if (r.code === 204) {
        await renderList();
        const target = hide ? $("#t-hidden summary")
          : [...view.querySelectorAll(".tlist a")].find((link) => link.dataset.tid === id);
        target?.focus({ preventScroll: true });
      } else {
        notice(hide ? "Das Turnier konnte nicht ausgeblendet werden. Bitte Turnierstatus prüfen."
          : "Das Turnier konnte nicht eingeblendet werden. Bitte Turnierliste neu laden.");
      }
    } finally {
      T.busy = false;
    }
  }

  /* Ereignisse (von main.js weitergereicht) ------------------------------------------------------------------- */
  function action(act, node) {
    if (act === "t-next") return play(false);
    if (act === "t-bull") return play(false, true);
    if (act === "t-resume") return play(true);
    if (act === "t-abort") return abort();
    if (act === "t-hide" || act === "t-unhide") return changeVisibility(node.dataset.tid, act === "t-hide");
    if (act === "t-lines") {
      const lines = node.getAttribute("aria-pressed") !== "true";
      storage.set(LINES_KEY, lines);
      node.setAttribute("aria-pressed", lines);
      document.getElementById(node.getAttribute("aria-controls")).querySelector(".elimination").dataset.lines = lines;
      return;
    }
    if (act === "t-withdraw") return withdraw(Number(node.dataset.seed));
    if (!T.form || current().id !== "neu") return;
    if (act.startsWith("t-template-")) return changeTemplate(act.slice("t-template-".length));
    const f = T.form;
    const position = Number(node.closest("[data-phase]")?.dataset.phase);
    const phase = f.phases[position];
    const i = Number(node.dataset.i);
    if (act === "t-create") { save(); return create(); }
    rememberDetails();
    if (act === "t-mv") f.entries = moveItem(f.entries, i, Number(node.dataset.d));
    if (act === "t-rm") f.entries.splice(i, 1);
    if (act === "t-add-profile") f.entries.push({ kind: "profile", id: node.dataset.id });
    if (act === "t-add-guest") f.entries.push({ kind: "guest", name: "" });
    if (act === "t-seed") f.seeding = node.dataset.val;
    if (act === "t-starter") phase.starter = node.dataset.val;
    if (act === "t-group-by") phase.groupBy = node.dataset.val;
    if (act === "t-add-knockout") f.phases.push(newPhase("knockout"));
    if (act === "t-add-double") f.phases.push(newPhase("double_elimination"));
    if (act === "t-add-group" || act === "t-add-swiss") {
      const last = f.phases.findIndex(isEliminationPhase);
      f.phases.splice(last === -1 ? f.phases.length : last, 0, newPhase(act === "t-add-group" ? "groups" : "swiss"));
    }
    if (act === "t-rm-phase") f.phases.splice(position, 1);
    if (act === "t-mode") phase.version = node.dataset.val;
    if (act === "opt" || act === "step") {
      const mode = formMode(phase);
      const values = phaseValues(phase, mode);
      if (act === "opt") values[node.dataset.name] = JSON.parse(node.dataset.val);
      else {
        const field = mode.fields.find((x) => x.name === node.dataset.name);
        const max = field.form_maximum ?? field.maximum ?? 99;
        values[field.name] = Math.min(max, Math.max(field.minimum ?? 1, Number(values[field.name]) + Number(node.dataset.d)));
      }
      phase.values[mode.rules_version] = values;
    }
    save();
    drawForm();
    if (act === "t-add-guest") $(`[data-tguest="${f.entries.length - 1}"]`)?.focus();
  }

  function input(node) {
    if (!T.form || current().id !== "neu") return;
    if (node.id === "t-template") {
      T.templateId = node.value;
      $("#t-template-name").value = T.templates.find((item) => item.id === node.value)?.name ?? "";
      for (const act of ["load", "rename", "delete"]) $("[data-act=t-template-" + act + "]").disabled = !node.value;
      return;
    }
    const f = T.form;
    const section = node.closest("[data-phase]");
    const phase = f.phases[Number(section?.dataset.phase)];
    if (node.dataset.tguest !== undefined) {
      const index = Number(node.dataset.tguest);
      const entry = f.entries[index];
      entry.name = node.value;
      updateHandicapLabel(index + 1, entryLabel(entry, T.profiles));
    } else if (node.dataset.handicapSlot !== undefined) {
      f.entries[Number(node.dataset.handicapSlot) - 1].startScore = node.validity.badInput ? "?" : node.value;
    } else if (node.dataset.phaseField) {
      const key = node.dataset.phaseField;
      const value = node.type === "checkbox" ? node.checked : node.validity.badInput ? "?" : node.value;
      if (key.startsWith("round-")) phase.round_best_of[key.slice(6)] = value;
      else if (key.startsWith("loser-round-")) (phase.loser_round_best_of ??= {})[key.slice(12)] = value;
      else if (key.startsWith("record-")) (phase.record_best_of ??= {})[key.slice(7)] = value;
      else phase[key] = value;
      if (key === "first_round" && value === "seeded") delete phase.draw_seed;
      if (["group_count", "group_size", "advance", "editRecord", "win_target", "loss_limit", "best_of"].includes(key)) {
        refreshPhaseFields(key === "editRecord" ? section : null);
      }
    } else if (phase && node.dataset.field) {
      const mode = formMode(phase);
      phase.values[mode.rules_version] = { ...phaseValues(phase, mode), [node.dataset.field]: node.value };
      if (node.dataset.field === "start_score") {
        section.querySelectorAll('[data-act=opt][data-name=start_score]').forEach((button) => {
          button.setAttribute("aria-pressed", String(parseStartScore(node.value) === Number(button.dataset.val)));
        });
      }
    } else return;
    save();
    const problem = formProblem();
    $("[data-act=t-create]").disabled = Boolean(problem);
    $("#t-problem").textContent = problem;
  }

  function refreshPhaseFields(focusRecord) {
    const { entries, phases } = T.form;
    let count = entries.length;
    let variable = false;
    for (const section of view.querySelectorAll("[data-phase]")) {
      const i = Number(section.dataset.phase);
      const phase = phases[i];
      if (isEliminationPhase(phase)) {
        setHTML(section.querySelector("[data-round-fields]"), roundFields(phase, count, variable));
        continue;
      }
      if (phase.kind === "swiss") {
        const [suggested] = swissTargets({}, count);
        for (const key of ["win_target", "loss_limit"]) {
          section.querySelector(`[data-phase-field="${key}"]`).placeholder = `Automatisch (bis ${suggested})`;
        }
        setHTML(section.querySelector("[data-swiss-record]"), swissRecordFields(phase, count));
        if (section === focusRecord) section.querySelector('[data-phase-field="editRecord"]').focus();
        variable = true;
        continue;
      }
      const options = groupOptions(phase, count);
      const group = section.querySelector(`[data-phase-field="${options.field}"]`);
      const advance = section.querySelector('[data-phase-field="advance"]');
      if (options.field === "group_count") group.max = Math.max(1, Math.floor(count / 2));
      advance.max = Math.max(1, options.smallest);
      if (phase[options.field] == null) group.value = options.requested;
      if (phase.advance == null) advance.value = options.advance;
      section.querySelector("[data-group-recommended]").hidden = phase[options.field] != null;
      section.querySelector("[data-advance-recommended]").hidden = phase.advance != null;
      section.querySelector("[data-group-summary]").textContent = groupSummary(options, i < phases.length - 1, variable);
      count = options.next;
    }
  }

  function rememberDetails() {
    T.form.handicapOpen = Boolean($("#t-handicap")?.open);
    for (const section of view.querySelectorAll("[data-phase]")) {
      const phase = T.form.phases[Number(section.dataset.phase)];
      phase.more = Boolean(section.querySelector("[data-phase-more]")?.open);
      phase.roundsOpen = Boolean(section.querySelector("[data-phase-rounds]")?.open);
    }
  }

  return { render, action, input, applyStarterBull };
}
