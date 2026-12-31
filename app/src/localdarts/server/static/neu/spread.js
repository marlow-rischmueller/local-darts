/* Streuung vermessen: nur diese Seite startet den Rechenkern. */
import { boardMarkup, segmentAt } from "../board.js";
import { de1, PERIODS, periodParam, routeHash } from "./model.js";
import { $, api, esc, head, setHTML, toast } from "./ui.js";
import { bindMaps, disc, mark } from "./spread-maps.js";

export function dartsetInput(label, value, index, setup = false) {
  const list = index == null ? "profile-sets" : `sets-${index}`;
  return `<label class="dartset-label"><span>Dartset · ${esc(label)}</span>
    <input class="input" placeholder="Optional" autocomplete="off" maxlength="40" list="${list}"
      ${setup ? `data-set-start="${index}" data-focus="ds${index}"` : ""} value="${esc(value ?? "")}"></label>
    ${index == null ? "" : `<datalist id="${list}"></datalist>`}`;
}

export function dartsetEditor(id, player, name, index) {
  return `<form class="dartset" data-id="${esc(id)}" data-player="${esc(player)}">
    ${dartsetInput(player, name, index)}<button class="btn" type="submit">Speichern</button>
    <output></output></form>`;
}

function addSuggestions(list, names) {
  const choices = new Set([...names, ...Array.from(list.options, option => option.value)].filter(Boolean));
  setHTML(list, [...choices].map(name => `<option value="${esc(name)}"></option>`).join(""));
}

export async function suggestDartsets(input, pid) {
  if (!pid) return;
  const response = await api("GET", `/api/profiles/${encodeURIComponent(pid)}/dartsets`);
  if (input.isConnected && response.code === 200) {
    addSuggestions(input.list, response.data.names);
  }
}

// Eine vor dem Speichern gestartete Abfrage kennt den alten Namen; sie wird dann neu geladen.
let writes = 0;
const writeSet = async (id, player, name) => {
  const response = await api("POST", `/api/matches/${encodeURIComponent(id)}/dartset`, { player, name });
  writes += 1;
  return response;
};

export function bindDartsets(root) {
  for (const form of root.querySelectorAll(".dartset")) {
    const input = $("input", form);
    const output = $("output", form);
    input.oninput = () => { output.textContent = ""; };
    form.onsubmit = async event => {
      event.preventDefault();
      const button = $("button", form);
      if (button.disabled) return;
      button.disabled = input.disabled = true;
      output.textContent = "Speichere …";
      const response = await writeSet(form.dataset.id, form.dataset.player, input.value);
      button.disabled = input.disabled = false;
      if (response.code === 200) {
        if (input.isConnected) addSuggestions(input.list, [response.data.name, input.defaultValue]);
        input.value = response.data.name;
        input.defaultValue = input.value;
        output.textContent = input.value ? "Gespeichert" : "Dartset entfernt";
      } else {
        output.textContent = response.code === 422 ? "Bitte höchstens 40 druckbare Zeichen eingeben."
          : "Speichern fehlgeschlagen. Bitte erneut versuchen.";
      }
    };
  }
}

export async function saveStartSets(id, entries) {
  // Erst nach erfolgreichem Spielstart verbrauchen, vor der ersten asynchronen Anfrage.
  const names = entries.map(entry => entry.dartset?.trim());
  for (const entry of entries) delete entry.dartset;
  if (!names.some(Boolean)) return;
  const config = await api("GET", `/api/matches/${encodeURIComponent(id)}/config`, undefined, 2500);
  const saved = await Promise.all(names.map(async (name, i) => {
    if (!name) return true;
    const player = config.data?.players?.[i];
    return player && (await writeSet(id, player, name)).code === 200;
  }));
  if (!saved.every(Boolean)) toast("Dartset konnte nicht gespeichert werden. Im Ergebnis kannst du es nachtragen.");
}

