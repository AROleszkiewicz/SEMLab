"""Group-specific modes on synthetic references with known answers."""

from pathlib import Path

import cv2
import numpy as np
import pytest
import tifffile
from fastapi import HTTPException
from plugins import assembly, colloids, domains, phases, terraces, transport

M = dict(vendor="SEMLab (derived)")
AFM = dict(dx=4, dy=4, dz=1, height_confirmed=True)


def stat(r, name):
    return next(s["value"] for s in r["stats"] if s["name"] == name)


def vicinal(step=0.3905, width=120.0, n=256, px=4.0, noise=0.03):
    rng = np.random.default_rng(1)
    y, x = np.mgrid[:n, :n] * px
    along = x * np.cos(0.3) + y * np.sin(0.3)
    z = step * np.floor(along / width) + 0.004 * x - 0.002 * y + rng.normal(0, noise, (n, n))
    return z.astype("f")


def test_terraces_recover_unit_cell_step_and_miscut():
    a = vicinal()
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert r["value"] == pytest.approx(0.3905, rel=0.02)
    assert stat(r, "Mean terrace width") == pytest.approx(120, rel=0.06)
    assert stat(r, "Miscut") == pytest.approx(np.degrees(np.arctan(0.3905 / 120)), rel=0.06)
    assert stat(r, "Height bunching (0 to 1)") > 0.8
    assert stat(r, "On-terrace Sq") == pytest.approx(0.03, abs=0.01)


def test_terraces_need_confirmed_heights():
    a = vicinal()
    with pytest.raises(HTTPException, match="Confirm"):
        terraces.run(a, a, M, dict(dx=4, dy=4, dz=1, mode="terraces"))


def test_flake_layers_on_tilted_substrate():
    rng = np.random.default_rng(2)
    y, x = np.mgrid[:200, :240] * 4.0
    z = 0.002 * x + 0.001 * y + rng.normal(0, 0.05, x.shape)
    z[40:120, 30:110] += 0.335 + 0.4  # monolayer with a 0.4 nm adsorbate offset
    z[60:160, 150:220] += 3 * 0.335 + 0.4
    r = terraces.run(z.astype("f"), z, M, dict(AFM, mode="flakes", unit_nm=0.335, offset_nm=0.4))
    assert [q["layers"] for q in r["records"]] == [0, 1, 3]
    assert r["records"][2]["plateau_nm"] == pytest.approx(1.405, abs=0.03)
    assert stat(r, "Flake coverage") == pytest.approx(100 * (80 * 80 + 100 * 70) / (200 * 240), abs=1.5)


def test_stripe_domains():
    y, x = np.mgrid[:256, :256]
    rng = np.random.default_rng(3)
    a = np.sign(np.sin(2 * np.pi * (x * np.cos(0.5) + y * np.sin(0.5)) / 16)) * 10 + rng.normal(0, 1, x.shape) + 0.05 * x
    r = domains.run(a.astype("f"), a, M, dict(dx=5))
    assert r["value"] == pytest.approx(80, rel=0.07)
    assert stat(r, "Bright fraction") == pytest.approx(50, abs=3)
    assert stat(r, "Stripe-equivalent width, 1/(wall density)") == pytest.approx(40, rel=0.07)
    assert stat(r, "Wave-vector direction") == pytest.approx(np.degrees(0.5), abs=4)
    assert stat(r, "Spectral anisotropy (0 to 1)") > 0.8


def test_transport_geometry():
    r = transport.run(None, None, M, dict(width_nm=2000, u_width_nm=20, length_nm=10000, u_length_nm=50, thickness_nm=10, u_thickness_nm=0.5, current_uA=100, resistance_ohm=5000))
    row = r["records"][0]
    assert r["value"] == 5
    assert row["J_A_per_m2"] == pytest.approx(100e-6 / (2000e-9 * 10e-9))
    assert row["sheet_ohm_per_sq"] == 1000
    assert row["resistivity_ohm_cm"] == pytest.approx(1000 * 10e-7)
    assert row["u_squares"] == pytest.approx(5 * np.hypot(0.01, 0.005))


