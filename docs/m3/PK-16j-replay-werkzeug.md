# PK-16j-a: Replay und Vorher-Nachher-Auswertung

Implementierung mit synthetischen Tests; unabhängige Freigabe ausstehend.
Keine Änderung an Erkennung, Live-Worker oder Originaldaten. Keine Kamerazugriffe.

## Bedienung

Im gewünschten Quellbaum ausführen; dessen `vision/src` muss im `PYTHONPATH` stehen.
Keine eigene venv im Worktree nötig. PowerShell, Pfade an die lokale Umgebung anpassen:

```powershell
$env:PYTHONPATH="$PWD\vision\src"
$python='C:\Users\Darts\Projects\CustomDartSoftware\vision\.venv\Scripts\python.exe'
& $python vision/tools/pk16j_replay.py run `
  --source "$env:USERPROFILE\LocalDartsData\live501" `
  --calibration C:/Users/Darts/Projects/CustomDartSoftware/.local/kalibrierung/2026-11-06_abend `
  --out .local/pk16j/mein-neuer-lauf
& $python vision/tools/pk16j_replay.py compare .local/pk16j/lauf-a .local/pk16j/lauf-b `
  --out .local/pk16j/vergleich
```

`--session 2026-11-12T232929 --session 2026-11-12T235320` beschränkt auf Präfixe;
unbekannte Präfixe sind Fehler. Ohne Filter werden alle Sitzungen und alle Bericht-Darts erfasst.
Bei Filterung werden zusätzlich die nicht zugeordneten Darts der berührten Matches aufgelistet.

`--cameras S15,S20` liefert ausschließlich Bilder und Kalibrierungen dieser Kameras.
Alle sieben nichtleeren Teilmengen von S15/S16/S20 sind möglich; Reihenfolge wird kanonisch sortiert,
doppelte oder unbekannte Kameras werden abgelehnt. Ausgelassene Kameras stehen in `camera_inputs`
als `ablation_omitted` und liefern keine Beobachtung. Keine schwarzen Ersatzbilder.
Der Aufruf von Beobachtung und Fusion bleibt derselbe. **Grenze:** Der echte `feed`-Pfad sperrt bei
fehlenden konfigurierten Kameras (`bilder_fehlen`). Die Ablation misst die Erkennung mit kleinerem
Kamerasatz; sie weist kein Verhalten des Live-Workers bei Kameraausfall nach.

`--truth-rules <datei>` überschreibt die versionierte Vorgabe
`vision/tools/pk16j_truth_rules.json`. Schema `localdarts.pk16j-truth-rules/1`:
Standard `accepted_unconfirmed`; Match-ID → `rule`, `dataset`, optional `evidence`.
`implicit_checked` braucht zwingend einen Beleg. Die Vorgabe aktiviert diese Regel ausschließlich
für den Silbertest. Es gibt keine fest codierten Nutzer-Datenpfade im Werkzeug.

## Ausgaben und Wahrheit

`run` schreibt `darts.jsonl`, `summary.json`, `summary.md`, `source_manifest.json`.
Jede Capture bekommt eine stabile ID aus Sitzung/Capture, Bericht-Darts ohne Capture eine Bericht-ID.
Zeilen enthalten Match/Aufnahme/Dart, Capturepfad, ursprüngliches Live-Ergebnis, endgültigen Bericht-Dart,
Korrekturereignisse mit Sequenz und command_id, Belegstellen des Berichts und Journals,
Beobachtungen (Status/Grund, Spitze/Achse mm, Fläche px), Fusion (Position/Feld, Kameras/Paar,
Grund/Weg, Spread, Qualität) und Laufzeit. `archived_detection` bleibt zum Nachvollziehen erhalten.

| Klasse | Aussage | Positionswahrheit |
|---|---|---|
| `bestaetigt_feld_korrigiert` | Endgültig korrigiertes Feld weicht vom Rohfeld ab | Letzte wirksame Klickposition, falls vorhanden; mm-Toleranz unbekannt |
| `bestaetigt_lage_korrigiert` | Korrigiert, endgültiges Feld gleich Rohfeld | Wie oben |
| `implizit_bestaetigt` | Silber: vom Nutzer geprüft und unkorrigiert als richtig angesehen | Keine vermessene Lage; keine Positionsfehlerstatistik |
| `akzeptiert_unbestaetigt` | Schwarz/07.11.: unkorrigiert, keine Wahrheit | Keine |
| `nicht_vergleichbar` | Keine eindeutige Bindung/Bericht, manuell, entfernt, Leerbild-Neuaufnahme, Boardzustand usw. | Keine |

