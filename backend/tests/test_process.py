"""Processing that saves a new image: exact pixels, calibration, provenance, originals untouched."""
import io

import numpy as np
import pytest
import tifffile
from fastapi import HTTPException
from scipy.ndimage import gaussian_filter

import process
from test_imports import pixels, tif
from test_workspace import client, entry, upload  # noqa: F401

RNG = np.random.default_rng(3)
IMG = RNG.integers(0, 255, (64, 80), np.uint8)


def go(a, *ops, pixel=2.0, other=None):
    return process.apply(a, pixel, list(ops), other)


def test_exact_geometry():
    assert np.array_equal(go(IMG, dict(do='crop', x=10, y=5, w=20, h=30))[0], IMG[5:35, 10:30])
    assert np.array_equal(go(IMG, dict(do='rotate', angle=90))[0], np.rot90(IMG))
    assert np.array_equal(go(IMG, dict(do='rotate', angle=-90))[0], np.rot90(IMG, -1))
    assert np.array_equal(go(IMG, dict(do='flip', axis='vertical'))[0], IMG[::-1])
    assert np.array_equal(go(IMG, dict(do='invert'))[0], 255 - IMG)
    r, px, _ = go(IMG, dict(do='bin', factor=4))
    assert r.shape == (16, 20) and px == 8 and r.dtype == np.uint8 and abs(r[0, 0] - IMG[:4, :4].mean()) <= .5


@pytest.mark.parametrize('angle', [10, 40, 60, 100, 200, 290, -15])
def test_rotation_direction_and_no_empty_corners(angle):
    y, x = np.mgrid[:400, :500]
    a = (128 + 80 * np.sin(2 * np.pi * x / 20)).astype(np.float32)            # wave vector along +x
    r = go(a, dict(do='rotate', angle=angle))[0]
    from plugins import fft
    q = fft.run(r, process.view8(r), dict(pixel=None), {})
    got = next(s['value'] for s in q['stats'] if 'ngle' in s['name'] or 'irection' in s['name']) if isinstance(q.get('stats'), list) else q['angle']
    assert abs((got - angle + 90) % 180 - 90) < .6 and q['value'] == pytest.approx(20, rel=.01)
    assert min(r.shape) > 150


def test_denoising_reduces_error():
    clean = np.where(gaussian_filter(RNG.normal(0, 1, (200, 200)), 6) > 0, 170., 70.)
    noisy = clean + RNG.normal(0, 15, clean.shape)
    assert process.noise_sigma(noisy) == pytest.approx(15, rel=.12)
    for m in ('nlm', 'tv'):
        r = go(noisy.astype(np.float32), dict(do=m))[0]
        assert np.sqrt(((r - clean) ** 2).mean()) < 7, m


def test_deconvolution_sharpens_towards_truth():
    clean = np.zeros((120, 120)); clean[:, 40:60] = 100; clean += 20
    blur = gaussian_filter(clean, 2.)
    r = go(blur.astype(np.float32), dict(do='deconvolve', sigma=2, iterations=50))[0]
    assert ((r - clean) ** 2).mean() < .5 * ((blur - clean) ** 2).mean()


