"""Classical ImageJ particle analysis against the Nanoveris detectors: same fields, same polarity, same scorer.

  python tools/benchmark_imagej.py --data ~/nanoveris-public --imagej ij.jar --java jre/bin/java --out validation/imagej.json

ImageJ 1.x runs without its window (java -jar ij.jar -batch tools/imagej_particles.ijm "...") and writes one 16-bit
"Count Masks" label image per field. Those labels go through score() and pool() of tools/validate_public.py, exactly
as the labels of the Nanoveris detectors do: an object counts as found when its intersection over union with one
predicted object exceeds 0.5, and objects under 40 pixels are dropped on both sides before matching.

Pipelines, each with one fixed parameter set for a whole data set and no plugins:
  A  8-bit, Threshold (Otsu), Convert to Mask, Fill Holes, Watershed, Analyze Particles.
  B  A with Subtract Background (rolling ball) before the threshold.
  C  B with Gaussian Blur (sigma 2 px) first.
Each runs twice: with the polarity the Nanoveris detectors are given (headline), and with ImageJ deciding the polarity
itself as the minority side of an Otsu cut (suffix -auto).

--sensitivity also scores 20 parameter combinations per data set (four threshold methods, with and without rolling
ball and watershed; the ImageJ default radius of 50 px; blur). They are compared with hindsight on the scored fields,
so the best of them is an optimistic bound for a fixed ImageJ recipe, not a result to quote as the comparison.

--size-filter is a separate diagnostic, written to its own file (validation/imagej_size_filter.json): only ImageJ
pipelines A, B and C (and A without Watershed) are run, and their label images are scored again after the clean-up the
Nanoveris default detector applies to its own objects (scale bars and specks) and after fixed minimum-area floors.
These filters were chosen after the unfiltered results were seen, so they are hindsight, not the comparison.

Stored files name no local folder: the data folder is written as <data>, the temporary folder as <tmp>, and paths
inside the repository are relative to it.

Not tested: trained ImageJ plugins (Trainable Weka Segmentation, StarDist, Cellpose) and Fiji-only commands such as
Auto Local Threshold. They may do better than anything here.
"""

import argparse
import atexit
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import validate_public as vp  # noqa: E402  loading, polarity, matching and pooling are the project's own
from validate_public import colloids  # noqa: E402

MACRO = ROOT / "tools" / "imagej_particles.ijm"
MINIMUM = 40  # pixels: the cutoff of score() in validate_public.py and the default min_area_px of the detector
NANOVERIS = {"otsu+split": "Nanoveris default (Otsu + split)", "real-v2+split": "Nanoveris Forest v2 + split", "otsu-2.0": "Nanoveris Threshold 2.0 (earlier baseline)"}

# Rolling-ball radius. The ImageJ user guide: "it should be at least as large as the radius of the largest object in
# the image that is not part of the background". The largest annotated object in the scored fields has an equivalent
# radius of 349 px (gold) and 259 px (EMPS); both are rounded up to the next 25 px. The ImageJ default of 50 px is
# smaller than 98 % of the gold particles and is scored under --sensitivity.
ROLLING = dict(gold=350, emps=275)
SIGMA = 2  # px, pipeline C: removes pixel noise that roughens the mask and makes the binary watershed over-split

PUBLISHED_RUN = dict(
    note="Downloads used for the run published in validation/imagej.json. Other versions can be passed with --java and --imagej.",
    java="Eclipse Temurin JRE 21.0.13.1+2 (Linux x64)",
    java_url="https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jre_x64_linux_hotspot_21.0.13.1_2.tar.gz",
    java_sha256="18f44fab9065217f3ba61d0eef8a7b5f3c3713aa7293001b0d4ac10ede3850f0",
    imagej="ImageJ 1.54p (Maven artifact net.imagej:ij:1.54p)",
    imagej_url="https://repo1.maven.org/maven2/net/imagej/ij/1.54p/ij-1.54p.jar",
    imagej_sha256="2e1a09961dfb41cee66ddc821b2577a41a072566ce45a49bae69267099741e20",
)

