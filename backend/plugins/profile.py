"""Line profile: native intensity along a line, averaged over a band, with optional model fits.

Fit models (x in nm when the image is calibrated, else px):
  gaussian : y = b + A·exp(-(x-x0)²/2σ²)                       → centre, FWHM = 2.3548σ, amplitude, baseline
  edge     : y = b + A/2·(1 + erf((x-x0)/(√2σ)))                → edge position (50 %), 10–90 % width = 2.5631σ, step
  line     : y = b + A/2·(erf((x-x1)/(√2σ)) - erf((x-x2)/(√2σ))) → line width x2-x1 (50 % edges), edge 10–90 % width, centre
  linear   : y = a + s·x                                         → slope, intercept
  steps    : y = b + k·x + Σ h_j·Φ((x-e_j)/σ_j), one erf edge per transition (found at mid-level with hysteresis)
             → every line (step) width and gap width between adjacent 50 % edges, pitch, edge 10–90 % widths
Parameter uncertainties are 1σ from the covariance of the least-squares fit (scaled by the residual variance).
They describe fit precision only, not pixel-size calibration or SEM edge bloom.
"""
from core import *
from scipy.ndimage import map_coordinates
from scipy.optimize import curve_fit
from scipy.special import erf
from metrology import data_height

K_FWHM = 2 * np.sqrt(2 * np.log(2))       # 2.3548
K_1090 = 2 * 1.2815515655446004            # 10–90 % width of an erf edge in σ
R2 = np.sqrt(2)


def gaussian(x, b, A, x0, s): return b + A * np.exp(-(x - x0) ** 2 / (2 * s * s))
def edge(x, b, A, x0, s): return b + A / 2 * (1 + erf((x - x0) / (R2 * s)))
def line(x, b, A, x1, x2, s): return b + A / 2 * (erf((x - x1) / (R2 * s)) - erf((x - x2) / (R2 * s)))
def linear(x, a, k): return a + k * x


