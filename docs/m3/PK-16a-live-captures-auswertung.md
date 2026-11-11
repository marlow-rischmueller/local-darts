# PK-16a – Auswertung der Live-501-Captures

Stand 11.11.2026, Codebasis `8141019`, Branch `feature/pk16a-auswertung`.
Status: **aktuell reproduzierte Offline-Auswertung**, synthetische Unit-Tests;
unabhängiges Review durch den Manager **AUSSTEHEND**. Kein Hardwaretest.

## Ergebnis und belastbare Grenzen

Im freigegebenen Originalbestand liegen **36 vollständige Captures (8 + 28)**,
nicht 38 (9 + 29). `captures/` enthält 286 Dateien: 216 Wurfbilder,
12 Kalibrierungsbilder, 56 JSON-Dateien und zwei Journale. Die 36 `capture.json`
haben jeweils sechs hashgeprüfte Bilder; keine `.partial`-Aufnahme vorhanden.
Zusammen mit zwei Berichten und DB/WAL/SHM sind es 291 Dateien.
Die Differenz 38 gegen 36 ist geklärt: Die 9 + 29 direkten Unterordner
enthalten je einen `calibration`-Ordner, also 8 + 28 Captures. Reviewrunde 1
hat dies unabhängig nachgezählt; Journalverweise und DB-Darts sind vollständig
abgedeckt. Die historische Zählmethode selbst ist nicht überliefert.
Ein Capture bildet nachweislich eine Entnahme ab und ist kein neuer Wurf.

| Kennzahl | Lauf R1 | Lauf R2 | Gesamt |
|---|---:|---:|---:|
| Captures / ausgegebene Dart-Ereignisse | 8 | 28 | 36 |
| Gewertete automatische Darts | 6 | 28 | 34 |
| Vom Spiel abgelehnte Dart-Ereignisse | 2 | 0 | 2 |
| Manuell hinzugefügte Darts | 0 | 0 | 0 |
| Korrekturereignisse / betroffene Darts | 4 / 2 | 13 / 4 | 17 / 6 |
| Korrektur zurückgesetzt | 1 | 0 | 1 |
| `DART_REMOVED` / `DART_RESTORED` | 0 / 0 | 0 / 0 | 0 / 0 |
| Automatische LEER-Rückkehrsignale nach Dart-Ereignissen | 1 | 9 | 10 |
| Teilentnahmesignale / davon ohne späteres LEER im Lauf | 3 / 2 | 4 / 1 | 7 / 3 |

Die Ausgaben enthalten einmal `SICHER` (R1 erster MISS), sonst 35-mal `UNSICHER`.
Das sind Qualitätslabels des Detektors, keine Bestätigung der Treffer.
Keine doppelte Wertung desselben Capture-Kommandos, keine mehrfachen Dart-Ausgaben
pro Capture und keine wiederholten Capture-IDs innerhalb eines Laufs gefunden.
**Physische Doppelzählungen und die Gesamtzahl nicht erkannter Würfe sind nicht
belegt**: Es fehlen eine unabhängige Wurfliste und eine kontinuierliche Bildfolge.
Die zwei abgelehnten Ereignisse sind erkannt, aber nicht gewertet; sie dürfen
nicht pauschal als zwei nicht erkannte Würfe gezählt werden. R1s Entnahme-MISS
ist ein zusätzliches Fehlereignis, keine nachgewiesene doppelte Wurfwertung.

R1s Bericht endet mit DB-Ereignis 30 (`MATCH_ABORTED`); die DB enthält zusätzlich
31 (`COMMAND_REJECTED`, `ObserveBoard`, `match_aborted`, 17:30:03.564916 UTC).
R2s Bericht stimmt mit allen 74 DB-Ereignissen überein, Status `LAEUFT`.
Die DB ist für die Zeitleiste maßgeblich: **105 DB-Ereignisse**, 566 Journalzeilen,
36 Capture-Zeitpunkte = **707 Zeitleisteneinträge**. Kein Checkout nachgewiesen.

## Methode und Reproduktion

