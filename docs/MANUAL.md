# Nanoveris Studio laboratory manual

A working guide for the first week. For every tool see the [user guide](../USER_GUIDE.md); for what has and has not been validated see [validation and limits](../VALIDATION.md).

## 1. Install and start

| System | Steps |
|---|---|
| Windows | Open a passing [Windows build](https://github.com/AROleszkiewicz/SEMLab/actions/workflows/check.yml) and download the artifact `Nanoveris-Studio-Setup` (installer `Nanoveris-Studio-Setup.exe`, no Python needed) or `Nanoveris-Studio-Windows-portable` (unzip anywhere, double-click `Nanoveris.bat`; this one also contains the command-line tools). Start **Nanoveris Studio** from the Start menu. The build is unsigned: Windows SmartScreen asks for confirmation. Downloading build artifacts needs a GitHub login until a release is published. |
| macOS | Install Python 3.11 or newer, unzip the preview, double-click `Nanoveris.command`. If macOS blocks the downloaded script, open Terminal, type `sh ` followed by a space, drag `Nanoveris.command` into the window and press Return; alternatively allow it under System Settings, Privacy & Security, Open Anyway. The first start installs about 700 MB of dependencies into a private `.venv` folder inside the unpacked folder and takes one to three minutes. Python 3.9 as shipped with macOS is too old: install Python 3.11 or newer from python.org. |
| Linux | `sh start-semlab.sh` in the unpacked folder. |

The app runs on your computer and opens in the browser. No image leaves the machine. Original files are never changed: Nanoveris works on copies in its workspace folder.

## 2. Import

Drag files onto the window or press **Import files**. Several files can be dropped at once.

| Instrument | Formats | Notes |
|---|---|---|
| SEM | TIFF from ZEISS, Thermo Fisher/FEI, TESCAN, JEOL, Hitachi, plus sidecar metadata | Pixel size is read from the file. |
| TEM, STEM | Gatan `.dm3` and `.dm4`; FEI/TIA `.ser`; Thermo Fisher Velox `.emd` and Berkeley `.emd`; `.mrc` (MRC2014, single images); TIFF | The file becomes a calibrated copy named after the source; the source name and SHA-256 are recorded. A series gives its first image and the record says so. Diffraction patterns keep their reciprocal scale as text and are never given a real-space pixel size. An MRC file that states a pixel size of 0 or exactly 1 Å is treated as uncalibrated, because writers fill in those values when nothing is known. |
| AFM, MFM, PFM | Gwyddion `.gwy`; Bruker Nanoscope `.spm` and numbered files `.000` to `.999`; Asylum Research (Igor) `.ibw`; Nanonis `.sxm`; ISO 28600 text `.spm`; TIFF with numerical heights | Every image channel becomes its own image, named after the channel. Heights are converted to nanometres. For Park and NT-MDT files, force curves and spectroscopy volumes, open the file in Gwyddion and save as `.gwy`. |

Sizes:

- One file may be up to 300 MB.
- A frame of up to 4096 × 4096 pixels is analysed at full resolution.
- A larger frame in a microscope format (up to 67 megapixels, an 8k camera frame) is reduced by averaging blocks of N × N pixels. The copy is named `..._binN.tif`, its pixel size is multiplied by N, and the step is written to the import note, the processing log and the audit trail. A TIFF larger than 4096 × 4096 is refused: crop or bin it first.
- Pooled statistics accept up to 25 fields and 200 million pixels together (twelve 4096 × 4096 frames). For more, use the campaign tool in section 4, which has no such limit.

Not read: spectra and spectrum images, 4D-STEM data, stacks and volumes in MRC and Berkeley EMD files, complex images (Fourier transforms, DPC vectors), force curves, Nanoscope files older than version 4.3, and Park, NT-MDT, Omicron MATRIX, Anfatec and WSxM files (open those in Gwyddion and save as `.gwy`).

The readers were checked against open reference readers on public sample files; the counts are in [validation and limits](../VALIDATION.md). They were not compared with the vendor programs. Always compare the pixel size shown under the image name with the acquisition software for the first file of a new instrument.

## 3. Measure nanocrystal size and shape (TEM)

1. Select one to 25 fields of one synthesis in the file list.
2. Press **W**, choose **TEM**, then **Nanocrystal size & shape**.
3. Keep the default detector for a first pass. Choose **Forest v2** for clean bright-field images of dark particles on a light film; on a 4096 × 4096 frame it needs about 2.5 GB of memory and about a minute. Set **Particles are** to brighter for HAADF-STEM.
4. **Run analysis.** The result shows D10, D50, D90, mean, standard deviation, CV, aspect ratio, roundness, rectangularity and the share of cubes, spheres, faceted particles and rods.
5. Open **Review desk** in the result window. Reject false objects, cut merged particles with a line, join fragments of one particle. **Apply and recompute** repeats the measurement with your edits. The edits are stored with the result and are replayed on export.
6. Download the particle table (CSV), the measurement record (JSON) or NeXus (`.nxs`, with the pixels, settings, review edits and result).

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

In the Windows portable package the same tool runs with the bundled Python, from the unpacked folder:

```bat
python\python.exe app\tools\tem_series.py C:\data\images C:\data\results --manifest C:\data\manifest.csv --trend temperature_C
```

The tool reads the same microscope formats as the app (`.dm3`, `.dm4`, `.ser`, `.emd`, `.mrc`, TIFF).

The run writes `particles.csv`, `fields.csv`, `syntheses.csv` (with every manifest column), `trend.svg`, one outline PNG per field and `run.json` with the settings and file hashes. If it stops, start it again with `--resume`: fields already measured from an unchanged file are skipped. A different setting with `--resume` is refused, so one table never mixes two methods.

## 5. Superlattices and phases (TEM)

- **Nanocrystal assembly order**: centre-to-centre spacing, surface gap, pair correlation g(r), and the bond-orientational order ψ4 and ψ6. A field is called square or hexagonal only when the mean order is above 0.5; a dispersed drop-cast field reports no dominant order.
- **Phase match from d-spacings**: measure spacings with **HRTEM lattice** or **SAED rings** first, then open this mode. The spacings are filled in. Candidates (CsPbBr3 orthorhombic and cubic, CsPbCl3, CsPbI3, Cs4PbBr6, CsPb2Br5, PbS, PbSe, CdSe, InP, Au, SrTiO3, or your own cell) are ranked by how many spacings they explain within tolerance. Several perovskite phases share spacings: the result says so when two candidates fit equally.

## 6. Oxide surfaces and layered materials (AFM)

- **Step terraces**: on a vicinal SrTiO3 or similar substrate, reports the step height with its uncertainty within the scan, the number of unit cells per step, mean terrace width, the miscut angle and one row per terrace level (height, spacing to the level below, area, roughness). Use it to confirm single-termination, unit-cell-stepped substrates before growth and to check step-flow growth afterwards.
  - Enter the expected step, from the list or your own value. The step is searched from 0.4 to 2.6 times that value, so half-unit-cell steps are found and reported in expected units.
  - **Double steps**: levels that lie 1.8 to 2.2 expected steps apart are read as two steps. The reported step height is half that spacing, **Steps between neighbouring levels** is 2, and a caution says so, because heights alone cannot tell a double step from two single steps with a level in between that is too small to count.
  - Tilt and scanner bow are taken from the terraces themselves, not from a plane through the whole image. Pixels next to a step edge are left out of the level heights; how many is found from the data and reported as **Edge margin**.
  - **Scan lines**: the default measures the lines as recorded. Aligned lines are tried only when the baseline of the lines wanders by more than 5 % of the expected step and by more than pixel noise explains. Both ways are then measured in full; the one whose heights bunch better is reported and the other number is given in the method note. When the two step heights differ by more than 2 % and bunch about equally well, nothing is reported and the alignment is yours to choose. A step edge that runs along a scan line cannot be told from a line offset and is removed with it, so scan with the steps across the fast axis.
  - **Streaks**: scan lines that sit far worse on their levels than the typical line, as after a tip change, are left out of the final fit, up to a quarter of the lines. The count is reported as **Scan lines left out as streaks**.
  - No step height is reported when the levels are not resolved: pixel noise above roughly half a step, a background that is not a tilt plus a bow, terraces only a few pixels wide, or level spacings that disagree with each other. The message says which, and what to change in the scan. A caution in the method note means the number is indicative only.
  - **Step height uncertainty within this scan** combines the standard error for independent pixel noise, the change of the step height when the background is fitted as a cubic instead of a bow, the largest difference to the step height of the left, right, upper or lower half of the field, when they disagree beyond the search grid, the difference between the period that bunches the heights and the fit of the level heights, and the standard error of the mean spacing between neighbouring levels (their standard deviation over the square root of their number). On real scans the model terms and the level spacings dominate, and the pixel-noise standard error alone is roughly ten times too small. A caution appears above 3 %. No step height is reported when the terms without the level spacings exceed 10 %, or when the level spacings alone leave the mean uncertain by more than 5 %: the message gives the numbers and suggests measuring one edge with the film step mode.
  - What the uncertainty does not cover: the Z calibration of the scanner, creep, and the difference between trace and retrace, which reached 3 % on public scans. Measure a step standard with the same settings before quoting a step height, and compare trace with retrace.
  - **Half steps and other spacings**: a step between 0.45 and 0.55 of the expected one is reported with a caution that it is close to one half: either the surface has half steps (half unit cells, mixed terminations) or the expected step entered is twice the true one. Any other step more than 10 % away from the expected one carries a caution as well.
- **Flake layers**: for exfoliated or grown flakes and membranes on a substrate. Reports the height of every plateau above the substrate, its scatter, area and layer number, and the dominant flake height as the headline.
  - Plateaus are found from the height histogram without the layer thickness; the layer number is (height minus first-layer offset) divided by the layer spacing, rounded. Tapping-mode AFM often overestimates the first layer on oxide; set the first-layer offset from a flake of known thickness and confirm with Raman, optical contrast or a folded edge.
  - **Substrate**: the default takes the lowest plateau that covers at least 10 % of the field, otherwise the largest plateau. Choose **Lowest plateau** or **Plateau with the largest area** when that is wrong; a caution appears when the level taken as the substrate is less than half as large as a level above it, and when levels lie below it.
  - **Scan lines**: the default measures the flake height twice, with the lines as recorded and with aligned lines, because a scan that was aligned before saving hides its offsets. When the two agree, one is reported and the other is given in the method note. When they differ, the one confirmed by the height taken within single scan lines (flake pixels minus substrate pixels of the same line, where offsets cancel) is reported; if that does not settle it, nothing is reported and both numbers are given. A flake edge that runs along whole scan lines is removed by aligning: scan with the fast axis across the flake edge, or choose **Leave as recorded**.
  - **Background**: tilt and bow come first from the most common local slope, then from a curved background fitted to the substrate alone when the substrate reaches across the field, else from the tilt and bow that all plateaus share. **Flake height change with a plane background** shows how much the height depends on that choice, and **Substrate level between parts of the field** shows what the background left behind.
  - Nothing is reported when only one level is found, when the surface is rougher than half a layer, or when the material forms no plateau (particles, slopes). A run of three or more levels closer together than three times their own scatter is flagged as one uneven or tilted flake top. Every caution means the number is indicative only.
  - A 512 × 512 scan takes 1 to 4 s, a 2048 × 2048 scan about 20 s.
- **Film step**, **roughness**, **islands and pits**, **trace and retrace**: see the user guide.

Tick **I verified numerical heights and units** only after checking that the file holds heights, not a rendered picture.

### A folder of scans from the command line

```sh
python tools/afm_series.py scans/ results/ --mode terraces --unit 0.3905
python tools/afm_series.py scans/ results/ --mode flakes --unit 0.335 --offset 0.4
```

In the Windows portable package: `python\python.exe app\tools\afm_series.py C:\data\scans C:\data\results --mode terraces --unit 0.3905`.

The tool reads Gwyddion, Bruker Nanoscope, Asylum, Nanonis `.sxm` and ISO 28600 text `.spm` files with their own pixel size and heights; a TIFF needs `--dx` and `--dz`. For flakes, `--substrate auto|lowest|largest` and `--rows auto|median|none` set the substrate level and the scan-line alignment described above. It measures the channel named height, else ZSensor, else topography. `--channel` picks another one by a part of its name, and the channel that was measured is a column of the table. Giving `--unit` is your statement that the files hold numerical heights.

The run writes `scans.csv` (one row per scan: step height with its uncertainty within the scan in `step_u_pm`, the steps per level, terrace width and miscut, the number of streak lines left out, every caution, or flake height, layer count, coverage, substrate share and the height taken line by line, or the reason why nothing is reported), `levels.csv` (one row per terrace level or plateau), a level map per scan and `run.json` with the settings, the software version and the hash of every file. A scan whose levels are not resolved is listed as `refused` with the reason: that is a result, not an error. `--resume` continues a stopped run and refuses a changed setting, so one table never mixes two procedures.

What the terrace measurement tolerates is listed in [validation and limits](../VALIDATION.md#step-terraces-what-the-measurement-tolerates); `python tools/validate_terraces.py` repeats those cases on your own computer.

## 7. Magnetic and ferroelectric domains (MFM, PFM, Lorentz TEM)

**Domain pattern** reports the dominant period from the power spectrum, the bright fraction, mean widths along X and Y and the wall density. MFM phase contrast is a stray-field gradient, not magnetisation; the period and wall density are geometric quantities that do not depend on that distinction, the fractions do.

## 8. Device geometry for transport (SEM, AFM)

Measure the channel width and the voltage-probe spacing on the image, then enter them with their uncertainties in **Device geometry for transport**. With a four-probe resistance, film thickness or current it returns the number of squares, sheet resistance, resistivity and current density, each with propagated uncertainty. The uncertainty of a resistivity is usually dominated by the lithographic width, which is why it is measured rather than taken from the design.

## 9. Records

- Every result has a **Measurement record** with the input hash, settings, software version and its position in the audit trail.
- Under **Measurement record**, **Verify audit chain** checks the hash chain and **Download audit trail (JSONL)** saves the full log.
- Every mode in this manual exports NeXus. Replay an export with `semlab-review` ([Python tools](../PYTHON_TOOLS.md)) to confirm that a result can be reproduced numerically from the stored pixels and settings; review edits are replayed too.
- The audit trail is tamper-evident, not tamper-proof: a changed or removed entry breaks the chain, but someone with access to the workspace folder can delete the whole log. Nanoveris does not provide user accounts or electronic signatures.

## 10. Before you publish a number

1. Calibration checked on this instrument and magnification.
2. Outlines reviewed for every field.
3. Number of particles and fields stated. As a working rule, use several hundred particles from at least three fields for a size distribution; the interval on D50 shows whether that was enough.
4. Detector, settings and software version stated (they are in the measurement record).
5. For a new sample type or microscope, annotate about 20 complete fields (label images from napari, ilastik, Cellpose or ImageJ, or black-and-white masks) and run `python tools/validate_lab.py --images fields/ --masks annotations/ --out lab-validation`. Quote the resulting F1 and size bias with your distribution.

## Cite

See [CITATION.cff](../CITATION.cff). Until a release with a DOI exists, cite the repository URL and the commit.
