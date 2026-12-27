"""Files that are not yet a single grayscale plane: multi-frame TIFF stacks, colour TIFFs, PNG and JPEG pictures.

They are stored unchanged like every original. `frames()` reads them and `project()` reduces them to one grayscale plane,
which the workspace then saves as a new TIFF (see process.py). Thumbnails and other pages whose shape differs from the
first page (some instruments embed a preview) are not frames and are ignored.
"""
import cv2
import numpy as np

MAX_PIXELS = 400_000_000        # all frames together, after decoding
PLANE = 4096 * 4096             # samples in one analysed plane: a full frame of a 4k camera
SIDE = 10_000                   # longest side of an analysed plane
OPS = dict(mean='mean', median='median', max='maximum', min='minimum', sd='standard deviation', frame='single frame')
CHANNELS = ('luma', 'mean', 'r', 'g', 'b', 'max')


def pages(t):
    """Full-size pages of an open TiffFile: those with the first page's shape."""
    p0 = t.pages[0]
    return [p for p in t.pages if p.shape == p0.shape and p.dtype == p0.dtype]


def kind(t):
    """'image' (one grayscale plane), 'stack' (several frames) or 'colour' (one plane with 3 or 4 channels)."""
    if len(pages(t)) > 1:
        return 'stack'
    p = t.pages[0]
    if len(p.shape) == 2:
        return 'image'
    if len(p.shape) == 3 and int(p.samplesperpixel) in (2, 3, 4):
        return 'colour'
    return 'stack'                       # volumetric page (z, y, x)


def channels_last(page, a):
    """RGB(A) as (y, x, c), whatever the planar configuration; alpha dropped."""
    n = int(page.samplesperpixel)
    if a.ndim == 3 and a.shape[-1] != n and a.shape[0] == n:
        a = np.moveaxis(a, 0, -1)
    return a[..., :3] if a.shape[-1] == 4 else a[..., :1] if a.shape[-1] == 2 else a


def equal_channels(a):
    """The single plane of an RGB image whose channels are identical (a grey picture saved as RGB), else None."""
    return a[..., 0] if all(np.array_equal(a[..., 0], a[..., i]) for i in range(1, a.shape[-1])) else None


def gray(a, channel='luma'):
    """Grayscale from (…, y, x, c) in R, G, B order. Integer types are rounded back to the input type."""
    if channel not in CHANNELS:
        raise ValueError('Channel must be one of: ' + ', '.join(CHANNELS) + '.')
    if a.shape[-1] == 1:
        return a[..., 0]
    if channel in 'rgb':
        return a[..., 'rgb'.index(channel)]
    if channel == 'max':
        return a.max(-1)
    w = [.299, .587, .114] if channel == 'luma' else [1 / 3] * 3
    g = a.astype(np.float64) @ np.array(w)
    return np.rint(g).astype(a.dtype) if a.dtype.kind in 'ui' else g.astype(np.float32)


