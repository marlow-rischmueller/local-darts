"""Manueller Transfer von Sicherungen, Captures und Datensätzen mit SHA-256-Objekten."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
from tempfile import TemporaryDirectory

from localdarts.server.data_dir_lock import lock_data_dir
from localdarts.server.backups import backup_extras
from localdarts.server.settings import Settings

from . import backup
from .backup_paths import is_link, plain_path, tree_files
from .store import StorageError

_MANIFEST = "manifest.json"
_OBJECTS = "objects"
_HASH = re.compile(r"[0-9a-f]{64}")


@dataclass
class Archive:
    tip: dict | None = None
    count: int = 0
    objects: dict[str, Path] = field(default_factory=dict)
    generations: dict[str, dict] = field(default_factory=dict)
    captures: dict[str, dict] = field(default_factory=dict)
    datasets: dict[str, dict] = field(default_factory=dict)

    def check_object(self, metadata: dict) -> Path:
        digest, size = metadata["sha256"], metadata["size"]
        path = self.objects.get(digest)
        if path is None or type(size) is not int or path.stat().st_size != size:
            raise backup.BackupError(f"SHA256-Objekt fehlt oder Größe weicht ab: {digest}")
        return path


def _version_file(path: Path) -> dict:
    before = path.lstat()
    if is_link(before) or not stat.S_ISREG(before.st_mode):
        raise backup.BackupError(f"Keine reguläre Datei: {path}")
    digest = backup._sha256(path)
    after = path.stat()
    if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
        raise backup.BackupError(f"Quelldatei während des Lesens verändert: {path}")
    return {"sha256": digest, "size": before.st_size}


def _read_archive(destination: Path) -> Archive:
    destination = plain_path(destination)
    archive = Archive()
    for index, directory in enumerate(sorted(destination.glob("transfer-*")), 1):
        if directory.name != f"transfer-{index:08d}":
            raise backup.BackupError(f"Unbekannte Generation oder Lücke: {directory.name}")
        try:
            plain_path(directory / _MANIFEST)
            raw = (directory / _MANIFEST).read_bytes()
            index_data = json.loads(raw)
            if (index_data["format"] != 1 or index_data["name"] != directory.name
                    or index_data["previous"] != archive.tip
                    or index_data[backup.SELF_HASH_KEY] != backup._self_hash(index_data)):
                raise backup.BackupError("Manifest oder Vorgängerverweis stimmt nicht")
            object_dir = directory / _OBJECTS
            plain_path(object_dir)
            own_objects = set()
            for obj in object_dir.iterdir():
                if (not _HASH.fullmatch(obj.name) or obj.name in archive.objects
                        or _version_file(obj)["sha256"] != obj.name):
                    raise backup.BackupError(f"SHA256-Objekt ungültig: {obj.name}")
                archive.objects[obj.name] = obj
                own_objects.add(obj.name)

            referenced = set()
            for entry in index_data["generations"]:
                name, files = entry["name"], entry["files"]
                if (not backup._safe_name(name) or not name.startswith("backup-")
                        or name in archive.generations):
                    raise backup.BackupError(f"Unerwarteter Generationsname: {name}")
                manifest = json.loads(archive.check_object(files[_MANIFEST]).read_bytes())
                problems: list[str] = []
                backup._check_manifest_fields(manifest, problems)
                expected = dict(files)
                del expected[_MANIFEST]
                if problems or manifest["files"] != expected or backup.DB_NAME not in expected:
                    raise backup.BackupError(f"PK-09-Manifest stimmt nicht: {name}")
                for relative, metadata in files.items():
                    if relative != _MANIFEST and not backup._safe_rel(
                            relative, nested=manifest["format_version"] == backup.TREE_FORMAT_VERSION):
                        raise backup.BackupError(f"Ungültiger Generationspfad: {relative}")
                    archive.check_object(metadata)
                    referenced.add(metadata["sha256"])
                archive.generations[name] = files

            for section, prior in (("captures", archive.captures), ("datasets", archive.datasets)):
                for entry in index_data.get(section, []):
                    relative = entry["path"]
                    if not all(map(backup._safe_name, relative.split("/"))):
                        raise backup.BackupError(f"Ungültiger Pfad in {section}: {relative}")
                    archive.check_object(entry)
                    prior[relative] = {"sha256": entry["sha256"], "size": entry["size"]}
                    referenced.add(entry["sha256"])
            if not own_objects <= referenced:
                raise backup.BackupError("Nicht zugeordnete SHA256-Objekte")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise backup.BackupError(f"{directory.name}: {exc}") from exc
        archive.tip = {"name": directory.name, "sha256": hashlib.sha256(raw).hexdigest()}
        archive.count = index
    return archive


def _generation_files(path: Path, manifest: dict | None = None) -> dict:
    if manifest is None:
        manifest, problems = backup._manifest_check(path)
        if problems or manifest is None:
            raise backup.BackupError(f"Lokale Generation defekt: {path.name}. {'; '.join(problems)}")
    raw = (path / _MANIFEST).read_bytes()
    if json.loads(raw) != manifest:
        raise backup.BackupError(f"Manifest während des Transfers verändert: {path.name}")
    return manifest["files"] | {_MANIFEST: {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}}


def _copy_checked(source: Path, destination: Path, metadata: dict) -> None:
    source = plain_path(source)
    shutil.copyfile(source, destination)
    backup._fsync_file(destination)
    if _version_file(destination) != metadata:
        raise backup.BackupError(f"SHA256 der Kopie weicht ab: {source}")


def _publish_transfer(data_root: Path, destination: Path, archive: Archive,
                      fresh: backup.BackupResult | None = None) -> bool:
    sources = plain_path(data_root / backup.BACKUP_DIR)
    new_generations = []
    blocks: dict[str, tuple[Path, dict]] = {}

    def require_object(path: Path, metadata: dict) -> None:
        digest = metadata["sha256"]
        if digest in archive.objects:
            archive.check_object(metadata)
        else:
            blocks.setdefault(digest, (path, metadata))

    def add_generation(generation: Path, files: dict) -> None:
        new_generations.append({"name": generation.name, "files": files})
        for relative, metadata in files.items():
            require_object(generation / relative, metadata)

    for generation in sorted(sources.glob("backup-*")):
        if generation.name in archive.generations:
            manifest = generation / _MANIFEST
            plain_path(manifest)
            if archive.generations[generation.name][_MANIFEST] != _version_file(manifest):
                raise backup.BackupError(f"Lokales Manifest wurde nach dem Transfer verändert: {generation.name}")
            continue
        add_generation(generation, _generation_files(generation))
    if fresh is not None:
        if fresh.path.name in archive.generations or (sources / fresh.path.name).exists():
            raise backup.BackupError(f"Name des neuen Snapshots bereits vergeben: {fresh.path.name}")
        add_generation(fresh.path, _generation_files(fresh.path, fresh.manifest))

    def files_since(directory: Path, prior: dict) -> list[dict]:
        directory = plain_path(directory)
        rows = []
        for path in tree_files(directory) if directory.exists() else ():
            relative = path.relative_to(directory).as_posix()
            if not all(map(backup._safe_name, relative.split("/"))):
                raise backup.BackupError(f"Ungültiger Pfad in {directory.name}: {relative}")
            metadata = _version_file(path)
            if prior.get(relative) != metadata:
                rows.append({"path": relative, **metadata})
                require_object(path, metadata)
        return rows

    new_captures = files_since(data_root / "live501" / "captures", archive.captures)
    new_datasets = files_since(data_root / "datasets", archive.datasets)
    if not (new_generations or new_captures or new_datasets):
        return False

    name = f"transfer-{archive.count + 1:08d}"
    manifest = {"format": 1, "name": name, "previous": archive.tip,
                "generations": new_generations, "captures": new_captures, "datasets": new_datasets}
    manifest[backup.SELF_HASH_KEY] = backup._self_hash(manifest)
    with TemporaryDirectory(prefix=".pending-transfer-", dir=destination) as temporary:
        staged = Path(temporary)
        objects = staged / _OBJECTS
        objects.mkdir()
        for digest, (source, metadata) in blocks.items():
            _copy_checked(source, objects / digest, metadata)
        index = staged / _MANIFEST
        index.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        backup._fsync_file(index)
        backup._fsync_dir(objects)
        backup._fsync_dir(staged)
        staged.rename(destination / name)
        backup._fsync_dir(destination)
    print(f"{name}: {len(new_generations)} Generation(en), {len(new_captures)} Capture-Datei(en), "
          f"{len(new_datasets)} Dataset-Datei(en), {len(blocks)} neue SHA256-Objekte.")
    return True


def _disjoint(first: Path, second: Path) -> None:
    first, second = first.resolve(strict=False), second.resolve(strict=False)
    if first.is_relative_to(second) or second.is_relative_to(first):
        raise backup.BackupError(f"Quelle und Ziel überlappen: {first} / {second}")


def _extract(archive: Archive, generation: str, output: Path) -> Path:
    files = archive.generations.get(generation)
    if files is None:
        raise backup.BackupError(f"Generation nicht im Archiv: {generation}")
    target = output / generation
    if os.path.lexists(target):
        raise backup.BackupError(f"Zielgeneration existiert: {target}")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".pending-extract-", dir=output) as temporary:
        staged = Path(temporary)
        for relative, metadata in files.items():
            copy = staged / relative
            copy.parent.mkdir(parents=True, exist_ok=True)
            _copy_checked(archive.objects[metadata["sha256"]], copy, metadata)
        verdict = backup.verify_backup(staged)
        if not verdict.ok:
            raise backup.BackupError("Extrahierte Generation defekt: " + "; ".join(verdict.problems))
        staged.rename(target)
    return target


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("transfer", "verify"))
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--extract-generation")
    parser.add_argument("--extract-to", type=Path)
    args = parser.parse_args()
    if bool(args.extract_generation) != bool(args.extract_to) or (args.extract_to and args.mode != "verify"):
        parser.error("Extraktion erfordert verify, --extract-generation und --extract-to.")

    try:
        destination = plain_path(args.destination)
        data_root = Path(os.path.abspath(args.data_root))
        if args.mode == "transfer":
            data_root = plain_path(data_root)
        _disjoint(data_root, destination)
        if args.mode == "transfer":
            if not data_root.is_dir():
                raise backup.BackupError(f"Datenstamm fehlt: {data_root}")
            with lock_data_dir(destination, name="transfer.lock"):
                archive = _read_archive(destination)
                data_dir = data_root / "live501" / "app"
                settings = Settings(data_dir, data_root=data_root)
                with TemporaryDirectory(prefix="localdarts-transfer-") as temporary:
                    fresh = backup.create_backup(data_dir / backup.DB_NAME, Path(temporary).resolve(strict=False),
                                                 now=datetime.now(), reason="manual-transfer",
                                                 extra_files=lambda: backup_extras(settings))
                    _publish_transfer(data_root, destination, archive, fresh)
        else:
            archive = _read_archive(destination)
            if not archive.count:
                raise backup.BackupError("Keine abgeschlossene Übertragung gefunden.")
            print(f"SHA256 geprüft: {archive.count} Übertragung(en), {len(archive.objects)} Objekte.")
            if args.extract_to:
                output = plain_path(args.extract_to)
                _disjoint(output, destination)
                _disjoint(output, data_root)
                print(f"Generation extrahiert: {_extract(archive, args.extract_generation, output)}")
    except (OSError, StorageError, ValueError) as exc:
        print(f"Sicherungsarchiv: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
