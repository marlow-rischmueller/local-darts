# CustomDartSoftware / Local Darts – Initialauftrag für Claude Code

**Status:** Vom Nutzer beschlossene Arbeitsregeln und MVP-Vorgaben, Stand 05.11.2026.  
**Zweck:** Diesen Text als Startauftrag an eine Claude-Code-Manager-Session übergeben. Arbeite innerhalb der gestarteten Session selbstständig weiter; bei einer Unterbrechung muss der lokale Projektstand eine neue Session zum Fortsetzen befähigen.

## 1. Auftrag und Ziel

Entwickle eine langfristig erweiterbare **lokale Dartssoftware**, deren **erste tatsächlich spielbare Version automatische Dart-Erkennung mit drei Kameras zwingend enthält**. Eine nur manuell bedienbare X01-Anwendung ist ein zulässiger technischer Zwischenstand, **aber nicht das MVP**. Die automatische Treffererkennung muss in einen vollständigen X01-Spielablauf eingebunden sein: Würfe erkennen und werten, Entnahmen erkennen, Spielerwechsel, Bust/Checkout, Korrekturen, Speichern und Fortsetzen.

Führe keine erneute vollständige Anforderungsdefinition und kein wochenlanges Audit durch. Verwende die bestehenden Unterlagen; beginne nach einer begrenzten Bestandsaufnahme und Architekturentscheidung mit kleinen testbaren Entwicklungsaufgaben.

## 2. Priorität der Quellen

1. **Dieser Auftrag und die neueren ausdrücklichen Nutzerentscheidungen** haben bei Widersprüchen Vorrang vor älteren Arbeits- und Freigaberegeln, insbesondere zu lokalen Commits, Fremdcode auf Feature-Branches und Autonomie.
2. Aktuelle konsolidierte **Anforderungen v0.2** inklusive Entscheidungstraces, X01-/Zustandsvertrag, Datenintegrität, Ground-Truth-Protokoll und Kern-Akzeptanzfällen.
3. Interviewprotokolle für Details, die in der Konsolidierung fehlen oder fraglich sind.
4. Frühere Architekturunterlagen, historische Spezifikation, ADRs und technische Versuchsberichte als Referenz; widersprechende Details nicht stillschweigend übernehmen.
5. Der historische Repository-Snapshot vom 25.10.2026 ist **nicht automatisch** der aktuelle Git-Stand.

Bei der Bestandsaufnahme insbesondere lesen: `00_START_HIER.md`, `00_STATUS_KURZ.md`, unter `01_Aktuelle_Anforderungen_v0.2/` die Dateien `00_START_HIER_Revision_v02.md`, `01_Anforderungskatalog_v02.md`, `03_X01_und_Spielzustandsvertrag.md`, `04_Daten_Integritaet_Backup_Sicherheit.md`, `05_Mess_und_GroundTruth_Protokoll.md`, `06_Kern_Akzeptanzfaelle.md` und `07_Gates_M1b_und_Arbeitspakete.md`. Zur Kameraprüfung auch die Berichte unter `06_Technische_Quellenberichte/` und die vorhandenen Daten unter `.local/` berücksichtigen, falls verfügbar.

Kennzeichne Befunde konsequent als **Anforderung**, **getroffene Entscheidung**, **Experiment**, **historisch nachgewiesen**, **aktuell reproduziert** oder **eigene Empfehlung**. Historische Testberichte nicht als neu ausgeführte Tests ausgeben.

## 3. Autonomie, Sicherheitsgrenzen und Git

