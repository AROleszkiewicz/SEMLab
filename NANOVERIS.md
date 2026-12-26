# Nanoveris Studio | Research preview

**One project, three instruments, a traceable path from image to figure.** Start with a specific problem: can a scientist tell whether changing a colloidal synthesis changed particle size or shape, without spending the afternoon tracing particles? This document separates the current research preview from proposed work.

## Brand architecture

| Name | Job | Primary output |
| --- | --- | --- |
| Nanoveris | Umbrella brand for quantitative microscopy | A consistent measurement language |
| Nanoveris Studio | One local workspace, not a fourth microscope | Projects, source images, recipes, results and exports |
| Nanoveris SEM | Fabrication and surface metrology | Critical dimensions, gaps, DXF comparison, particle distributions |
| Nanoveris TEM | Colloidal nanocrystals and diffraction | Projected size and morphology, assembly order, lattice spacing, SAED rings, phase candidates |
| Nanoveris AFM | Calibrated topography and probe maps | Step heights, unit-cell terraces, flake layers, roughness, islands, domain patterns |

Use Studio as the application name and SEM, TEM and AFM as modes, not separate installations. Keep the instrument visible next to the analysis and the units next to every value. Use teal outlines for retained TEM objects, amber for review and explicit text for status. Preserve legacy SEMLab project extensions, API names and storage. This is a naming decision, not legal clearance.

## Try it on a Mac

1. Extract the full Nanoveris archive into a writable folder. Use Python 3.11 or later (3.13 recommended). The first start needs an internet connection to install dependencies. No Node installation is required.
2. Double-click Nanoveris.command and leave Terminal open. If executable permissions were lost, open Terminal in the extracted directory and run `sh Nanoveris.command`. Follow your Mac's security policy. This is a source launcher, not a signed or notarized .app.
3. The browser connects to a local server. If no tab opens, use the address printed in Terminal. Press Control+C there to stop. Export your project before replacing the folder.
4. Select TEM_colloids_01.tif → TEM → Nanocrystal size & shape. Enter a synthesis ID, expand Additional fields and select only TEM_colloids_02.tif and TEM_colloids_03.tif. Choose Run analysis. Switch the histogram from equivalent diameter to roundness. Download the three CSVs, then close the result to inspect the first field.
5. For SEM, open demo_particles.tif → SEM → Powder distributions. Expect 160 objects. For AFM, open z_afm_step.tif → AFM → Use synthetic reference settings. Confirm the units of this simulated example and run the step analysis. Expect 12 nm. Never use demo scales for real acquisitions.

## How to measure a synthesis

1. Select non-overlapping fields by a predeclared sampling plan. Record synthesis ID, independent replicate, grid ID, field, acquisition conditions, beam exposure and calibration. Do not pick only attractive fields. Avoid scale bars, blank borders and annotations by working on clean planes.
2. Confirm square pixels and nm/px independently. Uncalibrated single fields are reported in px. Pooling requires calibration on every field. A common minimum in pixel area represents different physical cutoffs at different magnifications. Use matched sampling or separate runs with adjusted cutoffs.
3. Choose the detector. The default is a threshold on a flattened background with splitting of touching particles; it was the most consistent on held-out public micrographs. Forest v2 (trained on published micrographs, with separate core and rim classes) is better on clean bright-field TEM of dark particles on a light film and worse on mixed images. Forest v1 (simulations only) and the 2.0 threshold remain for replaying old results. Set whether particles are darker or brighter than the background (HAADF-STEM is brighter). See [VALIDATION.md](VALIDATION.md) for the numbers behind this advice.
4. For a lab-specific forest, open the reference image and choose All measurement tools → Segment. Paint examples of every class or load previously exported JSON on the original image. Preserve the original, not just its filename. Select TEM → Forest · my training labels and choose the particle class. The app refits one 80-tree forest per run and reuses it across the selected fields at native resolution. The Segment panel's optional smoothing and vote display are not applied here.
5. Check exclusion counts and outlines, then open **Review desk**: reject false objects, cut merged particles with a line, join fragments, and apply. Edits are stored with the measurement and replayed. Small components are removed first, then specks below a set percentage of the typical diameter, then border objects. Splitting can also divide rods and dumbbells: switch it off for elongated particles. Amber means solidity below 0.90 or a retained border particle.
6. Export particle, field and synthesis CSVs plus the measurement record. Report field and synthesis counts separately. A thousand particles from one preparation still represent one synthesis. Compare independent preparations, not pooled particles as independent synthesis replicates.

### Measurement definitions

- Area A is foreground pixel count times squared pixel pitch. ECD is 2√(A/π). D10, D50 and D90 are the number-weighted percentiles of ECD. CV is 100 times sample SD divided by mean; SD and CV are undefined for one particle.
- Major and minor are second-moment ellipse axes including the unit pixel's second moment. Aspect is major/minor. Roundness is 4A/(π major²). Circularity is 4πA/P² using Crofton perimeter P, capped at one. Solidity is area divided by convex area.
- Box long and short are sides of the minimum-area rotated rectangle around pixel corners. Rectangularity is area divided by box area. For cube-like particles compare both box sides and inspect orientation. ECD is not cube edge length. Roundness alone cannot distinguish a square from a disc.
- A projected particle may contain multiple crystal domains. These masks do not measure crystallographic grain boundaries, infer chemistry, identify phases, distinguish stacked particles reliably or recover 3D shape.

