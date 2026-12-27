"""TEM readers (.ser, .mrc, .emd): files written by hand here, and cross-checks against ncempy when it is installed."""

import io
import json
import os
import struct
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi import HTTPException

import native_tem
from conftest import needs_processes

h5py = pytest.importorskip("h5py")
PUBLIC = Path(os.environ.get("SEMLAB_TEM_DATA", "/home/user/workspace/public-data/tem"))


@pytest.fixture(autouse=True)
def in_this_process(request, monkeypatch):
    """.emd files are read in this process, which is quick; the tests named after the helper process use the real path."""
    if "helper_process" not in request.node.name:
        monkeypatch.setattr(native_tem, "ISOLATE", False)


def refusal(name, blob):
    with pytest.raises(HTTPException) as e:
        native_tem.read(name, blob)
    assert e.value.status_code == 422
    return e.value.detail


def image(shape=(6, 9), dtype="uint16", seed=0):
    rng = np.random.default_rng(seed)
    return (rng.normal(0, 50, shape) if np.dtype(dtype).kind == "f" else rng.integers(0, 120, shape)).astype(dtype)


# --- TIA series ----------------------------------------------------------------------------------------------------------

SER_CODES = {"uint8": 1, "uint16": 2, "uint32": 3, "int8": 4, "int16": 5, "int32": 6, "float32": 7, "float64": 8, "complex64": 9}


def ser_bytes(frames, sx=2e-10, sy=2e-10, wide=False, when=1456073429, spectra=False):
    """A TIA series assembled from the format description: header, one dimension, offset table, elements and time tags.

    An image is written the way TIA does it, bottom row first.
    """
    q = "<Q" if wide else "<I"
    head = struct.pack("<HHHIIII", 0x4949, 0x0197, 0x0220 if wide else 0x0210, 0x4120 if spectra else 0x4122, 0x4152, len(frames), len(frames))
    dimension = struct.pack("<iddii", len(frames), 0.0, 1.0, 0, 6) + b"Number" + struct.pack("<i", 0)
    table = len(head) + struct.calcsize(q) + 4 + len(dimension)
    head += struct.pack(q, table) + struct.pack("<I", 1) + dimension
    at, elements, tags, data_at, tag_at = table + 2 * struct.calcsize(q) * len(frames), [], [], [], []
    for a in frames:
        if spectra:
            body = struct.pack("<ddihi", 0.0, 5.0, 0, SER_CODES[a.dtype.name], a.size) + a.tobytes()
        else:
            body = struct.pack("<ddiddihii", -1e-8, sx, 0, -1e-8, sy, 0, SER_CODES[a.dtype.name], a.shape[1], a.shape[0]) + a[::-1].tobytes()
        data_at.append(at)
        elements.append(body)
        at += len(body)
    for _ in frames:
        tag_at.append(at)
        tags.append(struct.pack("<II", 0x4152, when))
        at += 8
    return head + b"".join(struct.pack(q, v) for v in data_at + tag_at) + b"".join(elements) + b"".join(tags)


@pytest.mark.parametrize("dtype", ["uint8", "uint16", "int16", "int32", "float32"])
@pytest.mark.parametrize("wide", [False, True])
def test_ser_pixels_scale_and_time(dtype, wide):
    a = image(dtype=dtype)
    (p,) = native_tem.read("x_1.ser", ser_bytes([a], 2e-10, 4e-10, wide))
    assert np.array_equal(p["data"], a) and p["data"].dtype == a.dtype
    assert p["dx_nm"] == pytest.approx(0.2) and p["dy_nm"] == pytest.approx(0.4)
    assert p["axis_scale"] == (2e-10, 4e-10) and p["axis_units"] == ("m", "m")
    assert p["z_unit"] == ("" if dtype == "float32" else "counts")
    assert p["meta"]["acquired"] == "2016-02-21T16:50:29Z" and "frame" not in p["meta"]
    json.dumps(p["meta"])


def test_ser_diffraction_is_never_a_pixel_size():
    (p,) = native_tem.read("d_1.ser", ser_bytes([image()], 1.0e8, 1.0e8))
    assert p["dx_nm"] is None and p["dy_nm"] is None and p["axis_units"] == ("1/m", "1/m") and p["axis_scale"] == (1.0e8, 1.0e8)
    (q,) = native_tem.read("d_1.ser", ser_bytes([image()], 0.0, 0.0))
    assert q["dx_nm"] is None and q["axis_units"] == ("", "") and "calibration" not in q["meta"]


