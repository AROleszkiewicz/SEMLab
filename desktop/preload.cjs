const {contextBridge,ipcRenderer}=require('electron');
let handler;
const pending=[];
ipcRenderer.on('open-image',(_,name)=>handler?handler(name):pending.push(name));
contextBridge.exposeInMainWorld('desktopImages',{listen:fn=>{
  handler=fn;
  for(const name of pending.splice(0))handler(name);
}});
