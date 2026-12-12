import { orderBullOffLineup } from "./bull-off.js";
import { openBullOff } from "./bull-off-ui.js";
import { moveEntry, syncOrder } from "./start-order.js";
import { createProfileStatsUI } from "./profile_stats_ui.js";
import { currentRuleOptions, modeLabel } from "./modes/index.js";
import { readSetup, writeSetup } from "./setup-storage.js";
import {
  legacySummary, readLegacyRules, writeLegacyRules, parseStartScore, startScoreOverrides,
  START_SCORES, START_SCORE_MIN, START_SCORE_MAX, START_SCORE_ERROR,
} from "./modes/x01.js";

// F3.11 C: Plätze 1–4 stehen fest im Formular, weitere entstehen über „Spieler hinzufügen“ bis zur Modus-Höchstzahl.
const FIXED_SLOTS = 4;
const TEAM_SLOTS = 8;
const BOT_SLOTS = 4;
const TEAM_KEYS = ["A", "B", "C", "D"];
const DEFAULT_TEAMS = ["A", "B", "A", "B", "C", "D", "C", "D"];
const forms = new WeakMap();
const BOT_LEVELS = [20, 30, 40, 50, 60, 70, 80, 90, 100];
const CAMERA_BULL_OFF = Symbol();
const CAMERA_SETUP_KEY = "localdarts.bullOffSetup.v1";
const isBot = (value) => value.startsWith("bot:");
const isGhost = (value) => value.startsWith("ghost:");
const PROFILE_SLOT_ERRORS = {
  archived: "Profil archiviert – bitte neu wählen",
  missing: "Profil nicht verfügbar – bitte neu wählen",
};
const PROFILE_MESSAGES = {
  profile_name_taken: "Dieser Profilname ist bereits vergeben.",
  profile_not_found: "Dieses Profil ist nicht mehr vorhanden.",
};

const field = (form, name) => form.elements.namedItem(name);

// Das Select bleibt die Schnittstelle für Formularwerte und bestehende Change-Handler.
export function syncSegments(select, optionsChanged = false) {
  const source = select.parentElement;
  if (!source || !select.options?.length) return;
  let group = source.nextElementSibling;
  if (!select.hidden) {
    group = document.createElement("fieldset");
    group.className = "segment-field";
    const legend = document.createElement("legend");
    legend.textContent = source.firstChild.textContent.trim();
    if (select.hasAttribute("aria-label")) group.setAttribute("aria-label", select.getAttribute("aria-label"));
    group.append(legend, document.createElement("div"));
    group.lastElementChild.className = "segments";
    source.after(group);
    source.classList.add("segment-source");
    select.hidden = true;
    select.addEventListener("change", () => syncSegments(select));
    optionsChanged = true;
  }
  const track = group.lastElementChild;
  if (optionsChanged) {
    const name = `segment-${select.form?.id || "ui"}-${select.id || select.name}`;
    track.replaceChildren(...Array.from(select.options, (option) => {
      const label = document.createElement("label");
      const radio = document.createElement("input");
      const text = document.createElement("span");
      radio.type = "radio";
      radio.name = name;
      radio.value = option.value;
      radio.disabled = option.disabled;
      radio.addEventListener("change", () => {
        select.value = radio.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      });
      text.textContent = option.label;
      label.append(radio, text);
      return label;
    }));
  }
  for (const radio of track.querySelectorAll("input")) radio.checked = radio.value === select.value;
}

export function readRules(form) {
  const version = field(form, "rules_version").value;
  const current = forms.get(form)?.get(version);
  if (!current) return readLegacyRules(form);
  return {
    rules_version: version,
    ...Object.fromEntries(current.controls.map(({ spec, input }) => [
      spec.name, spec.name === "start_score" ? parseStartScore(input.value)
        : spec.none_label && input.value === "" ? null
        : spec.type === "integer" ? Number(input.value) : input.value,
    ])),
  };
}

function option(el, value, label) {
  const row = el("option", "", label);
  row.value = value;
  return row;
}

export function syncModeRules(form) {
  const groups = forms.get(form);
  if (!groups) return;
  const select = field(form, "rules_version");
  syncSegments(select);
  for (const [version, { group, controls }] of groups) {
    group.hidden = version !== select.value;
    for (const { input } of controls) input.disabled = group.hidden;
  }
}

export function buildModeRules(form, prefix, container, modes, defaultMode, el) {
  const select = field(form, "rules_version");
  select.replaceChildren(...modes.map((mode) => {
    const item = option(el, mode.rules_version, modeLabel(mode));
    item.defaultSelected = mode.rules_version === defaultMode;
    return item;
  }));
  select.parentElement.parentElement.hidden = false;
  select.value = defaultMode;
  syncSegments(select, true);

  const groups = new Map();
  for (const mode of modes) {
    const group = el("div", "opts");
    group.id = `${prefix}-${mode.form_id}-options`;
    const controls = mode.fields.map((spec) => {
      const label = el("label", "", spec.label);
      const input = el(spec.choices ? "select" : "input");
      input.name = spec.name;
      if (spec.choices) {
        input.id = `${group.id}-${spec.name}`;
        input.replaceChildren(...spec.choices.map(({ value, label }) => {
          const item = option(el, value, label);
          item.defaultSelected = value === spec.default;
          return item;
        }));
      } else {
        input.type = spec.type === "integer" ? "number" : "text";
        input.defaultValue = spec.default;
        if (spec.minimum != null) input.min = spec.minimum;
        const maximum = spec.form_maximum ?? spec.maximum;
        if (maximum != null) input.max = maximum;
        if (spec.type === "integer") input.inputMode = "numeric";
        input.required = !spec.none_label;
        if (spec.none_label) input.placeholder = spec.none_label;
      }
      input.value = spec.default;
      label.append(input);
      group.append(label);
      return { spec, input };
    });
    if (mode.form_id === "x01") {
      const { input } = controls.find(({ spec }) => spec.name === "start_score");
      const quick = el("div", "segments start-score-choices");
      quick.setAttribute("role", "group");
      quick.setAttribute("aria-label", "Startwert-Schnellwahl");
      for (const score of START_SCORES) {
        const button = el("button", "", String(score));
        button.type = "button";
        button.addEventListener("click", () => {
          input.value = score;
          input.dispatchEvent(new Event("input", { bubbles: true }));
        });
        quick.append(button);
      }
      input.parentElement.after(quick);
    }
    groups.set(mode.rules_version, { group, controls });
  }
  container.replaceChildren(...[...groups.values()].map(({ group }) => group));
  forms.set(form, groups);
  for (const { controls } of groups.values()) {
    for (const { input } of controls) if (input.options) syncSegments(input);
  }
  syncModeRules(form);
}

