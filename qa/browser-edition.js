// Check of the browser edition in a real browser, and the same questions put to a desktop server for comparison.
//
//   URL=http://127.0.0.1:3000/index.html NV_FILES=folder NV_BIG=big.tif NV_OUT=out-browser node qa/browser-edition.js
//   URL=http://127.0.0.1:8000/           NV_FILES=folder NV_BIG=big.tif NV_OUT=out-desktop node qa/browser-edition.js
//   python web/compare_runs.py out-browser out-desktop
//
// NV_FILES: a folder of files to import one by one (TIFF variants, instrument files). NV_BIG: one large image for
// timing. Both are optional. NV_OUT receives report.json, every image an import created (as stored) and the exports.
// Use a disposable desktop workspace: the run imports files and saves results.
// NV_BROWSER chooses the browser: chromium (the default), firefox or webkit. NV_ANY_CERTIFICATE=1 is for a test machine
// whose outgoing connections pass a proxy that the chosen browser does not trust.
// NV_FIREFOX_PREFS gives Firefox preferences as JSON, for instance {"network.http.http2.enabled":false} where that proxy
// cuts a large transfer short.
const playwright = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), zlib = require('node:zlib');

const URL_ = process.env.URL || 'http://127.0.0.1:3000/index.html';
const OUT = process.env.NV_OUT || 'browser-edition-out';
const BOOT = Number(process.env.NV_BOOT_LIMIT || 240000);
const ENGINE = process.env.NV_BROWSER || 'chromium';

