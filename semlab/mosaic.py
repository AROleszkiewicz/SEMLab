"""Build a local OME-Zarr 0.4 pyramid from prealigned field positions.

Coordinates are integer pixel offsets of each top left sample. Consume one
TIFF at a time, then reduce in chunks. Missing coverage stays NaN.
"""

import argparse
import csv
import hashlib
from pathlib import Path
import tempfile

import numpy as np
import tifffile


def build(manifest, output, dx, dy):
    import zarr

    manifest = Path(manifest).resolve()
    output = Path(output).absolute()
    if output.exists():
        raise FileExistsError(output)
    if not np.isfinite([dx, dy]).all() or min(dx, dy) <= 0:
        raise ValueError("Provide positive calibrated pixel spacing in nm.")
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not 1 <= len(rows) <= 10000:
        raise ValueError("Expected 1–10,000 tiles.")
    tiles = []
    for record in rows:
        name = record["file"]
        file = (manifest.parent / name).resolve()
        if file.parent != manifest.parent or file.suffix.lower() not in (".tif", ".tiff"):
            raise ValueError("Use TIFFs beside the manifest.")
        with tifffile.TiffFile(file) as t:
            plane = t.pages[0]
            if len(t.pages) != 1 or len(plane.shape) != 2 or plane.dtype.kind not in "uif" or np.prod(plane.shape) > 4096 * 4096:
                raise ValueError("Use one numerical grayscale plane up to 16 MP per tile.")
            h, w = plane.shape
        tiles.append((file, int(record["x"]), int(record["y"]), w, h))
    if len({f for f, *_ in tiles}) != len(tiles):
        raise ValueError("Repeated tile file.")
    x0 = min(t[1] for t in tiles)
    y0 = min(t[2] for t in tiles)
    width = max(x + w for _, x, y, w, h in tiles) - x0
    height = max(y + h for _, x, y, w, h in tiles) - y0
    if width * height > 1_000_000_000:
        raise ValueError("Output exceeds one gigapixel; check stage units.")
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        path = Path(scratch) / "pyramid"
        group = zarr.open_group(str(path), mode="w", zarr_format=2)

        def plane(name, shape, dtype="f4", fill=np.nan):
            return group.create_array(name, shape=shape, chunks=(512, 512), dtype=dtype, fill_value=fill, chunk_key_encoding={"name": "v2", "configuration": {"separator": "/"}})

        src = plane("0", (height, width))
        coverage = plane("coverage", (height, width), "u2", 0)
        records = []
        for file, x, y, w, h in tiles:
            with file.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            tile = tifffile.imread(file).astype(np.float32)
            if tile.shape != (h, w) or not np.isfinite(tile).all():
                raise ValueError(f"Invalid tile {file.name}")
            sl = np.s_[y - y0 : y - y0 + h, x - x0 : x - x0 + w]
            n = coverage[sl]
            overlap = n > 0
            rms = None
            if overlap.any():
                prev = src[sl]
                residual = tile[overlap].astype(float) - prev[overlap]
                rms = float(np.sqrt(np.mean(residual**2)))
                tile[overlap] = prev[overlap] + residual / (n[overlap] + 1)
            src[sl] = tile
            coverage[sl] = n + 1
            records.append(dict(file=file.name, x=x, y=y, sha256=digest, overlap_pixels=int(overlap.sum()), rms_vs_previous=rms))
        datasets = []
        while True:
            k = len(datasets)
            scale = 2**k
            datasets.append(
                dict(
                    path=str(k),
                    coordinateTransformations=[dict(type="scale", scale=[dy * scale, dx * scale]), dict(type="translation", translation=[dy * (y0 + (scale - 1) / 2), dx * (x0 + (scale - 1) / 2)])],
                )
            )
            h, w = src.shape
            if max(h, w) <= 512:
                break
            dst = plane(str(k + 1), ((h + 1) // 2, (w + 1) // 2))
            for y in range(0, h, 1024):
                for x in range(0, w, 1024):
                    block = src[y : y + 1024, x : x + 1024]
                    a, b = block.shape
                    block = np.pad(block, ((0, a % 2), (0, b % 2)), constant_values=np.nan)
                    cells = block.reshape((a + 1) // 2, 2, (b + 1) // 2, 2)
                    count = np.isfinite(cells).sum((1, 3))
                    vals = np.nansum(cells, (1, 3), dtype=float) / np.maximum(1, count)
                    vals[count == 0] = np.nan
                    dst[y // 2 : y // 2 + 512, x // 2 : x // 2 + 512] = vals.astype("f4")
            src = dst
        group.attrs["multiscales"] = [dict(version="0.4", name=output.stem, axes=[dict(name=s, type="space", unit="nanometer") for s in "yx"], datasets=datasets)]
        group.attrs["semlab"] = dict(tiles=records, blend="arithmetic mean in overlaps; NaN outside coverage", pyramid="2x2 finite mean per level")
        if output.exists():
            raise FileExistsError(output)
        path.rename(output)
    return dict(width=width, height=height, tiles=len(tiles), levels=len(datasets))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="CSV with file,x,y columns")
    parser.add_argument("output", help="New .ome.zarr folder")
    parser.add_argument("--dx", type=float, required=True, help="X nm/px")
    parser.add_argument("--dy", type=float, required=True, help="Y nm/px")
    args = parser.parse_args()
    print(build(args.manifest, args.output, args.dx, args.dy))
