"""Image quality check: is this image good enough to measure on?

Noise, contrast-to-noise, edge blur (with its direction, for astigmatism), clipped grey levels, brightness drift and scan-line
noise. The flags are practical limits chosen for this program, not a standard. The edge blur contains the beam size AND the
real edge width of the specimen, so it is an upper limit of the resolution, never the resolution itself.
"""
from core import *
from metrology import data_height
from process import line_offsets, noise_sigma, surface

S1, S2 = 1.0, 2.0


def edge_blur(a, noise):
    """Gaussian blur σ (px) of the strongest edges and its dependence on edge direction.

    An ideal step blurred by σ has a gradient peak ∝ 1/σ. Re-blurring with S1 and S2 gives the ratio
    R = √(σ²+S2²)/√(σ²+S1²), so σ² = (S2² - R²·S1²)/(R² - 1) - 1/3, where 1/3 px² is the blur of the central-difference gradient itself (re-blur method after Zhuo & Sim 2011)."""
    b1, b2 = (cv2.GaussianBlur(a, (0, 0), s) for s in (S1, S2))
    k = np.array([[-.5, 0, .5]])
    gx, gy = cv2.filter2D(b1, -1, k), cv2.filter2D(b1, -1, k.T)
    G1 = np.hypot(gx, gy)
    G2 = np.hypot(cv2.filter2D(b2, -1, k), cv2.filter2D(b2, -1, k.T))
    # noise of the smoothed gradient: σ_n / (√(8π)·S1²) per component
    floor = 8 * noise / (np.sqrt(8 * np.pi) * S1 ** 2)
    t = np.arctan2(gy, gx)
    ux, uy = np.rint(np.cos(t)).astype(int), np.rint(np.sin(t)).astype(int)
    h, w = a.shape
    y, x = np.mgrid[4:h - 4, 4:w - 4]
    c = G1[4:-4, 4:-4]
    dx, dy = ux[4:-4, 4:-4], uy[4:-4, 4:-4]
    top = max(floor, .3 * np.percentile(c, 99.5))
    pk = (c > top) & (c >= G1[y + dy, x + dx]) & (c > G1[y - dy, x - dx])
    if pk.sum() < 60:
        return None
    R = c[pk] / np.maximum(G2[4:-4, 4:-4][pk], 1e-9)
    ok = (R > 1.0) & (R < S2 / S1 * 1.3)
    if ok.sum() < 60:
        return None
    ang = np.degrees(t[4:-4, 4:-4][pk][ok]) % 180
    R = R[ok]
    sig = lambda r: float(np.sqrt(max(0., (S2 ** 2 - r * r * S1 ** 2) / (r * r - 1) - 1 / 3)))        # noqa: E731
    bins = {}
    for k_ in range(4):                                  # direction ACROSS the edge: 0, 45, 90, 135° (image axes, y up)
        d = np.abs((ang + 45 * k_ + 90) % 180 - 90) < 22.5
        if d.sum() >= 60:
            bins[45 * k_] = sig(np.median(R[d]))
    q = np.percentile(R, [25, 75])
    return dict(sigma=sig(np.median(R)), spread=(sig(q[1]), sig(q[0])), n=int(len(R)), bins=bins)


