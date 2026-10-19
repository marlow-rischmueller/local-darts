# Übergabe MacBook → Windows-Haupt-PC (M1a)

**Stand:** 18.10.2026 · **Übergabe-Commit:** der erste Commit nach `0381bed`, der diese Datei enthält (vom Nutzer auf dem MacBook erstellt und gepusht) · **Rechner:** Windows-Haupt-PC (**nicht** der Dell OptiPlex 3090, siehe [`../07-umgebungen.md`](../07-umgebungen.md)).

> **Aktualisiert 19.10.2026 (ADR-0004):** Python-Basis ist jetzt **3.13.x** (bevorzugt 3.13.16) statt 3.11.x. Abschnitte A, C, D und J sind angepasst. Der Arbeitsauftrag in K ist der historische Auftrag vom 18.10.2026; für neue Umgebungen gilt `py -3.13`.
>
> **Stand 19.10.2026: M1a abgeschlossen und abgenommen** ([`README.md`](README.md) §18). Diese Anleitung bleibt als Einrichtungshilfe gültig; die Kurzfassung unten ist historisch. Für Aufnahmen auf dem Haupt-PC wird `--backend dshow` empfohlen (§17); erwartete Testanzahl seit §17: 288.
>
> **Aktualisiert 19.10.2026 (W-3/W-4, [`README.md`](README.md) §15):** Kodierungsfehler bei Umleitung behoben; `record` in PowerShell nicht umleiten (H); manueller Strg+C-Test ohne Kamera (I); erwartete Testanzahl 271 (F).

Kurzfassung des Stands: M1a Schritt 1 und 2 sind umgesetzt, **M1a ist nicht abgenommen**. Auf macOS laufen 258/258 Tests grün (§7 unten). Eine echte Kameraaufnahme gab es noch nie; die MacBook-Kamera wurde bewusst nicht freigegeben. **Der erste echte Kameratest findet auf dem Windows-Haupt-PC statt.** Details: [`README.md`](README.md) §4 und §12.

Alle Befehle sind für **PowerShell** geschrieben und gehen vom Repository-Wurzelverzeichnis bzw. von `vision\` aus. `$HOME` ist das eigene Benutzerverzeichnis; es werden keine festen Pfade vorausgesetzt.

---

## A. Voraussetzungen
| Was | Prüfen mit | Hinweis |
|---|---|---|
| Windows 11 | `winver` | – |
| Git für Windows | `git --version` | Installation z. B. `winget install --id Git.Git -e`. Enthält den Git Credential Manager (Anmeldung bei GitHub im Browser). |
| Python **3.13.x** (bevorzugt 3.13.16), 64 Bit | `py -3.13 --version` | siehe C. Andere Python-Versionen dürfen zusätzlich installiert sein und bleiben unverändert. |
| Claude Code | `claude --version` | Installation nach der offiziellen Anleitung (docs.claude.com → Claude Code). Unter Windows wird Git für Windows vorausgesetzt. |
| Zugang zum privaten GitHub-Repository | `git ls-remote https://github.com/marlow-rischmueller/CustomDartSoftware.git` | fragt beim ersten Mal nach der GitHub-Anmeldung |
| Internet | – | nur für `git clone` und das einmalige `pip install`; die Werkzeuge selbst laufen offline |
| Übergabestand auf GitHub | `git log origin/main --oneline -3` (nach B) | Die Übergabe-Dokumente müssen vom MacBook committet und gepusht sein. |

Nichts vom MacBook kopieren: `.venv`, `__pycache__`, `.pytest_cache` und Aufnahmen werden auf dem Haupt-PC neu angelegt.

