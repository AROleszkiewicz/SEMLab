"""Grain size of a polished and etched section: grain boundaries, line intercepts and planimetric count.

Boundaries are found as dark or bright lines (or as grey-level steps between grains) and closed by a watershed. The mean
lineal intercept comes from horizontal, vertical and diagonal test lines; the planimetric count follows Jeffries (grains cut
by the frame count half). ASTM grain size numbers use the published E112 relations. This is NOT a certified E112 or
E1382 procedure: twin boundaries, field selection and the number of fields are up to the user.
"""
from scipy import ndimage as ndi
from skimage.measure import regionprops
from skimage.morphology import local_minima, reconstruction
from skimage.segmentation import watershed

from core import *
from metrology import data_height


def boundary_map(x, how, s):
    """High on boundaries, in units of the image's grey range."""
    if how == 'steps':
        return ndi.gaussian_gradient_magnitude(x, s) * s * 2.5
    b = cv2.GaussianBlur(x, (0, 0), s)
    k = 2 * int(np.ceil(4 * s)) + 1                 # top-hat: keeps lines narrower than k, removes the tone of each grain
    el = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    return cv2.morphologyEx(b, cv2.MORPH_BLACKHAT if how == 'dark' else cv2.MORPH_TOPHAT, el)


def test_lines(lab, step):
    """Label sequences along parallel test lines in 4 directions: {angle: (length of one pixel step, [sequences])}."""
    H, W = lab.shape
    diag = range(-H + 20, W - 20, round(step * 1.4))
    return {0: (1, [lab[y] for y in range(step // 2, H, step)]), 90: (1, [lab[:, x] for x in range(step // 2, W, step)]),
            135: (2 ** .5, [np.diagonal(lab, o) for o in diag]), 45: (2 ** .5, [np.diagonal(lab[:, ::-1], o) for o in diag])}


def run(a, v, m, p):
    from process import num
    how = p.get('boundary') or 'dark'
    if how not in ('dark', 'bright', 'steps'):
        fail('Boundary type must be dark, bright or steps.')
    s = num(p, 'sigma', 1.5, .5, 20, 'Smoothing σ')
    h = num(p, 'sensitivity', 10, 1, 60, 'Boundary strength (%)') / 100
    amin = num(p, 'min_area', 50, 1, 1e6, 'Smallest grain (px²)')
    H = data_height(v)
    x = v[:H].astype(np.float32)
    lo, hi = np.percentile(x, [.5, 99.5])
    x = np.clip((x - lo) / max(hi - lo, 1), 0, 1)
    e = boundary_map(x, how, s)
    basin = local_minima(np.rint(reconstruction(e + h, e, 'erosion') * 1e5).astype(np.int32), connectivity=2)      # basins at least h deep
    lab = watershed(e, ndi.label(basin, np.ones((3, 3)))[0])
    small = np.flatnonzero(np.bincount(lab.ravel()) < amin)
    small = small[small > 0]
    if len(small):                                  # give fragments to their neighbours
        mk = np.where(np.isin(lab, small), 0, lab)
        lab = watershed(e, mk)
    rg = regionprops(lab)
    if len(rg) < 3:
        fail('Fewer than 3 grains found. Lower the boundary strength or change the boundary type.')
    W = v.shape[1]
    inner = [r for r in rg if r.bbox[0] > 0 and r.bbox[1] > 0 and r.bbox[2] < H and r.bbox[3] < W]
    px = m.get('pixel')
    k, unit = (px / 1000, 'µm') if px else (1, 'px')
    # Total line length / number of boundary crossings: unbiased by the frame, unlike the mean of complete chords.
    L = N = 0
    per = []
    for f, rows in test_lines(lab, max(4, int(np.sqrt(H * W / len(rg)) / 3))).values():
        l_, n_ = sum((len(r) - 1) * f for r in rows), sum(int(np.count_nonzero(np.diff(r))) for r in rows)
        L += l_; N += n_
        per.append(l_ / max(n_, 1))
    if N < 10:
        fail('Too few boundary crossings. Use a lower magnification so more grains are visible.')
    mli = L / N
    ngr = len(inner) + (len(rg) - len(inner)) / 2
    u = mli * .7 / np.sqrt(max(ngr, 1))             # each grain is crossed by several lines, so grains (not crossings) are independent; relative spread of chords ≈ 0.7
    NA = ngr / (H * W * k * k)
    area = np.array([r.area for r in inner], float) * k * k
    ecd = 2 * np.sqrt(area / np.pi)
    stats = [result('Mean lineal intercept', mli * k, unit, u=round(u * k, 4)), result('Grains counted (cut ones half)', ngr, ''), result('Mean grain area', 1 / NA, unit + '²')]
    out = {}
    if px:
        Gi, Gp = -6.643856 * np.log10(mli * k / 1000) - 3.288, 3.321928 * np.log10(NA * 1e6) - 2.954
        out = dict(G_intercept=round(Gi, 2), G_planimetric=round(Gp, 2))
        stats += [result('Grain size number G (intercept)', Gi, '', u=round(6.643856 / np.log(10) * u / mli, 2)), result('Grain size number G (planimetric)', Gp, '')]
    if len(ecd):
        stats += [result('Median grain diameter (ECD)', np.median(ecd), unit), result('SD of grain diameter (ECD)', ecd.std(ddof=1) if len(ecd) > 1 else 0, unit)]
    ani = max(per) / min(per)
    stats.append(result('Intercept ratio between directions', ani, ''))
    stats.append(result('Planimetric density',NA,unit+'⁻²'))
    if len(ecd):
        stats.append(result('Largest interior grain (ECD)',max(ecd),unit))
    counts, edges = np.histogram(ecd, 'auto') if len(ecd) else ([], [])
    if len(counts) > 40:
        counts, edges = np.histogram(ecd, 40)
    line = np.zeros(lab.shape, bool)
    line[:, 1:] |= lab[:, 1:] != lab[:, :-1]; line[1:] |= lab[1:] != lab[:-1]
    layer = np.zeros((*v.shape, 4), np.uint8)
    layer[:H][line] = (60, 220, 90, 255)
    few = '' if ngr >= 50 else f' Only {ngr:g} grains: at least 50 per field are recommended.'
    return result('Mean grain intercept', mli * k, unit, kind='grainsize', u=round(u * k, 4), stats=stats, grains=len(rg), overlay=png(layer), data_height=int(H), size_unit=unit, **out,
                  histogram=dict(edges=[round(float(q), 5) for q in edges], counts=[int(q) for q in counts], unit=unit),
                  method=f'Boundaries as {dict(dark="dark lines", bright="bright lines", steps="grey-level steps")[how]} (σ = {s:g} px, strength {100 * h:g} %), closed by watershed. Intercept = test-line length ÷ boundary crossings in 4 directions; planimetric count after Jeffries. G from the ASTM E112 relations, but this is not a certified E112/E1382 test. The uncertainty covers counting only, not wrongly drawn or missed boundaries: check the green lines.' + few)
