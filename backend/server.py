from core import *
import json,re,zipfile,time,importlib,os,tempfile,csv
import ezdxf
from ezdxf import units
from ezdxf.path import make_path
from compare import compare
import library
import lzw
import imports
import process
import eds_maps
import vendors
import workspace
import native
from metrology import settings,data_height
from fastapi import FastAPI,Request,UploadFile,File,Form
from fastapi.responses import Response
import report
app=FastAPI(title='Nanoveris Studio',version='2.1.0-beta.1')
registry={p.stem:importlib.import_module('plugins.'+p.stem).run for p in (Path(__file__).parent/'plugins').glob('*.py')}
root=Path(__file__).resolve().parent
def parse_users(spec):
 """'name:password, name2:password2' -> {name: password}. Names: letters, digits, . _ - ; passwords: any text without commas."""
 out={}
 for item in (x.strip() for x in spec.split(',')):
  if not item:continue
  name,sep,pw=item.partition(':')
  if not sep or not re.fullmatch(r'[A-Za-z0-9._-]{1,40}',name) or not pw:raise ValueError(f'Bad account entry {item.split(":")[0]!r}: use name:password.')
  if name in out:raise ValueError(f'Account {name} is listed twice.')
  out[name]=pw
 if not out:raise ValueError('No accounts given.')
 return out
def users():
 spec=os.environ.get('SEMLAB_USERS','').strip()
 return parse_users(spec) if spec else None
def sample_dir():
 """Read-only starter images: the owner's private samples/ when it holds files, otherwise the synthetic demo/ images."""
 p=root/'samples'
 return p if p.is_dir() and any(q.is_file() and not q.name.startswith('.') for q in p.iterdir()) else root/'demo'
def is_image(n,p):
 """A TIFF that holds one grayscale plane (stacks and colour TIFFs must be converted first)."""
 return n.lower().endswith(('.tif','.tiff')) and library.info(p)['kind']=='image'
def store(req):
 user=getattr(getattr(req,'state',None),'user',None)
 who=('user:'+user) if user else req.headers.get('x-visitor-id','local')   # with accounts, the login decides the workspace
 key=hashlib.sha256(who.encode()).hexdigest();d=Path(os.environ.get('SEMLAB_DATA',root))/'storage'/key;d.mkdir(parents=True,exist_ok=True);return d
