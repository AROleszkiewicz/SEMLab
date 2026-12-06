// Screenshot every results tab, inspector tab and dialog at 1366×768 and 1920×1080 (empty states included) and run the
// keyboard checks: ? opens the shortcut sheet, / focuses search, . selects the next image, Tab shows a focus ring.
const { chromium } = require('playwright');
const CHROME = process.env.CHROME || '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell';
const URL = process.env.URL || 'http://127.0.0.1:8010/', SHOTS = process.env.SHOTS || '/tmp/scr';
(async () => { const b = await chromium.launch({ executablePath: CHROME }); const errs = [], bad = [];
 for (const [w, h] of [[1366, 768], [1920, 1080]]) {
  const p = await b.newPage({ viewport: { width: w, height: h } }); p.on('pageerror', e => errs.push(String(e)));
  await p.goto(URL); await p.waitForTimeout(1500);
  await p.locator('button.file', { hasText: '23.tif' }).click(); await p.waitForTimeout(500);
  const tabs = ['Measurements', 'Features', 'Profiles', 'Particles', 'Image comparison', 'Design comparison', 'Anomalies', 'Batch'];
  for (const t of tabs) { await p.locator('.results nav button, .results .tabs button, .results button').filter({ hasText: new RegExp('^' + t) }).first().click().catch(() => bad.push('tab ' + t)); await p.waitForTimeout(250); await p.screenshot({ path: `${SHOTS}/s${w}-res-${t.replace(/ /g, '_')}.png` }); }
  for (const t of ['Display', 'Design', 'Metadata', 'Tools']) { await p.getByRole('button', { name: t, exact: true }).first().click().catch(() => bad.push('insp ' + t)); await p.waitForTimeout(250); await p.screenshot({ path: `${SHOTS}/s${w}-insp-${t}.png` }); }
  await p.locator('body').click({ position: { x: 5, y: h - 5 } });
  await p.keyboard.press('?'); await p.waitForTimeout(250);
  if (!(await p.locator('article h2', { hasText: 'Keyboard shortcuts' }).count())) bad.push('? sheet'); await p.screenshot({ path: `${SHOTS}/s${w}-keys.png` });
  await p.keyboard.press('Escape'); await p.waitForTimeout(150);
  await p.keyboard.press('/'); if (!(await p.evaluate(() => document.activeElement?.getAttribute('aria-label') === 'Search images'))) bad.push('/ search');
  await p.keyboard.press('Escape'); await p.locator('h1').click();
  const before = await p.locator('h1').innerText(); await p.keyboard.press('.'); await p.waitForTimeout(400);
  if ((await p.locator('h1').innerText()) === before) bad.push('. next image');
  await p.keyboard.press('Tab'); await p.keyboard.press('Tab');
  const ring = await p.evaluate(() => { const e = document.activeElement; const s = getComputedStyle(e); return e !== document.body && (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 || s.boxShadow !== 'none'); });
  if (!ring) bad.push('focus ring');
  await p.getByRole('button', { name: 'Trash' }).last().click(); await p.waitForTimeout(300); await p.screenshot({ path: `${SHOTS}/s${w}-trash.png` });
  await p.close();
 }
 console.log(bad.length || errs.length ? 'FAIL' : 'PASS', bad, errs); await b.close(); process.exit(bad.length || errs.length ? 1 : 0); })();
