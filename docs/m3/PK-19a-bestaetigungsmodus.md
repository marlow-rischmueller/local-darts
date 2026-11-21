# PK-19a: Bestätigungsmodus (Testmodus)

Stand 20.11.2026, Implementierung Sonnet High; Runde 2 (Nachbesserung nach Review 1, 10 Befunde); Runde 3 (E-45-Ursachenanalyse nach Review 2, Invarianten I-A/I-Z/I-S, §5); Runde 4 (Nachbesserung nach Review 3, §6) ungeprüft. Ziel: Für die nächste Aufnahmesitzung (PK-19)
entsteht je Dart eine belastbare Wahrheit, ohne Spielregeln, Korrekturregeln oder Persistenz des Spiels zu ändern.
Der Modus ist **standardmäßig aus**, wird je Spiel eingeschaltet und blockiert das Spiel nie.

## 1. Bedienung

Im Spielbildschirm gibt es unter den Aktionen den Bereich **Testmodus / Bestätigung**.

1. Kontrollkästchen **Testmodus aktiv** einschalten. Erst danach erscheinen die Eingaben.
2. **Wurfart** (Wurf oder handplatziert) und **Dartmodell** (Freitext mit Vorschlägen schwarz/silber) wählen. Die Angabe gilt
   ab dem nächsten Dart und bleibt, bis sie geändert wird. Wird sie als Erstes gesetzt, gilt sie auch für bereits
   gebuchte Darts davor (Rückwärtsfüllung bis zum ersten Dart). Bei Wechsel von Wurf auf Hand oder von Schwarz auf Silber
   umstellen, bevor der nächste Dart gebucht wird.
3. Je Dart (die letzten 12, auf Wunsch alle) gibt es drei Zustände. Genau einer gilt:
   - **richtig**: Schaltfläche *Richtig* (ausdrückliche Bestätigung des gebuchten Feldes).
   - **korrigiert**: entsteht allein durch die normale Korrektur im Spiel (Ziehen, Pfeiltasten, Zahlenfeld). Das korrigierte
     Feld ist das bestätigte Feld. Bestätigt der Nutzer danach zusätzlich *Richtig*, steht es als richtig mit dem korrigierten Feld.
   - **unklar**: Schaltfläche *Unklar* (Nutzer kann das Feld nicht sicher sagen; zählt nicht als Wahrheit). Bleibt auch nach einer
     späteren Korrektur bestehen (E-50); die Zeile nennt dann zusätzlich das inzwischen geltende Feld („jetzt Feld S1“).
   - Ohne Angabe bleibt der Dart **offen** (keine Wahrheit, nie als richtig gewertet). Jede spätere Korrektur macht eine
     frühere Angabe *richtig* ungültig (Spielverlauf gewinnt, siehe Abschnitt 4).
4. **Spitze setzen**: Schaltfläche am Dart, dann auf die Boardgrafik klicken. Das speichert nur eine Lagemessung des Nutzers
   und bestätigt **kein** Feld. Der Klick erreicht die Korrekturgesten des Boards nicht (Escape bricht ab). *Spitze löschen*
   entfernt die Messung.
5. **Mehrdeutigkeiten (E-48)**: Jede Boardsperre wegen unklarer Kamerazuordnung erscheint automatisch mit Zeit, Spiel,
   Besuch, Spieler und Dart-Nr. Je Fall *Steckte ein weiterer Dart?* mit Ja, Nein oder Unklar beantworten. Zusätzlich gibt es
   *Unklaren Fall melden* (mit Notiz) für Fälle, die der Worker nicht gemeldet hat.
6. Die Zeile *Darts: x richtig, y korrigiert, z unklar, n offen · m Mehrdeutigkeiten (k je 100 Darts)* ist die Schlussansicht;
   *Bestätigungsdaten herunterladen* liefert dieselbe Datei wie die Exportdatei.

## 2. Datenformat

Datei `<data-dir>/confirmations/<match_id>.json` (Datenstamm wie Datenbank und `reports/`, per `--data-dir` konfigurierbar,
außerhalb des Repositorys; atomar geschrieben wie der Spielbericht). Sie wird bei jeder Angabe, bei jeder Spielwirkung
(auch Korrekturen) und beim Serverstart aus der Datenbank neu erzeugt, ist also eine **abgeleitete** Sicht. Schema
`localdarts.pk19a-confirmation/4` (seit Runde 4, §6; /3 seit Runde 3, §5). Pro Datei ein Spiel (ein JSON-Dokument; alle Spiele einer Sitzung liegen nebeneinander).

Wichtige Felder (Beispiel gekürzt, erzeugt mit `build_confirmation`):

