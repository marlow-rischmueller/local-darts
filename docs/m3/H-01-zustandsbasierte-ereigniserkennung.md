# H-01 Zustandsbasierte Ereigniserkennung (Architekturhypothese für M3)

**Stand:** 19.10.2026 · **Status:** **Hypothese**, nicht entschieden, nicht implementiert, nicht validiert. Die Entscheidung fällt in M3 auf Basis von Messungen aus M1b, M2 und eigenen Aufnahmen. Bezug: O-21 (benötigte Bildrate), O-05, O-11, O-19, F-07 bis F-09, F-14.

> **Priorität (Nutzerentscheidung 19.10.2026, D-12):**
> - **Diese Hypothese ist nachrangig und ruht.** Sie ist **kein Auftrag**, eine eigene Darterkennung zu entwickeln.
> - Vorrang hat die Wiederverwendung einer bestehenden Open-Source-Erkennung: ThrowVision isoliert in M2 testen, dann in M3 auf Basis der tatsächlichen Ergebnisse entscheiden.
> - Reduzierte Bildraten (5/10/15 fps) sind nur mögliche spätere Optimierungen und **keine Anforderung**.
> - H-01 wird erst nach M2 wieder aufgegriffen, und nur, wenn die Ergebnisse dazu Anlass geben.
>
> **Ergänzende Messung (19.10.2026, Haupt-PC):**
> - Die OV9732 bieten MJPG bei 1280×720 und 640×480 nur mit 30 fps an.
> - Die beobachteten ≈ 15 fps bei A4 und P6 entstehen in der Kamera, vermutlich durch die Belichtungsautomatik mit AE-Priorität. Sie sind kein wählbarer Modus ([`../m1b/03-wiederholung-licht-modi-belichtung.md`](../m1b/03-wiederholung-licht-modi-belichtung.md) §4, §9).
> - Die Kamera-FPS hängen damit auch von Licht und Szene ab.
>
> **Nachtrag 20.10.2026:**
> - Bei heller Szene liefern alle drei Kameras ≈ 30 fps ([`../m1b/05-vergleich-gleiche-szene-bildfehler.md`](../m1b/05-vergleich-gleiche-szene-bildfehler.md) §3).
> - ThrowVision enthält bereits eine Bewegungs- und Stabilitätslogik mit Zuständen WAIT/STABLE/DART/HAND/TAKEOUT; die Stabilität wird dort in Frames gezählt ([`../m1b/06-oss-kamerazugriff-vorbereitung-m2.md`](../m1b/06-oss-kamerazugriff-vorbereitung-m2.md) §1).
> - Ob H-01 überhaupt nötig ist, zeigt erst M2.

## 1. Hypothese
Für die Treffererkennung reicht es möglicherweise, **stabile Zustände der Dartscheibe zu vergleichen**, statt fliegende Darts zu verfolgen. Eine einfache, billige Veränderungserkennung läuft dauerhaft. Die aufwendige Erkennung der Dartspitze läuft nur, wenn sich der Zustand dauerhaft und relevant verändert hat. Dafür könnten 10–15 FPS oder weniger genügen.

```text
STABIL ──(Veränderung erkannt)──> BEWEGUNG ──(Veränderung klingt ab)──> STABILISIERUNG
   ^                                                                        │
   │                              (zeitbasiert ruhig über T_stabil)         v
   └──── Referenz aktualisieren <── ZUSTANDSVERGLEICH <── NEUER STABILER ZUSTAND
                                         │
                                         └─> optional: Treffererkennung (nur bei relevanter, dauerhafter Änderung)
```

Das entspricht im Kern dem Ablauf, den die in M0 untersuchten Projekte verwenden: Bewegung in reduzierter Auflösung erkennen, auf Stillstand warten, dann ein Differenzbild bilden (`docs/m0/03-algorithmen-kalibrierung-fusion.md` §1). Neu sind hier zwei Punkte: die ausdrückliche Trennung der Raten und eine **zeitbasierte** Stabilisierung statt eines Zählers für Frames.

## 2. Vier Raten, ausdrücklich getrennt
| Rate | Bedeutung | Einfluss |
|---|---|---|
| **Kamera-FPS** | Bilder je Sekunde, die die Kamera über USB und Backend liefert | USB-Bandbreite (R-15), MJPG-Dekodierung (CPU), zeitliche Auflösung |
| **Aufnahme-FPS** | dauerhaft speicherbare Bilder je Sekunde (nur für Referenz-/Diagnoseaufnahmen) | Speicherlast (R-24, O-20) |
| **FPS der Veränderungserkennung** | Bilder je Sekunde und Kamera, die die billige Veränderungsprüfung auswertet (verkleinert, z. B. jedes n-te oder das jeweils neueste Bild) | Reaktionszeit, CPU-Grundlast |
| **Häufigkeit der Treffererkennung** | Aufrufe der aufwendigen Spitzenerkennung, **je Ereignis**, nicht je Bild | CPU-Spitzen, Latenz bis zur Buchung |

