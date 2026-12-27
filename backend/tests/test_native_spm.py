"""AFM readers: Nanoscope, Igor, Nanonis and ISO 28600 files written by hand here from the format descriptions, and cross-checks against pySPM, igor2, AFMReader and nanonispy on public sample files when both are present."""

import json
import struct
from pathlib import Path

import numpy as np
import pytest
from fastapi import HTTPException

import native_spm

PUBLIC = Path("/home/user/workspace/public-data/spm")  # public sample files, see tools/validate_readers_spm.py; never part of the repository


def public(name):
    if not (PUBLIC / name).exists():
        pytest.skip(f"public sample file {name} is not present")
    return PUBLIC / name


# --- Nanoscope ---------------------------------------------------------------------------------------------------------

HEIGHT = dict(name="Height", soft="Sens. Zsens", hard=6.5536, unit="V", depth=2, direction="Retrace")  # 6.5536 V / 2^16 = 1e-4 V/LSB, x 10 nm/V = 1e-3 nm/LSB
SENSOR = dict(name="Height Sensor", soft="Sens. ZsensSens", hard=429496.7296, unit="V", depth=4, direction="Retrace")  # / 2^32 = 1e-4 V/LSB, x 50 nm/V = 5e-3 nm/LSB
PHASE = dict(name="Phase", soft="Sens. Phase", hard=360.0, unit="\u00ba", depth=2, direction="Retrace")
AMPLITUDE = dict(name="Amplitude", soft="Sens. AmplSens", hard=6553.6, unit="mV", depth=2, direction="Retrace")  # 0.1 mV/LSB, x 20 nm/V = 2e-3 nm/LSB


def nanoscope_bytes(channels, images, size="2 1 ~m", version="0x09300201", width=None, head=4096, aspect="1:1", bogus_hard_scale=None):
    """A minimal Nanoscope file from the format appendix of the user guide. `images` are given as displayed (row 0 at the top): the file stores the bottom line first."""
    rows, cols = images[0].shape
    text = [
        "\\*File list",
        f"\\Version: {version}",
        "\\Date: 03:40:34 PM Thu Mar 09 2017",
        f"\\Data length: {head}",
        "\\*Equipment list",
        "\\Description: Dimension Icon",
        "\\*Scanner list",
        "\\Scanner type: Dim 4000",
        "\\@Sens. Zsens: V 10.00000 nm/V",
        "\\@Sens. Potential: V 100.0000 mV/V",
        "\\*Ciao scan list",
        "\\Operating mode: Image",
        "\\Tip Serial Number: TIP-7",
        f"\\Scan Size: {size.split()[0]} {size.split()[-1]}",
        f"\\Samps/line: {cols}",
        f"\\Lines: {rows}",
        f"\\Aspect Ratio: {aspect}",
        "\\Scan Rate: 0.996",
        "\\@Sens. ZsensSens: V 50.00000 nm/V",
        "\\@Sens. AmplSens: V 20.00000 nm/V",
        "\\@Sens. Phase: V 1.000000 ",
        "\\@Sens. Potential: V 1.000000 ",
        '\\@MicroscopeList: S [TMMode] "Tapping"',
        "\\@2:TMSetAmplitude: V [Sens. AmplSens] (0.06103516 mV/LSB) 250.0000 mV",
    ]
    offset, blobs = head, []
    for c, image in zip(channels, images):
        stored = width or c["depth"]
        blob = image[::-1].astype("<i%d" % stored).tobytes()
        scale = bogus_hard_scale or c["hard"] / 256.0 ** c["depth"]
        text += [
            "\\*Ciao image list",
            f"\\Data offset: {offset}",
            f"\\Data length: {len(blob)}",
            f"\\Bytes/pixel: {c['depth']}",
            "\\Frame direction: Down",
            f"\\Samps/line: {cols}",
            f"\\Number of lines: {rows}",
            f"\\Aspect Ratio: {aspect}",
            f"\\Scan Size: {size}",
            "\\Scan Line: Main",
            f"\\Line Direction: {c['direction']}",
            "\\Realtime Planefit: Line",
            "\\Offline Planefit: None",
            f'\\@2:Image Data: S [{c["name"].replace(" ", "")}] "{c["name"]}"',
            "\\@Z magnify: C [2:Z scale] 1.000000 ",
            f"\\@2:Z scale: V [{c['soft']}] ({scale:.10f} {c['unit']}/LSB) {c['hard']:.10g} {c['unit']}",
            f"\\@2:Z offset: V [{c['soft']}] ({scale:.10f} {c['unit']}/LSB) 0 {c['unit']}",
        ]
        offset += len(blob)
        blobs.append(blob)
    text = ("\r\n".join(text + ["\\*File list end"]) + "\r\n").encode("latin-1") + b"\x1a"
    assert len(text) <= head
    return text.ljust(head, b"\0") + b"".join(blobs)


def pattern(rows=32, cols=64, seed=0):
    """Integers with no symmetry: a ramp along x, a steeper one along y, one bright pixel near the top left."""
    a = np.add.outer(37 * np.arange(rows), 3 * np.arange(cols)) + np.random.default_rng(seed).integers(-5, 6, (rows, cols))
    a[1, 2] = 9000
    return a


def test_nanoscope_heights_orientation_and_pixel_size():
    raw = pattern()
    (p,) = native_spm.read("scan.spm", nanoscope_bytes([HEIGHT], [raw]))
    assert p["title"] == "Height" and p["z_unit"] == "nm" and p["data"].shape == (32, 64) and p["data"].dtype == np.float64
    assert np.allclose(p["data"], raw * 1e-3, rtol=1e-12)  # 1e-4 V/LSB x 10 nm/V, row 0 of the display at the top
    assert p["data"][1, 2] == pytest.approx(9.0) and np.argmax(p["data"]) == 1 * 64 + 2
    assert p["dx_nm"] == pytest.approx(2000 / 64) and p["dy_nm"] == pytest.approx(1000 / 32)
    assert p["axis_scale"] == pytest.approx((2 / 64, 1 / 32)) and p["axis_units"] == ("\u00b5m", "\u00b5m")
    m = p["meta"]
    assert m["scan_rate_hz"] == pytest.approx(0.996) and m["mode"] == "Tapping" and m["tip"] == "TIP-7" and m["setpoint"] == "250 mV (amplitude)"
    assert m["original_z_unit"] == "nm" and m["line_direction"] == "Retrace" and "row 0 is the top" in m["orientation"] and "Sens. Zsens" in m["z_scale"]
    json.dumps(m)


