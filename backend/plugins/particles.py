"""Particle / grain size analysis: threshold, optional watershed split, per-particle shape and size statistics.

Per particle (physical units when calibrated): area, ECD = 2·sqrt(A/π) (equivalent circle diameter of the
projected area), perimeter (skimage regionprops, 4-connected boundary estimate), Feret max (largest caliper over the
convex hull of the pixel corners), Feret min (narrowest caliper, rotating calipers via cv2.minAreaRect on the same
corners), aspect ratio = Feret max / Feret min, circularity = 4πA/P² (clipped to 1), solidity = A / convex area.
Size percentiles (D10/D50/D90) are number-weighted on ECD. The instrument info bar is excluded throughout.
"""
from core import *
from scipy import ndimage as ndi
from skimage.feature import peak_local_max
from skimage.measure import label, regionprops
from skimage.segmentation import watershed
from metrology import data_height

FILL = (219, 120, 30, 120)     # BGRA: blue, semi-transparent
EDGE = (150, 150, 150, 255)    # grey outline for edge-excluded particles


def _params(p):
    pol = p.get('polarity', 'bright') or 'bright'
    if pol not in ('bright', 'dark'):
        fail("Polarity must be 'bright' or 'dark'.")
    thr = p.get('threshold', 'otsu')
    if thr in (None, '', 'otsu'):
        thr = None
    else:
        try:
            thr = float(thr)
        except (TypeError, ValueError):
            fail("Threshold must be 'otsu' or a number 0–255.")
        if not 0 <= thr <= 255:
            fail('Threshold must be 0–255 (display grey levels).')
    try:
        min_area = float(p.get('min_area_px', 20) if p.get('min_area_px') is not None else 20)
        sigma = float(p.get('smooth', 1) if p.get('smooth') is not None else 1)
    except (TypeError, ValueError):
        fail('Minimum area and smoothing must be numbers.')
    if min_area < 1 or not np.isfinite(min_area):
        min_area = 1
    if not 0 <= sigma <= 20:
        fail('Smoothing sigma must be 0–20 px.')
    edge = p.get('exclude_edge', True)
    return pol, thr, min_area, sigma, edge not in (False, 'false', 0, '0'), p.get('split', False) not in (False, None, 'false', 0, '0')


def _split(fg, lab):
    """Watershed on the distance transform; markers are distance peaks at least ~half a typical radius apart."""
    areas = np.bincount(lab.ravel())[1:]
    if not len(areas):
        return lab
    r = np.sqrt(np.median(areas) / np.pi)
    dist = ndi.distance_transform_edt(fg)
    md = max(3, int(round(0.5 * r)))
    pk = peak_local_max(dist, min_distance=md, threshold_abs=max(2.0, 0.3 * r), labels=lab, exclude_border=False)
    markers = np.zeros(lab.shape, np.int32)
    markers[tuple(pk.T)] = np.arange(1, len(pk) + 1)
    # objects without a peak (thin or tiny) keep their own label
    missing = np.setdiff1d(np.unique(lab[fg]), np.unique(lab[markers > 0]))
    if len(missing):
        sel = np.isin(lab, missing)
        markers[sel] = lab[sel] + len(pk)
    return watershed(-dist, markers, mask=fg)


def _feret(region):
    """Feret max/min (px) from the convex hull of the region's pixel corners."""
    ys, xs = np.nonzero(region.image)
    y0, x0 = region.bbox[:2]
    pts = np.concatenate([np.c_[xs + dx, ys + dy] for dx in (-.5, .5) for dy in (-.5, .5)]) + (x0, y0)
    pts = pts.astype(np.float32)
    hull = cv2.convexHull(pts).reshape(-1, 2).astype(float)
    d = hull[:, None, :] - hull[None, :, :]
    fmax = float(np.sqrt((d ** 2).sum(-1).max()))
    fmin = float(min(cv2.minAreaRect(hull.astype(np.float32))[1]))
    return fmax, fmin