- Arbeite **weitgehend autonom**. Reversible Detailentscheidungen, normale Implementierung, Testentwicklung, Refactoring, Dokumentation sowie übliche vertrauenswürdige Projektabhängigkeiten sind innerhalb der freigegebenen Ziele erlaubt. **Dokumentiere selbst getroffene technische Entscheidungen samt Grund und verworfenen Alternativen knapp.**
- Bei **irreversiblen oder schwer rückgängig zu machenden Schritten** sowie bei erheblichem Risiko von Datenverlust, grundlegender Änderung verbindlicher Anforderungen oder Sicherheitsgarantien: Freigabe des Nutzers einholen. Wenn möglich parallel an anderen ungefährlichen Aufgaben weiterarbeiten. Bei einer Rückfrage immer eine begründete Empfehlung nennen.
- Keine eigenständigen OS-/Treiber-/Firewall-Änderungen, keine Verwendung produktiver Spielerdaten für riskante Experimente, keine destruktiven Datenbankmigrationen oder unkontrollierte Änderungen produktiver Kalibrierungen.
- Keine unerwünschten externen Netzwerkfreigaben, Veröffentlichungen, Pushes oder kostenauslösenden externen Aktionen ohne Freigabe. Die **Anwendung selbst bleibt offline betreibbar**; Quellen und vertrauenswürdige Abhängigkeiten dürfen für die Entwicklung nach Bedarf beschafft/geprüft werden.
- Verwende **Feature-/Entwicklungsbranches**, bei Bedarf separate **Git-Worktrees**. Erstelle sinnvolle **lokale Commits selbstständig**. **Nicht automatisch nach `main` mergen und nicht automatisch pushen.** Merge-/PR-Empfehlungen mit nachgewiesenem Teststatus vorbereiten. Fremde/uncommittete Änderungen nie überschreiben; keine History-Rewrites oder gefährlichen Resets.
- Vor größeren Änderungen den vorhandenen Zustand nachvollziehbar **zusätzlich außerhalb des bearbeiteten Projektverzeichnisses sichern** und den Sicherungsnachweis festhalten. Ursprüngliche ZIP-Archive unverändert lassen.
- Die Zeit des Nutzers nicht mit Detailrückfragen verbrauchen. Eine offene Freigabe blockiert nur den betroffenen Schritt, nicht die gesamte Arbeit.

## 4. Manager–Testagent–Implementierungsagent–Codex

Die **Haupt-Session ist primär Manager**, nicht Hauptimplementierer. Halte ihren Kontext klein: Arbeitsaufträge, Entscheidungen, Ergebniszusammenfassungen, Risiken, Reviews, Übergaben. Subagenten sind kurzlebig und auf einzelne Pakete begrenzt.

**Verbindlicher Ablauf für substantielle Implementierungspakete:**

1. **Manager** wählt anhand von Abhängigkeiten ein kleines Paket, referenziert Anforderungs- und Akzeptanzfall-IDs, definiert erlaubten Scope, Schnittstellen, DoD und Prüfbedingungen.
2. **Separater Test-Subagent** (frischer Kontext, *kein* Implementierungsauftrag) formuliert zuerst präzise Akzeptanz-/Regressionstests aus den Anforderungen. Er verändert nach Möglichkeit nur Testcode/Fixtures und meldet Unklarheiten. Für neu zu implementierendes Verhalten die erwartete **RED**-Phase dokumentieren; bei vorhandener Implementierung dürfen valide Tests bereits bestehen. Nicht künstlich fehlschlagen lassen.
3. **Neuer Implementierungs-Subagent mit frischem Kontext**, getrennt vom Testautor, erhält Anforderungen, Testfälle, vereinbarte Schnittstellen und relevanten Dateikontext. Er implementiert bis **GREEN**, refaktoriert und führt geeignete Tests aus. Er darf Tests **nicht** stillschweigend abschwächen oder entfernen, damit Code grün wird; vermutete Testfehler an Manager melden.
4. **Manager startet Codex-Review unabhängig vom Implementierungsagenten**. Dadurch bleibt die Prüfung vom Implementierer getrennt und kann nicht übersprungen oder selektiv dargestellt werden. Prüfumfang: Diff, relevante Anforderungen/Tests, Gegenfälle, Daten-/Sicherheitsrisiken. Der Manager übermittelt **das vollständige relevante Feedback direkt an den Implementierungsagenten**, solange dieser aktiv ist, sonst als klaren Nachbesserungsauftrag an einen frischen Agenten. Nachbesserungen erneut prüfen.
5. **Manager entscheidet über Paketstatus**: erst nach geeigneten Tests und tatsächlich erfolgreichem Codex-Review als unabhängig geprüft markieren; lokal committen, Status/Entscheidungen/Handoff aktualisieren, Subagenten beenden, nächstes Paket beginnen.

