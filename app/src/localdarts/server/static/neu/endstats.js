/* U-Neu: Statistikblock der Ergebnisseite – Zeiten (Spieldauer, Pause, je Leg) und Heatmap der Treffer je Spieler.
   Datenquelle: GET /api/matches/{id}/stats (timing, heatmap.points in Board-mm; y nach oben, hier fürs SVG gespiegelt). */
import { boardMarkup } from "../board.js";
import { esc } from "./ui.js";

export const HEAT_VIEWBOX = "-250 -250 500 500";
export const HEAT_RINGS = Object.freeze([50, 100, 170]); // mm vom Mittelpunkt; 170 mm = Außenkante Doppelring

/* Sekunden als „12 min 05 s“, „45 s“, „1 h 02 min“; ungültig = null. */
export function secondsText(value) {
  if (!Number.isFinite(value) || value < 0) return null;
  const s = Math.round(value);
  if (s < 60) return `${s} s`;
  const h = Math.floor(s / 3600);
  const m = Math.floor(s / 60) % 60;
  return h ? `${h} h ${String(m).padStart(2, "0")} min` : `${m} min ${String(s % 60).padStart(2, "0")} s`;
}

/* Zeiten: gesamt, aktiv, Pause und aktive Zeit je Leg (Balken relativ zum längsten Leg). */
export function timingView(timing) {
  if (!timing || !Number.isFinite(timing.active_s)) return null;
  const rows = [["Spieldauer", timing.duration_s], ["Aktive Spielzeit", timing.active_s], ["Pause", timing.paused_s]]
    .filter(([, v]) => Number.isFinite(v)).map(([label, v]) => ({ label, text: secondsText(v) }));
  const legs = (timing.legs ?? []).filter((l) => Number.isFinite(l.active_s));
  const longest = Math.max(1, ...legs.map((l) => l.active_s));
  return {
    rows,
    legs: legs.map((l) => ({ label: `${legs.some((x) => x.set > 1) ? `Set ${l.set} · ` : ""}Leg ${l.leg}`, text: secondsText(l.active_s), share: l.active_s / longest })),
    summary: `Spieldauer ${secondsText(timing.duration_s ?? timing.active_s)}${timing.paused_s > 59 ? ` (davon Pause ${secondsText(timing.paused_s)})` : ""}`,
  };
}

/* Je Spieler Punkte mit Lage (y gespiegelt) und Anzahl Darts ohne Lage; Spieler ohne Heatmap-Eintrag entfallen. */
export function heatmapView(stats) {
  if (!stats?.heatmap || typeof stats.heatmap !== "object") return [];
  const players = stats.players?.length ? stats.players : Object.keys(stats.heatmap);
  return players.filter((name) => stats.heatmap[name]).map((name) => {
    const entry = stats.heatmap[name];
    const dots = (entry.points ?? []).filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y)).map((p) => ({ x: p.x, y: -p.y }));
    return { name, dots, withoutPosition: entry.without_position ?? 0 };
  });
}

/* Board mit Punkten, Achsenkreuz und Ringmarken (mm). Dunklere Stellen = mehr Treffer (halbtransparente Punkte). */
export function heatmapSvg(index, heat) {
  const axes = `<g class="heat-axes" aria-hidden="true"><line x1="-210" y1="0" x2="210" y2="0"/><line x1="0" y1="-210" x2="0" y2="210"/>
    ${HEAT_RINGS.map((r) => `<circle r="${r}" class="heat-ring"/><text x="${r}" y="-4" class="heat-tick">${r}</text>`).join("")}
    <text x="236" y="-4" class="heat-unit" text-anchor="end">mm</text></g>`;
  const dots = heat.dots.map((d) => `<circle class="heat-dot" cx="${Number(d.x)}" cy="${Number(d.y)}" r="6"/>`).join("");
  return boardMarkup({ id: `heatmap-${index}`, viewBox: HEAT_VIEWBOX })
    .replace('<g data-layer="markers"></g>', `<g data-layer="markers">${axes}${dots}</g>`);
}

const note = (heat) => `${heat.dots.length} ${heat.dots.length === 1 ? "Dart" : "Darts"} mit Lage${heat.withoutPosition ? `, ${heat.withoutPosition} ohne Lage (nicht eingezeichnet)` : ""}`;

export function endStatsMarkup(stats) {
  const timing = timingView(stats?.timing);
  const heat = heatmapView(stats);
  if (!timing && !heat.length) return "";
  return `<details class="endstats" id="endstats" open><summary>Statistik: Zeiten und Treffer-Heatmap</summary>
    ${timing ? `<section aria-labelledby="es-t"><h2 id="es-t">Zeiten</h2><dl class="times">${timing.rows.map((r) => `<div><dt>${esc(r.label)}</dt><dd>${esc(r.text)}</dd></div>`).join("")}</dl>
      ${timing.legs.length ? `<table class="legtimes" aria-label="Aktive Zeit je Leg"><thead><tr><th scope="col">Leg</th><th scope="col">Aktive Zeit</th><th scope="col"><span class="sr">Anteil</span></th></tr></thead><tbody>${timing.legs.map((l) =>
        `<tr><th scope="row">${esc(l.label)}</th><td class="num">${esc(l.text)}</td><td><progress class="bar" max="100" value="${(l.share * 100).toFixed(0)}" aria-label="${esc(l.label)}">${(l.share * 100).toFixed(0)} %</progress></td></tr>`).join("")}</tbody></table>` : ""}</section>` : ""}
    ${heat.length ? `<section aria-labelledby="es-h"><h2 id="es-h">Treffer-Heatmap</h2>
      <p class="dim">Jeder Punkt ist ein Dart mit gemessener Lage; dunklere Stellen bedeuten mehr Treffer. Achsen: Abstand vom Bull in mm (Doppelring außen bei 170 mm), 20 oben.</p>
      <div class="heatmaps">${heat.map((h, i) => `<figure class="heatmap" data-heat="${esc(h.name)}"><figcaption>${esc(h.name)}</figcaption>${heatmapSvg(i, h)}<p class="dim">${esc(note(h))}</p></figure>`).join("")}</div></section>` : ""}</details>`;
}
