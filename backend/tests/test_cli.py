"""Command line: a saved recipe over a folder."""
import csv
import json
import shutil

import pytest

import cli
from conftest import DEMO, FIXTURES


def test_recipe_over_folder(tmp_path):
    src = tmp_path / 'in'; src.mkdir()
    for n in ('zeiss.tif', 'jeol.tif', 'jeol.txt'):
        shutil.copy(FIXTURES / n, src / n)
    shutil.copy(DEMO / 'demo_stack.tif', src)
    (src / 'broken.tif').write_bytes(b'nope')
    before = {p.name: p.read_bytes() for p in src.iterdir()}
    r = tmp_path / 'r.json'
    r.write_text(json.dumps(dict(semlab_recipe=1, process=[dict(do='bin', factor=2)], steps=[dict(tool='fft', params={})])))
    out = tmp_path / 'o.csv'
    assert cli.main([str(r), str(src), '-o', str(out), '--save-processed', str(tmp_path / 'p')]) == 0
    rows = [q for q in csv.DictReader(out.open(encoding='utf-8-sig')) if 'eriod' in q['Measurement']]
    got = {q['Image']: float(q['Value']) for q in rows if q['Unit'] == 'nm'}
    assert got['zeiss.tif'] == pytest.approx(100, rel=.02) and got['jeol.tif'] == pytest.approx(200, rel=.02)
    assert {p.name for p in (tmp_path / 'p').iterdir()} == {'zeiss_processed.tif', 'jeol_processed.tif'}
    assert {p.name: p.read_bytes() for p in src.iterdir()} == before


def test_failures_are_reported(tmp_path):
    shutil.copy(FIXTURES / 'zeiss.tif', tmp_path)
    r = tmp_path / 'r.json'
    r.write_text(json.dumps(dict(semlab_recipe=1, steps=[dict(tool='nope', params={})])))
    assert cli.main([str(r), str(tmp_path), '-o', str(tmp_path / 'o.csv')]) == 1 and 'Unknown analysis tool' in (tmp_path / 'o.csv').read_text('utf-8-sig')
    r.write_text('{}')
    with pytest.raises(SystemExit):
        cli.main([str(r), str(tmp_path)])
