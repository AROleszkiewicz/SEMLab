import React, { useEffect, useRef, useState as S } from 'react';
import { Workbench, Details } from './workbench.jsx';
import { createRoot } from 'react-dom/client';
import { send, picture, Pic, SvgPic } from './net.jsx';
import { Microscope, FolderOpen, Folder, ChevronRight, ChevronDown, Sun, Moon, Upload, Keyboard, LockKeyhole, Activity, File, MousePointer2, Hand, Undo2, Redo2, Minus, Plus, Maximize, Table2, Download, PanelRight, Ruler, Waypoints, Scan, Grid2X2, SlidersHorizontal, Layers, Eye, EyeOff, Sparkles, Crosshair, Trash2, Contrast, CircleDot, Pentagon, MoveVertical, X, Save, ScanSearch, ArrowUp, ArrowDown, ArrowLeft, ArrowRight, RotateCcw, RotateCw, FlipHorizontal2, TriangleAlert, Wand2, SplitSquareVertical, Compass, AlignVerticalSpaceAround, MousePointerClick, GitCompareArrows, Columns2, Atom, Star, MoreHorizontal, Search, Pencil, ArchiveRestore, Brush, ShieldCheck, BadgeCheck, Hexagon, Spline, Workflow } from 'lucide-react';
import { ProcessDialog, StackDialog, TrainPanel, Strokes, TRAIN0, QualityPanel, Checks, CalPanel, GrainPanel, FibrePanel, Budget, cleanSteps, STEPS } from './panels.jsx';

const api = !window.__API_BASE__ || window.__API_BASE__.startsWith('__PORT_') ? '' : window.__API_BASE__;   // same origin unless a deployment sets an API base
const url = s => api + '/api/' + s;
const post = p => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(p) });
// key, label, icon, shortcut, points needed
const spec = [['workbench', 'Workbench', Layers, 'W', 0], ['features', 'Features', ScanSearch, 'M', 0], ['distance', 'Distance', Ruler, 'D', 2], ['angle', 'Angle', Waypoints, 'A', 3], ['profile', 'Line profile', Activity, 'L', 2], ['particles', 'Particles', CircleDot, 'P', 0], ['roi', 'Area (ROI)', Pentagon, 'R', -1], ['thickness', 'Thickness', MoveVertical, 'K', 2], ['roughness', 'LER / LWR', AlignVerticalSpaceAround, 'E', 2], ['grains', 'Grains', Scan, 'G', 0], ['fft', 'FFT', Grid2X2, 'F', 0], ['threshold', 'Threshold', SplitSquareVertical, 'H', 0], ['counter', 'Counter', MousePointerClick, 'C', 0], ['texture', 'Texture', Compass, 'Y', 0], ['drift', 'Drift / align', GitCompareArrows, 'J', 0], ['eds', 'EDS maps', Atom, 'O', 0], ['filters', 'Filters', SlidersHorizontal, 'T', 0], ['anomalies', 'Anomalies', TriangleAlert, 'X', 0], ['grainsize', 'Grain size', Hexagon, 'Z', 0], ['fibres', 'Fibres', Spline, 'B', 0], ['classify', 'Segment', Brush, 'S', 0], ['quality', 'Image quality', ShieldCheck, 'Q', 0], ['calcheck', 'Calibrate', BadgeCheck, 'V', 0]];
const GROUPS = [['Measure', ['features', 'distance', 'angle', 'profile', 'roi', 'thickness', 'roughness', 'counter']], ['Particles and structure', ['particles', 'grains', 'grainsize', 'fibres', 'threshold', 'classify']], ['Texture, series and elements', ['fft', 'texture', 'drift', 'eds', 'workbench']], ['Checks and filters', ['quality', 'calcheck', 'anomalies', 'filters']]];
const store = { get: k => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { } } };   // private windows can block storage
const help = { features: 'Click a feature to measure it. The first click detects every feature in the image; click a second feature for the distance between them.', distance: 'Click two points on the image to measure their separation.', angle: 'Click an endpoint, the vertex, then the second endpoint.', profile: 'Click two points to sample the native intensity along a line. Each profile is kept, so you can draw several and compare them in the Profiles tab.', grains: 'Detect connected bright objects using an Otsu threshold. For size distributions use Particles.', particles: 'Particle and grain size analysis: count, area, equivalent circle diameter, Feret diameters, circularity and a size histogram. Particles touching the frame are left out of the statistics by default.', roi: 'Click the corners of a region. Click the first point again, double-click or press Enter to close it. Reports area, perimeter and intensity statistics.', thickness: 'Draw a line across a film or layer, from one side through it. The two interfaces are found with sub-pixel edge fits. Set the stage tilt for tilted cross-sections.', fft: 'Inspect the centered log-magnitude spectrum with a Hann window.', eds: 'Overlay EDS element maps in colour, with area fractions, fractions inside an area and the dominant element per particle.', drift: 'Register this image to another of the series: drift in x and y, and an aligned-reference or difference layer.', counter: 'Count objects by hand in up to four named types (ImageJ Cell Counter): counts, number density and nearest-neighbour distance.', roughness: 'Line edge and line width roughness (3σ) and mean CD along one lithography line, with noise-corrected (unbiased) values.', texture: 'Gwyddion-style texture analysis: radial power spectrum, 2D autocorrelation and orientation.', threshold: 'Split the image into foreground and background with an automatic or manual threshold, clean the mask up, and read the grey-level histogram and statistics. The mask is a layer; the threshold can be sent to Particles.', filters: 'Smoothing, median, sharpening, local contrast, background subtraction and FFT filters, each as its own display layer.', anomalies: 'Scan the image for irregularities. Each flag gets a location, a size, a confidence value and a ranked list of probable causes with the evidence for each. If a design is aligned, the scan also compares against it.', grainsize: 'Grain size of polycrystalline films and metals: mean lineal intercept, grain count and grain size number G, with the boundaries found by watershed.', fibres: 'Diameter of fibres, nanowires and other lines in any direction, measured across the centre line at many places.', classify: 'Paint examples of each class on the image. A random forest learns from them and labels every pixel. Use it when one threshold cannot separate your materials.', quality: 'Checks noise, saturation, blur, astigmatism, charging, contrast and sampling before you measure.', calcheck: 'Compare the pixel size with a calibration grating of known pitch, and correct it.' };
const palette = ['#7cc4ff', '#ffd166', '#c3a6ff'];
const I6 = [1, 0, 0, 1, 0, 0];
// 2-D affine helpers in SVG order [a b c d e f]: x' = a x + c y + e, y' = b x + d y + f
const mul = (m, n) => [m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3], m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5]];
const turn = (deg, cx, cy) => { const t = deg * Math.PI / 180, c = Math.cos(t), s = Math.sin(t); return [c, s, -s, c, cx - c * cx + s * cy, cy - s * cx - c * cy]; };
const segDist = (p, a, b) => { const vx = b[0] - a[0], vy = b[1] - a[1], t = Math.max(0, Math.min(1, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / (vx * vx + vy * vy || 1))); return Math.hypot(p[0] - a[0] - t * vx, p[1] - a[1] - t * vy); };
const gap = (A, B) => { let d = Infinity; for (const [P, Q] of [[A, B], [B, A]]) for (const p of P) for (let i = 0; i < Q.length; i++) d = Math.min(d, segDist(p, Q[i], Q[(i + 1) % Q.length])); return d; };
const inside = (p, poly) => { let c = false; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) if ((poly[i][1] > p[1]) !== (poly[j][1] > p[1]) && p[0] < (poly[j][0] - poly[i][0]) * (p[1] - poly[i][1]) / (poly[j][1] - poly[i][1]) + poly[i][0]) c = !c; return c; };

async function req(s, o, blob = false) {
  const r = await send(url(s), o);
  if (!r.ok) { let msg = await r.text(); try { msg = JSON.parse(msg).detail || msg; } catch { } const e = Error(String(msg).slice(0, 1500) || 'Request failed'); e.status = r.status; throw e; }
  return blob ? r.blob() : r.json();
}
function Icon({ i: I, text, on, fn, disabled }) { return <button title={text} aria-label={text} className={on ? 'active' : ''} disabled={disabled} onClick={fn}><I size={16} /></button>; }
function Graph({ data }) { const lo = Math.min(...data), hi = Math.max(...data); return <svg className="plot" viewBox="0 0 400 110"><polyline fill="none" stroke="currentColor" strokeWidth="1.5" points={data.map((v, i) => [i * 400 / (data.length - 1 || 1), 100 - (v - lo) * 90 / (hi - lo || 1)].join(',')).join(' ')} /></svg>; }
// Categorical series colours (validated palette, fixed order): light-surface and dark-surface steps.
const SERIES = { light: ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'], dark: ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'] };
// Display colour maps (stops 0..1); applied with an SVG filter to the display only, never to data.
const CMAPS = { gray: null, inverted: [[1, 1, 1], [0, 0, 0]], viridis: [[.267, .005, .329], [.283, .141, .458], [.254, .265, .530], [.207, .372, .553], [.164, .471, .558], [.128, .567, .551], [.135, .659, .518], [.267, .749, .441], [.478, .821, .318], [.741, .873, .150], [.993, .906, .144]], inferno: [[0, 0, .016], [.087, .044, .224], [.258, .039, .406], [.416, .094, .433], [.578, .148, .404], [.735, .216, .330], [.865, .317, .226], [.954, .461, .102], [.988, .645, .040], [.964, .843, .273], [.988, 1, .645]], cividis: [[0, .135, .305], [.08, .216, .43], [.255, .3, .424], [.39, .384, .432], [.5, .468, .454], [.616, .556, .464], [.735, .651, .444], [.86, .753, .388], [.996, .91, .216]] };
const VIEW0 = { lo: 0, hi: 1, gamma: 1, cmap: 'gray' };
const FITS = [['none', 'No fit'], ['gaussian', 'Gaussian peak (FWHM)'], ['edge', 'Edge, erf (10–90 % width)'], ['line', 'Line width (two erf edges)'], ['steps', 'Steps: every line and gap width'], ['linear', 'Linear']];
function nice(lo, hi, n = 5) {
  const span = hi - lo || Math.abs(hi) || 1, raw = span / n, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map(k => k * mag).find(k => k >= raw), out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + span * 1e-9; v += step) out.push(+v.toPrecision(12));
  return out;
}
const tickfmt = v => Math.abs(v) >= 1e4 || (v !== 0 && Math.abs(v) < 1e-3) ? v.toExponential(1) : String(+v.toPrecision(6));
// Multi-series line plot: shared x axis (nm or px), crosshair + tooltip, drag to choose a fit range.
function ProfilePlot({ series, k = 1, xunit, ylabel, range, setRange }) {
  const W = 680, Hh = 290, m = { l: 56, r: 16, t: 14, b: 40 }, pw = W - m.l - m.r, ph = Hh - m.t - m.b;
  const box = useRef(null), start = useRef(null), [hx, Hx] = S(null), [drag, Drag] = S(null);
  const xs = series.flatMap(s => [s.x[0], s.x.at(-1)]), ys = series.flatMap(s => s.y);
  if (!series.length || !xs.length) return <p className="empty">No profile is visible.</p>;
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys); const pad = (y1 - y0) * .06 || 1; y0 -= pad; y1 += pad;
  const X = v => m.l + (v - x0) / (x1 - x0 || 1) * pw, Y = v => m.t + ph - (v - y0) / (y1 - y0 || 1) * ph;
  const at = e => { const b = box.current.getBoundingClientRect(); return Math.max(x0, Math.min(x1, x0 + ((e.clientX - b.left) / b.width * W - m.l) / pw * (x1 - x0))); };
  const near = (s, x) => { let lo = 0, hi = s.x.length - 1; while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (s.x[mid] < x) lo = mid; else hi = mid; } return Math.abs(s.x[lo] - x) < Math.abs(s.x[hi] - x) ? lo : hi; };
  const xt = nice(x0 / k, x1 / k, 7).map(v => v * k), yt = nice(y0, y1, 5), path = (xx, yy) => xx.map((x, i) => (i ? 'L' : 'M') + X(x).toFixed(1) + ',' + Y(yy[i]).toFixed(1)).join('');
  const sel = drag || range, live = hx == null ? [] : series.filter(s => hx >= s.x[0] - 1e-9 && hx <= s.x.at(-1) + 1e-9), short = t => t.length > 22 ? t.slice(0, 21) + '…' : t;
  const tw = Math.max(120, 70 + 6.6 * Math.max(0, ...live.map(s => short(s.label).length))), tipLeft = hx != null && X(hx) + 12 + tw > W - m.r;
  return <svg ref={box} className="pplot" viewBox={`0 0 ${W} ${Hh}`} role="img" aria-label="Line profiles"
    onPointerDown={e => { start.current = at(e); e.currentTarget.setPointerCapture(e.pointerId); }}
    onPointerMove={e => { const x = at(e); Hx(x); if (start.current != null) Drag([Math.min(start.current, x), Math.max(start.current, x)]); }}
    onPointerUp={e => { const x = at(e), a = start.current; start.current = null; Drag(null); if (a == null) return; if (Math.abs(X(x) - X(a)) < 4) setRange(null); else setRange([Math.min(a, x), Math.max(a, x)]); }}
    onPointerLeave={() => { if (start.current == null) Hx(null); }}>
    {yt.map(v => <g key={'y' + v}><line className="grid" x1={m.l} x2={m.l + pw} y1={Y(v)} y2={Y(v)} /><text className="tick" x={m.l - 6} y={Y(v) + 4} textAnchor="end">{tickfmt(v)}</text></g>)}
    {xt.map(v => <g key={'x' + v}><line className="grid" x1={X(v)} x2={X(v)} y1={m.t} y2={m.t + ph} /><text className="tick" x={X(v)} y={m.t + ph + 16} textAnchor="middle">{tickfmt(v / k)}</text></g>)}
    <line className="axis" x1={m.l} x2={m.l + pw} y1={m.t + ph} y2={m.t + ph} />
    <text className="tick" x={m.l + pw / 2} y={Hh - 4} textAnchor="middle">Distance along line ({xunit})</text>
    <text className="tick" transform={`translate(13 ${m.t + ph / 2}) rotate(-90)`} textAnchor="middle">{ylabel}</text>
    {sel && <rect className="range" x={X(sel[0])} y={m.t} width={Math.max(1, X(sel[1]) - X(sel[0]))} height={ph} />}
    <defs><clipPath id="pclip"><rect x={m.l} y={m.t} width={pw} height={ph} /></clipPath></defs>
    <g clipPath="url(#pclip)">
      {series.map(s => <path key={s.key} d={path(s.x, s.y)} fill="none" stroke={s.color} strokeWidth="2" strokeDasharray={s.dash ? '5 4' : undefined} strokeLinejoin="round" />)}
      {series.filter(s => s.fit).map(s => <path key={'f' + s.key} d={path(s.fit.map(p => p[0]), s.fit.map(p => p[1]))} fill="none" className="fitline" />)}
    </g>
    {hx != null && start.current == null && <g pointerEvents="none"><line className="cross" x1={X(hx)} x2={X(hx)} y1={m.t} y2={m.t + ph} />
      {live.map(s => { const i = near(s, hx); return <circle key={s.key} cx={X(s.x[i])} cy={Y(s.y[i])} r="4" fill={s.color} className="dotring" />; })}
      {live.length > 0 && <g transform={`translate(${tipLeft ? X(hx) - 12 - tw : X(hx) + 12} ${m.t + 6})`}><rect className="tip" width={tw} height={26 + live.length * 17} rx="5" />
        <text className="tiptext" x="10" y="16">{tickfmt(+(hx / k).toPrecision(4))} {xunit}</text>
        {live.map((s, j) => { const i = near(s, hx); return <g key={s.key} transform={`translate(10 ${34 + j * 17})`}><rect y="-8" width="9" height="9" rx="2" fill={s.color} /><text className="tiptext" x="15">{short(s.label)}</text><text className="tiptext" x={tw - 20} textAnchor="end">{tickfmt(+s.y[i].toPrecision(4))}</text></g>; })}</g>}</g>}
  </svg>;
}
// Histogram with axes and hover readout; bars are separated by a 2 px gap.
function GreyHist({ r, onPick }) {
  const c = r.histogram.counts, m = Math.max(1, ...c.map(Math.sqrt)), W = 256, H = 70, t = r.value;
  const d = 'M0,' + H + c.map((n, i) => `L${i},${H - Math.sqrt(n) / m * (H - 4)}L${i + 1},${H - Math.sqrt(n) / m * (H - 4)}`).join('') + `L${W},${H}Z`;
  const fg = r.polarity === 'bright' ? [t, W] : [0, t];
  return <svg className="greyhist" viewBox={`0 0 ${W} ${H + 12}`} role="img" aria-label={`Grey-level histogram, threshold ${t.toFixed(1)}`} onClick={e => { const b = e.currentTarget.getBoundingClientRect(); onPick(Math.round((e.clientX - b.left) / b.width * W)); }}>
    <rect x={fg[0]} width={fg[1] - fg[0]} height={H} className="fgband" /><path d={d} /><line x1={t} x2={t} y1="0" y2={H} />
    <text x="0" y={H + 10}>0</text><text x={W} y={H + 10} textAnchor="end">255</text><text x={Math.min(Math.max(t, 20), 236)} y={H + 10} textAnchor="middle">{t.toFixed(0)}</text></svg>;
}
// Small x/y plot with optional log axes and a hover readout (PSD, ACF, orientation histogram).
function XYPlot({ x, y, xlabel, ylabel, logx, logy, mark, bars, zero = true, fmtx = tickfmt }) {
  const W = 520, Hh = 220, m = { l: 62, r: 12, t: 10, b: 38 }, pw = W - m.l - m.r, ph = Hh - m.t - m.b, [h, Hv] = S(null);
  const ok = x.map((v, i) => (!logx || v > 0) && (!logy || y[i] > 0)), xs = x.filter((_, i) => ok[i]), ys = y.filter((_, i) => ok[i]);
  const tx = v => logx ? Math.log10(v) : v, ty = v => logy ? Math.log10(v) : v;
  const [x0, x1] = [tx(Math.min(...xs)), tx(Math.max(...xs))], [r0, r1] = [ty(Math.min(...ys)), ty(Math.max(...ys))], pad = zero || logy ? 0 : (r1 - r0 || Math.abs(r1) * .01 || 1) * .15, y0 = zero && !logy ? Math.min(r0, 0) : r0 - pad, y1 = r1 + pad;
  const X = v => m.l + (tx(v) - x0) / (x1 - x0 || 1) * pw, Y = v => m.t + ph - (ty(v) - y0) / (y1 - y0 || 1) * ph;
  const ticks = (a, b, lg) => lg ? Array.from({ length: Math.floor(b) - Math.ceil(a) + 1 }, (_, i) => 10 ** (Math.ceil(a) + i)) : nice(a, b, 5);
  const pts = xs.map((v, i) => [X(v), Y(ys[i])]);
  return <svg className="xyplot" viewBox={`0 0 ${W} ${Hh}`} role="img" aria-label={`${ylabel} against ${xlabel}`} onMouseMove={e => { const b = e.currentTarget.getBoundingClientRect(), px = (e.clientX - b.left) / b.width * W; let j = 0; pts.forEach((p, i) => { if (Math.abs(p[0] - px) < Math.abs(pts[j][0] - px)) j = i; }); Hv(j); }} onMouseLeave={() => Hv(null)}>
    {ticks(y0, y1, logy).filter(v => ty(v) >= y0 - 1e-9 && ty(v) <= y1 + 1e-9).map(v => <g key={'y' + v}><line className="grid" x1={m.l} x2={m.l + pw} y1={Y(v)} y2={Y(v)} /><text className="tick" x={m.l - 5} y={Y(v) + 3} textAnchor="end">{logy ? v.toExponential(0).replace('e+', 'e') : tickfmt(v)}</text></g>)}
    {ticks(x0, x1, logx).filter(v => tx(v) >= x0 - 1e-9 && tx(v) <= x1 + 1e-9).map(v => <g key={'x' + v}><line className="grid" x1={X(v)} x2={X(v)} y1={m.t} y2={m.t + ph} /><text className="tick" x={X(v)} y={m.t + ph + 13} textAnchor="middle">{fmtx(v)}</text></g>)}
    {bars ? pts.map(([px, py], i) => <rect key={i} className="bar" x={px - pw / pts.length / 2} width={Math.max(1, pw / pts.length - .5)} y={py} height={m.t + ph - py} />) : <polyline className="line" points={pts.map(p => p.join(',')).join(' ')} />}
    {mark != null && (!logx || mark > 0) && <line className="mark" x1={X(mark)} x2={X(mark)} y1={m.t} y2={m.t + ph} />}
    <text className="axis" x={m.l + pw / 2} y={Hh - 4} textAnchor="middle">{xlabel}</text><text className="axis" transform={`translate(11 ${m.t + ph / 2}) rotate(-90)`} textAnchor="middle">{ylabel}</text>
    {h != null && <g className="hover"><circle cx={pts[h][0]} cy={pts[h][1]} r="3" /><text x={Math.min(pts[h][0] + 6, W - 150)} y={m.t + 12}>{fmtx(xs[h])} · {tickfmt(+ys[h].toPrecision(4))}</text></g>}</svg>;
}
function SizeHist({ data, k = 1, xunit, color, xlabel = 'Equivalent circle diameter', ylabel = 'Particles', one = 'particle' }) {
  const W = 680, Hh = 200, m = { l: 48, r: 14, t: 12, b: 38 }, pw = W - m.l - m.r, ph = Hh - m.t - m.b, [hv, Hv] = S(null);
  const e = data.edges, c = data.counts, x0 = e[0], x1 = e.at(-1), top = Math.max(...c) || 1;
  const X = v => m.l + (v - x0) / (x1 - x0 || 1) * pw, Y = v => m.t + ph - v / top * ph, xt = nice(x0 / k, x1 / k, 6).map(v => v * k), yt = nice(0, top, 4).filter(v => Number.isInteger(v));
  return <svg className="pplot" viewBox={`0 0 ${W} ${Hh}`} role="img" aria-label="Size histogram" onPointerLeave={() => Hv(null)}>
    {yt.map(v => <g key={v}><line className="grid" x1={m.l} x2={m.l + pw} y1={Y(v)} y2={Y(v)} /><text className="tick" x={m.l - 6} y={Y(v) + 4} textAnchor="end">{v}</text></g>)}
    {c.map((n, i) => <rect key={i} x={X(e[i]) + 1} y={Y(n)} width={Math.max(1, X(e[i + 1]) - X(e[i]) - 2)} height={m.t + ph - Y(n)} rx="2" fill={color} opacity={hv == null || hv === i ? 1 : .55} onPointerEnter={() => Hv(i)} />)}
    {xt.map(v => <text key={v} className="tick" x={X(v)} y={m.t + ph + 16} textAnchor="middle">{tickfmt(v / k)}</text>)}
    <line className="axis" x1={m.l} x2={m.l + pw} y1={m.t + ph} y2={m.t + ph} />
    <text className="tick" x={m.l + pw / 2} y={Hh - 4} textAnchor="middle">{xlabel} ({xunit})</text>
    <text className="tick" transform={`translate(12 ${m.t + ph / 2}) rotate(-90)`} textAnchor="middle">{ylabel}</text>
    {hv != null && <g pointerEvents="none" transform={`translate(${Math.min(X(e[hv]) + 8, W - 170)} ${m.t + 4})`}><rect className="tip" width="160" height="36" rx="5" /><text className="tiptext" x="10" y="15">{tickfmt(+(e[hv] / k).toPrecision(3))}–{tickfmt(+(e[hv + 1] / k).toPrecision(3))} {xunit}</text><text className="tiptext" x="10" y="29">{c[hv]} {one}{c[hv] === 1 ? '' : 's'}</text></g>}
  </svg>;
}
function download(blob, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 10000); }

