# Fruit Samurai (Vorschlag, F3.10i1)

Regelversion `fruit-samurai-v1`. Freigegeben durch den Nutzer am 02.12.2026 (E-133); der Modus erscheint als „Fruit Samurai“.

## Ablauf und Schnitt

- 1 bis 4 Einzelspieler starten bei 0 Punkten. Es gibt 5, 8 oder 10 Runden, voreingestellt sind 5. Teams und Bots sind ausgeschlossen. Jeder Spieler beginnt seine Aufnahme mit einer ganzen Frucht und hat bis zu drei Darts. Die Runden wechseln zwischen Orange, Kiwi, Drachenfrucht und Limette. In der letzten Runde liegt eine Wassermelone auf dem Board.
- Die Frucht ist ein regelmäßiges 120-Eck mit Außenradius 170 mm und Mittelpunkt im Bull. Ein Dart in der verbliebenen Frucht zieht eine Schnittlinie senkrecht zur Verbindung zwischen Dart und Bull. Das Stück auf der Dartseite fällt ab. Das SVG zeigt die verbleibende Fläche und markiert die bisherigen Stücke der Aufnahme.
- Eine ganze Frucht ist 1000 Punkte wert. Jeder Schnitt bringt den Zuwachs des bereits entfernten Flächenanteils, auf ganze Punkte gerundet. Die Summe einer vollständig zerlegten Frucht ist damit genau 1000 Punkte bzw. 2000 im Finale. Ein sehr kleiner echter Schnitt kann 0 Punkte bringen. Außerhalb der Frucht, auf einer Linie ohne abtrennbare Fläche oder ab 170 mm Abstand zum Bull zählt der Dart als Luftschnitt.
- Bis einschließlich 6,35 mm Abstand zum Bull fällt der gesamte Rest ab. Die Aufnahme sperrt sofort und wartet wie eine volle Aufnahme auf Bestätigung.
- Bei vorhandener Position zählt diese, nach einer Korrektur die korrigierte Position. Ohne Position zählt die Feldmitte. Für Single gilt der äußere Single-Ring in 134,7 mm Entfernung, für Triple 103,4 mm und für Double 166 mm. Doppelbull zählt bei (0, 0), Outer Bull bei (0, 11,125 mm). Ein MISS ohne Position zählt als Luftschnitt.

## Spielende und Korrektur

- Die letzte Runde zählt doppelt. Eine leer bestätigte Aufnahme bringt 0 Punkte. Nach der letzten Bestätigung gewinnt die höchste Summe, bei gleicher Höchstsumme der erste dieser Spieler in Wurfreihenfolge.
- Korrekturen berechnen die Schnittfolge derselben Aufnahme aus den gespeicherten Darts neu. Ein nachträgliches Bull entwertet die folgenden Darts der Aufnahme. Wird das Bull wieder zu einem gewöhnlichen Schnitt oder Luftschnitt korrigiert, werden diese Darts erneut gewertet. Darts und Aufnahmen behalten Zuordnung und Reihenfolge.
- Eine Feldänderung nach Spielende öffnet die Schlussaufnahme zur erneuten Bestätigung. Bei einer reinen Positionskorrektur bleibt die Bestätigung gültig, auch wenn sich der Sieger ändert. Replays bauen die Fruchtflächen aus der Rundennummer und der gespeicherten Wurffolge auf.

## Beispiel

In Runde 1 schneidet A bei (0; 85) mm ein Stück der Orange für 195 Punkte ab. Ein Dart bei (0; 100) mm trifft auf der gleichen Seite nur noch Luft. Ein manuell eingegebenes Doppelbull schneidet den Rest für 805 Punkte ab. A bestätigt die Aufnahme mit 1000 Punkten. B erhält in derselben Runde eine frische Orange. In Runde 5 bringt ein Doppelbull auf die volle Wassermelone 2000 Punkte.

## Herkunft

Spielidee nach `dartscore`, Stand `9598b54e15d5e90cc4135975a8bedad6d8977c8f`. Gelesen wurden `backend/src/dartscore/game/arcade.py`, `backend/tests/test_arcade.py` und `docs/PRD.md`. Die geprüfte Referenz steht unter der MIT-Lizenz, Copyright © 2026 Alexander Bartholomäi. Die Spielidee darf übernommen werden. Wertung, Tests und SVG-Grafiken sind eigenständig umgesetzt (ADR-0002/ADR-0005).
