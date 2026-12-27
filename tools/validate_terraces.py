"""What the step-terrace measurement tolerates, on generated AFM scans with a known step height.

  python tools/validate_terraces.py --out validation/terraces.json          (about 150 runs, some minutes)
  python tools/validate_terraces.py --quick                                 (one seed per case)
  python tools/validate_terraces.py --large                                 (adds a 4096 x 4096 pixel frame, needs 2 GB)

Every case is a vicinal staircase on a tilted plane with one disturbance added: pixel noise, scanner bow, scan-line
offsets, drift, broadened step edges, narrow terraces, a background the method cannot describe. A case passes when
every reported step height is within --tolerance of the true one, or when the scan is refused. A refusal is the
intended answer for a scan whose levels are not resolved; a step height that is off by more than the tolerance is a
failure and gives exit code 1.

Generated scans show that the arithmetic and the refusal rules work. They say nothing about real tips, feedback
overshoot at step edges, creep, step bunching or mixed terminations: see VALIDATION.md.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from plugins import terraces  # noqa: E402

STEP = 0.3905  # nm, one SrTiO3 unit cell


def scan(n=512, px=4.0, noise=0.03, seed=1, width=120.0, step=STEP, angle=0.3, bow=0.0, lines=0.0, walk=0.0, blur=0.0, linefit=False, cubic=0.0, double=False, streaks=0.0, quantum=0.0):
    """Heights in nm: steps of `step` every `width` nm across a plane tilted by 0.004 and -0.002 nm per nm, plus one disturbance."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:n, :n] * px
    z = step * (2 if double else 1) * np.floor((x * np.cos(angle) + y * np.sin(angle)) / width)
    if blur:  # step edges broadened by the tip, sigma in pixels
        z = cv2.GaussianBlur(z, (0, 0), blur)
    z = z + 0.004 * x - 0.002 * y + rng.normal(0, noise, (n, n))
    if bow:  # scanner bow along the fast axis, nm at the edge
        z += bow * ((x - x.mean()) / x.max()) ** 2
    if lines:  # independent offset per scan line, nm rms
        z += rng.normal(0, lines, (n, 1))
    if walk:  # slow drift from line to line, nm per line
        z += np.cumsum(rng.normal(0, walk, (n, 1)), axis=0)
    if cubic:  # third-order background, nm at the edge
        z += cubic * ((x - x.mean()) / x.max() * 2) ** 3
    if linefit:  # mean and slope removed from every line, as instrument software does on export
        t = np.arange(n) - (n - 1) / 2
        z = z - z.mean(1, keepdims=True) - (z @ t / (t @ t))[:, None] * t[None, :]
    if streaks:  # this share of the scan lines carries 0.15 nm of extra noise, as after a tip change
        rough = rng.choice(n, int(streaks * n), replace=False)
        z[rough] += rng.normal(0, 0.15, (len(rough), n))
    if quantum:  # heights stored in steps of this size, nm
        z = np.round(z / quantum) * quantum
    return z.astype("f")


