// Lab-server flow: open SEMLab by network address with an account, import into the private workspace, check the other account cannot see it.
const { chromium } = require('playwright');
const CHROME = process.env.CHROME || '/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell';
const URL = process.env.URL, FIX = process.env.FIX;
(async () => { const b = await chromium.launch({ executablePath: CHROME }); const errs = [];
 const ctx = await b.newContext({ httpCredentials: { username: 'alice', password: 'pw1' }, viewport: { width: 1366, height: 768 } });
 const p = await ctx.newPage(); p.on('pageerror', e => errs.push(String(e)));
 await p.goto(URL); await p.waitForTimeout(1500);
 const n = await p.locator('aside .filerow .file').count();
 await p.getByRole('button', { name: 'Import files' }).first().click(); await p.locator('article input[type=file]').first().setInputFiles(FIX); await p.waitForTimeout(1500);
 const mine = await p.locator('aside .filerow .file', { hasText: 'zeiss.tif' }).count();
 const ctx2 = await b.newContext({ httpCredentials: { username: 'bob', password: 'pw2' } }); const q = await ctx2.newPage(); await q.goto(URL); await q.waitForTimeout(1500);
 const theirs = await q.locator('aside .filerow .file', { hasText: 'zeiss.tif' }).count();
 const anon = await (await b.newContext()).newPage(); const r = await anon.goto(URL);
 const ok = n > 0 && mine === 1 && theirs === 0 && r.status() === 401 && !errs.length;
 console.log(ok ? 'PASS' : 'FAIL', { images: n, alice: mine, bob: theirs, anonymous: r.status(), errs }); await b.close(); process.exit(ok ? 0 : 1); })();