// The least ZIP handling this check needs: read one member of an archive, and write an archive of one member.
const crc32 = (() => {
  const t = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
  return b => { let c = 0xFFFFFFFF; for (const x of b) c = t[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
})();
function unzipOne(b, name) {
  const end = b.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
  let at = b.readUInt32LE(end + 16);
  for (let i = b.readUInt16LE(end + 10); i > 0; i--) {
    const n = b.readUInt16LE(at + 28), local = b.readUInt32LE(at + 42);
    if (b.subarray(at + 46, at + 46 + n).toString() === name) {
      const start = local + 30 + b.readUInt16LE(local + 26) + b.readUInt16LE(local + 28), raw = b.subarray(start, start + b.readUInt32LE(at + 20));
      return b.readUInt16LE(at + 10) === 8 ? zlib.inflateRawSync(raw) : raw;
    }
    at += 46 + n + b.readUInt16LE(at + 30) + b.readUInt16LE(at + 32);
  }
  throw new Error(name + ' is not in the archive');
}
function zipOne(name, data) {
  const n = Buffer.from(name), head = Buffer.alloc(30), dir = Buffer.alloc(46), end = Buffer.alloc(22), crc = crc32(data);
  head.writeUInt32LE(0x04034b50, 0); head.writeUInt16LE(20, 4); head.writeUInt32LE(crc, 14); head.writeUInt32LE(data.length, 18); head.writeUInt32LE(data.length, 22); head.writeUInt16LE(n.length, 26);
  dir.writeUInt32LE(0x02014b50, 0); dir.writeUInt16LE(20, 4); dir.writeUInt16LE(20, 6); dir.writeUInt32LE(crc, 16); dir.writeUInt32LE(data.length, 20); dir.writeUInt32LE(data.length, 24); dir.writeUInt16LE(n.length, 28);
  end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(1, 8); end.writeUInt16LE(1, 10); end.writeUInt32LE(46 + n.length, 12); end.writeUInt32LE(30 + n.length + data.length, 16);
  return Buffer.concat([head, n, data, dir, n, end]);
}

// Asks for an address that is not the page's own, and notes what the browser says about it. The address ends in .invalid,
// which never resolves, so nothing leaves this machine even where a request is let through. A refusal by the page's
// policy is told apart from a failed lookup by the violation the browser reports. Runs in the page and in the engine's worker.
const reach = async () => {
  const seen = [], note = e => seen.push(e.violatedDirective + ' ' + e.blockedURI);
  self.addEventListener('securitypolicyviolation', note);
  const sent = await fetch('https://upload.invalid/probe', { method: 'POST', body: 'x' }).then(() => 'sent', () => 'not sent');
  await new Promise(r => setTimeout(r, 300));
  self.removeEventListener('securitypolicyviolation', note);
  return { sent, refused_by_policy: seen.some(x => x.startsWith('connect-src') && x.includes('upload.invalid')), seen };
};
const remotePicture = async () => {
  const seen = [], note = e => seen.push(e.violatedDirective + ' ' + e.blockedURI);
  document.addEventListener('securitypolicyviolation', note);
  const state = await new Promise(r => { const i = new Image(); i.onload = () => r('loaded'); i.onerror = () => r('not loaded'); i.src = 'https://picture.invalid/probe.png'; });
  await new Promise(r => setTimeout(r, 300));
  document.removeEventListener('securitypolicyviolation', note);
  return { state, refused_by_policy: seen.some(x => x.startsWith('img-src') && x.includes('picture.invalid')), seen };
};

// Helpers that run inside the page. Requests take the route the interface takes: the engine in the page when
// there is one, the server otherwise.
const inPage = () => {
  const send = (u, o) => (window.__NV_BRIDGE__ ? window.__NV_BRIDGE__.fetch(u, o) : fetch(u, o));
  const hex = async b => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', b))).map(x => x.toString(16).padStart(2, '0')).join('').slice(0, 16);
  const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const text64 = buf => { let s = ''; const a = new Uint8Array(buf); for (let i = 0; i < a.length; i += 32768) s += String.fromCharCode.apply(null, a.subarray(i, i + 32768)); return btoa(s); };
  const timed = async f => { const t = performance.now(); const r = await f(); return [r, Math.round(performance.now() - t) / 1000]; };
  window.__qa = {
    files: async () => (await send('/api/files')).json(),
    upload: async (name, data) => {
      const form = new FormData(); form.append('file', new File([bytes(data)], name));
      const [r, seconds] = await timed(() => send('/api/import', { method: 'POST', body: form }));
      const body = await r.text(); let detail = null;
      try { detail = JSON.parse(body).detail ?? null; } catch (e) { detail = body.slice(0, 300); }
      return { status: r.status, message: r.status < 400 ? null : detail, seconds };
    },
    // The picture the interface would show, as decoded pixels, so two engines can be compared whatever their PNG writer.
    picture: async name => {
      const r = await send('/api/image?name=' + encodeURIComponent(name));
      if (!r.ok) return { status: r.status };
      const bm = await createImageBitmap(await r.blob()), c = new OffscreenCanvas(bm.width, bm.height), g = c.getContext('2d');
      g.drawImage(bm, 0, 0);
      return { width: bm.width, height: bm.height, sha: await hex(g.getImageData(0, 0, bm.width, bm.height).data.buffer) };
    },
    original: async name => { const r = await send('/api/original?name=' + encodeURIComponent(name)); return r.ok ? text64(await r.arrayBuffer()) : null; },
    post: async (u, body) => {
      const [r, seconds] = await timed(() => send(u, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }));
      const out = { status: r.status, seconds };
      if ((r.headers.get('content-type') || '').includes('json')) out.json = await r.json(); else out.size = (await r.arrayBuffer()).byteLength;
      return out;
    }
  };
};

async function open(browser, viewport, report) {
  // NV_ANY_CERTIFICATE=1 is for a test machine whose outgoing connections pass a proxy that the browser at hand does not trust.
  const context = await browser.newContext({ viewport, acceptDownloads: true, ignoreHTTPSErrors: !!process.env.NV_ANY_CERTIFICATE });
  const p = await context.newPage();
  p.on('pageerror', e => report.console.push(String(e.message)));
  p.on('console', m => { if (m.type() === 'error') report.console.push(m.text()); });
  const t = Date.now();
  await p.goto(URL_);
  await p.waitForFunction(() => document.body.classList.contains('nv-running')
    || document.getElementById('nv-boot')?.classList.contains('nv-failed')
    || (!document.getElementById('nv-boot') && document.querySelector('button.file')), null, { timeout: BOOT });
  if (await p.evaluate(() => !!document.getElementById('nv-boot')?.classList.contains('nv-failed')))
    throw new Error('The engine did not start: ' + await p.evaluate(() => document.getElementById('nv-boot').innerText.slice(0, 400)));
  await p.locator('button.file').first().waitFor({ timeout: 60000 });
  const seconds = (Date.now() - t) / 1000;
  await p.evaluate(inPage);
  return { context, p, seconds };
}

const KEEP = e => { const { size, imported, sample, sha256, ...rest } = e; return rest; };   // what must agree between engines

// A start that stops moving. The download of one library is held back and the page's clock is moved on a minute: the
// loading card must then say that the step is slow and offer to start again, and take both back once the start moves on.
async function slowStart(browser) {
  const context = await browser.newContext({ viewport: { width: 1200, height: 800 }, ignoreHTTPSErrors: !!process.env.NV_ANY_CERTIFICATE });
  try {
    let release, held = false;
    const gate = new Promise(r => { release = r; });
    await context.route(/\/scipy-[^/]*\.whl$/, async route => { held = true; await gate; await route.continue().catch(() => { }); });
    const p = await context.newPage();
    await p.clock.install();
    await p.goto(URL_);
    const card = () => p.evaluate(() => ({ words: !document.getElementById('nv-slow').hidden, button: !document.getElementById('nv-retry').hidden, step: document.getElementById('nv-note').innerText }));
    for (let i = 0; i < 240 && !held; i++) {
      if (await p.evaluate(() => document.body.classList.contains('nv-running'))) return { skipped: 'this browser did not let the check hold a download back' };
      await new Promise(r => setTimeout(r, 500));
    }
    if (!held) return { skipped: 'the download to hold back was never asked for' };
    const before = await card();
    await p.clock.fastForward(60000);
    const during = await card();
    release();
    await p.waitForFunction(step => document.getElementById('nv-note').innerText !== step, during.step, { timeout: BOOT });
    const after = await card();
    await p.waitForFunction(() => document.body.classList.contains('nv-running'), null, { timeout: BOOT });
    return { before, during, after, started: true };
  } finally { await context.close(); }
}

(async () => {
  fs.mkdirSync(path.join(OUT, 'stored'), { recursive: true });
  const report = { url: URL_, files: [], console: [] };
  assert.ok(playwright[ENGINE], 'NV_BROWSER must be chromium, firefox or webkit');
  const browser = await playwright[ENGINE].launch({
    executablePath: (ENGINE === 'chromium' && process.env.CHROME) || undefined,
    firefoxUserPrefs: (ENGINE === 'firefox' && process.env.NV_FIREFOX_PREFS) ? JSON.parse(process.env.NV_FIREFOX_PREFS) : undefined
  });
  let shown = null;
  try {
    let { context, p, seconds } = await open(browser, { width: 1440, height: 980 }, report);
    shown = p;
    p.setDefaultTimeout(60000);
    report.start_s = seconds;
    report.info = await p.evaluate(() => (window.__NV_BRIDGE__ ? window.__NV_BRIDGE__.info : null));
    report.edition = report.info ? 'browser' : 'desktop';
    report.browser = ENGINE + ' ' + browser.version();
    console.log(report.edition, 'edition ready after', seconds.toFixed(1), 's', report.info ? '(' + report.info.mode + ', ' + report.info.tools + ' tools, Python ' + report.info.python + ')' : '');

    // 1. Files, one by one: what the engine answers, what it creates, and the picture it would show.
    const folder = process.env.NV_FILES;
    const list = folder ? fs.readdirSync(folder).filter(f => fs.statSync(path.join(folder, f)).isFile() && !f.endsWith('.json')).sort() : [];
    for (const name of list) {
      const before = new Set((await p.evaluate(() => window.__qa.files())).map(e => e.name));
      const answer = await p.evaluate(([n, d]) => window.__qa.upload(n, d), [name, fs.readFileSync(path.join(folder, name)).toString('base64')]);
      const created = (await p.evaluate(() => window.__qa.files())).filter(e => !before.has(e.name));
      const row = { source: name, ...answer, created: [] };
      for (const e of created) {
        const item = { entry: KEEP(e) };
        if (['image', 'colour', 'stack'].includes(e.kind)) {
          item.picture = await p.evaluate(n => window.__qa.picture(n), e.name);
          const stored = await p.evaluate(n => window.__qa.original(n), e.name);
          if (stored) fs.writeFileSync(path.join(OUT, 'stored', e.name), Buffer.from(stored, 'base64'));
        }
        row.created.push(item);
      }
      report.files.push(row);
      console.log(String(answer.status), name, answer.message ? '-> ' + answer.message : '-> ' + created.map(e => e.name + ' ' + e.width + 'x' + e.height + (e.pixel ? ' ' + e.pixel + ' nm/px' : '')).join('; '));
    }

    // 2. One large image: import, particle analysis and a 7 x 7 median, timed inside the page.
    const big = process.env.NV_BIG;
    if (big) {
      const name = path.basename(big);
      const up = await p.evaluate(([n, d]) => window.__qa.upload(n, d), [name, fs.readFileSync(big).toString('base64')]);
      assert.equal(up.status, 200, 'large image import: ' + up.message);
      const entry = (await p.evaluate(() => window.__qa.files())).find(e => e.name === name);
      const parts = await p.evaluate(n => window.__qa.post('/api/tool/particles', { image: n }), name);
      const median = await p.evaluate(n => window.__qa.post('/api/derive', { image: n, steps: [{ do: 'median', size: 7 }], preview: true }), name);
      report.big = { name, width: entry.width, height: entry.height, megabytes: Math.round(fs.statSync(big).size / 1e5) / 10, import_s: up.seconds,
        particles_status: parts.status, particles_s: parts.seconds, particles: parts.json && (parts.json.n ?? parts.json.value), median_status: median.status, median_s: median.seconds };
      console.log('large image', JSON.stringify(report.big));
    }

    // 3. The interface: a file through the Import button, a measurement, and every export as a download.
    const demo = 'demo_particles.tif';
    const example = folder && list.find(f => /\.tiff?$/i.test(f) && report.files.find(r => r.source === f && r.status === 200));
    const idle = () => p.waitForFunction(() => !document.querySelector('article'));     // an import closes its own dialog when it is done
    const viaButton = async file => {
      await idle();
      await p.getByRole('button', { name: 'Import files' }).first().click();
      const input = p.locator('article').last().getByLabel('Files', { exact: true });
      await p.waitForFunction(e => !e.disabled, await input.elementHandle());
      await input.setInputFiles(file);
    };
    // Some dialogs close themselves when their step is done, so a dialog that has already gone is not a failure.
    const back = async () => { const b = p.locator('article').last().getByRole('button', { name: 'Back to workspace' }); if (await b.count()) await b.click({ timeout: 3000 }).catch(() => { }); await idle(); };
    if (example) {
      const fresh = 'through_button_' + example, copy = path.join(OUT, fresh);
      fs.copyFileSync(path.join(folder, example), copy);
      await viaButton(copy);
      await p.locator('button.file', { hasText: fresh }).first().waitFor();
      await idle();
      fs.unlinkSync(copy);
      report.import_button = true;
    }
    const turned = report.files.find(r => r.status >= 400 && /\.tiff?$/i.test(r.source));
    if (turned) {                                                  // a refusal must reach the person, in the same words
      await viaButton(path.join(folder, turned.source));
      const alert = p.locator('[role=alert]').first();
      await alert.waitFor();
      report.refusal_shown = (await alert.innerText()).includes(turned.message);
      await back();
      const dismiss = p.locator('[role=alert] button').first(); if (await dismiss.count()) await dismiss.click();
    }
    const exports = {};
    const withDemo = (await p.locator('button.file', { hasText: demo }).count()) > 0;     // a bare desktop workspace has no demo images
    if (withDemo) {
      await p.locator('button.file', { hasText: demo }).first().click();
      await p.getByRole('heading', { name: demo }).waitFor();
      const svg = p.locator('svg.liveimage');
      const at = async (x, y) => { const b = await svg.boundingBox(); await svg.click({ position: { x: x * b.width, y: y * b.height } }); await p.waitForTimeout(400); };
      await p.keyboard.press('l'); await at(0.2, 0.4); await at(0.8, 0.4); await p.waitForTimeout(800); await p.keyboard.press('Escape');
    }
    for (const [key, label] of withDemo ? [['csv', 'Download CSV'], ['pdf', 'Download PDF'], ['project', 'Save whole project'], ['archive', 'Download RO-Crate ZIP'], ['image', 'Download image']] : []) {
      await p.getByRole('button', { name: 'Export', exact: true }).click();
      const dialog = p.locator('article').last();
      const [d] = await Promise.all([p.waitForEvent('download'), dialog.getByRole('button', { name: label }).click()]);
      assert.equal(await d.failure(), null, label);
      const file = path.join(OUT, key + path.extname(d.suggestedFilename()));
      await d.saveAs(file);
      const b = fs.readFileSync(file), item = { name: d.suggestedFilename(), bytes: b.length };
      if (key === 'csv') item.lines = b.toString('utf8').trim().split('\n').length;
      if (key === 'pdf') { assert.equal(b.subarray(0, 5).toString(), '%PDF-'); item.pages = (b.toString('latin1').match(/\/Type\s*\/Page\b/g) || []).length; }
      if (key === 'project' || key === 'archive') { assert.equal(b.readUInt32LE(0), 0x04034b50); item.entries = b.readUInt16LE(b.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06])) + 10); }
      if (key === 'image') { assert.equal(b.subarray(1, 4).toString(), 'PNG'); item.width = b.readUInt32BE(16); item.height = b.readUInt32BE(20); }
      exports[key] = item;
      await back();
    }
    report.exports = withDemo ? exports : null;
    console.log('exports', withDemo ? JSON.stringify(exports) : 'skipped: ' + demo + ' is not in this workspace');

    // 4. A project file made by somebody else. Its results name pictures at an address of the author's choosing, which
    // would tell that address who opened the file. Nothing in the page may point there afterwards.
    if (exports.project) {
      const state = JSON.parse(unzipOne(fs.readFileSync(path.join(OUT, 'project.semlab')), 'project.json').toString('utf8'));
      assert.ok(state.entries.length > 0, 'the saved project holds no result to alter');
      for (const e of state.entries) for (const k of ['overlay', 'spectrum', 'illustration']) e[k] = 'https://picture.invalid/' + k + '.png';
      const crafted = path.join(OUT, 'crafted.semlab'), asked = [];
      fs.writeFileSync(crafted, zipOne('project.json', Buffer.from(JSON.stringify(state))));
      const watch = r => { if (r.url().includes('picture.invalid')) asked.push(r.url()); };
      p.on('request', watch);
      await viaButton(crafted);
      await idle();
      await p.waitForTimeout(1500);
      const results = await p.evaluate(() => document.querySelectorAll('.liveimage image').length);
      const pointing = await p.evaluate(() => Array.from(document.querySelectorAll('img, image, [style*="url("]')).map(e => (e.getAttribute('src') || '') + ' ' + (e.getAttribute('href') || '') + ' ' + (e.getAttribute('style') || '')).filter(a => a.includes('picture.invalid')));
      p.off('request', watch);
      fs.unlinkSync(crafted);
      report.crafted_project = { entries: state.entries.length, pictures_on_the_image: results, elements_pointing_elsewhere: pointing, requests: asked };
      console.log('project file with remote pictures', JSON.stringify(report.crafted_project));
    }

    // 5. What the page and its engine may reach (browser edition).
    if (report.edition === 'browser') {
      const workers = p.workers();
      report.policy = {
        declared: await p.evaluate(() => document.querySelector('meta[http-equiv="Content-Security-Policy"]')?.content || null),
        page: await p.evaluate(reach),
        engine: workers.length === 1 ? await workers[0].evaluate(reach).catch(e => ({ error: String(e && e.message || e) })) : { error: workers.length + ' workers' },
        picture: await p.evaluate(remotePicture)
      };
      console.log('policy', JSON.stringify({ page: report.policy.page, engine: report.policy.engine, picture: report.policy.picture }));
    }

    // 6. Theme, the About dialog and a phone-sized window (browser edition only for the last two).
    const theme = () => p.evaluate(() => document.querySelector('.app').classList.contains('light'));
    const was = await theme();
    await p.getByRole('button', { name: 'Switch theme' }).click();
    report.theme_switch = (await theme()) !== was;
    if (report.edition === 'browser') {
      await p.locator('#nv-strip [data-nv-about]').click();
      report.about_opens = await p.locator('#nv-about').evaluate(d => d.open);
      await p.locator('#nv-about-close').click();
      await context.close();                                      // one engine in memory at a time
      const phone = await open(browser, { width: 390, height: 844 }, report);
      report.phone = { start_s: phone.seconds, ...(await phone.p.evaluate(() => ({ page_width: document.documentElement.scrollWidth, window_width: window.innerWidth }))) };
      report.phone.fits = report.phone.page_width <= report.phone.window_width;
      await phone.context.close();
      report.slow_start = await slowStart(browser);
      console.log('slow start', JSON.stringify(report.slow_start));
    }
    console.log('interface', JSON.stringify({ theme_switch: report.theme_switch, about_opens: report.about_opens, phone: report.phone, console_errors: report.console.length }));
    // A server's refusal is also logged by the browser as a failed request. That is the refusal itself, not a fault.
    if (report.edition === 'desktop') report.console = report.console.filter(m => !/^Failed to load resource: the server responded with a status of 422/.test(m));
    fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 1));
    // A host may try to set a cookie of its own that the browser turns down (Firefox logs this as an error). The page sets none.
    report.host_cookies_refused = report.console.filter(m => /Cookie .* has been rejected/.test(m)).length;
    report.console = report.console.filter(m => !/Cookie .* has been rejected/.test(m));
    // The probes of the policy are refused on purpose, and the browser logs each refusal as an error.
    const probes = report.console.filter(m => /upload\.invalid|picture\.invalid/.test(m));
    report.console = report.console.filter(m => !probes.includes(m));
    fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 1));
    assert.deepEqual(report.console, [], 'errors in the browser console');
    if (report.crafted_project) {
      assert.deepEqual(report.crafted_project.elements_pointing_elsewhere, [], 'a picture in the page points at the address named in the project file');
      assert.deepEqual(report.crafted_project.requests, [], 'the page asked for a picture at the address named in the project file');
    }
    if (report.policy) {
      assert.ok(report.policy.declared, 'the page declares no content policy');
      assert.ok(report.policy.page.refused_by_policy && report.policy.page.sent === 'not sent', 'the page could send to another address');
      assert.ok(report.policy.picture.refused_by_policy && report.policy.picture.state === 'not loaded', 'the page could load a picture from another address');
      // A worker started from memory or from an embedded address takes over the page's policy; one loaded from the site does not.
      if (report.policy.engine.error) console.log('the engine\'s worker could not be asked in this browser (' + report.policy.engine.error + '), so its policy is not checked');
      else if (/memory|embedded/.test(report.info.mode)) assert.ok(report.policy.engine.refused_by_policy && report.policy.engine.sent === 'not sent', 'the engine could send to another address: ' + JSON.stringify(report.policy.engine));
    }
    assert.ok(report.theme_switch, 'theme switch');
    if ('refusal_shown' in report) assert.ok(report.refusal_shown, 'the refusal was not shown in the interface');
    if (report.edition === 'browser') { assert.ok(report.about_opens, 'About dialog'); assert.ok(report.phone.fits, 'phone layout is wider than the window'); }
    if (report.slow_start && !report.slow_start.skipped) {
      const { before, during, after } = report.slow_start;
      assert.ok(!before.words && !before.button, 'the slow-start words showed before the start was slow');
      assert.ok(during.words && during.button, 'a start that stopped moving was not announced: ' + JSON.stringify(during));
      assert.ok(!after.words && !after.button, 'the slow-start words stayed after the start moved on: ' + JSON.stringify(after));
    }
    console.log('PASS', path.join(OUT, 'report.json'));
  } catch (e) {
    if (shown) await shown.screenshot({ path: path.join(OUT, 'failure.png') }).catch(() => { });
    fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify({ ...report, failed: String(e && e.message || e) }, null, 1));
    throw e;
  } finally { await browser.close(); }
})().catch(e => { console.error('FAIL', e && e.message || e); process.exit(1); });