export function spreadLinks(id, profiles) {
  const links = Object.entries(profiles ?? {}).filter(([, pid]) => pid)
    .map(([name, pid]) => `<a class="btn" href="${routeHash("streuung", "profil", pid)}">Profil von ${esc(name)}</a>`);
  return `<div class="acts"><a class="btn primary big" href="${routeHash("streuung", "spiel", id)}">Streuung auswerten</a>${links.join("")}</div>`;
}

const reasons = { manual: "manuell eingegeben", corrected: "korrigiert", removed: "entfernt",
  no_position: "ohne Position", bot: "vom Bot geworfen" };

export function sampleText({ used, excluded }) {
  const counts = Object.entries(excluded).filter(([, count]) => count > 0);
  const skipped = counts.reduce((sum, [, count]) => sum + count, 0);
  const share = skipped ? de1(100 * skipped / (used + skipped)) : "0";
  const details = counts.map(([key, n]) => `${n} ${reasons[key]}`).join(", ");
  return `<p><b>${used} ${used === 1 ? "Dart" : "Darts"} verwendet</b> · ${skipped} ausgeschlossen (${share} %)${details ? ` – ${details}` : ""}</p>`;
}

export function assessment(count) {
  if (count < 60) return `Noch ${60 - count} ${count === 59 ? "Dart" : "Darts"} bis zur ersten Auswertung.`;
  return count < 150 ? "vorläufig" : "belastbar";
}

function direction(value, negative, positive) {
  if (Math.abs(value) < 0.05) return "";
  return `${de1(Math.abs(value))} mm nach ${value < 0 ? negative : positive}`;
}

export function offset(x, y) {
  return [direction(x, "links", "rechts"), direction(y, "unten", "oben")].filter(Boolean).join(" und ") || "0,0 mm";
}

// Gemeinsame, symmetrische Skala in Millimetern. Das Ziel liegt immer im Ursprung.
export function extent(points) {
  let limit = 10;
  for (const { dx, dy } of points) limit = Math.max(limit, Math.abs(dx), Math.abs(dy));
  return Math.ceil(limit / 10) * 10;
}

function scatter(points) {
  const limit = extent(points);
  const scale = 136 / limit;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 600;
  const g = canvas.getContext("2d");
  g.setTransform(2 * scale, 0, 0, -2 * scale, 300, 300);
  g.fillStyle = "rgba(12, 97, 159, 0.55)";
  for (const { dx, dy } of points) {
    g.beginPath();
    g.arc(dx, dy, 3 / scale, 0, 2 * Math.PI);
    g.fill();
  }
  return `<svg class="spread-plot" viewBox="-200 -200 400 400" role="img" aria-label="${points.length} Treffer relativ zum Ziel in Millimetern">
    <rect x="-150" y="-150" width="300" height="300" rx="8" fill="#edf3f7"/>
    <path d="M-150 0H150 M0 -150V150" stroke="#64788b"/>
    <image x="-150" y="-150" width="300" height="300" href="${canvas.toDataURL()}"/>
    <circle r="5" stroke="#151b21" stroke-width="2" fill="white"/>
    <g fill="currentColor" text-anchor="middle" font-size="16">
      <text x="-136" y="169">−${limit}</text><text x="0" y="169">0</text><text x="136" y="169">${limit}</text>
      <text x="0" y="191">Links – rechts (mm)</text>
      <text x="154" y="-130" text-anchor="start">${limit}</text><text x="154" y="6" text-anchor="start">0</text>
      <text x="154" y="142" text-anchor="start">−${limit}</text>
      <text transform="rotate(-90)" y="-164">Tief – hoch (mm)</text>
    </g></svg>`;
}

// Die Karte enthält schon den Versatz. Nur die Bildzeilen für die SVG-Achse umkehren.
const colors = [[248, 249, 216], [108, 204, 181], [34, 128, 164], [24, 26, 79]];
function color(t) {
  const x = Math.max(0, Math.min(1, t)) * (colors.length - 1);
  const i = Math.min(colors.length - 2, Math.floor(x));
  return colors[i].map((c, channel) => c + (colors[i + 1][channel] - c) * (x - i));
}

