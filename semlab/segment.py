"""Local CPU inference for trusted three-channel, single-mask ONNX models.

Inputs: a normalized grayscale plane, positive and negative point disks.
No models or weights are downloaded. Never run untrusted model files.
"""

import argparse
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
import tifffile


def predict(image, model, marks, threshold=0.5, tile=512, halo=32):
    import onnxruntime as ort

    if image.ndim != 2 or image.size > 4096 * 4096 or image.dtype.kind not in "uif" or not np.isfinite(image).all():
        raise ValueError("Use a finite single plane, at most 16 MP.")
    if not 0 <= threshold <= 1 or not 64 <= tile <= 2048 or not 0 <= halo <= tile // 4:
        raise ValueError("Use a threshold in [0,1], 64–2048 px tiles and a halo up to one quarter of a tile.")
    if not isinstance(marks, list) or len(marks) > 10000:
        raise ValueError("Expected a JSON list of up to 10,000 point labels.")
    h, w = image.shape
    hints = np.zeros((2, h, w), np.uint8)
    for mark in marks:
        if not isinstance(mark, dict) or mark.get("label") not in ("positive", "negative"):
            raise ValueError("Expected positive or negative labels.")
        x, y, r = mark.get("x"), mark.get("y"), mark.get("radius", 4)
        if not all(type(v) is int for v in [x, y, r]) or not (0 <= x < w and 0 <= y < h and 1 <= r <= 128):
            raise ValueError("Invalid point or radius.")
        cv2.circle(hints[int(mark["label"] == "negative")], (x, y), r, 1, -1)
    if np.any(hints[0] & hints[1]):
        raise ValueError("Positive and negative prompts overlap.")
    low, high = np.percentile(image, [1, 99])
    if not high > low:
        raise ValueError("No contrast in the 1st–99th percentile range.")
    norm = np.clip((image.astype(np.float32) - float(low)) / float(high - low), 0, 1)
    engine = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
    if len(engine.get_inputs()) != 1 or len(engine.get_outputs()) != 1:
        raise ValueError("Model needs one 3-channel image input and one foreground probability output.")
    param = engine.get_inputs()[0]
    if param.type != "tensor(float)" or len(param.shape) != 4 or any(isinstance(v, int) and v != s for v, s in zip(param.shape, [1, 3, tile, tile])):
        raise ValueError("Expected float32 NCHW input [1,3,tile,tile].")
    out = np.empty((h, w), np.uint8)
    stride = tile - 2 * halo
    for y in range(0, h, stride):
        for x in range(0, w, stride):
            top, left = max(y - halo, 0), max(x - halo, 0)
            bottom, right = min(h, y + stride + halo), min(w, x + stride + halo)
            sy, sx = halo - y + top, halo - x + left
            block = np.zeros((1, 3, tile, tile), np.float32)
            data = block[0, :, sy : sy + bottom - top, sx : sx + right - left]
            data[0] = norm[top:bottom, left:right]
            data[1:] = hints[:, top:bottom, left:right]
            prob = engine.run(None, {param.name: block})[0]
            if prob.shape != (1, 1, tile, tile) or not np.isfinite(prob).all() or prob.min() < 0 or prob.max() > 1:
                raise ValueError("Expected one [1,1,tile,tile] probability mask in [0,1].")
            out[y : y + stride, x : x + stride] = 255 * (prob[0, 0, halo : halo + min(stride, h - y), halo : halo + min(stride, w - x)] >= threshold)
    return out, [float(low), float(high)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("image", "model", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--prompts", type=Path)
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--tile", type=int, default=512)
    parser.add_argument("--halo", type=int, default=32)
    p = parser.parse_args()
    if p.output.exists() or p.output.suffix.lower() not in (".tif", ".tiff"):
        parser.error("Choose a new TIFF file.")
    with tifffile.TiffFile(p.image) as f:
        if len(f.pages) != 1 or len(f.pages[0].shape) != 2 or np.prod(f.pages[0].shape) > 4096 * 4096:
            parser.error("Use a single grayscale TIFF up to 16 MP.")
        raw = f.pages[0].asarray()
    marks = json.loads(p.prompts.read_text(encoding="utf8")) if p.prompts else []
    mask, limits = predict(raw, p.model, marks, p.threshold, p.tile, p.halo)

    def digest(path):
        with path.open("rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    report = dict(model_sha256=digest(p.model), image_sha256=digest(p.image), prompts=marks, threshold=p.threshold, tile=p.tile, halo=p.halo, percentile_limits=limits, engine="SEMLab CPU ONNX")
    with p.output.open("xb") as out:
        tifffile.imwrite(out, mask, metadata=None, description=json.dumps(report))
    print(json.dumps(report))
