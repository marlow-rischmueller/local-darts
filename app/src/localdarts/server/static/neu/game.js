/* U-Neu: Spielansicht. Board, Scores, Checkout-Vorschlag, Legs/Sets; Korrektur per Tippen und per Pfeiltasten.
   Zustand kommt vom Server (GET + WebSocket); jede Eingabe ist ein Kommando an /api/matches/{id}/commands. */
import { boardMarkup, segmentAt, clickToBoard } from "../board.js";
import { arcadeBoardMarkup } from "../modes/index.js";
import {
  battleshipBoards, battleshipFields, battleshipLegend, battleshipSunk, bingoGrid, canReviewResult, dartFeedback, golfScorecard, newAimGoal,
} from "./arcade.js";
import { keyEntryInit, keyEntry, keyEntryTimeout, keyEntryText, KEY_ENTRY_WAIT_MS, nextPollDelay } from "../logic.js";
import { buildGameView, compactPlayers, currentDarts, canEnterDarts, canCorrect, canCorrectPosition, isEnded, dartPoint } from "./gameview.js";
import { fieldFromSegment, fieldCenter, fieldOutline, fieldLabel, nudgePosition } from "./fieldnav.js";
import { dragThreshold, isOutsideBoard, loupeViewBox, pickLoupeCorner } from "../correction.js";
import { modeSummary, fieldDefaults, de1, markSymbol, deadTargets, bullOffView, routeHash } from "./model.js";
import { rulesHelp } from "../modes/index.js";
import { $, esc, setHTML, api, ico, toast, ask, uuid, backButton, rulesMarkup } from "./ui.js";
import { metaFields } from "../confirmation.js";
import { createReference, createSnapshotPoller, snapshotTiles } from "./reference.js";

const VIEWBOX = "-240 -240 480 480";
const BOARD_EDGE_MM = 225;
const BOARD_LABEL = "Dartboard. Feld antippen, um einen Dart einzutragen oder einen gewählten Dart zu korrigieren.";
const TEST_POLL_MS = 15000;
// Nummer neben dem Punkt: Ausweichrichtung je Dart, damit eng steckende Darts unterscheidbar bleiben.
const MARK_NUM = [{ x: 3.8, y: -2.6, anchor: "start" }, { x: -3.8, y: -2.6, anchor: "end" }, { x: 0, y: 6.8, anchor: "middle" }];

function cricketTable(players) {
  const fields = players[0].marks;
  if (!fields || players.some((player) => player.marks?.length !== fields.length)) return "";
  const headers = players.map((player) => `<th scope="col"${player.active ? ' aria-current="true"' : ""}>${esc(player.name)}</th>`);
  const dead = deadTargets(players);
  const rows = fields.map(({ label }, index) => {
    const isDead = dead.has(label);
    const cells = players.map((player) => {
      const { marks } = player.marks[index];
      const { sym, text } = markSymbol(marks);
      return `<td class="${player.active ? "active " : ""}${marks >= 3 ? "closed" : ""}" aria-label="${esc(isDead ? `${text}, tot` : text)}">${esc(sym)}</td>`;
    });
    return `<tr${isDead ? ' class="dead" data-dead="true"' : ""}><th scope="row">${esc(label)}${isDead ? '<small class="dead-tag">tot</small>' : ""}</th>${cells.join("")}</tr>`;
  });
  return `<div id="g-cricket" class="cricket-scroll" role="region" aria-label="Marks aller Spieler" tabindex="0">
    <table><thead><tr><th scope="col">Feld</th>${headers.join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>
  </div>`;
}