import threading
audit_lock=threading.Lock()
def audit_digest(e):return hashlib.sha256(json.dumps({k:v for k,v in e.items() if k!='hash'},sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()
def audit_read(path):
 """Entries of the hash-chained analysis log, and the index of the first entry whose link fails (None when intact)."""
 rows=[];prev='0'*64;bad=None
 if path.exists():
  for i,line in enumerate(path.read_text(encoding='utf-8').splitlines()):
   try:e=json.loads(line)
   except ValueError:e={}
   if bad is None and (not isinstance(e,dict) or e.get('seq')!=i+1 or e.get('prev')!=prev or e.get('hash')!=audit_digest(e)):bad=i
   prev=e.get('hash','') if isinstance(e,dict) else '';rows.append(e)
 return rows,bad
def audit(req,event,**body):
 """Append one event to the workspace log. Each entry carries the hash of the one before it, so edits and deletions inside the file are detectable."""
 if getattr(req,'local_files',None) is not None:return None
 path=store(req)/'.audit.jsonl'
 with audit_lock:
  last=None
  if path.exists():
   with path.open('rb') as fh:
    fh.seek(max(0,path.stat().st_size-1_000_000));tail=fh.read().splitlines()
   if tail:
    try:last=json.loads(tail[-1])
    except ValueError:last={}
  e=dict(seq=(last or {}).get('seq',0)+1,utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),event=event,
   user=getattr(getattr(req,'state',None),'user',None) or 'local',software='Nanoveris Studio '+app.version,prev=(last or {}).get('hash','0'*64) if last is not None else '0'*64,**body)
  e['hash']=audit_digest(e)
  with path.open('a',encoding='utf-8') as fh:fh.write(json.dumps(e,separators=(',',':'),default=str)+'\n')
 return e
def files(req):
 if getattr(req,'local_files',None) is not None:return dict(req.local_files)   # command line: files of a folder
 d=store(req);hidden=set(workspace.library(d)['hidden'])
 out={p.name:p for p in sample_dir().iterdir() if p.is_file() and not p.name.startswith('.') and p.suffix!='.json' and p.name not in hidden}
 out.update({p.name:p for p in d.iterdir() if p.is_file() and not p.name.startswith('.')})
 return out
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
 from ezdxf.disassemble import recursive_decompose
 for i,e in enumerate(recursive_decompose(doc.modelspace())):
  if i>=200_000:fail('The drawing holds more than 200 000 shapes after opening its blocks.')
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
 if n.lower().endswith(('.tif','.tiff')):return dict(name=n,**library.info(p,sidecar(fs,n)))
 k=library.key(p)
 if k not in _described:_described[k]=info(n,p.read_bytes())
 return _described[k]
def valid_cal(v):
 """A calibration record {pixel, how} with a finite pixel size in range, or None."""
 if not isinstance(v,dict) or isinstance(v.get('pixel'),bool):return None
 try:px=float(v.get('pixel'))
 except (TypeError,ValueError):return None
 if not (np.isfinite(px) and 1e-4<=px<=1e7):return None
 out=dict(pixel=px,how=str(v.get('how') or 'set by user')[:120])
 try:u=float(v.get('u_rel'))
 except (TypeError,ValueError):u=None
 if u is not None and np.isfinite(u) and 0<=u<=.5:out['u_rel']=u          # relative standard uncertainty of the pixel size
 return out
def calibrations(req):
 if getattr(req,'local_files',None) is not None:return {}
 f=store(req)/'.calibration.json'
 try:d=json.loads(f.read_text()) if f.exists() else {}
 except (ValueError,OSError):return {}
 return {k:c for k,v in (d.items() if isinstance(d,dict) else []) if (c:=valid_cal(v))}
def calibrated(req,n,m):
 """Apply a manual pixel size set by the user (stored per workspace, never written into the original)."""
 c=calibrations(req).get(n)
 if not c:return m
 return {**m,'pixel':c['pixel'],'pixel_x':c['pixel'],'pixel_y':c['pixel'],'source':'Manual: '+c.get('how','set by user'),'note':None,'vendor_pixel':m.get('pixel'),'pixel_u_rel':c.get('u_rel')}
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
 if n.lower().endswith(('.tif','.tiff')):
  with tifffile.TiffFile(io.BytesIO(b)) as t:kd=imports.kind(t);first=t.pages[0]
  if kd=='colour' and max(first.shape)<=imports.SIDE and np.prod(first.shape[:2])<=imports.PLANE:
   with tifffile.TiffFile(io.BytesIO(b)) as t:kd='image' if imports.equal_channels(imports.channels_last(t.pages[0],t.pages[0].asarray())) is not None else kd
  if kd=='image':return dict(name=n,kind='image',**decode(b)[2])
  imports.frames(b,n,only=0);return dict(name=n,kind=kd)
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
 fs=files(req);d=store(req);lib=workspace.library(d);out=[]
 for n,p in sorted(fs.items()):
  e=describe(n,p,fs);e=calibrated(req,n,e) if e['kind'] in ('image','stack','colour') else e
  st=p.stat();m=workspace.meta(lib,n)
  out.append({**e,**m,'sample':p.parent!=d,'size':st.st_size,'imported':m['imported'] or time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(st.st_mtime))})
 return out
def companions(fs):
 return {n:(sc.name if (sc:=sidecar(fs,n)) else None) for n in fs if n.lower().endswith(('.tif','.tiff'))}
@app.post('/api/files/meta')
def files_meta(p:dict,req:Request):
 """Folder, tags, note and star for one or more files (workspace organisation only; files are not changed)."""
 return workspace.set_meta(store(req),p.get('names'),files(req),p)
@app.post('/api/files/rename')
def files_rename(p:dict,req:Request):
 fs=files(req);n=p.get('name')
 if not isinstance(n,str) or n not in fs:fail('File not found in this workspace.')
 sc=sidecar(fs,n) if n.lower().endswith(('.tif','.tiff')) else None
 cal=calibrations(req);moves=workspace.rename(store(req),n,p.get('new'),fs,sc.name if sc else None,cal)
 (store(req)/'.calibration.json').write_text(json.dumps(cal))
 return {'renamed':moves}
@app.post('/api/files/delete')
def files_delete(p:dict,req:Request):
 """Move workspace copies to the trash (samples are hidden). Restorable until the trash is emptied."""
 fs=files(req);d=store(req)
 workspace.trash(d,p.get('names'),fs,{n for n,q in fs.items() if q.parent!=d},companions(fs))
 return {'ok':True}
@app.get('/api/trash')
def trash_list(req:Request):return workspace.trashed(store(req))
@app.post('/api/trash/restore')
def trash_restore(p:dict,req:Request):return {'restored':workspace.restore(store(req),p.get('names'),files(req))}
@app.post('/api/trash/empty')
def trash_empty(p:dict,req:Request):return {'deleted':workspace.empty(store(req),p.get('names'))}
@app.get('/api/original')
def original(req:Request,name:str):
 """The stored original, byte for byte, as a download."""
 from urllib.parse import quote
 f=files(req).get(name)
 if not f:fail('File not found in this workspace.')
 safe=''.join(ch if ch.isascii() and ch.isprintable() and ch not in '"\\' else '_' for ch in name)
 return Response(f.read_bytes(),media_type='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="{safe}"; filename*=UTF-8\'\'{quote(name)}'})
