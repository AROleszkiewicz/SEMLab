"""FFT of the image area (instrument info bar excluded): centred log-magnitude spectrum and periodicity readout.

Dominant period (grating pitch / lattice spacing) from the strongest peaks of the power spectrum.
Angle convention: angle of the wave vector, counter-clockwise from +x as displayed (y up), folded to
[0, 180). 0 deg = intensity varies along x (vertical lines); 90 deg = horizontal lines.
"""
from scipy import ndimage

from core import *
from metrology import data_height

EULER = 0.5772156649
MIN_STRENGTH = 0.005   # peaks weaker than 0.5 % of the strongest power are not reported
CONVENTION = ('Wave-vector angle, counter-clockwise from +x as displayed, 0-180°; '
              '0° = intensity varies along x (vertical lines).')


def _hann(n):
    """Periodic Hann window (Grandke interpolation is exact for a sinusoid under it)."""
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)


def _grandke(a, b, c):
    """Sub-bin offset of a peak with magnitudes a (left), b (centre), c (right) under a Hann window."""
    if b <= 0:
        return 0.0
    al, s = (c / b, 1) if c >= a else (a / b, -1)
    return float(np.clip(s * (2 * al - 1) / (al + 1), -0.5, 0.5))


def _gauss(a, b, c):
    """Sub-bin offset from a parabola through log magnitudes (independent estimate, used for the uncertainty)."""
    la, lb, lc = np.log(np.maximum([a, b, c], 1e-300))
    d = la - 2 * lb + lc
    return float(np.clip(0.5 * (la - lc) / d, -0.5, 0.5)) if d < 0 else 0.0


def _params(p, n):
    try:
        k, dc = int(p.get('n_peaks', 3)), float(p.get('dc_px', 3))
        thr = p.get('min_significance')
        thr = None if thr is None else float(thr)
    except (TypeError, ValueError):
        fail('FFT parameters must be numbers.')
    if not 1 <= k <= 10 or not 0 <= dc <= 50 or (thr is not None and not 1 <= thr <= 1e9):
        fail('FFT: n_peaks 1-10, dc_px 0-50 bins, min_significance 1-1e9.')
    # Default: ~1 % chance that pure noise yields a peak (exponential power, n/2 independent bins).
    return k, dc, thr if thr is not None else float(np.log(n / 2) + np.log(100))


