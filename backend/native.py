"""Native microscope files read without vendor software: Gatan DigitalMicrograph (.dm3, .dm4) and Gwyddion (.gwy).

Both readers are written from the published format descriptions and return plain arrays with physical scales.
They are cross-checked against ncempy and gwyfile on public sample files in tests that run when those packages are installed.
`planes` is the entry point for every native format, including the TEM and scanning-probe readers in native_tem.py and native_spm.py.
"""

import struct

import numpy as np
from fastapi import HTTPException

from imports import PLANE, SIDE

EXTENSIONS = (".dm3", ".dm4", ".gwy")
LIMIT = 4 * PLANE  # samples per plane that a reader decodes (an 8k camera frame); `planes` then averages blocks down to PLANE

# Length scale of one unit in nanometres. Reciprocal units are kept as text and never used as a pixel size.
LENGTH = {"m": 1e9, "mm": 1e6, "um": 1e3, "\u00b5m": 1e3, "\u03bcm": 1e3, "nm": 1.0, "pm": 1e-3, "A": 0.1, "\u00c5": 0.1, "\u212b": 0.1}


def fail(message):
    raise HTTPException(422, message)


# --- Gatan DigitalMicrograph -------------------------------------------------------------------------------------------

SIMPLE = {2: "i2", 3: "i4", 4: "u2", 5: "u4", 6: "f4", 7: "f8", 8: "u1", 9: "i1", 10: "u1", 11: "i8", 12: "u8"}


class DM:
    """Tag tree of a DM3 or DM4 file. Pixel data and arrays longer than 256 elements stay as (offset, dtype, count)."""

    def __init__(self, b):
        self.b = b
        self.at = 0
        self.version = self.big("I")
        if self.version not in (3, 4):
            fail("Not a DigitalMicrograph 3 or 4 file.")
        self.wide = "Q" if self.version == 4 else "I"
        self.big(self.wide)  # declared size: not trusted
        self.order = "<" if self.big("I") == 1 else ">"
        self.depth = 0
        self.root = self.group()

    def big(self, code):
        size = struct.calcsize(">" + code)
        if self.at + size > len(self.b):
            fail("The DigitalMicrograph file is truncated.")
        (value,) = struct.unpack_from(">" + code, self.b, self.at)
        self.at += size
        return value

    def group(self):
        self.depth += 1
        if self.depth > 64:
            fail("The DigitalMicrograph tag tree is nested too deeply.")
        self.at += 2  # sorted and open flags
        count = self.big(self.wide)
        if count > 1_000_000:
            fail("The DigitalMicrograph tag tree is not plausible.")
        named, listed = {}, []
        for _ in range(count):
            kind = self.big("B")
            name = self.b[self.at + 2 : self.at + 2 + self.big("H")].decode("latin-1")
            self.at += len(name)
            if self.version == 4:
                self.big("Q")  # byte length of the entry
            if kind == 20:
                value = self.group()
            elif kind == 21:
                value = self.data(name == "Data")
            else:
                break
            if name:
                named[name] = value
            else:
                listed.append(value)
        self.depth -= 1
        return named if named or not listed else listed

    def data(self, pixels=False):
        if self.b[self.at : self.at + 4] != b"%%%%":
            fail("The DigitalMicrograph tag tree is damaged.")
        self.at += 4
        info = [self.big(self.wide) for _ in range(self.big(self.wide))]
        if not info or len(info) > 100_000:
            fail("The DigitalMicrograph tag tree is damaged.")
        return self.value(info, pixels)

    def struct_type(self, info):
        """dtype of a struct described from info[0] == 15 on, and how many info words it used."""
        fields = info[2]
        return np.dtype([("f%d" % i, self.order + SIMPLE[info[4 + 2 * i]]) for i in range(fields)]), 3 + 2 * fields

    def value(self, info, pixels=False):
        kind = info[0]
        if kind in SIMPLE:
            return self.take(np.dtype(self.order + SIMPLE[kind]), 1)[0].item()
        if kind == 18:
            return self.take(np.dtype(self.order + "u2"), info[1]).astype("u2").tobytes().decode("utf-16-le", "replace")
        if kind == 15:
            dtype, _ = self.struct_type(info)
            return tuple(v.item() for v in self.take(dtype, 1)[0])
        if kind == 20:
            if info[1] in SIMPLE:
                dtype, count = np.dtype(self.order + SIMPLE[info[1]]), info[2]
            elif info[1] == 15:
                dtype, used = self.struct_type(info[1:])
                count = info[1 + used]
            else:
                fail("Unsupported DigitalMicrograph array type.")
            if self.at + dtype.itemsize * count > len(self.b):
                fail("The DigitalMicrograph file is truncated.")
            if count > 256 or pixels:
                lazy = (self.at, dtype, count)
                self.at += dtype.itemsize * count
                return lazy
            values = self.take(dtype, count)
            if dtype == np.dtype(self.order + "u2"):  # short arrays of UTF-16 units are text (names, units)
                return values.astype("<u2").tobytes().decode("utf-16-le", "replace")
            return values.tolist()
        fail("Unsupported DigitalMicrograph value type.")

    def take(self, dtype, count):
        if self.at + dtype.itemsize * count > len(self.b):
            fail("The DigitalMicrograph file is truncated.")
        values = np.frombuffer(self.b, dtype, count, self.at)
        self.at += dtype.itemsize * count
        return values


