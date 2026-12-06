"""Synthetic EDS maps (Au on the pads, Si elsewhere) for Group_2_16.tif, used by qa/eds.js. Run from backend/."""
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, '.')
from core import decode  # noqa: E402
from metrology import data_height  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else '/tmp/edsdemo')
out.mkdir(parents=True, exist_ok=True)
a, v, m = decode(Path('samples/Group_2_16.tif').read_bytes())
H = data_height(v)
pad = (cv2.GaussianBlur(v[:H].astype(float), (0, 0), 2) > 128).astype(float)
rng = np.random.default_rng(1)
small = lambda x: cv2.resize(x, (256, int(256 * H / v.shape[1])), interpolation=cv2.INTER_AREA)  # noqa: E731
cv2.imwrite(str(out / 'Group_2_16_Au Ma.png'), np.clip(rng.poisson(small(pad) * 30 + 1) * 6, 0, 255).astype(np.uint8))
cv2.imwrite(str(out / 'Group_2_16_Si Ka.png'), np.clip(rng.poisson(small(1 - pad) * 20 + 2) * 8, 0, 255).astype(np.uint8))
