"""Multi-point counter (ImageJ Cell Counter): click objects, up to 8 named categories.

Counts per category, total, number density over the image area (info bar rows excluded) and the mean
nearest-neighbour distance between all marks (same category or not). No image data are used.
"""
from scipy.spatial import cKDTree

from core import *
from metrology import data_height

MAX_CATS = 8


def run(a, v, m, p):
    pts = np.asarray(p.get('points') or [], float).reshape(-1, 2)
    hi = np.array([a.shape[1] - 1, a.shape[0] - 1])
    if not len(pts) or not np.isfinite(pts).all() or np.any(pts < 0) or np.any(pts > hi):
        fail('Click inside the image to place counter marks.')
    cats = p.get('categories')
    cats = np.zeros(len(pts), int) if cats is None else np.asarray(cats)
    if cats.shape != (len(pts),) or not np.issubdtype(cats.dtype, np.integer) or cats.min() < 0 or cats.max() >= MAX_CATS:
        fail(f'Give one category (0–{MAX_CATS - 1}) per mark.')
    names = list(p.get('names') or [])
    names = [str(x)[:40] for x in names[:MAX_CATS]]
    names += [f'Type {i + 1}' for i in range(len(names), MAX_CATS)]
    H = data_height(v)
    if np.any(pts[:, 1] >= H):
        fail('Some marks are in the instrument info bar; place marks on the image area only.')
    px = m.get('pixel')
    s = px or 1.0
    area = H * a.shape[1] * s * s
    if px:
        dens, du, aunit = len(pts) / (area / 1e6), 'µm⁻²', 'nm²'
    else:
        dens, du, aunit = len(pts) / area, 'px⁻²', 'px²'
    nn = None
    if len(pts) > 1:
        d, _ = cKDTree(pts).query(pts, k=2)
        nn = round(float(d[:, 1].mean()) * s, 4)
    used = sorted(set(cats.tolist()))
    counts = [dict(category=c, name=str(names[c])[:40], count=int((cats == c).sum())) for c in used]
    return result('Count', len(pts), 'counts', kind='counter', counts=counts, density=round(dens, 6), density_unit=du,
                  area=round(area, 4), area_unit=aunit, nn_mean=nn, nn_unit='nm' if px else 'px', points=pts.tolist(),
                  categories=cats.tolist(), names=names,
                  method=f'Manual marks; density = count / image area (rows 0–{H - 1}, info bar excluded); '
                         'mean nearest-neighbour distance over all marks.')
