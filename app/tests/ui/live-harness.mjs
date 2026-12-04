// Führt die echte app.js mit kleinen DOM-/Transport-Doubles aus, ohne Browser.
// Keine neue Produktions-Exportfunktion und keine vorgeschriebene DOM-ID für Live.
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import * as board from "../../src/localdarts/server/static/board.js";
import * as logic from "../../src/localdarts/server/static/logic.js";
import * as correction from "../../src/localdarts/server/static/correction.js";
import * as profiles from "../../src/localdarts/server/static/profiles_ui.js";
import * as modes from "../../src/localdarts/server/static/modes/index.js";
import * as tournaments from "../../src/localdarts/server/static/tournaments.js";
import { cricketMarks } from "../../src/localdarts/server/static/neu/model.js";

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
  get childElementCount() { return this.children.length; }
  append(...children) { this.children.push(...children); }
  appendChild(child) { this.append(child); return child; }
  replaceChildren(...children) { this._text = ""; this.children = children; }
  before() {}
  after() {}
  setAttribute(key, value) { this.attributes[key] = String(value); }
  addEventListener(name, callback) { this.listeners[name] = callback; }
  getAttribute(key) { return this.attributes[key]; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 480, height: 480 }; }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  querySelectorAll(selector) {
    const matches = (n) => {
      const attr = /^\[([^=\]]+)(?:="([^"]*)")?\]$/.exec(selector);
      if (attr) return Object.hasOwn(n.attributes || {}, attr[1]) && (attr[2] === undefined || n.attributes[attr[1]] === attr[2]);
      return n.tagName === selector;
    };
    return this.children.flatMap((c) => c instanceof Element ? [...(matches(c) ? [c] : []), ...c.querySelectorAll(selector)] : []);
  }
  insertAdjacentHTML(_where, markup) {
    const stack = [this];
    for (const token of markup.matchAll(/<\/?[a-z][^>]*>|[^<]+/gi)) {
      const text = token[0];
      if (text.startsWith("</")) { if (stack.length > 1) stack.pop(); continue; }
      if (!text.startsWith("<")) { if (text.trim()) stack.at(-1).append(text); continue; }
      const tag = /^<([a-z]+)/i.exec(text)[1];
      const node = new Element(tag);
      for (const attr of text.matchAll(/([\w-]+)="([^"]*)"/g)) {
        node.setAttribute(attr[1], attr[2]);
        if (attr[1].startsWith("data-")) node.dataset[attr[1].slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = attr[2];
      }
      stack.at(-1).append(node);
      if (!text.endsWith("/>")) stack.push(node);
    }
  }
  focus() {}
  showModal() { this.open = true; }
  close(value) {
    if (value !== undefined) this.returnValue = value;
    this.open = false;
    this.listeners.close?.();
  }
}

