# PK-05e Leererkennung auf echten Bildern (Version 1)

Anlass: `docs/m3/PK-14-baseline-2026-11-06.md`: 0 von 32 vollständigen Entnahmen als `LEER` gemeldet. Messung gegen das Szenen-Leerbild (Maximalkamera): leer Median 360, P90 551, Ausreißer 7.560 bis 40.564 px in `P01`, `P02`, `H01A`; belegt mindestens 6.866 px. `empty_max_full_px = 60` stammt aus synthetischen Daten. Hypothese: Ausreißer entstehen durch Lageverschiebung gegen das Leerbild, ungeprüft. Rohdaten `.local/pk14/leer_trennung.json`, Skripte `.local/pk14/scripts/leer_*.py`.

## Ziel
`DetectionMachine` meldet eine vollständige Entnahme als `LEER`, auch bei leichter Lageverschiebung gegenüber der Leerreferenz, und nie bei noch steckendem Dart. **Ein falsches `LEER` wechselt den Spieler und ist schlimmer als ein ausbleibendes.**

## Vorgaben
- Erst Ursache der Ausreißer messen (Versatz je Kamera, gleiche Zustände mit und ohne Ausrichtung), dann Lösung wählen. Zulässig: Translation je Kamera vor dem Vergleich, Vergleich mit Leerbild plus Kantenabschwächung, Beleg über verschwundene bekannte Darts (`removal_min_px`, `presence_min`), oder eine Kombination. Kein neues Paket, Laufzeit im Live-Takt tragbar: Volle Prüfung läuft pro Bildsatz, solange das Board nicht als leer gilt.
- Schwellen aus Daten begründen, keine Werte, die nur auf 121 Zuständen passen. `LEER` bleibt an `empty_confirm_s` gebunden.
- Verdeckung, wenig Änderung in einer Kamera: Ein Dart, den eine Kamera kaum sieht, muss in den anderen reichen; `LEER` verlangt alle Kameras.

## Abnahme
Auf Dev und Probe, nie Holdout, mit `--modus automat`: `entnahme.leer_gemeldet` nahe 32 von 32, Fehlmeldungen benennen. Harte Abnahme: 0 falsche `LEER` auf allen 121 Zuständen, zusätzlich Spielzustände aus Teilentnahmen. Synthetisch: Verschiebung 0,3 bis 1,5 px mit und ohne Dart; ein kleiner Restdart in nur zwei Kameras; Lichtänderung bleibt `UNBEKANNT` oder `BELEGT`. Ergebnis auf `.local/pk14/pk05e/`.

## Ergebnis (07.11.2026, Dev und Probe, nie Holdout, REPLAY)
Rohdaten und Skripte `.local/pk14/pk05e/`, Automat `.local/pk14/pk05e/automat-szene-f0/`.

**Ursache:** Hypothese bestätigt, aber keine reine Translation. In den 9 Kamerabildern der Ausreißer (`H01A-06`, `P01-04`, `P02-04`, je 3 Kameras) liegt der globale Versatz bei 0,19 bis 0,60 px (übrige 87 leere Kamerabilder höchstens 0,11 px), Helligkeit höchstens 1,05 Grauwerte. Korrelation log(Abweichung) zu Versatz über alle 96: 0,93. Die Differenz besteht aus Kanten. Kachelweise läuft der Versatz auseinander (`H01A-06`, S16: links -0,16 bis -0,28 px, rechts +0,81 bis +1,02 px): Skalierung um rund 0,2 %. Er wächst innerhalb einer Szene (`P01`, S16: 0,22 auf 0,36 px) und tritt nur in den ersten Szenen je Sitzung auf; Aufwärmen der Kameras ist Hypothese, ungeprüft. Beste Translation senkt die Abweichung deshalb nur auf 4.744 bis 34.096 px (von 7.560 bis 40.564). Zusätzlich zeigt S15 im Leerbild von `H01A` eine Person hinter dem Board (1.679 px), nur Raum, kein Board.

**Lösung:** Ein Pixel zählt nur, wenn es um mindestens `diff_threshold` außerhalb von Minimum und Maximum der Referenz im 5x5-Fenster liegt (`empty_tolerance_px = 2`), und nur innerhalb von `empty_radius_mm = 350` um das Board. `empty_max_full_px = 60` bleibt. Die Bestätigung beginnt nach jeder Bewegung neu. Die übrigen Masken (`_empty_mask`) sind unverändert.

