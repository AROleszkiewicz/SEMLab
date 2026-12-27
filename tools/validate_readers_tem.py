"""Compare the native TEM readers (.ser, .mrc, .emd) with ncempy on public sample files.

  pip install ncempy
  python tools/validate_readers_tem.py --data ~/nanoveris-public

The files are the TIA, MRC and EMD test files of RosettaSciIO (https://github.com/hyperspy/rosettasciio, GPL-3.0)
and the sample data of openNCEM (https://github.com/ercius/openNCEM, GPL-3.0 and MIT). They are downloaded on demand
into <data>/tem (or into <data> itself when that folder is named tem) and are not part of this repository. Every .ser,
.mrc and .emd file found there is checked, so further files can simply be dropped into that folder.

One line is printed per file:
  identical   every plane read here has the pixels, pixel size and units that ncempy reads
  refused     the reader declined the file; the reason is printed, and what ncempy sees in it
  DIFFERENT   pixels, scale or units differ, or a file was refused in which ncempy finds a single real 2D image
  unverified  read here, but ncempy fails on the file or finds no data in it, so there is nothing to compare with

Two differences in labelling are expected and are not counted as different, because the numbers agree:
  * ncempy labels every .ser axis 'm'. A .ser file stores no unit; here a step of 1 or more per pixel is called 1/m.
    Where an .emi file says the microscope was in TEM imaging or TEM diffraction mode, the label is checked against it.
  * ncempy converts Velox metres to nanometres; here the stored value is kept and dx_nm holds the nanometres.
"""

import argparse
import sys
import urllib.parse
import urllib.request
import warnings
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import native_tem  # noqa: E402

