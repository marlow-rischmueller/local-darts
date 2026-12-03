# Ghost-Bot in X01 (F3.10i2)

Freigegeben durch den Nutzer am 02.12.2026 (E-133).

Wähle im Spielstart unter „Bot hinzufügen“ den Eintrag „Ghost von …“ für ein aktives Profil. Der Ghost belegt einen Spielerplatz. Das Profil kann gleichzeitig als Mensch gegen den Ghost antreten.

## Auswahl

- Die Suche prüft höchstens die 200 zuletzt angelegten Partien des Profils, die beendet oder abgebrochen wurden. Partien mit Teams sind auch bei Ein-Spieler-Teams ausgeschlossen. Das Profil muss das Quell-Leg mit demselben Startwert und denselben Ein- und Ausgangsregeln vollständig und widerspruchsfrei gewonnen haben.
- Je Quell-Leg sind höchstens 60 Darts und 60 Aufnahmen zulässig. Es gilt der korrigierte Stand. Fehlwürfe und Bust-Darts zählen mit. Entfernte und entwertete Darts entfallen.
- Ghost ist nur bis Startwert 3600 verfügbar.
- Das Spiel wählt bis zu fünf Legs. Es sortiert nach steigender Dartzahl und bei Gleichstand nach jüngstem Leg-Abschluss. Bei identischem Zeitpunkt entscheidet die Match-ID aufsteigend, danach die Leg-Nummer absteigend. Über die API kann `ghost_legs` auf 1 bis 5 gesetzt werden. Gibt es kein passendes Leg, wird der Spielstart abgelehnt.

## Ablauf

- Der Ghost spielt im ersten Leg das beste Quell-Leg. Die weiteren Legs verwenden die Auswahl der Reihe nach und beginnen danach wieder beim besten Leg. Die Zählung läuft über Set-Wechsel hinweg.
- Aufnahmen behalten die Segmentreihenfolge und die Grenzen der Quelle, auch bei kurzen oder leeren Aufnahmen. Das aktuelle X01-Spiel wertet jeden Dart. Ein vorzeitiger Bust beendet die Aufnahme, ein Checkout oder gegnerischer Sieg beendet das Leg. Nach dem letzten Quell-Dart ohne Checkout wirft der Ghost bis zum Ende des Legs Fehlwürfe.
- Die Spielerkarte zeigt Match-ID und Leg-Nummer der aktuellen Quelle. Beim Start speichert die Partie die Auswahl und Segmentfolgen in ihrer Konfiguration. Dadurch kann sie dieselben Würfe nach einer Wiederherstellung ohne das Profil und seine früheren Partien abspielen. „Wie zuletzt“ startet eine neue Partie mit einer neuen Auswahl.
