"""Frame size: a full 4096 x 4096 camera frame is analysed as it is, larger native frames are block-averaged with a record."""

import io
import shutil
import uuid

import numpy as np
import pytest
import tifffile
from fastapi.testclient import TestClient

import native
import server
from test_native import dm3_bytes


@pytest.fixture
def lab():
    c = TestClient(server.app)
    c.headers["x-visitor-id"] = "frames-" + uuid.uuid4().hex
    req = type("R", (), {"headers": c.headers, "state": None})()
    try:
        yield c, req
    finally:
        shutil.rmtree(server.store(req), ignore_errors=True)


def test_block_average_is_exact_and_only_used_above_the_ceiling():
    a = np.arange(6 * 8, dtype="uint16").reshape(6, 8)
    r, k = native.fit(a)
    assert k == 1 and r is a
    big = np.broadcast_to(np.arange(8200, dtype="uint16") % 7, (4100, 8200))  # 33.6 megapixels, no copy
    r, k = native.fit(big)
    assert k == 2 and r.shape == (2050, 4100) and r.dtype == np.float32
    assert np.allclose(r[0, :6], [(i % 7 + (i + 1) % 7) / 2 for i in range(0, 12, 2)])
    wide = np.broadcast_to(np.uint8(3), (16, 20002))  # a side above 10,000 also needs binning
    r, k = native.fit(wide)
    assert k == 3 and r.shape == (5, 6667) and np.all(r == 3)


def test_full_4k_frame_is_imported_and_analysed_unchanged(lab):
    c, req = lab
    rng = np.random.default_rng(5)
    a = rng.integers(0, 4096, (4096, 4096), dtype="uint16")
    r = c.post("/api/import", files={"file": ("frame.dm3", dm3_bytes(a, 0.02, "nm"))})
    assert r.status_code == 200 and r.json() == dict(ok=True, created=["frame.tif"], note=None)
    native_pixels, _, m = server.load(req, "frame.tif")
    assert np.array_equal(native_pixels, a) and m["pixel"] == pytest.approx(0.02)
    b = io.BytesIO()
    tifffile.imwrite(b, (a >> 4).astype("uint8"), compression="deflate")
    assert c.post("/api/import", files={"file": ("camera.tif", b.getvalue())}).status_code == 200
    assert server.load(req, "camera.tif")[0].shape == (4096, 4096)


def test_larger_native_frame_is_averaged_named_and_logged(lab):
    c, req = lab
    a = (np.arange(4100 * 4100, dtype="uint32") % 4001).astype("uint16").reshape(4100, 4100)
    r = c.post("/api/import", files={"file": ("k3.dm3", dm3_bytes(a, 0.05, "nm"))})
    assert r.status_code == 200
    assert r.json()["created"] == ["k3_bin2.tif"] and "2 × 2 pixel blocks" in r.json()["note"]
    z, _, m = server.load(req, "k3_bin2.tif")
    assert z.shape == (2050, 2050) and m["pixel"] == pytest.approx(0.10)
    assert np.allclose(z, a.reshape(2050, 2, 2050, 2).mean((1, 3)))
    assert "Native import" in m["derived"]["processing"] and "Bin pixels (factor 2)" in m["derived"]["processing"]
    entry = c.get("/api/audit").json()["entries"][-1]
    assert entry["event"] == "import" and entry["binned"] == 2


def test_oversize_plain_tiff_is_refused_with_advice(lab):
    c, _ = lab
    b = io.BytesIO()
    tifffile.imwrite(b, np.zeros((4097, 4096), "uint8"), compression="deflate")
    r = c.post("/api/import", files={"file": ("huge.tif", b.getvalue())})
    assert r.status_code == 422 and "4096" in r.json()["detail"]
