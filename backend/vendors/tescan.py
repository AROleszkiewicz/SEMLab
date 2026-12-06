"""TESCAN: INI text ([MAIN], [SEM]) in TIFF tag 50431, or a sidecar .hdr with the same content. Lengths in metres, HV in volts."""
from .common import record, fmt, ini, flat, number, sidecar_kind

TAG = 50431


def read(tif, sidecar):
    tag = tif.pages[0].tags.get(TAG)
    d = ini(tag.value) if tag is not None and isinstance(tag.value, (bytes, bytearray, str)) else {}
    if not d.get('MAIN') and sidecar and sidecar_kind(sidecar) == 'tescan':
        d = ini(sidecar)
    main, sem = d.get('MAIN', {}), d.get('SEM', {})
    if not main and not sem:
        return None
    px = number(main.get('PixelSizeX', '')) or None
    py = number(main.get('PixelSizeY', '')) or None
    hv = number(sem.get('HV', sem.get('AcceleratorVoltage', '')))
    wd = number(sem.get('WD', ''))
    mag = number(main.get('Magnification', ''))
    xy = [number(sem['StageX']) * 1e3, number(sem['StageY']) * 1e3] if number(sem.get('StageX', '')) is not None and number(sem.get('StageY', '')) is not None else None
    return record('TESCAN', 'TESCAN MAIN.PixelSizeX / Y' + ('' if tag is not None else ' (.hdr)'), px * 1e9 if px else None, py * 1e9 if py else None,
                  voltage=fmt(hv / 1e3, 'kV') if hv else None, working_distance=fmt(wd * 1e3, 'mm') if wd else None,
                  magnification=f'{mag:g} x' if mag else None, detector=sem.get('Detector') or sem.get('Detector0'),
                  date=' '.join(x for x in (main.get('Date'), main.get('Time')) if x) or None, stage=xy, raw=flat(d))
