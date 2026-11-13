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
  Archivierung alle drei Kameras atomar übernehmen; bei Fehler vor dem Austausch
  bleibt der alte Automat samt Referenz aktiv. Ein Ausgabefehler nach dem Austausch
  macht die erfolgte Übernahme nicht rückgängig und meldet keine Ablehnung.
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
  Der Schutz gehört zu Match und Visit in der Bridge, nicht zum Worker-Lauf;
  Worker-Neustart und Reconnect heben ihn nicht auf. Besuchswechsel, Spielende
  oder keine aktiven Darts mehr beenden ihn.
- Die UI erzeugt `request_id` beim bestätigten Klick mit `crypto.randomUUID()`
  ohne Bindestriche (32 kleine Hex-Zeichen). Diese Kennung bleibt unverändert;
  HTTP- und WebSocket-Ergebnisse werden ausschließlich über Gleichheit zugeordnet. Die eigene
  Anfrage sperrt bis zum Endergebnis oder zur lokalen 20-s-Frist; fremde alte
  Endzustände heben die Sperre nicht auf. Ablauf ist nur ein vorläufig unbekanntes
  Ergebnis: gültige späte Belege bleiben der aktuellen/zuletzt abgelaufenen Anfrage
  zuordenbar und dürfen eine neue Anfrage nicht überschreiben.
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

## Nachbesserung nach Review Runde 6 (12.11.2026)

Review-Reproduktion zuerst rot: A bei t=0 abgeschlossen, B bei t=2 abgeschlossen,
Workerneustart, Wiederverwendung von A bei t=14, ursprüngliche A-Frist bei t=15.
Jetzt lehnt die Bridge A unverändert mit ValueError/HTTP 409 ab. Zusammen mit
FIFO-Grenze und Timer-Endpfaden zunächst **10 rote Regressionstests**.

- **Kennungshistorie:** FIFO der letzten **256 angenommenen** Kennungen in der
  Bridge, unabhängig vom Worker-Lauf. Ein Duplikat verändert weder FIFO-Reihenfolge
  noch Anfrage, Anfragenummer, Timer, Bindung oder Workerauftrag. Nicht angenommene
  Anfragen verbrauchen keinen Eintrag. Nach Verdrängung ist eine Kennung nicht mehr
  im Duplikatspeicher; jede Annahme erhält deshalb zusätzlich eine frische
  Worker-Bindung (`bind`, ohne Automatenreset). Selbst dann können alte Antworten
  mit derselben Kennung nicht auf die neue Aufnahme wirken. Serverneustart verliert
  den Speicher; die UI erzeugt für jede neue Anfrage weiterhin eine neue UUID.
- **Timer:** `request_number` zählt innerhalb der Bridge fortlaufend und steht im
  Live-Anfragezustand. Timer und verspätete Übergabefehler prüfen diese Nummer,
  niemals nur die wiederverwendbare Kennung. Es gibt höchstens einen aktiven
  Timer-Slot; bei Erfolg, Ablehnung, Abbruch, Timeout, Rebinding, Detach,
  Workerwechsel/-ende und Stop wird er mit `cancel()` gelöst. Beim Timerstart wird
  unter der Sperre nochmals geprüft, ob genau diese Anfrage noch läuft. Ein vorher
  abgeschlossenes/ersetztes Gesuch startet keinen Timer mehr. Stop sperrt neue
  Anfragen. Reale Timerthreads werden nach Abschluss/Stop nachweislich beendet.
- **Weitere Kennungsstellen:** `_reference_dispatch_failed` und beide Prüfungen
  in `_reference_timeout` einschließlich fehlender Sitzung verwenden die Nummer.
  Workerantworten prüfen Kennung **und** Worker-Lauf/Bindung; nach Erwerb der
  Sitzungssperre erfolgt eine erneute Nummer-/Zustandsprüfung. Erst danach darf
  Erfolg Trefferschutz ändern. `_cancel_reference` schützt ausschließlich den
  aktuellen Match/Visit; ein veralteter Timeout/Übergabefehler setzt keinen Guard
  für eine neue Anfrage. `_valid_binding` kontrolliert weiterhin aktuelle Revision
  und Worker-Bindung. Die frische Bindung trennt auch verdrängte Kennungen sicher.

Tests zusätzlich zu Runde 5: **22 Python-Fälle** (einschließlich Fehler-Injektionen
zwischen Timerkonstruktion und Installation, realem Threadende, Sitzungslookup
und wartender Workerantwort). Der vorhandene HTTP-Test prüft 409 für A auch nach
abgeschlossenem B. Alte Tests adressieren den privaten Timeout-Helfer jetzt über
`request_number`; ihre Aussagen zu Timeout, Trefferschutz und Neustart bleiben
unverändert. Das Timer-Double für Startfehler unterstützt jetzt auch `cancel()`.
Ein weiterer zunächst roter Wiedereintrittstest belegt: Startet ein Status-Rückruf
bereits B, darf As Timeout danach Bs Bindung nicht mehr entwerten. Die Nummer wird
deshalb auch nach der Abschlussbenachrichtigung erneut geprüft.
UI und Vision sind unverändert. Keine Eigenfreigabe.