Zuordnung ausschließlich über `match_id` + `command_prefix`/`seq` → Bericht-`command_id` → `dart_id`.
Aufnahme-ID und ursprüngliche Werte werden auf Widerspruch geprüft. Kein Zeit-/Positionsfallback.
Mehrere Korrekturen bleiben in Reihenfolge sichtbar; die endgültige Berichtansicht entscheidet über
die wirksame Wahrheit (ein Reset macht frühere Korrekturen nicht zur heutigen Wahrheit).
Zwischendurch verworfene/bust-ungültige Würfe werden als physische Darts ausgewertet, entfernte Darts
als nicht vergleichbar. Ein Eingabefehler des Replays steht in `replay_errors`; vorhandene Wahrheit
bleibt erhalten, damit ein fehlendes Ergebnis im Vergleich als Verlust erkennbar bleibt.

`compare` ordnet ausschließlich identische Zeilen-IDs zu. Es gibt für jede Wahrheitsklasse getrennte
Statistiken beider Läufe und eine Liste aller Darts: repariert/verschlechtert (Feld), unverändert,
unbestätigter Feldwechsel, fehlend oder Wahrheit nicht vergleichbar. Positionsänderung und Fehler beider
Läufe stehen je Dart daneben; Verlust und zusätzlicher Treffer sind eigene Flags.
Ein Verlust liegt vor, wenn A eine Trefferposition hat und B für dieselbe ID keine Position **oder
keine Zeile** hat; Zusatz ist die umgekehrte Richtung. Das gilt für alle Wahrheitsklassen und auch
bei Klassenwechsel. JSON enthält Gesamtsummen und `lost_ids`/`additional_ids`; Markdown enthält
die Gesamtsummen und alle IDs mit den Flags. Fehlende Zeilen ohne Position sind keine Treffer.

Feldwechsel sind zusätzlich unabhängig von der Wahrheit in `field_change_ids` sichtbar;
`unjudged_field_change_ids` enthält die Wechsel ohne gemeinsame bewertbare Wahrheit, einschließlich
geänderter Wahrheitsklasse/-werte. Beide ursprünglichen Klassen und Felder bleiben je ID sichtbar.
Ein fehlendes Feld wird als Verlust/Zusatz behandelt, nicht als Wechsel zwischen zwei Feldern.
`repariert`/`verschlechtert` erfordert zwei vorhandene Replayzeilen mit identischer Wahrheitsklasse
und identischen Wahrheitswerten: ausschließlich das Replay-Feld von A wird mit dem Replay-Feld von B
gegen diese gemeinsame Wahrheit verglichen. **Die drei bekannten Replay–Live-Feldabweichungen sind
bereits Bestandteil der Baseline A.** Weder `live`, `archived_detection` noch `live_difference`
werden für diese Einstufung gelesen. Unverändertes A/B ergibt daher niemals „repariert“, selbst
wenn das Replay vom historischen Liveergebnis abweicht.

