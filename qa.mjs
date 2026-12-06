import { chromium } from 'playwright';
import { execSync } from 'node:child_process';
const b = await chromium.launch({ executablePath: execSync('find ~/.cache/ms-playwright -name chrome-headless-shell | head -1').toString().trim(), args: ['--no-sandbox'] });
const p = await b.newPage({ viewport: { width: 1500, height: 1000 }, acceptDownloads: true });
const errors = []; p.on('pageerror', e => errors.push(String(e))); p.on('console', m => m.type() === 'error' && errors.push(m.text()));
const target = process.argv[2] || 'http://localhost:8000', tag = process.argv[3] || 'local';
await p.goto(target);
let f = p;
if (target.startsWith('https')) { await p.waitForTimeout(2500); f = p.frames().find(x => x !== p.mainFrame() && x.url() !== 'about:blank') || p; }
const button = n => f.getByRole('button', { name: n, exact: true });
const step = async (n, fn) => { await fn(); console.log('ok', n); };
await f.getByRole('heading', { name: 'Group_2_10_120_1.tif' }).waitFor({ timeout: 20000 });
await step('metadata', async () => { await button('Metadata').click(); await f.getByText('Pixel size (nm/px): 73.31').waitFor(); await button('Tools').click(); });
const svg = f.locator('.liveimage'), box = await svg.boundingBox(), at = (x, y) => ({ position: { x: x / 1024 * box.width, y: y / 768 * box.height } });
await step('one-click feature', async () => {
  await svg.click(at(498, 232)); await f.locator('.feat').first().waitFor();
  await f.getByText(/^Feature \d+ · line$/).waitFor(); console.log('   ', await f.locator('.card').innerText().then(s => s.replace(/\n+/g, ' | ')));
  await svg.click(at(496, 294), { force: true }); await f.getByText('Edge-to-edge gap', { exact: false }).waitFor(); console.log('   ', await f.locator('.card').innerText().then(s => s.replace(/\n+/g, ' | ')));
  await button('Add to results').click(); await f.getByText(/centre distance/).first().waitFor();
  await p.screenshot({ path: `/tmp/qa-${tag}-features.png` });
});
await step('distance + undo/redo + layer toggle', async () => {
  await button('Distance').click(); await svg.click(at(300, 620)); await svg.click(at(400, 620)); await f.getByRole('cell', { name: 'Distance', exact: true }).waitFor();
  await button('Undo').click(); await button('Redo').click(); await button('Toggle Distance').click(); await button('Toggle Distance').click();
});
await step('grains', async () => { await button('Grains').click(); await button('Run grains').click(); await f.getByRole('heading', { name: 'Analysis result', exact: true }).waitFor(); await button('Back to workspace').click(); });
await step('image comparison', async () => {
  await button('Image comparison').click(); await f.getByText('1.52 K X · 73.31 nm/px · 2 images').waitFor(); await f.getByText('Shifted view or repeated pattern at another site').waitFor(); await f.locator('.track').first().waitFor();
  const d = p.waitForEvent('download'); await button('CSV').first().click(); console.log('   ', (await d).suggestedFilename());
  await p.screenshot({ path: `/tmp/qa-${tag}-compare.png` });
});
await step('design comparison', async () => {
  await button('Group_2_EBL-1.dxf').click(); await button('Auto align').click(); await f.getByText('RMS edge placement error').waitFor({ timeout: 30000 });
  const rms = () => f.locator('tr', { hasText: 'RMS edge placement error' }).locator('td').nth(1).innerText(); const before = await rms();
  await p.screenshot({ path: `/tmp/qa-${tag}-design.png` });
  await button('Move overlay right').click(); await button('Move overlay right').click(); await f.getByText('deviation map not yet updated', { exact: false }).waitFor();
  await button('Update deviation map').click(); await f.locator('footer').filter({ hasText: 'updated' }).waitFor(); await p.waitForFunction(() => !document.querySelector('.canvasfoot').innerText.includes('not yet updated')).catch(() => { });
  console.log('    RMS auto', before, '-> after 2 px nudge', await rms());
  await button('Undo').click(); console.log('    RMS after undo', await rms());
});
await step('design-based features, merged areas, anomalies (high magnification)', async () => {
  await f.locator('button.file', { hasText: '16.tif' }).click(); await f.getByRole('heading', { name: 'Group_2_16.tif' }).waitFor();
  await button('Tools').click(); await f.locator('.grid button', { hasText: 'Features' }).click(); await f.getByLabel('Identify features').selectOption('design');
  await svg.click(at(510, 598)); await f.locator('.cad.pickable polygon').first().waitFor({ timeout: 40000 });
  await f.locator('.card b', { hasText: /rectangle · matched$/ }).waitFor(); console.log('   ', await f.locator('.card').innerText().then(s => s.replace(/\n+/g, ' | ')));
  await f.locator('.cad polygon.bridge').first().waitFor();
  await p.keyboard.press('Escape'); await f.locator('tr.mrg').first().click(); await f.locator('.card b', { hasText: /rectangle · merged with/ }).waitFor(); console.log('   ', await f.locator('.card').first().innerText().then(s => s.replace(/\n+/g, ' | ')));
  await p.screenshot({ path: `/tmp/qa-${tag}-shapes.png` });
  await button('Design comparison').click(); await f.getByText('Merged areas', { exact: true }).waitFor(); console.log('   ', await f.locator('.mrgtable tbody tr').first().innerText().then(s => s.replace(/\s+/g, ' ')));
  await f.locator('.assistant').click(); await f.locator('.flag').first().waitFor({ timeout: 40000 });
  await f.getByRole('cell', { name: /merged/ }).first().click(); await f.locator('tr.detail a').first().waitFor(); console.log('   ', await f.locator('tr.detail li b').allInnerTexts().then(a => a.join(' > ')));
  await p.screenshot({ path: `/tmp/qa-${tag}-anomalies.png` });
  await button('Scan again').waitFor();
  await f.locator('button.file', { hasText: '23.tif' }).click(); await f.getByRole('heading', { name: 'Group_2_23.tif' }).waitFor();
  await f.locator('.grid button', { hasText: 'Features' }).click(); await svg.click(at(483, 366)); await f.locator('.cad.pickable polygon').first().waitFor({ timeout: 40000 });
  await f.getByRole('cell', { name: 'polygon' }).first().click(); await f.locator('.card b', { hasText: /polygon/ }).waitFor(); await p.screenshot({ path: `/tmp/qa-${tag}-polygons.png` });
  await f.getByLabel('Identify features').selectOption('auto');
  await f.locator('button.file', { hasText: '10_120_1.tif' }).click(); await f.getByRole('heading', { name: 'Group_2_10_120_1.tif' }).waitFor();
});
await step('theme, view, dialogs', async () => {
  await button('Switch theme').click(); await p.screenshot({ path: `/tmp/qa-${tag}-light.png` }); await button('Switch theme').click();
  await button('Zoom in').click(); await button('Fit image').click(); await button('Pan').click(); await button('Select').click();
  await button('Keyboard shortcuts').click(); await button('Back to workspace').click(); await button('Import files').click(); await button('Back to workspace').click();
  await button('Group_2_line_profile_3').click(); await f.locator('.pplot').waitFor(); await f.getByLabel('Group_2_line_profile_3').uncheck();
});
await step('line profiles: several profiles, fits, CSV', async () => {
  await f.locator('button.file', { hasText: '16.tif' }).click(); await f.getByRole('heading', { name: 'Group_2_16.tif' }).waitFor();
  await f.locator('.grid button', { hasText: 'Line profile' }).click();
  await f.getByLabel('Averaging width (px)').fill('5'); await f.getByLabel('Fit model', { exact: true }).selectOption('line');
  await svg.click(at(100, 300)); await svg.click(at(900, 300)); await f.locator('footer').filter({ hasText: 'Profile P1 added' }).waitFor();
  await svg.click(at(100, 160)); await svg.click(at(900, 160)); await f.locator('footer').filter({ hasText: 'Profile P2 added' }).waitFor();
  const rows = f.locator('.profiles tbody tr'); if (await rows.count() !== 2) throw Error('expected 2 profile rows');
  const r2 = parseFloat(await rows.first().locator('td').nth(5).innerText()); if (!(r2 > .99)) throw Error('line fit R² ' + r2);
  await f.getByLabel('Fit model for Profile P2').selectOption('gaussian'); await f.locator('footer').filter({ hasText: 'P2: gaussian fit' }).waitFor();
  await f.getByLabel('Normalise (0–1)').check(); await p.screenshot({ path: `/tmp/qa-${tag}-profiles.png` });
  const d = p.waitForEvent('download'); await button('Export CSV').click(); await (await d).saveAs(`/tmp/qa-${tag}-profiles.csv`);
  await f.locator('button.file', { hasText: '10_120_1.tif' }).click(); await f.getByRole('heading', { name: 'Group_2_10_120_1.tif' }).waitFor();
});
await step('exports and project round-trip', async () => {
  await button('Export').click(); let d = p.waitForEvent('download'); await button('Download PDF').click(); console.log('   ', (await d).suggestedFilename());
  await button('Export').click(); d = p.waitForEvent('download'); await button('Download CSV').click(); await (await d).saveAs(`/tmp/qa-${tag}.csv`);
  await button('Export').click(); d = p.waitForEvent('download'); await button('Save whole project').last().click(); await (await d).saveAs('/tmp/workspace.semlab');
  await button('Import files').click(); await f.locator('input[type=file]').setInputFiles('/tmp/workspace.semlab'); await f.locator('footer').filter({ hasText: 'Import complete' }).waitFor();
  await button('Design comparison').click(); await f.getByText('RMS edge placement error').waitFor();
});
await p.setViewportSize({ width: 375, height: 844 }); await p.screenshot({ path: `/tmp/qa-${tag}-small.png` });
console.log(errors.length ? 'CONSOLE ERRORS ' + JSON.stringify(errors) : 'no console errors'); console.log('Verified', target);
await b.close();
