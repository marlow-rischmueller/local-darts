const SLOTS = [1, 2, 3, 4];
const RULE_FIELDS = ["start_score", "in_rule", "out_rule", "legs_to_win_set", "sets_to_win_match"];
const NUMERIC_FIELDS = new Set(["start_score", "legs_to_win_set", "sets_to_win_match"]);
const UNAVAILABLE_CHOICES = new Map([
  ["archived", "Profil archiviert – bitte neu wählen"],
  ["missing", "Profil nicht verfügbar – bitte neu wählen"],
]);
const PROFILE_MESSAGES = {
  profile_name_taken: "Dieser Profilname ist bereits vergeben.",
  profile_not_found: "Dieses Profil ist nicht mehr vorhanden.",
  profile_unavailable: "Ein gewähltes Profil wurde archiviert oder gelöscht. Bitte prüfe die Spielerauswahl.",
  profile_name_changed: "Ein Profil wurde umbenannt. Bitte prüfe die Spielerauswahl und starte erneut.",
};

const field = (form, name) => form.elements.namedItem(name);

export function readRules(form) {
  return Object.fromEntries(RULE_FIELDS.map((name) => {
    const value = field(form, name).value;
    return [name, NUMERIC_FIELDS.has(name) ? Number(value) : value];
  }));
}

function writeRules(form, rules) {
  for (const name of RULE_FIELDS) field(form, name).value = rules[name];
}