## B. Repository klonen oder aktualisieren
Erstes Mal – kurzer Pfad, **nicht** in einem von OneDrive synchronisierten Ordner (Dateisperren, lange Pfade):
```powershell
New-Item -ItemType Directory -Force -Path (Join-Path $HOME "Projekte") | Out-Null
Set-Location (Join-Path $HOME "Projekte")
git clone https://github.com/marlow-rischmueller/CustomDartSoftware.git
Set-Location CustomDartSoftware
```
Später aktualisieren:
```powershell
git status          # muss "working tree clean" melden, sonst erst klären
git pull --ff-only
```
Prüfen:
```powershell
git log --oneline -3       # oberster Commit = Übergabe-Commit (enthält diese Datei)
git status                 # sauber; keine als geändert markierten Dateien
```
Die Zeilenenden regelt `.gitattributes` (`eol=lf`, `.ps1`/`.bat`/`.cmd` mit CRLF). Die globale Git-Konfiguration muss dafür **nicht** geändert werden.

## C. Python 3.13 prüfen
```powershell
py -3.13 --version                                                         # erwartet: Python 3.13.16
py -3.13 -c "import struct, sys; print(struct.calcsize('P') * 8, sys.executable)"   # erwartet: 64 ...
```
Fehlt 3.13, installieren (nach Freigabe; eine der beiden Möglichkeiten):
```powershell
winget install --id Python.Python.3.13 -e
```
oder den 64-Bit-Installer 3.13.16 von python.org. Bei winget die tatsächlich installierte Patchversion notieren. Auf dem Haupt-PC liegt 3.13.16 unter `C:\Python313` (19.10.2026). *(Bis 18.10.2026 war 3.11.x die Basis, siehe ADR-0003.)* „Add to PATH“ ist nicht nötig, der Launcher `py` genügt. Installierte Versionen anzeigen: `py -0p` (klassischer Launcher) bzw. `py list` (neuer Python Install Manager).

## D. Virtuelle Umgebung anlegen
```powershell
Set-Location vision
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe --version          # muss 3.13.x zeigen
```
Eine Aktivierung (`Activate.ps1`) ist **nicht** nötig. Alle Befehle rufen `.\.venv\Scripts\python.exe` direkt auf. Dadurch spielt die PowerShell-Ausführungsrichtlinie keine Rolle.

