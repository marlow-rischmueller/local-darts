/* U-Neu: Profile & Statistik auf STAT2 (/api/profiles/{id}/stats, /api/stats/compare, /api/stats/h2h).
   #/profile          Profilliste und Vergleich ausgewählter Spieler
   #/profile/<id>     Profil mit allen Kennzahlen, Verlauf und Head-to-Head gegen einen wählbaren Gegner */
import { PERIODS, periodParam, metricText, compareRows, durationText, routeHash } from "./model.js";
import { lineChart, EMPTY_TEXT } from "./chart.js";
import { $, esc, setHTML, api, head, ask } from "./ui.js";
import { trainingRows, trainingMarkup, prefsMarkup, prefFieldsMarkup, prefModes, prefsBody, goalBody, goalValue, avatarIcon, avatarOptions } from "./profileprefs.js";
import { MEASUREMENT, bindTargets, targetProblem } from "./targets.js";
import { currentRuleOptions } from "../modes/index.js";
import { X01_STATS_SCOPE } from "../modes/x01.js";
import { milestoneMarkup } from "./milestones.js";

const DEFAULT_MODE = "x01-v1";

const PROFILE_MESSAGES = {
  profile_name_taken: "Dieser Profilname ist bereits vergeben.",
  profile_not_found: "Dieses Profil ist nicht mehr vorhanden.",
};
const profileError = (r) => (r.code === 0 ? "Keine Verbindung zum Server."
  : PROFILE_MESSAGES[r.data?.detail] || "Profil konnte nicht gespeichert werden. Bitte die Eingaben prüfen.");

// Auswahl bleibt beim Wechsel zwischen Profilseiten erhalten (Sitzung).
const P = { period: "all", compare: new Set(), opponent: null };
const q = encodeURIComponent;

function periodSeg(scope) {
  return `<div class="seg" role="group" aria-label="Zeitraum" data-scope="${scope}">${PERIODS.map((p) =>
    `<button type="button" data-period="${p.key}" aria-pressed="${p.key === P.period}">${esc(p.label)}</button>`).join("")}</div>`;
}

const kpi = (value, label, key = "") => `<div class="kpi"${key ? ` data-kpi="${key}"` : ""}><b>${esc(value)}</b><span>${esc(label)}</span></div>`;
const rate = (v) => metricText(v, "Anteil 0-1");
const n = (v) => metricText(v, "");

const eloValue = (elo) => elo ? `${n(elo.value)}${elo.provisional ? " (vorläufig)" : ""}` : "–";
const eloRow = (profiles) => profiles.some((p) => p.elo)
  ? `<tr data-metric="elo"><td>X01-Elo (insgesamt)</td>${profiles.map((p) => `<td>${eloValue(p.elo)}</td>`).join("")}</tr>` : "";

function eloMarkup(elo) {
  if (!elo) return "";
  const axis = { x: "Gewertete Partie (Nr.)", y: "X01-Elo (Punkte)", by_match: true };
  return `<section class="mt" id="profile-elo"><h3>X01-Elo (insgesamt)</h3>
    ${kpi(n(elo.value), `${elo.matches} ${elo.matches === 1 ? "gewertete Partie" : "gewertete Partien"}${elo.provisional ? " · vorläufig" : ""}`)}
    ${elo.matches ? lineChart([{ name: "", points: elo.points }], axis) : '<p class="empty">Noch keine gewerteten X01-Partien.</p>'}
    <details><summary>Wie wird die Spielstärke berechnet?</summary>
      <p>Jedes Profil startet bei 1000 Punkten. Es zählen beendete X01-Partien mit mindestens zwei Seiten,
        ausschließlich mit Profilspielern und ohne Testmodus. Korrekturen aktualisieren den gesamten Verlauf.</p>
      <p>Der Sieger liegt vorn. Danach entscheiden gewonnene Sets, gewonnene Legs und der kleinste Anteil
        der Restpunkte am Startwert. Bei Gleichstand zählt ein Unentschieden. Für jede Paarung gibt es
        1 Punkt für Sieg, ½ für Gleichstand und 0 für Niederlage. Davon wird der erwartete Wert abgezogen.
        Wer gegen stärkere Gegner gewinnt, gewinnt mehr Elo-Punkte.</p>
      <p>Der Durchschnitt dieser Abweichungen wird mit 40 für die ersten zehn Partien, danach mit 32
        multipliziert. Im Team zählt der mittlere Elo-Wert und die Änderung wird auf die Mitglieder verteilt.</p>
    </details></section>`;
}

