"""Workspace API: sidecar pairing, thumbnails, caching and the guarantee that originals are never modified."""
import hashlib
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import fixture
import server

TOOLS = [('distance', dict(points=[[10, 50], [200, 50]])), ('angle', dict(points=[[10, 10], [50, 50], [90, 10]])),
         ('profile', dict(points=[[56, 100], [84, 100]], width=5, fit='line')), ('grains', {}), ('fft', {}), ('filters', {}), ('features', {})]


@pytest.fixture
def client():
    c = TestClient(server.app)
    c.headers['x-visitor-id'] = 'test-' + uuid.uuid4().hex
    yield c
    d = server.store(type('R', (), {'headers': c.headers})())
    for f in d.iterdir():
        f.chmod(0o644); f.unlink()
    d.rmdir()


def upload(c, name, data=None):
    r = c.post('/api/import', files={'file': (name, data if data is not None else fixture(name))})
    assert r.status_code == 200, r.text
    return r


def entry(c, name):
    return next(f for f in c.get('/api/files').json() if f['name'] == name)


def test_sidecar_pairs_with_image_in_either_order(client):
    upload(client, 'jeol.tif')
    assert entry(client, 'jeol.tif')['pixel'] is None
    upload(client, 'jeol.txt')
    e = entry(client, 'jeol.tif')
    assert e['pixel'] == pytest.approx(10) and e['vendor'] == 'JEOL' and e['sidecar'] == 'jeol.txt'
    assert entry(client, 'jeol.txt')['kind'] == 'sidecar'
    upload(client, 'hitachi.txt'); upload(client, 'hitachi.tif')
    assert entry(client, 'hitachi.tif')['pixel'] == pytest.approx(1.25)
    r = client.post('/api/tool/distance', json=dict(image='jeol.tif', points=[[0, 0], [100, 0]]))
    assert r.json()['value'] == pytest.approx(1000) and r.json()['unit'] == 'nm'


def test_thumbnail(client):
    import cv2, numpy as np
    upload(client, 'zeiss.tif')
    r = client.get('/api/thumb', params=dict(name='zeiss.tif'))
    assert r.status_code == 200 and r.headers['content-type'] == 'image/jpeg'
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_GRAYSCALE)
    assert max(img.shape) == 160 and img.shape == (120, 160)


def test_originals_unchanged_by_every_tool(client):
    upload(client, 'zeiss.tif')
    p = server.files(type('R', (), {'headers': client.headers})())['zeiss.tif']
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    for name, params in TOOLS:
        r = client.post('/api/tool/' + name, json=dict(image='zeiss.tif', **params))
        assert r.status_code == 200, (name, r.text)
    assert hashlib.sha256(p.read_bytes()).hexdigest() == before == hashlib.sha256(fixture('zeiss.tif')).hexdigest()
    assert not p.stat().st_mode & 0o222          # stored read-only


def test_rejects_overwrite_and_bad_names(client):
    upload(client, 'zeiss.tif')
    r = client.post('/api/import', files={'file': ('zeiss.tif', fixture('thermo.tif'))})
    assert r.status_code == 422
    for bad in ('../x.tif', '.hidden.tif'):
        assert client.post('/api/import', files={'file': (bad, fixture('plain.tif'))}).status_code == 422


def test_manual_calibration(client):
    upload(client, 'plain.tif')
    assert entry(client, 'plain.tif')['pixel'] is None
    assert client.post('/api/calibrate', json=dict(image='plain.tif', pixel=2.0, how='scale bar 500 nm = 250 px')).status_code == 200
    e = entry(client, 'plain.tif')
    assert e['pixel'] == 2.0 and e['source'] == 'Manual: scale bar 500 nm = 250 px'
    r = client.post('/api/tool/distance', json=dict(image='plain.tif', points=[[0, 0], [100, 0]])).json()
    assert r['value'] == pytest.approx(200) and r['unit'] == 'nm'
    proj = client.post('/api/export/project', json=dict(version=1, entries=[])).content
    assert client.post('/api/calibrate', json=dict(image='plain.tif', pixel=None)).status_code == 200
    assert entry(client, 'plain.tif')['pixel'] is None
    upload(client, 'w.semlab', proj)
    assert entry(client, 'plain.tif')['pixel'] == 2.0
    for bad in (0, -1, 'abc'):
        assert client.post('/api/calibrate', json=dict(image='plain.tif', pixel=bad)).status_code == 422


