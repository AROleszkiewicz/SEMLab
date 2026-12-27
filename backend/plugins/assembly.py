"""Order in a nanocrystal monolayer: neighbour distances, surface gaps, bond-orientational order and g(r)."""

from core import *
from scipy.spatial import Delaunay, cKDTree
from plugins import colloids

ORDERED = 0.5  # mean |psi| above which a field is named square or hexagonal; dilute random fields score 0.2 to 0.4


def run(a, v, m, p):
    found = colloids.run(a, v, m, {**{k: x for k, x in p.items() if k != "_fields"}, "exclude_edge": False})
    rows = found["records"]
    if len(rows) < 12:
        fail("Order metrics need at least 12 particles in the field.")
    scale = m.get("pixel") or 1
    unit = rows[0]["unit"]
    xy = np.array([[r["x_px"], r["y_px"]] for r in rows]) * scale
    ecd = np.array([r["ecd"] for r in rows])
    h, w = (len(colloids.roi(v, m)) * scale, v.shape[1] * scale)
    tree = cKDTree(xy)
    dist, near = tree.query(xy, 2)
    nn, j = dist[:, 1], near[:, 1]
    spacing = float(np.median(nn))
    # Statistics use particles whose neighbourhood cannot be cut by the frame: farther than 1.5 spacings from every side.
    margin = 1.5 * spacing
    inner = (xy[:, 0] > margin) & (xy[:, 0] < w - margin) & (xy[:, 1] > margin) & (xy[:, 1] < h - margin) & ~np.array([r["border"] for r in rows])
    if inner.sum() < 6:
        fail("Too few particles away from the frame. Use a wider field.")
    gap = nn - (ecd + ecd[j]) / 2
    # Neighbours: Delaunay edges shorter than 1.4 median spacings, so second neighbours across a vacancy are not bonded.
    tri = Delaunay(xy)
    pairs = np.unique(np.sort(np.vstack([tri.simplices[:, [0, 1]], tri.simplices[:, [1, 2]], tri.simplices[:, [0, 2]]]), axis=1), axis=0)
    length = np.linalg.norm(xy[pairs[:, 0]] - xy[pairs[:, 1]], axis=1)
    pairs = pairs[length < 1.4 * spacing]
    n = len(xy)
    coord = np.bincount(pairs.ravel(), minlength=n)
    theta = np.arctan2(*(xy[pairs[:, 1]] - xy[pairs[:, 0]]).T[::-1])
    psi = {}
    for fold in (4, 6):
        z = np.zeros(n, complex)
        np.add.at(z, pairs[:, 0], np.exp(1j * fold * theta))
        np.add.at(z, pairs[:, 1], np.exp(1j * fold * (theta + np.pi)))
        psi[fold] = np.abs(z) / np.maximum(coord, fold)  # a site with missing neighbours cannot score as ordered
    for r, c, p4, p6, d, g, keep in zip(rows, coord, psi[4], psi[6], nn, gap, inner):
        r.update(neighbours=int(c), psi4=float(p4), psi6=float(p6), nearest_centre=float(d), nearest_gap=float(g), interior=bool(keep))
    # Pair correlation with the translation edge correction for a rectangular window.
    rmax = min(6 * spacing, min(h, w) / 3)
    bins = np.linspace(0, rmax, 61)
    ij = tree.query_pairs(rmax, output_type="ndarray")
    dxy = np.abs(xy[ij[:, 0]] - xy[ij[:, 1]])
    weight = 1 / ((w - dxy[:, 0]) * (h - dxy[:, 1]))
    sums, _ = np.histogram(np.hypot(*dxy.T), bins=bins, weights=weight)
    density = n / (w * h)
    ring = np.pi * (bins[1:] ** 2 - bins[:-1] ** 2)
    g_r = 2 * sums / (density**2 * ring)
    curve = [dict(r=float((bins[i] + bins[i + 1]) / 2), g=float(g_r[i])) for i in range(len(g_r))]
    p4, p6 = float(psi[4][inner].mean()), float(psi[6][inner].mean())
    kind = "square" if p4 > max(p6, ORDERED) else "hexagonal" if p6 > max(p4, ORDERED) else "no dominant order"
    stats = [
        result("Median nearest-centre distance", spacing, unit),
        result("Nearest-centre CV", 100 * float(nn[inner].std() / nn[inner].mean()), "%"),
        result("Median surface gap, ECD based", float(np.median(gap[inner])), unit),
        result("Mean |ψ4|", p4),
        result("Mean |ψ6|", p6),
        result("Mean neighbours", float(coord[inner].mean())),
        result("Four-neighbour fraction", 100 * float((coord[inner] == 4).mean()), "%"),
        result("Six-neighbour fraction", 100 * float((coord[inner] == 6).mean()), "%"),
        result("Number density", density * (1e6 if unit == "nm" else 1), "1/µm²" if unit == "nm" else "1/px²"),
        result("Projected coverage", 100 * float(sum(r["area"] for r in rows) / (w * h)), "%"),
        result("Interior particles used", int(inner.sum())),
        result("First g(r) peak", curve[int(np.argmax(g_r))]["r"], unit),
    ]
    return result(
        "Local order: " + kind,
        max(p4, p6),
        "|ψ|",
        kind="assembly",
        records=rows,
        curve=curve,
        stats=stats,
        overlay=found["overlay"],
        model=found["model"],
        method="Delaunay neighbours closer than 1.4 median nearest-centre distances. |ψn| is the modulus of the sum of exp(i·n·θ) over a particle's bonds divided by the larger of its bond count and n: 1 for a perfect n-fold site, "
        "below 1 where neighbours are missing, about 0.2 to 0.4 for dilute or random fields. A field is named square or hexagonal only above a mean of 0.5. Particles within 1.5 spacings of the frame act as neighbours only. "
        "The surface gap subtracts equivalent-circle radii, so it underestimates the face-to-face gap of aligned cubes by up to 13% of the edge: for cubes use centre distance minus the short box side. "
        "g(r) uses the translation edge correction. Detection errors (merged or missed particles) lower every order metric: check the outlines first.",
    )
