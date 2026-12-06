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
