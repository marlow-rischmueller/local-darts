/* U-Neu Teil 3: Bestätigungsmodus (Testmodus, Ground-Truth-Erfassung) und Testende unter System › Service.
   Gleiche Schnittstellen wie die bisherige Oberfläche (GET/POST /api/matches/<id>/confirmation, …/version, …/end-test)
   und dieselbe reine Logik (../confirmation.js). Das Spiel bleibt davon unberührt: keine Spielkommandos außer dem
   Abbruch beim ausdrücklichen „Test beenden“ (wie bisher).
   Abgleich: Angaben laufen nacheinander; eine Leseantwort, die ein Schreibvorgang überholt hat, wird verworfen und das
   Nachladen bleibt geschuldet (createSync). Höchstens eine Leseanfrage gleichzeitig; Takt 1 s, Backoff bis 10 s.
   Neu gezeichnet wird nur, wenn sich das Markup ändert (Knoten unter dem Finger bleiben sonst erhalten). */
import {
  FURTHER, THROW_MODES, DART_MODELS, actionsFor, ambiguityTitle, answerBody, bouncerBody, createBackoff, createSync,
  dartTitle, metaBody, metaFields, reasonText, reportBody, summaryText, tipBody, tipFromPointer, tipStillValid,
  verdictBody, verdictLine, visibleRows,
} from "../confirmation.js";
import { boardMarkup } from "../board.js";
import { $, esc, setHTML, api, uuid, ask } from "./ui.js";

const VERSION_HEADER = "X-LocalDarts-Confirmation-Version";
const POLL_MS = 1000;
const READ_TIMEOUT_MS = 3000;
const VIEWBOX = "-240 -240 480 480";
const url = (id) => `/api/matches/${encodeURIComponent(id)}/confirmation`;

async function call(method, path, body, timeoutMs = 8000) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const init = { method, headers: { "X-LocalDarts": "1" }, signal: ctl.signal };
    if (body !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(body); }
    const r = await fetch(path, init);
    let data = null;
    try { data = await r.json(); } catch { data = null; }
    return { code: r.status, data, version: r.headers.get(VERSION_HEADER) };
  } catch {
    return { code: 0, data: null, version: null };
  } finally {
    clearTimeout(timer);
  }
}

