"""Line profile sampling and fits."""
import numpy as np
import pytest
from fastapi import HTTPException
from scipy.special import erf

from conftest import SAMPLES
from core import decode
from plugins import profile as P

rng = np.random.default_rng(3)
x = np.linspace(0, 1000, 401)


def val(f, name):
    return next(p for p in f['params'] if p['name'] == name)


def test_gaussian_fit_recovers_fwhm():
    y = 20 + 100 * np.exp(-(x - 430) ** 2 / (2 * 40 ** 2)) + rng.normal(0, 2, x.size)
    f = P.fit('gaussian', x, y)
    assert val(f, 'Centre')['value'] == pytest.approx(430, abs=1)
    assert val(f, 'FWHM')['value'] == pytest.approx(2.3548 * 40, rel=.03)
    assert f['r2'] > .99 and val(f, 'FWHM')['u'] > 0


def test_gaussian_fit_handles_a_dip():
    y = 200 - 80 * np.exp(-(x - 600) ** 2 / (2 * 25 ** 2)) + rng.normal(0, 1, x.size)
    f = P.fit('gaussian', x, y)
    assert val(f, 'Amplitude')['value'] == pytest.approx(-80, rel=.05)
    assert val(f, 'Centre')['value'] == pytest.approx(600, abs=1)


@pytest.mark.parametrize('sign', [1, -1])
def test_edge_fit_10_90_width(sign):
    s = 15
    y = 50 + sign * 60 / 2 * (1 + erf((x - 512) / (np.sqrt(2) * s))) + rng.normal(0, 1, x.size)
    f = P.fit('edge', x, y)
    assert val(f, 'Edge position (50 %)')['value'] == pytest.approx(512, abs=1)
    assert val(f, 'Edge width 10–90 %')['value'] == pytest.approx(2.563 * s, rel=.06)


def test_line_fit_width():
    y = 30 + 120 / 2 * (erf((x - 300) / (np.sqrt(2) * 8)) - erf((x - 520) / (np.sqrt(2) * 8))) + rng.normal(0, 2, x.size)
    f = P.fit('line', x, y)
    assert val(f, 'Line width (50 % edges)')['value'] == pytest.approx(220, abs=2)
    assert val(f, 'Centre')['value'] == pytest.approx(410, abs=1)


def test_linear_and_range():
    y = 3 + .5 * x
    f = P.fit('linear', x, y, 100, 200)
    assert val(f, 'Slope')['value'] == pytest.approx(.5) and f['range'] == [100, 200]


def test_fit_errors():
    with pytest.raises(HTTPException):
        P.fit('spline', x, x)
    with pytest.raises(HTTPException):
        P.fit('gaussian', x, x, 0, 5)


def test_band_averaging_reduces_noise():
    a = rng.normal(100, 10, (200, 300)).astype(np.float32)
    v = np.clip(a, 0, 255).astype(np.uint8)
    m = dict(pixel=2.0)
    one = P.run(a, v, m, dict(points=[[10, 100], [290, 100]], width=1))
    wide = P.run(a, v, m, dict(points=[[10, 100], [290, 100]], width=25))
    assert np.std(wide['series']) < np.std(one['series']) / 3
    assert one['x'][-1] == pytest.approx(560) and one['value'] == pytest.approx(560)
    assert wide['width_nm'] == 50 and len(wide['sd']) == len(wide['series'])


def test_real_image_profile_with_line_fit():
    a, v, m = decode((SAMPLES / 'Group_2_16.tif').read_bytes())
    r = P.run(a, v, m, dict(points=[[100, 300], [900, 300]], width=5, fit='line'))
    assert r['x_unit'] == 'nm' and r['fit']['r2'] > .5
    assert val(r['fit'], 'Line width (50 % edges)')['value'] > 0


def test_fit_endpoint():
    from fastapi.testclient import TestClient
    import server
    y = (20 + 100 * np.exp(-(x - 430) ** 2 / (2 * 40 ** 2))).tolist()
    r = TestClient(server.app).post('/api/fit', json=dict(x=x.tolist(), y=y, model='gaussian'))
    assert r.status_code == 200 and r.json()['r2'] > .999


def test_polyline_profile_follows_every_segment():
    import numpy as np
    from plugins import profile as Pf
    a = np.zeros((100, 100))
    a[:, 50:] = 100                                         # step at x = 50
    a.setflags(write=False)
    v = a.astype(np.uint8)
    r = Pf.run(a, v, {'pixel': 2.0}, {'points': [[10, 10], [40, 10], [40, 40], [70, 40]], 'width': 1})
    assert r['value'] == pytest.approx((30 + 30 + 30) * 2)   # total path length in nm
    x, y = np.array(r['x']), np.array(r['series'])
    assert np.all(np.diff(x) > 0) and x[-1] == pytest.approx(180)
    assert y[x < 138].max() == 0 and y[x > 142].min() == 100   # step crossed at path length 60 + 10 = 70 px = 140 nm
    assert r['vertices'] == 4


def test_radial_profile_of_a_ring():
    import numpy as np
    from plugins import radial as Rd
    yy, xx = np.mgrid[:200, :200]
    rr = np.hypot(xx - 100, yy - 90)
    a = 10 + 90 * np.exp(-(rr - 30) ** 2 / (2 * 3 ** 2))
    a.setflags(write=False)
    r = Rd.run(a, a.astype(np.uint8), {'pixel': 5.0}, {'points': [[100, 90], [160, 90]]})
    x, y = np.array(r['x']), np.array(r['series'])
    assert r['unit'] == 'nm' and r['value'] == pytest.approx(300)   # radius 60 px
    assert x[np.argmax(y)] == pytest.approx(150, abs=5)              # ring at 30 px = 150 nm
    assert r['kind'] == 'profile' and r['profile_type'] == 'radial'


def test_polyline_with_repeated_vertex():
    import numpy as np
    from plugins import profile as Pf
    a = np.zeros((50, 50))
    a.setflags(write=False)
    r = Pf.run(a, a.astype(np.uint8), {'pixel': None}, {'points': [[5, 5], [20, 5], [20, 5], [20, 30]]})
    assert r['value'] == pytest.approx(40)
