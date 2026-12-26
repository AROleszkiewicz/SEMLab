"""Score the particle detectors on public, hand-annotated micrographs.

Nothing is bundled: pass --data to choose where the files are downloaded.

  python tools/validate_public.py --data ~/nanoveris-public --out validation/public.json

Datasets
  gold   24 experimental bright-field TEM fields of gold nanoparticles with manual instance outlines.
         Stewart and Da Silva De Sa, PSDI record sgvf0-j3g53, CC BY 4.0. Only val/ is read from the remote archive.
  synth  40 simulated fields from the same PSDI record (its test split), used here only to choose the splitting depth.
  dev    The last 66 images of the EMPS training split, used here only to choose settings.
  emps   Electron Microscopy Particle Segmentation, 465 literature SEM and TEM panels with instance maps.
         Yildirim and Cole, J. Chem. Inf. Model. 2021, https://github.com/by256/emps, MIT. The published test split is scored.

An object counts as found when its intersection over union with one predicted object exceeds 0.5.
"""

import argparse
import csv
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from plugins import colloids  # noqa: E402

PSDI = "https://data-collections.psdi.ac.uk/api/records/sgvf0-j3g53/files/"


def fetch(data, tuning=False):
    gold, emps = data / "psdi", data / "emps"
    if not (gold / "val.json").exists():
        from remotezip import RemoteZip  # pip install remotezip

        gold.mkdir(parents=True, exist_ok=True)
        with RemoteZip(PSDI + "images.zip/content") as z:
            z.extractall(gold, [n for n in z.namelist() if n.startswith("val/") and n.endswith(".png")])
        urllib.request.urlretrieve(PSDI + "instances_annotations_val.json/content", gold / "val.json")
    if tuning and not (gold / "test.json").exists():
        from remotezip import RemoteZip

        urllib.request.urlretrieve(PSDI + "instances_annotations_test.json/content", gold / "test.json")
        names = sorted(i["file_name"] for i in json.loads((gold / "test.json").read_text())["images"])[:40]
        with RemoteZip(PSDI + "images.zip/content") as z:
            z.extractall(gold, ["test/" + n for n in names])
    if not (emps / "test.csv").exists():
        subprocess.run(["git", "clone", "--depth", "1", "https://github.com/by256/emps.git", str(emps)], check=True)
    return gold, emps


def gold_fields(root, split="val"):
    j = json.loads((root / (split + ".json")).read_text())
    for im in sorted(j["images"], key=lambda i: i["file_name"]):
        if not (root / split / im["file_name"]).exists():
            continue
        truth = np.zeros((im["height"], im["width"]), np.int32)
        k = 0
        for a in j["annotations"]:
            if a["image_id"] == im["id"]:
                k += 1
                for poly in a["segmentation"]:
                    cv2.fillPoly(truth, [np.array(poly, np.int32).reshape(-1, 2)], k)
        yield im["file_name"], cv2.imread(str(root / split / im["file_name"]), cv2.IMREAD_GRAYSCALE), truth


def emps_fields(root, split="test"):
    names = [r[0] for r in csv.reader((root / ("test.csv" if split == "test" else "train.csv")).open())]
    for name in names if split == "test" else names[300:]:  # the last 66 training images are the development set
        yield name, cv2.imread(str(root / "images" / (name + ".png")), cv2.IMREAD_GRAYSCALE), cv2.imread(str(root / "segmaps" / (name + ".png")), -1).astype(np.int32)


def polarity(image, truth):
    """The polarity a user would pick by eye: are the annotated particles darker than what surrounds them?"""
    return "dark" if image[truth > 0].mean() < image[truth == 0].mean() else "bright"


