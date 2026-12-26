# SEMLab user guide

Task by task. Every number SEMLab shows is in physical units from the image calibration; uncertainties are 1σ.
Originals are never changed: imports are copies, and "Download original" in the file menu gives back the exact file.
Press **?** in the app for the keyboard sheet.

## 1. Import and calibration
- **Import files** (left panel): pick TIFFs, or **Import a folder** to bring in a whole directory. Fill "Into folder" to keep runs apart.
- Vendor metadata is read from the TIFF (ZEISS, Thermo Fisher/FEI, TESCAN, JEOL, Hitachi). JEOL/Hitachi sidecar `.txt` files can be imported next to the image.
- **Metadata** tab shows pixel size, field of view, kV, WD, detector. If the file has no calibration, set it there by hand or by drawing along the scale bar.
- **Stacks** (several frames in one TIFF) and **colour TIFFs** appear under Reference files. Open one, browse the frames, and choose **Make image**: mean, median, maximum, minimum, standard deviation or one frame, with drift correction. For PNG/JPEG choose **Convert to image** in the file's ⋯ menu; these have no pixel size, so set it in Metadata.
- **Check the pixel size** (V): open an image of a calibration grating, enter the certified pitch and its standard uncertainty, and measure. **Apply** sets the corrected pixel size for this image and others taken with the same settings. Later lengths then show an uncertainty budget. It is valid for one magnification, working distance and direction.
- The info/data bar at the bottom is detected and excluded from analysis.

## 2. Measuring
Pick a tool from the Tools list or by its key:

| Key | Tool | What you get |
|---|---|---|
| M | Features | Automatic detection, widths, lengths, pitch |
| D | Distance | Point-to-point distance |
| A | Angle | Three-point angle |
| L | Line profile | Straight, polyline (Enter to finish) or radial profile |
| P | Particles | Count, ECD, area, circularity, histogram |
| R | Area (ROI) | Polygon area and statistics (Enter to finish) |
| K | Thickness | Film thickness along a cross-section line |
| E | LER / LWR | Line-edge and line-width roughness (bias-corrected) |
| G | Grains | Grain segmentation and sizes |
| F | FFT | Periods and peak list |
| H | Threshold | Threshold with morphology, area fraction, histogram |
| C | Counter | Click-to-count with categories |
| Y | Texture | PSD, ACF, orientation |
| J | Drift / align | Register to a reference image |
| O | EDS maps | Overlay element maps, per-element areas |
| T | Filters | Display filters (Gaussian, median, unsharp, CLAHE, background, band-pass, notch) |
| X | Anomalies | Rule-based defect flags with ranked likely causes |
| Z | Grain size | Mean intercept, grain count, G number, diameter histogram |
| B | Fibres | Diameter of fibres or nanowires in any direction |
| S | Segment | Label every pixel from painted examples |
| Q | Image quality | Noise, saturation, blur, astigmatism, charging, sampling |
| V | Calibrate | Pixel size against a known grating pitch |
| I | Process | Make a new, processed image (see 2b) |

Results appear in **Measurements**; Ctrl/⌘ Z undoes; Esc clears the current drawing.

Scroll to zoom at the pointer. The line under the image shows the pixel position and its display grey level (0–255; for 16-bit images this is not the raw value).

### 2b. Process an image
Press **I** or **Process** above the image. Add steps, set them, change their order; the preview follows. **Save as new image** keeps the original and records its name, checksum and every step in the new file. **Apply to several images** runs the same steps on each. Crop uses the last area you drew with **R**.
Steps under "Sharpen and contrast" and most background steps change grey values or edges, so prefer the original for widths. Filters (T), in contrast, are only display layers.

### 2c. Segment by painting
1. Press **S**. Name your classes, pick one (keys 1–8) and paint a few short strokes on typical places. Paint two or more separate strokes per class to get an accuracy check. Enable the strict 3 × 3 majority filter to remove isolated labels. Show votes displays the selected class's raw vote fraction instead of class colours, not calibrated probabilities. Save a class to measure its binary mask.
2. **Segment image**. Where it is wrong, add strokes there and segment again. **Erase** removes a stroke you click.
3. Save a class as a mask, then run **Particles** on it for sizes and counts.
4. On another image of the same series the same strokes can be reused, also in Batch. The held-out accuracy describes the painted places only.

### 2d. Grain size and fibres
Grain size draws the boundaries it found in green: check them first, then adjust boundary strength or smoothing. Aim for at least 50 grains per image and several images. Fibres draws the centre lines in red; fibres lying side by side count as one.

