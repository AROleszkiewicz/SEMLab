"""Line edge roughness (LER) and line width roughness (LWR) along a drawn line (lithography metrology).

Draw the line along the centre of one resist/metal line, from one end to the other. Every 1 px along it, a
profile perpendicular to it (±span px, 0.25 px steps, bilinear, averaged over `avg` px along the line) is cut;
each edge is the 50 % crossing between the line level and the background level (local min/max of that profile,
Gaussian-smoothed σ = 1 px), searched from the background inward (so texture inside the line cannot fake an edge); keep other lines outside ±span. Edges are de-trended by a straight-line
fit (removes tilt and taper), then LER = 3σ of each edge's residuals, LWR = 3σ of the width, CD = mean width.
'Unbiased' values subtract the SEM-noise contribution estimated from second differences of the edge positions
(white noise: var(Δ²e) = 6σ²_noise), after Villarrubia & Bunday (2005); they need a correlation length of a few px.
"""
from scipy.ndimage import gaussian_filter1d, map_coordinates

from core import *

MIN_LEN = 20


def _edges(prof, c, thr):
    """Sub-sample 50 % crossings found from the background inward: left from index 0, right from the end, up to c."""
    xl = xr = None
    for i in range(0, c):
        if prof[i] < thr <= prof[i + 1]:
            xl = i + (thr - prof[i]) / (prof[i + 1] - prof[i])
            break
    for i in range(len(prof) - 1, c, -1):
        if prof[i] < thr <= prof[i - 1]:
            xr = i - (thr - prof[i]) / (prof[i - 1] - prof[i])
            break
    return xl, xr


def _sigma2_noise(e):
    d2 = np.diff(e, 2)
    return float(np.var(d2) / 6) if len(d2) > 3 else 0.0


