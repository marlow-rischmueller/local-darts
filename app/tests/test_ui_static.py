"""PK-07: statische Prüfungen der TV-Oberfläche und Auslieferung über die App."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from test_server_support import CSP, client, clock, external_urls  # noqa: F401

STATIC = Path(__file__).resolve().parents[1] / "src" / "localdarts" / "server" / "static"
REQUIRED = ["index.html", "app.css", "app.js", "logic.js", "board.js", "correction.js", "confirmation.js", "confirmation_ui.js"]


def read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def all_files() -> list[Path]:
    return [p for p in STATIC.rglob("*") if p.is_file()]


@pytest.mark.parametrize("name", REQUIRED)
def test_required_files_exist(name):
    assert (STATIC / name).is_file()


def test_html_language_and_viewport():
    html = read("index.html")
    assert re.search(r'<html[^>]*\blang="de"', html)
    assert re.search(r'<meta[^>]*name="viewport"', html)


def test_no_external_urls():
    assert all_files()
    for p in all_files():
        assert external_urls(p.read_text(encoding="utf-8")) == [], p.name


def test_no_inline_script_and_no_inline_style_attributes():
    html = read("index.html")
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.S | re.I):
        assert re.search(r"\bsrc=", m.group(1)), "Inline-Skript"
        assert m.group(2).strip() == ""
    assert not re.search(r"<style\b", html, re.I)
    assert not re.search(r"\sstyle\s*=", html, re.I)
    assert not re.search(r"\son[a-z]+\s*=", html, re.I)
    assert not re.search(r"javascript:", html, re.I)


@pytest.mark.parametrize("name", ["app.js", "logic.js", "correction.js", "confirmation.js", "confirmation_ui.js"])
def test_no_eval_or_style_injection_in_js(name):
    js = read(name)
    assert not re.search(r"\beval\s*\(", js)
    assert not re.search(r"\bnew\s+Function\b", js)
    assert not re.search(r"""set(Timeout|Interval)\s*\(\s*["'`]""", js)
    assert not re.search(r"""setAttribute\(\s*["']style["']""", js)
    assert not re.search(r"\.cssText\b", js)
    assert not re.search(r"\.innerHTML\s*=", js)
    assert not re.search(r"\bdocument\.write\b", js)


def test_logic_js_is_dom_free_with_required_exports():
    js = read("logic.js")
    for fn in ("viewModel", "segmentFromInput", "newCommand", "nextPollDelay"):
        assert re.search(
            rf"\bexport\s+(?:function\s+{fn}\b|(?:const|let)\s+{fn}\b|\{{[^}}]*\b{fn}\b)", js
        ), fn
    for dom in ("document.", "window.", "localStorage", "fetch(", "XMLHttpRequest"):
        assert dom not in js, dom


def test_correction_js_is_dom_free_and_imported_by_app():
    js = read("correction.js")
    for dom in ("document.", "window.", "localStorage", "fetch(", "XMLHttpRequest", "setTimeout", "requestAnimationFrame"):
        assert dom not in js, dom
    for fn in ("step", "createCorrection", "clampToBoard", "arrowDelta", "previewFor", "grabTarget"):
        assert re.search(rf"\bexport\s+(?:function\s+{fn}\b|const\s+{fn}\b)", js), fn
    assert re.search(r"""from\s+["']\./correction\.js["']""", read("app.js"))


def test_app_js_imports_logic_and_is_loaded_as_module():
    assert re.search(r'from\s+["\']\./logic\.js["\']', read("app.js"))
    scripts = re.findall(r"<script\b[^>]*>", read("index.html"), re.I)
    assert any("app.js" in s and 'type="module"' in s for s in scripts)


def test_css_has_orientation_scaling_and_focus():
    css = read("app.css")
    assert re.search(r"orientation:\s*portrait", css)
    assert re.search(r"clamp\(|\bvw\b|\bvh\b", css)
    assert re.search(r":focus(-visible)?", css)
    assert not re.search(r"@import|url\(\s*[\"']?(?:https?:)?//", css)


def test_only_plain_asset_types():
    assert {p.suffix for p in all_files()} <= {".html", ".css", ".js", ".svg", ".png", ".ico"}


def test_referenced_resources_exist_and_are_served_with_security_headers(client):
    r = client.get("/alt")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == CSP
    refs = [x for x in re.findall(r'\b(?:src|href)="([^"#]+)"', r.text) if not x.startswith("data:")]
    assert refs, "index.html verweist auf keine Ressource"
    for ref in refs:
        assert not ref.startswith(("http:", "https:", "//")), ref
        url = ref if ref.startswith("/") else "/" + ref.removeprefix("./")
        resp = client.get(url)
        assert resp.status_code == 200, url
        assert resp.headers["x-content-type-options"] == "nosniff", url
        assert resp.headers["content-security-policy"] == CSP, url


def test_all_static_files_served_with_types_and_headers(client):
    types = {".html": "text/html", ".css": "text/css", ".js": "javascript", ".svg": "image/svg"}
    assert all_files()
    for p in all_files():
        rel = p.relative_to(STATIC).as_posix()
        resp = client.get(f"/static/{rel}")
        assert resp.status_code == 200, rel
        assert resp.headers["x-content-type-options"] == "nosniff", rel
        assert resp.headers["content-security-policy"] == CSP, rel
        if p.suffix in types:
            assert types[p.suffix] in resp.headers["content-type"], rel
        assert resp.content == p.read_bytes(), rel


def test_js_relative_imports_resolve_and_are_served(client):
    imports = 0
    for name in ("app.js", "logic.js", "correction.js", "confirmation.js", "confirmation_ui.js"):
        for imp in re.findall(r"""(?:from|import)\s*\(?\s*["'](\.{1,2}/[^"']+)["']""", read(name)):
            imports += 1
            target = (STATIC / imp).resolve()
            assert target.is_file(), (name, imp)
            rel = target.relative_to(STATIC.resolve()).as_posix()
            assert client.get(f"/static/{rel}").status_code == 200
    assert imports >= 1


def test_ui_uses_only_own_origin():
    js = read("app.js")
    assert "/api/" in js
    assert not re.search(r"""["'`]wss?://""", js), "WebSocket-URL aus location ableiten"
    assert "X-LocalDarts" in js or "Origin" in js


def test_german_ui_texts_present():
    text = read("index.html") + read("app.js")
    for word in ("Nächster Spieler", "Pause", "Abbrechen", "nicht gespeichert"):
        assert word in text, word


def test_confirmation_js_is_dom_free_and_ui_module_is_loaded():
    js = read("confirmation.js")
    for dom in ("document.", "window.", "localStorage", "fetch(", "XMLHttpRequest", "setTimeout"):
        assert dom not in js, dom
    for fn in ("actionsFor", "visibleRows", "tipFromPointer", "verdictBody", "tipBody", "answerBody", "metaBody"):
        assert re.search(rf"\bexport\s+(?:function\s+{fn}\b|const\s+{fn}\b)", js), fn
    assert re.search(r"""from\s+["']\./confirmation\.js["']""", read("confirmation_ui.js"))
    scripts = re.findall(r"<script\b[^>]*>", read("index.html"), re.I)
    assert any("confirmation_ui.js" in s and 'type="module"' in s for s in scripts)


def test_confirmation_panel_exists_in_game_view_and_ids_are_unique():
    html = read("index.html")
    ids = re.findall(r'\sid="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    for needed in ("confirm-panel", "confirm-mode", "confirm-throw", "confirm-model", "confirm-darts", "confirm-ambiguities"):
        assert needed in ids, needed
    assert html.index('id="confirm-panel"') > html.index('id="game"')
