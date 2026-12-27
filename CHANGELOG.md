# Nanoveris Studio (SEMLab) changelog

## 2.1.0 research preview
- **Browser edition.** `web/` builds Nanoveris Studio as a static page: the unchanged backend runs inside the browser tab (Python compiled to WebAssembly), so nothing is installed and the images a visitor opens are not uploaded. `make web` builds it, `make web-check` runs the whole test suite inside that engine, and `web/parity.py` compares the outcome with the desktop run. `qa/browser-edition.js` checks the page in a real browser and `web/compare_runs.py` compares what it creates with the desktop engine, file by file. Limits (one thread, a first download of about 60 MB, nothing kept between visits, no JPEG-compressed TIFF) are listed in the page and in [web/README.md](web/README.md).
- **Flake layers: wrong height after disturbed scan lines.** An unattended folder run over six published PdTe2 film scans reported 19.06 nm for a film of about 31 nm: two distorted scan lines were read as a height offset between the two halves of the image. The alignment now makes a second start across such a band, the aligned reading is no longer preferred when it accounts for less of the field, and no flake height is reported when more than half of the field lies outside every plateau. The scan now reads 30.65 nm; the other 35 recorded runs are unchanged. See [VALIDATION.md](VALIDATION.md) for what is still open.
- **LZW TIFF without imagecodecs.** LZW-compressed TIFF files are read where the `imagecodecs` package is absent (the browser edition, minimal installs), through the TIFF library inside OpenCV with a plain decoder as a fallback.
- **Unreadable TIFF compression says so.** A TIFF file whose compression cannot be decoded on the machine at hand (JPEG and the floating-point predictor in the browser edition, or any install without `imagecodecs`) is refused with the name of the compression and what to do about it, in place of the library's internal error.
- **Fixed.** The median filter no longer fails where threads cannot be started (found by running the test suite in the browser engine).
- **Fixed.** Files chosen in the Import dialog while another step was still running were dropped without a word. The file fields are now disabled until that step has finished (found by the real-browser check).
- **Fixed (privacy).** A project file (`.semlab`) could name a picture at any address in one of its results, and the page fetched that picture when the project was opened, which told the address who had opened the file. Nothing in such a file could run, and no image data or file name was sent. Pictures in a result are now shown only when they are embedded in it, and the import step drops any other address (found by a review before publication and reproduced in a real browser on the earlier build).
- **Browser edition: content policy.** The page tells the browser to refuse every connection except to the address the Python runtime is downloaded from, every picture that does not come from memory, and every form, frame, plug-in, font and media element. The real-browser check confirms the refusals in the page and inside the engine's worker; see [web/README.md](web/README.md).
- **Fixed (browser edition).** In WebKit, the engine of Safari, about one start in three or four stood still at a library for between 20 seconds and more than four minutes: the browser did not wake the engine's worker after compiling the library. The worker now keeps itself awake while it starts or answers. Ten of ten starts then took 20 s in the Linux build of WebKit; Safari itself is not tested.
- **Browser edition: a slow start says so.** If the start reports nothing for 45 seconds, the loading card says that the step is taking longer than usual and offers to start again. The real-browser check now passes in Chromium, Firefox and WebKit.
- **Browser edition: a hosted copy.** Build `2.1.0-beta.1.d8977255` is published at <https://nanoveris-studio.pplx.app>. The files served there equal the build byte for byte, and the real-browser check passes against that address in Chromium and WebKit, and in Firefox once HTTP/2 is switched off on the test machine (see VALIDATION.md for why that is taken to be the test machine and what is still unconfirmed).
- **Flake example.** The demonstration images now include `z_afm_flake.tif`, a generated flake of three and five layers of 0.65 nm on a tilted substrate with offsets between scan lines. Open it, choose AFM, Step terraces & flake layers, and "Use synthetic reference settings": the expected result is 1.95 nm. It is a generated scan with a known answer, not a measurement of a real flake. The hosted copy was updated to build `2.1.0-beta.1.d6f67e60`, which includes it; on that build only the group workflows (`qa/groups.js`, flake example included) were rerun, in Chromium.
- File names are shown as they are: the prefix `Group_2_` is no longer cut from names in the file list and in the series tables.
- [SECURITY.md](SECURITY.md) says how to report a vulnerability and what the software does and does not promise.
- Downloads of a project that was never named are called `Nanoveris project` (they were still called `SEMLab project`).
- **Public validation.** `tools/validate_public.py` scores the particle detectors on two held-out public sets. The 2.0 detectors scored F1 0.19 to 0.44 on real micrographs; see [VALIDATION.md](VALIDATION.md).
- **ImageJ on the same fields.** `tools/benchmark_imagej.py` runs three fixed ImageJ recipes (threshold, fill holes, watershed, Analyze Particles) on the same public fields through the same scorer: F1 0.42 to 0.49 against 0.72 for the Nanoveris default on gold nanoparticles, 0.37 to 0.46 against 0.52 on mixed literature micrographs. ImageJ computes faster, and size filters applied to its output with hindsight raise it to 0.55 to 0.56 on gold and to 0.52 on the literature panels (`validation/imagej_size_filter.json`); trained ImageJ plugins were not tested.
- **Detection rebuilt.** Threshold detector with background flattening, scale-bar removal and a speck filter. Touching particles are divided by a relative-depth watershed. Forest v2 is trained on public micrographs with separate core and rim classes. New interface default: flattened threshold with splitting and a 20% speck filter. Saved 2.0 recipes replay with their original detector.
- **Statistics.** Shape classes (cube, sphere, faceted, rod), field-bootstrap 95% intervals for D50 and CV.
- **Review desk.** Reject, cut and join outlines; edits are stored with the measurement and replayed.
- **Group workflows.** TEM assembly order and phase matching; AFM step terraces, miscut and flake layers; domain patterns for MFM, PFM and Lorentz TEM; device geometry for transport with propagated uncertainty. Each exports NeXus and replays numerically with `semlab-review`.
- **Step terraces.** Tilt and scanner bow are taken from the terraces themselves; scan lines are aligned only when their offsets exceed what pixel noise explains; pixels next to step edges are left out by a margin found from the data. The result carries one row per level and an uncertainty within the scan that combines pixel noise, the background model, the halves of the field and the spread of the level spacings. No step height is reported when the levels are not resolved (pixel noise above roughly half a step, a background beyond tilt and bow, terraces a few pixels wide) or when that uncertainty exceeds 10 %. Double steps and steps near one half of the expected step carry a caution. Frames up to 4096 × 4096 pixels. `tools/validate_terraces.py` repeats 148 generated runs: 110 reported within 0.90 % of the true step, 38 refused.
- **Step terraces on published scans.** The first run on real AFM and STM scans found faults that no generated case had shown: 6 of 23 scans went wrong, among them a step 46 % too high after scan-line alignment and a standard error ten times too small. After the repairs `tools/validate_terraces_public.py` downloads 36 published scans and reports 16 step heights, each within 0.65 % of the range of an independent estimate where one exists, and refuses 20. Thirteen of the 36 were held back from development. See [VALIDATION.md](VALIDATION.md) for the first runs, the held-back set and the limits.
- **Flake layers rebuilt.** The first version failed on published scans (negative heights, no handling of scan-line offsets, flakes split into dozens of plateaus). Plateaus now come from the height histogram, both scan-line treatments are measured and the height within single scan lines decides between them; a single level, a surface rougher than half a layer and levels along the slow scan axis only are refused. On 18 published scans 9 heights are reported, 7 inside the range of an independent estimate and 2 just above it, and 9 are refused. Counting one to three layers is not validated on real scans.
- **Cautions next to the number.** Terrace and flake results list their cautions directly under the reported value, not only inside the method text, and return them as a list (`cautions`). The height histogram of a flake scan is drawn around the plateaus, so debris far above them no longer squeezes the levels into the first bins.
- **Refusals and uncertainty on screen.** A refused measurement shows its whole reason at the top of the window (it was cut after 250 characters, in the middle of the sentence that says what to change) and the status line points to it. The step height is shown with its uncertainty in the headline, not only in the table. Population statistics show four significant digits and the last axis label is no longer clipped.
- **AFM series.** `tools/afm_series.py` measures a folder of Gwyddion, Nanoscope, Asylum, Nanonis `.sxm`, ISO 28600 `.spm` or TIFF scans: step terraces or flake layers, one row per scan with its uncertainty and every caution, refusals listed with their reason, resumable. `--rows`, `--substrate` and `--offset` set the scan-line alignment, the substrate level and the first-layer offset.
- **Native files.** TEM: Gatan `.dm3`/`.dm4`, FEI/TIA `.ser`, Velox and Berkeley `.emd`, `.mrc`. AFM and STM: Gwyddion `.gwy`, Bruker Nanoscope, Asylum Research `.ibw`, Nanonis `.sxm`, ISO 28600 text `.spm`, one image per channel with heights in nanometres. Every reader is compared with an independent open-source reader on public sample files: 148 files, 87 identical, 41 refused with a reason (spectra, stacks, force curves), none different, 20 without an independent reference (15 ISO 28600 text files checked against a plain parse of the text only, 5 EMD files). Not yet compared with the vendor programs.
- **Larger data.** Frames up to 4096 × 4096 pixels, files up to 300 MB, 200 million pixels pooled over fields. A larger native frame is block-averaged on import and the record says so. Files can be dropped on the window.
- **Audit trail.** Hash-chained log of every analysis and import, with verification and export.
- **Lab validation.** `tools/validate_lab.py` scores every detector on a lab's own annotated fields.
- **Campaigns.** `tools/tem_series.py` takes a synthesis manifest, resumes stopped runs and plots D50 against a reaction condition.
- **Windows.** Installer and portable package are named Nanoveris Studio; the portable package includes the command-line tools, and the Windows build now runs the native-reader tests, imports a Velox `.emd` into the packaged app and runs both series tools with the bundled Python.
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