```json
{
 "schema": "localdarts.pk19a-confirmation/4", "generated_at": 100.0, "match_id": "beispiel",
 "meta": {"confirmation_mode": true, "throw_mode": "wurf", "dart_model": "schwarz"},
 "darts": [
  {"dart_id": "v0001-d1", "visit_no": 1, "slot": 1, "command_id": "live:b1:1:2",
   "capture": {"run_id": "2026-11-21T180000-000000Z-ab12", "capture_id": "binding-1-seq-2",
               "row_id": "2026-11-21T180000-000000Z-ab12/binding-1-seq-2", "seq": 2, "binding": 1},
   "detected_field": "T20", "final_field": "T20", "verdict": "richtig", "confirmed_field": "T20",
   "replay_truth_class": "bestaetigt", "replay_truth_reason": null,
   "tip_position_mm": [0.4, 103.2], "throw_mode": "wurf", "dart_model": "schwarz"},
  {"dart_id": "v0001-d2", "command_id": "live:b1:1:4", "capture": null, "detected_field": "S5", "final_field": "S1",
   "verdict": "korrigiert", "confirmed_field": "S1", "replay_truth_class": "bestaetigt_feld_korrigiert"}],
 "ambiguities": [
  {"key": "obs:5", "source": "worker", "event_seq": 5, "at": 60.0, "at_iso": "...Z", "match_id": "beispiel",
   "visit_id": "v0001", "visit_no": 1, "player": "Anna", "darts_booked_before": 2, "dart_no": 3,
   "evidence": "kamera_zuordnung_unklar", "note": null, "further_dart": "ja", "capture": null}],
 "counts": {"darts": 2, "richtig": 1, "korrigiert": 1, "unklar": 0, "offen": 0, "entfernt": 0, "ambiguities": 1,
            "further_dart": {"ja": 1, "nein": 0, "unklar": 0, "offen": 0},
            "darts_actual": {"value": "unbekannt", "min": 2, "max": 3, "booked": 2, "unbooked_confirmed": 0,
                             "unbooked_possible": 1, "limit_conflicts": 0},
            "ambiguities_per_100_darts": "unbekannt", "ambiguities_per_100_darts_range": [33.33, 50.0],
            "ambiguities_per_100_booked_darts": 50.0}, "definitions": {"...": "..."}, "limitations": [{"id": "PK-19c"}]
}
```

- `capture` verbindet mit den Aufnahmen: `run_id` und `capture_id` sind die der Capture-Ablage, `row_id` = `run_id/capture_id`
  ist die Zeilen-ID von `pk16j_replay.py`. Der Wert stammt aus `capture_ref` der Live-Bridge (Worker meldet ihn mit dart/board)
  und wird nur gespeichert, wenn der Modus an ist. Ohne Live-Bridge (manuelle Eingabe) ist er `null`. Absolute Pfade werden nie übernommen.
- Zeile je Dart zusätzlich: `dart_rev` (Revision des Darts), `current_field` (aktuelles Feld), `verdict_field` (Feld, auf das sich die Angabe bezog).
  `unklar` nach späterer Korrektur: `verdict: "unklar"`, `current_field` = korrigiertes Feld, `replay_truth_class: nicht_vergleichbar`
  (`nutzer_unklar`); es gibt nie eine Klasse `bestaetigt…` daraus.
- Mehrdeutigkeit zusätzlich: `capture_reason`, `stuck_darts` (Spitzenlagen in mm der zum Zeitpunkt steckenden Darts des Besuchs,
  mit `removed`), `dense_group` (true | false | `"unbekannt"`), `dense_group_darts`. `counts.dense_group` zählt ja/nein/unbekannt,
  `counts.per_dense_group` listet die dichten Gruppen des Endstands mit ihren Fällen (Abstand < 15 mm, Einfachverkettung; Basis
  `dense_basis`, §6). Lage = korrigierte Lage, sonst erkannte Lage, sonst unbekannt; fehlt eine Lage und gibt es kein bekanntes
  dichtes Paar, steht ehrlich `"unbekannt"`.
- **Capture bei Mehrdeutigkeiten (PK-19c, E-51):** Der Vision-Worker erzeugt seit PK-19c bei einer Zuordnungssperre
  (`board=UNBEKANNT`, Beleg aus `live.AMBIGUITY_EVIDENCES` = `kamera_zuordnung_unklar`, abgeleitet aus
  `detection/machine.py::_ambiguous_assignment`) über den bestehenden `_capture_event` eine Capture (Vorher = letzter stabiler
  Stand, Nachher = aktueller Bildsatz, `detection` = Board-Ereignis mit Beleg und `debug.assignment` je Kamera) und sendet
  `capture_ref` mit der Board-Zeile; die Bridge verknüpft sie über `command_id`, der Export zeigt `capture.row_id`
  (`run_id/capture_id`). Andere UNBEKANNT-Belege (`keine_referenz`, `zeitruecksprung`, `bilder_fehlen`,
  `kamera_zeit_ungueltig`, `grosse_abdeckung`, `unklare_aenderung`) lösen keine Capture aus; `referenz_veraltet` hat
  weiterhin seine eigene Board-Capture. Begrenzung: höchstens eine Capture je Sperrepisode (bis zu einer Board-Meldung
  ungleich `UNBEKANNT`, z. B. `LEER`, `reset_visit` oder Leerbild-Austausch `leerbild_neu`, Runde 2) und höchstens `--max-ambiguity-captures` (Vorgabe 100) je Worker-Lauf;
  danach Board-Zeile ohne `capture_ref`, mit additivem Feld `capture_skipped: "ambiguity_capture_limit"` und
  Journal-Eintrag `{"type": "ambiguity_capture_limit", ...}`. `discarded` wie bei den übrigen Board-Captures (Marke 0).
  Schlägt das Speichern der Capture fehl, gilt dasselbe wie für alle Dart- und Board-Captures: Fehler `testdaten`,
  `status.ready=false`, der Worker wertet in diesem Lauf nicht weiter, die Board-Zeile wird nicht gesendet (nur mit
  `--test-data-dir`; Schnittstelle `docs/schnittstellen/PK-08-live.md`, `capture_reason`-Werte in `PK-01-game-core.md` Punkt 5).
  Gründe bei `capture: null`: `worker_capture_limit` (Grenze erreicht), `manuell_ohne_aufnahme` (manuelle Meldung),
  `worker_ohne_capture_referenz` (nur Altdaten vor PK-19c oder Worker ohne `--test-data-dir`). Exportschema unverändert
  (`/4`), da keine Felder hinzukommen, nur ein neuer Grundwert. `pk16j_replay.py` ordnet die Capture als
  `boardzustand_kein_wurf` ein (keine Wahrheit). Grenze: Meldet die Maschine die Sperre nicht (sie ist bereits
  `UNBEKANNT`, z. B. nach `grosse_abdeckung`), entsteht kein Board-Ereignis und damit keine Capture.
