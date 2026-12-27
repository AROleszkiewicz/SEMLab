// Dialogs and tool panels added in 1.1: processing, stacks, trained segmentation, quality, calibration check, grains, fibres.
// Each component gets plain props; the workspace state stays in live.jsx.
import { Volume } from './workbench.jsx';
import { Pic, embedded } from './net.jsx';
import React, { useEffect, useRef, useState as S } from 'react';
import { ArrowDown, ArrowUp, Brush, Check, CircleAlert, Download, Eraser, Eye, Info, Layers, Plus, Ruler, Save, Trash2, TriangleAlert, Undo2, X } from 'lucide-react';

export const CLASS_COLOURS = ['#ffa040', '#2896f0', '#3cc85a', '#dc50c8', '#e6dc3c', '#f05a5a', '#5adcde', '#a85cbc'];      // same order as plugins/classify.py

// ---- processing steps: label, group and fields [key, label, default, min, max, step] or [key, label, default, {options}] or [key, label, false]
export const STEPS = {
  crop: ['Crop', 'Geometry', [['x', 'Left (px)', 0, 0, 1e5, 1], ['y', 'Top (px)', 0, 0, 1e5, 1], ['w', 'Width (px)', 512, 8, 1e5, 1], ['h', 'Height (px)', 512, 8, 1e5, 1]]],
  rotate: ['Rotate', 'Geometry', [['angle', 'Angle (°, counter-clockwise)', 90, -360, 360, .1]]],
  flip: ['Flip', 'Geometry', [['axis', 'Direction', 'horizontal', { horizontal: 'Left to right', vertical: 'Top to bottom' }]]],
  bin: ['Bin pixels', 'Geometry', [['factor', 'Factor', 2, 2, 16, 1]]],
  destripe: ['Scan-line correction', 'Clean up', [['keep', 'Window (rows)', 21, 3, 101, 2]]],
  flatten: ['Flatten background', 'Clean up', [['order', 'Polynomial order', 1, 1, 3, 1]]],
  background: ['Subtract background (rolling ball)', 'Clean up', [['radius', 'Ball radius (px)', 50, 2, 1000, 1], ['light_background', 'Background is lighter than the objects', false]]],
  notch: ['Remove periodic noise', 'Clean up', [['n', 'Number of peaks', 2, 1, 20, 1]]],
  gaussian: ['Gaussian smoothing', 'Denoise', [['sigma', 'Sigma (px)', 1.5, .1, 50, .1]]],
  median: ['Median', 'Denoise', [['size', 'Size (odd, px)', 3, 3, 15, 2]]],
  nlm: ['Non-local means', 'Denoise', [['strength', 'Strength (× noise)', .8, .1, 3, .1]]],
  tv: ['Total variation', 'Denoise', [['strength', 'Strength', 1, .05, 10, .05]]],
  blindspot: ['Self-supervised blind spot', 'Denoise', [['residual', 'Show residual instead', false]]],
  bandpass: ['FFT band-pass', 'Denoise', [['small_px', 'Remove below (px)', 3, .5, 1e4, .5], ['large_px', 'Remove above (px)', 40, 1, 1e5, 1]]],
  deconvolve: ['Deconvolve beam blur', 'Sharpen and contrast', [['sigma', 'Beam blur σ (px)', 1.5, .3, 15, .1], ['iterations', 'Iterations', 15, 1, 200, 1]]],
  unsharp: ['Unsharp mask', 'Sharpen and contrast', [['sigma', 'Sigma (px)', 2, .1, 50, .1], ['amount', 'Amount', 1, 0, 10, .1]]],
  clahe: ['Local contrast (CLAHE)', 'Sharpen and contrast', [['clip', 'Clip limit', .01, .001, 1, .005], ['tile', 'Tile (px)', 64, 8, 1024, 8]]],
  levels: ['Contrast and gamma', 'Sharpen and contrast', [['low', 'Black percentile', .5, 0, 49, .1], ['high', 'White percentile', 99.5, 51, 100, .1], ['gamma', 'Gamma', 1, .1, 10, .05]]],
  invert: ['Invert', 'Sharpen and contrast', []],
  mask: ['Threshold to mask', 'Combine and segment', [['auto', 'Automatic threshold (Otsu)', true], ['threshold', 'Threshold (0–255)', 128, 0, 255, 1], ['dark', 'Objects are dark', false]]],
  math: ['Image arithmetic', 'Combine and segment', [['op', 'Operation', 'subtract', { subtract: 'This − other', difference: '|This − other|', add: 'This + other', average: 'Average', divide: 'This ÷ other', multiply: 'This × other', maximum: 'Maximum', minimum: 'Minimum' }], ['image', 'Other image', '', 'image'], ['constant', 'Constant', 1, -1e9, 1e9, 'any'], ['align', 'Register the other image first', false]]],
};
const LOSSY = ['clahe', 'unsharp', 'levels', 'deconvolve', 'bandpass', 'background', 'invert', 'flatten', 'notch', 'math', 'mask', 'classes'];
export const newStep = (k, roi) => {
  const s = { do: k, ...Object.fromEntries(STEPS[k][2].map(f => [f[0], f[2]])) };
  if (k === 'crop' && roi) { const x = roi.map(p => p[0]), y = roi.map(p => p[1]), x0 = Math.max(0, Math.floor(Math.min(...x))), y0 = Math.max(0, Math.floor(Math.min(...y))); Object.assign(s, { x: x0, y: y0, w: Math.ceil(Math.max(...x)) - x0, h: Math.ceil(Math.max(...y)) - y0 }); }
  return s;
};
/** Steps as the server expects them: numbers as numbers, unused fields left out. */
export const cleanSteps = l => l.map(s => {
  if (!STEPS[s.do]) return s;                                                       // e.g. trained classes from a recipe
  const o = { do: s.do };
  for (const [k, , d] of STEPS[s.do][2]) if (s[k] !== '' && s[k] != null) o[k] = typeof d === 'number' ? +s[k] : s[k];
  if (s.do === 'mask') { if (o.auto) delete o.threshold; delete o.auto; }
  if (s.do === 'math' && o.image) delete o.constant;
  return o;
});

