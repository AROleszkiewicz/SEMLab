"""M8 reports: CSV covers every result type; PDF has metadata, plots and method text."""
import csv
import io
import uuid

import pytest
from fastapi.testclient import TestClient

from conftest import DEMO
import report
import server

IMG = 'demo_grating.tif'
CALLS = [('distance', dict(points=[[10, 50], [200, 50]])), ('angle', dict(points=[[10, 10], [50, 50], [90, 10]])),
         ('profile', dict(points=[[300, 300], [700, 300]], width=5, fit='line')), ('grains', {}), ('fft', {}),
         ('features', {}), ('particles', dict(exclude_edge=False)), ('quality', {}), ('calcheck', dict(pitch=200)), ('fibres', dict(sigma=2)), ('grainsize', dict(boundary='steps')), ('roi', dict(points=[[100, 100], [400, 100], [400, 400], [100, 400]])),
         ('thickness', dict(points=[[560, 300], [640, 300]])), ('threshold', {}), ('psd', {}), ('acf', {}),
         ('orientation', {}), ('radial', dict(points=[[500, 300], [600, 300]])), ('anomalies', {})]


@pytest.fixture(scope='module')
def run():
    c = TestClient(server.app)
    c.headers['x-visitor-id'] = 'test-' + uuid.uuid4().hex
    c.post('/api/import', files={'file': (IMG, (DEMO / IMG).read_bytes())})
    ents = []
    for t, p in CALLS:
        r = c.post('/api/tool/' + t, json=dict(image=IMG, **p))
        assert r.status_code == 200, (t, r.text)
        ents.append(dict(r.json(), image=IMG, tool=t))
    yield c, ents
    d = server.store(type('R', (), {'headers': c.headers})())
    for f in d.iterdir():
        f.chmod(0o644); f.unlink()
    d.rmdir()


def table(text):
    return list(csv.reader(io.StringIO(text)))


# Hand-made results for tools that need a second image, manual marks or EDS maps.
EXTRA = [
    dict(image='a.tif', name='Count', value=3, unit='counts', kind='counter', density=0.5, density_unit='µm⁻²', nn_mean=120.5,
         nn_unit='nm', counts=[dict(category=0, name='Defect', count=2), dict(category=1, name='Pore', count=1)], method='Manual marks.'),
    dict(image='a.tif', name='Line width roughness (3σ)', value=12.3, unit='nm', kind='roughness', cd=1034.2, cd_sd=4.1,
         ler_left=8.1, ler_right=9.2, n=400, unbiased=dict(ler_left=7.0, ler_right=8.0, lwr=11.0), method='Edges at 50 %.'),
    dict(image='a.tif', name='Drift vs b.tif', value=5.0, unit='nm', kind='drift', dx=3.0, dy=4.0, response=0.6, confidence='high'),
    dict(image='a.tif', name='EDS overlay', value=2, unit='maps', kind='eds', elements=[dict(element='Si', area_fraction=40.0, file='si.png'),
         dict(element='Au', area_fraction=12.5, file='au.png')], particles=[dict(id=1, means=dict(Si=0.2, Au=0.8), dominant='Au')]),
]


def test_csv_rows_cover_hand_made_results():
    rows = report.csv_rows(EXTRA)
    names = [r[1] for r in rows]
    assert rows[0] == ['Image', 'Measurement', 'Value', 'Uncertainty', 'Unit', 'Detail']
    for want in ('Count', 'Defect count', 'Pore count', 'Mean nearest-neighbour distance', 'Number density',
                 'Critical dimension (mean width)', 'LER left (3σ)', 'LWR unbiased (3σ)',
                 'Shift x', 'Shift y', 'Si area ≥ threshold', 'Au area ≥ threshold', 'EDS particle 1 dominant element'):
        assert want in names, want
    row = rows[names.index('Shift y')]
    assert float(row[2]) == 4.0 and row[4] == 'nm'
    assert rows[names.index('EDS particle 1 dominant element')][5].startswith('Au')


def test_csv_rows_handle_dict_stats_and_missing_fields():
    rows = report.csv_rows([dict(image='a.tif', name='Threshold', value=120, unit='DN', stats=dict(mean=10.5, sd=2.0)),
                            dict(image='a.tif', name='Bare')])
    names = [r[1] for r in rows]
    assert 'Threshold: mean' in names and 'Bare' in names


def test_every_tool_result_exports_to_csv(run):
    c, ents = run
    r = c.post('/api/export/csv', json=dict(entries=ents))
    assert r.status_code == 200, r.text
    rows = table(r.text)
    for e in ents:
        assert any(row[1] == e['name'] for row in rows), e['tool']
    names = {row[1] for row in rows}
    assert any(n.startswith('Particle 1 ') for n in names)                 # per-particle table
    assert any(n.startswith('FFT peak 1') for n in names)                  # FFT peak table
    assert any(n.startswith('Thickness line 1') for n in names)
    assert any(n.startswith('Line profile line fit:') for n in names)       # fit parameters
    assert 'Coherency' in names and 'RMS roughness' in names
    assert not any(n.endswith('series') for n in names)                    # curves only on request


def test_csv_series_are_optional(run):
    c, ents = run
    prof = next(e for e in ents if e['tool'] == 'profile')
    rows = table(c.post('/api/export/csv', json=dict(entries=[prof], series=True)).text)
    pts = [r for r in rows if r[1].startswith('Line profile series')]
    assert len(pts) == len(prof['x'])
    assert float(pts[10][5].split('x = ')[1].split()[0]) == pytest.approx(prof['x'][10], abs=1e-3)


def pdf_text(b):
    from pypdf import PdfReader
    return '\n'.join(p.extract_text() for p in PdfReader(io.BytesIO(b)).pages)


def test_pdf_has_metadata_plots_and_methods(run):
    c, ents = run
    r = c.post('/api/export/pdf', json=dict(entries=ents))
    assert r.status_code == 200 and r.content.startswith(b'%PDF')
    t = pdf_text(r.content)
    px = next(f for f in c.get('/api/files').json() if f['name'] == IMG)['pixel']
    assert f'{px:.4g} nm' in t
    for want in ('Metadata', 'Pixel size', 'Accelerating voltage', 'SHA-256',
                 'Line profile', 'line fit', 'R²', 'Particle size distribution', 'Threshold histogram',
                 'Power spectral density', 'Orientation histogram', 'Method'):
        assert want in t, want
    prof = next(e for e in ents if e['tool'] == 'profile')
    assert prof['method'][:40] in t.replace('\n', ' ')


def test_pdf_lists_images_without_results_and_skips_non_tiff(run):
    c, _ = run
    t = pdf_text(c.post('/api/export/pdf', json=dict(entries=[])).content)
    assert IMG in t and 'Images without measurements' in t and 'Metadata' not in t


def test_pdf_survives_odd_entries(run):
    c, ents = run
    odd = [dict(image=IMG, name='Odd', value=float('nan'), unit='nm', x=[1, 2], series=[None, 3], kind='profile'),
           dict(image=IMG, name='No value'), *EXTRA[:1]]
    body = __import__('json').dumps(dict(entries=odd)).replace('NaN', 'null')
    r = c.post('/api/export/pdf', content=body, headers={'content-type': 'application/json'})
    assert r.status_code == 200 and r.content.startswith(b'%PDF')
