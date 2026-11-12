# PK-16c – Ursache der Entnahmeprobleme und Entwurf

Stand 11.11.2026, Manager (Fable 5.2). Grundlage: Originalcaptures des Live-Tests vom 07.11.
(`%USERPROFILE%\LocalDartsData\live501`, nur gelesen), Replay mit unverändertem Automaten
(`.local/pk16c/scripts/replay_removal.py`, Ergebnis `.local/pk16c/results/replay_removal.json`),
Reviews `.local/reviews/pk16*-review-1.md`. Kein Hardwaretest, keine Holdout-Daten.

## 1. Zählungen (geklärt)

- **38 = 36 Captures + 2 `calibration`-Ordner** (9 + 29 direkte Unterordner je Lauf, 8 + 28 mit `capture.json`). Es fehlt nichts.
- **36 Dart-Ausgaben des Workers = 34 gewertete Darts + 2 vom Spiel abgelehnte** (R1 `visit_locked`, R1 `not_armed`).
- Klassen über 36 Captures: 0 bestätigt / 6 korrigiert / 26 akzeptiert / 4 unprüfbar; über die 34 gewerteten: 0 / 6 / 26 / 2.
- Keine Klasse ist Ground Truth; **keine Trefferquote ableitbar**. Unabhängig nachgezählt im Review PK-16a.

## 2. Bestätigte Ursachen (an echten Bildern reproduziert)

Die echte Leerreferenz der Läufe wurde nicht gespeichert. Ersatz: `before`-Bild eines ersten Darts (leeres Board).
Mit der rund 2,9 min alten Ersatzreferenz (R1 `binding-1-seq-2`) reproduziert der unveränderte Automat den Fehler
von R1 (`binding-7-seq-11`, Board nach Entnahme sichtbar leer) vollständig:

1. **Leerprüfung scheitert an verstreuten Einzelpixeln.** Leeres Board nach der Entnahme: S16 195 abweichende Pixel
   (350 mm) bzw. 170 (190 mm), Grenze 60; mit 88 s alter Referenz 70 bzw. 57. Größte zusammenhängende Fläche dabei
   **6 Pixel**; ein Dart liefert je Kamera eine Fläche von mindestens rund 200 Pixeln. Ursache der Streuung: Referenz wird nur
   beim Start gesetzt und altert (Bildlage wandert 0,2 bis 0,4 px in 2 bis 5 min, Helligkeit schwankt um rund 1 Graustufe).
   Leere Boards kurz nach einer Referenz liegen bei höchstens 26 Pixeln, größte Fläche höchstens 12.
2. **Entnahme wird als neuer Dart gewertet.** `added = geändert ∧ belegt` nutzt die einfache Differenz zur gealterten
   Referenz. Innerhalb der Silhouette eines verschwundenen Darts bleiben dadurch „belegte“ Kantenreste, die als neue
   Struktur ausgewertet werden: Phantom-`MISS`, `eine_kamera` (S20), an der Flight-Projektion eines entnommenen Darts.
   Replay: `MISS` bei (−43,6 / −192,9) mm, real (28,4 / −182,4) mm, beides Enden derselben gespeicherten Achse.
3. **LEER bleibt danach dauerhaft gesperrt.** `_shrink_masks` schneidet die Dartmasken auf die noch „belegten“ Pixel;
   `_present` teilt durch die geschrumpfte Fläche. Restmasken von 1 bis 243 Pixeln sind damit immer zu 100 % „vorhanden“.
   Im Replay bleibt das Board auch mit späterem sauberem Leerbild (19 / 29 / 32 Pixel) `BELEGT`, **bei 350 mm und bei 190 mm**.
4. **Folge im Spiel:** kein `LEER` → nach „Weiter“ bleibt `armed = False` (EVT-09, gewollt) → nächster echter Dart `not_armed`.

**Hypothesen, nicht belegt:** Bewegter Surround als Auslöser (in den gespeicherten Bildern keine größere Fläche im
Außenbereich; 190 bis 350 mm trägt nur rund 13 Pixel bei). Genauer Zweig im echten Lauf (Referenz fehlt). R2-Ende
(22 min ohne `LEER`) passt zum selben Mechanismus, Bilder der Entnahme fehlen.

