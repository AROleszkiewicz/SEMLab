"""The AFM batch runner measures a folder of native scans, records refusals as results, resumes without repeating work and refuses a changed setting."""

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import tifffile

from conftest import needs_processes
from test_groups import vicinal
from test_native import gwy_bytes
from test_native_spm import HEIGHT, PHASE, ibw_bytes, nanoscope_bytes

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import afm_series  # noqa: E402

STEP = 0.3905


def table(path):
    with path.open(newline="", encoding="utf8") as f:
        return list(csv.DictReader(f))


def flake():
    """A monolayer and a trilayer of graphene on a tilted substrate, heights in nm on 4 nm pixels (as in test_groups)."""
    rng = np.random.default_rng(2)
    y, x = np.mgrid[:200, :240] * 4.0
    z = 0.002 * x + 0.001 * y + rng.normal(0, 0.05, x.shape)
    z[40:120, 30:110] += 0.335 + 0.4  # monolayer with a 0.4 nm adsorbate offset
    z[60:160, 150:220] += 3 * 0.335 + 0.4
    return z


@pytest.fixture
def scans(tmp_path):
    """Substrate scans in three native formats: two staircases, one field of noise, one file without heights, and files that are no scans."""
    folder = tmp_path / "scans"
    (folder / "day2").mkdir(parents=True)
    phase = np.add.outer(np.arange(256), np.arange(256)) * 20
    # Nanoscope: 1e-3 nm per LSB, 1024 nm scan of 256 pixels; the phase channel must not be measured.
    (folder / "sto_a.001").write_bytes(nanoscope_bytes([PHASE, HEIGHT], [phase, np.rint(vicinal() * 1000).astype(int)], size="1024 1024 nm"))
    # Asylum wave indexed [x, y, channel], heights in metres.
    wave = np.stack([vicinal(seed=2).T * 1e-9, np.full((256, 256), 90.0)], axis=2).astype("f4")
    (folder / "day2" / "sto_b.ibw").write_bytes(ibw_bytes(wave, ("HeightRetrace", "PhaseRetrace"), step=(4e-9, 4e-9)))
    noise = np.random.default_rng(5).normal(0, 0.3e-9, (256, 256))
    (folder / "rough.gwy").write_bytes(gwy_bytes(noise, 1024e-9, 1024e-9))
    (folder / "phase_only.spm").write_bytes(nanoscope_bytes([PHASE], [phase[:64, :64]], size="1024 1024 nm"))
    (folder / "curve.ibw").write_bytes(ibw_bytes(np.linspace(0, 1, 50).astype("f4"), step=(1e-9,), dim_units=("m",)))
    tifffile.imwrite(folder / "export.tif", vicinal())  # no --dx and --dz: not measured
    (folder / "notes.txt").write_text("not a scan")
    return folder