@app.get('/api/project')
def project_get(req:Request):return workspace.project(store(req))
@app.post('/api/project')
def project_set(p:dict,req:Request):return workspace.set_project(store(req),p.get('name'))
@app.get('/api/levels')
def levels(req:Request,name:str):
 """Histogram (256 bins) and 0.5 / 99.5 % levels of the display image, instrument info bar excluded. For display only."""
 from metrology import data_height
 a,v,m=load(req,name);H=data_height(v);h=np.bincount(v[:H].ravel(),minlength=256)[:256];c=np.cumsum(h)/h.sum()
 return dict(hist=h.tolist(),lo=int(np.searchsorted(c,.005)),hi=int(np.searchsorted(c,.995)),data_height=H)
@app.post('/api/calibrate')
def calibrate(p:dict,req:Request):
 """Set (pixel > 0, nm per pixel) or clear (pixel null) a manual calibration for one image."""
 ns=p.get('images') if isinstance(p.get('images'),list) and p.get('images') else [p.get('image')];fs=files(req)
 if len(ns)>2000 or not all(isinstance(n,str) and n in fs and n.lower().endswith(('.tif','.tiff')) for n in ns):fail('Image not found in this workspace.')
 c=calibrations(req)
 for n in ns:
  if p.get('pixel') is None and p.get('scale') is None:c.pop(n,None);continue
  px=p.get('pixel')
  if p.get('scale') is not None:
   m=library.info(fs[n],sidecar(fs,n))
   try:px=float(p['scale'])*m['pixel']
   except (TypeError,ValueError):fail('A scale factor needs images with a pixel size in their file.')
  v=valid_cal(dict(pixel=px,how=p.get('how'),u_rel=p.get('u_rel')))
  if not v:fail('Pixel size must be a number between 0.0001 nm and 10 mm (in nm per pixel).')
  c[n]=v
 (store(req)/'.calibration.json').write_text(json.dumps(c))
 return {'ok':True,'n':len(ns)}
@app.get('/api/thumb')
def thumbnail(req:Request,name:str,size:int=160):
 fs=files(req);p=fs.get(name)
 if not p or not name.lower().endswith(('.tif','.tiff')):fail('File not found in this workspace.')
 return Response(library.thumb(p,None,max(32,min(512,size))),media_type='image/jpeg',headers={'Cache-Control':'private, max-age=86400'})
@app.get('/api/image')
def image(req:Request,name:str):
 return Response(cv2.imencode('.png',load(req,name)[1])[1].tobytes(),media_type='image/png',headers={'Cache-Control':'private, max-age=3600'})
@app.get('/api/frame')
def frame(req:Request,name:str,i:int=0):
 """One frame of a stack, or a colour picture, as a PNG for browsing. Contrast is scaled per frame unless the data are 8 bit."""
 f=files(req).get(name)
 if not f:fail('File not found in this workspace.')
 try:a=imports.frames(f.read_bytes(),name,only=i if name.lower().endswith(('.tif','.tiff')) else None)[0]
 except ValueError as e:fail(str(e))
 return Response(cv2.imencode('.png',process.view8(a))[1].tobytes(),media_type='image/png',headers={'Cache-Control':'private, max-age=3600'})
def new_name(req,stem,want=None):
 """A free .tif name in the workspace: the requested one, or stem, stem-2, stem-3 …"""
 fs=files(req)
 if want:
  n=str(want).strip();n=n if n.lower().endswith(('.tif','.tiff')) else n+'.tif'
  if n in fs:fail('A file named '+n+' already exists.')
  return n
 stem=stem[:150]
 return next(n for k in range(1,10000) if (n:=stem+(f'-{k}' if k>1 else '')+'.tif') not in fs)
def data_region(req,n):
 """Native pixels above the info bar, white = high, with the image's metadata."""
 a,v,m=load(req,n);H=len(v) if m.get('vendor')=='SEMLab (derived)' else data_height(v);a=a[:H]
 if a.dtype.kind=='b':a=a.astype(np.uint8)*255
 with tifffile.TiffFile(files(req)[n]) as t:white0=t.pages[0].photometric.name=='MINISWHITE'
 if white0:a=np.iinfo(a.dtype).max-a if a.dtype.kind=='u' else a.max()+a.min()-a
 return a,m
def folder_of(req,n):return workspace.meta(workspace.library(store(req)),n)['folder']
@app.post('/api/series')
def series_analysis(p:dict,req:Request):
 import series
 n=p.get('name')
 if not isinstance(n,str) or not n.lower().endswith(('.tif','.tiff')) or n not in files(req):fail('Choose a TIFF stack.')
 path=files(req)[n]
 with tifffile.TiffFile(path) as t:
  pages=imports.pages(t)
  if len(pages)!=len(t.pages):fail('Export one uniform series first.')
  r,net=series.reduce_pages(pages,p)
 with path.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
 r['provenance']=dict(software='Nanoveris Studio '+app.version,sha256=digest,params=p)
 if net is not None:
  out=new_name(req,Path(n).stem+'_net')
  log=[dict(do='spectrum',name='Sideband-subtracted counts',**{k:p[k] for k in ('start','step','peak','half')})]
  put(req,out,process.tiff(net.astype(np.float32),None,{},[dict(name=n,sha256=digest)],log),folder_of(req,n))
  r['output']=out
 return r
