# SEMLab 1.2 validation and limits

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
- See [remaining milestones](ROADMAP.md#remaining-milestones-before-20) for capabilities not included. TEM and AFM are [proposed modes](MICROSCOPY_MODES.md), not readers or analysis engines in this build.
