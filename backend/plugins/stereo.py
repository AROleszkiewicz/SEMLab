"""Relative height from matched landmarks at symmetric stage tilts."""

from core import *
from process import num


def run(a, v, m, p):
    if "_ref" not in p or p["_ref"][0].shape != a.shape:
        fail("Choose equal-sized minus and plus tilt views.")
    angle = num(p, "tilt", None, 1, 80, "Half angle")
    scale = num(p, "dx", None, 1e-9, 1e6, "X scale")
    marks = np.array([[float(t) for t in line.replace(",", " ").split()] for line in str(p.get("pairs", "")).splitlines() if line.strip()])
    if marks.ndim != 2 or marks.shape[1] != 4 or not 2 <= len(marks) <= 5000 or not np.isfinite(marks).all() or (marks < 0).any() or (marks >= np.tile(a.shape[::-1], 2)).any():
        fail("Enter a reference pair and one or more matched points: x− y− x+ y+.")
    delta = marks[:, 2:] - marks[:, :2]
    delta -= delta[0].copy()
    z = delta[:, 0] * scale / (2 * np.sin(np.deg2rad(angle)))
    return result(
        "Relative height range",
        np.ptp(z),
        "nm",
        kind="stereo",
        records=[dict(id=i + 1, height_nm=float(h), vertical_residual_px=float(d)) for i, (h, d) in enumerate(zip(z, delta[:, 1]))],
        stats=[result("Vertical RMS mismatch", np.sqrt(np.mean(delta[:, 1] ** 2)), "px")],
        method="Orthographic ±tilt about vertical axis; positive height moves right at positive tilt. First pair defines zero. Requires equal magnification and rectified views; check vertical residuals.",
    )
