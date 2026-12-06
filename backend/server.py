from core import *
import json,re,zipfile,importlib,os,tempfile,csv
import ezdxf
from ezdxf import units
from ezdxf.path import make_path
from compare import compare
import library
import eds_maps
import vendors
from metrology import settings,data_height
from fastapi import FastAPI,Request,UploadFile,File
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
app=FastAPI(title='SEMLab')
app.add_middleware(CORSMiddleware,allow_origins=['*'],allow_methods=['*'],allow_headers=['*'])
registry={p.stem:importlib.import_module('plugins.'+p.stem).run for p in (Path(__file__).parent/'plugins').glob('*.py')}
root=Path(__file__).resolve().parent
def store(req):
 key=hashlib.sha256(req.headers.get('x-visitor-id','local').encode()).hexdigest();d=root/'storage'/key;d.mkdir(parents=True,exist_ok=True);return d
def files(req):return {p.name:p for d in [root/'samples',store(req)] for p in d.iterdir() if p.is_file() and not p.name.startswith('.')}
def raw(req,n):
 f=files(req).get(n)
 if not f:fail('File not found in this workspace.')
 return f.read_bytes()
def drawing(data):
 """Closed shapes per layer, in drawing units, and nanometres per drawing unit (None if undeclared)."""
 # Write, close, then read: Windows cannot reopen a file that is still held open.
 f=tempfile.NamedTemporaryFile(suffix='.dxf',delete=False)
 try:
  f.write(data);f.close();doc=ezdxf.readfile(f.name)
 finally:
  f.close();os.unlink(f.name)
 layers={}
 for e in doc.modelspace():
  if e.dxftype() not in ('LINE','POLYLINE','LWPOLYLINE','CIRCLE','ARC','SPLINE','ELLIPSE'):continue
  pts=[[float(v.x),float(v.y)] for v in make_path(e).flattening(.01)]
  closed=e.dxftype()=='CIRCLE' or bool(getattr(e,'is_closed',False)) or (len(pts)>3 and pts[0]==pts[-1])
  if closed and len(pts)>=3:layers.setdefault(e.dxf.layer,[]).append(pts)
 return layers,units.conversion_factor(doc.units,13)*1000 if doc.units else None
def pattern_layers(layers):
 """Default selection: every layer except frames and alignment marks."""
 return [n for n in layers if not re.search('border|marker|defpoints|frame',n,re.I)]
def sidecar(fs,n):
 """Companion metadata file (.txt/.hdr with vendor content) that shares the image's base name."""
 stem=Path(n).stem
 for ext in vendors.SIDECAR_EXT:
  for cand in (stem+ext,stem+ext.upper()):
   p=fs.get(cand)
   if p:
    with p.open('rb') as fh:head=fh.read(4000)
    if vendors.sidecar_kind(head.decode('latin-1','replace')):return p
 return None
_described={}
def describe(n,p,fs):
 """Catalogue entry for one workspace file. Images read only their TIFF header; other files are cached per version."""
 if n.lower().endswith(('.tif','.tiff')):return dict(name=n,kind='image',**library.info(p,sidecar(fs,n)))
 k=library.key(p)
 if k not in _described:_described[k]=info(n,p.read_bytes())
 return _described[k]
def valid_cal(v):
 """A calibration record {pixel, how} with a finite pixel size in range, or None."""
 if not isinstance(v,dict) or isinstance(v.get('pixel'),bool):return None
 try:px=float(v.get('pixel'))
 except (TypeError,ValueError):return None
 if not (np.isfinite(px) and 1e-4<=px<=1e7):return None
 return dict(pixel=px,how=str(v.get('how') or 'set by user')[:120])
def calibrations(req):
 f=store(req)/'.calibration.json'
 try:d=json.loads(f.read_text()) if f.exists() else {}
 except (ValueError,OSError):return {}
 return {k:c for k,v in (d.items() if isinstance(d,dict) else []) if (c:=valid_cal(v))}
