"""Any other TIFF: no calibration. The TIFF print resolution is deliberately ignored (it is not a pixel size)."""
from .common import record


def read(tif, sidecar):
    page = tif.pages[0]
    raw = {t.name: str(t.value)[:200] for t in page.tags.values() if t.code not in (273, 279, 320, 324, 325)}
    return record('Unknown', 'Uncalibrated', None, None, raw=raw,
                  note='No calibration metadata found. Measurements are in pixels unless you set the pixel size.')
