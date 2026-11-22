// F3.8a: Tabellentest des reinen Tastatur-Zustandsautomaten (ohne Timer, Zeit wird übergeben).
import test from "node:test";
import assert from "node:assert/strict";
import { keyEntryInit, keyEntry, keyEntryTimeout, keyEntryText } from "../../src/localdarts/server/static/logic.js";

// Spielt Tasten [key, nowMs] ab und liefert die Aktionsfolge (inkl. then-Ketten flach aufgelöst).
function run(steps, start = keyEntryInit()) {
  let state = start;
  const actions = [];
  for (const [key, t, mods] of steps) {
    const r = keyEntry(state, key, t ?? 0, mods);
    state = r.state;
    for (let a = r.action; a; a = a.then) actions.push(a.type === "submit" ? `submit:${a.segment}` : a.type === "multiplier" ? `mult:${a.value}` : a.type);
  }
  return { state, actions };
}

const table = [
  ["T 2 0 -> T20", [["T"], ["2"], ["0"]], ["mult:3", "pending", "submit:T20"]],
  ["D 1 6 -> D16", [["D"], ["1"], ["6"]], ["mult:2", "pending", "submit:D16"]],
  ["5 -> S5 sofort", [["5"]], ["submit:S5"]],
  ["9 -> S9 sofort", [["9"]], ["submit:S9"]],
  ["1 5 -> S15", [["1"], ["5"]], ["pending", "submit:S15"]],
  ["1 0 -> S10", [["1"], ["0"]], ["pending", "submit:S10"]],
  ["2 0 -> S20", [["2"], ["0"]], ["pending", "submit:S20"]],
  ["2 7 -> S2 und neue 7", [["2"], ["7"]], ["pending", "submit:S2", "submit:S7"]],
  ["2 1 -> S2 und neue 1 wartet", [["2"], ["1"]], ["pending", "submit:S2", "pending"]],
  ["Kleinbuchstaben t 1 9", [["t"], ["1"], ["9"]], ["mult:3", "pending", "submit:T19"]],
  ["B einfach -> S25", [["B"]], ["submit:S25"]],
  ["D B -> D25", [["D"], ["B"]], ["mult:2", "submit:D25"]],
  ["T B -> abgewiesen", [["T"], ["B"]], ["mult:3", "reject"]],
  ["M -> Miss", [["M"]], ["submit:MISS"]],
  ["0 als erste Ziffer -> Miss", [["0"]], ["submit:MISS"]],
  ["Backspace ohne Puffer", [["Backspace"]], ["none"]],
  ["1 Backspace verwirft", [["1"], ["Backspace"]], ["pending", "clear"]],
  ["1 M sendet S1, dann Miss", [["1"], ["M"]], ["pending", "submit:S1", "submit:MISS"]],
  ["1 B sendet S1, dann S25", [["1"], ["B"]], ["pending", "submit:S1", "submit:S25"]],
  ["Strg+5 ignoriert", [["5", 0, { ctrlKey: true }]], ["none"]],
  ["Alt+T ignoriert", [["T", 0, { altKey: true }]], ["none"]],
  ["Meta+M ignoriert", [["m", 0, { metaKey: true }]], ["none"]],
  ["Pfeil/Enter/Escape unberührt", [["ArrowLeft"], ["Enter"], ["Escape"], ["x"]], ["none", "none", "none", "none"]],
];

for (const [name, steps, expected] of table) {
  test(`keyEntry: ${name}`, () => assert.deepEqual(run(steps).actions, expected));
}

test("keyEntry: Zustand ist unveränderlich", () => {
  const s0 = keyEntryInit();
  const frozen = Object.freeze({ ...s0 });
  const r = keyEntry(frozen, "1", 10);
  assert.deepEqual(frozen, s0);
  assert.notEqual(r.state, frozen);
});

test("keyEntry: Multiplikator wird nach Absenden zurückgesetzt, sonst bleibt er", () => {
  assert.equal(run([["T"]]).state.multiplier, 3);
  assert.equal(run([["T"], ["2"], ["0"]]).state.multiplier, 1);
  assert.equal(run([["T"], ["B"]]).state.multiplier, 3);
  assert.equal(run([["D"], ["2"], ["7"]]).state.multiplier, 1);
});

test("keyEntry: Segment und Multiplikator der Folge T 1 5", () => {
  const r = run([["T"], ["1"], ["5"]]);
  assert.deepEqual(r.actions, ["mult:3", "pending", "submit:T15"]);
});

test("keyEntry: gesetzter Multiplikator von außen (Knopfklick) wird übernommen", () => {
  const s = { ...keyEntryInit(), multiplier: 2 };
  assert.deepEqual(run([["5"]], s).actions, ["submit:D5"]);
});

test("keyEntryTimeout: 1 wartet 600 ms, dann S1", () => {
  let r = keyEntry(keyEntryInit(), "1", 1000);
  assert.equal(r.action.type, "pending");
  assert.equal(keyEntryTimeout(r.state, 1599).action.type, "none");
  const t = keyEntryTimeout(r.state, 1600);
  assert.deepEqual(t.action, { type: "submit", segment: "S1" });
  assert.equal(t.state.digit, null);
});

test("keyEntryTimeout: Triple/Double bleibt bis Ablauf erhalten und wird danach zurückgesetzt", () => {
  const a = keyEntry(keyEntryInit(), "D", 0).state;
  const r = keyEntry(a, "2", 100);
  const t = keyEntryTimeout(r.state, 800);
  assert.equal(t.action.segment, "D2");
  assert.equal(t.state.multiplier, 1);
});

test("keyEntryTimeout: ohne Puffer nichts", () => {
  assert.equal(keyEntryTimeout(keyEntryInit(), 99999).action.type, "none");
});

test("keyEntry: zweite Ziffer nach Fristablauf wird nicht mehr als Zehnerzahl gewertet", () => {
  const r = keyEntry(keyEntryInit(), "1", 0);
  const late = keyEntry(r.state, "5", 700);
  const types = []; for (let a = late.action; a; a = a.then) types.push(a.type === "submit" ? a.segment : a.type);
  assert.deepEqual(types, ["S1", "S5"]);
});

test("keyEntryText: sichtbarer Puffer", () => {
  assert.equal(keyEntryText(keyEntryInit()), "");
  const d = keyEntry(keyEntryInit(), "D", 0).state;
  assert.equal(keyEntryText(d), "Eingabe: D…");
  assert.equal(keyEntryText(keyEntry(d, "1", 5).state), "Eingabe: D1…");
  assert.equal(keyEntryText(keyEntry(keyEntryInit(), "1", 5).state), "Eingabe: S1…");
});
