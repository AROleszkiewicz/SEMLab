"""Generate non-proprietary physical reference planes with known answers."""

from pathlib import Path
import numpy as np
import tifffile

out = Path(__file__).resolve().parents[1] / "backend" / "demo"
y, x = np.mgrid[:256, :256]
fields = {
    "z_afm_step": 0.04 * x - 0.025 * y + 12 * (x >= 128) + 0.4 * np.sin(2 * np.pi * y / 16),
    "z_tem_lattice": 100 + 40 * np.cos(2 * np.pi * x / 8) + 20 * np.cos(2 * np.pi * y / 10.24),
    "z_tem_rings": 10 + 200 * np.exp(-0.5 * ((np.hypot(x - 127.5, y - 127.5) - 50) / 1.8) ** 2),
}
for name, data in fields.items():
    tifffile.imwrite(out / (name + ".tif"), data.astype("float32"), compression="deflate", metadata=None)
