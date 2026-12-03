import { buildModeRules, readRules, syncModeRules } from "./profiles_ui.js";
import { parseStartScore, START_SCORE_MIN, START_SCORE_MAX, START_SCORE_ERROR } from "./modes/x01.js";

const ROOT = "/api/tournaments";
const PANELS = ["tournament-library", "tournament-form", "tournament-bracket"];
const STATUS = {
  active: "Läuft", aborted: "Abgebrochen", finished: "Beendet",
  bye: "Freilos", ready: "Spielbereit", running: "Laufende Partie", waiting: "Offen",
};

function option(value, label) {
  const node = document.createElement("option");
  node.value = value;
  node.textContent = label;
  return node;
}

export function createTournamentUI({ $, api, el, show, showOverview, enterMatch, returnToMatchBracket, currentMatch }) {
  const form = $("tournament-form");
  const abortDialog = $("tournament-abort-dialog");
  let modes = [];
  let bracket = null;
  let view = null;
  let navigation = 0;
  let linkedTournament = null;
  let matchLookup = 0;

  const path = (id) => `${ROOT}/${encodeURIComponent(id)}`;
  const message = (text) => show($("tournament-message"), text);

  function showPanel(panel, title) {
    view = panel;
    for (const id of PANELS) $(id).hidden = id !== panel;
    $("tournament-back").lastElementChild.textContent = panel === "tournament-library" ? "Übersicht" : "Turniere";
    $("tournament-title").textContent = title;
    $("tournament-title").focus();
    window.scrollTo(0, 0);
  }

  function hide() {
    navigation++;
    $("tournaments").hidden = true;
  }

  async function open(id = null) {
    const request = ++navigation;
    bracket = null;
    $("overview").hidden = true;
    $("tournaments").hidden = false;
    history.replaceState(null, "", id ? `?tournament=${encodeURIComponent(id)}` : location.pathname);
    showPanel(id ? "tournament-bracket" : "tournament-library", id ? "Turnierbaum" : "Turnier");
    $("tournament-bracket").hidden = true;
    $("tournament-new").disabled = true;
    $("tournament-list").replaceChildren();
    message("Wird geladen …");
    try {
      const { code, data } = await api("GET", id ? path(id) : ROOT);
      if (request !== navigation) return;
      if (code !== 200) {
        message(code === 404 ? "Turnier wurde nicht gefunden." : "Turniere konnten nicht geladen werden.");
        return;
      }
      if (id) renderBracket(data);
      else {
        modes = data.modes;
        renderLibrary(data.tournaments);
        $("tournament-new").disabled = false;
      }
      message("");
    } catch {
      if (request === navigation) message("Turniere konnten nicht geladen werden.");
    }
  }

  function renderLibrary(tournaments) {
    const list = $("tournament-list");
    for (const item of tournaments) {
      const label = `${item.mode_name} · ${item.participants.map((p) => p.name).join(" · ")}`;
      const button = el("button", "", label);
      button.type = "button";
      button.append(el("small", "hint", item.winner
        ? `Turniersieger · ${item.participants[item.winner - 1].name}` : STATUS[item.status]));
      button.addEventListener("click", () => open(item.tournament_id));
      const row = el("li");
      row.append(button);
      list.append(row);
    }
  }

  async function openForm() {
    const request = ++navigation;
    form.reset();
    buildModeRules(form, "tournament", $("tournament-rules"), modes, modes[0].rules_version, el);
    $("tournament-lineup").querySelectorAll(".tournament-place").forEach((row) => row.remove());
    $("tournament-create").disabled = true;
    showPanel("tournament-form", "Neues Turnier");
    message("Profile werden geladen …");
    try {
      const { code, data } = await api("GET", "/api/profiles");
      if (request !== navigation) return;
      if (code !== 200) throw new Error("profile catalog");
      buildLineup(data.profiles);
      message("");
    } catch {
      if (request !== navigation) return;
      buildLineup([]);
      message("Profile konnten nicht geladen werden. Gäste können weiterhin antreten.");
    }
    $("tournament-create").disabled = false;
  }

  function buildLineup(profiles) {
    for (let slot = 1; slot <= 8; slot++) {
      const box = el("div", "player-choice tournament-place");
      const label = el("label", "", `Teilnehmer ${slot}`);
      const choice = el("select");
      choice.append(option("", "Gast"), ...profiles.map((row) => option(row.profile_id, row.name)));
      const guest = el("input");
      guest.id = `tournament-guest-${slot}`;
      guest.maxLength = 64;
      guest.placeholder = "Gastname";
      guest.setAttribute("aria-label", `Gastname Teilnehmer ${slot}`);
      const startLabel = el("label", "", "Startwert");
      const start = el("input");
      start.type = "number";
      start.inputMode = "numeric";
      start.min = START_SCORE_MIN;
      start.max = START_SCORE_MAX;
      start.placeholder = "Gemeinsamer Startwert";
      start.className = "tournament-start-score";
      start.setAttribute("aria-label", `Startwert Teilnehmer ${slot}`);
      startLabel.append(start);
      choice.addEventListener("change", syncLineup);
      label.append(choice);
      box.append(label, guest, startLabel);
      $("tournament-lineup").append(box);
    }
    syncLineup();
  }

  function syncLineup() {
    const count = Number(form.elements.count.value);
    $("tournament-lineup").querySelectorAll(".tournament-place").forEach((box, index) => {
      const choice = box.querySelector("select");
      const guest = box.querySelector("input");
      box.hidden = index >= count;
      guest.hidden = Boolean(choice.value);
      guest.required = !box.hidden && !guest.hidden;
      guest.disabled = box.hidden || guest.hidden;
      const start = box.querySelector(".tournament-start-score");
      start.parentElement.hidden = form.elements.rules_version.value !== "x01-v1";
      start.disabled = start.parentElement.hidden || box.hidden;
    });
  }

  function renderBracket(data) {
    if (data.phases) {
      const link = el("a", "", "Dieses Turnier in der neuen Oberfläche öffnen");
      link.href = `/neu#/turnier/${encodeURIComponent(data.tournament_id)}`;
      $("tournament-rounds").replaceChildren(link);
      $("tournament-winner").hidden = true;
      $("tournament-mode").textContent = "";
      for (const id of ["tournament-next", "tournament-resume", "tournament-abort"]) $(id).hidden = true;
      $("tournament-bracket").hidden = false;
      return;
    }
    bracket = data;
    const player = (seed) => data.participants[seed - 1].name;
    const maximumRound = data.pairings.at(-1).round;
    const rounds = $("tournament-rounds");
    rounds.replaceChildren();
    for (const pairing of data.pairings) {
      const index = pairing.round - 1;
      if (!rounds.children[index]) {
        const label = ["Finale", "Halbfinale", "Viertelfinale"][maximumRound - pairing.round];
        const round = el("section");
        round.append(el("h2", "", label), el("ul"));
        rounds.append(round);
      }
      const row = el("li", "overview-card tournament-pair");
      for (const seed of pairing.seeds) {
        const label = seed ? player(seed) : pairing.status === "bye" ? "Freilos" : "Noch offen";
        const wins = seed && seed === pairing.winner;
        row.append(el(wins ? "strong" : "span", "", wins ? `${label} · weiter` : label));
      }
      if (pairing.status !== "bye") row.append(el("p", "hint", STATUS[pairing.status]));
      if (pairing.locked && pairing.match_id) {
        const text = pairing.result_changed
          ? "Partieergebnis geändert. Der Platz in der Folgerunde bleibt festgeschrieben."
          : "Sieger beim Start der Folgerunde festgeschrieben.";
        row.append(el("p", "hint", text));
      }
      if (pairing.match_id && pairing.status !== "running") {
        const button = el("button", "", "Partie ansehen");
        button.type = "button";
        button.addEventListener("click", () => enterMatch(pairing.match_id));
        row.append(button);
      }
      rounds.children[index].lastElementChild.append(row);
    }
    $("tournament-mode").textContent = `${data.mode_name} · ${data.participants.length} Teilnehmer`;
    show($("tournament-winner"), data.winner ? `Turniersieger · ${player(data.winner)}`
      : data.status === "aborted" ? "Turnier abgebrochen" : "");
    $("tournament-next").hidden = data.next_pairing_id === null;
    $("tournament-resume").hidden = data.active_match_id === null;
    $("tournament-abort").hidden = data.status !== "active";
    $("tournament-bracket").hidden = false;
  }

  async function save(event) {
    event.preventDefault();
    const button = $("tournament-create");
    if (button.disabled) return;
    const request = navigation;
    const rules = readRules(form);
    const starts = [...form.querySelectorAll(".tournament-start-score:not(:disabled)")];
    if (rules.start_score === null || starts.some((input) => input.value && parseStartScore(input.value) === null)) {
      return message(START_SCORE_ERROR);
    }
    const participants = [...$("tournament-lineup").querySelectorAll(".tournament-place:not([hidden])")].map((row) => {
      const profile = row.querySelector("select").value;
      const place = profile ? { profile_id: profile } : { guest_name: row.querySelector("input").value.trim() };
      const start = row.querySelector(".tournament-start-score");
      if (!start.disabled && start.value) place.start_score = parseStartScore(start.value);
      return place;
    });
    button.disabled = true;
    message("");
    try {
      const result = await api("POST", ROOT, { participants, seeding: form.elements.seeding.value, rules });
      if (request !== navigation) return;
      if (result.code === 201) open(result.data.tournament_id);
      else if (result.data?.detail === "duplicate_players") message("Jeder Teilnehmer braucht einen eigenen Namen.");
      else if (result.data?.detail === "profile_unavailable") message("Ein Profil ist nicht mehr verfügbar. Bitte neu auswählen.");
      else if (result.code === 422) message("Bitte Teilnehmer und Spielregeln prüfen.");
      else message("Das Speichern des Turniers konnte nicht bestätigt werden.");
    } catch {
      if (request === navigation) message("Das Speichern des Turniers konnte nicht bestätigt werden.");
    } finally {
      button.disabled = false;
    }
  }

  async function play(resume) {
    const button = $(resume ? "tournament-resume" : "tournament-next");
    if (!bracket || button.disabled) return;
    const request = navigation;
    const id = bracket.tournament_id;
    const mid = bracket.active_match_id;
    button.disabled = true;
    message("");
    try {
      const result = resume
        ? await api("POST", `/api/matches/${encodeURIComponent(mid)}/resume`, {})
        : await api("POST", `${path(id)}/start`, { pair_id: bracket.next_pairing_id });
      if (request !== navigation) return;
      if (result.code === 201) enterMatch(result.data.match_id, result.data);
      else if (resume && result.code === 200) enterMatch(mid, result.data.state);
      else if (result.data?.detail === "match_in_progress") {
        message("Eine andere Partie läuft. Beende sie, bevor du die Turnierpartie startest.");
      } else {
        await open(id);
        if (view === "tournament-bracket" && bracket?.tournament_id === id) {
          message(result.data?.message || "Der Spielstart konnte nicht bestätigt werden.");
        }
      }
    } catch {
      if (request === navigation) {
        await open(id);
        if (bracket?.tournament_id === id) message("Der Spielstart konnte nicht bestätigt werden.");
      }
    } finally {
      button.disabled = false;
    }
  }

  async function abortTournament() {
    if (abortDialog.returnValue !== "abort" || !bracket) return;
    const request = navigation;
    const id = bracket.tournament_id;
    $("tournament-abort").disabled = true;
    try {
      const result = await api("POST", `${path(id)}/abort`, {});
      if (request !== navigation) return;
      if (result.code === 200) {
        renderBracket(result.data);
        message("");
      } else message("Das Turnier konnte nicht abgebrochen werden.");
    } catch {
      if (request === navigation) message("Der Turnierabbruch konnte nicht bestätigt werden.");
    } finally {
      $("tournament-abort").disabled = false;
    }
  }

  async function matchChanged(id) {
    const request = ++matchLookup;
    linkedTournament = null;
    $("tournament-return").hidden = true;
    if (!id) return;
    try {
      const { code, data } = await api("GET", `${ROOT}/by-match/${encodeURIComponent(id)}`);
      if (code !== 200 || request !== matchLookup || currentMatch() !== id) return;
      linkedTournament = data.tournament_id;
      $("tournament-return").hidden = !linkedTournament;
    } catch { /* Die Rückkehr über die Übersicht bleibt verfügbar. */ }
  }

  function setup() {
    $("overview-tournaments").addEventListener("click", () => open());
    $("tournament-back").addEventListener("click", () => {
      if (view !== "tournament-library") open();
      else {
        hide();
        showOverview();
        $("overview-tournaments").focus();
      }
    });
    $("tournament-new").addEventListener("click", openForm);
    form.elements.count.addEventListener("change", syncLineup);
    form.elements.rules_version.addEventListener("change", () => { syncModeRules(form); syncLineup(); });
    form.addEventListener("submit", save);
    $("tournament-next").addEventListener("click", () => play(false));
    $("tournament-resume").addEventListener("click", () => play(true));
    $("tournament-abort").addEventListener("click", () => {
      abortDialog.returnValue = "";
      abortDialog.showModal();
    });
    abortDialog.addEventListener("close", abortTournament);
    $("tournament-return").addEventListener("click", () => {
      if (linkedTournament) returnToMatchBracket(linkedTournament);
    });
  }

  return { setup, open, hide, matchChanged };
}