export function mapRange({ values, size, origin, step }) {
  let low = Infinity;
  let high = -Infinity;
  for (let i = 0; i < values.length; i++) {
    if (Math.hypot(origin + i % size * step, origin + Math.floor(i / size) * step) > 170) continue;
    low = Math.min(low, values[i]);
    high = Math.max(high, values[i]);
  }
  return { low, high };
}

function paintMap(root, { values, size, origin, step }, { low, high }) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const g = canvas.getContext("2d");
  const pixels = g.createImageData(size, size);
  for (let row = 0; row < size; row++) {
    for (let col = 0; col < size; col++) {
      const value = values[(size - row - 1) * size + col];
      pixels.data.set([...color((value - low) / (high - low || 1)), 255], 4 * (row * size + col));
    }
  }
  g.putImageData(pixels, 0, 0);
  const start = origin - step / 2;
  $("#spread-board .wires", root).insertAdjacentHTML("beforebegin", `<defs><clipPath id="spread-disc"><circle r="170"/></clipPath></defs>
    <image x="${start}" y="${start}" width="${size * step}" height="${size * step}" clip-path="url(#spread-disc)" href="${canvas.toDataURL()}"/>`);
  const legend = $("canvas", root);
  const ctx = legend.getContext("2d");
  for (let i = 0; i < legend.width; i++) {
    const rgb = color(i / (legend.width - 1)).map(Math.round);
    ctx.fillStyle = `rgb(${rgb.join(",")})`;
    ctx.fillRect(i, 0, 1, legend.height);
  }
}

function field(label) {
  if (label === "BULL" || label === "D25") return "Bull";
  if (label === "25" || label === "S25") return "äußeres Bull";
  if (label === "MISS") return "außerhalb des Doppelrings";
  return label;
}

function table(title, a, b, rows) {
  return `<table><thead><tr><th>${title}</th><th>${a}</th><th>${b}</th></tr></thead>
    <tbody>${rows.map(([name, x, y]) => `<tr><th scope="row">${name}</th><td>${x}</td><td>${y}</td></tr>`).join("")}</tbody></table>`;
}

function comparison(pair, rows) {
  if (!pair) return "";
  const radius = pair.reduce((r, m) => m.points.reduce((v, q) => Math.max(v, Math.abs(q.x) + 6, Math.abs(q.y) + 6), r), 130);
  const clouds = pair.map(({ points, profile: p }, i) => {
    const label = `${i + 1}. Messung · ${points.length} Darts`;
    const dots = points.map(q => `<circle cx="${q.x}" cy="${-q.y}" r="3.2" fill="#83baff" stroke="#08111c"/>`).join("");
    const center = p ? `<ellipse cx="${p.bx}" cy="${-p.by}" rx="${p.sx}" ry="${p.sy}" fill="none" stroke="white"
      stroke-width="2.5" stroke-dasharray="7 5"/><circle cx="${p.bx}" cy="${-p.by}" r="6" fill="#ffcc85" stroke="#111"/>` : "";
    return `<div><h3>${label}</h3><p>${esc(new Date(rows[i].at * 1000).toLocaleString("de-DE"))}</p>
      ${disc("measurement-" + i, label, dots + center + '<path d="M-9 0H9M0-9V9" stroke="white" stroke-width="3"/>', radius)}</div>`;
  }).join("");
  const row = (title, format) => [title, ...pair.map(m => m.profile ? format(m, m.profile) : "–")];
  const short = pair.some(m => !m.profile);
  return `<section class="card" id="spread-comparison"><h2>Vergleich deiner beiden Messungen</h2>
    <div class="spread-pair">${clouds}</div>
    <p>Jeder blaue Punkt ist ein gemessener Dart. Das Kreuz zeigt das Ziel. Ab 60 Darts markiert der orange Punkt die Treffermitte. Die gestrichelte Linie zeigt die Streuung.</p>
    ${table("Messwert", "1.", "2.", [
      row("Streuung zur Seite", (_, p) => de1(p.sx / 10) + " cm"),
      row("Streuung in der Höhe", (_, p) => de1(p.sy / 10) + " cm"),
      row("Mittlerer Abstand (Median)", m => de1(m.median / 10) + " cm"),
      row("Versatz zur Seite (+ rechts)", (_, p) => de1(p.bx) + " mm"),
      row("Versatz in der Höhe (+ nach oben)", (_, p) => de1(p.by) + " mm"),
      row("Auf Triple 20", m => de1(m.t20)),
      row("Auf das beste Ziel", m => de1(m.best)),
    ])}
    <p class="dim">${short ? "Für jede einzelne Modellrechnung braucht es 60 Darts. " : ""}Die letzten beiden Zeilen zeigen Modellpunkte je Aufnahme. Unterschiede können zufällig entstehen. Aus zwei Messungen lässt sich die Ursache nicht bestimmen.</p></section>`;
}

