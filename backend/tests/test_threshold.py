"""Threshold tool: automatic methods, manual value, polarity, morphology, histogram and image statistics."""
import numpy as np
import pytest
from fastapi import HTTPException

from plugins import threshold as Th

RNG = np.random.default_rng(5)


def scene(bar=False):
    """Dark background (60) with bright discs (200) covering a known area; optional info bar."""
    y, x = np.mgrid[:200, :240]
    disc = ((x - 60) ** 2 + (y - 60) ** 2 < 20 ** 2) | ((x - 170) ** 2 + (y - 120) ** 2 < 30 ** 2)
    v = np.where(disc, 200, 60) + RNG.normal(0, 6, disc.shape)
    if bar:
        v = np.vstack([v, np.full((30, 240), 250.0)])
    v = np.clip(v, 0, 255).astype(np.uint8)
    v.setflags(write=False)
    return v, disc


def run(v, **p):
    return Th.run(v, v, {'pixel': 2.0}, p)


@pytest.mark.parametrize('method', ['otsu', 'li', 'triangle'])
def test_auto_methods_find_the_discs(method):
    v, disc = scene()
    r = run(v, method=method)
    assert 60 < r['value'] < 200
    assert r['area_fraction'] == pytest.approx(100 * disc.mean(), abs=1.0)
    assert r['area'] == pytest.approx(disc.sum() * 4, rel=0.03) and r['area_unit'] == 'nm²'


@pytest.mark.parametrize('method', ['yen', 'mean'])
def test_other_methods_run(method):
    """Yen and mean are offered as in ImageJ; on a sparse bimodal scene they sit lower, so only the range is checked."""
    r = run(scene()[0], method=method)
    assert 0 <= r['value'] <= 255 and 0 < r['area_fraction'] < 100


def test_manual_and_dark_polarity_are_complementary():
    v, disc = scene()
    a = run(v, method='manual', value=130)
    b = run(v, method='manual', value=130, polarity='dark')
    assert a['value'] == 130 and a['area_fraction'] + b['area_fraction'] == pytest.approx(100, abs=0.01)


def test_histogram_and_statistics_exclude_the_info_bar():
    v, disc = scene(bar=True)
    r = run(v)
    assert sum(r['histogram']['counts']) == 200 * 240 and len(r['histogram']['counts']) == 256
    assert r['stats']['max'] < 250 and r['data_height'] == 200
    assert r['stats']['mean'] == pytest.approx(v[:200].mean(), abs=0.01)
    assert r['area_fraction'] == pytest.approx(100 * disc.mean(), abs=1.0)


def test_morphology_open_removes_specks_and_close_fills_gaps():
    v, disc = scene()
    w = np.array(v)
    w[5:7, 200:202] = 255                                # 2×2 speck
    w[60, 40:80] = 60                                    # 1-px dark scratch across a disc
    w.setflags(write=False)
    raw = run(w, method='manual', value=130)
    opened = run(w, method='manual', value=130, open_px=2)
    closed = run(w, method='manual', value=130, close_px=2)
    assert opened['regions'] < raw['regions']
    assert closed['area'] > raw['area']
    filled = run(w, method='manual', value=130, min_area_px=50)
    assert filled['regions'] == raw['regions'] - 1        # only the speck is dropped (the scratch splits one disc)


@pytest.mark.parametrize('p', [{'method': 'magic'}, {'method': 'manual'}, {'method': 'manual', 'value': 300},
                               {'polarity': 'grey'}, {'open_px': -1}])
def test_bad_parameters(p):
    v, _ = scene()
    with pytest.raises(HTTPException) as e:
        run(v, **p)
    assert e.value.status_code == 422
