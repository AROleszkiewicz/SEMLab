"""Phase and pore fractions with equal field weighting."""

from core import *
from fieldwork import fields, layer, number, roi
from scipy.stats import t
from skimage.segmentation import clear_border


def run(a, v, m, p):
    lo = number(p, "low", 0, 0, 255)
    hi = number(p, "high", 100, lo, 255)
    step = int(number(p, "spacing", 20, 1, 2000))
    rows = []
    for n, _, view, meta in fields(a, v, m, p):
        x = roi(view, meta)
        mask = (x >= lo) & (x <= hi)
        if p.get("exclude_edge"):
            mask = clear_border(mask)
        grid = mask[step // 2 :: step, step // 2 :: step]
        if not grid.size:
            fail("Reduce the grid spacing for this field.")
        if not rows:
            overlay = layer(v, mask)
        rows.append(
            dict(
                field=n,
                area_pct=float(mask.mean() * 100),
                point_pct=float(grid.mean() * 100),
                hits=int(grid.sum()),
                points=int(grid.size),
            )
        )
    stats = [result("Fields", len(rows))]
    for k, title in [("area_pct", "Area"), ("point_pct", "Point count")]:
        x = np.array([r[k] for r in rows])
        stats.append(result(title, x.mean(), "%"))
        if len(x) > 1:
            delta = t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))
            stats += [
                result(title + " lower 95%", max(0, x.mean() - delta), "%"),
                result(title + " upper 95%", min(100, x.mean() + delta), "%"),
            ]
    return result(
        "Selected area fraction",
        stats[1]["value"],
        "%",
        kind="fractions",
        stats=stats,
        records=rows,
        overlay=overlay,
        method=f"Inclusive display grey {lo:g} to {hi:g}; grid every {step} px, half-step origin. "
        f"Border objects {'removed from numerator' if p.get('exclude_edge') else 'included'}. Equal field weights; Student t intervals require independent fields. "
        "Overlay shows first field. Verify oxide, pull-out and pore assignments manually. Not a certified volume estimate.",
    )
