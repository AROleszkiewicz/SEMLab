"""Generate non-proprietary physical reference planes with known answers."""

from pathlib import Path
import numpy as np
import tifffile

out = Path(__file__).resolve().parents[1] / "backend" / "demo"
y, x = np.mgrid[:256, :256]
rng = np.random.default_rng(7)
# Vicinal SrTiO3-like surface: 0.3905 nm steps every 120 nm at 4 nm/px, scanner tilt and 0.03 nm noise.
along = (x * 4 * np.cos(0.3) + y * 4 * np.sin(0.3)) / 120
fields = {
    "z_afm_terraces": 0.3905 * np.floor(along) + 0.004 * x - 0.006 * y + rng.normal(0, 0.03, x.shape),
    # Stripe domains: 80 nm period at 5 nm/px, wave vector 28.6 degrees from X.
    "z_mfm_stripes": 10 * np.sign(np.sin(2 * np.pi * (x * np.cos(0.5) + y * np.sin(0.5)) / 16)) + rng.normal(0, 1, x.shape) + 0.05 * x,
    "z_afm_step": 0.04 * x - 0.025 * y + 12 * (x >= 128) + 0.4 * np.sin(2 * np.pi * y / 16),
    "z_tem_lattice": 100 + 40 * np.cos(2 * np.pi * x / 8) + 20 * np.cos(2 * np.pi * y / 10.24),
    "z_tem_rings": 10 + 200 * np.exp(-0.5 * ((np.hypot(x - 127.5, y - 127.5) - 50) / 1.8) ** 2),
}


def inside(corners):
    """Pixels inside a convex polygon given by its corners in order, (x, y) in pixels."""
    c = np.array(corners, float)
    side = [(b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) for a, b in zip(c, np.roll(c, -1, 0))]
    return np.all(np.array(side) >= 0, 0) | np.all(np.array(side) <= 0, 0)


# MoS2-like flake at 20 nm/px: three layers of 0.65 nm (1.95 nm) with a five-layer part (3.25 nm) on a tilted substrate,
# 0.08 nm noise and 0.3 nm offsets between scan lines. Drawn last so that the planes above keep their random numbers.
flake = 0.012 * x - 0.008 * y + rng.normal(0, 0.08, x.shape) + rng.normal(0, 0.3, (256, 1))
flake[inside([(40, 60), (150, 30), (215, 110), (170, 215), (70, 190)])] += 3 * 0.65
flake[inside([(120, 95), (190, 120), (165, 195), (110, 160)])] += 2 * 0.65
fields["z_afm_flake"] = flake
for name, data in fields.items():
    tifffile.imwrite(out / (name + ".tif"), data.astype("float32"), compression="deflate", metadata=None)
