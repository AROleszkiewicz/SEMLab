"""Measure a campaign of nanocrystal micrographs: per-field, per-particle and per-synthesis tables with intervals.

One synthesis:
  python tools/tem_series.py images/ out/ --batch "CsPbBr3 A01"

Many syntheses, with reaction conditions carried into the summary and a trend plot:
  python tools/tem_series.py images/ out/ --manifest manifest.csv --trend temperature_C

manifest.csv needs the columns `file` (a name or a pattern such as A01_*.dm3, relative to the image folder) and `synthesis`.
Every other column (temperature_C, time_s, ligand_ratio ...) is copied to syntheses.csv.

A stopped run continues with --resume: fields already measured with the same file hash are skipped.
TIFF, DM3, DM4, SER, EMD and MRC files are read (the first image of a file). Intervals resample whole fields, so they need
three or more fields per synthesis.
"""

import argparse
import base64
import csv
import fnmatch
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import native  # noqa: E402
import process  # noqa: E402
from core import decode  # noqa: E402
from plugins import colloids  # noqa: E402

FIELD_KEYS = (
    "field synthesis sha256 overlay error nm_per_px small edge rejected unit count D10 D50 D90 mean sd cv_pct median_roundness median_circularity "
    "median_aspect median_solidity median_box_long median_box_short median_rectangularity binned"
).split()  # binned: pixel blocks averaged when a native frame exceeds 4096 x 4096 (1: none); nm_per_px describes the analysed pixels
IMAGES = (".tif", ".tiff", ".dm3", ".dm4", ".ser", ".mrc", ".emd")


def safe(s):
    return "'" + s if isinstance(s, str) and s.lstrip().startswith(("=", "+", "-", "@")) else s


def load(path):
    """Pixels, display view and metadata of a TIFF or of a native TEM file (the first image it holds)."""
    b = path.read_bytes()
    if native.reader(path.name):
        p = native.planes(path.name, b)[0]
        a = p["data"]
        a = np.ascontiguousarray(a if a.dtype in (np.uint8, np.uint16) else a.astype(np.float32))
        square = p["dx_nm"] and p["dy_nm"] and abs(p["dx_nm"] - p["dy_nm"]) <= 1e-3 * p["dx_nm"]
        sha = hashlib.sha256(b).hexdigest()
        a, v, m = decode(process.tiff(a, p["dx_nm"] if square else None, dict(source="File header of " + path.name), [dict(name=path.name, sha256=sha)], []), None)
        return a, v, dict(m, sha256=sha, binned=p["binned"])
    return decode(b, None)


def assign(paths, manifest):
    """Synthesis and conditions for every image named by the manifest, in manifest order."""
    with manifest.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows or "file" not in rows[0] or "synthesis" not in rows[0]:
        raise SystemExit("The manifest needs the columns `file` and `synthesis`.")
    chosen, conditions = {}, {}
    for row in rows:
        name = (row["synthesis"] or "").strip()
        hits = [p for p in paths if fnmatch.fnmatchcase(p.name, row["file"].strip())]
        if not name or not hits:
            raise SystemExit(f"Manifest row {row} names no synthesis or matches no image.")
        extra = {k: v for k, v in row.items() if k not in ("file", "synthesis")}
        if conditions.setdefault(name, extra) != extra:
            raise SystemExit(f"Synthesis {name} has two different sets of conditions in the manifest.")
        for p in hits:
            if chosen.setdefault(p, name) != name:
                raise SystemExit(f"{p.name} is assigned to two syntheses.")
    return chosen, conditions


