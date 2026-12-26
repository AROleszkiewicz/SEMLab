// Run on a fresh demo workspace. Exercise the actual controls, result exports and range bounds.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined });
  try {
    const p = await browser.newPage({ viewport:{width:1440,height:1000} });
    p.setDefaultTimeout(12000);
    const errors = [];
    p.on('pageerror', e => errors.push(e.message));
    p.on('response', r => { if (r.status()>=400) errors.push(r.url()+': '+r.status()); });
    const btn = name => p.getByRole('button',{name,exact:true});
    const shot = async name => { if(process.env.SHOTS) await p.screenshot({path:process.env.SHOTS+'/wb-'+name+'.png'}); };
    await p.goto(process.env.URL || 'http://127.0.0.1:8000');
    await p.locator('button.file',{hasText:'demo_particles.tif'}).first().click();
    await p.getByRole('heading',{name:'demo_particles.tif'}).waitFor();
    await p.keyboard.press('w');
    for (const mode of ['fractions','contacts','powders','spectrum','correlate']) {
      await p.getByLabel('Analysis mode').selectOption(mode);
      if (mode==='spectrum') {
        const text = Array.from({length:300},(_,i)=>[i/100,i===174?510:10].join(',')).join('\n');
        await p.getByLabel('Spectrum file').setInputFiles({name:'test.csv',mimeType:'text/csv',buffer:Buffer.from(text)});
      }
      if (mode==='correlate') {
        await p.getByLabel('Second image').selectOption('demo_grains.tif');
        await p.getByLabel('Landmarks:').fill('0 0 5 4\n50 0 55 4\n0 50 5 54\n50 50 55 54');
      }
      await btn('Run analysis').click();
      await p.getByText('Measurement record',{exact:true}).waitFor();
      console.log(mode,await p.locator('article h3').first().innerText());
      if(mode==='spectrum') assert.match(await p.locator('article').innerText(),/500/);
      await shot(mode);
      await p.keyboard.press('Escape');
    }
    await btn('Export').click();
    const [archive]=await Promise.all([p.waitForEvent('download'),btn('Download RO-Crate ZIP').click()]);
    assert.match(archive.suggestedFilename(),/\.zip$/);
    await p.locator('button.ref',{hasText:'demo_stack.tif'}).first().click();
    await p.getByText('Volume & time-series measurements').click();
    await btn('Measure all frames').click();
    await p.getByText(/Dark volume/).waitFor();
    await shot('volume');
    await p.getByLabel('First frame').fill('2');
    await p.getByLabel('Last frame').fill('4');
    const [res]=await Promise.all([p.waitForResponse(r=>r.url().endsWith('/api/convert')),btn('Make image').click()]);
    assert.equal((await res.json()).shifts.length,3);
    assert.deepEqual(errors,[]);
    console.log('Archive, volume and three-frame projection passed.');
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
