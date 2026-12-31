# Bereinigungsprotokoll

Nachweis aller Entfernungen im Rahmen von E-66. Je Eintrag: was, warum, wie geprüft, wo erhalten.

## 22.11.2026 – Git-Struktur (Manager)
**Prüfung vorab:** Für jeden Branch `git merge-base --is-ancestor <branch> feature/mvp-auto-x01`; für jeden Worktree
`git status --porcelain` (alle 0 Änderungen) und ignorierte Inhalte außer venv/Caches. Branch-Spitzen vor der Bereinigung:
`.local/archiv/branches-vor-bereinigung-2026-11-22.txt`. Sicherungstags unverändert.

- **30 Branches gelöscht** mit `git branch -d` (nicht erzwungen; Git lehnt nicht enthaltene Branches ab): alle
  vollständig in `feature/mvp-auto-x01` enthalten (live501-ui/-worker, pk-03, pk-04, pk-05, pk-05c, pk-05e, pk-08, pk-09,
  pk-10, pk-11a/b/f, pk-14, pk16-statuszeile, pk16a, pk16b, pk16b-v2, pk16c, pk16h, pk16i1-maske/-axis-test, pk16i2,
  pk16ja, pk16k, pk18b, pk18c, pk18g, pk19a, pk19c). Commits bleiben über den Integrationsbranch erreichbar.
- **Erhalten:** `feature/pk18a-live-sitzung` (geparkt, nicht integriert, Worktree `.local/worktrees/pk18a` bleibt),
  `feature/pk-05d` (negatives Experiment E-24; Löschen ginge nur erzwungen), `main`.
- **32 Worktrees entfernt** (`git worktree remove` ohne `--force`, inkl. Temp-Worktree `pk18a-review5-baseline-729aa58`).
  Vorher: venv-Junctions in pk16k, pk18b, pk18c, pk19a, pk19c mit `rmdir` nur als Verknüpfung gelöst (Ziel-venv geprüft intakt).
  Ignorierte Arbeitsdaten der Worktrees (`.local`, Belege/Proben, 67 PNG-Diagnosebilder aus pk16i1, keine DB, keine
  Rohaufnahmen) **verschoben** nach `.local/archiv/worktree-local/<worktree>/`. Verbliebene Reste (Kopien versionierter
  Dateien, durch die Codex-Sandbox gesperrte `.pytest_cache`) verschoben nach `.local/archiv/worktree-reste/`.

## 22.11.2026 – Einmalige Analysewerkzeuge entfernt (B2.2, Teil 1)
Entfernt (1 135 Zeilen), zuletzt vorhanden in `5cc30e0` (`git show 5cc30e0:vision/tools/<datei>`):
`vision/tools/pk10_analyse.py`, `pk10_diagnostics.py`, `pk10_tables.py` (einmalige Linsenmodell-Analyse PK-10, Ergebnis in
`docs/m3/PK-10-linsenmodell-analyse.md`), `pk11_segment_fixture.py`, `pk11_ui_mock.mjs` (einmalige PK-11-Hilfen).
Prüfung: keine Referenz aus `app/`, `vision/src`, `vision/tests`, `tools/`, `.claude/` (grep auf Datei- und Funktionsnamen);
nur historische Doku verweist darauf. Kein Produkt- oder Testverhalten betroffen.

## 23.11.2026 – Paket-Worktree F3.3
`feature/f33-statistik` (`20a094f`) per `--no-ff` in `84bb004` integriert, danach `git branch -d` und Worktree `.local/worktrees/f33` entfernt (venv-Junctions vorher mit `rmdir` gelöst).

## 23.11.2026 – Paket-Worktree F3.7a
`feature/f37a-autostart` (`8a5b9d1`) per `--no-ff` in `db2a78b` integriert, danach `git branch -d` und Worktree `.local/worktrees/f37a` entfernt (Junction vorher gelöst).

## 23.11.2026 – B2.4 Teil 1 und Paket-Worktrees b24/f38a
- 19 nach Review-Runden benannte Testdateien in verhaltensbezogene Dateien verschoben (`23d1826`); Abbildung alt→neu in
  `.local/b24/mapping.md`. Gleichheitsnachweis: Node-IDs 1843 = 1843, Zahl `def test_` 2157 = 2157, `assert` 6232 = 6232,
  `pytest.raises` 272 = 272, `parametrize` 637 = 637; Fixtures 76 → 75 (doppelte, zeichengleiche `rig`).