function profileMarkup(stats) {
  const ext = stats.extended ?? {};
  const x01 = stats.modes?.["x01-v1"]?.metrics ?? {};
  const res = ext.results ?? {};
  const totals = stats.totals ?? {};
  if (!totals.matches && !res.matches) return `<p class="empty mt">${EMPTY_TEXT}</p>`;
  const vs = ext.visit_scores ?? {};
  const co = ext.checkout ?? {};
  const doubles = Object.entries(co.doubles ?? {}).sort((a, b) => b[1].attempts - a[1].attempts).slice(0, 8);
  const rings = ext.distribution?.rings;
  const ringLabels = { single: "Single", double: "Double", triple: "Triple", outer_bull: "25", inner_bull: "Bull", miss: "Miss" };
  return `<h3 class="mt">Ergebnisse</h3><div class="kpis" id="profile-kpis">
      ${kpi(`${n(res.wins)} / ${n(res.matches ?? totals.matches)}`, "Siege / Spiele", "wins")}${kpi(rate(res.win_rate), "Siegquote")}
      ${kpi(`${n(ext.legs?.won)} : ${n(ext.legs?.lost)}`, "Legs gewonnen : verloren")}${kpi(`${n(ext.sets?.won)} : ${n(ext.sets?.lost)}`, "Sets gewonnen : verloren")}
      ${kpi(durationText(totals.match_seconds?.sum), "Spielzeit")}${kpi(n(ext.matches_vs_bots), "Spiele gegen Bots")}</div>
    <h3>Wurfleistung (X01)</h3><div class="kpis">
      ${kpi(metricText(stats.average, ""), "3-Dart-Average (Punkte)", "average")}${kpi(metricText(stats.first9_average, ""), "First-9-Average (Punkte)")}
      ${kpi(n(vs.count_60_plus), "60+")}${kpi(n(vs.count_100_plus), "100+")}${kpi(n(vs.count_140_plus), "140+")}${kpi(n(vs.count_180 ?? stats.count_180), "180er")}
      ${kpi(rate(x01.bust_rate), "Bust-Quote")}${kpi(rate(ext.bull?.rate), "Bull-Quote")}</div>
    <h3>Checkout</h3><div class="kpis">
      ${kpi(rate(stats.checkout_rate), "Checkout-Quote (Legs)")}${kpi(rate(co.dart_rate), `Doppelquote${co.dart_attempts ? ` (${co.dart_hits}/${co.dart_attempts} Darts)` : ""}`)}
      ${kpi(n(x01.highest_finish), "Höchstes Finish (Punkte)")}${kpi(n(x01.best_leg_darts), "Bestes Leg (Darts)")}${kpi(metricText(x01.darts_per_leg, ""), "Darts je Leg")}</div>
    <h3>Average-Verlauf</h3>${lineChart([{ name: "", points: ext.average_history?.points ?? [] }], ext.average_history?.axis)}
    <div class="pair mt">
      <div><h3>Doppel im Checkout</h3>${doubles.length ? `<table><thead><tr><th>Feld</th><th>Versuche</th><th>Treffer</th><th>Quote</th></tr></thead><tbody>
        ${doubles.map(([f, d]) => `<tr><td>${esc(f)}</td><td>${n(d.attempts)}</td><td>${n(d.hits)}</td><td>${rate(d.rate)}</td></tr>`).join("")}</tbody></table>`
        : '<p class="dim">Noch keine Checkout-Versuche.</p>'}</div>
      <div><h3>Trefferverteilung</h3>${rings ? `<table><thead><tr><th>Bereich</th><th>Darts</th><th>Anteil</th></tr></thead><tbody>
        ${Object.entries(ringLabels).map(([k, label]) => `<tr><td>${label}</td><td>${n(rings[k])}</td><td>${ext.distribution.darts ? rate(rings[k] / ext.distribution.darts) : "–"}</td></tr>`).join("")}</tbody></table>`
        : '<p class="dim">Keine Daten.</p>'}</div></div>`;
}