DOCUMENTATION = {
    "Image > Adjust > Threshold (user guide 28.2.4)": "https://imagej.net/ij/docs/guide/146-28.html#sub:Threshold...[T]",
    "Process > Binary: Convert to Mask, Fill Holes, Watershed (user guide 29.8)": "https://imagej.net/ij/docs/guide/146-29.html#sub:Binary",
    "Process > Filters > Gaussian Blur (user guide 29.11.2)": "https://imagej.net/ij/docs/guide/146-29.html#sub:Gaussian-Blur...",
    "Process > Batch (user guide 29.12)": "https://imagej.net/ij/docs/guide/146-29.html",
    "Process > Subtract Background (user guide 29.14)": "https://imagej.net/ij/docs/guide/146-29.html#sub:Subtract-Background...",
    "Analyze > Analyze Particles (user guide 30.2)": "https://imagej.net/ij/docs/guide/146-30.html#sub:Analyze-Particles...",
    "Analyze > Set Scale (user guide 30.8)": "https://imagej.net/ij/docs/guide/146-30.html#sub:Set-Scale...",
    "Plugins > Macros > Record (user guide 31.1.4)": "https://imagej.net/ij/docs/guide/146-31.html",
    "Particle Analysis tutorial (threshold, watershed, Analyze Particles)": "https://imagej.net/imaging/particle-analysis",
    "Process menu reference": "https://imagej.net/ij/docs/menus/process.html",
    "Analyze menu reference": "https://imagej.net/ij/docs/menus/analyze.html",
}

HANDS_ON = dict(
    pipeline="B, one field, done by hand in the ImageJ window after File > Open",
    menu_commands=[
        "Analyze > Set Scale... (dialog: distance in pixels, known distance, unit; 'Global' keeps it for the session)",
        "Process > Subtract Background... (dialog: rolling ball radius, 'Light background')",
        "Image > Adjust > Threshold... (dialog: method, 'Dark background')",
        "Apply in the Threshold window, or Process > Binary > Convert to Mask",
        "Process > Binary > Fill Holes",
        "Process > Binary > Watershed",
        "Analyze > Analyze Particles... (dialog: size, options)",
        "File > Save As in the Results window (file dialog)",
    ],
    count=8,
    with_dialog=5,
    also="Image > Type > 8-bit first when the file is RGB, as every EMPS panel and 5 of the 24 gold fields are; Analyze > Set Measurements once per session.",
    automation="Plugins > Macros > Record writes these commands as a macro, and Process > Batch > Macro or a -batch call runs it over a folder, "
    "so the repetition disappears after the first field. tools/imagej_particles.ijm is such a macro.",
    caveat="This is a count of menu commands taken from the ImageJ user guide. Nobody was timed; no claim about human time is made.",
)

PROBE = """setBatchMode(true);
setOption("BlackBackground", true);
newImage("probe", "8-bit white", 96, 96, 1);
makeOval(20, 20, 30, 30);
run("Set...", "value=0");
run("Select None");
run("Gaussian Blur...", "sigma=1");
run("Subtract Background...", "rolling=40 light");
setAutoThreshold("Otsu");
run("Convert to Mask");
run("Fill Holes");
run("Watershed");
run("Analyze Particles...", "size=40-Infinity pixel show=[Count Masks] clear");
getStatistics(area, mean, least, most);
File.saveString(getVersion() + "\\t" + most, getArgument());
"""


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def text(args, **kw):
    p = subprocess.run(args, capture_output=True, text=True, **kw)
    return (p.stdout + p.stderr).strip() if p.returncode == 0 else None