def test_terrace_folder_tables_refusal_resume_and_changed_setting(scans, tmp_path, capsys):
    out = tmp_path / "out"
    base = [str(scans), str(out), "--mode", "terraces", "--unit", str(STEP), "--recursive"]
    assert afm_series.main(base) == 0
    rows = {r["file"]: r for r in table(out / "scans.csv")}
    assert list(rows) == ["curve.ibw", "day2/sto_b.ibw", "export.tif", "phase_only.spm", "rough.gwy", "sto_a.001"]  # notes.txt is no scan file
    assert {k: r["status"] for k, r in rows.items()} == {
        "curve.ibw": "skipped",
        "day2/sto_b.ibw": "measured",
        "export.tif": "skipped",
        "phase_only.spm": "skipped",
        "rough.gwy": "refused",
        "sto_a.001": "measured",
    }
    for name, channel in (("sto_a.001", "Height"), ("day2/sto_b.ibw", "HeightRetrace")):
        r = rows[name]
        assert float(r["value"]) == pytest.approx(STEP, rel=0.01) and r["unit"] == "nm" and r["quantity"] == "Step height" and float(r["step_nm"]) == float(r["value"])
        assert r["channel"] == channel and (r["width_px"], r["height_px"], r["binned"], r["mode"]) == ("256", "256", "1", "terraces")
        assert float(r["pixel_x_nm"]) == pytest.approx(4) and float(r["pixel_y_nm"]) == pytest.approx(4) and float(r["scan_x_nm"]) == pytest.approx(1024)
        assert float(r["step_in_units"]) == pytest.approx(1, rel=0.01) and float(r["bunching"]) > 0.8 and 0 < float(r["step_se_pm"]) < 3
        assert float(r["step_se_pm"]) <= float(r["step_u_pm"]) < 4 and r["steps_per_level"] == "1" and float(r["streak_lines"]) <= 4 and float(r["line_wander_sd_nm"]) < 0.02
        assert float(r["terrace_width_nm"]) == pytest.approx(120, rel=0.06) and float(r["miscut_deg"]) == pytest.approx(np.degrees(np.arctan(STEP / 120)), rel=0.06)
        assert float(r["levels"]) >= 8 and float(r["terrace_sq_nm"]) == pytest.approx(0.03, abs=0.01) and float(r["edge_margin_px"]) >= 1
        assert r["lines_aligned"] == "no" and float(r["line_offset_sd_nm"]) < 0.02 and r["caution"] == "" and r["message"] == "" and "Verify Z calibration" in r["method"]
        assert (out / r["image"]).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert rows["day2/sto_b.ibw"]["image"] == "day2__sto_b.ibw.png" and rows["sto_a.001"]["image"] == "sto_a.001.png"
    refused = rows["rough.gwy"]
    assert "no step height is reported" in refused["message"] and refused["value"] == "" and refused["image"] == "" and refused["channel"] == "Height" and refused["width_px"] == "256"
    assert "No height channel in nanometres" in rows["phase_only.spm"]["message"] and "Phase [deg]" in rows["phase_only.spm"]["message"]
    assert "not an image" in rows["curve.ibw"]["message"] and "--dx and --dz" in rows["export.tif"]["message"]
    levels = table(out / "levels.csv")
    assert {r["file"] for r in levels} == {"sto_a.001", "day2/sto_b.ibw"} and len(levels) == sum(int(float(rows[k]["levels"])) for k in ("sto_a.001", "day2/sto_b.ibw"))
    wide = [r for r in levels if int(r["pixels"]) > 2000 and r["spacing_nm"]]
    assert len(wide) >= 10 and all(float(r["spacing_nm"]) == pytest.approx(STEP, abs=0.02) for r in wide) and levels[0]["channel"] == "HeightRetrace"
    assert sorted(p.name for p in out.iterdir()) == ["day2__sto_b.ibw.png", "levels.csv", "run.json", "scans.csv", "sto_a.001.png"]
    record = json.loads((out / "run.json").read_text())
    assert record["software"].startswith("Nanoveris Studio 2") and record["counts"] == dict(measured=2, refused=1, failed=0, skipped=3)
    assert record["settings"] == dict(mode="terraces", unit_nm=STEP, channel="auto", rows="auto", tiff_dx_nm=None, tiff_dy_nm=None, tiff_dz_nm=None)
    assert "--unit" in record["heights"] and record["started"] <= record["finished"] and record["median"]["value"] == pytest.approx(STEP, rel=0.01)
    assert record["files"] == {name: hashlib.sha256((scans / name).read_bytes()).hexdigest() for name in rows} == {name: r["sha256"] for name, r in rows.items()}
    printed = capsys.readouterr().out
    assert "measured     2" in printed and "refused      1" in printed and "skipped      3" in printed and "Median step height: 0.39" in printed

    # An existing directory is never overwritten silently, and one table never mixes two settings.
    for extra, reason in (([], "continue it with --resume"), (["--resume", "--unit", "0.4"], "different settings (unit_nm)"), (["--resume", "--rows", "median"], "different settings (rows)")):
        with pytest.raises(SystemExit) as stop:
            afm_series.main(base + extra)
        assert stop.value.code == 2 and reason in capsys.readouterr().err

    # Resume: nothing measured or refused is done again, and the tables are the same byte for byte.
    before = {p.name: p.read_bytes() for p in out.iterdir() if p.suffix != ".json"}
    calls = []
    measure = afm_series.measure
    afm_series.measure = lambda *a: calls.append(1) or measure(*a)
    try:
        assert afm_series.main(base + ["--resume"]) == 0
        assert not calls and "3 scans kept" in capsys.readouterr().out
        assert {p.name: p.read_bytes() for p in out.iterdir() if p.suffix != ".json"} == before
        # A file that changed is measured again; the others are kept.
        (scans / "rough.gwy").write_bytes(gwy_bytes(vicinal(seed=3) * 1e-9, 1024e-9, 1024e-9))
        assert afm_series.main(base + ["--resume"]) == 0
    finally:
        afm_series.measure = measure
    assert len(calls) == 1 and "2 scans kept" in capsys.readouterr().out
    again = {r["file"]: r for r in table(out / "scans.csv")}
    assert list(again) == list(rows) and again["rough.gwy"]["status"] == "measured" and float(again["rough.gwy"]["value"]) == pytest.approx(STEP, rel=0.01)
    assert again["sto_a.001"] == rows["sto_a.001"] and (out / "rough.gwy.png").exists()
    assert {r["file"] for r in table(out / "levels.csv")} == {"sto_a.001", "day2/sto_b.ibw", "rough.gwy"}
    record = json.loads((out / "run.json").read_text())
    assert record["counts"] == dict(measured=3, refused=0, failed=0, skipped=3) and len(record["resumed"]) == 2
    assert record["files"]["rough.gwy"] == again["rough.gwy"]["sha256"] != rows["rough.gwy"]["sha256"]


