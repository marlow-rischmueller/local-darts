// Rechenkern aus dartlabor/src/core (e210c0e), Modul-Worker für LocalDarts.
import { targets } from './board-score.js';
import { fitProfile } from './throw.js';
import { bestAim, expectedScore, expectedScoreMap } from './ev.js';

const named = targets();
const comparison = ['T20', 'T19', 'Bull'].map(label => ({
  label, point: named.find(t => t.label === label.toUpperCase()),
}));

self.onmessage = ({ data }) => {
  const { id, deviations } = data ?? {};
  try {
    if (!Array.isArray(deviations)) throw new TypeError('Abweichungen fehlen');
    const count = deviations.length;
    const throws = deviations.map(({ dx, dy }) => {
      if (!Number.isFinite(dx) || !Number.isFinite(dy)) throw new TypeError('Ungültige Abweichung');
      return { aim: { x: 0, y: 0 }, hit: { x: dx, y: dy } };
    });
    if (count < 60) {
      self.postMessage({ id, count });
      return;
    }
    const profile = fitProfile(throws);
    const best = bestAim(profile);
    const map = expectedScoreMap(profile);
    const compare = comparison.map(({ label, point }) => ({
      label, ev: expectedScore(profile, point.x, point.y),
    }));
    self.postMessage({ id, count, profile, best, map, compare }, [map.values.buffer]);
  } catch (error) {
    self.postMessage({ id, error: error.message });
  }
};
