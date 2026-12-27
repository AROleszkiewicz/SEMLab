"""Generate the synthetic demo images in backend/demo/ (shown when backend/samples/ is empty, and used by the tests).

Everything is computed, so the true answers are known and the files can be published:
  demo_grating.tif    lines, pitch 80 px x 2.5 nm = 200 nm, line width 90 nm, slight edge roughness, ZEISS-style tags
  demo_particles.tif  160 non-overlapping discs of mean diameter 60 nm (SD 12 nm) at 2 nm/px
  demo_grains.tif     250-cell Voronoi grain structure with dark boundaries, 20 nm/px
  demo_fibres.tif     straight fibres of diameter 120 nm at 10 nm/px
  demo_pads.tif       12 square pads in 3 dose rows, 6/14/22 nm larger than drawn; demo_pads.dxf is the design (400 nm squares)
  demo_stack.tif      8 noisy frames of one scene, each drifted by (3, -2) px
Run from the repository root: python tools/make_demo.py
"""
import json
from pathlib import Path

import cv2
import numpy as np
import tifffile
from scipy.ndimage import gaussian_filter, gaussian_filter1d, shift
from scipy.spatial import cKDTree
from scipy.special import expit

OUT = Path(__file__).resolve().parent.parent / 'backend' / 'demo'
W, H, BAR = 768, 576, 36


def bar(img):
    """White instrument info bar with dark text, as a real SEM file would have."""
    out = np.vstack([img, np.full((BAR, img.shape[1]), 255.)])
    out = np.clip(np.rint(out), 0, 255).astype(np.uint8)
    cv2.putText(out, 'SEMLab synthetic demo image', (14, img.shape[0] + 24), cv2.FONT_HERSHEY_SIMPLEX, .55, 0, 1, cv2.LINE_AA)
    return out


def zeiss(px, kv='5.00', mag='45.00 K X'):
    s = (f'0\r\n0\r\n0\r\nAP_IMAGE_PIXEL_SIZE\r\nImage Pixel Size = {px:.3f} nm\r\nAP_ACTUALKV\r\nEHT = {kv} kV\r\nAP_MAG\r\nMag = {mag}\r\n'
         'AP_WD\r\nWD = 4.2 mm\r\nDP_DETECTOR_TYPE\r\nDetector = InLens\r\nAP_DATE\r\nDate :01 Dec 2026\r\n').encode()
    return [(34118, 's', 0, s, True)]


def save(name, img, px):
    tifffile.imwrite(OUT / name, img, extratags=zeiss(px), metadata=None, compression='deflate', predictor=True)


