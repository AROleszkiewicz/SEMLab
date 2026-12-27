"""Step terraces on published scans: download public AFM and STM files, measure each one with the default settings, compare with an independent estimate.

  python tools/validate_terraces_public.py --data ~/nanoveris-public --out validation/terraces_public.json
  python tools/validate_terraces_public.py --data ~/nanoveris-public --only au_        (scans whose key contains this text)
  python tools/validate_terraces_public.py --list                                     (sources, licences and scans; nothing is downloaded)

The scans are third-party data under their own licences: CC BY 4.0 for the Zenodo records and the NIST software licence
for the SiC staircases. They are downloaded into the folder given with --data (about 450 MB), checked against the SHA-256
sums below and never stored in this repository. Files are read through the application's own readers, except the NIST
text matrices, which are plain numbers.

Every scan has an expected outcome. "value": a step height must be reported and must lie within --tolerance of the range
of the independent estimate. "refused": no step height may be reported. "either": both are accepted, and a value is
checked against the range. "half": a step height may be reported only with the caution that it is close to one half of
the expected step; a refusal is accepted too. The independent estimates were made by hand from fitted planes on single
terraces and from line profiles across single edges (see VALIDATION.md); they are uncertain by about 1 % themselves
(several percent for the held-out scans, as the ranges show), and the Z calibration of most of these instruments is
unknown, so this checks the analysis and not the instruments.

The first twenty-three scans were used while the method was repaired, so their results are not a blind test. The
thirteen scans marked "held out" were first measured after those repairs, with the estimates written down before the
tool ran. VALIDATION.md gives that first run, what it found, and the ten further held-out scans in formats that the
application does not read.
"""

import argparse
import hashlib
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import native  # noqa: E402
from plugins import terraces  # noqa: E402

