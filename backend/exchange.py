"""In-memory NeXus/HDF5 export of one raw plane and its recalculated measurement."""

import io
import json
import h5py
import numpy as np


def nexus(a, r, corrected=None):
    buf = io.BytesIO()
    with h5py.File(buf, "w") as f:
        f.attrs["default"] = "entry"
        entry = f.create_group("entry")
        entry.attrs.update(NX_class="NXentry", default="data")
        data = entry.create_group("data")
        data.attrs.update(NX_class="NXdata", signal="raw")
        data.create_dataset("raw", data=a, compression="gzip", shuffle=True)
        record = entry.create_group("analysis")
        record.attrs["NX_class"] = "NXprocess"
        record["program"] = "Nanoveris Studio"
        record["version"] = r["provenance"]["software"]
        record["date"] = r["provenance"]["utc"]
        record["measurement_json"] = json.dumps({k: v for k, v in r.items() if k not in ("illustration", "overlay")}, allow_nan=False)
        if corrected is not None:
            z, dx, dy = corrected[:3]
            record.create_dataset("height", data=z, compression="gzip").attrs["units"] = "nm"
            for name, n, d in [("x", a.shape[1], dx), ("y", a.shape[0], dy)]:
                data.create_dataset(name, data=np.arange(n) * d).attrs["units"] = "nm"
            data.attrs["axes"] = ["y", "x"]
    return buf.getvalue()
