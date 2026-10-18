# Erweiterungsregister und Architekturvorsorge

**Ziel:** Zukünftige Wünsche früh sichtbar machen, ohne den MVP aufzublähen. Statuswerte: `MVP`, `P1` (erste Erweiterungsphase), `Später`, `Idee`. P1 bedeutet **nicht automatisch freigegebenen Entwicklungsauftrag**.

| ID | Erweiterung | Status | Heute erforderliche Architekturvorsorge |
|---|---|---|---|
| E-01 | Historische abgeschlossene Legs vollständig speichern | **MVP – Datenbasis** | Einzelwurf-Eventlog, Regeln, Spieler, Zeitstempel, Versionsschema, Replay |
| E-02 | Gegen eigene historische Legs spielen (Ghost/CPU-Replay) | **P1** | Reproduzierbare Turns und Wurfsequenzen; separater virtueller Teilnehmer |
| E-03 | Letzte X oder beste X eigene Legs als Gegner auswählen | **P1** | Abfragen/Indizes nach Spieler, Datum, Dartanzahl, Average und Checkout |
| E-04 | Mehrere UI-Themes | **P1/Später** | Design-Tokens, Theme-Konfiguration, keine fest codierten Farben |
| E-05 | Umfangreiche Statistiken/Spielerhistorie | **P1/Später** | Roh-Events statt ausschließlich aggregierter Werte |
| E-06 | 301 und weitere X01-Varianten | **Später** | Parametrisierte X01-Engine statt hart codierter 501 |
| E-07 | Cricket, Around the Clock, Trainingsspiele | **Später** | Spielmodus-Schnittstelle; Vision liefert nur Treffer |
| E-08 | Turniere, Ligen, Ranglisten | **Idee** | Match-/Spieler-/Team-IDs, getrennte Match- und Turnierlogik |
| E-09 | Erweiterte Checkout-/Trainingsanalysen | **Idee** | Trefferhistorie, getrennte Statistikmodule |
| E-10 | Akustische Treffer-/Checkout-Ansagen | **Idee** | Ereignisbasierte UI, konfigurierbare Benachrichtigungen |
| E-11 | Alternative Kameramodelle oder Positionen | **Idee** | Geräteadapter, flexible Kalibrierungsprofile |
| E-12 | Export/Import/Backup von Spieler- und Spieldaten | **Später** | Schema-Migrationen, stabile IDs und Versionierung |

## Ghost-Gegner – Funktionsskizze für P1
1. Abgeschlossene Legs inklusive tatsächlicher Wurfabfolge persistieren.
2. Im Spielstart „Gegen eigenes historisches Leg“ auswählen.
3. Filter: letzte X, beste X (Definition offen: wenigste Darts, bester Average, höchster Checkout), einzelnes Leg.
4. Virtueller Spieler reproduziert die gespeicherten Dart-Ergebnisse, nicht zufällig erzeugte CPU-Leistung.
5. Regelkompatibilität prüfen; z. B. kein Ghost-Leg mit anderen In-/Out-Regeln ungeprüft verwenden.
6. Vor Implementierung festlegen: Synchronisierung pro Turn oder Echtzeit, Verhalten bei Ghost-Checkout, Abbruch, Rematch, Statistiken.

## Erweiterungen aufnehmen
Neue Idee als Zeile mit ID, Nutzen, Priorität, Abhängigkeiten, Datenmodell-/API-Auswirkung und Entscheidungstatus erfassen. **Keine Erweiterung allein aufgrund der Aufnahme implementieren.** Vor jedem größeren Meilenstein prüfen, ob die Architektur die P1-Vorhaben weiterhin ohne aufwendige Migration erlaubt.
