"""Quality, calibration check, grain size, fibres and trained segmentation against images with known answers."""
import json

import numpy as np
import pytest
from fastapi import HTTPException
from scipy.ndimage import gaussian_filter
from scipy.special import expit

from conftest import DEMO
from core import decode
from plugins import calcheck, classify, fibres, grainsize, quality
from test_workspace import client, entry, upload  # noqa: F401

TRUTH = json.loads((DEMO / 'truth.json').read_text())
RNG = np.random.default_rng(5)


def demo(n):
    return decode((DEMO / f'demo_{n}.tif').read_bytes())


def im(x):
    v = np.clip(np.rint(x), 0, 255).astype(np.uint8)
    return v, v, dict(pixel=None)


def check(r, name):
    return next(c for c in r['checks'] if c['name'] == name)


def blobs(sy, sx, noise=4.):
    y, x = np.mgrid[:500, :500]
    a = np.zeros((500, 500))
    for cx in range(40, 480, 60):
        for cy in range(40, 480, 60):
            a[np.hypot(x - cx, y - cy) < 18] = 1
    return 60 + 120 * gaussian_filter(a, (sy, sx)) + RNG.normal(0, noise, a.shape)


@pytest.mark.parametrize('s', [1.0, 1.5, 2.5])
def test_edge_blur_and_noise_are_recovered(s):
    r = quality.run(*im(blobs(s, s)), {})
    assert check(r, 'Edge blur (σ)')['value'] == pytest.approx(s, rel=.15)
    assert check(r, 'Noise (σ)')['value'] == pytest.approx(4, rel=.1)
    assert check(r, 'Blur direction ratio')['value'] < 1.2 and r['verdict'] == 'Good for measurement'


def test_astigmatic_blur_is_flagged_with_its_direction():
    r = quality.run(*im(blobs(1.0, 2.6)), {})
    c = check(r, 'Blur direction ratio')
    assert c['value'] > 1.6 and c['state'] != 'good' and 'along 0°' in c['text']


def test_charging_lines_and_clipping_are_flagged():
    b = blobs(1.2, 1.2)
    y = np.arange(500)[:, None]
    assert check(quality.run(*im(b * .7 + .14 * y), {}), 'Brightness drift')['state'] in ('warn', 'bad')
    assert check(quality.run(*im(b + RNG.normal(0, 8, (500, 1))), {}), 'Scan-line noise')['state'] == 'warn'
    assert check(quality.run(*im(b * 2.2 - 80), {}), 'Clipped pixels')['state'] == 'bad'


def test_calibration_check_on_the_demo_grating():
    r = calcheck.run(*demo('grating'), dict(pitch=200, u_pitch=1))
    assert r['value'] == pytest.approx(200, rel=1e-3) and r['agrees'] and r['u_rel'] == pytest.approx(.005, rel=.1)


@pytest.mark.parametrize('ang', [0, 33, 90, 120])
def test_calibration_check_finds_a_wrong_pixel_size(ang):
    y, x = np.mgrid[:400, :500]
    t = np.radians(ang)
    a, v, _ = im(120 + 60 * np.sign(np.sin(2 * np.pi * (x * np.cos(t) - y * np.sin(t)) / 17.3)) + RNG.normal(0, 10, x.shape))
    r = calcheck.run(a, v, dict(pixel=10.0), dict(pitch=180))              # true pixel size: 180 / 17.3
    assert r['pixel_new'] == pytest.approx(180 / 17.3, rel=2e-3) and not r['agrees'] and abs((r['direction'] - ang + 90) % 180 - 90) < .3


def test_calibration_check_refuses_nonsense():
    a, v, m = im(RNG.normal(120, 20, (300, 300)))
    for p in (dict(pitch=50), {}, dict(pitch='x'), dict(pitch=-3)):
        with pytest.raises(HTTPException):
            calcheck.run(a, v, dict(pixel=5.0), p)


def test_correction_can_be_applied_to_several_images_with_uncertainty(client):  # noqa: F811
    upload(client, 'zeiss.tif'); upload(client, 'thermo.tif')
    assert client.post('/api/calibrate', json=dict(images=['zeiss.tif', 'thermo.tif'], scale=1.02, how='grating', u_rel=.01)).status_code == 200
    assert entry(client, 'zeiss.tif')['pixel'] == pytest.approx(5.1) and entry(client, 'thermo.tif')['pixel'] == pytest.approx(2.55)
    b = client.post('/api/tool/distance', json=dict(image='zeiss.tif', points=[[10, 10], [110, 10]])).json()['budget']
    assert b['calibration'] == pytest.approx(5.1, rel=1e-3) and b['expanded'] == pytest.approx(2 * b['combined'], rel=1e-3) and b['measurement'] is None
    f = client.post('/api/tool/fft', json=dict(image='zeiss.tif')).json()
    if f.get('u') is not None:
        assert f['budget']['combined'] == pytest.approx(np.hypot(f['u'], .01 * f['value']), rel=1e-2)


