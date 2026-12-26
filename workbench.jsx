import React, {useState} from 'react';

const modes = {
  colloids:['Nanocrystal size & shape','Measure projected particles, not grain boundaries. Use non-overlapping fields from one synthesis.'],
  validation:['Compare reference mask','Open your binary prediction, then select an independent aligned hand mask. Both must use zero background.'],
  afm:['Calibrated height field','Use numerical height TIFFs only. Supply the X and Y pixel sizes and the Z conversion from the instrument.'],
  lattice:['HRTEM lattice','Use a cropped real-space image. Inspect the paired FFT peaks for harmonics. Do not use a diffraction image here.'],
  saed:['SAED rings','Enter the direct beam centre in pixels from the top left. Use reciprocal calibration, not image pixel size.'],
  grid:['Two-axis grid standard','Use an axis-aligned 2D grating. Check both fundamental peaks. No calibration is applied automatically.'],
  stereo:['Stereo landmarks','Open the negative tilt first, then choose the positive view. Match points at equal and opposite tilt about the vertical axis.'],
  lines:['EDS overlapping peaks','Fit supplied line centres using a common Gaussian width. Inspect fitted counts and residuals before interpreting.'],
  fractions: ['Phase fraction & porosity', 'Select the intensities belonging to your phase. Inspect the overlay before pooling independent fields.'],
  contacts: ['Contacts & holes', 'Measure CD and local uniformity. Optionally compare centres to an axis-aligned grid.'],
  powders: ['Powder distributions', 'Pool particles by number and estimated sphere volume. Use the same sampling protocol for every field.'],
  spectrum: ['EDS spectrum', 'Associate an EMSA/MAS file or numeric keV,counts text with this field. Select a peak and two background windows.'],
  unmix: ['EDS phase patterns', 'Choose co-registered element maps. Components show signal associations, not identified minerals.'],
  chemistry: ['Particle chemistry', 'Select maps in order. Rules use native channel means, grey (0–255) or size (ECD in nm if calibrated, otherwise px). First match wins.'],
  correlate: ['Correlative overlay', 'Map a second image onto this field. Leave landmarks blank for automatic matching.'],
  dic: ['Displacement & strain', 'Open the undeformed field first. Select the deformed field below. Use textured images at the same scale.'],
  quadrants: ['Four-quadrant BSE', 'Current image = right detector. Select the other three channels in order. Requires calibrated slope response.'],
  mosaic: ['Stitch two tiles', 'Open the left or top tile first. Use identical settings and a distinctive overlap. Creates a new TIFF.']
};