- `ambiguities` entstehen aus gespeicherten `BOARD_OBSERVED`-Events, deren Beleg `kamera_zuordnung_unklar` oder
  `mehrdeutig` enthält (PK-16k meldet die Sperre als `board=UNBEKANNT` mit diesem Beleg).
  `dart_no` = bereits gebuchte Darts des Besuchs + 1; bei unbekanntem Besuch sind `visit_id`, `darts_booked_before` und
  `dart_no` `null` (Runde 3). `source` ist `worker` oder `manuell`.
- `replay_truth_class` folgt den Klassen von `pk16j_replay.py` plus neu `bestaetigt` (ausdrücklich bestätigt, Feld unverändert);
  `unklar` ergibt `nicht_vergleichbar` mit Grund `nutzer_unklar`; `offen` ergibt `null`.
- Lagewahrheit nur aus `tip_position_mm` bzw. `corrected_position_mm` (Nutzerklick), nie aus der erkannten Position.

Speicherung: neue Tabelle `annotations` (Schema Version 2) in derselben SQLite-Datei, append-only mit Triggern. Der Spielkern,
die Events und der Spielbericht bleiben unverändert. Details und API: `docs/schnittstellen/PK-01-game-core.md`, Nachtrag PK-19a.

## 3. Adapter für `vision/tools/pk16j_replay.py` (nicht umgesetzt, PK-16k ändert die Datei parallel)

Das Werkzeug kennt die Klasse `bestaetigt` nicht und liest keine Bestätigungsdateien. Nötiger kleiner Adapter:

1. `--confirmations <Ordner>` einlesen (`<data-dir>/confirmations/*.json`, Schema prüfen, Hash in den Lauf-Bericht).
2. Klasse `BESTAETIGT = "bestaetigt"` zu `CLASSES`, `summarize` und `compare_rows` ergänzen.
3. In `associate`/`truth_for`: Das bestehende Verfahren (match_id + command_id + dart_id, nie Zeit/Position) bleibt. Zusätzlich
   in der Bestätigungsdatei die Zeile mit gleicher `command_id` und `dart_id` suchen; `final_field` muss mit dem Berichts-Dart
   übereinstimmen, sonst `bericht_bestaetigung_widerspruch` (nicht vergleichbar). Nur `source == AUTOMATISCH`.
4. Nur wenn der Berichts-Dart nicht korrigiert ist und `verdict == "richtig"`: `truth_class = bestaetigt`,
   `truth = {segment: confirmed_field, position_mm: tip_position_mm, position_kind: "user_tip"|None, tolerance_mm: None}`.
   Korrigierte Darts behalten die vorhandene Behandlung (Feld- oder Lagekorrektur). `unklar`/`offen`: wie bisher
   (`nicht_vergleichbar` bzw. `akzeptiert_unbestaetigt`).
5. Mehrdeutigkeiten: eigene Auswertung (Zähler `ambiguities`, `further_dart`) im Bericht; Verbindung zu Capture-Zeilen über `capture.row_id`.

Bis dahin kann die Datei direkt per `command_id` (`live:<boot>:<lauf>:<seq>` = `command_prefix` + `seq` der Capture-Zeile)
mit den Capture-Zeilen verbunden werden.

## 4. Grenzen und Entscheidungen

- Die Bestätigung ist eine Nutzerangabe, keine unabhängige Ground Truth. *Richtig* durch Klicken ohne genaues Hinsehen
  verfälscht die Wahrheit; die UI trennt deshalb Feldbestätigung und Lagemessung.
- **Veraltete Anzeige:** Jede Angabe `richtig`/`unklar`/`offen` trägt das angezeigte Feld (`shown_field`) und die Revision des
  Darts (`dart_rev`). Weicht der Serverstand ab (z. B. parallele Korrektur), lehnt der Server mit `anzeige_veraltet` ab und
  speichert nichts; die Oberfläche lädt neu und zeigt „Die Anzeige war veraltet und wurde neu geladen. Bitte den Dart erneut prüfen.“
- **Reihenfolge:** Exporte sind je Spiel serialisiert und schreiben den frisch gelesenen Datenbankstand; nach einer
  Capture-Verknüpfung wird die Datei neu geschrieben. Die Oberfläche verwirft Leseantworten, die vor einem Schreibvorgang
  gestartet wurden (Generationszähler), und holt sie nach (I-A, §5). Jede Änderung des Dokuments wird über seine Version
  erkannt (§6). Beim Ausschalten des Testmodus und beim Zuklappen des Bereichs endet der Spitzenmodus sofort.
- **Veraltung:** Jede Annotation speichert `event_seq` (letzter Spielevent beim Schreiben). Eine Korrektur, Rücknahme,
  Entfernung oder Wiederherstellung desselben Darts nach der Angabe macht die Angabe *richtig* ungültig; der Spielverlauf gilt.
  *Unklar* bleibt bestehen (E-50), auch wenn das Feld später korrigiert wurde.