def test_grain_size_on_the_demo_section():
    r = grainsize.run(*demo('grains'), {})
    assert abs(r['grains'] - TRUTH['grains']['n']) <= 6
    # Independent reference: true cell walls of the generator, counted along every row and column.
    import importlib.util
    s = importlib.util.spec_from_file_location('md', DEMO.parents[1] / 'tools' / 'make_demo.py')
    md = importlib.util.module_from_spec(s); s.loader.exec_module(md)
    rng = np.random.default_rng(20261226)
    md.grating(rng); md.particles(rng)
    from scipy.spatial import cKDTree
    pts = []
    while len(pts) < 250:
        c = rng.uniform(0, 1, 2) * [md.W, md.H]
        if all(np.hypot(*(c - q)) > 22 for q in pts):
            pts.append(c)
    y, x = np.mgrid[:md.H, :md.W]
    lab = cKDTree(np.array(pts)).query(np.c_[x.ravel(), y.ravel()])[1].reshape(md.H, md.W)
    mli = 2 * md.W * md.H / ((np.diff(lab, axis=0) != 0).sum() + (np.diff(lab, axis=1) != 0).sum()) * .02
    assert r['value'] == pytest.approx(mli, rel=.03)
    assert r['G_intercept'] == pytest.approx(-6.643856 * np.log10(mli / 1000) - 3.288, abs=.1)


def test_grains_that_differ_only_in_tone():
    y, x = np.mgrid[:400, :400]
    tone = RNG.permutation(np.linspace(60, 200, 64))[(y // 50) * 8 + x // 50]
    r = grainsize.run(*im(gaussian_filter(tone, .8) + RNG.normal(0, 1, tone.shape)), dict(boundary='steps', sensitivity=1, sigma=2))
    assert 50 <= r['grains'] <= 66


@pytest.mark.parametrize('w', [5.0, 8.4, 15.0])
@pytest.mark.parametrize('pol', ['bright', 'dark'])
def test_fibre_diameter(w, pol):
    y, x = np.mgrid[:500, :600]
    a = np.zeros(x.shape)
    for t, c in ((.3, (300, 100)), (.3, (300, 350)), (1.9, (150, 250)), (1.2, (450, 250))):
        a = np.maximum(a, expit(-(np.abs((x - c[0]) * np.sin(t) - (y - c[1]) * np.cos(t)) - w / 2) / .5))
    g = 60 + 120 * a + RNG.normal(0, 6, a.shape)
    r = fibres.run(*im(g if pol == 'bright' else 255 - g), dict(polarity=pol))
    assert r['value'] == pytest.approx(w, abs=.35)


def strokes():
    return [{'class': 0, 'width': 8, 'points': [[20, 20], [20, 200]]}, {'class': 0, 'width': 8, 'points': [[60, 20], [60, 200]]},
            {'class': 1, 'width': 8, 'points': [[250, 20], [250, 200]]}, {'class': 1, 'width': 8, 'points': [[350, 20], [350, 200]]}]


def textures(seed=1):
    """Left half smooth, right half rough, with the same mean grey level: a threshold cannot separate them."""
    r = np.random.default_rng(seed)
    f = gaussian_filter(r.normal(0, 1, (300, 400)), 1.2)
    a = 120 + np.where(np.arange(400) < 160, 6, 30) * f / f.std()
    return im(a)


def test_trained_segmentation_separates_textures_and_transfers():
    a = textures()
    p = dict(classes=['Smooth', 'Rough'], strokes=strokes())
    r = classify.run(*a, p)
    assert r['fractions'][0] == pytest.approx(40, abs=2.5) and r['validated']
    b = textures(9)
    r2 = classify.run(*b, dict(p, _ref=a, reference='a.tif'))
    assert r2['fractions'][0] == pytest.approx(40, abs=2.5) and 'a.tif' in r2['method']
    one = classify.run(*a, dict(p, strokes=strokes()[1:3]))
    assert not one['validated'] and 'two or more' in one['method']


@pytest.mark.parametrize('p', [{}, dict(classes=['a', 'b'], strokes=[]), dict(classes=['a'], strokes=strokes()), dict(classes=['a', 'b'], strokes=[{'class': 9}]),
                               dict(classes=['a', 'b'], strokes=[{'class': 0, 'points': [[1, 1]]}]), dict(classes=['a', 'b'], strokes=[{'class': k, 'points': [[9e4, 9e4]]} for k in (0, 1)])])
def test_bad_training_is_refused(p):
    with pytest.raises(HTTPException):
        classify.run(*textures(), p)


def test_batch_training_and_mask_export(client):  # noqa: F811
    st = [{'class': c, 'width': 3, 'points': [[x, 10], [x, 200]]} for c, x in ((0, 1), (0, 41), (1, 10), (1, 50))]
    for n in ('zeiss.tif', 'thermo.tif'):
        upload(client, n)
    prm = dict(classes=['Gap', 'Line'], strokes=st, reference='zeiss.tif')
    rows = client.post('/api/batch', json=dict(images=['zeiss.tif', 'thermo.tif'], steps=[dict(tool='classify', params=prm)])).json()['rows']
    assert all('error' not in r and 40 < r['value'] < 75 for r in rows), rows
    n = client.post('/api/derive', json=dict(image='thermo.tif', steps=[dict(do='classes', only=1, **prm)])).json()['names'][0]
    q = client.post('/api/tool/particles', json=dict(image=n, exclude_edge=False)).json()
    assert q['value'] == 16