function h2hMarkup(h) {
  const a = h.a.name, b = h.b.name;
  const table = `<thead><tr><th>Kennzahl</th><th>${esc(a)}</th><th>${esc(b)}</th></tr></thead>`;
  const elo = eloRow([h.a, h.b]);
  if (h.message || !h.matches?.total) {
    return `${elo ? `<table>${table}<tbody>${elo}</tbody></table>` : ""}
      <p class="empty">${esc(h.message || "Noch keine gemeinsamen Spiele im Zeitraum")}.</p>`;
  }
  const st = h.statistics ?? {};
  const row = (label, key, unit = "") => `<tr><td>${esc(label)}</td><td>${metricText(st.a?.[key], unit)}</td><td>${metricText(st.b?.[key], unit)}</td></tr>`;
  return `<div class="kpis" id="h2h-score">${kpi(`${n(h.matches.a_wins)} : ${n(h.matches.b_wins)}`, `Siege ${a} : ${b}`, "h2h-wins")}
      ${h.legs ? kpi(`${n(h.legs.a)} : ${n(h.legs.b)}`, "Legs") : ""}${h.sets ? kpi(`${n(h.sets.a)} : ${n(h.sets.b)}`, "Sets") : ""}
      ${kpi(n(h.matches.total), "Gemeinsame Spiele")}</div>
    <table>${table}<tbody>${elo}
      ${row("3-Dart-Average (Punkte)", "average")}${row("First-9-Average (Punkte)", "first9_average")}${row("Darts", "darts")}
      ${row("140+", "count_140_plus")}${row("180er", "count_180")}${row("Höchstes Finish (Punkte)", "highest_finish")}</tbody></table>
    <h3 class="mt">Average je gemeinsamem Spiel</h3>
    ${lineChart([{ name: a, points: h.average_history?.series?.a ?? [] }, { name: b, points: h.average_history?.series?.b ?? [] }], h.average_history?.axis)}
    <h3 class="mt">Letzte Spiele</h3><ul class="list">${(h.recent ?? []).map((m) => `<li><span class="grow">${esc(new Date(m.date).toLocaleDateString("de-DE"))}</span>
      <span>${m.winner === "a" ? esc(a) : m.winner === "b" ? esc(b) : "Andere"} gewinnt${m.result?.legs ? ` · Legs ${m.result.legs.a}:${m.result.legs.b}` : ""}</span></li>`).join("")}</ul>`;
}

