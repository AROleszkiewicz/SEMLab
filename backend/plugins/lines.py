"""Constrained overlap fit of explicitly supplied Gaussian line centres."""

from core import *
from plugins.spectrum import parse
from scipy.optimize import nnls
from process import num


def run(a, v, m, p):
    x, y = parse(p.get("spectrum", ""))
    centres = np.asarray([float(t) for t in str(p.get("centres", "")).replace(",", " ").split()])
    width = num(p, "fwhm", None, 0.00001, 5, "FWHM") / np.sqrt(8 * np.log(2))
    if not 1 <= len(centres) <= 12 or not np.isfinite(centres).all() or centres.min() - 3 * width < x[0] or centres.max() + 3 * width > x[-1]:
        fail("Provide 1–12 line centres at least three sigma from each endpoint.")
    keep = (x >= centres.min() - 4 * width) & (x <= centres.max() + 4 * width)
    x, y = x[keep], y[keep]
    if len(x) < len(centres) + 4 or np.max(np.diff(x)) > width:
        fail("Resolution too coarse for the chosen peak width.")
    basis = np.exp(-0.5 * ((x[:, None] - centres) / width) ** 2)
    basis /= basis.sum(0)
    t = (x - x.min()) / np.ptp(x)
    design = np.c_[basis, 1 - t, t]
    if np.linalg.cond(design) > 1e5:
        fail("Peaks too close to separate reliably.")
    fit, error = nnls(design, y)
    pred = design @ fit
    return result(
        "Fitted line counts",
        fit[:-2].sum(),
        "counts",
        kind="lines",
        stats=[result(f"{c:g} keV", f, "counts") for c, f in zip(centres, fit)] + [result("Residual RMS", error / np.sqrt(len(x)), "counts")],
        records=[dict(energy_keV=float(i), counts=float(j), fit=float(k), residual=float(j - k)) for i, j, k in zip(x, y, pred)],
        method="Nonnegative Gaussian areas in fitted window; common supplied FWHM, linear background. Inspect residuals. Not elemental identification or quantitative composition.",
    )