**190 mm (`4840fc6`):** behebt die Ursache nicht (Fehler bei 190 mm reproduziert; 57 gegen Grenze 60 ist kein Abstand)
und ist unsicher: Review reproduziert falsches `LEER` bei Dart außerhalb 190 mm; ein Außentreffer ohne Anteil innerhalb
190 mm wird wegen des frühen Rücksprungs gar nicht mehr ausgewertet. **Entscheidung E-31: zurück auf 350 mm.**

## 3. Entwurf

Ziel: Vollständige Entnahme sicher erkennen, Teilentnahme nie als Bestätigung, leeres Board nie als Dart, kein
dauerhaftes `not_armed`. Die eingefrorene Einzeldart-Auswertung (`observe_camera`, `fuse`, PK-05c Runde 4) bleibt unverändert.

| Nr. | Änderung in `DetectionMachine` | Begründung |
|---|---|---|
| A | **Leerkriterium nach Flächen statt Pixelsumme:** je Kamera tolerante Abweichungsmaske (wie bisher) in 350 mm; leer, wenn die größte zusammenhängende Fläche unter `empty_max_blob_px` liegt und die Summe unter `empty_max_total_px`. Startwerte 40 und 600; vor dem Einfrieren an Dev, Probe und Live-Captures messen (Rauschen, schwächste Dartansicht), mindestens Faktor 3 Abstand nach beiden Seiten, sonst melden | Ursache 1; Rauschen streut, ein Dart hängt zusammen |
| B | **Mitlaufende Referenz:** bei jedem bestätigten `LEER` wird die Leerreferenz samt Grenzen aus dem aktuellen Bildsatz erneuert; sonst nie | Referenzalter höchstens eine Aufnahme; kein Einbrennen, weil nur nach strenger Leerprüfung |
| C | **Präsenz mit festem Nenner:** Fläche je Kamera beim Merken des Darts speichern; `_present` und `_missing_cameras` rechnen gegen diese Fläche, nicht gegen die geschrumpfte Maske | Ursache 3 |
| D | **Entnahme vor Treffer:** Verschwindet netto Dartfläche in mindestens `removal_min_cameras` Kameras und liegt keine neue Struktur von mindestens `min_area_px` außerhalb der bisherigen Dartsilhouetten (geweitet), ist es eine Entnahme: kein `DartDetected`, bekannte Darts aktualisieren, `TEILENTNAHME` oder Weg zu `LEER` | Ursache 2; Reste in alten Silhouetten sind nie ein neuer Dart |
| E | **Veraltete Referenz erkennbar:** ruhig, kein bekannter Dart mehr vorhanden, aber A schlägt länger als `stale_after_s` (Start 5 s) fehl → einmalig `UNBEKANNT` mit `evidence="referenz_veraltet"`; nie `LEER`, nie Dart | Board verschoben, Belichtung geändert, Referenz ungültig: klarer Zustand statt Hänger; Ausweg ist die Leerbild-Neuaufnahme (PK-16b) |
| F | `empty_radius_mm` wieder 350 | E-31 |
| G | **Diagnose:** Bei jedem Boardwechsel Leerprüfwerte je Kamera (Summe, größte Fläche, vorhandene bekannte Darts) als `debug` an der Boardmeldung; Worker speichert bei `TEILENTNAHME`, `LEER` nach Darts und `referenz_veraltet` den Bildsatz wie bei Darts (nur wenn Capture aktiv, gleiche Schutzregeln) | Nächster Live-Test liefert Belege statt Vermutungen |

Unverändert bleiben: `LEER` nur nach `empty_confirm_s` ununterbrochener Ruhe; jede Kamera mit vorhandener
Dartprojektion sperrt `LEER`; Bildausfall heißt `UNBEKANNT`; das Spiel schließt eine Aufnahme nur bei `LEER_VERIFIZIERT`
und schärft nach „Weiter“ erst wieder nach `LEER` (EVT-09). Protokoll PK-08 bleibt kompatibel (`evidence` ist Freitext,
`debug` optional).

**Leerbild-Neuaufnahme (PK-16b, Nachbesserung nach PK-16c):** Annahmekriterium ist nicht mehr die Pixelnähe zur alten
Referenz, sondern dasselbe wie beim Workerstart: alle drei Kameras frisch und identifiziert, Ruhe über mindestens 1 s,
Lagekompensation gegen die Kalibrierreferenz gelingt innerhalb der Driftgrenze; die Homographien werden dabei neu
bestimmt. Das ist gleich sicher wie der bisher nötige Neustart, erhält aber Spielstand und Treffer. Kameraausfall
während der Aufnahme läuft durch den normalen Ausfallpfad (`feed(None)`, `_untrusted`). Nach Erfolg ohne aktive Darts
in der Aufnahme wird die Automatik geschärft; mit aktiven Darts bleibt die Aufnahme offen (Nutzer bestätigt mit „Weiter“).

