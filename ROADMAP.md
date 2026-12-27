# Nanoveris Studio (SEMLab) roadmap

SEMLab is an open-source, Gwyddion-style workspace for scanning electron microscopy: imaging, lithography, materials, particles, thin films, cross-sections and EDS overlays.

Each item follows the same loop: plan here → failing tests (fixtures in `backend/tests/fixtures/`) → smallest change → `make check` → run the app, screenshot, critique, fix → commit → tick. Every release adds live checks to `dist/changes.html`. Assumptions go in `DECISIONS.md`.

Status: `[x]` done · `[~]` in progress · `[ ]` open.

## Done before this roadmap (0.4–0.5)
- [x] Zeiss CZ_SEM and FEI calibration, single-plane grayscale TIFF reader, metadata tests
- [x] Instrument info bar excluded from Grains and FFT
- [x] Line profiles with band averaging, Gaussian / edge / line-width / linear fits, multi-profile plot, CSV
- [x] Clean blue theme, browser cache busting

## M1 Engineering base (0.6)
- [x] Local git history, `make check` (ruff, esbuild build, pytest), `ROADMAP.md`, `DECISIONS.md`
- [x] Fixture generator `tests/fixtures/make_fixtures.py`: synthetic vendor TIFFs and calibration gratings with known pixel size

## M2 Vendor import (0.6)
- [x] Vendor reader plugins in `backend/vendors/`: Zeiss, Thermo Fisher/FEI, Tescan, JEOL, Hitachi, generic; each returns pixel size (nm), kV, magnification, WD, detector, date, stage, raw key/values
- [x] Sidecar metadata files (JEOL `.txt`, Hitachi `.txt`, Tescan `.hdr`) matched to the image by base name
- [x] Metadata inspector: vendor, calibration source, full raw metadata (searchable)
- [x] Manual calibration: pixel size or known length of a drawn line, stored per workspace and in projects
- [x] Calibration tests: grating fixtures measured through the feature, distance and profile tools agree with the known pitch within 1 %

## M3 Performance with many large images (0.6)
- [x] Metadata and thumbnail cache keyed by file hash; `/api/files` no longer decodes every image
- [x] Thumbnail endpoint; image list lazy-loaded (`loading=lazy`)
- [x] Benchmark: 100 × 2048×1536 TIFFs, catalogue < 2 s cold and < 0.3 s warm (measured 0.35 s cold, < 1 ms warm; `backend/bench.py`)

## M4 Layers and non-destructive editing (0.7)
- [x] Layer opacity, delete, solo; originals stay read-only (test that originals are byte-identical after every tool)
- [x] Display adjustments (black/white point, gamma, colour map, auto levels from a histogram without the info bar) as a view setting saved in projects, never written to data

## M5 Measurement tools for all SEM workflows (0.7)
- [x] Particle analysis: per-particle area, ECD, Feret, circularity, edge exclusion, optional watershed split, size histogram, CSV
- [x] Area / polygon ROI tool: area, perimeter, mean intensity
- [x] Cross-section and thin-film thickness: tilt correction (cross-section face ÷ sin θ, surface ÷ cos θ), multi-point thickness along an interface
- [x] FFT periodicity readout: dominant spatial period and orientation with uncertainty

## M5b ImageJ / Gwyddion essentials (0.8)
Picked from the tools SEM users reach for most in ImageJ/Fiji and Gwyddion (see DECISIONS.md, 2026-12-06).
- [x] Filters as non-destructive layers: Gaussian, median, unsharp mask, CLAHE, rolling-ball / plane background subtraction, FFT band-pass and periodic-noise (notch) removal
- [x] Threshold tool with live preview (Otsu, Li, triangle, manual), morphology (open/close/fill holes), binary mask as a layer; mask reused by particles and ROI stats
- [x] Histogram and intensity statistics for the image or ROI (ImageJ Analyze > Histogram/Measure)
- [x] Radial-averaged PSD (Gwyddion)
- [x] Plot profile along polylines; radial (azimuthal-average) profile around a point
- [x] 2D autocorrelation with correlation length and lattice period (Gwyddion ACF)
- [x] Angle distribution / orientation (OrientationJ-style structure tensor) for fibres and lines
- [x] Multi-point counting tool with categories (ImageJ Cell Counter)
- [x] Scale bar and annotation burn-in on exported PNG/TIFF copies (never the original)
- [x] Crop and rotate as views: covered by zoom/pan and cropped exports (see DECISIONS.md)
- [x] Drift registration against a reference with difference / aligned-reference layers
- [x] Side-by-side montage view with synchronized zoom/pan
- [x] Line edge/width roughness (LER/LWR, 3σ) along lines for lithography

## M6 EDS overlays (0.8)
- [x] Import element maps (grayscale or RGB TIFF/PNG), assign colour, opacity and threshold, registered to the SEM field of view
- [x] Element fraction inside ROIs and per particle

