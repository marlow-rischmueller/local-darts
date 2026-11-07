# PK-15: erster kontrollierter Live-501-Test, 07.11.2026

Status: Vorbereitung läuft. Keine Hardwarefreigabe oder MVP-Abnahme behauptet.
Zieltermin 19:00 MEZ; Nutzerauftrag vom 07.11.2026 hat Vorrang vor älteren Planungen.

## Umfang und Abnahme

501 Double Out, ein Spieler, vorhandene Engine. Automatische einschließlich
UNSICHER-Darts sofort vorläufig buchen. Boardgrafik mit tatsächlichen Schätzpunkten,
Mauskorrektur, eindeutige Feldauswahl/MISS, Ergänzen, Entfernen und Undo. Endgültige
Bestätigung nach stabiler vollständiger Entnahme; Teilentnahme bestätigt nicht.
Manueller Abschluss als Fallback ist ausdrücklich kein verifizierter Leer-Nachweis.
Auch Bust/Checkout bleiben vor Abschluss korrigierbar. Neues Spiel hat neue Test-ID.

Pakete und Dateigrenzen:

| Paket | Zuständigkeit | Prüfung |
|---|---|---|
| A | `app/game`, `app/server`, Browserassets; unveränderte Engine erweitern um reversible Dart-Edition, Bericht | unabhängige 27 Anforderungstests, bestehende App-Suiten, Node und Browser, frisches Review |
| B | `vision/live`, Bildarchiv, `app/live/bridge`; Stopp und Wiederanlauf | simulierte blockierende Quellen, bestehende Worker-/Bridge-Tests, frisches Review |
| Koordination | Integration, Startanleitung, Prozessprüfung, Sicherungsvorbereitung, Handoff | reale Git-/Testlage protokollieren |

Gemeinsame Schnittstelle: Board-mm mit Ursprung Bull, x rechts/y oben;
`position` ist automatisch/manuell ursprünglich beobachtet, `corrected_position`
separat. Fehlende Koordinate bleibt unbekannt. Mauspunkt bestätigt ein Feld,
keine mm-genaue Messung. `removed` ist unabhängig vom bisherigen `voided`.
Bildarchiv-Verknüpfung über Worker-Lauf, binding, seq, Match-/Visit-Kontext und
`live:<boot>:<lauf>:<seq>`; keine Bilder im WebSocket.

## Nachweise

- Basis `5a3c8d4` tatsächlich geprüft; Quellcodearchiv und SHA-256 im HANDOFF.
- Testautor in eigener Session: 27 neue Fälle, RED 25 fehlgeschlagen/2 bestanden.
  Keine bestehenden Tests verändert. Weitere Läufe und Review folgen.
- Zwei verwaiste Python-PIDs gehörten zu demselben alten UI-Testserver mit
  temporärem Datenverzeichnis; eindeutig zugeordnet und beendet.
- Bekannter Replaytest `test_real_single_throws_are_not_flagged_wholesale_as_ambiguous`
  bleibt unverändert und wird mit echten vorhandenen Daten gezielt nachgeprüft.
- Live-Hardware, Wurfdynamik, echte Entnahme und Latenz: bis Bereitschaft NOT_RUN.

## Gemeinsamer Hardwaretest

Erst nach Nutzermeldung: Lichtring an, Board leer, Nutzer am Board. Kurzer Kamera-
und Identitätscheck, vorläufige Kalibrierung `.local/kalibrierung/2026-11-06_abend`.
Keine produktive Installation oder neue Kalibrierung. Danach Server/Worker und
Browser starten, neues 501-Spiel, erste Aufnahme einzeln verfolgen, Korrektur
prüfen, alle Darts ziehen, genau einen Abschluss prüfen. Bei Fehlern manuellen
Fallback verwenden und Originalereignisse erhalten. Bericht nach Spielende sichern.

## Netzwerksicherung (noch kein Transfer)

Nur nach ausdrücklicher Bestätigung der Verfügbarkeit des zweiten Rechners/Z:.
Ziel `Z:\LocalDartsBackups\CustomDartSoftware\`; ausschließlich Kopien.
Quellen: `%USERPROFILE%\LocalDartsData\datasets`, kontrollierte Kalibrierung und
neue getrennte Live501-Daten einschließlich Bilder, Audit, Korrekturen und Berichte.
Eine laufende SQLite-Datei nicht roh kopieren: vorher vorhandene Snapshot-API
`localdarts.storage.backup.create_backup` verwenden oder Server sauber beenden.
Kein Mirror/Move/Purge/Rotation, keine Löschung lokaler Daten. Fehlende Quelle,
unvollständige Übertragung und Hashfehler sind Fehlschläge. Netzwerkprüfung und
Kopieren liegen außerhalb des Spielpfades und blockieren keinen Wurf.