def test_flake_folder_from_gwyddion_and_scaled_tiff(tmp_path, capsys):
    folder, out = tmp_path / "flakes", tmp_path / "out"
    folder.mkdir()
    z = flake()
    (folder / "graphene.gwy").write_bytes(gwy_bytes(z * 1e-9, 240 * 4e-9, 200 * 4e-9, "ZSensor"))
    tifffile.imwrite(folder / "graphene_export.tif", (z * 10).astype("f4"))  # stored in angstrom: --dz 0.1
    args = [str(folder), str(out), "--mode", "flakes", "--unit", "0.335", "--offset", "0.4", "--dx", "4", "--dz", "0.1"]
    assert afm_series.main(args + ["--channel", "height"]) == 0  # a name that no height channel of the Gwyddion file carries
    rows = table(out / "scans.csv")
    assert [(r["file"], r["status"]) for r in rows] == [("graphene.gwy", "skipped"), ("graphene_export.tif", "measured")]
    assert "with 'height' in its name. Height channels in the file: ZSensor" in rows[0]["message"] and "--channel" in rows[0]["message"]
    assert afm_series.main(args[:1] + [str(tmp_path / "named")] + args[2:]) == 0  # without --channel: height, else ZSensor, else topography
    rows = table(tmp_path / "named" / "scans.csv")
    assert [(r["file"], r["status"], r["channel"]) for r in rows] == [("graphene.gwy", "measured", "ZSensor"), ("graphene_export.tif", "measured", "TIFF plane")]
    for r in rows:
        assert r["quantity"] == "Dominant flake height" and float(r["value"]) == float(r["flake_height_nm"]) == pytest.approx(1.405, abs=0.03) and r["flake_layers"] == "3"
        assert r["plateaus"] in ("2", "2.0") and r["plateau_layers"] == "1; 3" and [float(v) for v in r["plateau_heights_nm"].split("; ")] == pytest.approx([0.735, 1.405], abs=0.03)
        assert float(r["coverage_pct"]) == pytest.approx(100 * (80 * 80 + 100 * 70) / (200 * 240), abs=1.5) and float(r["substrate_sd_nm"]) == pytest.approx(0.05, abs=0.02)
        assert (r["width_px"], r["height_px"]) == ("240", "200") and float(r["scan_x_nm"]) == pytest.approx(960) and float(r["scan_y_nm"]) == pytest.approx(800)
        assert (tmp_path / "named" / r["image"]).stat().st_size > 100 and "1 layer plateau" not in r and "first-layer offset" in r["method"]
    levels = table(tmp_path / "named" / "levels.csv")
    assert [(r["file"], r["layers"]) for r in levels] == [(f, n) for f in ("graphene.gwy", "graphene_export.tif") for n in ("0", "1", "3")]
    assert float(levels[1]["plateau_nm"]) == pytest.approx(0.735, abs=0.03) and float(levels[2]["area_um2"]) == pytest.approx(100 * 70 * 16e-6, rel=0.05)
    record = json.loads((tmp_path / "named" / "run.json").read_text())
    assert record["settings"] == dict(mode="flakes", unit_nm=0.335, channel="auto", offset_nm=0.4, substrate="auto", rows="auto", tiff_dx_nm=4.0, tiff_dy_nm=4.0, tiff_dz_nm=0.1)
    assert record["counts"] == dict(measured=2, refused=0, failed=0, skipped=0) and "Median dominant flake height: 1.4" in capsys.readouterr().out
    # Options of the other mode, a TIFF scale without its Z scale and an empty folder are refused before anything is written.
    (tmp_path / "empty").mkdir()
    for bad in (
        args[:2] + ["--mode", "terraces", "--unit", "0.3905", "--substrate", "lowest"],
        args[:2] + ["--mode", "terraces", "--unit", "0.3905", "--dx", "4"],
        [str(tmp_path / "empty")] + args[1:],
    ):
        with pytest.raises(SystemExit) as stop:
            afm_series.main(bad[:1] + [str(tmp_path / "never")] + bad[2:])
        assert stop.value.code == 2 and not (tmp_path / "never").exists()


