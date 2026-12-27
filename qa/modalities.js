const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME||undefined});
  try{
    const p=await browser.newPage({viewport:{width:1440,height:980}});
    p.setDefaultTimeout(15000);
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    const click=name=>p.getByRole('button',{name,exact:true}).click();
    await p.goto(process.env.URL||'http://127.0.0.1:8000');
    for(const [n,s,mode,value] of [['afm_step','AFM','afm',/Signed step: 12/],['tem_lattice','TEM','lattice',/spacing: 0\.2/],['tem_rings','TEM','saed',/ring d: 0\.2/]]){
      const file='z_'+n+'.tif';
      await p.locator('button.file',{hasText:file}).first().click();
      await p.getByRole('heading',{name:file}).waitFor();
      if(!await p.getByLabel('Analysis mode').isVisible())await p.keyboard.press('w');
      await click(s);
      await p.getByLabel('Analysis mode').selectOption(mode);
      await click('Use synthetic reference settings');
      if(s==='AFM')await p.getByLabel('I verified numerical heights and units').check();
      await click('Run analysis');
      await p.getByText('Measurement record',{exact:true}).waitFor();
      const text=await p.locator('article h3').first().innerText();
      console.log(mode,text);
      assert.match(text,value);
      const pending=p.waitForEvent('download');
      await click('Export raw plane + measurement (.nxs)');
      assert.equal(await (await pending).failure(),null);
      await p.keyboard.press('Escape');
    }
    assert.deepEqual(errors,[]);
  }finally{await browser.close();}
})();