Die Kamera-FPS sind nach oben durch die Hardware begrenzt. Gemessen am Haupt-PC sind das je nach Kamera ≈ 29 bzw. ≈ 15 fps bei 1280×720/MJPG (`docs/m1b/02-einzeltests-a4-p6.md`). Die Erkennungsraten sind Entwurfsgrößen und können darunter liegen.

**Wichtig für die CPU:** Mit einer niedrigeren Rate der Veränderungserkennung sinkt die CPU-Last nur dann deutlich, wenn nicht ausgewertete Bilder auch **nicht dekodiert** werden. Alternativ muss die Kamera selbst mit weniger FPS laufen. Ob OpenCV/DSHOW das Dekodieren überspringen kann, etwa über `grab()` ohne `retrieve()`, ist ungeprüft.

## 3. Grundsätzliche Plausibilität
**Dafür spricht:**
- Steeldarts bleiben stecken; die Punktzahl ergibt sich aus der **Ruhelage**. Den Flug muss man für die Wertung nicht kennen.
- Ein Vergleich vorher/nachher isoliert genau den neuen Dart. Auch die Board-Leer-Erkennung (F-09) ist im Kern ein Zustandsvergleich mit der leeren Scheibe.
- Die teure Erkennung läuft höchstens einige Male je Aufnahme statt 30-mal je Sekunde und Kamera. Das ist auf dem i3-10100 voraussichtlich ein großer Vorteil [Annahme, nicht gemessen].
- Robust gegenüber unterschiedlichen Kamera-FPS, wenn die Stabilisierung über Zeit statt über Bildanzahl definiert ist (siehe §4).

**Grenzen:**
- Aus Zuständen allein lässt sich nicht immer sicher ableiten, **wie viele Darts geworfen** wurden. Bounce-outs, Fehlwürfe neben die Scheibe oder ein Dart, der einen anderen verschiebt, hinterlassen keinen oder einen irreführenden neuen Zustand.
- Die Reaktionszeit enthält immer die Stabilisierungszeit.

## 4. Zeitbasierte statt frameanzahlbasierte Stabilisierung
**Empfehlung, Hypothese:**
- Ein Zustand gilt als stabil, wenn das Veränderungsmaß aller relevanten Kameras **für eine Mindestdauer T_stabil (in ms)** unter einer rauschbezogenen Schwelle liegt.
- Es zählt nicht, ob N identische oder ähnliche Bilder hintereinander kamen.

Begründung aus den bisherigen Messungen (Haupt-PC, statische Szene):
- **Bitgleiche Bilder sind kein Stabilitätskriterium.** Auch bei völlig unbewegter Szene unterscheiden sich Folgebilder in 91–99 % der Pixel (mittlere Differenz 3–7 Graustufen; Sensorrauschen, MJPG). Bitgleiche Folgebilder traten nur als MSMF-Artefakt auf (O-22).
- **Gleiche Bildanzahl bedeutet je Kamera unterschiedliche Zeit.** Gemessen wurden ≈ 29 fps (P9) und ≈ 15 fps (A4, P6). „5 ruhige Bilder“ wären also ≈ 170 ms bzw. ≈ 330 ms.
- Die Zeitstempel sind Übernahmezeitpunkte, nicht Belichtungszeitpunkte. Die zeitliche Abstimmung der Kameras hat deshalb eine Unschärfe von mindestens einem Bildabstand.

**Konkrete Werte** für T_stabil, die Schwellen, die Auflösung der Verkleinerung und die Raten sind **nicht festgelegt und nicht validiert**. Sie werden in M3 gemessen.