def calibrated(req,n,m):
 """Apply a manual pixel size set by the user (stored per workspace, never written into the original)."""
 c=calibrations(req).get(n)
 if not c:return m
 return {**m,'pixel':c['pixel'],'pixel_x':c['pixel'],'pixel_y':c['pixel'],'source':'Manual: '+c.get('how','set by user'),'note':None,'vendor_pixel':m.get('pixel')}
def load(req,n):
 fs=files(req);p=fs.get(n)
 if not p:fail('File not found in this workspace.')
 a,v,m=library.load(p,sidecar(fs,n))
 return a,v,calibrated(req,n,m)
def map_array(req,n):
 """Element map intensities: TIFFs through the normal reader (raw data), PNG/JPEG/BMP decoded directly."""
 if n.lower().endswith(('.tif','.tiff')):return np.asarray(load(req,n)[0],float)
 mp=eds_maps.read(raw(req,n))
 if mp is None:fail('Could not read the element map '+n+'.')
 return mp
def info(n,b):
 if n.lower().endswith(('.tif','.tiff')):return dict(name=n,kind='image',**decode(b)[2])
 if n.lower().endswith(vendors.SIDECAR_EXT):
  kind=vendors.sidecar_kind(b[:4000].decode('latin-1','replace'))
  if kind:return dict(name=n,kind='sidecar',vendor=kind,image_stem=Path(n).stem)
 if n.lower().endswith(eds_maps.MAP_EXT):
  mp=eds_maps.read(b)
  if mp is None:fail('Could not read the image map.')
  return dict(name=n,kind='map',width=int(mp.shape[1]),height=int(mp.shape[0]),element=eds_maps.element(n))
 if n.lower().endswith('.dxf'):
  l,u=drawing(b);return dict(name=n,kind='design',layers=list(l),default_layers=pattern_layers(l),shapes={k:len(v) for k,v in l.items()},nm_per_unit=u)
 ar=np.loadtxt(io.BytesIO(b),skiprows=3,ndmin=2)
 if ar.shape[1]!=2 or not np.isfinite(ar).all():fail('Expected a two-column profile.')
 return dict(name=n,kind='profile',x=(ar[:,0]*1e6).tolist(),y=ar[:,1].tolist())
@app.get('/api/files')
def catalog(req:Request):
 fs=files(req);out=[describe(n,p,fs) for n,p in sorted(fs.items())]
 return [calibrated(req,e['name'],e) if e['kind']=='image' else e for e in out]
@app.get('/api/levels')
def levels(req:Request,name:str):
 """Histogram (256 bins) and 0.5 / 99.5 % levels of the display image, instrument info bar excluded. For display only."""
 from metrology import data_height
 a,v,m=load(req,name);H=data_height(v);h=np.bincount(v[:H].ravel(),minlength=256)[:256];c=np.cumsum(h)/h.sum()
 return dict(hist=h.tolist(),lo=int(np.searchsorted(c,.005)),hi=int(np.searchsorted(c,.995)),data_height=H)
@app.post('/api/calibrate')
def calibrate(p:dict,req:Request):
 """Set (pixel > 0, nm per pixel) or clear (pixel null) a manual calibration for one image."""
 n=p.get('image');fs=files(req)
 if not isinstance(n,str) or n not in fs or not n.lower().endswith(('.tif','.tiff')):fail('Image not found in this workspace.')
 c=calibrations(req)
 if p.get('pixel') is None:c.pop(n,None)
 else:
  v=valid_cal(dict(pixel=p.get('pixel'),how=p.get('how')))
  if not v:fail('Pixel size must be a number between 0.0001 nm and 10 mm (in nm per pixel).')
  c[n]=v
 (store(req)/'.calibration.json').write_text(json.dumps(c))
 return {'ok':True}
@app.get('/api/thumb')
def thumbnail(req:Request,name:str,size:int=160):
 fs=files(req);p=fs.get(name)
 if not p or not name.lower().endswith(('.tif','.tiff')):fail('File not found in this workspace.')
 return Response(library.thumb(p,None,max(32,min(512,size))),media_type='image/jpeg',headers={'Cache-Control':'private, max-age=86400'})
