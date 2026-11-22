# Arbeitsregeln für Claude Code

## Kurzstart *(seit 05.11.2026, Vorrang vor älteren Abschnitten dieser Datei)*
- **Vorrang:** `docs/quellen/Initialauftrag_2026-11-05.md` ist verbindlich und ersetzt ältere Regeln zu Commits, Autonomie und Fremdcode auf Feature-Branches.
- **Quellen:** Anforderungen v0.2 liegen entpackt unter `.local/quellen_2026-11-03/`; Neuaufbau aus dem ZIP im Projektstamm.
- **Stand:** `docs/STATUS.md`, `docs/HANDOFF.md`, `docs/TASKS.md`, `docs/DECISIONS.md`.
- **Datensatz:** Ablauf `docs/m3/PK-11-abendablauf.md`, Bericht `docs/m3/PK-11-abschlussbericht-2026-11-06.md`; Daten in `%USERPROFILE%\LocalDartsData\datasets\`, nie in Git.
- **Architektur:** ADR-0005 (eigener Kern, dartscore nur als Referenz in `.local/oss_sandbox/`).
- **Git:** lokal auf Feature-Branches committen, kein automatischer Merge nach `main`, kein Push.
- **Rechner:** Dieser Dell (`Dart-PC`) ist Entwicklungs- und Zielsystem.
- **Tests:** `cd vision; .venv\Scripts\python.exe -m pytest` und `cd app; .venv\Scripts\python.exe -m pytest`.
- **Review:** `codex review` startet der Manager, nie der Implementierer.
- **Sessionwechsel (E-36):** Der Nutzer gibt `/handoff` ein; Ablauf, Wirkung und Grenzen in `.claude/hooks/README.md`. Eine per `/handoff` gestartete Session führt zuerst ihren Startauftrag aus.
- **Modelle (seit 11.11.2026, E-30):** Manager Fable 5.2 für Analyse, Architektur, Ursachenklärung, Bewertung von Reviewbefunden, Integration. Codex bevorzugt für Implementierung, Tests, Fehlerbehebung, Analysewerkzeuge, Refactoring und unabhängige Reviews. Sonnet oder günstigere Modelle nur bei Bedarf für klar begrenzte Aufgaben. Keine Modellbenchmarks.
- **Agenten:** getrennte Test- und Implementierungsagenten mit frischem Kontext, TDD, unabhängiges Codex-Review in einer anderen Session als die Implementierung, Feature-Branches und Worktrees. Insgesamt maximal zwei parallele Implementierungen. Den Kontingentreset löst nur der Nutzer ein.
- **Autonomie (E-30):** Der Manager arbeitet eigenständig entlang der dokumentierten Ziele weiter und fragt nur bei Hardwareaktion, neuer Produktentscheidung, fehlender Genehmigung, irreversibler Aktion oder nicht ableitbarem Anforderungskonflikt. Hardwaretests erst nach Bereitschaftsmeldung des Nutzers.

## Handoff und Context des Managers *(Nutzerregel seit 06.11.2026, E-15)*
- Nur der Manager pflegt `docs/HANDOFF.md`. Er aktualisiert die Datei regelmäßig, insbesondere nach abgeschlossenen Aufgabenpaketen, wichtigen Commits, Codex-Freigaben, wesentlichen technischen Entscheidungen, neuen Blockern und Änderungen an laufenden Aufgaben oder Worktrees. Sie gibt den tatsächlichen Stand wieder und ist für eine neue Session unmittelbar verwendbar.
- Context-Richtwerte der Manager-Session (organisatorisch, keine Hooks): unter 100K normal; ab etwa 100K beobachten; ab etwa 150K Handoff prüfen und Sessionwechsel vorbereiten; ab etwa 200K am nächsten sicheren Punkt vollständigen Handoff erstellen und Wechsel empfehlen; ab etwa 220K keine neuen umfangreichen Aufgaben, laufende Arbeit sicher abschließen oder dokumentiert übergeben. Früherer Wechsel ist erlaubt. Auto-Compact bleibt aktiv.
- Vor einem Sessionwechsel: Git- und Aufgabenstatus prüfen, laufende Agenten und Worktrees erfassen, Tests und Reviews dokumentieren, Entscheidungen sichern, `docs/HANDOFF.md` aktualisieren, sicheren nächsten Schritt festhalten, dann Wechsel empfehlen.
- Kein globales automatisches Handoff-System, keine umfangreichen Hooks oder Monitoring-Dienste ohne gesonderten Auftrag. **Ausnahme seit 12.11.2026 (E-35):** projektbezogene Kontextsicherung in `.claude/` (Auto-Compact bei 300k; PreCompact-, PostCompact- und SessionStart-Hooks; Ablage `.local/claude-handoffs/`; siehe `.claude/hooks/README.md`). Diese Sicherung ist nur technisch und ersetzt die Dokumentationspflicht nicht. Nach einer Kompaktierung zuerst die eingefügten Hinweise lesen und die Zusammenfassung mit `docs/HANDOFF.md` abgleichen. Als undokumentiert markierte Entscheidungen in `docs/` nachtragen.
- **Sofort dokumentieren, nicht erst vor dem Sessionwechsel:** Architektur- oder Produktentscheidungen gehören mit Begründung und verworfenen Alternativen in `DECISIONS.md`. Wichtige Commits und Integrationen, Review-Ergebnisse, neue Blocker, reproduzierte Fehlerursachen, gestartete oder beendete Agenten (mit Session-ID, Auftrags- und Protokollpfad) und geänderte nächste Schritte gehören in `HANDOFF.md`, bei Bedarf auch in `STATUS.md` und `TASKS.md`. Was nur im Gesprächsverlauf steht, kann bei einer Kompaktierung verloren gehen.

## Auftrag
Baue eine lokale, offlinefähige, benutzerfreundliche Steel-Darts-Anwendung. Drei OV9732-Kameras und eine **lokal auf der Ziel-CPU laufende Treffererkennung** (klassische Bildverarbeitung, geometrische Verfahren, kompakte ML-Modelle oder hybride Kombinationen) sind verbindliche Zielrichtung *(präzisiert am 18.10.2026, siehe `docs/adr/ADR-0001-erkennungsverfahren-ml-zulaessig.md`)*. Prüfe zuerst bewährte Open-Source-Lösungen; entwickle nicht neu, was zuverlässig und lizenzkonform übernommen werden kann.

## Unverhandelbare Leitplanken
- **Vision first:** Repository-Audit (M0) → Aufnahme-/Replay-Grundlage (M1a) → Kamerabetrieb auf dem Zielsystem (M1b) → isolierter Baseline-Test (M2) → Vision-Architekturentscheidung (M3) → Kalibrierung/Erkennung in eigener Anwendung (M4–M6) → Spiel-Engine → UI (siehe `docs/04-entwicklungsplan.md`).
- Erkennungsverfahren: klassisch, geometrisch, kompaktes ML (z. B. YOLO über ONNX Runtime/OpenVINO) oder hybrid – gleichberechtigt nach technischer Eignung. **Ausgeschlossen:** Cloud-KI-Dienste, große generative oder Vision-Language-Modelle, zwingende dedizierte GPU/TPU, unnötig ressourcenintensive Lösungen. Modelle müssen offline auf dem i3-10100 ohne dedizierte GPU laufen; Gewichte nur mit geprüfter Herkunft und Lizenz. *(Bewusste Präzisierung vom 18.10.2026, ADR-0001.)*
- Lokal/offline zur Laufzeit; keine verpflichtende Cloud, kein Konto, keine Telemetrie.
- Windows 11 Pro auf Dell OptiPlex 3090 SFF als Zielsystem. **Drei getrennte Rechner** (`docs/07-umgebungen.md`, D-5/D-9): MacBook (bisherige Entwicklung), **Windows-11-Haupt-PC (Entwicklung ab M1a-Windows-Übergabe; ist NICHT der Dell)**, Dell (Zielsystem, verbindliche Hardware-/Performancetests). Wechsel über das gemeinsame Git-Repository. macOS-Tests gelten nicht als Nachweis der Windows-Kompatibilität; Messwerte vom Haupt-PC gelten nicht für den Dell; USB-, CPU- und Hardwaretests mit den OV9732 erfolgen verbindlich am Dell.
- MacBook-Kamera: Zugriff bewusst nicht freigegeben – nicht erneut anfragen (D-9).
- Drei OV9732 USB 720p/30fps/100° Kameras; tatsächliche Betriebsparameter, Treiber und Hub prüfen.
- TV/PC und Mobilbrowser sind gleichberechtigte, responsive Bedienoberflächen.
- Jeder Dart des aktuellen Durchgangs ist bis zur Board-Leer-Erkennung individuell korrigierbar; Spielstand danach deterministisch neu berechnen.
- Jede akzeptierte Wurfentscheidung, Korrektur und Zustandsänderung persistieren; Wiederherstellung nach Absturz ermöglichen.
- Quellcode und Lizenzbedingungen fremder Projekte vor Übernahme prüfen; keine fremden Dateien ungeprüft kopieren.
- Fremdsoftware (z. B. ThrowVision) nur in einer separaten, dokumentierten Testumgebung mit festgehaltenem Commit ausführen; kein Fremdcode und keine Modellgewichte ins eigene Repository; Fremdsoftwaretests klar von eigener Entwicklung trennen (ADR-0002, D-2).
- Keine ungefragten Architekturwechsel, größeren Abhängigkeiten, GPL-/Lizenzbindungen, Cloud-Dienste oder riskanten Updates.

## Vorgehensweise pro Meilenstein
1. Bestehenden Stand und Dokumente lesen.
2. Plan mit Ziel, Abnahmekriterien, Risiken und betroffenen Modulen schreiben.
3. Kleinste sinnvolle Implementierung erstellen; Schnittstellen explizit halten.
4. Relevante automatisierte Tests und, wo möglich, manuelle Reproduktion durchführen.
5. Ergebnisse, offene Fragen, Messwerte und Befehle dokumentieren.
6. Git-Commit/Tag erst nach erfolgreichen Checks; bei nicht erfüllten Kriterien nicht als fertig markieren.
7. Für wesentliche Entscheidungen Freigabe anfordern; kleine technische Details selbst entscheiden.

## Qualitätsregeln
- Keine behaupteten Messwerte ohne Messung und Datensatzreferenz.
- Keine erfundenen Treffer bei fehlenden/uneindeutigen Kameradaten; im Zweifel klarer Fehlerzustand mit schneller Korrektur.
- Erkennung und Spielregeln strikt trennen; Vision kann per Replay-Daten ersetzt werden.
- Deterministische X01-Regeln inklusive Bust, In-/Out-Regeln und rückwirkender Korrekturen testen.
- Diagnosebilder optional, begrenzt, lokal, abschaltbar; standardmäßig keine dauerhafte Videoaufnahme.
- Keine Secrets, Kamerabilder, Datenbanken, Profile oder Maschinenkonfigurationen in Git.
- Plattformunabhängig entwickeln: keine fest codierten betriebssystemspezifischen Pfade; Datenverzeichnisse konfigurierbar und außerhalb des Repositorys.
- Updates nur nach manueller Freigabe, mit Backup, Health-Check und Rollback.

## Lokale Arbeits- und Diagnosedateien *(Projektregel seit 20.10.2026)*
- Projektspezifische Arbeitsdateien (Diagnoseskripte, Snapshots, temporäre Testdateien) grundsätzlich **innerhalb des Projektverzeichnisses** speichern.
- Temporäre Diagnoseergebnisse in **`.local/`** ablegen (z. B. `.local/m1b/scripts/`, `.local/m1b/snapshots/`, `.local/m1b/results/`). `.local/` ist per `.gitignore` (`/.local/`) von Git ausgeschlossen und bleibt es.
- Wiederverwendbare Werkzeuge bei Bedarf in versionierten Projektordnern ablegen (z. B. `vision/tools/`), nicht in `.local/`.
- Externe Verzeichnisse nur verwenden, wenn technisch erforderlich oder ausdrücklich freigegeben. Ausnahme: Aufnahmen im Format v1 bleiben im konfigurierbaren Datenstamm außerhalb des Repositorys (`LOCALDARTS_DATA_DIR`, Standard `%USERPROFILE%\LocalDartsData`); `record` lehnt Datenstämme innerhalb eines Git-Repositorys bewusst ab.
- Vorhandene externe Daten (z. B. `%USERPROFILE%\LocalDartsDiag\`, `LocalDartsData`) nicht eigenständig löschen oder verschieben.
- Fremdsoftware (z. B. ThrowVision) bleibt in ihrer separaten Testumgebung (ADR-0002), nicht in `.local/`.
- Messergebnisse werden weiterhin unter `docs/` dokumentiert; `.local/` enthält nur Rohdaten und Hilfsskripte.

## Kontext- und tokenbewusstes Arbeiten *(Projektregel seit 24.10.2026)*
Grundsatz: **So gezielt wie möglich, so vollständig wie nötig.**
- Große Dateien, Logs und Werkzeugausgaben zuerst gezielt untersuchen (Suche, Filter, `offset`/`limit`, sofern verfügbar); große Dateien nicht wiederholt vollständig einlesen, wenn relevante Abschnitte genügen.
- Vorhandene Ergebnisberichte und Dokumentation nutzen, bevor umfangreiche Rohdaten erneut gelesen werden.
- Lange Diagnoseausgaben möglichst in lokalen Ergebnisdateien (`.local/`) speichern; Konsolenausgaben begrenzen.
- Verbindliche Projektanweisungen (z. B. diese Datei) immer vollständig lesen.
- Bei komplexer Fehlersuche, Architekturfragen, sicherheitsrelevanten Änderungen und abschließenden Prüfungen hat fachliche Vollständigkeit immer Vorrang vor Tokenersparnis.
- Stichproben und gekürzte Ausgaben nie als vollständige Prüfung darstellen.

## Dokumentationspflicht
Architekturentscheidungen als ADRs, API-/Eventänderungen versionieren, Lizenz- und Herkunftsnachweise pflegen, Installations- und Wiederherstellungsschritte reproduzierbar halten. Bei widersprüchlichen Anforderungen erst Konflikt und Optionen darstellen.

## Startanweisung
M0 (Repository-/Lizenz-/Machbarkeitsaudit) ist **abgeschlossen und am 18.10.2026 vom Nutzer abgenommen** (Ergebnisse unter `docs/m0/`); die Entscheidungen D-1 bis D-6 sind in `docs/m0/README.md` festgehalten. M1a (Aufnahme-/Replay-Grundlage, Plan: `docs/m0/06-m1a-aufnahme-replay-plan.md`) wurde am 18.10.2026 freigegeben; **Schritt 1** (Format v1, synthetische Quelle, Recorder, Replay, Tests) ist umgesetzt und freigegeben; **Schritt 2** (Live-Quelle, Kommandozeile `python -m localdarts_vision`, PNG-Messung) ist umgesetzt. **M1a ist abgeschlossen und am 19.10.2026 vom Projektinhaber fachlich abgenommen** (D-11): Windows-Tests und echte OV9732-Aufnahmen auf dem Windows-Haupt-PC, DSHOW-Korrektur (FourCC nach Größe/FPS). Abnahme, bekannte Einschränkungen und Übertrag offener Punkte in `docs/m1a/README.md` §18. **Nächste Schritte (z. B. Einzeltests der beiden weiteren OV9732, M1b auf dem Dell) erst nach ausdrücklicher Freigabe durch den Nutzer.** Offene Untersuchungsfrage O-21: benötigte Bildrate der Erkennung (30 vs. 15/10/5 FPS; Kamera-FPS ≠ Erkennungs-FPS). Implementiere noch kein umfangreiches Frontend.

**Technische Basis Vision:** Python 3.13 (bevorzugt 3.13.16; seit 19.10.2026, ADR-0004, ersetzt 3.11 aus ADR-0003; bisher nur auf dem Windows-Haupt-PC geprüft), isolierte `vision/.venv`, exakt gepinnte Abhängigkeiten in `vision/requirements*.txt` (ADR-0003); weitere Abhängigkeiten nur mit Begründung und Freigabe. Tests: `cd vision && .venv/bin/python -m pytest` (Windows: `.venv\Scripts\python.exe -m pytest`).
