import io
import json
import zipfile
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from conftest import DEMO
from plugins import contacts, powders, fractions, correlate, dic, quadrants, spectrum, unmix
from edge_spectrum import spectra
import volumes
import server
import semlab

META = {"vendor": "SEMLab (derived)", "pixel": 2}


def stats(r):
    return {s["name"]: s["value"] for s in r["stats"]}


def test_grid_and_pool():
    v = np.zeros((200, 200), np.uint8)
    for x in range(25, 200, 50):
        for y in range(25, 200, 50):
            if (x, y) != (25, 75):
                cv2.circle(v, (x, y), 10, 255, -1)
    r = contacts.run(v, v, META, dict(grid=True))
    assert stats(r)["Unmatched sites"] == 1 and stats(r)["RMS placement"] == 0
    assert abs(r["value"] - 40) < 1
    r = powders.run(v, v, META, dict(_fields=[("two", (v, v, META))]))
    assert r["value"] == 30 and stats(r)["Sphere volume span"] == 0


def test_points_and_area():
    v = np.zeros((100, 100), np.uint8)
    v[:, 40:] = 255
    r = fractions.run(v, v, META, dict(_fields=[("two", (v, v, META))]))
    assert r["value"] == stats(r)["Point count"] == stats(r)["Area lower 95%"] == 40


def test_bse_periodic():
    x = np.arange(128) * 2
    slope = 5 * 2 * np.pi / 256 * np.cos(2 * np.pi * x / 256)[None, :] * np.ones((96, 1))
    v = np.zeros(slope.shape, np.uint8)
    q = [(n, (z, v, META)) for n, z in zip("LBT", [1 - slope, np.ones_like(slope), np.ones_like(slope)])]
    r = quadrants.run(1 + slope, v, META, dict(_fields=q, gain=1))
    assert r["value"] == pytest.approx(5 / np.sqrt(2), abs=0.0001)
    assert stats(r)["Sz"] == 10


def test_landmarks():
    v = np.zeros((100, 100), np.uint8)
    r = correlate.run(v, v, META, dict(_ref=(v, v, META), pairs="0 0 5 4\n50 0 55 4\n0 50 5 54\n50 50 55 54"))
    assert r["value"] == 0 and np.allclose(np.array(r["transform"])[:2, 2], [5, 4])


def test_strain():
    v = cv2.GaussianBlur(np.random.default_rng(3).integers(0, 256, (400, 400), dtype=np.uint8), (5, 5), 1)
    b = cv2.warpAffine(v, np.float32([[1.01, 0, 0], [0, 1, 0]]), (400, 400))
    r = dic.run(v, v, META, dict(_ref=(b, b, META)))
    assert r["value"] == pytest.approx(0.01, abs=0.001)
    assert abs(stats(r)["Median eyy"]) < 0.001


def test_mosaic():
    a = np.random.default_rng(2).integers(0, 256, (100, 350), dtype=np.uint8)
    out, meta = volumes.mosaic(a[:, :200], a[:, 150:], 25)
    assert meta["dx"] == 150 and np.allclose(out, a)


def test_volume_and_time():
    st = np.ones((5, 40, 40), np.uint8)
    st[:, :, :10] = 0
    st[2, :, 30:] = 0
    r = volumes.analyse(st, 0)
    assert r["through_pct"] == 25 and r["volume_pct"] == 30 and r["components"] == 2
    assert volumes.analyse(st, 0, True)["lowest"]["frame"] in (3, 4)


def test_peak_and_maps():
    y = np.full(100, 10)
    y[50] += 500
    s = "#DATATYPE: Y\n#XUNITS: eV\n#XPERCHAN: 10\n#SPECTRUM:\n" + ",".join(map(str, y)) + "\n#ENDOFDATA:"
    assert spectrum.run(None, None, {}, dict(energy=0.5, spectrum=s))["value"] == 500
    v = np.zeros((100, 100), np.uint8)
    v[:30] = 255
    r = unmix.run(v, v, META, dict(_maps=[("A", v), ("B", 255 - v)]))
    assert sorted([stats(r)["Component 1 area"], stats(r)["Component 2 area"]]) == [30, 70]