def test_ser_series_gives_the_first_image_and_says_so():
    frames = [image(seed=n) for n in range(3)]
    (p,) = native_tem.read("s_1.ser", ser_bytes(frames))
    assert np.array_equal(p["data"], frames[0]) and p["meta"]["frame"] == "first of 3"


def test_ser_refuses_spectra_complex_and_truncated_files():
    good = ser_bytes([image()])
    assert "spectra" in refusal("e_1.ser", ser_bytes([np.arange(64, dtype="int32")], spectra=True))
    assert "complex" in refusal("c_1.ser", ser_bytes([image().astype("complex64")]))
    for cut in (0, 5, 20, 40, 70, len(good) - 30, len(good) - 9):
        assert "truncated" in refusal("t_1.ser", good[:cut]) or "Not a TIA" in refusal("t_1.ser", good[:cut])
    assert "Not a TIA" in refusal("n_1.ser", b"\x00" * 200)
    huge = bytearray(good)
    table = struct.unpack_from("<I", good, 22)[0]
    struct.pack_into("<ii", huge, struct.unpack_from("<I", good, table)[0] + 42, 20000, 20000)  # the header lies about the size
    assert "megapixels" in refusal("h_1.ser", bytes(huge))


# --- MRC -----------------------------------------------------------------------------------------------------------------

MRC_MODES = {"int8": 0, "int16": 1, "float32": 2, "uint16": 6}


def mrc_bytes(a, cell=(0.0, 0.0), order="<", sections=1, extended=b"", kind=b"\0\0\0\0", mode=None, grid=None, label=b"", imod=(0, 0)):
    """An MRC2014 file written from the standard: 1024 byte header, optional extended header, sections in file order."""
    ny, nx = a.shape
    h = bytearray(1024)
    struct.pack_into(order + "10i", h, 0, nx, ny, sections, MRC_MODES[a.dtype.name] if mode is None else mode, 0, 0, 0, *(grid or (nx, ny, sections)))
    struct.pack_into(order + "6f", h, 40, cell[0], cell[1], 0.0, 90.0, 90.0, 90.0)
    struct.pack_into(order + "3i", h, 64, 1, 2, 3)
    struct.pack_into(order + "3f", h, 76, float(a.min()), float(a.max()), float(a.mean()))
    struct.pack_into(order + "i", h, 92, len(extended))
    h[104:108] = kind
    struct.pack_into(order + "i", h, 108, 20140)
    struct.pack_into(order + "ii", h, 152, *imod)
    h[208:216] = b"MAP " + (b"\x44\x44\0\0" if order == "<" else b"\x11\x11\0\0")
    struct.pack_into(order + "i", h, 220, 1 if label else 0)
    h[224 : 224 + len(label)] = label
    return bytes(h) + extended + a.astype(a.dtype.newbyteorder(order)).tobytes() * sections


@pytest.mark.parametrize("dtype", ["int8", "int16", "float32", "uint16"])
@pytest.mark.parametrize("order", ["<", ">"])
def test_mrc_modes_byte_orders_and_pixel_size(dtype, order):
    a = image(dtype=dtype) - (40 if dtype in ("int8", "int16") else 0)
    a = a.astype(dtype)
    (p,) = native_tem.read("x.mrc", mrc_bytes(a, (9 * 2.5, 6 * 5.0), order, label=b"made by hand"))
    assert np.array_equal(p["data"], a) and p["data"].dtype.kind == a.dtype.kind and p["data"].dtype.itemsize == a.dtype.itemsize
    assert p["dx_nm"] == pytest.approx(0.25) and p["dy_nm"] == pytest.approx(0.5)
    assert p["axis_scale"] == pytest.approx((2.5, 5.0)) and p["axis_units"] == ("A", "A")
    assert p["meta"] == {"label": "made by hand"}


@pytest.mark.parametrize("cell, grid", [((0.0, 0.0), None), ((9.0, 6.0), None), ((-90.0, -60.0), None), ((2.2e20, 2.2e20), None), ((45.0, 30.0), (0, 0, 0)), ((float("nan"), float("nan")), None)])
def test_mrc_without_a_real_calibration_is_uncalibrated(cell, grid):
    (p,) = native_tem.read("x.mrc", mrc_bytes(image(dtype="float32"), cell, grid=grid))
    assert p["dx_nm"] is None and p["dy_nm"] is None and "calibration" in p["meta"]
    json.dumps(p["meta"])


def test_mrc_one_angstrom_default_keeps_the_raw_value_and_explains():
    (p,) = native_tem.read("x.mrc", mrc_bytes(image(), (9.0, 6.0)))
    assert p["axis_scale"] == (1.0, 1.0) and p["dx_nm"] is None and "1 A" in p["meta"]["calibration"]


