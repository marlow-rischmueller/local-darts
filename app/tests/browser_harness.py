"""Firefox-WebDriver-BiDi für die Browser-Tests (E-144)."""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect


FIREFOX = Path(r"C:\Program Files\Mozilla Firefox\firefox.exe")
KEYS = {
    "Backspace": "\ue003", "Enter": "\ue007", "Shift": "\ue008", "Escape": "\ue00c",
    "ArrowLeft": "\ue012", "ArrowUp": "\ue013", "ArrowRight": "\ue014", "ArrowDown": "\ue015",
}


class BiDiError(AssertionError):
    def __init__(self, method, response):
        super().__init__(method, response)
        self.code = response["error"]


class BiDi:
    def __init__(self, ws):
        self.ws = ws
        self.command_id = 0

    def command(self, method, **params):
        self.command_id += 1
        self.ws.send(json.dumps({"id": self.command_id, "method": method, "params": params}))
        while True:
            message = json.loads(self.ws.recv(timeout=20))
            if message.get("id") == self.command_id:
                if message["type"] == "error":
                    raise BiDiError(method, message)
                return message["result"]


@pytest.fixture(scope="session")
def firefox(tmp_path_factory):
    if not FIREFOX.is_file():
        pytest.skip(f"Firefox für Browsertests fehlt: {FIREFOX} (E-144)")
    work = tmp_path_factory.mktemp("firefox")
    profile = work / "profile"
    profile.mkdir()
    log = work / "firefox.log"
    # Port 0 lässt Firefox selbst einen freien lokalen Port binden.
    with log.open("wb") as output:
        proc = subprocess.Popen(
            [str(FIREFOX), "--headless", "--no-remote", "--wait-for-browser",
             "--profile", str(profile), "--remote-debugging-port", "0", "about:blank"],
            stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
        )
    try:
        deadline = time.monotonic() + 30
        while True:
            diagnostics = log.read_text(encoding="utf-8", errors="replace")
            endpoint = re.search(r"WebDriver BiDi listening on (ws://127\.0\.0\.1:\d+)", diagnostics)
            if endpoint:
                break
            if proc.poll() is not None or time.monotonic() >= deadline:
                pytest.fail(f"Firefox-BiDi startet nicht (Exitcode {proc.poll()}).\n{diagnostics}")
            time.sleep(0.1)

        with connect(endpoint[1] + "/session", open_timeout=10, max_size=None) as ws:
            bidi = BiDi(ws)
            try:
                bidi.command("session.new", capabilities={})
                yield bidi
            finally:
                try:
                    bidi.command("browser.close")
                except ConnectionClosed:
                    pass  # Firefox darf beim Beenden die Verbindung schließen.
                proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


@pytest.fixture
def page(firefox):
    user_context = firefox.command("browser.createUserContext")["userContext"]
    try:
        context = firefox.command(
            "browsingContext.create", type="tab", userContext=user_context,
        )["context"]
        try:
            p = Page(firefox, context)
            p.cdp("Emulation.setDeviceMetricsOverride", width=1280, height=720, deviceScaleFactor=1, mobile=False)
            yield p
        finally:
            firefox.command("browsingContext.close", context=context)
    finally:
        firefox.command("browser.removeUserContext", userContext=user_context)


def _value(remote):
    """Entpackt die von Page.js ausgewerteten JavaScript-Werte."""
    kind, value = remote["type"], remote.get("value")
    if kind == "array":
        return [_value(item) for item in value]
    if kind == "object":
        return {key: _value(item) for key, item in value}
    if kind == "number" and isinstance(value, str):
        return float(value)
    return value


def _move(x, y):
    return {"type": "pointerMove", "origin": "viewport", "x": x, "y": y}


def _pointer(source, kind, actions):
    return {"type": "pointer", "id": source, "parameters": {"pointerType": kind}, "actions": actions}


