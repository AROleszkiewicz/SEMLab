"""Sharing SEMLab: optional accounts for a lab server (one workspace per user) and the launcher."""
import base64
import socket

import pytest
from fastapi.testclient import TestClient

from conftest import fixture, needs_sockets
import launch
import server


def auth(user, pw):
    return {'Authorization': 'Basic ' + base64.b64encode(f'{user}:{pw}'.encode()).decode()}


@pytest.fixture
def users(monkeypatch):
    monkeypatch.setenv('SEMLAB_USERS', 'alice:wonder land, bob:builder')
    yield
    import shutil
    for u in ('alice', 'bob'):
        d = server.store(type('R', (), {'headers': {}, 'state': type('S', (), {'user': u})()})())
        for f in d.rglob('*'):
            f.chmod(0o755 if f.is_dir() else 0o644)
        shutil.rmtree(d)


def test_no_accounts_means_open_desktop_mode(monkeypatch):
    monkeypatch.delenv('SEMLAB_USERS', raising=False)
    assert TestClient(server.app).get('/api/project').status_code == 200


def test_accounts_require_login_everywhere(users):
    c = TestClient(server.app)
    for path in ('/api/files', '/', '/changes.html', '/app.js'):
        r = c.get(path)
        assert r.status_code == 401 and r.headers['www-authenticate'].startswith('Basic'), path
    assert c.get('/api/files', headers=auth('alice', 'wrong')).status_code == 401
    assert c.get('/api/files', headers=auth('mallory', 'x')).status_code == 401
    assert c.get('/api/files', headers=auth('alice', 'wonder land')).status_code == 200
    assert c.get('/', headers=auth('bob', 'builder')).status_code == 200


def test_each_user_has_a_private_workspace(users):
    c = TestClient(server.app)
    r = c.post('/api/import', files={'file': ('a.tif', fixture('zeiss.tif'))}, headers=auth('alice', 'wonder land'))
    assert r.status_code == 200, r.text
    a = {f['name'] for f in c.get('/api/files', headers=auth('alice', 'wonder land')).json()}
    b = {f['name'] for f in c.get('/api/files', headers=auth('bob', 'builder')).json()}
    assert 'a.tif' in a and 'a.tif' not in b
    # a forged workspace header cannot reach another user's files
    b2 = {f['name'] for f in c.get('/api/files', headers={**auth('bob', 'builder'), 'x-visitor-id': 'alice'}).json()}
    assert 'a.tif' not in b2


@pytest.mark.parametrize('spec', ['alice', 'alice:', ':pw', 'a b:pw', 'alice:x,alice:y'])
def test_bad_account_lists_are_refused(spec):
    with pytest.raises(ValueError):
        server.parse_users(spec)


@needs_sockets
def test_launcher_picks_a_free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(); busy = s.getsockname()[1]
    try:
        assert launch.free_port('127.0.0.1', busy) != busy
    finally:
        s.close()
    assert launch.free_port('127.0.0.1', busy) == busy


def test_launcher_refuses_open_network_without_accounts(monkeypatch):
    monkeypatch.delenv('SEMLAB_USERS', raising=False)
    with pytest.raises(SystemExit):
        launch.check('0.0.0.0')
    monkeypatch.setenv('SEMLAB_USERS', 'a:b')
    launch.check('0.0.0.0')
    launch.check('127.0.0.1')
