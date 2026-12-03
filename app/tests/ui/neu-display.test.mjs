import test from "node:test";
import assert from "node:assert/strict";
import { changeOption, displayClasses, loadDisplay, saveDisplay, applyDisplay, displayMarkup, motionKey, DISPLAY_KEY } from "../../src/localdarts/server/static/neu/display.js";
import { DISPLAY_DEFAULTS } from "../../src/localdarts/server/static/logic.js";

const fakeStore = (initial = {}) => { const m = { ...initial }; return { getItem: (k) => m[k] ?? null, setItem: (k, v) => { m[k] = v; }, m }; };
const fakeRoot = () => { const set = new Set(); return { set, classList: { toggle: (n, on) => (on ? set.add(n) : set.delete(n)) } }; };

test("Standard: keine Klassen; Systemwunsch reduzierte Bewegung wird übernommen", () => {
  assert.deepEqual(displayClasses(DISPLAY_DEFAULTS, false), []);
  assert.deepEqual(displayClasses(DISPLAY_DEFAULTS, true), ["rm"]);
});

test("Schriftgröße in drei Stufen, ungültige Werte fallen auf 100", () => {
  assert.deepEqual(displayClasses(changeOption(DISPLAY_DEFAULTS, "font", 125), false), ["fs-125"]);
  assert.deepEqual(displayClasses(changeOption(DISPLAY_DEFAULTS, "font", "150"), false), ["fs-150"]);
  assert.equal(changeOption(DISPLAY_DEFAULTS, "font", 999).fontPercent, 100);
});

test("Hoher Kontrast und Bewegung ausdrücklich normal trotz Systemwunsch", () => {
  const o = changeOption(changeOption(DISPLAY_DEFAULTS, "contrast", true), "motion", "off");
  assert.deepEqual(displayClasses(o, true), ["hc", "rm-off"]);
  assert.equal(motionKey(o), "off");
  assert.equal(motionKey(changeOption(o, "motion", "on")), "on");
  assert.equal(motionKey(changeOption(o, "motion", "auto")), "auto");
});

test("Speichern und Laden (gleicher Schlüssel wie bisherige Oberfläche); kaputter Speicher = Standard", () => {
  const store = fakeStore();
  const o = changeOption(DISPLAY_DEFAULTS, "font", 150);
  saveDisplay(o, store);
  assert.ok(store.m[DISPLAY_KEY]);
  assert.deepEqual(loadDisplay(store), o);
  assert.deepEqual(loadDisplay(fakeStore({ [DISPLAY_KEY]: "{kaputt" })), DISPLAY_DEFAULTS);
  assert.deepEqual(loadDisplay({ getItem() { throw new Error("gesperrt"); } }), DISPLAY_DEFAULTS);
  assert.doesNotThrow(() => saveDisplay(o, { setItem() { throw new Error("voll"); } }));
});

test("applyDisplay setzt und entfernt Klassen", () => {
  const root = fakeRoot();
  applyDisplay(changeOption(DISPLAY_DEFAULTS, "contrast", true), root, false);
  assert.deepEqual([...root.set], ["hc"]);
  applyDisplay(DISPLAY_DEFAULTS, root, false);
  assert.equal(root.set.size, 0);
});

test("Markup: aktuelle Auswahl markiert, beschriftet", () => {
  const html = displayMarkup(changeOption(DISPLAY_DEFAULTS, "font", 125));
  assert.match(html, /data-val="125" aria-pressed="true"/);
  assert.match(html, /data-val="100" aria-pressed="false"/);
  assert.match(html, /Hoher Kontrast/);
  assert.match(html, /data-disp="motion" data-val="auto" aria-pressed="true"/);
});
