# SEMLab Python tools

The Windows installer does not require these tools. This separate package is for researchers using scripts, local batch jobs and reproducible analyses. Use a fresh Python 3.11+ environment. Nothing is published to PyPI.

## Install and check

In the extracted wheel folder, run:

    python -m pip install ./semlab_microscopy-2.0.0b1-py3-none-any.whl
    semlab --help

From the source checkout use `python -m pip install .` instead. For optional OME-Zarr and ONNX commands use `python -m pip install ".[mosaic,models]"` from source, or `python -m pip install "zarr>=3.1,<4" "onnxruntime>=1.20"` after installing the wheel. Use a dedicated environment: the original engine uses top-level module imports.

- `semlab` starts the browser workspace with its own data folder at ~/.semlab. Do not confuse that with the Windows desktop or source workspace.
- `semlab-batch recipe.json images -o results.csv` runs a saved recipe. CLI measurements read file calibration, not manual corrections from a separate desktop workspace.
- `semlab-watch recipe.json incoming results` waits for stable TIFFs in a separate input folder. Stop with Ctrl+C.

Example in Python, replacing the input path with a real-space image whose pixels are known to be 0.025 nm:

    import semlab
    image = semlab.open("z_tem_lattice.tif")
    result = image.run("lattice", dx=0.025, dy=0.025)
    print(result["value"], result["unit"], result["provenance"])

## Reproduce a measurement

Use the Workbench to export a .nxs measurement. Keep the original and any additional input TIFFs beside one another under their original names. Only open trusted HDF5 files. For example:

    semlab-review step.nxs z_afm_step.tif --log review.jsonl

Checks input hashes and the raw plane, recalculates the measurement and checks recorded values, units, statistics and rows (relative tolerance 10⁻⁶, absolute tolerance 10⁻⁸). AFM also checks corrected heights and lateral axes. Returns 0 if matched, 1 for numerical disagreement, and an error for invalid inputs. The optional local log appends one JSON event per completed comparison, including a suggested next check. It is not tamper-proof. The tool cannot verify identity or prove that a calibration is correct. Supported: AFM, lattice/grid, diffraction rings, stereo, powder counts and phase fractions. Replaying external text spectra from a hash alone is not possible.

## Stage mosaics for large scans

Use prealigned numerical grayscale single-plane TIFFs, each up to 16 MP, beside a UTF-8 CSV. Specify integer top-left pixel coordinates, not motor positions in micrometres. Ensure equal orientation, offsets, physical scale and consistent detector response before combining fields. For example:

    file,x,y
    first.tif,0,0
    second.tif,1900,0
    third.tif,0,1900
    fourth.tif,1900,1900

    semlab-mosaic tiles.csv sample.ome.zarr --dx 2 --dy 2

The two scales are nm/px. This creates a new local [OME-NGFF 0.4](https://ngff.openmicroscopy.org/specifications/0.4/index.html) Zarr v2 pyramid for external viewers. No upload or image registration is performed. The 1 gigapixel cap is a safety bound, not a tested throughput promise. Level 0 stores float32 values, overlap means and NaN for missing coverage. The separate coverage array counts contributions. Group attributes include source hashes and RMS disagreement against previously accumulated overlaps. Lower levels average finite samples in 2×2 blocks; measure only on level 0. Unequal raw ranges and stage drift will produce artefacts. Inspect boundaries and retain raw originals.

## Prompted model inference

Use only trusted, self-contained ONNX files from your lab. No weights are included or fetched. This interface is deliberately narrow: one float32 [1,3,tile,tile] input containing intensity (1st–99th percentile clipping), positive disks and negative disks, one [1,1,tile,tile] output of foreground probabilities. It does not accept arbitrary SAM encoders, logits or multichannel outputs. Use CPU-compatible models trained for this exact contract.

    semlab-segment field.tif model.onnx mask.tif --prompts marks.json --tile 512 --halo 32

Example marks.json:

    [{"x":90,"y":160,"label":"positive","radius":5},{"x":170,"y":180,"label":"negative"}]

This is not the brush-training JSON format. Prompt coordinates are integer pixels from top left. Context is zero-padded, then the halo discarded. Set the halo to cover the model's receptive field. The new 0/255 TIFF records hashes, normalization, threshold and prompts. Original calibration is not propagated. Validate manually with Workbench → Compare reference mask, including untouched fields and seams.

## Reproduce the checks

Install the wheel and optional dependencies, plus `onnx` for model generation. Run the following from outside the source directory, replacing REPO with the repository path:

    python REPO/tools/test_model.py
    python REPO/tools/test_review.py
    python REPO/tools/test_mosaic.py
    python REPO/tools/test_mosaic.py 2000

The last test writes 100 synthetic tiles and a 20,000 × 20,000 seven-level pyramid to temporary disk. Allow several GB of free storage. One Linux run matched all 400 million full-resolution pixels with zero overlap residuals; peak process RSS was 228,588 KiB. The small run is sufficient for routine CI. The ONNX test uses a temporary foreground-prompt selector across a four-tile seam. Neither test establishes model accuracy or performance on a real stage.