| Abweichende Pixel je Kamera (3 Bilder je Zustand, 363 Kamerazustände) | leer, max. | belegt, stärkste Kamera min. | belegt, schwächste Kamera min. |
|---|---:|---:|---:|
| bisher (Bild 0, ganzes Bild) | 40.564 | 6.866 | 1.135 |
| neu | 32 | 3.626 | 442 |

Die Grenze 60 liegt beim Zweifachen des größten Leerwerts und einem Siebtel des schwächsten belegten Werts. Zusätzlicher künstlicher Versatz der echten Bilder (Bild 0): bis 0,7 px 0 von 32 leeren über 60, bei 1,0 und 1,5 px je 1 von 32 (`H01A-06`, addiert sich zur eigenen Verschiebung, kein LEER, sichere Richtung); belegt bleibt jede Kamera bei mindestens 441.

**Abnahme:** `entnahme.leer_gemeldet` 32 von 32 (vorher 0), 0 falsche `LEER` auf 89 Zuständen mit Darts, darunter die Teilentnahmen. Trefferergebnis unverändert: 85 von 85 Zeilen gleich (2 korrekt `SICHER`, 68 korrekt `UNSICHER`, 14 falsch `UNSICHER`, 1 nicht erkannt, 0 falsch `SICHER`).

**Laufzeit Dell:** Leerprüfung je Bildsatz, drei Kameras, 1280 x 720: Median 15,6 ms, P95 16,8 ms, Maximum 19,5 ms (n = 605); bei belegtem Board Abbruch nach der ersten Kamera, Median 5,2 ms. Referenzaufbau 11 ms. Ruhemessung nicht gesichert, Rechnerlast nicht erfasst.

**Grenzen:**
- Ein dauerhafter, 1 px breiter Strich mit Kontrast 30 wird nicht mehr gesehen; im synthetischen Fall folgt `LEER`. `test_empty_counts_only_fully_checked_frames[duenn]` ist nur grün, weil sein Strich vorübergehend ist und die Bewegung die Bestätigung neu startet. Der schwächste echte Dart zeigt 442 px.
- Echte Bilder ändern sich von Bild zu Bild stärker, als `_moved` zulässt: 726 von 726 Kamera-Bildpaaren der Bursts lösen Bewegung aus (Median 722 geänderte gepoolte Werte, Grenze 3). Das Replay überdeckt das, weil es das letzte Bild wiederholt. Im Live-Betrieb träte demnach nie Ruhe ein, also weder Auswertung noch `LEER`. Das bestand schon vor PK-05e und ist getrennt zu klären.
- Handplatzierte Darts ohne Wurfdynamik; ein Datensatzabend. Bei mehr als rund 2 px Versatz gegen die Referenz bleibt `LEER` aus, bis die Referenz erneuert ist.

## Festlegungen nach Codex-Runde 1 (07.11.2026)
1. **Bekannte Darts als Beleg:** `LEER` verlangt zusätzlich, dass die gespeicherte Projektion jedes bekannten Darts nicht mehr vorhanden ist (`presence_min`), in allen Kameras, die ihn gespeichert haben. Das sichert den eigentlichen Fehlerfall: Ein erkannter Dart steckt noch. Ist ein bekannter Dart noch sichtbar, kein `LEER`.
2. **Grenze, Manager-Entscheidung (Review BLOCKER heruntergestuft):** Eine fremde bleibende 1-px-Struktur ohne bekannten Dart darf `LEER` nicht verhindern; sie ist kein Dart. Echte Darts liegen im Min/Max-Maß je Kamera bei mindestens 442 px, Grenze 60. Der ursprüngliche Testkontrast 30 bleibt für einen Strich auf der Position eines bekannten Darts erhalten; der wird durch Punkt 1 abgesichert.
3. **Bewegung, Grenze (Review HOCH heruntergestuft):** Reine Schäfte mit Kontrast 30 unter 40 Pixeln im 320×180-Bild bleiben unbemerkt. Echte Darts tragen Flights; kleinste echte Platzierung 534. Dokumentierte Grenze, Prüffall bei echten Würfen.
4. **Teilentnahme darf nie einen Treffer erzeugen.** `0014_HB1-04` lieferte ein Dart-Ereignis ohne Board-Änderung. Ursache klären und beheben; bei sinkender Dartzahl höchstens `TEILENTNAHME` oder `UNBEKANNT`.
5. **Zyklische Abnahme vollständig:** Alle Szenen, keine falschen `LEER`, keine zusätzlichen Treffer bei Entnahmen, Endzustand weder `BEWEGUNG` noch `GESPERRT`. Lauf darf länger dauern, Marker `sweep`.