def text(value):
    return value if isinstance(value, str) else ""


def dm(b):
    tree = DM(b).root
    images = tree.get("ImageList") if isinstance(tree, dict) else None
    if not isinstance(images, list):
        fail("No image found in the DigitalMicrograph file.")
    planes = []
    for entry in images:
        d = entry.get("ImageData") if isinstance(entry, dict) else None
        if not isinstance(d, dict) or not isinstance(d.get("Data"), tuple) or not isinstance(d.get("Dimensions"), list):
            continue
        offset, dtype, count = d["Data"]
        dims = [int(n) for n in d["Dimensions"]]
        if dtype.names or dtype.kind not in "iuf" or len(dims) != 2 or dims[0] * dims[1] != count or d.get("DataType") == 23:
            continue  # colour (including the packed RGBA display thumbnail), complex, spectra and stacks are not single planes
        if count > LIMIT:
            fail("The DigitalMicrograph image exceeds 67 megapixels.")
        cal = d.get("Calibrations") if isinstance(d.get("Calibrations"), dict) else {}
        axes = [a for a in cal.get("Dimension", []) if isinstance(a, dict)] if isinstance(cal.get("Dimension"), list) else []
        scale = [float(a.get("Scale", 0) or 0) for a in axes[:2]] + [0.0, 0.0]
        units = [text(a.get("Units")) for a in axes[:2]] + ["", ""]
        tags = entry.get("ImageTags") if isinstance(entry.get("ImageTags"), dict) else {}
        scope = tags.get("Microscope Info") if isinstance(tags.get("Microscope Info"), dict) else {}
        meta = {}
        if isinstance(scope.get("Voltage"), (int, float)) and scope["Voltage"] > 0:
            meta["voltage"] = f"{scope['Voltage'] / 1000:g} kV"
        if isinstance(scope.get("Indicated Magnification"), (int, float)) and scope["Indicated Magnification"] > 0:
            meta["magnification"] = f"{scope['Indicated Magnification']:g} x"
        planes.append(
            dict(
                title=text(entry.get("Name")) or "image",
                data=np.frombuffer(b, dtype, count, offset).reshape(dims[1], dims[0]),
                dx_nm=scale[0] * LENGTH[units[0]] if units[0] in LENGTH and scale[0] > 0 else None,
                dy_nm=scale[1] * LENGTH[units[1]] if units[1] in LENGTH and scale[1] > 0 else None,
                axis_scale=scale[:2],
                axis_units=units[:2],
                z_unit=text((cal.get("Brightness") or {}).get("Units")) if isinstance(cal.get("Brightness"), dict) else "",
                meta=meta,
            )
        )
    if not planes:
        fail("The DigitalMicrograph file holds no single grayscale image. Spectra, stacks and colour images are not read: export those as TIFF.")
    return planes[:1]


# --- Gwyddion ------------------------------------------------------------------------------------------------------------


class Gwy:
    """GwyContainer serialisation: named components of typed values, objects nested by byte length."""

    def __init__(self, b):
        if b[:4] != b"GWYP":
            fail("Not a Gwyddion file (version 2 container expected).")
        self.b = b
        self.at = 4
        self.depth = 0
        name, self.root = self.object()
        if name != "GwyContainer":
            fail("The Gwyddion file does not start with a data container.")

    def cstring(self):
        end = self.b.find(b"\0", self.at)
        if end < 0:
            fail("The Gwyddion file is truncated.")
        s = self.b[self.at : end].decode("utf-8", "replace")
        self.at = end + 1
        return s

    def take(self, code, count=1):
        dtype = np.dtype("<" + code)
        if count > len(self.b) or self.at + dtype.itemsize * count > len(self.b):
            fail("The Gwyddion file is truncated.")
        values = np.frombuffer(self.b, dtype, count, self.at)
        self.at += dtype.itemsize * count
        return values

    def object(self):
        self.depth += 1
        if self.depth > 32:
            fail("The Gwyddion file is nested too deeply.")
        name = self.cstring()
        end = self.at + 4 + int(self.take("u4")[0])
        if end > len(self.b):
            fail("The Gwyddion file is truncated.")
        items = {}
        while self.at < end:
            key = self.cstring()
            kind = chr(self.take("u1")[0])
            if kind == "o":
                items[key] = self.object()
            elif kind == "s":
                items[key] = self.cstring()
            elif kind in "bc":
                items[key] = int(self.take("u1")[0])
            elif kind in "iqd":
                items[key] = self.take(dict(i="i4", q="i8", d="f8")[kind])[0].item()
            elif kind in "CIQD":
                items[key] = self.take(dict(C="u1", I="i4", Q="i8", D="f8")[kind], int(self.take("u4")[0]))
            elif kind == "S":
                items[key] = [self.cstring() for _ in range(int(self.take("u4")[0]))]
            elif kind == "O":
                items[key] = [self.object() for _ in range(int(self.take("u4")[0]))]
            else:
                fail("Unsupported value type in the Gwyddion file.")
        self.at = end
        self.depth -= 1
        return name, items


