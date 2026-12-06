"""Orientation analysis with the structure tensor (OrientationJ-style), image area only.

Tensor J = Gaussian(σ)-weighted products of image gradients (x right, y up as displayed). Line direction =
gradient direction + 90°, CCW from +x as displayed, 0–180°. Dominant orientation and coherency from the
tensor summed over the image (energy-weighted); coherency = (λ1 − λ2)/(λ1 + λ2): 1 = perfectly aligned lines,
0 = isotropic. The histogram is the per-pixel line angle weighted by energy × coherency, 1° bins.
"""
from skimage.feature import structure_tensor

from core import *
from metrology import data_height


def run(a, v, m, p):
    try:
        sigma = float(p.get('sigma') or 2)
    except (TypeError, ValueError):
        fail('Window σ must be a number of pixels.')
    if not .5 <= sigma <= 50:
        fail('Window σ must be 0.5–50 px.')
    Hd = data_height(v)
    img = np.asarray(a[:Hd], float)
    if min(img.shape) < 8:
        fail('The image area is too small for orientation analysis.')
    Arr, Arc, Acc = structure_tensor(img, sigma=sigma, order='rc')
    Jxx, Jyy, Jxy = Acc, Arr, -Arc                       # display y axis points up
    e = Jxx + Jyy
    if e.sum() <= 0:
        fail('The image is flat; no orientation can be measured.')
    coh_px = np.sqrt((Jxx - Jyy) ** 2 + 4 * Jxy ** 2) / np.maximum(e, 1e-12)
    ang_px = (np.degrees(0.5 * np.arctan2(2 * Jxy, Jxx - Jyy)) + 90) % 180
    sx, sy, sxy = Jxx.sum(), Jyy.sum(), Jxy.sum()
    dom = float((np.degrees(0.5 * np.arctan2(2 * sxy, sx - sy)) + 90) % 180)
    coh = float(np.sqrt((sx - sy) ** 2 + 4 * sxy ** 2) / (sx + sy))
    w = e * coh_px
    counts, edges = np.histogram(ang_px, bins=180, range=(0, 180), weights=w)
    counts = counts / max(counts.sum(), 1e-12)
    hsv = np.zeros((*img.shape, 3), np.uint8)              # colour = angle, brightness = coherency × energy
    hsv[..., 0] = (ang_px).astype(np.uint8)
    hsv[..., 1] = 255
    hsv[..., 2] = np.clip(w / max(np.percentile(w, 99), 1e-12) * 255, 0, 255).astype(np.uint8)
    over = np.zeros((*v.shape, 4), np.uint8)
    over[:Hd, :, :3] = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    over[:Hd, :, 3] = np.clip(hsv[..., 2].astype(int) + 40, 0, 220)
    return result('Dominant orientation', round(dom, 2) % 180, '°', kind='orientation', coherency=round(coh, 4),
                  histogram=dict(counts=counts.round(6).tolist(), edges=edges.tolist(), unit='°'), sigma=sigma,
                  overlay=png(over), data_height=int(Hd),
                  method=f'Structure tensor (σ = {sigma:g} px) over rows 0–{Hd - 1} (info bar excluded). Line direction, '
                         'CCW from +x as displayed, 0–180°; coherency (λ1−λ2)/(λ1+λ2), 1 = aligned, 0 = isotropic. '
                         'Overlay colour = local direction, brightness = local energy × coherency.')
