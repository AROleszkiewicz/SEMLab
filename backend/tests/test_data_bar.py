"""The Raith/Zeiss info bar (bottom rows) must not enter analysis results or overlays."""
import base64

import cv2
import numpy as np
import pytest

from conftest import SAMPLES
from core import decode
from metrology import data_height
import plugins.grains as grains
import plugins.fft as fft


def load(name):
    return decode((SAMPLES / name).read_bytes())


def overlay(r):
    return cv2.imdecode(np.frombuffer(base64.b64decode(r['overlay'].split(',')[1]), np.uint8), cv2.IMREAD_UNCHANGED)


@pytest.mark.parametrize('name', ['Group_2_10_120_1.tif', 'Group_2_16.tif', 'Group_2_23.tif'])
def test_data_bar_found(name):
    a, v, m = load(name)
    assert data_height(v) == 714


def test_no_bar_on_plain_image():
    v = np.random.default_rng(1).integers(0, 255, (100, 120), dtype=np.uint8)
    assert data_height(v) == 100


@pytest.mark.parametrize('name', ['Group_2_10_120_1.tif', 'Group_2_23.tif'])
def test_grains_ignore_bar(name):
    a, v, m = load(name)
    r = grains.run(a, v, m, {})
    o = overlay(r)
    assert r['data_height'] == 714
    assert (o[714:, :, 3] > 0).sum() == 0
    assert (o[:714, :, 3] > 0).sum() > 0


def test_fft_uses_image_area_only():
    a, v, m = load('Group_2_10_120_1.tif')
    r = fft.run(a, v, m, {})
    assert r['data_height'] == 714
    z = cv2.imdecode(np.frombuffer(base64.b64decode(r['spectrum'].split(',')[1]), np.uint8), cv2.IMREAD_UNCHANGED)
    assert z.shape == (714, 1024)