THREE, EIGHT = (1, 2, 3), tuple(range(1, 9))
CASES = [
    # label, generator settings, analysis settings, seeds, expected outcome ("value", "refused" or "either")
    ("Pixel noise 0.01 nm rms (3 % of a step)", dict(noise=0.01), {}, THREE, "value"),
    ("Pixel noise 0.03 nm (8 %)", dict(noise=0.03), {}, THREE, "value"),
    ("Pixel noise 0.06 nm (15 %)", dict(noise=0.06), {}, THREE, "value"),
    ("Pixel noise 0.10 nm (26 %)", dict(noise=0.10), {}, THREE, "value"),
    ("Pixel noise 0.15 nm (38 %)", dict(noise=0.15), {}, EIGHT, "value"),
    ("Pixel noise 0.17 nm (44 %)", dict(noise=0.17), {}, EIGHT, "value"),
    ("Pixel noise 0.19 nm (49 %)", dict(noise=0.19), {}, EIGHT, "either"),
    ("Pixel noise 0.21 nm (54 %)", dict(noise=0.21), {}, EIGHT, "either"),
    ("Pixel noise 0.23 nm (59 %)", dict(noise=0.23), {}, EIGHT, "refused"),
    ("Pixel noise 0.25 nm (64 %)", dict(noise=0.25), {}, EIGHT, "refused"),
    ("Pixel noise 0.30 nm (77 %)", dict(noise=0.30), {}, THREE, "refused"),
    ("Scanner bow 0.3 nm", dict(noise=0.05, bow=0.3), {}, THREE, "value"),
    ("Scanner bow 1.0 nm", dict(noise=0.05, bow=1.0), {}, THREE, "value"),
    ("Scan-line offsets 0.03 nm rms", dict(lines=0.03), {}, THREE, "value"),
    ("Scan-line offsets 0.1 nm", dict(lines=0.1), {}, THREE, "value"),
    ("Scan-line offsets 0.3 nm", dict(lines=0.3), {}, THREE, "value"),
    ("Scan-line offsets 1.0 nm", dict(lines=1.0), {}, THREE, "value"),
    ("Scan-line offsets 0.3 nm with pixel noise 0.08 nm", dict(noise=0.08, lines=0.3), {}, THREE, "value"),
    ("Scan-line offsets 0.1 nm, alignment switched off", dict(lines=0.1), dict(rows="none"), THREE, "refused"),
    ("No line offsets, alignment forced, pixel noise 0.08 nm", dict(noise=0.08), dict(rows="median"), THREE, "value"),
    ("Drift between lines, 0.02 nm per line", dict(walk=0.02), {}, THREE, "value"),
    ("Step edges broadened over 1 pixel", dict(blur=1.0), {}, THREE, "value"),
    ("Step edges broadened over 2 pixels", dict(blur=2.0), {}, THREE, "value"),
    ("Edges broadened over 2 pixels on terraces 10 pixels wide", dict(blur=2.0, width=40.0), {}, THREE, "refused"),
    ("Lines levelled one by one (mean and slope)", dict(linefit=True), {}, THREE, "value"),
    ("Lines levelled one by one, with line offsets 0.1 nm", dict(linefit=True, lines=0.1), {}, THREE, "value"),
    ("Terraces 5 pixels wide (124 levels)", dict(noise=0.05, width=20.0), {}, THREE, "value"),
    ("Terraces 3 pixels wide", dict(noise=0.05, width=12.0), {}, THREE, "refused"),
    ("Three levels in the field", dict(noise=0.05, width=800.0), {}, THREE, "value"),
    ("Half-unit-cell steps, 0.3905 nm entered", dict(step=STEP / 2), {}, THREE, "value"),
    ("256 x 256 pixels, pixel noise 0.10 nm", dict(n=256, noise=0.10), {}, THREE, "value"),
    ("Step edges 4 degrees from the scan lines", dict(noise=0.06, angle=1.5), {}, THREE, "value"),
    ("Third-order background, 0.5 nm", dict(cubic=0.5), {}, THREE, "refused"),
    ("Step edges along the scan lines, line offsets 0.1 nm", dict(lines=0.1, angle=np.pi / 2), {}, THREE, "refused"),
    # Cases added after the first run on public scans, one for each fault found there.
    ("Double steps (levels 0.781 nm apart), 0.3905 nm entered: read as two steps, with a caution", dict(double=True), {}, THREE, "value"),
    ("Streaks: 8 % of the scan lines with 0.15 nm of extra noise", dict(streaks=0.08), {}, THREE, "value"),
    ("Heights stored in steps of 0.05 nm, line offsets 0.1 nm", dict(lines=0.1, quantum=0.05), {}, THREE, "either"),
    ("Step edges 4 degrees from the scan lines, line offsets 0.1 nm", dict(noise=0.06, angle=1.5, lines=0.1), {}, THREE, "value"),
    ("One step across a corner of a field with 1.0 nm of bow (two levels)", dict(noise=0.05, width=2000.0, bow=1.0), {}, THREE, "either"),
]
LARGE = [("4096 x 4096 pixels, line offsets 0.1 nm", dict(n=4096, px=1.0, noise=0.05, lines=0.1), {}, (1,), "value")]


