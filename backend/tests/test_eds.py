"""EDS element-map overlays: element guess from file names, resampling to the SEM field of view, colour
composite, area fractions above threshold, fractions inside an ROI and the dominant element per particle."""
import numpy as np
import pytest
from fastapi import HTTPException

import eds_maps
from plugins import eds


def sem(h=160, w=200, bar=0):
    v = np.full((h + bar, w), 80, np.uint8)
    if bar:
        v[h:] = 255
    v.setflags(write=False)
    return v


def maps():
    """Maps at 1/4 resolution: Si fills the left half, O a centred square (rows 10–29, cols 15–34 at map scale)."""
    si = np.zeros((40, 50), np.uint8)
    si[:, :25] = 200
    o = np.zeros((40, 50), np.uint16)
    o[10:30, 15:35] = 1000
    return [('Si Ka1.png', si), ('sample_O.tif', o)]


def run(spec, bar=0, **p):
    v = sem(bar=bar)
    return eds.run(v, v, {'pixel': 10.0}, dict(maps=spec, _maps=maps(), **p))


@pytest.mark.parametrize('name,el', [('Si Ka1.png', 'Si'), ('Group_2_16_Ti.png', 'Ti'), ('O K.tif', 'O'), ('map 3.png', None),
                                     ('EDS_Fe-La.png', 'Fe'), ('Overview.png', None)])
def test_element_from_file_name(name, el):
    assert eds_maps.element(name) == el


def test_fractions_and_overlay():
    r = run([{'name': 'Si Ka1.png', 'element': 'Si', 'color': '#ff0000'}, {'name': 'sample_O.tif', 'element': 'O', 'color': '#00ff00'}])
    f = {e['element']: e for e in r['elements']}
    assert f['Si']['area_fraction'] == pytest.approx(50, abs=1)
    assert f['O']['area_fraction'] == pytest.approx(100 * 20 * 20 / (40 * 50), abs=1)
    assert r['overlay'].startswith('data:image/png') and r['kind'] == 'eds'
    assert f['Si']['map_size'] == [50, 40] and f['Si']['scale'] == pytest.approx(4)


def test_info_bar_is_left_clear_and_maps_cover_the_data_area():
    import base64
    import cv2
    r = run([{'name': 'Si Ka1.png', 'element': 'Si', 'color': '#ff0000'}], bar=30)
    ov = cv2.imdecode(np.frombuffer(base64.b64decode(r['overlay'].split(',')[1]), np.uint8), cv2.IMREAD_UNCHANGED)
    assert ov.shape[:2] == (190, 200) and ov[160:, :, 3].max() == 0
    assert ov[80, 10, 3] > 0 and ov[80, 190, 3] == 0                 # left half Si, right half not


def test_roi_and_particles():
    roi = [[0, 0], [99, 0], [99, 159], [0, 159]]                     # left half of the SEM image
    parts = [{'id': 1, 'contour': [[70, 50], [130, 50], [130, 110], [70, 110]]},   # inside the O square
             {'id': 2, 'contour': [[5, 5], [40, 5], [40, 30], [5, 30]]}]           # Si only
    r = run([{'name': 'Si Ka1.png', 'element': 'Si'}, {'name': 'sample_O.tif', 'element': 'O'}], roi=roi, particles=parts)
    rf = {e['element']: e['fraction'] for e in r['roi']}
    assert rf['Si'] == pytest.approx(100, abs=2)
    pd = {q['id']: q['dominant'] for q in r['particles']}
    assert pd == {1: 'O', 2: 'Si'}


def test_errors():
    with pytest.raises(HTTPException):
        run([])
    with pytest.raises(HTTPException):
        run([{'name': 'missing.png'}])
    with pytest.raises(HTTPException):
        run([{'name': 'Si Ka1.png', 'color': 'blue'}])
    with pytest.raises(HTTPException):
        run([{'name': 'Si Ka1.png', 'threshold': 2}])