Abschluss Runde 6: **App 1183 bestanden, 4 übersprungen** (fehlende Windows-Rechte
für DB-Symlinks), 2 bestehende Warnungen (Starlette/Pytest-Cache). Darin enthalten:
**71 Neuaufnahmefälle**. **Node 296 bestanden**. Die vollständige App-Suite lief
einmal am Ende, nach Node; kein Vision-Lauf. Hauptprojekt-venv, Worktree-Code,
`--tb=short`, eindeutiges `--basetemp` unter `$env:TEMP`; temporäre `app/.venv`-Junction
nach dem Lauf entfernt. Bei zwei gezielten Grün-Zwischenläufen wurde der zweite
zu früh gestartet; die Abschlusssuiten liefen nacheinander. Keine Kameras,
kein Commit/Push/Merge und keine Änderungen an Manager-Dokumenten.

## Nachbesserung nach Review Runde 5 / E-37 (12.11.2026, historisch)

Beide MITTEL-Reproduktionen wurden zuerst am bisherigen echten UI-Code rot
nachgestellt: falsche Zuordnung von A nach Ablauf von B sowie Verlust der Kennung
durch HTTP 202 mit `{}` bzw. `{state:"checking"}` (**3 rot**, danach grün).
Die UI kennt ihre Kennung jetzt vor dem POST; weder HTTP noch WebSocket können
sie ändern. `referenceAbandoned`, `httpPending` und der `updates`-Puffer entfallen.
Aktuelle/zuletzt abgelaufene Anfrage, Frist und Reconnect-Abgleich bleiben erhalten.
Die lokale Frist löst die Sperre, verwirft aber nicht die eigene Kennung. Ein fremdes
`checking` ersetzt keinen eigenen Zustand und verlängert keine lokale Frist;
eine tatsächlich noch laufende Aufnahme wird weiterhin serverseitig mit 409 gesperrt.

Body: `{confirmed:true, base_revision:<Revision>, request_id:<32 kleine Hex-Zeichen>}`.
Die Bridge übernimmt die Kennung unverändert in Workerauftrag, Antwort und Livekanal;
der bestehende Worker reicht sie unverändert in sein Journal durch. Fehlendes
`request_id` bleibt abwärtskompatibel und erhält `uuid4().hex`. Explizites `null`,
andere Typen oder ein falsches Format im Body führen zu 422; falsche Kennungen
bei direktem Bridge-Aufruf zu ValueError (dessen Standard `None` bedeutet „fehlt“).
Eine bereits gespeicherte Kennung (seit Runde 6: FIFO der letzten 256) wird mit 409 abgelehnt, bevor
Bindung, Anfragezustand oder Workerauftrag verändert werden. Eine andere Kennung
wird während einer laufenden Aufnahme ebenfalls abgelehnt. Dieser Duplikatschutz
bezieht sich auf den im aktuellen Serverprozess gespeicherten Anfragezustand;
es gibt keinen persistenten Kennungscache über Serverneustarts hinweg.

Zusätzliche Abdeckung: 216 A/B-Kombinationen aus allen sechs Reihenfolgen von
WS-`checking(A)`, WS-Endergebnis A und HTTP-Antwort A; beide WS-Endzustände und
alle drei HTTP-Zustände; jeweils vor B, während B, nach B-Frist, nach B-Endergebnis
und zwei über diese Grenzen verteilte Folgen. Fremde Kennungen und fehlerhafte
HTTP-Antworten ändern weder Zuordnung noch bereits bekanntes Ergebnis. Elf neue
Python-Fälle prüfen Format, unveränderte Kennungsweitergabe, Duplikate ohne
Zustandsänderung und den Legacy-Aufruf. Die neuen API-Tests waren zunächst rot.

Angepasste Alt-Erwartungen: UI-Fixtures verwenden jetzt deterministisch erzeugte
Clientkennungen statt serververgebener `A`/`B`/`r1`; der POST enthält die Kennung.
Ein passendes WS-Endergebnis vor HTTP löst die Sperre jetzt sofort: Seine
Zuordnung steht bereits fest. Der Fremdkennungsfall bleibt gesperrt, und ein
späteres HTTP-`checking` darf ein bekanntes Endergebnis weiterhin nicht ersetzen.
Reconnect, Serverneustart und späte Ergebnisse nach Ablauf behalten ihre Aussage.
Keine Vision-Änderung und daher kein Vision-Testlauf in Runde 5; keine Eigenfreigabe.

Abschließende Tests strikt nacheinander: Node **296 bestanden** (davon 250
Neuaufnahmefälle, 220 zusätzliche Fälle); App-Suite einmal vollständig **1161
bestanden, 4 übersprungen**, 2 bestehende Warnungen (Starlette und Pytest-Cache).
Die vier Skips betreffen fehlende Windows-Rechte für DB-Symlinks. App-Lauf mit
Hauptprojekt-venv, Worktree-Code, `--tb=short` und eindeutigem `--basetemp` unter
`$env:TEMP`; die temporäre `app/.venv`-Junction diente nur bestehenden Backup-Tests
und wurde danach entfernt. Kein Kamerazugriff, keine Manager-Dokumente geändert.

