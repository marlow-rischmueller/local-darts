// Arcade-Objekte liegen wie die Treffer in Board-Millimetern.
const monsterColors = {
  blob: ["#50d3a2", "#188467"],
  imp: ["#ffb867", "#b25225"],
  bat: ["#bba7ff", "#6147a4"],
  king: ["#ff9bb5", "#a23760"],
};

const fruitColors = {
  orange: ["#ffad52", "#ffd49b"],
  kiwi: ["#8cc84e", "#d9ed9c"],
  dragonfruit: ["#e48ad7", "#ffd0f6"],
  lime: ["#7ed568", "#cef5ba"],
  watermelon: ["#f9758c", "#b7ed9f"],
};

function monsterMarkup(target) {
  if (!target) return "";
  const { x, y, radius, head_radius: head, hp, index, kind } = target;
  const [light, dark] = monsterColors[kind];
  return `<g data-arcade-object="monster" data-index="${index}" transform="translate(${x} ${-y})">
    <circle r="${radius}" fill="${dark}" fill-opacity=".72" stroke="${light}" stroke-width="1.8"/>
    <circle r="${head}" fill="${light}" stroke="#fff" stroke-opacity=".85" stroke-width=".8"/>
    <circle cx="${-head * .33}" cy="${-head * .12}" r="${head * .1}" fill="#20222b"/>
    <circle cx="${head * .33}" cy="${-head * .12}" r="${head * .1}" fill="#20222b"/>
    <path d="M ${-head * .28} ${head * .28} q ${head * .28} ${head * .22} ${head * .56} 0"
      fill="none" stroke="#20222b" stroke-width="1" stroke-linecap="round"/>
    ${Array.from({ length: hp }, (_, i) =>
      `<circle cx="${(i - (hp - 1) / 2) * 4.5}" cy="${radius * .72}" r="1.3" fill="#fff"/>`).join("")}
  </g>`;
}

function fruitMarkup({ fruit, rest, pieces }) {
  const [flesh, edge] = fruitColors[fruit];
  const polygon = (fragment) => fragment.map(([x, y]) => `${x.toFixed(2)},${(-y).toFixed(2)}`).join(" ");
  const removed = pieces.map((piece) => `<polygon data-arcade-object="fruit-piece" points="${polygon(piece)}"
    fill="${flesh}" fill-opacity=".10" stroke="${edge}" stroke-opacity=".55" stroke-dasharray="3 3"/>`).join("");
  return removed + (rest.length ? `<polygon data-arcade-object="fruit-rest" points="${polygon(rest)}"
    fill="${flesh}" fill-opacity=".30" stroke="${edge}" stroke-width="1.8" stroke-linejoin="round"/>` : "");
}

function attackerMarkup({ segment, stage, ring, x, y }) {
  return `<g data-arcade-object="attacker" role="img" transform="translate(${x} ${-y})">
    <title>Segment ${segment} · ${ring} · Stufe ${stage}</title>
    <circle r="8" fill="#152635" stroke="#fff" stroke-width="1.5"/>
    <text fill="#fff" text-anchor="middle" dominant-baseline="central" font-size="12" font-weight="700">${stage}</text>
  </g>`;
}

export function arcadeBoardMarkup(arcade) {
  switch (arcade?.type) {
    case "monster-hunt": return monsterMarkup(arcade.monster);
    case "fruit-samurai": return fruitMarkup(arcade);
    case "space-defense": return arcade.attackers.map(attackerMarkup).join("");
    default: return "";
  }
}
