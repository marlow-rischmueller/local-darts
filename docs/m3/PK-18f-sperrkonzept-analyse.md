# PK-18f: Sperrkonzept – Ursachenanalyse (Teil 1, Manager)

Stand 21.11.2026. Auftrag E-61 (1): vor jeder Zustandslogik Ursachen, Zustandsübergänge, Gegenbeispiele und Abnahmekriterien.
Dieser Teil enthält die belegten Ursachen der beiden Startsperren aus Live-Test 1. Zustandsmodell, Gegenbeispiele und
Abnahmekriterien folgen in Teil 2 (Designsession, unabhängig geprüft) vor der Implementierung.

## Sperre 18:38 (Lauf `2026-11-21T173819-673872Z-9df2c982…`)
- Ablauf: Worker `_arm` (`live.py`) baut den Automaten und setzt mit `machine.set_empty_reference(frames)` den **ersten
  vollständigen Bildsatz** als Leer-Referenz, als Basis und als Vergleichsbild (`machine.py:196`). Geprüft werden vorher nur
  Frische, Bildinhalt-Identität (Merkmalsabgleich, `identity_method: bildinhalt`, Drift < 1 px) und Kompensation.
- S15 lieferte in den ersten ~6 s farbstichige Bilder (Weißabgleich nach Kamerastart; `before-S15` Mittel 175,6 gegen 167,1).
  Die **Referenz selbst war damit falsch**. Danach weicht jedes normale Bild großflächig ab: `_evaluate` → `grosse_abdeckung`
  (S15 51 792 px, S16/S20 ≈ 0) → `UNBEKANNT`. `_near_empty` vergleicht gegen dieselbe falsche Referenz und wird nie wahr →
  kein `referenz_bestaetigt`, keine Selbstheilung. Einziger Ausweg: Leerbild neu aufnehmen (Nutzer).
- Kernursache: **Referenz ohne Plausibilisierung gegen die Kalibrierreferenz und ohne Einregelwartezeit.** Gleichmäßige
  Farb-/Helligkeitsänderung wird nicht von einer Abdeckung unterschieden.

## Sperre 19:06 (Lauf `2026-11-21T190130-837745Z-9975609926324fc9810d24d9d228c615`)
- Ablauf: Server mit PATH ohne Git um 19:01 gestartet; Worker `hello` 19:01:30, bereit 19:01:37 **ohne Spielbindung**
  (`binding = 0`). Erst um 19:06:25 kam `reset_visit` (Bindung 1). Danach **kein** Board-Ereignis bis zur manuellen
  Leerbildaufnahme 19:07:18.
- Code: Der Automat bestätigt LEER schon vor der ersten Bindung (kein Ereignis wird gesendet, Bindung 0). Bei Bindung 1
  ruft `reset_visit` → `_rebase` → `self._board` bleibt LEER, `confirmed_empty` bleibt wahr → kein neues
  `referenz_bestaetigt` aus dem Automaten. `_resend_leer` (`live.py:935`) würde es nachliefern, schließt aber genau diesen
  Fall aus: „Vor der ersten Marke unterdrücktes LEER wird beim ersten Binden nicht nachgeliefert“
  (`not untrusted and leer_binding is None and rebinds <= 1`, seit PK-08b `520aecb`). Die App wartet auf LEER und zeigt
  „Automatik gesperrt“.
- Vergleich Lauf `2026-11-21T184346…`: dort kam die Bindung vor dem ersten bestätigten LEER → LEER wurde regulär gemeldet.
- Kernursache: **Reihenfolgeabhängigkeit Bereitschaft ↔ erste Bindung.** Mit PK-18a (Worker läuft über Spiele hinweg) wird
  „bereit ohne Bindung“ der Normalfall – die Regel muss in 1.3 neu entschieden werden (warum PK-08b sie einführte, ist in
  Teil 2 zu klären; vermutlich Schutz davor, ein vor der Bindung bestätigtes LEER einem neuen Spiel zuzuschreiben).

## Unterscheidung für Teil 2 (Vorgabe E-61)
- **Leer verifiziert:** frische Bilder aller Kameras, Identität bestätigt, ruhig über Mindestdauer, Abgleich gegen eine
  plausibilisierte Referenz (Kalibrierreferenz nach Helligkeits-/Farbausgleich) ohne Restobjekt in den erforderlichen Sichten.
- **Bekannter Spielzustand:** Darts dieses Durchgangs bekannt, Board nicht leer; Entnahmen/Teilentnahmen verfolgt.
- **Unbekannt:** alles andere; bleibt kontrolliert gesperrt mit verständlicher Wiederherstellung.
- Gegenbeispiele, die Teil 2 abdecken muss: Hand ruhig auf dem Board (B5), steckender Dart beim Kamerastart, Dart nur in einer
  Sicht, Farbstich nur einer Kamera, langsame Helligkeitsdrift, Lichtring an/aus, Bindung während Bewegung, Kameraausfall
  während Bestätigung, unverändertes Bild nach Sperre (beweist nichts).


# Teil 2: Referenz-, Sperr- und Sitzungskonzept (Codex High, read-only, 21.11.; Manager-Bewertung am Ende)

Quelle: `.local/reviews/pk18f-design-1.md` (Session `01a1ffbc-c764-78d1-96ff-8e8f0829c08c`), unverändert übernommen ab Abschnitt „Arbeitsstand“.

**Arbeitsstand und Nachweisgrenzen**

Analysierter Branch: `feature/mvp-auto-x01`. Während der Analyse wechselte HEAD durch einen fremden Dokumentationscommit von `0444e64` auf `988ab51`; betroffen war ausschließlich `docs/HANDOFF.md`. Die untersuchten Implementierungsdateien blieben dabei unverändert.

Ausgeführt wurden ausschließlich Lesezugriffe, Bildansichten und Bildberechnungen im Speicher. Keine Dateien geschrieben, keine Testsuite ausgeführt, keine Kameras geöffnet.

Verbindliche Grundlage ist E-61; P1 für Zuordnungsmehrdeutigkeit sowie die Capture-Pflicht bleiben bestehen. Die bekannten Erkennungsgrenzen aus E-56 werden durch dieses Betriebskonzept nicht automatisch behoben. Fundstellen: [DECISIONS.md:68](/C:/Users/Darts/Projects/CustomDartSoftware/docs/DECISIONS.md:68), [DECISIONS.md:71](/C:/Users/Darts/Projects/CustomDartSoftware/docs/DECISIONS.md:71), [DECISIONS.md:76](/C:/Users/Darts/Projects/CustomDartSoftware/docs/DECISIONS.md:76), [DECISIONS.md:81](/C:/Users/Darts/Projects/CustomDartSoftware/docs/DECISIONS.md:81).

Für die Capture-Verweise bezeichnet **R** diesen unveränderten Lauf:

`C:\Users\Darts\LocalDartsData\live501\captures\2026-11-21T173819-673872Z-9df2c982b8a3493b9f5c6859e18c001d`

Die genannten `capture.json` sind jeweils einzeilig; ihre Fundstelle lautet deshalb `:1`.

**1. Belegtes Ist-Verhalten**

- `_arm` übernimmt über `_prepare_machine` den aktuellen Bildsatz als Leerreferenz. Vorher erfolgt Lagekompensation gegen `board_reference.png`, aber kein Nachweis, dass der aktuelle Bildinhalt tatsächlich leer ist. `set_empty_reference` setzt zugleich Leerreferenz, feste Erkennungsreferenz und Vergleichsbasis. Fundstellen: [live.py:961](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:961), [machine.py:196](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:196).