**Grenzen:** Schwellen aus wenigen echten Entnahmen (2 Live-Läufe, 32 Entnahmen Hand-Datensatz); Bestätigung am Board
steht aus. Ein nie erkannter Dart sperrt `LEER`, bis er entfernt ist (gewollt). Kriechende Lage summiert sich über die
Sitzung gegen die Kalibrierung; B hält nur die Leerprüfung aktuell, nicht die Homographie.

## 4. Regressionstests (vor der Implementierung, getrennter Testautor)

Synthetisch (bestehende Helfer) und, wo angegeben, mit echten Captures (`LOCALDARTS_LIVE501_DATA`, sonst übersprungen):

1. Ein Dart steckt; zwei und drei Darts stecken: `BELEGT`, kein `LEER`, auch nach 10 s Ruhe und Rauschen.
2. Ein Dart von drei entfernt: `TEILENTNAHME`, kein `LEER`, kein Dart; die übrigen bleiben bekannt.
3. Alle entfernt: `LEER` spätestens 2 s nach Ruhe; **echt:** R1 `binding-2-seq-8/9/10` → `binding-7-seq-11/after` mit
   Referenz `binding-1-seq-2/before`: kein `DartDetected`, `LEER`; danach `binding-8-seq-13/after`: ein Dart, `BELEGT`.
4. Hand verdeckt vorübergehend (mit und ohne steckende Darts): kein Dart, kein `LEER` während der Verdeckung, Stand danach richtig.
5. Board leicht verschoben (bis 1,5 px) und Helligkeit ±3 Graustufen: leeres Board bleibt `LEER`-fähig, Darts bleiben `BELEGT`.
6. Verschiebung 4 px oder Helligkeit ±60: nie `LEER`, nie Dart, nach `stale_after_s` `UNBEKANNT/referenz_veraltet`.
   Helligkeit ±20 (unter der Differenzschwelle 25): nie Dart, kein stiller Hänger; entweder flächenfrei `LEER`
   (Referenz läuft mit) oder einmalig `referenz_veraltet`.
7. Referenz ungültig oder fehlt; Kameradaten fehlen: `UNBEKANNT`, kein Dart; nach Rückkehr kein Dart aus dem Ausfall.
8. Leeres Board mit gealterter Referenz (verstreute 200 Pixel, größte Fläche 6) erzeugt kein Dart-Ereignis und kein `TEILENTNAHME`-Hänger.
9. Nach Entnahme und `LEER` wird der nächste Dart gemeldet (Automat) und im Spiel gewertet (App: nach „Weiter“ + `LEER` ist `armed`).
10. Dart außerhalb 190 mm (Zahlenring, Surround bis 350 mm): wird ausgewertet und sperrt `LEER`, solange er steckt.
11. Referenz läuft mit: 30 Aufnahmen mit je 0,05 px Wanderung und Entnahme bleiben `LEER`-fähig; ein steckender Dart wird nie in die Referenz übernommen.
12. Restmasken: nach vollständiger Entnahme ist kein bekannter Dart mehr „vorhanden“, auch wenn 5 % seiner Maske von der einfachen Differenz belegt bleiben.

Bestehende Suiten (Sicherheits-Sweep, `test_detection_machine.py`, `test_detection_empty.py`, PK-14-Replay Entnahme 32/32,
0 falsche `LEER`) müssen grün bleiben; keine Schwelle der Einzeldart-Auswertung wird geändert.

## 5. Nachtrag nach Review Runde 1 (12.11.2026)

Unabhängiges Review von `e834c67`: NACHBESSERN (`.local/reviews/pk16c-review-1.md`). Alle drei Befunde sind
reproduziert und berechtigt; keiner wird herabgestuft.