def run(a, v, m, p):
    q = points(p, 2, a)
    pol = p.get('polarity') or 'bright'
    if pol not in ('bright', 'dark'):
        fail("Polarity must be 'bright' or 'dark'.")
    try:
        span = float(p.get('span_px') or 40)
        avg = int(p.get('avg_px') or 1)
    except (TypeError, ValueError):
        fail('Span and averaging must be numbers of pixels.')
    if not 4 <= span <= 1000 or not 1 <= avg <= 50:
        fail('Span must be 4–1000 px and averaging 1–50 px.')
    vec = q[1] - q[0]
    L = float(np.linalg.norm(vec))
    if L < MIN_LEN:
        fail(f'Draw the line at least {MIN_LEN} px along the feature (it is {L:.0f} px).')
    t = vec / L
    n = np.array([-t[1], t[0]])
    u = np.arange(-span, span + 1e-9, 0.25)
    s_all = np.arange(0, L + 1e-9, 1.0)
    img = np.asarray(a, float)
    sgn = 1 if pol == 'bright' else -1
    S, EL, ER, C, sensitivity = [], [], [], [], []
    for s in s_all:
        offs = (np.arange(avg) - (avg - 1) / 2)
        pts = q[0] + (s + offs)[:, None, None] * t + u[None, :, None] * n      # avg × len(u) × 2 (x, y)
        prof = map_coordinates(img, [pts[..., 1].ravel(), pts[..., 0].ravel()], order=1, mode='nearest').reshape(avg, -1).mean(0)
        prof = gaussian_filter1d(sgn * prof, 4, mode='nearest')            # σ = 1 px (4 samples)
        c = len(u) // 2
        hi = prof[max(0, c - int(span)):c + int(span) + 1].max()
        lo = min(prof[:len(u) // 6].min(), prof[-len(u) // 6:].min())
        if hi - lo <= 0:
            continue
        thr = (hi + lo) / 2
        if prof[c] < thr:                                                  # centre not on the line: snap to the nearest line sample
            on = np.nonzero(prof >= thr)[0]
            if not len(on):
                continue
            c = int(on[np.argmin(np.abs(on - c))])
        xl, xr = _edges(prof, c, thr)
        if xl is None or xr is None:
            continue
        S.append(s)
        widths=[]
        for frac in (.4,.6):
            left,right=_edges(prof,c,lo+frac*(hi-lo))
            widths.append((right-left)*.25 if left is not None and right is not None and prof[c]>=lo+frac*(hi-lo) else np.nan)
        sensitivity.append(widths)
        C.append(hi - lo)
        EL.append(u[0] + xl * 0.25)
        ER.append(u[0] + xr * 0.25)
    if len(S) < 10:
        fail('No line edges found along the drawn line: draw it along the middle of a line, inside the image, and set the polarity.')
    S, EL, ER, C = map(np.array, (S, EL, ER, C))
    keep = C >= 0.5 * np.median(C)                  # rows off the end of the line have little contrast
    skipped = int(len(s_all) - keep.sum())
    S, EL, ER = S[keep], EL[keep], ER[keep]
    if len(S) < 10:
        fail('Too few rows with a clear line along the drawn line; draw it within the line.')
    noise_px = 1.4826 * np.median(np.abs(np.diff(img, axis=1))) / np.sqrt(2)
    if np.median(ER - EL) < 1 or np.median(C[keep]) < 3 * max(noise_px, 1e-9) / max(np.sqrt(avg), 1):
        fail('The line contrast is too low to locate its edges.')
    W = ER - EL
    rl = EL - np.polyval(np.polyfit(S, EL, 1), S)
    rr = ER - np.polyval(np.polyfit(S, ER, 1), S)
    rw = W - np.polyval(np.polyfit(S, W, 1), S)
    px = m.get('pixel')
    sc = px or 1.0
    unit = 'nm' if px else 'px'
    k = 3 * sc
    ub = lambda r: k * float(np.sqrt(max(np.var(r) - _sigma2_noise(r[::avg]), 0)))   # noqa: E731  (every avg-th profile: independent noise)
    ler_l, ler_r, lwr = k * float(rl.std()), k * float(rr.std()), k * float(rw.std())
    pts_l = (q[0] + S[:, None] * t + EL[:, None] * n).round(2).tolist()
    pts_r = (q[0] + S[:, None] * t + ER[:, None] * n).round(2).tolist()
    from edge_spectrum import spectra
    ps = spectra(S, EL, ER, sc, unit)
    sweep=np.asarray(sensitivity)[keep]
    common=np.isfinite(sweep).all(1)
    if common.any():
        sweep=sweep[common]*sc
        ps.setdefault('stats',[]).extend([result('CD at 40%',sweep[:,0].mean(),unit),result('CD at 50% (matched)',W[common].mean()*sc,unit),
            result('CD at 60%',sweep[:,1].mean(),unit),result('Matched profiles',len(sweep))])
    return result('Line width roughness (3σ)', lwr, unit, kind='roughness', cd=round(float(W.mean()) * sc, 4), **ps,
                  cd_sd=round(float(W.std()) * sc, 4), ler_left=round(ler_l, 4), ler_right=round(ler_r, 4), n=int(len(S)),
                  unbiased=dict(ler_left=round(ub(rl), 4), ler_right=round(ub(rr), 4), lwr=round(ub(rw), 4)),
                  s=(S * sc).round(3).tolist(), left=(rl * sc).round(4).tolist(), right=(rr * sc).round(4).tolist(),
                  width=(W * sc).round(4).tolist(), edge_points=[pts_l, pts_r], points=q.tolist(), polarity=pol, skipped=skipped,
                  method=f'{len(S)} perpendicular profiles every 1 px along {L:.0f} px (±{span:g} px, averaged over {avg} px); '
                         'edges at 50 % between line and background levels; straight-line de-trend; 3σ values. Unbiased values '
                         'subtract white SEM noise estimated from second differences.' + (f' {skipped} positions without a clear line (beyond its ends or low contrast) were left out.' if skipped else '') + ' Pixel size and edge-detection bias are not included.' +
                         (f' Welch PSD: longest continuous segment, frequency in 1/{unit}; mean upper fifth as white floor. Corrected plot clipped at zero, σ integrates signed differences. Optional self-affine fits are exploratory; averaging and real high-frequency texture bias the floor.' if ps else ''))
