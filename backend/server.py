from core import *
import json,re,zipfile,importlib,os,tempfile,csv
import ezdxf
from ezdxf import units
from ezdxf.path import make_path
from compare import compare
from metrology import settings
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
def files(req):return {p.name:p for d in [root/'samples',store(req)] for p in d.iterdir() if p.is_file()}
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
def info(n,b):
 if n.lower().endswith(('.tif','.tiff')):return dict(name=n,kind='image',**decode(b)[2])
 if n.lower().endswith('.dxf'):
  l,u=drawing(b);return dict(name=n,kind='design',layers=list(l),default_layers=pattern_layers(l),shapes={k:len(v) for k,v in l.items()},nm_per_unit=u)
 ar=np.loadtxt(io.BytesIO(b),skiprows=3,ndmin=2)
 if ar.shape[1]!=2 or not np.isfinite(ar).all():fail('Expected a two-column profile.')
 return dict(name=n,kind='profile',x=(ar[:,0]*1e6).tolist(),y=ar[:,1].tolist())
@app.get('/api/files')
def catalog(req:Request):return [info(n,p.read_bytes()) for n,p in sorted(files(req).items())]
@app.get('/api/image')
def image(req:Request,name:str):
 return Response(cv2.imencode('.png',decode(raw(req,name))[1])[1].tobytes(),media_type='image/png')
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
    return {'state':state}
  put(req,file.filename,b);return {'ok':True}
 except HTTPException:raise
 except Exception as e:fail('Could not read file: '+str(e)[:160])
@app.post('/api/tool/{name}')
def tool(name:str,p:dict,req:Request):
 if name not in registry:fail('Unknown analysis tool.')
 a,v,m=decode(raw(req,p['image']))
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
 imgs=[(n,*decode(f.read_bytes())) for n,f in sorted(files(req).items()) if n.lower().endswith(('.tif','.tiff'))]
 if len(imgs)<2:fail('Import at least two images to compare.')
 return compare(imgs,settings(p),p.get('reference'))
@app.post('/api/export/{kind}')
def export(kind:str,p:dict,req:Request):
 entries=p.get('entries',[]);out=io.BytesIO()
 if kind=='project':
  with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
   z.writestr('project.json',json.dumps(p))
   for n,f in files(req).items():z.writestr('originals/'+n,f.read_bytes())
  return Response(out.getvalue(),media_type='application/zip')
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
  a,v,m=decode(f.read_bytes());c.setFont('Helvetica-Bold',18);c.drawString(40,795,'SEMLab | Analysis report');c.setFont('Helvetica',11);c.drawString(40,766,n);c.drawString(40,745,f"{m['width']} x {m['height']} px   |   {m['pixel'] or 'uncalibrated'} nm/px   |   {m['source']}")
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
