"""Polygon region of interest: area, perimeter, centroid and native-intensity statistics.

Geometry is exact for the polygon as drawn (vertices in pixel-centre coordinates): area and centroid
from the shoelace formula, perimeter from the vertex-to-vertex lengths. Intensity statistics use the
rasterised mask (cv2.fillPoly, sub-pixel vertex precision), which includes every pixel whose centre lies
inside or on the outline, so `pixels` is usually a little larger than the shoelace area in px².
"""
from core import *
from metrology import data_height

MAX_POINTS = 500


def _polygon(p, a):
    try:
        pts = np.asarray(p.get('points', []), float)
    except (TypeError, ValueError):
        fail('Select 3–500 polygon vertices inside the image.')
    if pts.ndim != 2 or pts.shape[1:] != (2,) or not 3 <= len(pts) <= MAX_POINTS:
        fail('Select 3–500 polygon vertices inside the image.')
    if not np.isfinite(pts).all() or np.any(pts < 0) or np.any(pts > np.array([a.shape[1] - 1, a.shape[0] - 1])):
        fail('Polygon vertices must lie inside the image.')
    if len(pts) > 3 and np.allclose(pts[0], pts[-1]):   # a closed ring repeats the first vertex
        pts = pts[:-1]
    return pts


def _crosses(pts):
    """True when two non-adjacent edges of the closed polygon intersect (bow tie, figure eight)."""
    n = len(pts)
    A, B = pts, np.roll(pts, -1, 0)
    i, j = np.triu_indices(n, 2)
    keep = ~((i == 0) & (j == n - 1))          # first and last edges share a vertex
    i, j = i[keep], j[keep]

    def orient(p, q, r):
        return np.sign((q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (q[:, 1] - p[:, 1]) * (r[:, 0] - p[:, 0]))
    p1, p2, p3, p4 = A[i], B[i], A[j], B[j]
    d1, d2, d3, d4 = orient(p3, p4, p1), orient(p3, p4, p2), orient(p1, p2, p3), orient(p1, p2, p4)
    return bool(np.any((d1 * d2 < 0) & (d3 * d4 < 0)))


def run(a, v, m, p):
    pts = _polygon(p, a)
    x, y = pts[:, 0], pts[:, 1]
    xn, yn = np.roll(x, -1), np.roll(y, -1)
    cross = x * yn - xn * y
    signed = cross.sum() / 2
    area = abs(signed)
    if area < 1e-6:
        fail('The polygon has no area. Select at least three vertices that are not on one line.')
    if _crosses(pts):
        fail('The polygon outline crosses itself. Draw a simple (non-self-intersecting) outline.')
    cx, cy = ((x + xn) * cross).sum() / (6 * signed), ((y + yn) * cross).sum() / (6 * signed)
    perim = float(np.hypot(xn - x, yn - y).sum())
    mask = np.zeros(a.shape[:2], np.uint8)
    shift = 8
    cv2.fillPoly(mask, [np.round(pts * (1 << shift)).astype(np.int32)], 1, lineType=cv2.LINE_8, shift=shift)
    sel = a[mask.astype(bool)]
    if sel.size == 0:
        fail('The polygon contains no pixel centres. Draw a larger region.')
    vals = sel.astype(float)
    px = m['pixel']
    s = px or 1
    unit = 'nm' if px else 'px'
    H = data_height(v)
    note = ' The region enters the instrument info bar; those pixels are not image data.' if H < a.shape[0] and y.max() >= H else ''
    return result('Region of interest', area * s * s, unit + '²', kind='roi', points=pts.tolist(),
                  area_px=float(area), area_um2=float(area * s * s / 1e6) if px else None,
                  perimeter=round(perim * s, 4), perimeter_unit=unit, perimeter_px=perim,
                  centroid=[float(cx), float(cy)], pixels=int(sel.size),
                  mean=float(vals.mean()), sd=float(vals.std(ddof=1)) if sel.size > 1 else 0.0,
                  min=float(vals.min()), max=float(vals.max()), vertices=len(pts),
                  method='Area and centroid: shoelace formula on the vertices (pixel-centre coordinates); perimeter: sum of edge lengths. '
                         f'Intensity: native values of the {sel.size} pixels whose centres fall inside or on the outline (SD with n-1).{note}')