def test_project_pictures_must_be_embedded(client):
    """A project file from somebody else must not make the page fetch a picture from an address of its author's choosing."""
    import io, json, zipfile
    kept = 'data:image/png;base64,iVBORw0KGgo='
    text = '1.70 12\n1.74 80\n1.78 15'
    entries = [dict(id='a', image='plain.tif', overlay='https://example.org/o.png', spectrum='//example.org/s.png', illustration='http://example.org/i.png',
                    preview='javascript:alert(1)', xz='ftp://example.org/x', yz=kept, note='see https://example.org/paper',
                    params=dict(spectrum=text), provenance=dict(params=dict(spectrum='ab' * 32))),
               dict(id='b', image='plain.tif', overlay=kept, spectrum=kept, value=3)]
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('project.json', json.dumps(dict(version=1, entries=entries)))
    r = client.post('/api/import', files={'file': ('p.semlab', b.getvalue())})
    assert r.status_code == 200
    first, second = r.json()['state']['entries']
    assert [first[k] for k in ('overlay', 'spectrum', 'illustration', 'preview', 'xz')] == [None] * 5 and first['yz'] == kept
    assert first['note'] == 'see https://example.org/paper'                       # text is not a picture and stays
    assert first['params'] == dict(spectrum=text) and first['provenance'] == dict(params=dict(spectrum='ab' * 32))   # a pasted spectrum and its hash stay
    assert second == entries[1]


def test_bad_calibration_in_project_is_ignored(client):
    import io, json, zipfile
    upload(client, 'plain.tif')
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('project.json', json.dumps(dict(version=1, entries=[])))
        z.writestr('calibration.json', '{"plain.tif": {"pixel": NaN, "how": 5}, "x.tif": {"pixel": true}, "zeiss.tif": {"pixel": 3, "how": ["x"]}}')
    upload(client, 'p.semlab', b.getvalue())
    files = client.get('/api/files')
    assert files.status_code == 200
    assert next(f for f in files.json() if f['name'] == 'plain.tif')['pixel'] is None
    assert client.post('/api/calibrate', json=dict(image=['plain.tif'], pixel=1)).status_code == 422
    assert client.post('/api/calibrate', json=dict(image='Group_2_EBL-1.dxf', pixel=1)).status_code == 422


def test_manual_calibration_reaches_compare_and_pdf(client):
    upload(client, 'plain.tif')
    client.post('/api/calibrate', json=dict(image='plain.tif', pixel=2.0))
    pdf = client.post('/api/export/pdf', json=dict(entries=[])).content
    assert pdf.startswith(b'%PDF')
    import server as S
    req = type('R', (), {'headers': client.headers})()
    assert S.load(req, 'plain.tif')[2]['pixel'] == 2.0


def test_display_levels_exclude_info_bar(client):
    upload(client, 'zeiss.tif')
    r = client.get('/api/levels', params=dict(name='zeiss.tif')).json()
    assert r['data_height'] == 224 and len(r['hist']) == 256
    assert sum(r['hist']) == 224 * 320
    assert 20 < r['lo'] < 60 and 180 < r['hi'] < 230          # grating levels 40 / 200, bar (0 / 255) excluded


def test_image_export_burns_in_scale_bar_and_layers(client):
    import cv2
    import numpy as np
    upload(client, 'zeiss.tif')
    before = hashlib.sha256(fixture('zeiss.tif')).hexdigest()
    over = np.zeros((240, 320, 4), np.uint8)
    over[10:20, 10:20] = (0, 0, 255, 255)                       # opaque red square layer
    url = 'data:image/png;base64,' + __import__('base64').b64encode(cv2.imencode('.png', over)[1]).decode()
    ents = [{'image': 'zeiss.tif', 'overlay': url, 'name': 'L'}, {'image': 'zeiss.tif', 'points': [[50, 50], [150, 50]], 'name': 'D'},
            {'image': 'other.tif', 'overlay': url}]
    r = client.post('/api/export/image', json={'image': 'zeiss.tif', 'entries': ents})
    assert r.status_code == 200 and r.headers['content-type'] == 'image/png'
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    assert img.shape[:2] == (224, 320)                          # 16-row info bar cropped
    assert tuple(img[15, 15]) == (0, 0, 255)                    # layer composited
    assert hashlib.sha256(server.store(type('R', (), {'headers': client.headers})()).joinpath('zeiss.tif').read_bytes()).hexdigest() == before
    r = client.post('/api/export/image', json={'image': 'zeiss.tif', 'entries': [], 'layers': False, 'crop_bar': False, 'format': 'tif'})
    assert r.headers['content-type'] == 'image/tiff'
    assert client.post('/api/export/image', json={'image': 'missing.tif'}).status_code in (404, 422)


def test_drift_tool_against_a_reference(client):
    upload(client, 'zeiss.tif')
    upload(client, 'tescan.tif')
    from conftest import private
    upload(client, 'Group_2_18.tif', private('Group_2_18.tif'))
    upload(client, 'Group_2_18-1.tif', private('Group_2_18-1.tif'))      # same scene, saved twice
    r = client.post('/api/tool/drift', json={'image': 'Group_2_18-1.tif', 'reference': 'Group_2_18.tif'})
    assert r.status_code == 200, r.text
    j = r.json()
    assert abs(j['dx_px']) < 0.1 and abs(j['dy_px']) < 0.1 and j['kind'] == 'drift' and j['overlay'].startswith('data:image/png')
    assert j['confidence'] == 'high'
    bad = client.post('/api/tool/drift', json={'image': 'zeiss.tif', 'reference': 'tescan.tif'})
    assert bad.status_code == 422 and 'Pixel sizes differ' in bad.json()['detail']
    assert client.post('/api/tool/drift', json={'image': 'zeiss.tif', 'reference': 'nope.tif'}).status_code == 422
    assert client.post('/api/tool/drift', json={'image': 'zeiss.tif', '_ref': [1, 2, 3]}).status_code == 422


