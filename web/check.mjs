// Runs the project's own test suite inside the browser engine and writes a JUnit report.
//
//   node web/check.mjs [--site web-dist] [--out web-dist/browser-tests.xml] [-- extra pytest arguments]
//
// What is tested is the engine archive of a finished build (the files a visitor's browser receives), on the same
// Python distribution and the same library list as the page, here under Node instead of a browser tab. The tests and
// their fixtures are copied in beside it; they are not part of the published page.
//
// Needs the `pyodide` npm package of the version named in web/build.py:
//   npm install --no-save pyodide@314.0.8        (or set NV_PYODIDE to a folder that holds it)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const WEB = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.dirname(WEB);
const argv = process.argv.slice(2);
const cut = argv.indexOf('--');
const own = cut < 0 ? argv : argv.slice(0, cut);
const extra = cut < 0 ? [] : argv.slice(cut + 1);
const option = (name, fallback) => (own.includes(name) ? own[own.indexOf(name) + 1] : fallback);
const site = path.resolve(option('--site', path.join(ROOT, 'web-dist')));
const out = path.resolve(option('--out', path.join(site, 'browser-tests.xml')));

const home = process.env.NV_PYODIDE;
const { loadPyodide } = await import(home ? pathToFileURL(path.join(home, 'pyodide.mjs')).href : 'pyodide').catch(() => {
  console.error('The pyodide npm package was not found. Run: npm install --no-save pyodide@314.0.8, or set NV_PYODIDE.');
  process.exit(2);
});

// The same download address and library list as the page uses, read from the worker so the two cannot drift apart.
const worker = fs.readFileSync(path.join(site, 'worker.js'), 'utf8');
const address = /const PYODIDE = '([^']+)'/.exec(worker)[1];
const groups = new Function('return ' + /const GROUPS = (\[[\s\S]*?\n\]);/.exec(worker)[1])();
const lockFile = home ? path.join(home, 'pyodide-lock.json') : fileURLToPath(import.meta.resolve('pyodide/pyodide-lock.json'));
const lock = JSON.parse(fs.readFileSync(lockFile, 'utf8'));
const installed = JSON.parse(fs.readFileSync(path.join(path.dirname(lockFile), 'package.json'), 'utf8')).version;
if (!address.includes('v' + installed + '/')) {
  console.error(`The page uses ${address} but the installed pyodide package is ${installed}.`);
  process.exit(2);
}
lock.packages.networkx.depends = lock.packages.networkx.depends.filter((n) => n !== 'matplotlib' && n !== 'setuptools');

const cache = process.env.NV_PYODIDE_CACHE || path.join(WEB, '.cache', 'pyodide');
fs.mkdirSync(cache, { recursive: true });
const began = Date.now();
const py = await loadPyodide({ lockFileContents: JSON.stringify(lock), packageBaseUrl: address, packageCacheDir: cache });
for (const [names] of groups) await py.loadPackage(names, { messageCallback: () => {} });
await py.loadPackage(['pytest', 'httpx', 'micropip'], { messageCallback: () => {} });   // for the test run only
// The report tests read the PDF back with pypdf, which is not part of the page. Without a network they fail by name.
await py.runPythonAsync("import micropip\nawait micropip.install('pypdf==7.4.2')").catch((e) => console.error('pypdf could not be installed: ' + String(e.message || e).split('\n').slice(-2)[0]));

// The engine exactly as published: decode engine.js, unpack it and its bundled libraries the way the worker does.
const pieces = JSON.parse(/=(\[[\s\S]*\]);/.exec(fs.readFileSync(path.join(site, 'engine.js'), 'utf8'))[1]);
py.unpackArchive(new Uint8Array(Buffer.concat(pieces.map((p) => Buffer.from(p, 'base64')))), 'zip', { extractDir: '/app' });
const libraries = py.runPython('import site\nsite.getsitepackages()[0]');
for (const name of py.FS.readdir('/app/wheels')) {
  if (name.endsWith('.whl')) py.unpackArchive(py.FS.readFile('/app/wheels/' + name), 'wheel', { extractDir: libraries });
}

function copy(from, to) {
  py.FS.mkdirTree(to);
  for (const entry of fs.readdirSync(from, { withFileTypes: true })) {
    if (entry.name === '__pycache__' || entry.name.startsWith('.')) continue;
    const a = path.join(from, entry.name), b = to + '/' + entry.name;
    if (entry.isDirectory()) copy(a, b);
    else py.FS.writeFile(b, new Uint8Array(fs.readFileSync(a)));
  }
}
copy(path.join(ROOT, 'backend', 'tests'), '/app/backend/tests');
copy(path.join(ROOT, 'tools'), '/app/tools');             // a few tests import the command-line tools
copy(path.join(ROOT, 'dist'), '/app/dist');               // the desktop interface files, which some tests request
py.FS.writeFile('/app/package.json', new Uint8Array(fs.readFileSync(path.join(ROOT, 'package.json'))));   // the command-line tools read the version from it
py.FS.mkdirTree('/check');
py.FS.writeFile('/check/testclient.py', new Uint8Array(fs.readFileSync(path.join(WEB, 'testclient.py'))));
console.log(`engine ready after ${((Date.now() - began) / 1000).toFixed(1)} s; running the tests`);

py.globals.set('extra', py.toPy(extra));
const code = py.runPython(`
import os, sys
sys.dont_write_bytecode = True
sys.path[:0] = ['/check', '/app', '/app/backend']
os.chdir('/app/backend')
import bridge        # runs blocking endpoints in place, as in the page
import testclient    # a test client that needs no helper thread
import pytest
pytest.main([*(list(extra) or ['tests']), '-q', '-p', 'no:cacheprovider', '--junitxml=/check/junit.xml', '-o', 'junit_family=xunit1'])
`);
fs.mkdirSync(path.dirname(out), { recursive: true });
fs.writeFileSync(out, py.FS.readFile('/check/junit.xml'));
console.log(`pytest exit code ${code} after ${((Date.now() - began) / 1000).toFixed(0)} s; report in ${out}`);
process.exit(Number(code) === 0 ? 0 : 1);