@app.get('/api/image')
def image(req:Request,name:str):
 return Response(cv2.imencode('.png',load(req,name)[1])[1].tobytes(),media_type='image/png',headers={'Cache-Control':'private, max-age=3600'})
def put(req,n,b):
 if Path(n).name!=n or len(n)>180 or n.startswith('.') or not n:fail('Invalid filename.')
 info(n,b);old=files(req).get(n)
 if old and old.read_bytes()!=b:fail('A different original already has that name. Rename the incoming file.')
 if not old:
  p=store(req)/n
  with p.open('xb') as f:f.write(b)
  p.chmod(0o444)
@app.post('/api/import')
def upload(req:Request,file:UploadFile=File(...)):
 b=file.file.read(10_000_001)
 if len(b)>10_000_000:fail('Maximum upload: 10 MB per request.')
 try:
  if file.filename.lower().endswith('.semlab'):
   with zipfile.ZipFile(io.BytesIO(b)) as z:
    if len(z.infolist())>128 or sum(i.file_size for i in z.infolist())>80_000_000:fail('Project exceeds import limit.')
    state=json.loads(z.read('project.json'))
    if state.get('version')!=1 or not isinstance(state.get('entries'),list):fail('Unknown project version.')
    for obj in z.infolist():
     if obj.filename.startswith('originals/'):put(req,obj.filename[10:],z.read(obj))
    if 'calibration.json' in z.namelist():
     try:inc=json.loads(z.read('calibration.json'))
     except ValueError:inc={}
     c=calibrations(req);c.update({k:v for k,raw_ in (inc.items() if isinstance(inc,dict) else []) if isinstance(k,str) and (v:=valid_cal(raw_))})
     (store(req)/'.calibration.json').write_text(json.dumps(c))
    return {'state':state}
  put(req,file.filename,b);return {'ok':True}
 except HTTPException:raise
 except Exception as e:fail('Could not read file: '+str(e)[:160])
@app.post('/api/tool/{name}')
def tool(name:str,p:dict,req:Request):return run_tool(name,p,req)
SUMMARY=('cd','ler_left','ler_right','area_fraction','coherency','response','dx','dy','rms','regions','density','nn_mean','sd','threshold','angle','confidence','period','n','skipped','mean','perimeter')
def summary(r):
 """Compact row for batch tables: headline value plus scalar extras and named stats; no images or long arrays."""
 out={k:r.get(k) for k in ('name','value','unit','u','kind')}
 out.update({k:r[k] for k in SUMMARY if isinstance(r.get(k),(int,float,str)) and not isinstance(r.get(k),bool)})
 st=r.get('stats')
 if isinstance(st,list):out['stats']=[{k:x.get(k) for k in ('name','value','unit')} for x in st if isinstance(x,dict)][:20]
 elif isinstance(st,dict):out['stats']=[{'name':k,'value':x,'unit':''} for k,x in st.items() if isinstance(x,(int,float))][:20]
 f=r.get('fit')
 if isinstance(f,dict) and isinstance(f.get('params'),list):out['stats']=(out.get('stats') or [])+[{'name':f"{f.get('model')} fit: {q.get('name')}",'value':q.get('value'),'unit':q.get('unit')} for q in f['params'] if isinstance(q,dict)][:12]
 if isinstance(r.get('elements'),list):out['stats']=[{'name':e['element']+' area ≥ threshold','value':e['area_fraction'],'unit':'%'} for e in r['elements']]
 return out
