"""Shared SEM metrology used by the feature, image-comparison and design-comparison tools.

Segmentation and tracking follow the user's reference script (Gaussian smoothing, Otsu,
rotated rectangles, rotation scan + translation voting + Hungarian matching), with three
changes: edges are located at a sub-pixel iso-level contour, the instrument info bar is
excluded automatically, and every dimension carries an explicit uncertainty.
"""
import numpy as np, cv2
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist
from scipy import ndimage
from skimage import filters, measure, segmentation
from core import fail

LINE_ASPECT = 3.0      # length / width at or above this is analysed as a line
LINE_MIN_PX = 12       # minimum length for edge-roughness analysis


def settings(p):
    cfg = dict(sigma=float(p.get('sigma', 1.0)), level=float(p.get('level', 50)),
               min_area=int(float(p.get('min_area', 30))), pixel_err=float(p.get('pixel_err', 1.0)),
               bright=bool(p.get('bright', True)))
    if not (0 <= cfg['sigma'] <= 5 and 20 <= cfg['level'] <= 80 and 1 <= cfg['min_area'] <= 100000
            and 0 <= cfg['pixel_err'] <= 10):
        fail('Settings out of range: smoothing 0–5 px, edge level 20–80 %, minimum area ≥ 1 px², pixel uncertainty 0–10 px.')
    return cfg


def data_height(v):
    """First row of the instrument info bar (bright band reaching the bottom edge), or full height."""
    h = v.shape[0]
    med = np.median(v, axis=1).astype(float)
    lo, hi = np.percentile(med, [5, 95])
    if hi - lo < 40:
        return h
    bright = med > (lo + hi) / 2
    y = h - 1
    while y > 0 and not bright[y] and h - y < 0.05 * h:   # tolerate a dark border under the bar
        y -= 1
    end = y
    while y > 0 and bright[y]:
        y -= 1
    return y + 1 if 0.03 * h < end - y < 0.4 * h else h


def _drop_small(mask, size):
    lab = measure.label(mask, connectivity=2)
    keep = np.bincount(lab.ravel()) >= size
    keep[0] = False
    return keep[lab]


def segment(a, v, cfg):
    """Return data height, smoothed image, background level, feature level and label image."""
    H = data_height(v)
    img = a[:H].astype(np.float32)
    if not cfg['bright']:
        img = img.max() - img
    sm = cv2.GaussianBlur(img, (0, 0), cfg['sigma']) if cfg['sigma'] > 0 else img
    t = filters.threshold_otsu(sm)
    bg, fg = float(np.median(sm[sm <= t])), float(np.median(sm[sm > t]))
    if fg - bg <= 0:
        fail('No contrast between features and background in this image.')
    mask = _drop_small(sm > bg + cfg['level'] / 100 * (fg - bg), cfg['min_area'])
    return H, sm, bg, fg, measure.label(mask, connectivity=2)


def _edges(pts, centre, angle, length):
    """Edge statistics of a line: mean width, 3-sigma line-edge and line-width roughness (pixels)."""
    th = np.deg2rad(angle)
    u, n = np.array([np.cos(th), np.sin(th)]), np.array([-np.sin(th), np.cos(th)])
    s, t = (pts - centre) @ u, (pts - centre) @ n
    keep = np.abs(s) < 0.4 * length                      # central 80 %: line ends excluded
    sides = []
    for sel in (keep & (t > 0), keep & (t < 0)):
        if sel.sum() < 8:
            return None
        o = np.argsort(s[sel])
        sides.append((s[sel][o], t[sel][o]))
    grid = np.linspace(-0.4 * length, 0.4 * length, max(8, int(0.8 * length)))
    top, bot = (np.interp(grid, *side) for side in sides)
    ler = [3 * np.std(e - np.polyval(np.polyfit(grid, e, 1), grid)) for e in (top, bot)]
    width = top - bot
    return float(width.mean()), float(np.mean(ler)), float(3 * width.std())


def features(a, v, m, cfg):
    """Detect features and measure each one. Lengths are in nm when calibrated, otherwise pixels."""
    c = analyse(a, v, m, cfg)
    return c['H'], c['labels'], c['feats']


