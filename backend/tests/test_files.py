"""File management: folders, tags, notes, stars, rename, trash/restore, hide samples, project name, original download."""
import uuid

import pytest
from fastapi.testclient import TestClient

from conftest import fixture
import server


@pytest.fixture
def client():
    c = TestClient(server.app)
    c.headers['x-visitor-id'] = 'test-' + uuid.uuid4().hex
    yield c
    import shutil
    d = server.store(type('R', (), {'headers': c.headers})())
    for f in d.rglob('*'):
        f.chmod(0o755 if f.is_dir() else 0o644)
    shutil.rmtree(d)


def up(c, name, data=None, folder=None):
    r = c.post('/api/import', files={'file': (name, data if data is not None else fixture('zeiss.tif'))}, data={'folder': folder} if folder else None)
    assert r.status_code == 200, r.text


def cat(c):
    return {f['name']: f for f in c.get('/api/files').json()}


def test_catalog_marks_samples_and_imports(client):
    up(client, 'mine.tif')
    fs = cat(client)
    assert fs['mine.tif']['sample'] is False and fs['demo_grating.tif']['sample'] is True
    assert fs['mine.tif']['folder'] == '' and fs['mine.tif']['tags'] == [] and fs['mine.tif']['size'] > 0
    assert fs['mine.tif']['imported']


def test_folder_on_import_and_organise(client):
    up(client, 'a.tif', folder='Dose series/Day 1')
    assert cat(client)['a.tif']['folder'] == 'Dose series/Day 1'
    r = client.post('/api/files/meta', json=dict(names=['a.tif', 'demo_grating.tif'], folder='Pads', tags=['good', ' pads ', 'good'], note='checked', starred=True))
    assert r.status_code == 200, r.text
    fs = cat(client)
    for n in ('a.tif', 'demo_grating.tif'):
        assert fs[n]['folder'] == 'Pads' and fs[n]['tags'] == ['good', 'pads'] and fs[n]['note'] == 'checked' and fs[n]['starred']
    client.post('/api/files/meta', json=dict(names=['a.tif'], add_tags=['x'], remove_tags=['good']))
    assert cat(client)['a.tif']['tags'] == ['pads', 'x']


@pytest.mark.parametrize('bad', [dict(folder='../up'), dict(folder='a' * 300), dict(tags=['t'] * 60), dict(note='n' * 5000), dict(names=['missing.tif'], folder='x')])
def test_meta_rejects_bad_input(client, bad):
    up(client, 'a.tif')
    body = {'names': ['a.tif'], **bad}
    assert client.post('/api/files/meta', json=body).status_code == 422


def test_rename_keeps_content_meta_calibration_and_sidecar(client):
    up(client, 'jeol.tif', fixture('jeol.tif')); up(client, 'jeol.txt', fixture('jeol.txt'))
    client.post('/api/files/meta', json=dict(names=['jeol.tif'], tags=['t']))
    client.post('/api/calibrate', json=dict(image='jeol.tif', pixel=3.0))
    sha = cat(client)['jeol.tif']['sha256']
    r = client.post('/api/files/rename', json=dict(name='jeol.tif', new='run 7.tif'))
    assert r.status_code == 200, r.text
    fs = cat(client)
    assert 'jeol.tif' not in fs and fs['run 7.tif']['sha256'] == sha and fs['run 7.tif']['tags'] == ['t']
    assert fs['run 7.tif']['pixel'] == 3.0 and 'run 7.txt' in fs and fs['run 7.tif']['sidecar'] == 'run 7.txt'
    assert r.json()['renamed'] == {'jeol.tif': 'run 7.tif', 'jeol.txt': 'run 7.txt'}


@pytest.mark.parametrize('new', ['../x.tif', 'x.png', '', '.hidden.tif', 'demo_grating.tif', 'b.tif'])
def test_rename_rejects(client, new):
    up(client, 'a.tif'); up(client, 'b.tif', fixture('plain.tif'))
    assert client.post('/api/files/rename', json=dict(name='a.tif', new=new)).status_code == 422


