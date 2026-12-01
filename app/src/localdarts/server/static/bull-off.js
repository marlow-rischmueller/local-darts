// Eine Wiederholung ordnet nur die zuvor gleichplatzierten Führenden neu.
export function rankBullRound(order, contenders, scores) {
  const ranked = [...contenders].sort((a, b) => scores.get(b) - scores.get(a));
  const leaders = ranked.filter((id) => scores.get(id) === scores.get(ranked[0]));
  return {
    order: [...ranked, ...order.filter((id) => !contenders.includes(id))],
    tied: leaders.length > 1 ? leaders : [],
  };
}

export function orderBullOffLineup({ places, teams }, order) {
  if (teams) return { places, teams: order.map((name) => teams.find((team) => team.name === name)) };
  return { places: order.map((slot) => places.find((place) => place.slot === slot)) };
}
