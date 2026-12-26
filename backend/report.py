"""Reports: CSV rows for every result type and a PDF with metadata, plots and method text (reportlab, no matplotlib)."""
import io
import math
from datetime import datetime
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

HEADER = ['Image', 'Measurement', 'Value', 'Uncertainty', 'Unit', 'Detail']
BLUE, ORANGE, GREY = colors.HexColor('#1d6fd6'), colors.HexColor('#d9480f'), colors.HexColor('#8a94a6')


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _unit(e, key=None, default=''):
    return e.get(key) if key and isinstance(e.get(key), str) else default


# Scalar extras: key -> (label, unit resolver). Anything numeric not listed and not skipped is still exported by name.
GREY_LEVEL = lambda e: 'grey level'  # noqa: E731
SAME = lambda e: e.get('unit', '')  # noqa: E731
EXTRAS = {
    'cd': ('Critical dimension (mean width)', SAME), 'cd_sd': ('CD standard deviation', SAME),
    'ler_left': ('LER left (3σ)', SAME), 'ler_right': ('LER right (3σ)', SAME),
    'dx': ('Shift x', SAME), 'dy': ('Shift y', SAME), 'dx_px': ('Shift x', lambda e: 'px'), 'dy_px': ('Shift y', lambda e: 'px'),
    'response': ('Correlation peak response', lambda e: ''), 'confidence': ('Confidence', lambda e: ''),
    'density': ('Number density', lambda e: _unit(e, 'density_unit')), 'nn_mean': ('Mean nearest-neighbour distance', lambda e: _unit(e, 'nn_unit')),
    'area_fraction': ('Area fraction', lambda e: '%'), 'area': ('Area', lambda e: _unit(e, 'area_unit')), 'regions': ('Regions', lambda e: ''),
    'coherency': ('Coherency', lambda e: ''), 'sigma': ('Structure-tensor scale', lambda e: 'px'),
    'rms': ('RMS roughness', GREY_LEVEL), 'variance_from_psd': ('Variance from PSD', lambda e: 'grey level²'),
    'peak_k': ('Peak spatial frequency', lambda e: _unit(e, 'k_unit')), 'angle': ('Angle', lambda e: '°'),
    'n': ('Samples', lambda e: ''), 'sd': ('Standard deviation', lambda e: e.get('unit', '') if e.get('kind') == 'thickness' else 'grey level'),
    'min': ('Minimum', lambda e: e.get('unit', '') if e.get('kind') == 'thickness' else 'grey level'),
    'max': ('Maximum', lambda e: e.get('unit', '') if e.get('kind') == 'thickness' else 'grey level'),
    'mean': ('Mean grey level', GREY_LEVEL), 'tilt_deg': ('Stage tilt', lambda e: '°'), 'tilt_factor': ('Tilt correction factor', lambda e: ''),
    'area_um2': ('Area', lambda e: 'µm²'), 'area_px': ('Area', lambda e: 'px²'), 'perimeter': ('Perimeter', lambda e: _unit(e, 'perimeter_unit')),
    'perimeter_px': ('Perimeter', lambda e: 'px'), 'pixels': ('Pixels', lambda e: ''), 'length_px': ('Length', lambda e: 'px'),
    'width': ('Averaging band', lambda e: 'px'), 'width_nm': ('Averaging band', lambda e: 'nm'), 'half_size_px': ('ACF window half size', lambda e: 'px'),
    'G_intercept': ('Grain size number G (intercept)', lambda e: ''), 'G_planimetric': ('Grain size number G (planimetric)', lambda e: ''), 'grains': ('Grains', lambda e: ''),
    'pixel_new': ('Corrected pixel size', lambda e: 'nm/px'), 'u_rel': ('Relative uncertainty of the pixel size', lambda e: ''), 'scale': ('Pixel size correction factor', lambda e: ''),
    'known_pitch': ('Known pitch', lambda e: 'nm'), 'u_known': ('Uncertainty of the known pitch', lambda e: 'nm'), 'period_px': ('Measured pitch', lambda e: 'px'),
    'u_period_px': ('Uncertainty of the measured pitch', lambda e: 'px'), 'direction': ('Direction across the lines', lambda e: '°'), 'periods': ('Periods in the field', lambda e: ''),
    'bin': ('Frequency bin', lambda e: _unit(e, 'bin_unit')), 'threshold': ('Threshold', lambda e: 'grey level'),
}
SKIP = {'value', 'u', 'data_height', 'vertices', 'with_design', 'category', 'step'}
PARTICLE = (('ecd', 'ECD', 'size'), ('area', 'area', 'area'), ('feret_max', 'Feret max', 'size'), ('feret_min', 'Feret min', 'size'),
            ('circularity', 'circularity', None), ('aspect_ratio', 'aspect ratio', None), ('solidity', 'solidity', None))