def frames(data, name, channel='luma', only=None):
    """All frames as an array (n, y, x), or just frame `only` as (1, y, x)."""
    if not name.lower().endswith(('.tif', '.tiff')):
        a = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
        if a is None:
            raise ValueError('Could not read the picture.')
        if a.ndim == 3:
            a = a[..., [2, 1, 0]] if a.shape[-1] >= 3 else a[..., :1]
            e = equal_channels(a)
            a = gray(a, channel) if e is None else e
        return a[None]
    import io
    import tifffile
    with tifffile.TiffFile(io.BytesIO(data)) as t:
        ps = pages(t)
        if sum(int(np.prod(p.shape)) for p in ps) > MAX_PIXELS:
            raise ValueError('The stack is too large (400 megapixels in total at most).')
        volume = len(ps) == 1 and kind(t) == 'stack'
        if only is not None and not volume:
            if not 0 <= only < len(ps):
                raise ValueError(f'Frame must be 1 to {len(ps)}.')
            ps = [ps[only]]
        out = []
        for p in ps:
            a = p.asarray()
            if a.ndim == 3 and not volume:
                a = channels_last(p, a)
                e = equal_channels(a)
                a = gray(a, channel) if e is None else e
            if p.photometric.name == 'PALETTE' and p.colormap is not None:
                c = p.colormap
                if np.array_equal(c[0], c[1]) and np.array_equal(c[0], c[2]):
                    a = a if np.array_equal(c[0], np.arange(len(c[0])) * 257) else c[0][a]
                else:
                    e = gray(np.moveaxis(c, 0, -1)[a], channel)
                    a = e
            if p.photometric.name == 'MINISWHITE' and a.dtype.kind == 'u':
                a = np.iinfo(a.dtype).max - a
            out.append(a)
    st = out[0] if volume else np.stack(out)
    if only is not None and volume:
        if not 0 <= only < len(st):
            raise ValueError(f'Frame must be 1 to {len(st)}.')
        st = st[only:only + 1]
    if st.ndim != 3 or st.dtype.kind not in 'buif' or not np.isfinite(st).all():
        raise ValueError('Unsupported or nonfinite pixels.')
    if st.dtype.kind == 'b':
        st = st.astype(np.uint8) * 255
    return st


def count(t):
    ps = pages(t)
    return int(t.pages[0].shape[0]) if len(ps) == 1 and kind(t) == 'stack' else len(ps)


def register(st):
    """Drift of every frame relative to the first, [(dx, dy, response)]. Each frame is matched to the running mean of the
    frames aligned so far, which is less noisy than the first frame alone."""
    from registration import align, register as reg
    acc, out = st[0].astype(float), [(0., 0., 1.)]
    for i in range(1, len(st)):
        r = reg(acc / i, st[i])
        out.append((r['dx'], r['dy'], r['response']))
        acc = acc + align(st[i], r['dx'], r['dy'])
    return out


def project(st, op='mean', frame=0, first=None, last=None, aligned=False):
    """One plane from a stack, and a dict describing it. Aligned results are cropped to the area seen in every frame."""
    if op not in OPS:
        raise ValueError('Operation must be one of: ' + ', '.join(OPS) + '.')
    n = len(st)
    if op == 'frame':
        if not 0 <= int(frame) < n:
            raise ValueError(f'Frame must be 1 to {n}.')
        return st[int(frame)], dict(op='frame', frame=int(frame) + 1, frames=n)
    a, b = int(first or 1), int(last or n)
    if not 1 <= a <= b <= n:
        raise ValueError(f'Frame range must lie within 1 to {n}.')
    s = st[a - 1:b]
    d = dict(op=op, first=a, last=b, frames=n)
    if aligned and len(s) > 1:
        from registration import align
        sh = register(s)
        H, W = s.shape[1:]
        dx, dy = np.array([q[0] for q in sh]), np.array([q[1] for q in sh])
        # Row y of the reference grid is read from y + dy in the moving frame: keep only rows/columns inside every frame.
        y0, y1 = int(np.ceil(max(0, -dy.min()))), int(np.floor(H - 1 - max(0, dy.max()))) + 1
        x0, x1 = int(np.ceil(max(0, -dx.min()))), int(np.floor(W - 1 - max(0, dx.max()))) + 1
        if y1 - y0 < 16 or x1 - x0 < 16:
            raise ValueError('The frames drift too far apart to share a common area.')
        s = np.stack([align(f, x, y) for f, (x, y, _) in zip(s, sh)])[:, y0:y1, x0:x1]
        d.update(aligned=True, shifts=[[round(x, 3), round(y, 3), round(r, 3)] for x, y, r in sh], crop=[x0, y0, x1 - x0, y1 - y0])
    s = s.astype(np.float32)
    f = dict(mean=lambda: s.mean(0), median=lambda: np.median(s, 0), max=lambda: s.max(0), min=lambda: s.min(0),
             sd=lambda: s.std(0, ddof=1) if len(s) > 1 else np.zeros(s.shape[1:]))[op]
    return f().astype(np.float32), d
