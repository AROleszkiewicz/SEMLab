// Accessibility audit (axe-core, WCAG 2 A/AA) of the main screens in light and dark theme.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const CHROME = process.env.CHROME || undefined;
const URL = process.env.URL || 'http://127.0.0.1:8010/', SHOTS = process.env.SHOTS || '/tmp/scr';
const AXE = process.env.AXE || require.resolve('axe-core/axe.min.js', { paths: [process.cwd(), path.resolve(__dirname, '..'), '/tmp/src/x/semlab'] });
(async () => { const b = await chromium.launch({ executablePath: CHROME });
 const out = {};
 for (const theme of ['light', 'dark']) {
  const p = await b.newPage({ viewport: { width: 1366, height: 768 } });
  await p.addInitScript(t => localStorage.setItem('semlab-theme', t), theme);
  await p.goto(URL); await p.waitForTimeout(1500);
  const screens = [['workspace', async () => { }], ['profiles', async () => { await p.getByRole('button', { name: /^Profiles/ }).first().click(); }],
   ['export', async () => { await p.getByRole('button', { name: 'Export', exact: true }).click(); }],
   ['organise', async () => { await p.keyboard.press('Escape'); if(await p.locator('.back').isVisible())await p.locator('.back').click({ position: { x: 3, y: 3 } }); await p.getByRole('button', { name: /^Organise .*\.tif$/i }).first().click(); }],
   ['SEM',async()=>{await p.keyboard.press('Escape');await p.keyboard.press('w');await p.getByLabel('Analysis mode').waitFor();}],
   ['TEM',async()=>p.getByRole('button',{name:'TEM',exact:true}).click()],
   ['AFM',async()=>p.getByRole('button',{name:'AFM',exact:true}).click()]];
  for (const [nm, go] of screens) {
   await go(); await p.waitForTimeout(400);
   await p.addScriptTag({ path: AXE });
   const r = await p.evaluate(async () => (await axe.run(document, { runOnly: ['wcag2a', 'wcag2aa'] })).violations.map(v => ({ id: v.id, impact: v.impact, n: v.nodes.length, help: v.help, eg: v.nodes.slice(0, 3).map(n => n.target.join(' ') + ' :: ' + (n.failureSummary || '').split('\n')[1]) })));
   out[theme + ':' + nm] = r;
  }
  await p.close();
 }
 fs.writeFileSync(SHOTS + '/a11y.json', JSON.stringify(out, null, 1));
 for (const [k, v] of Object.entries(out)) console.log(k, v.map(x => `${x.id}(${x.impact},${x.n})`).join(' ') || 'clean');
 await b.close(); })();
