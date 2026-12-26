# Nanoveris Studio: positioning, comparison and how to make it count

Written for the project owner. Facts about other products are linked to their own pages and were checked on 26 December 2026; statements about Nanoveris refer to this repository at version 2.1 beta and to [validation and limits](../VALIDATION.md). "Not found" in a table means the feature is not stated on the linked page. It does not mean the tool lacks it.

## Where it sits

Nanoveris Studio is a measurement workspace, not a general image editor and not a spectroscopy package. Its job is the path from an acquisition folder to a reviewed table with units, uncertainty and a record of how each number was made, for three instruments that one nanoscience lab normally analyses in three different programs.

It is a research preview: one developer, no external user yet, no validation on a laboratory instrument.

## Comparison

Only properties that the other projects state on their own pages are listed for them. Anything not listed should be checked against the current version of that tool rather than assumed absent. Prices that a vendor does not publish are reported as not published.

### General and scanning-probe tools

| | Licence | Built for | File formats | Learning from examples |
|---|---|---|---|---|
| Nanoveris Studio 2.1 beta | MIT | SEM, TEM and AFM measurements in one project | Vendor SEM TIFF; Gatan DM3 and DM4, FEI/TIA SER, Velox and Berkeley EMD, MRC; Gwyddion `.gwy`, Bruker Nanoscope, Asylum `.ibw`, Nanonis `.sxm`, ISO 28600 text `.spm`; TIFF. Each native reader is compared with an independent open-source reader ([counts](../VALIDATION.md#native-file-readers)) | Paint-and-train forest, bundled particle forest, ONNX path without bundled weights |
| ImageJ / Fiji | ImageJ public domain, Fiji GPL ([licensing](https://imagej.net/licensing/index)) | General scientific image analysis on Linux, macOS and Windows ([Fiji](https://imagej.net/software/fiji/)), with recorded macros ([macros](https://imagej.net/scripting/macro)) | Very wide, including Bio-Formats ([licensing page lists the stack](https://imagej.net/licensing/index)) | [Trainable Weka Segmentation](https://imagej.net/plugins/tws/) |
| ParticleSizer (NanoDefine) | ImageJ plugin ([ImageJ page](https://imagej.net/plugins/particlesizer)) | Particle sizing with local thresholding, under the NanoDefine menu ([ImageJ page](https://imagej.net/plugins/particlesizer)) | As ImageJ | Not found. Last release listed on the ImageJ page is 1.0.8 from February 2017; a later snapshot is on [GitHub](https://github.com/thorstenwagner/ij-particlesizer/releases) |
| Gwyddion | GPL ([licensing](https://gwyddion.net/documentation/user-guide-en/licensing.html)) | Scanning probe data on GNU/Linux, Windows and Mac OS X ([gwyddion.net](https://gwyddion.net/)) | A long list of SPM and profilometry formats, plus DM3 and DM4 ([file formats](https://gwyddion.net/documentation/user-guide-en/file-formats.html)) | Classical grain marking and statistics ([grain analysis](https://gwyddion.net/documentation/user-guide-en/grain-analysis.html)) |
| MountainsSPIP | Proprietary, five editions with optional modules, 30-day trial, price not published ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) | Any scanning probe microscope: particle analysis with more than 70 parameters, force curves, correlative overlays with SEM and optical images, PDF, Word and Excel reports ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) | More than 250 formats ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) | Machine learning for force-curve quality ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) |
| Bruker NanoScope Analysis | Described by the vendor as free offline software ([Bruker forum](http://nanoscaleworld.bruker-axs.com/nanoscaleworld/forums/t/812.aspx)); current terms not verified | Bruker AFM data | Not verified | Not verified |
| WSxM | Freeware for Windows ([Review of Scientific Instruments 2007](https://pubs.aip.org/aip/rsi/article/78/1/013705/349965)) | Scanning probe microscopy; current version 5.0 ([download](http://wsxm.eu/download.html)) | Many SPM formats, with a heuristic opener ([Review of Scientific Instruments 2007](https://pubs.aip.org/aip/rsi/article/78/1/013705/349965)) | Not found |
| TopoStats | GPL and LGPL, installed from PyPI ([README](https://github.com/AFM-SPM/TopoStats/blob/main/README.md)) | Batch processing of AFM scans with statistics ([README](https://github.com/AFM-SPM/TopoStats/blob/main/README.md)) | `.spm` by default ([README](https://github.com/AFM-SPM/TopoStats/blob/main/README.md)) | Not found |
| ilastik | GPL with a plugin exception ([licence](https://www.ilastik.org/license)) | Interactive pixel and object classification, tracking and counting ([about](https://www.ilastik.org/about)), also from the command line ([headless](https://www.ilastik.org/documentation/basics/headless)) | See project | Its core purpose ([about](https://www.ilastik.org/about)) |
| napari | BSD-3-Clause ([GitHub](https://github.com/napari/napari)) | Viewer for multi-dimensional images in Python ([napari](https://napari.org/stable/)) | Through plugins | Through plugins |
| MIPAR | Proprietary, quote on request, academic discount ([MIPAR](https://www.mipar.us/products-analysis-software.html), [academic](https://www.mipar.us/academic.html)) | No-code recipes and batch analysis for any image; a custom recipe and training come with each professional licence ([MIPAR](https://www.mipar.us/products-analysis-software.html)) | See vendor | Deep learning trainer extension ([MIPAR](https://www.mipar.us/products-analysis-software.html)) |

### Electron microscopy and lithography tools

| | Licence | Built for | File formats | Learning from examples |
|---|---|---|---|---|
| DigitalMicrograph | Proprietary, with a free offline configuration for 64-bit Windows ([Gatan](https://www.gatan.com/Software/Downloads/DigitalMicrograph_Free)) | TEM acquisition and analysis. EELS, EFTEM and EDS analysis licences are offered free until 28 February 2027; native and Python scripting ([Gatan](https://www.gatan.com/Software/Downloads/DigitalMicrograph_Free/DigitalMicrograph_Limited)) | Gatan native | See vendor |
| Avizo | Proprietary, price not published ([Thermo Fisher](https://www.thermofisher.com/us/en/home/electron-microscopy/products/software-em-3d-vis/avizo-software.html)) | Multi-dimensional microscopy and CT images, automated QA and QC workflows ([Thermo Fisher](https://www.thermofisher.com/us/en/home/electron-microscopy/products/software-em-3d-vis/avizo-software.html)) | See vendor | AI-driven segmentation ([Thermo Fisher](https://www.thermofisher.com/us/en/home/electron-microscopy/products/software-em-3d-vis/avizo-software.html)) |
| HyperSpy | GPL-3.0 ([GitHub](https://github.com/hyperspy/hyperspy)) | Multidimensional data such as spectrum images, in Python; EELS and EDS live in extension packages ([documentation](https://hyperspy.org/hyperspy-doc/current/)) | Through RosettaSciIO ([documentation](https://hyperspy.org/hyperspy-doc/current/)) | Not its purpose |
| GenISys ProSEM | Proprietary, price not published ([ProSEM](https://prosem.genisys-gmbh.com/)) | SEM metrology against the layout: image-to-layout registration, measurements defined on the design, LER and PSD, batch recipes, Python scripting, Windows and Linux ([features](https://prosem.genisys-gmbh.com/features.html)) | SEM images with GDS, DXF, OASIS and CIF layouts ([features](https://prosem.genisys-gmbh.com/features.html)) | Not found |
| CrysTBox | Free for educational and scientific use, no commercial use ([licence](https://www.fzu.cz/en/crystbox-license)) | Diffraction pattern and HRTEM analysis ([CrysTBox](https://www.fzu.cz/crystbox)) | See project | Not found |
| ImageDataExtractor 2.0 | MIT ([licence](https://github.com/by256/imagedataextractor/blob/master/LICENSE)) | Python library for nanoparticle EM images: segmentation with uncertainty, scale-bar reading, size distributions, figures from articles ([GitHub](https://github.com/by256/imagedataextractor)) | Image files and figure panels | A trained segmentation network ([J. Chem. Inf. Model. 2021](https://pubs.acs.org/doi/10.1021/acs.jcim.0c01455)) |
| Segment Anything pipelines | Research code; SAM-EM is Apache-2.0 ([GitHub](https://github.com/JamaliLab/SAM-EM)) | Zero-shot nanoparticle segmentation and sizing ([Nanomaterials 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12736136/), [Scientific Reports 2025](https://www.nature.com/articles/s41598-025-86327-x)); particle tracking in liquid-phase TEM ([SAM-EM](https://arxiv.org/html/2501.03153)) | Image files | A pre-trained foundation model |

### Review, record, design comparison and published numbers

| | Reviewer edits stored with the result | Record of processing | Comparison with a lithography design | Accuracy numbers published with the tool |
|---|---|---|---|---|
| Nanoveris Studio 2.1 beta | Yes: reject, cut and join are stored and replayed | Hash-chained log that can be verified | DXF overlay with per-shape deviation; checked on synthetic cases only | Yes: object F1 0.72 and 0.52 on held-out public sets ([validation](../VALIDATION.md)) |
| ImageJ / Fiji | Not found | Recorded macros ([macros](https://imagej.net/scripting/macro)) | Not found | Depends on the plugin |
| Gwyddion | Not found | Operation log saved in the `.gwy` file ([logging](https://gwyddion.net/documentation/user-guide-en/logging.html)) | Not found | Not found |
| GenISys ProSEM | Not found | Batch recipes ([features](https://prosem.genisys-gmbh.com/features.html)) | Yes, its core purpose, with GDS, DXF, OASIS and CIF ([features](https://prosem.genisys-gmbh.com/features.html)) | Not found |
| MIPAR | Not found | Recipes ([MIPAR](https://www.mipar.us/products-analysis-software.html)) | Not found | Not found |
| Segment Anything pipelines | Not found | Scripts | Not found | Yes, in the papers: a size error of 3 to 5 percent is reported for supported nanoparticles ([Nanomaterials 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12736136/)) |

What Nanoveris adds on top of measuring, which you should compare with your current tool:

- Accuracy on held-out public micrographs is shipped with the software, with the tool to repeat it and the cases where it fails.
- Reviewer corrections (reject, cut, join) are stored with the result and replayed.
- Every analysis and import is written to a hash-chained log that can be verified. Other tools also keep a record (a Gwyddion operation log, an ImageJ macro); the difference is the chain and the stored corrections.
- Measured dimensions are compared with the lithography design (DXF), shape by shape. A commercial product, ProSEM, does this far more completely.
- Derived device quantities carry the propagated uncertainty of the image measurements.

### Particle sizing: the same fields in ImageJ

The classical ImageJ route (threshold, fill holes, watershed, Analyze Particles) was run from a macro on the same public fields as the Nanoveris default and scored by the same code ([method, all rows and the command to repeat it](../VALIDATION.md#the-same-fields-in-imagej)). Three recipes were written down before any ImageJ result was seen and were not tuned per image.

| Set | Program | Object F1 | Objects reported (annotated) | Error of the median diameter per field | Seconds per field |
|---|---|---:|---:|---:|---:|
| Gold TEM, 24 fields | Nanoveris default | 0.72 | 914 (1,109) | 4.4 % | 3.8 |
| | ImageJ, three fixed recipes | 0.42 to 0.49 | 2,252 to 2,699 | 35 to 40 % | 1.1 to 2.3 |
| Literature panels (EMPS), 99 | Nanoveris default | 0.52 | 2,419 (2,534) | 13.6 % | 0.24 |
| | ImageJ, three fixed recipes | 0.37 to 0.46 | 4,328 to 5,845 | 44 to 69 % | 0.05 to 0.08 |

What this supports and what it does not:

- With nothing set by the user, the Nanoveris default gives a median diameter much closer to the annotation, because it reports about as many objects as there are, while the fixed ImageJ recipes report about twice as many.
- ImageJ finds more of the annotated particles (recall 0.73 to 0.75 against 0.66 on gold) and computes two to five times faster per field. Nanoveris is not faster at computing.
- A size filter set by an experienced ImageJ user removes part of the difference. Filters applied to the ImageJ output afterwards, chosen with hindsight, bring the three recipes to F1 0.55 to 0.56 on gold and to 0.52 on the literature panels, which equals the Nanoveris default there. On gold 0.72 against at most 0.56 remains; the surplus objects come with the binary watershed, which is also what gives ImageJ its higher recall.
- Not tested: trained plugins (Trainable Weka Segmentation, StarDist, Cellpose) and a user who tunes each image. Each can be expected to beat a fixed recipe, and published deep-learning pipelines beat both programs on such images.
- Nobody was timed. The case for saving time is fewer manual steps per field, one table per synthesis and a stored record of the corrections; a recorded ImageJ macro removes most of the repetition in ImageJ as well. Whether a laboratory saves time has to be measured on its own images.

### Step terraces: Gwyddion already measures them

Gwyddion has a terrace tool (Data Process, Measure Features, Terraces). It detects step edges with a Gaussian step filter, segments the image into terraces interactively (threshold, edge broadening, minimum area, optional hand-drawn mask), fits a polynomial background with a separate height for every terrace, and then fits one common step height with integer levels and reports its least-squares error. A survey repeats the fit over polynomial degrees and edge broadenings to show how much the answer depends on those choices ([Gwyddion user guide](http://gwyddion.net/documentation/user-guide-en/feature-measurement.html)). The method comes from a metrology paper on silicon steps for calibrating scanning probe microscopes ([Garnæs et al., Metrologia 2020](https://doi.org/10.1088/1681-7575/ab9ad3)).

The Nanoveris terrace mode fits the same kind of model, a smooth background plus integer levels times one step height, and is not a better algorithm. It differs in how it is used:

- No parameters to set. Levelling, scan-line alignment and the margin left out around step edges are chosen by the program, and the record states what was chosen.
- It prints no step height when the levels are not resolved or the answer moves by more than 10 % with the background model, the half of the field or the scan-line alignment, and gives the reason. The cases it reports and refuses are published ([generated scans](../VALIDATION.md#step-terraces-what-the-measurement-tolerates), [published scans](../VALIDATION.md#step-terraces-on-published-scans)).
- The uncertainty it states includes those model choices, not only pixel noise. On published scans the pixel-noise standard error alone was about ten times too small.
- It was run on 46 published AFM and STM scans against independent estimates. On the first 23 the first run went wrong on 6, and the faults and the repairs are written down next to the results. The other 23 were held back until after the repairs, with every estimate written down before the tool ran: 8 step heights reported, none far from its estimate, 15 refused, two of them scans that a person can measure ([held-back scans](../VALIDATION.md#step-terraces-on-scans-held-back-from-development)). All eight reported held-back scans are STM frames.
- The flake mode went the same way. Its first version failed on published scans and was rewritten; on 18 published flake and film-edge scans it now reports 9 heights, 7 inside the range of an independent estimate and 2 just above it, and refuses 9 ([flake scans](../VALIDATION.md#flake-layers-on-published-scans)). No open raw tapping-mode scan of a graphene or MoS2 flake of one to three layers on SiO2 was found, and the four monolayer WS2 scans in the set were refused as too rough, so counting few layers is untested on real data.
- A folder of scans becomes one table with one row per scan, with settings, software version and file hashes (`tools/afm_series.py`).

The two programs have not been run on the same scans, so there is no claim here that the numbers agree or that either is more accurate. For a calibration, for a surface that needs a mask, or for a scan that Nanoveris refuses, use Gwyddion.

### Honest reading

Advantages that are real today:

1. One project, three instruments, one record. A device group can keep the SEM width, the AFM thickness and the derived resistivity in one place with propagated uncertainty. We did not find this in the open tools compared here.
2. Evidence shipped with the software. The validation tool, the held-out results and the known failures are in the repository. A user can repeat the benchmark on their own images in one command.
3. Review as part of the measurement. Reject, cut and join are stored with the result and replayed, so a corrected distribution is still reproducible.
4. Workflows written for specific nanoscience questions: nanocrystal size and shape with shape classes and intervals, superlattice order, phase matching against perovskite and quantum-dot cells, unit-cell terraces and miscut, flake layer counting, domain periods, lithographic dimensions against a design.
5. A permissive licence. MIT allows inclusion in closed software; GPL requires derived programs to be distributed under the GPL as well.

Where the others are plainly ahead:

1. Format coverage. Gwyddion and Bio-Formats read almost everything, and MountainsSPIP states more than 250 formats ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)). Nanoveris reads nine native formats (single images and height channels only; spectra, stacks and force curves are refused with a reason) and relies on export for the rest.
2. Breadth and depth of algorithms: tip deconvolution, force curves, EELS and EDS quantification, 3D, tracking, tomography, diffraction indexing.
3. Trust. ImageJ and Gwyddion have long citation records and large communities; Gwyddion development is supported by the Department of Nanometrology of the Czech Metrology Institute and had two releases in December 2026 ([gwyddion.net](https://gwyddion.net/)). Nanoveris has one author and no external user yet.
4. Detection on hard images. Object F1 of 0.72 on gold and 0.52 on mixed literature panels means a third to a half of particles need the reviewer. Nanoveris has no deep-learning detector yet. Published work already uses one: a segmentation model trained on 1.2 million nanocrystals ([arXiv 2412.10838](https://arxiv.org/html/2412.10838)), and zero-shot Segment Anything pipelines that report a size error of 3 to 5 percent ([Nanomaterials 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12736136/)) and better results than a classical ImageJ pipeline ([Scientific Reports 2025](https://www.nature.com/articles/s41598-025-86327-x)).
5. Design-based metrology. ProSEM reads GDS, OASIS and CIF as well as DXF, defines measurements on the layout and can control the SEM ([ProSEM features](https://prosem.genisys-gmbh.com/features.html)). The Nanoveris design comparison reads DXF only and has been checked on synthetic cases only.
6. Support, signed installers and a release history. Commercial vendors bundle training and a custom recipe with the licence ([MIPAR](https://www.mipar.us/products-analysis-software.html)).

The defensible claim is therefore narrow: an open tool for nanocrystal size statistics from TEM in which the reviewer's corrections are recorded and the result can be replayed and audited, with its benchmark and failures published. It is not a replacement for Gwyddion, DigitalMicrograph or ProSEM, and "best" is not a word this version can support.

## What would make it the best tool for this niche

1. Win one workflow completely before widening. Colloidal nanocrystal sizing with review is the closest. The target is a measured result: for example, half the hands-on time of the lab's current method at equal or lower size bias on the lab's own annotated fields.
2. Add a deep-learning detector through the existing ONNX path, with weights whose licence allows redistribution, and report it in the same benchmark table next to a Segment Anything pipeline.
3. Compare each native reader with the vendor software on the pilot labs' own files (pixel size, units, orientation, a few pixel values), and add the formats a pilot lab still needs (Park, NT-MDT, spectrum images).
4. Keep publishing failures. A benchmark page that shows where the tool breaks is unusual and is the main reason a careful scientist would trust it.
5. Make the first hour easy: signed installers, the manual, three demo datasets and a two-minute screen recording. Code signing is available free of charge to open-source projects through [SignPath Foundation](https://signpath.org/).
6. Keep the three-instrument record as the differentiator: every derived quantity (resistivity, current density, layer count, areal density) traceable to the images and settings behind it.
7. Validate the design comparison on a real lithography test pattern, against a manual measurement.
8. Finish the head-to-head. Fixed ImageJ recipes on the same public fields are done and published with what speaks for ImageJ ([the same fields in ImageJ](../VALIDATION.md#the-same-fields-in-imagej)). Still missing before any wider comparative claim: trained ImageJ plugins and a Segment Anything pipeline in the same table, Gwyddion's terrace tool on the same scans, a measured hands-on time, and a second laboratory repeating it.

## How users will find it

1. **A citable release first.** Enable the repository in Zenodo before publishing the release; each GitHub release then receives a DOI ([GitHub documentation](https://docs.github.com/en/repositories/archiving-a-github-repository/referencing-and-citing-content), [Zenodo](https://help.zenodo.org/docs/vcs/enable-repository/)). `CITATION.cff` makes GitHub show a "Cite this repository" button once it is in the root of the default branch ([GitHub documentation](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-citation-files)). The repository currently has one early pre-release under the old name and no DOI.
2. **Project page.** `docs/index.html` in this repository is a ready page. GitHub Pages publishes from a branch and a folder that exist on that branch ([GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)). The `docs/` folder is not on `main` until this branch is merged, so merge first, then choose Settings, Pages, "Deploy from a branch", branch `main`, folder `/docs`. It is not published until you do this. Add a canonical link and a schema.org [SoftwareApplication](https://schema.org/SoftwareApplication) block with the DOI once the address is final. A custom domain is optional ([GitHub custom domains](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/about-custom-domains-and-github-pages)).
3. **A software paper, later.** The Journal of Open Source Software charges no fee ([JOSS](https://joss.theoj.org/about)) and reviews the software itself. It requires more than six months of public development history before submission, with activity across that period, evidence of research use, and for a single-author project several signals at once: releases or a changelog, tests and CI, documentation, a CONTRIBUTING file and a support statement ([JOSS submitting](https://joss.readthedocs.io/en/latest/submitting.html)). The paper is 750 to 1750 words with the sections Summary, Statement of need, State of the field, Software design, Research impact statement and AI usage disclosure ([JOSS paper format](https://joss.readthedocs.io/en/latest/paper.html)). This repository became public in December 2026, so a submission is not possible before June 2027. The draft in `paper/` still lacks the Software design and Research impact sections. SoftwareX is an alternative with a 3000-word limit, its own template and a declaration of generative AI use ([SoftwareX guide](https://www.sciencedirect.com/journal/softwarex/publish/guide-for-authors)) and an article publishing charge of USD 1460 ([SoftwareX open access](https://www.sciencedirect.com/journal/softwarex/publish/open-access-options)). The Journal of Open Research Software charges GBP 824 for a software metapaper and accepts waiver requests ([JORS](https://openresearchsoftware.metajnl.com/about/submissions)).
4. **Registries.** Add an entry to the [Research Software Directory](https://research-software-directory.org/documentation/users/adding-software/) of the Netherlands eScience Center, which takes institutional or ORCID sign-in ([access](https://research-software-directory.org/documentation/users/getting-access/)), and publish the Python package on PyPI with Trusted Publishing so `pip install` works ([Python packaging guide](https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/)). A conda-forge recipe can follow from the PyPI package ([conda-forge](https://conda-forge.org/docs/maintainer/adding_pkgs/)).
5. **Where the users already are.** One post with one figure in the [image.sc announcements](https://forum.image.sc/c/announcements/10) category once there are numbers from a laboratory, a short talk at a university Code Cafe ([UG Digital Competence Centre](https://www.rug.nl/digital-competence-centre/calendar/2027/code-cafe-08-04-2027?lang=en)), a poster at a microscopy meeting such as the Dutch Microscopy Days ([Euro-BioImaging report on the 2026 edition](https://www.eurobioimaging.eu/news/dutch-microscopy-days-2026-brings-together-light-and-electron-microscopy-communities/)), and a link from the groups' own software pages once they use it.
6. **Search terms.** Repository description, topics and the page title should contain the words people type: TEM particle size analysis, nanocrystal size distribution, AFM step height, SEM critical dimension, perovskite nanocrystals. The repository description still describes an SEM-only tool and there are no topics yet.
7. **Name.** Before printing the name anywhere permanent, search the EUIPO and Benelux trademark registers for "Nanoveris" in software classes. A company with a similar name, Nanoverse Technologies, works in metrology ([CB Insights](https://www.cbinsights.com/company/nanoverse-technologies)).

The step that matters most is not on this list: one laboratory that uses the tool on its own images and lets the numbers be published.

## How to make it count

### Academic credit and CV

1. A tagged release with a DOI gives a citable object within a day.
2. A JOSS or SoftwareX paper gives a peer-reviewed first-author publication, subject to the conditions above. The FAIR principles for research software describe what reviewers and funders now expect ([Scientific Data 2022](https://www.nature.com/articles/s41597-022-01710-x)).
3. A method paper is stronger than a software paper: "validated, reviewable size statistics for beam-sensitive perovskite nanocrystals" with one group's data and their co-authorship. That needs the lab validation that is still open. Ultramicroscopy, for example, publishes articles and rapid communications on new methods and tools in microscopy ([guide for authors](https://www.sciencedirect.com/journal/ultramicroscopy/publish/guide-for-authors)).
4. Being cited in the groups' papers when they use it. Ask for a citation of the DOI in the methods section rather than an acknowledgement. The README and the manual already ask for it.
5. On a CV, state measurable facts: instruments covered, tests, public benchmark, number of external users, DOI. For an employer in metrology the relevant points are design-versus-measurement comparison, uncertainty budgets and validation discipline. State the status as it is: research preview, public benchmark numbers, no external users until there are some.
6. Funding and prizes for research software exist but are limited. The NWO Open Science Fund supported open tools with up to 50,000 euros per project; its page shows 2023 as the last call ([NWO](https://www.nwo.nl/en/researchprogrammes/open-science/open-science-fund)). The eScience Center ran a fellowship in 2026 with 40 hours of engineering support and 2,000 euros ([eScience Center](https://www.esciencecenter.nl/calls-for-proposals/call-for-research-software-sustainability-fellows-rssf-2026/)). The University of Groningen Open Research Award accepts case studies from staff, PhD students and Master's students ([UG Open Research Award](https://www.rug.nl/research/openscience/open-research-award/submission-guidelines?lang=en)). Larger applications normally go through a staff member.

### Money

Realistic options, in order of fit for a one-person open-source scientific tool:

| Model | How it works | Fit |
|---|---|---|
| Stay open, earn through services | Paid installation, training, custom workflows and validation for a lab or company | Good. Small, immediate, compatible with academic credit |
| Sponsorship | [GitHub Sponsors](https://docs.github.com/en/sponsors/getting-started-with-github-sponsors/about-github-sponsors) takes no fee on sponsorships from personal accounts; a fiscal host such as Open Source Collective takes 10 percent ([fees](https://docs.oscollective.org/how-it-works/fees)) | Low income, zero friction |
| Open core | The measurement core stays MIT; a paid edition adds signed installers, managed updates, multi-user server, compliance documents and priority support | Plausible later. Needs users first |
| Dual licensing | Possible while there is a single copyright holder: later versions can be offered under another licence as well. Versions already published under MIT stay MIT. Outside contributions without a contributor agreement remove this freedom | Decide before accepting outside code |
| Sale or licence to an instrument or software vendor | A vendor adopts a workflow. Under MIT a vendor may already use the code without paying, so what can be sold is support or time | Unlikely before there is a user base and a publication |

The market for paid microscopy analysis software is real: commercial packages are sold in tiered editions with modules ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) and with bundled training ([MIPAR](https://www.mipar.us/products-analysis-software.html)). What labs pay for there is support, validation and convenience, not algorithms. The open tools in the comparison are funded by institutions and grants rather than sales: Gwyddion by a metrology institute ([gwyddion.net](https://gwyddion.net/)), ImageJ and Fiji by research grants ([ImageJ funding](https://imagej.net/contribute/funding)), ilastik by a laboratory and grants ([ilastik](https://www.ilastik.org/about)), napari by a foundation grant and a fiscal sponsor ([napari funding](https://napari.org/stable/community/funding.html)). For this project the credible order is: users, citation, then services.

### Check before earning anything

1. Ownership. Universities apply different rules to staff and to students. The University of Groningen regulations make the university title-holder of software resulting from the activities of staff, and extend this to students who take part in a university research study ([UG IP regulations](https://www.rug.nl/about-ug/organization/rules-and-regulations/general/0204-regulations-intellectual-propertyrights-ug-umcg-eng.pdf)). The national guideline says a student is in principle entitled to what they developed independently, unless a transfer was signed ([guideline addendum](https://www.universiteitenvannederland.nl/files/publications/Addendum%20Richtsnoer%20IER%20en%20studenten-%20Eng.pdf)). The university advises making agreements before a project starts ([UG intellectual property](https://www.rug.nl/society-business/doing-research-together/ipbd/patent-policy?lang=en)). Anyone who writes or extends this software inside a university should ask the IP office in writing who owns it, before a group adopts it or a thesis builds on it.
2. Contracts and funding agreements can contain their own clauses on outside work.
3. If a group contributes data, annotations or code, agree on authorship and licence first.
4. Public datasets used for validation carry their own terms. The two used here allow reuse with attribution; several others found during this work are non-commercial and were not used.
5. The MIT licence does not settle ownership. It lets anyone use the published versions; it does not decide who may license future ones.
