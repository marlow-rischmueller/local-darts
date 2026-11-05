# PK-07 Schnittstelle TV-Oberfläche (Version 1)

Statisches HTML/CSS/JS ohne Build unter `app/src/localdarts/server/static/`. Keine externen URLs, Schriften oder Bibliotheken (SYS-09, CSP aus PK-06). Sprache Deutsch. Quelle: Initialauftrag §6, PK-06.

## Module
- `index.html`, `app.css`, `app.js` (Verdrahtung, DOM).
- `logic.js`: reine, DOM-freie ES-Module-Funktionen, in Node testbar:
  - `viewModel(state)` → Anzeige je Spieler: Name, Rest, Legs, Sets, aktiv; aktueller Besuch mit drei Dartplätzen (Segment, unsicher, korrigiert, leer), Durchgangssumme, Banner (`CHECKOUT_VORLAEUFIG`, `BUST_VORLAEUFIG`, `SIEGER`, `HISTORISCHER_KONFLIKT`, `PAUSE`, `RECOVERY`), Warnungen, `armed`, Board-Zustand.
  - `segmentFromInput(multiplier, number)` → `"T20"`, Fehler bei `T25`, `D0`.
  - `newCommand(type, fields, uuid)` → Kommando mit neuer `command_id`.
  - `nextPollDelay(attempt)` → Wiederverbindung mit Obergrenze.
- `command_id` entsteht je bewusster Aktion genau einmal; ein Wiederholversuch nach Netzfehler nutzt dieselbe ID.

## Bedienung
- Startbildschirm: 1 bis 4 Spieler, 301/501/701, In-/Out-Regel, Legs, Sets, unterbrochenes Match fortsetzen.
- Spielbildschirm: Spielerkarten, drei Dartplätze, „Nächster Spieler“, Dart korrigieren je Platz, manuelle Eingabe (Multiplikator, Zahl, Bull, Miss), Pause, Abbrechen mit Bestätigung.
- Korrektur nutzt `base_revision` des angezeigten Zustands; bei 409 `CONFLICT` wird neu geladen und ein Hinweis gezeigt.
- Fehlerzustände sichtbar: `NOT_SAVED` („nicht gespeichert“, kein stiller Erfolg), getrennte Verbindung, Automatik gesperrt.
- Unsichere Darts sind farblich und mit Text markiert, nie nur per Farbe.

## Layout
- Rein per CSS, ohne Reload: Hochformat (`orientation: portrait`) stapelt die Spielerkarten untereinander, Querformat nebeneinander. Wechsel während der Nutzung erhält Eingaben.
- Skalierung über `clamp`/`vw`/`vh`; Referenzgrößen 1080×1920, 1920×1080, 3840×2160, 2160×3840 und 1280×720. Kein horizontales Scrollen, keine abgeschnittenen Bedienelemente, Restwert mindestens 12 % der kleineren Kante.
- Tastaturbedienbar, Fokus sichtbar.

## Tests
- `app/tests/ui/*.test.mjs` mit `node --test` für `logic.js`. `app/tests/test_ui_static.py` (pytest): keine externen URLs, CSP-konform (keine Inline-Skripte, kein `style=`, kein `eval`), Dateien werden ausgeliefert.
- `app/tests/test_ui_browser.py` mit Marker `browser`: startet den Server auf einem freien Port und Edge headless (`msedge --headless --window-size=W,H --screenshot`, `--dump-dom`) in beiden Orientierungen. Fehlt Edge: `pytest.skip`.

## Festlegungen des Managers (06.11.2026)
- `viewModel` liefert `players[{name,rest,legs,sets,active}]`, `visit{slots[3]{segment,uncertain,corrected,empty},sum}`, `banner` (Code oder `null`), `warnings`, `armed`, `board`.
- Bannerpriorität: `HISTORISCHER_KONFLIKT` > `SIEGER` > `RECOVERY` > `PAUSE` > `BUST_VORLAEUFIG` > `CHECKOUT_VORLAEUFIG`. Auslöser ist `status`, nicht eine Warnung.
- `nextPollDelay`: steigend, Obergrenze 10 s. Match per `?match=<id>`.
