"""FFT periodicity readout: grating pitch / lattice spacing from the dominant spectral peaks.

Angle convention: angle of the wave vector, counter-clockwise from +x as displayed (y up), in [0, 180).
0 deg = intensity varies along x (vertical lines).
"""
import base64

import cv2
import numpy as np

import plugins.fft as fft


def grating(period, angle_deg=0.0, shape=(256, 256), noise=0.0, seed=0):
    h, w = shape
    y, x = np.mgrid[:h, :w].astype(float)
    t = np.deg2rad(angle_deg)
    phase = (x * np.cos(t) - y * np.sin(t)) / period   # y is down on screen, so -y is up
    g = 128 + 80 * np.cos(2 * np.pi * phase)
    if noise:
        g += np.random.default_rng(seed).normal(0, noise, shape)
    return np.clip(g, 0, 255).astype(np.uint8)


def run(img, pixel=None, **p):
    return fft.run(img, img, {'pixel': pixel}, p)


def test_vertical_lines_calibrated():
    r = run(grating(20), pixel=2.5)
    assert r['name'] == 'Dominant period' and r['unit'] == 'nm'
    assert abs(r['value'] - 50) < 0.5
    pk = r['peaks'][0]
    assert abs(pk['angle']) < 1 or abs(pk['angle'] - 180) < 1
    assert pk['u'] > 0 and pk['strength'] == 1 and r['confidence'] == 'high'
    assert all(q['strength'] >= 0.005 for q in r['peaks'])   # quantisation ripple is not reported
    # spectrum marker: 256/20 = 12.8 bins right of centre (128, 128)
    assert abs(pk['x'] - (128 + 12.8)) < 0.2 and abs(pk['y'] - 128) < 0.2
    assert 'spectrum' in r and r['data_height'] == 256


def test_rotated_grating():
    r = run(grating(16, 30, noise=5), pixel=1.0)
    pk = r['peaks'][0]
    assert abs(pk['angle'] - 30) < 1
    assert abs(r['value'] - 16) < 0.16


def test_non_integer_period_refined():
    r = run(grating(13.7, shape=(240, 300)))
    assert r['unit'] == 'px'
    assert abs(r['value'] - 13.7) < 0.137


def test_non_square_frame_vertical_frequency():
    r = run(grating(11.3, 90, shape=(200, 320)), pixel=4.0)
    assert abs(r['value'] - 45.2) < 0.452
    assert abs(r['peaks'][0]['angle'] - 90) < 1


def test_info_bar_excluded():
    g = grating(20, shape=(300, 256))
    g[260:] = 250
    g[270:280, 20:120] = 0   # text in the bar
    r = run(g, pixel=2.5)
    assert r['data_height'] == 260
    assert abs(r['value'] - 50) < 0.5
    z = cv2.imdecode(np.frombuffer(base64.b64decode(r['spectrum'].split(',')[1]), np.uint8), cv2.IMREAD_UNCHANGED)
    assert z.shape == (260, 256)


def test_hexagonal_dots_two_directions():
    h, w, a = 256, 256, 18.0
    y, x = np.mgrid[:h, :w].astype(float)
    img = np.zeros((h, w))
    for t in (0, 60, 120):
        r = np.deg2rad(t)
        img += np.cos(2 * np.pi * (x * np.cos(r) - y * np.sin(r)) / (a * np.sqrt(3) / 2))
    img = (img > 1.5).astype(float)          # bright dots on a hexagonal lattice
    img = cv2.GaussianBlur(img, (0, 0), 1.0)
    r = run((img * 200 + 20).astype(np.uint8))
    first = [p for p in r['peaks'] if not p['harmonic']]
    assert len(first) >= 2
    angles = sorted(p['angle'] for p in first)
    assert all(abs(p['period'] - a * np.sqrt(3) / 2) < 0.02 * a for p in first)
    assert min(np.diff(angles)) > 50


def test_harmonic_flagged():
    h, w = 256, 256
    x = np.mgrid[:h, :w][1]
    sq = ((x % 16) < 8).astype(float) * 150 + 50   # square wave: odd harmonics at 3k, 5k
    r = run(sq.astype(np.uint8), n_peaks=3)
    assert abs(r['value'] - 16) < 0.16
    harm = [p for p in r['peaks'] if p['harmonic']]
    assert harm and harm[0]['harmonic'] == 3


def test_noise_no_peaks():
    v = np.random.default_rng(3).integers(0, 255, (256, 256), dtype=np.uint8)
    r = run(v, pixel=2.0)
    assert r['name'] == 'FFT horizontal bin'
    assert r['peaks'] == []
    assert 'spectrum' in r


def test_params_validated():
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        run(grating(20), n_peaks=0)
    with pytest.raises(HTTPException):
        run(grating(20), dc_px=-1)


def test_angles_are_folded_into_0_180():
    """Harmonics of vertical lines report the same direction (never 180°, which equals 0°)."""
    r = run(grating(20), pixel=2.5)
    assert all(0 <= q['angle'] < 180 and 0 <= q['line_angle'] < 180 for q in r['peaks'])
    assert all(min(q['angle'], 180 - q['angle']) < 1 for q in r['peaks'] if q.get('harmonic'))
