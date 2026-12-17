/* U-Neu: gemeinsame DOM-Hilfen (Server-Aufrufe, Markup, Symbole, Hinweise, Dialog). */
import { escapeHTML } from "../board.js";
import { START_SCORES, START_SCORE_MIN, START_SCORE_MAX } from "../modes/x01.js";

export const esc = escapeHTML;
export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

export function setHTML(node, html) {
  node.replaceChildren();
  node.insertAdjacentHTML("beforeend", html);
}

export async function api(method, path, body, timeoutMs = 8000, signal) {
  const init = { method, headers: { "X-LocalDarts": "1" } };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const ctl = new AbortController();
  init.signal = signal ? AbortSignal.any([ctl.signal, signal]) : ctl.signal;
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(path, init);
    let data = null;
    try { data = await r.json(); } catch { data = null; }
    return { code: r.status, data };
  } catch {
    return { code: 0, data: null };
  } finally {
    clearTimeout(timer);
  }
}

export function uuid() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}

const PATHS = {
  back: "M15 5l-7 7 7 7", gear: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12a7 7 0 00-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 00-2-1.2L14.2 3h-4l-.4 2.6a7 7 0 00-2 1.2l-2.3-.9-2 3.4 2 1.5A7 7 0 005 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.4 2.3-.9c.6.5 1.3.9 2 1.2l.4 2.6h4l.4-2.6c.7-.3 1.4-.7 2-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z",
  chart: "M4 20V10M10 20V4M16 20v-7M22 20H2", play: "M7 4l13 8-13 8z", check: "M5 13l4 4L19 7",
  warn: "M12 4l10 17H2zM12 10v5M12 18h.01", info: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 11v6M12 7.5h.01",
  undo: "M9 14L4 9l5-5M4 9h10a6 6 0 010 12h-3", x: "M6 6l12 12M18 6L6 18", up: "M6 15l6-6 6 6", down: "M6 9l6 6 6-6",
  plus: "M12 5v14M5 12h14", power: "M12 3v9M6.3 6.8a8 8 0 1011.4 0", next: "M5 12h14M13 6l6 6-6 6",
  pause: "M8 5v14M16 5v14", book: "M4 5a2 2 0 012-2h13v16H6a2 2 0 00-2 2zM4 21V5", home: "M3 11l9-8 9 8M5 10v10h14V10",
  repeat: "M17 2l4 4-4 4M3 11V9a3 3 0 013-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 01-3 3H3",
};

export function ico(name) {
  if (name === "more") return '<svg class="ico fill" viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="2.2"/><circle cx="12" cy="12" r="2.2"/><circle cx="19" cy="12" r="2.2"/></svg>';
  return `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[name]}"/></svg>`;
}

let toastTimer;
export function toast(text) {
  const node = $("#toast");
  node.textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.textContent = ""; }, 3500);
}

/* Bestätigungsdialog. body: optionales Markup (z. B. Regeltext). ok=null blendet den Bestätigungsknopf aus. */
export function ask(title, text, ok = "OK", { danger = false, body = "", cancel = "Abbrechen" } = {}) {
  return new Promise((resolve) => {
    const dialog = $("#dlg");
    $("#dlg-t").textContent = title;
    $("#dlg-p").textContent = text;
    $("#dlg-p").hidden = !text;
    setHTML($("#dlg-body"), body);
    const yes = $("#dlg-ok");
    yes.hidden = ok === null;
    yes.textContent = ok ?? "";
    yes.className = `btn ${danger ? "danger" : "primary"}`;
    $("#dlg-no").textContent = cancel;
    const back = document.activeElement;
    const done = (value) => {
      dialog.onclose = null;
      if (dialog.open) dialog.close();
      if (back && back.isConnected) back.focus({ preventScroll: true });
      resolve(value);
    };
    yes.onclick = () => done(true);
    $("#dlg-no").onclick = () => done(false);
    dialog.onclose = () => done(false);
    dialog.showModal();
    (ok === null ? $("#dlg-no") : yes).focus();
  });
}

