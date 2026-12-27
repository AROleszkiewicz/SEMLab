"""Workspace image access with caches, so large collections stay fast.

- info(): metadata from the TIFF header only (no pixel decode), cached per file version.
- load(): full decode (pixels, display view, metadata), kept in a small LRU cache.
- thumb(): small JPEG preview, cached in memory and on disk under backend/cache/.
A file version is (path, size, mtime); a sidecar's version is part of the key, so adding a sidecar refreshes metadata.
Originals are only ever opened for reading.
"""
import hashlib
import io
import os
import threading
from collections import OrderedDict
from pathlib import Path

import cv2
import numpy as np
import tifffile

import vendors
import imports
from core import decode

CACHE_DIR = Path(os.environ.get('SEMLAB_DATA',Path(__file__).resolve().parent)) / 'cache'
_meta, _thumbs, _arrays = {}, {}, OrderedDict()
ARRAY_SLOTS = 4


def _version(p):
    st = p.stat()
    return (str(p), st.st_size, st.st_mtime_ns)


def key(path, side=None):
    return _version(path) + (_version(side) if side else ())


def _side_text(side):
    return side.read_text('latin-1') if side else None


def info(path, side=None):
    k = key(path, side)
    if k not in _meta:
        raw = path.read_bytes()
        with tifffile.TiffFile(io.BytesIO(raw)) as t:
            page = t.pages[0]
            kd = imports.kind(t)
            if kd == 'colour':
                a = imports.channels_last(page, page.asarray())
                shape, kd = a.shape[:2], 'image' if imports.equal_channels(a) is not None else 'colour'
            else:
                shape = page.shape[-2:] if len(page.shape) == 2 or int(page.samplesperpixel) == 1 else page.shape[:2]
            meta = vendors.read(t, _side_text(side))
            _meta[k] = dict(width=int(shape[1]), height=int(shape[0]), dtype=str(page.dtype), kind=kd, frames=imports.count(t),
                            sha256=hashlib.sha256(raw).hexdigest(), sidecar=side.name if side else None, **meta)
    return _meta[k]


def load(path, side=None):
    k = key(path, side)
    if k in _arrays:
        _arrays.move_to_end(k)
        return _arrays[k]
    a, v, m = decode(path.read_bytes(), _side_text(side))
    m['sidecar'] = side.name if side else None
    a.setflags(write=False); v.setflags(write=False)        # cached: tools must not edit pixels in place
    _arrays[k] = (a, v, m)
    while len(_arrays) > ARRAY_SLOTS:
        _arrays.popitem(last=False)
    return _arrays[k]


def thumb(path, side=None, size=160):
    k = key(path, side) + (size,)
    if k in _thumbs:
        return _thumbs[k]
    h = hashlib.sha1(repr(k).encode()).hexdigest()
    f = CACHE_DIR / f'{h}.jpg'
    if f.exists():
        _thumbs[k] = f.read_bytes()
        return _thumbs[k]
    with tifffile.TiffFile(path) as t:
        page = t.pages[0]
        a = page.asarray()
        if page.photometric.name == 'PALETTE' and page.colormap is not None:
            c = page.colormap
            if np.array_equal(c[0], c[1]) and np.array_equal(c[0], c[2]):
                a = c[0][a]
        v = a if a.dtype == np.uint8 else cv2.normalize(a.astype(np.float32), None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
        if page.photometric.name == 'MINISWHITE':
            v = 255 - v
        if v.ndim == 3:
            v = imports.gray(imports.channels_last(page, v)) if int(page.samplesperpixel) > 1 else v[0]
    s = size / max(v.shape)
    small = cv2.resize(v, (max(1, round(v.shape[1] * s)), max(1, round(v.shape[0] * s))), interpolation=cv2.INTER_AREA)
    data = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()
    CACHE_DIR.mkdir(exist_ok=True)
    tmp = f.with_suffix(f'.{os.getpid()}.{threading.get_ident()}.tmp')
    tmp.write_bytes(data)
    os.replace(tmp, f)                       # atomic: a concurrent reader never sees a partial JPEG
    prune()
    _thumbs[k] = data
    return data


def prune(limit_mb=200):
    """Keep the on-disk thumbnail cache under `limit_mb`, removing the oldest files first."""
    files = sorted(CACHE_DIR.glob('*.jpg'), key=lambda p: p.stat().st_mtime)
    total = sum(p.stat().st_size for p in files)
    while files and total > limit_mb * 1e6:
        p = files.pop(0); total -= p.stat().st_size; p.unlink(missing_ok=True)


def clear():
    _meta.clear(); _thumbs.clear(); _arrays.clear()
