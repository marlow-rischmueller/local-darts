# Local Darts – Projektdokumentation

Stand: 18.10.2026 · Status: M0 (Repository-Audit) abgeschlossen und am 18.10.2026 abgenommen; M1a in Arbeit – Schritt 1 (Aufnahmeformat, synthetische Quelle, Recorder, Replay) freigegeben, Schritt 2 (Live-Kameraquelle, Kommandozeile, PNG-Messung) umgesetzt und zur Prüfung, siehe `docs/m1a/README.md`.

## Ziel
Eigenständiges, lokal/offline nutzbares Steel-Darts-Autoscoring-System mit drei OV9732-USB-Kameras, lokal auf der CPU laufender Treffererkennung (klassisch, kompaktes ML oder hybrid; präzisiert 18.10.2026, siehe `docs/adr/ADR-0001-erkennungsverfahren-ml-zulaessig.md`) und möglichst geringer Bedienlast. **Zuerst bestehende öffentliche Implementierungen prüfen, dann Vision-Baseline auf echter Hardware nachweisen; keine unnötige Neuentwicklung.**

## Einstieg für Claude Code
1. `CLAUDE.md` lesen.
2. `docs/01-pflichtenheft.md` und `docs/02-architektur.md` lesen.
3. `docs/m0/README.md` lesen: Ergebnis von M0, Entscheidungen D-1 bis D-6, offene Nachweise.
4. Aktueller Meilenstein laut `docs/04-entwicklungsplan.md` ist **M1a** (Aufnahme-/Replay-Grundlage); Stand in `docs/m1a/README.md`. Jeder weitere Schritt **nur nach ausdrücklicher Freigabe** durch den Nutzer; keine vollständige Anwendung vor Abschluss der Vision-Meilensteine bauen.
5. Offene Punkte und Risiken in `docs/06-entscheidungen-und-risiken.md` pflegen.

**Entwicklungsumgebung:** aktuell macOS, später zusätzlich Windows 11; Austausch über Git. Zielsystem ist der Dell OptiPlex mit Windows 11 Pro; macOS-Tests gelten nicht als Windows-Nachweis.

## Dokumente
- `docs/01-pflichtenheft.md` – Anforderungen und Akzeptanzkriterien
- `docs/02-architektur.md` – Komponenten, Datenmodell und Schnittstellen
- `docs/03-repository-audit.md` – Prüfraster und Kandidaten
- `docs/04-entwicklungsplan.md` – Meilensteine und Gates
- `docs/05-testkonzept.md` – reproduzierbare Qualitätssicherung
- `docs/06-entscheidungen-und-risiken.md` – Architekturentscheidungen, Risiken und offene Fragen
- `planning/erweiterungsregister.md` – Roadmap und Architekturfolgen
- `planning/abnahmecheckliste.md` – prüfbare MVP-Abnahme
- `docs/adr/` – Architekturentscheidungen (ADR-0001 Präzisierung Erkennungsverfahren; ADR-0002 ThrowVision als Test-Baseline, Integrationsentscheidung offen; ADR-0003 Python 3.11 und Abhängigkeitsverwaltung)
- `docs/m0/` – Ergebnisse des M0-Audits (Einstieg: `docs/m0/README.md`)
- `docs/m1a/` – Arbeitsstand M1a (Aufnahme/Replay): Tests, Grenzen, nächste Schritte
- `docs/formats/recording-v1.md` – Aufnahmeformat v1

## Code
- `vision/` – Python-Vision-Werkzeuge (derzeit Aufnahme/Replay, Live-Kameraquelle, Kommandozeile `python -m localdarts_vision`); Installation, Bedienung und Tests in `vision/README.md`

**Hinweis:** Aussagen über Fremd-Repositories, Lizenzen und Hardwarefähigkeiten sind Prüfaufträge, keine bereits verifizierten Ergebnisse.
