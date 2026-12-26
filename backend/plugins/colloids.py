"""Number-weighted projected particle measurements. Never infer crystal domains."""

import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from skimage.measure import label, regionprops
from core import fail, png, result
from fieldwork import number, fields, roi
from plugins import classify, particles


def starter():
    data = (Path(__file__).resolve().parents[1] / "models" / "colloid-v1.json").read_bytes()
    trees = [[np.asarray(v) for v in tree] for tree in json.loads(data)]

    def predict(X):
        # Data-only trees, no pickled code or version-bound sklearn internals.
        scores = np.zeros(len(X))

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
            visit(0, np.arange(len(X)))
        return scores > len(trees) / 2

    return predict, hashlib.sha256(data).hexdigest()


def detector(p):
    method = p.get("detector", "starter")
    if method == "starter":
        return starter()
    if method == "paint":
        if not p.get("_ref"):
            fail("Load the original image and its training strokes first.")
        a, v, m = p["_ref"]
        model = classify.label_image(None, a[: len(roi(v, m))], dict(p, tiled=True), fit_only=True)
        target = int(number(p, "target", 0, 0, len(p["classes"]) - 1))
        return lambda X: model.predict(X) == target, "Rebuilt from reference strokes"
    if method not in ("dark", "bright"):
        fail("Unknown detector.")
    return None, "Otsu " + method


def segment(a, predict, polarity):
    if predict is None:
        x = np.clip(classify._norm(a) * 255, 0, 255).astype("uint8")
        _, b = cv2.threshold(cv2.GaussianBlur(x, (5, 5), 1), 0, 255, cv2.THRESH_OTSU)
        return b == 0 if polarity == "dark" else b > 0
    mask = np.zeros(a.shape, bool)
    for sl, block in classify.tiles(classify._norm(a)):
        mask[sl] = predict(block.reshape(-1, 21)).reshape(block.shape[:2])
    return mask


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


def run(a, v, m, p, fitted=None):
    predict, signature = fitted or detector(p)
    minimum = number(p, "min_area_px", 40, 3, 1e8)
    batch = str(p.get("batch", "")).strip()[:100] or "Unassigned"
    unit = "nm" if m.get("pixel") else "px"
    rows = []
    per_field = []
    layer = np.zeros((*v.shape, 4), np.uint8)
    for i, (name, x, y, z) in enumerate(fields(a, v, m, p)):
        if p.get("_fields") and not z.get("pixel"):
            fail("Calibrate every field before pooling.")
        scale = z.get("pixel") or 1
        h = len(roi(y, z))
        w = y.shape[1]
        fg = segment(x[:h], predict, p.get("detector"))
        labels = label(fg, connectivity=2)
        if labels.max() > 100000:
            fail("Too many components. Crop the field or refine the detector.")
        if p.get("split"):
            labels = particles._split(fg, labels)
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
                    border=border,
                    review=review,
                )
            )
            if i == 0:
                color = (38, 173, 255, 255) if review else (200, 232, 32, 255)
                cv2.polylines(layer, [np.array(particles._contour(r), "i")], True, color, 2)
        per_field.append(dict(batch=batch, field=name, unit=unit, nm_per_px=z.get("pixel"), small=small, edge=edge, **summary(rows[start:])))
    if not rows:
        fail("No particles passed the filters. Check contrast, labels and minimum area.")
    pooled = dict(batch=batch, fields=len(per_field), unit=unit, review=sum(r["review"] for r in rows), **summary(rows))
    hist = {}
    for k in ("ecd", "roundness", "box_long", "aspect", "circularity", "rectangularity"):
        counts, bins = np.histogram([r[k] for r in rows], bins=min(24, max(5, int(np.sqrt(len(rows))))))
        hist[k] = [counts.tolist(), bins.tolist()]
    return result(
        "Projected particles",
        len(rows),
        "objects",
        kind="colloids",
        records=rows,
        overlay=png(layer),
        by_field=per_field,
        pooled=pooled,
        distributions=hist,
        model=signature,
        method=("Experimental synthetic forest v1. " if p.get("detector", "starter") == "starter" else signature + ". ")
        + "Number-weighted projections, not crystal grains. Outlines on first field only. Amber: border or solidity < 0.90. Verify against manual masks.",
    )
