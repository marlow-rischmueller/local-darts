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
    classList: { toggle() {} },
    replaceChildren(...children) { this.children = children; },
    addEventListener(name, fn) { this.events[name] = fn; },
    setAttribute(name, value) { this.attributes.set(name, value); },
    removeAttribute(name) { this.attributes.delete(name); },
    showModal() { this.open = true; },
    close(value = this.returnValue) { this.open = false; this.returnValue = value; this.onclose?.(); },
    focus() {},
  };
}

async function setup(t, last = { players: ["Gast", "Anna"], profiles: { Gast: null, Anna: "anna" } }) {
  const previousDocument = globalThis.document;
  globalThis.document = { querySelectorAll: () => [] };
  t.after(() => { globalThis.document = previousDocument; });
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
  let pendingCatalog = null;
  let running = [];
  let unknown = [];
  const posted = [];
  const entered = [];
  const ui = createProfileUI({
    $,
    api: async (method, path, body) => {
      if (path.startsWith("/api/profiles?")) {
        await pendingCatalog;
        return { code: 200, data: { profiles, avatars: [] } };
      }
      if (path === "/api/match-setup/last") {
        return { code: 200, data: { ...RULES, ...last } };
      }
      if (path === "/api/match-setup") {
        return { code: 200, data: { server_start_id: "start", last_config: { ...RULES, ...last } } };
      }
      assert.equal(method, "POST");
      posted.push(body);
      const bad = body.lineup?.find((place) => place.profile_id && !profiles.some(
        (row) => row.profile_id === place.profile_id && !row.archived));
      if (bad) return { code: 409, data: { detail: "profile_unavailable", slot: bad.slot,
        reason: profiles.some((row) => row.profile_id === bad.profile_id) ? "archived" : "missing" } };
      const guests = body.lineup.filter((place) => "guest_name" in place);
      const empty = guests.find((place) => !place.guest_name.trim());
      if (empty) return { code: 422, data: { detail: "empty_guest_name", slot: empty.slot } };
      if (new Set(guests.map((place) => place.guest_name.trim())).size !== guests.length) {
        return { code: 422, data: { detail: "duplicate_players" } };
      }
      if (unknown.length) return { code: 409, data: { detail: "match_status_unknown", matches: unknown } };
      if (running.length && running.some((match) => !body.replace_match_ids?.includes(match.match_id))) {
        return { code: 409, data: { detail: "match_in_progress", matches: running } };
      }
      return { code: 201, data: { match_id: "m" } };
    },
    el: (_tag, _class, text) => control(text),
    show: (node, text) => { node.textContent = text; },
    enterMatch(id) { entered.push(id); },
  });
  ui.setup();
  await ui.refreshStart();
  return {
    $,
    setSlot(value) {
      $("profile2").value = value;
      start.events.change({ target: $("profile2") });
    },
    setGuest(slot, value) {
      const target = $(`p${slot}`);
      target.value = value;
      start.events.input?.({ target });
    },
    async refresh(rows) {
      profiles = rows;
      await ui.refreshStart();
    },
    async loadWhileInGame(rows) {
      profiles = rows;
      await ui.refreshCardAvatars();
    },
    returnWhileLoading() {
      const { promise, resolve } = Promise.withResolvers();
      pendingCatalog = promise;
      return { done: ui.refreshStart(), resolve };
    },
    submit: () => start.events.submit({ preventDefault() {} }),
    setRunning(matches) { running = matches; },
    setUnknown(matches) { unknown = matches; },
    posted,
    entered,
  };
}

const runningMatch = { match_id: "old", players: ["Anna", "Ben"], scores: { Anna: 441, Ben: 501 } };

