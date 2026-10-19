# Local Darts – Projektdokumentation

Stand: 18.10.2026 · Status: M0 (Repository-Audit) abgeschlossen und am 18.10.2026 abgenommen; M1a in Arbeit – Schritt 1 (Aufnahmeformat, synthetische Quelle, Recorder, Replay) freigegeben, Schritt 2 (Live-Kameraquelle, Kommandozeile, PNG-Messung) umgesetzt und zur Prüfung; M1a nicht abgenommen. Entwicklung wechselt vom MacBook auf den Windows-Haupt-PC, siehe `docs/m1a/README.md` §12 und `docs/m1a/windows-handover.md`. Python-Basis seit 19.10.2026: 3.13 (ADR-0004; bisher nur auf dem Haupt-PC getestet).

## Ziel
Eigenständiges, lokal/offline nutzbares Steel-Darts-Autoscoring-System mit drei OV9732-USB-Kameras, lokal auf der CPU laufender Treffererkennung (klassisch, kompaktes ML oder hybrid; präzisiert 18.10.2026, siehe `docs/adr/ADR-0001-erkennungsverfahren-ml-zulaessig.md`) und möglichst geringer Bedienlast. **Zuerst bestehende öffentliche Implementierungen prüfen, dann Vision-Baseline auf echter Hardware nachweisen; keine unnötige Neuentwicklung.**

## Einstieg für Claude Code
1. `CLAUDE.md` lesen.
2. `docs/01-pflichtenheft.md` und `docs/02-architektur.md` lesen.
3. `docs/m0/README.md` lesen: Ergebnis von M0, Entscheidungen D-1 bis D-6, offene Nachweise.
4. Aktueller Meilenstein laut `docs/04-entwicklungsplan.md` ist **M1a** (Aufnahme-/Replay-Grundlage); Stand in `docs/m1a/README.md`. Jeder weitere Schritt **nur nach ausdrücklicher Freigabe** durch den Nutzer; keine vollständige Anwendung vor Abschluss der Vision-Meilensteine bauen.
5. Offene Punkte und Risiken in `docs/06-entscheidungen-und-risiken.md` pflegen.

**Umgebungen (drei getrennte Rechner, `docs/07-umgebungen.md`):** MacBook (bisherige Entwicklung), Windows-11-Haupt-PC (Entwicklung und Windows-Tests ab der Übergabe; **nicht** der Dell), Dell OptiPlex 3090 mit Windows 11 Pro (Zielsystem, verbindliche Hardware- und Performancetests). Austausch über Git. macOS-Tests gelten nicht als Windows-Nachweis, Haupt-PC-Messwerte nicht als Dell-Nachweis.

## Dokumente
- `docs/01-pflichtenheft.md` – Anforderungen und Akzeptanzkriterien
- `docs/02-architektur.md` – Komponenten, Datenmodell und Schnittstellen
- `docs/03-repository-audit.md` – Prüfraster und Kandidaten
- `docs/04-entwicklungsplan.md` – Meilensteine und Gates
- `docs/05-testkonzept.md` – reproduzierbare Qualitätssicherung
- `docs/06-entscheidungen-und-risiken.md` – Architekturentscheidungen, Risiken und offene Fragen
- `docs/07-umgebungen.md` – MacBook, Windows-Haupt-PC und Dell: Rollen und Gültigkeit von Testergebnissen
- `planning/erweiterungsregister.md` – Roadmap und Architekturfolgen
- `planning/abnahmecheckliste.md` – prüfbare MVP-Abnahme
- `docs/adr/` – Architekturentscheidungen (ADR-0001 Präzisierung Erkennungsverfahren; ADR-0002 ThrowVision als Test-Baseline, Integrationsentscheidung offen; ADR-0003 Python 3.11 und Abhängigkeitsverwaltung, Python-Version abgelöst durch ADR-0004 Python-3.13-Migration)
- `docs/m0/` – Ergebnisse des M0-Audits (Einstieg: `docs/m0/README.md`)
- `docs/m1a/` – Arbeitsstand M1a (Aufnahme/Replay): Tests, Grenzen, nächste Schritte; `docs/m1a/windows-handover.md` – Einrichtung auf dem Windows-Haupt-PC
- `docs/formats/recording-v1.md` – Aufnahmeformat v1

## Code
- `vision/` – Python-Vision-Werkzeuge (derzeit Aufnahme/Replay, Live-Kameraquelle, Kommandozeile `python -m localdarts_vision`); Installation, Bedienung und Tests in `vision/README.md`

**Hinweis:** Aussagen über Fremd-Repositories, Lizenzen und Hardwarefähigkeiten sind Prüfaufträge, keine bereits verifizierten Ergebnisse.
