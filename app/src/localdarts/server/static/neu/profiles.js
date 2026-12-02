/* U-Neu: Profile & Statistik (Gerüst auf /api/profiles und /api/profiles/{id}/stats).
   Platz für Vergleich und Head-to-Head ist vorgesehen; die Seite hängt nicht von den neuen Endpunkten ab. */
import { PERIODS, periodQuery, niceTicks, de1, percent, routeHash } from "./model.js";
import { $, esc, setHTML, api, head } from "./ui.js";

const P = { period: "all", mode: "all" };

const dateLabel = (iso) => new Date(iso).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" });

/* Liniendiagramm mit beschrifteten Achsen (DESIGN.md: Titel und Einheit, leere Daten mit Klartext). */
export function lineChart(points, { yTitle, xTitle = "Datum" }) {
  if (!points.length) return '<p class="empty">Noch keine Spiele im Zeitraum.</p>';
  const W = 640, H = 260, L = 56, R = 16, T = 16, B = 52;
  const values = points.map((p) => p.value);
  const ticks = niceTicks(Math.min(...values), Math.max(...values));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const x = (i) => L + (points.length === 1 ? (W - L - R) / 2 : i * (W - L - R) / (points.length - 1));
  const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo || 1));
  const labelEvery = Math.max(1, Math.ceil(points.length / 6));
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(yTitle)} je Spiel, ${points.length} Werte, zuletzt ${de1(values[values.length - 1])}">
    <g class="grid">${ticks.map((t) => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g>
    ${ticks.map((t) => `<text class="axis" x="${L - 8}" y="${y(t) + 4}" text-anchor="end">${esc(t.toLocaleString("de-DE"))}</text>`).join("")}
    ${points.map((p, i) => (i % labelEvery === 0 || i === points.length - 1)
      ? `<text class="axis" x="${x(i)}" y="${H - B + 18}" text-anchor="middle">${esc(dateLabel(p.date))}</text>` : "").join("")}
    <text class="title" x="14" y="${(H - B + T) / 2}" transform="rotate(-90 14 ${(H - B + T) / 2})" text-anchor="middle">${esc(yTitle)}</text>
    <text class="title" x="${(W + L) / 2}" y="${H - 6}" text-anchor="middle">${esc(xTitle)}</text>
    <polyline points="${points.map((p, i) => `${x(i)},${y(p.value)}`).join(" ")}"/>
    ${points.map((p, i) => `<circle cx="${x(i)}" cy="${y(p.value)}" r="4"><title>${esc(dateLabel(p.date))}: ${esc(de1(p.value))}</title></circle>`).join("")}
  </svg>`;
}

function kpi(value, label) {
  return `<div class="kpi"><b>${esc(value)}</b><span>${esc(label)}</span></div>`;
}

function statsMarkup(stats) {
  const totals = stats.totals ?? {};
  const x01 = stats.modes?.["x01-v1"]?.metrics ?? {};
  const trend = stats.modes?.["x01-v1"]?.trend?.points ?? [];
  const wins = Number.isInteger(totals.wins) ? `${totals.wins}/${totals.matches}` : "–";
  return `<div class="kpis" id="profile-kpis">
      ${kpi(de1(stats.average), "3-Dart-Average")}${kpi(de1(stats.first9_average), "First-9-Average")}
      ${kpi(wins, "Siege / Spiele")}${kpi(percent(stats.checkout_rate), "Checkout-Quote")}
      ${kpi(percent(x01.double_estimate?.rate), "Doppelquote (je Dart)")}${kpi(x01.highest_finish ?? "–", "Höchstes Finish")}
      ${kpi(x01.best_leg_darts ?? "–", "Bestes Leg (Darts)")}${kpi(de1(x01.darts_per_leg), "Darts je Leg")}
      ${kpi(stats.count_180 ?? 0, "180er")}${kpi(x01.count_140 ?? 0, "140+")}${kpi(x01.count_100 ?? 0, "100+")}
      ${kpi(percent(x01.bust_rate), "Überworfen-Quote")}</div>
    <h2>Average-Verlauf (X01)</h2>${lineChart(trend, { yTitle: "3-Dart-Average (Punkte)" })}
    ${x01.top_fields?.length ? `<h2 class="mt">Häufigste Felder</h2><table><tr><th>Feld</th><th>Treffer</th></tr>
      ${x01.top_fields.slice(0, 5).map((f) => `<tr><td>${esc(f.field)}</td><td>${esc(f.count)}</td></tr>`).join("")}</table>` : ""}`;
}

export async function renderProfiles(view, id, _sub, { loadModes }) {
  setHTML(view, `<div class="page">${head("Profile & Statistik")}<p class="dim">Lade …</p></div>`);
  const [r] = await Promise.all([api("GET", "/api/profiles"), loadModes()]);
  const profiles = r.code === 200 ? r.data.profiles : [];
  const current = profiles.find((p) => p.profile_id === id) ?? null;
  const page = $(".page", view);
  if (!page) return;
  const list = `<nav class="card" aria-label="Profile">${profiles.length ? profiles.map((p) => `<a class="plink" href="${routeHash("profile", p.profile_id)}"
      ${p.profile_id === id ? 'aria-current="page"' : ""}><span class="avatar" aria-hidden="true">${esc(p.name.slice(0, 1).toUpperCase())}</span><b>${esc(p.name)}</b></a>`).join("")
    : '<p class="empty">Noch keine Profile. Profile lassen sich vorerst in der bisherigen Oberfläche anlegen.</p>'}</nav>`;
  const detail = current
    ? `<section class="card wide" aria-labelledby="pn"><h2 id="pn">${esc(current.name)}</h2>
        <div class="seg" role="group" aria-label="Zeitraum">${PERIODS.map((p) => `<button type="button" data-period="${p.key}" aria-pressed="${p.key === P.period}">${esc(p.label)}</button>`).join("")}</div>
        <div id="profile-stats"><p class="dim mt">Lade Statistik …</p></div></section>`
    : `<section class="card wide"><h2>Vergleich</h2><p class="dim">Profil links wählen. Vergleich ausgewählter Spieler und Head-to-Head folgen hier.</p></section>`;
  setHTML(page, `${head("Profile & Statistik")}<div class="split">${list}${detail}</div>`);
  if (!current) return;
  const load = async () => {
    const query = periodQuery(P.period);
    const s = await api("GET", `/api/profiles/${encodeURIComponent(current.profile_id)}/stats${query ? `?${query}` : ""}`);
    const box = $("#profile-stats");
    if (!box) return;
    setHTML(box, s.code === 200 ? statsMarkup(s.data) : '<p class="notice mt">Statistik konnte nicht geladen werden.</p>');
  };
  page.addEventListener("click", (event) => {
    const b = event.target.closest("[data-period]");
    if (!b) return;
    P.period = b.dataset.period;
    for (const node of page.querySelectorAll("[data-period]")) node.setAttribute("aria-pressed", String(node === b));
    load();
  });
  await load();
}