def grating(rng):
    x = np.arange(W)[None, :]
    d = np.full((H, W), 1e9)
    for k in range(-1, W // 80 + 2):
        c = 80 * k + 40
        l, r = (gaussian_filter1d(rng.normal(0, 1, H + 80), 8)[40:-40] for _ in range(2))
        l, r = l / l.std() * .8, r / r.std() * .8
        d = np.minimum(d, np.maximum(c - 18 + l[:, None] - x, x - (c + 18 + r[:, None])))
    img = 60 + 110 * expit(-d / 1.2) + 45 * np.exp(-(d / 3) ** 2)
    return img + rng.normal(0, 7, img.shape)


def particles(rng):
    big = np.zeros((H, W))
    pts = []
    while len(pts) < 160:
        r = np.clip(rng.normal(15, 3), 6, 26)
        c = rng.uniform([r + 4, r + 4], [W - r - 4, H - r - 4])
        if all(np.hypot(*(c - q[:2])) > r + q[2] + 5 for q in pts):
            pts.append((*c, r))
    y, x = np.mgrid[:H, :W]
    for cx, cy, r in pts:
        d = np.hypot(x - cx, y - cy) - r
        big = np.maximum(big, expit(-d / .8))
    return 55 + 125 * big + rng.normal(0, 8, big.shape), pts


def grains(rng, n=250, gap=22):
    s = []
    while len(s) < n:                    # minimum spacing, so no cell is smaller than its own boundary
        c = rng.uniform(0, 1, 2) * [W, H]
        if all(np.hypot(*(c - q)) > gap for q in s):
            s.append(c)
    s = np.array(s)
    y, x = np.mgrid[:H, :W]
    d, i = cKDTree(s).query(np.c_[x.ravel(), y.ravel()], k=8)
    sep = np.linalg.norm(s[i[:, 1:]] - s[i[:, :1]], axis=2)
    edge = ((d[:, 1:] ** 2 - d[:, :1] ** 2) / (2 * sep)).min(1).reshape(H, W)      # true distance to the nearest cell wall
    tone = rng.uniform(120, 190, n)[i[:, 0]].reshape(H, W)
    return gaussian_filter(np.where(edge < 1.5, 45, tone), .8) + rng.normal(0, 6, (H, W)), len(np.unique(i[:, 0]))


def fibres(rng):
    y, x = np.mgrid[:H, :W]
    img = np.zeros((H, W))
    for _ in range(14):
        t, c = rng.uniform(0, np.pi), rng.uniform([80, 80], [W - 80, H - 80])
        d = np.abs((x - c[0]) * np.sin(t) - (y - c[1]) * np.cos(t)) - 6
        img = np.maximum(img, expit(-d / .7))
    return 50 + 130 * img + rng.normal(0, 8, img.shape)


def pads(rng, px=5.):
    """Pads of 400 nm drawn size at 900 nm pitch; row k (Layer_k) is 6 + 8k nm larger than drawn. Design in µm, y up."""
    import ezdxf
    doc = ezdxf.new(); doc.units = 13
    y, x = np.mgrid[:H, :W]
    img = np.zeros((H, W))
    for r in range(3):
        for c in range(4):
            cx, cy, w = 120 + c * 180, 108 + r * 180, (400 + 6 + 8 * r) / px
            d = np.maximum(np.abs(x - cx), np.abs(y - cy)) - w / 2
            img = np.maximum(img, expit(-d / .8))
            X, Y, h = cx * px / 1000, -cy * px / 1000, .2
            doc.modelspace().add_lwpolyline([(X - h, Y - h), (X + h, Y - h), (X + h, Y + h), (X - h, Y + h)], close=True, dxfattribs=dict(layer=f'Layer_{r + 1}'))
    doc.modelspace().add_lwpolyline([(0, -2.88), (3.84, -2.88), (3.84, 0), (0, 0)], close=True, dxfattribs=dict(layer='Markers'))
    doc.saveas(OUT / 'demo_pads.dxf')
    return 60 + 120 * img + rng.normal(0, 7, img.shape)


def main():
    OUT.mkdir(exist_ok=True)
    rng = np.random.default_rng(20261226)
    save('demo_grating.tif', bar(grating(rng)), 2.5)
    p, pts = particles(rng)
    save('demo_particles.tif', bar(p), 2.0)
    g, ng = grains(rng)
    save('demo_grains.tif', bar(g), 20.0)
    save('demo_fibres.tif', bar(fibres(rng)), 10.0)
    scene = gaussian_filter(rng.normal(0, 1, (300, 300)), 4)
    scene = 120 + 45 * scene / scene.std()
    fr = [np.clip(shift(scene, (-2 * i, 3 * i), order=1, mode='nearest')[30:286, 22:278] + rng.normal(0, 22, (256, 256)), 0, 255) for i in range(8)]
    tifffile.imwrite(OUT / 'demo_stack.tif', np.rint(fr).astype(np.uint8), photometric='minisblack', compression='deflate')
    save('demo_pads.tif', bar(pads(rng)), 5.0)
    truth = dict(pads=dict(drawn_nm=400, larger_nm=[6, 14, 22]), grating=dict(pitch_nm=200, width_nm=90), particles=dict(n=len(pts), mean_nm=round(float(np.mean([q[2] for q in pts])) * 4, 3)),
                 grains=dict(n=ng, area_px=W * H), fibres=dict(diameter_nm=120), stack=dict(frames=8, dx=3, dy=-2))
    (OUT / 'truth.json').write_text(json.dumps(truth, indent=1) + '\n')


if __name__ == '__main__':
    main()
