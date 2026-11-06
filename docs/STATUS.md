# Status

**Stand:** 06.11.2026, Branch `feature/mvp-auto-x01`. Die reale Repository- und Testlage hat Vorrang vor diesem Text.

## Umgebung (AKTUELLE_HARDWARE)
Dell OptiPlex 3090, i3-10100, 16 GB, UHD 630, Windows 11 Pro 26200, Python 3.13.16, Node 24.22.1, Codex CLI 0.166.0 (ausführbar geprüft).
Das Repo entspricht exakt dem Snapshot vom 25.10.2026 (`diff -rq` leer); `main` = `7b922d9`.

## Ergebnisse
| Prüfung | Status | Ergebnis |
|---|---|---|
| `vision`-Suite | AKTUELLE_HARDWARE, Commit `01a4cfb` | 288 passed (vorher 2 failed, Ursache: geerbtes Strg+C-Attribut, E-05) |
| 3 Kameras parallel, 8 s, DSHOW, MJPG 1280×720 | AKTUELLE_HARDWARE | 29,83 / 29,51 / 28,98 fps, 0 Fehler, 0 Wiederholbilder |
| Identität per SIFT gegen Referenzbild | AKTUELLE_HARDWARE, 1 Einzelbild je Kamera | DSHOW 0 = S16 (594 Inlier), 1 = S20 (587), 2 = S15 (631); Fremdpaare ≤ 69 |
| Abweichung gegen Kalibrierung vom 24.10. | AKTUELLE_HARDWARE | maximal 3,4 / 3,4 / 5,3 px an den Kalibrierpunkten |
| dartscore-Upstream-Tests | NOT_RUN | Ausführung externen Codes blockiert |
| dartscore 501-Spiel, 45 Darts | HISTORISCH_BERICHTET | keine Soll-Liste, keine Trefferquote |
| 51 Kern-Akzeptanzfälle | NOT_RUN | siehe `TASKS.md` |
| 3 Kameras, Lichtring an, `dataset check` | AKTUELLE_HARDWARE, 06.11.2026 | je 29,7 FPS, MJPG, 1280×720, 0 Wiederholbilder, Identität per Bildinhalt; S16 0, S20 1, S15 2 |
| Kalibrierung `2026-11-06_abend` | AKTUELLE_HARDWARE | ANGENOMMEN, CV-RMS 0,69 / 0,70 / 0,78 mm, vorläufig abgenommen, nicht produktiv |
| Datensatz hand_platziert | AKTUELLE_HARDWARE | 85 Platzierungen, `verify` OK, Bericht `docs/m3/PK-11-abschlussbericht-2026-11-06.md`; Erkennung darauf NOT_RUN |

Die Zuordnung DSHOW ↔ Kamera hat sich gegenüber dem 24.10. erneut geändert (damals 0 = S15, 2 = S16).

## Stand je Ebene
| Ebene | Inhalt |
|---|---|
| Historisch | M0, M1a abgenommen; M1b offen |
| Implementiert | X01-Kern, Persistenz, Server, TV-UI, Kamerabetrieb, Kalibrierung, Erkennung; einzeln, noch **nicht** zur Live-Strecke verbunden |
| Getestet | SIMULIERT und REPLAY; 06.11.2026, Dell: Commit `c178078`: `vision` 1442 grün mit Echtdaten, `app` 843 grün, Node UI 18 grün, Node Aufnahme 78 grün |
| Unabhängig geprüft | PK-01 bis PK-07, PK-10b, PK-11 mit Codex-FREIGABE, teils mit dokumentierten Grenzen (`docs/reviews/`) |
| Nutzerabnahme | ADR-0005 bestätigt; MVP offen |
| Nicht nachgewiesen | automatisches Spiel am Board, Trefferquote, Latenz live, Wurfdaten; PK-08, PK-09 offen |