## 5. Risiken und Untersuchungsfragen
| Nr. | Thema | Risiko | Untersuchung |
|---|---|---|---|
| H-1 | **Bildrate 5/10/15/30 FPS** | Zu niedrige Raten übersehen kurze Ereignisse (Bounce-out, schnelle Folgewürfe) oder verlängern die Reaktionszeit | 30-fps-Aufnahmen im Replay auf 15/10/5 fps ausdünnen; Erkennungsquote, Fehlereignisse und Reaktionszeit vergleichen (O-21) |
| H-2 | **Reaktionszeit** | Reaktionszeit ≈ Erkennung der Bewegung + T_stabil + Treffererkennung + Fusion. Bei 5 fps kommen allein durch die Abtastung bis zu 200 ms hinzu | Zeit vom Einschlag (annotiert) bis zum stabilen Zustand und bis zur Buchung messen |
| H-3 | **Sensorrauschen, MJPG-Artefakte** | Rauschen wird als Bewegung erkannt, oder kleine echte Änderungen (dünner Schaft, Spitze im dunklen Segment) gehen in der Verkleinerung unter | Rauschpegel je Kamera und Licht messen; Schwelle relativ zum Rauschen; Verkleinerung gegen kleinste relevante Änderung prüfen |
| H-4 | **Belichtungsautomatik** | Helligkeit schwankt bei statischer Szene (gemessen A4: 112–134, P9: 119–128) und erzeugt flächige Scheinänderungen; P6 lieferte im MJPG-Modus fast schwarze Bilder | K5: Belichtung und Weißabgleich fixierbar? Sonst Normierung bzw. lokale statt globaler Maße |
| H-5 | **nachschwingende Darts** | Flight und Schaft schwingen nach dem Einschlag; ein zu kurzes T_stabil führt zu Bewertung in Bewegung | Dauer des Nachschwingens aus Aufnahmen bestimmen; prüfen, ob die Spitze früher ruht als der Flight |
| H-6 | **Hände/Person vor der Scheibe** | Ein ruhender Arm oder Körper vor der Scheibe ist „stabil“, aber kein Board-Zustand; Verdeckung einzelner Kameras | Größe und Lage der Änderung (außerhalb des Boards, sehr groß) als Verdeckung werten; Zustand „verdeckt“ statt neuer Referenz |
| H-7 | **Herausziehen mehrerer Darts** | Teilweises Herausziehen, Darts einzeln entfernt, Hand bleibt lange im Bild; Doppelzählung (F-09) | Board-Leer-Erkennung gegen leere Referenz; Zustandsautomat für „Entnahme läuft“; Testfälle mit 1–3 Darts |
| H-8 | **schnelle Folgewürfe, Dart trifft Dart** | Zwei Darts innerhalb eines Stabilisierungsfensters; ein neuer Dart verschiebt oder verdeckt einen alten | Mehrere neue Objekte je Ereignis erkennen; Änderungen an bekannten Dart-Positionen gesondert behandeln, im Zweifel `NEEDS_REVIEW` (F-08) |
| H-9 | **Bounce-out, Fehlwurf** | Ein Wurf ohne bleibende Änderung wird nicht gezählt; die Zahl der Darts im Turn stimmt nicht | Bewegungsereignis ohne bleibende Änderung als „möglicher Bounce-out/Fehlwurf“ kennzeichnen, nicht still ignorieren; schnelle Korrektur (O-05) |
| H-10 | **wechselnde Beleuchtung** | Tageslicht, Lampen, Schatten der Person verändern den Zustand ohne Dart | Tests bei verschiedenen Lichtverhältnissen; Referenz nur bei stabilem, unverdecktem Zustand nachführen |
| H-11 | **Abstimmung der drei Perspektiven** | Kameras sehen Bewegung unterschiedlich lang (Verdeckung, Winkel); verschiedene FPS; Zeitstempel ohne Belichtungsbezug | Regel für „gemeinsam stabil“ festlegen (z. B. alle sichtbaren Kameras ruhig über T_stabil); Verhalten bei Ausfall oder Verdeckung einer Kamera; Fusion (O-19) |
| H-12 | **CPU-Last** | Die MJPG-Dekodierung von 3 × 720p läuft unabhängig von der Analyse-Rate weiter | CPU je Stufe am Dell messen (Dekodierung, Veränderungsprüfung, Treffererkennung); niedrigere Kamera-FPS bzw. Auflösung prüfen |
| H-13 | **USB-Last** | Niedrigere FPS senken die tatsächliche MJPG-Datenrate, aber nicht unbedingt die von UVC reservierte isochrone Bandbreite [Annahme] | K3/K4 am Dell mit reduzierten Modi (R-15, O-02) |
| H-14 | **Daten für die Bewertung** | Ohne annotierte Ereignisse lassen sich Quoten und Reaktionszeiten nicht messen | Format `annotations.json` festlegen (M1a §18.4); Datensatz mit Würfen, Bounce-outs, Herausziehen, Licht- und Personenfällen |

## 6. Was für die M3-Entscheidung gemessen werden muss
1. Raten 5, 10, 15 und 30 FPS (Replay-Ausdünnung, später Live) für die Veränderungserkennung, getrennt von den Kamera-FPS.
2. Reaktionszeit vom Einschlag bis zum stabilen Zustand und bis zur Buchung (Median und P95).
3. Fehlerraten: übersehene Würfe, Scheinereignisse (Rauschen, Licht, Person), falsche Board-Leer-Entscheidungen.
4. Nachschwingdauer und deren Einfluss auf T_stabil.
5. CPU- und USB-Last je Stufe am Dell.
6. Vergleich mit der Baseline aus M2 (ThrowVision verwendet einen Stabilitätszähler, `docs/m0/03-…` §1).

Keine dieser Größen ist bisher gemessen. Die Hypothese ändert den Plan nicht und legt keine Werte fest.
