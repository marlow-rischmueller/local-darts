/* U-Neu Teil 2: Systembereich – Sicherungen, Kameras (nur lesend), Kalibrierung, Service, Beenden.
   Nutzt dieselben Endpunkte und Auswertungen (logic.js) wie die bisherige Oberfläche. */
import { SYSTEM_TABS, systemTab, routeHash, backupRows, backupNowText, networkBackupSummary } from "./model.js";
import {
  cameraRows, trackCameras, cameraOverall, cameraProcessRows, diagnosticCaptureView, calibrationView, calibrationQuality,
  CALIBRATION_PHASES, calibrationComparison, calibrationJobView, calibrationReleaseView, calibrationReleaseText,
} from "../logic.js";
import { $, esc, setHTML, api, ico, toast, ask, head } from "./ui.js";
import { createConfirm } from "./confirm.js";
import { mountDisplay } from "./display.js";

const POLL_MS = { kameras: 2000, kalibrierung: 1000 };

export function createSystem({ view, caller }) {
  let tab = null;
  let timer = null;
  let seen = {};
  let live = null;
  let pending = false;      // laufende Anfrage (Sicherung, Kalibrierauftrag, Einstellung)
  let calibrationError = "";
  let boundMatch = null;    // H4: Zustand des gebundenen Spiels ({match_id, status}) für „Spiel lösen“
  let releaseText = "";
  let token = 0;            // verwirft Antworten, die nach einem Seitenwechsel eintreffen
  let networkRequest = 0;
  const confirm = createConfirm();
  let unmountDisplay;

  function leave() {
    clearTimeout(timer);
    timer = null;
    tab = null;
    token += 1;
    boundMatch = null;
    releaseText = "";
    confirm.unmount();
    unmountDisplay?.();
    unmountDisplay = null;
  }

  async function render(id, sub = null) {
    leave();
    tab = systemTab(id);
    const mine = token;
    const nav = `<nav class="tabs" aria-label="Systembereiche">${Object.entries(SYSTEM_TABS).map(([k, t]) =>
      `<a href="${routeHash("system", k)}" ${k === tab ? 'aria-current="page"' : ""}>${esc(t)}</a>`).join("")}</nav>`;
    setHTML(view, `<div class="page sys" data-system="${tab}">
      ${head("System")}${nav}<div id="sys-body">${skeleton(tab)}</div>
      <div><a class="btn ghost" href="/alt">Alte Oberfläche (Fallback)</a></div>
    </div>`);
    if (tab === "sicherungen") return Promise.all([loadBackups(mine), loadNetworkBackup(mine)]);
    if (tab === "service") unmountDisplay = mountDisplay($("#display-host"), caller);
    if (tab === "service") return Promise.all([loadDiagnostic(mine, "GET"), loadConfirm(mine, sub)]);
    if (tab === "kameras" || tab === "kalibrierung") return poll(mine);
  }

  function skeleton(t) {
    if (t === "sicherungen") {
      return `<div class="card"><div class="row-head"><h2>Sicherungen</h2>
          <button type="button" class="btn primary" data-act="backup-now">${ico("plus")} Sicherung jetzt anlegen</button></div>
        <p class="dim">LocalDarts sichert beim Start und einmal täglich automatisch. Laufende Spiele werden dabei nicht unterbrochen.</p>
        <p id="backup-msg" role="status" class="sys-msg"></p>
        <ul class="list backups" id="backups"><li class="dim">Lade …</li></ul>
        <details class="mt" id="restore"><summary>Sicherung wiederherstellen</summary>
          <p class="dim">LocalDarts beenden und in PowerShell ausführen. Vor dem Wiederherstellen wird der aktuelle Stand gesichert.</p>
          <pre class="cmd" id="restore-cmd"></pre></details></div>
        <div class="card"><div class="row-head"><h2>Netzlaufwerk</h2>
          <button type="button" class="btn" data-act="backup-network">Auf Netzlaufwerk sichern</button></div>
          <p id="network-backup-msg" role="status" class="sys-msg"></p>
          <p id="network-backup-status" class="dim"></p>
          <p id="network-backup-help" class="dim">Eine Kopie ist vollständig, wenn FERTIG.sha256 mit
            „# VOLLSTÄNDIG &lt;Anzahl Dateien&gt;“ endet und die Anzahl der Hashzeilen stimmt.</p></div>`;
    }
    if (t === "kameras") {
      return `<div class="card"><h2>Kameras</h2><p id="cam-overall" class="dim">Lade …</p>
        <table class="cams"><thead><tr><th scope="col">Kamera</th><th scope="col">Status</th><th scope="col" class="num">Bilder/s</th>
          <th scope="col" class="num">Ausfälle</th><th scope="col">Seit</th></tr></thead><tbody id="cam-rows"></tbody></table>
        <p class="dim mt">Nur Anzeige. Zuordnung und Neustart der Kameras übernimmt die Erkennung selbst.</p></div>
        <div class="card"><h2>Rechenlast</h2><ul class="list" id="proc-rows"></ul></div>`;
    }
    if (t === "kalibrierung") {
      return `<div class="card"><h2>Kalibrierung</h2><p id="cal-quality" class="sys-msg" role="status"></p>
          <p id="cal-action" class="notice"></p><p id="cal-drift" class="sys-msg" data-tone="warn" role="status"></p>
          <p id="cal-overall" class="dim"></p><ul class="list" id="cal-list"></ul>
          <details class="mt" id="cal-active-grid" hidden><summary>Board-Raster · aktive Kalibrierung</summary>
            <div class="snapshots"></div></details>
          <details class="mt"><summary>Was bedeuten die Werte?</summary><dl class="cal-help">
            <dt>RMS Fit · höchstens 1,5 mm</dt><dd>Typische Abweichung der gemessenen Boardpunkte vom Modell auf den Kalibrierbildern.</dd>
            <dt>RMS Kreuzvalidierung · höchstens 1,5 mm</dt><dd>Abweichung an Boardpunkten, die beim Berechnen außen vor blieben.</dd>
            <dt>RMS Bild · höchstens 1,8 mm pro Kalibrierbild</dt><dd>Das schlechteste Kalibrierbild in Millimetern auf dem Board.</dd>
            <dt>RMS-Vergleich</dt><dd>Ein Unterschied unter 0,02 mm gilt als gleich.</dd>
          </dl></details></div>
        <div class="card"><h2>Neu kalibrieren</h2>
          <p class="dim">Board leeren, Lichtring einschalten. Vorher die Kamerabilder prüfen.</p>
          <p id="cal-blocked" class="notice"></p>
          <div class="sys-acts"><button type="button" class="btn" data-act="cal-release" hidden>Spiel lösen</button></div>
          <p id="cal-release-msg" role="status" class="sys-msg"></p><p id="cal-job" role="status" class="sys-msg"></p>
          <ol id="cal-steps" class="cal-steps" hidden></ol><ul class="list" id="cal-job-list"></ul>
          <p id="cal-previous" class="dim"></p>
          <div id="cal-comparison"></div>
          <details class="mt" id="cal-new-grid" hidden><summary>Board-Raster · neue Kalibrierung</summary>
            <div class="snapshots"></div></details>
          <div class="sys-acts">
            <button type="button" class="btn" data-act="snapshot">Kamerabilder prüfen</button>
            <button type="button" class="btn primary" data-act="cal-capture" disabled>Neu kalibrieren</button>
            <button type="button" class="btn primary" data-act="cal-activate" hidden disabled>Aktivieren</button>
            <button type="button" class="btn" data-act="cal-rollback" hidden disabled></button>
          </div>
          <div id="snapshots" class="snapshots" aria-label="Kamerabilder"></div></div>`;
    }
    if (t === "service") {
      return `<div id="display-host"></div><div id="cf-host"><div class="card"><h2>Bestätigungsmodus</h2><p class="dim">Lade …</p></div></div>
        <div class="card"><h2>Diagnoseaufnahmen</h2>
          <label class="switch"><input type="checkbox" id="diag" disabled> Kamerabilder je Wurf für die Auswertung speichern</label>
          <p id="diag-hint" class="dim mt"></p></div>
        <p class="dim fallback">Rückfall: <a href="/" id="old-ui">bisherige Oberfläche</a></p>`;
    }
    return `<div class="card"><h2>LocalDarts beenden</h2><p class="dim">Laufende Spiele sind gespeichert und lassen sich nach dem Neustart fortsetzen.</p>
      <p class="mt"><button type="button" class="btn danger" data-act="quit">${ico("power")} LocalDarts beenden</button></p></div>`;
  }

  /* Sicherungen ------------------------------------------------------------------------------------------------ */
  async function loadBackups(mine) {
    const [r, health] = await Promise.all([api("GET", "/api/backups"), api("GET", "/api/health")]);
    if (mine !== token) return;
    const list = $("#backups");
    const rows = r.code === 200 ? backupRows(r.data) : [];
    setHTML(list, rows.length ? rows.map((g) => `<li data-backup="${esc(g.name)}"><span><strong>${esc(g.when)}</strong>
        <span class="dim"> · ${esc(g.reason)}</span></span><span class="pill ${g.tone}">${esc(g.status)}</span></li>`).join("")
      : `<li class="dim">${r.code === 200 ? "Noch keine Sicherung vorhanden." : "Sicherungen konnten nicht geladen werden."}</li>`);
    $("#restore").hidden = !r.data?.restore_command;
    $("#restore-cmd").textContent = r.data?.restore_command ?? "";
    const msg = $("#backup-msg");
    if (!msg.textContent && health.data?.backup_failed) {
      msg.textContent = "Die letzte Sicherung ist fehlgeschlagen.";
      msg.dataset.tone = "bad";
    }
  }

  async function backupNow(button) {
    if (pending) return;
    pending = true;
    const mine = token;
    button.disabled = true;
    const msg = $("#backup-msg");
    msg.textContent = "Sicherung läuft …";
    msg.dataset.tone = "";
    const r = await api("POST", "/api/backups/now", {}, 120000);
    pending = false;
    if (mine !== token) return;
    const { ok, text } = backupNowText(r.code, r.data);
    msg.textContent = text;
    msg.dataset.tone = ok ? "ok" : "bad";
    button.disabled = false;
    await loadBackups(mine);
  }

  async function loadNetworkBackup(mine) {
    const request = ++networkRequest;
    const r = await api("GET", "/api/backups/network");
    if (mine !== token || request !== networkRequest) return;
    clearTimeout(timer);
    const msg = $("#network-backup-msg");
    if (r.code !== 200) {
      msg.textContent = "Status der Netzsicherung konnte nicht geladen werden. Erneute Abfrage läuft …";
      msg.dataset.tone = "warn";
      timer = setTimeout(() => loadNetworkBackup(mine), 1000);
      return;
    }
    const running = r.data.status === "running";
    $("[data-act=backup-network]").disabled = running;
    $("#network-backup-status").textContent = networkBackupSummary(r.data.last_network_backup);
    msg.textContent = r.data.message;
    msg.dataset.tone = r.data.status === "ok" ? "ok" : r.data.status === "failed" ? "bad" : "";
    if (running) timer = setTimeout(() => loadNetworkBackup(mine), 1000);
  }

  async function backupNetwork(button) {
    const mine = token;
    ++networkRequest;
    clearTimeout(timer);
    button.disabled = true;
    const msg = $("#network-backup-msg");
    msg.textContent = "Netzsicherung läuft …";
    msg.dataset.tone = "";
    const r = await api("POST", "/api/backups/network", {});
    if (mine !== token) return;
    if (r.code === 202 || r.code === 409 || r.code === 0) return loadNetworkBackup(mine);
    msg.textContent = backupNowText(r.code, r.data).text;
    msg.dataset.tone = "bad";
    button.disabled = false;
  }

  /* Kameras und Kalibrierung: /api/live abfragen, solange die Seite offen ist ------------------------------------ */
  async function poll(mine) {
    const r = await api("GET", "/api/live");
    if (mine !== token) return;
    live = r.code === 200 ? r.data : null;
    if (tab === "kalibrierung") await loadBoundMatch(mine);
    if (mine !== token) return;
    if (tab === "kameras") paintCameras();
    else paintCalibration();
    timer = setTimeout(() => poll(mine), POLL_MS[tab] ?? 2000);
  }

  // H4: Status des gebundenen Spiels, damit die Kalibrierseite ein beendetes Spiel lösen kann.
  async function loadBoundMatch(mine) {
    const id = live?.attached_match;
    if (!id) { boundMatch = null; return; }
    const r = await api("GET", `/api/matches/${encodeURIComponent(id)}`);
    if (mine !== token) return;
    boundMatch = r.code === 200 ? { match_id: r.data?.match_id ?? id, status: r.data?.status } : null;
  }

  async function releaseMatch(button) {
    const release = calibrationReleaseView(live, boundMatch);
    if (!release || pending) return;
    pending = true;
    button.disabled = true;
    const mine = token;
    const r = await api("POST", `/api/matches/${encodeURIComponent(release.matchId)}/end-test`, {});
    pending = false;
    button.disabled = false;
    if (mine !== token) return;
    releaseText = calibrationReleaseText(r.code, r.data);
    if (r.code === 200 && r.data?.live) { live = r.data.live; boundMatch = null; }
    paintCalibration();
  }

  function paintCameras() {
    const now = Date.now();
    seen = trackCameras(seen, live, now);
    $("#cam-overall").textContent = live ? cameraOverall(live) : "Status nicht verfügbar.";
    const rows = cameraRows(live, seen, now);
    setHTML($("#cam-rows"), rows.length ? rows.map((c) => `<tr data-camera="${esc(c.id)}"><th scope="row">${esc(c.id)}</th>
      <td><span class="pill ${c.ok ? "ok" : "bad"}">${esc(c.text)}</span></td><td class="num">${esc(c.fps)}</td>
      <td class="num">${esc(c.dropouts)}</td><td class="dim">${esc(c.since)}</td></tr>`).join("")
      : `<tr><td colspan="5" class="dim">Keine Kameras gemeldet.</td></tr>`);
    setHTML($("#proc-rows"), cameraProcessRows(live).map((t) => `<li>${esc(t)}</li>`).join(""));
  }

  function paintCalibration() {
    const quality = calibrationQuality(live);
    const q = $("#cal-quality");
    q.textContent = quality.summary;
    q.dataset.tone = quality.tone;
    $("#cal-action").textContent = quality.action ?? "";
    const drift = live?.calibration?.drift_reason;
    const advisory = $("#cal-drift");
    const advisoryText = drift ? `Kalibrierung prüfen empfohlen · ${drift}` : "";
    if (advisory.textContent !== advisoryText) advisory.textContent = advisoryText;
    const active = calibrationView(live);
    $("#cal-overall").textContent = active.summary;
    setHTML($("#cal-list"), active.rows.map((t) => `<li>${esc(t)}</li>`).join(""));
    const job = calibrationJobView(live);
    $("#cal-blocked").textContent = job.blocked;
    const release = calibrationReleaseView(live, boundMatch);
    const releaseButton = $("[data-act=cal-release]");
    releaseButton.hidden = !release;
    releaseButton.disabled = !release || pending;
    if (release) $("#cal-blocked").textContent = `${job.blocked} Das gebundene Spiel ist beendet.`;
    $("#cal-release-msg").textContent = releaseText;
    const status = $("#cal-job");
    const statusText = calibrationError || job.message;
    if (status.textContent !== statusText) status.textContent = statusText;
    const request = live?.calibration_job;
    status.dataset.tone = calibrationError || request?.state === "failed" ? "bad" : "";
    const phases = Object.keys(CALIBRATION_PHASES).filter((phase) => phase !== "activate");
    const step = request?.state === "running" ? phases.indexOf(request.progress?.phase) : -1;
    const steps = $("#cal-steps");
    steps.hidden = step === -1;
    if (step !== -1) setHTML(steps, phases.map((phase, index) =>
      `<li ${index === step ? 'aria-current="step"' : ""}>${index < step ? "✓ " : ""}${CALIBRATION_PHASES[phase]}</li>`).join(""));
    setHTML($("#cal-job-list"), job.rows.map((t) => `<li>${esc(t)}</li>`).join(""));
    const comparison = calibrationComparison(live);
    const previous = comparison.length ? live.calibration.dir : job.previousDir || (job.activateDir && live?.calibration?.dir);
    $("#cal-previous").textContent = previous ? `Bisheriger Ordner: ${previous}` : "";
    setHTML($("#cal-comparison"), comparison.length ? `<table class="cams cal-comparison">
      <caption>RMS-Vergleich (mm)</caption><thead><tr><th scope="col">Kamera</th><th scope="col" class="num">Bisher</th>
      <th scope="col" class="num">Neu</th><th scope="col" class="num">Δ</th></tr></thead><tbody>${comparison.map((row) =>
      `<tr><th scope="row">${esc(row.camera)} · ${row.label}</th><td class="num">${row.before}</td>
      <td class="num">${row.after}</td><td class="num">${row.delta}${row.rating ? `<br><span class="dim">${row.rating}</span>` : ""}</td></tr>`).join("")
    }</tbody></table>` : "");
    paintOverlays($("#cal-active-grid"), live?.calibration);
    paintOverlays($("#cal-new-grid"), request?.dir !== live?.calibration?.dir && request?.state !== "running" ? request : null);
    const off = Boolean(job.blocked) || pending;
    $("[data-act=cal-capture]").disabled = off;
    const activate = $("[data-act=cal-activate]");
    activate.hidden = !job.activateDir;
    activate.disabled = off || !job.activateDir;
    const rollback = $("[data-act=cal-rollback]");
    rollback.hidden = !job.previousDir;
    rollback.textContent = job.previousDir ? `Zurück zu ${job.previousDir}` : "";
    rollback.disabled = off || !job.previousDir;
  }

  function paintOverlays(details, calibration) {
    const box = details.querySelector(".snapshots");
    const cameras = Object.entries(calibration?.cameras ?? {}).sort(([a], [b]) => a.localeCompare(b));
    details.hidden = !calibration?.dir || !cameras.length;
    const html = details.hidden ? "" : cameras.map(([id, camera]) => {
      const query = new URLSearchParams({ directory: calibration.dir, camera: id });
      return `<figure class="snap"><figcaption>${esc(id)}</figcaption>${camera?.overlay_dir
        ? `<img loading="lazy" alt="Board-Raster ${esc(id)}" src="/api/calibration/overlay?${esc(query)}">`
        : '<p class="dim">Kein Board-Raster gespeichert.</p>'}</figure>`;
    }).join("");
    if (box.dataset.markup === html) return;
    box.dataset.markup = html;
    setHTML(box, html);
    box.querySelectorAll("img").forEach((img) => img.addEventListener("error", () => {
      const message = document.createElement("p");
      message.className = "dim";
      message.textContent = "Board-Raster nicht verfügbar.";
      img.replaceWith(message);
    }, { once: true }));
  }

  async function calibrate(act) {
    const field = { "cal-activate": "activateDir", "cal-rollback": "previousDir" }[act] ?? null;
    const view0 = calibrationJobView(live);
    const dir = field ? view0[field] : null;
    if (view0.blocked || pending || (field && !dir)) return;
    const okText = field ? "Aktivieren" : "Kalibrieren";
    const sure = field ? await ask("Kalibrierung aktivieren?", `Kalibrierung aus „${dir}“ aktivieren?`, okText)
      : await ask("Neu kalibrieren?", "Board leer, Lichtring an?", okText);
    if (!sure || tab !== "kalibrierung") return;
    const again = calibrationJobView(live);
    if (again.blocked || pending || (field && again[field] !== dir)) return;
    pending = true;
    calibrationError = "";
    paintCalibration();
    const mine = token;
    const r = await api("POST", field ? "/api/calibration/activate" : "/api/calibration/capture",
      field ? { dir } : { confirm_board_empty: true });
    pending = false;
    if (mine !== token) return;
    if (r.code === 202) live = { ...(live ?? {}), calibration_job: r.data };
    else calibrationError = r.code === 0 ? "Keine Antwort auf den Kalibrierauftrag. Der Status wird neu geladen."
      : r.data?.detail || "Kalibrierauftrag konnte nicht gestartet werden.";
    paintCalibration();
  }

  async function snapshot(button) {
    const box = $("#snapshots");
    const mine = token;
    button.disabled = true;
    setHTML(box, '<p class="dim">Kamerabilder werden geladen …</p>');
    const r = await api("GET", "/api/live/snapshot", undefined, 5000);
    if (mine !== token) return;
    button.disabled = false;
    button.textContent = "Kamerabilder neu laden";
    const cams = Object.entries(r.data?.cameras ?? {}).sort(([a], [b]) => a.localeCompare(b));
    if (r.code !== 200 || !r.data?.available || !cams.length) {
      setHTML(box, `<p class="dim">${esc(r.data?.reason || "Kamerabilder gerade nicht verfügbar.")}</p>`);
      return;
    }
    setHTML(box, cams.map(([name, cam]) => `<figure class="snap"><figcaption>${esc(name)}</figcaption>${
      typeof cam?.jpeg === "string" && cam.jpeg ? `<img alt="Kamerabild ${esc(name)}" src="data:image/jpeg;base64,${esc(cam.jpeg)}">`
        : `<p class="dim">${esc(cam?.reason || "Kein aktuelles Bild")}</p>`}</figure>`).join(""));
  }

  /* Service: Bestätigungsmodus und Testspiel für das gewählte (sonst einzige laufende) Spiel ------------------- */
  async function loadConfirm(mine, matchId) {
    const r = await api("GET", "/api/matches?unfinished=true");
    if (mine !== token) return;
    const running = r.code === 200 ? r.data.matches : [];
    const id = matchId ?? (running.length === 1 ? running[0].match_id : null);
    setHTML($("#cf-host"), confirm.markup(id, running));
    confirm.mount(id);
  }

  /* Service: Diagnoseaufnahmen ------------------------------------------------------------------------------------ */
  async function loadDiagnostic(mine, method, body) {
    const input = $("#diag");
    pending = true;
    input.disabled = true;
    let settings = null;
    let error = "";
    const r = await api(method, "/api/settings/diagnostic-captures", body);
    if (r.code === 200 && r.data) settings = r.data;
    else if (method === "PUT") {
      error = "Speichern konnte nicht bestätigt werden.";
      const again = await api("GET", "/api/settings/diagnostic-captures");
      settings = again.code === 200 ? again.data : null;
    } else error = "Einstellung konnte nicht geladen werden.";
    pending = false;
    if (mine !== token) return;
    const v = diagnosticCaptureView(settings);
    input.checked = v.checked;
    input.disabled = v.disabled;
    $("#diag-hint").textContent = error || v.hint;
  }

  async function action(act, node) {
    if (act.startsWith("cf-")) return confirm.action(act, node);
    if (act === "backup-now") return backupNow(node);
    if (act === "backup-network") return backupNetwork(node);
    if (act === "snapshot") return snapshot(node);
    if (act === "cal-release") return releaseMatch(node);
    if (act.startsWith("cal-")) return calibrate(act);
    if (act === "quit") {
      if (!await ask("LocalDarts beenden?", "Laufende Spiele bleiben gespeichert.", "Beenden", { danger: true })) return;
      const r = await api("POST", "/api/shutdown", {});
      toast(r.code === 200 ? "LocalDarts wird beendet." : "Beenden ist hier nicht verfügbar.");
    }
  }

  function change(node) {
    if (tab === "service" && confirm.change(node)) return;
    if (tab === "service" && node.id === "diag" && !pending) loadDiagnostic(token, "PUT", { diagnostic_captures: node.checked });
  }

  return { render, action, change, leave };
}
