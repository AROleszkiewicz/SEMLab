"""AFM and SPM files read without vendor software: Bruker/Veeco Nanoscope (.spm, .000 to .999), Igor binary waves (.ibw),
Nanonis scans (.sxm) and ISO 28600 text files (.spm).

The Nanoscope and Igor readers are written from the published format descriptions (the file format appendix of the Nanoscope user guide and
WaveMetrics technical note TN003) and return one plane per channel with physical scales, in the conventions of native.py.
They are cross-checked against pySPM and igor2 on public sample files in tests that run when those packages are installed.

Orientation: every plane is returned with row 0 at the top and x to the right, as Gwyddion and the vendor software display it.

Nanoscope height scale, the classic source of wrong heights. A channel carries a line such as

    \\@2:Z scale: V [Sens. ZsensSens] (0.0003750000 V/LSB) 24.57563 V

read as: soft scale name in brackets, hard scale in parentheses, hard value last. The user guide states that the hard scale
is the one of the original capture and is not updated when the hard value changes, so it must be ignored. The chain used
here is the documented one:

    value = raw integer x (hard value / 2^(8 x Bytes/pixel)) x soft scale        e.g. LSB x V/LSB x nm/V = nm

with the soft scale looked up by the exact name in brackets (Zsens and ZsensSens are different sensitivities). Since
version 9.2 the samples are stored as 32-bit integers even when Bytes/pixel says 2: the storage width is therefore taken
from Data length, and Bytes/pixel only enters the scale. The Z offset of a channel is reported in meta and not applied.

Nanonis .sxm (STM and nc-AFM scans of Nanonis/SPECS controllers), written from the layout of public files: a text header of
`:KEY:` lines, each followed by its value lines, up to `:SCANIT_END:`; then the bytes 1A 04; then the planes as 32-bit
floats in physical units (metres, amperes, hertz, volts), one after the other in the order of the `DATA_INFO` table, the
forward trace before the backward trace of a channel that stores both. Lines and samples are stored in the order of
acquisition. Hence a backward trace is mirrored here, and a scan taken upward (`SCAN_DIR` up) has its lines reversed, so
that every plane has row 0 at the top and x to the right, as the Nanonis scan window shows it. Lines that an interrupted
scan never reached are stored as NaN and are cropped. The Calibration and Offset columns of `DATA_INFO` describe how the
controller obtained the stored values and are not applied again.

ISO 28600 text files (the "ISO/TC 201 SPM data transfer format" that Gwyddion exports under the extension .spm): 128 header
lines in a fixed order, one item per line, closed by `end of header`; then one line per pixel (the values of all channels
of that pixel, separated by commas) in the order of the scan; then `end of experiment`. The fast and slow scan directions
of the header bring the image to the display. Units carry their SI prefix in the header (m, nm, um).
"""

import re
import struct

import numpy as np
from native import LENGTH, LIMIT, fail

EXTENSIONS = (".spm", ".ibw", ".sxm")
NUMBERED = re.compile(r"\.\d{3}$")  # Nanoscope capture files are numbered: scan.000, scan.001, ...
PLANES = 32  # channels returned from one file
TOTAL = 2 * LIMIT  # samples decoded from one file, all channels together
BIG = f"{LIMIT / 1e6:.0f} megapixels"
HEADER = 4_000_000  # a Nanoscope text header is some tens of kilobytes
HEIGHT = {u: k for u, k in LENGTH.items() if u != "A"}  # as the unit of a channel, A is the ampere of a current image, not the angstrom

FLIPPED = "file stores the bottom scan line first: rows reversed so that row 0 is the top of the displayed image"
IGOR_FLIPPED = "Igor stores x as the first (fastest) index with y increasing upward: returned as [y, x] with rows reversed so that row 0 is the top and x runs to the right, as Gwyddion displays it"


def matches(name):
    """True for names this module reads: .spm, .ibw, .sxm and the numbered Nanoscope extensions .000 to .999."""
    low = str(name).lower()
    return low.endswith(EXTENSIONS) or bool(NUMBERED.search(low))


def unit_text(u):
    """Unit spellings of the instruments brought to the ones of the LENGTH table and of the rest of the application."""
    u = (u or "").strip()
    if u.startswith("~"):  # Nanoscope writes the micro sign as a tilde
        u = "\u00b5" + u[1:]
    return {"\u00ba": "deg", "\u00b0": "deg", "degree": "deg", "um": "\u00b5m"}.get(u, u)


def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


# --- Bruker / Veeco Nanoscope ------------------------------------------------------------------------------------------

# \@2:Z scale: V [Sens. ZsensSens] (0.0003750000 V/LSB) 24.57563 V  ->  soft scale name, hard scale, its unit, hard value, its unit
CIAO = re.compile(r"^V\s*(?:\[([^\]]*)\])?\s*(?:\(\s*([-+0-9.eE]+)\s*(.*?)(?:/LSB)?\s*\)\s+)?([-+0-9.eE]+)(?:\s+(.*))?$")
PREFIX = {"m": 1e-3, "u": 1e-6, "\u00b5": 1e-6, "n": 1e-9, "k": 1e3, "M": 1e6}


def ciao(text):
    """Parts of a CIAO value parameter, or None: (soft scale name, hard scale, hard scale unit, hard value, hard value unit)."""
    m = CIAO.match(text or "")
    if not m or number(m.group(4)) is None:
        return None
    return (m.group(1) or "").strip(), number(m.group(2)), (m.group(3) or "").strip(), float(m.group(4)), (m.group(5) or "").strip()


