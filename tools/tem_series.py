"""Scan one synthesis directory, writing auditable CSVs and per-image outlines."""

import argparse
import base64
import csv
import json
import sys
from pathlib import Path
import numpy as np
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from core import decode
from plugins import colloids


def safe(s):
    return "'" + s if isinstance(s, str) and s.lstrip().startswith(("=", "+", "-", "@")) else s


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("output", type=Path, help="New directory, never overwritten")
    ap.add_argument("--batch", required=True)
    ap.add_argument("--nm-per-px", type=float, help="Explicit override for ALL images, square pixels only")
    ap.add_argument("--detector", choices=["dark", "bright", "starter"], default="starter")
    ap.add_argument("--labels", type=Path, help="Saved training JSON; supply --reference too")
    ap.add_argument("--reference", type=Path)
    ap.add_argument("--target", type=int, default=0)
    ap.add_argument("--min-area-px", type=int, default=40)
    ap.add_argument("--split", action="store_true")
    args = ap.parse_args()
    paths = sorted(f for f in args.folder.iterdir() if f.is_file() and f.suffix.lower() in (".tif", ".tiff"))
    if not paths:
        ap.error("No TIFFs in this directory.")
    if args.nm_per_px is not None and not 0 < args.nm_per_px < 1e7:
        ap.error("Check nm per pixel.")
    if bool(args.labels) != bool(args.reference):
        ap.error("Use both --labels and --reference.")
    params = dict(detector=args.detector, min_area_px=args.min_area_px, split=args.split, batch=args.batch)
    if args.labels:
        tr = json.loads(args.labels.read_text(encoding="utf8"))
        ref = decode(args.reference.read_bytes(), None)
        params.update(detector="paint", classes=tr["classes"], strokes=tr["strokes"], target=args.target, _ref=ref, reference_hash=ref[2]["sha256"])
    fitted = colloids.detector(params)
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    (out / "run.json").write_text(json.dumps(dict(params={k: v for k, v in params.items() if k != "_ref"}, model=fitted[1], override_nm_per_px=args.nm_per_px), indent=2))
    failures = 0
    with (out / "fields.csv").open("w", newline="", encoding="utf8") as fields, (out / "particles.csv").open("w", newline="", encoding="utf8") as particles:
        keys = [
            "field",
            "batch",
            "sha256",
            "overlay",
            "error",
            "nm_per_px",
            "small",
            "edge",
            "unit",
            "count",
            "D10",
            "D50",
            "D90",
            "mean",
            "sd",
            "cv_pct",
            "median_roundness",
            "median_circularity",
            "median_aspect",
            "median_solidity",
            "median_box_long",
            "median_box_short",
            "median_rectangularity",
        ]
        fw = csv.DictWriter(fields, keys)
        fw.writeheader()
        pw = None
        for i, path in enumerate(paths, 1):
            info = dict(field=path.name, batch=args.batch)
            try:
                if path.stat().st_size > 64000000:
                    raise ValueError("File exceeds 64 MB")
                a, v, m = decode(path.read_bytes(), None)
                info["sha256"] = m["sha256"]
                if args.nm_per_px:
                    m["pixel"] = args.nm_per_px
                if not m.get("pixel") or not np.isfinite(m["pixel"]) or m["pixel"] <= 0:
                    raise ValueError("No valid scale")
                r = colloids.run(a, v, m, dict(params, image=path.name), fitted=fitted)
                info.update(r["by_field"][0], overlay=f"{i:05d}.png")
                (out / info["overlay"]).write_bytes(base64.b64decode(r["overlay"].split(",")[1]))
                for row in r["records"]:
                    if pw is None:
                        pw = csv.writer(particles)
                        pw.writerow(row.keys())
                    pw.writerow(map(safe, row.values()))
                particles.flush()
            except Exception as e:
                failures += 1
                info["error"] = str(e.detail if isinstance(e, HTTPException) else e)[:300]
            fw.writerow({k: safe(v) for k, v in info.items()})
            fields.flush()
            print(i, len(paths), path.name, info.get("error", info.get("count")), flush=True)
    if failures:
        raise SystemExit(f"{failures} fields failed. Inspect fields.csv before pooling.")


if __name__ == "__main__":
    main()
