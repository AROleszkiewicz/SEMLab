---
title: 'Nanoveris Studio: a reviewable measurement workspace for SEM, TEM and AFM images'
tags:
  - Python
  - electron microscopy
  - atomic force microscopy
  - nanocrystals
  - metrology
authors:
  - name: Aurelia Oleszkiewicz
    orcid: 0000-0000-0000-0000
    affiliation: 1
affiliations:
  - name: (to be completed by the author)
    index: 1
date: 26 December 2026
bibliography: paper.bib
---

<!--
DRAFT, not submitted. Before submitting:
1. Replace the ORCID and affiliation.
2. Read the current JOSS scope and paper requirements (https://joss.readthedocs.io/en/latest/submitting.html and
   https://joss.readthedocs.io/en/latest/paper.html). The paper should be 750 to 1750 words and needs an AI usage disclosure.
3. Complete the AI usage disclosure truthfully. Only the author can assert what she reviewed and verified.
4. Add the lab validation and at least one external user; reviewers ask whether a colleague has installed and used the software.
-->

# Summary

Nanoveris Studio is an open-source desktop workspace that turns scanning electron (SEM), transmission electron (TEM) and atomic force microscope (AFM) images into calibrated measurements with a record of how each number was produced. It reads the instrument calibration, keeps physical units with every value and never modifies the original file. It measures critical dimensions and compares them with a lithography design, sizes and classifies colloidal nanocrystals over many fields, quantifies superlattice order, ranks candidate crystal phases from lattice spacings, and measures step terraces, flake layers and domain periods on scanning-probe data. A reviewer can reject, cut and join detected objects; these corrections are stored with the result and replayed. Every analysis is written to a hash-chained log.

# Statement of need

A nanoscience laboratory typically analyses its SEM, TEM and AFM images in different programs: ImageJ and Fiji [@schneider2012; @schindelin2012] for general images, Gwyddion [@necas2012] for scanning-probe data, and vendor software at the microscope. Each is powerful, but a derived quantity such as the resistivity of a patterned film combines a width from SEM, a thickness from AFM and an electrical measurement, and the link between the images, the settings and the final number is usually kept by hand. Size distributions of colloidal nanocrystals are a second case: hundreds of particles per synthesis are outlined manually or with a threshold whose failures are corrected without a record.

Nanoveris Studio addresses the step between acquisition and a reported table. Its contribution is not a new segmentation algorithm but a workflow in which (i) calibration and units are carried from the file to the result, (ii) automatic detection is followed by recorded human review, (iii) uncertainty is propagated into derived quantities, and (iv) the accuracy of the detectors on public, hand-annotated micrographs is shipped with the software together with the tool to repeat the test on a laboratory's own images.

# State of the field

Trainable Weka Segmentation [@arganda2017] and ilastik [@berg2019] provide interactive learning from user annotations; Gwyddion provides grain marking and statistics for height data; HyperSpy [@hyperspy] handles multidimensional spectroscopic data. Deep-learning detectors trained on electron micrographs have been published for particle segmentation [@yildirim2021]. Nanoveris Studio does not replace these tools. It reads Gatan DigitalMicrograph and Gwyddion files so that data prepared elsewhere can be measured and recorded in one project, and it exposes an ONNX interface for external models.

# Functionality

- Import of vendor SEM TIFF files, TEM files (Gatan DM3 and DM4, FEI/TIA SER, Velox and Berkeley EMD, MRC) and AFM files (Gwyddion `.gwy`, Bruker Nanoscope, Asylum `.ibw`) with calibration, each reader cross-checked against an independent open-source reader on public sample files.
- SEM: line and gap widths, edge roughness, pitch, particles, grains, comparison with a DXF design, calibration check against a grating with the uncertainty carried forward.
- TEM: nanocrystal size and shape over pooled fields with shape classes and field-bootstrap intervals, assembly order (pair correlation and bond-orientational order), lattice spacings from the Fourier transform, ring diffraction, and phase candidates from measured spacings.
- AFM: step height, roughness, islands, unit-cell terraces and miscut, flake layer counting, domain period and wall density.
- Device geometry: sheet resistance, resistivity and current density with propagated uncertainty.
- Review desk, audit log, recipes, batch and campaign runners, CSV, JSON, PDF and NeXus-style export.

# Validation

Particle detection was scored on two held-out public sets: 24 annotated bright-field TEM fields of gold nanoparticles [@stewart_psdi] and the test split of the EMPS dataset of published micrographs [@yildirim2021]. With the default settings, object-level F1 is 0.72 and 0.52 respectively, and the per-field median diameter differs from the manual annotation by 4.4% and 13.6%. An earlier detector trained only on simulated fields reached F1 0.19 on the gold set although it matched every simulated particle, which motivated the benchmark. The default was selected after these results were seen, so they are optimistic for new data. No accuracy has yet been measured on a user laboratory's own instrument. The complete table, the known failures and the remaining requirements are in `VALIDATION.md`.

# AI usage disclosure

(To be completed by the author.) Generative AI tools were used extensively in writing the code, tests, documentation and this draft. State the tools and versions, where they were used, and confirm which parts were reviewed, tested and verified by the author.

# Acknowledgements

(To be completed.)

# References
