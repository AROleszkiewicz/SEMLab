const {app,BrowserWindow,Menu,dialog,session}=require('electron');
const {spawn}=require('node:child_process');
const path=require('node:path');
const fs=require('node:fs');
const {randomBytes}=require('node:crypto');
const {createInterface}=require('node:readline');
const {autoUpdater}=require('electron-updater');
const smoke=process.env.SEMLAB_INSTALL_TEST==='1';
// Workspace folder: "Nanoveris Studio" under the roaming application data. An installation made under the earlier name keeps its folder,
// recognised by the startup log that every launch writes there.
const roaming=app.getPath('appData');
const legacy=path.join(roaming,'SEMLab');
const home=fs.existsSync(path.join(legacy,'startup.log'))?legacy:path.join(roaming,'Nanoveris Studio');
fs.mkdirSync(home,{recursive:true});
app.setPath('userData',home);
const NATIVE=['tif','tiff','dm3','dm4','ser','emd','mrc','gwy','spm','ibw'];
const key=randomBytes(32).toString('hex');
let win,backend,origin,ready=false,closing=false,checking=false;
const queue=[];
function problem(message){
  if(smoke){console.error(message);app.exit(1);return;}
  dialog.showErrorBox('Nanoveris Studio',String(message));
}
function enqueue(argv){
  for(const f of argv) if(path.isAbsolute(f)&&(NATIVE.includes(path.extname(f).slice(1).toLowerCase())||/\.\d{3}$/.test(f))) queue.push(f);
  if(ready) drain();
}
let importing=false;
async function drain(){
  if(importing)return;
  importing=true;
  try{
    while(queue.length){
      const f=queue.shift();
      try{
        if(fs.statSync(f).size>300000000)throw Error('Select a file below 300 MB.');
        const body=new FormData();
        body.append('file',await fs.openAsBlob(f),path.basename(f));
        const res=await fetch(origin+'/api/import',{method:'POST',headers:{'X-SEMLab-Desktop':key},body,redirect:'error'});
        const out=await res.json();
        if(!res.ok)throw Error(out.detail);
        // A native microscope file is stored as one calibrated TIFF per channel: show the first.
        win.webContents.send('open-image',out.created?.[0]||path.basename(f));
      }catch(e){problem(e.message);}
    }
  }finally{importing=false;}
}
async function update(manual){
  if(checking)return;
  checking=true;
  try{
    autoUpdater.autoDownload=false;
    autoUpdater.autoInstallOnAppQuit=false;
    autoUpdater.allowPrerelease=false;
    const result=await autoUpdater.checkForUpdates();
    if(!result?.isUpdateAvailable){
      if(manual)await dialog.showMessageBox(win,{message:'No newer compatible stable installer found.'});
      return;
    }
    const answer=await dialog.showMessageBox(win,{message:'Download Nanoveris Studio '+result.updateInfo.version+' from GitHub?',buttons:['Download','Later'],cancelId:1});
    if(answer.response)return;
    await autoUpdater.downloadUpdate();
    const restart=await dialog.showMessageBox(win,{message:'Save your project before restarting.',buttons:['Restart and install','Cancel'],defaultId:1,cancelId:1});
    if(!restart.response)autoUpdater.quitAndInstall();
  }catch(e){if(manual)problem('Update unavailable. Check your connection and the published GitHub releases.');}
  finally{checking=false;}
}
async function launch(){
  const data=app.getPath('userData');
  const opt=path.join(data,'check-updates');
  const base=path.join(process.resourcesPath,'runtime');
  const cwd=path.join(base,'app','backend');
  const log=fs.openSync(path.join(data,'startup.log'),'w');
  backend=spawn(path.join(base,'python','python.exe'),['-I','-u','launch.py','--no-browser','--port','18470'],{
    cwd,windowsHide:true,stdio:['ignore','pipe',log],
    env:{...process.env,SEMLAB_USERS:'',SEMLAB_DATA:data,SEMLAB_DESKTOP_KEY:key}
  });
  backend.on('exit',()=>{if(!closing){problem('Analysis engine stopped. See '+path.join(data,'startup.log'));app.quit();}});
  origin=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('Analysis engine timed out. See startup.log in '+data)),90000);
    backend.once('error',reject);
    createInterface({input:backend.stdout}).on('line',s=>{
      const m=s.match(/^(?:SEMLab|Nanoveris Studio) is ready\. Open (http:\/\/127\.0\.0\.1:\d+)\/$/);
      if(m){clearTimeout(timer);resolve(m[1]);}
    });
  });
  session.defaultSession.webRequest.onBeforeSendHeaders((d,done)=>{
    if(new URL(d.url).origin===origin)d.requestHeaders['X-SEMLab-Desktop']=key;
    done({requestHeaders:d.requestHeaders});
  });
  session.defaultSession.setPermissionRequestHandler((_w,_p,cb)=>cb(false));
  win=new BrowserWindow({width:1440,height:940,minWidth:940,minHeight:650,title:'Nanoveris Studio',show:false,
    webPreferences:{sandbox:true,contextIsolation:true,nodeIntegration:false,preload:path.join(__dirname,'preload.cjs')}});
  win.webContents.setWindowOpenHandler(()=>({action:'deny'}));
  win.webContents.on('will-navigate',(e,url)=>{if(new URL(url).origin!==origin)e.preventDefault();});
  const open=async()=>enqueue((await dialog.showOpenDialog(win,{properties:['openFile','multiSelections'],filters:[{name:'Microscopy images',extensions:NATIVE},{name:'All files (numbered Nanoscope scans)',extensions:['*']}]})).filePaths);
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    {label:'File',submenu:[{label:'Open images…',accelerator:'Ctrl+O',click:open},{role:'quit'}]},
    {role:'editMenu'},{label:'View',submenu:[{role:'resetZoom'},{role:'zoomIn'},{role:'zoomOut'},{role:'togglefullscreen'}]},
    {label:'Help',submenu:[{label:'Check for updates',click:()=>update(true)},
      {label:'Check GitHub automatically at startup',type:'checkbox',checked:fs.existsSync(opt),click:item=>item.checked?fs.writeFileSync(opt,'yes'):fs.rmSync(opt,{force:true})},
      {label:'About Nanoveris Studio',click:()=>dialog.showMessageBox(win,{message:'Nanoveris Studio '+app.getVersion(),detail:'Research preview. Verify results against independent standards.\nWorkspace: '+data})}]}
  ]));
  await win.loadURL(origin+'/');
  win.show();
  ready=true;
  await drain();
  if(smoke){
    for(let i=0;i<100;i++){
      if(await win.webContents.executeJavaScript("Array.from(document.querySelectorAll('h1,h2,h3')).some(h=>h.textContent.includes('Installer test.tif'))")){
        const result=await win.webContents.executeJavaScript("fetch('/api/tool/powders',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({image:'Installer test.tif'})}).then(r=>r.json())");
        if(result.value!==160)throw Error('Incorrect particle measurement');
        fs.writeFileSync(path.join(data,'installer-test.txt'),'160');
        app.quit();return;
      }
      await new Promise(r=>setTimeout(r,300));
    }
    throw Error('Desktop TIFF did not open');
  }
  if(fs.existsSync(opt))update(false);
}
if(!app.requestSingleInstanceLock())app.quit();
else{
  enqueue(process.argv.slice(1));
  app.on('second-instance',(_e,args)=>{enqueue(args.slice(1));if(win){win.restore();win.focus();}});
  app.on('window-all-closed',()=>app.quit());
  app.on('will-quit',()=>{closing=true;backend?.kill();});
  app.whenReady().then(launch).catch(e=>{problem(e.stack);app.quit();});
}