export async function liveHarness(matchState, live, { initialLive = false, postResponse = null, requestTimeoutMs = null,
  randomUUID = () => "test-command", configResponse = null, snapshotResponse = null, exportStatusResponse = null,
  matchList = [] } = {}) {
  const html = readFileSync(new URL("../../src/localdarts/server/static/index.html", import.meta.url), "utf8");
  const nodes = new Map();
  for (const match of html.matchAll(/<([a-z][a-z0-9]*)\b([^>]*\bid="([^"]+)"[^>]*)>/g)) {
    const node = new Element(match[1]);
    node.hidden = /\bhidden\b/.test(match[2]);
    for (const attr of match[2].matchAll(/(data-[\w-]+)="([^"]*)"/g)) node.setAttribute(attr[1], attr[2]);
    nodes.set(match[3], node);
  }
  nodes.get("turn-status").append(nodes.get("turn-instruction"), nodes.get("turn-technical"));
  nodes.get("play-title").parentElement = new Element();
  nodes.get("start").append(new Element("h1"));
  nodes.get("tournament-form").elements = { count: new Element("select"), rules_version: new Element("select") };
  const mult = [1, 2, 3].map((m) => Object.assign(new Element("button"), { dataset: { m: String(m) } }));
  const document = {
    getElementById: (id) => nodes.get(id) ?? null,
    createElement: (tag) => new Element(tag),
    addEventListener() {},
    querySelectorAll(selector) {
      if (selector === '[data-action="recapture-empty"]') {
        return [...nodes.values()].filter((n) => n.getAttribute("data-action") === "recapture-empty");
      }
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
  let now = 0;
  const startedAt = Date.now();
  class ClockDate extends Date { static now() { return startedAt + now; } }
  class Socket {
    constructor() { sockets.push(this); }
    close() { this.onclose?.(); }
  }
  let source = readFileSync(new URL("../../src/localdarts/server/static/app.js", import.meta.url), "utf8");
  // Nur den ESM-Import ersetzen; der komplette Anwendungscode einschließlich
  // main(), connect(), ws.onmessage und render() läuft unverändert.
  source = source.replace(/^import\s+\{ createCaller \}\s+from\s+["']\.\/caller\.js["'];?/m, "");
  source = source.replace(/^import\s+(\{[^}]+\})\s+from\s+["']\.\/logic\.js["'];?/m, "const $1 = logic;");
  source = source.replace(/^import\s+\{[^}]+\}\s+from\s+["']\.\/board\.js["'];?/m,
    "const { boardMarkup, segmentAt, clickToBoard, labelOffsets, escapeHTML } = board;");
  source = source.replace(/^import\s+(\{[^}]+\})\s+from\s+["']\.\/correction\.js["'];?/m, "const $1 = correction;");
  source = source.replace(/^import\s+(\{[^}]+\})\s+from\s+["']\.\/profiles_ui\.js["'];?/m, "const $1 = profiles;");
  source = source.replace(/^import\s+(\{[^}]+\})\s+from\s+["']\.\/modes\/index\.js["'];?/m, "const $1 = modes;");
  source = source.replace(/^import\s+(\{[^}]+\})\s+from\s+["']\.\/tournaments\.js["'];?/m, "const $1 = tournaments;");
  source = source.replace(/^import\s+\{ cricketMarks \}\s+from\s+["']\.\/neu\/model\.js["'];?/m, "");
  const search = `?match=m1${requestTimeoutMs === null ? "" : `&request_timeout_ms=${requestTimeoutMs}`}`;
  const context = {
    logic, board, correction, profiles, modes, tournaments, cricketMarks, document,
    createCaller: () => ({ observe() {}, reset() {}, mount() {} }),
    location: { search, href: `http://127.0.0.1:8765/alt${search}`, pathname: "/alt", protocol: "http:" },
    window: { scrollTo() {} },
    URL, URLSearchParams, AbortController, WebSocket: Socket,
    history: { replaceState() {} },
    crypto: { randomUUID },
    console,
    Date: ClockDate,
    performance: { now: () => now },
    setTimeout: (fn, delay = 0) => { timers.set(++timerId, { fn, at: now + delay }); return timerId; },
    clearTimeout: (id) => timers.delete(id),
    fetch: async (url, init) => {
      requests.push({ url, init });
      if (configResponse && String(url).endsWith("/config")) return configResponse(url, init);
      if (snapshotResponse && url === "/api/live/snapshot") return snapshotResponse(url, init);
      if (exportStatusResponse && String(url).endsWith("/export-status")) {
        const status = exportStatusResponse(url);
        return { status: status === null ? 404 : 200, json: async () => status };
      }
      if (init.method === "POST" && postResponse) return postResponse(url, init);
      const data = url === "/api/live" ? live
        : url.startsWith("/api/tournaments/by-match/") ? { tournament_id: null }
        : url === "/api/matches?unfinished=true" ? { matches: matchList }
        : init.method === "POST" ? { status: "ACCEPTED", state: matchState } : matchState;
      return { status: 200, json: async () => data };
    },
  };
  runInNewContext(source, context, { filename: "app.js" });
  const settle = async () => { for (let i = 0; i < 5; i++) await new Promise(setImmediate); };
  const advanceTime = async (ms) => {
    const end = now + ms;
    while (true) {
      const next = [...timers].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
      if (!next) break;
      const [id, timer] = next;
      now = timer.at;
      timers.delete(id);
      await timer.fn();
      await settle();
    }
    now = end;
    await settle();
  };
  await settle();
  if (!sockets.length) failures.push("Kein WebSocket geöffnet");
  sockets[0]?.onopen?.();
  if (initialLive) sockets[0]?.onmessage?.({ data: JSON.stringify({ type: "live", live }) });
  await settle();
  return {
    requests, nodes, failures, advanceTime,
    async click(id) { nodes.get(id).listeners.click(); await settle(); },
    async clickSlot(index) { nodes.get("slots").children[index].children[0].listeners.click(); await settle(); },
    async clickBoard(x, y) { nodes.get("board-host").querySelector("svg").listeners.click({ clientX: x, clientY: y }); await settle(); },
    async message(message) { sockets.at(-1).onmessage({ data: JSON.stringify(message) }); await settle(); },
    async previousSocketMessage(message) { sockets.at(-2).onmessage({ data: JSON.stringify(message) }); await settle(); },
    async rawMessage(data) { sockets.at(-1).onmessage({ data }); await settle(); },
    async enterMatch(id) {
      context.enterMatch(id);
      await settle();
      sockets.at(-1).onopen?.();
      await settle();
    },
    // Verbindungsabbruch, Ablauf des Wiederverbindungs-Timers, neuer Socket (ohne live-Nachricht).
    async disconnect() { sockets.at(-1).close(); await settle(); },
    async reconnect() {
      sockets.at(-1).close();
      await advanceTime(500);  // only reconnect backoff; do not fire unrelated watchdogs
      await settle();
      sockets.at(-1).onopen?.();
      await settle();
    },
    async clickNumber() { nodes.get("numbers").children[0].listeners.click(); await settle(); },
    text() { return [...nodes.values()].filter((n) => !n.hidden).map((n) => n.textContent).join("\n"); },
  };
}