def test_image_export_rejects_bad_client_layers(client):
    import base64 as b64
    upload(client, 'zeiss.tif')
    huge = b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR' + (40000).to_bytes(4, 'big') + (40000).to_bytes(4, 'big') + b'\x08\x06\x00\x00\x00'
    ents = [{'image': 'zeiss.tif', 'overlay': 'data:image/png;base64,' + b64.b64encode(huge).decode()},
            {'image': 'zeiss.tif', 'points': [[float('nan'), 1], [5, 5]], 'value': 1, 'unit': 'nm'},
            {'image': 'zeiss.tif', 'points': [[1e30, 1], [5, 5]], 'value': 1, 'unit': 'nm'}]
    r = client.post('/api/export/image', content=__import__('json').dumps({'image': 'zeiss.tif', 'entries': ents}).replace('NaN', '1e999'),
                    headers={'content-type': 'application/json'})
    assert r.status_code == 200
    assert client.post('/api/tool/distance', json={'points': [[0, 0], [1, 1]]}).status_code == 422


def test_eds_maps_import_and_overlay(client):
    import cv2
    import numpy as np
    upload(client, 'zeiss.tif')
    m = np.zeros((60, 80, 3), np.uint8)
    m[:, :40, 2] = 220                                          # red-tinted Si map, left half
    upload(client, 'Si Ka1.png', cv2.imencode('.png', m)[1].tobytes())
    e = entry(client, 'Si Ka1.png')
    assert e['kind'] == 'map' and e['element'] == 'Si' and (e['width'], e['height']) == (80, 60)
    r = client.post('/api/tool/eds', json={'image': 'zeiss.tif', 'maps': [{'name': 'Si Ka1.png', 'element': 'Si'}]})
    assert r.status_code == 200, r.text
    assert abs(r.json()['elements'][0]['area_fraction'] - 50) < 2
    assert client.post('/api/tool/eds', json={'image': 'zeiss.tif', 'maps': [{'name': 'nope.png'}]}).status_code == 422
    bad = client.post('/api/import', files={'file': ('junk.png', b'not an image')})
    assert bad.status_code == 422


def test_batch_runs_recorded_steps_over_images(client):
    import json as js
    exp = js.loads((Path(__file__).parent / 'fixtures' / 'expected.json').read_text())
    for n in ('zeiss.tif', 'thermo.tif', 'tescan.tif'):
        upload(client, n)
    steps = [{'tool': 'fft', 'params': {}}, {'tool': 'distance', 'params': {'points': [[10, 10], [110, 10]]}}]
    r = client.post('/api/batch', json={'images': ['zeiss.tif', 'thermo.tif', 'tescan.tif', 'gone.tif'], 'steps': steps})
    assert r.status_code == 200, r.text
    rows = r.json()['rows']
    fft = {q['image']: q for q in rows if q['step'] == 0}
    for n in ('zeiss', 'thermo', 'tescan'):
        px = exp['pixel_nm'][n]
        assert fft[n + '.tif']['value'] == pytest.approx(20 * px, rel=0.02) and fft[n + '.tif']['unit'] == 'nm'
    dist = {q['image']: q['value'] for q in rows if q['step'] == 1 and 'error' not in q}
    assert dist['thermo.tif'] == pytest.approx(100 * 2.5, rel=1e-3)
    assert any(q['image'] == 'gone.tif' and q.get('error') for q in rows)
    assert 'overlay' not in rows[0] and 'spectrum' not in rows[0]
    full = client.post('/api/batch', json={'images': ['zeiss.tif'], 'steps': steps[:1], 'full': True}).json()
    assert 'spectrum' in full['rows'][0]['result']


def test_batch_rejects_bad_requests(client):
    assert client.post('/api/batch', json={'images': [], 'steps': [{'tool': 'fft'}]}).status_code == 422
    assert client.post('/api/batch', json={'images': ['a.tif'], 'steps': [{'tool': 'nope'}]}).status_code == 422
    assert client.post('/api/batch', json={'images': ['a.tif'] * 501, 'steps': [{'tool': 'fft'}]}).status_code == 422


def test_compare_groups_by_magnification_on_fixtures(client):
    """Fixtures with different pixel sizes land in separate groups; the two TESCAN copies (same 4 nm/px) share one."""
    for n in ('zeiss.tif', 'tescan.tif', 'tescan_hdr.tif', 'tescan_hdr.hdr', 'jeol.tif', 'jeol.txt'):
        upload(client, n)
    r = client.post('/api/compare', json={})
    assert r.status_code == 200, r.text
    groups = {g['pixel']: sorted(i['name'] for i in g['images']) for g in r.json()}
    assert groups[4.0] == ['tescan.tif', 'tescan_hdr.tif']
    assert groups[5.0] == ['zeiss.tif'] and groups[10.0] == ['jeol.tif']
