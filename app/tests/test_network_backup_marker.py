"""Vollständigkeit benötigt einen vollständig geschriebenen Abschluss mit passender Anzahl."""
from hashlib import sha256

import pytest

from localdarts.storage import network_backup


@pytest.mark.parametrize("suffix", [
    b"", b"# VOLLST", b"# VOLLSTAENDIG 1\n",
    "# VOLLSTÄNDIG 0\n".encode(), "# VOLLSTÄNDIG 2\n".encode(),
    "# VOLLSTÄNDIG 1".encode(), "# VOLLSTÄNDIG 1\nRest".encode(),
])
def test_truncated_or_inconsistent_marker_is_incomplete(tmp_path, suffix):
    line = f'{sha256(b"data").hexdigest()}  backup-a/localdarts.db\n'.encode()
    (tmp_path / "FERTIG.sha256").write_bytes(line + suffix)
    assert network_backup.is_complete(tmp_path) is False


def test_every_truncated_prefix_is_incomplete(tmp_path):
    content = (f'{sha256(b"data").hexdigest()}  backup-a/localdarts.db\n'
               "# VOLLSTÄNDIG 1\n").encode()
    marker = tmp_path / "FERTIG.sha256"
    assert network_backup.is_complete(tmp_path) is False
    for length in range(len(content)):
        marker.write_bytes(content[:length])
        assert network_backup.is_complete(tmp_path) is False, length
    marker.write_bytes(content)
    assert network_backup.is_complete(tmp_path) is True


@pytest.mark.parametrize("entry", ["falsch", "# Kommentar", "a" * 64 + "  ../outside",
                                  "a" * 64 + "  /outside"])
def test_invalid_hash_entries_are_incomplete(tmp_path, entry):
    (tmp_path / "FERTIG.sha256").write_text(entry + "\n# VOLLSTÄNDIG 1\n", encoding="utf-8")
    assert network_backup.is_complete(tmp_path) is False


def test_duplicate_entries_are_incomplete(tmp_path):
    line = f'{sha256(b"data").hexdigest()}  backup-a/localdarts.db\n'
    (tmp_path / "FERTIG.sha256").write_text(line * 2 + "# VOLLSTÄNDIG 2\n", encoding="utf-8")
    assert network_backup.is_complete(tmp_path) is False