function Field({ f, s, set, images }) {
  const [k, l, d, a, b, st] = f;
  if (s.do === 'mask' && k === 'threshold' && s.auto) return null;
  if (s.do === 'math' && ((k === 'constant' && s.image) || (k === 'align' && !s.image))) return null;
  if (typeof d === 'boolean') return <label className="chk"><input type="checkbox" checked={!!s[k]} onChange={e => set(k, e.target.checked)} />{l}</label>;
  if (a === 'image') return <label>{l}<select value={s[k]} onChange={e => set(k, e.target.value)}><option value="">None (use a constant)</option>{images.map(n => <option key={n}>{n}</option>)}</select></label>;
  if (typeof a === 'object') return <label>{l}<select value={s[k]} onChange={e => set(k, e.target.value)}>{Object.entries(a).map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>;
  return <label>{l}<input type="number" min={a} max={b} step={st} value={s[k]} onChange={e => set(k, e.target.value)} /></label>;
}

function ImagePicks({ images, on, set, note }) {
  return <div className="bimgs">{images.map(f => <label key={f.name} className="chk"><input type="checkbox" checked={on.includes(f.name)} onChange={e => set(e.target.checked ? [...on, f.name] : on.filter(n => n !== f.name))} />{f.name}{note?.(f)}</label>)}</div>;
}

export function ProcessDialog({ img, images, roi, steps, setSteps, req, post, src, onSaved, busy, run }) {
  const [prev, Prev] = S(null), [before, Before] = S(false), [wait, Wait] = S(false), [bad, Bad] = S(''), [nm, Nm] = S(''), [many, Many] = S(false), [on, On] = S([img.name]);
  const ticket = useRef(0), body = JSON.stringify(cleanSteps(steps));
  useEffect(() => {
    const id = ++ticket.current;
    if (!steps.length) { Prev(null); Bad(''); Wait(false); return; }
    Wait(true);
    const t = setTimeout(async () => {
      try { const r = await req('derive', post({ image: img.name, steps: cleanSteps(steps), preview: true })); if (id === ticket.current) { Prev(r); Bad(''); } }
      catch (e) { if (id === ticket.current) { Prev(null); Bad(e.message); } }
      if (id === ticket.current) Wait(false);
    }, 350);
    return () => clearTimeout(t);
  }, [body, img.name]);
  const upd = (i, d) => setSteps(steps.map((s, j) => j === i ? { ...s, ...d } : s));
  const swap = (i, j) => { if (j < 0 || j >= steps.length) return; const l = [...steps]; [l[i], l[j]] = [l[j], l[i]]; setSteps(l); };
  const save = () => run(async () => { const r = await req('derive', post(many ? { images: on, steps: cleanSteps(steps) } : { image: img.name, steps: cleanSteps(steps), new_name: nm.trim() || undefined })); await onSaved(r); });
  const groups = [...new Set(Object.values(STEPS).map(v => v[1]))];
  return <div className="proc">
    <p>Steps run from top to bottom on the original pixel values and make a new image. {img.name} stays unchanged; the new file records every step.</p>
    {steps.some(s=>s.do==='blindspot') && <p className="warn">Predicts pixels from neighbours on this image (≤4 MP). Fine structures may disappear. Inspect the residual and measure the original.</p>}
    <div className="proccols"><div>
      <label>Add a step<select aria-label="Add a step" value="" onChange={e => e.target.value && setSteps([...steps, newStep(e.target.value, roi)])}><option value="">Choose…</option>{groups.map(g => <optgroup key={g} label={g}>{Object.entries(STEPS).filter(([, v]) => v[1] === g).map(([k, v]) => <option key={k} value={k}>{v[0]}</option>)}</optgroup>)}</select></label>
      {!steps.length && <p className="hint">No steps yet. For a noisy, uneven image a good start is Scan-line correction, Flatten background, then Non-local means.</p>}
      <ol className="stepl">{steps.map((s, i) => <li key={i}><div className="stephead"><b>{i + 1}. {STEPS[s.do]?.[0] || 'Trained classes'}</b><div className="flex" />
        <button aria-label={'Move step ' + (i + 1) + ' up'} disabled={!i} onClick={() => swap(i, i - 1)}><ArrowUp size={13} /></button><button aria-label={'Move step ' + (i + 1) + ' down'} disabled={i === steps.length - 1} onClick={() => swap(i, i + 1)}><ArrowDown size={13} /></button><button aria-label={'Remove step ' + (i + 1)} onClick={() => setSteps(steps.filter((_, j) => j !== i))}><X size={13} /></button></div>
        <div className="fields">{STEPS[s.do]?.[2].map(f => <Field key={f[0]} f={f} s={s} set={(k, v) => upd(i, { [k]: v })} images={images.filter(q => q.name !== img.name).map(q => q.name)} />)}</div>
        {s.do === 'crop' && <button className="link" disabled={!roi} title={roi ? '' : 'Draw an area with the Area (ROI) tool first'} onClick={() => upd(i, newStep('crop', roi))}>Use the last area (ROI)</button>}</li>)}</ol>
    </div><div>
      <div className="prevbox" aria-busy={wait}>{prev && !before ? <img src={embedded(prev.preview)} alt="Preview of the processed image" /> : <Pic src={src(img.name)} alt="Original image" />}{wait && <span className="canvaslabel">Updating preview…</span>}</div>
      <div className="prevbar"><button className="outline" disabled={!prev} aria-pressed={before} onClick={() => Before(!before)}><Eye size={14} />{before ? 'Show processed' : 'Show original'}</button>{prev && <small>{prev.width} × {prev.height} px · {prev.pixel ? +prev.pixel.toPrecision(5) + ' nm/px' : 'no pixel size'} · {prev.dtype === 'float32' ? '32-bit float' : prev.dtype}</small>}</div>
      {bad && <p role="alert" className="warn"><TriangleAlert size={14} />{bad}</p>}
      {steps.some(s => LOSSY.includes(s.do)) && <p className="warn"><Info size={14} />These steps change grey values, and some move edges. Measure sizes on the original where you can.</p>}
      <label className="chk"><input type="checkbox" checked={many} onChange={e => Many(e.target.checked)} />Apply to several images</label>
      {many ? <ImagePicks images={images} on={on} set={On} /> : <label>New name (optional)<input aria-label="New name" placeholder={img.name.replace(/\.tiff?$/i, '') + '_processed.tif'} value={nm} onChange={e => Nm(e.target.value)} /></label>}
      <button className="primary" disabled={busy || wait || !steps.length || !!bad || (many && !on.length)} onClick={save}><Save size={14} />{many ? `Save ${on.length} new image${on.length === 1 ? '' : 's'}` : 'Save as new image'}</button>
    </div></div></div>;
}

const OPS = { mean: 'Mean (lowers noise)', median: 'Median (ignores outliers)', max: 'Maximum', min: 'Minimum', sd: 'Standard deviation (shows change)', frame: 'One frame' };
export function StackDialog({ file, req, post, url, run, busy, onSaved }) {
  const n = file.frames || 1, stack = n > 1, [i, I] = S(0), [op, Op] = S(stack ? 'mean' : 'frame'), [al, Al] = S(true), [ch, Ch] = S('luma'), [a, A] = S(1), [b, B] = S(n), [play, Play] = S(false);
  useEffect(() => { if (!play) return; const t = setInterval(() => I(k => (k + 1) % n), 350); return () => clearInterval(t); }, [play]);
  const colour = file.kind !== 'stack' || file.colour;
  const make = () => run(async () => { const r = await req('convert', post({ name: file.name, op, frame: i, first: +a, last: +b, aligned: stack && op !== 'frame' && al, channel: ch })); await onSaved(r); });
  return <div className="proc"><p>{stack ? `${file.name} holds ${n} frames. Turn them into one image to measure it. The stack itself stays unchanged.` : `${file.name} is a colour picture. Turn it into a grayscale image to use the measuring tools. The original stays unchanged.`}</p>
    <div className="proccols"><div>
      {stack && <><label>Make one image by<select value={op} onChange={e => Op(e.target.value)}>{Object.entries(OPS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
        {op !== 'frame' && <><div className="pair"><label>First frame<input type="number" min="1" max={b} value={a} onChange={e => A(e.target.value)} /></label><label>Last frame<input type="number" min={a} max={n} value={b} onChange={e => B(e.target.value)} /></label></div>
          <label className="chk"><input type="checkbox" checked={al} onChange={e => Al(e.target.checked)} />Correct drift between frames</label><small>Frames are shifted onto the first one before they are combined; only the area seen in every frame is kept. This corrects shifts, not rotation.</small></>}</>}
      {colour && <label>Grey values from<select value={ch} onChange={e => Ch(e.target.value)}><option value="luma">Luminance</option><option value="mean">Mean of red, green, blue</option><option value="r">Red</option><option value="g">Green</option><option value="b">Blue</option><option value="max">Brightest channel</option></select></label>}
      {!file.pixel && <p className="hint">This file has no pixel size. Set it in Metadata after converting.</p>}
      <button className="primary" disabled={busy} onClick={make}><Layers size={14} />Make image</button>
      {stack && <Volume key={ch} {...{file,req,post,run,busy,ch,onSaved}}/>}
    </div><div>
      <div className="prevbox"><Pic src={url(`frame?name=${encodeURIComponent(file.name)}&i=${i}`)} alt={`Frame ${i + 1} of ${file.name}`} /></div>
      {stack && <div className="prevbar"><button className="outline" onClick={() => Play(!play)}>{play ? 'Pause' : 'Play'}</button><input type="range" aria-label="Frame" min="0" max={n - 1} value={i} onChange={e => { Play(false); I(+e.target.value); }} /><small>{i + 1} / {n}</small></div>}
    </div></div></div>;
}

// ---- trained segmentation
export const TRAIN0 = { image: '', classes: ['Particle', 'Background'], strokes: [], cls: 0, width: 8, erase: false };
export function Strokes({ tr, draft, u }) {
  return <g className={'strokes' + (tr.erase ? ' erasing' : '')}>{[...tr.strokes, ...(draft ? [draft] : [])].map((s, i) => { const q = s.points.length === 1 ? [s.points[0], [s.points[0][0] + .01, s.points[0][1]]] : s.points; const Shape=s.polygon&&q.length>=3?'polygon':'polyline';return <Shape key={i} data-i={i} style={Shape==='polygon'?{fill:CLASS_COLOURS[s.class],fillOpacity:.5}:undefined} points={q.map(p => p.join(',')).join(' ')} stroke={CLASS_COLOURS[s.class]} strokeWidth={Shape==='polygon'?1:s.width} />; })}</g>;
}
export function TrainPanel({ tr, Tr, img, entry, busy, analyse, saveMask }) {
  const [loadError,setLoadError]=React.useState('');
  async function loadLabels(file){
    if(!file)return;
    try{
      if(file.size>8000000)throw Error();
      const {format,reference,classes,strokes}=JSON.parse(await file.text());
      if(format!=='SEMLab labels 1'||reference!==img.name||!Array.isArray(classes)||classes.length<2||classes.length>8||!classes.every(c=>typeof c==='string'&&c.trim())||
         !Array.isArray(strokes)||!strokes.length||strokes.length>400||!strokes.every(s=>Number.isInteger(s.class)&&s.class>=0&&s.class<classes.length&&
           Number.isFinite(s.width)&&s.width>=1&&s.width<=200&&Array.isArray(s.points)&&s.points.length>0&&s.points.length<=5000&&
           s.points.every(pt=>Array.isArray(pt)&&pt.length===2&&pt.every(Number.isFinite))))throw Error();
      Tr({...tr,image:reference,classes,strokes,cls:0,erase:false});setLoadError('');
    }catch{setLoadError('Use exported labels (up to 8 MB) on the original image with the same filename.')}
  }
  const other = tr.image && tr.image !== img.name && tr.strokes.length, n = tr.classes.map((_, i) => tr.strokes.filter(s => s.class === i).length), ok = n.every(v => v > 0);
  const params = { classes: tr.classes, strokes: tr.strokes, reference: tr.image || img.name, majority:!!tr.majority,tiled:!!tr.tiled, vote:tr.votes?tr.cls:null };
  const old = entry?.params?.strokes, stale = entry && JSON.stringify([old, entry.params.classes]) !== JSON.stringify([tr.strokes, tr.classes]);
  const rename = (i, v) => Tr({ ...tr, classes: tr.classes.map((c, j) => j === i ? v : c) });
  const drop = i => Tr({ ...tr, classes: tr.classes.filter((_, j) => j !== i), strokes: tr.strokes.filter(s => s.class !== i).map(s => s.class > i ? { ...s, class: s.class - 1 } : s), cls: 0 });
  return <>
    {!tr.strokes.length && <label>Load training labels (JSON)<input type="file" accept=".json" onChange={e=>{loadLabels(e.target.files[0]);e.target.value=''}}/></label>}
    {loadError && <p role="alert">{loadError}</p>}
    {other ? <p className="warn"><Info size={14} />The strokes were painted on {tr.image}. You can segment this image with them, or start again here.</p> : null}
    {!tr.strokes.length && old && <button className="outline" onClick={() => Tr({ ...tr, image: entry.params.reference || img.name, classes: entry.params.classes, strokes: old })}>Edit the strokes of the saved result</button>}
    <div className="cats">{tr.classes.map((c, i) => <div key={i} className={'cat' + (tr.cls === i && !tr.erase ? ' on' : '')}><button aria-label={'Paint ' + c} aria-pressed={tr.cls === i && !tr.erase} onClick={() => Tr({ ...tr, cls: i, erase: false })}><i style={{ background: CLASS_COLOURS[i] }} /> {i + 1}</button><input aria-label={'Name of class ' + (i + 1)} maxLength={40} value={c} onChange={e => rename(i, e.target.value)} /><span className="catn"><em title="Strokes">{n[i]}</em>{tr.classes.length > 2 && <button aria-label={'Remove class ' + c} onClick={() => drop(i)}><X size={12} /></button>}</span></div>)}</div>
    <div className="trio"><button className="outline" disabled={tr.classes.length > 7} onClick={() => Tr({ ...tr, classes: [...tr.classes, 'Class ' + (tr.classes.length + 1)], cls: tr.classes.length, erase: false })}><Plus size={13} />Class</button>
      <button className={'outline' + (tr.erase ? ' active' : '')} aria-pressed={tr.erase} disabled={!tr.strokes.length} onClick={() => Tr({ ...tr, erase: !tr.erase })}><Eraser size={13} />Erase</button>
      <button className="outline" aria-label="Remove the last stroke" title="Remove the last stroke" disabled={!tr.strokes.length} onClick={() => Tr({ ...tr, strokes: tr.strokes.slice(0, -1) })}><Undo2 size={13} /></button></div>
    <label>Brush width {tr.width} px<input type="range" min="1" max="60" value={tr.width} onChange={e => Tr({ ...tr, width: +e.target.value })} /></label>
    <label className="chk"><input type="checkbox" checked={!!tr.majority} onChange={e=>Tr({...tr,majority:e.target.checked})}/>3 × 3 majority filter</label>
    <label className="chk"><input type="checkbox" checked={!!tr.polygon} onChange={e=>Tr({...tr,polygon:e.target.checked})}/>Fill freehand polygons</label>
    <label className="chk"><input type="checkbox" checked={!!tr.tiled} onChange={e=>Tr({...tr,tiled:e.target.checked})}/>Native resolution tiles (slower)</label>
    {tr.strokes.length>0 && <button className="link" onClick={()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({format:'SEMLab labels 1',...params})],{type:'application/json'}));a.download='labels.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}}>Export training labels (JSON)</button>}
    <label className="chk"><input type="checkbox" checked={!!tr.votes} onChange={e=>Tr({...tr,votes:e.target.checked})}/>Show votes for {tr.classes[tr.cls]}</label>
    {entry?.params?.vote!=null && <p>Overlay: {entry.class_names[entry.params.vote]} votes, purple 0 to yellow 1. Not calibrated probabilities.</p>}
    <button className="outline" disabled={busy || !ok} onClick={() => analyse('classify', params)}><Brush size={14} />{entry ? 'Segment again' : 'Segment image'}</button>
    {!ok && <p className="hint">Paint at least one stroke for every class. Two or more separate strokes per class also give an accuracy check.</p>}
    {tr.strokes.length > 0 && <button className="link" onClick={() => Tr({ ...tr, image: img.name, strokes: [], erase: false })}>{other ? 'Start again on this image' : 'Clear all strokes'}</button>}
    {entry && <div className="card"><b>Result</b>{entry.class_names.map((c, i) => <p key={i} className="classrow"><i style={{ background: CLASS_COLOURS[i] }} />{c}<span>{entry.fractions[i].toFixed(2)} %</span></p>)}
      <p>{entry.validated ? `Held-out stroke accuracy: ${entry.stats.find(s => /balanced/.test(s.name)).value.toFixed(1)} %` : 'No accuracy check yet.'}</p>{stale ? <small>Strokes changed since this result.</small> : null}
      <small>Save a class as a black and white image, then measure it with Particles.</small><div className="maskbtns">{entry.class_names.map((c, i) => <button key={i} className="outline" disabled={busy} onClick={() => saveMask(entry, i)}><Save size={13} />{c}</button>)}</div></div>}
  </>;
}

// ---- other tool panels
export function QualityPanel({ entry, busy, analyse, open }) {
  return <><button className="outline" disabled={busy} onClick={() => analyse('quality')}>Check image quality</button>{entry && <><Checks e={entry} /><button className="link" onClick={open}>Details and method</button></>}</>;
}
export function Checks({ e }) {
  const Ic = { good: Check, warn: TriangleAlert, bad: CircleAlert, info: Info }, word = { good: 'Good', warn: 'Attention', bad: 'Problem', info: 'Information' };
  return <ul className="checks">{e.checks.map(c => { const I = Ic[c.state] || Info; return <li key={c.name} className={c.state}><I size={15} aria-label={word[c.state]} /><div><b>{c.name}</b><span>{typeof c.value === 'number' ? +c.value.toPrecision(4) : c.value} {c.unit}</span><small>{c.text}</small></div></li>; })}</ul>;
}
export function CalPanel({ q, Q, img, images, entry, busy, analyse, apply }) {
  const same = images.filter(f => (f.pixel && img.pixel && Math.abs(f.pixel - img.pixel) < .001 * img.pixel) || f.name === img.name), [on, On] = S([img.name]);
  useEffect(() => On([img.name]), [img.name]);
  return <><label>Known pitch (nm)<input type="number" min="1" step="any" value={q.pitch} onChange={e => Q({ ...q, pitch: e.target.value })} /></label>
    <label>Standard uncertainty of the pitch (nm)<input type="number" min="0" step="any" value={q.u_pitch} onChange={e => Q({ ...q, u_pitch: e.target.value })} /></label>
    <p className="hint">Both numbers are on the certificate. If it gives an expanded uncertainty (k = 2), enter half of it.</p>
    <button className="outline" disabled={busy || !(+q.pitch > 0)} onClick={() => analyse('calcheck', { pitch: +q.pitch, u_pitch: +q.u_pitch || 0 })}><Ruler size={14} />Measure the pitch</button>
    {entry && <div className="card"><b>{entry.agrees == null ? 'Pixel size found' : entry.agrees ? 'Calibration agrees' : 'Calibration is off'}</b>
      {entry.stats.filter(s => /Deviation|Corrected/.test(s.name)).map(s => <p key={s.name}>{s.name}: {+(+s.value).toPrecision(5)} {s.unit}{s.u ? ' ± ' + +(+s.u).toPrecision(2) : ''}</p>)}
      <small>Apply the corrected pixel size to images taken with the same settings. Files are not changed, and you can undo it in Metadata.</small>
      {same.length > 1 && <ImagePicks images={same} on={on} set={On} />}
      <button className="outline" disabled={busy || !on.length} onClick={() => apply(entry, on)}>Apply to {on.length} image{on.length === 1 ? '' : 's'}</button></div>}</>;
}
export function GrainPanel({ q, Q, busy, analyse }) {
  const n = (k, l, a) => <label>{l}<input type="number" {...a} value={q[k]} onChange={e => Q({ ...q, [k]: e.target.value })} /></label>;
  return <><label>Grain boundaries are<select value={q.boundary} onChange={e => Q({ ...q, boundary: e.target.value })}><option value="dark">Dark lines</option><option value="bright">Bright lines</option><option value="steps">Steps in grey level (channelling contrast)</option></select></label>
    {n('sigma', 'Smoothing σ (px)', { min: .5, max: 20, step: .1 })}{n('sensitivity', 'Boundary strength (%)', { min: 1, max: 60 })}{n('min_area', 'Smallest grain (px²)', { min: 1 })}
    <p className="hint">Too many grains: raise the strength or the smoothing. Missing boundaries: lower them.</p>
    <button className="outline" disabled={busy} onClick={() => analyse('grainsize', { boundary: q.boundary, sigma: +q.sigma, sensitivity: +q.sensitivity, min_area: +q.min_area })}>Measure grain size</button></>;
}
export function FibrePanel({ q, Q, busy, analyse }) {
  return <><label>Fibres are<select value={q.polarity} onChange={e => Q({ ...q, polarity: e.target.value })}><option value="bright">Brighter than the background</option><option value="dark">Darker than the background</option></select></label>
    <label className="chk"><input type="checkbox" checked={q.auto} onChange={e => Q({ ...q, auto: e.target.checked })} />Automatic threshold</label>
    {!q.auto && <label>Threshold (0–255)<input type="number" min="0" max="255" value={q.threshold} onChange={e => Q({ ...q, threshold: e.target.value })} /></label>}
    <label>Smoothing σ (px)<input type="number" min="0" max="10" step=".1" value={q.sigma} onChange={e => Q({ ...q, sigma: e.target.value })} /></label>
    <label>Shortest fibre piece (px)<input type="number" min="5" value={q.min_length} onChange={e => Q({ ...q, min_length: e.target.value })} /></label>
    <button className="outline" disabled={busy} onClick={() => analyse('fibres', { polarity: q.polarity, sigma: +q.sigma, min_length: +q.min_length, ...(q.auto ? {} : { threshold: +q.threshold }) })}>Measure fibre diameter</button></>;
}

/** Uncertainty of a length: measurement, calibration, combined and expanded. */
export function Budget({ b, fmt }) {
  return <details className="method"><summary>Uncertainty budget: ± {fmt(b.expanded, b.unit)} (k = 2)</summary><table className="mini"><tbody>
    <tr><td>Measurement</td><td>{b.measurement == null ? 'not given' : fmt(b.measurement, b.unit)}</td></tr><tr><td>Pixel size (calibration)</td><td>{fmt(b.calibration, b.unit)}</td></tr>
    {Object.entries(b.extra||{}).map(([k,v])=><tr key={k}><td>{k}</td><td>{fmt(v,b.unit)}</td></tr>)}
    <tr><td>Combined, 1σ</td><td>{fmt(b.combined, b.unit)}</td></tr><tr><td>Expanded, k = 2</td><td>{fmt(b.expanded, b.unit)}</td></tr></tbody></table><p>{b.note}</p></details>;
}