def gwy(b):
    root = Gwy(b).root
    planes = []
    for key, value in root.items():
        parts = key.split("/")
        if len(parts) != 3 or parts[2] != "data" or not parts[1].isdigit() or not isinstance(value, tuple) or value[0] != "GwyDataField":
            continue
        f = value[1]
        xres, yres = int(f.get("xres", 0)), int(f.get("yres", 0))
        data = f.get("data")
        if xres < 1 or yres < 1 or not isinstance(data, np.ndarray) or data.size != xres * yres:
            continue
        if data.size > LIMIT:
            fail("A Gwyddion channel exceeds 67 megapixels.")
        unit = lambda k: f[k][1].get("unitstr", "") if isinstance(f.get(k), tuple) else ""  # noqa: E731
        lateral, height = unit("si_unit_xy"), unit("si_unit_z")
        k = LENGTH.get(lateral) if lateral != "A" else None  # a Gwyddion unit A is the ampere (the angstrom is written with its ring)
        a = data.reshape(yres, xres)
        if height in LENGTH and height != "A":  # a current image stays in amperes and is never presented as a height
            a, height = a * LENGTH[height], "nm"  # heights stored in metres become nanometres
        planes.append(
            dict(
                title=root.get(f"/{parts[1]}/data/title") if isinstance(root.get(f"/{parts[1]}/data/title"), str) else "channel " + parts[1],
                data=a,
                dx_nm=float(f["xreal"]) / xres * k if k and f.get("xreal", 0) > 0 else None,
                dy_nm=float(f["yreal"]) / yres * k if k and f.get("yreal", 0) > 0 else None,
                axis_scale=[float(f.get("xreal", 0)) / xres, float(f.get("yreal", 0)) / yres],
                axis_units=[lateral, lateral],
                z_unit=height,
                meta={},
                order=int(parts[1]),
            )
        )
    if not planes:
        fail("The Gwyddion file holds no image channel.")
    return sorted(planes, key=lambda p: p["order"])[:16]


def read(name, b):
    """Planes of a native file: title, data, dx_nm, dy_nm (None when not a length), axis_scale, axis_units, z_unit, meta."""
    try:
        return gwy(b) if name.lower().endswith(".gwy") else dm(b)
    except (struct.error, ValueError, KeyError, IndexError, TypeError, OverflowError, UnicodeError) as e:
        fail("Could not read the native file: " + str(e)[:120])


def reader(name):
    """The function that reads this native microscope file, or None for every other file."""
    low = name.lower()
    if low.endswith(EXTENSIONS):
        return read
    import native_spm
    import native_tem

    if low.endswith(native_tem.EXTENSIONS):
        return native_tem.read
    if native_spm.matches(low):
        return native_spm.read
    return None


def fit(a):
    """Average k x k blocks with the smallest k that brings a plane within the analysis ceiling. Returns the plane and k."""
    h, w = a.shape
    k = 1
    while max(h // k, w // k) > SIDE or (h // k) * (w // k) > PLANE:
        k += 1
    if k == 1:
        return a, 1
    h, w = h // k * k, w // k * k
    return a[:h, :w].reshape(h // k, k, w // k, k).mean((1, 3), dtype=np.float64).astype(np.float32), k


def planes(name, b):
    """Planes of any supported native file, each within the analysis ceiling.

    `binned` is the block size averaged (1: untouched). `dx_nm` and `dy_nm` describe the returned pixels; `axis_scale` stays as stored in the file.
    """
    opened = reader(name)
    if opened is None:
        fail(f"No native reader for a file named '{name[-60:]}'. Export the image from the instrument software as TIFF, or see the list of native formats in the manual.")
    out = opened(name, b)
    for p in out:
        p["data"], k = fit(p["data"])
        p["binned"] = k
        p["dx_nm"], p["dy_nm"] = (v * k if v else v for v in (p["dx_nm"], p["dy_nm"]))
    return out
