"""Write two small files in microscope formats for the test of the packaged Windows app.

  grid.emd           Velox layout: one dark square of 12 nm on a bright field at 0.5 nm per pixel. The app reads .emd
                     files in a helper process started with the bundled Python.
  afm/staircase.gwy  Gwyddion file: a vicinal staircase with 0.3905 nm steps, for the AFM batch tool.

Usage: python .github/write_samples.py out_directory
"""

import sys
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "backend"), str(root / "backend" / "tests")]
from test_groups import vicinal  # noqa: E402
from test_native import gwy_bytes  # noqa: E402
from test_native_tem import stack, velox_bytes, velox_metadata  # noqa: E402

out = Path(sys.argv[1])
(out / "afm").mkdir(parents=True, exist_ok=True)
a = np.full((96, 96), 3000, "uint16")
a[36:60, 36:60] = 600
(out / "grid.emd").write_bytes(velox_bytes({"aa": (stack(a), velox_metadata("BM-Ceta", size=(5e-10, 5e-10), camera=True))}))
z = vicinal()  # heights in nm on 4 nm pixels
(out / "afm" / "staircase.gwy").write_bytes(gwy_bytes(z * 1e-9, z.shape[1] * 4e-9, z.shape[0] * 4e-9))