@app.post('/api/volume')
def volume(p:dict,req:Request):
 """Measure either a time sequence or a serial section stack, never infer the axis."""
 import volumes
 n=p.get('name')
 if not isinstance(n,str) or not n.lower().endswith(('.tif','.tiff')):fail('Choose a TIFF stack.')
 b=raw(req,n)
 try:
  with tifffile.TiffFile(io.BytesIO(b)) as t:
   if sum(int(np.prod(q.shape)) for q in imports.pages(t))>16000000:fail('Maximum 16 million samples for stack measurements.')
  return volumes.analyse(imports.frames(b,n,p.get('channel','luma')),float(p['threshold']),p.get('time') is True,p.get('aligned') is True,p.get('z_ratio'))
 except (TypeError,KeyError,ValueError,cv2.error) as e:fail(str(e))
@app.post('/api/mosaic')
def mosaic(p:dict,req:Request):
 """Stitch two measured planes to a new floating-point TIFF."""
 import volumes
 names=[p.get('image'),p.get('reference')]
 if not all(isinstance(n,str) for n in names) or names[0]==names[1]:fail('Select two different images.')
 a,m=data_region(req,names[0]);b,t=data_region(req,names[1])
 if not np.isclose(m.get('pixel') or 0,t.get('pixel') or 0):fail('Match pixel sizes first.')
 try:x,d=volumes.mosaic(a,b,float(p.get('overlap',25)),p.get('vertical') is True)
 except (ValueError,TypeError) as e:fail(str(e))
 out=new_name(req,Path(names[0]).stem+'_mosaic')
 parents=[dict(name=n,sha256=q['sha256']) for n,q in zip(names,[m,t])]
 put(req,out,process.tiff(x,m.get('pixel'),m,parents,[dict(do='mosaic',name='Tile blend',**d)]),folder_of(req,names[0]))
 return dict(name=out,**d)
@app.post('/api/convert')
def convert(p:dict,req:Request):
 """Make a grayscale image from a stack (projection or one frame) or a colour picture. The original stays as it is."""
 n=p.get('name');f=files(req).get(n) if isinstance(n,str) else None
 if not f:fail('File not found in this workspace.')
 try:
  op=p.get('op') or 'mean';b=f.read_bytes();ch=p.get('channel') or 'luma'
  st=imports.frames(b,n,ch);op=op if len(st)>1 else 'frame'
  a,d=imports.project(st,op,int(p.get('frame') or 0),p.get('first'),p.get('last'),p.get('aligned') is True)
 except (TypeError,ValueError) as e:fail(str(e) or 'Invalid conversion settings.')
 if a.shape[0]*a.shape[1]>process.MAX_PIXELS:fail('The result is larger than 4096 × 4096 pixels (16.8 megapixels).')
 if op in('mean','median','max','min') and st.dtype.kind in 'ui' and op!='mean' and not d.get('aligned'):a=np.rint(a).astype(st.dtype)
 fs=files(req);m=calibrated(req,n,library.info(f,sidecar(fs,n))) if n.lower().endswith(('.tif','.tiff')) else {}
 log=[dict(do='convert',name='Stack '+imports.OPS[op] if len(st)>1 else 'Grayscale conversion',**({k:v for k,v in d.items() if k!='op'} if len(st)>1 else {'channel':ch}))]
 out=new_name(req,Path(n).stem+'_'+(f'frame{d["frame"]}' if op=='frame' and len(st)>1 else op if len(st)>1 else 'gray'),p.get('new_name'))
 put(req,out,process.tiff(a,m.get('pixel'),m,[dict(name=n,sha256=hashlib.sha256(b).hexdigest())],log),folder_of(req,n))
 return dict(name=out,shifts=d.get('shifts'))