### Larger studies

Put the images of a campaign in one folder (TIFF, DM3, DM4, SER, EMD or MRC) and describe them in a manifest:

```sh
.venv/bin/python tools/tem_series.py images/ results/ --manifest manifest.csv --trend temperature_C
```

`manifest.csv` needs the columns `file` (a name or a pattern such as `A01_*.dm3`) and `synthesis`; every other column, such as temperature or ligand ratio, is copied into `syntheses.csv`. The run writes particles.csv, fields.csv, syntheses.csv, trend.svg, per-field outline PNGs and run.json with settings and file hashes. A stopped run continues with `--resume`; a changed setting is refused so one table never mixes two methods. Intervals on D50 and CV need three or more fields per synthesis and describe field-to-field variation only.

A folder of AFM or STM scans (Gwyddion, Bruker Nanoscope, Asylum, Nanonis, or TIFF with a stated scale) is measured the same way, one row per scan with the step height and its uncertainty within the scan or the flake height and layer count, and the reason for every scan that is refused:

```sh
.venv/bin/python tools/afm_series.py scans/ results/ --mode terraces --unit 0.3905
.venv/bin/python tools/afm_series.py scans/ results/ --mode flakes --unit 0.335 --offset 0.4
```

Interactive limits: 4096 × 4096 pixels (16.8 megapixels) per plane, 300 MB per file, 25 fields and 200 million pixels combined in pooling, 25,000 retained objects per run. A larger native frame is block-averaged on import and the record says so; the campaign tool has no pooling limit.

## Workflows by research group

Written with three kinds of groups at the Zernike Institute in mind. "Device group" is read here as the nanodevice and 2D-material device groups. Nothing below has been tested on their instruments or data.

