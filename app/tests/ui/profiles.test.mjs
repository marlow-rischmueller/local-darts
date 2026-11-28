import assert from "node:assert/strict";
import test from "node:test";
import { createProfileUI } from "../../src/localdarts/server/static/profiles_ui.js";

const RULES = { start_score: 501, in_rule: "STRAIGHT", out_rule: "DOUBLE",
  legs_to_win_set: 1, sets_to_win_match: 1 };
const ANNA = { profile_id: "anna", name: "Anna", archived: false, prefs: RULES };
const controls = ["start-play", "start-last", "start-preferred"];

function control(textContent = "") {
  return {
    textContent,
    value: "",
    hidden: false,
    disabled: false,
    children: [],
    events: {},
    attributes: new Map(),
    replaceChildren(...children) { this.children = children; },
    addEventListener(name, fn) { this.events[name] = fn; },
    setAttribute(name, value) { this.attributes.set(name, value); },
    removeAttribute(name) { this.attributes.delete(name); },
  };
}

async function setup() {
  const nodes = new Map();
  const $ = (id) => {
    if (!nodes.has(id)) nodes.set(id, control());
    return nodes.get(id);
  };
  const start = $("new");
  start.elements = { namedItem: $ };
  $("p1").value = "Gast";
  for (const [key, value] of Object.entries(RULES)) $(key).value = String(value);
  let profiles = [ANNA];
  const posted = [];
  const ui = createProfileUI({
    $,
    api: async (method, path, body) => {
      if (path.startsWith("/api/profiles?")) return { code: 200, data: { profiles, avatars: [] } };
      if (path === "/api/match-setup/last") {
        return { code: 200, data: { ...RULES, players: ["Gast", "Anna"], profiles: { Gast: null, Anna: "anna" } } };
      }
      assert.equal(method, "POST");
      posted.push(body);
      return { code: 201, data: { match_id: "m" } };
    },
    el: (_tag, _class, text) => control(text),
    show: (node, text) => { node.textContent = text; },
    enterMatch() {},
  });
  ui.setup();
  await ui.refreshStart();
  return {
    $,
    setSlot(value) {
      $("profile2").value = value;
      start.events.change({ target: $("profile2") });
    },
    async refresh(rows) {
      profiles = rows;
      await ui.refreshStart();
    },
    submit: () => start.events.submit({ preventDefault() {} }),
    posted,
  };
}

function assertBlocked($, label) {
  const slot = $("profile2");
  const placeholder = slot.children.find((option) => option.value === slot.value);
  assert.equal(placeholder?.textContent, label);
  assert.equal(placeholder?.disabled, true);
  assert.equal(slot.attributes.get("aria-invalid"), "true");
  assert.ok(controls.every((id) => $(id).disabled));
}

for (const [label, rows] of [
  ["Profil archiviert – bitte neu wählen", [{ ...ANNA, archived: true }]],
  ["Profil nicht verfügbar – bitte neu wählen", []],
]) {
  test(label, async () => {
    const { $, setSlot, refresh, submit, posted } = await setup();
    setSlot("anna");
    assert.equal($("start-play").disabled, false);
    await refresh(rows);
    assertBlocked($, label);
    await submit();
    assert.deepEqual(posted, []);
    await refresh([ANNA]);
    assertBlocked($, label);
    setSlot("anna");
    assert.equal($("start-play").disabled, false);
    await submit();
    assert.deepEqual(posted.map(({ players, profiles }) => [players, profiles]),
      [[["Gast", "Anna"], { Gast: null, Anna: "anna" }]]);
  });
}

test("Wie zuletzt markiert den archivierten Platz bis zur ausdrücklichen Gastwahl", async () => {
  const { $, setSlot, refresh, submit, posted } = await setup();
  await refresh([{ ...ANNA, archived: true }]);
  await $("start-last").events.click();
  assertBlocked($, "Profil archiviert – bitte neu wählen");
  await submit();
  assert.deepEqual(posted, []);
  setSlot("");
  assert.equal($("start-play").disabled, false);
  assert.equal($("p2").hidden, false);
  $("p2").value = "Ersatz";
  await submit();
  assert.deepEqual(posted[0].profiles, { Gast: null, Ersatz: null });
});