- Die Neuaufnahme prüft fortschreitende Aufnahmezeiten, Kameraidentität, unveränderte Generation und mindestens eine Sekunde Ruhe. Die anschließende Kompensation weist Geometrie nach; sie weist keine Objektfreiheit nach. Fundstellen: [reference_recapture.py:35](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/reference_recapture.py:35), [reference_recapture.py:63](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/reference_recapture.py:63), [live.py:833](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:833), [calibration/session.py:83](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/calibration/session.py:83).

- B5 ist anhand der Bilder nachvollziehbar: `binding-12-seq-52/after-*.png` zeigen Hand beziehungsweise Arm in allen drei Sichten. Die Metadaten dokumentieren trotzdem eine erfolgreiche Neuaufnahme mit `quiet_s ≈ 1,020`. Capture 54 verwendet genau diese Bilder als Vorherzustand und meldet `UNSICHER/S11`, ausschließlich mit S20 als verwendeter Kamera. **Die Hand ist auch im Nachherbild von Capture 54 noch vorhanden**; die Phantommeldung darf daher nicht vereinfachend ausschließlich dem vollständigen Wegnehmen der Hand zugeschrieben werden. Fundstellen: R/`binding-12-seq-52/capture.json:1`, R/`binding-12-seq-54/capture.json:1`; historischer Befund [PK-19-livetest-1-ergebnis.md:23](/C:/Users/Darts/Projects/CustomDartSoftware/docs/m3/PK-19-livetest-1-ergebnis.md:23).

- `_near_empty` vergleicht mit der installierten Leerreferenz. Eine dort eingebrannte Hand lässt sich durch diesen Vergleich nicht unabhängig widerlegen. Die automatische Erneuerung in `_confirm_empty` übernimmt erneut aktuelle Bilder, ohne zusätzlichen Kalibrierreferenznachweis. Fundstellen: [machine.py:410](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:410), [machine.py:432](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:432), [machine.py:533](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:533).

- `reset_visit` ist gegenwärtig kein reiner Bindungswechsel: `_rebase` übernimmt das aktuelle ruhige Bild als Vergleichsbasis. Der Worker löscht dabei außerdem `_untrusted`. Das ist künftig kein ausreichender Wiederanlaufnachweis. Fundstellen: [live.py:489](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:489), [machine.py:228](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:228), [machine.py:512](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:512).

- Die Spielwirkung eines LEER-Ereignisses ist erheblich: Es kann einen belegten aktuellen Durchgang mit vorhandenen Würfen finalisieren. Ein wiederhergestelltes physisches Leer darf deshalb nicht ungeprüft als reguläre Entnahme weitergeleitet werden. Fundstellen: [match.py:134](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/game/match.py:134), [match.py:189](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/game/match.py:189).

**2. Zustandsmodell – Entwurf**

Drei getrennte Zustandsachsen sind erforderlich:

| Achse | Zustände | Verantwortung |
|---|---|---|
| Live-Sitzung | `AUS`, `STARTET`, `BEREIT_OHNE_BINDUNG`, `GEBUNDEN`, `KAMERA_AUSFALL`, `PROZESS_AUSFALL`, `BEENDET`; zusätzlich `BEENDET_WIRD` | Bridge und Worker-Lebenszyklus |
| Physischer Boardzustand | `LEER_VERIFIZIERT`, `BEKANNTER_SPIELZUSTAND`, `UNBEKANNT` | Worker mit nachvollziehbarem Bildnachweis |
| Spielberechtigung | Automatik freigegeben, vorübergehend wartend oder Wiederherstellung erforderlich | App unter Berücksichtigung von Spielmodus, Durchgang und Persistenz |

`BEKANNTER_SPIELZUSTAND` bedeutet mehr als das heutige Ereignis `BELEGT`: Alle aktuell relevanten Strukturen sind bekannten physischen Darts beziehungsweise nachvollzogenen Entnahmen zugeordnet. Die Zuordnung zu akzeptierten Spielereignissen ist eindeutig. Ein manuell eingetragener Treffer liefert allein keinen Bildnachweis.

Während gewöhnlicher Wurfbewegung bleibt der letzte bestätigte Zustand als Historie erhalten. Der aktuelle Bildsatz ist bis zum Ende der Prüfung noch nicht verifiziert. Das erzeugt nicht bei jedem Wurf eine haftende Sperre; es verhindert lediglich eine vorzeitige Entscheidung.

**Ein zuverlässig verifizierter Boardzustand verlangt gemeinsam:**

1. **Frische:** Alle drei erforderlichen Kameras liefern fortschreitende Quellzeiten und tatsächlich neuen Inhalt. Ein wiederholt empfangenes identisches Bild ist kein neuer Nachweis. Die bestehende Quelle und `FrameHealth` unterscheiden bereits Inhaltsfrische und Empfang. Fundstellen: [cameras/source.py:58](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/cameras/source.py:58), [cameras/health.py:93](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/cameras/health.py:93).

2. **Identität:** Die Zuordnung per Bildinhalt gilt für genau die aktuelle Gerätegeneration. Nach Wiederöffnung oder Generationswechsel ist eine neue Identifikation erforderlich. Ein DSHOW-Index genügt nicht. Fundstelle: [cameras/source.py:104](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/cameras/source.py:104).

3. **Zeitliche Stabilität:** Für Leer- und Wiederherstellungsnachweise mindestens eine Sekunde ununterbrochene Ruhe und mindestens drei unterschiedliche vollständige Bildsätze. Maßgeblich sind die Einzelkamera-Zeiten; alte Bilder einer Kamera dürfen nicht von neueren Nachbarkameras überholt werden.

4. **Erforderliche Sichten:** Für eine Leerfreigabe alle drei Sichten. Ein widersprechender Objektbefund in einer einzigen Sicht verhindert LEER. Das ist strenger als die Mehrheitsregel für Teilentnahmen.

5. **Unabhängiger Vergleich:**
   - LEER gegen die geometrisch ausgerichtete, photometrisch angepasste **Kalibrierreferenz** und gegebenenfalls zusätzlich gegen die letzte nachgewiesene Sitzungsreferenz.
   - Bekannter Spielzustand gegen den letzten vertrauenswürdigen vollständigen Szenenzustand einschließlich gespeicherter Dartprojektionen.
   - Keine unerklärten zusätzlichen oder verschwundenen Strukturen.

6. **Gültiger Kontext:** Nachweis gehört zu Worker-Lauf, Kamera-Generationen, Kalibrierungsstand und Referenzversion. Eine spielfreigebende Meldung gehört zusätzlich zur aktuellen Bindung.

7. **Keine offene Beweislücke:** Fehlende Bilder, Verdeckung, Zeitrücksprung oder unklare Zuordnung dürfen nicht durch anschließende Bildruhe „geheilt“ werden.

Vorgeschlagene Anfangswerte für den neuen Nachweis: Bildalter höchstens 0,5 Sekunden, Kameraversatz höchstens 0,3 Sekunden, keine Lücke über 0,5 Sekunden innerhalb des Bestätigungsfensters. Diese Werte sind **Entwurfswerte**, keine gemessenen Hardwaregrenzen. Der bisherige Automat erlaubt bis zu einer Sekunde; Änderungen daran gehören ausdrücklich in den Vertrag. Fundstelle: [machine.py:42](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:42).

**Übergänge des Boardzustands**

