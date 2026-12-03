import { parseStartScore, START_SCORE_MIN, START_SCORE_MAX } from "../modes/x01.js";
import { api, esc, setHTML } from "./ui.js";

export function handicapScores(base, groups, averages) {
  const start = parseStartScore(base);
  if (start === null || start < 10) return [];
  const eligible = groups.flatMap((group) => {
    const values = group.profiles.map((id) => id && averages[id]);
    if (!values.every((value) => Number.isFinite(value) && value > 0)) return [];
    return [{ ...group, average: values.reduce((sum, value) => sum + value, 0) / values.length }];
  });
  if (eligible.length < 2) return [];
  const best = Math.max(...eligible.map(({ average }) => average));
  const min = Math.ceil(START_SCORE_MIN / 10) * 10;
  const max = Math.floor(START_SCORE_MAX / 10) * 10;
  return eligible.map((group) => {
    // Die stärkste Seite behält den gemeinsamen Startwert unverändert; alle anderen erhalten weniger, nie mehr.
    if (group.average === best) return { ...group, score: start };
    const rounded = 10 * Math.round(start * group.average / best / 10);
    return { ...group, score: Math.min(start, Math.max(min, Math.min(max, rounded))) };
  });
}

export function showHandicapSuggestion(details, baseInput, groups, apply) {
  if (!details || !baseInput) return;
  const ids = [...new Set(groups.flatMap(({ profiles }) => profiles).filter(Boolean))];
  if (ids.length < 2) return;
  const box = details.querySelector("[data-handicap-suggestion]");
  const load = async () => {
    if (!details.open) return;
    details.removeEventListener("toggle", load);
    const r = await api("GET", "/api/stats/handicap-averages?profiles=" + ids.map(encodeURIComponent).join(","));
    if (!details.isConnected || r.code !== 200) return;
    const draw = () => {
      const scores = handicapScores(baseInput.value, groups, r.data);
      const label = (slot) => details.querySelector(`[data-handicap-slot="${slot}"]`).previousElementSibling.textContent;
      setHTML(box, scores.length ? `<p class="dim mt">Vorschlag nach 3-Dart-Average (bis zu 10 Partien)</p>
        <ul class="list">${scores.map(({ slot, score }) => `<li><span data-handicap-label="${slot}">${esc(label(slot))}</span><b>${score}</b></li>`).join("")}</ul>
        <button type="button" class="btn" data-handicap-apply>Vorschlag übernehmen</button>` : "");
      box.querySelector("[data-handicap-apply]")?.addEventListener("click", () => apply(scores));
    };
    baseInput.addEventListener("input", draw);
    draw();
  };
  if (details.open) load();
  else details.addEventListener("toggle", load);
}
