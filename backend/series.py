"""Page-wise stack reductions. No resampling or reinterpretation of the stored axes."""

import numpy as np
from scipy import ndimage
from scipy.spatial.distance import cdist
from scipy.optimize import linear_sum_assignment
from core import fail
from process import num


def track(mask, previous, next_id, gate):
    lab, n = ndimage.label(mask)
    if n > 5000:
        fail("Too many components. Revise threshold or crop.")
    counts = np.bincount(lab.ravel())
    labels = np.flatnonzero(counts[1:] >= 5) + 1
    if len(labels) > 500:
        fail("Tracking is limited to 500 objects per frame.")
    xy = np.array(ndimage.center_of_mass(mask, lab, labels))[:, ::-1] if len(labels) else np.empty((0, 2))
    ids = {}
    if previous and len(xy):
        distance = cdist(np.array(list(previous.values())), xy)
        left, right = linear_sum_assignment(np.where(distance <= gate, distance, gate * 1000))
        keys = list(previous)
        ids = {j: keys[i] for i, j in zip(left, right) if distance[i, j] <= gate}
    current = {}
    rows = []
    for j, pt in enumerate(xy):
        ident = ids.get(j)
        if ident is None:
            ident = next_id
            next_id += 1
        current[ident] = pt
        rows.append(dict(track=ident, x_px=float(pt[0]), y_px=float(pt[1]), area_px=int(counts[labels[j]]), travel_px=float(np.linalg.norm(pt - previous[ident])) if ident in previous else None))
    return current, next_id, rows


def reduce_pages(pages, p):
    task = p.get("axis")
    if task not in ("time", "z", "energy"):
        fail("Select time, Z or energy explicitly.")
    if not 2 <= len(pages) <= 2000 or len(pages[0].shape) != 2 or np.prod(pages[0].shape) > 4e6 or len(pages) * np.prod(pages[0].shape) > 400e6:
        fail("Use 2–2000 same-sized grayscale TIFF pages up to 4 MP per plane and 400 MP total.")
    if task == "energy":
        start = num(p, "start", None, -100, 1000, "First energy")
        step = num(p, "step", None, 1e-8, 100, "Energy step")
        peak = num(p, "peak", None, -100, 1000, "Line centre")
        half = num(p, "half", None, step, 100, "Half window")
        energy = start + step * np.arange(len(pages))
        offset = (energy - peak) / half
        left, mid, right = (offset >= -3) & (offset < -1), abs(offset) <= 1, (offset > 1) & (offset <= 3)
        if min(left.sum(), mid.sum(), right.sum()) < 2 or offset[0] > -3 or offset[-1] < 3:
            fail("Include the full peak and both adjacent sidebands.")
        fraction = (energy[mid].mean() - energy[left].mean()) / (energy[right].mean() - energy[left].mean())
        weights = mid.astype(float) - mid.sum() * ((1 - fraction) * left / left.sum() + fraction * right / right.sum())
        net = np.zeros(pages[0].shape, float)
    else:
        threshold = num(p, "threshold", None, -1e15, 1e15, "Threshold")
    if task == "time":
        previous = {}
        next_id = 1
        gate = num(p, "gate", 10, 0.1, 1e4, "Motion limit")
        dt = num(p, "interval", None, 1e-9, 1e9, "Frame interval")
        dose = None
        if p.get("dose"):
            current = num(p, "current", None, 1e-9, 1e10, "Current")
            area = num(p, "area", None, 1e-9, 1e20, "Area")
            exposure = num(p, "exposure", None, 1e-12, dt, "Beam-on time")
            dose = current * 1e-12 * exposure / (1.602176634e-19 * area)
    rows = []
    tracks = []
    for i, page in enumerate(pages):
        z = page.asarray()
        if z.dtype.kind not in "buif" or not np.isfinite(z).all():
            fail("Invalid channel or missing values.")
        row = dict(frame=i + 1, mean=float(z.mean()))
        if task == "energy":
            if np.min(z) < 0:
                fail("Use nonnegative spectrum counts.")
            net += weights[i] * z
            row.update(energy_keV=float(energy[i]), counts=float(np.sum(z, dtype=float)))
        else:
            mask = z <= threshold
            row.update(dark_pct=float(100 * mask.mean()))
            if task == "time":
                previous, next_id, objects = track(mask, previous, next_id, gate)
                row.update(time_s=i * dt, objects=len(objects))
                if dose is not None:
                    row.update(cumulative_e_nm2=dose * (i + 1))
                tracks.extend(dict(frame=i + 1, time_s=i * dt, **obj) for obj in objects)
                if len(tracks) > 50000:
                    fail("More than 50,000 observations. Shorten the sequence.")
        rows.append(row)
    return dict(records=rows, tracks=tracks, axis=task), net if task == "energy" else None
