# PK-18c Checkout-Vorschläge

## Zweck
Die Oberfläche zeigt dem aktiven Spieler einen Abschlussweg (z. B. `Checkout: T20 T20 Bull`,
`Checkout: D20`), passend zum angezeigten Rest und zu den noch verfügbaren Darts des Durchgangs.
Anforderung: unter Double Out ausschließlich gültige Abschlüsse.

## Architektur
- `app/src/localdarts/game/checkout_hint.py`: reine, deterministische Funktion
  `checkout_hint(rest, darts_left, out_rule) -> tuple[str, ...] | None` (Segmentcodes, z. B. `D25`).
  Liest nur `OutRule.accepts`; `scoring.py` und die Regeln sind unverändert.
- `MatchView` (state.py) erhält zwei additive Felder mit Default: `out_rule` und `checkout_hint`
  (im JSON `null` oder Liste). Der Server liefert damit den Anzeigezustand; die UI berechnet nichts.
- `logic.js`: `viewModel().checkout = {segments, text}` oder `null`; `D25` wird als `Bull`, `S25` als `25`
  beschriftet; defensive Prüfung des Formats. `app.js` zeigt die Zeile in der Karte des aktiven Spielers
  (`.checkout`, große Schrift, über die volle Kartenbreite).

## Wann es einen Vorschlag gibt
Nur wenn das Spiel läuft, der Durchgang nicht abgeschlossen ist, kein Konflikt vorliegt, der Spieler
bereits eröffnet hat (Double/Master In) und weder vorläufiger Bust noch vorläufiger Checkout besteht.
Der Rest ist der aktuell angezeigte Rest (nach Korrekturen neu berechnet); verfügbare Darts =
3 minus nicht entfernte Darts des Durchgangs. Ohne gültigen Weg (z. B. 169, 168, 166, 165, 163, 162, 159,
> 170, bei Double/Master Out auch 1) oder ohne verbleibende Darts: kein Vorschlag, keine Anzeige.

## Auswahlreihenfolge (deterministisch)
1. Wenigste Darts.
2. Wenigste Doubles als Setup-Darts (verhindert z. B. `D20 D20` für 80).
3. Wenigste unübliche Setup-Darts: Triple unter 10 (T1..T9) und Outer Bull (S25).
4. Bevorzugtes Abschlussfeld. Double Out: D20, D16, D8, D10, D12, D18, D4, D6, D14, D2, D1, D5, D9, D13,
   D15, D17, D3, D7, D11, D19, Bull. Master Out: dieselben Doubles, danach Triples 20 bis 1.
   Straight Out: allgemeine Reihenfolge.
5. Setup-Darts in Wurfreihenfolge nach Rang: Triple 20..1, Bull, Single 20..1, Outer Bull, Double 20..1.

Beispiele (Double Out): 170 T20 T20 Bull; 167 T20 T19 Bull; 164 T20 T18 Bull; 161 T20 T17 Bull;
160 T20 T20 D20; 121 T17 T10 D20; 103 T20 S3 D20; 100 T20 D20; 61 T15 D8; 60 S20 D20; 50 Bull;
43 S3 D20; 40 D20; 32 D16; 3 S1 D1; 2 D1.
Tail-Konsistenz: Trifft der Spieler den vorgeschlagenen Dart, ist der neue Vorschlag der Rest des alten
(dauerhafter Test), die Anzeige springt nicht.

## Grenzen
- Die Tabelle wird algorithmisch erzeugt, nicht aus Fremdquellen kopiert. Einzelne Wege sind gültig und
  minimal, weichen aber von gängigen Profitabellen ab (z. B. 121 `T17 T10 D20` statt `T20 T11 D14`;
  80 `T16 D16` statt `T20 D10`). Eine kuratierte Tabelle wäre eine Produktentscheidung.
- Straight Out: Vorschlag = wenigste Darts mit beliebigem Abschlussfeld (Rest bis 180); Master Out: Abschluss
  auf Double oder Triple. Beide sind korrekt, aber nicht für Anzeigekomfort optimiert.
- Es wird nur der erste Vorschlag gezeigt; keine Alternativen, keine Wahrscheinlichkeiten.
- Bei Double In vor der Eröffnung kein Vorschlag.

## Tests
- `app/tests/test_checkout_hint.py`: alle Reste 1-180 x 1-3 Darts x 3 Out-Regeln gegen ein unabhängiges
  Orakel (Existenz, Summe, gültiger letzter Dart, Länge, Minimalität), feste Beispiele, Anzeigezustand
  (Bust, Checkout, Korrektur, Double In, JSON).
- `app/tests/ui/logic.test.mjs`: viewModel-Checkout.
- `app/tests/test_ui_browser.py::test_checkout_hint_is_rendered_for_active_player` (Edge headless).
