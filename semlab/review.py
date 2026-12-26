"""Read-only review of a trusted SEMLab NeXus export and its original source TIFF."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import h5py
import numpy as np
from . import open as image_open


def digest(file):
    with Path(file).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def equal(x, y):
    if isinstance(x, dict):
        return isinstance(y, dict) and x.keys() == y.keys() and all(equal(v, y[k]) for k, v in x.items())
    if isinstance(x, list):
        return isinstance(y, list) and len(x) == len(y) and all(equal(a, b) for a, b in zip(x, y))
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return bool(np.isclose(x, y, rtol=1e-6, atol=1e-8))
    return x == y


def review(nexus, source):
    source = Path(source)
    with h5py.File(nexus, "r") as f:
        saved = json.loads(f["entry/analysis/measurement_json"][()])
        record = saved["provenance"]
        tool = record["plugin"]
        if tool not in ("afm", "saed", "lattice", "stereo", "powders", "fractions"):
            raise ValueError("Replay needs a self-contained image analysis; external text spectra cannot be reconstructed from their hashes.")
        params = dict(record["params"])
        original = params.pop("image")
        if source.name != original:
            raise ValueError("Use the TIFF with the original file name.")
        for name, expected in record["inputs"].items():
            if not name or Path(name).name != name or name.startswith(".") or digest(source.parent / name) != expected:
                raise ValueError("Input missing or changed: " + name)
        image = image_open(source)
        import server

        native, _, meta = server.load(image.request, original)
        raw = f["entry/data/raw"]
        checks = {"raw_pixels": raw.shape == native.shape and raw.dtype == native.dtype and np.array_equal(raw[:], native)}
        if tool in ("powders", "fractions") and record.get("pixel_nm") != meta.get("pixel"):
            raise ValueError("Workspace calibration differs from the original TIFF. Recreate calibration before comparison.")
        fresh = image.run(tool, **params)
        for name in ("unit", "value", "stats", "records"):
            checks[name] = equal(saved.get(name), fresh.get(name))
        if tool == "afm":
            from plugins.afm import surface

            z, dx, dy = surface(native, params)[:3]
            for path, array in [("analysis/height", z), ("data/x", np.arange(z.shape[1]) * dx), ("data/y", np.arange(z.shape[0]) * dy)]:
                data = f["entry/" + path]
                checks[path] = data.attrs.get("units") == "nm" and data.shape == array.shape and bool(np.allclose(data[:], array, rtol=1e-6, atol=1e-8))
        guidance = {
            "afm": "Verify Z against a step standard. Repeat with different plateau windows or levelling.",
            "lattice": "Inspect harmonics and verify peak spacings with a reference crystal.",
            "saed": "Check centre and the 1/d convention against a diffraction standard.",
            "stereo": "Inspect the vertical residual and independently calibrate both tilts.",
            "powders": "Inspect border choices and compare counts with hand-labelled fields.",
            "fractions": "Inspect thresholds against an independent phase mask.",
        }
        return dict(
            utc=datetime.now(timezone.utc).isoformat(),
            plugin=tool,
            measurement=saved["name"],
            recorded=saved["value"],
            recomputed=fresh["value"],
            unit=fresh["unit"],
            inputs=record["inputs"],
            nexus_sha256=digest(nexus),
            original_software=record["software"],
            replay_software=fresh["provenance"]["software"],
            checks=checks,
            matched=all(checks.values()),
            next_check=guidance[tool],
            scope="Numerical replay, not independent validation, authentication or a digital signature.",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nexus", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--log", type=Path, help="Append a review event to a local .jsonl file")
    args = parser.parse_args()
    try:
        r = review(args.nexus, args.source)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    if args.log:
        if args.log.suffix.lower() != ".jsonl" or args.log.is_symlink() or (args.log.exists() and args.log.stat().st_nlink > 1):
            parser.error("Use a dedicated .jsonl review log, not a linked file.")
        with args.log.open("a", encoding="utf8") as f:
            f.write(json.dumps(r) + "\n")
    print(json.dumps(r, indent=2))
    return 0 if r["matched"] else 1
