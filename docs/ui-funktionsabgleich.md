# Funktionsabgleich bisherige Oberfläche (`/`) ↔ neue Oberfläche (`/neu`)

Stand 03.12.2026, Paket U-Neu Teil 3 (Branch `feature/uneu3-oberflaeche`). Grundlage: `static/index.html`, `app.js`,
`profiles_ui.js`, `profile_stats_ui.js`, `backups.js`, `tournaments.js` gegen `static/neu/*.js`. Methode: Abgleich der
Dialoge/Bereiche aus `index.html` und der aufgerufenen Server-Endpunkte; geprüft per Code und Edge-Browsertests
(`tests/test_neu*_browser.py`), nicht per Hardware. „ja*“ = in diesem Paket ergänzt.

| Funktion | alt | neu | Bemerkung |
|---|---|---|---|
| Startseite, neues Spiel, Modusauswahl | ja | ja | Kacheln nach Modusgruppen (`#/start`, `#/setup/<form>`) |
| Laufendes Spiel fortsetzen | ja | ja* | jetzt jedes offene Spiel einzeln (vorher nur das erste) |
| Laufendes Spiel beim Neustart ersetzen (Rückfrage) | ja | ja | Dialog „Laufendes Spiel beenden?“ |
| Letzte Aufstellung übernehmen (`/api/match-setup/last`) | ja | ja | |
| Spieler: Profil, Gast, Bot, Ghost | ja | ja | |
| Teams (2er) | ja | ja | |
| Ausbullen manuell | ja | ja | |
| Ausbullen mit Kamera (bull-off-v1, F3.11 B) | ja | ja* | eigene Partie, Rangliste/Abstand im Klartext, Positionskorrektur nach Ende, Übernehmen/Abbrechen |
| Regeln je Modus | ja | ja | Regelseite im Setup und im Spielmenü |
| Spielansicht: Wurf erfassen per Board/Tastatur | ja | ja | |
| Zahlenfeld (Pad) im Spiel | ja | nein | bewusst weggelassen (DESIGN.md): Board + Tastatur |
| Dart korrigieren, Rückgängig, Weiter | ja | ja | |
| Entfernten Dart wiederherstellen (`restore_dart`) | ja | ja* | Knopf unter der Aufnahme, solange Platz in der Aufnahme |
| Korrektur zurücksetzen (`reset_dart_correction`) | ja | ja* | Knopf bei gewähltem korrigiertem Dart |
| Pause / Fortsetzen, Spiel abbrechen | ja | ja | Spielmenü |
| Verbindungsanzeige (Server weg) | ja | ja* | Klartext in der Statuszeile, automatische Neuverbindung |
| Live-Hinweise / Sperren im Klartext | ja | ja | ohne sicher/unsicher-Kennzeichnung (E-135) |
| Technische Detailzeile Live (`turnDetail`) | ja | teilweise | nur unter System › Service › Testspiel › Diagnose (JSON) |
| Leerbild neu aufnehmen (`reference-recapture`) inkl. Kamerabild-Vorschau | ja | nein | **offen** – mehrstufiger Ablauf mit Request-IDs; eigenes kleines Paket |
| Spielstatistik im Spiel (Ø, Darts) | ja | ja | |
| Statistikblock bei Spielende (Heatmaps, Zeiten) | ja | teilweise | Siegseite mit Kennzahlen; Heatmaps/Zeiten **offen** |
| Spielbericht (JSON) und `stats.csv` herunterladen | ja | ja* | Links auf der Ergebnisseite |
| Abgebrochenes Spiel: Ergebnisseite | ja | ja* | Titel „Spiel abgebrochen“, kein „Zum Spiel“ |
| Spielverlauf (abgeschlossene Spiele) | ja | ja* | Profile › Spielverlauf (aufklappbar), führt zur Ergebnisseite |
| Revanche / neues Spiel nach Ende | ja | ja | |
| Turnier (K.-o.), Turnierbaum, Turnier-Abbruch | ja | ja | Rücksprung aus dem Spiel zum Turnier über Ergebnisseite |
| Profile anlegen | ja | ja* | Profile-Seite |
| Profil umbenennen | ja | ja* | „Profil bearbeiten“ |
| Profil archivieren / wiederherstellen | ja | ja* | mit Rückfrage; Archiv-Liste aufklappbar |
| Profil-Avatar und Vorlieben (`prefs`, „bevorzugte Einstellungen“) | ja | nein | **offen** |
| Trainingsziele je Modus (`prefs.training_goals`) | ja | nein | **offen** |
| Profilstatistik, Vergleich, Head-to-Head | ja | ja | neu ausführlicher (STAT2) |
| Anzeigeoptionen (Schriftgröße, Kontrast, Bewegung) | ja | nein | **offen**; neue UI folgt Systemeinstellung reduzierte Bewegung nur per CSS |
| Kamerastatus | ja | ja | System › Kameras |
| Kalibrierung (Status, Bestätigung) | ja | ja | System › Kalibrierung |
| Sicherungen, Wiederherstellungsbefehl, „jetzt sichern“ | ja | ja | System › Sicherungen |
| Warnung „letzte Sicherung fehlgeschlagen“ | ja | ja* | jetzt auch auf der Startseite |
| Bestätigungsmodus (Ground Truth) | ja | ja* | System › Service bzw. Spielmenü „Test & Bestätigung“; Logik aus `confirmation.js`/`correction.js` |
| Testspiel beenden (`end-test`) | ja | ja* | System › Service |
| Diagnoseaufnahmen ein/aus | ja | ja | System › Service |
| Diagnose (Spielzustand/Live/Bestätigung als JSON) | ja | ja* | System › Service › Testspiel › Diagnose |
| Testmodus im Spiel automatisch sichtbar | ja | nein | **offen**: alte UI öffnete das Service-Panel; neu nur über Menü |
| Rechner herunterfahren / Beenden | ja | ja | System |
| Link zur bisherigen Oberfläche | – | ja | nur noch als unauffälliger Rückfall unter System › Service |

## Offene größere Lücken
1. Leerbild neu aufnehmen mit Kamerabild-Vorschau (Live, Request-/Kontext-IDs, Zeitgrenze) – Spielansicht.
2. Anzeigeoptionen (Schriftgröße, Kontrast, Bewegung).
3. Profil-Avatar, bevorzugte Einstellungen und Trainingsziele.
4. Statistikblock am Spielende mit Heatmaps und Zeiten.
5. Testmodus in der Spielansicht kenntlich machen bzw. Bestätigung direkt anbieten.
