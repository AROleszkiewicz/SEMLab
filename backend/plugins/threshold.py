"""Threshold, binary mask and histogram (ImageJ Image > Adjust > Threshold and Analyze > Histogram).

Works on display grey levels (0-255) above the instrument info bar, like the particle tool, so a threshold found
here can be passed straight to Particles. Automatic methods come from scikit-image (Otsu, Li, triangle, Yen, mean).
Optional clean-up, in this order: opening (removes specks), closing (bridges gaps), fill holes, drop regions
smaller than min_area_px. The mask is shown as a translucent layer; the original data are unchanged.
"""
from core import *
from metrology import data_height
from scipy import ndimage as ndi
from skimage import filters as skf
from skimage.measure import label
from skimage.morphology import disk, remove_small_objects

METHODS = dict(otsu=skf.threshold_otsu, li=skf.threshold_li, triangle=skf.threshold_triangle, yen=skf.threshold_yen,
               mean=skf.threshold_mean)
COLOR = (219, 120, 30, 130)        # BGRA, translucent blue


def _int(p, k, lo, hi, msg):
    try:
        x = int(p.get(k) or 0)
    except (TypeError, ValueError):
        fail(msg)
    if not lo <= x <= hi:
        fail(msg)
    return x


def run(a, v, m, p):
    method = p.get('method') or 'otsu'
    if method not in METHODS and method != 'manual':
        fail('Threshold method must be one of: ' + ', '.join([*METHODS, 'manual']) + '.')
    pol = p.get('polarity') or 'bright'
    if pol not in ('bright', 'dark'):
        fail("Polarity must be 'bright' or 'dark'.")
    op = _int(p, 'open_px', 0, 50, 'Opening radius must be 0–50 px.')
    cl = _int(p, 'close_px', 0, 50, 'Closing radius must be 0–50 px.')
    mn = _int(p, 'min_area_px', 0, 10 ** 7, 'Minimum area must be 0 px² or more.')
    H = data_height(v)
    img = v[:H]
    if method == 'manual':
        try:
            t = float(p.get('value'))
        except (TypeError, ValueError):
            fail('Enter a threshold value 0–255 for the manual method.')
        if not 0 <= t <= 255:
            fail('Manual threshold must be 0–255 (display grey levels).')
    else:
        t = float(METHODS[method](img))
    mask = img > t if pol == 'bright' else img <= t
    if op:
        mask = ndi.binary_opening(mask, disk(op))
    if cl:
        mask = ndi.binary_closing(mask, disk(cl), border_value=0) | mask
    if p.get('fill_holes'):
        mask = ndi.binary_fill_holes(mask)
    if mn:
        mask = remove_small_objects(mask, max_size=mn - 1)        # drop regions smaller than mn px²
    px = m.get('pixel')
    s2 = (px or 1.0) ** 2
    counts = np.bincount(img.ravel(), minlength=256)[:256]
    vals = img.astype(float)
    over = np.zeros((*v.shape, 4), np.uint8)
    over[:H][mask] = COLOR
    frac = 100 * float(mask.mean())
    return result('Threshold', t, 'grey level', kind='threshold', method_key=method,
                  polarity=pol, area_fraction=round(frac, 4), area=round(float(mask.sum()) * s2, 4),
                  area_unit='nm²' if px else 'px²', regions=int(label(mask, connectivity=2).max()), data_height=int(H),
                  histogram=dict(counts=counts.tolist(), edges=list(range(257)), unit='grey level'),
                  stats=dict(mean=round(float(vals.mean()), 4), sd=round(float(vals.std()), 4), median=float(np.median(vals)),
                             min=int(img.min()), max=int(img.max()), n=int(img.size)),
                  overlay=png(over),
                  method=f'{"Manual" if method == "manual" else method.capitalize()} threshold {t:.1f} on display grey levels '
                         f'({"above" if pol == "bright" else "at or below"} = foreground), rows 0–{H - 1} (info bar excluded); '
                         f'opening r={op} px, closing r={cl} px, fill holes {"on" if p.get("fill_holes") else "off"}, '
                         f'minimum region {mn} px². Histogram and statistics over the same rows.')
