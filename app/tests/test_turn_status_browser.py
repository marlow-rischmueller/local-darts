"""The new instruction remains prominent in real Edge, without cameras."""

import json

import pytest

from test_ui_flows import call, edge, page, server  # noqa: F401

pytestmark = pytest.mark.browser


def test_manual_next_sits_under_visit_and_advances_the_turn(page, server):
    initial = call(server, "POST", "/api/matches", {"players": ["Anna", "Ben"]})
    mid = initial["match_id"]
    for number in range(1, 4):
        call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": f"manual-next-dart-{number}",
            "visit_id": initial["current_visit_id"], "segment": "S20",
        })
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.getElementById('turn-status').textContent.includes('Bitte Darts entfernen')")
    assert page.js("""(() => {
        const next = document.getElementById('next');
        const visit = document.getElementById('visit');
        const box = next.getBoundingClientRect();
        const slots = document.getElementById('slots').getBoundingClientRect();
        const sum = document.getElementById('sum').getBoundingClientRect();
        return visit.contains(next) && !next.disabled && box.height > 0
            && box.top >= Math.max(slots.bottom, sum.bottom);
    })()""")
    page.click("#next")
    page.wait("document.querySelector('.card.active .name').textContent.includes('Ben')")
    assert call(server, "GET", f"/api/matches/{mid}")["scores"]["Anna"] == 441


def test_replaced_match_announces_abortion_on_its_open_screen(page, server):
    old = call(server, "POST", "/api/matches", {"players": ["Anna"]})
    page.goto(f"{server}/alt?match={old['match_id']}")
    page.wait("document.getElementById('conn').textContent === 'Verbunden'")
    call(server, "POST", "/api/matches", {"players": ["Ben"], "replace_match_ids": [old["match_id"]]})
    status = "document.getElementById('turn-status').textContent"
    page.wait(f"{status}.includes('Spiel abgebrochen')")
    assert not page.js(f"{status}.includes('Test beendet')")


@pytest.mark.parametrize("width,height", [(1280, 720), (1080, 1920)])
def test_visible_turn_instruction_tracks_engine_without_claiming_manual_takeout(page, server, width, height):
    page.cdp("Emulation.setDeviceMetricsOverride", width=width, height=height,
             deviceScaleFactor=1, mobile=False)
    initial = call(server, "POST", "/api/matches", {"players": ["A"]})
    mid = initial["match_id"]
    page.goto(f"{server}/alt?match={mid}")
    page.wait("document.getElementById('turn-status').textContent.includes('Aufnahme 1')")
    page.wait("document.getElementById('turn-status').textContent.includes('Manueller Betrieb')")
    assert not page.js("document.getElementById('turn-status').textContent.includes('Automatik wartet')")
    assert page.js("""(() => {
      const node = document.getElementById('turn-status');
      const rect = node.getBoundingClientRect();
      return node.getAttribute('role') === 'status' && rect.top >= 0 && rect.bottom < innerHeight
        && rect.left >= 0 && rect.right <= innerWidth && getComputedStyle(node).display !== 'none';
    })()""")
    for number in range(1, 4):
        call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": "record_dart", "command_id": f"instruction-dart-{number}",
            "visit_id": initial["current_visit_id"], "segment": "S20",
        })
    page.wait("document.getElementById('turn-status').textContent.includes('Bitte Darts entfernen')")
    assert page.js("document.getElementById('turn-status').textContent.includes('vorläufig')")
    call(server, "POST", f"/api/matches/{mid}/commands", {
        "type": "manual_next", "command_id": "instruction-manual-next",
        "visit_id": initial["current_visit_id"],
    })
    page.wait("document.getElementById('turn-status').textContent.includes('Aufnahme 2')")
    assert not page.js("document.getElementById('turn-status').textContent.includes('bestätigt')")


