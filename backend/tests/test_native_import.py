"""Native microscope files through the import endpoint: stored name, pixel size, height unit, source record, and a measurement on the result."""

import shutil
import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient

import native
import server
from test_native import gwy_bytes
from test_native_spm import CURRENT, HEIGHT, PHASE, Z, ibw_bytes, nanoscope_bytes, sxm_bytes, sxm_images
from test_native_tem import mrc_bytes, ser_bytes, stack, velox_bytes, velox_metadata


@pytest.fixture
def lab():
    c = TestClient(server.app)
    c.headers["x-visitor-id"] = "native-import-" + uuid.uuid4().hex
    req = type("R", (), {"headers": c.headers, "state": None})()
    try:
        yield c, req
    finally:
        shutil.rmtree(server.store(req), ignore_errors=True)


def step(c, image, pixel):
    r = c.post("/api/tool/afm", json=dict(image=image, dx=pixel, dy=pixel, dz=1, left=25, right=75, task="step", height_confirmed=True))
    assert r.status_code == 200, r.text
    return r.json()["value"]


def test_numbered_nanoscope_scan_keeps_its_number_and_measures_the_step(lab):
    c, req = lab
    raw = np.zeros((64, 64), dtype=int)
    raw[:, 32:] = 12000  # 12000 LSB x 1e-3 nm/LSB: a 12 nm step
    phase = np.add.outer(np.arange(64), np.arange(64)) * 20
    r = c.post("/api/import", files={"file": ("wafer.001", nanoscope_bytes([HEIGHT], [raw], size="640 640 nm"))})
    assert r.status_code == 200 and r.json() == dict(ok=True, created=["wafer_001.tif"], note=None)
    # A second scan of the same sample must not replace the first, and each channel becomes its own image.
    r = c.post("/api/import", files={"file": ("wafer.002", nanoscope_bytes([HEIGHT, PHASE], [raw, phase], size="640 640 nm"))})
    assert r.status_code == 200 and r.json()["created"] == ["wafer_002 - Height.tif", "wafer_002 - Phase.tif"]
    z, _, m = server.load(req, "wafer_001.tif")
    assert m["pixel"] == pytest.approx(10) and np.allclose(z, raw * 1e-3, atol=1e-6)
    assert m["derived"]["parents"] == ["wafer.001"] and "Native import" in m["derived"]["processing"]
    assert step(c, "wafer_001.tif", 10) == pytest.approx(12, abs=0.01)
    assert step(c, "wafer_002 - Height.tif", 10) == pytest.approx(12, abs=0.01)
    events = c.get("/api/audit").json()
    assert events["intact"] and [e["event"] for e in events["entries"]] == ["import", "import", "analysis", "analysis"]
    assert events["entries"][1]["created"] == ["wafer_002 - Height.tif", "wafer_002 - Phase.tif"]


def test_asylum_wave_becomes_one_image_per_channel_in_nanometres(lab):
    c, req = lab
    x = np.arange(64)[:, None] * np.ones(64)[None, :]  # indexed [x, y] as in Igor
    wave = np.stack([np.where(x >= 32, 7e-9, 0.0), 90 + 0.1 * x], axis=2).astype("f4")
    r = c.post("/api/import", files={"file": ("cypher.ibw", ibw_bytes(wave, ("HeightRetrace", "PhaseRetrace"), step=(1e-8, 1e-8)))})
    assert r.status_code == 200 and r.json()["created"] == ["cypher - HeightRetrace.tif", "cypher - PhaseRetrace.tif"]
    z, _, m = server.load(req, "cypher - HeightRetrace.tif")
    assert m["pixel"] == pytest.approx(10) and z.shape == (64, 64)
    assert z[:, :32].max() == pytest.approx(0, abs=1e-6) and z[:, 32:].min() == pytest.approx(7, rel=1e-5)  # metres became nanometres
    assert step(c, "cypher - HeightRetrace.tif", 10) == pytest.approx(7, abs=0.01)


def test_gwyddion_current_channel_stays_in_amperes(lab):
    """Seen in a public Omicron-derived file (Zenodo 13843444, VT211026_A3_0034.gwy): in a Gwyddion unit A is the ampere, not the angstrom."""
    c, req = lab
    current = np.random.default_rng(1).uniform(1.4e-9, 3.9e-9, (32, 32))
    (p,) = native.read("stm.gwy", gwy_bytes(current, 1e-8, 1e-8, "Current [Left]", "A"))
    assert p["z_unit"] == "A" and np.array_equal(p["data"], current) and p["dx_nm"] == pytest.approx(10 / 32)
    # A title is returned as the file stores it (Zenodo 17233127 stores ", 5min 650K (9)" with its leading comma), heights in metres become nanometres.
    (h,) = native.read("stm.gwy", gwy_bytes(current, 1e-8, 1e-8, ", 5min 650K (9)", "m"))
    assert h["title"] == ", 5min 650K (9)" and h["z_unit"] == "nm" and np.allclose(h["data"], current * 1e9)
    r = c.post("/api/import", files={"file": ("stm.gwy", gwy_bytes(current, 1e-8, 1e-8, "Current [Left]", "A"))})
    assert r.status_code == 200 and r.json()["created"] == ["stm.tif"]
    z, _, m = server.load(req, "stm.tif")
    assert z.max() == pytest.approx(current.max(), rel=1e-6)  # not a tenth of it
    assert m["derived"]["processing"].endswith("value_unit A)")