function compareMarkup(c) {
  const rows = compareRows(c);
  const names = c.profiles.map((p) => p.name);
  return `<div class="tablewrap"><table id="compare-table"><thead><tr><th>Kennzahl</th>${names.map((x) => `<th>${esc(x)}</th>`).join("")}</tr></thead><tbody>
      ${eloRow(c.profiles)}
      ${rows.map((r) => `<tr data-metric="${esc(r.key)}"><td>${esc(r.label)}${r.unit && !["Anteil 0-1", "Aufnahmen"].includes(r.unit) ? ` <span class="dim">(${esc(r.unit)})</span>` : ""}</td>
        ${r.cells.map((cell) => `<td${cell.best ? ' class="best"' : ""}>${esc(cell.text)}${cell.best ? '<span class="sr"> (bester Wert)</span> ★' : ""}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    <p class="dim">★ = bester Wert. Werte nur aus beendeten Spielen; „–“ = keine Daten.</p>
    <h3 class="mt">Average-Verlauf</h3>
    ${lineChart(c.profiles.map((p) => ({ name: p.name, points: p.average_history?.points ?? [] })), c.profiles[0]?.average_history?.axis)}`;
}

export async function renderProfiles(view, id, _sub, { loadModes }) {
  setHTML(view, `<div class="page">${head("Profile & Statistik")}<p class="dim">Lade …</p></div>`);
  const page = $(".page", view);
  const [r, modes] = await Promise.all([api("GET", "/api/profiles?include_archived=true"), loadModes()]);
  if (!page.isConnected) return;
  const avatars = r.code === 200 ? r.data.avatars ?? [] : [];
  const all = r.code === 200 ? r.data.profiles : [];
  const archived = all.filter((p) => p.archived);
  const profiles = all.filter((p) => !p.archived);
  const current = profiles.find((p) => p.profile_id === id) ?? null;
  const preferred = currentRuleOptions(current?.prefs);
  const others = profiles.filter((p) => p.profile_id !== id);
  if (current && !others.some((p) => p.profile_id === P.opponent)) P.opponent = others[0]?.profile_id ?? null;
  for (const pid of [...P.compare]) if (!profiles.some((p) => p.profile_id === pid)) P.compare.delete(pid);

  const list = `<nav class="card plist-nav" aria-label="Profile"><h2>Profile</h2>${profiles.length ? profiles.map((p) => `<a class="plink" href="${routeHash("profile", p.profile_id)}"
      ${p.profile_id === id ? 'aria-current="page"' : ""}><span class="avatar" aria-hidden="true">${esc(avatarIcon(avatars, p.avatar) || p.name.slice(0, 1).toUpperCase())}</span><b>${esc(p.name)}</b></a>`).join("")
    : '<p class="empty">Noch keine Profile.</p>'}
    <form class="pnew mt" id="profile-new"><input class="input" name="name" maxlength="64" placeholder="Name" aria-label="Name des neuen Profils" autocomplete="off" required>
      <button type="submit" class="btn">+ Profil anlegen</button></form><p class="notice" id="profile-msg" role="alert"></p>
    ${archived.length ? `<details class="mt" id="profile-archived"><summary>Archiviert (${archived.length})</summary><ul class="list">${archived.map((p) => `<li><span>${esc(p.name)}</span>
      <button type="button" class="btn" data-unarchive="${esc(p.profile_id)}">Wiederherstellen</button></li>`).join("")}</ul></details>` : ""}</nav>`;
  const detail = current
    ? `<section class="card" aria-labelledby="pn" data-profile="${esc(current.profile_id)}"><h2 id="pn">${esc(current.name)}</h2>
        <details class="pedit"><summary>Profil bearbeiten</summary><form id="profile-rename" class="pnew mt">
          <input class="input" name="name" maxlength="64" value="${esc(current.name)}" aria-label="Neuer Name" autocomplete="off" required>
          <button type="submit" class="btn">Umbenennen</button><button type="button" class="btn danger" data-archive="${esc(current.profile_id)}">Archivieren</button></form>
          <p class="dim">Archivierte Profile erscheinen nicht mehr in der Auswahl; Statistik und Spiele bleiben erhalten.</p>
          <form id="profile-prefs" class="prefs mt" aria-label="Avatar und bevorzugte Einstellungen"><h3>Avatar und Vorlieben</h3>
            <label>Avatar <select class="input" name="avatar" id="pref-avatar">${avatarOptions(avatars, current.avatar)}</select></label>
            ${prefsMarkup(modes, preferred, DEFAULT_MODE)}
            <p class="dim">Bevorzugte Einstellungen gelten, wenn beim Spielstart „Bevorzugte Einstellungen“ gewählt wird.</p>
            <div class="acts"><button type="submit" class="btn primary">Speichern</button></div></form></details>
        <div class="acts"><a class="btn" href="${routeHash("streuung", "profil", current.profile_id)}">Streuung auswerten</a></div>
        ${periodSeg("profile")}
        <div id="profile-stats"><p class="dim mt">Lade Statistik …</p></div></section>
      <section class="card" aria-labelledby="hh"><h2 id="hh">Head-to-Head</h2>${others.length
        ? `<div class="seg" role="group" aria-label="Gegner">${others.map((p) => `<button type="button" data-opponent="${esc(p.profile_id)}" aria-pressed="${p.profile_id === P.opponent}">gegen ${esc(p.name)}</button>`).join("")}</div>
          <div id="h2h" class="mt"></div>` : '<p class="dim">Für ein Head-to-Head wird ein zweites Profil benötigt.</p>'}</section>`
    : `<section class="card" aria-labelledby="vg"><h2 id="vg">Vergleich</h2>
        <p class="dim">Spieler wählen (2 bis 8). Einzelstatistik: Profil links antippen.</p>
        <div class="chips" role="group" aria-label="Spieler für Vergleich">${profiles.map((p) => `<button type="button" class="chip" data-compare="${esc(p.profile_id)}" aria-pressed="${P.compare.has(p.profile_id)}">${esc(p.name)}</button>`).join("")}</div>
        <div class="mt">${periodSeg("compare")}</div><div id="compare" class="mt"></div></section>
      <section class="card" aria-labelledby="sv"><details id="history"><summary><h2 id="sv" class="inline">Spielverlauf</h2></summary>
        <ul class="list mt" id="history-list"><li class="dim">Lade …</li></ul></details></section>`;
  setHTML(page, `${head(current ? current.name : "Profile & Statistik")}<p class="dim">${esc(X01_STATS_SCOPE)}</p>
    <div class="prof">${list}<div class="pdetail">${detail}</div></div>`);

  const opened = new Set();
  let trainingData = null;
  let profileRequest = 0;
  const loadProfile = async () => {
    const request = ++profileRequest;
    const box = $("#profile-stats");
    const [s, milestones] = await Promise.all([
      api("GET", `/api/profiles/${q(current.profile_id)}/stats?${periodParam(P.period)}`),
      api("GET", `/api/profiles/${q(current.profile_id)}/milestones`),
    ]);
    if (request !== profileRequest || $("#profile-stats") !== box) return;
    trainingData = s.code === 200 ? s.data.training : null;
    if (box) setHTML(box, s.code === 200 ? profileMarkup(s.data) + eloMarkup(s.data.elo)
      + (milestones.code === 200 ? milestoneMarkup(milestones.data) : '<p class="notice">Meilensteine konnten nicht geladen werden.</p>')
      + trainingMarkup(trainingRows(s.data.training, modes))
      : '<p class="notice mt">Statistik konnte nicht geladen werden.</p>');
    if (s.code === 200 && opened) { for (const v of opened) box?.querySelector(`[data-goal-mode="${v}"]`)?.setAttribute("open", ""); if (opened.size) $("#training-goals")?.setAttribute("open", ""); }
  };
  const loadH2H = async () => {
    const box = $("#h2h");
    if (!box || !P.opponent) return;
    const s = await api("GET", `/api/stats/h2h?a=${q(current.profile_id)}&b=${q(P.opponent)}&${periodParam(P.period)}&limit=10`);
    if ($("#h2h") === box) setHTML(box, s.code === 200 ? h2hMarkup(s.data) : '<p class="notice">Head-to-Head konnte nicht geladen werden.</p>');
  };
  const loadCompare = async () => {
    const box = $("#compare");
    if (!box) return;
    const ids = profiles.map((p) => p.profile_id).filter((pid) => P.compare.has(pid));
    if (ids.length < 2) { setHTML(box, '<p class="dim">Mindestens zwei Spieler wählen.</p>'); return; }
    const s = await api("GET", `/api/stats/compare?profiles=${ids.map(q).join(",")}&${periodParam(P.period)}`);
    if ($("#compare") === box) setHTML(box, s.code === 200 ? compareMarkup(s.data) : '<p class="notice">Vergleich konnte nicht geladen werden.</p>');
  };
  const reload = () => (current ? Promise.all([loadProfile(), loadH2H()]) : loadCompare());
  // Spielverlauf wie bisherige Oberfläche: abgeschlossene Spiele, neueste zuerst; Ergebnisseite je Spiel.
  const loadHistory = async () => {
    const box = $("#history-list");
    if (!box || box.dataset.loaded) return;
    box.dataset.loaded = "1";
    const res = await api("GET", "/api/matches", undefined, 20000);
    if ($("#history-list") !== box) return;
    const games = res.code === 200 ? res.data.matches.filter((m) => ["BEENDET", "ABGEBROCHEN"].includes(m.status)).reverse().slice(0, 50) : null;
    setHTML(box, games === null ? '<li class="notice">Spielverlauf konnte nicht geladen werden.</li>'
      : games.length ? games.map((m) => `<li><a href="${routeHash("sieg", m.match_id)}">${esc(m.players.join(" · "))}</a>
        <span class="dim">${m.rules_version === "bull-off-v1" ? "Ausbullen · " : ""}${m.status === "BEENDET" ? "Beendet" : "Abgebrochen"}</span></li>`).join("") : '<li class="dim">Noch keine abgeschlossenen Spiele.</li>');
  };
  if ($("#pref-fields .targets")) bindTargets($("#pref-fields .targets"));
  $("#history")?.addEventListener("toggle", (e) => { if (e.target.open) loadHistory(); });

  const msg = (text) => { const n = $("#profile-msg"); if (n) n.textContent = text; };
  const save = async (path, method, body) => {
    const res = await api(method, path, body);
    if (res.code === 200 || res.code === 201) return res.data;
    msg(profileError(res));
    return null;
  };
  const flash = (form, text) => { const n = form.querySelector(".notice") ?? $("#profile-msg"); if (n) n.textContent = text; };
  page.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.target;
    if (form.id === "profile-prefs" && current) {
      const version = form.elements.namedItem("rules_version")?.value;
      const mode = prefModes(modes).find((m) => m.rules_version === version);
      const raw = Object.fromEntries([...form.querySelectorAll("[data-pref]")].map((i) => [i.dataset.pref, i.value]));
      const problem = mode?.form_id === MEASUREMENT ? targetProblem(raw) : "";
      if (problem) {
        $("#pref-fields .targets [role=status]").textContent = problem;
        return;
      }
      const body = { avatar: form.elements.namedItem("avatar").value,
        ...(mode ? prefsBody(version, raw, mode, { defaultVersion: DEFAULT_MODE, hadVersion: Boolean(current.prefs?.rules_version) }) : {}) };
      const row = await save(`/api/profiles/${q(current.profile_id)}`, "PATCH", body);
      if (row) { await renderProfiles(view, id, _sub, { loadModes }); const n = $("#profile-msg"); if (n) n.textContent = "Gespeichert."; }
      return;
    }
    if (form.dataset.goalForm && current) {
      const version = form.dataset.goalForm;
      const value = goalValue(form.elements.namedItem("metric").value, form.elements.namedItem("direction").value, form.elements.namedItem("target").value);
      if (!value) { flash(form, "Bitte Kennzahl und Zielwert prüfen."); return; }
      const res = await api("PATCH", `/api/profiles/${q(current.profile_id)}`, goalBody(version, value));
      if (res.code === 200) { opened.add(version); await loadProfile(); } else flash(form, res.code === 422 ? "Bitte Kennzahl und Zielwert prüfen." : "Die Änderung konnte nicht gespeichert werden.");
      return;
    }
    const name = form.elements.namedItem("name").value.trim();
    if (!name) return;
    if (form.id === "profile-new") {
      const row = await save("/api/profiles", "POST", { name });
      if (row) location.hash = routeHash("profile", row.profile_id);
    } else if (form.id === "profile-rename" && current) {
      const row = await save(`/api/profiles/${q(current.profile_id)}`, "PATCH", { name });
      if (row) renderProfiles(view, id, _sub, { loadModes });
    }
  });

  page.addEventListener("change", (event) => {
    const t = event.target;
    if (t.id === "pref-mode") {
      const mode = prefModes(modes).find((m) => m.rules_version === t.value);
      setHTML($("#pref-fields"), prefFieldsMarkup(mode, mode?.rules_version === preferred?.rules_version ? preferred : {}));
      if ($("#pref-fields .targets")) bindTargets($("#pref-fields .targets"));
    } else if (t.name === "metric" && t.closest("[data-goal-form]")) {
      const goalForm = t.closest("[data-goal-form]");
      const row = trainingRows(trainingData, modes).find((r) => r.version === goalForm.dataset.goalForm);
      const m = row?.metrics?.[t.value];
      const input = goalForm.elements.namedItem("target");
      if (m) { input.min = m.min; input.max = m.max; input.step = m.step; }
    }
  });
  page.addEventListener("click", async (event) => {
    const del = event.target.closest("[data-goal-delete]");
    if (del && current) {
      const version = del.dataset.goalDelete;
      const res = await api("PATCH", `/api/profiles/${q(current.profile_id)}`, goalBody(version, null));
      if (res.code === 200) { opened.add(version); await loadProfile(); } else flash(del.closest("form"), "Die Änderung konnte nicht gespeichert werden.");
      return;
    }
    const arch = event.target.closest("[data-archive]");
    const unarch = event.target.closest("[data-unarchive]");
    if (arch && current) {
      if (!await ask("Profil archivieren?", `„${current.name}“ erscheint nicht mehr in der Auswahl. Statistik und Spiele bleiben erhalten; Wiederherstellen ist jederzeit möglich.`, "Archivieren", { danger: true })) return;
      if (await save(`/api/profiles/${q(current.profile_id)}`, "PATCH", { archived: true })) location.hash = routeHash("profile");
      return;
    }
    if (unarch) {
      if (await save(`/api/profiles/${q(unarch.dataset.unarchive)}`, "PATCH", { archived: false })) location.hash = routeHash("profile", unarch.dataset.unarchive);
      return;
    }
    const period = event.target.closest("[data-period]");
    const opp = event.target.closest("[data-opponent]");
    const cmp = event.target.closest("[data-compare]");
    if (period) {
      P.period = period.dataset.period;
      for (const node of page.querySelectorAll("[data-period]")) node.setAttribute("aria-pressed", String(node.dataset.period === P.period));
      reload();
    } else if (opp) {
      P.opponent = opp.dataset.opponent;
      for (const node of page.querySelectorAll("[data-opponent]")) node.setAttribute("aria-pressed", String(node === opp));
      loadH2H();
    } else if (cmp) {
      const pid = cmp.dataset.compare;
      if (P.compare.has(pid)) P.compare.delete(pid);
      else if (P.compare.size < 8) P.compare.add(pid);
      cmp.setAttribute("aria-pressed", String(P.compare.has(pid)));
      loadCompare();
    }
  });
  await reload();
}