def run(a, v, m, p):
    H = data_height(v)
    raw = a[:H]
    x = raw.astype(np.float64)
    if raw.dtype.kind == 'b':
        x *= 255
    span = float(np.ptp(x))
    if span <= 0:
        fail('The image has one grey level only.')
    px, checks = m.get('pixel'), []
    add = lambda n, val, unit, state, text: checks.append(dict(name=n, value=None if val is None else round(float(val), 4), unit=unit, state=state, text=text))   # noqa: E731
    noise = noise_sigma(x)
    s = cv2.GaussianBlur(x, (0, 0), 2)
    s8 = cv2.normalize(s, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
    t = cv2.threshold(s8, 0, 255, cv2.THRESH_OTSU)[0]
    hi, lo = s[s8 > t], s[s8 <= t]
    contrast = float(np.median(hi) - np.median(lo)) if len(hi) and len(lo) else 0.
    cnr = contrast / noise if noise > 0 else None
    add('Noise (σ)', noise, 'grey level', 'info', 'Pixel-to-pixel noise. Too low in images that were smoothed or saved as JPEG.')
    if cnr is None:
        add('Contrast to noise', None, '', 'warn', 'No pixel noise found: the image was probably smoothed, or is synthetic.')
    else:
        add('Contrast to noise', cnr, '', 'good' if cnr >= 5 else 'warn' if cnr >= 2.5 else 'bad',
            'Step between bright and dark areas divided by the noise. Below 5, edges and thresholds become unreliable; use more frames or a slower scan.')
    e = edge_blur(x, noise)
    if e and e['sigma'] < .3:
        add('Edge blur (σ)', None, '', 'info', 'The details are thin lines or lie closer than about 6 px, so the sharpness of single edges cannot be measured here.')
    elif e:
        sg = e['sigma']
        add('Edge blur (σ)', sg * (px or 1), 'nm' if px else 'px', 'good' if .7 <= sg <= 3 else 'warn',
            f'{sg:.2f} px on {e["n"]} edge points. ' + ('Several pixels wide: focus better, or a lower magnification would lose nothing. ' if sg > 3 else 'Sharper than the pixel grid can show: a higher magnification would reveal more. ' if sg < .7 else '')
            + 'Contains the real edge width of the sample, so it is an upper limit for the beam blur.')
        b = e['bins']
        pair = max(((b[k], b[k + 90], k) for k in (0, 45) if k in b and k + 90 in b), key=lambda q: abs(np.log(max(q[0], .3) / max(q[1], .3))), default=None)
        if pair:
            r = max(pair[:2]) / max(min(pair[:2]), .3)
            wide = pair[2] if pair[0] > pair[1] else pair[2] + 90
            add('Blur direction ratio', max(r, 1), '', 'good' if r < 1.3 else 'warn' if r < 1.8 else 'bad',
                (f'Edges are most blurred along {wide}° . ' if r >= 1.3 else '') + 'A ratio well above 1 points to astigmatism, drift or vibration; edges that differ in reality have the same effect.')
        else:
            add('Blur direction ratio', None, '', 'info', 'The edges run in one direction only, so astigmatism cannot be judged here.')
    else:
        add('Edge blur (σ)', None, '', 'warn', 'Too few clear edges to judge the sharpness.')
    if raw.dtype.kind in 'ui' and raw.dtype.itemsize <= 2:
        top = np.iinfo(raw.dtype).max
        mx = float(x.max())
        c0, c1 = 100 * float((raw == 0).mean()), 100 * float((raw == (top if mx == top else mx)).mean())
    else:
        c0, c1 = 100 * float((x == x.min()).mean()), 100 * float((x == x.max()).mean())
    w = max(c0, c1)
    add('Clipped pixels', c0 + c1, '%', 'good' if w < .5 else 'warn' if w < 3 else 'bad',
        f'{c0:.2f} % at the darkest and {c1:.2f} % at the brightest level. Clipped areas have lost their detail and shift threshold edges.')
    st = surface(x, 2)
    ref = contrast or span
    dv = 100 * float(np.ptp(np.median(st, axis=1))) / ref
    dh = 100 * float(np.ptp(np.median(st, axis=0))) / ref
    g = max(dv, dh)
    add('Brightness drift', g, '% of contrast', 'good' if g < 10 else 'warn' if g < 30 else 'bad',
        f'{dv:.0f} % from top to bottom, {dh:.0f} % from left to right. Charging, shadowing or an uneven sample; "Flatten background" can reduce it.')
    y = x + np.random.default_rng(0).uniform(-.5, .5, x.shape) if raw.dtype.kind in 'ui' else x
    ln = float(line_offsets(y).std())
    base = float(line_offsets(y.T).std())                   # the same statistic along columns: what noise and features alone give
    r = ln / max(noise, 1e-9)
    bad = ln > 1.5 * base and ln > .02 * ref
    add('Scan-line noise', ln, 'grey level', 'warn' if bad else 'good', ('Rows jump in brightness more than columns do. "Scan-line correction" can remove this. ' if bad else 'Rows are as even as columns. ') + f'({r:.2f} × pixel noise)')
    n = dict(good=0, warn=0, bad=0)
    for c in checks:
        n[c['state']] = n.get(c['state'], 0) + 1
    verdict = 'Problems found' if n['bad'] else 'Usable, with remarks' if n['warn'] else 'Good for measurement'
    stats = [dict(name=c['name'], value=c['value'], unit=c['unit']) for c in checks if c['value'] is not None]
    return result('Image quality: checks passed', n['good'], f'of {n["good"] + n["warn"] + n["bad"]}', kind='quality', checks=checks, stats=stats, verdict=verdict, data_height=int(H),
                  method=verdict + '. Noise after Immerkaer (1996) with a robust scale; edge blur by the re-blur method (Zhuo and Sim 2011). Limits are rules of thumb of Nanoveris Studio, not a standard. The resolution of the microscope needs a dedicated test sample.')
