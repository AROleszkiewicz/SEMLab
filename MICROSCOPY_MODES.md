# TEMLab and AFMLab: proposed modes

These are design proposals, not activated instruments. Keep one application with SEM, TEM and AFM workspaces. Reuse the explorer, non-destructive layers, masks, registered views, profiles, uncertainty, batch recipes and exports. Switch the measurement model, not merely the toolbar.

## What should change when opening a file?

The import dialog should show signal type, axis names and units before choosing a mode. A TEM diffraction frame needs a reciprocal-space calibration, not the nm/px of a real-space image. AFM topography needs a numerical height channel and independent X, Y and Z scales. A screenshot may still support calibrated lateral distances, but must not enable height, force or strain simply because it looks like the right image.

Store each plane as a named channel with its own calibration, unit, validity mask and transform to a common coordinate system. Record forward/reverse scan, detector, signal convention, acquisition time, processing and calibration reference. RGB previews never replace numerical data. Show a clear reason when a mode is disabled.

## TEMLab

| Proposed mode | Main controls and output | Validation before release |
|---|---|---|
| **HRTEM lattice** | Drag a real-space ROI. Show its windowed FFT beside it. Pick paired spots for d-spacing, interplanar angle, reciprocal-vector components and uncertainty. Move the ROI and compare locations. Save inverse-filtered fringes separately. | Synthetic rotated lattice at two spacings, then a reference crystal. Require FFT-bin and pixel-scale uncertainty. Check that the inverse mask cannot change the measurement source. |
| **SAED and nanodiffraction** | Mark direct beam or fit centre from opposite spots. Mask the beam stop, correct ellipticity against a standard, integrate rings or fit spot positions. Report reciprocal radii, d-spacing, azimuth and possible phase matches with residuals. | Known ring radii, obscured centre, off-axis pattern and distorted calibration standard. Never identify a phase from one line. |
| **Bright-field, dark-field and HAADF-STEM** | Link channels; reuse inclusion masks. Measure projected particle and precipitate sizes, nearest-neighbour spacings and interface widths with per-ROI background subtraction. Keep contrast polarity explicit. | Phantoms with overlaps, gradients, empty fields and reversed contrast. No composition inference from brightness alone. |
| **Strain and defects** | Select two non-collinear reciprocal vectors and a relaxed reference region. Preview geometric phase, displacement, strain and rotation. Sweep Fourier-mask width and report sensitivity. | Unstrained standard and synthetic displacement with known strain. Reject nearly parallel vectors; mask low-amplitude phase and discontinuities. |
| **Movies and in situ** | Register frames, show tracks and split/merge candidates, compare individual trajectories with ensemble growth, spacing and velocity. Track dose only with beam-current, area and timing metadata. | Simulated drift plus independent motion, overlaps and disappearances. Retain user corrections and unregistered coordinates. |
| **STEM spectroscopy and 4D-STEM** | Linked spectrum and image cursors, EELS zero-loss alignment and background windows, EDS spectra, virtual bright/dark-field apertures and centre-of-mass maps. Load only requested navigation regions. | Test energy offsets, detector centre, saturation and missing dimensions. Require appropriate response factors for quantitative chemistry. |
| **Tilt series** | Fiducial alignment, tilt-axis refinement, sinograms, reconstruction previews, linked slices and segmented volumes. | Known phantom, limited-angle comparison, missing-wedge warning and reprojection residuals. Never infer tomography from an unordered TIFF stack. |

