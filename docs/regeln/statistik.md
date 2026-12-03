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

## Spielstärke (X01-Elo)

Jedes Profil startet mit 1000 Elo-Punkten. Gewertet werden bestätigte, beendete X01-Partien mit mindestens zwei Seiten, deren Spieler alle feste Profile haben. Partien mit Gästen, Bots oder Ghosts sowie Einzeltraining, Abbrüche und Partien mit historischem Konflikt bleiben außen vor. War der Testmodus irgendwann eingeschaltet, bleibt die ganze Partie ausgeschlossen. X01-Partien mit Handicap zählen nach ihrem tatsächlichen Ergebnis.

Die Partien werden nach dem korrigierten Abschlusszeitpunkt aufsteigend verarbeitet. Bei Zeitgleichheit entscheidet die Match-ID. Der Sieger liegt auf Platz 1. Für die übrigen Seiten entscheiden in dieser Reihenfolge mehr gewonnene Sets, mehr gewonnene Legs über die gesamte Partie und ein kleinerer Anteil Restpunkte am jeweiligen Startwert. Bei gleichen Kriterien teilen sich die Seiten den Platz.

Jede Seite wird paarweise mit jeder anderen Seite verglichen. Das Ergebnis A ist 1 bei besserer Platzierung, ½ bei Gleichstand und 0 bei schlechterer Platzierung. Der erwartete Wert E beträgt `1 / (1 + 10^((Elo_Gegner − Elo_eigen) / 400))`. Die Änderung ist K × Durchschnitt aller paarweisen Differenzen (A − E). Alle Paarungen benutzen die Elo-Werte vor der Partie. K beträgt 40 für die ersten zehn gewerteten Partien eines Profils und danach 32. Im Team ist die Spielstärke das arithmetische Mittel seiner Mitglieder. Die mittlere Differenz wird durch die Teamgröße geteilt und mit dem jeweiligen K der Mitglieder multipliziert.

Bei zwei gleich starken neuen Profilen steigt die Spielstärke des Siegers auf 1020 und die des Verlierers sinkt auf 980. Die Anzeige rundet auf ganze Elo-Punkte. Unter zehn gewerteten Partien steht „vorläufig“ beim Wert. Wert, Anzahl und Verlauf gelten über alle gewerteten Partien und bleiben bei der Zeitraumwahl gleich. Eine Korrektur berechnet auch alle nachfolgenden Elo-Werte neu.

## Meilensteine je Profil (F3.12c, E-140)

Unter `/neu` zeigt die Profilseite den Abschnitt **Meilensteine** mit erreichten und nächsten Zielen. Die Werte gelten insgesamt über alle Zeiträume. Es gelten dieselben Auswahlregeln wie bei X01-Elo. Alle Spieler müssen Profile haben, mindestens zwei Seiten spielen gegeneinander. Gewertet werden bestätigte, beendete X01-Partien. Testpartien einschließlich später ausgeschaltetem Testmodus, Gäste, Bots, Ghosts, Einzeltraining, Abbrüche und historische Konflikte sind ausgeschlossen.

| Meilenstein | Wert und Zuordnung |
| --- | --- |
| Erste 100+, erste 140+, erste 180 | Erste eigene abgeschlossene Aufnahme mit mindestens 100, mindestens 140 oder genau 180 gewerteten Punkten. Die Schwellen sind kumulativ. Bust zählt null Punkte. |
| Erstes Finish 100+ | Erste eigene erfolgreiche Checkout-Aufnahme mit mindestens 100 Punkten. |
| Höchstes Finish | Größter gewerteter Punktwert einer eigenen Checkout-Aufnahme. |
| Bestes Leg (501) | Wenigste gewertete Darts in einem gewonnenen X01-Leg mit tatsächlichem Startwert 501. Gilt für Einzel-Seiten, auch gegenüber Teams. Die Anzeige nennt den Startwert 501. |
| 9-Darter (501) | Eigenes gewonnenes 501-Leg mit genau neun gewerteten Darts auf einer Einzel-Seite. |
| Bester Partie-Average | Höchster 3-Dart-Average des Profils aus einer beendeten Partie, auf zwei Nachkommastellen gerundet. Auch null Punkte mit gewerteten Darts ergeben einen gültigen Average. |
| Erste gewonnene Partie | Erster regulärer Partiesieg. Im Team erhalten alle Mitglieder diesen Meilenstein. |
| Erstes gewonnenes Turnier | Erstes abgeschlossenes Turnier mit ausschließlich Profilteilnehmern und gewerteten X01-Partien. Der aktuelle Turniersieger erhält den Meilenstein. Alle Phasen einschließlich Gruppen, Swiss und Double Elimination werden berücksichtigt. |
| 10 / 50 / 100 / 500 Partien | Je Profil zählt jede gewertete, beendete Partie einmal, auch im Team. Die jeweilige Schwelle verweist auf die Partie, mit der sie erreicht wurde. |

Wurf- und Finish-Meilensteine gehören dem werfenden Profil. Ein Team-Leg erzeugt persönliche Aufnahme- und Finish-Werte sowie den gemeinsamen Partiesieg. Für persönliche Einzel-Leg-Rekorde und 9-Darter muss die eigene Seite genau einen Spieler haben. Entfernte und entwertete Darts zählen nicht. Fehlwürfe und Bust-Darts zählen zur Dartzahl und zum Average-Nenner. Ausbullen kann einen Gleichstand in der Turniergruppe auflösen und gehört zur Turnierentscheidung. Es erhöht die Zahl gewerteter Partien nicht.

