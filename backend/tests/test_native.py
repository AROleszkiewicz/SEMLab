"""Native readers: structure written by hand here, and cross-checks against ncempy and gwyfile when they are installed."""
import struct
import uuid
import shutil

import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import native
import server


def gwy_bytes(z, xreal, yreal, title='Height', z_unit='m'):
    """A minimal Gwyddion container assembled from the format description, independent of the reader."""
    def comp(name, kind, payload):
        return name.encode() + b'\0' + kind + payload

    def obj(name, body):
        return name.encode() + b'\0' + struct.pack('<I', len(body)) + body

    unit = lambda u: obj('GwySIUnit', comp('unitstr', b's', u.encode() + b'\0'))  # noqa: E731
    field = obj('GwyDataField', b''.join([
        comp('xres', b'i', struct.pack('<i', z.shape[1])), comp('yres', b'i', struct.pack('<i', z.shape[0])),
        comp('xreal', b'd', struct.pack('<d', xreal)), comp('yreal', b'd', struct.pack('<d', yreal)),
        comp('si_unit_xy', b'o', unit('m')), comp('si_unit_z', b'o', unit(z_unit)),
        comp('data', b'D', struct.pack('<I', z.size) + z.astype('<f8').tobytes())]))
    return b'GWYP' + obj('GwyContainer', comp('/0/data/title', b's', title.encode() + b'\0') + comp('/0/data', b'o', field))


def dm3_bytes(a, scale, unit):
    """A minimal DigitalMicrograph 3 file: one image with data, dimensions and axis calibrations."""
    def tag(name, body, kind=21):
        return bytes([kind]) + struct.pack('>H', len(name)) + name.encode() + body

    def group(entries):
        return b'\0\0' + struct.pack('>I', len(entries)) + b''.join(entries)

    def simple(code, fmt, v):
        return b'%%%%' + struct.pack('>II', 1, code) + struct.pack('<' + fmt, v)

    def string(sv):
        return b'%%%%' + struct.pack('>IIII', 3, 20, 4, len(sv)) + sv.encode('utf-16-le')

    codes = {'uint16': 4, 'float32': 6, 'int32': 3}
    data = b'%%%%' + struct.pack('>IIII', 3, 20, codes[a.dtype.name], a.size) + a.astype(a.dtype.newbyteorder('<')).tobytes()
    axis = lambda: tag('', group([tag('Origin', simple(6, 'f', 0)), tag('Scale', simple(6, 'f', scale)), tag('Units', string(unit))]), 20)  # noqa: E731
    image = group([
        tag('ImageData', group([
            tag('Calibrations', group([tag('Dimension', group([axis(), axis()]), 20)]), 20),
            tag('Data', data), tag('DataType', simple(3, 'i', {'uint16': 10, 'float32': 2, 'int32': 7}[a.dtype.name])),
            tag('Dimensions', group([tag('', simple(5, 'I', a.shape[1])), tag('', simple(5, 'I', a.shape[0]))]), 20)]), 20),
        tag('ImageTags', group([tag('Microscope Info', group([tag('Voltage', simple(7, 'd', 200000.0))]), 20)]), 20),
        tag('Name', string('lattice'))])
    root = group([tag('ImageList', group([tag('', image, 20)]), 20)])
    return struct.pack('>III', 3, len(root) + 4, 1) + root


def test_gwyddion_heights_arrive_in_nanometres():
    z = np.random.default_rng(0).normal(0, 2e-9, (40, 64))
    (p,) = native.read('scan.gwy', gwy_bytes(z, 3.2e-6, 2e-6))
    assert p['title'] == 'Height' and p['z_unit'] == 'nm' and p['data'].shape == (40, 64)
    assert p['dx_nm'] == pytest.approx(50) and p['dy_nm'] == pytest.approx(50)
    assert np.allclose(p['data'], z * 1e9)
    (q,) = native.read('scan.gwy', gwy_bytes(z, 3.2e-6, 2e-6, 'Phase', 'deg'))
    assert q['z_unit'] == 'deg' and np.allclose(q['data'], z)


def test_digitalmicrograph_scale_units_and_voltage():
    a = (np.arange(48 * 64).reshape(48, 64) % 4096).astype('uint16')
    (p,) = native.read('x.dm3', dm3_bytes(a, 0.0125, 'nm'))
    assert np.array_equal(p['data'], a) and p['dx_nm'] == pytest.approx(0.0125) and p['meta'] == {'voltage': '200 kV'}
    (q,) = native.read('x.dm3', dm3_bytes(a.astype('float32'), 0.02, '1/nm'))
    assert q['dx_nm'] is None and q['axis_units'] == ['1/nm', '1/nm'] and q['axis_scale'][0] == pytest.approx(0.02)
    (r,) = native.read('x.dm3', dm3_bytes(a, 0.5, 'µm'))
    assert r['dx_nm'] == pytest.approx(500)


