/* Zielauswahl für „Streuung vermessen“. Gespeichert wird nur die Zielliste im Serverformat. */
import { boardMarkup, clickToBoard, segmentAt } from "../board.js";
import { arrowDelta } from "../correction.js";
import { arcadeBoardMarkup } from "../modes/arcade.js";
import { fieldCenter, fieldFromSegment, moveField, segmentOf } from "./fieldnav.js";
import { moveItem } from "./model.js";
import { esc, ico, setHTML } from "./ui.js";

export const MEASUREMENT = "streuung-vermessen";
const BOX = "-225 -225 450 450";
const inside = (x, y) => x * x + y * y <= 170 ** 2;

export function pointTarget(x, y) {
  x = Math.round(x);
  y = Math.round(y);
  return inside(x, y) ? { label: `P(${x};${y})`, x, y, field: false } : null;
}

export function fieldTarget(segment) {
  if (segment === "D25" || segment === "S25") return { label: "Bull", x: 0, y: 0, field: true };
  if (!/^[SDT](?:[1-9]|1\d|20)$/.test(segment)) return null;
  const field = fieldFromSegment(segment);
  // Wie auf dem Server liegt das Single-Ziel genau zwischen Triple und Double.
  const [x, y] = fieldCenter(field, field.ring === "S" ? 134.7 : undefined);
  return { label: segment, x, y, field: true };
}

export function parseTarget(text) {
  const label = text.trim().toUpperCase();
  if (label === "BULL") return fieldTarget("D25");
  const point = /^P\(\s*([+-]?\d+)\s*;\s*([+-]?\d+)\s*\)$/.exec(label);
  if (point) return pointTarget(Number(point[1]), Number(point[2]));
  return label === "S25" || label === "D25" ? null : fieldTarget(label);
}

export function targetLabels(text) {
  if (typeof text !== "string" || !text.trim()) return [];
  return text.split(",").map((part) => parseTarget(part)?.label ?? part.trim());
}

export function targetProblem({ targets, darts_per_target: darts }) {
  const labels = targetLabels(targets);
  if (!labels.length) return "Füge mindestens ein Ziel hinzu.";
  if (labels.length > 10) return "Entferne Ziele, bis höchstens zehn übrig sind.";
  if (targets.length > 1024 || labels.some((label) => !parseTarget(label))) {
    return "Entferne ungültige Ziele. Erlaubt sind S1–S20, D1–D20, T1–T20, Bull und P(x;y) in ganzen mm bis 170 mm.";
  }
  if (new Set(labels).size !== labels.length) return "Entferne doppelte Ziele.";
  if (!/^\d+$/.test(darts) || darts < 3 || darts > 150 || darts % 3) {
    return "Gib 3 bis 150 Darts je Ziel in Dreierschritten ein.";
  }
  return "";
}

export function addTarget(labels, label) {
  const target = parseTarget(label);
  if (!target) return { labels, error: "Wähle ein Feld oder einen Punkt bis 170 mm vom Bull." };
  if (labels.includes(target.label)) return { labels, error: `${target.label} steht bereits in der Liste.` };
  if (labels.length >= 10) return { labels, error: "Zehn Ziele erreicht. Entferne zuerst ein Ziel." };
  return { labels: [...labels, target.label], error: "" };
}

export function moveTarget(target, key, shift = false) {
  if (target.field) {
    const field = fieldFromSegment(target.label === "Bull" ? "D25" : target.label);
    const next = moveField(field, key);
    // Die 25 gehört zum Bull, außerhalb des Doppelrings gibt es kein Ziel.
    if (next.ring === "SB" && key === "ArrowUp") return fieldTarget("S20");
    return fieldTarget(segmentOf(next)) ?? target;
  }
  const [dx, dy] = arrowDelta(key, shift);
  // Freie Ziele haben im Gegensatz zur Lagekorrektur nur ganze Millimeter.
  const whole = (delta) => Math.sign(delta) * Math.round(Math.abs(delta));
  return pointTarget(target.x + whole(dx), target.y + whole(dy)) ?? target;
}

function listMarkup(labels) {
  return labels.map((label, i) => {
    const button = (action, icon, name, disabled) => `<button type="button" class="btn ghost" data-edit="${action}"
      aria-label="${esc(label)} ${name}" ${disabled ? "disabled" : ""}>${ico(icon)}</button>`;
    return `<li class="row" data-index="${i}"><span class="n">${i + 1}</span><b class="nm">${esc(label || "Ungültig")}</b>
      ${button("up", "up", "nach oben", i === 0)}${button("down", "down", "nach unten", i === labels.length - 1)}
      ${button("remove", "x", "entfernen", false)}</li>`;
  }).join("");
}

