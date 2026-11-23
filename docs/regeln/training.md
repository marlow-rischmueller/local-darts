# Regelblatt Training (Vorschlag, F3.10b)

Stand 23.11.2026, **Vorschlag des Managers** (F3.10b, MODE-003, MODE-009, MODE-010) – noch nicht umgesetzt;
Nutzerfreigabe vor Produktivfreigabe (bis dahin im UI „Vorschau“). Aufbau wie `docs/regeln/x01.md`.
Quellen: Anforderungskatalog v0.2 (MODE-003/009/010), Funktionsinventur MODE-03…09 (`.local/quellen_2026-11-03/`).

## Gemeinsam für alle Trainingsmodi
- Spieler 1–4, je Spieler eigener Stand; Reihenfolge und Visit-Abschluss (Darts ziehen oder „Nächster Spieler“) wie X01.
  Teams entfallen im Training.
- Ein Visit hat höchstens 3 Darts. `MISS` und Darts außerhalb des Ziels verbrauchen den Dart.
- Korrektur wie X01: Stand wird aus allen Visits neu berechnet. Ändert eine Korrektur ein bereits beendetes Ergebnis
  (z. B. Ziel erreicht/nicht erreicht) bei späteren Darts → historischer Konflikt (Kennzeichnung, keine stille Umbuchung).
- Zufall (Random Checkout) wird beim Ziehen als Event gespeichert; Replay würfelt nie neu.
- Ergebnisse sind als **Training** gekennzeichnet (`rules_version`, Modus, Einstellungen, Profil, Zeit); sie zählen nie
  als X01-Match, -Sieg oder in die X01-Statistik (MODE-010).
- Abbruch jederzeit möglich; Ergebnis wird als „abgebrochen“ mit bis dahin geworfenen Darts gespeichert.

## Count Up (`count-up-v1`)
| Einstellung | Werte | Standard |
|---|---|---|
| Runden | 5–20 | 8 |
- Jeder Dart zählt seine Punkte (wie X01, Bull 50, Single-Bull 25). Kein Bust, kein Out.
- Ende nach der letzten Runde. Ergebnis: Gesamtpunkte, Ø je Visit. Mehrere Spieler: höchste Summe gewinnt, Gleichstand bleibt Gleichstand.
- Beispiel: 8 Runden, je T20 T20 T20 → 1 440 Punkte.

## Around the Clock (`around-the-clock-v1`)
| Einstellung | Werte | Standard |
|---|---|---|
| Treffer zählt | jedes Feld der Zahl / nur Double / nur Triple | jedes Feld |
| Sprung | aus / Double +2, Triple +3 | aus |
| Abschluss | mit Bull / ohne | mit Bull |
- Ziele der Reihe nach 1, 2, …, 20, danach Bull (Single- oder Bull-Feld). Ein Treffer auf das aktuelle Ziel rückt weiter;
  mehrere Treffer in einem Visit rücken mehrfach weiter (der zweite Dart zielt schon auf die nächste Zahl).
- Sprung „an“: Double rückt 2, Triple 3 Ziele weiter (höchstens bis Bull). Nur zusammen mit „jedes Feld“.
- Ende, wenn das letzte Ziel getroffen ist; weitere Darts des Visits entwertet. Ergebnis: Darts bis zum Ende.
- Beispiel: S1, MISS, D2 → nächstes Ziel 3 (ohne Sprung).

## Round the World (`round-the-world-v1`)
- Wie Around the Clock, aber Ziele **in Boardreihenfolge im Uhrzeigersinn ab 20**: 20, 1, 18, 4, 13, 6, 10, 15, 2, 17,
  3, 19, 7, 16, 8, 11, 14, 9, 12, 5, danach Bull. Gleiche Einstellungen. Eigener Modus (nicht mit ATC gleichsetzen).

## Segment Training (`segment-training-v1`)
| Einstellung | Werte | Standard |
|---|---|---|
| Ziel | Zahl (alle Felder) / Single / Double / Triple einer Zahl 1–20; Bull (Single-Bull oder Bull) / nur Bull | D20 |
| Darts | 15–99 (Vielfaches von 3) | 30 |
- Treffer = Dart im gewählten Ziel. Ende nach der gewählten Dartzahl. Ergebnis: Treffer, Trefferquote, Darts bis zum
  ersten Treffer.

## Bob's 27 (`bobs-27-v1`)
- Start 27 Punkte. Runden: D1, D2, …, D20, danach Bull (D25) – je Runde ein Visit mit 3 Darts auf dieses Double.
- Jeder Treffer addiert den Doublewert (Runde D7: +14 je Treffer). Kein Treffer im Visit: Doublewert wird abgezogen.
- Ende bei Stand ≤ 0 (nicht bestanden) oder nach der Bull-Runde (bestanden). Ergebnis: Endstand, erreichte Runde,
  Trefferquote je Double.
- Beispiel: Runde D1 ohne Treffer → 25; Runde D2 mit 1 Treffer → 29.

## 121 Checkout (`checkout-121-v1`)
| Einstellung | Werte | Standard |
|---|---|---|
| Darts je Versuch | 9 (3 Visits) / 6 / 3 | 9 |
| Nach Fehlversuch | Ziel bleibt / Ziel −1 (nie unter 121) | Ziel bleibt |
| Versuche | 5–50 | 10 |
- Jeder Versuch ist ein X01-Leg mit Startwert = aktuelles Ziel, Double Out, Straight In; Bust beendet den Visit wie X01,
  der Versuch läuft mit restlichen Visits weiter.
- Checkout innerhalb der Darts → Ziel +1 (höchstens 170). Sonst Fehlversuch nach Einstellung.
- Ergebnis: höchstes erreichtes Ziel, Erfolgsquote, Darts je erfolgreichem Checkout.

## Random Checkout (`random-checkout-v1`)
| Einstellung | Werte | Standard |
|---|---|---|
| Bereich | 2–40 / 41–100 / 101–170 / 2–170 | 2–170 |
| Darts je Versuch | 3 / 6 / 9 | 9 |
| Versuche | 5–50 | 10 |
- Ziel je Versuch zufällig, gleichverteilt aus den mit 3 Darts Double Out lösbaren Resten des Bereichs (also ohne 159,
  162, 163, 165, 166, 168, 169 – auch bei 6/9 Darts, damit Ziele vergleichbar bleiben). Das gezogene Ziel wird als Event
  gespeichert.
- Ablauf je Versuch wie 121 Checkout (Bust wie X01). Ergebnis: Erfolgsquote, Ø Darts je Checkout, Liste der Ziele.

## 170er-Finish (`finish-170-v1`, MODE-009)
| Einstellung | Werte | Standard |
|---|---|---|
| Darts je Versuch | 3 / 6 / 9 | 3 |
| Versuche | 5–50 | 10 |
- Jeder Versuch: X01 ab 170, Double Out. Bust beendet den Visit wie X01.
- **Nicht abgeschlossener Versuch** (Darts verbraucht ohne Checkout): Versuch „nicht gecheckt“ mit Rest; kein
  Matchverlust, keine X01-Wertung (T-MODE-009-N). Nächster Versuch startet wieder bei 170.
- Ergebnis: Erfolgsquote, bester Rest, Darts je Checkout.

## Offene Punkte für die Nutzerfreigabe
1. Count Up: 8 Runden als Standard?
2. Bob's 27: Ende bei ≤ 0 (verbreitet) oder erst < 0?
3. 121 Checkout: Fehlversuch „Ziel bleibt“ oder „−1“ als Standard? 9 Darts je Versuch?
4. 170er-Finish: 3 Darts (eine Aufnahme) als Standard?
