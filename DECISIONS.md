# Decisions and assumptions

Each entry: date, decision, reason. Newest last.

- 2026-12-06 · **No GitHub repository.** History is a local git repository inside the source tree and ships in every release zip (`SEMLab-source-<version>.zip`). Sample images in `backend/samples/` are the user's data: they ship in the zip but are not committed.
- 2026-12-08 · **Public GitHub repository, MIT.** Code lives at https://github.com/AROleszkiewicz/SEMLab. Only the EBL design is published, trimmed to layers 11 and 12 (`examples/`); the SEM images in `backend/samples/` stay out of the repository.
- 2026-12-06 · **Lint scope.** Ruff runs correctness rules only (F, E9, B006). The existing code uses a compact several-statements-per-line style; reformatting it would bury real changes in the history.
- 2026-12-06 · **`make check`** = ruff + esbuild bundle + pytest. The Playwright flow test (`make qa`) needs a browser and a running server, so it runs before each release, not on every commit.
- 2026-12-06 · **sem-meta not used.** Version 0.1.1 depends on Tesseract OCR and pymysql and does not document which vendors it reads. Vendor readers are written on top of tifffile (which already parses Zeiss CZ_SEM and FEI/Thermo tags) and small INI / key-value parsers, one module per vendor.
- 2026-12-06 · **Vendor formats assumed** (no real files from these instruments were available; fixtures are synthetic and follow published readers):
  - Tescan: INI text with `[MAIN]`/`[SEM]` sections in TIFF tag 50431, or a sidecar `.hdr`; `PixelSizeX/Y` in metres, `HV` in volts, `WD` in metres.
  - JEOL: sidecar `.txt` with `$KEY value` lines; pixel size = `$$SM_MICRON_MARKER` length ÷ `$$SM_MICRON_BAR` pixels (as the ImageJ JEOL macro does); `$CM_MAG`, `$CM_ACCEL_VOLT` (kV), `$CM_SIGNAL`, `$CM_DATE`, `$SM_WD` / `$CM_WD` (mm).
  - Hitachi: `[SemImageFile]` key=value text, in a sidecar `.txt` or in the TIFF ImageDescription; `PixelSize` in nm, `AcceleratingVoltage` in volts, `WorkingDistance` in µm, `Magnification`, `SignalName`, `Date`.
  - When a vendor field cannot be read the value is shown as "Not recorded"; pixel size is never guessed from the TIFF print resolution.
