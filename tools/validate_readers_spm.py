"""Compare the native AFM readers (Nanoscope .spm/.000, Igor .ibw, Nanonis .sxm, ISO 28600 .spm) with independent readers on public sample files.

  pip install pySPM igor2 nanonispy2   (comparison only: Apache-2.0, LGPL-3.0 and MIT, never a dependency of the application)
  python tools/validate_readers_spm.py --data ~/nanoveris-public
  python tools/validate_readers_spm.py --data ~/nanoveris-public --also ~/more-scans    (every Nanonis .sxm and every ISO 28600 .spm below that folder as well)

The files are downloaded on demand into <data>/spm (Nanonis scans into <data>/spm/sxm) and are not part of this repository.
Sources and licences:

  TopoStats     https://github.com/AFM-SPM/TopoStats (tests/resources)                  LGPL-3.0
  SciFiDatasets https://github.com/pycroscopy/SciFiDatasets (data/microscopy/spm)       MIT
  pySPM         https://github.com/scholi/pySPM (tests/data, headers without pixels)    Apache-2.0
  igor2         https://github.com/AFM-analysis/igor2 (tests/data)                      LGPL-3.0
  Zenodo        the records listed in SXM below, each CC BY 4.0, cited by DOI

What is compared, channel by channel, for every file:
  Nanoscope  values (heights in nm, other channels in their own unit), shape, orientation and pixel size against pySPM
             (pySPM.Bruker.get_channel, rows reversed as AFMReader does), relative tolerance 1e-9. pySPM cannot select
             channels in headers older than version 8 (different key spelling): there its raw layer decode is used and the
             scale of the Nanoscope guide (hard value / 2^(8 x Bytes/pixel) x soft scale) is applied here, marked "guide".
  Igor       values against igor2 (wData[:, :, k].T, rows reversed as AFMReader does; x 1e9 for channels returned in nm),
             relative tolerance 1e-6 because the reference product is single precision; pixel size against sfA, units
             against dimUnits, channel names against the dimension labels.
  Nanonis    values against nanonispy2 (Scan.signals) and against pySPM (SXM.get_channel), whichever of the two reads the
             file: both return the planes as stored, in the order of acquisition, so the reference is brought to the display
             here (lines reversed when SCAN_DIR is up, samples reversed for the backward trace; the rule that Gwyddion and
             SciFiReaders apply). Values must agree to 1e-12 (the same 32-bit floats, x 1e9 for lengths), the pixel size
             with SCAN_RANGE / SCAN_PIXELS of the reference header, the unit with its DATA_INFO. For an interrupted scan the
             lines returned must be the first ones scanned, and every line left out must be undefined in the reference.
  ISO 28600  no independent Python reader of this text format is known (Gwyddion reads and writes it, in C). The values are
             compared with a plain parse of the text by numpy.loadtxt after the 128 header lines, in the order of the file,
             and the pixel size with the field of view over the pixel counts of the header lines 24 to 29. That checks the
             numbers and the units, not the reading of the header, so such a file is counted under "no reference" when it
             agrees and under "different" when it does not.
A file counts as identical only when every channel agrees. Refusals are by design: curves, volumes, files without pixels.
"No reference" means that the native reader returned planes and no independent reader could open the file.
"""

import argparse
import re
import sys
import urllib.parse
import urllib.request
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import native_spm  # noqa: E402

