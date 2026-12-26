"""Trainable segmentation: paint a few strokes per class, and a random forest labels every pixel.

Each pixel is described by its smoothed intensity, gradient, Laplacian, Hessian eigenvalues and local standard deviation at
four scales. Images above 2 megapixels are classified on a reduced copy and scaled back up, so boundaries there are
accurate to a few pixels only. `reference` names the image the strokes were painted on, which lets the same training be
replayed on other images; each image is first normalised to its own 1st-99th percentile.
"""
from core import *
from metrology import data_height

MAX_WORK, MAX_TRAIN = 2_000_000, 6000
SCALES = (1, 2, 4, 8)
COLOURS = ((64, 160, 255), (240, 150, 40), (90, 200, 60), (200, 80, 220), (60, 220, 230), (90, 90, 240), (222, 220, 90), (188, 92, 168))       # B, G, R


def feature_stack(x):
    """(pixels, features) of a normalised float32 image."""
    g = lambda a, s: cv2.GaussianBlur(a, (0, 0), s)                           # noqa: E731
    x = np.asarray(x, np.float32)
    f = [x]
    for s in SCALES:
        b = g(x, s)
        dx, dy = cv2.Sobel(b, cv2.CV_32F, 1, 0, scale=s / 8), cv2.Sobel(b, cv2.CV_32F, 0, 1, scale=s / 8)
        xx, yy, xy = (cv2.Sobel(b, cv2.CV_32F, *o, scale=s * s / 4) for o in ((2, 0), (0, 2), (1, 1)))
        half, root = (xx + yy) / 2, np.sqrt(((xx - yy) / 2) ** 2 + xy ** 2)
        f += [b, np.hypot(dx, dy), half + root, half - root, np.sqrt(np.maximum(g(x * x, 2 * s) - g(x, 2 * s) ** 2, 0))]
    return np.stack([q.ravel() for q in f], 1).astype(np.float32)


def _norm(a):
    a = np.asarray(a, np.float32)
    lo, hi = np.percentile(a[::2, ::2], [1, 99])
    return ((a - lo) / max(hi - lo, 1e-9)).astype(np.float32)


def _shrink(a):
    k = min(1.0, float(np.sqrt(MAX_WORK / a.size)))
    x = _norm(a)
    return (x, 1.0) if k == 1 else (cv2.resize(x, (round(a.shape[1] * k), round(a.shape[0] * k)), interpolation=cv2.INTER_AREA), k)


def _params(p):
    names, strokes = p.get('classes'), p.get('strokes')
    if not isinstance(names, list) or not 2 <= len(names) <= 8 or not all(isinstance(n, str) and n.strip() for n in names):
        fail('Name 2 to 8 classes.')
    if not isinstance(strokes, list) or len(strokes) > 400:
        fail('Paint at least one stroke for every class (400 strokes at most).')
    out = []
    for s in strokes:
        try:
            c, w = int(s['class']), float(s.get('width', 6))
            q = np.asarray(s['points'], float).reshape(-1, 2)
        except (TypeError, ValueError, KeyError, AttributeError):
            fail('A stroke needs a class, a width and points.')
        if not 0 <= c < len(names) or not 1 <= w <= 200 or not 1 <= len(q) <= 5000 or not np.isfinite(q).all() or np.abs(q).max() > 1e5:
            fail('A stroke needs a class, a width of 1-200 px and valid points.')
        out.append((c, w, q))
    miss = [n for i, n in enumerate(names) if not any(c == i for c, _, _ in out)]
    if miss:
        fail('Paint at least one stroke for: ' + ', '.join(miss) + '.')
    return [n.strip()[:40] for n in names], out


def _forest(X, y, seed=0):
    from sklearn.ensemble import RandomForestClassifier
    return RandomForestClassifier(80, min_samples_leaf=3, max_features='sqrt', class_weight='balanced_subsample', n_jobs=-1, random_state=seed).fit(X, y)


