"""Calibration check with a grating of known pitch.

The pitch is found as the frequency that maximises the windowed Fourier sum of the whole field, refined well below one
frequency bin. It averages over all lines, so it is far more precise than the distance between two lines. The uncertainty is the standard error of
the pitch over 4 separate strips cut along the lines. Only the direction across the lines is checked.
"""
from scipy.optimize import minimize

from core import *
from metrology import data_height


def _field(a):
    x = a.astype(float)
    x = x - x.mean()
    w = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    return (x - (x * w).sum() / w.sum()) * w


def _refine(f, k):
    """Frequency vector (cycles/px) near k with the largest |Σ f·exp(-2πi k·r)|."""
    H, W = f.shape
    y, x = np.arange(H) - H / 2, np.arange(W) - W / 2
    def cost(q):
        return -abs(np.exp(-2j * np.pi * q[1] * y) @ f @ np.exp(-2j * np.pi * q[0] * x))
    c0 = -cost(k)
    s = .4 / np.array([W, H])
    r = minimize(lambda q: cost(k + q * s) / max(c0, 1e-12), [0, 0], method='Nelder-Mead', options=dict(xatol=1e-5, fatol=1e-12, initial_simplex=[[0, 0], [1, 0], [0, 1]]))
    return k + r.x * s


def run(a, v, m, p):
    from process import num
    known = num(p, 'pitch', None, 1, 1e8, 'Known pitch (nm)') if p.get('pitch') is not None else fail('Enter the certified pitch of the grating in nm.')
    u_known = num(p, 'u_pitch', 0, 0, known / 2, 'Uncertainty of the pitch (nm)')
    H = data_height(v)
    f = _field(a[:H])
    P = np.abs(np.fft.rfft2(f)) ** 2
    fy, fx = np.fft.fftfreq(f.shape[0])[:, None], np.fft.rfftfreq(f.shape[1])[None, :]
    k = np.hypot(fx, fy)
    px = m.get('pixel')
    ok = (k > 3 / min(f.shape)) & (k < .4)
    if px:                                    # ±25 % around the expected pitch, so a harmonic is never taken for the pitch
        e = px / known
        ok &= (k > e / 1.25) & (k < e * 1.25)
        if e * min(f.shape) < 3:
            fail('Fewer than 3 periods of this pitch fit in the image. Use a lower magnification.')
        if e > .4:
            fail('The pitch is smaller than 2.5 pixels in this image. Use a higher magnification.')
    if not ok.any():
        fail('No period of this size fits in the image.')
    Q = np.where(ok, P, 0)
    j, i = np.unravel_index(np.argmax(Q), Q.shape)
    bg = np.median(P[ok])
    if Q[j, i] < 200 * bg:
        fail('No clear periodic pattern near this pitch. Check the pitch, or the pixel size may be wrong by more than 25 %.')
    k0 = _refine(f, np.array([fx[0, i], fy[j, 0]]))
    per = 1 / np.hypot(*k0)
    along_y = abs(k0[0]) >= abs(k0[1])        # lines run mostly along y: cut strips along y
    parts = np.array_split(np.asarray(a[:H]), 4, axis=0 if along_y else 1)
    ps = np.array([1 / np.hypot(*_refine(_field(q), k0)) for q in parts])
    u_per = float(np.std(ps, ddof=1) / 2)
    pixel = known / per
    ur = float(np.hypot(u_per / per, u_known / known))
    ang = float(np.degrees(np.arctan2(-k0[1], k0[0])) % 180)
    unit = 'nm' if px else 'px'
    s = px or 1
    out = dict(pixel_new=float(f'{pixel:.8g}'), u_rel=float(f'{ur:.4g}'), known_pitch=known, u_known=u_known, period_px=round(per, 5), u_period_px=round(u_per, 5), direction=round(ang, 2), periods=round(float(np.hypot(k0[0] * f.shape[1], k0[1] * f.shape[0])), 1))
    stats = [result('Known pitch', known, 'nm', u=round(u_known, 4)), result('Direction across the lines', ang, '°'), result('Corrected pixel size', pixel, 'nm/px', u=float(f'{pixel * ur:.3g}')), result('Relative uncertainty of the corrected pixel size', 100 * ur, '%')]
    txt = ''
    if px:
        dev = 100 * (per * px / known - 1)
        out['scale'] = float(f'{pixel / px:.8g}')
        z = abs(dev) / (100 * ur) if ur > 0 else np.inf
        out['agrees'] = bool(z <= 2)
        stats.insert(1, result('Deviation of the present calibration', dev, '%', u=round(100 * ur, 4)))
        txt = (f'The present calibration reads {abs(dev):.2f} % too {"large" if dev > 0 else "small"}; ' + ('within' if z <= 2 else 'more than') + ' two standard uncertainties. ')
    return result('Measured pitch', per * s, unit, kind='calcheck', u=round(u_per * s, 5), stats=stats, data_height=int(H), **out,
                  method=txt + 'Pitch from the refined Fourier peak of the whole field; uncertainty from 4 strips along the lines, combined with the certificate value you entered. Valid for the direction across the lines, this magnification and working distance only; scan distortion and tilt are not separated.')