TOPOSTATS = "https://raw.githubusercontent.com/AFM-SPM/TopoStats/main/tests/resources/"
SCIFI = "https://raw.githubusercontent.com/pycroscopy/SciFiDatasets/main/data/microscopy/spm/afm/"
PYSPM = "https://raw.githubusercontent.com/scholi/pySPM/master/tests/data/"
IGOR2 = "https://raw.githubusercontent.com/AFM-analysis/igor2/master/tests/data/"
FILES = (
    [TOPOSTATS + n for n in "minicircle.spm plasmids.spm old_bruker.002 old_bruker.004 minicircle2.ibw".split()]
    + [
        SCIFI + n
        for n in [
            "BrukerReader_Image.001",
            "BrukerReader_180524_MAPI-HPA_KPFM_02.0_00006_modified.spm",
            "BrukerReader_ForceCurve_Sapphire_TAP525.001",
            "IgorIBWReader_P0089OP0027.ibw",
            "IgorIBWReader_ImageStack_BTFO_DSO.ibw",
            "IgorIBWReader_ForceCurve.ibw",
            "20230110-152047_ScV6Sn6-2023-01-10-STM_NANOPROBE_AtomManipulation--37_1-I_3_Backward_Down.ibw",
            "20230110-152047_ScV6Sn6-2023-01-10-STM_NANOPROBE_AtomManipulation--37_1-Aux2(V)_3_Forward_Down_Trace.ibw",
        ]
    ]
    + [PYSPM + "bruker_data_header.00%d" % i for i in range(4)]
    + [IGOR2 + n for n in ("win-version5.ibw", "mac-version5.ibw", "mac-double.ibw")]
)
# Nanonis scans: (URL, DOI or source, licence). Stored as <data>/spm/sxm/<record>__<name>.
ZENODO = "https://zenodo.org/api/records/%s/files/%s/content"
SXM = [
    (SCIFI.replace("/afm/", "/stm/") + "NanonisReader_COOx_sample2286.sxm", "https://github.com/pycroscopy/SciFiDatasets", "MIT"),  # cAFM: Z, deflection, amplitude, phase, bias, current
    (ZENODO % (12517248, "S1a.sxm"), "10.5281/zenodo.12517248", "CC BY 4.0"),  # STM 16 x 16: Z and current
    (ZENODO % (19474137, "Fig4A_raw.sxm"), "10.5281/zenodo.19474137", "CC BY 4.0"),  # lists both directions, holds the forward plane only
    (ZENODO % (19474137, "S15A_topo_raw.sxm"), "10.5281/zenodo.19474137", "CC BY 4.0"),  # the same
    (ZENODO % (8365320, "Figure%20S4-ncAFM.sxm"), "10.5281/zenodo.8365320", "CC BY 4.0"),  # nc-AFM: nine channels with frequency shift
    (ZENODO % (22806339, "topo016.sxm"), "10.5281/zenodo.22806339", "CC BY 4.0"),  # STM: Z only, scanned downward
]
NM = {"nm": 1.0, "um": 1e3, "\u00b5m": 1e3, "mm": 1e6, "pm": 1e-3, "m": 1e9}


def nanoscope_reference(path, planes):
    """One (values, dx_nm, dy_nm, how) per plane of the native reader, from pySPM."""
    import pySPM

    scan = pySPM.Bruker(str(path))
    if len(scan.layers) != len(planes):
        raise ValueError(f"pySPM finds {len(scan.layers)} channels")
    out = []
    for i, plane in enumerate(planes):
        layer = scan.layers[i]
        name = re.search(r'"([^"]*)"', layer[b"@2:Image Data"][0].decode("latin-1")).group(1)
        try:
            direction = layer[b"Line Direction"][0]
            image = scan.get_channel(name, backward=direction == b"Retrace", lazy=False)
            values, how = np.flipud(image.pixels), "pySPM"
            real = image.size["real"]
            k = NM[real["unit"]]
            dx, dy = real["x"] * k / values.shape[1], real["y"] * k / values.shape[0]
        except KeyError:  # header of an older version: decode by pySPM, scale by the formula of the guide
            keys = {k.lower(): v for k, v in layer.items()}
            soft, hard = re.match(r"V \[([^\]]+)\] \(.*\) *([-0-9.]+) ", keys[b"@2:z scale"][0].decode("latin-1") + " ").groups()
            sens = float(scan.scanners[0][b"@" + soft.encode()][0].split()[1])
            values, how = np.flipud(scan._get_raw_layer(i)) * float(hard) / 256.0 ** int(keys[b"bytes/pixel"][0]) * sens, "pySPM raw layer, guide"
            x, y, unit = keys[b"scan size"][0].decode("latin-1").split()
            k = NM[unit.replace("~", "u")]
            dx, dy = float(x) * k / values.shape[1], float(y) * k / values.shape[0]
        out.append((values, dx, dy, how))
    return out


