"""SEMLab without a browser: run a saved recipe on a folder of images and write one CSV.

    python cli.py recipe.json images/ -o results.csv
    python cli.py recipe.json images/ -o results.csv --save-processed processed/

A recipe is the JSON file saved in the Batch tab ("Save recipe"): {"semlab_recipe": 1, "steps": [{"tool", "params"}],
"process": [optional processing steps applied first]}. Files a step refers to (DXF design, reference image, element maps)
must be in the image folder or in --files. The input folder is only read. Exit code 1 when any step failed.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class Local:
    """Stands in for a web request: the workspace is a dict of files."""
    headers = {}

    def __init__(self, files):
        self.local_files = files


def read_recipe(path):
    try:
        r = json.loads(Path(path).read_text('utf-8'))
    except (OSError, ValueError) as e:
        raise SystemExit(f'Could not read the recipe: {e}')
    if not isinstance(r, dict) or r.get('semlab_recipe') != 1 or not isinstance(r.get('steps'), list):
        raise SystemExit('This is not a Nanoveris Studio recipe (version 1).')
    return r


def rows_of(res):
    out = [(res.get('name'), res.get('value'), res.get('u'), res.get('unit'))]
    out += [(s.get('name'), s.get('value'), s.get('u'), s.get('unit')) for s in res.get('stats') or [] if isinstance(s, dict)]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog='semlab', description='Run a Nanoveris Studio recipe on a folder of images.')
    ap.add_argument('recipe'); ap.add_argument('folder')
    ap.add_argument('-o', '--output', default='semlab_results.csv', help='CSV file to write (default: semlab_results.csv)')
    ap.add_argument('--files', help='folder with extra files the recipe refers to')
    ap.add_argument('--only',help='analyse this filename only, retaining references in the same folder')
    ap.add_argument('--save-processed', metavar='FOLDER', help='also save the processed images here')
    a = ap.parse_args(argv)
    rec, folder = read_recipe(a.recipe), Path(a.folder)
    if not folder.is_dir():
        raise SystemExit(f'No such folder: {folder}')
    import tempfile
    import process
    import server
    from fastapi import HTTPException
    extra = {p.name: p for p in Path(a.files).iterdir() if p.is_file()} if a.files else {}
    mine = {p.name: p for p in sorted(folder.iterdir()) if p.is_file() and not p.name.startswith('.')}
    fs, failed, done = {**extra, **mine}, 0, 0
    req = Local(fs)
    steps, pre = rec['steps'], rec.get('process') or []
    if not steps and not pre:
        raise SystemExit('The recipe has no steps.')
    def is_img(n):
        try:
            return server.is_image(n, mine[n])
        except Exception:
            print(f'{n}: not readable, skipped', file=sys.stderr)
            return False
    images = [n for n in mine if (not a.only or a.only==n) and is_img(n)]
    if Path(a.output).exists() and any(Path(a.output).samefile(f) for f in fs.values() if f.suffix.lower() in ('.tif','.tiff')):
        raise SystemExit('A result must not overwrite a source TIFF.')
    if not images:
        raise SystemExit('No single-plane TIFF images in this folder.')
    if a.save_processed:
        Path(a.save_processed).mkdir(parents=True, exist_ok=True)
    def other(n, full=False):
        if n not in fs:
            server.fail(f'The recipe needs {n}: put it in the image folder or use --files.')
        b, m = server.data_region(req, n)
        return (b, process.view8(b), m) if full else (b, m.get('pixel'), m['sha256'])
    with tempfile.TemporaryDirectory() as tmp, open(a.output, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh)
        w.writerow(['Image', 'Step', 'Tool', 'Measurement', 'Value', 'Uncertainty', 'Unit', 'Error'])
        for n in images:
            r = req
            try:
                if pre:
                    x, m = server.data_region(req, n)
                    x, px, log = process.apply(x, m.get('pixel'), pre, other)
                    data = process.tiff(x, px, m, [dict(name=n, sha256=m['sha256'])], log)
                    t = Path(tmp) / n
                    t.write_bytes(data)
                    r = Local({**fs, n: t})
                    if a.save_processed:
                        target = Path(a.save_processed) / (Path(n).stem + '_processed.tif')
                        if target.exists():
                            server.fail(f'{target} already exists and is not overwritten.')
                        target.write_bytes(data)
                    done += 1
            except (HTTPException, ValueError) as e:
                failed += 1
                w.writerow([n, 0, 'process', '', '', '', '', getattr(e, 'detail', e)])
                continue
            for i, s in enumerate(steps, 1):
                try:
                    res = server.run_tool(s.get('tool'), {**(s.get('params') or {}), 'image': n}, r)
                    done += 1
                    for row in rows_of(res):
                        w.writerow([n, i, s['tool'], *('' if q is None else q for q in row), ''])
                except Exception as e:
                    failed += 1
                    w.writerow([n, i, s.get('tool'), '', '', '', '', getattr(e, 'detail', None) or str(e)[:160]])
    print(f'{len(images)} images, {done} steps done, {failed} failed. Results: {a.output}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