function summary(best, compare, report, rows, radius) {
  const { target, parts, gains, pair, alternatives, practice } = report;
  const [twenty, nineteen] = compare;
  const rows100 = [["14 Punkte oder mehr", "high"], ["1 bis 7 Punkte", "low"],
    ["Double oder Triple", "ring"], ["Daneben", "miss"]].map(([label, k]) => [label, parts[0][k], parts[1][k]]);
  const blocked = alternatives.map((f, i) => [`Triple ${i ? 19 : 20} verdeckt`, "→ Triple " + f.label.slice(1),
    `${de1(f.value)} statt ${de1(3 * (i ? nineteen : twenty).ev)}`]);
  const same = target.startsWith("Auf Triple 20") && de1(3 * best.ev) === de1(3 * twenty.ev);
  return `<section class="card"><h2>Fazit: Wohin beim Punkten zielen?</h2>
    <p class="spread-best">${target}</p>
    ${disc("aim", target, mark(best), radius)}
    <p class="spread-gain">Etwa <b>${de1(3 * best.ev)} Punkte je Aufnahme</b>${same ? " wie beim Zielen auf Triple 20" : ` statt ${de1(3 * twenty.ev)} beim Zielen auf Triple 20`}.</p>
    <p class="dim">Die Rechnung gilt fürs Punkten mit drei Darts. Beim Finish zählt der Restwert.</p></section>
    <section class="card"><h2>Warum dort?</h2>
    <p>Ein Triple ist nur 8 mm breit. Welche Punkte du erzielst, hängt auch von den Nachbarfeldern ab. ${report.neighbors}</p>
    ${table("Von 100 Darts", "Triple 20", "Markierung", rows100)}
    <p class="dim">Die Gruppen können sich überschneiden. Das Modell nimmt an, dass du auf jedes Ziel gleich streust.</p>
    <p>Wie stark schwankt der Vergleich? Wir haben 200 Stichproben aus deinen Darts gezogen und beide Ziele jedes Mal neu bewertet.
      In den mittleren 95 % der Rechnungen lag der Unterschied zwischen ${de1(gains[0])} und ${de1(gains[1])} Punkten je Aufnahme.
      Positive Werte sprechen für die Markierung, negative für Triple 20.</p></section>
    ${comparison(pair, rows)}
    <section class="card"><h2>Wenn das Ziel verdeckt ist</h2>
    <p>Verdeckt ein Dart dein Ziel, kannst du auf das jeweils beste andere Triple ausweichen.</p>
    ${table("Ziel", "Ausweichziel", "Punkte je Aufnahme", blocked)}
    <p class="dim">Die Rechnung vergleicht freie Felder. Abpraller und Ablenkungen können das Ergebnis ändern.</p></section>
    <section class="card"><h2>Was du üben kannst</h2><ul>${practice.map(t => `<li>${t}</li>`).join("")}</ul></section>
    <section class="card" id="spread-maps"><h2>Karte</h2>
      <div class="seg" role="group" aria-label="Kartendarstellung"></div>
      <p class="dim">Kartenauswahl: Pfeiltasten oder 1 bis 5.</p>
      <div id="spread-variant"></div></section>`;
}