## E. Abhängigkeiten installieren
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip freeze
```
Erwartete Pakete (ADR-0003, unverändert unter 3.13 laut ADR-0004), unter Windows zusätzlich `colorama`:
```text
colorama==0.4.6
iniconfig==2.3.1
numpy==2.4.6
opencv-python==4.14.0.94
packaging==26.3
pluggy==1.7.0
Pygments==2.21.0
pytest==9.1.1
```
Einen Hinweis auf eine neuere pip-Version ignorieren. Keine weiteren Pakete installieren, insbesondere nicht `opencv-python-headless`.

## F. Automatisierte Tests
```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m pytest -W error -q
```
Erwartet: `271 passed` in beiden Läufen (seit 19.10.2026 mit 11 Tests zu W-3/W-4, [`README.md`](README.md) §15; davor 260, bis 18.10.2026: 258; der erste Windows-Lauf zeigte einen CRLF-Testfehler, behoben und um 2 Regressionstests ergänzt, siehe [`README.md`](README.md) §13). Testdateien nie mit `Path.write_text()` erzeugen: Das schreibt unter Windows CRLF, Format v1 verlangt LF. Stattdessen `write_lines`/`write_json` aus `tests/helpers.py` oder `write_bytes` verwenden. Ins Protokoll gehören die Kopfzeile (Plattform, Python-, NumPy-, OpenCV-Version), die Ergebniszeile und der Commit (`git rev-parse --short HEAD`).

Erwartet und kein Fehler:
- `libpng error: ...`-Meldungen (Tests mit absichtlich beschädigten PNGs),
- Tests, die im eigenen Prozess Strg+C (`SIGINT`) auslösen,
- unter Windows kurz aufblitzende bzw. unsichtbare Konsolen: `tests/test_cli_signals.py` sendet ein echtes Strg+C über eine eigene, versteckte Konsole.

Die Strg+C-Tests laufen seit 19.10.2026 unter Windows grün ([`README.md`](README.md) §13, §15). Schlagen sie fehl, ist das ein Windows-Befund, der analysiert werden muss.

Tests nicht mit gesetztem `PYTHONUTF8` ausführen. Das würde Kodierungsfehler verdecken, die unter Windows auftreten können.

## G. Kommandozeile unter Windows
Einmal je PowerShell-Sitzung, aus `vision\`:
```powershell
$env:PYTHONPATH = "src"
$env:LOCALDARTS_DATA_DIR = Join-Path $HOME "LocalDartsData"   # außerhalb des Repositorys; wird bei der ersten Aufnahme angelegt
.\.venv\Scripts\python.exe -m localdarts_vision --help
```
Der Datenstamm darf **nicht** im Git-Checkout liegen; `record` lehnt das ab. Es gibt bewusst keinen Standardpfad. Ohne `--data-dir` bzw. `LOCALDARTS_DATA_DIR` bricht `record` mit Exit-Code 2 ab.

Bedienung aller Befehle (`record`, `info`, `verify`, `replay`): [`../../vision/README.md`](../../vision/README.md).

## H. Kurze Kameraaufnahme (sobald eine Kamera angeschlossen ist)
Eine einzelne USB-Kamera reicht (Webcam oder eine OV9732). **Keine** Drei-Kamera-Diagnose, kein Hub-Test: Das gehört zu M1b auf dem Dell.

1. Kamerazugriff erlauben: *Einstellungen → Datenschutz und Sicherheit → Kamera*: „Kamerazugriff“ und „Desktop-Apps den Zugriff auf die Kamera erlauben“ einschalten.
2. Andere Programme schließen, die die Kamera nutzen könnten (Kamera-App, Teams, Browser).
3. Vorhandene Kameras anzeigen (nur lesend):
   ```powershell
   Get-PnpDevice -Class Camera, Image -PresentOnly | Format-Table Status, FriendlyName
   ```
4. Kurze Aufnahme, je Backend einmal (3 s; Index 0, bei Misserfolg 1):
   ```powershell
   .\.venv\Scripts\python.exe -m localdarts_vision record -c cam_a=0 --duration 3 --backend msmf --notes "Haupt-PC msmf"
   .\.venv\Scripts\python.exe -m localdarts_vision record -c cam_a=0 --duration 3 --backend dshow --notes "Haupt-PC dshow"
   ```
5. Notieren: angeforderte, gemeldete und tatsächliche Werte (erstes Bild), gemessener Übernahme-Takt, fehlende Frames nach Ursache, Schreibzeit je Bild, Pufferspitze. Am Ende gibt `record` den Pfad der Sitzung (`Sitzung: ...`) aus.

> **Ausgabe von `record` in PowerShell nicht umleiten** (kein `>`, `2>`, `|`, `Tee-Object`). Sonst beendet PowerShell den Prozess bei Strg+C sofort hart; die Sitzung bleibt im Absturzzustand `recording` ([`README.md`](README.md) §15.2). Für ein Protokoll stattdessen:
> ```powershell
> cmd /c ".venv\Scripts\python.exe -m localdarts_vision record -c cam_a=0 --duration 3 --backend msmf > record-log.txt 2>&1"
> ```
> (`record-log.txt` außerhalb des Repositorys ablegen oder danach löschen; die Datei ist cp1252-kodiert.)

Bei 3 s reicht der Puffer (60 Bilder) in der Regel aus. Bei längeren Aufnahmen sind `buffer_full`-Verluste nach den MacBook-Messungen zu erwarten (README §10a). Das ist eine bekannte Grenze, kein neuer Fehler.

## I. Aufnahme verifizieren und wiedergeben
```powershell
# letzte Sitzung im Datenstamm (Sitzungs-IDs beginnen mit dem UTC-Zeitstempel)
$s = (Get-ChildItem $env:LOCALDARTS_DATA_DIR -Directory | Sort-Object Name | Select-Object -Last 1).Name
.\.venv\Scripts\python.exe -m localdarts_vision info   $s
.\.venv\Scripts\python.exe -m localdarts_vision verify $s            # Exit-Code 0 = vollständig gültig
.\.venv\Scripts\python.exe -m localdarts_vision replay $s            # Zählung + "Prüfsumme ... identisch"
.\.venv\Scripts\python.exe -m localdarts_vision replay $s --list
.\.venv\Scripts\python.exe -m localdarts_vision replay $s --show --realtime   # Fenster; Taste q beendet
```
Abnahmekriterium 3 (M1a) ist erfüllt, wenn `verify` gültig meldet und `replay` die Prüfsumme als identisch bestätigt (gleiche Reihenfolge, Zeitstempel und Bilddaten).

Ergänzend (empfohlen, jeweils kurz):
- Strg+C einmal während einer Aufnahme (Status `complete`, Stopgrund `interrupted`) und zweimal (Exit-Code 130, Status `aborted`). Danach muss die Kamera sofort wieder nutzbar sein.
- Datenstamm mit Umlaut und Leerzeichen, z. B. `--data-dir (Join-Path $HOME "LocalDarts Prüfung")`.
- `$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe tools\bench_png.py --levels 0,1,3 --threads 1,2` und `--session $s`. Die Werte sind **nur indikativ für den Haupt-PC**, nicht für den Dell.

### Manueller Strg+C-Test ohne Kamera (W-4, ca. 2 Minuten)
Bestätigt per Tastendruck, was [`README.md`](README.md) §15.2 automatisiert gezeigt hat. `tools\fake_record.py` führt `record` mit **simulierten** Kameras aus; es wird keine Kamera geöffnet. In einem normalen PowerShell-Fenster aus `vision\` (Ausgabe **nicht** umleiten):
```powershell
$env:PYTHONPATH = "src"
$t = Join-Path $HOME "LocalDartsData-Strg-C-Test"     # außerhalb des Repositorys

