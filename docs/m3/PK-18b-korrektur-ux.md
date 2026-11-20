# PK-18b: Komfortablere Trefferkorrektur

Stand: 20.11.2026, Implementierung ohne Eigenfreigabe, unabhängiges Review steht aus.
Basis: Branch `feature/pk18b-korrektur`, Basis-Commit `644e462`.

## Ziel

Erkannte Treffer des aktuellen Durchgangs lassen sich auf der Boardgrafik der Spiel-UI leichter korrigieren,
auf TV/PC mit Maus oder Tastatur ebenso wie mobil per Touch oder Stift. Der Spielstand, die Korrekturregeln
und die Persistenz bleiben unverändert: Es gibt weiterhin nur das bestehende Kommando `correct_dart`
(mit `segment`, `position` in Boardkoordinaten mm, `base_revision`, `command_id`). Keine Änderung an
`app/src/localdarts/game/`, keine neuen Serverkommandos.

## Bedienung

| Aktion | Wirkung |
| --- | --- |
| Treffer greifen und ziehen (Maus, Touch, Stift) | Der Marker folgt dem Zeiger. Eine Lupe zeigt die Umgebung der Spitze samt Drähten, das Zielfeld ist gelb umrandet, die Ausgangsposition als gestrichelter Ring. Beim Loslassen wird genau ein `correct_dart` gesendet. |
| Treffer antippen oder anklicken (ohne Ziehen) | Wählt den Treffer aus (wie der bisherige Klick). Es wird nichts korrigiert. |
| Auswahl und Klick auf das Board | Unverändert: Position wird auf den Klickpunkt gesetzt (bisheriger Bedienweg). |
| Pfeiltasten bei gewähltem Treffer | Verschiebt die Vorschau um 0,5 mm je Tastendruck, mit Umschalt um 5 mm. Lupe, Zielfeld und Textzeile (Segment, x, y) aktualisieren sich. Es wird nichts gesendet. |
| Enter nach Pfeiltasten | Bestätigt: genau ein `correct_dart`. |
| Escape | Beim Ziehen: Abbruch. Nach Pfeiltasten: Verschiebung verwerfen (Auswahl bleibt). Danach: Auswahl aufheben. |
| Loslassen außerhalb des Boards (r > 225 mm) | Abbruch, nichts wird gesendet. Zwischen 170 und 225 mm gilt das Feld `MISS` wie beim Klick. |
| Marker per Tab fokussieren, Enter oder Leertaste | Wählt den Treffer aus (Fokus bleibt auf dem Marker), danach Pfeiltasten wie oben. |

Unverändert bleiben: Segmenttasten, Multiplikator, Miss, Bull, „Falsches Ereignis entfernen“,
„Korrektur rückgängig“, Wiederherstellen entfernter Darts, manuelle Eingabe, Pause, Konfliktanzeige.
Die Korrektur ist nur möglich, solange sie es heute ist (aktueller Durchgang, Phase nicht `FINAL`, Spiel läuft,
kein Pause-Modus). Abgelehnte Kommandos und Konflikte erscheinen wie bisher in der Meldungszeile; der Marker
springt dann auf die Serverposition zurück.

### Klick oder Ziehen

Ein Zeiger, der auf einem Treffer (Toleranz: mindestens 8 mm, auf kleinen Anzeigen mindestens 22 Pixel,
der nächste Marker gewinnt) niedergeht, zählt als Ziehen, sobald er sich um mindestens
4 px (Maus), 5 px (Stift) bzw. 8 px (Touch) bewegt hat. Darunter bleibt es ein Klick und löst keine Korrektur aus.
Der Greifversatz zwischen Zeiger und Spitze bleibt erhalten, die Spitze springt also nicht zum Finger.

### Lupe

Die Lupe zeigt einen Ausschnitt von 30 mm Kantenlänge, rechnerisch bei 1080p etwa 5- bis 6-fach gegenüber
der Boardgrafik. Sie sitzt in einer Ecke der Boardgrafik und weicht aus, wenn die Spitze in ihre Nähe kommt
(mit Hysterese, damit sie nicht flackert). Sie liegt dadurch nie unter dem Finger und ist rein
anzeigend (`pointer-events: none`, `aria-hidden`). Das Fadenkreuz in der Mitte markiert die Spitze.
Die Lupe ist ein `<use>` der Boardgrafik in einem zweiten `<svg>` mit verschobener `viewBox`; es gibt keine zweite Boardkopie.

## Aufbau