@app.post('/api/batch')
def batch(p:dict,req:Request):
 """Run recorded steps (tool + parameters) on several images; errors are reported per image and step."""
 ims,steps=p.get('images'),p.get('steps')
 if not isinstance(ims,list) or not ims or not all(isinstance(n,str) for n in ims):fail('Choose at least one image.')
 if not isinstance(steps,list) or not steps or not all(isinstance(s_,dict) for s_ in steps):fail('Choose at least one step.')
 if len(ims)>500 or len(steps)>20:fail('Batch limit: 500 images and 20 steps.')
 for s_ in steps:
  if s_.get('tool') not in registry:fail('Unknown analysis tool: '+str(s_.get('tool')))
 rows=[];full=p.get('full') is True
 for n in ims:
  for i,s_ in enumerate(steps):
   prm=dict(s_.get('params') or {});prm['image']=n
   try:r=run_tool(s_['tool'],prm,req);rows.append({'image':n,'step':i,'tool':s_['tool'],**summary(r),**({'result':r} if full else {})})
   except HTTPException as e:rows.append({'image':n,'step':i,'tool':s_['tool'],'error':str(e.detail)})
   except Exception as e:rows.append({'image':n,'step':i,'tool':s_['tool'],'error':'Failed: '+str(e)[:160]})
 return {'rows':rows}
def run_tool(name,p,req):
 if name not in registry:fail('Unknown analysis tool.')
 if not isinstance(p.get('image'),str):fail('Choose an image.')
 a,v,m=load(req,p['image']);p.pop('_ref',None)
 if p.get('reference'):
  if not isinstance(p['reference'],str) or p['reference'] not in files(req):fail('The reference image is not in the workspace.')
  p['_ref']=load(req,p['reference'])
 if p.get('maps') is not None:
  sp=p['maps'] if isinstance(p['maps'],list) else []
  p['_maps']=[(s['name'],map_array(req,s['name'])) for s in sp[:8] if isinstance(s,dict) and isinstance(s.get('name'),str) and s['name'] in files(req)]
 if p.get('design'):
  l,u=drawing(raw(req,p['design']));chosen=[n for n in (p.get('layers') or pattern_layers(l)) if n in l]
  if not chosen or not u:fail('Select at least one DXF layer with closed shapes and declared drawing units.')
  p['polys']=[q for n in chosen for q in l[n]];p['poly_layers']=[n for n in chosen for q in l[n]];p['nm_per_unit']=u
  p['dose_layers']=sorted([n for n in l if re.fullmatch(r'Layer_\d+',n)],key=lambda n:int(n.split('_')[1]))
 try:return registry[name](a,v,m,p)
 except (TypeError,ValueError,KeyError) as e:fail(str(e))
@app.post('/api/fit')
def fit_series(p:dict):
 """Fit a model to any x/y series, e.g. an imported reference profile."""
 from plugins.profile import fit
 x,y=p.get('x'),p.get('y')
 if not isinstance(x,list) or not isinstance(y,list) or len(x)!=len(y) or len(x)<4:fail('Send x and y lists of equal length.')
 return fit(p.get('model','gaussian'),x,y,*(p.get('range') or [None,None]))
@app.post('/api/compare')
def comparison(p:dict,req:Request):
 fs=files(req);imgs=[(n,*load(req,n)) for n,f in sorted(fs.items()) if n.lower().endswith(('.tif','.tiff'))]
 if len(imgs)<2:fail('Import at least two images to compare.')
 return compare(imgs,settings(p),p.get('reference'))
