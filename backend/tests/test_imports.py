"""Stacks, colour pictures and the empty-install fallback."""
import io
import json

import cv2
import ezdxf
import numpy as np
import pytest
import tifffile

import imports
import server
from conftest import DEMO
from test_workspace import client, entry, upload  # noqa: F401

TRUTH = json.loads((DEMO / 'truth.json').read_text())


def tif(a, **kw):
    b = io.BytesIO(); tifffile.imwrite(b, a, **kw); return b.getvalue()


def pixels(c, name):
    return tifffile.imread(io.BytesIO(c.get('/api/original', params=dict(name=name)).content))


def test_missing_and_empty_samples_fall_back_to_demo(monkeypatch, tmp_path):
    monkeypatch.undo()
    (tmp_path / 'demo').mkdir()
    monkeypatch.setattr(server, 'root', tmp_path)
    assert server.sample_dir() == tmp_path / 'demo'
    (tmp_path / 'samples').mkdir(); (tmp_path / 'samples' / '.DS_Store').write_bytes(b'x')
    assert server.sample_dir() == tmp_path / 'demo'
    (tmp_path / 'samples' / 'a.tif').write_bytes(b'x')
    assert server.sample_dir() == tmp_path / 'samples'


def test_fresh_workspace_lists_demo_images(client):  # noqa: F811
    fs = {f['name']: f for f in client.get('/api/files').json()}
    assert fs['demo_grating.tif']['pixel'] == pytest.approx(2.5) and fs['demo_stack.tif']['kind'] == 'stack' and fs['demo_stack.tif']['frames'] == 8
    assert client.get('/api/thumb', params=dict(name='demo_stack.tif')).status_code == 200


def test_register_finds_known_drift():
    st = imports.frames((DEMO / 'demo_stack.tif').read_bytes(), 'demo_stack.tif')
    sh = np.array(imports.register(st))
    k = np.arange(8)
    assert np.abs(sh[:, 0] - TRUTH['stack']['dx'] * k).max() < .3 and np.abs(sh[:, 1] - TRUTH['stack']['dy'] * k).max() < .3


def test_projections_match_numpy(client):  # noqa: F811
    st = np.random.default_rng(1).integers(0, 60000, (5, 40, 50)).astype(np.uint16)
    upload(client, 's.tif', tif(st, photometric='minisblack'))
    f = dict(mean=st.mean(0), median=np.median(st, 0), max=st.max(0), min=st.min(0), sd=st.std(0, ddof=1))
    for op, want in f.items():
        r = client.post('/api/convert', json=dict(name='s.tif', op=op))
        assert r.status_code == 200, r.text
        assert np.allclose(pixels(client, r.json()['name']), want, rtol=1e-5), op
    r = client.post('/api/convert', json=dict(name='s.tif', op='frame', frame=2)).json()
    assert r['name'] == 's_frame3.tif' and np.array_equal(pixels(client, r['name']), st[2])
    r = client.post('/api/convert', json=dict(name='s.tif', op='max', first=2, last=3)).json()
    assert np.array_equal(pixels(client, r['name']), st[1:3].max(0))
    assert entry(client, r['name'])['raw']['Made from'] == 's.tif'


def test_aligned_mean_is_sharper_and_less_noisy(client):  # noqa: F811
    r = client.post('/api/convert', json=dict(name='demo_stack.tif', op='mean', aligned=True)).json()
    a = pixels(client, r['name'])
    b = pixels(client, client.post('/api/convert', json=dict(name='demo_stack.tif', op='mean')).json()['name'])
    assert len(r['shifts']) == 8 and a.shape[1] <= 256 - 20 and a.std() > 1.2 * b.std()


@pytest.mark.parametrize('body', [dict(op='nope'), dict(op='frame', frame=99), dict(op='mean', first=5, last=2), dict(op='mean', channel='x', first='q')])
def test_bad_conversions(client, body):  # noqa: F811
    assert client.post('/api/convert', json=dict(name='demo_stack.tif', **body)).status_code == 422


def test_stack_cannot_be_measured_but_does_not_break_other_routes(client):  # noqa: F811
    assert client.post('/api/tool/fft', json=dict(image='demo_stack.tif')).status_code == 422
    assert client.post('/api/export/pdf', json=dict(entries=[])).status_code == 200


def test_grey_rgb_opens_directly_and_colour_needs_conversion(client):  # noqa: F811
    g = np.random.default_rng(0).integers(0, 255, (50, 60), np.uint8)
    upload(client, 'grey.tif', tif(np.dstack([g, g, g]), photometric='rgb'))
    assert entry(client, 'grey.tif')['kind'] == 'image'
    assert client.post('/api/tool/psd', json=dict(image='grey.tif')).status_code == 200
    c = np.dstack([g, g // 2, g // 3])
    upload(client, 'col.tif', tif(c, photometric='rgb'))
    e = entry(client, 'col.tif')
    assert e['kind'] == 'colour' and (e['width'], e['height']) == (60, 50)
    r = client.post('/api/convert', json=dict(name='col.tif', channel='g')).json()
    assert r['name'] == 'col_gray.tif' and np.array_equal(pixels(client, 'col_gray.tif'), g // 2)


def test_png_and_jpeg_become_images(client):  # noqa: F811
    g = np.random.default_rng(0).integers(0, 255, (50, 60), np.uint8)
    upload(client, 'p.png', cv2.imencode('.png', np.dstack([g // 3, g // 2, g]))[1].tobytes())          # OpenCV writes B, G, R
    r = client.post('/api/convert', json=dict(name='p.png', channel='r')).json()
    assert np.array_equal(pixels(client, r['name']), g) and entry(client, r['name'])['pixel'] is None
    assert entry(client, 'p.png')['kind'] == 'map'                                                      # still usable as an element map


def test_embedded_preview_page_is_not_a_stack(client):  # noqa: F811
    b = io.BytesIO()
    with tifffile.TiffWriter(b) as w:
        w.write(np.zeros((40, 50), np.uint8) + 9, photometric='minisblack'); w.write(np.zeros((10, 12), np.uint8), photometric='minisblack')
    upload(client, 'prev.tif', b.getvalue())
    assert entry(client, 'prev.tif')['kind'] == 'image'


def test_dxf_blocks_are_opened():
    doc = ezdxf.new(); doc.units = 13
    blk = doc.blocks.new('CELL')
    blk.add_lwpolyline([(0, 0), (1, 0), (1, 1), (0, 1)], close=True, dxfattribs=dict(layer='A'))
    outer = doc.blocks.new('ROW')
    outer.add_blockref('CELL', (0, 0)); outer.add_blockref('CELL', (3, 0))
    doc.modelspace().add_blockref('ROW', (10, 20), dxfattribs=dict(rotation=90))
    s = io.StringIO(); doc.write(s)
    layers, nm = server.drawing(s.getvalue().encode())
    q = [np.array(p) for p in layers['A']]
    assert len(q) == 2 and nm == 1000
    assert sorted(tuple(np.round((p.min(0) + p.max(0)) / 2, 6)) for p in q) == [(9.5, 20.5), (9.5, 23.5)]
