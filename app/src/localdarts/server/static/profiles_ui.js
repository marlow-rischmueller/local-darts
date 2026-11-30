import { COUNT_UP, OUT_RULES } from "./logic.js";

const SLOTS = [1, 2, 3, 4, 5, 6, 7, 8];
const TEAM_KEYS = ["A", "B", "C", "D"];
const DEFAULT_TEAMS = ["A", "B", "A", "B", "C", "D", "C", "D"];
const RULE_FIELDS = ["start_score", "in_rule", "out_rule", "legs_to_win_set", "sets_to_win_match"];
const NUMERIC_FIELDS = new Set(["start_score", "legs_to_win_set", "sets_to_win_match"]);
const X01 = "x01-v1";
const DEFAULT_ROUNDS = 8;
const BOT_LEVELS = [20, 30, 40, 50, 60, 70, 80, 90, 100];
const isBot = (value) => value.startsWith("bot:");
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
  if (field(form, "rules_version").value === COUNT_UP) {
    return { rules_version: COUNT_UP, rounds: Number(field(form, "rounds").value) };
  }
  return Object.fromEntries(RULE_FIELDS.map((name) => {
    const value = field(form, name).value;
    return [name, NUMERIC_FIELDS.has(name) ? Number(value) : value];
  }));
}

function writeRules(form, rules) {
  for (const name of RULE_FIELDS) field(form, name).value = rules[name];
  field(form, "rules_version").value = rules.rules_version ?? X01;
  field(form, "rounds").value = rules.rounds ?? DEFAULT_ROUNDS;
}

