"""Cross-section / thin-film thickness from the two interfaces of a film along a drawn line.

The line is sampled like the line profile (bilinear, 1 px steps, averaged over `width` px across it).
Interfaces ('auto'): the strongest rising and the strongest falling edge of the Gaussian-smoothed
derivative (σ = 1.5 px), so bright-on-dark and dark-on-bright films both work. Each edge is refined to
sub-pixel precision with an erf edge fit (profile.fit 'edge') over a window that stops halfway to the
other interface; thickness = distance between the two 50 % positions. 'manual': the drawn end points are
taken as the interfaces (no detection).

Tilt correction (the tilt axis is assumed to be the image x axis, i.e. horizontal; scan rotation must be 0):
  view='cross_section' : a face perpendicular to the sample surface (FIB trench, cleaved edge) viewed with the
                         stage tilted by θ; vertical image distances are foreshortened by sin θ → k = 1/sin θ
                         (θ = 0 → no correction: assumes the face was viewed head-on, e.g. a cleaved cross-section
                         mounted facing the beam).
  view='surface'       : features lying on the tilted top surface; vertical distances foreshortened by cos θ → k = 1/cos θ.
  view='none'          : no correction.
Only the y component of the measured vector is scaled: L = √(dx² + (k·dy)²).
"""
from core import *
from scipy.ndimage import gaussian_filter1d
from metrology import data_height
from plugins.profile import fit, sample

VIEWS = ('cross_section', 'surface', 'none')
SMOOTH = 1.5        # px, derivative smoothing for interface detection
MIN_LEN = 10        # px
MIN_GAP = 2         # px between the two interfaces


def tilt_factor(view, tilt):
    if view == 'none' or tilt == 0:
        return 1.0
    r = np.radians(tilt)
    return float(1 / np.sin(r)) if view == 'cross_section' else float(1 / np.cos(r))


def _num(p, key, default, lo, hi, msg, cast=float):
    try:
        x = cast(p.get(key, default) if p.get(key) is not None else default)
    except (TypeError, ValueError):
        fail(msg)
    if not np.isfinite(x) or not lo <= x <= hi:
        fail(msg)
    return x


def _edge(s, y, lo, hi, guess):
    """Sub-pixel 50 % position of one edge (px along the line) with its 1σ error, and the step height."""
    try:
        f = fit('edge', s, y, lo, hi)
    except Exception:  # noqa: BLE001  (fit raises HTTPException on non-convergence: fall back below)
        f = None
    if f:
        x0, step = f['params'][0], f['params'][2]
        if lo <= x0['value'] <= hi and x0['u'] is not None:
            return x0['value'], x0['u'], abs(step['value'])
    return float(guess), 0.5, None    # derivative peak; ±0.5 px when the fit is unusable


def _interfaces(s, y):
    d = gaussian_filter1d(y, SMOOTH, order=1, mode='nearest')
    mad = 1.4826 * np.median(np.abs(d - np.median(d)))
    thr = max(6 * mad, 1e-9 * (np.abs(y).max() + 1))
    i, j = int(np.argmax(d)), int(np.argmin(d))
    if d[i] <= thr or -d[j] <= thr:
        fail('No film interfaces found along the line: draw it across the film, from substrate to the layer above, or use manual edges.')
    if abs(i - j) < MIN_GAP:
        fail('The two interfaces are closer than 2 px; zoom in or use manual edges.')
    i, j = sorted((i, j))
    mid = (s[i] + s[j]) / 2
    reach = max(s[j] - s[i], 8.0)
    e1 = _edge(s, y, max(s[0], s[i] - reach), mid, s[i])
    e2 = _edge(s, y, mid, min(s[-1], s[j] + reach), s[j])
    noise = 1.4826 * np.median(np.abs(np.diff(y) - np.median(np.diff(y)))) / np.sqrt(2)
    for e in (e1, e2):
        if e[2] is not None and e[2] < 3 * noise:
            fail('Interface contrast is below the noise along the line; widen the averaging band or use manual edges.')
    return e1, e2