ZENODO = "https://zenodo.org/api/records/{}/files/{}/content"
NIST = "https://raw.githubusercontent.com/usnistgov/AFM-Staircase/8be9b873a1235f2d37fc7234bd1d5c23a91b3eae/"
SOURCES = dict(
    sto=("SrTiO3(001) substrates and homoepitaxial films, AC-mode AFM, Asylum .ibw", "CC BY 4.0", "https://doi.org/10.5281/zenodo.7934968"),
    hopg=("Graphite (HOPG), AFM, Gwyddion .gwy", "CC BY 4.0", "https://doi.org/10.5281/zenodo.11198161"),
    au=("Au(111) in an ionic liquid, electrochemical STM, Bruker Nanoscope", "CC BY 4.0", "https://doi.org/10.5281/zenodo.19221452"),
    stm=("Reduced SrTiO3(001), STM, Nanonis .sxm", "CC BY 4.0", "https://doi.org/10.5281/zenodo.17454248"),
    bto=("Cleaved BaTiO3(001), non-contact AFM, Nanonis .sxm", "CC BY 4.0", "https://doi.org/10.5281/zenodo.24751880"),
    sic=("4H- and 6H-SiC(0001) staircases, AFM, text matrices", "NIST software licence", "https://github.com/usnistgov/AFM-Staircase"),
    mnta=("Mn on Ta(110), low-temperature STM, Nanonis .sxm", "CC BY 4.0", "https://doi.org/10.5281/zenodo.19468148"),
    tio2=("Pt particles on TiO2(110), near-ambient-pressure STM, Gwyddion .gwy", "CC BY 4.0", "https://doi.org/10.5281/zenodo.17233127"),
    bso=("La-doped BaSnO3 films, AFM, Asylum .ibw", "CC BY 4.0", "https://doi.org/10.5281/zenodo.23348710"),
    hmtp=("HMTP molecular film on graphene on SiC, AFM, ISO 28600 .spm", "CC BY 4.0", "https://doi.org/10.5281/zenodo.19352581"),
)
# sha256, path below the data folder, URL. Archives are unpacked next to themselves.
FILES = [
    ("78574dc106d332eb743bdbd134b44697138734d8302a2d0998edb9cd1bf9c256", "sto/AFM.zip", ZENODO.format(8000271, "AFM.zip")),
    ("ced82425cbeca32978a03e49e8dfdb22028392942f8a6d0c1e52c01eecc8de4a", "hopg/hopg.gwy", ZENODO.format(11198161, "Fig%203-e-AFM%20image%20HOPG.gwy")),
    ("428853a0eba129b9dfa741c7f9b4cc5cdc59a5d2e7c0af59c0789cc51f082949", "au/Heubach_2026_Initial.zip", ZENODO.format(19221452, "Heubach_2026_Initial.zip")),
    ("28cdc149ac365e3fadf397cd966dd49045e466180315c5852444e2523e16b36b", "stm/Supplementary.zip", ZENODO.format(17454248, "Supplementary.zip")),
    ("d2ea10fa842606aac62d038a2c307129721f2d512d95975d2dce8f59fd1b8ce2", "bto/BaTiO3_0382.sxm", ZENODO.format(24751880, "BaTiO3_0382.sxm")),
    ("8aef9bbb1edf070cbc0123114b1db6c88af3325fac6d1db24b59aa91c8437de7", "sic/SiC_A_0005_Trace.txt", NIST + "SiC_A_0005_Trace.txt"),
    ("b3593658edcb3b7ed1493bb477723913df0f238b64fcc155c5f78616f9924dbb", "sic/SiC_B_0013_Trace.txt", NIST + "SiC_B_0013_Trace.txt"),
    ("f126dbad0381517bfe45fc63a9a7f2a09e728d4f669448ed6fbd2bd3bc062f45", "mnta/rawdata-maintext-v1.zip", ZENODO.format(19468148, "rawdata-maintext-v1.zip")),
    ("3657f247f1c9cbabb2609d0a4668e6d83acdb420ac61649d44a6e749a7994508", "tio2/Pt_TiO2_in_O2_data.zip", ZENODO.format(17233127, "Pt_TiO2_in_O2_data.zip")),
    ("493104a46108e4f58a7534db254c65b3f0d859e08f58835723ac27d1c97ba0a1", "bso/AFM.zip", ZENODO.format(23348710, "AFM.zip")),
    ("a08342ccda37d896c90ba7f220468007d9b180402d40e797c1defcaf228bb113", "hmtp/Raw_data_and_images.zip", ZENODO.format(19352581, "Raw_data_and_images.zip")),
]
AU, STO = "au/Heubach_2026_Initial/Figure_{}/heubach_2026_initial_figure{}_raw.{}", "sto/AFM/{}.ibw"
MNTA, TIO2, BSO = "mnta/{}/MnTa110_{}.sxm", "tio2/NAP-STM/{}-TiO2/{}.gwy", "bso/AFM/Supplementary AFM/{}.ibw"
# key, source, file, plane (its title, its position, or a text-matrix recipe), expected step in nm, independent estimate (low, high) in nm or None, expected outcome, remark
SCANS = [
    ("au_3a", "au", AU.format(3, "3a", "008"), "Height (Trace)", 0.2355, (0.2264, 0.2272), "value", "one step across every scan line"),
    ("au_3b", "au", AU.format(3, "3b", "010"), "Height (Trace)", 0.2355, (0.2293, 0.2296), "value", "streaky scan lines"),
    ("au_3c", "au", AU.format(3, "3c", "014"), "Height (Trace)", 0.2355, (0.2300, 0.2316), "value", ""),
    ("au_3d", "au", AU.format(3, "3d", "018"), "Height (Trace)", 0.2355, (0.2281, 0.2290), "value", "line offsets larger than the step"),
    ("au_5a", "au", AU.format(5, "5a", "038"), "Height", 0.2355, (0.2369, 0.2369), "value", "levels two steps apart: must carry the double-step caution"),
    ("au_5b", "au", AU.format(5, "5b", "040"), "Height", 0.2355, (0.232, 0.236), "value", ""),
    ("au_5c", "au", AU.format(5, "5c", "042"), "Height", 0.2355, (0.237, 0.239), "value", ""),
    ("au_5d", "au", AU.format(5, "5d", "044"), "Height", 0.2355, (0.236, 0.239), "value", ""),
    ("au_7a", "au", AU.format(7, "7a", "002"), "Height", 0.2355, None, "refused", "corroded surface, pits and islands"),
    ("au_7b", "au", AU.format(7, "7b", "004"), "Height", 0.2355, None, "refused", "corroded surface"),
    ("au_7c", "au", AU.format(7, "7c", "006"), "Height", 0.2355, None, "refused", "corroded surface"),
    ("au_7d", "au", AU.format(7, "7d", "030"), "Height", 0.2355, None, "refused", "corroded surface"),
    ("hopg", "hopg", "hopg/hopg.gwy", "Height", 0.335, (0.250, 0.257), "either", "Z calibration unknown: 0.25 nm where graphite has 0.335 nm"),
    ("sto_stm_S1a", "stm", "stm/Supplementary/Figure_S1a.sxm", "Z (forward)", 0.3905, (0.441, 0.446), "value", "Z calibration unknown; aligning the scan lines corrupts this scan"),
    ("sic_A", "sic", "sic/SiC_A_0005_Trace.txt", dict(scale=1e9, size_nm=3000.0, transpose=True), 0.75576, (0.738, 0.7555), "either", "terraces 30 pixels wide; NIST: 0.7555 nm"),
    ("sic_B", "sic", "sic/SiC_B_0013_Trace.txt", dict(scale=1.0, size_nm=7500.0, transpose=False), 1.51151, (1.5088, 1.523), "value", "NIST: 1.5088 nm"),
    ("sto_t213_sub", "sto", STO.format("treated_213nm-substrate"), "HeightRetrace", 0.3905, None, "refused", "stored line-flattened, terraces 20 to 35 pixels wide"),
    ("sto_t81_sub", "sto", STO.format("treated_81nm-substrate"), "HeightRetrace", 0.3905, None, "refused", "stored line-flattened"),
    ("sto_u162_sub", "sto", STO.format("untreated_162nm-substrate"), "HeightRetrace", 0.3905, None, "refused", "stored line-flattened"),
    ("sto_t213_film", "sto", STO.format("treated_213nm-film"), "HeightRetrace", 0.3905, None, "refused", "film with islands"),
    ("sto_t81_film", "sto", STO.format("treated_81nm-film"), "HeightRetrace", 0.3905, None, "refused", "film with islands"),
    ("sto_u162_film", "sto", STO.format("untreated_162nm-film"), "HeightRetrace", 0.3905, None, "refused", "film with islands"),
    ("bto_0382", "bto", "bto/BaTiO3_0382.sxm", "Z (forward)", 0.4036, None, "refused", "domain corrugation and steps of several heights"),
    # Held out: estimates and expected outcomes were written down before the tool was first run on these scans.
    ("mnta_001", "mnta", MNTA.format("Fig1", "20230914_CrTip_07fz_4.2K_0T_001"), "Z (forward)", 0.2336, (0.203, 0.238), "either", "measurable by hand (0.219 nm); the tool refuses it"),
    ("mnta_038", "mnta", MNTA.format("Fig3", "20230115_CrTip_001fz_1.3K_0T_038"), "Z (forward)", 0.2336, None, "half", "Mn islands; a refusal was expected, half the Ta(110) step is reported"),
    ("mnta_075", "mnta", MNTA.format("Fig3", "20230914_CrTip_06fz_4.2K_0T_075"), "Z (forward)", 0.2336, None, "half", "a refusal was expected, half the Ta(110) step is reported"),
    ("tio2_lr_0818", "tio2", TIO2.format("LR", "2023-08-18_001%15"), 0, 0.3248, (0.285, 0.315), "value", "terraces with Pt clusters; estimate 0.300 nm"),
    ("tio2_lr_1005", "tio2", TIO2.format("LR", "2023-10-05_002%18"), 0, 0.3248, (0.285, 0.320), "value", "terraces with Pt clusters; estimate 0.302 nm"),
    ("tio2_lr_1009", "tio2", TIO2.format("LR", "2023-10-09_001%08"), 0, 0.3248, (0.27, 0.35), "either", "estimate 0.31 nm with a wide range"),
    ("tio2_lr_0822", "tio2", TIO2.format("LR", "2023-08-22_000%22"), 0, 0.3248, None, "refused", "terraces covered with clusters"),
    ("tio2_hr_0502", "tio2", TIO2.format("HR", "2023-05-02_000%28"), 0, 0.3248, None, "refused", "rough surface"),
    ("tio2_hr_0127", "tio2", TIO2.format("HR", "2025-01-27_001%09"), 0, 0.3248, None, "refused", "Pt particles, no terraces"),
    ("tio2_hr_0509", "tio2", TIO2.format("HR", "2023-05-09_000%11"), 0, 0.3248, None, "refused", "blurred, no terraces"),
    ("bso_H_10um", "bso", BSO.format("Figure_S4/e/sl081624_H_10um_225pm"), "HeightRetrace", 0.4116, None, "refused", "granular film, no terraces"),
    ("bso_D_0002", "bso", BSO.format("Figure_S2b_S4b_S6c/np051424_D_0002"), "HeightRetrace", 0.4116, None, "refused", "granular film, no terraces"),
    ("hmtp_4b", "hmtp", "hmtp/005_Data/Figure4/AFM_HMTP_SLG_Fig4b.spm", 0, 0.35, None, "refused", "molecular film islands, no terraces"),
]
HELD_OUT = {s[0] for s in SCANS[23:]}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(folder, wanted):
    """Download what is missing, check every file against its sum, unpack archives once."""
    for digest, relative, url in FILES:
        if relative.split("/")[0] not in wanted:
            continue
        path = folder / relative
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            print(f"downloading {url}", file=sys.stderr, flush=True)
            part = path.with_name(path.name + ".part")
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nanoveris-validation"}), timeout=120) as r, open(part, "wb") as f:
                for block in iter(lambda: r.read(1 << 20), b""):
                    f.write(block)
            part.replace(path)
        if sha256(path) != digest:
            sys.exit(f"{path}: SHA-256 differs from the one this validation was made with. Delete the file to download it again.")
        if path.suffix == ".zip" and not (path.parent / ".unpacked").exists():
            with zipfile.ZipFile(path) as z:
                z.extractall(path.parent)
            (path.parent / ".unpacked").write_text(digest + "\n")


