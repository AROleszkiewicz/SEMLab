"""DXF reading: layers, closed shapes and drawing units (regression for the Windows temp-file bug)."""
import os
import tempfile

from conftest import private
import server


def test_drawing_reads_sample_dxf_and_cleans_up():
    before = set(os.listdir(tempfile.gettempdir()))
    layers, nm = server.drawing(private('Group_2_EBL-1.dxf'))
    assert nm == 1000  # micrometre drawing units
    assert {'Layer_11', 'Layer_16', 'Markers'} <= set(layers)
    assert all(len(p) >= 3 for shapes in layers.values() for p in shapes)
    leftover = {n for n in set(os.listdir(tempfile.gettempdir())) - before if n.endswith('.dxf')}
    assert not leftover


def test_files_endpoint_lists_design():
    from fastapi.testclient import TestClient
    r = TestClient(server.app).get('/api/files', headers={'x-visitor-id': 'test-design'})
    assert r.status_code == 200
    d = next(f for f in r.json() if f['kind'] == 'design')
    assert d['nm_per_unit'] == 1000 and 'Markers' not in d['default_layers']
