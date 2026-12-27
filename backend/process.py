"""Image processing that makes a NEW image: crop, rotate, bin, denoise, flatten, deconvolve, combine, segment.

`apply(a, pixel, ops, other)` runs a list of operations on the data region (info bar already removed) and returns the new
array, its pixel size and a log. `tiff()` writes the result with calibration and full provenance (parent name and SHA-256,
every operation with its parameters) as JSON in ImageDescription, which vendors/semlab.py reads back.
The parent file is only read. Integer images stay integer when an operation keeps their grey scale; otherwise the result
is 32-bit float, so nothing is clipped silently.
"""
import io
import json

import cv2
import numpy as np
import tifffile

from core import fail
from plugins import filters

MAX_OPS, MAX_PIXELS = 20, 4096 * 4096
KEEP = {'crop', 'rotate', 'flip', 'bin', 'gaussian', 'median', 'nlm', 'tv', 'destripe'}      # grey scale preserved
NAMES = {**filters.NAMES, 'crop': 'Crop', 'rotate': 'Rotate', 'flip': 'Flip', 'bin': 'Bin pixels', 'invert': 'Invert',
         'nlm': 'Non-local means denoising', 'tv': 'Total-variation denoising', 'destripe': 'Scan-line correction', 'flatten': 'Flatten background',
         'levels': 'Contrast and gamma', 'deconvolve': 'Richardson-Lucy deconvolution', 'math': 'Image arithmetic', 'mask': 'Threshold to mask',
         'classes': 'Trained classes','blindspot':'Self-supervised blind-spot denoising'}


def num(p, k, d, lo, hi, what, cast=float):
    try:
        x = cast(d if p.get(k) is None else p.get(k))
    except (TypeError, ValueError, OverflowError):
        fail(f'{what} must be a number from {lo:g} to {hi:g}.')
    if not np.isfinite(x) or not lo <= x <= hi:
        fail(f'{what} must be a number from {lo:g} to {hi:g}.')
    return x


def noise_sigma(a):
    """White-noise standard deviation from the Laplacian-difference mask of Immerkaer (1996), with a robust (MAD) scale so
    edges do not count as noise. Noise that is correlated between pixels (smoothed or compressed images) is underestimated."""
    k = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], float)
    r = cv2.filter2D(np.asarray(a, float), -1, k)[1:-1, 1:-1]
    return float(1.4826 * np.median(np.abs(r - np.median(r))) / 6)


def crop(a, p):
    H, W = a.shape
    try:
        x, y, w, h = (int(round(float(p[k]))) for k in 'xywh')
    except (KeyError, TypeError, ValueError, OverflowError):
        fail('Crop needs x, y, width and height in pixels.')
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 - x0 < 8 or y1 - y0 < 8:
        fail('The crop area must cover at least 8 × 8 pixels of the image.')
    return a[y0:y1, x0:x1], dict(x=x0, y=y0, w=x1 - x0, h=y1 - y0)