| Group | Typical question | Mode | Output |
|---|---|---|---|
| Colloidal synthesis ([Protesescu group](https://www.rug.nl/research/zernike/materials-chemistry/protesescu-group/?lang=en): nanocrystals, halide perovskites, quantum dots) | How large and how uniform is this batch, and how does it change with temperature or ligand ratio? | Nanocrystal size & shape, review desk, campaign runner, DM3 and DM4 import | D50 with interval, CV, shape fractions per synthesis, trend plot |
| | Is the film an ordered superlattice? | Nanocrystal assembly order | Spacing, surface gap, ψ4, ψ6, g(r) |
| | Which phase is this, CsPbBr3 or a Cs4PbBr6 or CsPb2Br5 by-product? | HRTEM lattice or SAED rings, then Phase match | Ranked candidates with indexed reflections; ambiguity stated |
| Spintronics and oxide films ([Banerjee group](https://www.rug.nl/research/zernike/physics-of-nanodevices/banerjee-group/?lang=en): complex-oxide thin films, SrTiO3 devices, magnetotransport) | Is the substrate single-terminated with unit-cell steps? What is the miscut? | Step terraces; `tools/afm_series.py` for a folder of scans | Step height with its uncertainty within the scan, unit cells per step, terrace width, miscut angle; no number when the levels are not resolved |
| | What is the domain period of this film? | Domain pattern | Period, fractions, widths, wall density |
| | What resistivity or current density follows from the real device dimensions? | SEM or AFM width and length, then Device geometry | Sheet resistance, resistivity, current density with propagated uncertainty |
| Nanodevices and 2D materials ([Van Wees group](https://www.rug.nl/research/zernike/physics-of-nanodevices/van-wees-group/?lang=en): spin and magnon transport in graphene, 2D materials and van der Waals heterostructures) | How many layers is this flake? Did the lithography match the design? What are the real contact spacing and channel width? | Flake layers (also with `tools/afm_series.py`); DXF comparison, line and gap widths; Device geometry | Layer number and area per plateau; per-shape deviation from the design; dimensions with uncertainty for the transport analysis |

## What the benchmarks prove

**Public micrographs.** On 24 held-out bright-field TEM fields of gold nanoparticles the default detector reaches object F1 0.72 with a per-field median-diameter error of 4.4%; the Forest v2 option reaches 0.81. On 99 held-out panels from published micrographs of many materials the default reaches 0.52 and 13.6%. The detectors of the 2.0 beta reached 0.19 to 0.44. Full table, data sources, licences and failures: [VALIDATION.md](VALIDATION.md).

**Simulated fields.** `tools/benchmark_colloids.py` still matches 347 of 347 simulated particles (mask IoU 0.982 to 0.989). The gap between that and the public result is the lesson: simulated agreement says the arithmetic is right, not that detection works on a real grid.

**Not shown.** Accuracy on perovskite nanocrystals, on any instrument of the groups above, or on dense, overlapping or beam-damaged fields.

## Product strategy | Earn the first lab's trust

Aim to shorten the time from an acquisition folder to a reviewed, repeatable result. Start with colloidal TEM, where every saved correction can improve the next analysis. Win on independently measured time and error, not feature count.

### Competitive benchmarks

- [Fiji Trainable Weka Segmentation](https://imagej.net/plugins/tws/) is a reference for learning from user annotations. Compare time to mark a field, correct segmentation and transfer labels to a different session. Proposed advantage: select a figure point and recover the original crop, label version, measurement and exclusion rationale.
- [Gwyddion grain analysis](https://gwyddion.net/documentation/user-guide-en/grain-analysis.html) is a reference for masks and grain distributions. Compare identical masks, pixel calibration and perimeter conventions before judging differences. Proposed advantage: a metric dictionary and side-by-side effect of levelling or boundary choices.
- [Thermo Fisher Avizo](https://www.thermofisher.com/us/en/home/electron-microscopy/products/software-em-3d-vis/avizo-software.html) is a reference for automated QA/QC. Compare repeat runs, review time and recovery from partial failures. Proposed advantage: inspectable local recipes and portable data without requiring a specialist to rerun a study.
- [Published colloidal synthesis work](https://arxiv.org/html/2412.10838) points to [Sophon](https://github.com/Sharpiless/Nanocrystals-TEM-segmentation). Evaluate it separately only after confirming weight availability, use and redistribution rights, normalization and training overlap. No third-party weights are included here.

For a sourced comparison with ImageJ, Gwyddion, DigitalMicrograph and commercial packages, and for findability, credit and funding routes, see [docs/POSITIONING.md](docs/POSITIONING.md).

### Proposed development order

Status at 2.1 beta: the review desk (reject, cut, join, undo, replay), native intake of DM3, DM4, SER, EMD, MRC, `.gwy`, Bruker Nanoscope, Asylum `.ibw`, Nanonis `.sxm` and ISO 28600 text `.spm` files (each compared with an independent open-source reader, none yet with the vendor program), the resumable campaign runner and a first public validation are implemented. Redrawing outlines by hand, blinded two-annotator validation on lab data, Park and NT-MDT formats, spectrum images, a model registry and signed installers are not.


| Priority | Deliverable | What must be demonstrated |
| --- | --- | --- |
| 1. Review desk | Linked image, particle table and histogram. Split, merge, redraw, reject with reason, undo and compare before/after. Queue uncertain examples and a random audit sample. | Every plotted value traces to a mask. Corrections survive reopening and never overwrite raw images. |
| 2. Independent validation | Two blinded annotators, adjudicated masks, frozen test set separated by synthesis, microscope and session. Include sparse, dense, damaged and empty fields. | Report object precision/recall, split/merge rates, false positives on blanks, diameter and shape bias, observer disagreement and failures by subgroup. |
| 3. Synthesis comparison | Data model: study → formulation → independent synthesis → grid → field → particle. Link ligand ratio, temperature, reaction time and optical measurements. | Show per-synthesis effects and intervals with nested resampling. Suppress replicate inference for a single preparation. |
| 4. Instrument intake | Prioritize actual lab files: DM3/DM4, EMD, native AFM channels and SEM sidecars. Preserve axes, units, metadata and original bytes. | Cross-check reference files against vendor software. Block physical measurements for unverified transformations. |
| 5. Reproducible production | Resumable queue, model registry, frozen dependencies, source and mask hashes, exportable methods, vector figures, notebook and electronic lab notebook handoff. | Replay on a clean second machine, detect changed inputs and recover an interrupted 1,000-field test without duplicates. |
| 6. Distribution | Signed Windows installer, notarized Mac build, rollback, migration tests, accessible controls, data backups and clear error recovery. | New users install, complete a reference task, export, restore and upgrade without developer help. |

### Instrument-specific research milestones

- **TEM:** prioritize nanocube side lengths, rod length and width, polydispersity, aggregates and dose-related changes. Add orientation mapping and grain analysis as a separate diffraction-supported workflow, not a relabelled particle detector.
- **SEM:** link DXF feature IDs to measured CDs, edges, roughness and dose. Add wafer maps, matched repeat scans and uncertainty budgets that include edge-model bias.
- **AFM:** compare unlevelled, plane-corrected and line-corrected heights. Add trace/retrace QC, scan artefact diagnostics, tip checks, calibrated force curves and shared masks across channels.
- **Studio:** support calibrated cross-instrument registration with withheld landmarks and residual maps. Do not imply the same particle was measured unless correspondence is established.

### A practical go/no-go study

Recruit at least three independent labs. Give both novice and experienced users the same blinded study in Nanoveris and their normal tool, alternating order. Record time from import through approved export, corrections per 100 particles, failed fields, calibration mistakes and repeatability. Define tolerances with each lab before unblinding, based on the smallest meaningful synthesis difference.

Proposed gates, not achieved results: halve median hands-on time without worsening size bias relative to the predeclared tolerance; retain a complete record for every included and excluded object; reproduce all reported tables on another machine. Publish the test protocol, negative cases and versioned results. If a detector fails on a new instrument, disable automatic acceptance for that domain and route the fields to review.
