"""Drift / registration against a reference image of the series (needs `reference`, loaded by the server).

Shift of this image relative to the reference by phase correlation (registration.register), in px and physical
units. Layer: 'difference' = this image minus the aligned reference (blue darker, red brighter, grey unchanged),
or 'aligned' = the reference shifted onto this image, to blend or flicker with the layer opacity slider.
"""
import registration
from core import *
from metrology import data_height


def run(a, v, m, p):
    ref = p.get('_ref')
    if ref is None:
        fail('Choose a reference image to register against.')
    ra, rv, rm = ref
    mode = p.get('mode') or 'difference'
    if mode not in ('difference', 'aligned'):
        fail("Layer must be 'difference' or 'aligned'.")
    if ra.shape != a.shape:
        fail('Reference and image must have the same size in pixels.')
    px, rpx = m.get('pixel'), rm.get('pixel')
    if px and rpx and abs(px - rpx) / px > 0.01:
        fail(f'Pixel sizes differ ({rpx:g} vs {px:g} nm); registration needs the same magnification.')
    H = min(data_height(v), data_height(rv))
    r = registration.register(rv[:H], v[:H])
    al = registration.align(rv, -r['dx'], -r['dy'])            # reference moved onto this image
    over = np.zeros((*v.shape, 4), np.uint8)
    if mode == 'aligned':
        g = np.clip(al, 0, 255).astype(np.uint8)
        over[..., 0] = over[..., 1] = over[..., 2] = g
        over[..., 3] = 255
    else:
        d = v.astype(float) - al
        s = max(np.percentile(np.abs(d[:H]), 99), 1)
        t = np.clip(d / s, -1, 1)
        over[..., 2] = np.clip(128 + 127 * t, 0, 255)          # BGR: red = brighter now
        over[..., 0] = np.clip(128 - 127 * t, 0, 255)          # blue = darker now
        over[..., 1] = np.clip(128 - 90 * np.abs(t), 0, 255)
        over[..., 3] = 255
    over[H:] = 0
    sc = px or 1.0
    unit = 'nm' if px else 'px'
    conf = 'high' if r['response'] > 0.3 else 'medium' if r['response'] > 0.1 else 'low'
    return result('Drift vs ' + str(p.get('reference')), float(np.hypot(r['dx'], r['dy'])) * sc, unit, kind='drift',
                  dx=round(r['dx'] * sc, 4), dy=round(r['dy'] * sc, 4), dx_px=round(r['dx'], 3), dy_px=round(r['dy'], 3),
                  response=round(r['response'], 4), confidence=conf, reference=p.get('reference'), layer=mode, overlay=png(over),
                  method=f'Phase and cross-correlation (Hann window), refined by the enhanced correlation coefficient, of rows 0–{H - 1}; shift of this image relative to the reference '
                         f'(x right, y down); peak response {r["response"]:.2f} ({conf}). Translation only: rotation, scale and '
                         'non-linear scan distortion are not corrected.')
