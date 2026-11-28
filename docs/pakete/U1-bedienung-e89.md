# U1 – Bedienungsänderungen nach E-89 (normal; Spielzustand berührt → Review)

Grundlage: DECISIONS E-89 (Nutzer, HW1 28.11.).

## Festlegungen
1. **Ein laufendes Spiel.** Startet der Nutzer ein neues Spiel, während ein nicht beendetes existiert, erscheint vorher
   „Es läuft noch ein Spiel (Spieler …, Stand …). Wirklich ein neues starten? Das alte wird beendet.“ Bestätigen → altes
   Spiel wird regulär über das vorhandene Abbruch-Ereignis (`MATCH_ABORTED`) beendet und persistiert, **erst dann** wird das
   neue gestartet (Server prüft serverseitig; zwei gleichzeitige Starts dürfen nie zwei laufende Spiele erzeugen).
   Abbrechen → nichts ändert sich. Die Startseite zeigt statt der Liste „Unterbrochene Spiele“ das eine laufende Spiel mit
   „Fortsetzen“. Altbestand mit mehreren unbeendeten Spielen bleibt lesbar: Startseite zeigt sie weiter, ein neuer Start
   beendet nach Warnung alle. Wiederaufnahme nach Absturz/Neustart unverändert.
2. **Knopf „Zur Startseite“** in der Spielansicht (TV und Mobil), ohne das Spiel zu beenden.
3. **Verknüpfung statt Autostart (F3.7):** `tools\Install-Autostart.ps1` wird zu `tools\Install-Verknuepfung.ps1` mit Ziel
   Desktop als Vorgabe (`-Ziel Desktop|Autostart`, `-Remove`); Name der Verknüpfung `LocalDarts`. README/Bedienhinweis anpassen.
   Bestehende Desktop-Verknüpfung des Nutzers bleibt gültig (gleiches Ziel/Argumente).

## Abnahme
- Server-Tests (Warnpflicht serverseitig: Start ohne Bestätigung bei laufendem Spiel → 409 mit Spielangaben; mit
  Bestätigung → altes beendet, neues läuft; Wettlauf zweier Starts; Replay/Wiederherstellung unverändert).
- UI: Node-Tests + Browserdateien seriell (Start-, Profil-, ui_flows-, Korrektur-Tests). Werkzeugtests für das Skript.
- Review: Manager-Diff + Codex-Review (Spielzustand).
