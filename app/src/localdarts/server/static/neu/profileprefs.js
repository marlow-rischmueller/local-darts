/* U-Neu: Profil-Avatar, bevorzugte Einstellungen (prefs) und Trainingsziele (prefs.training_goals).
   Gleiche Server-Schnittstelle wie die bisherige Oberfläche: PATCH /api/profiles/{id} {avatar, prefs}; Ziele stehen in
   GET /api/profiles/{id}/stats unter „training“. Hier nur reine Logik und Markup. */
import { fieldDefaults } from "./model.js";
import { MEASUREMENT, targetMarkup } from "./targets.js";
import { esc } from "./ui.js";

const LABELS = {
  average: "Average", points: "Punkte", marks: "Marks", targets: "Ziele", darts: "Darts", hits: "Treffer",
  lives: "Leben", attempts: "Versuche", successes: "Erfolge", success_rate: "Erfolgsquote", hit_rate: "Trefferquote", best: "Bestwert",
};
export const DIRECTIONS = Object.freeze({ gte: "mindestens (≥)", lte: "höchstens (≤)" });
export const metricLabel = (name) => String(name).split(".").map((part) => LABELS[part] ?? part).join(" · ");
const number = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 2 });
export const metricValue = (name, value) => (value === null || value === undefined ? "–" : `${number.format(value)}${String(name).endsWith("_rate") ? " %" : ""}`);

/* Ziel als Satz: „Erfolgsquote mindestens (≥) 40 %“ */
export const goalText = (goal) => (goal ? `${metricLabel(goal.metric)} ${DIRECTIONS[goal.direction] ?? goal.direction} ${metricValue(goal.metric, goal.target)}` : "Kein Ziel gesetzt");

/* Anfragekörper: Ziel setzen (value) bzw. löschen (null). */
export const goalBody = (version, value) => ({ prefs: { training_goals: { [version]: value } } });

export function goalValue(metric, direction, target) {
  const n = String(target ?? "").trim() === "" ? NaN : Number(target);
  if (!metric || !Object.hasOwn(DIRECTIONS, direction) || !Number.isFinite(n)) return null;
  return { metric, direction, target: n };
}

/* Zeilen für „Trainingsziele“: je Trainingsmodus aus stats.training; Namen aus dem Modikatalog. */
export function trainingRows(training, modes) {
  const names = new Map((modes ?? []).map((m) => [m.rules_version, m.name]));
  return Object.entries(training ?? {}).map(([version, result]) => ({
    version, name: names.get(version) ?? version, goal: result.goal ?? null, progress: result.progress ?? null,
    metrics: result.goal_metrics ?? {}, partien: (result.history ?? []).length,
  })).sort((a, b) => (Number(Boolean(b.goal)) - Number(Boolean(a.goal))) || a.name.localeCompare(b.name, "de"));
}

function targetAttrs(metrics, metric) {
  const m = metrics[metric] ?? {};
  return `min="${esc(m.min ?? 0)}" max="${esc(m.max ?? 100000)}" step="${esc(m.step ?? 1)}"`;
}