ROSETTA = "https://raw.githubusercontent.com/hyperspy/rosettasciio/main/rsciio/tests/data/"
NCEM = "https://raw.githubusercontent.com/ercius/openNCEM/main/ncempy/data/"
TIA_NEW = """
128x128-TEM_search.emi 128x128-TEM_search_1.ser 128x128_TEM_acquire-sum1.emi 128x128_TEM_acquire-sum1_1.ser 128x128x5-diffraction_preview.emi 128x128x5-diffraction_preview_1.ser
16x16-diffraction_imagel_5x5x256x256_EDS.emi 16x16-diffraction_imagel_5x5x256x256_EDS_1.ser 16x16-diffraction_imagel_5x5x256x256_EDS_2.ser
16x16-diffraction_imagel_5x5x256x256_EDS_copy.emi 16x16-diffraction_imagel_5x5x256x256_EDS_copy_1.ser 16x16-line_profile_horizontal_5x128x128_EDS.emi
16x16-line_profile_horizontal_5x128x128_EDS_1.ser 16x16-line_profile_horizontal_5x128x128_EDS_2.ser 16x16-spectrum_image_5x5x4000-not_square.emi
16x16-spectrum_image_5x5x4000-not_square_1.ser
""".split()
TIA_OLD = """
03_Scanning%20Preview.emi 03_Scanning%20Preview_1.ser 16x16-2_point-spectra-2x1024.emi 16x16-2_point-spectra-2x1024_1.ser 16x16-line_profile_diagonal_10x1024.emi
16x16-line_profile_diagonal_10x1024_1.ser 16x16-line_profile_horizontal_10x1024.emi 16x16-line_profile_horizontal_10x1024_1.ser 16x16-point_spectrum-1x1024.emi
16x16-point_spectrum-1x1024_1.ser 16x16-spectrum_image-5x5x1024.emi 16x16-spectrum_image-5x5x1024_1.ser 16x16_STEM_BF_DF_acquire.emi 16x16_STEM_BF_DF_acquire_1.ser
16x16_STEM_BF_DF_acquire_2.ser 16x16_STEM_BF_DF_search.emi 16x16_STEM_BF_DF_search_1.ser 16x16_STEM_BF_DF_search_2.ser 16x16x5_STEM_BF_DF_preview.emi
16x16x5_STEM_BF_DF_preview_1.ser 16x16x5_STEM_BF_DF_preview_2.ser 64x64_TEM_images_acquire.emi 64x64_TEM_images_acquire_1.ser 64x64_diffraction_acquire.emi
64x64_diffraction_acquire_1.ser 64x64x5_TEM_preview.emi 64x64x5_TEM_preview_1.ser X%20-%20Au%20NP%20EELS_2.ser more_ser_then_emi_metadata.emi more_ser_then_emi_metadata_1.ser
more_ser_then_emi_metadata_2.ser no_AcquireDate.emi no_AcquireDate_1.ser
""".split()
MRC = """
20241021_00405_0_Virt%200_sum.mrc 20241021_00405_1_Virt%201_sum.mrc 20241021_00405_ext1_Ext%201.mrc 20241021_00405_final.mrc 20241021_00405_movie.mrc Custom_movie.mrc HAADFscan.mrc
ROI_Random_Scan_Sum.mrc ROI_Random_Scan_movie.mrc
""".split()
EMD = """
FFTComplexEven.emd FFTComplexOdd.emd Si100_1x1x3-zStart5.43.emd Si100_1x1x3-zStart6.7875.emd Si100_2D_3D_DPC_potential_2slices.emd Si100_2x1x1_3D.emd Si100_3D.emd Si100_4D.emd
example_axis_len_1.emd example_bytes_string_metadata.emd example_image.emd example_metadata.emd example_object_dtype_data.emd example_signal.emd example_spectrum.emd
fei_emd_files.zip fei_example_complex_fft.emd fei_example_dpc_titles.emd fei_example_tem_stack.emd velox_EELS_EDS.zip velox_emd_v11_elementSelection.zip velox_emd_version11.zip
""".split()
NCEM_FILES = """
01_Si110_5images.emi 01_Si110_5images_1.ser 16_STOimage.emi 16_STOimage_1.ser Acquisition_18.emd L2083-K-4-1/ConvertBrukerToEMD/Input/After%20HAADF%20130mm.emi L2083-K-4-1/ConvertBrukerToEMD/Input/After%20HAADF%20130mm_1.ser L2083-K-4-1/ConvertBrukerToEMD/Input/After%20LAABF%201.5m.emi
L2083-K-4-1/ConvertBrukerToEMD/Input/After%20LAABF%201.5m_1.ser Camera%20Ceta%20Diffraction%20Micro.emd Camera%20Ceta%20Imaging%20Micro.emd Pt_SAED_D910mm_single.emd STEM%20HAADF%20Diffraction%20Micro.emd
STEM%20HAADF-DF4-DF2-BF%20Diffraction%20Micro.emd temp.mrc
""".split()


def sources():
    """(url, path below the data folder) of every public sample file. Spaces in the names are written %20 above."""
    for base, group, names in ((ROSETTA, "tia/new/", TIA_NEW), (ROSETTA, "tia/old/", TIA_OLD), (ROSETTA, "mrc/", MRC), (ROSETTA, "emd/", EMD), (NCEM, "", NCEM_FILES)):
        for n in names:
            yield base + group + n, ("ncempy/" if base == NCEM else "rosettasciio/" + group) + urllib.parse.unquote(n.rsplit("/", 1)[-1])


def fetch(folder):
    for url, relative in sources():
        path = folder / relative
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(url, path)
        if path.suffix == ".zip" and not (path.parent / path.stem).is_dir():
            with zipfile.ZipFile(path) as z:
                z.extractall(path.parent / path.stem)


def real(a):
    return a.dtype.names is None and a.dtype.kind in "iuf"


def first_image(a):
    """The image a reader should take from what ncempy returns, or None when there is no single real 2D image in it."""
    if not real(a):
        return None
    while a.ndim > 2 and a.shape[0] == 1:
        a = a[0]
    while a.ndim > 2 and a.shape[-1] == 1:
        a = a[..., 0]
    return a if a.ndim == 2 else None


def close(a, b):
    return bool(np.allclose(np.asarray(a, float), np.asarray(b, float), rtol=1e-6, atol=0))


