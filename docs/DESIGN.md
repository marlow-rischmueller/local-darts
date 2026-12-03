# Gestaltungsregeln der Oberfläche (verbindlich, E-137)

Gilt für jede UI-Arbeit ab 02.12.2026. Referenz-Entwurf (vom Nutzer freigegeben): `.local/prototyp-u-neu/` (nicht in Git;
Screenshots unter `screens/`). Änderungen an diesen Regeln nur per Eintrag in `docs/DECISIONS.md`.

## Leitbild
- Orientierung an Apples Human Interface Guidelines (sinngemäß, nicht wörtlich zitiert): minimalistisch, intuitiv, wenige Klicks.
- Autodarts nur als Eindruck für die Anmutung – keine Gestaltung, Logos oder Texte übernehmen.
- Hauptbildschirm ist ein **hochkant stehender TV**; die Oberfläche muss aber in jeder Größe und Ausrichtung funktionieren
  (Hochkant-TV, Quer-TV, Laptopfenster, Handy).
- Vanilla-JS ohne Build und ohne Framework, keine neue Abhängigkeit, offline.

## Grundsätze und Umsetzung
| Grundsatz | Umsetzung |
|---|---|
| Klarheit | Spielansicht nur Board, Scores, Checkout-Vorschlag (+ Legs/Sets bei „Best of“). Große, ruhige Zahlen. Statuszeile nur, wenn etwas zu tun ist. Kein Zahlenfeld im Spiel. |
| Zurückhaltung | Keine Rahmen-/Kartenflut, neutraler Hintergrund. Farbe gehört dem Board und dem aktiven Spieler. |
| Tiefe/Hierarchie | Drei Ebenen: Spiel · eingeblendete Blätter (Korrektur, Menü) · System. Übergänge zeigen Herkunft und Rückweg. |
| Einheitlichkeit | Ein Satz Gestaltungswerte (Abstände 8/16/24/40, Radien 10/14, Systemschrift). Alle Modi nutzen dieselbe Spielansicht. |
| Anpassungsfähig | Container Queries/Seitenverhältnis, `clamp()`-Schriften. Hochkant: Board oben, Scores darunter (ohne Leerfläche). Quer: Board links, Scores rechts. Klein: Board maximal, Rest einklappbar. |
| Fortschreitende Offenlegung | Details nur auf Wunsch; erweiterte Optionen eingeklappt; Kurzregel (TL;DR) direkt beim Modus, volle Regel einen Tipp entfernt. |
| Direkte Bedienung | Korrektur durch Tippen auf Feld/Dart-Marker im Board **und per Pfeiltasten** (Dart wählen, Feld wechseln, Enter bestätigt). |
| Rückmeldung | Treffer sofort sichtbar. Sperren/Fehlerkennung immer im Klartext mit Grund und nächstem Schritt, nie still. Keine „sicher/unsicher“-Anzeige im Spiel (E-135). |
| Navigation | Echte Adressen (`#/start`, `#/spiel`, `#/profile/<id>` …). Browser-Zurück führt immer zur vorherigen Seite (nie zu einem zuletzt gewählten Unterzustand). Keine doppelten Moduslisten. |
| Kontrolle | „Rückgängig“ immer erreichbar; Bestätigungsdialoge nur für Abbrechen/Löschen. |
| Momente | Siegbildschirm groß mit Name, Checkout, Kennzahlen (Average, beste Aufnahme, Doppelquote), „Revanche“ und „Neues Spiel“. |
| Barrierefreiheit | Kontrast ≥ 4,5:1, Trefferflächen ≥ 44 px, Zustände mit Symbol+Text, `prefers-reduced-motion` respektieren, alles per Tastatur bedienbar. |
| Typografie | Systemschrift (Segoe UI Variable/SF), höchstens 4 Größenstufen, `font-variant-numeric: tabular-nums` für Scores. |

## Festlegungen aus der Entwurfsabnahme (Nutzer 02.12.2026)
- Grunddesign und Hochkant-Layout freigegeben.
- **Start:** kein großer „Spiel starten“-Knopf ohne Funktion; Modi direkt sichtbar und **nach Kategorien gruppiert**
  (z. B. X01 · Cricket · Training/Übungen · Party · Turnier). Ein großer Knopf nur, wenn er etwas Eigenes tut (z. B. „Letztes Spiel
  wiederholen“).
- **Spielansicht:** bei „Best of“ gewonnene Legs/Sets je Spieler anzeigen. Korrektur auch per Pfeiltasten.
- **Profile/Statistik:** deutlich mehr Kennzahlen je Profil; Zeitraum wählbar (Insgesamt, 12 Monate, 30 Tage, …); Vergleich
  ausgewählter Spieler insgesamt und Head-to-Head; Diagramme immer mit Achsenbeschriftung (Größe und Einheit).
- Weitere Wünsche folgen aus Live-Tests.

## Diagramme
- Achsen mit Titel und Einheit, Werte gerundet und lesbar, Farben nicht als einziges Unterscheidungsmerkmal, leere Daten mit
  Klartext („Noch keine Spiele im Zeitraum“).
