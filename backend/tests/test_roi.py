"""Polygon region of interest: shoelace area, perimeter, centroid and intensity statistics."""
import numpy as np
import pytest
from fastapi import HTTPException

from plugins import roi as R


def img(fill=None):
    a = np.zeros((100, 120), np.uint16) if fill is None else fill
    a.setflags(write=False)
    v = np.zeros(a.shape, np.uint8)
    v.setflags(write=False)
    return a, v


def run(pts, a=None, pixel=4.0):
    a, v = img(a)
    return R.run(a, v, dict(pixel=pixel), dict(points=pts))


def test_square_area_perimeter_centroid():
    r = run([[10, 10], [30, 10], [30, 30], [10, 30]])
    assert r['kind'] == 'roi' and r['unit'] == 'nm²'
    assert r['value'] == pytest.approx(400 * 16)
    assert r['area_px'] == pytest.approx(400)
    assert r['perimeter'] == pytest.approx(80 * 4) and r['perimeter_unit'] == 'nm'
    assert r['centroid'] == pytest.approx([20, 20])
    assert 400 <= r['pixels'] <= 441
    assert r['points'] == [[10, 10], [30, 10], [30, 30], [10, 30]]


def test_triangle_and_orientation():
    tri = [[0, 0], [60, 0], [0, 40]]
    r = run(tri)
    assert r['value'] == pytest.approx(0.5 * 60 * 40 * 16)
    assert r['perimeter'] == pytest.approx((60 + 40 + np.hypot(60, 40)) * 4)
    assert r['centroid'] == pytest.approx([20, 40 / 3])
    assert run(tri[::-1])['value'] == pytest.approx(r['value'])


def test_uncalibrated_in_pixels():
    r = run([[10, 10], [30, 10], [30, 30], [10, 30]], pixel=None)
    assert r['unit'] == 'px²' and r['value'] == pytest.approx(400) and r['perimeter_unit'] == 'px'


def test_intensity_statistics_of_a_uniform_region():
    a = np.full((100, 120), 7, np.uint16)
    a[20:60, 30:90] = 1000
    r = run([[35, 25], [80, 25], [80, 55], [35, 55]], a.copy())
    assert r['mean'] == pytest.approx(1000) and r['sd'] == pytest.approx(0)
    assert r['min'] == 1000 and r['max'] == 1000
    half = run([[10, 40], [110, 40], [110, 41], [10, 41]], a.copy())   # straddles the region boundary
    assert half['min'] == 7 and half['max'] == 1000


def test_inputs_are_not_modified():
    a = np.arange(12000, dtype=np.uint16).reshape(100, 120)
    before = a.copy()
    run([[5, 5], [50, 5], [50, 50]], a)
    assert np.array_equal(a, before)


@pytest.mark.parametrize('pts', [
    [[10, 10], [20, 20]],                               # too few
    [[i % 100, i // 100] for i in range(501)],          # too many
    [[10, 10], [20, 10], [float('nan'), 20]],           # non-finite
    [[10, 10], [200, 10], [20, 20]],                    # outside
    [[-1, 10], [20, 10], [20, 20]],                     # negative
    [[10, 10], [20, 20], [30, 30]],                     # zero area
    [[10, 10], [30, 30], [30, 10], [10, 30]],           # self-intersecting bow tie
    'abc',
])
def test_validation_errors(pts):
    with pytest.raises(HTTPException) as e:
        run(pts)
    assert e.value.status_code == 422
