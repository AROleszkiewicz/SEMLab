"""Multi-point counter (ImageJ Cell Counter): counts per category, number density and nearest-neighbour distance."""
import numpy as np
import pytest
from fastapi import HTTPException

from plugins import counter as Ct


def run(pts, cats=None, pixel=10.0, shape=(100, 200), bar=0, names=None):
    v = np.zeros(shape, np.uint8)
    if bar:
        v[-bar:] = 255
    v.setflags(write=False)
    p = dict(points=pts)
    if cats is not None:
        p['categories'] = cats
    if names:
        p['names'] = names
    return Ct.run(v, v, {'pixel': pixel}, p)


def test_counts_density_and_nearest_neighbour():
    pts = [[10, 10], [20, 10], [50, 50], [55, 50], [150, 80]]
    r = run(pts, [0, 0, 1, 1, 1], names=['pores', 'grains'])
    assert r['value'] == 5 and r['unit'] == 'counts'
    assert r['counts'] == [{'category': 0, 'name': 'pores', 'count': 2}, {'category': 1, 'name': 'grains', 'count': 3}]
    area_um2 = 100 * 200 * (10 / 1000) ** 2                      # 2 µm²
    assert r['density'] == pytest.approx(5 / area_um2) and r['density_unit'] == 'µm⁻²'
    assert r['nn_mean'] == pytest.approx(np.mean([100, 100, 50, 50, np.hypot(95, 30) * 10]))


def test_info_bar_area_is_excluded_from_density():
    r = run([[1, 1], [5, 5]], bar=20, shape=(100, 200))
    assert r['area'] == pytest.approx(80 * 200 * 100) and r['area_unit'] == 'nm²'


def test_uncalibrated_and_single_point():
    r = run([[3, 4]], pixel=None)
    assert r['density_unit'] == 'px⁻²' and r['nn_mean'] is None and r['counts'][0]['name'] == 'Type 1'


def test_errors():
    with pytest.raises(HTTPException):
        run([[1, 1]], [0, 1])                                 # lengths differ
    with pytest.raises(HTTPException):
        run([[1, 1]], [9])                                    # category out of range
    with pytest.raises(HTTPException):
        run([[500, 1]])                                       # outside the image
