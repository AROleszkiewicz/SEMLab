const { chromium } = require('playwright');
(async () => { const b = await chromium.launch({ executablePath: process.env.CHROME || undefined });
 const p = await b.newPage({ viewport: { width: 1440, height: 1000 } }); const errs=[]; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type()==='error'&&errs.push(m.text()));
 await p.goto((process.env.URL || 'http://127.0.0.1:8000') + '/'); await p.waitForTimeout(1500);
 await p.locator('button.file', { hasText: '11_120_2.tif' }).click(); await p.waitForTimeout(500);
 await p.keyboard.press('j'); await p.locator('label', { hasText: /^Reference image/ }).locator('select').selectOption('Group_2_10_120_1.tif');
 await p.getByRole('button', { name: 'Register to reference' }).click(); await p.waitForTimeout(2000);
 await p.screenshot({ path: (process.env.SHOTS || '/tmp') + '/drift.png' });
 console.log(await p.locator('footer').innerText(), errs); await b.close(); })();