## Nachbesserung nach Review Runde 4 (12.11.2026, historisch)

Review Runde 4: **NACHBESSERN**, zwei MITTEL-Befunde. Laut Manager sind die
Befunde aus Runde 3 behoben. Dieser Stand bleibt uncommittet und ohne Eigenfreigabe.

1. **Späte Ergebnisse:** Die UI hält aktuelle und zuletzt abgelaufene Anfrage als
   getrennte Datensätze einschließlich ihrer IDs. Die damalige Übernahme/Pufferung
   vor HTTP empfangener Kennungen ist seit Runde 5 durch feste Clientkennungen ersetzt.
   Die 20-s-Frist löst nur die Bediensperre. Späterer Erfolg oder Ablehnung ersetzt
   den vorläufigen Hinweis. Während B läuft, erscheint das Ergebnis von A nur als
   Zusatzinformation; sobald B ein eigenes Endergebnis hat, wird A verworfen.
   Fremde alte IDs, alte Sockets und Antworten eines verlassenen Matches können
   keine neue Anfrage überschreiben. HTTP-409-Tests belegen: Solange A serverseitig
   läuft, wird kein zweites Worker-Kommando erzeugt. Nach Server-Timeout entwertet
   `bind` A; der Worker prüft diese Ankündigung vor jedem Austausch, bevor ein
   nachfolgendes B übernehmen kann. Die lokale Frist allein beendet A nicht.
2. **Capture-Fehler:** Jeder `CaptureError` bei Annahme, Prüfung, Archivierung und
   Abschlussjournal läuft durch `_capture_failed`: Capture defekt, `testdaten`,
   nicht bereit und ausdrückliche Ablehnung, soweit die Ausgabe funktioniert.
   Vor dem Austausch bleiben Automat, Homographien, Referenz und Herkunftsdaten
   gemeinsam alt; nach dem Austausch bleiben sie gemeinsam neu und es wird keine
   falsche Ablehnung gemeldet. Vollständig verlorene Ausgaben bleiben in der
   Bridge ein unbekannter Ausgang mit Trefferschutz.
3. **Durchsicht:** 30 Übergänge in der folgenden Tabelle; 42 zusätzliche Testfälle
   gegenüber Runde 3 (16 Vision, 13 App, 13 Node), außerdem ein verstärkter UI-Fall
   A/B/C. Neben den zwei Reviewbefunden wurden sieben weitere Fehlergrenzen
   korrigiert: Annahme-Capturefehler ohne Endantwort; Zuordnung einer alten ID zu B;
   Wiederanzeigen von A nach abgeschlossenem B; Antworten nach Matchwechsel;
   Bridge-Übergabe/Timerstart ohne gesicherten Endzustand; fehlende erneute Prüfung
   der Metadaten nach dem Archiv; unnötige Journalaufrufe nach angefordertem Stop.

Die Review-Reproduktionen waren vor der Änderung rot: fünf UI-Fälle für späte
Antworten/A neben B sowie vier Capture-Injektionen vor dem Austausch. Zusätzliche
gefundene Fehler wurden ebenfalls erst mit rotem Test nachgestellt. Bereits durch
die jeweilige Korrektur abgedeckte neue Testfälle durften direkt grün sein.
Keine bestehende Erwartung wurde abgeschwächt. Der zuerst fehlerhaft benannte neue
Stop-Test wurde korrigiert und seine Rotphase am bisherigen Produktpfad wiederholt.

### Fehlerpfad-Tabelle (Runde 4, UI/API nach Runde 5 berichtigt)

V = [Vision-Neuaufnahmetests](../../vision/tests/test_reference_recapture.py),
A = [App-Neuaufnahmetests](../../app/tests/test_reference_recapture.py),
U = [UI-Neuaufnahmetests](../../app/tests/ui/reference-recapture.test.mjs).
Die Python-Auswahlkürzel sind mit `pytest -k` auffindbar; U nennt Testtitelpräfixe.
„Alt“ bzw. „neu“ bezeichnet immer den gesamten Referenzzustand, nicht nur die Bilder.

