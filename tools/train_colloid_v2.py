"""Fit the colloid-v2 forest on hand-annotated literature micrographs. Nothing from the dataset is redistributed.

  python tools/train_colloid_v2.py --data ~/nanoveris-public

Training data: the first 300 images of the EMPS training split (Yildirim and Cole, J. Chem. Inf. Model. 2021,
https://github.com/by256/emps, MIT). The last 66 training images are a development set for choosing settings.
The published EMPS test split and the PSDI gold-nanoparticle fields are never read here.

Three pixel classes are learned at the working scale used by the detector: background, particle core and
particle rim (within two working pixels of the outline). Separating core from rim lets touching particles
with a visible seam fall apart without any shape assumption.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage as ndi

root = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(root))
from plugins import classify, colloids  # noqa: E402

FIT = 300


def split_ids(emps):
    ids = [r[0] for r in csv.reader((emps / "train.csv").open())]
    return ids[:FIT], ids[FIT:]


def classes(image, truth):
    """Features and class map at working scale, exactly as the detector will see the image."""
    pol = "dark" if image[truth > 0].mean() < image[truth == 0].mean() else "bright"
    k = colloids.working(image, pol)
    small = tuple(max(16, round(n * k)) for n in image.shape)
    x = classify._norm(image)
    x = colloids.resize(1 - x if pol == "bright" else x, small, cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    lab = cv2.resize(truth.astype("f"), small[::-1], interpolation=cv2.INTER_NEAREST).astype(np.int32)
    edge = (ndi.maximum_filter(lab, 3) != lab) | (ndi.minimum_filter(lab, 3) != lab)
    y = np.where(lab > 0, np.where(ndi.distance_transform_edt(~edge) <= 2, 2, 1), 0)
    return classify.feature_stack(x), y.ravel()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--trees", type=int, default=16)
    ap.add_argument("--leaves", type=int, default=400)
    a = ap.parse_args()
    emps = a.data / "emps"
    rng = np.random.default_rng(7)
    X, Y, held = [], [], []
    for name in split_ids(emps)[0]:
        image = cv2.imread(str(emps / "images" / (name + ".png")), cv2.IMREAD_GRAYSCALE)
        truth = cv2.imread(str(emps / "segmaps" / (name + ".png")), -1)
        if not truth.any() or truth.all():
            continue
        feats, y = classes(image, truth)
        if len(held) < 40 and len(X) % 21 == 0:
            held.append((feats, y))
        for c in range(3):
            idx = np.flatnonzero(y == c)
            if len(idx):
                take = rng.choice(idx, min(len(idx), 500), replace=False)
                X.append(feats[take])
                Y.append(y[take])
    X, Y = np.vstack(X), np.concatenate(Y)
    print("samples per class:", np.bincount(Y))
    from sklearn.ensemble import RandomForestClassifier

    model = RandomForestClassifier(a.trees, max_leaf_nodes=a.leaves, min_samples_leaf=8, class_weight="balanced", n_jobs=-1, random_state=7).fit(X, Y)
    trees = []
    for est in model.estimators_:
        t = est.tree_
        prob = t.value[:, 0, 1:] / t.value[:, 0].sum(axis=1, keepdims=True)
        trees.append([t.children_left.tolist(), t.children_right.tolist(), t.feature.tolist(), [float(f"{v:.6g}") for v in t.threshold], np.round(prob, 4).ravel().tolist()])
    out = root / "models" / "colloid-v2.json"
    out.write_bytes(json.dumps(trees, separators=(",", ":")).encode())
    print(out, out.stat().st_size, "bytes")
    # Area calibration on training images: the cut on core + rim probability whose foreground area equals the annotated area.
    proba = colloids.forest("colloid-v2")[0]
    score = [(proba(f).sum(1), y > 0) for f, y in held]
    for cut in np.arange(0.3, 0.8, 0.05):
        print(f"cut {cut:.2f}: predicted/annotated area {sum((s > cut).sum() for s, _ in score) / sum(t.sum() for _, t in score):.3f}")


if __name__ == "__main__":
    main()
