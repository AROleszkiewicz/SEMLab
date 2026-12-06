"""Physical units end to end: tools measured on gratings of known pitch must report it in nm within 1 %."""
import json

import numpy as np
import pytest

from conftest import FIXTURES, fixture, sidecar_text
from core import decode
import plugins.features as features
import plugins.profile as profile
import plugins.distance as distance

EXP = json.loads((FIXTURES / 'expected.json').read_text())
STEMS = ['zeiss', 'thermo', 'tescan', 'jeol', 'hitachi']


def load(stem):
    return decode(fixture(stem + '.tif'), sidecar_text(stem))


@pytest.mark.parametrize('stem', STEMS)
def test_feature_pitch_and_width(stem):
    a, v, m = load(stem)
    px = EXP['pixel_nm'][stem]
    r = features.run(a, v, m, {})
    lines = [f for f in r['features'] if f['kind'] == 'line']
    assert len(lines) >= 10 and r['features_unit'] == 'nm'
    pitch = np.median([f['pitch'] for f in lines if f['pitch']])
    width = np.median([f['width'] for f in lines])
    assert pitch == pytest.approx(EXP['period_px'] * px, rel=.01)
    assert width == pytest.approx(EXP['width_px'] * px, rel=.06)
    assert r['data_height'] == EXP['size'][1] - EXP['bar_rows']


@pytest.mark.parametrize('stem', STEMS)
def test_profile_line_width(stem):
    a, v, m = load(stem)
    px = EXP['pixel_nm'][stem]
    r = profile.run(a, v, m, dict(points=[[56, 100], [84, 100]], width=9, fit='line'))
    w = next(p for p in r['fit']['params'] if p['name'].startswith('Line width'))
    assert w['value'] == pytest.approx(EXP['width_px'] * px, rel=.03)
    assert r["value"] == pytest.approx(28 * px)


@pytest.mark.parametrize('stem', STEMS)
def test_distance_in_nm(stem):
    a, v, m = load(stem)
    r = distance.run(a, v, m, dict(points=[[10, 50], [210, 50]]))
    assert r['unit'] == 'nm' and r['value'] == pytest.approx(200 * EXP['pixel_nm'][stem])


def test_line_cut_along_its_side_is_not_a_line():
    """A grating shifted so the first line is half outside the frame: that line must not enter width or pitch statistics."""
    a, v, m = load('zeiss')
    a2 = np.ascontiguousarray(np.roll(a, -10, axis=1)[:, :300])      # first line now spans x = -4..4: cut along its side
    v2 = np.ascontiguousarray(np.roll(v, -10, axis=1)[:, :300])
    r = features.run(a2, v2, m, {})
    lines = [f for f in r['features'] if f['kind'] == 'line']
    widths = [f['width'] for f in lines]
    assert min(widths) > .8 * EXP['width_px'] * 5.0              # no half-width line
    edge = [f for f in r['features'] if min(p[0] for p in f['box']) < 1]
    assert edge and all(f['kind'] != 'line' for f in edge)
    assert all(f['length_is_lower_bound'] for f in lines if f['truncated'])
