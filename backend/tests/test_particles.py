"""Particle size analysis on synthetic discs with known radii."""
import time

import numpy as np
import pytest
from fastapi import HTTPException

from conftest import SAMPLES
from core import decode
from plugins import particles as P

CAL = {'pixel': 2.0}
RADII = [8, 10, 12, 14, 16, 18, 20, 22, 24]


def discs(shape=(400, 500), centres=(), radii=(), bg=30, fg=200, noise=4, seed=0):
    """Area-weighted (4x4 supersampled) discs so the true projected area is πr²."""
    h, w = shape
    cov = np.zeros(shape)
    o = (np.arange(4) + 0.5) / 4 - 0.5
    for (cx, cy), r in zip(centres, radii):
        y0, y1, x0, x1 = max(0, cy - r - 1), min(h, cy + r + 2), max(0, cx - r - 1), min(w, cx + r + 2)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        inside = sum(((xx + dx - cx) ** 2 + (yy + dy - cy) ** 2 <= r * r).astype(float) for dx in o for dy in o) / 16
        cov[y0:y1, x0:x1] = np.maximum(cov[y0:y1, x0:x1], inside)
    img = bg + (fg - bg) * cov
    img += np.random.default_rng(seed).normal(0, noise, shape)
    return np.clip(img, 0, 255).astype(np.uint8)


def grid_image():
    centres = [(60 + 130 * (i % 3), 60 + 130 * (i // 3)) for i in range(len(RADII))]
    return discs(centres=centres, radii=RADII)


def run(img, meta=CAL, **p):
    return P.run(img, img, dict(meta), p)


def stat(r, name):
    return next(s for s in r['stats'] if s['name'] == name)


def test_known_discs_count_ecd_circularity_d50():
    img = grid_image()
    img.setflags(write=False)
    r = run(img)
    assert r['kind'] == 'particles' and r['unit'] == 'particles' and r['size_unit'] == 'nm' and r['area_unit'] == 'nm²'
    assert r['value'] == len(RADII) and len(r['particles']) == len(RADII)
    ecd = sorted(q['ecd'] for q in r['particles'])
    for got, rad in zip(ecd, RADII):
        assert got == pytest.approx(2 * rad * 2.0, rel=0.02)
    for q in r['particles']:
        assert q['circularity'] > 0.85
        assert q['aspect_ratio'] == pytest.approx(1, abs=0.15)
        assert q['feret_max'] >= q['feret_min'] > 0
        assert len(q['contour']) >= 4 and len(q['bbox']) == 4
    assert stat(r, 'D50 (ECD)')['value'] == pytest.approx(2 * 16 * 2.0, rel=0.03)
    assert stat(r, 'Count')['value'] == len(RADII)
    assert stat(r, 'Number density')['unit'] == 'µm⁻²'
    assert sum(r['histogram']['counts']) == len(RADII)
    assert len(r['histogram']['edges']) == len(r['histogram']['counts']) + 1
    assert r['overlay'].startswith('data:image/png;base64,')
    assert 'projected area' in r['method']


def test_edge_exclusion():
    img = discs(centres=[(250, 200), (5, 100), (495, 300), (200, 397)], radii=[15, 15, 15, 15])
    assert run(img)['value'] == 1
    r = run(img, exclude_edge=False)
    assert r['value'] == 4
    assert sum(q['edge'] for q in run(img)['particles']) == 0


def test_split_touching_pair():
    img = discs(centres=[(200, 200), (238, 200)], radii=[20, 20], noise=0)
    assert run(img, split=False)['value'] == 1
    r = run(img, split=True)
    assert r['value'] == 2
    for q in r['particles']:
        assert q['ecd'] == pytest.approx(2 * 20 * 2.0, rel=0.12)


def test_dark_polarity():
    img = 255 - grid_image()
    r = run(img, polarity='dark')
    assert r['value'] == len(RADII)
    assert sorted(q['ecd'] for q in r['particles'])[-1] == pytest.approx(2 * 24 * 2.0, rel=0.02)


def test_uncalibrated_reports_px():
    r = run(grid_image(), meta={'pixel': None})
    assert r['size_unit'] == 'px' and r['area_unit'] == 'px²' and r['histogram']['unit'] == 'px'
    assert max(q['ecd'] for q in r['particles']) == pytest.approx(48, rel=0.02)
    assert all(s['name'] != 'Number density' for s in r['stats'])
    assert stat(r, 'Mean ECD')['unit'] == 'px'


def test_info_bar_not_counted():
    img = grid_image().copy()
    img[360:] = 255
    img[370:380, 20:120] = 0       # text in the bar
    r = run(img, exclude_edge=False)
    assert r['data_height'] == 360
    assert all(q['bbox'][1] + q['bbox'][3] <= 360 for q in r['particles'])
    assert r['value'] == len(RADII)


def test_min_area_filter():
    img = grid_image()
    r = run(img, min_area_px=np.pi * 15 ** 2)
    assert r['value'] == sum(rad > 15 for rad in RADII)


def test_fixed_threshold_and_bad_params():
    assert run(grid_image(), threshold=100)['value'] == len(RADII)
    with pytest.raises(HTTPException):
        run(grid_image(), polarity='sideways')
    with pytest.raises(HTTPException):
        run(grid_image(), threshold=300)


def test_no_particles_is_not_an_error():
    img = np.full((200, 200), 40, np.uint8)
    r = run(img, threshold=128)
    assert r['value'] == 0 and r['particles'] == []


def test_performance_500_particles():
    rng = np.random.default_rng(1)
    centres = [(20 + 38 * (i % 25), 20 + 38 * (i // 25)) for i in range(500)]
    img = discs(shape=(768, 1024), centres=centres, radii=rng.integers(5, 15, 500).tolist())
    t = time.perf_counter()
    r = run(img, split=True)
    assert time.perf_counter() - t < 2
    assert r['value'] > 300


def test_real_sample():
    a, v, m = decode((SAMPLES / 'Group_2_23.tif').read_bytes())
    r = P.run(a, v, m, {})
    assert r['value'] > 0 and len(r['particles']) > 0
