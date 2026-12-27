"""One-sided PSD on the longest uninterrupted edge trace."""

import numpy as np
from scipy.signal import welch
from scipy.optimize import least_squares
from core import result


def spectra(s, left, right, scale, unit):
    idx = max(np.split(np.arange(len(s)), np.where(np.diff(s) != 1)[0] + 1), key=len)
    if len(idx) < 64:
        return {}
    stats, records = [], []
    for label, trace in [
        ("Left", left),
        ("Right", right),
        ("Width", right - left),
        ("Placement", (left + right) / 2),
    ]:
        f, p = welch(trace[idx] * scale, fs=1 / scale, nperseg=min(len(idx) // 2, 512), detrend="linear")
        f, p = f[1:], p[1:]
        floor = float(np.mean(p[int(0.8 * len(p)) :]))
        clean = np.maximum(p - floor, 0)
        stats.append(result(label + " PSD σ", np.sqrt(max(0, np.sum(p - floor) * (f[1] - f[0]))), unit))
        if p.max() > 0 and len(p) >= 32 and p.max() > floor * 5:

            def residual(q):
                amp, xi, h = q
                fit = np.exp(amp) / (1 + (2 * np.pi * f * xi) ** 2) ** (0.5 + h) + floor
                return np.log(fit + 1e-30) - np.log(p + 1e-30)

            fit = least_squares(
                residual, [np.log(p.max()), 4 * scale, 0.5], bounds=([-100, scale, 0.01], [100, 1 / f[0], 0.99])
            )
            amp, xi, h = fit.x
            if fit.success and not fit.active_mask.any():
                stats.extend(
                    [
                        result(label + " PSD(0)", np.exp(amp), unit + "³"),
                        result(label + " ξ", xi, unit),
                        result(label + " H", h),
                    ]
                )
        for i, (freq, raw, corrected) in enumerate(zip(f, p, clean)):
            if len(records) <= i:
                records.append(dict(frequency=float(freq)))
            records[i].update({label: float(raw), label + "_corrected": float(corrected)})
    return dict(stats=stats, records=records)
