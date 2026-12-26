"""Reproducible seam and coverage benchmark; run with the installed mosaic extra."""

import csv
from pathlib import Path
import sys
import tempfile
import time
import numpy as np
import tifffile
import zarr
from semlab.mosaic import build


def pixels(x, y, w, h):
    return ((np.arange(x, x + w)[None, :] * 7 + np.arange(y, y + h)[:, None] * 17) % 4093).astype(np.uint16)


def main(side=100):
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "field.ome.zarr"
        manifest = Path(tmp) / "tiles.csv"
        with manifest.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["file", "x", "y"])
            for j in range(10):
                for i in range(10):
                    file = f"field_{j}_{i}.tif"
                    x, y = i * side, j * side
                    w = side + (16 if i < 9 else 0)
                    h = side + (16 if j < 9 else 0)
                    tifffile.imwrite(Path(tmp) / file, pixels(x, y, w, h))
                    writer.writerow([file, x - 100, y - 200])
        print(build(manifest, dest, 2, 3), flush=True)
        g = zarr.open_group(str(dest), mode="r")
        assert g.attrs["multiscales"][0]["datasets"][0]["coordinateTransformations"][1]["translation"] == [-600, -200]
        assert max(r["rms_vs_previous"] or 0 for r in g.attrs["semlab"]["tiles"]) == 0
        assert g["coverage"][side, side] == 4
        arr = g["0"]
        for y in range(0, 10 * side, 512):
            for x in range(0, 10 * side, 512):
                block = arr[y : y + 512, x : x + 512]
                assert np.array_equal(block, pixels(x, y, block.shape[1], block.shape[0]))
        assert np.allclose(g["1"][:10, :10], pixels(0, 0, 20, 20).reshape(10, 2, 10, 2).mean((1, 3)))
        print("All full-resolution pixels matched. Seconds including generation and verification:", round(time.monotonic() - start, 2))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
