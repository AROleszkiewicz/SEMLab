"""The analysis log is append-only in normal use and any edit inside it is detected."""
import json
import shutil
import uuid

from fastapi.testclient import TestClient

import server


def test_chain_links_every_analysis_and_detects_edits():
    c = TestClient(server.app)
    c.headers['x-visitor-id'] = 'audit-' + uuid.uuid4().hex
    folder = server.store(type('R', (), {'headers': c.headers})())
    try:
        assert c.get('/api/audit').json() == dict(count=0, intact=True, first_broken=None, entries=[])
        first = c.post('/api/tool/transport', json=dict(image='demo_pads.tif', width_nm=500, length_nm=5000)).json()
        second = c.post('/api/tool/transport', json=dict(image='demo_pads.tif', width_nm=400, length_nm=5000)).json()
        assert first['provenance']['audit']['seq'] == 1 and second['provenance']['audit']['seq'] == 2
        assert c.post('/api/tool/transport', json=dict(image='demo_pads.tif')).status_code == 422  # failures are not measurements
        log = c.get('/api/audit').json()
        assert log['count'] == 2 and log['intact'] and log['entries'][1]['prev'] == log['entries'][0]['hash']
        assert log['entries'][0]['result']['value'] == first['value'] and 'params' not in log['entries'][0]
        assert list(log['entries'][0]['inputs']) == ['demo_pads.tif'] and len(log['entries'][0]['params_sha256']) == 64
        raw = c.get('/api/audit?export=true')
        assert raw.headers['content-disposition'].endswith('nanoveris-audit.jsonl"')
        lines = raw.text.splitlines()
        assert json.loads(lines[0])['params']['width_nm'] == 500
        # Change one recorded parameter by hand: the entry no longer matches its own hash.
        path = folder / '.audit.jsonl'
        path.write_text(lines[0].replace('"width_nm":500', '"width_nm":450') + '\n' + lines[1] + '\n', encoding='utf-8')
        assert c.get('/api/audit').json()['first_broken'] == 1
        # Remove the first entry: the second no longer follows what precedes it.
        path.write_text(lines[1] + '\n', encoding='utf-8')
        broken = c.get('/api/audit').json()
        assert not broken['intact'] and broken['first_broken'] == 1
    finally:
        shutil.rmtree(folder, ignore_errors=True)
