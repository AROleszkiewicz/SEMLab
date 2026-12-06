"""JEOL: sidecar .txt with `$KEY value` lines. Pixel size = $$SM_MICRON_MARKER length / $$SM_MICRON_BAR pixels,
or $$SM_PIXEL_SIZE / $CM_PIXEL_SIZE (nm) when present. Accelerating voltage in kV, WD in mm."""
from .common import record, fmt, number, parse_length, sidecar_kind


def _kv(text):
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('$'):
            k, _, v = line.partition(' ')
            out[k.lstrip('$')] = v.strip()
    return out


def read(tif, sidecar):
    if not sidecar or sidecar_kind(sidecar) != 'jeol':
        return None
    d = _kv(sidecar)
    px, how = None, None
    direct = d.get('SM_PIXEL_SIZE') or d.get('CM_PIXEL_SIZE')
    if direct and number(direct):
        px, how = parse_length(direct) or number(direct), 'pixel size'
    else:
        bar, marker = number(d.get('SM_MICRON_BAR', '')), parse_length(d.get('SM_MICRON_MARKER', ''))
        if bar and marker:
            px, how = marker / bar, 'micron bar'
    size = d.get('CM_FULL_SIZE', '').split()
    if px and len(size) == 2 and tif.pages[0].shape[1] != int(number(size[0]) or 0):
        px *= number(size[0]) / tif.pages[0].shape[1]          # image saved at a different size than the scan
    hv, mag = number(d.get('CM_ACCEL_VOLT', '')), number(d.get('CM_MAG', ''))
    wd = number(d.get('SM_WD', d.get('CM_WD', '')))
    return record('JEOL', f'JEOL {how} (.txt)' if how else 'JEOL', px, px, voltage=fmt(hv, 'kV') if hv else None,
                  magnification=f'{mag:g} x' if mag else None, working_distance=fmt(wd, 'mm') if wd else None,
                  detector=d.get('CM_SIGNAL'), date=' '.join(x for x in (d.get('CM_DATE'), d.get('CM_TIME')) if x) or None, raw=d)
