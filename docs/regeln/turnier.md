# Lokales Turnier

Regelblatt vom 02.12.2026 (E-133), fortgeschrieben für den Turnier-Baukasten mit Swiss und Double Elimination (E-129, E-132, E-139 und E-140).

Öffne **Turnier → Neues Turnier** in der neuen Oberfläche unter `/neu`. Wähle 3 bis 16 Profile oder Gäste
mit eindeutigen Anzeigenamen. Die Turnieraufstellung übernimmt die Namen und Profile beim Anlegen.

## Setzliste und Phasen

- **Wie eingegeben** übernimmt die Teilnehmerreihenfolge. **Zufällig** mischt sie anhand eines gespeicherten
  Seeds. Dieselbe Eingabereihenfolge und derselbe Seed ergeben dieselbe Setzliste. Der Seed steht in den
  Regeln zur Setzliste des angelegten Turniers.
- **Profil-Average** sortiert absteigend nach dem 3-Dart-Average aus abgeschlossenen X01-Partien des Profils.
  Gäste und Profile ohne Average folgen danach. Bei gleichem oder fehlendem Average gilt die Eingabereihenfolge.
- Du kannst Gruppen- und Swiss-Phasen einrichten. K.-o. oder Double Elimination sind als letzte Phase möglich.
  Je Phase wählst du X01, Gotcha oder Elimination, die Modusoptionen und ein ungerades **Best of**. Bei X01
  zählen die Legs innerhalb einer Partie. Bei Gotcha und Elimination zählen die Siege in einzelnen Partien.
- In X01 kannst du den Startwert je Phase und optional einen abweichenden Startwert je Teilnehmer festlegen.
  Für jede Runde eines K.-o.-, Winner- oder Loser-Brackets sowie für das Grand Final kannst du ein eigenes
  Best of festlegen. Ohne Rundenvorgabe gilt das Best of der Phase.

## Anwurf

- **Gesetzter beginnt** gibt dem Teilnehmer mit dem kleineren Setzplatz der Turnieraufstellung den Anwurf.
- **Ausbullen** öffnet vor der ersten Partie einer Paarung das Ausbullen nach Treffer, Abstand oder mit Kamera.
  Der Sieger beginnt. Ausbullen um den Anwurf zählt weder als Partie noch als Entscheidung bei Gruppengleichstand.
- **Zufall** bestimmt den Anwurf aus Turnier-ID und Paarungsnummer. Der erste Bytewert des SHA-256-Hashes
  der Zeichenfolge `Turnier-ID:Paarungsnummer` wählt bei geradem Wert den ersten und bei ungeradem
  Wert den zweiten Spieler der angezeigten Paarung.
- In X01 wechselt der Anwurf nach jedem Leg. In einer Partienserie wechselt er nach jeder gewerteten
  Partie. Bei einem Abbruch hat der nächste Versuch denselben Anwurf. Ältere Turnierphasen ohne
  gespeicherte Anwurfregel behalten die ursprüngliche Reihenfolge.

## Eigene Vorlagen

Unter **Neues Turnier → Eigene Vorlagen** kannst du den Aufbau unter einem Namen speichern, laden,
umbenennen und löschen. Eine Vorlage enthält die Phasen mit Spielregeln, Gruppen- und Swiss-Einstellungen,
K.-o.- und Double-Elimination-Einstellungen, Anwurf und Setzlistenart. Die Empfehlungen werden aus der aktuellen Teilnehmerzahl
berechnet. Die aktuelle Teilnehmerliste mit ihren Handicaps bleibt beim Laden erhalten. Vorlagen sind
Teil der Datenbanksicherung.

## Gruppen und K.-o.

- Gib die Gruppenanzahl oder die maximale Gruppengröße vor. Bei einer Größenvorgabe wird die Teilnehmerzahl
  durch die Größe geteilt und aufgerundet. Jede Gruppe hat mindestens zwei Spieler. Die Gruppen unterscheiden
  sich um höchstens einen Spieler.
- Empfohlen sind höchstens vier Spieler je Gruppe. Die Empfehlung für Weiterkommende je Gruppe minimiert
  die Zahl der K.-o.-Freilose, bei gleicher Zahl wird der Wert näher an zwei bevorzugt. Mindestens zwei Spieler
  sollen insgesamt weiterkommen. Beide Empfehlungen werden aus der Teilnehmerzahl der Phase berechnet und
  können überschrieben werden.
- Neue Turniere verteilen die Setzliste in einer Schlange. Bei drei Gruppen gehen die ersten sechs Plätze
  an die Gruppen 1, 2, 3, 3, 2, 1. Ältere Turniere behalten ihre reihum erzeugten Paarungen.
- In jeder Gruppe spielt jeder einmal gegen jeden. Die Tabelle wertet zuerst Siege, dann Legdifferenz
  (bei einer Partienserie die Partiedifferenz) und danach die Siege in den Begegnungen unter den noch
  Gleichplatzierten. Die Tabelle zeigt das entscheidende Kriterium bei gleicher Siegzahl.
