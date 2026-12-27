"""Shared helpers for quantitative field comparisons."""

from core import *
from metrology import data_height


def roi(v, m):
    return v if m.get("vendor") == "SEMLab (derived)" else v[: data_height(v)]


def number(p, key, default, lo, hi):
    x = float(p.get(key, default))
    if not lo <= x <= hi:
        fail(f"{key} must be between {lo} and {hi}.")
    return x


def layer(v, mask, color=(225, 162, 17, 140)):
    out = np.zeros((*v.shape, 4), np.uint8)
    out[: len(mask)][mask] = color
    return png(out)


def fields(a, v, m, p):
    yield p.get("image", "Current"), a, v, m
    for name, (x, y, z) in p.get("_fields", ()):
        yield name, x, y, z