Scope: nur `C:\Users\Darts\LocalDartsData\live501\captures` und `app`
einschließlich Berichten und SQLite-WAL. Produktivcode und Erkennungsparameter
bleiben unverändert; keine Holdout-Datei wird gelesen. Das Werkzeug öffnet SQLite
**ausschließlich auf einer temporären Kopie von DB und WAL unter dem Ausgabeordner**,
mit `mode=ro` und `query_only=ON`; das Original-SHM wird nicht geöffnet.
SHA-256 und Dateigrößen aller 291 Quelldateien sind vor und nach dem Lauf identisch.
Alle 216 Capture-PNGs, 30 Kalibrierdateien und beide Journal-Hashketten sind geprüft.

Zuordnung ausschließlich über `(match_id, command_prefix + Capture-seq)`, keine
Zeitnähe-Heuristik. Dart-IDs sind nur innerhalb eines Matches eindeutig. Korrektur,
Reset, `removed`, Restore und Visit-Akzeptanz werden chronologisch reduziert;
Rohposition und Rohfeld bleiben erhalten. Abnahmekriterien: jede vorhandene Aufnahme
zuordnen, Änderungen nicht als Wahrheit ausgeben, vollständige Zeitleiste und
Bildmessungen erzeugen, Originalbytes erhalten, synthetische Parse-/Klassifikationstests.

```powershell
# Aus dem Worktree, vorhandene Vision-venv des Hauptprojekts:
$env:PYTHONPATH = "$PWD\vision\src"
$py = 'C:\Users\Darts\Projects\CustomDartSoftware\vision\.venv\Scripts\python.exe'
& $py vision/tools/pk16_live_auswertung.py `
  --source C:/Users/Darts/LocalDartsData/live501 --out .local/pk16

