import { esc } from "./ui.js";
import { routeHash } from "./model.js";

export function resultCorrection(state) {
  if (!state.session_active || state.status !== "BEENDET" || !state.presentation?.can_correct_finished || !state.presentation.split_single_rings) return "";
  const visits = new Map(state.darts.filter((dart) => !dart.removed).map((dart) => [dart.visit_id, dart.player]));
  if (!visits.size) return "";
  return `<details id="result-correction"><summary class="btn">Darts korrigieren</summary><ul>${[...visits].reverse().map(([id, player]) =>
    `<li><a class="btn" href="${routeHash("spiel", state.match_id, id)}">Aufnahme ${Number(id.slice(1))} · ${esc(player)}</a></li>`).join("")}</ul></details>`;
}

export function dartFeedback(slots) {
  const hints = slots.filter((slot) => slot.effect && !slot.voided);
  if (!hints.length) return "";
  return `<ol class="dart-feedback" aria-label="Schatzhinweise">${hints.map(({ index, effect }) =>
    `<li><span>Dart ${index + 1}</span> ${esc(effect)}</li>`).join("")}</ol>`;
}

export function bingoGrid(fields, marked) {
  if (!fields || !marked) return "";
  return `<span class="bingo-grid" role="list" aria-label="Bingo-Karte">${fields.map((field) => {
    const hit = marked.includes(field);
    return `<span role="listitem" data-field="${esc(field)}"${hit ? ' class="marked"' : ""}
      aria-label="${esc(field)} ${hit ? "markiert" : "offen"}">${esc(field)}${hit ? ' <span aria-hidden="true">✓</span>' : ""}</span>`;
  }).join("")}</span>`;
}

export function golfScorecard(presentation, names) {
  const cards = presentation?.cards;
  const count = cards?.[names[0]]?.holes?.length;
  if (!count) return "";
  const tables = [];
  for (let start = 0; start < count; start += 9) {
    const holes = Array.from({ length: 9 }, (_, i) => start + i + 1);
    const header = holes.map((hole) => `<th scope="col" data-hole="${hole}" aria-label="Bahn ${hole}">${hole}</th>`).join("");
    const rows = names.map((name) => {
      const cells = holes.map((hole) => `<td data-hole="${hole}">${esc(cards[name].holes[hole - 1] ?? "–")}</td>`).join("");
      return `<tr data-player="${esc(name)}"><th scope="row" title="${esc(name)}">${esc(name)}</th>${cells}</tr>`;
    });
    tables.push(`<table aria-label="Schläge auf Bahn ${holes[0]} bis ${holes.at(-1)}">
      <thead><tr><th scope="col">Bahn</th>${header}</tr></thead><tbody>${rows.join("")}</tbody></table>`);
  }
  return `<div class="golf-scorecard">${tables.join("")}</div>`;
}