- Branches `chore/b24-tests`, `feature/f38a-tastatur` nach Merge mit `git branch -d` gelöscht, Worktrees entfernt.

## 23.11.2026 – B2.4b
- `app/tests/test_confirmation_browser_review{2,3,4,5,5b,6,7}.py` → `test_confirmation_browser.py`,
  `vision/tests/test_calibration_review.py` → `test_calibration_validate.py` (Abbildung `.local/b24b/mapping.md`).
  Nachweis: Node-IDs App 1831 = 1831, Vision 4684 = 4684; `def test_` 2190, `assert` 6354, `raises` 273, `parametrize` 639,
  Fixtures 75 jeweils gleich; Edge 47 = 47. Branch `chore/b24b-browser` mit `git branch -d` gelöscht, Worktree entfernt.

## 23.11.2026 – Paket-Worktree F3.1a
`feature/f31a-nachtrag` (`0755771`) per `--no-ff` in `321fbce` integriert, `git branch -d`, Worktree entfernt.

## 23.11.2026 – Paket-Worktree F3.5a
`feature/f35a-kameras` (`0f77c40`) per `--no-ff` integriert, `git branch -d`, Worktree entfernt.

## 23.11.2026 – Speicherplatz Projektordner (Nutzerauftrag)
Messung `du -sb` (Git Bash), Projektordner gesamt inkl. `.local`/`.git`:
- **Vorher 30,41 GB** (`.local` 30,13 GB; `.git` 23 MB; `vision` 202 MB inkl. venv; `app` 58 MB).
- **Gelöscht:** 501 temporäre Testverzeichnisse der abgeschlossenen PK-19a-Reviewrunden (`.local/pk19a-*/`
  `tmp-*`, `br-test_*`, `r2-test_*`, `edge-profile`, `browser-data*`, Edge-`Importer_0_4*`/`msedge_*`) = **11,79 GB**.
  Inhalt: pytest-Basetemps mit testerzeugten Datenbanken und Edge-Profilen; keine Aufnahmen, keine Ground Truth, keine
  Kalibrierung (geprüft); jederzeit durch erneuten Testlauf erzeugbar. Berichte/Skripte der Runden (Dateien auf oberster
  Ebene) bleiben. Liste: `.local/cleanup-delete-2026-11-23.txt`.
- **Nachher 18,62 GB.**
- Sicherung Z: (`\192.168.178.41\DevShare`) war zum Zeitpunkt nicht verbunden → nicht prüfbar; deshalb nur
  Neuerzeugbares gelöscht.

Nicht gelöscht (Kandidaten, erst nach geprüfter Z:-Sicherung):
| Pfad | Größe | Bewertung |
|---|---|---|
| `.local/pk16j/*-r3..r6-*audit-inputs` | 10,77 GB | Audit-Eingaben überholter Runden PK-16i1 (abgeschlossen); abgeleitet aus Rohaufnahmen per `vision/tools/pk16j_replay.py`, aber mit altem Codestand erzeugt |
| `.local/pk16j/*-r7-*audit-inputs` | 3,57 GB | letzte Runde; behalten als Stand der Abnahme |
| `.local/oss_sandbox/{venv,dartscore_venv,node}` | 0,82 GB | Laufzeitumgebungen Fremdsoftware; Neuaufbau bräuchte Netz → behalten |
| `.local/oss_sandbox/ThrowVision_run` | 0,89 GB | Fremdcode-Arbeitskopie (Vergleichsläufe); unklar → behalten |
| `.local/archiv/worktree-*`, `.local/m1b/snapshots` | 0,80 GB | bewusst archiviert (B0.2) bzw. M1b-Belege → behalten |
Unverzichtbar: `oss_sandbox/dartscore_home/data` (Rohaufnahmen, Kalibrierung, Tests), `start_2026-11-05/leerbilder`,
`kalibrierung`, `quellen_2026-11-03`, `live501`, `worktrees` (aktiv/geparkt).

