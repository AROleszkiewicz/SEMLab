"""Hann-windowed reciprocal-space peaks and near-axis pitch standard."""

from core import *
from process import num
from scipy.ndimage import maximum_filter


def run(a, v, m, p):
    grid = p.get("grid") is True
    h, w = a.shape
    if min(h, w) < 32 or a.size > 4096 * 4096:
        fail("Crop to a 32 px or wider field up to 16.8 megapixels.")
    if not grid:
        dx, dy = [num(p, k, None, 1e-9, 1e7, k) for k in ("dx", "dy")]
        ur = num(p, "scale_pct", 0, 0, 50, "Scale uncertainty (%)") / 100
    z = (a.astype(float) - a.mean()) * np.hanning(h)[:, None] * np.hanning(w)
    f = np.abs(np.fft.fftshift(np.fft.fft2(z)))
    cy, cx = h // 2, w // 2
    yy, xx = np.ogrid[-cy : h - cy, -cx : w - cx]
    valid = (xx**2 + yy**2 >= 16) & ((yy > 0) | ((yy == 0) & (xx > 0))) & (abs(xx) < cx - 1) & (abs(yy) < cy - 1)
    peak = valid & (maximum_filter(f, 5) == f) & (f > max(10 * np.median(f[valid]), f.max() * 0.025))
    iy, ix = np.nonzero(peak)
    view = cv2.cvtColor(cv2.normalize(np.log1p(f), None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U), cv2.COLOR_GRAY2BGR)
    rows = []
    stats = []
    axes = {}

    def shift(line):
        u, t, r = np.log(np.maximum(line, 1e-30))
        return 0.5 * (u - r) / (u - 2 * t + r) if u + r < 2 * t else 0

    for j in np.argsort(-f[iy, ix])[:128]:
        y, x = iy[j], ix[j]
        kx = (x - cx + shift(f[y, x - 1 : x + 2])) / w
        ky = (y - cy + shift(f[y - 1 : y + 2, x])) / h
        if grid:
            axis = "x" if abs(kx) > abs(ky) else "y"
            if axis in axes or min(abs(kx), abs(ky)) > 0.15 * max(abs(kx), abs(ky)):
                continue
            pitch = num(p, "pitch_" + axis, None, 0.001, 1e9, "Certified pitch")
            period = 1 / np.hypot(kx, ky)
            axes[axis] = np.array([kx, ky]) * period
            rows.append(dict(axis=axis, period_px=float(period), nm_per_px=float(pitch / period)))
        else:
            gx, gy = kx / dx, -ky / dy
            d = 1 / np.hypot(gx, gy)
            resolution = d * d * np.hypot(gx * d / (w * dx), gy * d / (h * dy))
            rows.append(
                dict(
                    rank=len(rows) + 1,
                    gx_nm_inv=float(gx),
                    gy_nm_inv=float(gy),
                    spacing_nm=float(d),
                    azimuth_deg=float(np.degrees(np.arctan2(gy, gx)) % 180),
                    bin_scale_nm=float(resolution),
                    scale_uncertainty_nm=float(d * ur),
                    relative_amplitude=float(f[y, x] / f.max()),
                )
            )
        for s in (-1, 1):
            cv2.circle(view, (int(cx + s * (x - cx)), int(cy + s * (y - cy))), max(3, w // 150), (35, 185, 255), 1)
        if len(rows) == (2 if grid else 12):
            break
    if not rows:
        fail("No clear periodic peak above background. Include at least four periods.")
    if grid:
        if len(axes) != 2:
            fail("Need two near-axis periodic directions; align the grid within 8 degrees.")
        rows.sort(key=lambda r: r["axis"])
        sx, sy = [r["nm_per_px"] for r in rows]
        title, value, unit = "X scale", sx, "nm/px"
        stats = [
            result("Y scale", sy, unit),
            result("Scale mismatch", 100 * (sy / sx - 1), "%"),
            result("Deviation from orthogonality", np.degrees(np.arcsin(np.clip(abs(axes["x"] @ axes["y"]), 0, 1))), "°"),
        ]
    else:
        title, value, unit = "Dominant fringe spacing", rows[0]["spacing_nm"], "nm"
        if len(rows) > 1:
            angle = abs(rows[0]["azimuth_deg"] - rows[1]["azimuth_deg"])
            stats = [result("Acute angle, first pair", min(angle, 180 - angle), "°")]
    return result(
        title,
        value,
        unit,
        kind="grid2d" if grid else "lattice",
        stats=stats,
        records=rows,
        illustration=png(cv2.resize(view, (min(w, 700), min(h, 700)), interpolation=cv2.INTER_AREA)),
        caption="Log FFT. Circles mark conjugate peak pairs. Horizontal and vertical scales may differ.",
        method="Whole-plane Hann window, log-parabolic peak refinement. Check harmonics and axes before use. "
        + (
            "Near-axis grid estimate, not a distortion correction."
            if grid
            else "Y points up. Bin scale is spectral resolution, not a confidence interval. Scale uncertainty excludes drift and distortion."
        ),
    )
