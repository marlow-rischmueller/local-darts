/* U-Neu: Feldwahl per Pfeiltasten (rein, ohne DOM). Ein Feld ist {ring, number}.
   Ringe von innen nach außen: Bull (D25), 25 (S25), Single, Triple, Double, Miss.
   ←/→ wechselt die Zahl gegen bzw. im Uhrzeigersinn, ↑/↓ den Ring nach außen bzw. innen. */
import { SEGMENT_ORDER } from "../board.js";
import { arrowDelta, clampToBoard } from "../correction.js";

export const RINGS = Object.freeze(["DB", "SB", "S", "T", "D", "M"]);
const SPLIT_RINGS = ["DB", "SB", "SI", "T", "SO", "D", "M"];

export function fieldFromSegment(segment, fallbackNumber = 20, { splitSingles = false, position = null } = {}) {
  const s = String(segment ?? "");
  if (s === "D25") return { ring: "DB", number: fallbackNumber };
  if (s === "S25") return { ring: "SB", number: fallbackNumber };
  if (s === "MISS") return { ring: "M", number: fallbackNumber };
  const m = /^([SDT])(\d{1,2})$/.exec(s);
  if (m && SEGMENT_ORDER.includes(Number(m[2]))) {
    const ring = m[1] === "S" && splitSingles ? (position && Math.hypot(...position.slice(0, 2)) < 99.4 ? "SI" : "SO") : m[1];
    return { ring, number: Number(m[2]) };
  }
  return { ring: "S", number: fallbackNumber };
}

export function segmentOf(field) {
  if (field.ring === "DB") return "D25";
  if (field.ring === "SB") return "S25";
  if (field.ring === "M") return "MISS";
  if (field.ring === "SI" || field.ring === "SO") return `S${field.number}`;
  return `${field.ring}${field.number}`;
}

export function fieldLabel(segment) {
  if (segment === "D25") return "Bull";
  if (segment === "S25") return "25";
  if (segment === "MISS") return "Miss";
  return String(segment ?? "").replace(/^S/, "");
}

export function moveField(field, key, splitSingles = false) {
  const rings = splitSingles ? SPLIT_RINGS : RINGS;
  const ring = rings.indexOf(field.ring);
  if (key === "ArrowUp") return { ...field, ring: rings[Math.min(rings.length - 1, ring + 1)] };
  if (key === "ArrowDown") return { ...field, ring: rings[Math.max(0, ring - 1)] };
  if (key === "ArrowLeft" || key === "ArrowRight") {
    const index = SEGMENT_ORDER.indexOf(field.number);
    const step = key === "ArrowRight" ? 1 : -1;
    const number = SEGMENT_ORDER[(index + step + SEGMENT_ORDER.length) % SEGMENT_ORDER.length];
    // Auf Bull, 25 oder Miss wechselt eine Seitwärtstaste zurück auf die Zahl (Single), damit sie sichtbar wirkt.
    return { ring: ["DB", "SB", "M"].includes(field.ring) ? (splitSingles ? "SO" : "S") : field.ring, number };
  }
  return field;
}

/* Mittelpunkt eines Feldes in Board-Millimetern (x rechts, y oben); Single = äußerer Single-Bereich. */
const RADIUS = { DB: 0, SB: 11, S: 134, SI: 57.65, SO: 134, T: 103.4, D: 166, M: 195 };
export function fieldCenter(field, r = RADIUS[field.ring]) {
  if (!r) return [0, 0];
  const angle = SEGMENT_ORDER.indexOf(field.number) * 18 * Math.PI / 180;
  const round = (v) => Math.round(v * 10) / 10;
  if (field.ring === "SB") return [0, -r];
  return [round(r * Math.sin(angle)), round(r * Math.cos(angle))];
}

/* Umriss eines Feldes als SVG-Pfad (SVG-Koordinaten: y nach unten), für die Hervorhebung der Auswahl. */
const BANDS = { S: [107.4, 162], SI: [15.9, 99.4], SO: [107.4, 162], T: [99.4, 107.4], D: [162, 170], M: [170, 205], SEGMENT: [15.9, 170] };
export function fieldOutline(field) {
  if (field.ring === "DB") return circleOutline(6.35);
  if (field.ring === "SB") return `${circleOutline(15.9)} ${circleOutline(6.35)}`;
  const [inner, outer] = BANDS[field.ring];
  const centre = SEGMENT_ORDER.indexOf(field.number) * 18;
  const p = (r, a) => { const t = a * Math.PI / 180; return `${(r * Math.sin(t)).toFixed(2)} ${(-r * Math.cos(t)).toFixed(2)}`; };
  const wedge = (i, o) => `M ${p(i, centre - 9)} L ${p(o, centre - 9)} A ${o} ${o} 0 0 1 ${p(o, centre + 9)} L ${p(i, centre + 9)} A ${i} ${i} 0 0 0 ${p(i, centre - 9)} Z`;
  return field.ring === "S" ? `${wedge(15.9, 99.4)} ${wedge(inner, outer)}` : wedge(inner, outer);
}

export function circleOutline(r) {
  return `M ${-r} 0 A ${r} ${r} 0 1 0 ${r} 0 A ${r} ${r} 0 1 0 ${-r} 0 Z`;
}

/* Pfeiltasten verschieben die Position fein (0,5 mm, mit Umschalt 5 mm; wie die bisherige Oberfläche). */
export function nudgePosition(position, key, shift = false) {
  const delta = arrowDelta(key, shift);
  if (!delta) return null;
  const [x, y] = clampToBoard([position[0] + delta[0], position[1] + delta[1]]);
  return [Math.round(x * 100) / 100, Math.round(y * 100) / 100];
}
