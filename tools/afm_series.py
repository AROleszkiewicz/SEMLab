"""Measure a folder of AFM scans in one run: step height, terrace width and miscut of vicinal oxide surfaces, or thickness and layer count of flakes.

Vicinal SrTiO3 substrates and oxide films (step of one unit cell, 0.3905 nm):
  python tools/afm_series.py scans/ out/ --mode terraces --unit 0.3905
  python tools/afm_series.py scans/ out/ --mode terraces --unit 0.3905 --rows median --channel "height sensor" --recursive

Graphene, hBN and other van der Waals flakes (layer spacing 0.335 nm, first layer 0.4 nm higher through adsorbates):
  python tools/afm_series.py scans/ out/ --mode flakes --unit 0.335 --offset 0.4

Exported height fields as TIFF (no unit in the file, so the scale is yours to state; applied to every TIFF of the folder):
  python tools/afm_series.py tiffs/ out/ --mode terraces --unit 0.3905 --dx 3.9 --dz 1

Gwyddion (.gwy), Bruker Nanoscope (.spm, .000 to .999), Igor / Asylum Research (.ibw) and Nanonis (.sxm) files are read with their own pixel size and heights
in nanometres. Only channels that the reader converted to nanometres are measured: the one named height, else ZSensor, else topography,
else Z (Nanonis), or the one that --channel picks by a part of its name. The channel that was measured is a column of scans.csv.
Giving --unit is your statement that these files hold numerical heights, not colour renderings or screenshots; it is written to run.json.

A scan whose height levels are not resolved is recorded as `refused` with the reason, and no number is reported for it: that is a result,
not an error. Files without a height channel or without a pixel size in a length unit are `skipped` with the reason; a file that broke
the analysis is `failed`. The command ends with an error only when every file failed.

Written to the output directory:
  scans.csv    one row per file: status, step height or flake height, statistics, cautions and the message of a refusal
  levels.csv   one row per terrace level (terraces) or height plateau (flakes) of every measured scan
  <file>.png   the level map of every measured scan
  run.json     settings, software version, start and end, sha256 of every file, counts

A stopped run continues with --resume: scans already measured or refused from an unchanged file are kept, the others are done again.
A changed setting or software version is refused, so that one table never mixes two procedures.
"""

import argparse
import base64
import csv
import hashlib
import json
import os
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import native  # noqa: E402
import native_spm  # noqa: E402
from core import decode  # noqa: E402
from plugins import terraces  # noqa: E402

TIFF = (".tif", ".tiff")
AUTO = ("height", "zsensor", "z sensor", "topograph")  # what instruments call the topography channel, in order of preference
STATES = ("measured", "refused", "failed", "skipped")
CONFIRMED = "Heights confirmed on the command line: --unit was given, which states that the files hold numerical heights."
BASE = "file sha256 channel width_px height_px pixel_x_nm pixel_y_nm scan_x_nm scan_y_nm binned mode status quantity value unit".split()
TAIL = "caution image message method".split()
# Statistics of the analysis by the start of their name (lower case, without brackets), and the column each one fills.
COLUMNS = dict(
    terraces={
        "step in expected units": "step_in_units",
        "step height uncertainty within this scan": "step_u_pm",
        "step height standard error": "step_se_pm",
        "steps between neighbouring levels": "steps_per_level",
        "step change with a cubic background": "step_change_cubic_pct",
        "largest step difference between field halves": "step_halves_pct",
        "step difference between bunching and level fit": "step_bunching_vs_fit_pct",
        "scan lines left out as streaks": "streak_lines",
        "scan-line baseline wander sd": "line_wander_sd_nm",
        "height bunching": "bunching",
        "bunching of unfiltered heights": "bunching_unfiltered",
        "levels in field": "levels",
        "mean terrace width": "terrace_width_nm",
        "miscut": "miscut_deg",
        "on-terrace sq": "terrace_sq_nm",
        "edge margin": "edge_margin_px",
        "scan lines aligned": "lines_aligned",
        "scan-line offset sd": "line_offset_sd_nm",
        "uphill azimuth": "uphill_azimuth_deg",
        "level spacing sd": "level_spacing_sd_nm",
        "standard error of the mean level spacing": "level_spacing_se_pm",
        "histogram peaks": "histogram_peaks",
        "pixels within a quarter step of a level": "near_level_pct",
        "pixels used for level heights": "used_pct",
        "pixel noise": "pixel_noise_nm",
        "bow removed": "bow_nm",
        "step change with a wider edge margin": "step_change_wider_margin_pct",
    },
    flakes={
        "plateaus above substrate": "plateaus",
        "flake coverage": "coverage_pct",
        "substrate roughness": "substrate_sd_nm",
        "substrate share of the field": "substrate_pct",
        "field outside any plateau": "outside_plateaus_pct",
        "scan-line offset sd": "line_offset_sd_nm",
        "dominant flake height from line-by-line differences": "flake_height_by_line_nm",
    },
)
# Columns that are always present, in this order, between the base columns and the tail; statistics without an entry above follow the tail.
MAIN = dict(
    terraces="step_nm step_u_pm step_se_pm step_in_units steps_per_level bunching levels terrace_width_nm miscut_deg terrace_sq_nm edge_margin_px lines_aligned line_offset_sd_nm line_wander_sd_nm streak_lines".split(),
    flakes="flake_height_nm flake_layers plateaus coverage_pct substrate_pct outside_plateaus_pct substrate_sd_nm flake_height_by_line_nm lines_aligned line_offset_sd_nm plateau_heights_nm plateau_layers".split(),
)
UNITS = {"nm": "nm", "pm": "pm", "%": "pct", "\u00b0": "deg", "px": "px"}