Der Kopf beider Ausgabeformate nennt Quelle, Kalibrierung und Kameras beider Läufe sowie Größe,
Schnittmenge und einseitige IDs der Capture-Mengen. Unterschiedliche Kamerasätze sind erlaubt und
als Ablationsvergleich gekennzeichnet. Unterschiedliche Quellen, Kalibrierungen oder Wahrheitsregeln
erzeugen deutliche Warnungen; vorhandene Inhaltsmanifeste erkennen auch Änderungen am gleichen Pfad.
Fehlende Laufmetadaten werden als Warnung genannt. Dafür werden nur die Laufartefakte gelesen.
Statistiken je Lauf umfassen dessen **gesamte** Capture-Menge mit dessen eigener Wahrheit, nicht nur
die Schnittmenge. Bei verschiedener Wahrheit sind sie keine gemeinsame Qualitätsdifferenz.
Fehlende Position zählt gegen vorhandene Feldwahrheit als falsch/fehlend. Positionsfehler werden nur
bei vorhandener Klickwahrheit und Replayposition berechnet; fehlende Position/Wahrheit wird mit IDs
aufgelistet. Median/P90/Max enthalten jeweils ihre Stichprobengröße. Falsche `SICHER` und >50-mm-Fehler
werden je Klasse getrennt gezählt; implizite Bestätigung bleibt von expliziter Korrektur unterscheidbar.
Falsche `SICHER` und >50-mm-Fehler enthalten Beleg-IDs auch für nur einseitig vorhandene oder anders
klassifizierte Zeilen. Ohne Wahrheit wird daraus kein Fehler. Kamerabeteiligung, Ablehnungsgründe
und Laufzeit stehen in beiden Statistiksätzen; Kamerabeteiligung und Gründe auch als Markdown-Tabelle.
Ohne `--out` erscheinen Markdown und JSON auf stdout, sonst in `compare.md`/`compare.json`.

## Livepfad und reproduzierbare Grenzen

Der Adapter ruft die aktuelle `DetectionMachine._evaluate` mit Standard-`MachineConfig` auf.
Damit bleiben Maskenvorverarbeitung, Crop, Altdartbehandlung, `_agreeing_tips`, `observe_camera`,
`fuse` und Qualitätseinstufung im Produktcode. Keine kopierte Erkennungslogik, keine Parameterabstimmung.
Die privaten Schnittstellen sind absichtlich direkt genutzt: Bei deren Änderung müssen die
Adaptertests und die dokumentierte Rekonstruktion geprüft werden.

Die Homographie wird wie in `LiveWorker._prepare_machine` per `dataclasses.replace` eingesetzt,
allerdings mit der **archivierten** Kompensation statt erneutem Fit auf eventuell belegten Bildern.
Alle übrigen Kalibrierbestandteile stammen aus `--calibration`; Hashvergleich mit den archivierten
Boarddateien steht pro Sitzung in `calibration_checks` (Abweichungen sind dort ausdrücklich sichtbar).

Zwei Standbilder enthalten weder die Startreferenz des Workers noch sämtliche Leerbestätigungen,
Wackelbewegungen, Handabdeckungen, Entnahmen oder Frische-/Identitätsnachweise. Daher:

- `_base` = archiviertes before, `_current` = after; direkter Auswertungsaufruf ohne zeitliche Gates.
- Feste `_detection_empty` = erstes Wurf-before der Sitzung. Laufende `_empty` = erstes before der
  jeweiligen Aufnahme/Bindung; Altdarts aus vorherigen Replay-Ergebnissen innerhalb derselben Bindung.
- Board-/Leerbild-Captures werden aufgeführt, aber nicht als Würfe erkannt. Nicht gebuchte
  Wurf-Captures werden trotzdem erkannt und ohne Wahrheit separat aufgeführt.
- Bei keinem ausgegebenen Dart bleiben Position und Feld leer. Eine separat benannte
  `diagnostic_fusion` erklärt die Beobachtungen; sie wird niemals als Treffer gewertet.
- `runtime_ms` misst `_evaluate` inklusive seiner internen Verarbeitung; Bildlesen, Hashen,
  Rekonstruktion der Referenzgrenzen und zusätzliche Diagnose bei fehlendem Dart sind ausgeschlossen.
  Damit wird Erkennungszeit verglichen, kein Worker-Durchsatz oder Gesamtlatenz.
- `live_difference` vergleicht gegen ursprünglich gebuchte Werte (nicht gegen Korrekturen),
  zählt Feldwechsel und Positionsabweichung >1e-6 mm und zeigt je Kamera Flächen-/Statusunterschiede.
  Rekonstruierte Referenzen beeinflussen die Reinigung verschwundener Pixel und Altdartmasken;
  kleine Lageabweichungen sind deshalb möglich. Jede Abweichung bleibt im Datensatz sichtbar.