def test_phase_shortlist_with_angle_gives_zone_axis():
    # Gold (111) and (200): 2.3548 and 2.0393 Å at 54.74°, seen along [011].
    r = phases.run(None, None, M, dict(spacings="2.355, 2.039", unit="A", angle_deg=54.7, tolerance_pct=1.5))
    gold = next(q for q in r["by_phase"] if q["phase"] == "Au fcc")
    assert gold["matched"] == 2 and gold["angle_consistent"]
    assert sorted(abs(int(i)) for i in gold["zone_axis"].strip("[]").split()) == [0, 1, 1]
    assert r["by_phase"][0]["phase"] == "Au fcc"
    # A wrong angle rules gold out even though both spacings fit.
    r = phases.run(None, None, M, dict(spacings="2.355, 2.039", unit="A", angle_deg=75, tolerance_pct=1.5))
    assert not next(q for q in r["by_phase"] if q["phase"] == "Au fcc")["angle_consistent"]


def test_phase_centring_and_units():
    # F lattices have no (100): 0.5936 nm must not match PbS, while (200) at 0.2968 nm does.
    r = phases.run(None, None, M, dict(spacings="0.5936", phases="PbS, F, 5.936, 5.936, 5.936, 90"))
    assert r["value"] == 0
    r = phases.run(None, None, M, dict(spacings="0.2968", phases="PbS, F, 5.936, 5.936, 5.936, 90"))
    assert r["records"][0]["plane"] == "(0 0 2)"
    with pytest.raises(HTTPException, match="lattice"):
        phases.run(None, None, M, dict(spacings="0.3", phases="bad, X, 1, 1, 1, 90"))


