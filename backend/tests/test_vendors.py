"""Vendor readers against synthetic fixtures with known calibration (see fixtures/make_fixtures.py)."""
import json

import pytest

from conftest import FIXTURES, fixture, sidecar_text
from core import decode
from vendors import sidecar_kind

EXP = json.loads((FIXTURES / 'expected.json').read_text())


def info(stem, with_sidecar=True):
    return decode(fixture(stem + '.tif'), sidecar_text(stem) if with_sidecar else None)[2]


@pytest.mark.parametrize('stem,vendor,source', [
    ('zeiss', 'ZEISS', 'ZEISS CZ_SEM'),
    ('thermo', 'Thermo Fisher / FEI', 'FEI Scan.PixelWidth / Height'),
    ('tescan', 'TESCAN', 'TESCAN MAIN.PixelSizeX / Y'),
    ('tescan_hdr', 'TESCAN', 'TESCAN MAIN.PixelSizeX / Y (.hdr)'),
    ('jeol', 'JEOL', 'JEOL micron bar (.txt)'),
    ('hitachi', 'Hitachi', 'Hitachi PixelSize (.txt)'),
    ('hitachi_embedded', 'Hitachi', 'Hitachi PixelSize (ImageDescription)'),
])
def test_vendor_pixel_size(stem, vendor, source):
    m = info(stem)
    assert m['vendor'] == vendor and m['source'] == source
    assert m['pixel'] == pytest.approx(EXP['pixel_nm'][stem])


@pytest.mark.parametrize('stem,kv,wd,det', [
    ('zeiss', '5.0 kV', '4.2 mm', 'InLens'),
    ('thermo', '10 kV', '5 mm', 'ETD SE'),
    ('tescan', '15 kV', '6.1 mm', 'SE'),
    ('jeol', '15 kV', '10 mm', 'SEI'),
    ('hitachi', '2 kV', '3.1 mm', 'SE(U)'),
])
def test_vendor_acquisition_fields(stem, kv, wd, det):
    m = info(stem)
    assert (m['voltage'], m['working_distance'], m['detector']) == (kv, wd, det)
    assert m['date'] != 'Not recorded' and m['raw']


def test_stage_positions_in_mm():
    assert info('zeiss')['stage'] == [12.5, 7.25]
    assert info('thermo')['stage'] == pytest.approx([1.0, 2.0])
    assert info('tescan')['stage'] == pytest.approx([10.5, -2.0])


def test_magnification_and_field_width():
    assert info('zeiss')['magnification'] == '60.00 K X'
    t = info('thermo')
    assert t['hfw'] == pytest.approx(800) and t['magnification'] == 'HFW 0.8 µm'
    assert info('hitachi')['magnification'] == '100000 x'


def test_sidecar_required_for_jeol_and_hitachi():
    for stem in ('jeol', 'hitachi', 'tescan_hdr'):
        m = info(stem, with_sidecar=False)
        assert m['pixel'] is None and m['source'] == 'Uncalibrated' and m['note']


def test_plain_and_anisotropic():
    p = info('plain')
    assert p['vendor'] == 'Unknown' and p['pixel'] is None
    a = info('fei_anisotropic')
    assert a['pixel'] is None and a['pixel_x'] == pytest.approx(2.5) and a['pixel_y'] == pytest.approx(3.0) and 'not square' in a['note']


def test_sidecar_kind():
    assert sidecar_kind(sidecar_text('jeol')) == 'jeol'
    assert sidecar_kind(sidecar_text('hitachi')) == 'hitachi'
    assert sidecar_kind(sidecar_text('tescan_hdr')) == 'tescan'
    assert sidecar_kind('0.0 1.0\n2.0 3.0\n') is None
