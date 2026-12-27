# Main flows

## Open workspace
- Start: app URL. Expect: heading "Group_2_10_120_1.tif"; Metadata tab shows "Pixel size (nm/px): 73.31".

## One-click features
- Steps: Features tool (default), click a bright bar on the image.
- Expect: yellow boxes on every feature; Features tab lists them; inspector card "Feature N" with length ± and width ±.
- Steps: click a second feature. Expect: card with centre distance and edge-to-edge gap; "Add to results" adds a Measurements row.

## Manual tools
- Steps: Distance, click two points. Expect: "Annotation" row. Undo, Redo, "Toggle Distance" work.
- Steps: Grains > Run grains. Expect: "Analysis result" dialog; the method text mentions the excluded info bar and the pink overlay stops above the bar.

## Image comparison
- Steps: Results > Image comparison. Expect: group "1.52 K X · 73.31 nm/px · 2 images", per-image row with matched count and shift, difference statistics, track rows; T labels on the image; CSV link downloads.

## Design comparison
- Steps: click Group_2_EBL-1.dxf, Auto align. Expect: cyan outline and coloured edge map; Design comparison tab with "RMS edge placement error" and shape rows (design → SEM, Δ, ±).
- Steps: Move overlay right, then Update deviation map. Expect: footer note about a stale map disappears and numbers change.

## Other
- Assistant dialog, theme switch, zoom/fit/pan, shortcuts dialog, import dialog. Clicking a reference profile overlays it in the Profiles tab.
- Export: Download PDF, Download CSV, Save whole project; re-import the .semlab file restores entries ("Import complete").

## Added in 0.4
- Features tool → Identify features: "From design (DXF)". First click aligns the drawing; every design shape (rectangle, circle, polygon) is clickable; card shows design → measured length, width, area with ±, corner radius, printed fraction, merged-with; two shapes → design vs measured centre distance. Features tab lists the design shapes.
- Merged shapes: original design outline stays; merged area drawn in magenta; "Merged areas" table at the top of the Design comparison tab; merged rows in magenta.
- Anomalies tool (X) / Analysis assistant button: process settings, scan, Anomalies tab with location, size, confidence, most probable cause; row click highlights the area and expands ranked causes with basis (cited literature / fabrication knowledge / guess), evidence and reference links; numbered markers on the canvas.
- Ambiguity warning when a close-up matches several dose sections.

## Added in 0.5: line profiles
- Steps: open Group_2_16.tif, Line profile (L), averaging width 5, fit model "Line width", click two points across a bar, then another pair. Expect: P1 and P2 drawn on the image in different colours; Profiles tab with both curves, dashed fit lines, rows with "Line width (50 % edges) ≈ 1.04 µm" and R² > 0.99.
- Change P2's fit model to Gaussian: the row updates. Drag across the plot: a fit range chip appears and "Apply fit to all" uses it. Hover: crosshair tooltip lists each curve. Normalise; tick a reference profile to overlay it. Export CSV downloads samples and fit parameters.

## Added in 1.1 (all on demo images; automated in `qa/suite.js`)
- Calibrate (V) on demo_grating.tif with pitch 202 ± 0.5 nm: "Calibration is off". Apply, measure again: "Calibration agrees". A new distance opens with an uncertainty budget.
- Segment (S) on demo_particles.tif: strokes on particles and background, Segment image, about 23–26 % particle area; save the class as a mask.
- Process (I): Non-local means and Bin pixels, move Bin first, save: a 5 nm/px image. The original is unchanged.
- demo_stack.tif: slide through 8 frames, Make image with drift correction.
- Batch: save the recipe, load it, run it with processing on one image: 0 errors.
