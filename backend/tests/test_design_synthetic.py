"""M9: DXF alignment and anomaly rules on synthetic SEM images rendered from a known design and a known transform."""
import cv2
import numpy as np
import pytest

import metrology as M
from plugins import anomalies, design

PX = 25.0                       # nm per pixel
S = 1000 / PX                   # pixels per drawing unit (µm)
W, H = 720, 540
SS = 8                          # supersampling of the renderer


def rect(x, y, w, h):
    return np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], float)


# Asymmetric test cell (µm, y up as in the DXF): five lines (0.4 µm wide, 0.3 µm gaps), a pad, a square and an L marker,
# so every quarter turn and mirror state gives a different picture.
DESIGN = [rect(0.7 * i, 0, 0.4, 4) for i in range(5)] + [rect(4.5, 0, 3, 1.5), rect(4.5, 2.6, 1, 1), rect(-2.5, 3.5, 1.6, 0.4), rect(-2.5, 1.9, 0.4, 1.4)]
LAYERS = ['Lines'] * 5 + ['Pads'] * 2 + ['Marker'] * 2


def transform(k=0, mirror=False, extra_deg=0.0, scale=1.0, shift=(0, 0)):
    """Drawing -> pixel transform of the same family the aligner searches, plus a small extra rotation and scale."""
    A = S * scale * M._rot(90 * k + extra_deg) @ np.diag([-1.0 if mirror else 1.0, -1.0])
    c = np.concatenate(DESIGN).mean(0)
    t = np.array([W / 2, H * 0.45]) + np.asarray(shift, float) - A @ c
    return A, t


def render(A, t, skip=(), bridge=None, particle=None, seed=0):
    """Bright metal on a dark substrate with blur and noise; a 40 px info bar at the bottom like a real SEM frame."""
    big = np.zeros((H * SS, W * SS), np.uint8)          # area-exact rendering: fill at SS× and average down
    poly = lambda q: [np.round(((q @ A.T + t) + .5) * SS * 16 - 8).astype(np.int32)]  # noqa: E731
    for i, q in enumerate(DESIGN):
        if i not in skip:
            cv2.fillPoly(big, poly(q), 255, cv2.LINE_8, 4)
    if bridge is not None:          # metal across the gap between two lines, over 1.5 µm of their length
        i, j = bridge
        x0, x1 = DESIGN[i][:, 0].max(), DESIGN[j][:, 0].min()
        cv2.fillPoly(big, poly(rect(x0 - .05, 1.2, x1 - x0 + .1, 1.5)), 255, cv2.LINE_8, 4)
    if particle is not None:        # 10 px diameter disc
        cv2.circle(big, tuple(int(round((c + .5) * SS * 16 - 8)) for c in particle), 5 * SS * 16, 255, -1, cv2.LINE_8, 4)
    cover = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    img = 40 + cover * 150
    img = cv2.GaussianBlur(img, (0, 0), 1.0) + np.random.default_rng(seed).normal(0, 6, img.shape)
    v = np.clip(img, 0, 255).astype(np.uint8)
    v[H - 40:] = 235                                          # light info bar with dark text, as on ZEISS frames
    cv2.putText(v, 'EHT = 10.00 kV  WD = 5 mm  Mag = 10 KX', (10, H - 15), cv2.FONT_HERSHEY_SIMPLEX, .5, 0, 1)
    return v, v


def meta():
    return dict(pixel=PX, width=W, height=H)


def params(**kw):
    return dict(polys=DESIGN, poly_layers=LAYERS, nm_per_unit=1000.0, **kw)


def angle_diff(a, b):
    return abs((a - b + 180) % 360 - 180)


@pytest.mark.parametrize('k,mirror,extra,shift', [(0, False, 0, (0, 0)), (1, False, 0, (25, -10)), (2, True, 0, (-30, 12)),
                                                  (3, True, 1.5, (12, 8)), (1, True, -2.0, (-15, 20))])
