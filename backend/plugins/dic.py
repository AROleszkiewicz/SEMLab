"""Exploratory subset displacements with small-strain gradients."""

from core import *
from fieldwork import roi, number


def run(a, v, m, p):
    if not p.get("_ref"):
        fail("Choose a deformed image.")
    _, ref, meta = p["_ref"]
    x, y = roi(v, m), roi(ref, meta)
    if x.shape != y.shape or (m.get("pixel") and meta.get("pixel") and not np.isclose(m["pixel"], meta["pixel"])):
        fail("Use equal-sized fields at the same pixel size.")
    side = int(number(p, "subset", 31, 9, 151)) | 1
    step = int(number(p, "step", 16, 3, 500))
    border = side // 2 + 2
    h, w = x.shape
    if min(h, w) < 2 * border + 2 * step + 1 or h * w / step**2 > 60000:
        fail("Choose a grid with 3 or more points per axis and at most 60,000 points.")
    gy, gx = np.mgrid[border : h - border : step, border : w - border : step]
    xy = np.stack((gx, gy), -1).astype(np.float32).reshape(-1, 2)

    def track(l, r, pts):
        return cv2.calcOpticalFlowPyrLK(l, r, pts, None, winSize=(side, side), maxLevel=3)[:2]

    pos, ok = track(x, y, xy)
    back, rev = track(y, x, pos)
    good = (
        (ok.ravel() > 0)
        & (rev.ravel() > 0)
        & (np.linalg.norm(xy - back, axis=1) < 0.5)
        & np.all((pos >= border) & (pos < [w - border, h - border]), axis=1)
    )
    d = pos - xy
    d[~good] = np.nan
    u, b = d.reshape(*gx.shape, 2).transpose(2, 0, 1)
    uy, ex = np.gradient(u, step)
    ey, bx = np.gradient(b, step)
    shear = (uy + bx) / 2
    keep = np.isfinite(ex + ey + shear + u + b)
    if keep.sum() < 5:
        fail("Too few consistent subsets. Use a textured image or adjust subset size.")
    vals = dict(exx=ex, eyy=ey, exy=shear, dx=u, dy=b)
    key = p.get("component", "exx")
    z = vals[key]
    top = max(float(np.percentile(abs(z[keep]), 98)), 1e-8)
    out = np.zeros((*v.shape, 4), np.uint8)
    rows = []
    for i, j in zip(*np.where(keep)):
        cx, cy = int(gx[i, j]), int(gy[i, j])
        color = (20, 90, 255, 165) if z[i, j] > 0 else (245, 125, 20, 165)
        alpha = int(190 * min(1, abs(z[i, j]) / top))
        cv2.circle(out, (cx, cy), max(1, step // 2), (*color[:3], alpha), -1)
        rows.append(dict(x_px=cx, y_px=cy, **{k: float(t[i, j]) for k, t in vals.items()}))
    stats = [result("Valid subsets", len(rows)), result("Coverage", 100 * keep.mean(), "%")]
    stats += [
        result("Median " + k, np.median(t[keep]), "px" if k.startswith("d") else "strain") for k, t in vals.items()
    ]
    return result(
        "Median " + key,
        np.median(z[keep]),
        "px" if key.startswith("d") else "strain",
        kind="dic",
        records=rows,
        stats=stats,
        overlay=png(out),
        method=f"Exploratory Lucas-Kanade subset tracking from current to second image; {side} px window, {step} px step. Round-trip error <0.5 px. "
        f"Small-strain gradients, tensor shear, y down. Red positive, blue negative; opacity saturates at {top:.5g}. No scan distortion or drift calibration.",
    )
