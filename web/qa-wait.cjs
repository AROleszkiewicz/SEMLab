// Preload for running the interface tests in qa/ against the browser edition:
//
//   URL=http://127.0.0.1:3000/index.html node -r ./web/qa-wait.cjs qa/colloids.js
//
// The tests open the page and click straight away. The browser edition first
// has to start its engine, so this waits for that before the test continues.
// Nothing here changes what a test checks, with one addition: anything the browser
// refuses under the page's content policy during a test is listed and fails the run.
const pw = require('playwright');
const launch = pw.chromium.launch.bind(pw.chromium);
const LIMIT = Number(process.env.NV_BOOT_LIMIT || 240000);
const STEP = Number(process.env.NV_STEP_LIMIT || 0);
const refused = [];
process.on('exit', (code) => {
  if (!refused.length) return;
  console.error('refused under the content policy during the test:\n  ' + [...new Set(refused)].join('\n  '));
  if (!code) process.exitCode = 1;
});

pw.chromium.launch = async (...args) => {
  const browser = await launch(...args);
  const newPage = browser.newPage.bind(browser);
  browser.newPage = async (...opts) => {
    const page = await newPage(...opts);
    page.on('console', (m) => { if (/Content[- ]Security[- ]Policy/i.test(m.text())) refused.push(m.text().slice(0, 300)); });
    const goto = page.goto.bind(page);
    const limit = page.setDefaultTimeout.bind(page);
    // A slow machine may need longer per step than the desktop tests allow.
    if (STEP) page.setDefaultTimeout = () => limit(STEP);
    page.goto = async (url, options) => {
      const started = Date.now();
      const response = await goto(url, options);
      await page.waitForFunction(
        () => document.body.classList.contains('nv-running')
          || document.getElementById('nv-boot')?.classList.contains('nv-failed'),
        null, { timeout: LIMIT });
      const failed = await page.evaluate(
        () => document.getElementById('nv-boot')?.classList.contains('nv-failed'));
      if (failed) {
        throw new Error('browser edition failed to start: '
          + await page.evaluate(() => document.getElementById('nv-boot').innerText.slice(0, 400)));
      }
      console.log('engine ready after', ((Date.now() - started) / 1000).toFixed(1), 's');
      return response;
    };
    return page;
  };
  return browser;
};