def tiles(x,side=448):
    """Each native pixel appears once; a halo covers the largest Gaussian and Sobel support."""
    h,w=x.shape
    for i in range(0,h,side):
        for j in range(0,w,side):
            top,left=max(i-40,0),max(j-40,0)
            tile=x[top:i+side+40,left:j+side+40]
            sl=np.s_[i:i+side,j:j+side]
            yield sl,feature_stack(tile).reshape(*tile.shape,-1)[i-top:i-top+side,j-left:j-left+side]


def label_image(a, train, p, full=False,fit_only=False):
    """Class index of every pixel of `a`, trained on strokes over `train` (both without info bar)."""
    names, strokes = _params(p)
    tiled=p.get('tiled') is True
    xt, kt = (_norm(train),1) if tiled else _shrink(train)
    rng = np.random.default_rng(0)
    owner = np.full(xt.shape, -1, np.int32)
    for i, (c, w, q) in enumerate(strokes):            # later strokes overwrite earlier ones, as on screen
        m = np.zeros(xt.shape, np.uint8)
        r = np.rint(q * kt * 16).astype(np.int32)
        th = max(1, round(w * kt))
        if p['strokes'][i].get('polygon') and len(r)>=3:
            cv2.fillPoly(m,[r],1,cv2.LINE_8,4)
        elif len(r) > 1:
            cv2.polylines(m, [r], False, 1, th, cv2.LINE_8, 4)
        else:
            cv2.circle(m, tuple(int(v) for v in np.rint(q[0] * kt)), max(1, th // 2), 1, -1)
        owner[m > 0] = i
    cls = np.array([c for c, _, _ in strokes])
    idx, own = [], []
    for c in range(len(names)):
        w = np.flatnonzero(np.isin(owner.ravel(), np.flatnonzero(cls == c)))
        if len(w) < 5:
            fail(f'The strokes for "{names[c]}" cover fewer than 5 pixels of the image.')
        w = rng.choice(w, MAX_TRAIN, replace=False) if len(w) > MAX_TRAIN else w
        idx.append(w); own.append(owner.ravel()[w])
    idx, own = np.concatenate(idx), np.concatenate(own)
    if tiled:
        X=np.empty((len(idx),21),np.float32)
        iy,ix=np.unravel_index(idx,xt.shape)
        for sl,block in tiles(xt):
            y0,x0=sl[0].start,sl[1].start
            take=(iy>=y0)&(iy<sl[0].stop)&(ix>=x0)&(ix<sl[1].stop)
            X[take]=block[iy[take]-y0,ix[take]-x0]
    else:
        Ft=feature_stack(xt)
        X=Ft[idx]
    y=cls[own]
    val = _validate(X, y, own, len(names)) if full else None
    rf = _forest(X, y)
    if fit_only:
        return rf
    same = a.shape == train.shape and (a is train or np.array_equal(a, train))
    if tiled:
        shape=a.shape
        lab=np.empty(shape,np.uint8)
        confidence=np.empty(shape,np.float32)
        vote=p.get('vote')
        if vote is not None and (not isinstance(vote,int) or not 0<=vote<len(names)):fail('Choose an existing class for the vote map.')
        votes=np.empty(shape,np.float32) if vote is not None else None
        for sl,block in tiles(xt if same else _norm(a)):
            probs=rf.predict_proba(block.reshape(-1,21)).reshape(*block.shape[:2],-1)
            lab[sl]=probs.argmax(-1)
            confidence[sl]=probs.max(-1)
            if votes is not None:votes[sl]=probs[...,vote]
    elif same:
        F, shape = Ft, xt.shape
    else:
        xa, _ = _shrink(a)
        F, shape = feature_stack(xa), xa.shape
    if not tiled:
        P = np.concatenate([rf.predict_proba(F[i:i + 200_000]) for i in range(0, len(F), 200_000)]).astype(np.float32).reshape(*shape, -1)
        if shape != a.shape:
            P = np.stack([cv2.resize(P[..., i], (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LINEAR) for i in range(P.shape[-1])], -1)
        lab=P.argmax(-1)
    if p.get('majority'):
        # Only change labels with a strict majority; retain ties and mixed neighbourhoods.
        orig=lab.copy()
        for i in range(len(names)):
            lab[cv2.boxFilter((orig==i).astype(np.uint8),-1,(3,3),normalize=False)>=5]=i
    vote=p.get('vote')
    if vote is not None and (not isinstance(vote,int) or not 0<=vote<len(names)):
        fail('Choose an existing class for the vote map.')
    return lab, dict(names=names, confidence=confidence if tiled else P.max(-1), validation=val, reduced=shape != a.shape, same=same, n=len(y),
                     vote=votes if tiled else P[...,vote] if vote is not None else None)


def _validate(X, y, own, k):
    """Balanced accuracy on strokes the forest did not see. Needs two strokes per class; pixels of one stroke stay together."""
    fold = np.full(len(y), -1)
    folds = 5
    for c in range(k):
        s = np.unique(own[y == c])
        folds = min(folds, len(s))
    if folds < 2:
        return None
    for c in range(k):
        for i, s in enumerate(np.unique(own[y == c])):
            fold[own == s] = i % folds
    hit = np.zeros(len(y), bool)
    for f in range(folds):
        t = fold == f
        hit[t] = _forest(X[~t], y[~t]).predict(X[t]) == y[t]
    per = [float(hit[y == c].mean()) for c in range(k)]
    return dict(balanced=float(np.mean(per)), per_class=per, folds=folds)


def run(a, v, m, p):
    H = data_height(v)
    ref = p.get('_ref')
    train = a[:H] if ref is None else ref[0][:data_height(ref[1])]
    lab, d = label_image(a[:H], train, p, full=True)
    names, conf, val = d['names'], d['confidence'], d['validation']
    frac = np.bincount(lab.ravel(), minlength=len(names)) / lab.size * 100
    stats = [result(n + ' area', f, '%') for n, f in zip(names, frac)]
    unsure = 100 * float((conf < .6).mean())
    stats.append(result('Uncertain pixels (vote below 60 %)', unsure, '%'))
    if val:
        stats.append(result('Held-out stroke accuracy (balanced)', 100 * val['balanced'], '%'))
        stats += [result('Held-out accuracy: ' + n, 100 * q, '%') for n, q in zip(names, val['per_class'])]
    layer = np.zeros((*v.shape, 4), np.uint8)
    pal = np.array([(*COLOURS[i], 120) for i in range(len(names))], np.uint8)
    layer[:H] = pal[lab]
    if d['vote'] is not None:
        layer[:H,:,:3]=cv2.applyColorMap(np.rint(d['vote']*255).astype(np.uint8),cv2.COLORMAP_VIRIDIS)
        layer[:H,:,3]=210
    how = (f'Random forest (80 trees) on 21 intensity, edge and texture features at scales 1-8 px, trained on {d["n"]} painted pixels'
           + ('' if d['same'] else ' of ' + str(p.get('reference'))) + '. '
           + (f'Held-out accuracy: {val["folds"]}-fold, whole strokes left out; it describes the painted places, not the whole image. ' if val
              else 'No accuracy check: paint two or more separate strokes for every class to get one. ')
           + ('Classified on a reduced copy (2 megapixels) and scaled up. ' if d['reduced'] else '')
           + 'Area fractions carry no uncertainty; compare several fields of view.' + (f' Info bar below row {H} excluded.' if H < v.shape[0] else ''))
    if p.get('tiled'):how+=' Native inference with 448 px tiles and 40 px halos.'
    if p.get('majority'):
        how+=' A strict 3×3 majority filter was applied to the labels.'
    if d['vote'] is not None:
        how+=' Overlay: raw forest vote for '+names[p['vote']]+', purple 0 to yellow 1. Votes are not calibrated probabilities.'
    return result('Trained segmentation: ' + names[0], frac[0], '%', kind='classify', stats=stats, overlay=png(layer), data_height=int(H),
                  class_names=names, fractions=[round(float(f), 4) for f in frac], validated=bool(val), method=how)
