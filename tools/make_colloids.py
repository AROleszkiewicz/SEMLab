"""Reproducible synthetic TEM phantoms. Training and test seeds are disjoint."""

from pathlib import Path
import sys
import json
import cv2
import numpy as np
import tifffile

root = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(root))
from plugins import classify


def phantom(seed, side=640, scale=1, contrast=1):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:side, :side]
    base = rng.normal(0, 1, (side, side)).astype("f")
    z = 185 + 10 * np.sin(x / 135) + 7 * np.cos(y / 70) + cv2.GaussianBlur(base, (0, 0), 12) * 150
    mask = np.zeros_like(base, dtype="uint8")
    for _ in range(int(side * side / 3350)):
        w, h = rng.uniform(17, 36) * scale, rng.uniform(0.68, 1.16)
        h *= w
        angle = rng.uniform(0, 180)
        round_particle = rng.random() < 0.36
        for _ in range(100):
            cx, cy = rng.integers(32, side - 32, 2).tolist()
            r = int(np.ceil(np.hypot(w, h) / 2)) + 4
            if r >= min(cx, cy, side - cx, side - cy):
                continue
            if not mask[cy - r : cy + r + 1, cx - r : cx + r + 1].any():
                break
        else:
            continue
        patch = mask[cy - r : cy + r + 1, cx - r : cx + r + 1]
        if round_particle:
            cv2.ellipse(patch, (r, r), (int(w / 2), int(h / 2)), angle, 0, 360, 1, -1)
        else:
            cv2.fillConvexPoly(patch, cv2.boxPoints(((r, r), (w, h), angle)).round().astype("i"), 1)
        z[cy - r : cy + r + 1, cx - r : cx + r + 1] -= patch * rng.uniform(60, 116) * contrast
    z = cv2.GaussianBlur(z, (0, 0), rng.uniform(0.65, 1.35)) + base * 6
    return np.clip(z, 0, 255).astype("uint8"), mask


def main():
    cv2.setRNGSeed(73)
    rng = np.random.default_rng(41)
    X = []
    Y = []
    for i in range(12):
        image, mask = phantom(i, 384, rng.uniform(0.6, 1.2), rng.uniform(0.72, 1.2))
        feats = classify.feature_stack(classify._norm(image))
        for c in [0, 1]:
            take = rng.choice(np.flatnonzero(mask.ravel() == c), 1200)
            X.append(feats[take])
            Y.extend([c] * len(take))
    from sklearn.ensemble import RandomForestClassifier

    model = RandomForestClassifier(24, max_depth=9, min_samples_leaf=12, random_state=73).fit(np.vstack(X), Y)
    (root / "models").mkdir(exist_ok=True)
    trees = []
    for est in model.estimators_:
        t = est.tree_
        trees.append([q.tolist() for q in (t.children_left, t.children_right, t.feature, t.threshold, t.value[:, 0, 1] / t.value[:, 0].sum(axis=1))])
    (root / "models" / "colloid-v1.json").write_bytes(json.dumps(trees, separators=(",", ":")).encode())
    for i, scale in enumerate([1, 1.06, 0.98], 1):
        a, _ = phantom(100 + i, scale=scale)
        desc = dict(semlab=1, pixel_nm=0.4, parents=[], steps=[dict(name="Synthetic TEM reference", do="simulation")], meta={})
        tifffile.imwrite(root / "demo" / f"TEM_colloids_{i:02}.tif", a, description=json.dumps(desc), metadata=None, compression="deflate")


if __name__ == "__main__":
    main()