def image_copy(p,req):
 """Display copy of one image with its visible layers and a burned-in scale bar (originals untouched)."""
 import burnin
 n=p.get('image')
 if not isinstance(n,str) or n not in files(req):fail('Choose an image to export.')
 a,v,m=load(req,n);H=data_height(v);crop=p.get('crop_bar',True) is not False
 img=burnin.render(v,m.get('pixel'),H,crop_bar=crop,bar=False)
 if p.get('layers',True) is not False:
  ents=p.get('entries') or []
  if not isinstance(ents,list) or len(ents)>500:fail('Too many layers to export (max 500).')
  for e in ents:
   if not isinstance(e,dict) or e.get('image')!=n:continue
   o=e.get('overlay')
   if isinstance(o,str) and o.startswith('data:image/png;base64,') and len(o)<64_000_000:
    try:raw_png=base64.b64decode(o.split(',',1)[1]);pw,ph=int.from_bytes(raw_png[16:20],'big'),int.from_bytes(raw_png[20:24],'big')
    except Exception:continue
    if raw_png[:8]!=b'\x89PNG\r\n\x1a\n' or (pw,ph)!=(v.shape[1],v.shape[0]):continue   # check the header before decoding
    ov=cv2.imdecode(np.frombuffer(raw_png,np.uint8),cv2.IMREAD_UNCHANGED)
    if ov is None or ov.shape[1]!=v.shape[1] or ov.shape[0]!=v.shape[0]:continue
    if ov.dtype!=np.uint8:ov=(ov>>8).astype(np.uint8)
    ov=ov[:img.shape[0]]
    if ov.ndim==2:ov=cv2.cvtColor(ov,cv2.COLOR_GRAY2BGRA)
    elif ov.shape[2]==3:ov=cv2.cvtColor(ov,cv2.COLOR_BGR2BGRA)
    try:op=min(max(float(e.get('opacity',1)),0),1)
    except (TypeError,ValueError):op=1
    al=ov[...,3:4].astype(float)/255*op;img[:]=(img*(1-al)+ov[...,:3]*al).astype(np.uint8)
   pts=e.get('points')
   if isinstance(pts,list) and 2<=len(pts)<=2000 and not e.get('overlay'):
    try:q=np.asarray(pts,float).reshape(-1,2)
    except Exception:continue
    if not np.isfinite(q).all():continue
    q=np.clip(q,0,[v.shape[1]-1,v.shape[0]-1])
    th=max(1,round(max(img.shape[:2])/512))
    cv2.polylines(img,[np.rint(q).astype(np.int32)],e.get('kind')=='roi',(48,166,255),th,cv2.LINE_AA)
    val,un=e.get('value'),e.get('unit')
    if isinstance(val,(int,float)) and isinstance(un,str):
     if un=='nm' and abs(val)>=1000:val,un=val/1000,'µm'
     t=f'{val:.4g} {un}';o=(int(q[0][0])+6*th,max(14*th,int(q[0][1])-6*th));sc=.5*th
     burnin._text(img,t,o,sc,3*th,(0,0,0));burnin._text(img,t,o,sc,th,(48,166,255))
 img=burnin.render(img,m.get('pixel'),img.shape[0] if crop else H,crop_bar=False) if p.get('scale_bar',True) is not False else img
 fmt=p.get('format','png')
 if fmt not in('png','tif'):fail('Format must be png or tif.')
 if fmt=='tif':
  b=io.BytesIO();tifffile.imwrite(b,cv2.cvtColor(img,cv2.COLOR_BGR2RGB),photometric='rgb',resolution=(1e7/m['pixel'],1e7/m['pixel']) if m.get('pixel') else None,resolutionunit='CENTIMETER' if m.get('pixel') else None);return Response(b.getvalue(),media_type='image/tiff')
 return Response(cv2.imencode('.png',img)[1].tobytes(),media_type='image/png')