Jeder erreichte Eintrag enthält Datum, Wert und einen Link zur Partie. Bei Wurfleistungen ist das Datum der Zeitpunkt des letzten gewerteten Darts der Aufnahme. Für Average, Partiesieg und Anzahlschwellen zählt der aktuelle bestätigte Partieabschluss. Beim Turniersieg zählt der letzte Partieabschluss des Turniers. Der Link führt zu dieser Partie. Bei gleichem Bestwert bleibt der frühere Eintrag erhalten. Bei gleichen Zeitpunkten entscheiden Match-ID und Dart-ID. Die Partiezähler werden nach Abschlusszeit und Match-ID geordnet.

Die Ableitung liest den aktuellen Ereignisstand. Eine Korrektur aktualisiert Werte, erste Erfolge, Anzahlschwellen und Turniersiege. Eine wieder geöffnete Partie entfällt bis zum erneuten Abschluss aus dem gespeicherten Bestand. Die Berechnung verwendet einen Arbeitsspeicher-Cache je Ereignisversion und prüft Testmarkierungen bei jeder Abfrage. Das Datenbankschema bleibt gleich.

In der laufenden Partie werden abgeschlossene Aufnahmen und vorläufige Checkouts sofort mit dem gespeicherten Bestand verglichen. Eine Aufnahme ist mit drei gewerteten Darts, einem Stopp, einem Checkout oder ihrer Bestätigung abgeschlossen. Der vorläufige Leg-Rekord zählt die gewerteten Darts bis zum Checkout. Partie-Average, Sieg und Anzahlschwellen entstehen beim bestätigten Partieabschluss. Neue Erfolge und verbesserte Bestwerte erscheinen für 2,5 Sekunden als Einblendung. Eingaben bleiben möglich. Die Punkteansage arbeitet unabhängig weiter. Bei einer Korrektur wird die Einblendung erneut geprüft und ein ungültiger Eintrag entfernt, auch kurz nach dem Wechsel zur Ergebnisseite. Nach Neuladen oder erneutem Öffnen erscheinen bereits vorhandene Leistungen der Partie nicht erneut.

`GET /api/profiles/{id}/milestones` liefert `matches`, `achieved` und `next`. Erreichte Einträge enthalten `key`, `label`, `date`, `match_id`, `value` sowie bei Leg-Rekorden `start_score` und bei Turniersiegen `tournament_id`. `GET /api/matches/{id}/milestones` liefert die aktuelle `revision` und die vorläufigen neuen Erfolge unter `items`. Die laufende Partie ist beim Vergleich aus dem gespeicherten Bestand ausgenommen.

## Handicap-Vorschlag

Für jedes Profil werden aus bis zu zehn jüngsten gewerteten X01-Partien mit eigenen gewerteten Darts die Punkte und Darts summiert. Der 3-Dart-Average ist 3 × Punkte ÷ Darts. Mindestens fünf solche Partien und ein positiver Average sind nötig. Im Team zählt der mittlere Average der Mitglieder. Jedes Mitglied muss ausreichend Daten haben.

Sobald mindestens zwei Spieler oder Teams ausreichend Daten haben, behält die Seite mit dem höchsten Average den gemeinsamen Startwert unverändert. Für alle anderen ist der Vorschlag `gemeinsamer Startwert × eigener Average / höchster Average der Auswahl`, auf den nächsten Zehner gerundet (genau mittig aufgerundet), mindestens 10 und nie über dem gemeinsamen Startwert. Unter einem gemeinsamen Startwert von 10 gibt es keinen Vorschlag. Diese Startwerte sind mit allen X01-Ein- und Ausgangsregeln beendbar. Beispiel bei 501 und Averages 45 und 60: Die Vorschläge lauten 380 und 501. Im Turnier dient der Startwert der ersten X01-Phase als Basis. Übernommene Teilnehmerwerte gelten für alle X01-Phasen. Die Felder ändern sich erst mit „Vorschlag übernehmen“ und bleiben danach bearbeitbar. Spieler oder Teams mit zu wenigen Daten behalten ihren bisherigen Startwert.

## API

`GET /api/profiles/{id}/stats?mode=all&from=&to=` liefert `totals` für die Auswahl und `modes` mit Summen, Kennzahlen und Trend je Spielmodus. `mode` akzeptiert auch eine Regelversion wie `x01-v1`. Datumswerte `YYYY-MM-DD` umfassen den jeweiligen UTC-Tag. ISO-Zeitpunkte brauchen eine Zeitzone, `from` ist einschließlich und `to` ausschließlich. Leere Grenzen sind offen. Die bisherigen Felder auf oberster Ebene liefern weiterhin die X01-Kurzstatistik.

`training` enthält je ausgewähltem Trainingsmodus `history`, zulässige `goal_metrics`, das optionale `goal` und `progress`. `PATCH /api/profiles/{id}` nimmt unter `prefs.training_goals` Änderungen je Regelversion entgegen, etwa `{"bobs-27-v1":{"metric":"points","target":500,"direction":"gte"}}`. Ein Eintrag mit dem Wert `null` löscht das jeweilige Ziel. Profilpräferenzen und `profile_log` werden zusammen aktualisiert und von Backup und Restore gemeinsam geprüft.

`elo` enthält für X01 den gerundeten Wert, die Anzahl gewerteter Partien und den Status „vorläufig“. Im Profil kommen die Verlaufspunkte dazu. Vergleich und Head-to-Head liefern `elo` je Profil. `GET /api/stats/handicap-averages?profiles=id1,id2` liefert die 3-Dart-Averages der Profile mit ausreichend Daten für den Handicap-Vorschlag.
