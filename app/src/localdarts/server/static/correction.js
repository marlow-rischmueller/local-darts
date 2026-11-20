// PK-18b: reine Logik der komfortablen Trefferkorrektur (Ziehen, Lupe, Pfeiltasten).
// Kein DOM, kein Netzwerk. Positionen sind Boardkoordinaten in mm (Ursprung Bull, x rechts, y oben),
// wie in board.js und im Kommando correct_dart. Der Zustandsautomat `step` ist rein:
// Zustand und Ereignis hinein, neuer Zustand und Wirkung heraus.
import { segmentAt } from "./board.js";

export const ARROW_STEP_MM = 0.5;
export const ARROW_STEP_LARGE_MM = 5;
export const BOARD_EDGE_MM = 225;   // äußerer Rand der Boardgrafik (dunkler Ring); Miss-Bereich bis hierher
export const LOUPE_SPAN_MM = 30;    // Kantenlänge des vergrößerten Ausschnitts
export const LOUPE_FRACTION = 0.36; // Lupenbreite relativ zur Boardbreite (siehe app.css)
export const GRAB_RADIUS_MM = 8;      // alter Treffbereich: nur darin wählt ein Tippen/Klick ohne Ziehen einen Marker aus
export const DRAG_GRAB_MM = 12;       // das Ziehen darf etwas weiter entfernt beginnen ...
export const DRAG_GRAB_MAX_PX = 16;   // ... aber höchstens 12 mm bzw. 16 px (das Kleinere), nie unter 8 mm
const BOARD_VIEW_MM = 480;
const LOUPE_MARGIN_MM = 25;

const THRESHOLDS_PX = Object.freeze({ mouse: 4, pen: 5, touch: 8 });
export const dragThreshold = (pointerType) => THRESHOLDS_PX[pointerType] ?? 6;

const round2 = (value) => Math.round(value * 100) / 100;
const roundPoint = (p) => [round2(p[0]), round2(p[1])];

export function arrowDelta(key, shift) {
  const step = shift ? ARROW_STEP_LARGE_MM : ARROW_STEP_MM;
  switch (key) {
    case "ArrowUp": return [0, step];
    case "ArrowDown": return [0, -step];
    case "ArrowLeft": return [-step, 0];
    case "ArrowRight": return [step, 0];
    default: return null;
  }
}

export function clampToBoard(p) {
  const [x, y] = p;
  if (!Number.isFinite(x) || !Number.isFinite(y)) return [0, 0];
  const r = Math.hypot(x, y);
  if (r <= BOARD_EDGE_MM) return [x, y];
  const k = BOARD_EDGE_MM / r;
  return [x * k, y * k];
}

export const isOutsideBoard = (p) => !(Math.hypot(p[0], p[1]) <= BOARD_EDGE_MM + 1e-6);

export function describeSegment(code) {
  if (code === "MISS") return "Daneben (Miss)";
  if (code === "S25") return "Single Bull (S25)";
  if (code === "D25") return "Bullseye (D25)";
  const kind = { S: "Single", D: "Double", T: "Triple" }[code[0]] ?? code[0];
  return `${kind} ${code.slice(1)} (${code})`;
}

export function previewFor(position) {
  const segment = segmentAt(position[0], position[1]);
  return { segment, text: describeSegment(segment), outside: isOutsideBoard(position) };
}

// Nächster Marker, dessen Abstand zum Zeiger die Zieh-Toleranz nicht überschreitet; scale = Bildschirmpixel je mm.
// Ergebnis {dartId, distance} oder null. Ob ein bloßes Tippen auswählt, entscheidet `distance` gegen GRAB_RADIUS_MM.
export function grabTarget(markers, mm, scale) {
  const px = DRAG_GRAB_MAX_PX / (scale > 0 ? scale : 1);
  const tolerance = Math.max(GRAB_RADIUS_MM, Math.min(DRAG_GRAB_MM, px));
  let best = null;
  for (const marker of markers) {
    const d = Math.hypot(marker.point[0] - mm[0], marker.point[1] - mm[1]);
    if (d <= tolerance && (!best || d < best.distance)) best = { dartId: marker.dartId, distance: d };
  }
  return best;
}

export const loupeViewBox = (position, span = LOUPE_SPAN_MM) =>
  `${position[0] - span / 2} ${-position[1] - span / 2} ${span} ${span}`;

