"""Images made by SEMLab itself (processing, stack projections): calibration and provenance from ImageDescription JSON."""
import json

from .common import record


def read(tif, sidecar):
    d = tif.pages[0].description or ''
    if not d.startswith('{"semlab"'):
        return None
    try:
        j = json.loads(d)
        px = float(j['pixel_nm']) if j.get('pixel_nm') else None
    except (ValueError, KeyError, TypeError):
        return None
    if px is not None and not 1e-4 <= px <= 1e7:
        px = None
    pick = lambda k, t: j.get(k) if isinstance(j.get(k), t) else t()        # noqa: E731
    par = [str(p.get('name')) for p in pick('parents', list) if isinstance(p, dict)]
    steps = [s for s in pick('steps', list) if isinstance(s, dict)]
    meta = {k: v for k, v in pick('meta', dict).items() if k in ('voltage', 'magnification', 'working_distance', 'detector', 'date') and isinstance(v, str)}
    from process import text
    raw = {'Made from': ', '.join(par), 'Processing': text([{'name': 'Step', 'do': '', **s} for s in steps]), 'Parent calibration': str(j.get('calibration') or 'none')}
    return record('SEMLab (derived)', 'Carried over from ' + (par[0] if par else 'the parent image'), px, px, raw=raw, derived=dict(parents=par, processing=raw['Processing']),
                  note=None if px else 'The parent image was not calibrated. Measurements are in pixels unless you set the pixel size.', **meta)