def test_mrc_extended_header_is_skipped_and_fei_fields_are_read():
    block = bytearray(768)
    struct.pack_into("<ii", block, 0, 768, 0)
    block[20:26] = b"Tecnai"
    struct.pack_into("<d", block, 84, 200000.0)
    struct.pack_into("<d", block, 289, 43000.0)
    struct.pack_into("<d", block, 419, 0.5)
    a = image(dtype="int16")
    (p,) = native_tem.read("x.mrc", mrc_bytes(a, (9 * 3.3, 6 * 3.3), extended=bytes(block), kind=b"FEI1"))
    assert np.array_equal(p["data"], a) and p["dx_nm"] == pytest.approx(0.33)
    assert p["meta"] == {"microscope": "Tecnai", "voltage": "200 kV", "magnification": "43000 x", "exposure": "0.5 s"}
    (q,) = native_tem.read("x.mrc", mrc_bytes(a, (27.0, 18.0), extended=b"\x07" * 96, kind=b"SERI"))
    assert np.array_equal(q["data"], a) and q["meta"] == {}


def test_mrc_bytes_are_signed_unless_imod_says_otherwise():
    a = np.array([[-128, -1, 0], [1, 100, 127]], "int8")
    assert np.array_equal(native_tem.read("x.mrc", mrc_bytes(a))[0]["data"], a)
    assert np.array_equal(native_tem.read("x.mrc", mrc_bytes(a, imod=(1146047817, 1)))[0]["data"], a)
    (p,) = native_tem.read("x.mrc", mrc_bytes(a, imod=(1146047817, 0)))
    assert p["data"].dtype == np.uint8 and np.array_equal(p["data"], a.view("uint8"))


def test_mrc_refuses_stacks_other_modes_and_truncated_files():
    a = image()
    good = mrc_bytes(a, (90.0, 60.0))
    assert "3 sections" in refusal("s.mrc", mrc_bytes(a, sections=3))
    assert "complex" in refusal("c.mrc", mrc_bytes(a, mode=4))
    assert "half precision" in refusal("c.mrc", mrc_bytes(a, mode=12))
    for cut in (0, 100, 1023, 1024, len(good) - 1):
        assert "truncated" in refusal("t.mrc", good[:cut])
    assert "extended header" in refusal("t.mrc", mrc_bytes(a, extended=b"\0" * 64)[:1050])
    assert "Not an MRC" in refusal("n.mrc", b"\x00" * 2048)
    assert "Not an MRC" in refusal("n.mrc", b"\xff" * 2048)
    turned = bytearray(good)
    struct.pack_into("<3i", turned, 64, 2, 1, 3)
    assert "axis order" in refusal("a.mrc", bytes(turned))
    huge = bytearray(good)
    struct.pack_into("<2i", huge, 0, 20000, 20000)
    assert "megapixels" in refusal("h.mrc", bytes(huge))


# --- EMD -----------------------------------------------------------------------------------------------------------------


def velox_metadata(detector="HAADF", size=(2.5e-10, 5e-10), unit="m", camera=False):
    m = {
        "Core": {"MetadataDefinitionVersion": "7.9"},
        "Instrument": {"InstrumentClass": "Titan", "InstrumentModel": "Themis", "InstrumentId": "1"},
        "Acquisition": {"AcquisitionStartDatetime": {"DateTime": "1709189884"}, "SourceType": "XFEG"},
        "Optics": {"AccelerationVoltage": "300000"},
        "Stage": {"Position": {"x": "0", "y": "0", "z": "0"}, "AlphaTilt": "0", "BetaTilt": "0"},
        "Scan": {"DwellTime": "2e-06"},
        "Detectors": {
            "Detector-0": {"DetectorName": "BM-Ceta", "DetectorType": "ImagingDetector", "ExposureTime": "0.25"},
            "Detector-1": {"DetectorName": "HAADF", "DetectorType": "ScanningDetector"},
        },
        "BinaryResult": {"Detector": detector},
    }
    if size:
        m["BinaryResult"].update({"PixelSize": {"width": repr(size[0]), "height": repr(size[1])}, "PixelUnitX": unit, "PixelUnitY": unit})
    if camera:
        m["Optics"]["NominalMagnification"] = "119714.156"
        m["Scan"] = {}
    return m