export function createProfileUI({ $, api, el, show, enterMatch }) {
  const startForm = $("new");
  const teamMode = $("team-mode");
  const editForm = $("profile-form");
  const editor = $("profile-edit");
  let profiles = new Map();
  let icons = new Map();
  let catalogRequest = null;
  let startBusy = false;
  let editBusy = false;
  let teamNames = TEAM_KEYS.map((key) => `Team ${key}`);
  // Unverändert übernommene Gastplätze behalten den gespeicherten Namen, auch wenn er leer ist.
  const savedGuests = new Map();

  const choice = (i) => field(startForm, `profile${i}`);
  const guest = (i) => field(startForm, `p${i}`);
  const teamChoice = (i) => field(startForm, `team${i}`);
  const availableSlots = () => teamMode.checked ? SLOTS : SLOTS.slice(0, 4);
  const editNotice = (message) => show($("profiles-msg"), message);
  const startNotice = (message) => show($("start-msg"), message);
  const avatar = (id) => icons.get(profiles.get(id)?.avatar)?.icon || "";

  function syncRuleOptions(form) {
    const mode = field(form, "rules_version");
    const countUp = mode.value === COUNT_UP;
    const prefix = form === startForm ? "start" : "profile";
    syncSegments(mode);
    $(`${prefix}-x01-options`).hidden = countUp;
    $(`${prefix}-count-up-options`).hidden = !countUp;
    for (const name of RULE_FIELDS) {
      const input = field(form, name);
      input.disabled = countUp;
      syncSegments(input);
    }
    field(form, "rounds").disabled = !countUp;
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

  function option(value, label) {
    const row = el("option", "", label);
    row.value = value;
    return row;
  }

  function syncChoices() {
    if (teamMode.checked && !teamChoice(1).value) showTeamChoices();
    for (const i of SLOTS) {
      guest(i).hidden = Boolean(choice(i).value);
      $(`team-choice-${i}`).hidden = !teamMode.checked;
      if (i > 4) $(`player-choice-${i}`).hidden = !teamMode.checked;
    }
    $("lineup-legend").textContent = teamMode.checked ? "2–4 Teams mit je 1–2 Spielern" : "Spieler (1 bis 4)";
    const preferred = availableSlots().some((i) => profiles.get(choice(i).value)?.archived === false);
    $("start-play").disabled = startBusy;
    $("start-last").disabled = startBusy;
    $("start-preferred").hidden = !preferred;
    $("start-preferred").disabled = startBusy || !preferred;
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
    for (const [index, slot] of SLOTS.entries()) {
      const select = teamChoice(slot);
      const membership = teams.findIndex((team) => team.players.includes(players[index]));
      select.replaceChildren(...TEAM_KEYS.map((key, i) => option(key, teamNames[i])));
      select.value = TEAM_KEYS[membership] ?? DEFAULT_TEAMS[index];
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

  function refreshChoices(values = SLOTS.map((i) => choice(i).value)) {
    const botsAllowed = field(startForm, "rules_version").value !== COUNT_UP;
    const active = [...profiles.values()].filter((row) => !row.archived)
      .sort((a, b) => a.name.localeCompare(b.name, "de"));
    const activeIds = new Set(active.map((row) => row.profile_id));
    for (const [index, i] of SLOTS.entries()) {
      const select = choice(i);
      const value = values[index];
      const options = [option("", "Gast"), ...active.map((row) => option(row.profile_id, row.name))];
      if (value && !isBot(value) && !activeIds.has(value)) {
        const name = profiles.get(value)?.name;
        options.push(option(value, name ? `${name} (archiviert)` : "Gewähltes Profil"));
      }
      if (botsAllowed) {
        const bots = el("optgroup");
        bots.label = "Bot hinzufügen";
        bots.replaceChildren(...BOT_LEVELS.map((level) => option(`bot:${level}`, `Bot ${level}`)));
        options.push(bots);
      }
      select.replaceChildren(...options);
      select.value = !botsAllowed && isBot(value) ? "" : value;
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
    $("profile-archive").hidden = !row;
    $("profile-archive").classList.toggle("danger", Boolean(row && !row.archived));
    $("profile-archive").textContent = row?.archived ? "Reaktivieren" : "Archivieren";
  }

  function refreshEditor(id) {
    editor.replaceChildren(option("", "Neues Profil"), ...[...profiles.values()].map((row) =>
      option(row.profile_id, row.archived ? `${row.name} (archiviert)` : row.name)));
    field(editForm, "avatar").replaceChildren(...[...icons.values()].map((row) =>
      option(row.key, `${row.icon} ${row.label}`)));
    editor.value = profiles.has(id) ? id : "";
    showEditProfile();
  }

  function setEditBusy(value) {
    editBusy = value;
    editor.disabled = value;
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
    if (id) return { slot, profile_id: id };
    const name = savedGuests.get(slot) ?? guest(slot).value;
    return name || savedGuests.has(slot) ? { slot, guest_name: name } : null;
  }

  function applyLast(config) {
    const savedProfiles = config.profiles || {};
    const savedBots = config.bots || {};
    const places = config.players.map((name, index) => {
      const id = Object.hasOwn(savedProfiles, name) ? savedProfiles[name] : null;
      const slot = index + 1;
      if (Object.hasOwn(savedBots, name)) return { slot, bot_level: savedBots[name].level };
      return id ? { slot, profile_id: id } : { slot, guest_name: name };
    });
    teamMode.checked = Boolean(config.teams);
    showTeamChoices(config.teams, config.players);
    savedGuests.clear();
    for (const [index, slot] of SLOTS.entries()) {
      const name = places[index]?.guest_name;
      guest(slot).value = name ?? "";
      if (name !== undefined) savedGuests.set(slot, name);
    }
    writeRules(startForm, config);
    syncRuleOptions(startForm);
    refreshChoices(SLOTS.map((_, index) => {
      const place = places[index];
      return place?.bot_level ? `bot:${place.bot_level}` : place?.profile_id ?? "";
    }));
    const teams = config.teams?.map(({ name, players }) => ({
      name, players: players.map((player) => config.players.indexOf(player) + 1),
    }));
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

  async function start(mode) {
    if (startBusy) return;
    startBusy = true;
    syncChoices();
    startNotice("");
    for (const slot of SLOTS) showSlotError(slot);
    let cancelled = false;
    try {
      let rules = mode === "preferred" ? {} : readRules(startForm);
      let places = availableSlots().map(selectedPlace).filter(Boolean);
      let teams = teamMode.checked ? selectedTeams(places) : undefined;
      if (mode === "last") {
        const result = await api("GET", "/api/match-setup/last");
        if (result.code === 404) return startNotice("Es gibt noch kein früheres Spiel.");
        if (result.code !== 200) return startNotice("Letzte Spielkonfiguration konnte nicht geladen werden.");
        ({ places, teams } = applyLast(result.data));
        rules = readRules(startForm);
      }
      const preferred = mode === "preferred"
        ? places.map((place) => profiles.get(place.profile_id)).find(Boolean) : null;
      if (preferred?.prefs.rules_version === COUNT_UP && places.some((place) => place.bot_level)) {
        return startNotice("Count Up unterstützt keine Bots. Bitte wähle Gäste oder Profile.");
      }
      if (teams && (teams.length < 2 || teams.some((team) => team.players.length > 2))) {
        return startNotice("Bitte 2–4 Teams mit je 1–2 Spielern bilden.");
      }
      const body = {
        ...rules, lineup: places, use_profile_prefs: mode === "preferred",
        ...(teams ? { teams } : {}),
      };
      let result = await api("POST", "/api/matches", body);
      while (result.code === 409 && result.data?.detail === "match_in_progress") {
        const matches = result.data.matches;
        if (!await confirmReplacement(matches)) {
          cancelled = true;
          return;
        }
        result = await api("POST", "/api/matches", { ...body, replace_match_ids: matches.map((m) => m.match_id) });
      }
      if (result.code === 201) {
        enterMatch(result.data.match_id, result.data);
      } else if (result.code === 409 && result.data?.detail === "calibration_in_progress") {
        startNotice(result.data.message);
      } else if (result.code === 409 && result.data?.detail === "match_status_unknown") {
        const ids = result.data.matches.map((match) => match.match_id).join(", ");
        startNotice(`Spielstatus unklar (${ids}). Der Start eines neuen Spiels ist gesperrt.`);
      } else if (result.code === 503) {
        startNotice("Spiel nicht gespeichert. Bitte erneut versuchen.");
      } else {
        const { detail, slot, reason } = result.data || {};
        const message = PROFILE_SLOT_ERRORS[reason];
        if (result.code === 409 && detail === "profile_unavailable" && SLOTS.includes(slot) && message) {
          const submitted = places.find((place) => place.slot === slot);
          if (submitted?.profile_id === choice(slot).value) showSlotError(slot, message);
          else startNotice(message);
        } else if (result.code === 422 && detail === "empty_guest_name" && SLOTS.includes(slot)) {
          const sentName = places.find((place) => place.slot === slot)?.guest_name;
          if (selectedPlace(slot)?.guest_name === sentName) showSlotError(slot, "Gastname fehlt – bitte eingeben");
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
      syncChoices();
      if (cancelled) $("start-play").focus();
    }
  }

  function setup() {
    startForm.addEventListener("submit", (event) => { event.preventDefault(); return start("form"); });
    startForm.addEventListener("change", (event) => {
      if (event.target === field(startForm, "rules_version")) {
        syncRuleOptions(startForm);
        refreshChoices();
        startNotice("");
      }
      if (event.target === teamMode || SLOTS.some((i) => event.target === teamChoice(i))) {
        startNotice("");
        syncChoices();
      }
      const slot = SLOTS.find((i) => event.target === choice(i));
      if (slot) {
        savedGuests.delete(slot);
        showSlotError(slot);
        startNotice("");
        syncChoices();
      }
    });
    startForm.addEventListener("input", (event) => {
      const slot = SLOTS.find((i) => event.target === guest(i));
      if (slot) {
        savedGuests.delete(slot);
        showSlotError(slot);
      }
    });
    $("start-last").addEventListener("click", () => start("last"));
    $("start-preferred").addEventListener("click", () => start("preferred"));
    $("profiles-open").addEventListener("click", openEditor);
    $("profiles-close").addEventListener("click", () => $("profiles-dialog").close());
    editor.addEventListener("change", () => { editNotice(""); showEditProfile(); });
    editForm.addEventListener("change", (event) => {
      if (event.target.name === "rules_version") syncRuleOptions(editForm);
    });
    editForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const name = field(editForm, "name").value.trim();
      if (!name || [...name].length > 24) return editNotice("Der Profilname muss 1 bis 24 Zeichen lang sein.");
      const prefs = readRules(editForm);
      if (!prefs.rules_version && profiles.get(editor.value)?.prefs.rules_version === COUNT_UP) {
        prefs.rules_version = X01;
      }
      return saveProfile({ name, avatar: field(editForm, "avatar").value, prefs });
    });
    $("profile-archive").addEventListener("click", () => {
      const row = profiles.get(editor.value);
      if (row) return saveProfile({ archived: !row.archived });
    });
  }

  async function refreshStart() {
    const [loaded, last] = await Promise.all([
      loadCatalog(),
      api("GET", "/api/match-setup/last").catch(() => null),
    ]);
    const config = last?.code === 200 && last.data?.players?.length ? last.data : null;
    $("last-setup").hidden = !config;
    $("start-play").classList.toggle("primary", !config);
    const rules = config?.rules_version === COUNT_UP ? `Count Up (Vorschau) · ${config.rounds} Runden`
      : config && `${config.start_score} · ${OUT_RULES[config.out_rule]}`;
    $("last-setup-summary").textContent = config ? `${config.players.join(", ")} · ${rules}` : "";
    if (loaded) refreshChoices();
    $("profiles-open").disabled = false;
  }

  async function refreshCardAvatars() {
    if (!await loadCatalog()) return false;
    for (const node of document.querySelectorAll("#players [data-profile-id]")) {
      node.textContent = avatar(node.dataset.profileId);
    }
    return true;
  }

  return { setup, refreshStart, refreshCardAvatars, avatar };
}
