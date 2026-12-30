import { esc } from "./ui.js";
import { routeHash } from "./model.js";
import { boardMarkup } from "../board.js";
import { fieldOutline } from "./fieldnav.js";

export function newAimGoal(before, state, started) {
  const display = state.presentation;
  if (state.status !== "LAEUFT" || display?.arcade?.type !== "aim") return null;
  if (!before && !started) return null;
  return display.goal && display.goal !== before?.presentation?.goal ? display.goal : null;
}

export function canReviewResult(presentation) {
  return Boolean(presentation?.can_correct_finished && (presentation.split_single_rings || presentation.show_result_correction));
}

export function resultCorrection(state) {
  if (!state.session_active || state.status !== "BEENDET" || !canReviewResult(state.presentation)) return "";
  const visits = new Map(state.darts.filter((dart) => !dart.removed).map((dart) => [dart.visit_id, dart.player]));
  if (!visits.size) return "";
  return `<details id="result-correction"><summary class="btn">Darts korrigieren</summary><ul>${[...visits].reverse().map(([id, player]) =>
    `<li><a class="btn" href="${routeHash("spiel", state.match_id, id)}">Aufnahme ${Number(id.slice(1))} · ${esc(player)}</a></li>`).join("")}</ul></details>`;
}

export function dartFeedback(slots, label = "Schatzhinweise") {
  const hints = slots.filter((slot) => slot.effect && !slot.voided);
  if (!hints.length) return "";
  return `<ol class="dart-feedback" aria-label="${esc(label)}">${hints.map(({ index, effect }) =>
    `<li><span>Dart ${index + 1}</span> ${esc(effect)}</li>`).join("")}</ol>`;
}

const FLEET_STAGES = ["SEGMENT", "D", "SO", "T", "SI"];
const FLEET_RINGS = ["Segment", "Double", "Äußeres Single", "Triple", "Inneres Single"];
const FLEET_STATUS = { hit: "Treffer", water: "Wasser", sighted: "Schiff gesichtet", sunk: "Versenkt", revealed: "Aufgedeckt" };

export function battleshipFields(fleet) {
  return fleet.fields.map(({ segment, stage, status }) => {
    const ring = segment === 25 ? (stage === 2 ? "DB" : "SB") : FLEET_STAGES[stage];
    const label = segment === 25 ? (stage === 2 ? "Bull" : "25") : `${FLEET_RINGS[stage]} ${segment}`;
    return `<path data-fleet-status="${esc(status)}" d="${fieldOutline({ ring, number: segment })}" fill-rule="evenodd">
      <title>${esc(label)} · ${esc(FLEET_STATUS[status])}</title></path>`;
  }).join("");
}

export function battleshipSunk(fleet) {
  return fleet.sunk.length ? `${fleet.sunk.join(", ")} versenkt` : "";
}

export function battleshipLegend(fleets) {
  const statuses = new Set(fleets.flatMap(({ fields }) => fields.map(({ status }) => status)));
  if (!statuses.size) return "";
  return `<ul class="fleet-legend" aria-label="Board-Markierungen">${Object.entries(FLEET_STATUS)
    .filter(([status]) => statuses.has(status))
    .map(([status, label]) => `<li data-fleet-key="${status}">${label}</li>`).join("")}</ul>`;
}

export function battleshipBoards(fleets, activeTarget = null) {
  const others = fleets.filter(({ owner }) => owner !== activeTarget);
  if (!others.length) return "";
  return `<div class="fleet-boards">${others.map((fleet, i) => {
    const label = `Flotte ${fleet.owner}`;
    const sunk = battleshipSunk(fleet);
    return `<figure class="fleet-board" data-fleet="${esc(fleet.owner)}">
      ${boardMarkup({ id: `fleet-board-${i}`, label, arcadeOverlay: true, overlayMarkup: battleshipFields(fleet) })}
      <figcaption>${esc(label)}${sunk ? `<small>${esc(sunk)}</small>` : ""}</figcaption></figure>`;
  }).join("")}</div>`;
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