@pytest.mark.parametrize('blob', [b'', b'GWYP', b'GWYPGwyContainer\0\xff\xff\xff\x7f', b'\0\0\0\x03' + b'\xff' * 40, b'\0\0\0\x09' + b'\0' * 40, dm3_bytes(np.zeros((4, 4), 'uint16'), 1, 'nm')[:90]])
@pytest.mark.parametrize('name', ['a.dm3', 'a.gwy'])
def test_damaged_files_are_refused_cleanly(blob, name):
    with pytest.raises(HTTPException) as e:
        native.read(name, blob)
    assert e.value.status_code == 422


def test_cross_check_against_reference_libraries(tmp_path):
    gwyfile = pytest.importorskip('gwyfile')
    ncempy_dm = pytest.importorskip('ncempy.io.dm')
    from gwyfile.objects import GwyContainer, GwyDataField, GwySIUnit
    z = np.random.default_rng(1).normal(0, 1e-9, (33, 57))
    c = GwyContainer()
    c['/0/data/title'] = 'Topography'
    c['/0/data'] = GwyDataField(z, xreal=5.7e-7, yreal=3.3e-7, si_unit_xy=GwySIUnit(unitstr='m'), si_unit_z=GwySIUnit(unitstr='m'))
    c.tofile(str(tmp_path / 'w.gwy'))
    (p,) = native.read('w.gwy', (tmp_path / 'w.gwy').read_bytes())
    assert p['title'] == 'Topography' and p['dx_nm'] == pytest.approx(10) and np.allclose(p['data'], z * 1e9)
    back = gwyfile.load(str(_write(tmp_path / 'm.gwy', gwy_bytes(z, 5.7e-7, 3.3e-7))))
    assert np.array_equal(back['/0/data'].data, z) and back['/0/data'].xreal == 5.7e-7
    a = np.random.default_rng(2).integers(0, 60000, (20, 30)).astype('uint16')
    path = _write(tmp_path / 'm.dm3', dm3_bytes(a, 0.25, 'nm'))
    with ncempy_dm.fileDM(str(path)) as d:
        ref = d.getDataset(0)
    assert np.array_equal(ref['data'], a) and float(ref['pixelSize'][0]) == pytest.approx(0.25) and ref['pixelUnit'][0] == 'nm'


def _write(path, blob):
    path.write_bytes(blob)
    return path


def test_import_creates_calibrated_images_and_logs_the_source():
    c = TestClient(server.app)
    c.headers['x-visitor-id'] = 'native-' + uuid.uuid4().hex
    folder = server.store(type('R', (), {'headers': c.headers})())
    try:
        z = np.random.default_rng(3).normal(0, 2e-9, (64, 64))
        r = c.post('/api/import', files={'file': ('scan.gwy', gwy_bytes(z, 3.2e-6, 3.2e-6))})
        assert r.status_code == 200 and r.json()['created'] == ['scan.tif']
        a, v, m = server.load(type('R', (), {'headers': c.headers, 'state': None})(), 'scan.tif')
        assert m['pixel'] == pytest.approx(50) and np.allclose(a, z * 1e9, atol=1e-5)
        assert m['derived']['parents'] == ['scan.gwy'] and 'Native import' in m['derived']['processing']
        r = c.post('/api/tool/afm', json=dict(image='scan.tif', dx=50, dy=50, dz=1, task='texture', level='plane', height_confirmed=True))
        assert r.status_code == 200 and r.json()['value'] == pytest.approx(2, rel=0.1)
        a16 = (np.arange(64 * 64).reshape(64, 64) % 4096).astype('uint16')
        r = c.post('/api/import', files={'file': ('tem.dm3', dm3_bytes(a16, 0.02, 'nm'))})
        assert r.json()['created'] == ['tem.tif']
        _, _, m = server.load(type('R', (), {'headers': c.headers, 'state': None})(), 'tem.tif')
        assert m['pixel'] == pytest.approx(0.02)
        log = c.get('/api/audit').json()
        assert [e['event'] for e in log['entries']] == ['import', 'analysis', 'import'] and log['intact']
        assert c.post('/api/import', files={'file': ('bad.dm4', b'\0\0\0\x04' + b'\0' * 30)}).status_code == 422
    finally:
        shutil.rmtree(folder, ignore_errors=True)
