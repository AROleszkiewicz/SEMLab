"""Discrete height levels on a native AFM plane: vicinal oxide terraces and layered flakes."""

import warnings

from core import *
from process import num
from scipy.linalg import solveh_banded
from scipy.signal import find_peaks
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import breadth_first_order, minimum_spanning_tree
from plugins import afm


TERMS = ((0, 0), (1, 0), (0, 1), (2, 0), (1, 1), (0, 2), (3, 0), (2, 1), (1, 2), (0, 3))  # powers of the column and the row coordinate: offset, tilt, bow, cubic
RESOLVED = 0.6  # height bunching below which no step height is reported
STREAK = 1.5  # a scan line is left out when its distance from the levels (rms) exceeds this many times that of the typical line
UNSETTLED = 0.10  # uncertainty within the scan, as a share of the step, above which no step height is reported


def noise(z):
    """White noise per pixel from the differences of neighbours along the fast axis that lie on one terrace.

    Differences that straddle a step form a population of their own. The width of the main one is found by clipping repeatedly at
    two standard deviations around its peak, so a densely stepped surface does not inflate the estimate. A tilt only moves the peak.
    """
    z = z[:: max(1, z.size // 2_000_000)]
    d = (z[:, 1:] - z[:, :-1]).ravel()
    centre = float(np.median(d))
    width = 1.4826 * float(np.median(np.abs(d - centre)))
    if width <= 0:
        return 0.0
    counts, edges = np.histogram(d, bins=64, range=(centre - 8 * width, centre + 8 * width))
    peak = int(np.convolve(counts, [1, 2, 1], "same").argmax())
    centre = float(edges[peak] + edges[peak + 1]) / 2
    for _ in range(30):
        near = d[np.abs(d - centre) < 2 * width]
        if len(near) < 20:
            break
        # A normal distribution cut at two standard deviations keeps 0.8796 of its width.
        centre, last, width = float(near.mean()), width, float(near.std()) / 0.8796
        if abs(width - last) < 1e-3 * last:
            break
    return width / 2**0.5


def scanlines(z):
    """Offset of every scan line against the one before it, and how much these offsets scatter.

    The offset is the median of the pixel differences between the two rows (the 'median of differences' row alignment of Gwyddion),
    so a step that crosses the pair moves it little, and subtracting the running total makes the most common slope along the slow axis zero.
    The scatter comes from second differences of the offsets, so a tilt or a slow drift does not count as line noise.
    """
    last = len(z) - 1
    jump = np.concatenate([np.median(z[i + 1 : min(i + 512, last) + 1] - z[i : min(i + 512, last)], axis=1) for i in range(0, last, 512)])
    second = np.diff(jump)
    scatter = 1.4826 * float(np.median(np.abs(second - np.median(second))))
    if len(second) > 20:
        # Heights stored in coarse steps make half of the offsets tie, and the median deviation then collapses although the lines are ragged.
        # The standard deviation of the central 90 % cannot collapse that way; for a normal distribution it is 0.7894 of the full one.
        low, high = np.percentile(second, [5, 95])
        middle = float(second[(second >= low) & (second <= high)].std()) / 0.7894
        if scatter < 0.2 * middle:
            scatter = middle
    return jump, scatter / 6**0.5


def calm(z, sigma, unit):
    """Median-filtered heights for the level assignment when the pixel noise is a sizeable part of a step. Returns them and the window.

    A median keeps a straight step edge sharp, so a pixel still falls on one level or the next; a mean would smear the edge over the window.
    """
    k = 5 if sigma > 0.1 * unit else 3 if sigma > 0.04 * unit else 0
    if not k:
        return z, 0
    centre = float(z.mean())
    return cv2.medianBlur(np.float32(z - centre), k).astype(float) + centre, k


def fit(target, u, v, mask=None, extra=None, degree=1, spread=False):
    """Least squares of target on a polynomial in u (one value per column) and v (one per row) and optionally one more image-sized regressor.

    `mask` selects or weights the pixels. The normal equations are accumulated from row and column totals, so no matrix with a row per pixel
    is built. u and v should be centred and of order one. Returns the coefficients in the order of TERMS (three for degree 1, six for degree 2, ten for degree 3),
    then the one of the extra regressor; with `spread` also their standard errors for independent pixel noise.
    """
    terms = TERMS[: (3, 6, 10)[degree - 1]]
    m = np.ones(target.shape) if mask is None else mask.astype(float)
    pu, pv = [u**i for i in range(2 * degree + 1)], [v**i for i in range(2 * degree + 1)]
    mu = [m @ q for q in pu]
    t = target * m
    tu = [t @ q for q in pu[: degree + 1]]
    lhs = [[float(pv[b + d] @ mu[a + c]) for c, d in terms] for a, b in terms]
    rhs = [float(pv[b] @ tu[a]) for a, b in terms]
    if extra is not None:
        e = extra * m
        eu = [e @ q for q in pu[: degree + 1]]
        column = [float(pv[b] @ eu[a]) for a, b in terms]
        lhs = [row + [c] for row, c in zip(lhs, column)] + [column + [float((e * extra).sum())]]
        rhs.append(float((e * target).sum()))
    lhs, rhs = np.array(lhs, float), np.array(rhs, float)
    coef = np.linalg.lstsq(lhs, rhs, rcond=None)[0]
    if not spread:
        return coef
    freedom = max(float(m.sum()) - len(coef), 1.0)
    variance = max(float((t * target).sum()) - float(coef @ rhs), 0.0) / freedom
    return coef, np.sqrt(np.maximum(np.diag(np.linalg.pinv(lhs)) * variance, 0))


def surface(coef, u, v):
    """The polynomial with coefficients in the order of TERMS on the grid of u (columns) and v (rows)."""
    out = np.zeros((len(v), len(u)))
    for power in range(4):
        along = sum(c * u**a for c, (a, b) in zip(coef, TERMS) if b == power)
        if np.any(along):
            out += (v**power)[:, None] * (along + np.zeros(len(u)))[None, :]
    return out


def trend(d, scale):
    """The most common value of d as a linear function of position, a + b u + c v, with u and v from -1 to 1 across columns and rows.

    Starts at the highest histogram peak and repeats a least-squares fit with Gaussian weights of width `scale` around the current fit.
    The weights keep the fit on the dominant population (differences inside one terrace) and ignore differences that straddle a step,
    which is the idea of facet levelling in Gwyddion.
    """
    cu, cv = np.linspace(-1, 1, d.shape[1]), np.linspace(-1, 1, d.shape[0])
    thin = int(np.ceil((d.size / 1.5e6) ** 0.5))
    d, cu, cv = d[::thin, ::thin], cu[::thin], cv[::thin]
    lo, hi = np.percentile(d, [1, 99])
    counts, edges = np.histogram(d, bins=int(np.clip((hi - lo) / (scale / 2), 8, 20000)), range=(lo, hi))
    peak = int(np.convolve(counts, [1, 2, 1], "same").argmax())
    coef = np.array([(edges[peak] + edges[peak + 1]) / 2, 0.0, 0.0])
    for i in range(14):
        gap = d - coef[0] - coef[1] * cu[None, :] - coef[2] * cv[:, None]
        weight = np.exp(-0.5 * (gap / scale) ** 2)
        if weight.sum() < 1e-9:
            break
        coef = coef + [float((weight * gap).sum() / weight.sum()), 0, 0] if i < 4 else fit(d, cu, cv, weight)
    return coef


def background(z, scale):
    """Tilt and bow of the terrace planes from the most common difference between neighbouring pixels, before any step height is known.

    The differences along X and along Y are each fitted as a linear function of position; their integral is a quadratic surface.
    Returns its coefficients for pixel coordinates measured from the centre: the centre (x, y), the two tilts and the three curvature terms.
    This works on terraces only a few pixels wide, but the fit keeps a share of the pairs that sit next to an edge, so on wide terraces
    `facets` is more exact.
    """
    rows, cols = z.shape
    ax, bx, cx = trend(z[:, 1:] - z[:, :-1], scale)
    ay, by, cy = trend(z[1:] - z[:-1], scale)
    # The cross term must be the same in both slope fields, so the two estimates are averaged.
    cross = (cx / ((rows - 1) / 2) + by / ((cols - 1) / 2)) / 2
    return (cols - 1) / 2, (rows - 1) / 2, ax, ay, bx / ((cols - 2) / 2), cross, cy / ((rows - 2) / 2)


def facets(z, k, sigma, unit):
    """Tilt and bow of the terrace planes from the most common plane through a block of k × k pixels. Same result layout as `background`.

    A plane is fitted to every block. A block that lies on one terrace returns the slopes of that terrace; a step edge anywhere inside it
    throws the fitted slopes far from them, so such blocks drop out of the weighted fit. Differences of neighbouring pixels or block
    medians keep a share of blocks that an edge only grazes, which biases the tilt by a few percent: a whole step across a field
    with many terraces. The pair of slopes is fitted as a linear function of position with one Gaussian weight for both, starting
    at the peak of their joint histogram.
    """
    rows, cols = z.shape[0] // k, z.shape[1] // k
    blocks = z[: rows * k, : cols * k].reshape(rows, k, cols, k)
    lever = np.arange(k) - (k - 1) / 2
    norm = k * float(lever @ lever)
    gx, gy = np.einsum("ikjl,l->ij", blocks, lever) / norm, np.einsum("ikjl,k->ij", blocks, lever) / norm
    # Standard deviation of a fitted slope from the pixel noise, with a floor for noise-free data.
    scale = max(sigma * (12 / (k * k * (k * k - 1))) ** 0.5, 0.01 * unit / k)
    cu, cv = np.linspace(-1, 1, cols), np.linspace(-1, 1, rows)
    span = [np.percentile(g, [1, 99]) for g in (gx, gy)]
    bins = [int(np.clip((hi - lo) / (scale / 2), 8, 400)) for lo, hi in span]
    counts, ex, ey = np.histogram2d(gx.ravel(), gy.ravel(), bins=bins, range=[tuple(v) for v in span])
    i, j = np.unravel_index(cv2.GaussianBlur(counts, (0, 0), 1.0).argmax(), counts.shape)
    a, b = np.array([(ex[i] + ex[i + 1]) / 2, 0.0, 0.0]), np.array([(ey[j] + ey[j + 1]) / 2, 0.0, 0.0])
    # The histogram can be coarser than the slope noise, so the first rounds use the wider of the two.
    coarse = max(scale, float(ex[1] - ex[0]), float(ey[1] - ey[0]))
    for turn in range(16):
        rx = gx - a[0] - a[1] * cu[None, :] - a[2] * cv[:, None]
        ry = gy - b[0] - b[1] * cu[None, :] - b[2] * cv[:, None]
        weight = np.exp(-0.5 * (rx * rx + ry * ry) / (coarse if turn < 4 else scale) ** 2)
        total = float(weight.sum())
        if total < 1e-9:
            break
        if turn < 6:
            a, b = a + [float((weight * rx).sum()) / total, 0, 0], b + [float((weight * ry).sum()) / total, 0, 0]
        else:
            a, b = fit(gx, cu, cv, weight), fit(gy, cu, cv, weight)
    half_x, half_y = max(k * (cols - 1) / 2, 1), max(k * (rows - 1) / 2, 1)
    # The cross term must be the same in both slope fields, so the two estimates are averaged.
    return (k * cols - 1) / 2, (k * rows - 1) / 2, float(a[0]), float(b[0]), float(a[1]) / half_x, (float(a[2]) / half_y + float(b[1]) / half_x) / 2, float(b[2]) / half_y


def shape(coef, x, y, plane=True):
    """The surface of `background` at pixel columns x and rows y. Without `plane` only its curved part."""
    x0, y0, sx, sy, xx, xy, yy = coef
    x, y = x - x0, y - y0
    out = (xx / 2 * x * x)[None, :] + y[:, None] * (xy * x)[None, :] + (yy / 2 * y * y)[:, None]
    return out + (sx * x)[None, :] + (sy * y)[:, None] if plane else out


def bunching(values, unit, trial=None):
    """|mean exp(2 pi i z / T)| for trial periods T from 0.4 to 2.6 expected units, with the periods, the histogram behind it and its span.

    All pixels enter through a histogram whose bins are far narrower than the shortest period (at most 1/256 of it up to a
    span of 64 periods), so the cost does not grow with the image. The extreme 0.1 % at each end are left out: a particle or a spike would
    otherwise stretch the span. The periods are evenly spaced in 1/T and their number grows with the span: the peak of a staircase
    with N levels is about 1/N wide, and a fixed grid would step over it on a field with hundreds of levels.
    """
    lo, hi = np.percentile(values.ravel()[:: max(1, values.size // 400_000)], [0.1, 99.9])
    if trial is None:
        trial = 1 / np.linspace(1 / (2.6 * unit), 1 / (0.4 * unit), int(np.clip(np.ceil(16 * (hi - lo) / unit), 256, 8192)))
    bins = int(np.clip(np.ceil((hi - lo) / (trial.min() / 256)), 256, 16384))
    counts, edges = np.histogram(values, bins=bins, range=(lo, hi))
    keep = counts > 0
    weight, mid = counts[keep] / max(counts.sum(), 1), ((edges[:-1] + edges[1:]) / 2)[keep]
    order = np.empty(len(trial))
    for i in range(0, len(trial), 64):
        order[i : i + 64] = np.abs(np.exp(2j * np.pi * mid[None, :] / trial[i : i + 64, None]) @ weight)
    return order, trial, weight, mid, (lo, hi)


def assign(quiet, weight, mid, span, step):
    """Level index of every pixel for one step height, the distance to that level, and the levels that are terraces.

    A terrace holds many pixels; a particle, a pit or a spike crosses many levels with a few pixels on each. Levels with less
    than 2 % of the pixels of the largest one are therefore left out of the tilt fit and of the statistics.
    """
    phase = float(np.angle(np.exp(2j * np.pi * mid / step) @ weight)) * step / (2 * np.pi)
    index = np.rint((quiet - phase) / step)
    near = quiet - phase - index * step
    low, high = (int(np.rint((v - phase) / step)) for v in span)
    inside = (index >= low) & (index <= high)
    slot = np.where(inside, index - low, 0).astype(np.intp)
    counts = np.bincount(slot[inside], minlength=high - low + 1)
    real = counts >= 0.02 * counts.max()
    kept = np.flatnonzero(real)
    return phase, index, near, inside & real[slot], (low + int(kept[0]), low + int(kept[-1]))


def inner(index, terrace, margin):
    """Terrace pixels at least `margin` pixels away from any change of level.

    Next to a step the tip, the feedback and the median filter mix two levels, and choosing pixels by their distance to a level then
    favours low readings on the upper side of a terrace and high ones on the lower side. That tilts every terrace a little, and because
    a tilt and a step height can stand in for each other, it biases the step low. Leaving the edges out removes the bias.
    """
    if not margin:
        return terrace
    level, box = np.float32(index), np.ones((2 * margin + 1, 2 * margin + 1), np.uint8)
    return terrace & (cv2.dilate(level, box) == cv2.erode(level, box))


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


def listed(parts):
    """'a', 'a and b' or 'a, b and c'."""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def staircase(z, lined, unit_cell, sigma, dx, dy, trace=None):
    """Step height of one height field with its scan lines as given; `lined` says whether they were aligned beforehand.

    `trace` is the baseline of every scan line (the running total of the line offsets), when known.

    Returns the numbers, the level table and the method note as a dict. Fails with the reason when no step height can be defended.
    """
    h, w = z.shape
    half_x, half_y = max((w - 1) * dx / 2, dx), max((h - 1) * dy / 2, dy)
    cu, cv = (np.arange(w) - (w - 1) / 2) * dx / half_x, (np.arange(h) - (h - 1) / 2) * dy / half_y
    # Levelling from local slopes, before any step height is known: from differences of neighbouring pixels (the only choice for
    # terraces a few pixels wide) and from planes fitted to blocks of 3, 6 and 12 pixels. The one whose heights bunch best is kept.
    sizes = [1] + [k for k in (3, 6, 12) if k * 12 <= min(h, w)]
    sparse = (slice(None, None, int(np.ceil((h * w / 1.0e6) ** 0.5))),) * 2
    px, py = np.arange(w, dtype=float), np.arange(h, dtype=float)
    quiet, window = calm(z, sigma, unit_cell)
    chosen = None
    for k in sizes:
        coef = facets(z, k, sigma, unit_cell) if k > 1 else background(z, max(2**0.5 * sigma, 0.01 * unit_cell))
        trials = [coef]
        if trace is not None:
            # Offsets between scan lines scatter the slow-axis slope that neighbouring lines give: 0.03 nm of line noise on 512 lines
            # leaves an error of several steps across the field. In the line baseline the offsets cancel from end to end, so its
            # tilt and bow are tried as well.
            bow, tilt, _ = np.polyfit(py - coef[1], trace, 2)
            trials.append((*coef[:3], float(tilt), coef[4], coef[5], float(2 * bow)))
        for coef in trials:
            order = bunching(quiet[sparse] - shape(coef, px[sparse[1]], py[sparse[0]]), unit_cell)[0]
            peaks = find_peaks(order)[0]
            merit = float(order[peaks].max()) if len(peaks) else 0.0
            if chosen is None or merit > chosen[0]:
                chosen = merit, coef, k
    _, base, block = chosen
    bent = shape(base, np.linspace(0, w - 1, 33), np.linspace(0, h - 1, 33), plane=False)
    base = shape(base, px, py)
    flat = z - base
    offset = float(np.median(flat[sparse]))
    flat -= offset
    # `quiet` is the same surface with less noise; it decides which level a pixel belongs to, the unfiltered heights give the numbers.
    quiet = quiet - base - offset if window else flat
    del base
    thin = int(np.ceil((h * w / 4.2e6) ** 0.5))
    sample = (slice(None, None, thin),) * 2
    su, sv = cu[::thin], cv[::thin]
    coarse_u, coarse_v = np.linspace(cu[0], cu[-1], 33), np.linspace(cv[0], cv[-1], 33)
    # Pixels next to a step edge are left out of the fits. How many depends on how broad the edges are, which is found by trying:
    # the margin grows while the step height still changes when one more ring of pixels is left out.
    ladder = (0, 1, 2, 3, 4, 6, 8, 12, 16, 24)
    rung = ladder.index(max(2, window // 2 + 1))
    settled, shift = 0, None

    def regress(margin):
        core = inner(index, terrace, margin)
        share = float(core[sample].mean())
        if share < 0.1:
            return core, share, None, None
        coef, error = fit(flat[sample] - phase - index[sample] * step, su, sv, (core & (np.abs(near) < 0.3 * step))[sample], index[sample], degree=2, spread=True)
        return core, share, coef, error[6]

    for turn in range(12):
        # Spacing of the levels: the period for which heights are most tightly bunched, searched from 0.4 to 2.6 expected units.
        order, trial, weight, mid, span = bunching(quiet, unit_cell)
        best = int(order.argmax())
        # Levels a whole number of steps apart bunch just as well at the step itself, so heights alone cannot tell double steps
        # from single ones. A spacing within 10 % of two expected steps is read as two steps, and the result says so.
        layers = 2 if 1.8 <= float(trial[best]) / unit_cell <= 2.2 else 1
        step = float(trial[best]) / layers
        phase, index, near, terrace, ends = assign(quiet, weight, mid, span, step)
        # Tilt and bow left inside the terraces are fitted to the distance of the unfiltered heights from their level and removed.
        # The level index is a regressor too, so that a step that is slightly off is not mistaken for a tilt.
        core, share, coef, error = regress(ladder[rung])
        while rung and share < 0.25:
            rung -= 1
            core, share, coef, error = regress(ladder[rung])
        if coef is None:
            break
        moved, shift = False, None
        if rung + 1 < len(ladder):
            wider, room, other, doubt = regress(ladder[rung + 1])
            if other is not None:
                shift = float(other[6] - coef[6])
                if abs(shift) > max(0.003 * step, 3 * max(doubt**2 - error**2, 0) ** 0.5) and room >= 0.25:
                    rung, core, coef, error, moved, shift = rung + 1, wider, other, doubt, True, None
            del wider
        settled = 0 if moved else settled + 1
        if (turn >= 4 and settled >= 3) or turn == 11:
            break
        correction = surface(coef[:6], cu, cv)
        if lined:
            # Row alignment by neighbour differences wanders like a random walk. The mean distance of a row from its levels does not.
            # The levels are taken at the step height of the regression: rows that cross an edge measure the step whatever their offsets,
            # while rows pulled onto levels at the bunching period would confirm that period when most rows hold one level only.
            on = core & (np.abs(near) < 0.3 * step)
            count = on.sum(1)
            rung_height = step + (float(coef[6]) if abs(coef[6]) < 0.05 * step else 0.0)
            correction += (np.where(count >= 0.2 * w, ((flat - phase - index * rung_height - correction) * on).sum(1) / np.maximum(count, 1), 0))[:, None]
        flat -= correction
        if window:
            quiet -= correction
        bent += surface(np.r_[0, 0, 0, coef[3:6]], coarse_u, coarse_v)
        del correction
    margin = ladder[rung]
    grid = float(np.abs(np.gradient(trial))[best]) / layers
    loud = f" Pixel noise is {100 * sigma / unit_cell:.0f} % of the expected step: scan slower, average frames or bin the image." if sigma > 0.25 * unit_cell else ""
    if not 2 <= best <= len(trial) - 3:
        fail(
            f"Heights bunch most at the {'longest' if best < 2 else 'shortest'} period searched ({trial.min():.4g} to {trial.max():.4g} nm), which is the end of the search "
            "and not a peak, so no step height is reported. Check the Z scale and the expected step, or use the roughness mode for a single terrace." + loud
        )
    # The fit of the level heights against their index is finer than the search grid: use it within two grid steps.
    if coef is not None and abs(coef[6]) <= 2 * grid:
        step += float(coef[6])
        phase, index, near, terrace, ends = assign(quiet, weight, mid, span, step)
        core = inner(index, terrace, margin)
    coherence = float(np.abs(np.exp(2j * np.pi * mid / (layers * step)) @ weight))
    if coherence < RESOLVED or ends[0] == ends[1] or coef is None:
        fail(
            f"Terraces are not resolved: height bunching is {coherence:.2f} at a period of {layers * step:.4g} nm and {RESOLVED:g} is needed, so no step height is reported. "
            "Step edges that take up most of each terrace, a curved background beyond a bow, or steps parallel to noisy scan lines cause this."
            + ("" if lined else " Drift along the slow axis can be removed by aligning the scan lines.")
            + loud
        )
    if shift is not None and abs(shift) > 0.02 * step:
        fail(
            f"Terraces are too narrow for their step edges: the step height changes by {100 * abs(shift) / step:.1f} % when one more ring of pixels next to the edges "
            "is left out, so no step height is reported. Scan a smaller area, scan slower or use a sharper tip." + loud
        )
    # Scan lines that sit far worse on their levels than the typical line (streaks after a tip change) are left out of the final fit.
    on = core & (np.abs(near) < 0.3 * step)
    count = on.sum(1)
    rough = np.sqrt((np.where(on, flat - phase - index * step, 0) ** 2).sum(1) / np.maximum(count, 1))
    usable = count >= 0.2 * w
    streaks = usable & (rough > STREAK * float(np.median(rough[usable]))) if usable.sum() > 20 else np.zeros(h, bool)
    if 0 < streaks.sum() <= 0.25 * usable.sum():
        core = core & ~streaks[:, None]
    else:
        streaks[:] = False
    # The regression once more at the final step height. What it finds is removed, so the level table and the step height describe one surface.
    on = (core & (np.abs(near) < 0.3 * step))[sample]
    rest, level = flat[sample] - phase - index[sample] * step, index[sample]
    final, sd = fit(rest, su, sv, on, level, degree=2, spread=True)
    error, left = float(sd[6]), abs(float(final[6]))
    if left <= 2 * grid:
        # Within the search grid the regression decides, as above; this matters when streaky lines were just left out.
        step, rest, left = step + float(final[6]), rest - float(final[6]) * level, 0.0
        final[6] = 0.0
    # How far the step height moves when the model changes: a cubic background instead of a bow, and each half of the field on its own.
    # Pixel noise alone gives a standard error far below what drift, a background that is not a bow and correlated noise do to real scans.
    model = abs(float(fit(rest, su, sv, on, level, degree=3)[10] - final[6]))
    parts = []
    tall, wide = on.shape
    for part in ((slice(None), slice(0, wide // 2)), (slice(None), slice(wide // 2, None)), (slice(0, tall // 2), slice(None)), (slice(tall // 2, None), slice(None))):
        held = np.bincount((level[part][on[part]] - ends[0]).astype(np.intp), minlength=2)
        if (held >= max(0.05 * held.sum(), 200)).sum() >= 2:
            parts.append(abs(float(fit(rest[part], su[part[1]], sv[part[0]], on[part], level[part], degree=2)[6] - final[6])))
    halves = max(parts) if parts else None
    doubt = float(np.sqrt(error**2 + left**2 + model**2 + (halves or 0.0) ** 2))
    if doubt > UNSETTLED * step:
        # A field with two or three levels cannot always separate the step from a curved background; the numbers then move with the model.
        moves = [f"by {100 * model / step:.0f} % when the background is fitted as a cubic instead of a bow"]
        moves += [f"by {100 * halves / step:.0f} % between halves of the field"] if halves is not None else []
        moves += [f"by {100 * left / step:.0f} % between the period that bunches the heights and the fit of the level heights"] if left else []
        fail(
            f"The step height is not settled within this scan: {step:.4g} nm changes {', '.join(moves[:-1]) + ' and ' + moves[-1] if len(moves) > 1 else moves[0]}, "
            f"which adds up to {100 * doubt / step:.0f} % where {100 * UNSETTLED:.0f} % is the limit, so no step height is reported. "
            "A field with few levels cannot separate the step from a curved background: scan an area with more steps or a flatter one, or measure one edge with the film step mode." + loud
        )
    flat -= surface(final[:6], cu, cv)
    bent += surface(np.r_[0, 0, 0, final[3:6]], coarse_u, coarse_v)
    del rest, level, on
    _, mx, my = fit(flat[sample], su, sv)
    mx, my = mx / half_x, my / half_y
    slope = float(np.hypot(mx, my))
    if slope < 1e-9:
        fail("No staircase found after facet levelling. Use the roughness mode for a single terrace.")
    centres, counts, edges = levels(flat, step)
    interior = core & (np.abs(near) < 0.25 * step)
    miscut = float(np.degrees(np.arctan(slope)))
    # One row per level: mean height, spacing to the level below, area and roughness from the unfiltered heights.
    slot = (np.clip(index, *ends) - ends[0]).astype(np.intp)[interior]
    inside = flat[interior]
    size = np.bincount(slot, minlength=ends[1] - ends[0] + 1)
    mean = np.bincount(slot, weights=inside, minlength=len(size)) / np.maximum(size, 1)
    spread = np.sqrt(np.maximum(np.bincount(slot, weights=inside**2, minlength=len(size)) / np.maximum(size, 1) - mean**2, 0))
    on_terrace = float(np.sqrt(((inside - phase - (slot + ends[0]) * step) ** 2).mean())) if len(inside) else 0
    rows, spacing = [], []
    for i in np.flatnonzero(size):
        below = rows[-1] if rows else None
        gap = (mean[i] - below["height_nm"]) / (i - below["level"]) if below else None
        spacing += [gap] if below else []
        rows.append(dict(level=int(i), height_nm=float(mean[i]), spacing_nm=None if gap is None else float(gap), area_pct=100 * float(size[i]) / (h * w), sq_nm=float(spread[i]), pixels=int(size[i])))
    scatter = float(np.std(spacing, ddof=1)) if len(spacing) > 1 else 0.0
    if len(spacing) > 1 and scatter / len(spacing) ** 0.5 > 0.05 * step:
        fail(
            f"Level spacings disagree: neighbouring levels lie {min(spacing):.4g} to {max(spacing):.4g} nm apart per step, which leaves their mean uncertain by "
            f"{100 * scatter / len(spacing) ** 0.5 / step:.0f} %, so no step height is reported. Mixed step heights, a step edge along aligned scan lines "
            "or a background that is not a bow cause this." + loud
        )
    # Levels that are not evenly spaced leave the mean spacing uncertain by their standard error; on real scans this often exceeds the other terms.
    between = scatter / len(spacing) ** 0.5 if len(spacing) > 1 else 0.0
    doubt = float(np.hypot(doubt, between))
    bow = float(bent.max() - bent.min())
    stats = [
        result("Step in expected units", step / unit_cell),
        result("Height bunching (0 to 1)", coherence),
        result("Step height uncertainty within this scan", 1000 * doubt, "pm"),
        result("Step height standard error (pixel noise only)", 1000 * error, "pm"),
        result("Step change with a cubic background", 100 * model / step, "%"),
        result("Miscut", miscut, "°"),
        result("Mean terrace width", layers * step / slope, "nm"),
        result("Uphill azimuth", float(np.degrees(np.arctan2(my, mx))) % 360, "°"),
        result("Levels in field", (ends[1] - ends[0]) // layers + 1),
        *([result("Level spacing SD", scatter, "nm"), result("Standard error of the mean level spacing", 1000 * between, "pm")] if len(spacing) > 1 else []),
        result("Histogram peaks", len(centres)),
        result("On-terrace Sq", on_terrace, "nm"),
        result("Pixels within a quarter step of a level", 100 * float((terrace & (np.abs(near) < 0.25 * step)).mean()), "%"),
        result("Pixels used for level heights", 100 * float(interior.mean()), "%"),
        result("Edge margin", margin, "px"),
        result("Pixel noise", sigma, "nm"),
        result("Bow removed (peak to valley)", bow, "nm"),
    ]
    stats.append(result("Scan lines left out as streaks", int(streaks.sum())))
    if halves is not None:
        stats.insert(5, result("Largest step difference between field halves", 100 * halves / step, "%"))
    if left:
        stats.insert(5, result("Step difference between bunching and level fit", 100 * left / step, "%"))
    if layers > 1:
        stats.insert(1, result("Steps between neighbouring levels", layers))
    if window:
        raw = bunching(flat, unit_cell, np.array([layers * step]))[0]
        stats.insert(2, result("Bunching of unfiltered heights", float(raw[0])))
    note = (
        "Tilt and bow of the terraces come from the most common local slopes"
        + (f" of planes fitted to blocks of {block} × {block} pixels" if block > 1 else " between neighbouring pixels")
        + f", then from the distance of every pixel to its level; {bow:.3g} nm of bow was removed. "
        f"Step is the period from {trial.min():.4g} to {trial.max():.4g} nm that bunches heights most tightly, refined by the regression of the level heights on their index. "
        f"No step height is reported below a bunching of {RESOLVED:g}; a submultiple of the true step can win on noisy scans, so compare with the histogram. "
        f"The uncertainty within this scan ({1000 * doubt:.2g} pm, {100 * doubt / step:.2g} %) combines "
        + listed(
            [
                f"the standard error for independent pixel noise ({1000 * error:.2g} pm)",
                f"the change of the step height when the background is fitted as a cubic instead of a bow ({1000 * model:.2g} pm)",
            ]
            + ([f"the largest difference to the step height of the left, right, upper or lower half of the field ({1000 * halves:.2g} pm)"] if halves is not None else [])
            + ([f"the difference between the period that bunches the heights and the fit of the level heights ({1000 * left:.2g} pm)"] if left else [])
            + ([f"the standard error of the mean spacing between neighbouring levels ({1000 * between:.2g} pm from {len(spacing)} spacings)"] if len(spacing) > 1 else [])
        )
        + (". Two levels give one spacing, so the scatter between spacings cannot be estimated and is not part of it" if len(spacing) == 1 else "")
        + f". No step height is reported when the terms without the level spacings exceed {100 * UNSETTLED:.0f} %"
        + ". It does not cover the Z calibration, creep, or the difference between trace and retrace, which reached 3 % on public scans. "
        "Miscut assumes equal X, Y and Z calibration quality. Levels holding less than 2 % of the pixels of the largest terrace "
        "(particles, pits, spikes) are left out of the levelling and of the statistics. "
        + (
            f"Level heights, tilt, bow and Sq use pixels at least {margin} pixel{'s' if margin > 1 else ''} away from any change of level, so step edges broadened by the tip or the feedback do not enter; "
            + (
                f"with one more ring left out the step height changes by {100 * shift / step:+.2f} %."
                if shift is not None
                else "the terraces are too narrow to test whether a wider margin would change the step height."
            )
            if margin
            else "Terraces are too narrow to leave out the pixels next to a step edge, so broadened edges can bias the step height low."
        )
    )
    if shift is not None:
        stats.append(result("Step change with a wider edge margin", 100 * shift / step, "%"))
    if window:
        note += (
            f" The pixel noise is {100 * sigma / unit_cell:.0f} % of the expected step, so bunching and the level of each pixel use heights "
            f"median-filtered over {window} × {window} pixels; level heights, the histogram and Sq use the unfiltered heights."
        )
    if layers > 1:
        note += (
            f" Caution: neighbouring levels lie {layers * step:.4g} nm apart, {layers * step / unit_cell:.2f} expected steps. This is read as {layers} steps "
            "(double steps, or a level in between that is too small to count), and the step height is that spacing divided by "
            f"{layers}. Heights alone cannot tell the two apart."
        )
    if shift is not None and abs(shift) > 0.005 * step:
        note += " Caution: the step height still depends on how many pixels next to the edges are left out; treat it as indicative."
    if scatter > 0.1 * step:
        note += f" Caution: the spacings between neighbouring levels scatter by {100 * scatter / step:.0f} % of the step. A background that is not a bow, drift or mixed step heights remain; treat the step height as indicative."
    elif coherence < 0.7:
        note += " Caution: bunching is below 0.7, so levels overlap; treat the step height as indicative."
    if doubt > 0.03 * step:
        note += f" Caution: the step height is uncertain by {100 * doubt / step:.0f} % from the background model, the halves of the field and the spacings of the levels; treat it as indicative."
    ratio = step / unit_cell
    if 0.45 <= ratio <= 0.55:
        note += (
            f" Caution: the step is {ratio:.2f} of the expected {unit_cell:g} nm, close to one half. Either the surface has half steps (half unit cells, mixed terminations, "
            "single layers where double layers were expected) or the expected step entered is twice the true one. Heights alone cannot tell which; the value reported is the spacing of the levels found."
        )
    elif abs(ratio - 1) > 0.1:
        note += f" Caution: the step is {ratio:.2f} times the expected {unit_cell:g} nm. Check the expected step, the Z calibration, and which lattice spacing the steps of this surface follow."
    shown = cv2.resize(np.float32(np.clip(index, *ends) - ends[0]), (min(w, 640), min(h, 640)), interpolation=cv2.INTER_NEAREST)
    return dict(step=step, doubt=doubt, coherence=coherence, lined=lined, stats=stats, note=note, rows=rows, counts=counts, edges=edges, shown=shown)


PLATEAU = 3.0  # a pixel belongs to a plateau when its height lies within this many standard deviations of the plateau height
BARE = 0.10  # share of the field that the lowest plateau must cover to be taken as the substrate without being told so; pits and trenches cover less
SHARPER = 0.7  # aligned scan lines are taken over lines as recorded when they leave the substrate level narrower than this share of its width before
TRUSTED = 2.5  # neighbouring scan lines are linked through a pair of lines further apart only when that pair has this many times their share of columns in agreement
SHOWN = 0.15  # share of the columns of two scan lines that must lie at the difference a baseline claims between them for the data to show that difference
LOST = 10.0  # % of the field: aligned scan lines are not taken on a sharper substrate when they leave this much more of the field outside every plateau
STRAY = 50.0  # % of the field: no flake height is reported when more than this lies outside every plateau; the levels found then describe less than half of what is there
SOLID = 0.5  # share of the pixels of a level that must lie in patches at least five pixels across; the rim of an edge is not a plateau


def stored(z):
    """Smallest difference between the height values a file holds, 0 when they are continuous."""
    sample = z.ravel()[:: max(1, z.size // 200_000)]
    values = np.unique(sample)
    if len(values) < 2 or len(values) > 0.2 * len(sample):
        return 0.0
    return float(np.diff(values).min())


def spread(values, centre, width, cap, hold=np.inf):
    """Centre and standard deviation of the population of the sorted `values` around `centre`.

    Clipped repeatedly at two standard deviations as in `noise`, so neighbouring populations do not widen it. Never wider than `cap`,
    and the centre stays within `hold` of where it started, so a weak population next to a strong one is not drawn into it.
    """
    start = centre
    for _ in range(40):
        i, j = np.searchsorted(values, [centre - 2 * width, centre + 2 * width])
        if j - i < 20:
            break
        near = values[i:j]
        # A normal distribution cut at two standard deviations keeps 0.8796 of its width.
        c, s = float(near.mean()), min(max(float(near.std()) / 0.8796, 1e-12), cap)
        if abs(c - start) > hold:
            break
        settled = abs(s - width) <= 1e-3 * width
        centre, width = c, s
        if settled:
            break
    return centre, width


def plateaus(values, scale, least, narrow):
    """Populations of the sorted height `values` that stand out at the resolution `scale`: centre and standard deviation of each.

    Every peak of the histogram smoothed to that resolution is one population; it counts when `least` values lie within PLATEAU deviations of it.
    """
    lo, hi = np.percentile(values, [0.1, 99.9])
    if not hi > lo:
        return []
    bins = int(np.clip((hi - lo) / (scale / 3), 16, 8000))
    step = (hi - lo) / bins
    counts = np.histogram(values, bins=bins, range=(lo, hi))[0]
    k = max(scale / 2 / step, 0.8)
    reach = int(np.ceil(3 * k))
    kernel = np.exp(-0.5 * (np.arange(-reach, reach + 1) / k) ** 2)
    smooth = np.r_[0, np.convolve(counts, kernel / kernel.sum(), "same"), 0]
    peaks = find_peaks(smooth, height=0.005 * smooth.max(), prominence=0.003 * smooth.max(), distance=max(1, int(1.5 * scale / step)))[0]
    out, wide = [], max(scale, step)
    for peak in peaks:
        centre, width = spread(values, float(lo + (peak - 0.5) * step), wide, 4 * wide, wide)
        width = max(width, narrow)
        i, j = np.searchsorted(values, [centre - PLATEAU * width, centre + PLATEAU * width])
        if j - i >= least:
            out.append((centre, width))
    return out


def strata(values, scale, narrow):
    """Plateau heights of the sorted `values` of a levelled field as (centre, standard deviation), lowest first.

    Sharp levels are looked for at the resolution `scale` (the spread of the strongest level). Among the values that belong to none of them,
    uneven levels are looked for at 4 and 16 times that; they need 2 % of the field instead of 0.4 %.
    """
    found, free, n = [], values, len(values)
    for k in range(3):
        wide = scale * 4**k
        if k and (len(free) < 0.02 * n or wide > np.ptp(np.percentile(free, [0.1, 99.9])) / 4):
            break
        fresh = plateaus(free, wide, max(60, 0.004 * n) if k == 0 else max(200, 0.02 * n), narrow)
        found += [(c, s) for c, s in fresh if all(abs(c - other) > PLATEAU * max(s, t) for other, t in found)] if k else fresh
        keep = np.ones(len(free), bool)
        for c, s in found:
            i, j = np.searchsorted(free, [c - PLATEAU * s, c + PLATEAU * s])
            keep[i:j] = False
        free = free[keep]
    return sorted(found)


def lineup(z, quantum):
    """Baseline of every scan line of a surface with plateaus, from the offsets between pairs of lines 1, 2, 4, ... lines apart. Returns it and the largest distance.

    The offset of one line against another is the most common difference of their pixels, which is right as long as most columns lie on the same
    plateau in both lines. Adding up the offsets of neighbours alone would add up their errors over the field; the pairs further apart tie distant lines
    together directly. The baselines are the least-squares solution over all pairs, in which pairs that disagree with the rest (most columns change
    plateau between the two lines) lose their weight. A level that fills whole scan lines is removed with the offsets.

    Which pairs "the rest" are depends on where the reweighting starts. The sum of the neighbour offsets is the right start where a plateau edge runs
    nearly along the scan lines: there most columns change plateau in every pair that spans the edge, and only the neighbours, each crossed by a small
    part of the edge, say that the baseline does not move. It is the wrong start across a band of disturbed lines (a streak, a feedback glitch): their
    offsets are arbitrary, add up to a step that the sum carries to the last line, and the pairs that span the band and deny the step then count as the
    ones that disagree. So a second start follows the pairs with the most columns in agreement and leaves a neighbour link out where a pair further
    apart has TRUSTED times its share. Its solution is taken only when the data show it: when it leaves less than half as many pairs of lines whose
    claimed difference fewer than SHOWN of their columns have.
    """
    h, w = z.shape
    lags = [1]
    while 2 * lags[-1] <= min(h // 4, 256):
        lags.append(2 * lags[-1])
    first, offset, exact, apart, share, widths = [], [], [], [], [], []
    for lag in lags:
        cols = slice(None, None, 1 if lag == 1 else max(1, w // 1024))
        # Width of the differences within one plateau at this distance, from a sample of line pairs. It sets how far a pixel pair may lie from the
        # most common difference and still count; pairs across a plateau edge lie further out and do not pull on the offset.
        sample = np.linspace(0, h - lag - 1, min(64, h - lag)).astype(int)
        d = z[sample + lag, cols] - z[sample, cols]
        width = max(1.4826 * float(np.median(np.median(np.abs(d - np.median(d, axis=1)[:, None]), axis=1))), quantum / 2, 1e-12)
        widths.append(width)
        for i in range(0, h - lag, 256):
            top = min(i + 256, h - lag)
            d = z[i + lag : top + lag, cols] - z[i:top, cols]
            m = np.median(d, axis=1)
            for _ in range(4):
                # Tukey's biweight: full weight at the most common difference, none beyond three widths.
                weight = np.clip(1 - ((d - m[:, None]) / (3 * width)) ** 2, 0, None) ** 2
                total = weight.sum(axis=1)
                m = np.where(total > 1e-9, (weight * d).sum(axis=1) / np.maximum(total, 1e-9), m)
            first.append(np.arange(i, top))
            offset.append(m)
            # Inverse variance of the offset: pixel pairs that count, over the squared width of their differences.
            exact.append(total / width**2)
            apart.append(np.full(top - i, lag))
            # Share of the columns that agree on the offset: what the pair is worth as a link between its two lines.
            share.append(total / d.shape[1])
    first, offset, exact, apart, share = (np.concatenate(x) for x in (first, offset, exact, apart, share))
    second, near = first + apart, apart == 1
    band = np.zeros((lags[-1] + 1, h))

    def settle(base):
        """Reweighted least squares over all pairs from the baselines given."""
        for _ in range(8):
            gap = (offset - (base[second] - base[first])) * np.sqrt(exact)
            limit = 4.685 * max(1.0, 1.4826 * float(np.median(np.abs(gap - np.median(gap)))))
            weight = exact * np.where(np.abs(gap) < limit, (1 - (gap / limit) ** 2) ** 2, 0)
            # Neighbouring lines keep a little weight whatever they say, so every line stays tied to the rest.
            weight[near] = np.maximum(weight[near], 1e-3 * exact[near])
            band[:] = 0
            np.add.at(band, (lags[-1], first), weight)
            np.add.at(band, (lags[-1], second), weight)
            np.add.at(band, (lags[-1] - apart, second), -weight)
            band[-1] += 1e-9 * band[-1].mean()
            side = np.bincount(second, weight * offset, h) - np.bincount(first, weight * offset, h)
            last, base = base, solveh_banded(band, side)
            base -= base[0]
            if float(np.abs(base - last).max()) < 1e-3 * widths[-1]:
                break
        return base

    def unseen(base):
        """Number of pairs of lines in which fewer than SHOWN of the columns lie at the difference these baselines claim (same weights as for the offsets)."""
        count = 0
        for lag, width in zip(lags, widths):
            cols = slice(None, None, 1 if lag == 1 else max(1, w // 1024))
            for i in range(0, h - lag, 256):
                top = min(i + 256, h - lag)
                d = z[i + lag : top + lag, cols] - z[i:top, cols] - (base[i + lag : top + lag] - base[i:top])[:, None]
                count += int(((np.clip(1 - (d / (3 * width)) ** 2, 0, None) ** 2).mean(axis=1) < SHOWN).sum())
        return count

    base = settle(np.r_[0, np.cumsum(offset[near])])
    # The second start: baselines along the spanning tree of the pairs with the largest shares, neighbours counted TRUSTED times. Without a disturbed
    # line the tree is the chain of neighbours, and nothing changes.
    trust = share * np.where(near, TRUSTED, 1.0)
    tree = minimum_spanning_tree(coo_matrix((trust.max() - trust + 1e-6 * trust.max() + 1e-12, (first, second)), shape=(h, h))).tocoo()
    if (np.abs(tree.col - tree.row) != 1).any():
        begin = dict(zip(lags, np.cumsum([0] + [h - lag for lag in lags[:-1]])))
        order, before = breadth_first_order(tree, 0, directed=False)
        start = np.zeros(h)
        for j in order[1:]:
            i = before[j]
            start[j] = start[i] + (offset[begin[j - i] + i] if i < j else -offset[begin[i - j] + j])
        other = settle(start)
        if 2 * unseen(other) < unseen(base):
            base = other
    return base, lags[-1]


def scatter(values):
    """Standard deviation from the central 68 % of the values: that of a normal distribution, and blind to spikes and particles."""
    return float(np.subtract(*np.percentile(values, [84.13, 15.87])) / 2) if len(values) else 0.0


def spans(mask):
    """Whether the pixels of `mask` reach across the field: at least 5 % of them in every third of the columns and of the rows."""
    total = int(mask.sum())
    parts = [part.sum() for sums in (mask.sum(axis=0), mask.sum(axis=1)) for part in np.array_split(sums, 3)]
    return total > 0 and min(parts) >= 0.05 * total


def by_line(flat, mask):
    """Median height of the pixels of `mask` in every scan line (NaN where there are none) and their number."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmedian(np.where(mask, flat, np.nan), axis=1), mask.sum(axis=1)


def layered(flat, quiet, lined, unit_cell, offset, choice, sigma, quantum, cu, cv, plane=False, trace=None):
    """Plateaus of a roughly levelled field with flakes on a substrate: which level is the substrate, and the others against it.

    `quiet` is the same surface with less pixel noise; it decides which level a pixel belongs to, `flat` gives the numbers. Both are levelled
    further in place. With `lined` every scan line is set on the plateau pixels it holds. The background is curved (second order) and fitted to the
    substrate alone where the substrate reaches across the field; otherwise it is the tilt, and where they reach across the field the bow, that all
    plateaus share. `plane` leaves the bow out. Returns a dict, or fails with the reason.
    """
    h, w = flat.shape
    narrow = max(quantum / 2, 1e-9)
    thin = int(np.ceil((h * w / 5.0e5) ** 0.5))
    need = max(8, int(0.03 * w))
    block = np.ones((5, 5), np.uint8)
    without, fine = 0, noise(quiet)
    for turn in range(8):
        values = np.sort(quiet[::thin, ::thin].ravel())
        lo, hi = np.percentile(values, [0.1, 99.9])
        if not hi - lo > 4 * narrow:
            fail("The height field is flat: no plateau stands above another. Check the channel and the Z scale.")
        step = max((hi - lo) / 4000, 2e-9)
        counts, edges = np.histogram(values, bins=int(np.clip((hi - lo) / max(fine / 2, step), 64, 4000)), range=(lo, hi))
        peak = int(np.convolve(counts, [1, 2, 1], "same").argmax())
        scale = max(spread(values, float(edges[peak] + edges[peak + 1]) / 2, max(fine, 2 * (edges[1] - edges[0]), narrow), (hi - lo) / 4)[1], narrow)
        found = strata(values, scale, narrow)
        if not found:
            fail("No height plateau was found: the heights form no level that covers an area. Check the Z scale, or crop to a flake with bare substrate beside it.")
        centres, widths = np.array([c for c, _ in found]), np.array([s for _, s in found])
        # A pixel goes to the level that is nearest in units of the level's own spread, when it lies within PLATEAU of them.
        bounds = (centres[:-1] * widths[1:] + centres[1:] * widths[:-1]) / (widths[:-1] + widths[1:])
        label = np.searchsorted(bounds, quiet).astype(np.int16)
        label[np.abs(quiet - centres[label]) >= PLATEAU * widths[label]] = -1
        area = np.bincount(label[label >= 0], minlength=len(found))
        kept = [i for i in range(len(found)) if area[i] and cv2.morphologyEx((label == i).astype(np.uint8), cv2.MORPH_OPEN, block).sum() >= SOLID * area[i]]
        if not kept:
            fail("No height plateau was found: every height level is a rim or a speckle, none covers an area. Check the Z scale, or crop to a flake with bare substrate beside it.")
        big = [i for i in kept if area[i] >= max(200, BARE * h * w)]
        sub = kept[0] if choice == "lowest" else max(kept, key=lambda i: area[i]) if choice == "largest" or not big else big[0]
        on = label == sub
        if trace is not None:
            trace.append((turn, scale, [(round(float(c), 4), round(float(s), 4), int(a), i in kept) for i, (c, s, a) in enumerate(zip(centres, widths, area))], sub))
        if turn == 7:
            break
        moved = 0.0
        if lined:
            # Every scan line is set on the plateau pixels it holds: the median of their distances from the height of their own plateau.
            middle = np.zeros(len(found) + 1)
            for i in kept:
                middle[i] = np.median(flat[label == i])
            solid = np.isin(label, kept)
            line, count = by_line(flat - middle[label], solid)
            good = count >= need
            if good.sum() >= max(3, 0.05 * h):
                shift = np.interp(np.arange(h), np.flatnonzero(good), line[good])
                shift -= np.median(shift)
                flat -= shift[:, None]
                quiet -= shift[:, None]
                moved, without = float(np.abs(shift).max()), int(h - good.sum())
        if spans(on) and area[sub] >= 0.10 * h * w:
            model, coef = "substrate curved", fit(flat, cu, cv, on, degree=1 if plane else 2)
            coef[0] = 0
        else:
            solid = np.isin(label, kept)
            model = "shared curved" if spans(solid) and solid.mean() >= 0.10 else "shared plane"
            coef = shared(flat, cu, cv, [label == i for i in kept], 2 if model == "shared curved" and not plane else 1)
        ground = surface(coef, cu, cv)
        flat -= ground
        quiet -= ground
        if max(moved, float(np.abs(ground).max())) < 0.02 * scale:
            break
    base = float(np.median(flat[on]))
    rows, index = [], np.full(len(found) + 1, -1)
    for rank, i in enumerate(kept):
        values = flat[label == i]
        height = float(np.median(values)) - base
        layers = 0 if i == sub else max(1, int(np.rint((height - offset) / unit_cell))) if height > 0 else None
        index[i] = rank
        rows.append(
            dict(
                plateau_nm=0.0 if i == sub else height,
                sd_nm=scatter(values),
                area_pct=100 * float(len(values)) / (h * w),
                area_um2=float(len(values) * 1e-6),
                layers=layers,
                layers_exact=(height - offset) / unit_cell if layers else 0 if i == sub else None,
                level="substrate" if i == sub else "flake" if height > 0 else "below substrate",
            )
        )
    place = index[label]  # the last entry of index serves the pixels outside any level, which carry -1
    above = [r for r in rows if r["layers"]]
    out = dict(rows=rows, above=above, sub=rows[index[sub]], shown=place + 1, model=model, without=without, lined=lined)
    out["outside"] = 100 * float((place < 0).mean())
    out["roughness"], out["fine"] = scatter(flat[on]), float(widths[sub])
    low, high = np.percentile(flat[::thin, ::thin], [0.1, 99.9])
    # The plot shows the heights around the plateaus: debris far above them would squeeze every level into its first bins.
    reach = 6 * max(max(r["sd_nm"] for r in rows), out["fine"])
    near = max(low, base + min(r["plateau_nm"] for r in rows) - reach), min(high, base + max(r["plateau_nm"] for r in rows) + reach)
    low, high = near if near[1] > near[0] else (low, high)
    out["counts"], out["edges"] = np.histogram(flat[::thin, ::thin], bins=int(np.clip((high - low) / (scale / 3), 24, 800)), range=(low, high))
    out["counts"] = out["counts"] * thin * thin
    out["edges"] = out["edges"] - base
    heights = sorted(r["plateau_nm"] for r in rows)
    out["gap"] = float(np.diff(heights).min()) if len(heights) > 1 else float(high - low)
    # What the background leaves behind: the substrate level in the parts of a 6 × 6 grid that hold enough of it, against the level of the whole.
    parts = [
        float(np.median(flat[i][:, j][on[i][:, j]])) - base for i in np.array_split(np.arange(h), 6) for j in np.array_split(np.arange(w), 6) if on[i][:, j].sum() >= max(30, 0.02 * len(i) * len(j))
    ]
    out["uneven"] = float(np.abs(parts).max()) if parts else 0.0
    # The substrate level from line to line shows offsets between scan lines and drift.
    ground, bare = by_line(flat, on)
    held = bare >= need
    out["width"] = float(np.median(bare[held])) if held.any() else 0.0
    out["wobble"] = scatter(ground[held]) if held.sum() >= 5 else 0.0
    if above:
        top = max(above, key=lambda r: r["area_pct"])
        out["top"] = top
        # The same height once more from every scan line that holds both: flake pixels minus substrate pixels of that line. Offsets between lines cancel in it.
        mine, count = by_line(flat, label == kept[rows.index(top)])
        both = (count >= need) & held
        if both.sum() >= 5:
            each = mine[both] - ground[both]
            out["line"], out["lines"] = float(np.median(each)), int(both.sum())
            out["scatter"] = 1.4826 * float(np.median(np.abs(each - np.median(each))))
    return out


def keenest(z, sigma, quantum, unit):
    """Tilt and bow under a field of plateaus before any level is known. Same result layout as `background`.

    Candidates are the most common difference of neighbouring pixels and the most common plane through blocks of 4 to 32 pixels: large blocks
    suffer least from pixel noise, small ones fit between narrow features. The one that leaves the sharpest height histogram (largest sum of
    squared shares per bin) is kept.
    """
    h, w = z.shape
    sparse = (slice(None, None, int(np.ceil((h * w / 2.5e5) ** 0.5))),) * 2
    px, py = np.arange(w, dtype=float), np.arange(h, dtype=float)
    quiet = calm(z, sigma, unit)[0][sparse]
    tiny = 1e-6 * float(np.ptp(quiet)) + 1e-12
    best, merit = None, -1.0
    for k in [1] + [k for k in (4, 8, 16, 32) if 12 * k <= min(h, w)]:
        coef = facets(z, k, sigma, unit) if k > 1 else background(z, max(2**0.5 * sigma, quantum, tiny))
        rest = quiet - shape(coef, px[sparse[1]], py[sparse[0]])
        lo, hi = np.percentile(rest, [0.5, 99.5])
        size = max(sigma / 4, quantum, (hi - lo) / 20000, tiny)
        counts = np.histogram(rest, bins=max(1, int(np.ceil((hi - lo) / size))), range=(lo, lo + size * max(1, int(np.ceil((hi - lo) / size)))))[0]
        sharp = float((counts.astype(float) ** 2).sum()) / max(float(counts.sum()), 1.0) ** 2
        if sharp > merit:
            best, merit = coef, sharp
    return best


def moments(target, u, v, mask, degree):
    """Normal equations of the least squares of `target` on the polynomial of TERMS over the pixels of `mask`: matrix and right-hand side."""
    terms = TERMS[: (3, 6, 10)[degree - 1]]
    m = mask.astype(float)
    pu, pv = [u**i for i in range(2 * degree + 1)], [v**i for i in range(2 * degree + 1)]
    mu = [m @ q for q in pu]
    t = target * m
    tu = [t @ q for q in pu[: degree + 1]]
    return np.array([[float(pv[b + d] @ mu[a + c]) for c, d in terms] for a, b in terms]), np.array([float(pv[b] @ tu[a]) for a, b in terms])


def shared(flat, u, v, masks, degree):
    """Tilt (and bow for degree 2) that several plateaus have in common, each at a height of its own. Coefficients in the order of TERMS, offset zero.

    Within every mask the heights and the polynomial terms are taken relative to their mean over that mask, which leaves the plateau heights free.
    """
    size = (3, 6, 10)[degree - 1] - 1
    lhs, rhs = np.zeros((size, size)), np.zeros(size)
    for mask in masks:
        a, b = moments(flat, u, v, mask, degree)
        if a[0, 0] >= 1:
            lhs += a[1:, 1:] - np.outer(a[1:, 0], a[0, 1:]) / a[0, 0]
            rhs += b[1:] - a[1:, 0] * b[0] / a[0, 0]
    return np.r_[0, np.linalg.lstsq(lhs, rhs, rcond=None)[0]]


def flakes(z, dx, dy, unit_cell, offset, choice, align):
    """Layered flakes on a substrate: plateau heights against the substrate level. Returns what `run` reports, or fails with the reason."""
    h, w = z.shape
    cu, cv = np.linspace(-1, 1, w), np.linspace(-1, 1, h)
    sigma, quantum = noise(z), stored(z)
    px, py = np.arange(w, dtype=float), np.arange(h, dtype=float)
    ragged = scanlines(z)[1]
    floor = 1.2533 * sigma / w**0.5

    def attempt(lined, plane=False):
        flat, far = z - float(np.median(z)), 0
        if lined:
            # Offsets between scan lines go first: they spoil the slopes along the slow axis that the levelling below relies on.
            base, far = lineup(flat, quantum)
            flat -= base[:, None]
        # The substrate and the flake tops share one tilt and one bow: the most common local slope as a function of position. This first levelling
        # needs no height level; the background on the levels follows in `layered`.
        first = keenest(flat, sigma, quantum, unit_cell)
        flat -= shape(first, px, py)
        if plane:
            flat += shape(first, px, py, plane=False)
        quiet = calm(flat, sigma, unit_cell)[0]
        try:
            found = layered(flat, flat.copy() if quiet is flat else quiet, lined, unit_cell, offset, choice, sigma, quantum, cu, cv, plane)
        except HTTPException as refusal:
            return refusal
        found["far"] = far
        return found

    def good(found):
        return isinstance(found, dict) and bool(found["above"])

    def near(top):
        """How far two readings of the height of a flake may lie apart and still agree: a quarter of a layer, 2 % of the height, or a quarter of the flake's own roughness."""
        return max(0.25 * unit_cell, 0.02 * abs(top["plateau_nm"]), 0.25 * top["sd_nm"])

    def sound(found):
        """Whether the dominant flake height is confirmed by the same height taken within single scan lines."""
        return "line" in found and abs(found["line"] - found["top"]["plateau_nm"]) <= near(found["top"])

    def poorer(found, than):
        """Whether a reading accounts for clearly less of the field than another: more of it outside every plateau, more levels, or more levels below the substrate."""
        under = [sum(r["level"] == "below substrate" for r in f["rows"]) for f in (found, than)]
        return found["outside"] > than["outside"] + LOST or len(found["rows"]) > len(than["rows"]) or under[0] > under[1]

    def reason(found):
        """Why a field with levels but no flake plateau gives no flake height."""
        if not isinstance(found, dict):
            return found
        sub, rough, rest = found["sub"], found["roughness"], found["outside"]
        under = [r for r in found["rows"] if r["level"] == "below substrate"]
        if under:
            why = (
                f"No plateau stands above the level taken as the substrate ({sub['area_pct']:.0f} % of the field); {len(under)} level{'s lie' if len(under) > 1 else ' lies'} below it "
                f"(lowest {under[0]['plateau_nm']:.4g} nm, {sum(r['area_pct'] for r in under):.2g} % of the field). Choose the lowest plateau as the substrate if that level is the bare substrate."
            )
        elif rough > 0.5 * unit_cell:
            why = (
                f"The only height level is {rough:.3g} nm rough (SD), against {unit_cell:g} nm per layer, so a flake of few layers cannot stand out from it as a plateau. "
                "This surface is too rough for counting layers by height."
            )
        elif rest > 10:
            why = (
                f"Only one height level was found ({sub['area_pct']:.0f} % of the field). Another {rest:.0f} % of the field lies off it without forming a plateau: "
                "uneven material, a slope or particles, not a flat flake. Crop to a flat part of the flake with bare substrate beside it."
            )
        elif sub["area_pct"] > 90:
            why = (
                f"Only one height level was found; it covers {sub['area_pct']:.0f} % of the field. Either there is no flake in the field or the flake fills it, "
                "with no bare substrate in view. Use a scan that shows the flake edge and bare substrate."
            )
        else:
            why = "Only one height level was found. Check the Z scale, or crop to a flake with bare substrate beside it."
        return HTTPException(422, why)

    other, way = None, ""
    if align != "auto":
        found = attempt(align == "median")
    else:
        # Both ways are measured in full: with the scan lines as recorded and with the lines aligned.
        plain, lined = attempt(False), attempt(True)
        # Offsets between scan lines show in the line medians, and on the substrate itself: its level from line to line against what its roughness alone gives.
        # Neither shows them in a scan whose lines were aligned before it was saved, so the two measurements are compared as well.
        offsets = ragged > 3 * floor
        if good(plain):
            wobble = max(ragged, plain["wobble"])
            offsets = wobble > 0.05 * plain["gap"] and (offsets or plain["wobble"] > 3 * max(floor, 1.2533 * plain["roughness"] / max(plain["width"], 1) ** 0.5))
        if good(plain) and good(lined):
            a, b = plain["top"]["plateau_nm"], lined["top"]["plateau_nm"]
            if abs(a - b) <= near(lined["top"]):
                found, other = (lined, plain) if offsets or sound(lined) and not sound(plain) else (plain, lined)
            elif sound(lined) and not sound(plain):
                found, other = lined, plain
            elif sound(plain) and not sound(lined):
                found, other = plain, lined
            elif offsets and sound(lined) and lined["roughness"] < SHARPER * plain["roughness"] and not poorer(lined, plain):
                # Both readings hold within single scan lines, where offsets cancel, yet they differ. With offsets between the lines in evidence,
                # the reading whose substrate level is much the sharper has them removed; the other has them smeared into its levels. A false step
                # in the baselines sharpens the substrate too, by cutting it into pieces: that reading accounts for less of the field, and is not taken.
                found, other = lined, plain
            else:
                fail(
                    f"The flake height depends on the scan-line alignment: {b:.4g} nm with aligned lines and {a:.4g} nm with the lines as recorded, "
                    "and the heights within single scan lines do not settle it, so no flake height is reported. Look whether a flake edge runs along the scan lines, then choose the alignment yourself."
                )
        elif good(lined):
            found, other = lined, plain
        elif good(plain) and (sound(plain) or not offsets):
            found, other = plain, lined
        elif good(plain):
            fail(
                "With the scan lines as recorded the field shows height levels, but they are not confirmed within single scan lines and they vanish when the lines are aligned. "
                "Levels that are separated only along the slow scan axis cannot be told from offsets between scan lines, so no flake height is reported. "
                "If a flake edge does run along the scan lines, set the scan-line alignment to none."
            )
        else:
            # Neither way shows a flake. With offsets between the lines the reason of the aligned pass counts.
            found = lined if offsets or not isinstance(plain, dict) else plain
        if other is not None:
            way = "with the scan lines as recorded" if found["lined"] else "with aligned scan lines"
    if not good(found):
        raise reason(found)
    if found["outside"] > STRAY:
        # Two levels that leave most of the field unexplained are not substrate and flake: two parts of a substrate that the levelling left apart read
        # like that, with the film between them in no plateau at all.
        fail(
            f"The height levels found account for {100 - found['outside']:.1f} % of the field, less than half: the other {found['outside']:.1f} % lies outside every plateau "
            "(rough or sloping material, particles, or a level that was not recognised). The height between such levels cannot be taken as the film or flake height, so none is reported. "
            "Crop to a region with flat substrate and a flat flake top, or measure a step profile by hand."
        )
    rows, above, top, sub = found["rows"], found["above"], found["top"], found["sub"]
    height = top["plateau_nm"]
    for r in rows:
        r["area_um2"] *= dx * dy
    stats = [
        result("Plateaus above substrate", len(above)),
        result("Substrate roughness (robust SD)", found["roughness"], "nm"),
        result("Flake coverage", sum(r["area_pct"] for r in above), "%"),
        result("Substrate share of the field", sub["area_pct"], "%"),
        result("Field outside any plateau", found["outside"], "%"),
        result("Scan-line offset SD", ragged, "nm"),
    ]
    ground = {
        "substrate curved": "a curved background (second order) fitted to the substrate level only",
        "shared curved": "a tilt and bow shared by all plateaus",
        "shared plane": "a tilt shared by all plateaus",
    }[found["model"]]
    pick = dict(auto=f"the lowest plateau that covers at least {100 * BARE:.0f} % of the field", lowest="the lowest plateau", largest="the plateau with the largest area")[choice]
    note = (
        f"Tilt from the most common local slope, then {ground}. Substrate: {pick}. Plateaus are found from the height histogram without the layer thickness; "
        f"a pixel belongs to a plateau when it lies within {PLATEAU:g} standard deviations of it, and height and SD of a plateau come from all of its pixels. "
        f"Layers = (height − {offset:g} nm) / {unit_cell:g} nm, rounded. "
        "Tapping-mode heights of the first layer on oxide often exceed the crystal spacing through adsorbates and tip-sample interaction: "
        "confirm with Raman, optical contrast or a folded edge, and set the first-layer offset from a known monolayer."
    )
    if found["lined"]:
        stats.append(result("Scan lines with too few plateau pixels", found["without"]))
        note += (
            f" Scan lines were aligned by the most common height difference between lines 1, 2, 4 and so on up to {found['far']} lines apart, then each line on the pixels of the plateaus it holds "
            f"(line offsets {ragged:.3g} nm SD; {found['without']} of {h} lines hold too few plateau pixels and take the offset of their neighbours). "
            "A flake edge that runs along a whole scan line cannot be told from a line offset and is removed with it."
        )
    elif ragged > max(3 * floor, 0.05 * found["gap"]):
        note += f" Scan-line offsets of {ragged:.3g} nm SD were left in place."
    if other is not None:
        note += f" For comparison, {way} " + (f"the dominant flake height is {other['top']['plateau_nm']:.4g} nm." if good(other) else "no flake height can be reported.")
    if "line" in found:
        stats += [
            result("Dominant flake height from line-by-line differences", found["line"], "nm"),
            result("Its spread between scan lines", found["scatter"], "nm"),
            result("Scan lines with flake and substrate", found["lines"]),
        ]
        if not sound(found):
            note += (
                f" Caution: within single scan lines the dominant flake stands {found['line']:.4g} nm above the substrate of the same line, against {height:.4g} nm between the two plateaus. "
                "The difference comes from the background or from offsets between scan lines; treat the flake height as indicative."
            )
    else:
        note += (
            " Caution: no scan line holds both the dominant flake and enough bare substrate, so its height rests on the slow scan axis alone, where drift and offsets between scan lines look like a step. "
            "Rescan with the fast axis across the flake edge."
        )
    stats.append(result("Substrate level between parts of the field, largest deviation", found["uneven"], "nm"))
    if found["uneven"] > near(top):
        note += (
            f" Caution: after the background the substrate level still differs by up to {found['uneven']:.3g} nm between the parts of a 6 × 6 grid, "
            "so the background is not removed well; treat the flake height as indicative."
        )
    if found["model"] != "shared plane":
        flat = attempt(found["lined"], True)
        if good(flat):
            change = flat["top"]["plateau_nm"] - height
            stats.append(result("Flake height change with a plane background", change, "nm"))
            # A bow that is real shows on the substrate when only a plane is removed. Where it does not, the curvature is carried under the flake from elsewhere.
            if abs(change) > near(top) and flat["uneven"] < 0.25 * abs(change):
                note += (
                    f" Caution: with a plane instead of the curved background the dominant flake height is {flat['top']['plateau_nm']:.4g} nm ({100 * change / height:+.0f} %), "
                    f"although the substrate is as level with the plane (within {flat['uneven']:.3g} nm). The curvature under the flake is not measured; treat the height as indicative."
                )
    # An uneven or tilted flake top shows as a run of levels that lie closer together than three times their own scatter.
    chain, chains = [above[0]], []
    for r in above[1:] + [None]:
        if r is not None and r["plateau_nm"] - chain[-1]["plateau_nm"] < PLATEAU * max(r["sd_nm"], chain[-1]["sd_nm"]):
            chain.append(r)
            continue
        chains += [chain] if len(chain) >= 3 else []
        chain = [r]
    for chain in chains:
        note += (
            f" Caution: {len(chain)} levels from {chain[0]['plateau_nm']:.4g} to {chain[-1]['plateau_nm']:.4g} nm lie closer together than {PLATEAU:g} times their own scatter "
            f"({sum(r['area_pct'] for r in chain):.3g} % of the field together). A tilted, wrinkled or uneven flake top shows as such a run of levels: "
            "read it as one flake with heights in that range, not as separate layer numbers."
        )
    larger = max(above, key=lambda r: r["area_pct"])
    if choice == "auto" and larger["area_pct"] > 2 * sub["area_pct"]:
        note += (
            f" Caution: the level taken as the substrate covers {sub['area_pct']:.3g} % of the field, the level {larger['plateau_nm']:.4g} nm above it {larger['area_pct']:.3g} %. "
            "That is right for a flake that fills most of the field. If the larger level is the substrate and the lower one a trench, a pit or the shadow that tall features leave along the scan lines, "
            "choose the plateau with the largest area as the substrate."
        )
    below = [r for r in rows if r["level"] == "below substrate"]
    if below:
        note += (
            f" Caution: {len(below)} level{'s lie' if len(below) > 1 else ' lies'} below the one taken as the substrate (lowest {below[0]['plateau_nm']:.4g} nm, {sum(r['area_pct'] for r in below):.2g} % of the field): "
            "pits, or the true substrate where the flake fills most of the field. In that case choose the lowest plateau as the substrate."
        )
    if quantum and height < 4 * quantum:
        note += (
            f" Caution: the file stores heights in steps of {quantum:.3g} nm and the dominant flake stands only {height / quantum:.1f} of them above the substrate; the height is resolved coarsely."
        )
    if top["sd_nm"] > 0.5 * unit_cell:
        note += f" Caution: heights on the dominant flake scatter by {top['sd_nm']:.3g} nm (SD), more than half a layer of {unit_cell:g} nm, so its layer number is approximate."
    if found["fine"] > unit_cell / 3 and height < 50 * unit_cell:
        note += (
            f" Caution: the substrate level is {found['fine']:.3g} nm wide (SD, after the noise filter), more than a third of a layer of {unit_cell:g} nm. Levels one layer apart merge at this width, "
            "so a thin flake can be hidden in the substrate level, and the heights of the others are then too low by up to a layer."
        )
    if sub["area_pct"] < 10:
        note += f" Caution: the substrate level covers only {sub['area_pct']:.2g} % of the field, so the background and the zero of height rest on few pixels."
    stats += [result(f"{r['layers']} layer plateau", r["plateau_nm"], "nm") for r in above[:8]]
    return dict(stats=stats, note=note, rows=rows, counts=found["counts"], edges=found["edges"], shown=found["shown"], value=height)


def cautions(note):
    """The cautions that close the note of a level analysis, each without the word that opens it."""
    return [c.strip()[:1].upper() + c.strip()[1:] for c in note.split(" Caution: ")[1:]]


def run(a, v, m, p):
    p = dict(p, task="texture", level="none")
    z, dx, dy, _, _ = afm.surface(a, p)
    h, w = z.shape
    task = p.get("mode", "terraces")
    if task not in ("terraces", "flakes"):
        fail("Unknown level analysis.")
    unit_cell = num(p, "unit_nm", 0.3905, 1e-4, 1e4, "Expected step or layer height")
    if task == "terraces":
        align = p.get("rows", "auto")
        if align not in ("auto", "median", "none"):
            fail("Unknown scan-line alignment.")
        sigma = noise(z)
        jump, ragged = scanlines(z)
        # The running total of the line offsets is the baseline of every scan line. Its tilt and bow along the slow axis belong to the
        # surface; what is left is line noise and drift. Pixel noise alone makes each line median scatter by 1.2533 sigma / sqrt(width), and the
        # running total of their differences then wanders as a random walk whose spread after the quadratic fit is sqrt(3 n / 70) of one step.
        # Aligned lines are tried only when the baseline wanders by more than three times that and by more than 5 % of the expected step:
        # less costs under 5 % of the bunching, and aligning can then only do harm, because a step edge along the scan lines is taken for an offset.
        floor = 1.2533 * sigma / w**0.5
        drop = np.r_[0, np.cumsum(jump)]
        across = np.linspace(-1, 1, h)
        wander = float((drop - np.polyval(np.polyfit(across, drop, 2), across)).std())
        offsets = wander > 0.05 * unit_cell and wander > 3 * 2**0.5 * floor * (3 * (h - 1) / 70) ** 0.5
        drop = drop[:, None]

        def attempt(lined):
            try:
                return staircase(z - drop if lined else z, lined, unit_cell, sigma, dx, dy, np.zeros(h) if lined else drop[:, 0])
            except HTTPException as refusal:
                return refusal

        other = None
        if align != "auto" or not offsets:
            found = attempt(align == "median")
        else:
            # Both ways are measured in full. The better bunched one is reported, scan lines as recorded unless aligned ones bunch clearly better.
            plain, lined = attempt(False), attempt(True)
            if isinstance(plain, dict) and isinstance(lined, dict):
                found, other = (lined, plain) if lined["coherence"] > plain["coherence"] + 0.02 else (plain, lined)
                apart = abs(other["step"] - found["step"]) / found["step"]
                if apart > 0.02 and found["coherence"] - other["coherence"] < 0.1:
                    fail(
                        f"The step height depends on the scan-line alignment: {lined['step']:.4g} nm with aligned lines (bunching {lined['coherence']:.2f}) and "
                        f"{plain['step']:.4g} nm with the lines as recorded (bunching {plain['coherence']:.2f}), so no step height is reported. "
                        "Look whether step edges run along the scan lines, then choose the alignment yourself."
                    )
            else:
                # When neither is resolved the reason of the aligned pass counts, because the offsets are real.
                found, other = (plain, lined) if isinstance(plain, dict) else (lined, plain)
        if not isinstance(found, dict):
            raise found
        stats, note, rows, counts, edges = (
            found["stats"] + [result("Scan-line offset SD", ragged, "nm"), result("Scan-line baseline wander SD", wander, "nm")],
            found["note"],
            found["rows"],
            found["counts"],
            found["edges"],
        )
        warned = cautions(note)
        if found["lined"]:
            note += (
                f" Scan lines were aligned by the median of differences to the line before, then by their mean distance from the levels (line offsets {ragged:.3g} nm SD"
                + (f"; the line baseline wanders by {wander:.3g} nm SD, {100 * wander / unit_cell:.0f} % of the expected step" if align == "auto" else "")
                + "). A step edge that runs along a scan line cannot be told from a line offset and is removed with it."
            )
        elif max(ragged, wander) > 0.03 * unit_cell:
            note += f" Scan-line offsets of {ragged:.3g} nm SD and a baseline wander of {wander:.3g} nm SD were left in place."
        if other is not None:
            way = "with the scan lines as recorded" if found["lined"] else "with aligned scan lines"
            note += (
                f" For comparison, {way} the step height is {other['step']:.4g} nm at a bunching of {other['coherence']:.2f}."
                if isinstance(other, dict)
                else f" For comparison, {way} no step height can be reported."
            )
        shown, title, value, unit = found["shown"], "Step height", found["step"], "nm"
        # Shown next to the value: the standard uncertainty within this scan, never less than the last digit displayed.
        extra = dict(uncertainty=max(round(float(found["doubt"]), 4), 0.0001))
    else:
        align, choice = p.get("rows", "auto"), p.get("substrate", "auto")
        if align not in ("auto", "median", "none"):
            fail("Unknown scan-line alignment.")
        if choice not in ("auto", "lowest", "largest"):
            fail("Unknown substrate choice.")
        found = flakes(z, dx, dy, unit_cell, num(p, "offset_nm", 0, -100, 100, "First-layer offset"), choice, align)
        stats, note, rows, counts, edges = found["stats"], found["note"], found["rows"], found["counts"], found["edges"]
        warned = cautions(note)
        shown, title, value, unit = found["shown"], "Dominant flake height", found["value"], "nm"
        extra = {}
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
        cautions=warned,
        **extra,
        illustration=image,
        caption=(
            f"Level index, purple (lowest) to yellow. Scan {dx * w:g} × {dy * h:g} nm."
            if task == "terraces"
            else f"Plateaus from the lowest (dark blue) to the highest (yellow); darkest purple belongs to no plateau. Scan {dx * w:g} × {dy * h:g} nm."
        ),
        method=f"Native heights × {p['dz']} nm/unit. " + note + " No tip deconvolution. Verify Z calibration on a step standard.",
    )
