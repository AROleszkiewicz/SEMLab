// 1.1 tools end to end, on the demo images only (a clean clone has them): processing, stack, painting, quality, calibration, grains, fibres, recipe.
const { chromium } = require('playwright'); const fs = require('fs'), path = require('path');
const demo = path.join(__dirname, '..', 'backend', 'demo'), shots = process.env.SHOTS || '/tmp';
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME || undefined }), p = await b.newPage({ viewport: { width: 1440, height: 1100 }, acceptDownloads: true });
  const errs = [], made = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
  const base = process.env.URL || 'http://127.0.0.1:8000', foot = t => p.locator('footer').filter({ hasText: t }).waitFor({ timeout: 60000 });
  const btn = (n, o = {}) => p.getByRole('button', { name: n, ...o }), shot = n => p.screenshot({ path: `${shots}/suite-${n}.png` });
  const open = async n => { await p.locator('button.file', { hasText: n }).first().click(); await p.getByRole('heading', { name: n, level: 1 }).waitFor(); };
  const step = async (n, f) => { try { await f(); console.log('ok  ', n); } catch (e) { errs.push(n + ': ' + e.message.split('\n').slice(0, 3).join(' ')); console.log('FAIL', n, '|', await p.locator('footer').innerText(), '|', await p.locator('.error').innerText().catch(() => '')); await shot('fail'); await p.keyboard.press('Escape'); } };
  await p.goto(base + '/'); await foot('Workspace ready');
  const have = await p.evaluate(() => fetch('/api/files').then(r => r.json()));
  if (!have.some(f => f.name === 'demo_grating.tif')) { await btn('Import files').click(); await p.getByLabel('Files').setInputFiles(fs.readdirSync(demo).filter(f => /\.(tif|dxf)$/.test(f)).map(f => path.join(demo, f))); await foot('Import complete'); await p.keyboard.press('Escape'); }

  await step('calibration check and correction', async () => {
    await open('demo_grating.tif'); await p.keyboard.press('v'); await p.getByLabel('Known pitch (nm)', { exact: true }).fill('202'); await p.getByLabel(/Standard uncertainty/).fill('0.5');
    await btn('Measure the pitch').click(); await p.getByText('Calibration is off').waitFor(); await shot('calcheck');
    await btn(/^Apply to 1 image/).click(); await foot('Pixel size 2.52'); await p.keyboard.press('v'); await btn('Measure the pitch').click(); await p.getByText('Calibration agrees').waitFor();
    await p.keyboard.press('d'); const s = await p.locator('svg.liveimage').boundingBox(); await p.mouse.click(s.x + 60, s.y + 80); await p.mouse.click(s.x + 260, s.y + 80); await foot('Distance added');
    await p.locator('.results tbody tr', { hasText: 'Distance' }).click(); await p.getByText('Uncertainty budget').click(); await p.getByText('Pixel size (calibration)').waitFor(); await shot('budget'); await p.keyboard.press('Escape');
    await btn('Metadata').click(); await btn('Use file metadata').click(); await foot('Calibration from file metadata restored');
  });
  await step('image quality', async () => { await btn('Tools', { exact: true }).click(); await p.keyboard.press('q'); await btn('Check image quality').click(); await p.locator('.checks li').first().waitFor(); await shot('quality'); });
  await step('fibre diameter', async () => { await open('demo_fibres.tif'); await p.keyboard.press('b'); await btn('Measure fibre diameter').click(); await p.locator('article .pplot').waitFor({ timeout: 60000 }); await shot('fibres'); const v = parseFloat((await p.locator('article h3').innerText()).split(': ')[1]) * 1000; if (Math.abs(v - 120) > 4) throw Error('fibre diameter ' + v); await p.keyboard.press('Escape'); });
  await step('grain size', async () => { await open('demo_grains.tif'); await p.keyboard.press('z'); await btn('Measure grain size').click(); await p.locator('article .pplot').waitFor({ timeout: 60000 }); await shot('grains'); await p.keyboard.press('Escape'); await shot('grains-image'); });
  await step('paint, segment, save a class', async () => {
    await open('demo_particles.tif'); await p.keyboard.press('s'); await p.locator('.center').evaluate(e => e.scrollTo(0, 0)); const s = await p.locator('svg.liveimage').boundingBox(), t = JSON.parse(fs.readFileSync(path.join(demo, 'truth.json')))['demo_particles.tif'] || {};
    const seg = await p.evaluate(async () => { const r = await (await fetch('/api/tool/particles', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ image: 'demo_particles.tif' }) })).json(); const f = (await (await fetch('/api/files')).json()).find(x => x.name === 'demo_particles.tif'); return { c: r.particles.filter(q => !q.edge).sort((a, b) => b.contour.length - a.contour.length).slice(0, 3).map(q => [q.contour.reduce((o, v) => o + v[0], 0) / q.contour.length, q.contour.reduce((o, v) => o + v[1], 0) / q.contour.length]), w: f.width }; });
    const k = s.width / seg.w; await p.getByLabel(/^Brush width/).fill('4'); await btn('Paint Particle').click();
    for (const [x, y] of seg.c) { await p.mouse.move(s.x + x * k - 2, s.y + y * k); await p.mouse.down(); await p.mouse.move(s.x + x * k + 2, s.y + y * k, { steps: 3 }); await p.mouse.up(); }
    await p.keyboard.press('2'); for (const y of [.02, .5, .97]) { await p.mouse.move(s.x + 4, s.y + y * s.height); await p.mouse.down(); await p.mouse.move(s.x + 8, s.y + y * s.height + 2, { steps: 3 }); await p.mouse.up(); }
    if (await p.locator('.strokes polyline').count() !== 6) throw Error('strokes ' + await p.locator('.strokes polyline').count());
    await btn('Segment image').click(); await foot('Segmented:'); await shot('segment'); console.log('     ', await p.locator('footer').innerText());
    await p.locator('.maskbtns button').first().click(); await foot('New image'); await p.getByRole('heading', { name: 'demo_particles_classes.tif' }).waitFor(); made.push('demo_particles_classes.tif'); await shot('mask');
  });
  await step('process: preview, order, save', async () => {
    await open('demo_grating.tif'); await btn('Process', { exact: true }).click(); const add = p.getByLabel('Add a step'); await add.selectOption('nlm'); await add.selectOption('bin'); await p.locator('.prevbar small').filter({ hasText: /· 5 nm\/px/ }).waitFor({ timeout: 60000 });
    await btn('Move step 2 up').click(); await p.getByText('1. Bin pixels').waitFor(); await btn('Save as new image').and(p.locator(':enabled')).waitFor({ timeout: 60000 }); await shot('process'); await p.getByLabel('New name').fill('qa_processed'); await btn('Save as new image').click(); await foot('New image: qa_processed.tif'); made.push('qa_processed.tif');
  });
  await step('stack to image with drift correction', async () => {
    await p.locator('button.ref', { hasText: 'demo_stack.tif' }).click(); await p.locator('.prevbox img').waitFor(); await p.getByLabel('Frame', { exact: true }).fill('5'); await p.waitForTimeout(400); await shot('stack'); await btn('Make image').click(); await foot('New image: demo_stack_mean'); made.push('demo_stack_mean.tif'); await shot('stack-mean');
  });
  await step('recipe: save, load, run with processing', async () => {
    await open('demo_grating.tif'); await btn('Batch').click(); for (const c of await p.locator('.batch .bcols > div').first().locator('input[type=checkbox]').all()) await c.uncheck();
    await p.locator('.batch label', { hasText: 'Image quality' }).getByRole('checkbox').check(); await p.locator('.batch label', { hasText: 'First process' }).getByRole('checkbox').check();
    const [d] = await Promise.all([p.waitForEvent('download'), btn('Save recipe').click()]), f = shots + '/recipe.json'; await d.saveAs(f); const r = JSON.parse(fs.readFileSync(f)); if (r.semlab_recipe !== 1 || r.steps.length !== 1 || r.process.length !== 2) throw Error('recipe ' + JSON.stringify(r));
    await p.getByLabel('Load recipe').setInputFiles(f); await p.getByText('Steps from recipe.json').waitFor();
    for (const c of await p.locator('.bimgs input').all()) await c.uncheck(); await p.locator('.bimgs label', { hasText: 'demo_grating.tif' }).getByRole('checkbox').check(); await btn('Run on 1 image').click(); await foot('Batch: 1 step on 1 image, 0 errors'); made.push('demo_grating_processed.tif'); await shot('recipe');
  });
  await step('zoom at the pointer, pixel readout', async () => {
    const s = p.locator('svg.liveimage'), b0 = await s.boundingBox(), at = [b0.x + b0.width * .3, b0.y + b0.height * .4]; await p.mouse.move(...at); await p.waitForTimeout(100); const r0 = await p.locator('.readout').innerText();
    for (let i = 0; i < 12; i++) await p.mouse.wheel(0, -120); await p.waitForTimeout(200); await p.mouse.move(at[0] + .3, at[1]); const r1 = await p.locator('.readout').innerText(), n = t => t.match(/\d+/g).map(Number); console.log('     ', r0, '->', r1);
    if (Math.abs(n(r0)[0] - n(r1)[0]) > 2 || Math.abs(n(r0)[1] - n(r1)[1]) > 2 || !/grey/.test(r1)) throw Error('zoom moved the point'); await shot('zoom'); await btn('Fit image').click();
  });
  await step('reports', async () => { for (const k of ['Download CSV', 'Download PDF']) { await btn('Export', { exact: true }).click(); const [d] = await Promise.all([p.waitForEvent('download'), btn(k).click()]); if (fs.statSync(await d.path()).size < 500) throw Error(k); if (k.endsWith('PDF')) await d.saveAs(shots + '/suite.pdf'); } });
  await p.setViewportSize({ width: 390, height: 844 }); const w = await p.evaluate(() => document.documentElement.scrollWidth); if (w > 391) errs.push('page wider than a phone: ' + w); await shot('phone');
  await p.evaluate(async ns => { const h = { 'Content-Type': 'application/json' }; const j = (u, d) => fetch('/api/' + u, { method: 'POST', headers: h, body: JSON.stringify(d) }).then(r => r.ok); const all = (await (await fetch('/api/files')).json()).map(f => f.name).filter(n => ns.includes(n)); await j('files/delete', { names: all }); }, made);
  await b.close(); console.log(errs.length ? errs : 'suite passed'); process.exit(errs.length ? 1 : 0);
})();
