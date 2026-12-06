"""Multi-step profile fit: every line (step) width and gap width along a profile with 1σ errors."""
import numpy as np
import pytest
from scipy.special import erf

from conftest import SAMPLES
from core import decode
from plugins import profile as P

LINES = [(300, 500), (800, 1150), (1300, 1800), (2050, 2150)]      # (left, right) edges in nm: widths 200, 350, 500, 100
SIG = 15.0


def synth(lines=LINES, noise=3.0, seed=0, bright=True, base=40.0, top=200.0, drift=0.0, x=None):
    x = np.arange(0, 2500, 5.0) if x is None else x
    y = np.full_like(x, base) + drift * x / x[-1]
    for a, b in lines:
        y += (top - base) / 2 * (erf((x - a) / (np.sqrt(2) * SIG)) - erf((x - b) / (np.sqrt(2) * SIG)))
    if not bright:
        y = base + top - y
    return x, y + np.random.default_rng(seed).normal(0, noise, len(x))


def by(f, kind):
    return [s for s in f['steps'] if s['kind'] == kind]


def test_steps_recover_every_line_and_gap_width():
    x, y = synth()
    f = P.fit('steps', x, y)
    lines, gaps = by(f, 'line'), by(f, 'gap')
    assert [round(s['width']) for s in lines] == pytest.approx([200, 350, 500, 100], abs=3)
    assert [round(s['width']) for s in gaps] == pytest.approx([300, 150, 250], abs=3)
    for s in lines + gaps:
        assert 0 < s['u'] < 2 and abs(s['width'] - (s['end'] - s['start'])) < 1e-6
    assert [s['index'] for s in lines] == [1, 2, 3, 4] and [s['index'] for s in gaps] == [1, 2, 3]
    assert len(f['edges']) == 8 and all(e['width_1090'] == pytest.approx(2.5631 * SIG, rel=.2) for e in f['edges'])
    names = {p['name']: p for p in f['params']}
    assert names['Lines'] ['value'] == 4 and names['Gaps']['value'] == 3
    assert names['Mean line width']['value'] == pytest.approx(287.5, abs=2)
    assert names['Mean pitch']['value'] == pytest.approx(np.mean(np.diff([(a + b) / 2 for a, b in LINES])), abs=2)
    assert f['r2'] > .99 and len(f['curve']) >= 300


def test_step_errors_match_scatter_over_noise_realisations():
    widths, us = [], []
    for seed in range(40):
        f = P.fit('steps', *synth(noise=6.0, seed=seed))
        w = by(f, 'line')[1]
        widths.append(w['width']); us.append(w['u'])
    sd = np.std(widths, ddof=1)
    assert np.mean(widths) == pytest.approx(350, abs=1.5)              # unbiased
    assert 0.6 < np.median(us) / sd < 1.6                              # reported 1σ is honest


def test_dark_lines_and_polarity():
    x, y = synth(bright=False)
    f = P.fit('steps', x, y, polarity='dark')
    assert [round(s['width']) for s in by(f, 'line')] == pytest.approx([200, 350, 500, 100], abs=3)
    g = P.fit('steps', x, y)                                           # bright: the dark lines become the gaps
    assert [round(s['width']) for s in by(g, 'gap')] == pytest.approx([200, 350, 500, 100], abs=3)


def test_partial_segments_at_the_ends_are_not_measured():
    x, y = synth(lines=[(-100, 200), (500, 800), (1100, 1400), (2300, 2700)])
    f = P.fit('steps', x, y)
    assert [round(s['width']) for s in by(f, 'line')] == pytest.approx([300, 300], abs=3)
    assert [round(s['width']) for s in by(f, 'gap')] == pytest.approx([300, 300, 900], abs=3)
    assert any('cut by the profile ends' in n for n in f['notes'])


def test_baseline_drift_and_range():
    x, y = synth(drift=30.0)
    f = P.fit('steps', x, y, lo=700, hi=1900)
    assert [round(s['width']) for s in by(f, 'line')] == pytest.approx([350, 500], abs=3)
    assert [round(s['width']) for s in by(f, 'gap')] == pytest.approx([150], abs=3)


def test_noise_spikes_do_not_create_steps():
    x, y = synth(noise=8.0, seed=3)
    y[100] += 60; y[260] -= 60                                         # single-sample spikes
    f = P.fit('steps', x, y)
    assert len(by(f, 'line')) == 4


def test_flat_profile_fails_cleanly():
    from fastapi import HTTPException
    x = np.arange(0, 1000, 5.0)
    with pytest.raises(HTTPException):
        P.fit('steps', x, 100 + np.random.default_rng(0).normal(0, 2, len(x)))


def test_real_image_steps_match_line_fit():
    a, v, m = decode((SAMPLES / 'Group_2_16.tif').read_bytes())
    s, y, sd, L = P.sample(a, np.array([[100.0, 300.0], [900.0, 300.0]]), 5)
    x = s * m['pixel']
    f = P.fit('steps', x, y)
    ln = P.fit('line', x, y)
    w = next(p['value'] for p in ln['params'] if p['name'].startswith('Line width'))
    assert len(by(f, 'line')) == 1 and by(f, 'line')[0]['width'] == pytest.approx(w, abs=3)


def test_steps_through_api_and_report():
    import uuid
    from fastapi.testclient import TestClient
    import report, server
    c = TestClient(server.app); c.headers['x-visitor-id'] = 'test-' + uuid.uuid4().hex
    x, y = synth()
    r = c.post('/api/fit', json=dict(model='steps', x=x.tolist(), y=y.tolist()))
    assert r.status_code == 200 and len(by(r.json(), 'line')) == 4
    ent = dict(image='a.tif', name='Line profile', value=2500, unit='nm', kind='profile', x=x.tolist(), series=y.tolist(), x_unit='nm', fit=r.json())
    rows = report.csv_rows([ent])
    assert sum(1 for q in rows if q[1].startswith('Line profile step fit: line ')) == 4
    assert sum(1 for q in rows if q[1].startswith('Line profile step fit: gap ')) == 3
