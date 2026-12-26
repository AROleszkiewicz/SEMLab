"""Generate a trusted export, replay it, then prove a changed height is detected."""

import tempfile
from pathlib import Path
import h5py
import semlab


def main():
    path = Path(__file__).resolve().parents[1] / "backend/demo/z_afm_step.tif"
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


if __name__ == "__main__":
    main()
