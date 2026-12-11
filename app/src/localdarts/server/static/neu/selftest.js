import { routeHash } from "./model.js";
import { api, esc, ico, setHTML } from "./ui.js";

const POLL_MS = 5000;

export function createSelftestPoller() {
  let host = null;
  let markup;
  let timer;
  let request = null;

  function pause() {
    clearTimeout(timer);
    request?.abort();
  }

  async function poll() {
    clearTimeout(timer);
    if (!host?.isConnected || document.hidden || request) return;
    request = new AbortController();
    const { code, data } = await api("GET", "/api/selftest", undefined, 8000, request.signal);
    const aborted = request.signal.aborted;
    request = null;
    if (!host?.isConnected || document.hidden) return;
    if (!aborted) {
      const next = selftestMarkup(code === 200 ? data : null);
      if (next !== markup) {
        setHTML(host, next);
        markup = next;
      }
    }
    timer = setTimeout(poll, aborted ? 0 : POLL_MS);
  }

  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); else void poll(); });
  return {
    start(node) { host = node; markup = undefined; void poll(); },
    stop() { host = null; pause(); },
  };
}

const POINTS = {
  cameras: ["Kameras", "kameras", "Kamerastatus öffnen"],
  calibration: ["Kalibrierung", "kalibrierung", "Aktive Kalibrierung prüfen"],
  storage: ["Speicherplatz", "service", "Service öffnen"],
  backup: ["Sicherung", "sicherungen", "Sicherungen prüfen"],
  database: ["Datenbank", "service", "Service öffnen"],
};
const TONES = ["ok", "neutral", "warn", "bad"];

export function selftestMarkup(data) {
  const rows = Object.entries(POINTS).map(([key, point]) => ({ point, ...data?.checks?.[key] }));
  if (rows.some(({ tone, text }) => !TONES.includes(tone) || typeof text !== "string" || !text)) {
    return '<p class="dim selftest-small">Systemcheck nicht verfügbar.</p>';
  }
  const tone = TONES[Math.max(...rows.map((row) => TONES.indexOf(row.tone)))];
  if (tone === "ok") {
    return `<p class="selftest-small selftest-ready">${ico("check")} System bereit</p>`;
  }
  return `<section class="selftest" data-tone="${tone}" aria-labelledby="systemcheck-title">
    <h2 id="systemcheck-title">Systemcheck</h2>
    <ul>${rows.filter((row) => row.tone !== "ok").map(({ point: [label, tab, tip], tone, text }) => {
      const state = tone === "bad" ? "Störung" : tone === "warn" ? "Warnung" : "";
      return `<li data-tone="${tone}">${ico(state ? "warn" : "info")}
        <div>${state ? `<span class="sr">${state}. </span>` : ""}<strong>${label}</strong> · ${esc(text)}
        ${state ? `<a href="${routeHash("system", tab)}">${tip}</a>` : ""}</div></li>`;
    }).join("")}</ul>
  </section>`;
}