@pytest.mark.parametrize("last_segment,result", [("T20", "Überworfen"), ("D20", "Checkout")])
def test_correction_and_undo_recompute_instruction_from_real_engine(page, server, last_segment, result):
    st = call(server, "POST", "/api/matches", {"players": ["A"], "start_score": 301})
    mid = st["match_id"]
    counter = 0

    def command(kind, **fields):
        nonlocal st, counter
        counter += 1
        response = call(server, "POST", f"/api/matches/{mid}/commands", {
            "type": kind, "command_id": f"sequence-{counter}", **fields,
        })
        assert response["status"] == "ACCEPTED", response
        st = response["state"]

    for segments in [("T20", "T20", "T20"), ("T20", "S20", "S1")]:
        for segment in segments:
            command("record_dart", visit_id=st["current_visit_id"], segment=segment)
        command("manual_next", visit_id=st["current_visit_id"])
    assert st["scores"]["A"] == 40
    command("record_dart", visit_id=st["current_visit_id"], segment=last_segment)
    dart_id = st["darts"][-1]["dart_id"]
    page.goto(f"{server}/alt?match={mid}")
    status = "document.getElementById('turn-status').textContent"
    page.wait(f"{status}.includes('{result}') && {status}.includes('Bitte Darts entfernen')")
    command("correct_dart", dart_id=dart_id, segment="S20", base_revision=st["revision"])
    page.wait(f"{status}.includes('Dart 2 manuell eingeben') && !{status}.includes('entfernen')")
    command("reset_dart_correction", dart_id=dart_id, base_revision=st["revision"])
    page.wait(f"{status}.includes('{result}') && {status}.includes('Bitte Darts entfernen')")
    command("remove_dart", dart_id=dart_id, base_revision=st["revision"])
    page.wait(f"{status}.includes('Bereit für Dart 1') && !{status}.includes('entfernen')")
    command("restore_dart", dart_id=dart_id, base_revision=st["revision"])
    page.wait(f"{status}.includes('{result}') && {status}.includes('Bitte Darts entfernen')")


def test_four_players_long_live_messages_and_rotation_fit_without_scrolling(page, server):
    # Capture the real app socket to deliver server-shaped live/state messages;
    # the test server stays manual and never starts a camera worker.
    page.cdp("Page.addScriptToEvaluateOnNewDocument", source="""
      const NativeSocket = WebSocket;
      window.WebSocket = class extends NativeSocket {
        constructor(...args) { super(...args); window.testSocket = this; }
      };
    """)
    st = call(server, "POST", "/api/matches", {"players": [
        f"Spieler {i} mit einem sehr langen Namen für den Layouttest" for i in range(1, 5)
    ]})
    page.goto(f"{server}/alt?match={st['match_id']}")
    page.wait("window.testSocket?.readyState === 1 && document.querySelectorAll('.card').length === 4")
    live = {"enabled": True, "ready": False, "automation": "gestoppt",
            "notice": "dart_verworfen", "reason": "Kamera liefert keine aktuellen Bilder. " * 4}
    st.update(board="TEILENTNAHME", armed=False, revision=st["revision"] + 1)
    for message in [{"type": "state", "state": st}, {"type": "live", "live": live}]:
        page.js(f"window.testSocket.dispatchEvent(new MessageEvent('message', {{data: {json.dumps(json.dumps(message))}}}))")
    page.wait("document.getElementById('turn-status').textContent.includes('Aufnahme mit')")
    assert not page.js("document.getElementById('turn-status').textContent.includes('Leerbild neu aufnehmen')")
    for width, height in [(1280, 720), (1080, 1920), (1920, 1080), (1280, 720)]:
        page.cdp("Emulation.setDeviceMetricsOverride", width=width, height=height,
                 deviceScaleFactor=1, mobile=False)
        geometry = page.js("""(() => {
          const visible = [...document.querySelectorAll('#game button, #game a, #game summary, #turn-status, .card, .dartboard')]
            .filter(n => n.getClientRects().length)
            .filter(n => !n.closest('details:not([open]) > :not(summary)'));  // eingeklappter Inhalt ist nicht sichtbar
          return {width: innerWidth, height: innerHeight,
            scrollWidth: document.documentElement.scrollWidth, scrollHeight: document.documentElement.scrollHeight,
            panels: [...document.querySelectorAll('#game > :not([hidden])')].map(n => ({id:n.id, height:n.getBoundingClientRect().height})),
            outside: visible.filter(n => { const r = n.getBoundingClientRect();
              return r.top < 0 || r.left < 0 || r.bottom > innerHeight || r.right > innerWidth
                || n.scrollHeight > n.clientHeight + 1 || n.scrollWidth > n.clientWidth + 1;
            }).map(n => n.id || n.className)};
        })()""")
        assert geometry["scrollWidth"] <= width, geometry
        assert geometry["scrollHeight"] <= height, json.dumps(geometry)
        assert not geometry["outside"], geometry