- Die Annotationen sind pro Spiel (`match_id`). Der Modus wird je Spiel gesetzt; es gibt kein globales Gedächtnis zwischen Spielen.
- Kein Ersatz für Aufnahmen: `capture` ist nur gesetzt, wenn die Live-Bridge die Referenz gemeldet hat und der Modus an war.
- Rückwärtsfüllung der Meta-Angaben (erste Angabe gilt auch für frühere Darts) kann Darts vor dem Einschalten falsch
  beschriften. Deshalb Modus vor dem ersten Wurf einschalten.
- Nicht enthalten: Eingabe beim Spielstart (Kontrollkästchen im Startformular), Mehrfachauswahl, Sammelbestätigung.
- Schreibfehler der Exportdatei (z. B. Platte voll) lassen die Angabe in der Datenbank bestehen; die Antwort meldet
  `export_saved: false`, beim nächsten Start wird die Datei neu erzeugt.

## 5. Runde 3: Invarianten statt Einzelkorrekturen (E-45, nach Review 2)

Ursache der wiederkehrenden Befundklassen: Die Runden 1 und 2 behoben einzelne Reproduktionen. Drei Grundmuster blieben:
Aktualisierungsauslöser wurden **gefiltert** statt vorgemerkt (UI), fehlende Information wurde zu **0/false** (Zählung),
und die Versionsprüfung war **nachsichtig und lief auf der Schreibverbindung** (Schema). Runde 3 legt je Klasse eine Invariante
fest und prüft sie mit dauerhaften Tests.

- **I-A (Oberfläche):** Nach jeder Ruhephase zeigt der Bereich einen Serverstand, der jünger ist als jede beobachtete
  Spieländerung und jeder eigene Schreibvorgang. Änderungen werden nie verworfen, sondern als „Nachladen geschuldet“
  vorgemerkt (`createSync` in `confirmation.js`): während eines Schreibvorgangs, nach überholter Leseantwort, nach
  Netzfehler und nach abgelehntem oder unbekanntem Schreibergebnis. Auslöser ist die angezeigte Spielrevision
  (`#game[data-revision]`, gesetzt von `app.js`); veraltet ist das Dokument, wenn `match.revision` kleiner ist.
  Kein Modusfilter mehr (ein anderes Gerät kann den Testmodus eingeschaltet haben), Drosselung statt Entprellung.
  Angaben sind beim Klick an ihr Spiel gebunden; die Antwort eines alten Spiels ersetzt nie das angezeigte.
  Zugeklappter Bereich beendet den Spitzenmodus.
- **I-Z (Zählung):** Jede Zahl oder Gruppierung ist belegt oder ausdrücklich `"unbekannt"` mit Spanne bzw. Grund.
  Bezugsgröße der Quote sind die **tatsächlichen Darts** (`counts.darts_actual`: gebuchte plus bestätigte, nicht gebuchte
  weitere Darts; Antwort „ja“ ist belegt nicht gebucht, wenn danach im Durchgang nie ein Dart gebucht wurde (auch kein später
  entfernter, Runde 5), sonst offen; höchstens 3 Darts je Durchgang). `ambiguities_per_100_darts` ist bei offener Bezugsgröße `"unbekannt"` mit
  `ambiguities_per_100_darts_range`; `ambiguities_per_100_booked_darts` bleibt zum Vergleich. Neu je Mehrdeutigkeit:
  `further_dart_booked` (false | null | `"unbekannt"`), `dense_group_reason`; `dense_group` ist false nur bei Antwort „nein“
  und vollständig bekannten Lagen. Neu in `counts`: `dense_groups` und `ambiguities_in_dense_groups` als Spannen,
  `ambiguities_per_dense_group(_range)`. Je Dart `meta_source` (`angegeben` | `rueckwirkend` | null). Alle Begriffe stehen
  maschinenlesbar unter `definitions`, die offene Capture-Lücke unter `limitations` (PK-19c, E-51).
- **I-S (Schema):** Nur die Versionen `"1"` und `"2"` (kanonischer Text, keine führende Null, kein Vorzeichen oder
  Leerzeichen) werden geöffnet, gesichert oder als Sicherung bestätigt. Geprüft wird vor jeder Änderung über eine
  **nur lesende** Verbindung (`EventStore._precheck`), damit eine abgelehnte Datei samt WAL byte-identisch bleibt (kein
  Checkpoint). `create_backup` lehnt eine nicht unterstützte Quelle vor dem Kopieren ab; `verify`/`restore` lehnen eine
  Sicherung mit nicht unterstützter Version ab.

## 6. Runde 4: Nachbesserung nach Review 3

- **I-A, Eingaben (Befund 1):** Neuzeichnen ersetzt nie Knoten, auf denen gerade gezeigt, getippt oder fokussiert wird.
  Listen werden abgeglichen (Schlüssel `data-key`, vorhandene Knoten bleiben), Schaltflächen werden während eines
  Schreibvorgangs nicht gesperrt (Angaben laufen ohnehin nacheinander), Kästchen und Felder behalten während eines
  Schreibvorgangs den Wert des Nutzers. Vorher ersetzte das `change` beim Verlassen des Modellfelds die Schaltflächen
  zwischen Drücken und Loslassen; „Richtig“, „Unklar“, „Spitze setzen“ und das Kästchen gingen lautlos verloren, und nach
  einer Antwort per Tastatur fiel der Fokus auf die Seite. Eine Angabe nimmt die beim Klick angezeigte Zeile.