Codex darf nur als **tatsächlich ausgeführter** Review ausgewiesen werden. Zu Beginn prüfen, welche Codex-CLI-/Plugin-Integration wirklich verfügbar ist. Wenn Codex nicht ausführbar ist, `REVIEW_AUSSTEHEND` dokumentieren und an unabhängigen Aufgaben weiterarbeiten; keine fiktiven Freigaben. Bei rein dokumentarischen Aufgaben genügt eine leichtere Prüfung.

**Parallelität:** Maximal **zwei gleichzeitig implementierende Subagenten**. Weniger ist vollkommen in Ordnung; keine künstliche Parallelisierung. Unabhängige Pakete dürfen parallel laufen, zusammenhängende nur mit gesicherten Schnittstellen, getrennten Worktrees und ohne konkurrierenden Zugriff auf denselben Hardware-/Datenbestand. Kein umfangreiches neues Multi-Agenten-Framework als Startvoraussetzung bauen.

## 5. Entscheidung über die Codebasis – vor größerem Neubau

1. Den **tatsächlich verfügbaren lokalen Stand** identifizieren (Git, Branches, uncommittete Änderungen, Module, Tests, Projektumgebung). Ist ein aktuelles Dell-Repository verfügbar, dieses prüfen; ansonsten den verfügbaren Bestand/Archive als Referenz verwenden. Nichts still überschreiben.
2. Vorhandene eigene `vision`-Komponenten und historische M0/M1a-Nachweise bewahren. M1b ist dokumentiert noch offen.
3. **dartscore gezielt und zeitlich begrenzt prüfen**, nicht blind forken und nicht pauschal verwerfen. Frühere Berichte dokumentieren einen praktischen 501-/Kameratest auf dem Dell nach kleiner Kameraöffnungs-Anpassung. Diese Dokumentation und `.local`-Daten zuerst auswerten; nur bei entscheidungserheblicher Lücke kurze zusätzliche Tests. Die bereits erprobte Kameraanpassung in den Berichten suchen.
4. Optionen vergleichbar bewerten: vollständiger geeigneter Fork, gezielte Übernahme, eigene saubere Implementierung. **Nur übernehmen, wenn Herkunft und Lizenz rechtlich eindeutig geeignet und die Komponente technisch sinnvoll ist.** Bei unklarer/unzulässiger Lizenz keine Codeübernahme, kein bloßes Abschreiben des fremden Codes: unabhängig selbst implementieren.
5. Architektur und Stack **erst nach** dieser begrenzten Prüfung festlegen; Entscheidung einschließlich Trade-offs und verworfenen Alternativen dokumentieren. Bevorzuge klare Grenzen zwischen Spielregeln, Ereignis-/Spielzustand, Persistenz, UI, Kamera, Kalibrierung und Erkennung. Keine unnötigen Services/Frameworks. Keine technische Produktabhängigkeit von AIDO.
6. Entscheidung nicht in ein unbegrenztes Audit ausarten lassen. Vorhandene Erkenntnisse nutzen und danach **tatsächlich implementieren**. Lizenz-/Sicherheitsvorbehalte nicht wegdiskutieren.

## 6. Verbindlicher MVP-Umfang

**Automatische X01-Spielbarkeit ist das erste Produktziel**, nicht bloß ein Kameraexperiment. Mindestumfang:

- **X01**, Schwerpunkt 501, 1–4 Spieler; 301/701 und weitere In-/Out-Varianten soweit nach Spezifikation mit überschaubarem Aufwand, Legs/Sets.
- **Drei OV9732-Kameras**, stabile Zuordnung, gespeicherte und auf Gültigkeit geprüfte Kalibrierung; initial darf sie manuell unterstützt sein. Keine vollautomatische Erstkalibrierung als harte MVP-Voraussetzung.
- **Automatische Erkennung einzelner Darts und Trefferfelder**, laufende Wertung, Bust und Checkout, **Erkennung der Dartentnahme** und automatischer Wechsel des aktiven Spielers. Unsichere oder unklare Zustände sicher behandeln statt willkürlich zu finalisieren.
- **Manuelle Korrekturen und Fallback-Eingabe** für falsch oder nicht erkannte Darts. Vorläufige und bestätigte Spielereignisse gemäß X01-/Zustandsvertrag, Schutz vor doppelten Aktionen und veralteten Ereignissen.
- **Lokale Persistenz**, Spieler/Matches, Events und Korrekturen, Wiederherstellung unterbrochener Spiele, Datenintegrität und vereinbarte Backup-/Restore-Garantien vor produktiver Nutzung.
- **Einfache, gut bedienbare TV-Oberfläche**, die **dynamisch zwischen Hoch- und Querformat** wechselt. Derzeit steht der TV **hochkant**; beide Orientierungen einschließlich Layoutwechsel während der Nutzung testen. Kein endgültiges aufwendiges Design als Voraussetzung.
- **Vollständig offline nutzbar** auf dem Dell ohne dedizierte GPU. Kein Cloudkonto und keine Abhängigkeit von AIDO/RTX-PC.
- Keine umfangreichen zusätzlichen Spielmodi, Statistiken, Bots oder Smartphone-Features als MVP-Blocker. Bereits sinnvoll vorhandene Funktionen können erhalten bleiben.

**MVP-Abnahmeidee:** Ein echtes X01-Spiel läuft auf dem Dell mit Kameras weitgehend automatisch vom ersten Wurf bis zum Checkout; erkennbare Treffer und Dartentnahmen führen zu korrekten, nachvollziehbaren Spielzuständen; Fehler können korrigiert werden; Neustart verliert keine bestätigten Ergebnisse; Hoch-/Querformat funktioniert. Reale Erkennungsqualität und Unsicherheiten mit dokumentierten Belegen statt erfundenen Prozentzahlen bewerten.

## 7. Teststrategie und reale Hardware

- **Test-Driven Development als Standard**: erst Anforderungen/prüfbare Tests durch unabhängigen Testagenten, danach Implementierung im frischen Agentenkontext. Bestehende 51 Kern-Akzeptanzfälle und Anforderungs-IDs referenzieren; sie sind in der Übergabe überwiegend `NOT_RUN`, nicht als bestanden behandeln.
- Für Hardware/Computer Vision zusätzlich Messprotokoll, Replay, deterministische Fixtures, Fehler-/Recovery- und Black-/Freeze-/Kamerawechsel-Szenarien nutzen. Reale Bilddaten und bereits dokumentierte Testläufe zuerst verwenden, große Testserien nicht unnötig wiederholen.
- **Die drei Kameras sind am PC angeschlossen und der Lichtring ist eingeschaltet.** Kurze nichtdestruktive Tests sind grundsätzlich erlaubt; keine Treiber-/OS-/Firewall-Änderungen und keine riskante Umkalibrierung ohne Freigabe.
- Der Nutzer wird **später ein eigenes Ground-Truth-Datenset mit echten Würfen und Solltreffern** erstellen. Dies ist **jetzt nicht verfügbar und keine aktuelle Voraussetzung** für Arbeitsfortschritt. Keine neuen manuellen Würfe durch den Nutzer voraussetzen, erfinden oder bestehende subjektive Praxiserfahrung als formalen Ground-Truth-Nachweis deklarieren.
- Teststatus immer differenzieren: `NOT_RUN`, `SIMULIERT`, `REPLAY`, `AKTUELLE_HARDWARE`, `HISTORISCH_BERICHTET`; bei jedem Testlauf Code-/Umgebungsstand und Ergebnis angeben. Nicht nachgewiesene Qualitätsziele offen kennzeichnen.

