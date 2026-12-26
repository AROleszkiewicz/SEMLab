"""The campaign runner assigns fields to syntheses, resumes without repeating work and summarises from disk."""
import csv
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import needs_processes

ROOT = Path(__file__).resolve().parents[2]


def run(*args):
    return subprocess.run([sys.executable, str(ROOT / 'tools' / 'tem_series.py'), *map(str, args)], capture_output=True, text=True)


@needs_processes
def test_manifest_resume_and_summary(tmp_path):
    images = tmp_path / 'images'
    images.mkdir()
    for i in (1, 2, 3):
        shutil.copy(ROOT / 'backend' / 'demo' / f'TEM_colloids_0{i}.tif', images)
    manifest = tmp_path / 'manifest.csv'
    manifest.write_text('file,synthesis,temperature_C\nTEM_colloids_01.tif,A01,140\nTEM_colloids_0[23].tif,A02,180\n')
    out = tmp_path / 'out'
    first = run(images, out, '--manifest', manifest, '--trend', 'temperature_C')
    assert first.returncode == 0, first.stderr
    rows = list(csv.DictReader((out / 'syntheses.csv').open()))
    assert [(r['synthesis'], r['temperature_C'], r['fields']) for r in rows] == [('A01', '140', '1'), ('A02', '180', '2')]
    assert all(9 < float(r['D50']) < 13 and r['unit'] == 'nm' and r['D50_low95'] == '' for r in rows)  # under three fields: no interval
    assert abs(sum(float(rows[0][k]) for k in rows[0] if k.endswith('_pct') and k not in ('cv_pct', 'flagged_pct')) - 100) < 1e-6
    assert '<svg' in (out / 'trend.svg').read_text()
    particles = (out / 'particles.csv').read_text()
    assert run(images, out, '--manifest', manifest).returncode != 0  # an existing directory is never overwritten silently
    again = run(images, out, '--manifest', manifest, '--trend', 'temperature_C', '--resume')
    assert again.returncode == 0 and '3 fields skipped' in again.stdout
    assert (out / 'particles.csv').read_text() == particles
    assert run(images, out, '--manifest', manifest, '--resume', '--no-split').returncode != 0  # settings must match
    bad = tmp_path / 'bad.csv'
    bad.write_text('file,synthesis\nmissing.tif,A01\n')
    assert run(images, tmp_path / 'other', '--manifest', bad).returncode != 0
