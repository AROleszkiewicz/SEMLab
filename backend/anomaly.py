"""Anomaly screening for lift-off metal patterns written by electron-beam lithography.

Every flag carries a location, a size in nm, a detection confidence and a ranked list of probable
causes. Cause weights start from a prior and are raised or lowered by evidence measured in the image;
they are normalised per flag, so they rank causes against each other and are not calibrated probabilities.
"""
import numpy as np, cv2
from scipy import ndimage

REFS = {
    'chang': ('Chang, J. Vac. Sci. Technol. 12, 1271 (1975): proximity effect from backscattered electrons', 'https://doi.org/10.1116/1.568515'),
    'handbook': ('McCord & Rooks, SPIE Handbook of Microlithography, ch. 2: electron scattering, proximity effect', 'https://www.spiedigitallibrary.org/ebooks/PM/Handbook-of-Microlithography-Micromachining-and-Microfabrication-Volume-1-Microlithography/2/Electron-Beam-Lithography/10.1117/3.2265070.ch2'),
    'gatech': ('Georgia Tech nanolithography note: scattering ranges, about 0.4 µm forward and 0.6 µm backscatter at 10 keV for 0.5 µm resist on Si', 'https://www.nanolithography.gatech.edu/proximity.pdf'),
    'dose': ('Nanotechnology (2024), EBL parameter optimisation: gaps close as dose rises; under-exposure gives broken or lifted-off metal', 'https://iopscience.iop.org/article/10.1088/1361-6528/ad5e89/pdf'),
    'residue': ('Macintyre et al., J. Vac. Sci. Technol. B 27, 2597 (2009): PMMA residues in exposed and developed areas', 'https://pubs.aip.org/jvb/article/27/6/2597/591159/Resist-residues-and-transistor-gate-fabrication'),
    'evap': ('Volmer et al., J. Phys. D 54 (2021): electrons during e-beam evaporation cross-link resist, causing blisters and lift-off residues', 'https://iopscience.iop.org/article/10.1088/1361-6463/abe89b'),
    'cracks': ('J. Vac. Sci. Technol. B 39, 052601 (2021): cracking and blistering of films in PMMA bilayer lift-off', 'https://pubs.aip.org/avs/jvb/article/39/5/052601/1070034/Role-of-electron-and-ion-irradiation-in-a-reliable'),
    'flags': ('Nabity, NPGS lift-off notes: sidewall-coated metal tears and leaves ragged edges and flags', 'https://www.jcnabity.com/liftoff1.htm'),
    'liftoff': ('Lift-off (microtechnology), Wikipedia: retention, ears and redeposition', 'https://en.wikipedia.org/wiki/Lift-off_(microtechnology)'),
    'charging': ('Postek & Vladár, NIST: Does your SEM really tell the truth? Part 4, charging', 'https://www.nist.gov/publications/does-your-sem-really-tell-truth-how-would-you-know-part-4-charging-and-its-mitigation'),
    'drift': ('Postek, Vladár & Cizmar, Proc. SPIE 9173 (2014): Part 3, vibration and drift', 'https://www.nist.gov/publications/search_by_author/1149481?page=1'),
    'corner': ('US patent 9607808: beam blur and proximity effect round pattern corners in e-beam lithography', 'https://patents.google.com/patent/US9607808'),
    'ler': ('IRDS line-edge-roughness white paper: SEM noise and resolution bias roughness measurements', 'https://irds.ieee.org/images/files/pdf/2021/LER_white_paper.pdf'),
}
LIT, FAB, GUESS = 'cited literature', 'fabrication knowledge', 'guess'


def C(name, weight, basis, evidence, *refs):
    return dict(cause=name, weight=float(max(weight, .001)), basis=basis, evidence=[e for e in evidence if e], refs=list(refs))


def rank(cs):
    tot = sum(c['weight'] for c in cs)
    out = sorted(cs, key=lambda c: -c['weight'])
    for c in out:
        c['likelihood'] = round(c.pop('weight') / tot, 2)
        if not c['evidence']:
            c['evidence'], c['basis'] = ['No direct evidence in this image; listed because it is a known cause of this kind of defect.'], GUESS
    return out


def conf(z):
    """Detection confidence from how far the signal exceeds its threshold (z = excess in threshold units)."""
    return round(float(np.clip(1 - np.exp(-max(z, 0)), .05, .98)), 2)