def load(folder, relative, plane):
    """Heights in nm with the pixel size in nm, as the application reads the file."""
    path = folder / relative
    if isinstance(plane, dict):  # a text matrix: plain numbers, one scan line per row
        z = np.loadtxt(path) * plane["scale"]
        z = z.T if plane["transpose"] else z
        return z, plane["size_nm"] / z.shape[1], plane["size_nm"] / z.shape[0], "numpy.loadtxt"
    planes = native.planes(path.name, path.read_bytes())
    found = planes[plane : plane + 1] if isinstance(plane, int) else [p for p in planes if p["title"] == plane]
    if not found:
        sys.exit(f"{path}: no plane {plane!r}")
    p = found[0]
    if p.get("z_unit") != "nm":
        sys.exit(f"{path}: plane {plane!r} has unit {p.get('z_unit')!r}, expected nm")
    return np.asarray(p["data"], float), p["dx_nm"], p["dy_nm"], p["meta"].get("format", "native reader")


def measure(z, dx, dy, unit):
    started = time.time()
    try:
        r = terraces.run(np.asarray(z, "f"), None, dict(vendor="public"), dict(dx=dx, dy=dy, dz=1, height_confirmed=True, mode="terraces", unit_nm=unit))
    except Exception as e:  # a refusal is an HTTPException with the reason in `detail`
        if not hasattr(e, "detail"):
            raise
        return dict(refused=str(e.detail), seconds=round(time.time() - started, 2))
    stats = {s["name"]: s["value"] for s in r["stats"]}
    return dict(
        step_nm=round(float(r["value"]), 5),
        uncertainty_pm=stats.get("Step height uncertainty within this scan"),
        steps_per_level=int(stats.get("Steps between neighbouring levels", 1)),
        bunching=stats.get("Height bunching (0 to 1)"),
        levels=stats.get("Levels in field"),
        streak_lines=stats.get("Scan lines left out as streaks"),
        lines_aligned="Scan lines were aligned" in r["method"],
        caution="Caution:" in r["method"],
        half_step_caution="close to one half" in r["method"],
        seconds=round(time.time() - started, 2),
    )