## 23.11.2026 – Paket-Worktree F3.7c, leere Worktree-Reste
`feature/f37c-diagnose` (`2bdbc27`) per `--no-ff` integriert (`2f06eca`), `git branch -d`, Worktree entfernt. Leere
Verzeichnisreste `.local/worktrees/{bisect-1021e8d,bisect-23d1826,bisect-84bb004,f37a,f37c}` (0 Dateien; venv-Junctions
zuerst mit `rmdir` gelöst, venvs danach geprüft) entfernt.

## 23.11.2026 – Paket-Worktree F3.3b
`feature/f33b-dauer-heatmap` (`895b58c`) per `--no-ff` integriert, `git branch -d`, Worktree entfernt (Junction gelöst).

## 23.11.2026 – Paket-Worktree F3.8b
`feature/f38b-hilfe-anzeige` (`2304965`) per `--no-ff` integriert, `git branch -d`, Worktree entfernt (Junction gelöst).

## 23.11.2026 – Paket-Worktrees F3.3c, F3.8c
`feature/f33c-statistik` (`66ccc5b`) und `feature/f38c-config-api` (`368122f`) per `--no-ff` integriert (`70fdaa2`,
`d340e7c`), `git branch -d`, Worktrees entfernt. venv-Junctions danach einzeln als Junction gelöscht (Ziel `app\.venv`
geprüft intakt), leere Verzeichnisreste entfernt. Hinweis: `cmd rmdir` aus Git-Bash fand den Pfad nicht; künftig
PowerShell `(Get-Item -Force <pfad>).Delete()` nach `LinkType -eq 'Junction'`-Prüfung.

## 23.11.2026 – Prüfung Z:-Sicherung (nur lesend)
`.local/pk16j` gegen `Z:\…\Projekt-Sicherungen\CustomDartSoftware_2026-11-22_181709\.local\pk16j` per SHA256: 12 640 Dateien,
14,44 GB, 0 fehlend, 0 abweichend (`.local/z-verify-2026-11-23/`). Damit wären die Kandidaten r3..r6 (10,77 GB) löschbar;
bleiben vorerst, da C: 75 GB frei hat (kein Nutzen, irreversibel).
- 23.11.2026: Worktree `.local/worktrees/flake-cam` / Branch `fix/flake-camera-layout` (`5f99c3a`) nach Merge entfernt.
- 23.11.2026: Worktrees/Branches `feature/p14-neustart-leer` (`c4d6a64`) und `feature/p12a-leerreferenz` (`3c2af12`) nach
  Merge (`e47b794`, `4f0d67f`) entfernt.
- 27.11.2026: Worktree `.local/worktrees/p12b` / Branch `feature/p12b-objektveto` (`072eb24`) nach Merge (`bb6cbfb`) entfernt (venv-Junctions vorher gelöst).
- 27.11.2026: Worktree `.local/worktrees/p11` / Branch `feature/p11-dauerbetrieb` (`92d9fd1`) nach Merge (`9e177fe`) und grüner Gesamtprüfung entfernt.
- 27.11.2026: Worktrees `p12b2` (Branch `feature/p12b2-veto-live`, `d7ce02f`) und `p12b2fix` (`fix/p12b2-tests`) nach Merge (`e94d116`, `df571ed`) entfernt.
  Restordner `.local/worktrees/p12b2fix` (nicht mehr registriert, enthält Codex-Vergleichsdaten `.local/p12b2fix-baseline-*`) bleibt vorerst liegen.