| Stelle / Ereignis | Zustand danach | Test |
|---|---|---|
| W01 Annahme ohne Bestätigung, gültige Bindung, Bereitschaft oder Archiv | Ablehnung, alt, kein Spielkommando | V: `worker_checks_confirmation`, `worker_requires_archive` |
| W02 `CaptureError` bereits beim Lesen der Annahmemetadaten | Explizite Ablehnung, alt, Capture defekt/nicht bereit | V: `capture_error_during_admission` |
| W03 Queue-Eingang, Input-/Zwischen-/Ablehnungsjournal oder Steuerhandler wirft | Merker freigegeben, Steuerthread lebt; Capturefehler sperrt, Folgeanfrage wird beantwortet | V: `reference_queue_insertion`, `rebind_queue_failure`, `control_journal_errors`, `unexpected_control_exception` |
| W04 Kamera fehlt, steht still, ist alt, wechselt Generation oder liefert keine Metadaten | Kein Austausch; bei Bildausfall `feed(None)`/Ausfallsperre; kein Treffer ohne LEER/Reset | V: `camera_freshness`, `single_missing_set`, `missing_set_while_request` |
| W05 Bewegung, zu wenige ruhige Sätze oder schweigende Quelle | Ruhe beginnt erneut; nach Frist Ablehnung, alt | V: `motion_restarts`, `minimum_three_sets`, `silent_source_times_out` |
| W06 Kompensation oder Aufbau der Kandidatenreferenz scheitert | Ablehnung, alle drei Kameras gemeinsam alt | V: `compensation_failure`, `candidate_preparation_failure` |
| W07 `publish`/PNG-/Archivfehler | Ablehnung, alt, Capture defekt/nicht bereit | V: `any_capture_error_before_exchange` (`publish`), `archive_error_preserves` |
| W08 Erstes/zweites `prepared_output` oder dauerhaftes Journal scheitert | Keine Übernahme, alt, Capture defekt; Endantwort ohne defektes Journal versucht | V: `any_capture_error_before_exchange` (`prepared_output`, `prepared_board`), `permanent_journal_failure` |
| W09 Serialisierung vor dem Austausch scheitert ohne Capturefehler | Ablehnung, alt; Capture bleibt nutzbar | V: `precommit_serialization_failure` |
| W10 Nach Archiv: Kamerastatus, unveränderte gültige Generation/Stempel/Identität oder Gesamtfrist verletzt; Rebinding angekündigt | Alt; kein Austausch; bei Capturefehler nicht bereit, bei Kameraausfall normale Sperre | V: `final_checks_after_archive`, `long_archive_with_fault`, `final_metadata_requires_valid`, `camera_loss_during_archive`, `recapture_rejects_rebinding_while_archiving` |
| W11 Stop während Blockierung, nach `publish` oder in letzter Statusabfrage | Kein Austausch, keine weiteren vorbereiteten Journalaufrufe nach bekanntem Stop, Merker frei | V: `stop_after_publish`, `stop_in_final_camera_status`; `test_live_shutdown_capture.py`: `stop_is_bounded` |
| W12 Gemeinsamer Austausch; danach Erfolgsausgabe wirft/geht vollständig verloren | Gemeinsam neu; Capture defekt, Erfolgsmeldung/Fehlerstatus versucht; niemals nachträglich „nicht übernommen“ | V: `changed_empty_scene`, `delivery_failure_after_exchange`, `permanent_output_loss_after_exchange` |
| W13 Timeout-/Terminaljournal scheitert im Steuer- oder Bildpfad | Alt, aktive Anfrage gelöst; Capturefehler sichtbar, Folgeanfrage sauber abgelehnt | V: `timeout_journal_failure_keeps_control`, `timeout_journal_failure_in_frame_path`, `terminal_emit_failure` |
| W14 Fehler-/Boardausgabe selbst wirft | Weitere Fehlerstatusausgabe versucht; Capture-/Ausfallsperre bleibt wirksam | V: `error_reporting_failure`, `outage_output_failure` |
| B01 HTTP-Validierung, falsche/erneut verwendete Kennung oder zweite Anfrage während A | 409/422 ohne Zustands-/Bindungsänderung; FIFO 256 über Worker-Neustarts; Verdrängung und Reihenfolge geprüft | A: `review6_reused_a_after_b`, `reference_id_history_is_bounded`, `server_client_request_id`, `server_rejects_retry_while_worker` |
| B02 Übergabe, Kommandorohr oder Aufbau/Start der Bridge-Frist scheitert | Aktuelle Anfrage terminal unbekannt/geschützt; Timer gelöst; verspäteter Fehler prüft Anfragenummer und ändert kein neues Gesuch | A: `bridge_dispatch_or_deadline_failure`, `lost_worker_command`, `old_timer_after_id_eviction`; V: `cancel_binding_before_retry` |
| B03 Fremde ID/Bindung/Lauf, wartende oder ungültige Workerantwort | Kennung plus frische Bindung/Lauf und erneute Anfragenummerprüfung unter Sperre; kein Überschreiben/neuer Trefferschutz für falsche Anfrage | A: `invalid_reference_replies`, `worker_reply_waiting_for_session`, `old_timer_after_id_eviction` |
| B04 Eindeutige Ablehnung vor Austausch | Kein neuer Trefferschutz; normal verifiziertes LEER darf weiterhin wirken | A: `known_failure_before_exchange` |
| B05 Erfolg und LEER mit/ohne aktive Darts, danach Weiter | Mit Darts kein Abschluss; ohne Darts scharf; neue Aufnahme nach Weiter durch wiederholtes LEER scharf | A: `recapture_keeps_active_hits`, `recapture_leer_arms_empty`; V: `success_emits_confirmed_leer` |
| B06 Bridge-Timeout, verspätetes A oder alter Timer nach Start von B | Timer an fortlaufende Nummer gebunden; jedes Ende/Ersetzen cancelt ihn; verspäteter Callback wirkungslos, auch nach Kennungsverdrängung, Sitzungslookup oder Wiedereintritt aus Benachrichtigung | A: `reference_timer_is_cancelled`, `completion_before_timer_install`, `real_reference_timer_thread`, `checking_reply_preserves_timer`, `timeout_session_lookup`, `timeout_notification_cannot_rebind`, `old_timer_after_id_eviction` |
| B07 Worker-Ausfall/-Neustart oder Reconnect nach bestätigter/unklarer Übernahme | Schutz bleibt je Match/Visit bis Weiter, Spielende oder keinen aktiven Darts erhalten | A: `visit_protection_survives`, `lost_success_reply`, `guard_ends_at_game_end` |
| B08 Revision/Visit/Match wechselt oder Hub-Benachrichtigung wirft | Alte Bindung wirkt nicht; Schutz folgt dem Visit; Benachrichtigungsfehler verliert keine Daten | A: `game_change_during_request`, `failed_hub_notification`; `test_live_bridge.py`: `match_switch_restarts_worker` |
| U01 Dialog abgebrochen oder Revision veraltet | Kein POST; neuer bewusster Dialog erforderlich | U: `reference dialog requires`, `a changed revision` |
| U02 HTTP/WS kreuzen sich vor Abschluss/Bestätigung | Eigene Client-ID steht ab Klick fest; passendes WS-Endergebnis sofort wirksam, fremder Zustand ignoriert; kein Doppelklick | U: `reference dialog requires`, `matching terminal WS before HTTP`, `old terminal A cannot release` |
| U03 HTTP-Ablehnung, Transportfehler, unvollständige/abweichende 202-Antwort | 409 als Ablehnung, Transportfehler vorläufig unbekannt; ungültige 202 ignoriert; Kennung und bekanntes Ergebnis bleiben erhalten, gültiges spätes WS-Ergebnis wirkt | U: `HTTP refusal`, `HTTP transport failure`, `review 5: malformed late HTTP`, `foreign WS and malformed`, `malformed HTTP acceptance` |
| U04 Lokale Frist vor HTTP/WS-Endergebnis | Nur Bediensperre gelöst; feste eigene ID bleibt erhalten, kein Meldungspuffer nötig; spätere gültige Meldung ersetzt unbekannt | U: `local deadline releases`, `late succeeded replaces`, `late failed replaces`, `late terminal HTTP` |
| U05 Beliebig verspätetes checking/Erfolg/Ablehnung A vor/nach Start und Ablauf B; späteres C | Jede Anfrage behält ihre Client-ID, keine Übernahme aus Nachrichten; A höchstens Zusatzinformation zu B, nach B-Endergebnis verworfen; spätes HTTP checking sperrt B nicht erneut | U: `review 5: expired B`, `immutable A/B identity` (216 Folgen), `late A is information during B`, `expiry of B cannot mistake`, `late HTTP after the local deadline` |
| U06 Reconnect mit fehlender/anderer/weiter bekannter eigener Anfrage | Fehlend: vorläufig unbekannt; gleiche aktive ID: Sperre bis Ergebnis/Frist; späte Belege bleiben zuordenbar | U: `server restart and reconnect`, `a different terminal after reconnect`, `reconnect retains the lock` |
| U07 Alter Socket oder Antwort eines verlassenen Matches | Ignoriert; neue Match-/Anfragezustände und Timer werden nicht überschrieben | U: `changing matches releases`, `malformed WS remains bounded and old socket` |
| U08 Ungültige WS-Meldung oder später Callback nach lokalem Ablauf | Keine falsche Erfolgsmeldung/erneute Sperre; Frist und Datensatzzuordnung bleiben wirksam | U: `malformed WS remains bounded`, `checking WS before a lost HTTP response`, `late HTTP after the local deadline` |

