"""TEM files read without vendor software: FEI/TIA series (.ser), MRC2014 (.mrc) and EMD (.emd, Velox and Berkeley).

The readers are written from the published format descriptions (the TIA series layout documented by C. Boothroyd,
the MRC2014 standard of the CCP-EM, the Thermo Fisher EPU extended header description and the Berkeley EMD specification)
and return single 2D grayscale planes with physical scales. They are cross-checked against ncempy on public sample files
in tests that run when that package is installed. Only numpy is needed, and h5py for .emd.

Choices that are worth knowing:
  * TIA writes the bottom row of an image first, so .ser rows are reversed to put row 0 at the top, as TIA shows it
    (ncempy and RosettaSciIO do the same). MRC and EMD rows are returned in file order, as ncempy and mrcfile do;
    viewers that follow the IMOD convention draw the first MRC row at the bottom.
  * A .ser file stores no unit for the image axes (the unit lives in the .emi file). The step is in metres for an image
    and in 1/m for a diffraction pattern, and the two differ by many orders of magnitude, so the unit is told from the
    magnitude and that is said in meta.
  * An MRC pixel size of zero, of exactly 1 A (the value writers fill in when nothing is known), negative or beyond
    1 cm is reported as uncalibrated.
  * Berkeley EMD data are returned as stored, first axis down the rows, as ncempy does, except when the file itself
    names the first axis x and the second y (Prismatic does): then the image is transposed and meta says so.
    RosettaSciIO always transposes, so files written by HyperSpy with unnamed axes come out transposed against it.
  * .emd files are opened in a helper process (ISOLATE), because the HDF5 library can loop for ever or crash on a file
    that is damaged inside. That costs about a third of a second per file.
  * Series, stacks of frames: .ser and Velox give the first image and say so in meta. MRC and Berkeley EMD files with
    more than one section are refused, because a section there may equally be a frame, a tilt or a slice of a volume.
"""

import io
import json
import math
import struct
import subprocess
import sys
from datetime import datetime, timezone

import numpy as np
from fastapi import HTTPException

from native import LENGTH, LIMIT, fail

EXTENSIONS = (".ser", ".mrc", ".emd")
PLANES = 16  # most planes taken from one file, as for Gwyddion channels
MAX_NM = 1e7  # 1 cm per pixel: a larger step is not a pixel size (reciprocal data labelled as a length, or an empty header)


