"""Cross-section / thin-film thickness: interface detection, sub-pixel fits, tilt correction, multi-line statistics."""
import numpy as np
import pytest
from fastapi import HTTPException
from scipy.ndimage import gaussian_filter

from plugins import thickness as T

PIX = 3.0
SUB, FILM, TOP = 50.0, 160.0, 70.0


def view(a):
    return np.clip((a - a.min()) / max(np.ptp(a), 1e-9) * 255, 0, 255).astype(np.uint8)


def film(top_of, bottom=200.0, shape=(300, 300), horizontal=True, seed=1, blur=2.0, noise=3.0):
    """Bright film between `top_of(c)` and `bottom` (pixel-edge coordinates), substrate below, darker cap above.
    horizontal=True: interfaces are horizontal rows (measure along y); else the image is transposed (interfaces are columns)."""
    h, w = shape
    y = np.arange(h)[:, None] + 0.0
    c = np.arange(w)[None, :] + 0.0
    t = top_of(c) + 0 * c
    # fractional coverage of each pixel [y-0.5, y+0.5] by the film [t-0.5, bottom-0.5) in pixel-centre coordinates
    cov = np.clip(np.minimum(y + 0.5, bottom - 0.5) - np.maximum(y - 0.5, t - 0.5), 0, 1)
    below = np.clip(y + 0.5 - (bottom - 0.5), 0, 1)
    a = TOP * (1 - cov - below) + FILM * cov + SUB * below
    a = gaussian_filter(a, blur) + np.random.default_rng(seed).normal(0, noise, a.shape)
    if not horizontal:
        a = a.T.copy()
    a.setflags(write=False)
    return a


def run(a, pixel=PIX, **p):
    v = view(a)
    v.setflags(write=False)
    return T.run(a, v, dict(pixel=pixel), p)


def test_vertical_line_at_zero_tilt_measures_the_film():
    a = film(lambda c: 160.0)                      # 40 px thick → 120 nm
    r = run(a, points=[[150, 260], [150, 100]])
    assert r['kind'] == 'thickness' and r['unit'] == 'nm'
    assert r['value'] == pytest.approx(40 * PIX, rel=.02)
    assert r['tilt_factor'] == 1 and 0 < r['u'] < 2
    (e1, e2), = r['edges']
    assert e1[1] == pytest.approx(199.5, abs=.5) and e2[1] == pytest.approx(159.5, abs=.5)
    assert e1[0] == pytest.approx(150, abs=1e-6)


def test_line_direction_does_not_matter_and_dark_film_works():
    a = film(lambda c: 160.0)
    up = run(a, points=[[150, 260], [150, 100]])['value']
    down = run(a, points=[[150, 100], [150, 260]])['value']
    assert up == pytest.approx(down, rel=.005)
    dark = (300 - a).copy()
    assert run(dark, points=[[150, 260], [150, 100]])['value'] == pytest.approx(120, rel=.02)


def test_cross_section_tilt_corrects_the_vertical_component():
    a = film(lambda c: 160.0)
    r = run(a, points=[[150, 260], [150, 100]], tilt_deg=52, view='cross_section')
    assert r['tilt_factor'] == pytest.approx(1 / np.sin(np.radians(52)), rel=1e-6)
    assert r['value'] == pytest.approx(40 * PIX / np.sin(np.radians(52)), rel=.02)


def test_surface_view_uses_cosine_and_none_disables():
    a = film(lambda c: 160.0)
    s = run(a, points=[[150, 260], [150, 100]], tilt_deg=52, view='surface')
    assert s['value'] == pytest.approx(40 * PIX / np.cos(np.radians(52)), rel=.02)
    n = run(a, points=[[150, 260], [150, 100]], tilt_deg=52, view='none')
    assert n['value'] == pytest.approx(40 * PIX, rel=.02) and n['tilt_factor'] == 1


def test_horizontal_line_is_unaffected_by_tilt():
    a = film(lambda c: 160.0, horizontal=False)    # interfaces are now columns 159.5 and 199.5
    r0 = run(a, points=[[260, 150], [100, 150]])
    r52 = run(a, points=[[260, 150], [100, 150]], tilt_deg=52, view='cross_section')
    assert r0['value'] == pytest.approx(120, rel=.02)
    assert r52['value'] == pytest.approx(r0['value'], rel=1e-9)


