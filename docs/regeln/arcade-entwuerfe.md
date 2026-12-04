# Neue Arcade-Spiele – prototypische Regelblätter (MODE-008, KANN)

Stand 03.12.2026. **Entwurf; alle fünf am 04.12. zur Umsetzung freigegeben (E-142).** Abnahme laut Anforderung MODE-008: prototypische Regelblätter mit Boardzuordnung und
Endbedingung (E-140). Ob und welche Spiele als Modus umgesetzt werden, entscheidet der Nutzer. Alle Entwürfe sind eigenständig formuliert
(keine Fremdregeln übernommen) und kommen ohne Zufall im Spielverlauf aus, oder der Zufall ist aus Match-ID und Regelversion reproduzierbar
(Replay, Korrektur).

Gemeinsam für alle Entwürfe:
- 1 bis 4 Einzelspieler (Arcade-Grenze wie Fruit Samurai/Monster Hunt), keine Teams und keine Bots im ersten Schritt.
- Eine Aufnahme hat bis zu drei Darts und endet mit der Bestätigung. Danach ist der nächste Spieler an der Reihe.
- Gewertet wird das erkannte bzw. korrigierte Feld (Segment und Ring). MISS zählt immer als Fehlwurf.
- Eine Korrektur rechnet die Aufnahme und alle Folgen neu. Eine Feldänderung nach Spielende öffnet die Schlussaufnahme zur erneuten
  Bestätigung (wie bei den bestehenden Modi).
- Gleichstand am Ende: Wer den Wert zuerst erreicht hat, gewinnt; sonst der erste in Wurfreihenfolge.

## 1. Schiffe versenken

- **Boardzuordnung:** Jeder Spieler hat eine eigene, verdeckte Flotte auf den 20 Segmenten. Ein Schiff belegt nebeneinanderliegende
  Segmente in Board-Reihenfolge (20-1-18-4-…): Schlachtschiff 4, Kreuzer 3, Zerstörer 2 Segmente; zusammen 9 von 20 Segmenten.
  Die Flotten werden aus Match-ID und Spieler reproduzierbar platziert und überlappen nicht.
- **Ablauf:** Man wirft auf die Flotte des **nächsten** Spielers (bei einem Spieler: auf die eigene, als Solo-Suchspiel).
  Single trifft ein Segment, Double trifft das Segment und deckt die beiden Nachbarn auf, Triple versenkt sofort das ganze Schiff dieses
  Segments. Bull deckt ein zufälliges, noch verdecktes Schiffssegment auf (reproduzierbar). Bereits getroffene Segmente zählen nicht erneut.
- **Anzeige:** Board mit aufgedeckten Treffern (rot) und Wasser (blau) je Zielflotte.
- **Schwierigkeit (Nutzer 04.12., E-142):** Das oben Beschriebene ist **Einfach**.
  - **Schwer:** Jedes Schiff liegt in **einem** Segment; seine Teile liegen auf den Ringen dieses Segments (inneres Single, Triple, äußeres
    Single, Double). Schlachtschiff 4 Teile (alle vier Ringe), Kreuzer 3, Zerstörer 2; Flotte: 1 Schlachtschiff, 2 Kreuzer, 2 Zerstörer auf
    5 verschiedenen Segmenten. Welche Ringe belegt sind, wird reproduzierbar festgelegt. Jedes Teil muss einzeln getroffen werden; Triple
    versenkt nicht sofort. Treffer auf ein Schiffssegment in einem freien Ring meldet „Schiff gesichtet“ (Segment wird markiert). Bull deckt
    ein verdecktes Teil auf.
  - **Experte:** Wie Schwer, aber ohne „Schiff gesichtet“ und ohne Bull-Hilfe (nur Treffer oder Wasser je Feld).
- **Ende:** Sobald eine Flotte komplett versenkt ist, gewinnt der Spieler, der sie versenkt hat. Solo: Anzahl Darts bis alles versenkt.
  Höchstens 20 Runden; danach gewinnt, wer die meisten Schiffssegmente getroffen hat.

## 2. Dart-Bingo

- **Boardzuordnung:** Bingokarte 3 × 3 mit neun Feldern aus dem Board, z. B. `T20`, `D16`, `S5`, `Bull`. Alle Spieler haben dieselbe Karte,
  aus Match-ID reproduzierbar erzeugt. Jede Zeile enthält ein Triple, ein Double und ein Single bzw. Bull (Schwierigkeit ausgewogen).
