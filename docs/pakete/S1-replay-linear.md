# S1 – Replay linear statt quadratisch (kritisch, Codex)

Stand 23.11.2026, Manager. Status: SPEZIFIZIERT, Umsetzung ab Codex-Freigabe (27.11. 12:21) nach P1.4/P1.2a/P1.1.

## Befund (Messung, SIMULIERT, Code `79fa151`, Dart-PC)
Werkzeuge und Rohausgaben: `.local/s1/` (`bench_list_matches.py`, `profile_replay.py`, `bench_copy.py`, `real_counts.py`).

| Messung | Ergebnis |
|---|---|
| Echte DB, Kopie Backup 21.11. (14 Matches, 832 Events; Median 36, Max 162 Events/Match) | `list_matches` 159 ms |
| 500 synthetische Matches à 23 Events (1 Leg, 2 Spieler) | `list_matches` 1,6 s |
| 500 synthetische Matches à 155 Events (7 Legs) | `list_matches` **52,8 s** |
| Replay eines Matches: 38 / 76 / 153 Events | 7,8 / 26,4 / 104,5 ms (≈ quadratisch) |

Ursache (cProfile): `GameState.apply` ruft bei jedem `DART_RECORDED`, `VISIT_FINALIZED` und Dart-Bearbeitung
`_rescore()` auf; `_rescore` baut ein frisches `Scoreboard` und wertet **alle Visits seit Matchbeginn** neu
(`Scoreboard.play` mit `dataclasses.replace` je Dart). Replay mit n Events kostet damit O(n²).

Betroffen (jeder Aufruf replayt vollständig): `EventStore.list_matches`/`unfinished_matches` (Startseite, Prüfung
unbekannter Matches in `server/app.py:128`), `load_match` (Ansicht beendeter Spiele, `GameSession.resume` – dort doppelt:
`load_match` und erneut im Konstruktor), `GameSession._rebuild` nach Schreibfehler, Backup-Prüfung (`backup.py:274`).
Live-Kommandos selbst bleiben O(n) je Kommando (bei 155 Events ≈ 1–2 ms) – unkritisch.

Einordnung: Bei üblicher Heimnutzung (einige Matches pro Tag) sind 500 Matches in wenigen Monaten erreicht; Startseite
und Backup-Prüfung würden dann zehn Sekunden bis Minuten brauchen. Heute (14 Matches) unauffällig.

## Ziel
Replay eines Matches linear in der Eventzahl, ohne jede fachliche Änderung: für **jedes** Eventlog ist der
`MatchView` nach jedem Event identisch zum bisherigen Verhalten (einschließlich `revision`, `warnings`, Konflikte,
`checkout_hint`, Dart-Felder `slot/score_after/bust/checkout/voided`).

## Lösungsrichtung (Vorgabe; Abweichung nur mit Begründung im Bericht)
- `GameState` hält einen Zwischenstand des `Scoreboard` **vor dem aktuellen (offenen) Visit**. Ereignisse, die nur den
  aktuellen Visit betreffen (`_on_dart`, `_on_edit`, `_on_finalized`), werten nur diesen Visit neu ab dem Zwischenstand;
  beim Schließen wird der Zwischenstand fortgeschrieben (Kopie, keine geteilten Dicts).
- `_on_correction` (kann ältere Visits/Legs treffen, `reconcile`) bleibt **vollständige** Neuberechnung wie heute und
  setzt danach den Zwischenstand neu. Ebenso jede Stelle, an der heute `_reconcile` Visits verwirft.
- Keine Änderung an Events, Datenbankschema, `MatchView`-Vertrag, Kommandos oder Regeln. Kein Cache in der Datenbank.
- Optional im selben Paket (getrennter Commit): `GameSession.resume` replayt nur einmal.

## Tests zuerst (vor der Umsetzung, eigener Commit)
1. Gleichheitsorakel: Referenzimplementierung = heutiges `_rescore` (vollständige Neuberechnung) in der Testdatei
   (Kopie, nicht im Produktcode). Für jedes Event eines Logs Vergleich `MatchView` neu == Referenz.
2. Logs: alle vorhandenen Testszenarien (`helpers.rich_scenario`, Korrektur-/Konflikt-/Entnahme-/Pause-Tests über einen
   Sammeltreiber), zufällige Kommandofolgen (Fuzz mit festem Seed, ≥ 2 000 Matches, inkl. `CorrectDart` auf alte Legs,
   Remove/Restore/Reset, Sets/Legs, In/Out-Regeln, 1–4 Spieler), und – nur wenn `LOCALDARTS_LIVE501_DATA` gesetzt –
   alle Matches aus einer **temporären Kopie** der echten DB (nie das Original öffnen).
3. Komplexitätstest: Replay von 2 000 Events ≤ 3 × Replay von 1 000 Events (linear ≈ 2×, heute ≈ 4×; Median aus
   mehreren Läufen gegen Rauschen).

## Abnahme
- Gleichheitsorakel grün; gesamte App-Suite allein grün (keine abgeschwächten Tests); Node-Suite grün.
- `bench_list_matches.py` mit 500 × 155 Events: `list_matches` < 5 s (heute 52,8 s), Ergebnis vor/nach identisch.
- Unabhängiges Codex-Review in neuer Session (kritisch: Spielzustand).

## Verworfen
- Zusammenfassung je Match in der DB cachen: Schemaänderung, Invalidierung bei Korrektur nach Spielende, behebt
  `load_match`/Backup nicht.
- In-Memory-Cache in `list_matches`: hilft nur warm; erster Aufruf nach Start bleibt langsam.
- Lazy-`_rescore` erst bei `view()`: `_refusal` liest `phase`, `finished`, `scoreboard` mitten im Replay/Live – riskanter.