## 3. Profiles and fits
1. Press **L** and drag across the structure. Set the band width to average across several pixel rows.
2. In the **Profiles** tab choose a fit: Gaussian peak (FWHM), Edge (10–90 %), Line width (two edges), Linear, or **Steps**.
3. **Steps** fits every line and gap along the profile at once. Set polarity (bright or dark lines). The table lists each line and gap width with its error, plus mean line width, mean gap, pitch and edge width. Export it with the table's CSV button.
4. Drag on the plot to limit the fit range. Overlay several profiles, add a reference, or normalise them for comparison.
A fit marked "poor" has a low R² or errors larger than the value; widen the range or average more rows.

## 4. Design comparison (DXF)
1. Import the `.dxf` and open the **Design** tab. Pick the layer/cell.
2. **Auto align** searches rotations and mirrors, then refines. Tick "Refine scale from matched features" if the magnification may be off by a few percent.
3. Nudge by hand with the arrow keys and **[ ]** (0.1° rotation); Enter updates the deviation map.
4. The table gives per-shape deviations (width bias, missing shapes, merged areas). Run **Anomalies** (X) for flags and ranked causes such as proximity effect or under-exposure.

## 5. Batch
Open **Batch**, record steps on one image (tool plus settings), pick the images and run. The result is one CSV row per image and measurement.

**Save recipe** writes the ticked steps (and, if ticked, the processing chain) to a JSON file. **Load recipe** brings them back in any project. The same file runs without the browser:

    cd backend
    python cli.py recipe.json path/to/images -o results.csv