## M7 Batch work (0.8)
- [x] Batch run of one tool over selected images with a summary table and CSV
- [x] Recorder: replay the analysis steps of one image on other images (moved from M5b)
- [x] Batch comparison grouped by magnification (exists) checked against fixtures

## M8 Reports (0.8)
- [x] PDF report includes profile plots and fits, particle histograms, metadata table, method text
  - plan: new `backend/report.py` (reportlab platypus): per image a metadata table (vendor, kV, WD, mag, detector, pixel, FOV, SHA-256), the image with measurement paths, a results table, then per result a plot (profiles with fit, particle ECD histogram, threshold histogram, PSD/ACF/radial curves, orientation histogram) and its method text. Plots drawn with reportlab graphics, no matplotlib.
- [x] CSV export covers every result type
  - plan: `report.csv_rows()` — summary row + stats (list or dict) + named scalar extras for every tool, per-item tables (particles, FFT peaks, thickness lines, counter categories, EDS elements/particles, features, design rows, anomalies, fit parameters); optional `series: true` adds curve points. Test: every tool's result through /api/export/csv yields its own rows; threshold's dict stats no longer crash export.

## M9 DXF alignment and anomaly detection (0.9)
- [x] Alignment recovers a known rotation, mirror and offset on synthetic fixtures; optional scale refinement
- [x] Anomaly rules tested on synthetic defects (bridge, missing shape, particle) with expected ranked causes

## M9b Profile step fit (Aurelia, 09:48)
- [x] Multi-step fit on a line profile: every step (line) width and every gap width along the profile, with 1σ fit errors, pitch; shown in a table, plotted, in CSV/PDF and batch
  - plan: `fit='steps'` in profile.py: threshold at mid-level to find edges, then fit each edge with an erf (position, width) on its own window, plateaus from medians; widths = differences of edge positions, σ from the edge covariances. Tests on synthetic multi-line profiles with known widths and noise.

## M9c File management (Aurelia, 09:41)
- [x] Search, sort, folders/sub-folders, tags, notes, stars; rename with sidecar, calibration and measurements following; multi-select; Trash with restore/empty; hide samples; download original; import into a folder or a whole folder; project name; organisation kept in saved projects

## M9d Share SEMLab with others (Aurelia, 09:41)
- [x] One-click packages for colleagues (Windows, macOS, Linux) and a multi-user server option; documented in README and SHARING.md

## M10 Polished, keyboard-friendly UI (0.9)
- [x] Every tool and tab reachable by keyboard; shortcut sheet complete; visible focus rings
- [x] Empty, loading and error states for every panel; contrast checked in both themes
- [x] Screenshot critique of each panel at 1366×768 and 1920×1080

## M11 Review pass (1.0)
- [x] Security: upload limits, path handling, zip import, DXF parsing, CORS
- [x] Performance profile of every tool on large images
- [x] Accessibility audit
- [x] Documentation: README, USER_GUIDE.md, PLUGINS.md, CHANGELOG.md
- [x] New roadmap items from the review (M12 below)

## M12 After 1.0 (from the review)
- [ ] Run the Windows package on a real Windows PC (first start is the acceptance test)
- [ ] Optional HTTPS in lab-server mode (today: reverse proxy)
- [ ] Docker image for lab servers (no runtime here to test it)
- [x] Multi-frame TIFF stacks; DXF block expansion (1.1)
- [ ] Polygon-fill overlays for merged areas in the PDF report

## M13 Full image analysis suite (1.1)
- [x] Synthetic demo images with known answers; a clean clone starts and passes its tests
- [x] Processing chains with preview, saved as new images with provenance
- [x] Stacks, colour and PNG/JPEG pictures
- [x] Trained pixel segmentation; class masks
- [x] Grain size, fibre diameter, image quality, calibration check, uncertainty budget
- [x] Recipes: save, load, command line
- [ ] Check grain size and fibres on real micrographs measured by hand
- [x] Two-tile overlap stitching in 1.2; global mosaics remain open
- [ ] Touching or crossing fibres followed one by one
- [ ] Tilt and scan-distortion correction from a 2D grid standard

## M14 Specialist workbench (1.2 review build)
The [validation matrix](VALIDATION.md) tracks tested features and boundaries. The [modality proposal](MICROSCOPY_MODES.md) covers a separate future TEM/AFM effort.

- [x] Contacts, edge spectra, pooled powder distributions, phase fractions and chemistry screening.
- [x] Affine/projective registration, exploratory strain and calibrated quadrant integration.
- [x] Serial-section and time summaries, connected volume, small-volume diffusion, two-tile stitching.
- [x] Versioned analysis endpoint, source-tree Python API, folder watcher and research ZIP.

## 2.0 beta coverage

