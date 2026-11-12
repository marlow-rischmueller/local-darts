# PK-16b – Referenz-Leerbild im laufenden Spiel

Nachbesserung vom 12.11.2026 auf `feature/pk16b-leerbild-v2`, integrierter
PK-16c-Stand mit erster PK-16b-Fassung `d87908f`. Schnittstelle:
[`PK-08-live.md`](../schnittstellen/PK-08-live.md#pk-16b-leerbild-im-laufenden-spiel-neu-aufnehmen-nachbesserung-12112026).
Unabhängiges Review der Nachbesserung: **AUSSTEHEND**, keine Eigenfreigabe.
HANDOFF bleibt beim Manager. Änderungen bleiben auftragsgemäß uncommittet.

## Design und Abnahmeumfang

Ziel: explizit bestätigte Neuaufnahme ohne Neustart oder Verlust gewerteter Treffer.
Worker, Bridge, HTTP und vorhandene Offline-UI bleiben getrennt. Keine Abhängigkeiten
und keine Erkennungsparameter geändert.

- Annahme wie beim Workerstart: `compensate` gegen die Kalibrierreferenz mit der
  bestehenden Driftgrenze (12 px), alle drei Homographien neu bestimmen, neuen
  Automaten mit neuer Leerreferenz vorbereiten. Kein Pixelvergleich zur alten
  Leerreferenz als Aufnahmegrenze. Erst nach erfolgreicher Vorbereitung und
  Archivierung alle drei Kameras atomar übernehmen; bei Fehler bleibt der alte
  Automat samt Referenz aktiv.
- Mindestens 1 s ununterbrochene Ruhe nach dem unveränderten Bewegungsmaß des
  Automaten, mindestens drei frische Bildsätze aller drei Kameras;
  Kameraidentität, Generation, Einzelzeitstempel, Bildlücken und Ruhe werden geprüft.
  Ein bereits unterwegs befindlicher Bildsatz zählt nicht. Schweigende Quellen haben
  eine Frist; die Bridge entwertet bei Timeout die Bindung.
- Neue Capture-Verzeichnisse mit sechs verlustfrei zurückgelesenen Original-PNGs
  (bisherige/neue Referenz), Hashes, Zeitstempeln, Messwerten und Kontext. Publikation
  vor der kurzen atomaren Referenzübernahme unter Workersperre. Originalkalibrierung
  bleibt unverändert; Archivfehler und Rebinding verhindern die Übernahme.
- Installation ersetzt den internen Automaten einschließlich Vergleichsbasis,
  Leerreferenz und bekannten Dartprojektionen. Spielstand, Visit und gewertete
  Darts bleiben in der App erhalten. Keine Spielkommandos aus Steuerantworten;
  während der Prüfung blockiert die Bridge auch bereits unterwegs
  befindliche Spielmeldungen atomar unter der Sitzungssperre.
- Ein unvollständiger Bildsatz durchläuft auch während der Anfrage den normalen
  Ausfallpfad (`feed(None)`, `_untrusted`, Status nicht bereit). Ein einzelner Ausfall
  genügt; nach Rückkehr keine Treffer ohne neues `LEER` oder Reset.
- Nach Erfolg sendet der Worker `LEER/leerbild_neu`. Ohne aktive Darts schärft dies
  die Automatik. Mit aktiven Darts unterdrückt die Bridge unter Sitzungssperre alle
  `LEER` bis zum Besuchswechsel: Nutzer bestätigt mit „Weiter“, keine Treffer gehen
  verloren. Danach liefert `_resend_leer` unter neuer Bindung wieder `LEER`.
- HTTP- und WebSocket-Ergebnisse werden über `request_id` zugeordnet. Eigene laufende
  Anfrage sperrt den Knopf; fremde alte Endzustände heben die Sperre nicht auf.
- Evidence gültiger Boardmeldungen erreicht über `live.board_evidence` die UI.
  `UNBEKANNT/referenz_veraltet` nennt das Entfernen aller Darts und die Neuaufnahme,
  wenn der echte Knopf mit `data-action="recapture-empty"` bedienbar vorhanden ist.

Grenze: **Ob das Board wirklich leer ist, bestätigt der Nutzer im Dialog.**
Die Software kann das ebenso wenig unabhängig prüfen wie beim Start. Ein fälschlich
als leer bestätigtes, ruhiges Board kann bei erfolgreicher Kompensation zur Referenz
werden. Die Lagekompensation darf weiterhin wegen Drift oder fehlender Bildmerkmale
scheitern; fehlende Frische und Bewegung verhindern ebenfalls die Übernahme.
Ohne `--test-data-dir` wird abgelehnt, damit kein Backup verloren geht. Neue Referenzen
gelten für den laufenden Worker; ein Neustart lädt die unveränderte Kalibrierung.
Einzeldart-Auswertung, `DetectionConfig` und sämtliche PK-16c-Leerschwellen bleiben
unverändert. Reale Prüfung und unabhängiges Review bleiben offen.

## Nachbesserung: TDD und ausdrücklich ersetzte Alt-Erwartungen

Je Fehler erst roter Regressionstest, dann Implementierung:

- Annahme: stabile Lichtänderung, neu bestimmte Homographien, Driftfehler erst an
  Kamera 3 und erneute volle Ruhezeit nach Bewegung: zunächst **3 rot**.
- Ausfall: ein einzelnes `None`, Wiederkehr mit Dart, kein Treffer bis neuem `LEER`:
  zunächst **1 rot** (die erste bereits unterwegs befindliche Lücke blieb unbeachtet).
- Schärfen: Worker-`LEER` und Wiederholung nach „Weiter“ zunächst **1 rot**;
  Bridge/Spiel mit 1 bzw. 3 aktiven Darts zunächst **2 rot**. Der Fall ohne aktive
  Darts war in der Bridge bereits grün; der fehlende Worker-Ausgang wurde korrigiert.
- UI: alter Endzustand A bei HTTP-Bestätigung B sowie Endergebnis vor HTTP:
  zunächst **2 rot**; Evidence-Statusfeld und echter DOM-Schalter je **1 rot**.
- Zusätzliche Randfälle jeweils erst rot, dann korrigiert: mindestens drei Sätze
  innerhalb der letzten ununterbrochenen Ruhezeit; `None` schon zwischen
  Anfrageankündigung und Start des Kontrollthreads; Kameraausfall während der
  Archivierung mit normaler Sperre; zweite Neuaufnahme nach manuellem Entfernen
  aller gewerteten Darts hebt die frühere Besuchssperre wieder auf.

Bewusst angepasste Tests der ersten Fassung (keine stillschweigende Abschwächung):

- `test_stuck_dart_never_becomes_reference_and_known_hits_survive` und
  `test_recapture_cannot_launder_a_dart_present_at_startup` verlangten eine Ablehnung
  nach Vergleich mit alten Bildern. Ersetzt durch ausdrücklich benannte Tests der
  Nutzerbestätigungsgrenze: stabile Inhalte können nach Bestätigung angenommen
  werden, genau wie beim Start. Der Fake kompensiert erfolgreich; dies beweist
  keinen Leerzustand. Die wirkliche Schutzgrenze steht nun ausdrücklich oben.
- `test_removed_board_recapture_keeps_hits_and_does_not_emit_leer` und der
  Backup-Test verboten jede Boardmeldung nach Erfolg und erwarteten die alte
  Maschine. Jetzt prüfen sie Neuaufbau und genau ein `LEER/leerbild_neu`, keine
  Dartmeldung. Der Erhalt gewerteter Treffer und der fehlende Besuchsabschluss
  werden an der zuständigen Bridge samt Spielzustand und „Weiter“ geprüft.

Sicherung des unveränderten Ausgangsstands außerhalb des Worktrees:
`%TEMP%/pk16b2-before-5a1badaac9ee4491b20a8fc000379798.zip`, SHA-256
`292F0F7F61F7B28A94DAF755E2AE3EA3C1389961D9EB544FBD53119B3EAB6C59`.

## Aktuelle Prüfungen der Nachbesserung (12.11.2026, SIMULIERT)

- Angeforderte Vision-Auswahl (`test_reference_recapture.py`, `test_live.py`,
  `test_pk16c_entnahme.py`, `test_pk16c_diagnostics.py`, `test_detection_machine.py`):
  **216 bestanden, 3 erwartete Fehler (`xfail`)**, 341,02 s. Darunter **27**
  Neuaufnahmefälle. Die drei unveränderten `xfail` betreffen den bekannten
  PK-16c-Lagesprung bei steckenden Darts (Folgearbeit PK-16g).
- Vollständige App-Suite: **1126 bestanden, 4 übersprungen**, 203,87 s.
  Die vier Fälle benötigen Windows-Symlinkrechte. Zwei Warnungen: bestehende
  Starlette-Abkündigung und nicht beschreibbarer pytest-Cache.
- App-UI (alle `tests/ui/*.test.mjs`): **55 bestanden**, darunter neun
  Neuaufnahmefälle; App-Neuaufnahme/Bridge/HTTP/WebSocket: **14 bestanden**
  (in der vollständigen App-Suite enthalten).
- Zusätzliche Worker-Regression `vision/tests/test_live_worker.py`:
  **57 bestanden**, 81,00 s.

Die erste App-Ausführung innerhalb der Sandbox hatte **1095 bestanden,
7 fehlgeschlagen, 22 Setupfehler, 4 übersprungen**: Edge/CDP-Verbindungen brachen
ab; zwei Backupskriptfälle benötigten die im Worktree fehlende `app/.venv`.
Die vollständige erfolgreiche Wiederholung lief außerhalb der Sandbox mit
einer temporären Worktree-Junction auf die Hauptprojekt-venv. Die Junction wurde
anschließend entfernt, die Hauptprojekt-venv blieb unverändert vorhanden.
Keine Tests dafür abgeschwächt oder übersprungen. Quellen und `PYTHONPATH` stammen
aus diesem Worktree, ausführende venvs aus dem Hauptprojekt; alle pytest-Tempdaten
liegen außerhalb des Repos. Ausgaben liegen unter `.local/pk16b-*-tests.txt`
bzw. `.local/pk16b-*-final*.txt`.

Keine Kameras, keine Live-Quelle, keine Originaldatenänderung, keine
Holdout-Abstimmung, kein Push/Merge, keine Eigenfreigabe. Unabhängiges Review
und Hardwarebestätigung stehen aus.

## Historische Tests der ersten Fassung (11.11.2026, SIMULIERT)

Vor Implementierung tatsächlich rot:

- Worker: Timeout beim Warten auf das bislang fehlende Antwort-Ereignis.
- Bridge: `AttributeError` für die fehlende Methode `reference_recapture`.
- UI: zwei Node-Tests rot wegen fehlendem Knopf/Dialog und Statusanzeige.
- Zusätzliche Race-Regression zuerst zweimal rot (Boardmeldung schloss den Visit,
  Dartmeldung änderte den Score), danach unter gemeinsamer Sitzungssperre grün.

Neue Fälle: erfolgreicher Austausch/Backup, mehrere neue Frames, belegtes Board,
Startbild mit Dart, entfernte Darts ohne Besuchsbestätigung, fehlende/eingefrorene/
alte Kameradaten, fehlende Metadaten, Generation, Bindungswechsel auch während
Archivierung, Kameraverlust während Archivierung, Timeout, Archivfehler,
Duplikate, Workerbestätigung, fehlendes Archiv, HTTP-Schema/Origin/Revision,
Dialogabbruch, Fortschritt, sichtbare Fehler und veralteter Dialog.

Ausgeführte grüne Prüfungen:

- Vision erweitert: **258 bestanden**, darin Machine/Leer **152** sowie Worker,
  Quellen und Capture-/Stopp-Regressionen. Nach weiteren Absicherungen Worker/Capture
  nochmals **98 bestanden**, abschließende Neuaufnahmefälle **20 bestanden**.
- Bridge/Server/Integration/Diagnose nach Race-/Timeout-Absicherung: **81 bestanden**.
- App-UI `node --test app/tests/ui/*.test.mjs`: **44 bestanden**.
- Vision-Web `node --test vision/tests/web/`: **85 bestanden**.
- Vollständige App-Suite abschließend einschließlich Race-/Timeout-Absicherung:
  **1117 bestanden, 4 übersprungen**, 160,40 s; eine bestehende Starlette-Warnung.

Umgebung: primäre `vision/.venv/Scripts/python.exe` bzw. `app/.venv/Scripts/python.exe`
unter `C:/Users/Darts/Projects/CustomDartSoftware`, `PYTHONPATH` jeweils auf die Quellen
dieses Worktrees. Alle pytest-Tempverzeichnisse außerhalb des Repos, keine Holdout-Daten.
Der erste volle App-Lauf in der Sandbox hatte Edge-/CDP-Abbrüche und zwei Fehler,
weil das unveränderte Backupskript eine venv im Worktree erwartet. Die erfolgreiche
Wiederholung lief außerhalb der Sandbox mit temporärer Junction `app/.venv` auf die
primäre App-venv (danach entfernt). Vier Windows-Symlinkfälle wurden wegen fehlender
Systemberechtigung übersprungen. Keine Änderungen an den betroffenen Tests/Skripten.

Quellcodesicherung vor Änderungen außerhalb des Worktrees:
`%TEMP%/pk16b-before-20261111-175335.zip`, SHA-256
`B36568BC131C183042B5743A2BF54632BEAB8179099894F9CB71B62A98B6C727`.
Keine Kameras gestartet, keine Hardwareabnahme, kein Push/Merge.
