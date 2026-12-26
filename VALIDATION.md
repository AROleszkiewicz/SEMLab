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

## Native file readers

`tools/validate_readers.py` compares the built-in DigitalMicrograph reader with [ncempy](https://github.com/ercius/openNCEM) on the 12 DM3/DM4 sample files in the [RosettaSciIO](https://github.com/hyperspy/rosettasciio) test suite: 10 give identical pixels, pixel size and units; 2 are refused with an explanation (a spectrum and a stack); none differ. The Gwyddion `.gwy` reader is compared with [gwyfile](https://github.com/tuxu/gwyfile) on its sample file in the test suite. These samples are small test images. Check the pixel size of the first file from your own camera or scanner against the acquisition software.

Not read: EMD, SER, MRC, Bruker, Asylum `.ibw`, Park, NT-MDT and other vendor AFM formats (open them in Gwyddion and save as `.gwy`), DM spectra, stacks and colour images.

## Group workflows

Each mode has tests on generated references with a known answer (`backend/tests/test_groups.py`):

| Mode | Reference | Check |
|---|---|---|
| Step terraces | 0.3905 nm steps on a tilted plane with noise | Step height, terrace width and miscut within tolerance; residual tilt removed |
| Flake layers | Plateaus at integer multiples of a layer height | Layer numbers and areas |
| Domain pattern | Stripes of known period and duty cycle | Period, bright fraction, widths, wall density |
| Device geometry | Hand calculation | Squares, sheet resistance, resistivity, current density and propagated uncertainty |
| Assembly order | Square and hexagonal lattices, and a dispersed random field | ψ4 or ψ6 above 0.95 for the right lattice; the random field is reported as having no dominant order |
| Phase match | d-spacings computed from a known cell | Correct phase ranked first; ambiguous sets reported as ambiguous |
| Review desk | Two touching discs and a speck | Cut, join and reject change the table and replay identically |

Generated references show that the arithmetic is right. They do not show how a mode behaves with tip convolution, scanner bow, piezo creep, MFM lift-height changes or beam damage.

## Audit trail

Every analysis and native import appends a line to `.audit.jsonl` in the workspace. Each line carries the SHA-256 of the previous one, so a deleted or edited line is detected by **Verify** in the result window or `GET /api/audit`. This is tamper-evident on a local file. It is not access control, an electronic signature or a 21 CFR Part 11 system, and anyone with write access to the folder can rebuild the chain.

## What is still required before routine laboratory use

1. A validation set from each lab's own instrument: at least 20 fields with two annotators, covering the range of syntheses or samples. Score it with `python tools/validate_lab.py --images fields/ --masks annotations/ --out lab-validation`, which reports the same F1, size bias and D50 error for every detector and names the fields that fail. The tool is ready; the data is not ours to supply.
2. A pixel-size check against a certified standard on each microscope and magnification range (Calibration check in the SEM tools, or a lattice image of gold or silicon in TEM).
3. Signed Windows and notarized macOS installers. These need paid developer certificates in the name of the publisher.
4. Readers for the remaining vendor formats the lab uses, each compared with the vendor software.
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

- Single planes: 16 MP maximum; segmentation uses a reduced copy above 2 MP. Blind-spot and NMF modes cap the plane at 4 MP. Two-tile stitching caps each input at about 5.3 MP. Multi-field analyses accept up to 24 additional fields, 48 MP total.
- Volume/time measurement: 16 million samples total and at most 2,000 frames, not a 2,000-slice performance claim. The optional diffusion solve is limited to 350,000 voxels. Stack projection has separate memory limits. No out-of-core processing.
- Inspect the original and segmentation overlay and compare with independent manual measurements across instruments before publishing numbers. Do not use screening results as forensic classification, an exposure limit or a conformance statement. Windows packaging, full-device accessibility and production-scale performance need separate review.
- See [remaining milestones](ROADMAP.md#remaining-milestones-before-20) and [the active TEM and AFM modes](MICROSCOPY_MODES.md).

## 2.0 beta acceptance checks
Run `make check` plus `URL=http://127.0.0.1:8000 node qa/modalities.js` against a clean demo workspace. [Automated checks](backend/tests/test_modalities.py) cover signed steps, sinusoidal Sq, scan reversal, negative pits, real and reciprocal spacing, axis-specific pitch, tilted landmarks, overlap fitting, segmentation seams, held-out mask scoring, streamed EDS maps, particle tracking, exposure and HDF5 readback. Windows CI separately exercises the installed app. No instrument certification, regulatory compliance or end-to-end accessibility claim is made.

One deliberate failure example: adding a 0.4 nm periodic height variation along X to the 12 nm test step produces 12.5657 nm for the 25–75% exclusion window. This is a systematic plane-fit bias, not random row noise. Vary the windows and orientation. The fitted spread is not a complete uncertainty budget. Reciprocal and height modes deliberately do not inherit lateral SEM calibration uncertainty.

2,000 tiny generated pages check iteration, not acquisition-scale throughput. TIFF page processing supports up to 400 million total samples and 4 million per plane; file import is still capped at 64 MB. Full volume connectivity and diffusion retain their tighter bounds. Tracking assumes prealigned frames, no object lineage, no velocity prediction and no missing-frame recovery. Fluence assumes uniform beam exposure, not absorbed dose. Spectral analyses do not infer composition. NeXus-style HDF5 exports have internal readback tests, not third-party application-definition certification.
