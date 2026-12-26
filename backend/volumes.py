"""Bounded in-memory stack analysis, explicit acquisition mode."""

from core import *
import imports
from scipy import ndimage as ndi
from registration import align


def diffusion(mask, connected, z_ratio):
    """Unit diffusivity, Dirichlet end faces at voxel centres, insulating walls."""
    from scipy.sparse import coo_matrix, diags
    from scipy.sparse.linalg import cg

    if mask.size > 350000 or not 0.01 <= z_ratio <= 100 or len(mask) < 3:
        fail("Diffusion requires 3+ sections, ≤350,000 voxels and Z/XY spacing ratio 0.01–100.")
    if not connected.any():
        return dict(relative_diffusivity=0.0, tortuosity=None)
    index = np.full(mask.shape, -1, dtype=int)
    index[connected] = np.arange(connected.sum())
    starts, ends, weights = [], [], []
    for axis in range(3):
        grid = index.swapaxes(axis, 0)
        left, right = grid[:-1], grid[1:]
        ok = (left >= 0) & (right >= 0)
        starts.append(left[ok])
        ends.append(right[ok])
        weights.append(np.full(ok.sum(), 1 / z_ratio**2 if axis == 0 else 1.0))
    i, j, g = map(np.concatenate, (starts, ends, weights))
    n = int(connected.sum())
    adj = coo_matrix((np.r_[g, g], (np.r_[i, j], np.r_[j, i])), shape=(n, n)).tocsr()
    lap = diags(np.asarray(adj.sum(axis=1)).ravel()) - adj
    z = np.nonzero(connected)[0]
    inside = (z > 0) & (z < len(mask) - 1)
    c = (z == 0).astype(float)
    mat = lap[inside][:, inside]
    solution, status = cg(
        mat,
        -(lap @ c)[inside],
        x0=1 - z[inside] / (len(mask) - 1),
        M=diags(1 / mat.diagonal()),
        rtol=1e-9,
        maxiter=2500,
    )
    if status != 0:
        fail("Diffusion solver did not converge. Try a smaller volume.")
    c[inside] = solution
    rel = float((lap @ c)[z == 0].sum() * z_ratio**2 * (len(mask) - 1) / mask[0].size)
    if not np.isfinite(rel) or rel <= 0:
        fail("Unresolved through-plane flux.")
    return dict(relative_diffusivity=rel, tortuosity=float(mask.mean() / rel))


def analyse(st, threshold, time_series=False, correct=False, z_ratio=None):
    if not 2 <= len(st) <= 2000 or st.size > 16000000 or not np.isfinite(threshold):
        fail("Choose 2–2000 frames, ≤16 million voxels total, and a finite threshold.")
    sh = imports.register(st) if correct else [(0.0, 0.0, 1.0)] * len(st)
    if correct:
        dx, dy = np.array(sh)[:, :2].T
        h, w = st.shape[1:]
        l, r = int(np.ceil(max(0, -dx.min()))), w - int(np.ceil(max(0, dx.max())))
        t, b = int(np.ceil(max(0, -dy.min()))), h - int(np.ceil(max(0, dy.max())))
        if min(r - l, b - t) < 8:
            fail("Too little overlap after drift correction.")
        st = np.stack([align(s, x, y)[t:b, l:r] for s, (x, y, _) in zip(st, sh)])
    mask = st <= threshold
    rows = []
    for i, (s, (x, y, c)) in enumerate(zip(st, sh)):
        row = dict(
            frame=i + 1, mean=float(s.mean()), dark_pct=float(mask[i].mean() * 100), dx_px=float(x), dy_px=float(y)
        )
        if i and s.std() > 0 and st[i - 1].std() > 0:
            row["previous_correlation"] = float(np.corrcoef(st[i - 1].ravel(), s.ravel())[0, 1])
        rows.append(row)
    result = dict(records=rows, threshold=threshold, aligned=correct, shape=list(st.shape))
    if time_series:
        pairs = [r for r in rows if "previous_correlation" in r]
        if pairs:
            result["lowest"] = min(pairs, key=lambda r: r["previous_correlation"])
    else:
        lab, n = ndi.label(mask)
        ids = np.intersect1d(lab[0], lab[-1])
        spanning = int(np.bincount(lab.ravel())[ids[ids > 0]].sum())
        if z_ratio is not None:
            result.update(diffusion(mask, np.isin(lab, ids[ids > 0]), float(z_ratio)))

        def preview(z):
            return png(cv2.normalize(z, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U))

        result.update(
            volume_pct=float(100 * mask.mean()),
            through_pct=100 * spanning / mask.size,
            components=int(n),
            xz=preview(st[:, st.shape[1] // 2, :]),
            yz=preview(st[:, :, st.shape[2] // 2]),
        )
    return result


def mosaic(left, right, overlap, vertical=False):
    """Two adjacent tiles. Locate an inner strip by normalized cross correlation."""
    if vertical:
        left, right = left.T, right.T
    h, w = left.shape
    if right.shape != left.shape or not 10 <= overlap <= 75 or min(h, w) < 64 or 3 * left.size > 16000000:
        fail("Choose equal tiles, at least 64 px per side, ≤5.3 MP each, with 10–75% overlap.")
    strip = max(5, int(w * overlap / 200))
    margin = h // 8
    template = right[margin:-margin, :strip].astype(np.float32)
    if template.std() < 1e-6:
        fail("No texture in overlap.")
    start = int(w * (1 - overlap / 100))
    lo, hi = max(1, start - strip // 2), min(w, start + strip + strip // 2)
    scores = cv2.matchTemplate(left[:, lo:hi].astype(np.float32), template, cv2.TM_CCOEFF_NORMED)
    _, score, _, (x, y) = cv2.minMaxLoc(scores)
    if score < 0.65:
        fail("Poor overlap. Check tile order and overlap estimate.")
    x += lo
    y -= margin
    # Keep shared rows only, avoiding fabricated pixels at the top and bottom.
    l = left[max(0, y) : h + min(0, y)]
    r = right[max(0, -y) : h - max(0, y)]
    blend = np.linspace(0, 1, w - x, dtype=np.float32)
    joint = l[:, x:] * (1 - blend) + r[:, : w - x] * blend
    out = np.hstack((l[:, :x], joint, r[:, w - x :])).astype(np.float32)
    return (out.T if vertical else out), dict(dx=y if vertical else x, dy=x if vertical else y, score=score)