def number(value):
    """A finite float from a header or JSON value, or None."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def length_nm(scale, unit):
    """Nanometres per pixel when the unit is a length and the step is positive and below 1 cm, otherwise None."""
    nm = scale * LENGTH[unit] if unit in LENGTH and scale is not None and scale > 0 else None
    return nm if nm is not None and nm <= MAX_NM else None


def stamp(seconds):
    """Unix time as ISO text, or None when it is not a plausible acquisition time."""
    if not isinstance(seconds, (int, float)) or not 315532800 <= seconds < 4102444800:  # 1980 to 2100
        return None
    return datetime.fromtimestamp(int(seconds), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def too_large(what):
    fail(f"{what} exceeds {round(LIMIT / 1e6)} megapixels.")


def unique(planes):
    """Titles are used in file names downstream, so each plane of a file gets its own."""
    seen = {}
    for p in planes:
        p["title"] = (p["title"] or "image").strip()[:40] or "image"
        seen[p["title"]] = seen.get(p["title"], 0) + 1
        if seen[p["title"]] > 1:
            p["title"] = f"{p['title'][:36]} {seen[p['title']]}"
    return planes


# --- FEI / TIA series ----------------------------------------------------------------------------------------------------

SER_TYPES = {1: "u1", 2: "u2", 3: "u4", 4: "i1", 5: "i2", 6: "i4", 7: "f4", 8: "f8"}
SER_COMPLEX = (9, 10)
RECIPROCAL_FROM = 1.0  # a step of one or more per pixel cannot be metres in a microscope: it is 1/m


def ser(b):
    def take(code, at):
        if at < 0 or at + struct.calcsize("<" + code) > len(b):
            fail("The TIA series file is truncated.")
        return struct.unpack_from("<" + code, b, at)

    order, series, version = take("HHH", 0)
    if order != 0x4949 or series != 0x0197:
        fail("Not a TIA series (.ser) file.")
    if version not in (0x0210, 0x0220):
        fail("Unsupported TIA series version.")
    wide = "Q" if version == 0x0220 else "I"
    kind, tag_kind, total, valid = take("IIII", 6)
    (table,) = take(wide, 22)
    if kind == 0x4120:
        fail("The TIA series holds spectra, not an image. Only 2D images are read.")
    if kind != 0x4122:
        fail("The TIA series holds an unknown kind of data.")
    if total < 1 or valid < 1:
        fail("The TIA series holds no image.")
    step = struct.calcsize("<" + wide)
    if table + 2 * step * total > len(b):
        fail("The TIA series file is truncated.")
    (at,) = take(wide, table)
    _, sx, _, _, sy, _, code, nx, ny = take("ddiddihii", at)
    at += 50
    if code in SER_COMPLEX:
        fail("The TIA series holds complex data, which is not read as an image.")
    if code not in SER_TYPES:
        fail("The TIA series uses an unknown pixel type.")
    if nx < 1 or ny < 1:
        fail("The TIA series image has no pixels.")
    if nx * ny > LIMIT:
        too_large("The TIA series image")
    dtype = np.dtype("<" + SER_TYPES[code])
    if at + nx * ny * dtype.itemsize > len(b):
        fail("The TIA series file is truncated.")
    scale = [v if v is not None else 0.0 for v in (number(sx), number(sy))]
    units = ["" if v <= 0 else "1/m" if v >= RECIPROCAL_FROM else "m" for v in scale]
    meta = {"calibration": "unit told from the size of the step: the .ser file stores none"} if any(units) else {}
    if valid > 1:
        meta["frame"] = f"first of {valid}"
    (tag_at,) = take(wide, table + step * total)
    if tag_kind in (0x4152, 0x4142) and 0 < tag_at <= len(b) - 8:
        when = stamp(take("I", tag_at + 4)[0])  # the tag is its type in four bytes, then the time in seconds
        if when:
            meta["acquired"] = when
    return [
        dict(
            title="image",
            data=np.frombuffer(b, dtype, nx * ny, at).reshape(ny, nx)[::-1],  # stored bottom row first
            dx_nm=length_nm(scale[0], units[0]),
            dy_nm=length_nm(scale[1], units[1]),
            axis_scale=tuple(scale),
            axis_units=tuple(units),
            z_unit="counts" if dtype.kind in "iu" else "",
            meta=meta,
        )
    ]


# --- MRC2014 -------------------------------------------------------------------------------------------------------------

MRC_TYPES = {0: "i1", 1: "i2", 2: "f4", 6: "u2"}
MRC_OTHER = {3: "complex", 4: "complex", 12: "half precision", 16: "colour", 101: "4-bit"}
IMOD = 1146047817  # stamp of files written by IMOD, where a flag tells whether bytes are signed


def cstring(raw):
    return raw.split(b"\0")[0].decode("latin-1", "replace").strip()


def fei_header(b, at, size, order):
    """Microscope, voltage, magnification and exposure of the first image from the Thermo Fisher extended header.

    The camera name of that header is not used: Velox fills it in for scanned images too.
    """
    meta = {}
    if size < 451 or at + 451 > len(b):
        return meta
    (declared,) = struct.unpack_from(order + "i", b, at)
    if declared < 451:
        return meta
    f8 = lambda off: number(struct.unpack_from(order + "d", b, at + off)[0])  # noqa: E731
    scope = cstring(b[at + 20 : at + 36])
    volts, magnification, exposure = f8(84), f8(289), f8(419)
    if scope.isprintable() and scope:
        meta["microscope"] = scope
    if volts and 1e3 <= volts <= 5e6:
        meta["voltage"] = f"{volts / 1000:g} kV"
    if magnification and 1 <= magnification <= 1e8:
        meta["magnification"] = f"{magnification:.0f} x"
    if exposure and 0 < exposure <= 1e5:
        meta["exposure"] = f"{exposure:g} s"
    return meta


def mrc(b):
    if len(b) < 1024:
        fail("The MRC file is truncated: the header is incomplete.")
    stamp_ = b[212:214]
    orders = ["<", ">"] if stamp_ in (b"\x44\x44", b"\x44\x41", b"\x44\x00") else [">", "<"] if stamp_ == b"\x11\x11" else ["<", ">"]
    for order in orders:
        nx, ny, nz, mode = struct.unpack_from(order + "4i", b, 0)
        if 0 < nx <= 1 << 24 and 0 < ny <= 1 << 24 and 0 < nz <= 1 << 24 and (mode in MRC_TYPES or mode in MRC_OTHER):
            break
    else:
        fail("Not an MRC file: the header holds no plausible image size and mode.")
    if b[208:212] not in (b"MAP ", b"MAP\0", b"\0\0\0\0"):
        fail("Not an MRC file: the MAP marker is missing.")
    if mode in MRC_OTHER:
        fail(f"The MRC file holds {MRC_OTHER[mode]} data (mode {mode}). Modes 0, 1, 2 and 6 are read.")
    grid = struct.unpack_from(order + "3i", b, 28)
    cell = struct.unpack_from(order + "3f", b, 40)
    axes = struct.unpack_from(order + "3i", b, 64)
    (extended,) = struct.unpack_from(order + "i", b, 92)
    if sorted(axes) != [1, 2, 3]:
        axes = (1, 2, 3)  # old writers leave the axis order empty
    if tuple(axes) != (1, 2, 3):
        fail("The MRC file uses an unusual axis order (columns are not along X). Only the standard order is read.")
    if nz > 1:
        fail(f"The MRC file holds {nz} sections (a stack or a volume). Only single images are read: save one section.")
    if nx * ny > LIMIT:
        too_large("The MRC image")
    if extended < 0 or 1024 + extended > len(b):
        fail("The MRC file is truncated: the extended header is incomplete.")
    dtype = np.dtype(order + MRC_TYPES[mode])
    imod_stamp, imod_flags = struct.unpack_from(order + "ii", b, 152)
    if mode == 0 and imod_stamp == IMOD and not imod_flags & 1:
        dtype = np.dtype("u1")  # IMOD wrote unsigned bytes unless it set the signed flag
    at = 1024 + extended
    if at + nx * ny * dtype.itemsize > len(b):
        fail("The MRC file is truncated: the image is incomplete.")
    scale, notes = [], []
    for axis in axes[:2]:
        size, count = number(cell[axis - 1]), grid[axis - 1]
        scale.append(size / count if size is not None and count > 0 else 0.0)
    real = [0 < v <= MAX_NM / LENGTH["A"] and abs(v - 1) > 1e-6 for v in scale]
    if not all(real):
        notes = ["pixel size of 1 A is the default of the writer, not a measurement" if abs(v - 1) <= 1e-6 else "no usable pixel size in the header" for v, ok in zip(scale, real) if not ok]
    meta = {"calibration": notes[0]} if notes else {}
    kind = b[104:108]
    if kind in (b"FEI1", b"FEI2"):
        meta.update(fei_header(b, 1024, extended, order))
    (labels,) = struct.unpack_from(order + "i", b, 220)
    label = cstring(b[224:304]) if 0 < labels <= 10 else ""
    if label and label.isprintable():
        meta["label"] = label
    return [
        dict(
            title="image",
            data=np.frombuffer(b, dtype, nx * ny, at).reshape(ny, nx),
            dx_nm=scale[0] * LENGTH["A"] if real[0] else None,
            dy_nm=scale[1] * LENGTH["A"] if real[1] else None,
            axis_scale=tuple(scale),
            axis_units=("A", "A"),
            z_unit="counts" if dtype.kind in "iu" else "",
            meta=meta,
        )
    ]


# --- EMD: Thermo Fisher Velox and Berkeley / NCEM ------------------------------------------------------------------------

TEXT_LIMIT = 4_000_000  # bytes of JSON read for one image


def h5text(ds, column=0):
    """Text of a Velox dataset: a zero padded byte column, or one variable length string."""
    if ds.dtype.kind == "O" or ds.dtype.kind in "SU":
        if ds.size < 1 or ds.size > 64:
            return ""
        raw = ds[()].ravel()[0]
        return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    if ds.dtype != np.uint8 or ds.ndim not in (1, 2) or ds.shape[0] > TEXT_LIMIT:
        return ""
    raw = ds[:, column] if ds.ndim == 2 else ds[()]
    return raw.tobytes().split(b"\0")[0].decode("utf-8", "replace")


def h5json(ds, column=0):
    try:
        value = json.loads(h5text(ds, column))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def branch(d, *keys):
    """Nested dictionary lookup that never raises."""
    for k in keys:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def velox_titles(h, h5py):
    """Names the user saw in Velox for each image: /Data/Image/<id> -> title."""
    titles = {}
    for base in ("Presentation/Displays/ImageDisplay", "Displays/ImageDisplay"):
        group = h.get(base)
        if not isinstance(group, h5py.Group):
            continue
        for n, key in enumerate(group):
            if n >= 256:
                break
            item = group.get(key)
            if not isinstance(item, h5py.Dataset):
                continue
            d = h5json(item)
            path, title = d.get("dataPath"), d.get("title") or branch(d, "display", "label")
            if not isinstance(path, str) and isinstance(d.get("data"), str):  # newer files point to a shared reference
                ref = h.get(d["data"])
                path = h5json(ref).get("dataPath") if isinstance(ref, h5py.Dataset) else None
            if isinstance(path, str) and isinstance(title, str) and title.strip():
                titles.setdefault(path.rstrip("/").rsplit("/", 1)[-1], title.strip())
    return titles


def velox_meta(m, frames):
    meta = {}
    scope = " ".join(dict.fromkeys(s for s in (branch(m, "Instrument", "InstrumentClass"), branch(m, "Instrument", "InstrumentModel")) if isinstance(s, str) and s))
    if scope:
        meta["microscope"] = scope
    volts = number(branch(m, "Optics", "AccelerationVoltage"))
    if volts and volts > 0:
        meta["voltage"] = f"{volts / 1000:g} kV"
    magnification = number(branch(m, "Optics", "NominalMagnification"))
    if magnification and magnification > 0:
        meta["magnification"] = f"{magnification:.0f} x"
    detector = branch(m, "BinaryResult", "Detector")
    if isinstance(detector, str) and detector:
        meta["detector"] = detector
        for d in (m.get("Detectors") or {}).values() if isinstance(m.get("Detectors"), dict) else []:
            exposure = number(d.get("ExposureTime")) if isinstance(d, dict) and d.get("DetectorName") == detector else None
            if exposure and exposure > 0:
                meta["exposure"] = f"{exposure:g} s"
    dwell = number(branch(m, "Scan", "DwellTime"))
    if dwell and dwell > 0 and "exposure" not in meta:
        meta["dwell_time"] = f"{dwell * 1e6:g} us"
    when = stamp(number(branch(m, "Acquisition", "AcquisitionStartDatetime", "DateTime")))
    if when:
        meta["acquired"] = when
    if frames > 1:
        meta["frame"] = f"first of {frames}"
    return meta


def velox(h, h5py):
    images = h.get("Data/Image")
    if not isinstance(images, h5py.Group) or not len(images):
        other = [k for k in h["Data"] if k != "Image"] if isinstance(h.get("Data"), h5py.Group) else []
        fail("The Velox file holds no image" + (", only " + ", ".join(sorted(other)[:4]) + "." if other else "."))
    titles, planes, skipped = velox_titles(h, h5py), [], set()
    for key in images:
        g = images.get(key)
        ds = g.get("Data") if isinstance(g, h5py.Group) else None
        if not isinstance(ds, h5py.Dataset) or ds.ndim not in (2, 3):
            continue
        if ds.dtype.names or ds.dtype.kind not in "iuf":
            skipped.add("complex")  # Fourier transforms and DPC vectors are pairs of numbers per pixel
            continue
        rows, columns = ds.shape[:2]
        frames = ds.shape[2] if ds.ndim == 3 else 1
        if rows < 1 or columns < 1 or frames < 1:
            continue
        if rows * columns > LIMIT or (ds.chunks and int(np.prod(ds.chunks, dtype=np.int64)) > 4 * LIMIT):
            too_large("A Velox image")
        m = h5json(g["Metadata"]) if isinstance(g.get("Metadata"), h5py.Dataset) else {}
        size = branch(m, "BinaryResult", "PixelSize")
        scale = [number(branch(size, k)) or 0.0 for k in ("width", "height")]
        units = [u if isinstance(u, str) and s > 0 else "" for u, s in zip((branch(m, "BinaryResult", "PixelUnitX"), branch(m, "BinaryResult", "PixelUnitY")), scale)]
        planes.append(
            dict(
                title=titles.get(key) or (branch(m, "BinaryResult", "Detector") if isinstance(branch(m, "BinaryResult", "Detector"), str) else "") or "image",
                data=np.ascontiguousarray(ds[:, :, 0] if ds.ndim == 3 else ds[()]),
                dx_nm=length_nm(scale[0], units[0]),
                dy_nm=length_nm(scale[1], units[1]),
                axis_scale=tuple(scale),
                axis_units=tuple(units),
                z_unit="counts" if ds.dtype.kind in "iu" else "",
                meta=velox_meta(m, frames),
            )
        )
        if len(planes) == PLANES:
            break
    if not planes:
        fail("The Velox file holds no single grayscale image" + (": its images are complex (Fourier transform or DPC vector)." if skipped else "."))
    return unique(planes)


EMD_DATA = ("data", "realslice", "diffractionslice")  # the second and third are the names used by Prismatic and py4DSTEM


def emd_text(raw):
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw) if raw is not None else ""


def emd_unit(raw):
    """Unit of a Berkeley EMD axis as stored, and the same without its bracket notation ('[n_m]' and 'n_m' are nm)."""
    stored = emd_text(raw)
    return stored, stored.strip().strip("[]").replace("_", "")


def emd_axis_letter(axis):
    """'x' or 'y' when the axis is named so ('X', 'y', 'R_x'), otherwise ''."""
    name = emd_text(axis.attrs.get("name")).strip().lower() if axis is not None else ""
    return name[-1] if name in ("x", "y") or name[-2:] in ("_x", "_y", " x", " y") else ""


def berkeley_meta(h, h5py):
    """Microscope, voltage and magnification from the free-form attributes of the microscope group."""
    group, meta = h.get("microscope"), {}
    if not isinstance(group, h5py.Group) or len(group.attrs) > 512:
        return meta
    attrs = {str(k).lower(): v.decode("utf-8", "replace") if isinstance(v, bytes) else v for k, v in group.attrs.items()}
    name = attrs.get("name")
    if isinstance(name, str) and name.strip() and name.isprintable():
        meta["microscope"] = name.strip()[:60]
    volts = number(attrs.get("high tension")) or number(attrs.get("acceleratingvoltage"))
    if volts and 1e3 <= volts <= 5e6:
        meta["voltage"] = f"{volts / 1000:g} kV"
    magnification = number(attrs.get("magnification"))
    if magnification and 1 <= magnification <= 1e8:
        meta["magnification"] = f"{magnification:.0f} x"
    return meta


def berkeley(h, h5py):
    found, other = [], []

    def image_axes(ds):
        """The two axes of an image: a 2D data set, or one whose leading and trailing axes of length one are dropped."""
        if ds.dtype.names or ds.dtype.kind not in "iuf" or not 2 <= ds.ndim <= 4:
            return None
        axes = list(range(ds.ndim))
        while len(axes) > 2 and ds.shape[axes[0]] == 1:
            axes.pop(0)
        while len(axes) > 2 and ds.shape[axes[-1]] == 1:
            axes.pop()
        return axes if len(axes) == 2 and ds.shape[axes[0]] >= 1 and ds.shape[axes[1]] >= 1 else None

    def walk(group, depth):
        if depth > 8 or len(found) + len(other) > 256:
            return
        for n, key in enumerate(group):
            item = group.get(key) if n < 4096 else None
            if not isinstance(item, h5py.Group):
                continue
            ds = next((d for d in (item.get(n) for n in EMD_DATA) if isinstance(d, h5py.Dataset)), None)
            marker = item.attrs.get("emd_group_type")
            marker = marker.decode("ascii", "replace") if isinstance(marker, bytes) else marker
            if isinstance(ds, h5py.Dataset) and isinstance(marker, (int, np.integer, str)) and str(marker).strip() == "1":
                axes = image_axes(ds)
                (found if axes else other).append((key, item, ds, axes))
            else:
                walk(item, depth + 1)

    walk(h, 0)
    if not found:
        shapes = ", ".join("x".join(str(n) for n in ds.shape) for _, _, ds, _ in other[:3])
        fail("The EMD file holds no single grayscale image" + (f": its data are {shapes} (spectra, stacks and complex data are not read)." if other else "."))
    planes, common = [], berkeley_meta(h, h5py)
    for key, group, ds, axes in found[:PLANES]:
        if ds.size > LIMIT or (ds.chunks and int(np.prod(ds.chunks, dtype=np.int64)) > 4 * LIMIT):
            too_large("An EMD image")
        scale, stored, plain = [], [], []
        dims = [group.get(f"dim{index + 1}") for index in axes]
        dims = [d if isinstance(d, h5py.Dataset) else None for d in dims]
        # The later axis runs along a row (x) and the earlier one down the rows (y), unless the file names them the other way.
        turned = [emd_axis_letter(d) for d in dims] == ["x", "y"]
        for index, axis in zip(axes if turned else axes[::-1], dims if turned else dims[::-1]):
            ok = isinstance(axis, h5py.Dataset) and axis.ndim == 1 and axis.dtype.kind in "iuf" and 2 <= axis.size <= max(ds.shape[index], 2)
            values = axis[()].astype(float) if ok else None
            scale.append(number((values[-1] - values[0]) / (values.size - 1)) or 0.0 if ok else 0.0)
            unit = emd_unit(axis.attrs.get("units") if isinstance(axis, h5py.Dataset) else None)
            stored.append(unit[0])
            plain.append(unit[1])
        size = [length_nm(scale[0], plain[0]), length_nm(scale[1], plain[1])]
        image = np.ascontiguousarray(ds[()]).reshape(ds.shape[axes[0]], ds.shape[axes[1]])
        meta = dict(common)
        if turned:
            meta["orientation"] = "transposed: the file names its first axis x and its second y"
        if any(u in LENGTH and v > 0 and nm is None for u, v, nm in zip(plain, scale, size)):
            meta["calibration"] = "the step is too large for a pixel size: probably reciprocal data labelled as a length"
        planes.append(
            dict(
                title="image" if key in ("__unnamed__", "data") else str(key),
                data=image.T if turned else image,
                dx_nm=size[0],
                dy_nm=size[1],
                axis_scale=tuple(scale),
                axis_units=tuple(stored),
                z_unit="counts" if ds.dtype.kind in "iu" else "",
                meta=meta,
            )
        )
    return unique(planes)


ISOLATE = True  # open .emd files in a helper process (see `emd`); False reads them in this process
SECONDS = 120  # time the helper process gets for one file
UNAVAILABLE = 97  # exit code of a helper process that could not load this module
WORKER = f"""import json, sys
sys.path[:] = json.loads(sys.argv[1])
try:
    import native_tem
