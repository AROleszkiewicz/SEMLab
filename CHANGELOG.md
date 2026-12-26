# Nanoveris Studio (SEMLab) changelog

## 2.1.0 research preview
- **Public validation.** `tools/validate_public.py` scores the particle detectors on two held-out public sets. The 2.0 detectors scored F1 0.19 to 0.44 on real micrographs; see [VALIDATION.md](VALIDATION.md).
- **Detection rebuilt.** Threshold detector with background flattening, scale-bar removal and a speck filter. Touching particles are divided by a relative-depth watershed. Forest v2 is trained on public micrographs with separate core and rim classes. New interface default: flattened threshold with splitting and a 20% speck filter. Saved 2.0 recipes replay with their original detector.
- **Statistics.** Shape classes (cube, sphere, faceted, rod), field-bootstrap 95% intervals for D50 and CV.
- **Review desk.** Reject, cut and join outlines; edits are stored with the measurement and replayed.
- **Group workflows.** TEM assembly order and phase matching; AFM step terraces, miscut and flake layers; domain patterns for MFM, PFM and Lorentz TEM; device geometry for transport with propagated uncertainty.
- **Native files.** Gatan DM3/DM4 and Gwyddion `.gwy` open directly with calibration, cross-checked against independent readers.
- **Audit trail.** Hash-chained log of every analysis and import, with verification and export.
- **Lab validation.** `tools/validate_lab.py` scores every detector on a lab's own annotated fields.
- **Campaigns.** `tools/tem_series.py` takes a synthesis manifest, resumes stopped runs and plots D50 against a reaction condition.
- **Fixed.** Assembly order no longer reports a dilute random field as ordered. Large axis values no longer clip in plots.
- Documentation: [laboratory manual](docs/MANUAL.md), [positioning and comparison](docs/POSITIONING.md), draft software paper, citation file and a project page in `docs/`.

## 2.0.0 beta 1
- Windows installer with desktop window, per-user data, TIFF opening, optional release checks and an installed-app test.
- AFM, lattice and diffraction workflows with synthetic examples. Calibrated step, texture, trace/retrace, islands and pits. Two-axis grid and symmetric stereo landmarks.
- CD threshold sensitivity, training polygons, native tiled forest inference, binary reference comparison, overlapping line fits, streamed grayscale Z/time/energy pages and conditional fluence.
- NeXus-style measurement export. Optional [Python package](PYTHON_TOOLS.md) for numerical replay, large mosaics and prompted ONNX inference.
- Review [scope and validation](VALIDATION.md) before use. Not a stable or signed release.

## 1.2 (review build)
- W opens a specialist workbench: contacts, powders, phase fractions, spectra, EDS decomposition and particle rules, correlative overlays, displacement and strain, four-quadrant topography and two-tile stitching.
- Welch spectra for edge, width and placement traces. Grain density, largest interior diameter and fibre network statistics. Up to eight painted classes, optional vote layer and majority cleanup. Blind-spot denoising with residual output.
- Stack volume, connectivity, optional diffusion and frame history. Fixed an off-by-one error in the projection range sent by the browser.
- Quality card after image import. Optional length uncertainty terms. Measurement records, RO-Crate-style research archive, Python facade, versioned tool route and local folder watcher.
- Experimental measurements require independent checks. See VALIDATION.md for scope and remaining gaps.

## 1.1 (2026-12-26)
- Process: chains of steps (geometry, background, denoising, sharpening, contrast, arithmetic) with live preview, saved as new images that record their parent and every step; one or many images at once.
- TIFF stacks (projections with sub-pixel drift correction), colour TIFFs and PNG/JPEG pictures as measurable images.
- Trained segmentation: paint examples, random forest, held-out accuracy, class masks, reuse on other images.
- New tools: grain size, fibre diameter, image quality, calibration check. A checked pixel size carries its uncertainty into later lengths.
- Recipes: save, load and run in Batch or from the command line (`backend/cli.py`).
- Synthetic demo images with known sizes. Fixed: a fresh clone failed to list files because the private samples were missing.
- Drift registration refined: errors on the demo stack fell from up to 1.8 px to about 0.03 px.
- Zoom at the pointer up to 4000 %, pixel readout, tool groups, side panels that scroll on their own. DXF blocks are expanded.
- Fixed: PDF export failed on a result with an empty histogram; small uncertainties showed as "± 0" in µm; browser shortcuts such as Ctrl+S also switched tools.
- New dependency: scikit-learn. A GitHub workflow runs `make check` on pull requests and on `main`.

## 1.0 (2026-12-06)
- Reports: PDF with a metadata table, the image with its measurements and scale bar, a grouped results table, a plot and method text per result (profiles with fit curves and parameters, particle size, threshold and orientation histograms, PSD, ACF, edge residuals); CSV covering every tool, with optional curve points.
- Profile step fit: every line (step) width and gap width along a profile with 1σ errors, pitch and edge sharpness.
- File management: search, sort, folders, tags, notes, stars, rename, multi-select, Trash with restore, hidden samples, original download, import into a folder or a whole folder, project name.
- Sharing: no-install Windows package, start scripts for macOS/Linux/Windows, lab-server mode with accounts and private workspaces (SHARING.md).
- DXF alignment and anomaly rules tested on synthetic frames with known rotation, mirror, offset, scale, bridges, missing shapes and particles; optional scale refinement.
- Accessibility: WCAG 2 AA audit clean in both themes; complete shortcut sheet; / , . shortcuts.
- Security: same-origin and host guard, no open CORS; 64 MB uploads. Faster median and band-pass filters.

## 0.9
- Batch runs with a step recorder and summary CSV; EDS element-map overlays; side-by-side view.

## 0.8
- Texture (PSD, ACF, orientation), LER/LWR, counter, threshold, drift/registration, polyline and radial profiles, image export with burned-in scale bar.

## 0.7
- Particles, area ROI, film thickness, FFT peaks; ImageJ/Gwyddion filters (Gaussian, median, unsharp, CLAHE, background, band-pass, notch).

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