- **I-A, Auslöser (Befund 3):** Der Server liefert eine **Dokumentversion** (letzte Event-Seq und letzte Annotations-Seq
  des Spiels): Antwortkopf `X-LocalDarts-Confirmation-Version` bei GET und POST sowie die billige Abfrage
  `GET /api/matches/{id}/confirmation/version`. Die Oberfläche prüft sie bei jedem Neuzeichnen des Spielbildschirms und
  im Sekundentakt, solange der Bereich offen oder der Testmodus an ist, und lädt bei Abweichung nach. Damit erscheinen
  auch eine weitere Sperrmeldung ohne Revisionssprung (`BOARD_OBSERVED` bei schon unbekanntem Board), Angaben anderer
  Geräte und Aufnahme-Verknüpfungen. Ohne Testmodus und zugeklappt fragt der Sekundentakt nichts ab (jede
  Spieländerung löst dagegen eine Abfrage aus, siehe §7, Punkt 1).
- **I-Z, eine Basis (Befund 2):** `dense_basis` = gebuchte, im Endstand nicht entfernte Darts eines Durchgangs mit
  Endlage (korrigiert, sonst erkannt). Nenner `dense_groups` = dichte Gruppen des Endstands; Zähler
  `ambiguities_in_dense_groups` = Mehrdeutigkeiten, zu deren Zeitpunkt mindestens zwei Darts einer solchen Gruppe steckten
  (`dense_group` true), max zusätzlich „unbekannt“, sofern im Durchgang eine Gruppe möglich ist. Jeder gezählte Fall liegt
  in genau einer gezählten Gruppe; `per_dense_group` listet alle bekannten Gruppen des Endstands, auch ohne Fall. Entfernte
  Darts gehören nie dazu und stehen in `stuck_darts` mit `removed: true`. Vorher zählte der Zähler Gruppen mit später
  entfernten Darts, der Nenner nicht (Quote 1,0 ohne Beleg).
- **NIEDRIG:** `darts_actual` hält die Obergrenze 3 je Durchgang auch für `min`; eine Antwort „ja“ bei drei gebuchten Darts
  steht in `darts_actual.limit_conflicts`. Hinweise einer Nutzerhandlung bleiben stehen, bis der Nutzer erneut handelt;
  ein automatisches Nachladen löscht nur Lesefehler. Formatversion `/4` (geänderte Bedeutung von `per_dense_group` und
  `ambiguities_in_dense_groups`, neue Felder `dense_basis`, `removed`, `limit_conflicts`).

## 7. Runde 5: Nachbesserung nach Review 4 (sechs NIEDRIG)

1. **Abfrage bei Spieländerung (NIEDRIG 1), Doku korrigiert:** Ohne Testmodus und zugeklappt fragt nur der Sekundentakt nichts
   ab. Jede Spieländerung (Neuzeichnen des Spielbildschirms, gedrosselt auf 300 ms) löst dagegen einen vollen
   `GET /confirmation` bzw. die Versionsabfrage aus, auch bei ausgeschaltetem Modus und zugeklapptem Bereich. Das Weglassen
   wurde probiert und verworfen: Es verletzt I-A, denn ein anderes Gerät kann den Testmodus einschalten, und die Anzeige
   muss ihn mit der nächsten Spieländerung zeigen (`test_mode_switched_on_elsewhere_appears_with_the_next_game_change`,
   Review 3 Befund 3; der Block `confirm-body` und die Spitzenmarken am Board sind auch bei zugeklapptem Bereich im DOM).
   Die Last ist gering (je Spieländerung ein Lesezugriff). Belegt in `test_confirmation_browser_review5.py`.
2. **Backoff (NIEDRIG 2):** Je Tab läuft höchstens eine Leseanfrage (Version oder voller GET, `createReadGate`); solange
   eine läuft, auch hängend bis zur Zeitüberschreitung von 8 s, beginnt keine neue, ein abgewiesenes Nachladen folgt nach
   deren Ende. Nach Lesefehlern verdoppelt sich die Wartezeit von 1 s bis höchstens 10 s (`createBackoff`, gilt für Takt
   und automatisches Nachladen), nach einem Erfolg gilt wieder 1 s.
3. **Export blockiert nie (NIEDRIG 3):** `Confirmations.export`, `save` und `rebuild_all` fangen jede Ausnahme, protokollieren
   sie und markieren den Export als veraltet (`stale`); der nächste Export versucht es erneut. `Matches._publish` hat eine
   zweite Sicherung. Spielkommando, Hub-Veröffentlichung und Spielstand bleiben unberührt; `POST /confirmation` meldet
   `export_saved: false`.
4. **Fokus (NIEDRIG 4):** Der Abgleich entfernt überzählige Knoten vor dem Einfügen; ein mittlerer entfernter Dart lässt den
   Fokus eines anderen Darts unberührt. Hatte der entfernte Dart selbst den Fokus, geht er auf dieselbe Schaltfläche des
   Nachbarn.
5. **Kästchen (NIEDRIG 5):** Das Kästchen zeigt den Wunsch des Nutzers, bis sein Schreibvorgang beendet ist.
6. **Entfernen bei `darts_actual` (NIEDRIG 6):** `further_dart_booked` ist nur `false`, wenn nach der Meldung im Durchgang nie
   ein Dart gebucht wurde, auch kein später entfernter; sonst `"unbekannt"`. `unbooked_confirmed` zählt den Fall dann nicht,
   `max` weiterhin. Formatversion bleibt `/4` (keine neuen Felder, nur die Definition ist genauer).

