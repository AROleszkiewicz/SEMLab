"""Image filters shown as a removable display layer. The original data are never changed.

Filters run on the raw intensities above the instrument info bar; the bar is copied unchanged.
The result is scaled to 8 bit between its 0.5th and 99.5th percentile for display.
"""
from core import *
from metrology import data_height
from scipy.ndimage import median_filter
from skimage.exposure import equalize_adapthist
from skimage.restoration import rolling_ball

NAMES = dict(gaussian='Gaussian smoothing', median='Median filter', unsharp='Unsharp mask', clahe='CLAHE (local contrast)',
             background='Background subtraction', bandpass='FFT band-pass', notch='Periodic-noise removal (FFT notch)')
HOW = dict(
    gaussian='Gaussian smoothing with σ px.',
    median='Median of a size × size neighbourhood; removes spikes and salt noise while keeping edges.',
    unsharp='Unsharp mask: image + amount × (image − Gaussian(σ)).',
    clahe='Contrast-limited adaptive histogram equalisation (scikit-image), clip limit and tile size in px.',
    background='Background subtraction: a robustly fitted plane, or a rolling-ball background of the given radius (scikit-image).',
    bandpass='FFT band-pass keeping structures between the small and large sizes (Gaussian filter edges, as in ImageJ).',
    notch='Periodic noise removal: the n strongest spectral peaks outside the protected centre (and their conjugates) are suppressed with Gaussian notches; a peak counts only if it is ≥10× the median of its frequency ring, so image content is kept.')


def _num(p, k, d, lo, hi, msg, cast=float):
    try:
        x = cast(d if p.get(k) is None else p.get(k))
    except (TypeError, ValueError):
        fail(msg)
    if not np.isfinite(x) or not lo <= x <= hi:
        fail(msg)
    return x


def _plane(a):
    y, x = np.mgrid[:a.shape[0], :a.shape[1]]
    A = np.c_[x.ravel(), y.ravel(), np.ones(a.size)]
    z = a.ravel()
    m0 = 1.4826 * np.median(np.abs(z - np.median(z)))
    w = np.abs(z - np.median(z)) <= 3 * m0 + 1e-9          # start from the majority level, not all pixels
    if w.sum() < max(3, 0.01 * a.size):
        w = np.ones(a.size, bool)
    for _ in range(4):        # refit without outliers so features do not tilt the plane
        c = np.linalg.lstsq(A[w], a.ravel()[w], rcond=None)[0]
        r = a.ravel() - A @ c
        s = 1.4826 * np.median(np.abs(r[w] - np.median(r[w]))) + 1e-9
        w2 = np.abs(r - np.median(r[w])) < 3 * s + 1e-6
        if w2.sum() < max(3, 0.01 * a.size):
            break
        w = w2
    return (A @ c).reshape(a.shape)