- 28.11.2026: Worktree `p12c` (Branch `feature/p12c-kamerabilder`, `138eff1`) nach Merge `af29822` entfernt; Restordner `.local/worktrees/p12c` (Codex-Arbeitsdaten `.local/p12c-*`) bleibt vorerst liegen.
- 28.11.2026: Worktree/Branch `a1` (`feature/a1-autofreigabe-messung`, `e592484`) nach Merge `849eabc` entfernt.
- 28.11.2026: Branch `feature/t2-export-entkopplung` (gemergt `4bdefb5`) gelöscht, Worktree `.local/worktrees/t2` abgemeldet; Restordner (Codex-Testdaten unter `.local/`) bleibt bis zur Gesamtprüfung von `.local`.
- 28.11.2026: Branch `feature/hw1-sitzungswerkzeug` (gemergt `11c428f`) gelöscht, Worktree `.local/worktrees/hw1` abgemeldet (Restordner bleibt bis zur Gesamtprüfung `.local`).
- 28.11.2026: Branch `feature/t1-testspeicher` (gemergt `a5e7089`) gelöscht, Worktree `.local/worktrees/t1` abgemeldet (Restordner, Zugriff verweigert, bleibt bis zur Gesamtprüfung `.local`).
- 28.11.2026: Branch `feature/t3-logging` (gemergt `71e4fa4`) gelöscht, Worktree `.local/worktrees/t3` abgemeldet (Restordner, Zugriff verweigert, bleibt).
- 28.11.2026: Branch `feature/t4-replay-duplikate` (gemergt `6d1dbda`) gelöscht, Worktree `.local/worktrees/t4` abgemeldet (Restordner bleibt).
- 28.11.2026: Branch `feature/s1-replay-linear` (gemergt `f9029c1`) gelöscht, Worktree `.local/worktrees/s1` abgemeldet (Restordner bleibt).
- 28.11.2026: Branch `feature/f32a-profile` (gemergt `772d241`) gelöscht, Worktree `.local/worktrees/f32a` abgemeldet (Restordner bleibt).
- 29.11.2026: `feature/l1-ruhe-roi` nach Merge `e6ce256` gelöscht, Worktree `.local/worktrees/l1` abgemeldet (venv-Junctions gelöst, Berichte nach `.local/l1/` kopiert). Restordner bleibt liegen: `app/.pytest_cache` verweigert den Zugriff (Codex-Sandbox-ACL); Löschen nur nach Nutzerfreigabe.
- 29.11.2026: `feature/t5-beenden` nach Merge `244ed2c` gelöscht, Worktree `.local/worktrees/t5` abgemeldet (venv-Junctions gelöst, Berichte nach `.local/t5/` kopiert); Restordner bleibt (gesperrte Testcaches), Löschen durch Nutzer.
- 30.11.2026: `feature/u1-bedienung` nach Merge `4e6227d` gelöscht, Worktree `.local/worktrees/u1` abgemeldet (Junctions gelöst, Berichte nach `.local/u1/`); Restordner bleibt, Löschen durch Nutzer.
- 30.11.2026: `feature/f34-backup` nach Merge `d4f2e52` gelöscht, Worktree `.local/worktrees/f34` abgemeldet (Junctions gelöst, Berichte nach `.local/f34/`); Restordner bleibt, Löschen durch Nutzer.
- 30.11.2026: `feature/f39-bots` (Merge `8600059`) und `feature/f36a-kalibrierung` (Merge `fc8965f`) gelöscht, Worktrees abgemeldet (Junctions gelöst, Berichte nach `.local/f39/`, `.local/f36a/`); Restordner bleiben, Löschen durch Nutzer.
- 30.11.2026: `feature/f37b-update` nach Merge `a1a3eee` gelöscht, Worktree abgemeldet; Restordner `.local/worktrees/f37b` bleibt (Löschen durch Nutzer).
- 30.11.2026: `feature/f31b-bouncer` nach Merge `5968f51` gelöscht, Worktree abgemeldet; Restordner `.local/worktrees/f31b` (Löschen durch Nutzer).
- 30.11.2026: `feature/f32b-teams` nach Merge `9a647e4` gelöscht, Worktree abgemeldet; Restordner `.local/worktrees/f32b` (Löschen durch Nutzer).
- 30.11.2026: `feature/f36b-recalibrate` nach Merge `6c597d1` gelöscht, Worktree abgemeldet; Restordner `.local/worktrees/f36b` (Löschen durch Nutzer).
- 30.11.: Worktree/Branch `f35b`/`feature/f35b-diagnose` nach Merge `10f4146` entfernt (Restordner ggf. `.local/worktrees/f35b` vom Nutzer löschbar).
- 30.11.: Worktree/Branch `u2`/`feature/u2-ui-design` nach Merge entfernt (Restordner ggf. vom Nutzer löschbar).
- 01.12.: Worktree/Branch `f310a`/`feature/f310a-rules` nach Merge entfernt (Restordner ggf. vom Nutzer löschbar).
- 01.12.: Worktree/Branch `u3`/`feature/u3-produktreife` nach Merge entfernt (Restordner ggf. vom Nutzer löschbar).
- 01.12.: Worktree/Branch `f310b`/`feature/f310b-training` nach Merge entfernt (Restordner ggf. vom Nutzer löschbar).
- 01.12.: Worktree/Branch `hw2t`/`feature/hw2-auswertung` nach Merge entfernt.
- 01.12.: Worktree/Branch `f310b2`/`feature/f310b2-training2` nach Merge entfernt.
- 01.12.: Branch `feature/f310c-cricket` nach Merge gelöscht; Worktree `f310c` weiter für F3.10c2.
- 01.12.: Branch `feature/f310c2-cricket` nach Merge gelöscht; Worktree `f310c` weiter für F3.10d.
- 01.12.: Branch `feature/f310d-uebungen` nach Merge gelöscht; Worktree `f310c` weiter für F3.10e1.
- 01.12.: Branch `feature/f310e1-party` nach Merge gelöscht; Worktree `f310c` weiter für F3.10e2.
- 01.12.: Branch `feature/f310e2-party` nach Merge gelöscht; Worktree `f310c` weiter für F3.10f.
- 01.12.: Branch `feature/f310f-ausbullen` nach Merge gelöscht; Worktree `f310c` weiter für F3.10g.
- 01.12.: Branch `feature/f310g-turnier` nach Merge gelöscht; Worktree `f310c` weiter für F3.10h.
- 01.12.: Branch `feature/f310h-statistik` nach Merge gelöscht; Worktree `f310c` weiter für F3.10i.
- 01.12.: Branch `feature/f310i-arcade` nach Merge gelöscht; Worktree `f310c` weiter für F3.10h2.
- 01.12.: Branch `feature/f310h2-trainingsziele` nach Merge gelöscht; Worktree `f310c` weiter für F3.10i2.
- 01.12.: Branch `feature/f310i2-ghost` nach Merge gelöscht; Worktree `f310c` detached (frei).
- 01.12.: Branch `feature/f38d-touch` nach Merge gelöscht.
- 02.12.: Branches `feature/f311a-reihenfolge` und `feature/f311b-ausbullen-auto` nach Merge gelöscht (B gemergt `31d0e49`).
- 02.12.: Worktree `.local/worktrees/k1` (venv-Junctions vorher gelöst) und Branch `feature/k1-leerbild-auto` nach Merge `4a49e0e` entfernt.
- 03.12.: Worktree `.local/worktrees/stat2` (Junctions gelöst) und Branch `feature/stat2-statistik` nach Merge `1b22825` entfernt.
- 03.12.: Worktree `.local/worktrees/k1b` (Junctions gelöst) und Branch `feature/k1b-folgepunkte` nach Merge `5a5059a` entfernt; Branches `feature/uneu-oberflaeche`, `feature/uneu2-oberflaeche` nach Merge gelöscht (Worktree `uneu` weiter für Teil 3).
- 03.12.2026: Worktree `.local/worktrees/bk1` und Branch `feature/backup-manual-protect` nach Merge `290fed6` entfernt (venv-Junction vorher gelöst).
- 03.12.2026: Worktrees `v1` (Merge `c3b8247`) und `f310c` (Merge `cb8b8f5`) samt Branches `feature/v1-kalibrierung-parallel`, `feature/f311c-spielerzahl`
  entfernt (Junctions vorher gelöst). Restordner `.local/worktrees/f310c` (nicht löschbarer `app/.local/pytest_cache` aus Codex-Sandbox) bleibt bis Löschfreigabe.