def run(a, v, m, p):
    q = points(p, 2, a)
    width = _num(p, 'width', 9, 1, 201, 'Averaging width must be 1–201 px.', int)
    tilt = _num(p, 'tilt_deg', 0, 0, 89, 'Stage tilt must be 0–89°.')
    view = p.get('view') or 'cross_section'
    if view not in VIEWS:
        fail('Tilt view must be cross_section, surface or none.')
    mode = p.get('edges') or 'auto'
    if mode not in ('auto', 'manual'):
        fail('Edges must be auto or manual.')
    n = _num(p, 'n_lines', 1, 1, 50, 'Number of lines must be 1–50.', int)
    span = _num(p, 'span_px', 0, 0, 10000, 'Span must be 0 px or more.')
    if n > 1 and span <= 0:
        fail('Set a span (px) to spread several lines across the film.')
    if n > 1 and mode == 'manual':
        fail('Manual edges measure the drawn line only; set the number of lines to 1.')
    vec = q[1] - q[0]
    L = float(np.linalg.norm(vec))
    if L < MIN_LEN:
        fail(f'The line is too short ({L:.1f} px); draw at least {MIN_LEN} px across the film.')
    t = vec / L
    nrm = np.array([-t[1], t[0]])
    k = tilt_factor(view, tilt)
    g = float(np.hypot(t[0], k * t[1]))               # corrected length per px along the line
    px = m['pixel']
    sc = px or 1
    unit = 'nm' if px else 'px'
    offs = np.linspace(-span / 2, span / 2, n) if n > 1 else np.zeros(1)
    hi = np.array([a.shape[1] - 1, a.shape[0] - 1])
    lines = [q + o * nrm for o in offs]
    if any(np.any(ln < -1e-9) or np.any(ln > hi + 1e-9) for ln in lines):
        fail('The parallel lines must stay inside the image; reduce the span.')
    vals, errs, edges, prof, skipped, why = [], [], [], None, [], None
    for i, (o, ln) in enumerate(zip(offs, lines)):
        ln = np.clip(ln, 0, hi)
        if mode == 'manual':
            (x1, u1), (x2, u2) = (0.0, 0.0), (L, 0.0)
        else:
            s, y, _, _ = sample(a, ln, width)
            if prof is None or o == offs[n // 2]:
                prof = (s, y)
            try:
                (x1, u1, _), (x2, u2, _) = _interfaces(s, y)
            except HTTPException as e:
                if n == 1:
                    raise
                skipped.append(i)
                why = e.detail
                continue
        vals.append(abs(x2 - x1) * g * sc)
        errs.append(np.hypot(u1, u2) * g * sc)
        edges.append([(ln[0] + x * t).tolist() for x in (x1, x2)])
    if not vals:
        fail(why or 'No film interfaces found along any of the lines.')
    if skipped:
        lines = [ln for i, ln in enumerate(lines) if i not in skipped]
        n = len(vals)
    vals, errs = np.array(vals), np.array(errs)
    mean = float(vals.mean())
    sd = float(vals.std(ddof=1)) if n > 1 else 0.0
    u = float(np.sqrt((errs ** 2).mean() / n + sd ** 2 / n))
    H = data_height(v)
    note = ' The line enters the instrument info bar; those samples are not image data.' if H < a.shape[0] and max(ln[:, 1].max() for ln in lines) + width / 2 >= H else ''
    corr = {'cross_section': f'cross-section view at {tilt:g}° tilt: vertical component × 1/sin θ = {k:.4f}',
            'surface': f'tilted-surface view at {tilt:g}° tilt: vertical component × 1/cos θ = {k:.4f}'}.get(view) if k != 1 else 'no tilt correction'
    how = ('interfaces = drawn end points (manual)' if mode == 'manual' else
           f'interfaces = strongest rising and falling edge of the profile (band {width} px), each refined by an erf fit to its 50 % point')
    out = result('Film thickness', mean, unit, kind='thickness', u=round(u, 4), n=n, values=vals.round(4).tolist(), sd=round(sd, 4),
                 skipped=skipped, min=round(float(vals.min()), 4), max=round(float(vals.max()), 4), edges=edges, points=q.tolist(),
                 lines=[ln.tolist() for ln in lines], width=width, tilt_deg=tilt, view=view, tilt_factor=k, edges_mode=mode,
                 method=f'{how}; {corr} (tilt axis = image x). '
                        f'± is 1σ combining fit errors and SD/√n over {n} line{"s" if n > 1 else ""}; excludes pixel-size calibration and edge bloom.{note}'
                        + (f' {len(skipped)} of {n + len(skipped)} lines had no clear interfaces and were left out.' if skipped else ''))
    if prof is not None:
        out.update(x=(prof[0] * sc).round(3).tolist(), series=prof[1].round(3).tolist(), x_unit=unit)
    return out
