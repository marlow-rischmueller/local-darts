/* Meilensteine aus der lesenden Serverableitung, unabhängig von der Punkteansage. */
import { esc } from './ui.js';
import { routeHash, metricText } from './model.js';

const valueText = (row) => `${metricText(row.value, '')}${row.start_score ? ` Darts · X01 ${row.start_score}` : ''}`;

export function milestoneMarkup(data) {
  if (!data) return '';
  return `<section class="mt" id="profile-milestones"><h3>Meilensteine</h3>
    <p class="dim">Insgesamt · ${data.matches} ${data.matches === 1 ? 'gewertete X01-Partie' : 'gewertete X01-Partien'}</p>
    ${data.achieved.length ? `<div class="tablewrap"><table><thead><tr><th>Erreicht</th><th>Wert</th><th>Datum / Partie</th></tr></thead><tbody>
      ${data.achieved.map((row) => `<tr data-milestone="${esc(row.key)}"><td>${esc(row.label)}</td><td>${esc(valueText(row))}</td>
        <td><a href="${routeHash('sieg', row.match_id)}">${esc(new Date(row.date).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' }))}</a></td></tr>`).join('')}
      </tbody></table></div>` : '<p class="empty">Noch keine Meilensteine erreicht.</p>'}
    ${data.next.length ? `<details class="mt"><summary>Nächste Meilensteine</summary><ul>
      ${data.next.map((row) => `<li>${esc(row.label)}</li>`).join('')}</ul></details>` : ''}</section>`;
}

const identity = (row) => JSON.stringify([row.profile_id, row.key, row.source, row.value]);

export function createMilestoneNotices({ api, paint, schedule = setTimeout, cancel = clearTimeout }) {
  let matchId = null, state = null, initialSources = new Set(), seen = new Set(), displayed = [];
  let request = 0, expiry = null, poll = null;

  function clear() {
    cancel(expiry);
    cancel(poll);
    expiry = poll = null;
    displayed = [];
    paint('');
  }

  function reset() {
    request++;
    matchId = state = null;
    clear();
  }

  function show() {
    const names = new Map(Object.entries(state.profiles ?? {}).map(([name, pid]) => [pid, name]));
    paint(displayed.map((row) => `${names.get(row.profile_id) ?? 'Profil'} · ${row.label} (${valueText(row)})`).join(' · '));
  }

  async function refresh() {
    const id = matchId, token = ++request;
    const response = await api('GET', `/api/matches/${encodeURIComponent(id)}/milestones`);
    if (token !== request || id !== matchId || response.code !== 200 || response.data.revision < state.revision) return;
    const rows = response.data.items;
    const valid = new Set(rows.map(identity));
    displayed = displayed.filter((row) => valid.has(identity(row)));
    const fresh = rows.filter((row) => !seen.has(identity(row)) && !initialSources.has(row.source));
    for (const row of rows) seen.add(identity(row));
    initialSources.clear();
    if (fresh.length) {
      displayed = fresh;
      cancel(expiry);
      expiry = schedule(clear, 2500);
    }
    if (!displayed.length) { clear(); return; }
    show();
    // Auch nach dem Wechsel zur Ergebnisseite eine ungültige Einblendung entfernen.
    cancel(poll);
    poll = schedule(refresh, 250);
  }

  async function observe(next) {
    if (next.rules_version !== 'x01-v1') { reset(); return; }
    if (next.match_id !== matchId) {
      reset();
      matchId = next.match_id;
      initialSources = new Set(next.darts.map((dart) => dart.dart_id));
      if (next.status === 'BEENDET') initialSources.add('match');
      seen = new Set();
    } else if (state && next.revision <= state.revision) return;
    state = next;
    // Eine Korrektur darf bis zur erneuten Ableitung keinen alten Bestwert zeigen.
    if (displayed.length) paint('');
    await refresh();
  }

  return { observe, reset };
}