def analyse(a, v, m, cfg):
    """Segmentation context (smoothed image, levels, labels) together with the measured features."""
    H, sm, bg, fg, labels = segment(a, v, cfg)
    W = labels.shape[1]
    px = m['pixel'] or 1.0
    q = cfg['level'] / 100
    level = bg + q * (fg - bg)
    n = int(labels.max())
    grown = segmentation.expand_labels(labels, 3)
    # Area change for a ±10 % change in edge level: converts threshold choice into an edge shift.
    lo = np.bincount(grown[sm > bg + (q - .1) * (fg - bg)], minlength=n + 1)
    hi = np.bincount(grown[sm > bg + (q + .1) * (fg - bg)], minlength=n + 1)
    out = []
    inner = cv2.erode((labels > 0).astype(np.uint8), np.ones((5, 5), np.uint8))
    with np.errstate(invalid='ignore'):             # features thinner than the 5 px erosion have no interior: NaN, reported as None
        means = ndimage.mean(sm, labels * inner, index=np.arange(1, n + 1)) if n else []
    for r in measure.regionprops(labels):
        r0, c0, r1, c1 = r.bbox
        y0, x0, y1, x1 = max(r0 - 3, 0), max(c0 - 3, 0), min(r1 + 3, H), min(c1 + 3, W)
        crop = sm[y0:y1, x0:x1].copy()
        g = grown[y0:y1, x0:x1]
        crop[(g != r.label) & (g != 0)] = bg                       # hide neighbouring features
        cs = measure.find_contours(np.pad(crop, 1, constant_values=bg), level)
        if not cs:
            continue
        c = max(cs, key=len)
        pts = np.column_stack([c[:, 1] + x0 - 1, c[:, 0] + y0 - 1]).astype(np.float32)
        if len(pts) < 5:
            continue
        rect = cv2.minAreaRect(pts)
        (bx, by), (w, h), ang = rect
        length, width = max(w, h), min(w, h)
        if width <= 0:
            continue
        angle = (ang if w >= h else ang + 90) % 180
        mo = cv2.moments(pts)
        cx, cy = (mo['m10'] / mo['m00'], mo['m01'] / mo['m00']) if mo['m00'] else (bx, by)
        perim = float(cv2.arcLength(pts, True))
        u_thr = float(lo[r.label] - hi[r.label]) / max(perim, 1.0)
        u = float(np.hypot(cfg['pixel_err'], u_thr))
        f = dict(id=int(r.label), cx=float(cx), cy=float(cy), box=cv2.boxPoints(rect).round(2).tolist(),
                 contour=cv2.approxPolyDP(pts, .25, True)[:, 0].round(1).tolist(), pts=pts,
                 length=length * px, width_caliper=width * px, width=width * px, u=u * px, u_threshold=u_thr * px,
                 area=abs(mo['m00']) * px * px, angle=float(angle), length_px=float(length),
                 truncated=bool(r0 <= 0 or c0 <= 0 or r1 >= H or c1 >= W), kind='feature',
                 ler=None, lwr=None, pitch=None, corner_radius=None, perimeter=perim * px,
                 mean=None if np.isnan(means[r.label - 1]) else float(means[r.label - 1]))
        if abs(mo['m00']) >= .93 * w * h and width >= 10 and not f['truncated']:
            # Rectangle-like: a corner of radius r pulls the outline back by r(sqrt2 - 1) from the box corner.
            d = [float(np.sqrt(((pts - b) ** 2).sum(1)).min()) for b in cv2.boxPoints(rect)]
            f['corner_radius'] = float(np.median(d) / (np.sqrt(2) - 1) * px)
        # Lines cut at their ends by the frame (gratings filling the field) still give width, roughness and pitch; only their
        # length is a lower bound. A line cut along its side (frame inside the central 80 %) would give half a width: not a line.
        side_cut = False
        if f['truncated']:
            th = np.deg2rad(angle)
            on_frame = (pts[:, 0] <= .5) | (pts[:, 1] <= .5) | (pts[:, 0] >= W - 1.5) | (pts[:, 1] >= H - 1.5)
            s_axis = (pts[on_frame] - np.array([bx, by])) @ np.array([np.cos(th), np.sin(th)])
            side_cut = bool(np.any(np.abs(s_axis) < .4 * length))
        f['length_is_lower_bound'] = f['truncated']
        if length / width >= LINE_ASPECT and length >= LINE_MIN_PX and not side_cut:
            e = _edges(pts, np.array([bx, by]), angle, length)
            if e:
                f.update(kind='line', width=e[0] * px, ler=e[1] * px, lwr=e[2] * px)
        out.append(f)
    for i, j, d in pitches([(f['cx'], f['cy'], f['length_px'], f['width'] / px, f['angle'], f['kind'] == 'line') for f in out]):
        out[i]['pitch'], out[i]['pitch_to'] = d * px, out[j]['id']
        out[i]['u_pitch'] = float(cfg['pixel_err'] * px * np.hypot(1 / np.sqrt(out[i]['length_px']), 1 / np.sqrt(out[j]['length_px'])))
    return dict(H=H, sm=sm, bg=bg, fg=fg, labels=labels, feats=out)