class ImageJ:
    """ImageJ 1.x without its window. It is first tried with -Djava.awt.headless=true; releases whose menu commands
    need AWT in that mode (1.54p does) run on the existing display, or on an Xvfb virtual display started here."""

    def __init__(self, java, jar, work):
        if not java.is_file() or not os.access(java, os.X_OK):
            sys.exit(f"Java was not found at {java}. Pass --java with the path of a java binary, for example jre/bin/java of an Eclipse Temurin JRE (https://adoptium.net).")
        self.java_version = text([str(java), "-version"])
        if not self.java_version:
            sys.exit(f"{java} did not answer 'java -version'. Pass --java with the path of a working java binary.")
        if not jar.is_file():
            sys.exit(f"ImageJ was not found at {jar}. Pass --imagej with the path of ij.jar (ImageJ 1.x, https://imagej.net/ij/download.html or {PUBLISHED_RUN['imagej_url']}).")
        self.java, self.jar, self.env, self.flags, self.mode, self.calls = str(java), str(jar), dict(os.environ), [], None, []
        probe, answer = work / "probe.ijm", work / "probe.txt"
        probe.write_text(PROBE)
        tried = []
        for mode in ("headless", "display"):
            if mode == "headless":
                self.flags = ["-Djava.awt.headless=true"]
            else:
                self.flags = []
                if not self.env.get("DISPLAY"):
                    self.env["DISPLAY"] = self.xvfb(tried)
            answer.unlink(missing_ok=True)
            seconds, p = self.run(probe, str(answer), record=False)
            if answer.exists() and answer.read_text().split("\t")[1:] == ["1"]:  # the one disc of the probe image was found
                self.version, self.mode, self.start_seconds = answer.read_text().split("\t")[0], mode, seconds
                break
            tried.append(f"{mode}: {((p.stdout + p.stderr).strip().splitlines() or ['no output'])[0]}")
        else:
            sys.exit(f"{jar} did not run the particle-analysis commands in batch mode. Is it ImageJ 1.x (ij.jar)?\n" + "\n".join(tried))
        self.headless_note = "java -Djava.awt.headless=true -jar ij.jar -batch failed with " + tried[0].split(": ", 1)[1] if tried else "ImageJ ran with -Djava.awt.headless=true"

    def xvfb(self, tried):
        if not shutil.which("Xvfb"):
            sys.exit(
                "This ImageJ release cannot run its menu commands with -Djava.awt.headless=true, there is no display (DISPLAY is not set) and Xvfb is not installed.\n"
                "Run the benchmark from a desktop session or install Xvfb (a virtual display).\n" + "\n".join(tried)
            )
        r, w = os.pipe()
        server = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1280x1024x24", "-nolisten", "tcp"], pass_fds=[w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(w)
        atexit.register(server.terminate)
        number = os.read(r, 16).decode().strip()
        os.close(r)
        if not number:
            sys.exit("Xvfb did not start, so ImageJ has no display to run on.")
        self.xvfb_version = "Xvfb virtual display :" + number
        return ":" + number

    def run(self, macro, argument, record=True):
        cmd = [self.java, *self.flags, "-jar", self.jar, "-batch", str(macro), argument]
        start = time.time()
        p = subprocess.run(cmd, capture_output=True, text=True, env=self.env)
        if record:
            self.calls.append(" ".join(f'"{c}"' if " " in c else c for c in cmd))
        return time.time() - start, p


def source(dataset, root, name):
    return root / "val" / name if dataset == "gold" else root / "images" / (name + ".png")


def same_pixels(path, image):
    """True when ImageJ's own 8-bit conversion of the file gives the array the detectors receive: 8-bit grey, or RGB with equal channels."""
    raw = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if raw is None or raw.dtype != np.uint8 or raw.shape[:2] != image.shape:
        return False
    if raw.ndim == 2:
        return np.array_equal(raw, image)
    return raw.shape[2] == 3 and all(np.array_equal(raw[..., c], image) for c in range(3))


