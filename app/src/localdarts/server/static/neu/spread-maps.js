import { boardMarkup, SEGMENT_ORDER, segmentAt } from "../board.js";
import { de1 } from "./model.js";
import { $, $$, setHTML, storage } from "./ui.js";

const gold = "#ffd23f", blue = "#83baff", mint = "#2fe0c4";
const bands = [gold, "#f08a24", "#2f7f72", "#262a31"];
const hits = ["#1ee65a", "#1f8fff", "#ff2442"];
const key = "localdarts.spread.map";
const names = { felder: "Felder", top: "Top 3", kranz: "Zahlenkranz", wolke: "Trefferwolke", zonen: "Zonen" };

function legend(entries) {
  return `<ul class="spread-legend">${entries.map(([color, text]) =>
    `<li><i aria-hidden="true"><svg width="22" height="22"><rect width="22" height="22" rx="5" fill="${color}"/></svg></i>${text}</li>`).join("")}</ul>`;
}

export function disc(id, label, overlayMarkup, radius = 226) {
  return boardMarkup({ id: "spread-" + id, label, arcadeOverlay: true, overlayMarkup,
    viewBox: `${-radius} ${-radius} ${2 * radius} ${2 * radius}` });
}

export function mark({ x, y }) {
  return `<g transform="translate(${x} ${-y})"><circle r="13" fill="none" stroke="white" stroke-width="7"/>
    <circle r="13" fill="none" stroke="#0963cc" stroke-width="4"/><circle r="3" fill="white" stroke="#111518"/></g>`;
}

function numbered(point, index, outside) {
  const { x, y } = point;
  const angle = point.angle;
  const u = outside ? 248 * Math.sin(angle) : x;
  const v = outside ? 248 * Math.cos(angle) : y;
  return `${outside ? `<line class="rank-line" x1="${x}" y1="${-y}" x2="${u}" y2="${-v}" stroke="white" stroke-width="2.5"/>
    <circle cx="${x}" cy="${-y}" r="4" fill="white" stroke="#111"/>` : ""}
    <circle cx="${u}" cy="${-v}" r="17" fill="${outside ? "white" : index ? blue : gold}" stroke="#111" stroke-width="2"/>
    <text x="${u}" y="${-v}" text-anchor="middle" dominant-baseline="central" font-size="22" font-weight="700" fill="#111">${index + 1}</text>`;
}

function ranking(points) {
  return `<ol class="spread-ranks">${points.map(p => {
    const field = p.label ?? segmentAt(p.x, p.y);
    const label = { S25: "Äußeres Bull", D25: "Bull" }[field] ?? field;
    return `<li><b>${label}</b> · ${de1(p.value)} Punkte je Aufnahme</li>`;
  }).join("")}</ol>`;
}

function fieldsMap(root, { fields, ranks }) {
  // Zwischen den Zahlen beginnen und bei gleichem Sektor einen freien Platz suchen.
  const occupied = new Set();
  const badges = ranks.map((p, i) => {
    const sector = Math.round(Math.atan2(p.x, p.y) * 10 / Math.PI + 20);
    const slot = [0, -1, 1].map(delta => (sector + delta) % 20).find(n => !occupied.has(n));
    occupied.add(slot);
    return numbered({ ...p, angle: (slot + 0.5) * Math.PI / 10 }, i, true);
  });
  setHTML(root, disc("fields", "Felder nach Punkten je Aufnahme", badges.join(""), 270)
    + ranking(ranks) + legend([[bands[0], "Bis 1 Punkt Abstand zum besten Feld"], [bands[1], "Mehr als 1 bis 2,5 Punkte"],
      [bands[2], "Mehr als 2,5 bis 4 Punkte"], [bands[3], "Mehr als 4 Punkte"]]));
  const paths = new Map();
  for (const path of $$("[data-field]", root)) {
    const field = path.dataset.field;
    if (!paths.has(field)) paths.set(field, []);
    paths.get(field).push(path);
  }
  for (const f of fields) {
    const key = f.key.replace(/i$/, "");
    const outer = f.key.startsWith("S") && !f.key.endsWith("i");
    const path = paths.get(key)[outer ? 1 : 0];
    const diff = fields[0].value - f.value;
    const color = bands[diff <= 1 ? 0 : diff <= 2.5 ? 1 : diff <= 4 ? 2 : 3];
    path.setAttribute("fill", color);
    if (f.key === "D25") $('[data-field="S25"]', root).setAttribute("fill", color);
    if (ranks.includes(f)) {
      path.setAttribute("stroke", "white");
      path.setAttribute("stroke-width", "2");
    }
  }
}