def _peaks(F, H, W, px, kscale, k_max, dc, thr):
    M = np.abs(F)
    P = M ** 2
    cy, cx = H // 2, W // 2
    iy, ix = np.mgrid[-cy:H - cy, -cx:W - cx]
    S = max(H, W)
    ring = np.rint(np.hypot(ix * S / W, iy * S / H)).astype(int).ravel()
    # Background per ring of equal |k|: E[ln P] = ln(mean) - gamma for exponentially distributed noise power.
    lp = np.log(np.maximum(P, 1e-300))
    bg = np.exp(np.bincount(ring, lp.ravel()) / np.maximum(np.bincount(ring), 1) + EULER)[ring].reshape(P.shape)
    sig = P / np.maximum(bg, 1e-300)
    half = (iy > 0) | ((iy == 0) & (ix > 0))          # each conjugate pair counted once
    cand = half & (np.hypot(ix, iy) > dc) & (sig >= thr) & (P == ndimage.maximum_filter(P, 5, mode='wrap'))
    ys, xs = np.nonzero(cand)
    order = np.argsort(-P[ys, xs], kind='stable')
    out, taken = [], []
    for r, c in zip(ys[order], xs[order]):
        if len(out) == k_max or P[r, c] < MIN_STRENGTH * P[ys[order[0]], xs[order[0]]]:
            break
        fi, fj = ix[r, c], iy[r, c]
        if any(min(np.hypot(fi - a, fj - b), np.hypot(fi + a, fj + b)) < 3 for a, b in taken):
            continue                                    # sidelobe / shoulder of an accepted peak
        taken.append((fi, fj))
        row = (M[r, (c - 1) % W], M[r, c], M[r, (c + 1) % W])
        col = (M[(r - 1) % H, c], M[r, c], M[(r + 1) % H, c])
        dx, dy = _grandke(*row), _grandke(*col)
        ux = max(abs(dx - _gauss(*row)), 0.05)          # estimator disagreement, floored at 0.05 bin
        uy = max(abs(dy - _gauss(*col)), 0.05)
        fx, fy = fi + dx, fj + dy                       # refined bins
        kx, ky = fx / (W * px), fy / (H * px)           # cycles per unit length; ky positive = down
        k = np.hypot(kx, ky)
        period = 1 / k
        dk = np.hypot(kx * ux / (W * px), ky * uy / (H * px)) / k
        dk0 = np.hypot(kx * 0.5 / (W * px), ky * 0.5 / (H * px)) / k
        ang = float(np.degrees(np.arctan2(-ky, kx)) % 180)
        out.append(dict(period=round(float(period), 4), u=round(float(period ** 2 * dk), 4),
                        u_bin=round(float(period ** 2 * dk0), 4), k=round(float(k * kscale), 6),
                        angle=round(ang, 2) % 180, line_angle=round((ang + 90) % 180, 2) % 180,
                        strength=float(P[r, c]), significance=round(float(sig[r, c]), 1),
                        x=round(float(cx + fx), 3), y=round(float(cy + fy), 3),
                        x2=round(float(cx - fx), 3), y2=round(float(cy - fy), 3)))
    if out:
        p0, a0 = out[0]['period'], out[0]['angle']
        s0 = out[0]['strength']
        for q in out:
            q['strength'] = round(q['strength'] / s0, 4)
            g = q['significance']
            q['confidence'] = 'high' if g >= 1e4 else 'medium' if g >= 300 else 'low'
            n = p0 / q['period']
            d = abs((q['angle'] - a0 + 90) % 180 - 90)
            q['harmonic'] = int(round(n)) if round(n) >= 2 and abs(n / round(n) - 1) < 0.03 and d < 3 else 0
    return out


def run(a, v, m, p):
    H = data_height(v)
    x = a[:H].astype(float)
    Hd, W = x.shape
    k_max, dc, thr = _params(p, x.size)
    F = np.fft.fftshift(np.fft.fft2((x - x.mean()) * np.outer(_hann(Hd), _hann(W))))
    z = cv2.normalize(np.log1p(np.abs(F)), None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
    cal = bool(m.get('pixel'))
    px = m['pixel'] if cal else 1.0
    unit, k_unit = ('nm', 'cycles/µm') if cal else ('px', 'cycles/px')
    peaks = _peaks(F, Hd, W, px, 1000 if cal else 1, k_max, dc, thr)
    bin_v = (1000 if cal else 1) / (W * px)
    bar = f' Instrument info bar below row {H} excluded.' if H < a.shape[0] else ''
    method = ('Mean removed; periodic Hann window; centered log magnitude. Frequency domain, not a spatial overlay. '
              f'Peaks: power-spectrum maxima outside a {dc:g}-bin DC disc with power/ring background >= {thr:.1f}; '
              'conjugate pairs counted once; Grandke sub-bin refinement; period = 1/|k|, kx = ix/(W·px), '
              'ky = iy/(H·px). ' + CONVENTION + ' Confidence from significance: high >= 1e4, medium >= 300, else low '
              '(non-periodic objects also give spectral peaks; crop to the periodic region). u: refinement uncertainty; u_bin: half-bin resolution.' + bar)
    extra = dict(spectrum=png(z), data_height=H, method=method, peaks=peaks, bin=round(bin_v, 6), bin_unit=k_unit,
                 k_unit=k_unit, spectrum_center=dict(x=W // 2, y=Hd // 2), angle_convention=CONVENTION)
    if not peaks:
        return result('FFT horizontal bin', bin_v, k_unit, note='No significant periodicity found.', **extra)
    p0 = peaks[0]
    return result('Dominant period', p0['period'], unit, u=p0['u'], angle=p0['angle'], confidence=p0['confidence'], **extra)