def _ball(a, r):
    """Rolling-ball background. Large balls run on a shrunken image (min-pooled, like ImageJ) and are scaled back up."""
    f = max(1, int(np.ceil(r / 10)))
    if f == 1:
        return rolling_ball(a, radius=r)
    h, w = a.shape
    hp, wp = -(-h // f) * f, -(-w // f) * f
    small = np.pad(a, ((0, hp - h), (0, wp - w)), mode='edge').reshape(hp // f, f, wp // f, f).min(axis=(1, 3))
    b = rolling_ball(small, radius=r / f)
    big = cv2.resize(b, (wp, hp), interpolation=cv2.INTER_LINEAR)[:h, :w]
    return np.minimum(big, cv2.GaussianBlur(a, (0, 0), 1))     # background never above the (lightly smoothed) image


def _gauss(shape, cy, cx, s):
    y, x = np.ogrid[:shape[0], :shape[1]]
    return np.exp(-((y - cy) ** 2 + (x - cx) ** 2) / (2 * s * s))


def _median(a, k):
    """Exact k×k median with edge replication: OpenCV for 3/5 px when float32 is lossless, else SciPy in parallel row bands."""
    if k <= 5 and np.abs(a).max() < 2 ** 24 and np.array_equal(a, np.round(a)):
        return cv2.medianBlur(a.astype(np.float32), k).astype(float)
    from concurrent.futures import ThreadPoolExecutor
    import os
    import sys
    H, h = a.shape[0], k // 2
    n = max(1, min(os.cpu_count() or 1, 16, H // (4 * k)))
    edges = np.linspace(0, H, n + 1).astype(int)
    out = np.empty_like(a)
    def band(i):
        y0, y1 = edges[i], edges[i + 1]
        lo, hi = max(0, y0 - h), min(H, y1 + h)
        out[y0:y1] = median_filter(a[lo:hi], k, mode='nearest')[y0 - lo:y1 - lo]
    if n == 1 or sys.platform == 'emscripten':               # one band, or a browser tab, which has no threads to lend: the same bands in turn
        for i in range(n):
            band(i)
        return out
    with ThreadPoolExecutor(n) as ex:
        list(ex.map(band, range(n)))
    return out


def apply(method, a, p, pixel=None):
    """Return the filtered float image (same shape as a)."""
    a = np.asarray(a, float)
    if method == 'gaussian':
        return cv2.GaussianBlur(a, (0, 0), _num(p, 'sigma', 1.5, .1, 50, 'Sigma must be 0.1–50 px.'))
    if method == 'median':
        k = _num(p, 'size', 3, 3, 15, 'Median size must be an odd number of pixels, 3–15.', int)
        if k % 2 == 0:
            fail('Median size must be an odd number of pixels, 3–15.')
        return _median(a, k)
    if method == 'unsharp':
        s = _num(p, 'sigma', 2, .1, 50, 'Sigma must be 0.1–50 px.')
        return a + _num(p, 'amount', 1, 0, 10, 'Amount must be 0–10.') * (a - cv2.GaussianBlur(a, (0, 0), s))
    if method == 'clahe':
        c = _num(p, 'clip', .01, .001, 1, 'Clip limit must be 0.001–1.')
        t = _num(p, 'tile', 64, 8, 1024, 'Tile size must be 8–1024 px.', int)
        lo, hi = np.percentile(a, [.1, 99.9])
        return equalize_adapthist(np.clip((a - lo) / max(hi - lo, 1e-9), 0, 1), kernel_size=min(t, *a.shape), clip_limit=c)
    if method == 'background':
        mode = p.get('mode') or 'rolling_ball'
        if mode == 'plane':
            return a - _plane(a)
        if mode != 'rolling_ball':
            fail('Background mode must be plane or rolling_ball.')
        r = _num(p, 'radius', 50, 2, 1000, 'Ball radius must be 2–1000 px.')
        return a - _ball(-a if p.get('light_background') else a, r) * (-1 if p.get('light_background') else 1)
    if method not in ('bandpass', 'notch'):
        fail('Filter must be one of: ' + ', '.join(NAMES) + '.')
    h0, w0 = a.shape
    pad = method == 'bandpass'          # notch keeps the periodic frame so the interference stays a sharp peak
    a = a if not pad else np.pad(a, ((h0 // 2, h0 - h0 // 2), (w0 // 2, w0 - w0 // 2)), mode='symmetric')   # mirror: no wrap-around edges
    crop = (slice(h0 // 2, h0 // 2 + h0), slice(w0 // 2, w0 // 2 + w0)) if pad else (slice(None), slice(None))
    H, W = a.shape
    cy, cx = H // 2, W // 2
    if method == 'bandpass':
        sm = _num(p, 'small_px', 3, .5, 1e4, 'Small structure size must be 0.5 px or more.')
        lg = _num(p, 'large_px', 40, 1, 1e5, 'Large structure size must be larger than the small one.')
        if lg <= sm:
            fail('Large structure size must be larger than the small one.')
        from scipy import fft as sfft                         # real FFT, all cores: same filter, ~4× faster
        m = a.mean()
        f = np.hypot(sfft.fftfreq(H)[:, None], sfft.rfftfreq(W)[None, :])   # cycles per px
        keep = np.exp(-2 * (f * sm) ** 2) * (1 - np.exp(-2 * (f * lg) ** 2))
        return (sfft.irfft2(sfft.rfft2(a - m, workers=-1) * keep, s=(H, W), workers=-1) + m)[crop]
    F = np.fft.fftshift(np.fft.fft2(a - a.mean()))
    n = _num(p, 'n', 2, 1, 20, 'Number of peaks must be 1–20.', int)
    dc = _num(p, 'dc_px', 4, 1, 100, 'Protected centre must be 1–100 px.')
    y, x = np.ogrid[:H, :W]
    R = np.hypot(y - cy, x - cx)
    P = np.abs(F) * (R > dc)
    ring = np.abs(F)
    mask = np.ones(F.shape)
    s = max(1.0, min(H, W) / 256)
    for _ in range(n):
        j, i = np.unravel_index(np.argmax(P), P.shape)
        rr = R[j, i]
        if P[j, i] <= 0 or P[j, i] < 10 * np.median(ring[np.abs(R - rr) < 1.5]):
            break                       # only sharp outliers on their frequency ring are interference, not image content
        for yy, xx in ((j, i), ((2 * cy - j) % H, (2 * cx - i) % W)):
            mask *= 1 - _gauss(F.shape, yy, xx, s)
            P = P * (1 - _gauss(F.shape, yy, xx, 3 * s))
    return (np.real(np.fft.ifft2(np.fft.ifftshift(F * mask))) + a.mean())[crop]


def run(a, v, m, p):
    method = p.get('method') or 'gaussian'
    if method not in NAMES:
        fail('Filter must be one of: ' + ', '.join(NAMES) + '.')
    H = data_height(v)
    out = apply(method, a[:H], p, m.get('pixel'))
    lo, hi = np.percentile(out, [.5, 99.5])
    disp = np.array(v, copy=True)
    disp[:H] = np.clip((out - lo) / max(hi - lo, 1e-12) * 255, 0, 255).astype(np.uint8)
    key, d, unit = dict(gaussian=('sigma', 1.5, 'px σ'), median=('size', 3, 'px'), unsharp=('amount', 1, '×'),
                        clahe=('clip', .01, 'clip limit'), background=('radius', 50, 'px radius'),
                        bandpass=('large_px', 40, 'px'), notch=('n', 2, 'peaks'))[method]
    if method == 'background' and p.get('mode') == 'plane':
        key, d, unit = 'none', 1, 'plane'
    return result(NAMES[method], float(p.get(key) or d), unit, method_key=method, overlay=png(disp), data_height=int(H),
                  method=HOW[method] + ' Display layer only: the original data are unchanged and measurements use them; '
                                       'info bar rows are copied unchanged; display scaled between the 0.5th and 99.5th percentile.')
