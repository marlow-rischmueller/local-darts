# PK-11c Aufnahmepläne

Zweck: reproduzierbare Sollpositionen für Lokalisierung, Feldentscheidung, Grenzen,
Cluster, Verdeckung und Aufnahmeablauf. **hand_platziert, ersetzt keine Wurfprüfung**
(insbesondere keine Aussage über Einschlagdynamik oder Bewegungsunschärfe).
Sollposition und bestätigte Wahrheit bleiben getrennt; Grafik-Klicks sind keine
Millimetermessung. Feld, tatsächliche Verdeckung und Positionsunsicherheit bestätigen.

Generator: `vision/tools/pk11_make_plans.py`, Seed `20261106`, keine Zeit-/Hardwareabhängigkeit.
Aus dem Worktree in PowerShell:

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'vision/src'
& 'C:\Users\Darts\Projects\CustomDartSoftware\vision\.venv\Scripts\python.exe' vision/tools/pk11_make_plans.py
```

Schreibt `vision/datasets/plans/{probe,haupt}-v1.json` und die drei Haupt-Teilpläne;
ein vorhandenes `haupt-v1.json` bleibt bytegleich. Prüft Geometrie, Ringzonen,
berechnete Grenzabstände, Zustandsfolgen, Klassenabdeckung und alle Dateien mit
`load_plan`. Koordinaten: Bullmitte, x rechts, y oben, 20 oben; Maße in mm.
Sektorabstand ist der senkrechte Abstand zum Draht, kein Bogenmaß.

## Probe: vollständige Reihenfolge

25 Platzierungen, acht Szenen/Familien `PF01..PF08`, Split `probe`.
**Vor jeder Szene Board leer prüfen und Leerreferenz erfassen.** Nach jeder
Platzierung Ruhe/Aufnahme und manuelle Bestätigung abwarten. Jede abschließende
Entnahme erfordert erneute technische Leerprüfung und ausdrückliche Bestätigung.
„Innen/außen“ bezeichnet die radiale Seite der genannten Grenze.

| Schritt | Aktion / Sollposition |
|---|---|
| P01-01 | Dart 1 von 3: D20, Ringmitte |
| P01-02 | Dart 2 von 3: T19, Ringmitte |
| P01-03 | Dart 3 von 3: S11, äußeres Single mittig |
| P01-04 | Entfernen [1,2,3], erneut leer prüfen/bestätigen |
| P02-01 | Dart 1 von 3: D20, Ringmitte |
| P02-02 | Dart 2 von 3: D20, 5 mm tangential neben Dart 1 |
| P02-03 | Dart 3 von 3: T20, 2 mm innen an `triple_aussen` |
| P02-04 | Entfernen [1,2,3], erneut leer prüfen/bestätigen |
| P03-01 | Dart 1 von 3: D25, Zentrum |
| P03-02 | Dart 2 von 3: S25, 2 mm außerhalb `bull_innen`, oben |
| P03-03 | Dart 3 von 3: S25, radial mittig, gegenüber unten |
| P03-04 | Entfernen [1,2,3], erneut leer prüfen/bestätigen |
| P04-01 | Dart 1 von 3: D16, 2 mm außen an `double_innen` |
| P04-02 | Dart 2 von 3: S16, 2 mm innen an `double_innen`, 12 mm tangential versetzt |
| P04-03 | Dart 3 von 3: T10, 2 mm innen an `triple_aussen` |
| P04-04 | Entfernen [1,2,3], erneut leer prüfen/bestätigen |
| P05-01 | Dart 1 von 3: S20, äußeres Single, 2 mm auf S20-Seite von S20/S5 |
| P05-02 | Dart 2 von 3: S1, äußeres Single, 2 mm auf S1-Seite von S20/S1 |
| P05-03 | Dart 3 von 3: S18, inneres Single, 2 mm auf S18-Seite von S18/S4 |
| P05-04 | Entfernen [1,2,3], erneut leer prüfen/bestätigen |
| P06-01 | Dart 1 von 3: S17, 2 mm außen an `triple_aussen` |
| P06-02 | Dart 2 von 3: T19, 2 mm innen an `triple_aussen` |
| P06-03 | Dart 3 von 3: S3, 2 mm innen an `triple_innen` |
| P06-04 | Entfernen [1,2,3], erneut leer prüfen/bestätigen |
| P07-01 | Dart 1 von 3: S6, äußeres Single mittig |
| P07-02 | Dart 2 von 3: S6, 8 mm radial außen neben Dart 1; Überlappung erwartet |
| P07-03 | Dart 3 von 3: S6, 10 mm tangential neben Dart 1; Überlappung erwartet |
| P07-04 | Entfernen [1,2,3], erneut leer prüfen/bestätigen |
| P08-01 | Dart 1 von 3: D12, Ringmitte |
| P08-02 | Dart 2 von 3: T14, Ringmitte |
| P08-03 | Dart 3 von 3: S9, äußeres Single mittig |
| P08-04 | Nur Dart 2 entfernen; [1,3] bleiben, Leer-Vergleich erkennt versehentlich vollständige Entnahme |
| P08-05 | Dart 2 von 3: neu auf S8, inneres Single mittig |
| P08-06 | Entfernen [1,2,3], erneut leer prüfen/bestätigen |

Nach der Probe Bildqualität, drei Kameraidentitäten, Originalbilder/Bursts,
Metadaten, Zustandsverknüpfung, Stabilitätserkennung, Bestätigungen und fehlende/
beschädigte Dateien prüfen. Hauptaufnahme erst nach bestandener technischer Prüfung.

## Hauptplan und Abdeckung

125 Platzierungen in 51 Szenen; mit geeigneter vollständiger Probe insgesamt 150.
`dart_set`: 1 = Standard, 2 = kürzer. Familien verwenden genau ein Set.
Set 1: **86/125 (68,8 %)**, Set 2: **39/125 (31,2 %)** Platzierungen;
dev 60/27, holdout 26/12 (Set 1/2). Set-2-Familien:
HF05, HF10, HBF2, HMF2, HF03. Reihenfolge dev Set 1 → dev Set 2 →
holdout Set 2 → holdout Set 1: nur zwei Wechsel. Das Banner nennt das Set durchgehend.
Set 2 enthält Bull/Miss 3/2, Double-/Triple-/Sektorgrenzen 10/12/6,
Cluster 2 und Teilentnahme 1. Seltene Holdout-Klassen Bull, Miss und Teilentnahme
haben jeweils nur eine Familie und bleiben deshalb dort vollständig bei Set 1.
`probe-v1.json` bleibt unverändert, SHA256
`29c2d9742a3df644082037bc04676e5c1026bbf1b05a0865693b855627df005f`.
Mehrere Klassen dürfen dieselbe Platzierung verwenden. Zeilen mit Grenzen zählen
Platzierungen, Cluster/Verdeckung/Teilentnahme zählen Szenen.

| Merkmal | dev | holdout | Gesamt |
|---|---:|---:|---:|
| Platzierungen | 87 | 38 | 125 |
| Szenen / Familien | 35 / 11 | 16 / 5 | 51 / 16 |
| Bull / Outer Bull zusammen | 7 | 3 | 10 |
| Miss im Surround, r 178–195 | 4 | 1 | 5 |
| Double/Single-Grenze | 20 | 10 | 30 |
| Triple/Single-Grenzen | 28 | 12 | 40 |
| Nachbarsektorgrenzen | 19 | 6 | 25 |
| Drei-Dart-Cluster / Verdeckungen | 3 / 3 | 2 / 2 | 5 / 5 |
| Teilentnahmen | 3 | 1 | 4 |
| Ein-/Zwei-/Drei-Dart-Szenen | 5 / 11 / 19 | 4 / 3 / 9 | 9 / 14 / 28 |

Jeder Sektor hat **mindestens fünf** Platzierungen (20, 13, 2, 7, 14 jeweils sieben;
übrige fünf), jeweils mindestens einmal inneres Single, äußeres Single, Double und
Triple. Der Generator druckt die vollständige Sektortabelle. Beide Splits enthalten
alle Klassen, beide Seiten der Double-Innen- und beider Triple-Grenzen mit 2 und
4 mm Abstand sowie Sektorgrenzen in allen vier Ringbereichen. Cluster haben drei
Spitzen im selben Feld, paarweise 4/4/8 mm Abstand; jeweils Dart 2/3 erwartet verdeckt.
Zwei nahe plus einer weit, verschiedene Felder/Ringbereiche und Teilentnahmen sind
gezielt enthalten. Einzelszenen entstehen vor allem an Triple-Grenzen und beim Miss;
auch jede Mehrdart-Szene liefert die aufeinanderfolgenden Belegungszustände.

Alle 20 Winkelrichtungen und alle Quadranten sind vertreten. Die fünf Cluster
liegen winkelgleichmäßig bei 0°, 72°, 144°, 216°, 288°. Kamerapositionen sind noch
unbekannt: Nähe zu tatsächlichen Kamera-Verbindungslinien vor Ort prüfen und
protokollieren; gleichmäßige Winkelabdeckung ersetzt diese konkrete Prüfung nicht.

## PK-11e: Hauptaufnahme in Teilen

**Heute nur `vision/datasets/plans/haupt-v1-teil1.json`: 60 Platzierungen,
23 ganze dev-Szenen.** `haupt-v1-teil2.json` enthält die übrigen 27 dev-Platzierungen
in 12 Szenen; `haupt-v1-holdout.json` alle 38 Holdout-Platzierungen in 16 Szenen.
Die `plan_id` entspricht jeweils dem Dateistamm. Alle drei bilden eine vom
Generator geprüfte exakte Partition von `haupt-v1.json`; Szenen einschließlich
IDs, Familien, Splits, Schritten und `dart_set` bleiben unverändert.

Teil 1: Bull/Outer Bull 7, Miss 4, Double-/Single-Grenzen 15,
Triple-/Single-Grenzen 18, Sektorgrenzen 13; Cluster/Verdeckung 1/1,
Teilentnahmen 3, Ein-/Zwei-/Drei-Dart-Szenen 2/8/13. Zwei nahe plus einer weit
und alle vier Feld-Ringbereiche sind enthalten. Alle Klassen kommen bereits
innerhalb der ersten 16 Platzierungen vor, also vor einem Drittel. Die feste
Reihenfolge mischt Klassen innerhalb jedes Set-Blocks: Set 1 (20 Platzierungen)
→ Set 2 (18) → Set 1 (22), zwei Wechsel; gesamt Set 1/2 = 42/18 (70/30 %).

Alle **14 verfügbaren dev-Sektoren** sind mit jeweils 3–4 Platzierungen vertreten.
Alle 20 sind unter den Vorgaben unmöglich: 6, 8, 9, 11, 13 und 14 liegen im
unveränderten Hauptplan ausschließlich im Holdout und werden nicht vorgezogen.

Später Teil 2 in seiner festen Reihenfolge aufnehmen; abgeschlossene Szenen
nicht nochmals über den vollständigen Hauptplan aufnehmen. Bei Unterbrechung
den Stand protokollieren, unvollständige Szenen kennzeichnen und nach den
bestehenden Regeln fortsetzen/wiederholen; Familien und Splits beibehalten.
**Holdout an einem anderen Tag** aufnehmen und erst nach Einfrieren des
Verfahrens gemäß den folgenden Zugriffsregeln auswerten.

## Vorab festgelegter Split und Datennutzung

Benachbarte Sektorpaare einschließlich naher Grenzvarianten bilden `HF01..HF10`.
Holdout: **HF03, HF08, HF09**, übrige sieben Familien dev. Bull-Familien HBF1/2
und Miss-Familien HMF1/2 sind dev, HBF3/HMF3 holdout. Damit liegen insgesamt
11/16 Familien (68,75 %) in dev, 5/16 (31,25 %) in holdout; auch Cluster und
Verdeckungen sind mit 3:2, Teilentnahmen mit 3:1 aufgeteilt. Keine Familie wechselt
den Split. Beide Splits enthalten alle Klassen; seltene Klassen erlauben nur
gerundete Verhältnisse. Split nach Familien verhindert nahezu identische
Grenzvarianten in Entwicklung und Test. **Alle dev-Szenen zuerst, danach holdout**,
innerhalb des Blocks feste JSON-Reihenfolge. So bleiben dev-Daten bei Unterbrechung nutzbar.

Probe nach Qualitätsprüfung ausschließlich dev zuordnen; `split=probe` bleibt im
Originalplan als Herkunft erhalten, niemals nachträglich Holdout daraus machen.
Abweichende tatsächliche Felder bestätigen/korrigieren, Sollwerte nicht übernehmen.
Ungültige/unbestimmte Aufnahmen erhalten Gründe; keine Auswahl nach Methodenerfolg.
Wiederholungen und eng verwandte Varianten behalten Familie/Split. Originalbilder,
Frames desselben Bursts und Zustände derselben Szene nie auf verschiedene Splits verteilen.

Nur dev für Parameter, Merkmale, Schwellen, Modellwahl und Fehlersuche verwenden.
Vor Testzugriff Verfahren/Version, Parameter, Auswertung und Ausschlussregeln
einfrieren. Holdout nur explizit mit protokolliertem Zugriff auswerten, keine
laufende Optimierung daran. Nach Anpassungen aufgrund des Holdouts ist er
Entwicklungswissen; für einen unabhängigen Test neue Familien aufnehmen.

## Vorab festgelegte Auswertegrößen

- Feldkorrektheit: exaktes bestätigtes Feld einschließlich S/D/T, S25/D25 und MISS;
  korrekte / alle gültigen bestätigten Ziele. Nicht erkannte Ziele zählen als Fehler.
- Sicherheit: Anteil `SICHER` an allen gültigen Zielen; falsch `SICHER` sowohl /
  alle gültigen Ziele als auch / alle `SICHER`-Ausgaben. Nenner und Fallzahlen angeben.
- Position: euklidischer Fehler in Board-mm, Median und P90, nur bei dokumentierter
  Istposition; Unsicherheit und Messmethode getrennt ausweisen, Sollwerte nicht als Wahrheit.
- Aufnahmekette: vollständige gültige Schritte / geplante Schritte, Fehlalarme,
  fehlende/duplizierte Frames, unbestätigte Leerzustände und manuelle Rückfälle zählen.
- Laufzeit auf dem Dell: Median/P95 der Verarbeitungszeit pro Zustand sowie CPU-Zeit;
  identische Bilder, Hardware, Warm-up und Messgrenzen für alle Verfahren.
- Jeweils zusätzlich nach Cluster/Verdeckung, Ring-/Sektorgrenze, Bull/Miss und
  Belegung 1/2/3 ausweisen. Unbestimmte Wahrheit separat zählen; keine Genauigkeitsquote
  dafür. Bursts und wiederkehrende Darts sind keine unabhängigen Stichproben;
  Vergleiche über dieselben Szenen/Familien durchführen, kleine Fallzahlen nennen.

Offen vor Ort: Kamera-Verbindungslinien, tatsächlich sichtbare Verdeckungen,
praktisch erreichbare 2-mm-Sollabstände und gemessene Positionsunsicherheit.

Loader-Abweichung vom Vertrag: Bei Sektorgrenzen vergleicht `plan.py` für `side`
nur die Sektornummer (würde also z. B. `D20` als Seite eines `S20`-Ziels zulassen).
Der Generator prüft strenger immer `side == field`; alle Pläne erfüllen den Vertrag.
