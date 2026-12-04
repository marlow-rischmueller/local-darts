import { esc } from "./ui.js";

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