def measure(settings, analysis, seed):
    z = scan(seed=seed, **settings)
    px = settings.get("px", 4.0)
    started = time.time()
    try:
        r = terraces.run(z, None, dict(vendor="generated"), dict(dx=px, dy=px, dz=1, height_confirmed=True, mode="terraces", unit_nm=STEP, **analysis))
    except Exception as e:  # a refusal is an HTTPException with the reason in `detail`
        if not hasattr(e, "detail"):
            raise
        return dict(seed=seed, refused=str(e.detail), seconds=round(time.time() - started, 2))
    stats = {s["name"]: s["value"] for s in r["stats"]}
    return dict(
        seed=seed,
        step_nm=r["value"],
        uncertainty_pm=stats.get("Step height uncertainty within this scan"),
        standard_error_pm=stats.get("Step height standard error (pixel noise only)"),
        steps_per_level=int(stats.get("Steps between neighbouring levels", 1)),
        streak_lines=stats.get("Scan lines left out as streaks"),
        lines_aligned="Scan lines were aligned" in r["method"],
        caution="Caution:" in r["method"],
        bunching=stats.get("Height bunching (0 to 1)"),
        levels=stats.get("Levels in field"),
        seconds=round(time.time() - started, 2),
    )


def span(low, high, form, unit):
    low, high = form.format(low), form.format(high)
    return f"{low} {unit}" if low == high else f"{low} to {high} {unit}"


def describe(runs):
    """One table cell for the runs of a case: the range of reported step heights and of their errors, and the refusals."""
    values = [r for r in runs if "step_nm" in r]
    if not values:
        return "Refused"
    steps, errors = [r["step_nm"] for r in values], [r["error_pct"] for r in values]
    text = f"{span(min(steps), max(steps), '{:.4f}', 'nm')} (error {span(min(errors), max(errors), '{:+.2f}', '%')})"
    return text if len(values) == len(runs) else f"{len(values)} of {len(runs)} reported: {text}; {len(runs) - len(values)} refused"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", help="write every run to this JSON file")
    ap.add_argument("--quick", action="store_true", help="one seed per case")
    ap.add_argument("--large", action="store_true", help="add a 4096 x 4096 pixel frame")
    ap.add_argument("--tolerance", type=float, default=1.0, help="largest accepted error of a reported step height, percent (default 1)")
    ap.add_argument("--only", help="run only the cases whose name contains this text")
    a = ap.parse_args()
    table, failures = [], []
    print("| Disturbance | Runs | Reported step |\n|---|---|---|", flush=True)
    for label, settings, analysis, seeds, expected in CASES + (LARGE if a.large else []):
        if a.only and a.only.lower() not in label.lower():
            continue
        true = settings.get("step", STEP)
        runs = [measure(settings, analysis, seed) for seed in (seeds[:1] if a.quick else seeds)]
        for r in runs:
            if "step_nm" in r:
                r["error_pct"] = round(100 * (r["step_nm"] / true - 1), 3)
        values = [r for r in runs if "step_nm" in r]
        wrong = [r for r in values if abs(r["error_pct"]) > a.tolerance]
        unexpected = (expected == "value" and len(values) < len(runs)) or (expected == "refused" and values)
        if wrong:
            failures.append(f"{label}: step height off by {max(abs(r['error_pct']) for r in wrong):.2f} %")
        if unexpected:
            failures.append(f"{label}: expected {expected}, got {len(values)} reported and {len(runs) - len(values)} refused")
        text = describe(runs)
        table.append(dict(case=label, true_step_nm=true, expected=expected, result=text, runs=runs))
        print(f"| {label} | {len(runs)} | {text} |", flush=True)
    reported = [r for row in table for r in row["runs"] if "step_nm" in r]
    worst = max((abs(r["error_pct"]) for r in reported), default=0.0)
    total = sum(len(row["runs"]) for row in table)
    # How honest the stated uncertainty is: the share of reported values whose error lies within it, and within twice it.
    stated = [(abs(r["step_nm"] - row["true_step_nm"]) * 1000, r["uncertainty_pm"]) for row in table for r in row["runs"] if r.get("uncertainty_pm")]
    once, twice = sum(e <= u for e, u in stated), sum(e <= 2 * u for e, u in stated)
    summary = dict(
        runs=total,
        reported=len(reported),
        refused=total - len(reported),
        worst_error_pct=worst,
        tolerance_pct=a.tolerance,
        error_within_stated_uncertainty=once,
        error_within_twice_stated_uncertainty=twice,
        failures=failures,
    )
    print(f"\n{total} runs: {len(reported)} step heights reported, {total - len(reported)} refused, largest error {worst:.2f} %.")
    print(f"Error within the stated uncertainty in {once} of {len(stated)} reported values, within twice the stated uncertainty in {twice}.")
    for f in failures:
        print("FAIL", f)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(dict(tool="tools/validate_terraces.py", step_nm=STEP, summary=summary, cases=table), indent=1) + "\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
