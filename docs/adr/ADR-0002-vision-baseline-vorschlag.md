# ADR-0002: Vision-Test-Baseline nach M0

- **Status:** **ThrowVision als bevorzugte Test-Baseline angenommen; endgültige Integrationsentscheidung offen.**
- **Datum:** 18.10.2026 (Vorschlag); angenommen im M0-Review am 18.10.2026 (Entscheidungen D-1, D-2)
- **Grundlage:** M0-Audit (`docs/m0/`), ADR-0001
- **Hinweis zum Dateinamen:** Der Dateiname enthält historisch „vorschlag“; maßgeblich ist der Status oben.

## Kontext
M0 hat sechs vorgegebene Repositories (davon eines nicht verfügbar) und sieben zusätzliche öffentliche Projekte anhand von Quellcode und Dokumentation untersucht. Kein Projekt ist ungeprüft als Produktkern übernehmbar; Messwerte zu Genauigkeit und Zuverlässigkeit existieren für keines. ThrowVision (Anwendungscode unter MIT) bietet als einziges die Kombination aus 3 parallelen USB-Kameras, Windows-Ausrichtung, hybrider Erkennung mit CPU-Inferenz (OpenVINO) und umfangreicher Kalibrierung.

Die Audit-Bewertung von **31/50 Punkten ist eine qualitative Einschätzung** aus Code- und Dokumentationsanalyse, **kein gemessener Qualitätsnachweis**.

## Entscheidung
1. **D-1:** ThrowVision, Commit `02ec1c658b5f0456a75e8e63c0e3b838ad9e8b28`, ist der bevorzugte technische **Testkandidat** für die Vision. Damit ist ThrowVision **nicht** als endgültige Implementierungsbasis ausgewählt.
2. Ob und welche Komponenten integriert oder wiederverwendet werden, wird erst nach praktischen Tests und Messungen entschieden (Meilenstein M3, eigener ADR).
3. **D-2:** Die isolierte Ausführung von ThrowVision und die Installation der dafür nötigen Abhängigkeiten sind für spätere technische Tests (Meilenstein M2, vorzugsweise auf dem Dell unter Windows 11) **grundsätzlich freigegeben**. Dies ist eine Projektentscheidung, **kein Auftrag zur sofortigen Installation oder Ausführung**.
4. Für Vergleiche auf identischen Daten wird zuvor eine minimale eigene Aufnahme-/Replay-Grundlage erstellt (M1a, Freigabe D-6; Plan in `docs/m0/06-m1a-aufnahme-replay-plan.md`).

### Bedingungen für Fremdsoftwaretests (D-2)
- Ausschließlich ein dokumentierter, festgehaltener Commit.
- Separate Testumgebung (eigener Ordner außerhalb des Projekt-Repositorys, eigene virtuelle Python-Umgebung); keine Installation von Fremdkomponenten in die produktive Projektumgebung.
- Kein Fremdcode und keine Modellgewichte ins eigene Repository.
- Abhängigkeiten mit Versionen und Lizenzen dokumentieren; Installationsschritte reproduzierbar festhalten.
- Fremdsoftwaretests klar von eigener Entwicklung trennen (eigene Messprotokolle, eigene Ablage).
- Nutzungs- und Lizenzbedingungen der jeweiligen Komponenten beachten (vorläufige Bewertung: `docs/m0/04-lizenzbewertung.md`).

## Alternativen
- OpenDartboard portieren – nicht empfohlen (GPL-3.0, Linux-gebunden, Erkennung unfertig, seit 07/2025 inaktiv).
- Sofortige vollständige Eigenentwicklung ohne Baseline-Messung – nicht empfohlen (widerspricht „keine unnötige Neuentwicklung“, verschenkt einen Vergleichsmaßstab).
- Reine ML-Lösung (Multi-View-Netz wie AIDarts) – derzeit nicht möglich (kein verfügbares Modell, eigener großer Datensatz nötig).

## Konsequenzen
- Reihenfolge laut `docs/04-entwicklungsplan.md`: M1a → M1b → M2 (ThrowVision-Test) → M3 (Integrationsentscheidung) → Integration ab M4.
- Fusion mit explizitem Unsicherheitsmaß, Buchungspolitik und Board-Leer-Logik werden unabhängig vom M3-Ergebnis testbar gestaltet; das Fusionsverfahren selbst ist offen (O-19).
- Lizenz- und Herkunftsnachweise werden ab der ersten tatsächlichen Übernahme in einer `THIRD_PARTY_NOTICES.md` geführt; vor Übernahme oder Weitergabe wird die Lizenzlage erneut geprüft (D-3, O-13).