function renderResult(root, points, { profile, best, map, compare, report }, rows) {
  const { sx, sy, bx, by } = profile;
  const range = mapRange(map);
  const aim = field(segmentAt(best.x, best.y));
  const radius = Math.max(226, Math.ceil(Math.hypot(best.x, best.y)) + 12);
  const marker = `<g transform="translate(${best.x} ${-best.y})"><circle r="8" fill="none" stroke="white" stroke-width="5"/>
    <circle r="8" fill="none" stroke="#111518" stroke-width="2"/><circle r="2" fill="white" stroke="#111518"/></g>`;
  setHTML(root, `${summary(best, compare, report, rows, radius)}
    <details class="card"><summary>Details</summary><div class="spread-charts">
    <section><h2>Zielkarte</h2>
      <p class="spread-best"><b>${esc(aim)} · ${de1(best.ev)} Punkte je Dart</b></p>
      <p>Der Ring zeigt, wohin du zielen kannst. Mit deinem Versatz liegt die erwartete Treffermitte im Feld ${esc(field(best.label))}.</p>
      ${boardMarkup({ id: "spread-board", label: `Zielkarte mit Markierung bei ${aim}`, arcadeOverlay: true,
        overlayMarkup: marker, viewBox: `${-radius} ${-radius} ${2 * radius} ${2 * radius}` })}
      <canvas width="360" height="12" aria-hidden="true"></canvas>
      <div class="spread-scale"><span>${de1(range.low)}</span><span>${de1((range.low + range.high) / 2)}</span><span>${de1(range.high)}</span></div>
      <p class="dim center">Erwartete Punkte je Dart</p>
      <h3>Vergleich der Zielpunkte</h3>
      <dl>${compare.map(({ label, ev }) => `<div><dt>${esc(label)}</dt><dd>${de1(ev)} Punkte je Dart</dd></div>`).join("")}</dl>
    </section>
    <section><h2>Abweichungen vom Ziel</h2>
      <p>Links–rechts <b>${de1(sx)} mm</b> · Hoch–tief <b>${de1(sy)} mm</b></p>
      <p class="mt">Versatz der Treffermitte gegenüber dem Ziel <b>${offset(bx, by)}</b>.</p>
      ${scatter(points)}
      <p class="dim">Jeder Punkt steht für einen Dart. Der weiße Kreis zeigt das jeweilige Ziel.</p>
    </section></div></details>`);
  paintMap(root, map, range);
  bindMaps($("#spread-maps", root), report, best);
}

const cameraBusy = "Ein Kameraspiel läuft. Bitte nach Spielende erneut versuchen.";
const unknownStatus = "Der Kamerastatus konnte nicht geprüft werden.";
const engineError = "Die Modellrechnung ist fehlgeschlagen.";

async function cameraProblem(get) {
  const live = await get("/api/live");
  if (live.code !== 200 || typeof live.data?.enabled !== "boolean") return unknownStatus;
  if (!live.data.enabled) return "";
  const id = live.data.attached_match;
  if (!id) return "";
  // Auch eine beendete Partie kann bis zum nächsten Spiel noch gebunden sein.
  const match = await get(`/api/matches/${encodeURIComponent(id)}`);
  if (match.code !== 200 || !match.data?.status) return unknownStatus;
  return ["BEENDET", "ABGEBROCHEN"].includes(match.data.status) ? "" : cameraBusy;
}