## 8. Runde 5b: Nachprüfung (MITTEL I-A, NIEDRIG)

- **Hängende Leseanfrage (MITTEL):** Das Lesetor wies ein Nachladen ab, bis die hängende Anfrage nach 8 s endete (plus
  Backoff): Die Anzeige blieb bis etwa 10,5 s veraltet, und `test_stale_display_is_rejected_reloaded_and_explained` schlug
  sporadisch fehl (Ursache: Wartezeit des Tests 10 s gegen Timeout 8 s plus Backoff 2 s). Jetzt:
  Nutzergetriebenes Nachladen (nach eigenem Schreibvorgang, Ablehnung, `anzeige_veraltet`, Aufklappen) löst die laufende
  Leseanfrage ab und übernimmt das Tor (`supersede`, die Antwort der abgelösten Anfrage wird verworfen, die Generationslogik
  bleibt). Ein Ereignis aus dem Spielzustand wartet höchstens bis die laufende Anfrage 1,5 s alt ist und löst sie dann ab
  (Anzeige also nach etwa 1,6 s aktuell, Schranke im Test 3,5 s). Lese-Timeout 3 s (Schreiben weiter 8 s); der erste
  Timeout in Folge kostet keinen Backoff-Aufschlag. Nachladen nach Spielereignissen ist nicht mehr durch den Backoff
  gedrosselt (nur 300 ms), der Backoff gilt für den Sekundentakt.
- **Ableitung scheitert nach dem Commit (NIEDRIG):** `POST /confirmation` antwortet 200 mit `confirmation: null`,
  `export_saved: false`, `notice: "gespeichert_anzeige_wird_nachgeladen"` statt 500. Die Oberfläche meldet „Gespeichert, die
  Anzeige wird nachgeladen.“ und lädt nach.

## 9. Runde 6: Spielgetriebene Versionsprüfung ohne Lesebackoff (I-A)

Die Aussage aus §8 galt noch nicht für `gameChanged` ohne Revisionssprung: `scheduleCheck` benutzte weiterhin
`retryDelay` und verzögerte dadurch auch das Vormerken einer Stillstandsablösung. Die unabhängige Reviewer-Probe
ist jetzt als `test_game_change_same_revision_hang_after_backoff` in `test_confirmation_browser_review6.py` enthalten.

Verbindliche Regel: Ereignisgetriebene Prüfungen und Nachladen werden höchstens um `REFRESH_DELAY_MS` (300 ms)
gedrosselt, unabhängig vom Lesebackoff. Eine laufende Leseanfrage wird wie bisher vorgemerkt (`again`/`armStall`)
und bei Stillstand ab `STALL_MS` (1,5 s) abgelöst; dringendes Nachladen nach Nutzerhandlungen übernimmt sofort.
Nur der periodische Sekundentakt und Wiederholungen nach Fehlern ohne neues Ereignis nutzen den unveränderten
Backoff von 1 bis 10 s. `scheduleCheck` verwendet nun ebenfalls 300 ms; die danach unbenutzte Funktion `retryDelay`
entfällt. Keine zusätzliche Zustandsvariable oder Ausnahme nötig.

Vollständige Einordnung der Aufrufstellen in `confirmation_ui.js` (Funktionsnamen statt verschiebbarer Zeilennummern):

| Aufrufstelle | Einordnung | Zeitsteuerung |
|---|---|---|
| `gameChanged` → `refresh` bei erstem Rendern/Spielwechsel | ereignisgetrieben | sofort, sonst Vormerken/Stillstandsablösung |
| `gameChanged` → `scheduleRefresh` bei neuer Revision, Schuld oder Schreiben | ereignisgetrieben | höchstens 300 ms; beim Schreiben geschuldet |
| `gameChanged` → `scheduleCheck` → `check(true)` bei gleicher Revision | ereignisgetrieben | höchstens 300 ms; laufendes Lesen vormerken/Stillstandsablösung |
| `scheduleRefresh` → `refresh` | ereignisgetriebener bzw. nach Versionsabweichung geschuldeter Folgeschritt | höchstens 300 ms |
| `readEnded` → `scheduleRefresh` bei `again` | vorgemerkter Folgeschritt eines Ereignisses | höchstens 300 ms; kein selbständiger Fehlerretry |
| `armStall` → `refresh` | vorgemerkter Folgeschritt eines Ereignisses | Stillstandsgrenze, kein Backoff |
| `check` → `scheduleRefresh` bei Versionsabweichung | Folge einer erfolgreichen Ereignis- oder Taktprüfung | höchstens 300 ms; Erfolg setzt Backoff zurück |
| `send` → `refresh(..., true)` | ereignisgetrieben: eigener Schreibvorgang, Ablehnung einschließlich `anzeige_veraltet`, Modus an/aus | sofort und laufendes Lesen ablösen; vollständige erfolgreiche POST-Antwort aktualisiert direkt |
| `init`, Panel-`toggle` → `refresh(..., true)` | ereignisgetrieben: Aufklappen | sofort und laufendes Lesen ablösen; beim Schreiben geschuldet |
| `init` → erstes `refresh` | Initialereignis | sofort |
| `init`, `setInterval` → `refresh` bei Spielwechsel | periodisch entdeckter Spielwechsel | Backoff des Takts; beobachtetes Rendern nutzt unabhängig `gameChanged` |
| `init`, `setInterval` → `check()` | periodisch, einschließlich Wiederholung nach Lesefehler ohne neues Ereignis | Backoff 1–10 s, Takt 1 s |
| `retryDelay` | entfernt | zuvor ausschließlich im ereignisgetriebenen `scheduleCheck` verwendet |

