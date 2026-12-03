import { rankBullRound } from "./bull-off.js";

const HITS = [["Bull", 2], ["Outer Bull", 1], ["kein Bull", 0]];

export function openBullOff({ $, el, participants, onApply, onCamera }) {
  const dialog = $("bull-off-dialog");
  const prompt = $("bull-off-prompt");
  const choices = $("bull-off-choices");
  const preview = $("bull-off-order");
  let order = [...participants.keys()];
  let contenders = order;
  let scores;

  function button(label, action, primary = false) {
    const node = el("button", primary ? "primary" : "", label);
    node.type = "button";
    node.addEventListener("click", action);
    return node;
  }

  function render(message, ...buttons) {
    prompt.textContent = message;
    choices.replaceChildren(...buttons);
    if (dialog.open) prompt.focus();
  }

  function begin(next) {
    scores = new Map();
    next();
  }

  function finish(next) {
    const result = rankBullRound(order, contenders, scores);
    order = result.order;
    if (result.tied.length) {
      contenders = result.tied;
      const names = contenders.map((id) => participants.get(id)).join(", ");
      render(`Gleichstand an der Spitze · ${names}`, button("Wiederholen", () => begin(next), true));
      return;
    }
    preview.replaceChildren(...order.map((id) => el("li", "", participants.get(id))));
    preview.hidden = false;
    render("Startreihenfolge", button("Übernehmen", () => {
      onApply(order);
      dialog.close();
    }, true));
  }

  function nextHit() {
    if (scores.size === contenders.length) return finish(nextHit);
    const id = contenders[scores.size];
    render(`Treffer für ${participants.get(id)}`, ...HITS.map(([label, rank]) =>
      button(label, () => {
        scores.set(id, rank);
        nextHit();
      })));
  }

  function saveDistance(group) {
    const rank = contenders.length - scores.size;
    for (const id of group) scores.set(id, rank);
    nextDistance();
  }

  function selectTied(remaining) {
    const tied = new Set();
    const apply = button("Gleichstand übernehmen", () => saveDistance(tied), true);
    apply.disabled = true;
    const buttons = remaining.map((id) => {
      const candidate = button(participants.get(id), () => {
        if (!tied.delete(id)) tied.add(id);
        candidate.setAttribute("aria-pressed", String(tied.has(id)));
        apply.disabled = tied.size < 2;
      });
      candidate.setAttribute("aria-pressed", "false");
      return candidate;
    });
    render("Wer hatte den gleichen Abstand?", ...buttons, apply,
      button("Zurück", nextDistance));
  }

  function nextDistance() {
    const remaining = contenders.filter((id) => !scores.has(id));
    if (!remaining.length) return finish(nextDistance);
    const buttons = remaining.map((id) => button(participants.get(id), () => saveDistance([id])));
    if (remaining.length > 1) buttons.push(button("Gleichstand", () => selectTied(remaining)));
    render(scores.size ? "Wer war danach am nächsten?" : "Wer war am nächsten?", ...buttons);
  }

  preview.hidden = true;
  $("bull-off-cancel").onclick = () => dialog.close();
  const camera = button("Mit Kamera", () => {
    onCamera();
    dialog.close();
  });
  // Kamera-Ausbullen (bull-off-v1) bleibt bei höchstens vier Teilnehmern (F3.11 C).
  camera.disabled = participants.size < 2 || participants.size > 4;
  render("Wie wollt ihr ausbullen?",
    button("Nach Treffer", () => begin(nextHit)),
    button("Nach Abstand", () => begin(nextDistance)), camera);
  dialog.showModal();
  prompt.focus();
}