function crown(numbers) {
  const low = Math.min(...numbers), high = Math.max(...numbers);
  const bars = numbers.map((v, i) => {
    const end = 220 + 60 * (v - low) / (high - low || 1);
    const color = high - v <= 1 ? gold : blue;
    return `<g transform="rotate(${i * 18})"><path d="M0 -212V${-end}" stroke="${color}" stroke-width="22"/>
      <text transform="translate(0 ${-end - 23}) rotate(${-i * 18})" text-anchor="middle" dominant-baseline="central"
        font-size="28" font-weight="700" fill="currentColor">${Math.round(v)}</text></g>`;
  }).join("");
  return disc("crown", "Punkte je Aufnahme am besten Feld jeder Zahl", bars, 328)
    + "<p>Je länger der Balken, desto mehr Punkte je Aufnahme bringt das beste Feld der Zahl.</p>"
    + legend([[gold, "Bis 1 Punkt Abstand zur besten Zahl"], [blue, "Mehr als 1 Punkt Abstand"]]);
}

function clouds([first, second], best) {
  const pair = [first, second].map((points, i) => {
    const label = i ? "Auf die Markierung" : "Auf Triple 20";
    const dots = points.map(({ x, y, score }) =>
      `<circle cx="${x.toFixed(1)}" cy="${-y.toFixed(1)}" r="3.6" fill="${hits[score >= 14 ? 0 : score >= 8 ? 1 : 2]}" stroke="#08111c"/>`).join("");
    return `<div><h3>${label}</h3>${disc("cloud-" + i, label, dots + mark(i ? best : { x: 0, y: 103.4 }), 226)}</div>`;
  }).join("");
  return `<div class="spread-pair">${pair}</div><p>Je 200 simulierte Darts. Rot zeigt Würfe mit höchstens 7 Punkten.</p>`
    + legend([[hits[0], "14 Punkte oder mehr"], [hits[1], "8 bis 13 Punkte"], [hits[2], "0 bis 7 Punkte"]]);
}

function zones([first, second], best) {
  const circle = "M-170 0a170 170 0 1 0 340 0a170 170 0 1 0 -340 0Z";
  return disc("zones", "Zonen mit hohem Ertrag", `
    <path d="${circle}${second}" fill="#080b10" fill-opacity=".78" fill-rule="evenodd"/>
    <path d="${second}${first}" fill="${mint}" fill-opacity=".28" fill-rule="evenodd"/>
    <path d="${second}" fill="none" stroke="${mint}" stroke-width="3" stroke-linejoin="round"/>
    <path d="${first}" fill="${gold}" fill-opacity=".32" fill-rule="evenodd" stroke="${gold}" stroke-width="3" stroke-linejoin="round"/>
    <circle cx="${best.x}" cy="${-best.y}" r="4" fill="${gold}" stroke="#111"/> `, 226)
    + legend([[gold, "Beste Zone · bis 1 Punkt je Aufnahme Abstand zum Kartenbestwert"],
      [mint, "Fast so gut · bis 2,5 Punkte Abstand"]]);
}

export function bindMaps(root, report, best) {
  const keys = Object.keys(names);
  const saved = storage.get(key);
  const group = $(".seg", root);
  const output = $("#spread-variant", root);
  setHTML(group, keys.map(k => `<button type="button" data-map="${k}">${names[k]}</button>`).join(""));
  function show(k) {
    for (const button of group.children) button.setAttribute("aria-pressed", String(button.dataset.map === k));
    if (k === "felder") fieldsMap(output, report);
    if (k === "top") setHTML(output, disc("top", "Drei getrennte Zielbereiche",
      report.areas.map((p, i) => `<circle cx="${p.x}" cy="${-p.y}" r="26" fill="${i ? blue : gold}"
        fill-opacity=".4" stroke="${i ? blue : gold}" stroke-width="4"/>${numbered(p, i, false)}`).join(""))
      + ranking(report.areas) + legend([[gold, "Bester Bereich"], [blue, "Platz 2 und 3"]]));
    if (k === "kranz") setHTML(output, crown(report.numbers));
    if (k === "wolke") setHTML(output, clouds(report.clouds, best));
    if (k === "zonen") setHTML(output, zones(report.zones, best));
    storage.set(key, k);
  }
  group.onclick = e => {
    const button = e.target.closest("[data-map]");
    if (button) show(button.dataset.map);
  };
  group.onkeydown = e => {
    const i = keys.indexOf(e.target.dataset.map);
    const shift = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    const next = shift ? (i + shift + keys.length) % keys.length : /^[1-5]$/.test(e.key) ? Number(e.key) - 1 : -1;
    if (next < 0 || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    group.children[next].focus();
    show(keys[next]);
  };
  show(keys.includes(saved) ? saved : "felder");
}