// Die Lupe sitzt in einer Boardecke und weicht der Spitze aus: nie unter dem Finger, kein Springen.
const LOUPE_SIZE_MM = LOUPE_FRACTION * BOARD_VIEW_MM;
function cornerRect(corner) {
  const half = BOARD_VIEW_MM / 2;
  const left = corner[1] === "l";
  const top = corner[0] === "t";
  return {
    x0: (left ? -half : half - LOUPE_SIZE_MM) - LOUPE_MARGIN_MM,
    x1: (left ? -half + LOUPE_SIZE_MM : half) + LOUPE_MARGIN_MM,
    y0: (top ? half - LOUPE_SIZE_MM : -half) - LOUPE_MARGIN_MM,
    y1: (top ? half : -half + LOUPE_SIZE_MM) + LOUPE_MARGIN_MM,
  };
}
const inside = (r, p) => p[0] >= r.x0 && p[0] <= r.x1 && p[1] >= r.y0 && p[1] <= r.y1;
export function pickLoupeCorner(current, position) {
  const corners = ["tl", "tr", "bl", "br"];
  if (corners.includes(current) && !inside(cornerRect(current), position)) return current;
  return corners.find((c) => !inside(cornerRect(c), position)) ?? (corners.includes(current) ? current : "tl");
}

// Verschiebung des Markers in SVG-Koordinaten (y gespiegelt).
export const moveOffset = (origin, position) => [position[0] - origin[0], -(position[1] - origin[1])];

/* Zustandsautomat.
   mode: idle | selected | pressed | dragging | aborted | adjusting
   pressed/dragging/aborted heißen "Zeigerfolge läuft": die Oberfläche hält dann einen Gestenkontext und beendet die
   Folge über genau einen Ausgang (up oder cancel_pointer). aborted = Escape während der Folge; die Folge ist tot und
   wartet nur noch auf ihr Ende, Bewegung wird ignoriert. Ein neues down verlässt aborted ebenfalls.
   selection: {dartId, origin} oder null (die in der Oberfläche gewählte Dartkorrektur)
   Wirkung (effect.kind): none | select | tap_outside | preview | commit | cancel | deselect
   (tap_outside: Tippen ohne Ziehen weiter als 8 mm vom Marker; die Oberfläche führt die Korrektur auf den Tipppunkt
   direkt aus dem pointerup aus, das click dieser Folge wird verworfen.)
   handled: true, wenn die Taste verbraucht wurde (Standardverhalten des Browsers unterdrücken). */

export const createCorrection = () => ({ mode: "idle", selection: null });
export const sequenceRunning = (s) => s.mode === "pressed" || s.mode === "dragging" || s.mode === "aborted";

/* Besitz einer Zeigerfolge (pointerdown bis zum click danach). Wird bei jedem pointerdown neu festgelegt:
   OWNER_GESTURE (ein Marker in Greifweite: Automat entscheidet alles, ein click dieser Folge wird immer verworfen)
   oder OWNER_CLICK (der alte Klickweg über das click-Ereignis). Ohne Folge (seq null: Tastatur, Hilfstechnik) gilt das click.
   dbl: der Druck war der zweite eines Doppelklicks (click-Zahl >= 2). */
export const OWNER_GESTURE = "gesture";
export const OWNER_CLICK = "click";
export const startSequence = (pointerId, owner) => ({ pointerId, owner, dbl: false });
// Das click verbraucht die Folge (seq danach null). detail = Klickzahl des click-Ereignisses.
export function claimClick(seq, detail = 1) {
  if (!seq) return { process: true, seq: null };
  if (seq.owner === OWNER_GESTURE) return { process: false, seq: null };
  return { process: !(detail >= 2), seq: null };
}

const NONE = Object.freeze({ kind: "none" });
const hasPreview = (s) => s.mode === "dragging" || s.mode === "adjusting";
const settled = (s, extra = {}) => ({
  ...s, mode: s.selection ? "selected" : "idle",
  dartId: undefined, origin: undefined, position: undefined, pointerId: undefined, pointerType: undefined,
  startClient: undefined, grab: undefined, ...extra,
});
const out = (state, effect = NONE, handled = false) => ({ state, effect, handled });

function previewEffect(state, position) {
  const rounded = roundPoint(position);  // Vorschau und Senden rechnen mit derselben Position
  const view = previewFor(rounded);
  return { kind: "preview", dartId: state.dartId, origin: state.origin, position: rounded,
    via: state.mode === "dragging" ? "pointer" : "key", ...view };
}
function commitEffect(state, position) {
  const p = roundPoint(position);
  return { kind: "commit", dartId: state.dartId, position: p, segment: segmentAt(p[0], p[1]) };
}

