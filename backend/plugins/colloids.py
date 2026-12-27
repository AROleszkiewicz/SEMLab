"""Number-weighted projected particle measurements. Never infer crystal domains."""

import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from scipy import ndimage as ndi
from skimage.measure import label, regionprops
from skimage.morphology import h_maxima
from skimage.segmentation import watershed
from core import fail, png, result
from fieldwork import number, fields, roi
from plugins import classify, particles


def forest(name):
    """Data-only trees: no pickled code and no version-bound sklearn internals."""
    data = (Path(__file__).resolve().parents[1] / "models" / (name + ".json")).read_bytes()
    trees = [[np.asarray(v) for v in tree] for tree in json.loads(data)]

    def proba(X):
        """Mean leaf probability of every class after the first, one column each."""
        scores = np.zeros((len(X), trees[0][4].reshape(len(trees[0][0]), -1).shape[1]))

        def visit(i, idx):
            if left[i] < 0:
                scores[idx] += prob[i]
                return
            low = X[idx, feature[i]] <= threshold[i]
            if low.any():
                visit(left[i], idx[low])
            if not low.all():
                visit(right[i], idx[~low])

        for left, right, feature, threshold, prob in trees:
            prob = prob.reshape(len(left), -1)
            visit(0, np.arange(len(X)))
        return scores / len(trees)

    return proba, hashlib.sha256(data).hexdigest()


def starter():
    proba, signature = forest("colloid-v1")
    return (lambda X: proba(X)[:, 0] > 0.5), signature


def real():
    """Interior and rim classes learned from hand-annotated literature micrographs (EMPS training split)."""
    proba, signature = forest("colloid-v2")
    proba.rim = True
    return proba, signature


def detector(p):
    method = p.get("detector", "starter")
    if method == "real":
        return real()
    if method == "starter":
        return starter()
    if method == "paint":
        if not p.get("_ref"):
            fail("Load the original image and its training strokes first.")
        a, v, m = p["_ref"]
        model = classify.label_image(None, a[: len(roi(v, m))], dict(p, tiled=True), fit_only=True)
        target = int(number(p, "target", 0, 0, len(p["classes"]) - 1))
        return lambda X: model.predict(X) == target, "Rebuilt from reference strokes"
    if method not in ("otsu", "dark", "bright"):
        fail("Unknown detector.")
    return None, "Otsu"


def polarity(p):
    """Recipes saved before 2.1 named the Otsu polarity as the detector."""
    pol = p.get("detector") if p.get("detector") in ("dark", "bright") else p.get("polarity", "dark")
    if pol not in ("dark", "bright"):
        fail("Particles are either dark or bright.")
    return pol


def cut(x, pol):
    lo, hi = np.percentile(x[::2, ::2], [0.01, 99.99])
    x = np.clip((x - lo) / max(hi - lo, 1e-9) * 255, 0, 255).astype("uint8")
    t, _ = cv2.threshold(x, 0, 255, cv2.THRESH_OTSU)
    return x <= t if pol == "dark" else x > t


def otsu(a, pol, flatten=True):
    """Otsu on the lightly blurred image. Only the extreme 0.01% is clipped, so a sparse field keeps its particles.

    With flatten, the background between the first-pass particles is smoothed over three typical diameters,
    subtracted, and the threshold is taken again: vignetting and support-film gradients stop counting as particles.
    """
    x = cv2.GaussianBlur(np.asarray(a, np.float32), (5, 5), 1)
    fg = cut(x, pol)
    d = typical(fg) if flatten else 0
    if not d or fg.mean() > 0.6:
        return fg
    # Normalised convolution on a reduced copy: the mean of background pixels only.
    k = min(1.0, 256 / max(a.shape))
    small = tuple(max(8, round(n * k)) for n in a.shape)
    free = cv2.resize(np.float32(~cv2.dilate(fg.astype("uint8"), np.ones((5, 5), np.uint8)).astype(bool)), small[::-1], interpolation=cv2.INTER_AREA)
    value = cv2.resize(x, small[::-1], interpolation=cv2.INTER_AREA) * free
    sigma = max(3.0, 3 * d * k)
    num, den = cv2.GaussianBlur(value, (0, 0), sigma), cv2.GaussianBlur(free, (0, 0), sigma)
    if den.min() < 1e-3:
        return fg
    return cut(x - cv2.resize(num / den, a.shape[::-1], interpolation=cv2.INTER_LINEAR), pol)


