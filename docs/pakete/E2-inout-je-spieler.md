# E2 – In-/Out-Regel je Spieler/Team (Handicap)

Nutzerwunsch 17.12.2026, freigegeben mit E-161. Klasse **kritisch** (Spielregeln/Buchung): Tests zuerst, Implementierung Codex,
unabhängiges Review in frischer Session (höchstens zwei, E-100).

## Ziel
Zusätzlich zum Startwert-Handicap (Paket X, E-132) bekommt in X01 jeder Spieler bzw. jedes Team optional eine eigene Eingangs- und
Ausgangsregel (Straight/Double/Master). Beispiel: Erfahrener spielt Double-Out, Anfänger Single-Out. Standard: alle wie die Spielregel.

## Manager-Festlegungen (einfach änderbar)
- **Datenmodell:** analog `start_scores` zwei optionale Listen `in_rules` und `out_rules` in der Match-Konfiguration (je Spieler bzw. Team,
  gleiche Länge und Reihenfolge wie `start_scores`), Werte `STRAIGHT`/`DOUBLE`/`MASTER`. Fehlt eine Liste, gilt die globale Regel für alle.
  Gespeichert im Startereignis wie `start_scores`; `rules_version` bleibt `x01`. Alte Matches ohne die Felder spielen bit-gleich nach.
- **Spielkern:** Öffnen, Checkout, Bust und „toter Rest“ nutzen die Regel des jeweiligen Teams. Prüfung „nicht beendbar“
  (Startwert 3) je Team mit dessen Regeln und Startwert.
- **Anzeige:** Checkout-Hinweis und Eröffnungs-Finish nach der Regel des aktiven Spielers. In der Spielerzeile ein kleines Kürzel nur bei
  Abweichung von der Spielregel (z. B. „SO“, „DI“, „MO“). Zusammenfassung/Ergebnis nennt abweichende Regeln.
- **Setup (neue UI):** im eingeklappten Handicap-Bereich je Spieler/Team neben dem Startwert zwei Auswahlen „Eingang“/„Ausgang“ mit
  Voreinstellung „wie Spiel“. Nur Abweichungen werden gesendet.
- **Bots:** werfen nach ihrer eigenen Regel. **Ghost-Slots:** keine abweichende Regel (Server lehnt ab), weil die Quell-Legs unter der
  Spielregel entstanden.
- **Statistik:** Checkout-Chancen, Doppelquote und Finish-Möglichkeit je Spieler nach dessen Ausgangsregel. Elo, Handicap-Vorschlag,
  Meilensteine unverändert.
- **Revanche:** übernimmt die Regeln je Spieler wie die Startwerte. **Turnier:** in diesem Paket nicht unterstützt (Turnier-Setup ohne
  diese Auswahl; Server lehnt die Felder für Turnierpartien ab). Alte UI `/alt`: unverändert, zeigt keine Kürzel.

## Verworfen
- Eigene `rules_version` (`x01-v2`): unnötig, die Felder sind optional und alte Matches bleiben gleich.
- Regel je Spieler als Profil-Einstellung: vermischt Profil und Partie; Handicap gilt je Partie wie der Startwert.

## Abnahme
- Neue Tests: Konfiguration (Länge/Werte/Teams/Ghost-Ablehnung/Startwert 3 je Team), Spielkern (gemischte Regeln: Öffnen, Checkout,
  Bust, toter Rest je Spieler; Korrektur/Rescore), Ereignis-Roundtrip und Replay, Bot, Statistik, Revanche, Server-API, Node (Setup), ein
  Firefox-Test (Setup mit Single-Out für Spieler 2 → Checkout per Single bucht Sieg).
- Bestehende Tests grün ohne Abschwächung, insbesondere `test_x01_start_scores*`, `test_config`, `test_rematch`, Real-DB-Replay.
- Hardware: kurzer Boardtest (ein Spiel mit gemischten Regeln, Anzeige am Hochkant-TV) – siehe Boardtest-Checkliste E1–E4.
