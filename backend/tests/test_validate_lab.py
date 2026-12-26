"""A laboratory can score the detectors on its own annotated fields."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import validate_lab  # noqa: E402


def field(seed):
    rng = np.random.default_rng(seed)
    image, truth = np.full((240, 320), 200, 'uint8'), np.zeros((240, 320), np.int32)
    for n, (x, y) in enumerate([(x, y) for y in (50, 120, 190) for x in (50, 120, 190, 260)], 1):
        r = int(rng.integers(14, 22))
        cv2.circle(image, (x, y), r, 60, -1)
        cv2.circle(truth, (x, y), r, n, -1)
    return cv2.GaussianBlur(image, (0, 0), 1), truth


def test_label_and_binary_annotations_score_and_bad_fields_are_reported(tmp_path, capsys):
    images, masks = tmp_path / 'images', tmp_path / 'masks'
    images.mkdir()
    masks.mkdir()
    for i, style in enumerate(('labels', 'binary')):
        image, truth = field(i)
        cv2.imwrite(str(images / f'f{i}.png'), image)
        cv2.imwrite(str(masks / f'f{i}_mask.png'), truth.astype('uint8') if style == 'labels' else (truth > 0).astype('uint8') * 255)
    cv2.imwrite(str(images / 'wrong.png'), field(3)[0])
    cv2.imwrite(str(masks / 'wrong.png'), np.ones((10, 10), 'uint8'))
    cv2.imwrite(str(images / 'unannotated.png'), field(4)[0])
    assert validate_lab.main(['--images', str(images), '--masks', str(masks), '--out', str(tmp_path / 'out'), '--detectors', 'otsu+split']) == 1
    report = json.loads((tmp_path / 'out' / 'summary.json').read_text())
    r = report['detectors']['otsu+split']
    assert (r['fields'], r['truth'], r['matched']) == (2, 24, 24) and r['f1'] == 1 and abs(r['matched_ecd_bias_pct']) < 6
    assert len(report['skipped']) == 1 and 'wrong.png' in report['skipped'][0]
    assert (tmp_path / 'out' / 'fields.csv').read_text().count('\n') == 3
    with pytest.raises(SystemExit):
        validate_lab.main(['--images', str(images), '--masks', str(masks), '--out', str(tmp_path / 'o2'), '--detectors', 'nonsense'])