def _smooth(y, n=5):
    return np.convolve(np.pad(y, n // 2, mode='edge'), np.ones(n) / n, mode='valid') if len(y) > 2 * n else y


def _guess(model, x, y):
    lo, hi = np.percentile(y, [5, 95])
    span = x[-1] - x[0]
    ys = _smooth(y)
    if model == 'gaussian':
        # peak or dip, whichever deviates more from the median
        med = np.median(y)
        i = int(np.argmax(np.abs(ys - med)))
        A = ys[i] - med
        half = np.abs(ys - med) > abs(A) / 2
        w = max(x[1] - x[0], half.sum() * (x[1] - x[0]))
        return [med, A, x[i], w / K_FWHM]
    if model == 'edge':
        d = np.gradient(ys, x)
        i = int(np.argmax(np.abs(d)))
        n = max(3, len(y) // 10)
        b, top = np.mean(y[:n]), np.mean(y[-n:])
        return [b, top - b, x[i], span / 20]
    if model == 'line':
        med = np.median(np.r_[y[:max(3, len(y) // 10)], y[-max(3, len(y) // 10):]])
        dev = ys - med
        A = dev[np.argmax(np.abs(dev))]
        inside = np.where(dev * np.sign(A) > abs(A) / 2)[0]
        x1, x2 = (x[inside[0]], x[inside[-1]]) if len(inside) > 1 else (x[0] + span / 3, x[0] + 2 * span / 3)
        return [med, A, x1, x2, max(span / 100, (x[1] - x[0]))]
    return [y.mean(), 0.0]


def _noise(y):
    return 1.4826 * float(np.median(np.abs(np.diff(y) - np.median(np.diff(y))))) / np.sqrt(2)


def _transitions(ys, mid, hyst):
    """Indices where the smoothed profile crosses mid-level, with hysteresis; returns (index, rising) pairs."""
    state = ys[0] > mid
    out = []
    for i in range(1, len(ys)):
        if not state and ys[i] > mid + hyst:
            j = i
            while j > 0 and ys[j - 1] > mid:
                j -= 1
            out.append((j, True)); state = True
        elif state and ys[i] < mid - hyst:
            j = i
            while j > 0 and ys[j - 1] < mid:
                j -= 1
            out.append((j, False)); state = False
    return out


def fit_steps(x, y, polarity='bright'):
    """Global fit of a staircase of erf edges; widths of every complete line and gap with 1σ errors from the covariance."""
    if polarity not in ('bright', 'dark'):
        fail('Polarity must be bright or dark.')
    dx = float(np.median(np.diff(x)))
    ys = _smooth(y, 5)
    lo, hi = np.percentile(ys, [5, 95])
    noise = _noise(y)
    if hi - lo < max(8 * noise, 1e-9):
        fail('No steps found: the profile contrast is below 8× its noise.')
    mid = (lo + hi) / 2
    tr = _transitions(ys, mid, .15 * (hi - lo))
    # Drop pairs of transitions closer than 3 samples (noise chatter around the mid-level).
    clean = []
    for t in tr:
        if clean and t[0] - clean[-1][0] < 3 and t[1] != clean[-1][1]:
            clean.pop(); continue
        clean.append(t)
    if not clean:
        fail('No steps found: the profile never crosses its mid-level.')
    if len(clean) > 200:
        fail(f'{len(clean)} edges found; fit at most 200 (set a fit range).')
    e0 = []
    for i, up in clean:                                         # sub-sample crossing of the smoothed profile
        j = max(i - 1, 0)
        a, b = ys[j], ys[min(i, len(ys) - 1)]
        e0.append(x[j] + (mid - a) / (b - a) * (x[min(i, len(x) - 1)] - x[j]) if b != a else x[i])
    e0 = np.array(e0)
    ne = len(e0)
    sign = np.array([1.0 if up else -1.0 for _, up in clean])
    x0 = float(x[0])
    first = float(np.median(y[:max(1, clean[0][0])]))
    def model(xx, *q):
        b, k = q[0], q[1]
        out = b + k * (xx - x0)
        for j in range(ne):
            e, h, sg = q[2 + 3 * j:5 + 3 * j]
            out = out + h * .5 * (1 + erf((xx - e) / (R2 * sg)))
        return out
    p0 = [first, 0.0]
    lb, ub = [-np.inf, -np.inf], [np.inf, np.inf]
    gaps = np.diff(np.r_[x[0], e0, x[-1]])
    for j in range(ne):
        room = max(min(gaps[j], gaps[j + 1]) / 2, 2 * dx)
        p0 += [e0[j], sign[j] * (hi - lo), 1.5 * dx]
        lb += [e0[j] - room, -np.inf if sign[j] < 0 else 0, .05 * dx]
        ub += [e0[j] + room, 0 if sign[j] < 0 else np.inf, max(room, 2 * dx)]
    p0 = np.clip(p0, np.array(lb) + 1e-9, np.array(ub) - 1e-9)
    try:
        p, cov = curve_fit(model, x, y, p0=p0, bounds=(lb, ub), max_nfev=200 * len(p0))
    except (RuntimeError, ValueError):
        fail('The step fit did not converge. Set a fit range around the steps.')
    if not np.all(np.isfinite(cov)):
        cov = np.full((len(p), len(p)), np.nan)
    E = p[2::3]; Eu = np.sqrt(np.clip(np.diag(cov)[2::3], 0, None))
    Hh = p[3::3]; Sg = np.abs(p[4::3]); Su = np.sqrt(np.clip(np.diag(cov)[4::3], 0, None))
    edges = [dict(index=j + 1, position=float(E[j]), u=float(Eu[j]), direction='rising' if Hh[j] > 0 else 'falling',
                  height=float(Hh[j]), width_1090=float(K_1090 * Sg[j]), u_width_1090=float(K_1090 * Su[j])) for j in range(ne)]
    steps, nl, ng = [], 0, 0
    for j in range(ne - 1):
        up = Hh[j] > 0
        is_line = up if polarity == 'bright' else not up
        a, b = 2 + 3 * j, 2 + 3 * (j + 1)
        var = cov[a, a] + cov[b, b] - 2 * cov[a, b]
        if is_line: nl += 1
        else: ng += 1
        steps.append(dict(kind='line' if is_line else 'gap', index=nl if is_line else ng, start=float(E[j]), end=float(E[j + 1]),
                          width=float(E[j + 1] - E[j]), u=float(np.sqrt(max(var, 0))) if np.isfinite(var) else None,
                          level=float(model(np.array([(E[j] + E[j + 1]) / 2]), *p)[0])))
    res = y - model(x, *p)
    ss = ((y - y.mean()) ** 2).sum()
    lines = [q for q in steps if q['kind'] == 'line']
    gp = [q for q in steps if q['kind'] == 'gap']
    P = lambda name, v, e, unit='x': dict(name=name, value=float(v), u=None if e is None or not np.isfinite(e) else float(e), unit=unit)
    def mean(qs):
        w = np.array([q['width'] for q in qs])
        return w.mean(), (w.std(ddof=1) / np.sqrt(len(w)) if len(w) > 1 else qs[0]['u'])
    params = [P('Lines', len(lines), None, ''), P('Gaps', len(gp), None, '')]
    if lines:
        params += [P('Mean line width', *mean(lines))] + ([P('Line width SD', np.std([q['width'] for q in lines], ddof=1), None)] if len(lines) > 1 else [])
    if gp:
        params += [P('Mean gap width', *mean(gp))]
    if len(lines) > 1:
        c = np.array([(q['start'] + q['end']) / 2 for q in lines])
        d = np.diff(c)
        params.append(P('Mean pitch', d.mean(), d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else None))
    params.append(P('Mean edge width 10–90 %', float(np.mean(K_1090 * Sg)), None))
    notes = []
    head_line = (Hh[0] < 0) == (polarity == 'bright')
    tail_line = (Hh[-1] > 0) == (polarity == 'bright')
    cut = [w for w, on in (('a line at the start', head_line), ('a line at the end', tail_line)) if on]
    notes.append('The segments before the first and after the last edge are cut by the profile ends and are not measured'
                 + (f" (including {' and '.join(cut)})." if cut else '.'))
    n_c = int(min(2000, max(300, 4 * len(x))))
    xc = np.linspace(x[0], x[-1], n_c)
    return dict(model='steps', params=params, steps=steps, edges=edges, notes=notes, polarity=polarity,
                r2=float(1 - (res ** 2).sum() / ss) if ss > 0 else 0.0, rms=float(np.sqrt((res ** 2).mean())), n=int(len(x)),
                range=[float(x[0]), float(x[-1])], curve=[[float(u), float(v)] for u, v in zip(xc, model(xc, *p))])


def fit(model, x, y, lo=None, hi=None, polarity='bright'):
    """Least-squares fit of one model; returns parameters with 1σ errors, derived quantities, R² and the curve."""
    fns = dict(gaussian=gaussian, edge=edge, line=line, linear=linear)
    if model not in fns and model != 'steps':
        fail('Unknown fit model. Use gaussian, edge, line, steps or linear.')
    x, y = np.asarray(x, float), np.asarray(y, float)
    m = np.ones(len(x), bool)
    if lo is not None: m &= x >= float(lo)
    if hi is not None: m &= x <= float(hi)
    need = 2 if model == 'linear' else 5
    if m.sum() < need + 2:
        fail(f'The fit range holds {int(m.sum())} samples; {need + 2} or more are needed.')
    xf, yf = x[m], y[m]
    if model == 'steps':
        return fit_steps(xf, yf, polarity)
    f = fns[model]
    p0 = _guess(model, xf, yf)
    try:
        p, cov = curve_fit(f, xf, yf, p0=p0, maxfev=20000)
    except (RuntimeError, ValueError):
        fail(f'The {model} fit did not converge. Narrow the fit range or try another model.')
    err = np.sqrt(np.clip(np.diag(cov), 0, None)) if np.all(np.isfinite(cov)) else np.full(len(p), np.nan)
    res = yf - f(xf, *p)
    ss = ((yf - yf.mean()) ** 2).sum()
    r2 = 1 - (res ** 2).sum() / ss if ss > 0 else 0.0
    P = lambda name, v, e, unit='': dict(name=name, value=float(v), u=None if not np.isfinite(e) else float(e), unit=unit)
    if model == 'gaussian':
        b, A, x0, s = p; eb, eA, ex0, es = err; s = abs(s)
        params = [P('Centre', x0, ex0, 'x'), P('FWHM', K_FWHM * s, K_FWHM * es, 'x'), P('Amplitude', A, eA, 'y'), P('Baseline', b, eb, 'y')]
    elif model == 'edge':
        b, A, x0, s = p; eb, eA, ex0, es = err; s = abs(s)
        params = [P('Edge position (50 %)', x0, ex0, 'x'), P('Edge width 10–90 %', K_1090 * s, K_1090 * es, 'x'), P('Step height', A, eA, 'y'), P('Baseline', b, eb, 'y')]
    elif model == 'line':
        b, A, x1, x2, s = p; eb, eA, e1, e2, es = err; s = abs(s)
        if x2 < x1: x1, x2, e1, e2 = x2, x1, e2, e1
        params = [P('Line width (50 % edges)', x2 - x1, np.hypot(e1, e2), 'x'), P('Centre', (x1 + x2) / 2, np.hypot(e1, e2) / 2, 'x'),
                  P('Left edge', x1, e1, 'x'), P('Right edge', x2, e2, 'x'), P('Edge width 10–90 %', K_1090 * s, K_1090 * es, 'x'),
                  P('Height', A, eA, 'y'), P('Baseline', b, eb, 'y')]
    else:
        a, k = p; ea, ek = err
        params = [P('Slope', k, ek, 'y/x'), P('Intercept', a, ea, 'y')]
    return dict(model=model, params=params, r2=float(r2), rms=float(np.sqrt((res ** 2).mean())), n=int(m.sum()),
                range=[float(xf[0]), float(xf[-1])], curve=[[float(u), float(f(u, *p))] for u in np.linspace(xf[0], xf[-1], 300)])


def sample(a, q, width):
    """Mean and standard deviation of the native intensity across a band `width` px wide, 1 px steps along the line."""
    v = q[1] - q[0]
    L = float(np.linalg.norm(v))
    if L < 1:
        fail('Profile is shorter than one pixel.')
    t = v / L
    nrm = np.array([-t[1], t[0]])
    n = int(np.ceil(L)) + 1
    s = np.linspace(0, L, n)
    offs = np.arange(width) - (width - 1) / 2
    X = q[0][0] + s[None, :] * t[0] + offs[:, None] * nrm[0]
    Y = q[0][1] + s[None, :] * t[1] + offs[:, None] * nrm[1]
    vals = map_coordinates(a.astype(float), [Y, X], order=1, mode='nearest')
    return s, vals.mean(0), vals.std(0) if width > 1 else np.zeros(n), L


def polyline(a, q, width):
    """Profile along consecutive segments; distance is the path length (joints are not repeated)."""
    q = np.array([q[0], *[b for a_, b in zip(q, q[1:]) if np.linalg.norm(b - a_) > 1e-6]])
    if len(q) < 2:
        fail('The polyline needs two distinct points.')
    S, Y, SD, off = [], [], [], 0.0
    for i in range(len(q) - 1):
        s, y, sd, L = sample(a, q[i:i + 2], width)
        k = 0 if i == 0 else 1
        S.append(s[k:] + off), Y.append(y[k:]), SD.append(sd[k:])
        off += L
    return np.concatenate(S), np.concatenate(Y), np.concatenate(SD), off


def run(a, v, m, p):
    n = len(p.get('points') or [])
    if not 2 <= n <= 200:
        fail('A profile needs 2 points (or up to 200 for a polyline).')
    q = points(p, n, a)
    width = int(p.get('width') or 1)
    if not 1 <= width <= 201:
        fail('Averaging width must be 1–201 px.')
    s, y, sd, L = sample(a, q, width) if n == 2 else polyline(a, q, width)
    scale = m['pixel'] or 1
    unit = 'nm' if m['pixel'] else 'px'
    x = s * scale
    H = data_height(v)
    note = ' The line enters the instrument info bar; those samples are not image data.' if q[:, 1].max() + width / 2 >= H and H < a.shape[0] else ''
    out = result('Line profile' if n == 2 else 'Polyline profile', L * scale, unit, kind='profile', profile_type='line' if n == 2 else 'polyline', vertices=n, points=q.tolist(), width=width, width_nm=width * scale if m['pixel'] else None,
                 x=x.round(3).tolist(), series=y.round(3).tolist(), sd=sd.round(3).tolist(), x_unit=unit,
                 method=f'Native intensity, bilinear interpolation, 1 px steps{" along the path through " + str(n) + " points" if n > 2 else ""}; averaged over {width} px across the line'
                        f"{f' ({width * scale:.0f} nm)' if m['pixel'] and width > 1 else ''}.{note}")
    model = p.get('fit')
    if model and model != 'none':
        rng = p.get('range') or [None, None]
        out['fit'] = fit(model, x, y, *rng, polarity=p.get('polarity', 'bright'))
        out['method'] += ' Fit: least squares; ± values are 1σ fit errors and exclude pixel-size calibration.'
    return out