def nanoscope_blocks(b):
    """The text header as a list of (list name, {key: value}), names and keys in lower case."""
    if not b.startswith(b"\\*"):
        start = re.sub(r"[^ -~]+", " ", b[:60].split(b"\n")[0].decode("latin-1")).strip()[:40]
        found = f"the file starts with '{start}'" if len(start) > 3 else "the file does not start with text"
        fail(f"Not a Nanoscope file: the text header starting with \\*File list is missing ({found}). Of the .spm formats, Nanoscope and ISO 28600 text files are read.")
    end = b.find(b"\\*File list end", 0, HEADER)
    if end < 0:
        fail("The Nanoscope header is truncated: its end marker is missing.")
    blocks = []
    for line in b[:end].decode("latin-1").splitlines():
        line = line.strip()
        if line.startswith("\\*"):
            blocks.append((line[2:].strip().lower(), {}))
        elif line.startswith("\\") and blocks:
            key, found, value = line[1:].partition(": ")
            if not found:
                key, value = line[1:].rstrip(":"), ""
            blocks[-1][1][key.strip().lower()] = value.strip()
    return blocks


def soft_scale(name, hard_unit, sens):
    """Factor and unit that turn a hard value into the physical quantity named by the soft scale (a sensitivity such as nm/V)."""
    if not name:
        return 1.0, hard_unit, ""
    entry = sens.get(name.lower())
    if entry is None:
        return 1.0, hard_unit, f"soft scale {name} is not defined in the file: values left in {hard_unit or 'hard units'}"
    factor, unit = entry
    if not unit:  # a sensitivity without unit is a plain gain of 1: the channel stays in its hard unit
        return factor, hard_unit, ""
    for cut in ("/" + hard_unit, "*" + hard_unit):  # nm/V applied to V, N/m*Arb applied to Arb
        if hard_unit and unit.endswith(cut):
            return factor, unit[: -len(cut)], ""
    top, _, bottom = unit.rpartition("/")
    if top and hard_unit[1:] == bottom and hard_unit[:1] in PREFIX:  # hard value in mV, sensitivity per V
        return factor * PREFIX[hard_unit[0]], top, ""
    return factor, top or unit, ""


def scan_size(text):
    """'505.859 505.859 nm' or '15 15 ~m' or '500 nm' -> (x, y or None, unit)."""
    parts = (text or "").split()
    values = []
    while parts and number(parts[0]) is not None:
        values.append(float(parts.pop(0)))
    if not values:
        return None, None, ""
    return values[0], values[1] if len(values) > 1 else None, unit_text(parts[0] if parts else "")


def quoted(text):
    """S [ZSensor] "Height Sensor" -> Height Sensor; the internal name in brackets when no external one is given."""
    m = re.search(r'"([^"]*)"', text or "")
    if m and m.group(1).strip():
        return m.group(1).strip()
    m = re.search(r"\[([^\]]*)\]", text or "")
    return m.group(1).strip() if m and m.group(1).strip() else (text or "").strip()


