"""PK-08b Runde 3: echter JSONL-Reader, echte Bridge und persistierte GameSession.

Absichtlich in app: Die Bridge entscheidet über Veralten, Bindungswechsel und
Wiederanlauf des Spiels. Simulierte Worker-Zeilen halten den Test unabhängig von
Vision/OpenCV; die Erzeugung wiederholten LEER prüft test_live_worker separat.
"""
from localdarts.game import BoardState, CorrectDart, parse_segment
from test_live_bridge import Env, wait_for


def test_outage_stale_confirmed_leer_manual_revision_and_repeated_leer(tmp_path):
    env = Env(tmp_path)
    try:
        env.start()
        env.ready()
        env.board(1, "LEER")
        env.dart(2)
        env.ready(ok=False, reason="Bildsatz unvollständig")
        assert env.view().board is BoardState.UNBEKANNT
        assert not env.view().armed
        env.ready()
        # Neu bestätigtes LEER liegt fertig vor, ist aber noch nicht beim Reader.
        old_binding = env.binding()
        pending_leer = {"type": "board", "seq": 3, "board": "LEER",
                        "binding": old_binding, "evidence": "referenz_bestaetigt"}
        view = env.view()
        outcome = env.session.handle(CorrectDart(
            "manual-correction", env.clock(), view.darts[-1].dart_id,
            parse_segment("S20"), view.revision))
        assert outcome.status == "ACCEPTED"
        env.bridge.notify_changed(env.mid)
        wait_for(lambda: env.proc.binding() > old_binding, what="bind nach manueller Revision beim Worker")
        new_binding = env.binding()
        assert new_binding > old_binding
        assert env.proc.bindings()[-1]["type"] == "bind"
        corrected = env.view()
        events = env.session.events
        stale = env.counters["stale"]
        env.line(pending_leer)
        assert env.counters["stale"] == stale + 1
        assert env.view() == corrected and env.session.events == events
        assert env.view().board is BoardState.UNBEKANNT and not env.view().armed

        # Still leeres Board: Worker wiederholt ohne weitere Bewegung mit neuer Marke.
        env.line({**pending_leer, "seq": 4, "binding": new_binding})
        recovered = env.view()
        assert recovered.board is BoardState.LEER_VERIFIZIERT and recovered.armed
        assert recovered.scores == corrected.scores
        assert env.bridge.status()["ready"] is True
        assert env.bridge.status()["automation"] != "gestoppt"
        resets = env.proc.resets()
        env.board(5, "LEER")
        assert env.view() == recovered
        assert env.proc.resets() == resets
        env.dart(6, "S1")
        assert env.view().darts[-1].raw_segment == parse_segment("S1")
        assert env.counters["rejected"] == 0 and env.counters["not_saved"] == 0
    finally:
        env.close()