# Neues temporäres Verzeichnis außerhalb des Repos; Standard-pytest-Tempstamm
# war in dieser Sandbox nicht lesbar. Kein --basetemp innerhalb des Repos.
$pk16TestTemp = Join-Path $env:TEMP ('pk16a-' + [guid]::NewGuid().ToString('N'))
& $py -m pytest vision/tests/test_pk16_live_auswertung.py -q --basetemp $pk16TestTemp
```

Ausgabe unter `.local/pk16/` (ignoriert, keine Bilder/DB in Git):
`source_manifest.json`, `summary.json`, `captures.json` (Manifest, Ursprung,
Klassifikation, Korrekturhistorie, Bildmessung je Kamera, Folge-Boardereignisse),
`darts.json`, `timeline.jsonl` sowie Rohereignisse und Berichte unter `raw/`.
Alle Einträge behalten Originalpfad, Journalzeile oder DB-Match/Sequenz als Beleg.
Zeitbasis der gemeinsamen Zeitleiste: UTC-Wanduhr; `before_at`/`after_at` sind
zusätzlich erhaltene Worker-Monotonzeiten, nicht direkt UTC. Bei Gleichzeitigkeit
bedeutet die Sortierung keine zusätzliche Kausalitätsaussage.

## Herkunftsklassen und Einzelaufnahmen

**1 unabhängig bestätigt:** unabhängiger Beleg mit Herkunft und bestätigtem Umfang
(Feld oder Position) erforderlich; hier keiner vorhanden, **0**.
**2 vom Nutzer korrigiert:** mindestens ein `DART_CORRECTED`, auch nach Reset;
hier **6**, keine unabhängige oder millimetergenaue Ground Truth.
**3 ohne Korrektur akzeptiert:** automatisch gewertet, nicht entfernt, Visit
finalisiert, keine Korrekturhistorie; hier **26**, **KEINE Ground Truth**.
**4 nicht überprüfbar:** abgelehnt, offen, entfernt oder ohne ausreichenden Beleg;
hier **4** (zwei abgelehnt, zwei unkorrektierte Darts der offenen letzten Visit).
Auf den 34 gewerteten Darts allein: 0 / 6 / 26 / 2. Korrektur eines Darts bestätigt
nicht automatisch andere Darts derselben Visit. Manuelle Ergänzung wäre allein
ebenfalls kein unabhängiger Beleg. Alle Capture- und Run-`ground_truth` sind `null`.

Belegkürzel (alle Zeiten am **07.11.2026 UTC**, lokal MEZ = UTC + 1 h):

- **R1:** `captures/2026-11-07T172104-231275Z-1d895bcc74af45daad4832d87511b823`,
  Match `4ca2e4cd7bd140e88c6ad65ee417fc9f`.
- **R2:** `captures/2026-11-07T173038-714458Z-698c3c6d485b4e298c0d239e39642917`,
  Match `960977f77278462999f67763604aaea2`.
- `bN/sM` = `binding-N-seq-M/capture.json` innerhalb dieses Laufs;
  `L` = Zeile in dessen `events.jsonl`, `E` = DB-Ereignissequenz dieses Matches.
  Visit/Dart aus `v000N-dM` als `N/M`. Position: mm, x rechts, y oben;
  zwei Dezimalstellen sind Rundung der **Vorhersage**, keine Messgenauigkeit.

| Lauf, Capture | Capturezeit | Visit/Dart; DB; Log | Ursprung x / y (mm) | Rohfeld → letzter Stand | Klasse |
|---|---|---|---|---|---:|
| R1 b1/s2 | 17:23:36.911 | 1/1; E3; L20 | −56,92 / 199,28 | MISS | 3 |
| R1 b1/s3 | 17:23:43.523 | 1/2; E4; L23 | 17,68 / 131,64 | S20 | 3 |
| R1 b1/s4 | 17:23:49.216 | 1/3; E5; L26 | −16,25 / 118,77 | S20 | 3 |
| R1 b2/s8 | 17:24:06.208 | 2/1; E10; L35 | −14,23 / 71,33 | S5 → S20 → Reset S5 | 2 |
| R1 b2/s9 | 17:24:11.817 | 2/2; E11; L39 | −17,27 / 112,60 | S20 | 3 |
| R1 b2/s10 | 17:24:17.593 | 2/3; E12; L42 | 3,49 / 74,63 | S20 → S20 (Position) | 2 |
| R1 b7/s11 | 17:25:34.025 | Visit 2; E18; L64 | 28,43 / −182,44 | MISS; `visit_locked` | 4 |
| R1 b8/s13 | 17:26:03.431 | Visit 3; E21; L74 | −23,07 / 131,87 | S5; `not_armed` | 4 |
| R2 b1/s2 | 17:31:39.165 | 1/1; E3; L11 | −23,02 / 86,74 | S5 | 3 |
| R2 b2/s5 | 17:32:05.546 | 2/1; E7; L21 | 1,14 / 124,91 | S20 | 3 |
| R2 b2/s6 | 17:32:08.368 | 2/2; E8; L24 | −6,57 / 119,24 | S20 | 3 |
| R2 b2/s7 | 17:32:11.533 | 2/3; E9; L27 | 91,33 / −50,33 | T15 → T20 | 2 |
| R2 b4/s10 | 17:33:06.731 | 3/1; E14; L44 | −41,63 / 111,33 | S5 | 3 |
| R2 b4/s11 | 17:33:09.379 | 3/2; E15; L46 | 10,86 / 108,91 | S20 | 3 |
| R2 b4/s12 | 17:33:12.227 | 3/3; E16; L49 | −25,34 / 141,61 | S5 | 3 |
| R2 b5/s16 | 17:33:28.676 | 4/1; E21; L58 | −10,24 / 98,82 | S20 → T20 | 2 |
| R2 b5/s17 | 17:33:32.170 | 4/2; E22; L61 | 12,77 / 68,83 | S1 | 3 |
| R2 b5/s18 | 17:33:34.908 | 4/3; E23; L63 | −2,32 / 121,49 | S20 | 3 |
| R2 b12/s21 | 17:34:29.515 | 5/1; E33; L85 | −32,13 / 116,37 | S5 | 3 |
| R2 b12/s22 | 17:34:32.232 | 5/2; E34; L87 | 10,96 / 127,55 | S20 | 3 |
| R2 b12/s23 | 17:34:35.266 | 5/3; E35; L90 | −35,75 / 102,94 | S5 | 3 |
| R2 b13/s27 | 17:34:44.683 | 6/1; E40; L98 | 20,50 / 119,54 | S1 | 3 |
| R2 b13/s28 | 17:34:47.242 | 6/2; E41; L100 | −0,33 / 60,53 | S20 | 3 |
| R2 b13/s29 | 17:34:50.286 | 6/3; E42; L103 | −41,90 / −80,87 | S7 | 3 |
| R2 b14/s32 | 17:35:00.118 | 7/1; E46; L110 | −32,63 / 132,65 | S5 | 3 |
| R2 b14/s33 | 17:35:03.797 | 7/2; E47; L113 | −19,93 / 14,02 | S9 | 3 |
| R2 b14/s34 | 17:35:06.829 | 7/3; E48; L115 | −32,35 / −98,61 | T19 | 3 |
| R2 b15/s37 | 17:35:17.964 | 8/1; E52; L122 | 9,49 / 139,52 | S20 | 3 |
| R2 b15/s38 | 17:35:21.208 | 8/2; E53; L125 | −9,85 / 101,09 | T20 | 3 |
| R2 b15/s39 | 17:35:25.370 | 8/3; E54; L128 | −117,73 / 260,69 | MISS → S20 | 2 |
| R2 b21/s43 | 17:36:03.725 | 9/1; E64; L146 | −111,12 / −79,16 | S16 | 3 |
| R2 b21/s44 | 17:36:07.521 | 9/2; E65; L149 | −12,16 / 140,16 | S20 | 3 |
| R2 b21/s45 | 17:36:10.752 | 9/3; E66; L152 | 128,13 / −62,71 | S10 | 3 |
| R2 b22/s48 | 17:36:24.238 | 10/1; E70; L159 | 124,63 / 212,89 | MISS → MISS (Position) | 2 |
| R2 b22/s49 | 17:36:28.442 | 10/2; E71; L162 | −57,66 / 210,90 | MISS; Visit offen | 4 |
| R2 b22/s50 | 17:36:31.693 | 10/3; E72; L165 | −81,63 / 77,99 | S9; Visit offen | 4 |

Die sechs Korrekturhistorien (alle einzelnen Zeiten/Positionen zusätzlich in JSON):

| Dart | Ereignisse und UTC-Zeiten | Letzte Nutzerposition (mm), Bewertung |
|---|---|---|
| R1 2/1 | E15 17:25:01.601 S20; E16 17:25:13.946 Reset | keine aktive Korrektur; Rohfeld S5; Ursprungskorrektheit nicht belegt |
| R1 2/3 | E13 17:24:37.732, E14 17:24:51.866, E17 17:25:19.690, jeweils S20 | −7,73 / 63,90; Positionskorrektur bei gleichem Feld |
| R2 2/3 | E10 17:32:45.977 T20 | −1,46 / 106,75; Feldkorrektur T15 → T20 |
| R2 4/1 | E24–29 17:33:45.644–17:34:10.135: S20, T20, S25, T20, S20, T20 | −10,29 / 102,38; mehrere Bedienkorrekturen, nicht sechs unabhängige Fehler |
| R2 8/3 | E55–59 17:35:38.636–17:35:50.247: T20, S20, S20, S20, S20 | −1,25 / 111,41; Feldkorrektur MISS → S20 |
| R2 10/1 | E73 17:36:39.243 MISS | −64,50 / 219,84; große Positionskorrektur bei gleichem Feld, Visit offen |

Damit drei aktive Feldänderungen gegenüber Ursprung, zwei aktive reine
Positionskorrekturen und eine zurückgesetzte Feldkorrektur. Keine Fehlerquote
ableitbar; Bedienversuche und Korrekturen sind keine unabhängige Wahrheit.

## Entnahme, Zustandswechsel und Ausfälle

**Korrektur der historischen Deutung:** `referenz_bestaetigt` heißt nicht
„Leerbild neu aufgenommen“. `DetectionMachine._confirm_empty()` erzeugt dieses
Label nach der normalen Leerprüfung; `LiveWorker._resend_leer()` benutzt es auch
für die Wiederholung bei neuer Bindung. `_rebind()` setzt kein neues Leerbild.
Belege im Code: `vision/src/localdarts_vision/detection/machine.py`,
`_confirm_empty`, `_near_empty`; `vision/src/localdarts_vision/live.py`,
`_rebind`, `_resend_leer`, `_arm`. Bei den zehn Rückkehrsignalen ist seit dem
vorigen LEER ein Dart ausgegeben worden; nachfolgende Reset-/LEER-Paare sind
separat als Wiederholungen gezählt. **LEER-Signal ≠ unabhängig bewiesenes Leerboard.**

| Visit | Teilentnahme UTC (Log) | LEER-Rückkehr UTC (Log), danach Visit finalisiert |
|---|---|---|
| R1 1 | 17:23:57.054 (L29) | 17:23:58.297 (L30), nach 1,243 s; E8 TAKEOUT |
| R2 1 | keine gemeldet | 17:31:55.585 (L16); E5 TAKEOUT |
| R2 2 | keine gemeldet | 17:32:58.780 (L38); E12 TAKEOUT |
| R2 3 | 17:33:18.172 (L51) | 17:33:19.508 (L52), nach 1,336 s; E19 TAKEOUT |
| R2 4 | keine gemeldet | 17:34:21.975 (L79); E31 TAKEOUT |
| R2 5 | 17:34:38.390 (L92) | 17:34:39.535 (L93), nach 1,145 s; E38 TAKEOUT |
| R2 6 | keine gemeldet | 17:34:54.682 (L105); E44 TAKEOUT |
| R2 7 | keine gemeldet | 17:35:11.726 (L117); E50 TAKEOUT |
| R2 8 | 17:35:57.754 (L140) | 17:35:58.808 (L142), nach 1,054 s; E62 TAKEOUT |
| R2 9 | keine gemeldet | 17:36:16.554 (L154); E68 TAKEOUT |

**Belegter Entnahmefehler R1:** `b7/s11/before-{S15,S16,S20}.png` zeigt drei
Darts, `after-{S15,S16,S20}.png` zeigt das Board ohne Darts (gezielte visuelle
Prüfung dieser sechs Originalbilder, keine Vermessung von Treffern). Trotzdem
entsteht bei 17:25:34.030 ein neuer MISS, Grund `eine_kamera`, nur S16 genutzt
(L64, Capturediagnose); E18 lehnt ihn als `visit_locked` ab. 0,410 s später folgt
`TEILENTNAHME/teilweise_rueckkehr` (L65/E19). **Vollständige sichtbare Entnahme
wurde zunächst als neuer Dart und anschließend als Teilentnahme behandelt.**
`removed` wurde dabei nicht ausgelöst; physische Entnahme und Entfernen eines
Spielereignisses sind unterschiedliche Vorgänge.

E20 wechselt um 17:25:51.835 manuell weiter (`MANUAL_NEXT`, `board_occupied=true`),
L69 setzt Visit 3 zurück. Es fehlt weiterhin LEER. Der nächste erkannte S5
(L74, 17:26:03.437, `b8/s13/after-S20.png` zeigt einen Dart) wird E21 als
`not_armed` verworfen. Dies belegt eine ausbleibende Wertung infolge des
Boardzustands. L76/E22 meldet 17:26:10.027 erneut Teilentnahme; E23/24 schaltet
Pause/Automatik (17:26:16.633 / 17:26:19.029). E25–29 wechselt 17:27:48.293 bis
17:27:59.820 fünfmal manuell weiter, jeweils weiter `board_occupied=true`.
Bis zum Stop 17:30:03.197 (L130) folgt kein LEER. Die zwei offenen
Teilentnahmesignale gehören damit zum selben anhaltenden Problem über Visitgrenzen.

**R2-Ende:** Teilentnahme 17:36:46.052 (L170/E74) ohne weiteres LEER bis zum letzten
Heartbeat 17:59:08.759 (L436), also mindestens 22 min 22,707 s. Heartbeats bleiben
`ready=true`, Grund leer; das ist Quellenbereitschaft, keine bestätigte Entnahme.
Nach L170 existieren keine Capturebilder. Eine tatsächlich vollständige physische
Entnahme in dieser letzten Folge ist deshalb **nicht belegt**. Der letzte
gespeicherte Zustand `b22/s50/after-S20.png` zeigt noch drei Darts.

Die sieben nicht bereiten Statusmeldungen liegen ausschließlich im Anlauf
(R1 L2–5; R2 L2–4: noch nicht frische bzw. unbestätigte Kameraidentitäten).
Keine protokollierten späteren Kameraausfälle, Worker-`error`- oder
`UNBEKANNT`-Boardmeldungen erklären die hängenden Folgen.

**Interne Ursachen der Leerblockade:** inzwischen in
[PK-16c-entnahme-entwurf.md](PK-16c-entnahme-entwurf.md) auf dem Hauptbranch
geklärt. Für Ursachenanalyse und Folgemaßnahmen ist dieser Entwurf maßgeblich;
dieser Bericht hält die Live-Belege und deren Auswertungsgrenzen fest.

## Bildmessungen und 190-mm-Wirkung

Für alle 108 Vorher-/Nachher-Kamerapaare werden Graumittel/-median-Differenz,
mittlere absolute Differenz, Anteil mit maximaler Farbkanaldifferenz ≥25 sowie
Fenster-Phasenkorrelation bei halber Auflösung gemessen. Verschiebung wird in
Originalpixel zurückgerechnet. Diese Gesamtbildmessung wird von Darts, Licht und
Hintergrund beeinflusst; sie ist **keine physische Board-Lagebestimmung** und
keine Leerprüfung. Keine Bildkorrektur oder Parameterabstimmung erfolgt.

| Lauf/Kamera | Graumitteländerung min / median / max (0–255) | Phasenversatz Betrag median / max (px) |
|---|---|---|
| R1 S15 | −0,305 / −0,025 / 0,159 | 0,022 / 0,089 |
| R1 S16 | −0,480 / −0,149 / 0,071 | 0,025 / 0,103 |
| R1 S20 | −0,540 / 0,078 / 1,153 | 0,028 / 0,076 |
| R2 S15 | −0,487 / −0,094 / 0,123 | 0,019 / 0,123 |
| R2 S16 | −0,364 / −0,105 / 0,418 | 0,015 / 0,096 |
| R2 S20 | −0,574 / −0,056 / 0,284 | 0,028 / 0,205 |

Bei R1s belegtem Entnahmefehler b7/s11: Graumitteländerung S15/S16/S20
`+0,092 / −0,480 / −0,540`, Phasenversatzbetrag `0,089 / 0,103 / 0,076 px`,
Anteil Farbänderung ≥25 `2,015 / 2,984 / 2,497 %`.
Auch kleine globale Mittelwerte schließen lokale störende Änderungen nicht aus.
Die gespeicherte Anlaufkompensation meldet Drift gegen Kalibrierung
R1 `0,829 / 1,028 / 0,664 px`, R2 `0,513 / 0,909 / 0,581 px` (S15/S16/S20);
das ist kein neu gemessener Versatz zwischen Entnahmebildern.

Die reine geometrische Prüffläche wurde aus den gespeicherten Kalibrierungen und
Capture-Homographien nach dem bestehenden Kreis-/Horizontverfahren berechnet,
ohne den Detektor laufen zu lassen oder seine Parameter zu ändern. In beiden
Läufen ergeben sich für 1280×720 dieselben Flächen:

| Kamera | 190 mm, Pixel (% Bild) | historisch 350 mm, Pixel (% Bild) |
|---|---:|---:|
| S15 | 253711 (27,53 %) | 779529 (84,58 %) |
| S16 | 264908 (28,74 %) | 728497 (79,05 %) |
| S20 | 264205 (28,67 %) | 794808 (86,24 %) |

Kein Horizont-Vollbild-Fallback bei diesen Geometrien. Die 190-mm-Fläche lässt
viel Außenbereich weg; ob dadurch die damaligen Restabweichungen unter die
Leerschwelle gefallen wären, ist **nicht belegt**. Gegenvergleich der tatsächlichen
Leerprüfung wäre mangels gespeicherter Leerreferenz-/Entnahmefolge unvollständig.
Commit `4840fc6` entstand erst am 07.11. um **18:03:06 UTC**, nach dem letzten
Journalzeitpunkt 17:59:08.759. Beide `run.json` enthalten `git:null` und keinen
Laufzeitwert für den Leerradius. Ein Live-Nachweis der 190-mm-Wirkung oder die
exakte damals ausgeführte Konfiguration sind daher **nicht belegt**.

## Teststand und Übergabe

**22 synthetische Tests bestanden** mit vorhandener Hauptprojekt-Vision-venv,
`PYTHONPATH` auf diesen Worktree: Herkunftsklassen und Akzeptanzgrenzen,
Korrektur/Reset/Entfernen/Restore, Matchtrennung, doppelte Sequenzen/Dart-IDs,
Hashketten und kaputte JSON-Zeilen, ID-basierte Capturezuordnung, SQLite-WAL-Kopie
mit byteidentischen Originalen, Pfad-/Holdout-/Ausgabegrenzen, bekannte
Helligkeits-/Verschiebungsänderungen und LEER-Rückkehr gegenüber Bindungswiederholung.
Ursprüngliche RED-Phase: fehlendes Werkzeug; danach GREEN. Der Fixture-Zeilenumbruch wurde
für den Hashketten-Test explizit als Bytes festgelegt (Windows-CRLF war kein
Fehler der Originaljournale). Keine bestehende Testsuite oder Schwelle geändert.
Werkzeug auf dem gesamten freigegebenen Bestand wiederholt erfolgreich ausgeführt;
Umgebung und Werkzeug-SHA in `summary.json`. Keine Produktivtests beansprucht.

Reviewrunde 1: **NACHBESSERN** (ein hoher und zwei mittlere Befunde).
Nachbesserung: zunächst **11 neue Audit-Fälle rot, 11 Bestandstests grün**,
danach **22 grün**. Die neuen Fälle rufen `audit()` mit synthetischer SQLite-DB,
Spielbericht, hashverkettetem Journal und Capture-Manifest auf: vollständiger Bestand,
fehlendes Manifest, fehlender Bericht, Visit-/Run-/Binding-/Sequenz-/ID-Widerspruch,
Capture ohne Journal, automatischer DB-Dart ohne Capture und Mehrfachzuordnung.

Die Vorprüfung gleicht sämtliche Journal-`capture_ref`, Capture-Verzeichnisse und
Manifeste, automatische DB-Darts und erwartete Spielberichte ab. Run, Binding,
Sequenz, Capture-ID/Pfad und Visit-Kontext werden gegen vorhandene Belege geprüft.
Mehrfachzuordnung wird ausdrücklich gemeldet. Bei Fehlbeständen/Widersprüchen
schreibt das Werkzeug `summary.json` mit `status=error` und
`completeness.findings` samt Beleg und bricht vor der Zuordnung ab.
Keine Zeitnähe-Heuristik; fehlende Identitätsfelder werden nicht erfunden.
Der Echtlauf nach Nachbesserung bestätigt unverändert **36 Captures, 34 gewertete
Darts, Klassen 0 / 6 / 26 / 4**, `completeness.status=ok`, keine Befunde und
byteidentische Originalquellen. Unabhängiges Nachreview steht aus.

PK-16c-Folgemaßnahmen und interne Ursachen: siehe den oben verlinkten Entwurf
auf dem Hauptbranch. 190 mm benötigt weiterhin einen gesonderten Nachweis;
unabhängige Trefferwahrheit fehlt weiterhin. Review und Handoff-Pflege liegen
beim koordinierenden Manager.

Reviewrunde 2: **NACHBESSERN** (mittlerer Befund: laufübergreifender
Journal-`capture_ref` bei leerer Kandidatenliste still akzeptiert).
Zweite Nachbesserung: synthetischer Gegenfall über `audit()` reproduziert;
Rotphase **5 fehlgeschlagen, 24 bestanden** (einschließlich eines zunächst
zu streng angesetzten Tests für fehlenden Eingabekontext). Der Eingabekontext
der ersten Bindung fehlt auch in den Originaljournalen und bleibt optional;
dieser zusätzliche Test wurde durch den Fall eines fehlenden Referenzpfads ersetzt.
Abschluss **29 Tests bestanden**. Sieben zusätzliche Fälle prüfen R1-Verweis
auf R2 bei erhaltenem gültigem R1-Ausgabeverweis, unbekannte ID, widersprüchlichen
Pfad und fehlende Pflichtfelder (`run_id`, `binding`, `seq`, `path`).
Jede Journalreferenz muss innerhalb ihres Laufverzeichnisses liegen und genau
ein Manifest dieses Laufs treffen; alle fünf Identitätsangaben werden verpflichtend
verglichen. Leere und mehrdeutige Manifestkandidaten erzeugen jetzt einen Befund.
Die weiteren leeren Zuordnungen wurden geprüft: Captures ohne Journal sowie
automatische DB-Darts ohne bzw. mit mehreren Capturezuordnungen haben bereits
explizite Befunde. Ein Capture ohne DB-Dart ist zulässig (ungewertete Aufnahme).
Der abschließende Echtlauf bestätigt **36 Captures, 34 gewertete Darts,
Klassen 0 / 6 / 26 / 4**, `status=ok`, `completeness.status=ok`, keine Befunde
und byteidentische Originalquellen. Unabhängiges Review der zweiten Nachbesserung
steht aus. Nur Werkzeug, synthetische Testdatei und dieser Bericht geändert.
