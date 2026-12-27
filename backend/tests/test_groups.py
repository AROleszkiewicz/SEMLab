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


def vicinal(step=0.3905, width=120.0, n=256, px=4.0, noise=0.03, seed=1, bow=0.0, cubic=0.0, lines=0.0, blur=0.0, blob=0.0):
    """A staircase tilted against the scan axes, with optional bow, cubic background, scan-line offsets, broadened edges and a particle."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:n, :n] * px
    along = x * np.cos(0.3) + y * np.sin(0.3)
    z = step * np.floor(along / width)
    if blur:
        z = cv2.GaussianBlur(z, (0, 0), blur)
    z = z + 0.004 * x - 0.002 * y + rng.normal(0, noise, (n, n))
    u = (x - x.mean()) / x.max()
    z += bow * u**2 + cubic * (2 * u) ** 3
    if lines:
        z += rng.normal(0, lines, (n, 1))
    if blob:
        z += blob * np.exp(-((x - x.mean()) ** 2 + (y - y.mean()) ** 2) / (2 * (6 * px) ** 2))
    return z.astype("f")


def test_terraces_recover_unit_cell_step_and_miscut():
    a = vicinal()
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert r["value"] == pytest.approx(0.3905, rel=0.02)
    assert stat(r, "Mean terrace width") == pytest.approx(120, rel=0.06)
    assert stat(r, "Miscut") == pytest.approx(np.degrees(np.arctan(0.3905 / 120)), rel=0.06)
    assert stat(r, "Height bunching (0 to 1)") > 0.8
    assert stat(r, "On-terrace Sq") == pytest.approx(0.03, abs=0.01)


@pytest.mark.parametrize(
    "extra, tolerance",
    [
        (dict(noise=0.08), 0.01),  # pixel noise of 20 % of the step
        (dict(bow=1.0), 0.004),  # scanner bow of 2.5 steps
        (dict(lines=0.1), 0.004),  # scan-line offsets of a quarter step
        (dict(blur=1.0), 0.004),  # step edges broadened by the tip
        (dict(blob=15.0), 0.004),  # a 15 nm particle
        (dict(n=384, noise=0.08, bow=0.5, lines=0.2), 0.006),
    ],
)
def test_terraces_hold_under_scan_artefacts(extra, tolerance):
    a = vicinal(**extra)
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert r["value"] == pytest.approx(0.3905, rel=tolerance)
    assert stat(r, "Height bunching (0 to 1)") >= terraces.RESOLVED
    assert ("Scan lines were aligned" in r["method"]) == bool(extra.get("lines"))


def test_terrace_step_error_is_covered_by_the_reported_standard_error():
    for seed in range(1, 5):
        a = vicinal(noise=0.05, seed=seed)
        r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
        error = stat(r, "Step height standard error (pixel noise only)")  # pm
        assert 0.2 < error < 3
        assert abs(r["value"] - 0.3905) * 1000 < 4 * error + 0.1  # the value is rounded to 0.1 pm


def test_terraces_scan_line_alignment_is_a_choice():
    a = vicinal(lines=0.1)
    kept = dict(AFM, mode="terraces", unit_nm=0.3905)
    r = terraces.run(a, a, M, dict(kept, rows="median"))
    assert r["value"] == pytest.approx(0.3905, rel=0.004)
    assert stat(r, "Scan-line offset SD") == pytest.approx(0.1, rel=0.25)
    # Left as recorded, offsets of a quarter step either hide the levels or are named in the method note.
    try:
        out = terraces.run(a, a, M, dict(kept, rows="none"))
    except HTTPException as refusal:
        assert "no step height is reported" in refusal.detail
    else:
        assert "left in place" in out["method"]
    with pytest.raises(HTTPException, match="Unknown scan-line alignment"):
        terraces.run(a, a, M, dict(kept, rows="mean"))


@pytest.mark.parametrize("seed", [3, 4])
def test_terraces_take_the_slow_axis_tilt_from_the_whole_field_when_lines_are_slightly_ragged(seed):
    # Line offsets of 8 % of a step are too small to align, yet they scatter the slope that neighbouring lines give by several steps per field.
    a = vicinal(n=512, lines=0.03, seed=seed)
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert r["value"] == pytest.approx(0.3905, rel=0.003)
    assert "Scan lines were aligned" not in r["method"] and "left in place" in r["method"]
    assert stat(r, "Scan-line baseline wander SD") == pytest.approx(0.03, rel=0.2)


def test_terraces_read_a_doubled_spacing_as_two_steps_and_say_so():
    a = vicinal(step=0.781)
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert r["value"] == pytest.approx(0.3905, rel=0.004)
    assert stat(r, "Steps between neighbouring levels") == 2
    assert stat(r, "Mean terrace width") == pytest.approx(120, rel=0.06)
    assert "Caution: neighbouring levels lie 0.78" in r["method"] and "read as 2 steps" in r["method"]
    # The cautions are also returned on their own, so that they can be shown next to the number and not only inside the method text.
    assert len(r["cautions"]) == r["method"].count("Caution:") >= 1
    assert r["cautions"][0].startswith("Neighbouring levels lie 0.78") and r["cautions"][0].endswith("Heights alone cannot tell the two apart.")
    assert all("Caution:" not in c and "Scan-line" not in c and "For comparison" not in c for c in r["cautions"])
    single = terraces.run(vicinal(), None, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert "Caution" not in single["method"] and not any(s["name"] == "Steps between neighbouring levels" for s in single["stats"])
    assert single["cautions"] == []


def test_terraces_state_an_uncertainty_beyond_pixel_noise():
    a = vicinal(n=384)
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    doubt, error = stat(r, "Step height uncertainty within this scan"), stat(r, "Step height standard error (pixel noise only)")
    assert error <= doubt < 0.01 * 390.5  # pm; a clean staircase stays below 1 %
    assert abs(r["value"] - 0.3905) * 1000 < 3 * doubt + 0.1
    for name in ("Step change with a cubic background", "Largest step difference between field halves", "Scan-line baseline wander SD", "Scan lines left out as streaks"):
        assert stat(r, name) >= 0
    assert "does not cover the Z calibration" in r["method"]
    # The same uncertainty is returned in nm for the headline, and never shown as zero.
    assert r["uncertainty"] == pytest.approx(max(doubt / 1000, 1e-4), abs=6e-5) and r["uncertainty"] >= 1e-4
    # With four levels in the field a background that is not a bow moves the step height (here by 1 %), and the stated uncertainty has to cover that.
    few = terraces.run(vicinal(n=384, width=600.0), None, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    bent = terraces.run(vicinal(n=384, width=600.0, cubic=0.1), None, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert stat(few, "Levels in field") == stat(bent, "Levels in field") == 4
    assert stat(bent, "Step height uncertainty within this scan") > 3 * stat(few, "Step height uncertainty within this scan")
    assert abs(bent["value"] - 0.3905) * 1000 < 2 * stat(bent, "Step height uncertainty within this scan")
    assert abs(bent["value"] - 0.3905) * 1000 > 5 * stat(bent, "Step height standard error (pixel noise only)")  # pixel noise alone would not cover it


def test_terraces_refuse_a_step_height_that_moves_with_the_background_model():
    # Two levels and a cubic background: the step and the background cannot be separated, and whatever is found must not be printed as a step height.
    a = vicinal(n=384, width=1400.0, cubic=0.3)
    with pytest.raises(HTTPException, match="not settled within this scan: .* where 10 % is the limit, so no step height is reported"):
        terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    # The same two levels on a tilt and a bow are measured.
    flat = terraces.run(vicinal(n=384, width=1400.0, bow=1.0), None, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert flat["value"] == pytest.approx(0.3905, rel=0.004) and stat(flat, "Levels in field") == 2


def test_terraces_leave_streaky_scan_lines_out_of_the_fit():
    a = vicinal(n=384)
    rng = np.random.default_rng(7)
    bad = rng.choice(384, 30, replace=False)
    a[bad] += rng.normal(0, 0.15, (30, 384)).astype("f")
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert r["value"] == pytest.approx(0.3905, rel=0.004)
    assert 24 <= stat(r, "Scan lines left out as streaks") <= 40
    clean = terraces.run(vicinal(n=384), None, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert stat(clean, "Scan lines left out as streaks") <= 4


def test_scan_line_scatter_survives_heights_stored_in_coarse_steps():
    # Heights stored in coarse steps make most line offsets tie; the scatter estimate must not collapse to zero with them.
    a = vicinal(lines=0.1)
    coarse = (np.round(a / 0.05) * 0.05).astype("f")
    exact, stored = terraces.scanlines(a)[1], terraces.scanlines(coarse)[1]
    assert exact == pytest.approx(0.1, rel=0.25)
    assert stored == pytest.approx(0.1, rel=0.4)


def test_terraces_refuse_when_the_step_height_depends_on_the_line_alignment(monkeypatch):
    # The decision between lines as recorded and aligned lines, with both measurements staged: 0.6505 against 0.4468 nm is what
    # default alignment did to a public STM scan of SrTiO3 whose step edges run along the scan lines.
    a = vicinal(lines=0.1)

    def staged(first, second):
        def measure(z, lined, *rest):
            step, bunch = second if lined else first
            return dict(step=step, doubt=0.001, coherence=bunch, lined=lined, stats=[], note="", rows=[], counts=np.ones(4), edges=np.arange(5.0), shown=np.zeros(z.shape, "f"))

        return measure

    monkeypatch.setattr(terraces, "staircase", staged((0.4468, 0.78), (0.6505, 0.82)))
    with pytest.raises(HTTPException, match="depends on the scan-line alignment: 0.6505 nm with aligned lines .* and 0.4468 nm with the lines as recorded"):
        terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    # An explicit choice is honoured without the comparison.
    monkeypatch.setattr(terraces, "staircase", staged((0.4468, 0.78), (0.6505, 0.82)))
    for rows, expected in (("none", 0.4468), ("median", 0.6505)):
        try:
            out = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905, rows=rows))
        except HTTPException as refusal:  # pragma: no cover - the staged result must be accepted
            raise AssertionError(refusal.detail)
        assert out["value"] == pytest.approx(expected)


@pytest.mark.parametrize(
    "extra",
    [
        dict(noise=0.3),  # pixel noise of 77 % of the step
        dict(cubic=0.5),  # a background that is not a tilt plus a bow
        dict(n=384, width=12.0, noise=0.05),  # terraces three pixels wide
    ],
)
def test_terraces_refuse_instead_of_reporting_an_unresolved_step(extra):
    a = vicinal(**extra)
    with pytest.raises(HTTPException, match="no step height is reported"):
        terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))


def test_terraces_list_one_record_per_level():
    a = vicinal(n=384)
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    rows = r["records"]
    assert [q["level"] for q in rows] == sorted(q["level"] for q in rows) and len(rows) == stat(r, "Levels in field")
    assert rows[0]["spacing_nm"] is None
    wide = [q for q in rows[1:] if q["pixels"] > 2000]
    assert len(wide) >= 8
    assert all(q["spacing_nm"] == pytest.approx(0.3905, abs=0.02) for q in wide)
    assert all(q["sq_nm"] == pytest.approx(0.03, abs=0.01) for q in wide)
    assert sum(q["area_pct"] for q in rows) <= 100
    assert sum(q["pixels"] for q in r["curve"]) > 0.9 * a.size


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
    assert "uncertainty" not in r  # the flake mode states cautions, not an uncertainty it cannot support


def flake_scene(cover="two", noise=0.1, lines=0.0, n=256, unit=0.65, seed=0):
    """Flakes of one and two layers on a tilted substrate, or one flake over three quarters of the field; optional offsets between scan lines."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:n, :n]
    z = 0.02 * x - 0.01 * y + rng.normal(0, noise, (n, n))
    if cover == "two":
        z[(x - 0.35 * n) ** 2 + (y - 0.4 * n) ** 2 < (0.27 * n) ** 2] += unit
        z[(x - 0.72 * n) ** 2 + (y - 0.7 * n) ** 2 < (0.165 * n) ** 2] += 2 * unit
    else:
        z[:, : int(0.74 * n)] += unit
    if lines:
        z += rng.normal(0, lines, (n, 1))
    return z