def velox_bytes(images, extra=None, displays=None):
    """A Velox file as Velox lays it out: /Data/Image/<id>/Data (rows, columns, frames) and a zero padded JSON column per frame."""
    buffer = io.BytesIO()
    with h5py.File(buffer, "w") as h:
        h.create_dataset("Version", data=np.array([b'{"version": "11", "format": "Velox"}'], dtype=object), dtype=h5py.string_dtype())
        data = h.create_group("Data")
        for key, (a, m) in images.items():
            g = data.create_group("Image/" + key)
            g.create_dataset("Data", data=a, chunks=a.shape, compression="gzip")
            raw = json.dumps(m).encode()
            column = np.zeros((len(raw) + 100, a.shape[2]), "uint8")
            column[: len(raw), :] = np.frombuffer(raw, "uint8")[:, None]
            g.create_dataset("Metadata", data=column)
        for key, a in (extra or {}).items():
            data.create_dataset(key + "/Data", data=a)
        for n, (key, title) in enumerate((displays or {}).items()):
            ref = f"/SharedProperties/ImageSeriesDataReference/r{n}"
            h.create_dataset(ref, data=np.array([json.dumps({"dataPath": "/Data/Image/" + key, "frameIndex": 0}).encode()], dtype=object), dtype=h5py.string_dtype())
            h.create_dataset(f"Displays/ImageDisplay/d{n}", data=np.array([json.dumps({"data": ref, "id": title, "title": title}).encode()], dtype=object), dtype=h5py.string_dtype())
    return buffer.getvalue()


def stack(*frames):
    return np.stack(frames, axis=2)


def test_velox_pixels_scale_and_metadata():
    a = image((7, 5))
    (p,) = native_tem.read("v.emd", velox_bytes({"aa": (stack(a), velox_metadata())}))
    assert np.array_equal(p["data"], a) and p["data"].dtype == a.dtype and p["title"] == "HAADF"
    assert p["dx_nm"] == pytest.approx(0.25) and p["dy_nm"] == pytest.approx(0.5)
    assert p["axis_scale"] == (2.5e-10, 5e-10) and p["axis_units"] == ("m", "m") and p["z_unit"] == "counts"
    assert p["meta"] == {"microscope": "Titan Themis", "voltage": "300 kV", "detector": "HAADF", "dwell_time": "2 us", "acquired": "2024-02-29T06:58:04Z"}
    json.dumps(p["meta"])
    (c,) = native_tem.read("v.emd", velox_bytes({"aa": (stack(a.astype("int16")), velox_metadata("BM-Ceta", camera=True))}))
    assert c["meta"]["exposure"] == "0.25 s" and c["meta"]["magnification"] == "119714 x" and "dwell_time" not in c["meta"]


def test_velox_diffraction_and_missing_pixel_size_are_uncalibrated():
    a = image((4, 4), "int16")
    (p,) = native_tem.read("v.emd", velox_bytes({"aa": (stack(a), velox_metadata("BM-Ceta", (1.1e8, 1.1e8), "1/m"))}))
    assert p["dx_nm"] is None and p["dy_nm"] is None and p["axis_units"] == ("1/m", "1/m") and p["axis_scale"] == (1.1e8, 1.1e8)
    (q,) = native_tem.read("v.emd", velox_bytes({"aa": (stack(a.astype("float32")), velox_metadata("Zebra", None))}))
    assert q["dx_nm"] is None and q["axis_units"] == ("", "") and q["axis_scale"] == (0.0, 0.0) and q["z_unit"] == ""
    assert np.array_equal(q["data"], a)


def test_velox_first_frame_of_a_series_and_named_planes():
    frames = [image((5, 6), seed=n) for n in range(3)]
    eds = image((5, 6), "float32", 9)
    blob = velox_bytes(
        {"a1": (stack(*frames), velox_metadata()), "b2": (stack(eds), velox_metadata("SuperXG2")), "c3": (stack(eds + 1), velox_metadata("SuperXG2"))},
        extra={"Spectrum/s1": np.zeros((4096, 1), "uint32")},
        displays={"b2": "Cu"},
    )
    planes = native_tem.read("v.emd", blob)
    assert [p["title"] for p in planes] == ["HAADF", "Cu", "SuperXG2"]
    assert np.array_equal(planes[0]["data"], frames[0]) and planes[0]["meta"]["frame"] == "first of 3"
    assert np.array_equal(planes[1]["data"], eds) and "frame" not in planes[1]["meta"]
    twice = native_tem.read("v.emd", velox_bytes({"a1": (stack(frames[0]), velox_metadata()), "b2": (stack(frames[1]), velox_metadata())}))
    assert [p["title"] for p in twice] == ["HAADF", "HAADF 2"]


