"""Radial (azimuthally averaged) profile around a centre point: rings, particles, spots, round holes.

Click the centre, then a point on the outer radius. Intensity is averaged over rings 1 px wide (native data,
pixel centres binned by distance); the standard deviation per ring is returned too. Rows of the instrument info
bar are excluded. Result is a profile (kind 'profile') so it can be fitted and overlaid like line profiles.
"""
from core import *
from metrology import data_height


def run(a, v, m, p):
    q = points(p, 2, a)
    c = q[0]
    R = float(np.linalg.norm(q[1] - c))
    if R < 3:
        fail('Click the centre, then a point at least 3 px away for the radius.')
    H = data_height(v)
    x0, x1 = max(0, int(c[0] - R - 1)), min(a.shape[1], int(c[0] + R + 2))
    y0, y1 = max(0, int(c[1] - R - 1)), min(H, int(c[1] + R + 2))
    if y1 <= y0:
        fail('The circle lies in the instrument info bar.')
    sub = np.asarray(a[y0:y1, x0:x1], float)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    r = np.hypot(xx - c[0], yy - c[1])
    sel = r <= R
    k = np.rint(r[sel]).astype(int)
    nb = int(np.rint(R)) + 1
    cnt = np.bincount(k, minlength=nb)
    s1 = np.bincount(k, sub[sel], nb)
    s2 = np.bincount(k, sub[sel] ** 2, nb)
    ok = cnt > 0
    mean = s1[ok] / cnt[ok]
    sd = np.sqrt(np.maximum(s2[ok] / cnt[ok] - mean ** 2, 0))
    px = m.get('pixel')
    sc = px or 1.0
    unit = 'nm' if px else 'px'
    x = np.arange(nb)[ok] * sc
    full = (c[0] - R >= 0 and c[0] + R <= a.shape[1] - 1 and c[1] - R >= 0 and c[1] + R <= H - 1)
    out = result('Radial profile', R * sc, unit, kind='profile', profile_type='radial', points=q.tolist(), width=1,
                 x=x.round(3).tolist(), series=mean.round(3).tolist(), sd=sd.round(3).tolist(), x_unit=unit,
                 counts=cnt[ok].tolist(),
                 method='Azimuthal average of native intensity in 1 px rings around the centre (pixel centres binned by distance); '
                        'distance = radius.' + ('' if full else ' Part of the circle lies outside the image or in the info bar; '
                                                               'outer rings are averaged over the remaining arc only.'))
    model = p.get('fit')
    if model and model != 'none':
        from plugins.profile import fit
        out['fit'] = fit(model, x, mean, *(p.get('range') or [None, None]))
    return out
