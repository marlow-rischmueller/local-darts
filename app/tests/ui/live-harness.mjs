// Führt die echte app.js mit kleinen DOM-/Transport-Doubles aus, ohne Browser.
// Keine neue Produktions-Exportfunktion und keine vorgeschriebene DOM-ID für Live.
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import * as logic from "../../src/localdarts/server/static/logic.js";

class Element {
  constructor(tag = "div") {
    this.tagName = tag;
    this.children = [];
    this.dataset = {};
    this.hidden = false;
    this.disabled = false;
    this.attributes = {};
    this.listeners = {};
    this.classList = { add() {}, toggle() {} };
    this._text = "";
  }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map((c) => c.textContent ?? c).join(" "); }
  append(...children) { this.children.push(...children); }
  appendChild(child) { this.append(child); return child; }
  replaceChildren(...children) { this._text = ""; this.children = children; }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  addEventListener(name, callback) { this.listeners[name] = callback; }
  querySelector() { return null; }
  focus() {}
}

export async function liveHarness(matchState, live, { initialLive = false } = {}) {
  const html = readFileSync(new URL("../../src/localdarts/server/static/index.html", import.meta.url), "utf8");
  const nodes = new Map();
  for (const match of html.matchAll(/<([a-z]+)\b([^>]*\bid="([^"]+)"[^>]*)>/g)) {
    const node = new Element(match[1]);
    node.hidden = /\bhidden\b/.test(match[2]);
    nodes.set(match[3], node);
  }
  const mult = [1, 2, 3].map((m) => Object.assign(new Element("button"), { dataset: { m: String(m) } }));
  const document = {
    getElementById: (id) => nodes.get(id) ?? null,
    createElement: (tag) => new Element(tag),
    addEventListener() {},
    querySelectorAll(selector) {
      if (selector === "#mult button") return mult;
      if (selector === "#numbers button, #miss") return [...nodes.get("numbers").children, nodes.get("miss")];
      return [];
    },
  };
  const requests = [];
  const sockets = [];
  const failures = [];
  const timers = new Map();
  let timerId = 0;
  class Socket {
    constructor() { sockets.push(this); }
    close() { this.onclose?.(); }
  }
  let source = readFileSync(new URL("../../src/localdarts/server/static/app.js", import.meta.url), "utf8");
  // Nur den ESM-Import ersetzen; der komplette Anwendungscode einschließlich
  // main(), connect(), ws.onmessage und render() läuft unverändert.
  source = source.replace(/^import\s+\{[^}]+\}\s+from\s+["']\.\/logic\.js["'];?/m,
    "const { viewModel, segmentFromInput, newCommand, nextPollDelay } = logic;");
  runInNewContext(source, {
    logic, document, location: { search: "?match=m1", href: "http://127.0.0.1:8765/?match=m1", protocol: "http:" },
    URL, URLSearchParams, AbortController, WebSocket: Socket,
    history: { replaceState() {} },
    crypto: { randomUUID: () => "test-command" },
    console,
    setTimeout: (fn) => { timers.set(++timerId, fn); return timerId; },
    clearTimeout: (id) => timers.delete(id),
    fetch: async (url, init) => {
      requests.push({ url, init });
      const data = url === "/api/live" ? live
        : init.method === "POST" ? { status: "ACCEPTED", state: matchState } : matchState;
      return { status: 200, json: async () => data };
    },
  }, { filename: "app.js" });
  const settle = async () => { for (let i = 0; i < 5; i++) await new Promise(setImmediate); };
  await settle();
  if (!sockets.length) failures.push("Kein WebSocket geöffnet");
  sockets[0]?.onopen?.();
  if (initialLive) sockets[0]?.onmessage?.({ data: JSON.stringify({ type: "live", live }) });
  await settle();
  return {
    requests, nodes, failures,
    async message(message) { sockets.at(-1).onmessage({ data: JSON.stringify(message) }); await settle(); },
    // Verbindungsabbruch, Ablauf des Wiederverbindungs-Timers, neuer Socket (ohne live-Nachricht).
    async reconnect() {
      sockets.at(-1).close();
      for (const [id, fn] of [...timers]) { timers.delete(id); await fn(); }
      await settle();
      sockets.at(-1).onopen?.();
      await settle();
    },
    async clickNumber() { nodes.get("numbers").children[0].listeners.click(); await settle(); },
    text() { return [...nodes.values()].filter((n) => !n.hidden).map((n) => n.textContent).join("\n"); },
  };
}