def _contour(region):
    y0, x0 = region.bbox[:2]
    c, _ = cv2.findContours(np.pad(region.image, 1).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    c = max(c, key=len)
    c = cv2.approxPolyDP(c, 0.7, True).reshape(-1, 2) + (x0 - 1, y0 - 1)
    return c.tolist()


def run(a, v, m, p):
    pol, thr, min_area, sigma, exclude_edge, split = _params(p)
    H = len(v) if m.get('vendor') == 'SEMLab (derived)' else data_height(v)
    W = v.shape[1]
    img = v[:H].astype(np.float32)
    if pol == 'dark':
        img = 255 - img
    if sigma > 0:
        img = cv2.GaussianBlur(img, (0, 0), sigma)
    img8 = np.clip(np.rint(img), 0, 255).astype(np.uint8)
    if thr is None:
        t, _ = cv2.threshold(img8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        t_text = f'Otsu ({t:.0f} display grey levels)'
    else:
        t = 255 - thr if pol == 'dark' else thr
        t_text = f'fixed {thr:g} display grey levels'
    fg = img8 > t
    fg = ndi.binary_fill_holes(fg)
    lab = label(fg, connectivity=2)
    if split:
        lab = _split(fg, lab)

    px = m.get('pixel')
    s = px or 1.0
    unit, unit2 = ('nm', 'nm²') if px else ('px', 'px²')
    parts, edge_regions = [], []
    for rg in regionprops(lab):
        if rg.area < min_area:
            continue
        r0, c0, r1, c1 = rg.bbox
        touches = r0 == 0 or c0 == 0 or c1 == W or r1 == H
        if touches and exclude_edge:
            edge_regions.append(rg)
            continue
        fmax, fmin = _feret(rg)
        A = float(rg.area)
        P = float(rg.perimeter) or 1.0
        cy, cx = rg.centroid
        parts.append(dict(id=len(parts) + 1, area=round(A * s * s, 3), ecd=round(2 * np.sqrt(A / np.pi) * s, 3),
                          perimeter=round(P * s, 3), feret_max=round(fmax * s, 3), feret_min=round(fmin * s, 3),
                          aspect_ratio=round(fmax / fmin, 4) if fmin > 0 else None,
                          circularity=round(min(1.0, 4 * np.pi * A / P ** 2), 4), solidity=round(float(rg.solidity), 4),
                          x=round(float(cx), 2), y=round(float(cy), 2), bbox=[int(c0), int(r0), int(c1 - c0), int(r1 - r0)],
                          edge=bool(touches), contour=_contour(rg)))

    # overlay
    layer = np.zeros((*v.shape, 4), np.uint8)
    for q in parts:
        cv2.fillPoly(layer, [np.array(q['contour'], np.int32)], FILL)
    for rg in edge_regions:
        cv2.polylines(layer, [np.array(_contour(rg), np.int32)], True, EDGE, 1)

    ecd = np.array([q['ecd'] for q in parts])
    n = len(parts)
    area_px = H * W
    kept_px = sum(q['area'] for q in parts) / (s * s) + sum(rg.area for rg in edge_regions)
    stats = [result('Count', n, 'particles'),
             result('Area fraction', 100 * kept_px / area_px, '%')]
    if px:
        stats.append(result('Number density', n / (area_px * (px / 1000) ** 2), 'µm⁻²'))
    if n:
        d10, d50, d90 = np.percentile(ecd, [10, 50, 90])
        stats += [result('Mean ECD', ecd.mean(), unit), result('Median ECD', np.median(ecd), unit),
                  result('SD ECD', ecd.std(ddof=1) if n > 1 else 0, unit),
                  result('D10 (ECD)', d10, unit), result('D50 (ECD)', d50, unit), result('D90 (ECD)', d90, unit),
                  result('Mean circularity', np.mean([q['circularity'] for q in parts]), ''),
                  result('Mean aspect ratio', np.mean([q['aspect_ratio'] or 1 for q in parts]), '')]
        edges = np.histogram_bin_edges(ecd, 'auto')
        if len(edges) > 41:
            edges = np.histogram_bin_edges(ecd, 40)
        counts, edges = np.histogram(ecd, edges)
        hist = dict(edges=[round(float(e), 4) for e in edges], counts=counts.tolist(), unit=unit)
    else:
        hist = dict(edges=[], counts=[], unit=unit)
    stats.append(result('Threshold', t if pol == 'bright' else 255 - t, 'display DN'))

    bar = f' Instrument info bar below row {H} excluded.' if H < v.shape[0] else ''
    method = (f'{pol.capitalize()} particles; Gaussian smoothing σ = {sigma:g} px; threshold {t_text} on the display view; holes filled; '
              f'8-connected; minimum area {min_area:g} px². '
              + ('Particles touching the frame or info bar are excluded (outlined grey); count, size statistics and number density cover interior particles only (density is biased low for large particles); area fraction includes edge particles. '
                 if exclude_edge else 'Particles touching the frame are included (truncated sizes). ')
              + ('Touching particles split by watershed on distance-transform peaks. ' if split else 'Touching particles are not split. ')
              + 'ECD assumes the projected area (2D section/silhouette), not 3D size; D-values are number-weighted.' + bar)
    return result('Particles', n, 'particles', kind='particles', particles=parts, stats=stats, histogram=hist, size_unit=unit,
                  area_unit=unit2, data_height=H, overlay=png(layer), method=method)