def test_nanoscope_every_channel_with_its_own_scale_and_unit():
    raws = [pattern(seed=i) for i in range(5)]
    trace = dict(HEIGHT, direction="Trace")
    planes = native_spm.read("scan.001", nanoscope_bytes([HEIGHT, SENSOR, PHASE, AMPLITUDE, trace], raws, size="500 500 nm"))
    assert [p["title"] for p in planes] == ["Height (Retrace)", "Height Sensor", "Phase", "Amplitude", "Height (Trace)"]
    assert [p["z_unit"] for p in planes] == ["nm", "nm", "deg", "nm", "nm"]
    assert np.allclose(planes[0]["data"], raws[0] * 1e-3)
    assert np.allclose(planes[1]["data"], raws[1] * 5e-3)  # 32-bit samples and the ZsensSens sensitivity, not Zsens
    assert np.allclose(planes[2]["data"], raws[2] * 360 / 65536) and "original_z_unit" not in planes[2]["meta"]
    assert np.allclose(planes[3]["data"], raws[3] * 2e-3)  # hard value in mV, sensitivity in nm/V
    assert np.allclose(planes[4]["data"], raws[4] * 1e-3)
    assert all(p["dx_nm"] == pytest.approx(500 / 64) and p["dy_nm"] == pytest.approx(500 / 32) for p in planes)  # square scan, 64 x 32 samples


def test_nanoscope_hard_value_rules_and_32_bit_storage():
    raw = pattern()
    # Version 9.2 and later store 32-bit integers while Bytes/pixel still says 2 and still sets the scale.
    (p,) = native_spm.read("a.spm", nanoscope_bytes([HEIGHT], [raw], width=4))
    assert np.allclose(p["data"], raw * 1e-3)
    # The hard scale in parentheses is the one of the original capture: when it disagrees with the hard value it is ignored.
    (q,) = native_spm.read("a.spm", nanoscope_bytes([HEIGHT], [raw], bogus_hard_scale=0.0000000245))
    assert np.allclose(q["data"], raw * 1e-3) and "ignored" in q["meta"]["z_scale_warning"]
    # A channel whose soft scale is redefined in the scan list uses that one: Potential stays in volts.
    (v,) = native_spm.read("a.spm", nanoscope_bytes([dict(HEIGHT, name="Potential", soft="Sens. Potential", hard=20.0)], [raw]))
    assert v["z_unit"] == "V" and np.allclose(v["data"], raw * 20 / 65536)
    # One scan size and an aspect ratio 2:1 (fast:slow) give the slow axis.
    (r,) = native_spm.read("a.spm", nanoscope_bytes([HEIGHT], [raw], size="500 nm", aspect="2:1"))
    assert r["dx_nm"] == pytest.approx(500 / 64) and r["dy_nm"] == pytest.approx(250 / 32)


def test_nanoscope_damaged_files_are_refused_cleanly():
    good = nanoscope_bytes([HEIGHT, PHASE], [pattern(), pattern()])
    force = good.replace(b"\\*File list\r", b"\\*Force file list\r").replace(b"\\*Ciao image list", b"\\*Ciao force image list")
    blobs = [
        b"",
        b"\\*File list\r\n\\Version: 0x09300201\r\n",  # header without its end
        good[:3000],  # header cut
        good[:4096],  # no pixels at all
        good[:-1],  # last channel one byte short
        good[: 4096 + 64 * 32 * 2 + 10],  # second channel missing
        good.replace(b"\\Data offset: 4096", b"\\Data offset: 999999999"),
        good.replace(b"\\Data offset: 4096", b"\\Data offset: -4"),
        good.replace(b"\\Samps/line: 64", b"\\Samps/line: 99999").replace(b"\\Number of lines: 32", b"\\Number of lines: 99999"),
        good.replace(b"\\Samps/line: 64", b"\\Samps/line: 70"),  # data length no longer matches the image size
        good.replace(b"\\Samps/line: 64", b"\\Samps/line: none"),
        good.replace(b"\\*Ciao image list", b"\\*Ciao other list"),  # no image at all
        force,
        b"\x05\x00" + bytes(500),  # an Igor wave under a Nanoscope name
    ]
    for blob in blobs:
        for name in ("a.spm", "a.000"):
            with pytest.raises(HTTPException) as e:
                native_spm.read(name, blob)
            assert e.value.status_code == 422 and len(e.value.detail) > 20
    with pytest.raises(HTTPException, match="force curves"):
        native_spm.read("a.spm", force)
    with pytest.raises(HTTPException, match="truncated"):
        native_spm.read("a.spm", good[:-1])


def test_names_accepted():
    assert native_spm.EXTENSIONS[:2] == (".spm", ".ibw")
    assert all(native_spm.matches(n) for n in ("a.spm", "A.SPM", "wave.ibw", "scan.000", "scan.042", "dir/scan.999", "scan.sxm", "SCAN.SXM"))
    assert not any(native_spm.matches(n) for n in ("a.tif", "scan.0001", "scan.12", "a.gwy", "000", "scan.00a", "a.sxm.txt", "a.3ds", "a.dat"))


# --- Igor binary wave -----------------------------------------------------------------------------------------------------


def ibw_bytes(wave, labels=(), step=(2e-9, 5e-9), data_unit="m", dim_units=("m", "m"), note="", order="<", name="scan0001", kind=None, garbage=True, lead=True):
    """A version 5 Igor binary wave from technical note TN003. `wave` is indexed as in Igor: wave[x, y] or wave[x, y, layer], stored column-major."""
    dtype = np.dtype(wave.dtype).newbyteorder(order)
    code = kind if kind is not None else {"f4": 2, "f8": 4, "i2": 0x10, "i4": 0x20, "u2": 0x50}[np.dtype(wave.dtype).str[1:]]
    data = wave.astype(dtype).ravel(order="F").tobytes()
    dims = list(wave.shape) + [0] * (4 - wave.ndim)
    note = note.encode("latin-1")
    # Asylum leaves the remains of longer names after the terminator of a label: a reader must stop at the first zero byte.
    tail = b"\0race" if garbage else b"\0"
    label = b"".join(((t.encode() + tail).ljust(32, b"\0")) for t in (("",) if lead else ()) + tuple(labels)) if labels else b""
    label_sizes = [0, 0, 0, 0]
    label_sizes[wave.ndim - 1] = len(label)
    head = bytearray(320)
    struct.pack_into(order + "ih", head, 12, wave.size, code)
    head[28 : 28 + len(name)] = name.encode()
    struct.pack_into(order + "4i", head, 68, *dims)
    struct.pack_into(order + "4d", head, 84, *(list(step) + [1.0] * (4 - len(step))))
    struct.pack_into(order + "4d", head, 116, 0.0, 0.0, 0.0, 0.0)
    head[148 : 148 + len(data_unit)] = data_unit.encode()
    for i, u in enumerate(dim_units):
        head[152 + 4 * i : 152 + 4 * i + len(u)] = u.encode()
    first = bytearray(struct.pack(order + "hhiiii4i4iiii", 5, 0, 320 + len(data), 0, len(note), 0, 0, 0, 0, 0, *label_sizes, 0, 0, 0))
    total = sum(struct.unpack(order + "192h", bytes(first + head))) & 0xFFFF  # the 16-bit words of both headers must sum to zero
    struct.pack_into(order + "H", first, 2, (-total) & 0xFFFF)
    return bytes(first + head) + data + note + label


