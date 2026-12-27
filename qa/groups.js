const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME||undefined});
  try{
    const p=await browser.newPage({viewport:{width:1500,height:1020}});
    p.setDefaultTimeout(25000);
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    const click=name=>p.getByRole('button',{name,exact:true}).click();
    const shot=async name=>{await p.mouse.move(1,1);if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+'/Nanoveris-'+name+'.png'})};
    const open=async name=>{await p.locator('button.file',{hasText:name}).first().click();await p.getByRole('heading',{name}).waitFor()};
    const mode=k=>p.getByLabel('Analysis mode').selectOption(k);
    const done=async()=>{await p.getByText('Measurement record',{exact:true}).waitFor()};
    const close=()=>p.keyboard.press('Escape');
    await p.goto(process.env.URL||'http://127.0.0.1:8000');

    await open('z_afm_terraces.tif');await click('AFM');await mode('terraces');
    await click('Use synthetic reference settings');
    await p.getByLabel('I verified numerical heights and units').check();
    await click('Run analysis');await done();
    await p.getByText('Step height',{exact:false}).first().waitFor();
    await p.getByRole('img',{name:'Pixels vs levelled height (nm)'}).waitFor();
    await shot('AFM-terraces');await close();

    await open('z_afm_flake.tif');await click('AFM');await mode('terraces');
    await click('Use synthetic reference settings');
    await p.getByLabel('I verified numerical heights and units').check();
    await click('Run analysis');await done();
    await p.getByText(/Dominant flake height: 1\.95/).first().waitFor();
    await shot('AFM-flake-example');await close();

    await open('z_mfm_stripes.tif');await click('AFM');await mode('domains');
    await click('Use synthetic reference settings');
    await click('Run analysis');await done();
    await p.getByRole('img',{name:/Spectral power/}).waitFor();
    await shot('AFM-domains');await close();

    await mode('transport');
    await p.getByLabel('Channel width (nm)').fill('500');await p.getByLabel('Probe spacing (nm)').fill('5000');
    await p.getByLabel('Thickness (nm)').fill('20');await p.getByLabel('Four-probe R (Ω)').fill('1000');
    await click('Run analysis');await done();
    await p.getByText('Sheet resistance',{exact:false}).first().waitFor();await close();

    await open('TEM_colloids_01.tif');await click('TEM');await mode('assembly');
    await click('Run analysis');await done();
    await p.getByRole('img',{name:/Pair correlation/}).waitFor();
    await shot('TEM-assembly');await close();

    await open('z_tem_lattice.tif');await click('TEM');await mode('lattice');
    await click('Use synthetic reference settings');await click('Run analysis');await done();await close();
    await mode('phases');
    await p.getByRole('button',{name:/spacings from the last lattice or SAED result/}).click();
    assert.notEqual(await p.getByLabel('Measured d-spacings').inputValue(),'');
    await p.getByLabel('Measured d-spacings').fill('0.583, 0.413, 0.292');
    await click('Run analysis');await done();
    await p.getByRole('cell',{name:/CsPbBr3/}).first().waitFor();
    await shot('TEM-phases');await close();
    assert.deepEqual(errors,[]);
    console.log('Nanoveris groups: terraces, domains, transport, assembly and phase matching passed');
  }finally{await browser.close()}
})();