def test_flatten_and_destripe_recover_the_scene():
    y, x = np.mgrid[:200, :240]
    scene = np.where((x // 30) % 3 == 0, 160., 90.)
    r = go((scene + .2 * x + .1 * y).astype(np.float32), dict(do='flatten', order=1))[0]
    assert np.std(r - scene) < 4
    off = RNG.normal(0, 8, 200)
    r = go((scene + off[:, None] + RNG.normal(0, 2, scene.shape)).astype(np.float32), dict(do='destripe'))[0]
    assert np.std((r - scene).mean(1)) < .35 * off.std()


def test_arithmetic_and_alignment():
    big = gaussian_filter(RNG.normal(0, 1, (220, 220)), 3) * 200 + 100
    a, b = big[10:210, 10:210], big[7:207, 15:215]                       # b shows the scene shifted by (-5, +3)
    r, _, log = go(a, dict(do='math', op='subtract', image='b.tif', align=True), other=lambda n: (b, 2.0, 'x'))
    assert abs(log[0]['dx'] + 5) < .2 and abs(log[0]['dy'] - 3) < .2 and np.std(r[20:-20, 20:-20]) < .1 * a.std()
    assert np.allclose(go(IMG, dict(do='math', op='multiply', constant=2))[0], IMG * 2.)
    with pytest.raises(HTTPException):
        go(IMG, dict(do='math', op='add', image='b'), other=lambda n: (b, 2.0, 'x'))
    with pytest.raises(HTTPException):
        go(a, dict(do='math', op='add', image='b'), other=lambda n: (b, 3.0, 'x'))


@pytest.mark.parametrize('ops', [[], 'x', [dict(do='nope')], [dict(do='crop')], [dict(do='bin', factor='nan')], [dict(do='bin', factor=99)], [dict(do='crop', x=0, y=0, w=2, h=2)],
                                 [dict(do='crop', x='inf', y=0, w=9, h=9)], [dict(do='bin', factor=2)] * 21])
def test_bad_steps_are_refused(client, ops):  # noqa: F811
    upload(client, 'zeiss.tif')
    assert client.post('/api/derive', json=dict(image='zeiss.tif', steps=ops)).status_code == 422


def test_derive_keeps_calibration_provenance_and_original(client):  # noqa: F811
    upload(client, 'zeiss.tif')
    before = client.get('/api/original', params=dict(name='zeiss.tif')).content
    r = client.post('/api/derive', json=dict(image='zeiss.tif', steps=[dict(do='crop', x=20, y=20, w=200, h=100), dict(do='bin', factor=2)]))
    assert r.status_code == 200, r.text
    n = r.json()['names'][0]
    e = entry(client, n)
    assert (e['width'], e['height'], e['dtype']) == (100, 50, 'uint8') and e['pixel'] == pytest.approx(10) and e['voltage'] == '5.0 kV'
    assert e['raw']['Made from'] == 'zeiss.tif' and 'factor 2' in e['raw']['Processing']
    assert client.get('/api/original', params=dict(name='zeiss.tif')).content == before
    p = client.post('/api/tool/fft', json=dict(image=n)).json()
    assert p['value'] == pytest.approx(100, rel=.02)                      # 20 px × 5 nm, whatever the binning
    assert client.post('/api/derive', json=dict(image='zeiss.tif', steps=[dict(do='invert')], new_name=n)).status_code == 422
    assert client.post('/api/derive', json=dict(image='zeiss.tif', steps=[dict(do='invert')], new_name='../x.tif')).status_code == 422


def test_manual_calibration_is_carried_over_and_info_bar_dropped(client):  # noqa: F811
    upload(client, 'plain.tif')
    client.post('/api/calibrate', json=dict(image='plain.tif', pixel=3))
    n = client.post('/api/derive', json=dict(image='plain.tif', steps=[dict(do='gaussian', sigma=1)])).json()['names'][0]
    e = entry(client, n)
    assert e['pixel'] == pytest.approx(3) and e['height'] == 224


def test_preview_saves_nothing_and_batch_reports_errors(client):  # noqa: F811
    upload(client, 'zeiss.tif'); upload(client, 'small.tif', tif(np.zeros((9, 9), np.uint8)))
    k = len(client.get('/api/files').json())
    p = client.post('/api/derive', json=dict(image='zeiss.tif', steps=[dict(do='levels', gamma=2)], preview=True)).json()
    assert p['preview'].startswith('data:image/png') and len(client.get('/api/files').json()) == k
    r = client.post('/api/derive', json=dict(images=['zeiss.tif', 'small.tif'], steps=[dict(do='bin', factor=4)])).json()
    assert r['names'] == ['zeiss_bin.tif'] and r['errors'][0]['image'] == 'small.tif'


def test_16_bit_stays_16_bit_and_miniswhite_is_not_inverted_twice(client):  # noqa: F811
    a = RNG.integers(0, 60000, (200, 250)).astype(np.uint16)
    upload(client, 'w.tif', tif(a, photometric='miniswhite'))
    n = client.post('/api/derive', json=dict(image='w.tif', steps=[dict(do='crop', x=0, y=0, w=250, h=200)])).json()['names'][0]
    q = pixels(client, n)
    assert q.dtype == np.uint16 and np.array_equal(q, 65535 - a)


def test_forged_description_is_harmless():
    import vendors
    for d in ('{"semlab": 1, "pixel_nm": "x"}', '{"semlab": 1, "pixel_nm": -5, "parents": 3, "steps": [1, {"do": 2}], "meta": []}', '{"semlab"'):
        with tifffile.TiffFile(io.BytesIO(tif(np.zeros((9, 9), np.uint8), description=d, metadata=None))) as t:
            assert vendors.read(t)['pixel'] is None