| Befund | Ursache | Festlegung |
|---|---|---|
| BLOCKER: dünner, kontrastarmer Außentreffer auf leerem Board wird als leer bestätigt und in die Referenz übernommen (vorher: Treffer) | Die Leerabkürzung in `_evaluate` läuft vor der Trefferauswertung, und das gelockerte Kriterium (Fläche unter 48) lässt Bruchstücke von 31 bis 36 Pixeln durch | H und I |
| HOCH: neuer Frühausstieg verschluckt Folgedarts (Komponenten 45 bis 113 Pixel, verlangt waren 120) | Schwelle `min_area_px` ist die Schwelle eines fertigen Darts, nicht die von „hier ist etwas Neues“ | H |
| MITTEL: schrittweises Einbrennen (je 40 Pixel) über wiederholte Leerbestätigung | Referenz läuft bei jeder Bestätigung mit, auch wenn zuvor Unerklärtes erschienen ist | I |

**H – Neues hat Vorrang vor „leer“ und vor „Entnahme“.** „Frische Struktur“ heißt: Gegenüber dem letzten erklärten
Stand (`_base`) gibt es in mindestens einer Kamera eine zusammenhängende Fläche von mindestens `fresh_min_blob_px`
(Start: `detection.noise_area_px` = 20) in der toleranten Abweichungsmaske, außerhalb der geweiteten Silhouetten
bekannter Darts. Reihenfolge in `_evaluate`:
1. Große Abdeckung wie bisher.
2. **Keine frische Struktur:** Entnahme (netto verschwundene Dartfläche) → bekannte Darts aktualisieren; ist das Board
   danach leer, still zum Leerpfad, sonst `TEILENTNAHME`. Keine Entnahme und leer → Leerpfad. Sonst (Lage- oder
   Lichtwechsel bei steckenden Darts) → Stand halten, kein Treffer. Das ersetzt den Frühausstieg aus `e834c67`.
3. **Frische Struktur:** immer die bisherige Trefferauswertung, nie die Leerabkürzung. Reste innerhalb der Silhouetten
   gleichzeitig verschwundener Darts zählen dabei nicht als neue Struktur (kein Phantom wie in R1).

**I – Unerklärtes sperrt die Lockerung.** Liefert Schritt 3 keinen Treffer, gilt die Szene als unerklärt
(`unexplained`). Solange das gilt: `LEER` nur nach dem alten strengen Kriterium (Summe höchstens `empty_max_full_px`
= 60, Stand vor PK-16c), und die Referenz wird nicht erneuert, auch nicht durch eine solche strenge Bestätigung.
Aufgehoben wird der Zustand, wenn die Struktur gegenüber dem letzten erklärten Stand wieder verschwunden ist, durch
eine strenge Leerbestätigung oder durch eine neue Referenz. Damit ist die Leerprüfung nie schwächer als vor PK-16c,
sobald etwas erschienen ist, das kein erkannter Dart war; die Lockerung (Fläche, Summe 600) gilt nur für erklärte
Abläufe: erkannte Darts, die wieder verschwinden, und Alterung ohne neue Struktur. Scheitert die strenge Prüfung
dauerhaft, greift E (`referenz_veraltet`).

**Erwartete Wirkung auf die Reproduktionen:** dünner Außentreffer → Treffer wie vor PK-16c, kein `LEER`;
Folgedarts mit 45 bis 113 Pixeln → Trefferauswertung wie vor PK-16c; 40-Pixel-Schritte → höchstens ein strenges
`LEER` ohne Referenzerneuerung, ab dem zweiten Schritt kein `LEER`, danach `referenz_veraltet`.
**Grenze:** Zwischen gemessenem Rauschen (größte Fläche höchstens 14) und der Schwelle 20 liegt wenig Abstand.
Rauschen über 20 führt nicht zu einem falschen Zustand, sondern in die Trefferauswertung und schlimmstenfalls zu
`referenz_veraltet`. Am Board zu bestätigen.

Zusätzliche Regressionstests: die drei Reproduktionen des Reviews; Hand am Rand ohne Verdeckung erscheint und
verschwindet bei gealterter Referenz → danach wieder `LEER`; Entnahme mit Rauschflächen bis 14 Pixel → `LEER`;
unerklärte 30-Pixel-Struktur bleibt → nie `LEER` über die Lockerung, `referenz_veraltet`.

Zusatzbefund aus dem Datensatzvergleich des Managers (kein Reviewbefund): `probe-2026-11-06/0043_P08-05` fällt von
`SICHER` auf `UNSICHER` (`mehrdeutig`, zwei statt drei Kameras), alle anderen 84 Ergebnisse identisch. Ursache klären.

