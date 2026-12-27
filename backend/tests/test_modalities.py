import io
import json
import h5py
import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from plugins import afm, lattice, saed, stereo, lines, classify
import server


def test_step_nexus_roundtrip():
    c = TestClient(server.app)
    params = dict(dx=1, dy=2, dz=1, task="step", left=25, right=75, height_confirmed=True)
    name = "z_afm_step.tif"
    r = c.post("/api/tool/afm", json=dict(image=name, **params)).json()
    assert r["value"] == pytest.approx(12, abs=0.0001)
    body = dict(tool="afm", image=name, params=params, inputs=r["provenance"]["inputs"])
    response = c.post("/api/export/nexus", json=body)
    assert response.status_code == 200
    with h5py.File(io.BytesIO(response.content)) as f:
        assert f["entry/data/y"][5] == 10
        assert f["entry/data/raw"].dtype == np.float32
        z = f["entry/analysis/height"][:]
        assert (z[:, 128:] - z[:, :128]).mean() == pytest.approx(12, abs=1e-5)
        assert json.loads(f["entry/analysis/measurement_json"][()])["provenance"]["inputs"] == body["inputs"]
    assert c.post("/api/export/nexus", json=dict(body, inputs={})).status_code == 422


def test_flake_example_gives_three_and_five_layers(monkeypatch):
    """The bundled flake scan is generated with 3 and 5 layers of 0.65 nm; the settings are those of the button in the interface."""
    monkeypatch.setattr(server, "sample_dir", lambda: server.root / "demo")
    params = dict(dx=20, dy=20, dz=1, mode="flakes", unit_nm=0.65, height_confirmed=True)
    made = TestClient(server.app).post("/api/tool/terraces", json=dict(image="z_afm_flake.tif", **params))
    assert made.status_code == 200, made.text
    r = made.json()
    assert r["value"] == pytest.approx(1.95, abs=0.01) and r["cautions"] == []
    assert [q["layers"] for q in r["records"]] == [0, 3, 5]
    assert r["records"][2]["plateau_nm"] == pytest.approx(3.25, abs=0.01)


@pytest.mark.parametrize(
    "tool, image, params",
    [
        ("colloids", "TEM_colloids_01.tif", {}),
        ("assembly", "TEM_colloids_01.tif", {}),
        ("phases", "z_tem_lattice.tif", dict(spacings="0.42, 0.297")),
        ("terraces", "z_afm_terraces.tif", dict(dx=2, dy=2, dz=1, height_confirmed=True)),
        ("domains", "z_mfm_stripes.tif", dict(dx=5)),
        ("transport", "demo_pads.tif", dict(width_nm=400, length_nm=1200)),
    ],
)
def test_group_measurements_export_with_their_raw_plane(tool, image, params, monkeypatch):
    monkeypatch.setattr(server, "sample_dir", lambda: server.root / "demo")
    c = TestClient(server.app)
    made = c.post("/api/tool/" + tool, json=dict(image=image, **params))
    assert made.status_code == 200, made.text
    r = made.json()
    response = c.post("/api/export/nexus", json=dict(tool=tool, image=image, params=params, inputs=r["provenance"]["inputs"]))
    assert response.status_code == 200, response.text
    with h5py.File(io.BytesIO(response.content)) as f:
        assert f["entry/analysis/program"][()].decode() == "Nanoveris Studio"
        saved = json.loads(f["entry/analysis/measurement_json"][()])
        assert saved["kind"] == r["kind"] and saved["provenance"]["inputs"] == r["provenance"]["inputs"]
        assert f["entry/data/raw"].ndim == 2


def test_texture_and_trace():
    y, x = np.mgrid[:80, :128]
    z = 3 * np.sin(2 * np.pi * x / 32)
    p = dict(height_confirmed=True, dx=0.5, dy=0.25, dz=2, level="none")
    assert afm.run(z, z, {}, p)["value"] == pytest.approx(6 / np.sqrt(2), abs=0.0001)
    assert afm.run(z, z, {}, dict(p, task="trace", _ref=(z[:, ::-1],), reverse=True))["value"] == 0
    with pytest.raises(HTTPException):
        afm.run(z, z, {}, dict(p, height_confirmed=False))
    with pytest.raises(HTTPException):
        afm.run(z, z, {}, dict(p, dy=0))
    with pytest.raises(HTTPException):
        afm.run(z, z, {}, dict(p, task="step", left=75, right=50))


def test_step_texture_bias_and_mask():
    y, x = np.mgrid[:256, :256]
    z = 0.04 * x - 0.025 * y + 12 * (x >= 128) + 0.4 * np.sin(2 * np.pi * x / 16)
    p = dict(height_confirmed=True, dx=0.5, dy=1, dz=1, task="step", left=25, right=75)
    assert afm.run(z, z, {}, p)["value"] == pytest.approx(12.5657, abs=0.0001)
    z = np.zeros((32, 32))
    z[5:15, 5:10] = -3
    r = afm.run(z, z, {}, dict(p, task="islands", pits=True, level="none"))
    assert r["value"] == 1 and r["records"][0]["volume_nm3"] == 75