def igor_wave(nx=6, ny=4):
    """Three layers indexed [x, y, layer]: height in metres, phase in degrees, an auxiliary input in volts; nothing symmetric."""
    x, y = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
    return np.stack([(x + 10 * y) * 1e-9, 90 + x - 3 * y, 0.5 * x + 0.01 * y], axis=2).astype("f4")


NOTE = "ScanSize: 1e-08\rFastScanSize: 1e-08\rSlowScanSize: 1.5e-08\rScanRate: 2.0032\rImagingMode: AC Mode\rAmplitudeSetpointVolts: 0.8\rUserIn0Unit: V\rMicroscopeModel:Cypher\rScanRate: 9\r"


def test_igor_channels_heights_orientation_and_pixel_size():
    w = igor_wave()
    planes = native_spm.read("scan.ibw", ibw_bytes(w, ("HeightRetrace", "PhaseRetrace", "UserIn0Retrace"), note=NOTE))
    assert [p["title"] for p in planes] == ["HeightRetrace", "PhaseRetrace", "UserIn0Retrace"]  # names end at their terminator
    assert [p["z_unit"] for p in planes] == ["nm", "deg", "V"]
    h = planes[0]
    assert h["data"].shape == (4, 6) and h["data"].dtype == np.float64  # [y, x]
    # Igor has y upward: the height x + 10 y nm is largest in the top row and grows to the right.
    assert np.allclose(h["data"], np.add.outer(10.0 * np.arange(4)[::-1], np.arange(6)), rtol=1e-6)
    assert h["data"][0, 5] == pytest.approx(35) and h["data"][3, 0] == pytest.approx(0, abs=1e-9)
    assert h["dx_nm"] == pytest.approx(2) and h["dy_nm"] == pytest.approx(5) and h["axis_scale"] == pytest.approx((2e-9, 5e-9)) and h["axis_units"] == ("m", "m")
    assert np.allclose(planes[1]["data"], np.flipud(w[:, :, 1].T)) and planes[1]["data"].dtype == np.float32
    assert np.allclose(planes[2]["data"], np.flipud(w[:, :, 2].T)) and planes[2]["meta"]["z_unit_source"] == "unit stated in the note"
    m = h["meta"]
    assert m["scan_rate_hz"] == pytest.approx(2.0032) and m["mode"] == "AC Mode" and m["amplitude_setpoint_v"] == pytest.approx(0.8) and m["instrument"] == "Cypher"
    assert m["original_z_unit"] == "m" and m["z_unit_source"] == "channel name" and "row 0 is the top" in m["orientation"]
    json.dumps(m)


def test_igor_channel_names_without_a_leading_dimension_label():
    """Seen in a public Asylum file (Zenodo 7934968, treated_213nm-substrate.ibw): three labels for three layers, none for the dimension."""
    w = igor_wave()
    planes = native_spm.read("scan.ibw", ibw_bytes(w, ("HeightRetrace", "AmplitudeRetrace", "ZSensorRetrace"), note=NOTE, lead=False))
    assert [p["title"] for p in planes] == ["HeightRetrace", "AmplitudeRetrace", "ZSensorRetrace"]
    assert planes[0]["z_unit"] == "nm"
    assert np.allclose(planes[0]["data"], np.add.outer(10.0 * np.arange(4)[::-1], np.arange(6)), rtol=1e-6)


def test_igor_plain_image_byte_order_and_units():
    w = igor_wave()[:, :, 0].astype("f8")
    for order in "<>":
        (p,) = native_spm.read("z.ibw", ibw_bytes(w, order=order, step=(3e-9, 3e-9), name="topo"))
        assert p["title"] == "topo" and p["z_unit"] == "nm" and np.allclose(p["data"], np.flipud(w.T) * 1e9) and p["dx_nm"] == pytest.approx(3)
    # A current image is in amperes: A is not read as angstrom, and nothing is rescaled.
    (c,) = native_spm.read("i.ibw", ibw_bytes(w, data_unit="A"))
    assert c["z_unit"] == "A" and np.array_equal(c["data"], np.flipud(w.T))
    # Layers under unknown names keep their numbers and say that the unit is unknown; a length name over volts is not turned into heights.
    odd = igor_wave()
    odd[:, :, 0] = 1.5
    planes = native_spm.read("o.ibw", ibw_bytes(odd, ("ZSensorTrace", "Mystery", "UserIn0Trace"), note=NOTE))
    assert [p["z_unit"] for p in planes] == ["", "", "V"] and planes[0]["data"].max() == pytest.approx(1.5) and "too large" in planes[0]["meta"]["z_unit_source"]
    # An export of Gwyddion (Zenodo 23348710, np051424_B_Snrich_1micron.ibw): one layer under a free name, no note. The wave header states the unit.
    one = igor_wave()[:, :, :1] * 1e-9
    (g,) = native_spm.read("g.ibw", ibw_bytes(one, ("Detail 4",), data_unit="m", name="gwy2716842538"))
    assert g["title"] == "Detail 4" and g["z_unit"] == "nm" and g["meta"]["original_z_unit"] == "m" and "wave header" in g["meta"]["z_unit_source"]
    assert np.allclose(g["data"], np.flipud(one[:, :, 0].T) * 1e9, rtol=1e-6)
    (v,) = native_spm.read("g.ibw", ibw_bytes(one, ("Amplitude",), data_unit="V"))  # the header, not the name: volts stay volts
    assert v["z_unit"] == "V" and "wave header" in v["meta"]["z_unit_source"] and np.allclose(v["data"], np.flipud(one[:, :, 0].T), rtol=1e-6)
    (d,) = native_spm.read("g.ibw", ibw_bytes(one, ("Phase",), data_unit="m"))  # a length unit over a name that is no length: never a height
    assert d["z_unit"] == "deg" and d["meta"]["z_unit_source"] == "channel name"
    (u,) = native_spm.read("g.ibw", ibw_bytes(one, ("Detail 4",), data_unit=""))
    assert u["z_unit"] == "" and "unit unknown" in u["meta"]["z_unit_source"]
    (a,) = native_spm.read("g.ibw", ibw_bytes(one, ("MysteryRetrace",), data_unit="m"))  # the naming of an Asylum layer: its data unit m says nothing
    assert a["z_unit"] == "" and "not recognised" in a["meta"]["z_unit_source"]
    # A lateral axis that is not a length gives no pixel size.
    (t,) = native_spm.read("t.ibw", ibw_bytes(w, dim_units=("s", "m")))
    assert t["dx_nm"] is None and t["dy_nm"] == pytest.approx(5) and t["axis_units"] == ("s", "m")