The proposed interaction combines [ImageJ Fourier transforms and inverse masks](https://imagej.net/ij/docs/menus/process), [ImageJ ROI Manager, profiles and particle analysis](https://imagej.net/ij/docs/menus/analyze), [Gwyddion lattice measurements, radial profiles and correlation tools](https://gwyddion.net/features.php) and [Fiji TrackMate's inspectable tracking workflow](https://imagej.net/plugins/trackmate/tutorials/getting-started). The diffraction calibration, phase-indexing safeguards and acceptance criteria above are design choices for TEMLab.

### First TEM experiment

Open a real-space lattice image plus a diffraction pattern from the same specimen. Calibrate them independently. Pick two reciprocal peaks, compare their spacings with the diffraction rings, then export a paired figure with raw crops, reciprocal axes, selected peak coordinates, residuals and calibration history. This gives a useful first release without requiring a full crystallography database.

## AFMLab

| Proposed mode | Main controls and output | Validation before release |
|---|---|---|
| **Surface preparation** | Preserve raw heights. Exclude features with a mask, subtract a plane or polynomial, level rows, correct scars and show the removed background beside the corrected height. Compare trace and retrace. | Tilted plane with known step, row offsets, missing lines and large islands. Preserve step height; show residual slope and affected pixels. |
| **Roughness and texture** | Separate profile Ra/Rq from areal Sa/Sq/Sz. Compute height histogram, skewness, kurtosis, bearing curve, directional PSD, autocorrelation length and anisotropy. Save cutoffs, scan size, sampling and masks. | A sinusoid of amplitude A must give Sq = A/√2 and Sa = 2A/π over complete periods. Warn when levelling removes wavelengths of interest. |
| **Film steps and terraces** | Paint substrate and film ROIs, fit separate plateaus against a shared tilt, measure step height, terrace width and roughness of each region. Show profiles across the boundary and between-line scatter. | Certified step standard and synthetic sloped staircase. Exclude the edge transition from plateau fits; test a reversed scan and multiple ROIs. |
| **Grains, pits and nanostructures** | Segment by height, slope or watershed; edit masks. Report footprint, peak height, volume relative to local base, pit depth and direction. Optional simulated tip broadening and trusted-pixel mask. | Spheres, steps and pits with known geometry. Preserve both raw and corrected sizes and warn about inaccessible valleys. |
| **Multichannel mapping** | Link height, phase, amplitude, friction, current, surface potential and magnetic contrast. Apply a common ROI manager, compare trace/retrace, measure cross-talk and export scatter plots by phase. | Known channel translations and independent controls. Keep electric, mechanical and height units distinct. |
| **Force curves and quantitative mapping** | Inspect approach/retract branches, baseline, contact point, force, indentation, adhesion, dissipation and model fits. Show residuals, fit range and failed pixels on every map. | Calibrated spring constant, deflection sensitivity, tip radius and model assumptions required. Validate on simulated curves and a reference material before reporting modulus. |
| **SEM–AFM correlation** | Fit common landmarks; transfer SEM contours into the AFM grid. Plot top width, step height and roughness versus dose or sample ID. | Hold out landmarks. Report lateral registration error separately from Z uncertainty; reject cross-feature matches when uncertainty exceeds spacing. |

Use [Gwyddion's data-processing tools](https://gwyddion.net/features.php) as the starting point for levelling, step evaluation and profiles. The [Gwyddion statistical analysis guide](https://gwyddion.net/documentation/user-guide-en/statistical-analysis.html) motivates showing levelling bias and distinguishing areal roughness measures. Its [force-distance map workflow](https://gwyddion.net/documentation/user-guide-en/curve-maps-fd.html) motivates storing branch selection, sensitivity, baselines and fit windows. Borrow reusable masks and repeated measurements from [ImageJ's Analyze menu](https://imagej.net/ij/docs/menus/analyze).

### First AFM experiment

For a patterned film, mask the resist islands before fitting substrate tilt. Compare substrate and island plateaus on multiple scan lines. Transfer SEM feature IDs by landmarks and export one row per structure with dose, SEM linewidth, AFM step height, top-surface Sq and independent error terms. This should precede force mapping because it needs fewer calibration inputs and directly connects to lithography.

## Delivery order

1. Shared channel store, calibration editor, reusable ROIs and numerical round-trip tests. Evaluate readers against real DM3/DM4, EMD, MRC, GWY, Bruker and Asylum example files before advertising format support.
2. AFM preparation, steps and roughness; TEM lattice and diffraction. Ship a worked dataset and independent reference for each.
3. Cross-modal comparison, multichannel AFM, STEM particles and movies. Add per-region uncertainty and leave-one-out registration checks.
4. Force spectroscopy, geometric phase analysis, EELS, 4D-STEM and tomography as optional specialist modules with separate validation reports and memory budgets.
