"""Drift registration of one image onto another (translation only), for image series and before/after pairs.

Phase correlation (OpenCV) of the mean-removed images under a Hann window, on rows above both info bars,
gives the sub-pixel shift (dx, dy) that moves the reference onto the moving image; its peak response (0–1)
is a confidence. Rotation and scale are not estimated: images must share magnification and scan rotation.
"""
import cv2
import numpy as np


def register(ref, mov):
    h = min(ref.shape[0], mov.shape[0])
    w = min(ref.shape[1], mov.shape[1])
    a = np.asarray(ref[:h, :w], np.float64)
    b = np.asarray(mov[:h, :w], np.float64)
    win = cv2.createHanningWindow((w, h), cv2.CV_64F)
    (dx, dy), resp = cv2.phaseCorrelate(a - a.mean(), b - b.mean(), win)
    return dict(dx=float(dx), dy=float(dy), response=float(resp))


def align(mov, dx, dy):
    """Shift the moving image back onto the reference grid (bilinear, borders replicated)."""
    M = np.float32([[1, 0, -dx], [0, 1, -dy]])
    return cv2.warpAffine(np.asarray(mov, np.float32), M, (mov.shape[1], mov.shape[0]), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE).astype(float)
