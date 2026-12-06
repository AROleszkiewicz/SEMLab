"""Radial power spectral density (Gwyddion "radial PSDF"), image area only.

PSD: Hann-windowed 2D FFT of the mean-removed image, |F|² / (N · mean(w²)) so that its mean over all
frequency bins equals the variance (Parseval with window power correction), scaled by the pixel area to a
density in intensity²·unit² that integrates over k-space (cycles per unit length) to the variance.
The radial PSD is the average over rings of width 1/(max(W, H)·pixel). The dominant period is 1/k at the
strongest ring (DC excluded). Isotropic and line textures both show a peak at their characteristic spacing.
"""
from core import *
from metrology import data_height


def spectrum(a, px):
    a = np.asarray(a, float)
    a = a - a.mean()
    H, W = a.shape
    w = np.outer(np.hanning(H), np.hanning(W))
    P = np.abs(np.fft.fft2(a * w)) ** 2 / (a.size * np.mean(w ** 2))
    k = np.hypot(*np.meshgrid(np.fft.fftfreq(H, px), np.fft.fftfreq(W, px), indexing='ij'))
    return P, k


def run(a, v, m, p):
    H = data_height(v)
    img = np.asarray(a[:H], float)
    if min(img.shape) < 16:
        fail('The image area is too small for a PSD (needs 16 × 16 px).')
    px = m.get('pixel')
    s = px or 1.0
    unit = 'nm' if px else 'px'
    P, k = spectrum(img, s)
    dk = 1 / (max(img.shape) * s)
    idx = np.rint(k / dk).astype(int)
    nb = int(max(img.shape) // 2) + 1                   # up to Nyquist of the long side (outer rings are partial arcs)
    sel = (idx > 0) & (idx < nb)
    sums = np.bincount(idx[sel], P[sel], nb)
    cnt = np.bincount(idx[sel], minlength=nb)
    rad = np.divide(sums, cnt, out=np.zeros(nb), where=cnt > 0)[1:] * s * s
    kk = np.arange(1, nb) * dk
    j = int(np.argmax(rad))
    if 0 < j < len(rad) - 1 and rad[j] > 0:             # parabolic refinement on the log PSD
        la, lb, lc = np.log(np.maximum(rad[j - 1:j + 2], 1e-300))
        d = la - 2 * lb + lc
        off = float(np.clip(0.5 * (la - lc) / d, -.5, .5)) if d < 0 else 0.0
    else:
        off = 0.0
    kp = (j + 1 + off) * dk
    note = ('No clear periodicity: the power keeps rising toward the lowest frequencies, so the "period" is about the '
            'field of view. Use the ACF correlation length or crop to a periodic region.') if j < 2 else ''
    return result('PSD dominant period', 1 / kp, unit, kind='psd', k=kk.round(8).tolist(), psd=rad.tolist(),
                  k_unit=unit + '⁻¹', psd_unit=f'intensity²·{unit}²', rms=round(float(img.std()), 4),
                  variance_from_psd=round(float(P.mean()), 4), data_height=int(H), peak_k=kp, note=note,
                  method=f'Radial average of the Hann-windowed power spectrum over rows 0–{H - 1} (info bar excluded); '
                         f'ring width {dk:.4g} {unit}⁻¹; dominant period = 1/k at the strongest ring (DC excluded, '
                         'parabolic refinement on log PSD). The PSD integrates to the variance; rms is the image standard deviation.')
