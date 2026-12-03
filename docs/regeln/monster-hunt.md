# Monster Hunt (Vorschlag, F3.10i1)

Regelversion `monster-hunt-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Monster Hunt“.

## Ablauf

- 1 bis 4 Einzelspieler starten bei 0 Punkten. Es gibt 5, 8 oder 10 Runden, voreingestellt sind 8. Teams und Bots sind ausgeschlossen. Jeder Spieler hat pro Runde eine Aufnahme mit bis zu drei Darts. Nach der Bestätigung ist der nächste Spieler an der Reihe.
- Je Aufnahme stehen drei Monster in einer festen Folge bereit. Auf dem Board erscheint immer das erste noch lebende Monster. Alle Spieler beginnen dieselbe Runde mit derselben Gegnerfolge und denselben Positionen. Regelversion, Match-ID und Rundennummer bestimmen die Folge beim Replay erneut.

## Treffer und Punkte

| Monster | Radius in mm | Leben | Punkte |
|---|---:|---:|---:|
| Blob | 26 | 2 | 50 |
| Kobold | 22 | 2 | 75 |
| Fledermaus | 19 | 1 | 120 |
| König | 21 | 3 | 150 |

| Schwierigkeit | Radiusfaktor | Kopfradius als Anteil | Gewichtete Auswahl |
|---|---:|---:|---|
| Leicht | 1,3 | 45 % | 2× Blob, Kobold, Fledermaus |
| Mittel (Standard) | 1,0 | 35 % | Blob, 2× Kobold, Fledermaus, König |
| Schwer | 0,8 | 30 % | Kobold, 2× Fledermaus, König |

- Die Schwierigkeit gewichtet die Auswahl je Monster. Die Fledermaus dreht sich nach jedem Wurf, den sie überlebt, um 28° im Uhrzeigersinn um das Bull.
- Der Abstand zur Monstermitte entscheidet. Bis einschließlich Kopfradius ist es ein Kopftreffer. Er besiegt das Monster sofort und bringt den 1,5-fachen aktuellen Wert. Bis einschließlich Außenradius kostet der Treffer ein Leben. Das letzte verlorene Leben bringt den aktuellen Wert und das nächste Monster erscheint.
- Ein Fehlwurf bringt 0 Punkte, vergrößert den Radius um 20 % und senkt den Wert um 20 % auf mindestens 10 Punkte. Neue Werte und Kopftreffer werden auf das nächste Vielfache von 5 gerundet, bei genau halber Distanz zum geraden Vielfachen (etwa 112,5 auf 110).
- Der Dart zählt an seiner gespeicherten Position, bei einer Korrektur an der korrigierten Position. Fehlt diese, zählt die Feldmitte. Beim Single ist das die Mitte des äußeren Single-Rings (134,7 mm vom Bull), Triple und Double liegen bei 103,4 bzw. 166 mm. Doppelbull liegt bei (0, 0), Outer Bull bei (0, 11,125 mm). Ein MISS ohne Position ist immer ein Fehlwurf. Ein MISS mit Position kann ein über den Doppelring hinaus gewachsenes Monster treffen.

## Spielende und Korrektur

- Die letzte Runde verdoppelt alle erzielten Punkte. Eine leer bestätigte Aufnahme bringt 0 Punkte. Nach der letzten Bestätigung gewinnt die höchste Summe, bei gleicher Höchstsumme der erste dieser Spieler in Wurfreihenfolge.
- Eine Korrektur berechnet aus dem korrigierten Dart die Folgen für alle späteren Darts derselben Aufnahme neu. Aufnahmen und Darts behalten Zuordnung und Reihenfolge. Eine Feldänderung nach Spielende öffnet die Schlussaufnahme zur erneuten Bestätigung. Bei einer reinen Positionskorrektur bleibt die Bestätigung gültig, auch wenn sich der Sieger ändert.

## Beispiel

A und B spielen fünf Runden mit Match-ID `arcade-hunt` auf Mittel. In Runde 1 steht die erste Fledermaus bei ungefähr (−24,239; −83,770) mm. Dort bringt A ein Dart 180 Punkte. B sieht zu Beginn seiner Aufnahme dieselbe Fledermaus. Bis zum Finale bestätigen beide die übrigen Aufnahmen leer. In Runde 5 trifft A die Mitte aller drei Monster. Der Kobold bei (80,349; 9,688) mm bringt 220 Punkte, der König 450 und der Blob 150. B wirft einen MISS und bestätigt. A gewinnt mit 1000:0.

## Herkunft

Spielidee nach `dartscore`, Stand `9598b54e15d5e90cc4135975a8bedad6d8977c8f`. Gelesen wurden `backend/src/dartscore/game/arcade.py`, `backend/tests/test_arcade.py` und `docs/PRD.md`. Die geprüfte Referenz steht unter der MIT-Lizenz, Copyright © 2026 Alexander Bartholomäi. Die Spielidee darf übernommen werden. Wertung, Tests und SVG-Grafiken sind eigenständig umgesetzt (ADR-0002/ADR-0005).
