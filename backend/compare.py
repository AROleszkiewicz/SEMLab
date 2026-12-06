"""Image comparison: group by magnification and site, register feature constellations, report differences."""
import numpy as np
import metrology as M


def _stat(vals):
    v = np.asarray(vals, float)
    return dict(n=len(v), mean=round(float(v.mean()), 2), sd=round(float(v.std(ddof=1)), 2) if len(v) > 1 else None,
                sem=round(float(v.std(ddof=1) / np.sqrt(len(v))), 2) if len(v) > 1 else None, max_abs=round(float(np.abs(v).max()), 2))


def compare(images, cfg, reference=None):
    """images: list of (name, native array, display array, metadata)."""
    groups = {}
    for name, a, v, m in images:
        H, labels, feats = M.features(a, v, m, cfg)
        key = (m['magnification'], round(m['pixel'], 3) if m['pixel'] else None)
        groups.setdefault(key, []).append(dict(name=name, m=m, H=H, feats=feats, shape=labels.shape))
    out = []
    for (mag, pixel), members in groups.items():
        g = dict(magnification=mag, pixel=pixel, unit='nm' if pixel else 'px', images=[], rows=[], pitch=[], stats=[], spread=[])
        stages = [tuple(s['m']['stage']) if s['m'].get('stage') else None for s in members]
        g['location_source'] = ('stage coordinates' if all(stages) and len(set(stages)) > 1 else
                                'Stage coordinates are missing or identical in these files; sites are separated by registration.')
        ref = next((s for s in members if s['name'] == reference), members[0])
        g['reference'] = ref['name']
        px = pixel or 1.0

        def points(s):
            c = np.array([s['shape'][1] / 2, s['H'] / 2])
            P = np.array([[f['cx'], f['cy']] for f in s['feats']]).reshape(-1, 2)
            return (P - c) * px, np.sqrt([f['area'] for f in s['feats']])

        P0, sz0 = points(ref)
        for i, f in enumerate(ref['feats']):
            f['track'] = i + 1
        nn = np.sort(np.linalg.norm(P0[:, None] - P0[None], axis=2), axis=1)[:, 1] if len(P0) > 1 else np.array([px * 10])
        tol = .4 * float(np.median(nn))
        n_tracks = len(P0)
        fov = np.array([ref['shape'][1], ref['H']]) * px
        g['images'].append(dict(name=ref['name'], features=len(ref['feats']), role='reference', matched=len(ref['feats'])))
        for s in members:
            if s is ref:
                continue
            P, sz = points(s)
            usable = np.array([not f['truncated'] for f in s['feats']])
            reg = M.register(P0, sz0, P[usable], sz[usable], tol) if usable.sum() >= 2 and len(P0) >= 2 else None
            entry = dict(name=s['name'], features=len(s['feats']), role='compared')
            if not reg or len(reg['pairs']) < 3:
                entry.update(matched=0, note='Registration failed: fewer than three matching features.')
                g['images'].append(entry)
                continue
            idx = np.nonzero(usable)[0]
            pairs = {int(idx[j]): i for i, j in reg['pairs']}
            for j, f in enumerate(s['feats']):
                if j in pairs:
                    f['track'] = pairs[j] + 1
                else:
                    n_tracks += 1
                    f['track'] = n_tracks
            shift = reg['t']
            same = bool(np.all(np.abs(shift) < .1 * fov))
            entry.update(matched=len(pairs), shift=[round(float(x), 1) for x in shift], rotation=round(reg['rotation'], 3), rms=round(reg['rms'], 1),
                         relation='Same field of view' if same else 'Shifted view or repeated pattern at another site')
            g['images'].append(entry)
            byref = {f['track']: f for f in ref['feats']}
            deltas = dict(length=[], width=[], ler=[])
            for f in s['feats']:
                r = byref.get(f['track'])
                if not r or f['truncated'] or r['truncated']:
                    continue
                u = float(np.hypot(f['u'], r['u']))
                row = dict(track=f['track'], image=s['name'], kind=r['kind'] if r['kind'] == f['kind'] else 'feature',
                           ref_length=round(r['length'], 1), length=round(f['length'], 1), d_length=round(f['length'] - r['length'], 1),
                           ref_width=round(r['width_caliper'], 1), width=round(f['width_caliper'], 1), u=round(u, 1))
                if r['kind'] == 'line' and f['kind'] == 'line':     # lines compare by mean edge-to-edge width
                    row.update(ref_width=round(r['width'], 1), width=round(f['width'], 1), ref_ler=round(r['ler'], 1), ler=round(f['ler'], 1),
                               d_ler=round(f['ler'] - r['ler'], 1))
                    deltas['ler'].append(row['d_ler'])
                row['d_width'] = round(row['width'] - row['ref_width'], 1)
                row['significant'] = bool(abs(row['d_width']) > 2 * u or abs(row['d_length']) > 2 * u)
                deltas['length'].append(row['d_length'])
                deltas['width'].append(row['d_width'])
                g['rows'].append(row)
            refp = {(f['track'], next(x['track'] for x in ref['feats'] if x['id'] == f['pitch_to'])): f for f in ref['feats'] if f.get('pitch') is not None}
            dp = []
            for f in s['feats']:
                if f.get('pitch') is None:
                    continue
                k = (f['track'], next(x['track'] for x in s['feats'] if x['id'] == f['pitch_to']))
                if k in refp:
                    r = refp[k]
                    d = f['pitch'] - r['pitch']
                    dp.append(d)
                    g['pitch'].append(dict(a=k[0], b=k[1], image=s['name'], ref=round(r['pitch'], 1), value=round(f['pitch'], 1), delta=round(d, 1),
                                           u=round(float(np.hypot(f['u_pitch'], r['u_pitch'])), 1)))
            for label, vals in (('Width', deltas['width']), ('Length', deltas['length']), ('Edge roughness (3σ)', deltas['ler']), ('Pitch', dp)):
                if vals:
                    g['stats'].append(dict(metric=label, image=s['name'], **_stat(vals)))
        # Per-image summaries and across-image spread per tracked feature.
        for s, entry in zip([ref] + [x for x in members if x is not ref], g['images']):
            lines = [f for f in s['feats'] if f['kind'] == 'line']
            for key in ('width', 'ler', 'lwr', 'pitch'):
                vals = [f[key] for f in lines if f.get(key) is not None]
                entry['mean_' + key] = round(float(np.mean(vals)), 1) if vals else None
            entry['lines'] = len(lines)
            entry['boxes'] = [dict(track=f.get('track'), id=f['id'], box=f['box'], cx=round(f['cx'], 1), cy=round(f['cy'], 1)) for f in s['feats']]
        if len(members) > 2:
            tracks = {}
            for s in members:
                for f in s['feats']:
                    if f.get('track') and not f['truncated']:
                        tracks.setdefault(f['track'], []).append(f)
            for t, fs in sorted(tracks.items()):
                if len(fs) > 2:
                    w, l = [f['width_caliper'] for f in fs], [f['length'] for f in fs]
                    g['spread'].append(dict(track=t, images=len(fs), mean_width=round(float(np.mean(w)), 1), sd_width=round(float(np.std(w, ddof=1)), 1),
                                            mean_length=round(float(np.mean(l)), 1), sd_length=round(float(np.std(l, ddof=1)), 1)))
        out.append(g)
    return out