test("Unklarer Spielstatus meldet die Partie und bietet keinen Ersatzstart an", async (t) => {
  const { $, submit, setUnknown, posted, entered } = await setup(t);
  setUnknown([{ match_id: "alt-1", status: "STATUS_UNKLAR" }]);
  await submit();
  assert.match($("start-msg").textContent, /Spielstatus unklar.*alt-1/s);
  assert.notEqual($("replace-confirm").open, true);
  assert.equal(posted.length, 1);
  assert.deepEqual(entered, []);
});

test("Neustart warnt mit Namen und Restpunkten, Abbrechen sendet keinen Ersatzstart", async (t) => {
  const { $, submit, setRunning, posted, entered } = await setup(t);
  setRunning([runningMatch]);
  const submission = submit();
  await Promise.resolve();
  assert.equal($("replace-confirm").open, true);
  assert.match($("replace-warning").textContent, /Es läuft noch ein Spiel.*Anna.*441.*Ben.*501/s);
  assert.match($("replace-warning").textContent, /Das alte wird beendet/);
  assert.equal($("start-play").disabled, true);
  $("replace-confirm").close("no");
  await submission;
  assert.equal(posted.length, 1);
  assert.equal("replace_match_ids" in posted[0], false);
  assert.deepEqual(entered, []);
  assert.equal($("start-play").disabled, false);
});

test("Bestätigung wiederholt dieselbe Aufstellung und nennt alle angezeigten Altspiele", async (t) => {
  const { $, submit, setRunning, posted, entered } = await setup(t);
  setRunning([runningMatch, { match_id: "older", players: ["Cleo"], scores: { Cleo: 301 } }]);
  const submission = submit();
  await Promise.resolve();
  assert.equal($("replace-confirm").open, true);
  assert.match($("replace-warning").textContent, /Anna.*441.*Cleo.*301/s);
  $("replace-confirm").close("yes");
  await submission;
  assert.deepEqual(posted[1], { ...posted[0], replace_match_ids: ["old", "older"] });
  assert.deepEqual(entered, ["m"]);
});

function assertRefused($, label) {
  const slot = $("profile2");
  assert.equal(slot.value, ANNA.profile_id);
  assert.equal($("profile-error-2").textContent, label);
  assert.equal(slot.attributes.get("aria-invalid"), "true");
  assert.equal($("start-play").disabled, false);
  assert.equal($("start-last").disabled, false);
  assert.equal($("start-preferred").disabled, true);
  assert.equal($("start-preferred").hidden, true);
}

const both = [{ slot: 1, guest_name: "Gast" }, { slot: 2, profile_id: ANNA.profile_id }];

for (const [label, rows] of [
  ["Profil archiviert – bitte neu wählen", [{ ...ANNA, archived: true }]],
  ["Profil nicht verfügbar – bitte neu wählen", []],
]) {
  test(label, async (t) => {
    const { $, setSlot, loadWhileInGame, returnWhileLoading, submit, posted } = await setup(t);
    setSlot("anna");
    await loadWhileInGame(rows);
    const refresh = returnWhileLoading();
    try {
      await submit();
      assert.deepEqual(posted.map((body) => body.lineup), [both]);
      assertRefused($, label);
    } finally {
      refresh.resolve();
      await refresh.done;
    }
    await submit();
    assert.deepEqual(posted.map((body) => body.lineup), [both, both]);
    assertRefused($, label);
  });
}

test("Wie zuletzt sendet archivierte UUID und zeigt die Serverantwort am Platz", async (t) => {
  const { $, setSlot, refresh, submit, posted } = await setup(t);
  await refresh([{ ...ANNA, archived: true }]);
  await $("start-last").events.click();
  assert.deepEqual(posted.map((body) => body.lineup), [both]);
  assertRefused($, "Profil archiviert – bitte neu wählen");
  setSlot("");
  assert.equal($("start-play").disabled, false);
  assert.equal($("p2").hidden, false);
  $("p2").value = "Ersatz";
  await submit();
  assert.deepEqual(posted[1].lineup, [{ slot: 1, guest_name: "Gast" }, { slot: 2, guest_name: "Ersatz" }]);
});

