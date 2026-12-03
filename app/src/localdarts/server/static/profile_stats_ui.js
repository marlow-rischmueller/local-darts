import { modeLabel } from "./modes/index.js";
import { X01_STATS_SCOPE } from "./modes/x01.js";

const number = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("de-DE", { style: "percent", maximumFractionDigits: 2 });
const date = new Intl.DateTimeFormat("de-DE", { dateStyle: "medium" });
const sessionDate = new Intl.DateTimeFormat("de-DE", { dateStyle: "medium", timeStyle: "medium" });
const format = (value) => value == null ? "–" : number.format(value);
const rate = (value) => value == null ? "–" : percent.format(value);

function duration(value) {
  if (value == null) return "–";
  if (value < 60) return `${format(value)} s`;
  const seconds = Math.round(value);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  return hours ? `${format(hours)} h ${minutes} min` : `${minutes} min ${seconds % 60} s`;
}

const LABELS = {
  average: "Average", points: "Punkte", marks: "Marks", targets: "Ziele", darts: "Darts", hits: "Treffer",
  lives: "Leben", attempts: "Versuche", successes: "Erfolge", success_rate: "Erfolgsquote",
  hit_rate: "Trefferquote", best: "Bestwert",
};
const metricLabel = (name) => name.split(".").map((part) => LABELS[part] ?? part).join(" · ");
const metricValue = (name, value) => name.endsWith("_rate") && value != null ? rate(value / 100) : format(value);
const DIRECTIONS = { gte: "≥", lte: "≤" };

