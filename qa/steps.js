// Step fit flow: draw a profile across the stacked pads of 17.tif with the Steps model, read the steps table.
const { chromium } = require('playwright');
const CHROME = process.env.CHROME || '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell';
const URL = process.env.URL || 'http://127.0.0.1:8010/', SHOTS = process.env.SHOTS || '/tmp/scr';
(async () => { const b = await chromium.launch({ executablePath: CHROME });
 const p = await b.newPage({ viewport: { width: 1440, height: 1000 } }); const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
 await p.goto(URL); await p.waitForTimeout(1500);
 const svg = p.locator('svg.liveimage');
 const at = async (x, y) => { const bb = await svg.boundingBox(); await svg.click({ position: { x: x / 1024 * bb.width, y: y / 768 * bb.height } }); await p.waitForTimeout(400); };
 await p.locator('button.file', { hasText: '17.tif' }).click(); await p.waitForTimeout(500);
 await p.keyboard.press('l'); await p.waitForTimeout(200);
 await p.getByLabel('Fit model', { exact: true }).selectOption('steps');
 await at(512, 20); await at(512, 700); await p.waitForTimeout(1500); await p.keyboard.press('Escape');
 await p.getByRole('tab', { name: /Profiles/ }).or(p.getByRole('button', { name: /^Profiles/ })).first().click(); await p.waitForTimeout(500);
 const rows = await p.locator('.steps tbody tr').allInnerTexts();
 await p.locator('.steps').first().scrollIntoViewIfNeeded(); await p.screenshot({ path: SHOTS + '/steps.png' });
 const ok = rows.length === 4 && rows[0].startsWith('Line 1') && rows[1].startsWith('Gap 1') && !errs.length;
 console.log(ok ? 'PASS' : 'FAIL', rows.map(r => r.replace(/\s+/g, ' ')), errs); await b.close(); process.exit(ok ? 0 : 1); })();