# a) einmal Strg+C, etwa 2 s nach "Aufnahme läuft"
.\.venv\Scripts\python.exe tools\fake_record.py --duration 30 --data-dir $t --session-id strgc-1
.\.venv\Scripts\python.exe -m localdarts_vision verify (Join-Path $t "strgc-1")

# b) zweimal schnell Strg+C (langsames Speichern füllt den Puffer)
.\.venv\Scripts\python.exe tools\fake_record.py --duration 30 --data-dir $t --session-id strgc-2 --sim-size 1280x720 --png-compression 9
.\.venv\Scripts\python.exe -m localdarts_vision verify (Join-Path $t "strgc-2")

Remove-Item -Recurse -Force $t                           # Testdaten entfernen
```
| Erwartet | a) einmal | b) zweimal |
|---|---|---|
| Meldung | `Strg+C: Aufnahme wird beendet …`, danach Zusammenfassung | zusätzlich `Sofortiger Abbruch durch Benutzer; Sitzung als 'aborted' geschlossen.` |
| Zusammenfassung | `Status: complete; Stopgrund: interrupted` | `Status: aborted; Stopgrund: interrupted` |
| Prompt | kommt erst nach der Zusammenfassung zurück | wie a) |
| `$LASTEXITCODE` | 0 (notieren; nach Strg+C in PowerShell evtl. nicht aktualisiert) | 130 (dito) |
| `verify` | `OK: …`, Prüfsumme stimmt | `OK: …` mit Warnung `status = aborted` |
| Fehler | kein `Traceback` | kein `Traceback` |

Abweichungen (z. B. Prompt kommt vor der Zusammenfassung, `status = recording`, `Traceback`) bitte mit Bildschirmtext melden.

## J. Häufige Probleme
| Symptom | Ursache / Lösung |
|---|---|
| `py` unbekannt, oder `python` öffnet den Microsoft Store | Python über winget/python.org installieren (C). Die Store-Weiterleitung kommt von den App-Ausführungsaliasen (*Einstellungen → Apps → Erweiterte App-Einstellungen → App-Ausführungsaliase*). Sie stört nicht, wenn `py -3.13` und `.\.venv\Scripts\python.exe` verwendet werden. |
| `py -3.13` findet keine Installation | Mit `py -0p` bzw. `py list` prüfen und 3.13 installieren (nach Freigabe). Keine andere Version für `.venv` verwenden. |
| `.venv` mit falscher Python-Version angelegt | `Remove-Item -Recurse -Force .venv` (nur in `vision\`), dann D wiederholen. |
| `pip install`: „No matching distribution“ | 32-Bit-Python oder falsche Version (C prüfen). Sonst Internet oder Proxy prüfen. |
| `import cv2`: „DLL load failed“ | Laut opencv-python-Dokumentation fehlt meist die Visual-C++-Laufzeit (VC++ 2015–2022 Redistributable, x64) oder bei Windows-N-Editionen das Media Feature Pack [nicht auf diesem Rechner geprüft]. |
| `ModuleNotFoundError: localdarts_vision` | `$env:PYTHONPATH = "src"` fehlt, oder der Befehl wurde nicht in `vision\` gestartet. |
| `record`: kein Datenstamm (Exit 2) | `LOCALDARTS_DATA_DIR` setzen oder `--data-dir` angeben (G). |
| `record`: Datenstamm liegt in einem Git-Repository | Verzeichnis außerhalb des Checkouts wählen. Liegt in `$HOME` selbst ein `.git` (z. B. für Dotfiles), ein anderes Laufwerk oder einen anderen Ordner nehmen. |
| Kamera öffnet nicht (Exit 1 mit Hinweistext) | Datenschutzeinstellung (H.1), andere Programme schließen, anderen Index (`cam_a=1`) oder anderes Backend (`--backend dshow`) versuchen, anderen USB-Port verwenden. |
| MSMF öffnet die Kamera sehr langsam | Häufig berichtetes Verhalten von OpenCV/MSMF [nicht geprüft]. Zum Vergleich `--backend dshow` verwenden und die Dauer notieren. |
| Gemeldete Werte ≠ angefordert (z. B. kein MJPG, andere FPS) | Treiberangabe, kein Programmfehler. Maßgeblich ist das tatsächliche erste Bild. Abweichung protokollieren. |
| Viele fehlende Frames `buffer_full` | Bekannte Grenze: einfädige PNG-Kodierung (README §10a, O-20). Kürzer aufnehmen oder `--png-compression 1` verwenden. Keine Codeänderung ohne Freigabe. |
| `UnicodeEncodeError`, wenn die Ausgabe in eine Datei oder Pipe umgeleitet wird | **Behoben 19.10.2026** (W-3, README §15.1). Nicht darstellbare Zeichen erscheinen jetzt als `\uXXXX`. Tritt der Fehler noch auf, ist ein älterer Stand ausgecheckt. |
| Umlaute in umgeleiteter Ausgabe verfälscht (`Übernahme` → `▄bernahme`) | Windows PowerShell 5.1 liest die Ausgabe mit der Konsolen-Codepage 850, Python schreibt cp1252 (README §15.1). Abhilfe nur für die aktuelle Sitzung: `$env:PYTHONIOENCODING = "utf-8"; [Console]::OutputEncoding = [Text.Encoding]::UTF8`, oder `cmd /c "… > datei"` (cp1252, korrekt). Nicht für `record` mit Strg+C, siehe nächste Zeile. |
| Nach Strg+C bleibt eine Aufnahme auf `status = recording`, `verify` meldet „nicht abgeschlossen“ | Die Ausgabe von `record` war in PowerShell umgeleitet (`>`, `\|`); PowerShell beendet den Prozess dann hart (README §15.2). Daten mit `verify --allow-incomplete` prüfen; künftig nicht umleiten bzw. `cmd /c "… > datei 2>&1"` verwenden. |
| `PermissionError` beim Umbenennen (`os.replace`) | Möglicherweise sperrt der Virenscanner die Datei kurzzeitig [ungeprüft]. Befund mit Pfad protokollieren; Defender nicht abschalten. |
| `replay --show` zeigt kein Fenster oder reagiert nicht | Das Fenster muss den Fokus haben, damit `q` wirkt; sonst Strg+C in PowerShell. Unter Windows ungetestet, Befund notieren. |
| `git status` zeigt nach dem Klonen geänderte Dateien | Nicht durch Änderung der Git-Konfiguration „reparieren“. Mit `git diff --stat` ansehen und melden. |

---

## K. Arbeitsauftrag für Claude Code auf dem Windows-Haupt-PC
Historischer Auftrag vom 18.10.2026 (damals Python 3.11; seit 19.10.2026 gilt 3.13, ADR-0004). Zum Kopieren in die erste Claude-Code-Sitzung (im Repository-Wurzelverzeichnis gestartet):

```text
Wir setzen die Entwicklung auf dem Windows-Haupt-PC fort (NICHT der Dell OptiPlex 3090;
siehe docs/07-umgebungen.md). Lies zuerst CLAUDE.md, README.md, docs/m1a/README.md und
docs/m1a/windows-handover.md. Prüfe git status und git log.