- **Ablauf:** Ein Treffer auf ein Kartenfeld markiert es für den Werfer. Outer Bull zählt für „Bull“; Double-Bull markiert „Bull“ und ist
  zusätzlich ein Joker für ein beliebiges Feld derselben Zeile.
- **Ende:** Wer zuerst eine Reihe (waagrecht, senkrecht oder diagonal) voll hat, gewinnt. Variante „Volle Karte“: alle neun Felder.
  Höchstens 15 Runden; danach gewinnt, wer die meisten Felder markiert hat.

## 3. Dart-Golf

- **Boardzuordnung:** 9 oder 18 Bahnen. Bahn n hat das Ziel Segment n (Bahnen 1–18; bei 9 Bahnen 1–9).
- **Ablauf:** Je Bahn wirft jeder Spieler bis zu drei Darts auf das Ziel und kann nach jedem Dart „einlochen“ (Aufnahme bestätigen).
  Gewertet wird der **letzte** geworfene Dart: Double = 1 Schlag (Eagle), Triple = 2, inneres Single = 3, äußeres Single = 4, daneben = 5.
  Wer weniger Darts nutzt, riskiert weniger, kann aber nicht mehr verbessern.
- **Hinweis Nutzer (04.12.):** Erst so umsetzen und testen; wirkt noch wenig nach Golf → nach dem Test ggf. golfnähere Variante.
- **Ende:** Nach der letzten Bahn gewinnt die **niedrigste** Summe. Gleichstand: Stechen auf Bull (Outer Bull 2, Double-Bull 1, sonst 3),
  höchstens drei Stechrunden; danach gewinnt der Erste der Gleichplatzierten in Wurfreihenfolge (umgesetzt in `golf.md`).

## 4. Schatzsuche

- **Boardzuordnung:** Ein Schatz liegt verdeckt auf einem Feld (Segment und Ring, ohne Bull), aus Match-ID und Runde reproduzierbar.
- **Ablauf:** Nach jedem Dart gibt das Spiel einen Hinweis: „heiß“ (gleiches oder benachbartes Segment), „warm“ (zwei bis drei Segmente
  entfernt) oder „kalt“; dazu „richtiger Ring“ oder „falscher Ring“. Ein Treffer auf Segment und Ring hebt den Schatz.
- **Punkte:** Schatz mit Dart 1 einer Aufnahme 30, Dart 2 20, Dart 3 10 Punkte. Danach wird ein neuer Schatz versteckt (für alle gleich).
- **Ende:** Nach 10 Runden gewinnt die höchste Summe. Solo: so viele Schätze wie möglich in 10 Runden.

## 5. Weltraum-Abwehr

- **Boardzuordnung:** Angreifer starten im Double-Ring auf festen Segmenten und rücken je Runde einen Ring nach innen vor
  (Double → äußeres Single → Triple → inneres Single → Bull). Startsegmente und Reihenfolge sind aus Match-ID reproduzierbar.
- **Ablauf:** Ein Angreifer wird zerstört, wenn sein aktuelles Feld (Segment und Ring) getroffen wird. Ein Triple auf seinem Segment
  zerstört ihn unabhängig vom Ring. Jede Runde kommen neue Angreifer dazu (Runde 1: 2, danach je +1, höchstens 6 gleichzeitig).
  Alle Spieler verteidigen gemeinsam (kooperativ); Punkte je zerstörtem Angreifer: 10 × Ring-Stufe (Double 1 … inneres Single 4).
- **Ende:** Erreicht ein Angreifer das Bull, verliert die Mannschaft ein Leben (Start 3 Leben). Bei 0 Leben oder nach 15 Runden endet
  das Spiel. Ergebnis: Gesamtpunkte und erreichte Runde; Bestenliste je Spielerzahl.

## Offene Fragen für eine spätere Umsetzung

- Welche Spiele umsetzen und in welcher Reihenfolge (Vorschlag: Golf und Bingo zuerst, weil sie ohne Positionswerte auskommen und am
  einfachsten erklärbar sind).
- Ob Weltraum-Abwehr kooperativ bleibt oder als Wettbewerb gespielt wird.
