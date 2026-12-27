"""Generate trusted exports, replay them, then prove that an edited height and an edited result are detected."""

import json
import tempfile
from pathlib import Path
import h5py
import semlab

DEMO = Path(__file__).resolve().parents[1] / "backend/demo"


def main():
    path = DEMO / "z_afm_step.tif"
    image = semlab.open(path)
    import server
    import exchange
    from plugins.afm import surface
    from semlab.review import review

    a = server.load(image.request, path.name)[0]
    p = dict(dx=1, dy=1, dz=1, height_confirmed=True, task="step", left=25, right=75)
    r = image.run("afm", **p)
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "sample.nxs"
        file.write_bytes(exchange.nexus(a, r, surface(a, p)))
        assert review(file, path)["matched"]
        with h5py.File(file, "r+") as f:
            f["entry/analysis/height"][0, 0] += 2
        assert not review(file, path)["matched"]
        print("Reproduced AFM export and detected edited height plane.")
        cases = [
            ("colloids", "TEM_colloids_01.tif", {}),
            ("assembly", "TEM_colloids_01.tif", {}),
            ("terraces", "z_afm_terraces.tif", dict(dx=2, dy=2, dz=1, height_confirmed=True)),
            ("domains", "z_mfm_stripes.tif", dict(dx=5)),
        ]
        for tool, name, p in cases:
            path = DEMO / name
            image = semlab.open(path)
            r = image.run(tool, **p)
            file = Path(folder) / (tool + ".nxs")
            file.write_bytes(exchange.nexus(server.load(image.request, name)[0], r))
            seen = review(file, path)
            assert seen["matched"], (tool, seen["checks"])
            with h5py.File(file, "r+") as f:
                saved = json.loads(f["entry/analysis/measurement_json"][()])
                saved["value"] = saved["value"] * 1.01 + 1
                del f["entry/analysis/measurement_json"]
                f["entry/analysis/measurement_json"] = json.dumps(saved)
            assert not review(file, path)["matched"], tool
        print("Reproduced nanocrystal, assembly, terrace and domain exports and detected an edited result in each.")


if __name__ == "__main__":
    main()
