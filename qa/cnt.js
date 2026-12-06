const { chromium } = require('playwright');
(async () => { const b = await chromium.launch({ executablePath: process.env.CHROME || undefined });
 const p = await b.newPage({ viewport: { width: 1440, height: 1000 } }); const errs=[]; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type()==='error'&&errs.push(m.text()));
 await p.goto((process.env.URL || 'http://127.0.0.1:8000') + '/'); await p.waitForTimeout(1500);
 const svg = p.locator('svg.liveimage');
 const at = async (x, y) => { const bb = await svg.boundingBox(); await svg.click({ position: { x: x/1024*bb.width, y: y/768*bb.height } }); await p.waitForTimeout(400); };
 await p.locator('button.file', { hasText: '23.tif' }).click(); await p.waitForTimeout(500);
 await p.keyboard.press('c'); await p.getByLabel('Name of type 1').fill('letters');
 await at(300, 100); await at(320, 300); await at(560, 300); await p.keyboard.press('2'); await at(520, 360); await at(300, 600);
 await at(300, 600); // remove
 await p.screenshot({ path: (process.env.SHOTS || '/tmp') + '/counter.png' });
 console.log(await p.locator('footer').innerText(), errs); await b.close(); })();
