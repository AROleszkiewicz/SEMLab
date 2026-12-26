# Nanoveris Studio | Research preview

**One project, three instruments, a traceable path from image to figure.** Start with a specific problem: can a scientist tell whether changing a colloidal synthesis changed particle size or shape, without spending the afternoon tracing particles? This document separates the current research preview from proposed work.

## Brand architecture

| Name | Job | Primary output |
| --- | --- | --- |
| Nanoveris | Umbrella brand for quantitative microscopy | A consistent measurement language |
| Nanoveris Studio | One local workspace, not a fourth microscope | Projects, source images, recipes, results and exports |
| Nanoveris SEM | Fabrication and surface metrology | Critical dimensions, gaps, DXF comparison, particle distributions |
| Nanoveris TEM | Colloidal nanocrystals and diffraction | Projected size and morphology, lattice spacing, SAED rings |
| Nanoveris AFM | Calibrated topography | Step heights, roughness, islands, trace and retrace comparison |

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
3. Choose the detector. Forest v1 is an experimental 24-tree model trained only on 12 simulated dark-on-light fields with rotated rectangles and ellipses. The 21 intensity and texture features use four pixel scales. It is not a published perovskite checkpoint. Otsu provides bright/dark baselines. Compare results on a held-out set before deciding which detector to use.
4. For a lab-specific forest, open the reference image and choose All measurement tools → Segment. Paint examples of every class or load previously exported JSON on the original image. Preserve the original, not just its filename. Select TEM → Forest · my training labels and choose the particle class. The app refits one 80-tree forest per run and reuses it across the selected fields at native resolution. The Segment panel's optional smoothing and vote display are not applied here.
5. Check exclusion counts and outlines. Small components are removed first, then border objects by default. Optional watershed can divide touching particles but can also split rods. Amber means solidity below 0.90 or a retained border particle, not model confidence. Flagged objects remain in statistics. A zero flag count is not validation. The pooled overlay shows the first field only. Run each field separately for review or use the folder tool.
6. Export particle, field and synthesis CSVs plus the measurement record. Report field and synthesis counts separately. A thousand particles from one preparation still represent one synthesis. Compare independent preparations, not pooled particles as independent synthesis replicates.

### Measurement definitions

- Area A is foreground pixel count times squared pixel pitch. ECD is 2√(A/π). D10, D50 and D90 are the number-weighted percentiles of ECD. CV is 100 times sample SD divided by mean; SD and CV are undefined for one particle.
- Major and minor are second-moment ellipse axes including the unit pixel's second moment. Aspect is major/minor. Roundness is 4A/(π major²). Circularity is 4πA/P² using Crofton perimeter P, capped at one. Solidity is area divided by convex area.
- Box long and short are sides of the minimum-area rotated rectangle around pixel corners. Rectangularity is area divided by box area. For cube-like particles compare both box sides and inspect orientation. ECD is not cube edge length. Roundness alone cannot distinguish a square from a disc.
- A projected particle may contain multiple crystal domains. These masks do not measure crystallographic grain boundaries, infer chemistry, identify phases, distinguish stacked particles reliably or recover 3D shape.

### Larger studies

Use one folder of single-plane TIFFs per synthesis. After first launch, from the unpacked folder:

```sh
.venv/bin/python tools/tem_series.py /path/to/fields /path/to/new-results --batch A01
```

The output directory must not exist. The command fits once, processes one image at a time and writes particles.csv, fields.csv, run.json and transparent per-field PNG outlines. A failed field is logged, processing continues and the command returns a nonzero status. Review failures before pooling. Use --labels labels.json --reference reference.tif --target 0 for the first painted class. Keep the reference outside the study folder. The folder reader uses embedded calibration, not sidecar files or Studio overrides. Use --nm-per-px only when the same verified square-pixel scale applies to every image. It overrides all embedded scales.

Preview limits: 16 megapixels per plane, 25 fields and 48 megapixels combined in interactive pooling, 25,000 retained objects per interactive run or per field in the folder tool. Folder processing does not provide resumable jobs or pooled inference. Its three-field smoke test is not a throughput benchmark.

## What the benchmark proves

Run `.venv/bin/python tools/benchmark_colloids.py`. Training seeds 0 to 11 and test seeds 101 to 103 share the same simulator. After the default size and border filters, a match requires intersection over union above 0.5 for an individual object. Mask IoU compares the foreground unions. ECD error is relative to the matched mask, not to the intended continuous geometric shape.

| Synthetic field | Matched / truth | Retained | Mask IoU | Median absolute relative ECD error |
| --- | ---: | ---: | ---: | ---: |
| 01 | 118 / 118 | 118 | 0.98746 | 0.369% |
| 02 | 111 / 111 | 111 | 0.98167 | 0.566% |
| 03 | 118 / 118 | 118 | 0.98871 | 0.313% |

The pooled demo D50 is 11.037 nm at 0.4 nm/px. Digits are for regression checks, not a claim of experimental precision. The simulations exclude significant overlap and do not reproduce real support films, contamination, diffraction contrast, beam damage or instrument drift. There is no measured accuracy on perovskite TEM data yet.

## Product strategy | Earn the first lab's trust

Aim to shorten the time from an acquisition folder to a reviewed, repeatable result. Start with colloidal TEM, where every saved correction can improve the next analysis. Win on independently measured time and error, not feature count.

### Competitive benchmarks

- [Fiji Trainable Weka Segmentation](https://imagej.net/plugins/tws/) is a reference for learning from user annotations. Compare time to mark a field, correct segmentation and transfer labels to a different session. Proposed advantage: select a figure point and recover the original crop, label version, measurement and exclusion rationale.
- [Gwyddion grain analysis](https://gwyddion.net/documentation/user-guide-en/grain-analysis.html) is a reference for masks and grain distributions. Compare identical masks, pixel calibration and perimeter conventions before judging differences. Proposed advantage: a metric dictionary and side-by-side effect of levelling or boundary choices.
- [Thermo Fisher Avizo](https://www.thermofisher.com/us/en/home/electron-microscopy/products/software-em-3d-vis/avizo-software.html) is a reference for automated QA/QC. Compare repeat runs, review time and recovery from partial failures. Proposed advantage: inspectable local recipes and portable data without requiring a specialist to rerun a study.
- [Published colloidal synthesis work](https://arxiv.org/html/2412.10838) points to [Sophon](https://github.com/Sharpiless/Nanocrystals-TEM-segmentation). Evaluate it separately only after confirming weight availability, use and redistribution rights, normalization and training overlap. No third-party weights are included here.

### Proposed development order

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