- Bleibt ein Gleichstand, öffne **Ausbullen starten**. Die Rangfolge aus dem Ausbullen bestimmt die Plätze
  der Gleichplatzierten. Die Gruppenpartien bleiben unverändert in der Wertung.
- Du legst fest, wie viele Teilnehmer pro Gruppe weiterkommen. Die nächste Phase erhält erst alle
  Gruppenersten, dann alle Gruppenzweiten und so weiter, jeweils in Gruppenreihenfolge. Die ersten
  zwei Setzplätze können erst im Finale aufeinander treffen, die ersten vier frühestens im Halbfinale.
  Der Baum wird auf die nächste Zweierpotenz aufgefüllt. Die besten Setzplätze erhalten zuerst ein
  Freilos. Der Sieger des Finales ist Turniersieger. Endet das Turnier mit
  mehreren Gruppen, zeigen die Tabellen die jeweiligen Gruppensieger.
- Das optionale Spiel um Platz 3 findet nach dem Finale zwischen den beiden Halbfinalverlierern statt.
  Es gilt das Best of der Phase. Gibt es nur einen Halbfinalverlierer, erhält er Platz 3 direkt.
- Die Abschlusstabelle reiht nach erreichter Phase und in K.-o.-Phasen nach erreichter Runde.
  Wer in derselben Runde ausscheidet, teilt sich den Platz, sofern das Spiel um Platz 3 ihn nicht entscheidet.
  In Gruppen zählen die Gruppenränge. Die Tabelle zählt gewonnene Paarungen und tatsächlich gewonnene X01-Legs
  aus beendeten Partien. Der X01-3-Dart-Average ist dreimal die Summe der Punkte geteilt durch die Summe der
  gewerteten Darts aus diesen Partien. Ohne solche Darts bleibt der Average leer.

## Swiss

- Die Bilanz zählt Siege und Niederlagen einer Phase. Mit der eingestellten Zahl Siege kommst du weiter.
  Mit der eingestellten Zahl Niederlagen scheidest du aus. Beide Schwellen erlauben 1 bis 16.
  Standard ist jeweils ⌈log₂ der Teilnehmerzahl⌉ − 1, mindestens 1. Bei 16 Teilnehmern sind es 3.
- Runde 1 paart benachbarte Plätze der Setzliste oder lost die Reihenfolge mit einem gespeicherten
  Swiss-Seed aus. Der Seed steht unter **Swiss-Regeln**. Die Zufallsreihenfolge sortiert die Plätze nach
  dem SHA-256-Wert von `Seed:Setzplatz`. Danach werden die Bilanzen jeweils nach Ende einer ganzen Runde
  neu gruppiert. Best of ist standardmäßig 1 und lässt sich je Bilanz ändern. Treffen unterschiedliche
  Bilanzen aufeinander, gilt das höhere Best of.
- In jeder ungeraden Bilanzgruppe bekommt der niedrigste Setzplatz (die größte Platznummer) ohne
  bisheriges Freilos einen Sieg. Hatten alle bereits eines, erhält der niedrigste Setzplatz das Freilos.
- Für die verbleibenden Spieler wählt die Auslosung über alle Gruppen die Runde mit den wenigsten
  Wiederholungen, dann den wenigsten Paarungen mit ungleicher Bilanz. Danach zählt der kleinste
  Gesamtunterschied in Siegen und Niederlagen. Bei unvermeidbaren Wiederholungen bevorzugt sie in
  Summe ältere Begegnungen. Bleibt die Wahl gleichwertig, entscheidet die Reihenfolge nach Siegen,
  Niederlagen und Setzplatz. Die Spielübersicht nennt Ausweich- und Wiederholungspaarungen.
- Weiterkommende werden nach mehr Siegen, weniger Niederlagen, höherer Buchholz-Zahl und besserem
  Setzplatz gereiht. Buchholz addiert die Swiss-Siege der Gegner aus gewerteten Paarungen, wobei
  mehrfache Begegnungen mehrfach zählen. Ein Freilos hat keinen Gegner. Endet das Turnier mit Swiss,
  gewinnt der erste Weiterkommende. Die Abschlusstabelle zählt auch Swiss-Freilose als Siege.
- Die Anzahl der Weiterkommenden steht erst nach der Phase fest. Nachfolgende Gruppen reduzieren
  bei Bedarf die Gruppenanzahl und die Zahl der Weiterkommenden pro Gruppe. Bei einer Größenvorgabe
  für neue Turniere nach Swiss beträgt das zulässige Maximum mindestens drei. Bei einer Obergrenze
  von zwei ließe sich eine ungerade Teilnehmerzahl nicht in Gruppen mit je mindestens zwei
  Spielern aufteilen. Bei null oder einem Weiterkommenden endet eine folgende Gruppen-, K.-o.- oder
  Double-Elimination-Phase ohne Partie. Die automatischen
  Swiss-Schwellen einer Folgephase richten sich nach ihrer tatsächlichen Teilnehmerzahl.

## Double Elimination