def igor_reference(path, planes):
    from igor2 import binarywave

    wave = binarywave.load(str(path))["wave"]
    data, head = wave["wData"], wave["wave_header"]
    names = [t.decode("latin-1") for t in wave["labels"][2] if t] if data.ndim == 3 else [None]
    if data.ndim == 2:
        data = data[:, :, None]
    if data.shape[2] != len(planes):
        raise ValueError(f"igor2 finds {data.shape[2]} layers")
    out = []
    for i, plane in enumerate(planes):
        if names[0] is not None and not names[i].startswith(plane["title"]):  # igor2 keeps the bytes after the terminator
            raise ValueError(f"igor2 names layer {i} {names[i]}")
        if [u[0].decode() for u in head["dimUnits"][:2]] != list(plane["axis_units"]):
            raise ValueError("igor2 gives other axis units")
        values = np.flipud(data[:, :, i].T) * (1e9 if plane["z_unit"] == "nm" else 1)
        k = NM.get(plane["axis_units"][0], np.nan)
        out.append((values, abs(head["sfA"][0]) * k, abs(head["sfA"][1]) * k, "igor2"))
    return out


def sxm_name(url):
    record = re.search(r"/records/(\d+)/files/(.+)/content$", url)
    return f"zenodo_{record.group(1)}__{urllib.parse.unquote(record.group(2)).replace(' ', '_')}" if record else url.rsplit("/", 1)[1]


def sxm_raw(path):
    """Planes of a Nanonis scan as stored, from the independent readers that can open it: {reader: ({(name, direction): array}, units, (dx_nm, dy_nm), up)}."""
    out, errors = {}, []
    try:
        from nanonispy2 import read

        scan = read.Scan(str(path))  # both directions of every channel, or it fails
        info = scan.header["data_info"]
        names, units = [str(n) for n in info["Name"]], [str(u) for u in info["Unit"]]
        step = tuple(float(v) * 1e9 for v in np.asarray(scan.header["scan_range"], dtype=float) / np.asarray(scan.header["scan_pixels"], dtype=float))
        out["nanonispy2"] = ({(n, d): scan.signals[n][d] for n in names for d in ("forward", "backward")}, dict(zip(names, units)), step, scan.header["scan_dir"] == "up")
    except Exception as e:  # noqa: BLE001
        errors.append(f"nanonispy2: {e!r}"[:100])
    try:
        import pySPM

        scan = pySPM.SXM(str(path))
        table = scan.header["DATA_INFO"]
        col = {k: table[0].index(k) for k in ("Name", "Unit", "Direction")}  # pySPM splits the header lines at white space
        planes, units = {}, {}
        size = scan.size["pixels"]["x"] * scan.size["pixels"]["y"] * 4
        left = (path.stat().st_size - scan.data_offset) // size  # pySPM unpacks what it is asked for: ask for stored planes only
        for row in table[1:]:
            units[row[col["Name"]]] = row[col["Unit"]]
            for d in ("forward", "backward") if row[col["Direction"]] == "both" else (row[col["Direction"]],):
                if left > 0:
                    planes[(row[col["Name"]], d)] = np.asarray(scan.get_channel(row[col["Name"]], direction=d).pixels, dtype=np.float32)
                left -= 1
        real = scan.size["real"]
        out["pySPM"] = (planes, units, (real["x"] * 1e9 / scan.size["pixels"]["x"], real["y"] * 1e9 / scan.size["pixels"]["y"]), scan.header["SCAN_DIR"][0][0] == "up")
    except Exception as e:  # noqa: BLE001
        errors.append(f"pySPM: {e!r}"[:100])
    return out, errors


