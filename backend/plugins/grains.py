"""Bright connected objects (Otsu). The instrument info bar is excluded from the threshold, the counts and the overlay."""
from core import *
from skimage.measure import label
from metrology import data_height


def run(a, v, m, p):
    H = data_height(v)
    t, top = cv2.threshold(v[:H], 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    lab = label(top, connectivity=2)
    areas = np.bincount(lab.ravel())
    valid = areas >= int(p.get('minimum', 16))
    valid[0] = False
    mask = np.zeros(v.shape, bool)
    mask[:H] = valid[lab]
    areas = areas[valid]
    diam = 2 * np.sqrt(areas / np.pi) * (m['pixel'] or 1)
    rows = [result('Coverage', 100 * mask[:H].mean(), '%'),
            result('Mean equivalent diameter', diam.mean() if len(diam) else 0, 'nm' if m['pixel'] else 'px'),
            result('Otsu threshold', t, 'display DN')]
    layer = np.zeros((*mask.shape, 4), np.uint8)
    layer[mask] = [190, 80, 219, 140]
    bar = f' Instrument info bar below row {H} excluded.' if H < v.shape[0] else ''
    return result('Bright features', len(areas), 'objects', stats=rows, overlay=png(layer), data_height=H,
                  method='Otsu bright foreground; 8-connected; includes border objects. Not a crystallographic grain identification.' + bar)