def test_exit_code_is_an_error_only_when_every_file_failed(tmp_path, monkeypatch):
    folder = tmp_path / "scans"
    folder.mkdir()
    z = flake()
    for name in ("a.gwy", "b.gwy"):
        (folder / name).write_bytes(gwy_bytes(z * 1e-9, 240 * 4e-9, 200 * 4e-9))
    measure, args = afm_series.measure, [str(folder), "--mode", "flakes", "--unit", "0.335", "--offset", "0.4"]

    def broken(a, *rest):
        raise RuntimeError("out of memory")

    monkeypatch.setattr(afm_series, "measure", broken)
    assert afm_series.main(args[:1] + [str(tmp_path / "all")] + args[1:]) == 1
    rows = table(tmp_path / "all" / "scans.csv")
    assert [(r["status"], r["message"]) for r in rows] == [("failed", "RuntimeError: out of memory")] * 2 and table(tmp_path / "all" / "levels.csv") == []
    # One scan that breaks does not stop the run or fail it, and --resume tries it again.
    monkeypatch.setattr(afm_series, "measure", lambda a, *rest: broken(a) if len(done.append(1) or done) == 1 else measure(a, *rest))
    done = []
    assert afm_series.main(args[:1] + [str(tmp_path / "one")] + args[1:]) == 0
    assert [r["status"] for r in table(tmp_path / "one" / "scans.csv")] == ["failed", "measured"]
    assert afm_series.main(args[:1] + [str(tmp_path / "one")] + args[1:] + ["--resume"]) == 0 and len(done) == 3
    assert [r["status"] for r in table(tmp_path / "one" / "scans.csv")] == ["measured", "measured"]
    assert json.loads((tmp_path / "one" / "run.json").read_text())["counts"] == dict(measured=2, refused=0, failed=0, skipped=0)


@needs_processes
def test_command_line_process(tmp_path):
    folder = tmp_path / "scans"
    folder.mkdir()
    (folder / "graphene.gwy").write_bytes(gwy_bytes(flake() * 1e-9, 240 * 4e-9, 200 * 4e-9))
    command = [sys.executable, str(ROOT / "tools" / "afm_series.py"), str(folder), str(tmp_path / "out"), "--mode", "flakes", "--unit", "0.335", "--offset", "0.4"]
    first = subprocess.run(command, capture_output=True, text=True)
    assert first.returncode == 0, first.stderr
    assert "measured     1" in first.stdout and table(tmp_path / "out" / "scans.csv")[0]["flake_layers"] == "3"