def particles(ij, work, fields, params, mode, variants=None):
    """Run one pipeline over a data set in one JVM and score its count masks. Returns pooled metrics, per-field rows and timing.

    With variants (a function giving named filtered copies of a label image), the pooled metrics of each are returned in place of the rows."""
    out = work / "labels"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    listing, log = work / "fields.tsv", work / "times.tsv"
    listing.write_text("".join(f"{f['path']}\t{f['polarity'] if mode == 'given' else 'auto'}\t{out / (str(n) + '.tif')}\n" for n, f in enumerate(fields)))
    log.unlink(missing_ok=True)
    argument = f"list={listing} log={log} " + " ".join(f"{k}={v}" for k, v in params.items()) + f" min={MINIMUM}"
    wall, p = ij.run(MACRO, argument)
    lines = [line.split("\t") for line in log.read_text().splitlines()] if log.exists() else []
    if len(lines) != len(fields):
        sys.exit(f"ImageJ processed {len(lines)} of {len(fields)} fields with {argument}\n{(p.stdout + p.stderr)[-2000:]}")
    rows, extra = [], {}
    for n, (f, line) in enumerate(zip(fields, lines)):
        pred = cv2.imread(str(out / f"{n}.tif"), cv2.IMREAD_UNCHANGED)
        if pred is None or pred.shape != f["truth"].shape:
            sys.exit(f"ImageJ did not write a count mask of the right size for {f['field']}.")
        pred = pred.astype(np.int32)
        for name, lab in variants(f, pred).items() if variants else ():
            extra.setdefault(name, []).append(vp.score(f["truth"].astype(np.int32), lab.copy(), MINIMUM))
        rows.append(dict(field=f["field"], polarity=line[1], threshold=float(line[2]), **vp.score(f["truth"].astype(np.int32), pred, MINIMUM)))
    shutil.rmtree(out, ignore_errors=True)
    opened, processed, saved = (sum(float(line[k]) for line in lines) / 1000 / len(lines) for k in (4, 5, 6))
    return dict(
        vp.pool(rows),
        fields_without_detections=sum(r["d50_pred"] is None for r in rows),
        polarity_differs_from_given=sum(r["polarity"] != f["polarity"] for r, f in zip(rows, fields)),
        seconds_per_field=processed,
        seconds_per_field_with_file_io=opened + processed + saved,
        seconds_per_field_with_jvm_start=wall / len(lines),
        jvm_wall_seconds=wall,
        command=ij.calls[-1],
    ), ({k: dict(vp.pool(v), fields_without_detections=sum(x["d50_pred"] is None for x in v)) for k, v in extra.items()} if variants else rows)


FLOORS = (100, 200, 500, 1000)  # px, fixed minimum areas of the --size-filter diagnostic
FILTERS = {
    "none": "The ImageJ count mask as written (Analyze Particles size=40-Infinity). These rows equal validation/imagej.json.",
    "nanoveris-cleanup": "The clean-up that colloids.instances() in backend/plugins/colloids.py applies to the label image of the Nanoveris default detector (speck=20, the application default), "
    "applied here to the ImageJ count mask: (1) objects that colloids.annotations() calls burned-in scale bars are removed: filled axis-aligned bars (area at least 90 % of the bounding box, "
    "at least 3 px wide and four times longer than wide) whose interior grey values span at most 3 % of the image range and lie within 3 % of the darkest or brightest value; "
    "(2) objects are removed whose area is under 4 % of the area-weighted median object area of that field, that is, whose diameter is under 20 % of the typical one. "
    "colloids.annotations() is imported. Step (2) is five lines inside instances() that cannot be called on their own; they are copied in cleanup() below and checked against instances() on every field (filter_check).",
    **{
        f"floor-{m}": f"Objects under {m} px are removed from the ImageJ count mask (as Analyze Particles size={m}-Infinity would have reported). The annotations keep the 40 px cutoff of the scorer."
        for m in FLOORS
    },
}
HINDSIGHT = (
    "These filters were chosen after the unfiltered ImageJ results had been seen, and the floors are compared on the scored fields themselves. "
    "This is a diagnostic of how much of the difference between the tools is size filtering; it is not the comparison, which is validation/imagej.json."
)


def cleanup(image, lab, speck=20):
    """Scale-bar and speck removal as in colloids.instances(): its lines, on a label image from elsewhere."""
    lab = lab.copy()
    if speck and lab.any():
        lab[np.isin(lab, colloids.annotations(image, lab))] = 0
        areas = np.bincount(lab.ravel())
        areas[0] = 0
        order = np.sort(areas[areas > 0])
        if not len(order):
            return lab
        mid = order[np.searchsorted(np.cumsum(order), order.sum() / 2)]
        lab[np.isin(lab, np.flatnonzero(areas < mid * (speck / 100) ** 2))] = 0
    return lab


def floor(lab, minimum):
    lab = lab.copy()
    lab[np.isin(lab, np.flatnonzero(np.bincount(lab.ravel()) < minimum))] = 0
    return lab


