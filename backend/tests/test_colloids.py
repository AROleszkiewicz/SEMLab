import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
import server
from plugins import colloids


def test_held_out_fields():
    names = [f"TEM_colloids_{i:02}.tif" for i in (1, 2, 3)]
    r = TestClient(server.app).post("/api/tool/colloids", json=dict(image=names[0], fields=names[1:], batch="A")).json()
    assert [f["count"] for f in r["by_field"]] == [118, 111, 118]
    assert r["pooled"]["D50"] == pytest.approx(11.03737, abs=0.001)
    assert set(r["provenance"]["inputs"]) == set(names)
    assert len(r["model"]) == 64
    assert all(row["unit"] == "nm" and row["batch"] == "A" for row in r["records"])


def test_rectangular_calibration_and_exclusions():
    a = np.full((100, 100), 200, "uint8")
    a[:15, :15] = a[40:60, 30:70] = a[80:82, 70:72] = 10
    m = dict(pixel=0.5, vendor="SEMLab (derived)")
    r = colloids.run(a, a, m, dict(detector="dark"))
    assert r["by_field"][0]["edge"] == 1
    (q,) = r["records"]
    assert q["box_short"] == pytest.approx(10)
    assert q["box_long"] == pytest.approx(20)
    assert q["aspect"] == pytest.approx(2, abs=0.03)
    assert q["roundness"] != q["circularity"]
    with pytest.raises(HTTPException, match="Calibrate"):
        colloids.run(a, a, m, dict(detector="dark", _fields=[("test", (a, a, {}))]))


def test_user_strokes():
    a = np.full((80, 80), 200, "uint8")
    a[20:60, 20:60] = 20
    m = dict(vendor="SEMLab (derived)")
    p = dict(detector="paint", classes=["dark", "bright"], strokes=[{"class": i, "points": [[x, x]], "width": 8} for i, x in enumerate([40, 8])], _ref=(a, a, m))
    r = colloids.run(a, a, m, p)
    assert r["pooled"]["unit"] == "px" and r["value"] == 1