| Ausgang → Ziel | Auslöser und Bedingung | Referenzwirkung | Spielwirkung und Ereignisse |
|---|---|---|---|
| Start → `UNBEKANNT` | Worker gestartet; noch kein vollständiger Nachweis | Keine Live-Bilder übernehmen | Sitzungsstatus; keine Würfe |
| `UNBEKANNT` → `LEER_VERIFIZIERT` | Frischer vollständiger Leer-Nachweis gegen Kalibrierreferenz | Referenzübernahme nur nach separater Freigabeprüfung | Physisches LEER melden; Wiederherstellungsschutz der App beachten |
| `LEER_VERIFIZIERT` → bekannter Zustand | Regulär beobachtete, eindeutig neue Dartankunft | Leerreferenz unverändert; Szenenbasis fortschreiben | Genau ein `dart` mit eindeutiger Ereigniskennung |
| Bekannt → bekannt | Weiterer Dart eindeutig zugeordnet | Wie zuvor | Genau ein neues Wurfereignis |
| Bekannt → bekannt, weniger Darts | Nachgewiesene Teilentnahme | Leerreferenz unverändert | `TEILENTNAHME`; keine Wertkorrektur, kein neuer Treffer |
| Bekannt → `LEER_VERIFIZIERT` | Vollständige reguläre Entnahme, anschließend Leer-Nachweis | Erneuerung nur zusätzlich plausibilisiert | Reguläres LEER darf den Durchgang nach bestehendem Vertrag abschließen |
| Beliebig → `UNBEKANNT` | Ausfall, Verdeckung, unklare Zuordnung, unerklärte Struktur oder unzulässige Beleuchtung | Vertrauenswürdige Referenzen erhalten; Kandidaten verwerfen | `UNBEKANNT` mit Grund; Automatik sperren; keine erfundenen Würfe |
| `UNBEKANNT` → bekannt | Nur eng begrenzter, lückenlos belegter Wiederherstellungsfall, siehe Abschnitt 4 | Keine neue Rohbildreferenz | Zustandswiederherstellung ohne `dart` und ohne Finalisierung |
| Beliebig → unverändert | Neuaufnahme abgelehnt, abgebrochen oder überholt | Installierte Referenz vollständig erhalten | Terminale Antwort mit Grund; keine Wertänderung |
| Beliebig → `UNBEKANNT` | Worker-Neustart | Alte Live-Nachweise ungültig | Spielhistorie erhalten; neue Verifikation erforderlich |

**Übergänge der Live-Sitzung**

| Ausgang → Ziel | Auslöser/Bedingung | Wirkung |
|---|---|---|
| `AUS/BEENDET` → `STARTET` | Ausdrücklicher Startauftrag | Neue Sitzungskennung; genau einen Worker starten |
| `STARTET` → `BEREIT_OHNE_BINDUNG` | Quelle, Identität und Startprüfung abgeschlossen | Kameras laufen; globaler Status; keine Spielkommandos |
| Bereit → `GEBUNDEN` | Spiel ausgewählt; Bindung bestätigt | Neue Bindungsmarke; neuer Nachweis nach Bindungsbarriere |
| Gebunden → bereit | Spiel beendet oder abgebrochen | Spielbindung lösen; Kameras und Worker bleiben bestehen |
| Gebunden → gebunden | Spielwechsel | Alte Bindung entwerten, neue bestätigen; keine Kamera-Neuöffnung |
| Bereit/gebunden → `KAMERA_AUSFALL` | Eine erforderliche Sicht ungültig | Kandidaten abbrechen; gebundenes Spiel sperren |
| Kameraausfall → bereit/gebunden | Neue Identität und neuer Zustandsnachweis | Bereitschaft wiederherstellen; Spielschutz bleibt gegebenenfalls aktiv |
| Aktiv → `PROZESS_AUSFALL` | Worker beendet oder hängt | Nachweise entwerten; Spielstand erhalten; Wiederanlauf nur innerhalb aktiver Live-Sitzung |
| Aktiv → `BEENDET_WIRD` → `BEENDET` | Ausdrückliches Sitzungsende oder Server-Shutdown | Bindung sperren, Aufnahmen abbrechen, Worker stoppen, Prozessende prüfen |
| Serverneustart → `AUS` | Auch nach zuvor aktiver Sitzung | Kein automatischer Kamerazugriff |

Alle Wiederherstellungs- und Bindungsereignisse sind getrennt von Wurfereignissen zu protokollieren.

**3. Referenzplausibilisierung einschließlich Kamerastart – Entwurf PK-18e**

**Referenzarten**

- **Kalibrierreferenz:** unveränderlicher Anker aus `board_reference.png`, zusammen mit Hash von `board.json`.
- **Sitzungs-Leerreferenz:** nur nach bestandenem Nachweis übernommener leerer Bildsatz.
- **Bekannter Szenenzustand:** Vergleichsbasis mit bekannten Darts; niemals als Leerreferenz behandeln.
- **Kandidat:** vorläufiger Bildsatz ohne Wirkung auf installierte Referenz oder Spielstand.

Das vorhandene Format enthält ein radiales Projektionsmodell. Die Ausrichtung muss dieses Modell verwenden; eine ausschließlich auf der alten Homographie beruhende Verzerrung wäre unzureichend. Fundstellen: `.local/kalibrierung/2026-11-06_abend/S15/board.json:66`, `:67`; [model.py:124](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/calibration/model.py:124).

Die Kalibriermetadaten enthalten außerdem ausdrücklich die Grenze, dass ihre Bildprüfung dünne Darts nicht ausschließt. Die Nutzerbestätigung des damaligen Leerzustands ist dokumentiert, aber kein universeller Detektionsnachweis. Fundstelle: jeweiliges `board.json:258–261`.

**Prüfverfahren**

1. Bilder und zugehörige Metadaten atomar übernehmen; Form, Frische, Identität und Generation prüfen.
2. Geometrie gegen die Kalibrierreferenz bestimmen; räumlich verteilte Stützstellen verlangen. Die vorhandene Kompensation prüft bereits Inlierzahl und Verteilung. Fundstelle: [calibration/session.py:111](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/calibration/session.py:111).
3. Gleichmäßige Beleuchtungsänderung zunächst mit Gain/Offset je Kanal modellieren.
4. Wenn dieses Modell nicht genügt, ein **begrenztes globales 3-Kanal-Farbmodell** prüfen:

   `I_erwartet = clip(M · I_kalibrierung + b)`

   Dadurch werden auch Kanalübersprechen und Sättigung berücksichtigt. Ein bloßes Zurückrechnen bereits abgeschnittener Farbwerte reicht nicht.
5. Robust aus räumlich verteilten, hinreichend strukturierten Boardbereichen schätzen. Bekannte Dartflächen und auffällige Restflächen dürfen die **Schätzung** nicht dominieren.
6. Den geschätzten Ausgleich anschließend auf der **gesamten erforderlichen Prüffläche** kontrollieren. Ausreißer dürfen dabei nicht aus der Sicherheitsprüfung verschwinden.
7. Reständerungen nach Gesamtfläche, größter Komponente, dünnen zusammenhängenden Strukturen, räumlicher Verteilung und erhaltenen bekannten Dartprojektionen prüfen.
8. Erst danach zeitliche Bestätigung und atomare Installation.

Keine lokal frei anpassbaren Helligkeitsfelder und keine beliebige Bildverformung: Solche Modelle könnten Hand oder Dart selbst „wegerklären“.

**Eigene Bildmessung**

Die PNG-Hashes aller sechs Bilder je Capture wurden für die vier angeforderten Captures und zusätzlich `binding-2-seq-5` gegen ihre Metadaten geprüft: **30/30 identisch**.

Zusätzliches Capture 5 wurde als realer Dart-Gegenfall gelesen; sein S15-Nachherbild zeigt einen steckenden Dart. Seine Detektion lautet S5. Das ist hier ein Objekt-Gegenbeispiel, keine neu erhobene Treffer-Ground-Truth. Fundstelle: R/`binding-2-seq-5/capture.json:1`.

Für die folgende explorative Messung:

- geometrische Ausrichtung mittels vorhandener Kompensation einschließlich Radialmodell;
- Farbmodell global 3×3 plus Offset;
- robuste Regression mit zehn Gewichtungsrunden, Restgewicht ab vier Intensitätsstufen reduziert;
- Schätzpixel aus einer um drei Pixel erodierten inneren Boardmaske, ohne gesättigte Schätzwerte;
- Prüfdifferenz mindestens 25 Intensitätsstufen, Kantentoleranz zwei Pixel, Zusammenhang mit acht Nachbarn;
- **N/L** = abweichende Gesamtpixel / größte zusammenhängende Fläche.

| Bildzustand | S15 N/L | S16 N/L | S20 N/L |
|---|---:|---:|---:|
| Früher Farbstich, Capture 2 vorher | 3 / 3 | 0 / 0 | 3 / 1 |
| Hand/Arm, Capture 52 nachher | 19.002 / 9.178 | 52.960 / 26.366 | 47.524 / 39.648 |
| Sauberes Leerbild, Capture 56 nachher | 0 / 0 | 0 / 0 | 4 / 3 |
| Steckender Dart, Capture 5 nachher | 360 / 304 | 623 / 479 | 4.568 / 3.658 |

**Ergebnis:** Der S15-Farbstich lässt sich im untersuchten inneren Boardbereich ausgleichen, während Hand und dieser reale Dart deutlich abweichend bleiben. Eine separate Gain/Offset-Schätzung je Kanal genügte für den frühen S15-Farbstich dagegen nicht vollständig.

Das ist ein Machbarkeitsbefund an Entwicklungsbildern, kein abgenommenes vollständiges Leerkriterium.

**Wichtige offene technische Grenze:** Die innere Messmaske stammt aus der vorhandenen Kompensation und reicht nur bis `0,98 × 170 mm`. Die bestehende Leerprüfung umfasst dagegen 350 mm und gegebenenfalls das ganze Bild. Fundstellen: [calibration/session.py:14](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/calibration/session.py:14), [machine.py:398](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:398).

Im erweiterten Prüfraum lieferte selbst das saubere Capture 56 nach derselben Ausrichtung noch:

| Kamera | Gesamtpixel / größte Fläche |
|---|---:|
| S15 | 9.553 / 5.731 |
| S16 | 11.035 / 5.112 |
| S20 | 13.676 / 5.434 |

Die Ursache dieser äußeren Reständerungen ist mit diesen Zahlen allein nicht bewiesen. Insbesondere darf die Boardebenen-Kompensation außerhalb der Boardebene nicht ungeprüft als passend vorausgesetzt werden.

**Folgerung:** Die Prüffläche darf nicht auf den inneren Boardbereich verkleinert werden. Vor Freigabe sind die äußeren Komponenten räumlich zu untersuchen und ein begrenztes, nachvollziehbares Registrierungs-/Vergleichsverfahren für Zahlenring, Surround und übrigen erforderlichen Bereich festzulegen. Ungeklärte Außenbereiche verhindern die Referenzübernahme. Eine pauschale Anhebung auf mehrere tausend Pixel würde einen Dart übersehen können.

**Schwellenvorschlag für die weitere Offline-Prüfung**

| Größe | Anfangswert | Begründung und Grenze |
|---|---:|---|
| Differenz je Pixel | 25 | Vorhandene Detektionsschwelle; hier unverändert verwendet |
| Kantentoleranz | 2 px | Vorhandene Toleranz; keine Vergrößerung zur Fehlerverdeckung |
| Innere Restfläche | N ≤ 60 **und** L < 20 | Konservativer Ausgangspunkt; gemessene Positivfälle höchstens 4 Pixel, dieser Dart mindestens L=304 |
| Photometrisches Modell | begrenzt, global, gut bestimmt | Keine freie lokale Anpassung |
| Startwartezeit | mindestens 8 s ab frischem Kamerabetrieb | Vorläufiger Abstand zu den historisch berichteten etwa 6 s Einregelung |
| Anschließende Stabilität | mindestens 2 s stabile Farbparameter, darin mindestens 1 s bestätigte Objektfreiheit | Zeitablauf allein reicht nicht |

Die Flächenschwellen gelten zunächst ausschließlich als Prüfhypothese. Insbesondere fehlen ein Nachweis für den erweiterten Prüfraum sowie Gegenfälle mit dünnen und nur einseitig sichtbaren Darts.

Für das Farbmodell sind als Startbegrenzung beispielsweise Diagonalwerte 0,6–1,4, übrige Matrixwerte betragsmäßig höchstens 0,35 und Offsets höchstens ±64 untersuchbar. Diese Zahlen sind **noch nicht qualifiziert**. Modellgrenzen, Sättigungsabdeckung und räumlich getrennte Kontrollbereiche müssen mitgeführt werden. Unzureichende Bildinformation bedeutet Ablehnung, nicht großzügigere Toleranz.

**Kamerastart und laufender Betrieb**

Die Startwartezeit beginnt je Gerätegeneration neu. Ein fester Acht-Sekunden-Timer allein macht keine Referenz gültig. Bei weiter wanderndem Weißabgleich lautet der Zustand beispielsweise:

> „Kameras regeln Helligkeit und Farbe ein. Automatik wartet.“

Bei langsamem Lichtdrift werden nur die globalen photometrischen Parameter nachvollzogen. Die Rohbildreferenz wird nicht ständig dem aktuellen Bild angenähert. Eine echte neue Struktur muss trotz Ausgleich sichtbar bleiben.

Bei Lichtringwechsel oder Informationsverlust:

> „Beleuchtung geändert; Boardzustand wird erneut geprüft.“

Bei Hand, Arm oder Restobjekt:

> „Leerbild nicht übernommen: In Kamera S16 verdeckt eine Struktur den Boardbereich. Hand und Darts entfernen.“

Wenn nur eine unerklärte Differenz bekannt ist, darf die Meldung keine sichere Hand- oder Dartklassifikation behaupten.

**Alle Übernahmepfade verwenden denselben Prüfer:** `_arm`, manuelle Neuaufnahme und automatische Erneuerung nach Entnahme. Insbesondere erhält `_confirm_empty` keinen ungeprüften Sonderweg mehr.

**4. Automatisches Entsperren – Entwurf PK-18f**

Es gibt zwei zulässige automatische Wiederherstellungen:

**A. Neu nachgewiesenes LEER**

Alle Anforderungen aus Abschnitt 2 und 3 sind erfüllt. Dann darf der physische Zustand `UNBEKANNT` verlassen werden.

Ob dadurch auch die Spielautomatik wieder freigegeben wird, ist eine zweite Entscheidung:

- Ohne offene Spiel- oder Erfassungslücke kann die App freigeben.
- Bei möglicherweise versäumten Würfen bleibt eine sichtbare Wiederherstellungsanforderung bestehen.
- Ein wiederhergestelltes LEER darf in diesem Fall keinen Durchgang automatisch abschließen.

**B. Nachweislich unveränderter bekannter Spielzustand**

Nur zulässig, wenn die Beobachtungskette vollständig blieb und die Sperrursache ausschließlich eine nachträglich vollständig erklärte globale Farb-/Helligkeitsänderung war:

- gleiche Kameraidentitäten und Generationen;
- kein Worker-Neustart und keine Bildlücke;
- keine Verdeckung oder unklare Zuordnung;
- bekannte Dartprojektionen erhalten;
- keine zusätzliche oder verschwundene unerklärte Struktur;
- vollständiger Szenenabgleich nach dem Ausgleich.

Dabei entstehen weder neue Darts noch neue Leerreferenzen.