**PK-16h (13.11.2026):** Nach der Archivierung prüft `ensure_unchanged` je
Kalibrierkamera gültige Typen, endlichen `source_t`, `identity_valid is True` und
exakte Übereinstimmung von `generation`/`source_t` mit dem letzten ruhigen Bildsatz.
Nur hier entfällt die Altersgrenze zur aktuellen Worker-Uhr: Der Worker verarbeitet
während der PNG-Archivierung keine neuen Bildsätze. Konstruktor und `feed` behalten
ihre strenge Frischeprüfung (1,0 s). Eine simulierte Archivzeit von 1,5 s mit
unveränderten Daten muss daher gelingen (`long_archive_with_unchanged_metadata`).
Die Schlussprüfung verlangt weiterhin `OK`/`FRISCH` für alle drei Kameras und eine
Gesamtdauer **unter 10 s ab Konstruktion von `ReferenceRecapture`**, gemessen mit
`time.monotonic()` einschließlich Ruheprüfung, Kompensation und Archivierung.
Ab 10 s wird vor dem Austausch abgelehnt, selbst bei weiterhin gesundem Kamerastatus.
Der echte Rig-Status erkennt zusätzlich fehlenden neuen Bildinhalt nach 0,5 s;
seine Leser laufen unabhängig vom blockierten Vision-Worker weiter. Die Frist
begrenzt die Übernahme, kann einen blockierten nativen Archivaufruf jedoch nicht
vorzeitig beenden. Kein bestehender Test wurde abgeschwächt oder entfernt.