def test_psd():
    x = np.arange(1024)
    y = np.sin(2 * np.pi * x / 16)
    r = spectra(x, y, -y, 2, "nm")
    assert max(r["records"], key=lambda q: q["Width"])["frequency"] == pytest.approx(1 / 32)
    assert stats(r)["Width PSD σ"] == pytest.approx(4 / np.sqrt(2), abs=0.01)


def test_public_api_and_crate():
    c = TestClient(server.app)
    n = "demo_particles.tif"
    r = c.post("/api/v1/tool/powders", json=dict(image=n)).json()
    direct = semlab.open(DEMO / n).run("powders")
    assert direct["value"] == r["value"] > 0
    assert r["provenance"]["inputs"] == direct["provenance"]["inputs"]
    assert (
        c.post("/api/batch", json={"images": [n], "steps": [{"tool": "powders"}]}).json()["rows"][0]["value"]
        == r["value"]
    )
    data = c.post("/api/export/crate", json=dict(entries=[dict(r, image=n, tool="powders")]))
    with zipfile.ZipFile(io.BytesIO(data.content)) as z:
        assert z.read("originals/" + n) == (DEMO / n).read_bytes()
        assert z.read("report.pdf").startswith(b"%PDF") and b"diameter" in z.read("results.csv")
        assert json.loads(z.read("provenance.json"))[0]["plugin"] == "powders"
        assert json.loads(z.read("ro-crate-metadata.json"))["@graph"][1]["hasPart"]


def test_user_budget():
    r = server.budget(dict(value=100, unit="nm", u=1), {}, dict(edge=2, quality=3, other=4, cal_pct=1))
    assert r["budget"]["combined"] == pytest.approx(np.sqrt(31), abs=0.00001)
    assert "Largest term: other" in r["budget"]["note"]


def test_diffusion():
    st = np.ones((8, 30, 30), np.uint8)
    st[:, :, :9] = 0
    r = volumes.analyse(st, 0, z_ratio=2)
    assert r["relative_diffusivity"] == pytest.approx(0.3)
    assert r["tortuosity"] == pytest.approx(1)
    st[4] = 1
    assert volumes.analyse(st, 0, z_ratio=2)["tortuosity"] is None


def test_rules():
    from plugins import chemistry

    v = np.zeros((120, 120), np.uint8)
    v[10:30, 10:30] = v[60:80, 60:80] = 255
    x = np.ones_like(v)
    x[:50] = 5
    y = np.ones_like(v)
    params = dict(_maps=[("X", x), ("Y", y)], rules="rich: A/B > 3, grey > 200\nother: A >= 1")
    assert stats(chemistry.run(v, v, META, params)) == dict(rich=1, other=1)


def test_blindspot():
    import process

    clean = np.zeros((96, 96), np.float32)
    clean[:, 48:] = 100
    noisy = clean + np.random.default_rng(3).normal(0, 10, clean.shape).astype(np.float32)
    out, _, _ = process.apply(noisy, 1, [dict(do="blindspot")])
    assert np.std(out - clean) < 6
    residual, _, _ = process.apply(noisy, 1, [dict(do="blindspot", residual=True)])
    assert np.allclose(residual, noisy - out)


def test_watcher(tmp_path):
    import watch

    folder = tmp_path / "input"
    folder.mkdir()
    data = (DEMO / "demo_particles.tif").read_bytes()
    (folder / "a.tif").write_bytes(data)
    recipe = tmp_path / "run.json"
    recipe.write_text(json.dumps(dict(semlab_recipe=1, steps=[dict(tool="contacts")])))
    seen = watch.scan(folder, tmp_path, recipe, {})
    assert not list(tmp_path.glob("*.csv"))
    for _ in range(2):
        watch.scan(folder, tmp_path, recipe, seen)
    assert len(list(tmp_path.glob("*.csv"))) == 1
    assert (folder / "a.tif").read_bytes() == data