@app.post('/api/derive')
def derive(p:dict,req:Request):
 """Run processing steps on one or more images. preview: return a PNG only; otherwise save each result as a new image."""
 ns=p.get('images') if isinstance(p.get('images'),list) else [p.get('image')];fs=files(req)
 if not ns or len(ns)>500 or not all(isinstance(n,str) and n in fs and is_image(n,fs[n]) for n in ns):fail('Choose an image.')
 parents={}
 def other(n,full=False):
  if not isinstance(n,str) or n not in fs or not is_image(n,fs[n]):fail('The second image is not in the workspace.')
  b,m=data_region(req,n);parents[n]=m['sha256']
  return (b,process.view8(b),m) if full else (b,m.get('pixel'),m['sha256'])
 made,errors=[],[]
 for n in ns:
  parents.clear();parents[n]=None
  try:
   a,m=data_region(req,n);parents[n]=m['sha256']
   try:r,px,log=process.apply(a,m.get('pixel'),p.get('steps'),other)
   except (TypeError,ValueError,KeyError) as e:fail('Processing failed: '+str(e)[:160])
   if p.get('preview') is True:
    lo,hi=(0,255) if r.dtype==np.uint8 else np.percentile(r,[.5,99.5])
    v=r if r.dtype==np.uint8 else np.clip((r-lo)/max(hi-lo,1e-12)*255,0,255).astype(np.uint8)
    return dict(preview=png(v),width=r.shape[1],height=r.shape[0],pixel=px,dtype=str(r.dtype),processing=process.text(log),steps=log)
   out=new_name(req,Path(n).stem+'_'+(log[0]['do'] if len(log)==1 else 'processed'),p.get('new_name') if len(ns)==1 else None)
   put(req,out,process.tiff(r,px,m,[dict(name=k,sha256=h) for k,h in parents.items()],log),folder_of(req,n));made.append(out)
  except HTTPException as e:
   if len(ns)==1:raise
   errors.append(dict(image=n,error=str(e.detail)))
 return dict(names=made,errors=errors)
def put(req,n,b,fold=None):
 if Path(n).name!=n or len(n)>180 or n.startswith('.') or not n:fail('Invalid filename.')
 info(n,b);old=files(req).get(n)
 if old and old.read_bytes()!=b:fail('A different original already has that name. Rename the incoming file.')
 if not old:
  p=store(req)/n
  with p.open('xb') as f:f.write(b)
  p.chmod(0o444)
 if (store(req)/n).exists():workspace.stamp_import(store(req),n,fold)   # imported copies only (samples are read-only)
PICTURES=('overlay','spectrum','illustration','preview','xz','yz')
def embedded_only(state):
 """An imported project may show only pictures that are embedded in it. A picture address that points elsewhere is dropped,
 so that opening a project file from somebody else can never make the page fetch from an address of its author's choosing.
 Only the fields of an entry that are shown as pictures are touched: a parameter of the same name (a pasted spectrum) is not."""
 for e in state['entries']:
  if isinstance(e,dict):
   for k in PICTURES:
    if isinstance(e.get(k),str) and not e[k].startswith('data:image/'):e[k]=None
 return state
@app.post('/api/import')
def upload(req:Request,file:UploadFile=File(...),folder:str|None=Form(None)):
 b=file.file.read(MAX_UPLOAD+1)
 if len(b)>MAX_UPLOAD:fail(f'Maximum upload: {MAX_UPLOAD//1_000_000} MB per file.')
 try:
  if file.filename.lower().endswith('.semlab'):
   with zipfile.ZipFile(io.BytesIO(b)) as z:
    if len(z.infolist())>128 or sum(i.file_size for i in z.infolist())>600_000_000:fail('Project exceeds import limit.')
    state=json.loads(z.read('project.json'))
    if state.get('version')!=1 or not isinstance(state.get('entries'),list):fail('Unknown project version.')
    for obj in z.infolist():
     if obj.filename.startswith('originals/'):put(req,obj.filename[10:],z.read(obj))
    if 'workspace.json' in z.namelist():
     try:ws=json.loads(z.read('workspace.json'))
     except ValueError:ws={}
     if isinstance(ws,dict):
      fs=files(req);fm=ws.get('files') if isinstance(ws.get('files'),dict) else {}
      for k,m in fm.items():
       if k in fs and isinstance(m,dict):
        try:workspace.set_meta(store(req),[k],fs,{x:m.get(x) for x in ('folder','tags','note','starred')})
        except HTTPException:pass
      if isinstance(ws.get('name'),str) and ws['name'].strip():
       try:workspace.set_project(store(req),ws['name'])
       except HTTPException:pass
    if 'calibration.json' in z.namelist():
     try:inc=json.loads(z.read('calibration.json'))
     except ValueError:inc={}
     c=calibrations(req);c.update({k:v for k,raw_ in (inc.items() if isinstance(inc,dict) else []) if isinstance(k,str) and (v:=valid_cal(raw_))})
     (store(req)/'.calibration.json').write_text(json.dumps(c))
    return {'state':embedded_only(state)}
  if native.reader(file.filename):
   # Native microscope files become calibrated TIFFs. The source file is named and hashed in each one, not kept.
   # A numbered Nanoscope extension (.001) is part of the name: scans of one sample must not collide.
   planes=native.planes(file.filename,b);numbered=re.fullmatch(r'\.\d{3}',Path(file.filename).suffix)
   stem=(file.filename.replace('.','_') if numbered else Path(file.filename).stem)[:120];sha=hashlib.sha256(b).hexdigest();made=[];binned=0
   for pl in planes:
    title=re.sub(r'[^\w .+-]','_',str(pl['title']))[:40].strip() or 'channel';k=pl['binned'];binned=max(binned,k)
    n=stem+('' if len(planes)==1 else ' - '+title)+('' if k==1 else f'_bin{k}')+'.tif'
    a=pl['data'];a=np.ascontiguousarray(a if a.dtype in (np.uint8,np.uint16) else a.astype(np.float32))
    if not np.isfinite(a).all():fail('The native file holds undefined values.')
    dx,dy=pl['dx_nm'],pl['dy_nm'];square=bool(dx and dy and abs(dx-dy)<=1e-3*dx)
    log=[dict(do='import',name='Native import',file=file.filename,channel=pl['title'],x_per_px=pl['axis_scale'][0],y_per_px=pl['axis_scale'][1],
     axis_unit=pl['axis_units'][0] or 'none',value_unit=pl['z_unit'] or 'not recorded',sha256=sha)]+([dict(do='bin',name='Bin pixels',factor=k)] if k>1 else [])
    put(req,n,process.tiff(a,dx if square and 1e-4<=dx<=1e7 else None,dict(source='File header of '+file.filename,**pl['meta']),[dict(name=file.filename,sha256=sha)],log),folder)
    made.append(n)
   audit(req,'import',file=file.filename,sha256=sha,created=made,binned=binned)
   return {'ok':True,'created':made,'note':f'larger than 4096 × 4096 pixels, so {binned} × {binned} pixel blocks were averaged and the pixel size multiplied by {binned}' if binned>1 else None}
  put(req,file.filename,b,folder);return {'ok':True}
 except HTTPException:raise
 except Exception as e:fail(lzw.unreadable(e))
