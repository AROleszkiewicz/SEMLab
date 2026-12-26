# Nanoveris Studio: positioning, comparison and how to make it count

Written for the project owner. Facts about other products are linked to their own pages; statements about Nanoveris refer to this repository at version 2.1 beta and to [validation and limits](../VALIDATION.md).

## Where it sits

Nanoveris Studio is a measurement workspace, not a general image editor and not a spectroscopy package. Its job is the path from an acquisition folder to a reviewed table with units, uncertainty and a record of how each number was made, for three instruments that one nanoscience lab normally analyses in three different programs.

## Comparison

Only properties that the other projects state on their own pages are listed for them. Anything not listed should be checked against the current version of that tool rather than assumed absent.

| | Licence | Built for | File formats | Learning from examples |
|---|---|---|---|---|
| Nanoveris Studio 2.1 beta | MIT | SEM, TEM and AFM measurements in one project | Vendor SEM TIFF, Gatan DM3 and DM4, Gwyddion `.gwy`, TIFF | Paint-and-train forest, bundled particle forest, ONNX path without bundled weights |
| ImageJ / Fiji | ImageJ public domain, Fiji GPL ([licensing](https://imagej.net/licensing/index)) | General scientific image analysis | Very wide, including Bio-Formats ([licensing page lists the stack](https://imagej.net/licensing/index)) | [Trainable Weka Segmentation](https://imagej.net/plugins/tws/) |
| Gwyddion | GPL ([licensing](http://gwyddion.net/documentation/user-guide-en/licensing.html)) | Scanning probe data ([gwyddion.net](https://gwyddion.net/)) | A long list of SPM and profilometry formats, plus DM3 and DM4 ([file formats](https://gwyddion.net/documentation/user-guide-en/file-formats.html)) | Classical grain marking and statistics ([grain analysis](https://gwyddion.net/documentation/user-guide-en/grain-analysis.html)) |
| DigitalMicrograph | Proprietary, with a free offline configuration ([Gatan](https://www.gatan.com/Software/Downloads/DigitalMicrograph_Free)) | TEM acquisition and analysis, with EELS, EFTEM and EDS packages ([Gatan](https://www.gatan.com/Software/Downloads/DigitalMicrograph_Free/DigitalMicrograph_Limited)) | Gatan native | See vendor |
| MountainsSPIP | Proprietary, five editions with optional modules ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) | Any scanning probe microscope, correlative overlays with SEM and optical images, batch automation, PDF and Word reports ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) | See vendor | Machine learning for force curves; particle analysis in the Premium edition ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) |
| Avizo | Proprietary ([Wikipedia](https://en.wikipedia.org/wiki/Avizo_(software))) | Visualisation and analysis of materials imaging data ([Thermo Fisher](https://www.thermofisher.com/us/en/home/electron-microscopy/products/software-em-3d-vis/avizo-software.html)) | See vendor | See vendor |
| ilastik | GPL with a plugin exception ([licence](https://www.ilastik.org/license)) | Interactive pixel and object classification, tracking and counting ([about](https://www.ilastik.org/about)) | See project | Its core purpose ([about](https://www.ilastik.org/about)) |
| HyperSpy | GPLv3 ([Wikipedia](https://en.wikipedia.org/wiki/HyperSpy)) | Multidimensional data such as spectrum images, in Python ([Wikipedia](https://en.wikipedia.org/wiki/HyperSpy)) | Through RosettaSciIO | Not its purpose |

What Nanoveris adds on top of measuring, which you should compare with your current tool:

- Accuracy on held-out public micrographs is shipped with the software, with the tool to repeat it and the cases where it fails.
- Reviewer corrections (reject, cut, join) are stored with the result and replayed.
- Every analysis and import is written to a hash-chained log that can be verified.
- Measured dimensions are compared with the lithography design (DXF), shape by shape.
- Derived device quantities carry the propagated uncertainty of the image measurements.

### Honest reading

Advantages that are real today:

1. One project, three instruments, one record. A device group can keep the SEM width, the AFM thickness and the derived resistivity in one place with propagated uncertainty. In the other open tools this is a spreadsheet step.
2. Evidence shipped with the software. The validation tool, the held-out results and the known failures are in the repository. A user can repeat the benchmark on their own images in one command.
3. Review as part of the measurement. Reject, cut and join are stored with the result and replayed, so a corrected distribution is still reproducible.
4. Workflows written for specific nanoscience questions: nanocrystal size and shape with shape classes and intervals, superlattice order, phase matching against perovskite and quantum-dot cells, unit-cell terraces and miscut, flake layer counting, domain periods, lithographic dimensions against a design.
5. A permissive licence. MIT allows inclusion in closed software; GPL requires derived programs to be distributed under the GPL as well.

Where the others are plainly ahead:

1. Format coverage. Gwyddion and Bio-Formats read almost everything. Nanoveris reads a handful and relies on export for the rest.
2. Breadth and depth of algorithms: tip deconvolution, force curves, EELS and EDS quantification, 3D, tracking, tomography.
3. Trust. ImageJ and Gwyddion have long citation records and large communities; Gwyddion has been released since 2004 and is developed at the Czech Metrology Institute ([Wikipedia](https://en.wikipedia.org/wiki/Gwyddion_(software))). Nanoveris has one author and no external user yet.
4. Detection on hard images. Object F1 of 0.72 on gold and 0.52 on mixed literature panels means a third to a half of particles need the reviewer. Nanoveris has no deep-learning detector yet; published nanocrystal work already uses one ([arXiv 2412.10838](https://arxiv.org/html/2412.10838)).
5. Support, signed installers and a release history.

The defensible claim is therefore narrow: the fastest route from a folder of nanocrystal or device images to a reviewed, reproducible table, for labs that use more than one microscope. It is not a replacement for Gwyddion or DigitalMicrograph.

## What would make it the best tool for this niche

1. Win one workflow completely before widening. Colloidal nanocrystal sizing with review is the closest. The target is a measured result: for example, half the hands-on time of the lab's current method at equal or lower size bias on the lab's own annotated fields.
2. Add a deep-learning detector through the existing ONNX path, with weights whose licence allows redistribution, and report it in the same benchmark table.
3. Read what the pilot labs actually produce (EMD or SER for their TEM, the native format of their AFM) and compare each reader with the vendor software.
4. Keep publishing failures. A benchmark page that shows where the tool breaks is unusual and is the main reason a careful scientist would trust it.
5. Make the first hour easy: signed installers, the manual, three demo datasets and a two-minute screen recording.
6. Keep the three-instrument record as the differentiator: every derived quantity (resistivity, current density, layer count, areal density) traceable to the images and settings behind it.

## How users will find it

1. **Project page.** `docs/index.html` in this repository is a ready page. To publish it, choose Settings, Pages, "Deploy from a branch", branch `main`, folder `/docs` ([GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)). It is not published until you do this.
2. **A citable release.** Connect the repository to Zenodo; each GitHub release then receives a DOI ([GitHub documentation](https://docs.github.com/en/repositories/archiving-a-github-repository/referencing-and-citing-content)). `CITATION.cff` in the repository makes GitHub show a "Cite this repository" button.
3. **A software paper.** The Journal of Open Source Software reviews the software itself and asks for an open licence, an obvious research application, a short paper stored in the repository and evidence of substantial effort, with about three months of work as the stated minimum ([JOSS](https://joss.readthedocs.io/en/pre-2026-submission/submitting.html)). A draft is in `paper/`. SoftwareX is an alternative with a paper of up to 4,000 words ([SoftwareX](https://www.sciencedirect.com/science/journal/23527110)).
4. **Registries.** Add an entry to the [Research Software Directory](https://research-software-directory.org/documentation/users/adding-software/) of the Netherlands eScience Center, and publish the Python package on PyPI so `pip install` works.
5. **Where the users already are.** A short post with one figure on the microscopy mailing lists and forums the groups read, a poster or five-minute talk at an institute day, and a link from the groups' own software pages once they use it.
6. **Search terms.** Repository topics and the page title should contain the words people type: TEM particle size analysis, nanocrystal size distribution, AFM step height, SEM critical dimension, perovskite nanocrystals.
7. **Name.** Before printing the name anywhere permanent, search the EUIPO and Benelux trademark registers for "Nanoveris" in software classes and register the matching domain.

## How to make it count

### Academic credit and CV

1. A tagged release with a DOI gives a citable object within a day.
2. A JOSS or SoftwareX paper gives a peer-reviewed first-author publication. The FAIR principles for research software describe what reviewers and funders now expect ([Scientific Data 2022](https://www.nature.com/articles/s41597-022-01710-x)).
3. A method paper is stronger than a software paper: "validated, reviewable size statistics for beam-sensitive perovskite nanocrystals" with one group's data and their co-authorship. That needs the lab validation that is still open.
4. Being acknowledged or cited in the groups' papers when they use it. Ask for the citation in the README and the manual, which is already done.
5. On a CV, state measurable facts: instruments covered, tests, public benchmark, number of external users, DOI. For lithography and metrology employers the relevant points are design-versus-measurement comparison, uncertainty budgets and validation discipline.
6. Funding that pays for research software exists, for example the NWO Open Science Fund, which supports open platforms and tools ([NWO](https://www.nwo.nl/en/researchprogrammes/open-science/open-science-fund)). Such applications normally go through a staff member.

### Money

Realistic options, in order of fit for a one-person open-source scientific tool:

| Model | How it works | Fit |
|---|---|---|
| Stay open, earn through services | Paid installation, training, custom workflows and validation for a lab or company | Good. Small, immediate, compatible with academic credit |
| Sponsorship | [GitHub Sponsors](https://docs.github.com/en/sponsors/getting-started-with-github-sponsors/about-github-sponsors) or institutional support | Low income, zero friction |
| Open core | The measurement core stays MIT; a paid edition adds signed installers, managed updates, multi-user server, compliance documents and priority support | Plausible later. Needs users first |
| Dual licensing | Not available under MIT in a meaningful way; would need a licence change before outside contributions arrive | Decide early if wanted |
| Sale or licence to an instrument or software vendor | A vendor adopts a workflow | Unlikely before there is a user base and a publication |

The market for paid microscopy analysis software is real: commercial packages are sold in tiered editions with modules ([Digital Surf](https://www.digitalsurf.com/software-solutions/scanning-probe-microscopy/)) and with bundled training ([MIPAR](https://www.mipar.us/products-analysis-software.html)). What labs pay for there is support, validation and convenience, not algorithms. For this project the credible order is: users, citation, then services.

### Check before earning anything

1. Ownership. The University of Groningen applies an intellectual-property policy to work by its staff and has separate guidelines for students, and advises making agreements before a project starts ([UG intellectual property](https://www.rug.nl/society-business/doing-research-together/ipbd/patent-policy?lang=en)). Ask the IP and Business Development team in writing who owns software written outside a project or appointment, before a group adopts it or a thesis builds on it. The answer can differ for students and for employees.
2. Scholarship and internship agreements can contain their own clauses on outside work.
3. If a group contributes data, annotations or code, agree on authorship and licence first.
4. Public datasets used for validation carry their own terms. The two used here allow reuse with attribution; several others found during this work are non-commercial and were not used.
