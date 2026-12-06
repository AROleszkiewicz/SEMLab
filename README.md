# SEMLab

The React workspace uses a FastAPI image-processing service. Each algorithm lives in its own `backend/plugins` module and returns a measurement plus optional layers or traces. Source TIFF bytes are never edited.

## Run locally
- Windows without Python: unzip `SEMLab-<version>-windows.zip`, double-click `SEMLab.bat`.
- With Python 3.10+: `start-semlab.bat` (Windows) or `./start-semlab.sh` (macOS/Linux); the first start installs the requirements into `.venv`.
- Developers: `pip install -r backend/requirements.txt -r backend/requirements-dev.txt`, then `make run` (port 8000) and `make check`.

Sharing with colleagues (project files, Windows package, lab server with accounts): see [SHARING.md](SHARING.md).

## Tests

From `backend/`: `pip install -r requirements.txt -r requirements-dev.txt`, then `python -m pytest tests`. The suite needs no browser and runs in about a second.

- `tests/test_metadata.py`: the TIFF reader and calibration. Real ZEISS samples (pixel size, kV, magnification, WD, detector, date, stage), CZ_SEM pixel sizes in nm, µm and mm, unknown units, FEI square and non-square pixels, plain TIFFs (print resolution ignored), 16-bit and float data, MINISWHITE, grayscale and colour palettes, and rejection of RGB, multi-page and NaN images.
- `tests/test_data_bar.py`: info-bar detection and its exclusion from the grain and FFT results.
- `tests/test_design_file.py`: DXF layers, units and temp-file clean-up; `/api/files` lists the design.

The browser flow test (`node qa.mjs`, see FLOWS.md) needs Playwright and a running server.

## Scientific scope

Input supports single grayscale TIFF planes, including linear grayscale palette images. Calibration uses ZEISS CZ_SEM or square FEI scan pixels; otherwise dimensions remain in pixels. No TIFF print-resolution assumption. Grain analysis segments bright connected components; it does not identify crystal boundaries. Batch comparison uses the same fixed segmentation settings on every image. DXF alignment centers the chosen modelspace layer, respects drawing units, and supports rotation and translation; auto-registration estimates translation only. Deviations are from visible CAD edges to nearest Canny edges, not certified fabrication errors.

FFT uses native intensities with mean removal and a Hann window. Filters use the display-intensity plane. Screening ranks clipping hypotheses by the affected fraction; this is a deterministic assistant, not a trained diagnostic model.

## Project handling

Save whole project downloads originals, reference files and derived results in a portable ZIP-based .semlab file. Reimport to restore analysis state. Imported originals with conflicting names are rejected. Local server storage is not a long-term backup. The hosted request limit is 10 MB per upload. Multi-frame TIFFs, 3D stacks, unsigned-integer anisotropic calibration workflows, and block-reference expansion in CAD are outside this version.

## Metrology (0.3)

- `backend/metrology.py`: one-click feature detection. Gaussian sigma 1 px, edges at 50 % between background and feature level on a sub-pixel contour, info bar excluded. Length and caliper width from the minimum-area rectangle; line width, edge roughness and width roughness (3 sigma) for features with aspect >= 3; pitch to the next parallel line.
- Uncertainty: 1 px combined with the edge shift for a +/-10 % change in edge level. Pixel-size calibration and SEM edge bloom are not included. Roughness includes image noise.
- `backend/compare.py` and `POST /api/compare`: groups images by magnification and pixel size, registers them (rotation scan, translation voting, Hungarian matching) and reports per-track differences with combined uncertainty and statistics.
- `backend/plugins/design.py`: DXF closed shapes rasterised at the image pixel size, aligned by normalised cross-correlation over quarter turns and mirror plus rigid refinement, or by an explicit matrix for manual adjustment. Returns a signed edge deviation map and measured vs designed dimensions per shape.
- Replaced: the batch endpoint and the old alignment plugin.

