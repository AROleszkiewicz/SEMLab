"""Image filters (display layers only): smoothing, median, unsharp mask, CLAHE, background subtraction,
FFT band-pass and periodic-noise (notch) removal. Originals are never changed and the info bar is kept."""
import base64

import cv2
import numpy as np
import pytest
from fastapi import HTTPException

from plugins import filters as Fl

RNG = np.random.default_rng(3)


def ro(a):
    a = np.ascontiguousarray(a)
    a.setflags(write=False)
    return a


def to8(a):
    a = a.astype(float)
    return ro(np.clip((a - a.min()) / max(np.ptp(a), 1e-9) * 255, 0, 255).astype(np.uint8))


def decode(r):
    return cv2.imdecode(np.frombuffer(base64.b64decode(r['overlay'].split(',')[1]), np.uint8), cv2.IMREAD_GRAYSCALE)


def run(a, **p):
    return Fl.run(ro(a), to8(a), {'pixel': 5.0}, p)


def power_at(a, fx, fy=0):
    F = np.abs(np.fft.fft2(a - a.mean()))
    return F[fy % a.shape[0], fx % a.shape[1]]


def test_gaussian_is_the_default_and_keeps_its_name():
    a = RNG.normal(100, 10, (64, 64))
    r = run(a)
    assert r['name'] == 'Gaussian smoothing' and r['value'] == 1.5 and r['method_key'] == 'gaussian'
    assert decode(r).shape == a.shape


def test_median_removes_salt_noise():
    a = np.full((80, 80), 100.0)
    a[RNG.random(a.shape) < 0.02] = 4000
    out = Fl.apply('median', a, {'size': 3})
    assert out.max() < 101 and abs(out.mean() - 100) < 1


def test_unsharp_mask_steepens_edges():
    a = cv2.GaussianBlur(np.repeat(np.r_[np.zeros(40), np.full(40, 100.0)][None], 40, 0), (0, 0), 3)
    out = Fl.apply('unsharp', a, {'sigma': 3, 'amount': 1})
    assert np.abs(np.diff(out, axis=1)).max() > 1.2 * np.abs(np.diff(a, axis=1)).max()
    assert abs(out[:, :10].mean() - a[:, :10].mean()) < 1     # flat regions keep their level


def test_clahe_stretches_local_contrast():
    a = 100 + 3 * np.sin(np.arange(128) / 4)[None].repeat(128, 0)
    out = Fl.apply('clahe', a, {'clip': 0.02})
    assert out.min() >= 0 and out.max() <= 1
    assert np.ptp(out) > 0.3


def test_background_subtraction_removes_a_tilted_plane():
    y, x = np.mgrid[:100, :120]
    a = 50 + 0.8 * x + 0.3 * y
    a[40:50, 40:50] += 60                                     # a feature sits on the background
    for m in ('plane', 'rolling_ball'):
        out = Fl.apply('background', a, {'mode': m, 'radius': 20})
        bg = np.ones(a.shape, bool)
        bg[35:55, 35:55] = False
        assert out[bg].std() < 3, m                         # plane gone (was ~25)
        assert out[42:48, 42:48].mean() - np.median(out[bg]) > 45, m


def test_bandpass_keeps_mid_frequencies_only():
    y, x = np.mgrid[:128, :128]
    mid = 20 * np.sin(2 * np.pi * x / 16)
    a = 0.5 * x + mid + RNG.normal(0, 5, x.shape)
    out = Fl.apply('bandpass', a, {'small_px': 3, 'large_px': 40}, pixel=1.0)
    assert power_at(out, 8) > 0.7 * power_at(a, 8)       # 16 px period kept
    assert np.polyfit(np.arange(128), out.mean(0), 1)[0] < 0.05   # ramp removed


def test_notch_removes_periodic_noise_and_keeps_the_rest():
    y, x = np.mgrid[:128, :128]
    blob = 80 * ((x - 64) ** 2 + (y - 64) ** 2 < 15 ** 2)
    a = 100 + blob + 15 * np.sin(2 * np.pi * x / 8)        # scan-line style interference
    out = Fl.apply('notch', a, {'n': 2})
    assert power_at(out, 16) < 0.1 * power_at(a, 16)
    assert abs(out[60:68, 60:68].mean() - out[5:15, 5:15].mean() - 80) < 8   # the real feature survives


@pytest.mark.parametrize('k', [3, 7])
def test_median_in_turn_equals_median_on_several_threads(k, monkeypatch):
    """A browser tab and a one-core machine run the row bands in turn; the pixels must be the same as on threads."""
    a = RNG.normal(100, 10, (240, 90))                    # not whole numbers, so SciPy bands are used for every size
    monkeypatch.setattr('os.cpu_count', lambda: 4)
    threaded = Fl._median(a, k)
    monkeypatch.setattr('sys.platform', 'emscripten')
    assert np.array_equal(Fl._median(a, k), threaded)
    monkeypatch.undo()
    monkeypatch.setattr('os.cpu_count', lambda: 1)
    assert np.array_equal(Fl._median(a, k), threaded)


def test_info_bar_is_left_untouched_and_input_unchanged():
    a = RNG.normal(100, 10, (120, 100))
    a[100:] = 255
    v = to8(a)
    a = ro(a)
    before = a.copy()
    r = Fl.run(a, v, {'pixel': 5.0}, {'method': 'median', 'size': 5})
    img = decode(r)
    assert np.array_equal(img[100:], v[100:]) and np.array_equal(a, before)
    assert r['data_height'] == 100


@pytest.mark.parametrize('p', [{'method': 'nope'}, {'method': 'median', 'size': 4}, {'method': 'gaussian', 'sigma': 0},
                               {'method': 'background', 'mode': 'x'}, {'method': 'bandpass', 'small_px': 30, 'large_px': 10}])
def test_bad_parameters(p):
    with pytest.raises(HTTPException) as e:
        run(RNG.normal(100, 10, (64, 64)), **p)
    assert e.value.status_code == 422


def test_plane_fit_does_not_tilt_a_two_level_image():
    """Review fix: inliers were taken around zero residual, not the median, so steps added a false tilt."""
    a = np.zeros((100, 120))
    a[:40] = 100
    out = Fl.apply('background', a, {'mode': 'plane'})
    assert np.ptp(out[60:]) < 1 and np.ptp(out[:40]) < 1


def test_large_median_is_refused():
    with pytest.raises(HTTPException):
        Fl.apply('median', np.zeros((20, 20)), {'size': 31})