def filtered(f, pred):
    """Every --size-filter variant of one ImageJ label image."""
    return {"none": pred, "nanoveris-cleanup": cleanup(f["image"], pred), **{f"floor-{m}": floor(pred, m) for m in FLOORS}}


def cleanup_matches(image, pol):
    """True when cleanup() turns the unfiltered labels of the Nanoveris threshold detector into exactly the labels instances() returns with speck=20."""
    return bool(np.array_equal(cleanup(image, colloids.instances(image, None, pol, False, 0)), colloids.instances(image, None, pol, False, 20)))


def brief(rows):
    return [dict(field=r["field"], polarity=r["polarity"], truth=r["truth"], predicted=r["predicted"], matched=r["matched"]) for r in rows]


def public(report, data, work):
    """The report as JSON text that names no local folder: <tmp>, <data>, paths relative to the repository, ~ for the home folder."""
    out = json.dumps(report, indent=1)
    for path, name in ((work, "<tmp>"), (data, "<data>"), (ROOT, None), (Path.home(), "~")):
        for form in sorted({str(path.resolve()), str(path.absolute())}, key=len, reverse=True):
            form = json.dumps(form)[1:-1]
            out = out.replace(form + json.dumps(os.sep)[1:-1], "").replace(form, ".") if name is None else out.replace(form, name)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True, help="folder with the public data sets, as for validate_public.py")
    ap.add_argument("--imagej", type=Path, required=True, help="path of ij.jar (ImageJ 1.x)")
    ap.add_argument("--java", type=Path, required=True, help="path of the java binary")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", choices=["gold", "emps"])
    ap.add_argument("--limit", type=int, default=0, help="score only the first N fields of each data set (for a quick test; not for publication)")
    ap.add_argument("--sensitivity", action="store_true", help="also score 20 ImageJ parameter combinations per data set")
    ap.add_argument("--size-filter", action="store_true", help="diagnostic only: score ImageJ pipelines A, B, C again after the Nanoveris clean-up and after fixed size floors; no Nanoveris runs")
    ap.add_argument("--work", type=Path, help="folder for temporary files (default: a new temporary folder, removed afterwards)")
    a = ap.parse_args()
    if a.size_filter and a.sensitivity:
        ap.error("--size-filter is a separate run: use it without --sensitivity and with its own --out")
    work = a.work or Path(tempfile.mkdtemp(prefix="imagej-benchmark-"))
    work.mkdir(parents=True, exist_ok=True)
    if not a.work:
        atexit.register(shutil.rmtree, work, ignore_errors=True)
    ij = ImageJ(a.java, a.imagej, work)
    print(f"ImageJ {ij.version}, {ij.java_version.splitlines()[0]}, {ij.mode} mode", flush=True)
    began, load = time.time(), os.getloadavg()
    gold, emps = vp.fetch(a.data)
    sets = dict(gold=(gold, lambda: vp.gold_fields(gold)), emps=(emps, lambda: vp.emps_fields(emps)))
    results, per_field, sensitivity, inputs, recipes, checked = {}, {}, {}, {}, {}, {}
    detectors = {} if a.size_filter else NANOVERIS
    for dataset, (root, load_fields) in sets.items():
        if a.only and a.only != dataset:
            continue
        # Nanoveris first, timed as validate_public.py times it: the detector call only, no file reading.
        fields, rows, spent, copied, largest = [], {d: [] for d in detectors}, dict.fromkeys(detectors, 0.0), 0, 0.0
        for n, (name, image, truth) in enumerate(load_fields()):
            if a.limit and n >= a.limit:
                break
            if not truth.any():
                continue
            pol = vp.polarity(image, truth)
            for d in rows:
                start = time.time()
                pred = colloids.BENCH[d](image, pol)
                spent[d] += time.time() - start
                rows[d].append(dict(field=name, polarity=pol, **vp.score(truth.copy(), pred, MINIMUM)))
            path = source(dataset, root, name)
            if not same_pixels(path, image):
                # ImageJ would convert this file to 8 bit differently, so it gets the detector's array as a lossless PNG.
                copied += 1
                path = work / "inputs" / dataset / f"{n}.png"
                path.parent.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(path), image)
            areas = np.bincount(truth.ravel())[1:]
            largest = max(largest, float(np.sqrt(areas.max() / np.pi)))
            fields.append(dict(field=name, path=path, polarity=pol, truth=truth.astype(np.uint16 if truth.max() < 65536 else np.int32)))
            if a.size_filter:
                fields[-1].update(image=image, cleanup_matches=cleanup_matches(image, pol))
            print(dataset, n + 1, name, pol, " ".join(f"{d}={rows[d][-1]['matched']}/{rows[d][-1]['truth']}" for d in rows), flush=True)
        results[dataset] = {
            d: dict(tool="Nanoveris", label=NANOVERIS[d], **vp.pool(r), fields_without_detections=sum(x["d50_pred"] is None for x in r), seconds_per_field=spent[d] / max(len(r), 1))
            for d, r in rows.items()
        }
        per_field[dataset] = {d: brief(r) for d, r in rows.items()}
        inputs[dataset] = dict(
            fields=len(fields),
            dark_particles=sum(f["polarity"] == "dark" for f in fields),
            bright_particles=sum(f["polarity"] == "bright" for f in fields),
            read_by_imagej_from_the_original_file=len(fields) - copied,
            given_to_imagej_as_8_bit_copy=copied,
            largest_annotated_equivalent_radius_px=largest,
        )
        rolling = ROLLING[dataset]
        recipes[dataset] = {
            "imagej-A": dict(method="Otsu", sigma=0, rolling=0, fill=1, watershed=1),
            "imagej-B": dict(method="Otsu", sigma=0, rolling=rolling, fill=1, watershed=1),
            "imagej-C": dict(method="Otsu", sigma=SIGMA, rolling=rolling, fill=1, watershed=1),
        }
        if a.size_filter:
            checked[dataset] = dict(fields=len(fields), identical_to_instances=sum(f["cleanup_matches"] for f in fields))
            recipes[dataset]["imagej-A-no-watershed"] = dict(recipes[dataset]["imagej-A"], watershed=0)
            results[dataset] = {}
            for key, params in recipes[dataset].items():
                pooled, by_filter = particles(ij, work, fields, params, "given", filtered)
                keep = ("truth", "predicted", "matched", "f1", "precision", "recall", "field_d50_abs_err_pct", "fields_without_detections")
                results[dataset][key] = dict(
                    parameters=dict(params, min=MINIMUM), command=pooled["command"], jvm_wall_seconds=pooled["jvm_wall_seconds"], filters={k: {x: v[x] for x in keep} for k, v in by_filter.items()}
                )
                for k, v in results[dataset][key]["filters"].items():
                    d50 = "   n/a" if v["field_d50_abs_err_pct"] is None else f"{v['field_d50_abs_err_pct']:5.1f}%"
                    print(f"{dataset:5} {key:22} {k:18} F1 {v['f1']:.3f}  precision {v['precision']:.3f}  recall {v['recall']:.3f}  objects {v['predicted']:5}  field D50 error {d50}", flush=True)
            continue
        for key, params in recipes[dataset].items():
            for mode in ("given", "auto"):
                name = key if mode == "given" else key + "-auto"
                pooled, r = particles(ij, work, fields, params, mode)
                results[dataset][name] = dict(
                    tool="ImageJ",
                    label=f"ImageJ pipeline {key[-1]}, polarity {'as given to Nanoveris' if mode == 'given' else 'chosen by ImageJ (minority side of Otsu)'}",
                    parameters=dict(params, min=MINIMUM),
                    **pooled,
                )
                per_field[dataset][name] = brief(r)
                print(f"{dataset:5} {name:14} done in {pooled['jvm_wall_seconds']:.1f} s", flush=True)
        if a.sensitivity:
            grid = [dict(method=m, sigma=0, rolling=r, fill=1, watershed=w) for m in ("Default", "Otsu", "Li", "Triangle") for r in (0, rolling) for w in (1, 0)]
            grid += [dict(method="Otsu", sigma=s, rolling=r, fill=1, watershed=1) for s, r in ((0, 50), (SIGMA, 0), (SIGMA, 50), (SIGMA, rolling))]
            sensitivity[dataset] = []
            for params in grid:
                same = [k for k, v in recipes[dataset].items() if v == params]
                pooled = results[dataset][same[0]] if same else particles(ij, work, fields, params, "given")[0]
                sensitivity[dataset].append(
                    dict(
                        parameters=params,
                        headline_pipeline=same[0] if same else None,
                        **{k: pooled[k] for k in ("f1", "precision", "recall", "field_d50_abs_err_pct", "predicted", "matched", "seconds_per_field")},
                    )
                )
                print(f"{dataset:5} sensitivity {params['method']:8} rolling {params['rolling']:3} sigma {params['sigma']} watershed {params['watershed']}  F1 {pooled['f1']:.3f}", flush=True)
        for name, r in results[dataset].items():
            d50 = "   n/a" if r["field_d50_abs_err_pct"] is None else f"{r['field_d50_abs_err_pct']:5.1f}%"
            print(f"{dataset:5} {name:14} F1 {r['f1']:.3f}  precision {r['precision']:.3f}  recall {r['recall']:.3f}  field D50 error {d50}  {r['seconds_per_field']:.3f} s per field", flush=True)
    git = text(["git", "-C", str(ROOT), "rev-parse", "HEAD"])
    report = dict(
        about="ImageJ 1.x classical particle analysis against the Nanoveris detectors on public annotated micrographs. Same fields, same pixels, same polarity, same scorer (tools/validate_public.py), same machine, one job at a time.",
        generated=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        command="python " + " ".join(sys.argv),
        complete=not (a.limit or a.only),
        versions=dict(
            imagej=ij.version,
            imagej_jar=str(a.imagej),
            imagej_jar_sha256=sha256(a.imagej),
            java=ij.java_version,
            java_binary=str(a.java),
            imagej_mode=ij.mode,
            imagej_mode_note="'headless' is -Djava.awt.headless=true. 'display' means that this ImageJ release threw an exception in that mode (first attempt below) and ran on "
            + getattr(ij, "xvfb_version", "the existing display")
            + " instead; no window is opened in either mode.",
            headless_attempt=ij.headless_note,
            published_run=PUBLISHED_RUN,
            python=platform.python_version(),
            numpy=np.__version__,
            opencv=cv2.__version__,
            repository_commit=git,
            detector_sha256=sha256(ROOT / "backend" / "plugins" / "colloids.py"),
            scorer_sha256=sha256(ROOT / "tools" / "validate_public.py"),
        ),
        machine=dict(
            platform=platform.platform(),
            processor=text(["sh", "-c", "grep -m1 'model name' /proc/cpuinfo | cut -d: -f2"]) or platform.processor(),
            cores=os.cpu_count(),
            load_average_at_start=load,
            load_average_at_end=os.getloadavg(),
        ),
        protocol=dict(
            data="gold: 24 bright-field TEM fields of gold nanoparticles, PSDI record sgvf0-j3g53 (CC BY 4.0). emps: the published test split of EMPS, 99 literature SEM and TEM panels (MIT).",
            scoring="score() and pool() of tools/validate_public.py, imported, not re-implemented. A truth object is found when its intersection over union with one predicted object exceeds 0.5. "
            "Field D50 error is the median over fields of |predicted median diameter / annotated median diameter - 1|; fields where a tool found nothing are left out of that median (fields_without_detections).",
            minimum_area_px=f"{MINIMUM} px: Analyze Particles size={MINIMUM}-Infinity in pixel units, and the scorer drops objects under {MINIMUM} px on both sides for every tool. It is also the detector's default min_area_px.",
            edges="Particles touching the image edge are kept by both tools ('Exclude on edges' is off; the benchmark entry points of the detector do not exclude them) and the annotations include them.",
            polarity="Headline rows: every tool receives the same polarity per field (are the particles darker or brighter than their surroundings), computed from the annotation by polarity() in validate_public.py "
            "as the choice a user makes by eye; in ImageJ it is the 'Dark background' tick of Threshold and 'Light background' of Subtract Background. "
            "Rows ending in -auto: ImageJ is told nothing and takes as particles the minority side of an Otsu cut of the unprocessed field.",
            pixels="Both tools receive identical 8-bit pixels. ImageJ opens the original PNG when its own 8-bit conversion equals the array the detectors receive, otherwise a lossless 8-bit copy of that array.",
            parameters="One parameter set per data set and pipeline, written before any ImageJ result was seen. No per-image tuning.",
            rolling_ball=f"Radius {ROLLING['gold']} px (gold) and {ROLLING['emps']} px (EMPS): the user-guide rule 'at least as large as the radius of the largest object', taken from the largest annotated object of the scored fields and rounded up to 25 px. "
            "This uses knowledge of the scored fields, as a user measuring the largest particle would.",
            pipeline_c=f"Gaussian Blur sigma {SIGMA} px before pipeline B: the first remedy an ImageJ user tries when pixel noise roughens the mask and the binary watershed over-splits. "
            "Auto Local Threshold (Phansalkar, Bernsen) was not used because it ships with Fiji, not with ImageJ 1.x.",
            timing="seconds_per_field of ImageJ is the time from 8-bit to the end of Analyze Particles measured inside the macro; of Nanoveris, the detector call. Neither includes reading the file. "
            "ImageJ also has seconds_per_field_with_file_io (open, process, save the count mask) and seconds_per_field_with_jvm_start (wall time of the whole java call divided by the fields). "
            "The first fields of each java call include just-in-time compilation. The machine is shared, so times vary between runs (see load_average).",
            not_tested="Trained ImageJ plugins (Trainable Weka Segmentation, StarDist, Cellpose), Fiji-only commands (Auto Local Threshold, CLAHE), manual thresholds, regions of interest, and per-image tuning. They may do better.",
            sensitivity="When present, 20 combinations per data set with the given polarity: Default, Otsu, Li and Triangle thresholds, each with and without the rolling ball and with and without Watershed; "
            "and for Otsu with Watershed the ImageJ default radius of 50 px and the blur of pipeline C with each radius. They are compared with hindsight on the scored fields: "
            "the best of them is an optimistic bound for a fixed classical ImageJ recipe, not the comparison.",
        ),
        macro=dict(file="tools/imagej_particles.ijm", sha256=sha256(MACRO), text=MACRO.read_text()),
        imagej_start_seconds=ij.start_seconds,
        pipelines=recipes,
        inputs=inputs,
        results=results,
        sensitivity=sensitivity,
        hands_on_steps=HANDS_ON,
        documentation=DOCUMENTATION,
        fields=per_field,
        total_seconds=time.time() - began,
    )
    if a.size_filter:
        report = dict(
            about="Diagnostic: the ImageJ label images of pipelines A, B and C (given polarity), and of A without Watershed, scored again after size filters. No Nanoveris detector is scored here; compare with validation/imagej.json.",
            hindsight=HINDSIGHT,
            generated=report["generated"],
            command=report["command"],
            complete=report["complete"],
            versions=report["versions"],
            machine=report["machine"],
            protocol=dict(
                {k: report["protocol"][k] for k in ("data", "scoring", "minimum_area_px", "edges", "pixels", "rolling_ball", "pipeline_c")},
                polarity="ImageJ receives the polarity per field that the Nanoveris detectors are given in validation/imagej.json (polarity() in validate_public.py).",
                filtering="ImageJ runs once per pipeline; each filter is applied to a copy of its count mask, and every copy goes through the same score() and pool(). Objects reported = objects of at least 40 px left after the filter.",
                no_watershed="imagej-A-no-watershed is pipeline A without Process > Binary > Watershed, to show what the watershed contributes with each filter.",
            ),
            filters=FILTERS,
            filter_check=dict(
                what="cleanup() applied to the unfiltered labels of the Nanoveris threshold detector, instances(image, None, polarity, False, 0), compared with instances(image, None, polarity, False, 20). Identical label images on every field mean the copied lines are the application's rule.",
                **checked,
            ),
            macro=report["macro"],
            pipelines=recipes,
            inputs=inputs,
            results=results,
            total_seconds=time.time() - began,
        )
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(public(report, a.data, work))
    print(f"Wrote {a.out} after {report['total_seconds']:.0f} s", flush=True)


if __name__ == "__main__":
    main()