Grenzen bleiben ausdrücklich: Ohne gültig zuordenbare ID/Antwort ist das Ergebnis
unbekannt, nicht automatisch Erfolg oder Ablehnung. Serverneustart verliert den
nur im Bridge-Speicher gehaltenen Schutz; bestehende `RECOVERY_PRUEFUNG` gilt.
Blockierte native Aufrufe können nicht in Python abgebrochen werden; Fristen,
Bindungsentwertung und begrenzter Stop verhindern danach eine unbemerkte Wertung.
Ob das Board wirklich leer ist, bestätigt weiterhin der Nutzer. Keine Aussage
über Hardwarequalität aus diesen simulierten Tests.

Vor der externen Beendigung am 12.11.2026 um 16:08 Uhr war Node **76/76** grün;
die unterbrochenen pytest-Ausgaben sind kein Abschlussnachweis. Danach nur noch
sequenzielle Testprozesse und keine vollständige Vision-Suite. Sicherungen des
Ausgangsstands: `%TEMP%/pk16b2-r4-before-b1290b65c9de4ca48e4c8754e1cecd1f.zip`,
SHA-256 `A022342369B707A4DC3CA1F9AAA92B116683F9EB60870EB439886ED5F51C6389`,
und Manager-Patch `.local/pk16b/pk16b2-uncommitted-2026-11-12-vor-fortsetzung.patch`
im Hauptprojekt. Bestehende Änderungen wurden nicht verworfen oder zurückgesetzt.

### Abschlussprüfungen Runde 4 nach Fortsetzung

SIMULIERT, strikt sequenziell und ohne vollständige Vision-Suite. Quellen und
`PYTHONPATH` aus diesem Worktree, venvs aus dem Hauptprojekt; pytest-Tempdaten
außerhalb des Repos. Vollständige Ausgaben: `.local/pk16b-r4-resume-*.txt`.

| Suite / Modul | Ergebnis |
|---|---|
| `test_reference_recapture.py` | 62 bestanden |
| `test_live.py` | 69 bestanden |
| `test_pk16c_entnahme.py` | 28 bestanden, 3 bekannte `xfail` (PK-16g) |
| `test_pk16c_diagnostics.py` | 3 bestanden |
| `test_pk16c_review1.py` | 14 bestanden |
| `test_detection_machine.py` | 89 bestanden |
| **Vision-Auswahl zusammen** | **265 bestanden, 3 bekannte `xfail`** |
| `test_live_worker.py` und `test_live_shutdown_capture.py` | 78 bestanden |
| App-Node, alle `tests/ui/*.test.mjs` | 76 bestanden, darunter 30 Neuaufnahmefälle |
| App, vollständige `tests`-Suite einmal am Ende | 1150 bestanden, 4 übersprungen; 170,14 s |

Die vier App-Skips benötigen Windows-Symlinkrechte. Zwei bekannte Warnungen:
Starlette-Abkündigung und nicht beschreibbarer pytest-Cache. App wie zuvor mit
Fake-Daten außerhalb der Sandbox wegen der dortigen Edge/CDP-Abbrüche; die vor
der Unterbrechung angelegte Test-Junction auf die Hauptprojekt-venv wurde nach dem
Lauf entfernt. Alle oben genannten Ergebnisse stammen aus neuen, abgeschlossenen
Läufen nach der Fortsetzung; kein pytest- oder Node-Lauf lief dabei parallel.

Keine Kamera-/Live-Quelle gestartet, keine Originaldaten geändert, keine
Holdout-Abstimmung, kein Commit/Push/Merge. Schwellen, Einzeldart-Auswertung und
Manager-Dokumente unverändert. Unabhängiges Review bleibt ausstehend.

## Nachbesserung nach Review Runde 3 (12.11.2026)

Review Runde 3: **NACHBESSERN**, zwei MITTEL-Befunde; laut Manager sind die
Befunde aus Runde 2 behoben. Die Befunde dieser Runde wurden laut Manager im
unabhängigen Review Runde 4 als behoben bewertet.

- Der Steuerthread behandelt auch den Timeout im gemeinsamen Fehlerblock.
  Capture-/Journalfehler führen zu `testdaten` und nicht bereit; unerwartete
  Handlerfehler werden ebenfalls abgefangen. Terminalmeldungen lösen die aktive
  Anfrage in `finally`, auch wenn ihre Ausgabe scheitert. Ein lokaler Fehlerträger
  erhält die terminale Antwort für den journalfreien Capture-Fehlerpfad.
- Wartende Neuaufnahme-Eingänge werden gezählt und in `finally` freigegeben;
  fehlgeschlagenes Einreihen setzt die Ankündigung zurück. Auch Rebinding-Queue,
  Zwischen-/Ablehnungsmeldungen und Fehlerausgabe wurden abgesichert. Die normale
  Ausfallsperre bleibt selbst bei einem Fehler der Boardausgabe gesetzt. Folgende
  Anfragen werden weiter bearbeitet oder wegen Nichtbereitschaft klar abgelehnt.