@app.post('/api/export/nexus')
def export_nexus(p:dict,req:Request):
 import exchange
 from plugins.afm import surface
 name=p.get('tool')
 if name not in ('afm','lattice','saed','stereo','powders','fractions','spectrum','lines','colloids','assembly','phases','terraces','domains','transport'):fail('Choose a supported measurement.')
 q=p.get('params')
 if not isinstance(q,dict):fail('Measurement parameters required.')
 params=dict(q,image=p.get('image'))
 r=run_tool(name,params,req)
 if p.get('inputs')!=r['provenance']['inputs']:fail('The input files changed. Run the measurement again.')
 a=load(req,params['image'])[0]
 return Response(exchange.nexus(a,r,surface(a,params) if name=='afm' else None),media_type='application/x-hdf5')
@app.post('/api/v1/tool/{name}')
@app.post('/api/tool/{name}')
def tool(name:str,p:dict,req:Request):return run_tool(name,p,req)
SUMMARY=('cd','ler_left','ler_right','area_fraction','coherency','response','dx','dy','rms','regions','density','nn_mean','sd','threshold','angle','confidence','period','n','skipped','mean','perimeter','verdict','G_intercept','G_planimetric','scale','pixel_new','u_rel')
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
def budget(r,m,terms=None):
 """Combine a length result's own uncertainty with the relative uncertainty of the pixel size, when that is known."""
 ur=m.get('pixel_u_rel')
 if not isinstance(r,dict) or r.get('unit') not in ('nm','µm'):return r
 if str(r.get('kind','')).startswith('afm_') or r.get('kind') in ('lattice','saed','stereo'):return r
 terms=terms if isinstance(terms,dict) else {}
 if ur is None and not terms:return r
 x,u=r.get('value'),r.get('u')
 if not isinstance(x,(int,float)) or r.get('kind')=='calcheck':return r
 known=ur is not None
 if not known:ur=float(terms.get('cal_pct',0))/100
 if not 0<=ur<=.5:fail('Calibration uncertainty must be 0 to 50%.')
 cal=abs(x)*ur;meas=u if isinstance(u,(int,float)) else None
 extra={k:float(terms[k])/(1000 if r['unit']=='µm' else 1) for k in ('edge','quality','other') if k in terms}
 if any(not 0<=v<=1e9 for v in extra.values()):fail('Use nonnegative finite uncertainty terms.')
 parts={'measurement':meas or 0,'calibration':cal,**extra}
 c=float(np.linalg.norm(list(parts.values())))
 r['budget']=dict(measurement=meas,calibration=round(cal,5),combined=round(c,5),expanded=round(2*c,5),unit=r['unit'],
  extra=extra,note=('' if meas is not None else 'No repeatability estimate. ')+('' if known else 'Calibration contribution uses the user default, zero if omitted. ')+
  ('Largest term: '+max(parts,key=parts.get)+'. ' if c else '')+'Independent terms in quadrature. User terms are estimates, not automatically measured. Omitted effects are not covered.')
 return r
