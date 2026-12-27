# Nanoveris Studio (SEMLab)

An open-source measurement workspace for SEM, TEM and AFM images. It runs on your own computer, reads the instrument calibration, keeps physical units next to every value and records how each number was produced. **Original files are never modified.**

| For | Start here |
|---|---|
| A first measurement | [Laboratory manual](docs/MANUAL.md) |
| What has been tested, on which data | [Validation and limits](VALIDATION.md) |
| Modes for colloidal nanocrystals, oxide films, 2D materials and devices | [Microscopy modes](MICROSCOPY_MODES.md) |
| How it compares with ImageJ, Gwyddion and commercial packages | [Positioning](docs/POSITIONING.md) |
| Brand, Mac preview and roadmap | [Nanoveris overview](NANOVERIS.md) |

**Status: research preview.** On held-out public micrographs the default particle detector reaches an object F1 of 0.72 (gold nanoparticles in TEM) and 0.52 (mixed literature panels); outlines must be reviewed, and the review desk is built for that. Nothing has been validated on your instrument until you do it.

The app is a FastAPI backend with a React front end, and opens with synthetic demo images whose true sizes are known (`backend/demo/truth.json`).

## Install the research beta
For Windows x64, use **Nanoveris-Studio-Setup.exe** from a passing [Windows build](https://github.com/AROleszkiewicz/SEMLab/actions/workflows/check.yml). Sign in to GitHub, choose the run, download Nanoveris-Studio-Setup from Artifacts and extract it. This is an unsigned test build, not a public release, so Windows shows a warning before it starts. Start it from the desktop or Start menu. Open an image with Ctrl+O, drop files on the window, or use Windows **Open with → Nanoveris Studio**. No Python, command window or external browser is needed.

Press **W** and select **SEM**, **TEM** or **AFM**. See the [three worked examples](MICROSCOPY_MODES.md), [workbench instructions](USER_GUIDE.md#10-sem-workbench-w), [validation limits](VALIDATION.md) and [remaining work](ROADMAP.md). Always check calibration, reference standards and masks before interpreting a measurement. This build does not certify materials or implement all vendor formats.

## Start
- **Windows, nothing installed**: unzip `Nanoveris-Studio-<version>-windows.zip` (artifact Nanoveris-Studio-Windows-portable), double-click `Nanoveris.bat`. This package also holds the command-line tools for whole folders.
- **macOS:** with Python 3.11+ installed, double-click `Nanoveris.command` in Finder. If macOS refuses to open a downloaded script, run `sh Nanoveris.command` in Terminal from the unpacked folder.
- **Linux or Windows source checkout:** use `sh start-semlab.sh` (Linux) or double-click `start-semlab.bat` (Windows). Use Python 3.11+. Source launchers install dependencies on first use and when requirements change.
- **Everyday use:** keep the launcher window open. If the browser doesn't open automatically, copy the address printed there. Close the launcher to stop Nanoveris Studio. On Windows, create a shortcut to the launcher rather than moving it.
- **In a browser tab, nothing installed:** the [browser edition](web/README.md) runs the same engine inside the page, so images are not uploaded. It is slower, keeps nothing between visits and has the limits listed there. Build it with `make web` and put the `web-dist/` folder on any web host. A hosted copy runs at [nanoveris-studio.pplx.app](https://nanoveris-studio.pplx.app); it is updated by hand, so compare its [build.json](https://nanoveris-studio.pplx.app/build.json) with the release you cite.
- **For colleagues / a lab server**: see [SHARING.md](SHARING.md).

Then: [USER_GUIDE.md](USER_GUIDE.md) (how to do each task), [CHANGELOG.md](CHANGELOG.md) (what changed),
`/changes.html` in the running app (every change with a live check against your copy).

## What it does
- **Import**: TIFFs from ZEISS, Thermo Fisher/FEI, TESCAN, JEOL, Hitachi or plain; TEM files (Gatan `.dm3`/`.dm4`, FEI/TIA `.ser`, Velox and Berkeley `.emd`, `.mrc`) and AFM and STM files (Gwyddion `.gwy`, Bruker Nanoscope, Asylum `.ibw`, Nanonis `.sxm`, ISO 28600 text `.spm`) with their calibration, each reader [compared with an independent one](VALIDATION.md#native-file-readers); vendor metadata files; EDS element maps; DXF designs; saved `.semlab` projects; TIFF stacks (projection with drift correction) and colour, PNG or JPEG pictures. Calibration from the file, or set by hand / from the scale bar.
- **Measure**: features (widths, lengths, pitch, roughness), distance, angle, line/polyline/radial profiles with Gaussian, edge, line-width, **multi-step (every line and gap)** and linear fits, particles, area ROI, film thickness, LER/LWR, counter.
- **Analyse**: FFT periods, PSD, ACF, orientation, threshold with morphology, grains, drift/registration, EDS overlays, filters (Gaussian, median, unsharp, CLAHE, background, band-pass, notch), side-by-side view.
- **Process**: build a chain of steps with a live preview and save the result as a new image: crop, rotate, bin, scan-line correction, background flattening, denoising (Gaussian, median, non-local means, total variation), deconvolution, contrast, thresholding and image arithmetic. Every new file records its parent and all steps.
- **Segment**: paint examples and train a random forest to label every pixel; it reports held-out accuracy, and a class can be saved as a mask.
- **Materials**: grain size (intercept, planimetric count, G number) and fibre or nanowire diameter.
- **Check**: image quality before measuring; pixel size against a certified grating, with its uncertainty carried into later lengths.
- **Automate**: save steps as a recipe and run it on a folder without the browser (`backend/cli.py`). Whole folders from the command line: `tools/tem_series.py` for a nanocrystal synthesis campaign and `tools/afm_series.py` for AFM step terraces or flake layers, both resumable and with a record of settings and file hashes ([manual](docs/MANUAL.md)).
- **Compare**: DXF overlay with automatic alignment (rotation, mirror, optional scale), per-shape deviations, merged areas; image series comparison; rule-based anomaly flags with ranked causes; batch runs of recorded steps.
- **Report**: CSV of every result, PDF report with plots, fits, metadata and methods, image copies with a burned-in scale bar, `.semlab` project files.
- **Organise**: folders, tags, notes, stars, search, sort, rename, Trash.

Uncertainties are 1σ fit or measurement errors. Pixel-size uncertainty is added (as a separate budget) once you apply a calibration check; SEM edge bloom is not included.

## Recipes on the command line
    cd backend
    python cli.py recipe.json path/to/images -o results.csv
    python cli.py recipe.json path/to/images -o results.csv --save-processed processed/

Save the recipe in the Batch tab. `--files` adds a folder with a DXF, reference image or element maps that the steps need. Manual pixel sizes set in the app are not known to the command line; it uses the calibration in the files.

## Python for laboratories
See [installable Python tools](PYTHON_TOOLS.md) for batch recipes, a folder watcher, NeXus replay with a local review log, large stage-positioned OME-Zarr mosaics and optional ONNX inference. These command-line extras are separate from the desktop app. No trained weights are bundled.

## Develop
    pip install -r backend/requirements.txt -r backend/requirements-dev.txt
    npm install
    make check        # ruff, bundle (esbuild), pytest: must pass before every commit
    make run          # http://127.0.0.1:8000
    make qa URL=http://127.0.0.1:8000   # browser flows (Playwright)
    make web          # browser edition into web-dist/ (static files)
    make web-check    # the test suite inside the browser engine

- Tools are plugins: [PLUGINS.md](PLUGINS.md). Plans in [ROADMAP.md](ROADMAP.md), assumptions in [DECISIONS.md](DECISIONS.md).
- Windows portable package: `python tools/build_windows.py --version 2.0-beta`. For desktop builds, extract the inner folder as `runtime/` (containing python/ and app/), run `npm ci` with Node 24, then `npm run installer`. Packages exclude local samples and workspace storage. Never build from a previously used runtime.
- `tools/make_demo.py` regenerates the demo images. Your own starter images can go in `backend/samples/` (git-ignored); tests that need private samples skip when they are missing.
- `backend/bench.py` times the catalogue with many large TIFFs.

## Scope and limits
Most tools measure a grayscale plane (8/16-bit, float). Use the dedicated stack controls for series. No general 3D reconstruction or volume rendering, and SEM grey levels are not heights. Measure sizes on originals where possible. Grain size follows the ASTM E112 relations but is not a certified E112/E1382 test. Quality limits are rules of thumb, and edge blur is an upper limit, not the microscope's resolution. Trained segmentation uses a reduced copy above 2 MP unless native tiles are enabled. DXF: closed shapes, blocks expanded, up to 200 000 shapes. Anomaly causes are rule-based suggestions, not a trained diagnostic model. Lab-server mode has no HTTPS of its own (use a reverse proxy).

## Get it
Source and releases: https://github.com/AROleszkiewicz/SEMLab. No release has been published yet: Windows packages are build artifacts of the [check workflow](https://github.com/AROleszkiewicz/SEMLab/actions/workflows/check.yml) until the first tagged [release](https://github.com/AROleszkiewicz/SEMLab/releases).

## Example data
[examples/](examples/) holds an EBL design (DXF, layers 11 and 12) to try the design comparison with.

## Cite
See [CITATION.cff](CITATION.cff). A draft software paper is in [paper/](paper/paper.md).

## License
MIT, see [LICENSE](LICENSE). The bundled DejaVu fonts in `backend/fonts/` keep their own free license ([DejaVu-LICENSE.txt](backend/fonts/DejaVu-LICENSE.txt)).
