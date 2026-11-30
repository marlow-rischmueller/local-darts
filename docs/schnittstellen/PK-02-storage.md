# PK-02 Schnittstelle Persistenz (Version 1)

Paket `localdarts.storage`. Nur Python-Standardbibliothek (`sqlite3`). Quelle: Vertrag 04 §1–3, Fälle SYS-01, SYS-02, SYS-03, DATA-BASE-001/002. Der Spielkern `localdarts.game` bleibt frei von I/O.

```python
class StorageError(Exception)          # Schreiben nicht bestätigt
class CorruptDatabaseError(StorageError)

class EventStore:
    def __init__(self, path: Path)     # öffnet oder legt an; WAL, synchronous=FULL, foreign_keys=ON
    def close(self) -> None
    def create_match(self, config: MatchConfig, events: Sequence[Event]) -> None
    def append(self, match_id: str, events: Sequence[Event], *, match_status: MatchStatus | None = None) -> None
    def load_events(self, match_id: str) -> tuple[Event, ...]
    def load_match(self, match_id: str) -> Match
    def unfinished_matches(self) -> tuple[str, ...]
    def load_unfinished_matches(self) -> dict[str, Match | None]
    def list_matches(self) -> tuple[MatchSummary, ...]
    def schema_version(self) -> int

class GameSession:
    """Verbindet einen Match mit dem Store. Bestätigung erst nach erfolgreichem Commit."""
    def __init__(self, store: EventStore, match: Match)
    @classmethod
    def start(cls, store, config, at) -> GameSession
    @classmethod
    def resume(cls, store, match_id, at) -> GameSession    # Modus RECOVERY_PRUEFUNG
    def handle(self, command) -> Outcome
    def state(self) -> MatchView
    @property
    def write_failed(self) -> bool
```

## Regeln
- Tabellen `schema_meta`, `matches`, `events`. `events` ist append-only: Datenbank-Trigger weisen `UPDATE` und `DELETE` ab. Primärschlüssel `(match_id, seq)`.
- `append` läuft in genau einer Transaktion. `append` mit schon vorhandener `seq` schlägt fehl, ohne etwas zu schreiben.
- Ein Commit gilt erst nach `COMMIT` als bestätigt. Dart und Visit-Abschluss liegen im selben `append`.
- `GameSession.handle` ist die einzige Schreibstelle: Es prüft das Kommando an einer Kopie des Zustands und übernimmt die Events in den Live-Zustand **erst nach** erfolgreichem Commit. Schlägt der Commit fehl: `Outcome.status == "NOT_SAVED"`, Zustand unverändert, `write_failed=True`. Bis zu einem erfolgreichen `store`-Probelauf werden automatische Kommandos abgewiesen, manuelle ebenfalls (Vertrag 04 §3).
- `DUPLICATE`-Ergebnisse ändern nichts. Audit-Events werden wie andere Events gespeichert.
- `resume` setzt den Modus auf `RECOVERY_PRUEFUNG` über ein reguläres `SetMode`-Kommando und zeigt vorläufige Darts unverändert.
- Keine stillen Reparaturen: Fehlt eine `seq` oder ist die Datei beschädigt, `CorruptDatabaseError`. `PRAGMA integrity_check` beim Öffnen.
- Pfade kommen immer vom Aufrufer; kein fest codierter Datenpfad. Ein Datenstamm innerhalb eines Git-Repositorys wird abgelehnt, außer `allow_in_repo=True` (nur Tests).
- Zeitangaben stammen aus dem Kommando (`at`), nie aus der Datenbank.

## Festlegungen des Managers (05.11.2026)
- Konstruktor `EventStore(path, allow_in_repo=False)`. Datenstamm im Git-Repo, doppelte `seq`, unbekannte `match_id` und geschlossener Store lösen `StorageError` aus.
- Nach einem Schreibfehler prüft jedes `handle` zuerst den Store (Probeschreiben in einer zurückgerollten Transaktion). Gelingt das, wird `write_failed` falsch und das Kommando normal verarbeitet; sonst `NOT_SAVED` ohne Wirkung. Dieselbe `command_id` darf danach `ACCEPTED` werden.
- `GameSession` fängt `StorageError`, `sqlite3.Error` und `OSError` ab und liefert `NOT_SAVED`.
- `EventStore` nutzt `sqlite3.connect` über das Modul, damit Fehlerinjektion greift.
- `unfinished_matches` schließt `BEENDET` und `ABGEBROCHEN` aus. Eine Lücke in `seq` löst spätestens beim Laden `CorruptDatabaseError` aus.
- `resume` erhöht `revision` regulär über `SetMode`.