def test_real_and_reciprocal():
    y, x = np.mgrid[:256, :256]
    z = 2 * np.cos(2 * np.pi * x / 8) + np.cos(2 * np.pi * y / 16)
    r = lattice.run(z, z, {}, dict(dx=0.025, dy=0.05))
    assert r["value"] == 0.2 and r["records"][1]["spacing_nm"] == pytest.approx(0.8, abs=0.0001)
    assert r["stats"][0]["value"] == pytest.approx(90, abs=0.001)
    g = lattice.run(z, z, {}, dict(grid=True, pitch_x=16, pitch_y=48))
    assert g["value"] == 2 and g["stats"][0]["value"] == 3
    ring = np.exp(-(((np.hypot(x - 115, y - 127) - 50) / 2) ** 2))
    assert saed.run(ring, ring, {}, dict(cx=115, cy=127, reciprocal=0.1))["value"] == 0.2
    with pytest.raises(HTTPException):
        saed.run(ring, ring, dict(pixel=0.1), {})
    with pytest.raises(HTTPException):
        lattice.run(x * 0, x, {}, dict(dx=1, dy=1))


def test_stereo_and_overlap():
    z = np.zeros((64, 64))
    assert stereo.run(z, z, {}, dict(_ref=(z,), pairs="10 10 12 10\n20 20 32 20", tilt=30, dx=2))["value"] == 20
    x = np.arange(0, 2, 0.005)
    y = 3 + 4 * x + sum(n * np.exp(-0.5 * ((x - c) / 0.05) ** 2) for n, c in [(40, 1), (50, 1.08)])
    p = dict(centres="1,1.08", fwhm=0.05 * np.sqrt(8 * np.log(2)), spectrum="\n".join(f"{a},{b}" for a, b in zip(x, y)))
    fit = lines.run(z, z, {}, p)
    assert fit["stats"][-1]["value"] == 0
    assert fit["stats"][0]["value"] / fit["stats"][1]["value"] == pytest.approx(0.8, abs=0.0001)
    with pytest.raises(HTTPException):
        lines.run(z, z, {}, dict(p, centres="1,1"))


def test_tiles_and_polygons():
    z = np.random.default_rng(7).normal(size=(94, 540)).astype(np.float32)
    z[:, 270:] += 12
    p = dict(classes=["matrix", "film"], strokes=[{"class": k, "points": [[i, 10], [i + 42, 10], [i + 42, 75], [i, 75]], "polygon": True} for k, i in enumerate([20, 450])])
    a, _ = classify.label_image(z, z, p)
    b, d = classify.label_image(z, z, dict(p, tiled=True))
    assert d["n"] == 2 * 43 * 66
    assert np.mean(a == b) > 0.999
    assert np.all(b[:, 447:450] == 1)


def test_desktop_isolation(monkeypatch, tmp_path):
    monkeypatch.setenv("SEMLAB_DATA", str(tmp_path))
    monkeypatch.setenv("SEMLAB_DESKTOP_KEY", "local-test")
    c = TestClient(server.app)
    assert c.get("/api/files").status_code == 403
    assert c.get("/api/files", headers={"X-SEMLab-Desktop": "local-test"}).status_code == 200
    assert (tmp_path / "storage").exists()


def test_reference_mask():
    from plugins import validation

    ref = np.zeros((50, 50), np.uint8)
    ref[3:8, 3:8] = ref[32:37, 32:37] = 255
    pred = ref.copy()
    pred[:10] = 0
    p = dict(image="test", reference="truth", _ref=(ref,))
    r = validation.run(pred, pred, {}, p)
    assert r["value"] == pytest.approx(2 / 3, abs=0.0001)
    assert r["records"][0]["matched"] == 1
    assert validation.run(pred * 0, pred, {}, p)["value"] == 0
    with pytest.raises(HTTPException):
        validation.run(pred, pred, {}, dict(p, image="truth"))


def test_streamed_tracking_dose_and_spectrum(tmp_path, monkeypatch):
    import tifffile

    monkeypatch.setenv("SEMLAB_DATA", str(tmp_path))
    c = TestClient(server.app)

    def upload(data, name):
        b = io.BytesIO()
        tifffile.imwrite(b, data, photometric="minisblack")
        assert c.post("/api/import", files={"file": (name, b.getvalue())}).status_code == 200

    movie = np.full((5, 32, 32), 100, np.uint8)
    for i, frame in enumerate(movie):
        frame[3:9, i : i + 6] = 0
    upload(movie, "movie.tif")
    p = dict(axis="time", name="movie.tif", threshold=5, interval=2, dose=True, current=1, exposure=1, area=1e6)
    r = c.post("/api/series", json=p).json()
    assert len(r["tracks"]) == 5 and r["tracks"][-1]["track"] == 1 and r["tracks"][-1]["travel_px"] == 1
    assert r["records"][-1]["cumulative_e_nm2"] == pytest.approx(31.207545, abs=0.0001)
    assert c.post("/api/series", json=dict(p, exposure=3)).status_code == 422
    cube = np.broadcast_to(np.arange(51)[:, None, None] + 4, (51, 16, 16)).astype(np.uint16).copy()
    cube[25, 1:4] += 100
    upload(cube, "cube.tif")
    r = c.post("/api/series", json=dict(axis="energy", name="cube.tif", start=0, step=0.01, peak=0.25, half=0.04)).json()
    out = next(tmp_path.rglob(r["output"]))
    assert np.allclose(tifffile.imread(out), cube[25].astype(float) - 29)


def test_stream_many_pages():
    from series import reduce_pages

    class Page:
        shape = (16, 16)

        def asarray(self):
            return np.eye(16)

    r, _ = reduce_pages([Page()] * 2000, dict(axis="z", threshold=0.5))
    assert len(r["records"]) == 2000 and r["records"][-1]["dark_pct"] == 93.75
