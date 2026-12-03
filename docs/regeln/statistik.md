# Spielerstatistik

Freigegeben durch den Nutzer am 02.12.2026 (E-133).

Die folgenden Formeln für F3.10h1 sind freigegeben. Die Statistik ist über **Übersicht → Profile verwalten → Profil → Statistik** erreichbar.

## Auswahl und Dauer

Es zählen abgeschlossene Partien, in denen die Profil-ID im Startereignis hinterlegt ist. Der dort gespeicherte Spielername ordnet dem Profil seine Würfe zu. Eine spätere Umbenennung ändert die Zuordnung nicht. Ein Gast mit demselben Namen und Bot-Spieler gehen nicht in die Profilwerte ein. Partien gegen Gäste oder Bots zählen für das beteiligte Profil. Die Berechnung verwendet den korrigierten Stand aus dem Ereignisspeicher.

Die Zeitfilter beziehen sich auf das bestätigte Ende der Partie. Bei einer Korrektur, die die Partie wieder öffnet, zählt das Ende nach erneuter Bestätigung. **7 Tage** und **30 Tage** umfassen die jeweils vergangenen 7 × 24 beziehungsweise 30 × 24 Stunden.

| Kennzahl | Berechnung |
| --- | --- |
| Partien und Siege | Je abgeschlossener Partie einmal. Im Teamspiel zählt der Sieg des eigenen Teams, bei Gleichstand gibt es keinen Sieg. |
| Legs und Darts | Alle abgeschlossenen Legs dieser Partien und alle gewerteten Darts des Profils. Mitgezählt werden Fehlwürfe und Bust-Darts. Entfernte und entwertete Darts bleiben außen vor. |
| Spielzeit und Leg-Zeit | Vom Start bis zur endgültigen Bestätigung, bei Legs zwischen den bestätigten Abschlüssen. Zeiten im Pause-Modus werden abgezogen. Summe der aktiven Sekunden und Summe geteilt durch die jeweilige Anzahl. Modi ohne Legs liefern keine Leg-Dauer. |

## X01

| Kennzahl | Berechnung |
| --- | --- |
| 3-Dart-Average | 3 × gewertete Punkte ÷ gewertete Darts. Ein Bust zählt für die ganze Aufnahme mit null Punkten. Vor erfülltem In zählen die Darts mit null Punkten. |
| First 9 | Dieselbe Formel für die ersten drei Aufnahmen des Profils in jedem Leg, wie in F3.3. Eine kürzere Aufnahme liefert ihre tatsächlich geworfenen Darts. |
| Single-Dart-Average 1 / 2 / 3 | Punkte ÷ Darts jeweils am ersten, zweiten und dritten Dartplatz einer Aufnahme. Ein Bust liefert null Punkte an allen belegten Dartplätzen seiner Aufnahme. |
| Average bis Rest 170 | 3 × Punkte ÷ Darts bis einschließlich des Darts, der den Rest erstmals auf höchstens 170 bringt. Eine davor begonnene Bust-Aufnahme zählt vollständig mit null Punkten und erreicht die Schwelle nicht. Im Teamspiel gilt der gemeinsame Rest. |
| Darts je Leg | Darts des Profils ÷ abgeschlossene Legs. Kürzestes und längstes Leg verwenden die Darts des Profils in Legs, die es persönlich ausgecheckt hat. |
| Checkout-Quote | Persönliche Checkouts ÷ gewertete Aufnahmen mit lösbarem Anfangsrest ≤ 170 nach `checkout_hint` für drei Darts und die gewählte Out-Regel, wie in F3.3. |
| Höchstes Checkout und Top 3 Checkout-Doppel | Höchster Anfangsrest einer eigenen erfolgreichen Checkout-Aufnahme. Für die Rangliste zählen die Doppel des letzten Darts bei eigenen Checkouts, einschließlich Doppelbull. |
| 100+ / 140+ / 180 | Anzahl der Aufnahmen mit mindestens 100, mindestens 140 beziehungsweise genau 180 gewerteten Punkten. Eine 180 erhöht alle drei Zähler. |
| Bust-Quote | Bust-Aufnahmen ÷ Aufnahmen mit mindestens einem gewerteten Dart des Profils. |
| Top 10 Felder | Anzahl der gewerteten Feldtreffer, einschließlich der Treffer in Bust-Aufnahmen. Fehlwürfe erscheinen nicht in der Feldrangliste. Bei gleichem Zähler entscheidet der Feldcode, auch bei Checkout-Doppeln. |
| Doppelversuche (Schätzung) | Ein tatsächlich getroffenes Doppel inklusive Doppelbull zählt als Versuch und Treffer. Ein Fehlwurf bei einem geraden Rest von 2 bis 40 oder bei Rest 50 zählt als Versuch. Die geschätzte Quote ist Treffer ÷ Versuche. Das Log enthält keine sichere Zielabsicht. |

Die X01-Averages und Quoten werden aus den summierten Zählern berechnet. Bei leerem Nenner zeigt die Oberfläche einen Strich.

## Andere Modi und Trend

Für die numerischen Einzelwerte der vorhandenen Modusstatistik zeigt die Statistik Summe, arithmetischen Mittelwert und höchsten gemeldeten Wert. Das gilt auch für numerische Kennzahlen pro Zielfeld. Leere Werte werden bei der Aggregation übersprungen.

