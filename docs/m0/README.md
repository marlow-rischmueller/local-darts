# M0 – Repository-Audit und technische Bestandsaufnahme (Ergebnis)

**Stand:** 18.10.2026 (überarbeitet nach M0-Review) · **Status:** **Abgeschlossen und abgenommen** (Abnahme durch den Nutzer am 18.10.2026 nach Prüfung der überarbeiteten Dokumentation). M1a ist geplant und wird erst nach ausdrücklicher Freigabe implementiert · **Bearbeitet auf:** macOS (MacBook), ohne Projekthardware, ohne Ausführung fremden Codes.

## Abgrenzung von M0
| M0 umfasst | M0 umfasst ausdrücklich **nicht** |
|---|---|
| Prüfung der bestehenden Projektdokumentation | Messungen mit den echten OV9732-Kameras |
| Untersuchung relevanter öffentlicher Repositories | Performance-Benchmarks auf dem Dell OptiPlex |
| Vergleich der vorhandenen Erkennungsansätze | Nachweis der tatsächlichen Erkennungsgenauigkeit |
| Bewertung von Kalibrierung und Multi-Kamera-Fusion | produktive Integration fremder Erkennungskomponenten |
| vorläufige Lizenzbewertung | |
| Empfehlung einer technischen Test-Baseline | |
| Dokumentation von Risiken und offenen Fragen | |
| Vorbereitung der nächsten technischen Experimente | |

Fehlende Messwerte verhindern die Abnahme von M0 **nicht**. Sie bleiben als **offene technische Nachweise** dokumentiert und gehören zu M1b, M2 und M3 (`docs/04-entwicklungsplan.md`):
- Kameraparameter, FPS und USB-Stabilität,
- CPU-/Inferenzlast,
- Kalibrier- und Erkennungsgenauigkeit,
- Eignung der Fusionsverfahren.

## Präzisierungen während M0
- **ADR-0001 (verbindlich):** Kompakte lokale ML-Modelle (YOLO, ONNX Runtime, OpenVINO) sind zulässig, solange sie auf der vorhandenen CPU ausreichend effizient laufen und keine GPU, TPU oder Cloud voraussetzen → [`../adr/ADR-0001-erkennungsverfahren-ml-zulaessig.md`](../adr/ADR-0001-erkennungsverfahren-ml-zulaessig.md). Klassische, ML- und Hybridverfahren werden gleichberechtigt bewertet.
- **M0-Review (18.10.2026):**
  - Entscheidungen D-1 bis D-6 (unten),
  - Pflichtenheft v1.2 (Entwicklungsumgebung, F-07/F-08, offene Teamregeln),
  - neu nummerierter Entwicklungsplan,
  - Fusions-Achsenschnitt als experimentelle Hypothese gekennzeichnet,
  - Lizenzbewertung als vorläufig gekennzeichnet.

## Dokumente dieses Audits
| Datei | Inhalt |
|---|---|
| [`01-dokumentenpruefung.md`](01-dokumentenpruefung.md) | Widersprüche, Unklarheiten, ungeprüfte Annahmen, MVP-Trennung, früh festgelegte Entscheidungen (mit Bearbeitungsstand) |
| [`02-repository-befunde.md`](02-repository-befunde.md) | Befunde je Repository (A–G) mit Belegkennzeichnung und Quellcodelinks |
| [`audit-matrix.md`](audit-matrix.md) | Vergleichstabelle und qualitative Bewertungsmatrix (0–5) |
| [`03-algorithmen-kalibrierung-fusion.md`](03-algorithmen-kalibrierung-fusion.md) | Erkenntnisse zu Erkennung, Kalibrierung und Fusion inkl. kritischer Prüfung der Achsenschnitt-Hypothese |
| [`04-lizenzbewertung.md`](04-lizenzbewertung.md) | **Vorläufige** Lizenzeinschätzung, getrennt nach Code, Bibliotheken, YOLO-/OpenVINO-Komponenten, Gewichten, Trainingsdaten und Nutzungsszenarien |
| [`05-empfehlung-und-testplan.md`](05-empfehlung-und-testplan.md) | Test-Baseline, Experimente, Kameratestplan, Kennzahlen, Datensatz |
| [`06-m1a-aufnahme-replay-plan.md`](06-m1a-aufnahme-replay-plan.md) | Minimaler Implementierungsplan für M1a (noch nicht umgesetzt) |
| [`../adr/ADR-0002-vision-baseline-vorschlag.md`](../adr/ADR-0002-vision-baseline-vorschlag.md) | ThrowVision als Test-Baseline angenommen; Integrationsentscheidung offen |

Risiken und offene Fragen sind zusätzlich in [`../06-entscheidungen-und-risiken.md`](../06-entscheidungen-und-risiken.md) eingetragen (R-12 bis R-22, O-13 bis O-20).