def nanoscope(b):
    blocks = nanoscope_blocks(b)
    names = [n for n, _ in blocks]
    images = [d for n, d in blocks if n == "ciao image list"]
    if not images:
        if names and names[0].startswith("force"):
            fail("The Nanoscope file holds force curves, not an image.")
        if any(n.endswith("image list") for n in names):
            fail("Nanoscope files older than version 4.3, without CIAO scale parameters, are not read: export the image from the instrument software.")
        fail("The Nanoscope file holds no image channel.")
    if len(images) > PLANES:
        fail(f"The Nanoscope file lists {len(images)} channels: more than {PLANES} are not read.")
    first = lambda key, *where: next((d[key] for n, d in blocks if n in where and d.get(key)), "")  # noqa: E731
    sens = {}  # sensitivities by name; the scan list follows the scanner list and takes precedence, as in the instrument software
    for name, d in blocks:
        for key, value in d.items():
            if key.startswith("@sens. ") and name != "ciao image list":
                part = ciao(value)
                if part:
                    sens[key[1:]] = (part[3], unit_text(part[4]))
    common = {"format": "Nanoscope"}
    for label, key, where in [
        ("version", "version", ("file list",)),
        ("date", "date", ("file list",)),
        ("instrument", "description", ("equipment list",)),
        ("scanner", "scanner type", ("scanner list",)),
        ("head", "head type", ("scanner list",)),
        ("tip", "tip serial number", ("ciao scan list",)),
    ]:
        if first(key, *where):
            common[label] = first(key, *where)[:80]
    mode = quoted(first("@microscopelist", "ciao scan list")) or first("operating mode", "ciao scan list")
    if mode:
        common["mode"] = mode[:80]
    if number(first("scan rate", "ciao scan list")) is not None:
        common["scan_rate_hz"] = number(first("scan rate", "ciao scan list"))
    for word, key, what in [("tapping", "@2:tmsetamplitude", "amplitude"), ("contact", "@2:afmsetdeflection", "deflection"), ("peakforce", "@2:softharmonixsetpoint", "peak force")]:
        part = ciao(first(key, "ciao scan list"))
        if part and part[3] and word in mode.lower().replace(" ", ""):  # the setpoint that the feedback of this mode uses
            common["setpoint"] = f"{part[3]:g} {part[4]} ({what})".replace("  ", " ")
    scan_x, _, scan_unit = scan_size(first("scan size", "ciao scan list"))
    titles = [quoted(d.get("@2:image data") or next((v for k, v in d.items() if k.endswith("image data")), "")) for d in images]
    planes = []
    for index, d in enumerate(images):
        title = titles[index] or f"channel {index + 1}"
        direction = d.get("line direction", "")
        if titles.count(titles[index]) > 1 and direction:
            title = f"{title} ({direction})"
        try:
            offset, length, cols, lines = int(d["data offset"]), int(d["data length"]), int(d["samps/line"]), int(d["number of lines"])
            depth = int(d.get("bytes/pixel") or 2)
        except (KeyError, ValueError):
            fail(f"The Nanoscope header of channel {title} lacks the data offset, length or image size.")
        if cols < 1 or lines < 1 or offset < 0 or length < 1 or depth not in (2, 4):
            fail(f"The Nanoscope header of channel {title} gives an impossible image size or sample width.")
        if cols * lines > LIMIT:
            fail(f"A Nanoscope channel exceeds {BIG}.")
        if cols * lines * len(images) > TOTAL:
            fail(f"The Nanoscope file holds {len(images)} channels of {cols} x {lines}: too much to decode at once.")
        # Storage width from Data length (32-bit since version 9.2 whatever Bytes/pixel says); fewer rows when the capture was stopped early.
        width, rows = next(((w, lines) for w in (4, 2) if length == w * cols * lines), (0, 0))
        if not width:
            valid = int(number(d.get("valid data len y")) or 0)
            fits = [(w, length // (cols * w)) for w in dict.fromkeys((depth, 4, 2)) if length % (cols * w) == 0 and 1 <= length // (cols * w) < lines]
            if not fits:
                fail(f"The Nanoscope data length of channel {title} ({length} bytes) does not match its image size ({cols} x {lines}).")
            width, rows = next((f for f in fits if f[1] == valid), fits[0])
        if offset + width * cols * rows > len(b):
            fail(f"The Nanoscope file is truncated: channel {title} ends at byte {offset + width * cols * rows}, the file has {len(b)}.")
        raw = np.frombuffer(b, "<i%d" % width, cols * rows, offset).reshape(rows, cols)[::-1]
        meta = dict(common, orientation=FLIPPED)
        for label, key in [("line_direction", "line direction"), ("frame_direction", "frame direction"), ("scan_line", "scan line")]:
            if d.get(key):
                meta[label] = d[key]
        if d.get("realtime planefit") or d.get("offline planefit"):
            meta["planefit"] = f"realtime {d.get('realtime planefit') or 'unknown'}, offline {d.get('offline planefit') or 'unknown'}"
        if rows < lines:
            meta["partial_frame"] = f"{rows} of {lines} lines stored"
        part = ciao(next((d[k] for k in ("@2:z scale", "@z scale", "@3:z scale", "@4:z scale") if k in d), ""))
        if part is None:
            data, z_unit = raw, "LSB"
            meta["z_scale"] = "no Z scale in the header: raw integers"
        else:
            soft, hard_scale, _, hard_value, hard_unit = part
            hard_unit = unit_text(hard_unit)
            step = hard_value / 256.0**depth
            factor, z_unit, warning = soft_scale(soft, hard_unit, sens)
            z_unit = unit_text(z_unit)
            meta["z_scale"] = f"raw x {hard_value:g} {hard_unit} / 2^{8 * depth}" + (f" x {sens[soft.lower()][0]:g} {sens[soft.lower()][1]} [{soft}]" if soft.lower() in sens else "")
            if warning:
                meta["z_scale_warning"] = warning
            elif hard_scale and step and abs(hard_scale / step - 1) > 0.01:
                meta["z_scale_warning"] = f"hard scale in the header ({hard_scale:g} {hard_unit}/LSB) differs from hard value / 2^{8 * depth} and is ignored, as the Nanoscope guide prescribes"
            scale = step * factor
            if z_unit in HEIGHT:
                meta["original_z_unit"] = z_unit
                scale, z_unit = scale * HEIGHT[z_unit], "nm"
            data = raw * scale  # float64
            shift = ciao(next((d[k] for k in ("@2:z offset", "@z offset") if k in d), ""))
            if shift and shift[3]:
                meta["z_offset_not_applied"] = f"{shift[3]:g} {unit_text(shift[4])}"
        x, y, unit = scan_size(d.get("scan size"))
        if x is None:
            x, unit = scan_x, scan_unit
        if x is not None and y is None:  # one size only: the slow axis follows from the aspect ratio fast:slow
            ratio = [number(v) for v in (d.get("aspect ratio") or first("aspect ratio", "ciao scan list") or "1:1").split(":")]
            y = x * ratio[1] / ratio[0] if len(ratio) == 2 and ratio[0] and ratio[1] else x
        k = LENGTH.get(unit)
        sx, sy = (x / cols if x else 0.0), (y / lines if y else 0.0)
        planes.append(
            dict(
                title=title,
                data=data,
                dx_nm=sx * k if k and sx > 0 else None,
                dy_nm=sy * k if k and sy > 0 else None,
                axis_scale=(sx, sy),
                axis_units=(unit, unit),
                z_unit=z_unit,
                meta=meta,
            )
        )
    return planes


# --- Igor binary wave (Asylum Research and other Igor based controllers) ---------------------------------------------------

IGOR_TYPES = {2: "f4", 4: "f8", 8: "i1", 0x10: "i2", 0x20: "i4", 0x48: "u1", 0x50: "u2", 0x60: "u4"}

# Asylum Research writes one data unit for the whole wave whatever the layers hold; the layer name tells the quantity.
ASYLUM_UNITS = [
    ("height", "m"),
    ("zsensor", "m"),
    ("deflection", "m"),
    ("amplitude", "m"),
    ("phase", "deg"),
    ("current", "A"),
    ("frequency", "Hz"),
    ("potential", "V"),
    ("lateral", "V"),
    ("userin", "V"),
    ("backpackin", "V"),
    ("bias", "V"),
]
ASYLUM_META = [
    ("ScanRate", "scan_rate_hz", float),
    ("FastScanSize", "fast_scan_size_m", float),
    ("SlowScanSize", "slow_scan_size_m", float),
    ("ImagingMode", "mode", str),
    ("AmplitudeSetpointVolts", "amplitude_setpoint_v", float),
    ("DeflectionSetpointVolts", "deflection_setpoint_v", float),
    ("DriveFrequency", "drive_frequency_hz", float),
    ("SpringConstant", "spring_constant_n_per_m", float),
    ("InvOLS", "invols_m_per_v", float),
    ("ScanAngle", "scan_angle_deg", float),
    ("ScanDown", "scan_down", float),
    ("TipSerialNumber", "tip", str),
    ("MicroscopeModel", "instrument", str),
    ("Date", "date", str),
    ("Time", "time", str),
    ("Version", "version", str),
]


def c_text(raw):
    return raw.split(b"\0", 1)[0].decode("latin-1").strip()


def igor(b):
    if len(b) < 2 or b[:2] not in (b"\x05\x00", b"\x00\x05"):
        if b[:2] in (b"\x01\x00", b"\x02\x00", b"\x03\x00", b"\x00\x01", b"\x00\x02", b"\x00\x03"):
            fail("The Igor wave is of an early version that holds one-dimensional data only, not an image.")
        fail("Not an Igor binary wave (version 5 expected).")
    order = "<" if b[0] else ">"
    if len(b) < 384:
        fail("The Igor wave is truncated: its header is incomplete.")
    # BinHeader5 (64 bytes) then WaveHeader5 (320 bytes), then the samples: WaveMetrics technical note TN003.
    _, _, wave_size, formula_size, note_size, unit_size = struct.unpack_from(order + "hhiiii", b, 0)
    dim_unit_sizes = struct.unpack_from(order + "4i", b, 20)
    label_sizes = struct.unpack_from(order + "4i", b, 36)
    points, kind = struct.unpack_from(order + "ih", b, 64 + 12)
    name = c_text(b[64 + 28 : 64 + 60])
    dims = struct.unpack_from(order + "4i", b, 64 + 68)
    step = struct.unpack_from(order + "4d", b, 64 + 84)
    z_unit = c_text(b[64 + 148 : 64 + 152])
    units = [c_text(b[64 + 152 + 4 * i : 64 + 156 + 4 * i]) for i in range(4)]
    sizes = (wave_size, formula_size, note_size, unit_size, *dim_unit_sizes, *label_sizes)
    if min(sizes) < 0 or min(dims) < 0 or points < 0:
        fail("The Igor wave header is damaged: it gives negative sizes.")
    if kind == 0:
        fail("The Igor wave holds text, not an image.")
    if kind & 1:
        fail("The Igor wave holds complex numbers, which are not read as an image.")
    if kind not in IGOR_TYPES:
        fail("The Igor wave has an unknown number type.")
    nx, ny, nz, nt = dims
    if nt:
        fail("The Igor wave has four dimensions: only images and stacks of channels are read.")
    if nx < 2 or ny < 2:
        fail("The Igor wave holds a curve, not an image.")
    layers = max(nz, 1)
    if nx * ny > LIMIT:
        fail(f"An Igor wave channel exceeds {BIG}.")
    if nx * ny * layers > TOTAL and layers <= PLANES:
        fail(f"The Igor wave holds {layers} channels of {nx} x {ny}: too much to decode at once.")
    dtype = np.dtype(order + IGOR_TYPES[kind])
    if points != nx * ny * layers:
        fail("The Igor wave header is damaged: the number of points does not match its dimensions.")
    if 384 + points * dtype.itemsize > len(b):
        fail(f"The Igor wave is truncated: the samples end at byte {384 + points * dtype.itemsize}, the file has {len(b)}.")
    # Optional sections follow the samples in a fixed order, each with its size in the first header.
    at = 64 + wave_size if 320 + points * dtype.itemsize <= wave_size else 384 + points * dtype.itemsize
    sections = []
    for size in (formula_size, note_size, unit_size, *dim_unit_sizes, *label_sizes):
        if at + size > len(b):
            fail("The Igor wave is truncated: the note or the channel names are incomplete.")
        sections.append(b[at : at + size])
        at += size
    note = sections[1].decode("latin-1")
    if sections[2]:
        z_unit = c_text(sections[2])
    units = [c_text(sections[3 + i]) or units[i] for i in range(4)]
    # Dimension labels: 32 bytes each. Igor writes one for the dimension itself and then one per element; a section with exactly
    # one label per element has no leading one, and skipping it would shift every channel name by one.
    labels = [[c_text(s[32 * j : 32 * j + 32]) for j in range(0 if size and len(s) // 32 == size else 1, len(s) // 32)] for s, size in zip(sections[7:11], dims)]
    if nz == 0 and any(labels[1]):
        fail("The Igor wave is a table of labelled curves (" + ", ".join(t for t in labels[1] if t)[:60] + "), not an image.")
    if nz > 1 and not any(labels[2]) and (units[2] or nz > PLANES):
        fail(f"The Igor wave is a volume of {nz} layers along {units[2] or 'an unnamed axis'}, not a set of image channels.")
    if layers > PLANES:
        fail(f"The Igor wave holds {layers} channels: more than {PLANES} are not read.")
    pairs = {}
    for line in re.split(r"[\r\n]+", note):
        key, found, value = line.partition(":")
        if found and key.strip() and key.strip() not in pairs:  # the first occurrence is the state at the end of the scan
            pairs[key.strip()] = value.strip()
    asylum = "ScanSize" in pairs or "ScanRate" in pairs
    common = {"format": "Igor binary wave 5", "wave": name, "orientation": IGOR_FLIPPED}
    if asylum:
        common["format"] = "Igor binary wave 5 (Asylum Research)"
        for key, label, kind_of in ASYLUM_META:
            value = pairs.get(key, "")
            if kind_of is float and number(value) is not None and np.isfinite(number(value)):
                common[label] = number(value)
            elif kind_of is str and value and value.isascii():
                common[label] = value[:80]
    elif note.strip():
        common["note"] = " | ".join(s.strip() for s in re.split(r"[\r\n]+", note) if s.strip())[:300]
    stack = np.frombuffer(b, dtype, points, 384).reshape(layers, ny, nx)
    lateral = [unit_text(units[0]), unit_text(units[1])]
    sx, sy = abs(float(step[0])), abs(float(step[1]))
    planes = []
    for index in range(layers):
        title = (labels[2][index] if nz and index < len(labels[2]) else "") or (name or "image" if not nz else f"layer {index + 1}")
        unit, source = unit_text(z_unit), "data unit of the wave"
        if nz:
            base = re.sub(r"(Re)?[Tt]race$", "", title)
            guess = next((u for start, u in ASYLUM_UNITS if base.lower().startswith(start)), None)
            stated = unit_text(pairs.get(base + "Unit", ""))  # UserIn0Unit: V in the Asylum note
            if stated:
                unit, source = stated, "unit stated in the note"
            elif asylum or base != title:
                # An Asylum wave gives every layer the data unit m, phase and voltages included: there the quantity follows from the layer name.
                unit, source = (guess, "channel name") if guess else ("", "channel name not recognised: values as stored, unit unknown")
            elif unit and not (unit in HEIGHT and guess and guess not in HEIGHT):
                # Any other wave (an export of Gwyddion, a layer named by the user): its header is the statement of the unit.
                source = "data unit of the wave header, not the channel name"
            else:
                unit, source = (guess, "channel name") if guess else ("", "no data unit in the wave header, channel name not recognised: values as stored, unit unknown")
        data = stack[index][::-1]
        if unit in HEIGHT and nz and dtype.kind == "f" and not np.nanmax(np.abs(data)) * HEIGHT[unit] < 1e6:
            # A height of a millimetre or more is not a height: an uncalibrated sensor channel stored in volts under a length name.
            unit, source = "", f"values too large for {unit}: left as stored, unit unknown"
        meta = dict(common, z_unit_source=source)
        if unit in HEIGHT:
            meta["original_z_unit"] = unit
            data, unit = data.astype(np.float64) * HEIGHT[unit], "nm"
        elif dtype.byteorder == ">":
            data = data.astype(dtype.newbyteorder("="))
        planes.append(
            dict(
                title=title,
                data=data,
                dx_nm=sx * LENGTH[lateral[0]] if lateral[0] in LENGTH and sx > 0 else None,
                dy_nm=sy * LENGTH[lateral[1]] if lateral[1] in LENGTH and sy > 0 else None,
                axis_scale=(sx, sy),
                axis_units=(lateral[0], lateral[1]),
                z_unit=unit,
                meta=meta,
            )
        )
    return planes


# --- Nanonis .sxm ------------------------------------------------------------------------------------------------------

SXM_MAGIC = b":NANONIS_VERSION:"
SXM_END = b":SCANIT_END:"
SXM_MARK = b"\x1a\x04"  # the planes start right after these two bytes
SXM_PLANES = 64  # a Nanonis scan stores up to some twenty channels, each in both directions
SXM_KEY = re.compile(r"^:([^\r\n]+):\s*$")
SXM_ORDER = {"MSBFIRST": ">", "LSBFIRST": "<"}
SXM_UP = "scan direction up: the file stores the bottom line first, rows reversed so that row 0 is the top of the image as Nanonis shows it"
SXM_DOWN = "scan direction down: the file stores the top line first, rows as stored"
SXM_UNKNOWN = "the header does not state the scan direction: rows as stored, the image may be upside down"
SXM_MIRRORED = "backward trace: samples reversed so that x runs to the right as in the forward trace"


def finite(text):
    """The number in a header value, or None when there is none or it is not finite (Nanonis writes NaN and N/A)."""
    v = number((text or "").strip())
    return v if v is not None and np.isfinite(v) else None


def sxm_header(b):
    """Header of a Nanonis scan as {KEY: [value lines]} and the offset of the first data byte."""
    if b[: len(SXM_MAGIC)] != SXM_MAGIC:
        fail("This is not a Nanonis scan: the file does not start with :NANONIS_VERSION:.")
    end = b.find(SXM_END, 0, HEADER)
    if end < 0:
        fail("The Nanonis header does not end (no :SCANIT_END: line): the file is truncated or damaged.")
    mark = b.find(SXM_MARK, end, end + 1024)
    if mark < 0 or b[end + len(SXM_END) : mark].strip():
        fail("The Nanonis file has no data marker after its header: the file is truncated or damaged.")
    raw = b[:end]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    header, key = {}, None
    for line in text.split("\n"):
        line = line.rstrip("\r")
        m = SXM_KEY.match(line)
        if m:
            key = m.group(1).strip()
            header.setdefault(key, [])
        elif key is not None and line.strip():
            header[key].append(line)
    return header, mark + len(SXM_MARK)


def sxm_table(lines):
    """Rows of a tab-separated header table as dicts keyed by the lower-case column names of its first line."""
    if not lines:
        return []
    names = [c.strip().lower() for c in lines[0].split("\t")]
    return [dict(zip(names, (c.strip() for c in row.split("\t")), strict=False)) for row in lines[1:]]


def sxm(b):
    header, start = sxm_header(b)

    def value(key):
        return " ".join(header.get(key) or []).strip()

    kind = value("SCANIT_TYPE").upper().split()
    if not kind:
        fail("The Nanonis header has no SCANIT_TYPE: the number format of the data is unknown.")
    if len(kind) != 2 or kind[0] != "FLOAT" or kind[1] not in SXM_ORDER:
        fail(f"Nanonis data of type {' '.join(kind)[:40]} are not read: only 32-bit FLOAT (MSBFIRST or LSBFIRST) is supported.")
    dtype = np.dtype(SXM_ORDER[kind[1]] + "f4")
    pixels = value("SCAN_PIXELS").split()
    if len(pixels) != 2 or not all(p.isdigit() and len(p) <= 9 for p in pixels):
        fail("The Nanonis header has no usable SCAN_PIXELS (pixels per line and number of lines).")
    nx, ny = int(pixels[0]), int(pixels[1])
    if nx < 1 or ny < 1:
        fail("The Nanonis header states an empty image (SCAN_PIXELS).")
    if nx * ny > LIMIT:
        fail(f"The Nanonis image is too large: {nx} x {ny} exceeds {BIG}.")
    size = [finite(t) for t in value("SCAN_RANGE").split()]
    if len(size) != 2 or None in size or min(size) <= 0:
        fail("The Nanonis header has no usable SCAN_RANGE (width and height of the scan in metres).")
    rows = sxm_table(header.get("DATA_INFO"))
    if not rows or any(not r.get("name") or "direction" not in r for r in rows):
        fail("The Nanonis header has no usable DATA_INFO table: the channels of the file are unknown.")
    listed = []  # (channel name, unit, direction) of every plane, in the order of the file
    for r in rows:
        way = r["direction"].lower()
        if way not in ("both", "forward", "backward"):
            fail(f"The Nanonis channel {r['name'][:40]} has the direction '{r['direction'][:20]}': only both, forward and backward are known.")
        listed += [(r["name"], unit_text(r.get("unit")), d) for d in (("forward", "backward") if way == "both" else (way,))]
        if len(listed) > SXM_PLANES:
            fail(f"The Nanonis file lists more than {SXM_PLANES} planes: too many to import at once.")
    if nx * ny * len(listed) > TOTAL:
        fail(f"The Nanonis file holds {len(listed)} planes of {nx} x {ny}: too much to decode at once.")
    stored = (len(b) - start) // (4 * nx * ny)
    if stored < len(listed) and (stored < 1 or (len(b) - start) % (4 * nx * ny)):
        fail(f"The Nanonis file is truncated: {len(listed)} planes of {nx} x {ny} need {4 * nx * ny * len(listed)} bytes, the file holds {max(len(b) - start, 0)}.")
    absent = [f"{name} ({way})" for name, _, way in listed[stored:]]  # the file ends after a whole plane: written without them
    listed = listed[:stored]
    stack = np.frombuffer(b, dtype, nx * ny * len(listed), start).reshape(len(listed), ny, nx)

    # A wrong byte order turns physical values into numbers of any magnitude. Checked on a sample, refused and not guessed.
    probe = stack.reshape(-1)[:: max(1, stack.size // 200_000)]
    sane = [float(np.mean((v == 0) | ((np.abs(v) > 1e-25) & (np.abs(v) < 1e12)) | np.isnan(v))) for v in (probe, probe.byteswap())]
    if sane[0] < 0.6 and sane[1] > 0.9:
        fail(f"The Nanonis data do not match the stated type {' '.join(kind)}: the values are plausible only in the other byte order. The file is not read.")

    # Lines of an interrupted scan that were never reached are NaN. Kept: the lines that are complete in every plane.
    whole = [np.isfinite(p).all(axis=1) for p in stack]
    empty = [f"{name} ({way})" for (name, _, way), w in zip(listed, whole, strict=True) if not w.any()]
    whole = [w for w in whole if w.any()]
    if not whole:
        fail("The Nanonis file holds no complete scan line: every plane is undefined (NaN).")
    good = np.flatnonzero(np.logical_and.reduce(whole))
    if not good.size:
        fail("The Nanonis file holds no scan line that is complete in all of its channels.")
    runs = np.split(good, np.flatnonzero(np.diff(good) > 1) + 1)  # undefined lines inside the scan: the longest block is kept
    keep = max(runs, key=len)
    first, last = int(keep[0]), int(keep[-1]) + 1

    scan_dir = value("SCAN_DIR").lower()
    if scan_dir not in ("up", "down", ""):
        fail(f"The Nanonis scan direction '{scan_dir[:20]}' is not known: only up and down are.")
    common = {"format": "Nanonis SXM", "orientation": {"up": SXM_UP, "down": SXM_DOWN}.get(scan_dir, SXM_UNKNOWN)}
    if value("NANONIS_VERSION"):
        common["version"] = value("NANONIS_VERSION")[:20]
    if value("REC_DATE") or value("REC_TIME"):
        common["date"] = (value("REC_DATE") + " " + value("REC_TIME")).strip()[:40]
    if scan_dir:
        common["scan_direction"] = scan_dir
    for label, key in [("scan_angle_deg", "SCAN_ANGLE"), ("bias_v", "BIAS"), ("acquisition_time_s", "ACQ_TIME")]:
        if finite(value(key)) is not None:
            common[label] = finite(value(key))
    times = [finite(t) for t in value("SCAN_TIME").split()]
    if len(times) == 2 and None not in times and min(times) > 0:
        common["line_time_s"] = f"{times[0]:g} forward, {times[1]:g} backward"
        common["scan_rate_hz"] = 1 / (times[0] + times[1])
    loop = next(iter(sxm_table(header.get("Z-CONTROLLER"))), {})
    if loop.get("setpoint"):
        common["setpoint"] = (loop["setpoint"] + (f" ({loop['name']})" if loop.get("name") else ""))[:80]
    if loop.get("on") in ("0", "1"):
        common["feedback"] = "on" if loop["on"] == "1" else "off"
    if header.get("COMMENT"):
        common["comment"] = " | ".join(s.strip() for s in header["COMMENT"])[:300]
    if value("SCAN_FILE"):
        common["scan_file"] = re.split(r"[\\/]", value("SCAN_FILE"))[-1][:120]
    if "Multipass-Config" in header:
        common["multipass"] = "multi-pass scan: the pass is part of the channel name, [P1], [P2], ..."
    if last - first < ny:
        where = "" if first or not scan_dir else f", the {'bottom' if scan_dir == 'up' else 'top'} of the frame"
        common["partial_frame"] = f"{last - first} of {ny} lines kept{where}: the other lines are undefined (not scanned) and cropped"
    common["lines_kept"], common["lines_total"] = last - first, ny
    if empty:
        common["planes_left_out"] = ("undefined (NaN) throughout: " + ", ".join(empty))[:300]
    if absent:
        common["planes_absent"] = (f"the file ends after {stored} of the {stored + len(absent)} planes that its header lists; not stored: " + ", ".join(absent))[:300]

    dx, dy = size[0] / nx, size[1] / ny
    planes, titles = [], set()
    for (name, unit, way), plane in zip(listed, stack, strict=True):
        if f"{name} ({way})" in empty:
            continue
        data = plane[first:last]
        if way == "backward":
            data = data[:, ::-1]
        if scan_dir == "up":
            data = data[::-1]
        meta = dict(common, channel=name[:80], direction=way)
        if way == "backward":
            meta["line_direction"] = SXM_MIRRORED
        if unit in HEIGHT and not np.abs(data).max() * HEIGHT[unit] < 1e6:
            # A millimetre or more is no height: an uncalibrated signal (oscillation amplitude with the controller off) stored under a length unit.
            meta["z_unit_source"] = f"values too large for {unit}: left as stored, unit unknown"
            unit = ""
        if unit in HEIGHT:
            meta["original_z_unit"] = unit
            data, unit = data.astype(np.float64) * HEIGHT[unit], "nm"
        else:
            data = data.astype(np.float32)
        title = f"{name[:28]} ({way})"  # short enough for the direction to survive in a file name
        while title in titles:
            title = f"{name[:24]} {len(titles) + 1} ({way})"
        titles.add(title)
        planes.append(dict(title=title, data=data, dx_nm=dx * 1e9, dy_nm=dy * 1e9, axis_scale=(dx, dy), axis_units=("m", "m"), z_unit=unit, meta=meta))
    return planes


# --- ISO 28600 text files ---------------------------------------------------------------------------------------------

ISO_MAGIC = b"ISO/TC 201 SPM data transfer format"
ISO_LINES = 128  # header lines; line n of the standard is index n - 1 here
ISO_LABELS = {
    1: "general information",
    15: "scan information",
    47: "environment description",
    67: "single-channel mapping description",
    86: "data treatment description",
    92: "multi-channel mapping description",
    127: "end of header",
}
ISO_END = b"end of experiment"
ISO_CHANNELS = 8  # the header has room for eight
ISO_BLOCK = 1 << 22  # bytes of text turned into numbers at a time


def iso28600(b):
    head = b[:HEADER].split(b"\n", ISO_LINES)
    if len(head) <= ISO_LINES:
        fail("The ISO 28600 header is truncated: it has fewer than 128 lines.")
    line = [t.decode("latin-1").strip() for t in head[:ISO_LINES]]
    wrong = next((label for at, label in ISO_LABELS.items() if line[at] != label), None)
    if wrong:
        fail(f"The ISO 28600 header does not follow the layout of the standard: the line '{wrong}' is not where it belongs.")
    start = len(b) - len(head[ISO_LINES])
    mode = line[7]
    if mode.startswith("SPEC"):
        fail("The ISO 28600 file holds spectra, not an image.")
    if mode not in ("MAP_SC", "MAP_MC"):
        fail(f"The ISO 28600 experiment mode '{mode[:20]}' is not known: MAP_SC and MAP_MC images are read.")
    if line[16] != "REGULAR MAPPING":
        fail(f"The ISO 28600 file holds a '{line[16][:30]}': only maps on a regular grid are read, not lists of points.")
    if not (line[23].isdigit() and line[24].isdigit() and len(line[23]) <= 9 and len(line[24]) <= 9) or int(line[23]) < 1 or int(line[24]) < 1:
        fail("The ISO 28600 header has no usable numbers of X and Y coordinates.")
    nx, ny = int(line[23]), int(line[24])
    if nx * ny > LIMIT:
        fail(f"The ISO 28600 image is too large: {nx} x {ny} exceeds {BIG}.")
    count = 1
    if mode == "MAP_MC":
        if not line[93].isdigit() or not 1 <= int(line[93]) <= ISO_CHANNELS:
            fail("The ISO 28600 header has no usable number of data channels (1 to 8).")
        count = int(line[93])
    channels = [(line[68], line[69])] if mode == "MAP_SC" else [(line[94 + 3 * i], line[95 + 3 * i]) for i in range(count)]
    if nx * ny * count > TOTAL:
        fail(f"The ISO 28600 file holds {count} channels of {nx} x {ny}: too much to decode at once.")
    axes = {line[19].upper(), line[21].upper()}
    if axes != {"X", "Y"}:
        fail(f"The ISO 28600 scan axes '{line[19][:10]}' (fast) and '{line[21][:10]}' (slow) are not X and Y.")
    way = [line[20].lower(), line[22].lower()]  # of the fast and of the slow axis
    known = {"X": ("left to right", "right to left"), "Y": ("top to bottom", "bottom to top")}
    for axis, text in zip((line[19].upper(), line[21].upper()), way, strict=True):
        if text not in known[axis]:
            fail(f"The ISO 28600 scan direction '{text[:30]}' of the {axis} axis is not known: the orientation of the image cannot be told.")
    end = b.rfind(ISO_END)
    if end < start:
        fail("The ISO 28600 file is truncated: the line 'end of experiment' after the data is missing.")
    if end - start < 2 * nx * ny:  # a digit and a line end per pixel at the very least: checked before anything is allocated
        fail(f"The ISO 28600 file is truncated: {nx} x {ny} pixels are stated, the data are {max(end - start, 0)} bytes long.")
    values = np.empty(nx * ny * count, dtype=np.float64)
    filled, at = 0, start
    while at < end:
        stop = end if end - at <= ISO_BLOCK else b.rfind(b"\n", at, at + ISO_BLOCK) + 1
        if stop <= at:
            fail("The ISO 28600 data are not lines of numbers.")
        try:
            part = np.array(b[at:stop].replace(b",", b" ").split(), dtype=np.float64)
        except ValueError:
            fail("The ISO 28600 data are not lines of numbers.")
        if filled + part.size > values.size:
            fail(f"The ISO 28600 file holds more values than its header states ({count} x {nx} x {ny}).")
        values[filled : filled + part.size] = part
        filled, at = filled + part.size, stop
    if filled != values.size:
        fail(f"The ISO 28600 file is truncated: {filled} values of {values.size} ({count} x {nx} x {ny}) are present.")
    if not np.isfinite(values).all():
        fail("The ISO 28600 file holds undefined values.")
    fast_x = line[19].upper() == "X"
    stack = values.reshape((ny, nx, count) if fast_x else (nx, ny, count))  # the fast axis is the one that changes from line to line of the file
    turned = []
    if not fast_x:
        stack = stack.transpose(1, 0, 2)
        turned.append("fast scan axis Y: lines of the file are columns of the image")
    x_way, y_way = (way[0], way[1]) if fast_x else (way[1], way[0])
    if x_way == "right to left":
        stack = stack[:, ::-1]
        turned.append("scanned right to left: samples reversed")
    if y_way == "bottom to top":
        stack = stack[::-1]
        turned.append("scanned bottom to top: rows reversed")
    lateral = [unit_text(line[25]), unit_text(line[26])]
    field = [finite(line[27]), finite(line[28])]
    sx, sy = ((v / n if v and v > 0 else 0.0) for v, n in zip(field, (nx, ny), strict=True))
    common = {"format": "ISO 28600 SPM data transfer format", "experiment_mode": mode, "scan_order": f"fast axis {line[19].upper()} {way[0]}, slow axis {line[21].upper()} {way[1]}"}
    common["orientation"] = ("; ".join(turned) + ": row 0 is the top of the image, x runs to the right") if turned else "stored from the top left, line by line: as stored"
    for label, at in [("institution", 2), ("instrument", 3), ("operator", 4), ("experiment", 5), ("comment", 6), ("mode", 38), ("data_treatment", 87), ("plane_correction", 88), ("filtering", 89)]:
        if line[at]:
            common[label] = line[at][:120]
    date = [int(t) if re.fullmatch(r"\d{1,4}", t) else -1 for t in line[8:14]]
    if date[0] > 0 and 1 <= date[1] <= 12 and 1 <= date[2] <= 31:
        common["date"] = f"{date[0]:04d}-{date[1]:02d}-{date[2]:02d}" + (f" {date[3]:02d}:{date[4]:02d}:{date[5]:02d}" if min(date[3:]) >= 0 else "")
    for label, at, unit_at in [("scan_angle_deg", 33, None), ("scan_rate_hz", 37, 36), ("bias_v", 40, None)]:
        v = finite(line[at])
        if v and (unit_at is None or line[unit_at] == "Hz"):  # a writer without the acquisition parameters leaves zeros
            common[label] = v
    planes, titles = [], set()
    for index, (name, unit) in enumerate(channels):
        unit = unit_text(unit)
        data = np.ascontiguousarray(stack[:, :, index])
        meta = dict(common, z_unit_source="unit of the channel in the header")
        if unit in HEIGHT:
            if not np.abs(data).max() * HEIGHT[unit] < 1e6:
                meta["z_unit_source"] = f"values too large for {unit}: left as stored, unit unknown"
                unit = ""
            else:
                meta["original_z_unit"] = unit
                data, unit = data * HEIGHT[unit], "nm"
        title = name[:40] or (f"channel {index + 1}" if count > 1 else "image")
        while title in titles:
            title = f"{name[:36]} {len(titles) + 1}"
        titles.add(title)
        planes.append(
            dict(
                title=title,
                data=data,
                dx_nm=sx * LENGTH[lateral[0]] if lateral[0] in LENGTH and sx > 0 else None,
                dy_nm=sy * LENGTH[lateral[1]] if lateral[1] in LENGTH and sy > 0 else None,
                axis_scale=(sx, sy),
                axis_units=(lateral[0], lateral[1]),
                z_unit=unit,
                meta=meta,
            )
        )
    return planes


def read(name, b):
    """Planes of an AFM file, one per channel: title, data, dx_nm, dy_nm (None when not a length), axis_scale, axis_units, z_unit, meta."""
    try:
        low = str(name).lower()
        if b[: len(SXM_MAGIC)] == SXM_MAGIC or low.endswith(".sxm"):
            return sxm(b)
        if b[: len(ISO_MAGIC)] == ISO_MAGIC:
            return iso28600(b)
        if low.endswith(".ibw") and b[:2] != b"\\*":
            return igor(b)
        return nanoscope(b)
    except (struct.error, ValueError, KeyError, IndexError, TypeError, OverflowError, UnicodeError, ZeroDivisionError, MemoryError) as e:
        fail("Could not read the AFM file: " + str(e)[:120])