## Nachtrag Version 2 (Nachbesserung nach Review 1, 05.11.2026)
- `resume` löst `StorageError` aus, wenn der Wechsel nach `RECOVERY_PRUEFUNG` nicht gespeichert werden konnte; es entsteht keine Sitzung.
- Zusätzlicher Trigger `events_no_replace` (`BEFORE INSERT`) weist eine vorhandene `(match_id, seq)` ab, auch bei `INSERT OR REPLACE` über fremde Verbindungen. Schema-Version bleibt 1 (keine produktiven Daten); fehlt der Trigger, gilt die Datei als beschädigt.
- Das Schema wird nur in einer leeren Datei angelegt. Bei vorhandenen Anwendungstabellen mit fehlender Struktur (z. B. `schema_meta`) folgt `CorruptDatabaseError`.
- Fehlerklassifikation über `sqlite_errorname`: nur `NOTADB`, `CORRUPT*` und (beim Öffnen) Schemafehler (`SQLITE_ERROR`) ergeben `CorruptDatabaseError`; BUSY, LOCKED, FULL, READONLY, IOERR, CANTOPEN u. a. ergeben `StorageError`.
- `GameSession.__init__` baut eine unabhängige Instanz über `Match.replay(match.events)`; die Referenz des Aufrufers ist entkoppelt.
- Kein `deepcopy`: unter dem Sitzungslock läuft `handle` auf dem Live-`Match`, danach `append`. Scheitert das Speichern, wird der Live-Zustand per `Match.replay` aus dem Store, sonst aus der vorher gesicherten Eventfolge neu aufgebaut. `DUPLICATE` oder fehlende neue Events schreiben nichts. `state()` und `events` nutzen denselben Lock.
- Bare-Repositories (`HEAD`, `objects`, `refs` im selben Verzeichnis) zählen als Git-Repository.
- `append(match_id, [])` prüft Store-Zustand und Match-Existenz (`StorageError`).
- Review 2: Scheitert `ROLLBACK`, wird die Verbindung geschlossen und neu geöffnet; gelingt das nicht, bleibt der Store unbrauchbar (`StorageError`). `GameSession` baut den Live-Zustand ausschließlich aus den vor dem Kommando gesicherten, bestätigten Events neu auf, nie aus einer offenen Transaktion.
- `_transaction()` und `probe()` nutzen dieselbe Fehlerklassifikation (`SQLITE_CORRUPT`/`NOTADB` gleich `CorruptDatabaseError`). `GameSession` behandelt das wie `NOT_SAVED` mit `write_failed`, bleibt aber bis zum Neustart gesperrt.
- Beim Öffnen werden Spalten, Typen und Primärschlüssel aller Tabellen per `PRAGMA table_info` geprüft; Abweichung gleich `CorruptDatabaseError`.
- Review 3 (ersetzt die Neuverbindung aus Review 2): Es gibt keine Neuverbindung. Scheitert `ROLLBACK`, wird der Store dauerhaft gesperrt (`_poisoned`, Ursache gemerkt), die Verbindung bestmöglich geschlossen (Fehler dabei nur vermerkt, Bereinigung bei `close()` erneut). Jede weitere Operation einschließlich `probe()` löst `StorageError` aus, bei Korruption `CorruptDatabaseError`. `GameSession` liefert dann dauerhaft `NOT_SAVED` (`write_failed` bleibt wahr) bis zum Prozessneustart; SQLite/WAL stellt dabei den letzten bestätigten Stand her.

## U1 – Abschlussvermerke nach E-97

`GameSession` übergibt beim Speichern den Spielstatus nach dem Kommando. Bei `BEENDET` und `ABGEBROCHEN` speichert
`append` die letzte Ereignissequenz in `schema_meta` in derselben Transaktion wie die Ereignisse. Der Vermerk gilt
genau bei Gleichheit mit der letzten Sequenz. Das schließt nach Spielende gespeicherte Ablehnungen ein.
`load_unfinished_matches` lädt Partien ohne gültigen Vermerk bei Bedarf, trägt erkannte Abschlüsse nach und liefert
für nicht abspielbare Partien `None`. `unfinished_matches` liefert die IDs dieser offenen und unklaren Partien.
