"""Benchmark the catalogue and thumbnails with many large TIFFs.  python bench.py [count] [width] [height]

Writes synthetic ZEISS-tagged TIFFs to a temporary folder (never to samples/), then times:
catalogue cold (headers + hashes), catalogue warm (cache), thumbnails cold and warm, and one full decode."""
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import tifffile

import library

sys.path.insert(0, str(Path(__file__).parent / 'tests'))


def main(n=100, w=2048, h=1536):
    cz = (Path(__file__).parent / 'tests' / 'fixtures' / 'zeiss.tif')
    with tifffile.TiffFile(cz) as t:
        tag = t.pages[0].tags[34118]; t.filehandle.seek(tag.valueoffset); czraw = t.filehandle.read(tag.count)
    rng = np.random.default_rng(0)
    base = rng.integers(0, 255, (h, w), dtype=np.uint8)
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for i in range(n):
            p = Path(d) / f'img_{i:03d}.tif'
            tifffile.imwrite(p, np.roll(base, i, 1), extratags=[(34118, 's', len(czraw), czraw, True)])
            paths.append(p)
        mb = sum(p.stat().st_size for p in paths) / 1e6
        library.clear()
        out = {}
        t0 = time.perf_counter(); [library.info(p) for p in paths]; out['catalogue cold'] = time.perf_counter() - t0
        t0 = time.perf_counter(); [library.info(p) for p in paths]; out['catalogue warm'] = time.perf_counter() - t0
        t0 = time.perf_counter(); [library.thumb(p) for p in paths]; out['thumbnails cold'] = time.perf_counter() - t0
        t0 = time.perf_counter(); [library.thumb(p) for p in paths]; out['thumbnails warm'] = time.perf_counter() - t0
        t0 = time.perf_counter(); library.load(paths[0]); out['one full decode'] = time.perf_counter() - t0
        for f in library.CACHE_DIR.glob('*.jpg'):
            f.unlink()
    print(f'{n} TIFFs {w}x{h}, {mb:.0f} MB')
    for k, v in out.items():
        print(f'  {k:18s} {v:7.3f} s')
    return out


if __name__ == '__main__':
    main(*map(int, sys.argv[1:]))
