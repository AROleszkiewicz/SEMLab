"""Thermo Fisher / FEI: INI metadata in TIFF tag 34680 (FEI_SFEG) or 34682 (FEI_HELIOS), parsed by tifffile."""
from .common import record, fmt, flat


def read(tif, sidecar):
    d = tif.fei_metadata
    if not d:
        return None
    scan, beam, stage, det, user = (d.get(k, {}) for k in ('Scan', 'Beam', 'Stage', 'Detectors', 'User'))
    px = float(scan.get('PixelWidth', 0) or 0) * 1e9 or None
    py = float(scan.get('PixelHeight', 0) or 0) * 1e9 or None
    hv = beam.get('HV') or d.get('EBeam', {}).get('HV')
    wd = stage.get('WorkingDistance') or d.get('EBeam', {}).get('WD')
    hfw = scan.get('HorFieldsize') or d.get('EBeam', {}).get('HFW')
    name = det.get('Name') or ''
    mode = det.get('Mode') or ''
    xy = [float(stage['StageX']) * 1e3, float(stage['StageY']) * 1e3] if 'StageX' in stage and 'StageY' in stage else None
    return record('Thermo Fisher / FEI', 'FEI Scan.PixelWidth / Height', px, py,
                  voltage=fmt(float(hv) / 1e3, 'kV') if hv else None,
                  magnification=f'HFW {fmt(float(hfw) * 1e6, "µm")}' if hfw else None,
                  hfw=float(hfw) * 1e9 if hfw else None,
                  working_distance=fmt(float(wd) * 1e3, 'mm') if wd else None,
                  detector=(f'{name} {mode}'.strip() or None),
                  date=' '.join(x for x in (str(user.get('Date', '')), str(user.get('Time', ''))) if x) or None,
                  stage=xy, raw=flat(d))
