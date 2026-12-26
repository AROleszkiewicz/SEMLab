const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME||undefined});
  try{
    const p=await browser.newPage({viewport:{width:1500,height:1020}});
    p.setDefaultTimeout(18000);
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    const click=name=>p.getByRole('button',{name,exact:true}).click();
    const shot=async name=>{
      await p.mouse.move(1,1);
      if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+'/Nanoveris-'+name+'.png'});
    };
    const open=async name=>{
      await p.locator('button.file',{hasText:name}).first().click();
      await p.getByRole('heading',{name}).waitFor();
    };
    await p.goto(process.env.URL||'http://127.0.0.1:8000');
    await open('TEM_colloids_01.tif');
    await click('TEM');
    await p.getByLabel('Synthesis ID').fill('Synthetic reference 01');
    await p.getByText('Additional fields (0)').click();
    for(const i of [2,3])await p.getByLabel('TEM_colloids_0'+i+'.tif',{exact:true}).check();
    await p.getByText('Additional fields (2)').click();
    await click('Run analysis');
    await p.locator('.population').waitFor();
    await shot('TEM-statistics');
    for(const b of ['Fields CSV','Synthesis CSV',/^Download \d+ rows \(CSV\)$/]){
      const down=p.waitForEvent('download');await p.getByRole('button',{name:b,exact:true}).click();assert.equal(await (await down).failure(),null);
    }
    await p.getByText(/Review desk · 0 recorded edits/).click();
    const outline=p.locator('.review polygon').first();await outline.scrollIntoViewIfNeeded();
    const total=await p.locator('.review polygon').count();
    await outline.click({force:true});
    await shot('TEM-review');
    await click('Apply 1 edit and recompute');
    await p.getByText(/Review desk · 1 recorded edit$/).waitFor();
    await p.getByText(/Review desk · 1 recorded edit$/).click();
    assert.equal(await p.locator('.review polygon').count(),total-1);
    await p.keyboard.press('Escape');
    await p.locator('svg image[href^="data:image/png"]').first().waitFor();
    await shot('TEM-detection');
    await open('z_afm_step.tif');
    await click('AFM');await click('Use synthetic reference settings');
    await p.getByLabel('I verified numerical heights and units').check();
    await click('Run analysis');
    await p.getByText('Measurement record',{exact:true}).waitFor();
    await shot('AFM-step');
    await p.keyboard.press('Escape');
    await open('demo_particles.tif');await click('SEM');
    await p.getByLabel('Analysis mode').selectOption('powders');
    await click('Run analysis');await p.getByText('Measurement record',{exact:true}).waitFor();
    await p.keyboard.press('Escape');await shot('SEM-powders');
    await click('All measurement tools');
    await click('Segment');
    const labels={format:'SEMLab labels 1',reference:'demo_particles.tif',classes:['Crystal','Background'],strokes:[{class:0,width:8,points:[[40,40]]},{class:1,width:8,points:[[120,120]]}]};
    await p.getByLabel('Load training labels (JSON)').setInputFiles({name:'labels.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(labels))});
    await p.getByRole('button',{name:'Paint Crystal'}).waitFor();
    await click('TEM');await p.getByRole('combobox',{name:/Detector/}).selectOption('paint');
    await p.getByText('Training image: demo_particles.tif',{exact:true}).waitFor();
    assert.deepEqual(errors,[]);
    console.log('Nanoveris: three fields, three exports and four preview screens passed');
  }finally{await browser.close()}
})();