Die neuen Browserfälle bauen jeweils drei HTTP-500-Lesefehler auf, lassen danach eine Leseanfrage hängen und
prüfen die Anzeige innerhalb von 3,5 s: Spieländerung ohne/mit Revisionssprung, Ablehnung, eigener Schreibvorgang
mit Erfolg ohne Dokument, Aufklappen und Modus an. Eine separate Gegenprobe begrenzt den periodischen Takt bei
dauerhaftem HTTP 500 auf höchstens sechs Leseanfragen in zwölf Sekunden. Bestehende Tests bleiben unverändert.

Aktuell gemessen am 21.11.2026 (simulierte Serverereignisse, echter Edge; keine Hardware):

- Rot auf JS-Stand `6f4b556`: Reviewer-Probe **8,308 s**, Schranke 3,5 s verletzt (`red.txt`). Der erste Lauf hatte
  zusätzlich einen Vorbereitungsfehler im Modus-an-Test (Mehrdeutigkeitsmeldung bei Modus aus: erwartbares HTTP 409).
  Nach Umstellung dieser Vorbereitung auf zulässige Metadaten besteht dieser Fall bereits auf dem Ausgangsstand
  (`red-mode.txt`); kein Bestandstest wurde geändert.
- Grün: ohne Revisionssprung **1,565 s**, mit Revisionssprung **1,531 s**, Ablehnung **0,056 s**, eigener Schreibvorgang
  **0,057 s**, Aufklappen **0,057 s**, Modus an **0,055 s**; periodisch **3 Anfragen / 12 s** bei HTTP 500 (`green6.txt`).
- Browserdateien einzeln grün: Runde 6 **7**, 5b **3**, 5 **2 × 7** hintereinander, 4 **8**, 3 **7**, 2 **3 × 5**
  hintereinander, Basis **7** = **61 Testausführungen**. Vor jedem Dateistart mindestens **9,02 GB RAM** frei.
- Node `app/tests/ui/confirmation*.test.mjs`: **30 grün** (`node.txt`). Python einzeln: Review 5b **2**, Review 5 **7**,
  Review 4 **170**, statische UI **28** = **207 grün**. Alle beauftragten Grünläufe zusammen **298 Testausführungen**.

Rohbelege: `.local/pk19a-r6/` im Hauptprojekt, Browser `green6.txt`, `green5b.txt`, `green5-1.txt`, `green5-2.txt`,
`green4.txt`, `green3.txt`, `green2-1.txt` bis `green2-3.txt`, `green-base.txt`; Python jeweils `<Testdatei>.txt`.
Verwendet wurde der Runner der Nachprüfung 5b mit auf diesen Belegordner begrenzter Testdatenstamm-Ausnahme;
Produkt-Datenstammschutz unverändert. Alle Tests seriell, je Test nur ein eigener Edge-Prozessbaum.

Status: Implementierung, unabhängiges Review ausstehend.

## 10. Runde 7: Begrenzte serverseitige Leserouten (I-B)

**Invariante I-B:** Bestätigungs-Lesepfade belegen serverseitig höchstens `MAX_CONFIRMATION_READS = 2`
Worker-Threads gleichzeitig und warten nie unbegrenzt auf Zulassung oder den Store-Lock. Ein Browserabbruch beendet
eine bereits laufende synchrone Serverfunktion nicht. In Nachprüfung 6 erschöpfte eine kontrolliert hängende
`Confirmations.version` deshalb nach rund 62 s die 40 Arbeitsplätze des allgemeinen Threadpools; Spielkommandos
liefen anschließend in den Timeout. Das ist eine Fehlerinjektion, kein beobachteter Hänger im Normalbetrieb.

Ein gemeinsames `threading.BoundedSemaphore(2)` je `Confirmations`-Instanz begrenzt beide HTTP-Leserouten über
`read_slot`, unabhängig von Spiel und Browser. Erwerb ausschließlich mit `acquire(blocking=False)`, vor dem Aufruf
von `version` bzw. `versioned`. Ohne Platz antwortet die Route sofort und ohne Datenbankzugriff mit HTTP 503,
`{"status":"busy"}`, `Retry-After: 1` und `Cache-Control: no-store`. Einmal erworbene Plätze werden in `finally`
freigegeben, auch bei Fehlern; bei einer tatsächlich hängenden Methode bleibt nur deren eigener Platz belegt.
Interne Exporte und Schreibpfade erwerben keine Leseplätze und warten deshalb nie auf dieses Semaphor.

Beide Lesemethoden erwerben den vorhandenen RLock über den gemeinsamen Kontext `_read_lock` mit
`acquire(timeout=READ_LOCK_TIMEOUT_S = 1.0)`. Ablauf der Frist ergibt dieselbe 503-Antwort; ein erworbener Lock wird
in `finally` freigegeben. SQL-Abfragen, Schreibsperren, Spielkommandos und der globale Threadpool bleiben unverändert.
Die UI zählt 503 `busy` als Lesefehler für den periodischen Backoff, zeigt dafür aber nicht „Bestätigungsdaten nicht
lesbar.“. Versionsabfragen behandelten 503 bereits ohne Meldung. Ereignisgetriebene Prüfungen bleiben unabhängig
vom Backoff auf höchstens 300 ms gedrosselt (Runde 6); bestehende Nutzerhinweise bleiben erhalten.

