import pytest

from test_server_support import EVIL_ORIGIN, OWN_ORIGIN, SAME, clock, make_app, make_client  # noqa: F401


URL = "/api/feedback"
BODY = {"kind": "wunsch", "text": "Abstand ändern", "context": {"page": "#/start"}}


@pytest.fixture
def client(tmp_path, clock, monkeypatch):
    monkeypatch.setenv("LOCALDARTS_DATA_DIR", str(tmp_path / "env"))
    with make_client(make_app(tmp_path / "db", clock, data_root=tmp_path / "root",
                              network_backup_dir=tmp_path / "network")) as c:
        yield c


def test_create_and_list(client, tmp_path):
    assert client.get(URL).json() == {"entries": [], "skipped": 0}
    first = client.post(URL, json=BODY, headers=OWN_ORIGIN)
    assert first.status_code == 201
    second = client.post(URL, json={**BODY, "kind": "fehler", "text": "🎯" * 2000}, headers=SAME)
    assert second.status_code == 201
    assert set(second.json()) == {"id"}
    log = tmp_path / "root" / "feedback" / "feedback.jsonl"
    with log.open("ab") as file:
        file.write(b'broken\n')
    result = client.get(URL)
    assert result.status_code == 200 and result.headers["Cache-Control"] == "no-store"
    assert result.json()["skipped"] == 1
    assert [entry["id"] for entry in result.json()["entries"]] == [second.json()["id"], first.json()["id"]]
    assert not (tmp_path / "env" / "feedback").exists()


@pytest.mark.parametrize("changes", [
    {"text": " \t\n "}, {"text": "x" * 2001}, {"text": 1}, {"kind": "problem"},
    {"attachment": "img"}, {"context": {"page": "x" * 201}}, {"context": {}},
    {"context": {"page": "#/start", "person": "Anna"}},
    {"context": {"page": "#/start", "app_version": "erfunden"}},
    {"context": {"page": "#/start", "match_id": "../../data"}},
])
def test_invalid_fields(client, changes):
    result = client.post(URL, json={**BODY, **changes}, headers=SAME)
    assert result.status_code == 422
    assert result.json() == {"detail": "invalid_request"}
    assert client.get(URL).json() == {"entries": [], "skipped": 0}


@pytest.mark.parametrize("content", [b"", b"{", b'null', b'[]'])
def test_invalid_body(client, content):
    result = client.post(URL, content=content, headers={**SAME, "Content-Type": "application/json"})
    assert result.status_code == 422


@pytest.mark.parametrize(("headers", "status"), [
    ({}, 403),
    ({"Origin": EVIL_ORIGIN, **SAME}, 403),
    ({"Host": "example.org", **SAME}, 403),
    ({"Content-Type": "text/plain", **SAME}, 403),
    ({"Content-Length": "16385", **SAME}, 413),
])
def test_existing_post_guards(client, headers, status):
    assert client.post(URL, json=BODY, headers=headers).status_code == status
    assert client.get(URL, headers={"Host": "example.org"}).status_code == 403
    assert client.get(URL).json()["entries"] == []


def test_unwritable_file_returns_503(client, tmp_path):
    (tmp_path / "root" / "feedback" / "feedback.jsonl").mkdir(parents=True)
    result = client.post(URL, json=BODY, headers=SAME)
    assert result.status_code == 503
    assert result.json() == {"detail": "storage_unavailable"}


@pytest.mark.parametrize("use_env", [True, False])
def test_data_root_fallback(tmp_path, clock, monkeypatch, use_env):
    db_dir = tmp_path / "db"
    env_dir = tmp_path / "env"
    if use_env:
        monkeypatch.setenv("LOCALDARTS_DATA_DIR", str(env_dir))
    else:
        monkeypatch.delenv("LOCALDARTS_DATA_DIR", raising=False)
    with make_client(make_app(db_dir, clock, network_backup_dir=tmp_path / "network")) as c:
        assert c.post(URL, json=BODY, headers=SAME).status_code == 201
    expected = env_dir if use_env else db_dir
    assert (expected / "feedback" / "feedback.jsonl").is_file()


@pytest.mark.parametrize("match_id", ["0" * 32, "rematch." + "a" * 56])
def test_real_match_ids_accepted(client, match_id):
    """Partie-IDs (uuid4.hex) und Revanche-IDs (`rematch.<sha256[:56]>`) sind gültiger Kontext."""
    body = {**BODY, "context": {"page": "#/spiel", "match_id": match_id}}
    assert client.post(URL, json=body, headers=OWN_ORIGIN).status_code == 201
    assert client.get(URL).json()["entries"][0]["context"]["match_id"] == match_id
