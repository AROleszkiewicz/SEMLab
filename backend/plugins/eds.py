"""EDS element-map overlays on an SEM image (maps loaded by the server from `maps`, as `_maps`).

Assumption: each map covers the same scan field as the SEM image's data area (above the info bar) and is
resampled to it (bilinear); a map of exactly the SEM frame size is cropped at the SEM info bar first. Each map is normalised to
its 99.5th percentile (0–1). Overlay: maps added in their colours, scaled by opacity; alpha = strongest
contribution. Area fraction: share of data-area pixels with normalised intensity ≥ threshold (default 0.5).
With `roi` (polygon points) fractions are also given inside it; with `particles` (contours in SEM pixels, e.g. from
the Particles tool) each particle gets the mean normalised intensity per element and its dominant element.
Counts are not quantified: these are relative intensities, not concentrations.
"""
import re

from core import *
from metrology import data_height

DEFAULT = ['#ff4040', '#40d040', '#4080ff', '#ffd000', '#ff40ff', '#00e0e0', '#ff9020', '#b080ff']


def _hex(c, i):
    c = c or DEFAULT[i % len(DEFAULT)]
    if not isinstance(c, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', c):
        fail('Colours must be given as #rrggbb.')
    return np.array([int(c[5:7], 16), int(c[3:5], 16), int(c[1:3], 16)], float)    # BGR


def _num(x, d, lo, hi, msg):
    try:
        x = float(d if x is None else x)
    except (TypeError, ValueError):
        fail(msg)
    if not lo <= x <= hi:
        fail(msg)
    return x


def _poly_mask(shape, pts):
    m = np.zeros(shape, np.uint8)
    q = np.asarray(pts, float)
    if q.ndim != 2 or q.shape[1] != 2 or len(q) < 3 or not np.isfinite(q).all():
        fail('A region needs at least three valid points.')
    cv2.fillPoly(m, [np.rint(q).astype(np.int32)], 1)
    return m.astype(bool)


def run(a, v, m, p):
    spec = p.get('maps')
    have = dict(p.get('_maps') or [])
    if not isinstance(spec, list) or not spec:
        fail('Choose at least one element map.')
    if len(spec) > 8:
        fail('Up to 8 element maps at a time.')
    H, W = data_height(v), v.shape[1]
    acc = np.zeros((H, W, 3))
    alpha = np.zeros((H, W))
    roi = _poly_mask((H, W), p['roi']) if p.get('roi') else None
    parts = p.get('particles') or []
    if not isinstance(parts, list) or len(parts) > 5000:
        fail('Too many particles (max 5000).')
    pmasks = []
    for q in parts:
        if isinstance(q, dict) and q.get('contour'):
            pmasks.append((q.get('id'), _poly_mask((H, W), q['contour'])))
    els, norms = [], []
    for i, s in enumerate(spec):
        if not isinstance(s, dict) or s.get('name') not in have:
            fail('Element map not found in this workspace: ' + str(s.get('name') if isinstance(s, dict) else s))
        mp = np.asarray(have[s['name']], float)
        if mp.ndim != 2 or min(mp.shape) < 2:
            fail(f"{s['name']} is not a 2D map.")
        if mp.shape == v.shape and H < v.shape[0]:
            mp = mp[:H]                  # a map saved with the same frame as the SEM image: drop its info-bar rows
        col = _hex(s.get('color'), i)
        thr = _num(s.get('threshold'), .5, 0, 1, 'Thresholds must be 0–1 (fraction of the map maximum).')
        op = _num(s.get('opacity'), .8, 0, 1, 'Opacity must be 0–1.')
        top = np.percentile(mp, 99.5)
        n = np.clip(mp / top, 0, 1) if top > 0 else np.zeros_like(mp)
        n = cv2.resize(n.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR).astype(float)
        acc += n[..., None] * col * op
        alpha = np.maximum(alpha, n * op)
        el = str(s.get('element') or s['name'])[:20]
        on = n >= thr
        rec = dict(element=el, name=s['name'], color='#%02x%02x%02x' % tuple(int(x) for x in col[::-1]), threshold=thr,
                   area_fraction=round(100 * float(on.mean()), 3), mean=round(float(n.mean()), 4),
                   map_size=[int(mp.shape[1]), int(mp.shape[0])], scale=round(W / mp.shape[1], 4))
        els.append(rec)
        norms.append((el, n, on))
    over = np.zeros((*v.shape, 4), np.uint8)
    over[:H, :, :3] = np.clip(acc / np.maximum(alpha, 1e-6)[..., None], 0, 255)
    over[:H, :, 3] = np.clip(alpha * 255, 0, 255)
    out = dict(elements=els)
    if roi is not None:
        k = roi.sum()
        out['roi'] = [dict(element=el, fraction=round(100 * float(on[roi].mean()), 3) if k else 0.0,
                           mean=round(float(n[roi].mean()), 4) if k else 0.0) for el, n, on in norms]
        out['roi_points'] = p['roi']
    if pmasks:
        rows = []
        for pid, pm in pmasks:
            if not pm.any():
                continue
            means = {el: round(float(n[pm].mean()), 4) for el, n, _ in norms}
            rows.append(dict(id=pid, means=means, dominant=max(means, key=means.get)))
        out['particles'] = rows
    return result('EDS overlay', len(els), 'maps', kind='eds', overlay=png(over), data_height=int(H), **out,
                  method='Each map normalised to its 99.5th percentile and resampled (bilinear) to the SEM data area, '
                         'assuming it covers the same scan field; area fraction = pixels ≥ threshold. Relative intensities, '
                         'not concentrations (no ZAF quantification).')
