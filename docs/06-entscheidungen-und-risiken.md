# Entscheidungen, Risiken und offene Punkte

## Festgelegte Entscheidungen
- Eigene App, offline/lokal, mögliche spätere Open-Source-Veröffentlichung.
- Klassische Bildverarbeitung; bewährte GitHub-Projekte als Baseline; keine unnötige Neuentwicklung.
- Drei OV9732-Kameras, Multi-Kamera-Fusion, möglichst automatische Kalibrierung mit optionalen Fixpunkten.
- Automatische Buchung; einfache manuelle Korrektur jedes Darts im aktuellen Turn; Usability sehr hoch priorisiert.
- 501-MVP, alle Straight/Double/Master In-/Out-Kombinationen, Solo bis 4 Spieler, Teams, Profile, Basisstatistik, Checkout-Hilfe, Legs/Sets.
- Responsive dunkel-minimalistische Weboberfläche; TV/PC und Mobilgeräte gleichberechtigt.
- Autostart, lokale SSH/RDP-Wartung, Recovery, manuell freigegebene Updates mit Rollback.
- Bevorzugter Stack Python/OpenCV + Node/TS + React + SQLite; getrennte Dienste, Git-Monorepo.
- Vision-first, reproduzierbare Tests, kleine Meilensteine, Claude Code mit kontrollierter Autonomie.

## Offene Entscheidungen vor/bei Umsetzung
| ID | Frage | Zeitpunkt |
|---|---|---|
| O-01 | Welche öffentliche Vision-Baseline ist technisch und lizenzrechtlich geeignet? | M0 |
| O-02 | Unterstützt USB-Hub samt aktiver Verlängerung 3×720p/30fps stabil? | M1 |
| O-03 | Sind Kameraidentitäten stabil, und ist Zahlenring-Erkennung für Zuordnung robust? | M1–M2 |
| O-04 | Welche realistischen Genauigkeits-/Latenzschwellen gelten? | Nach M3/M4 |
| O-05 | Was gilt bei Nicht-Treffer/Bounce-out, Dart fällt heraus, Grenztreffer und uneindeutigen Frames? | M3–M5 |
| O-06 | Exakte Master-In/Out-Bull-Regeln und Checkout-Tabellen? | M5 |
| O-07 | Teamformat, Zugreihenfolge, gemeinsame Punkte und Statistikregeln? | Vor Teamimplementierung M5 |
| O-08 | Definition von „Best of X Sets“ und Legs pro Set; sinnvolle Standardwerte? | M5 |
| O-09 | Einzelspieler-Leg-Abschluss, Pause, Abbruch und Wiederaufnahme? | M5 |
| O-10 | Authentisierung und Berechtigungen für lokale Steuerung/Admin-API? | M6–M7 |
| O-11 | Exakte Regeln für automatische Turn-Wechsel bei unsicherem Board-Leer-Zustand? | M4/M6 |
| O-12 | Ghost-Gegner: Wurf-/Turn-Timing, Auswahl „beste X“, vorzeitiger Checkout? | P1 |

## Risiken und Gegenmaßnahmen
| Risiko | Gegenmaßnahme |
|---|---|
| R-01 USB-Strom/Bandbreite/Frame-Drops | Paralleler Lasttest; ggf. aktiver Hub, Ports/Topologie ändern |
| R-02 Kalibrierung nicht vollautomatisch möglich | Fixpunkte und geführte Korrektur vorsehen; Erfolg messen |
| R-03 Verdeckte Dartspitzen | Mehrkamera-Fusion, Unsicherheitsstatus, Korrektur statt Raten |
| R-04 Bestehende Repos ungeeignet/unvollständig | Vergleich mehrerer Kandidaten; modulare Ersatzstrategie |
| R-05 Lizenzkonflikt bei späterem Open Source | Audit vor Codeübernahme, Herkunfts-/NOTICE-Dokumentation |
| R-06 UI wird vor Vision zu groß | Vision-Meilensteine als Gates; minimaler UI-Scope bis M6 |
| R-07 Korrektur beschädigt Spielstand | Eventlog, deterministischer Replay, Revisionstests |
| R-08 Ausfall während steckender Darts | Recovery-Pending und explizite Boardzustandsprüfung |
| R-09 TV-Hochformat/Teilfenster unleserlich | Responsive E2E-Tests, Containergrößen, klare Typografieskala |
| R-10 Dell-Wärme/Windows-Updates/Autostart | Temperatur-/Lasttest, Updatefenster, Dienstüberwachung |
| R-11 Offene LAN-API wird missbraucht | Authentisierung, LAN-Firewall, getrennte Adminrechte |

## Entscheidungsvorlage für Claude Code
Für wesentliche Abweichungen: Ausgangsproblem, Alternativen, Auswirkungen auf Lizenz/Leistung/Wartbarkeit/Usability, Testnachweise, klare Empfehlung, benötigte Nutzerfreigabe. Entscheidung als ADR in `docs/adr/` ablegen.
