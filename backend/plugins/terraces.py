"""Discrete height levels on a native AFM plane: vicinal oxide terraces and layered flakes."""

from core import *
from process import num
from scipy.signal import find_peaks
from plugins import afm


def facet(z, dx, dy):
    """Slopes of the most common facet: the median of the local gradients, so minority step edges do not tilt it."""
    return float(np.median(np.diff(z, axis=1))) / dx, float(np.median(np.diff(z, axis=0))) / dy


def levels(z, width):
    """Histogram peaks at least a fifth of the strongest, closest pairs merged. Returns centres and a bin size."""
    lo, hi = np.percentile(z, [0.2, 99.8])
    bins = int(np.clip((hi - lo) / max(width / 12, 1e-12), 24, 4000))
    counts, edges = np.histogram(z, bins=bins, range=(lo, hi))
    smooth = np.convolve(counts, np.hanning(9) / np.hanning(9).sum(), "same")
    step = (hi - lo) / bins
    peaks, _ = find_peaks(np.r_[0, smooth, 0], height=0.04 * smooth.max(), prominence=0.03 * smooth.max(), distance=max(1, int(0.4 * width / step)))
    centres = edges[peaks - 1] + step / 2
    return centres, counts, edges


def run(a, v, m, p):
    p = dict(p, task="texture", level="none")
    z, dx, dy, _, _ = afm.surface(a, p)
    h, w = z.shape
    task = p.get("mode", "terraces")
    if task not in ("terraces", "flakes"):
        fail("Unknown level analysis.")
    unit_cell = num(p, "unit_nm", 0.3905, 1e-4, 1e4, "Expected step or layer height")
    y, x = np.mgrid[:h, :w]
    X, Y = x * dx, y * dy
    if task == "terraces":
        sx, sy = facet(z, dx, dy)
        flat = z - sx * X - sy * Y
        flat -= np.median(flat)
        # The staircase that remains after facet levelling climbs along the miscut direction.
        design = np.c_[np.ones(z.size), X.ravel(), Y.ravel()]
        _, mx, my = np.linalg.lstsq(design, flat.ravel(), rcond=None)[0]
        slope = float(np.hypot(mx, my))
        if slope < 1e-9:
            fail("No staircase found after facet levelling. Use the roughness mode for a single terrace.")
        # Step height: the period for which heights are most tightly bunched, searched from 0.4 to 2.6 expected units.
        trial = unit_cell * np.linspace(0.4, 2.6, 881)
        pick = np.s_[:: max(1, flat.size // 60000)]
        for _ in range(4):
            sample = flat.ravel()[pick]
            order = np.abs(np.exp(2j * np.pi * sample[None, :] / trial[:, None]).mean(1))
            best = int(order.argmax())
            step, coherence = float(trial[best]), float(order[best])
            phase = np.angle(np.exp(2j * np.pi * sample / step).mean()) * step / (2 * np.pi)
            index = np.rint((flat - phase) / step)
            residual = flat - phase - index * step
            # Upward steps bias the median gradient slightly: remove any tilt left inside the terraces and repeat.
            on = np.abs(residual.ravel()) < 0.3 * step
            tilt = np.linalg.lstsq(np.c_[np.ones(on.sum()), X.ravel()[on], Y.ravel()[on], index.ravel()[on]], residual.ravel()[on], rcond=None)[0]
            flat = flat - tilt[1] * X - tilt[2] * Y
        mx, my = np.linalg.lstsq(design, flat.ravel(), rcond=None)[0][1:]
        slope = float(np.hypot(mx, my))
        centres, counts, edges = levels(flat, step)
        interior = np.abs(residual) < 0.25 * step
        miscut = float(np.degrees(np.arctan(slope)))
        rows = [dict(height_nm=float((edges[i] + edges[i + 1]) / 2), pixels=int(c)) for i, c in enumerate(counts)]
        stats = [
            result("Step in expected units", step / unit_cell),
            result("Height bunching (0 to 1)", coherence),
            result("Miscut", miscut, "°"),
            result("Mean terrace width", step / slope, "nm"),
            result("Uphill azimuth", float(np.degrees(np.arctan2(my, mx))) % 360, "°"),
            result("Levels in field", int(np.ptp(index[interior])) + 1 if interior.any() else 0),
            result("Histogram peaks", len(centres)),
            result("On-terrace Sq", float(residual[interior].std()) if interior.any() else 0, "nm"),
            result("Pixels within a quarter step of a level", 100 * float(interior.mean()), "%"),
        ]
        note = (
            f"Facet levelling by median gradient. Step is the period from {trial[0]:.4g} to {trial[-1]:.4g} nm that bunches heights most tightly; "
            "a harmonic of the true step can win on noisy scans, so compare with the histogram. Miscut assumes equal X, Y and Z calibration quality. "
            "Bunching below about 0.5 means the terraces are not resolved."
        )
        shown, title, value, unit = index - index.min(), "Step height", step, "nm"
    else:
        # Facet levelling first (substrate and flake tops share one tilt), then a plane through the substrate level only.
        sx, sy = facet(z, dx, dy)
        flat = z - sx * X - sy * Y
        flat -= np.median(flat)
        for _ in range(3):
            centres, counts, edges = levels(flat, unit_cell)
            if not len(centres):
                fail("No height plateau found. Check the Z scale and the layer thickness.")
            mids = (edges[:-1] + edges[1:]) / 2
            weight = [counts[np.abs(mids - c) < unit_cell / 2].sum() for c in centres]
            base = centres[int(np.argmax(weight))] if p.get("substrate", "largest") == "largest" else centres[0]
            on = np.abs(flat - base) < 0.5 * unit_cell
            if on.sum() < 50:
                fail("Too little bare substrate to level on.")
            coef = np.linalg.lstsq(np.c_[np.ones(on.sum()), X[on], Y[on]], flat[on], rcond=None)[0]
            flat = flat - coef[0] - coef[1] * X - coef[2] * Y
        centres, counts, edges = levels(flat, unit_cell)
        offset = num(p, "offset_nm", 0, -100, 100, "First-layer offset")
        mids = (edges[:-1] + edges[1:]) / 2
        rows = []
        for c in centres:
            sel = np.abs(flat - c) < 0.5 * unit_cell
            layers = 0 if abs(c) < 0.5 * unit_cell else max(1, int(np.rint((c - offset) / unit_cell)))
            rows.append(
                dict(
                    plateau_nm=float(np.median(flat[sel])) if sel.any() else float(c),
                    sd_nm=float(flat[sel].std()) if sel.any() else None,
                    area_pct=100 * float(sel.mean()),
                    area_um2=float(sel.sum() * dx * dy * 1e-6),
                    layers=layers,
                    layers_exact=(c - offset) / unit_cell if layers else 0,
                )
            )
        rows.sort(key=lambda r: r["plateau_nm"])
        above = [r for r in rows if r["layers"]]
        if not above:
            fail("Only the substrate level was found. Check the Z scale, the layer thickness or crop closer to the flake.")
        stats = [result("Plateaus above substrate", len(above)), result("Substrate Sq", float(flat[np.abs(flat) < 0.5 * unit_cell].std()), "nm"), result("Flake coverage", sum(r["area_pct"] for r in above), "%")]
        stats += [result(f"{r['layers']} layer plateau", r["plateau_nm"], "nm") for r in above[:8]]
        note = (
            f"Plane fitted to the substrate level only. Layers = (height − {offset:g} nm) / {unit_cell:g} nm, rounded. "
            "Tapping-mode heights of the first layer on oxide often exceed the crystal spacing through adsorbates and tip-sample interaction: "
            "confirm with Raman, optical contrast or a folded edge, and set the first-layer offset from a known monolayer."
        )
        thickest = max(above, key=lambda r: r["area_pct"])
        shown, title, value, unit = np.clip(np.rint((flat - offset * (flat > 0.5 * unit_cell)) / unit_cell), 0, None), "Dominant flake height", thickest["plateau_nm"], "nm"
    thumb = cv2.resize(np.float32(shown), (min(w, 640), min(h, 640)), interpolation=cv2.INTER_NEAREST)
    image = png(cv2.applyColorMap(cv2.normalize(thumb, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U), cv2.COLORMAP_VIRIDIS))
    return result(
        title,
        value,
        unit,
        kind="terraces" if task == "terraces" else "flakes",
        records=rows,
        curve=[dict(height_nm=float((edges[i] + edges[i + 1]) / 2), pixels=int(c)) for i, c in enumerate(counts)],
        stats=stats,
        illustration=image,
        caption=f"Level index, purple (lowest) to yellow. Scan {dx * w:g} × {dy * h:g} nm.",
        method=f"Native heights × {p['dz']} nm/unit. " + note + " No tip deconvolution. Verify Z calibration on a step standard.",
    )
