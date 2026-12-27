# Nanoveris Studio validation and limits

Nanoveris Studio is a research preview. This page states what has been measured, on which data, and what has not. Read it before reporting a number.

## Public micrographs: particle detection

Two public, hand-annotated sets were held out. Neither was used to choose a threshold or train a model. Settings were tuned only on the EMPS development split and on simulated fields. Repeat with `python tools/validate_public.py --data <folder> --out validation/public.json` (the tool downloads the data to the folder you choose; nothing is bundled).

| Set | What it is | Licence |
|---|---|---|
| Gold TEM | 24 experimental bright-field TEM fields of gold nanoparticles with manual instance outlines, 1,109 objects. [PSDI record](https://data-collections.psdi.ac.uk/records/sgvf0-j3g53) by Stewart and Da Silva De Sa; images credited to the Cronin group ([Nature Communications 2020](https://doi.org/10.1038/s41467-020-16501-4)). | CC BY 4.0 |
| EMPS test | 99 panels from published electron micrographs of many materials, magnifications and microscopes, 2,534 objects. [EMPS](https://github.com/by256/emps), Yildirim and Cole, [J. Chem. Inf. Model. 2021](https://doi.org/10.1021/acs.jcim.0c01455). | MIT |

An object counts as found when its outline overlaps one annotated object with intersection over union above 0.5. Mask IoU compares all foreground pixels. ECD bias is the median signed error of the equivalent-circle diameter of matched objects. Field D50 error is the median absolute error of the per-field median diameter, which is what a synthesis table reports.

| Set | Detector | F1 | Recall | Precision | Mask IoU | Matched ECD bias | Field D50 error |
|---|---|---:|---:|---:|---:|---:|---:|
| Gold TEM | Threshold, 2.0 beta | 0.435 | 0.369 | 0.530 | 0.908 | -1.4% | 15.6% |
| | Forest v1, 2.0 beta (trained on simulations) | 0.192 | 0.289 | 0.143 | 0.899 | -0.1% | 96.5% |
| | Threshold, flattened background | 0.486 | 0.365 | 0.727 | 0.906 | -1.5% | 4.0% |
| | **Threshold, flattened background, split (default)** | **0.722** | 0.658 | 0.799 | 0.909 | -1.3% | 4.4% |
| | Forest v2 (trained on EMPS training split) | 0.765 | 0.713 | 0.824 | 0.836 | +5.3% | 7.8% |
| | Forest v2, split | 0.808 | 0.856 | 0.766 | 0.834 | +5.2% | 5.8% |
| EMPS test | Threshold, 2.0 beta | 0.438 | 0.442 | 0.434 | 0.618 | -9.2% | 48.2% |
| | Forest v1, 2.0 beta | 0.333 | 0.455 | 0.263 | 0.570 | -6.9% | 66.7% |
| | Threshold, flattened background | 0.475 | 0.391 | 0.606 | 0.617 | -10.1% | 21.2% |
| | **Threshold, flattened background, split (default)** | **0.524** | 0.512 | 0.536 | 0.617 | -8.5% | 13.6% |
| | Forest v2 | 0.402 | 0.514 | 0.331 | 0.680 | +0.0% | 20.7% |
| | Forest v2, split | 0.333 | 0.567 | 0.236 | 0.688 | +0.4% | 20.2% |

How to read this:

- The detectors shipped in the 2.0 beta were not good enough on real images. The simulation-trained forest matched every particle on simulated fields and failed on experimental ones (F1 0.19, field D50 wrong by 97%). That gap is the reason this benchmark exists.
- The new default finds about two thirds of gold nanoparticles as individual objects with 80% precision, and its per-field median diameter is within about 4% of the manual annotation. On mixed literature panels it finds about half. **Outlines must be reviewed before a distribution is reported.** The review desk exists for that.
- Forest v2 is the better choice on clean bright-field TEM of dark particles on a light support (F1 0.81) but over-detects on mixed panels and oversizes by about 5%. It is offered as an option, not the default.
- The default was chosen after seeing these held-out numbers. They are therefore an optimistic estimate for a new data source. A lab should repeat the measurement on its own annotated fields.
- Known failure: on one EMPS panel (test index 94, 87 annotated objects) the default and Forest v2 match no object where the 2.0 threshold matched 41. A whole field can fail, so look at the outlines of every field. Dense aggregates, strong diffraction contrast, overlapping platelets and textured support films should be expected to be hard.
- None of these images come from the instruments of the groups this build targets. No accuracy has been measured on halide-perovskite nanocrystals, which are beam sensitive and low in contrast compared with gold.

Aggregate results are stored in [validation/public.json](validation/public.json). The simulated benchmark (`tools/benchmark_colloids.py`: 347 of 347 objects, mask IoU 0.982 to 0.989) is kept as a regression check only.

### The same fields in ImageJ

The classical ImageJ route (threshold, fill holes, watershed, Analyze Particles) was run on the same 24 gold fields and 99 EMPS panels with [ImageJ 1.54p](https://imagej.net/ij/) from a macro, and scored by the same code. Both programs received identical 8-bit pixels and the same statement per field of whether the particles are darker or brighter than their surroundings, both kept particles at the image edge, and both dropped objects under 40 pixels. The three ImageJ recipes were written down before any ImageJ result was seen and were not tuned per image: A is Otsu threshold, Fill Holes, Watershed; B adds Subtract Background with a rolling ball as large as the largest particle (350 px for gold, 275 px for EMPS); C adds a Gaussian blur of 2 px before B.

| Set | Program and recipe | F1 | Precision | Recall | Objects reported (annotated) | Field D50 error | Seconds per field |
|---|---|---:|---:|---:|---:|---:|---:|
| Gold TEM | **Nanoveris default** | **0.722** | 0.799 | 0.658 | 914 (1,109) | 4.4% | 3.8 |
| | Nanoveris Forest v2, split | 0.808 | 0.766 | 0.856 | 1,239 | 5.8% | 4.4 |
| | ImageJ A | 0.472 | 0.344 | 0.751 | 2,418 | 37.8% | 1.1 |
| | ImageJ B | 0.423 | 0.298 | 0.726 | 2,699 | 40.2% | 2.0 |
| | ImageJ C | 0.487 | 0.364 | 0.739 | 2,252 | 35.5% | 2.3 |
| EMPS test | **Nanoveris default** | **0.524** | 0.536 | 0.512 | 2,419 (2,534) | 13.6% | 0.24 |
| | ImageJ A | 0.370 | 0.265 | 0.612 | 5,845 | 68.0% | 0.05 |
| | ImageJ B | 0.397 | 0.292 | 0.621 | 5,390 | 69.2% | 0.08 |
| | ImageJ C | 0.458 | 0.363 | 0.621 | 4,328 | 44.0% | 0.08 |

How to read this, including what speaks for ImageJ:

- **ImageJ finds more of the annotated particles** (recall 0.73 to 0.75 against 0.66 on gold, 0.61 to 0.62 against 0.51 on EMPS) **and reports about twice as many objects as there are**, so its precision is 0.30 to 0.36 and the per-field median diameter, the number a synthesis table reports, is off by 35 to 69 % where the Nanoveris default is off by 4.4 and 13.6 %.
- **Part of that difference is a size filter that an ImageJ user sets by eye.** Nanoveris drops objects below a fifth of the typical diameter and removes scale bars; the ImageJ recipes got only the 40 px floor. In a separate run the output of the same three ImageJ recipes was filtered afterwards and scored again ([validation/imagej_size_filter.json](validation/imagej_size_filter.json)); the filters were chosen with hindsight on the scored fields, so this is a diagnostic and not part of the comparison above. With the Nanoveris clean-up rule the recipes reach F1 0.55 to 0.56 on gold (D50 error 5.5 % for recipe A, 13.8 and 14.9 % for B and C) and 0.47 to 0.51 on EMPS (D50 error 19 to 31 %). With a fixed floor of 500 px they reach 0.52 on EMPS, the same as the Nanoveris default, with a D50 error of 16 to 17 % against 13.6 % and a recall of 0.45 to 0.46 against 0.51; on gold that floor gives 0.53 to 0.55. On gold no filter tried takes ImageJ above 0.56 against 0.72. The surplus objects come with the binary watershed, which is also what gives ImageJ its recall: after the clean-up, recipe A reports 1,900 objects for 1,109 annotated (precision 0.44, recall 0.75), and without the watershed 548 (precision 0.73, recall 0.36, D50 error 4.7 %). So recipe A without the watershed and with that clean-up sizes the median as well as the Nanoveris default (4.4 %) while it finds a third of the particles. That is consistent with the watershed cutting single particles into pieces, but the pieces per particle were not counted, and the watershed was switched off for recipe A only.
- **The best of 20 fixed ImageJ recipes, picked with hindsight**, reaches 0.527 on gold and 0.481 on EMPS (Otsu with a 2 px blur and no background subtraction). The default rolling-ball radius of 50 px gives 0.004 on gold, because the ball is smaller than the particles.
- **Left to choose the polarity itself** (the minority side of an Otsu cut), ImageJ took the wrong side on 7 of 24 gold fields and 24 of 99 panels (F1 0.31 to 0.36 and 0.28 to 0.35). Nanoveris was given the polarity in this comparison as well; its own automatic choice is not part of these rows.
- **ImageJ computes faster**: 1.1 to 2.3 s against 3.8 s per gold field and 0.05 to 0.08 s against 0.24 s per panel, measured once on a busy two-core machine (the Nanoveris default takes 2.3 s per gold field on the same machine when idle). Any time saved with Nanoveris is in the handling, not in the computing: by hand, recipe B is eight menu commands per field, five of them with a dialog; a recorded macro removes that repetition in ImageJ too. Nobody was timed, so no claim about working time is made.
- **Not tested**: trained plugins (Trainable Weka Segmentation, StarDist, Cellpose), Fiji-only commands such as Auto Local Threshold, and a user who tunes the threshold per image, draws regions or crops the scale bar. Each of these can be expected to do better than a fixed recipe.

Repeat with `python tools/benchmark_imagej.py --data <folder> --imagej ij.jar --java <path to java> --out validation/imagej.json --sensitivity` (about 15 minutes without the 20-recipe sweep, 45 with it; the tool starts ImageJ on a virtual display because ImageJ 1.54p fails in headless mode). The size-filter diagnostic is a run of its own: the same command with `--size-filter` in place of `--sensitivity` and `--out validation/imagej_size_filter.json` (about 20 minutes). The macro is `tools/imagej_particles.ijm`; every row, every recipe of the sweep, versions and checksums are in [validation/imagej.json](validation/imagej.json).

## Native file readers

Every built-in reader is compared with an independent open-source reader on public sample files. A file counts as identical only when the pixels, the pixel size and the units of every image or channel agree. A refusal is a file the reader declines with a stated reason (a spectrum, a stack, a force curve, a file without pixels). "No reference" means the file is read here, but the reference reader fails on it, so nothing confirms the result.

| Format | Compared with | Sample files | Identical | Refused | Different | No reference |
|---|---|---|---|---|---|---|
| Gatan `.dm3`, `.dm4` | [ncempy](https://github.com/ercius/openNCEM) | 12 | 10 | 2 | 0 | 0 |
| FEI/TIA `.ser` | ncempy | 32 | 19 | 13 | 0 | 0 |
| `.mrc` (MRC2014) | ncempy | 11 | 6 | 5 | 0 | 0 |
| `.emd` (Thermo Fisher Velox, Berkeley) | ncempy | 37 | 21 | 11 | 0 | 5 |
| Bruker Nanoscope `.spm`, `.000` to `.999` | [pySPM](https://github.com/scholi/pySPM), relative tolerance 1e-9 | 11 | 6 | 5 | 0 | 0 |
| Asylum Research (Igor) `.ibw` | [igor2](https://github.com/AFM-analysis/igor2), relative tolerance 1e-6 | 9 | 4 | 5 | 0 | 0 |
| Nanonis `.sxm` | [nanonispy2](https://github.com/ceds92/nanonispy2) and pySPM, relative tolerance 1e-12 | 21 | 21 | 0 | 0 | 0 |
| ISO 28600 text `.spm` | none available; a plain parse of the text | 15 | 0 | 0 | 0 | 15 |
| Gwyddion `.gwy` | [gwyfile](https://github.com/tuxu/gwyfile) | 1 (in the test suite) | 1 | 0 | 0 | 0 |
| All public sample files (without the `.gwy` test file) | | 148 | 87 | 41 | 0 | 20 |

Repeat the comparisons with `tools/validate_readers.py` (DigitalMicrograph), `tools/validate_readers_tem.py` (SER, MRC, EMD) and `tools/validate_readers_spm.py` (Nanoscope, Igor, Nanonis, ISO 28600). The tools download the sample files from the [RosettaSciIO](https://github.com/hyperspy/rosettasciio), openNCEM, [TopoStats](https://github.com/AFM-SPM/TopoStats), [SciFiDatasets](https://github.com/pycroscopy/SciFiDatasets), pySPM and igor2 repositories and, for Nanonis, from the Zenodo records listed in the tool; the files are not part of this repository. The ISO 28600 files are those of the published terrace and flake scans below, passed to the tool with `--also <folder>`.

What these counts do not show:

- Most sample files are small test images. None comes from the instruments of the laboratories this software is aimed at, and no reader was compared with the vendor program (DigitalMicrograph, Velox, TIA, NanoScope Analysis, the Asylum software, Nanonis) or with Gwyddion.
- A `.ser` file stores no unit. The step is taken as metres for an image and as 1/m for a diffraction pattern from its magnitude, and the record says so.
- An Igor wave stores the step between samples, ScanSize / (N - 1). Programs that divide the scan size by N report a pixel 0.2 % smaller at 512 points.
- The Nanoscope Z offset is not applied: heights are relative, which is what step, roughness and terrace measurements use. The Z scale follows the published Nanoscope file-format guide.
- Frames above 4096 × 4096 pixels are block-averaged on import (see the manual); no public sample file is that large, so this path is covered only by generated tests (`backend/tests/test_frames.py`).
- Five `.emd` files are read without an independent check: the reference reader fails on three Velox files and finds no data set in two Berkeley files.
- No independent Python reader of the ISO 28600 text format was found, so its 15 files are checked only against a plain parse of the same text: that shows the reader does what the text says, not that the text is read as Gwyddion or the instrument program read it. Files with the least significant byte first and files with several channels were only generated, not found in public data.
- A Nanonis `.sxm` file is shown as Gwyddion shows it (lines reversed for an upward scan, samples reversed for the backward trace); this orientation was not compared with the Nanonis program. One file yields one image per channel and direction, up to 30 for the public files. Nanonis `.dat` spectra and `.3ds` grids are not read.
- The counts are those of 26 December 2026. The sample folders of the source repositories change, so a later run can list more or fewer files.

Not read: spectra and spectrum images, 4D-STEM data, stacks and volumes in MRC and Berkeley EMD files, complex images, DM stacks and colour images, force curves and spectroscopy volumes, Nanoscope files older than version 4.3, Nanonis `.dat` spectra and `.3ds` grids, Park, NT-MDT, Omicron MATRIX, Anfatec and WSxM files (open them in Gwyddion and save as `.gwy`). Check the pixel size of the first file from your own camera or scanner against the acquisition software.

## Group workflows

Each mode has tests on generated references with a known answer (`backend/tests/test_groups.py`):

| Mode | Reference | Check |
|---|---|---|
| Step terraces | 0.3905 nm steps on a tilted plane with noise, bow, scan-line offsets, streaks, double steps, broadened edges and a particle | Step height within 0.5 %, its stated uncertainty consistent with the scatter over seeds, terrace width and miscut; unresolvable and unsettled scans refused (tables below, generated and published scans) |
| Flake layers | Flakes of one to three layers on a tilted substrate with noise, a first-layer offset, offsets between scan lines, and a flake that covers most of the field | Flake height within 1 %, layer numbers, coverage; a bare or too rough field is refused (published scans below) |
| Domain pattern | Stripes of known period and duty cycle | Period, bright fraction, widths, wall density |
| Device geometry | Hand calculation | Squares, sheet resistance, resistivity, current density and propagated uncertainty |
| Assembly order | Square and hexagonal lattices, and a dispersed random field | ψ4 or ψ6 above 0.95 for the right lattice; the random field is reported as having no dominant order |
| Phase match | d-spacings computed from a known cell | Correct phase ranked first; ambiguous sets reported as ambiguous |
| Review desk | Two touching discs and a speck | Cut, join and reject change the table and replay identically |

Generated references show that the arithmetic is right. They do not show how a mode behaves with tip convolution, piezo creep, MFM lift-height changes or beam damage.

### Step terraces: what the measurement tolerates

Generated scans of 512 × 512 pixels at 4 nm per pixel (a field of 2048 nm) with 0.3905 nm steps every 120 nm, step edges at 17 degrees to the slow axis, on a plane tilted by 0.004 nm per nm along the fast axis and -0.002 nm per nm along the slow axis (about 8 nm and 4 nm across the field, twenty and ten times the step). Pixel noise is 0.03 nm rms unless the row says otherwise, with three noise seeds per case unless the Runs column says otherwise. The expected step entered was 0.3905 nm; the search covers 0.4 to 2.6 times that value. "Refused" means that no step height is reported and the message names the reason.

| Disturbance | Runs | Reported step |
|---|---|---|
| Pixel noise 0.01 nm rms (3 % of a step) | 3 | 0.3905 to 0.3906 nm (error +0.00 to +0.03 %) |
| Pixel noise 0.03 nm (8 %) | 3 | 0.3906 to 0.3907 nm (error +0.03 to +0.05 %) |
| Pixel noise 0.06 nm (15 %) | 3 | 0.3907 to 0.3908 nm (error +0.05 to +0.08 %) |
| Pixel noise 0.10 nm (26 %) | 3 | 0.3907 to 0.3910 nm (error +0.05 to +0.13 %) |
| Pixel noise 0.15 nm (38 %) | 8 | 0.3884 to 0.3918 nm (error -0.54 to +0.33 %) |
| Pixel noise 0.17 nm (44 %) | 8 | 0.3875 to 0.3920 nm (error -0.77 to +0.38 %) |
| Pixel noise 0.19 nm (49 %) | 8 | 7 of 8 reported: 0.3870 to 0.3919 nm (error -0.90 to +0.36 %); 1 refused |
| Pixel noise 0.21 nm (54 %) | 8 | 6 of 8 reported: 0.3871 to 0.3919 nm (error -0.87 to +0.36 %); 2 refused |
| Pixel noise 0.23 nm (59 %) | 8 | Refused |
| Pixel noise 0.25 nm (64 %) | 8 | Refused |
| Pixel noise 0.30 nm (77 %) | 3 | Refused |
| Scanner bow 0.3 nm | 3 | 0.3907 to 0.3908 nm (error +0.05 to +0.08 %) |
| Scanner bow 1.0 nm | 3 | 0.3907 to 0.3908 nm (error +0.05 to +0.08 %) |
| Scan-line offsets 0.03 nm rms | 3 | 0.3904 to 0.3906 nm (error -0.03 to +0.03 %) |
| Scan-line offsets 0.1 nm | 3 | 0.3906 to 0.3907 nm (error +0.03 to +0.05 %) |
| Scan-line offsets 0.3 nm | 3 | 0.3906 to 0.3907 nm (error +0.03 to +0.05 %) |
| Scan-line offsets 1.0 nm | 3 | 0.3906 to 0.3907 nm (error +0.03 to +0.05 %) |
| Scan-line offsets 0.3 nm with pixel noise 0.08 nm | 3 | 0.3908 to 0.3909 nm (error +0.08 to +0.10 %) |
| Scan-line offsets 0.1 nm, alignment switched off | 3 | Refused |
| No line offsets, alignment forced, pixel noise 0.08 nm | 3 | 0.3908 to 0.3909 nm (error +0.08 to +0.10 %) |
| Drift between lines, 0.02 nm per line | 3 | 0.3906 to 0.3907 nm (error +0.03 to +0.05 %) |
| Step edges broadened over 1 pixel | 3 | 0.3900 to 0.3901 nm (error -0.13 to -0.10 %) |
| Step edges broadened over 2 pixels | 3 | 0.3902 to 0.3907 nm (error -0.08 to +0.05 %) |
| Edges broadened over 2 pixels on terraces 10 pixels wide | 3 | Refused |
| Lines levelled one by one (mean and slope) | 3 | 0.3904 nm (error -0.03 %) |
| Lines levelled one by one, with line offsets 0.1 nm | 3 | 0.3904 nm (error -0.03 %) |
| Terraces 5 pixels wide (124 levels) | 3 | 0.3887 to 0.3907 nm (error -0.46 to +0.05 %) |
| Terraces 3 pixels wide | 3 | Refused |
| Three levels in the field | 3 | 0.3902 to 0.3910 nm (error -0.08 to +0.13 %) |
| Half-unit-cell steps, 0.3905 nm entered: reported with the half-step caution | 3 | 0.1954 nm (error +0.08 %) |
| 256 x 256 pixels, pixel noise 0.10 nm | 3 | 0.3905 to 0.3919 nm (error +0.00 to +0.36 %) |
| Step edges 4 degrees from the scan lines | 3 | 0.3898 to 0.3911 nm (error -0.18 to +0.15 %) |
| Third-order background, 0.5 nm | 3 | Refused |
| Step edges along the scan lines, line offsets 0.1 nm | 3 | Refused |
| Double steps (levels 0.781 nm apart), 0.3905 nm entered: read as two steps, with a caution | 3 | 0.3906 nm (error +0.03 %) |
| Streaks: 8 % of the scan lines with 0.15 nm of extra noise | 3 | 0.3904 to 0.3907 nm (error -0.03 to +0.05 %) |
| Heights stored in steps of 0.05 nm, line offsets 0.1 nm | 3 | 2 of 3 reported: 0.3907 nm (error +0.05 %); 1 refused |
| Step edges 4 degrees from the scan lines, line offsets 0.1 nm | 3 | 0.3900 to 0.3913 nm (error -0.13 to +0.20 %) |
| One step across a corner of a field with 1.0 nm of bow (two levels) | 3 | 0.3899 to 0.3909 nm (error -0.15 to +0.10 %) |
| 4096 x 4096 pixels, line offsets 0.1 nm | 1 | 0.3905 nm (error +0.00 %) |

148 runs: 110 step heights reported, 38 refused, largest error of a reported step height 0.90 %. The error is within the stated uncertainty in 104 of the 110 reported values and within twice the stated uncertainty in all 110. Repeat with `python tools/validate_terraces.py --large --out validation/terraces.json` (about ten minutes; without `--large` the 4096 × 4096 frame is left out). The tool exits with an error when a reported step height is off by more than 1 %, when a case that must be measured is refused, or when a case that must be refused is measured. Every run is stored in [validation/terraces.json](validation/terraces.json).

What generated scans do not cover: real tips, feedback overshoot at edges, creep and hysteresis, islands on terraces and mixed terminations. The next section is the check on real scans.

### Step terraces on published scans

The terrace mode was run with its default settings on 23 published AFM and STM scans from six sources, and each answer was compared with a step height estimated from the same file by separate code that does not use the terrace mode: planes fitted to hand-chosen regions on single terraces, and line profiles across single step edges. Those estimates are uncertain by about 1 % themselves (several percent for SiC A).

| Source | Content, instrument file | Licence |
|---|---|---|
| [Zenodo 10.5281/zenodo.7934968](https://doi.org/10.5281/zenodo.7934968) | SrTiO3(001) substrates and homoepitaxial films, AC-mode AFM, Asylum `.ibw` (6 scans) | CC BY 4.0 |
| [Zenodo 10.5281/zenodo.11198161](https://doi.org/10.5281/zenodo.11198161) | Graphite (HOPG), AFM, Gwyddion `.gwy` (1) | CC BY 4.0 |
| [Zenodo 10.5281/zenodo.19221452](https://doi.org/10.5281/zenodo.19221452) | Au(111) in an ionic liquid, electrochemical STM, Bruker Nanoscope (12) | CC BY 4.0 |
| [Zenodo 10.5281/zenodo.17454248](https://doi.org/10.5281/zenodo.17454248) | Reduced SrTiO3(001), STM, Nanonis `.sxm` (1) | CC BY 4.0 |
| [Zenodo 10.5281/zenodo.24751880](https://doi.org/10.5281/zenodo.24751880) | Cleaved BaTiO3(001), non-contact AFM, Nanonis `.sxm` (1) | CC BY 4.0 |
| [NIST AFM-Staircase](https://github.com/usnistgov/AFM-Staircase), commit 8be9b87 | 4H- and 6H-SiC(0001) staircases with NIST's own step heights, text matrices (2) | NIST software licence |

**The first run found faults that no generated scan had shown.** With the method as it stood, 7 of the 23 scans were reported within about 1 % of the independent estimate or inside its spread, 10 were refused for good reason, and 6 went wrong:

| Scan | First run | Cause |
|---|---|---|
| Reduced SrTiO3, STM | 0.6505 nm where the surface has 0.441 to 0.446 nm (+46 %) | Scan-line alignment was the default. Step edges at a small angle to the scan lines were partly removed with the line offsets. |
| Au(111), fig. 5a | 0.4731 nm, twice the atomic step, without a caution | Neighbouring levels two steps apart were reported as the step. |
| Au(111), fig. 3b | 0.2243 nm against 0.2293 to 0.2296 nm (-2.2 %) | A tenth of the scan lines are streaks after tip changes. |
| Au(111), fig. 3d | Refused, measurable by hand | The decision whether to align lines used a scatter estimate that came out as exactly zero on coarsely stored heights. |
| SiC A (NIST) | Refused at a period 4 % low | Terraces 30 pixels wide with rounded edges. |
| All reported scans | Standard error about ten times smaller than the disagreement with the estimate | The standard error assumed independent pixel noise and nothing else. |

One Asylum file was also read with the wrong channel names, a reader fault (see Native file readers).

**What was changed.** Lines are now measured as recorded and aligned only when their baseline wanders by more than pixel noise explains; both ways are measured and the answer is refused when they disagree. Level spacings near two expected steps are read as two steps, with a caution. Streak lines are left out. The reported uncertainty now includes how far the step height moves with the background model, between halves of the field, and between the two ways of estimating it, and no step height is reported above 10 %. Five generated cases that mimic these faults were added to the table above.

**Result with the current method.** Because the method was repaired on these scans, this is a regression check and not a blind test.

| Scan | Expected step | Independent estimate | Result |
| --- | --- | --- | --- |
| Au(111), fig. 3a | 0.2355 nm | 0.2264 to 0.2272 nm | 0.2271 nm ± 0.3 pm (inside the estimate) |
| Au(111), fig. 3b | 0.2355 nm | 0.2293 to 0.2296 nm | 0.2278 nm ± 2.0 pm (0.65 % outside the estimate) |
| Au(111), fig. 3c | 0.2355 nm | 0.2300 to 0.2316 nm | 0.2307 nm ± 2.4 pm (inside the estimate) |
| Au(111), fig. 3d | 0.2355 nm | 0.2281 to 0.2290 nm | 0.2277 nm ± 1.6 pm (0.18 % outside the estimate) |
| Au(111), fig. 5a | 0.2355 nm | 0.2369 nm | 0.2370 nm ± 1.9 pm, two steps per level, with a caution (0.04 % outside the estimate) |
| Au(111), fig. 5b | 0.2355 nm | 0.2320 to 0.2360 nm | 0.2340 nm ± 1.7 pm (inside the estimate) |
| Au(111), fig. 5c | 0.2355 nm | 0.2370 to 0.2390 nm | 0.2376 nm ± 3.7 pm (inside the estimate) |
| Au(111), fig. 5d | 0.2355 nm | 0.2360 to 0.2390 nm | 0.2375 nm ± 3.8 pm (inside the estimate) |
| Au(111), fig. 7a | 0.2355 nm | none | Refused: heights bunch most at the longest period searched |
| Au(111), fig. 7b | 0.2355 nm | none | Refused: heights bunch most at the longest period searched |
| Au(111), fig. 7c | 0.2355 nm | none | Refused: heights bunch most at the longest period searched |
| Au(111), fig. 7d | 0.2355 nm | none | Refused: heights bunch most at the longest period searched |
| Graphite (HOPG) | 0.335 nm | 0.2500 to 0.2570 nm | 0.2518 nm ± 21.2 pm, with a caution (inside the estimate) |
| Reduced SrTiO3, STM | 0.3905 nm | 0.4410 to 0.4460 nm | 0.4468 nm ± 11.1 pm, with a caution (0.18 % outside the estimate) |
| SiC A (NIST) | 0.75576 nm | 0.7380 to 0.7555 nm | 0.7586 nm ± 7.3 pm, with a caution (0.42 % outside the estimate) |
| SiC B (NIST) | 1.51151 nm | 1.5088 to 1.5230 nm | 1.5289 nm ± 18.7 pm, with a caution (0.39 % outside the estimate) |
| SrTiO3 substrate T213 | 0.3905 nm | none | Refused: terraces are not resolved |
| SrTiO3 substrate T81 | 0.3905 nm | none | Refused: heights bunch most at the longest period searched |
| SrTiO3 substrate U162 | 0.3905 nm | none | Refused: terraces are not resolved |
| SrTiO3 film T213 | 0.3905 nm | none | Refused: heights bunch most at the longest period searched |
| SrTiO3 film T81 | 0.3905 nm | none | Refused: terraces are not resolved |
| SrTiO3 film U162 | 0.3905 nm | none | Refused: heights bunch most at the longest period searched |
| Cleaved BaTiO3 | 0.4036 nm | none | Refused: terraces are not resolved |

23 scans: 12 step heights reported, 11 refused. Every reported step height lies inside the independent estimate or within the stated uncertainty of its nearer end; the largest distance is 0.65 % (Au(111), fig. 3b). Five of the 12 carry a caution. The 11 refused scans are the ones for which the independent code found no measurable step either. A scan takes 0.2 to 5 s on a two-core machine, 1 s at the median.

Repeat with `python tools/validate_terraces_public.py --data <folder> --out validation/terraces_public.json`: the scans are downloaded to your folder (about 450 MB), checked against stored SHA-256 sums and read through the application's readers. The same run measures the 13 held-back scans of the next section that the application can open. Third-party data is not stored in this repository. Results: [validation/terraces_public.json](validation/terraces_public.json).

**Limits of this check.**

- It checks the analysis, not the instruments. The Z calibration of the graphite and SrTiO3 STM scans is unknown: graphite reads 0.25 nm where the crystal has 0.335 nm, and the tool and the independent estimate agree on that number. Only the two NIST scans come with a reference step height from the data owner.
- The independent estimates were made with separate code but not with Gwyddion or by a second person.
- Trace and retrace of the same frame differed by up to 3 % in step height. The stated uncertainty describes one scan and does not include that, creep or the Z calibration.
- No scan above 640 pixels wide was in the first set. Sapphire, silicon, mica and oxide films other than SrTiO3 were not found with raw data under a usable licence.
- Step bunching, mixed terminations and islands on terraces are refused or carry a caution; they are not measured.

### Step terraces on scans held back from development

A regression check on scans that shaped the method says little about the next scan. So after the repairs above, the method was run once on 23 further published scans that had played no part in its development. For every scan a helper first wrote down either a step height with a range, estimated with the separate code described above, or the judgement that no step can be measured, and only then ran the tool. All six sources are CC BY 4.0.

| Source | Content, instrument file | Scans |
|---|---|---|
| [Zenodo 10.5281/zenodo.19468148](https://doi.org/10.5281/zenodo.19468148) | Mn on Ta(110), low-temperature STM, Nanonis `.sxm` | 3 |
| [Zenodo 10.5281/zenodo.17233127](https://doi.org/10.5281/zenodo.17233127) | Pt particles on TiO2(110), near-ambient-pressure STM, Gwyddion `.gwy` | 7 |
| [Zenodo 10.5281/zenodo.14185134](https://doi.org/10.5281/zenodo.14185134) | Ag(100) and Ag(110) during fluorination, STM, Anfatec | 5 |
| [Zenodo 10.5281/zenodo.14857585](https://doi.org/10.5281/zenodo.14857585) | Molecular wires on Au(111) on mica, STM, Omicron MATRIX | 5 |
| [Zenodo 10.5281/zenodo.23348710](https://doi.org/10.5281/zenodo.23348710) | La-doped BaSnO3 films, AFM, Asylum `.ibw` | 2 |
| [Zenodo 10.5281/zenodo.19352581](https://doi.org/10.5281/zenodo.19352581) | HMTP molecular film on graphene on SiC, AFM, ISO 28600 `.spm` | 1 |

**Result: 8 step heights reported, 15 scans refused, none far from its estimate.**

| Scan | Expected step | Estimate written beforehand | Tool | Against the estimate |
|---|---|---|---|---|
| Au(111), as deposited, frame 2_2 | 0.2355 nm | 0.231 nm (0.224 to 0.238) | 0.2299 nm ± 3.9 pm | -0.5 %, inside the stated uncertainty |
| Ag(100), frame 30 | 0.2043 nm | 0.234 nm (0.228 to 0.238) | 0.2315 nm ± 8.8 pm, with cautions | -1.1 %, inside the stated uncertainty |
| Ag(100), frame 35 | 0.2043 nm | 0.235 nm (0.228 to 0.239) | 0.2352 nm ± 5.5 pm, with a caution | +0.1 %, inside the stated uncertainty |
| TiO2(110), 5 October 2023 | 0.3248 nm | 0.302 nm (0.285 to 0.320) | 0.2940 nm ± 10.1 pm, with a caution | -2.6 %, inside the stated uncertainty |
| Au(111), as deposited, frame 4_12 | 0.2355 nm | 0.235 nm (0.229 to 0.240) | 0.2247 nm ± 20.1 pm, with a caution | -4.4 %, inside the stated uncertainty, below the range of the estimate |
| TiO2(110), 18 August 2023 | 0.3248 nm | 0.300 nm (0.285 to 0.315) | 0.2928 nm ± 5.8 pm, with a caution | -2.4 %, outside the stated uncertainty, inside twice |
| Mn on Ta(110), frame 038 | 0.2336 nm | none: a refusal was expected | 0.1212 nm ± 3.1 pm, with the half-step caution | no estimate |
| Mn on Ta(110), frame 075 | 0.2336 nm | none: a refusal was expected | 0.1185 nm ± 4.8 pm, with the half-step caution | no estimate |
| Mn on Ta(110), frame 001 | 0.2336 nm | 0.219 nm (0.203 to 0.238) | Refused: 0.2268 nm with aligned scan lines and 0.2218 nm with the lines as recorded | measurable by hand |
| Ag(110), frame 51 | 0.1445 nm | 0.173 nm (0.170 to 0.176) | Refused: the candidate of 0.2089 nm moves by 16 % with the background, the field halves and the level fit | measurable by hand |

- Six reported step heights have an estimate. Three lie within 2 % of it and three are 2.4 to 4.4 % away; five lie inside the range of the estimate and all six within twice the stated uncertainty. Five of the six are lower than the estimate, by 1.8 % on average over the six. Whether the tool reads low on noisy scans with few levels or the hand estimates read high is not known.
- Two scans of Mn islands on Ta(110) were reported at half the Ta(110) step where the helper expected a refusal. Half steps may be real on this surface; nothing in the scan decides it.
- The other 13 refusals are scans for which the helper also expected one, or had accepted one in advance: Pt clusters covering the terraces, molecular rows on a single terrace, granular films, blurred frames.
- Two scans that a person can measure were refused. For the Ag(110) frame the refusal withheld a candidate 21 % above the hand estimate.
- All eight reported scans are STM frames with 2 to 7 levels in the field. The three AFM scans in this set show no terraces and were refused, so this run adds nothing on AFM staircases.
- The Ag(100) scans read 13 to 15 % above the crystal step in both the tool and the hand estimate. That is the Z calibration of that instrument, and the tool says so in a caution instead of moving the number towards the expected step.

**What the first run found and what was changed.** The reported values above are those of the first, blind run; the two changes below were made afterwards, alter no reported value and no refusal, and were confirmed by a second run of all 46 published scans.

- One stated uncertainty was too small: TiO2(110), 18 August 2023, was reported as 0.2928 nm ± 2.1 pm, 7.2 pm from the estimate. Its four level spacings disagree among themselves, and the uncertainty ignored that. It now includes the standard error of the mean spacing between neighbouring levels (± 5.8 pm for this scan). With two levels in the field there is one spacing, and this term cannot be estimated; the method note says so.
- The two half steps were reported without comment. A step height between 0.45 and 0.55 of the expected step now carries a caution that names the two explanations: half steps on the surface, or an expected step entered as twice the true one.
- The two refusals of measurable scans were left as they are. A refusal costs a manual measurement; a loosened rule risks a wrong number.

**Limits.** The 13 scans in formats that the application reads (Nanonis, Gwyddion, Asylum, ISO 28600) are part of the repeatable check above and give the values shown here. The 10 Anfatec and Omicron MATRIX scans were loaded with readers written for this check, because the application does not read those formats; their results are recorded here and are not repeatable from this repository. The estimates are one helper's measurements with ranges of 2 to 12 %, not reference values from the data owners. Twenty-three scans from six laboratories do not predict how the mode behaves on a given instrument: measure a sample of known step height on your own microscope first.

### Flake layers on published scans

The flake mode levels the substrate, finds height plateaus from the height histogram, and reports the plateau with the largest area above the substrate as the flake height, with the layer number for the layer spacing entered.

**The first version failed on real scans.** It passed its generated references and was then run on ten published flake and film-edge scans, each with an estimate made beforehand by separate code:

| Fault on the first run | Example |
|---|---|
| A level below the chosen substrate became the headline with a negative height | Biotite flake: -2.38 nm where the flake is 7 nm high |
| Offsets between scan lines were not handled | The same scan has offsets of up to 25 nm between lines |
| Thick or rough flakes were split into dozens of plateaus one layer apart | 42 plateaus on one hBN flake |
| The scatter of a plateau was capped by the method at 0.29 of the layer spacing | Every real scan sat at that cap |
| A rough surface with one height level was reported as a flake | WSe2 on silver: "3 layers", no caution |

**What was changed.** The mode was rewritten. Plateaus come from the height histogram without the layer spacing. The height is measured with the scan lines as recorded and with aligned lines; when the two differ, the height taken within single scan lines decides, and when that does not settle it nothing is reported. The background is fitted to the substrate alone where it reaches across the field. Levels below the substrate are listed as such. Nothing is reported for a single level, for a surface rougher than half a layer, or when levels are separated only along the slow scan axis.

**Result with the current method.** The ten scans of the first run were used during the rewrite and are a regression check. Eight further scans were held back: their estimates were written down before the tool ran, and the tool was not changed afterwards.

| Scan | Source | Estimate | Tool |
|---|---|---|---|
| Biotite flake, overview | [Zenodo 21931960](https://doi.org/10.5281/zenodo.21931960) | 7.0 nm (6.6 to 7.4) | 7.12 nm, with cautions |
| Biotite flake, detail 1 | same file | 7.2 nm (6.9 to 7.5) | 7.19 nm, with cautions |
| Biotite flake, detail 2 | same file | 7.1 nm (6.6 to 7.5) | 7.20 nm, with cautions |
| PdTe2 film edge, nominal 26 nm | [Zenodo 17970187](https://doi.org/10.5281/zenodo.17970187) | 26 nm (21 to 31) | 24.9 nm, with cautions |
| hBN flake | [Zenodo 14671079](https://doi.org/10.5281/zenodo.14671079) | 342 to 385 nm | 370 nm, with cautions; the flake top is split into four plateaus |
| BaTiO3 membrane | [Zenodo 14780261](https://doi.org/10.5281/zenodo.14780261) | 38 to 45 nm | 46.4 nm, with cautions: 3 % above the range |
| WSe2 on silver | [Zenodo 14537302](https://doi.org/10.5281/zenodo.14537302) | no flake height measurable | Refused: one level, rougher than a layer |
| MoS2 nanosheets | [Zenodo 17799255](https://doi.org/10.5281/zenodo.17799255) | no flake height measurable | Refused: 0.77 nm with aligned lines, 167 nm as recorded |
| hBN film | [Zenodo 1312844](https://doi.org/10.5281/zenodo.1312844) | no flake height measurable | Refused: one level, rougher than a layer |
| Twisted hBN | [Zenodo 8121595](https://doi.org/10.5281/zenodo.8121595) | about 1.1 nm, uncertain | Refused: no plateau above the level taken as substrate; the text names the remedy |
| **Held back** | | | |
| Cleaved WS2 | [Zenodo 15043783](https://doi.org/10.5281/zenodo.15043783) | 2.8 nm (2.4 to 3.1) | 2.86 nm, 5 layers of 0.62 nm (4.6 before rounding), with a caution |
| PdTe2 film edge, nominal 17 nm | [Zenodo 17970187](https://doi.org/10.5281/zenodo.17970187) | 13.8 nm (12.6 to 14.9) | 13.97 nm, with cautions |
| PdTe2 film edge, nominal 40 nm | same record | 39.5 nm (38.5 to 40.7) | 40.79 nm, with a caution: 0.09 nm above the range |
| CVD WS2 flake, contact mode | [Zenodo 15043783](https://doi.org/10.5281/zenodo.15043783) | 2.3 nm (1.5 to 3.0), refusal accepted in advance | Refused: the background is 2.0 nm rough against 0.62 nm per layer |
| The same flake, text export | same record | 2.3 nm (1.5 to 3.0), refusal accepted in advance | Refused: 1.7 nm rough |
| CVD WS2 flake with particles | same record | 0.5 to 3.5 nm, refusal expected | Refused: 2.1 nm rough |
| WS2 with wrinkles, no bare substrate | same record | refusal expected | Refused: 1.0 nm rough |
| MoS2 on gold, levels along the slow axis only | [Zenodo 24691306](https://doi.org/10.5281/zenodo.24691306) | refusal expected | Refused: levels are not confirmed within single scan lines |

18 scans: 9 flake heights reported, 9 refused, and no value where a refusal was expected. Seven of the nine values lie inside the range of their estimate; the BaTiO3 membrane (a development scan) lies 3 % above its upper end and the PdTe2 edge of nominal 40 nm (held back) 0.2 %. Every reported value carries at least one caution, mostly about what the background left behind, so all nine are indicative by the tool's own account. A scan takes about 1 s and at most 4 s.

**Limits of this check.**

- **Layer counting for one to three layers is untested on real data.** No open raw tapping-mode scan of a graphene or MoS2 flake of one to three layers on SiO2 was found. The four scans of monolayer WS2 are contact-mode scans whose background is as rough as the step, and all four were refused. The thinnest flake measured here has five layers.
- For the cleaved WS2 flake the authors' own line profile in the same record rises by about 3.4 to 3.5 nm, while the tool and the independent estimate both give about 2.8 nm from the plateaus. The difference is not explained.
- Tapping-mode AFM often overestimates the first layer on oxide by a few tenths of a nanometre. The first-layer offset is yours to set from a flake of known thickness; no scan here tests it.
- The substrate choices other than automatic, and the fixed line alignments, were run on generated scans only.
- These files were read with the application's readers except the WS2 scans (WSxM `.stp`, not read by the application, loaded with a reader written for this check). The flake runs are recorded here and in the helper's notes; they are not yet a repeatable tool in this repository.

### Flake layers: an unattended folder run, and the fault it exposed

The measurements above were made one scan at a time. To test the claim that a folder can be measured without supervision, `tools/afm_series.py` was pointed at all six PdTe2 film-edge scans of [Zenodo 17970187](https://doi.org/10.5281/zenodo.17970187) with default settings. Three of the six (nominal 30, 36 and 50 nm) had not been part of any check before.

**The first run reported a wrong value.** For the scan of nominal 36 nm it gave 19.06 nm, with cautions but without a refusal. Two estimates made outside the tool put the film at 30 to 34 nm and at 31.5 nm (29.5 to 34.0). Two scan lines of that image are distorted. The scan-line alignment read them as a height offset of about 17 nm between the upper and the lower part of the image, and the mode then preferred the aligned reading because its substrate level was narrower, although it left 47 % of the field outside every plateau.

**What was changed.**

1. The alignment makes a second start from the pairs of lines that agree best, also across a disturbed band, and takes it only when it leaves less than half as many line pairs that the data do not support. On 27 of 28 published scans the baselines are identical to before, bit for bit.
2. The aligned reading is no longer preferred for its narrower substrate when it accounts for 10 percentage points less of the field, or has more levels, or more levels below the substrate.
3. No flake height is reported when more than half of the field lies outside every plateau of the reading taken. Among the published scans that report a value the largest such share is 44.1 % (the hBN flake measured with a unit of 60 nm), so the margin of this rule is 5.9 points on one run and at least 11.8 points on all others.

**Result after the changes** (estimates for the 30 and 50 nm scans were written down before the tool ran; the 36 nm scan is not blind, because the wrong value was known):

| Scan (nominal) | Estimate | First run | Now |
|---|---|---|---|
| 17 nm | 13.8 nm (12.6 to 14.9) | 13.97 nm | 13.97 nm |
| 26 nm | 26 nm (21 to 31) | 24.91 nm | 24.91 nm |
| 30 nm, plane `ZSensorRetrace` | no film step in this plane, refusal expected | refused | refused |
| 36 nm | 31.5 nm (29.5 to 34.0), not blind | **19.06 nm, wrong** | 30.65 nm |
| 40 nm | 39.5 nm (38.5 to 40.7) | 40.79 nm | 40.79 nm |
| 50 nm | 50.6 nm (48.5 to 52.6) | 50.30 nm | 50.30 nm |

All 36 earlier runs (28 published scans, 8 of them also with another unit or substrate setting) were repeated: 35 are identical in value, refusal text and level table, and the 36 nm scan is the one that changed. No refusal became a value. The second plane of the 30 nm file, which does hold the film edge (estimate 30 to 33 nm, one edge only), is refused: the two scan-line treatments disagree (0.92 against 29.81 nm).

**What this does and does not show.**

- An unattended run produced a wrong number that looked like a result. The cautions were there, but a reader of the table alone would have taken 19.06 nm. The level map of every scan in a folder run still has to be looked at; the series tool writes it for that purpose.
- The repair rests on one published scan with disturbed lines. The thresholds (2.5, 15 %, 10 points, 50 %) were not explored beyond the published scans, on which the outcome is the same for a range of values around them.
- Generated films of 30 nm with a rough top (40 scenes each): with a band of two disturbed lines, 31 within 2 %, 9 refused, none wrong (before the changes 8 of 40 were wrong by more than 6 %). With a band of three disturbed lines, 32 of 40 read 2 to 6 % high: lines of the band that cross the bare substrate are taken for film and bend the background fit. This is known and not repaired. Without any disturbed line, 15 within 2 % and 25 refused.
- A flake edge that crosses the whole field within one scan line cannot be told from an offset between lines. Set the scan-line alignment to none for such a scan.
- The rule of point 3 is triggered by no published scan in this set; on published data only its harmlessness is shown.

### Browser edition: the same engine in a browser tab

The browser edition (`web/`) runs the unchanged backend inside the page (Python compiled to WebAssembly). To check that it computes the same numbers, the whole test suite is run inside that engine with `node web/check.mjs` and compared with the desktop run by `web/parity.py`:

| | Desktop engine | Browser engine |
|---|---:|---:|
| Tests collected | 669 | 590 |
| Passed | 659 | 554 |
| Failed or in error | 0 | 0 |
| Skipped | 10 | 36 |
| Time inside the tests | 81 s | 158 s |

Every one of the 554 tests that the browser engine can run passes there and passes on the desktop. Those 554 took 72 s on the desktop and 158 s in the browser engine, 2.2 times as long (one run each, on a machine with two processor cores). An earlier pair of runs, made while other work was using the machine, gave 113 s against 181 s, so "about twice as long" is the honest summary. The remaining difference in the counts has stated causes, and none of them is a different number:

| Tests | Desktop | Browser engine | Cause |
|---:|---|---|---|
| 80 | 75 passed, 5 skipped | replaced by one skipped placeholder | One test per public TEM sample file, compared with the ncempy reader. The files are downloaded on the build machine and are not in the repository, and ncempy is not in the browser distribution. |
| 14 | passed | skipped | They read the author's private SEM images, which are not in the repository. On a fresh clone they are skipped on the desktop too. |
| 12 | passed | skipped | Cross-checks against other readers that the browser distribution does not carry: imagecodecs for the LZW decoder (6), and gwyfile, pySPM, igor2, nanonispy2 and ncempy (6). The other 17 tests of the LZW decoder pass in both. |
| 4 | passed | skipped | Three start a second process and one opens a network socket. A browser tab can do neither. |
| 5 | skipped | skipped | Private SEM images that are absent on both sides. |

So this comparison does not check the browser engine against any real instrument file: the tests that use real files are exactly the ones it skips. The check in a real browser below closes part of that gap with ten public instrument files.

The first run of this comparison (an earlier build) had 11 failures out of 564. Ten came from the test set-up (a file the packaging step had left out, tests that start processes or open sockets, and a PDF library that was not installed). One was a real fault: the median filter started threads, which the browser engine cannot do, so the filter failed there. It now processes its bands in turn where threads are unavailable, and a test checks that both routes give identical pixels.

The figures above are for the engine under Node on the build machine, with the libraries of the browser distribution (NumPy, SciPy, scikit-image, scikit-learn and OpenCV in the versions it carries, which differ from the desktop ones).

#### In a real browser

The built page was then opened in a real browser (Chromium 159, without a visible window, on the build machine) by `qa/browser-edition.js`. The script puts files to the engine one by one along the route the interface uses, times one large image, chooses files with the Import button, downloads every export and opens the page at phone width. The same script was pointed at a desktop server with an empty workspace, and `web/compare_runs.py` compared the two runs. One run each:

| Check | Result |
|---|---|
| Start | Ready 18 to 20 s after the page was opened (six starts), of which about 7 s was download on this connection. The engine started in the first of the four ways the page tries and reported 47 tools on Python 3.14.2. |
| 15 TIFF variants of one test picture | 13 open: uncompressed, LZW with and without predictor, tiled LZW, Deflate with and without predictor, PackBits, Zstandard and LZMA, as 8-bit, 16-bit, 32-bit floating-point and RGB data. Each has the same catalogue entry and the same picture on screen as on the desktop. Two are refused in the browser only, which is a stated limit: JPEG compression and the floating-point predictor. The words are "This TIFF file uses JPEG compression, which the browser edition cannot read. Open it in the desktop version, or save it again without compression or with LZW." They appear at the top of the window when the file is chosen with the Import button. |
| 10 public instrument files | Gwyddion `.gwy`, DigitalMicrograph `.dm3` and `.dm4`, Velox `.emd`, two Bruker Nanoscope files, Nanonis `.sxm` and TIA `.ser` give 15 images. For each one the stored TIFF holds the same pixels, the same description and the same scale tags as on the desktop, and the catalogue entry (size, pixel size, kind) and the picture on screen are the same. An EMD spectrum file and an MRC stack are refused by both engines in the same words. |
| One 4096 × 4096 image (13 MB) | Import 0.4 s (desktop 0.2 s). Particle analysis 3.7 s for 275 particles (desktop 1.8 s, 275 particles). A 7 × 7 median 13.3 s (desktop 5.9 s). The browser process of the tab reached 1.7 GB of memory during the run. |
| Exports, downloaded from the page | CSV, PDF report, project file and research archive (both open as ZIP archives) and a 768 × 576 image with a scale bar. The script checks that each arrives and has the right form, not what the report says. |
| Interface | Import through the button, theme switch, About dialog, and a window 390 pixels wide without sideways scrolling. No errors in the browser console. `qa/modalities.js` and `qa/colloids.js` also pass against the page. |
| A project file with remote pictures | A saved project was altered so that its result named pictures at another address, then opened with the Import button. Afterwards no element of the page pointed at that address and the browser had asked for nothing there. On the build before the repair the same file put one picture element with that address into the page and the browser asked for it. |
| What the page may reach | A request from the page to another address was refused under the page's content policy. So was the same request made inside the engine's worker, and so was a picture from another address. The test addresses end in `.invalid` and cannot resolve, so nothing leaves the machine; a refusal under the policy is told apart from a failed lookup by the violation the browser reports. |
| A start that stops moving | The download of one library was held back and the page's clock was moved on one minute. The loading card then said that the step was taking longer than usual and offered to start again. Both went away when the download was let through, and the engine started. This shows that the notice appears, not how the page behaves on a real slow connection. |

In total 25 files were put to both engines: 28 images were created in both and agree in every respect compared, 2 files were refused by both in the same words, 2 were refused by the browser edition alone as a stated limit, and nothing else differed.

The script was also run against a copy of the page on a web host that serves it inside a sandboxed frame (the response carries `Content-Security-Policy: sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox allow-forms allow-downloads`, so the page has no origin of its own). In Chromium the engine started there in the second of the four ways the page tries, after 19.1 s, and reported the same 47 tools on Python 3.14.2. An LZW TIFF opened, a JPEG-compressed TIFF was refused in the words above, all five exports arrived in the right form, the altered project file left nothing in the page that pointed elsewhere, the three refusals under the content policy were the same, the notice for a start that stops moving came and went, and the theme switch, the About dialog and the 390 pixel width behaved as on the build machine, with no other errors in the console. WebKit passed the same run on that copy (start after 21.6 s, in the first of the four ways). Firefox did not at first: the 11 MB engine file arrived cut short, three times out of three. The cause appears to lie in the test machine, whose outgoing connections pass a proxy. With HTTP/2 switched off in Firefox the file arrived and the whole run passed (start after 23.8 s), and curl and the other two browsers received the same file through the same proxy. A Firefox outside this machine has not been tried, so Firefox on such a host is expected to work and is not confirmed. Only two files were put to that copy, so it shows that the page works under such a host and nothing about the file comparison.

The page is also published at <https://nanoveris-studio.pplx.app>. The checks in this paragraph were made on build `2.1.0-beta.1.d8977255`; the address now serves `2.1.0-beta.1.d6f67e60`, which adds a demonstration flake scan and on which only `qa/groups.js` was rerun, in Chromium. There it is served as an ordinary page with an origin of its own, open to anyone, and the host passes the request for the 11 MB engine file on to a storage service. On 27 December 2026 all nine files served there were compared with the build and were equal byte for byte, and the script was run against the address with the same two files. Chromium and WebKit pass every step; the engine started in the first of the four ways, after 20.0 s and 21.8 s. Firefox behaved as on the other host. With its default settings the engine file arrived cut short and the page said "The engine files did not arrive. Reload the page." With HTTP/2 switched off the whole run passed (start after 24.7 s). The reason is taken to be the test machine. Its outgoing connections are answered by a gateway that presents its own certificate, so Firefox there speaks HTTP/2 with that gateway and not with the storage service, which is reported to serve HTTP/1.1 only ([Protomaps documentation](https://docs.protomaps.com/pmtiles/cloud-storage)). A visitor's Firefox would then receive the file in the way that passed here. That is an argument and not a test: no Firefox on another computer has opened the address. The address was also opened in a Chrome window on the build machine that was signed in to nothing, and the workspace with its demo images came up.

The script was run in two more browsers on the build machine, with two files each: Firefox 159.0, and WebKit 27.2, which is the engine of Safari in its Linux build. Both pass every step. The engine started in the first of the four ways (Firefox after 23.6 s, WebKit after 21.1 s), the LZW TIFF opened and the JPEG-compressed one was refused in the words above, the five exports arrived in the right form, the altered project file left nothing behind, the three refusals under the content policy were reported, the notice for a start that stops moving came and went, and the 390 pixel width fitted.

WebKit showed a fault first. About one start in three or four stopped at one of the libraries with nothing left to download, and stayed there for between 20 seconds and more than four minutes (the first full run gave up after four minutes). A browser compiles each library on another thread and must then wake the engine's worker. This build sometimes did not, and the start waited until something else happened to wake the worker. In a test page without the application, two of six starts spent 22 s on one small library; with a timer that wakes the worker five times a second, twelve of twelve starts took 8.7 to 9.4 s. The engine now keeps such a timer running while it starts or answers a request. After that, ten of ten starts of the page in WebKit took 19.7 to 20.2 s. Whether Safari itself has this fault was not tested.

What this does not show. The instrument files are small files from the public test collections of other readers and from two published data sets; none comes from an instrument of the groups this software is written for. Not tested: Safari itself on a Mac, iPhone or iPad (only the Linux build of its engine was run), any browser on a computer other than the build machine, the file comparison in any browser but Chromium, a real phone or tablet, a real slow connection, a file larger than 13 MB in the browser, and long sessions. See [web/README.md](web/README.md) for the limits (one thread, no JPEG-compressed TIFF, no helper process for EMD files).

## Audit trail

Every analysis and native import appends a line to `.audit.jsonl` in the workspace. Each line carries the SHA-256 of the previous one, so a deleted or edited line is detected by **Verify** in the result window or `GET /api/audit`. This is tamper-evident on a local file. It is not access control, an electronic signature or a 21 CFR Part 11 system, and anyone with write access to the folder can rebuild the chain.

## What is still required before routine laboratory use

1. A validation set from each lab's own instrument: at least 20 fields with two annotators, covering the range of syntheses or samples. Score it with `python tools/validate_lab.py --images fields/ --masks annotations/ --out lab-validation`, which reports the same F1, size bias and D50 error for every detector and names the fields that fail. The tool is ready; the data is not ours to supply.
2. A pixel-size check against a certified standard on each microscope and magnification range (Calibration check in the SEM tools, or a lattice image of gold or silicon in TEM).
3. Signed Windows and notarized macOS installers. These need paid developer certificates in the name of the publisher.
4. A comparison of each reader with the vendor program on the lab's own files (pixel size, units, orientation and a few pixel values), and readers for what is still missing (Park and NT-MDT scans, spectrum images, 4D-STEM data).
5. An independent user test: a colleague installs, measures a reference task and exports without help.

---

# SEMLab 1.2 validation and limits (earlier checks)

This is a research build for review, not a declaration of fitness for every SEM task. Reference checks below use generated numerical images or synthetic data. They exercise individual algorithms under stated conditions. They do not establish accuracy for another instrument, specimen, operator, detector or sample preparation.

## Repeat the checks

Install the requirements in README.md. Run `make check` and, for targeted tests, `cd backend && python -m pytest tests/test_workbench.py`. Use a fresh workspace with the bundled demo images, no private starter files, and a running local server. With Playwright and Chromium installed, run `URL=http://127.0.0.1:8000 node qa/workbench.js` and `URL=http://127.0.0.1:8000 node qa/suite.js`. Use a disposable workspace because the scripts save results and adjust demo calibration. Missing private fixtures cause skips, not confirmations.

## Reference cases

| Task | Input and observed check | What remains uncertain |
|---|---|---|
| Contacts | 4 × 4 grid, one site omitted, 40 nm nominal diameter. Correct missing count, zero matched-centre RMS and mean CD within 1 nm. | Circular synthetic objects, no overlay distortion, no merged-hole classification or automatic CAD registration. |
| Powder | Demo: 160 detections from 160 generated particles. Pooling two 15-object fields gives 30. | Size bias from threshold, unresolved overlaps and the spherical volume assumption. Fit accuracy on real powders has not been established. |
| Phase fractions | Two 40% fields give 40% by both pixel and point count. | Grid aliasing and field selection. Identical synthetic fields do not validate interval coverage. |
| PSD | Period 16 px at 2 nm/px recovered at 1/32 nm⁻¹. Corrected width σ within 0.01 nm of 4/√2 nm. | No general 5% noise-invariance claim. H and ξ are exploratory fits. |
| DIC | Isotropic random speckle stretched 1% horizontally. Local run returned median εxx 0.0100 with 494 accepted subsets; test tolerance 0.001. | Single smooth deformation, no real SEM drift, charging, or scan-distortion benchmark. |
| Four-quadrant reconstruction | Analytical 5 nm amplitude sinusoid with matched channels: Sq within 0.0001 nm of 5/√2 nm and Sz 10 nm. | This is a numerical inversion test, not a physical detector calibration. No absolute Z datum. |
| Registration | Known 5,4 px translation from four landmarks recovered with zero training RMS. | A good training residual does not establish alignment of unrelated images. Automated and projective registration need independent landmarks. |
| Two-tile stitching | Overlap of 50 columns between two 200-column crops reproduces original random texture. | Repetition, rotations, intensity seams and stage backlash. Not a global stitcher. |
| EDS spectra and patterns | 500 extra counts on a flat continuum recovered as 500. Two pure channels assigned 30% and 70% areas. Two-object ratio test assigns one object per class. | No vendor-specific quantification, peak deconvolution or chemical identification. Real signal-to-background and registration need verification. |
| Serial sections | 30% dark voxels, 25% spanning Z recovered. Straight 30% pore yields relative diffusivity 0.30 and tortuosity factor 1; interruption gives no path. | Six-neighbour ideal diffusion, no physical transport calibration. Threshold, slice spacing and registration affect the result. |
| Time | Synthetic intensity change detected in the adjacent pair. Selecting frames 2–4 yields three alignment records. | Not a tracking system or a beam-damage dose calibration. |
| Blind spot | Seeded noisy two-level step: prediction error SD below 6 for injected noise SD 10. Residual equals input minus prediction. | Independent noise assumption; features may be removed or fabricated. |
| Uncertainty | A 100 nm result with 1 nm repeatability, 1% calibration and 2, 3, 4 nm independent user terms gives √31 nm. | User terms are not measured automatically. Applies to primary length outputs, not every derived statistic. |
| Interoperability | Direct Python, versioned HTTP and batch agree on a powder count. ZIP opens with original bytes, project, metadata, CSV, PDF and measurement provenance. Watcher emits one file for a stable test input. | Local source module, not published to PyPI. Archive is editable, unsigned and not independently certified. |

## Operational limits

- Single planes: 4096 × 4096 pixels (16.8 MP) maximum and 300 MB per file; larger native frames are block-averaged on import with a record. Segmentation uses a reduced copy above 2 MP. Blind-spot and NMF modes cap the plane at 4 MP. Two-tile stitching caps each input at about 5.3 MP. Multi-field analyses accept up to 24 additional fields, 200 million pixels in total.
- Volume/time measurement: 16 million samples total and at most 2,000 frames, not a 2,000-slice performance claim. The optional diffusion solve is limited to 350,000 voxels. Stack projection has separate memory limits. No out-of-core processing.
- Inspect the original and segmentation overlay and compare with independent manual measurements across instruments before publishing numbers. Do not use screening results as forensic classification, an exposure limit or a conformance statement. Windows packaging, full-device accessibility and production-scale performance need separate review.
- See [remaining milestones](ROADMAP.md#remaining-milestones-before-20) and [the active TEM and AFM modes](MICROSCOPY_MODES.md).

## 2.0 beta acceptance checks
Run `make check` plus `URL=http://127.0.0.1:8000 node qa/modalities.js` against a clean demo workspace. [Automated checks](backend/tests/test_modalities.py) cover signed steps, sinusoidal Sq, scan reversal, negative pits, real and reciprocal spacing, axis-specific pitch, tilted landmarks, overlap fitting, segmentation seams, held-out mask scoring, streamed EDS maps, particle tracking, exposure and HDF5 readback. Windows CI separately exercises the installed app. No instrument certification, regulatory compliance or end-to-end accessibility claim is made.

One deliberate failure example: adding a 0.4 nm periodic height variation along X to the 12 nm test step produces 12.5657 nm for the 25–75% exclusion window. This is a systematic plane-fit bias, not random row noise. Vary the windows and orientation. The fitted spread is not a complete uncertainty budget. Reciprocal and height modes deliberately do not inherit lateral SEM calibration uncertainty.

2,000 tiny generated pages check iteration, not acquisition-scale throughput. TIFF page processing supports up to 400 million total samples and 16.8 million per plane; file import is capped at 300 MB. Full volume connectivity and diffusion retain their tighter bounds. Tracking assumes prealigned frames, no object lineage, no velocity prediction and no missing-frame recovery. Fluence assumes uniform beam exposure, not absorbed dose. Spectral analyses do not infer composition. NeXus-style HDF5 exports have internal readback tests, not third-party application-definition certification.
