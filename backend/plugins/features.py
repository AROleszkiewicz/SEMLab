"""One-click feature detection: every feature with length, width, area, roughness, pitch and uncertainty."""
from core import *
import metrology as M


def run(a, v, m, p):
    cfg = M.settings(p)
    H, labels, feats = M.features(a, v, m, cfg)
    if not feats:
        fail('No features found. Lower the minimum area or switch feature polarity.')
    unit = 'nm' if m['pixel'] else 'px'
    lines = [f for f in feats if f['kind'] == 'line']
    stats = [result('Lines (aspect ≥ 3)', len(lines), 'objects')]
    for key, label in (('width', 'Mean line width'), ('ler', 'Mean edge roughness (3σ)'), ('lwr', 'Mean width roughness (3σ)'), ('pitch', 'Mean pitch')):
        vals = [f[key] for f in lines if f[key] is not None]
        if vals:
            stats.append(result(label, np.mean(vals), unit, n=len(vals), sd=round(float(np.std(vals)), 2)))
    return result('Detected features', len(feats), 'objects', kind='features', features_unit=unit, features=[M.public(f) for f in feats], stats=stats, data_height=H,
                  method=f"Gaussian σ {cfg['sigma']:g} px; edges at {cfg['level']:g} % between background and feature level, located on a sub-pixel contour; "
                         f"instrument info bar excluded below row {H}. Length and caliper width: minimum-area rectangle. Line width: mean edge-to-edge distance over the central 80 %. "
                         f"Roughness is 3σ about a straight-line fit and includes image noise. Uncertainty: ±{cfg['pixel_err']:g} px combined with the edge shift for a ±10 % change in edge level; "
                         "pixel-size calibration is not included.")
