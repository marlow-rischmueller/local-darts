/* U-Neu: Liniendiagramm als SVG-Text (rein, ohne DOM). DESIGN.md: Achsen mit Titel und Einheit, gerundete Werte,
   Reihen nicht nur per Farbe unterscheidbar (eigene Punktform + Legende mit Form und Name), leere Daten als Klartext. */
import { escapeHTML as esc } from "../board.js";
import { niceTicks } from "./model.js";

export const EMPTY_TEXT = "Noch keine Spiele im Zeitraum.";
const SHAPES = ["circle", "square", "triangle", "diamond"];

const dateLabel = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", timeZone: "UTC" });
};
const num = (v) => Number(v).toLocaleString("de-DE", { maximumFractionDigits: 1 });

function marker(shape, x, y, title) {
  const t = `<title>${esc(title)}</title>`;
  const f = (n) => n.toFixed(1);
  if (shape === "square") return `<rect x="${f(x - 4)}" y="${f(y - 4)}" width="8" height="8">${t}</rect>`;
  if (shape === "triangle") return `<path d="M ${f(x)} ${f(y - 5)} L ${f(x + 5)} ${f(y + 4)} L ${f(x - 5)} ${f(y + 4)} Z">${t}</path>`;
  if (shape === "diamond") return `<path d="M ${f(x)} ${f(y - 5)} L ${f(x + 5)} ${f(y)} L ${f(x)} ${f(y + 5)} L ${f(x - 5)} ${f(y)} Z">${t}</path>`;
  return `<circle cx="${f(x)}" cy="${f(y)}" r="4">${t}</circle>`;
}

/* series: [{name, points: [{date, value}]}]; axis: {x, y, x_unit, y_unit} (STAT2) – Punkte in Spielreihenfolge. */
export function lineChart(series, axis = {}) {
  const list = (series ?? []).map((s) => ({ ...s, points: (s.points ?? []).filter((p) => Number.isFinite(p.value)) }))
    .filter((s) => s.points.length);
  if (!list.length) return `<p class="empty">${EMPTY_TEXT}</p>`;
  const yTitle = axis.y ?? "Wert";
  const xTitle = axis.x ?? "Spiel";
  const W = 640, H = 300, L = 60, R = 18, T = 16, B = 78;
  const values = list.flatMap((s) => s.points.map((p) => p.value));
  const ticks = niceTicks(axis.by_match ? Math.min(...values) : Math.min(0, ...values), Math.max(...values));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  // Gemeinsame x-Achse: alle Spiele nach Datum, damit Reihen im Vergleich zeitlich übereinanderliegen.
  const labels = axis.by_match
    ? Array.from({ length: Math.max(...list.map((s) => s.points.length)) }, (_, i) => String(i + 1))
    : [...new Set(list.flatMap((s) => s.points.map((p) => p.date)))].sort();
  const positions = new Map(labels.map((label, i) => [label, i]));
  const x = (label) => L + (labels.length === 1 ? (W - L - R) / 2 : positions.get(label) * (W - L - R) / (labels.length - 1));
  const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo || 1));
  const every = Math.max(1, Math.ceil(labels.length / 6));
  const midY = (H - B + T) / 2;
  const label = `${yTitle} je Spiel${list.length > 1 ? `, ${list.map((s) => s.name).join(" und ")}` : ""}, ${values.length} Werte`;
  const body = list.map((s, i) => {
    const shape = SHAPES[i % SHAPES.length];
    const position = (p, j) => x(axis.by_match ? labels[j] : p.date);
    const pts = s.points.map((p, j) => `${position(p, j).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
    return `<g class="series s${i}" data-series="${esc(s.name ?? "")}">${s.points.length > 1 ? `<polyline points="${pts}"/>` : ""}
      ${s.points.map((p, j) => marker(shape, position(p, j), y(p.value), `${s.name ? `${s.name}, ` : ""}${dateLabel(p.date)}: ${num(p.value)}`)).join("")}</g>`;
  }).join("");
  const legend = list.length > 1 ? `<g class="legend">${list.map((s, i) => {
    const lx = L + i * Math.min(150, (W - L - R) / list.length);
    return `<g class="series s${i}">${marker(SHAPES[i % SHAPES.length], lx + 4, H - 10, s.name ?? "")}<text class="axis" x="${lx + 14}" y="${H - 6}">${esc(s.name ?? "")}</text></g>`;
  }).join("")}</g>` : "";
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">
    <g class="grid">${ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${y(t).toFixed(1)}" y2="${y(t).toFixed(1)}"/>`).join("")}</g>
    ${ticks.map((t) => `<text class="axis" x="${L - 8}" y="${(y(t) + 4).toFixed(1)}" text-anchor="end">${esc(num(t))}</text>`).join("")}
    ${labels.map((label, i) => (i % every === 0 || i === labels.length - 1)
      ? `<text class="axis" x="${x(label).toFixed(1)}" y="${H - B + 18}" text-anchor="middle">${esc(axis.by_match ? label : dateLabel(label))}</text>` : "").join("")}
    <text class="title" x="14" y="${midY}" transform="rotate(-90 14 ${midY})" text-anchor="middle">${esc(yTitle)}</text>
    <text class="title" x="${(W + L) / 2}" y="${H - B + 40}" text-anchor="middle">${esc(xTitle)}</text>
    ${body}${legend}</svg>`;
}
