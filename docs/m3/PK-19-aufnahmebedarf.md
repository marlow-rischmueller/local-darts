# PK-19: Bedarf an neuen realen Testaufnahmen

Stand 20.11.2026, aktualisiert 21.11.2026 (Dartsets, E-56), Manager (Opus 5.5). Planungsdokument, keine Messung. Zahlen sind, wo nicht anders begründet,
**vorläufige Planungsschätzungen**. Zählung immer in unabhängigen Darts (ein Dart = ein Wurf bzw. eine
Platzierung), nie in Bildern oder Bildsätzen.

## 1. Vorhandene Daten und Abdeckung

| Datensatz | Art | Darts | Wahrheit | Bereits in Entwicklung betrachtet |
|---|---|---:|---|---|
| Probe 06.11. | handplatziert, Set 1 | 25 | Feld + Soll-Lage je Dart (Plan) | ja (PK-14, PK-16i) |
| Teil 1 06.11. | handplatziert, 49 Set 1 / 11 Set 2 | 60 | Feld + Soll-Lage je Dart (Plan) | ja |
| Live 07.11. | geworfen | 34 | nur 6 korrigiert, Rest unbestätigt | ja |
| Spieltest 2, 12./13.11. | geworfen, **schwarz** | 90 | 14 Feld- + 2 Lagekorrekturen, **74 unbestätigt** | ja |
| Spieltest 3, 13.11. | geworfen, **silber** | 53 | 4 Feld- + 14 Lagekorrekturen, 35 implizit bestätigt | ja |

Abdeckung handplatziert (PK-11f): Single 40, Double 17, Triple 14, Bull 10, Miss 4; Sektor 13 fehlt, 8/9/11/14 je
einmal. Teil 2 (Plan `haupt-v1-teil2.json`, ~27 Platzierungen) und Holdout (`haupt-v1-holdout.json`, 38
Platzierungen in 16 Szenen) sind **nicht aufgenommen**.

## 2. Erkannte Datenlücken

1. **Keine unabhängige Prüfmenge.** Alle vorhandenen Daten wurden in PK-14/PK-16i zur Entwicklung genutzt. Die
   Verbesserungen (Schwarz 3/13 → 14/2, Silber 49/4 → 51/2, Hand 70/15 → 78/7) sind daher Entwicklungszahlen.
2. **Schwarze Darts: Auswahlverzerrung.** Die Zahl 14/2 bezieht sich nur auf die 16 Darts, die der Nutzer im Spiel
   korrigiert hatte – also auf ursprünglich falsch erkannte. Für 74 schwarze Darts gibt es keine Wahrheit; eine
   Trefferquote für Schwarz ist nicht bestimmbar.
3. **Keine explizite Bestätigung richtiger Felder bei Würfen.** „Unkorrigiert“ ≠ „bestätigt“ (Silber: implizit).
4. **Sektoren 13, 8, 9, 11, 14** kaum vorhanden; Doubles/Triples dünn je Sektor.
5. **Enge Gruppen und Verdeckung** nur wenige Fälle (handplatziert, Cluster-Familien); bei Würfen unbekannt.
6. **Kameraausfall/Verzögerung (PK-16k)** nur simuliert; **es gibt keine kontinuierliche Echtaufnahme** – alle Archive sind Einzelbursts (E-44), das neue Zeitgating ist am echten Strom unbelegt. E-41 verlangt einen Prüfpunkt am Board (Latenz,
   Sperrquote bei schnellem Sichtwechsel).
7. **Lagesprung mit steckenden Darts (PK-16g)**: nur 3 synthetische `xfail`-Tests, keine echte Aufnahme.
8. **Beleuchtung**: alle Daten mit Lichtring an, Raumlicht unverändert; keine Variation.
9. **Weitere Dartmodelle** (andere Schäfte/Flights) fehlen ganz.

## 3. Dartsets: was für die Bildverarbeitung zählt (Stand 21.11.2026)

Der Nutzer hat 5–7 verschiedene Sets. Für die Erkennung zählen diese Unterschiede, nach Wirkung geordnet:

| Merkmal | Wirkung in der Erkennung | Beleg im Projekt |
|---|---|---|
| Barrelfarbe/-oberfläche (schwarz matt, silber glänzend, farbig) | Kontrast zur Boardfläche, Differenzmaske, Schatten/Reflex; Schwarz war vor PK-16i deutlich schlechter (3/13) | PK-16i, Spieltest 2/3 |
| Gesamtlänge, Schaftlänge | Achslänge im Bild; PK-16k nimmt höchstens 180 mm Dartlänge an (`L_max`), Achsrichtung aus der Silhouette | E-56, Designanalyse G2 |
| Schaft- und Flightfarbe/-form | Flight verdeckt Nachbardarts, Silhouette am hinteren Ende, Verwechslung mit Schatten | PK-16e (Gabel-/Schattenmasken) |
| Barreldicke | Breite der Silhouette, Grenze „einseitige Bildänderung vs. naher Folgedart“ (g_max) | E-56, G5 |
| Gewicht | nur indirekt (Steckwinkel, Nachsacken) | – |