def score(truth, pred, minimum):
    """Counts for one field. Objects below the area cutoff are dropped on both sides before matching."""
    for lab in (truth, pred):
        small = np.flatnonzero(np.bincount(lab.ravel()) < minimum)
        lab[np.isin(lab, small)] = 0
    tid, t = np.unique(truth, return_inverse=True)
    pid, q = np.unique(pred, return_inverse=True)
    pairs = np.zeros((len(tid), len(pid)), np.int64)
    np.add.at(pairs, (t.ravel(), q.ravel()), 1)
    t0, p0 = int(tid[0] == 0), int(pid[0] == 0)
    inter = pairs[t0:, p0:]
    at, ap = pairs.sum(1)[t0:], pairs.sum(0)[p0:]
    iou = inter / np.maximum(at[:, None] + ap[None] - inter, 1)
    i, j = np.where(iou > 0.5)
    fg_t, fg_p = truth > 0, pred > 0
    return dict(
        truth=len(at),
        predicted=len(ap),
        matched=len(i),
        inter=int((fg_t & fg_p).sum()),
        union=int((fg_t | fg_p).sum()),
        ecd_ratio=np.sqrt(ap[j] / at[i]).tolist(),
        d50_truth=float(np.median(2 * np.sqrt(at / np.pi))) if len(at) else None,
        d50_pred=float(np.median(2 * np.sqrt(ap / np.pi))) if len(ap) else None,
    )


def pool(rows):
    tp, nt, npred = (sum(r[k] for r in rows) for k in ("matched", "truth", "predicted"))
    ratio = np.concatenate([r["ecd_ratio"] for r in rows]) if tp else np.array([1.0])
    both = [r for r in rows if r["d50_truth"] and r["d50_pred"]]
    return dict(
        fields=len(rows),
        truth=nt,
        predicted=npred,
        matched=tp,
        recall=tp / max(nt, 1),
        precision=tp / max(npred, 1),
        f1=2 * tp / max(nt + npred, 1),
        mask_iou=sum(r["inter"] for r in rows) / max(sum(r["union"] for r in rows), 1),
        matched_ecd_bias_pct=100 * (float(np.median(ratio)) - 1),
        matched_ecd_abs_err_pct=100 * float(np.median(abs(ratio - 1))),
        field_d50_abs_err_pct=100 * float(np.median([abs(r["d50_pred"] / r["d50_truth"] - 1) for r in both])) if both else None,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--only", choices=["gold", "emps", "dev", "synth"])
    ap.add_argument("--detectors", default=",".join(colloids.BENCH))
    ap.add_argument("--limit", type=int, default=0, help="score only the first N fields of each dataset")
    a = ap.parse_args()
    gold, emps = fetch(a.data, a.only == "synth")
    sets = dict(gold=lambda: gold_fields(gold), emps=lambda: emps_fields(emps), dev=lambda: emps_fields(emps, "dev"), synth=lambda: gold_fields(gold, "test"))
    report = {}
    for dataset, fields in sets.items():
        if a.only != dataset if a.only else dataset in ("dev", "synth"):
            continue
        rows = {d: [] for d in a.detectors.split(",")}
        spent = dict.fromkeys(rows, 0.0)
        for n, (name, image, truth) in enumerate(fields()):
            if a.limit and n >= a.limit:
                break
            if not truth.any():
                continue
            pol = polarity(image, truth)
            for d in rows:
                start = time.time()
                pred = colloids.BENCH[d](image, pol)
                spent[d] += time.time() - start
                rows[d].append(dict(field=name, polarity=pol, **score(truth.copy(), pred, 40)))
            print(dataset, n + 1, name, pol, " ".join(f"{d}={rows[d][-1]['matched']}/{rows[d][-1]['truth']}" for d in rows), flush=True)
        report[dataset] = {d: dict(pool(r), seconds_per_field=spent[d] / max(len(r), 1)) for d, r in rows.items()}
        for d, r in report[dataset].items():
            print(f"{dataset:5} {d:14} F1 {r['f1']:.3f}  recall {r['recall']:.3f}  precision {r['precision']:.3f}  mask IoU {r['mask_iou']:.3f}  matched ECD bias {r['matched_ecd_bias_pct']:+.1f}%  field D50 error {r['field_d50_abs_err_pct']:.1f}%")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