export function targetMarkup(values, attribute = "data-field") {
  return `<section class="targets" aria-labelledby="target-heading">
    <h2 id="target-heading">Ziele</h2>
    <input type="hidden" ${attribute}="targets" value="${esc(values.targets)}">
    <ol class="rows" aria-label="Wurfreihenfolge"></ol>
    <div class="seg mt" role="group" aria-label="Zielart">
      <button type="button" data-kind="field" aria-pressed="true">Feld</button>
      <button type="button" data-kind="point" aria-pressed="false">Punkt</button>
    </div>
    <p class="dim mt" id="aim-help">Antippen fügt hinzu. Mit Pfeiltasten wählen und mit Enter hinzufügen.</p>
    <div class="aim-board" tabindex="0" role="application" aria-label="Ziel wählen" aria-describedby="aim-help">
      ${boardMarkup({ id: "target-board", viewBox: BOX, arcadeOverlay: true })}
    </div>
    <div class="aim-arrows" role="group" aria-label="Ziel verschieben">
      <button type="button" class="btn" data-arrow="ArrowLeft" aria-label="Nach links">←</button>
      <button type="button" class="btn" data-arrow="ArrowDown" aria-label="Nach unten">↓</button>
      <button type="button" class="btn" data-arrow="ArrowUp" aria-label="Nach oben">↑</button>
      <button type="button" class="btn" data-arrow="ArrowRight" aria-label="Nach rechts">→</button>
    </div>
    <div class="aim-actions"><output aria-live="polite"></output>
      <button type="button" class="btn" data-edit="add">Hinzufügen</button></div>
    <p class="dim center" role="status"></p>
    <label class="opt"><span>Darts je Ziel · 3 bis 150 in Dreierschritten</span><input class="input" type="number" inputmode="numeric" required
      min="3" max="150" step="3" ${attribute}="darts_per_target" data-type="integer" data-focus="darts_per_target"
      value="${esc(values.darts_per_target)}"></label>
    <label class="opt"><span>Ziele abwechseln</span>
      <select class="input" ${attribute}="alternate_targets" data-type="integer" data-focus="alternate_targets">
        <option value="1" ${Number(values.alternate_targets) === 0 ? "" : "selected"}>An · nach jeder Runde</option>
        <option value="0" ${Number(values.alternate_targets) === 0 ? "selected" : ""}>Aus · je Ziel am Stück</option>
      </select></label>
  </section>`;
}

export function bindTargets(root) {
  const input = root.querySelector("input[type=hidden]");
  const list = root.querySelector("ol");
  const board = root.querySelector(".aim-board");
  const svg = board.querySelector("svg");
  const notice = root.querySelector("[role=status]");
  let labels = targetLabels(input.value);
  let current = fieldTarget("T20");
  function preview(target) {
    current = target;
    notice.textContent = "";
    root.querySelector("output").textContent = current.label;
    setHTML(svg.querySelector("[data-layer=arcade]"), arcadeBoardMarkup({ type: "aim", ...current }));
  }
  function update(next) {
    labels = next;
    setHTML(list, listMarkup(labels));
    input.value = labels.join(", ");
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }
  function add() {
    const { labels: next, error } = addTarget(labels, current.label);
    if (!error) update(next);
    notice.textContent = error || `${current.label} hinzugefügt · ${labels.length} von 10`;
  }
  setHTML(list, listMarkup(labels));
  preview(current);
  board.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      if (!event.repeat) add();
    } else if (event.key.startsWith("Arrow")) {
      event.preventDefault();
      preview(moveTarget(current, event.key, event.shiftKey));
    }
  });
  board.addEventListener("click", (event) => {
    board.focus({ preventScroll: true });
    const { x_mm, y_mm } = clickToBoard(event.clientX, event.clientY, svg.getBoundingClientRect(), BOX);
    const target = current.field ? fieldTarget(segmentAt(x_mm, y_mm)) : pointTarget(x_mm, y_mm);
    if (!target) {
      notice.textContent = "Wähle ein Ziel innerhalb des Doppelrings (bis 170 mm).";
      return;
    }
    preview(target);
    add();
  });
  root.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.dataset.kind) {
      for (const option of root.querySelectorAll("[data-kind]")) option.setAttribute("aria-pressed", String(option === button));
      preview(button.dataset.kind === "field" ? fieldTarget("T20") : pointTarget(0, 0));
      board.focus();
      return;
    }
    if (button.dataset.arrow) return preview(moveTarget(current, button.dataset.arrow));
    const action = button.dataset.edit;
    if (action === "add") return add();
    const index = Number(button.closest("li").dataset.index);
    const delta = action === "up" ? -1 : 1;
    const remove = action === "remove";
    update(remove ? labels.filter((_, i) => i !== index) : moveItem(labels, index, delta));
    notice.textContent = "";
    const row = list.children[remove ? Math.min(index, labels.length - 1) : index + delta];
    const focus = row?.querySelector(`[data-edit="${action}"]:enabled`) ?? row?.querySelector("button:enabled") ?? board;
    focus.focus({ preventScroll: true });
  });
}
