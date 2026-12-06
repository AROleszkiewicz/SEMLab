"""Hitachi: [SemImageFile] key=value text, in a sidecar .txt or in the TIFF ImageDescription.
PixelSize in nm, AcceleratingVoltage in volts, WorkingDistance in µm."""
from .common import record, fmt, number, parse_length, NR


def _kv(text):
    out = {}
    for line in text.splitlines():
        if '=' in line and not line.lstrip().startswith(';'):
            k, v = line.split('=', 1)
            out[k.strip()] = v.strip()
    return out


def read(tif, sidecar):
    desc = tif.pages[0].description or ''
    text = desc if '[SemImageFile]' in desc else sidecar if sidecar and '[SemImageFile]' in sidecar else None
    if not text:
        return None
    d = _kv(text)
    ps = d.get('PixelSize', '')
    px = parse_length(ps) or number(ps) or None        # bare number = nm (Hitachi convention)
    hv, wd, mag = number(d.get('AcceleratingVoltage', '')), number(d.get('WorkingDistance', '')), number(d.get('Magnification', ''))
    wd_unit = d.get('WorkingDistance', '').split()[-1] if d.get('WorkingDistance', '').split()[1:] else 'um'
    return record('Hitachi', 'Hitachi PixelSize' + (' (ImageDescription)' if text is desc else ' (.txt)'), px, px,
                  voltage=fmt(hv if 'kv' in d.get('AcceleratingVoltage', '').lower() else hv / 1e3, 'kV') if hv else None,
                  working_distance=fmt(wd / (1e3 if wd_unit.lower().startswith(('u', 'µ')) else 1), 'mm') if wd else None,
                  magnification=f'{mag:g} x' if mag else None, detector=d.get('SignalName') or NR,
                  date=' '.join(x for x in (d.get('Date'), d.get('Time')) if x) or None, raw=d)   # stage units differ between models: kept in raw only