- 2026-12-06 · **Square pixels only for calibrated measurements.** When x and y pixel sizes differ by more than 0.1 %, the image is treated as uncalibrated and the inspector says why (as before for FEI).
- 2026-12-06 · **Lines cut by the frame are measured.** Gratings often fill the field of view; skipping lines that touch the edge left them without width or pitch. Width, roughness and pitch use the central 80 % of the visible line; the length of a cut line is a lower bound and stays flagged `truncated`.
- 2026-12-06 · **Hitachi stage position not converted.** Units differ between Hitachi models; the values stay in the raw metadata list instead of being shown in mm.
- 2026-12-06 · **Manual calibration lives beside the originals** (`.calibration.json` in the workspace, `calibration.json` in saved projects). It overrides vendor metadata until cleared, and the inspector shows both values. Results computed before a change keep their old values; the status bar asks to re-run tools.
- 2026-12-06 · **Caches.** Metadata and decoded images are cached in memory per file version (path, size, mtime, plus the sidecar's version); thumbnails also on disk in `backend/cache/`. Decoded arrays are marked read-only so a tool cannot alter cached pixels.
- 2026-12-06 · **Square-pixel tolerance 0.1 %** (was 0.001 % for FEI). Scan pixel sizes written as decimal strings differ in the last digits; within 0.1 % the mean is used.
- 2026-12-06 · **Bare-number pixel sizes are nm**: JEOL `$$SM_PIXEL_SIZE` / `$CM_PIXEL_SIZE` and Hitachi `PixelSize` without a unit. A unit, when present, is honoured.
- 2026-12-06 · **Lines cut along their side are not lines.** After the review of 0.6: a feature truncated by the frame counts as a line only when the frame touches it at its ends (outside the central 80 % of its length). Otherwise its width would be half the real width and its pitch wrong.
- 2026-12-06 · **Thumbnail disk cache capped at 200 MB**, oldest removed first; files are written atomically.
- 2026-12-06 · **Particles:** threshold on the 8-bit display view (Otsu by default); edge-touching particles excluded from size statistics by default (no Miles–Lantuéjoul correction, so number density reads low for large particles); ECD from projected area; D10/D50/D90 are number-weighted. Watershed split is optional and heuristic (median radius).
- 2026-12-06 · **Tilt correction (thickness tool):** tilt axis = image x axis, no scan rotation; only the y component is corrected. `cross_section` ÷ sin θ (FIB/SEM face, e.g. 52°), `surface` ÷ cos θ. θ = 0 means no correction. Films thinner than ~3× the edge blur read high.
- 2026-12-06 · **FFT periodicity:** wave-vector angle counter-clockwise from +x, folded to 0–180° (0° = vertical lines). Peak significance threshold ≈ 1 % false-alarm on noise; confidence bands high > 1e4, medium > 300 (relative power); peaks under 0.5 % of the strongest dropped; u floor 0.05 bin. The FFT covers the whole image area, so on non-periodic samples peaks come from object edges and are marked low confidence.
- 2026-12-06 · **ROI area** is the exact polygon (shoelace) area; intensity statistics use the rasterised mask, which includes boundary pixels.

## 2026-12-06 ImageJ / Gwyddion feature set (M5b)
Aurelia asked to add the commonly used ImageJ and Gwyddion features. Chosen for SEM work (not AFM height-specific tools such as tip deconvolution or 3D height rendering, since SEM grey levels are not heights): filters and background subtraction, threshold + morphology masks, histogram/measure, profiles (polyline, radial), radial PSD, 2D ACF, orientation analysis, cell counter, scale-bar burn-in on exports, stack/montage with drift registration, LER/LWR, and an analysis recorder for batch. Placed before EDS (M6) because batch (M7) and reports (M8) build on them.

## 2026-12-06 Filters
Filters are display layers only (8-bit PNG scaled 0.5–99.5 %); measurements always use the original data, as in Gwyddion's "presentation" concept. They are computed on raw intensities above the info bar. Rolling ball radius > 10 px runs on a min-pooled image shrunk by radius/10 (ImageJ also shrinks) to keep 1024×768 under 0.2 s; the full-resolution ball took 12 s. FFT band-pass mirror-pads to avoid wrap-around edges; the notch filter does not (periodic interference must stay a sharp peak) and removes a peak only if it is ≥10× the median of its frequency ring, so real image structure is not notched.

## 2026-12-06 Threshold tool
Thresholds act on display grey levels (0–255), the same scale as Particles, so "Use for particles" passes the value unchanged; Particles still applies its own smoothing (σ, default 1 px), so counts can differ slightly from the raw mask. The "mask reused by ROI stats" part of the roadmap item is covered by ROI intensity statistics plus mask area fraction for now; a mask-restricted ROI is left for the review pass. Live preview re-runs the tool 250 ms after a setting changes, once a first threshold exists for the image.

## 2026-12-06 Texture tools
PSD normalised so its mean over bins equals the variance (Hann window power corrected); density = that × pixel area. The PSD "dominant period" is flagged when the strongest ring is one of the two lowest (red-noise images such as sparse features on a flat background). ACF is unbiased (divided by overlap count), shown to ±¼ of the image; the lattice vector is the nearest near-maximum (≥99.5 % of the 5×5 local max, > 0.2) outside the ACF > 0.5 lobe around zero, so flat ridges of gratings give the perpendicular repeat. Orientation uses scikit-image structure_tensor with display y up; line direction = gradient + 90°, 0–180° CCW.

## 2026-12-06 LER / LWR
Edges are the 50 % crossing between line and background level of each perpendicular profile (σ = 1 px smoothing), searched from the background inward so grain texture inside a line cannot fake an edge; other lines must stay outside ±span. Positions with less than half the median line contrast (line ends, gaps) are dropped and counted. Edges are de-trended with a straight line before 3σ. Unbiased values subtract white noise estimated as var(Δ²e)/6 (valid when the roughness correlation length is several px); a full PSD-based unbiasing (Villarrubia & Bunday 2005) is a later refinement. On Group_2_16 the CD (1034 nm) agrees with the line-profile erf fit (1036.5 nm).

## 2026-12-06 Crop / rotate views, montage
No separate crop or rotate view: zoom and pan already crop the view, exports crop the info bar, and a rotated display would put measurement coordinates in a different frame from the original pixels (DXF alignment handles rotation where it matters). The side-by-side view shares one zoom/pan state and maps the cursor by relative position, so images of different size still line up at the same relative place; a note warns when magnifications differ.

## 2026-12-06 Review pass on M5b (subagent)
Fixed: PSD rings now reach the long side's Nyquist (short periods on wide images were lost); LER contrast check uses the median line contrast of kept rows; unbiased LER/LWR uses every avg-th profile for the noise estimate; image export checks the PNG header size before decoding client layers, caps layers at 500, converts 16-bit overlays and skips non-finite points; ACF peaks at the window edge are ignored; plane background starts from the majority level (no false tilt on steps); median capped at 15 px and rolling ball shrinks above 10 px for speed; polylines drop repeated vertices; counter refuses marks in the info bar and trims names; scikit-image pinned >= 0.26. Verified correct by the reviewer: PSD normalisation, orientation y-up convention, ACF lattice angles, drift sign, light-background rolling ball.

## 2026-12-06 EDS maps (M6)
Element maps are assumed to cover the same scan field as the SEM data area (the usual case when EDS maps and the SE image come from the same acquisition) and are resized to it; no automatic EDS-to-SE registration because the contrast differs too much for correlation; a map of exactly the SEM frame size is cropped at the SEM info bar. Colour-tinted maps use the maximum channel. Each map is normalised to its 99.5th percentile; thresholds are fractions of that. Results are relative intensities, not concentrations (no ZAF). The element is guessed from the file name (two-letter symbols anywhere, one-letter only with an X-ray line or as the last token) and can be edited. Any workspace TIFF can serve as a map.

## M8 reports (2026-12-06)
- Report code moved out of server.py into `backend/report.py`; the PDF uses reportlab platypus with plots drawn as reportlab graphics (no matplotlib dependency).
- DejaVu Sans (free licence, `backend/fonts/`) is bundled so σ, ≥, ², µ and ⁻ print correctly on every OS; falls back to Helvetica if missing.
- The PDF shows measured images first (one section each); images without measurements are one summary table at the end instead of a page each.
- The report image shows measurement paths, labels and the scale bar but not mask layers (threshold/particle/EDS overlays), which hide the image at print size.
- Results table: one bold row per result, its stats indented below; rows that repeat a label and value within one result are shown once.
- CSV: summary rows first, then per-item tables; unknown numeric fields are still exported as "<result>: <field>" so new tools are never silently dropped. Curve points only with `series: true` (checkbox in Export) to keep the default CSV short.

## M9 synthetic alignment and anomaly tests (2026-12-06)
- Synthetic SEM frames are rendered area-exact (8× supersampled fill, averaged down) so a drawn 0.4 µm line prints 0.4 µm; pixel-centre filling would add 1 px and bias every width.
- Scale refinement is opt-in (`refine_scale`, Design tab checkbox) and only applied for auto alignment with ≥ 3 centroid anchors and a fitted scale within ±5 %; otherwise the scale stays fixed by calibration and DXF units (the fitted value is still reported).
- Anomaly causes: "features are wider than drawn" counts as evidence only when the mean bias is significant (> 2 SE) and at least half a pixel. Found by the synthetic missing-shape test: a +4 nm (0.15 px) bias with a tiny SE demoted "under-exposure" below "resist residue".

## Profile step fit (2026-12-06, requested by Aurelia)
- One global least-squares fit (scipy curve_fit, bounded) of a sloping baseline plus one erf edge per transition, each edge with its own position, height and σ. Widths are differences of adjacent 50 % edge positions; their 1σ uses the full covariance (var1 + var2 − 2 cov12).
- Edges are found on the 5-sample smoothed profile at mid-level (5th/95th percentile) with ±15 % hysteresis; transitions closer than 3 samples cancel (noise chatter). No steps if contrast < 8× noise. Max 200 edges.
- "Line" = brighter segment by default (metal on substrate in SE images); a polarity setting swaps lines and gaps.
- Segments before the first and after the last edge are partial and are not measured (a note says so).
- Mean line/gap width carry the standard error over segments; poor-fit warning for steps uses R² and per-segment errors, not the spread of widths.

## File management (2026-12-06, requested by Aurelia)
- Folders, tags, notes and stars are workspace metadata (`.library.json` beside the imported copies); files are never moved on disk, so folders cost nothing and cannot break paths.
- Remove = move to `.trash/` (restorable with folder/tags/notes); "Delete permanently" needs a second click and only deletes SEMLab's copy. Built-in samples are hidden, not deleted.
- Rename only for imported copies; the paired vendor metadata file is renamed with the image, and calibration, organisation and measurement entries follow. Extension must stay the same.
- The project name lives in `.project.json`; saved .semlab projects include `workspace.json` (name + organisation).

## Sharing (2026-12-06, requested by Aurelia)
- Windows package bundles CPython from the official NuGet `python` package (python.org downloads are blocked from the build environment) plus win_amd64 wheels unpacked into site-packages; numpy's copy of msvcp140.dll is placed beside python.exe for OpenCV. No installer, no admin rights. Not executed on Windows during the build (no Windows machine available); the first real start is the acceptance test.
- Lab-server mode is HTTP Basic accounts from `SEMLAB_USERS` (name:password list); the account name selects the workspace, so a forged workspace header cannot reach other users' files. The launcher refuses `--share` without accounts. No HTTPS built in: documented to use a reverse proxy.
- Docker image not provided: no container runtime was available to test one.
- Launcher picks the next free port when 8000 is busy and opens the browser.

## M11 review: security and performance (2026-12-06)
- Removed `allow_origins=['*']`: any web page could read and change a local SEMLab. Added a same-origin guard: unsafe methods with a foreign or `null` Origin get 403; in desktop mode (no accounts) only Host 127.0.0.1/localhost/::1 is served (DNS rebinding). `SEMLAB_ALLOWED_HOSTS` adds names if ever needed.
- Frontend used the API base `__PORT_8000__` (left from the original hosting) unless opened as localhost, which broke network access; it now always uses the same origin.
- Upload cap 64 MB per file (16-bit 4k frames are ~25 MB); project import cap 600 MB uncompressed.
- Performance on 4096 × 3072 16-bit (4 cores): all tools succeed; slowest are median 7 px 2.7 s (was 8.5), band-pass 2.7 s (was 9.7), ACF 5.8 s, anomalies 5.1 s, orientation 4.8 s. Median uses OpenCV for 3/5 px and parallel SciPy bands otherwise (exact); band-pass uses a real FFT on all cores (same filter).

## 1.1 image analysis suite (2026-12-26)
- "Fully fledged" was read as: process, segment, measure materials, check the image and its calibration, and automate, for SEM work. 3D reconstruction, height maps from grey levels and deep-learning models were left out: they need data or weights SEMLab does not have, and grey levels are not heights.
- Processing never edits an image. It writes a new TIFF with the parent's name, SHA-256 and all steps in ImageDescription. Filters stay display layers.
- Demo images are synthetic and generated by a script with stored true values, so tests check accuracy and no private sample is published.
- Random forest on 21 local features instead of a neural network: trains in seconds from a few strokes on a CPU and is reproducible (fixed seed). Whole strokes are held out for the accuracy figure, since neighbouring pixels are not independent.
- Scan-line noise: median over each row of (pixel − vertical running median), compared with the same number for columns. Features and slow trends cancel.
- Drift: correlation peak, then enhanced correlation coefficient refinement (translation only).
- Calibration check applies the same corrected pixel size to chosen images that already share one pixel size; it does not extrapolate to other magnifications.
- Grain size uses G relations of ASTM E112 but is not presented as a certified test.
- On wide screens the page is now fixed to the window height and each column scrolls, so the image stays visible while settings are changed.

## 1.2 specialist modes
- W opens a mode selector rather than adding a button and shortcut for every specialist workflow. The underlying plugins keep distinct keys for batch and Python.
- No height from a single SEM intensity frame and no composition from relative map intensity. Require explicit calibration for quadrant slopes and label all chemistry as screening. Registration reports fitted residuals, not independent error bounds.
- Keep the instrument watcher local and opt-in. No cloud service, executable model download, instrument writes or hidden background installation. The optional denoiser uses the existing CPU tree library.
- Stack time and depth are explicit alternatives. The bounded diffusion solver is for small checks, not a substitute for out-of-core analysis. See VALIDATION.md for reference cases and missing validation.