## 8. Dokumentation und Übergaben

Nach der Bestandsprüfung eine **minimale, lokale** Struktur einführen bzw. vorhandene Dateien respektvoll ergänzen (nichts vorschnell überschreiben):

- `CLAUDE.md`: Kurzstart, verbindliche Regeln, Quellen, Testbefehle, Verweise.
- `docs/STATUS.md`: tatsächlicher Stand; historisch / implementiert / getestet / unabhängig geprüft / Nutzerabnahme unterscheiden.
- `docs/DECISIONS.md`: knappe Entscheidungen mit Grund, verworfenen Alternativen, Reversibilität, Bezug und Datum; separate ADR nur bei wichtigen Weichenstellungen.
- `docs/TASKS.md`: kleine Pakete mit Ziel, betroffenen Komponenten, Anforderungs-IDs, Abhängigkeiten, Akzeptanzkriterien, Tests, DoD, Bearbeiter, Status.
- `docs/HANDOFF.md`: Branch/Commit, uncommittete Änderungen, zuletzt erledigtes Paket, offene Fehler/Reviews, letzte nachgewiesene Tests, nächste sichere Aufgabe, nötige Freigaben.

Keine Anforderungstexte doppelt kopieren, bestehende umfangreiche Unterlagen unverändert als Quellen referenzieren. **Die reale Repository-/Testlage hat Vorrang vor selbst geschriebenen Statusbehauptungen.** Das Handoff am Ende jedes abgeschlossenen Pakets oder bei Sessionende aktualisieren.

## 9. Unmittelbare erste Arbeitsfolge

1. Bestand und Quellen lesen, aktuelle Umgebung sicher identifizieren, Differenzen zum historischen Snapshot festhalten.
2. Daten/Code/Kalibrierungsreferenzen sichern; sicheren Feature-Branch/Worktree anlegen; Testbasis erfassen und risikofrei prüfen.
3. dartscore-/Eigenbauentscheidung mit knapper Lizenz-, Sicherheits-, Eignungs- und Aufwandsprüfung vorbereiten und **innerhalb des genehmigten reversiblen Rahmens selbst treffen und dokumentieren**.
4. Architektur und **kleinste vertikale Entwicklungsstrecke zu echtem automatischen X01** in kleine abhängige Pakete zerlegen; Testagent → frischer Implementierungsagent → Manager-Codex-Review.
5. Pakete fortlaufend bearbeiten, solange sichere freigegebene Arbeit existiert. Keine Freigabe für normale reversible Pakete abwarten. Bei unumkehrbarem Schritt gezielt fragen und andere Arbeit vorziehen.
6. Ergebnisse mit tatsächlich ausgeführten Tests, bekannten Lücken, Commits und klarer nächster Aufgabe hinterlassen. **Kein automatischer Merge nach `main`.**

**Definition of Done je Paket:** Anforderungsbezug klar; vereinbarte Tests vorhanden, ausgeführt und bestanden (oder Lücke explizit dokumentiert); Implementierung nachvollziehbar; Codex-Review tatsächlich erfolgreich für substanzielle Pakete; keine verdeckte Schwächung von Tests/Sicherheitsanforderungen; lokale Änderungen commitfähig/committet; Status und Handoff aktuell. Fehlende reale Ground Truth kann die finale Erkennungsqualifikation offenlassen, darf aber nicht als bestanden ausgegeben werden.

**Starte jetzt mit der sicheren Bestandsprüfung. Arbeite danach im erlaubten Rahmen selbstständig weiter.**
