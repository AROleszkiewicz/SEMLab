"""2D autocorrelation (Gwyddion "2D ACF"), image area only.

ACF of the mean-removed image by zero-padded FFT, normalised by the number of overlapping pixels at each
shift (unbiased) and to 1 at zero shift. Correlation length = shift where the radially averaged ACF first
drops to 1/e (linear interpolation; for a Gaussian-correlated surface this is 2σ of the correlation).
Lattice vector = the nearest local maximum (ACF > 0.2) outside the central lobe (outside the central lobe (ACF > 0.5 around zero shift)): the repeat distance and direction of gratings and lattices. Angles CCW from +x as displayed, 0–180°.
"""
from scipy.ndimage import label, maximum_filter

from core import *
from metrology import data_height


def acf2d(a):
    a = np.asarray(a, float)
    a = a - a.mean()
    H, W = a.shape
    F = np.fft.rfft2(a, (2 * H, 2 * W))
    c = np.fft.irfft2(np.abs(F) ** 2, (2 * H, 2 * W))
    n = np.fft.irfft2(np.abs(np.fft.rfft2(np.ones_like(a), (2 * H, 2 * W))) ** 2, (2 * H, 2 * W))
    c = np.fft.fftshift(c / np.maximum(np.rint(n), 1))
    return c / c[H, W], (H, W)


def run(a, v, m, p):
    Hd = data_height(v)
    img = np.asarray(a[:Hd], float)
    if min(img.shape) < 16:
        fail('The image area is too small for an ACF (needs 16 × 16 px).')
    if img.std() == 0:
        fail('The image is flat; there is nothing to correlate.')
    px = m.get('pixel')
    s = px or 1.0
    unit = 'nm' if px else 'px'
    c, (cy, cx) = acf2d(img)
    H, W = img.shape
    R = min(H, W) // 4                                   # shifts up to a quarter of the image: enough overlap
    win = c[cy - R:cy + R + 1, cx - R:cx + R + 1]
    yy, xx = np.mgrid[-R:R + 1, -R:R + 1]
    r = np.hypot(yy, xx)
    ri = np.rint(r).astype(int)
    sel = ri <= R
    rad = np.bincount(ri[sel], win[sel], R + 1) / np.maximum(np.bincount(ri[sel], minlength=R + 1), 1)
    below = np.nonzero(rad < 1 / np.e)[0]
    if len(below):
        i = int(below[0])
        L = (i - 1) + (rad[i - 1] - 1 / np.e) / (rad[i - 1] - rad[i])
        note = ''
    else:
        L, note = float(R), ' The ACF stays above 1/e within a quarter of the image: the correlation length is a lower bound.'
    lab, _ = label(win > 0.5)
    lobe = lab == lab[R, R]                              # central lobe: ACF > 0.5 connected to zero shift
    pk = (win >= 0.995 * maximum_filter(win, size=5, mode='constant', cval=np.inf)) & (win > 0.2) & ~lobe     # near-max: ridges (gratings) are flat
    lattice = None
    if pk.any():
        d = np.where(pk, r, np.inf)
        j = np.unravel_index(np.argmin(d), d.shape)
        dx, dy = float(xx[j]), float(yy[j])
        lattice = dict(length=round(float(np.hypot(dx, dy)) * s, 4), angle=round(float(np.degrees(np.arctan2(-dy, dx)) % 180), 2) % 180,
                       acf=round(float(win[j]), 4), dx_px=dx, dy_px=dy)
    view8 = np.clip((win + 1) / 2 * 255, 0, 255).astype(np.uint8)
    img_png = png(cv2.applyColorMap(view8, cv2.COLORMAP_TWILIGHT_SHIFTED))
    return result('Correlation length', L * s, unit, kind='acf', acf_radial=rad.round(5).tolist(),
                  r=(np.arange(R + 1) * s).round(4).tolist(), lattice=lattice, spectrum=img_png, half_size_px=R,
                  data_height=int(Hd),
                  method=f'Unbiased 2D autocorrelation of rows 0–{Hd - 1} (info bar excluded), normalised to 1 at zero shift; '
                         f'shown for shifts up to ±{R} px. Correlation length: radial ACF = 1/e. Lattice vector: nearest ACF '
                         f'maximum > 0.2 outside the central lobe (ACF > 0.5 around zero shift); angle CCW from +x as displayed.' + note)
