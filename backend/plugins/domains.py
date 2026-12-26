"""Two-level domain patterns (MFM phase, PFM, Kerr, Lorentz TEM): fractions, widths and the dominant period."""

from core import *
from process import num


def chords(mask):
    """Lengths of complete runs along rows, both phases, runs touching the border dropped."""
    out = []
    for row in mask:
        edges = np.flatnonzero(np.diff(row.astype(np.int8)))
        out.extend(np.diff(edges).tolist())
    return np.asarray(out, float)


def run(a, v, m, p):
    if min(a.shape) < 32 or a.size > 4096 * 4096:
        fail("Use a field at least 32 pixels per side and at most 16.8 megapixels.")
    dx = num(p, "dx", m.get("pixel"), 1e-9, 1e9, "Pixel size")
    z = a.astype(float)
    h, w = z.shape
    level = p.get("level", "plane")
    y, x = np.mgrid[:h, :w]
    if level == "plane":
        coef = np.linalg.lstsq(np.c_[np.ones(z.size), x.ravel(), y.ravel()], z.ravel(), rcond=None)[0]
        z = z - coef[0] - coef[1] * x - coef[2] * y
    elif level == "rows":
        z = z - np.median(z, axis=1)[:, None]
    elif level != "none":
        fail("Unknown levelling method.")
    smooth = num(p, "smooth_px", 1, 0, 50, "Smoothing")
    zs = cv2.GaussianBlur(z, (0, 0), smooth) if smooth else z
    cut = p.get("cut", "otsu")
    if cut == "otsu":
        lo, hi = np.percentile(zs, [0.5, 99.5])
        if hi <= lo:
            fail("The image has no contrast.")
        q = np.clip((zs - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
        t, _ = cv2.threshold(q, 0, 255, cv2.THRESH_OTSU)
        threshold = lo + (t + 0.5) / 255 * (hi - lo)
    elif cut == "median":
        threshold = float(np.median(zs))
    else:
        fail("Unknown threshold rule.")
    up = zs > threshold
    frac = float(up.mean())
    if not 0.005 < frac < 0.995:
        fail("Only one level found. Check levelling, smoothing and contrast.")
    cx, cy = chords(up), chords(up.T)
    if len(cx) + len(cy) < 8:
        fail("Too few complete domains inside the field.")
    # Wall length by Crofton: crossings per unit test-line length over four directions (0, 45, 90, 135°), times π/2.
    u = up.astype(np.int8)
    per_px = [np.abs(np.diff(u, axis=1)).mean(), np.abs(np.diff(u, axis=0)).mean(), np.abs(u[1:, 1:] - u[:-1, :-1]).mean() / np.sqrt(2), np.abs(u[1:, :-1] - u[:-1, 1:]).mean() / np.sqrt(2)]
    wall = np.pi / 2 * float(np.mean(per_px)) / dx
    # Radial power spectrum of the levelled signal with a Hann window; the peak gives the dominant period.
    win = np.hanning(h)[:, None] * np.hanning(w)[None, :]
    power = np.abs(np.fft.fftshift(np.fft.fft2((z - z.mean()) * win))) ** 2
    fy = np.fft.fftshift(np.fft.fftfreq(h))[:, None]
    fx = np.fft.fftshift(np.fft.fftfreq(w))[None, :]
    f = np.hypot(fx, fy)
    n = min(h, w)
    k = np.rint(f * n).astype(int)
    keep = k < n // 2
    radial = np.bincount(k[keep], weights=power[keep]) / np.maximum(1, np.bincount(k[keep]))
    low = 2
    weighted = radial * np.arange(len(radial))
    peak = low + int(np.argmax(weighted[low:]))
    period = n * dx / peak
    sharp = float(weighted[peak] / np.median(weighted[low:]))
    # Orientation: second moments of spectral power within an octave of the peak.
    ring = (k > peak * 0.7) & (k < peak * 1.4)
    wgt = power[ring]
    ux, uy = (fx + 0 * fy)[ring], (fy + 0 * fx)[ring]
    q11, q22, q12 = (wgt * ux * ux).sum(), (wgt * uy * uy).sum(), (wgt * ux * uy).sum()
    aniso = float(np.hypot(q11 - q22, 2 * q12) / max(q11 + q22, 1e-300))
    normal = float(np.degrees(0.5 * np.arctan2(2 * q12, q11 - q22))) % 180
    rows = [dict(frequency_per_um=i / (n * dx) * 1e3, period_nm=n * dx / i, power_x_frequency=float(weighted[i])) for i in range(low, len(radial))]
    stats = [
        result("Bright fraction", 100 * frac, "%"),
        result("Net contrast imbalance", 2 * frac - 1),
        result("Mean width along X", cx.mean() * dx if len(cx) else 0, "nm"),
        result("Mean width along Y", cy.mean() * dx if len(cy) else 0, "nm"),
        result("Median width, both axes", float(np.median(np.r_[cx, cy])) * dx, "nm"),
        result("Wall length per area", wall * 1e3, "1/µm"),
        result("Stripe-equivalent width, 1/(wall density)", 1 / wall, "nm"),
        result("Spectral peak over median", sharp),
        result("Spectral anisotropy (0 to 1)", aniso),
        result("Wave-vector direction", normal, "°"),
        result("Complete chords", len(cx) + len(cy)),
    ]
    thumb = cv2.resize(up.astype(np.uint8) * 255, (min(w, 640), min(h, 640)), interpolation=cv2.INTER_NEAREST)
    return result(
        "Dominant period",
        period,
        "nm",
        kind="domains",
        records=rows,
        stats=stats,
        illustration=png(thumb),
        caption=f"Two-level map used for widths: white is above {threshold:.5g} native units after levelling.",
        method=f"Levelling: {level}. Gaussian σ {smooth:g} px before a {cut} threshold. Widths are complete chords along rows and columns; walls by Crofton crossings. "
        f"Period from the peak of frequency-weighted radial power, Hann window, resolution one cycle per {n} px. "
        "A peak-over-median below about 5 means no well-defined period. MFM contrast is the stray-field gradient blurred by the tip and lift height: "
        "widths near the lift height are overestimated and in-plane magnetisation shows walls, not domains.",
    )
