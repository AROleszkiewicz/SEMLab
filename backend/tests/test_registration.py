"""Drift registration between two images (phase correlation) and the aligned / difference layers."""
import numpy as np
import pytest
from scipy.ndimage import gaussian_filter, shift as nd_shift

import registration as Rg

RNG = np.random.default_rng(8)


def scene(h=240, w=320):
    a = gaussian_filter(RNG.normal(0, 1, (h, w)), 3) * 400 + 100
    a[60:90, 100:180] += 80
    return a


@pytest.mark.parametrize('dx,dy', [(3.4, -2.2), (-12.0, 7.5), (0.3, 0.0)])
def test_recovers_subpixel_shift(dx, dy):
    ref = scene()
    mov = nd_shift(ref, (dy, dx), order=3, mode='nearest') + RNG.normal(0, 2, ref.shape)
    r = Rg.register(ref, mov)
    assert r['dx'] == pytest.approx(dx, abs=0.15) and r['dy'] == pytest.approx(dy, abs=0.15)
    assert r['response'] > 0.3


def test_aligned_difference_is_small_after_registration():
    ref = scene()
    mov = nd_shift(ref, (5, -4), order=3, mode='nearest')
    r = Rg.register(ref, mov)
    al = Rg.align(mov, r['dx'], r['dy'])
    inner = (slice(20, -20), slice(20, -20))
    assert np.abs(al - ref)[inner].mean() < 0.05 * np.abs(mov - ref)[inner].mean()


def test_unrelated_images_have_low_response():
    r = Rg.register(scene(), RNG.normal(0, 1, (240, 320)))
    assert r['response'] < 0.15
