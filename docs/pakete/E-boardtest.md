# E1–E4 – Kurzer Boardtest mit dem Nutzer (Termin offen; Kamera erst nach „Boardtest bereit“)

> Ersetzt durch `HW5-testsitzung.md` (30.12.2026).

Ziel: Nur die Punkte aus E1 (Feedback) und E2 (In-/Out-Regel je Spieler), die sich nicht automatisch prüfen lassen (Regel 11.12.:
nur Nicht-Automatisierbares). E3 und E4 brauchen keine Hardware. Dauer ca. 20 min. Ergebnisse `AKTUELLE_HARDWARE`.
Ist alles unauffällig, folgen danach Merge und Push nach `main` (nur mit Nutzerfreigabe).

**Abbruch:** Sofort stoppen und melden: Dart falsch gebucht und nicht korrigierbar; Sieg/Bust nach falscher Regel gebucht; Dart doppelt
oder verloren; Feedback-Dialog blockiert das Spiel.

**Vom Nutzer:** 3 Darts, Lichtring an, TV hochkant, Tastatur/Maus am PC. Nach „Boardtest bereit“ laufen keine Tests oder Agenten.

**Start (Claude):** `tools\Start-Live501.ps1 -Live -Hardwaretest -OpenBrowser` (nicht das Desktop-Symbol). Claude prüft danach selbst:
neuer Aufnahmeordner enthält `AUFBEWAHREN`. Am Ende Server über die Oberfläche („Beenden“) schließen, damit die DB sauber schließt
(14.12. blieb nach hartem Ende ein WAL zurück).

## Teil A – Feedback (E1, 5 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| A1 | Startseite: Knopf „Feedback“ oben rechts am Hochkant-TV ansehen. | Gut sichtbar, aber unauffällig; Kopfzeile nicht umgebrochen oder abgeschnitten. | Layout TV |
| A2 | „Feedback“ → Art „Wunsch“, kurzen Text tippen → „Senden“. | Hinweis „Danke – gespeichert“, Dialog schließt. | Speichern |
| A3 | Spiel starten, Menü (☰) → „Feedback“ → Art „Fehler“, Text → „Senden“. Danach 3 Darts werfen. | Dialog im Spiel lesbar; nach dem Schließen läuft die Erkennung normal weiter, keine Tastenkürzel ausgelöst. | Spiel ungestört |
| A4 | Claude liest danach `python -m localdarts.server feedback` aus. | Beide Einträge mit Seite, Zeit, beim Fehler die Spiel-ID. | Auslesen |

## Teil B – In-/Out-Regel je Spieler (E2, 15 min)
| # | Handlung | Erwartet | Prüft |
|---|---|---|---|
| B1 | X01 einrichten: 2 Spieler, Startwert 101, Spielregel Double-Out. Handicap aufklappen: bei Spieler 2 „Ausgang“ = „Straight Out“. | Je Spieler Startwert + „Eingang“/„Ausgang“, Voreinstellung „wie Spiel“; Zeilen am Hochkant-TV nicht abgeschnitten. | Setup |
| B2 | Spiel starten, Anzeige am Hochkant-TV ansehen. | Spieler 2 trägt hinter dem Namen das Kürzel „SO“ (Straight Out), Spieler 1 keins. Checkout-Hinweis je Spieler passend (Spieler 2 ohne Doppel). | Anzeige |
| B3 | Spielen, bis Spieler 2 mit einem Single auf genau 0 kommt (bei Bedarf per Korrektur nachhelfen). | Sieg für Spieler 2 wird gebucht. | Single-Out |
| B4 | Neues Leg/Spiel: Spieler 1 kommt mit einem Single auf 0. | Bust, nicht Sieg. | Double-Out |
| B5 | Ergebnisseite und „Revanche“ ansehen. | Ergebnis nennt die abweichende Regel; Revanche übernimmt sie beim selben Spieler (Reihenfolge rotiert). | Revanche |
