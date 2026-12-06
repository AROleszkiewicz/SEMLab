"""Image copies for slides and papers: display view with a burned-in scale bar (ImageJ Analyze > Tools > Scale Bar).

The bar length is the 1-2-5 step closest to (not above) a fifth of the field width; its pixel length comes from
the calibrated pixel size. White bar and label on a dark backing box in the lower-right corner. The instrument
info bar is cropped by default. Only exported copies are drawn on; originals are never changed.
"""
import math

import cv2
import numpy as np

from core import fail


def nice_length(width_nm):
    target = width_nm / 5
    k = 10 ** math.floor(math.log10(target))
    return max(m * k for m in (1, 2, 5, 10) if m * k <= target * 1.0000001)


def label(nm):
    for f, u in ((1e6, 'mm'), (1e3, 'µm'), (1, 'nm')):
        if nm >= f:
            x = nm / f
            return f'{x:g} {u}'
    return f'{nm:g} nm'


def _text(img, s, org, scale, th, color=(255, 255, 255)):
    """cv2 cannot draw 'µ': draw it as a Greek mu built from 'u' with a descender."""
    x, y = org
    parts = s.split('µ')
    for i, part in enumerate(parts):
        if part:
            cv2.putText(img, part, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, th, cv2.LINE_AA)
            x += cv2.getTextSize(part, cv2.FONT_HERSHEY_SIMPLEX, scale, th)[0][0]
        if i < len(parts) - 1:
            w = cv2.getTextSize('u', cv2.FONT_HERSHEY_SIMPLEX, scale, th)[0][0]
            cv2.putText(img, 'u', (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, th, cv2.LINE_AA)
            cv2.line(img, (x + max(1, th // 2), y - int(10 * scale)), (x + max(1, th // 2), y + int(8 * scale)), color, th, cv2.LINE_AA)
            x += w


def text_size(s, scale, th):
    return cv2.getTextSize(s.replace('µ', 'u'), cv2.FONT_HERSHEY_SIMPLEX, scale, th)[0]


def render(v, pixel, data_height, crop_bar=True, bar=True):
    img = np.array(v[:data_height] if crop_bar else v, copy=True)
    img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR) if img.ndim == 2 else img
    if not bar:
        return img
    if not pixel:
        fail('This image has no pixel size; calibrate it first (Metadata > Calibration) or export without a scale bar.')
    H, W = data_height, img.shape[1]
    L = nice_length(W * pixel)
    n = int(round(L / pixel))
    s = max(H, W) / 1024
    th, scale = max(1, round(2 * s)), 0.7 * s
    txt = label(L)
    tw, tt = text_size(txt, scale, th)
    bh = max(3, round(8 * s))
    pad = round(10 * s)
    bw = max(n, tw) + 2 * pad
    boxh = pad * 3 + bh + tt
    x1, y1 = W - round(16 * s) - bw, H - round(16 * s) - boxh
    over = img.copy()
    cv2.rectangle(over, (x1, y1), (x1 + bw, y1 + boxh), (0, 0, 0), -1)
    img[:] = cv2.addWeighted(over, 0.55, img, 0.45, 0)
    if x1 < 0 or y1 < 0:
        return img                       # image too small for a legible bar: export without it
    bx = x1 + (bw - n) // 2
    by = y1 + pad * 2 + tt
    img[by:by + bh, bx:bx + n] = 255
    _text(img, txt, (x1 + (bw - tw) // 2, y1 + pad + tt), scale, th)
    return img
