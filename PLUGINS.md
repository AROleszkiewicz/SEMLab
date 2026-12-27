# Writing a SEMLab tool (plugin)

Every analysis tool is one module in `backend/plugins/`. The server loads all modules at start and serves each as
`POST /api/tool/<module name>`; batch runs, the step recorder and the CSV/PDF reports pick it up automatically.

The same execution path is available at `POST /api/v1/tool/<module name>` and in the source tree via `semlab.open(path).run(name, **params)` from backend/. Only install trusted modules: plugins run in the server process. Use `records` for a list of plain dictionaries with scalar values; the Workbench shows a 50-row preview, downloads the whole table and includes it in CSV. Include units in keys or method text. The server adds a provenance record. Test through both the local facade and the HTTP route as in `backend/tests/test_workbench.py`.

```python
"""Mean intensity in a square around a point (example)."""
from core import *            # numpy as np, cv2, fail(), result(), points(), png()
from metrology import data_height


def run(a, v, m, p):
    """a: native image (numpy, original dtype); v: 8-bit display copy; m: metadata (m["pixel"] = nm/px or None);
    p: the JSON request (p["image"], your parameters, and p["points"] for clicks)."""
    (x, y), = points(p, 1, a)                       # validates the click is inside the image
    r = int(p.get("radius", 10))
    if not 1 <= r <= 500:
        fail("Radius must be 1-500 px.")             # 422 with this message, shown to the user
    H = data_height(v)                              # first row of the instrument info bar: never analyse below it
    win = a[max(0, int(y) - r):min(H, int(y) + r + 1), max(0, int(x) - r):int(x) + r + 1]
    return result("Mean intensity", win.mean(), "grey level", u=win.std(ddof=1) / np.sqrt(win.size),
                  kind="spot", n=int(win.size), method=f"Mean of a {2 * r + 1} px square around the click; ± is the standard error.")
```

Rules
- **Never change `a` or the files**: work on copies. Use native data `a` for measurements, `v` only for display.
- **Physical units**: multiply pixel lengths by `m["pixel"]` (nm) when it is set, else report px. Test against the fixtures in `backend/tests/fixtures/` that have a known calibration.
- **Result**: `result(name, value, unit, **extra)`. Useful extras the UI and reports understand: `u` (1σ), `stats` (list of `result(...)`), `method` (one paragraph: what was done and what is not included), `points` (to draw the path), `overlay` (`png(bgra_array)` for a layer), `x`/`series`/`x_unit` (a curve: shown and fitted like a profile), `histogram` (`{"edges", "counts", "unit"}`), `kind` (a short type name). Other numeric fields are still exported to CSV as `<name>: <field>`.
- **Errors**: call `fail("plain sentence")` for anything the user can fix.
- **Extra inputs**: `p["reference"]` (another image name) arrives loaded as `p["_ref"] = (a, v, m)`; `p["maps"]` as `p["_maps"]`; `p["design"]` + `p["layers"]` as `p["polys"]` in drawing units with `p["nm_per_unit"]`.
- **Tests first**: add `backend/tests/test_<tool>.py` with a synthetic image whose answer you know, then `make check`.
- **UI**: add the tool to `spec` in `live.jsx` (key, label, icon, shortcut letter, number of clicks), its settings in the Inspector, and an entry with a live check in `dist/changes.html`.