def number(s):
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def safe(s):
    """Text that a spreadsheet would run as a formula gets a leading apostrophe. Numbers read back from a table stay numbers."""
    return "'" + s if isinstance(s, str) and s.lstrip().startswith(("=", "+", "-", "@")) and not number(s) else s


def plain(s):
    """The text that `safe` was given."""
    return s[1:] if s.startswith("'") and s[1:].lstrip().startswith(("=", "+", "-", "@")) else s


def software():
    return "Nanoveris Studio " + json.loads((ROOT / "package.json").read_text(encoding="utf8"))["version"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def column(mode, name, unit):
    """Column of scans.csv for one statistic: the short name from COLUMNS, or its own name and unit in lower case with underscores."""
    key = re.sub(r"\s*\(.*?\)", "", name).strip().lower()
    for start, short in sorted(COLUMNS[mode].items(), key=lambda item: -len(item[0])):
        if key.startswith(start):
            return short
    slug = re.sub(r"[^a-z0-9]+", "_", key).strip("_")
    return slug + ("_" + UNITS[unit] if unit in UNITS else "")


def cautions(method):
    """Every sentence of the method note that starts with 'Caution:'."""
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", method) if s.startswith("Caution:"))


class Skip(Exception):
    """A file that holds nothing to measure; the message is the reason that is recorded."""


def height(path, b, args):
    """The height plane of one file in nanometres with its pixel size: data, title, dx, dy, dz, blocks averaged."""
    if path.suffix.lower() in TIFF:
        if not args.dx or not args.dz:
            raise Skip("A TIFF carries no trustworthy pixel size or height unit: give --dx and --dz (and --dy for pixels that are not square).")
        try:
            a = decode(b, None)[0]
        except HTTPException as e:
            raise Skip("Not a height field: " + str(e.detail)) from None
        return a, "TIFF plane", args.dx, args.dy or args.dx, args.dz, 1
    try:
        planes = native.planes(path.name, b)
    except HTTPException as e:
        raise Skip("Not read: " + str(e.detail)) from None
    heights = [p for p in planes if p["z_unit"] == "nm"]
    if not heights:
        found = ", ".join(f"{p['title']} [{p['z_unit'] or 'no unit'}]" for p in planes)
        raise Skip(f"No height channel in nanometres. Channels in the file: {found}.")
    wanted = AUTO if args.channel == "auto" else (args.channel.lower(),)
    named = next((found for found in ([p for p in heights if word in str(p["title"]).lower()] for word in wanted) if found), None)
    if not named and args.channel == "auto":  # Nanonis calls the topography "Z (forward)" and "Z (backward)"
        named = [p for p in heights if str(p["title"]).lower().split(" (")[0] == "z"]
    if not named:
        asked = "named height, ZSensor, topography or Z" if args.channel == "auto" else f"with '{args.channel}' in its name"
        raise Skip(f"No height channel {asked}. Height channels in the file: {', '.join(str(p['title']) for p in heights)}. Choose one with --channel.")
    p = named[0]
    if not all(isinstance(p[k], (int, float)) and 0 < p[k] < float("inf") for k in ("dx_nm", "dy_nm")):
        units = " and ".join(str(u) or "none" for u in p.get("axis_units", ("", ""))[:2])
        raise Skip(f"Channel {p['title']} has no pixel size in a length unit (axis units: {units}).")
    return p["data"], str(p["title"]), float(p["dx_nm"]), float(p["dy_nm"]), 1, p.get("binned", 1)


def measure(a, dx, dy, dz, settings):
    """Result of the level analysis for one height plane. A scan whose levels are not resolved raises the HTTPException of the analysis."""
    p = dict(dx=dx, dy=dy, dz=dz, height_confirmed=True, mode=settings["mode"], unit_nm=settings["unit_nm"])
    p["rows"] = settings["rows"]
    if settings["mode"] == "flakes":
        p.update(offset_nm=settings["offset_nm"], substrate=settings["substrate"])
    return terraces.run(a, a, dict(vendor="afm_series"), p)


def columns(mode, r):
    """The statistics of one result as columns of scans.csv."""
    out = dict(quantity=r["name"], value=r["value"], unit=r["unit"])
    for s in r["stats"]:
        if mode == "flakes" and re.fullmatch(r"\d+ layer plateau", s["name"]):
            continue  # every plateau is listed in plateau_heights_nm and in levels.csv
        out[column(mode, s["name"], s.get("unit", ""))] = s["value"]
    if mode == "terraces":
        out["step_nm"] = r["value"]
        aligned = out["lines_aligned"] if "lines_aligned" in out else "Scan lines were aligned" in r["method"]
        out["lines_aligned"] = "yes" if aligned else "no"
        out.setdefault("steps_per_level", 1)  # 2 when a doubled level spacing was read as two steps; the caution column says so too
    else:
        above = [q for q in r["records"] if q["level"] == "flake"]
        thickest = max(above, key=lambda q: q["area_pct"])
        out.update(
            flake_height_nm=r["value"],
            flake_layers=thickest["layers"],
            plateau_heights_nm="; ".join(f"{q['plateau_nm']:.4f}" for q in above),
            plateau_layers="; ".join(str(q["layers"]) for q in above),
            lines_aligned="yes" if "Scan lines were aligned" in r["method"] else "no",
        )
    out.update(caution=cautions(r["method"]), method=r["method"])
    return out


class Table:
    """A CSV file that grows by one row at a time and by a column when a row brings a new one. `key` names the column that identifies a scan."""

    def __init__(self, path, keys, key="file"):
        self.path, self.keys, self.key, self.rows = path, list(keys), key, []
        if path.exists() and path.stat().st_size:
            with path.open(newline="", encoding="utf8") as f:
                reader = csv.DictReader(f)
                self.keys += [k for k in reader.fieldnames or [] if k not in self.keys]
                self.rows = [{k: plain(v) for k, v in row.items() if k is not None and v != ""} for row in reader]

    def write(self, rows=None):
        """Replace the file in one step, so a stop never leaves half a table."""
        self.rows = self.rows if rows is None else rows
        part = self.path.with_name(self.path.name + ".part")
        with part.open("w", newline="", encoding="utf8") as f:
            w = csv.DictWriter(f, self.keys)
            w.writeheader()
            w.writerows({k: safe(v) for k, v in row.items()} for row in self.rows)
        os.replace(part, self.path)

    def add(self, rows):
        fresh = [k for row in rows for k in row if k not in self.keys]
        self.rows += rows
        if fresh or not self.path.exists():
            self.keys += list(dict.fromkeys(fresh))
            return self.write()
        with self.path.open("a", newline="", encoding="utf8") as f:
            csv.DictWriter(f, self.keys).writerows({k: safe(v) for k, v in row.items()} for row in rows)

    def drop(self, name):
        if any(row.get(self.key) == name for row in self.rows):
            self.write([row for row in self.rows if row.get(self.key) != name])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path, help="Directory with the scans: .gwy, .spm, .000 to .999, .ibw, .sxm, and .tif with --dx and --dz")
    ap.add_argument("output", type=Path, help="New directory. An existing one is only reused with --resume")
    ap.add_argument("--mode", choices=["terraces", "flakes"], required=True, help="terraces: step height, terrace width and miscut. flakes: plateau heights and layer counts")
    ap.add_argument(
        "--unit",
        type=float,
        required=True,
        metavar="NM",
        help="Expected step height (terraces) or layer spacing (flakes) in nm, for example 0.3905 for SrTiO3 or 0.335 for graphene. "
        "Giving it confirms that the files hold numerical heights, not colour renderings",
    )
    ap.add_argument(
        "--rows",
        choices=["auto", "median", "none"],
        help="Scan-line alignment. terraces: auto (default) tries aligned lines only when the line baseline wanders by more than 5 %% of the expected step, and keeps them only when the levels then bunch better. "
        "flakes: auto (default) measures with the lines as recorded and with aligned lines, and reports the one that the heights within single scan lines confirm",
    )
    ap.add_argument("--offset", type=float, metavar="NM", help="flakes: height of the first layer above its crystal spacing in nm (adsorbates, tip-sample interaction). Default 0")
    ap.add_argument(
        "--substrate",
        choices=["auto", "lowest", "largest"],
        help="flakes: which height level is the substrate. auto (default): the lowest plateau that covers at least 10 %% of the field, else the largest plateau",
    )
    ap.add_argument(
        "--channel",
        default="auto",
        help="Part of the channel name, upper or lower case: the first height channel that contains it is measured, and '' takes the first height channel. "
        "Default: auto, the first channel named height, else ZSensor, else topography. The channel that was measured is written to scans.csv",
    )
    ap.add_argument("--recursive", action="store_true", help="Include the scans in subdirectories")
    ap.add_argument("--resume", action="store_true", help="Continue a stopped run in the same output directory")
    ap.add_argument("--dx", type=float, metavar="NM", help="TIFF only: nm per pixel along X. Native files use their own scale")
    ap.add_argument("--dy", type=float, metavar="NM", help="TIFF only: nm per pixel along Y. Default: the same as --dx")
    ap.add_argument("--dz", type=float, metavar="NM", help="TIFF only: nm per unit of the stored values (1 for heights stored in nm)")
    args = ap.parse_args(argv)
    if not 1e-4 <= args.unit <= 1e4:
        ap.error("--unit is a height in nanometres between 0.0001 and 10000.")
    if args.mode == "terraces" and (args.offset is not None or args.substrate):
        ap.error("--offset and --substrate belong to --mode flakes.")
    if args.offset is not None and not -100 <= args.offset <= 100:
        ap.error("--offset is a height in nanometres between -100 and 100.")
    for k in ("dx", "dy", "dz"):
        if getattr(args, k) is not None and not 1e-12 <= getattr(args, k) <= 1e9:
            ap.error(f"--{k} must be a positive number of nanometres.")
    if (args.dy and not args.dx) or bool(args.dx) != bool(args.dz):
        ap.error("A TIFF needs both --dx and --dz; --dy is optional.")
    if not args.folder.is_dir():
        ap.error(f"{args.folder} is not a directory.")
    out = args.output
    found = args.folder.rglob("*") if args.recursive else args.folder.iterdir()
    inside = out.resolve()
    paths = sorted(f for f in found if f.is_file() and not f.name.startswith(".") and inside not in f.resolve().parents and (f.suffix.lower() in TIFF + (".gwy",) or native_spm.matches(f.name)))
    if not paths:
        ap.error("No Gwyddion, Nanoscope, Igor or TIFF files in this directory.")
    settings = dict(mode=args.mode, unit_nm=args.unit, channel=args.channel, tiff_dx_nm=args.dx, tiff_dy_nm=args.dy or args.dx, tiff_dz_nm=args.dz)
    settings["rows"] = args.rows or "auto"
    if args.mode == "flakes":
        settings.update(offset_nm=args.offset or 0.0, substrate=args.substrate or "auto")
    record = dict(tool="afm_series", software=software(), settings=settings, heights=CONFIRMED, started=now(), finished=None, resumed=[], files={}, counts={})
    if out.exists():
        if not args.resume:
            ap.error("The output directory exists. Choose a new one or continue it with --resume.")
        if not (out / "run.json").exists():
            ap.error("The output directory holds no run.json, so it is not a run of this tool. Choose a new one.")
        old = json.loads((out / "run.json").read_text(encoding="utf8"))
        if old.get("software") != record["software"]:
            ap.error(f"This output directory was made with {old.get('software')}, this is {record['software']}. Start a new one.")
        changed = sorted(k for k in set(settings) | set(old.get("settings", {})) if old.get("settings", {}).get(k) != json.loads(json.dumps(settings)).get(k))
        if changed:
            ap.error(f"This output directory was made with different settings ({', '.join(changed)}). Start a new one.")
        record.update(started=old.get("started"), resumed=old.get("resumed", []) + [record["started"]], files=old.get("files", {}))
    else:
        out.mkdir(parents=True)
    (out / "run.json").write_text(json.dumps(record, indent=2), encoding="utf8")
    scans = Table(out / "scans.csv", BASE + MAIN[args.mode] + TAIL)
    levels = Table(out / "levels.csv", ["file", "channel"])
    earlier = {row["file"]: row for row in scans.rows}
    kept = 0
    for i, path in enumerate(paths, 1):
        name = path.relative_to(args.folder).as_posix()
        info = dict(file=name, mode=args.mode)
        try:
            if path.stat().st_size > 300_000_000:
                raise ValueError("File exceeds 300 MB")
            b = path.read_bytes()
            info["sha256"] = record["files"][name] = hashlib.sha256(b).hexdigest()
            before = earlier.get(name, {})
            if before.get("sha256") == info["sha256"] and before.get("status") in ("measured", "refused"):
                kept += 1
                print(i, len(paths), name, "kept:", before["status"], before.get("value", ""), flush=True)
                continue
            # A row left by a stopped or failed attempt goes before the scan is done again, the scan row last: it marks the scan as complete.
            scans.drop(name)
            levels.drop(name)
            a, title, dx, dy, dz, binned = height(path, b, args)
            del b
            info.update(channel=title, width_px=a.shape[1], height_px=a.shape[0], pixel_x_nm=dx, pixel_y_nm=dy, scan_x_nm=dx * a.shape[1], scan_y_nm=dy * a.shape[0], binned=binned)
            r = measure(a, dx, dy, dz, settings)
            info.update(columns(args.mode, r), status="measured", image=re.sub(r"[\\/]+", "__", name) + ".png")
            (out / info["image"]).write_bytes(base64.b64decode(r["illustration"].split(",")[1]))
            levels.add([dict(file=name, channel=title, **row) for row in r["records"]])
        except Skip as e:
            info.update(status="skipped", message=str(e))
        except HTTPException as e:
            info.update(status="refused", message=str(e.detail))
        except Exception as e:  # noqa: BLE001
            info.update(status="failed", message=f"{type(e).__name__}: {e}"[:500])
        scans.add([info])
        print(i, len(paths), name, info["status"], info.get("value", info.get("message", "")), flush=True)
    # Both tables in the order of the folder, so a resumed run and a single run give the same files.
    order = {p.relative_to(args.folder).as_posix(): i for i, p in enumerate(paths)}
    rank = lambda row: order.get(row.get("file"), len(order))  # noqa: E731
    scans.write(sorted(scans.rows, key=rank))
    levels.write(sorted(levels.rows, key=rank))
    counts = {s: sum(row.get("status") == s for row in scans.rows) for s in STATES}
    values = [float(row["value"]) for row in scans.rows if row.get("status") == "measured"]
    what = "step height" if args.mode == "terraces" else "dominant flake height"
    record.update(finished=now(), counts=counts, median=dict(quantity=what, value=statistics.median(values), unit="nm", scans=len(values)) if values else None)
    (out / "run.json").write_text(json.dumps(record, indent=2), encoding="utf8")
    print()
    for s in STATES:
        print(f"{s:9s}{counts[s]:5d}")
    if kept:
        print(f"{kept} scan{'s' * (kept != 1)} kept from the earlier run (unchanged files).")
    print(f"Median {what}: {statistics.median(values):.4f} nm over {len(values)} scan{'s' * (len(values) != 1)}." if values else f"No {what} was measured.")
    print(f"Tables: {out / 'scans.csv'} and {out / 'levels.csv'}")
    if counts["failed"] == len(scans.rows):
        print("Every file failed. Read the message column of scans.csv.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
