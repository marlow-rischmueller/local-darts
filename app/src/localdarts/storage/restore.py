"""Offline-Restore mit derselben exklusiven Sperre wie der Server."""

import argparse
import os
from pathlib import Path
import sys

from localdarts.server.data_dir_lock import lock_data_dir

from .backup import BACKUP_DIR, _refuse_manual_restore_destination, recover_interrupted_restore, restore_backup
from .store import StorageError


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m localdarts.storage.restore")
    parser.add_argument("generation", type=Path, nargs="?", help="Pfad oder Name einer lokalen Generation")
    parser.add_argument("--data-root", type=Path, help="Datenstamm zur Vorgabe des Serverordners")
    parser.add_argument("--data-dir", type=Path, help="Serverordner mit localdarts.db")
    parser.add_argument("--overwrite", action="store_true", help="Bestand nach geprüfter Vorsicherung ersetzen")
    parser.add_argument("--recover", action="store_true", help="Unterbrochenen Restore zurückbauen")
    args = parser.parse_args()
    if args.recover == (args.generation is not None):
        parser.error("Entweder eine Generation oder --recover angeben.")

    root = (args.data_root or args.data_dir
            or Path(os.environ.get("LOCALDARTS_DATA_DIR") or Path.home() / "LocalDartsData"))
    target = (args.data_dir or root / "live501" / "app").resolve(strict=False)
    backup_dir = target / BACKUP_DIR
    try:
        _refuse_manual_restore_destination(target)
        with lock_data_dir(target):
            if args.recover:
                recovery = recover_interrupted_restore(target)
                print("Restore zurückgebaut." if recovery.recovered else "Kein Restore-Journal vorhanden.")
                return 0
            generation = args.generation
            if len(generation.parts) == 1 and generation.name.startswith("backup-"):
                generation = backup_dir / generation.name
            result = restore_backup(generation, target, overwrite=args.overwrite,
                                    safety_dir=backup_dir, allow_local_backups=True)
    except (StorageError, OSError) as exc:
        print(f"Restore abgebrochen: {exc}", file=sys.stderr)
        return 1
    print(f"Datenbank wiederhergestellt: {result.db_path}")
    print(f"Nebendateien zur manuellen Übernahme: {result.files_dir}")
    if result.previous_backup:
        print(f"Sicherheitskopie: {result.previous_backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