- Die UI gleicht eine laufende eigene Anfrage nach Reconnect mit dem neuen
  Serverzustand ab. Kennt dieser sie nicht mehr, erscheint „Ergebnis unbekannt,
  bitte Board prüfen und bei Bedarf erneut aufnehmen“. Eine lokale Frist von
  **20 s ab Bestätigung** beendet eigenes `checking` auch ohne weitere Nachricht.
  Das gilt ebenso bei einer WebSocket-Bestätigung vor verlorener HTTP-Antwort.
  Verspätete HTTP-Antworten können weder die abgelaufene noch eine neue Anfrage
  wieder sperren/freigeben; eine weiterhin bekannte eigene Serveranfrage bleibt
  bis zum Endergebnis bzw. zur lokalen Frist gesperrt.
- „Ergebnis unbekannt“ bestätigt weder Übernahme noch Board-Leere. Ein erneuter
  Klick erfordert weiterhin den Dialog; eine tatsächlich noch laufende Anfrage
  kann der Server weiterhin mit `409` ablehnen. Der Trefferschutz aus Runde 2
  bleibt unverändert, einschließlich seiner Grenze beim Serverneustart.

TDD: Timeout-Journalfehler und hängenbleibende Terminalmeldung zunächst **2 rot**;
Rebinding-Queuefehler zusätzlich **1 rot**; UI-Reconnect, Server-`null` und lokale
Frist zunächst **3 rot**, verlorene HTTP-Antworten zusätzlich **2 rot**. Weitere
Fehler-Injektionen und Race-Fälle waren mit der jeweiligen Korrektur bereits grün.
Der UI-Harness führt Timer nun mit virtueller Zeit aus; Reconnect löst nur seinen
Backoff aus und kann dadurch nicht versehentlich die lokale Frist mit auslösen.
Keine bestehende Erwartung abgeschwächt, keine Schwelle geändert.

Sicherung vor Runde 3: `%TEMP%/pk16b2-r3-before-1dd2bf5b4cec48608a8f7745ae85f8ef.zip`,
SHA-256 `B378B1E16F66C17A190105F356E982769AE01A998FEEC02C7EAE1F9AEA46AE24`.

Prüfungen Runde 3 (SIMULIERT, Quellen/PYTHONPATH dieses Worktrees,
venvs des Hauptprojekts, pytest-Tempdaten außerhalb des Repos):

- Angeforderte Vision-Auswahl einschließlich PK-16c-Review-1-Regressionen:
  **249 bestanden, 3 bekannte `xfail`**, 418,92 s; **46** Neuaufnahmefälle enthalten.
- Vollständige App-Suite: **1137 bestanden, 4 übersprungen**, 205,53 s;
  Überspringen wegen Windows-Symlinkrechten, Warnungen wie zuvor Starlette/Cache.
- Worker/Capture/Stop: **78 bestanden**, 101,33 s.
- App-Node-Suite: **63 bestanden**, darunter **17** Neuaufnahmefälle.

App-Lauf wie zuvor außerhalb der Sandbox mit temporärer venv-Junction; danach
entfernt. Ausgaben: `.local/pk16b-r3-*-final.txt`. Keine Hardware/Live-Quelle,
keine Originaldaten-/Holdout-Änderung, kein Commit/Push/Merge, keine Eigenfreigabe.

## Nachbesserung nach Review Runde 2 (12.11.2026)

Review Runde 2: **NACHBESSERN**, 2 HOCH, 1 MITTEL, 1 NIEDRIG. Nachfolgende
Änderungen wurden laut Manager im unabhängigen Review Runde 3 als behoben bewertet.

- **Austauschgrenze:** Backup, Vorbereitung des Automaten, Serialisierung,
  Abschlussjournal und letzte Frische-/Bindungsprüfungen geschehen vollständig
  vor dem Austausch. Der gesamte neue Zustand (Automat mit Homographien/Referenz,
  Referenzkennung, Herkunfts- und Basisdaten, Capture-Verweis, LEER-Bindung) ist
  vorab angelegt und wird unter den Workersperren nur noch gemeinsam zugewiesen.
  Vorbereitete Abschlussmeldungen tragen im Journal `direction="prepared_output"`;
  das ist keine Behauptung, dass eine Meldung schon gesendet oder die Referenz
  bereits installiert wurde. Ein späterer Abbruch kann diese Vorbereitung entwerten.
- **Fehler nach dem Austausch:** Die Ausgabe liegt außerhalb des Ablehnungsblocks.
  Bei Ausgabefehler bleibt der neue Zustand vollständig installiert; der bestehende
  Capture-Fehlerpfad deaktiviert das defekte Journal, meldet zuerst die erfolgte
  Neuaufnahme und danach `testdaten`/nicht bereit. Eine dauerhaft unterbrochene
  Verbindung kann keine sichere Erfolgsmeldung liefern: Verliert die Bridge die
  Antwort einer laufenden Anfrage, schützt sie den damals gebundenen Visit mit
  aktiven Darts vorsorglich ebenso. Live-Status: `state="failed"`, zusätzlich
  `outcome="unknown"` und ein Hinweis auf die unklare Übernahme. Eine ausdrücklich
  empfangene Ablehnung vor dem Austausch erzeugt keinen neuen Trefferschutz.