Nach Kameraausfall, Verdeckung, `kamera_zuordnung_unklar` oder Prozessneustart genügt das spätere Wiedersehen derselben Endszene **nicht** für diesen Weg. Während der Lücke könnten ein weiterer Dart, eine Entnahme oder ein Bouncer unbemerkt geblieben sein. P1 wird dadurch nicht in einen nicht haftenden Hinweis umgewandelt.

**Unverändertes Bild beweist kein Leer.** Es beweist zunächst nur geringe Bildänderung. Der Nachweis muss gegen einen unabhängigen vertrauenswürdigen Zustand erfolgen.

**Sicherheitsinvarianten**

1. **Keine ungeprüfte Referenz:** Ein Kandidat wird bis zum erfolgreichen Abschluss ausschließlich separat gehalten. Fehlgeschlagene oder überholte Prüfungen verändern keine installierte Komponente.
2. **Keine stille Wertänderung:** Wiederherstellung erzeugt keine `RecordDart`-, Korrektur- oder Finalisierungsereignisse.
3. **Keine Nachbuchung aus dem Endbild:** Nach Sperre wird eine neue Szenenbasis nicht als nachträgliche Dartankunft ausgewertet.
4. **Keine Wiederholung alter Würfe:** Ereignisse behalten ihre ursprüngliche Lauf-, Bindungs- und Sequenzzuordnung. Ein alter Dart erhält niemals eine neue Kennung oder Bindung.
5. **Nachweis und Freigabe gehören zusammen:** Eine Freigabe verweist auf die konkrete geprüfte Referenzversion und Kamera-Generation.
6. **Unklare Zustellung bleibt unklar:** Nach Referenzinstallation und verlorener Antwort darf die App weder Erfolg erfinden noch denselben Auftrag unter neuer Kennung wiederholen.
7. **Wiederherstellungsschutz überlebt Neustarts:** Er darf nicht ausschließlich in einem Bridge-Dictionary existieren.

Die vorhandene Bridge besitzt bereits Sequenzschutz und laufbezogene Command-IDs; die Persistenz veröffentlicht Spielzustand erst nach erfolgreichem Speichern. Diese Eigenschaften bleiben erhalten. Fundstellen: [bridge.py:735](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/live/bridge.py:735), [bridge.py:957](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/live/bridge.py:957), [storage/session.py:65](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/storage/session.py:65).

**Erforderliche App-Erweiterung**

Physische Beobachtung und spielabschließende Entnahme müssen unterscheidbar sein, beispielsweise additiv durch einen Beobachtungszweck:

- reguläre Beobachtung/Entnahme;
- Erstverifikation;
- Wiederherstellung.

Zusätzlich braucht die App einen persistent ableitbaren Wiederherstellungsschutz. Ein Wiederherstellungs-LEER kann dadurch den physischen Zustand aktualisieren, während `armed=false` bleibt und eine Finalisierung ausgeschlossen ist.

Die vorhandene Referenz-Neuaufnahme schützt aktive Treffer bereits bis zur manuellen Bestätigung. Der allgemeine Wiederanlauf sollte denselben fachlichen Schutz bieten; dessen heutiger Bridge-Speicher allein genügt für einen Prozesswechsel nicht. Fundstellen: [bridge.py:395](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/live/bridge.py:395), [bridge.py:830](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/live/bridge.py:830), [bridge.py:867](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/live/bridge.py:867).

**Darts während einer Sperre**

- Keine automatische nachträgliche Buchung.
- Keine Schätzung der Reihenfolge aus dem Endbild.
- Sichtbarer Hinweis: „Während der Sperre geworfene Darts gegebenenfalls manuell nachtragen.“
- Vorhandene Buchungen bleiben unverändert.
- Nachträge erfolgen als ausdrücklich veranlasste manuelle Spielereignisse.
- Anschließend kontrollierter Abschluss beziehungsweise erneuter Leer-Nachweis.
- Auch ein mittlerweile leeres Board beseitigt eine mögliche Erfassungslücke nicht.

Die genannten Invarianten verhindern Doppelbuchungen durch Wiederanlauf und Bindungswechsel. Sie sind **kein Nachweis**, dass sämtliche bereits akzeptierten optischen Grenzen der Treffererkennung aus E-56 verschwinden.

**Referenzinstallation und blockierende Archivierung**

Die vorhandene Endprüfung kontrolliert nach der Archivierung unveränderte Metadaten des zuletzt gelieferten Bildsatzes und aktuellen Kamerastatus. Sie prüft dadurch nicht erneut den aktuellen Boardinhalt. Ein Bestandstest erwartet ausdrücklich Erfolg nach längerer Archivierung mit unveränderten Metadaten. Fundstellen: [reference_recapture.py:48](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/reference_recapture.py:48), [live.py:877](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:877), [test_reference_recapture.py:301](/C:/Users/Darts/Projects/CustomDartSoftware/vision/tests/test_reference_recapture.py:301).

Künftig muss die Übernahme zusätzlich eine frische abschließende Beobachtungsbarriere besitzen. Falls Archivierung die Beobachtung unterbricht, entsteht eine Beweislücke und die Prüfung beginnt erneut. Alternativ läuft Archivierung getrennt weiter, während die Beobachtung sämtliche Entwertungsgründe fortlaufend erfasst.

Unmittelbar vor dem Austausch werden Bindung, Sitzungskennung, Kamera-Generationen, Frische und Entwertungsstand erneut geprüft. Innerhalb des Austauschs erfolgen keine blockierenden Aufrufe.

**5. Fall 19:06 und Entscheidung zu `_resend_leer`**

Die belegte Ursache aus Teil 1 passt zum Code:

- LEER kann bereits bei Bindung 0 bestätigt sein.
- Beim ersten `reset_visit` bleibt dieses bestätigte LEER erhalten.
- `_resend_leer` unterdrückt ausgerechnet diesen Erstbindungsfall.
- Die App erhält deshalb keinen für das Spiel verwendbaren Leer-Nachweis. Fundstellen: [PK-18f-sperrkonzept-analyse.md:18](/C:/Users/Darts/Projects/CustomDartSoftware/docs/m3/PK-18f-sperrkonzept-analyse.md:18), [machine.py:512](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/detection/machine.py:512), [live.py:935](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:935).

**Warum PK-08b die Ausnahme einführte**

Commit `520aecb` führte zugleich ein:

- atomare Übernahme von Bindung und Rebinding-Zähler;
- ein durch Bewegung oder Bildlücke entwertbares `confirmed_empty`;
- LEER-Wiederholung pro Bindung;
- die Ausnahme für die erste Bindung.

Der damalige Review verlangte die Wiederholung, weil ein unter alter Bindung verworfenes LEER sonst den Wiederanlauf dauerhaft blockierte. Der Implementierungsbericht dokumentiert ausdrücklich: **Vier Bestandstests verlangten keine Erstbindungs-Nachlieferung; diese Ausnahme wurde zur Beibehaltung der Tests erhalten.** Fundstellen: [.local/reviews/pk-08b-review-2.md:5](/C:/Users/Darts/Projects/CustomDartSoftware/.local/reviews/pk-08b-review-2.md:5), [.local/reviews/pk-08b-impl-3.md:8](/C:/Users/Darts/Projects/CustomDartSoftware/.local/reviews/pk-08b-impl-3.md:8).

Die heutigen Tests enthalten weiterhin Erwartungen, dass der erste Dart Sequenz 1 trägt. Eine zusätzliche Boardmeldung verändert diese Erwartung. Fundstelle: [test_live_worker.py:420](/C:/Users/Darts/Projects/CustomDartSoftware/vision/tests/test_live_worker.py:420).

**Ein eigenständiger Sicherheitsnachweis für die Erstbindungs-Ausnahme ist damit nicht belegt.** Der damalige Vertrag fordert sogar LEER-Wiederholung nach jeder neuen Marke. Fundstelle: [PK-08-live.md:116](/C:/Users/Darts/Projects/CustomDartSoftware/docs/schnittstellen/PK-08-live.md:116).