export function createGame({ view, caller, milestones, openFeedback, onEnded, modeFor, bullOff = null }) {
  const G = {
    active: false, matchId: null, state: null, primed: null, live: null, config: null, stats: null, statsKey: null,
    statsBusy: false, socket: null, timer: null, attempt: 0, sel: null, keys: keyEntryInit(), keyTimer: null,
    inflight: new Set(), menuOpen: false, seen: new Set(), gv: null, bullNotice: "",
    testMode: false, testAt: 0, testBusy: false,
  };

  // Leerbild neu aufnehmen (Live-Hinweise, Request-/Kontext-IDs): Logik in reference.js, erscheint nur bei Bedarf.
  const ref = createReference({ api, uuid, getMatchId: () => G.matchId, getLive: () => G.live, getState: () => G.state, onChange: () => render() });
  const snapshots = createSnapshotPoller({ api, onData: (data) => paintSnapshots(data) });

  /* Ein- und Austritt ----------------------------------------------------------------------------------------- */
  function prime(state) { G.primed = state; }

  let aimTimer;
  function clearAimNotice() {
    clearTimeout(aimTimer);
    $("#g-aim-notice")?.replaceChildren();
  }

  function announceAim(goal) {
    clearAimNotice();
    const name = document.createElement("strong");
    name.textContent = goal;
    $("#g-aim-notice").append("Neues Ziel ", name);
    aimTimer = setTimeout(clearAimNotice, 2500);
  }

  function enter(id, reviewVisit = null) {
    leave();
    Object.assign(G, { active: true, matchId: id, state: null, live: null, config: null, stats: null, statsKey: null,
      sel: null, keys: keyEntryInit(), menuOpen: false, seen: new Set(), attempt: 0, bullNotice: "", offline: false,
      testMode: false, testAt: 0, testBusy: false, tournamentId: null, bullLookup: false, reviewVisit });
    ref.reset();
    snapshots.sync(null);
    view.className = "game";
    setHTML(view, `<div class="stage"><div class="game" id="g" data-match="${esc(id)}">
      <div class="topbar">${backButton({ iconOnly: true })}<span class="label" id="g-label"></span><span class="tag t-info testbadge" id="g-test" role="status" hidden title="Testmodus: Bestätigungen für Aufnahmen werden gesammelt.">Test</span><span class="throw" id="g-throw" aria-live="polite"></span>
        <button type="button" class="btn ghost" data-g="rules" aria-label="Regeln" disabled>?</button>
        <button type="button" class="btn ghost" id="g-menu" aria-haspopup="true" aria-expanded="false" aria-label="Menü">${ico("more")}</button></div>
      <div class="boardcell" id="g-bc">${boardMarkup({ id: "g-board", viewBox: VIEWBOX, arcadeOverlay: true })}<div class="loupe" id="g-loupe" data-corner="tl" aria-hidden="true" hidden><svg viewBox="-15 -15 30 30" preserveAspectRatio="xMidYMid slice"><use href="#g-board-art"/></svg><span class="loupe-label"></span></div></div>
      <section class="scores" aria-label="Spielstand">
        <div class="status" id="g-status" role="status" aria-live="polite"></div>
        <div id="g-dart-feedback" aria-live="polite"></div>
        <section class="refbox" id="g-ref" aria-label="Leerbild" hidden>
          <p class="notice" id="g-ref-msg" role="status" aria-live="polite"></p>
          <button type="button" class="btn" id="g-ref-btn" data-g="ref-open">${ico("repeat")} Leerbild neu aufnehmen</button>
          <div class="snaps" id="g-ref-snap" aria-label="Kamerabilder zur Leerbild-Bestätigung"></div></section>
        <div class="plist" id="g-players"></div>
        <div class="visit" id="g-visit"></div>
        <div id="g-co"></div>
        <div id="g-scorecard" hidden></div>
        <div id="g-bull"></div>
        <p class="hint" id="g-hint"></p>
      </section></div></div><div id="g-aim-notice" role="status" aria-atomic="true"></div>`);
    $("#g-board").setAttribute("aria-label", BOARD_LABEL);
    $("#g-board").addEventListener("click", onBoardClick);
    for (const type of ["pointerdown", "pointermove", "pointerup", "pointercancel"]) $("#g-board").addEventListener(type, onBoardPointer);
    $("#g-menu").addEventListener("click", toggleMenu);
    $("#g").addEventListener("click", onGameClick);
    if (G.primed?.match_id === id) applyState(G.primed);
    G.primed = null;
    api("GET", `/api/matches/${encodeURIComponent(id)}/config`).then((r) => {
      if (G.matchId === id && r.code === 200) { G.config = r.data; render(); }
    });
    loadState().then((code) => {
      if (G.matchId !== id || !G.active) return;
      if (code === 404) showMissing();
      else connect();
    });
  }

  function leave() {
    if (!G.active) return;
    G.active = false;
    clearAimNotice();
    const ws = G.socket;
    G.socket = null;
    ws?.close();
    ref.reset();
    snapshots.sync(null);
    clearTimeout(G.timer);
    clearTimeout(G.keyTimer);
    G.matchId = null;
  }

  function showMissing() {
    setHTML($("#g-status"), `${ico("warn")}<span class="grow">Spiel nicht gefunden.</span><a class="btn" href="#/start">Zur Startseite</a>`);
    $("#g-status").className = "status warn";
  }

  /* Serverzustand ---------------------------------------------------------------------------------------------- */
  async function loadState() {
    const id = G.matchId;
    const r = await api("GET", `/api/matches/${encodeURIComponent(id)}`);
    if (G.matchId === id && r.code === 200) applyState(r.data);
    return r.code;
  }

  function applyState(state) {
    if (!G.active || !state || state.match_id !== G.matchId) return;
    if (G.state && state.revision < G.state.revision) return;
    if (G.state && G.state.current_visit_id !== state.current_visit_id) {
      G.sel = null;
      clearTimeout(G.keyTimer);
      G.keys = keyEntryInit();
    }
    const before = G.state;
    G.state = state;
    const goal = newAimGoal(before, state, state === G.primed);
    if (goal) announceAim(goal);
    else if (state.status !== "LAEUFT" || state.presentation?.arcade?.type !== "aim") clearAimNotice();
    if (state.status !== "BEENDET") G.reviewVisit = null;
    const reviewing = canReviewResult(state.presentation) && canCorrectPosition(state)
      && state.darts.some((dart) => dart.visit_id === G.reviewVisit && !dart.removed);
    caller.observe(before, state);
    milestones?.observe(state);
    if (state.presentation?.bull_off && !G.bullLookup) {
      G.bullLookup = true;
      const id = state.match_id;
      api("GET", `/api/tournaments/by-match/${encodeURIComponent(id)}`).then((r) => {
        if (G.matchId !== id || r.code !== 200 || !r.data.tournament_id) return;
        G.tournamentId = r.data.tournament_id;
        applyState(G.state);
      });
    }
    if (state.status === "BEENDET" && !reviewing && (!state.presentation?.bull_off || G.tournamentId)) { onEnded(state.match_id); return; }
    refreshStats();
    refreshTestMode();
    render();
  }

  // Testmodus (Bestätigungsmodus) kennzeichnen: gleiche Quelle wie bisherige Oberfläche (Bestätigungsdokument, meta.confirmation_mode).
  async function refreshTestMode(force = false) {
    const id = G.matchId;
    if (!id || G.testBusy || (!force && Date.now() - G.testAt < TEST_POLL_MS)) return;
    G.testBusy = true;
    G.testAt = Date.now();
    try {
      const r = await api("GET", `/api/matches/${encodeURIComponent(id)}/confirmation`);
      if (G.matchId === id && r.code === 200 && r.data?.match_id === id) {
        const on = metaFields(r.data).mode;
        if (on !== G.testMode) { G.testMode = on; render(); }
      }
    } finally { G.testBusy = false; }
  }

  async function refreshStats() {
    const st = G.state;
    const key = st && `${st.match_id}:${st.revision}`;
    if (!st || G.statsBusy || G.statsKey === key || st.presentation?.bull_off) return;
    G.statsBusy = true;
    try {
      const r = await api("GET", `/api/matches/${encodeURIComponent(st.match_id)}/stats`);
      if (r.code === 200 && G.matchId === st.match_id) { G.stats = r.data; G.statsKey = key; render(); }
    } finally {
      G.statsBusy = false;
    }
    if (G.state && G.statsKey !== `${G.state.match_id}:${G.state.revision}` && G.statsKey === key) refreshStats();
  }

  function connect() {
    if (!G.active) return;
    const url = new URL(`/ws/matches/${encodeURIComponent(G.matchId)}`, location.href);
    url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(url);
    G.socket = ws;
    ws.onopen = () => { if (G.socket === ws) { G.attempt = 0; ref.onOpen(); if (G.offline) { G.offline = false; render(); } } };
    ws.onmessage = (event) => {
      if (G.socket !== ws) return;
      let msg;
      try { msg = JSON.parse(event.data); } catch { return; }
      if (msg.type === "state") applyState(msg.state);
      if (msg.type === "live") { G.live = msg.live; ref.onLive(G.live); render(); }
    };
    ws.onclose = () => {
      if (G.socket !== ws) return;
      G.live = null;
      G.offline = true;
      render();
      G.timer = setTimeout(async () => {
        if (G.socket !== ws) return;
        await loadState();
        if (G.socket === ws) connect();
      }, nextPollDelay(G.attempt++));
    };
    ws.onerror = () => ws.close();
  }

  /* Kommandos: neue command_id je bewusster Aktion; nur Transportwiederholung nutzt dieselbe. */
  async function send(fields, lockKey) {
    if (!G.state || G.inflight.has(lockKey)) return false;
    const id = G.matchId;
    const command = { ...fields, command_id: uuid() };
    G.inflight.add(lockKey);
    let r = { code: 0 };
    try {
      for (let attempt = 0; attempt < 3 && r.code === 0; attempt++) {
        r = await api("POST", `/api/matches/${encodeURIComponent(id)}/commands`, command);
      }
    } finally {
      G.inflight.delete(lockKey);
    }
    if (G.matchId !== id) return false;
    const d = r.data ?? {};
    if (d.state) applyState(d.state);
    if (r.code === 200) return true;
    if (r.code === 0) toast("Keine Antwort vom Server. Bitte Stand prüfen und erneut versuchen.");
    else if (d.status === "CONFLICT") toast("Der Stand hat sich geändert. Bitte Eingabe prüfen und wiederholen.");
    else if (r.code === 503 || d.status === "NOT_SAVED") toast("Aktion nicht gespeichert. Bitte erneut versuchen.");
    else if (d.reason === "resume_required") toast("Spiel muss zuerst fortgesetzt werden.");
    else toast(d.message || `Nicht übernommen (${d.reason || d.detail || r.code}).`);
    loadState();
    return false;
  }

  function submitSegment(segment, position = null) {
    const st = G.state;
    if (!st) return;
    const pos = position ? { position } : {};
    if (G.sel) {
      const dart = visibleDarts().find((d) => d.dart_id === G.sel.dartId);
      if (!dart || !canCorrectPosition(st)) { G.sel = null; render(); return; }
      G.sel = null;
      render();
      return send({ type: "correct_dart", dart_id: dart.dart_id, segment, base_revision: st.revision, ...pos }, `correct:${dart.dart_id}`);
    }
    if (!canEnterDarts(st)) {
      toast(st.mode === "PAUSE" ? "Spiel pausiert." : currentDarts(st).length >= 3 || st.phase !== "OFFEN"
        ? "Aufnahme abgeschlossen – bitte Darts ziehen und „Weiter“." : "Gerade ist keine Eingabe möglich.");
      return;
    }
    if (G.inflight.has("dart")) { toast("Vorige Eingabe wird noch gespeichert."); return; }
    return send({ type: "record_dart", visit_id: st.current_visit_id, segment, source: "MANUELL", ...pos }, "dart");
  }

  function undo() {
    const st = G.state;
    const darts = st ? currentDarts(st) : [];
    if (!darts.length || !canCorrect(st)) return;
    G.sel = null;
    const last = darts[darts.length - 1];
    send({ type: "remove_dart", dart_id: last.dart_id, base_revision: st.revision }, `remove:${last.dart_id}`);
  }

  // Entfernten Dart wiederherstellen bzw. Korrektur zurücksetzen (wie bisherige Oberfläche, gleiche Kommandos).
  function editDart(type, dartId) {
    const st = G.state;
    if (!st || !dartId) return;
    if (type === "reset_dart_correction") G.sel = null;
    send({ type, dart_id: dartId, base_revision: st.revision }, `${type}:${dartId}`);
  }

  function next() {
    const st = G.state;
    if (!st) return;
    G.sel = null;
    send({ type: "manual_next", visit_id: st.current_visit_id }, "next");
  }

  function togglePause() {
    const st = G.state;
    if (!st) return;
    send({ type: "set_mode", mode: st.mode === "PAUSE" ? "AUTOMATIK_FREI" : "PAUSE" }, "mode");
  }

  async function abort() {
    if (G.state?.presentation?.bull_off) return cancelBullOff();
    if (!await ask("Spiel abbrechen?", "Der Spielstand wird als abgebrochen gespeichert.", "Spiel abbrechen", { danger: true })) return;
    if (await send({ type: "abort" }, "abort")) location.hash = "#/start";
  }

  /* Kamera-Ausbullen: Übernehmen startet das eigentliche Spiel in der ermittelten Reihenfolge; Abbrechen beendet das
     Ausbullen (falls noch offen) und führt zur Aufstellung zurück (wie bisherige Oberfläche). */
  async function applyBullOff() {
    const st = G.state;
    if (!st?.presentation?.bull_off?.order?.length || !bullOff || G.inflight.size) return;
    G.inflight.add("apply-bull-off");
    G.bullNotice = "";
    render();
    try {
      const message = await bullOff.apply(st);
      if (G.matchId === st.match_id) G.bullNotice = message || "";
    } catch { G.bullNotice = "Spielstart konnte nicht bestätigt werden. Bitte erneut versuchen."; }
    finally {
      G.inflight.delete("apply-bull-off");
      render();
    }
  }

  async function cancelBullOff() {
    const st = G.state;
    if (!st?.presentation?.bull_off || G.inflight.size) return;
    if (!isEnded(st) && !await send({ type: "abort" }, "abort")) return;
    if (G.matchId !== st.match_id) return;
    if (G.tournamentId) location.hash = routeHash("turnier", G.tournamentId);
    else if (bullOff) bullOff.cancelled(st.match_id);
    else location.hash = "#/start";
  }

  async function showRules() {
    const version = G.state.rules_version;
    const mode = modeFor(version);
    const defaults = mode?.help_sections?.length ? fieldDefaults(mode) : {};
    const help = rulesHelp({ ...defaults, ...G.config, rules_version: version }, mode);
    await ask(help.title, help.sections.length ? help.note : "Regeln konnten nicht geladen werden.", null,
      { body: rulesMarkup(help), cancel: "Schließen" });
  }

  /* Auswahl und Korrektur -------------------------------------------------------------------------------------- */
  function displayedState() {
    const st = G.state;
    if (!G.reviewVisit) return st;
    const dart = st.darts.find((d) => d.visit_id === G.reviewVisit && !d.removed);
    return dart ? { ...st, current_visit_id: dart.visit_id, current_player: dart.player } : st;
  }

  function visibleDarts() {
    return currentDarts(displayedState());
  }

  function selectDart(index, stage = "field") {
    const darts = visibleDarts();
    const dart = darts[index];
    if (!dart || !canCorrectPosition(G.state)) return;
    const origin = dartPoint(dart) ?? fieldCenter(fieldFromSegment(dart.segment));
    G.sel = { dartIndex: dart.slot - 1, dartId: dart.dart_id, stage, origin: [origin[0], origin[1]], position: null };
    render();
  }

  function onBoardClick(event) {
    if (!G.state) return;
    if (G.dragged) { G.dragged = false; return; }  // Klick nach dem Ziehen gehört zur Ziehgeste
    // Ohne Auswahl wählt ein Tippen auf den Marker den Dart; mit Auswahl trifft jedes Tippen das Board (neue Position).
    const marker = G.sel ? null : event.target.closest(".mk");
    if (marker) return selectDart(visibleDarts().findIndex((d) => d.dart_id === marker.dataset.dartId));
    const svg = $("#g-board");
    const p = clickToBoard(event.clientX, event.clientY, svg.getBoundingClientRect(), VIEWBOX);
    if (Math.hypot(p.x_mm, p.y_mm) > BOARD_EDGE_MM) return;
    const segment = segmentAt(p.x_mm, p.y_mm);
    if (segment) submitSegment(segment, [Math.round(p.x_mm * 10) / 10, Math.round(p.y_mm * 10) / 10]);
  }

  function onGameClick(event) {
    const node = event.target.closest("[data-g]");
    if (!node || node.disabled) return;
    const act = node.dataset.g;
    if (act !== "menu") closeMenu();
    if (act === "chip") {
      const index = Number(node.dataset.i);
      if (G.sel?.dartIndex === index) { G.sel = null; render(); } else selectDart(visibleDarts().findIndex((d) => d.slot === index + 1));
    }
    if (act === "undo") undo();
    if (act === "restore") editDart("restore_dart", node.dataset.dart);
    if (act === "reset") editDart("reset_dart_correction", node.dataset.dart);
    if (act === "next") next();
    if (act === "resume" || act === "pause") togglePause();
    if (act === "deselect") { G.sel = null; render(); }
    if (act === "home") location.hash = "#/start";
    if (act === "abort") abort();
    if (act === "rules") showRules();
    if (act === "feedback") {
      clearTimeout(G.keyTimer);
      G.keys = keyEntryInit();
      render();
      $("#g-menu").focus();
      openFeedback(routeHash("spiel", G.matchId, G.reviewVisit), G.state?.status === "LAEUFT" ? G.matchId : null);
    }
    if (act === "ref-open") recaptureEmpty();
    if (act === "bull-apply") applyBullOff();
    if (act === "bull-cancel") cancelBullOff();
  }

  function onKeyDown(event) {
    if (!G.active || !G.state || event.ctrlKey || event.altKey || event.metaKey) return;
    if (document.querySelector("dialog[open]")) return;
    const target = event.target;
    const tag = target?.tagName?.toLowerCase();
    if (["input", "select", "textarea"].includes(tag)) return;
    if (event.key === "Escape") {
      if (G.menuOpen) { closeMenu(); $("#g-menu")?.focus(); event.preventDefault(); return; }
      if (G.drag) { G.drag = null; G.dragged = false; }
      if (G.sel) { G.sel = null; render(); event.preventDefault(); }
      return;
    }
    if (G.menuOpen) return;
    const darts = visibleDarts();
    if (event.key.startsWith("Arrow")) {
      if (target?.id === "g-cricket") return;
      if (G.sel) {
        if (!canCorrectPosition(G.state)) return;
        G.sel.position = nudgePosition(G.sel.position ?? G.sel.origin, event.key, event.shiftKey);
        G.sel.stage = "adjust";
        render();
      } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        if (!darts.length || !canCorrectPosition(G.state)) return;
        selectDart(event.key === "ArrowLeft" ? darts.length - 1 : 0, "dart");
      } else return;
      event.preventDefault();
      return;
    }
    if (event.key === "Enter" && G.sel && (tag === "body" || target === view || target?.closest?.("#g-bc") || target?.dataset?.g === "chip")) {
      event.preventDefault();
      if (G.sel.position) submitSegment(segmentAt(G.sel.position[0], G.sel.position[1]), G.sel.position);
      return;
    }
    if (event.repeat) return;
    const r = keyEntry(G.keys, event.key, Date.now(), event);
    if (r.action.type !== "none") event.preventDefault();
    applyKeyEntry(r);
  }

  function runKeyAction(action) {
    for (let a = action; a; a = a.then) {
      if (a.type === "submit") submitSegment(a.segment);
      if (a.type === "reject") toast("Triple Bull gibt es nicht.");
    }
  }

  function applyKeyEntry(r) {
    clearTimeout(G.keyTimer);
    G.keys = r.state;
    runKeyAction(r.action);
    if (G.keys.digit !== null) {
      G.keyTimer = setTimeout(() => {
        const t = keyEntryTimeout(G.keys, Date.now());
        G.keys = t.state;
        runKeyAction(t.action);
        render();
      }, KEY_ENTRY_WAIT_MS);
    }
    render();
  }

  /* Menü -------------------------------------------------------------------------------------------------------- */
  function toggleMenu(event) {
    event.stopPropagation();
    if (G.menuOpen) { closeMenu(); return; }
    const st = G.state;
    G.menuOpen = true;
    const box = document.createElement("div");
    box.className = "menu";
    box.id = "g-menu-box";
    box.setAttribute("role", "menu");
    const ended = isEnded(st);
    const bull = Boolean(st?.presentation?.bull_off);
    setHTML(box, `<button type="button" role="menuitem" data-g="undo" ${G.gv?.canUndo ? "" : "disabled"}>${ico("undo")} Rückgängig</button>
      <button type="button" role="menuitem" data-g="pause" ${!st || ended ? "disabled" : ""}>${ico(st?.mode === "PAUSE" ? "play" : "pause")} ${st?.mode === "PAUSE" ? "Fortsetzen" : "Pause"}</button>
      <a role="menuitem" href="#/system/service/${encodeURIComponent(G.matchId)}" data-g="service">${ico("gear")} Test &amp; Bestätigung</a>
      <button type="button" role="menuitem" data-g="feedback" aria-haspopup="dialog">${ico("info")} Feedback</button>
      <hr><a role="menuitem" href="#/start">${ico("home")} Startseite</a>
      <button type="button" role="menuitem" data-g="abort" ${ended && !bull ? "disabled" : ""}>${ico("x")} ${bull ? "Ausbullen abbrechen" : "Spiel abbrechen"}</button>`);
    $(".topbar").append(box);
    $("#g-menu").setAttribute("aria-expanded", "true");
    box.querySelector("button:not([disabled]), a")?.focus();
  }

  function closeMenu() {
    $("#g-menu-box")?.remove();
    G.menuOpen = false;
    $("#g-menu")?.setAttribute("aria-expanded", "false");
  }

  document.addEventListener("click", (event) => {
    if (G.menuOpen && !event.target.closest(".menu") && !event.target.closest("#g-menu")) closeMenu();
  });
  document.addEventListener("keydown", onKeyDown);

  /* Darstellung ------------------------------------------------------------------------------------------------ */
  function render() {
    if (!G.active || !G.state || !$("#g")) return;
    $("[data-g=rules]", view).disabled = false;
    const st = displayedState();
    if (G.sel && !currentDarts(st).some((d) => d.dart_id === G.sel.dartId)) G.sel = null;
    const selSegment = G.sel?.position ? segmentAt(G.sel.position[0], G.sel.position[1]) : null;
    const selection = G.sel ? { ...G.sel, segment: selSegment,
      field: selSegment ? fieldFromSegment(selSegment, 20, { splitSingles: st.presentation?.split_single_rings, position: G.sel.position }) : null } : null;
    const refView = ref.view(G.live, st);
    const gv = buildGameView(st, { live: G.live, config: G.config, stats: G.stats, selection, canRecaptureEmpty: refView.available });
    const cooperative = gv.vm.presentation.cooperative;
    const battleship = gv.vm.presentation.battleship;
    const fleet = battleship?.fleets.find(({ owner, attacker }) => G.reviewVisit
      ? attacker === st.current_player : owner === battleship.target);
    G.gv = gv;
    const mode = modeFor(st.rules_version);
    const summary = mode && G.config ? modeSummary(mode, G.config) : "";
    const progress = G.reviewVisit ? `Aufnahme ${Number(G.reviewVisit.slice(1))} · ${st.current_player}` : gv.progress;
    const label = [mode && !mode.show_name_in_summary ? mode.name : "", summary, progress].filter(Boolean).join(" · ");
    $("#g-label").textContent = label || mode?.name || "";
    $("#g-throw").textContent = gv.throwLabel;
    const focusKey = document.activeElement?.dataset?.g ? `${document.activeElement.dataset.g}:${document.activeElement.dataset.i ?? ""}` : null;

    // Verbindung weg: Klartext statt stiller Anzeige (alter Stand bleibt sichtbar, Eingaben gehen nach Neuverbindung).
    const s = G.offline && !G.sel ? { tone: "warn", text: "Verbindung zum Server unterbrochen.", detail: "Es wird automatisch neu verbunden.", action: null } : gv.status;
    const statusNode = $("#g-status");
    statusNode.className = `status${s?.tone === "warn" ? " warn" : ""}`;
    setHTML(statusNode, s ? `${ico(s.tone === "warn" ? "warn" : "info")}<span class="grow" id="g-status-text">${esc(s.text)}${s.detail ? `<small>${esc(s.detail)}</small>` : ""}</span>
      ${s.action ? `<button type="button" class="btn" data-g="${s.action.kind}">${esc(s.action.label)}</button>` : ""}` : "");
    const feedback = $("#g-dart-feedback");
    const hints = gv.vm.presentation.show_dart_feedback ? dartFeedback(gv.slots, fleet ? "Wurfergebnisse" : undefined) : "";
    if (feedback.innerHTML !== hints) setHTML(feedback, hints);

    const compact = compactPlayers(gv.players);
    const startLabel = (name) => Object.hasOwn(st.start_scores ?? {}, name) ? `Startwert ${st.start_scores[name]}` : "";
    const ruleLabels = (p) => p.rules.map(({ code, label }) =>
      ` <small class="p-rule" title="${esc(label)}" aria-label="${esc(label)}">${esc(code)}</small>`).join("");
    const dead = deadTargets(gv.players);
    const card = (p) => {
      const meta = [p.members ? p.members.join(" · ") : "", p.average !== null ? `Ø ${de1(p.average)}` : "",
        p.darts !== null && gv.vm.presentation.legacy_stats ? `${p.darts} Darts` : "", p.detail, startLabel(p.name)].filter(Boolean).join(" · ");
      const bust = p.active && gv.bust;
      return `<div class="player" data-player="${esc(p.name)}" ${p.active ? 'aria-current="true"' : ""}${bust ? ' data-bust="true"' : ""}><div class="pi">
        <span class="p-name">${esc(p.name)}${ruleLabels(p)}${p.active ? '<span class="sr"> (am Wurf)</span>' : ""}</span>
        ${bust ? '<span class="p-bust" role="status">Überworfen</span>' : ""}
        <span class="p-score${p.rest >= 10000 ? " wide" : ""}" aria-label="${esc(gv.vm.scoreLabel ?? "Rest")} ${esc(p.rest)}">${esc(p.rest)}</span>
        ${gv.best.active ? `<span class="p-legs"><span class="tag t-info" data-legs="${p.legs}">Legs ${p.legs}</span>${gv.best.showSets ? `<span class="tag t-info" data-sets="${p.sets}">Sets ${p.sets}</span>` : ""}</span>` : ""}
        ${meta ? `<span class="p-meta">${esc(meta)}</span>` : ""}
        ${p.playoff ? `<span class="p-playoff">${esc(p.playoff)}</span>` : ""}
        ${bingoGrid(gv.vm.presentation.bingo_card, p.bingo)}
        ${!compact && p.marks ? `<span class="p-marks" role="list" aria-label="Marks">${p.marks.map((m) => { const k = markSymbol(m.marks);
          const isDead = dead.has(m.label);
          return `<span class="mark${m.marks >= 3 ? " closed" : ""}${isDead ? " dead" : ""}" role="listitem" data-target="${esc(m.label)}" aria-label="${esc(m.label)}: ${esc(k.text)}${isDead ? ", tot" : ""}"><small>${esc(m.label)}</small><b>${esc(k.sym)}</b></span>`; }).join("")}</span>` : ""}</div></div>`;
    };
    const row = (p) => `<li class="prow" data-player="${esc(p.name)}"><span class="p-name">${esc(p.name)}${ruleLabels(p)}</span>
      <span class="p-avg">${esc([gv.best.active ? `Legs ${p.legs}${gv.best.showSets ? ` · Sets ${p.sets}` : ""}` : "",
        p.average !== null ? `Ø ${de1(p.average)}` : "", startLabel(p.name)].filter(Boolean).join(" · "))}</span>
      <span class="p-score" aria-label="${esc(gv.vm.scoreLabel ?? "Rest")} ${esc(p.rest)}">${esc(p.rest)}</span></li>`;
    const cricketScroll = $("#g-cricket");
    const cricketOffset = cricketScroll && [cricketScroll.scrollLeft, cricketScroll.scrollTop];
    const restoreCricketFocus = cricketScroll && document.activeElement === cricketScroll;
    $("#g-players").classList.toggle("compact", Boolean(compact));
    $("#g-players").classList.toggle("cooperative", Boolean(cooperative));
    setHTML($("#g-players"), compact
      ? `${card(compact.active)}${cricketTable(gv.players)}<h3 class="psub">Als Nächstes</h3><ol class="pnext" aria-label="Als Nächstes">${compact.next.map(row).join("")}</ol>
        ${compact.rest.length ? `<ol class="prest" aria-label="Weitere Spieler" tabindex="0">${compact.rest.map(row).join("")}</ol>` : ""}`
      : gv.players.filter((p) => !cooperative || p.name === st.current_player).map(card).join(""));
    const cricket = $("#g-cricket");
    if (cricket && cricketOffset) {
      cricket.scrollTo(...cricketOffset);
      if (restoreCricketFocus) cricket.focus({ preventScroll: true });
    }

    const keyText = keyEntryText(G.keys);
    setHTML($("#g-visit"), gv.slots.map((slot) => slot.empty
      ? `<span class="dchip empty" aria-label="Dart ${slot.index + 1} offen">–</span>`
      : `<button type="button" class="dchip" data-g="chip" data-i="${slot.index}" aria-pressed="${G.sel?.dartIndex === slot.index}"
          aria-label="Dart ${slot.index + 1}: ${esc(slot.label)}. Zum Korrigieren antippen">${esc(slot.label)}</button>`).join("")
      + `${gv.showSum ? `<span class="vsum"${gv.bust ? " data-bust" : ""} aria-label="Summe der Aufnahme">${gv.bust ? "Überworfen" : esc(gv.sum)}</span>` : ""}
      <div class="vacts"><button type="button" class="btn" data-g="undo" ${gv.canUndo ? "" : "disabled"}>${ico("undo")} Rückgängig</button>
        <button type="button" class="btn" data-g="next" ${gv.canNext ? "" : "disabled"}>${ico("next")} ${esc(gv.vm.presentation.next_label ?? "Weiter")}</button></div>`
      + extraActions(st, gv));

    const sunk = fleet ? battleshipSunk(fleet) : "";
    const checkout = gv.checkout ? `<div class="checkout"><small>${esc(gv.checkoutLabel)}</small><b>${esc(gv.checkout)}</b></div>` : "";
    setHTML($("#g-co"), checkout + (sunk ? `<p class="fleet-sunk">${esc(sunk)}</p>` : ""));
    const scorecard = fleet ? battleshipLegend(battleship.fleets) + battleshipBoards(battleship.fleets, fleet.owner)
      : golfScorecard(gv.vm.presentation, gv.players.map((player) => player.name));
    $("#g-scorecard").hidden = !scorecard;
    setHTML($("#g-scorecard"), scorecard);
    $("#g-hint").textContent = keyText || (currentDarts(st).length && canCorrectPosition(st)
      ? "Korrigieren: Dart wählen, Feld antippen, Marker ziehen oder Pfeiltasten + Enter."
      : canEnterDarts(st) ? "Eingabe: Feld im Board antippen oder Tastatur (z. B. T20, D16, B, M)." : "");

    $("#g-test").hidden = !G.testMode;
    renderRef(refView);
    renderBull(st);
    renderBoard(st, fleet);
    if (focusKey) {
      const [g, i] = focusKey.split(":");
      $(`#g [data-g="${g}"]${i ? `[data-i="${i}"]` : ""}`)?.focus({ preventScroll: true });
    }
  }

  function renderRef(v) {
    $("#g-ref").hidden = !v.show;
    $("#g-ref-msg").textContent = v.message;
    $("#g-ref-btn").hidden = !v.available;
    $("#g-ref-snap").hidden = !v.showSnapshot;
    snapshots.sync(v.showSnapshot ? v.contextId : null);
  }

  function paintSnapshots(data) {
    const box = $("#g-ref-snap");
    if (!box || !G.active) return;
    const { tiles, reason } = snapshotTiles(data);
    setHTML(box, tiles.length ? tiles.map((t) => `<figure class="snapshot-tile"><figcaption>${esc(t.name)}${t.time ? ` <time>${esc(t.time)}</time>` : ""}</figcaption>
      ${t.jpeg ? `<img alt="Kamerabild ${esc(t.name)}" src="data:image/jpeg;base64,${esc(t.jpeg)}">` : `<p class="dim">${esc(t.reason)}</p>`}</figure>`).join("")
      : `<p class="dim">${esc(reason)}</p>`);
    for (const img of box.querySelectorAll("img")) img.addEventListener("error", () => img.replaceWith(Object.assign(document.createElement("p"), { className: "dim", textContent: "Kamerabild nicht lesbar." })));
  }

  async function recaptureEmpty() {
    if (!ref.open()) return;
    const ok = await ask("Leerbild neu aufnehmen?", "Alle Darts entfernen und Hände vom Board nehmen. Ist das Board wirklich leer? Die Aufnahme ersetzt das Referenzbild.", "Ja, Board ist leer · aufnehmen");
    if (ok) ref.confirm(); else render();
  }

  function extraActions(st, gv) {
    const removed = (st.darts ?? []).filter((d) => d.visit_id === st.current_visit_id && d.removed);
    const full = currentDarts(st).length >= gv.slots.length;
    const selected = G.sel ? currentDarts(st).find((d) => d.dart_id === G.sel.dartId) : null;
    const items = [];
    if (selected?.corrected && canCorrect(st)) {
      items.push(`<button type="button" class="btn ghost" data-g="reset" data-dart="${esc(selected.dart_id)}">${ico("undo")} Dart ${selected.slot}: Korrektur zurücksetzen</button>`);
    }
    if (canCorrect(st) && !full) {
      for (const d of removed) items.push(`<button type="button" class="btn ghost" data-g="restore" data-dart="${esc(d.dart_id)}">${ico("repeat")} ${esc(fieldLabel(d.segment))} wiederherstellen</button>`);
    }
    return items.length ? `<div class="vextra">${items.join("")}</div>` : "";
  }

  function renderBull(st) {
    const b = bullOffView(st);
    $("#g").classList.toggle("bulloff", Boolean(b));
    if (!b) { setHTML($("#g-bull"), ""); return; }
    const busy = G.inflight.size > 0;
    const canApply = b.done && bullOff?.canApply(st.match_id);
    setHTML($("#g-bull"), `<section class="bullpanel" aria-labelledby="g-bull-h"><h2 id="g-bull-h">${G.tournamentId ? "Ausbullen um den Gruppenplatz" : "Ausbullen mit Kamera"} <span class="tag t-info">Vorschau</span></h2>
      ${b.turn ? `<p class="bturn" id="g-bull-turn">${esc(b.turn)}</p>` : `<p class="bturn" id="g-bull-turn">Startreihenfolge ermittelt.</p>`}
      ${b.distance ? `<p class="bdist" id="g-bull-dist">${esc(b.distance)}</p>` : ""}
      ${b.ranking.length ? `<ol class="bull-order" id="g-bull-rank">${b.ranking.map((r) => `<li value="${r.rank}">${esc(r.text)}${r.tie ? " (Gleichstand)" : ""}</li>`).join("")}</ol>` : ""}
      <p class="dim">Ein Dart je ${st.teams ? "Team" : "Spieler"}. Bull vor Outer Bull, danach zählt der Abstand. Gleichstand wirft nach. Vorschau – Messgenauigkeit noch nicht abgenommen (RULE-004).</p>
      ${b.done && !canApply ? '<p class="notice">Die Spielaufstellung ist auf diesem Gerät nicht verfügbar. Bitte das Spiel neu einrichten.</p>' : ""}
      <p class="notice" id="g-bull-notice" role="alert">${esc(G.bullNotice)}</p>
      <div class="bull-acts">${canApply ? `<button type="button" class="btn primary" data-g="bull-apply" ${busy ? "disabled" : ""}>${ico("play")} Reihenfolge übernehmen und starten</button>` : ""}
        <button type="button" class="btn" data-g="bull-cancel" ${busy ? "disabled" : ""}>${ico("x")} Ausbullen abbrechen</button></div></section>`);
  }

  function renderBoard(st, fleet) {
    const svg = $("#g-board");
    const arcade = svg.querySelector('[data-layer="arcade"]');
    svg.classList.toggle("fleet-board", Boolean(fleet));
    svg.setAttribute("aria-label", fleet ? `Flotte ${fleet.owner}. ${BOARD_LABEL}` : BOARD_LABEL);
    if (arcade) setHTML(arcade, fleet ? battleshipFields(fleet) : arcadeBoardMarkup(G.gv.vm.presentation.arcade));
    const darts = currentDarts(st);
    const markers = darts.map((d) => {
      const selected = G.sel?.dartId === d.dart_id;
      const shown = selected && G.sel.position ? G.sel.position : (dartPoint(d) ?? fieldCenter(fieldFromSegment(d.segment)));
      const [x, y] = [shown[0], -shown[1]];
      const fresh = !G.seen.has(`${d.dart_id}:${d.segment}`);
      G.seen.add(`${d.dart_id}:${d.segment}`);
      const side = MARK_NUM[(d.slot - 1) % MARK_NUM.length];
      const ghost = selected && G.sel.position
        ? `<circle class="origin-ghost" cx="${G.sel.origin[0] - x}" cy="${-G.sel.origin[1] - y}" r="2.2"/>` : "";
      return `<g class="mk${selected ? " sel" : ""}${fresh ? " pop" : ""}" data-dart-id="${esc(d.dart_id)}" transform="translate(${x} ${y})"
        role="button" aria-label="Dart ${d.slot}: ${esc(fieldLabel(d.segment))}">
        <circle class="m-hit" r="${selected ? 8 : 3.5}"/>${ghost}<circle class="m-dot" r="${selected ? 2.8 : 2.2}"/>
        <text class="m-num" x="${side.x}" y="${side.y}" text-anchor="${side.anchor}">${d.slot}</text></g>`;
    }).join("");
    setHTML(svg.querySelector('[data-layer="markers"]'), markers);
    svg.classList.toggle("has-sel", Boolean(G.sel));
    const pos = G.sel?.position;
    const segment = pos ? segmentAt(pos[0], pos[1]) : null;
    const field = segment ? fieldFromSegment(segment, 20, { splitSingles: st.presentation?.split_single_rings, position: pos }) : null;
    setHTML(svg.querySelector('[data-layer="selection"]'), field
      ? `<path class="field-sel" d="${fieldOutline(field)}" data-field-sel="${esc(segment)}"/>` : "");
    paintLoupe(pos, segment);
  }

  function paintLoupe(pos, segment) {
    const loupe = $("#g-loupe");
    if (!loupe) return;
    loupe.hidden = !pos;
    if (!pos) return;
    loupe.querySelector("svg").setAttribute("viewBox", loupeViewBox(pos));
    loupe.dataset.corner = pickLoupeCorner(loupe.dataset.corner, pos);
    loupe.querySelector(".loupe-label").textContent = isOutsideBoard(pos) ? "Außerhalb" : fieldLabel(segment);
  }

  /* Ziehen des Markers mit Lupe: erst über der Zieh-Schwelle; ein Tippen bleibt Klick. Gesendet wird beim Loslassen. */
  function onBoardPointer(event) {
    if (!G.state || !canCorrectPosition(G.state)) return;
    const svg = $("#g-board");
    const mm = () => clickToBoard(event.clientX, event.clientY, svg.getBoundingClientRect(), VIEWBOX);
    if (event.type === "pointerdown") {
      const marker = event.target.closest(".mk");
      if (!marker || (G.sel && G.sel.dartId !== marker.dataset.dartId) || event.button > 0) return;
      const dart = visibleDarts().find((d) => d.dart_id === marker.dataset.dartId);
      if (!dart) return;
      const origin = dartPoint(dart) ?? fieldCenter(fieldFromSegment(dart.segment));
      const p = mm();
      G.drag = { dart, pointerId: event.pointerId, type: event.pointerType, start: [event.clientX, event.clientY], moving: false,
        origin: [origin[0], origin[1]], grab: [origin[0] - p.x_mm, origin[1] - p.y_mm] };
      return;
    }
    const drag = G.drag;
    if (!drag || drag.pointerId !== event.pointerId) return;
    if (event.type === "pointermove") {
      if (!drag.moving && Math.hypot(event.clientX - drag.start[0], event.clientY - drag.start[1]) < dragThreshold(drag.type)) return;
      if (!drag.moving) {
        drag.moving = true;
        try { svg.setPointerCapture(event.pointerId); } catch { /* ohne Capture reicht die Bewegung auf dem Board */ }
        const d = drag.dart;
        G.sel = { dartIndex: d.slot - 1, dartId: d.dart_id, stage: "adjust", origin: drag.origin, position: drag.origin };
      }
      const p = mm();
      const position = [Math.round((p.x_mm + drag.grab[0]) * 100) / 100, Math.round((p.y_mm + drag.grab[1]) * 100) / 100];
      G.sel.position = position;
      if (!G.dragFrame) G.dragFrame = requestAnimationFrame(() => { G.dragFrame = null; render(); });
      return;
    }
    G.drag = null;
    if (!drag.moving) return;
    G.dragged = true;  // das folgende click gehört zur Geste
    setTimeout(() => { G.dragged = false; }, 0);
    const position = G.sel?.position;
    if (event.type === "pointerup" && position && !isOutsideBoard(position)) submitSegment(segmentAt(position[0], position[1]), position);
    else { G.sel = null; render(); }
  }

  return { prime, enter, leave };
}

