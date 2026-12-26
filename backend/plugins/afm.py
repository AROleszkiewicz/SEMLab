"""Quantitative AFM on a native height plane, never on the 8-bit display."""

from core import *
from process import num
from scipy import ndimage


def surface(a, p):
    if p.get("height_confirmed") is not True:
        fail("Confirm that this is a numerical height plane, not a colour rendering or screenshot.")
    if min(a.shape) < 12 or a.size > 4096 * 4096:
        fail("Use a height field at least 12 pixels per side and at most 16.8 megapixels.")
    dx, dy, dz = [num(p, k, None, 1e-12, 1e9, k) for k in ("dx", "dy", "dz")]
    h, w = a.shape
    x = np.linspace(-1, 1, w)[None, :]
    y = np.linspace(-1, 1, h)[:, None]
    z = a.astype(float) * dz
    if not np.isfinite(z).all() or abs(z).max() > 1e15:
        fail("Invalid height range.")
    mode = p.get("task", "texture")
    level = p.get("level", "plane")
    stats = []
    if mode == "step":
        l = num(p, "left", 35, 5, 90, "Left plateau end") * 0.01
        r = num(p, "right", 65, 10, 95, "Right plateau start") * 0.01
        i, j = int(w * l), int(w * r)
        if i >= j or min(i, w - j) < 3:
            fail("Select two separated plateaus at least three columns wide.")
        # Regression on column means is equivalent to joint least squares on this rectangular field.
        keep = np.r_[0:i, j:w]
        design = np.c_[np.ones(len(keep)), x[0, keep], keep >= j]
        intercept, slope, step = np.linalg.lstsq(design, z[:, keep].mean(0), rcond=None)[0]
        sy = (z[:, keep].mean(1) @ y[:, 0]) / (y[:, 0] @ y[:, 0])
        z -= intercept + slope * x + sy * y
        line = z[:, j:].mean(1) - z[:, :i].mean(1)
        stats = [result("Left Sq", z[:, :i].std(), "nm"), result("Right Sq", z[:, j:].std(), "nm"), result("Row step SD", line.std(ddof=1), "nm")]
        level = "shared plane, right minus left; edge gap excluded from fit"
    elif level == "plane":
        z -= z.mean() + (z.mean(0) @ x[0]) / (x[0] @ x[0]) * x + (z.mean(1) @ y[:, 0]) / (y[:, 0] @ y[:, 0]) * y
    elif level == "rows":
        z -= np.median(z, axis=1)[:, None]
    elif level != "none":
        fail("Unknown levelling method.")
    return z, dx, dy, stats, level


def run(a, v, m, p):
    z, dx, dy, stats, level = surface(a, p)
    h, w = z.shape
    task = p.get("task", "texture")
    q = z - z.mean()
    sq = float(q.std())
    title, value, unit = "Areal Sq", sq, "nm"
    if task == "step":
        i = int(w * (float(p.get("left", 35)) * 0.01))
        j = int(w * (float(p.get("right", 65)) * 0.01))
        title, value = "Signed step", z[:, j:].mean() - z[:, :i].mean()
    rows = [dict(x_nm=i * dx, mean_nm=float(f), centre_nm=float(z[h // 2, i])) for i, f in enumerate(z.mean(0))]
    if task == "trace":
        if "_ref" not in p or p["_ref"][0].shape != a.shape:
            fail("Use an aligned retrace with identical dimensions and height units.")
        other = surface(p["_ref"][0], p)[0]
        if p.get("reverse"):
            other = other[:, ::-1]
        title, value = "Trace/retrace RMS difference", np.sqrt(np.mean((z - other) ** 2))
        stats.append(result("Mean signed difference", (z - other).mean(), "nm"))
        for row, val in zip(rows, other.mean(0)):
            row["retrace_nm"] = float(val)
    if task == "islands":
        base = num(p, "base", 0, -1e12, 1e12, "Height cutoff")
        sign = -1 if p.get("pits") else 1
        rel = sign * (z - base)
        lab, n = ndimage.label(rel > 0)
        if n > 20000:
            fail("Over 20,000 regions. Crop or revise the height cutoff.")
        areas = np.bincount(lab.ravel())
        volumes = np.bincount(lab.ravel(), weights=rel.ravel())
        peaks = ndimage.maximum(rel, lab, np.arange(1, n + 1)) if n else []
        rows = [dict(id=i, area_nm2=float(areas[i] * dx * dy), volume_nm3=float(volumes[i] * dx * dy), excursion_nm=float(peaks[i - 1])) for i in range(1, n + 1)]
        title, value, unit = "Pits" if sign < 0 else "Islands", n, "objects"
        level += "; four-connected, includes boundaries; volume relative to cutoff, no tip correction"
    stats.extend(
        [
            result("Scan X", dx * w, "nm"),
            result("Scan Y", dy * h, "nm"),
            result("Sa", abs(q).mean(), "nm"),
            result("Sq", sq, "nm"),
            result("Sz", np.ptp(z), "nm"),
            result("Centre row Ra", abs(z[h // 2] - z[h // 2].mean()).mean(), "nm"),
            result("Centre row Rq", z[h // 2].std(), "nm"),
        ]
    )
    if sq > 1e-12:
        stats.extend([result("Ssk", np.mean((q / sq) ** 3)), result("Sku", np.mean((q / sq) ** 4))])
    thumb = cv2.resize(z, (min(w, 640), min(h, 640)), interpolation=cv2.INTER_AREA)
    image = png(cv2.applyColorMap(cv2.normalize(thumb, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U), cv2.COLORMAP_VIRIDIS))
    return result(
        title,
        value,
        unit,
        kind="afm_" + task,
        records=rows,
        stats=stats,
        illustration=image,
        caption=f"Height preview, purple to yellow: {thumb.min():.5g} to {thumb.max():.5g} nm. Scan {dx * w:g} × {dy * h:g} nm.",
        method=f"Native heights × {p['dz']} nm/unit. Levelling: {level}. Whole-field statistics include any steps. No spatial filtering. Verify Z calibration independently.",
    )
