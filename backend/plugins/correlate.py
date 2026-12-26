"""Fit a transform from reference pixels to SEM pixels."""

from core import *
from fieldwork import roi


def run(a, v, m, p):
    if not p.get("_ref"):
        fail("Choose the image to transform.")
    _, ref, meta = p["_ref"]
    src, dst = roi(ref, meta), roi(v, m)
    projective = p.get("model") == "projective"
    pairs = p.get("pairs", "")
    manual = bool(pairs)
    if manual:
        pairs = np.array(
            [[float(t) for t in s.replace(",", " ").split()] for s in pairs.splitlines() if s.strip()]
        )
        if (
            pairs.ndim != 2
            or pairs.shape[1] != 4
            or not (4 if projective else 3) <= len(pairs) <= 500
            or not np.isfinite(pairs).all()
        ):
            fail("Enter at least 3 affine or 4 projective pairs: ref x, ref y, SEM x, SEM y.")
        x, y = pairs[:, :2].copy(), pairs[:, 2:].copy()
    else:
        orb = cv2.ORB_create(3000)
        k1, d1 = orb.detectAndCompute(src, None)
        k2, d2 = orb.detectAndCompute(dst, None)
        if d1 is None or d2 is None or min(len(d1), len(d2)) < 8:
            fail("Too few features; provide landmarks.")
        matches = [
            i for i, j in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(d1, d2, k=2) if i.distance < 0.75 * j.distance
        ]
        if len(matches) < 8:
            fail("Too few distinctive matches; provide landmarks.")
        x = np.array([k1[i.queryIdx].pt for i in matches])
        y = np.array([k2[i.trainIdx].pt for i in matches])
    if projective:
        mat, good = cv2.findHomography(x, y, cv2.RANSAC, 3.0)
    else:
        mat, good = cv2.estimateAffine2D(x, y)
        if mat is not None:
            mat = np.vstack([mat, [0, 0, 1]])
    if (
        mat is None
        or not np.isfinite(mat).all()
        or np.linalg.matrix_rank(mat) < 3
        or (not manual and good.sum() < 6)
    ):
        fail("Registration failed. Choose distributed, non-collinear landmarks.")
    residual = np.linalg.norm(cv2.perspectiveTransform(x[:, None, :], mat)[:, 0] - y, axis=1)
    keep = good.ravel().astype(bool)
    z = cv2.cvtColor(src, cv2.COLOR_GRAY2BGRA)
    z[:, :, 3] = 170
    out = cv2.warpPerspective(z, mat, (v.shape[1], v.shape[0]))
    out[len(dst) :] = 0
    return result(
        "Registration RMS",
        np.sqrt(np.mean(residual[keep] ** 2)),
        "px",
        kind="correlate",
        overlay=png(out),
        transform=mat.tolist(),
        stats=[
            result("Inliers", keep.sum()),
            result("Rejected", (~keep).sum()),
            result("Maximum residual (all)", residual.max(), "px"),
        ],
        records=[
            dict(
                ref_x=float(i[0]),
                ref_y=float(i[1]),
                x=float(j[0]),
                y=float(j[1]),
                error_px=float(e),
                inlier=bool(k),
            )
            for i, j, e, k in zip(x, y, residual, keep)
        ],
        method=f"{'Projective' if projective else 'Affine'} RANSAC from {p.get('reference', 'reference')} into image pixels. RMS on fitted inliers only. Confirm on independent landmarks; repeated patterns can give false matches.",
    )
