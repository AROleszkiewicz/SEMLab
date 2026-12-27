"""Diameters of fibres, nanowires and other long thin bright (or dark) objects.

The objects are thresholded and thinned to centre lines. Away from crossings and ends, a profile is cut across the fibre at
points along the centre line, and the diameter is the distance between its two half-height crossings. Long fibres therefore weigh more than
short ones (length-weighted distribution).
"""
from scipy import ndimage as ndi
from skimage.measure import label
from skimage.morphology import skeletonize

from core import *
from metrology import data_height


def run(a, v, m, p):
    from process import num
    dark = p.get('polarity') == 'dark'
    s = num(p, 'sigma', 1, 0, 10, 'Smoothing σ')
    min_len = num(p, 'min_length', 20, 5, 1e5, 'Shortest centre line (px)')
    H = data_height(v)
    x = v[:H].astype(np.float32)
    x = 255 - x if dark else x
    b = cv2.GaussianBlur(x, (0, 0), s) if s > 0 else x
    if p.get('threshold') is None:
        t = cv2.threshold(np.rint(b).astype(np.uint8), 0, 255, cv2.THRESH_OTSU)[0]
    else:
        t = num(p, 'threshold', 128, 0, 255, 'Threshold')
        t = 255 - t if dark else t
    fg = b > t
    fg = ndi.binary_opening(fg, iterations=1)
    dist = cv2.distanceTransform(np.pad(fg, 1).astype(np.uint8), cv2.DIST_L2, 5)[1:-1, 1:-1]
    sk = skeletonize(fg)
    nb = ndi.convolve(sk.astype(int), np.ones((3, 3), int), mode='constant') - 1
    jy, jx = np.nonzero(sk & (nb > 2))
    clear = np.ones(sk.shape, np.uint8)             # stay away from crossings: about one diameter around each branch point
    for y, xx in zip(jy, jx):
        cv2.circle(clear, (int(xx), int(y)), int(np.ceil(2.2 * dist[y, xx])) + 2, 0, -1)
    ey, ex = np.nonzero(sk & (nb == 1))
    for y, xx in zip(ey, ex):
        cv2.circle(clear, (int(xx), int(y)), int(np.ceil(dist[y, xx])) + 1, 0, -1)
    seg = label(sk & (clear > 0), connectivity=2)
    n = np.bincount(seg.ravel()); n[0] = 0
    good = np.flatnonzero(n >= min_len)
    if not len(good):
        fail('No fibre with a clear centre line was found. Check bright/dark, the threshold or the shortest length.')
    P, D, S = [], [], []
    for i, sl in enumerate(ndi.find_objects(seg), 1):
        if i not in good:
            continue
        yy, xx = np.nonzero(seg[sl] == i)
        q = np.c_[xx + sl[1].start, yy + sl[0].start].astype(float)
        for c in q[::3]:                            # local direction from the centre line within ±10 px
            near = q[np.abs(q - c).max(1) <= 10]
            if len(near) < 6:
                continue
            u = np.linalg.svd(near - near.mean(0), full_matrices=False)[2][0]
            P.append(c); D.append((-u[1], u[0])); S.append(i)
    if len(P) < 5:
        fail('Too few clear places to measure. Try a higher magnification or a shorter minimum length.')
    P, D, S = np.array(P), np.array(D), np.array(S)
    if len(P) > 20000:
        k = np.linspace(0, len(P) - 1, 20000).astype(int)
        P, D, S = P[k], D[k], S[k]
    R0 = dist[P[:, 1].astype(int), P[:, 0].astype(int)]
    half = float(np.ceil(np.percentile(R0, 98) * 1.8 + 4))
    o = np.arange(-half, half + .01, .25)
    xs, ys = P[:, :1] + o * D[:, :1], P[:, 1:] + o * D[:, 1:]
    pr = ndi.map_coordinates(x if s == 0 else cv2.GaussianBlur(x, (0, 0), min(s, .8)), [ys, xs], order=1, mode='nearest')
    d = np.full(len(P), np.nan)
    mid = len(o) // 2
    for i, q in enumerate(pr):
        r = max(R0[i], 1)
        core = np.median(q[np.abs(o) <= max(.5 * r, .5)])
        lim = np.abs(o) <= 1.8 * r + 3
        L, Rr = q[(o < 0) & lim], q[(o > 0) & lim]
        cut = []
        for side, bg in ((-1, L.min()), (1, Rr.min())):       # each side against its own background
            level = (core + np.percentile(L if side < 0 else Rr, 10)) / 2 if bg < core else np.nan
            j = mid
            while 0 < j < len(o) - 1 and q[j] >= level:
                j += side
            if not np.isfinite(level) or q[j] >= level or not lim[j]:
                break
            cut.append(abs(o[j - side]) + .25 * (q[j - side] - level) / max(q[j - side] - q[j], 1e-9))
        if len(cut) == 2 and max(cut) < 1.6 * min(cut) + 1.5:       # lopsided: neighbour or crossing in the way
            d[i] = sum(cut)
    ok = np.isfinite(d)
    inside = (xs[:, [0, -1]].min(1) >= 0) & (xs[:, [0, -1]].max(1) <= v.shape[1] - 1) & (ys[:, [0, -1]].min(1) >= 0) & (ys[:, [0, -1]].max(1) <= H - 1)
    ok &= inside
    if ok.sum() < 5:
        fail('Too few clear places to measure. Try another threshold.')
    d, S, P, D = d[ok], S[ok], P[ok], D[ok]
    px = m.get('pixel') or 1
    unit = 'nm' if m.get('pixel') else 'px'
    ids = np.unique(S)
    mean = float(d.mean())
    per = np.array([d[S == i].mean() for i in ids])
    w = np.array([(S == i).sum() for i in ids], float); w /= w.sum()
    u = float(np.sqrt((w ** 2 * (per - mean) ** 2).sum() * len(ids) / (len(ids) - 1))) if len(ids) > 1 else float(d.std(ddof=1) / np.sqrt(max(len(d) / 10, 1)))
    q10, q50, q90 = np.percentile(d, [10, 50, 90]) * px
    stats = [result('Mean diameter', mean * px, unit, u=round(u * px, 4)), result('SD of diameter', d.std(ddof=1) * px, unit), result('Median diameter', q50, unit), result('D10', q10, unit), result('D90', q90, unit),
             result('Fibre pieces', len(ids), ''), result('Places measured', len(d), ''), result('Area covered', 100 * float(fg.mean()), '%')]
    # D is normal to the centre line. Average doubled angles to ignore direction.
    theta=np.arctan2(D[:,1],D[:,0])+np.pi/2
    order=np.mean(np.exp(2j*theta))
    stats += [result('Junction clusters',label(sk & (nb>2),connectivity=2).max()),
              result('Skeleton endpoints',len(ex)),result('Axial alignment (0–1)',abs(order))]
    if abs(order)>.05:
        stats.append(result('Mean axis clockwise from X',np.degrees(np.angle(order)/2)%180,'°'))
    counts, edges = np.histogram(d * px, 'auto')
    if len(counts) > 40:
        counts, edges = np.histogram(d * px, 40)
    layer = np.zeros((*v.shape, 4), np.uint8)
    ends = np.rint(np.stack([P - D * d[:, None] / 2, P + D * d[:, None] / 2], 1)).astype(np.int32)
    for q in ends[::2]:
        cv2.line(layer, tuple(map(int, q[0])), tuple(map(int, q[1])), (230, 180, 40, 170), 1)
    layer[:H][sk & np.isin(seg, good)] = (60, 90, 255, 255)
    return result('Fibre diameter', mean * px, unit, kind='fibres', u=round(u * px, 4), stats=stats, overlay=png(layer), data_height=int(H), size_unit=unit,
                  histogram=dict(edges=[round(float(e), 4) for e in edges], counts=counts.tolist(), unit=unit),
                  method=f'{"Dark" if dark else "Bright"} fibres, smoothing σ = {s:g} px, threshold {255 - t if dark else t:.0f}; half-height width of profiles across the centre line, away from crossings and ends; weighted by length. Uncertainty = scatter between fibre pieces, without calibration or edge-definition error. Fibres lying side by side count as one; check the red centre lines.')
