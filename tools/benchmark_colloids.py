"""Blind synthetic object match, mask overlap and size error for the bundled detector."""

import numpy as np
from make_colloids import phantom
from plugins import colloids


def main():
    predict, signature = colloids.starter()
    print("Model SHA-256:", signature)
    for seed, scale in enumerate([1, 1.06, 0.98], 101):
        a, truth = phantom(seed, scale=scale)
        true = colloids.label(truth)
        pred = colloids.label(colloids.segment(a, predict, "starter"))
        keep = [r.label for r in colloids.regionprops(pred) if r.area >= 40 and min(r.bbox[:2]) > 0 and max(r.bbox[2:]) < len(a)]
        pred[~np.isin(pred, keep)] = 0
        pairs = np.zeros((true.max() + 1, pred.max() + 1), int)
        np.add.at(pairs, (true, pred), 1)
        inter = pairs[1:, 1:]
        union = pairs.sum(axis=1)[1:, None] + pairs.sum(axis=0)[None, 1:] - inter
        # At strictly >0.5 IoU each disjoint instance can match at most one partner.
        i, j = np.where(inter / np.maximum(union, 1) > 0.5)
        err = np.sqrt(pairs.sum(axis=0)[j + 1] / pairs.sum(axis=1)[i + 1]) - 1
        iou = inter.sum() / (pairs.sum() - pairs[0, 0])
        print(f"{seed}: truth={true.max()} kept={len(keep)} matched={len(i)} mask IoU={iou:.5f} median absolute ECD error={np.median(abs(err)) * 100:.3f}%")


if __name__ == "__main__":
    main()