Je Modus zeigt der Trend chronologisch einen Wert pro Partie am bestätigten Enddatum. Bei X01 ist das der 3-Dart-Average. Andere Modi verwenden die erste vorhandene Kennzahl in der Reihenfolge Average, Marks, Punkte, Bestwert, Erfolgsquote, Ziele, Leben. Falls keine davon vorliegt, gilt die erste numerische Moduskennzahl. Ohne Messwert entfällt der Punkt.

## Trainingsverlauf und Ziele

Im Tab **Verlauf** stehen beendete Trainingspartien je Modus, neueste zuerst, mit bestätigtem Enddatum, Uhrzeit, aktiver Dauer und Hauptergebnis. Die Profil-ID im Startereignis, die Match-ID und die Zeit der endgültigen Bestätigung machen jede Sitzung eindeutig nachvollziehbar. Damit erfüllt bereits die abgeschlossene Partie im Ereignisspeicher die Rolle des Ergebnisdatensatzes. Beispielsweise liefert Bob’s 27 den korrigierten Punktestand des Profils aus der Partiestatistik. Dieselben Ereignisse bestimmen den erneut berechneten Datensatz, wenn eine Korrektur den Stand oder das bestätigte Ende verändert.

| Trainingsmodus | Hauptergebnis | Weitere Zielkennzahl |
| --- | --- | --- |
| Count Up | Punkte je Aufnahme (Average) | |
| Around the Clock | Erreichte Ziele | |
| Bob’s 27, Round the World, Target Training | Punkte | |
| Segmenttraining | Punkte | Trefferquote |
| Highscore | Gesamtpunkte am Ende der Aufnahmeserie | Punkte je Aufnahme (Average) |
| 121 Checkout | Höchstes Checkout | Erfolgsquote |
| Random Checkout, 170er-Finish, Checkout Training | Erfolgsquote | |
| Catch 40 | Punkte | Erfolgsquote |

Pro Profil und Trainingsmodus lässt sich ein Ziel mit Kennzahl, Zielwert und Richtung (≥ oder ≤) setzen, ändern oder löschen. Um ein Ziel vor der ersten Partie zu setzen, wähle den gewünschten Trainingsmodus. Die Zielgrenzen gelten für alle erlaubten Einstellungen des jeweiligen Modus. Quoten werden in Prozent eingegeben. Der Zeitraum filtert sowohl den Verlauf als auch die Messwerte für den Fortschritt. Der letzte Wert stammt aus der jüngsten Partie mit einem Messwert. Der beste Wert ist das Maximum bei ≥ und das Minimum bei ≤. Sobald der beste Wert das Soll erreicht, ist der Balken voll. Andernfalls gilt für den gefüllten Anteil 1 minus Abstand zum Soll geteilt durch den größeren Wert aus dem Betrag des Ziels und 1, begrenzt auf mindestens 0. Ohne Messwert erscheint ein Hinweis.

Beispiel für Bob’s 27. Bei einem Ziel von ≥ 500 und Ergebnissen von 447 und danach 425 zeigt der Verlauf zuletzt 425, als besten Wert 447 und einen Fortschritt von 89,4 %.

## Rechenbeispiel

Anna spielt ein 301-Leg in 35 Sekunden, davon 4 Sekunden Pause. Sie wirft `T20 T20 T20` (180 Punkte, Rest 121), dann `T20 T20` (Bust bei Rest 1, zurück auf 121) und schließlich `T20 T11 D14` (Checkout 121). Das ergibt 31 Sekunden aktive Spiel- und Leg-Zeit, 8 Darts und **112,88** 3-Dart-Average beziehungsweise First 9 (3 × 301 ÷ 8). Der Average bis Rest 170 beträgt **180** (3 × 180 ÷ 3). Die Checkout-Quote beträgt **50 %** (1 ÷ 2) und die Bust-Quote **33,33 %** (1 ÷ 3). Die Aufnahme mit 180 Punkten zählt in allen drei Schwellen. D14 ist das Checkout-Doppel und ergibt in diesem Leg einen geschätzten Doppelversuch mit einem Treffer.

## API

`GET /api/profiles/{id}/stats?mode=all&from=&to=` liefert `totals` für die Auswahl und `modes` mit Summen, Kennzahlen und Trend je Spielmodus. `mode` akzeptiert auch eine Regelversion wie `x01-v1`. Datumswerte `YYYY-MM-DD` umfassen den jeweiligen UTC-Tag. ISO-Zeitpunkte brauchen eine Zeitzone, `from` ist einschließlich und `to` ausschließlich. Leere Grenzen sind offen. Die bisherigen Felder auf oberster Ebene liefern weiterhin die X01-Kurzstatistik.

`training` enthält je ausgewähltem Trainingsmodus `history`, zulässige `goal_metrics`, das optionale `goal` und `progress`. `PATCH /api/profiles/{id}` nimmt unter `prefs.training_goals` Änderungen je Regelversion entgegen, etwa `{"bobs-27-v1":{"metric":"points","target":500,"direction":"gte"}}`. Ein Eintrag mit dem Wert `null` löscht das jeweilige Ziel. Profilpräferenzen und `profile_log` werden zusammen aktualisiert und von Backup und Restore gemeinsam geprüft.
