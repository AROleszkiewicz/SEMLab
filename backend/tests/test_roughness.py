"""Line edge / width roughness (LER, LWR) along a drawn line: known synthetic roughness is recovered."""
import numpy as np
import pytest
from fastapi import HTTPException
from scipy.ndimage import gaussian_filter, gaussian_filter1d

from plugins import roughness as Rg

RNG = np.random.default_rng(21)


def ro(a):
    a = np.ascontiguousarray(a)
    a.setflags(write=False)
    return a


def rough_line(sd=1.5, left=40.0, right=60.0, h=300, w=100, corr=3.0, noise=2.0, dark=False):
    """Vertical bright line with independent rough edges (px); pixel-coverage rendering, mild blur, noise."""
    rl = gaussian_filter1d(RNG.normal(0, 1, h), corr)
    rr = gaussian_filter1d(RNG.normal(0, 1, h), corr)
    rl, rr = rl / rl.std() * sd, rr / rr.std() * sd
    xl, xr = left + rl, right + rr
    x = np.arange(w)[None, :]
    cov = np.clip(np.minimum(x + .5, xr[:, None]) - np.maximum(x - .5, xl[:, None]), 0, 1)
    a = 50 + 150 * cov
    if dark:
        a = 250 - a
    a = gaussian_filter(a, 0.7) + RNG.normal(0, noise, a.shape)
    return a, xl, xr


def run(a, pixel=2.0, **p):
    v = np.clip(a, 0, 255).astype(np.uint8)
    return Rg.run(ro(a), ro(v), {'pixel': pixel}, p)


def test_recovers_ler_lwr_and_cd():
    a, xl, xr = rough_line()
    r = run(a, points=[[50, 20], [50, 280]])
    rows = slice(20, 281)
    assert r['cd'] == pytest.approx(np.mean(xr[rows] - xl[rows]) * 2, rel=0.02)
    assert r['ler_left'] == pytest.approx(3 * np.std(xl[rows]) * 2, rel=0.15)
    assert r['ler_right'] == pytest.approx(3 * np.std(xr[rows]) * 2, rel=0.15)
    assert r['value'] == pytest.approx(3 * np.std(xr[rows] - xl[rows]) * 2, rel=0.15)     # LWR is the headline
    assert r['unit'] == 'nm' and r['name'] == 'Line width roughness (3σ)' and r['n'] > 250
    assert len(r['left']) == len(r['right']) == r['n']


def test_smooth_line_has_only_noise_level_roughness():
    a, _, _ = rough_line(sd=0.0001, noise=1.0)
    r = run(a, points=[[50, 20], [50, 280]])
    assert r['value'] < 0.6 * 2 and r['cd'] == pytest.approx(40, rel=0.01)


def test_tilted_line_measures_true_width():
    t = np.radians(20)
    y, x = np.mgrid[:300, :300] + 0.0
    ss = np.linspace(-.375, .375, 4)                          # 4×4 supersampled coverage of a 20 px wide straight line
    cov = np.mean([np.abs((x + dx - 150) * np.cos(t) - (y + dy - 150) * np.sin(t)) < 10 for dx in ss for dy in ss], axis=0)
    a = 50 + 150 * cov + RNG.normal(0, 1, cov.shape)
    d = np.array([np.sin(t), np.cos(t)]) * 100                # along the line
    c = np.array([150, 150.0])
    r = run(a, points=[(c - d).tolist(), (c + d).tolist()])
    assert r['cd'] == pytest.approx(40, rel=0.03)


def test_dark_line_and_bias_removal():
    a, xl, xr = rough_line(dark=True)
    r = run(a, points=[[50, 20], [50, 280]], polarity='dark')
    assert r['cd'] == pytest.approx(40, rel=0.03)
    assert 'unbiased' in r and r['unbiased']['lwr'] <= r['value']


def test_errors():
    a, _, _ = rough_line()
    with pytest.raises(HTTPException):
        run(a, points=[[50, 20], [50, 25]])                # too short
    with pytest.raises(HTTPException):
        run(np.full((100, 100), 80.0), points=[[50, 10], [50, 90]])   # no edges


def test_overshooting_the_line_end_still_measures():
    """Review fix: the contrast check used the last profile, which lay past the end of the line."""
    a, xl, xr = rough_line(h=300)
    a[200:] = 50 + RNG.normal(0, 2, (100, a.shape[1]))     # the line ends at row 200
    r = run(a, points=[[50, 20], [50, 260]])
    assert r['skipped'] > 40 and r['cd'] == pytest.approx(40, rel=0.03)


def test_unbiased_with_averaging_is_not_inflated():
    """Review fix: with avg_px > 1 neighbouring profiles share noise; the noise estimate must use independent ones."""
    a, _, _ = rough_line(sd=0.0001, noise=6.0, h=400)
    r = run(a, points=[[50, 20], [50, 380]], avg_px=5)
    assert r['unbiased']['ler_left'] < 0.6 * r['ler_left'] + 0.2