def run_tool(name,p,req):
 if name not in registry:fail('Unknown analysis tool.')
 if not isinstance(p.get('image'),str):fail('Choose an image.')
 p={k:v for k,v in p.items() if not k.startswith('_')}
 original=dict(p)
 a,v,m=load(req,p['image'])
 inputs={p['image']:m.get('sha256')}
 if name in ('powders','fractions','quadrants','colloids'):
  ns=p.get('fields',[])
  if not isinstance(ns,list) or len(ns)>24 or not all(isinstance(n,str) for n in ns) or len(set(ns))!=len(ns):fail('Choose up to 24 distinct additional fields.')
  p['_fields']=[]
  size=a.size
  for n in ns:
   if n==p['image']:continue
   x=load(req,n);size+=x[0].size
   if size>12*imports.PLANE:fail('Use at most 200 million pixels across all fields (twelve 4096 × 4096 frames). The campaign tool has no such limit.')
   inputs[n]=x[2].get('sha256')
   p['_fields'].append((n,x))
 if p.get('reference'):
  if not isinstance(p['reference'],str) or p['reference'] not in files(req):fail('The reference image is not in the workspace.')
  p['_ref']=load(req,p['reference'])
  inputs[p['reference']]=p['_ref'][2].get('sha256')
 if p.get('maps') is not None:
  sp=p['maps'] if isinstance(p['maps'],list) else []
  p['_maps']=[(s['name'],map_array(req,s['name'])) for s in sp[:8] if isinstance(s,dict) and isinstance(s.get('name'),str) and s['name'] in files(req)]
  for n,_ in p['_maps']:inputs[n]=hashlib.sha256(raw(req,n)).hexdigest()
 if p.get('design'):
  l,u=drawing(raw(req,p['design']));chosen=[n for n in (p.get('layers') or pattern_layers(l)) if n in l]
  if not chosen or not u:fail('Select at least one DXF layer with closed shapes and declared drawing units.')
  p['polys']=[q for n in chosen for q in l[n]];p['poly_layers']=[n for n in chosen for q in l[n]];p['nm_per_unit']=u
  p['dose_layers']=sorted([n for n in l if re.fullmatch(r'Layer_\d+',n)],key=lambda n:int(n.split('_')[1]))
  inputs[p['design']]=hashlib.sha256(raw(req,p['design'])).hexdigest()
 try:
  r=budget(registry[name](a,v,m,p),m,p.get('uncertainty'))
  processing=m.get('derived',{}).get('processing')
  if processing:
   r['method']=(r.get('method') or '')+' Derived image: '+processing
  if 'spectrum' in original:original['spectrum']=hashlib.sha256(str(original['spectrum']).encode()).hexdigest()
  r['provenance']=dict(software='Nanoveris Studio '+app.version,plugin=name,inputs=inputs,params=original,
   pixel_nm=m.get('pixel'),calibration=m.get('source'),utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
   user=getattr(getattr(req,'state',None),'user',None) or 'local')
  body=json.dumps(original,sort_keys=True,default=str)
  logged=audit(req,'analysis',tool=name,image=p['image'],inputs=inputs,params=original if len(body)<=100000 else None,params_sha256=hashlib.sha256(body.encode()).hexdigest(),
   result=dict(name=r.get('name'),value=r.get('value'),unit=r.get('unit')),pixel_nm=m.get('pixel'),calibration=m.get('source'))
  if logged:r['provenance']['audit']=dict(seq=logged['seq'],hash=logged['hash'])
  return r
 except (TypeError,ValueError,KeyError,cv2.error) as e:fail(str(e))
@app.get('/api/audit')
def audit_view(req:Request,export:bool=False):
 """The append-only analysis log of this workspace with a check of its hash chain."""
 path=store(req)/'.audit.jsonl'
 if export:return Response(path.read_bytes() if path.exists() else b'',media_type='application/x-ndjson',headers={'Content-Disposition':'attachment; filename="nanoveris-audit.jsonl"'})
 rows,bad=audit_read(path)
 return dict(count=len(rows),intact=bad is None,first_broken=None if bad is None else bad+1,entries=[{k:v for k,v in e.items() if k!='params'} for e in rows[-200:] if isinstance(e,dict)])
@app.post('/api/fit')
def fit_series(p:dict):
 """Fit a model to any x/y series, e.g. an imported reference profile."""
 from plugins.profile import fit
 x,y=p.get('x'),p.get('y')
 if not isinstance(x,list) or not isinstance(y,list) or len(x)!=len(y) or len(x)<4:fail('Send x and y lists of equal length.')
 try:x,y=[float(q) for q in x],[float(q) for q in y]
 except (TypeError,ValueError):fail('x and y must be numbers.')
 return fit(p.get('model','gaussian'),x,y,*(p.get('range') or [None,None]),polarity=p.get('polarity','bright'))
