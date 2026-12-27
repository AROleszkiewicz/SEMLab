"""Vendor metadata readers.

Each module exposes `read(tif, sidecar) -> dict | None`. `tif` is an open tifffile.TiffFile, `sidecar` is the text of a
companion metadata file with the same base name (or None). A reader returns None when the file is not from its vendor.
The first reader that recognises the file wins; `generic` always answers.

Returned keys: vendor, pixel (nm, square pixels only, else None), pixel_x, pixel_y (nm or None), source, voltage,
magnification, working_distance, detector, date, stage ([x, y] in mm or None), hfw (horizontal field width, nm or None),
raw (flat {key: value} strings for the inspector), note (why the image is uncalibrated, if it is).
"""
from . import semlab, zeiss, thermo, tescan, hitachi, jeol, generic
from .common import sidecar_kind

READERS = [semlab, zeiss, thermo, tescan, hitachi, jeol, generic]
SIDECAR_EXT = ('.txt', '.hdr')


def read(tif, sidecar=None):
    for r in READERS:
        m = r.read(tif, sidecar)
        if m:
            return m
    raise AssertionError('generic reader must always answer')


__all__ = ['read', 'sidecar_kind', 'SIDECAR_EXT']