function download(name, text, type='text/csv'){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([text],{type})); a.download=name; a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
const cols = rows => [...new Set(rows.flatMap(r=>Object.keys(r)))];
function csv(rows,name='measurements'){
  const keys=cols(rows);
  const quote=v=>'"'+String(v??'').replace(/"/g,'""').replace(/^[=+@-]/,c=>typeof v==='string'?"'"+c:c)+'"';
  download(name+'.csv',[keys,...rows.map(r=>keys.map(k=>r[k]))].map(r=>r.map(quote).join(',')).join('\n'));
}

function Plot({rows,keys,x,title}){
  const stride=Math.max(1,Math.ceil(rows.length/850));
  const data=[];
  for(let i=0;i<rows.length;i+=stride){
    data.push(rows.slice(i,i+stride).reduce((a,b)=>a[keys[0]]>b[keys[0]]?a:b));
  }
  const ys=data.flatMap(r=>keys.map(k=>r[k])), min=Math.min(0,...ys), max=Math.max(...ys);
  const lo=rows[0][x], hi=rows.at(-1)[x];
  const colors=['#2587d8','#dc8532'];
  return <figure className="wgraph"><figcaption>{title}</figcaption>
    <svg viewBox="0 0 500 160" role="img" aria-label={title}>
      <path d="M54 12V132H488" stroke="currentColor" opacity=".5" fill="none"/>
      {[min,max].map((n,i)=><text key={i} x="49" y={i?16:132} textAnchor="end">{+n.toPrecision(3)}</text>)}
      <text x="54" y="149">{+lo.toPrecision(4)}</text><text x="488" y="149" textAnchor="end">{+hi.toPrecision(4)}</text>
      {keys.map((k,i)=><polyline key={k} stroke={colors[i]} fill="none" strokeWidth="1.6" points={data.map(r=>[54+434*(r[x]-lo)/(hi-lo||1),132-120*(r[k]-min)/(max-min||1)].join(',')).join(' ')}/>)}
    </svg>{keys.map((k,i)=><small key={k}><b style={{color:colors[i]}}>● </b>{k.replaceAll('_',' ')} </small>)}</figure>;
}

function Population({e}){
  const [metric,choose]=useState('ecd');
  const s=e.pooled,[counts,bins]=e.distributions[metric],peak=Math.max(...counts);
  const f=x=>x==null?'–':+x.toFixed(3);
  const labels={ecd:'Equivalent diameter ('+s.unit+')',box_long:'Long box side ('+s.unit+')',roundness:'Roundness',aspect:'Aspect ratio',circularity:'Circularity',rectangularity:'Rectangularity'};
  return <section className="population">
    <p>{s.batch} · {s.fields} fields · {s.review} flagged for review · number weighted</p>
    <div className="metrics">{[['D10',s.D10],['D50',s.D50],['D90',s.D90],['CV',s.cv_pct],['Median roundness',s.median_roundness]].map(([k,v],i)=><div key={k}>{k}<strong>{f(v)} {i<3?s.unit:i===3?'%':''}</strong></div>)}</div>
    <label>Distribution<select value={metric} onChange={ev=>choose(ev.target.value)}>{Object.entries(labels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
    <svg viewBox="0 0 610 160" role="img" aria-label={labels[metric]+' histogram'}>
      {[0,.5,1].map(n=><g key={n}><path d={'M38 '+(130-115*n)+'H596'} stroke="currentColor" opacity=".18"/><text x="31" y={134-115*n} textAnchor="end">{f(n*peak)}</text></g>)}
      {counts.map((n,i)=><rect key={i} x={39+558*i/counts.length} y={130-115*n/peak} width={558/counts.length-2} height={115*n/peak} rx="2" fill="#148780"><title>{f(bins[i])} to {f(bins[i+1])}: {n} particles</title></rect>)}
      {[0,.25,.5,.75,1].map(n=><text key={n} x={38+558*n} y="149" textAnchor="middle">{f(bins[0]+n*(bins.at(-1)-bins[0]))}</text>)}
    </svg>
    <div className="scrollbox"><table><thead><tr>{['Field','Count','D50 ('+s.unit+')','Roundness¹','Small','Edge'].map(k=><th key={k}>{k}</th>)}</tr></thead>
    <tbody>{e.by_field.map(r=><tr key={r.field}><td>{r.field}</td>{['count','D50','median_roundness','small','edge'].map(k=><td key={k}>{f(r[k])}</td>)}</tr>)}</tbody></table></div>
    <p>¹ Median. Small and edge columns count exclusions. Fields are not replicate syntheses.</p>
    <button className="outline" onClick={()=>csv(e.by_field,'fields')}>Fields CSV</button> <button className="outline" onClick={()=>csv([s],'synthesis')}>Synthesis CSV</button>
  </section>
}

export function Details({entry:e,exchange}){
  const r=e.records, keys=r?.length?cols(r):[];
  return <>
    {e.kind==='colloids' && <Population e={e}/>}
    {e.illustration && <figure><img style={{maxWidth:'100%',maxHeight:330}} src={e.illustration} alt={e.caption}/><figcaption>{e.caption}</figcaption></figure>}
    {exchange && e.provenance && ['afm','lattice','saed','stereo','powders','fractions','spectrum','lines'].includes(e.tool) && <button className="outline" onClick={()=>exchange(e)}>Export raw plane + measurement (.nxs)</button>}
    {e.legend?.map((c,i)=><span key={i} style={{borderLeft:'10px solid '+c,padding:'0 8px'}}>Component {i+1}</span>)}
    {r?.length>0 && <>
      {e.kind?.startsWith('afm_') && r[0].x_nm!=null && <Plot rows={r} keys={['mean_nm',r[0].retrace_nm!=null?'retrace_nm':'centre_nm']} x="x_nm" title="Height (nm) vs X (nm)"/>}
      {e.kind==='saed' && <Plot rows={r} keys={['mean_counts']} x="q_nm_inv" title="Annular mean vs reciprocal radius (1/nm)"/>}
      {e.kind==='lines' && <Plot rows={r} keys={['counts','fit']} x="energy_keV" title="Measured and fitted counts vs energy (keV)"/>}
      {e.kind==='roughness' && <Plot rows={r} keys={['Width','Width_corrected']} x="frequency" title={'Width PSD ('+e.unit+'³) vs frequency (1/'+e.unit+')'}/>}
      {e.kind==='spectrum' && <Plot rows={r} keys={['counts']} x="energy_keV" title="Counts vs energy (keV)"/>}
      {e.kind==='quadrants' && <Plot rows={r} keys={['centre_height_nm']} x="x_nm" title="Centre profile vs position (nm)"/>}
      <button className="outline" onClick={()=>csv(r)}>Download {r.length} rows (CSV)</button>
      <details className="wrecords"><summary>Inspect rows {r.length>50?'(first 50)':''}</summary>
        <div className="scrollbox"><table><thead><tr>{keys.map(k=><th key={k}>{k}</th>)}</tr></thead>
        <tbody>{r.slice(0,50).map((row,i)=><tr key={i}>{keys.map(k=><td key={k}>{typeof row[k]==='number'?+row[k].toPrecision(6):String(row[k]??'')}</td>)}</tr>)}</tbody></table></div></details>
    </>}
    {e.provenance && <details className="wrecords"><summary>Measurement record</summary>
      <p>{e.provenance.software} · {e.provenance.plugin} · {e.provenance.utc}</p>
      <button className="link" onClick={()=>download(e.tool+'-record.json',JSON.stringify({...e,overlay:undefined},null,2),'application/json')}>Save parameters, results and source hashes</button>
    </details>}
  </>;
}

export function Workbench({section,train,img,files,analyse,busy,stitch}){
  const sections={SEM:['fractions','contacts','powders','grid','stereo','spectrum','lines','unmix','chemistry','correlate','dic','quadrants','mosaic','validation'],TEM:['colloids','lattice','saed','powders','contacts','spectrum','lines','correlate','dic','validation'],AFM:['afm','correlate','validation']};
  const [mode,setMode]=useState(sections[section][0]),[q,set]=useState({});
  const [profiles,saveProfiles]=useState(()=>{try{return JSON.parse(localStorage.getItem('microscopyProfiles')||'{}')}catch{return {}}});
  const [profile,setProfile]=useState('');
  const presets={afm:{dx:1,dy:1,dz:1,task:'step',left:25,right:75},lattice:{dx:.025,dy:.025},saed:{reciprocal:.1,cx:127.5,cy:127.5}};
  const demos={afm:'z_afm_step.tif',lattice:'z_tem_lattice.tif',saed:'z_tem_rings.tif'};
  function switchMode(next){setMode(next);set({});setProfile('')}
  function saveProfile(){
    if(!profile.trim())return;
    const fields=['dx','dy','dz','reciprocal','scale_pct','pitch_x','pitch_y'];
    const saved={...profiles,[mode+': '+profile.trim()]:Object.fromEntries(fields.filter(k=>q[k]!==undefined).map(k=>[k,q[k]]))};
    localStorage.setItem('microscopyProfiles',JSON.stringify(saved));saveProfiles(saved);
  }
  const others=files.filter(f=>f.name!==img.name && f.kind==='image');
  const upd=(k,v)=>set(prev=>({...prev,[k]:v}));
  const num=(key,label,d,min,max,step='any')=><label>{label}<input type="number" required min={min} max={max} step={step} value={q[key]??d} onChange={e=>upd(key,e.target.value)}/></label>;
  const toggle=(k,label,def=false)=><label className="chk"><input type="checkbox" checked={q[k]??def} onChange={e=>upd(k,e.target.checked)}/>{label}</label>;
  const select=(k,label,values)=><label>{label}<select required value={q[k]??values[0][0]} onChange={e=>upd(k,e.target.value)}>{values.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>;
  const second=(k,label)=>select(k,label,[['','Select image'],...others.map(f=>[f.name,f.name])]);
  const multiple=(k,title,list)=><fieldset><legend>{title}</legend>{list.length===0 && <small>No other fields available</small>}{list.map(({name:n})=><label className="chk" key={n}><input type="checkbox" checked={!!q[k]?.includes(n)} onChange={e=>upd(k,e.target.checked?[...(q[k]||[]),n]:q[k].filter(v=>v!==n))}/>{n}</label>)}</fieldset>;
  function submit(e){
    e.preventDefault();
    const params={...q};
    if(mode==='colloids' && q.detector==='paint')Object.assign(params,{classes:train.classes,strokes:train.strokes,reference:train.image});
    if(mode==='grid'){analyse('lattice',{...q,grid:true});return}
    if(mode==='quadrants') params.fields=[q.left,q.bottom,q.top];
    if(['unmix','chemistry'].includes(mode)) params.maps=(q.maps||[]).map(name=>({name}));
    if(mode==='mosaic') stitch(params); else analyse(mode,params);
  }
  return <form className="workbench" onSubmit={submit}>
    <h3>Nanoveris {section}</h3>
    <label>Analysis mode<select value={mode} onChange={e=>switchMode(e.target.value)}>{sections[section].map(k=><option key={k} value={k}>{modes[k][0]}</option>)}</select></label>
    <p>{modes[mode][1]}</p>
    {mode==='colloids' && <>
      <label>Synthesis ID<input maxLength="100" placeholder="e.g. CsPbBr3 · A01" value={q.batch||''} onChange={e=>upd('batch',e.target.value)}/></label>
      {select('detector','Detector',[['starter','Forest v1 · synthetic TEM'],['paint','Forest · my training labels'],['dark','Otsu · dark particles'],['bright','Otsu · bright particles']])}
      {(!q.detector||q.detector==='starter') && <small>Experimental · dark particles on a light background. Check outlines against manual masks.</small>}
      {q.detector==='paint' && (train.strokes.length?<>{select('target','Particle class',train.classes.map((n,i)=>[i,n]))}<small>Training image: {train.image}</small></>:<small>Open All measurement tools → Segment to paint or load labels first.</small>)}
      {num('min_area_px','Minimum area (px²)',40,3,1e8,1)}
      {toggle('exclude_edge','Exclude edge objects',true)}{toggle('split','Split touching objects')}
      <details><summary>Additional fields ({q.fields?.length||0})</summary>{multiple('fields','Calibrated images only',others)}</details>
    </>}
    {demos[mode] && (img.name===demos[mode]?<button type="button" className="outline" onClick={()=>set(presets[mode])}>Use synthetic reference settings</button>:<small>Example: {demos[mode]}</small>)}
    {['afm','lattice'].includes(mode) && <div className="pair">{num('dx','X (nm/px)','',1e-9,1e7)}{num('dy','Y (nm/px)','',1e-9,1e7)}</div>}
    {mode==='lattice' && num('scale_pct','Scale uncertainty (%)',0,0,50)}
    {mode==='grid' && <div className="pair">{num('pitch_x','X pitch (nm)','',.001,1e9)}{num('pitch_y','Y pitch (nm)','',.001,1e9)}</div>}
    {mode==='validation' && <>{second('reference','Hand-labelled mask')}{num('iou','Minimum object IoU',.5,.01,1)}</>}
    {mode==='afm' && <>
      {num('dz','Z (nm per raw unit)','',1e-12,1e9)}
      {select('task','Measurement',[['texture','Roughness & texture'],['step','Film step'],['islands','Islands & pits'],['trace','Trace vs retrace']])}
      {q.task==='step'?<><small>Vertical step. Fit the left and right plateaus with shared tilt. Exclude the transition between them.</small><div className="pair">{num('left','Left ends (%)',35,5,90)}{num('right','Right starts (%)',65,10,95)}</div></>:select('level','Levelling',[['plane','Subtract plane'],['rows','Subtract row medians'],['none','No levelling']])}
      {q.task==='islands' && <>{num('base','Cutoff (nm)',0,-1e12,1e12)}{toggle('pits','Find pits below cutoff')}</>}
      {q.task==='trace' && <>{second('reference','Retrace, same units')}{toggle('reverse','Reverse retrace X')}</>}
      {toggle('height_confirmed','I verified numerical heights and units')}
    </>}
    {mode==='saed' && <>{num('reciprocal','Reciprocal scale (1/nm per pixel)','',1e-10,1e5)}
      <div className="pair">{num('cx','Beam X (px)',(img.width-1)/2,0,img.width-1)}{num('cy','Beam Y (px)',(img.height-1)/2,0,img.height-1)}</div>
      {num('stop','Beam stop radius (px)',5,0,10000,1)}</>}
    {['afm','lattice','grid','saed'].includes(mode) && <details><summary>Instrument profiles</summary>
      <label>Profile name<input maxLength={55} value={profile} onChange={e=>setProfile(e.target.value)}/></label>
      <button className="outline" type="button" disabled={!profile.trim()} onClick={saveProfile}>Save scales locally</button>
      {Object.keys(profiles).filter(k=>k.startsWith(mode+': ')).map(k=><button type="button" className="outline" key={k} onClick={()=>set({...profiles[k]})}>Load {k}</button>)}
      <small>Check settings against the current acquisition. Loading clears other inputs.</small></details>}
    {mode==='stereo' && <>{second('reference','Positive tilt')}{num('dx','X (nm/px)','',1e-9,1e6)}{num('tilt','Tilt magnitude (°)','',1,80)}
      <label>Pairs: x− y− x+ y+ (px)<textarea required rows="5" placeholder="First row sets zero height" value={q.pairs||''} onChange={e=>upd('pairs',e.target.value)}/></label></>}
    {mode==='fractions' && <><div className="pair">{num('low','Low grey',0,0,255)}{num('high','High grey',100,0,255)}</div>{num('spacing','Point spacing (px)',20,1,2000,1)}{toggle('exclude_edge','Remove border objects')}</>}
    {['powders','contacts','chemistry'].includes(mode) && <>{select('polarity','Foreground',[['bright','Bright'],['dark','Dark']])}{num('min_area_px','Minimum area (px²)',20,1,1e7)}
      {toggle('exclude_edge','Exclude edge objects',true)}{mode!=='contacts'?toggle('split','Split touching objects'):toggle('grid','Compare with grid')}
      {mode==='contacts' && q.grid && <><div className="pair">{num('x0','First X (px)',25,0,10000)}{num('y0','First Y (px)',25,0,10000)}</div><div className="pair">{num('pitch_x','X pitch (px)',50,2,10000)}{num('pitch_y','Y pitch (px)',50,2,10000)}</div></>}
    </>}
    {['fractions','powders'].includes(mode) && multiple('fields','Additional fields',others)}
    {['dic','correlate','mosaic'].includes(mode) && second('reference','Second image')}
    {mode==='dic' && <>{num('subset','Subset (odd px)',31,9,151,2)}{num('step','Step (px)',16,3,500,1)}{select('component','Layer',['exx','eyy','exy','dx','dy'].map(t=>[t,t]))}</>}
    {mode==='mosaic' && <>{num('overlap','Expected overlap (%)',25,10,75)}{toggle('vertical','Second tile is below')}</>}
    {mode==='quadrants' && <>{second('left','Left detector')}{second('bottom','Bottom detector')}{second('top','Top detector')}{num('gain','Calibrated slope gain','',1e-7,10000)}</>}
    {mode==='correlate' && <>{select('model','Transform',[['affine','Affine'],['projective','Projective']])}<label>Landmarks: ref x,y, SEM x,y<textarea rows="4" placeholder="One pair per row (px)" value={q.pairs||''} onChange={e=>upd('pairs',e.target.value)}/></label></>}
    {mode==='unmix' && <>{multiple('maps','Channels (2–8)',files.filter(f=>f.name!==img.name && ['image','map'].includes(f.kind)))}{num('components','Components',2,2,8,1)}</>}
    {mode==='chemistry' && <>{multiple('maps','Channels (1–8)',files.filter(f=>f.name!==img.name && ['image','map'].includes(f.kind)))}
      {(q.maps||[]).map((n,i)=><small key={n}>{String.fromCharCode(65+i)} = {n}</small>)}
      <label>Rules, one per line<textarea rows="5" required placeholder="A-rich: A/B > 2, A > 10" value={q.rules||''} onChange={e=>upd('rules',e.target.value)}/></label>
      <small>Commas mean AND. A zero denominator never matches. Confirm candidates independently.</small></>}
    {['spectrum','lines'].includes(mode) && <><label>Spectrum file<input type="file" required accept=".msa,.emsa,.txt,.csv" onChange={async e=>{const f=e.target.files[0];upd('spectrum','');if(f){upd('filename',f.name);if(f.size<=2000000)upd('spectrum',await f.text())}}}/></label>
      <small>Up to 2 MB. The spectrum is included in saved recipes. Do not reuse it for unrelated images.</small>
      {mode==='lines'?<><label>Centres (keV), comma separated<input required value={q.centres||''} onChange={e=>upd('centres',e.target.value)}/></label>{num('fwhm','FWHM (keV)','',.00001,5)}</>:<>{num('energy','Peak centre (keV)',1.74,0,1000)}{num('halfwidth','Half-width (keV)',.08,.00001,100)}</>}</>}
    <button className="primary" disabled={busy||(mode==='afm'&&!q.height_confirmed)||(['spectrum','lines'].includes(mode)&&!q.spectrum)}>{mode==='mosaic'?'Save stitched image':'Run analysis'}</button>
  </form>;
}

function Series({file,req,post,run,busy,onSaved}){
  const [p,set]=useState({axis:'z',threshold:128,gate:10}),[r,result]=useState(null);
  const update=(k,v)=>{set({...p,[k]:v});result(null)};
  const numeric=(k,label)=><label>{label}<input type="number" step="any" value={p[k]??''} onChange={e=>update(k,e.target.value)}/></label>;
  return <details className="wrecords"><summary>Stream pages, track objects or integrate EDS</summary>
    <label>Page axis<select value={p.axis} onChange={e=>{set({axis:e.target.value,threshold:128,gate:10});result(null)}}>
      <option value="z">Z · plane statistics</option><option value="time">Time · object tracks</option><option value="energy">Energy · EDS cube</option></select></label>
    <small>All grayscale TIFF pages, in acquisition order. No automatic alignment.</small>
    {p.axis==='energy'?<>
      {numeric('start','First channel (keV)')}{numeric('step','Channel spacing (keV)')}{numeric('peak','Peak centre (keV)')}{numeric('half','Half window (keV)')}
      <small>Creates a net-count TIFF using linear sidebands. No overlap correction or concentration estimate.</small>
    </>:numeric('threshold','Dark objects ≤ (native units)')}
    {p.axis==='time' && <>
      {numeric('interval','Frame interval (s)')}{numeric('gate','Max travel (px/frame)')}
      <small>Centroid matching for dark objects ≥5 px. Review crossings, splits and merges manually.</small>
      <label className="chk"><input type="checkbox" checked={!!p.dose} onChange={e=>update('dose',e.target.checked)}/>Estimate uniform electron fluence</label>
      {p.dose && <>{numeric('current','Beam current (pA)')}{numeric('area','Exposed area (nm²)')}{numeric('exposure','Beam-on time per frame (s)')}</>}
    </>}
    <button type="button" className="outline" disabled={busy} onClick={()=>run(async()=>result(await req('series',post({...p,name:file.name}))))}>Process all pages</button>
    {r && <><p>{r.records.length} pages {r.output|| (r.axis==='time'?r.tracks.length+' track observations':'')}</p>
      {r.output && <button type="button" className="outline" onClick={()=>run(()=>onSaved({name:r.output}))}>Open net-count map</button>}
      <Plot rows={r.records} keys={r.axis==='energy'?['counts']:['dark_pct']} x={r.axis==='energy'?'energy_keV':'frame'} title={r.axis==='energy'?'Counts vs energy (keV)':'Dark area (%) vs frame'}/>
      <button type="button" className="link" onClick={()=>csv(r.records)}>Page CSV</button>
      {!!r.tracks.length && <button type="button" className="link" onClick={()=>csv(r.tracks)}>Tracks CSV</button>}
      <button type="button" className="link" onClick={()=>download('series.json',JSON.stringify(r),'application/json')}>Save data and settings</button></>}
  </details>
}
export function Volume({file,req,post,run,busy,ch,onSaved}){
  const [ratio,Z]=useState('');
  const [time,T]=useState(false),[threshold,H]=useState('128'),[align,A]=useState(false),[r,R]=useState(null);
  return <><Series {...{file,req,post,run,busy,onSaved}}/><details className="wrecords"><summary>Volume & time-series measurements</summary>
    <div onChange={()=>R(null)}>
      <label>Axis<select value={time?'time':'z'} onChange={e=>T(e.target.value==='time')}><option value="z">Serial sections (Z)</option><option value="time">Time sequence</option></select></label>
      <label>Dark phase ≤ (native units)<input type="number" step="any" value={threshold} onChange={e=>H(e.target.value)}/></label>
      <label className="chk"><input type="checkbox" checked={align} onChange={e=>A(e.target.checked)}/>Align before measuring</label>
      {!time && <label>Optional Z/XY spacing ratio for diffusion<input type="number" step="any" min=".01" max="100" placeholder="≤350,000 voxels" value={ratio} onChange={e=>Z(e.target.value)}/></label>}
    </div>
    <small>All frames, including margins. Use cropped data. Alignment assumes translation of the same field.</small>
    <button className="outline" disabled={busy||threshold===''} onClick={()=>run(async()=>R(await req('volume',post({name:file.name,threshold,time,aligned:align,channel:ch,z_ratio:!time&&ratio?+ratio:null}))))}>Measure all frames</button>
    {r?.relative_diffusivity!=null && <p>Relative Z diffusivity {r.relative_diffusivity.toPrecision(4)} · tortuosity factor {r.tortuosity?.toPrecision(4)??'no path'}. Ideal dark-phase diffusion only.</p>}
    {r && <>{time?<p>{r.lowest?'Lowest adjacent correlation: '+r.lowest.previous_correlation.toFixed(4)+' into frame '+r.lowest.frame:'No varying pairs.'} Not a dose limit.</p>:<>
      <p>Dark volume {r.volume_pct.toFixed(2)}% · spanning Z {r.through_pct.toFixed(2)}% of all voxels (six neighbours).</p>
      {['xz','yz'].map(k=><figure key={k}>{k.toUpperCase()} centre, stretched display<img alt={k+' slice'} style={{display:'block',width:'100%',height:60}} src={r[k]}/></figure>)}</>}
      <Plot rows={r.records} keys={['dark_pct']} x="frame" title="Dark fraction (%) vs frame"/>
      <button className="link" onClick={()=>csv(r.records)}>Download frame CSV</button></>}
  </details></>;
}