function App() {
  const [uncertainty,SetUncertainty]=S({}),[qualityCards,SetCards]=S({});
  const [files, F] = S([]), [name, N] = S(''), [busy, Y] = S(false), [err, E] = S(''), [msg, J] = S('Connecting to FastAPI…'), [tool, T] = S('features'), [entries, B] = S([]), [history, H] = S([]), [future, C] = S([]), [pts, A] = S([]), [light, L] = S(() => store.get('semlab-theme') !== 'dark'), [modal, M] = S(''), [insp, Insp] = S('tools'), [tab, Tab] = S('measure'), [comp, Comp] = S(null), [ins, I] = S([]), [result, G] = S(null), [unit, U] = S('µm'), [view, V] = S([1, 0, 0]), [pan, P] = S(false), [showOrig, O] = S(true), [expanded, Ex] = S(true), [design, D] = S(''), [chosen, K] = S([]), [nudge, Nudge] = S(I6), [step, Step] = S(1), [sigma, Sig] = S(1.5), [fl, Fl] = S({ method: 'gaussian', sigma: 1.5, size: 3, amount: 1, clip: .01, tile: 64, mode: 'rolling_ball', radius: 50, light_background: false, small_px: 3, large_px: 40, n: 2 }), [minimum, Min] = S(16), [cfg, Cfg] = S({ level: 50, min_area: 30, pixel_err: 1, bright: true }), [sel, Sel] = S([]), [hl, Hl] = S(null), [mode, Mode] = S('auto'), [dsel, Dsel] = S([]), [proc, Proc] = S({ base: 120, step: .05, kv: 10 }), [open, Open] = S(null), [pwid, Pwid] = S(5), [pfit, Pfit] = S('none'), [prange, Prange] = S(null), [pnorm, Pnorm] = S(false), [prefs, Prefs] = S([]), [metaq, MetaQ] = S(''), [views, Views] = S({}), [hist, Hist] = S(null), [pmode, Pmode] = S('line'), [side, Side] = S(''), [bsel, Bsel] = S(null), [bstep, Bstep] = S(null), [bres, Bres] = S(null), [blay, Blay] = S(false), [ed, Ed] = S({}), [edRoi, EdRoi] = S(true), [edPart, EdPart] = S(true), [hov, Hov] = S(null), [dr, Dr] = S({ reference: '', mode: 'difference' }), [ix, Ix] = S({ crop_bar: true, layers: true, format: 'png' }), [cn, Cn] = S({ cat: 0, names: ['Type 1', 'Type 2', 'Type 3', 'Type 4'] }), [rg, Rg] = S({ polarity: 'bright', span_px: 40, avg_px: 1 }), [tx, Tx] = S({ mode: 'psd', sigma: 2 }), [tq, Tq] = S({ method: 'otsu', value: 128, polarity: 'bright', open_px: 0, close_px: 0, fill_holes: false, min_area_px: 0 }), [pp, Pp] = S({ polarity: 'bright', threshold: 'otsu', min_area_px: 20, exclude_edge: true, split: false, smooth: 1 }), [th, Th] = S({ width: 9, tilt_deg: 0, view: 'cross_section', n_lines: 1, span_px: 0 }), [psel, Psel] = S(null), [calv, CalV] = S(''), [known, Known] = S(''), [rscale, Rscale] = S(false), [ppol, Ppol] = S('bright'), [fq, Fq] = S(''), [fsort, Fsort] = S('name'), [shut, Shut] = S({}), [fsel, Fsel] = S([]), [fed, Fed] = S(null), [trashL, TrashL] = S([]), [proj, Proj] = S('SEMLab project'), [pedit, Pedit] = S(null), [tconf, Tconf] = S(''), [upf, Upf] = S(''), [psteps, Psteps] = S([]), [train, Train] = S(TRAIN0), [draft, Draft] = S(null), [calq, Calq] = S({ pitch: '', u_pitch: '' }), [gq, Gq] = S({ boundary: 'dark', sigma: 1.5, sensitivity: 10, min_area: 50 }), [fbq, Fbq] = S({ polarity: 'bright', auto: true, threshold: 128, sigma: 1, min_length: 20 }), [recipe, Recipe] = S(null), [bproc, Bproc] = S(false), [stk, Stk] = S(null);
  const drag = useRef(null), active = useRef(false), vp = useRef(null), readout = useRef(null), greys = useRef(null);
  const images = files.filter(f => f.kind === 'image'), img = images.find(f => f.name === name), refs = files.filter(f => f.kind !== 'image' && f.kind !== 'sidecar'), cad = refs.find(f => f.name === design) || refs.find(f => f.kind === 'design');
  const [scope,Scope]=S('SEM'); const current = entries.filter(e => e.image === name), t = spec.find(s => s[0] === tool), src = n => url('image?name=' + encodeURIComponent(n));
  const profs = current.filter(e => e.kind === 'profile'), refProfiles = files.filter(f => f.kind === 'profile'), ser = SERIES[light ? 'light' : 'dark'];
  const parts = current.find(e => e.kind === 'particles');
  const feat = current.find(e => e.kind === 'features'), dsn = current.find(e => e.kind === 'design'), anom = current.find(e => e.kind === 'anomalies'), byDesign = tool === 'features' && mode === 'design', dirty = nudge.some((v, i) => v !== I6[i]);
  const sig = v => +Number(v).toPrecision(4), u0 = img ? Math.max(.5, img.width / 1024) : 1, u = u0 / Math.max(1, view[0]);        // annotation size: constant on screen when zoomed in
  const num = v => Number(v).toLocaleString(undefined, { maximumFractionDigits: 3 });
  const fmt = (v, u) => u === 'nm' && unit === 'µm' && Math.abs(v)>=100 ? (v / 1000).toLocaleString(undefined, { maximumFractionDigits: 4 }) + ' µm' : Number(v).toLocaleString(undefined, { maximumFractionDigits: 6 }) + ' ' + u;
  const fmtA = (v, un) => un === 'nm²' ? (v >= 1e6 || unit === 'µm' ? num(v / 1e6) + ' µm²' : num(v) + ' nm²') : num(v) + ' ' + un;
  const q = (v, u = 'nm') => v == null ? '–' : u === 'nm' && unit === 'µm' ? num(v / 1000) : num(v);          // bare number in the display unit
  const pm = (v, u_, u = 'nm') => v == null ? '–' : q(v, u) + (u_ == null ? '' : ' ± ' + q(u_, u));
  const lu = u => u === 'nm' ? unit : u;

  async function run(f) { if (active.current) return; active.current = true; Y(true); E(''); try { await f(); } catch (e) { E(e.message); J(e.status === 422 ? 'No result: the reason is shown at the top' : 'Request failed'); } finally { Y(false); active.current = false; } }
  async function catalog() { const fs = await req('files'); F(fs); return fs; }
  useEffect(() => { req('project').then(r => Proj(r.name)).catch(() => { }); }, []);
  // ---- file management: search, sort, folders, organise, rename, trash
  const hay = f => [f.name, f.folder, ...(f.tags || []), f.note, f.magnification, f.voltage, f.detector, f.vendor, f.date, f.source].filter(Boolean).join(' ').toLowerCase();
  const magNum = s => (parseFloat(String(s || '').replace(/[^0-9.]/g, '')) || 0) * (/k/i.test(String(s || '')) ? 1000 : 1);
  const byName = (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true });
  const SORTS = { name: byName, acquired: (a, b) => ((Date.parse(a.date) || 0) - (Date.parse(b.date) || 0)) || byName(a, b), imported: (a, b) => String(b.imported || '').localeCompare(String(a.imported || '')) || byName(a, b), mag: (a, b) => magNum(b.magnification) - magNum(a.magnification) || byName(a, b), pixel: (a, b) => (a.pixel || 1e12) - (b.pixel || 1e12) || byName(a, b), starred: (a, b) => (b.starred - a.starred) || byName(a, b) };
  const shown = images.filter(f => !fq.trim() || fq.toLowerCase().split(/\s+/).filter(Boolean).every(w => hay(f).includes(w))).sort(SORTS[fsort] || byName);
  const folders = [...new Set(shown.map(f => f.folder || ''))].sort((a, b) => a === '' ? -1 : b === '' ? 1 : a.localeCompare(b));
  const allFolders = [...new Set(files.map(f => f.folder).filter(Boolean))].sort();
  function openEdit(names) { const f = files.find(x => x.name === names[0]); if (!f) return; Fed({ names, newName: f.name, folder: names.length > 1 ? '' : f.folder || '', tags: names.length > 1 ? '' : (f.tags || []).join(', '), note: names.length > 1 ? '' : f.note || '', starred: !!f.starred, sample: names.length === 1 && f.sample, keepFolder: names.length > 1 }); M('Organise files'); }
  function renamed(map) { if (!map || !Object.keys(map).length) return; B(es => es.map(e => map[e.image] ? { ...e, image: map[e.image] } : e)); Views(v => Object.fromEntries(Object.entries(v).map(([k, x]) => [map[k] || k, x]))); if (map[name]) N(map[name]); if (map[design]) D(map[design]); }
  function saveEdit() {
    run(async () => {
      const t = fed.tags.split(',').map(x => x.trim()).filter(Boolean), one = fed.names.length === 1, body = { names: fed.names };
      if (one || !fed.keepFolder) body.folder = fed.folder;
      if (one) Object.assign(body, { tags: t, note: fed.note, starred: !!fed.starred }); else if (t.length) body.add_tags = t;
      await req('files/meta', post(body));
      if (one && !fed.sample && fed.newName.trim() !== fed.names[0]) { const r = await req('files/rename', post({ name: fed.names[0], new: fed.newName.trim() })); renamed(r.renamed); }
      await catalog(); M(''); Fsel([]); J(one ? 'Saved ' + (fed.newName || fed.names[0]) : `Organised ${fed.names.length} files`);
    });
  }
  function removeFiles(names) {
    run(async () => {
      await req('files/delete', post({ names })); const all = await catalog();
      if (names.includes(name)) choose(all.find(o => o.kind === 'image')?.name || '');
      M(''); Fsel([]); J(`${names.length === 1 ? names[0] : names.length + ' files'} moved to Trash · open Trash to restore`);
    });
  }
  function openTrash() { run(async () => { TrashL(await req('trash')); Tconf(''); M('Trash'); }); }
  function restoreT(names) { run(async () => { const r = await req('trash/restore', post({ names })); TrashL(await req('trash')); await catalog(); J(`Restored ${r.restored.length} file${r.restored.length === 1 ? '' : 's'}`); }); }
  function emptyT(names) { run(async () => { const r = await req('trash/empty', post(names ? { names } : {})); TrashL(await req('trash')); Tconf(''); J(`Deleted ${r.deleted.length} file${r.deleted.length === 1 ? '' : 's'} permanently`); }); }
  function downloadOriginal(n) { run(async () => { download(await req('original?name=' + encodeURIComponent(n), undefined, true), n); J('Original downloaded: ' + n); }); }
  function pickFile(e, f) { if (e.ctrlKey || e.metaKey) { Fsel(s => s.includes(f.name) ? s.filter(x => x !== f.name) : [...(s.length ? s : name ? [name] : []), f.name]); return; } Fsel([]); choose(f.name); }
  const fileRow = f => <div key={f.name} className={'filerow' + (fsel.includes(f.name) ? ' multi' : '')}>
    <button className={'file ' + (f.name === name ? 'selected' : '')} title={[f.name, f.folder && 'Folder: ' + f.folder, f.tags?.length && 'Tags: ' + f.tags.join(', '), f.note].filter(Boolean).join('\n') + '\nCtrl/⌘-click to select several'} onClick={e => pickFile(e, f)}><Pic loading="lazy" alt="" src={url('thumb?name=' + encodeURIComponent(f.name))} /><span>{f.starred && <Star className="starred" size={11} aria-label="starred" />}{f.name.replace('Group_2_', '')}<small>{f.magnification && f.magnification !== 'Not recorded' ? f.magnification : f.pixel ? sig(f.pixel) + ' nm/px' : 'uncalibrated'} · {f.width} × {f.height}</small>{f.tags?.length > 0 && <span className="tags">{f.tags.slice(0, 3).map(t => <span className="tag" key={t}>{t}</span>)}{f.tags.length > 3 && <span className="tag">+{f.tags.length - 3}</span>}</span>}</span></button>
    <button className="fmore" aria-label={'Organise ' + f.name} title="Rename, folder, tags, download or remove" onClick={() => openEdit(fsel.includes(f.name) && fsel.length > 1 ? fsel : [f.name])}><MoreHorizontal size={15} /></button></div>;
  useEffect(() => { run(async () => {
    const fs = await catalog(); N(fs.find(f => f.kind === 'image')?.name || ''); J('Workspace ready');
    window.desktopImages?.listen(async n=>{
      try {
        const f=(await catalog()).find(item=>item.name===n);
        if(f?.kind==='image') choose(n); else if(f) refFile(f);
      } catch(err){ E(err.message); }
    });
  }); }, []);
  function choose(n) { N(n); A([]); V([1, 0, 0]); O(true); Sel([]); Dsel([]); Open(null); Hl(null); Nudge(I6); }
  function change(es) { H([...history.slice(-19), entries]); C([]); B(es); }
  function undo() { if (history.length) { C([...future, entries]); B(history.at(-1)); H(history.slice(0, -1)); } }
  function redo() { if (future.length) { H([...history, entries]); B(future.at(-1)); C(future.slice(0, -1)); } }
  function pick(s) { T(s); A([]); P(false); Insp('tools'); if (s === 'features' && (feat || dsn)) Tab('features'); if (s === 'anomalies' && anom) Tab('anomalies'); }
  const mk = r => ({ ...r, id: crypto.randomUUID?.() || String(Date.now() + Math.random()), image: name, visible: true });

  function analyse(key, params = {}, after) {
    if(Object.keys(uncertainty).length) params={...params,uncertainty};
    run(async () => {
      const r = await req('tool/' + key, post({ image: name, ...params }));
      const e = { ...mk(r), tool: key, params };
      // Feature and design layers are unique per image: a rerun replaces the earlier one.
      if (r.kind === 'profile') { e.pn = Math.max(0, ...entries.filter(x => x.kind === 'profile' && x.image === name).map(x => x.pn || 0)) + 1; e.name = 'Profile P' + e.pn; }
      change([...entries.filter(x => !(r.kind && r.kind !== 'profile' && x.kind === r.kind && x.image === name)), e]);
      A([]); J(r.name + (r.kind ? ' updated' : ' added'));
      if (r.kind === 'features') { Tab('features'); Sel([]); after?.(e); }
      else if (r.kind === 'design') { Tab(after ? 'features' : 'design'); Nudge(I6); Hl(null); Dsel([]); after?.(e); }
      else if (r.kind === 'anomalies') { Tab('anomalies'); Hl(null); Open(null); }
      else if (r.kind === 'particles') { Tab('particles'); Psel(null); }
      else if (r.kind === 'threshold') { J(`Threshold ${r.value.toFixed(1)} · ${r.area_fraction.toFixed(2)} % of the image`); }
      else if (r.kind === 'roi' || r.kind === 'thickness') { Tab('measure'); }
      else if (r.kind === 'roughness') { G(e); M('Analysis result'); }
      else if (r.kind === 'eds') { G(e); M('Analysis result'); }
      else if (r.kind === 'drift') { J(`Drift ${fmt(r.value, r.unit)} (x ${fmt(r.dx, r.unit)}, y ${fmt(r.dy, r.unit)}) vs ${r.reference} · confidence ${r.confidence}`); }
      else if (r.kind === 'counter') { J(`${r.value} marks · ` + r.counts.map(c => `${c.name} ${c.count}`).join(', ')); }
      else if (r.kind === 'profile') { Tab('profiles'); J(e.name + ' added' + (r.fit ? ` · ${r.fit.model} fit R² ${r.fit.r2.toFixed(3)}` : '')); }
      else if (key === 'filters') { J(r.name + ' layer added · original unchanged'); }
      else if (r.kind === 'classify') { Tab('measure'); J('Segmented: ' + r.class_names.map((c, i) => `${c} ${r.fractions[i].toFixed(1)} %`).join(', ')); }
      else if (r.kind === 'quality' || r.kind === 'calcheck') { J(r.verdict || r.name + ' ' + fmt(r.value, r.unit)); }
      else if (!['distance', 'angle'].includes(key)) { G(e); M('Analysis result'); }
    });
  }
  const detect = after => analyse('features', cfg, after);
  const selectShape = id => { Dsel(s => s.length === 1 && s[0] !== id ? [s[0], id] : [id]); Tab('features'); };
  function scan() {
    const d = dsn && cad ? { design: cad.name, layers: dsn.layers || (chosen.length ? chosen : cad.default_layers), matrix: dsn.matrix, ambiguous: dsn.ambiguous } : {};
    analyse('anomalies', { ...cfg, ...d, process: proc });
  }
  function selectFeature(id) { Sel(s => s.length === 1 && s[0] !== id ? [s[0], id] : [id]); Tab('features'); }
  function point(e) {
    if (!img || pan || busy) return;
    const b = e.currentTarget.getBoundingClientRect(), p = [Math.max(0, Math.min(img.width - 1, (e.clientX - b.left) / b.width * img.width)), Math.max(0, Math.min(img.height - 1, (e.clientY - b.top) / b.height * img.height))];
    if (byDesign && insp === 'tools') {
      if (!dsn) { if (cad) align(true, en => { const k = en.outline.findIndex(o => inside(p, o)); if (k >= 0) Dsel([en.rows[k].id]); }); else E('Import a DXF drawing first.'); }
      else Dsel([]);
      return;
    }
    if (tool === 'features' && insp === 'tools') {
      if (!feat) detect(en => { const hit = en.features.find(f => inside(p, f.box)); if (hit) Sel([hit.id]); });
      else Sel([]);
      return;
    }
    if (tool === 'profile' && insp === 'tools' && pmode !== 'line') {
      if (pmode === 'radial') { const q = [...pts, p]; A(q); if (q.length === 2) analyse('radial', { points: q, fit: pfit }); return; }
      const last = pts[pts.length - 1];
      if (pts.length >= 2 && last && Math.hypot(p[0] - last[0], p[1] - last[1]) < 8 * u) { analyse('profile', { points: pts, width: +pwid, fit: pfit, polarity: ppol }); return; }
      A([...pts, p]); return;
    }
    if (tool === 'counter' && insp === 'tools') {
      const ce = current.find(e => e.kind === 'counter'), P0 = ce ? ce.points : [], C0 = ce ? ce.categories : [];
      const j = P0.findIndex(q => Math.hypot(q[0] - p[0], q[1] - p[1]) < 9 * u);
      const P1 = j >= 0 ? P0.filter((_, i) => i !== j) : [...P0, p], C1 = j >= 0 ? C0.filter((_, i) => i !== j) : [...C0, cn.cat];
      if (!P1.length) { change(entries.filter(e => e !== ce)); J('Counter cleared'); return; }
      analyse('counter', { points: P1, categories: C1, names: cn.names }); return;
    }
    if (!t[4] || insp !== 'tools') return;
    if (t[4] === -1) {            // polygon: close on the first point
      if (pts.length >= 3 && Math.hypot(p[0] - pts[0][0], p[1] - pts[0][1]) < 10 * u) { analyse('roi', { points: pts }); return; }
      A([...pts, p]); return;
    }
    const q = [...pts, p]; A(q); if (q.length === t[4]) analyse(tool, tool === 'profile' ? { points: q, width: +pwid, fit: pfit, polarity: ppol } : tool === 'thickness' ? { points: q, ...Object.fromEntries(Object.entries(th).map(([k, v]) => [k, k === 'view' ? v : +v])) } : tool === 'roughness' ? { points: q, polarity: rg.polarity, span_px: +rg.span_px, avg_px: +rg.avg_px } : { points: q });
  }
  function refFile(f) { if (f.kind === 'stack' || f.kind === 'colour') { openStack(f); return; } if (f.kind === 'map') { pick('eds'); Ed(m => ({ ...m, [f.name]: { ...(m[f.name] || {}), on: true } })); return; } if (f.kind === 'design') { D(f.name); K(f.default_layers); Insp('design'); Tab('design'); } else { Prefs(r => r.includes(f.name) ? r : [...r, f.name]); Tab('profiles'); } }
  function align(auto, after) {
    if (!cad) return;
    const layers = chosen.length ? chosen : cad.default_layers, m = dsn?.matrix;
    const matrix = !auto && m ? (n => [[n[0], n[2], n[4]], [n[1], n[3], n[5]]])(mul(nudge, [m[0][0], m[1][0], m[0][1], m[1][1], m[0][2], m[1][2]])) : undefined;
    analyse('design', { design: cad.name, layers, matrix, refine_scale: auto && rscale, ...cfg }, after);
  }
  const move = (dx, dy) => Nudge(n => mul([1, 0, 0, 1, dx * step, dy * step], n));
  const rotate = deg => img && Nudge(n => mul(turn(deg, img.width / 2, img.height / 2), n));
  const mirror = () => img && Nudge(n => mul([-1, 0, 0, 1, img.width, 0], n));
  const compare = () => run(async () => { Comp(await req('compare', post({ ...cfg, reference: name }))); J('Image comparison updated'); });

  useEffect(() => {
    const f = e => {
      if (e.key === 'Escape') { M(''); E(''); A([]); Sel([]); Dsel([]); Hl(null); Psel(null); return; }
      if (e.key === 'Enter' && tool === 'roi' && pts.length >= 3 && !modal && !/INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) { analyse('roi', { points: pts }); return; }
      if (e.key === 'Enter' && tool === 'profile' && pmode === 'polyline' && pts.length >= 2 && !modal && !/INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) { analyse('profile', { points: pts, width: +pwid, fit: pfit, polarity: ppol }); return; }
      if (/INPUT|SELECT|TEXTAREA/.test(e.target.tagName) || modal || busy) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
      if (e.ctrlKey || e.metaKey || e.altKey) return;                                  // leave browser shortcuts alone
      if (insp === 'design' && dsn) {
        const k = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
        if (k) { e.preventDefault(); move(...k); return; }
        if (e.key === '[') return rotate(-.1); if (e.key === ']') return rotate(.1);
        if (e.key === 'Enter' && dirty) return align(false);
      }
      if (e.key === '/') { e.preventDefault(); document.querySelector('.fsearch input')?.focus(); return; }
      if ((e.key === ',' || e.key === '.') && shown.length) { const i = shown.findIndex(f => f.name === name), j = Math.max(0, Math.min(shown.length - 1, (i < 0 ? 0 : i + (e.key === '.' ? 1 : -1)))); if (shown[j].name !== name) choose(shown[j].name); return; }
      if (tool === 'counter' && /^[1-4]$/.test(e.key)) { Cn(c => ({ ...c, cat: +e.key - 1 })); return; }
      if (tool === 'classify' && +e.key >= 1 && +e.key <= train.classes.length) { Train(c => ({ ...c, cls: +e.key - 1, erase: false })); return; }
      if (e.key.toLowerCase() === 'i' && img) { M('Process image'); return; }
      const s = spec.find(s => s[3] === e.key.toUpperCase()); if (s) pick(s[0]); if (e.key === '?') M('Keyboard shortcuts');
    };
    addEventListener('keydown', f); return () => removeEventListener('keydown', f);
  });

  async function upload(fs) {
    await run(async () => {
      let multi = null;
      for (const f of fs) {
        const dir = (f.webkitRelativePath || '').split('/').slice(0, -1).join('/'), into = [upf.trim(), dir].filter(Boolean).join('/');
        if (dir && !/\.(tiff?|dm3|dm4|ser|mrc|emd|gwy|spm|ibw|sxm|\d{3}|dxf|txt|hdr|png|jpe?g|bmp)$/i.test(f.name)) continue;    // folder import: skip files Nanoveris does not read
        const fd = new FormData; fd.append('file', f); if (into) fd.append('folder', into); const r = await req('import', { method: 'POST', body: fd }); const all = await catalog();
        if (r.state) { B(r.state.entries); Views(r.state.views || {}); H([]); C([]); U(r.state.unit || 'µm'); choose(all.some(o => o.name === r.state.selected) ? r.state.selected : all.find(o => o.kind === 'image')?.name); }
        else if (r.created?.length) { choose(r.created[0]); J(`${f.name}: ${r.created.length} calibrated image${r.created.length > 1 ? 's' : ''} created` + (r.note ? ` (${r.note})` : '')); }
        else if (all.some(o => o.name === f.name && o.kind === 'image')) {
          choose(f.name);
          const file=all.find(o=>o.name===f.name);
          const card=await req('tool/quality',post({image:f.name})).catch(()=>null);
          if(card) SetCards(prev=>({...prev,[file.sha256]:card}));
        }
        multi = all.find(o => o.name === f.name && (o.kind === 'stack' || o.kind === 'colour')) || multi;
      }
      Comp(null); M(''); J('Import complete'); if (multi) openStack(multi);
    });
  }
  const [csvSeries, CsvSeries] = S(false);
  function save(kind) { run(async () => { download(await req('export/' + kind, post({ version: 1, entries, selected: name, unit, views, series: kind === 'csv' && csvSeries }), true), (proj === 'SEMLab project' ? 'Nanoveris project' : proj).replace(/[\\/:*?"<>|]+/g, '_') + '.' + ({ crate: 'zip', project: 'semlab', pdf: 'pdf', csv: 'csv' }[kind])); M(''); J('Download prepared'); }); }
  function csv(rows, file) { download(new Blob([rows.map(r => r.map(c => '"' + String(c ?? '').replaceAll('"', '""') + '"').join(',')).join('\n')], { type: 'text/csv' }), file); J('Download prepared'); }
  /** Zoom by a factor. With a pointer position the image point under it stays in place; otherwise the centre of the view does. */
  function zoom(f, at) {
    V(([z, x, y]) => {
      const n = Math.max(.25, Math.min(40, z * f)), g = n / z; if (!at) return [n, x * g, y * g];
      return [n, x + (1 - g) * at[0], y + (1 - g) * at[1]];
    });
  }
  useEffect(() => {                                            // native listener: React's wheel handler cannot stop the page from scrolling
    const el = vp.current; if (!el) return;
    const f = e => {
      e.preventDefault(); const cell = [...el.querySelectorAll('.cell')].find(c => c.contains(e.target)) || el, s = cell.querySelector('svg.liveimage'); if (!s) return;
      const b = s.getBoundingClientRect(); zoom(Math.exp(-Math.max(-120, Math.min(120, e.deltaY * (e.deltaMode ? 30 : 1))) * .0015), [e.clientX - b.left - b.width / 2, e.clientY - b.top - b.height / 2]);
    };
    el.addEventListener('wheel', f, { passive: false }); return () => el.removeEventListener('wheel', f);
  }, []);
  useEffect(() => {                                            // display grey levels for the pixel readout
    greys.current = null; if (!name || !img) return; let live = true; const im = new Image; im.crossOrigin = 'anonymous';
    im.onload = () => { if (!live) return; try { const c = document.createElement('canvas'); c.width = im.naturalWidth; c.height = im.naturalHeight; const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(im, 0, 0); greys.current = { x, w: c.width, h: c.height }; } catch { } };
    picture(src(name)).then(u => { if (live) im.src = u; }, () => { }); return () => { live = false; };
  }, [name, img?.width]);
  const at = e => { const b = e.currentTarget.getBoundingClientRect(); return [Math.max(0, Math.min(img.width - .001, (e.clientX - b.left) / b.width * img.width)), Math.max(0, Math.min(img.height - .001, (e.clientY - b.top) / b.height * img.height))]; };
  function hover(e) {
    const p = at(e).map(Math.floor), g = greys.current; let v = ''; if (g && g.w === img.width) try { v = ' · grey ' + g.x.getImageData(p[0], p[1], 1, 1).data[0]; } catch { }
    if (readout.current) readout.current.textContent = `x ${p[0]}, y ${p[1]} px` + v;
  }
  const painting = tool === 'classify' && insp === 'tools' && !pan;
  function brush(e) {
    if (!painting || !img || busy) return; const p = at(e);
    if (e.type === 'pointerdown') {
      if (e.button) return; e.preventDefault();
      if (train.erase) { const i = e.target.closest?.('[data-i]')?.dataset.i; if (i != null) Train(t => ({ ...t, strokes: t.strokes.filter((_, j) => j !== +i) })); return; }
      if (train.strokes.length && train.image !== name) { E(`The strokes belong to ${train.image}. Choose "Start again on this image" to paint here.`); return; }
      e.currentTarget.setPointerCapture(e.pointerId); Draft({ class: train.cls, polygon:!!train.polygon, width: train.width, points: [p.map(v => +v.toFixed(1))] });
    } else if (draft && e.type === 'pointermove') Draft(d => { const q = d.points.at(-1); return d.points.length > 4900 || Math.hypot(p[0] - q[0], p[1] - q[1]) < Math.max(1, d.width / 4) ? d : { ...d, points: [...d.points, p.map(v => +v.toFixed(1))] }; });
    else if (draft && e.type !== 'pointermove') { const d = draft; Draft(null); Train(t => t.strokes.length >= 400 ? t : { ...t, image: name, strokes: [...t.strokes, d] }); }
  }
  async function saved(r) {
    await catalog(); M(''); if (r.names?.length === 1 || r.name) choose(r.name || r.names[0]);
    J(r.name ? 'New image: ' + r.name : r.names.length === 1 ? 'New image: ' + r.names[0] : `${r.names.length} new images saved`); if (r.errors?.length) E(r.errors.map(x => x.image + ': ' + x.error).join(' · '));
  }
  const openStack = f => { Stk(f); M(f.kind === 'stack' ? 'Image stack' : 'Colour picture'); };
  const saveMask = (e, i) => run(async () => saved(await req('derive', post({ image: e.image, steps: [{ do: 'classes', classes: e.params.classes, strokes: e.params.strokes, reference: e.params.reference || e.image, majority:e.params.majority, tiled:e.params.tiled, only: i }] }))));
  function applyCal(e, names) { run(async () => { await req('calibrate', post({ images: names, pixel: e.pixel_new, u_rel: e.u_rel, how: `grating ${e.known_pitch} nm in ${e.image}` })); await catalog(); J(`Pixel size ${sig(e.pixel_new)} nm set for ${names.length} image${names.length > 1 ? 's' : ''}. Run tools again to use it.`); }); }

  const cal = img?.pixel, bar = cal ? (t => [5, 2, 1].map(k => k * 10 ** Math.floor(Math.log10(t))).find(b => b <= t))(cal * img.width * .2) : 100, barpx = cal ? bar / cal : 100;
  const fu = feat?.features_unit || 'nm', picked = feat ? sel.map(id => feat.features.find(f => f.id === id)).filter(Boolean) : [];
  const pair = picked.length === 2 ? { centre: Math.hypot(picked[0].cx - picked[1].cx, picked[0].cy - picked[1].cy) * (cal || 1), gap: gap(picked[0].contour, picked[1].contour) * (cal || 1), u: Math.hypot(picked[0].u, picked[1].u) / 2 } : null;
  const shapes = dsn ? dsel.map(id => dsn.rows.find(r => r.id === id)).filter(Boolean) : [];
  const spair = shapes.length === 2 ? (([a, b]) => ({ design: Math.hypot(a.dx - b.dx, a.dy - b.dy), measured: a.mx != null && b.mx != null ? Math.hypot(a.mx - b.mx, a.my - b.my) * cal : null, u: a.u != null && b.u != null ? Math.hypot(a.u, b.u) / 2 : null }))(shapes) : null;
  const area = (v, u_) => v == null ? '–' : num(v / 1e6) + (u_ == null ? '' : ' ± ' + num(u_ / 1e6));
  const status = r => r.status + (r.merged_with?.length ? ' with ' + r.merged_with.join(', ') : '');
  const pct = v => Math.round(v * 100) + ' %';
  function pinShape() {
    const r = shapes[0];
    if (spair && spair.measured != null) change([...entries, mk({ name: `Shape ${shapes[0].id}–${shapes[1].id} centre distance (design ${num(spair.design)} nm)`, value: +spair.measured.toFixed(1), unit: 'nm', u: spair.u == null ? undefined : +spair.u.toFixed(1), points: shapes.map(r => [r.mx, r.my]), method: 'Distance between the area centroids of the two printed features, compared with the distance between the centroids of their design shapes.' })]);
    else if (r?.length != null) change([...entries, mk({ name: `Shape ${r.id} length (design ${num(r.design_length)} nm)`, value: r.length, unit: 'nm', u: r.u, stats: [{ name: `Shape ${r.id} width (design ${num(r.design_width)} nm)`, value: r.width, unit: 'nm', u: r.u }], method: dsn.method })]);
    else return;
    J('Measurement added'); Tab('measure');
  }
  function pin() {
    if (pair) change([...entries, mk({ name: `Feature ${picked[0].id}–${picked[1].id} centre distance`, value: +pair.centre.toFixed(1), unit: fu, points: [[picked[0].cx, picked[0].cy], [picked[1].cx, picked[1].cy]], stats: [{ name: 'Edge-to-edge gap', value: +pair.gap.toFixed(1), unit: fu, u: +pair.u.toFixed(1) }], method: 'Centre distance between area centroids; gap is the shortest distance between the two edge contours.' })]);
    else if (picked[0]) { const f = picked[0], b = f.box, mid = (a, c) => [(a[0] + c[0]) / 2, (a[1] + c[1]) / 2], long = Math.hypot(b[1][0] - b[0][0], b[1][1] - b[0][1]) >= Math.hypot(b[2][0] - b[1][0], b[2][1] - b[1][1]); change([...entries, mk({ name: `Feature ${f.id} length`, value: f.length, unit: fu, u: f.u, points: long ? [mid(b[0], b[3]), mid(b[1], b[2])] : [mid(b[0], b[1]), mid(b[2], b[3])], stats: [{ name: `Feature ${f.id} width`, value: f.width, unit: fu, u: f.u }], method: feat.method })]); }
    J('Measurement added'); Tab('measure');
  }
  const pxu = profs[0]?.x_unit || (refProfiles.length ? 'nm' : 'px'), pk = pxu === 'nm' && unit === 'µm' ? 1000 : 1, xlabel = pxu === 'nm' ? unit : 'px';
  const scaleY = (y, on) => { if (!on) return v => v; const lo = Math.min(...y), hi = Math.max(...y); return v => (v - lo) / (hi - lo || 1); };
  const plotSeries = [
    ...profs.filter(e => e.visible && e.x).map(e => { const f = scaleY(e.series, pnorm); return { key: e.id, label: 'P' + e.pn, color: ser[(e.pn - 1) % 8], x: e.x, y: e.series.map(f), fit: e.fit && e.fit.curve.map(([a, b]) => [a, f(b)]) }; }),
    ...(pxu === 'nm' ? refProfiles.filter(f => prefs.includes(f.name)).map(f => { const g = scaleY(f.y, pnorm), j = refProfiles.indexOf(f); return { key: 'ref:' + f.name, label: f.name, color: ser[7 - j % 2], dash: true, x: f.x.map(v => v * 1000), y: f.y.map(g) }; }) : [])];
  // value ± uncertainty, both rounded to two significant digits of the uncertainty
  const vu = (v, u_) => { if (u_ == null || !isFinite(u_) || u_ <= 0) return String(+v.toPrecision(4)); const d = Math.max(0, Math.min(6, 1 - Math.floor(Math.log10(u_)))); return v.toFixed(d) + ' ± ' + u_.toFixed(d); };
  const fp = (pa, e) => { const k = pa.unit === 'x' && e.x_unit === 'nm' && unit === 'µm' ? 1000 : 1; return vu(pa.value / k, pa.u == null ? null : pa.u / k) + (pa.unit === 'x' ? ' ' + (e.x_unit === 'nm' ? unit : 'px') : pa.unit === 'y/x' ? ' per ' + e.x_unit : ''); };
  const poor = f => f && (f.r2 < .8 || (f.model === 'steps' ? f.steps.some(sq => sq.u == null || sq.u > sq.width / 2) : f.params.some(pa => pa.unit === 'x' && pa.u != null && pa.u > Math.abs(pa.value) / 2 && /width|FWHM/i.test(pa.name))));
  const refitOne = async (e, model) => { const r = await req(e.profile_type === 'radial' ? 'tool/radial' : 'tool/profile', post({ image: e.image, points: e.points, width: e.width, fit: model, polarity: ppol, range: model === 'none' ? undefined : prange })); return { ...r, name: e.name, fit: r.fit }; };
  function refit(e, model) { run(async () => { const r = await refitOne(e, model); change(entries.map(x => x.id === e.id ? { ...x, ...r } : x)); J(`${e.name}: ${r.fit ? r.fit.model + ' fit, R² ' + r.fit.r2.toFixed(4) : 'fit removed'}`); }); }
  const recorded = recipe ? recipe.steps.map((s, i) => ({ id: 'r' + i, name: 'from ' + recipe.file, ...s })) : current.filter(e => e.tool && !['counter'].includes(e.tool));
  const pickedSteps = () => recorded.filter(e => (bstep || recorded.map(x => x.id)).includes(e.id));
  function saveRecipe() {
    const steps = pickedSteps().map(e => ({ tool: e.tool, params: Object.fromEntries(Object.entries(e.params || {}).filter(([k]) => k !== 'image')) }));
    download(new Blob([JSON.stringify({ semlab_recipe: 1, steps, ...(bproc && psteps.length ? { process: cleanSteps(psteps) } : {}) }, null, 1)], { type: 'application/json' }), 'recipe.json'); J('Recipe saved');
  }
  async function loadRecipe(f) {
    try {
      const r = JSON.parse(await f.text()); if (r?.semlab_recipe !== 1 || !Array.isArray(r.steps) || !r.steps.every(s => typeof s?.tool === 'string')) throw 0;
      const ps = (Array.isArray(r.process) ? r.process : []).filter(s => typeof s?.do === 'string').map(s => s.do === 'mask' ? { ...s, auto: s.threshold == null } : s);
      Recipe({ file: f.name, steps: r.steps.map(s => ({ tool: s.tool, params: s.params || {} })) }); Bstep(null); Bproc(ps.length > 0); Psteps(ps); J('Recipe loaded: ' + f.name);
    } catch { E('This is not a SEMLab recipe file.'); }
  }
  const stepLabel = e => (spec.find(x => x[0] === e.tool)?.[1] || e.tool) + (e.params?.points ? ` (${e.params.points.length} points)` : '') + ' · ' + e.name;
  function runBatch() {
    let ims = images.filter(f => (bsel || images.map(x => x.name)).includes(f.name)).map(f => f.name), steps = pickedSteps(), pre = bproc && psteps.length;
    if (!ims.length || !steps.length) return;
    run(async () => {
      let note = '';
      if (pre) { const d = await req('derive', post({ images: ims, steps: cleanSteps(psteps) })); await catalog(); ims = d.names; note = d.errors.length ? ` · ${d.errors.length} not processed (${d.errors[0].error})` : ''; if (!ims.length) throw Error(d.errors[0]?.error || 'No image was processed.'); }
      const r = await req('batch', post({ images: ims, steps: steps.map(e => ({ tool: e.tool, params: e.params })), full: blay }));
      Bres({ ...r, steps: steps.map(stepLabel) });
      if (blay) change([...entries.filter(x => !(ims.includes(x.image) && x.image !== name && r.rows.some(q => q.image === x.image && q.result?.kind && q.result.kind === x.kind))), ...r.rows.filter(q => q.result && q.image !== name).map(q => ({ ...mk(q.result), image: q.image, tool: q.tool }))]);
      J(`Batch: ${steps.length} step${steps.length > 1 ? 's' : ''} on ${ims.length} image${ims.length > 1 ? 's' : ''}, ${r.rows.filter(q => q.error).length} errors` + note);
    });
  }
  function exportBatch() {
    const rows = [['Image', 'Step', 'Tool', 'Result', 'Value', '± 1σ', 'Unit', 'Extra', 'Error']];
    for (const q of bres.rows) rows.push([q.image, q.step + 1, q.tool, q.name ?? '', q.value ?? '', q.u ?? '', q.unit ?? '', [...Object.entries(q).filter(([k, v]) => !['image', 'step', 'tool', 'name', 'value', 'u', 'unit', 'kind', 'stats', 'error', 'result'].includes(k) && v != null).map(([k, v]) => k + '=' + v), ...(q.stats || []).map(x => `${x.name}=${x.value} ${x.unit}`)].join('; '), q.error ?? '']);
    download(new Blob([rows.map(r => r.map(c => /[",\n;]/.test(String(c)) ? '"' + String(c).replace(/"/g, '""') + '"' : c).join(',')).join('\n')], { type: 'text/csv' }), 'batch.csv');
  }
  function fitAll() { run(async () => { let es = entries; for (const e of profs) { const r = await refitOne(e, pfit); es = es.map(x => x.id === e.id ? { ...x, ...r } : x); } change(es); J(`${pfit === 'none' ? 'Removed fits from' : 'Fitted'} ${profs.length} profile${profs.length > 1 ? 's' : ''}`); }); }
  function exportProfiles() {
    const rows = [['Profile', 'Image', `Distance (${pxu})`, 'Mean intensity', 'SD across band', 'Band width (px)']];
    for (const e of profs) e.x?.forEach((x, i) => rows.push([e.name, e.image, x, e.series[i], e.sd?.[i] ?? '', e.width]));
    rows.push([], ['Profile', 'Fit model', 'Parameter', 'Value', '± 1σ', 'Unit', 'R²', `Fit range (${pxu})`]);
    for (const e of profs) e.fit?.params.forEach(pa => rows.push([e.name, e.fit.model, pa.name, pa.value, pa.u ?? '', pa.unit === 'x' ? e.x_unit : pa.unit === 'y/x' ? 'per ' + e.x_unit : 'intensity', e.fit.r2, e.fit.range.map(v => v.toFixed(1)).join(' to ')]));
    if (profs.some(e => e.fit?.steps)) { rows.push([], ['Profile', 'Segment', '#', `Start (${pxu})`, `End (${pxu})`, `Width (${pxu})`, '± 1σ']); for (const e of profs) e.fit?.steps?.forEach(q => rows.push([e.name, q.kind, q.index, q.start, q.end, q.width, q.u ?? ''])); }
    csv(rows, name.replace(/\.tiff?$/i, '') + '-profiles.csv');
  }
  useEffect(() => {
    if (tool !== 'threshold' || !name || !entries.some(e => e.kind === 'threshold' && e.image === name)) return;
    const id = setTimeout(() => analyse('threshold', tq), 250);
    return () => clearTimeout(id);
  }, [tq]);
  useEffect(() => { store.set('semlab-theme', light ? 'light' : 'dark'); }, [light]);
  const vw = views[name] || VIEW0, viewDirty = JSON.stringify(vw) !== JSON.stringify(VIEW0);
  const setView = d => Views(v => ({ ...v, [name]: { ...(v[name] || VIEW0), ...d } }));
  useEffect(() => { if (insp === 'view' && name) req('levels?name=' + encodeURIComponent(name)).then(r => { const m = Math.max(...r.hist.slice(1, 255)) || 1; Hist({ ...r, norm: r.hist.map(v => Math.min(1, v / m)) }); }).catch(() => Hist(null)); }, [insp, name]);
  function autoLevels() { if (!hist) return; setView({ lo: hist.lo / 255, hi: Math.max(hist.hi, hist.lo + 2) / 255 }); J('Display levels set to the 0.5–99.5 % range of the image area'); }
  const lastLine = [...current].reverse().find(e => e.name === 'Distance' && e.length_px);
  function calibrate(pixel, how) { run(async () => { await req('calibrate', post({ image: name, pixel, how })); await catalog(); CalV(''); Known(''); J(pixel ? `Calibration set: ${num(pixel)} nm/px. Run tools again to use it.` : 'Calibration from file metadata restored'); }); }
  const group = comp?.find(g => g.images.some(i => i.name === name)), tracks = tab === 'compare' && group?.images.find(i => i.name === name)?.boxes;
  const tabs = [['measure', 'Measurements'], ['features', 'Features'], ['profiles', 'Profiles' + (profs.length ? ' (' + profs.length + ')' : '')], ['particles', 'Particles' + (parts ? ' (' + parts.particles.length + ')' : '')], ['compare', 'Image comparison'], ['design', 'Design comparison'], ['anomalies', 'Anomalies' + (anom ? ' (' + anom.flags.length + ')' : '')], ['batch', 'Batch' + (bres ? ' (' + new Set(bres.rows.map(q => q.image)).size + ')' : '')]];
  const setCfg = (k, v) => Cfg(c => ({ ...c, [k]: v }));
  const settingsForm = <>
    <label>Edge level (% of step)<input type="number" min="20" max="80" value={cfg.level} onChange={e => setCfg('level', e.target.value)} /></label>
    <label>Min. area (px²)<input type="number" min="1" value={cfg.min_area} onChange={e => setCfg('min_area', e.target.value)} /></label>
    <label>Edge uncertainty (px)<input type="number" min="0" max="10" step=".1" value={cfg.pixel_err} onChange={e => setCfg('pixel_err', e.target.value)} /></label>
    <label className="chk"><input type="checkbox" checked={cfg.bright} onChange={e => setCfg('bright', e.target.checked)} />Features are brighter than background</label>
  </>;

  return <div className={'app ' + (light ? 'light' : '')} onDragOver={e => { if ([...(e.dataTransfer?.types || [])].includes('Files')) e.preventDefault(); }} onDrop={e => { const fs = [...(e.dataTransfer?.files || [])]; if (fs.length) { e.preventDefault(); upload(fs); } }}>
    <header><strong><Microscope />Nanoveris Studio</strong><span className="divider" /><span className="muted">Workspace</span><ChevronRight size={13} /> {proj==='SEMLab project'?'Untitled project':proj}<div className="flex" /><nav className="nvModes" aria-label="Microscope">{['SEM','TEM','AFM'].map(s=><button key={s} aria-pressed={tool==='workbench' && scope===s} onClick={()=>{Scope(s);pick('workbench')}}>{s}</button>)}</nav><Icon i={light ? Moon : Sun} text="Switch theme" fn={() => L(!light)} /><Icon i={Keyboard} text="Keyboard shortcuts" fn={() => M('Keyboard shortcuts')} /><Icon i={Save} text="Save whole project" fn={() => save('project')} /><button className="primary" onClick={() => M('Import files')}><Upload size={15} />Import files</button></header>
    {err && <div role="alert" className="error">{err}<button onClick={() => E('')}>Dismiss</button></div>}
    <main>
      <aside><label>PROJECT EXPLORER</label>{pedit === null ? <h3 className="projname"><FolderOpen /><span>{proj==='SEMLab project'?'Untitled project':proj}</span><button className="iconlink" aria-label="Rename project" title="Rename project" onClick={() => Pedit(proj)}><Pencil size={13} /></button></h3>
          : <form className="projedit" onSubmit={e => { e.preventDefault(); run(async () => { const r = await req('project', post({ name: pedit })); Proj(r.name); Pedit(null); J('Project renamed'); }); }}><input autoFocus aria-label="Project name" maxLength={80} value={pedit} onChange={e => Pedit(e.target.value)} onKeyDown={e => e.key === 'Escape' && Pedit(null)} /><button className="link" type="submit">Save</button></form>}<small>Microscopy project</small><hr />
        <div className="fsearch"><Search size={14} /><input aria-label="Search images" placeholder="Search name, tag, note, kV…" value={fq} onChange={e => Fq(e.target.value)} />{fq && <button aria-label="Clear search" onClick={() => Fq('')}><X size={12} /></button>}</div>
        <label className="fsort">Sort<select aria-label="Sort images" value={fsort} onChange={e => Fsort(e.target.value)}><option value="name">Name</option><option value="acquired">Date acquired</option><option value="imported">Recently imported</option><option value="mag">Magnification (high first)</option><option value="pixel">Pixel size (fine first)</option><option value="starred">Starred first</option></select></label>
        {fsel.length > 1 && <div className="fselbar"><b>{fsel.length} selected</b><button className="link" onClick={() => openEdit(fsel)}>Organise</button><button className="link" onClick={() => removeFiles(fsel)}>Trash</button><button className="link" onClick={() => Fsel([])}>Clear</button></div>}
        <button className="row" aria-expanded={expanded} onClick={() => Ex(!expanded)}>{expanded ? <ChevronDown /> : <ChevronRight />}<Folder /> Images<em>{fq.trim() ? `${shown.length} of ${images.length}` : images.length}</em></button>
        {expanded && folders.map(fd => <div key={fd || '(top)'} className="fgroup">{fd && <button className="row sub" aria-expanded={!shut[fd]} onClick={() => Shut(o => ({ ...o, [fd]: !o[fd] }))}>{shut[fd] ? <ChevronRight /> : <ChevronDown />}<Folder />{fd.split('/').join(' / ')}<em>{shown.filter(f => (f.folder || '') === fd).length}</em></button>}{!shut[fd] && shown.filter(f => (f.folder || '') === fd).map(fileRow)}</div>)}
        {expanded && !shown.length && <p className="empty small">{images.length ? 'No image matches the search.' : 'No images yet. Use Import files.'}</p>}
        <hr /><label>REFERENCE FILES</label>{refs.map(f => <div className="filerow" key={f.name}><button className="ref" onClick={() => refFile(f)}>{f.kind === 'design' ? <File /> : f.kind === 'map' ? <Atom /> : f.kind === 'profile' ? <Activity /> : <Layers />}{f.name}</button><button className="fmore" aria-label={'Organise ' + f.name} title="Rename, folder, tags, download or remove" onClick={() => openEdit([f.name])}><MoreHorizontal size={15} /></button></div>)}
        <div className="sidefoot"><LockKeyhole />Originals read-only<div className="flex" /><button className="link" onClick={openTrash}><Trash2 size={13} />Trash</button></div></aside>

      <section className="center"><div className="title"><label>IMAGE WORKSPACE</label><h1>{name || 'Image workspace'}</h1><small>{tool==='workbench'?{SEM:'Scanning electron microscopy',TEM:'Transmission electron microscopy',AFM:'Atomic force microscopy'}[scope]:'Microscopy'} <b>·</b> {img?.source || 'Waiting for image'}</small></div>
        <div className="canvasbox"><div className="toolbar"><Icon i={MousePointer2} text="Select" on={!pan} fn={() => P(false)} /><Icon i={Hand} text="Pan" on={pan} fn={() => P(true)} /><span className="divider" /><Icon i={Undo2} text="Undo" fn={undo} /><Icon i={Redo2} text="Redo" fn={redo} /><span className="divider" /><button disabled={!img} title="Crop, denoise, flatten, combine… and save as a new image (I)" onClick={() => M('Process image')}><Workflow size={16} />Process</button><div className="flex" /><label className="sidesel"><Columns2 size={15} /><span className="sr">Side by side with</span><select aria-label="Show side by side with" value={side} onChange={e => Side(e.target.value)}><option value="">Single view</option>{files.filter(f => f.kind === 'image' && f.name !== name).map(f => <option key={f.name} value={f.name}>Beside {f.name}</option>)}</select></label><span className="divider" /><Icon i={Minus} text="Zoom out" fn={() => zoom(.8)} /><code>{Math.round(view[0] * 100)}%</code><Icon i={Plus} text="Zoom in" fn={() => zoom(1.25)} /><Icon i={Maximize} text="Fit image" fn={() => V([1, 0, 0])} /></div>
          <div ref={vp} className="viewport liveview" onPointerDown={e => { if (pan) { e.currentTarget.setPointerCapture(e.pointerId); drag.current = [e.clientX, e.clientY]; } }} onPointerMove={e => { if (!drag.current) return; const [x, y] = drag.current; drag.current = [e.clientX, e.clientY]; V(([z, a, b]) => [z, a + e.clientX - x, b + e.clientY - y]); }} onPointerUp={() => drag.current = null}>
            <div className={side && side !== name ? 'montage' : 'single'}><div className="cell">
            {img && <svg className={'liveimage' + (view[0] * 700 > 2 * img.width ? ' pixels' : '')} onPointerDown={brush} onPointerMove={brush} onPointerUp={brush} onPointerCancel={brush} onMouseMove={e => { hover(e); if (!side) return; const b = e.currentTarget.getBoundingClientRect(); Hov([(e.clientX - b.left) / b.width, (e.clientY - b.top) / b.height]); }} onMouseLeave={() => { Hov(null); if (readout.current) readout.current.textContent = ''; }} style={{ transform: 'translate(' + view[1] + 'px,' + view[2] + 'px) scale(' + view[0] + ')', cursor: pan ? 'grab' : tool === 'features' || tool === 'anomalies' ? 'pointer' : 'crosshair', aspectRatio: img.width + '/' + img.height, width: 'min(94cqw,' + (88 * img.width / img.height) + 'cqh)' }} viewBox={'0 0 ' + img.width + ' ' + img.height} onClick={point}>
              <defs><filter id="disp" colorInterpolationFilters="sRGB">
                <feComponentTransfer>{['R', 'G', 'B'].map(c => { const F = 'feFunc' + c; return <F key={c} type="linear" slope={1 / Math.max(.01, vw.hi - vw.lo)} intercept={-vw.lo / Math.max(.01, vw.hi - vw.lo)} />; })}</feComponentTransfer>
                <feComponentTransfer>{['R', 'G', 'B'].map(c => { const F = 'feFunc' + c; return <F key={c} type="gamma" amplitude="1" exponent={vw.gamma} offset="0" />; })}</feComponentTransfer>
                {CMAPS[vw.cmap] && <feComponentTransfer>{['R', 'G', 'B'].map((c, k) => { const F = 'feFunc' + c; return <F key={c} type="table" tableValues={CMAPS[vw.cmap].map(x => x[k]).join(' ')} />; })}</feComponentTransfer>}
              </filter></defs>
              {showOrig && <SvgPic href={src(name)} width={img.width} height={img.height} filter={viewDirty ? 'url(#disp)' : undefined} />}
              {current.filter(e => e.visible).map((e, i) => <g key={e.id} opacity={e.opacity ?? 1}>
                {e.overlay && <image href={e.overlay} width={img.width} height={img.height} opacity={e.kind === 'design' && dirty ? .25 : 1} />}
                {e.kind === 'design' && <g className={'cad' + (byDesign && !pan ? ' pickable' : '')} transform={'matrix(' + nudge.join(' ') + ')'}>{(e.bridges || []).map((b, k) => <polygon key={'b' + k} className="bridge" points={b.polygon.map(x => x.join(',')).join(' ')}><title>{`Merged area between shapes ${b.a} and ${b.b}`}</title></polygon>)}{e.outline.map((p, k) => <polygon key={k} className={dsel.includes(e.rows[k]?.id) ? 'on' : ''} points={p.map(x => x.join(',')).join(' ')} onClick={ev => { if (byDesign && !pan && e.rows[k]) { ev.stopPropagation(); selectShape(e.rows[k].id); } }}><title>{e.rows[k] ? `Shape ${e.rows[k].id} · ${e.rows[k].shape} · ${status(e.rows[k])}` : ''}</title></polygon>)}</g>}
                {e.kind === 'anomalies' && e.flags.map(f => <g key={f.id} className={'flag' + (open === f.id ? ' on' : '')} onClick={ev => { ev.stopPropagation(); Open(f.id); Hl(f.box); Tab('anomalies'); }}><circle cx={f.x} cy={f.y} r="11" /><text x={f.x} y={f.y + 4.5} textAnchor="middle">{f.id}</text><title>{f.title}</title></g>)}
                {e.kind === 'features' && tab !== 'compare' && !byDesign && e.features.map(f => <polygon key={f.id} className={'feat' + (sel.includes(f.id) ? ' on' : '') + (f.truncated ? ' cut' : '')} points={f.box.map(x => x.join(',')).join(' ')} onClick={ev => { if (tool === 'features' && !pan) { ev.stopPropagation(); selectFeature(f.id); } }}><title>{`Feature ${f.id}: ${pm(f.length, f.u, fu)} × ${pm(f.width, f.u, fu)} ${lu(fu)}`}</title></polygon>)}
                {e.kind === 'profile' && (c => <g className="profline" stroke={c} fill={c}>{e.profile_type === 'radial' ? <><circle cx={e.points[0][0]} cy={e.points[0][1]} r={Math.hypot(e.points[1][0] - e.points[0][0], e.points[1][1] - e.points[0][1])} fill="none" strokeWidth="2" strokeDasharray="6 4" vectorEffect="non-scaling-stroke" /><line x1={e.points[0][0]} y1={e.points[0][1]} x2={e.points[1][0]} y2={e.points[1][1]} strokeWidth="1.5" vectorEffect="non-scaling-stroke" /></> : <>{e.width > 1 && <polyline fill="none" points={e.points.map(q => q.join(',')).join(' ')} strokeWidth={e.width} strokeOpacity=".28" strokeLinejoin="round" />}<polyline fill="none" points={e.points.map(q => q.join(',')).join(' ')} strokeWidth="2" vectorEffect="non-scaling-stroke" /></>}{e.points.map(([x, y], j) => <circle key={j} cx={x} cy={y} r={3.5 * u} />)}<text stroke="none" x={e.points.at(-1)[0] + 6 * u} y={e.points.at(-1)[1] - 6 * u} fontSize={17 * u} style={{ paintOrder: 'stroke', stroke: '#0b1220', strokeWidth: 3 * u }}>P{e.pn}</text></g>)(SERIES.dark[(e.pn - 1) % 8])}
                {e.kind === 'roi' && <g className="roishape"><polygon points={e.points.map(p => p.join(',')).join(' ')} /><text x={e.centroid[0]} y={e.centroid[1]} fontSize={22 * u} textAnchor="middle" style={{ strokeWidth: 3 * u }}>{fmtA(e.value, e.unit)}</text></g>}
                {e.kind === 'counter' && <g className="marks">{e.points.map(([x, y], j) => <g key={j} style={{ color: SERIES[light ? 'light' : 'dark'][e.categories[j]] }}><circle cx={x} cy={y} r={11 * u} style={{ strokeWidth: 3.5 * u }} /><circle cx={x} cy={y} r={2.5 * u} className="dotc" /><text x={x + 13 * u} y={y - 10 * u} fontSize={18 * u} style={{ strokeWidth: 3 * u }}>{j + 1}</text></g>)}</g>}
                {e.kind === 'roughness' && <g className="rough">{e.edge_points.map((ed, k) => <polyline key={k} points={ed.map(p => p.join(',')).join(' ')} style={{ strokeWidth: 2 * u }} />)}<line className="axisline" x1={e.points[0][0]} y1={e.points[0][1]} x2={e.points[1][0]} y2={e.points[1][1]} style={{ strokeWidth: 1.5 * u }} /><text x={e.points[0][0] + 10 * u} y={e.points[0][1] - 10 * u} fontSize={18 * u} style={{ strokeWidth: 3 * u }}>LWR {fmt(e.value, e.unit)}</text></g>}
                {e.kind === 'thickness' && <g className="thick"><line x1={e.points[0][0]} y1={e.points[0][1]} x2={e.points[1][0]} y2={e.points[1][1]} />{(e.edges || []).map((ed, k) => <g key={k}>{ed.map(([x, y], j) => <circle key={j} cx={x} cy={y} r={3.5 * u} />)}<line className="span" x1={ed[0][0]} y1={ed[0][1]} x2={ed[1][0]} y2={ed[1][1]} /></g>)}<text x={e.points[1][0] + 8 * u} y={e.points[1][1]} fontSize={16 * u} style={{ strokeWidth: 3 * u }}>{fmt(e.value, e.unit)}{e.u != null ? ' ± ' + q(e.u, e.unit) : ''}</text></g>}
                {e.kind === 'particles' && psel != null && (f => f && <polygon className="hl" points={f.contour.map(p => p.join(',')).join(' ')} />)(e.particles.find(f => f.id === psel))}
                {e.points && !['profile', 'roi', 'thickness', 'roughness', 'counter'].includes(e.kind) && <g stroke={palette[i % 3]} fill={palette[i % 3]}><polyline fill="none" strokeWidth="2.5" vectorEffect="non-scaling-stroke" points={e.points.map(p => p.join(',')).join(' ')} />{e.points.map(([x, y], j) => <circle key={j} cx={x} cy={y} r={4 * u} />)}<text stroke="none" x={e.points[0][0] + 5 * u} y={e.points[0][1] - 8 * u} fontSize={18 * u} style={{ paintOrder: 'stroke', stroke: '#151515', strokeWidth: 3 * u }}>{fmt(e.value, e.unit)}</text></g>}
              </g>)}
              {tracks && tracks.map(b => <g key={b.id} className="track"><polygon points={b.box.map(x => x.join(',')).join(' ')} /><text x={b.cx} y={b.cy + 4} textAnchor="middle">T{b.track}</text></g>)}
              {spair && spair.measured != null && byDesign && <line className="pairline" x1={shapes[0].mx} y1={shapes[0].my} x2={shapes[1].mx} y2={shapes[1].my} />}
              {picked.length === 2 && !byDesign && <line className="pairline" x1={picked[0].cx} y1={picked[0].cy} x2={picked[1].cx} y2={picked[1].cy} />}
              {tool === 'classify' && insp === 'tools' && train.image === name && <Strokes tr={train} />}{draft && <Strokes tr={{ strokes: [] }} draft={draft} />}
              {hl && <polygon className="hl" points={hl.map(x => x.join(',')).join(' ')} />}
              {tool === 'roi' && pts.length > 1 && <polyline className="roidraft" points={pts.map(p => p.join(',')).join(' ')} />}
              {pts.map(([x, y], i) => <circle key={i} cx={x} cy={y} r={5 * u} fill="#7cc4ff" className={tool === 'roi' && i === 0 && pts.length >= 3 ? 'closeme' : ''} />)}
              <g transform={`translate(${img.width - barpx - 24 * u0} ${img.height - 15 * u0}) scale(${u0})`}><rect x="-7" y="-25" width={barpx / u0 + 14} height="32" fill="#111c" /><text fill="white" fontSize="16" x={barpx / u0 / 2} y="-6" textAnchor="middle">{cal ? fmt(bar, 'nm') : '100 px'}</text><rect width={barpx / u0} height="4" fill="white" /></g>
            </svg>}</div>
            {side && side !== name && (() => { const f = files.find(x => x.name === side); if (!f) return null; const lay = entries.filter(e => e.image === side && e.visible !== false && e.overlay); return <div className="cell"><svg className="liveimage side" aria-label={'Side-by-side view of ' + side} style={{ transform: 'translate(' + view[1] + 'px,' + view[2] + 'px) scale(' + view[0] + ')', aspectRatio: f.width + '/' + f.height, width: 'min(94cqw,' + (88 * f.width / f.height) + 'cqh)' }} viewBox={'0 0 ' + f.width + ' ' + f.height}><SvgPic href={src(side)} width={f.width} height={f.height} />{lay.map(e => <image key={e.id} href={e.overlay} width={f.width} height={f.height} opacity={e.opacity ?? 1} />)}{hov && <g className="xhair"><line x1={hov[0] * f.width} x2={hov[0] * f.width} y1="0" y2={f.height} /><line y1={hov[1] * f.height} y2={hov[1] * f.height} x1="0" x2={f.width} /></g>}</svg><span className="canvaslabel">{side}{f.pixel && img?.pixel && Math.abs(f.pixel - img.pixel) / img.pixel > .01 ? ' · other magnification' : ''}</span></div>; })()}</div>
            {img && [img.detector, img.voltage].some(x => x && x !== 'Not recorded') && <span className="canvaslabel">{[img.detector, img.voltage].filter(x => x && x !== 'Not recorded').join('  /  ')}</span>}</div>
          <div className="canvasfoot"><span className="dot" />{pan ? 'Pan' : insp === 'design' ? 'Design alignment' : t[1]}{pts.length ? ' · ' + pts.length + '/' + t[4] + ' points' : ''}{dsn && dirty ? ' · overlay moved, deviation map not yet updated' : ''}<div className="flex" /><span ref={readout} className="readout" /><span>{cal ? sig(cal) + ' nm/px' : 'Pixel units'}</span></div></div>

        <section className="results"><div className="bar"><Table2 /><h3>Results</h3><div className="flex" /><button onClick={() => M('Export report')}><Download />Export</button></div>
          <nav>{tabs.map(([k, l]) => <button key={k} className={tab === k ? 'tabon' : ''} onClick={() => { Tab(k); if (k === 'compare' && !comp) compare(); }}>{l}</button>)}</nav>
          <div className="scroll">
            {tab === 'measure' && <><table><thead><tr>{['ID', 'Measurement', 'Value', 'Layer'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{current.map((r, i) => <tr key={r.id} onClick={() => { G(r); M('Analysis result'); }}><td><i style={{ background: palette[i % 3] }} />{i + 1}</td><td>{r.name}</td><td>{r.unit === 'nm²' ? fmtA(r.value, r.unit) : fmt(r.value, r.unit)}{r.u != null && ' ± ' + (r.u ? +(r.unit === 'nm' && unit === 'µm' ? r.u / 1000 : r.u).toPrecision(2) : 0)}</td><td>{r.points ? 'Annotation' : 'Analysis'}</td></tr>)}</tbody></table>{!current.length && <p className="empty">No results yet. Click a feature on the specimen to measure it, or pick another tool.</p>}</>}

            {tab === 'features' && byDesign && (dsn ? <><p className="empty">{dsn.rows.length} design shapes in view · identified from {cad?.name}. Click a shape on the image or a row.</p>
              <table><thead><tr>{['Shape', 'Type', 'Layer', 'Status', `Length design → SEM (${unit})`, `Width design → SEM (${unit})`, `± (${unit})`, 'Area design → SEM (µm²)', 'Printed'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{dsn.rows.map(r => <tr key={r.id} className={(dsel.includes(r.id) ? 'rowon ' : '') + (r.status === 'merged' ? 'mrg' : '')} onClick={() => selectShape(r.id)}><td>{r.id}</td><td>{r.shape}</td><td>{r.layer}</td><td>{status(r)}</td><td>{q(r.design_length)} → {q(r.length ?? r.group_length)}{r.group_length != null && ' (merged outline)'}</td><td>{q(r.design_width)} → {q(r.width ?? r.group_width)}</td><td>{q(r.u)}</td><td>{area(r.design_area)} → {area(r.area ?? r.group_area, r.u_area)}</td><td>{r.coverage == null ? '–' : pct(r.coverage)}</td></tr>)}</tbody></table></> : <p className="empty">No design alignment for this image yet. {cad ? <button className="link" onClick={() => { if (!chosen.length) K(cad.default_layers); align(true, () => { }); }}>Identify features from {cad.name}</button> : 'Import a DXF drawing first.'}</p>)}

            {tab === 'features' && !byDesign && (feat ? <><p className="empty">{feat.features.length} features · {feat.stats.map(s => `${s.name} ${fmt(s.value, s.unit)}`).join(' · ')}</p>
              <table><thead><tr>{['ID', 'Type', `Length (${lu(fu)})`, `Width (${lu(fu)})`, `± (${lu(fu)})`, `Edge roughness 3σ (${lu(fu)})`, `Pitch (${lu(fu)})`].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{feat.features.map(f => <tr key={f.id} className={sel.includes(f.id) ? 'rowon' : ''} onClick={() => selectFeature(f.id)}><td>{f.id}</td><td>{f.truncated ? 'cut by edge' : f.kind}</td><td>{q(f.length, fu)}</td><td>{q(f.width, fu)}</td><td>{q(f.u, fu)}</td><td>{q(f.ler, fu)}</td><td>{f.pitch == null ? '–' : pm(f.pitch, f.u_pitch, fu)}</td></tr>)}</tbody></table></> : <p className="empty">No features detected for this image yet. <button className="link" onClick={() => detect()}>Detect features</button></p>)}

            {tab === 'profiles' && <div className="profiles">
              <div className="ptools"><label className="chk"><input type="checkbox" checked={pnorm} onChange={e => Pnorm(e.target.checked)} />Normalise (0–1)</label>
                {refProfiles.length > 0 && pxu === 'nm' && <span className="refpick">Reference{refProfiles.map(f => <label className="chk" key={f.name}><input type="checkbox" checked={prefs.includes(f.name)} onChange={e => Prefs(r => e.target.checked ? [...r, f.name] : r.filter(n => n !== f.name))} />{f.name}</label>)}</span>}
                <div className="flex" />
                {prange && <span className="chip">Fit range {q(prange[0], pxu)}–{q(prange[1], pxu)} {xlabel}<button aria-label="Clear fit range" title="Clear fit range" onClick={() => Prange(null)}><X size={12} /></button></span>}
                {profs.length > 0 && <button className="link" onClick={exportProfiles}><Download size={13} />Export CSV</button>}</div>
              {plotSeries.length ? <>
                <div className="legendrow">{plotSeries.map(s => <span key={s.key}><i className={s.dash ? 'dash' : ''} style={{ background: s.dash ? undefined : s.color, borderColor: s.color }} />{s.label}</span>)}{plotSeries.some(s => s.fit) && <span><i className="dash fitkey" />fit</span>}</div>
                <ProfilePlot series={plotSeries} k={pk} xunit={xlabel} ylabel={pnorm ? 'Normalised intensity' : 'Intensity (native)'} range={prange} setRange={Prange} />
                <p className="empty hint">Hover to read values. Drag across the plot to set the fit range, click once to clear it. Choose a fit per profile below, or set one model for all in the Inspector.</p></>
                : <p className="empty">No profiles yet. Choose <b>Line profile</b> (L) and click two points on the image. Every profile you draw is kept here, so you can overlay and fit several.</p>}
              {profs.length > 0 && <table><thead><tr>{['Profile', `Length (${xlabel})`, 'Band', 'Fit model', 'Fit result (± 1σ)', 'R²', ''].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{profs.map(e => <tr key={e.id} className={e.visible ? '' : 'dim'}>
                <td><i style={{ background: ser[(e.pn - 1) % 8] }} />P{e.pn}</td><td>{q(e.value, e.unit)}</td><td>{e.width ?? 1} px{e.width_nm && e.width > 1 ? ` · ${q(e.width_nm)} ${unit}` : ''}</td>
                <td><select className="mini" aria-label={'Fit model for ' + e.name} value={e.fit?.model || 'none'} disabled={busy || !e.x} onChange={ev => refit(e, ev.target.value)}>{FITS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></td>
                <td className="params" title={e.fit?.params.map(pa => pa.name + ': ' + fp(pa, e)).join('\n')}>{e.fit ? e.fit.params.slice(0, 3).map(pa => <div key={pa.name}><span>{pa.name}</span> {fp(pa, e)}</div>) : '–'}</td>
                <td className={poor(e.fit) ? 'poor' : ''} title={poor(e.fit) ? 'Poor fit: the model does not describe this profile well, or a width is not constrained. Try another model or set a fit range.' : undefined}>{e.fit ? e.fit.r2.toFixed(4) + (poor(e.fit) ? ' · poor fit' : '') : '–'}</td>
                <td><div className="acts"><Icon i={e.visible ? Eye : EyeOff} text={'Toggle ' + e.name} fn={() => change(entries.map(r => r.id === e.id ? { ...r, visible: !r.visible } : r))} /><Icon i={X} text={'Delete ' + e.name} fn={() => change(entries.filter(r => r.id !== e.id))} /></div></td></tr>)}</tbody></table>}
              {profs.filter(e => e.fit?.steps?.length).map(e => <div key={'st' + e.id} className="steps">
                <div className="bar"><b><i style={{ background: ser[(e.pn - 1) % 8] }} />P{e.pn} steps</b><em>{e.fit.steps.filter(q => q.kind === 'line').length} lines · {e.fit.steps.filter(q => q.kind === 'gap').length} gaps</em><div className="flex" />
                  <button className="link" onClick={() => csv([['Profile', 'Segment', '#', `Start (${e.x_unit})`, `End (${e.x_unit})`, `Width (${e.x_unit})`, `± 1σ (${e.x_unit})`, 'Level'], ...e.fit.steps.map(q => [e.name, q.kind, q.index, q.start, q.end, q.width, q.u ?? '', q.level]), [], ['Profile', 'Edge', 'Direction', `Position (${e.x_unit})`, `± 1σ (${e.x_unit})`, `10–90 % width (${e.x_unit})`, 'Height'], ...e.fit.edges.map(q => [e.name, q.index, q.direction, q.position, q.u, q.width_1090, q.height])], name.replace(/\.tiff?$/i, '') + `-P${e.pn}-steps.csv`)}><Download size={13} />Export CSV</button></div>
                <table><thead><tr>{['Segment', `Start (${xlabel})`, `End (${xlabel})`, `Width (${xlabel})`, `± 1σ (${e.x_unit})`].map(x => <th key={x}>{x}</th>)}</tr></thead>
                  <tbody>{e.fit.steps.map((sq, i) => <tr key={i} className={sq.kind === 'gap' ? 'gaprow' : ''}><td>{sq.kind === 'line' ? 'Line' : 'Gap'} {sq.index}</td><td>{q(sq.start, e.x_unit)}</td><td>{q(sq.end, e.x_unit)}</td><td><b>{q(sq.width, e.x_unit)}</b></td><td>{sq.u == null ? '–' : e.x_unit === 'nm' ? sq.u.toFixed(sq.u < 10 ? 2 : 1) : num(sq.u)}</td></tr>)}</tbody></table>
                {e.fit.notes?.map(n => <p key={n} className="empty">{n}</p>)}</div>)}
              {profs[0] && <p className="empty">{profs.at(-1).method}</p>}
            </div>}

            {tab === 'particles' && (parts ? <div className="partpanel">
              <div className="ptools"><span className="muted">{parts.particles.filter(f => !f.edge).length} particles measured{parts.particles.some(f => f.edge) ? ` · ${parts.particles.filter(f => f.edge).length} touching the frame left out` : ''}</span><div className="flex" />
                <button className="link" onClick={() => csv([['ID', `Area (${parts.area_unit})`, `ECD (${parts.size_unit})`, `Perimeter (${parts.size_unit})`, `Feret max (${parts.size_unit})`, `Feret min (${parts.size_unit})`, 'Aspect ratio', 'Circularity', 'Solidity', 'Centroid x (px)', 'Centroid y (px)', 'Touches frame'], ...parts.particles.map(f => [f.id, f.area, f.ecd, f.perimeter, f.feret_max, f.feret_min, f.aspect_ratio, f.circularity, f.solidity, f.x, f.y, f.edge ? 'yes' : 'no'])], name.replace(/\.tiff?$/i, '') + '-particles.csv')}><Download size={13} />Export CSV</button></div>
              <div className="statgrid">{parts.stats.map(st => <div key={st.name}><span>{st.name}</span><b>{st.unit === 'nm' ? fmt(st.value, 'nm') : num(st.value) + ' ' + st.unit}</b></div>)}</div>
              {parts.histogram?.counts?.length > 0 && <SizeHist data={parts.histogram} k={parts.size_unit === 'nm' && unit === 'µm' ? 1000 : 1} xunit={parts.size_unit === 'nm' ? unit : 'px'} color={ser[0]} />}
              <table><thead><tr>{['ID', `ECD (${lu(parts.size_unit)})`, `Area (${parts.area_unit === 'nm²' ? (unit === 'µm' ? 'µm²' : 'nm²') : 'px²'})`, `Feret max (${lu(parts.size_unit)})`, `Feret min (${lu(parts.size_unit)})`, 'Aspect', 'Circularity', 'Solidity'].map(x => <th key={x}>{x}</th>)}</tr></thead>
                <tbody>{parts.particles.filter(f => !f.edge).slice(0, 400).map(f => <tr key={f.id} className={psel === f.id ? 'rowon' : ''} onClick={() => Psel(psel === f.id ? null : f.id)}><td>{f.id}</td><td>{q(f.ecd, parts.size_unit)}</td><td>{parts.area_unit === 'nm²' ? num(unit === 'µm' ? f.area / 1e6 : f.area) : num(f.area)}</td><td>{q(f.feret_max, parts.size_unit)}</td><td>{q(f.feret_min, parts.size_unit)}</td><td>{num(f.aspect_ratio)}</td><td>{num(f.circularity)}</td><td>{num(f.solidity)}</td></tr>)}</tbody></table>
              {parts.particles.filter(f => !f.edge).length > 400 && <p className="empty">Showing the first 400 particles; Export CSV has all of them.</p>}
              <p className="empty">Click a row to outline the particle on the image. {parts.method}</p>
            </div> : <p className="empty">No particle analysis for this image yet. <button className="link" onClick={() => { pick('particles'); analyse('particles', pp); }}>Analyse particles</button></p>)}

            {tab === 'batch' && <div className="batch">
              <div className="bcols"><div><b>1 · {recipe ? 'Steps from ' + recipe.file : 'Steps recorded on ' + (name || 'this image')}</b>{recorded.length ? recorded.map(e => <label key={e.id} className="chk"><input type="checkbox" checked={(bstep || recorded.map(x => x.id)).includes(e.id)} onChange={ev => { const cur = bstep || recorded.map(x => x.id); Bstep(ev.target.checked ? [...cur, e.id] : cur.filter(i => i !== e.id)); }} />{stepLabel(e)}</label>) : <p className="empty">No steps yet. Run tools on this image (e.g. Particles, FFT, a line profile); each run is recorded here and can be replayed on other images with the same settings and points.</p>}
                {psteps.length > 0 && <label className="chk"><input type="checkbox" checked={bproc} onChange={e => Bproc(e.target.checked)} />First process each image and save it as new: {psteps.map(s => STEPS[s.do]?.[0] || 'Trained classes').join(', ')}</label>}
                <div className="recipe"><button className="link" disabled={!recorded.length} onClick={saveRecipe}><Save size={13} />Save recipe</button><label className="link filelink">Load recipe<input type="file" className="sr" accept=".json" aria-label="Load recipe" onChange={e => { if (e.target.files[0]) loadRecipe(e.target.files[0]); e.target.value = ''; }} /></label>{recipe && <button className="link" onClick={() => { Recipe(null); Bstep(null); }}>Use recorded steps</button>}</div></div>
              <div><b>2 · Images</b><div className="bimgs">{images.map(f => <label key={f.name} className="chk"><input type="checkbox" checked={(bsel || images.map(x => x.name)).includes(f.name)} onChange={ev => { const cur = bsel || images.map(x => x.name); Bsel(ev.target.checked ? [...cur, f.name] : cur.filter(n => n !== f.name)); }} />{f.name}{img && (f.width !== img.width || f.height !== img.height) ? ' (other size)' : ''}</label>)}</div>
                <label className="chk"><input type="checkbox" checked={blay} onChange={e => Blay(e.target.checked)} />Also add the results as layers on each image</label>
                <button className="outline" disabled={busy || !recorded.length} onClick={runBatch}>Run on {(bsel || images).length} image{(bsel || images).length === 1 ? '' : 's'}</button></div></div>
              {bres && <><div className="bar"><b>Results</b><em>{bres.rows.length} rows</em><div className="flex" /><button onClick={exportBatch}><Download size={14} />Export CSV</button></div>
                <div className="scrollbox tall"><table><thead><tr><th>Image</th>{bres.steps.map((st, i) => <th key={i} title={st}>{i + 1}. {st.split(' · ')[0]}</th>)}</tr></thead><tbody>{[...new Set(bres.rows.map(q => q.image))].map(n => <tr key={n}><td>{n}</td>{bres.steps.map((_, i) => { const q = bres.rows.find(x => x.image === n && x.step === i); return <td key={i} className={q?.error ? 'err' : ''} title={q?.error || q?.name}>{q?.error ? '✕ ' + q.error.slice(0, 60) : q ? (q.unit === 'nm' ? fmt(q.value, 'nm') : sig(q.value) + ' ' + q.unit) + (q.u ? ' ± ' + (q.unit === 'nm' ? fmt(q.u, 'nm') : sig(q.u)) : '') : '–'}</td>; })}</tr>)}</tbody></table></div></>}
            </div>}
            {tab === 'compare' && (comp ? comp.map((g, gi) => <div key={gi}>
              <p className="empty"><b>{g.magnification} · {g.pixel ? g.pixel + ' nm/px' : 'uncalibrated'} · {g.images.length} image{g.images.length > 1 ? 's' : ''}</b> · reference {g.reference.replace('Group_2_', '')}<button className="link" onClick={() => csv([['Track', 'Image', 'Type', 'Reference length (nm)', 'Length (nm)', 'Difference (nm)', 'Reference width (nm)', 'Width (nm)', 'Difference (nm)', 'Uncertainty of difference (nm)', 'Roughness difference (nm)', 'Exceeds 2u'], ...g.rows.map(r => [r.track, r.image, r.kind, r.ref_length, r.length, r.d_length, r.ref_width, r.width, r.d_width, r.u, r.d_ler, r.significant]), [], ['Pitch tracks', 'Image', '', 'Reference pitch (nm)', 'Pitch (nm)', 'Difference (nm)', '', '', '', 'Uncertainty (nm)'], ...g.pitch.map(p => [p.a + '-' + p.b, p.image, '', p.ref, p.value, p.delta, '', '', '', p.u])], 'Group 2 image comparison.csv')}><Download size={13} />CSV</button></p>
              {g.images.length < 2 ? <p className="empty">Only one image at this magnification; nothing to compare.</p> : <>
                <table><thead><tr>{['Image', 'Features', 'Matched', `Shift x, y (${unit})`, 'Rotation (°)', `Mean line width (${unit})`, `Mean roughness 3σ (${unit})`, `Mean pitch (${unit})`, 'Site'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{g.images.map(i => <tr key={i.name} onClick={() => choose(i.name)}><td>{i.name.replace('Group_2_', '')}</td><td>{i.features}</td><td>{i.role === 'reference' ? 'reference' : i.matched}</td><td>{i.shift ? q(i.shift[0]) + ', ' + q(i.shift[1]) : '–'}</td><td>{i.rotation ?? '–'}</td><td>{q(i.mean_width)}</td><td>{q(i.mean_ler)}</td><td>{q(i.mean_pitch)}</td><td>{i.relation || i.note || '–'}</td></tr>)}</tbody></table>
                <table><thead><tr>{['Difference from reference', 'Image', 'n', `Mean (${unit})`, `Std. dev. (${unit})`, `Std. error (${unit})`, `Largest (${unit})`].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{g.stats.map((s, i) => <tr key={i}><td>{s.metric}</td><td>{s.image.replace('Group_2_', '')}</td><td>{s.n}</td><td>{q(s.mean)}</td><td>{q(s.sd)}</td><td>{q(s.sem)}</td><td>{q(s.max_abs)}</td></tr>)}</tbody></table>
                <table><thead><tr>{['Track', 'Image', 'Type', `Length ref → image (${unit})`, `Δ length (${unit})`, `Width ref → image (${unit})`, `Δ width (${unit})`, `± (${unit})`, `Δ roughness (${unit})`].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{g.rows.map((r, i) => <tr key={i} className={r.significant ? 'sig' : ''}><td>T{r.track}</td><td>{r.image.replace('Group_2_', '')}</td><td>{r.kind}</td><td>{q(r.ref_length)} → {q(r.length)}</td><td>{q(r.d_length)}</td><td>{q(r.ref_width)} → {q(r.width)}</td><td>{q(r.d_width)}</td><td>{q(r.u)}</td><td>{q(r.d_ler)}</td></tr>)}{g.pitch.map((p, i) => <tr key={'p' + i}><td>T{p.a}–T{p.b}</td><td>{p.image.replace('Group_2_', '')}</td><td>pitch</td><td>{q(p.ref)} → {q(p.value)}</td><td>{q(p.delta)}</td><td>–</td><td>–</td><td>{q(p.u)}</td><td>–</td></tr>)}</tbody></table>
                {g.spread.length > 0 && <table><thead><tr>{['Track', 'Images', `Mean width (${unit})`, `Std. dev. (${unit})`, `Mean length (${unit})`, `Std. dev. (${unit})`].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{g.spread.map(s => <tr key={s.track}><td>T{s.track}</td><td>{s.images}</td><td>{q(s.mean_width)}</td><td>{q(s.sd_width)}</td><td>{q(s.mean_length)}</td><td>{q(s.sd_length)}</td></tr>)}</tbody></table>}
                <p className="empty">{g.location_source} Highlighted rows differ by more than twice the combined uncertainty. Track labels are drawn on the image while this tab is open.</p></>}
            </div>) : <p className="empty">Comparing images…</p>)}

            {tab === 'design' && (dsn ? <>
              {dsn.ambiguous && <p className="empty warn"><TriangleAlert size={14} />Another site in the drawing matches almost as well (the dose sections share the same geometry, so a close-up cannot tell them apart). To assign the right section, tick only its layer in the Design panel and align again.</p>}
              {dsn.bridges?.length > 0 && <><p className="empty mrgtitle"><b>Merged areas</b> · printed material found inside a designed gap. The original design outline stays on the image; merged areas are drawn in magenta.</p>
                <table className="mrgtable"><thead><tr>{['Shapes', `Designed gap (${unit})`, `Bridged along (${unit})`, 'Merged area (µm²)', 'Gap filled', 'Location x, y (px)'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{dsn.bridges.map((b, i) => <tr key={i} className="mrg" onClick={() => Hl(b.polygon)}><td>{b.a} + {b.b}</td><td>{q(b.gap)}{b.gap_px < 3 ? ' (below 3 px: resolution-limited)' : ''}</td><td>{q(b.span)}</td><td>{area(b.area)}</td><td>{pct(b.fraction)}</td><td>{num(b.cx)}, {num(b.cy)}</td></tr>)}</tbody></table></>}
              <table><thead><tr>{['Summary', 'Value', '±'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{dsn.stats.map(s => <tr key={s.name}><td>{s.name}</td><td>{s.unit === 'nm' ? fmt(s.value, 'nm') : s.value + ' ' + s.unit}{s.n ? ` (n = ${s.n})` : ''}</td><td>{s.u == null ? '–' : fmt(s.u, 'nm')}</td></tr>)}</tbody></table>
              <table><thead><tr>{['Shape', 'Type', 'Layer', 'Status', `Length design → SEM (${unit})`, `Δ length (${unit})`, `Width design → SEM (${unit})`, `Δ width (${unit})`, `± (${unit})`, 'Area design → SEM (µm²)', `Edge error (${unit})`].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{dsn.rows.map(r => <tr key={r.id} className={r.status === 'merged' ? 'mrg' : r.significant ? 'sig' : ''} onClick={() => Hl(r.box)}><td>{r.id}</td><td>{r.shape}</td><td>{r.layer}</td><td>{status(r)}</td><td>{q(r.design_length)} → {q(r.length)}</td><td>{q(r.d_length)}</td><td>{q(r.design_width)} → {q(r.width)}</td><td>{q(r.d_width)}</td><td>{q(r.u)}</td><td>{area(r.design_area)} → {area(r.area ?? r.group_area, r.u_area)}</td><td>{q(r.epe)}</td></tr>)}{dsn.pitch.map((p, i) => <tr key={'p' + i}><td>{p.a}–{p.b}</td><td>pitch</td><td>{p.layer}</td><td>–</td><td>{q(p.design)} → {q(p.measured)}</td><td>{q(p.delta)}</td><td>–</td><td>–</td><td>{q(p.u)}</td><td>–</td><td>–</td></tr>)}</tbody></table>
              <p className="empty">Magenta rows are merged shapes (their SEM values are those of the merged outline). Highlighted rows differ from the design by more than twice the uncertainty. Click a row to locate the shape. {dsn.method}</p></> : <p className="empty">No design comparison for this image yet. {cad ? <button className="link" onClick={() => { Insp('design'); if (!chosen.length) K(cad.default_layers); align(true); }}>Auto align {cad.name}</button> : 'Import a DXF drawing first.'}</p>)}

            {tab === 'anomalies' && (anom ? <>
              {anom.notes.map((n, i) => <p key={i} className={'empty' + (/ambiguous|No design/.test(n) ? ' warn' : '')}>{n}</p>)}
              {anom.flags.length ? <table><thead><tr>{['#', 'Irregularity', 'Location x, y (µm)', 'Size', 'Confidence', 'Most probable cause'].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{anom.flags.map(f => <React.Fragment key={f.id}>
                <tr className={open === f.id ? 'rowon' : ''} onClick={() => { Open(open === f.id ? null : f.id); Hl(f.box); }}><td>{f.id}</td><td>{f.title}</td><td>{num(f.x_nm / 1000)}, {num(f.y_nm / 1000)}</td><td>{f.size_label}</td><td><span className="conf"><i style={{ width: f.confidence * 100 + '%' }} /></span>{f.confidence.toFixed(2)}</td><td>{f.causes[0]?.cause} ({pct(f.causes[0]?.likelihood || 0)})</td></tr>
                {open === f.id && <tr className="detail"><td colSpan="6"><p><b>{f.type}</b> · {f.evidence}{f.design_xy ? ` Design coordinates ${num(f.design_xy[0])}, ${num(f.design_xy[1])} drawing units.` : ''}</p>
                  <ol>{f.causes.map((c, i) => <li key={i}><b>{c.cause}</b> <span className={'basis ' + (c.basis === 'guess' ? 'guess' : '')}>{pct(c.likelihood)} · {c.basis === 'guess' ? 'guess, no direct evidence' : c.basis}</span>
                    <ul>{c.evidence.map((x, j) => <li key={j}>{x}</li>)}{c.refs.map(k => anom.refs[k] && <li key={k}>Reference: <a href={anom.refs[k].url} target="_blank" rel="noopener noreferrer">{anom.refs[k].label}</a></li>)}</ul></li>)}</ol></td></tr>}
              </React.Fragment>)}</tbody></table> : <p className="empty">No irregularities exceeded the screening thresholds. That does not rule out defects below the image resolution.</p>}
              <p className="empty">Click a row for the ranked causes and their evidence. {anom.method}</p></> : <p className="empty">No anomaly scan for this image yet. <button className="link" onClick={scan}>Scan for anomalies</button></p>)}
          </div></section></section>

      <aside className="right"><div className="bar"><PanelRight /><h3>Inspector</h3></div>
        <nav>{[['tools', 'Tools'], ['view', 'Display'], ['design', 'Design'], ['meta', 'Metadata']].map(([k, l]) => <button key={k} className={insp === k ? 'tabon' : ''} onClick={() => { Insp(k); if (k === 'design' && cad && !chosen.length) { D(cad.name); K(cad.default_layers); } }}>{l}</button>)}</nav>
        {insp === 'view' && (img ? <>
          <label>DISPLAY</label><small>Changes how the image looks on screen only. Measurements and exports always use the original pixel values.</small>
          {hist?.norm && <svg className="hist" viewBox="0 0 256 60" aria-label="Intensity histogram of the display image"><path d={'M0,60 ' + hist.norm.map((h, i) => `L${i},${60 - h * 58}`).join(' ') + ' L255,60 Z'} /><line x1={vw.lo * 255} x2={vw.lo * 255} y1="0" y2="60" /><line x1={vw.hi * 255} x2={vw.hi * 255} y1="0" y2="60" /></svg>}
          <label>Black point {Math.round(vw.lo * 255)}<input type="range" min="0" max="1" step=".005" value={vw.lo} onChange={e => setView({ lo: Math.min(+e.target.value, vw.hi - .01) })} /></label>
          <label>White point {Math.round(vw.hi * 255)}<input type="range" min="0" max="1" step=".005" value={vw.hi} onChange={e => setView({ hi: Math.max(+e.target.value, vw.lo + .01) })} /></label>
          <label>Gamma {vw.gamma.toFixed(2)}<input type="range" min=".2" max="3" step=".05" value={vw.gamma} onChange={e => setView({ gamma: +e.target.value })} /></label>
          <label>Colour map<select value={vw.cmap} onChange={e => setView({ cmap: e.target.value })}>{Object.keys(CMAPS).map(k => <option key={k} value={k}>{k[0].toUpperCase() + k.slice(1)}</option>)}</select></label>
          <div className="pair"><button className="outline" disabled={!hist} onClick={autoLevels}><Contrast size={14} />Auto levels</button><button className="outline" disabled={!viewDirty} onClick={() => Views(v => ({ ...v, [name]: VIEW0 }))}>Reset</button></div>
        </> : <p className="empty">Select an image.</p>)}
        {insp === 'meta' && (img ? <>
          <label>ACQUISITION METADATA</label>
          {(current.find(e=>e.kind==='quality')||qualityCards[img.sha256]) && (r=><details><summary>{r.verdict}</summary><Checks e={r}/></details>)(current.find(e=>e.kind==='quality')||qualityCards[img.sha256])}
          <details key={name} className="wrecords"><summary>Length uncertainty defaults</summary>
            <p>Applies to new measurements across images this session. Enter independent 1σ terms only. A checked calibration overrides the default.</p>
            {Object.entries({cal_pct:'Pixel size (%)',edge:'Edge choice (nm)',quality:'Image quality (nm)',other:'Other (nm)'}).map(([k,label])=><label key={k}>{label}<input type="number" step="any" min="0" max={k==='cal_pct'?50:1e9} value={uncertainty[k]??''} onChange={e=>{const u={...uncertainty};if(e.target.value==='')delete u[k];else u[k]=e.target.value;SetUncertainty(u)}}/></label>)}
            <button className="link" onClick={()=>SetUncertainty({})}>Clear defaults</button>
          </details>
          <div className="kv">
            <p>Pixel size (nm/px): {img.pixel ? sig(img.pixel) : 'Unknown'}</p>
            {[['Vendor', img.vendor], ['Calibration', img.source], ['Detector', img.detector], ['Voltage', img.voltage], ['Magnification', img.magnification], ['Working distance', img.working_distance], ['Date', img.date],
              ['Stage x, y (mm)', img.stage ? img.stage.map(v => +v.toFixed(4)).join(', ') : 'Not recorded'], ['Image', `${img.width} × ${img.height} px · ${img.dtype}`], ['Field of view', img.pixel ? `${fmt(img.width * img.pixel, 'nm')} × ${fmt(img.height * img.pixel, 'nm')}` : '–'],
              ['Metadata file', img.sidecar || '–'], ['SHA-256', img.sha256?.slice(0, 16) + '…']].map(([k, v]) => <p key={k}><span>{k}</span>{v ?? 'Not recorded'}</p>)}
          </div>
          {img.note && <p className="warn"><TriangleAlert size={14} />{img.note}</p>}
          <hr /><label>CALIBRATION</label>
          <small>{img.source?.startsWith('Manual') ? 'A manual pixel size overrides the file metadata' + (img.vendor_pixel ? ` (${img.vendor_pixel} nm/px)` : '') + '.' : 'Set the pixel size yourself when the file has no calibration, or override it. The original file is not changed.'}</small>
          <label>Pixel size (nm/px)<input type="number" min="0" step="any" value={calv} placeholder={img.pixel ? sig(img.pixel) : ''} onChange={e => CalV(e.target.value)} /></label>
          <div className="pair"><button className="outline" disabled={busy || !(+calv > 0)} onClick={() => calibrate(+calv, 'set by user')}>Apply</button>{img.source?.startsWith('Manual') && <button className="outline" disabled={busy} onClick={() => calibrate(null)}>Use file metadata</button>}</div>
          {lastLine ? <><small>Last distance line: {num(lastLine.length_px)} px. Enter its real length to calibrate.</small><label>Known length (nm)<input type="number" min="0" step="any" value={known} onChange={e => Known(e.target.value)} /></label>
            <button className="outline" disabled={busy || !(+known > 0)} onClick={() => calibrate(+known / lastLine.length_px, `${num(+known)} nm over ${num(lastLine.length_px)} px`)}>Calibrate from this line</button></>
            : <small>Tip: draw a Distance line along the scale bar, then enter its length here to calibrate.</small>}
          <hr /><label>ALL METADATA ({Object.keys(img.raw || {}).length})</label>
          <input type="search" placeholder="Filter keys or values" aria-label="Filter metadata" value={metaq} onChange={e => MetaQ(e.target.value)} />
          <div className="rawmeta">{Object.entries(img.raw || {}).filter(([k, v]) => !metaq || (k + ' ' + v).toLowerCase().includes(metaq.toLowerCase())).slice(0, 400).map(([k, v]) => <div key={k}><span>{k}</span>{v}</div>)}</div>
        </> : <p className="empty">Select an image to see its metadata.</p>)}

        {insp === 'tools' && <>{tool==='workbench'?<button className="outline" onClick={()=>pick('features')}>All measurement tools</button>:<><label>ANALYSIS TOOLS</label>{GROUPS.map(([g, ks]) => <div key={g} className="toolgroup" role="group" aria-label={g}><span>{g}</span><div className="grid">{ks.map(k => spec.find(x => x[0] === k)).map(([s, n, Ic, key]) => <button key={s} title={`${n} (${key})`} className={s === tool ? 'active' : ''} onClick={() => pick(s)}><Ic />{n}</button>)}</div></div>)}<hr /><label>TOOL SETTINGS</label><h3>{t[1]}{tool === 'distance' ? ' measurement' : ''}</h3><p>{help[tool]}</p></>}
          {img && tool === 'workbench' && <Workbench section={scope} train={train} entries={current} key={name+scope} img={img} files={files} busy={busy} analyse={analyse} stitch={params=>run(async()=>saved(await req('mosaic',post({image:name,...params}))))} />}
          {img && tool === 'classify' && <TrainPanel tr={train} Tr={Train} img={img} entry={current.find(e => e.kind === 'classify')} busy={busy} analyse={analyse} saveMask={saveMask} />}
          {img && tool === 'quality' && <QualityPanel entry={current.find(e => e.kind === 'quality')} busy={busy} analyse={analyse} open={() => { G(current.find(e => e.kind === 'quality')); M('Analysis result'); }} />}
          {img && tool === 'calcheck' && <CalPanel q={calq} Q={Calq} img={img} images={images} entry={current.find(e => e.kind === 'calcheck')} busy={busy} analyse={analyse} apply={applyCal} />}
          {img && tool === 'grainsize' && <GrainPanel q={gq} Q={Gq} busy={busy} analyse={analyse} />}
          {img && tool === 'fibres' && <FibrePanel q={fbq} Q={Fbq} busy={busy} analyse={analyse} />}
          {tool === 'filters' && <p className="hint">Filters are display layers. To measure a filtered image, use Process above the image.</p>}
          {tool === 'filters' && <>
            <label>Filter<select value={fl.method} onChange={e => Fl({ ...fl, method: e.target.value })}><option value="gaussian">Gaussian smoothing</option><option value="median">Median (spike / salt noise)</option><option value="unsharp">Unsharp mask (sharpen)</option><option value="clahe">CLAHE (local contrast)</option><option value="background">Background subtraction</option><option value="bandpass">FFT band-pass</option><option value="notch">Periodic-noise removal (FFT notch)</option></select></label>
            {['gaussian', 'unsharp'].includes(fl.method) && <label>Sigma (px)<input type="number" min=".1" max="50" step=".1" value={fl.sigma} onChange={e => Fl({ ...fl, sigma: e.target.value })} /></label>}
            {fl.method === 'median' && <label>Size (odd, px)<input type="number" min="3" max="31" step="2" value={fl.size} onChange={e => Fl({ ...fl, size: e.target.value })} /></label>}
            {fl.method === 'unsharp' && <label>Amount<input type="number" min="0" max="10" step=".1" value={fl.amount} onChange={e => Fl({ ...fl, amount: e.target.value })} /></label>}
            {fl.method === 'clahe' && <><label>Clip limit<input type="number" min=".001" max="1" step=".005" value={fl.clip} onChange={e => Fl({ ...fl, clip: e.target.value })} /></label><label>Tile (px)<input type="number" min="8" max="1024" step="8" value={fl.tile} onChange={e => Fl({ ...fl, tile: e.target.value })} /></label></>}
            {fl.method === 'background' && <><label>Background<select value={fl.mode} onChange={e => Fl({ ...fl, mode: e.target.value })}><option value="rolling_ball">Rolling ball</option><option value="plane">Fitted plane</option></select></label>{fl.mode === 'rolling_ball' && <><label>Ball radius (px)<input type="number" min="2" max="1000" step="1" value={fl.radius} onChange={e => Fl({ ...fl, radius: e.target.value })} /></label><label className="chk"><input type="checkbox" checked={fl.light_background} onChange={e => Fl({ ...fl, light_background: e.target.checked })} />Light background (dark features)</label></>}</>}
            {fl.method === 'bandpass' && <><label>Remove structures smaller than (px)<input type="number" min=".5" max="10000" step=".5" value={fl.small_px} onChange={e => Fl({ ...fl, small_px: e.target.value })} /></label><label>Remove structures larger than (px)<input type="number" min="1" max="100000" step="1" value={fl.large_px} onChange={e => Fl({ ...fl, large_px: e.target.value })} /></label></>}
            {fl.method === 'notch' && <label>Interference peaks to remove<input type="number" min="1" max="20" step="1" value={fl.n} onChange={e => Fl({ ...fl, n: e.target.value })} /></label>}
            <p className="hint">Adds a display layer; the original image and all measurements are unchanged. Hide or delete it under Layers.</p></>}
          {tool === 'eds' && (() => { const cands = files.filter(f => f.kind === 'map' || (f.kind === 'image' && f.name !== name)); const cfg = (f, i) => ({ on: false, element: f.element || '', color: ['#ff4040', '#40d040', '#4080ff', '#ffd000', '#ff40ff', '#00e0e0', '#ff9020', '#b080ff'][i % 8], threshold: .5, opacity: .8, ...(ed[f.name] || {}) }); const set = (n, k, v) => Ed(m => ({ ...m, [n]: { ...(m[n] || {}), [k]: v } }));
            const chosen = cands.map((f, i) => [f, cfg(f, i)]).filter(([, c]) => c.on), roiE = current.filter(e => e.kind === 'roi').at(-1), partE = current.find(e => e.kind === 'particles');
            return <>{cands.some(f => f.kind === 'map') ? null : <p className="hint">Import element maps (Import files: TIFF, PNG or JPEG named like "Si Ka1.png"). Other SEM images of the workspace can also be used as maps.</p>}
            <div className="maps">{cands.map((f, i) => { const c = cfg(f, i); return <div key={f.name} className={'maprow' + (c.on ? ' on' : '')}>
              <label className="chk"><input type="checkbox" checked={c.on} onChange={e => set(f.name, 'on', e.target.checked)} /><span title={f.name}>{f.name}</span></label>
              {c.on && <div className="mapset"><input aria-label={'Element for ' + f.name} placeholder="Element" value={c.element} onChange={e => set(f.name, 'element', e.target.value)} /><input type="color" aria-label={'Colour for ' + f.name} value={c.color} onChange={e => set(f.name, 'color', e.target.value)} />
                <label>Threshold {Math.round(c.threshold * 100)} %<input type="range" min="0" max="1" step=".01" value={c.threshold} onChange={e => set(f.name, 'threshold', +e.target.value)} /></label><label>Opacity {Math.round(c.opacity * 100)} %<input type="range" min="0" max="1" step=".05" value={c.opacity} onChange={e => set(f.name, 'opacity', +e.target.value)} /></label></div>}</div>; })}</div>
            {roiE && <label className="chk"><input type="checkbox" checked={edRoi} onChange={e => EdRoi(e.target.checked)} />Fractions inside the last area (ROI)</label>}
            {partE && <label className="chk"><input type="checkbox" checked={edPart} onChange={e => EdPart(e.target.checked)} />Dominant element per particle ({partE.particles.length})</label>}
            <p className="hint">Maps are assumed to cover the same field as this image and are stretched to it. Intensities are relative, not concentrations.</p>
            <button className="outline" disabled={busy || !img || !chosen.length} onClick={() => analyse('eds', { maps: chosen.map(([f, c]) => ({ name: f.name, element: c.element || f.name, color: c.color, threshold: c.threshold, opacity: c.opacity })), roi: edRoi && roiE ? roiE.points : undefined, particles: edPart && partE ? partE.particles.filter(q => !q.edge).map(q => ({ id: q.id, contour: q.contour })) : undefined })}><Atom size={14} />Overlay {chosen.length || ''} map{chosen.length === 1 ? '' : 's'}</button></>; })()}
          {tool === 'drift' && (() => { const cur = files.find(f => f.name === name), refs = files.filter(f => f.kind === 'image' && f.name !== name && f.width === cur?.width && f.height === cur?.height); const ref = refs.some(f => f.name === dr.reference) ? dr.reference : refs[0]?.name || ''; return <>
            {refs.length ? <><label>Reference image<select value={ref} onChange={e => Dr({ ...dr, reference: e.target.value })}>{refs.map(f => <option key={f.name} value={f.name}>{f.name}{f.pixel && cur?.pixel && Math.abs(f.pixel - cur.pixel) / cur.pixel > .01 ? ' (other magnification)' : ''}</option>)}</select></label>
            <label>Layer<select value={dr.mode} onChange={e => Dr({ ...dr, mode: e.target.value })}><option value="difference">Difference to aligned reference (red brighter, blue darker)</option><option value="aligned">Aligned reference (blend with the opacity slider)</option></select></label>
            <p className="hint">Measures how far this image has moved relative to the reference (stage or beam drift, before/after pairs) and lines them up. Same magnification only.</p>
            <button className="outline" disabled={busy || !img} onClick={() => analyse('drift', { reference: ref, mode: dr.mode })}><GitCompareArrows size={14} />Register to reference</button></>
            : <p className="empty">Import another image of the same size and magnification to register against.</p>}</>; })()}
          {tool === 'counter' && (() => { const ce = current.find(e => e.kind === 'counter'); return <>
            <label>Mark as</label>
            <div className="cats">{cn.names.map((nm, i) => <div key={i} className={'cat' + (cn.cat === i ? ' on' : '')}><button aria-label={`Count as ${nm}`} aria-pressed={cn.cat === i} onClick={() => Cn({ ...cn, cat: i })}><i style={{ background: SERIES[light ? 'light' : 'dark'][i] }} />{i + 1}</button><input aria-label={`Name of type ${i + 1}`} value={nm} onChange={e => Cn({ ...cn, names: cn.names.map((x, k) => k === i ? e.target.value : x) })} /><em>{ce?.counts.find(c => c.category === i)?.count || 0}</em></div>)}</div>
            <p className="hint">Click objects to count them; click a mark again to remove it. Keys 1–4 switch the type.</p>
            {ce && <p>Total {ce.value} · density {sig(ce.density)} {ce.density_unit}{ce.nn_mean != null ? ` · mean nearest neighbour ${fmt(ce.nn_mean, ce.nn_unit)}` : ''}</p>}
            {ce && <button className="outline" onClick={() => { change(entries.filter(e => e !== ce)); J('Counter cleared'); }}><Trash2 size={14} />Clear marks</button>}</>; })()}
          {tool === 'roughness' && <>
            <label>Line is<select value={rg.polarity} onChange={e => Rg({ ...rg, polarity: e.target.value })}><option value="bright">Brighter than the background</option><option value="dark">Darker than the background</option></select></label>
            <div className="pair"><label>Search ± (px)<input type="number" min="4" max="1000" value={rg.span_px} onChange={e => Rg({ ...rg, span_px: e.target.value })} /></label><label>Average (px)<input type="number" min="1" max="50" value={rg.avg_px} onChange={e => Rg({ ...rg, avg_px: e.target.value })} /></label></div>
            <p className="hint">Click two points along the middle of one line, staying away from its ends. "Search ±" must reach past both edges but not into the next line.</p></>}
          {tool === 'texture' && <>
            <label>Analysis<select value={tx.mode} onChange={e => Tx({ ...tx, mode: e.target.value })}><option value="psd">Radial power spectrum (PSD)</option><option value="acf">Autocorrelation (correlation length, lattice)</option><option value="orientation">Orientation (structure tensor)</option></select></label>
            {tx.mode === 'orientation' && <label>Window σ (px)<input type="number" min=".5" max="50" step=".5" value={tx.sigma} onChange={e => Tx({ ...tx, sigma: e.target.value })} /></label>}
            <p className="hint">{{ psd: 'Spatial frequency content of the whole image: dominant spacing and roughness spectrum.', acf: 'How far intensity stays correlated, and the repeat vector of gratings and lattices.', orientation: 'Dominant direction of lines or fibres and how aligned they are; adds a colour-coded direction layer.' }[tx.mode]}</p>
            <button className="outline" disabled={busy || !img} onClick={() => analyse(tx.mode, tx.mode === 'orientation' ? { sigma: +tx.sigma } : {})}><Compass size={14} />Run {tx.mode === 'psd' ? 'PSD' : tx.mode === 'acf' ? 'ACF' : 'orientation'}</button></>}
          {tool === 'threshold' && (() => { const tr = current.find(e => e.kind === 'threshold'); const set = (k, v) => Tq({ ...tq, [k]: v }); return <>
            <label>Method<select value={tq.method} onChange={e => set('method', e.target.value)}><option value="otsu">Otsu</option><option value="li">Li (minimum cross-entropy)</option><option value="triangle">Triangle</option><option value="yen">Yen</option><option value="mean">Mean</option><option value="manual">Manual</option></select></label>
            {tq.method === 'manual' && <label>Level (0–255) {tq.value}<input type="range" min="0" max="255" value={tq.value} onChange={e => set('value', +e.target.value)} /></label>}
            <label>Foreground is<select value={tq.polarity} onChange={e => set('polarity', e.target.value)}><option value="bright">Brighter than the threshold</option><option value="dark">Darker than the threshold</option></select></label>
            <div className="pair"><label>Open (px)<input type="number" min="0" max="50" value={tq.open_px} onChange={e => set('open_px', +e.target.value)} /></label><label>Close (px)<input type="number" min="0" max="50" value={tq.close_px} onChange={e => set('close_px', +e.target.value)} /></label></div>
            <label>Min. region (px²)<input type="number" min="0" value={tq.min_area_px} onChange={e => set('min_area_px', +e.target.value)} /></label>
            <label className="chk"><input type="checkbox" checked={tq.fill_holes} onChange={e => set('fill_holes', e.target.checked)} />Fill holes</label>
            {tr ? <><GreyHist r={tr} onPick={v => Tq({ ...tq, method: 'manual', value: v })} />
              <p className="hint">Click the histogram to set a manual level. Mask: {tr.area_fraction.toFixed(2)} % of the image ({fmtA(tr.area, tr.area_unit === 'nm²' ? 'nm²' : 'px²')}), {tr.regions} regions.</p>
              <table className="mini stats"><tbody><tr><td>Mean</td><td>{tr.stats.mean.toFixed(1)}</td><td>SD</td><td>{tr.stats.sd.toFixed(1)}</td></tr><tr><td>Median</td><td>{tr.stats.median}</td><td>Min / max</td><td>{tr.stats.min} / {tr.stats.max}</td></tr></tbody></table>
              <button className="outline" disabled={busy} onClick={() => { Pp({ ...pp, polarity: tr.polarity, threshold: Math.round(tr.value) }); T('particles'); }}><CircleDot size={14} />Use for particles</button></>
              : <button className="outline" disabled={busy || !img} onClick={() => analyse('threshold', tq)}><SplitSquareVertical size={14} />Show threshold</button>}</>; })()}
          {tool === 'particles' && <>
            <label>Particles are<select value={pp.polarity} onChange={e => Pp({ ...pp, polarity: e.target.value })}><option value="bright">Brighter than background</option><option value="dark">Darker than background</option></select></label>
            <label>Threshold<select value={pp.threshold === 'otsu' ? 'otsu' : 'manual'} onChange={e => Pp({ ...pp, threshold: e.target.value === 'otsu' ? 'otsu' : 128 })}><option value="otsu">Automatic (Otsu)</option><option value="manual">Manual level</option></select></label>
            {pp.threshold !== 'otsu' && <label>Level (0–255) {pp.threshold}<input type="range" min="1" max="254" value={pp.threshold} onChange={e => Pp({ ...pp, threshold: +e.target.value })} /></label>}
            <label>Min. area (px²)<input type="number" min="1" value={pp.min_area_px} onChange={e => Pp({ ...pp, min_area_px: +e.target.value })} /></label>
            <label>Smoothing σ (px)<input type="number" min="0" max="20" step=".5" value={pp.smooth} onChange={e => Pp({ ...pp, smooth: +e.target.value })} /></label>
            <label className="chk"><input type="checkbox" checked={pp.exclude_edge} onChange={e => Pp({ ...pp, exclude_edge: e.target.checked })} />Leave out particles touching the frame</label>
            <label className="chk"><input type="checkbox" checked={pp.split} onChange={e => Pp({ ...pp, split: e.target.checked })} />Split touching particles (watershed)</label>
            <button className="outline" disabled={busy || !img} onClick={() => analyse('particles', pp)}><CircleDot size={14} />{parts ? 'Analyse again' : 'Analyse particles'}</button></>}
          {tool === 'thickness' && <>
            <label>Averaging width (px)<input type="number" min="1" max="201" step="2" value={th.width} onChange={e => Th({ ...th, width: e.target.value })} /></label>
            <label>Stage tilt (°)<input type="number" min="0" max="89" step="any" value={th.tilt_deg} onChange={e => Th({ ...th, tilt_deg: e.target.value })} /></label>
            <label>Correction<select value={th.view} onChange={e => Th({ ...th, view: e.target.value })}><option value="cross_section">Cross-section face (÷ sin tilt)</option><option value="surface">Tilted top surface (÷ cos tilt)</option><option value="none">None</option></select></label>
            <small>{+th.tilt_deg > 0 ? `Vertical distances are multiplied by ${(th.view === 'cross_section' ? 1 / Math.sin(th.tilt_deg * Math.PI / 180) : th.view === 'surface' ? 1 / Math.cos(th.tilt_deg * Math.PI / 180) : 1).toFixed(3)}. The tilt axis is assumed horizontal in the image.` : 'No tilt correction. For a FIB cross-section viewed at 52° stage tilt, enter 52.'}</small>
            <label>Lines along the interface<input type="number" min="1" max="50" value={th.n_lines} onChange={e => Th({ ...th, n_lines: e.target.value, span_px: +e.target.value > 1 && !+th.span_px ? 100 : th.span_px })} /></label>
            {+th.n_lines > 1 && <label>Spread across (px)<input type="number" min="1" value={th.span_px} onChange={e => Th({ ...th, span_px: e.target.value })} /></label>}</>}
          {tool === 'roi' && pts.length > 0 && <small>{pts.length} point{pts.length > 1 ? 's' : ''}. {pts.length >= 3 ? 'Click the first point, or press Enter, to close.' : 'Keep clicking corners.'} Escape cancels.</small>}
          {tool === 'grains' && <label>Min. area (px²)<input type="number" min="1" value={minimum} onChange={e => Min(e.target.value)} /></label>}
          {tool === 'anomalies' && <>
            <label>PROCESS</label>
            <label>Base dose (µC/cm²)<input type="number" min="1" value={proc.base} onChange={e => Proc({ ...proc, base: e.target.value })} /></label>
            <label>Dose step per section (× base)<input type="number" min="0" max="1" step=".01" value={proc.step} onChange={e => Proc({ ...proc, step: e.target.value })} /></label>
            <label>Beam energy (kV)<input type="number" min="1" max="200" value={proc.kv} onChange={e => Proc({ ...proc, kv: e.target.value })} /></label>
            <small>{dsn ? 'The scan uses the current design alignment, so merged, missing and distorted shapes are checked too.' : cad ? 'No design is aligned for this image: only design-free checks will run. Align the DXF first for the full scan.' : 'Import a DXF drawing for design-based checks.'}</small>
            {!dsn && cad && <button className="outline" disabled={busy || !img} onClick={() => { if (!chosen.length) K(cad.default_layers); align(true); }}><Wand2 size={14} />Align design first</button>}
            <button className="outline" disabled={busy || !img} onClick={scan}><TriangleAlert size={14} />{anom ? 'Scan again' : 'Scan for anomalies'}</button></>}
          {tool === 'profile' && <>
            <label>Profile path<select value={pmode} onChange={e => { Pmode(e.target.value); A([]); }}><option value="line">Straight line (2 clicks)</option><option value="polyline">Polyline (click points, Enter to finish)</option><option value="radial">Radial average (centre, then radius)</option></select></label>
            {pmode !== 'line' && <small>{pmode === 'polyline' ? 'Distance is measured along the path. Finish with Enter or by clicking the last point again.' : 'Averages intensity over rings around the centre: rings, round holes, particles and spots.'}</small>}
            {pmode !== 'radial' && <>
            <label>Averaging width (px)<input type="number" min="1" max="201" step="2" value={pwid} onChange={e => Pwid(e.target.value)} /></label>
            <small>{+pwid > 1 ? `Averages ${pwid} parallel lines${cal ? ' (' + fmt(pwid * cal, 'nm') + ')' : ''} across the profile to cut noise.` : 'Single line: no averaging.'}</small></>}
            <label>Fit model<select aria-label="Fit model" value={pfit} onChange={e => Pfit(e.target.value)}>{FITS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
            <small>{{ none: 'New profiles are drawn without a fit.', gaussian: 'Peak or dip: centre and FWHM.', edge: 'One edge: 50 % position and 10–90 % width, a common resolution check.', line: 'A bar crossed by the line: width between the 50 % edges, plus edge sharpness.', linear: 'Slope and intercept, e.g. for charging or brightness drift.', steps: 'Several lines or steps: one erf edge per transition, then the width of every line and every gap between 50 % edges, with 1σ errors and the pitch.' }[pfit]}{prange ? ` Fits use the range ${q(prange[0], pxu)}–${q(prange[1], pxu)} ${xlabel}.` : ''}</small>
            {pfit === 'steps' && <label>Lines are<select aria-label="Line polarity" value={ppol} onChange={e => Ppol(e.target.value)}><option value="bright">brighter than the gaps</option><option value="dark">darker than the gaps</option></select></label>}
            {profs.length > 0 && <button className="outline" disabled={busy} onClick={fitAll}>{pfit === 'none' ? 'Remove fits from' : 'Apply fit to'} all {profs.length} profile{profs.length > 1 ? 's' : ''}</button>}
            {profs.length > 0 && <button className="outline" onClick={() => Tab('profiles')}><Activity size={14} />Show profiles</button>}</>}
          {tool === 'features' ? <>
            <label>Identify features<select aria-label="Identify features" value={mode} onChange={e => { Mode(e.target.value); Sel([]); Dsel([]); Tab('features'); }}><option value="auto">Auto detect</option><option value="design">From design (DXF)</option></select></label>
            {byDesign && <>
              {!dsn && <small>Click a feature: the drawing is aligned to the image first, then every design shape becomes clickable.</small>}
              {shapes.length === 1 && (r => <div className="card"><b>Shape {r.id} · {r.shape} · {status(r)}</b>
                <p>Length: {q(r.design_length)} → {r.length != null ? pm(r.length, r.u) : '–'} {unit}</p><p>Width: {q(r.design_width)} → {r.width != null ? pm(r.width, r.u) : '–'} {unit}</p>
                <p>Area: {area(r.design_area)} → {area(r.area, r.u_area)} µm²</p>
                {r.group_length != null && <p>Merged outline: {q(r.group_length)} × {q(r.group_width)} {unit}, {area(r.group_area)} µm²</p>}
                {r.corner_radius != null && <p>Corner radius: {q(r.corner_radius)} {unit}</p>}{r.epe != null && <p>Mean edge error: {q(r.epe)} {unit}</p>}
                {r.coverage != null && <p>Printed: {pct(r.coverage)} of the drawn area</p>}
                <small>design → measured. Click a second shape for the distance between them.</small>{r.length != null && <button className="outline" onClick={pinShape}>Add to results</button>}</div>)(shapes[0])}
              {spair && <div className="card"><b>Shapes {shapes[0].id} and {shapes[1].id}</b><p>Centre distance, design: {q(spair.design)} {unit}</p><p>Centre distance, measured: {spair.measured == null ? 'not available (merged or cut shape)' : pm(spair.measured, spair.u) + ' ' + unit}</p>{spair.measured != null && <><p>Difference: {q(spair.measured - spair.design)} {unit}</p><button className="outline" onClick={pinShape}>Add to results</button></>}</div>}
            </>}
            {!byDesign && <>            {picked.length === 1 && <div className="card"><b>Feature {picked[0].id} · {picked[0].truncated ? 'cut by image edge' : picked[0].kind}</b>
              <p>Length: {pm(picked[0].length, picked[0].u, fu)} {lu(fu)}</p><p>Width: {pm(picked[0].width, picked[0].u, fu)} {lu(fu)}</p>
              {picked[0].ler != null && <p>Edge roughness (3σ): {q(picked[0].ler, fu)} {lu(fu)}</p>}{picked[0].lwr != null && <p>Width roughness (3σ): {q(picked[0].lwr, fu)} {lu(fu)}</p>}
              {picked[0].pitch != null && <p>Pitch to feature {picked[0].pitch_to}: {pm(picked[0].pitch, picked[0].u_pitch, fu)} {lu(fu)}</p>}
              <p>Angle: {num(picked[0].angle)}°</p><small>Click a second feature for the distance between them.</small><button className="outline" onClick={pin}>Add to results</button></div>}
            {pair && <div className="card"><b>Features {picked[0].id} and {picked[1].id}</b><p>Centre distance: {q(pair.centre, fu)} {lu(fu)}</p><p>Edge-to-edge gap: {pm(pair.gap, pair.u, fu)} {lu(fu)}</p><button className="outline" onClick={pin}>Add to results</button></div>}</>}
            {settingsForm}<button className="outline" disabled={busy || !img} onClick={() => byDesign ? (!chosen.length && cad && K(cad.default_layers), align(true, () => { })) : detect()}>{byDesign ? (dsn ? 'Align and identify again' : 'Identify from design') : feat ? 'Detect again' : 'Detect features'}</button></>
            : !t[4] && tool !== 'workbench' && !['anomalies', 'particles', 'threshold', 'texture', 'counter', 'drift', 'eds', 'classify', 'quality', 'calcheck', 'grainsize', 'fibres'].includes(tool) && <button className="outline" disabled={busy || !img} onClick={() => analyse(tool, tool === 'filters' ? Object.fromEntries(Object.entries(fl).map(([k, v]) => [k, ['method', 'mode', 'light_background'].includes(k) ? v : +v])) : { sigma, minimum })}>Run {t[1].toLowerCase()}</button>}
          <div className="row">Display unit<select aria-label="Display unit" value={unit} onChange={e => U(e.target.value)}><option>nm</option><option>µm</option></select></div></>}

        {insp === 'design' && (cad ? <><label>DESIGN COMPARISON</label><h3>{cad.name}</h3><p>{cad.nm_per_unit ? cad.nm_per_unit + ' nm per drawing unit. Rasterised at ' + (cal ? cal + ' nm/px.' : 'the image pixel size.') : 'This drawing declares no units.'}</p>
          {refs.filter(f => f.kind === 'design').length > 1 && <label>Drawing<select value={cad.name} onChange={e => { D(e.target.value); K(refs.find(f => f.name === e.target.value).default_layers); }}>{refs.filter(f => f.kind === 'design').map(f => <option key={f.name}>{f.name}</option>)}</select></label>}
          <label>LAYERS</label>{cad.layers.map(l => <label className="chk" key={l}><input type="checkbox" checked={chosen.includes(l)} onChange={e => K(e.target.checked ? [...chosen, l] : chosen.filter(x => x !== l))} />{l}<em>{cad.shapes[l]}</em></label>)}
          <label className="chk" title="Off: scale comes from the image calibration and DXF units; the fitted scale is only reported."><input type="checkbox" checked={rscale} onChange={e => Rscale(e.target.checked)} />Refine scale from matched features</label>
          <button className="outline" disabled={busy || !img || !chosen.length} onClick={() => align(true)}><Wand2 size={14} />Auto align</button>
          {dsn && <><hr /><label>MANUAL ADJUSTMENT</label>
            <div className="pad"><span /><Icon i={ArrowUp} text="Move overlay up" fn={() => move(0, -1)} /><span /><Icon i={ArrowLeft} text="Move overlay left" fn={() => move(-1, 0)} /><select aria-label="Step size" value={step} onChange={e => Step(+e.target.value)}>{[.1, 1, 10, 100].map(s => <option key={s} value={s}>{s} px</option>)}</select><Icon i={ArrowRight} text="Move overlay right" fn={() => move(1, 0)} /><span /><Icon i={ArrowDown} text="Move overlay down" fn={() => move(0, 1)} /><span /></div>
            <div className="pad four"><Icon i={RotateCcw} text="Rotate overlay −0.1°" fn={() => rotate(-.1)} /><Icon i={RotateCw} text="Rotate overlay +0.1°" fn={() => rotate(.1)} /><button title="Rotate overlay 90°" onClick={() => rotate(90)}>90°</button><Icon i={FlipHorizontal2} text="Mirror overlay" fn={mirror} /></div>
            <button className="outline" disabled={busy || !dirty} onClick={() => align(false)}>Update deviation map</button>{dirty && <button className="link" onClick={() => Nudge(I6)}>Reset adjustment</button>}
            <div className="legend"><span>inside design</span><i /><span>outside</span></div><small>Colour scale ±{fmt(dsn.clip, 'nm')} along feature edges. Rotation {dsn.rotation}°{dsn.mirrored ? ', mirrored' : ''}.</small></>}
          <hr /><label>MEASUREMENT SETTINGS</label>{settingsForm}</> : <p>Import a DXF drawing to compare the image with its design.</p>)}

        <hr /><div className="bar"><Layers /><h3>Layers</h3><em>{current.length + 1}</em></div>
        {[...current].reverse().map(e => { const label = e.kind === 'design' ? 'Design overlay' : e.kind === 'anomalies' ? 'Anomaly flags' : e.name; return <div className="layer" key={e.id}><i style={e.kind === 'profile' ? { background: ser[(e.pn - 1) % 8] } : undefined} /><span className="lname" title={label}>{label}</span><div className="flex" />
          <input type="range" className="opac" min="0" max="1" step=".05" value={e.opacity ?? 1} aria-label={'Opacity of ' + label} title={'Opacity ' + Math.round((e.opacity ?? 1) * 100) + ' %'} onChange={ev => B(entries.map(r => r.id === e.id ? { ...r, opacity: +ev.target.value } : r))} />
          <Icon i={e.visible ? Eye : EyeOff} text={'Toggle ' + e.name} fn={() => change(entries.map(r => r.id === e.id ? { ...r, visible: !r.visible } : r))} />
          <Icon i={Crosshair} text={'Show only ' + label} fn={() => change(entries.map(r => r.image !== name ? r : { ...r, visible: r.id === e.id }))} />
          <Icon i={Trash2} text={'Delete ' + label} fn={() => { change(entries.filter(r => r.id !== e.id)); J(label + ' deleted · Ctrl+Z to undo'); }} /></div>; })}
        {current.length > 1 && <div className="layer"><button className="link" onClick={() => change(entries.map(r => r.image === name ? { ...r, visible: true } : r))}>Show all layers</button></div>}
        <div className="layer"><i />Original image<LockKeyhole size={12} /><div className="flex" /><Icon i={showOrig ? Eye : EyeOff} text="Toggle original image" fn={() => O(!showOrig)} /></div>
        <button className="assistant" onClick={() => { T('anomalies'); Insp('tools'); if (anom) Tab('anomalies'); else scan(); }}><Sparkles /><span>Analysis assistant<small>Flags irregularities and ranks causes</small></span><ChevronRight /></button></aside>
    </main>
    <footer><span className="dot" />{busy ? 'Processing…' : msg}<div className="flex" />Local workspace <b>·</b> Nanoveris 2.1 beta</footer>

    {modal && <div className="back" onClick={() => M('')}><article onClick={e => e.stopPropagation()}><div className="bar"><label>NANOVERIS STUDIO</label><div className="flex" /><Icon i={X} text="Close" fn={() => M('')} /></div><h2>{modal}</h2>
      {modal === 'Organise files' && fed ? <><p>{fed.names.length > 1 ? `${fed.names.length} files: ${fed.names.slice(0, 4).join(', ')}${fed.names.length > 4 ? '…' : ''}` : fed.names[0]}{fed.sample ? ' · built-in sample (cannot be renamed; Move to Trash hides it)' : ''}</p>
          {fed.names.length === 1 && <label>Name<input aria-label="File name" value={fed.newName} disabled={fed.sample} onChange={e => Fed({ ...fed, newName: e.target.value })} /></label>}
          <label>Folder{fed.names.length > 1 && <span className="chk inline"><input type="checkbox" checked={!fed.keepFolder} onChange={e => Fed({ ...fed, keepFolder: !e.target.checked })} />move all</span>}<input aria-label="Folder" list="semlab-folders" placeholder="Top level" disabled={fed.keepFolder} value={fed.folder} onChange={e => Fed({ ...fed, folder: e.target.value })} /></label><datalist id="semlab-folders">{allFolders.map(x => <option key={x} value={x} />)}</datalist>
          <small>Use / for sub-folders, e.g. Dose series/Day 1. Folders organise the workspace only; files are not moved on disk.</small>
          <label>{fed.names.length > 1 ? 'Add tags' : 'Tags'}<input aria-label="Tags" placeholder="comma separated, e.g. good, dose 1.2" value={fed.tags} onChange={e => Fed({ ...fed, tags: e.target.value })} /></label>
          {fed.names.length === 1 && <><label>Note<textarea aria-label="Note" rows={3} maxLength={2000} value={fed.note} onChange={e => Fed({ ...fed, note: e.target.value })} /></label><label className="chk"><input type="checkbox" checked={!!fed.starred} onChange={e => Fed({ ...fed, starred: e.target.checked })} />Starred</label></>}
          <div className="btnrow"><button className="primary" disabled={busy} onClick={saveEdit}>Save</button>{fed.names.length === 1 && <button className="outline" onClick={() => downloadOriginal(fed.names[0])}><Download size={14} />Download original</button>}{fed.names.length === 1 && /\.(png|jpe?g|bmp)$/i.test(fed.names[0]) && <button className="outline" onClick={() => openStack(files.find(f => f.name === fed.names[0]))}><Layers size={14} />Convert to image</button>}<button className="outline danger" onClick={() => removeFiles(fed.names)}><Trash2 size={14} />Move to Trash</button></div></>
        : modal === 'Trash' ? <>{trashL.length ? <><p>Files removed from this workspace. Restore puts them back with their folder, tags and notes. Deleting permanently removes SEMLab's copy only; your own files on disk are never touched.</p>
          <table className="trash"><thead><tr>{['File', 'Folder', 'Removed', ''].map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{trashL.map(t => <tr key={t.id}><td>{t.name}{t.sample && <small> · sample</small>}</td><td>{t.folder || '–'}</td><td>{String(t.deleted || '').replace('T', ' ').slice(0, 16)}</td>
            <td><div className="acts"><button className="link" onClick={() => restoreT([t.id])}><ArchiveRestore size={13} />Restore</button>{tconf === t.id ? <button className="link danger" onClick={() => emptyT([t.id])}>Confirm delete</button> : <button className="link" onClick={() => Tconf(t.id)}>Delete permanently</button>}</div></td></tr>)}</tbody></table>
          <div className="btnrow"><button className="outline" onClick={() => restoreT(trashL.map(t => t.id))}><ArchiveRestore size={14} />Restore all</button>{tconf === '*' ? <button className="outline danger" onClick={() => emptyT()}>Confirm: delete {trashL.length} permanently</button> : <button className="outline" onClick={() => Tconf('*')}><Trash2 size={14} />Empty Trash</button>}</div></>
          : <p className="empty">Trash is empty.</p>}</>
        : modal === 'Import files' ? <><div className="kv formats"><p><span>SEM</span>TIFF from ZEISS, Thermo Fisher/FEI, TESCAN, JEOL, Hitachi or plain. JEOL and Hitachi .txt and TESCAN .hdr metadata files are matched by file name.</p><p><span>TEM</span>DigitalMicrograph .dm3 and .dm4, TIA .ser, Velox and Berkeley .emd, .mrc.</p><p><span>AFM, SPM</span>Gwyddion .gwy, Bruker Nanoscope .spm and numbered files such as .001, Asylum .ibw, Nanonis .sxm, ISO 28600 text .spm. Every channel becomes its own calibrated image.</p><p><span>Also</span>EDS element maps (TIFF, PNG, JPEG; the element is read from the file name, e.g. "Si Ka1.png"), other PNG or JPEG pictures (choose Convert to image in their ⋯ menu), a DXF drawing, a .semlab project to restore.</p></div><p>Drop files anywhere on this window or choose them here. Originals are never overwritten. Up to 300 MB per file and 4096 × 4096 pixels per plane: larger microscope files are block-averaged on import and say so in their name; crop or bin larger TIFFs first.</p><label>Into folder (optional)<input aria-label="Import into folder" list="semlab-folders" placeholder="Top level" value={upf} onChange={e => Upf(e.target.value)} /></label><datalist id="semlab-folders">{allFolders.map(x => <option key={x} value={x} />)}</datalist>
          <label>Files<input type="file" multiple accept=".tif,.tiff,.dm3,.dm4,.ser,.mrc,.emd,.gwy,.spm,.ibw,.sxm,.dxf,.semlab,.txt,.hdr,.png,.jpg,.jpeg,.bmp" disabled={busy} onChange={e => upload(e.target.files)} /></label>
          <label>Or a whole folder (keeps its sub-folders)<input type="file" webkitdirectory="" directory="" multiple aria-label="Import a folder" disabled={busy} onChange={e => upload(e.target.files)} /></label></>
        : modal === 'Process image' && img ? <ProcessDialog key={name} img={img} images={images} roi={current.filter(e => e.kind === 'roi').at(-1)?.points} steps={psteps} setSteps={Psteps} req={req} post={post} src={src} run={run} busy={busy} onSaved={saved} />
        : ['Image stack', 'Colour picture'].includes(modal) && stk ? <StackDialog key={stk.name} file={stk} req={req} post={post} url={url} run={run} busy={busy} onSaved={saved} />
        : modal === 'Export report' ? <><p>Export measurements across images, or save originals and analysis layers together. The CSV has a row for every result and its statistics, then every particle, feature, FFT peak, design shape, fit parameter and anomaly flag. The PDF has, per image, the metadata, the image with its measurements, a results table, and each result's plot (profiles with fits, histograms, PSD, ACF) and method.</p><label className="chk"><input type="checkbox" checked={csvSeries} onChange={e => CsvSeries(e.target.checked)} />CSV: include curve points (profiles, PSD, ACF)</label>{['csv', 'pdf', 'project'].map(k => <button className="outline" key={k} onClick={() => save(k)}>{k === 'project' ? 'Save whole project' : 'Download ' + k.toUpperCase()}</button>)}
          <hr /><label>Research archive</label><p>Includes all workspace originals, project layers, measurement records, account names if signed in, CSV and PDF. Review before sharing.</p>
          <button className="outline" disabled={busy || !entries.length} onClick={()=>save('crate')}>Download RO-Crate ZIP</button>
          <hr /><label>Image with scale bar</label><p>A copy of {name || 'the selected image'} for slides and papers, with a calibrated scale bar burned in. The original file is not changed.</p>
          <label className="chk"><input type="checkbox" checked={ix.crop_bar} onChange={e => Ix({ ...ix, crop_bar: e.target.checked })} />Crop the instrument info bar</label>
          <label className="chk"><input type="checkbox" checked={ix.layers} onChange={e => Ix({ ...ix, layers: e.target.checked })} />Include visible layers and annotations</label>
          <label>Format<select value={ix.format} onChange={e => Ix({ ...ix, format: e.target.value })}><option value="png">PNG</option><option value="tif">TIFF (with resolution tag)</option></select></label>
          <button className="outline" disabled={!img || busy} onClick={() => run(async () => { download(await req('export/image', post({ image: name, ...ix, entries: current.filter(e => e.visible !== false && e.kind !== 'design') }), true), name.replace(/\.tiff?$/i, '') + '_scalebar.' + ix.format); J('Image with scale bar prepared'); })}><Download size={14} />Download image</button></>
          : modal === 'Reference profile' ? <><p>{result.name}</p><Graph data={result.y} /><p>{result.y.length} samples · {result.x[0].toFixed(2)} to {result.x.at(-1).toFixed(2)} µm · intensity (a.u.)</p></>
            : modal === 'Analysis result' ? <><h3>{result.name}: {result.unit === '°' ? result.value + '°' : fmt(result.value, result.unit)}{result.uncertainty != null && <> ± {fmt(result.uncertainty, result.unit)}</>}</h3>{result.uncertainty != null && <p className="unote">± is the standard uncertainty within this scan. It does not include the Z calibration of the instrument.</p>}{result.cautions?.length > 0 && <div className="cautions" role="note"><b>{result.cautions.length === 1 ? 'Caution' : result.cautions.length + ' cautions'}</b><ul>{result.cautions.map((c, i) => <li key={i}>{c}</li>)}</ul></div>}{result.series && <><Graph data={result.series} /><p>Distance: 0 to {fmt(result.value, result.unit)} · native intensity</p></>}{result.spectrum && <div className={"specwrap" + (result.kind === "acf" ? " acfimg" : "")}><img className="spectrum" src={result.spectrum} alt="FFT power spectrum" />{result.peaks?.length > 0 && result.spectrum_center && <svg className="specmarks" viewBox={`0 0 ${result.spectrum_center.x * 2} ${result.spectrum_center.y * 2}`} preserveAspectRatio="none">{result.peaks.map((pk, i) => <g key={i}><circle cx={pk.x} cy={pk.y} r={Math.max(4, result.spectrum_center.x / 40)} /><circle cx={pk.x2} cy={pk.y2} r={Math.max(4, result.spectrum_center.x / 40)} /></g>)}</svg>}</div>}
              {result.kind === 'eds' && <><table className="mini"><thead><tr><th>Element</th><th>Area ≥ threshold</th><th>Mean</th>{result.roi && <th>In area</th>}<th>Map</th></tr></thead><tbody>{result.elements.map((el, i) => <tr key={i}><td><i style={{ background: el.color }} /> {el.element}</td><td>{el.area_fraction.toFixed(2)} %</td><td>{el.mean.toFixed(3)}</td>{result.roi && <td>{result.roi[i].fraction.toFixed(2)} %</td>}<td>{el.map_size.join(' × ')} px (×{el.scale})</td></tr>)}</tbody></table>
                {result.particles?.length > 0 && <><p>Dominant element per particle: {Object.entries(result.particles.reduce((o, q) => ({ ...o, [q.dominant]: (o[q.dominant] || 0) + 1 }), {})).map(([k, n]) => `${k} ${n}`).join(' · ')}</p>
                <div className="scrollbox"><table className="mini"><thead><tr><th>Particle</th><th>Dominant</th>{result.elements.map(el => <th key={el.element}>{el.element}</th>)}</tr></thead><tbody>{result.particles.slice(0, 300).map(q => <tr key={q.id}><td>{q.id}</td><td>{q.dominant}</td>{result.elements.map(el => <td key={el.element}>{q.means[el.element]?.toFixed(3)}</td>)}</tr>)}</tbody></table></div></>}</>}
              {result.kind === 'roughness' && <><table className="mini"><thead><tr><th></th><th>Measured (3σ)</th><th>Unbiased (3σ)</th></tr></thead><tbody>
                <tr><td>CD (mean width)</td><td>{fmt(result.cd, result.unit)} ± {fmt(result.cd_sd, result.unit)} SD</td><td>–</td></tr>
                <tr><td>LWR</td><td>{fmt(result.value, result.unit)}</td><td>{fmt(result.unbiased.lwr, result.unit)}</td></tr>
                <tr><td>LER left</td><td>{fmt(result.ler_left, result.unit)}</td><td>{fmt(result.unbiased.ler_left, result.unit)}</td></tr>
                <tr><td>LER right</td><td>{fmt(result.ler_right, result.unit)}</td><td>{fmt(result.unbiased.ler_right, result.unit)}</td></tr></tbody></table>
                <XYPlot x={result.s.map(v => unit === 'µm' && result.unit === 'nm' ? v / 1000 : v)} y={result.width.map(v => unit === 'µm' && result.unit === 'nm' ? v / 1000 : v)} xlabel={`Position along the line (${result.unit === 'nm' ? unit : 'px'})`} ylabel={`Width (${result.unit === 'nm' ? unit : 'px'})`} zero={false} />
                <p>{result.n} positions{result.skipped ? `, ${result.skipped} left out` : ''}. Edge outlines are drawn on the image.</p></>}
              {result.kind === 'quality' && <><p>{result.verdict}</p><Checks e={result} /></>}
              {['grainsize', 'fibres'].includes(result.kind) && result.histogram?.counts.length > 0 && <SizeHist data={result.histogram} k={result.unit === 'nm' && unit === 'µm' ? 1000 : 1} xunit={lu(result.unit)} color={ser[0]} xlabel={result.kind === 'fibres' ? 'Fibre diameter' : 'Equivalent circle diameter'} ylabel={result.kind === 'fibres' ? 'Places' : 'Grains'} one={result.kind === 'fibres' ? 'place' : 'grain'} />}
              <Details entry={result} src={src} busy={busy} audit={save=>run(async()=>{if(save)download(await req('audit?export=true',undefined,true),'nanoveris-audit.jsonl');else{const a=await req('audit');J(a.intact?`Audit chain intact · ${a.count} entries`:`Audit chain broken at entry ${a.first_broken} of ${a.count}`)}})} rerun={params=>analyse(result.tool,params)} exchange={e=>run(async()=>download(await req('export/nexus',post({tool:e.tool,image:e.image,params:e.params,inputs:e.provenance.inputs}),true),e.image+'-'+e.tool+'.nxs'))}/>
              {result.kind==='powders' && <SizeHist data={result.histogram} k={1} xunit={result.histogram.unit} color={ser[0]} xlabel="Equivalent diameter"/>}
              {result.budget && <Budget b={result.budget} fmt={fmt} />}
              {result.kind === 'psd' && <XYPlot x={result.k} y={result.psd} logx logy mark={result.peak_k} xlabel={`Spatial frequency k (${result.k_unit})`} ylabel={`PSD (${result.psd_unit})`} />}
              {result.kind === 'psd' && <p>rms {result.rms} (grey levels) · variance from PSD {result.variance_from_psd}</p>}
              {result.kind === 'acf' && <><XYPlot x={result.r.map(v => unit === 'µm' && result.unit === 'nm' ? v / 1000 : v)} y={result.acf_radial} mark={unit === 'µm' && result.unit === 'nm' ? result.value / 1000 : result.value} xlabel={`Shift r (${result.unit === 'nm' ? unit : 'px'})`} ylabel="Radial ACF" />
                <p>{result.lattice ? <>Lattice / repeat vector: <b className="v">{fmt(result.lattice.length, result.unit)}</b> at {result.lattice.angle}° (ACF {result.lattice.acf})</> : 'No repeat vector: no ACF maximum above 0.2 outside the central lobe.'}</p></>}
              {result.kind === 'orientation' && <><XYPlot x={result.histogram.edges.slice(0, -1).map(v => v + .5)} y={result.histogram.counts} bars mark={result.value} xlabel="Line direction (°, CCW from +x)" ylabel="Weighted fraction" fmtx={v => v + '°'} />
                <p>Coherency {result.coherency.toFixed(3)} (1 = aligned lines, 0 = isotropic). The direction layer is added to the image.</p></>}
              {result.peaks?.length > 0 && <table className="mini"><thead><tr><th>Peak</th><th>Period</th><th>Direction</th><th>Strength</th><th>Confidence</th></tr></thead><tbody>{result.peaks.map((pk, i) => <tr key={i}><td>{i + 1}{pk.harmonic ? ` (harmonic ×${pk.harmonic})` : ''}</td><td>{fmt(pk.period, result.unit)} ± {pk.u ? +(result.unit === 'nm' && unit === 'µm' ? pk.u / 1000 : pk.u).toPrecision(2) : '<0.0001'}</td><td>{num(pk.angle)}°</td><td>{(pk.strength * 100).toFixed(1)} %</td><td>{pk.confidence}</td></tr>)}</tbody></table>}
              {result.note && <p className="warn">{result.note}</p>}{result.method?.length > 220 ? <details className="method"><summary>Method</summary><p>{result.method}</p></details> : <p>{result.method}</p>}{result.kind !== 'quality' && result.stats?.map(s => <p key={s.name}>{s.name}: {s.unit === 'nm' ? fmt(s.value, s.unit) : s.unit === 'nm²' ? fmtA(s.value, s.unit) : (typeof s.value === 'number' ? +s.value.toPrecision(5) : s.value) + ' ' + s.unit}{s.u != null && s.unit === 'nm' ? ' ± ' + fmt(s.u, 'nm') : ''}</p>)}</>
                : <div className="keys"><table><caption>Tools</caption><tbody>{spec.map(([k, l, , key]) => <tr key={k}><td><kbd>{key}</kbd></td><td>{l}{k === 'counter' ? ' (then 1–4 picks the type)' : ''}</td></tr>)}</tbody></table>
                  <table><caption>Everywhere</caption><tbody>{[['?', 'This sheet'], ['/', 'Search images'], ['I', 'Process the image'], ['1–8', 'Choose the class while painting'], ['Wheel', 'Zoom at the pointer'], [', and .', 'Previous / next image'], ['Ctrl/⌘ Z', 'Undo'], ['Ctrl/⌘ Shift Z', 'Redo'], ['Esc', 'Cancel the current points, clear selection, close a dialog'], ['Enter', 'Finish a polyline profile or an area (ROI)'], ['Ctrl/⌘ click', 'Select several images in the explorer'], ['Tab / Shift Tab', 'Move between controls (focus ring shows where you are)']].map(([k, l]) => <tr key={k}><td><kbd>{k}</kbd></td><td>{l}</td></tr>)}</tbody></table>
                  <table><caption>Design comparison</caption><tbody>{[['← → ↑ ↓', 'Move the overlay by the chosen step'], ['[ and ]', 'Rotate the overlay by 0.1°'], ['Enter', 'Update the deviation map']].map(([k, l]) => <tr key={k}><td><kbd>{k}</kbd></td><td>{l}</td></tr>)}</tbody></table></div>}
      {err && <p role="alert">{err}</p>}<button className="primary" onClick={() => M('')}>Back to workspace</button></article></div>}
  </div>;
}
createRoot(document.getElementById('root')).render(<App />);