**Entwurfsentscheidung**

Die Sonderregel `_leer_binding is None and _rebinds <= 1` entfällt fachlich. Ihr Ersatz ist ein expliziter Erstverifikationsablauf:

1. Neue Bindung entwertet alte spielfreigebende Nachweise.
2. Bereits unterwegs befindliche Bildsätze gehören weiterhin zum alten Kontext.
3. Nach Übernahme der Bindung beginnt ein frisches Bestätigungsfenster.
4. Bei bestandenem Leer-Nachweis wird genau eine Erstverifikation unter neuer Bindung gesendet.
5. Bei Bewegung, Dart oder Ausfall bleibt die App gesperrt und erhält den konkreten Grund.

Damit ist „bereit ohne Bindung“ unabhängig von seiner Dauer sicher behandelbar. Ein minutenaltes LEER wird nicht lediglich umetikettiert.

Bei einer reinen Revision innerhalb desselben Durchgangs kann ein kontinuierlich gültiger Nachweis erneut bestätigt werden. Auch dann ist wenigstens ein nach der Bindungsbarriere erfasster vollständiger Satz erforderlich. Die bisherige Zahl erster Ereignisse darf kein Sicherheitsvertrag bleiben.

**6. PK-18a – Sitzungskonzept und Schnittstellen**

**Ist:** Bei konfiguriertem Worker startet der Server die Bridge im Lifespan. Auch Spielerstellung und Resume rufen `start()` auf. Ein Wechsel auf ein anderes Match führt zum Retire des Workers. Fundstellen: [server/app.py:260](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/server/app.py:260), [server/app.py:291](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/server/app.py:291), [server/app.py:379](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/server/app.py:379), [bridge.py:433](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/live/bridge.py:433).

**Entwurf:**

- Eine Serverinstanz besitzt höchstens eine aktive Live-Sitzung.
- Worker-Konfiguration bedeutet lediglich „Live verfügbar“.
- Ausschließlich „Live-Sitzung starten“ startet den Worker und damit die Kameras.
- Spielerstellung, Resume, Browseraufruf und gewöhnlicher Serverstart öffnen keine Kameras.
- Spielende und Spielabbruch lösen die Bindung, beenden aber nicht die Live-Sitzung.
- Spielwechsel verwendet denselben Prozess und dieselben Kamerahandles.
- Ohne Spielbindung beobachtet der Worker weiterhin Zustand und Kameragesundheit, erzeugt aber keine Spielwürfe.
- „Live-Sitzung beenden“ stoppt den Worker unabhängig vom Matchstatus.

**Additive HTTP-Schnittstelle, vorgeschlagen**

- `POST /api/live/start` mit eindeutiger Anfragekennung.
- `POST /api/live/stop` mit eindeutiger Anfragekennung.
- `GET /api/live` ergänzt um Sitzungszustand, Sitzungskennung, Boardnachweis und Wiederherstellungsbedarf.
- Bestehende Match-Endpunkte bleiben erhalten; ihre impliziten Kamerastarts entfallen.
- `end-test` bleibt als ausdrücklicher Endbefehl verwendbar, sollte aber die neue zentrale Stop-Funktion nutzen.

Start/Stop sind idempotent und gegen Mehrtab-Rennen abgesichert. Ein laufendes Spiel wird beim Kamerastopp nicht abgebrochen; seine Automatik wird gesperrt.

**Additives Worker-Protokoll**

Bestehende Meldungstypen bleiben erhalten. Ergänzt werden:

- Fähigkeiten im `hello`;
- Sitzungs- und Worker-Laufkennung;
- eindeutige Bindungsbestätigung;
- explizite Entbindung mit steigender Marke;
- strukturierter Boardnachweis mit Referenzversion, Kamera-Generationen, Prüfzeitraum und Zweck;
- gegebenenfalls Sitzungs-Heartbeat.

Für den neuen Betriebsmodus ist ein Worker ohne die erforderlichen Fähigkeiten sichtbar inkompatibel. Es gibt keinen stillen Rückfall auf ungeprüfte Erstbindung.

Jeder laufende Bildschritt und jede Aufnahme behalten ihren ursprünglichen Kontext. Entbindung oder Neubindung dürfen keine schon berechnete Meldung dem neuen Match zuordnen. Die bestehende Ankündigung ausstehender Rebindings ist dafür zu erhalten und auf Boardnachweise auszuweiten. Fundstelle: [live.py:401](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:401).

**Oberfläche**

Global sichtbar, auch ohne Match:

- „Live-Sitzung starten“
- „Kameras starten / regeln ein“
- „Kameras bereit – kein Spiel verbunden“
- „Spiel verbunden – Board wird geprüft“
- „Automatik bereit“
- „Automatik gesperrt: …“
- „Live-Sitzung beenden“

Kamerabereitschaft und Automatikfreigabe dürfen nicht denselben Status bekommen. Die aktuelle Anzeige „Automatik gesperrt“ hängt am Spielzustand `armed`; sie braucht einen verständlichen ergänzenden Grund. Fundstellen: [static/app.js:413](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/server/static/app.js:413), [static/logic.js:99](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/server/static/logic.js:99).

**Fehler und Ende**

- **Worker-Absturz:** Match sofort als nicht automatisch verwendbar behandeln. Wiederstart mit bestehendem Backoff nur solange die ausdrücklich gestartete Live-Sitzung aktiv ist. Neue Workerkennung; neuer vollständiger Nachweis. Steckende Darts werden niemals Startreferenz.
- **Kameraausfall:** Bestätigung abbrechen; Identität nach Generationswechsel neu prüfen. Die Rückkehr vollständiger Bilder allein entsperrt nicht.
- **Geordneter Serverstopp:** Zuerst Automatik sperren und Aufträge abbrechen, dann Worker stoppen, anschließend Store schließen.
- **Harter Serverabbruch:** stdin-EOF muss den Worker beenden. Ergänzend kann eine während aktiver Sitzung erneuerte Lebensfrist den verwaisten Worker bei gestörter Pipe-Vererbung stoppen.
- **Blockierter nativer Aufruf:** Steuerpfad muss unabhängig bleiben. Nach Frist beendet sich der ausschließlich kamerabesitzende Prozess beziehungsweise wird beendet.
- **Stop schlägt fehl:** Kein Status „Kameras freigegeben“, solange das Prozessende nicht bestätigt ist; keinen zweiten Worker starten.

Die vorhandenen Stop-Fristen, EOF-Verarbeitung und harte Prozessbeendigung bilden dafür eine Grundlage, sind aber kein hier neu ausgeführter Freigabenachweis. Fundstellen: [bridge.py:197](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/live/bridge.py:197), [live.py:336](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:336), [live.py:520](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:520), [live.py:1075](/C:/Users/Darts/Projects/CustomDartSoftware/vision/src/localdarts_vision/live.py:1075).

**Migration**

- `--live` und `Start-Live501.ps1 -Live` konfigurieren künftig die Verfügbarkeit; der Kamerastart erfolgt ausdrücklich im Browser. Die Hilfetexte müssen diese Bedeutungsänderung erklären. Aktuelle Fundstellen: [server/__main__.py:14](/C:/Users/Darts/Projects/CustomDartSoftware/app/src/localdarts/server/__main__.py:14), [Start-Live501.ps1:16](/C:/Users/Darts/Projects/CustomDartSoftware/tools/Start-Live501.ps1:16).
- Keine automatische Wiederaufnahme einer Live-Sitzung nach Serverneustart.
- Kalibrierdateien und Capture-Originale bleiben unverändert.
- Neue Spielzustandsfelder müssen aus append-only Ereignissen wiederherstellbar sein. Alte Ereignisse erhalten definierte Standardbedeutungen; alte Daten werden nicht nachträglich als neue Bildnachweise ausgegeben.
- Capture-Archiv und Metadaten müssen Spielwechsel innerhalb eines Worker-Laufs unterstützen. Fehlender Spielkontext ohne Bindung ist ausdrücklich darzustellen.