def rotate(a, p):
    """Counter-clockwise as displayed. Multiples of 90° move pixels exactly; other angles interpolate (bilinear) and keep
    the largest upright rectangle without empty corners."""
    t = num(p, 'angle', 90, -360, 360, 'Angle') % 360
    if t % 90 == 0:
        return np.rot90(a, int(t // 90)), dict(angle=t)
    h, w = a.shape
    M = cv2.getRotationMatrix2D(((w - 1) / 2, (h - 1) / 2), t, 1)
    r = cv2.warpAffine(a.astype(np.float32), M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) if t < 45 or t > 315 or 135 < t < 225 else None
    if r is None:                        # near 90°: turn exactly first, then rotate by the remainder
        q = 1 if t < 180 else 3
        r, d = rotate(np.rot90(a, q), dict(angle=t - 90 * q))
        return r, dict(angle=t)
    s, c = abs(np.sin(np.radians(t))), abs(np.cos(np.radians(t)))
    long, short = max(w, h), min(w, h)
    if short <= 2 * s * c * long or abs(s - c) < 1e-10:
        x = .5 * short
        wr, hr = (x / s, x / c) if w >= h else (x / c, x / s)
    else:
        q = c * c - s * s
        wr, hr = (w * c - h * s) / q, (h * c - w * s) / q
    wr, hr = max(8, int(wr) - 2), max(8, int(hr) - 2)
    y, x = (h - hr) // 2, (w - wr) // 2
    return r[y:y + hr, x:x + wr], dict(angle=t)


def bin_(a, p):
    f = num(p, 'factor', 2, 2, 16, 'Bin factor', int)
    H, W = (n // f * f for n in a.shape)
    if min(H, W) // f < 8:
        fail('The image is too small for this bin factor.')
    return a[:H, :W].astype(float).reshape(H // f, f, W // f, f).mean((1, 3)), dict(factor=f)


def nlm(a, p):
    from skimage.restoration import denoise_nl_means
    k = num(p, 'strength', .8, .1, 3, 'Strength')
    s = noise_sigma(a)
    if s <= 0:
        return a.astype(float), dict(strength=k, noise=0)
    return denoise_nl_means(a.astype(np.float32), patch_size=5, patch_distance=6, h=k * s, sigma=s, fast_mode=True), dict(strength=k, noise=round(s, 4))


def tv(a, p):
    from skimage.restoration import denoise_tv_chambolle
    k = num(p, 'strength', 1, .05, 10, 'Strength')
    s = noise_sigma(a) or 1
    return denoise_tv_chambolle(a.astype(np.float32) / s, weight=k, max_num_iter=100) * s, dict(strength=k, noise=round(s, 4))


def line_offsets(a, window=21):
    """Offset of each scan row: median over the row of (pixel - vertical running median of `window` rows). Features taller than
    half the window cancel, as does any slow brightness trend."""
    from scipy.ndimage import median_filter
    b = np.asarray(a[:, ::max(1, a.shape[1] // 512)], float)          # some 500 columns are enough for a row median
    return np.median(b - median_filter(b, (2 * (int(window) // 2) + 1, 1), mode='nearest'), axis=1)


def destripe(a, p):
    k = num(p, 'keep', 21, 3, 101, 'Window (rows)', int)
    b = a.astype(float) if a.dtype.kind == 'f' else a + np.random.default_rng(0).uniform(-.5, .5, a.shape)     # dither: a median of whole numbers moves in steps
    o = line_offsets(b, k)
    return a - o[:, None], dict(keep=k, rms=round(float(o.std()), 4))


def surface(a, order):
    """Robust polynomial background (order 1-3), fitted to at most ~40 000 pixels; outliers beyond 2.5 robust SD dropped."""
    H, W = a.shape
    st = max(1, int(np.sqrt(H * W / 40000)))
    y, x = np.mgrid[:H:st, :W:st]
    def basis(x, y):
        u, v = 2 * x / max(W - 1, 1) - 1, 2 * y / max(H - 1, 1) - 1
        return [u ** i * v ** j for i in range(order + 1) for j in range(order + 1 - i)]
    A = np.stack([q.ravel() * 1. for q in basis(x, y)], 1)
    z = a[::st, ::st].ravel().astype(float)
    w = np.ones(len(z), bool)
    for _ in range(6):
        c = np.linalg.lstsq(A[w], z[w], rcond=None)[0]
        r = z - A @ c
        s = 1.4826 * np.median(np.abs(r[w] - np.median(r[w]))) + 1e-9
        w2 = np.abs(r - np.median(r[w])) < 2.5 * s
        if w2.sum() < max(20, .2 * len(z)):
            break
        w = w2
    yy, xx = np.ogrid[:H, :W]
    return sum(k * b for k, b in zip(c, basis(xx * 1., yy * 1.)))


def deconvolve(a, p):
    from skimage.restoration import richardson_lucy
    s = num(p, 'sigma', 1.5, .3, 15, 'Beam blur σ (px)')
    n = num(p, 'iterations', 15, 1, 200, 'Iterations', int)
    r = int(np.ceil(4 * s))
    g = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * s * s))
    lo, hi = float(a.min()), float(a.max())
    x = np.pad((a.astype(float) - lo) / max(hi - lo, 1e-12), r, mode='reflect') if min(a.shape) > r else fail('The image is too small for this blur.')
    y = richardson_lucy(x, np.outer(g, g) / g.sum() ** 2, num_iter=n, clip=False, filter_epsilon=1e-6)
    return y[r:-r, r:-r] * (hi - lo) + lo, dict(sigma=s, iterations=n)


def arithmetic(a, pixel, p, other):
    op = p.get('op') or 'subtract'
    F = dict(add=lambda x, y: x + y, subtract=lambda x, y: x - y, multiply=lambda x, y: x * y, average=lambda x, y: (x + y) / 2,
             difference=lambda x, y: np.abs(x - y), maximum=np.maximum, minimum=np.minimum,
             divide=lambda x, y: x / np.where(np.abs(y) < 1e-9, np.nan, y))
    if op not in F:
        fail('Arithmetic must be one of: ' + ', '.join(F) + '.')
    log = dict(op=op)
    x = a.astype(float)
    if p.get('image'):
        b, px, sha = other(p['image'])
        if b.shape != a.shape:
            fail(f'Both images must have the same size (this one is {a.shape[1]} × {a.shape[0]}, the other {b.shape[1]} × {b.shape[0]} px without info bars).')
        if pixel and px and abs(px - pixel) > .01 * pixel:
            fail('The two images have different pixel sizes.')
        y = b.astype(float)
        log.update(image=p['image'], sha256=sha)
        if p.get('align'):
            from registration import align, register
            r = register(x, y)
            y = align(y, r['dx'], r['dy'])
            log.update(aligned=True, dx=round(r['dx'], 3), dy=round(r['dy'], 3), response=round(r['response'], 3))
    else:
        y = np.full(a.shape, num(p, 'constant', 1, -1e9, 1e9, 'Constant'))
        log['constant'] = float(y.flat[0])
    z = F[op](x, y)
    bad = ~np.isfinite(z)
    if bad.all():
        fail('Division by zero everywhere.')
    if bad.any():
        z[bad] = np.median(z[~bad]); log['undefined_pixels'] = int(bad.sum())
    return z, log


def view8(a):
    return a if a.dtype == np.uint8 else cv2.normalize(a, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)


def blindspot(a):
    """Predict from neighbours. On a 4×4 lattice, train on rows or columns two
    pixels from the held-out sites, so neither inputs nor labels see them.
    """
    from sklearn.ensemble import ExtraTreesRegressor
    if min(a.shape)<16 or a.size>4000000:
        fail('Blind-spot denoising: use a crop at least 16 × 16, up to four megapixels.')
    x=np.pad(a.astype(np.float32),1,mode='reflect')
    out=np.empty_like(a,dtype=np.float32)
    def features(y,z):
        neighbours=np.column_stack([x[y+i,z+j] for i in range(3) for j in range(3) if (i,j)!=(1,1)])
        return np.column_stack([neighbours,np.median(neighbours,axis=1)])
    rng=np.random.default_rng(7)
    h,w=a.shape
    for dy in range(4):
        for dx in range(4):
            y,z=np.mgrid[dy:h:4,dx:w:4]
            idx=rng.choice(a.size,min(16000,a.size),replace=False)
            ty,tz=np.divmod(idx,w)
            keep=((ty-dy)%4==2)|((tz-dx)%4==2)
            ty,tz=ty[keep][:5000],tz[keep][:5000]
            model=ExtraTreesRegressor(n_estimators=12,max_depth=12,min_samples_leaf=5,random_state=7,n_jobs=1)
            model.fit(features(ty,tz),a[ty,tz])
            out[y,z]=model.predict(features(y.ravel(),z.ravel())).reshape(y.shape)
    return out


def one(a, pixel, p, other):
    op = p.get('do')
    if op not in NAMES:
        fail('Unknown processing step: ' + str(op)[:40])
    log = {}
    if op=='blindspot':
        r=blindspot(a)
        residual=p.get('residual') is True
        if residual:
            r=a.astype(np.float32)-r
        log=dict(residual=residual,model='ExtraTrees 12 trees, 4x4 holdout')
    elif op == 'crop':
        r, log = crop(a, p)
    elif op == 'rotate':
        r, log = rotate(a, p)
    elif op == 'flip':
        ax = 'vertical' if p.get('axis') == 'vertical' else 'horizontal'
        r, log = np.flip(a, 0 if ax == 'vertical' else 1), dict(axis=ax)
    elif op == 'bin':
        r, log = bin_(a, p)
        pixel = pixel * log['factor'] if pixel else None
    elif op == 'invert':
        r = np.iinfo(a.dtype).max - a if a.dtype.kind == 'u' else a.max() + a.min() - a
    elif op in ('nlm', 'tv', 'destripe', 'deconvolve'):
        r, log = dict(nlm=nlm, tv=tv, destripe=destripe, deconvolve=deconvolve)[op](a, p)
    elif op == 'flatten':
        n = num(p, 'order', 1, 1, 3, 'Polynomial order', int)
        s = surface(a, n)
        r, log = a - s + s.mean(), dict(order=n, range=round(float(np.ptp(s)), 4))
    elif op == 'levels':
        lo, hi = num(p, 'low', .5, 0, 49, 'Low percentile'), num(p, 'high', 99.5, 51, 100, 'High percentile')
        g = num(p, 'gamma', 1, .1, 10, 'Gamma')
        q = np.percentile(a, [lo, hi])
        r = np.rint(255 * np.clip((a - q[0]) / max(q[1] - q[0], 1e-12), 0, 1) ** (1 / g)).astype(np.uint8)
        log = dict(low=lo, high=hi, gamma=g)
    elif op == 'math':
        r, log = arithmetic(a, pixel, p, other)
    elif op == 'mask':
        v = view8(a)
        t = cv2.threshold(v, 0, 255, cv2.THRESH_OTSU)[0] if p.get('threshold') is None else num(p, 'threshold', 128, 0, 255, 'Threshold')
        r = np.where((v <= t) if p.get('dark') else (v > t), 255, 0).astype(np.uint8)
        log = dict(threshold=float(t), dark=bool(p.get('dark')))
    elif op == 'classes':
        from plugins import classify
        tr = other(p['reference'], True) if p.get('reference') else (a, view8(a), {})
        lab, info = classify.label_image(a, tr[0], p)
        only = p.get('only')
        n = len(info['names'])
        r = (np.where(lab == int(only), 255, 0) if isinstance(only, int) and 0 <= only < n else np.rint(lab * (255 / max(n - 1, 1)))).astype(np.uint8)
        log = dict(names=info['names'], only=only, reference=p.get('reference'))
    else:
        r = filters.apply(op, a, p, pixel)
        log = {k: v for k, v in p.items() if k not in ("do",) and isinstance(v, (int, float, str, bool))}
    if op in KEEP and a.dtype.kind in 'ui' and r.dtype != a.dtype:
        i = np.iinfo(a.dtype)
        r = np.clip(np.rint(r), i.min, i.max).astype(a.dtype)
    elif r.dtype.kind == 'f':
        r = r.astype(np.float32)
    return np.ascontiguousarray(r), pixel, dict(do=op, name=NAMES[op], **{k: v for k, v in log.items() if k not in ('name', 'do')})


def apply(a, pixel, ops, other=None):
    if not isinstance(ops, list) or not ops or len(ops) > MAX_OPS or not all(isinstance(o, dict) for o in ops):
        fail(f'Choose 1 to {MAX_OPS} processing steps.')
    log = []
    for o in ops:
        a, pixel, d = one(a, pixel, o, other)
        log.append(d)
    if not np.isfinite(a).all():
        fail('The result holds undefined values.')
    return a, pixel, log


CARRY = ('voltage', 'magnification', 'working_distance', 'detector', 'date', 'stage')


def tiff(a, pixel, meta, parent, log):
    """TIFF bytes of a derived image. `parent`: list of dict(name, sha256)."""
    if a.size > MAX_PIXELS:
        fail('The result is larger than 4096 × 4096 pixels (16.8 megapixels).')
    d = dict(semlab=1, pixel_nm=pixel, parents=parent, steps=log, meta={k: meta[k] for k in CARRY if meta.get(k) not in (None, 'Not recorded')},
             calibration=meta.get('source') if pixel else None)
    b = io.BytesIO()
    kw = dict(resolution=(1e7 / pixel, 1e7 / pixel), resolutionunit='CENTIMETER') if pixel and 1e7 / pixel < 4e9 else {}
    tifffile.imwrite(b, a, photometric='minisblack', description=json.dumps(d), software='SEMLab', metadata=None, compression='deflate', **kw)
    return b.getvalue()


def text(log):
    """'Crop (x 10, y 20, …); Bin pixels (factor 2)'."""
    def val(v):
        return f'{v:g}' if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
    return '; '.join(d['name'] + (' (' + ', '.join(f'{k} {val(v)}' for k, v in d.items() if k not in ('do', 'name', 'sha256', 'shifts') and v is not None) + ')' if len(d) > 2 else '') for d in log)