export function createProfileUI({ $, api, el, show, enterMatch }) {
  const startForm = $("new");
  const editForm = $("profile-form");
  const editor = $("profile-edit");
  let profiles = new Map();
  let icons = new Map();
  let catalogRequest = null;
  let startBusy = false;
  let editBusy = false;

  const choice = (i) => field(startForm, `profile${i}`);
  const guest = (i) => field(startForm, `p${i}`);
  const selected = (i) => profiles.get(choice(i).value);
  const firstProfile = () => SLOTS.map(selected).find(Boolean);
  const needsChoice = () => SLOTS.some((i) => UNAVAILABLE_CHOICES.has(choice(i).value));
  const editNotice = (message) => show($("profiles-msg"), message);
  const startNotice = (message) => show($("start-msg"), message);
  const avatar = (id) => icons.get(profiles.get(id)?.avatar)?.icon || "";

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
    for (const i of SLOTS) {
      const select = choice(i);
      guest(i).hidden = Boolean(select.value);
      select.setAttribute("aria-invalid", String(UNAVAILABLE_CHOICES.has(select.value)));
    }
    const blocked = needsChoice();
    $("lineup-notice").hidden = !blocked;
    $("start-play").disabled = startBusy || blocked;
    $("start-last").disabled = startBusy || blocked;
    $("start-preferred").disabled = startBusy || blocked || !firstProfile();
  }

  function refreshChoices(values = SLOTS.map((i) => choice(i).value)) {
    const active = [...profiles.values()].filter((row) => !row.archived)
      .sort((a, b) => a.name.localeCompare(b.name, "de"));
    const activeIds = new Set(active.map((row) => row.profile_id));
    for (const [index, i] of SLOTS.entries()) {
      const select = choice(i);
      let value = values[index];
      if (value && !activeIds.has(value) && !UNAVAILABLE_CHOICES.has(value)) {
        value = profiles.get(value)?.archived ? "archived" : "missing";
      }
      const options = [option("", "Gast"), ...active.map((row) => option(row.profile_id, row.name))];
      if (UNAVAILABLE_CHOICES.has(value)) {
        const placeholder = option(value, UNAVAILABLE_CHOICES.get(value));
        placeholder.disabled = true;
        options.unshift(placeholder);
      }
      select.replaceChildren(...options);
      select.value = value;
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
    $("profile-archive").hidden = !row;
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

  function lineup() {
    return SLOTS.map((i) => {
      const profile = selected(i);
      return [profile?.name ?? guest(i).value.trim(), profile?.profile_id ?? null];
    }).filter(([name]) => name);
  }

  function applyLast(config) {
    const savedProfiles = config.profiles || {};
    const assignments = [];
    const ids = [];
    for (const [index, i] of SLOTS.entries()) {
      const name = config.players[index] ?? "";
      const id = Object.hasOwn(savedProfiles, name) ? savedProfiles[name] : null;
      ids.push(id ?? "");
      guest(i).value = id ? "" : name;
      if (index < config.players.length) assignments.push([profiles.get(id)?.name ?? name, id]);
    }
    writeRules(startForm, config);
    refreshChoices(ids);
    return needsChoice() ? null : assignments;
  }

  async function start(mode) {
    if (startBusy || needsChoice()) return;
    startBusy = true;
    syncChoices();
    startNotice("");
    try {
      let rules = readRules(startForm);
      let assignments;
      if (mode === "last") {
        const result = await api("GET", "/api/match-setup/last");
        if (result.code === 404) return startNotice("Es gibt noch kein früheres Spiel.");
        if (result.code !== 200 || !await loadCatalog()) return startNotice("Letzte Spielkonfiguration konnte nicht geladen werden.");
        assignments = applyLast(result.data);
        if (!assignments) {
          return startNotice("Ein Profil des letzten Spiels wurde archiviert oder gelöscht. Bitte prüfe die übernommenen Spielerplätze.");
        }
        rules = Object.fromEntries(RULE_FIELDS.map((name) => [name, result.data[name]]));
      } else if (mode === "preferred") {
        if (!await loadCatalog()) return startNotice("Profilregeln konnten nicht geladen werden.");
        refreshChoices();
        if (needsChoice()) return startNotice(PROFILE_MESSAGES.profile_unavailable);
        const profile = firstProfile();
        if (!profile) return;
        rules = profile.prefs;
        writeRules(startForm, rules);
      }
      assignments ??= lineup();
      const players = assignments.map(([name]) => name);
      if (!players.length) return startNotice("Mindestens ein Spielername nötig.");
      if (new Set(players).size !== players.length) return startNotice("Spielernamen müssen verschieden sein.");
      const result = await api("POST", "/api/matches", {
        ...rules, players, profiles: Object.fromEntries(assignments),
      });
      if (result.code === 201) {
        enterMatch(result.data.match_id, result.data);
      } else if (result.code === 503) {
        startNotice("Spiel nicht gespeichert. Bitte erneut versuchen.");
      } else {
        const detail = result.data?.detail;
        startNotice(PROFILE_MESSAGES[detail] || "Spiel konnte nicht angelegt werden. Bitte prüfe die Eingaben.");
        if (detail === "profile_unavailable" || detail === "profile_name_changed") {
          if (await loadCatalog()) refreshChoices();
        }
      }
    } catch {
      startNotice("Keine Verbindung zum Server.");
    } finally {
      startBusy = false;
      syncChoices();
    }
  }

  function setup() {
    startForm.addEventListener("submit", (event) => { event.preventDefault(); return start("form"); });
    startForm.addEventListener("change", (event) => {
      if (SLOTS.some((i) => event.target === choice(i))) {
        startNotice("");
        syncChoices();
      }
    });
    $("start-last").addEventListener("click", () => start("last"));
    $("start-preferred").addEventListener("click", () => start("preferred"));
    $("profiles-open").addEventListener("click", openEditor);
    $("profiles-close").addEventListener("click", () => $("profiles-dialog").close());
    editor.addEventListener("change", () => { editNotice(""); showEditProfile(); });
    editForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const name = field(editForm, "name").value.trim();
      if (!name || [...name].length > 24) return editNotice("Der Profilname muss 1 bis 24 Zeichen lang sein.");
      return saveProfile({ name, avatar: field(editForm, "avatar").value, prefs: readRules(editForm) });
    });
    $("profile-archive").addEventListener("click", () => {
      const row = profiles.get(editor.value);
      if (row) return saveProfile({ archived: !row.archived });
    });
  }

  async function refreshStart() {
    const loaded = await loadCatalog();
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