def test_igor_damaged_and_non_image_waves_are_refused_cleanly():
    w = igor_wave()
    good = ibw_bytes(w, ("HeightRetrace", "PhaseRetrace", "UserIn0Retrace"), note=NOTE)
    spectra = ibw_bytes(np.zeros((6, 4, 40), "f4"), dim_units=("m", "m", "V"))
    blobs = [
        b"",
        b"\x05",
        good[:100],  # header cut
        good[: 384 + 50],  # samples cut
        good[:-40],  # channel names cut
        ibw_bytes(np.arange(12, dtype="f4").reshape(12, 1)[:, 0]),  # a curve
        ibw_bytes(w[:, :, 0], ("Raw", "Defl", "ZSnsr", "x")),  # a table of labelled curves
        ibw_bytes(w[:, :, 0], kind=3),  # complex numbers
        ibw_bytes(w[:, :, 0], kind=0),  # text
        spectra,
        good[:76] + struct.pack("<i", 7) + good[80:],  # point count does not match the dimensions
        good[:132] + struct.pack("<4i", 60000, 60000, 3, 0) + good[148:],  # sizes far beyond the file
        good[:132] + struct.pack("<4i", -6, 4, 3, 0) + good[148:],
        b"\x02\x00" + good[2:],  # an early version
        b"\x07\x00" + good[2:],
    ]
    for blob in blobs:
        with pytest.raises(HTTPException) as e:
            native_spm.read("a.ibw", blob)
        assert e.value.status_code == 422 and len(e.value.detail) > 20
    with pytest.raises(HTTPException, match="volume of 40 layers along V"):
        native_spm.read("a.ibw", spectra)


# --- Nanonis .sxm ------------------------------------------------------------------------------------------------------------

Z = ("Z", "m", "both")
CURRENT = ("Current", "A", "both")


def sxm_bytes(channels, images, scan_dir="up", size=(8e-9, 2e-9), kind="FLOAT MSBFIRST", scanned=None, partial=0, drop=(), extra=""):
    """A Nanonis scan as the controller writes it. `images` are given as displayed, one per channel and direction in file order
    (row 0 at the top, x to the right); the file stores samples and lines in the order of acquisition.

    `scanned`: lines reached before the scan was stopped, `partial`: samples of the next line that the forward trace still took.
    `drop`: header keys left out.
    """
    rows, cols = images[0].shape
    order = "<" if "LSB" in kind else ">"
    stored, ways = [], [w for _, _, way in channels for w in (("forward", "backward") if way == "both" else (way,))]
    for image, way in zip(images, ways, strict=True):
        a = np.array(image, dtype=np.float32)
        if scan_dir == "up":
            a = a[::-1]  # an upward scan starts with the bottom line
        if way == "backward":
            a = a[:, ::-1]  # the backward trace runs from right to left
        if scanned is not None:
            a = a.copy()
            a[scanned:] = np.nan
            if way == "forward":
                a[scanned, :partial] = np.array(image, dtype=np.float32)[::-1][scanned, :partial] if scan_dir == "up" else image[scanned, :partial]
        stored.append(a.astype(order + "f4").tobytes())
    info = "\tChannel\tName\tUnit\tDirection\tCalibration\tOffset\n" + "".join(f"\t{14 + i}\t{name}\t{unit}\t{way}\t1.000E+0\t0.000E+0\n" for i, (name, unit, way) in enumerate(channels))
    blocks = [
        ("NANONIS_VERSION", "2"),
        ("SCANIT_TYPE", "              " + kind.replace(" ", "            ")),
        ("REC_DATE", " 20.11.2024"),
        ("REC_TIME", "11:43:56"),
        ("ACQ_TIME", "      1521.6"),
        ("SCAN_PIXELS", f"       {cols}       {rows}"),
        ("SCAN_FILE", "C:\\data\\2024-11-20\\STO0094.sxm"),
        ("SCAN_TIME", "             1.500E+0             0.500E+0"),
        ("SCAN_RANGE", f"           {size[0]:.6E}           {size[1]:.6E}"),
        ("SCAN_OFFSET", "             -1.5E-7         4.0E-8"),
        ("SCAN_ANGLE", "            9.000E+1"),
        ("SCAN_DIR", scan_dir),
        ("BIAS", "            -1.000E+0"),
        ("Z-CONTROLLER", "\tName\ton\tSetpoint\tP-gain\tI-gain\tT-const\n\tlog Current\t1\t8.000E-12 A\t6.000E-12 m\t6.000E-8 m/s\t1.000E-4 s"),
        ("COMMENT", "reduced sample\nsecond line"),
        ("Bias>Bias (V)", "-1E+0"),
        ("DATA_INFO", info),
    ]
    text = "".join(f":{key}:\n{value}\n" for key, value in blocks if key not in drop) + extra + ":SCANIT_END:\n\n\n"
    return text.encode("latin-1") + b"\x1a\x04" + b"".join(stored)


def sxm_images(n, rows=12, cols=20):
    """Displayed images without any symmetry, in metres or amperes: `pattern` scaled to nanometres, a different one per plane."""
    return [pattern(rows, cols, seed=i).astype(np.float32) * np.float32(1e-12) * (i + 1) for i in range(n)]