Auftrag (M1a, Windows-Kompatibilität – keine neuen Funktionen):
1. Entwicklungsumgebung prüfen: Windows-Version, Git, Python-Launcher, Claude Code.
2. Python 3.11 (64 Bit) prüfen; falls es fehlt, mir die Installation vorschlagen
   (winget oder python.org) und auf meine Freigabe warten.
3. vision\.venv mit py -3.11 anlegen (Übergabe D).
4. Abhängigkeiten aus vision\requirements-dev.txt installieren, pip freeze mit ADR-0003 vergleichen.
5. Vollständige Testsuite ausführen (normal und mit -W error); Kopfzeile, Ergebnis, Commit festhalten.
   Erwartet: 258 passed.
6. Windows-spezifische Fehler analysieren. Vor jeder Codeänderung Ursache und kleinsten Fix
   vorschlagen; Fixes nur für Windows-Kompatibilität, keine neuen Funktionen, keine neuen
   Abhängigkeiten. Bekannte Prüfpunkte: Strg+C-Tests (SIGINT) unter Windows, Konsolenkodierung
   bei umgeleiteter Ausgabe (W-3), os.replace/Virenscanner, perf_counter-Auflösung.
7. Nur wenn ich bestätige, dass eine Kamera angeschlossen ist und ich der Aufnahme zustimme:
   je eine kurze Aufnahme (3 s, eine Kamera) mit --backend msmf und --backend dshow (Übergabe H).
   Datenstamm außerhalb des Repositorys. Keine Drei-Kamera-Diagnose, kein Hub-Test.
