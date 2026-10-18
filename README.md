# Local Darts – Projektdokumentation

Stand: 18.10.2026 · Status: Planung abgeschlossen, Implementierung nicht begonnen.

## Ziel
Eigenständiges, lokal/offline nutzbares Steel-Darts-Autoscoring-System mit drei OV9732-USB-Kameras, klassischer Bildverarbeitung und möglichst geringer Bedienlast. **Zuerst bestehende öffentliche Implementierungen prüfen, dann Vision-Baseline auf echter Hardware nachweisen; keine unnötige Neuentwicklung.**

## Einstieg für Claude Code
1. `CLAUDE.md` lesen.
2. `docs/01-pflichtenheft.md` und `docs/02-architektur.md` lesen.
3. **Nur Meilenstein M0** aus `docs/04-entwicklungsplan.md` beginnen; keine vollständige Anwendung vor der Repository-Evaluation bauen.
4. Offene Punkte und Risiken in `docs/06-entscheidungen-und-risiken.md` dokumentieren.
5. Nach M0 eine nachvollziehbare Empfehlung vorlegen und die Freigabe für die gewählte Vision-Baseline einholen.

## Dokumente
- `docs/01-pflichtenheft.md` – Anforderungen und Akzeptanzkriterien
- `docs/02-architektur.md` – Komponenten, Datenmodell und Schnittstellen
- `docs/03-repository-audit.md` – Prüfraster und Kandidaten
- `docs/04-entwicklungsplan.md` – Meilensteine und Gates
- `docs/05-testkonzept.md` – reproduzierbare Qualitätssicherung
- `docs/06-entscheidungen-und-risiken.md` – Architekturentscheidungen, Risiken und offene Fragen
- `planning/erweiterungsregister.md` – Roadmap und Architekturfolgen
- `planning/abnahmecheckliste.md` – prüfbare MVP-Abnahme

**Hinweis:** Aussagen über Fremd-Repositories, Lizenzen und Hardwarefähigkeiten sind Prüfaufträge, keine bereits verifizierten Ergebnisse.