@pytest.mark.parametrize("scan_dir", ["up", "down"])
def test_sxm_both_directions_orientation_units_and_pixel_size(scan_dir):
    shown = sxm_images(4)
    blob = sxm_bytes([Z, CURRENT], shown, scan_dir)
    planes = native_spm.read("scan.sxm", blob)
    assert [p["title"] for p in planes] == ["Z (forward)", "Z (backward)", "Current (forward)", "Current (backward)"]
    assert [p["z_unit"] for p in planes] == ["nm", "nm", "A", "A"] and [p["data"].dtype for p in planes] == [np.float64, np.float64, np.float32, np.float32]
    for p, image, scale in zip(planes, shown, (1e9, 1e9, 1, 1), strict=True):
        assert p["data"].shape == (12, 20) and np.allclose(p["data"], image.astype(np.float64) * scale, rtol=1e-6, atol=0)
        assert np.argmax(p["data"]) == 1 * 20 + 2  # the bright pixel near the top left stays there in every plane: one orientation for all
        assert p["dx_nm"] == pytest.approx(8 / 20) and p["dy_nm"] == pytest.approx(2 / 12) and p["axis_units"] == ("m", "m") and p["axis_scale"] == pytest.approx((8e-9 / 20, 2e-9 / 12))
    # What the file stores is the order of acquisition: the generator is not a mirror image of the reader.
    first = np.frombuffer(blob, ">f4", 20 * 12, blob.index(b"\x1a\x04") + 2).reshape(12, 20)
    assert np.array_equal(first, shown[0][::-1] if scan_dir == "up" else shown[0])
    second = np.frombuffer(blob, ">f4", 20 * 12, blob.index(b"\x1a\x04") + 2 + 4 * 240).reshape(12, 20)
    assert np.array_equal(second[:, ::-1], shown[1][::-1] if scan_dir == "up" else shown[1])
    m = planes[1]["meta"]
    assert m["format"] == "Nanonis SXM" and m["scan_direction"] == scan_dir and m["direction"] == "backward" and "reversed" in m["line_direction"] and m["original_z_unit"] == "m"
    assert m["scan_angle_deg"] == 90 and m["bias_v"] == -1 and m["acquisition_time_s"] == pytest.approx(1521.6) and m["scan_rate_hz"] == pytest.approx(0.5)
    assert m["setpoint"] == "8.000E-12 A (log Current)" and m["feedback"] == "on" and m["comment"] == "reduced sample | second line" and m["scan_file"] == "STO0094.sxm"
    assert m["date"] == "20.11.2024 11:43:56" and m["lines_kept"] == m["lines_total"] == 12 and "partial_frame" not in m and ("reversed" in m["orientation"]) == (scan_dir == "up")
    assert "line_direction" not in planes[0]["meta"] and "original_z_unit" not in planes[2]["meta"]
    json.dumps([p["meta"] for p in planes])
    import native

    assert native.reader("scan.sxm") is native_spm.read and len(native.planes("scan.sxm", blob)) == 4
    assert len(native_spm.read("renamed.spm", blob)) == 4  # recognised by its first line under any accepted name


@pytest.mark.parametrize("scan_dir", ["up", "down"])
def test_sxm_interrupted_scan_keeps_the_scanned_lines(scan_dir):
    shown = sxm_images(4)
    planes = native_spm.read("scan.sxm", sxm_bytes([Z, CURRENT], shown, scan_dir, scanned=5, partial=7))
    assert len(planes) == 4
    for p, image, scale in zip(planes, shown, (1e9, 1e9, 1, 1), strict=True):
        kept = image[-5:] if scan_dir == "up" else image[:5]  # an upward scan has reached the bottom five lines of the frame
        assert p["data"].shape == (5, 20) and np.isfinite(p["data"]).all() and np.allclose(p["data"], kept.astype(np.float64) * scale, rtol=1e-6, atol=0)
        assert p["dy_nm"] == pytest.approx(2 / 12)  # the pixel size is the one of the full frame
        m = p["meta"]
        assert m["lines_kept"] == 5 and m["lines_total"] == 12 and m["partial_frame"].startswith("5 of 12 lines kept") and ("bottom" if scan_dir == "up" else "top") in m["partial_frame"]
    # A channel that was never filled is left out and named; a scan with nothing in it is refused.
    blank = [shown[0], shown[1], np.full_like(shown[2], np.nan), np.full_like(shown[3], np.nan)]
    planes = native_spm.read("scan.sxm", sxm_bytes([Z, CURRENT], blank, scan_dir))
    assert [p["title"] for p in planes] == ["Z (forward)", "Z (backward)"] and "Current (forward), Current (backward)" in planes[0]["meta"]["planes_left_out"]
    for blob in (sxm_bytes([Z, CURRENT], [np.full_like(a, np.nan) for a in shown], scan_dir), sxm_bytes([Z], shown[:2], scan_dir, scanned=0, partial=7)):
        with pytest.raises(HTTPException, match="no complete scan line") as e:
            native_spm.read("scan.sxm", blob)
        assert e.value.status_code == 422


def test_sxm_single_direction_byte_order_and_uncalibrated_lengths():
    shown = sxm_images(4)
    channels = [("Z", "m", "forward"), ("Current", "A", "backward"), ("OC_M1_Freq._Shift", "Hz", "both")]
    for kind in ("FLOAT MSBFIRST", "FLOAT LSBFIRST"):
        planes = native_spm.read("scan.sxm", sxm_bytes(channels, shown, "down", kind=kind))
        assert [(p["title"], p["z_unit"]) for p in planes] == [("Z (forward)", "nm"), ("Current (backward)", "A"), ("OC_M1_Freq._Shift (forward)", "Hz"), ("OC_M1_Freq._Shift (backward)", "Hz")]
        for p, image, scale in zip(planes, shown, (1e9, 1, 1, 1), strict=True):
            assert np.allclose(p["data"], image.astype(np.float64) * scale, rtol=1e-6, atol=0)
    # A file that ends after whole planes (public files exist that list both directions and hold only the forward one).
    blob = sxm_bytes([Z, CURRENT], shown)
    planes = native_spm.read("scan.sxm", blob[: -2 * 4 * 240])
    assert [p["title"] for p in planes] == ["Z (forward)", "Z (backward)"] and "Current (forward), Current (backward)" in planes[0]["meta"]["planes_absent"]
    # An oscillation amplitude of 23 mm is an uncalibrated signal, not a height: no unit rather than nanometres.
    wild = [shown[0], shown[1], np.full_like(shown[2], -0.023), np.full_like(shown[3], -0.023)]
    planes = native_spm.read("scan.sxm", sxm_bytes([Z, ("Amplitude", "m", "both")], wild))
    assert [p["z_unit"] for p in planes] == ["nm", "nm", "", ""] and planes[2]["data"][0, 0] == pytest.approx(-0.023) and "too large" in planes[2]["meta"]["z_unit_source"]
    # Two channels of one name keep distinct titles, long names keep their direction within the forty characters of a file name.
    planes = native_spm.read("scan.sxm", sxm_bytes([Z, Z], shown))
    assert len({p["title"] for p in planes}) == 4
    planes = native_spm.read("scan.sxm", sxm_bytes([("A_very_long_channel_name_of_the_lock-in_amplifier", "V", "both")], shown[:2]))
    assert all(len(p["title"]) <= 40 for p in planes) and planes[1]["title"].endswith("(backward)") and planes[1]["meta"]["channel"].endswith("amplifier")


