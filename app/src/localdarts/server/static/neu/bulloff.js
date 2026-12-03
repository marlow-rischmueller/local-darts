/* U-Neu: Ausbullen ohne Kamera als eingeblendetes Blatt (gleiches Verfahren wie bull-off-ui.js der bisherigen
   Oberfläche: nach Treffer oder nach Abstand, Gleichstand an der Spitze wird wiederholt). Ergebnis: Reihenfolge der IDs,
   "camera" für das Ausbullen mit Kamera (eigene Partie bull-off-v1, siehe main.js) oder null (abgebrochen). */
import { bullStart, bullMethod, bullHit, bullDistance, bullRepeat, bullNextHit, bullRemaining, BULL_HITS } from "./model.js";
import { $, esc, setHTML } from "./ui.js";

export function bullOffDialog(participants) {
  return new Promise((resolve) => {
    const dialog = $("#dlg");
    const body = $("#dlg-body");
    const name = (id) => participants.get(id) ?? "?";
    let s = bullStart([...participants.keys()]);
    let tiedSel = null; // Auswahl „gleicher Abstand“
    const back = document.activeElement;
    $("#dlg-t").textContent = "Ausbullen";
    $("#dlg-ok").hidden = true;
    $("#dlg-no").textContent = "Abbrechen";

    const btn = (act, label, { id = "", primary = false, pressed = null, disabled = false } = {}) =>
      `<button type="button" class="btn${primary ? " primary" : ""}" data-bull="${act}" ${id !== "" ? `data-id="${esc(id)}"` : ""}
        ${pressed === null ? "" : `aria-pressed="${pressed}"`} ${disabled ? "disabled" : ""}>${esc(label)}</button>`;

    function render() {
      let prompt = "";
      let buttons = "";
      if (s.phase === "choose") {
        prompt = "Wie wollt ihr ausbullen? Jeder wirft einen Dart auf das Bull.";
        buttons = btn("method", "Nach Treffer", { id: "hit" }) + btn("method", "Nach Abstand", { id: "distance" })
          + btn("camera", "Mit Kamera messen", { disabled: participants.size < 2 || participants.size > 4 });
      } else if (s.phase === "hit") {
        const id = bullNextHit(s);
        prompt = `Treffer für ${name(id)}`;
        buttons = BULL_HITS.map(([label, rank]) => btn("hit", label, { id: rank })).join("");
      } else if (s.phase === "distance" && tiedSel) {
        prompt = "Wer hatte den gleichen Abstand?";
        buttons = bullRemaining(s).map((id) => btn("tiesel", name(id), { id, pressed: tiedSel.has(id) })).join("")
          + btn("tieok", "Gleichstand übernehmen", { primary: true, disabled: tiedSel.size < 2 }) + btn("tieback", "Zurück");
      } else if (s.phase === "distance") {
        const remaining = bullRemaining(s);
        prompt = Object.keys(s.scores).length ? "Wer war danach am nächsten?" : "Wer war am nächsten am Bull?";
        buttons = remaining.map((id) => btn("dist", name(id), { id })).join("")
          + (remaining.length > 1 ? btn("tie", "Gleichstand") : "");
      } else if (s.phase === "tie") {
        prompt = `Gleichstand an der Spitze: ${s.tied.map(name).join(", ")}. Diese werfen noch einmal.`;
        buttons = btn("repeat", "Wiederholen", { primary: true });
      } else {
        prompt = "Startreihenfolge";
        buttons = btn("apply", "Übernehmen", { primary: true });
      }
      $("#dlg-p").textContent = prompt;
      $("#dlg-p").hidden = false;
      setHTML(body, `${s.phase === "result" ? `<ol class="bull-order">${s.order.map((id) => `<li>${esc(name(id))}</li>`).join("")}</ol>` : ""}
        <div class="bull-acts">${buttons}</div>`);
      body.querySelector("button:not([disabled])")?.focus();
    }

    const done = (value) => {
      body.onclick = null;
      dialog.onclose = null;
      $("#dlg-ok").hidden = false;
      if (dialog.open) dialog.close();
      if (back?.isConnected) back.focus({ preventScroll: true });
      resolve(value);
    };
    // IDs sind Zahlen (Platz/Teamindex); data-id ist Text.
    const idOf = (node) => [...participants.keys()].find((k) => String(k) === node.dataset.id);
    body.onclick = (event) => {
      const node = event.target.closest("[data-bull]");
      if (!node || node.disabled) return;
      const act = node.dataset.bull;
      if (act === "method") s = bullMethod(s, node.dataset.id);
      if (act === "hit") s = bullHit(s, Number(node.dataset.id));
      if (act === "dist") s = bullDistance(s, [idOf(node)]);
      if (act === "tie") tiedSel = new Set();
      if (act === "tiesel") { const id = idOf(node); if (!tiedSel.delete(id)) tiedSel.add(id); }
      if (act === "tieback") tiedSel = null;
      if (act === "tieok") { s = bullDistance(s, [...tiedSel]); tiedSel = null; }
      if (act === "repeat") s = bullRepeat(s);
      if (act === "apply") return done(s.order);
      if (act === "camera") return done("camera");
      render();
    };
    $("#dlg-no").onclick = () => done(null);
    dialog.onclose = () => done(null);
    render();
    dialog.showModal();
  });
}