def annotations(a, lab):
    """Labels of burned-in scale bars: axis-aligned bars at least four times longer than wide and flat at an extreme grey level."""
    lo, hi = float(a.min()), float(a.max())
    out = []
    for r in regionprops(lab, intensity_image=np.asarray(a, np.float32)):
        hgt, wid = r.bbox[2] - r.bbox[0], r.bbox[3] - r.bbox[1]
        if r.area < 0.9 * hgt * wid or min(hgt, wid) < 3 or max(hgt, wid) < 4 * min(hgt, wid):
            continue
        inner = r.image_intensity[1:-1, 1:-1][r.image[1:-1, 1:-1]]
        if len(inner) and np.ptp(inner) <= 0.03 * (hi - lo) and min(inner.mean() - lo, hi - inner.mean()) <= 0.03 * (hi - lo):
            out.append(r.label)
    return out


def typical(mask):
    """Area-weighted typical diameter in pixels: six times the mean inscribed distance (exact for discs and squares)."""
    if not mask.any():
        return 0.0
    d = cv2.distanceTransform(np.pad(mask, 1).astype("uint8"), cv2.DIST_L2, 5)[1:-1, 1:-1]
    return 6 * float(d[mask].mean())


WORK = 36  # pixels across a typical particle at the scale where forests and splitting operate


def working(a, pol):
    """Resampling factor that brings the typical particle to WORK pixels, from a first Otsu pass."""
    d = typical(otsu(a, pol))
    k = float(np.clip(WORK / d, 0.2, 2)) if d else 1.0
    return k if a.size * k * k <= 6_000_000 else min(1.0, k)


def resize(x, shape, how):
    return x if x.shape[:2] == tuple(shape) else cv2.resize(x, shape[::-1], interpolation=how)