SERIES = (('x', 'series', 'sd', 'x_unit'), ('k', 'psd', None, 'k_unit'), ('r', 'acf_radial', None, 'unit'))


def _r(x, d=4):
    return round(x, d) if _num(x) else ('' if x is None else x)


def base_rows(e):
    """Headline value, named stats and scalar extras of one result."""
    im, nm = e.get('image', ''), e.get('name', 'Result')
    rows = [[im, nm, _r(e.get('value')), _r(e.get('u')), e.get('unit', ''), e.get('method', '')]]
    st = e.get('stats')
    if isinstance(st, list):
        rows += [[im, s.get('name', ''), _r(s.get('value')), _r(s.get('u')), s.get('unit', ''), ''] for s in st if isinstance(s, dict)]
    elif isinstance(st, dict):
        rows += [[im, f'{nm}: {k}', _r(v), '', 'grey level' if k not in ('n',) else '', ''] for k, v in st.items() if _num(v)]
    b = e.get('budget')
    if isinstance(b, dict) and _num(b.get('combined')):
        for k,val in {'measurement':b.get('measurement'),'calibration':b.get('calibration'),**(b.get('extra') or {})}.items():
            if _num(val):
                rows.append([im,f'{nm}: uncertainty ({k})',val,'',b.get('unit',''),'1σ'])
        rows.append([im, f'{nm}: combined with pixel-size uncertainty', _r(e.get('value')), _r(b['combined']), e.get('unit', ''), f"measurement {_r(b.get('measurement')) or 'not given'}, calibration {_r(b.get('calibration'))}, expanded (k = 2) {_r(b.get('expanded'))}"])
    for k, v in e.items():
        if k in SKIP or k == 'stats':
            continue
        if k in EXTRAS and (_num(v) or (k == 'confidence' and isinstance(v, str))):
            lab, un = EXTRAS[k]
            rows.append([im, lab, _r(v), '', un(e), ''])
        elif k not in EXTRAS and _num(v):
            rows.append([im, f'{nm}: {k}', _r(v), '', '', ''])
    ub = e.get('unbiased')
    if isinstance(ub, dict):
        for k, lab in (('ler_left', 'LER left unbiased (3σ)'), ('ler_right', 'LER right unbiased (3σ)'), ('lwr', 'LWR unbiased (3σ)')):
            if _num(ub.get(k)):
                rows.append([im, lab, _r(ub[k]), '', e.get('unit', ''), 'SEM noise subtracted'])
    return rows


