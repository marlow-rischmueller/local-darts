import test from "node:test";
import assert from "node:assert/strict";
import { parseRoute, parentRoute } from "../../src/localdarts/server/static/neu/model.js";
import { assessment, extent, mapRange, offset, sampleText, spreadLinks } from "../../src/localdarts/server/static/neu/spread.js";

test("Streuung führt zum zugehörigen Profil oder zum Spielende zurück", () => {
  for (const [kind, page] of [["profil", "profile"], ["spiel", "sieg"]]) {
    const route = parseRoute(`#/streuung/${kind}/a%20b`);
    assert.equal(route.page, "streuung");
    assert.equal(parentRoute(route), `#/${page}/a%20b`);
  }
  const links = spreadLinks("m", { "<Gast>": null, "A&B": "p" });
  assert.match(links, /#\/streuung\/spiel\/m/);
  assert.match(links, /A&amp;B/);
  assert.doesNotMatch(links, /Gast/);
});

test("Stichprobe, Anteil und Schwellen", () => {
  assert.match(sampleText({ used: 0, excluded: { manual: 0 } }), /0 ausgeschlossen \(0 %\)/);
  assert.match(sampleText({ used: 6, excluded: { manual: 1, corrected: 1 } }), /2 ausgeschlossen \(25,0 %\).*1 manuell.*1 korrigiert/);
  assert.match(assessment(0), /60 Darts/);
  assert.match(assessment(59), /1 Dart bis/);
  assert.equal(assessment(60), "vorläufig");
  assert.equal(assessment(149), "vorläufig");
  assert.equal(assessment(150), "belastbar");
});

test("Gleicher Achsenmaßstab, Richtung und Farbskala innerhalb des Doppelrings", () => {
  assert.equal(extent([{ dx: -51, dy: 17 }, { dx: 4, dy: 59 }]), 60);
  assert.equal(offset(-2.51, 4), "2,5 mm nach links und 4,0 mm nach oben");
  assert.equal(offset(0.01, -0.01), "0,0 mm");
  assert.equal(offset(5, -2), "5,0 mm nach rechts und 2,0 mm nach unten");
  assert.deepEqual(mapRange({ size: 3, step: 150, origin: -150, values: [0, 3, 0, 2, 5, 6, 0, 4, 0] }),
    { low: 2, high: 6 });
});
