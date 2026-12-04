"""U-Neu: Auslieferung unter / und /neu und statische Sicherheitsregeln für static/neu/."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from test_server_support import CSP, client, clock  # noqa: F401

STATIC = Path(__file__).resolve().parents[1] / "src" / "localdarts" / "server" / "static"
NEU = STATIC / "neu"
NEU_JS = sorted(NEU.glob("*.js"))


@pytest.mark.parametrize("path", ["/", "/neu"])
def test_neu_route_serves_new_index(client, path):
    resp = client.get(path)
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert resp.headers["content-security-policy"] == CSP
    assert resp.content == (NEU / "index.html").read_bytes()


def test_alt_route_serves_old_index(client):
    resp = client.get("/alt")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert resp.headers["content-security-policy"] == CSP
    assert resp.content == (STATIC / "index.html").read_bytes()


def test_neu_html_has_no_inline_code():
    html = (NEU / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<html[^>]*\blang="de"', html)
    assert re.search(r'<meta[^>]*name="viewport"', html)
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.S | re.I):
        assert re.search(r"\bsrc=", m.group(1)) and 'type="module"' in m.group(1)
        assert m.group(2).strip() == ""
    assert not re.search(r"<style\b|\sstyle\s*=|\son[a-z]+\s*=|javascript:", html, re.I)


@pytest.mark.parametrize("path", NEU_JS, ids=lambda p: p.name)
def test_neu_js_avoids_unsafe_dom_apis(path):
    js = path.read_text(encoding="utf-8")
    assert not re.search(r"\.innerHTML\s*=|\.outerHTML\s*=", js)
    assert not re.search(r"\beval\s*\(|new Function\s*\(", js)
    assert not re.search(r"setAttribute\(\s*['\"]style", js)
    assert not re.search(r"\sstyle\s*=\s*\\?['\"]", js)


@pytest.mark.parametrize("path", NEU_JS, ids=lambda p: p.name)
def test_neu_js_imports_stay_local(path):
    js = path.read_text(encoding="utf-8")
    for spec in re.findall(r"""^\s*import\b[^'"]*['"]([^'"]+)['"]""", js, re.M):
        assert spec.startswith("./") or spec.startswith("../"), spec
        assert (path.parent / spec).resolve().is_file(), spec


def test_neu_shows_no_certainty_labels():
    """E-135: keine Sicher/Unsicher-Anzeige in der neuen Oberfläche."""
    for path in [*NEU_JS, NEU / "index.html"]:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"\b(SICHER|UNSICHER|[Uu]nsicher)\b", text), path.name
