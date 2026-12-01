# Ursprünglicher Cricket-Vorschlag

Ursprünglicher Vorschlag vom 23.11.2026. Für F3.10c gelten die aktuellen Vorschläge für
[Cricket Standard](cricket-standard.md), [Cricket Cut-Throat](cricket-cut-throat.md), [Cricket No Score](cricket-no-score.md),
[Cricket Tactics](cricket-tactics.md), [Cricket Random](cricket-random.md) und [Cricket Hidden](cricket-hidden.md).

## Einstellungen
| Einstellung | Werte | Standard |
|---|---|---|
| Variante | Standard, Cut-Throat, No Score | Standard |
| Legs je Set / Sets je Match | wie X01 | 1 / 1 |
| Spieler | 1–4 (Teams nach F3.2b) | – |

## Ziele und Marks
- Zielfelder: 15, 16, 17, 18, 19, 20 und Bull. Andere Felder und `MISS` zählen nichts (Dart verbraucht).
- Marks je Dart: Single 1, Double 2, Triple 3; Single-Bull (`S25`) 1, Bull (`D25`) 2.
- Ein Ziel ist für einen Spieler **geschlossen** ab 3 Marks. Ein Ziel ist **tot**, wenn alle Spieler es geschlossen haben.

## Punkte
- **Standard**: Marks über 3 auf einem Ziel, das der Spieler geschlossen hat und mindestens ein Gegner noch nicht, bringen
  dem Werfer Zielwert × überzählige Marks (Bull = 25 je Mark). Auf toten Zielen keine Punkte.
- **Cut-Throat**: dieselben überzähligen Marks schreiben die Punkte **jedem Gegner** gut, der das Ziel noch nicht geschlossen hat.
- **No Score**: keine Punkte; nur Schließen zählt.
- Ein Dart, der ein Ziel schließt und darüber hinausgeht (z. B. T20 bei 2 Marks), zählt die Marks bis 3 zum Schließen
  und den Rest als Punkte.

## Sieg (Leg)
- **Standard**: wer alle sieben Ziele geschlossen hat **und** mindestens so viele Punkte wie jeder Gegner, gewinnt sofort
  (mit dem Dart, der die Bedingung erfüllt). Hat er weniger Punkte, wirft er weiter, um zu punkten.
- **Cut-Throat**: alle Ziele geschlossen **und** höchstens so viele Punkte wie jeder Gegner.
- **No Score**: wer zuerst alle Ziele schließt.
- Solo: Leg endet, wenn alle Ziele geschlossen sind (Statistik: Darts bis dahin).
- Kein Bust. Nach dem Sieg-Dart werden weitere Darts des Visits entwertet (wie X01).
- Startfolge, Visit-Abschluss (Darts ziehen oder „Nächster Spieler“), Leg/Set/Match: wie X01.
- Rundenbegrenzung: keine (Vorschlag; optional später 20 Runden mit Punktvergleich).

## Korrektur und Grenzfälle
- Wie X01: Stand wird nach jeder Korrektur aus allen Visits neu berechnet; ändert eine Korrektur einen früheren Leg-Sieg
  bei späteren Darts → historischer Konflikt.
- Reihenfolge innerhalb eines Visits zählt (Schließen vor Punkten).

## Beispiele (Soll-Werte für die Tabellentests)
| # | Variante | Visits | Ergebnis |
|---|---|---|---|
| 1 | Standard, A/B | A: T20, S20, S20 | A 20 geschlossen, 40 Punkte (2 überzählige Marks) |
| 2 | Standard | wie 1, dann B: T20 | 20 tot; B 0 Punkte; weitere 20er zählen für niemanden |
| 3 | Cut-Throat, A/B/C | A: T19, T19 | B und C je 57 Punkte, A 0 |
| 4 | Standard, A/B | A hat alles außer Bull zu, A 0 : B 25 Punkte; A: D25 (Bull 2 Marks, 1 offen) | kein Sieg |
| 5 | Standard | wie 4, A: S25 | Bull geschlossen, Punkte 0 < 25 → **kein Sieg**, A muss punkten |
| 6 | No Score, Solo | T15, T16, T17, T18, T19, T20, D25, S25 (8 Darts) | Leg mit dem 8. Dart (S25 schließt Bull) |
