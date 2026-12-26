"""Score the particle detectors on your own annotated micrographs.

  python tools/validate_lab.py --images fields/ --masks annotations/ --out lab-validation

An annotation is an image with the same file stem as its micrograph (A01_003.dm3 and A01_003.png, or A01_003_mask.tif):
either a label image in which every particle has its own integer, as exported by napari, ilastik, Cellpose or the
ImageJ "Count Masks" option, or a black-and-white mask in which particles do not touch. Annotate complete fields,
including the particles you would normally skip, and include difficult fields: the result describes only what was annotated.

Writes summary.json and fields.csv and prints one row per detector. An object counts as found when its outline overlaps
one annotated particle with intersection over union above 0.5.
"""

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import tifffile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools"))
import native  # noqa: E402
from plugins import colloids  # noqa: E402
from validate_public import polarity, pool, score  # noqa: E402

IMAGES = (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".dm3", ".dm4", ".ser", ".mrc", ".emd")
SUFFIXES = ("", "_mask", "_masks", "_label", "_labels", "-mask", "-labels", "_cp_masks")


def plane(path):
    """One grayscale plane as 8 bit, the form the detectors are tested on."""
    if native.reader(path.name):
        a = native.planes(path.name, path.read_bytes())[0]["data"]
    elif path.suffix.lower() in (".tif", ".tiff"):
        a = tifffile.imread(path)
    else:
        a = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if a is None:
        raise ValueError("cannot be read as an image")
    a = np.asarray(a)
    if a.ndim == 3 and a.shape[-1] in (3, 4):
        a = a[..., :3].astype(float).mean(-1)
    if a.ndim != 2:
        raise ValueError("is not a single plane")
    if a.dtype == np.uint8:
        return a
    a = a.astype(float)
    lo, hi = np.percentile(a, (0.5, 99.5))
    return np.clip(255 * (a - lo) / max(hi - lo, 1e-12), 0, 255).astype("uint8")


def labels(path):
    a = tifffile.imread(path) if path.suffix.lower() in (".tif", ".tiff") else cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if a is None:
        raise ValueError("cannot be read as an annotation")
    a = np.asarray(a)
    if a.ndim == 3:
        a = a[..., :3].max(-1)
    if a.ndim != 2:
        raise ValueError("is not a single plane")
    if len(np.unique(a)) <= 2:  # black and white: one object per connected region
        return cv2.connectedComponents((a > 0).astype("uint8"), connectivity=4)[1].astype(np.int32)
    return a.astype(np.int32)


def pairs(images, masks):
    found = {}
    for m in sorted(masks.iterdir()):
        if m.suffix.lower() in (".tif", ".tiff", ".png"):
            for s in sorted(SUFFIXES, key=len, reverse=True):
                if m.stem.endswith(s):
                    found.setdefault(m.stem[: len(m.stem) - len(s)] if s else m.stem, m)
                    break
    for i in sorted(images.iterdir()):
        if i.suffix.lower() in IMAGES and i.stem in found and found[i.stem] != i:
            yield i, found[i.stem]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--masks", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--detectors", default="otsu+split,real-v2+split,otsu,real-v2")
    ap.add_argument("--min-area-px", type=int, default=40)
    a = ap.parse_args(argv)
    names = a.detectors.split(",")
    unknown = [d for d in names if d not in colloids.BENCH]
    if unknown:
        raise SystemExit(f"Unknown detector {unknown[0]}. Choose from: {', '.join(colloids.BENCH)}")
    todo = list(pairs(a.images, a.masks))
    if not todo:
        raise SystemExit("No micrograph has an annotation with the same file stem. See --help for the naming.")
    rows, spent, failed = {d: [] for d in names}, dict.fromkeys(names, 0.0), []
    for n, (image, mask) in enumerate(todo, 1):
        try:
            v, truth = plane(image), labels(mask)
            if v.shape != truth.shape:
                raise ValueError(f"is {v.shape[1]} x {v.shape[0]} px but its annotation is {truth.shape[1]} x {truth.shape[0]} px")
            if not truth.any():
                raise ValueError("has an empty annotation")
        except Exception as e:  # one unreadable field must not hide the others
            failed.append(f"{image.name}: {e}")
            print(n, len(todo), "skipped", failed[-1], flush=True)
            continue
        pol = polarity(v, truth)
        for d in names:
            start = time.time()
            pred = colloids.BENCH[d](v, pol)
            spent[d] += time.time() - start
            rows[d].append(dict(field=image.name, polarity=pol, **score(truth.copy(), pred, a.min_area_px)))
        print(n, len(todo), image.name, pol, " ".join(f"{d}={rows[d][-1]['matched']}/{rows[d][-1]['truth']}" for d in names), flush=True)
    if not rows[names[0]]:
        raise SystemExit("No field could be scored:\n" + "\n".join(failed))
    summary = {d: dict(pool(r), seconds_per_field=spent[d] / len(r)) for d, r in rows.items()}
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "fields.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["detector", "field", "polarity", "annotated", "detected", "matched", "mask_iou", "d50_annotated_px", "d50_detected_px"])
        for d, r in rows.items():
            for x in r:
                w.writerow([d, x["field"], x["polarity"], x["truth"], x["predicted"], x["matched"], x["inter"] / max(x["union"], 1), x["d50_truth"], x["d50_pred"]])
    best = max(summary, key=lambda d: summary[d]["f1"])
    (a.out / "summary.json").write_text(
        json.dumps(
            dict(detectors=summary, best_f1=best, min_area_px=a.min_area_px, skipped=failed, software="Nanoveris Studio " + json.loads((ROOT / "package.json").read_text())["version"]), indent=1
        )
    )
    for d, r in summary.items():
        d50 = "n/a" if r["field_d50_abs_err_pct"] is None else f"{r['field_d50_abs_err_pct']:.1f}%"
        print(
            f"{d:14} F1 {r['f1']:.3f}  recall {r['recall']:.3f}  precision {r['precision']:.3f}  mask IoU {r['mask_iou']:.3f}  matched ECD bias {r['matched_ecd_bias_pct']:+.1f}%  field D50 error {d50}"
        )
    print(f"{len(rows[names[0]])} fields scored, {len(failed)} skipped. Highest F1: {best}. Fewer than about 20 fields or one session gives a rough estimate only.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