def comps(mask, min_px):
    lab, n = ndimage.label(mask)
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        m = lab[sl] == i + 1
        if m.sum() < min_px:
            continue
        yy, xx = np.nonzero(m)
        pts = np.column_stack([xx + sl[1].start, yy + sl[0].start]).astype(np.float32)
        (cx, cy), (w, h), _ = cv2.minAreaRect(pts)
        out.append(dict(n=int(m.sum()), cx=float(pts[:, 0].mean()), cy=float(pts[:, 1].mean()), long=max(w, h) + 1, short=min(w, h) + 1,
                        box=cv2.boxPoints(((cx, cy), (w + 3, h + 3), _)).round(1).tolist(), mask=m, sl=sl))
    return out


def detect(ctx, m, cfg, proc, d=None, dx=None):
    px = m['pixel'] or 1.0
    H, sm, bg, fg, labels, feats = (ctx[k] for k in ('H', 'sm', 'bg', 'fg', 'labels', 'feats'))
    W, S, contrast = labels.shape[1], labels > 0, fg - bg
    flags, notes = [], []
    whole = [f for f in feats if not f['truncated']]
    u_px = float(np.median([f['u'] for f in feats])) / px if feats else 1.0

    def add(kind, title, x, y, size, size_label, confidence, evidence, causes, box=None, extra=None):
        flags.append(dict(type=kind, title=title, x=round(float(x), 1), y=round(float(y), 1), size=round(float(size), 1), size_label=size_label,
                          confidence=confidence, evidence=evidence, causes=rank(causes), box=box, **(extra or {})))

    # ---- process context: which dose section is in view
    factor, dose_txt, layer = None, '', None
    rows = d['rows'] if d else []
    ok = [r for r in rows if r['status'] == 'matched']
    if rows:
        names = [r['layer'] for r in rows if r['status'] != 'partly in view'] or [r['layer'] for r in rows]
        layer = max(set(names), key=names.count)
        order = proc.get('layers') or []
        if layer in order:
            factor = 1 + proc['step'] * order.index(layer)
            dose_txt = (f"This view matches {layer}, taken as dose section {order.index(layer) + 1}: ×{factor:.2f} = {proc['base'] * factor:.0f} µC/cm² "
                        f"(assumed from the layer order; base {proc['base']:g} µC/cm², step {proc['step']:g}).")
            if d.get('ambiguous'):
                dose_txt += ' The alignment is ambiguous between sections that share this geometry, so the dose assignment is uncertain.'
        else:
            dose_txt = f"This view matches {layer}, which is outside the dose series (dose taken as individually optimised and unknown)."
        notes.append(dose_txt)
    bias = se = None
    if ok:
        dw = np.array([r['d_width'] for r in ok])
        bias = float(dw.mean())
        se = float(dw.std(ddof=1) / np.sqrt(len(dw))) if len(dw) > 1 else float(ok[0]['u'])
    # 'Wider than drawn' as evidence for a cause needs a significant bias that is also at least half a pixel:
    # below that it cannot be told apart from the edge-level choice, which shifts every shape alike and does not average out.
    wide = bias is not None and bias > 2 * se and bias > .5 * px
    bias_txt = f"Matched shapes are on average {bias:+.0f} ± {se:.0f} nm wider than drawn." if bias is not None else ''
    kv = proc.get('kv', 10)
    hi_dose = factor is not None and factor > 1.001

    # ---- 1. merged features (needs the design)
    for b in (d['bridges'] if d else []):
        unresolved = b['gap_px'] < 3
        cs = [C('Over-exposure of the gap by scattered electrons (proximity effect)', .35 * (1.4 if wide else 1) * (1 + 4 * (factor - 1) if factor else 1) * (1.3 if b['gap'] < 600 else .7), LIT,
                [f"The designed gap is {b['gap']:.0f} nm; tabulated scattering ranges at {kv:g} kV are a few hundred nm, so exposed neighbours on both sides add dose to the resist wall between them.",
                 bias_txt if wide else '', dose_txt if hi_dose else '', 'Higher dose is reported to close nanogaps in lift-off metal.'], 'chang', 'gatech', 'dose'),
              C('Over-development thinning the resist wall', .2 * (1.3 if wide else 1), FAB,
                [bias_txt if wide else '', 'One image cannot separate this from over-exposure: compare the same gap across the dose sections; a dose trend points to exposure, a constant offset to development.']),
              C('Metal coating the resist sidewall and tearing at lift-off (too little undercut)', .15 * (1.8 if b['fraction'] < .9 else 1), LIT,
                [f"The gap is filled over {b['fraction'] * 100:.0f} % of its area, i.e. the bridge is partial and irregular, as expected when metal tears rather than breaks cleanly." if b['fraction'] < .9 else ''], 'flags', 'liftoff'),
              C('Resist wall collapsed or detached during development or drying', .1 * (1.6 if b['gap'] < 150 else 1), GUESS,
                [f"A {b['gap']:.0f} nm wide resist wall has a high aspect ratio for typical resist thicknesses (thickness not known here)." if b['gap'] < 150 else '']),
              C('Not a fabrication defect: gap below the image resolution', .04 * (10 if unresolved else .3), FAB,
                [f"The gap spans only {b['gap_px']:.1f} px at {px:g} nm/px; re-image at higher magnification before concluding." if unresolved else f"The gap spans {b['gap_px']:.0f} px, so it is well resolved."])]
        add('Merged features', f"Shapes {b['a']} and {b['b']} merged", b['cx'], b['cy'], b['gap'], f"{b['gap']:.0f} nm gap bridged over {b['span']:.0f} nm",
            conf(b['fraction'] * (2.5 if not unresolved else .5)), f"Printed material fills {b['fraction'] * 100:.0f} % of the designed {b['gap']:.0f} nm gap ({b['area'] / 1e6:.3f} µm²).",
            cs, b['polygon'], dict(shapes=[b['a'], b['b']]))

    # ---- 2. missing or incomplete shapes
    for r in rows:
        cov = r.get('coverage')
        if r['status'] in ('missing', 'split') or (r['status'] == 'matched' and cov is not None and cov < .85 and r['design_area'] * (1 - cov) / (px * px) >= 25):
            lost = r['design_area'] * (1 - (cov or 0))
            cs = [C('Under-exposure or under-development: resist not cleared, so the metal lifted off', .4 * (1.5 if factor is not None and factor <= 1.001 else 1) * (.6 if wide else 1), LIT,
                    ['Under-exposure is reported to give broken or completely lifted-off metal.', dose_txt if factor is not None and factor <= 1.001 else '',
                     'Against: neighbouring shapes are wider than drawn, which does not suggest too little dose.' if wide else ''], 'dose'),
                  C('Resist residue under the metal reducing adhesion', .25, LIT, ['PMMA is known to leave a thin residual layer in developed areas; no descum step can be verified from the image.'], 'residue'),
                  C('Poor adhesion or aggressive lift-off (ultrasound)', .2, GUESS, []),
                  C('Writing error (blanking, stitching) or shape not in the exposed job', .1, GUESS, [])]
            add('Incomplete lift-off pattern' if r['status'] != 'missing' else 'Missing feature', f"Shape {r['id']} {'missing' if r['status'] == 'missing' else 'incomplete'}", r['cx'], r['cy'],
                np.sqrt(lost), f"{lost / 1e6:.3f} µm² not printed", conf(3 * (1 - (cov or 0))), f"Only {100 * (cov or 0):.0f} % of the designed area of shape {r['id']} ({r['layer']}) is printed; status: {r['status']}.", cs, r['box'], dict(shapes=[r['id']]))

    # ---- 3. material where none was designed, or debris-sized objects
    med_area = float(np.median([f['area'] for f in whole])) if whole else 0
    extra = [f for f in whole if d and f['id'] not in dx['l2p']] if d else [f for f in whole if len(whole) >= 4 and f['area'] < .04 * med_area]
    for f in sorted(extra, key=lambda f: -f['area'])[:8]:
        dia = 2 * np.sqrt(f['area'] / np.pi)
        big = d is not None and f['area'] > .5 * med_area
        bright = f['mean'] is not None and f['mean'] > fg + .15 * contrast
        cs = [C('Metal flake redeposited during lift-off', .35 * (.5 if big else 1), LIT, ['Detached film can break into flakes that settle back on the sample.', f"Equivalent diameter {dia:.0f} nm, far smaller than the pattern features." if not big else ''], 'liftoff', 'flags'),
              C('Incomplete lift-off: metal retained on resist that did not dissolve', .25 * (2.5 if big else .6), LIT,
                ['The object is comparable in size to the pattern features.' if big else '', 'Resist cross-linked by stray electrons during evaporation is reported to leave residues after lift-off.'], 'evap', 'liftoff'),
              C('Particle or contamination (before coating, or picked up later)', .25 * (1.5 if bright else 1), FAB, ['It is brighter than the metal features, as charging or tall particles often are.' if bright else '']),
              C('Resist pinhole or scratch that was metallised', .1, GUESS, [])]
        if d:
            cs.append(C('Not a defect: it belongs to a drawing layer that is not selected', .15, FAB, ['Only the selected DXF layers are compared.']))
        add('Residue or particle' if not big else 'Unexpected metal', f"Feature {f['id']} outside the design" if d else f"Small object {f['id']}", f['cx'], f['cy'], dia, f"{f['length']:.0f} × {f['width_caliper']:.0f} nm",
            conf(f['area'] / (px * px) / max(cfg['min_area'], 1) / 2), f"A {f['area'] / 1e6:.4f} µm² object " + ('with no counterpart in the selected design layers.' if d else f"below 4 % of the median feature area ({med_area / 1e6:.3f} µm²); without a design this is judged by size only."), cs, f['box'])

    # ---- 4. spots brighter than the metal level
    inner = cv2.erode(S.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    if inner.sum() > 50:
        vals = sm[inner]
        sig = 1.4826 * float(np.median(np.abs(vals - np.median(vals)))) + 1e-6
        thr = min(float(np.median(vals)) + max(5 * sig, .06 * contrast), 252.0)
        for c in sorted(comps(sm > thr, max(4, int(.0002 * S.sum()))), key=lambda c: -c['n'])[:6]:
            peak = float(sm[c['sl']][c['mask']].max())
            near_edge = not inner[int(c['cy']), int(c['cx'])]
            dia = 2 * np.sqrt(c['n'] / np.pi) * px
            cs = [C('Particle or metal flake lying on the surface', .35, LIT, ['Lift-off debris can redeposit; tall objects give strong secondary-electron emission from their edges.'], 'liftoff'),
                  C('Local charging of a poorly conducting residue', .3 * (1.5 if peak >= 250 else 1), LIT, ['The spot reaches the top of the grey scale.' if peak >= 250 else '', 'Charging changes local secondary-electron yield and can produce bright patches.'], 'charging'),
                  C('Metal "ear" or flag standing up at a feature edge', .2 * (2.2 if near_edge else .4), LIT, ['The spot sits at a feature edge or in a gap, where sidewall metal remains after lift-off.' if near_edge else 'Against: the spot lies in the interior of a feature.'], 'flags', 'liftoff'),
                  C('Film grain or surface topography', .1, GUESS, [])]
            add('Particle', 'Bright spot', c['cx'], c['cy'], dia, f"{c['long'] * px:.0f} × {c['short'] * px:.0f} nm", conf((peak - thr) / max(6 * sig, 1) + .5),
                f"{c['n']} px are brighter than the metal level by more than {max(6 * sig, .12 * contrast):.0f} grey levels (peak {peak:.0f}, metal {np.median(vals):.0f}).", cs, c['box'])

    # ---- 5. dark defects inside metal: cracks and voids
    if d:
        sdi = dx['sd'][2::4, 2::4][:H, :W]
        margin = max(3.0, dx['tol'] + 2 * u_px)
        dark = (sdi < -margin) & ~S & np.isin(dx['ids'], [r['id'] for r in rows if r['status'] in ('matched', 'merged', 'joined in design')])
        found = [c for c in comps(dark, 8) if float((-sdi[c['sl']][c['mask']]).max()) >= margin + 2.5]
    else:
        found = []
        fill = ndimage.binary_fill_holes(S)
        for c in comps(fill & ~S, 12):
            c['hole'] = True
            found.append(c)
        for f in whole:                                             # thin slits cutting into an otherwise compact feature
            if f['area'] / (px * px) < 400:
                continue
            hull = np.zeros((H, W), np.uint8)
            cv2.fillConvexPoly(hull, cv2.convexHull(np.round(f['pts']).astype(np.int32)), 1)
            slits = [c for c in comps(cv2.morphologyEx(((hull > 0) & ~S).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0, 12)
                     if c['long'] >= 3 * c['short'] and c['short'] * px < .15 * f['width_caliper'] and c['long'] * px > .1 * f['width_caliper'] and c['n'] >= 30]
            if 0 < len(slits) <= 4:
                found += sorted(slits, key=lambda c: -c['n'])[:2]
    for c in sorted(found, key=lambda c: -c['n'])[:6]:
        crack = c['long'] >= 3 * c['short'] and not c.get('hole')
        depth = float(fg - sm[c['sl']][c['mask']].min()) / contrast
        if crack:
            cs = [C('Film cracking from resist shrinkage or stress during evaporation', .35, LIT, ['Cracks in evaporated films on PMMA lift-off stacks are reported and linked to electron and ion irradiation of the resist.'], 'cracks'),
                  C('A designed gap that is partly bridged', .05 if d else .4, FAB, ['The design shows metal here, so this is not a gap.' if d else 'No design is loaded; align the DXF to tell a crack from a gap between two shapes.']),
                  C('Metal torn at lift-off', .2, LIT, ['Sidewall-coated metal tears and leaves ragged edges.'], 'flags'),
                  C('Scratch or handling damage', .1, GUESS, [])]
        else:
            cs = [C('Resist residue or particle under the metal: local loss of adhesion', .3, LIT, ['Residual PMMA in developed areas is documented; metal on residue lifts off.'], 'residue'),
                  C('Particle shadowing the area during evaporation', .25, FAB, []),
                  C('Blister in the resist or film that burst', .15, LIT, ['Blistering of metal on PMMA during e-beam evaporation is reported.'], 'evap', 'cracks'),
                  C('Local under-exposure', .15 * (.5 if wide else 1), GUESS, ['Against: neighbouring shapes are wider than drawn.' if wide else ''])]
            if not d:
                cs.append(C('Not a defect: an opening that is part of the pattern', .4, FAB, ['No design is loaded, so intended openings cannot be excluded.']))
        add('Crack' if crack else 'Void', 'Dark line inside metal' if crack else 'Dark area inside metal', c['cx'], c['cy'], c['long'] * px, f"{c['long'] * px:.0f} × {c['short'] * px:.0f} nm",
            conf(depth * 2 * min(c['short'] / 2, 1.5) * (1 if d else .6)), f"{c['n']} px inside {'designed' if d else 'detected'} metal fall {depth * 100:.0f} % of the way to the background level.", cs, c['box'])

    # ---- 6. local edge notches and protrusions against the design
    edge = []
    if d:
        for r in ok:
            pts, e = dx['per'][r['feature']]
            if len(e) < 30:
                continue
            dev = e - np.median(e)
            mad = 1.4826 * float(np.median(np.abs(dev)))
            thr = max(2.5 * u_px, 4 * mad, 1.5)
            sharp = dx['sharp'].get(r['id'])
            if sharp is not None and len(sharp):
                rc = max(3.0, 1.5 * (r.get('corner_radius') or 0) / px, .12 * np.sqrt(r['design_area']) / px)
                dev = np.where(np.sqrt(((pts[:, None] - sharp[None]) ** 2).sum(2)).min(1) < rc, 0, dev)
            for sign in (1, -1):
                lab, n = ndimage.label(sign * dev > thr)
                for i in range(1, n + 1):
                    idx = np.nonzero(lab == i)[0]
                    if len(idx) < 4:
                        continue
                    seg = pts[idx]
                    edge.append((float(np.abs(dev[idx]).max() / thr), sign, r, seg, float(np.abs(dev[idx]).max()), float(np.sqrt((np.diff(seg, axis=0) ** 2).sum(1)).sum())))
    for z, sign, r, seg, depth, length in sorted(edge, key=lambda x: -x[0])[:6]:
        x, y = seg.mean(0)
        if sign > 0:
            cs = [C('Metal flag: sidewall-coated metal left attached at lift-off', .4, LIT, ['Protrusions at feature edges are the typical signature of too little undercut.'], 'flags', 'liftoff'),
                  C('Local over-exposure from a neighbouring shape (proximity effect)', .25, LIT, [dose_txt if hi_dose else ''], 'chang'),
                  C('Redeposited flake touching the edge', .2, LIT, [], 'liftoff'),
                  C('Resist edge defect before metallisation', .1, GUESS, [])]
        else:
            cs = [C('Metal torn away at lift-off', .3, LIT, ['Tearing leaves ragged, locally recessed edges.'], 'flags'),
                  C('Residue or particle blocking deposition or adhesion at the edge', .25, LIT, [], 'residue'),
                  C('Local dose deficit (shot noise, beam blanking, stitching)', .15, GUESS, []),
                  C('Blister or resist deformation during evaporation', .15, LIT, [], 'evap')]
        add('Edge protrusion' if sign > 0 else 'Edge notch', f"Shape {r['id']} edge {'bulges out' if sign > 0 else 'is recessed'}", x, y, depth * px, f"{depth * px:.0f} nm deep over {length * px:.0f} nm",
            conf(z - 1 + .3), f"The edge of shape {r['id']} deviates by up to {depth * px:.0f} nm from that shape's median edge position over {length * px:.0f} nm; corners are excluded.",
            cs, cv2.boxPoints(cv2.minAreaRect(seg.astype(np.float32))).round(1).tolist(), dict(shapes=[r['id']]))

    # ---- 7. rounded corners
    rc = [f for f in whole if f['corner_radius'] is not None]
    if rc:
        r_med = float(np.median([f['corner_radius'] for f in rc]))
        worst = max(rc, key=lambda f: f['corner_radius'])
        rpx = r_med / px
        if rpx > 3:
            cs = [C('Beam blur and forward scattering, with less backscatter dose at outer corners', .45, LIT,
                    [f"Median corner radius {r_med:.0f} nm on {len(rc)} rectangular features.", f"Tabulated forward-scattering range at {kv:g} kV is about 0.4 µm for 0.5 µm resist (resist thickness not known here), the same order as the radius."], 'corner', 'gatech'),
                  C('Under-exposure at corners', .15 * (1.5 if factor is not None and factor <= 1.001 else .8) * (.6 if wide else 1), FAB, [dose_txt if factor is not None else '', 'Against: shapes are wider than drawn overall.' if wide else '']),
                  C('Isotropic resist development and shadowing in the lift-off profile', .2, FAB, []),
                  C('Imaging: SEM spot size and the smoothing used for edge detection', .15 * (3 if rpx < 6 else .5), FAB, [f"The radius is only {rpx:.1f} px; smoothing with σ = {cfg['sigma']:g} px alone rounds corners by about 1–2 px." if rpx < 6 else f"The radius spans {rpx:.0f} px, well above the smoothing."], 'ler')]
            add('Rounded corners', f"Rounded corners on {len(rc)} features", worst['cx'], worst['cy'], r_med, f"median radius {r_med:.0f} nm, largest {worst['corner_radius']:.0f} nm", conf((rpx - 3) / 4),
                f"Radius estimated from the pull-back of the outline at the four corners of each rectangular feature; marker on feature {worst['id']} (largest).", cs, worst['box'])

    # ---- 8. size, scale and distortion against the design
    if ok and bias is not None and abs(bias) > 2 * se and abs(bias) > .5 * np.median([r['u'] for r in ok]) / np.sqrt(len(ok)):
        r0 = max(ok, key=lambda r: abs(r['d_width']))
        scale = (d.get('registration') or {}).get('scale_ratio')
        scale = scale if scale and np.isfinite(scale) else None
        up = bias > 0
        cs = [C(('Over' if up else 'Under') + '-exposure, including proximity dose from neighbours', .35 * (1 + 4 * (factor - 1) if factor and up else 1), LIT,
                [dose_txt, 'To confirm, compare this bias across the dose sections: it should grow with dose.'], 'chang', 'dose'),
              C(('Over' if up else 'Under') + '-development', .2, FAB, ['A bias that is the same in every dose section would point here.']),
              C('Measurement bias: SEM edge brightening and the choice of edge level', .25 * (2 if abs(bias) < 1.5 * px else 1), FAB,
                [f"The bias is {abs(bias) / px:.1f} px at {px:g} nm/px." , 'The stated uncertainty excludes edge bloom and pixel-size calibration.'], 'charging'),
              C('Pixel-size or write-field scale error', .1 * (2 if scale and abs(scale - 1) > .004 else 1), FAB,
                [f"Feature centres fit a scale of {scale:.4f} relative to the drawing, which explains about {abs(scale - 1) * np.median([r['design_width'] for r in ok]):.0f} nm of a typical width." if scale else '']),
              C('Lateral spread of evaporated metal under the resist overhang', .1 if up else .01, GUESS, [])]
        add('Width deviation', f"Features {'wider' if up else 'narrower'} than designed", r0['cx'], r0['cy'], abs(bias), f"{bias:+.0f} ± {se:.0f} nm mean (n = {len(ok)})", conf(abs(bias) / (2 * se) - .5),
            f"Mean width minus design over {len(ok)} matched shapes; the marker is on shape {r0['id']} ({r0['d_width']:+.0f} nm). Thickness cannot be measured from a top-view SE image.", cs, r0['box'])
        for r in sorted([r for r in ok if abs(r['d_width'] - bias) > 3 * r['u'] and r['shape'] == 'rectangle'], key=lambda r: -abs(r['d_width'] - bias))[:4]:
            cs = [C('Local dose difference (proximity to dense or large neighbours)', .35, LIT, ['The deviation differs from the image-wide bias, so it is specific to this shape or its surroundings.'], 'chang'),
                  C('Partly merged or partly lifted-off feature', .3, FAB, []), C('Segmentation: neighbouring feature or noise included in the outline', .25, FAB, [])]
            add('Width deviation', f"Shape {r['id']} width outlier", r['cx'], r['cy'], abs(r['d_width']), f"{r['d_width']:+.0f} ± {r['u']:.0f} nm vs design {r['design_width']:.0f} nm", conf(abs(r['d_width'] - bias) / (3 * r['u']) - .7),
                f"Differs from the mean bias ({bias:+.0f} nm) by more than three times its uncertainty.", cs, r['box'], dict(shapes=[r['id']]))
    if d:
        reg = d.get('registration') or {}
        sc = reg.get('scale_ratio')
        if sc and np.isfinite(sc) and reg.get('inliers', 0) >= 5 and abs(sc - 1) > .004:
            cs = [C('SEM magnification (pixel-size) calibration', .45, FAB, ['Centre-to-centre distances do not depend on dose or development, so a uniform scale difference is not a lithography bias.'], 'drift'),
                  C('Write-field scaling of the exposure tool', .3, FAB, ['Would give the same factor in every image of this sample; check against a calibration standard.'], 'handbook'),
                  C('Drift during the image scan', .15, LIT, ['Drift usually stretches one axis only.'], 'drift'), C('Thermal or substrate deformation', .05, GUESS, [])]
            add('Pattern distortion', 'Uniform scale difference', W / 2, H / 2, abs(sc - 1) * W * px, f"{(sc - 1) * 100:+.2f} % ({abs(sc - 1) * W * px:.0f} nm across the field)", conf(abs(sc - 1) / .004 - .5),
                f"Rigid fit of {reg['inliers']} feature centres to the design gives scale {sc:.4f}.", cs)
        an = []
        for r in ok:
            f = dx['byid'][r['feature']]
            if r['shape'] != 'rectangle':
                continue
            c = abs(np.cos(np.deg2rad(f['angle'])))
            if c > .94 or c < .34:
                an.append((r['d_length'], r['d_width']) if c > .94 else (r['d_width'], r['d_length']))
        if len(an) >= 2:
            an = np.array(an)
            diff = an[:, 1] - an[:, 0]
            s_ = float(diff.std(ddof=1) / np.sqrt(len(diff)))
            if abs(diff.mean()) > 3 * max(s_, u_px * px / np.sqrt(len(diff))):
                ax = 'vertical' if diff.mean() > 0 else 'horizontal'
                cs = [C('Astigmatic or elongated beam, or stage drift, during exposure', .3, FAB, ['A size-independent extra growth along one axis acts on the edges, not on the scale.']),
                      C('Drift or charging along one scan axis while imaging', .3, LIT, ['Image drift and charging distort one axis preferentially.'], 'drift', 'charging'),
                      C('SEM edge brightening differs for edges along and across the fast-scan direction', .25, FAB, ['A known imaging artefact; it adds a constant offset per edge.']),
                      C('Anisotropic write-field scaling', .1, GUESS, ['Against: that would scale with feature size.'])]
                add('Pattern distortion', f"Features grow more along the {ax} image axis", W / 2, H / 2, abs(diff.mean()), f"{abs(diff.mean()):.0f} ± {s_:.0f} nm more along {ax}", conf(abs(diff.mean()) / (3 * max(s_, 1)) - .5),
                    f"Over {len(an)} matched rectangles the size excess is {an[:, 0].mean():+.0f} nm along image x and {an[:, 1].mean():+.0f} nm along image y.", cs)

    # ---- 9. brightness outliers (the only, weak, proxy for thickness in a top-view image)
    br = [f for f in whole if f['mean'] is not None and f['area'] / (px * px) >= 60]
    if len(br) >= 5:
        mv = np.array([f['mean'] for f in br])
        med, mad = float(np.median(mv)), 1.4826 * float(np.median(np.abs(mv - np.median(mv))))
        thr = max(4 * mad, .1 * contrast)
        for f in sorted([f for f in br if abs(f['mean'] - med) > thr], key=lambda f: -abs(f['mean'] - med))[:4]:
            narrow = f['width_caliper'] / px < 8
            cs = [C('Edge effect: narrow features emit more secondary electrons per area', .35 * (2 if narrow and f['mean'] > med else .4), FAB, [f"The feature is only {f['width_caliper'] / px:.1f} px wide." if narrow else '']),
                  C('Different metal thickness or coverage', .2, GUESS, ['Secondary-electron brightness is not a thickness measurement; check with a height profile (AFM or profilometer).']),
                  C('Residue or contamination film on the feature', .2, LIT, [], 'residue'), C('Local charging', .2, LIT, [], 'charging')]
            add('Brightness deviation', f"Feature {f['id']} {'brighter' if f['mean'] > med else 'darker'} than the others", f['cx'], f['cy'], f['length'], f"{f['mean'] - med:+.0f} grey levels over {f['length']:.0f} × {f['width_caliper']:.0f} nm",
                min(.5, conf(abs(f['mean'] - med) / thr - .7)), f"Mean level {f['mean']:.0f} against a median of {med:.0f} over {len(br)} features (threshold ±{thr:.0f}). Possible thickness or material difference; confidence is capped because brightness is an indirect indicator.", cs, f['box'])

    # ---- 10. imaging artefacts: saturation and scan-line steps
    raw = ctx.get('raw')
    if raw is not None:
        sat = float((raw[:H] >= 255).mean())
        if sat > .005:
            add('Charging or saturation', 'Saturated pixels', W / 2, H / 2, np.sqrt(sat * H * W) * px, f"{sat * 100:.1f} % of pixels at the grey-scale limit", conf(sat / .005 - .5),
                'Edges inside saturated areas cannot be located reliably.', [C('Detector gain or contrast set too high', .5, FAB, []), C('Specimen charging', .35, LIT, [], 'charging'), C('Very tall or tilted features', .1, GUESS, [])])
    bgm = ~cv2.dilate(S.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
    cnt = bgm.sum(1)
    use = cnt > W / 4
    if use.sum() > 60:
        rm = np.where(use, (sm * bgm).sum(1) / np.maximum(cnt, 1), np.nan)
        rm = np.interp(np.arange(H), np.nonzero(use)[0], rm[use])
        res = rm - ndimage.median_filter(rm, 31, mode='nearest')
        sg = 1.4826 * float(np.median(np.abs(res))) + 1e-6
        bad = (np.abs(res) > max(6 * sg, .03 * contrast)) & use
        if bad.sum() >= 2:
            ys = np.nonzero(bad)[0]
            cs = [C('Specimen charging changing the signal between scan lines', .5, LIT, ['Steps follow the scan lines and the substrate between metal features may be insulating.'], 'charging'),
                  C('Beam-current or detector instability', .25, FAB, []), C('Vibration or electromagnetic interference', .15, LIT, [], 'drift'), C('Contamination build-up during the scan', .1, GUESS, [])]
            add('Charging or drift', 'Brightness steps along scan lines', W / 2, float(ys.mean()), len(ys) * px, f"{len(ys)} scan lines, up to {np.abs(res[bad]).max():.1f} grey levels", conf(np.abs(res[bad]).max() / max(6 * sg, .03 * contrast) - .6),
                f"Background rows {ys.min()}–{ys.max()} deviate from their neighbours by more than six times the row-to-row noise.", cs, [[0, float(ys.min())], [W, float(ys.min())], [W, float(ys.max()) + 1], [0, float(ys.max()) + 1]])

    flags.sort(key=lambda f: -f['confidence'])
    for i, f in enumerate(flags):
        f['id'] = i + 1
        f['x_nm'], f['y_nm'] = round(f['x'] * px, 0), round(f['y'] * px, 0)
        if d:
            q = np.linalg.solve(dx['A'], np.array([f['x'], f['y']]) - dx['t'])
            f['design_xy'] = [round(float(q[0]), 3), round(float(q[1]), 3)]
    used = sorted({r for f in flags for c in f['causes'] for r in c['refs']})
    if not d:
        notes.append('No design alignment was used: merged features, missing shapes, width deviations and pattern distortion can only be checked after aligning the DXF.')
    notes.append('Assumed process: positive resist, metal lift-off, bright areas are metal. Brightness is not a thickness measurement.')
    return flags, {k: dict(label=REFS[k][0], url=REFS[k][1]) for k in used}, notes
