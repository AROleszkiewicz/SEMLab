const { chromium } = require('playwright');
(async () => { const b = await chromium.launch({ executablePath: process.env.CHROME || undefined });
 const p = await b.newPage({ viewport: { width: 1440, height: 1000 } }); const errs=[]; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type()==='error'&&errs.push(m.text()));
 await p.goto((process.env.URL || 'http://127.0.0.1:8000') + '/'); await p.waitForTimeout(1500);
 await p.locator('button.file', { hasText: 'jeol.tif' }).click(); await p.waitForTimeout(500);
 await p.keyboard.press('y'); const sel = p.locator('label', { hasText: /^Analysis/ }).locator('select');
 for (const m of ['psd', 'acf', 'orientation']) { await sel.selectOption(m); await p.locator('.right button.outline', { hasText: /^Run/ }).click(); await p.waitForTimeout(1500);
   await p.locator('svg.xyplot').hover({ position: { x: 200, y: 100 } }); await p.screenshot({ path: (process.env.SHOTS || '/tmp') + `/tex-${m}.png` }); await p.getByRole('button', { name: 'Back to workspace' }).click(); await p.waitForTimeout(300); }
 await p.screenshot({ path: (process.env.SHOTS || '/tmp') + '/tex-layer.png' });
 console.log(await p.locator('footer').innerText(), errs); await b.close(); })();