export function createProfileUI({ $, api, el, show, enterMatch, uuid }) {
  const startForm = $("new");
  const teamMode = $("team-mode");
  const orderChoice = $("start-order");
  const orderList = $("start-order-list");
  const editForm = $("profile-form");
  const editor = $("profile-edit");
  let profiles = new Map();
  let icons = new Map();
  let catalogRequest = null;
  let startBusy = false;
  let editBusy = false;
  let catalog = new Map();
  let legacyCatalog = new Map();
  let defaultMode;
  let modesRequest = null;
  let teamNames = TEAM_KEYS.map((key) => `Team ${key}`);
  const orderMethods = new Map();
  let serverStartId = null;
  let manualOrder = [];
  let bullOff = null;
  let pendingCameraSetup = null;
  const statistics = createProfileStatsUI({ $, api, el, show, loadModes, modes: () => [...catalog.values()] });
  // Unverändert übernommene Gastplätze behalten den gespeicherten Namen, auch wenn er leer ist.
  const savedGuests = new Map();

  const choice = (i) => field(startForm, `profile${i}`);
  const guest = (i) => field(startForm, `p${i}`);
  const teamChoice = (i) => field(startForm, `team${i}`);
  let slotCount = FIXED_SLOTS;
  const allSlots = () => Array.from({ length: slotCount }, (_, i) => i + 1);
  const availableSlots = () => allSlots().slice(0, slotLimit());
  // Gleiche Grenze wie der Server (game/config.py lineup_limit): Teams 8, mit Bot/Ghost 4, sonst max_players.
  function slotLimit() {
    if (teamMode.checked) return TEAM_SLOTS;
    const limit = Number.isInteger(selectedMode()?.max_players) ? selectedMode().max_players : FIXED_SLOTS;
    const bots = allSlots().some((i) => /^(bot|ghost):/.test(choice(i).value));
    return bots ? Math.min(limit, BOT_SLOTS) : limit;
  }

  function slotNode(i) {
    const box = el("div", "player-choice");
    box.id = `player-choice-${i}`;
    const label = el("label", "", `Spieler ${i} `);
    const select = el("select");
    select.name = `profile${i}`;
    select.setAttribute("aria-describedby", `profile-error-${i}`);
    select.append(option(el, "", "Gast"));
    label.append(select);
    const error = el("p", "profile-error");
    error.id = `profile-error-${i}`;
    error.setAttribute("role", "status");
    error.hidden = true;
    const input = el("input");
    Object.assign(input, { name: `p${i}`, type: "text", maxLength: 64, placeholder: "Gastname" });
    input.setAttribute("aria-label", `Gastname für Spieler ${i}`);
    input.setAttribute("aria-describedby", `profile-error-${i}`);
    const team = el("label", "", "Team ");
    team.id = `team-choice-${i}`;
    team.hidden = !teamMode.checked;
    const teamSelect = el("select");
    teamSelect.name = `team${i}`;
    teamSelect.setAttribute("aria-label", `Team für Spieler ${i}`);
    team.append(teamSelect);
    const remove = el("button", "", "Entfernen");
    remove.type = "button";
    remove.id = `remove-player-${i}`;
    remove.dataset.removePlayer = String(i);
    remove.setAttribute("aria-label", `Spieler ${i} entfernen`);
    box.append(label, error, input, team, remove);
    return box;
  }

  // Formularplätze auf n bringen (mindestens 4); neue Plätze erhalten Profil-, Bot- und Teamauswahl.
  function setSlotCount(n) {
    const target = Math.max(FIXED_SLOTS, n);
    if (target === slotCount) return;
    const values = allSlots().map((i) => choice(i).value);
    while (slotCount > target) {
      $(`player-choice-${slotCount}`).remove();
      savedGuests.delete(slotCount);
      slotCount -= 1;
    }
    const anchor = $("lineup-add");
    while (slotCount < target) {
      slotCount += 1;
      anchor.before(slotNode(slotCount));
      values.push("");
    }
    showTeamSelects();
    refreshChoices(values.slice(0, slotCount));
  }

  const handicap = new Map();
  const teamHandicap = new Map();
  const handicapKeys = (places, teams) => teams ? teams.map(({ name }) => name) : places.map(({ slot }) => slot);

  function restoreHandicap(places, teams, scores) {
    handicap.clear();
    teamHandicap.clear();
    if (!scores) return;
    const values = teams ? teamHandicap : handicap;
    handicapKeys(places, teams).forEach((key, index) => values.set(key, scores[index]));
  }

  // Platz entfernen: nachfolgende Plätze rücken auf, der letzte Platz entfällt.
  function removeSlot(slot) {
    const values = allSlots().map((i) => choice(i).value);
    for (let i = slot; i < slotCount; i++) {
      guest(i).value = guest(i + 1).value;
      teamChoice(i).value = teamChoice(i + 1).value;
      if (savedGuests.has(i + 1)) savedGuests.set(i, savedGuests.get(i + 1)); else savedGuests.delete(i);
      if (handicap.has(i + 1)) handicap.set(i, handicap.get(i + 1)); else handicap.delete(i);
    }
    handicap.delete(slotCount);
    values.splice(slot - 1, 1);
    values.push("");
    refreshChoices(values);
    setSlotCount(slotCount - 1);
  }
  const editNotice = (message) => show($("profiles-msg"), message);
  const startNotice = (message) => {
    show($("start-msg"), message);
    show($("overview-msg"), message);
  };
  const avatar = (id) => icons.get(profiles.get(id)?.avatar)?.icon || "";

  const modeFor = (version = defaultMode) => catalog.get(version) ?? legacyCatalog.get(version);
  const selectedMode = () => modeFor(field(startForm, "rules_version").value);
  const orderMode = () => field(startForm, "rules_version").value || "x01-v1";
  const orderKey = (version) => `localdarts.startOrder.${version}`;

  function orderMethod() {
    const version = orderMode();
    if (!orderMethods.has(version)) {
      const stored = readSetup(orderKey(version), serverStartId);
      orderMethods.set(version, stored === "manual" || stored === "bull" ? stored : "added");
    }
    return orderMethods.get(version);
  }

  function syncRuleOptions(form) {
    if (!forms.has(form)) return;
    syncModeRules(form);
    if (form === startForm) {
      const teamsAllowed = selectedMode()?.teams !== false;
      teamMode.closest(".team-toggle").hidden = !teamsAllowed;
      if (!teamsAllowed) teamMode.checked = false;
    }
  }

  function writeRules(form, savedRules) {
    const rules = currentRuleOptions(savedRules);
    const groups = forms.get(form);
    if (!groups) return writeLegacyRules(form, rules, syncSegments);
    const version = groups.has(rules.rules_version) ? rules.rules_version : defaultMode;
    field(form, "rules_version").value = version;
    for (const { spec, input } of groups.get(version).controls) {
      input.value = spec.none_label && rules[spec.name] === null ? "" : rules[spec.name] ?? spec.default;
      syncSegments(input);
    }
    syncRuleOptions(form);
  }

  function loadModes() {
    if (defaultMode) return Promise.resolve(true);
    if (modesRequest) return modesRequest;
    modesRequest = api("GET", "/api/modes").then(({ code, data }) => {
      if (code !== 200 || !Array.isArray(data?.modes)) return false;
      catalog = new Map(data.modes.map((mode) => [mode.rules_version, mode]));
      legacyCatalog = new Map((data.legacy_modes ?? []).map((mode) => [mode.rules_version, mode]));
      if (!catalog.has(data.default)) return false;
      defaultMode = data.default;
      const modes = [...catalog.values()];
      buildModeRules(startForm, "start", $("start-rules"), modes, defaultMode, el);
      buildModeRules(editForm, "profile", $("profile-rules"), modes, defaultMode, el);
      syncRuleOptions(startForm);
      refreshChoices();
      return true;
    }).catch(() => false).finally(() => { modesRequest = null; });
    return modesRequest;
  }

  function loadCatalog() {
    if (catalogRequest) return catalogRequest;
    catalogRequest = api("GET", "/api/profiles?include_archived=true").then((result) => {
      if (result.code !== 200) return false;
      profiles = new Map(result.data.profiles.map((row) => [row.profile_id, row]));
      icons = new Map(result.data.avatars.map((row) => [row.key, row]));
      return true;
    }).catch(() => false).finally(() => { catalogRequest = null; });
    return catalogRequest;
  }

  function syncChoices() {
    if (teamMode.checked && !teamChoice(1).value) showTeamChoices();
    if (teamMode.checked && slotCount < TEAM_SLOTS) return setSlotCount(TEAM_SLOTS);
    const limit = slotLimit();
    let hiddenPlayers = 0;
    for (const i of allSlots()) {
      const hidden = i > limit;
      guest(i).hidden = Boolean(choice(i).value);
      $(`team-choice-${i}`).hidden = !teamMode.checked;
      if (i > FIXED_SLOTS) {
        const row = $(`player-choice-${i}`);
        row.hidden = hidden;
        guest(i).disabled = choice(i).disabled = teamChoice(i).disabled = hidden;
        const remove = $(`remove-player-${i}`);
        remove.hidden = teamMode.checked;
        remove.disabled = hidden;
        if (hidden && selectedPlace(i)) hiddenPlayers += 1;
      }
    }
    const minimum = selectedMode()?.minimum_players ?? 1;
    const maximum = Number.isInteger(selectedMode()?.max_players) ? selectedMode().max_players : FIXED_SLOTS;
    $("lineup-legend").textContent = teamMode.checked ? "2–4 Teams mit je 1–2 Spielern"
      : `Spieler (${minimum === maximum ? minimum : `${minimum} bis ${maximum}`})`;
    const reason = teamMode.checked ? "Teams erlauben" : limit < maximum
      ? "Partien mit Bot oder Ghost erlauben" : "Dieser Modus erlaubt";
    show($("lineup-hidden"), hiddenPlayers ? `${hiddenPlayers} Spieler ausgeblendet – ${reason} höchstens ${limit} Spieler.` : "");
    $("lineup-add").hidden = teamMode.checked;
    $("add-player").disabled = startBusy || slotCount >= limit;
    const preferred = availableSlots().some((i) => profiles.get(choice(i).value)?.archived === false);
    $("start-play").disabled = startBusy;
    $("start-last").disabled = startBusy;
    $("start-preferred").hidden = !preferred;
    $("start-preferred").disabled = startBusy || !preferred;
    syncOrderChoices();
  }

  function showTeamChoices(teams = [], players = []) {
    const usedNames = new Set(teams.map((team) => team.name));
    teamNames = TEAM_KEYS.map((key, index) => {
      if (teams[index]) return teams[index].name;
      let name = `Team ${key}`;
      while (usedNames.has(name)) name += "*";
      usedNames.add(name);
      return name;
    });
    for (const [index, slot] of allSlots().entries()) {
      const select = teamChoice(slot);
      const membership = teams.findIndex((team) => team.players.includes(players[index]));
      select.replaceChildren(...TEAM_KEYS.map((key, i) => option(el, key, teamNames[i])));
      select.value = TEAM_KEYS[membership] ?? DEFAULT_TEAMS[index % DEFAULT_TEAMS.length];
      syncSegments(select, true);
    }
  }

  // Teamauswahl für neu angelegte Plätze nachtragen, ohne bestehende Zuordnungen zu ändern.
  function showTeamSelects() {
    for (const [index, slot] of allSlots().entries()) {
      const select = teamChoice(slot);
      if (select.options.length) continue;
      select.replaceChildren(...TEAM_KEYS.map((key, i) => option(el, key, teamNames[i])));
      select.value = DEFAULT_TEAMS[index % DEFAULT_TEAMS.length];
      syncSegments(select, true);
    }
  }

  function selectedTeams(places) {
    return TEAM_KEYS.map((key, i) => ({
      name: teamNames[i], players: places.filter(({ slot }) => teamChoice(slot).value === key).map(({ slot }) => slot),
    })).filter((team) => team.players.length);
  }

  function showSlotError(slot, message = "") {
    const profileSelected = Boolean(choice(slot).value);
    choice(slot).setAttribute("aria-invalid", String(Boolean(message) && profileSelected));
    guest(slot).setAttribute("aria-invalid", String(Boolean(message) && !profileSelected));
    show($(`profile-error-${slot}`), message);
  }

  function refreshChoices(values = allSlots().map((i) => choice(i).value)) {
    const botsAllowed = selectedMode()?.bots !== false;
    const ghostsAllowed = field(startForm, "rules_version").value === "x01-v1";
    const active = [...profiles.values()].filter((row) => !row.archived)
      .sort((a, b) => a.name.localeCompare(b.name, "de"));
    const activeIds = new Set(active.map((row) => row.profile_id));
    for (const [index, i] of allSlots().entries()) {
      const select = choice(i);
      const value = values[index];
      const options = [option(el, "", "Gast"), ...active.map((row) => option(el, row.profile_id, row.name))];
      if (value && !isBot(value) && !isGhost(value) && !activeIds.has(value)) {
        const name = profiles.get(value)?.name;
        options.push(option(el, value, name ? `${name} (archiviert)` : "Gewähltes Profil"));
      }
      if (botsAllowed) {
        const bots = el("optgroup");
        bots.disabled = i > BOT_SLOTS;
        bots.label = bots.disabled ? "Bot und Ghost auf Platz 1 bis 4 verfügbar" : "Bot hinzufügen";
        const botOptions = BOT_LEVELS.map((level) => option(el, `bot:${level}`, `Bot ${level}`));
        if (ghostsAllowed) {
          botOptions.push(...active.map((row) => option(el, `ghost:${row.profile_id}`, `Ghost von ${row.name}`)));
          if (isGhost(value) && !activeIds.has(value.slice(6))) {
            const name = profiles.get(value.slice(6))?.name;
            botOptions.push(option(el, value, name ? `Ghost von ${name} (archiviert)` : "Ghost-Profil nicht verfügbar"));
          }
        }
        bots.replaceChildren(...botOptions);
        options.push(bots);
      }
      select.replaceChildren(...options);
      select.value = (!botsAllowed && isBot(value)) || (!ghostsAllowed && isGhost(value)) ? "" : value;
    }
    syncChoices();
  }

  function showEditProfile() {
    const row = profiles.get(editor.value);
    editForm.reset();
    if (row) {
      field(editForm, "name").value = row.name;
      field(editForm, "avatar").value = row.avatar;
      writeRules(editForm, row.prefs);
    }
    syncRuleOptions(editForm);
    $("profile-stats-open").hidden = !row;
    $("profile-archive").hidden = !row;
    $("profile-archive").classList.toggle("danger", Boolean(row && !row.archived));
    $("profile-archive").textContent = row?.archived ? "Reaktivieren" : "Archivieren";
  }

  function refreshEditor(id) {
    editor.replaceChildren(option(el, "", "Neues Profil"), ...[...profiles.values()].map((row) =>
      option(el, row.profile_id, row.archived ? `${row.name} (archiviert)` : row.name)));
    field(editForm, "avatar").replaceChildren(...[...icons.values()].map((row) =>
      option(el, row.key, `${row.icon} ${row.label}`)));
    editor.value = profiles.has(id) ? id : "";
    showEditProfile();
  }

  function setEditBusy(value) {
    editBusy = value;
    editor.disabled = value;
    $("profile-stats-open").disabled = value;
    $("profile-fields").disabled = value || !icons.size;
  }

  async function openEditor() {
    editNotice("");
    $("profiles-dialog").showModal();
    if (editBusy) return;
    setEditBusy(true);
    if (await loadCatalog()) {
      refreshChoices();
      refreshEditor("");
    } else {
      editNotice("Profile konnten nicht geladen werden.");
    }
    setEditBusy(false);
  }

  async function saveProfile(changes) {
    if (editBusy) return;
    const id = editor.value;
    setEditBusy(true);
    editNotice("");
    try {
      const path = id ? `/api/profiles/${encodeURIComponent(id)}` : "/api/profiles";
      const result = await api(id ? "PATCH" : "POST", path, changes);
      if (result.code === 200 || result.code === 201) {
        const row = result.data;
        profiles.set(row.profile_id, row);
        refreshChoices();
        refreshEditor(row.profile_id);
        editNotice(row.archived ? "Profil ist archiviert." : "Profil gespeichert.");
      } else {
        editNotice(PROFILE_MESSAGES[result.data?.detail] || "Profil konnte nicht gespeichert werden. Bitte prüfe die Eingaben.");
      }
    } catch {
      editNotice("Keine Verbindung zum Server.");
    } finally {
      setEditBusy(false);
    }
  }

  function selectedPlace(slot) {
    const id = choice(slot).value;
    if (isBot(id)) return { slot, bot_level: Number(id.slice(4)) };
    if (isGhost(id)) return { slot, ghost_profile_id: id.slice(6) };
    if (id) return { slot, profile_id: id };
    const name = savedGuests.get(slot) ?? guest(slot).value;
    return name || savedGuests.has(slot) ? { slot, guest_name: name } : null;
  }

  function selectedLineup() {
    const places = availableSlots().map(selectedPlace).filter(Boolean);
    return { places, teams: teamMode.checked ? selectedTeams(places) : undefined };
  }

  function validTeamLineup(teams) {
    return teams.length >= 2 && teams.every((team) => team.players.length <= 2);
  }

  function orderEntries(lineup) {
    return new Map(lineup.teams
      ? lineup.teams.map(({ name }) => [name, name])
      : lineup.places.map(({ slot, guest_name, profile_id, bot_level, ghost_profile_id }) => [
        slot, guest_name?.trim() || profiles.get(profile_id)?.name
          || (bot_level ? `Bot ${bot_level} (Platz ${slot})`
            : ghost_profile_id ? `Ghost von ${profiles.get(ghost_profile_id)?.name ?? "Profil"} (Platz ${slot})`
              : `Spieler ${slot}`),
      ]));
  }

  function syncHandicap(lineup) {
    const details = $("start-handicap");
    const current = orderMode() === "x01-v1" ? orderEntries(lineup) : new Map();
    details.hidden = !current.size;
    const values = lineup.teams ? teamHandicap : handicap;
    const common = current.size ? readRules(startForm).start_score : null;
    $("start-handicap-fields").replaceChildren(...Array.from(current, ([key, name]) => {
      const label = el("label");
      const input = el("input");
      input.type = "number";
      input.inputMode = "numeric";
      input.min = START_SCORE_MIN;
      input.max = START_SCORE_MAX;
      input.step = 1;
      input.setAttribute("data-handicap-slot", key);
      input.value = values.get(key) ?? "";
      input.placeholder = common ?? "501";
      input.addEventListener("input", () => values.set(key, input.validity.badInput ? "?" : input.value));
      label.replaceChildren(el("span", "", name), input);
      return label;
    }));
  }

  function syncOrderChoices() {
    const method = orderMethod();
    orderChoice.value = method;
    syncSegments(orderChoice);
    const lineup = selectedLineup();
    syncHandicap(lineup);
    if (bullOff && bullOff.lineup !== JSON.stringify(lineup)) bullOff = null;
    show($("bull-off-summary"), method === "bull" && bullOff ? bullOff.summary : "");
    orderList.hidden = method !== "manual";
    if (orderList.hidden) return;
    const entries = orderEntries(lineup);
    manualOrder = syncOrder(manualOrder, [...entries.keys()]);
    renderManualOrder(entries);
  }

  function renderManualOrder(entries) {
    orderList.replaceChildren(...manualOrder.map((id, index) => {
      const name = entries.get(id);
      const row = el("li");
      const handle = el("span", "order-handle", "⠿");
      handle.setAttribute("aria-hidden", "true");
      row.append(handle, el("span", "order-name", name));
      for (const [step, symbol, direction] of [[-1, "↑", "oben"], [1, "↓", "unten"]]) {
        const button = el("button", "", symbol);
        button.type = "button";
        button.disabled = startBusy || index + step < 0 || index + step >= manualOrder.length;
        button.setAttribute("aria-label", `${name} nach ${direction}`);
        button.addEventListener("click", () => {
          const target = index + step;
          manualOrder = moveEntry(manualOrder, id, manualOrder[target]);
          renderManualOrder(entries);
          const buttons = [...orderList.children[target].querySelectorAll("button")];
          (buttons.find((item) => item.textContent === symbol && !item.disabled)
            ?? buttons.find((item) => !item.disabled))?.focus();
        });
        row.append(button);
      }
      let target;
      function rowAt(event) {
        const hit = document.elementFromPoint(event.clientX, event.clientY)?.closest("li");
        return hit?.parentElement === orderList ? hit : null;
      }
      handle.addEventListener("pointerdown", (event) => {
        if (startBusy || !event.isPrimary || event.button !== 0 || entries.size < 2) return;
        handle.setPointerCapture(event.pointerId);
        row.classList.add("order-dragging");
      });
      handle.addEventListener("pointermove", (event) => {
        if (!handle.hasPointerCapture(event.pointerId)) return;
        target?.classList.remove("order-target");
        target = rowAt(event);
        if (target !== row) target?.classList.add("order-target");
      });
      handle.addEventListener("pointerup", (event) => {
        if (!handle.hasPointerCapture(event.pointerId)) return;
        const drop = Array.from(orderList.children).indexOf(rowAt(event));
        const reordered = moveEntry(manualOrder, id, manualOrder[drop]);
        if (reordered === manualOrder) return;
        manualOrder = reordered;
        renderManualOrder(entries);
      });
      handle.addEventListener("lostpointercapture", () => {
        row.classList.remove("order-dragging");
        target?.classList.remove("order-target");
        target = null;
      });
      return row;
    }));
  }

  async function beginBullOff(lineup) {
    const participants = orderEntries(lineup);
    const order = await new Promise((resolve) => {
      $("bull-off-dialog").onclose = () => resolve(null);
      openBullOff({ $, el, participants, onApply: resolve, onCamera: () => resolve(CAMERA_BULL_OFF) });
    });
    if (!order || order === CAMERA_BULL_OFF) return order;
    const names = order.map((id) => participants.get(id)).join(" → ");
    bullOff = { order, lineup: JSON.stringify(lineup), summary: `Startreihenfolge · ${names}` };
    return order;
  }

  function applyLast(config) {
    const savedProfiles = config.profiles || {};
    const savedBots = config.bots || {};
    const places = config.players.map((name, index) => {
      const id = Object.hasOwn(savedProfiles, name) ? savedProfiles[name] : null;
      const slot = index + 1;
      if (Object.hasOwn(savedBots, name)) {
        const bot = savedBots[name];
        return bot.profile_id ? { slot, ghost_profile_id: bot.profile_id, ghost_legs: bot.limit }
          : { slot, bot_level: bot.level };
      }
      return id ? { slot, profile_id: id } : { slot, guest_name: name };
    });
    teamMode.checked = Boolean(config.teams);
    setSlotCount(config.teams ? TEAM_SLOTS : places.length);
    showTeamChoices(config.teams, config.players);
    savedGuests.clear();
    for (const [index, slot] of allSlots().entries()) {
      const name = places[index]?.guest_name;
      guest(slot).value = name ?? "";
      if (name !== undefined) savedGuests.set(slot, name);
    }
    writeRules(startForm, config);
    syncRuleOptions(startForm);
    refreshChoices(allSlots().map((_, index) => {
      const place = places[index];
      if (place?.ghost_profile_id) return `ghost:${place.ghost_profile_id}`;
      return place?.bot_level ? `bot:${place.bot_level}` : place?.profile_id ?? "";
    }));
    const teams = config.teams?.map(({ name, players }) => ({
      name, players: players.map((player) => config.players.indexOf(player) + 1),
    }));
    restoreHandicap(places, teams, config.start_scores);
    syncHandicap({ places, teams });
    return { places, teams };
  }

  function confirmReplacement(matches) {
    const dialog = $("replace-confirm");
    const scores = matches.map(({ players, scores }) => players.map((name) => `${name} ${scores[name]}`).join(", "));
    $("replace-warning").textContent = scores.length === 1
      ? `Es läuft noch ein Spiel (${scores[0]}). Wirklich ein neues starten? Das alte wird beendet.`
      : `Es laufen noch Spiele (${scores.join(" · ")}). Wirklich ein neues starten? Die alten werden beendet.`;
    dialog.returnValue = "";
    return new Promise((resolve) => {
      dialog.onclose = () => resolve(dialog.returnValue === "yes");
      dialog.showModal();
    });
  }

  async function createWithReplacement(body) {
    let result = await api("POST", "/api/matches", body);
    while (result.code === 409 && result.data?.detail === "match_in_progress") {
      const matches = result.data.matches;
      if (!await confirmReplacement(matches)) return null;
      result = await api("POST", "/api/matches", { ...body, replace_match_ids: matches.map((m) => m.match_id) });
    }
    return result;
  }

  function rememberCameraSetup(setup) {
    pendingCameraSetup = setup;
    try { localStorage.setItem(CAMERA_SETUP_KEY, JSON.stringify(setup)); } catch {}
  }

  function cameraSetup(matchId) {
    let setup = pendingCameraSetup;
    if (!setup) {
      try { setup = JSON.parse(localStorage.getItem(CAMERA_SETUP_KEY)); } catch {}
    }
    return setup?.matchId === matchId ? setup : null;
  }

  function cameraMatchBody(body) {
    const labels = orderEntries({ places: body.lineup });
    const lineup = body.lineup.map((place) => place.bot_level || place.ghost_profile_id
      ? { slot: place.slot, guest_name: labels.get(place.slot) } : place);
    return { rules_version: "bull-off-v1", lineup, ...(body.teams ? { teams: body.teams } : {}) };
  }

  async function applyCameraBullOff(state) {
    const setup = cameraSetup(state.match_id);
    const order = state.presentation.bull_off.order;
    if (!setup || !order.length) return "Die Spielaufstellung ist hier nicht verfügbar.";
    const { body, targetId } = setup;
    const path = `/api/matches/${encodeURIComponent(state.match_id)}/config`;
    const config = await api("GET", path);
    if (config.code !== 200) return "Die Aufstellung des Ausbullens konnte nicht geladen werden.";
    const slots = body.lineup.map(({ slot }) => slot);
    const names = new Map(config.data.players.map((name, index) => [name, slots[index]]));
    const ordered = orderBullOffLineup({ places: body.lineup, teams: body.teams },
      body.teams ? order : order.map((name) => names.get(name)));
    const originalKeys = handicapKeys(body.lineup, body.teams);
    const scores = body.start_scores && handicapKeys(ordered.places, ordered.teams).map((key) =>
      body.start_scores[originalKeys.indexOf(key)]);
    const result = await createWithReplacement({
      ...body, match_id: targetId,
      ...(scores ? { start_scores: scores } : {}),
      lineup: body.teams ? ordered.places : ordered.places.map((place, index) => ({ ...place, slot: slots[index] })),
      ...(ordered.teams ? { teams: ordered.teams } : {}),
      bull_off_result: { match_id: state.match_id, revision: state.revision },
    });
    if (!result) return "";
    if (result.code === 201 || (result.code === 409 && result.data?.detail === "match_exists")) {
      rememberCameraSetup(null);
      enterMatch(targetId, result.code === 201 ? result.data : null);
      return "";
    }
    if (result.data?.detail === "bull_off_result_changed") return "Das Ausbullen hat sich geändert. Bitte Ergebnis erneut prüfen.";
    return result.data?.message || "Spiel konnte nicht gestartet werden. Bitte prüfe die Aufstellung.";
  }

  async function restoreCameraSetup(matchId) {
    const setup = cameraSetup(matchId);
    if (!setup) return;
    rememberCameraSetup(null);
    await Promise.all([loadModes(), loadCatalog()]);
    const { lineup, teams } = setup.body;
    restoreHandicap(lineup, teams, setup.body.start_scores);
    const players = new Map(lineup.map((place) => [place.slot, place]));
    savedGuests.clear();
    teamMode.checked = Boolean(teams);
    setSlotCount(teams ? TEAM_SLOTS : Math.max(...players.keys()));
    for (const slot of allSlots()) guest(slot).value = players.get(slot)?.guest_name ?? "";
    showTeamChoices(teams, allSlots());
    writeRules(startForm, setup.formRules);
    orderMethods.set(orderMode(), "bull");
    refreshChoices(allSlots().map((slot) => {
      const place = players.get(slot);
      if (place?.ghost_profile_id) return `ghost:${place.ghost_profile_id}`;
      return place?.bot_level ? `bot:${place.bot_level}` : place?.profile_id ?? "";
    }));
  }

  async function start(mode) {
    if (startBusy) return;
    startBusy = true;
    $("overview-last").disabled = true;
    syncChoices();
    startNotice("");
    for (const slot of allSlots()) showSlotError(slot);
    let cancelled = false;
    try {
      let rules = mode === "preferred" ? {} : readRules(startForm);
      let { places, teams } = selectedLineup();
      let lineup = places;
      if (mode === "last") {
        const result = await api("GET", "/api/match-setup/last");
        if (result.code === 404) return startNotice("Es gibt noch kein früheres Spiel.");
        if (result.code !== 200) return startNotice("Letzte Spielkonfiguration konnte nicht geladen werden.");
        ({ places, teams } = applyLast(result.data));
        lineup = places;
        rules = readRules(startForm);
      }
      if (rules.rules_version === "x01-v1" && rules.start_score === null) return startNotice(START_SCORE_ERROR);
      const method = mode === "last" ? "added" : orderMethod();
      let order;
      if (method === "manual") order = manualOrder;
      if (method === "bull") {
        const minimum = mode === "form" ? (modeFor(rules.rules_version)?.minimum_players ?? 1) : 1;
        if (places.length < minimum) return startNotice(`Bitte mindestens ${minimum} Spieler wählen.`);
        if (teams && !validTeamLineup(teams)) {
          return startNotice("Bitte 2–4 Teams mit je 1–2 Spielern bilden.");
        }
        const emptyGuests = places.filter(({ guest_name }) => guest_name?.trim() === "");
        if (emptyGuests.length) {
          for (const { slot } of emptyGuests) showSlotError(slot, "Gastname fehlt – bitte eingeben");
          return;
        }
        const selected = { places, teams };
        order = bullOff?.lineup === JSON.stringify(selected) ? bullOff.order : await beginBullOff(selected);
        if (!order) {
          cancelled = true;
          return;
        }
      }
      if (order && order !== CAMERA_BULL_OFF) {
        const slots = places.map(({ slot }) => slot);
        ({ places, teams } = orderBullOffLineup({ places, teams }, order));
        // Die API sortiert Einzelspieler nach Platznummer. Die Formularplätze bleiben für Fehlermeldungen erhalten.
        lineup = teams ? places : places.map((place, index) => ({ ...place, slot: slots[index] }));
      }
      const preferred = mode === "preferred"
        ? places.map((place) => profiles.get(place.profile_id)).find(Boolean) : null;
      const preferredMode = preferred ? modeFor(preferred.prefs.rules_version) : null;
      const minimum = (preferredMode ?? modeFor(rules.rules_version))?.minimum_players;
      if (minimum && places.length < minimum) {
        return startNotice(`Bitte mindestens ${minimum} Spieler wählen.`);
      }
      if (preferredMode?.bots === false && places.some((place) => place.bot_level || place.ghost_profile_id)) {
        return startNotice(`${preferredMode.name} unterstützt keine Bots. Bitte wähle Gäste oder Profile.`);
      }
      if (preferredMode?.teams === false && teams) {
        return startNotice(`${preferredMode.name} unterstützt keine Teams.`);
      }
      if (teams && !validTeamLineup(teams)) {
        return startNotice("Bitte 2–4 Teams mit je 1–2 Spielern bilden.");
      }
      const body = {
        ...rules, lineup, use_profile_prefs: mode === "preferred",
        ...(teams ? { teams } : {}),
      };
      if (rules.rules_version === "x01-v1") {
        const values = teams ? teamHandicap : handicap;
        try {
          const scores = startScoreOverrides(handicapKeys(places, teams).map((key) => values.get(key)), rules.start_score);
          if (scores) body.start_scores = scores;
        } catch {
          return startNotice(START_SCORE_ERROR);
        }
      }
      const camera = order === CAMERA_BULL_OFF;
      const result = await createWithReplacement(camera ? cameraMatchBody(body) : body);
      if (!result) {
        cancelled = true;
        return;
      }
      if (result.code === 201) {
        if (camera) {
          rememberCameraSetup({ matchId: result.data.match_id, targetId: uuid(), body, formRules: readRules(startForm) });
        }
        enterMatch(result.data.match_id, result.data);
      } else if (result.code === 409 && result.data?.detail === "calibration_in_progress") {
        startNotice(result.data.message);
      } else if (result.code === 409 && result.data?.detail === "match_status_unknown") {
        const ids = result.data.matches.map((match) => match.match_id).join(", ");
        startNotice(`Spielstatus unklar (${ids}). Der Start eines neuen Spiels ist gesperrt.`);
      } else if (result.code === 422 && result.data?.detail === "ghost_no_matching_leg") {
        startNotice(result.data.message);
      } else if (result.code === 503) {
        startNotice("Spiel nicht gespeichert. Bitte erneut versuchen.");
      } else {
        const { detail, slot, reason } = result.data || {};
        const message = PROFILE_SLOT_ERRORS[reason];
        const submitted = places[lineup.findIndex((place) => place.slot === slot)];
        if (result.code === 409 && detail === "profile_unavailable" && submitted && message) {
          const value = submitted.ghost_profile_id ? `ghost:${submitted.ghost_profile_id}` : submitted.profile_id;
          if (value === choice(submitted.slot).value) showSlotError(submitted.slot, message);
          else startNotice(message);
        } else if (result.code === 422 && detail === "empty_guest_name" && submitted) {
          if (selectedPlace(submitted.slot)?.guest_name === submitted.guest_name) {
            showSlotError(submitted.slot, "Gastname fehlt – bitte eingeben");
          }
        } else if (result.code === 422 && detail === "duplicate_players") {
          startNotice("Spielernamen müssen verschieden sein.");
        } else {
          startNotice(places.length ? "Spiel konnte nicht angelegt werden. Bitte prüfe die Eingaben."
            : "Mindestens ein Spielername nötig.");
        }
      }
    } catch {
      startNotice("Keine Verbindung zum Server.");
    } finally {
      startBusy = false;
      $("overview-last").disabled = false;
      syncChoices();
      if (cancelled) {
        const buttons = { form: "start-play", preferred: "start-preferred", last: "start-last" };
        ($("overview").hidden ? $(buttons[mode]) : $("overview-last")).focus();
      }
    }
  }

  function setup() {
    startForm.addEventListener("submit", (event) => { event.preventDefault(); return start("form"); });
    orderChoice.addEventListener("change", () => {
      const version = orderMode();
      orderMethods.set(version, orderChoice.value);
      writeSetup(orderKey(version), serverStartId, orderChoice.value);
      syncOrderChoices();
    });
    syncSegments(orderChoice);
    startForm.addEventListener("change", (event) => {
      if (event.target === field(startForm, "rules_version")) {
        syncRuleOptions(startForm);
        refreshChoices();
        startNotice("");
      }
      if (event.target === teamMode || allSlots().some((i) => event.target === teamChoice(i))) {
        startNotice("");
        syncChoices();
      }
      const slot = allSlots().find((i) => event.target === choice(i));
      if (slot) {
        savedGuests.delete(slot);
        handicap.delete(slot);
        showSlotError(slot);
        startNotice("");
        syncChoices();
      }
    });
    startForm.addEventListener("input", (event) => {
      if (event.target.name === "start_score") {
        for (const input of $("start-handicap-fields").querySelectorAll("input")) input.placeholder = event.target.value;
      }
      const slot = allSlots().find((i) => event.target === guest(i));
      if (slot) {
        savedGuests.delete(slot);
        showSlotError(slot);
        syncOrderChoices();
      }
    });
    $("add-player").addEventListener("click", () => {
      if (slotCount >= slotLimit()) return;
      setSlotCount(slotCount + 1);
      guest(slotCount).hidden = false;
      guest(slotCount).focus();
    });
    startForm.addEventListener("click", (event) => {
      const slot = Number(event.target.closest?.("[data-remove-player]")?.dataset.removePlayer);
      if (slot > FIXED_SLOTS && availableSlots().includes(slot)) {
        removeSlot(slot);
        startNotice("");
      }
    });
    $("start-last").addEventListener("click", () => start("last"));
    $("overview-last").addEventListener("click", async () => {
      await start("last");
      if (!$("overview").hidden && allSlots().some((slot) => !$("profile-error-" + slot).hidden)) {
        $("new-game").click();
      }
    });
    $("start-preferred").addEventListener("click", () => start("preferred"));
    $("profiles-open").addEventListener("click", openEditor);
    $("profiles-close").addEventListener("click", () => $("profiles-dialog").close());
    $("profile-stats-open").addEventListener("click", () => {
      const row = profiles.get(editor.value);
      if (row) statistics.open(row);
    });
    editor.addEventListener("change", () => { editNotice(""); showEditProfile(); });
    editForm.addEventListener("change", (event) => {
      if (event.target.name === "rules_version") syncRuleOptions(editForm);
    });
    editForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const name = field(editForm, "name").value.trim();
      if (!name || [...name].length > 24) return editNotice("Der Profilname muss 1 bis 24 Zeichen lang sein.");
      const prefs = readRules(editForm);
      if (prefs.rules_version === defaultMode && !profiles.get(editor.value)?.prefs.rules_version) delete prefs.rules_version;
      return saveProfile({ name, avatar: field(editForm, "avatar").value, prefs });
    });
    $("profile-archive").addEventListener("click", () => {
      const row = profiles.get(editor.value);
      if (row) return saveProfile({ archived: !row.archived });
    });
  }

  async function refreshStart() {
    const [loaded, setup] = await Promise.all([
      loadCatalog(),
      api("GET", "/api/match-setup").catch(() => null),
    ]);
    if (setup?.code === 200 && serverStartId !== setup.data.server_start_id) {
      const restarted = serverStartId !== null;
      serverStartId = setup.data.server_start_id;
      orderMethods.clear();
      if (restarted) {
        startForm.reset();
        manualOrder = [];
        bullOff = null;
        applyLast({ players: [], rules_version: defaultMode });
      }
    }
    const config = setup?.code === 200 ? setup.data.last_config : null;
    $("last-setup").hidden = !config;
    $("start-play").classList.toggle("primary", !config);
    const mode = config && modeFor(config.rules_version);
    const parts = mode?.summary.map((name) => {
      const spec = mode.fields.find((field) => field.name === name);
      if (spec.none_label && config[name] === null) return spec.none_label;
      const value = config[name] ?? spec.default;
      if (name === "start_score") return config.start_scores ? "Handicap" : String(value);
      return spec.choices?.find((choice) => choice.value === value)?.label ?? `${value} ${spec.label}`;
    });
    if (mode?.show_name_in_summary) parts.unshift(modeLabel(mode));
    const rules = parts?.join(" · ") ?? (config && legacySummary(config));
    $("last-setup-summary").textContent = config ? `${config.players.join(", ")} · ${rules}` : "";
    $("overview-last").hidden = !config;
    $("new-game").classList.toggle("primary", !config);
    show($("overview-last-summary"), $("last-setup-summary").textContent);
    if (loaded) refreshChoices();
    $("profiles-open").disabled = false;
    $("overview-profiles").disabled = false;
  }

  async function refreshCardAvatars() {
    if (!await loadCatalog()) return false;
    for (const node of document.querySelectorAll("#players [data-profile-id]")) {
      node.textContent = avatar(node.dataset.profileId);
    }
    return true;
  }

  return { setup, loadModes, modeFor, modes: () => [...catalog.values()], refreshStart, refreshCardAvatars, avatar,
    cameraSetup, applyCameraBullOff, restoreCameraSetup };
}
