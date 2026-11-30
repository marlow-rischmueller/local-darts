export const DASH = "–";
export const decimal = (value) => (Number.isFinite(value) ? value.toFixed(2).replace(".", ",") : DASH);

export function statisticEntries(stats) {
  if (!stats || !stats.match || !Array.isArray(stats.players)) return [];
  return [
    ...stats.players.filter((name) => stats.match[name]).map((name) => [name, stats.match[name]]),
    ...Object.entries(stats.teams || {}),
  ];
}