## Kurzfazit
1. **Kein Projekt ist als fertige Gesamtlösung übernehmbar; ThrowVision kommt unserem Ziel in der qualitativen Audit-Bewertung am nächsten** (31/50 Punkte – qualitative Einschätzung aus Code- und Dokumentationsanalyse, **kein gemessener Qualitätsnachweis**).
   - Stärken: drei USB-Kameras, Windows-Kamerabackends, hybride Pipeline (klassisch + YOLO11-Pose über OpenVINO auf der CPU), Linsen- und Board-Kalibrierung mit Automatikhilfen, Multi-Kamera-Konsens, Anwendungscode unter MIT.
   - Schwächen: monolithischer Server (≈ 5.000 Zeilen), keine Vision-Regressionstests, kein Replay, Ein-Personen-Projekt, Modellgewichte mit AGPL-Vermerk (Lizenzstatus ungeklärt), Trainingsdaten nicht veröffentlicht.
2. **Bewährte Prinzipien sind über die Projekte hinweg konvergent:** Referenzbild-Differenz nach Stabilitätsphase → Dart-Kontur → Spitze (Linienfit oder Keypoint-Modell) → Homographie je Kamera auf die Boardebene (mm) → Polarkoordinaten-Scoring mit Normmaßen.
3. **Multi-Kamera-Fusion und Unsicherheit sind überall der schwächste Teil.** Mehrere Projekte liefern im Zweifel trotzdem ein Ergebnis. Das widerspricht F-06/F-08 und muss bei uns explizit gelöst werden. Das Verfahren ist offen (O-19); die Achsenschnitt-Idee ist nur eine experimentelle Hypothese.

## Entscheidungen D-1 bis D-6 (M0-Review, 18.10.2026)
| ID | Entscheidung | Dokumentiert in |
|---|---|---|
| D-1 | ThrowVision ist als bevorzugter technischer **Testkandidat** freigegeben – **nicht** als endgültige Implementierungsbasis. Integration oder Wiederverwendung wird erst nach praktischen Tests und Messungen entschieden (M3). | ADR-0002, `05-empfehlung-und-testplan.md` |
| D-2 | Isolierte Ausführung von ThrowVision und Installation der dafür nötigen Abhängigkeiten sind für spätere Tests (M2, vorzugsweise Dell/Windows 11) grundsätzlich freigegeben – **kein** Auftrag zur sofortigen Installation. Bedingungen: festgehaltener Commit, separate Testumgebung, nichts in die produktive Projektumgebung, kein Fremdcode und keine Gewichte ins Repository, Abhängigkeiten/Lizenzen/Installationsschritte dokumentieren, Fremdsoftwaretests getrennt von eigener Entwicklung, Nutzungs- und Lizenzbedingungen beachten. | ADR-0002, `CLAUDE.md` |
| D-3 | Lizenzstrategie des eigenen Projekts wird vorerst **nicht** festgelegt; Open-Source-Veröffentlichung bleibt möglich. Lizenzbewertung ist vorläufig; vor Integration oder Weiterverbreitung erneut prüfen. | `04-lizenzbewertung.md`, O-13 |
| D-4 | `https://github.com/tetrahOh/dartboard-system` wurde am **18.10.2026** nicht öffentlich gefunden (HTTP 404, GitHub-API „Not Found“). Status: **derzeit nicht verfügbar**; keine alternative URL verifiziert und keine erfunden. Die Untersuchung wird dadurch nicht blockiert. | `02-repository-befunde.md` §5, O-14 |
| D-5 | Entwicklungsumgebung korrigiert: aktuell macOS (MacBook), später zusätzlich Windows-11-Haupt-PC, Wechsel über Git; Zielsystem Dell/Windows 11 Pro; OV9732-Tests am Zielsystem; macOS-Erfolge sind kein Windows-Nachweis; keine fest codierten OS-Pfade. | Pflichtenheft v1.2 §2, `CLAUDE.md`, `04-entwicklungsplan.md` |
| D-6 | Kleines Aufnahme- und Wiedergabe-Werkzeug freigegeben; vorher Prüfung bestehender Lösungen und minimaler Plan; **Implementierung erst nach separater Freigabe**. | `06-m1a-aufnahme-replay-plan.md` |

## Abnahmekriterien für M0 (Abnahme erteilt am 18.10.2026)
1. Alle sechs vorgegebenen Repositories sind behandelt (fünf per Quellcode analysiert, eines mit Prüfdatum als nicht verfügbar dokumentiert); Zusatzprojekte sind gesichtet.
2. Jede Aussage ist als [Code], [Doku], [Annahme] oder [Offen] gekennzeichnet; Quellen verweisen auf festgehaltene Commits.
3. Vergleichstabelle und Bewertungsmatrix liegen vor; die Punktzahlen sind als qualitative Bewertung gekennzeichnet.
4. Erkenntnisse zu Erkennung, Kalibrierung und Fusion sind dokumentiert; ungeprüfte Ideen sind als Hypothese gekennzeichnet.
5. Vorläufige Lizenzbewertung trennt Code, Bibliotheken, ML-Komponenten, Gewichte, Trainingsdaten und Nutzungsszenarien.
6. Eine Test-Baseline ist empfohlen und vom Nutzer angenommen (D-1); ADR-0002 spiegelt den Status.
7. Entscheidungen D-1 bis D-6 sind konsistent in allen betroffenen Dokumenten nachgeführt.
8. Risiken, offene Fragen und offene technische Nachweise sind im Register geführt.
9. Plan für den nächsten Meilenstein (M1a) liegt vor, ohne Implementierung.
10. Die Projektdokumente (`CLAUDE.md`, Pflichtenheft, Architektur, Entwicklungsplan, Testkonzept, ADRs, Planung) sind widerspruchsfrei bezüglich Meilensteinfolge, Entwicklungsumgebung, ML-Zulässigkeit und Buchungspolitik.
11. Kein Fremdcode, keine Gewichte und keine Daten im Repository; keine Commits durch Claude Code. Der Commit erfolgt durch den Nutzer nach Prüfung.