**7. Gegenbeispiele und erwartetes Verhalten**

| Gegenbeispiel | Erwartetes Verhalten |
|---|---|
| Hand ruht auf dem Board | Ruhe darf bestehen; Kalibriervergleich muss widersprechen. Keine Referenzinstallation, kein LEER, kein Folgephantom |
| Arm vor einer Kamera | Widerspruch einer Sicht genügt. Keine Leerfreigabe durch Mehrheit der anderen Kameras |
| Steckender Dart beim Kamerastart | Start bleibt bei `UNBEKANNT`; verständliche Aufforderung zur Entnahme |
| Dart nur in einer Sicht | Diese Sicht verhindert LEER und Referenzübernahme. Keine Forderung nach zwei Objektstimmen |
| Farbstich nur einer Kamera | Separates Kameramodell; nach Ausgleich strukturell unverändert. Während Einregelung warten |
| Langsame Helligkeitsdrift | Globale Parameter nachführen; keine schrittweise Übernahme neuer Rohbildreferenzen. Zusätzlich erscheinender Dart bleibt Reststruktur |
| Lichtring aus/an während Durchgang | Informationsverlust sperrt sofort. Nach Rückkehr neuer Nachweis; bei Erfassungslücke manuelle Prüfung, keine nachträglichen Würfe |
| Bindung während Bewegung | Alte Berechnung bleibt alt. Neue Bindung erhält erst nach neuer Ruhebarriere einen Nachweis |
| Kameraausfall während Bestätigung | Gesamtes Bestätigungsfenster ungültig; alte Referenz bleibt installiert |
| Worker-Neustart mit steckenden Darts | Neue Sitzungsevidenz beginnt unbekannt. Weder Leerreferenz noch neue Wurfserie aus dem Startbild |
| Unverändertes Bild nach Sperre | Keine Entsperrung allein aus Unverändertheit; unabhängiger Abgleich erforderlich |
| Spielwechsel mit steckenden Darts | Worker bleibt bestehen. Darts gehören nicht zum neuen Spiel; dieses bleibt bis Leer-Nachweis gesperrt |
| Spielabbruch während Leerbildaufnahme | Auftrag unter alter Bindung terminal abbrechen. Kameras bleiben für die Live-Sitzung aktiv; keine Installation aus spätem Ergebnis |
| Sitzungsende während Leerbildaufnahme | Kandidat verwerfen, Aufträge sperren, Kameraprozess beenden |
| Dart während Archivierung | Nachweis entwerten; kein altes LEER nach Abschluss der Archivierung veröffentlichen |
| Referenz installiert, Antwort verloren | Ausgang sichtbar unklar; keine Wiederholung unter neuer Kennung, keine automatische Finalisierung |
| Zwei Browser starten oder stoppen gleichzeitig | Genau eine Sitzung und ein Worker; konsistenter globaler Status |

**8. Abnahmekriterien, Offline-Testplan und Paketgrenzen**

Alle Tests verwenden injizierte Quellen, simulierte Prozesse beziehungsweise gespeicherte PNGs. Kameraöffnung und Standard-Hardwarequelle werden in diesen Tests durch einen sofort fehlschlagenden Wächter abgesichert. Ressourcenintensive Reihen seriell.

**Phase 1.2 / PK-18a**

Abnahme:

- Serverstart mit und ohne vorhandene Worker-Konfiguration: **null Spawn-/Kameraaufrufe**.
- Match erstellen und fortsetzen: ebenfalls kein impliziter Kamerastart.
- Ausdrücklicher Sitzungsstart: genau ein Worker.
- Spielwechsel, Spielende und Spielabbruch: gleiche PID, keine Kamera-Neuöffnung.
- Entbindung während laufender Auswertung: keine Meldung für das folgende Match.
- Geordnetes Ende, EOF, blockiertes stdin, blockierte native Simulation und Prozessabsturz: definierter Endzustand; kein verwaister Testprozess.
- Kein Wiederstart nach Sitzungsende, auch bei gleichzeitigem Absturz.
- Zwei Tabs und wiederholte HTTP-Anfragen: idempotent.
- Ohne Spielbindung ist der globale Status einschließlich Fehlern sichtbar.

Betroffene Dateien:

`app/src/localdarts/live/bridge.py`, `server/app.py`, `server/settings.py`, `server/__main__.py`, `server/schemas.py`, globale UI-Dateien sowie `tools/Start-Live501.ps1`; im Worker nur erforderliche Lebenszyklus-/Entbindungssteuerung.

Bestehende Testanker: `test_live_supervisor.py`, `test_live_bridge.py`, `test_server_api.py`, `test_server_ws.py`, `test_live501_tools.py`, `test_live_shutdown_capture.py` und UI-Tests.

PK-18a ändert noch nicht die optische Leerentscheidung und aktiviert keine neue automatische Wiederherstellung.

**Phase 1.4 / PK-18e**

Abnahme:

- Alle drei Referenzpfade verwenden denselben Prüfer.
- Capture 2: Farbstich wird als globale Änderung erklärbar; nach Einregelung keine Dauersperre.
- Capture 52: Neuaufnahme wird abgelehnt.
- Capture 54: die fehlerhafte Referenz kann nicht installiert worden sein; kein daraus abgeleitetes S11.
- Capture 56: sauberes Leerbild wird nach vollständiger zeitlicher und räumlicher Prüfung angenommen.
- Reeller Dart aus Capture 5 sowie simulierte dünne Darts werden abgelehnt.
- Einzelsicht-Dart, nur farblich unterscheidbarer Dart, Drahtnähe, Bildrand, Zahlenring und Surround sind eigene Pflichtfälle.
- Farbänderung plus gleichzeitig neuer Dart: Farbmodell erklärt nur die globale Änderung; Dart bleibt sichtbar.
- Keine Referenzübernahme bei Sättigung, unzureichender Schätzbasis oder ungeklärtem Außenbereich.
- Ausfall, Generationswechsel, Bindungswechsel, Stop, Timeout und Archivfehler erhalten den vollständigen alten Referenzzustand.
- Keine Übernahme über eine unbeobachtete Archivierungslücke.
- Kalibrierungs- und Originalbild-Hashes unverändert.

Empfohlene neue Grenze: ein eigenständiges Modul für Referenzprüfung mit reinem Ergebnisobjekt aus Annahme/Ablehnung, Gründen, Maskenkennwerten und Nachweisidentität. Keine Spielregeln darin.

Betroffene Dateien:

neues Referenzprüfmodul in `vision/src/localdarts_vision/`, `reference_recapture.py`, klar begrenzte Aufrufe in `live.py`, Erneuerungspfad in `detection/machine.py`; gegebenenfalls bestehende Geometriehilfen. Neue Offline-Capture-Tests und Ergänzungen in `test_reference_recapture.py`.

**Abnahmetor:** Der erweiterte Prüfraum muss qualifiziert sein. Die innere Messung dieses Berichts allein erfüllt dieses Tor nicht.

**Phase 1.3 / PK-18f**

Abnahme:

