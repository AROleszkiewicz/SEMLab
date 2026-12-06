"""ZEISS SmartSEM: CZ_SEM text in TIFF tag 34118, parsed by tifffile."""
from .common import record, to_nm, NR


def read(tif, sidecar):
    d = tif.sem_metadata
    if not d:
        return None
    field = d.get('ap_image_pixel_size') or d.get('ap_pixel_size')
    px = to_nm(field[1], field[2]) if field and len(field) == 3 else None

    def f(k):
        return ' '.join(map(str, d[k][1:])) if k in d and isinstance(d[k], tuple) else NR
    stage = [float(d[k][1]) for k in ('ap_stage_at_x', 'ap_stage_at_y')] if 'ap_stage_at_x' in d and 'ap_stage_at_y' in d else None
    raw = {v[0] if isinstance(v, tuple) and v and isinstance(v[0], str) else k: ' '.join(map(str, v[1:])) if isinstance(v, tuple) else str(v) for k, v in d.items() if k}
    m = record('ZEISS', 'ZEISS CZ_SEM', px, px, voltage=f('ap_actualkv'), magnification=f('ap_mag'), working_distance=f('ap_wd'),
               detector=f('dp_detector_type'), date=f('ap_date'), stage=stage, raw=raw)
    if px is None:
        m['note'] = 'CZ_SEM metadata found, but the pixel size is missing or in an unknown unit.'
    return m
