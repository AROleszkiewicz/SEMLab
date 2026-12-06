"""Shared helpers for vendor readers: unit conversion, INI and key=value parsing, the result record."""
import configparser
import re

LENGTH_NM = {'pm': 1e-3, 'nm': 1, 'um': 1e3, 'µm': 1e3, 'μm': 1e3, 'mm': 1e6, 'cm': 1e7, 'm': 1e9}
NR = 'Not recorded'


def to_nm(value, unit):
    """Length with unit -> nm, or None for unknown units."""
    f = LENGTH_NM.get(str(unit).strip().replace('Âµ', 'µ'))
    try:
        return float(value) * f if f is not None else None
    except (TypeError, ValueError):
        return None


def parse_length(text):
    """'1.25 µm', '500nm', '2um' -> nm (None if not a length)."""
    m = re.match(r'\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([a-zA-Zµμ]+)\s*$', str(text).replace('Âµ', 'µ'))
    return to_nm(m.group(1), m.group(2)) if m else None


def number(text):
    m = re.search(r'[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?', str(text))
    return float(m.group()) if m else None


def fmt(v, unit, digits=4):
    return NR if v is None else f'{float(f"{v:.{digits}g}"):g} {unit}'


def ini(text):
    """Parse INI-like text that may have leading binary junk or no section header. Returns {section: {key: value}}."""
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode('latin-1', 'replace')
    i = text.find('[')
    text = text[i:] if i >= 0 else '[MAIN]\n' + text
    text = text.replace('\x00', '')
    cp = configparser.ConfigParser(strict=False, interpolation=None, delimiters=('=',))
    cp.optionxform = str
    try:
        cp.read_string(text)
    except configparser.Error:
        return {}
    return {s: dict(cp.items(s)) for s in cp.sections()}


def flat(d, prefix=''):
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(flat(v, f'{prefix}{k}.'))
        else:
            out[f'{prefix}{k}'] = str(v)
    return out


def square(px, py, tol=1e-3):
    """Pixel size when x and y agree within `tol` (relative), else None."""
    if px and py and px > 0 and py > 0 and abs(px - py) <= tol * max(px, py):
        return (px + py) / 2
    if px and py is None and px > 0:
        return px
    return None


def record(vendor, source, px=None, py=None, **kw):
    pixel = square(px, py if py is not None else px)
    note = None
    if px and py and pixel is None:
        note = f'Pixels are not square ({px:.4g} × {py:.4g} nm); measurements stay in pixels.'
    base = dict(vendor=vendor, pixel=pixel, pixel_x=px, pixel_y=py if py is not None else px, source=source if pixel else 'Uncalibrated',
                voltage=NR, magnification=NR, working_distance=NR, detector=NR, date=NR, stage=None, hfw=None, raw={}, note=note)
    base.update({k: v for k, v in kw.items() if v is not None})
    return base


def sidecar_kind(text):
    """Which vendor a companion text file belongs to, from its content: 'jeol', 'hitachi', 'tescan' or None."""
    head = text[:4000] if isinstance(text, str) else bytes(text[:4000]).decode('latin-1', 'replace')
    if re.search(r'^\s*\$\$?(CM|SM)_', head, re.M):
        return 'jeol'
    if '[SemImageFile]' in head:
        return 'hitachi'
    if '[MAIN]' in head or 'Device=TESCAN' in head:
        return 'tescan'
    return None
