"""Compare measured lattice spacings (HRTEM FFT or SAED rings) with candidate phases. A shortlist, never an identification."""

from itertools import product
from math import gcd

from core import *
from process import num

# name, lattice (P, F, I primitive/centred; R rhombohedral in hexagonal axes), a, b, c in Å, γ in degrees.
# Room-temperature literature values. Sources are listed in MICROSCOPY_MODES.md; replace them with your own reference card.
PRESETS = """CsPbBr3 orthorhombic Pnma, P, 8.2676, 11.7744, 8.2210, 90
CsPbBr3 cubic, P, 5.8445, 5.8445, 5.8445, 90
CsPbCl3 cubic, P, 5.605, 5.605, 5.605, 90
CsPbI3 cubic alpha, P, 6.294, 6.294, 6.294, 90
Cs4PbBr6, R, 13.73, 13.73, 17.32, 120
CsPb2Br5 tetragonal, I, 8.45, 8.45, 15.07, 90
PbS rock salt, F, 5.936, 5.936, 5.936, 90
PbSe rock salt, F, 6.117, 6.117, 6.117, 90
CdSe zinc blende, F, 6.05, 6.05, 6.05, 90
CdSe wurtzite, P, 4.299, 4.299, 7.010, 120
InP zinc blende, F, 5.869, 5.869, 5.869, 90
Au fcc, F, 4.0786, 4.0786, 4.0786, 90
SrTiO3 cubic, P, 3.905, 3.905, 3.905, 90"""


def numbers(text, label, limit):
    try:
        out = [float(t) for t in str(text).replace(";", ",").replace("\n", ",").split(",") if t.strip()]
    except ValueError:
        fail(label + " must be numbers separated by commas.")
    if not out or len(out) > limit or not all(np.isfinite(out)) or min(out) <= 0:
        fail(f"Enter 1 to {limit} positive values for {label.lower()}.")
    return out


def cells(text):
    out = []
    for line in str(text).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        part = [s.strip() for s in line.split(",")]
        try:
            name, centring = part[0][:60], part[1].upper()
            a, b, c, gamma = (float(v) for v in part[2:6])
        except (IndexError, ValueError):
            fail("Each phase needs: name, lattice (P, F, I or R), a, b, c in Å, γ in degrees.")
        if not name or centring not in "PFIR" or len(centring) != 1 or not all(0.5 <= v <= 200 for v in (a, b, c)) or gamma not in (90, 120):
            fail(f"Phase '{name}': lattice P, F, I or R, cell edges 0.5 to 200 Å, γ of 90 or 120°.")
        if centring == "R" and gamma != 120:
            fail(f"Phase '{name}': enter rhombohedral cells in hexagonal axes (γ = 120°).")
        out.append((name, centring, a, b, c, gamma))
    if not 1 <= len(out) <= 40:
        fail("List 1 to 40 candidate phases.")
    return out


def allowed(centring, h, k, l):
    if centring == "F":
        return h % 2 == k % 2 == l % 2
    if centring == "I":
        return (h + k + l) % 2 == 0
    if centring == "R":
        return (-h + k + l) % 3 == 0
    return True


def reflections(cell, dmin, limit=6):
    """Unique plane normals (one of each ±pair) as Cartesian reciprocal vectors in 1/Å, with d ≥ dmin."""
    _, centring, a, b, c, gamma = cell
    g = np.radians(gamma)
    # Direct basis with a along x and b in the xy plane; reciprocal basis from the inverse transpose.
    direct = np.array([[a, 0, 0], [b * np.cos(g), b * np.sin(g), 0], [0, 0, c]])
    recip = np.linalg.inv(direct).T
    out = []
    for h, k, l in product(range(-limit, limit + 1), repeat=3):
        if (h, k, l) <= (0, 0, 0) or not allowed(centring, h, k, l):
            continue
        vec = h * recip[0] + k * recip[1] + l * recip[2]
        d = 1 / np.linalg.norm(vec)
        if d >= dmin:
            out.append(((h, k, l), d, vec))
    return out


def family(hkl):
    return "(" + " ".join(str(abs(i)) for i in hkl) + ")"


def zone(h1, h2):
    u = np.cross(h1, h2)
    n = gcd(gcd(abs(int(u[0])), abs(int(u[1]))), abs(int(u[2]))) or 1
    u = u // n
    if tuple(u) < (0, 0, 0):
        u = -u
    return "[" + " ".join(str(int(i)) for i in u) + "]"