export function createSpread(view) {
  let job = 0;
  let worker = null;
  let timer = null;
  let request = null;

  function stop() {
    clearTimeout(timer);
    worker?.terminate();
    worker = null;
  }

  function leave() {
    job++;
    request?.abort();
    stop();
  }

  function enter(kind, key) {
    const profile = kind === "profil";
    const path = `${profile ? "/api/profiles" : "/api/matches"}/${encodeURIComponent(key)}/spread`;
    setHTML(view, `<div class="page spread">${head("Streuung")}
      <div><h2></h2><div class="seg" role="group" aria-label="${profile ? "Zeitraum" : "Spieler"}"></div></div>
      <div id="spread-sessions"></div><div id="spread-sample"></div>
      <div role="status"></div><div id="spread-result"></div></div>`);
    const page = $(".spread", view);
    const controls = $(".seg", page);
    const sample = $("#spread-sample", page);
    const list = $("#spread-sessions", page);
    const status = $('[role="status"]', page);
    const result = $("#spread-result", page);
    let selected = profile ? "all" : null;
    let selection = null;

    function sessions(rows) {
      if (!rows.length) {
        list.textContent = "Keine Messungen im Zeitraum.";
        return;
      }
      const first = !$("#spread-all", list);
      if (first) {
        setHTML(list, `<div class="acts"><h3>Messungen</h3><button class="btn" id="spread-all">Alle auswählen</button></div>
          <datalist id="profile-sets"></datalist>`);
      }
      // Das Ergebnis und die Häkchen stammen aus derselben Antwort. Offene Eingaben bleiben je Partie erhalten.
      const existing = new Map([...list.querySelectorAll(".measurement-row")].map(node => [
        $("[data-session]", node).dataset.session, node,
      ]));
      let previous = $("#profile-sets", list);
      for (const row of rows) {
        let node = existing.get(row.match_id);
        if (!node) {
          node = document.createElement("div");
          node.className = "measurement-row";
          setHTML(node, `<label class="spread-session"><input type="checkbox" data-session="${esc(row.match_id)}">
            <span></span></label>${dartsetEditor(row.match_id, row.player, row.dartset)}`);
          bindDartsets(node);
        }
        existing.delete(row.match_id);
        $("[data-session]", node).checked = !selection || selection.includes(row.match_id);
        $(".spread-session span", node).textContent =
          `${new Date(row.at * 1000).toLocaleString("de-DE")} · ${row.targets} · ${row.used} Darts`;
        const input = $(".dartset input", node);
        if (!input.disabled && input.value === input.defaultValue && input.value !== row.dartset) {
          input.value = input.defaultValue = row.dartset;
          $("output", node).textContent = "";
        }
        if (previous.nextElementSibling !== node) previous.after(node);
        previous = node;
      }
      for (const obsolete of existing.values()) obsolete.remove();
      if (first) {
        addSuggestions($("#profile-sets", list), rows.map(row => row.dartset));
        suggestDartsets($(".dartset input", list), key);
      }
      const boxes = [...list.querySelectorAll("[data-session]")];
      $("#spread-all", list).onclick = () => {
        selection = null;
        boxes.forEach(box => { box.checked = true; });
        load();
      };
      list.onchange = event => {
        if (!event.target.matches("[data-session]")) return;
        selection = boxes.filter(box => box.checked).map(box => box.dataset.session);
        if (selection.length === boxes.length) selection = null;
        load();
      };
    }

    function choose(options) {
      setHTML(controls, options.map(({ key, label }) => `<button type="button" data-choice="${esc(key)}"
        aria-pressed="${key === selected}">${esc(label)}</button>`).join(""));
    }

    function fail(message) {
      leave();
      setHTML(status, `<p>${esc(message)}</p><button class="btn mt" type="button">Erneut versuchen</button>`);
      $("button", status).onclick = () => {
        (controls.querySelector('[aria-pressed="true"]') ?? $("h1", page)).focus();
        load();
      };
    }

    async function load() {
      leave();
      const id = job;
      request = new AbortController();
      const { signal } = request;
      const get = path => api("GET", path, undefined, 8000, signal);
      const current = () => id === job && page.isConnected;
      sample.replaceChildren();
      result.replaceChildren();
      if (selection?.length === 0) {
        status.textContent = "Wähle mindestens eine Messung aus.";
        return;
      }
      status.textContent = "Lade Messdaten …";
      if (!key || !["profil", "spiel"].includes(kind)) {
        fail("Die Adresse der Vermessung ist unvollständig.");
        return;
      }
      const problem = await cameraProblem(get);
      if (!current()) return;
      if (problem) return fail(problem);
      const query = new URLSearchParams(periodParam(selected));
      selection?.forEach(mid => query.append("match_ids", mid));
      const seen = writes;
      const response = await get(profile ? `${path}?${query}` : path);
      if (!current()) return;
      if (seen !== writes) return load();
      if (response.code !== 200 || !response.data) {
        return fail(response.code === 404 ? "Profil oder Vermessung nicht gefunden." : "Der Server konnte die Messdaten nicht laden.");
      }
      let data = response.data;
      if (profile) {
        // Ohne gewerteten Dart (etwa abgebrochene Revanche) ist es keine auswählbare Messung.
        sessions(data.sessions.filter(row => row.used));
      } else {
        const players = data.players;
        if (!players?.length) return fail("Für dieses Spiel fehlen die Spieler.");
        if (!players.some(p => p.name === selected)) selected = players[0].name;
        data = players.find(p => p.name === selected);
        if (!controls.children.length) choose(players.map(p => ({ key: p.name, label: p.name })));
      }
      const { used, deviations } = data;
      // Die API dreht nur die Liste für die Anzeige um. Abweichungen stehen in Erfassungsreihenfolge.
      const rows = profile ? data.sessions.filter(row => row.used && (!selection || selection.includes(row.match_id))).reverse() : [];
      setHTML(sample, sampleText(data));
      if (used < 60) {
        status.textContent = assessment(used);
        return;
      }
      status.textContent = "Berechne Zielkarte …";
      // Profilabfragen können länger dauern. Direkt vor dem Start nochmals prüfen.
      const blocked = await cameraProblem(get);
      if (!current()) return;
      if (blocked) return fail(blocked);
      const guard = async () => {
        const problem = await cameraProblem(get);
        if (!current() || !worker) return;
        if (problem) fail(problem);
        else timer = setTimeout(guard, 500);
      };
      try {
        worker = new Worker("/static/spread/worker.js", { type: "module" });
        worker.onerror = worker.onmessageerror = () => { if (current()) fail(engineError); };
        worker.onmessage = ({ data }) => {
          if (!current() || data.id !== id) return;
          stop();
          if (data.error || data.count !== used) return fail(engineError);
          try {
            renderResult(result, deviations, data, rows);
            status.textContent = `Modellrechnung · ${assessment(used)}`;
          } catch {
            result.replaceChildren();
            fail("Die Zielkarte konnte nicht angezeigt werden.");
          }
        };
        worker.postMessage({ id, deviations, sizes: rows.map(row => row.used) });
        timer = setTimeout(guard, 500);
      } catch {
        fail(engineError);
      }
    }

    controls.onclick = event => {
      const button = event.target.closest("button");
      if (!button || selected === button.dataset.choice) return;
      selected = button.dataset.choice;
      selection = null;
      list.replaceChildren();
      for (const item of controls.children) item.setAttribute("aria-pressed", String(item === button));
      load();
    };
    if (profile) {
      choose(PERIODS);
      $("h2", page).textContent = "Alle Vermessungen im Profil";
      api("GET", "/api/profiles?include_archived=true").then(({ data }) => {
        const person = data?.profiles?.find(p => p.profile_id === key);
        if (person && page.isConnected) $("h2", page).textContent = `${person.name} · Vermessungen im Profil`;
      });
    } else {
      $("h2", page).textContent = "Diese Vermessung";
    }
    load();
  }
  return { enter, leave };
}
