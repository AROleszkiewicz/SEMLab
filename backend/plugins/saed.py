"""Azimuthal mean in complete annuli for a calibrated diffraction pattern."""

from core import *
from process import num
from scipy.signal import find_peaks


def run(a, v, m, p):
    h, w = a.shape
    cx = num(p, "cx", (w - 1) / 2, 0, w - 1, "Beam centre X")
    cy = num(p, "cy", (h - 1) / 2, 0, h - 1, "Beam centre Y")
    scale = num(p, "reciprocal", None, 1e-10, 1e5, "Reciprocal calibration")
    stop = int(num(p, "stop", 5, 0, 10000, "Beam stop radius"))
    end = int(min(cx, cy, w - 1 - cx, h - 1 - cy))
    if end - stop < 8:
        fail("Too few complete rings outside the beam stop.")
    y, x = np.ogrid[:h, :w]
    bins = np.rint(np.hypot(y - cy, x - cx)).astype(np.int32).ravel()
    intensity = np.bincount(bins, weights=a.astype(float).ravel())[:end] / np.maximum(1, np.bincount(bins)[:end])
    sub = intensity[stop + 1 :]
    peaks, props = find_peaks(sub, prominence=max(0.06 * np.ptp(sub), 1e-12), distance=3)
    if not len(peaks):
        fail("No distinct rings found. Check centre, mask and calibration.")
    selected = peaks[np.argsort(-props["prominences"])[:12]] + stop + 1
    rows = [dict(radius_px=i, q_nm_inv=i * scale, mean_counts=float(intensity[i]), ring_d_nm=1 / (i * scale) if i in selected else None) for i in range(stop + 1, end)]
    stats = [result(f"Ring at {i} px", 1 / (scale * i), "nm") for i in selected]
    return result(
        "Most prominent ring d",
        1 / (selected[0] * scale),
        "nm",
        kind="saed",
        records=rows,
        stats=stats,
        method=f"Centre ({cx:g}, {cy:g}) px. Complete annuli above {stop} px, 1 px bins. q = 1/d, not 2π/d. No distortion correction, background fit or phase assignment.",
    )