export function step(state, ev) {
  switch (ev.type) {
    case "select": {
      const selection = { dartId: ev.dartId, origin: ev.origin ?? null };
      if (sequenceRunning(state)) return out({ ...state, selection });
      return out(settled({ ...state, selection }), hasPreview(state) ? { kind: "cancel" } : NONE);
    }
    case "deselect": {
      if (sequenceRunning(state)) return out({ ...state, selection: null });
      return out(settled({ ...state, selection: null }), hasPreview(state) ? { kind: "cancel" } : NONE);
    }
    case "down": {
      if (state.mode === "pressed" || state.mode === "dragging") return out(state);
      const cancel = hasPreview(state) ? { kind: "cancel" } : NONE;  // aborted: die tote Folge wird ersetzt
      return out({
        ...state, mode: "pressed", dartId: ev.dartId, origin: ev.origin, pointerId: ev.pointerId,
        pointerType: ev.pointerType, startClient: ev.client, distance: ev.distance ?? Infinity,
        grab: [ev.origin[0] - ev.mm[0], ev.origin[1] - ev.mm[1]], position: undefined,
      }, cancel);
    }
    case "move": {
      if (ev.pointerId !== state.pointerId) return out(state);
      if (state.mode === "pressed") {
        const moved = Math.hypot(ev.client[0] - state.startClient[0], ev.client[1] - state.startClient[1]);
        if (moved < dragThreshold(state.pointerType)) return out(state);
        const next = { ...state, mode: "dragging" };
        next.position = [ev.mm[0] + state.grab[0], ev.mm[1] + state.grab[1]];
        return out(next, previewEffect(next, next.position));
      }
      if (state.mode === "dragging") {
        const next = { ...state, position: [ev.mm[0] + state.grab[0], ev.mm[1] + state.grab[1]] };
        return out(next, previewEffect(next, next.position));
      }
      return out(state);
    }
    case "up": {
      if (ev.pointerId !== state.pointerId) return out(state);
      if (state.mode === "aborted") return out(settled(state));
      if (state.mode === "pressed") {
        if (!(state.distance <= GRAB_RADIUS_MM)) return out(settled(state), { kind: "tap_outside" });
        const selection = { dartId: state.dartId, origin: state.origin };
        return out(settled({ ...state, selection }), { kind: "select", dartId: state.dartId });
      }
      if (state.mode === "dragging") {
        if (isOutsideBoard(state.position)) return out(settled(state), { kind: "cancel" });
        return out(settled({ ...state, selection: null }), commitEffect(state, state.position));
      }
      return out(state);
    }
    case "cancel_pointer": {
      if (ev.pointerId !== state.pointerId) return out(state);
      if (state.mode === "pressed" || state.mode === "aborted") return out(settled(state));
      if (state.mode === "dragging") return out(settled(state), { kind: "cancel" });
      return out(state);
    }
    case "cancel":
      return out(settled({ ...state, selection: null }), hasPreview(state) ? { kind: "cancel" } : NONE);
    case "abandon":  // ein Zeiger geht auf dem Board nieder: eine laufende Pfeilverschiebung wird verworfen, die Auswahl bleibt
      if (state.mode === "adjusting") return out(settled(state), { kind: "cancel" });
      return out(state);
    case "key": {
      const delta = arrowDelta(ev.key, ev.shift);
      if (delta) {
        if (state.mode === "adjusting") {
          const position = roundPoint(clampToBoard([state.position[0] + delta[0], state.position[1] + delta[1]]));
          const next = { ...state, position };
          return out(next, previewEffect(next, position), true);
        }
        if (state.mode === "selected" && state.selection?.origin) {
          const { dartId, origin } = state.selection;
          const position = roundPoint(clampToBoard([origin[0] + delta[0], origin[1] + delta[1]]));
          const next = { ...state, mode: "adjusting", dartId, origin, position };
          return out(next, previewEffect(next, position), true);
        }
        return out(state);
      }
      if (ev.key === "Enter") {
        if (state.mode !== "adjusting") return out(state);
        return out(settled({ ...state, selection: null }), commitEffect(state, state.position), true);
      }
      if (ev.key === "Escape") {
        if (state.mode === "dragging") return out({ ...state, mode: "aborted", position: undefined }, { kind: "cancel" }, true);
        if (state.mode === "pressed") return out({ ...state, mode: "aborted" }, NONE, true);
        if (state.mode === "aborted") return out(state, NONE, true);  // Tastenwiederholung: verbraucht, ohne Wirkung
        if (state.mode === "adjusting") return out(settled(state), { kind: "cancel" }, true);
        if (state.mode === "selected") return out(settled({ ...state, selection: null }), { kind: "deselect" }, true);
        return out(state);
      }
      return out(state);
    }
    default:
      return out(state);
  }
}
