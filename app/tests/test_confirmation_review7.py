"""I-B: gemeinsames Leselimit, sofortiges busy und begrenztes Warten auf den Store-Lock."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
import threading
import time

import pytest

from test_server_support import SAME, client, clock, command, new_match  # noqa: F401


def assert_busy(response):
    assert response.status_code == 503, response.text
    assert response.json() == {"status": "busy"}
    assert response.headers["Retry-After"] == "1"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("first", ["version", "versioned"])
def test_twenty_reads_share_two_slots_and_leave_game_routes_free(client, monkeypatch, first):
    mid = new_match(client)["match_id"]
    other = new_match(client)["match_id"]
    service = client.app.state.confirmations
    release, entered = threading.Event(), threading.Event()
    guard = threading.Lock()
    counts = {"active": 0, "max": 0, "starts": 0}
    originals = {name: getattr(service, name) for name in ("version", "versioned")}

    def hang(name):
        def read(match_id):
            with guard:
                counts["starts"] += 1
                counts["active"] += 1
                counts["max"] = max(counts["max"], counts["active"])
                if counts["active"] >= 2:
                    entered.set()
            try:
                assert release.wait(5), "Test hat hängende Leser nicht freigegeben"
                return originals[name](match_id)
            finally:
                with guard:
                    counts["active"] -= 1
        return read

    for name in originals:
        monkeypatch.setattr(service, name, hang(name))

    def request(name, match_id):
        suffix = "/version" if name == "version" else ""
        started = time.monotonic()
        response = client.get(f"/api/matches/{match_id}/confirmation{suffix}")
        return response, time.monotonic() - started

    with ThreadPoolExecutor(max_workers=22) as pool:
        held = [pool.submit(request, first, mid) for _ in range(2)]
        try:
            assert entered.wait(1)
            # Beide Routen und verschiedene Spiele teilen dieselbe Grenze.
            remaining = [pool.submit(request, "version" if n % 2 else "versioned", other)
                         for n in range(18)]
            done, pending = wait(remaining, timeout=0.45)
            started = time.monotonic()
            view = client.get(f"/api/matches/{mid}")
            view_time = time.monotonic() - started
            started = time.monotonic()
            result = command(client, mid, "record_dart", visit_id=view.json()["current_visit_id"],
                             segment="S1", source="MANUELL")
            command_time = time.monotonic() - started
            with guard:
                measured = dict(counts)
            print(first, measured, "busy replies", len(done), "view/command seconds", view_time, command_time,
                  flush=True)
            assert view.status_code == 200 and view_time < 1
            assert result.status_code == 200 and result.json()["status"] == "ACCEPTED" and command_time < 1
            assert measured["max"] <= 2
            assert not pending, "Überzählige Leser müssen sofort busy erhalten"
            for future in done:
                response, elapsed = future.result()
                assert_busy(response)
                assert elapsed < 0.5, elapsed
        finally:
            release.set()
        assert all(f.result()[0].status_code == 200 for f in held)
    monkeypatch.undo()
    assert request("version", mid)[0].status_code == 200
    assert request("versioned", mid)[0].status_code == 200


@pytest.mark.parametrize("suffix", ["", "/version"])
def test_store_lock_wait_is_bounded_and_read_slot_is_released(client, suffix):
    mid = new_match(client)["match_id"]
    release, entered = threading.Event(), threading.Event()

    def hold():
        with client.app.state.matches.store.lock:
            entered.set()
            release.wait(3)  # Auch der rote Lauf endet ohne zurückgelassene Threads.

    thread = threading.Thread(target=hold)
    thread.start()
    try:
        assert entered.wait(1)
        started = time.monotonic()
        response = client.get(f"/api/matches/{mid}/confirmation{suffix}")
        elapsed = time.monotonic() - started
        print("Store-Lock", suffix or "document", response.status_code, elapsed, flush=True)
        assert_busy(response)
        assert 0.85 <= elapsed < 1.5, elapsed
    finally:
        release.set()
        thread.join(4)
    # Wiederholte Timeouts dürfen weder Slots noch den Lock verlieren.
    for _ in range(3):
        assert client.get(f"/api/matches/{mid}/confirmation{suffix}").status_code == 200


@pytest.mark.parametrize("failure", ["not_found", "exception"])
def test_read_slots_are_released_after_errors(client, monkeypatch, failure):
    mid = new_match(client)["match_id"]
    if failure == "exception":
        def broken(_):
            raise RuntimeError("review7 injected")
        monkeypatch.setattr(client.app.state.confirmations, "version", broken)
    for _ in range(3):
        target = "missing" if failure == "not_found" else mid
        response = client.get(f"/api/matches/{target}/confirmation/version")
        assert response.status_code == (404 if failure == "not_found" else 500)
    monkeypatch.undo()
    assert client.get(f"/api/matches/{mid}/confirmation/version").status_code == 200
