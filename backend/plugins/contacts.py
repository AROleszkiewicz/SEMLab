"""Contact CD and optional inspection against a specified rectangular grid."""

from core import *
from fieldwork import number
from plugins import particles
from scipy.spatial import cKDTree


def run(a, v, m, p):
    r = particles.run(a, v, m, dict(p, split=False))
    qs = r["particles"]
    if not qs:
        fail("No contacts. Check polarity, minimum area and border settings.")
    unit, scale = r["size_unit"], m.get("pixel") or 1
    cd = np.array([q["ecd"] for q in qs])
    stats = [result("Detected", len(cd)), result("Mean CD", cd.mean(), unit)]
    if len(cd) > 1:
        stats.append(result("LCDU (3σ)", 3 * cd.std(ddof=1), unit))
    rows = [
        dict(
            id=q["id"],
            x_px=q["x"],
            y_px=q["y"],
            cd=q["ecd"],
            ellipticity=round(1 - 1 / (q["aspect_ratio"] or 1), 5),
            status="detected",
        )
        for q in qs
    ]
    out = np.zeros((*v.shape, 4), np.uint8)
    for q in qs:
        cv2.polylines(out, [np.array(q["contour"], np.int32)], True, (50, 220, 80, 240), 2)
    if p.get("grid"):
        sx, sy = [number(p, k, 50, 2, 10000) for k in ("pitch_x", "pitch_y")]
        x0, y0 = [number(p, k, 25, 0, 10000) for k in ("x0", "y0")]
        h, w = r["data_height"], v.shape[1]
        xs, ys = np.arange(x0, w, sx), np.arange(y0, h, sy)
        if not 1 <= len(xs) * len(ys) <= 20000:
            fail("Choose a grid with 1 to 20,000 expected sites.")
        xy = np.array([[q["x"], q["y"]] for q in qs])
        tree = cKDTree(xy)
        used, errors, missing = set(), [], 0
        for y in ys:
            for x in xs:
                dist, i = tree.query([x, y])
                if dist < 0.45 * min(sx, sy):
                    used.add(i)
                    errors.append(dist * scale)
                    rows[i].update(status="matched", placement=float(dist * scale), target_x_px=x, target_y_px=y)
                else:
                    missing += 1
                    rows.append(dict(status="unmatched site", target_x_px=x, target_y_px=y))
                    cv2.drawMarker(out, (round(x), round(y)), (10, 40, 255, 255), cv2.MARKER_TILTED_CROSS, 12, 2)
        for i in set(range(len(qs))) - used:
            rows[i]["status"] = "off grid"
        stats += [result("Unmatched sites", missing), result("Off grid", len(qs) - len(used))]
        if errors:
            stats.append(result("RMS placement", np.sqrt(np.mean(np.square(errors))), unit))
    return result(
        "Contact CD",
        cd.mean(),
        unit,
        kind="contacts",
        stats=stats,
        records=rows,
        overlay=png(out),
        method=f"Area-equivalent CD in {unit}; sample SD across all detections. Ellipticity = 1 − min/max Feret. "
        "Grid if enabled: axis-aligned, first centre in pixels, match radius 45% of smaller pitch. Unmatched sites may be merged, clipped or missing. "
        + r["method"],
    )