`summary.json` enthält diese Abweichungen, Quellbaum-HEAD, Hashes der Erkennungsdateien,
Werkzeughash, Konfiguration und Python/OpenCV/NumPy-Versionen. Für Vorher/Nachher dieselben
Quelldaten, Kalibrierung, Wahrheitsregeln und Kameraauswahl verwenden; Quellbaum und Laufordner benennen.
Das Werkzeug überschreibt keinen Laufordner. Ausgabe innerhalb/oberhalb von Quelle oder Kalibrierung
wird vor Schreibzugriff abgelehnt, auch im Compare bei vorhandener Laufmetadatei.
Quelle und Kalibrierung werden vollständig vor/nachher gehasht; bei Änderung gibt es kein gültiges Ergebnis.
Es wird keine Verbindung zur Original-SQLite geöffnet. Holdout-Pfade sind gesperrt.

## Tests

Betroffene Dateien strikt nacheinander, keine volle Suite, kein `--basetemp` im Repository:

```powershell
& $python -m pytest vision/tests/test_pk16j_replay.py --tb=short -q -p no:cacheprovider
& $python -m pytest vision/tests/test_pk16_live_auswertung.py --tb=short -q -p no:cacheprovider
```

Synthetisch: Wahrheitsklassen, mehrfache Korrekturen/Schlüssel/Widersprüche, manuelle/fehlende Fälle,
alle sieben Kameraauswahlen mit echtem Automaten, Compare inklusive Verlust/Zusatz,
Ausgabeschutz und unveränderte Eingabe. Audit-Regressionsfixtures prüfen Leerbild- und ungebundene
Captures vollständig einschließlich Hashjournal. Kein Echtdatenzugriff in diesen Tests.
Nach Review Runde 1: rote Regression zuerst (18 fehlgeschlagen, 33 bestanden), danach Replay
56 bestanden und Audit 33 bestanden, strikt nacheinander. Neue Regressionen: Verlust/Zusatz in
allen Klassen, fehlende Zeilen, geänderte Wahrheit, vollständige laufbezogene Zähler, Ablationskopf,
Metadaten-/Inhaltswarnungen und Ausschluss historischer Livewerte aus Repariert/Verschlechtert.
Unabhängige Freigabe der Nachbesserung steht aus.

## Gemessene Baseline am 13.11.2026