def reference(path):
    """What ncempy reads: a list with, per image, dict(data, scale (x, y), units (x, y), note) or an error text; and a description."""
    kind = path.suffix.lower()
    if kind == ".ser":
        from ncempy.io import ser

        r = ser.serReader(str(path))
        a = r["data"]
        if "pixelSize" not in r:
            return [], f"ncempy reads spectra {a.shape}"
        mode = str((r.get("metadata") or {}).get("Mode []", "")).strip()
        while a.ndim > 2:  # a series: the reader takes the first image. ncempy lists the pixel size as stored: x, then y
            a = a[0]
        return [dict(data=a, scale=[float(v) for v in r["pixelSize"]], units=list(r["pixelUnit"]), mode=mode)], f"ncempy reads {r['data'].shape}"
    if kind == ".mrc":
        from ncempy.io import mrc

        r = mrc.mrcReader(str(path))
        a = r["data"]
        if a.ndim == 3 and a.shape[0] > 1:
            return [], f"ncempy reads a stack {a.shape}"
        return [dict(data=first_image(a), scale=[float(v) for v in r["pixelSize"]][::-1][:2], units=[r["pixelUnit"]] * 2)], f"ncempy reads {a.shape}"
    import h5py

    with h5py.File(path, "r") as h:
        is_velox = "Data" in h
    if is_velox:
        from ncempy.io import emdVelox

        found, seen = [], []
        with emdVelox.fileEMDVelox(str(path)) as v:
            for i, group in enumerate(v.list_data):
                if not real(group["Data"]):
                    seen.append("complex")
                    continue
                try:
                    a, m = v.get_dataset(i)
                except Exception as e:  # noqa: BLE001
                    found.append(f"ncempy fails with {type(e).__name__}: {e}")
                    continue
                seen.append(str(a.shape))
                # ncempy gives (width, height) and metres as nanometres; go back to the stored value for the comparison
                back = [1e-9 if u == "nm" else 1.0 for u in m["pixelUnit"]]
                units = ["m" if u == "nm" else u for u in m["pixelUnit"]]
                found.append(dict(data=a[:, :, 0] if a.ndim == 3 else a, scale=[m["pixelSize"][0] * back[0], m["pixelSize"][1] * back[1]], units=units))
        return found, "ncempy reads " + (", ".join(seen) or "no image")
    from ncempy.io import emd

    found, seen = [], []
    try:
        with emd.fileEMD(str(path)) as f:
            for i in range(len(f.list_emds)):
                try:
                    a, dims = f.get_emdgroup(i)
                except Exception as e:  # noqa: BLE001
                    seen.append(f"{type(e).__name__}")
                    continue
                seen.append(str(a.shape))
                image = first_image(a)
                if image is None:
                    continue
                keep = [d for d in dims if len(d[0]) > 1 or a.ndim == 2][-2:]
                step = [float(d[0][-1] - d[0][0]) / (len(d[0]) - 1) if len(d[0]) > 1 else 0.0 for d in keep]
                found.append(dict(data=image, scale=step[::-1], units=[str(d[2]) for d in keep][::-1]))
    except emd.NoEmdDataSets:
        pass
    return found, "ncempy reads " + (", ".join(seen) or "no data set")


