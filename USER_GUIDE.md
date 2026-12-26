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
1. Press **S**. Name your classes, pick one (keys 1–6) and paint a few short strokes on typical places. Paint two or more separate strokes per class to get an accuracy check.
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
