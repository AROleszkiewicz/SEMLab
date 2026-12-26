import React, {useState} from 'react';

const modes = {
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
function csv(rows){
  const keys=cols(rows);
  const quote=v=>'"'+String(v??'').replace(/"/g,'""').replace(/^[=+@-]/,c=>typeof v==='string'?"'"+c:c)+'"';
  download('measurements.csv',[keys,...rows.map(r=>keys.map(k=>r[k]))].map(r=>r.map(quote).join(',')).join('\n'));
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

export function Details({entry:e}){
  const r=e.records, keys=r?.length?cols(r):[];
  return <>
    {e.legend?.map((c,i)=><span key={i} style={{borderLeft:'10px solid '+c,padding:'0 8px'}}>Component {i+1}</span>)}
    {r?.length>0 && <>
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

export function Workbench({img,files,analyse,busy,stitch}){
  const [mode,setMode]=useState('fractions'),[q,set]=useState({});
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
    if(mode==='quadrants') params.fields=[q.left,q.bottom,q.top];
    if(['unmix','chemistry'].includes(mode)) params.maps=(q.maps||[]).map(name=>({name}));
    if(mode==='mosaic') stitch(params); else analyse(mode,params);
  }
  return <form className="workbench" onSubmit={submit}>
    <label>Analysis mode<select value={mode} onChange={e=>{setMode(e.target.value);set({})}}>{Object.entries(modes).map(([k,[title]])=><option key={k} value={k}>{title}</option>)}</select></label>
    <p>{modes[mode][1]}</p>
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
    {mode==='spectrum' && <><label>Spectrum file<input type="file" required accept=".msa,.emsa,.txt,.csv" onChange={async e=>{const f=e.target.files[0];upd('spectrum','');if(f){upd('filename',f.name);if(f.size<=2000000)upd('spectrum',await f.text())}}}/></label>
      <small>Up to 2 MB. The spectrum is included in saved recipes. Do not reuse it for unrelated images.</small>
      {num('energy','Peak centre (keV)',1.74,0,1000)}{num('halfwidth','Half-width (keV)',.08,.00001,100)}</>}
    <button className="primary" disabled={busy||(mode==='spectrum'&&!q.spectrum)}>{mode==='mosaic'?'Save stitched image':'Run analysis'}</button>
  </form>;
}

export function Volume({file,req,post,run,busy,ch}){
  const [ratio,Z]=useState('');
  const [time,T]=useState(false),[threshold,H]=useState('128'),[align,A]=useState(false),[r,R]=useState(null);
  return <details className="wrecords"><summary>Volume & time-series measurements</summary>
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
  </details>;
}