def test_sxm_damaged_and_unsupported_files_are_refused_cleanly():
    shown = sxm_images(4)
    good = sxm_bytes([Z, CURRENT], shown)
    start = good.index(b"\x1a\x04") + 2
    many = sxm_bytes([Z] * 40, [shown[0][:2, :2]] * 80)
    cases = {
        "empty": (b"", "not a Nanonis scan"),
        "header cut": (good[:300], "does not end"),
        "no marker": (good[: start - 2], "no data marker"),
        "no data": (good[:start], "truncated"),
        "one byte short": (good[:-1], "truncated"),
        "cut inside the second plane": (good[: start + 4 * 240 + 10], "truncated"),
        "integers": (sxm_bytes([Z, CURRENT], shown, kind="INT MSBFIRST"), "INT MSBFIRST are not read"),
        "doubles": (sxm_bytes([Z, CURRENT], shown, kind="DOUBLE LSBFIRST"), "DOUBLE LSBFIRST are not read"),
        "odd order": (sxm_bytes([Z, CURRENT], shown, kind="FLOAT MIDDLE"), "FLOAT MIDDLE are not read"),
        "wrong byte order": (good.replace(b"MSBFIRST", b"LSBFIRST"), "other byte order"),
        "no type": (sxm_bytes([Z, CURRENT], shown, drop=("SCANIT_TYPE",)), "no SCANIT_TYPE"),
        "no pixels": (sxm_bytes([Z, CURRENT], shown, drop=("SCAN_PIXELS",)), "SCAN_PIXELS"),
        "no range": (sxm_bytes([Z, CURRENT], shown, drop=("SCAN_RANGE",)), "SCAN_RANGE"),
        "no channels": (sxm_bytes([Z, CURRENT], shown, drop=("DATA_INFO",)), "DATA_INFO"),
        "channel table without rows": (good.replace(b"\t14\tZ\tm\tboth\t1.000E+0\t0.000E+0\n\t15\tCurrent\tA\tboth\t1.000E+0\t0.000E+0\n", b""), "DATA_INFO"),
        "huge image": (good.replace(b"       20       12", b"   999999   999999"), "too large"),
        "absurd digits": (good.replace(b"       20       12", b"   " + b"9" * 400 + b"   12"), "SCAN_PIXELS"),
        "empty image": (good.replace(b"       20       12", b"       0       12"), "SCAN_PIXELS"),
        "negative image": (good.replace(b"       20       12", b"       -20       12"), "SCAN_PIXELS"),
        "four planes of a large image": (good.replace(b"       20       12", b"     8000     8000"), "too much to decode"),
        "a large image without its data": (good.replace(b"       20       12", b"     4000     4000"), "truncated"),
        "too many planes": (many, "more than 64 planes"),
        "range not a number": (good.replace(b"8.000000E-09", b"NaN"), "SCAN_RANGE"),
        "range zero": (good.replace(b"8.000000E-09", b"0.000000E+00"), "SCAN_RANGE"),
        "direction": (good.replace(b"\tm\tboth\t", b"\tm\tsideways\t"), "sideways"),
        "scan direction": (good.replace(b":SCAN_DIR:\nup\n", b":SCAN_DIR:\nleft\n"), "left"),
        "another format": (b"\\*File list\r\n\\Version: 0x09300201\r\n", "not a Nanonis scan"),
    }
    assert b"8.000000E-09" in good and b":SCAN_DIR:\nup\n" in good and len(many) < 100_000
    for label, (blob, words) in cases.items():
        with pytest.raises(HTTPException) as e:
            native_spm.read("a.sxm", blob)
        assert e.value.status_code == 422 and words in e.value.detail, (label, e.value.detail)
    # Without the scan direction the image is returned as stored and says so; trailing bytes after the planes do no harm.
    planes = native_spm.read("a.sxm", sxm_bytes([Z, CURRENT], shown, "down", drop=("SCAN_DIR",)) + bytes(7))
    assert np.allclose(planes[0]["data"], shown[0].astype(np.float64) * 1e9, rtol=1e-6) and "upside down" in planes[0]["meta"]["orientation"] and "scan_direction" not in planes[0]["meta"]


def test_sxm_hand_built_and_public_files_against_nanonispy_and_pyspm(tmp_path):
    read = pytest.importorskip("nanonispy2.read")
    shown = sxm_images(4)
    path = tmp_path / "hand.sxm"
    path.write_bytes(sxm_bytes([Z, CURRENT], shown, "up"))
    public_file = PUBLIC / "sxm" / "zenodo_12517248__S1a.sxm"  # Zenodo 10.5281/zenodo.12517248, CC BY 4.0: 16 x 16, Z and Current
    for file in [path] + ([public_file] if public_file.exists() else []):
        scan = read.Scan(str(file))  # returns the planes as stored, in the order of acquisition
        planes = native_spm.read(file.name, file.read_bytes())
        assert [p["title"] for p in planes] == ["Z (forward)", "Z (backward)", "Current (forward)", "Current (backward)"]
        assert scan.header["scan_dir"] == "up"
        for p in planes:
            ref = scan.signals[p["meta"]["channel"]][p["meta"]["direction"]][::-1]
            ref = ref[:, ::-1] if p["meta"]["direction"] == "backward" else ref
            assert np.array_equal(ref.astype(np.float64) * (1e9 if p["z_unit"] == "nm" else 1), p["data"].astype(np.float64))
        assert tuple(scan.header["scan_range"] / scan.header["scan_pixels"]) == pytest.approx(planes[0]["axis_scale"])
    pyspm = pytest.importorskip("pySPM")
    ref = pyspm.SXM(str(path)).get_channel("Z", direction="backward")
    assert np.allclose(np.asarray(ref.pixels)[::-1, ::-1] * 1e9, shown[1].astype(np.float64) * 1e9, rtol=1e-6)


# --- ISO 28600 text files ---------------------------------------------------------------------------------------------------


def iso_bytes(images, names=("Height",), units=("m",), size=(8e-9, 2e-9), lateral="m", fast=("X", "left to right"), slow=("Y", "top to bottom"), mode=None, end=True, newline="\n"):
    """An ISO 28600 text file, 128 header lines as numbered in the standard. `images` are given as displayed (row 0 at the top,
    x to the right); the file lists the pixels in the order of the scan that `fast` and `slow` describe."""
    rows, cols = images[0].shape
    mode = mode or ("MAP_SC" if len(images) == 1 else "MAP_MC")
    head = [""] * 128
    head[0], head[1], head[15], head[47], head[53], head[63] = (
        "ISO/TC 201 SPM data transfer format",
        "general information",
        "scan information",
        "environment description",
        "probe description",
        "sample description",
    )
    head[67], head[71], head[86], head[92], head[127] = (
        "single-channel mapping description",
        "spectroscopy description",
        "data treatment description",
        "multi-channel mapping description",
        "end of header",
    )
    head[3], head[6], head[7] = "Test microscope", "written by the test suite", mode
    head[8:15] = ["2024", "11", "20", "11", "43", "56", "1"]
    head[16:23] = ["REGULAR MAPPING", "XYZ closed-loop scanner", "sample XYZ scan", fast[0], fast[1], slow[0], slow[1]]
    head[23:29] = [str(cols), str(rows), lateral, lateral, repr(size[0]), repr(size[1])]
    head[29:38] = ["m", "m", "0", "0", "30", "m/s", "0.0", "Hz", "1.5"]
    head[38:42] = ["AFM tapping", "sample biased", "0.0", "0"]
    head[68], head[69] = names[0], units[0]
    head[87] = "raw data"
    head[93] = str(len(images))
    for i, (name, unit) in enumerate(zip(names, units, strict=True)):
        head[94 + 3 * i], head[95 + 3 * i] = name, unit
    stack = np.stack([np.asarray(a, dtype=float) for a in images], axis=2)
    x_way, y_way = (fast[1], slow[1]) if fast[0] == "X" else (slow[1], fast[1])
    if y_way == "bottom to top":
        stack = stack[::-1]
    if x_way == "right to left":
        stack = stack[:, ::-1]
    if fast[0] == "Y":
        stack = stack.transpose(1, 0, 2)  # a line of the scan is a column of the image
    lines = [", ".join(repr(float(v)) for v in pixel) for pixel in stack.reshape(-1, len(images))]
    return (newline.join(head + lines + (["end of experiment"] if end else [])) + newline).encode("latin-1")


