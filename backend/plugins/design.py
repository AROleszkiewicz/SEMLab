"""Design comparison: rasterise DXF polygons at the image pixel size, register, map edge deviations."""
from core import *
import metrology as M
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
from scipy.optimize import minimize

SS = 4  # supersampling of the design raster used for the signed distance field


def _fill(polys, A, t, shape, scale=1.0, offset=0.0, smooth=True):
    canvas = np.zeros(shape, np.uint8)
    for q in polys:
        pts = ((q @ A.T + t) * scale + offset) * 16
        cv2.fillPoly(canvas, [np.round(np.clip(pts, -2e8, 2e8)).astype(np.int32)], 255, cv2.LINE_AA if smooth else cv2.LINE_8, 4)
    return canvas


def _auto(S, feats, polys, s):
    """Global search over 8 orientations by normalised cross-correlation, then local refinement."""
    H, W = S.shape
    f = max(1, min(H, W) // 180)
    tpl = cv2.resize(S.astype(np.float32), (W // f, H // f), interpolation=cv2.INTER_AREA)
    allp = np.concatenate(polys)
    cands = []
    for k in range(4):
        for mirror in (False, True):
            A = s * M._rot(90 * k) @ np.diag([-1.0 if mirror else 1.0, -1.0])
            lo, hi = (allp @ A.T).min(0), (allp @ A.T).max(0)
            pad = np.array([tpl.shape[1], tpl.shape[0]]) // 2
            size = np.ceil((hi - lo) / f).astype(int) + 2 * pad + 2
            if size.max() > 7000:
                return _sparse(S, feats, polys, s)
            if size[0] < tpl.shape[1] or size[1] < tpl.shape[0]:
                size = np.maximum(size, [tpl.shape[1] + 2, tpl.shape[0] + 2])
            canvas = _fill(polys, A, -lo, (size[1], size[0]), 1 / f, pad).astype(np.float32) / 255
            res = np.clip(np.nan_to_num(cv2.matchTemplate(canvas, tpl, cv2.TM_CCOEFF_NORMED), nan=0, posinf=0, neginf=0), -1, 1)
            cover = cv2.boxFilter(canvas, -1, (tpl.shape[1], tpl.shape[0]), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
            res[cover[:res.shape[0], :res.shape[1]] < .3 * tpl.mean()] = -1   # windows with almost no design are not candidates
            for _ in range(2):                                     # best and runner-up location
                _, score, _, loc = cv2.minMaxLoc(res)
                cands.append((float(score), A, -lo + f * (pad - np.array(loc, float)), k, mirror))
                r = max(6, tpl.shape[0] // 6)
                res[max(loc[1] - r, 0):loc[1] + r + 1, max(loc[0] - r, 0):loc[0] + r + 1] = -1
    cands.sort(key=lambda c: -c[0])
    Sf, r, tried = S.astype(np.float32), 2 * f + 3, []
    for _, A, t, k, mirror in cands[:4]:                           # re-score the best sites at full resolution
        D = cv2.copyMakeBorder(_fill(polys, A, t, (H, W)), r, r, r, r, cv2.BORDER_CONSTANT).astype(np.float32)
        loc = cv2.minMaxLoc(cv2.matchTemplate(D, Sf, cv2.TM_CCOEFF_NORMED))[3]
        A, t, n, rms, ratio = _refine(feats, polys, A, t + r - np.array(loc, float), (W, H))
        score = float(cv2.matchTemplate(_fill(polys, A, t, (H, W)).astype(np.float32), Sf, cv2.TM_CCOEFF_NORMED)[0, 0])
        tried.append((score, A, t, dict(quarter_turns=k, mirrored=mirror, inliers=n, rms_px=rms, scale_ratio=ratio)))
    tried.sort(key=lambda c: -c[0])
    return _best(tried, S, feats)


def _best(tried, S, feats):
    tried.sort(key=lambda c: -c[0])
    score, A, t, info = tried[0]
    return A, t, dict(score=score, runner_up=tried[1][0] if len(tried) > 1 else 0.0, **info)


def _sparse(S, feats, polys, s):
    """High magnification: the drawing is far larger than the view, so candidate sites come from
    design shapes whose size matches a detected feature; each is scored by correlation in the view."""
    H, W = S.shape
    f = max(1, W // 256)
    small = cv2.resize(S.astype(np.float32), (W // f, H // f), interpolation=cv2.INTER_AREA)
    use = sorted([x for x in feats if not x['truncated']], key=lambda x: -x['area'])[:10]
    if not use:
        fail('No complete feature is in view, so this image cannot be located in the drawing automatically.')
    px = use[0]['length'] / use[0]['length_px']
    dc0 = np.array([_centroid(q) for q in polys])
    dims = np.array([sorted(cv2.minAreaRect(q.astype(np.float32))[1], reverse=True) for q in polys]) * s
    rad = np.array([np.sqrt(((q - c) ** 2).sum(1)).max() for q, c in zip(polys, dc0)]) * s
    cands, seen = [], set()
    for k in range(4):
        for mirror in (False, True):
            A = s * M._rot(90 * k) @ np.diag([-1.0 if mirror else 1.0, -1.0])
            for x in use:
                fd = np.array([x['length_px'], x['width_caliper'] / px])
                for qi in np.nonzero((np.abs(dims - fd) / fd < .2).all(1))[0]:
                    t = np.array([x['cx'], x['cy']]) - A @ dc0[qi]
                    key = (k, mirror, *np.round(t / 3).astype(int))
                    if key in seen:
                        continue
                    seen.add(key)
                    c = dc0 @ A.T + t
                    near = np.nonzero((c[:, 0] > -rad) & (c[:, 1] > -rad) & (c[:, 0] < W + rad) & (c[:, 1] < H + rad))[0]
                    canvas = _fill([polys[i] for i in near], A, t, small.shape, 1 / f).astype(np.float32)
                    cands.append((float(np.nan_to_num(cv2.matchTemplate(canvas, small, cv2.TM_CCOEFF_NORMED)[0, 0])), A, t, k, mirror))
    if not cands:
        fail('No shape in the selected layers has the size of a feature in this image. Check the layer selection and the pixel size.')
    cands.sort(key=lambda c: -c[0])
    Sf, tried = S.astype(np.float32), []
    for _, A, t, k, mirror in cands[:6]:
        A, t, n, rms, ratio = _refine(feats, polys, A, t, (W, H))
        if n < 3:
            A, t = _polish(feats, polys, A, t, (H, W), px)
        score = float(np.nan_to_num(cv2.matchTemplate(_fill(polys_near(polys, A, t, W, H), A, t, (H, W)).astype(np.float32), Sf, cv2.TM_CCOEFF_NORMED)[0, 0]))
        tried.append((score, A, t, dict(quarter_turns=k, mirrored=mirror, inliers=n, rms_px=rms, scale_ratio=ratio, sparse=True)))
    return _best(tried, S, feats)


def polys_near(polys, A, t, W, H):
    out = []
    for q in polys:
        p = q @ A.T + t
        if p[:, 0].max() > 0 and p[:, 1].max() > 0 and p[:, 0].min() < W and p[:, 1].min() < H:
            out.append(q)
    return out


def _sdf(polys, A, t, H, W):
    """Design mask at SS-fold resolution and signed distance to its edge in pixels (positive outside)."""
    fine = _fill(polys_near(polys, A, t, W, H), A, t, (H * SS, W * SS), SS, (SS - 1) / 2, smooth=False) > 0
    sd = np.where(fine, .5 - cv2.distanceTransform(fine.astype(np.uint8), cv2.DIST_L2, 5),
                  cv2.distanceTransform((~fine).astype(np.uint8), cv2.DIST_L2, 5) - .5) / SS
    return fine, sd


def _polish(feats, polys, A, t, shape, px):
    """With fewer than three centroid anchors, fit rotation and shift so the measured edges lie on the design edges."""
    H, W = shape
    pts = np.concatenate([f['pts'] for f in feats])
    pts = pts[::max(1, len(pts) // 4000)].astype(float)
    c, clip = np.array([W / 2, H / 2]), max(4.0, 250 / px)
    for _ in range(2):
        sd = _sdf(polys, A, t, H, W)[1]
        def cost(v):
            q = (pts - c) @ M._rot(v[0]).T + c + v[1:]
            e = map_coordinates(sd, [q[:, 1] * SS + (SS - 1) / 2, q[:, 0] * SS + (SS - 1) / 2], order=1, mode='nearest')
            return float(np.minimum(e ** 2, clip ** 2).mean())
        v = minimize(cost, [0, 0, 0], method='Nelder-Mead', options=dict(initial_simplex=[[0, 0, 0], [.7, 0, 0], [0, clip / 2, 0], [0, 0, clip / 2]], xatol=.01, fatol=1e-4)).x
        Ri = M._rot(-v[0])
        A, t = Ri @ A, Ri @ (t - c - v[1:]) + c
    return A, t


def _centroid(q):
    mo = cv2.moments(q.astype(np.float32))
    return np.array([mo['m10'] / mo['m00'], mo['m01'] / mo['m00']]) if mo['m00'] else q.mean(0)


def _refine(feats, polys, A, t, size):
    """Rigid fit of design-polygon centroids onto feature centroids.

    A rotation scan with translation voting (as in the tracking script) absorbs a small sample
    rotation; mutual nearest neighbours then tighten the fit. Returns anchors, RMS and fitted scale.
    """
    use = [f for f in feats if not f['truncated']]
    fc = np.array([[f['cx'], f['cy']] for f in use])
    fs = np.sqrt([abs(cv2.contourArea(f['pts'])) for f in use])
    dc0 = np.array([_centroid(q) for q in polys])
    ds = np.sqrt([abs(cv2.contourArea(q.astype(np.float32))) for q in polys]) * np.sqrt(abs(np.linalg.det(A)))
    n, rms, ratio = 0, float('nan'), float('nan')
    k = max(1.0, 73.0 / (use[0]['length'] / use[0]['length_px'])) if use else 1.0   # tolerances are about 0.3-0.45 µm at any magnification
    if len(fc) < 3:
        return A, t, n, rms, ratio
    dc = dc0 @ A.T + t
    near = (dc[:, 0] > -50) & (dc[:, 1] > -50) & (dc[:, 0] < size[0] + 50) & (dc[:, 1] < size[1] + 50)
    if near.sum() >= 3:
        centre = np.array(size) / 2
        reg = M.register(fc - centre, fs, dc[near] - centre, ds[near], tol=6.0 * k, rot_step=.1, size_tol=.3)
        if reg and len(reg['pairs']) >= 3:
            A, t = reg['R'] @ A, reg['R'] @ (t - centre) + reg['t'] + centre
    for tol in (4.0 * k, 3.0 * k, 2.0 * k):
        dc = dc0 @ A.T + t
        d, j = cKDTree(fc).query(dc)
        back = cKDTree(dc).query(fc)[1]
        ok = (d < tol) & (back[j] == np.arange(len(dc)))
        if ok.sum() < 3:
            break
        R, shift = M.fit_rigid(dc[ok], fc[j[ok]])
        A, t = R @ A, R @ t + shift
        src, dst = dc[ok] - dc[ok].mean(0), fc[j[ok]] - fc[j[ok]].mean(0)
        n, ratio = int(ok.sum()), float(np.sqrt((dst ** 2).sum() / (src ** 2).sum()))
        rms = float(np.sqrt(((dc0[ok] @ A.T + t - fc[j[ok]]) ** 2).sum(1).mean()))
    return A, t, n, rms, ratio


def _kind(q):
    """Rectangle, circle or general polygon, from the drawing geometry."""
    q = q.astype(np.float32)
    area, (w, h) = abs(cv2.contourArea(q)), cv2.minAreaRect(q)[1]
    if area >= .985 * w * h:
        return 'rectangle'
    return 'circle' if len(q) > 12 and 4 * np.pi * area / max(cv2.arcLength(q, True), 1e-9) ** 2 > .97 else 'polygon'


def _sharp(pts):
    """Vertices where the outline turns by more than 30 degrees (true corners, not points on a curve)."""
    q = pts[:-1] if len(pts) > 1 and np.allclose(pts[0], pts[-1]) else pts
    a, b = q - np.roll(q, 1, 0), np.roll(q, -1, 0) - q
    turn = np.abs(np.degrees(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))
    return q[turn > 30]


def _bridges(ids, labels, S, l2p, px):
    """Printed material in the designed gap between two shapes that share one detected feature."""
    H, W = ids.shape
    out, joined = [], {}
    for l, ks in l2p.items():
        if len(ks) < 2:
            continue
        ys, xs = np.nonzero(np.isin(ids, ks) | (labels == l))
        y0, y1, x0, x1 = max(ys.min() - 3, 0), min(ys.max() + 4, H), max(xs.min() - 3, 0), min(xs.max() + 4, W)
        I, Lb = ids[y0:y1, x0:x1], labels[y0:y1, x0:x1] == l
        dist = {k: cv2.distanceTransform((I != k).astype(np.uint8), cv2.DIST_L2, 5) for k in ks}
        gap = {(i, j): float(dist[i][I == j].min()) for i in ks for j in ks if i < j}
        g = lambda i, j: gap[(min(i, j), max(i, j))]
        for (i, j), gij in gap.items():
            if any(k not in (i, j) and g(i, k) < gij and g(k, j) < gij for k in ks):
                continue                                             # not direct neighbours
            if gij < 1.0:                                            # the shapes touch in the drawing
                joined.setdefault(i, set()).add(j); joined.setdefault(j, set()).add(i)
                continue
            zone = (I == 0) & (dist[i] <= gij + 1.5) & (dist[j] <= gij + 1.5)
            br = zone & Lb
            if br.sum() < max(2, .1 * zone.sum()):
                continue
            cs = cv2.findContours(br.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
            c = max(cs, key=cv2.contourArea)
            yy, xx = np.nonzero(br)
            out.append(dict(a=int(i), b=int(j), gap=round(gij * px, 1), gap_px=round(gij, 1), area=round(float(br.sum()) * px * px, 1),
                            span=round(float(br.sum()) / max(gij, 1.0) * px, 1), fraction=round(float(br.sum() / zone.sum()), 2),
                            cx=round(float(xx.mean()) + x0, 1), cy=round(float(yy.mean()) + y0, 1),
                            polygon=(c[:, 0] + [x0, y0]).tolist() if len(c) >= 3 else cv2.boxPoints(cv2.minAreaRect(np.column_stack([xx + x0, yy + y0]).astype(np.float32))).round(1).tolist()))
    return out, joined


def run(a, v, m, p):
    if not m['pixel']:
        fail('A calibrated image is required to compare against a design.')
    px, cfg = m['pixel'], M.settings(p)
    polys = [np.asarray(q, float) for q in p['polys']]
    names = p['poly_layers']
    s = p['nm_per_unit'] / px                                      # pixels per drawing unit
    ctx = M.analyse(a, v, m, cfg)
    H, labels, feats = ctx['H'], ctx['labels'], ctx['feats']
    W = labels.shape[1]
    S = labels > 0
    if not S.any():
        fail('No features were detected in this image.')
    reg = None
    if p.get('matrix'):
        mat = np.asarray(p['matrix'], float)
        if mat.shape != (2, 3) or not np.isfinite(mat).all():
            fail('Invalid alignment matrix.')
        A, t = mat[:, :2], mat[:, 2]
    else:
        A, t, reg = _auto(S, feats, polys, s)
        ratio = reg.get('scale_ratio')
        if p.get('refine_scale') is True and reg['inliers'] >= 3 and ratio and np.isfinite(ratio) and abs(ratio - 1) <= .05:
            # Optional: let the centroid anchors set the scale too (pixel-size or write-field scale error), then refit rigidly.
            c = np.array([W / 2, H / 2])
            A, t = ratio * A, ratio * t + (1 - ratio) * c
            A, t, n, rms, _ = _refine(feats, polys, A, t, (W, H))
            reg.update(scale_applied=ratio, inliers=n or reg['inliers'], rms_px=rms if n else reg['rms_px'])

    # Signed distance to the design edge (pixels; positive = outside the design shape).
    fine, sd = _sdf(polys, A, t, H, W)
    D = cv2.resize(fine.astype(np.uint8) * 255, (W, H), interpolation=cv2.INTER_AREA) > 127
    ids = np.zeros((H, W), np.int32)
    inview = []
    for k, q in enumerate(polys):
        pts = q @ A.T + t
        if pts[:, 0].max() < 0 or pts[:, 1].max() < 0 or pts[:, 0].min() > W - 1 or pts[:, 1].min() > H - 1:
            continue
        cv2.fillPoly(ids, [np.round(pts * 16).astype(np.int32)], k + 1, cv2.LINE_8, 4)
        inview.append((k, pts, bool(pts.min() >= 1 and pts[:, 0].max() <= W - 2 and pts[:, 1].max() <= H - 2)))
    if not inview:
        fail('No design geometry falls inside this image with the current alignment.')

    # Overlap bookkeeping between design polygons and detected features.
    both = (ids > 0) & (labels > 0)
    key, cnt = np.unique(ids[both].astype(np.int64) * 100000 + labels[both], return_counts=True)
    parea, larea = np.bincount(ids.ravel()), np.bincount(labels.ravel())
    # Printed fraction of each shape, tolerant of the registration error so thin shapes are not penalised for a small shift.
    tol = int(np.ceil(2 + (reg['rms_px'] if reg and np.isfinite(reg.get('rms_px', np.nan)) else 1.5)))
    near = cv2.dilate(S.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * tol + 1, 2 * tol + 1))) > 0
    printed = np.bincount(ids[(ids > 0) & near], minlength=len(parea))
    p2l, l2p = {}, {}
    for kk, c in zip(key, cnt):
        k, l = int(kk // 100000), int(kk % 100000)
        if c >= .2 * min(parea[k], larea[l]):
            p2l.setdefault(k, []).append(l)
            l2p.setdefault(l, []).append(k)
    byid = {f['id']: f for f in feats}
    bridges, joined = _bridges(ids, labels, S, l2p, px)
    partner = {}
    for b in bridges:
        partner.setdefault(b['a'], []).append(b['b']); partner.setdefault(b['b'], []).append(b['a'])

    # Edge placement error sampled along every feature contour that belongs to the design.
    layer = np.zeros((a.shape[0], W, 4), np.uint8)
    layer[:H][S & ~D] = [79, 93, 255, 60]                           # BGRA: printed outside the design
    layer[:H][D & ~S] = [255, 140, 79, 60]                          # designed but not printed
    for b in bridges:
        cv2.fillPoly(layer, [np.round(np.asarray(b['polygon'])).astype(np.int32)], (255, 60, 255, 170))   # merged area
    epe_all, per = [], {}
    for l in l2p:
        pts = byid[l]['pts'] if l in byid else None
        if pts is None:
            continue
        inside = (pts[:, 0] > 2) & (pts[:, 1] > 2) & (pts[:, 0] < W - 3) & (pts[:, 1] < H - 3)
        e = map_coordinates(sd, [pts[inside, 1] * SS + (SS - 1) / 2, pts[inside, 0] * SS + (SS - 1) / 2], order=1)
        per[l] = (pts[inside], e)
        epe_all.append(e)
    if not epe_all:
        fail('The design does not overlap any detected feature. Run auto alignment or adjust the overlay.')
    epe = np.concatenate(epe_all)
    clip = float(max(2.0, np.percentile(np.abs(epe), 95)))
    for pts, e in per.values():
        for (x, y), d in zip(pts, e):
            c = float(np.clip(d / clip, -1, 1))
            col = (int(255 - 175 * c), int(255 - 160 * c), 255) if c > 0 else (255, int(255 + 115 * c), int(255 + 175 * c))
            cv2.circle(layer, (int(round(x)), int(round(y))), 1, (*col, 255), -1)

    nm = p['nm_per_unit']
    rows, counts = [], dict(matched=0, merged=0, split=0, missing=0, partial=0, joined=0)
    for k, pts, whole in inview:
        qn = (polys[k] * nm).astype(np.float32)
        (_, _), (w, h), _ang = cv2.minAreaRect(qn)
        dl, dw = max(w, h), min(w, h)
        c, dc = _centroid(pts), _centroid(qn)
        row = dict(id=k + 1, layer=names[k], shape=_kind(polys[k]), design_length=round(dl, 1), design_width=round(dw, 1),
                   design_area=round(abs(cv2.contourArea(qn)), 0), cx=round(float(c[0]), 1), cy=round(float(c[1]), 1),
                   dx=round(float(dc[0]), 1), dy=round(float(dc[1]), 1),
                   coverage=round(float(printed[k + 1] / parea[k + 1]), 3) if k + 1 < len(parea) and parea[k + 1] else None,
                   box=np.round(cv2.boxPoints(cv2.minAreaRect(pts.astype(np.float32))), 1).tolist())
        ls = p2l.get(k + 1, [])
        if not whole:
            row['status'] = 'partly in view'
        elif not ls:
            row['status'] = 'not resolved' if dw / px < 2 else 'missing'
        elif len(ls) > 1:
            row['status'] = 'split'
        elif len(l2p[ls[0]]) > 1:
            f = byid[ls[0]]
            others = sorted(x for x in l2p[ls[0]] if x != k + 1)
            if partner.get(k + 1):
                row.update(status='merged', merged_with=sorted(set(partner[k + 1])), feature=f['id'])
            elif joined.get(k + 1) and not any(partner.get(x) for x in others):
                row.update(status='joined in design', merged_with=sorted(joined[k + 1]), feature=f['id'])
            else:
                row.update(status='merged', merged_with=others, feature=f['id'])
            row.update(group_length=round(f['length'], 1), group_width=round(f['width_caliper'], 1), group_area=round(f['area'], 0), u=round(f['u'], 1))
        else:
            f = byid[ls[0]]
            if f['truncated']:
                row['status'] = 'partly in view'
            else:
                # A design rectangle compares with the mean edge-to-edge width; other shapes with the caliper width.
                width = f['width'] if f['kind'] == 'line' and row['shape'] == 'rectangle' else f['width_caliper']
                length = f['length']
                if row['shape'] != 'rectangle':
                    # Non-rectangular shapes: measure the printed outline along the axes of the design's own bounding box,
                    # so both numbers refer to the same directions.
                    (_, _), (bw, bh), ba = cv2.minAreaRect(pts.astype(np.float32))
                    tb = np.deg2rad(ba)
                    ct = np.asarray(f['contour'], float)
                    ex = np.ptp(ct @ np.array([np.cos(tb), np.sin(tb)])) + 1
                    ey = np.ptp(ct @ np.array([-np.sin(tb), np.cos(tb)])) + 1
                    length, width = ((ex, ey) if bw >= bh else (ey, ex))
                    length, width = float(length * px), float(width * px)
                e = per[ls[0]][1]
                ua = f['perimeter'] * f['u']
                row.update(status='matched', feature=f['id'], length=round(length, 1), width=round(width, 1), u=round(f['u'], 1),
                           d_length=round(length - dl, 1), d_width=round(width - dw, 1), epe=round(float(e.mean()) * px, 1),
                           area=round(f['area'], 0), u_area=round(ua, 0), d_area=round(f['area'] - row['design_area'], 0),
                           mx=round(f['cx'], 1), my=round(f['cy'], 1), corner_radius=None if f['corner_radius'] is None else round(f['corner_radius'], 1),
                           ler=None if f['ler'] is None else round(f['ler'], 1),
                           significant=bool(abs(width - dw) > 2 * f['u'] or abs(length - dl) > 2 * f['u'] or abs(f['area'] - row['design_area']) > 2 * ua))
        key2 = {'partly in view': 'partial', 'not resolved': 'missing', 'joined in design': 'joined'}.get(row['status'], row['status'])
        counts[key2] += 1
        rows.append(row)

    # Pitch between adjacent parallel design lines, measured on their matched features.
    ok = [r for r in rows if r['status'] == 'matched']
    geo = []
    for r in ok:
        q = (polys[r['id'] - 1] * nm).astype(np.float32)
        c = _centroid(q)
        geo.append((float(c[0]), float(c[1]), r['design_length'], r['design_width'], _angle(cv2.boxPoints(cv2.minAreaRect(q))),
                    r['shape'] == 'rectangle' and r['design_length'] / r['design_width'] >= M.LINE_ASPECT))
    pitch = []
    for i, j, d in M.pitches(geo):
        fi, fj = byid[ok[i]['feature']], byid[ok[j]['feature']]
        th = np.deg2rad(fi['angle'])
        meas = abs(np.array([fj['cx'] - fi['cx'], fj['cy'] - fi['cy']]) @ np.array([-np.sin(th), np.cos(th)])) * px
        u = cfg['pixel_err'] * px * np.hypot(1 / np.sqrt(fi['length_px']), 1 / np.sqrt(fj['length_px']))
        pitch.append(dict(a=ok[i]['id'], b=ok[j]['id'], layer=ok[i]['layer'], design=round(d, 1), measured=round(float(meas), 1), u=round(float(u), 1),
                          delta=round(float(meas - d), 1), points=[[ok[i]['cx'], ok[i]['cy']], [ok[j]['cx'], ok[j]['cy']]]))

    extra = sum(1 for f in feats if f['id'] not in l2p and not f['truncated'])
    dW, dL = np.array([r['d_width'] for r in ok]), np.array([r['d_length'] for r in ok])
    u_med = float(np.median([r['u'] for r in ok])) if ok else None
    def sem(x): return float(x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 1 else None
    stats = [dict(name='Mean edge placement error', value=round(float(epe.mean()) * px, 1), unit='nm', u=u_med and round(u_med / 2, 1)),
             dict(name='RMS edge placement error', value=round(float(np.sqrt((epe ** 2).mean())) * px, 1), unit='nm'),
             dict(name='95th percentile |edge error|', value=round(float(np.percentile(np.abs(epe), 95)) * px, 1), unit='nm')]
    if ok:
        stats += [dict(name='Mean width − design', value=round(float(dW.mean()), 1), unit='nm', u=sem(dW) and round(sem(dW), 1), n=len(ok)),
                  dict(name='Mean length − design', value=round(float(dL.mean()), 1), unit='nm', u=sem(dL) and round(sem(dL), 1), n=len(ok))]
    if pitch:
        dP = np.array([q['delta'] for q in pitch])
        stats.append(dict(name='Mean pitch − design', value=round(float(dP.mean()), 1), unit='nm', u=sem(dP) and round(sem(dP), 1), n=len(pitch)))
    stats += [dict(name='Design shapes matched one-to-one', value=counts['matched'], unit=f"of {len(rows) - counts['partial']} fully in view"),
              dict(name='Merged with a neighbour', value=counts['merged'], unit=f"shapes, {len(bridges)} merged area{'s' if len(bridges) != 1 else ''}"),
              dict(name='Joined in the drawing itself', value=counts['joined'], unit='shapes (measured as one feature)'),
              dict(name='Missing or not resolved', value=counts['missing'], unit='shapes'),
              dict(name='Split into several features', value=counts['split'], unit='shapes'), dict(name='Features absent from selected layers', value=extra, unit='features')]
    centre = np.linalg.solve(A, np.array([W / 2, H / 2]) - t)
    stats.append(dict(name='Image centre in design', value=round(float(centre[0]), 2), unit=f"× {centre[1]:.2f} drawing units"))
    if reg:
        stats.append(dict(name='Registration correlation', value=round(reg['score'], 3), unit=f"(next-best site {reg['runner_up']:.3f})"))
        if reg['inliers'] >= 3:
            stats += [dict(name='Centroid anchors', value=reg['inliers'], unit=f"features, RMS {reg['rms_px'] * px:.0f} nm"),
                      dict(name='Fitted scale, SEM / design', value=round(reg['scale_ratio'], 4),
                           unit='(applied to the overlay)' if reg.get('scale_applied') else '(reported only, not applied)')]
        else:
            stats.append(dict(name='Centroid anchors', value=reg['inliers'], unit='(too few: rotation and shift fitted to the edges instead)'))
    rot = float(np.degrees(np.arctan2(A[1, 0], A[0, 0])))
    if isinstance(p.get('_ctx'), dict):                            # internals for the anomaly detector
        p['_ctx'].update(ctx, S=S, D=D, ids=ids, per=per, l2p=l2p, p2l=p2l, byid=byid, A=A, t=t, reg=reg, bridges=bridges, sd=sd, tol=tol,
                         sharp={k + 1: _sharp(pts) for k, pts, _ in inview})
    return result('RMS edge deviation from design', np.sqrt((epe ** 2).mean()) * px, 'nm', overlay=png(layer), kind='design',
                  matrix=np.column_stack([A, t]).round(5).tolist(), outline=[np.round(pts, 2).tolist() for _, pts, _ in inview],
                  rows=rows, pitch=pitch, bridges=bridges, stats=stats, clip=round(clip * px, 1), rotation=round(rot, 3), mirrored=bool(np.linalg.det(A) > 0),
                  layers=p.get('layers'), registration=reg and {k: (None if isinstance(x, float) and not np.isfinite(x) else x) for k, x in reg.items()}, ambiguous=bool(reg and reg['score'] - reg['runner_up'] < .03),
                  method=f"Filled DXF shapes (rectangles, polygons and circles) rasterised at {px:g} nm/px. Auto alignment: normalised cross-correlation over four quarter turns and "
                         "both mirror states, then a rigid fit to matched feature centroids (or to the edges when fewer than three features are in view); scale is fixed by the DXF units and the image calibration"
                         + (f" (here refined by the anchors: × {reg['scale_applied']:.4f})" if reg and reg.get('scale_applied') else '') + ". "
                         ""
                         f"Edge deviation: signed distance from the {cfg['level']:g} % edge contour to the design edge (positive = printed outside the design). "
                         "Merged area: printed material inside the designed gap between two shapes that appear as one feature. "
                         f"Uncertainty per dimension: ±{cfg['pixel_err']:g} px combined with the edge shift for a ±10 % change in edge level; area uncertainty is perimeter × edge uncertainty; "
                         "pixel-size calibration and SEM edge-bloom effects are not included.")


def _angle(box):
    b = np.asarray(box, float)
    e1, e2 = b[1] - b[0], b[2] - b[1]
    e = e1 if np.linalg.norm(e1) >= np.linalg.norm(e2) else e2
    return float(np.degrees(np.arctan2(e[1], e[0])) % 180)