- `static/correction.js`: reine Logik ohne DOM (Schrittweiten, Begrenzung, Klick/Ziehen-Schwelle, Segmentvorschau
  über `segmentAt`, Greiftoleranz, Lupen-viewBox und -Ecke, Zustandsautomat `step`). Zustände:
  `idle`, `selected`, `pressed`, `dragging`, `adjusting`. Wirkungen: `select`, `preview`, `commit`, `cancel`, `deselect`.
- `static/app.js`: Pointer-Events auf der Boardgrafik (ein Satz für Maus, Touch, Stift), Tastenbehandlung in der
  Capture-Phase, Anbindung der Wirkungen, `submitSegment` liefert jetzt das Promise von `send` zurück.
  Gesendet wird über denselben Weg wie bisher (`send`, Sperre `correct:<dart_id>`, Wiederholung bei Netzfehler
  mit gleicher `command_id`).
- `static/board.js`: Boardinhalt in der Gruppe `<g id="board-svg-art">` (Quelle der Lupe), Bull-Kreise mit `data-field`.
- `static/index.html`, `static/app.css`: Textzeile `#correction-readout`, Lupen- und Zielumriss-Stile,
  `touch-action: none` auf der Boardgrafik (kein Scrollen beim Ziehen mit dem Finger).
- Texte: Hinweise, die den Knopf „Nächster Spieler · manuell bestätigen“ noch „Weiter“ nannten
  (`logic.js` Turn-Status, Servermeldung in `live/bridge.py`), nennen jetzt den tatsächlichen Knopfnamen.

## Leistungsüberlegungen (Dell i3-10100, UHD 630, Edge)

- Pro Pointer-Ereignis nur Rechnung (reiner Automat), Layout-Lesen einmal je Geste (`getBoundingClientRect` bei `pointerdown`).
- DOM-Schreibzugriffe gesammelt in einem `requestAnimationFrame`: Marker-`transform`, Lupen-`viewBox`; Ecke, Beschriftung,
  Zielumriss und Textzeile nur bei Änderung. Kein Neuaufbau des SVG; der Marker-Layer wird erst bei einem neuen Zustand
  vom Server neu gezeichnet und bekommt die laufende Vorschau danach wieder aufgelegt.
- Die Lupe ist ein `<use>` derselben Grafik (über 100 Pfade, Linien und Texte); sie wird je Frame einmal neu gezeichnet.
  Ein Browsertest zählt DOM-Mutationen im SVG während eines 20-Schritt-Zugs (höchstens 12, nur Zielumriss und Geisterring).
- Echte Messwerte auf dem Dell stehen aus (nicht gemessen); das Review oder der Nutzer sollte die Flüssigkeit am Dell
  mit echter Maus und Touch prüfen.

## Grenzen

- Treffer ohne Position (manuell ergänzt, nur Segment korrigiert) haben keinen Marker und lassen sich nicht ziehen oder
  mit Pfeiltasten verschieben; dafür gelten die bisherigen Wege (Segmenttasten, Klick auf das Board).
- Bei bis zu drei Darts im selben Cluster entscheidet der nächste Marker beim Greifen; bei exakt überlappenden
  Markern ist der zuerst gefundene betroffen.
- Pfeiltasten wirken nicht in Eingabefeldern, Auswahllisten und offenen Dialogen und nicht mit Strg, Alt oder Meta.
- Die Lupe zeigt das Board in Kamera-unabhängiger Geometrie; sie ersetzt keine Aussage über die Kamerabilder.
- Das Verhalten mit echtem Touchgerät und Stift ist nur über synthetische CDP-Ereignisse (Edge headless) geprüft.

## Tests

- `app/tests/ui/correction.test.mjs` (Node, reine Logik): Schrittweiten, Begrenzung, Schwellen, Vorschau,
  Zustandsautomat inklusive Abbruchpfade.
- `app/tests/test_correction_browser.py` (Edge headless, CDP): Ziehen sendet genau eine Korrektur mit Position und Segment,
  Wackler unter der Schwelle und Loslassen außerhalb senden nichts, Escape beim Ziehen und nach Pfeiltasten sendet nichts,
  Pfeiltasten plus Enter senden genau eine Korrektur, bisheriger Klickweg, Touch auf Telefongröße ohne Scrollen,
  TV-Größen, keine Neuaufbau-Mutationen beim Ziehen.
- Angepasst: `app/tests/ui/live-harness.mjs` (neuer Import), `app/tests/ui/instructions.test.mjs`
  (Knopfname statt „Weiter“), `app/tests/test_ui_static.py` (neue Datei in den Prüflisten).

Befehle: `cd app; $env:PYTHONPATH="$PWD\src"; .\.venv\Scripts\python.exe -m pytest tests/test_correction_browser.py -q`
und `node --test tests/ui/correction.test.mjs`.