export function createConfirm({ onEnded = null } = {}) {
  const C = { id: null, doc: null, version: null, tipFor: null, all: false, modeWish: null, msg: "", reading: false,
    sync: createSync(), backoff: createBackoff(), timer: null, match: null, live: null, last: 0, token: 0, html: {},
    chain: Promise.resolve() };

  /* Einbinden in die Service-Seite ------------------------------------------------------------------------------- */
  function markup(matchId, running) {
    const choose = running.length ? `<ul class="list cf-matches">${running.map((m) => `<li><a class="btn${m.match_id === matchId ? " primary" : ""}"
        href="#/system/service/${encodeURIComponent(m.match_id)}" data-cf-match="${esc(m.match_id)}">${esc(m.players.join(", "))}</a></li>`).join("")}</ul>`
      : '<p class="dim">Kein laufendes Spiel. Der Testmodus gilt je Spiel: Spiel starten, dann hier oder im Spielmenü („Test &amp; Bestätigung“) einschalten.</p>';
    if (!matchId) {
      return `<div class="card" id="cf"><h2>Bestätigungsmodus</h2>
        <p class="dim">Für Tests: Jeder erkannte Dart wird als richtig, unklar oder mit Spitzenposition bestätigt (Ground Truth).</p>
        <h3 class="mt">Spiel wählen</h3>${choose}</div>`;
    }
    return `<div class="card" id="cf" data-match="${esc(matchId)}"><h2>Bestätigungsmodus</h2>
        <p class="dim">Spiel <code>${esc(matchId)}</code> (Match-ID = Test-ID)</p>
        ${running.length > 1 || (running.length && !running.some((m) => m.match_id === matchId)) ? `<details class="mt"><summary>Anderes Spiel wählen</summary>${choose}</details>` : ""}
        <label class="switch mt"><input type="checkbox" id="cf-mode" disabled> Testmodus aktiv (Bestätigungen für Aufnahmen sammeln)</label>
        <p id="cf-msg" class="notice" role="status"></p>
        <div id="cf-fields" class="cf-fields" hidden>
          <label class="opt"><span>Wurfart</span><select class="input" id="cf-throw">${[["", "nicht angegeben"], ...Object.entries(THROW_MODES)]
            .map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("")}</select></label>
          <label class="opt"><span>Dartmodell</span><input class="input" id="cf-model" type="text" maxlength="64" list="cf-models" placeholder="z. B. schwarz, silber" autocomplete="off"></label>
          <datalist id="cf-models">${DART_MODELS.map((n) => `<option value="${esc(n)}">`).join("")}</datalist>
          <p class="dim">Gilt ab dem nächsten Dart. Bei Wechsel der Wurfart oder des Darts hier umstellen.</p>
        </div>
        <div id="cf-body" hidden>
          <p id="cf-summary" class="dim" role="status"></p>
          <div class="cf-grid"><div class="cf-board">${boardMarkup({ id: "cf-board", viewBox: VIEWBOX })}
            <p id="cf-tip-hint" class="dim" hidden>Auf das Board tippen: setzt die Spitzenposition. Das bestätigt das Feld nicht. Esc bricht ab.</p></div>
          <div><h3>Darts (neueste zuerst)</h3><ul class="list cf-darts" id="cf-darts"></ul>
            <button type="button" class="btn" data-act="cf-more" id="cf-more" hidden></button></div></div>
          <h3 class="mt">Mehrdeutigkeiten</h3>
          <p id="cf-amb-empty" class="dim">Keine Sperre wegen unklarer Kamerazuordnung bisher.</p>
          <ul class="list cf-amb" id="cf-amb"></ul>
          <div class="cf-report"><input class="input" id="cf-note" type="text" maxlength="200" aria-label="Notiz zur Mehrdeutigkeit" placeholder="Notiz (optional)" autocomplete="off">
            <button type="button" class="btn" data-act="cf-report">Unklaren Fall melden</button></div>
        </div>
        <p class="mt"><a class="btn" id="cf-download" download hidden>Bestätigungsdaten herunterladen</a></p></div>
      <div class="card" id="cf-test"><h2>Testspiel</h2>
        <p class="dim">Entnahme und manuelle Bestätigung sind Nutzerakzeptanz, keine unabhängige Ground Truth. Manuell bestätigen liefert keinen Boardleer-Nachweis.</p>
        <div class="sys-acts"><a class="btn" href="#/spiel/${encodeURIComponent(matchId)}">Zum Spiel</a>
          <button type="button" class="btn danger" data-act="cf-end">Test beenden</button></div>
        <p id="cf-end-msg" class="sys-msg" role="status"></p>
        <details class="mt" id="cf-diag"><summary>Details und Diagnose (JSON)</summary><pre class="cmd" id="cf-json"></pre></details></div>`;
  }

  function mount(matchId) {
    unmount();
    Object.assign(C, { id: matchId, doc: null, version: null, tipFor: null, all: false, modeWish: null, msg: "", html: {},
      sync: createSync(), backoff: createBackoff(), reading: false, match: null, live: null, last: 0 });
    if (!matchId) return;
    $("#cf-board").addEventListener("click", onBoardClick);
    $("#cf-diag").addEventListener("toggle", loadDiag);
    document.addEventListener("keydown", onKey);
    const mine = C.token;
    load().then(() => { if (mine === C.token) C.timer = setTimeout(() => tick(mine), POLL_MS); });
  }

  function unmount() {
    clearTimeout(C.timer);
    C.timer = null;
    C.token += 1;
    C.id = null;
    document.removeEventListener("keydown", onKey);
  }

  /* Lesen -------------------------------------------------------------------------------------------------------- */
  async function tick(mine) {
    if (mine !== C.token) return;
    const now = Date.now();
    if (now - C.last + 100 >= C.backoff.delay) {
      C.last = now;
      if (C.sync.owed && !C.sync.busy) await load();
      else await check();
      await loadDiag();
    }
    if (mine === C.token) C.timer = setTimeout(() => tick(mine), POLL_MS);
  }

  async function check() {
    const id = C.id;
    if (!id || C.reading || C.sync.busy) return;
    C.reading = true;
    const r = await call("GET", `${url(id)}/version`, undefined, READ_TIMEOUT_MS);
    C.reading = false;
    if (id !== C.id) return;
    if (r.code === 200) {
      C.backoff.success();
      if (r.data?.version !== C.version) await load();
    } else if (r.code !== 404) C.backoff.failure();
  }

  async function load(note = "") {
    const id = C.id;
    if (!id || C.reading) { C.sync.failed(); return; }
    C.reading = true;
    const ticket = C.sync.ticket();
    const r = await call("GET", url(id), undefined, READ_TIMEOUT_MS);
    C.reading = false;
    if (id !== C.id) return;
    if (!C.sync.accept(ticket)) return; // ein Schreibvorgang war schneller: Nachladen bleibt geschuldet
    if (r.code === 200 && r.data?.match_id === id) {
      C.backoff.success();
      C.doc = r.data;
      C.version = r.version;
      if (note) C.msg = note;
      else if (/^(Keine Verbindung für|Bestätigungsdaten nicht)/.test(C.msg)) C.msg = "";
    } else {
      C.sync.failed();
      if (r.code === 404) C.msg = "Spiel nicht gefunden.";
      else {
        C.backoff.failure();
        if (r.code !== 503 || r.data?.status !== "busy") C.msg = r.code === 0 ? "Keine Verbindung für die Bestätigung." : "Bestätigungsdaten nicht lesbar.";
      }
    }
    paint();
  }

  /* Schreiben: nacheinander; das Spiel wird beim Klick festgehalten ---------------------------------------------- */
  function post(body) {
    const id = C.id;
    const run = C.chain.then(() => send(id, body));
    C.chain = run.catch(() => {});
    return run;
  }

  async function send(id, body) {
    if (!id) return false;
    C.sync.writeStart();
    let ok = false;
    let text = "";
    let force = false;
    const r = await call("POST", url(id), body);
    if (r.code === 200 && !r.data?.confirmation && ["ACCEPTED", "DUPLICATE"].includes(r.data?.status)) {
      ok = true;
      force = true;
      text = "Gespeichert, die Anzeige wird nachgeladen.";
    } else if (r.code === 200 && r.data?.confirmation?.match_id === id) {
      ok = true;
      text = r.data.export_saved === false && r.data.export_status === undefined ? "Gespeichert, die Exportdatei konnte aber nicht geschrieben werden." : "";
      if (id === C.id) { C.doc = r.data.confirmation; C.version = r.version; }
    } else {
      text = r.code === 0 ? "Keine Verbindung. Angabe nicht gespeichert." : reasonText(r.data?.reason ?? r.data?.detail);
    }
    const owed = C.sync.writeEnd(ok);
    if (id !== C.id) return ok;
    C.msg = text;
    paint();
    if (owed || force) await load(text);
    return ok;
  }

  /* Anzeige ------------------------------------------------------------------------------------------------------ */
  function put(node, key, html) {
    if (!node || C.html[key] === html) return;
    C.html[key] = html;
    const focus = document.activeElement?.dataset?.focus;
    setHTML(node, html);
    if (focus) node.querySelector(`[data-focus="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
  }

  function paint() {
    if (!C.id || !$("#cf-mode")) return;
    const doc = C.doc;
    const meta = metaFields(doc);
    if (C.tipFor && !tipStillValid(doc, C.tipFor)) C.tipFor = null;
    $("#cf-mode").checked = C.modeWish ?? meta.mode;
    $("#cf-mode").disabled = !doc;
    $("#cf-fields").hidden = !meta.mode;
    if (!C.sync.busy) {
      if ($("#cf-throw").value !== meta.throwMode) $("#cf-throw").value = meta.throwMode;
      if (document.activeElement !== $("#cf-model") && $("#cf-model").value !== meta.dartModel) $("#cf-model").value = meta.dartModel;
    }
    $("#cf-msg").textContent = C.msg;
    $("#cf-body").hidden = !doc || !meta.mode;
    $("#cf-download").hidden = !doc;
    $("#cf-download").href = url(C.id);
    $("#cf-summary").textContent = doc && meta.mode ? summaryText(doc) : "";
    $("#cf-tip-hint").hidden = !C.tipFor;
    $("#cf-board").classList.toggle("tip-mode", Boolean(C.tipFor));
    if (doc && meta.mode) {
      const rows = visibleRows(doc, C.all);
      put($("#cf-darts"), "darts", rows.length ? rows.map((row) => dartRow(row, meta)).join("") : '<li class="dim">Noch keine Darts.</li>');
      const total = (doc.darts ?? []).filter((r) => r.verdict !== "entfernt").length;
      const more = $("#cf-more");
      more.hidden = total <= visibleRows(doc, false).length;
      more.textContent = C.all ? "Nur die letzten Darts zeigen" : `Alle ${total} Darts zeigen`;
      const amb = doc.ambiguities ?? [];
      $("#cf-amb-empty").hidden = amb.length > 0;
      put($("#cf-amb"), "amb", amb.map((item) => `<li class="cf-item" data-key="${esc(item.key)}"><div><strong>${esc(ambiguityTitle(item))}</strong>
        ${item.note ? `<span class="dim"> · Notiz: ${esc(item.note)}</span>` : ""}</div><div class="cf-tools"><span>Steckte ein weiterer Dart?</span>
        ${Object.entries(FURTHER).map(([v, l]) => `<button type="button" class="btn" data-act="cf-answer" data-key="${esc(item.key)}" data-val="${esc(v)}"
          data-focus="a:${esc(item.key)}:${esc(v)}" aria-pressed="${item.further_dart === v}">${esc(l)}</button>`).join("")}</div></li>`).join(""));
      paintTips(doc);
    } else paintTips(null);
  }

  function dartRow(row, meta) {
    const act = actionsFor(row, meta.mode);
    const tip = C.tipFor === row.dart_id;
    const id = esc(row.dart_id);
    const b = (kind, label, { on = true, pressed = null, hidden = false } = {}) => (hidden ? "" : `<button type="button" class="btn" data-act="cf-${kind}"
      data-dart="${id}" data-focus="${kind}:${id}" ${pressed === null ? "" : `aria-pressed="${pressed}"`} ${on ? "" : "disabled"}>${esc(label)}</button>`);
    return `<li class="cf-item cf-dart verdict-${esc(row.verdict)}" data-dart-id="${id}"><div><strong>${esc(dartTitle(row))}</strong>
      <span class="dim cf-state"> · ${esc(verdictLine(row))}</span></div><div class="cf-tools">
      ${b("richtig", "Richtig", { on: act.richtig })}${b("unklar", "Unklar", { on: act.unklar })}
      ${b("bouncer", "Bouncer", { pressed: row.bouncer === true, hidden: !meta.mode || row.final_field !== "MISS" })}
      ${b("tip", tip ? "Spitze: aufs Board tippen" : "Spitze setzen", { on: act.tip, pressed: tip })}
      ${b("cleartip", "Spitze löschen", { hidden: !act.clearTip })}</div></li>`;
  }

  function paintTips(doc) {
    const layer = $("#cf-board")?.querySelector('[data-layer="markers"]');
    if (!layer) return;
    const marked = doc ? visibleRows(doc, false).filter((r) => Array.isArray(r.tip_position_mm)) : [];
    const html = marked.map((r) => { const [x, y] = r.tip_position_mm;
      return `<path class="tip-mark" d="M ${x - 4} ${-y} L ${x + 4} ${-y} M ${x} ${-y - 4} L ${x} ${-y + 4}"/>`; }).join("");
    if (C.html.tips !== html) { C.html.tips = html; setHTML(layer, html); }
  }

  function paintDiag() {
    const pre = $("#cf-json");
    if (pre && $("#cf-diag")?.open) pre.textContent = JSON.stringify({ match: C.match, live: C.live, confirmation: C.doc }, null, 2);
  }

  // Diagnose wie bisher (Spielzustand, Live-Status, Bestätigungsdokument); nur abgefragt, solange aufgeklappt.
  async function loadDiag() {
    const id = C.id;
    if (!id || !$("#cf-diag")?.open) return;
    const [m, l] = await Promise.all([api("GET", `/api/matches/${encodeURIComponent(id)}`, undefined, READ_TIMEOUT_MS),
      api("GET", "/api/live", undefined, READ_TIMEOUT_MS)]);
    if (id !== C.id) return;
    C.match = m.code === 200 ? m.data : null;
    C.live = l.code === 200 ? l.data : null;
    paintDiag();
  }

  /* Bedienung ---------------------------------------------------------------------------------------------------- */
  const rowOf = (dartId) => (C.doc?.darts ?? []).find((r) => r.dart_id === dartId) ?? null;

  async function action(act, node) {
    if (!C.id) return;
    const row = node.dataset.dart ? rowOf(node.dataset.dart) : null;
    if (act === "cf-richtig" && row) return post(verdictBody(row, "richtig", uuid));
    if (act === "cf-unklar" && row) return post(verdictBody(row, "unklar", uuid));
    if (act === "cf-bouncer" && row) return post(bouncerBody(row, uuid));
    if (act === "cf-cleartip" && row) return post(tipBody(row.dart_id, null, uuid));
    if (act === "cf-tip" && row) { C.tipFor = C.tipFor === row.dart_id ? null : row.dart_id; return paint(); }
    if (act === "cf-more") { C.all = !C.all; return paint(); }
    if (act === "cf-answer") return post(answerBody(node.dataset.key, node.dataset.val, null, uuid));
    if (act === "cf-report") {
      const note = $("#cf-note").value.trim();
      if (await post(reportBody(null, note, uuid)) && $("#cf-note")) $("#cf-note").value = "";
      return;
    }
    if (act === "cf-end") return endTest(node);
  }

  function change(node) {
    if (!C.id) return false;
    if (node.id === "cf-mode") {
      const wanted = node.checked;
      C.modeWish = wanted;
      if (!wanted) C.tipFor = null;
      paint();
      post(metaBody({ confirmation_mode: wanted }, uuid)).finally(() => {
        if (C.modeWish === wanted) C.modeWish = null;
        paint();
      });
      return true;
    }
    if (node.id === "cf-throw") { post(metaBody({ throw_mode: node.value || null }, uuid)); return true; }
    if (node.id === "cf-model") { post(metaBody({ dart_model: node.value.trim() }, uuid)); return true; }
    return false;
  }

  function onBoardClick(event) {
    if (!C.tipFor) return;
    if (!tipStillValid(C.doc, C.tipFor)) { C.tipFor = null; paint(); return; }
    const svg = $("#cf-board");
    const position = tipFromPointer(event.clientX, event.clientY, svg.getBoundingClientRect(), svg.getAttribute("viewBox"));
    if (!position) { C.msg = "Außerhalb des Boards. Bitte auf die Boardgrafik tippen."; paint(); return; }
    const dartId = C.tipFor;
    C.tipFor = null;
    post(tipBody(dartId, position, uuid));
  }

  function onKey(event) {
    if (event.key === "Escape" && C.tipFor) { C.tipFor = null; paint(); }
  }

  // Test beenden (wie bisher): laufendes Spiel abbrechen, dann Kameras vom Spiel lösen (POST end-test).
  async function endTest(button) {
    const id = C.id;
    const msg = $("#cf-end-msg");
    const st = await api("GET", `/api/matches/${encodeURIComponent(id)}`);
    if (id !== C.id) return;
    if (st.code !== 200) { msg.textContent = "Spiel nicht gefunden."; return; }
    const running = !["BEENDET", "ABGEBROCHEN"].includes(st.data.status);
    if (running && !await ask("Test beenden?", "Das laufende Spiel wird abgebrochen. Spieldaten bleiben lokal gespeichert.", "Test beenden", { danger: true })) return;
    if (id !== C.id) return;
    button.disabled = true;
    if (running) {
      const r = await api("POST", `/api/matches/${encodeURIComponent(id)}/commands`, { type: "abort", command_id: uuid() });
      if (r.code !== 200) { msg.textContent = "Spiel konnte nicht abgebrochen werden. Bitte erneut versuchen."; button.disabled = false; return; }
    }
    const r = await api("POST", `/api/matches/${encodeURIComponent(id)}/end-test`, {});
    if (id !== C.id) return;
    button.disabled = false;
    if (r.code !== 200) { msg.textContent = "Testende konnte nicht bestätigt werden."; return; }
    msg.textContent = `Test beendet. Spieldaten sind lokal gespeichert.${r.data?.live?.standby ? " Kameras im Standby." : ""}`;
    onEnded?.(id);
  }

  return { markup, mount, unmount, action, change };
}