## 0.4: design-based features, merged areas, anomaly detection
- `plugins/design.py`: sparse candidate search for close-ups, edge-based polish, shape type (rectangle / circle / polygon), area comparison, merged areas (`bridges`: printed material inside a designed gap). Non-rectangular shapes are measured along the axes of the design's own bounding box.
- `anomaly.py` + `plugins/anomalies.py`: rule-based flags (merged features, missing or incomplete shapes, residue or particles, cracks or voids, edge notches and protrusions, rounded corners, width deviation, pattern distortion, brightness deviation, saturation, scan steps). Each flag has location, size in nm, confidence (0–1, how far the signal exceeds its threshold; not a calibrated probability) and ranked causes. Each cause is labelled cited literature, fabrication knowledge or guess; the references are listed in `anomaly.REFS`.
- Assumptions: positive resist with metal lift-off, bright = metal; dose section = order of `Layer_<n>` layers (base dose × (1 + step × index)); close-ups cannot tell dose sections apart, so tick only the imaged section's layer. Brightness is not a thickness measurement.

## 0.4.1: tests and info-bar fix
- Added the backend test suite above.
- Fixed: Grains thresholded the whole frame, so the bright instrument info bar was counted as an object, tinted the bar pink and roughly doubled the reported coverage (Group_2_10_120_1: 12.2 % before, 6.2 % after). Grains and FFT now use only the rows above the info bar, found by `metrology.data_height`, and their method text says where the cut was made. Filters still smooth the whole display, as before.
- Fixed on Windows: opening a DXF failed with `PermissionError` (HTTP 500 on `/api/files`) because the temporary copy was reopened while still open. It is now closed before reading and deleted afterwards.

## 0.5: line profiles with fits, several profiles, blue theme
- `plugins/profile.py`: profiles are averaged over a band (1–201 px wide, default 5) perpendicular to the line, sampled every pixel, and returned with distance in nm (px when uncalibrated) and the standard deviation across the band. Optional least-squares fits: **Gaussian** (centre, FWHM), **edge** (erf: 50 % position, 10–90 % width), **line width** (two erf edges: width between the 50 % edges, centre, edge sharpness), **linear** (slope). ± values are 1σ errors from the fit covariance, so they show fit precision only and leave out pixel-size calibration and SEM edge bloom. A fit range limits the samples used. `POST /api/fit` fits any x/y series, for example a reference profile.
- Front end: every profile is kept (P1, P2, …) and drawn in its own colour on the image, with its averaging band. The new **Profiles** results tab overlays all visible profiles and any reference profiles in one plot, with optional 0–1 normalisation, a hover crosshair that reads every curve, and drag-to-select fit ranges. Each profile has its own fit model and shows its results with R². Fits with R² below 0.8, or with a width uncertainty above half the width, are marked "poor fit". **Export CSV** writes all samples plus every fit parameter. The main CSV export also includes profile fits.
- Theme: clean blue light theme by default, with a navy dark theme (the theme switch is remembered). Series colours come from a colour-blind-checked categorical palette.
- Tests: `tests/test_profile.py` (fits recover known widths, band averaging, the real image, `/api/fit`). 38 backend tests; `qa.mjs` gains a line-profile flow, so 10 browser flows in total.

## 0.6: vendor metadata, manual calibration, speed
- Vendor readers in `backend/vendors/` (one module each): ZEISS (CZ_SEM tag), Thermo Fisher/FEI (FEI tags), TESCAN (tag 50431 or `.hdr`), JEOL (`.txt`), Hitachi (`.txt` or ImageDescription), and a generic reader. Import a metadata file together with its image; it is paired by base name. The Metadata tab shows vendor, calibration source, acquisition fields, field of view and every raw key (filterable).
- Manual calibration: type a pixel size, or draw a Distance line along the scale bar and enter its length. Stored in the workspace and in saved projects; originals are not touched.
- `backend/library.py` caches metadata (header only), decoded images (LRU) and thumbnails (`/api/thumb`). `python bench.py` from `backend/`: 100 × 2048×1536 TIFFs list in about 0.35 s cold.
- Lines cut by the image edge now get width, roughness and pitch.
- Developer workflow: `make check` (ruff, bundle, pytest), `make qa URL=…` (browser flows), `make fixtures` (synthetic vendor files with known calibration in `backend/tests/fixtures/`). Plans in `ROADMAP.md`, assumptions in `DECISIONS.md`.
