# SEMLab

An open-source analysis workspace for scanning electron microscope (SEM) images: a Gwyddion/ImageJ-style toolset with
physical units from the instrument calibration, design (DXF) comparison, anomaly screening and reports. It runs on your
computer in the browser (FastAPI backend, React front end). **Original files are never modified**: SEMLab works on copies.

## Start
- **Windows, nothing installed**: unzip `SEMLab-<version>-windows.zip`, double-click `SEMLab.bat`.
- **With Python 3.10+**: `start-semlab.bat` (Windows) or `./start-semlab.sh` (macOS/Linux). The first start installs the requirements into `.venv`.
- **For colleagues / a lab server**: see [SHARING.md](SHARING.md).

Then: [USER_GUIDE.md](USER_GUIDE.md) (how to do each task), [CHANGELOG.md](CHANGELOG.md) (what changed),
`/changes.html` in the running app (every change with a live check against your copy).

## What it does
- **Import**: TIFFs from ZEISS, Thermo Fisher/FEI, TESCAN, JEOL, Hitachi or plain; vendor metadata files; EDS element maps; DXF designs; saved `.semlab` projects. Calibration from the file, or set by hand / from the scale bar.
- **Measure**: features (widths, lengths, pitch, roughness), distance, angle, line/polyline/radial profiles with Gaussian, edge, line-width, **multi-step (every line and gap)** and linear fits, particles, area ROI, film thickness, LER/LWR, counter.
- **Analyse**: FFT periods, PSD, ACF, orientation, threshold with morphology, grains, drift/registration, EDS overlays, filters (Gaussian, median, unsharp, CLAHE, background, band-pass, notch), side-by-side view.
- **Compare**: DXF overlay with automatic alignment (rotation, mirror, optional scale), per-shape deviations, merged areas; image series comparison; rule-based anomaly flags with ranked causes; batch runs of recorded steps.
- **Report**: CSV of every result, PDF report with plots, fits, metadata and methods, image copies with a burned-in scale bar, `.semlab` project files.
- **Organise**: folders, tags, notes, stars, search, sort, rename, Trash.

Uncertainties are 1σ fit or measurement errors; pixel-size calibration and SEM edge bloom are not included unless stated.

## Develop
    pip install -r backend/requirements.txt -r backend/requirements-dev.txt
    npm install
    make check        # ruff, bundle (esbuild), pytest: must pass before every commit
    make run          # http://127.0.0.1:8000
    make qa URL=http://127.0.0.1:8000   # browser flows (Playwright)

- Tools are plugins: [PLUGINS.md](PLUGINS.md). Plans in [ROADMAP.md](ROADMAP.md), assumptions in [DECISIONS.md](DECISIONS.md).
- Windows package: `python tools/build_windows.py --version 1.0`.
- `backend/bench.py` times the catalogue with many large TIFFs.

## Scope and limits
Single grayscale TIFF planes (8/16-bit, float); multi-frame stacks are not opened. DXF closed shapes (polylines, circles); block references are not expanded. Anomaly causes are a rule-based assistant with cited priors, not a trained diagnostic model. Lab-server mode has no HTTPS of its own (use a reverse proxy).

## Get it
Source and releases: https://github.com/AROleszkiewicz/SEMLab. The Windows package (`SEMLab-<version>-windows.zip`) is attached to each [release](https://github.com/AROleszkiewicz/SEMLab/releases).

## Example data
[examples/](examples/) holds an EBL design (DXF, layers 11 and 12) to try the design comparison with.

## License
MIT, see [LICENSE](LICENSE). The bundled DejaVu fonts in `backend/fonts/` keep their own free license ([DejaVu-LICENSE.txt](backend/fonts/DejaVu-LICENSE.txt)).
