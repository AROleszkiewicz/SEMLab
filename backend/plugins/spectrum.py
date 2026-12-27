"""EMSA/MAS Y or XY, or two-column text, in increasing energy order."""

from core import *
import re
from scipy.signal import find_peaks


def parse(text):
    if not isinstance(text, str) or len(text) > 2000000:
        fail("Select a text spectrum under 2 MB.")
    head, values = {}, []
    for line in text.strip().splitlines():
        line = line.strip()
        if line.startswith("#"):
            key, _, val = line[1:].partition(":")
            head[key.strip().upper()] = val.strip().upper()
            if key.strip().upper() == "ENDOFDATA":
                break
        elif line:
            values.extend(float(x) for x in re.split(r"[,;\s]+", line) if x)
    if head.get("DATATYPE") == "Y":
        y = np.array(values)
        x = float(head.get("OFFSET", 0)) + np.arange(len(y)) * float(head["XPERCHAN"])
    else:
        x, y = np.array(values).reshape(-1, 2).T
    if head.get("XUNITS", "KEV") == "EV":
        x = x / 1000
    elif head.get("XUNITS", "KEV") != "KEV":
        fail("Energy must be eV or keV.")
    if not 8 <= len(x) <= 65536 or not np.isfinite([x, y]).all() or np.any(np.diff(x) <= 0) or y.min() < 0:
        fail("Use 8 to 65,536 increasing energy bins and nonnegative counts.")
    return x, y


def run(a, v, m, p):
    x, y = parse(p.get("spectrum", ""))
    centre = float(p.get("energy", 1.74))
    w = float(p.get("halfwidth", 0.08))
    if not 0 < w or not x[0] <= centre - 3 * w < centre + 3 * w <= x[-1]:
        fail("Place the peak and both sidebands inside the spectrum.")
    d = (x - centre) / w
    left, right, mid = (d >= -3) & (d < -1), (d > 1) & (d <= 3), abs(d) <= 1
    if min(left.sum(), right.sum(), mid.sum()) < 2:
        fail("Widen the window to include more channels.")
    bg = np.interp(x[mid], [x[left].mean(), x[right].mean()], [y[left].mean(), y[right].mean()])
    peaks = find_peaks(y, prominence=max(1, 0.03 * np.ptp(y)))[0]
    rows = [dict(energy_keV=float(i), counts=float(j)) for i, j in zip(x, y)]
    stats = [
        result("Gross peak window", y[mid].sum(), "counts"),
        result("Estimated background", bg.sum(), "counts"),
    ]
    stats += [
        result(f"Candidate peak {j + 1}", x[i], "keV")
        for j, i in enumerate(sorted(peaks, key=lambda i: -y[i])[:10])
    ]
    return result(
        "Net peak counts",
        y[mid].sum() - bg.sum(),
        "counts",
        kind="spectrum",
        stats=stats,
        records=rows,
        method=f"User-associated spectrum {p.get('filename', '')}. Window {centre:g} ± {w:g} keV. Linear background through adjacent sideband means. Peak prominence ≥3% of count range and ≥1 count. No overlap correction, element identification or quantification.",
    )