FLAKES = dict(dx=10, dy=10, dz=1, height_confirmed=True, mode="flakes", unit_nm=0.65)


@pytest.mark.parametrize("lines", [0.0, 1.0])
def test_flake_height_does_not_depend_on_offsets_between_scan_lines(lines):
    z = flake_scene(lines=lines)
    r = terraces.run(z.astype("f"), z, M, FLAKES)
    assert r["value"] == pytest.approx(0.65, rel=0.01) and [q["layers"] for q in r["records"]] == [0, 1, 2]
    assert ("Scan lines were aligned" in r["method"]) == bool(lines) and "Caution" not in r["method"]
    assert stat(r, "Dominant flake height from line-by-line differences") == pytest.approx(0.65, rel=0.02)
    # Left as recorded, offsets of more than a layer smear the levels into one: no height is reported instead of a wrong one.
    if lines:
        with pytest.raises(HTTPException):
            terraces.run(z.astype("f"), z, M, dict(FLAKES, rows="none"))


def test_flake_that_fills_most_of_the_field_stands_on_the_lowest_level_and_says_so():
    z = flake_scene("most")
    r = terraces.run(z.astype("f"), z, M, FLAKES)
    assert r["value"] == pytest.approx(0.65, rel=0.01) and stat(r, "Substrate share of the field") == pytest.approx(26, abs=1.5)
    assert "choose the plateau with the largest area as the substrate" in r["method"]
    with pytest.raises(HTTPException, match="Choose the lowest plateau as the substrate"):
        terraces.run(z.astype("f"), z, M, dict(FLAKES, substrate="largest"))
    with pytest.raises(HTTPException, match="Unknown substrate"):
        terraces.run(z.astype("f"), z, M, dict(FLAKES, substrate="highest"))