def test_velox_refuses_spectra_complex_images_and_damaged_files():
    spectrum = velox_bytes({}, extra={"Spectrum/s1": np.zeros((4096, 1), "uint32")})
    assert "no image" in refusal("s.emd", spectrum) and "Spectrum" in refusal("s.emd", spectrum)
    fft = np.zeros((4, 3, 1), [("realFloatHalfEven", "<f4"), ("imagFloatHalfEven", "<f4")])
    assert "complex" in refusal("f.emd", velox_bytes({"aa": (fft, velox_metadata())}))
    good = velox_bytes({"aa": (stack(image((40, 40))), velox_metadata())})
    for cut in (0, 7, 8, 100, len(good) // 2, len(good) - 1):
        assert "damaged or truncated" in refusal("t.emd", good[:cut]) or "not an HDF5" in refusal("t.emd", good[:cut])
    assert "not an HDF5" in refusal("n.emd", b"PK\x03\x04" + b"\0" * 100)


def berkeley_bytes(a, steps, units, names=("", ""), marker=1, dataset="data", scope=None):
    """A Berkeley EMD file written from the specification: a group marked emd_group_type 1 with data and one dim per axis."""
    buffer = io.BytesIO()
    with h5py.File(buffer, "w") as h:
        h.attrs["version_major"], h.attrs["version_minor"] = 0, 2
        g = h.create_group("data/lattice")
        g.attrs["emd_group_type"] = marker
        g.create_dataset(dataset, data=a)
        for n, (count, step, unit, name) in enumerate(zip(a.shape, steps, units, names), 1):
            d = g.create_dataset(f"dim{n}", data=np.arange(count, dtype="f8") * step)
            d.attrs["name"], d.attrs["units"] = np.bytes_(name), np.bytes_(unit)
        if scope:
            m = h.create_group("microscope")
            for k, v in scope.items():
                m.attrs[k] = v
    return buffer.getvalue()


@pytest.mark.parametrize("unit, nm", [("nm", 1.0), ("[n_m]", 1.0), ("n_m", 1.0), ("um", 1e3), ("[m]", 1e9), ("A", 0.1)])
def test_berkeley_emd_axes_units_and_metadata(unit, nm):
    a = image((6, 9))
    step = (0.4 / nm, 0.2 / nm)  # down the rows, along a row
    (p,) = native_tem.read("b.emd", berkeley_bytes(a, step, (unit, unit), scope={"name": "TEAM 0.5", "high tension": "200000.0", "magnification": "5100000.0"}))
    assert np.array_equal(p["data"], a) and p["title"] == "lattice"
    assert p["dx_nm"] == pytest.approx(0.2) and p["dy_nm"] == pytest.approx(0.4)
    assert p["axis_scale"] == pytest.approx((step[1], step[0])) and p["axis_units"] == (unit, unit)
    assert p["meta"] == {"microscope": "TEAM 0.5", "voltage": "200 kV", "magnification": "5100000 x"}


def test_berkeley_emd_reciprocal_unnamed_and_mislabelled_axes():
    a = image((6, 9), "int32")
    (p,) = native_tem.read("b.emd", berkeley_bytes(a, (0.01, 0.01), ("1/nm", "1/nm")))
    assert p["dx_nm"] is None and p["axis_units"] == ("1/nm", "1/nm") and p["axis_scale"] == pytest.approx((0.01, 0.01))
    (q,) = native_tem.read("b.emd", berkeley_bytes(a, (1.0, 1.0), ("[]", "[]")))
    assert q["dx_nm"] is None and q["meta"] == {}
    (r,) = native_tem.read("b.emd", berkeley_bytes(a, (8.9e6, 8.9e6), ("[m]", "[m]")))  # a diffraction pattern converted from .ser
    assert r["dx_nm"] is None and "reciprocal" in r["meta"]["calibration"] and r["axis_scale"] == pytest.approx((8.9e6, 8.9e6))


def test_berkeley_emd_orientation_follows_axis_names_and_single_frames_are_unwrapped():
    a = image((6, 9), "float32")
    (p,) = native_tem.read("b.emd", berkeley_bytes(a, (0.4, 0.2), ("nm", "nm"), ("Y", "X"), marker="1"))
    assert np.array_equal(p["data"], a) and (p["dx_nm"], p["dy_nm"]) == pytest.approx((0.2, 0.4)) and "orientation" not in p["meta"]
    (q,) = native_tem.read("b.emd", berkeley_bytes(a, (0.4, 0.2), ("[n_m]", "[n_m]"), ("R_x", "R_y"), dataset="realslice"))
    assert np.array_equal(q["data"], a.T) and (q["dx_nm"], q["dy_nm"]) == pytest.approx((0.4, 0.2)) and "transposed" in q["meta"]["orientation"]
    (r,) = native_tem.read("b.emd", berkeley_bytes(a[None], (1.0, 0.4, 0.2), ("[]", "nm", "nm"), ("Number", "y", "x")))
    assert np.array_equal(r["data"], a) and (r["dx_nm"], r["dy_nm"]) == pytest.approx((0.2, 0.4))


def test_berkeley_emd_refuses_stacks_spectra_and_empty_files():
    a = image((6, 9))
    assert "4x6x9" in refusal("s.emd", berkeley_bytes(np.stack([a] * 4), (1, 1, 1), ("", "nm", "nm")))
    assert "no single grayscale image" in refusal("s.emd", berkeley_bytes(np.arange(50), (1,), ("eV",)))
    assert "no single grayscale image" in refusal("s.emd", berkeley_bytes(a.astype("complex64"), (1, 1), ("nm", "nm")))
    assert "no single grayscale image" in refusal("s.emd", berkeley_bytes(a, (1, 1), ("nm", "nm"), marker=2))


def test_emd_without_h5py_says_what_to_install(monkeypatch):
    blob = berkeley_bytes(image(), (1, 1), ("nm", "nm"))
    monkeypatch.setitem(sys.modules, "h5py", None)
    assert "h5py" in refusal("b.emd", blob)


def same(one, other):
    return [{**p, "data": None} for p in one] == [{**p, "data": None} for p in other] and all(p["data"].dtype == q["data"].dtype and np.array_equal(p["data"], q["data"]) for p, q in zip(one, other))


def test_emd_helper_process_gives_the_same_planes_and_refusals(monkeypatch):
    a, eds = image((7, 5)), image((7, 5), "float32", 3)
    files = [
        velox_bytes({"a1": (stack(a, a + 1), velox_metadata()), "b2": (stack(eds), velox_metadata("SuperXG2", (1.1e8, 1.1e8), "1/m"))}, displays={"b2": "Cu"}),
        berkeley_bytes(a.astype(">i4"), (0.4, 0.2), ("nm", "nm"), scope={"name": "TEAM 0.5", "high tension": "200000.0"}),
    ]
    spectrum = velox_bytes({}, extra={"Spectrum/s1": np.zeros((4096, 1), "uint32")})
    assert native_tem.ISOLATE
    apart = [native_tem.read("x.emd", blob) for blob in files]
    said = refusal("s.emd", spectrum)
    monkeypatch.setattr(native_tem, "ISOLATE", False)
    for blob, planes in zip(files, apart):
        assert same(planes, native_tem.read("x.emd", blob))
        assert all(isinstance(p["axis_scale"], tuple) and isinstance(p["axis_units"], tuple) and list(p)[:2] == ["title", "data"] for p in planes)
    assert [p["title"] for p in apart[0]] == ["HAADF", "Cu"] and apart[0][1]["dx_nm"] is None and apart[1][0]["data"].dtype == np.dtype(">i4")
    assert said == refusal("s.emd", spectrum) and "no image" in said
    monkeypatch.setattr(native_tem, "ISOLATE", True)
    monkeypatch.setattr(native_tem, "LIMIT", 20)
    assert "megapixels" in refusal("x.emd", files[1])


@needs_processes  # in a browser tab the file is read in place, so there a file that makes the HDF5 library loop is not stopped
def test_emd_helper_process_that_hangs_crashes_or_answers_nonsense_ends_as_a_refusal(monkeypatch):
    """The HDF5 library can loop for ever or crash on a file damaged inside. Such a helper is stood in for here."""
    blob = berkeley_bytes(image(), (1, 1), ("nm", "nm"))
    monkeypatch.setattr(native_tem, "SECONDS", 1)
    monkeypatch.setattr(native_tem, "WORKER", "import time; time.sleep(60)")
    assert "did not finish" in refusal("b.emd", blob)
    monkeypatch.setattr(native_tem, "SECONDS", 60)
    answers = ["import os; os.abort()", "raise SystemExit(1)", "print('x')", "import sys; sys.stdout.buffer.write(bytes(8) + b'{}')", "import sys; sys.stdout.buffer.write(b'\\xff' * 64)"]
    answers += [
        f"import sys, json, struct; t = json.dumps({{'planes': [{{'dtype': '{d}', 'shape': {shape}}}]}}).encode(); sys.stdout.buffer.write(struct.pack('<Q', len(t)) + t + bytes(8))"
        for d, shape in [("<u2", [4, 4]), ("O", [1, 1]), ("<u2", [-2, -2]), ("<u2", [100000, 100000])]
    ]
    for code in answers:
        monkeypatch.setattr(native_tem, "WORKER", code)
        said = refusal("b.emd", blob)
        assert "stopped unexpectedly" in said or "Could not read the TEM file" in said, code


def test_emd_helper_process_that_cannot_start_leaves_the_reading_to_this_process(monkeypatch):
    a = image()
    blob = berkeley_bytes(a, (0.4, 0.2), ("nm", "nm"))
    monkeypatch.setattr(native_tem, "WORKER", f"raise SystemExit({native_tem.UNAVAILABLE})")
    assert np.array_equal(native_tem.read("b.emd", blob)[0]["data"], a)
    monkeypatch.undo()
    monkeypatch.setattr(sys, "executable", "/nowhere/python")
    assert np.array_equal(native_tem.read("b.emd", blob)[0]["data"], a)


# --- every format ----------------------------------------------------------------------------------------------------------


def test_limit_is_applied_to_every_format(monkeypatch):
    monkeypatch.setattr(native_tem, "LIMIT", 50)
    a = image((8, 8))
    for name, blob in [
        ("a.ser", ser_bytes([a])),
        ("a.mrc", mrc_bytes(a)),
        ("a.emd", velox_bytes({"aa": (stack(a), velox_metadata())})),
        ("a.emd", berkeley_bytes(a, (1, 1), ("nm", "nm"))),
    ]:
        assert "megapixels" in refusal(name, blob)


def test_damaged_files_never_raise_anything_but_a_refusal():
    """Bytes of good files are overwritten at random: the reader returns planes or refuses, and nothing else escapes."""
    rng = np.random.default_rng(7)
    a = image((12, 12))
    block = bytearray(768)
    struct.pack_into("<ii", block, 0, 768, 0)
    goods = [("a.ser", ser_bytes([a, a])), ("a.ser", ser_bytes([a], wide=True)), ("a.mrc", mrc_bytes(a, (30.0, 30.0), extended=bytes(block), kind=b"FEI1", label=b"x"))]
    for name, good in goods:
        for _ in range(400):
            bad = bytearray(good)
            for at in rng.integers(0, min(len(bad), 400), int(rng.integers(1, 6))):
                bad[at] = int(rng.integers(0, 256))
            try:
                planes = native_tem.read(name, bytes(bad[: int(rng.integers(1, len(bad) + 1))] if rng.random() < 0.3 else bad))
            except HTTPException as e:
                assert e.status_code == 422
                continue
            assert all(p["data"].ndim == 2 and p["data"].size <= native_tem.LIMIT for p in planes)
    for name in ("x.ser", "x.mrc", "x.emd", "x.SER", "x.txt"):
        for blob in (b"", b"\x00", b"\x89HDF\r\n\x1a\n", b"\x89HDF\r\n\x1a\n" + b"\xff" * 600, bytes(range(256)) * 8):
            refusal(name, blob)


def test_contract_of_a_plane():
    a = image()
    for name, blob in [
        ("a.ser", ser_bytes([a])),
        ("a.mrc", mrc_bytes(a, (90.0, 60.0))),
        ("a.emd", velox_bytes({"aa": (stack(a), velox_metadata())})),
        ("a.EMD", berkeley_bytes(a, (1, 1), ("nm", "nm"))),
    ]:
        planes = native_tem.read(name, blob)
        assert isinstance(planes, list) and len(planes) == 1
        p = planes[0]
        assert set(p) == {"title", "data", "dx_nm", "dy_nm", "axis_scale", "axis_units", "z_unit", "meta"}
        assert isinstance(p["title"], str) and p["title"] and isinstance(p["data"], np.ndarray) and p["data"].ndim == 2
        assert isinstance(p["dx_nm"], float) and isinstance(p["dy_nm"], float) and isinstance(p["z_unit"], str)
        assert isinstance(p["axis_scale"], tuple) and len(p["axis_scale"]) == 2 and all(isinstance(v, float) for v in p["axis_scale"])
        assert isinstance(p["axis_units"], tuple) and len(p["axis_units"]) == 2 and all(isinstance(v, str) for v in p["axis_units"])
        assert json.loads(json.dumps(p["meta"])) == p["meta"]
    assert native_tem.EXTENSIONS == (".ser", ".mrc", ".emd")


# --- an independent reader -------------------------------------------------------------------------------------------------


def test_hand_built_files_read_the_same_in_ncempy(tmp_path):
    """The files built above are valid for an independent reader, and files written by ncempy read the same here."""
    pytest.importorskip("ncempy")
    from ncempy.io import emd, emdVelox, mrc, ser

    a = image((20, 30))
    path = tmp_path / "hand_1.ser"
    path.write_bytes(ser_bytes([a, a + 1], 2e-10, 4e-10))
    ref = ser.serReader(str(path))
    assert np.array_equal(ref["data"][0], a) and [float(v) for v in ref["pixelSize"]] == pytest.approx([2e-10, 4e-10])  # in file order: x, y

    path = tmp_path / "hand.mrc"
    path.write_bytes(mrc_bytes(a, (30 * 2.5, 20 * 5.0)))
    ref = mrc.mrcReader(str(path))
    assert np.array_equal(ref["data"][0], a) and [float(v) for v in ref["pixelSize"][1:]] == pytest.approx([5.0, 2.5])
    for n, dtype in enumerate(("int8", "int16", "float32", "uint16")):
        b = (image((20, 30), dtype, n) - (30 if dtype == "int8" else 0)).astype(dtype)
        mrc.mrcWriter(str(tmp_path / f"w{n}.mrc"), b[None], (1.0, 5.0, 2.5))
        (p,) = native_tem.read("w.mrc", (tmp_path / f"w{n}.mrc").read_bytes())
        assert np.array_equal(p["data"], b) and p["data"].dtype == b.dtype and (p["dx_nm"], p["dy_nm"]) == pytest.approx((0.25, 0.5))

    path = tmp_path / "hand_velox.emd"
    path.write_bytes(velox_bytes({"aa": (stack(a, a + 1), velox_metadata())}))
    with emdVelox.fileEMDVelox(str(path)) as v:
        data, meta = v.get_dataset(0)
    assert np.array_equal(data[:, :, 0], a) and meta["pixelSize"] == pytest.approx((0.25, 0.5)) and list(meta["pixelUnit"]) == ["nm", "nm"]

    path = tmp_path / "hand_berkeley.emd"
    path.write_bytes(berkeley_bytes(a, (0.4, 0.2), ("nm", "nm"), ("y", "x")))
    ref = emd.emdReader(str(path))
    assert np.array_equal(ref["data"], a) and [float(v) for v in ref["pixelSize"]] == pytest.approx([0.4, 0.2]) and list(ref["pixelUnit"]) == ["nm", "nm"]
    emd.emdWriter(str(tmp_path / "w.emd"), a, pixel_size=(0.4, 0.2), pixel_unit=("nm", "nm"))
    (p,) = native_tem.read("w.emd", (tmp_path / "w.emd").read_bytes())
    assert np.array_equal(p["data"], a) and (p["dx_nm"], p["dy_nm"]) == pytest.approx((0.2, 0.4))


def public_files():
    return sorted(p for p in PUBLIC.rglob("*") if p.suffix.lower() in native_tem.EXTENSIONS) if PUBLIC.is_dir() else []


@pytest.mark.parametrize("path", public_files() or [None], ids=lambda p: p.name if p else "no public files")
def test_public_sample_files_agree_with_ncempy(path):
    """Every public sample file is read like ncempy reads it, or refused where ncempy finds no single real 2D image."""
    if path is None:
        pytest.skip(f"public TEM sample files are not present in {PUBLIC}")
    pytest.importorskip("ncempy")
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    import validate_readers_tem as tool

    try:
        ref, seen = tool.reference(path)
    except Exception as e:  # noqa: BLE001
        ref, seen = [repr(e)], "ncempy cannot read it"
    try:
        mine = native_tem.read(path.name, path.read_bytes())
    except HTTPException as e:
        assert e.status_code == 422 and e.detail
        assert not [r for r in ref if isinstance(r, dict) and r["data"] is not None], f"refused ({e.detail}) but {seen}"
        return
    for p in mine:
        assert p["data"].ndim == 2 and p["data"].size <= native_tem.LIMIT and np.isfinite(p["data"]).all()
        json.dumps(p["meta"])
    assert len({p["title"] for p in mine}) == len(mine)
    if not ref:
        pytest.skip("read here; ncempy finds no data set to compare with")
    assert len(mine) == len(ref), seen
    compared = [tool.compare(m, r) for m, r in zip(mine, ref) if isinstance(r, dict)]
    assert not any(compared), compared
    if len(compared) < len(mine):
        pytest.skip(f"read here; ncempy fails on {len(mine) - len(compared)} of {len(mine)} planes")
