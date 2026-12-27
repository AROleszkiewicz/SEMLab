"""Drift registration of one image onto another (translation only), for image series and before/after pairs.

1. Coarse shift: the better (higher correlation of the overlap) of phase correlation and plain cross-correlation, both under a Hann window.
2. Refinement: maximum of the enhanced correlation coefficient (Evangelidis and Psarakis 2008, OpenCV), which removes the
   pull towards zero that windowing causes and stays accurate in noisy or smooth images.
The result (dx, dy) moves the reference onto the moving image. `response` (0-1) is the phase-correlation peak, a
confidence. Rotation and scale are not estimated: images must share magnification and scan rotation.
"""
import cv2
import numpy as np


def _overlap(a, b, dx, dy):
    """The parts of a and b that show the same scene for an integer shift."""
    h, w = a.shape
    dx, dy = int(round(dx)), int(round(dy))
    if abs(dx) > w - 16 or abs(dy) > h - 16:
        return None
    return (a[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)], b[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)])


def _ncc(a, b, dx, dy):
    o = _overlap(a, b, dx, dy)
    if o is None or o[0].size < .1 * a.size:
        return -1.
    x, y = (q - q.mean() for q in o)
    return float((x * y).sum() / max(np.sqrt((x * x).sum() * (y * y).sum()), 1e-12))


def register(ref, mov):
    h = min(ref.shape[0], mov.shape[0])
    w = min(ref.shape[1], mov.shape[1])
    a = np.asarray(ref[:h, :w], np.float64)
    b = np.asarray(mov[:h, :w], np.float64)
    a, b = a - a.mean(), b - b.mean()
    win = cv2.createHanningWindow((w, h), cv2.CV_64F)
    (dx, dy), resp = cv2.phaseCorrelate(a, b, win)
    cc = np.fft.irfft2(np.conj(np.fft.rfft2(a * win)) * np.fft.rfft2(b * win), s=(h, w))
    j, i = np.unravel_index(np.argmax(cc), cc.shape)
    cand = [(dx, dy), (float(i - w if i > w / 2 else i), float(j - h if j > h / 2 else j))]
    sa, sb = (cv2.GaussianBlur(q, (0, 0), 1) for q in (a, b))
    s0, (x, y) = max(((_ncc(sa, sb, *c), c) for c in cand), key=lambda q: q[0])
    ix, iy = int(round(x)), int(round(y))
    o = _overlap(a, b, ix, iy)
    if s0 > .05 and o is not None and min(o[0].shape) >= 32:
        k = min(1., 1024 / max(o[0].shape))           # large images: refine on a reduced copy (error stays well below a pixel)
        p, q = (cv2.resize(v, None, fx=k, fy=k, interpolation=cv2.INTER_AREA).astype(np.float32) if k < 1 else v.astype(np.float32) for v in o)
        M = np.float32([[1, 0, (x - ix) * k], [0, 1, (y - iy) * k]])
        try:
            _, M = cv2.findTransformECC(p, q, M, cv2.MOTION_TRANSLATION, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-6), None, 5)
            fx, fy = float(M[0, 2]) / k, float(M[1, 2]) / k
            if max(abs(fx), abs(fy)) < 12 and _ncc(sa, sb, ix + fx, iy + fy) >= s0 - .02:
                x, y = ix + fx, iy + fy
        except cv2.error:
            pass                                      # no convergence: keep the coarse shift
    return dict(dx=float(x), dy=float(y), response=float(resp))


def align(mov, dx, dy):
    """Shift the moving image back onto the reference grid (bilinear, borders replicated)."""
    M = np.float32([[1, 0, -dx], [0, 1, -dy]])
    return cv2.warpAffine(np.asarray(mov, np.float32), M, (mov.shape[1], mov.shape[0]), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE).astype(float)