- Alle Zustandsübergänge aus Abschnitt 2 sind deterministisch getestet.
- Beide Reihenfolgen „binden vor bereit“ und „lange bereit vor erster Bindung“ führen bei leerem Board sicher zur Freigabe.
- Bewegung oder Dart zwischen Vorverifikation und Bindung verhindert eine alte Leerfreigabe.
- Wiederherstellung bekannter Szene erzeugt kein `DART_RECORDED`.
- Wiederherstellungs-LEER erzeugt bei offener Erfassungslücke kein `VISIT_FINALIZED`.
- Würfe während Sperre werden nicht nachgebucht und bleiben manuell behandelbar.
- Wiederholte und verspätete Ereignisse über Bindungs-, Spiel-, Prozess- und Serverwechsel hinweg führen zu keiner doppelten Buchung.
- Wiederherstellungsschutz ist nach Laden aus der Ereignishistorie weiterhin wirksam.
- Manuelle Korrektur, Nachtrag und manuelles Weiter bleiben bedienbar.
- `kamera_zuordnung_unklar` bleibt P1; Capture-Verknüpfung beziehungsweise dokumentierter Auslassungsgrund aus E-51 bleiben erhalten.
- Keine Referenzinstallation außerhalb des geprüften PK-18e-Pfads.

Betroffene Dateien:

`detection/machine.py`, Worker-Ereignis-/Nachweispfade in `live.py`, `app/src/localdarts/live/bridge.py`, erforderliche additive Beobachtungssemantik in `game/commands.py`, `game/match.py`, `game/state.py`, Serialisierung und UI-Hinweise.

Testanker: `test_live_integration.py`, `test_board_finalization.py`, `test_reference_recapture.py`, Worker-/Automatentests sowie neue Wiederherstellungs- und Replay-Verträge.

**Reihenfolge und Konfliktrisiko**

| Reihenfolge | Paket | Schnittgrenze |
|---|---|---|
| Voraussetzung | PK-18g unabhängig abschließen | Git-/Startproblem nicht mit Zustandsumbau vermischen |
| 1 | PK-18a | Prozess- und Sitzungslebenszyklus; noch keine neue optische Freigabe |
| 2 | PK-18e | Einheitlicher verifizierter Referenznachweis einschließlich erweitertem Prüfraum |
| 3 | PK-18f | Zustandsübergänge und Spielwirkung ausschließlich auf diesem Nachweis |

`live.py`, `machine.py` und `bridge.py` bilden gemeinsame Konfliktflächen. Deshalb die drei Implementierungen nacheinander integrieren; unabhängige Analyse oder Vertragsprüfung kann parallel erfolgen. Vor PK-18f müssen Nachweisobjekt, Bindungsbarriere und Beobachtungszweck feststehen.

Jedes Paket erhält ein frisches unabhängiges Review. Der abschließende Integrationstest verwendet echte JSONL-Verarbeitung und persistierte Spielereignisse mit simulierten Bildquellen.

**9. Risiken, Produktentscheidungen und Aufwand**

| Risiko | Konsequenz |
|---|---|
| Kalibrierreferenz selbst fehlerhaft oder verdeckt | Kein unabhängiger Leeranker; kontrollierte Sperre und gesonderte Kalibrierprüfung |
| Äußere Prüffläche passt nicht zur Boardebenen-Ausrichtung | Derzeit wichtigstes technisches Abnahmerisiko von PK-18e |
| Zu flexibles Farbmodell | Objekt könnte wegerklärt werden; globale Begrenzung und räumlich getrennte Kontrolle erforderlich |
| Dünne oder optisch nicht unterscheidbare Strukturen | Keine universelle Objektfreiheitsgarantie aus wenigen Captures ableitbar |
| Archivierung blockiert Beobachtung | Frischen Abschlussnachweis wiederholen oder Beobachtung während Archivierung fortsetzen |
| Spielschutz nur im RAM | Neustart könnte unerwünschte Finalisierung ermöglichen |
| Lange Worker-Läufe | Speicher für Sequenzen, Anfragekennungen und Diagnosehistorie muss begrenzt bleiben, ohne alte Ereignisse wieder zuzulassen |
| Fehler beim Prozessende | „Kameras frei“ erst nach bestätigtem Ende; tatsächliches Treiberverhalten später am Dell prüfen |
| Bestehende PK-16k-Grenzen | Diese Analyse liefert keinen neuen allgemeinen Nachweis gegen sämtliche optischen Doppelbuchungen |

Die belastbare Zusicherung lautet: **Kein Zustands- oder Referenzwechsel ohne den spezifizierten Nachweis; bei fehlendem Nachweis bleibt die Automatik gesperrt.** Ein universeller Beweis gegen jeden denkbaren optisch ununterscheidbaren Dart wäre durch die hier vorhandenen Bilder nicht gedeckt.

Für die technische Umsetzung sind keine neuen Produktentscheidungen zu Schwellen, Wartezeiten oder dem bestehenden P1 erforderlich. Diese Details sind offline zu qualifizieren.

Zwei tatsächliche Bedienentscheidungen bleiben für den Manager beziehungsweise Nutzer:

- **Globales Sitzungsende aus mehreren Browsern:** Empfehlung: Jeder verbundene lokale Browser darf die globale Sitzung ausdrücklich beenden; alle Ansichten zeigen danach denselben Zustand.
- **Sitzungsende bei laufendem Spiel:** Empfehlung: Kameras stoppen, Spiel erhalten und Automatik sperren; kein impliziter Spielabbruch.

Die bereits zurückgestellte Entscheidung P1/P2/P2+ bleibt dem vorgesehenen späteren Nutzertest vorbehalten.

Grobe Aufwandsschätzung in Personentagen, einschließlich gezielter Tests und einer normalen Nachbesserung:

| Paket | Aufwand |
|---|---:|
| PK-18a | 3–5 Tage |
| PK-18e | 4–7 Tage |
| Zusatzreserve für erweiterten Prüfraum | 2–4 Tage |
| PK-18f | 5–8 Tage |
| Unabhängige Reviews und abschließende Integration | zusätzlich 2–3 Tage |

Die größte Unsicherheit liegt im erweiterten Referenzvergleich. Die Messung im inneren Boardbereich ist ermutigend; sie rechtfertigt noch keine Freigabe der vollständigen Referenzübernahme oder des automatischen Entsperrens.
## Manager-Bewertung (21.11.)
- Konzept angenommen: drei getrennte Achsen (Sitzung, physischer Boardzustand, Spielberechtigung); ein gemeinsamer Referenzprüfer
  für alle drei Übernahmepfade; Wegfall der Erstbindungsausnahme in `_resend_leer` zugunsten einer Erstverifikation nach
  Bindungsbarriere; Wiederherstellung ohne Buchung/Finalisierung; persistenter Wiederherstellungsschutz.
- Reihenfolge verbindlich: **PK-18a → PK-18e → PK-18f**, seriell integriert (gemeinsame Dateien `live.py`, `machine.py`, `bridge.py`).
- PK-18e-Abnahmetor: erweiterter Prüfraum (Zahlenring/Surround) muss offline qualifiziert sein; bis dahin keine Freigabe
  automatischer Referenzübernahme. Fällt die Qualifizierung negativ aus, bleibt Referenzübernahme manuell bestätigt (Rückfall).
- Bedienentscheidungen, vorläufig vom Manager nach Empfehlung gesetzt (Nutzer informiert, Einspruch möglich):
  jeder lokale Browser darf die globale Live-Sitzung beenden; Sitzungsende bei laufendem Spiel stoppt Kameras, erhält das
  Spiel und sperrt die Automatik (kein impliziter Abbruch).
- Aufwandsschätzung der Analyse (Personentage) ist für Codex-Durchläufe nicht übertragbar; realistisch mehrere
  Implementierungs-/Reviewrunden je Paket. Live-Test 2 frühestens nach PK-18a+PK-18e+PK-18f.