def test_flake_mode_refuses_a_field_without_a_second_level_or_too_rough_for_layers():
    rng = np.random.default_rng(4)
    bare = 0.01 * np.mgrid[:200, :200][1] + rng.normal(0, 0.1, (200, 200))
    with pytest.raises(HTTPException, match="Only one height level"):
        terraces.run(bare.astype("f"), bare, M, FLAKES)
    rough = flake_scene(noise=1.0)
    with pytest.raises(HTTPException, match="too rough for counting layers"):
        terraces.run(rough.astype("f"), rough, M, FLAKES)


def film_scene(height=30.0, rough=7.0, noise=0.7, lines=0.4, band=(144, 146), n=256, seed=0):
    """A film stripe with a rough top over columns 12 % to 70 %, bare substrate on both sides, offsets between scan lines. In the rows of `band` the
    feedback misbehaves as along a streak: the substrate reads far too high on the left and a little too high on the right, the film too low, more
    so on its left. Returns the scan and the true baseline of every line."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:n, :n]
    base = -0.02 * y[:, 0] + rng.normal(0, lines, n)
    z = 0.01 * x + base[:, None] + rng.normal(0, noise, (n, n))
    a, b = int(0.12 * n), int(0.70 * n)
    z[:, a:b] += height + rng.normal(0, rough, (n, b - a))
    for k, r in enumerate(range(*band), 1):
        z[r, :a] += 35.0 * k**2
        z[r, a:b] -= np.linspace(15 + 4 * k, 5.0, b - a)
        z[r, b:] += 4.5 * k
    return z, base


FILM = dict(dx=10, dy=10, dz=1, height_confirmed=True, mode="flakes", unit_nm=0.513)


@pytest.mark.parametrize("extra", [dict(), dict(seed=1), dict(seed=3), dict(band=(100, 103)), dict(band=(144, 150)), dict(rough=3.0, noise=0.3), dict(n=384)])
def test_scan_line_baselines_keep_no_step_behind_a_band_of_disturbed_lines(extra):
    # What a streak did to a public scan of a PdTe2 film edge: the offsets of the disturbed lines against their neighbours are arbitrary, their sum
    # put every line after the band 15.6 nm higher, and the pairs of lines that span the band and show no step were weighted out as the odd ones.
    z, true = film_scene(**extra)
    first, last = extra.get("band", (144, 146))
    flat = z - np.median(z)
    left = terraces.lineup(flat, terraces.stored(flat))[0] - true
    assert abs(np.median(left[last + 2 :]) - np.median(left[: first - 2])) < 0.2  # was 13 to 35 nm
    assert np.abs(left[: first - 2] - np.median(left[: first - 2])).max() < 0.5 and np.abs(left[last + 2 :] - np.median(left[last + 2 :])).max() < 0.5


@pytest.mark.parametrize("seed, refusal", [(3, False), (6, True)])
def test_flake_height_of_a_rough_film_is_not_set_by_a_band_of_disturbed_scan_lines(seed, refusal):
    # With the false step in the baselines the aligned lines gave 47.5 nm (seed 3) and 14.5 nm (seed 6) for this film of 30 nm.
    z = film_scene(seed=seed)[0]
    try:
        r = terraces.run(z.astype("f"), z, M, FILM)
    except HTTPException:
        assert refusal  # no height is better than a wrong one; seed 3 must be measured
    else:
        assert r["value"] == pytest.approx(30, rel=0.02)


def test_aligned_lines_are_not_taken_for_a_sharper_substrate_when_they_account_for_less_of_the_field(monkeypatch):
    # The choice between lines as recorded and aligned lines, with the aligned reading staged: both hold within single scan lines and they differ.
    # A false step in the baselines cuts the substrate into pieces, which makes it sharper, puts more of the field outside the plateaus and adds levels.
    z = film_scene(height=6.0, rough=0.5, noise=0.2, lines=0.5, band=(0, 0))[0]
    layered = terraces.layered

    def staged(outside=0.0, levels=0, below=0):
        def measure(flat, quiet, lined, *rest):
            found = layered(flat, quiet, lined, *rest)
            if lined:
                found["top"]["plateau_nm"], found["line"] = 3.7, 3.7
                found["outside"] += outside
                found["rows"] = found["rows"] + [dict(found["top"], level="flake")] * levels + [dict(found["sub"], level="below substrate", layers=None)] * below
            return found

        return measure

    monkeypatch.setattr(terraces, "layered", staged())
    assert terraces.run(z.astype("f"), z, M, FILM)["value"] == pytest.approx(3.7)  # the sharper substrate decides while nothing speaks against it
    for poorer in (dict(outside=40.0), dict(levels=1), dict(below=1)):
        monkeypatch.setattr(terraces, "layered", staged(**poorer))
        with pytest.raises(HTTPException, match="depends on the scan-line alignment: 3.7 nm with aligned lines and 6.* nm with the lines as recorded"):
            terraces.run(z.astype("f"), z, M, FILM)
    monkeypatch.setattr(terraces, "layered", staged(outside=5.0))
    assert terraces.run(z.astype("f"), z, M, FILM)["value"] == pytest.approx(3.7)


def test_no_flake_height_when_the_levels_account_for_less_than_half_of_the_field():
    # Seed 4 of the film with two disturbed lines: with the lines as recorded the left and the right substrate strip came out as two levels 1.83 nm
    # apart, the film (58 % of the field) in neither, and 1.83 nm was reported as the flake height of a film of 30 nm.
    z = film_scene(seed=4)[0]
    for rows in ("auto", "none"):
        try:
            r = terraces.run(z.astype("f"), z, M, dict(FILM, rows=rows))
        except HTTPException as refusal:
            assert "account for 41.7 % of the field, less than half" in refusal.detail and "step profile by hand" in refusal.detail
        else:
            assert r["value"] == pytest.approx(30, rel=0.02)


def test_flake_height_of_a_clean_film_with_nearly_all_of_the_field_on_plateaus_is_reported():
    # A film with a smooth top and no disturbed line has nearly all of the field on its two plateaus and is measured, whatever is done to the lines.
    clean = film_scene(rough=2.0, noise=0.3, band=(0, 0))[0]
    for rows in ("auto", "none", "median"):
        r = terraces.run(clean.astype("f"), clean, M, dict(FILM, rows=rows))
        assert r["value"] == pytest.approx(30, rel=0.01) and stat(r, "Field outside any plateau") < 10 and stat(r, "Flake coverage") == pytest.approx(56, abs=4)


def test_flake_height_is_withheld_only_past_half_of_the_field_outside_plateaus(monkeypatch):
    # The rule itself, on the clean film: the same reading is kept with just under half of the field staged outside its plateaus and withheld with just
    # over half, also when the lines are taken as recorded or aligned on request, where no comparison of two readings stands in the way.
    clean = film_scene(rough=2.0, noise=0.3, band=(0, 0))[0]
    layered = terraces.layered

    def staged(share):
        def measure(*given):
            found = layered(*given)
            found["outside"] = share
            return found

        return measure

    monkeypatch.setattr(terraces, "layered", staged(terraces.STRAY - 1))
    assert terraces.run(clean.astype("f"), clean, M, FILM)["value"] == pytest.approx(30, rel=0.01)
    monkeypatch.setattr(terraces, "layered", staged(terraces.STRAY + 1))
    for rows in ("auto", "none", "median"):
        with pytest.raises(HTTPException, match="account for 49.0 % of the field, less than half: the other 51.0 % lies outside every plateau"):
            terraces.run(clean.astype("f"), clean, M, dict(FILM, rows=rows))


def test_terraces_flag_a_step_of_half_the_expected_height():
    a = vicinal()
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=2 * 0.3905))
    assert r["value"] == pytest.approx(0.3905, rel=0.01) and "close to one half" in r["method"]
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    assert "close to one half" not in r["method"] and "times the expected" not in r["method"]


def test_terrace_uncertainty_includes_the_spread_of_the_level_spacings():
    a = vicinal()
    r = terraces.run(a, a, M, dict(AFM, mode="terraces", unit_nm=0.3905))
    spacing = [q["spacing_nm"] for q in r["records"] if q["spacing_nm"] is not None]
    between = 1000 * np.std(spacing, ddof=1) / len(spacing) ** 0.5
    assert stat(r, "Standard error of the mean level spacing") == pytest.approx(between, rel=2e-3)
    assert stat(r, "Step height uncertainty within this scan") >= between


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