export function trainingMarkup(rows) {
  if (!rows.length) return "";
  return `<details class="goals mt" id="training-goals"><summary><h3 class="inline">Trainingsziele</h3></summary>
    <p class="dim">Pro Trainingsmodus ein Ziel. Der Fortschritt nutzt die beendeten Partien im gewählten Zeitraum.</p>${rows.map((r) => {
    const first = Object.keys(r.metrics)[0] ?? "";
    const metric = r.goal?.metric ?? first;
    return `<details class="goal" data-goal-mode="${esc(r.version)}"><summary><span>${esc(r.name)}</span><span class="dim">${esc(goalText(r.goal))}</span></summary>
      ${r.progress ? `<progress max="1" value="${esc(r.progress.fraction)}" aria-label="Zielfortschritt ${esc(r.name)}"></progress>
        <p class="dim">Zuletzt ${esc(metricValue(metric, r.progress.latest))} · Bester Wert ${esc(metricValue(metric, r.progress.best))}${r.progress.achieved ? " · Ziel erreicht" : ""}</p>`
      : r.goal ? '<p class="dim">Kein Messwert für dieses Ziel im Zeitraum.</p>' : ""}
      <form class="goalform" data-goal-form="${esc(r.version)}">
        <label>Kennzahl <select class="input" name="metric">${Object.keys(r.metrics).map((k) => `<option value="${esc(k)}" ${k === metric ? "selected" : ""}>${esc(metricLabel(k))}</option>`).join("")}</select></label>
        <label>Richtung <select class="input" name="direction">${Object.entries(DIRECTIONS).map(([k, t]) => `<option value="${k}" ${k === (r.goal?.direction ?? "gte") ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label>Zielwert <input class="input" name="target" type="number" required ${targetAttrs(r.metrics, metric)} value="${esc(r.goal?.target ?? "")}"></label>
        <div class="acts"><button type="submit" class="btn primary">Speichern</button>
          ${r.goal ? `<button type="button" class="btn danger" data-goal-delete="${esc(r.version)}">Ziel löschen</button>` : ""}</div>
        <p class="notice" role="alert"></p></form></details>`;
  }).join("")}</details>`;
}

/* Bevorzugte Einstellungen: Modus + dessen Regelfelder (wie writeRules/readRules der bisherigen Oberfläche). */
export const prefModes = (modes) => (modes ?? []).filter((m) => m.rules_version !== "bull-off-v1");

export function prefFieldsMarkup(mode, prefs) {
  if (!mode) return "";
  if (mode.form_id === MEASUREMENT) {
    return targetMarkup({ ...fieldDefaults(mode), ...prefs }, "data-pref");
  }
  return mode.fields.map((f) => {
    const value = prefs?.[f.name] ?? f.default;
    const id = `pf-${f.name}`;
    if (f.choices) {
      return `<label for="${id}">${esc(f.label)}<select class="input" id="${id}" data-pref="${esc(f.name)}" data-type="${esc(f.type)}">${f.choices.map((c) =>
        `<option value="${esc(JSON.stringify(c.value))}" ${c.value === value ? "selected" : ""}>${esc(c.label)}</option>`).join("")}</select></label>`;
    }
    if (f.type === "integer") {
      return `<label for="${id}">${esc(f.label)}<input class="input" id="${id}" type="number" data-pref="${esc(f.name)}" data-type="integer"
        min="${esc(f.minimum ?? 0)}" ${f.maximum != null ? `max="${esc(f.maximum)}"` : ""} value="${esc(value)}"></label>`;
    }
    return `<label for="${id}">${esc(f.label)}<input class="input" id="${id}" data-pref="${esc(f.name)}" data-type="${esc(f.type)}" value="${esc(value)}"></label>`;
  }).join("");
}

export function prefsMarkup(modes, prefs, defaultVersion) {
  const list = prefModes(modes);
  if (!list.length) return "";
  const version = list.some((m) => m.rules_version === prefs?.rules_version) ? prefs.rules_version : defaultVersion ?? list[0].rules_version;
  return `<label>Bevorzugter Modus <select class="input" id="pref-mode" name="rules_version">${list.map((m) =>
    `<option value="${esc(m.rules_version)}" ${m.rules_version === version ? "selected" : ""}>${esc(m.name)}</option>`).join("")}</select></label>
    <div class="prefgrid" id="pref-fields">${prefFieldsMarkup(list.find((m) => m.rules_version === version), prefs)}</div>`;
}

/* values: {name: Rohwert (Text)}; Ergebnis wie bisher: prefs mit rules_version + Feldern; Standardmodus ohne frühere Vorgabe weglassen. */
export function prefsBody(version, rawValues, mode, { defaultVersion, hadVersion }) {
  const prefs = { rules_version: version };
  for (const f of mode?.fields ?? []) {
    if (!Object.hasOwn(rawValues, f.name)) continue;
    const raw = rawValues[f.name];
    prefs[f.name] = f.type === "integer" ? Number(raw) : f.choices ? (() => { try { return JSON.parse(raw); } catch { return raw; } })() : raw;
  }
  if (version === defaultVersion && !hadVersion) delete prefs.rules_version;
  return { prefs };
}

export const avatarIcon = (avatars, key) => (avatars ?? []).find((a) => a.key === key)?.icon ?? "";
export const avatarOptions = (avatars, current) => (avatars ?? []).map((a) =>
  `<option value="${esc(a.key)}" ${a.key === current ? "selected" : ""}>${esc(a.icon)} ${esc(a.label)}</option>`).join("");