class Page:
    def __init__(self, bidi, context):
        self.bidi = bidi
        self.context = context
        self.mouse_position = None
        self.touches = {}

    def _context_command(self, method, **params):
        return self.bidi.command(method, context=self.context, **params)

    def _actions(self, *sources):
        return self._context_command("input.performActions", actions=list(sources))

    def _keys(self, actions):
        return self._actions({"type": "key", "id": "keyboard", "actions": actions})

    def _evaluate(self, expression, returnByValue=False, awaitPromise=False):
        result = self.bidi.command(
            "script.evaluate", expression=expression, target={"context": self.context},
            awaitPromise=awaitPromise, resultOwnership="none" if returnByValue else "root",
            serializationOptions={"maxObjectDepth": None if returnByValue else 0},
        )
        if result["type"] == "exception":
            return {"exceptionDetails": result["exceptionDetails"]}
        remote = result["result"]
        value = {"type": remote["type"]}
        if "handle" in remote:
            value["objectId"] = remote["handle"]
        if returnByValue or "value" in remote:
            value["value"] = _value(remote)
        return {"result": value}

    def _mouse(self, type, x, y, button="none", **_):
        move = _move(x, y)
        position = (move["x"], move["y"])
        actions = [move] if type == "mouseMoved" or self.mouse_position != position else []
        if type != "mouseMoved":
            actions.append({
                "type": {"mousePressed": "pointerDown", "mouseReleased": "pointerUp"}[type],
                "button": {"left": 0, "middle": 1, "right": 2}[button],
            })
        result = self._actions(_pointer("mouse", "mouse", actions))
        self.mouse_position = position
        return result

    def double_click_at(self, x, y, pause_ms=0):
        # Firefox zählt die beiden Klicks innerhalb desselben BiDi-Aufrufs.
        click = [{"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}]
        self._actions(_pointer("mouse", "mouse", [
            _move(x, y), *click, {"type": "pause", "duration": pause_ms}, *click,
        ]))
        self.mouse_position = (x, y)

    def _touch(self, type, touchPoints):
        points = {point.get("id", 0): _move(point["x"], point["y"]) for point in touchPoints}
        sources = []
        if type in ("touchStart", "touchMove"):
            for finger, move in points.items():
                actions = [move]
                if type == "touchStart":
                    if finger in self.touches and self.touches[finger] == move:
                        continue
                    if finger not in self.touches:
                        actions.append({"type": "pointerDown", "button": 0})
                sources.append(_pointer(f"finger-{finger}", "touch", actions))
        elif type == "touchEnd":
            for finger in self.touches.keys() - points.keys():
                sources.append(_pointer(f"finger-{finger}", "touch", [{"type": "pointerUp", "button": 0}]))
        else:
            raise ValueError(f"Unbekannte Touch-Aktion: {type}")
        result = self._actions(*sources) if sources else {}
        self.touches = points
        return result

    def cdp(self, method: str, **params):
        """Übersetzt die von den Tests genutzten Aufrufe nach WebDriver BiDi."""
        match method:
            case "Page.enable":
                return {}
            case "Page.navigate" | "Page.reload":
                action = method.split(".")[1]
                return self._context_command(f"browsingContext.{action}", wait="complete", **params)
            case "Page.addScriptToEvaluateOnNewDocument":
                result = self.bidi.command(
                    "script.addPreloadScript", contexts=[self.context],
                    functionDeclaration="() => {\n" + params["source"] + "\n}",
                )
                return {"identifier": result["script"]}
            case "Page.captureScreenshot":
                return self._context_command(
                    "browsingContext.captureScreenshot", origin="viewport",
                    format={"type": "image/" + params.get("format", "png")},
                )
            case "Emulation.setDeviceMetricsOverride":
                # Die getesteten Seiten verwenden width=device-width. BiDi setzt
                # die CSS-Viewportgröße und die Pixeldichte direkt.
                return self._context_command(
                    "browsingContext.setViewport", viewport={"width": params["width"], "height": params["height"]},
                    devicePixelRatio=params["deviceScaleFactor"],
                )
            case "Emulation.setTouchEmulationEnabled":
                return self.bidi.command(
                    "emulation.setTouchOverride", contexts=[self.context],
                    maxTouchPoints=params.get("maxTouchPoints", 1) if params["enabled"] else None,
                )
            case "Runtime.evaluate":
                return self._evaluate(**params)
            case "Input.dispatchKeyEvent":
                kind = params["type"]
                key = KEYS.get(params["key"], params["key"])
                actions = [{"type": kind, "value": key}]
                if params.get("modifiers", 0) & 8:
                    shift = {"type": kind, "value": KEYS["Shift"]}
                    actions.insert(0 if kind == "keyDown" else 1, shift)
                return self._keys(actions)
            case "Input.insertText":
                actions = [
                    {"type": kind, "value": char}
                    for char in params["text"] for kind in ("keyDown", "keyUp")
                ]
                return self._keys(actions)
            case "Input.dispatchMouseEvent":
                return self._mouse(**params)
            case "Input.dispatchTouchEvent":
                return self._touch(**params)
            case _:
                raise NotImplementedError(method)

    def js(self, expr: str):
        res = self.cdp("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        assert "exceptionDetails" not in res, res
        return res["result"].get("value")

    def wait(self, expr: str, what: str = "", timeout: float = 10.0):
        end = time.time() + timeout
        while time.time() < end:
            if self.js(expr):
                return
            time.sleep(0.05)
        pytest.fail(f"Zeitüberschreitung: {what or expr}")

    def goto(self, url: str) -> None:
        self.cdp("Page.navigate", url=url)
        self.wait("document.readyState === 'complete'", "Seite geladen")

    def click(self, selector: str) -> None:
        assert self.js(
            f"(() => {{ const e = document.querySelector({json.dumps(selector)}); "
            "if (!e || e.disabled) return false; e.click(); return true; })()"
        ), selector

    def click_text(self, selector: str, text: str) -> None:
        assert self.js(
            f"(() => {{ const e = [...document.querySelectorAll({json.dumps(selector)})]"
            f".find((x) => x.textContent.trim() === {json.dumps(text)}); "
            "if (!e || e.disabled) return false; e.click(); return true; })()"
        ), (selector, text)

    def open_game_menu(self, selector: str) -> None:
        self.click("#header-menu")
        self.wait("document.querySelector('#menu-dialog').open")
        self.click(selector)
