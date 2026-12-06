"""Exported image copies with a burned-in scale bar (the original file is never changed)."""
import numpy as np
import pytest
from fastapi import HTTPException

import burnin


@pytest.mark.parametrize('nm,txt', [(500, '500 nm'), (1000, '1 µm'), (2000, '2 µm'), (20000, '20 µm'), (5e6, '5 mm')])
def test_labels(nm, txt):
    assert burnin.label(nm) == txt


@pytest.mark.parametrize('w,px,expect', [(1024, 73.31, 10000), (1024, 6.237, 1000), (320, 10, 500), (2048, 1.0, 200)])
def test_nice_length_is_1_2_5_near_a_fifth_of_the_width(w, px, expect):
    assert burnin.nice_length(w * px) == expect


def test_bar_has_the_calibrated_length_and_original_is_untouched():
    v = np.full((300, 400), 30, np.uint8)
    v[260:] = 200                                     # info bar
    v.setflags(write=False)
    out = burnin.render(v, 10.0, data_height=260)
    assert out.shape[:2] == (260, 400)                # bar cropped
    assert np.all(v[:260] == 30)
    white = np.all(out >= 250, axis=2)
    rows = np.nonzero(white.sum(1) > 30)[0]
    run = white[rows[len(rows) // 2]].sum()
    assert abs(run - burnin.nice_length(400 * 10) / 10) <= 1    # 500 nm at 10 nm/px = 50 px


def test_keep_info_bar_and_uncalibrated():
    v = np.zeros((100, 100), np.uint8)
    assert burnin.render(v, 5.0, data_height=80, crop_bar=False).shape[:2] == (100, 100)
    with pytest.raises(HTTPException):
        burnin.render(v, None, data_height=100)