def summarise(out, conditions, trend):
    """Per-synthesis table from the particle table on disk, so a resumed run and a single run give the same numbers."""
    with (out / "particles.csv").open(newline="", encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    table = []
    for name in sorted({r["batch"] for r in rows}):
        mine = [r for r in rows if r["batch"] == name]
        fields = sorted({r["field"] for r in mine})
        d = np.array([float(r["ecd"]) for r in mine])
        groups = [np.array([float(r["ecd"]) for r in mine if r["field"] == f]) for f in fields]
        d50 = colloids.interval(groups, np.median)
        cv = colloids.interval(groups, lambda x: 100 * x.std(ddof=1) / x.mean() if len(x) > 1 else 0.0)
        p10, p50, p90 = np.percentile(d, [10, 50, 90])
        table.append(
            dict(
                synthesis=name.lstrip("'"),
                **conditions.get(name.lstrip("'"), {}),
                fields=len(fields),
                particles=len(d),
                unit=mine[0]["unit"],
                D10=p10,
                D50=p50,
                D90=p90,
                mean=d.mean(),
                sd=d.std(ddof=1) if len(d) > 1 else "",
                cv_pct=100 * d.std(ddof=1) / d.mean() if len(d) > 1 else "",
                D50_low95=d50[0] if d50 else "",
                D50_high95=d50[1] if d50 else "",
                cv_low95=cv[0] if cv else "",
                cv_high95=cv[1] if cv else "",
                median_aspect=np.median([float(r["aspect"]) for r in mine]),
                median_roundness=np.median([float(r["roundness"]) for r in mine]),
                median_rectangularity=np.median([float(r["rectangularity"]) for r in mine]),
                flagged_pct=100 * np.mean([r["review"] == "True" for r in mine]),
                **{k + "_pct": 100 * np.mean([r["shape"] == k for r in mine]) for k in colloids.SHAPES},
            )
        )
    keys = list(dict.fromkeys(k for row in table for k in row))
    with (out / "syntheses.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows({k: safe(v) for k, v in row.items()} for row in table)
    if trend:
        plot(out, table, trend)
    return table


def plot(out, table, trend):
    """D50 with its field-bootstrap interval against one numeric condition, as a dependency-free SVG."""
    try:
        pts = sorted((float(r[trend]), float(r["D50"]), r["D50_low95"], r["D50_high95"], r["synthesis"]) for r in table)
    except (KeyError, ValueError):
        raise SystemExit(f"--trend {trend}: every synthesis needs a numeric value in that manifest column.") from None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    lo = min([p[2] for p in pts if p[2] != ""] + ys)
    hi = max([p[3] for p in pts if p[3] != ""] + ys)
    X = lambda x: 70 + 500 * (x - xs[0]) / ((xs[-1] - xs[0]) or 1)  # noqa: E731
    Y = lambda y: 300 - 250 * (y - lo) / ((hi - lo) or 1)  # noqa: E731
    marks = "".join(
        (f'<line x1="{X(x):.1f}" x2="{X(x):.1f}" y1="{Y(a):.1f}" y2="{Y(b):.1f}" stroke="#148780" stroke-width="2"/>' if a != "" else "")
        + f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="4.5" fill="#148780"><title>{name}: {y:.3g}</title></circle>'
        for x, y, a, b, name in pts
    )
    rho = ""
    if len(pts) >= 4:
        rank = lambda v: np.argsort(np.argsort(v))  # noqa: E731
        rho = f"Spearman rank correlation {np.corrcoef(rank(xs), rank(ys))[0, 1]:+.2f} over {len(pts)} syntheses (descriptive, not a test)"
    unit = table[0]["unit"]
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 370" font-family="sans-serif" font-size="13">'
        '<rect width="620" height="370" fill="#fff"/><path d="M70 40V300H580" fill="none" stroke="#333"/>'
        f'<text x="70" y="24" font-weight="600">Median diameter D50 ({unit}) against {trend}</text>'
        f'<text x="62" y="304" text-anchor="end">{lo:.3g}</text><text x="62" y="54" text-anchor="end">{hi:.3g}</text>'
        f'<text x="70" y="320">{xs[0]:g}</text><text x="570" y="320" text-anchor="end">{xs[-1]:g}</text>'
        f'<text x="325" y="340" text-anchor="middle">{trend}</text><text x="70" y="360" fill="#555">{rho}. Bars: 95% interval over fields.</text>{marks}</svg>'
    )
    (out / "trend.svg").write_text(svg, encoding="utf8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("output", type=Path, help="New directory. An existing one is only reused with --resume")
    ap.add_argument("--batch", help="Synthesis ID when every image belongs to one synthesis")
    ap.add_argument("--manifest", type=Path, help="CSV with the columns file, synthesis and any reaction conditions")
    ap.add_argument("--trend", help="Numeric manifest column to plot D50 against")
    ap.add_argument("--resume", action="store_true", help="Continue a stopped run in the same output directory")
    ap.add_argument("--nm-per-px", type=float, help="Explicit override for ALL images, square pixels only")
    ap.add_argument("--detector", choices=["otsu", "real", "starter", "dark", "bright"], default="otsu")
    ap.add_argument("--polarity", choices=["dark", "bright"], default="dark")
    ap.add_argument("--speck-pct", type=float, default=20, help="Drop objects below this percentage of the typical diameter")
    ap.add_argument("--no-split", action="store_true", help="Do not divide touching particles")
    ap.add_argument("--split", action="store_true", help=argparse.SUPPRESS)  # accepted for scripts written for 2.0
    ap.add_argument("--labels", type=Path, help="Saved training JSON; supply --reference too")
    ap.add_argument("--reference", type=Path)
    ap.add_argument("--target", type=int, default=0)
    ap.add_argument("--min-area-px", type=int, default=40)
    args = ap.parse_args()
    paths = sorted(f for f in args.folder.iterdir() if f.is_file() and f.suffix.lower() in IMAGES)
    if not paths:
        ap.error("No TIFF, DM3 or DM4 files in this directory.")
    if bool(args.batch) == bool(args.manifest):
        ap.error("Give either --batch or --manifest.")
    if args.trend and not args.manifest:
        ap.error("--trend needs a manifest.")
    if args.nm_per_px is not None and not 0 < args.nm_per_px < 1e7:
        ap.error("Check nm per pixel.")
    if bool(args.labels) != bool(args.reference):
        ap.error("Use both --labels and --reference.")
    chosen, conditions = assign(paths, args.manifest) if args.manifest else ({p: args.batch for p in paths}, {})
    paths = [p for p in paths if p in chosen]
    legacy = args.detector in ("dark", "bright")
    params = dict(
        detector="otsu" if legacy else args.detector,
        polarity=args.detector if legacy else args.polarity,
        speck_pct=args.speck_pct,
        min_area_px=args.min_area_px,
        split=not args.no_split,
    )
    if args.labels:
        tr = json.loads(args.labels.read_text(encoding="utf8"))
        ref = decode(args.reference.read_bytes(), None)
        params.update(detector="paint", classes=tr["classes"], strokes=tr["strokes"], target=args.target, _ref=ref, reference_hash=ref[2]["sha256"])
    fitted = colloids.detector(params)
    out = args.output
    record = dict(params={k: v for k, v in params.items() if k != "_ref"}, model=fitted[1], override_nm_per_px=args.nm_per_px)
    done = {}
    if out.exists():
        if not args.resume:
            ap.error("The output directory exists. Choose a new one or continue it with --resume.")
        if json.loads((out / "run.json").read_text()) != json.loads(json.dumps(record)):
            ap.error("This output directory was made with different settings. Start a new one.")
        with (out / "fields.csv").open(newline="", encoding="utf8") as f:
            done = {r["field"]: r["sha256"] for r in csv.DictReader(f) if not r["error"]}
    else:
        out.mkdir(parents=True)
        (out / "run.json").write_text(json.dumps(record, indent=2))
    failures = skipped = 0
    fresh = not (out / "particles.csv").exists() or (out / "particles.csv").stat().st_size == 0
    with (out / "fields.csv").open("a", newline="", encoding="utf8") as fields, (out / "particles.csv").open("a", newline="", encoding="utf8") as particles:
        keys = FIELD_KEYS
        if fields.tell():  # a run continued from an earlier version keeps the columns it started with
            with (out / "fields.csv").open(newline="", encoding="utf8") as f:
                keys = next(csv.reader(f))
        fw = csv.DictWriter(fields, keys, extrasaction="ignore")
        if not fields.tell():
            fw.writeheader()
        pw = csv.writer(particles)
        for i, path in enumerate(paths, 1):
            info = dict(field=path.name, synthesis=chosen[path])
            try:
                if path.stat().st_size > 300_000_000:
                    raise ValueError("File exceeds 300 MB")
                a, v, m = load(path)
                info.update(sha256=m["sha256"], binned=m.get("binned", 1))
                if done.get(path.name) == m["sha256"]:
                    skipped += 1
                    continue
                if args.nm_per_px:
                    m["pixel"] = args.nm_per_px
                if not m.get("pixel") or not np.isfinite(m["pixel"]) or m["pixel"] <= 0:
                    raise ValueError("No valid scale")
                r = colloids.run(a, v, m, dict(params, image=path.name, batch=chosen[path]), fitted=fitted)
                info.update(r["by_field"][0], overlay=f"{i:05d}.png")
                (out / info["overlay"]).write_bytes(base64.b64decode(r["overlay"].split(",")[1]))
                for row in r["records"]:
                    if fresh:
                        pw.writerow(row.keys())
                        fresh = False
                    pw.writerow(map(safe, row.values()))
                particles.flush()
            except Exception as e:  # noqa: BLE001
                failures += 1
                info["error"] = str(e.detail if isinstance(e, HTTPException) else e)[:300]
            fw.writerow({k: safe(v) for k, v in info.items()})
            fields.flush()
            print(i, len(paths), path.name, info.get("error", info.get("count")), flush=True)
    table = summarise(out, conditions, args.trend) if not fresh else []
    print(f"{len(table)} syntheses summarised in {out / 'syntheses.csv'}; {skipped} fields skipped as already measured.")
    if failures:
        raise SystemExit(f"{failures} fields failed. Inspect fields.csv before using the summary.")


if __name__ == "__main__":
    main()