**Auswahl für Termin 1: vier Sets, nicht alle.** Mehr Sets mit wenigen Würfen geben keine belastbaren Quoten.

| Set | Auswahl | Zweck | Würfe min / Ziel |
|---|---|---|---:|
| **S-SCHWARZ** | bisheriges schwarzes Set | schwächster bekannter Fall; erstmals Quote mit bestätigter Wahrheit | 60 / 120 |
| **S-SILBER** | bisheriges silbernes Set | Vergleich zu Schwarz, Regression | 60 / 120 |
| **S-KONTRAST** | das Set, das sich von beiden **am stärksten** unterscheidet: zuerst **Gesamtlänge** (längstes oder kürzestes), dann **Flight/Schaft** (z. B. sehr heller, transparenter oder großflächiger Flight), dann **farbiger Barrel** | prüft die Annahmen 180 mm und Silhouette | 45 / 90 |
| **S-NEU (Prüfmenge)** | ein weiteres, bisher nie verwendetes Set, nicht extrem (z. B. mittlere Länge, andere Oberfläche) | **reine Generalisierungsprüfung**, wird nie zur Abstimmung genutzt | 30 / 60 |

Begründung: Zwei bekannte Sets messen den Fortschritt, ein bewusst extremes Set deckt Annahmen der Geometrie auf, ein
unberührtes Set misst ehrlich, ob die Erkennung verallgemeinert. Weitere Sets bringen erst etwas, wenn S-KONTRAST eine
Schwäche zeigt (dann gezielt ein Set mit derselben Eigenschaft an Termin 2).

**Vor dem Termin vom Nutzer je Set notieren** (2 Minuten, Lineal genügt): Name, Gesamtlänge in mm (Spitze bis Flightende),
Barrelfarbe/-oberfläche, Schaftlänge (kurz/mittel/lang), Flightform und -farbe. Im Bestätigungsmodus wird der Set-Name als
„Dartmodell“ eingetragen (z. B. `S-SCHWARZ`, `S-SILBER`, `S-KONTRAST-lang`, `S-NEU-gold`). **Ist ein Set länger als 180 mm,
bitte ausdrücklich melden** (PK-16k-Annahme).

## 4. Aufnahmeplan (priorisiert)

| # | Zweck | Set | Darts min / Ziel | Ablauf | Bestätigung | Prio | Verwendung |
|---|---|---|---:|---|---|---|---|
| P | Prüfpunkte Software (PK-16h 7–9, Entnahme, Korrektur) | beliebig | – | Anleitung `PK-19-livetest-anleitung.md` Teil B | Strichliste | 1 | Abnahme |
| F | PK-16k Latenz/Verdeckung | S-SILBER | 15 / 30 | schnelle Würfe, enge Gruppen T20 | Buchungen je Wurf | 1 | Abnahme E-41/E-56 |
| A | Trefferquote Würfe | S-SCHWARZ | 60 / 120 | 501 DO, je Runde ein gewähltes Ziel | **jeden** Dart | 1 | ungerade Spiele Entwicklung/Regression, gerade Spiele Holdout |
| B | dto. | S-SILBER | 60 / 120 | wie A | jeden Dart | 1 | wie A |
| X | Kontrast | S-KONTRAST | 45 / 90 | wie A | jeden Dart | 1 | Entwicklung (Annahmen prüfen) |
| N | Generalisierung | S-NEU | 30 / 60 | wie A | jeden Dart | 2 | **nur Holdout** |
| K | g_max: ruhende Darts, Selbstveränderung | je 3 Darts S-SCHWARZ und S-SILBER | 2 × 10 min | Darts stecken, niemand im Bild | – | 2 | PK-16k Grenze (E-56) |
| E | Enge Gruppen / Verdeckung | gemischt | 30 / 60 | T20, T19, Bull, Abstand < 15 mm | jeden Dart, Verdeckung notieren | 3 | Entwicklung PK-16e |
| G | Lagesprung (PK-16g) | beliebig | 5 / 10 Ereignisse | 2–3 Darts stecken, Board leicht anstoßen | keine neuen Treffer erwartet | 3 | Entwicklung PK-16g |
| C | Holdout handplatziert | Set 1 + Set 2 | 38 / 38 | Plan `haupt-v1-holdout.json` | Feld + Soll-Lage | **Termin 2** | nur Abschlussprüfung |
| D/H/I/J | Sektorlücken, Teil 2, Licht, weitere Sets | – | – | – | – | Termin 2+ | Entwicklung/Regression |

**Mindestumfang Termin 1:** P + F 15 + A 60 + B 60 + X 45 = **180 Würfe**, plus N 30 und K, falls Zeit bleibt.
Zeitbedarf (Schätzung, nicht gemessen): je 501-Spiel mit Bestätigung jedes Darts etwa 20–25 min für 50–60 Darts; A+B+X ≈
3 Spiele + Rest ≈ 1,5–2 h; P und F ≈ 30 min; N und K ≈ 30–40 min. **Gesamt 2,5–3,5 h.** Termin 2: C (Holdout,
eigener Tag nach Parameter-Freeze), Zielmengen A/B/X, E, G.

