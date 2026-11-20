# PK-18b: Komfortablere Trefferkorrektur

Stand: 20.11.2026, Runde 4 (Nachbesserung nach Review 3), ohne Eigenfreigabe; unabhängiges Review steht aus.
Basis: Branch `feature/pk18b-korrektur`, Basis-Commit `644e462`, Runde 1: `9e7bd87`, Runde 2: `13e5e06`, Runde 3: `774a489`.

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
| Treffer antippen oder anklicken (ohne Ziehen), höchstens 8 mm vom Marker entfernt | Wählt den Treffer aus (wie vor PK-18b). Es wird nichts korrigiert. |
| Klick oder Tippen weiter als 8 mm von jedem Marker entfernt | Unverändert der alte Weg: Ist ein Dart gewählt, wird seine Position auf den Klickpunkt gesetzt. Das gilt auch dicht neben Nachbar-Darts. |
| Pfeiltasten bei gewähltem Treffer | Verschiebt die Vorschau um 0,5 mm je Tastendruck, mit Umschalt um 5 mm. Lupe, Zielfeld und Textzeile (Segment, x, y) aktualisieren sich. Es wird nichts gesendet. |
| Enter nach Pfeiltasten | Bestätigt: genau ein `correct_dart`, aber nur, solange der Fokus auf dem Board, einem Marker oder nirgends (body) liegt. Auf Knöpfen, Links, Eingabefeldern und in Dialogen behält Enter sein Standardverhalten (z. B. „Abbrechen“ oder „Nächster Spieler“ löst den Knopf aus und keine Korrektur). |
| Escape | Beim Ziehen: Abbruch. Nach Pfeiltasten: Verschiebung verwerfen (Auswahl bleibt). Danach: Auswahl aufheben. |
| Loslassen außerhalb des Boards (r > 225 mm) | Abbruch, nichts wird gesendet. Zwischen 170 und 225 mm gilt das Feld `MISS` wie beim Klick. |
| Marker per Tab fokussieren, Enter oder Leertaste | Wählt den Treffer aus (Fokus bleibt auch nach späteren Neuzeichnungen auf dem Marker, nur wenn er ihn vorher tatsächlich hatte), danach Pfeiltasten wie oben. Der Fokus wird immer mit `focus({ preventScroll: true })` gesetzt, weil `render()` bei jedem Live-Update läuft und die Seite sonst zum Board springen würde. |
| Fokusverlust des Fensters (`blur`, `visibilitychange`), Mausbewegung ohne gedrückte Taste, Scrollen/Größenänderung | Fokusverlust und Bewegung ohne Taste brechen das Ziehen ab. Scrollen oder Größenänderung lesen das Boardrechteck neu, der Marker bleibt unter dem Zeiger. |

Unverändert bleiben: Segmenttasten, Multiplikator, Miss, Bull, „Falsches Ereignis entfernen“,
„Korrektur rückgängig“, Wiederherstellen entfernter Darts, manuelle Eingabe, Pause, Konfliktanzeige.
Die Korrektur ist nur möglich, solange sie es heute ist (aktueller Durchgang, Phase nicht `FINAL`, Spiel läuft,
kein Pause-Modus). Abgelehnte Kommandos und Konflikte erscheinen wie bisher in der Meldungszeile; der Marker
springt dann auf die Serverposition zurück. Beginnt eine neue Geste (Ziehen oder Pfeiltaste/Enter), solange die vorige Korrektur noch gesendet wird, erscheint die Meldung „Die vorige Korrektur wird noch gespeichert. Bitte kurz warten.“ statt eines stillen Verwerfens. Die Meldung wird gelöscht, sobald die Korrektur abgeschlossen ist (andere Meldungen bleiben).

### Klick oder Ziehen

Der alte Klickweg hat Vorrang. Ein Zeiger, der höchstens 12 mm (und höchstens 16 px, jeweils das Kleinere,
nie unter 8 mm) von einem Marker entfernt niedergeht, darf ein Ziehen beginnen; der nächste Marker gewinnt.
Als Ziehen zählt es ab 4 px (Maus), 5 px (Stift) bzw. 8 px (Touch) Bewegung. Ohne Ziehen wählt ein Tippen/Klick den Marker nur
aus, wenn der Punkt höchstens 8 mm von ihm entfernt ist (alter Treffbereich). Liegt er weiter weg, wird der Marker nicht
gegriffen und das normale `click` auf das Board läuft durch (Korrektur des gewählten Darts auf den Klickpunkt).
Damit bleibt die Feinkorrektur per Tippen neben einem Nachbar-Dart (z. B. drei Darts im Triple 20) erreichbar.
Der Greifversatz zwischen Zeiger und Spitze bleibt erhalten, die Spitze springt also nicht zum Finger.
Vorschau und gesendetes Segment werden aus derselben auf 0,01 mm gerundeten Position berechnet.