@app.post('/api/compare')
def comparison(p:dict,req:Request):
 fs=files(req);imgs=[(n,*load(req,n)) for n,f in sorted(fs.items()) if is_image(n,f)]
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
 if kind in ('project','crate'):
  with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
   z.writestr('project.json',json.dumps(p))
   for n,f in files(req).items():z.writestr('originals/'+n,f.read_bytes())
   z.writestr('calibration.json',json.dumps(calibrations(req)))
   lib=workspace.library(store(req));z.writestr('workspace.json',json.dumps(dict(name=workspace.project(store(req))['name'],files={n:workspace.meta(lib,n) for n in files(req)}),ensure_ascii=False))
   if kind=='crate':
    from urllib.parse import quote
    from datetime import date
    z.writestr('report.pdf',export('pdf',p,req).body)
    z.writestr('results.csv',export('csv',p,req).body)
    z.writestr('provenance.json',json.dumps([e['provenance'] for e in entries if isinstance(e,dict) and e.get('provenance')]))
    parts=[{'@id':quote(n),'@type':'File','name':n} for n in z.namelist()]
    graph=[{'@id':'ro-crate-metadata.json','@type':'CreativeWork','about':{'@id':'./'},'conformsTo':{'@id':'https://w3id.org/ro/crate/1.1'}},
           {'@id':'./','@type':'Dataset','name':workspace.project(store(req))['name'],'datePublished':date.today().isoformat(),
            'description':'Local Nanoveris Studio image analysis project','license':'No licence granted by this export','hasPart':[{'@id':q['@id']} for q in parts]},*parts]
    z.writestr('ro-crate-metadata.json',json.dumps({'@context':'https://w3id.org/ro/crate/1.1/context','@graph':graph}))
  return Response(out.getvalue(),media_type='application/zip')
 if kind=='image':return image_copy(p,req)
 if kind=='csv':
  s=io.StringIO();csv.writer(s).writerows(report.csv_rows(entries if isinstance(entries,list) else [],series=p.get('series') is True));return Response(s.getvalue(),media_type='text/csv')
 if kind!='pdf':fail('Unknown export.')
 ims=[n for n,f in files(req).items() if is_image(n,f)]
 def picture(n,ents):
  paths=[{k:v for k,v in e.items() if k!='overlay'} for e in ents]   # measurement paths and labels, not mask layers
  try:return image_copy({'image':n,'entries':paths,'crop_bar':True},req).body
  except HTTPException:return None
 return Response(report.pdf(entries if isinstance(entries,list) else [],ims,picture,lambda n:load(req,n)[2]),media_type='application/pdf')
from fastapi.staticfiles import StaticFiles
class NoCacheStatic(StaticFiles):
 """Serve the UI with no-cache so a browser always revalidates after an upgrade."""
 async def get_response(self,path,scope):
  r=await super().get_response(path,scope);r.headers['Cache-Control']='no-cache';return r
MAX_UPLOAD=300_000_000
LOCAL_HOSTS={'127.0.0.1','localhost','::1','testserver'}
@app.middleware('http')
async def same_origin(request,call_next):
 """Only this computer's browser tabs of SEMLab itself may use the API.
 Host check (desktop mode) blocks DNS-rebinding pages; Origin check blocks other sites from writing (deleting, uploading)."""
 from urllib.parse import urlsplit
 desktop=os.environ.get('SEMLAB_DESKTOP_KEY')
 if desktop and request.headers.get('x-semlab-desktop')!=desktop:return Response('Open this workspace in Nanoveris Studio Desktop.',status_code=403)
 host=request.headers.get('host','')
 name=urlsplit('//'+host).hostname or ''
 extra={h.strip() for h in os.environ.get('SEMLAB_ALLOWED_HOSTS','').split(',') if h.strip()}
 if not users() and name not in LOCAL_HOSTS|extra:return Response('Nanoveris Studio only answers requests for this computer (127.0.0.1 or localhost).',status_code=403)
 if request.method not in ('GET','HEAD','OPTIONS'):
  o=request.headers.get('origin')
  if o is not None and (o=='null' or urlsplit(o).netloc!=host):return Response('Cross-site request refused.',status_code=403)
 return await call_next(request)
@app.middleware('http')
async def accounts(request,call_next):
 """Lab-server mode: when SEMLAB_USERS is set, every request needs HTTP Basic sign-in and gets that user's workspace."""
 us=users()
 if us:
  import base64,hmac
  h=request.headers.get('authorization','');ok=None
  if h.lower().startswith('basic '):
   try:u,_,pw=base64.b64decode(h[6:]).decode('utf-8').partition(':')
   except Exception:u=pw=''
   if u in us and hmac.compare_digest(us[u].encode(),pw.encode()):ok=u
  if not ok:return Response('Sign in to Nanoveris Studio.',status_code=401,headers={'WWW-Authenticate':'Basic realm="Nanoveris Studio", charset="UTF-8"'})
  request.state.user=ok
 return await call_next(request)
app.mount('/',NoCacheStatic(directory=root.parent/'dist',html=True),name='ui')
