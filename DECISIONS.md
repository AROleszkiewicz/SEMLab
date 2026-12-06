# Decisions and assumptions

Each entry: date, decision, reason. Newest last.

- 2026-12-06 · **No GitHub repository.** History is a local git repository inside the source tree and ships in every release zip (`SEMLab-source-<version>.zip`). Sample images in `backend/samples/` are the user's data: they ship in the zip but are not committed.
- 2026-12-06 · **Lint scope.** Ruff runs correctness rules only (F, E9, B006). The existing code uses a compact several-statements-per-line style; reformatting it would bury real changes in the history.
- 2026-12-06 · **`make check`** = ruff + esbuild bundle + pytest. The Playwright flow test (`make qa`) needs a browser and a running server, so it runs before each release, not on every commit.
- 2026-12-06 · **sem-meta not used.** Version 0.1.1 depends on Tesseract OCR and pymysql and does not document which vendors it reads. Vendor readers are written on top of tifffile (which already parses Zeiss CZ_SEM and FEI/Thermo tags) and small INI / key-value parsers, one module per vendor.
- 2026-12-06 · **Vendor formats assumed** (no real files from these instruments were available; fixtures are synthetic and follow published readers):
  - Tescan: INI text with `[MAIN]`/`[SEM]` sections in TIFF tag 50431, or a sidecar `.hdr`; `PixelSizeX/Y` in metres, `HV` in volts, `WD` in metres.
  - JEOL: sidecar `.txt` with `$KEY value` lines; pixel size = `$$SM_MICRON_MARKER` length ÷ `$$SM_MICRON_BAR` pixels (as the ImageJ JEOL macro does); `$CM_MAG`, `$CM_ACCEL_VOLT` (kV), `$CM_SIGNAL`, `$CM_DATE`, `$SM_WD` / `$CM_WD` (mm).
  - Hitachi: `[SemImageFile]` key=value text, in a sidecar `.txt` or in the TIFF ImageDescription; `PixelSize` in nm, `AcceleratingVoltage` in volts, `WorkingDistance` in µm, `Magnification`, `SignalName`, `Date`.
  - When a vendor field cannot be read the value is shown as "Not recorded"; pixel size is never guessed from the TIFF print resolution.
- 2026-12-06 · **Square pixels only for calibrated measurements.** When x and y pixel sizes differ by more than 0.1 %, the image is treated as uncalibrated and the inspector says why (as before for FEI).
