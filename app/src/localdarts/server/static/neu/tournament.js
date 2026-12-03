/* U-Neu: Turnier (K.-o.) – Liste, neues Turnier, Turnierbaum. Funktionsumfang wie tournaments.js der bisherigen
   Oberfläche; Turnierlogik und Partien bleiben auf dem Server (/api/tournaments). */
import {
  routeHash, entryLabel, moveItem, tournamentProblem, tournamentBody, tournamentErrorText, bracketRounds, tournamentHeadline,
  tournamentListLabel, fieldDefaults, modeTldr, TOURNAMENT_MAX, TOURNAMENT_MIN,
} from "./model.js";
import { $, esc, setHTML, api, ico, ask, head, storage, fieldControl, handicapInput, updateHandicapLabel } from "./ui.js";
import { parseStartScore, START_SCORE_ERROR } from "../modes/x01.js";

const ROOT = "/api/tournaments";
const KEY = "localdarts.neu.turnier";

export function createTournaments({ view, loadProfiles, route, enterMatch }) {
  const T = { modes: [], profiles: new Map(), form: null, bracket: null, busy: false };

  const current = () => route();
  const notice = (text) => { const n = $("#t-notice"); if (n) n.textContent = text; };

  async function render(id) {
    setHTML(view, `<div class="page">${head("Turnier")}<p class="dim">Lade …</p></div>`);
    if (id === "neu") return renderForm();
    if (id) return renderBracket(id);
    return renderList();
  }

  /* Liste ----------------------------------------------------------------------------------------------------- */
  async function renderList() {
    const r = await api("GET", ROOT);
    if (current().page !== "turnier" || current().id) return;
    if (r.code === 200) T.modes = r.data.modes;
    const items = r.code === 200 ? [...r.data.tournaments].reverse() : [];
    setHTML(view, `<div class="page" data-turnier="liste">${head("Turnier")}
      <p class="dim">K.-o.-Turnier mit 4 bis 8 Teilnehmern. Freilose werden automatisch vergeben; jede Partie läuft in der normalen Spielansicht.</p>
      <p class="mt"><a class="btn primary big" href="${routeHash("turnier", "neu")}" data-t="new">${ico("plus")} Neues Turnier</a></p>
      <p class="notice" id="t-notice" role="alert">${r.code === 200 ? "" : "Turniere konnten nicht geladen werden."}</p>
      ${items.length ? `<h2 class="mt">Bisherige Turniere</h2><ul class="list tlist">${items.map((item) => {
        const l = tournamentListLabel(item);
        return `<li><a href="${routeHash("turnier", item.tournament_id)}" data-tid="${esc(item.tournament_id)}"><b>${esc(l.title)}</b>
          <span class="dim">${esc(l.names)}</span></a><span class="tag ${item.winner ? "t-ok" : item.status === "aborted" ? "t-bad" : "t-info"}">${esc(l.state)}</span></li>`;
      }).join("")}</ul>` : r.code === 200 ? '<p class="dim mt">Noch kein Turnier angelegt.</p>' : ""}</div>`);
  }

  /* Neues Turnier --------------------------------------------------------------------------------------------- */
  async function renderForm() {
    const [r] = await Promise.all([T.modes.length ? null : api("GET", ROOT), loadProfiles().then((p) => { T.profiles = p; })]);
    if (r?.code === 200) T.modes = r.data.modes;
    if (current().page !== "turnier" || current().id !== "neu") return;
    if (!T.modes.length) {
      setHTML(view, `<div class="page">${head("Neues Turnier")}<p class="notice">Turnier-Spielmodi konnten nicht geladen werden.</p></div>`);
      return;
    }
    if (!T.form) {
      const saved = storage.get(KEY);
      const version = T.modes.some((m) => m.rules_version === saved?.version) ? saved.version : T.modes[0].rules_version;
      T.form = { entries: (saved?.entries ?? []).filter((e) => e.kind === "guest" || T.profiles.has(e.id)), seeding: saved?.seeding ?? "input",
        version, values: saved?.values ?? {} };
    }
    drawForm();
  }

  const formMode = () => T.modes.find((m) => m.rules_version === T.form.version) ?? T.modes[0];
  const save = () => storage.set(KEY, T.form);

  function formProblem(mode, values) {
    const problem = tournamentProblem(T.form.entries);
    if (problem || mode.form_id !== "x01") return problem;
    return parseStartScore(values.start_score) === null || T.form.entries.some(({ startScore }) =>
      startScore !== undefined && startScore !== "" && parseStartScore(startScore) === null) ? START_SCORE_ERROR : "";
  }

  function drawForm() {
    const f = T.form;
    const mode = formMode();
    const values = { ...fieldDefaults(mode), ...(f.values[mode.rules_version] ?? {}) };
    const problem = formProblem(mode, values);
    const used = new Set(f.entries.filter((e) => e.kind === "profile").map((e) => e.id));
    const free = [...T.profiles.values()].filter((p) => !used.has(p.profile_id));
    const optRow = (fd) => `<div class="opt"><span>${esc(fd.label)}</span>${fieldControl(fd, values[fd.name])}</div>`;
    f.more = Boolean($("#t-more")?.open ?? f.more);
    f.handicapOpen = Boolean($("#t-handicap")?.open ?? f.handicapOpen);
    const keep = view.scrollTop;
    const focusKey = document.activeElement?.dataset?.focus;
    setHTML(view, `<div class="page" data-turnier="neu">${head("Neues Turnier")}
      <section class="card" aria-labelledby="tp"><h2 id="tp">Teilnehmer <span class="dim">(${TOURNAMENT_MIN} bis ${TOURNAMENT_MAX})</span></h2>
        <ol class="rows">${f.entries.map((e, i) => `<li class="row" data-i="${i}"><span class="n">${i + 1}</span>
          ${e.kind === "guest" ? `<input class="input" data-tguest="${i}" data-focus="tg${i}" value="${esc(e.name ?? "")}" placeholder="Name des Gasts" aria-label="Name von Gast ${i + 1}" maxlength="64">`
            : `<span class="nm">${esc(entryLabel(e, T.profiles))}</span>`}
          <button type="button" class="btn ghost" data-act="t-mv" data-i="${i}" data-d="-1" aria-label="${esc(entryLabel(e, T.profiles))} nach oben" ${i === 0 ? "disabled" : ""}>${ico("up")}</button>
          <button type="button" class="btn ghost" data-act="t-mv" data-i="${i}" data-d="1" aria-label="${esc(entryLabel(e, T.profiles))} nach unten" ${i === f.entries.length - 1 ? "disabled" : ""}>${ico("down")}</button>
          <button type="button" class="btn ghost" data-act="t-rm" data-i="${i}" aria-label="${esc(entryLabel(e, T.profiles))} entfernen">${ico("x")}</button></li>`).join("")}</ol>
        ${f.entries.length < TOURNAMENT_MAX ? `<div class="chips">${free.map((p) => `<button type="button" class="chip" data-act="t-add-profile" data-id="${esc(p.profile_id)}" data-focus="tp${esc(p.profile_id)}">+ ${esc(p.name)}</button>`).join("")}
          <button type="button" class="chip" data-act="t-add-guest" data-focus="tguest">+ Gast</button></div>` : ""}
        ${mode.form_id === "x01" && f.entries.length ? `<details id="t-handicap" ${f.handicapOpen ? "open" : ""}><summary>Handicap</summary>
          ${f.entries.map((e, i) => handicapInput(i + 1, entryLabel(e, T.profiles), e.startScore, values.start_score)).join("")}</details>` : ""}
        <div class="opt mt"><span>Setzliste</span><div class="seg" role="group" aria-label="Setzliste">
          <button type="button" data-act="t-seed" data-val="input" aria-pressed="${f.seeding !== "random"}">Wie eingegeben</button>
          <button type="button" data-act="t-seed" data-val="random" aria-pressed="${f.seeding === "random"}">Zufällig</button></div></div>
        <p class="dim">Bei „Wie eingegeben“ ist Platz 1 Setzplatz 1. Freilose gehen an die vorderen Setzplätze.</p></section>
      <section class="card" aria-labelledby="tm"><h2 id="tm">Spielmodus</h2>
        <div class="seg mb" role="group" aria-label="Spielmodus">${T.modes.map((m) => `<button type="button" data-act="t-mode" data-val="${esc(m.rules_version)}" aria-pressed="${m.rules_version === mode.rules_version}">${esc(m.name)}</button>`).join("")}</div>
        <p class="dim" id="t-tldr">${esc(modeTldr(mode, values))}</p>
        ${mode.fields.slice(0, 1).map(optRow).join("")}
        ${mode.fields.length > 1 ? `<details id="t-more" ${f.more ? "open" : ""}><summary>Weitere Optionen</summary>${mode.fields.slice(1).map(optRow).join("")}</details>` : ""}</section>
      <div class="startbar"><p class="notice" id="t-notice" role="alert"></p>
        <button type="button" class="btn primary big" data-act="t-create" ${problem ? "disabled" : ""}>${ico("play")} Turnier anlegen</button>
        <p class="dim center" id="t-problem">${esc(problem)}</p></div></div>`);
    view.scrollTop = keep;
    if (focusKey) $(`[data-focus="${CSS.escape(focusKey)}"]`)?.focus({ preventScroll: true });
  }

  async function create() {
    if (T.busy) return;
    const mode = formMode();
    const values = { ...fieldDefaults(mode), ...(T.form.values[mode.rules_version] ?? {}) };
    if (formProblem(mode, values)) return;
    T.busy = true;
    notice("");
    try {
      const r = await api("POST", ROOT, tournamentBody(mode, values, T.form.entries, T.form.seeding));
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
    T.bracket = data;
    const top = tournamentHeadline(data);
    const rounds = bracketRounds(data);
    const next = data.pairings.find((p) => p.pair_id === data.next_pairing_id);
    const nextNames = next ? next.seeds.map((s) => data.participants[s - 1]?.name).join(" gegen ") : "";
    setHTML(view, `<div class="page" data-turnier="baum" data-tid="${esc(data.tournament_id)}">${head("Turnierbaum")}
      <p class="dim">${esc(data.mode_name)} · ${data.participants.length} Teilnehmer · ${esc(data.participants.map((p) => p.name).join(", "))}</p>
      ${top.text ? `<p class="tbanner ${top.tone}" role="status">${top.tone === "ok" ? ico("check") : ico("warn")} ${esc(top.text)}</p>` : ""}
      <div class="acts tacts">
        ${data.active_match_id ? `<button type="button" class="btn primary big" data-act="t-resume">${ico("play")} Partie fortsetzen</button>` : ""}
        ${!data.active_match_id && next ? `<button type="button" class="btn primary big" data-act="t-next">${ico("play")} Nächstes Spiel: ${esc(nextNames)}</button>` : ""}
        ${data.status === "active" ? `<button type="button" class="btn danger" data-act="t-abort">${ico("x")} Turnier abbrechen</button>` : ""}</div>
      <p class="notice" id="t-notice" role="alert">${esc(message)}</p>
      <div class="bracket" aria-label="Turnierbaum">${rounds.map((round) => `<section class="bround" aria-labelledby="r${round.round}"><h2 id="r${round.round}">${esc(round.label)}</h2>
        <ul>${round.pairs.map((p) => `<li class="card pair${p.next ? " next" : ""}" data-pair="${p.id}" data-status="${esc(p.status)}">
          ${p.sides.map((s) => `<div class="side${s.winner ? " won" : ""}${s.open ? " open" : ""}">${s.winner ? ico("check") : ""}<span>${esc(s.name)}</span>${s.winner ? '<span class="sr"> (weiter)</span>' : ""}</div>`).join("")}
          ${p.status !== "bye" ? `<span class="tag ${p.status === "running" ? "t-info" : p.status === "finished" ? "t-ok" : ""}">${esc(p.next ? "Als Nächstes" : p.statusText)}</span>` : ""}
          ${p.note ? `<p class="dim">${esc(p.note)}</p>` : ""}
          ${p.matchId ? `<a class="btn ghost" href="${routeHash("sieg", p.matchId)}">Partie ansehen</a>` : ""}</li>`).join("")}</ul></section>`).join("")}</div></div>`);
  }

  async function play(resume) {
    const data = T.bracket;
    if (!data || T.busy) return;
    T.busy = true;
    notice("");
    try {
      const r = resume
        ? await api("POST", `/api/matches/${encodeURIComponent(data.active_match_id)}/resume`, {})
        : await api("POST", `${ROOT}/${encodeURIComponent(data.tournament_id)}/start`, { pair_id: data.next_pairing_id });
      if (r.code === 201) return enterMatch(r.data);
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

  /* Ereignisse (von main.js weitergereicht) ------------------------------------------------------------------- */
  function action(act, node) {
    if (act === "t-next") return play(false);
    if (act === "t-resume") return play(true);
    if (act === "t-abort") return abort();
    if (!T.form || current().id !== "neu") return;
    const f = T.form;
    const mode = formMode();
    const i = Number(node.dataset.i);
    if (act === "t-create") { save(); return create(); }
    if (act === "t-mv") f.entries = moveItem(f.entries, i, Number(node.dataset.d));
    if (act === "t-rm") f.entries.splice(i, 1);
    if (act === "t-add-profile") f.entries.push({ kind: "profile", id: node.dataset.id });
    if (act === "t-add-guest") f.entries.push({ kind: "guest", name: "" });
    if (act === "t-seed") f.seeding = node.dataset.val;
    if (act === "t-mode") f.version = node.dataset.val;
    if (act === "opt" || act === "step") {
      const values = { ...fieldDefaults(mode), ...(f.values[mode.rules_version] ?? {}) };
      if (act === "opt") values[node.dataset.name] = JSON.parse(node.dataset.val);
      else {
        const field = mode.fields.find((x) => x.name === node.dataset.name);
        const max = field.form_maximum ?? field.maximum ?? 99;
        values[field.name] = Math.min(max, Math.max(field.minimum ?? 1, Number(values[field.name]) + Number(node.dataset.d)));
      }
      f.values = { ...f.values, [mode.rules_version]: values };
    }
    save();
    drawForm();
    if (act === "t-add-guest") $(`[data-tguest="${f.entries.length - 1}"]`)?.focus();
  }

  function input(node) {
    if (!T.form || current().id !== "neu") return;
    const f = T.form;
    const mode = formMode();
    if (node.dataset.tguest !== undefined) {
      const index = Number(node.dataset.tguest);
      const entry = f.entries[index];
      entry.name = node.value;
      updateHandicapLabel(index + 1, entryLabel(entry, T.profiles));
    } else if (node.dataset.handicapSlot !== undefined) {
      f.entries[Number(node.dataset.handicapSlot) - 1].startScore = node.validity.badInput ? "?" : node.value;
    } else if (node.dataset.field) {
      f.values = { ...f.values, [mode.rules_version]: { ...fieldDefaults(mode), ...(f.values[mode.rules_version] ?? {}), [node.dataset.field]: node.value } };
      if (node.dataset.field === "start_score") {
        document.querySelectorAll('[data-act=opt][data-name=start_score]').forEach((button) => {
          button.setAttribute("aria-pressed", String(parseStartScore(node.value) === Number(button.dataset.val)));
        });
        document.querySelectorAll("#t-handicap input").forEach((input) => { input.placeholder = node.value; });
      }
    } else return;
    save();
    const problem = formProblem(mode, { ...fieldDefaults(mode), ...f.values[mode.rules_version] });
    $("[data-act=t-create]").disabled = Boolean(problem);
    $("#t-problem").textContent = problem;
  }

  return { render, action, input };
}