def pitches(items):
    """Centre-to-centre spacing between each line and the next parallel line beside it.

    items: (x, y, length, width, angle_deg, is_line) in one consistent length unit.
    Returns (index, neighbour index, pitch) for neighbours that overlap at least half their length.
    """
    out = []
    for i, (x, y, L, Wd, ang, line) in enumerate(items):
        if not line:
            continue
        th = np.deg2rad(ang)
        u, nrm = np.array([np.cos(th), np.sin(th)]), np.array([-np.sin(th), np.cos(th)])
        best = None
        for j, (x2, y2, L2, W2, ang2, line2) in enumerate(items):
            if j == i or not line2 or min(abs(ang - ang2), 180 - abs(ang - ang2)) > 5:
                continue
            d = np.array([x2 - x, y2 - y])
            along, perp = d @ u, d @ nrm
            overlap = min(L / 2, along + L2 / 2) - max(-L / 2, along - L2 / 2)
            if perp > 0 and overlap >= .5 * min(L, L2) and perp <= 6 * max(Wd, W2) and (best is None or perp < best[1]):
                best = (j, float(perp))
        if best:
            out.append((i, *best))
    return out


def public(f, digits=2):
    """Feature record without the dense contour, rounded for transport."""
    return {k: (round(v, digits) if isinstance(v, float) else v) for k, v in f.items() if k not in ('pts', 'length_px')}


# ---------------------------------------------------------------- image-to-image registration
def _rot(deg):
    t = np.deg2rad(deg)
    return np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])


def fit_rigid(src, dst):
    cs, cd = src.mean(0), dst.mean(0)
    U, _, Vt = np.linalg.svd((src - cs).T @ (dst - cd))
    R = Vt.T @ U.T
    if np.linalg.det(R) < 0:
        Vt[-1] *= -1
        R = Vt.T @ U.T
    return R, cd - R @ cs


def register(ref_P, ref_sz, new_P, new_sz, tol, rot_range=3.0, rot_step=.25, size_tol=.5):
    """Rigid transform taking new_P onto ref_P by translation voting over a small rotation range."""
    ok = np.abs(ref_sz[:, None] - new_sz[None, :]) <= size_tol * np.maximum(ref_sz[:, None], new_sz[None, :])
    ii, jj = np.nonzero(ok)
    if len(ii) == 0:
        return None
    best = (-1, np.eye(2), np.zeros(2))
    for ang in np.arange(-rot_range, rot_range + 1e-9, rot_step):
        R = _rot(ang)
        T = ref_P[ii] - new_P[jj] @ R.T
        cnt = cKDTree(T).query_ball_point(T, tol, return_length=True)
        k = int(np.argmax(cnt))
        if cnt[k] > best[0]:
            best = (cnt[k], R, T[k])
    _, R, t = best
    for tk in (tol, .6 * tol, .4 * tol):
        D = cdist(ref_P, new_P @ R.T + t)
        r, c = linear_sum_assignment(D)
        g = D[r, c] < tk
        if g.sum() >= 2:
            R, t = fit_rigid(new_P[c[g]], ref_P[r[g]])
    X = new_P @ R.T + t
    D = cdist(ref_P, X)
    rel = np.abs(ref_sz[:, None] - new_sz[None, :]) / np.maximum(ref_sz[:, None], new_sz[None, :])
    cost = np.where((D > tol) | (rel > size_tol), 1e6, D / tol + rel)
    r, c = linear_sum_assignment(cost)
    pairs = [(int(i), int(j)) for i, j in zip(r, c) if cost[i, j] < 1e5]
    res = np.array([D[i, j] for i, j in pairs])
    return dict(R=R, t=t, pairs=pairs, rms=float(np.sqrt(np.mean(res ** 2))) if len(res) else float('nan'),
                rotation=float(np.degrees(np.arctan2(R[1, 0], R[0, 0]))))
