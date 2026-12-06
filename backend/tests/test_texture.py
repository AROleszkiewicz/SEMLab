"""Texture tools (Gwyddion-style): radial PSD, 2D autocorrelation and orientation (structure tensor)."""
import numpy as np
import pytest
from scipy.ndimage import gaussian_filter

from plugins import acf, orientation, psd

RNG = np.random.default_rng(11)


def ro(a):
    a = np.ascontiguousarray(a)
    a.setflags(write=False)
    return a


def view(a):
    a = np.asarray(a, float)
    return ro(np.clip((a - a.min()) / max(np.ptp(a), 1e-9) * 255, 0, 255).astype(np.uint8))


def lines(period=16.0, angle=0.0, shape=(256, 256), noise=0.0):
    """Sinusoidal lines; `angle` = line direction, CCW from +x as displayed (y up)."""
    y, x = np.mgrid[:shape[0], :shape[1]].astype(float)
    t = np.radians(angle)
    # coordinate across the lines (normal to the line direction), with displayed y up = -row
    u = -x * np.sin(t) - y * np.cos(t)
    return 100 + 50 * np.cos(2 * np.pi * u / period) + RNG.normal(0, noise, shape) if noise else 100 + 50 * np.cos(2 * np.pi * u / period)


def run(mod, a, pixel=2.0, **p):
    return mod.run(ro(a), view(a), {'pixel': pixel}, p)


# ---- radial PSD ------------------------------------------------------------------------------------------
def test_psd_peak_at_the_grating_frequency():
    r = run(psd, lines(16), pixel=2.0)
    assert r['unit'] == 'nm' and r['value'] == pytest.approx(32, rel=0.03)        # period 16 px × 2 nm
    assert r['k_unit'] == 'nm⁻¹' and len(r['k']) == len(r['psd'])
    assert r['k'][int(np.argmax(r['psd']))] == pytest.approx(1 / 32, rel=0.06)
    assert not r['note']


def test_psd_flags_red_noise_without_a_period():
    y, x = np.mgrid[:128, :128]
    r = run(psd, 0.5 * x + 0.3 * y + RNG.normal(0, .5, x.shape))
    assert 'No clear periodicity' in r['note']


def test_psd_integrates_to_the_variance_for_white_noise():
    a = RNG.normal(0, 7, (256, 256))
    r = run(psd, a, pixel=1.0)
    assert r['rms'] == pytest.approx(7, rel=0.05)
    assert r['variance_from_psd'] == pytest.approx(49, rel=0.1)


# ---- autocorrelation -------------------------------------------------------------------------------------
def test_acf_correlation_length_of_gaussian_correlated_noise():
    s = 4.0
    a = gaussian_filter(RNG.normal(0, 1, (512, 512)), s)
    r = run(acf, a, pixel=1.0)
    assert r['name'] == 'Correlation length' and r['unit'] == 'nm'
    assert r['value'] == pytest.approx(2 * s, rel=0.1)          # ACF = exp(-r²/4σ²) falls to 1/e at r = 2σ
    assert r['acf_radial'][0] == pytest.approx(1)


def test_acf_lattice_vector_of_a_grating():
    r = run(acf, lines(20, angle=90), pixel=1.5)                 # vertical lines, period 20 px
    assert r['lattice']['length'] == pytest.approx(30, rel=0.03)
    assert min(r['lattice']['angle'] % 180, 180 - r['lattice']['angle'] % 180) < 2   # lattice vector along x


# ---- orientation -----------------------------------------------------------------------------------------
@pytest.mark.parametrize('ang', [0, 30, 90, 135])
def test_orientation_of_lines(ang):
    r = run(orientation, lines(12, angle=ang, noise=5))
    d = abs((r['value'] - ang + 90) % 180 - 90)
    assert d < 2 and r['unit'] == '°' and r['coherency'] > 0.8
    assert len(r['histogram']['counts']) == 180


def test_isotropic_noise_has_low_coherency():
    r = run(orientation, gaussian_filter(RNG.normal(0, 1, (256, 256)), 2))
    assert r['coherency'] < 0.2


def test_acf_lattice_of_a_square_dot_array():
    y, x = np.mgrid[:256, :256]
    a = np.cos(2 * np.pi * x / 16) + np.cos(2 * np.pi * y / 16) + RNG.normal(0, .2, x.shape)
    r = run(acf, a, pixel=1.0)
    assert r['lattice']['length'] == pytest.approx(16, abs=1)
    assert min(r['lattice']['angle'] % 90, 90 - r['lattice']['angle'] % 90) < 5


def test_psd_reaches_nyquist_on_wide_images():
    """Review fix: rings were cut at the short side's Nyquist; a 2.5 px grating on a wide image was missed."""
    r = run(psd, lines(2.5, angle=90, shape=(300, 1024)), pixel=1.0)
    assert r['value'] == pytest.approx(2.5, rel=0.03)


def test_acf_does_not_report_window_edge_as_lattice():
    a = gaussian_filter(RNG.normal(0, 1, (256, 256)), 15)
    r = run(acf, a, pixel=1.0)
    assert r['lattice'] is None or r['lattice']['length'] < 0.9 * 64