def iso_compare(path, planes):
    """Differences between the native planes of an ISO 28600 file and a plain parse of its text. Only for files scanned left to
    right and top to bottom, where the order of the file is the order of the display; other files are reported as not compared."""
    lines = path.read_bytes().decode("latin-1").splitlines()
    head = [v.strip() for v in lines[:128]]
    if head[19:23] != ["X", "left to right", "Y", "top to bottom"]:
        return None
    nx, ny = int(head[23]), int(head[24])
    values = np.loadtxt(lines[128 : 128 + nx * ny], delimiter=",", ndmin=2)
    units = [head[69]] if head[7] == "MAP_SC" else [head[95 + 3 * i] for i in range(len(planes))]
    step = [float(head[27]) * NM.get(head[25], np.nan) / nx, float(head[28]) * NM.get(head[26], np.nan) / ny]
    bad = [] if values.shape == (nx * ny, len(planes)) and lines[128 + nx * ny].strip() == "end of experiment" else ["number of values"]
    for k, plane in enumerate(planes if not bad else []):
        length = units[k] in NM
        if plane["data"].shape != (ny, nx) or not np.allclose(plane["data"], values[:, k].reshape(ny, nx) * (NM[units[k]] if length else 1), rtol=1e-12, atol=0):
            bad.append(plane["title"] + ": values")
        elif not np.allclose([plane["dx_nm"], plane["dy_nm"]], step, rtol=1e-12):
            bad.append(plane["title"] + ": pixel size")
        elif plane["z_unit"] != ("nm" if length else {"degree": "deg"}.get(units[k], units[k])):
            bad.append(f"{plane['title']}: unit {plane['z_unit']} against {units[k]}")
    return bad