def segment(a, predict, pol, k=1.0):
    """Foreground at native size, plus the core mask (rim removed) for detectors that learned one."""
    if predict is None:
        fg = otsu(a, pol)
        return fg, fg
    x = classify._norm(a)
    if pol == "bright":
        x = 1 - x
    small = tuple(max(16, round(n * k)) for n in a.shape)
    x = resize(x, small, cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    rim = getattr(predict, "rim", False)
    out = np.zeros((*small, 2), "f")
    for sl, block in classify.tiles(x):
        y = predict(block.reshape(-1, 21))
        out[sl] = (y if rim else np.c_[y, y]).reshape(*block.shape[:2], 2)
    if not rim:
        fg = resize(out[..., 0], a.shape, cv2.INTER_LINEAR) > 0.5
        return fg, fg
    # Column 0 is the particle core and column 1 its rim; together they are the particle.
    out = cv2.GaussianBlur(out, (0, 0), 1)
    fg = resize(out.sum(-1), a.shape, cv2.INTER_LINEAR) > CUT
    core = out[..., 0] > np.maximum(out[..., 1], 1 - out.sum(-1))
    # Core fragments under a seventh of the working diameter are noise, not seeds.
    n, lab, stats, _ = cv2.connectedComponentsWithStats(core.astype("uint8"), connectivity=8)
    core = np.isin(lab, np.flatnonzero(stats[:, cv2.CC_STAT_AREA] >= 20)[1:])
    return fg, (resize(np.float32(core), a.shape, cv2.INTER_LINEAR) > 0.5) & fg


CUT = 0.75  # core + rim probability that reproduces the annotated area on the training images
DEPTH = 1.0  # chosen on simulated fields and the EMPS development images, never on the held-out sets


def split(core, k, depth=None):
    """Watershed seeds at working scale: maxima of the log inscribed distance that stand out by a relative depth.

    A neck narrower than exp(-depth) of the smaller neighbouring particle separates two objects, whatever their size.
    """
    small = tuple(max(16, round(n * k)) for n in core.shape)
    m = resize(core.astype("f"), small, cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR) > 0.5
    d = cv2.distanceTransform(np.pad(m, 1).astype("uint8"), cv2.DIST_L2, 5)[1:-1, 1:-1]
    d = np.log(np.maximum(cv2.GaussianBlur(d, (0, 0), 1), 1)).astype("f")
    seeds = label(h_maxima(d, depth or DEPTH) > 0, connectivity=2)
    seeds[~m] = 0
    lab = watershed(-d, seeds, mask=m)
    # Components without a seed (thinner than two pixels) keep their own label.
    rest = label(m & (lab == 0), connectivity=2)
    lab[rest > 0] = rest[rest > 0] + lab.max()
    return cv2.resize(lab.astype("f"), core.shape[::-1], interpolation=cv2.INTER_NEAREST).astype(np.int32)


def instances(a, predict, pol, divide=False, speck=20):
    """Label image. speck drops objects whose diameter is under that percentage of the typical one."""
    # Only the rim forest was trained at working scale; stroke-trained and synthetic forests see native pixels.
    k = working(a, pol) if divide or getattr(predict, "rim", False) else 1.0
    fg, core = segment(a, predict, pol, k if getattr(predict, "rim", False) else 1.0)
    if divide or core is not fg:
        seeds = split(core, k) if divide else label(core, connectivity=2)
        seeds[~fg] = 0
        # Grow the seeds over the remaining foreground; unseeded foreground components stay separate objects.
        lab = watershed(-ndi.distance_transform_edt(fg).astype("f"), seeds, mask=fg) if seeds.any() else seeds
        rest = label(fg & (lab == 0), connectivity=2)
        lab[rest > 0] = rest[rest > 0] + lab.max()
    else:
        lab = label(fg, connectivity=2)
    if speck and lab.any():
        lab[np.isin(lab, annotations(a, lab))] = 0
        areas = np.bincount(lab.ravel())
        areas[0] = 0
        order = np.sort(areas[areas > 0])
        mid = order[np.searchsorted(np.cumsum(order), order.sum() / 2)]
        lab[np.isin(lab, np.flatnonzero(areas < mid * (speck / 100) ** 2))] = 0
    return lab


def legacy(a, pol):
    """The 2.0 beta threshold, kept so the public benchmark can report what changed."""
    x = np.clip(classify._norm(a) * 255, 0, 255).astype("uint8")
    _, b = cv2.threshold(cv2.GaussianBlur(x, (5, 5), 1), 0, 255, cv2.THRESH_OTSU)
    return b == 0 if pol == "dark" else b > 0


BENCH = {
    "otsu-2.0": lambda a, pol: label(legacy(a, pol), connectivity=2),
    "synthetic-v1-2.0": lambda a, pol: label(segment(a, starter()[0], pol)[0], connectivity=2),
    "otsu": lambda a, pol: instances(a, None, pol),
    "otsu+split": lambda a, pol: instances(a, None, pol, True),
    "synthetic-v1+split": lambda a, pol: instances(a, starter()[0], pol, True),
    "real-v2": lambda a, pol: instances(a, real()[0], pol),
    "real-v2+split": lambda a, pol: instances(a, real()[0], pol, True),
}


def shape(aspect, rectangularity, circularity, solidity):
    """Projected outline class from fixed descriptor cuts. A platelet lying flat reads as a square, on edge as a rod."""
    if solidity < 0.9:
        return "irregular"
    if aspect >= 1.5:
        return "rod"
    if rectangularity >= 0.88:
        return "square"
    if rectangularity <= 0.62:
        return "triangle"
    return "round" if circularity >= 0.88 else "faceted"


SHAPES = ("square", "round", "faceted", "rod", "triangle", "irregular")


def interval(groups, stat, draws=400):
    """95% percentile interval, resampling whole fields: particles in one field are not independent."""
    if len(groups) < 3:
        return None
    rng = np.random.default_rng(0)
    pick = rng.integers(0, len(groups), (draws, len(groups)))
    values = [stat(np.concatenate([groups[i] for i in row])) for row in pick]
    return [float(v) for v in np.percentile(values, [2.5, 97.5])]


def summary(rows):
    if not rows:
        return dict(count=0)
    d = np.array([r["ecd"] for r in rows])
    p10, p50, p90 = np.percentile(d, [10, 50, 90])
    sd = float(d.std(ddof=1)) if len(d) > 1 else None
    return dict(
        count=len(rows),
        D10=p10,
        D50=p50,
        D90=p90,
        mean=d.mean(),
        sd=sd,
        cv_pct=None if sd is None else 100 * sd / d.mean(),
        **{"median_" + k: np.median([r[k] for r in rows]) for k in ("roundness", "circularity", "aspect", "solidity", "box_long", "box_short", "rectangularity")},
    )


def revise(labels, edits):
    """Apply a reviewer's edits in a fixed order (cut, join, reject) so a saved record replays to the same particles.

    Points are image pixels (x, y). A cut removes a two-pixel line and relabels the pieces of every object it crosses;
    a join gives the objects under its two ends one label; a reject removes the object under the point.
    Edits that land on background are counted as unused rather than ignored silently.
    """
    h, w = labels.shape
    used = dict(cut=0, join=0, reject=0, unused=0)

    def at(x, y):
        xi, yi = int(round(x)), int(round(y))
        return int(labels[yi, xi]) if 0 <= xi < w and 0 <= yi < h else 0

    for e in [e for e in edits if e["type"] == "cut"]:
        line = np.zeros((h, w), np.uint8)
        cv2.line(line, (int(round(e["x1"])), int(round(e["y1"]))), (int(round(e["x2"])), int(round(e["y2"]))), 1, 2)
        hit = np.unique(labels[line > 0])
        hit = hit[hit > 0]
        if not len(hit):
            used["unused"] += 1
            continue
        labels[line > 0] = 0
        nxt = int(labels.max()) + 1
        for k in hit:
            n, parts = cv2.connectedComponents((labels == k).astype(np.uint8), connectivity=4)
            for j in range(2, n):
                labels[parts == j] = nxt
                nxt += 1
        used["cut"] += 1
    for e in [e for e in edits if e["type"] == "join"]:
        k1, k2 = at(e["x1"], e["y1"]), at(e["x2"], e["y2"])
        if not k1 or not k2 or k1 == k2:
            used["unused"] += 1
            continue
        labels[labels == k2] = k1
        # Close the one-pixel watershed line between the two halves.
        both = cv2.morphologyEx((labels == k1).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        labels[(both > 0) & (labels == 0)] = k1
        used["join"] += 1
    for e in [e for e in edits if e["type"] == "reject"]:
        k = at(e["x"], e["y"])
        if not k:
            used["unused"] += 1
            continue
        labels[labels == k] = 0
        used["reject"] += 1
    return labels, used


def edits_for(p, name):
    """Validated reviewer edits for one field."""
    raw = p.get("edits") or []
    if not isinstance(raw, list) or len(raw) > 5000:
        fail("Reviewer edits must be a list of at most 5,000 items.")
    out = []
    for e in raw:
        need = dict(reject=("x", "y"), cut=("x1", "y1", "x2", "y2"), join=("x1", "y1", "x2", "y2")).get(e.get("type") if isinstance(e, dict) else None)
        if not need or not all(isinstance(e.get(k), (int, float)) and np.isfinite(e[k]) and abs(e[k]) < 1e6 for k in need):
            fail("A reviewer edit is malformed.")
        if e.get("field", name) == name:
            out.append(e)
    return out


def run(a, v, m, p, fitted=None):
    predict, signature = fitted or detector(p)
    minimum = number(p, "min_area_px", 40, 3, 1e8)
    speck = number(p, "speck_pct", 0, 0, 90)
    pol = polarity(p)
    batch = str(p.get("batch", "")).strip()[:100] or "Unassigned"
    unit = "nm" if m.get("pixel") else "px"
    rows = []
    per_field = []
    layer = np.zeros((*v.shape, 4), np.uint8)
    tally = dict(cut=0, join=0, reject=0, unused=0)
    shapes = {}
    for i, (name, x, y, z) in enumerate(fields(a, v, m, p)):
        if p.get("_fields") and not z.get("pixel"):
            fail("Calibrate every field before pooling.")
        scale = z.get("pixel") or 1
        h = len(roi(y, z))
        w = y.shape[1]
        labels = instances(x[:h], predict, pol, bool(p.get("split")), speck)
        if labels.max() > 100000:
            fail("Too many components. Crop the field or refine the detector.")
        marks = edits_for(p, name)
        labels, used = revise(labels, marks) if marks else (labels, dict(cut=0, join=0, reject=0, unused=0))
        for k in tally:
            tally[k] += used[k]
        shapes[name] = []
        small = edge = 0
        start = len(rows)
        for r in regionprops(labels):
            if r.area < minimum:
                small += 1
                continue
            top, left, bottom, right = r.bbox
            border = top == 0 or left == 0 or bottom == h or right == w
            if border and p.get("exclude_edge", True):
                edge += 1
                continue
            if len(rows) >= 25000:
                fail("More than 25,000 objects. Analyse smaller groups of fields.")
            area = float(r.area)
            major = float(np.sqrt(r.axis_major_length**2 + 4 / 3))
            minor = float(np.sqrt(r.axis_minor_length**2 + 4 / 3))
            hull = cv2.convexHull(r.coords[:, ::-1].astype("f")).reshape(-1, 2)
            corners = np.vstack([hull + np.float32([dx, dy]) for dx in (-0.5, 0.5) for dy in (-0.5, 0.5)])
            short, long = sorted(cv2.minAreaRect(corners)[1])
            cy, cx = r.centroid
            review = bool(r.solidity < 0.9 or border)
            rows.append(
                dict(
                    batch=batch,
                    field=name,
                    id=int(r.label),
                    unit=unit,
                    x_px=cx,
                    y_px=cy,
                    area=area * scale**2,
                    ecd=2 * np.sqrt(area / np.pi) * scale,
                    box_long=long * scale,
                    box_short=short * scale,
                    rectangularity=min(1, area / (long * short)),
                    major=major * scale,
                    minor=minor * scale,
                    aspect=major / minor,
                    roundness=4 * area / (np.pi * major**2),
                    circularity=min(1, 4 * np.pi * area / r.perimeter_crofton**2),
                    solidity=float(r.solidity),
                    shape=shape(major / minor, min(1, area / (long * short)), min(1, 4 * np.pi * area / r.perimeter_crofton**2), r.solidity),
                    border=border,
                    review=review,
                )
            )
            contour = np.array(particles._contour(r), "i")
            if i == 0:
                color = (38, 173, 255, 255) if review else (200, 232, 32, 255)
                cv2.polylines(layer, [contour], True, color, 2)
            if len(rows) <= 6000:
                # Simplified outline for the review desk, at most 6,000 particles per run.
                poly = cv2.approxPolyDP(contour.reshape(-1, 1, 2), 0.8, True).reshape(-1)
                shapes[name].append([int(r.label), int(review), *map(int, poly)])
        per_field.append(dict(batch=batch, field=name, unit=unit, nm_per_px=z.get("pixel"), width_px=w, height_px=h, full_height_px=int(y.shape[0]), small=small, edge=edge, rejected=used["reject"], **summary(rows[start:])))
    if not rows:
        fail("No particles passed the filters. Check contrast, labels and minimum area.")
    pooled = dict(batch=batch, fields=len(per_field), unit=unit, review=sum(r["review"] for r in rows), **summary(rows))
    pooled["reviewer_edits"] = dict(tally)
    groups = [np.array([r["ecd"] for r in rows if r["field"] == f["field"]]) for f in per_field if f["count"]]
    pooled["D50_ci95"] = interval(groups, np.median)
    pooled["cv_ci95"] = interval(groups, lambda d: 100 * d.std(ddof=1) / d.mean() if len(d) > 1 else 0.0)
    pooled["shape_pct"] = {k: 100 * sum(r["shape"] == k for r in rows) / len(rows) for k in SHAPES}
    hist = {}
    for k in ("ecd", "roundness", "box_long", "aspect", "circularity", "rectangularity"):
        values = np.array([r[k] for r in rows], float)
        pad = max(1e-6 * max(1.0, abs(values.mean())), 0.0)
        counts, bins = np.histogram(values, bins=min(24, max(5, int(np.sqrt(len(rows))))), range=(values.min() - pad, values.max() + pad))
        hist[k] = [counts.tolist(), bins.tolist()]
    return result(
        "Projected particles",
        len(rows),
        "objects",
        kind="colloids",
        records=rows,
        overlay=png(layer),
        by_field=per_field,
        outlines=shapes,
        pooled=pooled,
        distributions=hist,
        model=signature,
        method=dict(starter="Forest v1 trained on synthetic phantoms. ", real="Forest v2 trained on annotated literature micrographs (EMPS training split). ").get(p.get("detector", "starter"), signature + ". ")
        + f"{pol.capitalize()} particles"
        + (", touching objects divided by relative-depth watershed" if p.get("split") else "")
        + (f", objects under {speck:g}% of the typical diameter and flat scale bars dropped" if speck else "")
        + (f". Reviewer edits applied: {tally['cut']} cuts, {tally['join']} joins, {tally['reject']} rejections, {tally['unused']} unused" if any(tally.values()) else "")
        + ". Number-weighted projections, not crystal grains. Shape classes are fixed descriptor cuts on the outline. "
        "Intervals resample whole fields (three or more needed). Outlines on first field only. Amber: border or solidity < 0.90. "
        "On public hand-annotated sets this detector misses or merges a substantial share of particles (see VALIDATION.md): review outlines before reporting.",
    )