Ausgabe: `C:\Users\Darts\Projects\CustomDartSoftware\.local\pk16j\baseline-4a7a2fa\`.
Alle drei Kameras, alle sieben Sitzungen einschließlich Vorläufen. Quellbaum-HEAD `6127211`
(PK-16h integriert); `detection/*` ist gegenüber `4a7a2fa` unverändert. Die Änderung in `live.py`
betrifft ausschließlich die Schlussprüfung der Leerbild-Neuaufnahme. Konfiguration und Datei-Hashes
stehen im Lauf. Quelle und Kalibrierung vor/nachher vollständig hashgleich; alle 21
Kamera-/Sitzungs-Vergleiche mit den archivierten Kalibrierdateien passen. Keine Replay-Eingabefehler.

| Datensatz | automatische Darts | Feld korrigiert | nur Lage korrigiert | implizit | unbestätigt | Replay Feld richtig/falsch gegen vorhandene Wahrheit | Feldabweichungen Replay–Live |
|---|---:|---:|---:|---:|---:|---|---:|
| 07.11., 17:21 | 6 | 0 | 1 | 0 | 5 | 0 / 1 | 1 |
| 07.11., 17:30 | 28 | 3 | 1 | 0 | 24 | 1 / 3 | 1 |
| Schwarz 1 | 62 | 9 | 1 | 0 | 52 | 2 / 8 | 1 |
| Schwarz 2 | 28 | 5 | 1 | 0 | 22 | 1 / 5 | 0 |
| Silber | 53 | 4 | 14 | 35 | 0 | 49 / 4 | 0 |

Schwarz gesamt: **90 Darts, 14 Feld- und 2 Lagekorrekturen**, 74 unbestätigt.
Silber: **53 Darts, 4 Feld- und 14 Lagekorrekturen**, 35 implizit bestätigt.
Die erwarteten Klassen stimmen vollständig. Schwarz hat im Replay 3/13 richtige/falsche
bestätigte Felder statt historisch 2/14; das ist eine Rekonstruktionsabweichung, kein gemessener
Fortschritt der Erkennung. Keine Feldfehlerwertung der unbestätigten Darts.

Zusätzlich 67 nicht vergleichbare Captures: 62 Boardzustände, 2 Leerbild-Neuaufnahmen,
3 Wurf-Captures ohne eindeutige Buchung. Die beiden Vorläufe enthalten zusammen 2 Captures und
0 gebuchte Darts (Silbervorlauf ohne Captures). Insgesamt 244 Zeilen / 177 automatische Darts.
Keine verlorenen oder zusätzlichen gebuchten Treffer gegenüber Live. Drei `SICHER` im Silbertest,
alle implizit bestätigt, keines mit falschem Feld; keine explizit korrigierte Position ist `SICHER`.

174/177 Felder entsprechen Live. Alle 177 Positionen unterscheiden sich bei der strengen
1e-6-mm-Grenze; 151 liegen höchstens 1 mm, 169 höchstens 5 mm von Live entfernt.

| Datensatz | Lage Replay–Live Median / Max mm | Anzahl >1 mm |
|---|---|---:|
| 07.11., 17:21 | 1,020 / 18,482 | 3 |
| 07.11., 17:30 | 0,191 / 7,446 | 4 |
| Schwarz 1 | 0,268 / 8,968 | 14 |
| Schwarz 2 | 0,203 / 9,607 | 2 |
| Silber | 0,094 / 3,018 | 3 |

Die drei Feldabweichungen sind in `summary.json:live_differences` und `darts.jsonl` einzeln belegt:

- 07.11. 17:21, `v0002-d3`, `binding-2-seq-10`: S20 → S5, 18,482 mm.
  S15-Fläche +5162 px (`zu_klein` → `ok`), S20 +4977 px (`zu_klein` → `nicht_laenglich`);
  Live nur S16 (`eine_kamera`), Replay anderer Fusionsweg (`uneinig`). Hier fehlen dem rekonstruierten
  Altdartzustand die Zwischenbilder; große zusätzliche Maskenteile bleiben stehen. Bestätigte Lageklasse,
  im Replay falsches Feld. Die genaue fehlende Zwischenbewegung ist aus zwei Standbildern nicht nachweisbar.
- 07.11. 17:30, `v0009-d3`, `binding-21-seq-45`: S10 → S15, 2,890 mm.
  S15/S20 wechseln von `ok` auf `mehrdeutig`, Flächen +8/+45 px;
  Fusionsweg `endpunkt` → `mehrdeutig`. Unbestätigter Feldwechsel, keine Fehlerwertung.
- Schwarz 1, `v0005-d1`, `binding-10-seq-22`: S1 → T1, 2,237 mm.
  Flächen S15/S16/S20 +245/−7/+28 px, Fusionsweg `uneinig` → `mehrdeutig`.
  Das korrigierte Endfeld ist T1; der Replaytreffer fällt durch die Rekonstruktion auf die richtige Drahtseite.

Bei den kleinen Flächenänderungen ist die nicht archivierte feste Startreferenz als Unterschied
im Rechenweg belegt: Sie bestimmt, welche verschwundenen Pixel `_evaluate` aus `after` entfernt.
Die konkrete historische Referenz und damit deren exakter Anteil sind nicht rekonstruierbar.
Dies begrenzt die Baseline als Live-Reproduktion; Vorher/Nachher muss denselben Adapter nutzen.
Laufzeitmedian `_evaluate`: je Wahrheitsklasse rund 211–259 ms auf diesem Rechner, keine Hardwaremessung.

Echtdaten-Audit ebenfalls erfolgreich: Worktree `.local/pk16j/audit-current/`, 244 Captures,
177 gebuchte Darts, Quellbytes unverändert; eigene ungebundene Klassen: 1 ohne Spielbindung und
2 Leerbild-Neuaufnahmen. Baseline-Selbstvergleich in `.local/pk16j/baseline-self-compare/`:
74 unverändert mit Wahrheit, 103 unverändert unbestätigt, 67 nicht vergleichbar, 0 Verluste/Zusätze.
Nach Review Runde 1 erneut mit korrigiertem Compare ausgeführt:
`.local/pk16j/baseline-self-compare-review1/`, identische Klassenzahlen, **0 Verluste, 0 Zusätze,
0 Feldwechsel, keine Warnungen**. Baseline-Dateien unverändert; kein erneuter Erkennungslauf nötig.