- Double Elimination ist als letzte Phase für 3 bis 16 Teilnehmer vorgesehen. Setzung und Freilose des
  Winner Brackets folgen den K.-o.-Regeln. Der unterlegene Spieler einer gewerteten Partie oder Serie
  wechselt nach der ersten Niederlage ins Loser Bracket.
- Im Loser Bracket treffen zunächst die Verlierer aus benachbarten Paarungen der ersten Winner-Runde
  aufeinander. Danach wechseln sich Runden unter den verbliebenen Spielern und Runden mit neu
  hinzugekommenen Verlierern aus dem Winner Bracket ab. Rücken mehrere Spieler aus derselben
  Winner-Runde nach, tauschen benachbarte Absteiger ihre Zweige, um frühe Wiederholungen zu vermeiden.
  Ein leerer Platz lässt den Gegner per Freilos weiterkommen. Eine zweite Niederlage beendet die Teilnahme.
- Die Sieger der beiden Bäume spielen das Grand Final. Eine Partie oder Serie entscheidet ohne Reset.
  Der Sieger erhält Platz 1, der Verlierer Platz 2, auch wenn dieser erst dort seine erste Niederlage
  erleidet. Die übrigen Plätze folgen absteigend der Ausscheiderunde im Loser Bracket. Wer in
  derselben Runde ausscheidet, teilt sich den Platz.
- Erreichen infolge einer Swiss-Phase nur zwei Spieler Double Elimination, entscheidet im Winner Bracket ihre erste Begegnung über
  die Zuordnung für das Grand Final. Der Sieger vertritt das Winner Bracket, der Verlierer das Loser Bracket.

## Aufgabe und Nichtantritt

- Im Baukasten-Turnier ist **Aufgabe oder Nichtantritt eintragen** vor der ersten oder zwischen zwei Partien verfügbar.
  Der Eintrag gilt für das restliche Turnier und wird dauerhaft ans Journal angehängt. Abgeschlossene Paarungen
  und bereits kampflos entschiedene Paarungen bleiben gewertet. Ist eine Partienserie (Best of mehrerer Partien) schon begonnen, aber noch
  nicht entschieden, ersetzt die kampflose Wertung den bisherigen Serienstand.
- Eine offene Paarung mit einem verbleibenden Gegner zählt kampflos als Sieg mit der nötigen Anzahl Legs
  oder Partien zu null. Sind beide Spieler bereits ausgeschieden, ergibt die Paarung 0:0 ohne Sieger.
  Kampflos gewonnene Paarungen zählen zu den Siegen, die Wertung erzeugt keine Legs oder Darts für die Statistik.
- In Gruppen stehen Teilnehmer mit Aufgabe hinter den verbliebenen Spielern. Sind mehr Plätze für die nächste
  Phase vorgesehen als Spieler verbleiben, bleiben die entsprechenden Startplätze mit Aufgabe im Plan.
  Im K.-o. kann sich ein Spieler auch durch einen leeren Platz aus einer Paarung ohne Sieger qualifizieren.
  In der Abschlusstabelle stehen Teilnehmer mit Aufgabe gemeinsam am Ende.
- In Swiss bleibt die ausgeloste Runde bestehen. Eine offene Paarung wird kampflos gewertet. Teilnehmer
  mit Aufgabe werden in späteren Runden ausgelassen und verlieren einen etwaigen Platz in der Folgephase.
- Bei Double Elimination endet die Teilnahme mit der Aufgabe oder dem Nichtantritt. Ist eine Paarung im
  Winner Bracket dadurch entschieden, wechselt der ausgeschiedene Spieler nicht ins Loser Bracket.

## Fortsetzen, korrigieren und abbrechen

- **Nächstes Spiel** startet die erste spielbereite Paarung. **Partie fortsetzen** führt nach einer Unterbrechung
  zur gespeicherten Partie. Über den Link auf der Ergebnisseite gelangst du zur Turnierübersicht.
- Bei einem Baukasten-Turnier steht ein Ergebnis für die Wertung fest, sobald die nächste Turnierpartie
  startet oder eine Aufgabe eingetragen wird. Bis dahin kann die zulässige Korrektur das Ergebnis oder
  die nächste Paarung ändern.
- Eine abgebrochene Partie hat keinen Sieger. Starte die Paarung erneut. Frühere Versuche bleiben im
  Spielverlauf erhalten. **Turnier abbrechen** beendet die Turnierwertung und behält den Spielplan und
  alle Partien. Eine laufende Partie kann separat fortgesetzt werden.
- Die bisherige Oberfläche öffnet und setzt ältere K.-o.-Turniere wie gewohnt fort. Bei diesen Turnieren
  wird ein weitergekommener Spieler beim Start seiner Folgepartie festgeschrieben. Baukasten-Turniere
  öffnen sich über einen Link in der neuen Oberfläche.

## Beispiel

Anna, Ben und Cem spielen in einer Gruppe jeder gegen jeden. Die beiden Erstplatzierten ziehen in die
K.-o.-Phase ein. Steht die Tabelle nach den Gruppenspielen noch gleich, entscheidet das Ausbullen.
Im Finale mit Best of 3 Legs gewinnt, wer zuerst zwei Legs gewinnt.