def lattice(kind, pitch=30, n=9):
    a = np.full((n * pitch + 40, n * pitch + 40), 210, "uint8")
    for i in range(n):
        for j in range(n):
            x = 30 + j * pitch + (pitch // 2 if kind == "hex" and i % 2 else 0)
            y = 30 + round(i * pitch * (np.sqrt(3) / 2 if kind == "hex" else 1))
            if kind == "hex":
                cv2.circle(a, (x, y), 10, 30, -1)
            else:
                cv2.rectangle(a, (x - 10, y - 10), (x + 10, y + 10), 30, -1)
    return a


@pytest.mark.parametrize("kind,high,low", [("square", "Mean |ψ4|", "Mean |ψ6|"), ("hex", "Mean |ψ6|", "Mean |ψ4|")])
def test_assembly_order(kind, high, low):
    a = lattice(kind)
    r = assembly.run(a, a, dict(M, pixel=0.5), dict(detector="otsu"))
    assert stat(r, high) > 0.95 and stat(r, low) < 0.3
    assert stat(r, "Median nearest-centre distance") == pytest.approx(15, rel=0.02)
    assert ("square" if kind == "square" else "hexagonal") in r["name"]
    assert stat(r, "Median surface gap, ECD based") == pytest.approx(15 - (21 * 0.5 * (2 / np.sqrt(np.pi)) if kind == "square" else 10.5), abs=0.6)


def test_dilute_random_field_is_not_called_ordered():
    """Few random bonds once scored as square order; a dispersed drop-cast field has none."""
    a = tifffile.imread(Path(__file__).resolve().parents[1] / "demo" / "TEM_colloids_01.tif")
    r = assembly.run(a, a.astype(float), dict(M, pixel=0.4), dict(detector="otsu", split=True, speck_pct=20))
    assert "no dominant order" in r["name"] and r["value"] < 0.5


def shapes():
    a = np.full((200, 420), 215, "uint8")
    cv2.rectangle(a, (20, 60), (80, 120), 40, -1)
    cv2.circle(a, (150, 90), 32, 40, -1)
    cv2.rectangle(a, (210, 80), (310, 104), 40, -1)
    cv2.fillPoly(a, [np.array([[340, 120], [400, 120], [370, 68]])], 40)
    return a


def test_shape_classes_and_caption_exclusion():
    a = shapes()
    a[170:180, 20:150] = 0  # burned-in scale bar: flat, rectangular, extreme
    r = colloids.run(a, a, M, dict(detector="otsu", speck_pct=20))
    assert [q["shape"] for q in sorted(r["records"], key=lambda q: q["x_px"])] == ["square", "round", "rod", "triangle"]
    assert r["pooled"]["shape_pct"]["square"] == 25


def test_touching_discs_divide_and_specks_drop():
    a = np.full((160, 260), 215, "uint8")
    cv2.circle(a, (80, 80), 30, 40, -1)
    cv2.circle(a, (139, 80), 30, 40, -1)  # overlapping by 6 px
    a[20:27, 200:207] = 40
    assert colloids.run(a, a, M, dict(detector="otsu", min_area_px=3))["value"] == 2
    r = colloids.run(a, a, M, dict(detector="otsu", split=True, speck_pct=20, min_area_px=3))
    assert r["value"] == 2 and all(q["ecd"] == pytest.approx(58, abs=4) for q in r["records"])


def test_sparse_field_keeps_particles():
    rng = np.random.default_rng(5)
    a = np.clip(rng.normal(220, 9, (400, 400)), 0, 255).astype("uint8")
    for x in (40, 90, 140):
        cv2.circle(a, (x, 380), 7, 20, -1)
    assert colloids.run(a, a, M, dict(detector="otsu", speck_pct=20, exclude_edge=False))["value"] == 3


def test_field_bootstrap_interval():
    a = shapes()
    m = dict(M, pixel=1.0)
    r = colloids.run(a, a, m, dict(detector="otsu", _fields=[(f"f{i}", (a, a, m)) for i in range(3)]))
    lo, hi = r["pooled"]["D50_ci95"]
    assert lo <= r["pooled"]["D50"] <= hi
    assert colloids.run(a, a, m, dict(detector="otsu"))["pooled"]["D50_ci95"] is None


def test_literature_forest_is_data_only_and_separates_classes():
    a = shapes()
    r = colloids.run(a, a, M, dict(detector="real", speck_pct=20))
    assert len(r["model"]) == 64 and r["value"] >= 3


def test_reviewer_edits_cut_join_reject_and_replay():
    a = np.full((160, 300), 215, "uint8")
    cv2.circle(a, (60, 80), 28, 40, -1)
    cv2.circle(a, (100, 80), 28, 40, -1)  # heavy overlap: stays one object automatically
    cv2.circle(a, (190, 80), 25, 40, -1)
    cv2.circle(a, (260, 80), 12, 40, -1)
    base = dict(detector="otsu", polarity="dark", min_area_px=20, split=True, speck_pct=20)
    first = colloids.run(a, a, M, base)
    assert first["value"] == 3 and first["pooled"]["reviewer_edits"] == dict(cut=0, join=0, reject=0, unused=0)
    assert len(first["outlines"]["current image"] if "current image" in first["outlines"] else next(iter(first["outlines"].values()))) == 3
    edits = [dict(type="cut", x1=80, y1=40, x2=80, y2=120), dict(type="reject", x=260, y=80), dict(type="reject", x=5, y=5)]
    second = colloids.run(a, a, M, dict(base, edits=edits))
    assert second["value"] == 3  # two halves and the third disc: the small one is rejected
    assert second["pooled"]["reviewer_edits"] == dict(cut=1, join=0, reject=1, unused=1)
    assert second["by_field"][0]["rejected"] == 1
    again = colloids.run(a, a, M, dict(base, edits=edits))
    assert [r["ecd"] for r in again["records"]] == [r["ecd"] for r in second["records"]]
    joined = colloids.run(a, a, M, dict(base, edits=edits + [dict(type="join", x1=60, y1=80, x2=100, y2=80)]))
    assert joined["value"] == 2
    assert max(r["ecd"] for r in joined["records"]) == pytest.approx(max(r["ecd"] for r in first["records"]), rel=0.03)
    with pytest.raises(HTTPException, match="malformed"):
        colloids.run(a, a, M, dict(base, edits=[dict(type="erase", x=1, y=1)]))
