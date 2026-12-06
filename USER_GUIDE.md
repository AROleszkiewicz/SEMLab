# SEMLab user guide

Task by task. Every number SEMLab shows is in physical units from the image calibration; uncertainties are 1σ.
Originals are never changed: imports are copies, and "Download original" in the file menu gives back the exact file.
Press **?** in the app for the keyboard sheet.

## 1. Import and calibration
- **Import files** (left panel): pick TIFFs, or **Import a folder** to bring in a whole directory. Fill "Into folder" to keep runs apart.
- Vendor metadata is read from the TIFF (ZEISS, Thermo Fisher/FEI, TESCAN, JEOL, Hitachi). JEOL/Hitachi sidecar `.txt` files can be imported next to the image.
- **Metadata** tab shows pixel size, field of view, kV, WD, detector. If the file has no calibration, set it there by hand or by drawing along the scale bar.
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

Results appear in **Measurements**; Ctrl/⌘ Z undoes; Esc clears the current drawing.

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
