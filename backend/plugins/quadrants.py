"""Periodic integration of calibrated orthogonal BSE slope signals."""

from core import *
from fieldwork import number, roi


def run(a, v, m, p):
    if not m.get("pixel"):
        fail("Calibrate pixel size first.")
    gain = number(p, "gain", 0, 1e-7, 1e4)
    fs = list(p.get("_fields", ()))
    if len(fs) != 3:
        fail("Use four distinct images, in order right, left, bottom, top.")
    h, w = roi(v, m).shape
    if h * w > 4000000:
        fail("Use at most four megapixels per quadrant.")
    q = [a[:h].astype(float)]
    for _, (raw, view, meta) in fs:
        if roi(view, meta).shape != (h, w) or not np.isclose(meta.get("pixel") or 0, m["pixel"]):
            fail("Match field dimensions and pixel sizes.")
        q.append(raw[:h].astype(float))
    if any(t.min() < 0 for t in q):
        fail("Use nonnegative, gain-matched detector signals.")

    def slope(l, r):
        if np.min(l + r) <= 0:
            fail("Zero total signal. Crop dark margins.")
        return gain * (l - r) / (l + r)

    sx, sy = slope(q[0], q[1]), slope(q[2], q[3])
    kx = 2 * np.pi * np.fft.fftfreq(w)[None, :] / m["pixel"]
    ky = 2 * np.pi * np.fft.fftfreq(h)[:, None] / m["pixel"]
    k2 = kx * kx + ky * ky
    k2[0, 0] = 1
    z = np.fft.ifft2(-1j * (kx * np.fft.fft2(sx) + ky * np.fft.fft2(sy)) / k2).real
    out = np.zeros((*v.shape, 4), np.uint8)
    out[:h, :, :3] = cv2.applyColorMap(
        cv2.normalize(z, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U), cv2.COLORMAP_VIRIDIS
    )
    out[:h, :, 3] = 220
    return result(
        "Estimated Sq",
        z.std(),
        "nm",
        kind="quadrants",
        overlay=png(out),
        stats=[
            result("Sa", np.mean(abs(z)), "nm"),
            result("Sz", np.ptp(z), "nm"),
            result("Minimum", z.min(), "nm"),
            result("Maximum", z.max(), "nm"),
        ],
        records=[dict(x_nm=float(i * m["pixel"]), centre_height_nm=float(val)) for i, val in enumerate(z[h // 2])],
        method=f"Experimental four-detector reconstruction, gain {gain:g} × normalized differences (R−L, B−T). Fourier integration removes global tilt, assumes periodic edges. "
        "Dark low, yellow high. Requires co-registered, matched detector channels and independent gain calibration. Composition, shadows and edge artefacts bias heights; not ISO-certified.",
    )