def test_samples_cannot_be_renamed(client):
    assert client.post('/api/files/rename', json=dict(name='demo_grating.tif', new='x.tif')).status_code == 422


def test_trash_restore_and_empty(client):
    up(client, 'a.tif'); up(client, 'b.tif', fixture('plain.tif'))
    client.post('/api/files/meta', json=dict(names=['a.tif'], folder='F'))
    r = client.post('/api/files/delete', json=dict(names=['a.tif', 'demo_grating.tif']))
    assert r.status_code == 200, r.text
    fs = cat(client)
    assert 'a.tif' not in fs and 'demo_grating.tif' not in fs and 'b.tif' in fs
    t = {x['name']: x for x in client.get('/api/trash').json()}
    assert set(t) == {'a.tif', 'demo_grating.tif'} and t['demo_grating.tif']['sample'] and t['a.tif']['folder'] == 'F'
    client.post('/api/trash/restore', json=dict(names=['a.tif', 'demo_grating.tif']))
    fs = cat(client)
    assert fs['a.tif']['folder'] == 'F' and 'demo_grating.tif' in fs and client.get('/api/trash').json() == []
    client.post('/api/files/delete', json=dict(names=['a.tif', 'b.tif']))
    r = client.post('/api/trash/empty', json=dict(names=['a.tif']))
    assert r.status_code == 200 and [x['name'] for x in client.get('/api/trash').json()] == ['b.tif']
    client.post('/api/trash/empty', json={})
    assert client.get('/api/trash').json() == []
    up(client, 'a.tif')                                        # the name is free again


def test_restore_refuses_to_overwrite(client):
    up(client, 'a.tif')
    client.post('/api/files/delete', json=dict(names=['a.tif']))
    up(client, 'a.tif', fixture('plain.tif'))
    assert client.post('/api/trash/restore', json=dict(names=['a.tif'])).status_code == 422


def test_original_download_is_byte_identical(client):
    up(client, 'a.tif')
    r = client.get('/api/original', params=dict(name='a.tif'))
    assert r.status_code == 200 and r.content == fixture('zeiss.tif')
    assert 'attachment' in r.headers['content-disposition'] and 'a.tif' in r.headers['content-disposition']
    assert client.get('/api/original', params=dict(name='../server.py')).status_code in (404, 422)


def test_project_name(client):
    assert client.get('/api/project').json()['name'] == 'SEMLab project'
    assert client.post('/api/project', json=dict(name='  Dose test 12/2026 ')).json()['name'] == 'Dose test 12/2026'
    assert client.get('/api/project').json()['name'] == 'Dose test 12/2026'
    assert client.post('/api/project', json=dict(name='')).status_code == 422


def test_project_export_and_import_keep_organisation(client):
    up(client, 'a.tif', folder='F')
    client.post('/api/files/meta', json=dict(names=['a.tif'], tags=['k'], note='n'))
    client.post('/api/project', json=dict(name='P1'))
    z = client.post('/api/export/project', json=dict(version=1, entries=[])).content
    other = TestClient(server.app); other.headers['x-visitor-id'] = 'test-' + uuid.uuid4().hex
    try:
        r = other.post('/api/import', files={'file': ('p.semlab', z)})
        assert r.status_code == 200, r.text
        fs = cat(other)
        assert fs['a.tif']['folder'] == 'F' and fs['a.tif']['tags'] == ['k'] and fs['a.tif']['note'] == 'n'
        assert other.get('/api/project').json()['name'] == 'P1'
    finally:
        import shutil
        d = server.store(type('R', (), {'headers': other.headers})())
        for f in d.rglob('*'):
            f.chmod(0o755 if f.is_dir() else 0o644)
        shutil.rmtree(d)