**Unabhängigkeit:** Gezählt wird je Wurf (ein Dart = eine Beobachtung), nie je Bild oder Bildsatz. Darts desselben
Besuchs sind nicht völlig unabhängig (gleiche Haltung, Gruppierung); deshalb wird die Prüfmenge **spielweise** gebildet
(gerade Spiele je Set + komplettes S-NEU), nicht dartweise.

## 5. Reihenfolge am Termin und Trennung Entwicklung / Prüfung

Reihenfolge: P (Software-Prüfpunkte, Leerbild, Entnahme, Korrektur) → F → A/B/X abwechselnd spielweise (je Spiel ein Set)
→ N → K → E/G am Ende (verändern das Board).

- Entwicklung: alle vorhandenen Daten, ungerade Spiele A/B, X, E, G, K.
- Holdout: gerade Spiele A/B, **gesamtes S-NEU**, später C. Nicht ansehen, nicht für Parameter verwenden; einmalige Auswertung
  nach Freeze mit Commit-Hash.
- Bereits verbraucht (kein Holdout mehr): Probe, Teil 1, Live 07.11., Spieltest 2 und 3.
- Die Zuordnung Spiel → Set → Holdout ergibt sich aus dem Bestätigungsexport (`meta.dart_model`, Spielreihenfolge) und wird
  nach dem Termin in `docs/m3/` festgeschrieben, **bevor** jemand die Holdout-Ergebnisse ansieht.

## 6. Vorbereitung der Erfassung (offline möglich)
**PK-19a Bestätigungsmodus**: Im Spiel bzw. in der Abschlussansicht je Dart „richtig / korrigiert / unklar“
erfassen (richtige Felder ausdrücklich bestätigen, optional Spitzenposition per Klick, Kennzeichnung Wurf vs.
handplatziert, Dartmodell je Spiel). Ausgabe im Format, das `pk16j_replay.py` als Wahrheitsklasse `bestaetigt`
lesen kann. Feldbestätigung bleibt klar getrennt von Lagemessung.

## 6a. Mehrdeutigkeitszählung (E-48)
Im Spieltest jede Sperre `kamera_zuordnung_unklar` bzw. jeden MEHRDEUTIG-Fall protokollieren: Zeit, Spiel/Durchgang,
Dart-Nr., Worker-Grund, ob tatsächlich ein weiterer Dart steckte (Nutzerangabe), Capture-/Aufnahmereferenz. Auswertung:
Fälle je 100 Darts und je dichter Gruppe (Abstand < 15 mm). Grundlage der Entscheidung P1 vs. P2/P2+. Vorbereitung
offline: Zähler/Export im Worker-/Bridge-Protokoll (prüfen, ob vorhandene Ereignisse genügen), Notizfeld in PK-19a.

## 6b. Speicherbedarf (gemessen 20.11.2026 an vorhandenen Daten)
| Datenart | Inhalt | Größe |
|---|---|---|
| Spiel-Datenbank (`live501/app/localdarts.db`) | Spiele, Würfe, Korrekturen | 0,2 MB für alle bisherigen Spiele |
| Live-Capture je erkanntem Dart | je Kamera Vorher-/Nachher-PNG 1280×720 (6 × ~0,86 MB) + `capture.json` | ~5,3 MB/Dart (244 Darts = 1,3 GB) |
| → je Spiel 501 (~50–60 Darts) | | ~0,3 GB |
| Datensatz handplatziert (PK-11) | Bursts je Zustand, Leerbilder, Kalibrierung, Bericht | ~13,5–14 MB/Platzierung (Probe 25 = 338 MB, Teil 1 60 = 838 MB) |
| Daueraufnahme Zeile K (Recorder v1, PNG verlustfrei) | 3 Kameras × 10 Bilder/s × ~0,86 MB | **~26 MB/s ≈ 1,5 GB/min** (rechnerisch, nicht gemessen) |
Folgerung Zeile K (E-49: Umsetzung als Ereignisaufnahme mit RAM-Ringpuffer, PK-19b): nur kurze Abschnitte (je 1 Spielrunde ≈ 2–3 min ≈ 3–5 GB), insgesamt ≤ ~30 GB; freier Platz C: 108 GB
(20.11.). Verlustbehaftete Kompression (JPEG) verworfen, solange Bewegungs-/Rauschverhalten geprüft wird.

## 7. Bis zur Datenerfassung zurückgestellt
- Abschlussbewertung der Treffergenauigkeit (Holdout).
- PK-16e Masken (E-33: erst mit bestätigter Wahrheit).
- PK-12 Kalibrierung zweier Ringkanten.
- E-41 Prüfpunkte PK-16k am Board, Prüfpunkte 7–9 PK-16h.
- PK-16g kann offline entwickelt werden, Nachweis am Board offen.