function svgNode(tag, attrs = {}) {
  // Namensraum vom HTML-Parser übernehmen: keine URL im Quelltext (Offline-Regel).
  const probe = document.createElement("div");
  probe.insertAdjacentHTML("beforeend", "<svg></svg>");
  const node = document.createElementNS(probe.firstChild.namespaceURI, tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  return node;
}

function trendChart(el, { metric, points }) {
  if (!points.length) return null;
  const figure = el("figure", "profile-stats-trend");
  figure.append(el("figcaption", "", `${metricLabel(metric)} je Partie`));
  const svg = svgNode("svg", { viewBox: "0 0 360 76", role: "img", "aria-label": `Verlauf ${metricLabel(metric)}` });
  const first = Date.parse(points[0].date);
  const last = Date.parse(points.at(-1).date);
  let low = points[0].value;
  let high = low;
  for (const { value } of points) {
    low = Math.min(low, value);
    high = Math.max(high, value);
  }
  const coords = points.map(({ date: at, value }) => [
    last === first ? 180 : 6 + 348 * (Date.parse(at) - first) / (last - first),
    high === low ? 38 : 70 - 64 * (value - low) / (high - low),
  ]);
  if (coords.length > 1) svg.append(svgNode("polyline", { points: coords.map((point) => point.join(",")).join(" ") }));
  for (const [index, [cx, cy]] of coords.entries()) {
    const { date: at, value } = points[index];
    const dot = svgNode("circle", { cx, cy, r: 3 });
    const title = svgNode("title");
    title.textContent = `${date.format(new Date(at))} · ${metricValue(metric, value)}`;
    dot.append(title);
    svg.append(dot);
  }
  const dates = el("div", "profile-stats-dates");
  if (last !== first) dates.append(el("span", "", date.format(first)));
  dates.append(el("span", "", `${date.format(last)} · ${metricValue(metric, points.at(-1).value)}`));
  figure.append(svg, dates);
  return figure;
}

function tiles(el, entries) {
  const grid = el("dl", "profile-stats-tiles");
  for (const [label, value, detail] of entries) {
    const tile = el("div");
    tile.append(el("dt", "", label), el("dd", "", value));
    if (detail) tile.append(el("dd", "dim", detail));
    grid.append(tile);
  }
  return grid;
}

function totalTiles(el, totals) {
  return tiles(el, [
    ["Partien", format(totals.matches)], ["Siege", format(totals.wins)],
    ["Legs", format(totals.legs)], ["Darts", format(totals.darts)],
    ["Spielzeit", duration(totals.match_seconds.sum), `Ø ${duration(totals.match_seconds.average)}`],
    ["Leg-Zeit", duration(totals.leg_seconds.sum), `Ø ${duration(totals.leg_seconds.average)}`],
  ]);
}

function table(el, heading, headers, rows) {
  const table = el("table", "profile-stats-table");
  table.append(el("caption", "", heading));
  const head = el("thead");
  const header = el("tr");
  for (const column of headers) {
    const cell = el("th", "", column);
    cell.scope = "col";
    header.append(cell);
  }
  head.append(header);
  const body = el("tbody");
  for (const [label, ...values] of rows) {
    const row = el("tr");
    const cell = el("th", "", label);
    cell.scope = "row";
    row.append(cell, ...values.map((value) => el("td", "", value)));
    body.append(row);
  }
  table.append(head, body);
  return table;
}

function x01Details(el, metrics) {
  const index = metrics.single_dart_averages;
  const doubles = metrics.double_estimate;
  const cards = tiles(el, [
    ["3-Dart-Average", format(metrics.average)], ["First 9", format(metrics.first9_average)],
    ["Single-Dart-Average", [index[1], index[2], index[3]].map(format).join(" / "), "Dart 1 / 2 / 3"],
    ["Average bis Rest 170", format(metrics.average_to_170)],
    ["Ø Darts je Leg", format(metrics.darts_per_leg)],
    ["Kürzestes / längstes gewonnenes Leg", `${format(metrics.best_leg_darts)} / ${format(metrics.worst_leg_darts)} Darts`],
    ["Checkout-Quote", rate(metrics.checkout_rate), `${format(metrics.legs_won)} von ${format(metrics.checkout_chances)} Aufnahmen`],
    ["Höchstes Checkout", format(metrics.highest_finish)],
    ["100+ / 140+ / 180", [metrics.count_100, metrics.count_140, metrics.count_180].map(format).join(" / ")],
    ["Bust-Quote", rate(metrics.bust_rate), `${format(metrics.busts)} Busts`],
    ["Doppelquote (Schätzung)", rate(doubles.rate), `${format(doubles.hits)} Treffer bei ${format(doubles.attempts)} Versuchen`],
  ]);
  const details = [cards];
  if (metrics.top_fields.length) {
    details.push(table(el, "Top-Felder", ["Feld", "Treffer"],
      metrics.top_fields.map(({ field, count }) => [field, format(count)])));
  }
  if (metrics.top_checkout_doubles.length) {
    details.push(table(el, "Top Checkout-Doppel", ["Doppel", "Checkouts"],
      metrics.top_checkout_doubles.map(({ field, count }) => [field, format(count)])));
  }
  return details;
}

export function createProfileStatsUI({ $, api, el, show, loadModes, modes }) {
  const dialog = $("profile-stats-dialog");
  const mode = $("profile-stats-mode");
  const period = $("profile-stats-period");
  const content = $("profile-stats-content");
  const status = (message) => show($("profile-stats-status"), message);
  const statsButton = $("profile-stats-open");
  const summary = $("profile-stats-summary");
  const history = $("profile-stats-history");
  let profileId;
  let requestId = 0;
  let data;
  let closeEditor;

  function button(label, type = "button") {
    const node = el("button", "", label);
    node.type = type;
    return node;
  }

  function goalCard(version, { goal, progress, goal_metrics: metrics }) {
    const card = el("div", "profile-goal");
    const edit = button(goal ? "Ziel bearbeiten" : "Ziel setzen");
    edit.dataset.goalMode = version;
    if (goal) {
      const { metric, direction, target } = goal;
      card.append(el("strong", "", `${metricLabel(metric)} ${DIRECTIONS[direction]} ${metricValue(metric, target)}`));
      if (progress) {
        const bar = el("progress");
        bar.max = 1;
        bar.value = progress.fraction;
        bar.setAttribute("aria-label", `Zielfortschritt · ${metricLabel(metric)}`);
        card.append(bar, el("p", "dim",
          `Zuletzt ${metricValue(metric, progress.latest)} · Bester Wert ${metricValue(metric, progress.best)}`));
        if (progress.achieved) card.append(el("p", "", "Ziel erreicht"));
      } else {
        card.append(el("p", "dim", "Kein Messwert für dieses Ziel im gewählten Zeitraum."));
      }
    }
    card.append(edit);
    edit.addEventListener("click", () => {
      closeEditor?.();
      const form = el("form", "profile-goal-form");
      const metric = el("select");
      const direction = el("select");
      const target = el("input");
      const message = el("p", "notice");
      message.setAttribute("role", "status");
      message.hidden = true;
      metric.id = "profile-goal-metric";
      target.id = "profile-goal-target";
      for (const key of Object.keys(metrics)) {
        const option = el("option", "", metricLabel(key));
        option.value = key;
        metric.append(option);
      }
      for (const [key, symbol] of Object.entries(DIRECTIONS)) {
        const option = el("option", "", symbol);
        option.value = key;
        direction.append(option);
      }
      target.type = "number";
      target.required = true;
      if (goal) {
        metric.value = goal.metric;
        direction.value = goal.direction;
        target.value = goal.target;
      }
      const fields = el("div", "profile-goal-fields");
      for (const [label, control] of [["Kennzahl", metric], ["Richtung", direction], ["Zielwert", target]]) {
        const field = el("label", "", label);
        field.append(control);
        fields.append(field);
      }
      function updateTarget() {
        Object.assign(target, metrics[metric.value]);
        target.parentElement.firstChild.textContent = metric.value.endsWith("_rate") ? "Zielwert (%)" : "Zielwert";
      }
      updateTarget();
      metric.addEventListener("change", updateTarget);
      const save = button("Speichern", "submit");
      const cancel = button("Abbrechen");
      const actions = el("div", "profile-goal-actions");
      actions.append(save, cancel);
      cancel.addEventListener("click", () => {
        closeEditor();
        edit.focus();
      });
      const pid = profileId;
      async function submit(value) {
        if (save.disabled) return;
        const buttons = actions.querySelectorAll("button");
        for (const action of buttons) action.disabled = true;
        show(message, "");
        const path = `/api/profiles/${encodeURIComponent(pid)}`;
        const result = await api("PATCH", path, { prefs: { training_goals: { [version]: value } } }).catch(() => null);
        if (!dialog.open || profileId !== pid) return;
        if (result?.code === 200) {
          await load();
          if (dialog.open && profileId === pid) content.querySelector(`[data-goal-mode="${version}"]`)?.focus();
          return;
        }
        show(message, result?.code === 422 ? "Bitte prüfe Kennzahl und Zielwert." : "Die Änderung konnte nicht gespeichert werden.");
        for (const action of buttons) action.disabled = false;
      }
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        submit({ metric: metric.value, direction: direction.value, target: target.valueAsNumber });
      });
      if (goal) {
        const remove = button("Ziel löschen");
        remove.addEventListener("click", () => submit(null));
        actions.append(remove);
      }
      form.append(fields, actions, message);
      edit.replaceWith(form);
      closeEditor = () => {
        form.replaceWith(edit);
        closeEditor = null;
      };
      target.focus();
    });
    return card;
  }

  function renderHistory(data, catalog) {
    const modes = Object.entries(data.training);
    const visible = modes.filter(([, result]) => mode.value !== "all" || result.goal || result.history.length);
    if (!visible.length) {
      status("Wähle einen Trainingsmodus, um den Verlauf zu sehen oder ein Ziel zu setzen.");
      return;
    }
    for (const [version, result] of visible) {
      const section = el("section", "profile-stats-section");
      section.append(el("h3", "", catalog.get(version) ?? version), goalCard(version, result));
      if (result.history.length) {
        section.append(table(el, "Beendete Partien", ["Datum", "Dauer", metricLabel(result.history[0].metric)],
          result.history.map(({ ended_at, active_s, metric, value }) =>
            [sessionDate.format(new Date(ended_at)), duration(active_s), metricValue(metric, value)])));
      } else {
        section.append(el("p", "dim", "Keine beendeten Partien für diese Auswahl."));
      }
      content.append(section);
    }
  }

  function render() {
    if (!data) return;
    closeEditor = null;
    content.replaceChildren();
    status("");
    const catalog = new Map(modes().map((entry) => [entry.rules_version, modeLabel(entry)]));
    if (history.checked) {
      renderHistory(data, catalog);
      return;
    }
    if (mode.value === "all" || mode.value === "x01-v1") content.append(el("p", "dim", X01_STATS_SCOPE));
    if (!data.totals.matches) {
      status("Keine beendeten Partien für diese Auswahl.");
      return;
    }
    const all = mode.value === "all";
    const results = Object.entries(data.modes);
    if (all) content.append(totalTiles(el, data.totals));
    for (const [version, result] of results) {
      const section = el("section", "profile-stats-section");
      section.append(el("h3", "", catalog.get(version) ?? version));
      if (!all || results.length > 1) section.append(totalTiles(el, result.totals));
      const trend = trendChart(el, result.trend);
      if (trend) section.append(trend);
      if (version === "x01-v1") {
        section.append(...x01Details(el, result.metrics));
      } else {
        const rows = Object.entries(result.metrics).map(([key, { sum, average, best }]) => [
          metricLabel(key), ...[sum, average, best].map((value) => metricValue(key, value)),
        ]);
        if (rows.length) section.append(table(el, "Kennzahlen", ["Kennzahl", "Summe", "Ø", "Höchstwert"], rows));
      }
      content.append(section);
    }
  }

  async function load() {
    const id = ++requestId;
    const params = new URLSearchParams({ mode: mode.value });
    if (period.value) params.set("from", new Date(Date.now() - Number(period.value) * 86400000).toISOString());
    closeEditor = null;
    content.replaceChildren();
    data = null;
    status("Statistik wird geladen …");
    const path = `/api/profiles/${encodeURIComponent(profileId)}/stats?${params}`;
    const [result] = await Promise.all([api("GET", path).catch(() => null), loadModes()]);
    if (!dialog.open || requestId !== id) return;
    const value = mode.value;
    const options = modes().map((entry) => {
      const option = el("option", "", modeLabel(entry));
      option.value = entry.rules_version;
      return option;
    });
    mode.replaceChildren(mode.options[0], ...options);
    mode.value = value;
    if (result?.code === 200) {
      data = result.data;
      render();
    }
    else status("Statistik konnte nicht geladen werden.");
  }

  mode.addEventListener("change", load);
  period.addEventListener("change", load);
  summary.addEventListener("change", render);
  history.addEventListener("change", render);
  $("profile-stats-close").addEventListener("click", () => dialog.close());
  return {
    open(profile) {
      profileId = profile.profile_id;
      $("profile-stats-title").textContent = `Statistik · ${profile.name}`;
      mode.value = "all";
      period.value = "";
      summary.checked = true;
      statsButton.focus();
      dialog.showModal();
      return load();
    },
  };
}