except Exception:
    sys.exit({UNAVAILABLE})
native_tem.worker()"""
PARSE = (struct.error, ValueError, KeyError, IndexError, TypeError, OverflowError, UnicodeError, AttributeError, MemoryError)


def emd_here(b):
    """Planes of an EMD file, read in this process."""
    import h5py

    try:
        with h5py.File(io.BytesIO(b), "r") as h:
            return velox(h, h5py) if isinstance(h.get("Data"), h5py.Group) else berkeley(h, h5py)
    except (OSError, RuntimeError) as e:
        fail("The EMD file is damaged or truncated: " + str(e)[:120])


def worker():
    """The helper process: the file arrives on standard input; a JSON description, then the pixels, leave on standard output."""
    global LIMIT
    LIMIT = int(sys.argv[2])
    planes = []
    try:
        planes = emd_here(sys.stdin.buffer.read())
        head = {"planes": [{**{k: v for k, v in p.items() if k != "data"}, "dtype": p["data"].dtype.str, "shape": p["data"].shape} for p in planes]}
    except HTTPException as e:
        head = {"refused": str(e.detail)}
    except PARSE as e:
        head = {"refused": "Could not read the TEM file: " + str(e)[:120]}
    text = json.dumps(head).encode()
    sys.stdout.buffer.write(struct.pack("<Q", len(text)) + text)
    for p in planes:
        sys.stdout.buffer.write(np.ascontiguousarray(p["data"]).tobytes())
    sys.stdout.buffer.flush()


def emd_apart(b):
    """Planes of an EMD file, read by a helper process, so that a hang or a crash of the HDF5 library ends as a refusal."""
    try:
        done = subprocess.run([sys.executable, "-c", WORKER, json.dumps(sys.path), str(LIMIT)], input=b, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=SECONDS)
    except subprocess.TimeoutExpired:
        fail("The EMD file is damaged: the HDF5 library did not finish reading it.")
    except OSError:
        return emd_here(b)  # no process can be started here
    if done.returncode == UNAVAILABLE:
        return emd_here(b)
    out, damaged = done.stdout, "The EMD file is damaged: reading it stopped unexpectedly."
    if done.returncode != 0 or len(out) < 8:
        fail(damaged)
    try:
        (size,) = struct.unpack_from("<Q", out)
        if size > len(out) - 8:
            fail(damaged)
        head, at, planes = json.loads(out[8 : 8 + size]), 8 + size, []
        if "refused" in head:
            fail(str(head["refused"]))
        for p in head["planes"]:
            dtype, (rows, columns) = np.dtype(p["dtype"]), p["shape"]
            if dtype.kind not in "iuf" or rows < 1 or columns < 1 or rows * columns > LIMIT or at + rows * columns * dtype.itemsize > len(out):
                fail(damaged)
            data = np.frombuffer(out, dtype, rows * columns, at).reshape(rows, columns)
            at += data.nbytes
            planes.append(
                dict(title=p["title"], data=data, dx_nm=p["dx_nm"], dy_nm=p["dy_nm"], axis_scale=tuple(p["axis_scale"]), axis_units=tuple(p["axis_units"]), z_unit=p["z_unit"], meta=p["meta"])
            )
    except PARSE:
        fail(damaged)
    return planes


def emd(b):
    """Planes of an EMD file.

    The HDF5 library trusts the file: random damage inside one (not a plain truncation, which it reports) can make it loop
    for ever or crash the process, and neither can be caught here. So the file is opened in a short-lived helper process.
    """
    if b[:8] != b"\x89HDF\r\n\x1a\n":
        fail("Not an EMD file: it is not an HDF5 container.")
    try:
        import h5py  # noqa: F401
    except ImportError:
        fail("Reading .emd files needs the h5py package, which is not installed: pip install h5py")
    apart = ISOLATE and sys.executable and not getattr(sys, "frozen", False)
    return emd_apart(b) if apart else emd_here(b)


def read(name, b):
    """Planes of a TEM file: title, data, dx_nm, dy_nm (None when not a length), axis_scale, axis_units, z_unit, meta."""
    lower = name.lower()
    try:
        if lower.endswith(".ser"):
            return ser(b)
        if lower.endswith(".mrc"):
            return mrc(b)
        if lower.endswith(".emd"):
            return emd(b)
        fail("Unknown TEM file type.")
    except PARSE as e:
        fail("Could not read the TEM file: " + str(e)[:120])