def detail_rows(e):
    """Per-item tables of one result (features, particles, peaks, design rows, anomalies, fits, ...)."""
    im, nm, out = e.get('image', ''), e.get('name', 'Result'), []
    for i, row in enumerate(e.get('records') or [],1):
        if isinstance(row,dict):
            for key,value in row.items():
                out.append([im,f'{nm} #{i}: {key}',value if _num(value) else '', '', '', '' if _num(value) else str(value)])
    for f in e.get('features') or []:
        for k, label in (('length', 'Length'), ('width', 'Width'), ('ler', 'Edge roughness 3σ'), ('pitch', 'Pitch to next line')):
            if f.get(k) is not None:
                out.append([im, f"Feature {f['id']} {label}", f[k], f.get('u_pitch') if k == 'pitch' else ('' if k == 'ler' else f.get('u', '')),
                            e.get('features_unit', 'nm'), f.get('kind', '')])
    for r in e.get('rows') or []:
        name = f"{r['layer']} shape {r['id']}"
        if r['status'] != 'matched':
            out.append([im, name, '', '', '', r['status'] + (' with shape ' + ', '.join(map(str, r['merged_with'])) if r.get('merged_with') else '')])
            continue
        for k in ('length', 'width'):
            out.append([im, f'{name} {k} measured', r[k], r['u'], 'nm', f"design {r['design_' + k]} nm; difference {r['d_' + k]} nm"])
        if r.get('area') is not None:
            out.append([im, f"{name} area measured ({r.get('shape', '')})", r['area'], r['u_area'], 'nm²', f"design {r['design_area']} nm²"])
    for b in e.get('bridges') or []:
        out.append([im, f"Merged area between shapes {b['a']} and {b['b']}", b['area'], '', 'nm²',
                    f"designed gap {b['gap']} nm, {round(b['fraction'] * 100)} % filled, at pixel ({b['cx']}, {b['cy']})"])
    for f in e.get('flags') or []:
        c = (f.get('causes') or [{}])[0]
        out.append([im, f"Anomaly {f['id']}: {f['type']}", f.get('size', ''), '', 'nm',
                    f"{f.get('title', '')}; {f.get('size_label', '')}; at x {f.get('x_nm')} nm, y {f.get('y_nm')} nm; confidence {f.get('confidence')}"
                    + (f"; most probable cause: {c.get('cause')} ({c.get('likelihood')}, {c.get('basis')})" if c else '')])
    for n in e.get('notes') or []:
        if isinstance(n, str):
            out.append([im, f'{nm}: note', '', '', '', n])
    fit = e.get('fit') if isinstance(e.get('fit'), dict) else None
    for pa in (fit or {}).get('params', []):
        out.append([im, f"{nm} {fit['model']} fit: {pa['name']}", _r(pa.get('value')), _r(pa.get('u')),
                    {'x': e.get('x_unit', 'px'), 'y': 'intensity'}.get(pa.get('unit'), pa.get('unit', '')),
                    f"R² {fit['r2']:.4f}; band {e.get('width', 1)} px; 1σ fit error" if _num(fit.get('r2')) else '1σ fit error'])
    xu = e.get('x_unit', 'px')
    for q in (fit or {}).get('steps') or []:
        out.append([im, f"{nm} step fit: {q['kind']} {q['index']}", _r(q['width']), _r(q.get('u')), xu,
                    f"from {_r(q['start'], 2)} to {_r(q['end'], 2)} {xu}; 50 % edges; 1σ fit error"])
    for q in (fit or {}).get('edges') or []:
        out.append([im, f"{nm} step fit: edge {q['index']} ({q['direction']})", _r(q['position']), _r(q.get('u')), xu,
                    f"10–90 % width {_r(q['width_1090'], 3)} {xu}; height {_r(q['height'], 3)}"])
    for q in e.get('pitch') or []:
        out.append([im, f"{q['layer']} pitch {q['a']}-{q['b']} measured", q['measured'], q['u'], 'nm', f"design {q['design']} nm; difference {q['delta']} nm"])
    if e.get('kind') == 'particles':
        units = {'size': e.get('size_unit', e.get('unit', '')), 'area': e.get('area_unit', ''), None: ''}
        for q in e.get('particles') or []:
            where = f"at ({q.get('x')}, {q.get('y')}) px" + ('; touches the image edge' if q.get('edge') else '')
            for k, lab, u in PARTICLE:
                if _num(q.get(k)):
                    out.append([im, f"Particle {q['id']} {lab}", _r(q[k]), '', units[u], where])
    for i, q in enumerate(e.get('peaks') or [], 1):
        out.append([im, f'FFT peak {i} period', _r(q.get('period')), _r(q.get('u')), e.get('unit', ''),
                    f"line angle {q.get('line_angle')}°, significance {q.get('significance')}, confidence {q.get('confidence')}"
                    + (f", harmonic of peak {q['harmonic']}" if q.get('harmonic') else '')])
    if e.get('kind') == 'thickness':
        for i, v in enumerate(e.get('values') or [], 1):
            out.append([im, f'Thickness line {i}', _r(v), '', e.get('unit', ''), ''])
        for i in e.get('skipped') or []:
            out.append([im, f'Thickness line {i + 1 if isinstance(i, int) else i}', '', '', '', 'skipped: no film interfaces found'])
    for c in e.get('counts') or []:
        if isinstance(c, dict):
            out.append([im, f"{c.get('name')} count", c.get('count'), '', 'counts', f"category {c.get('category')}"])
    for el in e.get('elements') or []:
        if isinstance(el, dict):
            out.append([im, f"{el.get('element')} area ≥ threshold", _r(el.get('area_fraction')), '', '%', el.get('file', '')])
            for k, v in (el.get('roi') or {}).items() if isinstance(el.get('roi'), dict) else []:
                out.append([im, f"{el.get('element')} area in ROI {k}", _r(v), '', '%', ''])
    if e.get('kind') == 'eds':
        for q in e.get('particles') or []:
            means = ', '.join(f'{k} {v}' for k, v in (q.get('means') or {}).items())
            out.append([im, f"EDS particle {q.get('id')} dominant element", '', '', '', f"{q.get('dominant')}; mean relative intensities {means}"])
    lat = e.get('lattice')
    if isinstance(lat, dict):
        for k, v in lat.items():
            if _num(v):
                out.append([im, f'Lattice {k}', _r(v), '', '', ''])
    return out