export function backButton({ iconOnly = false } = {}) {
  return `<button type="button" class="btn ${iconOnly ? "ghost" : "back"}" data-act="back" aria-label="Zurück">${ico("back")}${iconOnly ? "" : "<span>Zurück</span>"}</button>`;
}

export function head(title, { back = true, actions = "" } = {}) {
  return `<header class="head${actions ? " head-actions" : ""}">${back ? backButton() : ""}
    <h1 tabindex="-1">${esc(title)}</h1>${actions}${back ? "" : `<a class="btn" href="#/system">${ico("gear")} System</a>`}</header>`;
}

export function rulesMarkup(rules) {
  return `<div class="rules">${rules.sections.map((s) => `<h3>${esc(s.heading)}</h3><p>${esc(s.text)}</p>`).join("")}
    ${rules.example?.length ? `<h3>Beispiel</h3>${rules.example.map((e) => `<p>${esc(e)}</p>`).join("")}` : ""}</div>`;
}

export const storage = {
  get(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* ohne Speicher */ } },
};

/* Regel-Feld eines Modus (Auswahl als Segmente, Zahl als Stepper, sonst Textfeld); data-act opt/step, data-field. */
export function fieldControl(field, value, prefix = "") {
  const id = `${prefix}f-${field.name}`;
  if (field.name === "start_score") {
    return `<input class="input" type="number" inputmode="numeric" name="start_score" data-field="start_score"
      data-focus="${prefix}start_score" aria-label="Startwert" min="${START_SCORE_MIN}" max="${START_SCORE_MAX}" step="1" value="${esc(value)}" required>
      <div class="seg" role="group" aria-label="Startwert-Schnellwahl">${START_SCORES.map((score) =>
        `<button type="button" data-act="opt" data-name="start_score" data-val="${score}" aria-pressed="${Number(value) === score}">${score}</button>`).join("")}</div>`;
  }
  if (field.choices) {
    return `<div class="seg" role="group" aria-label="${esc(field.label)}">${field.choices.map((c) =>
      `<button type="button" data-act="opt" data-name="${esc(field.name)}" data-val="${esc(JSON.stringify(c.value))}" aria-pressed="${c.value === value}">${esc(c.label)}</button>`).join("")}</div>`;
  }
  if (field.type === "integer") {
    const max = field.form_maximum ?? field.maximum ?? 99;
    const unlimited = value === null && Boolean(field.none_label);
    return `<div class="stepper" role="group" aria-label="${esc(field.label)}">
      <button type="button" class="btn" data-act="step" data-name="${esc(field.name)}" data-d="-1" aria-label="${esc(field.label)} verringern" ${unlimited || value <= field.minimum ? "disabled" : ""}>−</button>
      <output id="${id}" aria-live="polite">${unlimited ? "–" : esc(value)}</output>
      <button type="button" class="btn" data-act="step" data-name="${esc(field.name)}" data-d="1" aria-label="${esc(field.label)} erhöhen" ${unlimited || value >= max ? "disabled" : ""}>+</button>
      ${field.none_label ? `<button type="button" class="btn" data-act="opt" data-name="${esc(field.name)}"
        data-focus="${id}-none" data-val="${unlimited ? field.default : "null"}" aria-pressed="${unlimited}">${esc(field.none_label)}</button>` : ""}</div>`;
  }
  return `<input class="input" id="${id}" data-field="${esc(field.name)}" value="${esc(value)}" aria-label="${esc(field.label)}">`;
}

export function handicapInput(slot, label, value, common) {
  return `<label class="opt"><span>${esc(label)}</span><input class="input" type="number" inputmode="numeric"
    data-handicap-slot="${slot}" data-focus="hc${slot}" aria-label="Startwert für ${esc(label)}"
    min="${START_SCORE_MIN}" max="${START_SCORE_MAX}" step="1" value="${esc(value ?? "")}"
    placeholder="${esc(common)}"></label>`;
}

export function updateHandicapLabel(slot, label) {
  const input = $(`[data-handicap-slot="${slot}"]`);
  if (!input) return;
  input.previousElementSibling.textContent = label;
  input.setAttribute("aria-label", `Startwert für ${label}`);
  const suggestion = $(`[data-handicap-label="${slot}"]`);
  if (suggestion) suggestion.textContent = label;
}
