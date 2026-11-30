"""PK-08c: echte Prozessgrenze, ohne Vision-Abhängigkeiten oder Kameras.

Bestehende Signaturen bleiben: Settings.live_worker, create_app(..., live_spawn),
LiveBridge(..., wait), stop(grace). Der Fake ersetzt ausschließlich das Worker-Modul
im externen Tempverzeichnis; gestartet wird python -m localdarts_vision.live.

Testentwurf für die bisher offene Diagnoseform: status()['stderr'] ist ein Text
mit dem jüngsten stderr-Ende, höchstens 65536 UTF-8-Bytes (Vorschlag, kein bereits
vereinbarter Vertragswert). Neustart-Grenze: der Vertrag legt nur die Wartezeiten
fest, keine maximale Versuchszahl; daher wird keine solche Zahl erfunden.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import pytest

from localdarts.live import LiveBridge
from localdarts.server import Settings, create_app
from test_server_support import (
    OWN_ORIGIN, WS_BASE, command, dart, get_state, make_client, new_match, ok,
)


FAKE_WORKER = r'''
import argparse, json, os, sys, threading, time
from pathlib import Path
p = argparse.ArgumentParser()
p.add_argument('--calibration-dir', required=True)
p.add_argument('--journal', required=True)
p.add_argument('--control', required=True)
p.add_argument('--scenario', default='normal')
a = p.parse_args()
lock = threading.Lock()
def note(**entry):
    with lock, open(a.journal, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry) + '\n')
def emit(message):
    print(json.dumps(message), flush=True)
note(event='start', pid=os.getpid(), argv=sys.argv[1:])
emit(dict(type='hello', protocol=1, worker='fake-pk08c'))
emit(dict(type='status', ready=True, reason='fake bereit', cameras={}, calibration='test'))
def control():
    offset = 0
    while True:
        lines = Path(a.control).read_text(encoding='utf-8').splitlines()
        for line in lines[offset:]:
            msg = json.loads(line)
            action = msg.pop('action')
            if action == 'crash':
                os._exit(17)
            if action == 'raw':
                print(msg['text'], flush=True)
            if action == 'emit':
                emit(msg)
            if action == 'stderr':
                for n in range(256):
                    sys.stderr.write('%04d:' % n + 'x' * 1024 + '\n')
                sys.stderr.write('STDERR-END\n')
                sys.stderr.flush()
                note(event='stderr_done')
        offset = len(lines)
        time.sleep(.005)
threading.Thread(target=control, daemon=True).start()
if a.scenario == 'no_read':
    note(event='no_read')
    while True:
        time.sleep(1)
for line in sys.stdin:
    msg = json.loads(line)
    note(event='received', message=msg)
    if msg['type'] == 'stop':
        note(event='stop')
        if a.scenario == 'ignore_stop':
            while True:
                time.sleep(1)
        # Absichtlich erst bei EOF beenden: prüft das Schließen von stdin.
note(event='eof')
'''


def eventually(check, label, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(.01)
    raise AssertionError(f"Zeitüberschreitung: {label}")


@pytest.fixture
def worker(monkeypatch):
    # Unabhängig von pytest --basetemp immer außerhalb des Checkouts.
    with tempfile.TemporaryDirectory(prefix='pk08c-') as directory:
        root = Path(directory).resolve()
        repo = Path(__file__).resolve().parents[2]
        assert not root.is_relative_to(repo)
        package = root / 'localdarts_vision'
        package.mkdir()
        (package / '__init__.py').write_text('', encoding='utf-8')
        (package / 'live.py').write_text(FAKE_WORKER, encoding='utf-8')
        control = root / 'control.jsonl'
        control.write_text('', encoding='utf-8')
        calibration = root / 'Kalibrierung nur Test'
        calibration.mkdir()
        sentinel = calibration / 'unveraendert.txt'
        sentinel.write_bytes(b'keine produktive Kalibrierung')
        monkeypatch.setenv('PYTHONPATH', str(root))
        procs = []
        original_popen = subprocess.Popen

        def observe(*args, **kwargs):
            proc = original_popen(*args, **kwargs)
            procs.append(proc)
            return proc

        monkeypatch.setattr(subprocess, 'Popen', observe)

        class Worker:
            data_dir = root / 'Daten nur Test'

            def cmd(self, scenario='normal'):
                return [sys.executable, '-u', '-m', 'localdarts_vision.live',
                        '--calibration-dir', str(calibration), '--journal', str(root / 'journal'),
                        '--control', str(control), '--scenario', scenario]

            def send(self, action, **fields):
                with control.open('a', encoding='utf-8') as f:
                    f.write(json.dumps(dict(action=action, **fields)) + '\n')

            def journal(self):
                path = root / 'journal'
                if not path.exists():
                    return []
                lines = path.read_text(encoding='utf-8').splitlines(keepends=True)
                return [json.loads(line) for line in lines if line.endswith('\n')]

            def messages(self):
                return [e['message'] for e in self.journal() if e['event'] == 'received']

            def app(self, scenario='normal', enabled=True):
                return create_app(Settings(data_dir=self.data_dir,
                                           live_worker=self.cmd(scenario) if enabled else None))

        fake = Worker()
        fake.procs = procs
        try:
            yield fake
        finally:
            # Auch bei RED keine echten Prozesse hinterlassen.
            for proc in procs:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=3)
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    if stream is not None:
                        stream.close()
            assert sentinel.read_bytes() == b'keine produktive Kalibrierung'


def ready(client):
    return eventually(lambda: client.get('/api/live').json()['ready'], 'Worker bereit')


def test_start_real_module_forwards_stdout_and_preserves_custom_paths(worker):
    with make_client(worker.app()) as client:
        ready(client)
        mid = new_match(client)['match_id']
        reset = eventually(lambda: worker.messages(), 'reset_visit beim Prozess')[0]
        assert reset['type'] == 'reset_visit'
        assert reset['visit_id'] == get_state(client, mid)['current_visit_id']
        worker.send('emit', type='board', seq=1, binding=reset['binding'], board='LEER')
        eventually(lambda: get_state(client, mid)['armed'], 'Board bereit')
        worker.send('emit', type='dart', seq=2, binding=reset['binding'], quality='SICHER',
                    segment='T20', x_mm=1, y_mm=2)
        eventually(lambda: get_state(client, mid)['darts'], 'automatischer Dart')
        state = get_state(client, mid)
        assert state['darts'][0]['source'] == 'AUTOMATISCH'
        assert state['scores']['Anna'] == 441
        assert len(worker.procs) == 1 and worker.procs[0].pid != os.getpid()
        assert worker.procs[0].args == worker.cmd()
    assert worker.procs[0].poll() == 0
    assert worker.journal()[-1]['event'] == 'eof'


def test_without_live_configuration_manual_entry_still_works(worker):
    with make_client(worker.app(enabled=False)) as client:
        assert client.get('/api/live').json()['enabled'] is False
        mid = new_match(client)['match_id']
        state = ok(dart(client, mid, 'T20'))
        assert state['scores']['Anna'] == 441
        assert state['darts'][0]['source'] == 'MANUELL'
    assert not worker.procs


def test_missing_executable_is_visible_and_manual_server_works(worker):
    app = create_app(Settings(data_dir=worker.data_dir,
                              live_worker=[str(worker.data_dir / 'missing-python.exe')]))
    with make_client(app) as client:
        eventually(lambda: client.get('/api/live').json()['notice'] == 'worker_ausfall', 'Startfehler')
        status = client.get('/api/live').json()
        assert not status['running'] and not status['ready'] and status['reason']
        mid = new_match(client)['match_id']
        assert ok(dart(client, mid, 'S1'))['scores']['Anna'] == 500


def test_crash_reports_failure_preserves_score_and_restarts_with_new_run(worker):
    with make_client(worker.app()) as client:
        ready(client)
        mid = new_match(client)['match_id']
        before = ok(dart(client, mid, 'T20'))
        old = client.get('/api/live').json()['run']
        worker.send('crash')
        eventually(lambda: client.get('/api/live').json()['notice'] == 'worker_ausfall', 'Absturz sichtbar')
        after = get_state(client, mid)
        assert after['scores'] == before['scores'] and after['darts'] == before['darts']
        assert after['current_visit_id'] == before['current_visit_id']
        assert ok(dart(client, mid, 'S1'))['scores']['Anna'] == 440
        # Ein neuer Prozess darf nicht denselben Crash-Befehl noch einmal lesen.
        # Der nächste Start benutzt daher eine leere Steuerdatei.
        control = Path(worker.cmd()[worker.cmd().index('--control') + 1])
        control.write_text('', encoding='utf-8')
        eventually(lambda: client.get('/api/live').json()['run'] > old
                   and client.get('/api/live').json()['ready'], 'Neustart', timeout=8)
        assert client.get('/api/live').json()['counters']['restarts'] >= 1
    assert all(proc.poll() is not None for proc in worker.procs)


def test_restart_backoff_reaches_documented_limit_and_stop_interrupts_wait(worker):
    waits = []
    reached = threading.Event()

    def missing(_cmd):
        raise FileNotFoundError('fake missing worker')

    def wait(seconds, stopped):
        waits.append(seconds)
        if len(waits) == 7:
            reached.set()
            return stopped.wait(10)
        return stopped.is_set()

    bridge = LiveBridge(worker.cmd(), lambda _: None, time.time, spawn=missing, wait=wait)
    try:
        bridge.start()
        assert reached.wait(5)
        assert waits == [1, 2, 5, 10, 30, 30, 30]
        started = time.monotonic()
        bridge.stop(grace=.1)
        assert time.monotonic() - started < 1
        assert bridge.status()['notice'] == 'worker_ausfall'
    finally:
        bridge.stop(grace=.1)


def test_stdout_garbage_never_changes_match_and_reader_continues(worker):
    with make_client(worker.app()) as client:
        ready(client)
        mid = new_match(client)['match_id']
        before = get_state(client, mid)
        count = client.get('/api/live').json()['counters']['lines']
        for text in ('kein JSON', '[]', '{"type":"dart","seq":1}', '{"type":"future"}'):
            worker.send('raw', text=text)
        eventually(lambda: client.get('/api/live').json()['counters']['lines'] >= count + 4, 'Müll gelesen')
        status = client.get('/api/live').json()
        assert status['notice'] == 'protokollfehler'
        assert status['counters']['protocol_errors'] == 3
        assert status['counters']['ignored_unknown'] == 1
        assert get_state(client, mid) == before
        worker.send('emit', type='status', ready=True, reason='nach Müll', cameras={}, calibration='test')
        eventually(lambda: client.get('/api/live').json()['reason'] == 'nach Müll', 'Reader lebt weiter')


def test_stderr_is_drained_and_retains_only_bounded_tail(worker, capfd):
    with make_client(worker.app()) as client:
        ready(client)
        worker.send('stderr')
        eventually(lambda: any(e['event'] == 'stderr_done' for e in worker.journal()), 'stderr geleert')
        capfd.readouterr()  # Den absichtlichen Flood bei RED nicht im Bericht wiederholen.
        status = eventually(lambda: (s if 'STDERR-END' in s.get('stderr', '') else None)
                            if (s := client.get('/api/live').json()) else None, 'stderr-Ende im Status')
        assert isinstance(status['stderr'], str)
        assert 0 < len(status['stderr'].encode('utf-8')) <= 65536
        assert '0000:' not in status['stderr']
        assert status['counters']['protocol_errors'] == 0
        assert client.get('/api/health').status_code == 200


@pytest.mark.parametrize('scenario', ['normal', 'ignore_stop', 'no_read'])
def test_shutdown_has_deadline_and_leaves_no_worker(worker, scenario):
    bridge = LiveBridge(worker.cmd(scenario), lambda _: None, time.time)
    try:
        bridge.start()
        eventually(lambda: bridge.status()['ready'], 'Prozess bereit')
        started = time.monotonic()
        bridge.stop(grace=.15)
        assert time.monotonic() - started < 4
        assert worker.procs[0].poll() is not None, 'Worker verwaist nach stop'
        assert worker.procs[0].stdin.closed
        assert not bridge.status()['running']
        if scenario == 'normal':
            assert worker.procs[0].returncode == 0
            assert [e['event'] for e in worker.journal()][-2:] == ['stop', 'eof']
        if scenario == 'ignore_stop':
            assert any(e['event'] == 'stop' for e in worker.journal())
    finally:
        bridge.stop(grace=.1)


def test_binding_order_reaches_real_stdin_reset_then_bind_then_new_visit(worker):
    with make_client(worker.app()) as client:
        ready(client)
        mid = new_match(client)['match_id']
        eventually(lambda: len(worker.messages()) == 1, 'erster Reset')
        ok(dart(client, mid, 'S1'))
        eventually(lambda: len(worker.messages()) == 2, 'Bind nach manuellem Dart')
        visit = get_state(client, mid)['current_visit_id']
        ok(command(client, mid, 'manual_next', visit_id=visit))
        eventually(lambda: len(worker.messages()) == 3, 'Reset nach Besuchswechsel')
        messages = worker.messages()
        assert [m['type'] for m in messages] == ['reset_visit', 'bind', 'reset_visit']
        assert [m['binding'] for m in messages] == sorted({m['binding'] for m in messages})
        assert messages[0]['visit_id'] != messages[2]['visit_id']
        assert 'visit_id' not in messages[1]


def test_slow_stdin_pipe_cannot_block_http_manual_input_or_health(worker):
    with make_client(worker.app('no_read')) as client:
        ready(client)
        mid = new_match(client)['match_id']
        # Ein einzelner großer Reset füllt die echte OS-Pipe zuverlässig. Nur
        # der dedizierte Writer darf an stdin blockieren.
        # Der Match-Lookup liefert hier absichtlich einen sehr langen Visit.
        session = client.app.state.matches.live_session(mid)
        original_state = session.state
        from dataclasses import replace
        session.state = lambda: replace(original_state(), current_visit_id='v' * 2_000_000)
        bridge = client.app.state.live
        original_lookup = bridge._lookup
        bridge._lookup = lambda _: session
        try:
            bridge.notify_changed(mid)
            started = time.monotonic()
            assert client.get('/api/health').status_code == 200
            state = ok(dart(client, mid, 'S1'))
            assert state['scores']['Anna'] == 500
            assert time.monotonic() - started < 1.5
        finally:
            bridge._lookup = original_lookup


def test_websocket_connection_receives_current_live_without_new_worker_event(worker):
    import anyio

    with make_client(worker.app()) as client:
        ready(client)
        mid = new_match(client)['match_id']
        expected = client.get('/api/live').json()
        with client.websocket_connect(f'{WS_BASE}/ws/matches/{mid}', headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()['type'] == 'state'

            async def receive_with_deadline():
                with anyio.fail_after(1):
                    return await ws._send_rx.receive()

            # TestClient.receive_json hat keine Frist. Diese Frist läuft im
            # gleichen Portal und verhindert einen bei RED hängenden Test.
            try:
                message = ws.portal.call(receive_with_deadline)
            except TimeoutError:
                pytest.fail('Beim Verbinden fehlt der aktuelle Live-Status', pytrace=False)
            assert message['type'] == 'websocket.send'
            body = json.loads(message['text'])
            assert body == {'type': 'live', 'live': expected}


def test_websocket_connection_receives_live_even_when_disabled(worker):
    import anyio

    with make_client(worker.app(enabled=False)) as client:
        mid = new_match(client)['match_id']
        expected = client.get('/api/live').json()
        assert expected['enabled'] is False
        with client.websocket_connect(f'{WS_BASE}/ws/matches/{mid}', headers=OWN_ORIGIN) as ws:
            assert ws.receive_json()['type'] == 'state'

            async def receive_with_deadline():
                with anyio.fail_after(1):
                    return await ws._send_rx.receive()

            try:
                message = ws.portal.call(receive_with_deadline)
            except TimeoutError:
                pytest.fail('Ohne Live fehlt beim Verbinden der Status enabled=false', pytrace=False)
            assert json.loads(message['text']) == {'type': 'live', 'live': expected}


@pytest.mark.parametrize('python_source', ['cli', 'environment', 'raw-command'])
def test_cli_preserves_configured_python_and_external_calibration_path(worker, monkeypatch, python_source):
    from localdarts.server import __main__ as cli

    configured = []
    python = str(worker.data_dir.parent / 'anderer Interpreter' / 'python.exe')
    calibration = str(worker.data_dir.parent / 'andere Kalibrierung')
    argv = ['localdarts.server', '--data-dir', str(worker.data_dir)]
    if python_source == 'raw-command':
        expected = [python, '-m', 'localdarts_vision.live', '--calibration-dir', calibration]
        argv += [f'--live-worker-arg={arg}' for arg in expected]
    else:
        argv += ['--live', '--live-worker-arg=--calibration-dir', f'--live-worker-arg={calibration}']
        expected = [python, '-m', 'localdarts_vision.live', '--calibration-dir', calibration]
        monkeypatch.setenv('LOCALDARTS_VISION_PYTHON', python if python_source == 'environment' else 'ignorieren')
        if python_source == 'cli':
            argv += ['--live-python', python]
    monkeypatch.setattr(sys, 'argv', argv)
    # T3: main() reicht log_config durch und richtet Queue-Logging ein; hier nur die Startkonfiguration prüfen.
    monkeypatch.setattr(cli, 'run', lambda settings, **_: configured.append(settings))
    monkeypatch.setattr(cli, 'start_server_logging', lambda: type('L', (), {'stop': lambda self: True})())
    cli.main()
    assert len(configured) == 1
    assert configured[0].data_dir == worker.data_dir
    assert configured[0].live_worker == expected
    assert configured[0].calibration_dir == Path(calibration)