## 6. Files
- Search (**/**), sort, and folders in the explorer; **,** and **.** step through images.
- Each image's **⋯** menu: rename, move to a folder, tags, note, star, download original, Move to Trash.
- Ctrl/⌘-click selects several images for bulk move, tag or delete.
- **Trash** restores files; emptying it is permanent and asks twice.
- Rename the project in the header; it names exports.

## 7. Reports and exports
**Export** gives:
- **CSV**: every result, with optional curve points.
- **PDF**: image with measurement paths, metadata, results, plots, fit tables and method text.
- **Image with scale bar**: a copy with the bar burned in.
- **Project (.semlab)**: images, results and organisation in one file. Send it to a colleague; they import it into their SEMLab.

## 8. Sharing
See [SHARING.md](SHARING.md): the Windows no-install zip, start scripts, a lab server with accounts (`SEMLAB_USERS`), `.semlab` project files, and hosting behind a reverse proxy for HTTPS.

## 9. Checking your copy
Open `/changes.html` in the running app: every change since 0.4 with a live check against your server.

## 10. SEM Workbench (W)
Open a calibrated image, press **W** or choose Workbench in the inspector, then choose Analysis mode. Scroll the inspector if necessary. Run analysis adds a result and, where appropriate, an overlay. Click the measurement to reopen its details. Download the full table as CSV; the dialog previews up to 50 rows. Coordinates are in pixels from the top left, X right and Y down. Changing display units does not change exported table units.

### Lithography, particles and materials
- **Contacts & holes:** open demo_particles.tif, select bright foreground, minimum area 20 px² and exclude border objects. Expect 160 detections. For regular arrays only, enter the first expected centre and X/Y pitches in pixels. Green contours indicate detections; red crosses mean unmatched sites, not proven defects. LCDU is three times the sample SD of area-equivalent diameters, including off-grid detections. Check merged objects before interpretation.
- **LER / LWR (E):** draw down a line. A contiguous run of 64 or more samples adds left, right, width and centre-placement spectra to the CSV, plus a width comparison plot. Check that the profile span excludes neighbours. Floor subtraction can remove true high-frequency signal. Only interpretable fits away from the numerical bounds are shown; they are not guaranteed unbiased.
- **Powder distributions:** on demo_particles.tif, leave defaults for the number and sphere-volume D10/D50/D90, histogram and fitted distributions. Include only independent calibrated fields from one population. The first field supplies the overlay. The per-object diameter column uses nm when calibrated, px otherwise. Span = (D90 − D10)/D50. A small KS distance means a closer empirical fit, not proof of the model. Solidity below 0.9 flags irregular silhouettes.
- **Phase fraction & porosity:** start on demo_particles.tif with grey range 0–100 for dark background. Check the overlay and compare area with the regular point grid. Narrow the grey interval to reject an oxide band only if verified from sample evidence. Removing edge objects subtracts them from the numerator only. Pool independent, comparable fields for an approximate 95% t interval. Display grey ranges must represent the same phase in each field. A pore-like shadow is not proof of a pore.
- **Grain size and Fibres:** grain density and largest complete diameter supplement the intercept result. Junctions are connected clusters of skeleton branch points; alignment is the magnitude of the mean doubled-angle vector. Mean axis is suppressed near isotropy. These are not counts of individual crossing fibres.

### Chemistry and correlative work
- **EDS spectrum:** choose plain numeric energy in keV and counts (two columns, no header), or EMSA/MAS Y or XY text with eV/keV units. Use an independently identified line. The central interval is ± one half-width, and each adjacent sideband extends out to three half-widths. Inspect the plot and candidate maxima. Counts are not composition. The file text is embedded in the recipe: do not replay a spectrum as though it belonged to different images.
- **EDS phase patterns:** select 2–8 aligned, nonnegative maps sharing the SEM grid. Choose at most the number of independent signals. Inspect variance, component weights and the colour key. The darkest zero-signal pixels are unassigned. NMF weights are relative, not mineral or stoichiometric labels.
- **Particle chemistry:** select registered maps in order (A, B, …). Example: `A-rich: A/B > 2, A > 10` followed on a new line by `Large: size >= 100`. The first matching line wins. Ratios use mean native channel intensities, not independently normalized maps. Only compare signals after checking exposure, sensitivity and backgrounds. Export object centres for review, not automated stage movement.
- **Correlative overlay:** choose a second grayscale plane. Leave landmarks empty for feature matching, or supply rows of `reference_x reference_y SEM_x SEM_y` in pixels. Use at least three non-collinear pairs for affine, four in general position for projective. Spread points around the field and reserve extra independent check points. Inspect rejected matches, RMS and layer opacity. The matrix in the measurement record maps reference into SEM pixels.

### Experiments and topography
- **Displacement & strain:** open the undeformed field, then choose a second image at the same scale. Adjust odd subset width and step. Export displacement in pixels or dimensionless tensor strain. Red is positive; blue negative. Low coverage, weak texture, rotation, scan distortion and beam drift can invalidate the result. Use a rigid-body control first.
- **Four-quadrant BSE:** select right as the active image, then left, bottom, top. Supply the independently measured gain relating normalized detector difference to slope. Use linear, dark-corrected, co-registered channels, not four copies of an SEM image. The displayed height is relative to the mean, tilt removed. Check against a height standard before use.
- **Stitch two tiles:** select left then right, or top then bottom. Give an overlap estimate from 10–75%. Each tile must have identical dimensions, calibration and contrast settings. The shared band is blended; non-shared rows are cropped. Check seams on distinctive geometry. Repeating gratings can match the wrong period.
- **Stack dialog:** open demo_stack.tif, expand Volume & time-series measurements and choose time. Enable alignment and inspect adjacent correlations. The lowest value identifies a pair to inspect, not a damage threshold. The measurement uses all frames, while Make image uses the selected inclusive frame range.
- **Serial sections:** choose Z only for actual equally spaced sections. Dark voxels are at or below the native threshold. The XZ/YZ views are stretched for inspection. Through-Z connectivity means six-neighbour components touching the first and last section. Optional Z/XY spacing ratio enables the small-volume steady diffusion solver. It uses insulating side walls, fixed end concentrations and unit diffusivity in the dark phase. Tortuosity factor = total dark fraction / relative diffusivity. No spanning path gives no finite factor. Alignment can distort physical geometry; use pre-aligned data where possible.

## 11. Measurement records and automation
- **Metadata:** newly imported single planes get a session quality card. Use Q to add a retained check to the report. Length uncertainty defaults add optional independent standard uncertainties to future primary nm/µm results in the session. A stored calibration overrides the default calibration percentage. Do not count the same edge scatter twice. Both 1σ and k=2 are shown; neither covers unknown systematic error.
- **Process:** Self-supervised blind spot predicts each pixel from neighbours with an ensemble of trees; it is not a pretrained neural network. Inspect the residual for missing structures, then disable residual output to save the prediction. Keep originals for quantitative work.
- **Export:** the research ZIP contains all workspace originals, project layers, calibration, a JSON-LD inventory, results CSV, PDF and provenance for recorded tool calls. Review files and account names before sharing. It is not signed or independently validated for archival compliance.
- **Python:** from the backend directory run `import semlab; image=semlab.open("demo/demo_particles.tif"); print(image.run("powders")["value"])`. References are sibling filenames. The local interface uses embedded calibration, not browser overrides. See /docs on the running server for HTTP routes, including POST /api/v1/tool/{name}.
- **Watcher:** from backend run `python watch.py recipe.json incoming/ results/ --interval 10`. It processes existing and new single-plane TIFFs once size and modification time are unchanged across two scans, keeping a CSV per input version and recipe. Publish by atomic rename after acquisition; a paused write can look stable. Review errors in the CSV. Stop with Ctrl+C. No instrument control is involved.