def sxm_compare(path, planes):
    """Differences between the native planes and every reference that opens the file, and the names of those references."""
    references, errors = sxm_raw(path)
    bad = []
    kept, total = planes[0]["meta"]["lines_kept"], planes[0]["meta"]["lines_total"]
    for how, (raw, units, step, up) in references.items():
        rows = slice(total - kept, total) if up else slice(0, kept)  # the first lines scanned: the bottom of an upward scan
        for plane in planes:
            meta = plane["meta"]
            key = (meta["channel"], meta["direction"])
            if key not in raw:
                bad.append(f"{plane['title']}: not in {how}")
                continue
            shown = raw[key][::-1] if up else raw[key]
            shown = shown[:, ::-1] if key[1] == "backward" else shown
            length = units[key[0]] == "m" and plane["z_unit"] == "nm"
            if plane["data"].shape != shown[rows].shape or not np.allclose(plane["data"], shown[rows].astype(np.float64) * (1e9 if length else 1), rtol=1e-12, atol=0):
                bad.append(f"{plane['title']}: values ({how})")
            elif not np.allclose([plane["dx_nm"], plane["dy_nm"]], step, rtol=1e-9):
                bad.append(f"{plane['title']}: pixel size ({how})")
            elif not (length or plane["z_unit"] == units[key[0]] or (units[key[0]] == "m" and plane["z_unit"] == "" and "z_unit_source" in meta)):
                bad.append(f"{plane['title']}: unit {plane['z_unit']} against {units[key[0]]} ({how})")
        whole = np.logical_and.reduce([np.isfinite((a[::-1] if up else a)).all(axis=1) for key, a in raw.items() if any((p["meta"]["channel"], p["meta"]["direction"]) == key for p in planes)])
        if not whole[rows].all() or np.delete(whole, np.arange(len(whole))[rows]).any():
            bad.append(f"lines kept are not the complete lines of {how}")
        missing = [k for k, a in raw.items() if not any((p["meta"]["channel"], p["meta"]["direction"]) == k for p in planes) and np.isfinite(a).all(axis=1).any()]
        if missing:
            bad.append(f"planes of {how} not returned: {missing}")
    return bad, ", ".join(references) or "none", errors


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument(
        "--also", "--sxm", action="append", default=[], type=Path, help="a folder whose Nanonis .sxm and ISO 28600 .spm files (at any depth) are compared as well; may be given more than once"
    )
    args = ap.parse_args()
    folder = args.data / "spm"
    (folder / "sxm").mkdir(parents=True, exist_ok=True)
    warnings.simplefilter("ignore")
    paths = []
    for url in FILES + [u for u, _, _ in SXM]:
        path = folder / "sxm" / sxm_name(url) if url.endswith((".sxm", "/content")) else folder / url.rsplit("/", 1)[1]
        if not path.exists():
            urllib.request.urlretrieve(url if "/records/" in url else url.rsplit("/", 1)[0] + "/" + urllib.parse.quote(path.name), path)
        paths.append(path)
    for extra in args.also:
        paths += [p for p in sorted(extra.rglob("*.sxm")) if p not in paths]
        paths += [p for p in sorted(extra.rglob("*.spm")) if p not in paths and p.open("rb").read(len(native_spm.ISO_MAGIC)) == native_spm.ISO_MAGIC]
    same = refused = unchecked = 0
    for path in paths:
        igor, nanonis = path.suffix == ".ibw", path.suffix == ".sxm"
        iso = path.open("rb").read(len(native_spm.ISO_MAGIC)) == native_spm.ISO_MAGIC
        try:
            planes = native_spm.read(path.name, path.read_bytes())
        except Exception as e:  # noqa: BLE001
            refused += 1
            print(f"{path.name}: refused ({getattr(e, 'detail', e)})")
            continue
        tolerance = 1e-12 if nanonis or iso else 1e-6 if igor else 1e-9
        try:
            if iso:
                bad = iso_compare(path, planes)
                if not bad:
                    unchecked += 1
                    first = planes[0]
                    note = (
                        "scan order other than left to right, top to bottom: not compared"
                        if bad is None
                        else f"agrees with a plain parse of the text (values, shape, units, pixel size; rtol {tolerance:g})"
                    )
                    print(
                        f"{path.name}: NO REFERENCE, {note}; {len(planes)} channel(s) {first['data'].shape}, pixel {first['dx_nm']:.6g} x {first['dy_nm']:.6g} nm, {first['title']} in {first['z_unit'] or 'no unit'}"
                    )
                    continue
                how = "plain parse of the text"
            elif nanonis:
                bad, how, errors = sxm_compare(path, planes)
                if how == "none":
                    unchecked += 1
                    print(f"{path.name}: NO REFERENCE ({'; '.join(errors)}) {len(planes)} plane(s) {planes[0]['data'].shape}")
                    continue
            else:
                reference = (igor_reference if igor else nanoscope_reference)(path, planes)
                bad = []
                for plane, (values, dx, dy, _) in zip(planes, reference):
                    if plane["data"].shape != values.shape or not np.allclose(plane["data"], values, rtol=tolerance, atol=0, equal_nan=True):
                        bad.append(plane["title"] + ": values")
                    elif plane["dx_nm"] is None or not np.allclose([plane["dx_nm"], plane["dy_nm"]], [dx, dy], rtol=1e-9):
                        bad.append(plane["title"] + ": pixel size")
                how = ", ".join(sorted({r[3] for r in reference}))
        except Exception as e:  # noqa: BLE001
            bad, how = [f"reference reader failed: {e!r}"[:120]], "none"
        same += not bad
        first = planes[0]
        heights = [p for p in planes if p["z_unit"] == "nm"]
        summary = f"{len(planes)} channel(s) {first['data'].shape}, pixel {first['dx_nm']:.6g} x {first['dy_nm']:.6g} nm, {len(heights)} in nm"
        if heights:
            summary += f" ({heights[0]['title']} {np.ptp(heights[0]['data']):.4g} nm peak to peak)"
        if nanonis:
            summary += f", scan {first['meta'].get('scan_direction', 'direction not stated')}" + "".join(
                f", {k}: {first['meta'][k]}" for k in ("partial_frame", "planes_absent", "planes_left_out") if k in first["meta"]
            )
        print(
            f"{path.name}: {('identical values, shape, orientation, units and pixel size' if nanonis else 'identical values, shape, orientation and pixel size') if not bad else 'DIFFERENT ' + '; '.join(bad[:6])} [{how}, rtol {tolerance:g}] {summary}"
        )
    different = len(paths) - same - refused - unchecked
    print(f"{same} identical, {refused} refused, {different} different, {unchecked} no reference, of {len(paths)}")
    sys.exit(0 if not different else 1)
