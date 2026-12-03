/* U-Neu: Anzeigeoptionen (Schriftgröße, hoher Kontrast, reduzierte Bewegung). Gleiche Auswertung (logic.js) und gleicher
   Speicherschlüssel wie die bisherige Oberfläche; lokal je Gerät, ändert keinen Spielstand. Wirkung per CSS-Klassen/-Variablen. */
import { DISPLAY_DEFAULTS, parseDisplayOptions, displayPlan } from "../logic.js";

export const DISPLAY_KEY = "localdarts.display.v1";
export const FONT_STEPS = Object.freeze([
  { value: 100, label: "Normal" }, { value: 125, label: "Groß" }, { value: 150, label: "Sehr groß" },
]);
export const MOTION_STEPS = Object.freeze([
  { value: "auto", label: "Automatisch (System)" }, { value: "on", label: "Reduziert" }, { value: "off", label: "Normal" },
]);

export const motionKey = (o) => (o.reducedMotion === null ? "auto" : o.reducedMotion ? "on" : "off");

/* Neue Optionen nach einer Änderung (rein): field = "font" | "contrast" | "motion". */
export function changeOption(options, field, value) {
  const next = { ...DISPLAY_DEFAULTS, ...options };
  if (field === "font") next.fontPercent = Number(value);
  if (field === "contrast") next.highContrast = value === true || value === "true";
  if (field === "motion") next.reducedMotion = value === "auto" ? null : value === "on";
  return parseDisplayOptions(JSON.stringify(next));
}

/* CSS-Klassen auf <html>: fs-125, fs-150, hc, rm (reduziert) und rm-off (ausdrücklich normal trotz Systemwunsch). */
export function displayClasses(options, systemReducedMotion) {
  const classes = displayPlan(options, systemReducedMotion).classes;
  if (options.reducedMotion === false) classes.push("rm-off");
  return classes;
}

export function loadDisplay(store = globalThis.localStorage) {
  let raw = null;
  try { raw = store?.getItem(DISPLAY_KEY) ?? null; } catch { raw = null; }
  return parseDisplayOptions(raw);
}

export function saveDisplay(options, store = globalThis.localStorage) {
  try { store?.setItem(DISPLAY_KEY, JSON.stringify(options)); } catch { /* ohne Speicher: gilt nur bis zum Neuladen */ }
}

export function applyDisplay(options, root = document.documentElement, system = null) {
  const sys = system ?? (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const classes = displayClasses(options, sys);
  for (const name of ["fs-125", "fs-150", "hc", "rm", "rm-off"]) root.classList.toggle(name, classes.includes(name));
}

/* Bedienfeld unter System › Service. */
export function displayMarkup(options) {
  const seg = (field, steps, current) => `<div class="seg" role="group" aria-label="${field === "font" ? "Schriftgröße" : "Bewegung"}">${steps.map((s) =>
    `<button type="button" data-disp="${field}" data-val="${s.value}" aria-pressed="${String(s.value) === String(current)}">${s.label}${field === "font" ? ` · ${s.value} %` : ""}</button>`).join("")}</div>`;
  return `<div class="card" id="display-card"><h2>Anzeige und Ton</h2>
    <div class="disp-row"><span class="dim">Schriftgröße</span>${seg("font", FONT_STEPS, options.fontPercent)}</div>
    <label class="switch"><input type="checkbox" id="disp-contrast" ${options.highContrast ? "checked" : ""}> Hoher Kontrast</label>
    <div class="disp-row"><span class="dim">Animationen</span>${seg("motion", MOTION_STEPS, motionKey(options))}</div>
    <div id="caller-host"></div>
    <p class="dim">Gilt nur für dieses Gerät und ändert keinen Spielstand.</p></div>`;
}

export function mountDisplay(host, caller) {
  let options = loadDisplay();
  let unmountCaller;
  const paint = () => {
    unmountCaller?.();
    host.replaceChildren();
    host.insertAdjacentHTML("beforeend", displayMarkup(options));
    unmountCaller = caller.mount(host.querySelector("#caller-host"));
  };
  const set = (field, value) => {
    options = changeOption(options, field, value);
    saveDisplay(options);
    applyDisplay(options);
    paint();
    host.querySelector(field === "contrast" ? "#disp-contrast" : `[data-disp="${field}"][aria-pressed="true"]`)?.focus({ preventScroll: true });
  };
  host.addEventListener("click", (e) => {
    const b = e.target.closest("[data-disp]");
    if (b) set(b.dataset.disp, b.dataset.val);
  });
  host.addEventListener("change", (e) => { if (e.target.id === "disp-contrast") set("contrast", e.target.checked); });
  paint();
  return () => unmountCaller();
}

/* Beim Start und bei Änderung der Systemeinstellung „reduzierte Bewegung“. */
export function initDisplay() {
  applyDisplay(loadDisplay());
  if (typeof matchMedia === "function") {
    matchMedia("(prefers-reduced-motion: reduce)").addEventListener?.("change", () => applyDisplay(loadDisplay()));
  }
}