### Klicksperre nach dem Ziehen

Nach einer Geste, die gezogen hat, folgt dem `pointerup` mit der Maus ein `click` auf dem Board, das keine Korrektur auslösen darf
(sonst würde ein abgebrochenes Ziehen bei gewähltem Dart über den alten Klickweg doch eine Korrektur auf den Loslasspunkt senden).
Die Sperre ist ereignisbasiert (`app.clickGuard`, kein Zeitfenster). Die Geste merkt sich selbst, ob sie gezogen hat (`ctx.dragged`, gesetzt
ab Eintritt in `dragging`) oder abgebrochen wurde (`ctx.aborted`, gesetzt bei Escape während die Geste läuft). Die Sperre wird gesetzt beim Loslassen,
bei `pointercancel`/`lostpointercapture` und in `abortGesture` (`blur`, `visibilitychange`, Maus ohne Taste), jeweils wenn die Geste gezogen hat oder abgebrochen wurde.
Sie gilt für genau das folgende `click` und wird bei jedem `pointerdown` auf dem Board zurückgesetzt. Auswahl-Tippen und `tap_outside` setzen sie nicht.
Touch-Ziehen erzeugt kein `click`; die Sperre bleibt dann bis zum nächsten `pointerdown` offen und verschluckt keine spätere Eingabe.

### Verschiebung des Boards durch den Statustext

Der Statustext über dem Board (`#turn-status`) wechselt je Dart zwischen kurz und lang; gemessen springt das Board dabei um 21 px je Zeile
(auf dem Telefon bis zu 5 Zeilen). `app.css` reserviert deshalb eine Mindesthöhe: bis 500 px Breite 6,3 em (rund 100 px, vier Zeilen), von 501 bis 1000 px 3,7 em
(zwei Zeilen), darüber keine. Auf breiten Anzeigen (TV, 1280 px) bleibt ein Sprung nur bei dem seltenen langen Text (Board prüfen/Teilentnahme).
Zusätzlich liest jedes Neuzeichnen während einer laufenden Geste das Boardrechteck neu (`refreshRect()` am Ende von `renderBoard`), damit
eine Verschiebung durch Statustext oder Meldung die Zeigerposition nicht verfälscht.

### Scrollen auf Touchgeräten

`touch-action: none` gilt nur, solange der aktuelle Durchgang ziehbare Marker hat (Klasse `has-markers` am Board-SVG,
bei jedem Zeichnen gesetzt oder entfernt). Ohne Marker scrollt die Seite auch über dem Board normal. Grenze: Mit Markern
lässt sich auf dem Telefon nicht über das Board scrollen, sondern nur über den Randbereich daneben (bei 390 px Breite
etwa 27 px je Seite) oder über die Bereiche außerhalb des Boards; der Hinweistext unter dem Board sagt das. Ein
`touch-action` nur auf den Markern wirkt in Edge/Chromium nicht (SVG-Kindelemente), deshalb gilt es für das ganze SVG.

### Lupe

Die Lupe zeigt einen Ausschnitt von 30 mm Kantenlänge, rechnerisch bei 1080p etwa 5- bis 6-fach gegenüber
der Boardgrafik. Sie sitzt in einer Ecke der Boardgrafik und weicht aus, wenn die Spitze in ihre Nähe kommt
(mit Hysterese, damit sie nicht flackert). Sie liegt dadurch nie unter dem Finger und ist rein
anzeigend (`pointer-events: none`, `aria-hidden`). Das Fadenkreuz in der Mitte markiert die Spitze.
Die Lupe ist ein `<use>` der Boardgrafik in einem zweiten `<svg>` mit verschobener `viewBox`; es gibt keine zweite Boardkopie.

## Aufbau

- `static/correction.js`: reine Logik ohne DOM (Schrittweiten, Begrenzung, Klick/Ziehen-Schwelle, Segmentvorschau
  über `segmentAt`, Greiftoleranz, Lupen-viewBox und -Ecke, Zustandsautomat `step`). Zustände:
  `idle`, `selected`, `pressed`, `dragging`, `adjusting`. Wirkungen: `select`, `tap_outside`, `preview`, `commit`, `cancel`, `deselect`.
- `static/app.js`: Pointer-Events auf der Boardgrafik (ein Satz für Maus, Touch, Stift), Tastenbehandlung in der
  Capture-Phase, Anbindung der Wirkungen, `submitSegment` liefert jetzt das Promise von `send` zurück.
  Gesendet wird über denselben Weg wie bisher (`send`, Sperre `correct:<dart_id>`, Wiederholung bei Netzfehler
  mit gleicher `command_id`).
