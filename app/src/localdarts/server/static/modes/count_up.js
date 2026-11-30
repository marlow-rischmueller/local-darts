/* Adapter für die erste Count-Up-Ansicht und die Regelhilfe ohne geladenen Katalog. */

export const version = "count-up-v1";

export function presentation(state) {
  const team = state.teams?.find(({ players }) => players.includes(state.current_player))?.name ?? state.current_player;
  const score = state.scores?.[team];
  const start = state.visit_start_score;
  return {
    cards: Object.fromEntries(Object.entries(state.scores || {}).map(([name, value]) => [name, { value, detail: "Summe" }])),
    score_label: "Summe",
    progress: `Runde ${state.round_number} von ${state.rounds}`,
    visit_points: Number.isFinite(start) && Number.isFinite(score) ? score - start : null,
    can_correct_finished: true,
    draw_label: "Unentschieden",
    restart_label: "Neues Spiel",
    stats_columns: [["Spieler", "name"], ["Average", "average"], ["Verlauf", "progress"]],
  };
}

export function help(config) {
  const section = (heading, text) => ({ heading, text });
  const format = config.rounds === 1 ? "Das Spiel läuft über eine Runde." : `Das Spiel läuft über ${config.rounds} Runden.`;
  return {
    known: true,
    title: "Count Up (Vorschau)",
    sections: [
      section("Ziel", "Die höchste Summe gewinnt. Bei gleicher Höchstsumme endet das Spiel unentschieden."),
      section("Ablauf", `${format} Pro Runde hat jeder Spieler eine Aufnahme mit bis zu drei Darts. Die Punkte eines Teams werden addiert.`),
      section("Korrektur", "Eine Feldkorrektur nach Spielende öffnet die letzte Aufnahme zur erneuten Bestätigung."),
    ],
    example: ["T20, D25 und S25 ergeben zusammen 135 Punkte."],
    note: "",
  };
}
