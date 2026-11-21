# Git-Metadaten beim Live-Start (PK-18g, E-61 Phase 1.1)

`CaptureStore` ermittelt den Softwarestand für `run.json` ausschließlich durch
Dateilesung, ohne Git-Prozess. `git` ist entweder `null` oder:

```json
{"commit": "<40- oder 64-stellige hexadezimale Commit-ID>", "source": "git_files"}
```

`dirty` entfällt ausschließlich bei diesen Live-Metadaten: HEAD und Referenzen
belegen einen Commit, aber keine unveränderte Arbeitskopie. Ein fehlendes Feld ist
kein Nachweis eines sauberen Arbeitsverzeichnisses. Recorder, Datensatzwerkzeuge und
Auswertung behalten ihren bisherigen Vertrag `{"commit": "…", "dirty": true/false}`
bzw. den bestehenden Rückfall bei nicht verfügbaren Git-Metadaten.

Der Leser sucht ab dem eigenen Modul (unabhängig vom Arbeitsverzeichnis) das nächste
`.git`. Unterstützt sind Git-Verzeichnisse, `.git`-Dateien mit `gitdir:`, relative
und absolute Verweise, `commondir` bei Worktrees, losgelöster HEAD, direkte
Ref-Dateien und `packed-refs`. SHA-1 und SHA-256 werden akzeptiert. Es gibt keine
Unterprozesse, Wiederholungen, rekursiven symbolischen Referenzen oder Indexscans.
Der Dateityp und die Größe (höchstens 1 MiB) werden mit `fstat` am geöffneten Handle
geprüft; tatsächliche Leseoperationen sind ebenfalls begrenzt. Auf POSIX wird mit
`O_NONBLOCK` und `O_NOFOLLOW` geöffnet, soweit verfügbar, damit ein Austausch gegen
eine FIFO oder einen Symlink nicht zu einem blockierenden Öffnen führt. Windows
nutzt normales Öffnen mit anschließender Handle-Prüfung. Fehlende, beschädigte, zu große oder nicht
lesbare benötigte Metadaten ergeben `null`. Reftable-Repositories sind nicht
unterstützt und liefern ohne passende Ref-Dateien ebenfalls `null`.

Git- und Common-Verzeichnis werden jeweils per `realpath` aufgelöst. `gitdir` und
`commondir` dürfen dabei auf externe Worktree-Verzeichnisse zeigen. Ref-Dateien und
`packed-refs` werden nur gelesen, wenn ihr aufgelöstes Ziel innerhalb der jeweiligen
Grenze liegt; Symlinks/Junctions nach außerhalb ergeben `null`. Die Ref-Prüfung
folgt den Git-Kernregeln statt einer ASCII-Whitelist; Unicode und `+` sind erlaubt.
Die Pfadprüfung ist keine atomare Absicherung gegen gleichzeitigen Austausch
übergeordneter Verzeichnisse während des anschließenden Zugriffs.

Der simulierte Starttest verlangt unverändert `hello` und Bereitschaft jeweils
innerhalb von drei Sekunden ab Workerstart. Die äußere Grenze einschließlich
Interpreterstart, Imports und Shutdown beträgt 15 Sekunden.

Die übrigen Werkzeuge nutzen weiterhin Git, jetzt mit einer gemeinsamen Frist von
5 Sekunden für `rev-parse` und `status`. Standardinput ist `DEVNULL`, Fehlerausgabe
wird verworfen, Standardausgabe landet in einer temporären Datei (höchstens 1 MiB
wird ausgewertet). Damit hält kein Enkel durch eine geerbte Pipe den Aufrufer fest.
Unter Windows startet der Prozess ohne Konsole und mit `close_fds=True`, zunächst
angehalten. Vor dem Fortsetzen wird er einem Job mit `KILL_ON_JOB_CLOSE` zugeordnet;
beim Rücksprung oder Fehler wird der gesamte Job beendet. Die Fortsetzung verwendet
`NtResumeProcess` aus der Windows-Systembibliothek. Kann der Job nicht angelegt,
zugeordnet oder fortgesetzt werden, entfällt die optionale Git-Angabe. Unter POSIX
wird eine eigene Prozessgruppe beim Abschluss beendet. Die Ausgabeformate bleiben
unverändert. PATH wird explizit aufgelöst, sodass unter Windows auch Git-Skripte
über PATHEXT auffindbar sind.

Grenzen: Dateilesung ist keine atomare Git-Momentaufnahme; ein gleichzeitiger
Checkout kann veraltete oder nicht verfügbare Metadaten ergeben. Die Commit-ID
belegt keine unveränderte Arbeitskopie. Betriebssystem-/Dateisystemstillstand kann
auch einen begrenzten lokalen Dateizugriff verzögern; eine harte Echtzeitgarantie
für defekte Datenträger oder Netzwerkpfade gibt es nicht. Die Prozessfrist beginnt
vor der ersten Abfrage; Betriebssystem-Prozesserzeugung und Aufräumen benötigen
zusätzlich Zeit. Der Regressionstest erlaubt insgesamt 7 Sekunden. POSIX-Verhalten
ist in dieser Windows-Session nicht ausgeführt. Keine Hardwarefreigabe oder
unabhängige Reviewfreigabe ist mit dieser Implementierung verbunden.
