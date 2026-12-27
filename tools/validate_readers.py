"""Compare the native DigitalMicrograph reader with ncempy on public sample files.

  pip install ncempy
  python tools/validate_readers.py --data ~/nanoveris-public

The files are the DigitalMicrograph test images of RosettaSciIO (https://github.com/hyperspy/rosettasciio, GPL-3.0).
They are downloaded on demand into --data and are not part of this repository.
"""

import argparse
import sys
import urllib.parse
import urllib.request
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import native  # noqa: E402

BASE = "https://raw.githubusercontent.com/hyperspy/rosettasciio/main/rsciio/tests/data/digitalmicrograph/"
FILES = ["Fei HAADF-UK_location.dm3", "test_stackbuilder_imagestack.dm3"] + [
    "2D/" + n
    for n in "test-1.dm3 test-1.dm4 test-2.dm3 test-6.dm4 test-10.dm3 test-12.dm4 test-23.dm3 test_STEM_image.dm3 test_diffraction_pattern.dm3 test-MonarcCL_mono-image.dm4".split()
]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, type=Path)
    folder = ap.parse_args().data / "dm"
    folder.mkdir(parents=True, exist_ok=True)
    from ncempy.io import dm

    warnings.simplefilter("ignore")
    same = refused = 0
    for name in FILES:
        path = folder / Path(name).name
        if not path.exists():
            urllib.request.urlretrieve(BASE + urllib.parse.quote(name), path)
        try:
            mine = native.read(path.name, path.read_bytes())[0]
        except Exception as e:  # noqa: BLE001
            refused += 1
            print(f"{path.name}: refused ({getattr(e, 'detail', e)})")
            continue
        with dm.fileDM(str(path)) as d:
            ref = d.getDataset(0)
        ok = (
            ref["data"].shape == mine["data"].shape
            and np.array_equal(ref["data"], mine["data"])
            and np.allclose([float(x) for x in ref["pixelSize"]], mine["axis_scale"])
            and list(ref["pixelUnit"]) == mine["axis_units"]
        )
        same += ok
        print(f"{path.name}: {'identical pixels, scale and units' if ok else 'DIFFERENT'} {mine['data'].shape} {mine['data'].dtype}")
    print(f"{same} identical, {refused} refused, {len(FILES) - same - refused} different, of {len(FILES)}")
    sys.exit(0 if same + refused == len(FILES) else 1)
