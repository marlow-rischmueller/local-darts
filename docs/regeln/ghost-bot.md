# Ghost-Bot in X01 (Vorschau, F3.10i2)

Wähle im Spielstart unter „Bot hinzufügen“ den Eintrag „Ghost von …“ für ein aktives Profil. Der Ghost belegt einen Spielerplatz. Das Profil kann gleichzeitig als Mensch gegen den Ghost antreten.

## Auswahl

- Ein Quell-Leg muss vollständig bestätigt sein. Das Profil muss es mit demselben Startwert und denselben Ein- und Ausgangsregeln gewonnen und selbst gespielt haben. Ein Team-Leg mit Darts eines Mitspielers eignet sich daher nicht als Quelle. Auch ein abgeschlossenes Leg aus einer später verlorenen oder abgebrochenen Partie zählt, sofern der Verlauf widerspruchsfrei ist.
- Es zählen die Darts im korrigierten Stand. Fehlwürfe und Bust-Darts zählen mit. Entfernte und entwertete Darts entfallen.
- Das Spiel wählt standardmäßig bis zu fünf Legs. Es sortiert nach steigender Dartzahl und bei Gleichstand nach jüngstem Leg-Abschluss. Bei identischem Zeitpunkt entscheidet die Match-ID aufsteigend, danach die Leg-Nummer absteigend. Die API erlaubt mit `ghost_legs` eine andere positive Höchstzahl. Gibt es kein passendes Leg, wird der Spielstart abgelehnt.

## Ablauf

- Der Ghost spielt im ersten Leg das beste Quell-Leg. Die weiteren Legs verwenden die Auswahl der Reihe nach und beginnen danach wieder beim besten Leg. Die Zählung läuft über Set-Wechsel hinweg.
- Aufnahmen behalten die Segmentreihenfolge und die Grenzen der Quelle, auch bei kurzen oder leeren Aufnahmen. Das aktuelle X01-Spiel wertet jeden Dart. Ein vorzeitiger Bust beendet die Aufnahme, ein Checkout oder gegnerischer Sieg beendet das Leg. Nach dem letzten Quell-Dart ohne Checkout wirft der Ghost bis zum Ende des Legs Fehlwürfe.
- Die Spielerkarte zeigt Match-ID und Leg-Nummer der aktuellen Quelle. Beim Start speichert die Partie die Auswahl und Segmentfolgen in ihrer Konfiguration. Dadurch kann sie dieselben Würfe nach einer Wiederherstellung ohne das Profil und seine früheren Partien abspielen. „Wie zuletzt“ startet eine neue Partie mit einer neuen Auswahl.