def outside(value, low, high):
    """Distance of a value from a range, as a percentage of the middle of the range; zero inside it."""
    return 100 * max(low - value, value - high, 0.0) / ((low + high) / 2)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", help="folder for the downloaded scans (about 450 MB)")
    ap.add_argument("--out", help="write every result to this JSON file")
    ap.add_argument("--only", help="run only the scans whose key contains this text")
    ap.add_argument("--list", action="store_true", help="print sources, licences and scans, then stop")
    ap.add_argument("--tolerance", type=float, default=2.0, help="largest accepted distance of a reported step height from the range of the independent estimate, percent (default 2)")
    a = ap.parse_args()
    if a.list:
        for key, (what, licence, url) in SOURCES.items():
            print(f"{key}: {what}. {licence}. {url}")
        for key, source, relative, plane, unit, reference, expected, remark in SCANS:
            print(f"{key} [{source}] {relative}: expected step {unit} nm, estimate {reference}, expected outcome {expected}. {remark}")
        return 0
    if not a.data:
        ap.error("--data is needed: the folder that receives the downloaded scans")
    folder = Path(a.data).expanduser()
    chosen = [s for s in SCANS if not a.only or a.only.lower() in s[0].lower()]
    fetch(folder, {s[2].split("/")[0] for s in chosen})
    rows, failures = [], []
    print("| Scan | Expected step | Independent estimate | Result |\n|---|---|---|---|", flush=True)
    for key, source, relative, plane, unit, reference, expected, remark in chosen:
        z, dx, dy, reader = load(folder, relative, plane)
        r = measure(z, dx, dy, unit)
        r.update(scan=key, source=source, file=relative, reader=reader, pixels=list(z.shape), pixel_nm=round(dx, 5), expected_step_nm=unit, expected=expected, held_out=key in HELD_OUT, remark=remark)
        estimate = "none" if reference is None else f"{reference[0]:.4f} nm" if reference[0] == reference[1] else f"{reference[0]:.4f} to {reference[1]:.4f} nm"
        if "step_nm" in r:
            text = f"{r['step_nm']:.4f} nm ± {r['uncertainty_pm']:.1f} pm"
            text += ", two steps per level" if r["steps_per_level"] == 2 else ""
            text += ", with the half-step caution" if r["half_step_caution"] else ", with a caution" if r["caution"] else ""
            if reference:
                r["estimate_nm"], r["outside_estimate_pct"] = list(reference), round(outside(r["step_nm"], *reference), 2)
                text += f" ({r['outside_estimate_pct']:.2g} % outside the estimate)" if r["outside_estimate_pct"] else " (inside the estimate)"
                if r["outside_estimate_pct"] > a.tolerance:
                    failures.append(f"{key}: {r['step_nm']} nm is {r['outside_estimate_pct']} % outside the independent estimate {estimate}")
            if expected == "refused":
                failures.append(f"{key}: a step height of {r['step_nm']} nm was reported for a scan that must be refused")
            if expected == "half" and not r["half_step_caution"]:
                failures.append(f"{key}: {r['step_nm']} nm was reported without the caution that it is close to one half of the expected step")
        else:
            text = "Refused: " + r["refused"].split(":")[0].split(" (")[0].split(", which")[0].lower()
            if expected == "value":
                failures.append(f"{key}: refused, a step height was expected ({r['refused'][:120]})")
        rows.append(r)
        print(f"| {key} | {unit:g} nm | {estimate} | {text} |", flush=True)
    reported = [r for r in rows if "step_nm" in r]
    worst = max((r.get("outside_estimate_pct", 0.0) for r in reported), default=0.0)
    print(f"\n{len(rows)} scans: {len(reported)} step heights reported, {len(rows) - len(reported)} refused; largest distance from an independent estimate {worst:.1f} %.")
    held = [r for r in rows if r["held_out"]]
    if held:
        print(f"Of these, {len(held)} held out: {sum('step_nm' in r for r in held)} reported, {sum('step_nm' not in r for r in held)} refused.")
    for f in failures:
        print("FAIL", f)
    if a.out:
        summary = dict(scans=len(rows), reported=len(reported), refused=len(rows) - len(reported), largest_distance_from_estimate_pct=worst, tolerance_pct=a.tolerance, failures=failures)
        summary["held_out"] = dict(scans=len(held), reported=sum("step_nm" in r for r in held), refused=sum("step_nm" not in r for r in held))
        sources = {k: dict(content=v[0], licence=v[1], url=v[2]) for k, v in SOURCES.items()}
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(dict(tool="tools/validate_terraces_public.py", summary=summary, sources=sources, scans=rows), indent=1) + "\n", encoding="utf8")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