## 6. Präzisierung zu §5 (12.11.2026, ersetzt H und I)

Der Implementierer hat nach Vorgabe angehalten: H lässt sich nicht widerspruchsfrei umsetzen, weil die tolerante
Maske dünne oder mit einem Altdart überlappende Folgedarts nicht sieht (gemessen 0 Pixel beim Folgedart (1 / 130)).
Sie taugt deshalb nicht als Schalter vor der Trefferauswertung. Neue Festlegung:

**J – Die Trefferauswertung bleibt, wie sie vor PK-16c war.** Reihenfolge und Schwellen von `_evaluate` für alles,
was erscheint, sind die von `03b8332`: strenge Leerabkürzung (Summe höchstens `empty_max_full_px` = 60), sonst
Entnahme- und Trefferanalyse. Der Frühausstieg aus `e834c67` entfällt ersatzlos. Damit gelten für Außentreffer und
Folgedarts genau die bisherigen Eigenschaften. Hinzu kommen nur:
- **C** fester Präsenznenner (unverändert aus §3).
- **D** Entnahme ohne Phantom: Verschwindet netto Dartfläche und gibt es außerhalb der geweiteten Silhouetten der
  verschwundenen Darts keine hinzugekommene Struktur ab `noise_area_px`, ist es eine Entnahme, nie ein Treffer. Läuft
  die Trefferauswertung trotzdem (weil außerhalb etwas hinzukam), zählen Reste innerhalb dieser Silhouetten nicht mit.
- **K – Schutz bei Lage- oder Lichtsprung:** Ist die tolerante Abweichung gegenüber `_base` in allen Kameras ohne
  Fläche ab `fresh_min_blob_px` (20) UND die einfache Änderung groß (Schwelle messen: über jeder Einzeldart-Änderung
  in Simulation, Dev, Probe und Live, unter der Änderung eines Sprungs von 0,7 px; ohne trennenden Wert melden),
  dann ist nichts Neues im Bild: Stand halten, kein Treffer, keine große Abdeckung. Diese Prüfung steht vor der
  Abdeckungsprüfung. Ein dünner Folgedart hat eine kleine einfache Änderung und läuft deshalb in die Trefferauswertung.

**L – Wann die Lockerung gilt.** Leer heißt: streng (Summe höchstens 60) ODER gelockert (größte Fläche unter 48,
Summe höchstens 600) und kein unerklärtes Erscheinen offen.
- *Unerklärtes Erscheinen* entsteht, wenn eine Auswertung ohne Treffer endet, keine reine Entnahme ist und die
  tolerante Abweichung gegenüber dem Stand davor (außerhalb der Silhouetten verschwundener Darts) eine Fläche ab
  `fresh_min_blob_px` zeigt. Der Stand davor wird gemerkt. Das gilt auch im Pfad „unklare Änderung“.
- Es endet, wenn gegenüber dem gemerkten Stand keine solche Fläche mehr besteht, durch eine strenge Leerbestätigung
  oder eine neue Referenz. Solange es offen ist, gilt nur das strenge Kriterium.
- Begründung der Flächenregel statt der Summe: Die verstreute Summe ist nachweislich kein Hinweis auf einen Dart
  (R1: 70 bis 195 Pixel am leeren Board, größte Fläche 6; schon die Nähe des Spielers senkt die Helligkeit um eine
  Graustufe). Ein steckender Dart hängt zusammen (echt mindestens 198 Pixel; die dünnste Simulation 31 bis 36).
  **Dokumentierte Grenze:** Eine in einem Schritt erscheinende Struktur, die in allen Kameras nur Bruchstücke unter
  20 Pixeln und zusammen 61 bis 600 Pixel hinterlässt, sperrt `LEER` nicht mehr. Vor PK-16c tat sie das, um den Preis
  des belegten Live-Fehlers.

**M – Referenz erneuern nur als Abschluss einer Entnahme:** bei einer Leerbestätigung, die auf verschwundene bekannte
Darts oder netto verschwundene Dartfläche folgt, und nur ohne offenes unerklärtes Erscheinen. Nicht bei bloßer
Neubestätigung eines schon leeren Boards, nicht im Leerlauf. Damit kann nichts schrittweise einwandern; Alterung im
Leerlauf deckt die Lockerung ab.
- `_confirmed_empty` fällt wie vor PK-16c nur durch Bewegung oder Bildlücke, nicht durch Alterung allein.
- **E** bleibt: ruhig, nicht bestätigt leer, nicht leer nach L, kein bekannter Dart vorhanden, länger als
  `stale_after_s` → einmalig `UNBEKANNT/referenz_veraltet`.