def test_oblique_line_corrects_only_y_component():
    a = film(lambda c: 160.0)
    r = run(a, points=[[120, 260], [180, 100]], tilt_deg=52, view='cross_section')
    # along the line the film spans 40 px in y and 40·60/160 = 15 px in x
    k = 1 / np.sin(np.radians(52))
    assert r['value'] == pytest.approx(PIX * np.hypot(15, 40 * k), rel=.02)


def test_multi_line_over_a_thickness_gradient():
    a = film(lambda c: 200.0 - (30 + 0.1 * (c - 150)))   # 25 px at x=100 … 35 px at x=200
    r = run(a, points=[[150, 260], [150, 100]], n_lines=10, span_px=100)
    assert r['n'] == 10 and len(r['values']) == 10 and len(r['edges']) == 10
    assert r['value'] == pytest.approx(30 * PIX, rel=.02)
    assert r['sd'] == pytest.approx(np.std(np.linspace(25, 35, 10), ddof=1) * PIX, rel=.1)
    assert r['min'] < r['value'] < r['max']
    assert r['min'] == pytest.approx(25 * PIX, rel=.04) and r['max'] == pytest.approx(35 * PIX, rel=.04)
    assert r['u'] >= r['sd'] / np.sqrt(10)


def test_uncalibrated_reports_pixels():
    a = film(lambda c: 160.0)
    r = run(a, pixel=None, points=[[150, 260], [150, 100]])
    assert r['unit'] == 'px' and r['value'] == pytest.approx(40, rel=.02)


def test_manual_mode_uses_the_drawn_endpoints():
    a = film(lambda c: 160.0)
    r = run(a, points=[[150, 199.5], [150, 159.5]], edges='manual', tilt_deg=52)
    assert r['value'] == pytest.approx(40 * PIX / np.sin(np.radians(52)), rel=1e-6)


@pytest.mark.parametrize('p, msg', [
    (dict(points=[[150, 150], [150, 155]]), 'short'),
    (dict(points=[[150, 260], [150, 100]], tilt_deg=95), 'tilt'),
    (dict(points=[[150, 260], [150, 100]], view='sideways'), 'view'),
    (dict(points=[[150, 260], [150, 100]], n_lines=51, span_px=50), 'lines'),
    (dict(points=[[150, 260], [150, 100]], n_lines=5), 'span'),
    (dict(points=[[150, 260], [150, 100]], n_lines=5, span_px=400), 'inside'),
    (dict(points=[[150, 260], [150, 100]], width=0), 'width'),
    (dict(points=[[150, 260]]), 'points'),
])
def test_parameter_errors(p, msg):
    with pytest.raises(HTTPException) as e:
        run(film(lambda c: 160.0), **p)
    assert e.value.status_code == 422 and msg in e.value.detail.lower()


def test_no_edges_on_a_featureless_image():
    a = np.random.default_rng(5).normal(100, 3, (300, 300))
    with pytest.raises(HTTPException) as e:
        run(a, points=[[150, 260], [150, 100]])
    assert 'edge' in e.value.detail.lower() or 'interface' in e.value.detail.lower()


def test_cross_section_at_zero_tilt_is_uncorrected_and_inputs_untouched():
    a = film(lambda c: 160.0)
    before = a.copy()
    r = run(a, points=[[150, 260], [150, 100]], tilt_deg=0, view='cross_section')
    assert r['tilt_factor'] == 1 and np.array_equal(a, before)


def test_multi_line_skips_lines_that_miss_the_film():
    """Lines off the end of a finite film are left out (and reported) instead of failing the whole measurement."""
    a = np.array(film(lambda c: 120.0 + 0 * c))
    a[:, 200:] = TOP                      # film stops at column 200
    a.setflags(write=False)
    r = run(a, points=[[170, 60], [170, 260]], n_lines=5, span_px=100)   # lines at x = 120..220
    assert r['skipped'] and r['n'] == 5 - len(r['skipped'])
    assert r['value'] == pytest.approx(80 * PIX, rel=0.02)
    assert 'left out' in r['method']