- 03.12.2026: Worktrees/Branches `d1` (`feature/d1-turnier`, gemergt `8fa9092`) und `uneu` (`feature/x-startwert`, gemergt `a77b6a7`) entfernt.
  Bei `uneu` blieben leere Ordner zurück (venv-Junctions vorher gelöst, Haupt-venvs geprüft intakt); Ordner `.local/worktrees/uneu` bleibt bis Löschfreigabe.
- 03.12.2026: Worktree/Branch `lim` (`feature/grenzen-16`, gemergt) entfernt.
- 03.12.2026: Worktree/Branch `d1p` (`feature/d1plus`, gemergt `4494271`) entfernt; Restordner `.local/worktrees/d1p` (gesperrter `.pytest_cache` aus Codex-Sandbox) bleibt bis Löschfreigabe.
- 03.12.2026: Worktree/Branch `d1pb` (`feature/d1plusb`, gemergt) entfernt; Restordner (gesperrter `.pytest_cache`) bleibt bis Löschfreigabe.
- 03.12.2026: Worktree/Branch `d2` (`feature/d2-swiss`, gemergt) entfernt; Restordner ggf. bis Löschfreigabe.
- 03.12.2026: Worktree/Branch `d3` (`feature/d3-double`, gemergt) entfernt; Restordner ggf. bis Löschfreigabe.
- 03.12.2026: Worktree/Branch `snd` (`feature/caller`, gemergt) entfernt; Restordner ggf. bis Löschfreigabe.
- 03.12.2026: Worktree/Branch `elo` (`feature/elo`, gemergt) entfernt; Restordner ggf. bis Löschfreigabe.
- 03.12.2026: Worktree/Branch `ms` (`feature/milestones`, gemergt) entfernt; Restordner ggf. bis Löschfreigabe.
- 04.12.2026 (Freigabe E-143): `.local/tmp-manager/`, `.local/worktrees/uneu`, `.local/worktrees/ms` gelöscht. Nicht löschbar (gesperrter
  `.pytest_cache` aus Codex-Sandbox, Zugriff verweigert auch für icacls): `.local/worktrees/{f310c,d1p,d1pb,d2,d3,snd,elo}` – nur mit Adminrechten.
