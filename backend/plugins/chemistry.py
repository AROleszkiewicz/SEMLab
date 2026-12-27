"""First-match rules over particle geometry, display contrast and registered map means."""

from core import *
from plugins import particles
import operator
import re


OPS = {">": operator.gt, "<": operator.lt, ">=": operator.ge, "<=": operator.le}


def parse(text, keys):
    rules = []
    if not isinstance(text, str) or len(text) > 4000:
        fail("Supply up to 4,000 characters of classification rules.")
    for line in text.splitlines():
        if not line.strip():
            continue
        label, sep, expression = line.partition(":")
        group = []
        if not sep or not label.strip():
            fail("Use one rule per line: label: A > 10, B < 20")
        for item in expression.split(","):
            hit = re.fullmatch(r"\s*(\w+)(?:/(\w+))?\s*(>=|<=|>|<)\s*(\d+(?:\.\d+)?)\s*", item)
            if not hit:
                fail("Use channel letters, grey or size, then >, >=, < or <= and a nonnegative number.")
            a, b, op, v = hit.groups()
            if a not in keys or (b and b not in keys):
                fail("Unknown channel. Check the selected maps and their order.")
            group.append((a, b, OPS[op], float(v)))
        rules.append((label.strip(), group))
    if not rules:
        fail("Enter at least one rule.")
    return rules


def run(a, v, m, p):
    maps = p.get("_maps", [])
    if not 1 <= len(maps) <= 8:
        fail("Select one to eight registered element maps.")
    r = particles.run(a, v, m, p)
    if not 1 <= len(r["particles"]) <= 5000:
        fail("Choose a field with 1 to 5,000 detected particles.")
    channels = {chr(65 + i): z for i, (_, z) in enumerate(maps)}
    if any(z.shape not in [v.shape, (r["data_height"], v.shape[1])] or z.min() < 0 for z in channels.values()):
        fail("Registered, nonnegative channels must match the SEM pixel grid.")
    rules = parse(p.get("rules"), [*channels, "grey", "size"])
    rows = []
    for q in r["particles"]:
        x, y, w, h = q["bbox"]
        mask = np.zeros((h, w), np.uint8)
        cv2.fillPoly(mask, [np.array(q["contour"], np.int32) - np.int32([x, y])], 1)
        sel = mask.astype(bool)
        vals = {k: float(z[y : y + h, x : x + w][sel].mean()) for k, z in {**channels, "grey": v}.items()}
        vals["size"] = q["ecd"]
        label = "Unclassified"
        for title, conds in rules:
            if all(
                (not b or vals[b] > 0) and op(vals[k] / (vals[b] if b else 1), threshold)
                for k, b, op, threshold in conds
            ):
                label = title
                break
        rows.append(dict(id=q["id"], x_px=q["x"], y_px=q["y"], category=label, **vals))
    stats = [
        result(k, sum(row["category"] == k for row in rows), "particles")
        for k in sorted(set(row["category"] for row in rows))
    ]
    legend = ", ".join(f"{key}={n}" for key, (n, _) in zip(channels, maps))
    return result(
        "Particles screened",
        len(rows),
        "particles",
        stats=stats,
        overlay=r["overlay"],
        kind="chemistry",
        records=rows,
        method=f"First matching rule. {legend}. Mean map intensities inside rasterized contours, grey on display scale, size = ECD ({r['size_unit']}). "
        "Zero denominators do not match. Signal ratios depend on calibration and acquisition. Candidates only, not chemical identification. Rules: "
        + p["rules"],
    )