**Grenze:** Eine beliebig hängende Python-Funktion wird damit nicht beendet; höchstens zwei solche HTTP-Leser
bleiben belegt. Hängt eine Funktion **innerhalb** des Store-Locks, warten auch Spielkommandos auf diesen Lock.
Dieser gemeinsame Lock bestand vor PK-19a; die Auflösung eines solchen Hängers ist nicht Gegenstand dieser Runde.
Die Ein-Sekunden-Frist begrenzt den Erwerb des Locks, nicht die Laufzeit einer Funktion nach erfolgreichem Erwerb.

Neue Regressionen: `test_confirmation_review7.py` prüft 20 parallele Leser über beide Routen und verschiedene
Spiele (höchstens zwei aktive, 18 schnelle 503 unter 0,5 s), Spielansicht und Kommando unter 1 s, Rückkehr zu 200,
Lock-Timeouts und Freigabe nach Fehlern. `test_confirmation_browser_review7.py` übernimmt die echte
Review-6-Serverdruckprobe mit zwölf Sekunden häufigem Neuzeichnen gleicher Revision statt 60 Sekunden und prüft
zusätzlich stille Erholung nach 503 für Versions- und Dokumentabruf. Beide Dateien werden vor der Implementierung
gegen `47674ed` rot ausgeführt; Bestandstests bleiben unverändert.

Aktuell gemessen am 21.11.2026 (simulierte Hänger und Serverereignisse, echter Edge; keine Hardware):

- Rot auf `47674ed`: Python **4 fehlgeschlagen, 2 bestanden** (`red-python.txt`); beide Lastfälle erreichten
  **20 gleichzeitig aktive Leser**, kein schneller 503. Beide Lock-Fälle warteten **3,012/3,014 s** bis zur
  Testfreigabe und antworteten 200. Browser **2 fehlgeschlagen, 1 bestanden** (`red-browser.txt`): nach zwölf Sekunden
  **8 aktive Serverleser**, außerdem unerwünschte Meldung „nicht lesbar“ beim Dokumentabruf mit 503 `busy`.
- Grün neue Python-Datei **6** (`green-python.txt`): beide Lastfälle höchstens **2 aktive Leser**, jeweils **18
  schnelle 503 unter 0,5 s**, Spielansicht **3,0/3,1 ms**, Kommandos **10,5/8,2 ms**; Lock-Timeouts nach
  **1,005/1,011 s** mit 503 und anschließender Rückkehr zu 200. Fehlerfälle verlieren keine Leseplätze.
- Grün neue Browserdatei **3** (`green-browser.txt`): zwölf Sekunden Druck mit höchstens **2 Serverlesern**,
  **30 busy-Antworten**, browserseitig höchstens ein Leser; Spielansicht **2,7 ms**, Kommando **14,3 ms**.
  Beide 503-Erholungsfälle ohne „nicht lesbar“-Meldung bestanden.
- Browser-Bestand einzeln: Runde 6 **7**, 5b **3**, 5 **7**, 2 **2 × 5** hintereinander, Basis **7**.
  Runde-6-Probe ohne Revisionssprung **1,552 s**, mit Revisionssprung **1,516 s**, beide unter 3,5 s.
  Zusammen mit der neuen Datei **37 grüne Browser-Testausführungen**; vor allen Browserdateistarts mindestens
  **9,10 GB RAM** frei (`green6.txt`, `green5b.txt`, `green5.txt`, `green2-1.txt`, `green2-2.txt`, `green-base.txt`).
- Node `confirmation*.test.mjs` **30 grün** (`node.txt`). Python-Bestand einzeln: Confirmation-API **17**, Review 5b
  **2**, Review 5 **7**, Review 4 **170**, Server-API **86**, Security **84**, statische UI **28**; einschließlich neuer
  Python-Datei **400 grün** (jeweils `<Testdatei>.txt`). Alle angeforderten Grünläufe zusammen **467 Testausführungen**.

Belege unter `.local/pk19a-r7/` im Hauptprojekt. Runner der Nachprüfung 6 mit ausschließlich auf diesen Belegordner
begrenzter Testdatenstamm-Ausnahme; Produkt-Datenstammschutz unverändert. Tests seriell, höchstens ein eigener
Edge-Prozessbaum gleichzeitig. Keine Vision-, Hardware- oder Gesamtsuite.

**DECISIONS-Vorschlag für den Manager:** I-B verbindlich aufnehmen: gemeinsame, nicht blockierende Zulassung von
höchstens zwei HTTP-Bestätigungslesern je `Confirmations`-Instanz; Erwerb des Store-Locks höchstens eine Sekunde;
Überlast/Lock-Timeout als 503 `busy` mit Wiederholungs- und Cache-Headern; UI mit periodischem Backoff und weiterhin
zeitnahen Ereignisprüfungen. Grund: Browserabbrüche beenden synchrone Serverarbeit nicht und dürfen den allgemeinen
Threadpool nicht erschöpfen. Verworfen: nur Browser-Backoff erhöhen (verletzt I-A), unbegrenztes Warten auf einen
Leseplatz, Änderung des globalen Threadpools oder Abbruch beliebiger Python-Threads. Reversibel auf Feature-Branch;
Grenze: Hänger innerhalb des gemeinsamen Store-Locks bleiben außerhalb des Umfangs. `docs/DECISIONS.md` wird
ausschließlich vom Manager gepflegt und wurde hier nicht geändert.

Status: Implementierung, unabhängiges Review ausstehend.
