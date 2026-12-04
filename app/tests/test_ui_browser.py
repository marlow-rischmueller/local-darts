"""PK-07: Browser-Prüfung mit Edge headless (Marker `browser`). Ohne Edge: skip."""
from __future__ import annotations

import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import zlib
from pathlib import Path

import pytest
from test_ui_flows import server as isolated_server  # noqa: F401

pytestmark = pytest.mark.browser

SIZES = [(1080, 1920), (1920, 1080), (3840, 2160), (2160, 3840), (1280, 720)]
SRC = Path(__file__).resolve().parents[1] / "src"
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


@pytest.fixture(scope="module")
def edge() -> str:
    # Sicherheitsstopp (04.12.2026): Edge mit frischem Profil ruft unter Windows LogonUser mit leerem Kennwort auf
    # (Ereignis 4625) und sperrte das Nutzerkonto. Nur nach ausdrücklicher Freigabe starten; Ersatz durch Firefox geplant.
    if os.environ.get("LOCALDARTS_ALLOW_CHROMIUM") != "1":
        pytest.skip("Edge-Start gesperrt (Windows-Kontosperre, siehe docs/DECISIONS.md E-144)")
    path = shutil.which("msedge") or next((p for p in EDGE_CANDIDATES if Path(p).is_file()), None)
    if path is None:
        pytest.skip("Edge nicht gefunden")
    return path


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    data = tmp_path_factory.mktemp("uidata")
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "localdarts.server", "--data-dir", str(data), "--port", str(port)],
        env={**os.environ, "PYTHONPATH": str(SRC)},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(base + "/api/health", timeout=0.5).read()
                break
            except Exception:
                if proc.poll() is not None:
                    pytest.fail("Server beendet")
                time.sleep(0.1)
        else:
            pytest.fail("Server startet nicht")
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()


def post(base: str, path: str, body: dict) -> dict:
    req = urllib.request.Request(
        base + path, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-LocalDarts": "1"},
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


@pytest.fixture(scope="module")
def match(server):
    st = post(server, "/api/matches", {
        "players": ["Annabelle", "Bernd", "Cleo"], "start_score": 501,
        "in_rule": "STRAIGHT", "out_rule": "DOUBLE", "legs_to_win_set": 1, "sets_to_win_match": 1,
    })
    r = post(server, f"/api/matches/{st['match_id']}/commands", {
        "type": "record_dart", "command_id": "ui-1", "visit_id": st["current_visit_id"],
        "segment": "T20", "source": "MANUELL",
    })
    return st["match_id"], r["state"]


def png_info(data: bytes) -> tuple[int, int, int]:
    """Breite, Höhe und Anzahl verschiedener Pixelwerte in einer Stichprobe (8 Bit RGB/RGBA)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat = 8, b""
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, inter = struct.unpack(">IIBBBBB", chunk)
            assert depth == 8 and inter == 0 and ctype in (2, 6), "PNG-Format nicht unterstützt"
        elif kind == b"IDAT":
            idat += chunk
        pos += 12 + n
    bpp = 3 if ctype == 2 else 4
    raw, stride = zlib.decompress(idat), w * bpp + 1
    prev, seen = bytearray(w * bpp), set()
    for y in range(h):
        f, line = raw[y * stride], bytearray(raw[y * stride + 1:(y + 1) * stride])
        for i in range(len(line)):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        if y % 16 == 0:
            seen.update(bytes(line[x * bpp:x * bpp + 3]) for x in range(0, w, 8))
    return w, h, len(seen)


def run_edge(edge: str, args: list[str], profile: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [edge, "--headless", "--disable-gpu", "--no-first-run", "--disable-extensions",
         f"--user-data-dir={profile}", "--virtual-time-budget=6000", *args],
        capture_output=True, timeout=120,
    )


@pytest.mark.parametrize("w,h", SIZES)
def test_reference_size_renders_players_and_rest(edge, server, match, tmp_path, w, h):
    mid, state = match
    url = f"{server}/alt?match={mid}"
    dump = run_edge(edge, [f"--window-size={w},{h}", "--dump-dom", url], tmp_path / "p1")
    dom = dump.stdout.decode("utf-8", "replace")
    (tmp_path / f"dom_{w}x{h}.html").write_text(dom, encoding="utf-8")
    assert dump.returncode == 0, dump.stderr.decode("utf-8", "replace")[-500:]
    for name in ("Annabelle", "Bernd", "Cleo"):
        assert name in dom, name
    assert str(state["scores"]["Annabelle"]) in dom  # 441 nach T20
    assert "501" in dom
    assert "<script>" not in dom.replace("<script></script>", "")

    shot = tmp_path / f"shot_{w}x{h}.png"
    run_edge(edge, [f"--window-size={w},{h}", f"--screenshot={shot}", url], tmp_path / "p2")
    assert shot.is_file() and shot.stat().st_size > 2000
    sw, sh, distinct = png_info(shot.read_bytes())
    assert sw == w and 0.9 * h <= sh <= h
    assert distinct > 3, "Screenshot ist leer oder einfarbig"


def test_checkout_hint_is_rendered_for_active_player(edge, isolated_server, tmp_path):
    """PK-18c: Rest 121 im Double-Out-Spiel zeigt einen Checkout-Vorschlag, Rest 301 keinen."""
    server = isolated_server
    st = post(server, "/api/matches", {
        "players": ["Solo"], "start_score": 301, "in_rule": "STRAIGHT", "out_rule": "DOUBLE",
        "legs_to_win_set": 1, "sets_to_win_match": 1,
    })
    mid = st["match_id"]
    url = f"{server}/alt?match={mid}"
    dom = run_edge(edge, ["--window-size=1920,1080", "--dump-dom", url], tmp_path / "c0").stdout.decode("utf-8", "replace")
    assert "Checkout:" not in dom
    for i, seg in enumerate(("T20", "T20", "T20")):
        r = post(server, f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": f"co-{i}", "visit_id": st["current_visit_id"],
            "segment": seg, "source": "MANUELL",
        })
    post(server, f"/api/matches/{mid}/commands", {
        "type": "manual_next", "command_id": "co-next", "visit_id": st["current_visit_id"],
    })
    dom = run_edge(edge, ["--window-size=1920,1080", "--dump-dom", url], tmp_path / "c1").stdout.decode("utf-8", "replace")
    assert 'data-checkout="T17 T10 D20"' in dom and "Checkout: T17 T10 D20" in dom
