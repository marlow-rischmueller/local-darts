# STAT2: Statistik-Erweiterung (Server)

Alle Werte werden lesend aus dem Ereignisverlauf neu berechnet (STAT-010); es gibt keine neue Speicherung und keine
Schema-Änderung. Einbezogen werden nur beendete Partien (abgebrochene/offene nie), Zeitbezug ist das Matchende (UTC).
Fehlerfälle: ungültige Parameter -> 422 `invalid_statistics_filter`; unbekanntes Profil -> 404 `profile_not_found`.

## Zeitraum (alle drei Endpunkte)
`from`/`to` wie bisher (Datum oder ISO mit Zeitzone). Neu: `period=all|365d|90d|30d|7d` -> `von = clock() - N*86400`,
`bis = offen`. `period` zusammen mit `from`/`to` (und `period` ungleich `all`) -> 422. Die Zeitquelle ist die Server-Uhr.

## GET /api/profiles/{id}/stats  (bestehend, additiv)
Neuer Schlüssel `extended` (nur X01, Filter `mode` beachtet; ohne Partien `message` = "Noch keine Spiele im Zeitraum"):
`results` (matches/wins/losses/win_rate), `legs` und `sets` (won/lost), `visit_scores` (60+/100+/140+/180 kumulativ plus
exklusive `buckets`), `checkout` (Darts-Quote und je Doppel `doubles.D20 = {attempts, hits, rate}`), `bull`
(outer/inner/rate), `distribution` (`segments` nach Feld mit count/share in Brettreihenfolge, `rings`),
`matches_vs_bots`, `average_history` (`axis`, `points` mit match_id/date/value/first9_average/won).
Bestehende Felder (average, first9_average, count_100/140/180, highest_finish, best_leg_darts, darts_per_leg, busts,
bust_rate, double_estimate, top_fields, trend, totals mit Spielzeit) bleiben unverändert.

## GET /api/stats/compare?profiles=a,b[,c...]&mode=&period=
2 bis 8 verschiedene Profile. Antwort: `metrics` (Metadaten: key/label/unit/better = higher|lower|null), je Profil
`profile_id`, `name`, `totals`, `metrics` (flach, Schlüssel wie in `metrics`), `results`, `legs`, `sets`,
`average_history`, `message`. Kein X01-Wert -> `null` (nicht 0).

## GET /api/stats/h2h?a=&b=&mode=&period=&limit=10
Nur beendete Partien, in denen a und b in **verschiedenen** Teams spielten (Teammitglieder sind keine Gegner; Bots/Ghosts
haben kein Profil und zählen nicht). `matches` (total/a_wins/b_wins/other), `legs`/`sets` (nur X01), `statistics.a|b`
(average, first9_average, darts, points, count_180, count_140_plus, highest_finish), `average_history.series.a|b` mit
`axis`, `recent` (neueste zuerst, `limit` 1..50: match_id, date, mode, winner a|b|other, players, `result` legs/sets/average
nur X01). Leer: `message` = "Noch keine gemeinsamen Spiele im Zeitraum".

## Formeln (Quelle: Anforderungen v0.2, 08_Statistikformeln, Abschnitt 2)
- 3-Dart-Average = 3 x Netto-Punkte / geworfene Darts; Bust-Aufnahme = 0 Punkte, die Darts zählen mit.
- Aufnahmepunkte = Startrest - Rest nach letztem gezählten Dart (0 bei Bust); 60+/100+/140+ kumulativ, 180 = ein Ereignis.
- Checkout-Dart-Quote = Treffer / Ein-Dart-Checkoutversuche (Rest mit Ein-Dart-Finish); je Doppel getrennt. Keine
  Versuche -> `null` ("nicht auswertbar"), nie 0 %.
- Bull-Quote = (S25 + D25) / gezählte Darts. Sets: Endstand des Spielstands; Legs aus den Leg-Siegern der Partie.
- Siegquote = Siege / Partien (Team-Sieg zählt für alle Mitglieder).
- Heatmap-Punkte (Koordinaten) werden nicht aggregiert; Feldverteilung ersetzt sie auf Profilebene
  (Punktdaten je Match unter `/api/matches/{id}/stats`).