- **Lebensdauer des Schutzes:** Speicherung in der Bridge je Match-ID/Visit-ID,
  unabhängig vom Worker-Lauf. Ein historischer Konflikt hebt ihn ebenfalls nicht
  auf. Nach „Weiter“ schärft ein wiederholtes `LEER` die neue Aufnahme wie üblich.
  **Grenze Serverneustart:** Der Schutz liegt nur im Speicher der Bridge und wird
  nicht persistiert. Nach einem Neustart des Servers greift die bestehende
  `RECOVERY_PRUEFUNG`; die konkrete Neuaufnahme-Sperre lässt sich ohne zusätzliches
  persistiertes Ereignis nicht zuverlässig rekonstruieren. Das Ereignismodell
  wurde auftragsgemäß nicht erweitert.
- **Herkunft der mitlaufenden Referenz:** `DetectionMachine.reference_version`
  steigt bei Referenzaustausch und PK-16c-Erneuerung. Der Worker gleicht sie nach
  `feed` ab und übernimmt Zeit und Kamerametadaten des erneuernden Bildsatzes.
  Ein späteres Backup beschreibt damit die tatsächliche bisherige Referenz.
- **Stop und weitere Fehlergrenzen:** Unmittelbar vor der gemeinsamen Zuweisung
  werden Stop/Shutdown und Capture-Ausfall geprüft. Kandidatenaufbaufehler,
  Journalfehler (einmalig und dauerhaft), Rebinding, Archivfehler, Frischeverlust
  und Stop lassen keine Mischung aus alter Referenz und neuen Homographien zurück.

TDD dieser Runde: Journalfehler nach erfolgreichem Backup zunächst rot (neuer
Automat trotz `failed`); Worker-Neustart/Reconnect und Entfernen aller Darts
zunächst 3 rot; falsche Backup-Herkunft zunächst rot (0,0 statt 3,8 s); Stop in
abschließender Statusabfrage zunächst rot; verlorene Antwort bei Exit/Fehler/Timeout
zunächst 3 rot; dauerhaft defektes Journal zunächst rot (fehlendes Endergebnis);
historischer Konflikt zunächst rot (Schutz zu früh gelöscht). Zusätzliche Tests
für Kandidatenfehler, bekannte Ablehnung und Ausgabefehler nach dem Austausch
waren mit der vorangehenden Korrektur bereits grün. Keine bestehenden Tests
abgeschwächt. Die Fehler-Injektion ins Abschlussjournal erfasst nun auch dessen
vorbereitete Meldungen (`prepared_output`), denselben fachlichen Fehlerpunkt.

Sicherung vor Runde 2: `%TEMP%/pk16b2-r2-before-ed932221c20344efbcc6959947592f41.zip`,
SHA-256 `BC2A37A1C9F3B81A95F4535E51506A21F1C00ED3F1916D719EE8AF865A77EB2C`.

## Prüfungen Runde 2 (SIMULIERT)

- Angeforderte Vision-Auswahl einschließlich `test_pk16c_review1.py`:
  **237 bestanden, 3 bekannte `xfail`**, 408,02 s. Enthalten sind **34**
  Neuaufnahmefälle. Die `xfail` bleiben die unveränderte PK-16c-Grenze beim
  Lagesprung mit steckenden Darts (PK-16g); kein neuer Fehler.
- Vollständige App-Suite: **1137 bestanden, 4 übersprungen**, 204,49 s. Darunter
  **25** Neuaufnahme-/Bridgefälle. Vier Windows-Symlinkfälle benötigen zusätzliche
  Systemrechte; Warnungen betreffen Starlette und den nicht beschreibbaren
  pytest-Cache. Lauf wie in Runde 1 außerhalb der Sandbox mit temporärer
  `app/.venv`-Junction zur Hauptprojekt-venv; Junction danach entfernt.
- Worker, Capture und Stop (`test_live_worker.py`, `test_live_shutdown_capture.py`):
  **78 bestanden**, 100,59 s.
- App-Node-Suite: **55 bestanden**. Keine UI-Änderung in dieser Runde.

Quellen/PYTHONPATH aus diesem Worktree, ausführende venvs aus dem Hauptprojekt;
pytest-Tempverzeichnisse außerhalb des Repos. Vollständige Ausgaben:
`.local/pk16b-r2-*-final.txt`. Keine Kamera oder Live-Quelle gestartet,
keine Originaldatenänderung, keine Holdout-Abstimmung, kein Commit/Push/Merge,
keine Eigenfreigabe. Einzeldart-Auswertung und Leerschwellen unverändert.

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

## Prüfungen der ersten Nachbesserung (12.11.2026, SIMULIERT)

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