def compare(mine, ref):
    """Empty text when one plane agrees with its reference, otherwise what differs."""
    wrong = []
    if ref["data"].shape != mine["data"].shape or not np.array_equal(ref["data"], mine["data"]):
        wrong.append(f"pixels {ref['data'].shape} against {mine['data'].shape}")
    if ref["data"].dtype != mine["data"].dtype:
        wrong.append(f"type {ref['data'].dtype} against {mine['data'].dtype}")
    if not close(ref["scale"], mine["axis_scale"]):
        wrong.append(f"scale {ref['scale']} against {mine['axis_scale']}")
    units, expected = list(mine["axis_units"]), list(ref["units"])
    if "mode" in ref:  # .ser: ncempy always says m; the unit here is told from the magnitude and checked against the .emi mode
        reciprocal = units == ["1/m", "1/m"]
        if not reciprocal and units != ["m", "m"]:
            wrong.append(f"units {units}")
        if ref["mode"].startswith("TEM") and reciprocal != ("Diffraction" in ref["mode"]):
            wrong.append(f"units {units} in mode {ref['mode']}")
    elif units != expected and not (not any(units) and not any(mine["axis_scale"])):
        wrong.append(f"units {expected} against {units}")
    for v, u, nm in zip(mine["axis_scale"], mine["axis_units"], (mine["dx_nm"], mine["dy_nm"])):
        plain = u.strip().strip("[]").replace("_", "")
        factor = {"m": 1e9, "nm": 1.0, "A": 0.1}.get(plain)
        want = v * factor if factor and v > 0 and v * factor <= 1e7 and not (plain == "A" and abs(v - 1) < 1e-6) else None
        if (want is None) != (nm is None) or (want is not None and not close(want, nm)):
            wrong.append(f"dx_nm {nm} for {v} {u}")
    return "; ".join(wrong)


def describe(planes):
    p = planes[0]
    size = "uncalibrated" if p["dx_nm"] is None else f"{p['dx_nm']:.6g} nm/px"
    more = f", {len(planes)} planes" if len(planes) > 1 else ""
    frame = f", {p['meta']['frame']}" if "frame" in p["meta"] else ""
    return f"{p['data'].shape[1]}x{p['data'].shape[0]} {p['data'].dtype}, {p['axis_scale'][0]:.6g} {p['axis_units'][0] or 'no unit'} ({size}){more}{frame}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--offline", action="store_true", help="check the files already in <data>/tem without downloading")
    args = ap.parse_args()
    folder = args.data if args.data.name == "tem" else args.data / "tem"
    folder.mkdir(parents=True, exist_ok=True)
    if not args.offline:
        fetch(folder)
    warnings.simplefilter("ignore")
    files = sorted(p for p in folder.rglob("*") if p.suffix.lower() in native_tem.EXTENSIONS)
    same = refused = different = unverified = 0
    for path in files:
        name = str(path.relative_to(folder))
        try:
            ref, seen = reference(path)
        except Exception as e:  # noqa: BLE001
            ref, seen = [f"ncempy fails with {type(e).__name__}: {e}"], "ncempy cannot read it"
        images = [r for r in ref if isinstance(r, dict) and r["data"] is not None]
        try:
            mine = native_tem.read(path.name, path.read_bytes())
        except Exception as e:  # noqa: BLE001
            reason = getattr(e, "detail", None)
            if reason is None or images:
                different += 1
                print(f"{name}: DIFFERENT refused ({reason or repr(e)}) but {seen}")
            else:
                refused += 1
                print(f"{name}: refused ({reason}) [{seen}]")
            continue
        if not ref:
            unverified += 1
            print(f"{name}: unverified, ncempy finds nothing to compare with [{seen}] {describe(mine)}")
            continue
        if len(mine) != len(ref):
            different += 1
            print(f"{name}: DIFFERENT {len(mine)} planes here, {len(ref)} in ncempy [{seen}]")
            continue
        failures = [r for r in ref if not isinstance(r, dict)]
        wrong = [f"plane {i + 1}: {w}" for i, (m, r) in enumerate(zip(mine, ref)) if isinstance(r, dict) and (w := compare(m, r))]
        if wrong:
            different += 1
            print(f"{name}: DIFFERENT {' | '.join(wrong)}")
        elif failures:
            unverified += 1
            print(f"{name}: unverified, {len(failures)} of {len(ref)} planes ({failures[0][:90]}) {describe(mine)}")
        else:
            same += 1
            note = " [1/m told from the magnitude, ncempy says m]" if path.suffix.lower() == ".ser" and mine[0]["axis_units"][0] == "1/m" else ""
            print(f"{name}: identical pixels, scale and units, {describe(mine)}{note}")
    print(f"{same} identical, {refused} refused, {different} different" + (f", {unverified} unverified" if unverified else "") + f", of {len(files)}")
    sys.exit(0 if different == 0 else 1)