## Reproduzierbarkeit des Audits
Fremde Repositories wurden **nur lesend** in ein temporäres Verzeichnis außerhalb des Projekts geklont (`git clone --filter=blob:limit=...`, Hooks deaktiviert). Es wurde kein fremder Code ausgeführt, nichts installiert und nichts in dieses Repository kopiert. Lizenzangaben von Abhängigkeiten stammen aus der PyPI-JSON-API (Abruf 18.10.2026).

Gepinnte Commits (Grundlage aller Aussagen):

| Repository | Commit | Letzter Commit |
|---|---|---|
| kashiwagiren/ThrowVision | `02ec1c658b5f0456a75e8e63c0e3b838ad9e8b28` | 2026-04-21 |
| raphael-mendes-dev/AIDarts | `9dad0d9136e340055069aab400fcd50f9f1836a4` | 2026-04-02 |
| OpenDartboard/OpenDartboard | `c919ef85998f77789ee99b0a57253d6dbd82b4bb` | 2025-07-31 |
| hanneshoettinger/opencv-steel-darts | `f079e7dc5677178b886f425aad8dc557f2563196` | 2019-05-08 |
| lksmlr/autodarts | `6e2be885994fe92da84001f606cb48ac0df1e263` | 2026-05-07 |
| tetrahOh/dartboard-system | – (derzeit nicht verfügbar, geprüft 18.10.2026: HTTP 404) | – |
| gibson2142/FreeDart (Zusatz) | `2e5566f9999413857a96a1ee1db2af40680c7b2d` | 2026-04-22 |
| LarsG21/Darts_Project (Zusatz) | `6c29dd1344dc4c0fec48232f735aeab6e8c17c4d` | 2024-12-26 |
| MattR2718/Automatic-Darts-Scoring (Zusatz) | `d996e85d49916ef24a9eaa8ea2552a99ee24794a` | 2024-10-27 |
| vassdoki/opencv-darts (Zusatz) | `d056936f03804e994a92ec3eace7ee722a7d68ce` | 2019-02-28 |
| JoeT234/dart-scorer (Zusatz) | `49b34a40d34c23b2cb3e853dfd629c3ee5ec5168` | 2026-03-18 |
| wmcnally/deep-darts (Zusatz, ML) | `d064a823f04476b13b036511bbf21be2d541ec68` | 2021-06-14 |
| bnww/dart-sense (Zusatz, ML) | `6cbcb9192c30157415a8ef8658ece17cda044a85` | 2026-06-06 |

Zum erneuten Prüfen ein beliebiges Analyseverzeichnis **außerhalb** des Projektordners wählen (Pfad frei wählbar):
```bash
git -c core.hooksPath=/dev/null clone https://github.com/kashiwagiren/ThrowVision.git
git -C ThrowVision checkout 02ec1c658b5f0456a75e8e63c0e3b838ad9e8b28
```
Unter Windows (PowerShell) analog; statt `/dev/null` `NUL` verwenden.

## Arbeitsstand und Fortsetzung auf einem anderen Rechner
- **Code:** Es existiert noch kein Anwendungscode; geändert bzw. neu sind ausschließlich Markdown-Dokumente. **Es wurde kein Commit erstellt** – der Nutzer prüft und committet.
- **Fortsetzung (macOS oder Windows):** Repository klonen bzw. pullen, dann `CLAUDE.md` → `README.md` → dieses Dokument lesen.
  - Nächster Schritt ist M1a – **nur nach ausdrücklicher Freigabe**.
  - M1b und M2 erfordern den Dell mit den drei OV9732.
- **Empfehlung vor dem ersten Code (nicht umgesetzt, Repo-Konfiguration):** eine `.gitattributes` mit einheitlicher Zeilenendebehandlung anlegen, damit der Wechsel zwischen macOS und Windows keine Diff-Rauschen erzeugt.
- **Daten:** Kamerabilder, Aufnahmen, Fremd-Repositories und Modellgewichte gehören nicht in Git (`.gitignore` deckt `data/`, `recordings/`, `captures/` ab). Die OpenDartboard-Mockvideos (GPL-3.0, je ≈ 45 MB) dürfen höchstens lokal als Testmaterial dienen.