def run(a, v, m, p):
    unit = p.get("unit", "nm")
    if unit not in ("nm", "A"):
        fail("Spacings are in nm or Å.")
    measured = [d * (10 if unit == "nm" else 1) for d in numbers(p.get("spacings", ""), "Spacings", 24)]
    if min(measured) < 0.5 or max(measured) > 60:
        fail("Spacings must lie between 0.5 and 60 Å. Check the unit.")
    tol = num(p, "tolerance_pct", 3, 0.1, 15, "Tolerance") / 100
    angle = p.get("angle_deg")
    angle = None if angle in (None, "") else num(p, "angle_deg", None, 1, 179, "Angle between the first two spacings")
    atol = num(p, "angle_tolerance_deg", 2, 0.1, 15, "Angle tolerance")
    if angle is not None and len(measured) < 2:
        fail("An angle needs two spacings.")
    rows, table = [], []
    for cell in cells(p.get("phases") or PRESETS):
        refs = reflections(cell, min(measured) * (1 - tol))
        if len(refs) > 20000:
            fail(f"Phase '{cell[0]}' has too many reflections in range. Raise the smallest spacing.")
        ds = np.array([r[1] for r in refs])
        hits, worst = [], 0.0
        for i, d in enumerate(measured, 1):
            dev = (ds - d) / d
            near = np.flatnonzero(np.abs(dev) <= tol)
            if len(near):
                j = near[np.abs(dev[near]).argmin()]
                hits.append(i)
                worst = max(worst, abs(dev[j]))
                rows.append(dict(phase=cell[0], spacing=i, measured_A=d, plane=family(refs[j][0]), calculated_A=float(ds[j]), deviation_pct=100 * float(dev[j]), alternatives=len({round(float(ds[n]), 4) for n in near}) - 1))
        pair = None
        if angle is not None:
            best = None
            first = [refs[j] for j in np.flatnonzero(np.abs(ds - measured[0]) <= tol * measured[0])]
            second = [refs[j] for j in np.flatnonzero(np.abs(ds - measured[1]) <= tol * measured[1])]
            for (h1, d1, g1), (h2, d2, g2) in product(first, second):
                for sign in (1, -1):
                    cosang = np.clip(sign * (g1 @ g2) * d1 * d2, -1, 1)
                    err = abs(np.degrees(np.arccos(cosang)) - angle)
                    if err <= atol and 1e-6 < abs(cosang) < 1 - 1e-9 or err <= atol and abs(cosang) <= 1e-6:
                        cost = err / atol + abs(d1 - measured[0]) / (tol * measured[0]) + abs(d2 - measured[1]) / (tol * measured[1])
                        if best is None or cost < best[0]:
                            hb = tuple(sign * i for i in h2)
                            best = (cost, f"({' '.join(map(str, h1))}) ∧ ({' '.join(map(str, hb))})", zone(h1, hb), err)
            if best:
                pair = dict(pair=best[1], zone_axis=best[2], angle_error_deg=best[3])
        # Chance level: how much of the log-spacing axis the tolerance windows of this phase cover between the measured extremes.
        span = np.log(max(measured) * (1 + tol) / (min(measured) * (1 - tol)))
        distinct = np.unique(np.round(ds[(ds >= min(measured) * (1 - tol)) & (ds <= max(measured) * (1 + tol))], 4))
        chance = min(1.0, len(distinct) * 2 * tol / max(span, 2 * tol))
        table.append(dict(phase=cell[0], matched=len(hits), of=len(measured), worst_deviation_pct=100 * worst, distinct_spacings_in_range=len(distinct), chance_match_per_spacing=chance, angle_consistent=None if angle is None else bool(pair), **(pair or {})))
    key = lambda r: (-(r["matched"] == r["of"] and r["angle_consistent"] is not False), -r["matched"], r["chance_match_per_spacing"], r["worst_deviation_pct"])
    table.sort(key=key)
    best = table[0]
    full = [r for r in table if r["matched"] == r["of"] and r["angle_consistent"] is not False]
    stats = [result(r["phase"] + (" · zone " + r["zone_axis"] if r.get("zone_axis") else ""), r["matched"], f"of {r['of']} within {100 * tol:g}%") for r in table[:10]]
    stats.append(result("Phases consistent with every input", len(full)))
    return result(
        "Spacings matched by " + best["phase"],
        best["matched"],
        f"of {best['of']}",
        kind="phases",
        records=rows,
        by_phase=table,
        stats=stats,
        method=f"d from the cell and lattice centring only, indices to ±6, tolerance {100 * tol:g}%"
        + (f", interplanar angle {angle:g} ± {atol:g}°" if angle is not None else "")
        + ". Glide-plane and screw-axis absences, structure factors and double diffraction are not applied, so weak or forbidden reflections are listed. "
        "The chance column is the fraction of the spacing range covered by a phase's tolerance windows: near 1 means any spacing would match, so that phase is not discriminated. "
        "Several phases usually fit: decide with a second zone axis, SAED or XRD, and your own reference card. Image calibration error shifts every spacing together.",
    )