Implemented parts of the following gates, not completion of the gates:

- M15: two-axis near-aligned grid, local scale profiles and matched 40/50/60% width sensitivity. No full scan-distortion field.
- M16–17: freehand polygon labels, native tiled prediction, training JSON export, hand-mask comparison with one-to-one object matching. No evaluation on licensed reference fields or bundled models.
- M18–20: line overlap fits, page-streamed calibrated energy cubes, Z statistics, gated time tracks, beam fluence and symmetric stereo landmark heights. No calibration against vendor standards.
- M21–22: desktop installer, opt-in update checks, TIFF association, installed Windows smoke test, NeXus-style export. Signing, distribution and independent deployment review are separate gates.
- TEM/AFM: [implemented subset and proposed extensions](MICROSCOPY_MODES.md).
- Separate [Python extras](PYTHON_TOOLS.md): installable wheel, optional ONNX contract, prealigned stage mosaics, OME-Zarr export, local replay and review logging. Real model evaluation, global position refinement, in-app pyramid viewing and secure institutional integrations remain outstanding.

## 2.1 research preview coverage

Done in this build ([details](CHANGELOG.md), [evidence](VALIDATION.md)):

- Public held-out validation of particle detection with a repeatable tool. Detection rebuilt after the 2.0 detectors failed on real micrographs.
- Review desk with recorded, replayed edits. Hash-chained audit trail. Native import of DM3, DM4, SER, EMD, MRC, `.gwy`, Bruker Nanoscope and Asylum `.ibw`, each compared with an independent reader on public sample files.
- Frames up to 4096 × 4096 pixels and files up to 300 MB; larger native frames are block-averaged with a record. Export and numerical replay for every group workflow.
- Group workflows: assembly order, phase match, step terraces and flake layers, domain pattern, device geometry for transport.
- Campaign runner with manifest, resume and trend plot. Laboratory manual, citation file, draft software paper, project page.

## Required before routine laboratory use

| Gate | Why it cannot be closed from here | Who closes it |
|---|---|---|
| Validation on each lab's own instrument | Needs annotated images from that microscope and sample type. Public sets are other materials and microscopes. | The lab, with `tools/validate_lab.py` on its own annotated fields |
| Pixel-size check per instrument | Needs a certified standard on the real microscope | Instrument responsible |
| Signed Windows and notarized macOS installers | Needs paid certificates issued to a named publisher | Project owner |
| Reader comparison with vendor programs; remaining formats (Park, NT-MDT, spectrum images, 4D-STEM) | The shipped readers agree with independent open-source readers on public sample files. Agreement with DigitalMicrograph, Velox, TIA, NanoScope Analysis and the Asylum software on a lab's own files has not been checked | Project, with files from users |
| Deep-learning detector option | A network such as Cellpose or StarDist through the existing ONNX path needs weights with a licence that allows redistribution and its own held-out test | Project |
| Independent user test | A colleague installs, completes a reference task and exports without help | First pilot lab |
| First tagged release with DOI | Publishing is the owner's decision | Project owner |

## Remaining milestones
| Milestone | Workflow and acceptance gate |
|---|---|
| M15 Metrology | Measure two-axis grating standards, persistent instrument profiles, CD threshold sensitivity and scan distortion. Verify known pitch and injected uncertainty terms across settings; benchmark line PSD across noise and pixel scales. |
| M16 Labels and optional models | Polygon labels, EDS features, tiled inference, mask correction, ONNX prompts and external training exchange. Test untouched fields and devices, dummy models and overlap seams. No model weights in default installs. |
| M17 Domain validation | Hand-count reference fields for inclusions, dimples, fibres and cracks. Validate pooled sampling, agglomerates, shape similarity, area fractions and standards-specific reporting with licensed procedures. |
| M18 Spectroscopy | Calibrated spectrum cubes, vendor readers, line deconvolution, standards and phase associations. Check against certified compositions and held-out minerals. Evaluate optional RosettaSciIO, HyperSpy and EBSD readers. |
| M19 Scale | Global stage mosaics, pyramid viewing, out-of-core volume processing and OME-Zarr. Benchmark 100 fields, 2,000 slices and a 20k mosaic with peak memory, seams and full-resolution measurement checks. |
| M20 Dynamic and 3D | Stereo, sample-validated detector response, calibrated DIC corrections, tracking, dose, interactive surfaces and elastic correlation. Compare against reference heights, rigid runs and independent landmarks. |
| M21 Interoperability | Installable package, NeXus/HDF5, authenticated ELN and OMERO exchange, audit logs and signed reports. Require round trips and an independent deployment review. |
| M22 Assistance and release | Optional evidence-linked assistant, consent for changes, end-to-end accessibility, real Windows smoke tests and release review. Keep scientific claims linked to data, never present screening as certified analysis. |