def test_alignment_recovers_rotation_mirror_and_offset(k, mirror, extra, shift):
    A, t = transform(k, mirror, extra, shift=shift)
    a, v = render(A, t)
    r = design.run(a, v, meta(), params())
    got = np.asarray(r['matrix'])
    assert r['mirrored'] == bool(np.linalg.det(A) > 0)
    assert angle_diff(r['rotation'], np.degrees(np.arctan2(A[1, 0], A[0, 0]))) < 0.3
    c = np.concatenate(DESIGN).mean(0)                       # where the design centre lands, in pixels
    assert np.abs(got[:, :2] @ c + got[:, 2] - (A @ c + t)).max() < 1.0
    assert all(row['status'] == 'matched' for row in r['rows'])
    assert not r['ambiguous']
    assert r['value'] < 1.5 * PX                              # RMS edge deviation within ~1 px


def test_scale_error_is_reported_and_optionally_refined():
    A, t = transform(1, False, 0.5, scale=1.02)
    a, v = render(A, t)
    r = design.run(a, v, meta(), params())
    assert r['registration']['scale_ratio'] == pytest.approx(1.02, abs=0.004)
    assert abs(np.linalg.det(np.asarray(r['matrix'])[:, :2])) ** .5 == pytest.approx(S, rel=1e-6)   # default: scale fixed by calibration
    r2 = design.run(a, v, meta(), params(refine_scale=True))
    assert abs(np.linalg.det(np.asarray(r2['matrix'])[:, :2])) ** .5 == pytest.approx(S * 1.02, rel=0.004)
    assert r2['value'] < r['value']
    assert any(s['name'] == 'Fitted scale, SEM / design' and 'applied' in s['unit'] and 'not' not in s['unit'] for s in r2['stats'])


def test_refine_scale_ignores_implausible_scale():
    A, t = transform(0, False)
    a, v = render(A, t)
    r = design.run(a, v, meta(), params(refine_scale=True))
    assert abs(np.linalg.det(np.asarray(r['matrix'])[:, :2])) ** .5 == pytest.approx(S, rel=0.003)


def flags_of(kind, r):
    return [f for f in r['flags'] if f['type'] == kind]


def test_bridge_is_flagged_as_merged_with_proximity_effect_first():
    A, t = transform(1, False, shift=(10, 0))
    a, v = render(A, t, bridge=(1, 2))
    r = anomalies.run(a, v, meta(), params())
    f = flags_of('Merged features', r)
    assert len(f) == 1 and f[0]['title'] == 'Shapes 2 and 3 merged'
    assert f[0]['size'] == pytest.approx(300, abs=10)        # designed gap, nm
    assert 'proximity effect' in f[0]['causes'][0]['cause']
    assert f[0]['confidence'] >= 0.5


def test_missing_shape_is_flagged_with_under_exposure_first():
    A, t = transform(2, True)
    a, v = render(A, t, skip=(6,))
    r = anomalies.run(a, v, meta(), params())
    f = flags_of('Missing feature', r)
    assert len(f) == 1 and f[0]['title'] == 'Shape 7 missing'
    assert f[0]['causes'][0]['cause'].startswith('Under-exposure')
    assert not flags_of('Merged features', r)


def test_particle_outside_design_is_flagged():
    A, t = transform(0, False)
    far = np.array([60.0, 60.0])                              # corner of the field, away from every shape
    a, v = render(A, t, particle=far)
    r = anomalies.run(a, v, meta(), params())
    f = flags_of('Residue or particle', r)
    assert len(f) == 1
    assert np.hypot(f[0]['x'] - far[0], f[0]['y'] - far[1]) < 3
    assert f[0]['size'] == pytest.approx(250, rel=0.2)        # 10 px disc at 25 nm/px
    assert f[0]['causes'][0]['cause'].startswith('Metal flake')
    assert not flags_of('Missing feature', r) and not flags_of('Merged features', r)


def test_clean_pattern_has_no_defect_flags():
    A, t = transform(3, False, 1.0)
    a, v = render(A, t)
    r = anomalies.run(a, v, meta(), params())
    kinds = {f['type'] for f in r['flags']}
    assert not kinds & {'Merged features', 'Missing feature', 'Residue or particle', 'Unexpected metal', 'Incomplete lift-off pattern'}
