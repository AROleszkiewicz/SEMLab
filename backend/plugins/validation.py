"""Independent binary field comparison, with one-to-one object matches."""

from core import *
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from fieldwork import number


def run(a, v, m, p):
    if "_ref" not in p or p.get("image") == p.get("reference"):
        fail("Select a separate hand-labelled reference mask.")
    ref = p["_ref"][0]
    if a.shape != ref.shape or a.size > 4_000_000:
        fail("Use registered binary masks of identical shape, up to 4 MP.")
    if any(np.unique(t).size > 2 or np.min(t) < 0 or (np.min(t) > 0 and np.ptp(t) > 0) for t in (a, ref)):
        fail("Use zero background and one positive foreground value per mask.")
    pred, truth = a > 0, ref > 0
    if not truth.any():
        fail("The reference needs foreground pixels.")
    tp = int((pred & truth).sum())
    fp = int((pred & ~truth).sum())
    fn = int((~pred & truth).sum())
    x, n = ndimage.label(pred, np.ones((3, 3)))
    y, k = ndimage.label(truth, np.ones((3, 3)))
    if max(n, k) > 100000:
        fail("Too many objects, crop the field.")
    keys, hits = np.unique(x.astype(np.int64) * (k + 1) + y, return_counts=True)
    i, j = np.divmod(keys, k + 1)
    bound = number(p, "iou", 0.5, 0.01, 1)
    use = (i > 0) & (j > 0) & (hits >= bound * (np.bincount(x.ravel())[i] + np.bincount(y.ravel())[j] - hits))
    graph = coo_matrix((np.ones(use.sum()), (i[use] - 1, j[use] - 1)), shape=(n, k)).tocsr()
    matches = int(np.sum(maximum_bipartite_matching(graph, perm_type="column") >= 0)) if n else 0
    layer = np.zeros((*a.shape, 4), np.uint8)
    layer[pred & truth] = (92, 190, 65, 155)
    layer[pred & ~truth] = (25, 92, 235, 200)
    layer[truth & ~pred] = (230, 155, 30, 200)
    return result(
        "Pixel Dice",
        2 * tp / (2 * tp + fp + fn),
        kind="validation",
        overlay=png(layer),
        stats=[result("Pixel IoU", tp / (tp + fp + fn)), result("Object F1", 2 * matches / (n + k)), result("Count bias", n - k), result("Area bias", 100 * (fp - fn) / a.size, "percentage points")],
        records=[dict(true_positive_px=tp, false_positive_px=fp, false_negative_px=fn, objects=n, reference=k, matched=matches)],
        method=f"Green agreement, orange extra, blue missed. 8-connected components including borders. One-to-one matching at IoU ≥ {bound:g}. This field only; use held-out annotations.",
    )
