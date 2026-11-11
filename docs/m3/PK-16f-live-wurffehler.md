# PK-16f – Fehler der Wurferkennung im Live-Test 07.11.

Stand 11.11.2026. Analyse durch Codex (read-only, Sichtprüfung und Messung an den Originalcaptures,
`.local/reviews/pk16f-analyse-1.md`), Bewertung durch den Manager. Nutzerkorrekturen und Sichtprüfung sind
Hinweise, keine vermessene Wahrheit; **keine Trefferquote**.

## Befund

- **Drei grobe Fehlortungen unter 34 gewerteten Darts**, jeweils rund 180 bis 190 mm neben der Nutzerkorrektur:

| Capture (R2) | Gemeldet → korrigiert | Gesehen und gemessen |
|---|---|---|
| `binding-2-seq-7` | T15 → T20 | Zwei Kameras (S15, S20), Grund `uneinig`, Achsenrestfehler 150 mm; S20-Achse quer über dem Flightcluster. Der Schnitt S15/S16 läge bei (−1 / 76), im richtigen Sektor |
| `binding-15-seq-39` | MISS → S20 | Zwei Kameras (S15, S20), Achsenwinkel 14,6°, Schnitt weit hinaus extrapoliert (−118 / 261); die Spitze von S15 allein lag bei (3 / 106), nahe der Korrektur |
| `binding-22-seq-48` | MISS → MISS, andere Seite | Nur S20, `eine_kamera`; Achse folgt einer Rand- oder Schattenstruktur am unteren Boardrand |

- Drei weitere Korrekturen sind Grenzfälle an Draht oder Ring (R1 `binding-2-seq-8`, `binding-2-seq-10`,
  R2 `binding-5-seq-16`: 0,05 mm vor dem Triple). Kein vertauschtes Achsenende als Hauptursache belegt.
- **Keine Doppelerkennung:** In R2 Visit 10 zeigen die Bilder nacheinander einen, zwei und drei Darts; der zweite
  steckt 11 mm neben dem korrigierten ersten.
- Sichtprüfung aller 26 unkorrigiert akzeptierten Darts: 20 grob feldplausibel, 6 unklar (Drahtnähe, Cluster),
  kein weiterer offensichtlicher grober Feldfehler. `binding-12-seq-23` hat trotz plausiblem Feld 170 mm Achsenrestfehler.

## Bewertung

Die groben Fehler entstehen nicht in der Einzelsicht allein, sondern weil ein offensichtlich unverträglicher Schnitt
zweier Achsen (großer Restfehler, fast parallele Achsen, weit außerhalb aller Einzelspitzen) oder eine einzelne
fragwürdige Sicht als Position ausgegeben wird. Alle betroffenen Darts sind `UNSICHER`; `SICHER` ist nicht betroffen.

## Vorschlag (noch nicht umgesetzt)

Den **Vorschlag bei `UNSICHER`** plausibilisieren, ohne die Regeln für `SICHER` und die eingefrorenen Schwellen der
Einzelsicht zu ändern: Unverträgliche Schnitte nicht extrapolieren, sondern die bestgestützte Position wählen
(verträglichstes Kamerapaar oder Einzelspitze) und den Grund kennzeichnen. Nachweis auf Dev und Probe (Feld korrekt
darf nicht sinken: 75 / 75 / 77 von 85, Automat 70), an den drei Live-Fällen, Sicherheits-Sweep unverändert, nie Holdout.
Für eine Messung statt Schätzung braucht der nächste Spieltest je Wurf das bestätigte Feld (Korrektur oder ausdrückliche
Bestätigung in der Oberfläche).
