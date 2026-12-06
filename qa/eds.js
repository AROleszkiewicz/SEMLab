const { chromium } = require('playwright');
// Needs the demo maps from qa/make_eds_demo.py in /tmp/edsdemo
(async () => { const b = await chromium.launch({ executablePath: process.env.CHROME || '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell' });
 const p = await b.newPage({ viewport: { width: 1440, height: 1000 } }); const errs=[]; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type()==='error'&&errs.push(m.text()));
 await p.goto((process.env.URL || 'http://127.0.0.1:8000') + '/'); await p.waitForTimeout(1500);
 await p.getByRole('button', { name: 'Import files' }).click(); await p.locator('input[type=file]').setInputFiles(['/tmp/edsdemo/Group_2_16_Au Ma.png', '/tmp/edsdemo/Group_2_16_Si Ka.png']); await p.waitForTimeout(1500);
 await p.keyboard.press('Escape'); await p.locator('button.file', { hasText: '16.tif' }).click(); await p.waitForTimeout(500);
 await p.getByRole('button', { name: 'Particles' }).first().click(); await p.getByRole('button', { name: 'Analyse particles' }).click(); await p.waitForTimeout(2000);
 await p.locator('button.ref', { hasText: 'Au Ma' }).click(); await p.locator('label', { hasText: 'Si Ka.png' }).locator('input').check();
 await p.locator('.right button.outline', { hasText: /^Overlay/ }).click(); await p.waitForTimeout(2000);
 await p.screenshot({ path: (process.env.SHOTS || '/tmp') + '/eds-modal.png' }); await p.getByRole('button', { name: 'Back to workspace' }).click(); await p.waitForTimeout(300);
 await p.screenshot({ path: (process.env.SHOTS || '/tmp') + '/eds.png', fullPage: true });
 console.log(await p.locator('footer').innerText(), errs); await b.close(); })();
