// P1.4 W2: the restart guard hint from /api/live reaches the live status line and disappears again.
import test from "node:test";
import assert from "node:assert/strict";
import { liveHarness } from "./live-harness.mjs";

const state = {
  match_id: "m1", revision: 3, status: "LAEUFT", mode: "AUTOMATIK_FREI",
  current_player: "Anna", current_visit_id: "v0001", phase: "OFFEN",
  board: "UNBEKANNT", armed: false, darts: [],
  visit_start_score: 501, scores: { Anna: 501, Ben: 501 },
  legs: { Anna: 0, Ben: 0 }, sets: { Anna: 0, Ben: 0 },
  provisional_checkout: false, provisional_bust: false, winner: null,
  visit_phases: { v0001: "OFFEN" }, warnings: [],
};
const live = { enabled: true, running: true, ready: true, automation: "aktiv", notice: null,
  attached_match: "m1", visit_guard: null };
const hint = "Kamera neu gestartet: Treffer dieses Durchgangs bleiben erhalten. Weitere Darts manuell eintragen, dann „Weiter“.";

test("visit guard hint is shown in the live status and cleared after Weiter", async () => {
  const ui = await liveHarness(state, live, { initialLive: true });
  const text = () => ui.nodes.get("live-status").textContent;
  assert.doesNotMatch(text(), /Kamera neu gestartet/);
  await ui.message({ type: "live", live: { ...live, visit_guard: hint } });
  assert.ok(text().includes(hint), text());
  await ui.message({ type: "live", live: { ...live, visit_guard: null } });
  assert.doesNotMatch(text(), /Kamera neu gestartet/);
  assert.deepEqual(ui.failures, []);
});