def test_iso28600_heights_units_and_pixel_size():
    shown = pattern(12, 20).astype(float) * 1e-12
    for newline in ("\n", "\r\n"):
        (p,) = native_spm.read("export.spm", iso_bytes([shown], newline=newline))
        assert p["title"] == "Height" and p["z_unit"] == "nm" and p["data"].shape == (12, 20) and np.allclose(p["data"], shown * 1e9, rtol=1e-12)
        assert np.argmax(p["data"]) == 1 * 20 + 2 and p["dx_nm"] == pytest.approx(8 / 20) and p["dy_nm"] == pytest.approx(2 / 12) and p["axis_units"] == ("m", "m")
    m = p["meta"]
    assert m["format"].startswith("ISO 28600") and m["original_z_unit"] == "m" and m["data_treatment"] == "raw data" and m["instrument"] == "Test microscope" and m["mode"] == "AFM tapping"
    assert m["date"] == "2024-11-20 11:43:56" and m["scan_angle_deg"] == 30 and m["scan_rate_hz"] == 1.5 and "bias_v" not in m and "as stored" in m["orientation"]
    json.dumps(m)
    # Units with a prefix, and a channel that is no length: phase stays in degrees, a field of view in micrometres gives nanometres per pixel.
    (q,) = native_spm.read("export.spm", iso_bytes([shown * 1e12], ("Phase (52)",), ("degree",), size=(3.0, 3.0), lateral="um"))
    assert q["z_unit"] == "deg" and np.allclose(q["data"], shown * 1e12) and q["dx_nm"] == pytest.approx(3000 / 20) and "original_z_unit" not in q["meta"]
    (r,) = native_spm.read("export.spm", iso_bytes([shown * 1e9], ("Height",), ("nm",)))
    assert r["z_unit"] == "nm" and np.allclose(r["data"], shown * 1e9)
    # Two channels: one line per pixel, the values separated by commas.
    planes = native_spm.read("export.spm", iso_bytes([shown, shown[::-1] * 7], ("Height", "Current"), ("m", "A")))
    assert [(p["title"], p["z_unit"]) for p in planes] == [("Height", "nm"), ("Current", "A")]
    assert np.allclose(planes[0]["data"], shown * 1e9) and np.allclose(planes[1]["data"], shown[::-1] * 7)
    import native

    assert native.reader("export.spm") is native_spm.read


@pytest.mark.parametrize("fast", [("X", "left to right"), ("X", "right to left"), ("Y", "top to bottom"), ("Y", "bottom to top")])
@pytest.mark.parametrize("other", [0, 1])
def test_iso28600_scan_order_brought_to_the_display(fast, other):
    shown = pattern(12, 20).astype(float) * 1e-12
    slow = ("Y", ("top to bottom", "bottom to top")[other]) if fast[0] == "X" else ("X", ("left to right", "right to left")[other])
    blob = iso_bytes([shown], fast=fast, slow=slow)
    (p,) = native_spm.read("export.spm", blob)
    assert p["data"].shape == (12, 20) and np.allclose(p["data"], shown * 1e9, rtol=1e-12) and np.argmax(p["data"]) == 1 * 20 + 2
    first = float(blob.split(b"\n")[128])  # the first pixel of the file is the corner where that scan starts
    corner = shown[-1 if "bottom to top" in (fast[1], slow[1]) else 0, -1 if "right to left" in (fast[1], slow[1]) else 0]
    assert first == corner and p["meta"]["scan_order"] == f"fast axis {fast[0]} {fast[1]}, slow axis {slow[0]} {slow[1]}"


def test_iso28600_damaged_and_unsupported_files_are_refused_cleanly():
    shown = pattern(12, 20).astype(float) * 1e-12
    good = iso_bytes([shown])
    data = good.index(b"end of header\n") + 14
    cases = {
        "header cut": (good[:300], "fewer than 128 lines"),
        "no end marker": (iso_bytes([shown], end=False), "end of experiment"),
        "cut in the data": (good[: data + 2000], "end of experiment"),
        "values missing": (good[: data + 2000] + b"\nend of experiment\n", "truncated"),
        "one value too many": (good.replace(b"end of experiment", b"1.0\nend of experiment"), "more values"),
        "not numbers": (good[:data] + good[data:].replace(b"e-", b"x-", 1), "not lines of numbers"),
        "undefined value": (good[:data] + b"nan\n" + good[data:].split(b"\n", 1)[1], "undefined"),
        "spectra": (iso_bytes([shown], mode="SPEC_SC"), "spectra"),
        "odd mode": (iso_bytes([shown], mode="MOVIE"), "MOVIE"),
        "list of points": (good.replace(b"REGULAR MAPPING", b"IRREGULAR MAPPING"), "regular grid"),
        "huge image": (good.replace(b"\n20\n12\n", b"\n99999\n99999\n"), "too large"),
        "large image without data": (good.replace(b"\n20\n12\n", b"\n4000\n4000\n"), "truncated"),
        "no size": (good.replace(b"\n20\n12\n", b"\n\n12\n"), "numbers of X and Y"),
        "negative size": (good.replace(b"\n20\n12\n", b"\n-20\n12\n"), "numbers of X and Y"),
        "direction": (good.replace(b"left to right", b"inside out"), "inside out"),
        "axes": (good.replace(b"\nY\ntop to bottom", b"\nX\ntop to bottom"), "not X and Y"),
        "layout": (good.replace(b"scan information\n", b"scan information\nextra line\n"), "layout"),
        "channel count": (iso_bytes([shown, shown], ("a", "b"), ("m", "m")).replace(b"multi-channel mapping description\n2\n", b"multi-channel mapping description\n99\n"), "number of data channels"),
    }
    assert b"\n20\n12\n" in good and b"REGULAR MAPPING" in good
    for label, (blob, words) in cases.items():
        with pytest.raises(HTTPException) as e:
            native_spm.read("a.spm", blob)
        assert e.value.status_code == 422 and words in e.value.detail, (label, e.value.detail)
    # A file of another kind under the extension .spm is told what it starts with.
    with pytest.raises(HTTPException, match="starts with 'SPIP image file'"):
        native_spm.read("a.spm", b"SPIP image file\r\n" + bytes(200))
    # A field of view that is not a length, or missing: the image is read, without a pixel size.
    (p,) = native_spm.read("a.spm", iso_bytes([shown], lateral="s"))
    assert p["dx_nm"] is None and p["axis_units"] == ("s", "s")