- `static/board.js`: Boardinhalt in der Gruppe `<g id="board-svg-art">` (Quelle der Lupe), Bull-Kreise mit `data-field`.
- `static/index.html`, `static/app.css`: sichtbare Textzeile `#correction-readout` (ohne Live-Region), unsichtbare
  Live-Region `#correction-announce` (Ansage nur bei Segmentwechsel und Bestätigung), Lupen- und Zielumriss-Stile,
  `touch-action: none` nur mit der Klasse `has-markers`. Marker verweisen per `aria-describedby` auf den Hinweistext.
- Texte: Hinweise, die den Knopf „Nächster Spieler · manuell bestätigen“ noch „Weiter“ nannten
  (`logic.js` Turn-Status, Servermeldung in `live/bridge.py`), nennen jetzt den tatsächlichen Knopfnamen.

## Leistungsüberlegungen (Dell i3-10100, UHD 630, Edge)

- Pro Pointer-Ereignis nur Rechnung (reiner Automat); `getBoundingClientRect` bei `pointerdown` und danach nur bei `scroll`/`resize` während der Geste, nicht je Bewegung.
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
- Die gestrichelte Korrekturlinie zwischen Roh- und Korrekturposition gehört zum Marker: Ein Klick genau auf sie wählt den Treffer aus und setzt keine Position (bestand schon vor PK-18b).
- Mit ziehbaren Markern scrollt das Board auf Touchgeräten nicht (siehe oben). Pfeiltasten werden global abgefangen,
  solange ein Marker ausdrücklich ausgewählt ist; Escape hebt die Auswahl auf. Die Auswahl gilt auch für die Dart-Knöpfe 1 bis 3.
- Pfeiltasten und Enter wirken nicht in Eingabefeldern, Auswahllisten und offenen Dialogen und nicht mit Strg, Alt oder Meta; Enter zusätzlich nicht auf Knöpfen und Links.
- Die Lupe zeigt das Board in Kamera-unabhängiger Geometrie; sie ersetzt keine Aussage über die Kamerabilder.
- Das Verhalten mit echtem Touchgerät und Stift ist nur über synthetische CDP-Ereignisse (Edge headless) geprüft.

## Tests

- `app/tests/ui/correction.test.mjs` (Node, reine Logik): Schrittweiten, Begrenzung, Schwellen, Vorschau,
  Zustandsautomat inklusive Abbruchpfade, Greiftoleranzen (8/12 mm, 16 px), Tippen außerhalb 8 mm, Rundung der Vorschau.
- `app/tests/test_correction_browser.py` (Edge headless, CDP): Ziehen sendet genau eine Korrektur mit Position und Segment,
  Wackler unter der Schwelle und Loslassen außerhalb senden nichts, Escape beim Ziehen und nach Pfeiltasten sendet nichts,
  Pfeiltasten plus Enter senden genau eine Korrektur, bisheriger Klickweg, Touch auf Telefongröße ohne Scrollen,
  TV-Größen, keine Neuaufbau-Mutationen beim Ziehen. Regressionen aus Review 1: Enter auf „Abbrechen“ und „Nächster
  Spieler“ sendet keine Korrektur; Tippen 12 mm und 18 mm neben Markern auf Telefonbreite korrigiert über den alten
  Klickweg, Tippen innerhalb 8 mm wählt nur aus; `touch-action` nur mit ziehbaren Markern; Scrollen während des Ziehens;
  Mausbewegung ohne Taste und `blur` brechen ab; Marker-Fokus bleibt nach `render()`; `aria-live` wird gedrosselt. Regressionen aus Review 2: Klick 100 ms nach dem Auswählen eines Markers und 100 ms nach einem Touch-Ziehen wird nicht verworfen (genau eine Korrektur je Klick); Fokus-Wiederherstellung scrollt die Seite nicht (scrollY unverändert nach Zustandsupdate); die Wartemeldung verschwindet nach Abschluss. Regressionen aus Review 3: Escape bzw. `blur` beim Ziehen mit über den Knopf gewähltem Dart und anschließendes Loslassen senden nichts, ebenso Escape im Modus `pressed`; danach korrigiert ein normaler Klick wieder; Verschiebung des Boards mitten in der Geste mit folgendem Neuzeichnen; Wartemeldung verschwindet auch nach einer Korrektur über den alten Klickweg.
- Angepasst: `app/tests/ui/live-harness.mjs` (neuer Import), `app/tests/ui/instructions.test.mjs`
  (Knopfname statt „Weiter“), `app/tests/test_ui_static.py` (neue Datei in den Prüflisten).

Befehle: `cd app; $env:PYTHONPATH="$PWD\src"; .\.venv\Scripts\python.exe -m pytest tests/test_correction_browser.py -q`
und `node --test tests/ui/correction.test.mjs`.