**Für die Trefferauswertung** (`occupied`, Bereinigung) darf eine eigene, nicht mitlaufende Referenz dienen, wenn das
`0043_P08-05` wieder auf `SICHER` bringt und R1 ohne Phantom bleibt; Ziel ist: je Platzierung kein schlechteres
Ergebnis als im Hauptbranch.

**Angepasste Tests (Manager):** `test_03` verlangt nicht mehr „kein `LEER` ab Schritt 2“ (die ersten Schritte sind für
die tolerante Maske unsichtbar, wie vor PK-16c), sondern: der vollständige Dart ist nie leer, die Referenz wird nie
zum Dartbild, das ursprüngliche Leerbild wird wieder `LEER`, und es gibt entweder einen Treffer oder
`referenz_veraltet`, keinen stillen Hänger.

## 7. Entscheidung zu K (12.11.2026, ersetzt K aus §6)

Messung des Implementierers: Weder die Menge noch die räumliche Verteilung der einfachen Änderung trennt einen
Lage- oder Lichtsprung von einem Dart (aktive Rasterzellen: Sprünge 52 bis 97 %, echte Einzeldarts aus Dev und Probe
12,5 bis 94 %, weil das Board beim Stecken selbst wandert; bester Abstand 0,97 statt 1,5). Die zweite Bedingung aus
§6-K entfällt deshalb.

**K′ – Nichts Neues ohne tolerante Fläche.** Zeigt die tolerante Abweichung gegenüber `_base` in keiner Kamera eine
zusammenhängende Fläche ab `fresh_min_blob_px` (20), ist nichts hinzugekommen und nichts verschwunden: Stand halten,
kein Treffer, keine große Abdeckung, kein unerklärtes Erscheinen. Die Prüfung steht vor der Abdeckungsprüfung.

Begründung und Abwägung:
- Ohne K′ erzeugt ein Sprung von 0,7 bis 1,0 px bei steckenden Darts einen Zusatztreffer (falsche Wertung), bei 1,5 px
  `UNBEKANNT`. Der echte Datensatz enthält genau so ein Zusatzereignis (`0008_P02-02-before`).
- Echte Darts liefern in der schwächsten Kamera mindestens 198 Pixel tolerante Fläche, also Faktor 10 über der
  Schwelle; alle 85 Platzierungen und 22 Live-Folgedarts liegen darüber. Die Reviewfälle (0 / 132) mit 59 / 60 / 2 und
  der 2-Pixel-Außentreffer mit 113 / 110 / 45 Pixeln liegen ebenfalls darüber und laufen in die Trefferauswertung.
- **Dokumentierte Grenze:** Ein Folgedart, der in allen drei Kameras vollständig innerhalb von 2 Pixeln um die
  Silhouette eines Altdarts liegt, wird nicht ausgewertet (Reviewfall (1 / 130): 0 Pixel in allen Kameras). Das
  setzt zwei Darts mit derselben Lage im Raum voraus, deren Spitzen 18 mm auseinander liegen; bei festen Körpern und
  drei um 120° versetzten Kameras ist das nicht erreichbar, es entsteht nur in der Simulation mit identischer Neigung.
  Das Board bleibt dabei `BELEGT`, nie `LEER`; der fehlende Dart wäre von Hand nachzutragen.

`test_02[nah_1_130]` prüft deshalb nur noch: höchstens ein Treffer, kein `LEER`, Board `BELEGT`.

## 8. Entscheidung nach Review Runde 2 (12.11.2026, ersetzt §7)

Review Runde 2 (`.local/reviews/pk16c-review-2.md`, Stand `a06e83f`): Runde-1-Befunde behoben, kein Einbrennen bei
Schritten von 10 bis 100 Pixeln und Haltezeiten bis 30 s, L/M und Referenzen in Ordnung, R1 phantomfrei.
**Ein neuer Befund HOCH, berechtigt:** K′ verschluckt getrennte, parallele Folgedarts dicht neben einem Altdart
(3-Pixel-Dart 5 mm neben einem 5-Pixel-Dart: tolerante Flächen 12 / 0 / 0; vor PK-16c ein Treffer). Die in §7
dokumentierte Grenze trägt nicht; die Begründung dort nannte zudem die falsche Bezugsgröße (gegen den vorherigen
Stand liegt die kleinste Kamerafläche echter Folgedarts bei 58 bzw. 2 Pixeln, nur die stärkste Kamera liegt über 1.255).