- 04.12.2026: Branch `feature/grenzen-16` (`e5c2644`, vollständig in `feature/mvp-auto-x01`) mit `branch -d` entfernt.
- 04.12.2026: Worktree/Branch `tl1` (`feature/t1-testlaufzeit`, gemergt `df41468`) entfernt; Ordner leer gelöscht.
- 11.12. HW4-N: Worktrees hw4a/hw4b/hw4c und Branches `feature/hw4n-1`, `-2`, `-3b` nach Merge entfernt. `feature/hw4n-3` bleibt (verworfene
  Korrektur E-155, nur erzwungen löschbar).
- 12.12. HW4-N 9: Worktree hw4n9 und Branch `feature/hw4n9-aufbewahrung` nach Merge `a4d560f` entfernt.
- 12.12. HW4-N 10: Worktree hw4n10 und Branch `feature/hw4n10-turnier-ui` nach Merge entfernt.
- 17.12.2026 (E1–E4): Branches `feature/e1-feedback`, `feature/e3-kennzahlen`, `feature/e2-inout` nach Merge gelöscht; Worktrees e1, e3 entfernt
  (venv-Junctions vorher gelöst), e2 abgemeldet, Ordner `.local/worktrees/e2` blieb (Permission denied, wie hw4c/hw4d) – nicht ohne Bedarf löschen.

## 28.12.2026 – Streuung vermessen (E-164)
- Paket 2a: Branch `feature/streuung-modus` gemergt und entfernt, Worktree `.local/worktrees/st2a` entfernt.
- Paket 2b: Branch `feature/streuung-einrichtung` gemergt und entfernt; Worktree `st2b` abgemeldet (`git worktree remove --force`, Stand war
  vollständig gemergt). Rest: Codex-Sandbox-Cache `.local/worktrees/st2b/app/.pytest_cache` ohne Zugriffsrecht (Löschen nur per Admin, E-148).
- Paket 3: Branch `feature/streuung-rechnung` gemergt und entfernt, Worktree `st3` entfernt.
- Paket 4: Branch `feature/streuung-ansicht` gemergt und entfernt, Worktree `st4` abgemeldet (vollständig gemergt; ggf. Sandbox-Cache-Rest wie oben).

- 31.12.2026: Worktree `.local/worktrees/hw5n` und Branch `feature/hw5n` (99662ea, gemergt in f2adc90) entfernt.
