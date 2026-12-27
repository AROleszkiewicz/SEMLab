"""Local-server hardening: no cross-site access to the API, no DNS rebinding, upload limits."""
import base64

import pytest
from fastapi.testclient import TestClient

import server

c = TestClient(server.app)
c.headers['x-visitor-id'] = 'test-security'          # never the real desktop workspace


def test_no_cors_headers_for_other_sites():
    r = c.get('/api/files', headers={'Origin': 'https://evil.example'})
    assert 'access-control-allow-origin' not in r.headers


@pytest.mark.parametrize('path,body', [('/api/files/delete', {'names': ['demo_grating.tif']}), ('/api/project', {'name': 'x'})])
def test_cross_site_writes_are_refused(path, body):
    r = c.post(path, json=body, headers={'Origin': 'https://evil.example'})
    assert r.status_code == 403
    assert 'demo_grating.tif' in {f['name'] for f in c.get('/api/files').json()}


def test_cross_site_upload_form_is_refused():
    r = c.post('/api/import', files={'file': ('x.txt', b'1')}, headers={'Origin': 'null'})
    assert r.status_code == 403


def test_same_origin_writes_work():
    r = c.post('/api/project', json={'name': 'SEMLab project'}, headers={'Origin': 'http://testserver'})
    assert r.status_code == 200


def test_dns_rebinding_host_is_refused_in_desktop_mode(monkeypatch):
    monkeypatch.delenv('SEMLAB_USERS', raising=False)
    r = c.get('/api/files', headers={'Host': 'attacker.example:8000'})
    assert r.status_code == 403
    for h in ('127.0.0.1:8000', 'localhost:8123', '[::1]:8000', 'testserver'):
        assert c.get('/api/project', headers={'Host': h}).status_code == 200, h


def test_any_host_allowed_with_accounts(monkeypatch):
    monkeypatch.setenv('SEMLAB_USERS', 'a:b')
    auth = {'Authorization': 'Basic ' + base64.b64encode(b'a:b').decode()}
    assert c.get('/api/project', headers={'Host': '192.168.1.20:8000', **auth}).status_code == 200


def test_upload_limit_is_300_mb():
    assert server.MAX_UPLOAD == 300_000_000