**K′ ist verworfen und entfernt.** Vor der Trefferauswertung steht kein Schalter mehr; für alles, was erscheint, gilt
unverändert das Verhalten von `03b8332`. `test_02` verlangt wieder für alle Folgedarts einen Treffer, der Reviewfall
aus Runde 2 ist als `test_02b` ergänzt.

**Bekannte Grenze, wie vor PK-16c:** Ein plötzlicher Lagesprung ab 0,7 px bei steckenden Darts ohne neuen Dart kann
einen Zusatztreffer (0,7 bis 1,0 px) oder `UNBEKANNT` (1,5 px) erzeugen. Im Hand-Datensatz kommt das einmal vor
(`0008_P02-02-before`). Der Treffer ist in der Oberfläche sichtbar und entfernbar. Die drei betroffenen Fälle von
`test_05` sind `xfail(strict)`. Leeres Board mit Sprung, Entnahme mit Sprung und Dart mit Sprung sind nicht betroffen.

**Folgearbeit PK-16g:** Lage und Helligkeit zwischen letztem Stand und aktuellem Bild schätzen (Phasenkorrelation) und
vor der Differenz ausgleichen; danach die unveränderte Trefferauswertung. Das behebt den Sprung, ohne dünne Folgedarts
zu gefährden, ändert aber die Eingabe der eingefrorenen Auswertung und braucht deshalb Datensatzvergleich und
Sicherheits-Sweep. Nicht Teil von PK-16c.

## 8. Entscheidung nach Review Runde 2 (12.11.2026, ersetzt §7)

Review Runde 2 (`.local/reviews/pk16c-review-2.md`): Runde-1-Befunde behoben, kein Einbrennen bei Schritten von 10
bis 100 Pixeln und Haltezeiten bis 30 s, L/M und Referenzen in Ordnung, R1 phantomfrei. **Ein neuer Befund HOCH,
berechtigt:** K′ verschluckt getrennte, parallele Folgedarts dicht neben einem Altdart (3-Pixel-Dart 5 mm neben einem
5-Pixel-Dart: tolerante Flächen 12 / 0 / 0; vor PK-16c ein Treffer). Die in §7 dokumentierte Grenze trägt nicht; die
Begründung dort nannte zudem die falsche Bezugsgröße (gegen den vorherigen Stand liegt die kleinste Kamerafläche
echter Folgedarts bei 58 bzw. 2 Pixeln, nur die stärkste Kamera liegt über 1.255).

**K′ ist verworfen und entfernt.** Vor der Trefferauswertung steht kein Schalter mehr; für alles, was erscheint, gilt
unverändert das Verhalten von `03b8332`. `test_02` verlangt wieder für alle Folgedarts einen Treffer, der Reviewfall
aus Runde 2 ist als `test_02b` ergänzt.

**Bekannte Grenze, wie vor PK-16c:** Ein plötzlicher Lagesprung ab 0,7 px bei steckenden Darts ohne neuen Dart kann
einen Zusatztreffer (0,7 bis 1,0 px) oder `UNBEKANNT` (1,5 px) erzeugen. Im Hand-Datensatz kommt das einmal vor
(`0008_P02-02-before`). Der Treffer ist in der Oberfläche sichtbar und entfernbar. Die drei betroffenen Fälle von
`test_05` sind `xfail(strict)`. Leeres Board mit Sprung, Entnahme mit Sprung und Dart mit Sprung sind nicht betroffen.

**Folgearbeit PK-16g:** Lage und Helligkeit zwischen letztem Stand und aktuellem Bild schätzen (Phasenkorrelation) und
vor der Differenz ausgleichen; danach die unveränderte Trefferauswertung. Das behebt den Sprung, ohne dünne Folgedarts
zu gefährden, ändert aber die Eingabe der eingefrorenen Auswertung und braucht deshalb Datensatzvergleich und
Sicherheits-Sweep. Nicht Teil von PK-16c.