8. Jede Aufnahme mit info, verify und replay prüfen; Prüfsumme muss identisch sein (Übergabe I).
9. Ergebnisse in docs/m1a/README.md dokumentieren: Rechner = Windows-Haupt-PC, Windows-Build,
   Python-Version, Testanzahl und -ergebnis, Kameramodell, Backend, angefordert/gemeldet/tatsächlich,
   Takt, Verluste, Befunde. Messwerte als indikativ für den Haupt-PC kennzeichnen, nicht als Dell-Werte.

Grenzen: kein M1b, kein ThrowVision, keine neuen Abhängigkeiten, keine Git-Konfiguration ändern,
keine Commits oder Pushes ohne meine ausdrückliche Freigabe. M1a erst nach meiner Prüfung als
abgeschlossen markieren. Anschließend berichten und auf meine Rückmeldung warten.
```

## Protokollvorlage (Haupt-PC)
```text
Datum:                 
Rechner:               Windows-Haupt-PC (nicht Dell)
Windows-Build:         (winver)
Commit:                (git rev-parse --short HEAD)
Python / pip freeze:   
pytest-Kopfzeile:      
Ergebnis:              ___ passed / ___ failed   (-W error: ___)
Kamera:                Modell, USB-Port, Index
Aufnahme msmf:         angefordert | gemeldet | tatsächlich | Takt | fehlend (Ursachen) | Sitzungs-ID
Aufnahme dshow:        ...
verify / replay:       gültig? Prüfsumme identisch?
Befunde:               
```
