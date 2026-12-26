"""Pool diameters and fit number-weighted particle distributions."""

from core import *
from fieldwork import fields
from plugins import particles
from scipy.stats import lognorm, weibull_min, kstest


def run(a, v, m, p):
    rows, stats = [], []
    for n, x, y, z in fields(a, v, m, p):
        if bool(m.get("pixel")) != bool(z.get("pixel")) or (rows and not m.get("pixel")):
            fail("Calibrate every field before pooling.")
        r = particles.run(x, y, z, p)
        if not stats:
            first = r
        stats.append(result("Count: " + n, r["value"], "objects"))
        for q in r["particles"]:
            rows.append(
                dict(
                    field=n,
                    id=q["id"],
                    x_px=q["x"],
                    y_px=q["y"],
                    diameter=q["ecd"],
                    circularity=q["circularity"],
                    aspect=q["aspect_ratio"],
                    solidity=q["solidity"],
                    irregular=q["solidity"] < 0.9,
                )
            )
    if not rows:
        fail("No particles passed the size and border rules.")
    d = np.array([r["diameter"] for r in rows])
    unit = first["size_unit"]
    if d.min() <= 0:
        fail("Particle diameter too small at this calibration.")
    ds = np.sort(d)
    vol = np.cumsum(ds**3)
    for title, values in [
        ("Number", np.percentile(ds, [10, 50, 90])),
        ("Sphere volume", ds[np.searchsorted(vol, vol[-1] * np.array([0.1, 0.5, 0.9]))]),
    ]:
        stats.extend(result(f"{title} D{k}", val, unit) for k, val in zip([10, 50, 90], values))
        stats.append(result(title + " span", (values[2] - values[0]) / values[1]))
    if len(d) >= 5 and np.std(d) > 1e-6 * d.mean():
        for label, model in [("Lognormal", lognorm), ("Rosin-Rammler", weibull_min)]:
            shape, _, scale = model.fit(d, floc=0)
            stats += [
                result(label + " shape", shape),
                result(label + " scale", scale, unit),
                result(label + " KS distance", kstest(d, model.cdf, args=(shape, 0, scale)).statistic),
            ]
    stats.append(result("Solidity below 0.9", sum(r["irregular"] for r in rows)))
    counts, edges = np.histogram(d, bins=min(40, max(4, int(np.sqrt(len(d))))))
    return result(
        "Pooled particle count",
        len(d),
        "objects",
        kind="powders",
        records=rows,
        stats=stats,
        histogram=dict(counts=counts.tolist(), edges=edges.tolist(), unit=unit),
        overlay=first["overlay"],
        method=f"{len(list(fields(a, v, m, p)))} field(s); diameter in {unit}. First field overlay. Volume weights assume spheres (ECD cubed), not measured volumes. "
        "Fits by maximum likelihood on counts, KS descriptive only. Low solidity flags irregularity, not confirmed aggregation. "
        + first["method"],
    )