test("Nach Wie zuletzt und der Rückkehr zum Start kann Ben aus der Aufstellung entfernt werden", async (t) => {
  const { $, setGuest, refresh, submit, posted, entered } = await setup(t, { players: ["Anna", "Ben"] });
  await $("start-last").events.click();
  assert.deepEqual(posted[0].lineup, [{ slot: 1, guest_name: "Anna" }, { slot: 2, guest_name: "Ben" }]);
  assert.equal(entered.length, 1);
  await refresh([ANNA]); // „Neues 501“ lädt den Katalog für dasselbe Formular neu.
  assert.equal($("p2").value, "Ben");
  setGuest(2, "");
  await submit();
  assert.deepEqual(posted[1].lineup, [{ slot: 1, guest_name: "Anna" }]);
  assert.equal(entered.length, 2);
});

test("Leerzeichenplätze und doppelte Gastnamen bleiben Serverentscheidung", async (t) => {
  const { $, submit, posted, entered } = await setup(t);
  $("p1").value = "Anna ";
  $("p2").value = "   ";
  $("p4").value = " anna ";
  await submit();
  assert.deepEqual(posted[0].lineup, [
    { slot: 1, guest_name: "Anna " }, { slot: 2, guest_name: "   " }, { slot: 4, guest_name: " anna " },
  ]);
  assert.equal(entered.length, 0);
  assert.equal($("profile-error-2").textContent, "Gastname fehlt – bitte eingeben");
  assert.equal($("p2").attributes.get("aria-invalid"), "true");
  $("p2").value = "";
  await submit();
  assert.deepEqual(posted[1].lineup, [{ slot: 1, guest_name: "Anna " }, { slot: 4, guest_name: " anna " }]);
  assert.equal(entered.length, 1);
  $("p2").value = "Anna";
  await submit();
  assert.deepEqual(posted[2].lineup, [
    { slot: 1, guest_name: "Anna " }, { slot: 2, guest_name: "Anna" }, { slot: 4, guest_name: " anna " },
  ]);
  assert.equal(entered.length, 1);
  assert.equal($("start-msg").textContent, "Spielernamen müssen verschieden sein.");
});

for (const empty of ["", "   "]) {
  test(`Wie zuletzt sendet auch den ungültigen Gastplatz (${JSON.stringify(empty)})`, async (t) => {
    const { $, setGuest, submit, posted, entered } = await setup(t, { players: ["Anna ", empty, "Ben"] });
    const places = [
      { slot: 1, guest_name: "Anna " }, { slot: 2, guest_name: empty }, { slot: 3, guest_name: "Ben" },
    ];
    await $("start-last").events.click();
    assert.deepEqual(posted[0].lineup, places);
    assert.deepEqual(entered, []);
    assert.equal($("profile-error-2").textContent, "Gastname fehlt – bitte eingeben");
    await submit();
    assert.deepEqual(posted[1].lineup, places);
    assert.deepEqual(entered, []);
    setGuest(2, "");
    await submit();
    assert.deepEqual(posted[2].lineup, [places[0], places[2]]);
    assert.equal(entered.length, 1);
    setGuest(2, "Clara");
    await submit();
    assert.deepEqual(posted[3].lineup, [places[0], { slot: 2, guest_name: "Clara" }, places[2]]);
    assert.equal(entered.length, 2);
  });
}

test("Eine geänderte Spielerauswahl übernimmt keinen alten Leerplatz", async (t) => {
  const { $, setSlot, submit, posted, entered } = await setup(t, { players: ["Gast", ""] });
  await $("start-last").events.click();
  assert.equal($("profile-error-2").textContent, "Gastname fehlt – bitte eingeben");
  setSlot("anna");
  setSlot("");
  await submit();
  assert.deepEqual(posted[1].lineup, [{ slot: 1, guest_name: "Gast" }]);
  assert.equal(entered.length, 1);
});
