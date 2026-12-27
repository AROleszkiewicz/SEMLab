"""Exploratory decomposition of registered elemental channels."""

from core import *
from fieldwork import number, roi
from sklearn.decomposition import NMF, PCA


def run(a, v, m, p):
    maps = p.get("_maps") or []
    if not 2 <= len(maps) <= 8 or len(set(n for n, x in maps)) != len(maps):
        fail("Choose 2 to 8 distinct, registered element maps.")
    k = int(number(p, "components", 2, 2, len(maps)))
    h, w = roi(v, m).shape
    if h * w > 4000000:
        fail("Crop to four megapixels or less.")
    channels = []
    for n, x in maps:
        if x.shape not in (v.shape, (h, w)):
            fail("Register the maps onto the SEM pixel grid first.")
        z = x[:h].astype(np.float32)
        if z.min() < 0 or np.ptp(z) == 0:
            fail("Each channel needs varying nonnegative intensities.")
        channels.append(z / z.max())
    data = np.stack(channels, -1).reshape(-1, len(maps))
    sample = data[np.random.default_rng(4).choice(len(data), min(len(data), 30000), replace=False)]
    if np.linalg.matrix_rank(sample) < k:
        fail("Insufficient independent signal. Reduce component count.")
    pc = PCA().fit(sample)
    model = NMF(n_components=k, init="nndsvda", random_state=0, max_iter=400, tol=1e-4).fit(sample)
    norms = model.components_.sum(axis=1)
    scores = np.concatenate([model.transform(x) * norms for x in np.array_split(data, max(1, len(data) // 50000))])
    valid = scores.sum(1) > 0
    labels = scores.argmax(1)
    pal = np.array(
        [
            [255, 156, 28],
            [36, 150, 255],
            [110, 205, 70],
            [210, 60, 195],
            [40, 215, 220],
            [70, 70, 245],
            [220, 218, 70],
            [170, 90, 120],
        ],
        np.uint8,
    )
    out = np.zeros((*v.shape, 4), np.uint8)
    out[:h, :, :3] = pal[labels].reshape(h, w, 3)
    out[:h, :, 3] = valid.reshape(h, w) * 165
    stats = [result(f"PC {i + 1} variance", 100 * f, "%") for i, f in enumerate(pc.explained_variance_ratio_)]
    stats.append(result("Unassigned", 100 * (~valid).mean(), "%"))
    rows = []
    for i in range(k):
        stats.append(result(f"Component {i + 1} area", 100 * ((labels == i) & valid).mean(), "%"))
        for (n, _), weight in zip(maps, model.components_[i] / max(norms[i], 1e-12)):
            rows.append(dict(component=i + 1, channel=n, relative_weight=float(weight)))
    return result(
        "Element map components",
        k,
        "components",
        kind="unmix",
        records=rows,
        stats=stats,
        overlay=png(out),
        legend=["#%02x%02x%02x" % tuple(c[::-1]) for c in pal[:k]],
        method="PCA and NMF on up to 30,000 pixels; channel maxima scaled to one. Dominant L1-normalized component contribution per pixel. Zero signal unassigned. Components are relative patterns, not chemical identities or concentrations.",
    )
