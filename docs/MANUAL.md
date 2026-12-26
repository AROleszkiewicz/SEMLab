# Nanoveris Studio laboratory manual

A working guide for the first week. For every tool see the [user guide](../USER_GUIDE.md); for what has and has not been validated see [validation and limits](../VALIDATION.md).

## 1. Install and start

| System | Steps |
|---|---|
| Windows | Download `SEMLab-Setup.exe` from a passing [Windows build](https://github.com/AROleszkiewicz/SEMLab/actions/workflows/check.yml), run it, start Nanoveris from the Start menu. The build is unsigned: Windows SmartScreen asks for confirmation. |
| macOS | Install Python 3.11 or newer, unzip the preview, double-click `Nanoveris.command`. If macOS blocks the downloaded script, open Terminal, type `sh ` followed by a space, drag `Nanoveris.command` into the window and press Return; alternatively allow it under System Settings, Privacy & Security, Open Anyway. The first start installs about 700 MB of dependencies into a private `.venv` folder inside the unpacked folder and takes one to three minutes. Python 3.9 as shipped with macOS is too old: install Python 3.11 or newer from python.org. |
| Linux | `sh start-semlab.sh` in the unpacked folder. |

The app runs on your computer and opens in the browser. No image leaves the machine. Original files are never changed: Nanoveris works on copies in its workspace folder.

## 2. Import

Drag files onto the window or press **Import files**.

| Instrument | Formats | Notes |
|---|---|---|
| SEM | TIFF from ZEISS, Thermo Fisher/FEI, TESCAN, JEOL, Hitachi, plus sidecar metadata | Pixel size is read from the file. |
| TEM | Gatan DM3 and DM4, TIFF | A DM file becomes a calibrated copy named after the source; the source name and SHA-256 are recorded. Diffraction patterns keep their reciprocal scale as text and are never given a real-space pixel size. |
| AFM, MFM | Gwyddion `.gwy`, TIFF with numerical heights | Every channel becomes its own image. Heights are converted to nanometres. For Bruker, Asylum, Park or NT-MDT files, open in Gwyddion and save as `.gwy`. |

Always compare the pixel size shown under the image name with the acquisition software for the first file of a new instrument.

## 3. Measure nanocrystal size and shape (TEM)

1. Select one to 25 fields of one synthesis in the file list.
2. Press **W**, choose **TEM**, then **Nanocrystal size & shape**.
3. Keep the default detector for a first pass. Choose **Forest v2** for clean bright-field images of dark particles on a light film. Set **Particles are** to brighter for HAADF-STEM.
4. **Run analysis.** The result shows D10, D50, D90, mean, standard deviation, CV, aspect ratio, roundness, rectangularity and the share of cubes, spheres, faceted particles and rods.
5. Open **Review desk** in the result window. Reject false objects, cut merged particles with a line, join fragments of one particle. **Apply and recompute** repeats the measurement with your edits. The edits are stored with the result and are replayed on export.
6. Download the particle table (CSV), the measurement record (JSON) or NeXus.

Intervals on D50 and CV appear with three or more fields. They resample whole fields, so they describe field-to-field variation in one grid, not synthesis-to-synthesis reproducibility.

What is measured is the projected outline. A cube lying on a face gives its edge length as the short box side; the equivalent-circle diameter of a cube is 1.128 times its edge.

## 4. Measure a synthesis campaign from the command line

One folder of images, one row per synthesis:

```sh
python tools/tem_series.py images/ results/ --manifest manifest.csv --trend temperature_C
```

`manifest.csv`:

```csv
file,synthesis,temperature_C,ligand_ratio
A01_*.dm3,A01,140,1.0
A02_*.dm3,A02,160,1.0
```

The run writes `particles.csv`, `fields.csv`, `syntheses.csv` (with every manifest column), `trend.svg`, one outline PNG per field and `run.json` with the settings and file hashes. If it stops, start it again with `--resume`: fields already measured from an unchanged file are skipped. A different setting with `--resume` is refused, so one table never mixes two methods.

## 5. Superlattices and phases (TEM)

- **Nanocrystal assembly order**: centre-to-centre spacing, surface gap, pair correlation g(r), and the bond-orientational order ψ4 and ψ6. A field is called square or hexagonal only when the mean order is above 0.5; a dispersed drop-cast field reports no dominant order.
- **Phase match from d-spacings**: measure spacings with **HRTEM lattice** or **SAED rings** first, then open this mode. The spacings are filled in. Candidates (CsPbBr3 orthorhombic and cubic, CsPbCl3, CsPbI3, Cs4PbBr6, CsPb2Br5, PbS, PbSe, CdSe, InP, Au, SrTiO3, or your own cell) are ranked by how many spacings they explain within tolerance. Several perovskite phases share spacings: the result says so when two candidates fit equally.

## 6. Oxide surfaces and layered materials (AFM)

- **Step terraces**: on a vicinal SrTiO3 or similar substrate, reports the step height, the number of unit cells per step, mean terrace width and the miscut angle. Use it to confirm single-termination, unit-cell-stepped substrates before growth and to check step-flow growth afterwards.
- **Flake layers**: for exfoliated or grown flakes, reports each plateau height, its layer number and area. Tapping-mode AFM often overestimates the first layer on oxide; set the first-layer offset from a flake of known thickness.
- **Film step**, **roughness**, **islands and pits**, **trace and retrace**: see the user guide.

Tick **I verified numerical heights and units** only after checking that the file holds heights, not a rendered picture.

## 7. Magnetic and ferroelectric domains (MFM, PFM, Lorentz TEM)

**Domain pattern** reports the dominant period from the power spectrum, the bright fraction, mean widths along X and Y and the wall density. MFM phase contrast is a stray-field gradient, not magnetisation; the period and wall density are geometric quantities that do not depend on that distinction, the fractions do.

## 8. Device geometry for transport (SEM, AFM)

Measure the channel width and the voltage-probe spacing on the image, then enter them with their uncertainties in **Device geometry for transport**. With a four-probe resistance, film thickness or current it returns the number of squares, sheet resistance, resistivity and current density, each with propagated uncertainty. The uncertainty of a resistivity is usually dominated by the lithographic width, which is why it is measured rather than taken from the design.

## 9. Records

- Every result has a **Measurement record** with the input hash, settings, software version and its position in the audit trail.
- Under **Measurement record**, **Verify audit chain** checks the hash chain and **Download audit trail (JSONL)** saves the full log.
- Replay a NeXus export with `semlab-review` ([Python tools](../PYTHON_TOOLS.md)) to confirm that a result can be reproduced numerically.

## 10. Before you publish a number

1. Calibration checked on this instrument and magnification.
2. Outlines reviewed for every field.
3. Number of particles and fields stated. As a working rule, use several hundred particles from at least three fields for a size distribution; the interval on D50 shows whether that was enough.
4. Detector, settings and software version stated (they are in the measurement record).
5. For a new sample type or microscope, annotate about 20 complete fields (label images from napari, ilastik, Cellpose or ImageJ, or black-and-white masks) and run `python tools/validate_lab.py --images fields/ --masks annotations/ --out lab-validation`. Quote the resulting F1 and size bias with your distribution.

## Cite

See [CITATION.cff](../CITATION.cff). Until a release with a DOI exists, cite the repository URL and the commit.