def test_nanonis_scan_becomes_one_image_per_channel_and_direction(lab):
    c, req = lab
    shown = sxm_images(4, 64, 64)
    shown[0][:, 32:] += np.float32(5e-10)  # a step of 0.5 nm in the forward topography
    r = c.post("/api/import", files={"file": ("sto.sxm", sxm_bytes([Z, CURRENT], shown, "up", size=(6.4e-8, 6.4e-8)))})
    assert r.status_code == 200, r.text
    assert r.json()["created"] == ["sto - Z _forward_.tif", "sto - Z _backward_.tif", "sto - Current _forward_.tif", "sto - Current _backward_.tif"]
    z, _, m = server.load(req, "sto - Z _forward_.tif")
    assert m["pixel"] == pytest.approx(1) and np.allclose(z, shown[0].astype(float) * 1e9, atol=1e-5)  # metres became nanometres, the top line is on top
    assert m["derived"]["parents"] == ["sto.sxm"]
    i, _, _ = server.load(req, "sto - Current _backward_.tif")
    assert np.allclose(i, shown[3], rtol=1e-6)  # amperes as stored, mirrored back to the orientation of the forward trace
    r = c.post("/api/import", files={"file": ("cut.sxm", sxm_bytes([Z, CURRENT], shown)[:-9])})
    assert r.status_code == 422 and "truncated" in r.json()["detail"]


def test_files_that_are_not_images_are_refused_with_a_reason(lab):
    c, _ = lab
    r = c.post("/api/import", files={"file": ("curve.ibw", ibw_bytes(np.linspace(0, 1, 50).astype("f4"), step=(1e-9,), dim_units=("m",)))})
    assert r.status_code == 422 and "not an image" in r.json()["detail"]
    r = c.post("/api/import", files={"file": ("notes.003", b"plain text, not a scan")})
    assert r.status_code == 422 and "Nanoscope" in r.json()["detail"]
    assert not [f["name"] for f in c.get("/api/files").json() if f["name"].startswith(("curve", "notes"))]  # a refused file leaves nothing behind


def test_a_file_type_without_a_native_reader_is_named_as_such():
    with pytest.raises(server.HTTPException) as e:
        native.planes("scan.stp", b"WSxM file copyright")
    assert e.value.status_code == 422 and "No native reader" in e.value.detail and "scan.stp" in e.value.detail


def discs(n=256, pitch=60, radius=12):
    """Sixteen dark discs of 24 pixels across on a bright field: a bright-field TEM image of nanocrystals in miniature."""
    y, x = np.mgrid[:n, :n]
    a = np.full((n, n), 3000, "uint16")
    for cy in range(38, n, pitch):
        for cx in range(38, n, pitch):
            a[(y - cy) ** 2 + (x - cx) ** 2 <= radius**2] = 600
    return a


@pytest.mark.parametrize(
    "name, build",
    [
        ("batch7.ser", lambda a: ser_bytes([a], sx=5e-10, sy=5e-10)),
        ("batch7.mrc", lambda a: mrc_bytes(a, (a.shape[1] * 5.0, a.shape[0] * 5.0))),
        ("batch7.emd", lambda a: velox_bytes({"aa": (stack(a), velox_metadata("BM-Ceta", size=(5e-10, 5e-10), camera=True))})),
    ],
)
def test_tem_file_arrives_calibrated_and_gives_the_particle_size(lab, name, build):
    c, req = lab
    a = discs()
    r = c.post("/api/import", files={"file": (name, build(a))})
    assert r.status_code == 200, r.text
    (created,) = r.json()["created"]
    assert created.startswith("batch7") and created.endswith(".tif")
    z, _, m = server.load(req, created)
    assert np.array_equal(z, a) and m["pixel"] == pytest.approx(0.5)  # 5 Å per pixel in every one of the three files
    assert m["derived"]["parents"] == [name] and "Native import" in m["derived"]["processing"]
    r = c.post("/api/tool/colloids", json=dict(image=created, detector="dark", batch="B7"))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["value"] == 16 and out["pooled"]["unit"] == "nm"
    assert out["pooled"]["D50"] == pytest.approx(12.0, rel=0.03)  # 24 pixels of 0.5 nm
    events = c.get("/api/audit").json()
    assert events["intact"] and [e["event"] for e in events["entries"]] == ["import", "analysis"]


def test_tem_spectrum_and_stack_are_refused_and_leave_nothing(lab):
    c, _ = lab
    a = discs(64, 30, 6)
    r = c.post("/api/import", files={"file": ("eels.ser", ser_bytes([np.arange(50, dtype="float32")], spectra=True))})
    assert r.status_code == 422 and "spectr" in r.json()["detail"].lower()
    r = c.post("/api/import", files={"file": ("tilt.mrc", mrc_bytes(a, (320.0, 320.0), sections=5))})
    assert r.status_code == 422 and "5" in r.json()["detail"]
    assert not [f["name"] for f in c.get("/api/files").json() if f["name"].startswith(("eels", "tilt"))]