# --- Independent readers ---------------------------------------------------------------------------------------------------


def test_hand_built_files_are_read_alike_by_independent_readers(tmp_path):
    pyspm = pytest.importorskip("pySPM")
    binarywave = pytest.importorskip("igor2.binarywave")
    raws = [pattern(seed=1), pattern(seed=2)]
    path = tmp_path / "hand.spm"
    path.write_bytes(nanoscope_bytes([HEIGHT, SENSOR], raws))
    scan = pyspm.Bruker(str(path))
    planes = native_spm.read(path.name, path.read_bytes())
    for plane, name, raw, step in zip(planes, ("Height", "Height Sensor"), raws, (1e-3, 5e-3)):
        ref = scan.get_channel(name, backward=True, lazy=False)
        assert np.allclose(np.flipud(ref.pixels), plane["data"], rtol=1e-12) and np.allclose(plane["data"], raw * step) and ref.zscale == "nm"
        assert ref.size["real"] == {"x": 2.0, "y": 1.0, "unit": "um"}
    w = igor_wave()
    path = tmp_path / "hand.ibw"
    path.write_bytes(ibw_bytes(w, ("HeightRetrace", "PhaseRetrace", "UserIn0Retrace"), note=NOTE))
    ref = binarywave.load(str(path))["wave"]  # igor2 checks the header checksum
    assert np.array_equal(ref["wData"], w) and ref["note"].decode() == NOTE and list(ref["wave_header"]["sfA"][:2]) == [2e-9, 5e-9]
    for i, plane in enumerate(native_spm.read(path.name, path.read_bytes())):
        assert np.allclose(plane["data"], np.flipud(ref["wData"][:, :, i].T) * (1e9 if i == 0 else 1), rtol=1e-6)


def test_public_nanoscope_files_against_pyspm_and_published_values():
    pyspm = pytest.importorskip("pySPM")
    path = public("minicircle.spm")  # TopoStats tests/resources, LGPL-3.0
    planes = native_spm.read(path.name, path.read_bytes())
    assert [p["title"] for p in planes] == ["Height Sensor", "Peak Force Error", "DMTModulus", "LogDMTModulus", "Adhesion", "Deformation", "Dissipation", "Height"]
    height = planes[-1]
    # The values that the test suites of TopoStats and AFMReader publish for the Height channel of this file.
    assert height["data"].sum() == pytest.approx(30695369.188316286, rel=1e-12) and height["dx_nm"] == pytest.approx(0.4940029296875) and height["z_unit"] == "nm"
    scan = pyspm.Bruker(str(path))
    for plane in planes:
        ref = np.flipud(scan.get_channel(plane["title"], backward=plane["meta"]["line_direction"] == "Retrace", lazy=False).pixels)
        assert ref.shape == plane["data"].shape == (1024, 1024) and np.allclose(ref, plane["data"], rtol=1e-12, atol=0)
    # A file of version 5.31 that pySPM cannot select channels in: its raw decode, scaled as the Nanoscope guide prescribes.
    old = public("old_bruker.002")
    (p,) = native_spm.read(old.name, old.read_bytes())
    raw = np.flipud(pyspm.Bruker(str(old))._get_raw_layer(0))
    assert np.allclose(p["data"], raw * 439.9866 / 65536 * 15.068, rtol=1e-12) and p["dx_nm"] == pytest.approx(15000 / 256) and p["meta"]["mode"] == "Tapping"
    # A file whose header was edited after capture: the stale hard scale would give heights 65536 times too small.
    edited = public("BrukerReader_180524_MAPI-HPA_KPFM_02.0_00006_modified.spm")  # SciFiDatasets, MIT
    planes = native_spm.read(edited.name, edited.read_bytes())
    assert planes[0]["title"] == "Height (Retrace)" and 500 < np.ptp(planes[0]["data"]) < 1000 and "ignored" in planes[0]["meta"]["z_scale_warning"]


def test_public_igor_files_against_igor2_and_afmreader():
    binarywave = pytest.importorskip("igor2.binarywave")
    path = public("minicircle2.ibw")  # TopoStats tests/resources, LGPL-3.0
    planes = native_spm.read(path.name, path.read_bytes())
    wave = binarywave.load(str(path))["wave"]
    assert [p["title"] for p in planes] == ["HeightTrace", "HeightRetrace", "ZSensorTrace", "ZSensorRetrace", "UserIn0Trace", "UserIn0Retrace", "UserIn1Trace", "UserIn1Retrace"]
    assert [p["z_unit"] for p in planes] == ["nm", "nm", "", "", "V", "V", "V", "V"]  # the sensor channels of this file are uncalibrated, not metres
    for i, plane in enumerate(planes):
        assert np.allclose(plane["data"], np.flipud(wave["wData"][:, :, i].T) * (1e9 if plane["z_unit"] == "nm" else 1), rtol=1e-6, atol=0)
        assert plane["axis_scale"] == pytest.approx(tuple(wave["wave_header"]["sfA"][:2])) and plane["dx_nm"] == pytest.approx(800 / 511)
    # The value that the test suite of TopoStats publishes for the height of this file (a single precision sum).
    assert planes[0]["data"].sum() == pytest.approx(-218091520.0, rel=1e-5)
    afmreader = pytest.importorskip("AFMReader.ibw")
    scan = afmreader.load_ibw(path, "HeightTracee")
    assert scan.z_units == "nm" and np.allclose(scan.image, planes[0]["data"], rtol=1e-6, atol=0)
    stack = public("IgorIBWReader_P0089OP0027.ibw")  # SciFiDatasets, MIT
    planes = native_spm.read(stack.name, stack.read_bytes())
    assert [(p["title"], p["z_unit"]) for p in planes] == [("HeightRetrace", "nm"), ("AmplitudeRetrace", "nm"), ("DeflectionRetrace", "nm"), ("PhaseRetrace", "deg"), ("UserIn0Retrace", "V")]
    assert planes[0]["meta"]["instrument"] == "Cypher" and planes[0]["meta"]["scan_rate_hz"] == pytest.approx(1.0016)
