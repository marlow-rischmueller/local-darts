# T5 – Sauberes Beenden von Server und Werkzeugen (normal, Betriebssicherheit)

Anlass HW1 (28.11.): Strg+C beendete weder den Live-Server (`tools\Start-Live501.ps1 -Live`, Server-Ausgabe per Pipe ins
Log) noch das HW1-Werkzeug (`vision/tools/hw_sitzung.py`, wartete auf Eingabe). Der Manager musste Prozesse per PID beenden.

## Festlegungen
1. **Server:** Strg+C im Startfenster beendet Server **und** Live-Worker innerhalb von höchstens 5 s (Vorgabe): geordnet
   (Worker `stop`, Kamera-Freigabe, Export-/Log-Thread mit Frist wie T2/T3), danach Prozessende mit Exitcode ≠ 0 bei
   Abbruch. Hängt ein Schritt, Ende nach Frist trotzdem (fail-closed, Meldung im Log). Kein Worker-Prozess bleibt zurück
   (auch Enkelprozesse des venv-Starters). Ursache zuerst reproduzieren und benennen (Pipe `2>&1 | ForEach-Object` im
   Startskript, Signalbehandlung uvicorn/Windows, nicht-daemonische Threads, Worker-Kindprozess).
2. **Fenster schließen** (Konsolen-Schließereignis) und **Abmelden/Herunterfahren**: so geordnet wie unter Windows möglich
   (best effort in der Windows-Frist); Datenintegrität ist ohnehin durch das Ereignisjournal gesichert.
3. **HW1-Werkzeug:** Strg+C bricht auch während einer Eingabeaufforderung sofort ab; laufende Sitzung wird als
   `interrupted` geschlossen (nicht `recording` hinterlassen), bereits geschriebene Bilder bleiben unverändert.
4. Startskript-Hinweis „Beenden: Strg+C oder Fenster schließen“.

## Abnahme
- Tests (ohne Kameras, Fake-Worker): Server-Prozess in eigener Prozessgruppe starten, Strg+C/CTRL_BREAK senden → Ende
  < 5 s, kein Kindprozess übrig; ebenso über das Startskript (`-PlanOnly`/Testmodus ohne `-Live`). HW1-Werkzeug:
  Abbruch während `input()` und während Aufnahme (Fake-Quelle) → Status `interrupted`, Dateien unverändert.
- Betroffene Testdateien seriell grün (`test_server_*`, `test_live_supervisor`, `test_live_bridge`, Werkzeugtests,
  `test_hw_sitzung*`). Review: Manager-Diff + frisches Codex-Review (berührt Worker-Lebenszyklus).