@app.post('/api/export/{kind}')
def export(kind:str,p:dict,req:Request):
 entries=p.get('entries',[]);out=io.BytesIO()
 if kind=='project':
  with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
   z.writestr('project.json',json.dumps(p))
   for n,f in files(req).items():z.writestr('originals/'+n,f.read_bytes())
   z.writestr('calibration.json',json.dumps(calibrations(req)))
  return Response(out.getvalue(),media_type='application/zip')
 if kind=='image':return image_copy(p,req)
 rows=[['Image','Measurement','Value','Uncertainty','Unit','Detail']];detail=[]
 for e in entries:
  for row in [e,*e.get('stats',[])]:rows.append([e['image'],row['name'],row['value'],row.get('u') or '',row['unit'],e.get('method','') if row is e else ''])
  for f in e.get('features',[]):
   for k,label in (('length','Length'),('width','Width'),('ler','Edge roughness 3σ'),('pitch','Pitch to next line')):
    if f.get(k) is not None:detail.append([e['image'],f"Feature {f['id']} {label}",f[k],f.get('u_pitch') if k=='pitch' else ('' if k=='ler' else f['u']),e.get('features_unit','nm'),f['kind']])
  for r in e.get('rows',[]):
   name=f"{r['layer']} shape {r['id']}"
   if r['status']!='matched':detail.append([e['image'],name,'','','',r['status']+(' with shape '+', '.join(map(str,r['merged_with'])) if r.get('merged_with') else '')]);continue
   for k in ('length','width'):detail.append([e['image'],f"{name} {k} measured",r[k],r['u'],'nm',f"design {r['design_'+k]} nm; difference {r['d_'+k]} nm"])
   if r.get('area') is not None:detail.append([e['image'],f"{name} area measured ({r.get('shape','')})",r['area'],r['u_area'],'nm²',f"design {r['design_area']} nm²"])
  for b in e.get('bridges',[]):detail.append([e['image'],f"Merged area between shapes {b['a']} and {b['b']}",b['area'],'','nm²',f"designed gap {b['gap']} nm, {round(b['fraction']*100)} % filled, at pixel ({b['cx']}, {b['cy']})"])
  for f in e.get('flags',[]):detail.append([e['image'],f"Anomaly {f['id']}: {f['type']}",f['size'],'','nm',f"{f['title']}; {f['size_label']}; at x {f['x_nm']} nm, y {f['y_nm']} nm; confidence {f['confidence']}; most probable cause: {f['causes'][0]['cause']} ({f['causes'][0]['likelihood']}, {f['causes'][0]['basis']})"])
  fit=e.get('fit') if e.get('kind')=='profile' else None
  for pa in (fit or {}).get('params',[]):detail.append([e['image'],f"{e['name']} {fit['model']} fit: {pa['name']}",round(pa['value'],4),'' if pa.get('u') is None else round(pa['u'],4),{'x':e.get('x_unit','px'),'y':'intensity'}.get(pa['unit'],pa['unit']),f"R² {fit['r2']:.4f}; band {e.get('width',1)} px; 1σ fit error"])
  for q in e.get('pitch',[]):detail.append([e['image'],f"{q['layer']} pitch {q['a']}-{q['b']} measured",q['measured'],q['u'],'nm',f"design {q['design']} nm; difference {q['delta']} nm"])
 if kind=='csv':
  s=io.StringIO();csv.writer(s).writerows(rows+detail);return Response(s.getvalue(),media_type='text/csv')
 if kind!='pdf':fail('Unknown export.')
 c=Canvas(out);c.setTitle('SEMLab analysis report')
 for n,f in files(req).items():
  if not n.lower().endswith(('.tif','.tiff')):continue
  a,v,m=load(req,n);c.setFont('Helvetica-Bold',18);c.drawString(40,795,'SEMLab | Analysis report');c.setFont('Helvetica',11);c.drawString(40,766,n);c.drawString(40,745,f"{m['width']} x {m['height']} px   |   {m['pixel'] or 'uncalibrated'} nm/px   |   {m['source']}")
  h=min(360,510*a.shape[0]/a.shape[1]);w=h*a.shape[1]/a.shape[0];c.drawImage(ImageReader(io.BytesIO(cv2.imencode('.png',v)[1].tobytes())),40,720-h,w,h);y=690-h
  for e in entries:
   if e['image']!=n:continue
   pts=e.get('points',[]);c.setStrokeColorRGB(.35,.8,.1)
   for q,r in zip(pts,pts[1:]):c.line(40+q[0]*w/a.shape[1],720-q[1]*h/a.shape[0],40+r[0]*w/a.shape[1],720-r[1]*h/a.shape[0])
  for row in rows[1:]:
   if row[0]!=n:continue
   if y<50:c.showPage();y=790
   c.drawString(40,y,f"{row[1]}: {row[2]}{' ± '+str(row[3]) if row[3]!='' else ''} {row[4]}"[:110]);y-=16
  c.showPage()
 c.save();return Response(out.getvalue(),media_type='application/pdf')
from fastapi.staticfiles import StaticFiles
class NoCacheStatic(StaticFiles):
 """Serve the UI with no-cache so a browser always revalidates after an upgrade."""
 async def get_response(self,path,scope):
  r=await super().get_response(path,scope);r.headers['Cache-Control']='no-cache';return r
app.mount('/',NoCacheStatic(directory=root.parent/'dist',html=True),name='ui')