def series_rows(e):
    im, nm, out = e.get('image', ''), e.get('name', 'Result'), []
    for xk, yk, sk, uk in SERIES:
        x, y = e.get(xk), e.get(yk)
        if isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
            sd = e.get(sk) if sk and isinstance(e.get(sk), list) and len(e[sk]) == len(y) else None
            for i, (a, b) in enumerate(zip(x, y)):
                out.append([im, f'{nm} series {i}', _r(b, 6), _r(sd[i], 6) if sd else '', '', f"x = {_r(a, 6)} {e.get(uk, '')}"])
            break
    return out


def csv_rows(entries, series=False):
    """Every result as rows of Image, Measurement, Value, Uncertainty, Unit, Detail: summaries first, then detail tables."""
    ents = [e for e in entries if isinstance(e, dict)]
    rows = [HEADER]
    for e in ents:
        rows += base_rows(e)
    for e in ents:
        rows += detail_rows(e)
        if series:
            rows += series_rows(e)
    return rows


# ---------------------------------------------------------------- PDF

_FONTS = Path(__file__).with_name('fonts')
FONT, BOLD = 'Helvetica', 'Helvetica-Bold'
try:
    pdfmetrics.registerFont(TTFont('DejaVu', str(_FONTS / 'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('DejaVu-Bold', str(_FONTS / 'DejaVuSans-Bold.ttf')))
    from reportlab.lib.fonts import addMapping
    addMapping('DejaVu', 0, 0, 'DejaVu'); addMapping('DejaVu', 1, 0, 'DejaVu-Bold')
    addMapping('DejaVu', 0, 1, 'DejaVu'); addMapping('DejaVu', 1, 1, 'DejaVu-Bold')
    FONT, BOLD = 'DejaVu', 'DejaVu-Bold'
except Exception:  # pragma: no cover - fonts ship with SEMLab; fall back to Latin-1 Helvetica
    pass
ST = {
    'title': ParagraphStyle('t', fontName=BOLD, fontSize=18, leading=22, spaceAfter=4),
    'h1': ParagraphStyle('h1', fontName=BOLD, fontSize=14, leading=18, spaceBefore=6, spaceAfter=6),
    'h2': ParagraphStyle('h2', fontName=BOLD, fontSize=11, leading=14, spaceBefore=10, spaceAfter=3),
    'body': ParagraphStyle('b', fontName=FONT, fontSize=9, leading=12),
    'indent': ParagraphStyle('i', fontName=FONT, fontSize=9, leading=12, leftIndent=10),
    'small': ParagraphStyle('s', fontName=FONT, fontSize=7.5, leading=10, textColor=colors.HexColor('#4a5568')),
}


def _p(text, style='body'):
    return Paragraph(escape(str(text)), ST[style])


def _fmt(v, d=4):
    if not _num(v):
        return '' if v is None else str(v)
    if v == 0 or 1e-3 <= abs(v) < 1e7:
        return f'{round(v, d - 1 - math.floor(math.log10(abs(v)))) if v else 0:.10g}'
    return f'{v:.{d - 1}e}'


SUP = str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹')


def ticks(lo, hi, n=5):
    """1-2-5 ticks covering [lo, hi]."""
    if not (math.isfinite(lo) and math.isfinite(hi)) or hi <= lo:
        return [lo]
    raw = (hi - lo) / n
    p = 10 ** math.floor(math.log10(raw))
    step = next(s * p for s in (1, 2, 5, 10) if s * p >= raw)
    t, out = math.ceil(lo / step) * step, []
    while t <= hi + step * 1e-9:
        out.append(round(t, 12))
        t += step
    return out


def plot(title, curves, xlabel='', ylabel='', bars=None, logx=False, logy=False, w=480, h=190):
    """Line/bar plot as a reportlab Drawing. curves: [(xs, ys, colour, dashed)]; bars: (edges, counts)."""
    tr = lambda v, lg: math.log10(v) if lg else v  # noqa: E731
    pts = []
    for xs, ys, col, dash in curves:
        q = [(tr(a, logx), tr(b, logy)) for a, b in zip(xs or [], ys or []) if _num(a) and _num(b) and (a > 0 or not logx) and (b > 0 or not logy)]
        if len(q) > 1:
            pts.append((q, col, dash))
    if bars:
        ed, ct = bars
        if len(ed) == len(ct) + 1 and all(_num(v) for v in [*ed, *ct]) and ct:
            pts.append(([(ed[0], 0), (ed[-1], max(ct) or 1)], None, None))
        else:
            bars = None
    if not pts:
        return None
    xs = [p[0] for q, *_ in pts for p in q]
    ys = [p[1] for q, *_ in pts for p in q]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if bars:
        y0 = 0
    if y1 - y0 < 1e-12 * max(1, abs(y1)):
        y0, y1 = y0 - 1, y1 + 1
    if x1 <= x0:
        x1 = x0 + 1
    pad = 0.04 * (y1 - y0)
    y0, y1 = (y0 if bars else y0 - pad), y1 + pad
    L, B, R, T = 52, 34, w - 10, h - 34
    X = lambda v: L + (v - x0) / (x1 - x0) * (R - L)  # noqa: E731
    Y = lambda v: B + (v - y0) / (y1 - y0) * (T - B)  # noqa: E731
    d = Drawing(w, h)
    d.add(String(0, h - 11, title, fontName=BOLD, fontSize=9))
    lab = lambda v, lg: ('10' + str(int(v)).translate(SUP)) if lg else f'{v:g}'  # noqa: E731
    tk = lambda a, b, n, lg: [float(t) for t in range(math.ceil(a), math.floor(b) + 1)] if lg and b - a >= 1 else ticks(a, b, n)  # noqa: E731
    for t in tk(y0, y1, 4, logy):
        d.add(Line(L, Y(t), R, Y(t), strokeColor=colors.HexColor('#e2e8f0'), strokeWidth=0.5))
        d.add(String(L - 4, Y(t) - 3, lab(t, logy and t == int(t)), fontName=FONT, fontSize=7, textAnchor='end'))
    for t in tk(x0, x1, 6, logx):
        d.add(Line(X(t), B, X(t), B - 3, strokeColor=GREY, strokeWidth=0.5))
        d.add(String(X(t), B - 12, lab(t, logx and t == int(t)), fontName=FONT, fontSize=7, textAnchor='middle'))
    d.add(Line(L, B, R, B, strokeColor=GREY, strokeWidth=0.7))
    d.add(Line(L, B, L, T, strokeColor=GREY, strokeWidth=0.7))
    d.add(String((L + R) / 2, 4, xlabel, fontName=FONT, fontSize=7.5, textAnchor='middle'))
    d.add(String(L - 4, T + 8, ylabel, fontName=FONT, fontSize=7.5, textAnchor='start'))
    if bars:
        ed, ct = bars
        gap = 1 if (R - L) / max(len(ct), 1) > 6 else 0
        for a, b, c in zip(ed, ed[1:], ct):
            if c > 0:
                d.add(Rect(X(a) + gap / 2, B, max(X(b) - X(a) - gap, 0.3), Y(c) - B, fillColor=BLUE, strokeColor=None, strokeWidth=0))
    for q, col, dash in pts:
        if col is None:
            continue
        d.add(PolyLine([v for p in q for v in (X(p[0]), Y(p[1]))], strokeColor=col, strokeWidth=1.2 if not dash else 1,
                       strokeDashArray=[3, 2] if dash else None))
    return d


def plots_for(e):
    """The plots that belong to one result."""
    nm, k, out = e.get('name', 'Result'), e.get('kind'), []
    if isinstance(e.get('x'), list) and isinstance(e.get('series'), list):
        cur = [(e['x'], e['series'], BLUE, False)]
        fit = e.get('fit') if isinstance(e.get('fit'), dict) else None
        if fit and isinstance(fit.get('curve'), list):
            c = [p for p in fit['curve'] if isinstance(p, (list, tuple)) and len(p) == 2]
            cur.append(([p[0] for p in c], [p[1] for p in c], ORANGE, True))
        t = nm + (f" with {fit['model']} fit (R² {fit['r2']:.4f})" if fit and _num(fit.get('r2')) else '')
        out.append(plot(t, cur, f"Distance ({e.get('x_unit', 'px')})", 'Intensity (grey level)'))
    h = e.get('histogram') if isinstance(e.get('histogram'), dict) else None
    if h and isinstance(h.get('edges'), list) and isinstance(h.get('counts'), list) and h['edges'] and h['counts']:
        ed, ct, u = h['edges'], h['counts'], h.get('unit', '')
        if len(ed) == len(ct):     # bin starts only: close the last bin
            ed = ed + [ed[-1] + (ed[-1] - ed[-2] if len(ed) > 1 else 1)]
        title = {'particles': 'Particle size distribution (ECD)', 'threshold': 'Threshold histogram',
                 'orientation': 'Orientation histogram'}.get(k, nm + ' histogram')
        ylab = 'Particles' if k == 'particles' else 'Grains' if k == 'grainsize' else 'Places' if k == 'fibres' else 'Weight' if k == 'orientation' else 'Pixels'
        xlab = {'particles': f'ECD ({u})', 'grainsize': f'Equivalent circle diameter ({u})', 'fibres': f'Fibre diameter ({u})', 'orientation': 'Line direction (°, CCW from +x)', 'threshold': 'Grey level'}.get(k, u)
        out.append(plot(title, [], xlab, ylab, bars=(ed, ct)))
    if isinstance(e.get('k'), list) and isinstance(e.get('psd'), list):
        out.append(plot('Power spectral density (radial)', [(e['k'], e['psd'], BLUE, False)], f"Spatial frequency ({e.get('k_unit', '')})",
                        e.get('psd_unit', 'PSD'), logx=True, logy=True))
    if isinstance(e.get('r'), list) and isinstance(e.get('acf_radial'), list):
        out.append(plot('Autocorrelation (radial average)', [(e['r'], e['acf_radial'], BLUE, False)], f"Lag ({e.get('unit', '')})", 'ACF'))
    if k == 'roughness' and isinstance(e.get('s'), list):
        out.append(plot('Edge residuals along the line', [(e['s'], e.get('left'), BLUE, False), (e['s'], e.get('right'), ORANGE, True)],
                        f"Position ({e.get('unit', '')})", f"Residual ({e.get('unit', '')})"))
    return [p for p in out if p is not None]


def _table(rows, widths, head=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if head else 0)
    st = [('FONT', (0, 0), (-1, -1), FONT, 8), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
          ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.HexColor('#e2e8f0')), ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2)]
    if head:
        st += [('FONT', (0, 0), (-1, 0), BOLD, 8), ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eef4fc'))]
    t.setStyle(TableStyle(st))
    return t


def metadata_rows(n, m):
    px, W, H = m.get('pixel'), m.get('width'), m.get('height')
    fov = f'{W * px / 1000:.4g} × {H * px / 1000:.4g} µm' if px and W and H else '—'
    rows = [('File', n), ('Instrument / source', m.get('source') or m.get('vendor') or '—'),
            ('Size', f'{W} × {H} px, {m.get("dtype", "")}'), ('Pixel size', f'{px:.4g} nm' if px else 'uncalibrated'),
            ('Field of view', fov), ('Accelerating voltage', m.get('voltage') or '—'), ('Magnification', m.get('magnification') or '—'),
            ('Working distance', m.get('working_distance') or '—'), ('Detector', m.get('detector') or '—'), ('Acquired', m.get('date') or '—'),
            ('SHA-256 of original', m.get('sha256') or '—')]
    return [[_p(a, 'small'), _p(b)] for a, b in rows]


def pdf(entries, images, picture, meta):
    """PDF report. images: TIFF names in order; picture(name, entries) -> PNG bytes with paths and scale bar; meta(name) -> metadata dict."""
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, title='Nanoveris Studio analysis report', author='Nanoveris Studio', leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm)
    ents = [e for e in entries if isinstance(e, dict)]
    fw = A4[0] - 32 * mm
    story = [_p('Nanoveris Studio | Analysis report', 'title'),
             _p(f'Generated {datetime.now():%Y-%m-%d %H:%M} · {len(images)} image(s) · {len(ents)} result(s). Values are given with 1σ '
                'uncertainty where available; originals are never modified. The full table, with every particle and peak, is in the CSV export.', 'small'),
             Spacer(1, 6)]
    used = [n for n in images if any(e.get('image') == n for e in ents)]
    rest = [n for n in images if n not in used]
    for i, n in enumerate(used):
        if i:
            story.append(PageBreak())
        mine = [e for e in ents if e.get('image') == n]
        m = meta(n)
        story += [_p(n, 'h1'), _p('Metadata', 'h2'), _table(metadata_rows(n, m), [45 * mm, fw - 45 * mm], head=False)]
        png = picture(n, mine)
        if png:
            W, H = m.get('width') or 1, m.get('height') or 1
            w = min(fw, 120 * mm * W / H)
            story += [Spacer(1, 6), Image(io.BytesIO(png), w, w * H / W)]
        rows, heads = [['Measurement', 'Value', '±', 'Unit']], []
        for e in mine:
            heads.append(len(rows))
            rows.append([Paragraph('<b>' + escape(str(e.get('name', 'Result'))) + '</b>', ST['body']), '', '', ''])
            seen = set()
            for r in base_rows(e)[1:]:
                key = (r[1], r[2])
                if key in seen:
                    continue
                seen.add(key)
                rows.append([_p(r[1], 'indent'), _fmt(r[2]) if _num(r[2]) else _p(r[2]), _fmt(r[3]), _p(r[4])])
            rows[heads[-1]][1:] = [_fmt(e.get('value')), _fmt(e.get('u')), _p(e.get('unit', ''))]
        t = _table(rows, [fw - 70 * mm, 28 * mm, 20 * mm, 22 * mm])
        t.setStyle(TableStyle([('BACKGROUND', (0, r), (-1, r), colors.HexColor('#f6f8fb')) for r in heads]))
        story += [_p('Results', 'h2'), t]
        for e in mine:
            block = [_p(e.get('name', 'Result') + (f" — {_fmt(e.get('value'))} {e.get('unit', '')}" if _num(e.get('value')) else ''), 'h2')]
            block += plots_for(e)
            fit = e.get('fit') if isinstance(e.get('fit'), dict) else None
            if fit and isinstance(fit.get('params'), list):
                fr = [['Fit parameter', 'Value', '±', 'Unit']] + [[_p(q.get('name', '')), _fmt(q.get('value')), _fmt(q.get('u')),
                                                                   {'x': e.get('x_unit', 'px'), 'y': 'intensity'}.get(q.get('unit'), q.get('unit', ''))]
                                                                  for q in fit['params'] if isinstance(q, dict)]
                block.append(_table(fr, [fw - 70 * mm, 28 * mm, 20 * mm, 22 * mm]))
                block.append(_p(f"{fit.get('model')} fit, R² {_fmt(fit.get('r2'), 5)}, residual RMS {_fmt(fit.get('rms'))}, n = {fit.get('n')}", 'small'))
                if isinstance(fit.get('steps'), list) and fit['steps']:
                    xu = e.get('x_unit', 'px')
                    sr = [['Segment', f'Start ({xu})', f'End ({xu})', f'Width ({xu})', '±']] + [
                        [f"{q['kind'].capitalize()} {q['index']}", _fmt(q['start']), _fmt(q['end']), _fmt(q['width']), _fmt(q.get('u'))] for q in fit['steps']]
                    block.append(_table(sr, [fw - 100 * mm, 25 * mm, 25 * mm, 28 * mm, 22 * mm]))
                    block += [_p(n, 'small') for n in fit.get('notes') or []]
            if e.get('method'):
                block.append(Paragraph('<b>Method.</b> ' + escape(str(e['method'])), ST['small']))
            if isinstance(e.get('budget'),dict):
                b=e['budget']
                block.append(_p(f"Combined uncertainty {b.get('combined')} {b.get('unit')}; expanded (k=2) {b.get('expanded')} {b.get('unit')}. {b.get('note','')}",'small'))
            story.append(KeepTogether(block))
    if rest:
        if used:
            story.append(PageBreak())
        rows = [['Image', 'Pixel size', 'Magnification', 'kV', 'Detector', 'Acquired']]
        for n in rest:
            m = meta(n)
            rows.append([_p(n), f"{m['pixel']:.4g} nm" if m.get('pixel') else 'uncalibrated', m.get('magnification') or '—',
                         m.get('voltage') or '—', m.get('detector') or '—', m.get('date') or '—'])
        story += [_p('Images without measurements', 'h1'), _table(rows, [fw - 120 * mm, 24 * mm, 26 * mm, 18 * mm, 22 * mm, 30 * mm])]
    doc.build(story)
    return out.getvalue()
