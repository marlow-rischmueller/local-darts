# PK-11f Abdeckung Dev und Probe (06.11.2026)

Messung mit `python -m localdarts_vision.dataset coverage`, effektive Sets nach Korrektur H17A und HB2 (Teil 1, `korrekturen.jsonl`). Bewertete Platzierungen, kein Holdout gelesen.

| Datensatz | n | Set 1 | Set 2 | Single | Double | Triple | Bull | Miss |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Probe | 25 | 25 | 0 | 12 | 5 | 5 | 3 | 0 |
| Teil 1 | 60 | 49 | 11 | 28 | 12 | 9 | 7 | 4 |
| Gesamt | 85 | 74 | 11 | 40 | 17 | 14 | 10 | 4 |

Sektoren gesamt: 13: 0; 8, 9, 11, 14: je 1; 2, 4, 5, 6, 15: je 3; 7, 12: je 4; 1, 3, 10, 16, 17, 18, 19: je 5; 20: 9.

**Bewertung:**
- Set 2 hat nur 11 Darts, durch den verspäteten Wechsel. Aussagen zu Set 2 sind schwach; Vergleich Set 1 gegen Set 2 nur als Hinweis.
- Sektor 13 fehlt in Dev und Probe vollständig, 8, 9, 11, 14 kommen je einmal vor. Abstimmung kann diese Sektoren nicht tragen. Teil 2 und Holdout sollten das bei der Planung berücksichtigen (PK-11g). `coverage` meldet hier keine Holdout-Sektoren, weil die Pläne dieser beiden Datensätze keine Holdout-Szenen enthalten; Holdout liegt im eigenen Plan.
- `occlusion` ist für diese Daten nur planbasiert (`erwartet`/`unbekannt`), siehe `effective_occlusion`.

Verdeckung künftig ohne Vorgabewert erfasst, Korrekturen über `dataset correct` nachtragbar, Originaldaten unverändert.
