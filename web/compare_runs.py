"""Compare two runs of qa/browser-edition.js: the browser edition against a desktop server.

    python web/compare_runs.py out-browser out-desktop [--out comparison.md]

For every file both runs imported: the same answer (accepted or refused, and the same words when refused), the same
catalogue entry for every image created (size, pixel size, kind), the same picture on screen, and, for the stored
TIFF of each image, the same pixels, the same description and the same resolution tags. Exit code 1 on any difference.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import tifffile

LIMIT = 'which the browser edition cannot read'


def stored(path):
    """Pixels and the tags that carry meaning. Compression and strip sizes are free to differ between engines."""
    with tifffile.TiffFile(path) as t:
        p = t.pages[0]
        tag = lambda n: (p.tags[n].value if n in p.tags else None)
        return p.asarray(), dict(description=tag('ImageDescription'), x=tag('XResolution'), y=tag('YResolution'), unit=str(tag('ResolutionUnit')))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('browser'), ap.add_argument('desktop'), ap.add_argument('--out')
    a = ap.parse_args()
    runs = [json.loads((Path(d) / 'report.json').read_text()) for d in (a.browser, a.desktop)]
    rows = [{r['source']: r for r in run['files']} for run in runs]
    lines = ['| File | Answer | Images | Entries | Picture | Stored pixels | Description and scale |', '|---|---|---:|---|---|---|---|']
    bad, limits, images, refused = [], [], 0, 0
    for name in sorted(set(rows[0]) | set(rows[1])):
        b, d = rows[0].get(name), rows[1].get(name)
        if not b or not d:
            bad.append(name + ': missing from one run'); lines.append(f'| {name} | only in one run | | | | | |'); continue
        same_answer = b['status'] == d['status'] and b['message'] == d['message']
        # A stated limit, not a disagreement: the browser edition says it cannot read the file and names the way out.
        if not same_answer and d['status'] < 400 and b['status'] == 422 and LIMIT in (b['message'] or ''):
            limits.append(f"{name}: {b['message']}"); lines.append(f'| {name} | refused in the browser only (stated limit) | | | | | |'); continue
        answer = ('accepted' if b['status'] < 400 else 'refused, same words') if same_answer else f"DIFFERENT ({b['status']} / {d['status']})"
        refused += same_answer and b['status'] >= 400
        if not same_answer: bad.append(f"{name}: browser {b['status']} {b['message']!r}, desktop {d['status']} {d['message']!r}")
        bn, dn = [{c['entry']['name']: c for c in r['created']} for r in (b, d)]
        cols = dict(entry=True, picture=True, pixels=True, tags=True)
        if set(bn) != set(dn):
            cols = dict.fromkeys(cols, False); bad.append(f'{name}: created {sorted(bn)} against {sorted(dn)}')
        for n in sorted(set(bn) & set(dn)):
            images += 1
            if bn[n]['entry'] != dn[n]['entry']:
                cols['entry'] = False; bad.append(f"{n}: entry differs: " + ', '.join(k for k in set(bn[n]['entry']) | set(dn[n]['entry']) if bn[n]['entry'].get(k) != dn[n]['entry'].get(k)))
            if bn[n].get('picture') != dn[n].get('picture'):
                cols['picture'] = False; bad.append(f'{n}: the picture on screen differs')
            fb, fd = Path(a.browser) / 'stored' / n, Path(a.desktop) / 'stored' / n
            if fb.exists() and fd.exists():
                (pb, tb), (pd_, td) = stored(fb), stored(fd)
                if pb.shape != pd_.shape or pb.dtype != pd_.dtype or not np.array_equal(pb, pd_):
                    cols['pixels'] = False; bad.append(f'{n}: stored pixels differ')
                if tb != td:
                    cols['tags'] = False; bad.append(f'{n}: description or scale tags differ')
            elif fb.exists() != fd.exists():
                cols['pixels'] = False; bad.append(f'{n}: stored file missing from one run')
        made = len(set(bn) & set(dn))
        say = lambda k: ('same' if cols[k] else 'DIFFERENT') if made else ''
        lines.append(f"| {name} | {answer} | {made or ''} | {say('entry')} | {say('picture')} | {say('pixels')} | {say('tags')} |")
    head = ["# Browser edition against the desktop engine, in a real browser", '',
            f"Files put to both: {len(set(rows[0]) & set(rows[1]))}. Images created in both: {images}. Refused by both with the same words: {refused}. "
            f"Refused by the browser edition only, as a stated limit: {len(limits)}. Differences: {len(bad)}.", '']
    for label, run in zip(('Browser edition', 'Desktop server'), runs):
        big = run.get('big') or {}
        head.append(f"- {label}: ready after {run['start_s']:.1f} s"
                    + (f"; {big['width']} x {big['height']} image imported in {big['import_s']:.1f} s, {big['particles']} particles in {big['particles_s']:.1f} s, 7 x 7 median in {big['median_s']:.1f} s" if big else ''))
    text = '\n'.join(head + [''] + lines + (['', '## Stated limits of the browser edition', ''] + ['- ' + x for x in limits] if limits else [])
                     + (['', '## Differences', ''] + ['- ' + x for x in bad] if bad else [])) + '\n'
    if a.out: Path(a.out).write_text(text)
    print(text)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
